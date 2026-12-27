from selenium.webdriver.common.action_chains import ActionChains

from nicegui import ui
from nicegui.testing import Screen


def test_slide_item(screen: Screen):
    slide_item: ui.slide_item

    @ui.page('/')
    def page():
        nonlocal slide_item
        label = ui.label('None')
        with ui.slide_item('slide item', on_slide=lambda e: label.set_text(f'Event: {e.side}')) as slide_item:
            slide_item.left()

    screen.open('/')
    screen.should_contain('slide item')
    screen.should_contain('None')

    ActionChains(screen.selenium) \
        .move_to_element_with_offset(screen.find_element(slide_item), -20, 0) \
        .click_and_hold() \
        .pause(0.5) \
        .move_by_offset(60, 0) \
        .pause(0.5) \
        .release() \
        .perform()
    screen.should_contain('Event: left')


def test_slide_side(screen: Screen):
    slide_item: ui.slide_item

    @ui.page('/')
    def page():
        nonlocal slide_item
        label = ui.label('None')
        with ui.slide_item('slide item') as slide_item:
            slide_item.left(on_slide=lambda e: label.set_text(f'Event: {e.side}'))
            slide_item.right(on_slide=lambda e: label.set_text(f'Event: {e.side}'))

    screen.open('/')
    screen.should_contain('None')

    ActionChains(screen.selenium) \
        .move_to_element_with_offset(screen.find_element(slide_item), -20, 0) \
        .click_and_hold() \
        .pause(0.5) \
        .move_by_offset(60, 0) \
        .pause(0.5) \
        .release() \
        .perform()
    screen.should_contain('Event: left')

    slide_item.reset()
    screen.should_contain('slide item')

    ActionChains(screen.selenium) \
        .move_to_element_with_offset(screen.find_element(slide_item), 20, 0) \
        .click_and_hold() \
        .pause(0.5) \
        .move_by_offset(-60, 0) \
        .pause(0.5) \
        .release() \
        .perform()
    screen.should_contain('Event: right')


def test_colors(screen: Screen):
    @ui.page('/')
    def page():
        with ui.slide_item('slide item') as slide_item:
            slide_item.left(color='red-5')
            slide_item.right(color='red-500')
            slide_item.top(color='#ff0000')
            slide_item.bottom(color='rgb(1, 2, 3)')
        with ui.slide_item('only props').props('left-color=#ff0000') as slide_item:
            slide_item.add_slot('left')

    screen.open('/')
    for side, color in {
        'left': 'rgba(239, 83, 80, 1)',
        'right': 'oklch(0.637 0.237 25.331)',
        'top': 'rgba(255, 0, 0, 1)',
        'bottom': 'rgba(1, 2, 3, 1)',
    }.items():
        assert screen.find_by_class(f'q-slide-item__{side}').value_of_css_property('background-color') == color
    assert screen.find_all_by_class('q-slide-item__left')[1].value_of_css_property('background-color') == \
        'rgba(76, 175, 80, 1)', "Quasar's fallback color is kept for CSS colors in props"
