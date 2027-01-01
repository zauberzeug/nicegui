from __future__ import annotations

from itertools import takewhile
from typing import TYPE_CHECKING, Any, Generic, Self, TypeVar

from nicegui import events, helpers, ui
from nicegui.elements.mixins.disableable_element import DisableableElement
from nicegui.elements.mixins.value_element import ValueElement

if TYPE_CHECKING:
    from .user import User

T = TypeVar('T', bound=ui.element)

_NOT_FOUND = object()


def _without_modifiers(event_type: str) -> str:
    """Remove the modifiers which make no difference to whether the browser calls the event handler."""
    return '.'.join(word for word in event_type.split('.') if word not in {'stop', 'prevent'})


def _has_click_modifier(element: ui.element, modifier: str) -> bool:
    return any(_without_modifiers(listener.type) == 'click' and modifier in listener.type.split('.')
               for listener in element._event_listeners.values())  # pylint: disable=protected-access


def _anchored_menu(element: ui.element, *, context: bool = False) -> Any | None:
    """Return the menu which the browser opens when the given element is clicked or, with ``context``, right-clicked.

    Such a click reaches the parents of the element as well and is handled by the nearest menu only.
    """
    if not context and isinstance(element, (ui.checkbox, ui.switch, ui.radio, ui.dropdown_button, ui.tree)):
        return None  # these elements keep their clicks to themselves
    # the browser moves menus and popups out of their parents, so a click inside does not reach the elements around them
    overlays = (ui.menu, ui.context_menu, ui.popup, ui.dropdown_button)
    is_overlay = isinstance(element, (ui.menu, ui.context_menu, ui.popup))
    ancestors = [] if is_overlay else takewhile(lambda e: not isinstance(e, overlays), element.ancestors())
    for parent in (element, *ancestors):
        if not context and isinstance(parent, DisableableElement) and not parent.enabled:
            return None  # a disabled element swallows clicks, but not right-clicks
        if parent is element and isinstance(element, (ui.expansion, ui.fab, ui.step)):
            continue  # a click on their header does not reach their content
        for child in parent.default_slot.children:
            if isinstance(child, (ui.menu, ui.context_menu, ui.popup)) and bool(child.props.get('context-menu')) == context \
                    and not child.props.get('no-parent-event') and child.props.get('target', True) is True:
                return child
        if not context and _has_click_modifier(parent, 'stop'):
            return None
    return None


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
                if isinstance(element, ui.input) and element.enabled and event == 'keydown.tab' and element.value:
                    autocomplete: list[str] = element.props['_autocomplete']
                    for option in autocomplete:
                        if option.lower().startswith(element.value.lower()):  # like "shadowText" in input.js
                            element.value += option[len(element.value):]
                            break

                if event_type.split('.', maxsplit=1)[0] == 'contextmenu' and (context_menu := _anchored_menu(element, context=True)):
                    context_menu.open()
                handles_event = element._handles_event_while_ignoring(event_type)  # pylint: disable=protected-access
                if element.is_ignoring_events and not handles_event:
                    continue  # like `Client.handle_event`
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
                elif isinstance(element, (ui.input, ui.editor, ui.codemirror,
                                          ui.date_input, ui.time_input, ui.color_input)):
                    element.value = (element.value or '') + text
                else:
                    raise TypeError(f'Element of type {type(element)} does not support typing')
        return self

    def click(self) -> Self:
        """Click the selected elements."""
        if not (enabled_elements := [e for e in self.elements if not isinstance(e, DisableableElement) or e.enabled]):
            return self
        element = min(enabled_elements, key=lambda e: e.id)  # deterministically pick the element with the lowest ID

        # the browser moves menus and popups out of their parents, so a click inside does not reach the elements around them
        overlays = (ui.menu, ui.context_menu, ui.popup)
        ancestors = list(takewhile(lambda e: not isinstance(e, overlays), element.ancestors()))
        dropdown = next((e for e in ancestors if isinstance(e, ui.dropdown_button)), None)

        # the click passes through the parents up to a "click.stop" listener, but a link is only held back by "click.prevent"
        path: list[ui.element] = [element]
        is_option = isinstance(element, ui.select) and element.is_showing_popup and \
            self._find_option(element) is not _NOT_FOUND
        is_split = isinstance(element, ui.dropdown_button) and element.props.get('split')
        # these keep their clicks
        if not is_option and not is_split and not isinstance(element, (*overlays, ui.checkbox, ui.switch, ui.radio, ui.tree)):
            parents = takewhile(lambda e: e is not dropdown and not isinstance(e, (ui.dialog, ui.teleport, ui.checkbox, ui.switch)) and
                                not (isinstance(e, ui.button) and e.props.get('disable')), ancestors)
            # an expansion ignores clicks on its content and an input field those on the content of its slots
            path += (e for e in parents if not isinstance(e, (ui.expansion, ui.input, ui.number, ui.select, ui.input_chips,
                                                              ui.date_input, ui.time_input, ui.color_input)))
        stop = next((i for i, e in enumerate(path, start=1) if _has_click_modifier(e, 'stop')), None)
        is_prevented = any(_has_click_modifier(e, 'prevent') for e in path[:stop])
        link = next((e for e in path if isinstance(e, ui.link) and not is_prevented), None)

        assert self.user.client
        with self.user.client:
            # the browser toggles this menu itself, independent of what the click handlers below do with it
            menu = _anchored_menu(element)
            menu_value = menu is not None and not menu.value

            if isinstance(element, ui.select):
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

            elif isinstance(element, (ui.checkbox, ui.switch, ui.fab)):
                element.value = not element.value
                self._dispatch_event(element, 'click')

            elif isinstance(element, ui.expansion):
                if not element.props.get('expand-icon-toggle'):  # with this prop the header is not clickable at all
                    element.value = not element.value
                    if element.value and (group := element.props.get('group')) is not None:
                        for other in list(self.user.client.elements.values()):
                            if isinstance(other, ui.expansion) and other is not element \
                                    and other.enabled and other.props.get('group') == group:
                                other.value = False
                    self._dispatch_event(element, 'click')

            elif isinstance(element, ui.dropdown_button):
                # QBtnDropdown emits the click first and updates its value when the menu is shown or hidden;
                # the main button of a split dropdown button never opens the menu, it only closes it
                self._dispatch_event(element, 'click')
                if not element.is_deleted:
                    element.value = False if element.props.get('split') else not element.value

            elif isinstance(element, ui.fab_action):
                if element.fab is not None:
                    element.fab.value = False  # auto_close=False re-opens it in the click handler
                self._dispatch_event(element, 'click')

            elif isinstance(element, ui.step):
                # QStepper needs the "header-nav" prop to be exactly true, on QStep it is true by default
                if element.stepper.props.get('header-nav') is True and element.props.get('header-nav', True) is True:
                    element.stepper.value = element.props['name']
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
                                parent = next((n for n in element.nodes()
                                               if target in (n.get(CHILDREN_KEY) or [])), None)
                                siblings = parent[CHILDREN_KEY] if parent is not None else element.props['nodes']
                                collapsing = {n.get(NODE_KEY) for n in siblings if n is not target and
                                              (parent is None or (not n.get('disabled') and n.get('expandable') is not False))}
                                expanded = [key for key in expanded if key not in collapsing]
                            expanded.append(target_key)
                        self._dispatch_event(element, 'update:expanded', expanded)

            else:
                self._select_and_dispatch_click(element)

            # a click on the content of an element, like the text of an item, is a click on the element as well
            for ancestor in path[1:stop]:
                if not ancestor.is_ignoring_events and not ancestor.is_deleted:
                    self._select_and_dispatch_click(ancestor)

            if link is not None:
                self.user.navigate.to(link.props.get('href', '#'))

            # a dropdown button with auto-close closes after any click inside its menu
            if dropdown is not None and not dropdown.is_deleted and dropdown.props.get('auto-close'):
                dropdown.value = False

            # a menu with auto-close closes after any click inside it, together with the menus, popups and dropdown buttons
            # around it, up to the next dialog or menu with separate-close-popup (like "closePortalMenus" in Quasar)
            inner_menu = next((e for e in element.ancestors() if isinstance(e, overlays)), None)
            if isinstance(inner_menu, (ui.menu, ui.context_menu)) and inner_menu.props.get('auto-close'):
                for outer in takewhile(lambda e: not isinstance(e, ui.dialog), (inner_menu, *inner_menu.ancestors())):
                    if isinstance(outer, (*overlays, ui.dropdown_button)) and not outer.is_deleted:
                        outer.close()
                        if outer.props.get('separate-close-popup'):
                            break

            if menu is not None and not menu.is_deleted:
                menu.value = menu_value

        return self

    def _find_option(self, element: ui.select | ui.radio | ui.toggle) -> Any:
        """Return the value of the option whose label, as ``find`` reads it, is the clicked text."""
        values, labels = element._values, element._labels  # pylint: disable=protected-access
        return next((v for v, label in zip(values, labels, strict=True) if str(label) == self.target), _NOT_FOUND)

    def _select_and_dispatch_click(self, element: ui.element) -> None:
        """Dispatch a click after switching to the element if it is a tab or toggling it if it is a selectable chip."""
        if isinstance(element, ui.tab):
            element.tabs.value = element.props['name']
        elif isinstance(element, ui.chip):
            self._dispatch_event(element, 'update:selected', not element.selected)  # ignored if not selectable
        self._dispatch_event(element, 'click')

    def _dispatch_event(self, element: ui.element, event_type: str, args: Any = None) -> None:
        assert self.user.client
        # snapshot, because a handler might register another listener on the element
        for listener in list(element._event_listeners.values()):  # pylint: disable=protected-access
            if event_type not in {listener.type, _without_modifiers(listener.type)}:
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
                if isinstance(element, ui.input_chips) or (isinstance(element, ui.select) and element.multiple):
                    element.value = []
                elif isinstance(element, (ui.input, ui.date_input, ui.time_input, ui.color_input,
                                          ui.editor, ui.codemirror)):
                    element.value = ''
                else:
                    element.value = None
        return self
