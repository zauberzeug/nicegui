from nicegui import ui

from ..windows import python_window
from . import doc

doc.title('*Troubleshooting*')


@doc.demo('All elements created in a loop use the same value', '''
    When event handlers are created in a loop, they might all use the value of the last iteration.
    This is how Python works ("late binding"):
    A lambda function looks up the variable `i` when it is called, not when it is defined.
    And when the user clicks a button, the loop has already finished.

    To capture the current value, pass it as a default argument like `lambda i=i: ...`.
''')
def late_binding_demo():
    with ui.row():
        for i in [1, 2, 3]:
            ui.button(f'Wrong {i}', on_click=lambda: ui.notify(i))

    with ui.row():
        for i in [1, 2, 3]:
            ui.button(f'Right {i}', on_click=lambda i=i: ui.notify(i))


doc.text('Code is executed multiple times', '''
    There are two reasons why the code in your main script can run more often than expected:

    - With `reload=True`, which is the default, NiceGUI runs the app in a subprocess that is restarted whenever a file changes.
        The main script runs once in the main process and once more in each new subprocess.
    - If you create UI elements in the global scope without using `@ui.page` or a root function,
        NiceGUI runs the whole script again for every visitor who opens the page.

    To run expensive code only once, move it into a startup handler, and create the UI in a page function.
    The startup handler runs when the server starts, and the page function runs once per visit:
''')


@doc.ui
def startup_handler():
    python_window('''
        from nicegui import app, ui

        data = []

        def load_data():
            data.extend(range(1000))  # something expensive

        app.on_startup(load_data)

        @ui.page('/')
        def index():
            ui.label(f'{len(data)} items')

        ui.run()
    ''').classes('w-full')


doc.text('The UI freezes or shows "Connection lost"', '''
    NiceGUI handles all clients in a single event loop.
    A function that computes or waits for a long time without using `await` blocks this loop.
    Meanwhile no client receives updates, and browsers might even lose their connection.

    - Use [`run.cpu_bound`](/documentation/section_action_events#running_cpu-bound_tasks) for long computations.
    - Use [`run.io_bound`](/documentation/section_action_events#running_i_o-bound_tasks) or an async library
        when waiting for files, databases or network requests.
    - Use `await asyncio.sleep(...)` instead of `time.sleep(...)`.

    To find the code that blocks the event loop, you can let asyncio log every step that takes longer than 50 ms.
    Remove this snippet when you are done because the debug mode slows down your app:
''')


@doc.ui
def slow_callbacks():
    python_window('''
        import asyncio
        from nicegui import app

        def log_slow_callbacks():
            loop = asyncio.get_running_loop()
            loop.set_debug(True)
            loop.slow_callback_duration = 0.05

        app.on_startup(log_slow_callbacks)
    ''').classes('w-full')


doc.text('The page reloads over and over again', '''
    If the browser console shows "reloading because handshake failed",
    the websocket connection might have reached a different server instance than the one that created the page.
    This happens behind a load balancer without sticky sessions.
    See [Running multiple instances](/documentation/section_configuration_deployment#running_multiple_instances) for a solution.
''')


doc.text('"Message too long" popup', '''
    A message from the browser to the server can contain up to 1 MB.
    Larger messages are dropped, so the corresponding event handler is not called.
    The browser shows a popup, and the server logs "Payload size ... exceeds the maximum allowed limit".
    This can happen if an event contains a lot of data, e.g. when clicking on a map with thousands of markers.

    Pass a list of `args` to the `on` method to send only the
    [event attributes](/documentation/generic_events#specifying_event_attributes) you need.
''')


@doc.demo('Elements in a row wrap even though their widths add up to 100%', '''
    Rows have a gap between their children.
    Together with the gap, two elements with a width of 50% each need more space than available,
    so the second one moves to the next line.

    Use the `no-wrap` class to let the elements shrink, or remove the gap with `gap-0`.
''')
def row_gap_demo():
    with ui.row().classes('w-full'):
        ui.label('A').classes('w-1/2 bg-red-200')
        ui.label('B').classes('w-1/2 bg-red-200')

    with ui.row().classes('w-full no-wrap'):
        ui.label('A').classes('w-1/2 bg-green-200')
        ui.label('B').classes('w-1/2 bg-green-200')


doc.text('The path of an uploaded file is missing', '''
    For security reasons, browsers do not tell the server where an uploaded file is located on the user's computer.
    But there are alternatives if your app runs on the same machine as the files:

    - The [local file picker example](https://github.com/zauberzeug/nicegui/tree/main/examples/local_file_picker)
        lets the user browse the file system of the server.
    - In [native mode](/documentation/section_configuration_deployment#native_mode), you can open the file dialog of the operating system:
''')


@doc.ui
def native_file_dialog():
    python_window('''
        from nicegui import app, ui

        async def choose_files():
            files = await app.native.main_window.create_file_dialog(allow_multiple=True)
            for file in files or []:
                ui.notify(file)

        ui.button('Choose files', on_click=choose_files)

        ui.run(native=True)
    ''').classes('w-full')
