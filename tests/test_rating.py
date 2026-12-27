import pytest

from nicegui import ui
from nicegui.testing import Screen, User


def test_rating_click(screen: Screen):
    @ui.page('/')
    def page():
        rating = ui.rating(value=2)
        ui.label().bind_text_from(rating, 'value', lambda x: f'Value: {x}')

    screen.open('/')
    rating_icons = screen.find_all_by_class('q-rating__icon-container')
    rating_icons[0].click()
    screen.should_contain('Value: 1')

    rating_icons[3].click()
    screen.should_contain('Value: 4')

    rating_icons[3].click()  # already selected, should unselect
    screen.should_contain('Value: 0')


def test_colors(screen: Screen):
    rating: ui.rating

    @ui.page('/')
    def page():
        nonlocal rating
        for color in ['red-5', 'red-500', '#ff0000']:
            ui.rating(max=1, color=color)
        rating = ui.rating(max=3, color=['red-5', 'orchid', '#ff0000'])

    screen.open('/')
    screen.wait(0.5)
    assert [icon.value_of_css_property('color') for icon in screen.find_all_by_class('q-rating__icon')] == [
        'rgba(239, 83, 80, 1)', 'oklch(0.637 0.237 25.331)', 'rgba(255, 0, 0, 1)',
        'rgba(239, 83, 80, 1)', 'rgba(218, 112, 214, 1)', 'rgba(255, 0, 0, 1)',
    ]

    rating.max = 4
    screen.wait(0.5)
    assert screen.find_all_by_class('q-rating__icon')[-1].value_of_css_property('color') == 'rgba(255, 0, 0, 1)', \
        'additional icons use the last color'


@pytest.mark.parametrize('entry_point', ['constructor', 'assignment', 'binding'])
@pytest.mark.parametrize('value, expected', [
    (-1, 0),  # below the lowest rating
    (10, 5),  # above the number of icons
    (3, 3),  # inside the range
    (2.5, 2.5),  # half ratings are allowed
    (None, None),  # QRating allows no rating at all
])
async def test_value_is_clamped(user: User, entry_point: str, value: float | None, expected: float | None):
    rating: ui.rating

    @ui.page('/')
    def page():
        nonlocal rating
        rating = ui.rating(value=value if entry_point == 'constructor' else None, max=5)

    await user.open('/')
    if entry_point == 'assignment':
        rating.value = value
    elif entry_point == 'binding':
        rating.bind_value_from({'value': value}, 'value')
    assert rating.value == expected
    assert type(rating.value) is type(expected), 'clamping to an integer bound keeps the value an integer'


async def test_change_events_report_only_clamped_values(user: User):
    rating: ui.rating
    changes: list[tuple[float | None, float | None]] = []

    @ui.page('/')
    def page():
        nonlocal rating
        rating = ui.rating(value=10, max=5, on_change=lambda e: changes.append((e.previous_value, e.value)))

    await user.open('/')
    assert changes == [], 'clamping the initial rating is not a change'
    rating.value = 2
    assert changes == [(5, 2)]
    rating.max = 1
    assert changes == [(5, 2), (2, 1)], 'shrinking the maximum clamps the rating and reports the previous one'
    assert rating.min == 0, 'a rating has no lower bound other than 0'
    with pytest.raises(AttributeError):
        rating.min = 1  # type: ignore[misc]


@pytest.mark.parametrize('default_props, kwargs, expected', [
    ('max=3', {'value': 10}, 3),  # a string bound
    ('model-value=10', {'max': 5}, 5),  # a string value
])
async def test_strings_from_default_props_are_converted(user: User, default_props: str, kwargs: dict, expected: int):
    rating: ui.rating

    @ui.page('/')
    def page():
        nonlocal rating
        ui.rating.default_props(default_props)  # unquoted numbers in props arrive as strings
        rating = ui.rating(**kwargs)

    await user.open('/')
    assert rating.value == expected
