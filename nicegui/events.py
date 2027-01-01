from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, nullcontext
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Generic, Literal, TypeAlias, TypeVar, cast

from . import background_tasks, core, helpers
from .slot import Slot

if TYPE_CHECKING:
    from .client import Client
    from .element import Element
    from .elements.slide_item import SlideSide
    from .elements.upload_files import FileUpload
    from .observables import ObservableCollection


@dataclass(kw_only=True, slots=True)
class EventArguments:
    pass


@dataclass(kw_only=True, slots=True)
class NativeEventArguments(EventArguments):
    type: str
    args: dict[str, Any]


@dataclass(kw_only=True, slots=True)
class ObservableChangeEventArguments(EventArguments):
    sender: ObservableCollection


@dataclass(kw_only=True, slots=True)
class UiEventArguments(EventArguments):
    sender: Element
    client: Client


@dataclass(kw_only=True, slots=True)
class GenericEventArguments(UiEventArguments):
    args: Any


@dataclass(kw_only=True, slots=True)
class ClickEventArguments(UiEventArguments):
    pass


@dataclass(kw_only=True, slots=True)
class SlideEventArguments(UiEventArguments):
    side: SlideSide


@dataclass(kw_only=True, slots=True)
class EChartComponentClickEventArguments(UiEventArguments):
    component_type: str
    name: str | None


@dataclass(kw_only=True, slots=True)
class EChartPointClickEventArguments(UiEventArguments):
    component_type: str
    name: str
    series_type: str
    series_index: int
    series_name: str
    data_index: int
    data: float | int | str
    data_type: str | None
    value: float | int | list


@dataclass(kw_only=True, slots=True)
class MermaidNodeClickEventArguments(UiEventArguments):
    node_id: str


@dataclass(kw_only=True, slots=True)
class SceneClickHit:
    object_id: str
    object_name: str
    x: float
    y: float
    z: float


@dataclass(kw_only=True, slots=True)
class SceneClickEventArguments(ClickEventArguments):
    click_type: str
    button: int
    alt: bool
    ctrl: bool
    meta: bool
    shift: bool
    hits: list[SceneClickHit]


@dataclass(kw_only=True, slots=True)
class SceneDragEventArguments(ClickEventArguments):
    type: Literal['dragstart', 'dragend']
    object_id: str
    object_name: str
    x: float
    y: float
    z: float


@dataclass(kw_only=True, slots=True)
class ColorPickEventArguments(UiEventArguments):
    color: str


@dataclass(kw_only=True, slots=True)
class MouseEventArguments(UiEventArguments):
    type: str
    image_x: float
    image_y: float
    button: int
    buttons: int
    alt: bool
    ctrl: bool
    meta: bool
    shift: bool


@dataclass(kw_only=True, slots=True)
class JoystickEventArguments(UiEventArguments):
    action: str
    x: float | None = None
    y: float | None = None


@dataclass(kw_only=True, slots=True)
class UploadEventArguments(UiEventArguments):
    file: FileUpload


@dataclass(kw_only=True, slots=True)
class MultiUploadEventArguments(UiEventArguments):
    files: list[FileUpload]


ValueT = TypeVar('ValueT')


@dataclass(kw_only=True, slots=True)
class ValueChangeEventArguments(UiEventArguments, Generic[ValueT]):
    value: ValueT
    previous_value: ValueT


@dataclass(kw_only=True, slots=True)
class CodeMirrorAnchorChangeEventArguments(UiEventArguments):
    anchors: dict[str, int]  # mapping of anchor id to its current 1-indexed line, as reported by the browser


@dataclass(kw_only=True, slots=True)
class TableSelectionEventArguments(UiEventArguments):
    selection: list[Any]


@dataclass(frozen=True, kw_only=True, slots=True)
class CodeMirrorSelectionRange:
    anchor: int  # str index into the value where the selection started
    head: int  # str index into the value where the cursor is

    @property
    def from_(self) -> int:
        """The lower end of the range (CodeMirror's ``from``)."""
        return min(self.anchor, self.head)

    @property
    def to(self) -> int:
        """The upper end of the range."""
        return max(self.anchor, self.head)

    @property
    def empty(self) -> bool:
        """Whether the range is a bare cursor."""
        return self.anchor == self.head


@dataclass(kw_only=True, slots=True)
class CodeMirrorSelectionChangeEventArguments(UiEventArguments):
    ranges: list[CodeMirrorSelectionRange]
    main_index: int

    @property
    def main(self) -> CodeMirrorSelectionRange:
        """The main selection range (``ranges[main_index]``)."""
        return self.ranges[self.main_index]


@dataclass(kw_only=True, slots=True)
class CodeMirrorFocusChangeEventArguments(UiEventArguments):
    focused: bool


@dataclass(kw_only=True, slots=True)
class CodeMirrorViewportChangeEventArguments(UiEventArguments):
    from_line: int
    to_line: int


@dataclass(kw_only=True, slots=True)
class CodeMirrorGeometryChangeEventArguments(UiEventArguments):
    width: int
    height: int
    content_height: int


@dataclass(kw_only=True, slots=True)
class TreeLazyLoadEventArguments(UiEventArguments):
    node: dict
    key: str


@dataclass(kw_only=True, slots=True)
class KeyboardAction:
    keydown: bool
    keyup: bool
    repeat: bool


@dataclass(kw_only=True, slots=True)
class KeyboardModifiers:
    alt: bool
    ctrl: bool
    meta: bool
    shift: bool

    def __iter__(self) -> Iterator[bool]:
        return iter([self.alt, self.ctrl, self.meta, self.shift])

    def __len__(self) -> int:
        return sum(self)


@dataclass(kw_only=True, slots=True)
class KeyboardKey:
    name: str
    code: str
    location: int

    def __eq__(self, other: object) -> bool:
        if isinstance(other, str):
            return other in {self.name, self.code}
        if isinstance(other, KeyboardKey):
            return (self.name, self.code, self.location) == (other.name, other.code, other.location)
        return False

    def __hash__(self) -> int:
        return hash((self.name, self.code, self.location))

    def __repr__(self):
        return str(self.name)

    @property
    def is_cursorkey(self) -> bool:
        """Whether the key is a cursor key (arrow keys)."""
        return self.name.startswith('Arrow')

    @property
    def number(self) -> int | None:
        """Integer value of a number key."""
        if self.code.startswith('Digit'):
            return int(self.code[len('Digit'):])
        if self.code.startswith('Numpad') and self.name.isdecimal():  # e.g. "ArrowLeft" if NumLock is off
            return int(self.name)
        return None

    @property
    def backspace(self) -> bool:
        """Whether the key is the backspace key."""
        return self.name == 'Backspace'

    @property
    def tab(self) -> bool:
        """Whether the key is the tab key."""
        return self.name == 'Tab'

    @property
    def enter(self) -> bool:
        """Whether the key is the enter key."""
        return self.name == 'Enter'

    @property
    def shift(self) -> bool:
        """Whether the key is the shift key."""
        return self.name == 'Shift'

    @property
    def control(self) -> bool:
        """Whether the key is the control key."""
        return self.name == 'Control'

    @property
    def alt(self) -> bool:
        """Whether the key is the alt key."""
        return self.name == 'Alt'

    @property
    def pause(self) -> bool:
        """Whether the key is the pause key."""
        return self.name == 'Pause'

    @property
    def caps_lock(self) -> bool:
        """Whether the key is the caps lock key."""
        return self.name == 'CapsLock'

    @property
    def escape(self) -> bool:
        """Whether the key is the escape key."""
        return self.name == 'Escape'

    @property
    def space(self) -> bool:
        """Whether the key is the space key."""
        return self.name == ' '

    @property
    def page_up(self) -> bool:
        """Whether the key is the page up key."""
        return self.name == 'PageUp'

    @property
    def page_down(self) -> bool:
        """Whether the key is the page down key."""
        return self.name == 'PageDown'

    @property
    def end(self) -> bool:
        """Whether the key is the end key."""
        return self.name == 'End'

    @property
    def home(self) -> bool:
        """Whether the key is the home key."""
        return self.name == 'Home'

    @property
    def arrow_left(self) -> bool:
        """Whether the key is the arrow left key."""
        return self.name == 'ArrowLeft'

    @property
    def arrow_up(self) -> bool:
        """Whether the key is the arrow up key."""
        return self.name == 'ArrowUp'

    @property
    def arrow_right(self) -> bool:
        """Whether the key is the arrow right key."""
        return self.name == 'ArrowRight'

    @property
    def arrow_down(self) -> bool:
        """Whether the key is the arrow down key."""
        return self.name == 'ArrowDown'

    @property
    def print_screen(self) -> bool:
        """Whether the key is the print screen key."""
        return self.name == 'PrintScreen'

    @property
    def insert(self) -> bool:
        """Whether the key is the insert key."""
        return self.name == 'Insert'

    @property
    def delete(self) -> bool:
        """Whether the key is the delete key."""
        return self.name == 'Delete'

    @property
    def meta(self) -> bool:
        """Whether the key is the meta key."""
        return self.name == 'Meta'

    @property
    def f1(self) -> bool:
        """Whether the key is the F1 key."""
        return self.name == 'F1'

    @property
    def f2(self) -> bool:
        """Whether the key is the F2 key."""
        return self.name == 'F2'

    @property
    def f3(self) -> bool:
        """Whether the key is the F3 key."""
        return self.name == 'F3'

    @property
    def f4(self) -> bool:
        """Whether the key is the F4 key."""
        return self.name == 'F4'

    @property
    def f5(self) -> bool:
        """Whether the key is the F5 key."""
        return self.name == 'F5'

    @property
    def f6(self) -> bool:
        """Whether the key is the F6 key."""
        return self.name == 'F6'

    @property
    def f7(self) -> bool:
        """Whether the key is the F7 key."""
        return self.name == 'F7'

    @property
    def f8(self) -> bool:
        """Whether the key is the F8 key."""
        return self.name == 'F8'

    @property
    def f9(self) -> bool:
        """Whether the key is the F9 key."""
        return self.name == 'F9'

    @property
    def f10(self) -> bool:
        """Whether the key is the F10 key."""
        return self.name == 'F10'

    @property
    def f11(self) -> bool:
        """Whether the key is the F11 key."""
        return self.name == 'F11'

    @property
    def f12(self) -> bool:
        """Whether the key is the F12 key."""
        return self.name == 'F12'


@dataclass(kw_only=True, slots=True)
class KeyEventArguments(UiEventArguments):
    action: KeyboardAction
    key: KeyboardKey
    modifiers: KeyboardModifiers


@dataclass(kw_only=True, slots=True)
class ScrollEventArguments(UiEventArguments):
    vertical_position: float
    vertical_percentage: float
    vertical_size: float
    vertical_container_size: float
    horizontal_position: float
    horizontal_percentage: float
    horizontal_size: float
    horizontal_container_size: float


@dataclass(kw_only=True, slots=True)
class JsonEditorSelectEventArguments(UiEventArguments):
    selection: dict


@dataclass(kw_only=True, slots=True)
class JsonEditorChangeEventArguments(UiEventArguments):
    content: dict
    errors: dict = field(default_factory=dict)


@dataclass(kw_only=True, slots=True)
class XtermBellEventArguments(UiEventArguments):
    pass


@dataclass(kw_only=True, slots=True)
class XtermDataEventArguments(UiEventArguments):
    data: str


@dataclass(kw_only=True, slots=True)
class XtermResizeEventArguments(UiEventArguments):
    cols: int
    rows: int


@dataclass(kw_only=True, slots=True)
class SortableEventArguments(UiEventArguments):
    item: Element
    source: Element
    target: Element
    old_index: int
    new_index: int


@dataclass(kw_only=True, slots=True)
class CodeMirrorKeyBindingEventArguments(UiEventArguments):
    key: str


EventT = TypeVar('EventT', bound=EventArguments)
Handler: TypeAlias = Callable[[EventT], Any] | Callable[[], Any]


def handle_event(handler: Handler[EventT] | None, arguments: EventT, *, expect_args: bool | None = None) -> None:
    """Call the given event handler.

    The handler is called within the context of the parent slot of the sender.
    If the handler returns an awaitable, it is scheduled as a background task.
    If the handler expects arguments, the arguments are passed to the handler.
    Exceptions are caught and handled globally.

    :param handler: the event handler
    :param arguments: the event arguments
    :param expect_args: whether the handler expects the arguments to be passed
        (default: ``None`` meaning auto-detected from the handler's signature;
        pass a pre-resolved bool to skip the per-call signature introspection, *added in version 3.15.0*)
    """
    if handler is None:
        return
    try:
        parent_slot: Slot | nullcontext
        client_context: AbstractContextManager
        if isinstance(arguments, UiEventArguments):
            parent_slot = arguments.sender.parent_slot or arguments.sender.client.layout.default_slot
            client_context = arguments.client
        else:
            parent_slot = nullcontext()
            client_context = nullcontext()

        with client_context, parent_slot:
            try:
                if expect_args is None:
                    expect_args = helpers.expects_arguments(handler)
                if expect_args:
                    result = cast(Callable[[EventT], Any], handler)(arguments)
                else:
                    result = cast(Callable[[], Any], handler)()
            except Exception as e:
                core.app.handle_exception(e)
                return
        if helpers.should_await(result):
            background_tasks.create_or_defer(result, name=str(handler), context=parent_slot)
    except Exception as e:
        core.app.handle_exception(e)
