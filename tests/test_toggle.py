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


async def test_toggle_click_with_user(user: User):
    @ui.page('/')
    def page():
        toggle = ui.toggle(['A', 'B', 'C'])
        ui.label().bind_text_from(toggle, 'value', lambda v: f'value = {v}')
        clearable = ui.toggle(['X', 'Y', 'Z'], clearable=True)
        ui.label().bind_text_from(clearable, 'value', lambda v: f'clearable = {v}')

    await user.open('/')
    user.find('A').click()
    await user.should_see('value = A')

    user.find('A').click()  # already selected, should not change
    await user.should_see('value = A')

    user.find('X').click()
    await user.should_see('clearable = X')

    user.find('X').click()
    await user.should_see('clearable = None')
