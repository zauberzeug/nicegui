from . import (
    doc,
    screen_documentation,
    user_documentation,
)

from ..windows import code_window, python_window
from nicegui import ui

doc.title('*Testing*')

doc.redirects['project_structure_documentation'] = 'section_testing'
doc.text('Running Integration Tests', '''
    The NiceGUI package provides a [pytest plugin](https://docs.pytest.org/en/stable/how-to/writing_plugins.html)
    which can be activated via `-p nicegui.testing.plugin` parameter.
    This makes specialized [fixtures](https://docs.pytest.org/en/stable/explanation/fixtures.html)
    available which allow you to write integration tests for your NiceGUI user interface.
    With the [`screen` fixture](/documentation/screen) you can run integration tests through a headless browser (slow).
    On the other hand the [`user` fixture](/documentation/user) allows integration tests to be fully simulated in Python (fast).
    If you only want one kind of test fixtures,
    you can also use the plugin `nicegui.testing.user_plugin` or `nicegui.testing.screen_plugin`.

    There are a multitude of ways to structure your project and tests.
    Here we only present our preferred approach for small and large projects which is both very easy and super powerful.
    For other approaches please check the [pytest documentation](https://docs.pytest.org/en/stable/contents.html).
''')

doc.text('Set main file', '''
    You need to tell the pytest plugin which of your files is the main entry point for your NiceGUI application (containing the `ui.run` call).
    This can be done in three ways:

    1. Name your main file `main.py` - if you do nothing else, the test plugin will look for this file and load it.
    2. Set the `main_file` option in the `pytest.ini` configuration file in the root of your project.
    3. Mark your test functions with the `@pytest.mark.nicegui_main_file` decorator (if you maintain multiple apps in the same codebase).

    The main file will automatically be used as an entry point for each integration test (`user` fixture or `screen` fixture).
    Its directory is on `sys.path` while the test runs, as with `python main.py`, so the main file can import modules next to it.
    To load no main file, leave the option empty:
    `main_file =` in `pytest.ini` or `main_file = ""` under `[tool.pytest.ini_options]` in `pyproject.toml`.
    Then each test registers the pages it needs, for example with `@ui.page` inside the test function.

    You also need to set the [`asyncio_mode = auto`](/documentation/user#async_execution) option
    and the plugin to be used (`nicegui.testing.plugin`, `nicegui.testing.user_plugin` or `nicegui.testing.screen_plugin`)
    in the `pytest.ini` file.

    *Added in version 3.0.0*
    *Updated in version 3.1.0: Added the "nicegui_main_file" marker.*
    *Updated in version 4.2.0: The main file's directory is on `sys.path` while the test runs.*
''')


@doc.ui
def project_code():
    python_window('''
        from nicegui import ui

        def root() -> None:
            ui.button('Click me', on_click=lambda: ui.notify('Hello World!'))

        ui.run(root)
    ''', title='app.py').classes('w-full')


@doc.ui
def project_pytest():
    with ui.grid().classes('w-full grid-cols-[1fr_1fr] max-xl:grid-cols-1 gap-4 items-stretch'):
        python_window('''
            from nicegui import ui
            from nicegui.testing import User

            async def test_click(user: User) -> None:
                await user.open('/')
                await user.should_see('Click me')
                user.find(ui.button).click()
                await user.should_see('Hello World!')
        ''', title='test_app.py')
        code_window('''
            [pytest]
            asyncio_mode = auto
            main_file = app.py
            addopts = -p nicegui.testing.user_plugin
        ''', title='pytest.ini', language='ini')


doc.text('', '''
    Please also have a look at the examples
    [Chat App](https://github.com/zauberzeug/nicegui/tree/main/examples/chat_app),
    [Todo List](https://github.com/zauberzeug/nicegui/tree/main/examples/todo_list/),
    [Authentication](https://github.com/zauberzeug/nicegui/tree/main/examples/authentication)
    and our [more complex pytest example](https://github.com/zauberzeug/nicegui/tree/main/examples/pytests)
    for demonstration.
''')


doc.intro(user_documentation)
doc.intro(screen_documentation)
