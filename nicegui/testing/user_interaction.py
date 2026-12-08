from __future__ import annotations

from typing import TYPE_CHECKING, Any, Generic, Self, TypeVar

from nicegui import events, helpers, ui
from nicegui.elements.mixins.disableable_element import DisableableElement
from nicegui.elements.mixins.value_element import ValueElement

if TYPE_CHECKING:
    from .user import User

T = TypeVar('T', bound=ui.element)


def _accordion_siblings(tree: ui.tree, node: dict) -> set[str]:
    """Keys QTree collapses when ``node`` expands with the ``accordion`` prop: its expandable siblings (any root node)."""
    NODE_KEY = tree.props['node-key']
    CHILDREN_KEY = tree.props['children-key']

    def find(level: list[dict], is_root: bool) -> set[str] | None:
        if node in level:
            return {n[NODE_KEY] for n in level
                    if n is not node and NODE_KEY in n and (is_root or (not n.get('disabled') and n.get('expandable') is not False))}
        return next((found for n in level if (found := find(n.get(CHILDREN_KEY, []), False)) is not None), None)

    return find(tree.props['nodes'], True) or set()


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
                    _NOT_FOUND = object()
                    if isinstance(element.options, dict):
                        target_value = next((k for k, v in element.options.items() if v == self.target), _NOT_FOUND)
                    else:
                        target_value = self.target if self.target in element._values else _NOT_FOUND  # pylint: disable=protected-access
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

            elif isinstance(element, ui.radio):
                if isinstance(element.options, dict):
                    target_value = next((k for k, v in element.options.items() if v == self.target), '')
                else:
                    target_value = self.target
                element.value = target_value

            elif isinstance(element, ui.tab):
                element.tabs.value = element.props['name']
                self._dispatch_event(element, 'click')

            elif isinstance(element, (ui.checkbox, ui.switch)):
                element.value = not element.value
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
                                siblings = _accordion_siblings(element, target)
                                expanded = [key for key in expanded if key not in siblings]
                            expanded.append(target_key)
                        self._dispatch_event(element, 'update:expanded', expanded)

            else:
                self._dispatch_event(element, 'click')

        return self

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
