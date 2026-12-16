import pytest

from nicegui import ui
from nicegui.testing import Screen, User


def test_removable_chip(screen: Screen):
    @ui.page('/')
    def page():
        chip = ui.chip('Chip', removable=True)
        ui.button('Set value to False', on_click=lambda: chip.set_value(False))

    screen.open('/')
    screen.should_contain('Chip')

    screen.click('Set value to False')
    screen.should_not_contain('Chip')


def test_selectable_chip(screen: Screen):
    @ui.page('/')
    def page():
        chip = ui.chip('Chip', selectable=True)
        ui.label().bind_text_from(chip, 'selected', lambda s: f'Selected: {s}')

    screen.open('/')
    screen.should_contain('Selected: False')

    screen.click('Chip')
    screen.should_contain('Selected: True')

    screen.click('Chip')
    screen.should_contain('Selected: False')


@pytest.mark.parametrize('replace', [False, True], ids=['remove', 'replace'])
async def test_changing_tailwind_color_after_its_class_was_removed(user: User, replace: bool):
    chips: list[ui.chip] = []

    @ui.page('/')
    def page():
        chips.append(ui.chip('chip', color='red-500', text_color='red-500'))

    await user.open('/')
    chip, = chips
    assert 'bg-red-500' in chip.classes and 'text-red-500' in chip.classes
    if replace:
        chip.classes(replace='q-ml-md')
    else:
        chip.classes(remove='bg-red-500 text-red-500')

    chip.set_background_color('blue')
    chip.set_text_color('green')
    assert chip.props['color'] == 'blue'
    assert chip.props['text-color'] == 'green'
    assert 'bg-red-500' not in chip.classes and 'text-red-500' not in chip.classes
