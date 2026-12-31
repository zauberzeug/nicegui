import pytest
from selenium.webdriver.common.keys import Keys

from nicegui import ui
from nicegui.testing import Screen, User


def test_entering_color(screen: Screen):
    @ui.page('/')
    def page():
        ui.color_input(label='Color', on_change=lambda e: ui.label(f'content: {e.value}'), preview=True)

    screen.open('/')
    screen.type(Keys.TAB)
    screen.type('#001100')
    screen.should_contain('content: #001100')
    button = screen.find_by_class('q-btn')
    assert button.value_of_css_property('background-color') == 'rgba(0, 17, 0, 1)'


async def test_empty_value_with_preview(user: User):
    @ui.page('/')
    def page():
        color_input = ui.color_input(value='', preview=True)
        ui.label('background: ' + color_input.button.style.get('background-color', ''))

    await user.open('/')
    await user.should_see('background: transparent')


async def test_preview_with_replaced_append_slot(user: User, caplog: pytest.LogCaptureFixture):
    @ui.page('/')
    def page():
        color_input = ui.color_input(label='Color', on_change=lambda e: ui.label(f'content: {e.value}'), preview=True)
        with color_input.add_slot('append'):
            ui.label('Custom')

    await user.open('/')
    await user.should_see('Custom')
    user.find('Color').type('#001100')
    await user.should_see('content: #001100')
    assert not [record for record in caplog.records if 'still being used' in record.message]


async def test_opening_color_picker(user: User):
    @ui.page('/')
    def page():
        ui.color_input(label='Color')

    await user.open('/')
    user.find('Color').click()  # in the browser only the button opens the picker
    await user.should_not_see(ui.color_picker)
    user.find('colorize').click()
    await user.should_see(ui.color_picker)


def test_picking_color(screen: Screen):
    output: ui.label

    @ui.page('/')
    def page():
        nonlocal output
        ui.color_input(label='Color', on_change=lambda e: output.set_text(e.value))
        output = ui.label()

    screen.open('/')
    screen.click('colorize')
    screen.click_at_position(screen.find('HEX'), x=0, y=60)
    content = screen.find_by_class('q-color-picker__header-content')
    assert content.value_of_css_property('background-color') in {'rgba(245, 186, 186, 1)', 'rgba(245, 184, 184, 1)'}
    screen.wait_for(lambda: output.text in {'#f5baba', '#f5b8b8'})

    screen.type(Keys.ESCAPE)
    screen.should_not_contain('HEX')

    screen.click('colorize')
    content = screen.find_by_class('q-color-picker__header-content')
    assert content.value_of_css_property('background-color') in {'rgba(245, 186, 186, 1)', 'rgba(245, 184, 184, 1)'}
    assert output.text in {'#f5baba', '#f5b8b8'}
