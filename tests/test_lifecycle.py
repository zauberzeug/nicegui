import asyncio
import re

import httpx2
import pytest
import socketio

from nicegui import Client, app, run, ui
from nicegui.testing import Screen, User, user_simulation


async def test_ui_on_exception_from_async_connect_handler(user: User, caplog: pytest.LogCaptureFixture):
    seen: list[Exception] = []

    @ui.page('/')
    def page():
        ui.on_exception(seen.append)

        async def on_connect():
            raise RuntimeError('boom')

        ui.context.client.on_connect(on_connect)

    await user.open('/')
    await asyncio.sleep(0.1)
    assert len(seen) == 1 and 'boom' in str(seen[0])
    assert len(caplog.records) == 1 and 'boom' in caplog.records[0].message
    caplog.records.pop(0)


def test_adding_elements_during_onconnect_on_auto_index_page(screen: Screen):
    connections = {'count': 0}
    app.on_connect(lambda _: connections.update(count=connections['count'] + 1))

    @ui.page('/')
    def page():
        ui.label('Hello')

    screen.open('/')
    screen.should_contain('Hello')
    assert connections['count'] == 1

    screen.open('/')
    screen.should_contain('Hello')
    assert connections['count'] == 2

    screen.open('/')
    screen.should_contain('Hello')
    assert connections['count'] == 3


def test_async_connect_handler(screen: Screen):
    connections = {'count': 0}

    @app.on_connect
    async def handle_connect():
        await asyncio.sleep(0.1)
        connections.update(count=connections['count'] + 1)

    @ui.page('/')
    def page():
        ui.label('Hello')

    screen.open('/')
    screen.should_contain('Hello')
    screen.wait_for(lambda: connections['count'] == 1)

    screen.open('/')
    screen.should_contain('Hello')
    screen.wait_for(lambda: connections['count'] == 2)

    screen.open('/')
    screen.should_contain('Hello')
    screen.wait_for(lambda: connections['count'] == 3)
    screen.wait(0.1)
    assert connections['count'] == 3


def test_connect_disconnect_is_called_for_each_client(screen: Screen):
    events: list[str] = []

    @ui.page('/', reconnect_timeout=0)
    def page():
        ui.label(f'client id: {ui.context.client.id}')
    app.on_connect(lambda: events.append('connect'))
    app.on_disconnect(lambda: events.append('disconnect'))

    screen.open('/')
    screen.wait(0.5)
    screen.open('/')
    screen.wait(0.5)
    screen.open('/')
    screen.wait_for(lambda: len(events) == 5)
    screen.wait(0.1)
    assert events == ['connect', 'disconnect', 'connect', 'disconnect', 'connect']


async def test_disconnect_without_client_id_in_connect_query(screen: Screen):
    events: list[str] = []

    @ui.page('/', reconnect_timeout=0)
    def page():
        ui.label('Hello')
    app.on_connect(lambda: events.append('connect'))
    app.on_disconnect(lambda: events.append('disconnect'))

    screen.start_server()
    httpx2.get(screen.url, timeout=5)
    client_id = next(reversed(Client.instances))
    sio = socketio.AsyncClient()
    await sio.connect(screen.url, socketio_path='/_nicegui_ws/socket.io')  # no query parameters at all
    await sio.call('handshake', {'client_id': client_id, 'tab_id': 'tab', 'document_id': 'document'})
    await sio.disconnect()

    screen.wait_for(lambda: not Client.instances)  # a leaked client would stay connected forever
    assert events == ['connect', 'disconnect'], 'disconnect should not depend on the client ID being in the query'


def test_startup_and_shutdown_handlers(screen: Screen):
    events: list[str] = []

    def startup():
        events.append('startup')

    async def startup_async():
        events.append('startup_async')

    def shutdown():
        events.append('shutdown')

    async def shutdown_async():
        events.append(await run.io_bound(str, 'shutdown_async'))
        events.append(await run.cpu_bound(str, 'shutdown_cpu_bound'))

    app.on_startup(startup)
    app.on_startup(startup_async)
    app.on_shutdown(shutdown_async)
    app.on_shutdown(shutdown)

    coroutine = startup_async()
    with pytest.raises(TypeError, match='expects a synchronous or asynchronous function'):
        app.on_startup(coroutine)  # type: ignore[arg-type]
    coroutine.close()

    @ui.page('/')
    def page():
        ui.label('Hello')

    screen.open('/')
    screen.wait_for(lambda: events == ['startup', 'startup_async'])

    screen.allowed_js_errors.append('ERR_CONNECTION_REFUSED')  # the browser tries to reconnect to the stopped server
    app.shutdown()
    assert screen.server_thread is not None
    screen.server_thread.join(timeout=30)  # the first cpu_bound call spawns a worker process, which takes a while
    assert events == ['startup', 'startup_async', 'shutdown_async', 'shutdown_cpu_bound', 'shutdown']


async def test_failing_shutdown_handlers_do_not_skip_the_others(caplog: pytest.LogCaptureFixture):
    events: list[str] = []

    def fail():
        raise RuntimeError('boom')

    async def fail_async():
        raise RuntimeError('async boom')

    async def await_cancelled_task():
        task = asyncio.create_task(asyncio.sleep(10))
        task.cancel()
        await task

    async with user_simulation(lambda: None):
        app.on_exception(lambda e: events.append(f'exception: {e}'))
        app.on_shutdown(fail)
        app.on_shutdown(fail_async)
        app.on_shutdown(await_cancelled_task)
        app.on_shutdown(lambda: events.append('shutdown'))

    assert events == ['exception: boom', 'exception: async boom', 'shutdown']
    assert [record.message for record in caplog.records] == \
        ['boom', 'async boom', 'Shutdown handler await_cancelled_task was cancelled']
    assert app.is_stopped


def test_all_lifecycle_handlers_are_called(screen: Screen):
    events: list[str] = []

    app.on_connect(lambda: events.append('app connect'))
    app.on_disconnect(lambda: events.append('app disconnect'))
    app.on_delete(lambda: events.append('app delete'))

    @ui.page('/')
    def page():
        ui.context.client.on_connect(lambda: events.append('page connect'))
        ui.context.client.on_disconnect(lambda: events.append('page disconnect'))
        ui.context.client.on_delete(lambda: events.append('page delete'))

        ui.button('Delete', on_click=ui.context.client.delete)

    screen.open('/')
    screen.wait_for(lambda: events == ['page connect', 'app connect'])

    screen.selenium.execute_script('window.socket.disconnect();')
    screen.wait_for(lambda: events == ['page connect', 'app connect',
                                       'page disconnect', 'app disconnect'])

    screen.selenium.execute_script('window.socket.connect();')
    screen.wait_for(lambda: events == ['page connect', 'app connect',
                                       'page disconnect', 'app disconnect',
                                       'page connect', 'app connect'])

    screen.click('Delete')
    screen.wait_for(lambda: len(events) == 8)
    screen.wait(0.1)
    assert events == ['page connect', 'app connect',
                      'page disconnect', 'app disconnect',
                      'page connect', 'app connect',
                      'page delete', 'app delete']


def test_no_double_delete(screen: Screen):
    events: list[str] = []

    @ui.page('/', reconnect_timeout=3)
    def page():
        ui.context.client.on_delete(lambda: events.append('delete'))

    screen.open('/')
    screen.wait(1)
    screen.close()  # will trigger client.delete() after another 3 seconds
    Client.prune_instances(client_age_threshold=0)  # should do nothing because client is still trying to reconnect
    screen.wait(4)  # meanwhile client.delete() will be called without raising KeyError
    assert len(events) == 1, 'delete event should be called only once'


@pytest.mark.parametrize('name', ['NICEGUI_HOST', 'NICEGUI_PORT', 'NICEGUI_PROTOCOL'])
def test_warning_about_ignored_environment_variable(screen: Screen, monkeypatch: pytest.MonkeyPatch, name: str):
    monkeypatch.setenv(name, 'x')

    screen.start_server()
    httpx2.get(screen.url, timeout=5)
    screen.assert_py_logger('WARNING', re.compile(f'Ignoring {name}=x, which is only used internally.'))
