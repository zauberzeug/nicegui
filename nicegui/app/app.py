import asyncio
import contextlib
import inspect
import os
import platform
import secrets
import signal
import threading
import time
import urllib.parse
from collections import Counter
from collections.abc import Callable, Iterable, Iterator
from enum import Enum
from pathlib import Path

from fastapi import APIRouter, FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse
from fastapi.routing import RouteContext, iter_route_contexts
from starlette.routing import Route

from .. import background_tasks, binding, core, helpers
from ..client import Client
from ..elements.mixins.color_elements import QUASAR_COLORS
from ..logging import log
from ..native import NativeConfig
from ..observables import ObservableSet
from ..server import Server
from ..slot import Slot
from ..staticfiles import CacheControlledStaticFiles
from ..storage import PersistentDict, Storage
from .app_config import AppConfig
from .range_response import get_range_response

USER_STORAGE_PRUNE_INTERVAL = 10.0


class State(Enum):
    STOPPED = 0
    STARTING = 1
    STARTED = 2
    STOPPING = 3


class App(FastAPI):
    from ..timer import Timer as timer  # pylint: disable=import-outside-toplevel

    def __init__(self, **kwargs) -> None:
        super().__init__(**kwargs, docs_url=None, redoc_url=None, openapi_url=None)
        self.native = NativeConfig()
        self.storage = Storage()
        self.urls: ObservableSet[str] = ObservableSet()
        self._state: State = State.STOPPED
        self.config = AppConfig()

        self._startup_handlers: list[Callable] = []
        self._shutdown_handlers: list[Callable] = []
        self._connect_handlers: list[Callable] = []
        self._disconnect_handlers: list[Callable] = []
        self._delete_handlers: list[Callable] = []
        self._exception_handlers: list[Callable] = [log.exception]
        self._page_exception_handler: Callable | None = None
        self._auto_route_holders: Counter[str] = Counter()

        self.colors()  # populate Quasar config with default colors

    @property
    def is_starting(self) -> bool:
        """Return whether NiceGUI is starting."""
        return self._state == State.STARTING

    @property
    def is_started(self) -> bool:
        """Return whether NiceGUI is started."""
        return self._state == State.STARTED

    @property
    def is_stopping(self) -> bool:
        """Return whether NiceGUI is stopping."""
        return self._state == State.STOPPING

    @property
    def is_stopped(self) -> bool:
        """Return whether NiceGUI is stopped."""
        return self._state == State.STOPPED

    def start(self) -> None:
        """Start NiceGUI. (For internal use only.)"""
        self._state = State.STARTING
        for t in self._startup_handlers:
            self.safe_invoke(t)
        self.on_shutdown(self.storage.on_shutdown)
        self.on_shutdown(background_tasks.teardown)
        background_tasks.create(binding.refresh_loop(), name='refresh bindings')
        self.timer(10, Client.prune_instances)
        self.timer(10, Slot.prune_stacks)
        self.timer(10, prune_tab_storage)
        if self.storage.secret is not None:
            self.timer(USER_STORAGE_PRUNE_INTERVAL, prune_user_storage)
        self._state = State.STARTED

    async def stop(self) -> None:
        """Stop NiceGUI. (For internal use only.)"""
        self._state = State.STOPPING
        for handler in self._shutdown_handlers:
            try:
                result = handler(self) if len(inspect.signature(handler).parameters) == 1 else handler()
                if helpers.should_await(result):
                    await result
            except asyncio.CancelledError:  # e.g. from awaiting a task the handler has just cancelled
                if (task := asyncio.current_task()) is not None and task.cancelling():
                    raise  # the shutdown itself is being cancelled
                log.exception(f'Shutdown handler {getattr(handler, "__name__", handler)} was cancelled')
            except Exception as e:  # one failing handler must not prevent the others from running
                self.handle_exception(e)
        self._state = State.STOPPED

    def safe_invoke(self, func: Callable) -> None:
        """Invoke the potentially async function and catch any exceptions."""
        try:
            result = func()
            if helpers.should_await(result):
                background_tasks.create(result, name=f'func {func.__name__ if hasattr(func, "__name__") else func}')
        except Exception as e:
            self.handle_exception(e)

    def on_connect(self, handler: Callable) -> None:
        """Called every time a new client connects to NiceGUI.

        The callback can be synchronous or asynchronous and has an optional parameter of ``nicegui.Client``.
        """
        if core.is_script_mode_re_execution():
            return  # already registered on the script's first execution
        self._connect_handlers.append(helpers.normalize_lifecycle_handler(handler, 'app.on_connect()'))

    def on_disconnect(self, handler: Callable) -> None:
        """Called every time a new client disconnects from NiceGUI.

        The callback can be synchronous or asynchronous and has an optional parameter of ``nicegui.Client``.

        *Updated in version 3.0.0: The handler is also called when a client reconnects.*
        """
        if core.is_script_mode_re_execution():
            return  # already registered on the script's first execution
        self._disconnect_handlers.append(helpers.normalize_lifecycle_handler(handler, 'app.on_disconnect()'))

    def on_delete(self, handler: Callable) -> None:
        """Called when a client is deleted.

        The callback can be synchronous or asynchronous and has an optional parameter of ``nicegui.Client``.

        *Added in version 3.0.0*
        """
        if core.is_script_mode_re_execution():
            return  # already registered on the script's first execution
        self._delete_handlers.append(helpers.normalize_lifecycle_handler(handler, 'app.on_delete()'))

    def on_startup(self, handler: Callable) -> None:
        """Called when NiceGUI is started or restarted.

        The callback can be synchronous or asynchronous.

        Needs to be called before ``ui.run()``.
        """
        if core.is_script_mode_re_execution():
            return  # already registered on the script's first execution
        if self.is_started:
            raise RuntimeError('Unable to register another startup handler. NiceGUI has already been started.')
        self._startup_handlers.append(helpers.normalize_lifecycle_handler(handler, 'app.on_startup()'))

    def on_shutdown(self, handler: Callable) -> None:
        """Called when NiceGUI is shut down or restarted.

        The callback can be synchronous or asynchronous.
        When NiceGUI is shut down or restarted, all tasks still in execution will be automatically canceled.
        """
        if core.is_script_mode_re_execution():
            return  # already registered on the script's first execution
        self._shutdown_handlers.append(helpers.normalize_lifecycle_handler(handler, 'app.on_shutdown()'))

    def on_exception(self, handler: Callable) -> None:
        """Called when an exception occurs.

        The callback has an optional parameter of ``Exception``.
        """
        if core.is_script_mode_re_execution():
            return  # already registered on the script's first execution
        self._exception_handlers.append(handler)

    def handle_exception(self, exception: Exception) -> None:
        """Handle an exception by invoking all registered exception handlers."""
        for slot in reversed(Slot.get_stack()):  # don't enter script mode by accessing `context.slot_stack`
            with contextlib.suppress(RuntimeError):  # the slot's parent element or its client may have been deleted
                slot.parent.client.handle_exception(exception)
                break

        for handler in self._exception_handlers:
            name = getattr(handler, '__name__', handler)
            try:
                result = handler() if not inspect.signature(handler).parameters else handler(exception)
            except Exception:  # one failing handler must not prevent the others from running
                log.exception(f'Exception handler {name} raised an exception')
                continue
            if helpers.should_await(result):
                background_tasks.create(result, name=f'exception {name}')

    def on_page_exception(self, handler: Callable) -> None:
        """Called when an exception occurs in a page and allows creating a custom error page.

        The callback can accept an optional ``Exception`` as argument.
        All UI elements created in the callback are displayed on the error page.
        Asynchronous handlers are currently not supported.

        *Added in version 2.20.0*
        """
        self._page_exception_handler = handler

    def shutdown(self) -> None:
        """Shut down NiceGUI.

        This will programmatically stop the server.
        """
        if self.native.main_window:
            self.native.main_window.destroy()
        if self.config.reload or Server.instance.config.should_reload:
            os.kill(os.getppid(), getattr(signal, 'CTRL_C_EVENT' if platform.system() == 'Windows' else 'SIGINT'))
        else:
            Server.instance.should_exit = True

    def add_static_files(self,
                         url_path: str,
                         local_directory: str | Path,
                         *,
                         follow_symlink: bool = False,
                         max_cache_age: int = 3600) -> None:
        """Add a directory of static files.

        ``add_static_files()`` makes a local directory available at the specified endpoint, e.g. ``'/static'``.
        This is useful for providing local data like images to the frontend.
        Otherwise the browser would not be able to access the files.
        Only put non-security-critical files in there, as they are accessible to everyone.

        To make a single file accessible, you can use ``add_static_file()``.
        For media files which should be streamed, you can use ``add_media_files()`` or ``add_media_file()`` instead.

        :param url_path: string that starts with a slash "/" and identifies the path at which the files should be served
        :param local_directory: local folder with files to serve as static content
        :param follow_symlink: whether to follow symlinks (default: False)
        :param max_cache_age: value for max-age set in Cache-Control header (*added in version 2.8.0*)
        """
        if url_path == '/':
            raise ValueError('''Path cannot be "/", because it would hide NiceGUI's internal "/_nicegui" route.''')
        if max_cache_age < 0:
            raise ValueError('''Value of max_cache_age must be a positive integer or 0.''')

        handler = CacheControlledStaticFiles(
            directory=local_directory, follow_symlink=follow_symlink, max_cache_age=max_cache_age)

        @self.get(url_path.rstrip('/') + '/{path:path}')  # prevent double slashes in route pattern
        async def static_file(request: Request, path: str = '') -> Response:
            return await handler.get_response(path, request.scope)

    def add_static_file(self, *,
                        local_file: str | Path,
                        url_path: str | None = None,
                        single_use: bool = False,
                        strict: bool = True,
                        max_cache_age: int = 3600) -> str:
        """Add a single static file.

        Allows a local file to be accessed online with enabled caching.
        If ``url_path`` is not specified, a path will be generated.

        To make a whole folder of files accessible, use ``add_static_files()`` instead.
        For media files which should be streamed, you can use ``add_media_files()`` or ``add_media_file()`` instead.

        :param local_file: local file to serve as static content
        :param url_path: string that starts with a slash "/" and identifies the path at which the file should be served (default: None -> auto-generated URL path)
        :param single_use: whether to remove the route after the file has been downloaded once (default: False)
            (only an auto-generated ``url_path`` is unguessable, an explicit one is the caller's responsibility)
        :param strict: whether to raise a ``FileNotFoundError`` if the file does not exist (default: True, *added in version 2.12.0*)
        :param max_cache_age: value for max-age set in Cache-Control header (*added in version 2.8.0*, ignored in favor of ``no-store`` if ``single_use`` is True)
        :return: encoded URL which can be used to access the file
        """
        if max_cache_age < 0:
            raise ValueError('''Value of max_cache_age must be a positive integer or 0.''')

        file = Path(local_file).resolve()
        if strict and not file.is_file():
            raise FileNotFoundError(f'File not found: {file}')
        token = secrets.token_urlsafe(32) if single_use else helpers.hash_file_path(file)
        path = f'/_nicegui/auto/static/{token}/{file.name}' if url_path is None else url_path
        if url_path is None and not single_use and self._add_auto_route_holder(path) > 1:
            return urllib.parse.quote(path)  # another holder has already registered the route
        consume = self._single_use_guard(path) if single_use else None
        cache_control = 'no-store' if single_use else f'public, max-age={max_cache_age}'

        @self.get(path, include_in_schema=not single_use)  # never list a single-use URL in the OpenAPI schema
        def read_item() -> FileResponse:
            if consume is not None:
                consume()
            return FileResponse(file, headers={'Cache-Control': cache_control})

        return urllib.parse.quote(path)

    def add_media_files(self, url_path: str, local_directory: str | Path) -> None:
        """Add a directory of media files.

        ``add_media_files()`` allows local files to be streamed from a specified endpoint, e.g. ``'/media'``.
        This should be used for media files to support proper streaming.
        Otherwise the browser would not be able to access and load the files incrementally or jump to different positions in the stream.
        Only put non-security-critical files in there, as they are accessible to everyone.

        To make a single file accessible via streaming, you can use ``add_media_file()``.
        For small static files, you can use ``add_static_files()`` or ``add_static_file()`` instead.

        :param url_path: string that starts with a slash "/" and identifies the path at which the files should be served
        :param local_directory: local folder with files to serve as media content
        """
        @self.get(url_path.rstrip('/') + '/{filename:path}')  # prevent double slashes in route pattern
        def read_item(request: Request, filename: str, nicegui_chunk_size: int = 8192) -> Response:
            local_dir = Path(local_directory).resolve()
            filepath = (local_dir / filename).resolve()
            if not filepath.is_relative_to(local_dir) or not filepath.is_file():
                raise HTTPException(status_code=404, detail='Not Found')
            return get_range_response(filepath, request, chunk_size=nicegui_chunk_size)

    def add_media_file(self, *,
                       local_file: str | Path,
                       url_path: str | None = None,
                       single_use: bool = False,
                       strict: bool = True) -> str:
        """Add a single media file.

        Allows a local file to be streamed.
        If ``url_path`` is not specified, a path will be generated.

        To make a whole folder of media files accessible via streaming, use ``add_media_files()`` instead.
        For small static files, you can use ``add_static_files()`` or ``add_static_file()`` instead.

        :param local_file: local file to serve as media content
        :param url_path: string that starts with a slash "/" and identifies the path at which the file should be served (default: None -> auto-generated URL path)
        :param single_use: whether to remove the route after the media file has been downloaded once (default: False)
            (only an auto-generated ``url_path`` is unguessable, an explicit one is the caller's responsibility)
        :param strict: whether to raise a ``FileNotFoundError`` if the file does not exist (default: True, *added in version 2.12.0*)
        :return: encoded URL which can be used to access the file
        """
        file = Path(local_file).resolve()
        if strict and not file.is_file():
            raise FileNotFoundError(f'File not found: {file}')
        token = secrets.token_urlsafe(32) if single_use else helpers.hash_file_path(file)
        path = f'/_nicegui/auto/media/{token}/{file.name}' if url_path is None else url_path
        if url_path is None and not single_use and self._add_auto_route_holder(path) > 1:
            return urllib.parse.quote(path)  # another holder has already registered the route
        consume = self._single_use_guard(path) if single_use else None

        @self.get(path, include_in_schema=not single_use)  # never list a single-use URL in the OpenAPI schema
        def read_item(request: Request, nicegui_chunk_size: int = 8192) -> Response:
            if consume is not None:
                consume()
            response = get_range_response(file, request, chunk_size=nicegui_chunk_size)
            if consume is not None:
                response.headers['Cache-Control'] = 'no-store'
            return response

        return urllib.parse.quote(path)

    def colors(self, *,
               primary: str = '#5898d4',
               secondary: str = '#26a69a',
               accent: str = '#9c27b0',
               dark: str = '#1d1d1d',
               dark_page: str = '#121212',
               positive: str = '#21ba45',
               negative: str = '#c10015',
               info: str = '#31ccec',
               warning: str = '#f2c037',
               **custom_colors: str) -> None:
        r"""Color Theming

        Sets the main colors (primary, secondary, accent, ...) used by `Quasar <https://quasar.dev/style/theme-builder>`_ on an application-wide basis.

        Note: Use ``ui.colors()`` if you want to set colors after a page has been rendered on a per-page basis.

        *Added in version 3.6.0*

        :param primary: Primary color (default: "#5898d4")
        :param secondary: Secondary color (default: "#26a69a")
        :param accent: Accent color (default: "#9c27b0")
        :param dark: Dark color (default: "#1d1d1d")
        :param dark_page: Dark page color (default: "#121212")
        :param positive: Positive color (default: "#21ba45")
        :param negative: Negative color (default: "#c10015")
        :param info: Info color (default: "#31ccec")
        :param warning: Warning color (default: "#f2c037")
        :param \*\*custom_colors: Custom color definitions for branding
        """
        brand: dict[str, str] = self.config.quasar_config['brand']
        brand['primary'] = primary
        brand['secondary'] = secondary
        brand['accent'] = accent
        brand['dark'] = dark
        brand['dark-page'] = dark_page
        brand['positive'] = positive
        brand['negative'] = negative
        brand['info'] = info
        brand['warning'] = warning
        brand.update({name.replace('_', '-'): value for name, value in custom_colors.items()})
        QUASAR_COLORS.update({name.replace('_', '-') for name in custom_colors})

    def remove_route(self, path: str, *, methods: Iterable[str] | None = None) -> None:
        """Remove routes with the given path, including those of included routers.

        :param path: path of the routes to remove
        :param methods: only remove routes serving one of these HTTP methods (default: ``None``, all routes, *added in version 4.3.0*)
        """
        self._auto_route_holders.pop(path, None)
        routers = list(self._iter_routers())
        # check the raw routes first: building the effective routes of included routers is expensive
        if not any(path.endswith(route_path) for router in routers for route in router.routes
                   if isinstance(route_path := getattr(route, 'path', None), str)):
            return
        if methods is not None:
            methods = {method.upper() for method in methods}
        removed = {
            id(route.original_route) for route in self._iter_routes()
            if route.path == path and (
                methods is None
                or (route_methods := getattr(route.original_route, 'methods', ())) is None  # serves all methods
                or not methods.isdisjoint(route_methods)
            )
        }
        for router in routers:
            if any(id(route) in removed for route in router.routes):
                if sum(candidate is router for candidate in routers) > 1:
                    helpers.warn_once(f'Removed {path} from a router that is included more than once, '
                                      'so it is removed from all of its includes.')
                router.routes[:] = [route for route in router.routes if id(route) not in removed]
                self._mark_routes_changed([router])

    def _iter_routes(self) -> Iterator[RouteContext]:
        """Iterate over all routes, including those of included routers.

        FastAPI keeps an included router as a single lazy entry in ``routes``.
        This method looks inside and yields its routes with their full paths.
        Use ``original_route`` to modify a route and call ``_mark_routes_changed`` afterwards.
        """
        yield from iter_route_contexts(self.routes)

    def _iter_http_routes(self) -> Iterator[RouteContext]:
        """Iterate over all HTTP routes, including those of included routers."""
        yield from (route for route in self._iter_routes() if isinstance(route.original_route, Route))

    def _iter_routers(self, router: APIRouter | None = None) -> Iterator[APIRouter]:
        """Iterate over the app's router and all routers included into it, including nested ones."""
        router = router or self.router
        yield router
        for route in router.routes:
            included_router = getattr(route, 'original_router', None)
            if included_router is not None:
                yield from self._iter_routers(included_router)

    def _mark_routes_changed(self, routers: Iterable[APIRouter] | None = None) -> None:
        """Make FastAPI notice that routes of the given routers (default: all) have been removed or modified.

        FastAPI caches the effective routes of each included router and only rebuilds them when a private counter changes.
        There is no public API for this (https://github.com/fastapi/fastapi/issues/16301).
        """
        for router in routers if routers is not None else self._iter_routers():
            mark_routes_changed = getattr(router, '_mark_routes_changed', None)
            if mark_routes_changed is None:
                helpers.warn_once('FastAPI has no APIRouter._mark_routes_changed(), '
                                  'so routes of included routers cannot be removed or modified.')
                return
            mark_routes_changed()

    def _single_use_guard(self, path: str) -> Callable[[], None]:
        """Return a callable that lets exactly one request pass and removes the route behind it."""
        ticket = threading.Lock()

        def consume() -> None:
            if not ticket.acquire(blocking=False):  # pylint: disable=consider-using-with
                raise HTTPException(status_code=404, detail='Not Found')
            self.remove_route(path)

        return consume

    def _add_auto_route_holder(self, path: str) -> int:
        """Count one more holder of an auto-generated file route and return the new number of holders.

        Auto-generated paths only depend on the file, so all callers serving the same file share one route.
        """
        self._auto_route_holders[path] += 1
        return self._auto_route_holders[path]

    def _remove_auto_route_holder(self, path: str) -> None:
        """Count one holder less of an auto-generated file route and remove the route when the last one is gone."""
        self._auto_route_holders[path] -= 1
        if self._auto_route_holders[path] <= 0:
            self.remove_route(path)

    def reset(self) -> None:
        """Reset app to its initial state. (Useful for testing.)"""
        self.storage.clear()
        self.storage._users.clear()  # pylint: disable=protected-access
        self.storage._tabs.clear()  # pylint: disable=protected-access
        self._startup_handlers.clear()
        self._shutdown_handlers.clear()
        self._connect_handlers.clear()
        self._disconnect_handlers.clear()
        self._delete_handlers.clear()
        self._exception_handlers[:] = [log.exception]
        self._page_exception_handler = None
        self._auto_route_holders.clear()
        self.config = AppConfig()
        self.colors()  # reset colors to default

    @staticmethod
    def clients(path: str | None = None) -> Iterator[Client]:
        """Iterate over clients, with a matching path if provided.

        When using ``@ui.page("/path")``, each client gets a private view of this page.
        Updates must be sent to each client individually, which this iterator simplifies.
        If ``path`` is ``None`` (default), it yields all clients regardless of their path.

        *Added in version 2.7.0*

        :param path: string to filter clients by (or ``None`` to get all clients, *added in version 3.9.0*)
        """
        for client in list(Client.instances.values()):  # a snapshot, because clients may come and go while iterating
            if path is None or client.page.path == path:
                yield client


async def prune_tab_storage(*, force: bool = False) -> None:
    """Prune tab storage that is older than the configured ``max_tab_storage_age`` and not used by a client anymore.

    Tab storages still in use get their lifetime in the persistence layer refreshed instead.
    """
    tab_storages = core.app.storage._tabs  # pylint: disable=protected-access
    tab_ids_in_use = {client._pinned_tab_id for client in Client.instances.values()}  # pylint: disable=protected-access
    for tab_id, tab in list(tab_storages.items()):
        is_expired = time.time() > tab.last_modified + core.app.storage.max_tab_storage_age
        if force or (is_expired and tab_id not in tab_ids_in_use):
            tab.clear()
            if isinstance(tab, PersistentDict):
                await tab.close()
            del tab_storages[tab_id]
    # a Redis key expires after max_tab_storage_age unless refreshed, even while a client still uses the tab storage (#6487)
    refreshes = [tab.refresh_ttl() for tab_id, tab in tab_storages.items()
                 if tab_id in tab_ids_in_use and isinstance(tab, PersistentDict)]
    results = await asyncio.gather(*refreshes, return_exceptions=True)
    errors = [result for result in results if isinstance(result, Exception)]
    if errors:  # one line per tick, a Redis outage would otherwise log one error per connected tab
        log.error(f'Could not refresh the TTL of {len(errors)} tab storages', exc_info=errors[0])


async def prune_user_storage(*, force: bool = False) -> None:
    """Remove user storage objects without a client session."""
    client_session_ids = {client.request.session['id'] for client in Client.instances.values()}
    active_request_sessions = core.app.storage._active_request_sessions  # pylint: disable=protected-access
    storages_to_close: list[PersistentDict] = []
    now = time.time()
    user_storages = core.app.storage._users  # pylint: disable=protected-access
    for session_id in list(user_storages):
        if session_id not in client_session_ids and session_id not in active_request_sessions:  # avoid pruning mid-request
            age = now - user_storages[session_id].last_modified
            if force or age > USER_STORAGE_PRUNE_INTERVAL:  # do not remove storages created by middleware and still wait for client
                storages_to_close.append(user_storages.pop(session_id))
    results = await asyncio.gather(*[storage.close() for storage in storages_to_close], return_exceptions=True)
    for result in results:
        if isinstance(result, Exception):
            log.error('Could not close user storage', exc_info=result)
