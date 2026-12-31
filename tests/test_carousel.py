import pytest

from nicegui import ui
from nicegui.testing import Screen


def test_carousel(screen: Screen):
    @ui.page('/')
    def page():
        with ui.carousel(arrows=True).props('control-color=primary') as carousel:
            for name in ['Alice', 'Bob', 'Carol']:
                with ui.carousel_slide():
                    ui.label(name).classes('w-32')

        def replace_second_slide():
            carousel.remove(1)
            with carousel, ui.carousel_slide():
                ui.label('Dave').classes('w-32')
        ui.button('Replace second slide', on_click=replace_second_slide)

    screen.open('/')
    screen.should_contain('Alice')

    screen.click('chevron_right')
    screen.should_contain('Bob')

    screen.click('chevron_right')
    screen.should_contain('Carol')

    screen.click('Replace second slide')
    screen.click('chevron_right')
    screen.should_contain('Dave')

    screen.click('chevron_left')
    screen.should_contain('Carol')

    screen.click('chevron_left')
    screen.should_contain('Alice')


@pytest.mark.usefixtures('slow_updates')  # a slow connection must not lose the first of several quick clicks (#6652)
def test_quick_consecutive_clicks(screen: Screen):
    @ui.page('/')
    def page():
        with ui.carousel(arrows=True).props('control-color=primary') as carousel:
            for name in ['Alice', 'Bob', 'Carol', 'Dave']:
                with ui.carousel_slide(name):
                    ui.label(f'Slide {name}').classes('w-32')
        ui.label().bind_text_from(carousel, 'value', lambda v: f'value = {v}')

    screen.open('/')
    for _ in range(3):
        screen.click('chevron_right')
    screen.should_contain('value = Dave')
    screen.should_contain('Slide Dave')


@pytest.mark.usefixtures('slow_updates')
def test_changing_value_in_change_handler(screen: Screen):
    @ui.page('/')
    def page():
        def skip_bob() -> None:
            if carousel.value == 'Bob':
                carousel.value = carol

        with ui.carousel(arrows=True, on_value_change=skip_bob).props('control-color=primary') as carousel:
            for name in ['Alice', 'Bob']:
                with ui.carousel_slide(name):
                    ui.label(f'Slide {name}').classes('w-32')
            with ui.carousel_slide('Carol') as carol:
                ui.label('Slide Carol').classes('w-32')

    screen.open('/')
    screen.should_contain('Slide Alice')
    screen.click('chevron_right')
    screen.should_contain('Slide Carol')
