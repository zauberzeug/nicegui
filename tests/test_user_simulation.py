import asyncio
import csv
import re
import sys
import textwrap
from collections.abc import Callable
from typing import Any

import pytest
from fastapi.responses import PlainTextResponse

from nicegui import ElementFilter, app, events, ui
from nicegui.elements.mixins.value_element import ValueElement
from nicegui.testing import User

# pylint: disable=missing-function-docstring


async def test_auto_index_page(user: User) -> None:
    @ui.page('/')
    def page():
        ui.label('Main page')

    await user.open('/')
    await user.should_see('Main page')


async def test_multiple_pages(create_user: Callable[[], User]) -> None:
    @ui.page('/')
    def index():
        ui.label('Main page')

    @ui.page('/other')
    def other():
        ui.label('Other page')

    user1 = create_user()
    user2 = create_user()

    await user1.open('/')
    await user1.should_see('Main page')
    await user1.should_not_see('Other page')

    await user2.open('/other')
    await user2.should_see('Other page')
    await user2.should_not_see('Main page')


async def test_source_element(user: User) -> None:
    @ui.page('/')
    def index():
        ui.image('/image.jpg')

    await user.open('/')
    await user.should_see('image.jpg')


async def test_button_click(user: User) -> None:
    @ui.page('/')
    def index():
        ui.button('click me', on_click=lambda: ui.label('clicked'))

    await user.open('/')
    user.find('click me').click()
    await user.should_see('clicked')


async def test_clicking_disabled_button(user: User) -> None:
    @ui.page('/')
    def page():
        button = ui.button('My Button', on_click=lambda: ui.notify('Button clicked'))
        button.disable()

    await user.open('/')
    user.find('My Button').click()
    await user.should_not_see('Button clicked')


async def test_triggering_event_on_disabled_element(user: User) -> None:
    @ui.page('/')
    def page():
        name = ui.input('Name', value='A', autocomplete=['Alice'])
        name.on('keydown.enter', lambda: ui.notify('Submitted')).disable()

    await user.open('/')
    user.find(ui.input).trigger('keydown.enter')
    await user.should_not_see('Submitted')
    user.find(ui.input).trigger('keydown.tab')
    await user.should_not_see('Alice')


async def test_assertion_raised_when_no_nicegui_page_is_returned(user: User) -> None:
    @app.get('/plain')
    def index() -> PlainTextResponse:
        return PlainTextResponse('Hello')

    with pytest.raises(ValueError):
        await user.open('/plain')


async def test_assertion_raised_when_element_not_found(user: User) -> None:
    @ui.page('/')
    def index():
        ui.label('Hello')

    await user.open('/')
    with pytest.raises(AssertionError):
        await user.should_see('World')


@pytest.mark.parametrize('storage_builder', [lambda: app.storage.browser, lambda: app.storage.user])
async def test_storage(user: User, storage_builder: Callable[[], dict]) -> None:
    @ui.page('/')
    def page():
        storage = storage_builder()
        storage['count'] = storage.get('count', 0) + 1
        ui.label().bind_text_from(storage, 'count')

    await user.open('/')
    await user.should_see('1')

    await user.open('/')
    await user.should_see('2')


async def test_navigation(user: User) -> None:
    @ui.page('/')
    def page():
        ui.label('Main page')
        ui.button('go to other', on_click=lambda: ui.navigate.to('/other'))
        ui.button('back', on_click=ui.navigate.back)
        ui.button('forward', on_click=ui.navigate.forward)

    @ui.page('/other')
    def other():
        ui.label('Other page')
        ui.button('go to third', on_click=lambda: ui.navigate.to('/third'))
        ui.button('back', on_click=ui.navigate.back)
        ui.button('forward', on_click=ui.navigate.forward)

    @ui.page('/third')
    def third():
        ui.label('Third page')
        ui.button('back', on_click=ui.navigate.back)

    await user.open('/')
    await user.should_see('Main page')
    user.find('back').click()  # there is nothing to go back to
    user.find('go to other').click()
    await user.should_see('Other page')
    user.find('go to third').click()
    await user.should_see('Third page')
    user.find('back').click()
    await user.should_see('Other page')
    user.find('back').click()
    await user.should_see('Main page')
    user.find('forward').click()
    await user.should_see('Other page')
    user.find('forward').click()
    await user.should_see('Third page')


async def test_navigation_with_relative_url(user: User) -> None:
    @ui.page('/')
    def main():
        ui.label('Main page')

    @ui.page('/items/{item}')
    def items(item: str, tab: str = 'info'):
        ui.label(f'{item}: {tab}')
        ui.link('details', '?tab=details')
        ui.button('next', on_click=lambda: ui.navigate.to('b'))

    await user.open('/items/a')
    await user.should_see('a: info')

    user.find('details').click()
    await user.should_see('a: details')

    user.find('next').click()
    await user.should_see('b: info')


async def test_multi_user_navigation(create_user: Callable[[], User]) -> None:
    @ui.page('/')
    def page():
        ui.label('Main page')
        ui.button('go to other', on_click=lambda: ui.navigate.to('/other'))
        ui.button('forward', on_click=ui.navigate.forward)
        ui.button('send everyone to other', on_click=send_everyone_to_other)

    def send_everyone_to_other():
        for client in app.clients('/'):
            with client:
                ui.navigate.to('/other')

    @ui.page('/other')
    def other():
        ui.label('Other page')
        ui.button('back', on_click=ui.navigate.back)

    user1 = create_user()
    user2 = create_user()

    await user1.open('/')
    await user1.should_see('Main page')

    await user2.open('/')
    await user2.should_see('Main page')

    user1.find('go to other').click()
    await user1.should_see('Other page')
    await user2.should_see('Main page')

    user1.find('back').click()
    await user1.should_see('Main page')
    await user2.should_see('Main page')

    user1.find('forward').click()
    await user1.should_see('Other page')
    await user2.should_see('Main page')

    user1.find('back').click()
    await user1.should_see('Main page')
    user1.find('send everyone to other').click()
    await user1.should_see('Other page')
    await user2.should_see('Other page')


async def test_reload(user: User) -> None:
    @ui.page('/')
    def page():
        ui.input('test input')
        ui.button('reload', on_click=ui.navigate.reload)

    await user.open('/')
    await user.should_not_see('Hello')
    user.find('test input').type('Hello')
    await user.should_see('Hello')
    user.find('reload').click()
    await user.should_not_see('Hello')


async def test_notification(user: User) -> None:
    @ui.page('/')
    def page():
        ui.button('notify', on_click=lambda: ui.notify('Hello'))

    await user.open('/')
    user.find('notify').click()
    await user.should_see('Hello')


@pytest.mark.parametrize('value', [False, True])
async def test_split_dropdown_button_emits_click_without_opening(user: User, value: bool) -> None:
    button: ui.dropdown_button

    @ui.page('/')
    def page():
        nonlocal button
        button = ui.dropdown_button('my element', split=True, value=value)
        button.on('click', lambda: ui.notify('Clicked'))

    await user.open('/')
    user.find('element').click()
    await user.should_see('Clicked')
    assert button.value is False


@pytest.mark.parametrize('selectable', [False, True])
async def test_only_selectable_chip_toggles_its_selection(user: User, selectable: bool) -> None:
    chip: ui.chip

    @ui.page('/')
    def page():
        nonlocal chip
        with ui.chip('my element', selectable=selectable) as chip:
            ui.label('content')

    await user.open('/')
    user.find('element').click()
    assert chip.selected is selectable
    user.find('content').click()
    assert chip.selected is False


async def test_expansion_with_icon_toggle_ignores_a_header_click(user: User) -> None:
    expansion: ui.expansion

    @ui.page('/')
    def page():
        nonlocal expansion
        expansion = ui.expansion('Details').props('expand-icon-toggle').on('click', lambda: ui.notify('Clicked'))

    await user.open('/')
    user.find('Details').click()
    assert expansion.value is False
    await user.should_not_see('Clicked')


@pytest.mark.parametrize('auto_close', [True, False])
async def test_fab_action_closes_the_fab(user: User, auto_close: bool) -> None:
    fab: ui.fab

    @ui.page('/')
    def page():
        nonlocal fab
        with ui.fab('sym-o-home') as fab:
            ui.fab_action('info', label='Action 1', on_click=lambda: ui.notify('clicked'), auto_close=auto_close)

    await user.open('/')
    user.find(ui.fab).click()
    assert fab.value is True
    user.find('Action 1').click()
    await user.should_see('clicked')
    assert fab.value is not auto_close


async def test_click_on_item_text_calls_its_click_handler(user: User) -> None:
    menu: ui.menu
    submenu: ui.menu

    @ui.page('/')
    def page():
        nonlocal menu, submenu
        with ui.list():
            ui.item('list item', on_click=lambda: ui.notify('Clicked list item'))
        with ui.button(on_click=lambda: ui.notify('Clicked button')):
            ui.label('button content')
        with ui.button('button'):
            with ui.menu() as menu:
                with ui.menu_item('menu item', on_click=lambda: ui.notify('Clicked menu item')):
                    with ui.menu() as submenu:
                        ui.menu_item('sub item', on_click=lambda: ui.notify('Clicked sub item'))

    await user.open('/')
    user.find('list item').click()
    await user.should_see('Clicked list item')

    user.find('button content').click()
    await user.should_see('Clicked button')

    menu.open()
    submenu.open()
    user.find('sub item').click()
    await user.should_see('Clicked sub item')
    await user.should_not_see('Clicked menu item')  # the submenu is not inside the menu item in the browser
    assert menu.value is True

    user.find('menu item').click()
    await user.should_see('Clicked menu item')
    assert menu.value is False


@pytest.mark.parametrize('event, expected_clicks, expected_page', [
    ('click', ['label', 'link', 'card'], 'Other page'),
    ('click.stop', ['label'], 'Other page'),  # the browser follows the link nevertheless
    ('click.prevent', ['label', 'link', 'card'], 'Content'),
])
async def test_click_passes_through_the_parents(user: User,
                                                event: str, expected_clicks: list[str], expected_page: str) -> None:
    clicks: list[str] = []

    @ui.page('/other')
    def other_page():
        ui.label('Other page')

    @ui.page('/')
    def page():
        with ui.card().on('click', lambda: clicks.append('card')):
            with ui.link(target=other_page).on('click', lambda: clicks.append('link')):
                ui.label('Content').on(event, lambda: clicks.append('label'))
                with ui.checkbox('Checkbox'):
                    ui.label('Terms')
                ui.dropdown_button('Split', split=True)
                with ui.button().props('disable'):
                    ui.label('Disabled')
                with ui.teleport('body'):
                    ui.label('Teleported')
            with ui.input().on('click', lambda: clicks.append('input')).add_slot('append'):
                ui.label('Slot')

    await user.open('/')
    for text in ['Checkbox', 'Terms', 'Split', 'Disabled', 'Teleported']:
        user.find(text).click()
        assert clicks == [], f'a click on "{text}" does not reach the parents'

    user.find('Slot').click()
    assert clicks == ['card'], 'an input does not listen to clicks on the content of its slots'
    clicks.clear()

    user.find('Content').click()
    assert clicks == expected_clicks
    await user.should_see(expected_page)


@pytest.mark.parametrize('kind', [ui.menu_item, ui.button, ui.label])
async def test_click_in_dropdown_button_closes_it_when_auto_close_is_set(user: User, kind: type) -> None:
    button: ui.dropdown_button

    @ui.page('/')
    def page():
        nonlocal button
        with ui.dropdown_button('menu', auto_close=True) as button:
            kind('content')

    await user.open('/')
    user.find('menu').click()
    assert button.value is True
    user.find('content').click()
    assert button.value is False


@pytest.mark.parametrize('props', ['no-parent-event', 'target="#other"'])
async def test_menu_parent_click_respects_anchor_props(user: User, props: str) -> None:
    @ui.page('/')
    def page():
        with ui.button('Anchor'):
            with ui.menu().props(props) as menu:
                ui.label('Menu content')
        ui.button('Open menu', on_click=menu.open)

    await user.open('/')
    user.find('Anchor').click()
    await user.should_not_see('Menu content')
    user.find('Open menu').click()
    await user.should_see('Menu content')


@pytest.mark.parametrize('method', ['open', 'toggle'])
async def test_menu_toggles_on_parent_click_despite_click_handler(user: User, method: str) -> None:
    @ui.page('/')
    def page():
        with ui.button('Anchor') as anchor:
            with ui.menu() as menu:
                ui.label('Menu content')
        anchor.on_click(getattr(menu, method))

    await user.open('/')
    user.find('Anchor').click()
    await user.should_see('Menu content')
    user.find('Anchor').click()
    await user.should_not_see('Menu content')


async def test_click_on_menu_item_text_opens_its_submenu(user: User) -> None:
    @ui.page('/')
    def page():
        with ui.dropdown_button('Dropdown'):
            with ui.button():
                ui.label('Anchor')
                ui.label('Stop').on('click.stop', lambda: None)
                with ui.menu():
                    with ui.menu_item('Menu content', auto_close=False):
                        with ui.menu().props('auto-close'):
                            ui.item('Submenu content')

    await user.open('/')
    user.find('Dropdown').click()
    user.find('Stop').click()
    await user.should_not_see('Menu content')
    user.find('Anchor').click()
    await user.should_see('Menu content')
    await user.should_not_see('Submenu content')
    user.find('Menu content').click()
    await user.should_see('Submenu content')
    user.find('Submenu content').click()  # "auto-close" closes the menus and the dropdown button around the submenu
    await user.should_not_see('Anchor')
    user.find('Dropdown').click()
    await user.should_not_see('Menu content')


@pytest.mark.parametrize('event', ['contextmenu', 'contextmenu.prevent'])
@pytest.mark.parametrize('create_menu', [ui.context_menu, lambda: ui.menu().props('context-menu')])
async def test_context_menu_opens_only_on_context_click(user: User, create_menu: Callable, event: str) -> None:
    @ui.page('/')
    def page():
        with ui.card():
            ui.label('Anchor')
            with create_menu():
                ui.menu_item('Menu content')

    await user.open('/')
    await user.should_not_see('Menu content')
    user.find('Anchor').click()
    await user.should_not_see('Menu content')
    user.find('Anchor').trigger(event)
    await user.should_see('Menu content')
    user.find(ui.menu_item).click()
    await user.should_not_see('Menu content')


@pytest.mark.parametrize('stepper_props, step_props, expected_value', [
    ('', '', 'One'),  # QStepper has no header navigation by default
    ('header-nav', '', 'Two'),
    ('header-nav', 'header-nav=false', 'One'),
])
async def test_clicking_a_step_header_selects_it(user: User,
                                                 stepper_props: str, step_props: str, expected_value: str) -> None:
    stepper: ui.stepper

    @ui.page('/')
    def page():
        nonlocal stepper
        with ui.stepper().props(stepper_props) as stepper:
            with ui.step('One'):
                ui.label('First step')
            with ui.step('Two', title='Second').props(step_props):
                ui.label('Second step')

    await user.open('/')
    user.find('Second').click()
    assert stepper.value == expected_value


@pytest.mark.parametrize('container, item', [(ui.stepper, ui.step), (ui.carousel, ui.carousel_slide)])
@pytest.mark.parametrize('infinite', [False, True])
async def test_next_and_previous_skip_disabled_steps_and_slides(user: User,
                                                                container: type, item: type, infinite: bool) -> None:
    parent: ui.stepper | ui.carousel

    @ui.page('/')
    def page():
        nonlocal parent
        with container().props('infinite' if infinite else '') as parent:
            with item('one'):
                ui.label('Content one')
                ui.button('Next', on_click=parent.next)
                ui.button('Previous', on_click=parent.previous)
            with item('two').disable():
                ui.label('Content two')
            with item('three'):
                ui.label('Content three')
                ui.button('Next', on_click=parent.next)
                ui.button('Previous', on_click=parent.previous)

    await user.open('/')
    await user.should_see('Content one')
    await user.should_not_see('Content three')
    user.find('Next').click()
    await user.should_see('Content three')
    await user.should_not_see('Content one')
    await user.should_not_see('Content two')
    user.find('Next').click()
    if infinite:
        await user.should_see('Content one')
    else:
        await user.should_see('Content three')
    user.find('Previous').click()
    if infinite:
        await user.should_see('Content three')
    else:
        await user.should_see('Content one')
    parent.value = 'unknown'
    parent.previous()
    await user.should_not_see('Content one')
    await user.should_not_see('Content three')
    parent.next()
    await user.should_see('Content one')


async def test_expansion_group_closes_the_other_expansions(user: User) -> None:
    one: ui.expansion
    two: ui.expansion
    disabled: ui.expansion

    @ui.page('/')
    def page():
        nonlocal one, two, disabled
        one = ui.expansion('One', group='g')
        two = ui.expansion('Two', group='g')
        disabled = ui.expansion('Disabled', group='g', value=True)
        disabled.disable()

    await user.open('/')
    user.find('One').click()
    assert one.value is True and two.value is False
    user.find('Two').click()
    assert one.value is False and two.value is True
    assert disabled.value is True


@pytest.mark.parametrize('kind', [ui.checkbox, ui.switch, ui.expansion, ui.fab, ui.dropdown_button])
async def test_toggle_elements_on_click(user: User, kind: type) -> None:
    @ui.page('/')
    def page():
        element = (ui.fab('sym-o-home', label='my element') if kind is ui.fab else kind('my element')) \
            .on_value_change(lambda e: ui.notify(f'Changed: {e.value}')) \
            .on('click', lambda e: ui.notify(f'Clicked: {e.sender.value}'))
        ui.label().bind_text_from(element, 'value', lambda v: 'enabled' if v else 'disabled')

    await user.open('/')
    await user.should_see('disabled')

    user.find('element').click()
    await user.should_see('enabled')
    await user.should_see('Changed: True')
    await user.should_see(f'Clicked: {kind is not ui.dropdown_button}')  # the dropdown button opens after the click

    user.find('element').click()
    await user.should_see('disabled')
    await user.should_see('Changed: False')
    await user.should_see(f'Clicked: {kind is ui.dropdown_button}')


@pytest.mark.parametrize('kind', [ui.input, ui.editor, ui.codemirror, ui.date_input, ui.time_input, ui.color_input])
async def test_input(user: User, kind: type) -> None:
    @ui.page('/')
    def page():
        element = kind(on_change=lambda e: ui.notify(f'Changed: {e.value}'))
        ui.label().bind_text_from(element, 'value', lambda v: f'Value: {v}')

    await user.open('/')
    await user.should_see('Value: ')

    user.find(kind).type('Hello')
    await user.should_see('Value: Hello')
    await user.should_see('Changed: Hello')

    user.find(kind).type(' World')
    await user.should_see('Value: Hello World')
    await user.should_see('Changed: Hello World')

    user.find(kind).clear()
    user.find(kind).type('Test')
    await user.should_see('Value: Test')
    await user.should_see('Changed: Test')


async def test_type_number(user: User) -> None:
    @ui.page('/')
    def page():
        number = ui.number()
        ui.label().bind_text_from(number, 'value', lambda v: f'Value: {v}')

    await user.open('/')

    user.find(ui.number).type('4')
    await user.should_see('Value: 4.0')

    user.find(ui.number).type('2')
    await user.should_see('Value: 42.0')

    user.find(ui.number).clear()
    user.find(ui.number).type('7')
    await user.should_see('Value: 7.0')

    user.find(ui.number).type('.5')
    await user.should_see('Value: 7.5')


async def test_name_property(user: User) -> None:
    @ui.page('/')
    def page():
        ui.icon('sym-o-home')
        ui.chat_message('Hello NiceGUI!', name='my chat partner')

        with ui.carousel():
            with ui.carousel_slide(name='first slide'):
                ui.label('one')
            with ui.carousel_slide(name='second slide'):
                ui.label('two')

        with ui.tabs():
            ui.tab(name='home tab', label='Home', icon='home')
            ui.tab(name='about tab', label='About', icon='info')

        with ui.stepper():
            with ui.step(name='step 1'):
                ui.label('Make a plan')

    await user.open('/')

    # name is visible for icon and chat message
    await user.should_see('sym-o-home')
    await user.should_see('my chat partner')

    # name is purely internal to the carousel, tabs and stepper
    await user.should_not_see('first slide')
    await user.should_not_see('second slide')
    await user.should_not_see('home tab')
    await user.should_not_see('about tab')
    await user.should_see('step 1')  # a step renders its title, which defaults to its name


async def test_secondary_texts_are_visible(user: User) -> None:
    @ui.page('/')
    def page():
        with ui.timeline():
            ui.timeline_entry('Entry body', title='Entry title', subtitle='Entry subtitle')
            ui.timeline_entry('Heading body', title='Heading title', subtitle='Heading subtitle', heading=True)
        ui.expansion('Expansion', caption='Expansion caption')
        ui.chat_message('Hello', stamp='just now')
        ui.table(rows=[], title='Table title')
        ui.input(value='example', prefix='https://', suffix='.com')
        ui.number(value=42, prefix='~', suffix='kg')

    await user.open('/')
    for text in ['Entry title', 'Entry subtitle', 'Entry body', 'Heading body', 'Expansion caption',
                 'just now', 'Table title', 'https://', '.com', '~', 'kg']:
        await user.should_see(text)
    await user.should_not_see('Heading title')
    await user.should_not_see('Heading subtitle')


async def test_should_not_see(user: User) -> None:
    @ui.page('/')
    def page():
        ui.label('Hello')

    await user.open('/')
    await user.should_not_see('World')
    await user.should_see('Hello')


async def test_should_not_see_notification(user: User) -> None:
    @ui.page('/')
    def page():
        ui.button('Notify', on_click=lambda: ui.notification('Hello'))

    await user.open('/')
    await user.should_not_see('Hello')
    user.find('Notify').click()
    await user.should_see('Hello')
    with pytest.raises(AssertionError):
        await user.should_not_see('Hello')
    user.find('Hello').trigger('dismiss')
    await user.should_not_see('Hello')


@pytest.mark.parametrize('event, modifier', [('keydown.enter', ''), ('keydown.enter', '.prevent'), ('my-event', '')])
async def test_trigger_event(user: User, event: str, modifier: str) -> None:
    @ui.page('/')
    def page():
        ui.input().on(event + modifier, lambda: ui.notify(f'{event} triggered'))

    await user.open('/')
    user.find(ui.input).trigger(event)
    await user.should_see(f'{event} triggered')


@pytest.mark.parametrize('args_value,expected', [
    ({'clientX': 100, 'clientY': 200}, "{'clientX': 100, 'clientY': 200}"),
    (False, 'False'),
    (True, 'True'),
    (0, '0'),
    (42, '42'),
    (-17, '-17'),
    (3.14, '3.14'),
    ('', "''"),
    ('hello', "'hello'"),
    ([], '[]'),
    ([1, 2, 3], '[1, 2, 3]'),
    ({}, '{}'),
    ({'nested': {'key': 'value'}}, "{'nested': {'key': 'value'}}"),
    (None, '{}'),
])
async def test_trigger_with_event_arguments(user: User, args_value: Any, expected: str) -> None:
    @ui.page('/')
    def page():
        ui.button('Click').on('click', lambda e: ui.notify(f'{e.args!r}'))

    await user.open('/')
    user.find('Click').trigger('click', args=args_value)
    await user.should_see(expected)


async def test_click_link(user: User) -> None:
    @ui.page('/')
    def page():
        ui.link('go to other', '/other').on('click', lambda: ui.notify('Link clicked'))

    @ui.page('/other')
    def other():
        ui.label('Other page')

    await user.open('/')
    user.find('go to other').click()
    await user.should_see('Link clicked')
    await user.should_see('Other page')


async def test_kind_content_marker_combinations(user: User) -> None:
    @ui.page('/')
    def page():
        ui.label('One')
        ui.button('Two')
        ui.button('Three').mark('three')

    await user.open('/')
    await user.should_see(content='One')
    await user.should_see(kind=ui.button)
    await user.should_see(kind=ui.button, content='Two')
    with pytest.raises(AssertionError):
        await user.should_see(kind=ui.button, content='One')
    await user.should_see(marker='three')
    await user.should_see(kind=ui.button, marker='three')
    with pytest.raises(AssertionError):
        await user.should_see(marker='three', content='One')


async def test_page_to_string_output_used_in_error_messages(user: User) -> None:
    @ui.page('/')
    def page():
        ui.label('Hello').mark('first')
        with ui.row():
            with ui.column():
                ui.button('World').mark('second')
                ui.icon('thumbs-up').mark('third')
        ui.avatar('star')
        ui.input('some input', placeholder='type here', value='typed')
        ui.markdown('''## Markdown
                    - A
                    - B
                    - C
                    ''')
        with ui.card().tight():
            ui.image('/image.jpg')

    await user.open('/')
    output = str(user.current_layout)
    pattern = textwrap.dedent(r'''
        q-layout
         q-page-container
          q-page
           div
            Label \[markers=first, text=Hello\]
            Row
             Column
              Button \[markers=second, label=World\]
              Icon \[markers=third, name=thumbs-up\]
            Avatar \[icon=star\]
            Input \[value=typed, label=some input, for=ng-10, placeholder=type here, type=text\]
            Markdown \[content=\#\# Markdown..., sanitize=True, resource-name=[^\]]+\]
            Card
             Image \[src=/image.jpg\]
    ''').strip()
    assert re.fullmatch(pattern, output) is not None


async def test_combined_filter_parameters(user: User) -> None:
    @ui.page('/')
    def page():
        ui.input(placeholder='x', value='y')

    await user.open('/')
    await user.should_see('x')
    await user.should_see('y')
    await user.should_not_see('x y')


async def test_typing(user: User) -> None:
    @ui.page('/')
    def page():
        with ui.card().mark('container'):
            ui.label('Hello!')
            ui.button('World!')

    await user.open('/')
    # We have not yet found a way to test the typing suggestions automatically.
    # To test, hover over the variable and verify that your IDE infers the correct type.
    _ = user.find(kind=ui.label).elements  # Set[ui.label]
    _ = user.find(ui.label).elements  # Set[ui.label]
    _ = user.find('World').elements  # Set[ui.element]
    _ = user.find('Hello').elements  # Set[ui.element]
    _ = user.find('!').elements  # Set[ui.element]

    with user.scope(kind=ui.card) as _:  # ui.card
        pass
    with user.scope(ui.card) as _:  # ui.card
        pass
    with user.scope(marker='container') as _:  # ui.element
        pass
    with user.scope('container') as _:  # ui.element
        pass


async def test_select(user: User) -> None:
    @ui.page('/')
    def page():
        ui.select(options=['A', 'B', 'C'], on_change=lambda e: ui.notify(f'Value: {e.value}'))

    await user.open('/')
    await user.should_not_see('A')
    await user.should_not_see('B')
    await user.should_not_see('C')
    user.find(ui.select).click()
    await user.should_see('B')
    await user.should_see('C')
    user.find('A').click()
    await user.should_see('Value: A')
    await user.should_see('A')
    await user.should_not_see('B')
    await user.should_not_see('C')


@pytest.mark.parametrize('kind', [ui.select, ui.radio, ui.toggle])
@pytest.mark.parametrize('options, label, value', [
    (['A', 'B'], 'B', 'B'),
    ([1, 2], '2', 2),
    ({'a': 'A', 'b': 'B'}, 'B', 'b'),
    ({'a': 1, 'b': 2}, '2', 'b'),
])
async def test_choosing_option_by_label(user: User, kind: type, options: list | dict, label: str, value: Any) -> None:
    @ui.page('/')
    def page():
        element = kind(options)
        ui.label().bind_text_from(element, 'value', lambda x: f'Value: {x!r}')

    await user.open('/')
    if kind is ui.select:
        user.find(ui.select).click()
    user.find(label).click()
    await user.should_see(f'Value: {value!r}')


async def test_select_from_dict(user: User) -> None:
    @ui.page('/')
    def page():
        ui.select(options={'value A': 'label A', 'value B': 'label B', 'value C': 'label C'},
                  on_change=lambda e: ui.notify(f'Notify: {e.value}'))

    await user.open('/')
    await user.should_not_see('label A')
    await user.should_not_see('label B')
    await user.should_not_see('label C')

    user.find(ui.select).click()
    await user.should_see('label A')
    await user.should_see('label B')
    await user.should_see('label C')

    user.find('label A').click()
    await user.should_see('Notify: value A')


async def test_select_multiple_from_dict(user: User) -> None:
    @ui.page('/')
    def page():
        ui.select(options={'value A': 'label A', 'value B': 'label B', 'value C': 'label C'},
                  multiple=True, on_change=lambda e: ui.notify(f'Notify: {e.value}'))

    await user.open('/')
    await user.should_not_see('label A')
    await user.should_not_see('label B')
    await user.should_not_see('label C')

    user.find(ui.select).click()
    await user.should_see('label A')
    await user.should_see('label B')
    await user.should_see('label C')

    user.find('label A').click()
    await user.should_see("Notify: ['value A']")

    user.find('label B').click()
    await user.should_see("Notify: ['value A', 'value B']")


async def test_select_multiple_values(user: User):
    select: ui.select

    @ui.page('/')
    def page():
        nonlocal select
        select = ui.select(['A', 'B'], value='A',
                           multiple=True, on_change=lambda e: ui.notify(f'Notify: {e.value}'))
        ui.label().bind_text_from(select, 'value', backward=lambda v: f'value = {v}')

    await user.open('/')
    await user.should_see("value = ['A']")

    user.find(ui.select).click()
    user.find('B').click()
    await user.should_see("Notify: ['A', 'B']")
    await user.should_see("value = ['A', 'B']")
    assert select.value == ['A', 'B']

    user.find('A').click()
    await user.should_see("Notify: ['B']")
    await user.should_see("value = ['B']")
    assert select.value == ['B']


async def test_select_keeps_value_when_toggling_popup(user: User):
    @ui.page('/')
    def page():
        s = ui.select(['Apple', 'Banana', 'Cherry'], label='Fruit', value='Apple')
        ui.label().bind_text_from(s, 'is_showing_popup', lambda v: 'open' if v else 'closed')
        ui.label().bind_text_from(s, 'value', lambda v: f'value = {v}')

    await user.open('/')
    one = user.find('Fruit')
    await user.should_see('closed')
    await user.should_see('value = Apple')

    one.click()
    await user.should_see('open')
    await user.should_see('value = Apple')

    one.click()
    await user.should_see('closed')
    await user.should_see('value = Apple')


async def test_select_none_value(user: User) -> None:
    @ui.page('/')
    def _():
        select = ui.select({'a': 'A', None: 'B'}, value=None)
        ui.label().bind_text_from(select, 'value', lambda v: f'Value: {v}')

    await user.open('/')
    user.find(ui.select).click()
    user.find('A').click()
    await user.should_see('Value: a')

    user.find(ui.select).click()
    user.find('B').click()
    await user.should_see('Value: None')


async def test_select_click_handler(user: User) -> None:
    clicks = []

    @ui.page('/')
    def _():
        with ui.card().on('click', lambda: clicks.append('card')):
            ui.select(['A', 'B', 'C']).on('click', lambda: clicks.append('select'))

    await user.open('/')
    user.find(ui.select).click()
    assert clicks == ['select', 'card'], 'Opening select should fire click handler'

    user.find('B').click()
    assert clicks == ['select', 'card'], 'Clicking option should not fire click handler'

    user.find(ui.select).click()
    assert clicks == ['select', 'card'] * 2, 'Opening select should fire click handler again'

    user.find(ui.select).click()
    assert clicks == ['select', 'card'] * 3, 'Closing select should fire click handler'


async def test_upload_table(user: User) -> None:
    @ui.page('/')
    def page():
        async def receive_file(e: events.UploadEventArguments) -> None:
            reader = csv.DictReader((await e.file.text()).splitlines())
            ui.table(columns=[{'name': h, 'label': h.capitalize(), 'field': h} for h in reader.fieldnames or []],
                     rows=list(reader))
        ui.upload(on_upload=receive_file)

    await user.open('/')
    upload = user.find(ui.upload).elements.pop()
    await upload.handle_uploads([ui.upload.SmallFileUpload('data.csv', 'text/csv', b'name,age\nAlice,30\nBob,28')])
    await user.should_see(ui.table)
    table = user.find(ui.table).elements.pop()
    assert table.columns == [
        {'name': 'name', 'label': 'Name', 'field': 'name'},
        {'name': 'age', 'label': 'Age', 'field': 'age'},
    ]
    assert table.rows == [
        {'name': 'Alice', 'age': '30'},
        {'name': 'Bob', 'age': '28'},
    ]


@pytest.mark.parametrize('data', ['/data', b'Hello'])
async def test_download_file(user: User, data: str | bytes) -> None:
    @app.get('/data')
    def get_data() -> PlainTextResponse:
        return PlainTextResponse('Hello')

    @ui.page('/')
    def page():
        if isinstance(data, str):
            ui.button('Download', on_click=lambda: ui.download.from_url(data))
        else:
            ui.button('Download', on_click=lambda: ui.download.content(data))

    await user.open('/')
    assert len(user.download.http_responses) == 0
    user.find('Download').click()
    response = await user.download.next()
    assert len(user.download.http_responses) == 1
    assert response.status_code == 200
    assert response.text == 'Hello'


async def test_validation(user: User) -> None:
    @ui.page('/')
    def page():
        ui.input('Number', validation={'Not a number': lambda value: value.isnumeric()})

    await user.open('/')
    await user.should_not_see('Not a number')
    user.find(ui.input).type('some invalid entry')
    await user.should_see('Not a number')


@pytest.mark.parametrize('value, expected_value', [
    ('a', 'apple'),
    ('A', 'Apple'),  # the match is case-insensitive, but the typed text is kept
    ('AP', 'APple'),
    ('x', 'x'),
    ('', ''),
    (None, None),
])
async def test_trigger_autocomplete(user: User, value: Any, expected_value: Any) -> None:
    @ui.page('/')
    def page():
        fruit = ui.input(label='fruit', value=value, autocomplete=['apple', 'banana', 'cherry'])
        ui.label().bind_text_from(fruit, 'value', lambda value: f'value: {value!r}')

    await user.open('/')
    await user.should_see(f'value: {value!r}')
    user.find('fruit').trigger('keydown.tab')
    await user.should_see(f'value: {expected_value!r}')


async def test_seeing_invisible_elements(user: User) -> None:
    @ui.page('/')
    def page():
        checkbox = ui.checkbox('Check')
        ui.label('Label A').bind_visibility_from(checkbox, 'value')
        ui.label('Label B').bind_visibility_from(checkbox, 'value', value=False)
        with ui.card().bind_visibility_from(checkbox, 'value'):
            ui.label('Label C')

    await user.open('/')
    await user.should_not_see('Label A')
    await user.should_see('Label B')
    await user.should_not_see('Label C')

    user.find('Check').click()
    await user.should_see('Label A')
    await user.should_not_see('Label B')
    await user.should_see('Label C')


async def test_finding_invisible_elements(user: User) -> None:
    button: ui.button

    @ui.page('/')
    def page():
        nonlocal button
        button = ui.button('click me', on_click=lambda: ui.label('clicked'))
        button.visible = False

    await user.open('/')
    with pytest.raises(AssertionError):
        user.find('click me').click()

    button.visible = True
    user.find('click me').click()
    await user.should_see('clicked')


async def test_page_to_string_output_for_invisible_elements(user: User) -> None:
    @ui.page('/')
    def page():
        ui.label('Visible')
        ui.label('Hidden').set_visibility(False)

    await user.open('/')
    output = str(user.current_layout)
    assert output == textwrap.dedent('''
        q-layout
         q-page-container
          q-page
           div
            Label [text=Visible]
            Label [text=Hidden, visible=False]
    ''').strip()


async def test_typing_to_disabled_element(user: User) -> None:
    initial_value = 'Hello first'
    given_new_input = 'Hello second'

    target: ui.input

    @ui.page('/')
    def page():
        nonlocal target
        target = ui.input(value=initial_value)
        target.disable()

    await user.open('/')
    user.find(initial_value).type(given_new_input)

    assert target.value == initial_value
    await user.should_see(initial_value)
    await user.should_not_see(given_new_input)


async def test_clearing_disabled_element(user: User) -> None:
    initial_value = 'Cannot clear this'
    target: ui.input

    @ui.page('/')
    def page():
        nonlocal target
        target = ui.input(value=initial_value)
        target.disable()

    await user.open('/')
    user.find(ui.input).clear()

    assert target.value == initial_value
    await user.should_see(initial_value)


@pytest.mark.parametrize('kind, initial, expected', [
    (ui.input, 'abc', ''),
    (ui.textarea, 'abc', ''),
    (ui.date_input, '2025-01-01', ''),
    (ui.time_input, '12:00', ''),
    (ui.color_input, '#ff0000', ''),
    (ui.editor, 'abc', ''),
    (ui.codemirror, 'abc', ''),
    (ui.input_chips, ['A', 'B'], []),
])
async def test_clearing_value_elements(user: User, kind: type[ValueElement[Any]], initial: Any, expected: Any) -> None:
    @ui.page('/')
    def page():
        kind(value=initial)

    await user.open('/')
    user.find(kind).clear()
    assert next(iter(user.find(kind).elements)).value == expected


async def test_clearing_multiple_selection(user: User) -> None:
    @ui.page('/')
    def page():
        ui.select(['A', 'B', 'C'], multiple=True, value=['A', 'B'],
                  on_change=lambda e: ui.notify(f'Changed: {e.value}'))

    await user.open('/')
    await user.should_see('A')

    user.find(ui.select).clear()
    await user.should_see('Changed: []')
    await user.should_not_see('A')

    user.find(ui.select).click()
    user.find('C').click()
    await user.should_see("Changed: ['C']")

    select = next(iter(user.find(ui.select).elements))
    select.value = None
    assert select.value == []


async def test_drawer(user: User):
    @ui.page('/')
    def test_page():
        with ui.left_drawer() as drawer:
            ui.label('Hello')
        ui.label().bind_text_from(drawer, 'value', lambda v: f'Drawer: {v}')

    await user.open('/')
    await user.should_see('Hello')
    await user.should_see('Drawer: True')


async def test_run_javascript(user: User):
    @ui.page('/')
    async def page():
        await ui.context.client.connected()
        ui.run_javascript('Math.sqrt(1764)')  # un-awaited
        date = await ui.run_javascript('Math.sqrt(1764)')
        ui.label(date)

    matches: list[re.Match] = []

    def sqrt(match: re.Match) -> float:
        matches.append(match)
        return int(match.group(1))**0.5
    user.javascript_rules[re.compile(r'Math.sqrt\((\d+)\)')] = sqrt
    await user.open('/')
    await user.should_see('42')
    assert len(matches) == 2, 'the rule should also see the un-awaited call'


async def test_context_manager(user: User) -> None:
    @ui.page('/')
    def page():
        ui.button('click me')

    await user.open('/')
    with user:
        elements = list(ElementFilter(kind=ui.button))
    assert len(elements) == 1 and isinstance(elements[0], ui.button)


@pytest.mark.parametrize('with_handler', [False, True])
async def test_tree_with_labels(user: User, with_handler: bool) -> None:
    tree: ui.tree
    expansions: list[list[str]] = []

    @ui.page('/')
    def page():
        nonlocal tree
        tree = ui.tree([
            {'name': 'A', 'children': [
                {'name': 'A1'},
                {'name': 'A2', 'children': [
                    {'name': 'A21'},
                    {'name': 'A22'},
                ]},
                {'name': 'A3', 'children': [{'name': 'A31'}], 'expandable': False},
            ]},
        ], node_key='name', label_key='name', on_expand=(lambda e: expansions.append(e.value)) if with_handler else None)

    await user.open('/')
    await user.should_see('A')
    await user.should_not_see('A1')
    await user.should_not_see('A2')

    user.find('A').click()
    await user.should_see('A1')
    await user.should_see('A2')
    await user.should_not_see('A21')
    await user.should_not_see('A22')

    user.find('A2').click()
    await user.should_see('A21')
    await user.should_see('A22')

    user.find('A21').click()  # a leaf cannot be expanded
    await user.should_see('A21')
    await user.should_see('A22')

    user.find('A3').click()  # a non-expandable node cannot be expanded
    await user.should_not_see('A31')

    user.find('A').click()
    await user.should_not_see('A1')
    await user.should_not_see('A21')
    await user.should_not_see('A22')
    assert expansions == ([['A'], ['A', 'A2'], ['A2']] if with_handler else [])

    tree.expand()
    await user.should_see('A21')
    await user.should_see('A22')

    tree.collapse()
    await user.should_not_see('A1')
    await user.should_not_see('A21')
    await user.should_not_see('A22')


async def test_tree_with_accordion(user: User) -> None:
    expansions: list[list[str]] = []

    @ui.page('/')
    def page():
        ui.tree([
            {'id': 'A', 'children': [
                {'id': 'A1', 'children': [{'id': 'A11', 'children': None}]},
                {'id': 'A2', 'children': [{'id': 'A21'}]},
                {'id': 'A3', 'children': [{'id': 'A31'}], 'expandable': False},
            ]},
            {'id': 'B', 'children': [{'id': 'B1'}]},
        ], label_key='id', on_expand=lambda e: expansions.append(e.value)).props('accordion').expand(['A3'])

    await user.open('/')
    user.find('A').click()
    user.find('A1').click()
    user.find('A2').click()  # collapses its sibling A1, but neither its parent A nor the non-expandable A3
    await user.should_see('A21')
    await user.should_see('A31')
    await user.should_not_see('A11')
    user.find('B').click()  # collapses its sibling A and thereby hides A2
    await user.should_see('B1')
    await user.should_not_see('A2')
    assert expansions == [['A3', 'A'], ['A3', 'A', 'A1'], ['A3', 'A', 'A2'], ['A3', 'A2', 'B']]


@pytest.mark.parametrize('no_selection_unset', [False, True])
async def test_tree_with_selection(user: User, no_selection_unset: bool) -> None:
    selections: list[str | None] = []

    @ui.page('/')
    def page():
        ui.tree([
            {'id': 'A', 'children': [{'id': 'A1'}]},
            {'id': 'B', 'disabled': True},
            {'id': 'C', 'children': [{'id': 'C1'}], 'selectable': False},
        ], label_key='id', on_select=lambda e: selections.append(e.value)) \
            .props('no-selection-unset' if no_selection_unset else '')

    await user.open('/')
    user.find('A').click()
    await user.should_not_see('A1')  # a label click selects instead of expanding
    user.find('B').click()  # a disabled node cannot be selected
    user.find('C').click()  # a non-selectable node expands instead
    await user.should_see('C1')
    user.find('A').click()
    assert selections == (['A'] if no_selection_unset else ['A', None])


@pytest.mark.order(1)
async def test_module_import_isolation_first_test(user: User, tmp_path) -> None:  # pylint: disable=unused-argument
    """First test that imports a module with @ui.page() - should not be there in the next test.

    See https://github.com/zauberzeug/nicegui/pull/5300.
    """
    (tmp_path / 'test_isolation_module.py').write_text(textwrap.dedent('''\
        from nicegui import ui

        value = "from_first_test"

        @ui.page('/test_isolation')
        def test_page():
            ui.label('Test isolation page from first test')
    '''))

    sys.path.insert(0, str(tmp_path))
    import test_isolation_module  # type: ignore[import-not-found]  # noqa: F401
    assert 'test_isolation_module' in sys.modules
    assert sys.modules['test_isolation_module'].value == 'from_first_test'


@pytest.mark.order(2)
async def test_module_import_isolation_second_test(user: User, tmp_path) -> None:  # pylint: disable=unused-argument
    """Second test that should have a clean sys.modules without imports from previous test.

    See https://github.com/zauberzeug/nicegui/pull/5300.
    """
    assert 'test_isolation_module' not in sys.modules, \
        'test_isolation_module from previous test should not be in sys.modules'


async def test_storage_tab_persists_across_navigation(user: User) -> None:
    @ui.page('/')
    def root() -> None:
        ui.button('Write value', on_click=lambda: app.storage.tab.update(value='ABC'))

    @ui.page('/other')
    def other() -> None:
        ui.button('Read value', on_click=lambda: ui.notify(app.storage.tab['value']))

    await user.open('/')
    user.find('Write value').click()

    await user.open('/other')
    user.find('Read value').click()
    await user.should_see('ABC')


async def test_switching_tabs(user: User) -> None:
    @ui.page('/')
    def _():
        with ui.tabs(on_change=lambda e: ui.notify(f'Switching to {e.value}')):
            ui.tab('A')
            with ui.tab('B'):
                ui.badge('new')

    await user.open('/')
    user.find('A').click()
    await user.should_see('Switching to A')
    user.find('new').click()
    await user.should_see('Switching to B')


async def test_switching_tabs_wrapped_in_row(user: User) -> None:
    @ui.page('/')
    def _():
        with ui.tabs(on_change=lambda e: ui.notify(f'Switching to {e.value}')):
            with ui.row():
                ui.tab('A')
                ui.tab('B')

    await user.open('/')
    user.find('A').click()
    await user.should_see('Switching to A')


async def test_tab_click_handler(user: User) -> None:
    @ui.page('/')
    def _():
        with ui.tabs():
            ui.tab('A').on('click', lambda: ui.notify('A clicked'))
            ui.tab('B')

    await user.open('/')
    user.find('A').click()
    await user.should_see('A clicked')


async def test_clearing_container_with_button_inside(user: User) -> None:
    @ui.page('/')
    def page():
        container = ui.row()

        def rebuild():
            with container.clear():
                ui.button('click me') \
                    .on('click', lambda: ui.notify('First handler')) \
                    .on('click', rebuild) \
                    .on('click', lambda: ui.notify('Last handler'))

        rebuild()

    await user.open('/')
    user.find('click me').click()
    await user.should_see('First handler')
    await user.should_see('click me')
    await user.should_not_see('Last handler')


@pytest.mark.parametrize('event, interact', [
    ('click', lambda user: user.find('Target').click()),
    ('keydown.enter', lambda user: user.find('Target').trigger('keydown.enter')),
])
async def test_adding_listener_inside_event_handler(user: User, event: str, interact: Callable[[User], Any]) -> None:
    calls: list[str] = []

    @ui.page('/')
    def page():
        button = ui.button('Target')

        def first():
            calls.append('first')
            if len(calls) == 1:
                button.on(event, lambda: calls.append('second'))

        button.on(event, first)
        button.on(event, lambda: calls.append('existing'))

    await user.open('/')
    interact(user)
    assert calls == ['first', 'existing']
    interact(user)
    assert calls == ['first', 'existing', 'first', 'existing', 'second']


async def test_scoped_search_for_elements(user: User) -> None:
    @ui.page('/')
    def page():
        with ui.card().mark('scope-card left'):
            ui.label('Scope').mark('scope-title left')
            ui.button('Shared Action Left').mark('duplicate-button')
            ui.input('duplicated').mark('duplicated-marker')

        with ui.card().mark('scope-card right'):
            ui.label('Scope').mark('scope-title right')
            ui.button('Shared Action Right').mark('duplicate-button')
            ui.input('duplicated').mark('duplicated-marker')

    await user.open('/')
    # Without a scope, both cards are searched, so the duplicated markers and content are all visible.
    await user.should_see(marker='duplicate-button', content='Shared Action Left')
    await user.should_see(marker='duplicate-button', content='Shared Action Right')
    assert len(user.find(marker='duplicated-marker').elements) == 2

    # `user.scope(...)` limits every lookup inside the block to the entered element.
    with user.scope(marker='scope-card left'):
        await user.should_see(marker='duplicate-button', content='Shared Action Left')
        await user.should_see(marker='scope-title left')
        await user.should_not_see(marker='duplicate-button', content='Shared Action Right')
        await user.should_not_see(marker='scope-title right')
        assert len(user.find(marker='duplicated-marker').elements) == 1

    # Outside the block the search is global again.
    assert len(user.find(marker='duplicated-marker').elements) == 2


async def test_scope_requires_exactly_one_match(user: User) -> None:
    @ui.page('/')
    def page():
        ui.button('A').mark('dup')
        ui.button('B').mark('dup')

    await user.open('/')
    with pytest.raises(AssertionError):
        with user.scope(marker='dup'):
            pass


async def test_scope_restored_after_exception(user: User) -> None:
    @ui.page('/')
    def page():
        with ui.card().mark('card'):
            ui.button('inside').mark('dup')
        ui.button('outside').mark('dup')

    await user.open('/')
    with pytest.raises(RuntimeError):
        with user.scope(marker='card'):
            raise RuntimeError('boom')
    # The scope must be restored even when the block raises: the search is global again.
    assert len(user.find(marker='dup').elements) == 2


async def test_nested_scope(user: User) -> None:
    @ui.page('/')
    def page():
        with ui.card().mark('outer'):
            ui.button('outer button').mark('btn')
            with ui.card().mark('inner'):
                ui.button('inner button').mark('btn')

    await user.open('/')
    with user.scope(marker='outer'):
        assert len(user.find(marker='btn').elements) == 2
        with user.scope(marker='inner'):
            await user.should_see(content='inner button')
            await user.should_not_see(content='outer button')
            assert len(user.find(marker='btn').elements) == 1
        # Back in the outer scope, both buttons are visible again.
        assert len(user.find(marker='btn').elements) == 2


async def test_scope_is_task_local(user: User) -> None:
    @ui.page('/')
    def page():
        with ui.card().mark('left'):
            ui.button('L').mark('dup')
        with ui.card().mark('right'):
            ui.button('R').mark('dup')

    await user.open('/')

    parent_in_scope = asyncio.Event()

    async def other() -> int:
        await parent_in_scope.wait()  # run while the sibling task is inside its scope
        (right,) = user.find(marker='right').elements
        with right:
            # This task never entered `user.scope()`, so even though the sibling task is
            # currently scoped to the left card, its lookups must still cover the whole page.
            return len(user.find(marker='dup').elements)

    task = asyncio.create_task(other())
    with user.scope(marker='left'):
        assert len(user.find(marker='dup').elements) == 1
        parent_in_scope.set()
        other_count = await task  # awaited inside the scope, so the scope is still active
    assert other_count == 2


async def test_scope_does_not_reach_into_new_tasks(user: User) -> None:
    @ui.page('/')
    def page():
        with ui.card().mark('left'):
            ui.button('L').mark('dup')
        with ui.card().mark('right'):
            ui.button('R').mark('dup')

    await user.open('/')

    async def count() -> int:
        return len(user.find(marker='dup').elements)

    with user.scope(marker='left'):
        assert len(user.find(marker='dup').elements) == 1
        # A task created inside the block runs unscoped, because the scope is stored per task.
        assert await asyncio.create_task(count()) == 2


async def test_scope_ignores_manual_element_context(user: User) -> None:
    @ui.page('/')
    def page():
        with ui.card().mark('scoped'):
            ui.button('inside scoped').mark('btn')
        with ui.card().mark('other'):
            ui.button('inside other').mark('btn')

    await user.open('/')
    (other,) = user.find(marker='other').elements
    with user.scope(marker='scoped'):
        with other:
            # A manual `with other:` inside the scope block must not retarget lookups: the scope
            # stays the 'scoped' card (the element `scope()` entered), independent of the slot stack.
            await user.should_see(content='inside scoped')
            await user.should_not_see(content='inside other')
            assert len(user.find(marker='btn').elements) == 1


async def test_scope_excludes_global_notifications(user: User) -> None:
    @ui.page('/')
    def page():
        with ui.card().mark('card'):
            ui.button('Save', on_click=lambda: ui.notify('Saved'))

    await user.open('/')
    user.find('Save').click()
    with user.scope(marker='card'):
        # The notification is page-level, not a descendant of the card, so a scoped search
        # must not match it -- even though a global `should_see('Saved')` would.
        await user.should_not_see('Saved')
    await user.should_see('Saved')


async def test_scope_enters_the_element_for_building(user: User) -> None:
    @ui.page('/')
    def page():
        ui.card().mark('card')

    await user.open('/')
    with user.scope(marker='card'):
        ui.label('added inside').mark('added')
        # The label is created while the card's slot is active, so it lands inside the card
        # and the scoped lookup finds it (it would not if `scope()` stopped entering the element).
        await user.should_see(marker='added')


async def test_scope_detects_deleted_element(user: User) -> None:
    @ui.refreshable
    def card() -> None:
        with ui.card().mark('card'):
            ui.label('old value')

    @ui.page('/')
    def page():
        card()

    await user.open('/')
    with user.scope(marker='card'):
        card.refresh()
        # The entered card has been replaced, so a scoped lookup would silently find nothing.
        with pytest.raises(AssertionError, match='has been deleted'):
            await user.should_not_see('old value')


async def test_scoped_error_message(user: User) -> None:
    @ui.page('/')
    def page():
        ui.label('outside')
        with ui.card().mark('card'):
            ui.label('inside')

    await user.open('/')
    with user.scope(marker='card'):
        with pytest.raises(AssertionError, match=re.escape(textwrap.dedent('''
            expected to see at least one element with marker=outside or content=outside within Card [markers=card]:
            Card [markers=card]
             Label [text=inside]
        ''').strip())):
            await user.should_see('outside')


@pytest.mark.parametrize('default_local_scope', [False, True])
async def test_scope_searches_whole_page(user: User,
                                         default_local_scope: bool,
                                         monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(ElementFilter, 'DEFAULT_LOCAL_SCOPE', default_local_scope)

    @ui.page('/')
    def page():
        with ui.header():
            with ui.card().mark('card'):
                ui.label('in card')
        ui.label('in content')

    await user.open('/')
    await user.should_see('in card')
    with user.scope(marker='card'):
        await user.should_see('in card')
        await user.should_not_see('in content')


async def test_invalid_sub_pages_route_does_not_break_page(user: User) -> None:
    @ui.page('/')
    def page():
        try:
            ui.sub_pages({'/{x:path}': lambda: None})
        except ValueError:
            ui.label('caught')

    await user.open('/')
    await user.should_see('caught')
    assert user.client is not None
    user.client.delete()


async def test_switching_between_sub_pages(user: User) -> None:
    calls = {'index': 0, 'a': 0, 'b': 0, 'other': 0}

    @ui.page('/')
    @ui.page('/b')
    def index():
        calls['index'] += 1
        ui.label(f'Index render {calls["index"]}')
        ui.button('back', on_click=ui.navigate.back)
        ui.button('forward', on_click=ui.navigate.forward)
        ui.button('reload', on_click=ui.navigate.reload)
        ui.link('Go to "/"', '/')
        ui.link('Go to "/b"', '/b')
        ui.link('Go to "/b/"', '/b/')
        ui.link('Go to "/other"', '/other')
        ui.sub_pages({
            '/': lambda: (ui.label('Page A'), calls.update(a=calls['a'] + 1)),
            '/b': lambda: (ui.label('Page B'), calls.update(b=calls['b'] + 1)),
        })

    @ui.page('/other')
    def other_page():
        calls['other'] += 1
        ui.label('Other page')

    await user.open('/')
    await user.should_see('Page A')
    assert calls == {'index': 1, 'a': 1, 'b': 0, 'other': 0}

    user.find('Go to "/b"').click()
    await user.should_see('Page B')
    assert calls == {'index': 1, 'a': 1, 'b': 1, 'other': 0}

    user.find('back').click()
    await user.should_see('Page A')
    assert calls == {'index': 1, 'a': 2, 'b': 1, 'other': 0}

    user.find('forward').click()
    await user.should_see('Page B')
    assert calls == {'index': 1, 'a': 2, 'b': 2, 'other': 0}

    user.find('Go to "/"').click()
    await user.should_see('Page A')
    assert calls == {'index': 1, 'a': 3, 'b': 2, 'other': 0}

    user.find('Go to "/b/"').click()
    await user.should_see('Page B')
    assert calls == {'index': 1, 'a': 3, 'b': 3, 'other': 0}

    user.find('Go to "/b/"').click()
    await user.should_see('Page B')
    assert calls == {'index': 1, 'a': 3, 'b': 3, 'other': 0}, 'no rebuilding if path stays the same'

    user.find('Go to "/"').click()
    await user.should_see('Page A')
    assert calls == {'index': 1, 'a': 4, 'b': 3, 'other': 0}

    user.find('reload').click()
    await user.should_see('Index render 2')
    assert calls == {'index': 2, 'a': 5, 'b': 3, 'other': 0}, 'reload triggers a full page reload'

    user.find('Go to "/other"').click()
    await user.should_see('Other page')
    assert calls == {'index': 2, 'a': 5, 'b': 3, 'other': 1}, 'navigating to sibling page falls back to full page open'
