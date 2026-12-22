import httpx2

from nicegui import APIRouter, app, ui
from nicegui.testing import Screen, User


def test_prefix(screen: Screen):
    router = APIRouter(prefix='/some-prefix')

    @router.page('/')
    def page():
        ui.label('Hello, world!')

    app.include_router(router)

    screen.open('/some-prefix')
    screen.should_contain('NiceGUI')
    screen.should_contain('Hello, world!')


def test_passing_page_parameters(screen: Screen):
    router = APIRouter()

    @router.page('/', title='My Custom Title')
    def page():
        ui.label('Hello, world!')

    app.include_router(router)

    screen.open('/')
    screen.should_contain('My Custom Title')


def test_relative_navigation_from_router_root_page(screen: Screen):
    router = APIRouter(prefix='/some-prefix')

    @router.page('/')
    def root():
        ui.button('Go', on_click=lambda: ui.navigate.to('4711'))

    @router.page('/{key:int}')
    def detail(key: int):
        ui.label(f'Detail {key}')

    app.include_router(router)

    screen.open('/some-prefix')
    screen.click('Go')
    screen.should_contain('Detail 4711')
    assert screen.current_path == '/some-prefix/4711'


def test_remove_route(screen: Screen):
    router = APIRouter(prefix='/some-prefix')

    @router.page('/')
    def page():
        ui.label('Hello, world!')

    app.include_router(router)

    screen.open('/some-prefix/')
    screen.should_contain('Hello, world!')

    app.remove_route('/some-prefix/')
    assert httpx2.get(f'http://localhost:{Screen.PORT}/some-prefix/', timeout=5).status_code == 404


def test_link_to_page_of_included_routers(screen: Screen):
    inner = APIRouter(prefix='/inner')

    @inner.page('/sub')
    def sub():
        ui.label('the subpage')

    outer = APIRouter(prefix='/outer')
    outer.include_router(inner, prefix='/middle')

    @ui.page('/')
    def index():
        ui.link('Link', sub)
        ui.button('Go', on_click=lambda: ui.navigate.to(sub))

    app.include_router(outer, prefix='/v2')

    screen.open('/')
    screen.click('Link')
    screen.should_contain('the subpage')
    assert screen.current_path == '/v2/outer/middle/inner/sub'

    screen.open('/')
    screen.click('Go')
    screen.should_contain('the subpage')
    assert screen.current_path == '/v2/outer/middle/inner/sub'


async def test_router_page_does_not_remove_app_route(user: User):
    @ui.page('/')
    def home():
        ui.label('Home')

    admin = APIRouter()

    @admin.page('/')
    def admin_v1():
        ui.label('Admin v1')

    @admin.page('/')
    def admin_v2():
        ui.label('Admin v2')

    app.include_router(admin, prefix='/admin')

    await user.open('/')
    await user.should_see('Home')

    await user.open('/admin/')
    await user.should_see('Admin v2')

    @admin.page('/')
    def admin_v3():
        ui.label('Admin v3')

    await user.open('/')
    await user.should_see('Home')

    await user.open('/admin/')
    await user.should_see('Admin v3')
