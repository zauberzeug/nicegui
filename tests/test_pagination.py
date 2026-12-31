import pytest

from nicegui import ui
from nicegui.testing import Screen, User


def test_pagination(screen: Screen):
    @ui.page('/')
    def page():
        p = ui.pagination(1, 10, direction_links=True)
        ui.label().bind_text_from(p, 'value', lambda v: f'Page {v}')

    screen.open('/')
    screen.should_contain('Page 1')

    screen.click('7')
    screen.should_contain('Page 7')

    screen.click('keyboard_arrow_left')
    screen.should_contain('Page 6')

    screen.click('keyboard_arrow_right')
    screen.should_contain('Page 7')


@pytest.mark.usefixtures('slow_updates')  # a slow connection must not lose the first of several quick clicks (#6652)
def test_quick_consecutive_clicks(screen: Screen):
    @ui.page('/')
    def page():
        p = ui.pagination(1, 10, direction_links=True)
        ui.label().bind_text_from(p, 'value', lambda v: f'Page {v}')

    screen.open('/')
    for _ in range(3):
        screen.click('keyboard_arrow_right')
    screen.should_contain('Page 4')
    assert screen.find_by_css('[aria-current="page"]').text == '4'


@pytest.mark.usefixtures('slow_updates')
def test_changing_value_in_change_handler(screen: Screen):
    @ui.page('/')
    def page():
        def skip_page_7() -> None:
            if p.value == 7:
                p.value = 8

        p = ui.pagination(1, 10, direction_links=True, on_change=skip_page_7)
        ui.label().bind_text_from(p, 'value', lambda v: f'Page {v}')

    screen.open('/')
    screen.click('7')
    screen.should_contain('Page 8')
    assert screen.find_by_css('[aria-current="page"]').text == '8'

    screen.click('7')
    screen.click('3')  # the server's answer to the click on "7" is still on its way
    screen.should_contain('Page 3')
    assert screen.find_by_css('[aria-current="page"]').text == '3'


@pytest.mark.parametrize('value, new_max, expected', [
    (7, 5, 5),  # the page no longer exists after the last page shrinks
    (3, 5, 3),  # a page that still exists is kept
    (7, 10, 7),  # widening keeps the page
])
async def test_changing_the_bounds_clamps_the_page(user: User, value: int, new_max: int, expected: int):
    p: ui.pagination

    @ui.page('/')
    def page():
        nonlocal p
        p = ui.pagination(1, 10, value=value)

    await user.open('/')
    p.max = new_max
    assert p.value == expected


@pytest.mark.parametrize('entry_point', ['constructor', 'assignment', 'binding'])
@pytest.mark.parametrize('value, expected', [
    (99, 10),  # above the last page
    (0, 1),  # below the first page
    (5, 5),  # inside the range
    (None, None),  # QPagination allows no value at all
])
async def test_value_is_clamped(user: User, entry_point: str, value: int | None, expected: int | None):
    p: ui.pagination

    @ui.page('/')
    def page():
        nonlocal p
        p = ui.pagination(1, 10, value=value if entry_point == 'constructor' else None)

    await user.open('/')
    if entry_point == 'assignment':
        p.value = value
    elif entry_point == 'binding':
        p.bind_value_from({'value': value}, 'value')
    assert p.value == expected


async def test_change_events_report_only_clamped_values(user: User):
    p: ui.pagination
    changes: list[tuple[int | None, int | None]] = []

    @ui.page('/')
    def page():
        nonlocal p
        p = ui.pagination(1, 10, value=99, on_change=lambda e: changes.append((e.previous_value, e.value)))

    await user.open('/')
    assert changes == [], 'clamping the initial page is not a change'
    p.max = 5
    assert changes == [(10, 5)], 're-assigning the clamped page reports the previous value'
