import pytest

from nicegui import ui
from nicegui.testing import Screen, User


def test_adding_toggle_options(screen: Screen):
    @ui.page('/')
    def page():
        label = ui.label()
        toggle = ui.toggle(['A', 'B', 'C'], on_change=lambda e: label.set_text(f'Choice: {e.value}'))

        def add_option():
            toggle.options.append('D')  # type: ignore[union-attr]
            toggle.update()

        ui.button('Add option', on_click=add_option)

    screen.open('/')
    screen.click('A')
    screen.should_contain('Choice: A')
    screen.should_not_contain('D')

    screen.click('Add option')
    screen.should_contain('D')

    screen.click('D')
    screen.should_contain('Choice: D')


def test_changing_options(screen: Screen):
    @ui.page('/')
    def page():
        t = ui.toggle([10, 20, 30], value=10)
        ui.label().bind_text_from(t, 'value', lambda v: f'value = {v}')
        ui.button('reverse', on_click=lambda: (
            t.options.reverse(),  # type: ignore[union-attr]
            t.update(),  # type: ignore[func-returns-value]
        ))
        ui.button('clear', on_click=lambda: (t.options.clear(), t.update()))  # type: ignore[func-returns-value]

    screen.open('/')
    screen.click('reverse')
    screen.should_contain('value = 10')

    screen.click('clear')
    screen.should_contain('value = None')


def test_clearable_toggle(screen: Screen):
    @ui.page('/')
    def page():
        t = ui.toggle(['A', 'B', 'C'], clearable=True)
        ui.label().bind_text_from(t, 'value', lambda v: f'value = {v}')

    screen.open('/')
    screen.click('A')
    screen.should_contain('value = A')

    screen.click('A')
    screen.should_contain('value = None')


@pytest.mark.parametrize('clearable', [False, True])
async def test_toggle_click_with_user(user: User, clearable: bool):
    @ui.page('/')
    def page():
        toggle = ui.toggle(['A', 'B', 'C'], clearable=clearable)
        ui.label().bind_text_from(toggle, 'value', lambda v: f'value = {v}')

    await user.open('/')
    user.find('A').click()
    await user.should_see('value = A')

    user.find('A').click()  # already selected, should only change if clearable
    await user.should_see('value = None' if clearable else 'value = A')


@pytest.mark.usefixtures('slow_updates')
def test_clicking_a_removed_option(screen: Screen):
    toggle: ui.toggle

    @ui.page('/')
    def page():
        nonlocal toggle
        toggle = ui.toggle(['A', 'B'], value='A')
        ui.button('Shrink', on_click=lambda: toggle.set_options(['A']))

    screen.open('/')
    screen.click('Shrink')
    screen.click('B')  # the browser still shows the option
    screen.wait(1.5)
    screen.should_not_contain('B')
    assert toggle.value == 'A'
    assert screen.find_by_css('[aria-pressed="true"]').text == 'A'
