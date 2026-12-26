import ast
import re
import weakref
from collections import Counter
from collections.abc import Callable, Generator
from contextlib import contextmanager
from typing import TYPE_CHECKING, Any, Generic, TypeVar

from . import helpers
from .observables import ObservableDict

if TYPE_CHECKING:
    from .element import Element

PROPS_PATTERN = re.compile(r'''
# Match a key or key-value pair optionally followed by whitespace or end of string
# The value can be unquoted, or enclosed in quotes, or square or curly brackets
(?P<key>[:\w\-]+)           # Capture group 1: Key
(                           # Optional non-capturing group for value
    =                       # An equals sign
    (                       # followed by one of ...
        (?P<double>         # a value enclosed in double quotes
            "                   # Match double quote
            [^"\\]*             # Match any character except quotes or backslashes zero or more times
            (\\.[^"\\]*)*       # Match any escaped character followed by any character except quotes or backslashes zero or more times
            "                   # Match the closing quote
        )
        |                   # or
        (?P<single>         # a value enclosed in single quotes
            '                   # Match a single quote
            [^'\\]*             # Match any character except quotes or backslashes zero or more times
            (\\.[^'\\]*)*       # Match any escaped character followed by any character except quotes or backslashes zero or more times
            '                   # Match the closing quote
        )
        |                   # or
        (?P<square>         # a value enclosed in square brackets
            \[                  # Match the opening [
            [^\]\\]*            # Match any character except a ] or backslashes zero or more times
            (\\.[^\]\\]*)*      # Match any escaped character followed by any character except ] or backslashes zero or more times
            \]                  # Match the closing ]
        )
        |                   # or
        (?P<curly>          # a value enclosed in curly braces
            \{                  # Match the opening {
            [^\}\\]*            # Match any character except } or backslashes zero or more times
            (\\.[^\}\\]*)*      # Match any escaped character followed by any character except ] or backslashes zero or more times
            \}                  # Match the closing }
        )
        |                   # or, as a final alternative ....
        (?P<unquoted>\S+)   # any other whitespace-free token (also the fallback for unbalanced quotes or brackets)
    )
)?                          # End of optional non-capturing group for value
($|\s)                      # Match end of string or whitespace
''', re.VERBOSE)

CLOSERS = {'[': ']', '{': '}', '(': ')'}
BRACKET_OR_STRING = re.compile(r'''\\.|[\[\]{}()]|'(\\.|[^'\\])*'|"(\\.|[^"\\])*"|`(\\.|[^`\\])*`''')


def _find_closing_bracket(text: str, start: int) -> int | None:
    """Return the index behind the bracket that closes the one at ``start``, ignoring escaped brackets and those in quoted strings.

    Only a value that ends there counts;
    a value like ``[A-Z][0-9]`` or ``[0-9]+`` merely starts with a bracket and stays a string.
    """
    closers: list[str] = []
    for match in BRACKET_OR_STRING.finditer(text, start):
        if match[0] in CLOSERS:
            closers.append(CLOSERS[match[0]])
        elif match[0] in CLOSERS.values() and closers.pop() != match[0]:
            return None  # a "]" closing a "{" or vice versa
        if not closers:
            end = match.end()
            return end if end == len(text) or text[end].isspace() else None
    return None


def _literal(key: str, value: str) -> Any:
    """Evaluate a prop value as a Python literal."""
    try:
        return ast.literal_eval(value)
    except (ValueError, SyntaxError, TypeError) as e:
        if key.startswith(':'):
            return value  # Vue bindings may be JS rather than Python literals (#6493)
        raise ValueError(f'Value of prop {key!r} is not a Python literal: {value}') from e


T = TypeVar('T', bound='Element')


class Props(ObservableDict[str, Any], Generic[T]):
    __slots__ = ('_element', '_suspend_count', '_warnings')

    def __init__(self, *args, element: T, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self._element = weakref.ref(element)
        self._warnings: dict[str, str] = {}
        self._suspend_count = 0

    def set_optional(self, key: str, value: Any) -> None:
        """Set a prop value or remove it if None is provided."""
        if value is None:
            self.pop(key, None)
        else:
            self[key] = value

    def set_bool(self, key: str, value: Any) -> None:
        """Set a boolean prop value or remove it if falsy value is provided."""
        if value:
            self[key] = value
        else:
            self.pop(key, None)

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
        """The element this props object belongs to."""
        element = self._element()
        if element is None:
            raise RuntimeError('The element this props object belongs to has been deleted.')
        return element

    @property
    def _own_update(self) -> Callable[[], None] | None:
        return self._update

    def _update(self) -> None:
        if self._suspend_count > 0:
            return

        for name, message in self._warnings.items():
            self._check_warning(name, message)

        element = self._element()
        if element is not None:
            element.update()

    def add_warning(self, prop: str, message: str) -> None:
        """Add a warning message for a prop."""
        self._warnings[prop] = message
        self._check_warning(prop, message)

    def _check_warning(self, name: str, message: str) -> None:
        if name in self:
            with self.suspend_updates():
                del self[name]
            helpers.warn_once(message)

    def __call__(self,
                 add: str | None = None, *,
                 remove: str | None = None) -> T:
        """Add or remove props.

        This allows modifying the look of the element or its layout using `Quasar <https://quasar.dev/>`_ props.
        Since props are simply applied as HTML attributes, they can be used with any HTML element.

        Boolean properties are assumed ``True`` if no value is specified.

        :param add: whitespace-delimited list of either boolean values or key=value pair to add
        :param remove: whitespace-delimited list of property keys to remove
        """
        element = self.element
        for key in self.parse(remove):
            if key in self:
                del self[key]
        for key, value in self.parse(add).items():
            if self.get(key) != value:
                self[key] = value
        return element

    @staticmethod
    def parse(text: str | None) -> dict[str, Any]:
        """Parse a string of props into a dictionary."""
        if not text:
            return {}
        props: dict[str, Any] = {}
        position = 0
        while match := PROPS_PATTERN.search(text, position):
            position = match.end()
            match_groups = match.groupdict()
            key = match_groups['key']

            start = match.end('key') + 1  # the value starts behind the "="
            if text.startswith(('=[', '={', '=('), start - 1) and (end := _find_closing_bracket(text, start)):
                try:  # the pattern would end a list or dict at its first closing bracket
                    props[key], position = ast.literal_eval(text[start:end]), end
                    continue
                except (ValueError, SyntaxError, TypeError):
                    token = match_groups['square'] or match_groups['curly'] or match_groups['unquoted'] or ''
                    counts = Counter(m[0] for m in BRACKET_OR_STRING.finditer(token))  # brackets in strings don't count
                    if counts['['] + counts['{'] + counts['('] != counts[']'] + counts['}'] + counts[')']:
                        props[key], position = _literal(key, text[start:end]), end
                        continue
                    # not a literal, but the pattern finds a self-contained value like `label={{name}}` or `pattern=[^"]+`:
                    # keep it, because a stray quote may have paired with one in a later prop

            for group in ['single', 'double', 'square', 'curly']:
                if match_groups[group] is not None:
                    props[key] = _literal(key, match_groups[group])
                    break
            else:
                props[key] = match_groups['unquoted'] or True

        return props
