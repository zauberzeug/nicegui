from nicegui import ui
from nicegui.testing import Screen


def test_range(screen: Screen):
    @ui.page('/')
    def page():
        r = ui.range(min=0, max=100, value={'min': 20, 'max': 80})
        ui.label().bind_text_from(r, 'value', backward=lambda v: f'min: {v["min"]}, max: {v["max"]}')

    screen.open('/')
    screen.should_contain('min: 20, max: 80')


def test_range_no_value(screen: Screen):
    @ui.page('/')
    def page():
        r = ui.range(min=0, max=100)
        ui.label().bind_text_from(r, 'value', backward=lambda v: f'min: {v["min"]}, max: {v["max"]}')

    screen.open('/')
    screen.should_contain('min: 0, max: 100')


def test_range_clamps_value_when_the_upper_bound_shrinks(screen: Screen):
    @ui.page('/')
    def page():
        r = ui.range(min=0, max=100, value={'min': 10, 'max': 90})
        ui.label().bind_text_from(r, 'value', backward=lambda v: f'value: {v["min"]}-{v["max"]}')
        ui.button('shrink', on_click=lambda: setattr(r, 'max', 50))

    screen.open('/')
    screen.should_contain('value: 10-90')
    screen.click('shrink')
    screen.should_contain('value: 10-50')


def test_range_clamps_value_when_the_lower_bound_rises(screen: Screen):
    @ui.page('/')
    def page():
        r = ui.range(min=0, max=100, value={'min': 10, 'max': 90})
        ui.label().bind_text_from(r, 'value', backward=lambda v: f'value: {v["min"]}-{v["max"]}')
        ui.button('raise', on_click=lambda: setattr(r, 'min', 80))

    screen.open('/')
    screen.click('raise')
    screen.should_contain('value: 80-90')


def test_range_keeps_a_value_inside_the_bounds(screen: Screen):
    @ui.page('/')
    def page():
        r = ui.range(min=0, max=100, value={'min': 10, 'max': 90})
        ui.label().bind_text_from(r, 'value', backward=lambda v: f'value: {v["min"]}-{v["max"]}')
        ui.button('widen', on_click=lambda: setattr(r, 'max', 200))

    screen.open('/')
    screen.click('widen')
    screen.should_contain('value: 10-90')
