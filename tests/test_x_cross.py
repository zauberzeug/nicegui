import asyncio
import re
from uuid import uuid4

from nicegui import ui
from nicegui.client import Client
from nicegui.nicegui import _on_handshake
from nicegui.testing import User


async def open_any(user: User, path: str):
    """Like User.open but tolerates HTTP 404 (the deep-link status is a known, out-of-scope issue)."""
    response = await user.http_client.get(path, follow_redirects=True)
    match = re.search(r"'client_id': '([0-9a-f-]+)'", response.text)
    assert match is not None
    user.client = Client.instances[match.group(1)]
    user.back_history.append(path)
    user._patch_outbox()
    await _on_handshake(f'test-{uuid4()}', {'client_id': user.client.id, 'tab_id': user.tab_id, 'document_id': str(uuid4())})


async def test_6539_async_builder_stops_after_404_remaining_path(user: User):
    async def slow():
        ui.label('early content')
        await asyncio.sleep(0.2)
        ui.label('late content')

    @ui.page('/')
    @ui.page('/{_:path}')
    def index():
        ui.link('Go', '/slow/unknown')
        ui.sub_pages({'/': lambda: ui.label('home'), '/slow': slow})

    await open_any(user, '/')
    user.find('Go').click()
    await user.should_see('404: sub page /slow/unknown not found')
    await asyncio.sleep(0.5)
    await user.should_not_see('late content')


async def test_6300_404_retracted_when_nested_created_after_await(user: User):
    @ui.page('/')
    @ui.page('/{_:path}')
    def index():
        ui.sub_pages({'/': lambda: ui.label('main page'), '/other': other})

    async def other():
        ui.label('other page')
        await asyncio.sleep(0.5)
        ui.sub_pages({'/': lambda: ui.label('sub main page'), '/a': lambda: ui.label('sub A page')})

    await open_any(user, '/other/a')
    await asyncio.sleep(1.0)
    await user.should_see('sub A page')
    await user.should_see('other page')
    await user.should_not_see('not found')


async def test_6300_unknown_path_keeps_404_when_routes_added_late(user: User):
    @ui.page('/')
    @ui.page('/{_:path}')
    def index():
        ui.sub_pages({'/': lambda: ui.label('main page'), '/other': other})

    async def other():
        ui.label('other page')
        sub = ui.sub_pages({'/': lambda: ui.label('sub main page')})
        await asyncio.sleep(0.5)
        sub.add('/a', lambda: ui.label('sub A page'))

    await open_any(user, '/other/zzz')
    await asyncio.sleep(1.0)
    await user.should_see('404: sub page /other/zzz not found')
    await user.should_not_see('sub main page')


async def test_6300_nested_survives_parent_without_match(user: User):
    @ui.page('/')
    def index():
        with ui.sub_pages({'/other': lambda: ui.label('other page')}):
            ui.sub_pages({'/': lambda: ui.label('nested main page')})

    await open_any(user, '/')
    await user.should_see('nested main page')


async def test_6300_error_not_replaced_by_404(user: User):
    def broken():
        raise Exception('test exception')  # pylint: disable=broad-exception-raised

    @ui.page('/')
    @ui.page('/{_:path}')
    def index():
        ui.link('Go', '/other/deep')
        ui.sub_pages({'/': lambda: ui.label('main page'), '/other': broken})

    await open_any(user, '/')
    user.find('Go').click()
    await asyncio.sleep(0.3)
    await user.should_see('500: sub page /other/deep produced an error')


async def test_repro_6539_direct_load_deep_link(user: User):
    """Direct load (not client nav) of /slow/unknown with an async builder."""
    async def slow():
        ui.label('early content')
        await asyncio.sleep(0.2)
        ui.label('late content')

    @ui.page('/')
    @ui.page('/{_:path}')
    def index():
        ui.sub_pages({'/': lambda: ui.label('home'), '/slow': slow})

    await open_any(user, '/slow/unknown')
    await asyncio.sleep(0.6)
    await user.should_see('404: sub page /slow/unknown not found')
    await user.should_not_see('late content')


async def test_repro_6300_deep_link_builder_content_survives(user: User):
    """Async builder that creates content before its await and nested sub_pages after: content must not be wiped."""
    @ui.page('/')
    @ui.page('/{_:path}')
    def index():
        ui.sub_pages({'/': lambda: ui.label('main page'), '/slow': slow})

    async def slow():
        ui.label('early content')
        await asyncio.sleep(0.3)
        ui.sub_pages({'/': lambda: ui.label('n main'), '/x': lambda: ui.label('n X')})
        ui.label('late content')

    await open_any(user, '/slow/x')
    await asyncio.sleep(0.8)
    await user.should_see('early content')
    await user.should_see('late content')
    await user.should_see('n X')
    await user.should_not_see('not found')


async def test_reconcile_show_404_false_keeps_builder_content(user: User):
    """With show_404=False no 404 stands, so the builder's content must stay."""
    async def slow():
        ui.label('early content')
        await asyncio.sleep(0.2)
        ui.label('late content')

    @ui.page('/')
    @ui.page('/{_:path}')
    def index():
        ui.sub_pages({'/': lambda: ui.label('home'), '/slow': slow}, show_404=False)

    await open_any(user, '/slow/unknown')
    await asyncio.sleep(0.6)
    await user.should_see('early content')
    await user.should_see('late content')


async def test_reconcile_stale_builder_callback_keeps_newer_error_page(user: User):
    """An old builder's done-callback firing after navigation to an erroring page must not delete the 500."""
    async def slow():
        ui.label('early content')
        await asyncio.sleep(0.1)

    def broken():
        raise Exception('test exception')  # pylint: disable=broad-exception-raised

    holder = {}

    @ui.page('/')
    @ui.page('/{_:path}')
    def index():
        ui.link('Slow', '/slow/deep')
        ui.link('Broken', '/broken/deep')
        holder['sub'] = ui.sub_pages({'/': lambda: ui.label('home'), '/slow': slow, '/broken': broken})

    await open_any(user, '/')
    user.find('Slow').click()
    await user.should_see('404: sub page /slow/deep not found')
    sub = holder['sub']
    old_task = next(iter(sub._active_tasks))  # pylint: disable=protected-access
    await asyncio.sleep(0.5)
    user.find('Broken').click()
    await user.should_see('500: sub page /broken/deep produced an error')
    sub._handle_builder_done(old_task)  # pylint: disable=protected-access  # the stale callback arriving late
    await user.should_see('500: sub page /broken/deep produced an error')
