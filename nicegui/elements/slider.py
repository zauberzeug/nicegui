from typing import Any

from ..defaults import DEFAULT_PROP, DEFAULT_PROPS, resolve_defaults
from ..events import Handler, ValueChangeEventArguments
from ..helpers import clamp
from .mixins.disableable_element import DisableableElement
from .mixins.value_element import ValueElement


class Slider(ValueElement[float | None], DisableableElement):

    @resolve_defaults
    def __init__(self, *,
                 min: float,  # pylint: disable=redefined-builtin
                 max: float,  # pylint: disable=redefined-builtin
                 step: float = DEFAULT_PROP | 1.0,
                 value: float | None = DEFAULT_PROPS['model-value'] | None,
                 on_change: Handler[ValueChangeEventArguments[float | None]] | None = None,
                 ) -> None:
        """Slider

        This element is based on Quasar's `QSlider <https://quasar.dev/vue-components/slider>`_ component.

        :param min: lower bound of the slider
        :param max: upper bound of the slider
        :param step: step size
        :param value: initial value to set position of the slider
        :param on_change: callback to execute when the value changes, including while dragging
            (to react only when the slider is released, use ``.on('change', ...)`` instead)


        *Updated in version 4.2.0: The value is kept between ``min`` and ``max``. A value outside the bounds is
        clamped, whether it comes from the constructor, an assignment or a binding. A bound changed later through
        ``props()`` applies from the next assignment on.*
        """
        super().__init__(tag='q-slider', value=clamp(value, float(min), float(max)), on_value_change=on_change, throttle=0.05)
        self._props['min'] = min
        self._props['max'] = max
        self._props['step'] = step

    def _to_valid_value(self, value: Any) -> Any:
        return clamp(value, float(self._props['min']), float(self._props['max']))
