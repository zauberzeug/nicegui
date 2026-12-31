from collections.abc import Callable

import pandas as pd
import pytest

from nicegui import core, ui
from nicegui.testing import User


async def test_html_response(user: User):
    @ui.page('/', markdown=True)
    def page():
        ui.label('Hello')

    response = await user.http_client.get('/', headers={'Accept': 'text/html'})
    assert 'text/html' in response.headers['content-type']


async def test_opt_in_required(user: User):
    @ui.page('/')
    def page():
        ui.label('Hello')

    response = await user.http_client.get('/', headers={'Accept': 'text/markdown'})
    assert 'text/html' in response.headers['content-type'], 'should fall back to HTML without opt-in'


async def test_global_opt_in(user: User, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(core.app.config, 'markdown', True)

    @ui.page('/')
    def page():
        ui.label('Hello')

    response = await user.http_client.get('/', headers={'Accept': 'text/markdown'})
    assert 'text/markdown' in response.headers['content-type']


async def test_per_page_overrides_global(user: User, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(core.app.config, 'markdown', True)

    @ui.page('/off', markdown=False)
    def off_page():
        ui.label('Hello')

    response = await user.http_client.get('/off', headers={'Accept': 'text/markdown'})
    assert 'text/html' in response.headers['content-type'], 'per-page False should override global True'


BROWSER_USER_AGENT = 'Mozilla/5.0 (Macintosh; Intel Mac OS X 14_4) AppleWebKit/537.36'


@pytest.mark.parametrize(
    'accept,user_agent,expected',
    [
        ('text/markdown, text/html, */*', '', 'text/markdown'),  # explicit markdown wins
        ('text/markdown', BROWSER_USER_AGENT, 'text/markdown'),  # ... even for a browser user agent
        ('*/*', BROWSER_USER_AGENT, 'text/html'),  # browser with ambiguous Accept
        ('text/html', BROWSER_USER_AGENT, 'text/html'),  # browser asking for HTML
        ('application/json', '', 'text/html'),  # neither markdown nor a known agent
        ('*/*', 'GPTBot/1.1', 'text/markdown'),  # known agent user agent
        ('text/html', 'GPTBot/1.1', 'text/markdown'),  # agent user agent overrides Accept: text/html
        ('*/*', 'Claude-User (claude-code/2.1)', 'text/markdown'),  # another known agent
    ],
)
async def test_content_type_based_on_accept_and_user_agent(user: User, accept: str, user_agent: str, expected: str):
    @ui.page('/', markdown=True)
    def page():
        ui.label('Hello')

    response = await user.http_client.get('/', headers={'Accept': accept, 'User-Agent': user_agent})
    assert expected in response.headers['content-type']


async def test_page_title(user: User):
    @ui.page('/', title='My Page', markdown=True)
    def page():
        ui.label('Content')

    response = await user.http_client.get('/', headers={'Accept': 'text/markdown'})
    assert response.text.strip() == '# My Page\n\nContent'


async def test_label(user: User):
    await _assert_markdown(user, lambda: ui.label('Hello World'), 'Hello World')


async def test_number_as_text(user: User):
    data = {'count': 0}

    def build() -> None:
        ui.label().bind_text_from(data, 'count')
        ui.linear_progress(0.5)
        ui.checkbox().bind_text_from(data, 'count')
        ui.button().bind_text_from(data, 'count')
    await _assert_markdown(user, build, '0\n\n0.5\n\n- [ ] 0\n\n[Button: 0]')


async def test_markdown_element_passthrough(user: User):
    await _assert_markdown(user, lambda: ui.markdown('## Heading\n\n**Bold!**'), '## Heading\n\n**Bold!**')


async def test_link(user: User):
    await _assert_markdown(user, lambda: ui.link('NiceGUI', 'https://nicegui.io'), '[NiceGUI](https://nicegui.io)')


async def test_image(user: User):
    await _assert_markdown(user, lambda: ui.image('https://example.com/img.png'), '![](https://example.com/img.png)')


async def test_separator(user: User):
    await _assert_markdown(user, lambda: (ui.label('Above'), ui.separator(), ui.label('Below')), 'Above\n\n---\n\nBelow')


async def test_table(user: User):
    await _assert_markdown(user, lambda: ui.table(
        columns=[
            {'name': 'name', 'label': 'Name', 'field': 'name'},
            {'name': 'age', 'label': 'Age', 'field': 'age'},
        ],
        rows=[
            {'name': 'Alice', 'age': 30},
            {'name': 'Bob', 'age': 25},
            {'name': 'a | b', 'age': 99},
            {'name': 'two\nlines', 'age': 1},
        ],
    ), '| Name | Age |\n| --- | --- |\n| Alice | 30 |\n| Bob | 25 |\n| a \\| b | 99 |\n| two<br>lines | 1 |')
    await _assert_markdown(user, lambda: ui.table.from_pandas(pd.DataFrame([['x', 'y']])),
                           '| 0 | 1 |\n| --- | --- |\n| x | y |')
    df = pd.DataFrame([['integer label', 'float label']], columns=pd.Index([1, 1.0], dtype=object))
    await _assert_markdown(user, lambda: ui.table.from_pandas(df),
                           '| 1 | 1.0 |\n| --- | --- |\n| integer label | float label |')


async def test_checkbox(user: User):
    await _assert_markdown(user, lambda: ui.checkbox('Accept terms', value=True), '- [x] Accept terms')
    await _assert_markdown(user, lambda: ui.checkbox('Subscribe', value=False), '- [ ] Subscribe')


async def test_button(user: User):
    await _assert_markdown(user, lambda: ui.button('Click me'), '[Button: Click me]')
    await _assert_markdown(user, lambda: ui.button('Click me', icon='thumb_up'), '[Button: Click me]')
    await _assert_markdown(user, lambda: ui.button(icon='face'), '[Button: icon:face]')
    await _assert_markdown(user, ui.button, '[Button]')
    await _assert_markdown(user, lambda: ui.button().props('aria-label="Save"'), '[Button: Save]')
    await _assert_markdown(user, lambda: ui.button('hello').props('aria-label="world"'), '[Button: hello]')
    await _assert_markdown(user, lambda: ui.button(icon='face').props('aria-label="Save"'), '[Button: Save]')

    def child_button():
        with ui.button():
            ui.label('Custom content')
    await _assert_markdown(user, child_button, '[Button: Custom content]')

    def link_button():
        with ui.button():
            ui.link('NiceGUI', 'https://nicegui.io')
    await _assert_markdown(user, link_button, '[Button]')

    def multiline_button():
        with ui.button():
            ui.label('one')
            ui.label('two')
    await _assert_markdown(user, multiline_button, '[Button]')

    def blank_button():
        with ui.button():
            ui.label(' ')
    await _assert_markdown(user, blank_button, '[Button]')


@pytest.mark.parametrize('content, language, expected', [
    ('print("hello")', 'python', '```python\nprint("hello")\n```'),
    ('```python\nprint(42)\n```', 'markdown', '````markdown\n```python\nprint(42)\n```\n````'),
    ('````python\nprint(42)\n````', 'markdown', '`````markdown\n````python\nprint(42)\n````\n`````'),
])
async def test_code_element(user: User, content: str, language: str, expected: str):
    await _assert_markdown(user, lambda: ui.code(content, language=language), expected)


async def test_input(user: User):
    await _assert_markdown(user, lambda: ui.input('Username', value='alice'), 'Username: alice')


async def test_expansion(user: User):
    def build(value: bool) -> None:
        with ui.expansion('Details', value=value):
            ui.label('Nested content')
    await _assert_markdown(user, lambda: build(True), '**Details**\n\nNested content')
    await _assert_markdown(user, lambda: build(False), '**Details**')


async def test_nested_containers(user: User):
    def build():
        with ui.card():
            with ui.row():
                ui.label('First')
                ui.label('Second')
    await _assert_markdown(user, build, 'First\n\nSecond')


async def test_instance_level_render_markdown_override(user: User):
    def build():
        ui.label('Visible')
        with ui.column() as skipped:
            ui.label('Hidden by override')
            ui.image('/static/loading.gif')
        skipped._render_markdown = lambda: ''  # type: ignore[method-assign]  # pylint: disable=protected-access
        ui.label('Also visible')
    await _assert_markdown(user, build, 'Visible\n\nAlso visible')


async def test_no_accept_returns_html(user: User):
    @ui.page('/')
    def page():
        ui.label('Hello')

    response = await user.http_client.get('/')
    assert 'text/html' in response.headers['content-type']


async def test_switch(user: User):
    await _assert_markdown(user, lambda: ui.switch('Dark mode', value=False), '- [ ] Dark mode')
    await _assert_markdown(user, lambda: ui.switch('Light mode', value=True), '- [x] Light mode')


async def test_number_input(user: User):
    await _assert_markdown(user, lambda: ui.number(value=30, label='Age'), 'Age: 30')
    await _assert_markdown(user, lambda: ui.number(value=42), '42')


async def test_textarea(user: User):
    await _assert_markdown(user, lambda: ui.textarea('Notes', value='some text'), 'Notes: some text')


async def test_chat_message(user: User):
    await _assert_markdown(user, lambda: ui.chat_message('Hello there!', name='Alice'), '**Alice**: Hello there!')


async def test_dialog(user: User):
    def build(value: bool) -> None:
        ui.label('Visible')
        with ui.dialog(value=value):
            ui.label('Nested content')
    await _assert_markdown(user, lambda: build(value=False), 'Visible')
    await _assert_markdown(user, lambda: build(value=True), 'Visible\n\nNested content')


async def test_context_menu(user: User):
    def build() -> None:
        with ui.card():
            ui.label('Right-click me')
            with ui.context_menu():
                ui.label('Nested content')
    await _assert_markdown(user, build, 'Right-click me')


async def test_invisible_elements(user: User):
    await _assert_markdown(user, ui.dark_mode, '')
    await _assert_markdown(user, ui.colors, '')
    await _assert_markdown(user, lambda: ui.slider(min=0, max=100, value=50), '')
    await _assert_markdown(user, lambda: ui.label('Hidden').set_visibility(False), '')


async def test_select(user: User):
    abc = ['A', 'B', 'C']
    xyz = {'X': 'x', 'Y': 'y', 'Z': 'z'}
    await _assert_markdown(user, lambda: ui.select(abc, value='B'), 'B')
    await _assert_markdown(user, lambda: ui.select(abc, value='B', label='Choice'), 'Choice: B')
    await _assert_markdown(user, lambda: ui.select(abc, value=['A', 'B', 'C'], multiple=True), 'A, B, C')
    await _assert_markdown(user, lambda: ui.select(xyz, value='Y'), 'y')
    await _assert_markdown(user, lambda: ui.select(xyz, value='Y', label='Letter'), 'Letter: y')
    await _assert_markdown(user, lambda: ui.select(xyz, value=['X', 'Y', 'Z'], multiple=True), 'x, y, z')


async def test_radio(user: User):
    await _assert_markdown(user, lambda: ui.radio(['X', 'Y', 'Z'], value='Y'), 'Y')


async def test_badge(user: User):
    await _assert_markdown(user, lambda: ui.badge('NEW'), 'NEW')


async def test_chip(user: User):
    await _assert_markdown(user, lambda: ui.chip('Tag'), 'Tag')
    await _assert_markdown(user, lambda: ui.chip('Tag').set_value(False), '')


async def test_html(user: User):
    await _assert_markdown(user, lambda: ui.html('<b>Bold text</b>'), '<b>Bold text</b>')


async def test_menu(user: User):
    def build(value: bool) -> None:
        with ui.menu(value=value):
            ui.menu_item('Item 1')
            ui.menu_item('Item 2')
    await _assert_markdown(user, lambda: build(value=False), '')
    await _assert_markdown(user, lambda: build(value=True), 'Item 1\n\nItem 2')


async def test_notification(user: User):
    def build() -> None:
        ui.notification('Hello notification!')
        ui.label('Page content')
    await _assert_markdown(user, build, 'Page content\n\nHello notification!')


async def _assert_markdown(user: User, build: Callable, expected: str) -> None:
    @ui.page('/', markdown=True)
    def _():
        build()
    response = await user.http_client.get('/', headers={'Accept': 'text/markdown'})
    assert response.headers.get('X-NiceGUI-Content') == 'page'
    assert response.status_code == 200
    assert 'text/markdown' in response.headers['content-type']
    assert response.text.strip() == f'# NiceGUI\n\n{expected}'.strip()
