from collections import deque
from typing import Any, Self

from ..events import Handler, ValueChangeEventArguments
from .mixins.value_element import ValueElement


class ChoiceElement(ValueElement[Any]):

    def __init__(self, *,
                 tag: str | None = None,
                 options: list | dict,
                 value: Any,
                 on_change: Handler[ValueChangeEventArguments[Any]] | None = None,
                 ) -> None:
        self.options = options
        self._values: list[Any] = []
        self._labels: list[Any] = []
        self._option_ids: list[int] = []
        self._id_to_value: dict[int, Any] = {}
        self._next_option_id = 0
        self._update_values_and_labels()
        if not isinstance(value, list) and value is not None and value not in self._values:
            raise ValueError(f'Invalid value: {value}')
        super().__init__(tag=tag, value=value, on_value_change=on_change)
        with self._props.suspend_updates():
            self._update_options()

    def _render_markdown(self) -> str:
        if self.value is None:
            return ''
        values = self.value if isinstance(self.value, list) else [self.value]
        labels = []
        for value in values:
            try:
                labels.append(str(self._labels[self._values.index(value)]))
            except ValueError:
                labels.append(str(value))
        display = ', '.join(labels)
        form_label = getattr(self, 'label', None) or ''
        return f'{form_label}: {display}' if form_label else display

    def _to_valid_value(self, value: Any) -> Any:
        if isinstance(value, list):
            return value  # a list may hold entries outside the options, as accepted by the constructor
        self._update_values_and_labels()
        return value if value in self._values else None

    def _update_values_and_labels(self) -> None:
        values = list(self.options) if isinstance(self.options, list) else list(self.options.keys())
        self._labels = list(self.options) if isinstance(self.options, list) else list(self.options.values())
        if values == self._values:
            self._values = values  # equal values can still be other objects, like True instead of 1
            self._id_to_value = dict(zip(self._option_ids, values, strict=True))
            return  # every option keeps its ID

        # the IDs of the previous values; values of list options can be unhashable and can occur more than once
        hashable_value_ids: dict[Any, deque[int]] = {}
        unhashable_value_ids: list[tuple[Any, int]] = []
        for old_value, old_id in zip(self._values, self._option_ids, strict=True):
            try:
                hashable_value_ids.setdefault(old_value, deque()).append(old_id)
            except TypeError:
                unhashable_value_ids.append((old_value, old_id))

        self._values = values
        self._option_ids = []
        for value in values:
            option_id: int | None = None
            try:
                if queue := hashable_value_ids.get(value):
                    option_id = queue.popleft()
            except TypeError:
                for index, (old_value, old_id) in enumerate(unhashable_value_ids):
                    if old_value == value:
                        option_id = old_id
                        del unhashable_value_ids[index]
                        break
            if option_id is None:
                option_id = self._next_option_id
                self._next_option_id += 1
            self._option_ids.append(option_id)
        self._id_to_value = dict(zip(self._option_ids, values, strict=True))

    def _value_to_option_id(self, value: Any) -> int | None:
        try:
            return self._option_ids[self._values.index(value)]
        except ValueError:
            return None

    def _update_options(self) -> None:
        before_value = self.value
        self._props['options'] = [
            {'value': option_id, 'label': option}
            for option_id, option in zip(self._option_ids, self._labels, strict=True)
        ]
        self._props[self.VALUE_PROP] = self._value_to_model_value(before_value)
        self.value = before_value  # a scalar is re-validated against the current options

    def update(self) -> None:
        with self._props.suspend_updates():
            self._update_values_and_labels()
            self._update_options()
        super().update()

    def set_options(self, options: list | dict, *, value: Any = ...) -> Self:
        """Set the options of this choice element.

        :param options: The new options.
        :param value: The new value. If not given, the current value is kept.
        """
        self.options = options
        if value is not ...:
            self.value = value
        self.update()
        return self
