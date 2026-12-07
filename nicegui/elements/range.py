from typing import TYPE_CHECKING, Any

from ..defaults import DEFAULT_PROP, DEFAULT_PROPS, resolve_defaults
from ..events import Handler, ValueChangeEventArguments
from .mixins.disableable_element import DisableableElement
from .mixins.releasable_element import ReleasableElement
from .mixins.value_element import ValueElement


class Range(ReleasableElement[dict[str, float] | None], DisableableElement):

    class _ClampedValueProperty(ValueElement._ValueProperty):  # pylint: disable=protected-access

        def __set__(self, owner: Any, value: Any) -> None:
            if value is not None and 'max' in owner._props:  # the bounds are not set yet while ValueElement.__init__ runs
                value = owner._clamped(value, owner.min, owner.max)
            super().__set__(owner, value)

    value = _ClampedValueProperty()

    if TYPE_CHECKING:
        value: dict[str, float] | None  # type: ignore[no-redef]

    @resolve_defaults
    def __init__(self, *,
                 min: float,  # pylint: disable=redefined-builtin
                 max: float,  # pylint: disable=redefined-builtin
                 step: float = DEFAULT_PROP | 1.0,
                 value: dict[str, float] | None = DEFAULT_PROPS['model-value'] | None,
                 on_change: Handler[ValueChangeEventArguments[dict[str, float] | None]] | None = None,
                 on_release: Handler[ValueChangeEventArguments[dict[str, float] | None]] | None = None,
                 ) -> None:
        """Range

        This element is based on Quasar's `QRange <https://quasar.dev/vue-components/range>`_ component.

        :param min: lower bound of the range
        :param max: upper bound of the range
        :param step: step size
        :param value: initial value to set min and max position of the range (default: ``min`` to ``max``)
        :param on_change: callback to execute when the value changes, including while dragging
        :param on_release: callback to execute when the user releases the range after changing its value (*added in version 4.2.0*)

        *Updated in version 4.2.0: The value is kept inside the bounds. Endpoints outside ``min`` and ``max`` are
        clamped to the nearest bound, whether they come from the constructor, an assignment or a change of the bounds.*
        """
        super().__init__(tag='q-range', value=self._clamped(value or {'min': min, 'max': max}, min, max),
                         on_value_change=on_change, throttle=0.05, on_release=on_release)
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
        self.value = self.value  # re-assigning clamps the value to the new bounds

    @property
    def max(self) -> float:
        """The maximum value allowed."""
        return self._props['max']

    @max.setter
    def max(self, value: float) -> None:
        if self._props['max'] == value:
            return
        self._props['max'] = value
        self.value = self.value  # re-assigning clamps the value to the new bounds

    @staticmethod
    def _clamped(value: dict[str, float], lower: float, upper: float) -> dict[str, float]:
        clamped = dict(value)
        if (position := value.get('min')) is not None:
            clamped['min'] = min(max(position, lower), upper)
        if (position := value.get('max')) is not None:
            clamped['max'] = min(max(position, lower), upper)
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
