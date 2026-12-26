import pytest
from selenium.webdriver.common.by import By

from nicegui import ui
from nicegui.testing import Screen, User


def test_date_input(screen: Screen):
    @ui.page('/')
    def page():
        date_input = ui.date_input('Date')
        ui.label().bind_text_from(date_input, 'value', lambda value: f'date: {value}')

    screen.open('/')
    screen.should_contain('Date')
    element = screen.selenium.find_element(By.XPATH, '//*[@aria-label="Date"]')
    element.send_keys('2025-01-01')
    screen.should_contain('date: 2025-01-01')

    screen.click('edit_calendar')
    screen.should_contain('Sat')
    screen.should_contain('Jan 1')


@pytest.mark.parametrize('range_input', [False, True])
async def test_date_conversion(user: User, range_input: bool):
    date_input: ui.date_input

    @ui.page('/')
    def page():
        nonlocal date_input
        date_input = ui.date_input('Date', range_input=range_input)

    await user.open('/')
    await user.should_see('Date')
    await user.should_not_see(ui.date)
    user.find('edit_calendar').click()
    await user.should_see(ui.date)

    pairs: list[tuple[str, str | dict[str, str]]] = [
        ('2025-01-01', '2025-01-01'),
        ('foo', 'foo'),
        ('', ''),
    ]
    if range_input:
        pairs.append(('2025-01-01 - 2025-01-02', {'from': '2025-01-01', 'to': '2025-01-02'}))

    for input_value, picker_value in pairs:
        date_input.value = input_value
        assert date_input.picker.value == picker_value

        date_input.picker.value = picker_value
        assert date_input.value == input_value

    date_input.picker.value = None
    assert date_input.value == ''


def test_show_value_replaced_by_change_handler_after_blur(screen: Screen):
    @ui.page('/')
    def page():
        ui.date_input('Text', on_change=lambda e: e.sender.set_value(e.value.replace('/', '-')))
        ui.input('Other')

    screen.open('/')
    element = screen.selenium.find_element(By.XPATH, '//*[@aria-label="Text"]')
    element.send_keys('2026/12/26')
    screen.wait(0.5)
    assert element.get_attribute('value') == '2026/12/26'  # while typing, the client keeps what was typed

    screen.selenium.find_element(By.XPATH, '//*[@aria-label="Other"]').click()
    screen.wait_for(lambda: element.get_attribute('value') == '2026-12-26')
