from typing import Any, Generic, TypeVar

from ...events import ValueT
from ...helpers import clamp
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
        return clamp(value, lower, upper)

    def _to_valid_value(self, value: Any) -> Any:
        return self._clamp(value, *self._bounds)
