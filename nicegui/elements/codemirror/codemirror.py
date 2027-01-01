from __future__ import annotations

from itertools import accumulate, chain, repeat
from typing import Literal, NotRequired, Self, TypedDict, get_args

from ... import helpers
from ...defaults import DEFAULT_PROP, resolve_defaults
from ...elements.mixins.disableable_element import DisableableElement
from ...elements.mixins.value_element import ValueElement
from ...events import (
    CodeMirrorAnchorChangeEventArguments,
    CodeMirrorFocusChangeEventArguments,
    CodeMirrorGeometryChangeEventArguments,
    CodeMirrorKeyBindingEventArguments,
    CodeMirrorSelectionChangeEventArguments,
    CodeMirrorViewportChangeEventArguments,
    GenericEventArguments,
    Handler,
    ValueChangeEventArguments,
)
from .constants import SUPPORTED_LANGUAGES, SUPPORTED_THEMES
from .decorations import DecorationElement
from .keybindings import KeyBindingElement
from .line_anchors import LineAnchorElement
from .signals import SignalElement

COMPLETION_ICON_TYPES = Literal[
    'class',
    'constant',
    'enum',
    'function',
    'interface',
    'keyword',
    'method',
    'namespace',
    'property',
    'text',
    'type',
    'variable',
]


class CompletionItem(TypedDict):
    """Single autocomplete entry for the ``completions`` parameter and property.

    Only ``label`` is required.
    All keys use snake_case; the JS layer maps them to CodeMirror 6's camelCase.

    - ``label``: matched against the user's input and shown in the dropdown.
    - ``apply``: text inserted on accept (defaults to ``label``). When ``snippet`` is ``True``, may contain
      ``${1:foo}`` tab-stop markers.
    - ``snippet``: treat ``apply`` as a snippet template; Tab/Shift-Tab cycles between fields.
    - ``display_label``: shown in the dropdown instead of ``label``; ``label`` is still used for matching.
    - ``detail``: short text shown next to the label (e.g. a type signature).
    - ``info``: longer description shown when the entry is highlighted. Rendered as plain text by default;
      pass ``completion_info_html=True`` to the editor constructor to render as sanitized HTML.
    - ``type``: icon shown next to the entry; one of the 12 built-in CM6 types.
    - ``boost``: sort weight from -99 to 99 (higher floats to the top).
    - ``commit_characters``: extra characters that, when typed, accept this completion (e.g. ``['.', '(']``).
    - ``section``: group heading; entries with the same section are visually grouped.
    - ``class_name``: CSS class added to this entry's ``<li>`` element in the dropdown.
    """
    label: str
    apply: NotRequired[str]
    snippet: NotRequired[bool]
    display_label: NotRequired[str]
    detail: NotRequired[str]
    info: NotRequired[str]
    type: NotRequired[COMPLETION_ICON_TYPES]
    boost: NotRequired[float]
    commit_characters: NotRequired[list[str]]
    section: NotRequired[str]
    class_name: NotRequired[str]


class CodeMirror(KeyBindingElement, DecorationElement, LineAnchorElement, SignalElement,
                 ValueElement[str], DisableableElement,
                 component='codemirror.js',
                 esm={'nicegui-codemirror': 'dist'},
                 default_classes='nicegui-codemirror'):
    VALUE_PROP = 'value'
    LOOPBACK = None

    @resolve_defaults
    def __init__(
        self,
        value: str = '',
        *,
        on_change: Handler[ValueChangeEventArguments[str]] | None = None,
        keymap: dict[str, Handler[CodeMirrorKeyBindingEventArguments] | CodeMirror.KeyBinding] | None = None,
        on_selection_change: Handler[CodeMirrorSelectionChangeEventArguments] | None = None,
        on_focus_change: Handler[CodeMirrorFocusChangeEventArguments] | None = None,
        on_viewport_change: Handler[CodeMirrorViewportChangeEventArguments] | None = None,
        on_geometry_change: Handler[CodeMirrorGeometryChangeEventArguments] | None = None,
        language: SUPPORTED_LANGUAGES | None = DEFAULT_PROP | None,
        theme: SUPPORTED_THEMES = DEFAULT_PROP | 'basicLight',
        indent: str = DEFAULT_PROP | ' ' * 4,
        line_wrapping: bool = DEFAULT_PROP | False,
        highlight_whitespace: bool = DEFAULT_PROP | False,
        completions: list[CompletionItem] | None = DEFAULT_PROP | None,
        replace_language_completions: bool = DEFAULT_PROP | False,
        complete_words_in_document: bool = DEFAULT_PROP | False,
        completion_info_html: bool = DEFAULT_PROP | False,
        tooltip_class: str | None = DEFAULT_PROP | None,
        decorations: list[dict] | None = None,
        decoration_html: bool = False,
        line_anchors: dict[str, int] | None = None,
        on_anchor_change: Handler[CodeMirrorAnchorChangeEventArguments] | None = None,
        line_tooltips: dict[int, str] | None = None,
        line_tooltip_html: bool = False,
    ) -> None:
        """CodeMirror

        An element to create a code editor using `CodeMirror <https://codemirror.net/>`_.

        It supports syntax highlighting for over 140 languages, more than 30 themes, line numbers, code folding, autocompletion, and more.

        Supported languages and themes:
            - Languages: A list of supported languages can be found in the `@codemirror/language-data <https://github.com/codemirror/language-data/blob/main/src/language-data.ts>`_ package.
            - Themes: A list can be found in the `@uiw/codemirror-themes-all <https://github.com/uiwjs/react-codemirror/tree/master/themes/all>`_ package.

        At runtime, the methods ``supported_languages`` and ``supported_themes`` can be used to get supported languages and themes.

        *Since version 3.13.0:*
        Per-line tooltips can be attached via the ``line_tooltips`` dict.

        *Since version 3.14.0:*
        The ``keymap`` maps keystrokes (CodeMirror key strings) to Python callbacks.
        Pass a bare callable for the default config (prevents the browser default, no per-OS override).
        Wrap with ``KeyBinding`` for per-key overrides such as ``prevent_default=False`` or platform-specific shortcuts (``mac=``, ``linux=``, ``win=``).
        Use ``map_key`` to add keybindings at runtime and ``unmap_key`` to drop them.
        Keybindings do not fire while the editor is disabled.

        *Since version 3.16.0:*
        Line anchors that track document positions through edits can be attached via the ``line_anchors`` dict
        (assign to declare, read back for the current positions).

        *Since version 3.17.0:*
        Decorations style, hide or annotate parts of the document without changing it.
        Assign a list of specs to ``decorations`` or mutate ``decorations`` in place.

        *Since version 3.18.0:*
        Editor signals report the focus, visible line range and geometry,
        and ``reveal_line`` scrolls a given line into view.

        :param value: initial value of the editor (default: "");
            like any value assigned later, its line breaks are normalized to LF, so ``value`` can differ from the assigned string
        :param on_change: callback to be executed when the value changes (default: ``None``)
        :param keymap: mapping of CodeMirror key strings (e.g. "Mod-s", "F5") to handlers, optionally wrapped with ``KeyBinding`` (default: ``None``, *added in version 3.14.0*)
        :param on_selection_change: callback when the selection changes (throttled to 50 ms) (*added in version 4.1.0*)
        :param on_focus_change: callback when the editor gains or loses focus (*added in version 3.18.0*)
        :param on_viewport_change: callback when the visible line range changes (throttled to 100 ms) (*added in version 3.18.0*)
        :param on_geometry_change: callback when the editor or content size changes (throttled to 100 ms) (*added in version 3.18.0*)
        :param language: initial language of the editor (case-insensitive, default: ``None``)
        :param theme: initial theme of the editor (default: "basicLight")
        :param indent: string to use for indentation (any string consisting entirely of the same whitespace character, default: "    ")
        :param line_wrapping: whether to wrap lines (default: ``False``)
        :param highlight_whitespace: whether to highlight whitespace (default: ``False``)
        :param completions: list of ``CompletionItem`` dicts shown in the autocomplete dropdown next to the language's own completions; only ``label`` is required (default: ``None``, *added in version 4.2.0*)
        :param replace_language_completions: show ``completions`` (and words from the document, if enabled) instead of the language's own completions (default: ``False``, *added in version 4.2.0*)
        :param complete_words_in_document: also suggest words that appear elsewhere in the document (CodeMirror's ``completeAnyWord``, default: ``False``, *added in version 4.2.0*)
        :param completion_info_html: render the ``info`` side panel as sanitized HTML rather than plain text (default: ``False``, *added in version 4.2.0*)
        :param tooltip_class: CSS class added to the autocomplete popup, to style it with ``ui.add_css`` (default: ``None``, *added in version 4.2.0*)
        :param decorations: initial list of decoration specs applied to the editor;
            spec offsets (``from``/``to``/``position``) are Python ``str`` indices (default: ``None``, *added in version 3.17.0*)
        :param decoration_html: render the ``text`` field of replace/widget decorations as sanitized HTML rather than plain text (default: ``False``, *added in version 3.17.0*)
        :param line_anchors: initial ``{anchor_id: 1-indexed line}`` mapping of anchors tracking document positions through edits (default: ``None``, *added in version 3.16.0*)
        :param on_anchor_change: callback to be executed when tracked anchor positions change (default: ``None``, *added in version 3.16.0*)
        :param line_tooltips: initial mapping of 1-indexed line numbers to tooltip content (default: ``None``, *added in version 3.13.0*)
        :param line_tooltip_html: render tooltip content as sanitized HTML rather than plain text (default: ``False``, *added in version 3.13.0*)
        """
        super().__init__(value=_normalize_line_breaks(value), on_value_change=self._update_codepoints, keymap=keymap,
                         decorations=decorations, decoration_html=decoration_html,
                         line_anchors=line_anchors, on_anchor_change=on_anchor_change,
                         on_selection_change=on_selection_change, on_focus_change=on_focus_change,
                         on_viewport_change=on_viewport_change, on_geometry_change=on_geometry_change)
        self._codepoints = self._encode_codepoints(self.value or '')
        if on_change is not None:
            super().on_value_change(on_change)

        self._props['language'] = _resolve_language(language)
        self._props['theme'] = theme
        self._props['indent'] = indent
        self._props['line-wrapping'] = line_wrapping
        self._props['highlight-whitespace'] = highlight_whitespace
        self._props['completions'] = completions or []
        self._props['replace-language-completions'] = replace_language_completions
        self._props['complete-words-in-document'] = complete_words_in_document
        self._props['completion-info-html'] = completion_info_html
        self._props['tooltip-class'] = tooltip_class
        self._props['line-tooltips'] = line_tooltips or {}
        self._props['line-tooltip-html'] = line_tooltip_html
        self._update_method = 'setEditorValueFromProps'

    def reveal_line(self, line_number: int) -> None:
        """Scroll the editor so the given 1-indexed line is visible.

        A line outside the visible range ends up in the middle of the visible part of the editor.
        The surrounding page is only scrolled if the line would otherwise remain out of sight.
        A line number outside the document logs a warning and is ignored.

        :param line_number: 1-indexed line number to scroll into view

        *Added in version 3.18.0*
        """
        self.run_method('revealLine', line_number)

    @property
    def theme(self) -> str:
        """The current theme of the editor."""
        return self._props['theme']

    @theme.setter
    def theme(self, theme: SUPPORTED_THEMES) -> None:
        self._props['theme'] = theme

    def set_theme(self, theme: SUPPORTED_THEMES) -> Self:
        """Set the theme of the editor."""
        self._props['theme'] = theme
        return self

    @property
    def supported_themes(self) -> list[str]:
        """List of supported themes."""
        return list(get_args(SUPPORTED_THEMES))

    @property
    def language(self) -> str:
        """The current language of the editor."""
        return self._props['language']

    @language.setter
    def language(self, language: SUPPORTED_LANGUAGES | None = None) -> None:
        self._props['language'] = _resolve_language(language)

    def set_language(self, language: SUPPORTED_LANGUAGES | None = None) -> Self:
        """Set the language of the editor (case-insensitive)."""
        self._props['language'] = _resolve_language(language)
        return self

    @property
    def supported_languages(self) -> list[str]:
        """List of supported languages."""
        return list(get_args(SUPPORTED_LANGUAGES))

    @property
    def line_wrapping(self) -> bool:
        """Whether line wrapping is enabled

        *Added in version 3.2.0*
        """
        return self._props['line-wrapping']

    @line_wrapping.setter
    def line_wrapping(self, value: bool) -> None:
        self._props['line-wrapping'] = value

    def set_line_wrapping(self, value: bool) -> Self:
        """Set whether line wrapping is enabled.

        *Added in version 3.2.0*
        """
        self._props['line-wrapping'] = value
        return self

    @property
    def completions(self) -> list[CompletionItem]:
        """The current autocomplete entries shown in the dropdown.

        Each item is a ``CompletionItem`` dict; only ``label`` is required.
        Returns a copy.
        Reassign the property to update the editor (pass ``None`` or an empty list to remove all entries).

        *Added in version 4.2.0*
        """
        return list(self._props['completions'])

    @completions.setter
    def completions(self, completions: list[CompletionItem] | None) -> None:
        self._props['completions'] = completions or []
        self.update()

    def trigger_completion(self) -> None:
        """Open the autocomplete popup programmatically (equivalent to Ctrl-Space).

        *Added in version 4.2.0*
        """
        self.run_method('triggerCompletion')

    @property
    def line_tooltips(self) -> dict[int, str]:
        """Mapping of 1-indexed line numbers to tooltip content.

        *Added in version 3.13.0*
        """
        return self._props['line-tooltips']

    @line_tooltips.setter
    def line_tooltips(self, value: dict[int, str]) -> None:
        self._props['line-tooltips'] = value

    def _to_valid_value(self, value: str) -> str:
        return _normalize_line_breaks(value)

    def _event_args_to_value(self, e: GenericEventArguments) -> str:
        """The event contains a change set which is applied to the current value."""
        return self._apply_change_set(e.args['sections'], e.args['inserted'])

    @staticmethod
    def _encode_codepoints(doc: str) -> bytes:
        return b''.join(b'\0\1' if ord(c) > 0xFFFF else b'\1' for c in doc)

    def _update_codepoints(self) -> None:
        """Update ``self._codepoints`` as a concatenation of "1" for code points <=0xFFFF and "01" for code points >0xFFFF.

        This captures how many Unicode code points are encoded by each UTF-16 code unit.
        This is used to convert JavaScript string indices to Python by summing ``self._codepoints`` up to the JavaScript index.
        """
        if not self._send_update_on_value_change:
            return  # the update is triggered by the user and codepoints are updated incrementally
        self._codepoints = self._encode_codepoints(self.value or '')

    def _apply_change_set(self, sections: list[int], inserted: list[list[str]]) -> str:
        document = self.value or ''
        old_lengths = sections[::2]
        new_lengths = sections[1::2]
        end_positions = accumulate(old_lengths)
        document_parts: list[str] = []
        codepoint_parts: list[bytes] = []
        for end, old_len, new_len, insert in zip(
            end_positions, old_lengths, new_lengths, chain(inserted, repeat([])), strict=False,
        ):
            if new_len == -1:
                start = end - old_len
                py_start = self._codepoints[:start].count(1)
                py_end = py_start + self._codepoints[start:end].count(1)
                document_parts.append(document[py_start:py_end])
                codepoint_parts.append(self._codepoints[start:end])
            else:
                joined_insert = '\n'.join(insert)
                document_parts.append(joined_insert)
                codepoint_parts.append(self._encode_codepoints(joined_insert))
        self._codepoints = b''.join(codepoint_parts)
        return ''.join(document_parts)

    def _displayed_contents(self, *, only_visible: bool) -> list:
        return [*super()._displayed_contents(only_visible=only_visible), self._props.get(self.VALUE_PROP)]


def _normalize_line_breaks(value: str) -> str:
    """Use the line breaks of the CodeMirror document, which counts each of them as one character in its change sets."""
    return value.replace('\r\n', '\n').replace('\r', '\n') if value else value


def _resolve_language(language: SUPPORTED_LANGUAGES | None) -> SUPPORTED_LANGUAGES | None:
    if language is not None and language.lower() == 'jinja2':  # DEPRECATED: renamed in @codemirror/language-data 6.5.2
        helpers.warn_once('The CodeMirror language "Jinja2" is deprecated. Use "Jinja" instead.')
        return 'Jinja'
    return language
