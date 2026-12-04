from nicegui import ui
from nicegui.testing import Screen, User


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


async def test_shrinking_the_bounds_clamps_the_value(user: User):
    r = None

    @ui.page('/')
    def page():
        nonlocal r
        r = ui.range(min=0, max=100, value={'min': 10, 'max': 90})

    await user.open('/')
    r.max = 50
    assert r.value == {'min': 10, 'max': 50}

    r.min = 80
    assert r.value == {'min': 50, 'max': 50}


async def test_widening_the_bounds_keeps_the_value(user: User):
    r = None

    @ui.page('/')
    def page():
        nonlocal r
        r = ui.range(min=0, max=100, value={'min': 10, 'max': 90})

    await user.open('/')
    r.max = 200
    assert r.value == {'min': 10, 'max': 90}


async def test_a_null_endpoint_leaves_the_other_one_alone(user: User):
    r = None

    @ui.page('/')
    def page():
        nonlocal r
        r = ui.range(min=0, max=100, value={'min': None, 'max': 50})

    await user.open('/')
    r.max = 40
    assert r.value == {'min': None, 'max': 40}


async def test_a_value_without_endpoints_survives_a_bound_change(user: User):
    r = None

    @ui.page('/')
    def page():
        nonlocal r
        r = ui.range(min=0, max=100, value={'min': 10, 'max': 90})

    await user.open('/')
    r.value = {}
    r.max = 40
    assert r.value == {}
