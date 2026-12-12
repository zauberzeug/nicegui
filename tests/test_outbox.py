import asyncio

from nicegui import app, ui
from nicegui.testing import Screen


def test_removing_outbox_loops(screen: Screen):
    @ui.page('/')
    def page():
        ui.label('Index page')

    @ui.page('/subpage', reconnect_timeout=0.1)
    def subpage():
        ui.button('Click me', on_click=lambda: ui.notify('Hello world!'))

    state = {'count': 0}
    app.timer(0.1, lambda: state.update(count=len([t for t in asyncio.all_tasks()
                                                   if t.get_name().startswith('outbox loop')])))

    screen.open('/subpage')
    screen.click('Click me')
    screen.should_contain('Hello world!')
    assert state['count'] == 1

    screen.open('/')
    screen.should_contain('Index page')
    screen.wait(0.5)  # wait for the outbox loop to finish
    assert state['count'] == 1


def test_bad_table_update_does_not_block_other_updates(screen: Screen):
    @ui.page('/')
    def page():
        table = ui.table(columns=[{'name': 'item', 'label': 'Item', 'field': 'item'}], rows=[{'item': 'Original row'}])
        label = ui.label('Original label')
        status = ui.label('Original status')

        def update_with_bad_row():
            table.rows = ['Invalid row']  # type: ignore[list-item]
            label.set_text('Same batch update')
            ui.notify('Same batch notification')

        def show_error():
            status.set_text('Table update failed')
            ui.run_javascript(f'document.title = getHtmlElement({status.id}).textContent')

        ui.on_exception(show_error)
        ui.button('Break table', on_click=update_with_bad_row)
        ui.button('Update label', on_click=lambda: label.set_text('Later label update'))
        ui.button('Repair table', on_click=lambda: table.update_rows([{'item': 'Repaired row'}]))

    screen.open('/')
    screen.should_contain('Original row')
    screen.click('Break table')
    screen.should_contain('Same batch update')
    screen.should_contain('Same batch notification')
    screen.should_contain('Original row')
    screen.assert_py_logger('ERROR', "'str' object has no attribute 'get'")
    screen.wait_for_js('document.title', 'Table update failed')

    screen.click('Update label')
    screen.should_contain('Later label update')
    screen.click('Repair table')
    screen.should_contain('Repaired row')
