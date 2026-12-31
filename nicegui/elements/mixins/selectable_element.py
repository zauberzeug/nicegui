from collections.abc import Callable
from typing import Any, Self, cast

from ...binding import BindableProperty, bind, bind_from, bind_to
from ...element import Element
from ...events import Handler, ValueChangeEventArguments, handle_event


class SelectableElement(Element):
    selected = BindableProperty(
        on_change=lambda sender, selected: cast(Self, sender)._handle_selection_change(selected))  # pylint: disable=protected-access

    def __init__(self, *,
                 selectable: bool,
                 selected: bool,
                 on_selection_change: Handler[ValueChangeEventArguments[bool]] | None = None,
                 **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self._selection_change_handlers: list[Handler[ValueChangeEventArguments[bool]]] = []
        if on_selection_change:
            self.on_selection_change(on_selection_change)
        self._selectable = selectable
        self.selected = selected
        self._update_selected_prop()
        if selectable:
            # apply the new prop immediately on the client so a quick second click does not start from the old state (#6652)
            self.on('update:selected', lambda e: self.set_selected(e.args),
                    js_handler=f'(value) => {{ mounted_app.elements[{self.id}].props["selected"] = value; emit(value); }}')

    def on_selection_change(self, callback: Handler[ValueChangeEventArguments[bool]]) -> Self:
        """Add a callback to be invoked when the selection state changes."""
        self._selection_change_handlers.append(callback)
        return self

    def bind_selected_to(self,
                         target_object: Any,
                         target_name: str | tuple[str, ...] = 'selected',
                         forward: Callable[[Any], Any] | None = None, *,
                         strict: bool | None = None,
                         ) -> Self:
        """Bind the selection state of this element to the target object's target_name property.

        The binding works one way only, from this element to the target.
        The update happens immediately and whenever a value changes.
        The ``target_name`` parameter also accepts a tuple of strings for nested keys (*since version 3.10.0*).

        :param target_object: The object to bind to.
        :param target_name: The name of the property to bind to.
        :param forward: A function to apply to the value before applying it to the target (default: identity).
        :param strict: Whether to check (and raise) if the target object has the specified property (default: None,
            performs a check if the object is not a dictionary, *added in version 3.0.0*).
        """
        bind_to(self, 'selected', target_object, target_name, forward, self_strict=False, other_strict=strict)
        return self

    def bind_selected_from(self,
                           target_object: Any,
                           target_name: str | tuple[str, ...] = 'selected',
                           backward: Callable[[Any], Any] | None = None, *,
                           strict: bool | None = None,
                           ) -> Self:
        """Bind the selection state of this element from the target object's target_name property.

        The binding works one way only, from the target to this element.
        The update happens immediately and whenever a value changes.
        The ``target_name`` parameter also accepts a tuple of strings for nested keys (*since version 3.10.0*).

        :param target_object: The object to bind from.
        :param target_name: The name of the property to bind from.
        :param backward: A function to apply to the value before applying it to this element (default: identity).
        :param strict: Whether to check (and raise) if the target object has the specified property (default: None,
            performs a check if the object is not a dictionary, *added in version 3.0.0*).
        """
        bind_from(self, 'selected', target_object, target_name, backward, self_strict=False, other_strict=strict)
        return self

    def bind_selected(self,
                      target_object: Any,
                      target_name: str | tuple[str, ...] = 'selected', *,
                      forward: Callable[[Any], Any] | None = None,
                      backward: Callable[[Any], Any] | None = None,
                      strict: bool | None = None,
                      ) -> Self:
        """Bind the selection state of this element to the target object's target_name property.

        The binding works both ways, from this element to the target and from the target to this element.
        The update happens immediately and whenever a value changes.
        The backward binding takes precedence for the initial synchronization.
        The ``target_name`` parameter also accepts a tuple of strings for nested keys (*since version 3.10.0*).

        :param target_object: The object to bind to.
        :param target_name: The name of the property to bind to.
        :param forward: A function to apply to the value before applying it to the target (default: identity).
        :param backward: A function to apply to the value before applying it to this element (default: identity).
        :param strict: Whether to check (and raise) if the target object has the specified property (default: None,
            performs a check if the object is not a dictionary, *added in version 3.0.0*).
        """
        bind(self, 'selected', target_object, target_name,
             forward=forward, backward=backward,
             self_strict=False, other_strict=strict)
        return self

    def set_selected(self, selected: bool) -> Self:
        """Set the selection state of this element.

        :param selected: The new selection state.
        """
        self.selected = selected
        return self

    def _handle_selection_change(self, selected: bool) -> None:
        """Called when the selection state of this element changes.

        :param selected: The new selection state.
        """
        previous_value = self._props.get('selected', False)
        self._update_selected_prop()
        args = ValueChangeEventArguments(sender=self, client=self.client, value=selected, previous_value=previous_value)
        for handler in self._selection_change_handlers:
            handle_event(handler, args)

    def _update_selected_prop(self) -> None:
        if self._selectable:
            self._props['selected'] = self.selected
        else:
            self._props.set_bool('selected', self.selected)  # QChip looks clickable even if the prop is False
