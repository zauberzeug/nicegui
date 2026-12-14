from __future__ import annotations

from typing import TYPE_CHECKING, Any, Generic, Self, TypeVar

from nicegui import events, helpers, ui
from nicegui.elements.mixins.disableable_element import DisableableElement
from nicegui.elements.mixins.value_element import ValueElement

if TYPE_CHECKING:
    from .user import User

T = TypeVar('T', bound=ui.element)

_NOT_FOUND = object()


def _boolean_prop(value: Any) -> bool:
    """Interpret a Quasar Boolean prop, which is false for ``False`` and the string ``"false"``."""
    return value is not False and not (isinstance(value, str) and value.strip().lower() == 'false')


class UserInteraction(Generic[T]):

    def __init__(self, user: User, elements: set[T], target: str | type[T] | None) -> None:
        """Interaction object of the simulated user.

        This will be returned by the ``find`` method of the ``user`` fixture in pytests.
        It can be used to perform interaction with the found elements.
        """
        self.user = user
        for element in elements:
            assert isinstance(element, ui.element)
        self.elements = elements
        self.target = target

    def trigger(self, event: str, args: Any = None) -> Self:
        """Trigger the given event on the elements selected by the simulated user.

        :param event: the event type to trigger (e.g. "keydown.enter", "click", ...)
        :param args: optional event arguments to pass to the handler (default: ``None``)
        """
        if args is None:
            args = {}
        event_type = helpers.event_type_to_camel_case(event)  # like `Element.on` stores it
        assert self.user.client
        with self.user.client:
            for element in self.elements:
                if isinstance(element, ui.input) and event == 'keydown.tab':
                    autocomplete: list[str] = element.props['_autocomplete']
                    for option in autocomplete:
                        if option.startswith(element.value):
                            element.value = option
                            break

                self._dispatch_event(element, event_type, args)
        return self

    def type(self, text: str) -> Self:
        """Type the given text into the selected elements.

        Note: All elements must have a ``value`` attribute.
        """
        assert self.user.client
        with self.user.client:
            for element in self.elements:
                if isinstance(element, DisableableElement) and not element.enabled:
                    continue
                if isinstance(element, ui.number):
                    current = element._value_to_model_value(element.value) or ''  # pylint: disable=protected-access
                    element.value = float(current + text)
                elif isinstance(element, (ui.input, ui.editor, ui.codemirror)):
                    element.value = (element.value or '') + text
                else:
                    raise TypeError(f'Element of type {type(element)} does not support typing')
        return self

    def click(self) -> Self:
        """Click the selected elements."""
        if not (enabled_elements := [e for e in self.elements if not isinstance(e, DisableableElement) or e.enabled]):
            return self
        element = min(enabled_elements, key=lambda e: e.id)  # deterministically pick the element with the lowest ID

        assert self.user.client
        with self.user.client:
            if isinstance(element, ui.link):
                self._dispatch_event(element, 'click')
                self.user.navigate.to(element.props.get('href', '#'))

            elif isinstance(element, ui.select):
                if element.is_showing_popup:
                    target_value = self._find_option(element)
                    if target_value is not _NOT_FOUND:
                        # User clicked on a valid option: update the value and close the popup
                        if element.multiple:
                            if target_value in element.value:
                                element.value = [v for v in element.value if v != target_value]
                            else:
                                element.value = [*element.value, target_value]
                        else:
                            element.value = target_value
                            element._is_showing_popup = False  # pylint: disable=protected-access
                    else:
                        # User clicked the select itself (not a valid option): just close the popup
                        element._is_showing_popup = False  # pylint: disable=protected-access
                        self._dispatch_event(element, 'click')
                else:
                    element._is_showing_popup = True  # pylint: disable=protected-access
                    self._dispatch_event(element, 'click')

            elif isinstance(element, (ui.radio, ui.toggle)):
                target_value = self._find_option(element)
                if target_value is not _NOT_FOUND:  # a click next to the options keeps the value
                    is_clearing = isinstance(element, ui.toggle) and element.props.get('clearable', False)
                    element.value = None if is_clearing and element.value == target_value else target_value
                self._dispatch_event(element, 'click')

            elif isinstance(element, ui.tab):
                element.tabs.value = element.props['name']
                self._dispatch_event(element, 'click')

            elif isinstance(element, (ui.checkbox, ui.switch, ui.fab)):
                element.value = not element.value
                self._dispatch_event(element, 'click')

            elif isinstance(element, ui.expansion):
                if not _boolean_prop(element.props.get('expand-icon-toggle', False)):
                    element.value = not element.value
                    if element.value and (group := element.props.get('group')) is not None:
                        for other in list(self.user.client.elements.values()):
                            if isinstance(other, ui.expansion) and other is not element \
                                    and other.props.get('group') == group:
                                other.value = False
                self._dispatch_event(element, 'click')

            elif isinstance(element, ui.dropdown_button):
                if not _boolean_prop(element.props.get('split', False)):
                    element.value = not element.value
                self._dispatch_event(element, 'click')

            elif isinstance(element, ui.chip) and 'selected' in element.props:
                element.set_selected(not element.selected)
                self._dispatch_event(element, 'click')

            elif isinstance(element, ui.fab_action):
                if element.fab is not None:
                    element.fab.value = False  # auto_close=False re-opens it in the click handler
                self._dispatch_event(element, 'click')

            elif isinstance(element, ui.step):
                stepper = element.stepper
                if _boolean_prop(stepper.props.get('header-nav', True)) \
                        and _boolean_prop(element.props.get('header-nav', True)):
                    stepper.value = element.props['name']
                self._dispatch_event(element, 'click')

            elif isinstance(element, ui.tree) and isinstance(self.target, str):
                NODE_KEY = element.props.get('node-key')
                LABEL_KEY = element.props.get('label-key')
                CHILDREN_KEY = element.props.get('children-key')
                target = next((
                    node
                    for node in element.nodes(visible=True)
                    if self.target == node.get(LABEL_KEY)
                ), None)
                if target is not None and target.get(NODE_KEY) is not None and not target.get('disabled'):
                    target_key = target[NODE_KEY]
                    # QTree selects on label click (only the arrow expands) unless the node is not selectable
                    if 'selected' in element.props and target.get('selectable') is not False:
                        selected = None if element.props['selected'] == target_key else target_key
                        if selected is not None or not element.props.get('no-selection-unset'):
                            self._dispatch_event(element, 'update:selected', selected)
                    elif target.get(CHILDREN_KEY) and target.get('expandable') is not False:
                        expanded = list(element.props.get('expanded', []))
                        if target_key in expanded:
                            expanded.remove(target_key)
                        else:
                            if element.props.get('accordion'):
                                # QTree collapses the expandable siblings, on root level all of them
                                parent = next((n for n in element.nodes() if target in n.get(CHILDREN_KEY, [])), None)
                                siblings = parent[CHILDREN_KEY] if parent is not None else element.props['nodes']
                                collapsing = {n.get(NODE_KEY) for n in siblings if n is not target and
                                              (parent is None or (not n.get('disabled') and n.get('expandable') is not False))}
                                expanded = [key for key in expanded if key not in collapsing]
                            expanded.append(target_key)
                        self._dispatch_event(element, 'update:expanded', expanded)

            else:
                self._close_auto_closing_dropdown(element)
                self._dispatch_event(element, 'click')

        return self

    def _close_auto_closing_dropdown(self, element: ui.element) -> None:
        """Close a dropdown button whose item was clicked and that closes on item clicks."""
        chain = [element, *element.ancestors()]
        for index, ancestor in enumerate(chain):
            if isinstance(ancestor, ui.dropdown_button):
                if any(isinstance(e, ui.item) for e in chain[:index]) and ancestor.props.get('auto-close'):
                    ancestor.value = False
                return

    def _find_option(self, element: ui.select | ui.radio | ui.toggle) -> Any:
        """Return the value of the option whose label, as ``find`` reads it, is the clicked text."""
        values, labels = element._values, element._labels  # pylint: disable=protected-access
        return next((v for v, label in zip(values, labels, strict=True) if str(label) == self.target), _NOT_FOUND)

    def _dispatch_event(self, element: ui.element, event_type: str, args: Any = None) -> None:
        assert self.user.client
        for listener in element._event_listeners.values():  # pylint: disable=protected-access
            if listener.type != event_type:
                continue
            event_arguments = events.GenericEventArguments(sender=element, client=self.user.client, args=args)
            events.handle_event(listener.handler, event_arguments)
            if element.is_deleted:
                break

    def clear(self) -> Self:
        """Clear the selected elements.

        Note: All elements must have a ``value`` attribute.
        """
        assert self.user.client
        with self.user.client:
            for element in self.elements:
                if isinstance(element, DisableableElement) and not element.enabled:
                    continue
                assert isinstance(element, ValueElement)
                element.value = '' if isinstance(
                    element, (ui.input, ui.date_input, ui.time_input, ui.color_input)) else None
        return self
