import pytest

from nicegui import ui
from nicegui.testing import User


@pytest.mark.parametrize('entry_point', ['constructor', 'assignment', 'binding'])
@pytest.mark.parametrize('value, expected', [
    (-0.5, 0.0),  # below the start of the bar
    (1.5, 1.0),  # beyond the end of the bar
    (0.4, 0.4),  # inside the range
])
async def test_linear_progress_value_is_clamped(user: User, entry_point: str, value: float, expected: float):
    progress: ui.linear_progress

    @ui.page('/')
    def page():
        nonlocal progress
        progress = ui.linear_progress(value if entry_point == 'constructor' else 0.0)

    await user.open('/')
    if entry_point == 'assignment':
        progress.value = value
    elif entry_point == 'binding':
        progress.bind_value_from({'value': value}, 'value')
    assert progress.value == expected


@pytest.mark.parametrize('entry_point', ['constructor', 'assignment', 'binding'])
@pytest.mark.parametrize('value, expected', [
    (-30, 0),  # below the lower bound
    (150, 100),  # above the upper bound
    (30, 30),  # inside the bounds
])
async def test_circular_progress_value_is_clamped(user: User, entry_point: str, value: float, expected: float):
    progress: ui.circular_progress

    @ui.page('/')
    def page():
        nonlocal progress
        progress = ui.circular_progress(value if entry_point == 'constructor' else 0.0, min=0, max=100)

    await user.open('/')
    if entry_point == 'assignment':
        progress.value = value
    elif entry_point == 'binding':
        progress.bind_value_from({'value': value}, 'value')
    assert progress.value == expected


@pytest.mark.parametrize('new_max, expected', [
    (50, 50),  # lowering the upper bound clamps the value
    (200, 100),  # widening keeps the clamped value
])
async def test_changing_the_bounds_of_a_circular_progress_clamps_the_value(
        user: User, new_max: int, expected: int):
    progress: ui.circular_progress

    @ui.page('/')
    def page():
        nonlocal progress
        progress = ui.circular_progress(120, min=0, max=100)

    await user.open('/')
    progress.max = new_max
    assert progress.value == expected
