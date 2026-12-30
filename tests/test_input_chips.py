from typing import Literal

import pytest
from selenium.webdriver import Keys

from nicegui import ui
from nicegui.observables import ObservableDict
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

    expected = {'add': ['x', 'y', 'z', 'y'], 'add-unique': ['x', 'y', 'z'], 'toggle': ['x', 'z']}[new_value_mode]
    screen.should_contain(f'value = {expected}')
    assert len(screen.find_all_by_class('q-chip')) == len(expected)


@pytest.mark.usefixtures('slow_updates')
def test_changing_value_in_change_handler(screen: Screen):
    @ui.page('/')
    def page():
        def split_values() -> None:
            chips.value = [word for part in chips.value for word in part.split(',')]

        chips = ui.input_chips(on_change=split_values)

    screen.open('/')
    screen.find_by_tag('input').send_keys('x,y' + Keys.ENTER)
    screen.find_by_tag('input').send_keys('z' + Keys.ENTER)  # the server's answer to "x,y" is still on its way
    screen.wait_for(lambda: len(screen.find_all_by_class('q-chip')) == 3)
    screen.should_not_contain('x,y')


def test_editing_value_in_place(screen: Screen):
    @ui.page('/')
    def page():
        data = ObservableDict({'tags': ['a']})
        chips = ui.input_chips().bind_value(data, 'tags')
        ui.button('Add', on_click=lambda: data['tags'].append('b'))
        ui.label().bind_text_from(chips, 'value', lambda v: f'value = {v}')

    screen.open('/')
    screen.click('Add')
    screen.wait_for(lambda: len(screen.find_all_by_class('q-chip')) == 2)
    screen.find_by_tag('input').send_keys('c' + Keys.ENTER)
    screen.should_contain("value = ['a', 'b', 'c']")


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
