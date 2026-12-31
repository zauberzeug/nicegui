from selenium.webdriver.common.keys import Keys

from nicegui import ui
from nicegui.testing import Screen


def test_keyboard(screen: Screen):
    @ui.page('/')
    def page():
        ui.keyboard(on_key=lambda e: ui.label(f'{e.key}, {e.action}'))
        ui.keyboard(on_key=lambda e: ui.label(f'{e.key.code} {e.key}: {e.key.number}, {e.key.is_cursorkey}'))

    screen.open('/')
    screen.wait(1.0)
    screen.type('t')
    screen.should_contain('t, KeyboardAction(keydown=False, keyup=True, repeat=False)')

    screen.type('4' + Keys.NUMPAD5 + Keys.ADD + Keys.ARROW_LEFT)
    screen.should_contain('Digit4 4: 4, False')
    screen.should_contain('Numpad5 5: 5, False')
    screen.should_contain('NumpadAdd +: None, False')
    screen.should_contain('ArrowLeft ArrowLeft: None, True')

    # NumLock is off
    screen.selenium.execute_script('''
        document.dispatchEvent(new KeyboardEvent("keydown", {code: "Numpad4", key: "ArrowLeft", location: 3}));
    ''')
    screen.should_contain('Numpad4 ArrowLeft: None, True')
