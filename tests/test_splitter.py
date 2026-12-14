import pytest

from nicegui import ui
from nicegui.testing import Screen, User


def test_splitter(screen: Screen):
    @ui.page('/')
    def page():
        with ui.splitter() as splitter:
            with splitter.before:
                ui.label('Left hand side.')
            with splitter.after:
                ui.label('Right hand side.')
        ui.label().bind_text_from(splitter, 'value')

    screen.open('/')
    screen.should_contain('Left hand side.')
    screen.should_contain('Right hand side.')
    screen.should_contain('50')
    # TODO: programmatically move splitter


@pytest.mark.parametrize('entry_point', ['constructor', 'assignment', 'binding'])
@pytest.mark.parametrize('value, expected', [
    (-20, 0),  # below the lower limit
    (150, 100),  # above the upper limit
    (30, 30),  # inside the limits
    (None, None),  # QSplitter allows no size at all
])
async def test_value_is_clamped(user: User, entry_point: str, value: float | None, expected: float | None):
    splitter: ui.splitter

    @ui.page('/')
    def page():
        nonlocal splitter
        splitter = ui.splitter(limits=(0, 100), value=value if entry_point == 'constructor' else None)

    await user.open('/')
    if entry_point == 'assignment':
        splitter.value = value
    elif entry_point == 'binding':
        splitter.bind_value_from({'value': value}, 'value')
    assert splitter.value == expected


async def test_change_events_report_only_clamped_values(user: User):
    splitter: ui.splitter
    changes: list[tuple[float | None, float | None]] = []

    @ui.page('/')
    def page():
        nonlocal splitter
        splitter = ui.splitter(limits=(0, 100), value=150,
                               on_change=lambda e: changes.append((e.previous_value, e.value)))

    await user.open('/')
    assert changes == [], 'clamping the initial size is not a change'
    splitter.value = 40
    assert changes == [(100, 40)]
    splitter.max = 30
    assert changes == [(100, 40), (40, 30)], 'shrinking the limits clamps the value and reports the previous one'
    assert (splitter.min, splitter.max) == (0, 30)
    assert splitter.props['limits'] == [0, 30], 'the limits prop follows the properties'


@pytest.mark.parametrize('unit, expected_limits, expected_value', [
    ('%', [20, 90], 90),  # QSplitter's defaults for the percent unit
    ('px', [20, 2**53 - 1], 95),  # QSplitter's upper default is infinity, which JSON cannot carry
])
async def test_a_missing_limit_gets_quasars_default(user: User, unit: str, expected_limits: list[int], expected_value: int):
    splitter: ui.splitter

    @ui.page('/')
    def page():
        nonlocal splitter
        splitter = ui.splitter(limits=None, value=50).props(f'unit={unit}')

    await user.open('/')
    assert 'limits' not in splitter.props, 'without limits, QSplitter applies its own defaults'
    splitter.min = 20
    assert splitter.props['limits'] == expected_limits, 'QSplitter needs two numbers, so the missing one is its default'
    assert splitter.value == 50
    splitter.value = 95
    assert splitter.value == expected_value
