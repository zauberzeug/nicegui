import asyncio
import threading
from typing import Literal

import pytest
from selenium.webdriver.common.action_chains import ActionChains
from selenium.webdriver.common.actions.action_builder import ActionBuilder
from selenium.webdriver.common.actions.mouse_button import MouseButton
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys

from nicegui import Client, events, ui
from nicegui.testing import Screen


def click_sync_no_args():
    ui.label('click_sync_no_args')


def click_sync_with_args(_: events.EventArguments):
    ui.label('click_sync_with_args')


async def click_async_no_args():
    await asyncio.sleep(0.1)
    ui.label('click_async_no_args')


async def click_async_with_args(_: events.EventArguments):
    await asyncio.sleep(0.1)
    ui.label('click_async_with_args')


async def click_lambda_with_async_and_parameters(msg: str):
    await asyncio.sleep(0.1)
    ui.label(f'click_lambda_with_async_and_parameters: {msg}')


def test_click_events(screen: Screen):
    @ui.page('/')
    def page():
        ui.button('click_sync_no_args', on_click=click_sync_no_args)
        ui.button('click_sync_with_args', on_click=click_sync_with_args)
        ui.button('click_async_no_args', on_click=click_async_no_args)
        ui.button('click_async_with_args', on_click=click_async_with_args)
        ui.button('click_lambda_with_async_and_parameters',
                  on_click=lambda: click_lambda_with_async_and_parameters('works'))

    screen.open('/')
    screen.click('click_sync_no_args')
    screen.click('click_sync_with_args')
    screen.click('click_async_no_args')
    screen.click('click_async_with_args')
    screen.click('click_lambda_with_async_and_parameters')
    screen.should_contain('click_sync_no_args')
    screen.should_contain('click_sync_with_args')
    screen.should_contain('click_async_no_args')
    screen.should_contain('click_async_with_args')
    screen.should_contain('click_lambda_with_async_and_parameters: works')


def test_generic_events(screen: Screen):
    @ui.page('/')
    def page():
        ui.label('click_sync_no_args').on('click', click_sync_no_args, [])
        ui.label('click_sync_with_args').on('click', click_sync_with_args, [])
        ui.label('click_async_no_args').on('click', click_async_no_args, [])
        ui.label('click_async_with_args').on('click', click_async_with_args, [])

    screen.open('/')
    screen.click('click_sync_no_args')
    screen.click('click_sync_with_args')
    screen.click('click_async_no_args')
    screen.click('click_async_with_args')
    screen.should_contain('click_sync_no_args')
    screen.should_contain('click_sync_with_args')
    screen.should_contain('click_async_no_args')
    screen.should_contain('click_async_with_args')


def test_event_with_update_before_await(screen: Screen):
    @ui.page('/')
    def page():
        async def update():
            ui.label('1')
            await button.clicked()
            ui.label('2')

        ui.button('update', on_click=update)
        button = ui.button('next')

    screen.open('/')
    screen.click('update')
    screen.should_contain('1')
    screen.click('next')
    screen.should_contain('2')


def test_event_modifiers(screen: Screen):
    events = []

    @ui.page('/')
    def page():
        ui.input('A').on('keydown', lambda _: events.append('A'), [])
        ui.input('B').on('keydown.x', lambda _: events.append('B'), [])
        ui.input('C').on('keydown.once', lambda _: events.append('C'), [])
        ui.input('D').on('keydown.shift.x', lambda _: events.append('D'), [])

    screen.open('/')
    screen.selenium.find_element(By.XPATH, '//*[@aria-label="A"]').send_keys('x')
    screen.selenium.find_element(By.XPATH, '//*[@aria-label="B"]').send_keys('xy')
    screen.selenium.find_element(By.XPATH, '//*[@aria-label="C"]').send_keys('xx')
    screen.selenium.find_element(By.XPATH, '//*[@aria-label="D"]').send_keys('Xx')
    screen.wait_for(lambda: events == ['A', 'B', 'C', 'D'])


def test_mouse_button_and_exact_modifiers(screen: Screen):
    events = []

    @ui.page('/')
    def page():
        button = ui.button('Target')
        button.on('mousedown.left', lambda: events.append('left'), [])
        button.on('mousedown.right', lambda: events.append('right'), [])
        button.on('mousedown.middle', lambda: events.append('middle'), [])
        ui.input('A').on('keydown.enter.exact', lambda: events.append('exact'), [])
        ui.input('B').on('keydown.left', lambda: events.append('arrow'), [])

    screen.open('/')
    target = screen.find('Target')
    target.click()
    ActionChains(screen.selenium).context_click(target).perform()
    middle_click = ActionBuilder(screen.selenium)
    middle_click.pointer_action.move_to(target).pointer_down(MouseButton.MIDDLE).pointer_up(MouseButton.MIDDLE)
    middle_click.perform()
    screen.selenium.find_element(By.XPATH, '//*[@aria-label="A"]').send_keys(Keys.ENTER)
    ActionChains(screen.selenium).key_down(Keys.SHIFT).send_keys(Keys.ENTER).key_up(Keys.SHIFT).perform()
    screen.selenium.find_element(By.XPATH, '//*[@aria-label="B"]').send_keys(Keys.ARROW_LEFT)
    screen.wait_for(lambda: len(events) >= 5)
    assert events == ['left', 'right', 'middle', 'exact', 'arrow']


def test_throttling(screen: Screen):
    events = []

    @ui.page('/')
    def page():
        ui.button('Test', on_click=lambda: events.append(1)).on('click', lambda: events.append(2), [], throttle=1)

    screen.open('/')
    screen.click('Test')
    screen.click('Test')
    screen.click('Test')
    screen.wait_for(lambda: events[:4] == [1, 2, 1, 1])
    screen.wait_for(lambda: events == [1, 2, 1, 1, 2])

    screen.click('Test')
    screen.click('Test')
    screen.click('Test')
    screen.wait_for(lambda: events == [1, 2, 1, 1, 2, 1, 2, 1, 1])


def test_throttling_variants(screen: Screen):
    events = []
    value = 0

    @ui.page('/')
    def page():
        ui.button('Both').on('click', lambda: events.append(value), [], throttle=1)
        ui.button('Leading').on('click', lambda: events.append(value), [], throttle=1, trailing_events=False)
        ui.button('Trailing').on('click', lambda: events.append(value), [], throttle=1, leading_events=False)

    screen.open('/')
    value = 1
    screen.click('Both')
    screen.wait_for(lambda: events == [1])
    value = 2
    screen.click('Both')
    value = 3
    screen.click('Both')
    assert events == [1]
    screen.wait_for(lambda: events == [1, 3])

    events = []
    value = 1
    screen.click('Leading')
    screen.wait_for(lambda: events == [1])
    value = 2
    screen.click('Leading')
    value = 3
    screen.click('Leading')
    assert events == [1]
    screen.wait(1.1)
    assert events == [1]

    events = []
    value = 1
    screen.click('Trailing')
    value = 2
    screen.click('Trailing')
    value = 3
    screen.click('Trailing')
    assert events == []  # pylint: disable=use-implicit-booleaness-not-comparison
    screen.wait_for(lambda: events == [3])


@pytest.mark.parametrize('attribute', ['disabled', 'hidden'])
def test_server_side_validation(screen: Screen, attribute: Literal['disabled', 'hidden']):
    @ui.page('/')
    def page():
        b = ui.button('Button', on_click=lambda: ui.label('Button clicked'))
        n = ui.number('Number', on_change=lambda: ui.label('Number changed'))
        if attribute == 'disabled':
            b.disable()
            n.disable()
        else:
            b.set_visibility(False)
            n.set_visibility(False)
        ui.button('Forbidden', on_click=lambda: ui.run_javascript(f'''
            getElement({b.id}).$emit("click", {{"id": {b.id}, "listener_id": {next(iter(b._event_listeners))}}});
        '''))  # pylint: disable=protected-access
        ui.button('Allowed', on_click=lambda: n.set_value(42))

    screen.open('/')
    screen.click('Forbidden')
    # triggering the click event through JavaScript does not work
    screen.should_not_contain('Button clicked', duration=1.0)

    screen.click('Allowed')
    screen.should_contain('Number changed')  # triggering the change event through Python works


def test_js_handler(screen: Screen) -> None:
    @ui.page('/')
    def page():
        ui.button('Button').on('click', js_handler='() => document.body.appendChild(document.createTextNode("Click!"))')

    screen.open('/')
    screen.click('Button')
    screen.should_contain('Click!')


def test_delegated_event_with_argument_filtering(screen: Screen) -> None:
    ids = []

    @ui.page('/')
    def page():
        ui.html('''
            <p data-id="A">Item A</p>
            <p data-id="B">Item B</p>
            <p data-id="C">Item C</p>
        ''', sanitize=False).on('click', lambda e: ids.append(e.args), js_handler='(e) => emit(e.target.dataset.id)')

    screen.open('/')
    screen.click('Item A')
    screen.click('Item B')
    screen.click('Item C')
    screen.wait_for(lambda: len(ids) == 3)
    screen.wait(0.1)
    assert ids == ['A', 'B', 'C']


def test_value_change_event_arguments(screen: Screen):
    events = []

    @ui.page('/')
    def page():
        ui.checkbox('Checkbox', on_change=lambda e: events.append((e.value, e.previous_value)))
        ui.radio({101: 'Alice', 205: 'Bob'}, value=101, on_change=lambda e: events.append((e.value, e.previous_value)))

    screen.open('/')
    screen.click('Checkbox')
    screen.wait_for(lambda: events == [(True, False)])
    screen.wait_for(lambda: screen.find_by_class('q-checkbox').get_attribute('aria-checked') == 'true')

    screen.click('Checkbox')
    screen.wait_for(lambda: len(events) == 2)
    screen.wait(0.1)
    assert events == [(True, False), (False, True)]

    screen.click('Bob')
    screen.wait_for(lambda: len(events) == 3)
    screen.wait(0.1)
    assert events == [(True, False), (False, True), (205, 101)]


async def test_late_event_registration(screen: Screen):
    events = []

    @ui.page('/')
    async def page():
        name = ui.input('Name')
        name.on('keydown.a', lambda: events.append('A'))
        await ui.context.client.connected()
        name.on('keydown.b', lambda: events.append('B'))
        ui.label('Ready')

    screen.open('/')
    screen.should_contain('Ready')
    screen.selenium.find_element(By.XPATH, '//*[@aria-label="Name"]').send_keys('ab')
    screen.wait_for(lambda: events == ['A', 'B'])
    assert 'Event listeners changed after initial definition. Re-rendering affected elements.' in screen.render_js_logs()
    screen.assert_py_logger('WARNING',
                            'Event listeners changed after initial definition. Re-rendering affected elements.')


def test_late_global_event_registration(screen: Screen):
    events = []

    @ui.page('/')
    def page():
        ui.html('<input id="raw">', sanitize=False)
        ui.button('Register', on_click=lambda: ui.on('some_event', lambda: events.append('fired')))

    screen.open('/')
    screen.selenium.execute_script('document.getElementById("raw").value = "kept"')
    screen.click('Register')
    screen.wait(0.5)
    assert screen.selenium.execute_script('return document.getElementById("raw").value') == 'kept', \
        'the page must not be re-rendered (see #6248)'
    screen.selenium.execute_script('emitEvent("some_event")')
    screen.wait_for(lambda: events == ['fired'])


def test_order_of_events_before_handshake(screen: Screen, monkeypatch: pytest.MonkeyPatch):
    texts = []
    typing_done = threading.Event()
    handle_handshake = Client.handle_handshake

    async def handle_handshake_after_typing(*args) -> None:
        await asyncio.to_thread(typing_done.wait, timeout=10.0)
        await handle_handshake(*args)
    monkeypatch.setattr(Client, 'handle_handshake', handle_handshake_after_typing)

    @ui.page('/')
    def page():
        ui.input('Text', on_change=lambda e: texts.append(e.value))

    screen.start_server()
    screen.selenium.get(screen.url)  # in contrast to `screen.open`, this doesn't wait for the connection
    element = screen.selenium.find_element(By.XPATH, '//*[@aria-label="Text"]')
    for letter in 'abcdefgh':
        element.send_keys(letter)
    assert not texts
    typing_done.set()
    screen.wait_for(lambda: len(texts) == 8)
    assert texts == ['a', 'ab', 'abc', 'abcd', 'abcde', 'abcdef', 'abcdefg', 'abcdefgh']
