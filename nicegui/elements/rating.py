from typing import Any

from ..defaults import DEFAULT_PROP, DEFAULT_PROPS, resolve_defaults
from ..events import Handler, ValueChangeEventArguments
from ..helpers import clamp
from .mixins.disableable_element import DisableableElement
from .mixins.value_element import ValueElement


class Rating(ValueElement[float | None], DisableableElement):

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

        :param value: initial value (default: ``None``)
        :param max: maximum rating, number of icons (default: 5)
        :param icon: name of the icon to be displayed (default: star)
        :param icon_selected: name of an icon to be displayed when selected (default: same as ``icon``)
        :param icon_half: name of an icon to be displayed when half-selected (default: same as ``icon``)
        :param color: color(s) of the icons (Quasar, Tailwind, or CSS colors or ``None``, default: "primary")
        :param size: size in CSS units, including unit name or standard size name (xs|sm|md|lg|xl), examples: 16px, 2rem
        :param on_change: callback to execute when selection changes


        *Updated in version 4.2.0: The value is kept between 0 and ``max``. A value outside the bounds is
        clamped, whether it comes from the constructor, an assignment or a binding. A bound changed later through
        ``props()`` applies from the next assignment on.*
        """
        super().__init__(tag='q-rating', value=clamp(value, 0, float(max)), on_value_change=on_change)

        self._props['max'] = max
        self._props.set_optional('icon', icon)
        self._props.set_optional('color', color)
        self._props.set_optional('icon-selected', icon_selected)
        self._props.set_optional('icon-half', icon_half)
        self._props.set_optional('size', size)

    def _to_valid_value(self, value: Any) -> Any:
        return clamp(value, 0, float(self._props['max']))
