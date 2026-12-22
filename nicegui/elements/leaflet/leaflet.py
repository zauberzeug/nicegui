import asyncio
import weakref
from pathlib import Path
from typing import Any, Self, cast

from ... import binding
from ...awaitable_response import AwaitableResponse, NullResponse
from ...defaults import DEFAULT_PROP, resolve_defaults
from ...events import GenericEventArguments
from ..mixins.cancelable_wait_element import CancelableWaitElement
from .leaflet_layer import Layer


class Leaflet(CancelableWaitElement, component='leaflet.js', esm={'nicegui-leaflet': 'dist'}, default_classes='nicegui-leaflet'):
    # pylint: disable=import-outside-toplevel
    from .leaflet_layers import GenericLayer as generic_layer
    from .leaflet_layers import ImageOverlay as image_overlay
    from .leaflet_layers import Marker as marker
    from .leaflet_layers import TileLayer as tile_layer
    from .leaflet_layers import VideoOverlay as video_overlay
    from .leaflet_layers import WmsLayer as wms_layer

    center = binding.BindableProperty(lambda sender, value: cast(Leaflet, sender).set_center(value))
    zoom = binding.BindableProperty(lambda sender, value: cast(Leaflet, sender).set_zoom(value))

    @resolve_defaults
    def __init__(self,
                 center: tuple[float, float] = DEFAULT_PROP | (0.0, 0.0),
                 zoom: int = DEFAULT_PROP | 13,
                 *,
                 options: dict | None = DEFAULT_PROP | None,
                 draw_control: bool | dict = DEFAULT_PROP | False,
                 hide_drawn_items: bool = DEFAULT_PROP | False,
                 additional_resources: list[str] | None = DEFAULT_PROP | None,
                 ) -> None:
        """Leaflet map

        This element is a wrapper around the `Leaflet <https://leafletjs.com/>`_ JavaScript library.

        :param center: initial center location of the map (latitude/longitude, default: (0.0, 0.0))
        :param zoom: initial zoom level of the map (default: 13)
        :param options: additional options passed to the Leaflet map (default: ``None``)
        :param draw_control: whether to show the draw toolbar (default: False)
        :param hide_drawn_items: whether to hide drawn items on the map (default: False, *added in version 2.0.0*)
        :param additional_resources: additional resources like CSS or JS files to load (default: None, *added in version 2.11.0*)
        """
        super().__init__()
        self.add_resource(Path(__file__).parent / 'dist')

        self.layers: list[Layer] = []
        self.is_initialized = False
        self._initialized_event = asyncio.Event()

        # read-write public API
        self.center = center
        self.zoom = zoom

        # internal state, mutates client state via _to_dict
        self._props['center'] = center
        self._props['zoom'] = zoom

        # client state
        self._client_center = center
        self._client_zoom = zoom

        self._props['options'] = {**(options or {})}
        self._props['draw-control'] = draw_control
        self._props['hide-drawn-items'] = hide_drawn_items
        self._props['additional-resources'] = additional_resources or []

        self.on('init', self._handle_init)
        self.on('map-moveend', self._handle_move_or_zoom_end)
        self.on('map-zoomend', self._handle_move_or_zoom_end)

        with self:  # so that a map created inside another map's block does not replace it as the current map
            self.tile_layer(
                url_template=r'https://{s}.tile.osm.org/{z}/{x}/{y}.png',
                options={'attribution': '&copy; <a href="https://openstreetmap.org">OpenStreetMap</a> contributors'},
            )

    def _handles_event_while_ignoring(self, event_type: str) -> bool:
        return event_type == 'init'

    def __enter__(self) -> Self:
        Layer._previous_leaflets.set((*Layer._previous_leaflets.get(), Layer._current_leaflet.get()))
        Layer._current_leaflet.set(weakref.ref(self))
        return super().__enter__()

    def __exit__(self, *_) -> None:
        super().__exit__(*_)
        *previous_leaflets, previous_leaflet = Layer._previous_leaflets.get()
        Layer._previous_leaflets.set(tuple(previous_leaflets))
        if previous_leaflets:  # inside an outer block; outside of all blocks the last map stays current as before
            Layer._current_leaflet.set(previous_leaflet)

    def __getattribute__(self, name: str) -> Any:
        attribute = super().__getattribute__(name)
        if isinstance(attribute, type) and issubclass(attribute, Layer):
            Layer._current_leaflet.set(weakref.ref(self))
        return attribute

    def _handle_init(self) -> None:
        self.is_initialized = True
        for layer in self.layers:
            self.run_method('add_layer', layer.to_dict(), layer.id)
        self._initialized_event.set()  # after adding the layers so that awaiting code can address them

    async def initialized(self) -> None:
        """Wait until the map is initialized.

        *Updated in version 3.17.0: Awaiting map initialization cancels the awaiting task
        when the map is deleted, e.g. because the client disconnected.*
        """
        await self._wait_for(self._initialized_event)

    def _handle_move_or_zoom_end(self, e: GenericEventArguments) -> None:
        self.center = self._client_center = e.args['center']
        self.zoom = self._client_zoom = e.args['zoom']

    def run_method(self, name: str, *args: Any, timeout: float = 1) -> AwaitableResponse:
        if not self.is_initialized:
            return NullResponse()
        return super().run_method(name, *args, timeout=timeout)

    def set_center(self, center: tuple[float, float]) -> Self:
        """Set the center location of the map."""
        if self._props['center'] != center:
            self._props['center'] = center
        return self

    def set_zoom(self, zoom: int) -> Self:
        """Set the zoom level of the map."""
        if self._props['zoom'] != zoom:
            self._props['zoom'] = zoom
        return self

    def remove_layer(self, layer: Layer) -> None:
        """Remove a layer from the map."""
        self.layers.remove(layer)
        self.run_method('remove_layer', layer.id)

    def clear_layers(self) -> None:
        """Remove all layers from the map."""
        self.layers.clear()
        self.run_method('clear_layers')

    def run_map_method(self, name: str, *args, timeout: float = 1) -> AwaitableResponse:
        r"""Run a method of the Leaflet map instance.

        Refer to the `Leaflet documentation <https://leafletjs.com/reference.html#map-methods-for-modifying-map-state>`_ for a list of methods.

        If the function is awaited, the result of the method call is returned.
        Otherwise, the method is executed without waiting for a response.

        :param name: name of the method (a prefix ":" indicates that the arguments are JavaScript expressions)
        :param \*args: arguments to pass to the method
        :param timeout: timeout in seconds (default: 1 second)

        :return: AwaitableResponse that can be awaited to get the result of the method call
        """
        return self.run_method('run_map_method', name, *args, timeout=timeout)

    def run_layer_method(self, layer_id: str, name: str, *args, timeout: float = 1) -> AwaitableResponse:
        r"""Run a method of a Leaflet layer.

        If the function is awaited, the result of the method call is returned.
        Otherwise, the method is executed without waiting for a response.

        :param layer_id: ID of the layer
        :param name: name of the method (a prefix ":" indicates that the arguments are JavaScript expressions)
        :param \*args: arguments to pass to the method
        :param timeout: timeout in seconds (default: 1 second)

        :return: AwaitableResponse that can be awaited to get the result of the method call
        """
        return self.run_method('run_layer_method', layer_id, name, *args, timeout=timeout)

    def _handle_delete(self) -> None:
        binding.remove(self.layers)
        super()._handle_delete()

    def _to_dict(self):
        if self._props['center'] != self._client_center or self._props['zoom'] != self._client_zoom:
            self.run_map_method('setView', self._props['center'], self._props['zoom'])
        return super()._to_dict()
