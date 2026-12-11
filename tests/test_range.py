import pytest
from selenium.webdriver.common.action_chains import ActionChains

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


@pytest.mark.parametrize('value, new_min, new_max, expected', [
    ({'min': 10, 'max': 90}, 0, 50, {'min': 10, 'max': 50}),  # lowering the upper bound
    ({'min': 10, 'max': 90}, 30, 100, {'min': 30, 'max': 90}),  # raising the lower bound
    ({'min': 10, 'max': 90}, 0, 200, {'min': 10, 'max': 90}),  # widening keeps the value
    ({'min': None, 'max': 50}, 0, 40, {'min': None, 'max': 40}),  # QRange allows None endpoints
])
async def test_changing_the_bounds_clamps_the_value(user: User, value: dict[str, float],
                                                    new_min: float, new_max: float, expected: dict[str, float]):
    r: ui.range

    @ui.page('/')
    def page():
        nonlocal r
        r = ui.range(min=0, max=100, value=value)

    await user.open('/')
    r.min = new_min
    r.max = new_max
    assert r.value == expected


@pytest.mark.parametrize('entry_point', ['constructor', 'assignment', 'binding'])
@pytest.mark.parametrize('value, expected', [
    ({'min': -20, 'max': 50}, {'min': 0, 'max': 50}),  # below the lower bound
    ({'min': 50, 'max': 200}, {'min': 50, 'max': 100}),  # above the upper bound
    ({'min': 20, 'max': 80}, {'min': 20, 'max': 80}),  # inside the bounds
    ({'min': None, 'max': 200}, {'min': None, 'max': 100}),  # QRange allows None endpoints
])
async def test_value_is_clamped(user: User, entry_point: str, value: dict[str, float], expected: dict[str, float]):
    r: ui.range

    @ui.page('/')
    def page():
        nonlocal r
        r = ui.range(min=0, max=100, value=value if entry_point == 'constructor' else None)

    await user.open('/')
    if entry_point == 'assignment':
        r.value = value
    elif entry_point == 'binding':
        r.bind_value_from({'value': value}, 'value')
    assert r.value == expected


async def test_change_events_report_only_clamped_values(user: User):
    r: ui.range
    changes: list[tuple[dict[str, float] | None, dict[str, float] | None]] = []

    @ui.page('/')
    def page():
        nonlocal r
        r = ui.range(min=0, max=100, value={'min': -20, 'max': 200},
                     on_change=lambda e: changes.append((e.previous_value, e.value)))

    await user.open('/')
    assert changes == [], 'clamping the initial value is not a change'
    r.value = {'min': -10, 'max': 50}
    assert changes == [({'min': 0, 'max': 100}, {'min': 0, 'max': 50})]


async def test_default_props_of_the_bounds_do_not_leak_into_the_initial_value(user: User):
    r: ui.range

    @ui.page('/')
    def page():
        nonlocal r
        ui.range.default_props('max=50')
        r = ui.range(min=0, max=100, value={'min': 10, 'max': 80})

    await user.open('/')
    assert r.value == {'min': 10, 'max': 80}, 'the constructor clamps with its own bounds, not with default props'


def test_range_on_release_waits_for_the_release(screen: Screen):
    r: ui.range

    @ui.page('/')
    def page():
        nonlocal r
        changed = ui.label('changed -')
        released = ui.label('released -')
        r = ui.range(min=0, max=100, value={'min': 20, 'max': 80},
                     on_change=lambda e: changed.set_text(f'changed {e.value["max"]}'),
                     on_release=lambda e: released.set_text(f'released {e.value["max"]}'))

    screen.open('/')
    range_ = screen.find_element(r)

    ActionChains(screen.selenium) \
        .move_to_element_with_offset(range_, range_.size['width'] * 3 // 10, 0) \
        .click_and_hold() \
        .move_by_offset(30, 0) \
        .pause(0.5) \
        .perform()
    screen.should_not_contain('changed -')  # on_change fires while dragging
    screen.should_contain('released -')  # on_release does not

    ActionChains(screen.selenium).release().perform()
    screen.should_not_contain('released -')
    screen.should_contain(f'released {r.value["max"]}')
