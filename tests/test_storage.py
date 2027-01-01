import asyncio
import contextlib
import copy
import gc
import json
import re
import threading
import time
import warnings
from collections.abc import Callable

import httpx2
import pytest

from nicegui import Client, app, background_tasks, context, core, ui
from nicegui.app import app as app_module
from nicegui.app.app import prune_tab_storage, prune_user_storage
from nicegui.nicegui import _on_handshake
from nicegui.persistence.file_persistent_dict import FilePersistentDict
from nicegui.storage import Storage
from nicegui.testing import Screen, User


def test_browser_data_is_stored_in_the_browser(screen: Screen):
    @ui.page('/')
    def page():
        app.storage.browser['count'] = app.storage.browser.get('count', 0) + 1
        ui.label().bind_text_from(app.storage.browser, 'count')

    @app.get('/count')
    def count():
        return 'count = ' + str(app.storage.browser['count'])

    screen.ui_run_kwargs['storage_secret'] = 'just a test'
    screen.open('/')
    screen.should_contain('1')
    screen.open('/')
    screen.should_contain('2')
    screen.open('/')
    screen.should_contain('3')
    screen.open('/count')
    screen.should_contain('count = 3')  # also works with FastAPI endpoints


def test_browser_storage_supports_asyncio(screen: Screen):
    @ui.page('/')
    async def page():
        app.storage.browser['count'] = app.storage.browser.get('count', 0) + 1
        await asyncio.sleep(0.5)
        ui.label(app.storage.browser['count'])

    screen.ui_run_kwargs['storage_secret'] = 'just a test'
    screen.open('/')
    screen.switch_to(1)
    screen.open('/')
    screen.should_contain('2')
    screen.switch_to(0)
    screen.open('/')
    screen.should_contain('3')


def test_browser_storage_modifications_after_page_load_are_forbidden(screen: Screen):
    @ui.page('/')
    async def page():
        await ui.context.client.connected()
        try:
            app.storage.browser['test'] = 'data'
        except TypeError as e:
            ui.label(str(e))

    screen.ui_run_kwargs['storage_secret'] = 'just a test'
    screen.open('/')
    screen.should_contain('response to the browser has already been built')


def test_user_storage_modifications(screen: Screen):
    @ui.page('/')
    async def page(delayed: bool = False):
        if delayed:
            await ui.context.client.connected()
        app.storage.user['count'] = app.storage.user.get('count', 0) + 1
        ui.label().bind_text_from(app.storage.user, 'count')

    screen.ui_run_kwargs['storage_secret'] = 'just a test'
    screen.open('/')
    screen.should_contain('1')
    screen.open('/?delayed=True')
    screen.should_contain('2')
    screen.open('/')
    screen.should_contain('3')


def test_access_user_storage_from_fastapi(screen: Screen):
    @app.get('/api')
    def api():
        app.storage.user['msg'] = 'yes'
        return 'OK'

    @ui.page('/')
    def page():
        ui.label('Hello, world!')

    screen.ui_run_kwargs['storage_secret'] = 'just a test'
    screen.open('/')
    with httpx2.Client() as http_client:
        response = http_client.get(f'http://localhost:{Screen.PORT}/api')
        assert response.status_code == 200
        assert response.text == '"OK"'
        time.sleep(0.5)  # wait for storage to be written
        assert next(Storage.path.glob('storage-user-*.json')).read_text(encoding='utf-8') == '{"msg":"yes"}'


def test_access_user_storage_on_interaction(screen: Screen):
    @ui.page('/')
    async def page():
        if 'test_switch' not in app.storage.user:
            app.storage.user['test_switch'] = False
        ui.switch('switch').bind_value(app.storage.user, 'test_switch')

    screen.ui_run_kwargs['storage_secret'] = 'just a test'
    screen.open('/')
    screen.click('switch')
    screen.wait_for(lambda: [p.read_text(encoding='utf-8') for p in Storage.path.glob('storage-user-*.json')] ==
                    ['{"test_switch":true}'])


def test_access_user_storage_from_button_click_handler(screen: Screen):
    @ui.page('/')
    async def page():
        ui.button('test', on_click=app.storage.user.update(inner_function='works'))

    screen.ui_run_kwargs['storage_secret'] = 'just a test'
    screen.open('/')
    screen.click('test')
    screen.wait_for(lambda: [p.read_text(encoding='utf-8') for p in Storage.path.glob('storage-user-*.json')] ==
                    ['{"inner_function":"works"}'])


def test_access_user_storage_from_background_task(screen: Screen):
    @ui.page('/')
    def page():
        label = ui.label('Busy...')

        async def subtask():
            await asyncio.sleep(0.1)
            app.storage.user['subtask'] = 'works'
            label.text = 'Done'
        background_tasks.create(subtask())

    screen.ui_run_kwargs['storage_secret'] = 'just a test'
    screen.open('/')
    screen.should_contain('Done')
    assert next(Storage.path.glob('storage-user-*.json')).read_text(encoding='utf-8') == '{"subtask":"works"}'


def test_user_and_general_storage_is_persisted(screen: Screen):
    @ui.page('/')
    def page():
        app.storage.user['count'] = app.storage.user.get('count', 0) + 1
        app.storage.general['count'] = app.storage.general.get('count', 0) + 1
        ui.label(f'user: {app.storage.user["count"]}')
        ui.label(f'general: {app.storage.general["count"]}')

    screen.ui_run_kwargs['storage_secret'] = 'just a test'
    screen.open('/')
    screen.open('/')
    screen.open('/')
    screen.should_contain('user: 3')
    screen.should_contain('general: 3')
    screen.selenium.delete_all_cookies()
    screen.open('/')
    screen.should_contain('user: 1')
    screen.should_contain('general: 4')


def test_rapid_storage(screen: Screen):
    # https://github.com/zauberzeug/nicegui/issues/1099
    @ui.page('/')
    def page():
        ui.button('test', on_click=lambda: (
            app.storage.general.update(one=1),
            app.storage.general.update(two=2),
            app.storage.general.update(three=3),
        ))

    screen.open('/')
    screen.click('test')
    screen.wait_for(lambda: (Storage.path / 'storage-general.json').exists() and
                    (Storage.path / 'storage-general.json').read_text(encoding='utf-8') == '{"one":1,"two":2,"three":3}')


def test_tab_storage_is_local(screen: Screen):
    @ui.page('/')
    async def page():
        await context.client.connected()
        app.storage.tab['count'] = app.storage.tab.get('count', 0) + 1
        ui.label().bind_text_from(app.storage.tab, 'count')

    screen.open('/')
    screen.should_contain('1')
    screen.open('/')
    screen.should_contain('2')

    screen.switch_to(1)
    screen.open('/')
    screen.should_contain('1')

    screen.switch_to(0)
    screen.open('/')
    screen.should_contain('3')


def test_tab_storage_is_auto_removed(screen: Screen, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(Storage, 'max_tab_storage_age', 0.5)

    @ui.page('/')
    async def page():
        await context.client.connected()
        app.storage.tab['count'] = app.storage.tab.get('count', 0) + 1
        ui.label().bind_text_from(app.storage.tab, 'count')

    screen.open('/')
    screen.should_contain('1')
    screen.open('/')
    screen.should_contain('2')

    screen.wait(1.0)  # the tab storage outlives max_tab_storage_age while its client stays connected
    background_tasks.create(prune_tab_storage())
    screen.wait(0.1)
    screen.open('/')
    screen.should_contain('3')  # the storage of a connected tab is kept

    background_tasks.create(prune_tab_storage(force=True))
    screen.wait(0.1)
    screen.open('/')
    screen.should_contain('1')


async def test_using_storage_after_clearing(user: User):
    @ui.page('/')
    async def page():
        await context.client.connected()
        app.storage.user['old'] = app.storage.tab['old'] = app.storage.client['old'] = 1

        def clear() -> None:
            app.storage.clear()
            app.storage.user['new'] = app.storage.tab['new'] = app.storage.client['new'] = 2
            ui.label(f'user: {app.storage.user}, tab: {app.storage.tab}, client: {app.storage.client}')

        ui.button('Clear', on_click=clear)

    await user.open('/')
    await user.should_see('Clear')
    user.find('Clear').click()
    await user.should_see("user: {'new': 2}, tab: {'new': 2}, client: {'new': 2}")


async def test_tab_storage_in_sync_connect_handler(user: User):
    values = []

    @ui.page('/')
    def page():
        ui.context.client.on_connect(lambda: values.append(app.storage.tab.setdefault('x', 1)))
        ui.label('hello')

    await user.open('/')
    await user.should_see('hello')
    assert values == [1]


async def test_reconnect_of_duplicated_tab_keeps_tab_storage(user: User):
    @ui.page('/', reconnect_timeout=10)
    def page():
        pass

    client = await user.open('/')
    with client:
        app.storage.tab['x'] = 'original'

    await user.http_client.get('/')  # a duplicated tab requests the page anew...
    duplicate = next(c for c in Client.instances.values() if c is not client)
    handshake = {'client_id': duplicate.id, 'tab_id': 'new-tab', 'old_tab_id': user.tab_id, 'document_id': 'doc'}
    assert await _on_handshake('test-duplicate', handshake)  # ...and announces the original tab ID along with a new one
    with duplicate:
        assert app.storage.tab['x'] == 'original', 'a duplicated tab must inherit the tab storage'
        app.storage.tab['x'] = 'changed'
        tab_storage = app.storage.tab

    assert await _on_handshake('test-reconnect', handshake)  # a reconnect repeats the same query
    with duplicate:
        assert app.storage.tab is tab_storage, 'a reconnect must keep the tab storage object'
        assert app.storage.tab['x'] == 'changed', 'a reconnect must not reset the tab storage'


async def test_duplicated_tab_gets_its_own_nested_values(user: User):
    @ui.page('/')
    def page():
        pass

    client = await user.open('/')
    changes = []
    with client:
        app.storage.tab['items'] = [1]
        app.storage.tab.on_change(lambda: changes.append('original'))

    await user.http_client.get('/')  # a duplicated tab requests the page anew...
    duplicate = next(c for c in Client.instances.values() if c is not client)
    handshake = {'client_id': duplicate.id, 'tab_id': 'new-tab', 'old_tab_id': user.tab_id, 'document_id': 'doc'}
    assert await _on_handshake('test-duplicate', handshake)  # ...and announces the original tab ID along with a new one
    with duplicate:
        app.storage.tab['items'].append(2)

    with client:
        assert app.storage.tab['items'] == [1], 'a change in the duplicated tab must not reach the original tab'
    assert not changes, 'the original tab must not be notified about changes in the duplicated tab'


async def test_client_is_pinned_to_one_tab_id(user: User):
    @ui.page('/', reconnect_timeout=10)
    def page():
        pass

    client = await user.open('/')  # pins the tab ID the user fixture presents

    async def handshake(socket_id: str, tab_id: str) -> bool:
        return await _on_handshake(socket_id, {'client_id': client.id, 'tab_id': tab_id, 'document_id': 'doc'})

    assert await handshake('test-reconnect', user.tab_id), 'a reconnect presents the same tab ID and must be accepted'
    assert not await handshake('test-reconnect', user.tab_id), 'a socket may only handshake once'
    assert not await handshake('test-replay', 'other-tab'), 'a second tab ID on one client must be refused'

    client.handle_disconnect('test-reconnect')  # nulls client.tab_id, but the pin must survive it
    assert not await handshake('test-after-disconnect', 'other-tab')

    for foreign_environ in ({'QUERY_STRING': 'client_id=somebody-else'},  # both shapes Engine.IO provides
                            {'asgi.scope': {'query_string': b'client_id=somebody-else'}}):
        assert not client.accept_handshake('test-foreign', user.tab_id, foreign_environ), \
            'a handshake naming a client other than the one its socket connected with must be refused'


def test_client_storage(screen: Screen):
    def increment():
        app.storage.client['counter'] = app.storage.client['counter'] + 1

    @ui.page('/')
    def page():
        app.storage.client['counter'] = 123
        ui.button('Increment').on_click(increment)
        ui.label().bind_text(app.storage.client, 'counter')

    screen.open('/')
    screen.should_contain('123')
    screen.click('Increment')
    screen.wait_for('124')

    screen.switch_to(1)
    screen.open('/')
    screen.should_contain('123')

    screen.switch_to(0)
    screen.should_contain('124')


def test_clear_client_storage(screen: Screen):
    @ui.page('/')
    def page():
        app.storage.client['counter'] = 123
        app.storage.client.clear()
        assert app.storage.client == {}

    screen.open('/')


def test_deepcopy(screen: Screen):
    # https://github.com/zauberzeug/nicegui/issues/3023
    @ui.page('/')
    def page():
        app.storage.general['a'] = {'b': 0}
        copy.deepcopy(app.storage.general['a'])
        ui.label('Loaded')

    screen.open('/')
    screen.should_contain('Loaded')
    screen.wait_for(lambda: (Storage.path / 'storage-general.json').exists() and
                    (Storage.path / 'storage-general.json').read_text(encoding='utf-8') == '{"a":{"b":0}}')


def test_missing_storage_secret(screen: Screen):
    @ui.page('/')
    def page():
        ui.label(app.storage.user.get('message', 'no message'))

    core.app.user_middleware.clear()  # remove the session middlewares added by prepare_simulation by default
    screen.allowed_js_errors.append('/ - Failed to load resource')
    screen.open('/')
    screen.assert_py_logger('ERROR', 'app.storage.user needs a storage_secret passed in ui.run()')


def test_storage_access_in_on_connect(screen: Screen):
    @ui.page('/')
    def root():
        app.storage.user['value'] = 'Test'
        app.on_connect(lambda: ui.label(str(app.storage.user.get('value'))))

    screen.ui_run_kwargs['storage_secret'] = 'secret'

    screen.open('/')
    screen.should_contain('Test')


def test_storage_access_in_binding_function(screen: Screen):
    model = {'name': 'John'}

    @ui.page('/')
    def index():
        def f(v):
            return v + app.storage.user.get('surname', '')
        ui.label().bind_text_from(model, 'name', backward=f)

    screen.ui_run_kwargs['storage_secret'] = 'secret'
    screen.ui_run_kwargs['binding_refresh_interval'] = 60  # the binding fails and logs an error on every refresh

    screen.open('/')
    screen.should_contain('John')
    screen.assert_py_logger('ERROR', 'app.storage.user can only be used within a UI context')


def test_client_storage_holds_non_serializable_objects(screen: Screen):
    @ui.page('/')
    def page():
        ui.button('Update storage', on_click=lambda: app.storage.client.update(x=len))

    screen.open('/')
    screen.click('Update storage')
    screen.wait(0.5)


def test_tab_storage_holds_non_serializable_objects(screen: Screen):
    @ui.page('/')
    def page():
        ui.button('Update storage', on_click=lambda: app.storage.tab.update(x=len))

    screen.open('/')
    screen.click('Update storage')
    screen.wait(0.5)


async def test_user_storage_is_pruned(screen: Screen):
    @ui.page('/', reconnect_timeout=3)
    def page():
        ui.label(f'clients: {len(Client.instances)}')
        ui.label(f'persistent dicts: {len(app.storage._users)}')

    @app.get('/status')
    def status():
        return 'ok'

    screen.ui_run_kwargs['storage_secret'] = 'just a test'
    screen.open('/')
    screen.should_contain('clients: 1')
    screen.should_contain('persistent dicts: 1')
    assert len(Client.instances) == 1
    assert len(app.storage._users) == 1

    response = httpx2.get(f'http://localhost:{Screen.PORT}/status')
    assert response.status_code == 200
    assert response.text == '"ok"'
    assert len(Client.instances) == 1
    assert len(app.storage._users) == 2

    screen.close()
    screen.wait(5)  # more than 3 seconds
    await prune_user_storage(force=True)
    assert len(Client.instances) == 0
    assert len(app.storage._users) == 0


def test_user_storage_survives_prune_during_request(screen: Screen, monkeypatch: pytest.MonkeyPatch):
    """Prune must not remove user storage out from under an in-flight request (regression for #6145).

    The endpoint has no connected WebSocket client and stays in flight for several prune intervals,
    so a prune tick is guaranteed to fire while its storage is old enough to be eligible for pruning.
    """
    monkeypatch.setattr(app_module, 'USER_STORAGE_PRUNE_INTERVAL', 0.1)

    @app.get('/data')
    async def data():
        await asyncio.sleep(0.5)  # keep the request in flight while the prune timer fires
        return {'value': app.storage.user.get('value', 'default')}

    screen.ui_run_kwargs['storage_secret'] = 'just a test'
    screen.open('/data')
    screen.should_contain('default')


async def test_concurrent_requests_wait_for_user_storage_to_load(user: User):
    seen: list[bool] = []

    @app.get('/')
    async def index():
        seen.append('old' in app.storage.user)
        app.storage.user.setdefault('new', 1)
        return 'ok'

    @app.get('/seed')
    async def seed():
        app.storage.user['old'] = 'x' * 8_000_000  # reading it back takes longer than dispatching another request
        return 'ok'

    await user.http_client.get('/seed')  # creates the session and its storage...
    while background_tasks.lazy_tasks_running:
        await asyncio.sleep(0.01)  # ...and backs it up
    await prune_user_storage(force=True)  # so that the next request has to load it from the file again

    await asyncio.gather(user.http_client.get('/'), user.http_client.get('/'))
    assert seen == [True, True], 'every request must see the stored data, also while another request loads it'
    while background_tasks.lazy_tasks_running:
        await asyncio.sleep(0.01)
    path = next(Storage.path.glob('storage-user-*.json'))
    assert set(json.loads(path.read_text(encoding='utf-8'))) == {'old', 'new'}


def test_storage_serialization_error_points_at_offending_key(screen: Screen):
    @ui.page('/')
    def page():
        ui.button('Update', on_click=lambda: app.storage.general.update(X={'Y': {1, 2, 3}}))

    screen.open('/')
    screen.click('Update')
    screen.wait(0.5)  # let the deferred backup task run
    screen.assert_py_logger('ERROR', re.compile(r"storage-general.*\.json at \['X'\]\['Y'\]: value of type 'set'"))


async def test_awaiting_backup_scheduled_during_teardown(user: User, tmp_path):
    @ui.page('/')
    def page():
        ui.label('ok')

    await user.open('/')  # needed to ensure NiceGUI's event loop is running
    path = tmp_path / 'data' / 'app' / 'storage.json'  # missing parent directories are created
    d = FilePersistentDict(path, encoding='utf-8')
    d['key'] = 'value'  # schedules async backup task tagged with await_on_shutdown
    await asyncio.sleep(0)  # ensure the task is created
    await background_tasks.teardown()
    assert path.exists(), 'backup should be written during teardown'
    assert path.read_text(encoding='utf-8') == '{"key":"value"}'


async def test_removing_data_while_it_is_being_saved(user: User):
    @ui.page('/')
    def page():
        ui.label('ok')

    await user.open('/')  # needed to ensure NiceGUI's event loop is running
    app.storage.general['key'] = 'x' * 10_000_000  # large enough to still be written when it is removed below
    await asyncio.sleep(0)  # let the backup start writing the file
    del app.storage.general['key']
    await background_tasks.teardown()  # awaits the backup
    assert not (Storage.path / 'storage-general.json').exists(), 'the removed data would come back after a restart'


async def test_cancelled_backup_does_not_leak_a_file_handle(user: User, tmp_path):
    @ui.page('/')
    def page():
        ui.label('ok')

    await user.open('/')  # needed to ensure NiceGUI's event loop is running
    cancelled = 0
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter('always')
        # cancel while the write is in flight: after a delay of 0 the task is always still awaiting it;
        # the other delays also try a few dozen microseconds later, which a slower machine may miss
        for i, delay in enumerate([0, 0.00002, 0.00005, 0.0001, 0.0002]):
            for j in range(10):
                d = FilePersistentDict(tmp_path / f'storage-{i}-{j}.json', encoding='utf-8')
                d['key'] = 'value'  # schedules the async backup task
                task = background_tasks.lazy_tasks_running[d.filepath.stem]
                await asyncio.sleep(delay)  # let the task get partway through the write
                cancelled += task.cancel()  # False if it already finished, i.e. nothing was exercised
                with contextlib.suppress(asyncio.CancelledError):
                    await task
        gc.collect()
        leaks = [str(w.message) for w in caught
                 if issubclass(w.category, ResourceWarning) and 'storage-' in str(w.message)]
    assert cancelled, 'no backup was still running when cancelled, so nothing was exercised'
    assert not leaks, f'cancelling a backup left {len(leaks)} file(s) unclosed: {leaks[:1]}'


async def test_unlinking_storage_files_waits_out_transient_holders(user: User):
    @ui.page('/')
    def page():
        ui.label('ok')

    await user.open('/')  # needed to ensure NiceGUI's event loop is running
    filepath = Storage.path / 'storage-general.json'

    async def wait_until(condition: Callable[[], bool], *, timeout: float = 2.0) -> None:
        deadline = time.monotonic() + timeout
        while not condition() and time.monotonic() < deadline:
            await asyncio.sleep(0.01)

    async def write_and_hold_file() -> None:
        app.storage.general['key'] = 'value'  # schedules an async backup task
        await wait_until(filepath.exists)  # let the backup write the file
        assert filepath.exists()
        handle = filepath.open(encoding='utf-8')  # stands in for a backup write still holding the file
        threading.Timer(0.2, handle.close).start()

    await write_and_hold_file()
    app.storage.general.clear()  # schedules an async backup which deletes the now-empty file
    await wait_until(lambda: not filepath.exists())
    assert not filepath.exists()  # used to log ERROR (WinError 32) on Windows while the handle was open

    await write_and_hold_file()
    app.storage.clear()  # used to raise PermissionError (WinError 32) on Windows while the handle was open
    assert not filepath.exists()


async def test_clearing_storage_removes_leftover_temp_files(user: User):
    @ui.page('/')
    def page():
        ui.label('ok')

    await user.open('/')  # needed to ensure NiceGUI's event loop is running
    Storage.path.mkdir(exist_ok=True)
    (Storage.path / 'storage-general.json.tmp').touch()  # stands in for a temp file left behind by an interrupted backup
    app.storage.clear()
    assert not Storage.path.exists(), 'temp files should be swept so the storage directory can be removed'


def test_clearing_storage_keeps_other_files(nicegui_reset_globals, tmp_path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(Storage, 'path', tmp_path)
    (tmp_path / 'storage-general.json').touch()
    (tmp_path / 'database.sqlite').touch()
    app.storage.clear()  # used to raise OSError because the directory is not empty
    assert [path.name for path in tmp_path.iterdir()] == ['database.sqlite']


@pytest.mark.parametrize('sync', [True, False])
async def test_loading_storage_does_not_write_the_file_back(user: User, tmp_path, sync: bool):
    @ui.page('/')
    def page():
        ui.label('ok')

    await user.open('/')  # needed to ensure NiceGUI's event loop is running
    path = tmp_path / 'storage.json'
    path.write_text('{"key": "value"}', encoding='utf-8')  # spaced, unlike what a backup writes
    d = FilePersistentDict(path, encoding='utf-8')
    if sync:
        d.initialize_sync()  # as for app.storage.general when NiceGUI is imported
    else:
        await d.initialize()  # as for app.storage.user on a request
    await background_tasks.teardown()  # awaits the backup, had loading scheduled one
    assert d == {'key': 'value'}
    assert path.read_text(encoding='utf-8') == '{"key": "value"}'


@pytest.mark.parametrize('custom_cookie_headers', [False, True])
def test_storage_cookie_headers(screen: Screen, custom_cookie_headers: bool):
    @ui.page('/')
    def page():
        ui.label('Hello, world!')

    screen.ui_run_kwargs['storage_secret'] = 'just a test'
    if custom_cookie_headers:
        screen.ui_run_kwargs['session_middleware_kwargs'] = {'same_site': 'none', 'https_only': True}
    screen.open('/')
    with httpx2.Client() as http_client:
        response = http_client.get(f'http://localhost:{Screen.PORT}/')
        assert response.status_code == 200
        cookie_settings = str(response.headers.get('set-cookie')).lower()
        if custom_cookie_headers:
            assert cookie_settings.endswith('httponly; samesite=none; secure')
        else:
            assert cookie_settings.endswith('httponly; samesite=lax')
