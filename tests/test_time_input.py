from selenium.webdriver.common.by import By

from nicegui import ui
from nicegui.testing import Screen, User


def test_time_input(screen: Screen):
    @ui.page('/')
    def page():
        time_input = ui.time_input('Time')
        ui.label().bind_text_from(time_input, 'value', lambda value: f'time: {value}')

    screen.open('/')
    screen.should_contain('Time')
    element = screen.selenium.find_element(By.XPATH, '//*[@aria-label="Time"]')
    element.send_keys('12:00')
    screen.should_contain('time: 12:00')

    screen.click('schedule')
    screen.should_contain('AM')
    screen.should_contain('PM')


async def test_deselecting_time(user: User):
    time_input: ui.time_input

    @ui.page('/')
    def page():
        nonlocal time_input
        time_input = ui.time_input('Time', value='12:00')

    await user.open('/')
    time_input.picker.value = None
    assert time_input.value == ''


def test_show_value_replaced_by_change_handler_after_blur(screen: Screen):
    @ui.page('/')
    def page():
        ui.time_input('Text', on_change=lambda e: e.sender.set_value(e.value.zfill(5)))
        ui.input('Other')

    screen.open('/')
    element = screen.selenium.find_element(By.XPATH, '//*[@aria-label="Text"]')
    element.send_keys('9:30')
    screen.wait(0.5)
    assert element.get_attribute('value') == '9:30'  # while typing, the client keeps what was typed

    screen.selenium.find_element(By.XPATH, '//*[@aria-label="Other"]').click()
    screen.wait_for(lambda: element.get_attribute('value') == '09:30')
