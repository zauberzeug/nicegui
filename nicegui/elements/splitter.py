from ..defaults import DEFAULT_PROP, DEFAULT_PROPS, resolve_defaults
from ..events import Handler, ValueChangeEventArguments
from .mixins.bounded_value_element import BoundedValueElement
from .mixins.disableable_element import DisableableElement


class Splitter(BoundedValueElement[float | None, float | None], DisableableElement, default_classes='nicegui-splitter'):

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

        *Updated in version 4.2.0: The value is kept inside ``limits``.
        A value outside the limits is clamped,
        whether it comes from the constructor, an assignment, a binding or a change of the limits.
        The limits are available as properties ``min`` and ``max``.*

        :param horizontal: Whether to split horizontally instead of vertically
        :param reverse: Whether to apply the model size to the second panel instead of the first
        :param limits: Two numbers representing the minimum and maximum split size of the two panels
        :param value: Size of the first panel (or second if using reverse)
        :param on_change: callback which is invoked when the user releases the splitter
        """
        lower, upper = limits if limits is not None else (None, None)
        super().__init__(tag='q-splitter', min=lower, max=upper, value=value, on_value_change=on_change, throttle=0.05)
        self._props.set_bool('horizontal', horizontal)
        self._props.set_bool('reverse', reverse)

        self.before = self.add_slot('before')
        self.after = self.add_slot('after')
        self.separator = self.add_slot('separator')

    @property
    def _bounds(self) -> tuple[float | None, float | None]:
        limits = self._props.get('limits')
        return (None, None) if limits is None else (limits[0], limits[1])

    @_bounds.setter
    def _bounds(self, bounds: tuple[float | None, float | None]) -> None:
        lower, upper = bounds
        if lower is None and upper is None:
            self._props.pop('limits', None)  # QSplitter falls back to its defaults
            return
        percent = self._props.get('unit', '%') == '%'  # QSplitter needs two numbers, a missing one gets its default
        self._props['limits'] = [
            lower if lower is not None else 10 if percent else 50,
            upper if upper is not None else 90 if percent else 2**53 - 1,  # JSON has no infinity; the largest safe JS integer
        ]
