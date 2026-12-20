import asyncio
import mimetypes
import multiprocessing
import sys
import urllib.parse
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import socketio
from fastapi import HTTPException, Request
from fastapi.exception_handlers import http_exception_handler
from fastapi.responses import FileResponse, Response
from starlette.exceptions import HTTPException as StarletteHTTPException

from . import air, core, favicon, helpers, json, run, welcome
from .app import App
from .client import Client
from .dependencies import dynamic_resources, esm_modules, js_components, libraries, resources, vue_components
from .error import error_content
from .json import NiceGUIJSONResponse
from .logging import log
from .page import page
from .page_arguments import PageArguments, builder_annotations
from .staticfiles import CacheControlledStaticFiles
from .version import __version__


@asynccontextmanager
async def _lifespan(_: App):
    await _startup()
    try:
        yield
    finally:
        await _shutdown()


class SocketIoApp(socketio.ASGIApp):
    """Custom ASGI app to handle root_path and HTTP requests aborted by the client.

    - root_path: workaround for https://github.com/miguelgrinberg/python-engineio/pull/345
    - aborted requests: python-engineio raises a ``KeyError`` or, once
      https://code.miguelgrinberg.com/miguelgrinberg/python-engineio/issues/10006 is released, doesn't respond at all.
      But Starlette's ``BaseHTTPMiddleware`` needs a response and raises a ``RuntimeError`` without one.
    """

    async def __call__(self, scope, receive, send):
        root_path = scope.get('root_path')
        if root_path and scope['path'].startswith(root_path):
            scope['path'] = scope['path'][len(root_path):]
        if scope['type'] != 'http':
            await super().__call__(scope, receive, send)
            return

        first_message = await receive()
        if first_message['type'] == 'http.disconnect':
            await Response(status_code=400)(scope, receive, send)
            return

        messages = [first_message]

        async def replay_receive():
            return messages.pop() if messages else await receive()

        await super().__call__(scope, replay_receive, send)


# NOTE: message types that NiceGUI emits without bytes (see `Client` and `Outbox`); `download` may carry bytes;
# a message type missing here is only searched for bytes, which costs performance but nothing else
_EVENTS_WITHOUT_BYTES = frozenset({'update', 'load_js_components', 'run_javascript', 'open', 'notify'})


class _Packet(socketio.packet.Packet):
    """Socket.IO packet that skips the search for bytes in NiceGUI's own messages without bytes.

    NiceGUI sends bytes only with ``download`` messages; its other messages must be JSON-serializable anyway.
    Skipping the recursive search through them makes emitting large element updates considerably cheaper.
    Event data has the form ``[event_name, *args]`` as defined by the Socket.IO protocol.
    The check only looks at the event name, so events and acks emitted by user code under one of these names
    are skipped as well and must not carry bytes;
    any other data is checked by the original implementation.
    """

    @classmethod
    def data_is_binary(cls, data: Any, *args: Any, **kwargs: Any) -> bool:
        if isinstance(data, list) and data and isinstance(data[0], str) and data[0] in _EVENTS_WITHOUT_BYTES:
            return False
        # call the base class explicitly, so that its recursion into nested lists does not end up here again
        return socketio.packet.Packet.data_is_binary(data, *args, **kwargs)


core.app = app = App(default_response_class=NiceGUIJSONResponse, lifespan=_lifespan)
core.app.storage.general.initialize_sync()
core.sio = sio = socketio.AsyncServer(async_mode='asgi', cors_allowed_origins='*',
                                      serializer=_Packet, json=json)  # custom orjson wrapper
sio_app = SocketIoApp(socketio_server=sio, socketio_path='/socket.io')
app.mount('/_nicegui_ws/', sio_app)


mimetypes.add_type('text/javascript', '.js')
mimetypes.add_type('text/javascript', '.mjs')
mimetypes.add_type('text/css', '.css')

static_files = CacheControlledStaticFiles(
    directory=(Path(__file__).parent / 'static').resolve(),
    follow_symlink=True,
)
app.mount(f'/_nicegui/{__version__}/static', static_files, name='static')


def _get_sitemap(request: Request) -> Response:
    if app.sitemap.base_url is not None:
        base_url = app.sitemap.base_url
    else:
        prefix = request.headers.get('X-Forwarded-Prefix', '') + request.scope.get('root_path', '')
        base_url = f'{request.url.scheme}://{request.url.netloc}{prefix}'
    return Response(content=app.sitemap.to_xml(base_url), media_type='application/xml')


def _register_sitemap_route() -> None:
    """Register ``/sitemap.xml`` at startup, mirroring how ``/favicon.ico`` is set up.

    Registering here rather than at import time gives a single steady-state invariant: there is at
    most one ``/sitemap.xml`` route, and it is the user's if they defined one. Two things fall out:

    * a user-defined ``@ui.page('/sitemap.xml')`` / ``@app.get('/sitemap.xml')`` — already in place
      by the time startup runs — wins, because we skip registering ours when one exists;
    * an app that opted no page in keeps its original ``404`` instead of serving an empty ``<urlset/>``.

    Only routes present before startup are detected; a ``/sitemap.xml`` added dynamically after
    startup would still be shadowed by ours.
    """
    # Drop a route left by an earlier startup so each startup re-decides from scratch (idempotent):
    # otherwise a second startup with an emptied registry would keep serving a stale empty sitemap.
    app.routes[:] = [route for route in app.routes if getattr(route, 'endpoint', None) is not _get_sitemap]
    if next(app.sitemap.entries(), None) is None:
        return  # nothing opted in → keep the app's pre-existing 404 rather than an empty sitemap
    if any(getattr(route, 'path', None) == '/sitemap.xml' for route in app.routes):
        return  # a user-defined route already claims the path → let theirs win
    app.add_route('/sitemap.xml', _get_sitemap, include_in_schema=False)


@app.get(f'/_nicegui/{__version__}' + '/libraries/{key:path}')
def _get_library(key: str) -> FileResponse:
    is_map = key.endswith('.map')
    dict_key = key[:-4] if is_map else key
    if dict_key in libraries:
        path = libraries[dict_key].path
        if is_map:
            path = path.with_name(path.name + '.map')
        if path.is_file():
            return FileResponse(path, media_type='text/javascript')
    raise HTTPException(status_code=404, detail=f'library "{key}" not found')


@app.get(f'/_nicegui/{__version__}' + '/components/{key:path}')
def _get_component(key: str) -> Response:
    if key in js_components and js_components[key].path.is_file():
        return FileResponse(js_components[key].path, media_type='text/javascript')
    elif key in vue_components:
        return Response(vue_components[key].script, media_type='text/javascript')
    raise HTTPException(status_code=404, detail=f'component "{key}" not found')


@app.get(f'/_nicegui/{__version__}' + '/resources/{key}/{path:path}')
def _get_resource(key: str, path: str) -> FileResponse:
    if key in resources:
        filepath = resources[key].path / path
        if not filepath.resolve().is_relative_to(resources[key].path.resolve()):
            raise HTTPException(status_code=403, detail='forbidden')
        if filepath.is_file():
            media_type, _ = mimetypes.guess_type(filepath)
            return FileResponse(filepath, media_type=media_type)
    raise HTTPException(status_code=404, detail=f'resource "{key}" not found')


@app.get(f'/_nicegui/{__version__}' + '/dynamic_resources/{name}')
def _get_dynamic_resource(name: str) -> Response:
    if name in dynamic_resources:
        return dynamic_resources[name].function()
    raise HTTPException(status_code=404, detail=f'dynamic resource "{name}" not found')


@app.get(f'/_nicegui/{__version__}' + '/esm/{key}/{path:path}')
def _get_esm(key: str, path: str) -> FileResponse:
    if key in esm_modules:
        filepath = esm_modules[key].path / path
        if not filepath.resolve().is_relative_to(esm_modules[key].path.resolve()):
            raise HTTPException(status_code=403, detail='forbidden')
        if filepath.is_file():
            media_type, _ = mimetypes.guess_type(filepath)
            return FileResponse(filepath, media_type=media_type)
    raise HTTPException(status_code=404, detail=f'ESM module "{key}" not found')


async def _startup() -> None:
    """Handle the startup event."""
    if not app.config.has_run_config:
        argv0 = Path(sys.argv[0]) if sys.argv else Path()
        is_dash_m_package = argv0.name == '__main__.py' and (argv0.parent / '__init__.py').is_file()
        if multiprocessing.current_process().name != 'MainProcess' and is_dash_m_package:
            raise RuntimeError('\n\nAuto-reload is not supported when running a package with `python -m`.\n'
                               'Pass `reload=False` to ui.run() to start the server.')
        raise RuntimeError('\n\n'
                           'You must call ui.run() to start the server.\n'
                           'If ui.run() is behind a main guard\n'
                           '   if __name__ == "__main__":\n'
                           'remove the guard or replace it with\n'
                           '   if __name__ in {"__main__", "__mp_main__"}:\n'
                           'to allow for multiprocessing.')
    await welcome.collect_urls()
    # ping interval and timeout need to be lower than the reconnect timeout, but can't be too low
    sio.eio.ping_interval = max(app.config.reconnect_timeout * 0.8, 4)
    sio.eio.ping_timeout = max(app.config.reconnect_timeout * 0.4, 2)
    if core.app.config.favicon:
        if helpers.is_file(core.app.config.favicon):
            app.add_route('/favicon.ico', lambda _: FileResponse(core.app.config.favicon))  # type: ignore[arg-type]
        else:
            app.add_route('/favicon.ico', lambda _: favicon.get_favicon_response())
    else:
        app.add_route('/favicon.ico', lambda _: FileResponse(Path(__file__).parent / 'static' / 'favicon.ico'))
    _register_sitemap_route()
    core.loop = asyncio.get_running_loop()
    run.setup()
    app.start()
    air.connect()


async def _shutdown() -> None:
    """Handle the shutdown event."""
    if app.native.main_window:
        app.native.main_window.signal_server_shutdown()
    air.disconnect()
    try:
        await app.stop()
    finally:
        run.tear_down()


@app.exception_handler(404)
async def _exception_handler_404(request: Request, exception: Exception) -> Response:
    if (endpoint := request.scope.get('endpoint')) is not None and endpoint is not app and not request.scope.get('nicegui_page_path') and isinstance(exception, StarletteHTTPException):
        # non-page endpoints raising 404 should get JSON, not our HTML error page
        # match Starlette's HTTPException (the base class) so e.g. auth dependencies that raise it directly are covered
        # when mounted via ui.run_with(), the parent's Mount sets endpoint=app even if no inner route matched — exclude that case
        return await http_exception_handler(request, exception)
    root = core.root
    if root is not None:
        kwargs = {
            name: PageArguments._convert_parameter(  # pylint: disable=protected-access
                request.query_params[name],
                annotation,
            )
            for name, annotation in builder_annotations(root).items()
            if name in request.query_params and name != 'request'
        }
        return await page('')._wrap(root)(request=request, **kwargs)  # pylint: disable=protected-access
    log.warning(f'{request.url} not found')
    with Client(page(''), request=request) as client:
        error_content(404, exception)
    return client.build_response(request, 404)


@app.exception_handler(Exception)
async def _exception_handler_500(request: Request, exception: Exception) -> Response:
    if not request.scope.get('nicegui_page_path'):
        raise exception  # Simply return "Internal Server Error", just like FastAPI would do
    log.exception(exception)
    with Client(page(''), request=request) as client:
        error_content(500, exception)
    return client.build_response(request, 500)


@sio.on('connect')
async def _on_connect(sid: str, data: dict[str, Any], _=None) -> None:
    query = {k: v[0] for k, v in urllib.parse.parse_qs(data.get('QUERY_STRING', '')).items()}
    if query.get('implicit_handshake') == 'true' and not await _on_handshake(sid, query):
        raise socketio.exceptions.ConnectionRefusedError('Implicit handshake failed')


@sio.on('handshake')
async def _on_handshake(sid: str, data: dict[str, Any]) -> bool:
    client = Client.instances.get(data['client_id'])
    if not client:
        return False
    is_test = sid.startswith('test-')
    environ = None if is_test else sio.get_environ(sid)
    if not client.accept_handshake(sid, data['tab_id'], environ):
        return False
    if is_test:
        client.environ = {'asgi.scope': {'description': 'test client', 'type': 'test'}}
    else:
        client.environ = environ
        await sio.enter_room(sid, client.id)
    await client.handle_handshake(sid, data['tab_id'], data.get('old_tab_id'),
                                  data['document_id'], data.get('next_message_id'))
    return True


@sio.on('disconnect')
def _on_disconnect(sid: str) -> None:
    for room in sio.rooms(sid):  # the handshake put the socket in a room named after its client
        if client := Client.instances.get(room):
            client.handle_disconnect(sid)


@sio.on('event')
def _on_event(_: str, msg: dict) -> None:
    client = Client.instances.get(msg['client_id'])
    if not client or not client.has_socket_connection:
        return
    client.handle_event(msg)


@sio.on('javascript_response')
def _on_javascript_response(_: str, msg: dict) -> None:
    if client := Client.instances.get(msg['client_id']):
        client.handle_javascript_response(msg)


@sio.on('ack')
def _on_ack(_: str, msg: dict) -> None:
    if client := Client.instances.get(msg['client_id']):
        client.outbox.prune_history(msg['next_message_id'])


@sio.on('log')
def _on_log(_: str, msg: dict) -> None:
    if client := Client.instances.get(msg['client_id']):
        client.handle_log_message(msg)
