from typing import TYPE_CHECKING, Any

from ..defaults import DEFAULT_PROP, DEFAULT_PROPS, resolve_defaults
from ..events import Handler, ValueChangeEventArguments
from .mixins.disableable_element import DisableableElement
from .mixins.value_element import ValueElement


class Pagination(ValueElement[int | None], DisableableElement):

    class _ClampedValueProperty(ValueElement._ValueProperty):  # pylint: disable=protected-access

        def __set__(self, owner: Any, value: Any) -> None:
            if value is not None and 'max' in owner._props:  # the bounds are not set yet while ValueElement.__init__ runs
                value = owner._clamped(value, owner.min, owner.max)
            super().__set__(owner, value)

    value = _ClampedValueProperty()

    if TYPE_CHECKING:
        value: int | None  # type: ignore[no-redef]

    @resolve_defaults
    def __init__(self,
                 min: int, max: int, *,  # pylint: disable=redefined-builtin
                 direction_links: bool = DEFAULT_PROP | False,
                 value: int | None = DEFAULT_PROPS['model-value'] | ...,  # type: ignore[assignment]
                 on_change: Handler[ValueChangeEventArguments[int | None]] | None = None) -> None:
        """Pagination

        A pagination element wrapping Quasar's `QPagination <https://quasar.dev/vue-components/pagination>`_ component.

        :param min: minimum page number
        :param max: maximum page number
        :param direction_links: whether to show direction links (previous/next); use ``.props('boundary-links')`` for first/last links
        :param value: initial page (defaults to ``min`` if no value is provided)
        :param on_change: callback to be invoked when the value changes

        *Updated in version 4.2.0: The value is kept inside the bounds. A page outside ``min`` and ``max`` is
        clamped to the nearest bound, whether it comes from the constructor, an assignment or a change of the bounds.*
        """
        if value is ...:
            value = min
        super().__init__(tag='q-pagination', value=self._clamped(value, min, max), on_value_change=on_change)
        self._props['min'] = min
        self._props['max'] = max
        self._props['direction-links'] = direction_links

    @property
    def min(self) -> int:
        """Minimum page number"""
        return self._props['min']

    @min.setter
    def min(self, value: int) -> None:
        if self._props['min'] == value:
            return
        self._props['min'] = value
        self.value = self.value  # re-assigning clamps the value to the new bounds

    @property
    def max(self) -> int:
        """Maximum page number"""
        return self._props['max']

    @max.setter
    def max(self, value: int) -> None:
        if self._props['max'] == value:
            return
        self._props['max'] = value
        self.value = self.value  # re-assigning clamps the value to the new bounds

    @staticmethod
    def _clamped(value: int | None, lower: int, upper: int) -> int | None:
        if value is None:
            return None
        return min(max(value, lower), upper)

    @property
    def direction_links(self) -> bool:
        """Whether to show direction links (previous/next)"""
        return self._props['direction-links']

    @direction_links.setter
    def direction_links(self, value: bool) -> None:
        self._props['direction-links'] = value
