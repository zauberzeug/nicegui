import re
import weakref
from collections.abc import Callable, Generator
from contextlib import contextmanager
from typing import TYPE_CHECKING, Generic, TypeVar

from .observables import ObservableDict

if TYPE_CHECKING:
    from .element import Element

T = TypeVar('T', bound='Element')

SINGLE_QUOTED_STRING = r"""'[^'\\]*(?:\\.[^'\\]*)*'"""  # may contain escaped characters like "\'"
DOUBLE_QUOTED_STRING = r'''"[^"\\]*(?:\\.[^"\\]*)*"'''  # may contain escaped characters like '\"'
COMMENT_PATTERN = re.compile(rf'''
{SINGLE_QUOTED_STRING} | {DOUBLE_QUOTED_STRING}     # strings
| \b url\( (?:[^)'"\\] | \\.)* \)                  # and unquoted URLs might contain "/*", so they are matched first
| (?P<comment> /\* .*? (?:\*/ | \Z) )               # an unclosed comment ends with the text
''', re.VERBOSE | re.DOTALL | re.IGNORECASE)
DECLARATION_PATTERN = re.compile(rf'''
# A declaration is a run of the following parts, so it ends at the first semicolon outside of quotes and parentheses
(?:
    [^;'"(]                 # an ordinary character
    | {SINGLE_QUOTED_STRING}  # a string in single quotes
    | {DOUBLE_QUOTED_STRING}  # a string in double quotes
    | \(                    # a parenthesized group like "url(data:image/png;base64,...)"
        (?:                 # which may contain quoted strings with ")"
            [^)'"] | {SINGLE_QUOTED_STRING} | {DOUBLE_QUOTED_STRING}
        )*
      \)
    | ['"(]                 # an unmatched quote or parenthesis, taken as an ordinary character
)+
''', re.VERBOSE | re.DOTALL)


class Style(ObservableDict[str, str], Generic[T]):
    __slots__ = ('_element', '_suspend_count')

    def __init__(self, *args, element: T, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self._element = weakref.ref(element)
        self._suspend_count = 0

    @contextmanager
    def suspend_updates(self) -> Generator[None]:
        """Suspend updates."""
        self._suspend_count += 1
        try:
            yield
        finally:
            self._suspend_count -= 1

    @property
    def element(self) -> T:
        """The element this style object belongs to."""
        element = self._element()
        if element is None:
            raise RuntimeError('The element this style object belongs to has been deleted.')
        return element

    @property
    def _own_update(self) -> Callable[[], None] | None:
        return self._update

    def _update(self) -> None:
        if self._suspend_count > 0:
            return
        element = self._element()
        if element is not None:
            element.update()

    def __call__(self,
                 add: str | None = None, *,
                 remove: str | None = None,
                 replace: str | None = None) -> T:
        """Apply, remove, or replace CSS definitions.

        Removing or replacing styles can be helpful if the predefined style is not desired.

        :param add: semicolon-separated list of styles to add to the element
        :param remove: semicolon-separated list of styles to remove from the element
        :param replace: semicolon-separated list of styles to use instead of existing ones
        """
        element = self.element
        new_style = self.update_dict(self, add, remove, replace)
        if self != new_style:
            self.clear()
            self.update(new_style)
        return element

    @staticmethod
    def update_dict(style: dict[str, str],
                    add: str | None = None,
                    remove: str | None = None,
                    replace: str | None = None) -> dict[str, str]:
        """Update a dictionary of styles."""
        style_dict = {**style} if replace is None else {}
        for key in Style.parse(remove):
            style_dict.pop(key, None)
        style_dict.update(Style.parse(add))
        style_dict.update(Style.parse(replace))
        return style_dict

    @staticmethod
    def parse(text: str | None) -> dict[str, str]:
        """Parse a string of styles into a dictionary."""
        text = text or ''
        if '/*' in text:
            text = COMMENT_PATTERN.sub(lambda match: ' ' if match['comment'] else match[0], text)
        result = {}
        for word in DECLARATION_PATTERN.findall(text):
            word = word.strip()  # noqa: PLW2901
            if word:
                key, value = word.split(':', 1)
                result[key.strip()] = value.strip()
        return result
