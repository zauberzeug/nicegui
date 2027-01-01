from __future__ import annotations

import inspect
import math
from contextlib import suppress
from pathlib import Path
from typing import TYPE_CHECKING, Any
from weakref import WeakSet

from ... import helpers, optional_features
from ...element import Element
from ...events import GenericEventArguments
from ..mixins.value_element import ValueElement

optional_features.try_register('anywidget')

with suppress(ImportError):
    from comm import BaseComm

    class WidgetComm(BaseComm):
        """A minimal Comm object for hooking elements up to an Anywidget"""

        def __init__(self) -> None:
            super().__init__()
            self._elements: WeakSet[Element] = WeakSet()

        def add_element(self, element: Element) -> None:
            """Add an element to be notified about messages"""
            if self._closed:
                self.open()
            self._elements.add(element)

        def remove_element(self, element: Element) -> None:
            """Stop notifying an element"""
            self._elements.discard(element)
            if not self._elements:
                # No element using this comm anymore
                self.close()

        def publish_msg(self, msg_type: str, data: dict[str, Any] | None = None,
                        metadata: dict[str, Any] | None = None,
                        buffers: list[bytes] | None = None, **keys) -> None:
            if msg_type == 'comm_msg' and data and data.get('method') == 'custom':
                for element in self._elements:
                    element.run_method('handle_message', 'msg:custom', data['content'])
            if buffers:
                helpers.warn_once("NiceGUI doesn't support sending buffers to Anywidget.")

if TYPE_CHECKING:
    import anywidget

UNDEFINED = object()


class AnyWidget(ValueElement[Any], component='anywidget.js', dependencies=['lib/widget.js']):
    VALUE_PROP: str = 'traits'

    def __init__(self, widget: anywidget.AnyWidget, *, throttle: float = 0) -> None:
        """AnyWidget

        `anywidget <https://anywidget.dev/en/getting-started/>`_ is a library that allows you to
        embed arbitrary JavaScript widgets in a cross-frontend friendly manner.

        There are many publicly available examples of anywidget widgets
        in the `anywidget gallery <https://try.anywidget.dev/>`_, including
        `altair.JupyterChart <https://altair-viz.github.io/user_guide/interactions/jupyter_chart.html>`_,
        and `quak <https://github.com/manzt/quak>`_.

        Implementation: The ``nicegui.anywidget`` element takes an ``AnyWidget`` and observes all ``sync=True`` traits
        of the widget, triggering JS updates when the traits change.
        Conversely, changes on the frontend will be synced back to the widget,
        using ``ValueElement``'s handling to listen to changes on ``traits``.

        *Added in version 3.5.0*

        :param widget: the ``anywidget.AnyWidget`` to wrap
        :param throttle: minimum time (in seconds) between widget updates to Python (default: 0.0)
        """
        self._widget = widget
        if not isinstance(self._widget.comm, WidgetComm):
            if self._widget.comm is not None:
                self._widget.comm.close()
            self._widget.comm = WidgetComm()
        self._comm: WidgetComm = self._widget.comm
        self._comm.add_element(self)

        self._traits = widget.traits(sync=True)
        super().__init__(value=widget.get_state(self._traits), throttle=throttle)
        self._props['esm_content'] = _get_attribute(widget, '_esm')
        self._props['css_content'] = _get_attribute(widget, '_css')
        self._state_lock: dict | None = None  # only used while handling a value change from the client
        self.on('msg:custom', self._handle_custom_msg)
        widget.observe(self._observe_change, self._traits)

    def _observe_change(self, change: dict) -> None:
        """Observe a trait change and update the frontend (but avoid echoing same values back to the client)."""
        name = change['name']
        new = change['new']
        if self._state_lock is None:
            # we're not handling a value change from the client, so we send an update to the client
            self.run_method('update_trait', name, new)
        elif not _equal(self._state_lock.get(name, UNDEFINED), new):
            # an observer changed a trait to a new value, so we update the lock and send an update to the client
            self._state_lock[name] = new
            self.run_method('update_trait', name, new)

    def _handle_delete(self) -> None:
        self._widget.unobserve(self._observe_change, self._traits)
        self._comm.remove_element(self)
        super()._handle_delete()

    def _handle_value_change(self, value: Any) -> None:
        """Update the widget's state when the value changes from the frontend."""
        self._state_lock = value
        try:
            super()._handle_value_change(value)
            state = self._widget.get_state(self._traits)
            for key, value_ in value.items():
                if state[key] != value_:
                    setattr(self._widget, key, value_)
        finally:
            self._state_lock = None

    def _handle_custom_msg(self, event: GenericEventArguments) -> None:
        self._comm.handle_msg({'content': {'data': {'method': 'custom', 'content': event.args}}, 'buffers': []})


def _get_attribute(obj: object, name: str) -> str:
    """Extract the attribute's content, reading if it is a path to a file."""
    content = getattr(obj, name, '')
    if callable(content) and not inspect.isclass(content):  # content is a property function
        content = content()
    assert isinstance(content, (str, Path)), f'Attribute {name} is not a string or Path'
    if helpers.is_file(content):
        content = Path(content).read_text(encoding='utf8')
    assert isinstance(content, str), f'Attribute {name} is a Path but does not exist'
    return content


def _equal(a: Any, b: Any) -> bool:
    """Check if two values are equal, considering NaN as equal."""
    if a == b:
        return True
    try:
        return math.isnan(a) and math.isnan(b)
    except TypeError:
        return False
