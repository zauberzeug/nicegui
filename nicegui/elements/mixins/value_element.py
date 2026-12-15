import contextlib
from collections.abc import Callable
from typing import TYPE_CHECKING, Any, Generic, Self

from ... import helpers
from ...binding import BindableProperty, bind, bind_from, bind_to
from ...element import Element
from ...events import GenericEventArguments, Handler, ValueChangeEventArguments, ValueT, handle_event

_NO_CLIENT_VALUE = object()


class ValueElement(Element, Generic[ValueT]):
    VALUE_PROP: str = 'model-value'
    '''Name of the prop that holds the value of the element'''

    LOOPBACK: bool | None = True
    '''Whether to set the new value directly on the client or after getting an update from the server.

    - ``True``: The value is updated by sending a change event to the server which responds with an update.
    - ``False``: The value is updated by setting the VALUE_PROP directly on the client.
      An update from the server which is older than the client's last change does not replace the value.
    - ``None``: The value is updated automatically by the Vue element.
    '''

    class _ValueProperty(BindableProperty):

        def __set__(self, owner: Any, value: Any) -> None:
            if hasattr(owner, self._attribute_name):  # the constructor passes a value that is already valid
                value = owner._to_valid_value(value)  # pylint: disable=protected-access
            super().__set__(owner, value)

        def _handle_change(self, owner: Any, value: Any, previous_value: Any) -> None:
            # the previous value is passed via a stack instead of an argument
            # to keep the signature of _handle_value_change, which many subclasses override
            owner._previous_values.append(previous_value)  # pylint: disable=protected-access
            try:
                owner._handle_value_change(value)  # pylint: disable=protected-access
            finally:
                owner._previous_values.pop()  # pylint: disable=protected-access

    value = _ValueProperty()

    if TYPE_CHECKING:
        value: ValueT  # type: ignore[no-redef]  # BindableProperty descriptor can't propagate generic type

    def __init__(self, *,
                 value: ValueT,
                 on_value_change: Handler[ValueChangeEventArguments[ValueT]] | None = None,
                 throttle: float = 0,
                 **kwargs: Any,
                 ) -> None:
        super().__init__(**kwargs)
        self._send_update_on_value_change = True
        self._client_value: Any = _NO_CLIENT_VALUE
        self._change_id: int | None = None  # number of the last change the client has sent
        self._is_previous_change_answered = True  # whether the last change was made after the update for the one before
        self._previous_values: list[Any] = []
        self.set_value(value)
        self._change_handlers: list[tuple[Handler[ValueChangeEventArguments[ValueT]], bool | None]] = []
        if on_value_change:
            self.on_value_change(on_value_change)

        with self._props.suspend_updates():  # don't run an `update()` override on a half-constructed element
            self._props[self.VALUE_PROP] = self._value_to_model_value(value)
            self.on(f'update:{self.VALUE_PROP}', self._handle_client_change, [None], throttle=throttle)

    def _to_valid_value(self, value: Any) -> Any:
        """Return the value to store, e.g. one that is clamped to the element's bounds.

        The constructor passes a value that is already valid; the hook is called for assignments,
        ``set_value()``, bindings and updates coming from the client.
        """
        return value

    def on_value_change(self, callback: Handler[ValueChangeEventArguments[ValueT]]) -> Self:
        """Add a callback to be invoked when the value changes."""
        self._change_handlers.append((callback, None))  # whether it expects arguments is resolved on the first change
        return self

    def bind_value_to(self,
                      target_object: Any,
                      target_name: str | tuple[str, ...] = 'value',
                      forward: Callable[[ValueT], Any] | None = None, *,
                      strict: bool | None = None,
                      ) -> Self:
        """Bind the value of this element to the target object's target_name property.

        The binding works one way only, from this element to the target.
        The update happens immediately and whenever a value changes.
        The ``target_name`` parameter also accepts a tuple of strings for nested keys (*since version 3.10.0*).

        :param target_object: The object to bind to.
        :param target_name: The name of the property to bind to.
        :param forward: A function to apply to the value before applying it to the target (default: identity).
        :param strict: Whether to check (and raise) if the target object has the specified property (default: None,
            performs a check if the object is not a dictionary, *added in version 3.0.0*).
        """
        bind_to(self, 'value', target_object, target_name, forward, self_strict=False, other_strict=strict)
        return self

    def bind_value_from(self,
                        target_object: Any,
                        target_name: str | tuple[str, ...] = 'value',
                        backward: Callable[[Any], ValueT] | None = None, *,
                        strict: bool | None = None,
                        ) -> Self:
        """Bind the value of this element from the target object's target_name property.

        The binding works one way only, from the target to this element.
        The update happens immediately and whenever a value changes.
        The ``target_name`` parameter also accepts a tuple of strings for nested keys (*since version 3.10.0*).

        :param target_object: The object to bind from.
        :param target_name: The name of the property to bind from.
        :param backward: A function to apply to the value before applying it to this element (default: identity).
        :param strict: Whether to check (and raise) if the target object has the specified property (default: None,
            performs a check if the object is not a dictionary, *added in version 3.0.0*).
        """
        bind_from(self, 'value', target_object, target_name, backward, self_strict=False, other_strict=strict)
        return self

    def bind_value(self,
                   target_object: Any,
                   target_name: str | tuple[str, ...] = 'value', *,
                   forward: Callable[[ValueT], Any] | None = None,
                   backward: Callable[[Any], ValueT] | None = None,
                   strict: bool | None = None,
                   ) -> Self:
        """Bind the value of this element to the target object's target_name property.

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
        bind(self, 'value', target_object, target_name,
             forward=forward, backward=backward,
             self_strict=False, other_strict=strict)
        return self

    def set_value(self, value: ValueT) -> Self:
        """Set the value of this element.

        :param value: The value to set.
        """
        self.value = value
        return self

    def _handle_event(self, msg: dict) -> None:
        if 'change_id' in msg:
            self._change_id = msg['change_id']
            self._is_previous_change_answered = msg.get('answered', False)
        super()._handle_event(msg)

    def _handle_ignored_event(self, msg: dict) -> None:
        super()._handle_ignored_event(msg)
        if 'change_id' in msg:
            self._change_id = msg['change_id']
            self._forget_client_value()  # the client shows a value the server did not take over
            self.update()

    def _handle_client_change(self, e: GenericEventArguments) -> None:
        """Take over the value the client sent with its ``update:<VALUE_PROP>`` event."""
        new_value = self._event_args_to_value(e)
        self._client_value = self._value_to_model_value(new_value) if self.LOOPBACK is False else _NO_CLIENT_VALUE
        self._send_update_on_value_change = self.LOOPBACK is True
        try:
            self.set_value(new_value)
        except Exception:
            with self._props.suspend_updates():  # a failing binding leaves the prop outdated
                self._props[self.VALUE_PROP] = self._value_to_model_value(self.value)
            raise
        finally:
            self._send_update_on_value_change = True

    def _handle_value_change(self, value: Any) -> None:
        previous_value = self._previous_values[-1] if self._previous_values else self._props.get(self.VALUE_PROP)
        with self._props.suspend_updates():
            self._props[self.VALUE_PROP] = self._value_to_model_value(value)
        if self._send_update_on_value_change:
            self.update()
        args = ValueChangeEventArguments(sender=self, client=self.client,
                                         value=self._value_to_event_value(value),
                                         previous_value=self._value_to_event_value(previous_value))
        for i, (handler, cached_expect_args) in enumerate(self._change_handlers):
            expect_args = cached_expect_args
            if expect_args is None:
                with contextlib.suppress(Exception):  # if this fails, `handle_event` fails as well and reports the error
                    expect_args = helpers.expects_arguments(handler)
                    self._change_handlers[i] = (handler, expect_args)
            handle_event(handler, args, expect_args=expect_args)

    def _forget_client_value(self) -> None:
        """Send the model value with the next update, even if it still reflects what the client typed."""
        self._client_value = _NO_CLIENT_VALUE

    def _to_dict(self) -> dict[str, Any]:
        dict_ = super()._to_dict()
        if self.LOOPBACK is False:
            dict_['value_prop'] = self.VALUE_PROP
            if self._change_id is not None:
                dict_['change_id'] = self._change_id  # lets the client reject the value if it has a newer one
        if self._props.get(self.VALUE_PROP) == self._client_value and not self.is_ignoring_events:
            dict_['preserved_props'] = [self.VALUE_PROP]
        else:
            self._client_value = _NO_CLIENT_VALUE  # the client is about to show the new value
        return dict_

    def _event_args_to_value(self, e: GenericEventArguments) -> ValueT:
        return e.args

    def _value_to_model_value(self, value: Any) -> Any:
        return value

    def _value_to_event_value(self, value: Any) -> ValueT:
        return value
