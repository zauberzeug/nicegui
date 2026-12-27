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


async def test_user_does_not_see_removed_chip(user: User):
    @ui.page('/')
    def page():
        chip = ui.chip('Chip', removable=True)
        ui.button('Remove', on_click=lambda: chip.set_value(False))
        ui.button('Restore', on_click=lambda: chip.set_value(True))

    await user.open('/')
    await user.should_see('Chip')

    user.find('Remove').click()
    await user.should_not_see('Chip')

    user.find('Restore').click()
    await user.should_see('Chip')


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


async def test_selection_state_of_unselectable_chip(user: User):
    chip: ui.chip

    @ui.page('/')
    def page():
        nonlocal chip
        chip = ui.chip('Chip').on_selection_change(lambda e: ui.notify(f'Changed to {e.value}'))
        ui.label().bind_text_from(chip, 'selected', lambda s: f'Selected: {s}')
        ui.label().bind_text_from(ui.chip(selected=True), 'selected', lambda s: f'Initially selected: {s}')

    await user.open('/')
    await user.should_see('Selected: False')
    await user.should_see('Initially selected: True')
    assert 'selected' not in chip.props

    chip.set_selected(True)
    await user.should_see('Selected: True')
    await user.should_see('Changed to True')
    assert chip.props['selected'] is True

    chip.set_selected(False)
    await user.should_see('Changed to False')
    assert 'selected' not in chip.props, 'the prop alone would make the chip look clickable'
