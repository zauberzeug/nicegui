import pytest
from selenium.webdriver.common.action_chains import ActionChains

from nicegui import ui
from nicegui.testing import Screen, User


@pytest.mark.parametrize('entry_point', ['constructor', 'assignment', 'binding'])
@pytest.mark.parametrize('value, expected', [
    (-20, 0),  # below the lower bound
    (150, 100),  # above the upper bound
    (30, 30),  # inside the bounds
    (None, None),  # QSlider allows no value at all
])
async def test_value_is_clamped(user: User, entry_point: str, value: float | None, expected: float | None):
    slider: ui.slider

    @ui.page('/')
    def page():
        nonlocal slider
        slider = ui.slider(min=0, max=100, value=value if entry_point == 'constructor' else None)

    await user.open('/')
    if entry_point == 'assignment':
        slider.value = value
    elif entry_point == 'binding':
        slider.bind_value_from({'value': value}, 'value')
    assert slider.value == expected


async def test_change_events_report_only_clamped_values(user: User):
    slider: ui.slider
    changes: list[tuple[float | None, float | None]] = []

    @ui.page('/')
    def page():
        nonlocal slider
        slider = ui.slider(min=0, max=100, value=150, on_change=lambda e: changes.append((e.previous_value, e.value)))

    await user.open('/')
    assert changes == [], 'clamping the initial value is not a change'
    slider.value = 40
    assert changes == [(100, 40)]
    slider.max = 30
    assert changes == [(100, 40), (40, 30)], 'shrinking the bounds clamps the value and reports the previous one'
    assert (slider.min, slider.max) == (0, 30)


def test_slider_on_release_waits_for_the_release(screen: Screen):
    s: ui.slider

    @ui.page('/')
    def page():
        nonlocal s
        changed = ui.label('changed -')
        released = ui.label('released -')
        s = ui.slider(min=0, max=100, value=50,
                      on_change=lambda e: changed.set_text(f'changed {e.value}'),
                      on_release=lambda e: released.set_text(f'released {e.value}'))

    screen.open('/')
    slider = screen.find_element(s)

    ActionChains(screen.selenium) \
        .move_to_element(slider) \
        .click_and_hold() \
        .move_by_offset(40, 0) \
        .pause(0.5) \
        .perform()
    screen.should_not_contain('changed -')  # on_change fires while dragging
    screen.should_contain('released -')  # on_release does not

    ActionChains(screen.selenium).release().perform()
    screen.should_not_contain('released -')
    screen.should_contain(f'released {s.value}')
