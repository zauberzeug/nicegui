import hashlib
import os
from collections.abc import Callable
from functools import lru_cache
from typing import Any, ClassVar

import markdown2
from fastapi.responses import PlainTextResponse
from pygments.formatters import HtmlFormatter  # pylint: disable=no-name-in-module

from .. import core
from ..helpers import remove_indentation
from .mixins.content_element import ContentElement


class Markdown(ContentElement, component='markdown.js', default_classes='nicegui-markdown'):
    # NOTE: The Mermaid ESM is already registered in mermaid.py.
    default_extras: ClassVar[list[str] | dict[str, Any]] = ['fenced-code-blocks', 'tables']

    def __init__(self,
                 content: str = '', *,
                 extras: list[str] | dict[str, Any] | None = None,
                 sanitize: Callable[[str], str] | bool = True,
                 ) -> None:
        """Markdown Element

        Renders Markdown onto the page.

        :param content: the Markdown content to be displayed
        :param extras: `markdown2 extensions <https://github.com/trentm/python-markdown2/wiki/Extras#implemented-extras>`_
            to enable, either as a list of names or, *since version 4.2.0*, as a mapping of names to the
            options they take, e.g. ``{'middle-word-em': False}``
            (default: ``['fenced-code-blocks', 'tables']``, *since version 3.14.0*: can be set via ``ui.markdown.default_extras``)
        :param sanitize: sanitization mode:
            ``True`` (default) uses client-side sanitization via DOMPurify,
            ``False`` disables sanitization (use only with trusted content),
            or pass a callable to apply server-side sanitization
        """
        self._sanitize = sanitize
        default = self.default_extras if extras is None else extras
        self.extras = dict(default) if isinstance(default, dict) else list(default)
        super().__init__(content=content)
        self._props['sanitize'] = sanitize is True
        if 'mermaid' in self.extras:
            self._props['use-mermaid'] = True

        codehilite = self._generate_codehilite_css()
        self._props['resource-name'] = f'codehilite_{hashlib.sha256(codehilite.encode()).hexdigest()[:32]}.css'
        self.add_dynamic_resource(
            self._props['resource-name'],
            lambda: PlainTextResponse(
                codehilite,
                media_type='text/css',
                headers={'Cache-Control': core.app.config.cache_control_directives},
            ),
        )

    @staticmethod
    @lru_cache(maxsize=1)
    def _generate_codehilite_css() -> str:
        return (
            HtmlFormatter(nobackground=True).get_style_defs('.codehilite') +
            HtmlFormatter(nobackground=True, style='github-dark').get_style_defs('.body--dark .codehilite')
        )

    def _handle_content_change(self, content: str) -> None:
        extras = dict(self.extras) if isinstance(self.extras, dict) else dict.fromkeys(self.extras)
        try:
            frozen_extras = _freeze(extras)
        except TypeError:  # an option is not hashable, so the content cannot be cached
            html = markdown2.markdown(remove_indentation(content), extras=extras)
        else:
            html = prepare_content(content, frozen_extras)
        if callable(self._sanitize):
            html = self._sanitize(html)
        if self._props.get('innerHTML') != html:
            self._props['innerHTML'] = html

    def _render_markdown(self) -> str:
        return self.content


@lru_cache(maxsize=int(os.environ.get('MARKDOWN_CONTENT_CACHE_SIZE', '1000')))
def prepare_content(content: str, extras: frozenset) -> str:
    """Render Markdown content to HTML."""
    return markdown2.markdown(remove_indentation(content), extras=_thaw(extras))


def _freeze(value: Any) -> Any:
    """Convert extras into a hashable form: mappings into frozensets of items, sequences into tuples."""
    if isinstance(value, dict):
        return frozenset((key, _freeze(item)) for key, item in value.items())
    if isinstance(value, (list, tuple)):
        return tuple(_freeze(item) for item in value)
    return value


def _thaw(value: Any) -> Any:
    """Undo ``_freeze`` before the extras are handed to markdown2."""
    if isinstance(value, frozenset):
        return {key: _thaw(item) for key, item in value}
    if isinstance(value, tuple):
        return [_thaw(item) for item in value]
    return value
