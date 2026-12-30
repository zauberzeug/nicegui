import asyncio
import contextlib
import functools
from dataclasses import dataclass

import pytest

from nicegui import ElementFilter, Event, background_tasks, ui
from nicegui.testing import Screen, User


def test_refreshable(screen: Screen) -> None:
    numbers: list[int] = []

    @ui.refreshable
    def number_ui() -> None:
        ui.label('[' + ', '.join(str(n) for n in sorted(numbers)) + ']')

    @ui.page('/')
    def page():
        number_ui()
        ui.button('Refresh', on_click=number_ui.refresh)

    screen.open('/')
    screen.should_contain('[]')

    numbers.append(1)
    screen.click('Refresh')
    screen.should_contain('[1]')

    numbers.append(2)
    screen.click('Refresh')
    screen.should_contain('[1, 2]')

    numbers.clear()
    screen.click('Refresh')
    screen.should_contain('[]')


def test_async_refreshable(screen: Screen) -> None:
    numbers: list[int] = []

    @ui.refreshable
    async def number_ui() -> None:
        await asyncio.sleep(0.1)
        ui.label('[' + ', '.join(str(n) for n in sorted(numbers)) + ']')

    @ui.page('/')
    async def index():
        with ui.column():  # this is necessary to reproduce bug #863
            await number_ui()
        ui.button('Refresh', on_click=number_ui.refresh)

    screen.open('/')
    screen.should_contain('[]')

    numbers.append(1)
    screen.click('Refresh')
    screen.should_contain('[1]')
    screen.should_not_contain('[]')  # ensure bug #863 is fixed

    numbers.append(2)
    screen.click('Refresh')
    screen.should_contain('[1, 2]')
    screen.should_not_contain('[]')

    numbers.clear()
    screen.click('Refresh')
    screen.should_contain('[]')


def test_multiple_targets(screen: Screen) -> None:
    count = 0

    class MyClass:

        def __init__(self, name: str) -> None:
            self.name = name
            self.state = 1

        @ui.refreshable_method
        def create_ui(self) -> None:
            nonlocal count
            count += 1
            ui.label(f'{self.name} = {self.state} ({count})')
            ui.button(f'increment {self.name}', on_click=self.increment)

        def increment(self) -> None:
            self.state += 1
            self.create_ui.refresh()

    @ui.page('/')
    def page():
        a = MyClass('A')
        a.create_ui()

        b = MyClass('B')
        b.create_ui()

    screen.open('/')
    screen.should_contain('A = 1 (1)')
    screen.should_contain('B = 1 (2)')

    screen.click('increment A')
    screen.should_contain('A = 2 (3)')
    screen.should_contain('B = 1 (2)')

    screen.click('increment B')
    screen.should_contain('A = 2 (3)')
    screen.should_contain('B = 2 (4)')


def test_refreshable_method_back_to_back_refresh(screen: Screen) -> None:
    # https://github.com/zauberzeug/nicegui/issues/5888
    class MyClass:

        def __init__(self, name: str) -> None:
            self.name = name
            self.create_ui()

        @ui.refreshable_method
        def create_ui(self) -> None:
            ui.label(f'{self.name}')

    @ui.page('/')
    def page():
        a = MyClass('A1')
        b = MyClass('B1')

        def update():
            a.name = 'A2'
            b.name = 'B2'
            a.create_ui.refresh()
            b.create_ui.refresh()

        ui.button('Update', on_click=update)

    screen.open('/')
    screen.click('Update')
    screen.should_contain('A2')
    screen.should_contain('B2')


async def test_refreshable_methods_keep_their_instance(user: User):
    @dataclass
    class Card:
        name: str

        @ui.refreshable_method
        def show(self, text: str) -> None:
            ui.label(f'{self.name}: {text}')

    @ui.page('/')
    def page():
        for i, show in enumerate([Card('A').show, Card('B').show, Card('B').show]):
            show('old')
            ui.button(f'Refresh {i}', on_click=lambda show=show: show.refresh('new'))

    def labels() -> list[str]:
        with user:
            return [label.text for label in ElementFilter(kind=ui.label)]

    await user.open('/')
    assert labels() == ['A: old', 'B: old', 'B: old']

    user.find('Refresh 1').click()
    await user.should_see('B: new')
    assert labels() == ['A: old', 'B: new', 'B: old'], 'an equal instance should not be refreshed'


def test_comparing_refreshable_methods():
    @dataclass  # instances are equal but not hashable
    class Card:
        name: str

        @ui.refreshable_method
        def show(self) -> None:
            pass

        @ui.refreshable_method
        def edit(self) -> None:
            pass

    a, b = Card('A'), Card('A')
    assert a.show == a.show
    assert len({a.show, a.show, a.edit, b.show, Card.show}) == 4

    event = Event[[]]()
    event.subscribe(a.show)
    event.subscribe(b.show)
    event.unsubscribe(a.show)
    assert [callback.func for callback in event.callbacks] == [b.show]


async def test_refresh_recursive_function(user: User):
    calls: list[int] = []

    @ui.refreshable
    def countdown(number: int) -> None:
        calls.append(number)
        ui.label(f'Number {number}')
        if number > 0:
            countdown(number - 1)

    @ui.page('/')
    def page():
        countdown(2)

    await user.open('/')
    calls.clear()
    with user:
        await countdown.refresh()
    assert calls == [2, 1, 0], 'nested targets are deleted by the refresh and should not run again'


def test_refresh_with_arguments(screen: Screen):
    count = 0

    @ui.refreshable
    def some_ui(value: int):
        nonlocal count
        count += 1
        ui.label(f'{count=}, {value=}')

    @ui.page('/')
    def page():
        some_ui(0)
        ui.button('refresh', on_click=some_ui.refresh)
        ui.button('refresh()', on_click=lambda: some_ui.refresh())  # pylint: disable=unnecessary-lambda
        ui.button('refresh(1)', on_click=lambda: some_ui.refresh(1))
        ui.button('refresh(2)', on_click=lambda: some_ui.refresh(2))
        ui.button('refresh(value=3)', on_click=lambda: some_ui.refresh(value=3))

    screen.open('/')
    screen.should_contain('count=1, value=0')

    screen.click('refresh')
    screen.should_contain('count=2, value=0')

    screen.click('refresh()')
    screen.should_contain('count=3, value=0')

    screen.click('refresh(1)')
    screen.should_contain('count=4, value=1')

    screen.click('refresh(2)')
    screen.should_contain('count=5, value=2')

    screen.click('refresh(value=3)')
    screen.wait(0.5)
    screen.assert_py_logger(
        'ERROR', "'value' needs to be consistently passed to some_ui() either as positional or as keyword argument")


def test_refresh_deleted_element(screen: Screen):
    @ui.refreshable
    def some_ui():
        ui.label('some text')

    @ui.page('/')
    def page():
        with ui.card() as card:
            some_ui()

        ui.button('Refresh', on_click=some_ui.refresh)
        ui.button('Clear', on_click=card.clear)

        some_ui()

    screen.open('/')
    screen.should_contain('some text')

    screen.click('Clear')
    screen.click('Refresh')


def test_refresh_with_function_reference(screen: Screen):
    # https://github.com/zauberzeug/nicegui/issues/1283
    class Test:

        def __init__(self, name):
            self.name = name
            self.count = 0
            self.ui()

        @ui.refreshable_method
        def ui(self):
            ui.notify(f'Refreshing {self.name} ({self.count})')
            self.count += 1
            ui.button(self.name, on_click=self.ui.refresh)

    @ui.page('/')
    def page():
        Test('A')
        Test('B')

    screen.open('/')
    screen.should_contain('Refreshing A (0)')
    screen.should_contain('Refreshing B (0)')
    screen.click('A')
    screen.should_contain('Refreshing A (1)')
    screen.click('B')
    screen.should_contain('Refreshing B (1)')


def test_refreshable_with_state(screen: Screen):
    @ui.refreshable
    def counter(title: str):
        count, set_count = ui.state(0)
        ui.label(f'{title}: {count}')
        ui.button(f'Increment {title}', on_click=lambda: set_count(count + 1))

    @ui.page('/')
    def page():
        counter('A')
        counter('B')

    screen.open('/')
    screen.should_contain('A: 0')
    screen.should_contain('B: 0')

    screen.click('Increment A')
    screen.should_contain('A: 1')
    screen.should_contain('B: 0')

    screen.click('Increment B')
    screen.wait(0.5)
    screen.should_contain('A: 1')
    screen.should_contain('B: 1')


async def test_state_after_nested_refreshable(user: User):
    @ui.refreshable
    def inner():
        count, set_count = ui.state(0)
        ui.button(f'Inner: {count}', on_click=lambda: set_count(count + 1))

    @ui.refreshable
    def outer():
        inner()
        count, set_count = ui.state(0)
        ui.button(f'Outer: {count}', on_click=lambda: set_count(count + 1))

    @ui.page('/')
    def page():
        outer()
        with pytest.raises(RuntimeError, match='can only be used inside'):
            ui.state(0)

    await user.open('/')
    user.find('Outer: 0').click()
    await user.should_see('Outer: 1')

    user.find('Inner: 0').click()
    await user.should_see('Inner: 1')
    await user.should_see('Outer: 1')


async def test_state_in_concurrent_async_refreshables(user: User):
    def counter(title: str):
        @ui.refreshable
        async def content():
            await asyncio.sleep(0)
            count, set_count = ui.state(0)
            ui.button(f'{title}: {count}', on_click=lambda: set_count(count + 1))
        return content()

    @ui.page('/')
    async def page():
        await asyncio.gather(counter('A'), counter('B'))

    await user.open('/')
    user.find('A: 0').click()
    await user.should_see('A: 1')
    await user.should_see('B: 0')


def test_refreshable_with_return_value(screen: Screen):
    @ui.refreshable
    def number_ui() -> int:
        ui.label('42')
        return 42

    @ui.page('/')
    def page():
        answer = number_ui()
        assert answer == 42

    screen.open('/')
    screen.should_contain('42')


def test_awaitable_refresh(screen: Screen):
    events = []

    @ui.refreshable
    async def content(number: int):
        events.append('refresh started')
        await asyncio.sleep(0.5)
        ui.label(f'1 / {number} = {1 / number}')
        events.append('refresh finished')

    async def update(number: int):
        events.append('update started')
        try:
            await content.refresh(number)
        except ZeroDivisionError:
            events.append('refresh failed')
            ui.label('error handled')
        events.append('update finished')

    @ui.page('/')
    async def page():
        await content(1)
        ui.button('Try 2', on_click=lambda: update(2))
        ui.button('Try 0', on_click=lambda: update(0))

    screen.open('/')
    screen.should_contain('1 / 1 = 1.0')
    assert events == ['refresh started', 'refresh finished']

    events.clear()
    screen.click('Try 2')
    screen.should_contain('1 / 2 = 0.5')
    assert events == ['update started', 'refresh started', 'refresh finished', 'update finished']

    events.clear()
    screen.click('Try 0')
    screen.should_contain('error handled')
    assert events == ['update started', 'refresh started', 'refresh failed', 'update finished']


@pytest.mark.parametrize('is_async', [False, True], ids=['sync', 'async'])
@pytest.mark.parametrize('awaited', [False, True])
async def test_report_exception(user: User, caplog: pytest.LogCaptureFixture, is_async: bool, awaited: bool):
    seen: list[Exception] = []

    def handle(e: Exception) -> None:
        seen.append(e)
        ui.label('error handled')

    @ui.page('/')
    async def page():
        ui.on_exception(handle)

        async def refresh_awaited():
            await part.refresh(True)

        def build(explode: bool) -> None:
            if explode:
                raise RuntimeError('boom')
            with ui.row():  # the refresh deletes this row and thereby the slot of the button
                ui.button('fire', on_click=refresh_awaited if awaited else lambda: part.refresh(True))

        @ui.refreshable
        def sync_part(explode: bool = False):
            build(explode)

        @ui.refreshable
        async def async_part(explode: bool = False):
            await asyncio.sleep(0)
            build(explode)

        part = async_part if is_async else sync_part
        result = part()
        if is_async:
            await result

    await user.open('/')
    user.find('fire').click()
    await user.should_see('error handled')
    assert len(seen) == 1, f'ui.on_exception should see exactly one exception, saw {len(seen)}'
    assert len(caplog.records) == 1 and 'boom' in caplog.records[0].message
    caplog.records.pop(0)


async def test_refresh_partial(user: User) -> None:
    numbers = [1]

    def number_ui(prefix: str) -> None:
        ui.label(f'{prefix} {numbers}')

    part = ui.refreshable(functools.partial(number_ui, 'numbers:'))

    @ui.page('/')
    def page():
        part()

    await user.open('/')
    await user.should_see('numbers: [1]')

    numbers.append(2)
    part.refresh()
    await user.should_see('numbers: [1, 2]')


async def test_async_refreshable_with_two_state_setters(user: User):
    # https://github.com/zauberzeug/nicegui/issues/6627
    @ui.refreshable
    async def content():
        await asyncio.sleep(0)
        count, set_count = ui.state(0)
        color, set_color = ui.state('blue')
        ui.label(f'{count} {color}')
        ui.button('Go', on_click=lambda: (set_count(1), set_color('red')))

    @ui.page('/')
    async def page():
        await content()

    await user.open('/')
    await user.should_see('0 blue')

    user.find('Go').click()
    await user.should_see('1 red')
    await user.should_not_see('0 blue')
    await asyncio.sleep(0.1)
    assert len(user.find('1 red').elements) == 1


async def test_refresh_during_initial_await(user: User):
    # https://github.com/zauberzeug/nicegui/issues/6627
    release = asyncio.Event()

    @ui.refreshable
    async def content():
        await release.wait()
        ui.label('content')

    @ui.page('/')
    async def page():
        async def refresh_and_release():
            await asyncio.sleep(0.1)  # the initial run is still waiting at this point
            content.refresh()
            release.set()

        background_tasks.create(refresh_and_release())
        await content()

    await user.open('/')
    await user.should_see('content')
    await asyncio.sleep(0.1)
    assert len(user.find('content').elements) == 1


@pytest.mark.parametrize('refresh', [False, True])
async def test_timeout_stops_async_refreshable(user: User, refresh: bool):
    events = []

    @ui.refreshable
    async def content(delay: float):
        try:
            await asyncio.sleep(delay)
            events.append('done')
        finally:
            await asyncio.sleep(0)
            events.append('cleanup')

    @ui.page('/')
    async def page():
        await content(0)

        async def load():
            try:
                async with asyncio.timeout(0.1):
                    await (content.refresh(0.3) if refresh else content(0.3))
            except TimeoutError:
                events.append('timeout')

        ui.button('Load', on_click=load)

    await user.open('/')
    user.find('Load').click()
    await asyncio.sleep(0.5)
    assert events == ['done', 'cleanup', 'cleanup', 'timeout']


async def test_cleanup_error_of_async_refreshable_after_timeout(user: User):
    @ui.refreshable
    async def content():
        try:
            await asyncio.sleep(1)
        finally:
            raise ValueError('cleanup failed')

    @ui.page('/')
    async def page():
        with pytest.raises(ValueError, match='cleanup failed'):
            async with asyncio.timeout(0.1):
                await content()
        ui.label('caught')

    await user.open('/')
    await user.should_see('caught')


async def test_timeout_keeps_newer_run_of_async_refreshable(user: User):
    release = asyncio.Event()

    @ui.refreshable
    async def content(text: str):
        await release.wait()
        ui.label(text)

    @ui.page('/')
    def page():
        async def load():
            with contextlib.suppress(TimeoutError):
                async with asyncio.timeout(0.1):
                    result = content('old')
                    content.refresh('new')
                    await result
            release.set()

        ui.button('Load', on_click=load)

    await user.open('/')
    user.find('Load').click()
    await user.should_see('new')
