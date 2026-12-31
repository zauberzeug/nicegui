import pytest

from nicegui import ui
from nicegui.testing import Screen, User


def test_stepper(screen: Screen):
    @ui.page('/')
    def page():
        with ui.stepper() as stepper:
            with ui.step('One'):
                ui.label('First step')
                with ui.stepper_navigation():
                    ui.button('Next', on_click=stepper.next)
                    ui.button('Back', on_click=stepper.previous)
            with ui.step('Two'):
                ui.label('Second step')
                with ui.stepper_navigation():
                    ui.button('Next', on_click=stepper.next)
                    ui.button('Back', on_click=stepper.previous)

    screen.open('/')
    screen.should_contain('First step')
    screen.should_not_contain('Second step')

    screen.click('Next')
    screen.should_contain('Second step')
    screen.should_not_contain('First step')

    screen.click('Back')
    screen.should_contain('First step')
    screen.should_not_contain('Second step')


async def test_done_decoration(user: User):
    stepper: ui.stepper
    step_three: ui.step

    @ui.page('/')
    def page():
        nonlocal stepper, step_three
        with ui.stepper(value='two') as stepper:
            with stepper.add_slot('message'):
                ui.label('Message')
            ui.step('one')
            ui.step('two')
            step_three = ui.step('three')

    def done_steps() -> list[str]:
        return [step.props['name'] for step in stepper if step.props.get(':done') == 'True']

    await user.open('/')
    assert done_steps() == ['one']

    stepper.value = step_three
    assert done_steps() == ['one', 'two']


@pytest.mark.usefixtures('slow_updates')  # a slow connection must not lose the first of several quick clicks (#6652)
def test_quick_consecutive_clicks(screen: Screen):
    values: list = []

    @ui.page('/')
    def page():
        with ui.stepper(value='one', on_value_change=lambda e: values.append(e.value)) as stepper:
            for name in ['one', 'two', 'three', 'four']:
                ui.step(name)
        ui.button('Next', on_click=stepper.next)

    screen.open('/')
    for _ in range(3):
        screen.click('Next')
    screen.wait_for(lambda: values == ['two', 'three', 'four'])
