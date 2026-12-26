import asyncio
import base64
import gc
import time
import weakref
from collections.abc import Callable

from fastapi import Response

from nicegui import app, ui
from nicegui.testing import Screen, User


def test_leaflet(screen: Screen):
    m: ui.leaflet

    @ui.page('/')
    def page():
        nonlocal m
        m = ui.leaflet(center=(51.505, -0.09), zoom=13)
        ui.label().bind_text_from(m, 'center', lambda center: f'Center: {center[0]:.3f}, {center[1]:.3f}')
        ui.label().bind_text_from(m, 'zoom', lambda zoom: f'Zoom: {zoom}')

        ui.button('Zoom in', on_click=lambda: m.set_zoom(m.zoom + 1))
        ui.button('Zoom out', on_click=lambda: m.set_zoom(m.zoom - 1))

        ui.button('Berlin', on_click=lambda: m.set_center((52.520, 13.405)))
        ui.button('London', on_click=lambda: m.set_center((51.505, -0.090)))

    screen.open('/')
    assert screen.find_all_by_class('leaflet-pane')
    assert screen.find_all_by_class('leaflet-control-container')

    deadline = time.time() + 3
    while not m.is_initialized and time.time() < deadline:
        screen.wait(0.1)
    screen.should_contain('Center: 51.505, -0.090')
    screen.should_contain('Zoom: 13')

    screen.click('Zoom in')
    screen.should_contain('Zoom: 14')

    screen.click('Zoom out')
    screen.should_contain('Zoom: 13')

    screen.click('Berlin')
    screen.should_contain('Center: 52.520, 13.405')

    screen.click('London')
    screen.should_contain('Center: 51.505, -0.090')


def test_await_initialized(screen: Screen):
    @ui.page('/')
    async def page():
        m = ui.leaflet()
        marker = m.marker(latlng=(51.5, -0.1))
        await m.initialized()
        await m.initialized()  # should not cause re-rendering warning
        latlng = await marker.run_method('getLatLng')  # the layer has to exist already
        ui.label(f'Marker at {latlng["lat"]}, {latlng["lng"]}')

    screen.open('/')
    screen.should_contain('Marker at 51.5, -0.1')
    assert not screen.caplog.records


def test_leaflet_unhide(screen: Screen):
    requested_tiles = set()

    @app.get('/mock_tile/{z}/{x}/{y}')
    def mock_tile(z: str, x: str, y: str) -> Response:
        requested_tiles.add((z, x, y))
        return Response(base64.b64decode('R0lGODlhAQABAIAAAP///wAAACwAAAAAAQABAAACAkQBADs='))

    @ui.page('/')
    def page():
        with ui.card().classes('w-full h-64') as card:
            m = ui.leaflet()
            m.wms_layer(url_template='/mock_tile/{{z}}/{{x}}/{{y}}')
            card.visible = False
        ui.button('Show map card', on_click=lambda: card.set_visibility(True))
        ui.button('Hide map', on_click=lambda: m.set_visibility(False))
        ui.button('Show map again', on_click=lambda: m.set_visibility(True))

    screen.open('/')
    screen.click('Show map card')
    screen.wait(0.5)
    assert len(requested_tiles) == 8

    tile_width = 'document.querySelector(".leaflet-tile")?.offsetWidth'
    screen.wait_for_js(tile_width, 256)
    screen.click('Hide map')
    screen.wait_for_js(tile_width, 0)
    screen.click('Show map again')
    screen.wait_for_js(tile_width, 256)


def test_leaflet_initializes_when_created_hidden(screen: Screen):
    @ui.page('/')
    def page():
        with ui.leaflet(center=(51.505, -0.09), zoom=13).set_visibility(False) as leaflet:
            leaflet.marker(latlng=(51.505, -0.09))
        ui.button('Show', on_click=lambda: leaflet.set_visibility(True))

    screen.open('/')
    screen.click('Show')

    # the init event is emitted once when the component mounts, so it must not be dropped while the map is hidden;
    # otherwise the map is never created and the marker never shows up
    screen.wait_for(lambda: bool(screen.find_all_by_class('leaflet-marker-icon')))


async def test_leaflet_is_collected_after_client_deletion(user: User):
    held = []  # stands in for a timer or handler holding the map
    objects: weakref.WeakSet = weakref.WeakSet()

    @ui.page('/')
    def page():
        m = ui.leaflet(center=(51.5, -0.09))
        held.append(m)
        objects.add(m)

    await user.open('/')
    assert user.client is not None
    user.client.delete()
    held[0].marker(latlng=(51.5, -0.09))  # late access puts the map into the Layer/Leaflet reference cycle
    held.clear()  # the timer finishes and drops its reference
    gc.collect()
    assert len(objects) == 0


async def test_layer_constructed_after_await_lands_in_own_map(create_user: Callable[[], User]):
    first_waiting = asyncio.Event()
    other_map_entered = asyncio.Event()
    results: list[bool] = []

    @ui.page('/first')
    async def first():
        with ui.leaflet() as m:
            first_waiting.set()
            await other_map_entered.wait()
            results.append(ui.leaflet.marker(latlng=(51.5, -0.09)).leaflet is m)

    @ui.page('/second')
    async def second():
        await first_waiting.wait()
        with ui.leaflet():
            other_map_entered.set()

    await asyncio.gather(create_user().open('/first'), create_user().open('/second'))
    assert results == [True]


def test_marker_draggable_after_init(screen: Screen):
    shared_opts = {'opacity': 0.8}
    results: list[bool] = []

    @ui.page('/')
    async def page():
        m = ui.leaflet(center=(51.5, -0.09), zoom=13)
        m.marker(latlng=m.center, options=shared_opts).draggable(True)
        await m.initialized()
        marker = m.marker(latlng=m.center, options=shared_opts)
        non_interactive = m.marker(latlng=m.center, options={'interactive': False})
        results.append('draggable' not in shared_opts)
        try:
            non_interactive.draggable(True)
            results.append(False)
        except ValueError:
            results.append(True)
        non_interactive.draggable(False)
        ui.button('Enable drag', on_click=lambda: results.append(marker.draggable(True) is marker))
        ui.button('Disable drag', on_click=lambda: marker.draggable(False))
        ui.label('Ready')

    screen.open('/')
    screen.should_contain('Ready')
    screen.wait_for_js('document.querySelectorAll(".leaflet-marker-icon").length', 3)
    screen.wait_for_js('document.querySelectorAll(".leaflet-marker-draggable").length', 1)

    screen.click('Enable drag')
    screen.wait_for_js('document.querySelectorAll(".leaflet-marker-draggable").length', 2)

    screen.click('Disable drag')
    screen.wait_for_js('document.querySelectorAll(".leaflet-marker-draggable").length', 1)
    assert results == [True, True, True]
