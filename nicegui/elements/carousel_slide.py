from itertools import count
from typing import cast

from ..context import context
from .mixins.disableable_element import DisableableElement
from .mixins.value_element import ValueElement


class CarouselSlide(DisableableElement, default_classes='nicegui-carousel-slide'):

    def __init__(self, name: str | None = None) -> None:
        """Carousel Slide

        This element represents `Quasar's QCarouselSlide <https://quasar.dev/vue-components/carousel#qcarouselslide-api>`_ component.
        It is a child of a ``ui.carousel`` element.

        :param name: name of the slide (will be the value of the ``ui.carousel`` element, auto-generated if ``None``)
        """
        super().__init__(tag='q-carousel-slide')
        self.carousel = cast(ValueElement, context.slot.parent)
        names = [slide.props.get('name') for slide in self.carousel.default_slot.children]
        # counting the slides is not enough, the name can still be in use if other slides have been removed
        name = name or next(n for i in count(len(names)) if (n := f'slide_{i}') not in names)
        self._props['name'] = name
        if self.carousel.value is None:
            self.carousel.value = name

    def _is_visible_for_filter(self, slot: str | None = None) -> bool:
        shown = self.carousel.props.get('model-value') == self._props['name']
        return shown and self.enabled and super()._is_visible_for_filter(slot)
