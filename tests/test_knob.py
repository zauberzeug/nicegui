import pytest

from nicegui import ui
from nicegui.testing import Screen, User


def test_knob(screen: Screen):
    @ui.page('/')
    def page():
        knob = ui.knob(0.3, show_value=True)
        ui.button('turn up', on_click=lambda: knob.set_value(0.8))

    screen.open('/')
    screen.should_contain('0.3')
    screen.click('turn up')
    screen.should_contain('0.8')


@pytest.mark.parametrize('entry_point', ['constructor', 'assignment', 'binding'])
@pytest.mark.parametrize('value, expected', [
    (-0.5, 0.0),  # below the minimum
    (1.5, 1.0),  # above the maximum
    (0.3, 0.3),  # inside the bounds
])
async def test_value_is_clamped(user: User, entry_point: str, value: float, expected: float):
    knob: ui.knob

    @ui.page('/')
    def page():
        nonlocal knob
        knob = ui.knob(value=value if entry_point == 'constructor' else 0.0, min=0.0, max=1.0)

    await user.open('/')
    if entry_point == 'assignment':
        knob.value = value
    elif entry_point == 'binding':
        knob.bind_value_from({'value': value}, 'value')
    assert knob.value == expected


async def test_change_events_report_only_clamped_values(user: User):
    knob: ui.knob
    changes: list[tuple[float | None, float | None]] = []

    @ui.page('/')
    def page():
        nonlocal knob
        knob = ui.knob(value=1.5, min=0.0, max=1.0, on_change=lambda e: changes.append((e.previous_value, e.value)))

    await user.open('/')
    assert changes == [], 'clamping the initial value is not a change'
    knob.value = 0.2
    assert changes == [(1.0, 0.2)]
    knob.max = 0.1
    assert changes == [(1.0, 0.2), (0.2, 0.1)], 'shrinking the bounds clamps the value and reports the previous one'
    assert (knob.min, knob.max) == (0.0, 0.1)
