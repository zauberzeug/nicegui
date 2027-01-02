from collections.abc import Callable, Generator, Iterable, Iterator
from contextlib import suppress
from typing import Any, Literal, Self

from .. import json
from ..defaults import DEFAULT_PROP, DEFAULT_PROPS, resolve_defaults
from ..events import GenericEventArguments, Handler, ValueChangeEventArguments
from .choice_element import ChoiceElement
from .mixins.disableable_element import DisableableElement
from .mixins.label_element import LabelElement
from .mixins.validation_element import ValidationDict, ValidationElement, ValidationFunction
from .tooltip import Tooltip


class Select(LabelElement, ValidationElement[Any], ChoiceElement, DisableableElement, component='select.js'):
    # QSelect derives a new multi-value from its current one, so it must not wait for the server (#6579)
    LOOPBACK = False

    @resolve_defaults
    def __init__(self,
                 options: list | dict, *,
                 label: str | None = DEFAULT_PROP | None,
                 value: Any = DEFAULT_PROPS['model-value'] | None,
                 on_change: Handler[ValueChangeEventArguments[Any]] | None = None,
                 with_input: bool = False,
                 new_value_mode: Literal['add', 'add-unique', 'toggle'] | None = DEFAULT_PROP | None,
                 multiple: bool = DEFAULT_PROP | False,
                 clearable: bool = DEFAULT_PROP | False,
                 validation: ValidationFunction[Any] | ValidationDict[Any] | None = None,
                 key_generator: Callable[[Any], Any] | Iterator[Any] | None = None,
                 ) -> None:
        """Dropdown Selection

        This element is based on Quasar's `QSelect <https://quasar.dev/vue-components/select>`_ component.

        The options can be specified as a list of values, or as a dictionary mapping values to labels.
        After manipulating the options, call ``update()`` to update the options in the UI.

        If ``with_input`` is True, an input field is shown to filter the options.

        If ``new_value_mode`` is not None, it implies ``with_input=True`` and the user can enter new values in the input field.
        See `Quasar's documentation <https://quasar.dev/vue-components/select#the-new-value-mode-prop>`_ for details.
        With dictionary options, "add-unique" and "toggle" match the typed text against the labels,
        and the key it would get against the keys:
        "add-unique" selects the matching option, "toggle" removes it, and only text without a match becomes a new option;
        "add" always adds one.
        Note that this mode is ineffective when setting the ``value`` property programmatically.

        You can use the ``validation`` parameter to define a dictionary of validation rules,
        e.g. ``{'Too long!': lambda value: len(value) < 3}``.
        The key of the first rule that fails will be displayed as an error message.
        Alternatively, you can pass a callable that returns an optional error message.
        To disable the automatic validation on every value change, you can use the ``without_auto_validation`` method.

        :param options: a list ['value1', ...] or dictionary ``{'value1':'label1', ...}`` specifying the options
        :param label: the label to display above the selection
        :param value: the initial value
        :param on_change: callback to execute when selection changes
        :param with_input: whether to show an input field to filter the options
        :param new_value_mode: handle new values from user input (default: None, i.e. no new values)
        :param multiple: whether to allow multiple selections
        :param clearable: whether to add a button to clear the selection
        :param validation: dictionary of validation rules or a callable that returns an optional error message (default: None for no validation)
        :param key_generator: a callback or iterator to generate a dictionary key for new values
        """
        self.multiple = multiple
        if multiple:
            if value is None:
                value = []
            elif not isinstance(value, list):
                value = [value]
            else:
                value = value[:]  # avoid modifying the original list which could be the list of options (#3014)
        if isinstance(options, dict) and new_value_mode == 'add' and key_generator is None:
            raise ValueError('new_value_mode "add" is not supported for dict options without key_generator')
        if isinstance(key_generator, Generator):
            next(key_generator)  # prime the key generator, prepare it to receive the first value
        super().__init__(label=label, options=options, value=value, on_change=on_change, validation=validation)
        self.key_generator = key_generator
        self._is_showing_popup = False
        with self._props.suspend_updates():
            if new_value_mode is not None:
                self._props['new-value-mode'] = new_value_mode
                with_input = True
            if with_input:
                self._props['use-input'] = True
                self._props.set_bool('hide-selected', not multiple)
                self._props['fill-input'] = True
                self._props['input-debounce'] = 0
            self._props['for'] = self.html_id  # keep html_id on the focus target for tooltips and ui.query (#6114)
            self._props.set_bool('multiple', multiple)
            self._props.set_bool('clearable', clearable)
            self.on('popup-show', lambda e: setattr(e.sender, '_is_showing_popup', True))
            self.on('popup-hide', lambda e: setattr(e.sender, '_is_showing_popup', False))

    @property
    def is_showing_popup(self) -> bool:
        """Whether the options popup is currently shown."""
        return self._is_showing_popup

    def tooltip(self, text: str) -> Self:
        # anchor to the whole field because the element with the html_id is the hidden focus target (#6440)
        Tooltip(text).props['target'] = f'[for="{self.html_id}"]'
        return self

    def _event_args_to_value(self, e: GenericEventArguments) -> Any:
        if self.multiple:
            if e.args is None:
                value = []
            else:
                args = [
                    self._id_to_value[arg['value']] if isinstance(arg, dict) else self._handle_new_value(arg)
                    for arg in e.args
                    if not isinstance(arg, dict) or arg['value'] in self._id_to_value  # skip options that are gone
                ]
                if self._props.get('new-value-mode') == 'add-unique':
                    args = [arg for i, arg in enumerate(args) if arg not in args[:i]]  # eliminate duplicates (#4896)
                value = [arg for arg in args if arg in self._values]
        elif e.args is None:
            value = None
        elif isinstance(e.args, str):
            new_value = self._handle_new_value(e.args)
            value = new_value if new_value in self._values else None
        else:
            value = self._id_to_value.get(e.args['value'], self.value)  # an option that is gone changes nothing
        return value

    def _handle_client_change(self, e: GenericEventArguments) -> None:
        try:
            super()._handle_client_change(e)
        except Exception:
            self._forget_client_value()  # the client shows a value the server did not take over
            self.update()
            raise
        if self.is_deleted:
            return  # a change handler has deleted the element
        shown_value = [] if self.multiple and e.args is None else e.args  # the client shows an empty list after clearing
        if json.loads(json.dumps(self._props[self.VALUE_PROP])) != shown_value:  # the client shows enums as strings
            if self._props.get('new-value-mode') in {'add', 'toggle'}:
                self._forget_client_value()  # the client still shows the typed text, which must not be handled twice
                self._value_revision += 1  # outranks the client's next change, even after an answer with new labels
                self.update()
            else:
                self._answer()  # the client shows typed text, outdated labels or a value replaced by a handler

    def _update_options(self) -> None:
        previous_value = self._props[self.VALUE_PROP]
        super()._update_options()
        new_value = self._props[self.VALUE_PROP]
        has_new_label = new_value != previous_value and _selected_ids(new_value) == _selected_ids(previous_value)
        if has_new_label and previous_value == self._client_value:
            self._mark_as_answer()  # new labels don't outrank the client's next change

    def _to_valid_value(self, value: Any) -> Any:
        value = super()._to_valid_value(value)
        if not self.multiple:
            return value
        if value is None:
            return []
        return value if isinstance(value, list) else [value]  # like in the constructor

    def _value_to_model_value(self, value: Any) -> Any:
        if self.multiple:
            result = []
            for item in value or []:
                with suppress(ValueError):
                    index = self._values.index(item)
                    result.append({'value': self._option_ids[index], 'label': self._labels[index]})
            return result
        else:
            try:
                index = self._values.index(value)
                return {'value': self._option_ids[index], 'label': self._labels[index]}
            except ValueError:
                return None

    def _generate_key(self, value: str) -> Any:
        if isinstance(self.key_generator, Generator):
            return self.key_generator.send(value)
        if isinstance(self.key_generator, Iterable):
            return next(self.key_generator)
        if callable(self.key_generator):
            return self.key_generator(value)
        return value

    def _handle_new_value(self, value: str) -> Any:
        mode = self._props['new-value-mode']
        key = value
        if isinstance(self.options, list):
            if mode == 'add':
                self.options.append(value)
            elif mode == 'add-unique':
                if value not in self.options:
                    self.options.append(value)
            elif mode == 'toggle':
                if value in self.options:
                    self.options.remove(value)
                else:
                    self.options.append(value)
        else:
            matches = [k for k, label in self.options.items() if label == value]
            key = matches[0] if matches and mode != 'add' else self._generate_key(value)
            if mode == 'add' or key not in self.options:
                self.options[key] = value
            elif mode == 'toggle':
                self.options.pop(key)  # add-unique keeps the existing option and selects it
        self._update_values_and_labels()
        return key

    def _displayed_contents(self, *, only_visible: bool) -> list:
        values = self.value if self.multiple else [self.value]
        selected_labels = [value if isinstance(self.options, list) else self.options.get(value, '') for value in values]
        option_labels = self._labels if self.is_showing_popup else []
        return [*super()._displayed_contents(only_visible=only_visible), *selected_labels, *option_labels]


def _selected_ids(model_value: list[dict] | dict | None) -> list[int]:
    options = model_value if isinstance(model_value, list) else [model_value] if model_value else []
    return [option['value'] for option in options]
