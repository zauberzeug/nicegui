from typing import Literal

import pytest
from selenium.webdriver import Keys

from nicegui import ui
from nicegui.testing import Screen


@pytest.mark.usefixtures('slow_updates')  # a slow connection must not lose the first of two quick entries
@pytest.mark.parametrize('new_value_mode', ['add', 'add-unique', 'toggle'])
def test_add_new_values(screen: Screen, new_value_mode: Literal['add', 'add-unique', 'toggle']):
    @ui.page('/')
    def page():
        chips = ui.input_chips(new_value_mode=new_value_mode)
        ui.label().bind_text_from(chips, 'value', lambda v: f'value = {v}')

    screen.open('/')
    screen.should_contain('value = []')

    for value in ['x', 'y', 'z', 'y']:
        screen.find_by_tag('input').send_keys(value + Keys.ENTER)

    if new_value_mode == 'add':
        screen.should_contain("value = ['x', 'y', 'z', 'y']")
    elif new_value_mode == 'add-unique':
        screen.should_contain("value = ['x', 'y', 'z']")
    elif new_value_mode == 'toggle':
        screen.should_contain("value = ['x', 'z']")


def test_changing_value_in_change_handler(screen: Screen):
    @ui.page('/')
    def page():
        def split_values() -> None:
            chips.value = [word for part in chips.value for word in part.split(',')]

        chips = ui.input_chips(on_change=split_values)

    screen.open('/')
    screen.find_by_tag('input').send_keys('x,y' + Keys.ENTER)
    screen.wait_for(lambda: len(screen.find_all_by_class('q-chip')) == 2)
    screen.should_not_contain('x,y')


@pytest.mark.parametrize('auto_validation', [True, False])
def test_input_chips_validation(auto_validation: bool, screen: Screen):
    @ui.page('/')
    def page():
        input_chips = ui.input_chips(value=['A', 'BC'], validation={'Too many': lambda v: len(v) < 3})
        if not auto_validation:
            input_chips.without_auto_validation()

    screen.open('/')
    screen.find_by_tag('input').send_keys('DEF' + Keys.ENTER)

    if auto_validation:
        screen.should_contain('Too many')
    else:
        screen.should_not_contain('Too many', duration=1.0)
