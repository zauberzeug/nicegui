from unittest.mock import patch

from nicegui import ui
from nicegui.elements.code import Code
from nicegui.testing import Screen, User


def test_code(screen: Screen):
    @ui.page('/')
    def page():
        ui.code('x = 42')

    screen.open('/')
    assert screen.find_by_class('n').text == 'x'
    assert screen.find_by_class('o').text == '='
    assert screen.find_by_class('mi').text == '42'


def test_embedded_code_fences(screen: Screen):
    content = '```python\nprint(42)\n```\n**After**'
    updated_content = content.replace('```', '````')

    @ui.page('/')
    def page():
        code = ui.code(content, language='markdown')
        ui.button('Update', on_click=lambda: code.set_content(updated_content))

    screen.open('/')
    assert screen.find_by_tag('code').text == content

    screen.click('Update')
    screen.wait_for(lambda: screen.find_by_tag('code').text == updated_content)


async def test_copy_button_ignores_a_wall_clock_jump(user: User) -> None:
    """The copy button reappears one second after scrolling, whatever the clock does.

    The delay is elapsed time, so a backwards correction of the wall clock (NTP step,
    sleep and resume) must not keep the button hidden.
    """
    holder: dict[str, Code] = {}

    @ui.page('/')
    def page():
        holder['code'] = Code('print(1)')

    await user.open('/')
    code = holder['code']
    with patch('nicegui.elements.code.time.monotonic', return_value=1000.0):
        code._handle_scroll()  # pylint: disable=protected-access
    with patch('nicegui.elements.code.time.monotonic', return_value=1002.0):
        code._update_copy_button()  # pylint: disable=protected-access
    assert code.copy_button.visible, 'two seconds after the scroll the button has to be back'
