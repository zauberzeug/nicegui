from ..defaults import DEFAULT_PROP, DEFAULT_PROPS, resolve_defaults
from ..events import GenericEventArguments, Handler, ValueChangeEventArguments
from .button import Button as button
from .date import Date as date
from .menu import Menu as menu
from .mixins.disableable_element import DisableableElement
from .mixins.label_element import LabelElement
from .mixins.value_element import ValueElement


class DateInput(LabelElement, ValueElement[str], DisableableElement):
    LOOPBACK = False
    ANSWER_REPLACED_VALUE = False  # it would replace the text while the user is typing

    @resolve_defaults
    def __init__(self,
                 label: str | None = DEFAULT_PROP | None, *,
                 range_input: bool = False,
                 placeholder: str | None = DEFAULT_PROP | None,
                 value: str = DEFAULT_PROPS['model-value'] | '',
                 on_change: Handler[ValueChangeEventArguments[str]] | None = None,
                 ) -> None:
        """Date Input

        This element extends Quasar's `QInput <https://quasar.dev/vue-components/input>`_ component with a date picker.

        *Added in version 3.3.0*

        :param label: displayed label for the date input
        :param range_input: if True, allows selecting a range of dates (value will be a dictionary with "from" and "to" keys)
        :param placeholder: text to show if no date is selected
        :param value: the current date value
        :param on_change: callback to execute when the value changes
        """
        super().__init__(tag='q-input', label=label, value=value, on_value_change=on_change)
        self._props['for'] = self.html_id
        self._props.set_optional('placeholder', placeholder)

        with self.add_slot('append'):
            with button(icon='edit_calendar', color=None).props('flat round') as self.button:
                with menu() as self.menu:
                    self.picker = date().props('range' if range_input else '')

        self.picker.bind_value(self,
                               forward=self._picker_to_input_value,
                               backward=self._input_to_picker_value if range_input else None)

    def _picker_to_input_value(self, value: dict | str | None) -> str:
        if isinstance(value, dict):
            return f'{value["from"]} - {value["to"]}' if 'from' in value and 'to' in value else ''
        else:
            return value or ''

    def _input_to_picker_value(self, value: str) -> dict | str | None:
        if value and ' - ' in value:
            from_date, to_date = value.split(' - ', 1)
            return {'from': from_date, 'to': to_date}
        else:
            return value

    def _event_args_to_value(self, e: GenericEventArguments) -> str:
        return e.args or ''

    def _displayed_contents(self, *, only_visible: bool) -> list:
        return [*super()._displayed_contents(only_visible=only_visible), self._props.get(self.VALUE_PROP)]
