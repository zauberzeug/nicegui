import asyncio
import copy
from typing import Literal

import pytest
from selenium.webdriver import Keys

from nicegui import ui
from nicegui.outbox import Message, Outbox
from nicegui.testing import Screen, User


@pytest.fixture
def slow_updates(monkeypatch: pytest.MonkeyPatch) -> None:
    """Deliver element updates one second late, so the user can act before the server's answer arrives."""
    emit = Outbox._emit  # pylint: disable=protected-access

    async def emit_updates_late(self: Outbox, message: Message) -> None:
        if message[1] == 'update':
            message = copy.deepcopy(message)  # freeze the props as they were when the update was sent
            await asyncio.sleep(1.0)
        await emit(self, message)
    monkeypatch.setattr(Outbox, '_emit', emit_updates_late)


def test_select(screen: Screen):
    @ui.page('/')
    def page():
        ui.select(['A', 'B', 'C'], value='A',
                  on_change=lambda e: e.sender.set_value(e.previous_value) if e.value == 'A' else None)

    screen.open('/')
    screen.should_contain('A')
    screen.should_not_contain('B')
    screen.should_not_contain('C')

    screen.click('A')  # open the dropdown
    screen.click('B')  # close the dropdown
    screen.should_not_contain('A')
    screen.should_contain('B')
    screen.should_not_contain('C')

    screen.click('B')  # open the dropdown
    screen.click('A')  # rejected by the change handler
    screen.should_not_contain('A')  # waits for the rejection to reach the client
    screen.should_contain('B')
    screen.should_not_contain('C')


def test_select_with_input(screen: Screen):
    @ui.page('/')
    def page():
        ui.select(['A', 'AB', 'XYZ'], with_input=True)

    screen.open('/')
    screen.find_by_tag('input').click()
    screen.should_contain('XYZ')

    screen.find_by_tag('input').send_keys('A')
    screen.should_not_contain('XYZ')
    screen.should_contain('A')
    screen.should_contain('AB')

    screen.find_by_tag('input').send_keys('ABC' + Keys.ENTER)
    screen.find_by_tag('input').click()
    screen.should_not_contain('ABC', duration=0.5)


def test_replace_select(screen: Screen):
    @ui.page('/')
    def page():
        with ui.row() as container:
            ui.select(['A'], value='A')

        def replace():
            with container.clear():
                ui.select(['B'], value='B')
        ui.button('Replace', on_click=replace)

    screen.open('/')
    screen.should_contain('A')

    screen.click('Replace')
    screen.should_contain('B')
    screen.should_not_contain('A')


@pytest.mark.usefixtures('slow_updates')  # a slow connection must not lose the first of two quick selections (#6579)
def test_multi_select(screen: Screen):
    @ui.page('/')
    def page():
        s = ui.select(['Alice', 'Bob', 'Carol'], value='Carol', multiple=True).props('use-chips')
        ui.label().bind_text_from(s, 'value', backward=str)

    screen.open('/')
    screen.should_contain("['Carol']")
    screen.click('Carol')  # open the dropdown
    screen.click('Alice')
    screen.click('Bob')
    screen.should_contain("['Carol', 'Alice', 'Bob']")

    screen.click('cancel')  # remove icon
    screen.should_contain("['Alice', 'Bob']")


@pytest.mark.usefixtures('slow_updates')
def test_click_while_disabling(screen: Screen):
    @ui.page('/')
    def page():
        s = ui.select(['Alice', 'Bob'], multiple=True, on_change=lambda e: e.sender.disable()).props('use-chips')
        ui.label().bind_text_from(s, 'value', backward=str)

    screen.open('/')
    screen.find_by_class('q-select').click()
    screen.click('Alice')
    screen.click('Bob')  # ignored by the server, which has already disabled the select
    screen.wait_for(lambda: len(screen.find_all_by_class('q-chip')) == 1)
    screen.should_contain("['Alice']")


@pytest.mark.usefixtures('slow_updates')
def test_click_on_renamed_option(screen: Screen):
    @ui.page('/')
    def page():
        s = ui.select({'a': 'Apple', 'b': 'Banana'})
        s.on('popup-show', lambda: s.set_options({'a': 'Apricot', 'b': 'Banana'}))
        ui.label().bind_text_from(s, 'value', lambda v: f'value = {v}')

    screen.open('/')
    screen.find_by_class('q-select').click()
    screen.click('Apple')  # the renamed options are still on their way; dict key stays so ID stays
    screen.should_contain('value = a')
    screen.wait_for(lambda: screen.find_by_class('q-field__native').text == 'Apricot')


async def test_stable_option_ids_on_option_change(user: User):
    from nicegui.events import GenericEventArguments

    multi: ui.select
    single: ui.select
    unhashable: ui.select

    @ui.page('/')
    def page():
        nonlocal multi, single, unhashable
        multi = ui.select(['Alice', 'Bob', 'Carol', 'Dave'], multiple=True, new_value_mode='toggle')
        single = ui.select(['Alice', 'Bob'])
        unhashable = ui.select([{'x': 1}, {'x': 2}])

    await user.open('/')
    assert user.client is not None

    # Removing 'Alice' keeps 'Carol' at id 2 so a stale click selects 'Carol', not 'Dave', and stale id 0 is dropped
    multi._handle_client_change(GenericEventArguments(
        sender=multi, client=user.client, args=['Alice', {'value': 2, 'label': 'Carol'}],
    ))
    assert multi.value == ['Carol']
    multi._handle_client_change(GenericEventArguments(
        sender=multi, client=user.client, args=[{'value': 0, 'label': 'Alice'}],
    ))
    assert multi.value == []

    # Replacing an item in a list allocates a new ID, so a stale click on the old ID is dropped
    single.set_options(['Apricot', 'Bob'])
    single._handle_client_change(GenericEventArguments(
        sender=single, client=user.client, args={'value': 0, 'label': 'Alice'},
    ))
    assert single.value is None
    single._handle_client_change(GenericEventArguments(
        sender=single, client=user.client, args={'value': 1, 'label': 'Bob'},
    ))
    assert single.value == 'Bob'

    # Unhashable options match by equality and keep their IDs across reordering/replacement
    unhashable.set_options([{'x': 2}, {'x': 3}])
    assert [opt['value'] for opt in unhashable.props['options']] == [1, 2]
    unhashable._handle_client_change(GenericEventArguments(
        sender=unhashable, client=user.client, args={'value': 1, 'label': {'x': 2}},
    ))
    assert unhashable.value == {'x': 2}


def test_changing_options(screen: Screen):
    @ui.page('/')
    def page():
        s = ui.select([10, 20, 30], value=10)
        ui.label().bind_text_from(s, 'value', lambda v: f'value = {v}')
        ui.button('reverse', on_click=lambda: (
            s.options.reverse(),  # type: ignore[union-attr]
            s.update(),  # type: ignore[func-returns-value]
        ))
        ui.button('clear', on_click=lambda: (s.options.clear(), s.update()))  # type: ignore[func-returns-value]

    screen.open('/')
    screen.click('reverse')
    screen.should_contain('value = 10')
    screen.click('clear')
    screen.should_contain('value = None')


def test_set_options(screen:  Screen):
    @ui.page('/')
    def page():
        s = ui.select([1, 2, 3], value=1)
        ui.button('Set new options', on_click=lambda: s.set_options([4, 5, 6], value=4))

    screen.open('/')
    screen.click('Set new options')
    screen.click('4')
    screen.should_contain('5')
    screen.should_contain('6')


@pytest.mark.parametrize('option_dict', [False, True])
@pytest.mark.parametrize('multiple', [False, True])
@pytest.mark.parametrize('new_value_mode', ['add', 'add-unique', 'toggle', None])
def test_add_new_values(screen:  Screen, option_dict: bool, multiple: bool, new_value_mode: Literal['add', 'add-unique', 'toggle'] | None):
    @ui.page('/')
    def page():
        options = {'a': 'A', 'b': 'B', 'c': 'C'} if option_dict else ['a', 'b', 'c']
        s = ui.select(options=options, multiple=multiple, new_value_mode=new_value_mode)
        ui.label().bind_text_from(s, 'value', lambda v: f'value = {v}')
        ui.label().bind_text_from(s, 'options', lambda v: f'options = {v}')

    screen.open('/')
    if option_dict and new_value_mode == 'add':
        screen.allowed_js_errors.append('500 (Internal Server Error)')
        screen.assert_py_logger('ERROR', 'new_value_mode "add" is not supported for dict options without key_generator')
        return

    screen.should_contain('value = []' if multiple else 'value = None')
    screen.should_contain("options = {'a': 'A', 'b': 'B', 'c': 'C'}" if option_dict else "options = ['a', 'b', 'c']")

    screen.find_by_class('q-select').click()
    screen.wait(0.5)
    screen.find_all('A' if option_dict else 'a')[-1].click()
    screen.should_contain("value = ['a']" if multiple else 'value = a')

    def enter(text: str) -> None:
        screen.find_by_tag('input').send_keys(Keys.BACKSPACE + text)
        screen.find_by_tag('input').click()  # resets the highlighted option, so Enter creates a new value
        screen.find_by_tag('input').send_keys(Keys.ENTER)

    if new_value_mode:
        enter('d')
        screen.should_contain("value = ['a', 'd']" if multiple else 'value = d')
        enter('d')
        if new_value_mode == 'add':
            screen.should_contain("value = ['a', 'd', 'd']" if multiple else 'value = d')
            screen.should_contain("options = {'a': 'A', 'b': 'B', 'c': 'C', 'd': 'd', 'd': 'd'}" if option_dict else
                                  "options = ['a', 'b', 'c', 'd', 'd']")
        elif new_value_mode == 'add-unique':
            screen.should_contain("value = ['a', 'd']" if multiple else 'value = d')
            screen.should_contain("options = {'a': 'A', 'b': 'B', 'c': 'C', 'd': 'd'}" if option_dict else
                                  "options = ['a', 'b', 'c', 'd']")
            if option_dict:  # typing an existing label has to select that option, not drop it
                enter('B')
                screen.should_contain("value = ['a', 'd', 'b']" if multiple else 'value = b')
                screen.should_contain("options = {'a': 'A', 'b': 'B', 'c': 'C', 'd': 'd'}")
                # an existing key must not relabel its option
                enter('a')
                screen.should_contain("value = ['a', 'd', 'b']" if multiple else 'value = a')
                screen.should_contain("options = {'a': 'A', 'b': 'B', 'c': 'C', 'd': 'd'}")
        elif new_value_mode == 'toggle':
            screen.should_contain("value = ['a']" if multiple else 'value = None')
            screen.should_contain("options = {'a': 'A', 'b': 'B', 'c': 'C'}" if option_dict else
                                  "options = ['a', 'b', 'c']")
            enter('B' if option_dict else 'b')  # toggles by label
            screen.should_contain("value = ['a']" if multiple else 'value = None')
            screen.should_contain("options = {'a': 'A', 'c': 'C'}" if option_dict else "options = ['a', 'c']")
            enter('a')  # toggles by key, too
            screen.should_contain('value = []' if multiple else 'value = None')
            screen.should_contain("options = {'c': 'C'}" if option_dict else "options = ['c']")
            if multiple:  # the popup is still open and must offer the remaining options with their current indices
                screen.find_all('C' if option_dict else 'c')[-1].click()
                screen.should_contain("value = ['c']")


@pytest.mark.parametrize('multiple', [False, True])
def test_id_generator(screen: Screen, multiple: bool):
    @ui.page('/')
    def page():
        options = {'a': 'A', 'b': 'B', 'c': 'C'}
        select = ui.select(options, value=['b'] if multiple else 'b', multiple=multiple,
                           new_value_mode='add', key_generator=lambda _: len(options))
        ui.label().bind_text_from(select, 'value', lambda v: f'value = {v}')
        ui.label().bind_text_from(select, 'options', lambda v: f'options = {v}')

    screen.open('/')
    screen.find_by_tag('input').send_keys(Keys.BACKSPACE + 'd')
    screen.wait(0.5)
    screen.find_by_tag('input').send_keys(Keys.ENTER)
    screen.should_contain("options = {'a': 'A', 'b': 'B', 'c': 'C', 3: 'd'}")
    screen.should_contain("value = ['b', 3]" if multiple else 'value = 3')


def test_generated_key_of_existing_option(screen: Screen):
    @ui.page('/')
    def page():
        select = ui.select({'a': 'Apple'}, new_value_mode='add-unique', key_generator=lambda label: label[0].lower())
        # one text, so the options cannot lag behind the value
        ui.label().bind_text_from(select, 'value', lambda v: f'value = {v}, options = {select.options}')

    screen.open('/')
    screen.find_by_tag('input').send_keys('Avocado' + Keys.ENTER)
    # the generated key exists, so its option is selected, not relabeled
    screen.should_contain("value = a, options = {'a': 'Apple'}")


@pytest.mark.parametrize('multiple', [False, True])
def test_keep_filtered_options(multiple: bool, screen: Screen):
    @ui.page('/')
    def page():
        ui.select(options=['A1', 'A2', 'B1', 'B2'], with_input=True, multiple=multiple)

    screen.open('/')
    screen.find_by_tag('input').click()
    screen.should_contain('A1')
    screen.should_contain('A2')
    screen.should_contain('B1')
    screen.should_contain('B2')

    screen.find_by_tag('input').send_keys('A')
    screen.should_not_contain('B1')
    screen.should_not_contain('B2')
    screen.should_contain('A1')
    screen.should_contain('A2')

    screen.click('A1')
    screen.wait(0.5)
    screen.find_by_tag('input').click()
    screen.should_contain('A1')
    screen.should_contain('A2')
    if multiple:
        screen.should_not_contain('B1', duration=0.5)
        screen.should_not_contain('B2')
    else:
        screen.should_contain('B1')
        screen.should_contain('B2')


@pytest.mark.parametrize('option_dict', [False, True])
def test_changing_options_in_input_value_handler(option_dict: bool, screen: Screen):
    @ui.page('/')
    def page():
        def handle_input(e):
            keys = [o for o in ['A1', 'A2'] if str(e.args) in o]
            select.set_options({o: f'Option {o}' for o in keys} if option_dict else keys)
        select = ui.select({} if option_dict else [], with_input=True).on('input-value', handle_input)
        ui.label().bind_text_from(select, 'value', lambda v: f'value = {v}')

    screen.open('/')
    screen.find_by_tag('input').send_keys('A')
    screen.click('Option A2' if option_dict else 'A2')
    screen.wait(0.5)  # wait for a potential deferred "input-value" event clearing the value
    screen.should_contain('value = A2')


@pytest.mark.parametrize('auto_validation', [True, False])
def test_select_validation(auto_validation: bool, screen: Screen):
    @ui.page('/')
    def page():
        select = ui.select(['A', 'BC', 'DEF'], value='A', validation={'Too long': lambda v: len(v) < 3})
        if not auto_validation:
            select.without_auto_validation()

    screen.open('/')
    screen.click('A')
    screen.click('DEF')
    if auto_validation:
        screen.should_contain('Too long')
    else:
        screen.should_not_contain('Too long', duration=1.0)


def test_invalid_value(screen: Screen):
    @ui.page('/')
    def page():
        with pytest.raises(ValueError, match='Invalid value: X'):
            ui.select(['A', 'B', 'C'], value='X')

    screen.open('/')


@pytest.mark.parametrize('multiple', [False, True])
def test_opening_and_closing_popup_with_screen(multiple: bool, screen: Screen):
    select: ui.select

    @ui.page('/')
    def page():
        nonlocal select
        select = ui.select(options=['Apple', 'Banana', 'Cherry'], label='Fruits', multiple=multiple).classes('w-24')
        ui.label().bind_text_from(select, 'is_showing_popup', lambda v: 'open' if v else 'closed')
        ui.label().bind_text_from(select, 'value', lambda v: f'value = {v}')

    screen.open('/')
    fruits = screen.find_element(select)
    screen.should_contain('closed')

    fruits.click()
    screen.should_contain('open')
    fruits.click()
    screen.should_contain('closed')

    fruits.click()
    screen.click('Apple')
    if multiple:
        screen.click('Banana')
        screen.should_contain("value = ['Apple', 'Banana']")
        screen.should_contain('open')
    else:
        fruits.click()
        screen.click('Banana')
        screen.should_contain('value = Banana')
        screen.should_contain('closed')


@pytest.mark.parametrize('multiple', [False, True])
async def test_opening_and_closing_popup_with_user(multiple: bool, user: User):
    @ui.page('/')
    def page():
        select = ui.select(options=['Apple', 'Banana', 'Cherry'], label='Fruits', multiple=multiple)
        ui.label().bind_text_from(select, 'is_showing_popup', lambda v: 'open' if v else 'closed')
        ui.label().bind_text_from(select, 'value', lambda v: f'value = {v}')

    await user.open('/')
    fruits = user.find('Fruits')
    await user.should_see('closed')

    fruits.click()
    await user.should_see('open')
    fruits.click()
    await user.should_see('closed')

    fruits.click()
    user.find('Apple').click()
    if multiple:
        user.find('Banana').click()
        await user.should_see("value = ['Apple', 'Banana']")
        await user.should_see('open')
    else:
        fruits.click()
        user.find('Banana').click()
        await user.should_see('value = Banana')
        await user.should_see('closed')


def test_popup_scroll_behavior(screen: Screen):
    @ui.page('/')
    def page():
        ui.add_css('html { scroll-behavior: smooth }')
        ui.link('Go to bottom', '#bottom')
        ui.link_target('bottom').classes('mt-[2000px]')
        ui.select(['apple', 'banana', 'cherry'], value='apple').props('behavior=dialog')

    screen.open('/')
    screen.click('Go to bottom')
    screen.wait(1)
    position = screen.selenium.execute_script('return window.scrollY')
    assert position > 1000

    screen.click('apple')
    screen.wait(0.5)
    screen.type(Keys.ESCAPE)
    screen.wait(0.2)
    assert screen.selenium.execute_script('return window.scrollY') == position


async def test_invalid_new_value_mode_does_not_break_page(user: User):
    @ui.page('/')
    def page():
        try:
            ui.select({'a': 'A'}, new_value_mode='add')
        except ValueError:
            ui.label('caught')

    await user.open('/')
    await user.should_see('caught')
    await user.should_not_see(kind=ui.select)


@pytest.mark.parametrize('kwargs', [{}, {'with_input': True, 'clearable': True}])
async def test_construction_does_not_run_update_override(kwargs: dict, user: User):
    calls = 0
    calls_after_init = 0
    calls_after_props = 0

    class Select(ui.select):

        def update(self) -> None:
            nonlocal calls
            calls += 1
            super().update()

    @ui.page('/')
    def page():
        nonlocal calls_after_init, calls_after_props
        select = Select(['A', 'B'], value='A', **kwargs)
        calls_after_init = calls
        select.props('dense')
        calls_after_props = calls
        select.value = 'B'

    await user.open('/')
    assert calls_after_init == 0, 'constructing the element must not run the override'
    assert calls_after_props == 1, 'changing props must run the override'
    assert calls == 2, 'changing the value must run the override'
