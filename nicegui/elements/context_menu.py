from typing import Self

from ..element import Element


class ContextMenu(Element):

    def __init__(self) -> None:
        """Context Menu

        Creates a context menu based on Quasar's `QMenu <https://quasar.dev/vue-components/menu>`_ component.
        The context menu should be placed inside the element where it should be shown.
        It is automatically opened when the user right-clicks on the element and appears at the mouse position.
        """
        super().__init__('q-menu')
        self._props['context-menu'] = True
        self._props['touch-position'] = True
        self._is_open = False
        self.on('show', lambda: setattr(self, '_is_open', True), [])
        self.on('hide', lambda: setattr(self, '_is_open', False), [])

    def open(self) -> Self:
        """Open the context menu."""
        self._is_open = True
        self.run_method('show')
        return self

    def close(self) -> Self:
        """Close the context menu."""
        self._is_open = False
        self.run_method('hide')
        return self

    def _is_visible_for_filter(self, slot: str | None = None) -> bool:
        return self._is_open and super()._is_visible_for_filter(slot)

    def _render_markdown(self) -> str:
        return self._children_to_markdown() if self._is_open else ''
