import copy
from typing import Any

from ..defaults import DEFAULT_PROP, DEFAULT_PROPS, resolve_defaults
from ..events import GenericEventArguments, Handler, ValueChangeEventArguments
from .mixins.disableable_element import DisableableElement
from .mixins.value_element import ValueElement


class Date(ValueElement[Any], DisableableElement):
    # with the `multiple` prop, QDate derives the new selection from the current one, so it must not wait
    # for the server's echo before showing the next change (see #6592 and #6651 for the same race)
    LOOPBACK = False

    @resolve_defaults
    def __init__(self,
                 value: (
                     str | dict[str, str] | list[str] | list[str | dict[str, str]] | None
                 ) = DEFAULT_PROPS['model-value'] | None,
                 *,
                 mask: str = DEFAULT_PROP | 'YYYY-MM-DD',
                 on_change: Handler[ValueChangeEventArguments[Any]] | None = None) -> None:
        """Date Picker

        This element is based on Quasar's `QDate <https://quasar.dev/vue-components/date>`_ component.
        The date is a string in the format defined by the ``mask`` parameter.

        You can also use the ``range`` or ``multiple`` props to select a range of dates or multiple dates::

            ui.date({'from': '2023-01-01', 'to': '2023-01-05'}).props('range')
            ui.date(['2023-01-01', '2023-01-02', '2023-01-03']).props('multiple')
            ui.date([{'from': '2023-01-01', 'to': '2023-01-05'}, '2023-01-07']).props('multiple range')

        :param value: the initial date
        :param mask: the format of the date string (default: 'YYYY-MM-DD')
        :param on_change: callback to execute when changing the date
        """
        super().__init__(tag='q-date', value=value, on_value_change=on_change)
        self._props['mask'] = mask

    def _handle_client_change(self, e: GenericEventArguments) -> None:
        client_value = copy.deepcopy(e.args)  # a copy, because a change handler might edit the selection in place
        try:
            super()._handle_client_change(e)
        finally:  # even if e.g. a validation function raises, the client must not keep a value that was replaced
            if not self.is_deleted:  # a change handler might have deleted the element
                self._client_value = client_value
                if self._props[self.VALUE_PROP] != client_value:
                    self._answer()  # answer a replaced value without outranking the client's next change
