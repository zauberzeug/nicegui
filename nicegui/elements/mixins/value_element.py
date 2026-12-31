import contextlib
import copy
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
      If the server sets a value at the same time, the server's value wins.
    - ``None``: The value is updated automatically by the Vue element.
    '''

    ANSWER_REPLACED_VALUE: bool = True
    '''Whether to answer the client if the value differs from what it sent, e.g. because a change handler replaced it.

    Only relevant for elements with ``LOOPBACK = False``, which don't echo changes from the client.
    Text inputs must turn it off, because replacing the text while the user is typing loses characters.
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
        self._client_value: Any = _NO_CLIENT_VALUE  # the model value the client has sent or is about to get
        self._value_revision = 0  # incremented whenever the server sets a value the client does not know yet
        self._answered_revision = self._answer_revision = -1  # the value revisions before and after the latest answers
        self._previous_values: list[Any] = []
        self.set_value(value)
        self._change_handlers: list[tuple[Handler[ValueChangeEventArguments[ValueT]], bool | None]] = []
        if on_value_change:
            self.on_value_change(on_value_change)

        with self._props.suspend_updates():  # don't run an `update()` override on a half-constructed element
            self._props[self.VALUE_PROP] = self._value_to_model_value(value)
            self._props['loopback'] = self.LOOPBACK
            self.on(f'update:{self.VALUE_PROP}', self._handle_client_change, [None], throttle=throttle)
            *_, self._value_listener_id = self._event_listeners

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
        revision = msg.get('value_revision', self._value_revision)
        # an answer to the client's own change is not a new value from the server, so the next change still counts
        is_missing_answer = self._answered_revision <= revision < self._answer_revision == self._value_revision
        if revision < self._value_revision and not is_missing_answer:
            self.update()  # in case the update with the server's value got lost
            return  # the client made this change before it got the server's value, which is about to replace it
        super()._handle_event(msg)
        if is_missing_answer and not self.is_deleted:
            self._answer()  # because the previous answer is about to replace this change on the client

    def _answer(self) -> None:
        """Send the value the server made of the client's change, without outranking the client's next change."""
        if self._value_revision != self._answer_revision:
            self._answered_revision = self._value_revision
        self._value_revision += 1
        self._answer_revision = self._value_revision
        self._client_value = self._props[self.VALUE_PROP]
        self.update()

    def _handle_client_change(self, e: GenericEventArguments) -> None:
        """Take over the value the client sent with its ``update:<VALUE_PROP>`` event."""
        new_value = self._event_args_to_value(e)
        if self.LOOPBACK is False:
            if new_value != self.value:
                self._client_value = self._value_to_model_value(new_value)
            elif self.ANSWER_REPLACED_VALUE:
                self._client_value = e.args  # might differ from the model value, e.g. a removed option of `ui.toggle`
            else:
                # keep the model value, which `ui.number` might convert differently by now ("1.0" or "1")
                self._client_value = self._props[self.VALUE_PROP]
        should_answer = self.LOOPBACK is False and self.ANSWER_REPLACED_VALUE
        client_value = copy.deepcopy(self._client_value) if should_answer else None
        self._send_update_on_value_change = self.LOOPBACK is True
        try:
            self.set_value(new_value)
        finally:
            self._send_update_on_value_change = True
            # even if e.g. a validation function raises, the client must not keep a value that was replaced
            if should_answer and not self.is_deleted:
                self._client_value = client_value  # a copy, because a change handler might edit the value in place
                if self._props[self.VALUE_PROP] != client_value:
                    self._answer()

    def _handle_value_change(self, value: Any) -> None:
        previous_value = self._previous_values[-1] if self._previous_values else self._props.get(self.VALUE_PROP)
        with self._props.suspend_updates():
            self._props[self.VALUE_PROP] = self._value_to_model_value(value)
        if self._send_update_on_value_change:
            self._value_revision += 1  # not only in `_to_dict` because a change can arrive before the update is sent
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
            model_value = self._props.get(self.VALUE_PROP)
            if model_value != self._client_value or self.is_ignoring_events:
                self._value_revision += 1
            # while ignoring events, the client might show a value the server did not take over
            self._client_value = _NO_CLIENT_VALUE if self.is_ignoring_events else model_value
            dict_['value_prop'] = self.VALUE_PROP
            dict_['value_listener_id'] = self._value_listener_id
            dict_['value_revision'] = self._value_revision
        return dict_

    def _event_args_to_value(self, e: GenericEventArguments) -> ValueT:
        return e.args

    def _value_to_model_value(self, value: Any) -> Any:
        return value

    def _value_to_event_value(self, value: Any) -> ValueT:
        return value
