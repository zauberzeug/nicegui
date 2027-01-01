import asyncio
import sys
from typing import TYPE_CHECKING

import httpx2
import pytest
from fastapi import FastAPI
from selenium.webdriver import ActionChains
from selenium.webdriver.common.keys import Keys

from nicegui import APIRouter, PageArguments, app, background_tasks, ui
from nicegui.testing import Screen, User

if TYPE_CHECKING:
    from decimal import Decimal

# pylint: disable=missing-function-docstring


def test_switching_between_sub_pages(screen: Screen):
    calls = {'index': 0, 'a': 0, 'b': 0}

    @ui.page('/')
    @ui.page('/b')
    def index():
        calls['index'] += 1
        ui.label('Index')
        ui.sub_pages({
            '/': sub_page_a,
            '/b': sub_page_b,
        })

    def sub_page_a():
        calls['a'] += 1
        ui.label('Page A')
        ui.link('Go to B', '/b')
        ui.link('Go to B with slash', '/b/')

    def sub_page_b():
        calls['b'] += 1
        ui.label('Page B')
        ui.link('Go to A', '/')
        ui.link('Go to B with slash', '/b/')

    screen.open('/')
    screen.should_contain('Index')
    screen.should_contain('Page A')
    screen.should_not_contain('Page B')
    assert calls == {'index': 1, 'a': 1, 'b': 0}

    screen.click('Go to B')
    screen.should_contain('Index')
    screen.should_contain('Page B')
    screen.should_not_contain('Page A')
    assert calls == {'index': 1, 'a': 1, 'b': 1}

    screen.wait_for(lambda: screen.current_path == '/b')
    screen.selenium.back()
    screen.should_contain('Index')
    screen.should_contain('Page A')
    screen.should_not_contain('Page B')
    assert calls == {'index': 1, 'a': 2, 'b': 1}

    screen.selenium.forward()
    screen.should_contain('Index')
    screen.should_contain('Page B')
    screen.should_not_contain('Page A')
    assert calls == {'index': 1, 'a': 2, 'b': 2}

    screen.click('Go to A')
    screen.should_contain('Page A')
    assert calls == {'index': 1, 'a': 3, 'b': 2}
    screen.click('Go to B with slash')
    screen.should_contain('Page B')
    assert calls == {'index': 1, 'a': 3, 'b': 3}

    screen.click('Go to B with slash')
    screen.should_contain('Page B')
    assert calls == {'index': 1, 'a': 3, 'b': 3}, 'no rebuilding if path stays the same'


@pytest.mark.parametrize('strategy', ['lambda', 'dict'])
def test_passing_data_to_sub_page(screen: Screen, strategy: str):
    @ui.page('/')
    @ui.page('/other')
    def index():
        title = ui.label()
        if strategy == 'lambda':
            ui.sub_pages({
                '/': lambda: main(title),
                '/other': lambda: other(title)
            })
        else:
            ui.sub_pages({
                '/': main,
                '/other': other
            }, data={'title': title})

    def main(title: ui.label):
        title.text = 'main title'
        ui.link('Go to other', '/other')

    def other(title: ui.label):
        title.text = 'other title'
        ui.link('Go to main', '/')

    screen.open('/')
    screen.should_contain('main title')

    screen.click('Go to other')
    screen.should_contain('other title')

    screen.click('Go to main')
    screen.should_contain('main title')


def test_opening_sub_pages_directly(screen: Screen):
    @ui.page('/')
    @ui.page('/{_:path}')
    def index():
        ui.sub_pages({
            '/one': one,
            '/two': two,
        })

    def one():
        ui.label('one')

    def two():
        ui.label('two')

    screen.open('/one')
    screen.should_contain('one')
    screen.should_not_contain('two')

    screen.open('/two')
    screen.should_contain('two')
    screen.should_not_contain('one')

    screen.open('/one/')  # having a slash at the end of the path should not cause an error
    screen.should_contain('one')
    screen.should_not_contain('two')


def test_nested_sub_pages_basic(screen: Screen):
    calls = {'index': 0, 'main': 0, 'sub': 0}

    @ui.page('/')
    @ui.page('/{_:path}')
    def index():
        calls['index'] += 1
        ui.link('Go to main', '/')
        ui.link('Go to sub', '/sub')
        ui.sub_pages({
            '/': main,
            '/sub': sub,
        })

    def main():
        calls['main'] += 1
        ui.label('main page')

    def sub():
        calls['sub'] += 1
        ui.label('sub page')
        ui.link('Go to A', '/sub/a')
        ui.link('Go to B', '/sub/b')
        ui.link('Go to bad path', '/sub/b/bad')
        ui.sub_pages({
            '/': sub_main,
            '/a': sub_page_a,
            '/b': sub_page_b
        })

    def sub_main():
        ui.label('sub main page')

    def sub_page_a():
        ui.label('sub A page')

    def sub_page_b():
        ui.label('sub B page')

    screen.open('/')
    screen.should_contain('main page')
    assert calls == {'index': 1, 'main': 1, 'sub': 0}

    screen.click('Go to sub')
    screen.should_contain('sub main page')
    assert calls == {'index': 1, 'main': 1, 'sub': 1}

    screen.click('Go to A')
    screen.should_contain('sub A page')
    assert calls == {'index': 1, 'main': 1, 'sub': 1}

    screen.click('Go to B')
    screen.should_contain('sub B page')
    assert calls == {'index': 1, 'main': 1, 'sub': 1}

    screen.click('Go to bad path')
    screen.should_contain('404: sub page /sub/b/bad not found')
    assert calls == {'index': 1, 'main': 1, 'sub': 1}

    screen.click('Go to main')
    screen.should_contain('main page')
    screen.should_not_contain('sub main page')
    screen.should_not_contain('sub A page')
    screen.should_not_contain('sub B page')
    assert calls == {'index': 1, 'main': 2, 'sub': 1}

    screen.open('/sub/a')
    screen.should_contain('sub A page')
    assert calls == {'index': 2, 'main': 2, 'sub': 2}


def test_nested_sub_pages_on_root_path(screen: Screen):
    @ui.page('/')
    @ui.page('/{_:path}')
    def index():
        ui.link('Go to content', '/content')
        ui.link('Go to bad path', '/bad_path')
        ui.sub_pages({'/': home1})

    def home1():
        ui.label('home1')
        ui.sub_pages({
            '/': home2,
            '/content': content,
        })

    def home2():
        ui.label('home2')

    async def content():
        await asyncio.sleep(0.2)
        ui.label('some content')

    screen.allowed_js_errors.append('/bad_path - Failed to load resource')
    screen.open('/')
    screen.should_not_contain('some content')
    screen.should_contain('home1')
    screen.should_contain('home2')

    screen.click('Go to content')
    screen.should_contain('some content')
    screen.should_contain('home1')
    screen.should_not_contain('home2')

    screen.click('Go to bad path')
    screen.should_contain('404: sub page /bad_path not found')
    screen.should_contain('home1')
    screen.should_not_contain('home2')
    screen.should_not_contain('some content')

    screen.open('/content')
    screen.should_contain('some content')
    screen.should_contain('home1')
    screen.should_not_contain('home2')
    screen.should_not_contain('404: sub page')


def test_async_nested_sub_pages(screen: Screen):
    calls = {
        'index': 0,
        'sleep': 0,
        'sleep_main': 0,
        'background': 0,
        'background_main': 0,
    }

    @ui.page('/')
    @ui.page('/{_:path}')
    def index():
        calls['index'] += 1
        ui.link('Go to sleep', '/sleep')
        ui.link('Go to background', '/background')
        ui.sub_pages({
            '/sleep': sleep,
            '/background': background,
        })

    async def sleep():
        calls['sleep'] += 1
        await asyncio.sleep(0.1)
        ui.sub_pages({'/': sleep_main})

    def background():
        async def add():
            await asyncio.sleep(0.05)
            with content:
                ui.sub_pages({'/': background_main})

        calls['background'] += 1
        content = ui.column()
        background_tasks.create(add(), name='lazy_content')

    def sleep_main():
        calls['sleep_main'] += 1
        ui.label('sleep main page')

    def background_main():
        calls['background_main'] += 1
        ui.label('background main page')

    screen.open('/sleep')
    screen.should_contain('sleep main page')
    assert calls == {'index': 1, 'sleep': 1, 'sleep_main': 1, 'background': 0, 'background_main': 0}

    screen.open('/background')
    screen.should_contain('background main page')
    assert calls == {'index': 2, 'sleep': 1, 'sleep_main': 1, 'background': 1, 'background_main': 1}

    screen.click('Go to sleep')
    screen.should_contain('sleep main page')
    assert calls == {'index': 2, 'sleep': 2, 'sleep_main': 2, 'background': 1, 'background_main': 1}

    screen.click('Go to background')
    screen.should_contain('background main page')
    assert calls == {'index': 2, 'sleep': 2, 'sleep_main': 2, 'background': 2, 'background_main': 2}


def test_nested_sub_pages_rebuilt_after_navigation(screen: Screen):
    @ui.page('/')
    @ui.page('/{_:path}')
    def index():
        ui.sub_pages({'/users': users})

    def users():
        ui.link('Go to user 43', '/users/43')
        ui.button('Rebuild', on_click=details.refresh)
        details()

    @ui.refreshable
    def details():
        ui.sub_pages({'/{id}': lambda id: ui.label(f'User {id}')})

    screen.open('/users/42')
    screen.should_contain('User 42')

    screen.click('Go to user 43')
    screen.should_contain('User 43')

    screen.click('Rebuild')
    screen.should_contain('User 43')


def test_parameterized_sub_pages(screen: Screen):
    calls = {'index': 0, 'main': 0}

    @ui.page('/')
    @ui.page('/one-{_:path}')
    @ui.page('/two/{_:path}')
    def index():
        calls['index'] += 1
        ui.link('Go to main', '/')
        ui.link('Go to one', '/one-1')
        ui.link('Go to two', '/two/two')
        ui.link('Go to wrong match', '/two-3')
        ui.sub_pages({
            '/': main,
            '/one-{idx}': one,
            '/two/{idx}': two,
        })

    def main():
        calls['main'] += 1
        ui.label('main_content')

    def one(idx: int):
        ui.label(f'one-{idx}-{isinstance(idx, int)}')

    def two(idx: str):
        ui.label(f'two-{idx}')

    screen.open('/')
    screen.should_contain('main_content')
    assert screen.current_path == '/'

    screen.click('Go to one')
    screen.should_contain('one-1-True')
    screen.wait_for(lambda: screen.current_path == '/one-1')

    screen.click('Go to two')
    screen.should_contain('two-two')
    screen.wait_for(lambda: screen.current_path == '/two/two')
    assert calls == {'index': 1, 'main': 1}

    screen.click('Go to wrong match')
    screen.should_not_contain('main_content', duration=0.5)
    screen.should_not_contain('one-1-True')
    screen.should_not_contain('two-two')
    screen.should_contain('404: sub page /two-3 not found')
    screen.wait_for(lambda: screen.current_path == '/two-3')

    assert calls == {'index': 1, 'main': 2}, 'main re-evaluates to determine if a nested sub page might handle the path'


def test_sub_page_with_default_parameter(screen: Screen):
    @ui.page('/')
    @ui.page('/{_:path}')
    def index():
        ui.sub_pages({
            '/': item_page,
            '/{item}': item_page,
        })

    def item_page(item: str = 'nothing'):
        ui.label(f'item: {item}')

    screen.open('/')
    screen.should_contain('item: nothing')
    assert screen.current_path == '/'

    screen.open('/3')
    screen.should_contain('item: 3')
    assert screen.current_path == '/3'


def test_sub_page_changing_via_navigate_to(screen: Screen):
    calls = {'index': 0}

    @ui.page('/')
    @ui.page('/{_:path}')
    def index():
        calls['index'] += 1
        ui.button('Go', on_click=lambda: ui.navigate.to('/test'))
        ui.sub_pages({
            '/': main_content,
            '/{item}': item_content,
        })

    def main_content():
        ui.label('main-content')

    def item_content(item: str):
        ui.label(f'item: {item}')

    screen.open('/')
    screen.should_contain('main-content')

    screen.click('Go')
    screen.should_contain('item: test')

    assert calls == {'index': 1}


def test_navigate_to_new_tab_fallback(screen: Screen):
    """Test that ui.navigate.to with new_tab=True always uses normal navigation."""
    calls = {'index': 0}

    @ui.page('/')
    @ui.page('/{_:path}')
    def index():
        calls['index'] += 1
        ui.button('new tab', on_click=lambda: ui.navigate.to('/internal', new_tab=True))
        ui.sub_pages({
            '/': main_content,
            '/internal': internal_content,
        })

    def main_content():
        ui.label('main-content')

    def internal_content():
        ui.label('internal-content')

    screen.open('/')
    screen.should_contain('main-content')
    assert calls == {'index': 1}

    # even though this is a sub page route, new_tab=True should use normal navigation
    screen.click('new tab')
    screen.wait(0.5)
    screen.switch_to(1)
    screen.should_contain('internal-content')
    assert calls == {'index': 2}


def test_adding_page_after_async_sub_page(screen: Screen):
    """reproduction of https://github.com/zauberzeug/nicegui/issues/5142"""
    @ui.page('/')
    @ui.page('/{_:path}')
    def index():
        pages = ui.sub_pages({'/': main})
        pages.add('/other', lambda: ui.label('other page'))

    async def main():
        ui.label('main page')

    screen.open('/other')
    screen.should_contain('other page')


def test_adding_sub_pages_after_initialization(screen: Screen):
    @ui.page('/')
    @ui.page('/sub')
    def index():
        pages = ui.sub_pages({
            '/': main_content,
        })
        ui.button('Add sub page', on_click=lambda: pages.add('/sub', sub_content))

    def main_content():
        ui.button('Go to sub', on_click=lambda: ui.navigate.to('/sub'))

    def sub_content():
        ui.label('sub-content')

    screen.open('/')
    screen.click('Go to sub')
    screen.should_contain('404: sub page /sub not found')
    screen.wait_for(lambda: screen.current_path == '/sub')

    screen.click('Add sub page')
    screen.should_contain('sub-content')  # because browser points to /sub we see the sub page content
    assert screen.current_path == '/sub'


def test_browser_back_before_sub_pages_are_created(screen: Screen):
    calls = {'main': 0, 'other': 0}

    @ui.page('/')
    @ui.page('/other')
    def index():
        ui.button('Create sub pages', on_click=lambda: ui.sub_pages({'/': main, '/other': other}))

    def main():
        calls['main'] += 1
        ui.link('Go to other', '/other')

    def other():
        calls['other'] += 1
        ui.label('other page')

    screen.open('/')
    screen.click('Create sub pages')
    screen.click('Go to other')
    screen.should_contain('other page')
    screen.wait_for(lambda: screen.current_path == '/other')

    screen.selenium.refresh()
    screen.should_contain('Create sub pages')
    screen.selenium.back()
    screen.wait_for(lambda: screen.current_path == '/')
    screen.click('Create sub pages')
    screen.should_contain('Go to other')
    screen.should_not_contain('other page')
    assert calls == {'main': 2, 'other': 1}, 'the page we have left already is not built again'


def test_direct_access_to_sub_page_which_was_added_after_initialization(screen: Screen):
    calls = {'sub_content': 0}

    @ui.page('/')
    @ui.page('/sub')
    def index():
        pages = ui.sub_pages()
        pages.add('/', main_content)
        pages.add('/sub', sub_content)

    def main_content():
        ui.link('Go to sub', '/sub')

    def sub_content():
        calls['sub_content'] += 1
        ui.link('Go to main', '/')

    screen.open('/sub')
    screen.should_contain('Go to main')
    assert calls == {'sub_content': 1}
    assert screen.current_path == '/sub'

    screen.click('Go to main')
    screen.should_contain('Go to sub')
    screen.wait_for(lambda: screen.current_path == '/')
    assert calls == {'sub_content': 1}


@pytest.mark.parametrize('page_route', ['/foo/{_:path}', '/foo/sub', '/foo/sub/', '/{_:str}/sub'])
def test_starting_on_non_root_path(screen: Screen, page_route: str):
    @ui.page('/foo')
    @ui.page(page_route)
    def index():
        ui.sub_pages({'/': main_content, '/sub': sub_content}, root_path='/foo')

    def main_content():
        ui.label('main-content')
        ui.link('Go to sub', '/foo/sub')

    def sub_content():
        ui.label('sub-content')
        ui.link('Go to main', '/foo')

    screen.open('/foo/sub')
    screen.should_contain('sub-content')
    assert screen.current_path.rstrip('/') == '/foo/sub'

    screen.click('Go to main')
    screen.should_contain('main-content')
    screen.wait_for(lambda: screen.current_path == '/foo')

    screen.click('Go to sub')
    screen.should_contain('sub-content')
    screen.wait_for(lambda: screen.current_path.rstrip('/') == '/foo/sub')

    screen.click('Go to main')
    screen.should_contain('main-content')
    screen.wait_for(lambda: screen.current_path == '/foo')

    screen.click('Go to sub')
    screen.should_contain('sub-content')
    screen.wait_for(lambda: screen.current_path.rstrip('/') == '/foo/sub')


@pytest.mark.parametrize('root_path', ['/admin', '/admin/', '/admin;v1'])
def test_navigating_to_path_outside_root_path(screen: Screen, root_path: str):
    # regression test for https://github.com/zauberzeug/nicegui/issues/6385
    @ui.page('/')
    def index():
        ui.label('Index page')

    @ui.page('/other')
    def other():
        ui.label('Other page')

    page_path = root_path.rstrip('/')

    @ui.page(page_path)
    @ui.page(page_path + '/{_:path}')
    def admin():
        ui.sub_pages({'/': overview, '/users': users}, root_path=root_path)
        ui.link('Go to index', '/')
        ui.link('Go to other', '/other')

    def overview():
        ui.label('Admin overview')

    def users():
        ui.sub_pages({'/{id}': lambda id: ui.label(f'User {id}')})

    screen.open(page_path + '/users/42')
    screen.should_contain('User 42')

    screen.open(root_path)
    screen.should_contain('Admin overview')

    screen.click('Go to index')
    screen.should_contain('Index page')
    screen.should_not_contain('Admin overview')

    screen.open(root_path)
    screen.should_contain('Admin overview')

    screen.click('Go to other')
    screen.should_contain('Other page')
    screen.should_not_contain('Admin overview')


@pytest.mark.parametrize('root_path', ['/gui', '/gui/'])
@pytest.mark.parametrize('link', ['/guide', '/gui/guide'])
def test_link_starting_with_the_letters_of_the_path_prefix(screen: Screen, root_path: str, link: str):
    class ReverseProxy:

        def __init__(self, app) -> None:
            self.app = app

        async def __call__(self, scope, receive, send) -> None:
            if scope.get('path', '').startswith('/gui/'):
                path = '/' + scope['path'].removeprefix('/gui').lstrip('/')
                scope = {**scope, 'root_path': root_path, 'path': root_path + path}  # like uvicorn
            await self.app(scope, receive, send)

    app.add_middleware(ReverseProxy)

    @ui.page('/')
    def index():
        ui.sub_pages({'/': lambda: ui.label('Index page')})
        ui.markdown(f'[Go to guide]({link})')

    @ui.page('/guide')
    def guide():
        ui.label('Guide page')

    screen.open('/gui/')
    screen.should_contain('Index page')

    screen.click('Go to guide')
    screen.should_contain('Guide page')


@pytest.mark.parametrize('show_404', [True, False])
def test_links_pointing_to_path_which_is_not_a_sub_page(screen: Screen, show_404: bool):
    calls = {'index': 0, 'main': 0, 'sub': 0, 'other': 0}

    @ui.page('/')
    @ui.page('/sub')
    @ui.page('/other')
    def index():
        calls['index'] += 1
        ui.link('Go to main', '/')
        ui.link('Go to sub', '/sub')
        ui.link('Go to other', '/other')
        ui.sub_pages({'/': main, '/sub': sub}, show_404=show_404)

    def main():
        calls['main'] += 1
        ui.label('main page')

    def sub():
        calls['sub'] += 1
        ui.label('sub page')

    @ui.page('/other')
    def other():
        calls['other'] += 1
        ui.label('other page')

    screen.open('/')
    assert calls == {'index': 1, 'main': 1, 'sub': 0, 'other': 0}

    screen.click('Go to sub')
    screen.should_contain('sub page')
    assert calls == {'index': 1, 'main': 1, 'sub': 1, 'other': 0}
    screen.wait_for(lambda: screen.current_path == '/sub')

    screen.click('Go to other')
    screen.should_contain('other page')
    assert calls == {'index': 1, 'main': 2, 'sub': 1, 'other': 1}, \
        'main re-evaluates to determine if a nested sub page might handle the path'
    assert screen.current_path == '/other'


def test_navigate_to_path_which_is_not_a_sub_page(screen: Screen):
    @ui.page('/')
    def index():
        ui.button('Go to main', on_click=lambda: ui.navigate.to('/'))
        ui.button('Go to sub', on_click=lambda: ui.navigate.to('/sub'))
        ui.button('Go to other', on_click=lambda: ui.navigate.to('/other'))
        ui.sub_pages({'/': main, '/sub': sub})

    def main():
        ui.label('main page')

    def sub():
        ui.label('sub page')

    @ui.page('/other')
    def other():
        ui.label('other page')

    screen.open('/')
    screen.click('Go to sub')
    screen.should_contain('sub page')
    screen.wait_for(lambda: screen.current_path == '/sub')

    screen.click('Go to other')
    screen.should_contain('other page')
    assert screen.current_path == '/other'


@pytest.mark.parametrize('open_with', ['navigate_to', 'link'])
def test_multiple_sub_pages_with_same_path(screen: Screen, open_with: str):
    calls = {'main': 0, 'main2': 0, 'other': 0, 'other2': 0}

    @ui.page('/')
    def index():
        ui.sub_pages({'/': main, '/other': other})
        ui.sub_pages({'/': main2, '/other': other2})
        if open_with == 'navigate_to':
            ui.button('Go to other', on_click=lambda: ui.navigate.to('/other'))
        elif open_with == 'link':
            ui.link('Go to other', '/other')

    def main():
        calls['main'] += 1
        ui.label('main content')

    def main2():
        calls['main2'] += 1
        ui.label('main2 content')

    def other():
        calls['other'] += 1
        ui.label('other content')

    def other2():
        calls['other2'] += 1
        ui.label('other2 content')

    screen.open('/')
    screen.should_contain('main content')
    screen.should_contain('main2 content')
    screen.should_not_contain('other content')
    screen.should_not_contain('other2 content')
    assert calls == {'main': 1, 'main2': 1, 'other': 0, 'other2': 0}

    screen.click('Go to other')
    screen.should_contain('other content')
    screen.should_contain('other2 content')
    screen.should_not_contain('main content')
    screen.should_not_contain('main2 content')
    assert calls == {'main': 1, 'main2': 1, 'other': 1, 'other2': 1}


def test_async_sub_pages(screen: Screen):
    @ui.page('/')
    @ui.page('/{_:path}')
    def index():
        ui.toggle(['/', '/0.1', '/1.0'], value='/', on_change=lambda e: ui.navigate.to(e.value))
        ui.sub_pages({
            '/': main,
            '/{delay}': lambda delay: main(float(delay)),
        })

    async def main(delay: float = 0):
        ui.label(f'waiting for {delay} sec')
        await asyncio.sleep(delay)
        ui.label(f'after {delay} sec')

    screen.open('/')
    screen.should_contain('after 0 sec')

    screen.click('/0.1')
    screen.should_contain('after 0.1 sec')

    # below we ensure that quick page changes are not affected by the async sub page
    screen.click('/1.0')
    screen.wait(0.1)
    screen.click('/0.1')
    screen.wait(1)
    screen.should_contain('after 0.1 sec')
    screen.should_not_contain('after 1.0 sec', duration=0.5)


@pytest.mark.parametrize('use_page_arguments', [True, False])
@pytest.mark.parametrize('show_404', [True, False])
def test_sub_page_with_query_parameters(screen: Screen, use_page_arguments: bool, show_404: bool):
    calls = {'index': 0, 'main_content': 0}

    @ui.page('/')
    def index():
        calls['index'] += 1
        ui.link('Link to main', '/?access=link')
        ui.button('Button to main', on_click=lambda: ui.navigate.to('/?access=button'))
        ui.sub_pages({'/': with_page_arguments if use_page_arguments else with_parameter}, show_404=show_404)

    def with_page_arguments(args: PageArguments):
        calls['main_content'] += 1
        ui.label(f'access: {args.query_parameters["access"]}')

    def with_parameter(access: str):
        calls['main_content'] += 1
        ui.label(f'access: {access}')

    screen.open('/?access=direct')
    screen.should_contain('access: direct')
    assert calls == {'index': 1, 'main_content': 1}

    screen.click('Link to main')
    screen.should_contain('access: link')
    assert calls == {'index': 1, 'main_content': 2}

    screen.click('Button to main')
    screen.should_contain('access: button')
    assert calls == {'index': 1, 'main_content': 3}
    screen.wait_for(lambda: screen.current_path == '/?access=button')

    screen.click('Button to main')
    screen.should_contain('access: button')
    assert calls == {'index': 1, 'main_content': 3}, 'Should not rebuild when query param value stays the same'

    screen.click('Link to main')
    screen.should_contain('access: link')
    assert calls == {'index': 1, 'main_content': 4}, 'Should rebuild when query param value changes'

    screen.click('Link to main')
    screen.should_contain('access: link')
    assert calls == {'index': 1, 'main_content': 4}, 'Should not rebuild when clicking same link again'

    screen.wait_for(lambda: screen.current_path == '/?access=link')
    screen.selenium.back()
    screen.should_contain('access: button')
    assert calls == {'index': 1, 'main_content': 5}

    # NOTE: ignore this flaky test for now
    # screen.selenium.forward()
    # screen.should_contain('access: link')
    # assert calls == {'index': 1, 'main_content': 6}


def test_accessing_path_parameters_via_page_arguments(screen: Screen):
    @ui.page('/')
    @ui.page('/{path:path}')
    def index():
        ui.link('Link with parameter', '/link')
        ui.button('Button with parameter', on_click=lambda: ui.navigate.to('/button'))
        ui.sub_pages({
            '/': main_content,
            '/{parameter}': main_content,
        })

    def main_content(args: PageArguments):
        param = args.path_parameters.get('parameter', 'none')
        ui.label(f'param-{param}')

    screen.open('/')
    screen.should_contain('param-none')

    screen.open('/test')
    screen.should_contain('param-test')

    screen.click('Link with parameter')
    screen.should_contain('param-link')

    screen.click('Button with parameter')
    screen.should_contain('param-button')


def test_optional_parameters(screen: Screen):
    @ui.page('/')
    @ui.page('/{path:path}')
    def index():
        ui.link('Required only', '/test')
        ui.link('With query', '/hello?count=5&active=yes')
        ui.sub_pages({
            '/{name}': content_with_mixed_params,
        }, data={'source': 'data_dict'})

    def content_with_mixed_params(
        name: str,
        count: int = 1,
        active: str = 'no',
        source: str | None = None,
        missing: str = 'default',
    ):
        ui.label(f'name={name}, count={count}, active={active}, source={source}, missing={missing}')

    screen.open('/test')
    screen.should_contain('name=test, count=1, active=no, source=data_dict, missing=default')

    screen.click('With query')
    screen.should_contain('name=hello, count=5, active=yes, source=data_dict, missing=default')


def test_page_arguments_with_optional_parameters(screen: Screen):
    @ui.page('/')
    @ui.page('/{path:path}')
    def index():
        ui.link('Test PageArguments', '/user/123?role=admin')
        ui.sub_pages({
            '/': lambda: ui.label('main page'),
            '/user/{user_id}': user_page,
        }, data={'app_name': 'MyApp'})

    def user_page(
        args: PageArguments,
        user_id: str,
        role: str = 'guest',
        app_name: str | None = None,
    ):
        ui.label(f'path={args.path}, user_id={user_id}, role={role}, app={app_name}')

    screen.open('/')
    screen.click('Test PageArguments')
    screen.should_contain('path=/user/123, user_id=123, role=admin, app=MyApp')


async def test_pep604_optional_parameters_are_converted(user: User, caplog: pytest.LogCaptureFixture):
    def from_path(count: int | None = None):
        ui.label(f'path {type(count).__name__}:{count}')

    def from_query(count: int | None = None, ratio: float | None = None, name: str | None = None):
        ui.label(f'query {type(count).__name__}:{count} {type(ratio).__name__}:{ratio} {type(name).__name__}:{name}')

    def from_union(a: int | float | None = None, b: int | str | None = None, c: int | float = 0, d: float | int | None = None):
        ui.label(f'union {type(a).__name__}:{a} {type(b).__name__}:{b} {type(c).__name__}:{c} {type(d).__name__}:{d}')

    @ui.page('/')
    @ui.page('/{path:path}')
    def index():
        ui.sub_pages({
            '/path/{count}': from_path,
            '/query': from_query,
            '/union': from_union,
        })

    await user.open('/path/5')
    await user.should_see('path int:5')

    await user.open('/query?count=5&ratio=2.5&name=abc')
    await user.should_see('query int:5 float:2.5 str:abc')

    await user.open('/union?a=1.5&b=7&c=2&d=2')
    await user.should_see('union float:1.5 str:7 int:2 float:2.0')

    await user.open('/union?a=2&b=abc&c=1e3')
    await user.should_see('union int:2 str:abc float:1000.0 NoneType:None')

    await user.open('/union?a=abc')
    await user.should_see('500: sub page /union?a=abc produced an error')
    assert "could not convert 'abc' to int | float | None" in caplog.text
    caplog.clear()


async def test_string_annotations(user: User):
    # NOTE: string annotations as with `from __future__ import annotations`
    def page(args: 'PageArguments', count: 'int', ratio: 'float | None', price: 'Decimal'):
        ui.label(f'{args.path} {type(count).__name__}:{count} {type(ratio).__name__}:{ratio} {type(price).__name__}:{price}')
        ui.label(f'tag:{args.query_parameters.get("tag")}')
        ui.link('Add tag', '/5?ratio=2.5&tag=x')

    @ui.page('/')
    @ui.page('/{path:path}')
    def index():
        ui.sub_pages({'/{count}': page}, data={'price': 1.5})

    await user.open('/5?ratio=2.5')
    await user.should_see('/5 int:5 float:2.5 float:1.5')
    user.find('Add tag').click()
    await user.should_see('tag:x')


async def test_route_with_trailing_slash(user: User):
    @ui.page('/{_:path}')
    def index():
        ui.sub_pages({
            '/other/': lambda: ui.label('Other'),
            '/user/{name}/': lambda name: ui.label(f'User {name}'),
        })

    await user.open('/other')
    await user.should_see('Other')

    await user.open('/other/')
    await user.should_see('Other')

    await user.open('/user/Alice')
    await user.should_see('User Alice')


async def test_refreshable_as_page_builder(user: User):
    class Shop:
        def __init__(self, name: str) -> None:
            self.name = name

        @ui.refreshable_method
        def item(self, item_id: int) -> None:
            ui.label(f'{self.name} {item_id!r}')

    @ui.refreshable
    def item(item_id: int) -> None:
        ui.label(f'function {item_id!r}')

    @ui.page('/')
    @ui.page('/{_:path}')
    def index():
        ui.sub_pages({'/function/{item_id}': item, '/a/{item_id}': Shop('A').item, '/b/{item_id}': Shop('B').item})

    for path, text in {'/function/1': 'function 1', '/a/2': 'A 2', '/b/3': 'B 3'}.items():
        await user.open(path)
        await user.should_see(text)


@pytest.mark.parametrize('open_with', ['url', 'link', 'navigate_to', 'prefixed_url'])
@pytest.mark.parametrize('path, name, query', [
    ('/user/John%20Doe', 'John Doe', ''),
    ('/user/J%C3%BCrgen', 'Jürgen', ''),
    ('/user/a%3Fb%23c?x=1', 'a?b#c', 'x=1'),
    ('/user/100%2520', '100%20', ''),
    ('/user/a:b@c+d', 'a:b@c+d', ''),
])
async def test_percent_encoded_path_parameters(user: User, open_with: str, path: str, name: str, query: str):
    def user_page(args: PageArguments):
        current_path = ui.context.client.sub_pages_router.current_path
        ui.label(f'name={args.path_parameters["name"]}, query={args.query_parameters}, current_path={current_path}')

    @ui.page('/')
    @ui.page('/{_:path}')
    def index():
        ui.link('Link', path)
        ui.button('Button', on_click=lambda: ui.navigate.to(path))
        ui.sub_pages({'/': lambda: None, '/user/{name}': user_page})

    if open_with == 'url':
        await user.open(path)
    elif open_with == 'prefixed_url':
        user.http_client.headers['X-Forwarded-Prefix'] = '/my app'
        await user.open('/my%20app' + path)
    else:
        await user.open('/')
        user.find('Link' if open_with == 'link' else 'Button').click()
    await user.should_see(f'name={name}, query={query}, current_path={path}')


def test_sub_pages_with_url_fragments(screen: Screen):
    calls = {'index': 0, 'main': 0, 'targets': 0}

    @ui.page('/')
    @ui.page('/{_:path}')
    def index():
        calls['index'] += 1
        ui.sub_pages({
            '/': main,
            '/page': targets,
        })

    def main():
        calls['main'] += 1
        ui.label('Main page')
        ui.link('Go to bottom', '/page#the%20bottom')
        # extend content of main page so we can verify that scroll positions are reset when doing cross-page navigation
        for i in range(100):
            ui.label(f'Line {i}')

    def targets():
        calls['targets'] += 1
        ui.link_target('top')
        ui.label('Top target content')
        ui.link('Go to bottom', '/page#the%20bottom')
        for i in range(100):
            ui.label(f'Line {i}')
        ui.link_target('the bottom')
        ui.label('Bottom target content')
        ui.link('Go to top', '/page#top')
        ui.link('Back to main', '/')

    def scroll_y() -> int:
        return screen.selenium.execute_script('return window.scrollY')

    def scroll_has_settled() -> bool:
        y_before = scroll_y()
        screen.wait(0.2)
        return scroll_y() == y_before  # clicking while a smooth scroll is still moving the page would miss its target

    # Test 1: Direct navigation with fragment should work
    screen.open('/page#the%20bottom')
    screen.should_contain('Bottom target content')
    assert screen.current_path == '/page#the%20bottom'
    screen.wait_for(lambda: scroll_y() > 500)
    screen.wait_for(scroll_has_settled)
    scroll_y_bottom = scroll_y()
    assert calls == {'index': 1, 'main': 0, 'targets': 1}

    # Test 2: Same-page fragment navigation should not rebuild pages but should work
    screen.click('Go to top')
    screen.should_contain('Top target content')
    screen.wait_for(lambda: scroll_y() < scroll_y_bottom)
    screen.wait_for(scroll_has_settled)
    assert calls == {'index': 1, 'main': 0, 'targets': 1}, 'Fragment navigation should not rebuild page'

    # Test 3: Cross-page navigation auto-scrolls to top
    screen.click('Go to bottom')
    screen.wait_for(lambda: scroll_y() > 500)
    screen.wait_for(scroll_has_settled)
    screen.click('Back to main')
    screen.should_contain('Main page')
    screen.wait_for(lambda: screen.current_path == '/')
    assert calls == {'index': 1, 'main': 1, 'targets': 1}
    screen.wait_for_js('window.scrollY', 0)

    # Test 4: Cross-page fragment navigation
    screen.click('Go to bottom')
    screen.should_contain('Bottom target content')
    screen.wait_for(lambda: screen.current_path == '/page#the%20bottom')
    screen.wait_for(lambda: scroll_y() > 0)
    screen.wait_for(scroll_has_settled)
    assert calls == {'index': 1, 'main': 1, 'targets': 2}

    # Test 5: Fragment navigation again
    screen.click('Go to top')
    screen.wait(1)
    assert calls == {'index': 1, 'main': 1, 'targets': 2}, 'Fragment navigation should not rebuild page'


@pytest.mark.parametrize('strategy', ['kwargs', 'page_arguments'])
def test_only_rebuild_page_when_builder_depends_on_it(screen: Screen, strategy: str):
    calls = {'index': 0, 'home': 0, 'sub': 0}

    @ui.page('/')
    @ui.page('/{_:path}')
    def index():
        calls['index'] += 1
        ui.link('pass parameter', '/?test=value')
        ui.sub_pages({'/': home})

    def home():
        calls['home'] += 1
        ui.label('home')
        ui.sub_pages({'/': kwargs if strategy == 'kwargs' else page_arguments})

    def kwargs(test: str = 'none'):
        calls['sub'] += 1
        ui.label('param=' + test)

    def page_arguments(args: PageArguments):
        calls['sub'] += 1
        ui.label('param=' + args.query_parameters.get('test', 'none'))

    screen.open('/')
    assert calls == {'index': 1, 'home': 1, 'sub': 1}
    screen.should_contain('home')
    screen.should_contain('param=none')
    screen.click('pass parameter')
    screen.wait_for(lambda: screen.current_path == '/?test=value')
    screen.should_contain('home')
    screen.should_contain('param=value')
    assert calls == {'index': 1, 'home': 1, 'sub': 2}, \
        'home should not rebuild because its builder does not depend on it'


def test_on_path_changed_event(screen: Screen):
    paths: list[str] = []
    calls = {'index': 0, 'main': 0, 'other': 0}

    @ui.page('/')
    @ui.page('/{_:path}')
    def index():
        calls['index'] += 1
        ui.sub_pages({
            '/': main,
            '/other': other,
        })
        ui.context.client.sub_pages_router.on_path_changed(paths.append)
        ui.link('Go to other', '/other')

    def main():
        calls['main'] += 1
        ui.label('main page')

    def other():
        calls['other'] += 1
        ui.label('other page')

    screen.allowed_js_errors.append('/bad_path - Failed to load resource')
    screen.open('/')
    screen.should_contain('main page')
    assert paths == []  # initial path is not reported, because the path does not "change" on first load
    assert calls == {'index': 1, 'main': 1, 'other': 0}

    screen.click('Go to other')
    screen.should_contain('other page')
    assert paths == ['/other']
    assert calls == {'index': 1, 'main': 1, 'other': 1}

    screen.open('/other')
    screen.should_contain('other page')
    assert paths == ['/other']
    assert calls == {'index': 2, 'main': 1, 'other': 2}

    screen.open('/bad_path')
    screen.should_contain('404: sub page /bad_path not found')
    assert paths == ['/other']
    assert calls == {'index': 3, 'main': 2, 'other': 2}


def test_exception_in_page_builder(screen: Screen):
    exceptions: list[Exception] = []

    @ui.page('/')
    @ui.page('/{_:path}')
    def index():
        ui.on_exception(exceptions.append)
        ui.link('Go to exception', '/')
        ui.link('Go to content with exception', '/content_with_exception')
        ui.link('Go to async exception', '/async')
        ui.sub_pages({
            '/': exception,
            '/content_with_exception': content_with_exception,
            '/async': async_exception,
        })

    def exception():
        raise Exception('test exception')  # pylint: disable=broad-exception-raised

    def content_with_exception():
        ui.label('content before exception')
        raise Exception('content test exception')  # pylint: disable=broad-exception-raised

    async def async_exception():
        ui.label('async content before exception')
        await asyncio.sleep(0.1)
        raise Exception('async test exception')  # pylint: disable=broad-exception-raised

    screen.open('/')
    msg_exception = 'sub page / produced an error'
    screen.should_contain(f'500: {msg_exception}')
    screen.assert_py_logger('ERROR', msg_exception)

    screen.click('Go to content with exception')
    msg_content = 'sub page /content_with_exception produced an error'
    screen.should_contain(f'500: {msg_content}')
    screen.assert_py_logger('ERROR', msg_content)
    # the content should not show at all, when an error occurs
    screen.should_not_contain('content before exception')

    screen.click('Go to async exception')
    msg_async = 'sub page /async produced an error'
    screen.should_not_contain(f'500: {msg_async}', duration=0.5)
    screen.assert_py_logger('ERROR', 'async test exception')
    # the content should show, when an error occurs after async task is started
    screen.should_contain('async content before exception')

    screen.open('/content_with_exception')  # directly opening the page produces same error as above
    screen.should_contain(f'500: {msg_content}')
    screen.assert_py_logger('ERROR', msg_content)
    screen.should_not_contain('content before exception')

    assert len(exceptions) == 4


def test_param_coercion_error_on_client_side_navigation(screen: Screen):
    @ui.page('/')
    @ui.page('/{_:path}')
    def index():
        ui.link('Go to bad int', '/int-abc')
        ui.sub_pages({'/': main, '/int-{idx}': needs_int})

    def main():
        ui.label('main_content')

    def needs_int(idx: int):
        ui.label(f'int-{idx}')

    screen.open('/')
    screen.should_contain('main_content')

    msg = 'sub page /int-abc produced an error'
    screen.click('Go to bad int')
    screen.should_contain(f'500: {msg}')
    screen.assert_py_logger('ERROR', msg)


def test_error_is_not_replaced_by_404_when_the_path_is_not_fully_consumed(screen: Screen):
    @ui.page('/')
    @ui.page('/{_:path}')
    def index():
        ui.link('Go to deep link', '/other/deep')
        ui.sub_pages({'/': main, '/other': broken})

    def main():
        ui.label('main page')

    def broken():
        raise Exception('test exception')  # pylint: disable=broad-exception-raised

    screen.open('/')
    screen.should_contain('main page')

    msg = 'sub page /other/deep produced an error'
    screen.click('Go to deep link')
    screen.should_contain(f'500: {msg}')
    screen.assert_py_logger('ERROR', msg)


def test_disabling_404(screen: Screen):
    @ui.page('/')
    @ui.page('/{_:path}')
    def index():
        ui.link('Link to 404', '/main/404')
        ui.button('Button to 404', on_click=lambda: ui.navigate.to('/main/404'))
        ui.sub_pages({
            '/main': main,
        }, show_404=False)

    def main():
        ui.label('main page')

    screen.open('/main')
    screen.should_contain('main page')
    screen.click('Link to 404')  # open by link
    screen.should_not_contain('404: sub page /404 not found', duration=0.5)
    screen.should_contain('main page')

    screen.open('/bad_path')
    screen.should_not_contain('not found')

    screen.open('/main/bad_path')  # direct access
    screen.should_not_contain('not found')
    screen.should_contain('main page')

    screen.click('Button to 404')  # open via navigate.to
    screen.should_not_contain('not found', duration=0.5)
    screen.should_contain('main page')


def test_navigate_from_404_to_root_path(screen: Screen):
    @ui.page('/')
    @ui.page('/{_:path}')
    def index():
        ui.link('Go to home', '/')
        ui.link('Go to bad_path', '/bad_path')
        ui.sub_pages({
            '/': main,
        })

    def main():
        ui.label('main page')

    screen.allowed_js_errors.append('/bad_path - Failed to load resource')
    screen.open('/')
    screen.click('Go to bad_path')
    screen.should_contain('404: sub page /bad_path not found')

    screen.click('Go to home')
    screen.should_contain('main page')


def test_navigate_from_initial_404_does_not_leak_sad_face(screen: Screen):
    # regression test for #6069
    @ui.page('/')
    @ui.page('/{_:path}')
    def index():
        ui.link('Go to home', '/')
        ui.sub_pages({'/': lambda: ui.label('main page')})

    screen.allowed_js_errors.append('/bad_path - Failed to load resource')
    screen.open('/bad_path')
    screen.should_contain('404: sub page /bad_path not found')
    screen.should_not_contain("This page doesn't exist.")

    screen.click('Go to home')
    screen.should_contain('main page')
    screen.should_not_contain('404: sub page /bad_path not found')
    screen.should_not_contain("This page doesn't exist.")


def test_http_404_on_initial_request(screen: Screen):
    @ui.page('/')
    @ui.page('/{_:path}')
    def index():
        ui.sub_pages({'/': main})

    def main():
        ui.label('main page')

    screen.start_server()
    assert httpx2.get(f'http://localhost:{Screen.PORT}/').status_code == 200
    assert httpx2.get(f'http://localhost:{Screen.PORT}/bad_path').status_code == 404

    screen.allowed_js_errors.append('/bad_path - Failed to load resource')
    screen.open('/')
    screen.should_contain('main page')

    screen.open('/bad_path')
    screen.should_contain('404: sub page /bad_path not found')


def test_http_404_on_initial_request_with_async_page_builder(screen: Screen):
    @ui.page('/')
    @ui.page('/{_:path}')
    async def index():
        ui.sub_pages({'/': main})

    def main():
        ui.label('main page')

    screen.start_server()
    assert httpx2.get(f'http://localhost:{Screen.PORT}/').status_code == 200
    assert httpx2.get(f'http://localhost:{Screen.PORT}/bad_path').status_code == 404

    screen.allowed_js_errors.append('/bad_path - Failed to load resource')
    screen.open('/')
    screen.should_contain('main page')

    screen.open('/bad_path')
    screen.should_contain('404: sub page /bad_path not found')


def test_http_404_on_initial_request_with_async_sub_page_builder(screen: Screen):
    @ui.page('/')
    @ui.page('/{_:path}')
    def index():
        ui.sub_pages({'/': main})

    async def main():
        ui.label('main page')
        ui.sub_pages({
            '/': lambda: ui.label('sub main page'),
            '/sub': lambda: ui.label('sub sub page'),
            '/async-sub': async_sub,
        })

    async def async_sub():
        ui.label('async sub page')

    screen.start_server()
    assert httpx2.get(f'http://localhost:{Screen.PORT}/bad_path').status_code == 404
    assert httpx2.get(f'http://localhost:{Screen.PORT}/sub').status_code == 200
    assert httpx2.get(f'http://localhost:{Screen.PORT}/sub/bad_path').status_code == 404
    assert httpx2.get(f'http://localhost:{Screen.PORT}/async-sub').status_code == 200
    assert httpx2.get(f'http://localhost:{Screen.PORT}/async-sub/bad_path').status_code == 404

    screen.allowed_js_errors.append('/bad_path - Failed to load resource')
    screen.open('/sub')
    screen.should_contain('sub sub page')

    screen.open('/bad_path')
    screen.should_contain('404: sub page /bad_path not found')


def test_404_is_retracted_when_nested_sub_pages_are_created_after_an_await(screen: Screen):
    @ui.page('/')
    @ui.page('/{_:path}')
    def index():
        ui.sub_pages({'/': main, '/other': other})

    def main():
        ui.label('main page')

    async def other():
        ui.label('other page')
        await asyncio.sleep(0.5)
        ui.sub_pages({'/': lambda: ui.label('sub main page'), '/a': lambda: ui.label('sub A page')})

    screen.allowed_js_errors.append('/other/a - Failed to load resource')
    screen.open('/other/a')
    screen.should_contain('sub A page')
    screen.should_contain('other page')
    screen.should_not_contain('not found')


def test_unknown_path_still_shows_404_when_routes_are_added_after_an_await(screen: Screen):
    @ui.page('/')
    @ui.page('/{_:path}')
    def index():
        ui.sub_pages({'/': main, '/other': other})

    def main():
        ui.label('main page')

    async def other():
        ui.label('other page')
        sub = ui.sub_pages({'/': lambda: ui.label('sub main page')})
        await asyncio.sleep(0.5)
        sub.add('/a', lambda: ui.label('sub A page'))

    screen.allowed_js_errors.append('/other/zzz - Failed to load resource')
    screen.open('/other/zzz')
    screen.should_contain('404: sub page /other/zzz not found')
    screen.wait(1.0)  # the late add() must not turn the 404 into a fallback match
    screen.should_contain('404: sub page /other/zzz not found')
    screen.should_not_contain('sub main page')


def test_nested_sub_pages_survives_a_parent_without_a_matching_route(screen: Screen):
    @ui.page('/')
    def index():
        with ui.sub_pages({'/other': lambda: ui.label('other page')}):
            ui.sub_pages({'/': lambda: ui.label('nested main page')})

    screen.allowed_js_errors.append('/ - Failed to load resource')
    screen.open('/')
    screen.should_contain('nested main page')


def test_http_404_with_root_function_and_sub_pages(screen: Screen):
    def root():
        ui.sub_pages({'/': lambda: ui.label('Home')})

    screen.ui_run_kwargs['root'] = root
    screen.open('/')
    screen.should_contain('Home')

    httpx2.get(f'http://localhost:{Screen.PORT}/bad_path')  # should not print an exception


def test_clearing_sub_pages_element(screen: Screen):
    @ui.page('/')
    @ui.page('/{_:path}')
    def index():
        pages = ui.sub_pages({
            '/': lambda: ui.label('main page'),
        })
        ui.button('Clear', on_click=pages.clear)
        ui.button('Delete', on_click=pages.delete)

    screen.open('/')
    screen.should_contain('main page')
    screen.click('Clear')
    screen.should_not_contain('main page')

    screen.open('/')
    screen.should_contain('main page')
    screen.click('Delete')
    screen.should_not_contain('main page')


def test_refresh_sub_page(screen: Screen):
    calls = {'index': 0, 'outer': 0, 'inner_main': 0, 'inner_other': 0}

    @ui.page('/')
    @ui.page('/{_:path}')
    def index():
        calls['index'] += 1
        sub_pages = ui.sub_pages({'/': outer_page})
        ui.button('Refresh via Router', on_click=ui.context.client.sub_pages_router.refresh)
        ui.button('Refresh via SubPages', on_click=sub_pages.refresh)

    def outer_page():
        calls['outer'] += 1
        ui.sub_pages({'/': inner_main, '/other': inner_other})
        ui.link('Go to other', '/other')

    def inner_main(args: PageArguments):
        calls['inner_main'] += 1
        ui.button('Refresh inner main', on_click=args.frame.refresh)

    def inner_other(args: PageArguments):
        calls['inner_other'] += 1
        ui.button('Refresh inner other', on_click=args.frame.refresh)
        with ui.card():
            ui.button('Refresh nested', on_click=ui.context.client.sub_pages_router.refresh)

    screen.open('/')
    screen.wait(0.2)
    assert calls == {'index': 1, 'outer': 1, 'inner_main': 1, 'inner_other': 0}

    screen.click('Refresh inner main')
    screen.wait(0.2)
    assert calls == {'index': 1, 'outer': 1, 'inner_main': 2, 'inner_other': 0}

    screen.click('Go to other')
    screen.wait(0.2)
    assert calls == {'index': 1, 'outer': 1, 'inner_main': 2, 'inner_other': 1}

    screen.click('Refresh inner other')
    screen.wait(0.2)
    assert calls == {'index': 1, 'outer': 1, 'inner_main': 2, 'inner_other': 2}

    screen.click('Refresh via Router')
    screen.wait(0.2)
    assert calls == {'index': 1, 'outer': 2, 'inner_main': 2, 'inner_other': 3}

    screen.click('Refresh via SubPages')
    screen.wait(0.2)
    assert calls == {'index': 1, 'outer': 3, 'inner_main': 2, 'inner_other': 4}

    screen.click('Refresh nested')
    screen.wait(0.2)
    assert calls == {'index': 1, 'outer': 4, 'inner_main': 2, 'inner_other': 5}


def test_navigation_not_crashing_for_root_pages_with_remaining_path(screen: Screen):
    """Regression test for #5437: navigation crashed with KeyError: 'route'."""

    def root():
        ui.sub_pages({
            '/': lambda: ui.link('other/1', '/other/1'),
            '/other': lambda: ui.label('other page'),
        })

    screen.ui_run_kwargs['root'] = root
    screen.open('/')
    screen.click('other/1')
    screen.should_contain('404: sub page /other/1 not found')


def test_navigate_from_root_page_to_other_page(screen: Screen):
    def root():
        ui.sub_pages({'/': lambda: ui.label('Index')})
        ui.link('Go to other page', '/other')

    @ui.page('/other')
    def other_page():
        ui.label('Other')

    screen.ui_run_kwargs['root'] = root
    screen.open('/')
    screen.should_contain('Index')

    screen.click('Go to other page')
    screen.should_contain('Other')
    assert screen.current_path == '/other'


@pytest.mark.parametrize('router_prefix, include_prefix', [('/other', ''), ('', '/other')])
def test_navigate_from_sub_pages_to_api_router_page(screen: Screen, router_prefix: str, include_prefix: str):
    router = APIRouter(prefix=router_prefix)

    @router.page('/')
    def other_page():
        ui.label('Other')

    app.include_router(router, prefix=include_prefix)

    @ui.page('/')
    def index():
        ui.sub_pages({'/': lambda: ui.label('Index')})
        ui.link('Go to other page', '/other')

    screen.open('/')
    screen.should_contain('Index')

    screen.click('Go to other page')
    screen.should_contain('Other')
    assert screen.current_path == '/other/'


@pytest.mark.parametrize('path', ['/mounted/hello', '/mounted'])
def test_navigate_from_sub_pages_to_mounted_app(screen: Screen, path: str):
    mounted_app = FastAPI()

    @mounted_app.get('/{path:path}')
    def read_item(path: str) -> str:
        return f'Mounted app at /{path}'

    app.mount('/mounted', mounted_app)

    @ui.page('/')
    def index():
        ui.sub_pages({'/': lambda: ui.label('Index')})
        ui.link('Go to mounted app', path)

    screen.open('/')
    screen.should_contain('Index')

    screen.click('Go to mounted app')
    screen.should_contain('Mounted app at')

    app.remove_route('/mounted')  # mounts are not reset between tests


@pytest.mark.parametrize('suffix', ['?x=1', '#section'])
def test_navigate_from_sub_pages_to_page_with_query_or_fragment(screen: Screen, suffix: str):
    @ui.page('/other')
    def other_page():
        ui.label('Other')

    @ui.page('/')
    def index():
        ui.sub_pages({'/': lambda: ui.label('Index')})
        ui.link('Go to other page', f'/other{suffix}')

    screen.open('/')
    screen.should_contain('Index')

    screen.click('Go to other page')
    screen.should_contain('Other')
    assert screen.current_path == f'/other{suffix}'


@pytest.mark.parametrize('route, path', [
    ('/my page', '/my%20page'),
    ('/über', '/%C3%BCber'),
    ('/über/', '/%C3%BCber'),
])
async def test_navigate_from_sub_pages_to_page_with_percent_encoded_path(user: User, route: str, path: str):
    @ui.page(route)
    def other_page():
        ui.label('Other')

    @ui.page('/')
    def index():
        ui.sub_pages({'/': lambda: ui.label('Index')})
        ui.link('Go to other page', path)

    await user.open('/')
    user.find('Go to other page').click()
    await user.should_see('Other')


def test_remaining_path_for_wildcard_routing(screen: Screen):
    @ui.page('/')
    @ui.page('/{_:path}')
    def index():
        ui.sub_pages({'/sub': sub_page}, show_404=False)

    def sub_page(args: PageArguments):
        ui.label(f'remaining={args.remaining_path!r}')
        ui.link('deeper', '/sub/x/2/a')
        ui.link('shallow', '/sub')

    screen.open('/sub')
    screen.should_contain("remaining=''")

    screen.open('/sub/x/2/a')
    screen.should_contain("remaining='/x/2/a'")

    # NOTE: client-side navigation between paths matching the same route must re-render with the new remaining_path (#6090)
    screen.click('shallow')
    screen.should_contain("remaining=''")
    screen.click('deeper')  # navigating deeper from an exact match is the regression trigger
    screen.should_contain("remaining='/x/2/a'")


def test_query_parameters_wildcard_routing(screen: Screen):
    @ui.page('/')
    @ui.page('/{_:path}')
    def index():
        ui.sub_pages({'/sub': sub_page}, show_404=False)

    def sub_page(args: PageArguments):
        ui.label(f'query_parameters: {args.query_parameters}')

    screen.open('/sub?color=red')
    screen.should_contain('query_parameters: color=red')

    screen.open('/sub/x/2/a?color=blue')
    screen.should_contain('query_parameters: color=blue')


def test_sub_pages_against_xss_by_fragment(screen: Screen):
    @ui.page('/')
    @ui.page('/{_:path}')
    def index():
        ui.sub_pages({'/': lambda: ui.label('main page')})

    screen.open('/')
    screen.open('''/#x');console.error('XSS')//''')
    assert 'XSS' not in screen.render_js_logs()


def test_sub_pages_against_xss_by_path(screen: Screen):
    @ui.page('/')
    @ui.page('/{_:path}')
    def index():
        ui.sub_pages({'/': lambda: ui.link('Go to XSS', '/"+console.error("XSS")+"')})

    screen.open('/')
    screen.click('Go to XSS')
    screen.wait(1)
    assert 'XSS' not in screen.render_js_logs()


def test_sub_pages_navigation_with_header(screen: Screen):
    # regression test for #5816
    @ui.page('/')
    @ui.page('/{_:path}')
    def index():
        with ui.header():
            ui.link('Index', '/')
            ui.link('Other', '/other')

        ui.sub_pages({
            '/': lambda: ui.label('Index page'),
            '/other': lambda: ui.label('Other page'),
        })

    screen.open('/')
    screen.should_contain('Index page')

    screen.click('Other')
    screen.should_contain('Other page')

    screen.click('Index')
    screen.should_contain('Index page')


def test_ctrl_click_opens_link_in_new_tab(screen: Screen):
    @ui.page('/')
    @ui.page('/{_:path}')
    def index():
        ui.sub_pages({
            '/': lambda: ui.link('Go to other', '/other'),
            '/other': lambda: ui.label('Other page'),
        })

    screen.open('/')
    element = screen.find('Go to other')
    modifier = Keys.COMMAND if sys.platform == 'darwin' else Keys.CONTROL
    ActionChains(screen.selenium).key_down(modifier).click(element).key_up(modifier).perform()
    screen.wait_for(lambda: len(screen.selenium.window_handles) == 2)


async def test_async_builder_content_is_dropped_when_the_404_stands(user: User):
    release = asyncio.Event()

    async def slow():
        ui.label('early content')
        await release.wait()
        ui.label('late content')

    @ui.page('/')
    @ui.page('/{_:path}')
    def index():
        ui.link('Go', '/slow/unknown')
        ui.sub_pages({'/': lambda: ui.label('home'), '/slow': slow})

    await user.open('/')
    user.find('Go').click()
    await user.should_see('404: sub page /slow/unknown not found')
    release.set()
    await user.should_not_see('early content')
    await user.should_not_see('late content')
    await user.should_see('404: sub page /slow/unknown not found')


async def test_async_builder_keeps_content_when_404_is_disabled(user: User):
    release = asyncio.Event()

    async def slow():
        ui.label('early content')
        await release.wait()
        ui.label('late content')

    @ui.page('/')
    @ui.page('/{_:path}')
    def index():
        ui.link('Go', '/slow/unknown')
        ui.sub_pages({'/': lambda: ui.label('home'), '/slow': slow}, show_404=False)

    await user.open('/')
    user.find('Go').click()
    await user.should_see('early content')
    release.set()
    await user.should_see('late content')
    await user.should_see('early content')


async def test_404_is_retracted_and_content_kept_when_async_builder_creates_nested_sub_pages_after_awaiting(user: User):
    started = asyncio.Event()
    release = asyncio.Event()
    finished = asyncio.Event()

    async def other():
        ui.label('other page')
        started.set()
        await release.wait()
        ui.sub_pages({'/': lambda: ui.label('sub main page'), '/a': lambda: ui.label('sub A page')})
        ui.label('late content')
        finished.set()

    @ui.page('/')
    @ui.page('/{_:path}')
    def index():
        ui.link('Go', '/other/a')
        ui.sub_pages({'/': lambda: ui.label('main page'), '/other': other})

    await user.open('/')
    user.find('Go').click()
    await started.wait()
    await user.should_see('404: sub page /other/a not found')
    await user.should_see('other page')
    await user.should_not_see('sub A page')
    release.set()
    await finished.wait()
    for _ in range(10):  # let the builder's done callback run
        await asyncio.sleep(0)
    await user.should_see('sub A page')
    await user.should_see('other page')
    await user.should_see('late content')
    await user.should_not_see('not found')


async def test_unknown_path_keeps_404_when_async_builder_adds_routes_after_awaiting(user: User):
    started = asyncio.Event()
    release = asyncio.Event()
    finished = asyncio.Event()

    async def other():
        ui.label('other page')
        sub = ui.sub_pages({'/': lambda: ui.label('sub main page')})
        started.set()
        await release.wait()
        sub.add('/a', lambda: ui.label('sub A page'))
        finished.set()

    @ui.page('/')
    @ui.page('/{_:path}')
    def index():
        ui.link('Go', '/other/zzz')
        ui.sub_pages({'/': lambda: ui.label('main page'), '/other': other})

    await user.open('/')
    user.find('Go').click()
    await started.wait()
    await user.should_see('404: sub page /other/zzz not found')
    release.set()
    await finished.wait()
    for _ in range(10):  # let the builder's done callback run
        await asyncio.sleep(0)
    await user.should_see('404: sub page /other/zzz not found')
    await user.should_not_see('sub main page')
    await user.should_not_see('sub A page')


async def test_rendered_error_survives_the_done_callback_of_a_superseded_async_builder(user: User, caplog: pytest.LogCaptureFixture):
    started = asyncio.Event()
    release = asyncio.Event()

    async def slow():
        ui.label('early content')
        started.set()
        await release.wait()
        ui.label('late content')

    def broken():
        raise Exception('test exception')  # pylint: disable=broad-exception-raised

    @ui.page('/')
    @ui.page('/{_:path}')
    def index():
        ui.link('Slow', '/slow/deep')
        ui.link('Broken', '/broken/deep')
        ui.sub_pages({'/': lambda: ui.label('main page'), '/slow': slow, '/broken': broken})

    await user.open('/')
    user.find('Slow').click()
    await started.wait()
    await user.should_see('404: sub page /slow/deep not found')
    user.find('Broken').click()
    await user.should_see('500: sub page /broken/deep produced an error')
    release.set()
    for _ in range(10):  # the navigation cancelled the old builder; let it unwind
        await asyncio.sleep(0)
    await user.should_see('500: sub page /broken/deep produced an error')
    assert 'test exception' in caplog.text
    caplog.clear()


async def test_cleared_container_keeps_its_new_content_when_async_builder_finishes(user: User):
    release = asyncio.Event()
    finished = asyncio.Event()
    holder: dict[str, ui.sub_pages] = {}

    async def slow():
        ui.label('early content')
        await release.wait()
        finished.set()

    @ui.page('/')
    @ui.page('/{_:path}')
    def index():
        ui.link('Go', '/slow/unknown')
        holder['pages'] = ui.sub_pages({'/': lambda: ui.label('home'), '/slow': slow})

    await user.open('/')
    user.find('Go').click()
    await user.should_see('404: sub page /slow/unknown not found')
    with holder['pages'].clear():
        ui.label('replacement')
    release.set()
    await finished.wait()
    for _ in range(10):  # let the builder's done callback run
        await asyncio.sleep(0)
    await user.should_see('replacement')
