from collections.abc import Callable

import pytest
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys

from nicegui import ui
from nicegui.testing import Screen, User


def test_number_input(screen: Screen):
    @ui.page('/')
    def page():
        ui.number('Number', value=42)
        ui.button('Button')

    screen.open('/')
    screen.should_contain_input('42')
    element = screen.selenium.find_element(By.XPATH, '//*[@aria-label="Number"]')
    element.send_keys('00')
    screen.click('Button')
    screen.should_contain_input('4200')


def test_apply_format_on_blur(screen: Screen):
    @ui.page('/')
    def page():
        number = ui.number('Number', format='%.4f', value=3.14159)
        ui.label().bind_text_from(number, 'value', lambda value: f'value: {value}')
        ui.button('Button')

    screen.open('/')
    screen.should_contain_input('3.1416')
    screen.should_contain('value: 3.14159')

    element = screen.selenium.find_element(By.XPATH, '//*[@aria-label="Number"]')
    element.send_keys('789')
    screen.click('Button')
    screen.should_contain_input('3.1417')
    screen.should_contain('value: 3.1416789')  # the format affects the display only

    element.click()
    element.send_keys(Keys.BACKSPACE * 10 + '2')
    screen.click('Button')
    screen.should_contain_input('2.0000')
    screen.should_contain('value: 2.0')


def test_max_value(screen: Screen):
    @ui.page('/')
    def page():
        ui.number('Number', min=0, max=10, value=5)
        ui.button('Button')

    screen.open('/')
    screen.should_contain_input('5')

    element = screen.selenium.find_element(By.XPATH, '//*[@aria-label="Number"]')
    element.send_keys('6')
    screen.click('Button')
    screen.should_contain_input('10')


async def test_raising_the_minimum_keeps_the_value_above_it(user: User):
    number: ui.number

    @ui.page('/')
    def page():
        nonlocal number
        number = ui.number('Number', min=0, precision=0, value=0)

    await user.open('/')
    number.min = 0.5
    assert number.value == 1
    assert number.out_of_limits is False


def test_clearable_number(screen: Screen):
    @ui.page('/')
    def page():
        number = ui.number(value=42).props('clearable')
        ui.label().bind_text_from(number, 'value', lambda value: f'value: {value}')

    screen.open('/')
    screen.should_contain('value: 42')
    screen.click('cancel')
    screen.should_contain('value: None')
    screen.click('value: None')  # lose focus
    screen.wait(0.5)
    screen.should_contain('value: None')


def test_out_of_limits(screen: Screen):
    number: ui.number

    @ui.page('/')
    def page():
        nonlocal number
        number = ui.number('Number', min=0, max=10, value=5)
        ui.label().bind_text_from(number, 'out_of_limits', lambda value: f'out_of_limits: {value}')

    screen.open('/')
    screen.should_contain('out_of_limits: False')

    number.value = 11
    screen.should_contain('out_of_limits: True')

    number.max = 15
    screen.should_contain('out_of_limits: False')


async def test_value_and_limits_from_props(user: User):
    class Number(ui.number, default_props='model-value=15'):
        pass

    number: Number

    @ui.page('/')
    def page():
        nonlocal number
        number = Number().props('min=0 max=10')

    await user.open('/')
    assert number.value == 15
    assert number.out_of_limits

    number.sanitize()
    assert number.value == 10
    assert not number.out_of_limits


async def test_out_of_limits_without_value(user: User):
    number: ui.number

    @ui.page('/')
    def page():
        nonlocal number
        number = ui.number('Number', min=0, max=10)

    await user.open('/')
    assert number.value is None
    assert number.out_of_limits is False


@pytest.mark.parametrize('precision', [None, 1, -1])
def test_rounding(precision: int, screen: Screen):
    @ui.page('/')
    def page():
        number = ui.number('Number', value=12, precision=precision)
        ui.label().bind_text_from(number, 'value', lambda value: f'number=_{value}_')

    screen.open('/')
    screen.should_contain('number=_12_')

    element = screen.selenium.find_element(By.XPATH, '//*[@aria-label="Number"]')
    element.send_keys('.345')
    screen.click('number=')  # blur the number input
    if precision is None:
        screen.should_contain('number=_12.345_')
    elif precision == 1:
        screen.should_contain('number=_12.3_')
    elif precision == -1:
        screen.should_contain('number=_10.0_')


def test_int_float_conversion_on_error1(screen: Screen):
    @ui.page('/')
    def page():
        ui.number('Number', validation={'Error': lambda value: value == 1}, value=1)

    screen.open('/')
    element = screen.selenium.find_element(By.XPATH, '//*[@aria-label="Number"]')
    element.send_keys('2')
    screen.should_contain('Error')
    assert element.get_attribute('value') == '12'


def test_int_float_conversion_on_error2(screen: Screen):
    @ui.page('/')
    def page():
        ui.number('Number', validation={'Error': lambda value: value == 1.02}, value=1.02)

    screen.open('/')
    element = screen.selenium.find_element(By.XPATH, '//*[@aria-label="Number"]')
    element.send_keys(Keys.BACKSPACE)
    screen.should_contain('Error')
    assert element.get_attribute('value') == '1.0'


def test_keep_typed_text_while_validation_changes(screen: Screen):
    @ui.page('/')
    def page():
        ui.number('Number', format='%.2f', validation={'Error': lambda value: value is None or value > 3})

    screen.open('/')
    element = screen.selenium.find_element(By.XPATH, '//*[@aria-label="Number"]')
    element.send_keys('2')
    screen.should_contain('Error')
    element.send_keys('5')
    screen.should_not_contain('Error')
    assert element.get_attribute('value') == '25'


@pytest.mark.usefixtures('slow_updates')
@pytest.mark.parametrize('change', [lambda number: number.props('hint=Hint'), lambda number: setattr(number, 'max', 100)])
def test_typing_while_other_props_change(screen: Screen, change: Callable):
    @ui.page('/')
    def page():
        number = ui.number('Number', value=1.5, max=10).on('keydown.f9', lambda e: change(e.sender))
        ui.label().bind_text_from(number, 'value', lambda v: f'value = {v}')

    screen.open('/')
    element = screen.selenium.find_element(By.XPATH, '//*[@aria-label="Number"]')
    element.send_keys(Keys.BACKSPACE + '0')
    screen.should_contain('value = 1.0')
    element.send_keys(Keys.F9)
    element.send_keys('5')  # the changed props are still on their way
    screen.wait(2.5)  # for all updates to arrive
    screen.should_contain('value = 1.05')
    assert element.get_attribute('value') == '1.05'


def test_changing_limits(screen: Screen):
    @ui.page('/')
    def page():
        number = ui.number('Number', max=0, value=0)
        ui.button('Raise max', on_click=lambda: setattr(number, 'max', 1))
        ui.button('Step up', on_click=lambda: ui.run_javascript(f'getHtmlElement({number.id}).stepUp()'))

    screen.open('/')
    screen.should_contain_input('0')

    screen.click('Step up')
    screen.should_contain_input('0')

    screen.click('Raise max')
    screen.should_contain_input('0')

    screen.click('Step up')
    screen.should_contain_input('1')


def test_none_values(screen: Screen):
    @ui.page('/')
    def page():
        n = ui.number('Number', on_change=lambda e: ui.label(f'event: {e.value}'))
        ui.label().bind_text_from(n, 'value', lambda value: f'model: {value}')

    screen.open('/')
    element = screen.selenium.find_element(By.XPATH, '//*[@aria-label="Number"]')
    element.send_keys('0')
    screen.should_contain_input('0')
    screen.should_contain('model: 0')
    screen.should_contain('event: 0')

    element.send_keys(Keys.BACKSPACE)
    screen.should_contain_input('')
    screen.should_contain('model: None')
    screen.should_contain('event: None')

    element.send_keys('1')
    screen.should_contain_input('1')
    screen.should_contain('model: 1')
    screen.should_contain('event: 1')


@pytest.mark.parametrize('format_', [None, '%.2f', '%d'])
@pytest.mark.parametrize('value, out_of_limits, sanitized', [
    (float('nan'), False, float('nan')),
    (float('inf'), True, 10),
    (float('-inf'), False, float('-inf')),
])
async def test_non_finite_values(user: User, format_: str | None, value: float, out_of_limits: bool, sanitized: float):
    number: ui.number

    @ui.page('/')
    def page():
        nonlocal number
        number = ui.number(value=1, max=10, format=format_)

    await user.open('/')

    number.value = value
    assert number.value == pytest.approx(value, nan_ok=True)
    assert number.out_of_limits is out_of_limits
    number.sanitize()
    assert number.value == pytest.approx(sanitized, nan_ok=True)

    number.value = 7
    assert number.value == 7


def test_prefix_and_suffix(screen: Screen):
    @ui.page('/')
    def page():
        n = ui.number(prefix='MyPrefix', suffix='MySuffix')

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


async def test_format_does_not_round_the_value_below_the_minimum(user: User):
    number: ui.number

    @ui.page('/')
    def page():
        nonlocal number
        number = ui.number('Number', value=0.5, min=0.4, format='%.0f')

    await user.open('/')
    number.sanitize()
    assert number.value == 0.5
    assert number.out_of_limits is False

    number.min = 0.45
    assert number.value == 0.5
    assert number.out_of_limits is False


def test_changing_format(screen: Screen):
    @ui.page('/')
    def page():
        number = ui.number('Number', value=3.14159, format='%.2f')
        ui.button('Four decimals', on_click=lambda: setattr(number, 'format', '%.4f'))
        ui.button('No format', on_click=lambda: setattr(number, 'format', None))

    screen.open('/')
    screen.should_contain_input('3.14')

    element = screen.selenium.find_element(By.XPATH, '//*[@aria-label="Number"]')
    element.send_keys(Keys.BACKSPACE * 10 + '3.1')
    screen.click('Four decimals')
    screen.should_contain_input('3.1000')

    screen.click('No format')
    screen.should_contain_input('3.1')
