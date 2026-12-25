import asyncio
from collections.abc import Callable

import pytest
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys

from nicegui import ui
from nicegui.testing import Screen, User


def test_open_close_dialog(screen: Screen):
    @ui.page('/')
    def page():
        with ui.dialog() as d, ui.card():
            ui.label('Content')
            ui.button('Close', on_click=d.close)
        ui.button('Open', on_click=d.open)

    screen.open('/')
    screen.should_not_contain('Content')

    screen.click('Open')
    screen.should_contain('Content')

    screen.click('Close')
    screen.should_not_contain('Content')


def test_await_dialog(screen: Screen):
    @ui.page('/')
    def page():
        with ui.dialog() as dialog, ui.card():
            ui.button('Yes', on_click=lambda: dialog.submit('Yes'))
            ui.button('No', on_click=lambda: dialog.submit('No'))

        async def show() -> None:
            ui.notify(f'Result: {await dialog}')

        ui.button('Open', on_click=show)

    screen.open('/')
    screen.click('Open')
    screen.wait(0.2)
    screen.click('Yes')
    screen.should_contain('Result: Yes')

    screen.click('Open')
    screen.wait(0.2)
    screen.click('No')
    screen.should_contain('Result: No')

    screen.click('Open')
    screen.type(Keys.ESCAPE)
    screen.should_contain('Result: None')


def test_dialog_scroll_behavior(screen: Screen):
    @ui.page('/')
    def page():
        ui.add_css('html { scroll-behavior: smooth }')
        ui.link('Go to bottom', '#bottom')
        ui.link_target('bottom').classes('mt-[2000px]')
        closed_dialog = ui.dialog()
        with ui.dialog() as outer, ui.card():
            ui.button('open inner', on_click=lambda: ui.dialog(value=True))
            ui.button('delete closed', on_click=closed_dialog.delete)
        ui.button('dialog', on_click=outer.open)

    screen.open('/')
    screen.click('Go to bottom')
    screen.wait(1)
    position = screen.selenium.execute_script('return window.scrollY')
    assert position > 1000

    screen.click('dialog')
    screen.wait(0.5)
    screen.click('delete closed')
    screen.wait(0.2)
    assert screen.selenium.execute_script('return document.documentElement.classList.contains("nicegui-dialog-open")')

    screen.click('open inner')
    screen.wait(0.5)
    screen.type(Keys.ESCAPE)
    screen.wait(0.3)
    assert screen.selenium.execute_script('return document.documentElement.classList.contains("nicegui-dialog-open")')

    screen.type(Keys.ESCAPE)
    screen.wait(0.3)
    assert not screen.selenium.execute_script(
        'return document.documentElement.classList.contains("nicegui-dialog-open")')
    assert screen.selenium.execute_script('return window.scrollY') == position


def test_dialog_in_menu(screen: Screen):
    @ui.page('/')
    def page():
        def create_dialog():
            with ui.dialog(value=True), ui.card():
                ui.label('Dialog content')
                ui.button('Delete menu', on_click=menu.delete)

        with ui.button('Open menu'):
            with ui.menu() as menu:
                ui.menu_item('Create dialog', on_click=create_dialog)

    screen.open('/')
    screen.click('Open menu')
    screen.click('Create dialog')
    screen.should_contain('Dialog content')  # even though the dialog is nested inside a hidden menu

    screen.click('Delete menu')
    screen.should_not_contain('Dialog content')  # it has been deleted together with the menu


async def test_awaited_dialog_resolves_when_client_is_deleted(user: User):
    """The task awaiting a dialog must not wait forever when the client is deleted, e.g. after a disconnect."""
    dialog: ui.dialog
    results = []

    @ui.page('/')
    def page():
        nonlocal dialog
        with ui.dialog() as dialog, ui.card():
            ui.label('Content')

        async def show() -> None:
            results.append(await dialog)

        ui.button('Open', on_click=show)

    await user.open('/')
    user.find('Open').click()
    await asyncio.sleep(0.1)  # let the button handler start awaiting the dialog
    assert not results

    dialog.client.delete()
    await asyncio.sleep(0.1)  # let the handler resume
    assert results == [None]  # the handler resumed with None instead of waiting forever

    assert await dialog is None  # awaiting a deleted dialog resolves immediately


async def test_submit_and_delete_dialog_in_same_handler(user: User):
    """A result submitted right before the dialog is deleted must still reach the awaiting task."""
    @ui.page('/')
    def page():
        with ui.dialog() as dialog, ui.card():
            def confirm() -> None:
                dialog.submit('Yes')
                dialog.delete()
            ui.button('Yes', on_click=confirm)

        async def show() -> None:
            ui.notify(f'Result: {await dialog}')

        ui.button('Open', on_click=show)

    await user.open('/')
    user.find('Open').click()
    await asyncio.sleep(0.1)  # let the button handler start awaiting the dialog
    user.find('Yes').click()
    await user.should_see('Result: Yes')


@pytest.mark.parametrize('element_factory,selector,text', [
    (lambda: ui.input('Input', validation={'Too long': lambda x: len(x) < 5}), '//*[@aria-label="Input"]', 'input'),
    (lambda: ui.textarea('Textarea'), '//*[@aria-label="Textarea"]', 'textarea'),
    (lambda: ui.color_input('Color'), '//*[@aria-label="Color"]', '#ff0000'),
    (lambda: ui.date_input('Date'), '//*[@aria-label="Date"]', '2025-12-31'),
    (lambda: ui.time_input('Time'), '//*[@aria-label="Time"]', '12:34'),
    (lambda: ui.number('Number'), '//*[@aria-label="Number"]', '42'),
    (ui.editor, '//*[contains(@class, "q-editor__content")]', 'editor'),
    (ui.codemirror, '//*[contains(@class, "cm-content")]', 'codemirror'),
])
def test_reopening_dialog_with_various_inputs(element_factory: Callable, selector: str, text: str, screen: Screen):
    @ui.page('/')
    def page():
        with ui.dialog(value=True) as dialog, ui.card():
            element_factory()
            ui.button('Close', on_click=dialog.close)
        ui.label().bind_text_from(dialog, 'value', lambda x: 'Dialog open' if x else 'Dialog closed')
        ui.button('Edit', on_click=dialog.open)

    screen.open('/')
    element = screen.selenium.find_element(By.XPATH, selector)
    element.click()
    element.send_keys(text)

    screen.click('Close')
    screen.should_contain('Dialog closed')

    screen.click('Edit')
    screen.should_contain('Dialog open')

    @screen.wait_for
    def element_has_expected_content():
        element = screen.selenium.find_element(By.XPATH, selector)
        return element.get_attribute('value') or element.text == text


def test_setting_value_while_closing_dialog(screen: Screen):
    @ui.page('/')
    def page():
        with ui.dialog(value=True) as dialog, ui.card():
            text = ui.input('Input')
            ui.button('Submit', on_click=lambda: (dialog.close(), text.set_value('empty')))
        ui.label().bind_text_from(dialog, 'value', lambda x: 'Dialog open' if x else 'Dialog closed')
        ui.button('Edit', on_click=dialog.open)

    screen.open('/')
    screen.selenium.find_element(By.XPATH, '//*[@aria-label="Input"]').send_keys('draft')
    screen.click('Submit')
    screen.should_contain('Dialog closed')

    screen.click('Edit')
    screen.should_contain('Dialog open')
    screen.wait_for(
        lambda: screen.selenium.find_element(By.XPATH, '//*[@aria-label="Input"]').get_attribute('value') == 'empty')


async def test_dialog_awaited_twice(user: User):
    """Every task awaiting the same dialog must receive the submitted result, e.g. after a double-click."""
    results = []

    @ui.page('/')
    def page():
        with ui.dialog() as dialog, ui.card():
            ui.button('Yes', on_click=lambda: dialog.submit('Yes'))
            ui.button('No', on_click=lambda: dialog.submit('No'))

        async def show() -> None:
            results.append(await dialog)

        ui.button('Open', on_click=show)

    await user.open('/')
    await user.should_not_see(kind=ui.button, content='Yes')
    user.find('Open').click()
    user.find('Open').click()
    await asyncio.sleep(0.1)  # let both handlers start awaiting the dialog
    user.find('Yes').click()
    await asyncio.sleep(0.1)  # let both handlers resume
    assert results == ['Yes', 'Yes']
    await user.should_not_see(kind=ui.button, content='Yes')

    user.find('Open').click()
    await asyncio.sleep(0.1)
    user.find('No').click()
    await asyncio.sleep(0.1)
    assert results == ['Yes', 'Yes', 'No']
