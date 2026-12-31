from collections.abc import Callable

import pytest

from nicegui import events, ui
from nicegui.testing import Screen


@pytest.mark.usefixtures('slow_updates')  # a slow connection must not lose the first of two quick clicks (#6652)
@pytest.mark.parametrize('create, attribute, target, expected_values', [
    (lambda: ui.checkbox('Target'), 'value', 'Target', [True, False]),
    (lambda: ui.switch('Target'), 'value', 'Target', [True, False]),
    (lambda: ui.expansion('Target'), 'value', 'Target', [True, False]),
    (lambda: ui.fab('menu', label='Target'), 'value', 'Target', [True, False]),
    (lambda: ui.toggle(['Target', 'Other'], clearable=True), 'value', 'Target', ['Target', None]),
    (lambda: ui.rating(max=1, icon='star'), 'value', 'star', [1, 0]),
    (lambda: ui.chip('Target', selectable=True), 'selected', 'Target', [True, False]),
], ids=['checkbox', 'switch', 'expansion', 'fab', 'toggle', 'rating', 'chip'])
def test_two_quick_clicks(screen: Screen, create: Callable, attribute: str, target: str, expected_values: list):
    values: list = []

    @ui.page('/')
    def page():
        element = create()
        if attribute == 'selected':
            element.on_selection_change(lambda e: values.append(e.value))
        else:
            element.on_value_change(lambda e: values.append(e.value))

    screen.open('/')
    element = screen.find(target)
    element.click()
    element.click()
    screen.wait_for(lambda: values == expected_values)


@pytest.mark.usefixtures('slow_updates')  # without the server's echo, the client must be told about a replaced value
def test_rejecting_a_click(screen: Screen):
    values: list = []
    checkbox: ui.checkbox

    def reject(e: events.ValueChangeEventArguments) -> None:
        values.append(e.value)
        checkbox.value = False

    @ui.page('/')
    def page():
        nonlocal checkbox
        checkbox = ui.checkbox('Target', on_change=reject)

    screen.open('/')
    element = screen.find_by_css('.q-checkbox')
    element.click()
    screen.wait_for(lambda: values == [True, False])
    screen.wait_for(lambda: element.get_attribute('aria-checked') == 'false')
