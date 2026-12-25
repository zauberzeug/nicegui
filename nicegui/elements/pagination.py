from ..defaults import DEFAULT_PROP, DEFAULT_PROPS, resolve_defaults
from ..events import Handler, ValueChangeEventArguments
from .mixins.bounded_value_element import BoundedValueElement
from .mixins.disableable_element import DisableableElement


class Pagination(BoundedValueElement[int | None, int], DisableableElement):
    # the direction links derive the next page from the current one, so they must not wait for the server (#6652)
    LOOPBACK = False
    ANSWER_REPLACED_VALUE = True

    @resolve_defaults
    def __init__(self,
                 min: int, max: int, *,  # pylint: disable=redefined-builtin
                 direction_links: bool = DEFAULT_PROP | False,
                 value: int | None = DEFAULT_PROPS['model-value'] | ...,  # type: ignore[assignment]
                 on_change: Handler[ValueChangeEventArguments[int | None]] | None = None) -> None:
        """Pagination

        A pagination element wrapping Quasar's `QPagination <https://quasar.dev/vue-components/pagination>`_ component.

        *Updated in version 4.2.0: The value is kept inside the bounds.
        A page outside ``min`` and ``max`` is clamped to the nearest bound,
        whether it comes from the constructor, an assignment, a binding or a change of the bounds.*

        :param min: minimum page number
        :param max: maximum page number
        :param direction_links: whether to show direction links (previous/next); use ``.props('boundary-links')`` for first/last links
        :param value: initial page (defaults to ``min`` if no value is provided)
        :param on_change: callback to be invoked when the value changes
        """
        if value is ...:
            value = min
        super().__init__(tag='q-pagination', min=min, max=max, value=value, on_value_change=on_change)
        self._props['direction-links'] = direction_links

    @property
    def direction_links(self) -> bool:
        """Whether to show direction links (previous/next)"""
        return self._props['direction-links']

    @direction_links.setter
    def direction_links(self, value: bool) -> None:
        self._props['direction-links'] = value
