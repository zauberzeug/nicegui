from unittest.mock import call, patch

import pytest

from nicegui import ui
from nicegui.testing import Screen


@pytest.mark.parametrize('require_escape_hold', [True, False])
def test_fullscreen_creation(screen: Screen, require_escape_hold: bool):
    @ui.page('/')
    def page():
        fullscreen = ui.fullscreen(require_escape_hold=require_escape_hold)
        assert not fullscreen.value
        assert fullscreen.require_escape_hold == require_escape_hold

    screen.open('/')


def test_fullscreen_methods(screen: Screen):
    values = []
    fullscreen: ui.fullscreen

    @ui.page('/')
    def page():
        nonlocal fullscreen
        fullscreen = ui.fullscreen(on_value_change=lambda e: values.append(e.value))

    screen.open('/')

    with patch.object(fullscreen, 'run_method') as mock_run:
        fullscreen.enter()
        mock_run.assert_called_once_with('enter')
        mock_run.reset_mock()

        fullscreen.exit()
        mock_run.assert_called_once_with('exit')
        mock_run.reset_mock()

        fullscreen.toggle()
        mock_run.assert_called_once_with('enter')
        mock_run.reset_mock()

        fullscreen.value = False
        mock_run.assert_called_once_with('exit')
        mock_run.reset_mock()

        fullscreen.value = True
        mock_run.assert_called_once_with('enter')
        mock_run.reset_mock()

    assert values == [True, False, True, False, True]


def test_fullscreen_button_click(screen: Screen):
    values = []
    fullscreen: ui.fullscreen

    @ui.page('/')
    def page():
        nonlocal fullscreen
        fullscreen = ui.fullscreen(on_value_change=lambda e: values.append(e.value))
        ui.button('Enter Fullscreen', on_click=fullscreen.enter)
        ui.button('Exit Fullscreen', on_click=fullscreen.exit)
        ui.button('Enter and Exit', on_click=lambda: (fullscreen.enter(), fullscreen.exit()))

    screen.open('/')
    screen.click('Enter Fullscreen')
    screen.wait_for(lambda: values == [True])
    screen.wait_for_js('Boolean(document.fullscreenElement)', True)

    screen.click('Exit Fullscreen')
    screen.wait_for(lambda: values == [True, False])
    screen.wait_for_js('Boolean(document.fullscreenElement)', False)

    with patch.object(fullscreen, 'run_method', wraps=fullscreen.run_method) as mock_run:
        screen.click('Enter and Exit')  # exiting waits for the pending request
        screen.wait_for(lambda: values == [True, False, True, False, True, False])
        screen.wait_for_js('Boolean(document.fullscreenElement)', False)
        assert mock_run.mock_calls == [call('enter'), call('exit')], 'client reports are not sent back'


def test_value_is_reset_if_browser_refuses(screen: Screen):
    values = []

    @ui.page('/')
    def page():
        fullscreen = ui.fullscreen(on_value_change=lambda e: values.append(e.value))
        ui.timer(0.1, fullscreen.enter, once=True)  # not triggered by the user, so the browser refuses

    screen.open('/')
    screen.wait_for(lambda: values == [True, False])
    screen.allowed_js_errors.append('requestFullscreen')
