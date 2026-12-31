from typing import Any, Self

from ..defaults import DEFAULT_PROP, resolve_defaults
from ..events import GenericEventArguments, Handler, ValueChangeEventArguments
from .mixins.value_element import ValueElement


class Fullscreen(ValueElement[bool], component='fullscreen.js'):
    LOOPBACK = None

    @resolve_defaults
    def __init__(self, *,
                 require_escape_hold: bool = DEFAULT_PROP | False,
                 on_value_change: Handler[ValueChangeEventArguments[bool]] | None = None) -> None:
        """Fullscreen control element

        This element is based on Quasar's `AppFullscreen <https://quasar.dev/quasar-plugins/app-fullscreen>`_ plugin
        and provides a way to enter, exit and toggle the fullscreen mode.

        Important notes:

        * For security reasons, the fullscreen mode can only be entered from a previous user interaction such as a button click.
        * The long-press escape requirement only works in some browsers like Google Chrome or Microsoft Edge.

        *Added in version 2.11.0*

        :param require_escape_hold: whether the user needs to long-press the escape key to exit fullscreen mode
        :param on_value_change: callback which is invoked when the fullscreen state changes
        """
        self._client_is_fullscreen = False  # what the client has last reported or been told
        super().__init__(value=False, on_value_change=on_value_change)
        self._props['require-escape-hold'] = require_escape_hold

    @property
    def require_escape_hold(self) -> bool:
        """Whether the user needs to long-press the escape key to exit fullscreen mode.

        This feature is only supported in some browsers like Google Chrome or Microsoft Edge.
        In unsupported browsers, this setting has no effect.
        """
        return self._props['require-escape-hold']

    @require_escape_hold.setter
    def require_escape_hold(self, value: bool) -> None:
        self._props['require-escape-hold'] = value

    def enter(self) -> Self:
        """Enter fullscreen mode."""
        self.value = True
        return self

    def exit(self) -> Self:
        """Exit fullscreen mode."""
        self.value = False
        return self

    def toggle(self) -> Self:
        """Toggle fullscreen mode."""
        self.value = not self.value
        return self

    def _handle_client_change(self, e: GenericEventArguments) -> None:
        self._client_is_fullscreen = e.args
        super()._handle_client_change(e)

    def _handle_value_change(self, value: Any) -> None:
        super()._handle_value_change(value)
        if self.value != self._client_is_fullscreen:  # not `value`: a change handler may have changed it again
            self._client_is_fullscreen = self.value
            self.run_method('enter' if self.value else 'exit')
