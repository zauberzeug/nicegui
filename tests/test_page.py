import asyncio
import functools
import re
from typing import Literal

import httpx2
import pytest
from fastapi import HTTPException
from fastapi.responses import PlainTextResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from nicegui import app, background_tasks, context, ui
from nicegui.testing import Screen, User


def test_page(screen: Screen):
    @ui.page('/')
    def page():
        ui.label('Hello, world!')

    screen.open('/')
    screen.should_contain('NiceGUI')
    screen.should_contain('Hello, world!')


def test_custom_title(screen: Screen):
    @ui.page('/', title='My Custom Title')
    def page():
        ui.label('Hello, world!')

    screen.open('/')
    screen.should_contain('My Custom Title')
    screen.should_contain('Hello, world!')


def test_route_with_custom_path(screen: Screen):
    @ui.page('/test_route')
    def page():
        ui.label('page with custom path')

    screen.open('/test_route')
    screen.should_contain('page with custom path')


def test_link_to_page_by_passing_function(screen: Screen):
    @ui.page('/subpage')
    def subpage():
        ui.label('the subpage')

    @ui.page('/')
    def page():
        ui.link('link to subpage', subpage)

    screen.open('/')
    screen.click('link to subpage')
    screen.should_contain('the subpage')


def test_creating_new_page_after_startup(screen: Screen):
    screen.start_server()

    @ui.page('/late_page')
    def page():
        ui.label('page created after startup')

    screen.open('/late_page')
    screen.should_contain('page created after startup')


def test_wait_for_connected(screen: Screen):
    label: ui.label | None = None

    async def load() -> None:
        assert label
        label.text = 'loading...'
        # we can not use asyncio.create_task() here because we are on a different thread than the NiceGUI event loop
        background_tasks.create(takes_a_while())

    async def takes_a_while() -> None:
        await asyncio.sleep(0.1)
        assert label
        label.text = 'delayed data has been loaded'

    @ui.page('/')
    async def page():
        nonlocal label
        label = ui.label()
        await ui.context.client.connected()
        await load()

    screen.open('/')
    screen.should_contain('delayed data has been loaded')


def test_wait_for_disconnect(screen: Screen):
    events = []

    @ui.page('/', reconnect_timeout=0)
    async def page():
        await ui.context.client.connected()
        events.append('connected')
        await ui.context.client.disconnected()
        events.append('disconnected')

    screen.open('/')
    screen.wait(0.5)
    screen.open('/')
    screen.wait_for(lambda: len(events) == 3)
    screen.wait(0.1)
    assert events == ['connected', 'disconnected', 'connected']


def test_wait_for_disconnect_without_awaiting_connected(screen: Screen):
    events = []

    @ui.page('/', reconnect_timeout=0)
    async def page():
        await ui.context.client.disconnected()
        events.append('disconnected')

    screen.open('/')
    screen.wait(0.5)
    screen.open('/')
    screen.wait_for(lambda: len(events) == 1)
    screen.wait(0.1)
    assert events == ['disconnected']


def test_adding_elements_after_connected(screen: Screen):
    @ui.page('/')
    async def page():
        ui.label('before')
        await ui.context.client.connected()
        ui.label('after')

    screen.open('/')
    screen.should_contain('before')
    screen.should_contain('after')


def test_exception(screen: Screen):
    exceptions: list[Exception] = []

    @ui.page('/')
    def page():
        ui.on_exception(exceptions.append)
        raise RuntimeError('some exception')

    screen.allowed_js_errors.append('/ - Failed to load resource')
    screen.open('/')
    screen.should_contain('500')
    screen.should_contain('Server error')
    screen.assert_py_logger('ERROR', 'some exception')
    assert not exceptions, 'ui.on_exception is for in-page exceptions (after page sent to browser)'


def test_exception_after_connected(screen: Screen):
    exceptions: list[Exception] = []

    @ui.page('/')
    async def page():
        ui.on_exception(exceptions.append)
        await ui.context.client.connected()
        ui.label('this is shown')
        raise RuntimeError('some exception')

    screen.open('/')
    screen.should_contain('this is shown')
    screen.assert_py_logger('ERROR', 'some exception')
    assert exceptions, 'in-page exception should be caught by ui.on_exception'


def test_api_exception(screen: Screen):
    @app.get('/')
    def api_exception():
        raise RuntimeError('some exception in a GET endpoint')

    screen.allowed_js_errors.append('/ - Failed to load resource')
    screen.open('/')
    screen.should_contain('Internal Server Error')


@pytest.mark.parametrize('exception_class', [HTTPException, StarletteHTTPException])
def test_api_http_exception_404_returns_json(screen: Screen, exception_class: type) -> None:
    @app.get('/api/missing')
    def api_missing():
        raise exception_class(404, 'item not found')

    screen.start_server()
    response = httpx2.get(f'http://localhost:{Screen.PORT}/api/missing')
    assert response.status_code == 404, 'status code should be forwarded'
    assert response.headers['content-type'].startswith('application/json'), \
        "endpoints raising HTTPException(404) should get FastAPI's default JSON response, not NiceGUI's HTML error page"
    assert response.json() == {'detail': 'item not found'}


def test_ui_page_http_exception_404_keeps_html(screen: Screen):
    @ui.page('/blog/{id_}')
    def blog(id_: int):
        if id_ != 1:
            raise HTTPException(404, 'blog post not found')
        ui.label(f'Blog post {id_}')

    screen.start_server()
    response = httpx2.get(f'http://localhost:{Screen.PORT}/blog/99')
    assert response.status_code == 404, 'status code should be forwarded'
    assert response.headers['content-type'].startswith('text/html'), \
        'ui.page raising HTTPException(404) should render the HTML error page for browsers'


def test_normal_response_when_async_page_is_cancelled(screen: Screen):
    @ui.page('/')
    async def page():
        task = asyncio.current_task()
        assert task is not None
        task.cancel()
        ui.label('The end')

    screen.start_server()
    response = httpx2.get(f'http://localhost:{Screen.PORT}/')
    assert response.status_code == 200, 'page cancelling its own task should still return a normal response'
    assert 'The end' in response.text, 'elements created before the cancellation takes effect should be served'
    screen.assert_py_logger('WARNING', re.compile('Page building for / was cancelled'))


def test_error_page_when_client_is_deleted_during_page_build(screen: Screen):
    @ui.page('/')
    async def page():
        button = ui.button('Click me')
        context.client.delete()  # stand-in for pruning or user code deleting the client during the page build
        await button.clicked()

    screen.start_server()
    response = httpx2.get(f'http://localhost:{Screen.PORT}/')
    assert response.status_code == 500, ('a deleted client must be served an error page, not a normal page '
                                         'whose handshake would fail and reload-loop')
    screen.assert_py_logger('WARNING', re.compile('Page building for / was cancelled because the client was deleted'))


def test_page_with_args(screen: Screen):
    @ui.page('/page/{id_}')
    def page(id_: int):
        ui.label(f'Page {id_}')

    screen.open('/page/42')
    screen.should_contain('Page 42')


def test_adding_elements_during_onconnect(screen: Screen):
    @ui.page('/')
    def page():
        ui.label('Label 1')
        ui.context.client.on_connect(lambda: ui.label('Label 2'))

    screen.open('/')
    screen.should_contain('Label 2')


def test_async_connect_handler(screen: Screen):
    @ui.page('/')
    def page():
        async def run_js():
            result.text = await ui.run_javascript('41 + 1')
        result = ui.label()
        ui.context.client.on_connect(run_js)

    screen.open('/')
    screen.should_contain('42')


@pytest.mark.parametrize('unocss', [None, 'mini', 'wind3', 'wind4'])
def test_dark_mode(screen: Screen, unocss: Literal['mini', 'wind3', 'wind4'] | None):
    app.config.unocss = unocss

    @ui.page('/auto', dark=None)
    def page():
        ui.label('A').classes('text-blue-400 dark:text-red-400')

    @ui.page('/light', dark=False)
    def light_page():
        ui.label('B').classes('text-blue-400 dark:text-red-400')

    @ui.page('/dark', dark=True)
    def dark_page():
        ui.label('C').classes('text-blue-400 dark:text-red-400')

    blue = 'oklch(0.707 0.165 254.624)'
    red = 'oklch(0.704 0.191 22.216)'
    white = 'rgba(0, 0, 0, 0)'
    black = 'rgba(18, 18, 18, 1)'

    screen.open('/auto')
    assert screen.find('A').value_of_css_property('color') == blue
    assert screen.find_by_tag('body').value_of_css_property('background-color') == white

    screen.open('/light')
    assert screen.find('B').value_of_css_property('color') == blue
    assert screen.find_by_tag('body').value_of_css_property('background-color') == white

    screen.open('/dark')
    assert screen.find('C').value_of_css_property('color') == red
    assert screen.find_by_tag('body').value_of_css_property('background-color') == black


def test_returning_custom_response(screen: Screen):
    @ui.page('/')
    def page(plain: bool = False):
        if plain:
            return PlainTextResponse('custom response')
        else:
            ui.label('normal NiceGUI page')

    screen.open('/')
    screen.should_contain('normal NiceGUI page')
    screen.should_not_contain('custom response')
    screen.open('/?plain=true')
    screen.should_contain('custom response')
    screen.should_not_contain('normal NiceGUI page')


def test_returning_custom_response_async(screen: Screen):
    @ui.page('/')
    async def page(plain: bool = False):
        await asyncio.sleep(0.01)  # simulates a db request or similar
        if plain:
            return PlainTextResponse('custom response')
        else:
            ui.label('normal NiceGUI page')

    screen.open('/')
    screen.should_contain('normal NiceGUI page')
    screen.should_not_contain('custom response')
    screen.open('/?plain=true')
    screen.should_contain('custom response')
    screen.should_not_contain('normal NiceGUI page')


def test_warning_about_to_late_responses(screen: Screen):
    @ui.page('/')
    async def page():
        await ui.context.client.connected()
        ui.label('NiceGUI page')
        return PlainTextResponse('custom response')

    screen.open('/')
    screen.should_contain('NiceGUI page')
    screen.assert_py_logger('ERROR', re.compile('it was returned after the HTML had been delivered to the client'))


def test_ip(screen: Screen):
    @ui.page('/')
    def page():
        ui.label(ui.context.client.ip or 'unknown')

    screen.open('/')
    screen.should_contain('127.0.0.1')


@pytest.mark.parametrize('path', ['/', None])
def test_multicast(screen: Screen, path: str | None):
    def update():
        for client in app.clients(path):
            with client:
                ui.label('added')

    @ui.page('/')
    def page():
        ui.button('add label', on_click=update)

    screen.open('/')
    screen.switch_to(1)
    screen.open('/')
    screen.click('add label')
    screen.should_contain('added')
    screen.switch_to(0)
    screen.should_contain('added')


@pytest.mark.parametrize('global_lang', ['', 'de'])
def test_html_lang_attribute(screen: Screen, global_lang: str):
    screen.ui_run_kwargs['language'] = global_lang or None

    @ui.page('/')
    def page():
        ui.label('Hello')

    @ui.page('/swiss-german', language='de-CH')
    def swiss_german_page():
        ui.label('Grüezi')

    @ui.page('/undeclared-lang', language=None)
    def undeclared_lang_page():
        ui.label('Ciao')

    def html_tag(path: str) -> str:
        response = httpx2.get(f'http://localhost:{Screen.PORT}{path}')
        return re.search(r'<html[^>]*>', response.text).group()  # type: ignore[union-attr]

    screen.open('/')
    screen.should_contain('Hello')
    assert screen.find_by_tag('html').get_attribute('lang') == global_lang
    assert html_tag('/') == (f'<html lang="{global_lang}">' if global_lang else '<html dir="ltr">')

    screen.open('/swiss-german')
    screen.should_contain('Grüezi')
    assert screen.find_by_tag('html').get_attribute('lang') == 'de-CH'
    assert html_tag('/swiss-german') == '<html lang="de-CH">'

    screen.open('/undeclared-lang')
    screen.should_contain('Ciao')
    assert screen.find_by_tag('html').get_attribute('lang') == ''
    assert html_tag('/undeclared-lang') == '<html dir="ltr">'


def test_warning_if_response_takes_too_long(screen: Screen):
    @ui.page('/', response_timeout=0.5)
    async def page():
        await asyncio.sleep(1)
        ui.label('all done')

    screen.allowed_js_errors.append('/ - Failed to load resource')
    screen.open('/')
    screen.should_contain('500')
    screen.should_contain('Server error')
    screen.should_contain('The page took longer than the response_timeout of 0.5 seconds to build.')
    screen.assert_py_logger('WARNING', re.compile('Response for / not ready after 0.5 seconds'))


async def test_async_page_does_not_leak_event_wait_tasks(user: User):
    @ui.page('/')
    async def page():
        ui.label('Hello')

    for _ in range(5):
        await user.open('/')
    await asyncio.sleep(0.1)
    assert not any(
        t.get_name().startswith('wait for connection') and not t.done()
        for t in asyncio.all_tasks()
    ), 'connection-wait tasks should be cancelled after page coroutine completes'


async def test_page_exception_with_nameless_async_handler(user: User, caplog: pytest.LogCaptureFixture):
    handled: list[str] = []

    async def handler(_request, exception: Exception, *, prefix: str) -> None:
        handled.append(f'{prefix}: {exception}')

    app.add_exception_handler(ValueError, functools.partial(handler, prefix='handled'))
    app.on_page_exception(lambda: ui.label('custom error page'))

    @ui.page('/')
    def page():
        raise ValueError('boom')

    response = await user.http_client.get('/')
    await asyncio.sleep(0)

    assert response.status_code == 500
    assert 'custom error page' in response.text, 'the page exception handler should render the error page'
    assert handled == ['handled: boom'], 'the async exception handler should run'
    assert all('boom' in record.message for record in caplog.records)
    caplog.clear()
