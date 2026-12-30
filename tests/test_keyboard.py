from selenium.webdriver.common.keys import Keys

from nicegui import ui
from nicegui.testing import Screen


def test_keyboard(screen: Screen):
    @ui.page('/')
    def page():
        result = ui.label()
        ui.keyboard(on_key=lambda e: result.set_text(f'{e.key, e.action}'))

    screen.open('/')
    screen.wait(1.0)
    screen.type('t')
    screen.should_contain('t, KeyboardAction(keydown=False, keyup=True, repeat=False)')


def test_number_keys(screen: Screen):
    @ui.page('/')
    def page():
        ui.keyboard(on_key=lambda e: ui.label(f'{e.key.code} {e.key.name}: {e.key.number}'))

    screen.open('/')
    screen.wait(1.0)
    screen.type('4' + Keys.NUMPAD5 + Keys.ADD)
    screen.should_contain('Digit4 4: 4')
    screen.should_contain('Numpad5 5: 5')
    screen.should_contain('NumpadAdd +: None')

    # NumLock is off
    screen.selenium.execute_script('''
        document.dispatchEvent(new KeyboardEvent("keydown", {code: "Numpad4", key: "ArrowLeft", location: 3}));
    ''')
    screen.should_contain('Numpad4 ArrowLeft: None')
