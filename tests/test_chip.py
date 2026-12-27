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


async def test_changing_colors_after_removing_tailwind_classes(user: User):
    @ui.page('/')
    def page():
        chip = ui.chip(color='red-500', text_color='red-500').classes(replace='')
        chip.set_background_color('blue')
        chip.set_text_color('green')
        ui.label(f'{chip.props["color"]}, {chip.props["text-color"]}')

    await user.open('/')
    await user.should_see('blue, green')


async def test_unselectable_chip_has_selection_state(user: User):
    chips: list[ui.chip] = []

    @ui.page('/')
    def page():
        chips.append(ui.chip('Chip'))
        chips.append(ui.chip('Selected chip', selected=True))

    await user.open('/')
    chip, selected_chip = chips
    assert chip.selected is False
    assert selected_chip.selected is True
    assert selected_chip.props['selected'] is True

    events = []
    chip.on_selection_change(lambda e: events.append(e.value))
    chip.set_selected(True)
    assert chip.selected is True
    assert events == [True]
