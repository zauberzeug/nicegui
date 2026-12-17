from nicegui import ui

from . import doc


@doc.demo(ui.notification)
def main_demo() -> None:
    import asyncio

    async def compute():
        n = ui.notification(timeout=None)
        for i in range(10):
            n.message = f'Computing {i/10:.0%}'
            n.spinner = True
            await asyncio.sleep(0.2)
        n.message = 'Done!'
        n.spinner = False
        await asyncio.sleep(1)
        n.dismiss()

    ui.button('Compute', on_click=compute)


@doc.demo('Action buttons', '''
    You can add buttons to a notification using the "actions" option of
    [Quasar's Notify API](https://quasar.dev/quasar-plugins/notify#notify-api).
    The colon in ":handler" tells NiceGUI to evaluate the value as a JavaScript expression.
    This way the button can emit a [custom event](/documentation/generic_events#custom_events) which is handled in Python.
''')
def action_buttons() -> None:
    def delete():
        ui.notification('File deleted', actions=[{
            'label': 'Undo',
            'color': 'white',
            ':handler': '() => emitEvent("undo_delete")',
        }])

    ui.button('Delete', on_click=delete)
    ui.on('undo_delete', lambda: ui.notify('File restored'))


doc.reference(ui.notification)
