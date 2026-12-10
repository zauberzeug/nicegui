from typing import Any, Generic, TypeVar

from ...events import ValueT
from .value_element import ValueElement

BoundT = TypeVar('BoundT')


class BoundedValueElement(ValueElement[ValueT], Generic[ValueT, BoundT]):
    """A value element that keeps its value between a lower and an upper bound.

    The bounds live in the props ``min`` and ``max`` by default;
    an element that stores them elsewhere overrides the ``_bounds`` property.
    An element whose value is not a single number overrides ``_clamp``.
    """

    def __init__(self, *,
                 min: BoundT,  # pylint: disable=redefined-builtin
                 max: BoundT,  # pylint: disable=redefined-builtin
                 value: ValueT,
                 **kwargs: Any,
                 ) -> None:
        super().__init__(value=self._clamp(value, min, max), **kwargs)
        self._bounds = (min, max)

    @property
    def min(self) -> BoundT:
        """The lower bound of the value."""
        return self._bounds[0]

    @min.setter
    def min(self, value: BoundT) -> None:
        lower, upper = self._bounds
        if lower != value:
            self._bounds = (value, upper)
            self.value = self.value  # re-assigning clamps the value to the new bounds

    @property
    def max(self) -> BoundT:
        """The upper bound of the value."""
        return self._bounds[1]

    @max.setter
    def max(self, value: BoundT) -> None:
        lower, upper = self._bounds
        if upper != value:
            self._bounds = (lower, value)
            self.value = self.value  # re-assigning clamps the value to the new bounds

    @property
    def _bounds(self) -> tuple[BoundT, BoundT]:
        return self._props['min'], self._props['max']

    @_bounds.setter
    def _bounds(self, bounds: tuple[BoundT, BoundT]) -> None:
        self._props['min'], self._props['max'] = bounds

    def _clamp(self, value: Any, lower: BoundT, upper: BoundT) -> Any:
        """Clamp a value to the bounds, leaving ``None`` untouched.

        A bound of ``None`` is open.
        Bounds and values given as strings, e.g. unquoted numbers from ``props()``, are converted to floats;
        numeric bounds keep their type, so an integer bound yields an integer value.
        """
        if value is None:
            return None
        if isinstance(value, str):
            value = float(value)
        if lower is not None:
            value = max(value, float(lower) if isinstance(lower, str) else lower)
        if upper is not None:
            value = min(value, float(upper) if isinstance(upper, str) else upper)
        return value

    def _to_valid_value(self, value: Any) -> Any:
        return self._clamp(value, *self._bounds)
