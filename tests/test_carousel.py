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
