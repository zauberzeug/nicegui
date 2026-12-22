import asyncio
import contextlib
import contextvars
import os
import uuid
from collections import Counter
from datetime import timedelta
from pathlib import Path
from typing import Any

from fastapi import FastAPI
from starlette.middleware import Middleware
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.middleware.sessions import SessionMiddleware
from starlette.requests import Request
from starlette.responses import Response

from . import core, helpers
from .context import context
from .observables import ObservableDict
from .persistence import FilePersistentDict, PersistentDict, ReadOnlyDict, RedisPersistentDict
from .persistence.pseudo_persistent_dict import PseudoPersistentDict
from .slot import Slot

request_contextvar: contextvars.ContextVar[Request | None] = contextvars.ContextVar('request_var', default=None)

GENERAL_ID = 'general'
USER_PREFIX = 'user-'
TAB_PREFIX = 'tab-'
TTL_BUFFER_SECONDS = 20  # Buffer to avoid race with prune_tab_storage polling


class RequestTrackingMiddleware(BaseHTTPMiddleware):

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        request_contextvar.set(request)
        if 'id' not in request.session:
            request.session['id'] = str(uuid.uuid4())
        request.state.responded = False
        session_id = request.session['id']
        active_request_sessions = core.app.storage._active_request_sessions  # pylint: disable=protected-access
        active_request_sessions[session_id] += 1
        try:
            if session_id not in core.app.storage._users:  # pylint: disable=protected-access
                await core.app.storage._create_user_storage(session_id)  # pylint: disable=protected-access
            response = await call_next(request)
            request.state.responded = True
            return response
        finally:
            active_request_sessions[session_id] -= 1
            if active_request_sessions[session_id] <= 0:
                del active_request_sessions[session_id]


def set_storage_secret(storage_secret: str | None = None,
                       session_middleware_kwargs: dict[str, Any] | None = None, *,
                       parent_app: FastAPI | None = None) -> None:
    """Set storage_secret and add request tracking middleware.

    If a ``parent_app`` with SessionMiddleware is provided, its secret is reused
    and no additional SessionMiddleware is added.
    A warning is issued if a different ``storage_secret`` was provided explicitly.
    """
    if parent_app and (parent_sm := next((m for m in parent_app.user_middleware if m.cls == SessionMiddleware), None)):
        parent_secret = str(parent_sm.kwargs['secret_key'] if 'secret_key' in parent_sm.kwargs else parent_sm.args[0])
        if storage_secret is not None and storage_secret != parent_secret:
            helpers.warn_once('Ignoring storage_secret because the parent app already has SessionMiddleware')
        if session_middleware_kwargs:
            helpers.warn_once('Ignoring session_middleware_kwargs because the parent app already has SessionMiddleware')
        Storage.secret = parent_secret
        core.app.user_middleware.append(Middleware(RequestTrackingMiddleware))
    else:
        if any(m.cls == SessionMiddleware for m in core.app.user_middleware):
            # not using "add_middleware" because it would be the wrong order
            core.app.user_middleware.append(Middleware(RequestTrackingMiddleware))
        elif storage_secret is not None:
            core.app.add_middleware(RequestTrackingMiddleware)
            core.app.add_middleware(SessionMiddleware, secret_key=storage_secret, **(session_middleware_kwargs or {}))
        Storage.secret = storage_secret


class Storage:
    secret: str | None = None
    '''Secret key for session storage.'''

    path = Path(os.environ.get('NICEGUI_STORAGE_PATH', '.nicegui')).resolve()
    '''Path to use for local persistence. Defaults to ".nicegui".'''

    redis_url = os.environ.get('NICEGUI_REDIS_URL', None)
    '''URL to use for shared persistent storage via Redis. Defaults to None, which means local file storage is used.'''

    redis_key_prefix = os.environ.get('NICEGUI_REDIS_KEY_PREFIX', 'nicegui:')
    '''Prefix for Redis keys. Defaults to "nicegui:".'''

    max_tab_storage_age: float = timedelta(days=30).total_seconds()
    '''Maximum age in seconds before tab storage is automatically purged. Defaults to 30 days.'''

    def __init__(self) -> None:
        self._general = Storage._create_persistent_dict(GENERAL_ID)
        self._users: dict[str, PersistentDict] = {}
        self._tabs: dict[str, ObservableDict[str, Any]] = {}
        self._user_creations: dict[str, asyncio.Event] = {}
        self._tab_creations: dict[str, asyncio.Event] = {}
        self._active_request_sessions: Counter[str] = Counter()
        '''Number of in-flight HTTP requests per session id, so prune_user_storage does not remove
        user storage out from under a request that has not yet accessed app.storage.user.'''

    @staticmethod
    def _create_persistent_dict(id: str) -> PersistentDict:  # pylint: disable=redefined-builtin
        if Storage.redis_url:
            ttl = int(core.app.storage.max_tab_storage_age + TTL_BUFFER_SECONDS) if id.startswith(TAB_PREFIX) else None
            return RedisPersistentDict(url=Storage.redis_url, id=id, key_prefix=Storage.redis_key_prefix, ttl=ttl)
        else:
            return FilePersistentDict(Storage.path / f'storage-{id}.json', encoding='utf-8')

    @property
    def browser(self) -> ReadOnlyDict | dict:
        """Small storage that is saved directly within the user's browser (encrypted cookie).

        The data is shared between all browser tabs and can only be modified before the initial request has been submitted.
        Therefore it is normally better to use ``app.storage.user`` instead,
        which can be modified anytime, reduces overall payload, improves security and has larger storage capacity.
        """
        if core.is_script_mode_preflight():
            return {}
        request: Request | None = request_contextvar.get()
        if request is None:
            if Storage.secret is None:
                raise RuntimeError('app.storage.browser needs a storage_secret passed in ui.run()')
            raise RuntimeError('app.storage.browser can only be used within a UI context')
        if request.state.responded:
            return ReadOnlyDict(
                request.session,
                'the response to the browser has already been built, so modifications cannot be sent back anymore'
            )
        return request.session

    @property
    def user(self) -> PersistentDict:
        """Individual user storage that is persisted on the server (where NiceGUI is executed).

        The data is stored on the server.
        It is shared between all browser tabs by identifying the user via session cookie ID.
        """
        if core.is_script_mode_preflight():
            return PseudoPersistentDict()
        request: Request | None = request_contextvar.get()
        if request is None:
            if Storage.secret is None:
                raise RuntimeError('app.storage.user needs a storage_secret passed in ui.run()')
            raise RuntimeError('app.storage.user can only be used within a UI context')
        session_id = request.session['id']
        assert session_id in self._users, f'user storage for {session_id} should be created before accessing it'
        return self._users[session_id]

    async def _create_user_storage(self, session_id: str) -> None:
        """Create and load the user storage for the given session ID.

        A concurrent request of the same session waits for the storage to load instead of using it half-loaded.
        """
        if creation := self._user_creations.get(session_id):
            await creation.wait()
            return
        self._user_creations[session_id] = asyncio.Event()
        try:
            storage = Storage._create_persistent_dict(f'{USER_PREFIX}{session_id}')
            await storage.initialize()
            self._users[session_id] = storage
        finally:
            self._user_creations.pop(session_id).set()

    @property
    def general(self) -> PersistentDict:
        """General storage shared between all users that is persisted on the server (where NiceGUI is executed)."""
        return self._general

    @property
    def client(self) -> ObservableDict[str, Any]:
        """A volatile storage that is only kept during the current connection to the client.

        Like ``app.storage.tab``, data is unique per browser tab but is even more volatile as it is already discarded
        when the connection to the client is lost through a page reload or a navigation.
        """
        return context.client.storage

    @property
    def tab(self) -> ObservableDict[str, Any]:
        """A volatile storage that is only kept during the current tab session."""
        client = context.client
        if not client.has_socket_connection:
            raise RuntimeError('app.storage.tab can only be used with a client connection; '
                               'see https://nicegui.io/documentation/page#wait_for_client_connection to await it')
        assert client.tab_id is not None
        assert client.tab_id in self._tabs, f'tab storage for {client.tab_id} should be created before accessing it'
        return self._tabs[client.tab_id]

    async def _create_tab_storage(self, tab_id: str, old_tab_id: str | None = None) -> None:
        """Create tab storage for the given tab ID unless it exists already.

        A new storage takes over the data of ``old_tab_id`` if that tab's storage is still around, in memory or in Redis,
        which is how a duplicated tab inherits the storage of the tab it was duplicated from.
        """
        if creation := self._tab_creations.get(tab_id):
            await creation.wait()  # a reconnect must not overtake a creation that is still loading from Redis
        if tab_id in self._tabs:
            return
        if Storage.redis_url:
            self._tabs[tab_id] = Storage._create_persistent_dict(f'{TAB_PREFIX}{tab_id}')
            tab = self._tabs[tab_id]
            assert isinstance(tab, RedisPersistentDict)
            self._tab_creations[tab_id] = asyncio.Event()
            try:
                await tab.initialize()
                if old_tab_id and old_tab_id not in self._tabs:  # e.g. closed already or held by another instance
                    await tab.inherit(f'{TAB_PREFIX}{old_tab_id}')
            finally:
                self._tab_creations.pop(tab_id).set()
        else:
            self._tabs[tab_id] = ObservableDict()
        if old_tab_id in self._tabs:
            self._tabs[tab_id].update(_copy_collections(self._tabs[old_tab_id]))

    async def close_tab(self, tab_id: str | None) -> None:
        """Close the tab storage. (For internal use only.)"""
        if tab_id and isinstance(tab := self._tabs.get(tab_id), PersistentDict):
            del self._tabs[tab_id]  # a tab that returns later creates and loads its storage anew
            await tab.close()

    def clear(self) -> None:
        """Clear all storage."""
        self._general.clear()
        for storage in (*self._users.values(), *self._tabs.values()):
            storage.clear()  # only remove the content, because connected clients still use these objects
        if Slot.get_stack():  # don't enter script mode by accessing `context.client`
            with contextlib.suppress(RuntimeError):  # the client may be deleted already
                context.client.storage.clear()
        for filepath in self.path.glob('storage-*.json'):
            helpers.unlink_with_retry(filepath, missing_ok=True)
        for tmp_path in self.path.glob('storage-*.json.tmp'):
            helpers.unlink_with_retry(tmp_path, missing_ok=True)  # an in-flight backup releases it from a worker thread
        if self.path.exists():
            self.path.rmdir()

    async def on_shutdown(self) -> None:
        """Close all persistent storage. (For internal use only.)"""
        for user in self._users.values():
            await user.close()
        await self._general.close()


def _copy_collections(value: Any) -> Any:
    """Copy nested dicts, lists and sets into plain ones, so that the copy shares none of them with the original."""
    if isinstance(value, dict):
        return {key: _copy_collections(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_copy_collections(item) for item in value]
    if isinstance(value, set):
        return set(value)
    return value
