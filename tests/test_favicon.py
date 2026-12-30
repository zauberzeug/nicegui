import html
import urllib.parse
from pathlib import Path

import httpx2
import pytest

from nicegui import favicon, ui
from nicegui.testing import Screen, User

DEFAULT_FAVICON_PATH = Path(__file__).parent.parent / 'nicegui' / 'static' / 'favicon.ico'
LOGO_FAVICON_PATH = Path(__file__).parent.parent / 'website' / 'static' / 'logo_square.png'


def get_favicon_url(screen: Screen) -> str:
    href = screen.find_by_css('link[rel="shortcut icon"]').get_attribute('href')
    assert href is not None
    return href


def assert_favicon(content: Path | str | bytes, url_path: str = '/favicon.ico'):
    response = httpx2.get(f'http://localhost:{Screen.PORT}{url_path}', timeout=5)
    assert response.status_code == 200
    if isinstance(content, Path):
        assert content.read_bytes() == response.content
    elif isinstance(content, str):
        assert content == response.text
    elif isinstance(content, bytes):
        assert content == response.content
    else:
        raise TypeError(f'Unexpected type: {type(content)}')


def test_default(screen: Screen):
    @ui.page('/')
    def page():
        ui.label('Hello, world')

    screen.open('/')
    assert_favicon(DEFAULT_FAVICON_PATH)


@pytest.mark.parametrize('emoji', ['👋', '⚔️', '👍🏽', '🇪🇺', '👩‍💻'])
def test_emoji(emoji: str, screen: Screen):
    @ui.page('/')
    def page():
        ui.label('Hello, world')

    screen.ui_run_kwargs['favicon'] = emoji
    screen.open('/')
    assert get_favicon_url(screen).startswith('data:image/svg+xml')
    assert_favicon(favicon._char_to_svg(emoji))


def test_data_url(screen: Screen):
    @ui.page('/')
    def page():
        ui.label('Hello, world')

    icon = 'data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAUAAAAFCAYAAACNbyblAAAAHElEQVQI12P4//8/w38GIAXDIBKE0DHxgljNBAAO9TXL0Y4OHwAAAABJRU5ErkJggg=='
    screen.ui_run_kwargs['favicon'] = icon
    screen.open('/')
    assert get_favicon_url(screen).startswith('data:image/png;base64')
    _, bytes_ = favicon._data_url_to_bytes(icon)
    assert_favicon(bytes_)


def test_url_encoded_data_url(screen: Screen):
    @ui.page('/')
    def page():
        ui.label('Hello, world')

    svg = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16"><circle cx="8" cy="8" r="7"/></svg>'
    screen.ui_run_kwargs['favicon'] = 'data:image/svg+xml,' + urllib.parse.quote(svg)
    screen.open('/')
    assert get_favicon_url(screen).startswith('data:image/svg+xml')
    assert_favicon(svg)


def test_data_url_without_comma():
    with pytest.raises(ValueError, match='invalid data URL'):
        favicon._data_url_to_bytes('data:image/png')


def test_custom_file(screen: Screen):
    @ui.page('/')
    def page():
        ui.label('Hello, world')

    screen.ui_run_kwargs['favicon'] = LOGO_FAVICON_PATH
    screen.open('/')
    assert get_favicon_url(screen).endswith('/favicon.ico')
    assert_favicon(screen.ui_run_kwargs['favicon'])


@pytest.mark.parametrize('path', ['/subpage', '/subpage/'])
def test_page_specific_icon(path: str, screen: Screen):
    @ui.page(path, favicon=LOGO_FAVICON_PATH)
    def sub():
        ui.label('Subpage')

    @ui.page('/')
    def page():
        ui.label('Main')

    screen.open(path)
    assert urllib.parse.urlparse(get_favicon_url(screen)).path == '/subpage/favicon.ico'
    assert_favicon(LOGO_FAVICON_PATH, url_path='/subpage/favicon.ico')
    screen.open('/')


def test_page_specific_emoji(screen: Screen):
    @ui.page('/subpage', favicon='👋')
    def sub():
        ui.label('Subpage')

    @ui.page('/')
    def page():
        ui.label('Main')

    screen.open('/subpage')
    assert get_favicon_url(screen).startswith('data:image/svg+xml')
    screen.open('/')
    assert_favicon(DEFAULT_FAVICON_PATH)


@pytest.mark.parametrize('prolog', [
    '',
    '<?xml version="1.0" encoding="UTF-8"?>\n<!-- Created with Inkscape -->\n',
    '<!DOCTYPE svg PUBLIC "-//W3C//DTD SVG 1.1//EN" "svg11.dtd" [<!ENTITY ns "http://www.w3.org/2000/svg">]>',
])
async def test_svg(prolog: str, user: User):
    svg = prolog + '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16"><circle cx="8" cy="8" r="7"/></svg>'

    @ui.page('/', favicon=svg)
    def page():
        ui.label('Hello, world')

    response = await user.http_client.get('/')
    assert f'href="data:image/svg+xml,{urllib.parse.quote(svg)}"' in html.unescape(response.text)
