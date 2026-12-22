import asyncio
from collections.abc import Callable
from typing import Any

import httpx2
import pytest

from nicegui import Client, Event, app, background_tasks, binding, ui
from nicegui.testing import Screen, User


async def test_event(user: User):
    event: Event[Any] = Event()

    @ui.page('/')
    def page():
        ui.button('Click me', on_click=event.emit)
        event.subscribe(lambda: ui.notify('clicked'))

    await user.open('/')
    user.find('Click me').click()
    await user.should_see('clicked')


async def test_event_with_args(user: User):
    event = Event[int]()

    @ui.page('/')
    def page():
        ui.button('Click me', on_click=lambda: event.emit(42))
        event.subscribe(lambda: ui.notify('clicked'))
        event.subscribe(lambda x: ui.notify(f'{x = }'))

    await user.open('/')
    user.find('Click me').click()
    await user.should_see('clicked')
    await user.should_see('x = 42')


async def test_event_with_async_handler(user: User):
    event: Event[Any] = Event()

    @ui.page('/')
    def page():
        ui.button('Click me', on_click=event.emit)

        @event.subscribe
        async def handler():
            await asyncio.sleep(0.1)
            ui.notify('clicked')

    await user.open('/')
    user.find('Click me').click()
    await user.should_see('clicked')


async def test_event_handler_in_correct_slot(user: User):
    event: Event[Any] = Event()
    card: ui.card

    @ui.page('/')
    def page():
        nonlocal card
        ui.button('Click me', on_click=event.emit)
        with ui.card() as card:
            event.subscribe(lambda: ui.label('clicked'))

    await user.open('/')
    user.find('Click me').click()
    assert len(card.default_slot.children) == 1


async def test_exception_during_emit(user: User, caplog: pytest.LogCaptureFixture):
    event: Event[Any] = Event()
    event.subscribe(lambda: print(1 / 0))

    exceptions: list[Exception] = []
    app.on_exception(exceptions.append)

    @ui.page('/')
    def page():
        ui.button('Click me', on_click=event.emit)

    await user.open('/')
    user.find('Click me').click()
    assert len(exceptions) == 1 and isinstance(exceptions[0], ZeroDivisionError)
    assert len(caplog.records) == 1 and 'division by zero' in caplog.records[0].message
    caplog.records.pop(0)


async def test_await_emitted(user: User):
    event: Event[Any] = Event()
    app.timer(0.1, lambda: event.emit(42))

    @ui.page('/')
    async def page():
        number = await event.emitted()
        ui.label(f'Emitted number: {number}')

    client = await user.open('/')
    await user.should_see('Emitted number: 42')
    assert not client.delete_handlers, 'a completed await must not leave a delete handler behind'


async def test_emitted_timeout(user: User):
    event: Event[Any] = Event()

    @ui.page('/')
    async def page():
        try:
            await event.emitted(timeout=0.1)
        except TimeoutError as e:
            ui.label(f'caught: {e}')

    await user.open('/')
    await user.should_see('caught: Timed out waiting for event after 0.1 seconds')


@pytest.mark.parametrize('deleted_before_awaiting', [False, True])
async def test_emitted_is_cancelled_when_client_is_deleted(user: User, deleted_before_awaiting: bool):
    """The task awaiting an event must be cancelled when the client is deleted, e.g. after a disconnect,
    no matter whether the deletion happens during the await or before the handler even reaches it."""
    event: Event[Any] = Event()
    results = []

    @ui.page('/')
    def page():
        async def wait_for_event() -> None:
            if deleted_before_awaiting:
                await asyncio.sleep(0.1)  # the client is deleted while the handler is still busy
            await event.emitted()
            results.append('emitted')  # must not run: the event was never fired

        ui.button('Wait', on_click=wait_for_event)

    client = await user.open('/')
    user.find('Wait').click()
    if not deleted_before_awaiting:
        await asyncio.sleep(0.1)  # let the handler start awaiting the event
    client.delete()
    await asyncio.sleep(0.2)  # let the handler reach the await and the cancellation take effect
    assert not results, 'code after emitted() must not run for an event that never happened'
    assert not any('wait_for_event' in task.get_name() for task in background_tasks.running_tasks), \
        'the awaiting task should be cancelled, not leaked'


async def test_deleting_a_client_keeps_the_same_callback_for_other_clients(create_user: Callable[[], User]):
    """Closing one tab must not unsubscribe other tabs that subscribed the same callable."""
    event: Event[Any] = Event()
    calls = []

    def callback() -> None:
        calls.append('called')

    @ui.page('/')
    def page():
        event.subscribe(callback)

    client = await create_user().open('/')
    await create_user().open('/')
    client.delete()
    event.emit()
    assert calls == ['called']


def test_unsubscribe_during_emit():
    """A callback that unsubscribes during an emit must not cause the remaining callbacks to be skipped."""
    event: Event[Any] = Event()
    results = []

    def one_shot() -> None:
        results.append('one-shot')
        event.unsubscribe(one_shot)

    event.subscribe(one_shot)
    event.subscribe(lambda: results.append('regular'))
    event.emit()
    event.emit()
    assert results == ['one-shot', 'regular', 'regular']


async def test_exception_during_call(user: User):
    event: Event[Any] = Event()
    event.subscribe(lambda: print(1 / 0))

    @ui.page('/')
    def page():
        @ui.button('Click me').on_click
        async def click():
            try:
                await event.call()
            except Exception:
                ui.notify('There was an exception')

    await user.open('/')
    user.find('Click me').click()
    await user.should_see('There was an exception')


async def test_chaining_events(user: User):
    event1 = Event[str]()
    event2 = Event[str]()

    @ui.page('/')
    def page():
        ui.button('Click me', on_click=lambda: event1.emit('Hello'))
        event1.subscribe(event2.emit)
        event2.subscribe(ui.notify)

    await user.open('/')
    user.find('Click me').click()
    await user.should_see('Hello')


def test_reconnect(screen: Screen):
    event: Event[Any] = Event()

    @ui.page('/')
    def page():
        button = ui.button('Click me', on_click=event.emit)
        event.subscribe(lambda: button.set_text(button.text + '!'))

    screen.open('/')
    screen.click('Click me')
    screen.should_contain('Click me!')

    screen.selenium.execute_script('window.socket.disconnect();')
    screen.wait(0.5)

    screen.selenium.execute_script('window.socket.connect();')
    screen.wait(0.5)

    screen.click('Click me!')
    screen.should_contain('Click me!!')


async def test_event_memory_leak(screen: Screen):
    event: Event[Any] = Event()

    @ui.page('/memory_leak')
    def memory_leak():
        event.subscribe(ui.notify)

    screen.start_server()
    httpx2.get(f'http://localhost:{Screen.PORT}/memory_leak', timeout=5)
    await asyncio.sleep(1)
    Client.prune_instances(client_age_threshold=0)
    assert not event.callbacks, 'event callbacks should be cleared after pruning clients'


async def test_ui_on_exception(user: User, caplog: pytest.LogCaptureFixture):
    exceptions: list[Exception] = []

    @ui.page('/')
    def page():
        ui.on_exception(exceptions.append)

        def raise_sync():
            raise RuntimeError('sync error')

        async def raise_async():
            raise RuntimeError('async error')

        ui.button('Click sync', on_click=raise_sync)
        ui.button('Click async', on_click=raise_async)

    await user.open('/')
    user.find('Click sync').click()
    user.find('Click async').click()
    await asyncio.sleep(0.1)
    assert len(exceptions) == 2 and 'sync error' in str(exceptions[0]) and 'async error' in str(exceptions[1])
    caplog.records.clear()


@pytest.mark.parametrize('caught', [False, True])
async def test_awaited_event_call_reports_once(user: User, caplog: pytest.LogCaptureFixture, caught: bool):
    seen: list[Exception] = []

    @ui.page('/')
    def page():
        event: Event[[]] = Event()

        async def subscriber():
            raise RuntimeError('boom')

        event.subscribe(subscriber)
        ui.on_exception(seen.append)

        async def call():
            try:
                await event.call()
            except RuntimeError:
                if not caught:
                    raise

        ui.button('fire', on_click=call)

    await user.open('/')
    user.find('fire').click()
    await asyncio.sleep(0.1)
    expected = 0 if caught else 1
    assert len(seen) == expected, 'the exception should be reported once, or not at all if the caller catches it'
    assert len(caplog.records) == expected
    caplog.records.clear()


@pytest.mark.parametrize('is_async', [False, True], ids=['sync', 'async'])
async def test_ui_on_exception_from_subscriber_when_emitted_outside_ui(user: User, caplog: pytest.LogCaptureFixture,
                                                                       is_async: bool):
    seen: list[Exception] = []
    event: Event[[]] = Event()

    @ui.page('/')
    def page():
        ui.on_exception(seen.append)

        def sync_subscriber():
            raise RuntimeError('boom')

        async def async_subscriber():
            raise RuntimeError('boom')

        event.subscribe(async_subscriber if is_async else sync_subscriber)

    await user.open('/')
    app.timer(0.01, event.emit, once=True)  # no UI context, like a data model would emit
    await asyncio.sleep(0.1)
    assert len(seen) == 1 and 'boom' in str(seen[0]), "the subscriber's page should see the exception"
    assert len(caplog.records) == 1 and 'boom' in caplog.records[0].message
    caplog.records.pop(0)


@pytest.mark.parametrize('is_async', [False, True], ids=['sync', 'async'])
async def test_ui_on_exception_from_ui_handler_triggered_outside_ui(user: User, caplog: pytest.LogCaptureFixture,
                                                                    is_async: bool):
    seen: list[Exception] = []
    checkbox: ui.checkbox | None = None

    @ui.page('/')
    def page():
        nonlocal checkbox
        ui.on_exception(seen.append)

        def raise_sync():
            container.clear()  # the page should see the exception even if the handler removes its own element
            raise RuntimeError('boom')

        async def raise_async():
            container.clear()
            raise RuntimeError('boom')

        with ui.column() as container, ui.card():
            checkbox = ui.checkbox(on_change=raise_async if is_async else raise_sync)

    await user.open('/')
    assert checkbox is not None
    app.timer(0.01, lambda: checkbox.set_value(True), once=True)
    await asyncio.sleep(0.1)
    assert len(seen) == 1 and 'boom' in str(seen[0])
    assert len(caplog.records) == 1 and 'boom' in caplog.records[0].message
    caplog.records.pop(0)


async def test_ui_on_exception_routes_to_owning_client_on_shared_binding(create_user: Callable[[], User],
                                                                         caplog: pytest.LogCaptureFixture):
    class Model:
        v = binding.BindableProperty()

        def __init__(self) -> None:
            self.v = 'initial'

    model = Model()
    a_exceptions: list[Exception] = []
    b_exceptions: list[Exception] = []

    @ui.page('/a')
    def page_a():
        ui.on_exception(a_exceptions.append)

        def raise_error():
            raise RuntimeError('boom')

        ui.input(value='initial', on_change=raise_error).bind_value(model, 'v')

    @ui.page('/b')
    def page_b():
        ui.on_exception(b_exceptions.append)
        ui.button('update', on_click=lambda: setattr(model, 'v', 'new'))

    await create_user().open('/a')
    user_b = create_user()
    await user_b.open('/b')
    user_b.find('update').click()
    assert len(a_exceptions) == 1 and 'boom' in str(a_exceptions[0])
    assert not b_exceptions
    assert len(caplog.records) == 1 and 'boom' in caplog.records[0].message
    caplog.records.pop(0)


async def test_failing_exception_handler_does_not_skip_other_handlers(user: User, caplog: pytest.LogCaptureFixture):
    page_exceptions: list[Exception] = []
    app_exceptions: list[Exception] = []
    app.on_exception(lambda: 1 / 0)
    app.on_exception(app_exceptions.append)

    @ui.page('/')
    def page():
        ui.on_exception(lambda: 1 / 0)
        ui.on_exception(page_exceptions.append)

        def raise_error():
            raise RuntimeError('some error')

        ui.button('Click me', on_click=raise_error)

    await user.open('/')
    user.find('Click me').click()
    assert len(page_exceptions) == 1 and 'some error' in str(page_exceptions[0])
    assert len(app_exceptions) == 1 and 'some error' in str(app_exceptions[0])
    assert [record.message for record in caplog.records] == [
        'Exception handler <lambda> raised an exception',
        'some error',
        'Exception handler <lambda> raised an exception',
    ]
    caplog.records.clear()


async def test_exception_after_deleting_the_handler_container(user: User, caplog: pytest.LogCaptureFixture):
    exceptions: list[Exception] = []
    page_exceptions: list[Exception] = []
    app.on_exception(exceptions.append)

    @ui.page('/')
    def page():
        ui.on_exception(page_exceptions.append)

        async def slow_handler():
            await asyncio.sleep(0.1)
            raise ValueError('real error')

        columns = []  # keep the column out of the lambda's closure so it is really gone after deletion
        with ui.column() as column:
            ui.button('start', on_click=slow_handler)
        columns.append(column)
        ui.button('delete', on_click=lambda: columns.pop().delete())

    await user.open('/')
    user.find('start').click()
    user.find('delete').click()
    await asyncio.sleep(0.3)
    assert [type(e) for e in exceptions] == [ValueError]
    assert [type(e) for e in page_exceptions] == [ValueError], 'the page still exists and should see the exception'
    assert len(caplog.records) == 1 and 'real error' in caplog.records[0].message
    caplog.records.pop(0)


async def test_exception_after_deleting_the_client(user: User, caplog: pytest.LogCaptureFixture):
    app_exceptions: list[Exception] = []
    page_exceptions: list[Exception] = []
    app.on_exception(app_exceptions.append)

    @ui.page('/')
    def page():
        ui.on_exception(page_exceptions.append)
        ui.on_exception(lambda: ui.notify('error'))

        async def slow_handler():
            await asyncio.sleep(0.1)
            raise ValueError('real error')

        ui.button('start', on_click=slow_handler)
        ui.button('delete', on_click=lambda: ui.context.client.delete())

    await user.open('/')
    user.find('start').click()
    user.find('delete').click()
    await asyncio.sleep(0.3)
    assert [type(e) for e in app_exceptions] == [ValueError]
    assert not page_exceptions, 'handlers of a deleted page should not run'
    assert not user.notify.messages, 'handlers of a deleted page should not run'
    assert len(caplog.records) == 1 and 'real error' in caplog.records[0].message
    caplog.records.pop(0)
