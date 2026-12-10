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

Extras = list[str] | dict[str, Any]
'''Markdown extras: a list of names, or a mapping of names to the options they take.'''

# Extras are frozen into hashable tuples to be usable as cache keys. A mapping is frozen into a
# ``FrozenExtras`` tuple of sorted items, a sequence into a plain tuple, so that the two stay apart
# when they are thawed again for markdown2, which reads some options as mappings and others as sequences.


class FrozenExtras(tuple):
    """Hashable form of an extras mapping, which keeps mappings and sequences apart."""


class Markdown(ContentElement, component='markdown.js', default_classes='nicegui-markdown'):
    # NOTE: The Mermaid ESM is already registered in mermaid.py.
    default_extras: ClassVar[Extras] = ['fenced-code-blocks', 'tables']

    def __init__(self,
                 content: str = '', *,
                 extras: Extras | None = None,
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
        self.extras: Extras = dict(default) if isinstance(default, dict) else list(default)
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
        html = render_markdown(content, self.extras)
        if callable(self._sanitize):
            html = self._sanitize(html)
        if self._props.get('innerHTML') != html:
            self._props['innerHTML'] = html

    def _render_markdown(self) -> str:
        return self.content


@lru_cache(maxsize=int(os.environ.get('MARKDOWN_CONTENT_CACHE_SIZE', '1000')))
def prepare_content(content: str, extras: FrozenExtras) -> str:
    """Render Markdown content to HTML."""
    return _render(content, _thaw(extras))


def render_markdown(content: str, extras: Extras) -> str:
    """Render Markdown content to HTML, bypassing the cache if the options are not hashable."""
    options = _extras_options(extras)
    frozen = _freeze(options)
    if not _is_hashable(frozen):
        return _render(content, options)
    return prepare_content(content, frozen)


def _render(content: str, options: dict[str, Any]) -> str:
    return markdown2.markdown(remove_indentation(content), extras=options)


def _extras_options(extras: Extras) -> dict[str, Any]:
    """Turn extras into a mapping of names to options, where a list enables every name with its defaults."""
    return dict(extras) if isinstance(extras, dict) else dict.fromkeys(extras)


def _freeze(value: Any) -> Any:
    """Convert options into a hashable form, keeping the distinction between mappings and sequences."""
    if isinstance(value, dict):
        return FrozenExtras((name, _freeze(option)) for name, option in sorted(value.items()))
    if isinstance(value, (list, tuple)):
        return tuple(_freeze(item) for item in value)
    return value


def _thaw(value: Any) -> Any:
    """Undo ``_freeze`` before the options are handed to markdown2."""
    if isinstance(value, FrozenExtras):
        return {name: _thaw(option) for name, option in value}
    if isinstance(value, tuple):
        return [_thaw(item) for item in value]
    return value


def _is_hashable(value: Any) -> bool:
    try:
        hash(value)
    except TypeError:
        return False
    return True
