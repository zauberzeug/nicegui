from ..defaults import DEFAULT_PROP, DEFAULT_PROPS, resolve_defaults
from ..events import Handler, ValueChangeEventArguments
from .mixins.disableable_element import DisableableElement
from .mixins.value_element import ValueElement


class Range(ValueElement[dict[str, float] | None], DisableableElement):

    @resolve_defaults
    def __init__(self, *,
                 min: float,  # pylint: disable=redefined-builtin
                 max: float,  # pylint: disable=redefined-builtin
                 step: float = DEFAULT_PROP | 1.0,
                 value: dict[str, float] | None = DEFAULT_PROPS['model-value'] | None,
                 on_change: Handler[ValueChangeEventArguments[dict[str, float] | None]] | None = None,
                 ) -> None:
        """Range

        This element is based on Quasar's `QRange <https://quasar.dev/vue-components/range>`_ component.

        :param min: lower bound of the range
        :param max: upper bound of the range
        :param step: step size
        :param value: initial value to set min and max position of the range (default: ``min`` to ``max``)
        :param on_change: callback to execute when the value changes, including while dragging
            (to react only when the range is released, use ``.on('change', ...)`` instead)
        """
        super().__init__(tag='q-range', value=self._clamped(value or {'min': min, 'max': max}, min, max),
                         on_value_change=on_change, throttle=0.05)
        self._props['min'] = min
        self._props['max'] = max
        self._props['step'] = step

    @property
    def min(self) -> float:
        """The minimum value allowed."""
        return self._props['min']

    @min.setter
    def min(self, value: float) -> None:
        if self._props['min'] == value:
            return
        self._props['min'] = value
        self._clamp_value()

    @property
    def max(self) -> float:
        """The maximum value allowed."""
        return self._props['max']

    @max.setter
    def max(self, value: float) -> None:
        if self._props['max'] == value:
            return
        self._props['max'] = value
        self._clamp_value()

    @staticmethod
    def _clamped(value: dict[str, float], lower: float, upper: float) -> dict[str, float]:
        clamped = dict(value)
        for endpoint in ('min', 'max'):
            position = value.get(endpoint)
            if position is not None:
                clamped[endpoint] = min(max(position, lower), upper)
        return clamped

    def _clamp_value(self) -> None:
        value = self.value
        if value is None:
            return
        clamped = self._clamped(value, self.min, self.max)
        if clamped != value:
            self.value = clamped

    @property
    def step(self) -> float:
        """The step size between valid values."""
        return self._props['step']

    @step.setter
    def step(self, value: float) -> None:
        if self._props['step'] == value:
            return
        self._props['step'] = value
