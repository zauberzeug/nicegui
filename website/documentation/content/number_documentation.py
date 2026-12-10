from nicegui import ui

from . import doc


@doc.demo(ui.number)
def main_demo() -> None:
    ui.number(label='Number', value=3.1415927, format='%.2f',
              on_change=lambda e: result.set_text(f'you entered: {e.value}'))
    result = ui.label()


@doc.demo('Clearable', '''
    The `clearable` prop from [Quasar](https://quasar.dev/) adds a button to the input that clears the text.
''')
def clearable():
    i = ui.number(value=42).props('clearable')
    ui.label().bind_text_from(i, 'value')


@doc.demo('Number of decimal places', '''
    Use `format` to change how the value is displayed without changing its stored precision.
    Use `precision` to round the stored value itself (for example, the value you read from `number.value`).
    A negative precision rounds to places before the decimal point.
    Rounding occurs when the input loses focus, when `min`, `max` or `precision` change,
    or when `sanitize()` is called manually.
''')
def decimal_places():
    display_only = ui.number('Display only', value=3.14159, format='%.2f')
    display_only.sanitize()
    ui.label().bind_text_from(display_only, 'value', lambda value: f'Stored with format: {value}')

    rounded = ui.number('Round the value', value=3.14159, format='%.2f', precision=2)
    rounded.sanitize()
    ui.label().bind_text_from(rounded, 'value', lambda value: f'Stored with precision: {value}')


doc.reference(ui.number)
