import pytest
from selenium.webdriver import ActionChains

from nicegui import ui
from nicegui.testing import Screen, User


def test_with_strings(screen: Screen):
    @ui.page('/')
    def page():
        with ui.tabs() as tabs:
            ui.tab('One')
            ui.tab('Two')

        with ui.tab_panels(tabs, value='One'):
            with ui.tab_panel('One'):
                ui.label('First tab')
            with ui.tab_panel('Two'):
                ui.label('Second tab')

    screen.open('/')
    screen.should_contain('First tab')
    screen.click('Two')
    screen.should_contain('Second tab')


def test_with_tab_objects(screen: Screen):
    tab_events = []
    tab_panel_events = []

    @ui.page('/')
    def page():
        with ui.tabs(on_change=lambda e: tab_events.append(e.value)) as tabs:
            tab1 = ui.tab('One')
            tab2 = ui.tab('Two')

        with ui.tab_panels(tabs, value=tab2, on_change=lambda e: tab_panel_events.append(e.value)) as tab_panels:
            with ui.tab_panel(tab1):
                ui.label('First tab')
            with ui.tab_panel(tab2):
                ui.label('Second tab')

        ui.button('Switch to Two', on_click=lambda: tab_panels.set_value(tab2))

    screen.open('/')
    screen.should_contain('One')
    screen.should_contain('Two')
    screen.should_contain('Second tab')
    assert tab_events == ['Two']
    assert tab_panel_events == []

    screen.click('One')
    screen.should_contain('First tab')
    screen.wait_for(lambda: tab_events == ['Two', 'One'])
    screen.wait_for(lambda: tab_panel_events == ['One'])

    screen.click('Switch to Two')
    screen.should_contain('Second tab')
    screen.wait_for(lambda: tab_events == ['Two', 'One', 'Two'])
    screen.wait_for(lambda: tab_panel_events == ['One', 'Two'])


def test_updating_offscreen_elements_with_update_method(screen: Screen):
    @ui.page('/')
    def main_page():
        with ui.tabs() as tabs:
            ui.tab('One')
            ui.tab('Two')

        with ui.tab_panels(tabs, value='One'):
            editor: ui.json_editor
            with ui.tab_panel('One'):
                ui.button('Update', on_click=lambda: editor.update())
            with ui.tab_panel('Two'):
                editor = ui.json_editor({})

    screen.open('/')
    screen.click('Update')


@pytest.mark.parametrize('value, expected', [(None, 'B'), ('A', 'A')])
async def test_tab_panels_take_the_value_of_the_tabs(user: User, value: str | None, expected: str):
    data = {'tab': 'B'}

    @ui.page('/')
    def page():
        with ui.tabs().bind_value(data, 'tab') as tabs:
            ui.tab('A')
            ui.tab('B')
        with ui.tab_panels(tabs, value=value):
            with ui.tab_panel('A'):
                ui.label('Panel A')
            with ui.tab_panel('B'):
                ui.label('Panel B')

    await user.open('/')
    await user.should_see(f'Panel {expected}')
    assert data == {'tab': expected}


@pytest.mark.usefixtures('slow_updates')  # a slow connection must not lose the first of several quick swipes (#6652)
def test_quick_consecutive_swipes(screen: Screen):
    @ui.page('/')
    def page():
        with ui.tabs() as tabs:
            for name in ['A', 'B', 'C', 'D']:
                ui.tab(name)
        with ui.tab_panels(tabs, value='A', animated=False).props('swipeable').classes('w-full'):
            for name in ['A', 'B', 'C', 'D']:
                with ui.tab_panel(name):
                    ui.label(f'Panel {name}')
        ui.label().bind_text_from(tabs, 'value', lambda v: f'value = {v}')

    screen.open('/')
    panels = screen.find_by_css('.q-tab-panels')
    for _ in range(3):
        ActionChains(screen.selenium, duration=50).move_to_element(panels).click_and_hold() \
            .move_by_offset(-150, 0).release().perform()
    screen.should_contain('value = D')
    screen.should_contain('Panel D')
