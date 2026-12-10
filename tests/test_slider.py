import pytest

from nicegui import ui
from nicegui.testing import User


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
