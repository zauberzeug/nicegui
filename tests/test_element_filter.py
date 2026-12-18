from collections.abc import Callable

import pytest

from nicegui import ElementFilter, ui
from nicegui.elements.mixins.text_element import TextElement
from nicegui.testing import User

pytestmark = pytest.mark.usefixtures('user')

# pylint: disable=missing-function-docstring


def texts(element_filter: ElementFilter) -> list[str]:
    return [element.text for element in element_filter]


async def test_find_all(user: User) -> None:
    @ui.page('/')
    def page():
        ui.button('button A')
        ui.label('label A')
        with ui.row():
            ui.button('button B')
            ui.label('label B')

        elements: list[ui.element] = list(ElementFilter())
        assert len(elements) == 8
        assert elements[0].tag == 'q-page-container'
        assert elements[1].tag == 'q-page'
        assert elements[2].classes == ['nicegui-content']
        assert elements[3].text == 'button A'  # type: ignore[attr-defined]
        assert elements[4].text == 'label A'  # type: ignore[attr-defined]
        assert elements[5].__class__ == ui.row
        assert elements[6].text == 'button B'  # type: ignore[attr-defined]
        assert elements[7].text == 'label B'  # type: ignore[attr-defined]

    await user.open('/')


async def test_find_kind(user: User):
    @ui.page('/')
    def page():
        ui.icon('home')
        ui.button('button A')
        ui.label('label A')
        ui.button('button B')
        ui.label('label B')

        assert texts(ElementFilter(kind=ui.button)) == ['button A', 'button B']
        assert texts(ElementFilter(kind=TextElement)) == ['button A', 'label A', 'button B', 'label B']

    await user.open('/')


async def test_find_content(user: User):
    @ui.page('/')
    def page():
        ui.button('button A')
        ui.label('label A')
        ui.button('button B')
        ui.label('label B')

        assert texts(ElementFilter(content='A')) == ['button A', 'label A']
        assert texts(ElementFilter(content=['A', 'butt'])) == ['button A']

    await user.open('/')


async def test_find_radio(user: User):
    @ui.page('/')
    def page():
        radio_list = ui.radio(['radio 1', 'radio 2'])
        radio_dict = ui.radio({'radio 1': 'Radio A', 'radio 2': 'Radio B'})

        assert next(iter(ElementFilter(content=['radio 1']))) is radio_list
        assert next(iter(ElementFilter(content=['Radio A']))) is radio_dict


async def test_find_toggle(user: User):
    @ui.page('/')
    def page():
        toggle_list = ui.toggle(['toggle 1', 'toggle 2'])
        toggle_dict = ui.toggle({'toggle 1': 'Toggle A', 'toggle 2': 'Toggle B'})

        assert next(iter(ElementFilter(content=['toggle 1']))) is toggle_list
        assert next(iter(ElementFilter(content=['Toggle A']))) is toggle_dict

    await user.open('/')


async def test_find_select(user: User):
    @ui.page('/')
    def page():
        select_list = ui.select(['select 1', 'select 2'])
        select_dict = ui.select({'select 1': 'Select A', 'select 2': 'Select B'})

        select_list._is_showing_popup = True  # pylint: disable=protected-access
        select_dict._is_showing_popup = True  # pylint: disable=protected-access

        assert next(iter(ElementFilter(content=['select 1']))) is select_list
        assert next(iter(ElementFilter(content=['Select A']))) is select_dict

    await user.open('/')


async def test_find_displayed_value(user: User):
    @ui.page('/')
    def page():
        number = ui.number(value=42)
        formatted_number = ui.number(value=3.1, format='%.2f')
        color_input = ui.color_input(value='#abcdef')
        date_input = ui.date_input(value='2026-09-23')
        time_input = ui.time_input(value='12:34')
        input_chips = ui.input_chips(value=['alpha', 'beta'])
        zero_radio = ui.radio([0, 1])
        zero_select = ui.select([0, 1], value=0)
        zero_number = ui.number(value=0)
        ui.linear_progress(0.66, show_value=False)
        ui.circular_progress(0.77, show_value=False)
        ui.dark_mode(True)

        assert next(iter(ElementFilter(content='42'))) is number
        assert next(iter(ElementFilter(content='3.10'))) is formatted_number
        assert next(iter(ElementFilter(content='#abcdef'))) is color_input
        assert next(iter(ElementFilter(content='2026-09-23'))) is date_input
        assert next(iter(ElementFilter(content='12:34'))) is time_input
        assert next(iter(ElementFilter(content='beta'))) is input_chips
        assert zero_radio in ElementFilter(content='0')
        assert zero_select in ElementFilter(content='0')
        assert zero_number in ElementFilter(content='0')
        assert not list(ElementFilter(content='0.66'))
        assert not list(ElementFilter(content='0.77'))
        assert not list(ElementFilter(content='True'))

    await user.open('/')


async def test_find_marker(user: User):
    @ui.page('/')
    def page():
        ui.button('button A')
        ui.button('button B').mark('important')
        ui.button('button C').mark('important ', 'foo')
        ui.button('button D').mark(' important bar')

        assert texts(ElementFilter(marker='important')) == ['button B', 'button C', 'button D']
        assert texts(ElementFilter(marker='foo')) == ['button C']
        assert texts(ElementFilter(marker='bar important')) == ['button D']
        assert texts(ElementFilter(marker='important bar')) == ['button D']

    await user.open('/')


async def test_find_within_marker(user: User):
    @ui.page('/')
    def page():
        ui.button('button A')
        ui.label('label A')
        with ui.row().mark('horizontal'):
            ui.button('button B')
            ui.label('label B')
            with ui.column().mark('vertical'):
                ui.button('button C')
                ui.label('label C')

        assert texts(ElementFilter(kind=ui.button).within(marker='horizontal')) == ['button B', 'button C']
        assert texts(ElementFilter(kind=ui.button).within(marker='horizontal vertical')) == ['button C']
        assert texts(ElementFilter(kind=ui.button).not_within(marker='horizontal')) == ['button A']
        assert texts(ElementFilter(kind=ui.button).not_within(marker='horizontal vertical')) == ['button A']

    await user.open('/')


async def test_find_within_marker2(user: User):
    @ui.page('/')
    def page():
        with ui.row().mark('a b'):
            ui.label('Label 1')
        with ui.row().mark('a'):
            ui.label('Label 2')
        ui.label('Label 3')

        assert texts(ElementFilter(kind=ui.label).within(marker='a b')) == ['Label 1']
        assert texts(ElementFilter(kind=ui.label).within(marker='b a')) == ['Label 1']
        assert texts(ElementFilter(kind=ui.label).within(marker='b')) == ['Label 1']
        assert texts(ElementFilter(kind=ui.label).within(marker='a')) == ['Label 1', 'Label 2']
        assert texts(ElementFilter(kind=ui.label).not_within(marker='a b')) == ['Label 3']
        assert texts(ElementFilter(kind=ui.label).not_within(marker='b a')) == ['Label 3']
        assert texts(ElementFilter(kind=ui.label).not_within(marker='b')) == ['Label 2', 'Label 3']
        assert texts(ElementFilter(kind=ui.label).not_within(marker='a')) == ['Label 3']

    await user.open('/')


async def test_find_within_instance(user: User):
    @ui.page('/')
    def page():
        ui.button('button A')
        ui.label('label A')
        with ui.row() as row:
            ui.button('button B')
            ui.label('label B')
            with ui.column() as column1:
                ui.button('button C')
                ui.label('label C')
            with ui.column() as column2:
                ui.button('button D')
                ui.label('label D')

        assert texts(ElementFilter(kind=ui.button).within(instance=row)) == ['button B', 'button C', 'button D']
        assert texts(ElementFilter(kind=ui.button).within(instance=[row, column1])) == ['button C']
        assert texts(ElementFilter(kind=ui.button).within(instance=[column1, column2])) == []
        assert texts(ElementFilter(kind=ui.button).not_within(instance=row)) == ['button A']

    await user.open('/')


async def test_find_within_kind(user: User):
    @ui.page('/')
    def page():
        ui.button('button A')
        with ui.row():
            ui.label('label A')
            ui.button('button B')
            ui.label('label B')
        with ui.column():
            ui.label('label C')
            with ui.card():
                ui.button('button C')

        assert texts(ElementFilter(content='B').within(kind=ui.row)) == ['button B', 'label B']
        assert texts(ElementFilter(content='C').within(kind=ui.column)) == ['label C', 'button C']
        assert texts(ElementFilter(content='C').within(kind=ui.column).within(kind=ui.card)) == ['button C']
        assert texts(ElementFilter(kind=ui.button).not_within(kind=ui.row)) == ['button A', 'button C']

    await user.open('/')


async def test_find_exclude_kind(user: User):
    @ui.page('/')
    def page():
        ui.button('button A')
        ui.label('label A')
        ui.button('button B')
        ui.label('label B')

        assert texts(ElementFilter(content='A').exclude(kind=ui.label)) == ['button A']

    await user.open('/')


async def test_find_exclude_marker(user: User):
    @ui.page('/')
    def page():
        ui.button('button A').mark('normal')
        ui.label('label A').mark('important')
        ui.button('button B')
        ui.label('label B').mark('normal')

        assert texts(ElementFilter(kind=TextElement).exclude(marker='normal')) == ['label A', 'button B']
        assert texts(ElementFilter(kind=TextElement).exclude(marker='normal important')) == ['button B']

    await user.open('/')


async def test_find_exclude_content(user: User):
    @ui.page('/')
    def page():
        ui.button('button A')
        ui.label('label A')
        ui.button('button B')
        ui.label('label B')

        assert texts(ElementFilter(kind=ui.button).exclude(content='A')) == ['button B']

    await user.open('/')


async def test_find_in_local_scope(user: User):
    @ui.page('/')
    def page():
        ui.button('button A')
        ui.label('label A')
        with ui.row():
            ui.button('button B')
            ui.label('label B')
            assert texts(ElementFilter(local_scope=True)) == ['button B', 'label B']

    await user.open('/')


async def test_find_only_visible(user: User):
    @ui.page('/')
    def page():
        ui.button('button A')
        ui.label('label A').visible = False
        with ui.row() as row:
            row.visible = False
            ui.button('button B')
            ui.label('label B').visible = False

        assert texts(ElementFilter(content='A')) == ['button A', 'label A']
        assert texts(ElementFilter(content='B')) == ['button B', 'label B']

        assert texts(ElementFilter(content='A', only_visible=True)) == ['button A']
        assert texts(ElementFilter(content='B', only_visible=True)) == []

    await user.open('/')


@pytest.mark.parametrize('kind', [ui.menu, ui.popup, ui.color_picker])
async def test_openable_content_visibility(user: User, kind: type) -> None:
    @ui.page('/')
    def page():
        with ui.button('Anchor'):
            with kind() as panel:
                ui.label('Panel content')
                ui.button('Close panel', on_click=panel.close)
        ui.button('Open panel', on_click=panel.open)

    await user.open('/')
    await user.should_not_see('Panel content')
    await user.should_see('Anchor')
    user.find('Open panel' if kind is ui.color_picker else 'Anchor').click()
    await user.should_see('Panel content')
    user.find('Close panel').click()
    await user.should_not_see('Panel content')
    await user.should_see('Anchor')


@pytest.mark.parametrize('kind', [ui.expansion, ui.dropdown_button, ui.fab])
async def test_closed_body_preserves_visible_controls(user: User, kind: type) -> None:
    @ui.page('/')
    def page():
        with kind(icon='settings').mark('panel') as panel:
            with ui.row():
                ui.label('Panel content')
        if kind is ui.expansion:
            with panel.add_slot('header'):
                ui.label('Custom panel header')

    await user.open('/')
    await user.should_see(marker='panel')
    await user.should_not_see('Panel content')
    if kind is ui.expansion:
        await user.should_see('Custom panel header')
    user.find(marker='panel').click()
    await user.should_see('Panel content')
    user.find(marker='panel').click()
    await user.should_not_see('Panel content')


@pytest.mark.parametrize('kind', [ui.left_drawer, ui.right_drawer, ui.header, ui.footer])
async def test_hidden_layout_visibility(user: User, kind: type) -> None:
    @ui.page('/')
    def page():
        with kind(value=False).mark('panel') as panel:
            ui.label('Panel content')
        ui.button('Show panel', on_click=panel.show)

    await user.open('/')
    await user.should_not_see(marker='panel')
    await user.should_not_see('Panel content')
    user.find('Show panel').click()
    await user.should_see(marker='panel')
    await user.should_see('Panel content')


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
        with ui.button():
            ui.label('Anchor')
            with ui.menu():
                with ui.menu_item('Menu content', auto_close=False):
                    with ui.menu():
                        ui.menu_item('Submenu content')

    await user.open('/')
    user.find('Anchor').click()
    await user.should_see('Menu content')
    await user.should_not_see('Submenu content')
    user.find('Menu content').click()
    await user.should_see('Submenu content')


@pytest.mark.parametrize('create_menu', [ui.context_menu, lambda: ui.menu().props('context-menu')])
async def test_context_menu_opens_only_on_context_click(user: User, create_menu: Callable) -> None:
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
    user.find('Anchor').trigger('contextmenu')
    await user.should_see('Menu content')
    user.find(ui.menu_item).click()
    await user.should_not_see('Menu content')


async def test_setting_classes(user: User):
    @ui.page('/')
    def page():
        ui.label('label A')
        ui.label('label B')

        ElementFilter(kind=ui.label).classes('text-2xl')

    await user.open('/')
    for label in user.find('label').elements:
        assert label.classes == ['text-2xl']


async def test_setting_style(user: User):
    @ui.page('/')
    def page():
        ui.label('label A')
        ui.label('label B')

        ElementFilter(kind=ui.label).style('color: red')

    await user.open('/')
    for label in user.find('label').elements:
        assert label.style['color'] == 'red'


async def test_setting_props(user: User):
    @ui.page('/')
    def page():
        ui.button('button A')
        ui.button('button B')

        ElementFilter(kind=ui.button).props('flat')

    await user.open('/')
    for button in user.find('button').elements:
        assert button.props['flat']


async def test_typing(user: User):
    @ui.page('/')
    def page():
        ui.button('button A')
        ui.label('label A')

        # We have not yet found a way to test the typing suggestions automatically.
        # To test, hover over the variable and verify that your IDE infers the correct type.
        _ = ElementFilter(kind=ui.button)  # ElementFilter[ui.button]
        _ = ElementFilter(kind=ui.label)  # ElementFilter[ui.label]
        _ = ElementFilter()  # ElementFilter[Element]

    await user.open('/')


@pytest.mark.parametrize('default_local_scope', [True, False])
async def test_default_local_scope(user: User, default_local_scope, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(ElementFilter, 'DEFAULT_LOCAL_SCOPE', default_local_scope)

    @ui.page('/')
    def page():
        ui.label('A')
        with ui.row():
            ui.label('B')
            assert texts(ElementFilter(kind=ui.label)) == (['B'] if default_local_scope else ['A', 'B'])
            assert texts(ElementFilter(kind=ui.label, local_scope=True)) == ['B']
            assert texts(ElementFilter(kind=ui.label, local_scope=False)) == ['A', 'B']

    await user.open('/')
