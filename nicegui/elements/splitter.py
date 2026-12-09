from typing import TYPE_CHECKING, Any

from ..defaults import DEFAULT_PROP, DEFAULT_PROPS, resolve_defaults
from ..events import Handler, ValueChangeEventArguments
from .mixins.disableable_element import DisableableElement
from .mixins.value_element import ValueElement


class Splitter(ValueElement[float | None], DisableableElement, default_classes='nicegui-splitter'):

    class _ClampedValueProperty(ValueElement._ValueProperty):  # pylint: disable=protected-access

        def __set__(self, owner: Any, value: Any) -> None:
            if value is not None and 'limits' in owner._props:  # the limits are not set yet while ValueElement.__init__ runs
                value = owner._clamped(value, owner._props['limits'])
            super().__set__(owner, value)

    value = _ClampedValueProperty()

    if TYPE_CHECKING:
        value: float | None  # type: ignore[no-redef]

    @resolve_defaults
    def __init__(self, *,
                 horizontal: bool | None = DEFAULT_PROP | False,
                 reverse: bool | None = DEFAULT_PROP | False,
                 limits: tuple[float, float] | None = DEFAULT_PROP | (0, 100),
                 value: float | None = DEFAULT_PROPS['model-value'] | 50,
                 on_change: Handler[ValueChangeEventArguments[float | None]] | None = None,
                 ) -> None:
        """Splitter

        The ``ui.splitter`` element divides the screen space into resizable sections,
        allowing for flexible and responsive layouts in your application.

        Based on Quasar's Splitter component:
        `Splitter <https://quasar.dev/vue-components/splitter>`_

        It provides three customizable slots, ``before``, ``after``, and ``separator``,
        which can be used to embed other elements within the splitter.

        :param horizontal: Whether to split horizontally instead of vertically
        :param reverse: Whether to apply the model size to the second panel instead of the first
        :param limits: Two numbers representing the minimum and maximum split size of the two panels
        :param value: Size of the first panel (or second if using reverse)
        :param on_change: callback which is invoked when the user releases the splitter

        *Updated in version 4.2.0: The value is kept inside ``limits``. A size outside the limits is clamped to the
        nearest bound, whether it comes from the constructor, an assignment or a binding.*
        """
        super().__init__(tag='q-splitter', value=self._clamped(value, limits), on_value_change=on_change, throttle=0.05)
        self._props.set_bool('horizontal', horizontal)
        self._props.set_bool('reverse', reverse)
        self._props.set_optional('limits', limits)

        self.before = self.add_slot('before')
        self.after = self.add_slot('after')
        self.separator = self.add_slot('separator')

    @staticmethod
    def _clamped(value: float | None, limits: tuple[float, float] | None) -> float | None:
        if value is None or limits is None:
            return value
        lower, upper = limits
        return min(max(value, lower), upper)
