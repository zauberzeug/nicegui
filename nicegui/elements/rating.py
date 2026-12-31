from ..defaults import DEFAULT_PROP, DEFAULT_PROPS, resolve_defaults
from ..events import Handler, ValueChangeEventArguments
from .mixins.bounded_value_element import BoundedValueElement
from .mixins.disableable_element import DisableableElement


class Rating(BoundedValueElement[float | None, int], DisableableElement):
    # a click derives the next value from the current one, so it must not wait for the server (#6652)
    LOOPBACK = False

    @resolve_defaults
    def __init__(self,
                 value: float | None = DEFAULT_PROPS['model-value'] | None,
                 max: int = DEFAULT_PROP | 5,  # pylint: disable=redefined-builtin
                 icon: str | None = DEFAULT_PROP | None,
                 icon_selected: str | None = DEFAULT_PROP | None,
                 icon_half: str | None = DEFAULT_PROP | None,
                 color: str | list[str] | None = DEFAULT_PROP | 'primary',
                 size: str | None = DEFAULT_PROP | None,
                 on_change: Handler[ValueChangeEventArguments[float | None]] | None = None,
                 ) -> None:
        """Rating

        This element is based on Quasar's `QRating <https://quasar.dev/vue-components/rating>`_ component.

        *Added in version 2.12.0*

        *Updated in version 4.2.0: The value is kept between 0 and ``max``.
        A value outside the bounds is clamped,
        whether it comes from the constructor, an assignment, a binding or a change of ``max``,
        which is available as a property.*

        :param value: initial value (default: ``None``)
        :param max: maximum rating, number of icons (default: 5)
        :param icon: name of the icon to be displayed (default: star)
        :param icon_selected: name of an icon to be displayed when selected (default: same as ``icon``)
        :param icon_half: name of an icon to be displayed when half-selected (default: same as ``icon``)
        :param color: color of the icons (either a Quasar, Tailwind, or CSS color, a list of Quasar or Tailwind colors, or ``None``, default: "primary")
        :param size: size in CSS units, including unit name or standard size name (xs|sm|md|lg|xl), examples: 16px, 2rem
        :param on_change: callback to execute when selection changes
        """
        super().__init__(tag='q-rating', min=0, max=max, value=value, on_value_change=on_change)

        self._props.set_optional('icon', icon)
        self._props.set_optional('color', color)
        if isinstance(color, str):
            self._style['color'] = color  # inherited by the icons if there is no class for the color
        self._props.set_optional('icon-selected', icon_selected)
        self._props.set_optional('icon-half', icon_half)
        self._props.set_optional('size', size)

    @property  # type: ignore[misc]  # a rating has no settable lower bound
    def min(self) -> int:
        """The lower bound of a rating, which is always 0."""
        return 0

    @property
    def _bounds(self) -> tuple[int, int]:
        return 0, self._props['max']

    @_bounds.setter
    def _bounds(self, bounds: tuple[int, int]) -> None:
        self._props['max'] = bounds[1]
