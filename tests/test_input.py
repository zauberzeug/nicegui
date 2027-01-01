import asyncio
from collections.abc import Awaitable
from typing import Any, Literal

import pytest
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys

from nicegui import ui
from nicegui.elements.mixins.value_element import ValueElement
from nicegui.testing import Screen, User


def test_input(screen: Screen):
    @ui.page('/')
    def page():
        ui.input('Your name', value='John Doe')

    screen.open('/')
    screen.should_contain('Your name')
    element = screen.selenium.find_element(By.XPATH, '//*[@aria-label="Your name"]')
    assert element.get_attribute('type') == 'text'
    assert element.get_attribute('value') == 'John Doe'

    element.send_keys(' Jr.')
    assert element.get_attribute('value') == 'John Doe Jr.'


def test_password(screen: Screen):
    @ui.page('/')
    def page():
        ui.input('Your password', value='123456', password=True)

    screen.open('/')
    screen.should_contain('Your password')

    element = screen.selenium.find_element(By.XPATH, '//*[@aria-label="Your password"]')
    assert element.get_attribute('type') == 'password'
    assert element.get_attribute('value') == '123456'

    element.send_keys('789')
    screen.wait_for(lambda: element.get_attribute('value') == '123456789')


def test_toggle_button(screen: Screen):
    @ui.page('/')
    def page():
        ui.input('Your password', value='123456', password=True, password_toggle_button=True)

    screen.open('/')
    screen.should_contain('Your password')
    screen.should_contain('visibility_off')

    element = screen.selenium.find_element(By.XPATH, '//*[@aria-label="Your password"]')
    assert element.get_attribute('type') == 'password'
    assert element.get_attribute('value') == '123456'

    screen.click('visibility_off')
    screen.wait_for(lambda: element.get_attribute('type') == 'text')

    screen.click('visibility')
    screen.wait_for(lambda: element.get_attribute('type') == 'password')


@pytest.mark.parametrize('method', ['dict', 'sync', 'async', 'mixed_dict'])
def test_input_validation(method: Literal['dict', 'sync', 'async', 'mixed_dict'], screen: Screen):
    input_: ui.input

    @ui.page('/')
    def page():
        nonlocal input_
        if method == 'sync':
            input_ = ui.input('Name',
                              validation=lambda x: 'Short' if len(x) < 3 else 'Still short' if len(x) < 5 else None)
        elif method == 'dict':
            input_ = ui.input('Name',
                              validation={'Short': lambda x: len(x) >= 3, 'Still short': lambda x: len(x) >= 5})
        elif method == 'async':
            async def validate(x: str) -> str | None:
                await asyncio.sleep(0.1)
                return 'Short' if len(x) < 3 else 'Still short' if len(x) < 5 else None
            input_ = ui.input('Name', validation=validate)
        else:
            async def is_long_enough(x: str) -> bool:
                await asyncio.sleep(0.1)
                return len(x) >= 3
            input_ = ui.input('Name', validation={'Short': is_long_enough, 'Still short': lambda x: len(x) >= 5})

    def assert_validation(expected: bool):
        if method in {'async', 'mixed_dict'}:
            with pytest.raises(NotImplementedError):
                input_.validate()
            assert input_.validate(return_result=False)
        else:
            assert input_.validate() == expected

    screen.open('/')
    screen.should_contain('Name')

    element = screen.selenium.find_element(By.XPATH, '//*[@aria-label="Name"]')
    element.send_keys('Jo')
    screen.should_contain('Short')
    assert input_.error == 'Short'
    assert_validation(False)

    element.send_keys('hn')
    screen.should_contain('Still short')
    assert input_.error == 'Still short'
    assert_validation(False)

    element.send_keys(' Doe')
    screen.should_not_contain('Short')
    screen.should_not_contain('Still short')
    assert input_.error is None
    assert_validation(True)


def test_validation_with_lagging_value_change_events(screen: Screen):
    @ui.page('/')
    def page():
        name = ui.input('Name', validation=lambda v: f'Still {10 - len(v)} characters missing' if len(v) < 10 else None)
        for listener in name._event_listeners.values():  # pylint: disable=protected-access
            if listener.type == 'update:value':
                listener.throttle = 1.0  # let change events lag behind the typing like on a slow connection (#5185)

    screen.open('/')
    element = screen.selenium.find_element(By.XPATH, '//*[@aria-label="Name"]')
    element.send_keys('123')  # the throttled listener sends "1" immediately
    screen.wait(0.5)  # let the validation error for "1" reach the client
    element.send_keys('45678')  # keep typing after the error message arrived
    screen.should_contain('Still 2 characters missing')
    assert element.get_attribute('value') == '12345678'


@pytest.mark.parametrize('form', ['function', 'dict'])
@pytest.mark.parametrize('method', ['async', 'sync', 'dict', 'none'])
async def test_outdated_async_validation(method: Literal['async', 'sync', 'dict', 'none'],
                                         form: Literal['function', 'dict'],
                                         user: User):
    started = asyncio.Event()
    release = asyncio.Event()

    async def validate(value: str) -> str | None:
        if value == 'a':
            started.set()
            await release.wait()
            ui.notify('Old validation finished')
            return 'Old value is invalid'
        return None

    async def check(value: str) -> bool:
        return await validate(value) is None

    @ui.page('/')
    def page():
        field = ui.input('Name', validation=validate if form == 'function' else {'Old value is invalid': check})

        def supersede():
            if method == 'async':
                field.set_value('ab')
            elif method == 'sync':
                field.validation = lambda _: None
            elif method == 'dict':
                field.validation = {'Required': bool}
            else:
                field.validation = None

        ui.button('Supersede', on_click=supersede)

    await user.open('/')
    user.find('Name').type('a')
    await asyncio.wait_for(started.wait(), 2)
    user.find('Supersede').click()
    release.set()
    await user.should_see('Old validation finished')
    await user.should_not_see('Old value is invalid')


async def test_ui_on_exception_from_async_validation(user: User, caplog: pytest.LogCaptureFixture):
    seen: list[Exception] = []

    async def check(_value):
        raise RuntimeError('boom')

    @ui.page('/')
    def page():
        ui.on_exception(seen.append)
        field = ui.input('field', validation=check)
        ui.button('validate', on_click=lambda: field.validate(return_result=False))

    await user.open('/')
    user.find('validate').click()
    await asyncio.sleep(0.1)
    assert len(seen) == 1 and 'boom' in str(seen[0])
    assert len(caplog.records) == 1 and 'boom' in caplog.records[0].message
    caplog.records.pop(0)


async def test_validate_with_return_result_rejects_async_checks(user: User):
    async def is_valid(value: str) -> Any:
        return True

    def wrapped(value: str) -> Awaitable[Any]:  # a plain function that only reveals the awaitable at runtime
        return is_valid(value)

    field: ui.input

    @ui.page('/')
    def page():
        nonlocal field
        field = ui.input('Name', validation=wrapped)

    await user.open('/')
    with pytest.raises(NotImplementedError):
        field.validate()

    field.validation = {'Required': bool, 'Invalid': wrapped}
    assert field.validate() is False, 'a failing sync check should win before the async check is reached'
    field.value = 'x'
    with pytest.raises(NotImplementedError):
        field.validate()


def test_input_with_multi_word_error_message(screen: Screen):
    @ui.page('/')
    def page():
        input_ = ui.input(label='some input')
        ui.button('set error', on_click=lambda: input_.props('error error-message="Some multi word error message"'))

    screen.open('/')
    screen.should_not_contain('Some multi word error message')

    screen.click('set error')
    screen.should_contain('Some multi word error message')


def test_setting_error_without_validation(screen: Screen):
    @ui.page('/')
    def page():
        ui.input('Name').error = 'Something is wrong'

    screen.open('/')
    screen.should_contain('Something is wrong')


def test_validate_after_removing_error_prop(screen: Screen):
    @ui.page('/')
    def page():
        input_ = ui.input('Name', value='valid', validation=lambda v: None if v else 'required')
        ui.button('Reset', on_click=lambda: (input_.props(remove='error error-message').validate(), ui.label('done')))

    screen.open('/')
    screen.click('Reset')
    screen.should_contain('done')


def test_autocompletion(screen: Screen):
    input_: ui.input

    @ui.page('/')
    def page():
        nonlocal input_
        input_ = ui.input('Input', autocomplete=['foo', 'bar', 'baz'])

    screen.open('/')
    element = screen.selenium.find_element(By.XPATH, '//*[@aria-label="Input"]')
    element.send_keys('f')
    screen.should_contain('oo')

    element.send_keys('l')
    screen.should_not_contain('oo')

    element.send_keys(Keys.BACKSPACE)
    screen.should_contain('oo')

    element.send_keys(Keys.TAB)
    screen.wait_for(lambda: element.get_attribute('value') == 'foo')
    screen.wait_for(lambda: input_.value == 'foo')

    element.send_keys(Keys.BACKSPACE)
    element.send_keys(Keys.BACKSPACE)
    element.send_keys('x')
    element.send_keys(Keys.TAB)
    screen.wait_for(lambda: element.get_attribute('value') == 'fx')
    screen.wait_for(lambda: input_.value == 'fx')

    input_.set_autocomplete(['once', 'twice'])
    screen.wait(0.2)
    element.send_keys(Keys.BACKSPACE)
    element.send_keys(Keys.BACKSPACE)
    element.send_keys('o')
    screen.should_contain('nce')

    input_.set_autocomplete(None)  # removing the list used to raise a TypeError in the shadowText computed (#6161)
    screen.should_not_contain('nce')


def test_autocompletion_on_ipad(screen: Screen):
    @ui.page('/')
    def page():
        ui.input('Input', autocomplete=['foo', 'bar', 'baz'])

    # Safari on iPad pretends to be a Mac, only touch support gives it away
    user_agent = 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/26.0 Safari/605.1.15'
    try:
        screen.selenium.execute_cdp_cmd('Emulation.setUserAgentOverride', {'userAgent': user_agent})
        screen.selenium.execute_cdp_cmd('Emulation.setTouchEmulationEnabled', {'enabled': True, 'maxTouchPoints': 5})
        screen.open('/')
        assert len(screen.find_all_by_tag('option')) == 3
    finally:
        screen.selenium.execute_cdp_cmd('Emulation.setUserAgentOverride', {'userAgent': ''})
        screen.selenium.execute_cdp_cmd('Emulation.setTouchEmulationEnabled', {'enabled': False})


@pytest.mark.parametrize('kind, value', [
    (ui.input, 'foo'),
    (ui.textarea, 'foo'),
    (ui.date_input, '2025-01-01'),
    (ui.time_input, '12:00'),
    (ui.color_input, '#ff0000'),
])
def test_clearable_input(screen: Screen, kind: type[ValueElement[str]], value: str):
    @ui.page('/')
    def page():
        element = kind(value=value).props('clearable')
        ui.label().bind_text_from(element, 'value', lambda value: f'value: {value!r}')

    screen.open('/')
    screen.should_contain(f'value: {value!r}')
    screen.click('cancel')
    screen.should_contain("value: ''")


def test_validation_after_clearing_input(screen: Screen):
    @ui.page('/')
    def page():
        ui.input(value='abc', validation={'Too short': lambda value: len(value) > 5}).props('clearable')

    screen.open('/')
    screen.should_not_contain('Too short')
    screen.click('cancel')
    screen.should_contain('Too short')


def test_update_input(screen: Screen):
    input_: ui.input

    @ui.page('/')
    def page():
        nonlocal input_
        input_ = ui.input('Name', value='Pete')

    screen.open('/')
    element = screen.selenium.find_element(By.XPATH, '//*[@aria-label="Name"]')
    assert element.get_attribute('value') == 'Pete'

    element.send_keys('r')
    assert element.get_attribute('value') == 'Peter'
    screen.wait_for(lambda: input_.value == 'Peter')

    input_.value = 'Pete'
    screen.wait_for(lambda: element.get_attribute('value') == 'Pete')


def test_setting_value_via_props_overrides_user_input(screen: Screen):
    @ui.page('/')
    def page():
        input_ = ui.input('Name')
        ui.button('Force', on_click=lambda: input_.props('value=RAW'))

    screen.open('/')
    element = screen.selenium.find_element(By.XPATH, '//*[@aria-label="Name"]')
    element.send_keys('typed')

    screen.click('Force')
    screen.wait_for(lambda: element.get_attribute('value') == 'RAW')


def test_keep_value_set_in_change_handler(screen: Screen):
    @ui.page('/')
    def page():
        text = ui.input('Text', on_change=lambda e: e.sender.set_value(e.value.upper()))
        ui.button('Update', on_click=lambda: text.props('hint=updated'))

    screen.open('/')
    element = screen.selenium.find_element(By.XPATH, '//*[@aria-label="Text"]')
    element.send_keys('ab')
    screen.click('Update')
    screen.should_contain('updated')
    assert element.get_attribute('value') == 'AB'


@pytest.mark.usefixtures('slow_updates')
def test_typing_while_server_changes_value(screen: Screen):
    @ui.page('/')
    def page():
        text = ui.input('Text', value='A', on_change=lambda e: e.sender.props(f'hint="server has {e.value}"'))
        ui.button('Reset', on_click=lambda: text.set_value('X'))
        ui.button('Add listener', on_click=lambda: text.on('keydown.f9', lambda: None))

    def shown_text() -> str | None:
        return screen.selenium.find_element(By.XPATH, '//*[@aria-label="Text"]').get_attribute('value')

    screen.open('/')
    screen.click('Reset')
    screen.selenium.find_element(By.XPATH, '//*[@aria-label="Text"]').send_keys('BC')  # "X" is on its way (#6603)
    screen.wait(2.5)  # for all updates to arrive
    screen.should_contain('server has X')
    assert shown_text() == 'X'

    screen.selenium.find_element(By.XPATH, '//*[@aria-label="Text"]').send_keys('YZ')
    screen.should_contain('server has XYZ')
    assert shown_text() == 'XYZ'

    screen.click('Add listener')  # makes the client remount the input
    screen.selenium.find_element(By.XPATH, '//*[@aria-label="Text"]').send_keys('!')
    screen.wait(2.5)  # for all updates to arrive
    screen.should_contain('server has XYZ!')
    assert shown_text() == 'XYZ!'


@pytest.mark.usefixtures('slow_updates')
def test_typing_while_disabling(screen: Screen):
    @ui.page('/')
    def page():
        text = ui.input('Text', value='A')
        ui.button('Disable', on_click=text.disable)

    screen.open('/')
    element = screen.selenium.find_element(By.XPATH, '//*[@aria-label="Text"]')
    screen.click('Disable')
    element.send_keys('BC')  # ignored by the server, which has already disabled the input
    screen.wait_for(lambda: element.get_attribute('value') == 'A')


def test_clearing_textarea_on_enter(screen: Screen):
    @ui.page('/')
    def page():
        def send() -> None:
            ui.label(f'sent: {text.value}')
            text.value = ''

        text = ui.textarea('Text').on('keydown.enter', send)

    screen.open('/')
    element = screen.selenium.find_element(By.XPATH, '//*[@aria-label="Text"]')
    for word in ['Hello', 'world']:
        element.send_keys(word + Keys.ENTER)  # the browser adds the line break after the server got the key event
        screen.should_contain(f'sent: {word}')
        screen.wait_for(lambda: element.get_attribute('value') == '')


def test_switching_focus(screen: Screen):
    @ui.page('/')
    def page():
        input1 = ui.input()
        input2 = ui.input()
        ui.button('focus 1', on_click=lambda: input1.run_method('focus'))
        ui.button('focus 2', on_click=lambda: input2.run_method('focus'))

    screen.open('/')
    elements = screen.selenium.find_elements(By.XPATH, '//input')
    assert len(elements) == 2
    screen.click('focus 1')
    screen.wait_for(lambda: elements[0] == screen.selenium.switch_to.active_element)
    screen.click('focus 2')
    screen.wait_for(lambda: elements[1] == screen.selenium.switch_to.active_element)


def test_prefix_and_suffix(screen: Screen):
    @ui.page('/')
    def page():
        n = ui.input(prefix='MyPrefix', suffix='MySuffix')

        def change_prefix_suffix():
            n.prefix = 'NewPrefix'
            n.suffix = 'NewSuffix'

        ui.button('Change', on_click=change_prefix_suffix)

    screen.open('/')
    screen.should_contain('MyPrefix')
    screen.should_contain('MySuffix')

    screen.click('Change')
    screen.should_contain('NewPrefix')
    screen.should_contain('NewSuffix')
