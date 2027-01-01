from typing import Any

from ..defaults import DEFAULT_PROP, DEFAULT_PROPS, resolve_defaults
from ..events import Handler, ValueChangeEventArguments
from .mixins.bounded_value_element import BoundedValueElement
from .mixins.disableable_element import DisableableElement


class Range(BoundedValueElement[dict[str, float] | None, float], DisableableElement):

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

        *Updated in version 4.2.0: The value is kept inside the bounds.
        Endpoints outside ``min`` and ``max`` are clamped to the nearest bound,
        whether they come from the constructor, an assignment, a binding or a change of the bounds.*

        :param min: lower bound of the range
        :param max: upper bound of the range
        :param step: step size
        :param value: initial value to set min and max position of the range (default: ``min`` to ``max``)
        :param on_change: callback to execute when the value changes, including while dragging
            (to react only when the range is released, use ``.on('change', ...)`` instead)
        """
        super().__init__(tag='q-range', min=min, max=max, value=value or {'min': min, 'max': max},
                         on_value_change=on_change, throttle=0.05)
        self._props['step'] = step

    def _clamp(self, value: Any, lower: float, upper: float) -> Any:
        if value is None:
            return None
        clamp = super()._clamp  # super() has no class cell inside a comprehension before Python 3.12
        clamped = {endpoint: clamp(position, lower, upper) for endpoint, position in value.items()}
        if clamped.get('min') is not None and clamped.get('max') is not None and clamped['min'] > clamped['max']:
            clamped['min'], clamped['max'] = clamped['max'], clamped['min']
        return clamped

    @property
    def step(self) -> float:
        """The step size between valid values."""
        return self._props['step']

    @step.setter
    def step(self, value: float) -> None:
        if self._props['step'] == value:
            return
        self._props['step'] = value
