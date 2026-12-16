from collections.abc import MutableMapping
from typing import Any

from fastapi import FastAPI
from fastapi.testclient import TestClient
from starlette.middleware.base import BaseHTTPMiddleware

from nicegui import ui
from nicegui.nicegui import sio_app


async def test_http_disconnect_before_request_returns_400():
    """Premature http.disconnect before engineio reads receive() must not raise KeyError: 'REQUEST_METHOD'."""
    scope = {
        'type': 'http',
        'asgi': {'version': '3.0'},
        'http_version': '1.1',
        'method': 'GET',
        'scheme': 'http',
        'path': '/socket.io/',
        'raw_path': b'/socket.io/',
        'query_string': b'EIO=4&transport=polling',
        'headers': [],
    }
    sent: list[MutableMapping[str, Any]] = []

    async def receive():
        return {'type': 'http.disconnect'}

    async def send(message: MutableMapping[str, Any]) -> None:
        sent.append(message)

    await sio_app(scope, receive, send)
    assert sent[0]['type'] == 'http.response.start'
    assert sent[0]['status'] == 400
    assert sent[1] == {'type': 'http.response.body', 'body': b''}


async def test_http_disconnect_through_base_http_middleware():
    """Through BaseHTTPMiddleware, early http.disconnect must neither crash in engineio nor raise No response returned."""
    class PassthroughMiddleware(BaseHTTPMiddleware):
        async def dispatch(self, request, call_next):
            return await call_next(request)

    scope = {
        'type': 'http',
        'asgi': {'version': '3.0'},
        'http_version': '1.1',
        'method': 'POST',
        'scheme': 'http',
        'path': '/socket.io/',
        'raw_path': b'/socket.io/',
        'query_string': b'EIO=4&transport=polling&sid=nonexistent',
        'headers': [],
    }
    sent: list[MutableMapping[str, Any]] = []

    async def receive():
        return {'type': 'http.disconnect'}

    async def send(message: MutableMapping[str, Any]) -> None:
        sent.append(message)

    await PassthroughMiddleware(sio_app)(scope, receive, send)
    assert sent[0]['type'] == 'http.response.start'
    assert sent[0]['status'] == 400


async def test_websocket_disconnect_before_connect_closes_cleanly():
    """Premature websocket.disconnect before engineio reads receive() must close without raising KeyError."""
    scope = {
        'type': 'websocket',
        'asgi': {'version': '3.0'},
        'scheme': 'ws',
        'path': '/socket.io/',
        'raw_path': b'/socket.io/',
        'query_string': b'EIO=4&transport=websocket',
        'headers': [],
    }
    sent: list[MutableMapping[str, Any]] = []

    async def receive():
        return {'type': 'websocket.disconnect', 'code': 1005}

    async def send(message: MutableMapping[str, Any]) -> None:
        sent.append(message)

    await sio_app(scope, receive, send)
    assert sent == [{'type': 'websocket.close'}]


async def test_root_path_and_normal_polling_replay_first_event():
    """Normal HTTP polling requests still receive the first ASGI event and respect root_path stripping."""
    scope = {
        'type': 'http',
        'asgi': {'version': '3.0'},
        'http_version': '1.1',
        'method': 'GET',
        'scheme': 'http',
        'root_path': '/prefix',
        'path': '/prefix/socket.io/',
        'raw_path': b'/prefix/socket.io/',
        'query_string': b'EIO=4&transport=polling',
        'headers': [],
    }
    sent: list[MutableMapping[str, Any]] = []
    calls = 0

    async def receive():
        nonlocal calls
        calls += 1
        if calls == 1:
            return {'type': 'http.request', 'body': b'', 'more_body': False}
        return {'type': 'http.disconnect'}

    async def send(message: MutableMapping[str, Any]) -> None:
        sent.append(message)

    await sio_app(scope, receive, send)
    assert calls == 1
    assert scope['path'] == '/socket.io/'
    assert sent[0]['type'] == 'http.response.start'
    assert sent[0]['status'] == 200
    assert b'"sid"' in sent[1]['body']


def test_mounted_socketio_polling_through_nicegui_app(nicegui_reset_globals):
    """Mounted /_nicegui_ws/socket.io/ polling endpoint continues to work end-to-end through NiceGUI middlewares."""
    fastapi_app = FastAPI()

    @ui.page('/')
    def index():
        ui.label('ok')

    ui.run_with(fastapi_app, storage_secret='just a test')
    with TestClient(fastapi_app) as client:
        response = client.get('/_nicegui_ws/socket.io/?EIO=4&transport=polling')
    assert response.status_code == 200
    assert '"sid"' in response.text


async def test_mounted_socketio_http_disconnect_through_nicegui_middlewares(nicegui_reset_globals):
    """Early http.disconnect on mounted /_nicegui_ws/socket.io/ passes cleanly through NiceGUI's storage middlewares."""
    fastapi_app = FastAPI()
    ui.run_with(fastapi_app, storage_secret='just a test')

    async with fastapi_app.router.lifespan_context(fastapi_app):
        scope = {
            'type': 'http',
            'asgi': {'version': '3.0'},
            'http_version': '1.1',
            'method': 'POST',
            'scheme': 'http',
            'path': '/_nicegui_ws/socket.io/',
            'raw_path': b'/_nicegui_ws/socket.io/',
            'query_string': b'EIO=4&transport=polling&sid=test',
            'headers': [],
        }
        sent: list[MutableMapping[str, Any]] = []

        async def receive():
            return {'type': 'http.disconnect'}

        async def send(message: MutableMapping[str, Any]) -> None:
            sent.append(message)

        await fastapi_app(scope, receive, send)

    assert sent[0]['type'] == 'http.response.start'
    assert sent[0]['status'] == 400
