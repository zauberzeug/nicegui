from typing import Literal

import pytest
from selenium.webdriver.common.keys import Keys

from nicegui import core, ui
from nicegui.testing import Screen


@pytest.mark.parametrize('transport', ['websocket', 'polling'])
def test_socketio_too_long(screen: Screen, transport: Literal['websocket', 'polling']):
    events: list[str] = []
    core.app.config.socket_io_js_transports = [transport]

    @ui.page('/')
    def page():
        textarea = ui.textarea(value='x' * (1_000_000 - 219), on_change=lambda: events.append('changed'))
        ui.button('Reset', on_click=lambda: textarea.set_value('reset'))

    screen.open('/')
    screen.type(Keys.TAB)
    for _ in range(5):
        screen.type('y')

    assert events == ['changed'] * 2, 'two more characters are ok'
    screen.click('Reset')  # must replace the text even though the server has not seen the latest changes
    screen.wait_for(lambda: screen.find_by_tag('textarea').get_attribute('value') == 'reset')

    assert len([log for log in screen.selenium.get_log('browser') if 'Payload size' in log['message']]) == 3
    screen.assert_py_logger('ERROR', 'Payload size 999901 exceeds the maximum allowed limit.')
    screen.assert_py_logger('ERROR', 'Payload size 999902 exceeds the maximum allowed limit.')
    screen.assert_py_logger('ERROR', 'Payload size 999903 exceeds the maximum allowed limit.')
