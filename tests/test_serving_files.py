import asyncio
import gc
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace
from typing import cast

import httpx2
import pytest
from fastapi import Request
from fastapi.responses import StreamingResponse

from nicegui import __version__, app, helpers, ui
from nicegui.app.range_response import get_range_response
from nicegui.testing import Screen

from .test_helpers import TEST_DIR

IMAGE_FILE = Path(TEST_DIR) / 'media' / 'test1.jpg'
VIDEO_FILE = Path(TEST_DIR) / 'media' / 'test.mp4'
VIDEO_FILE.parent.mkdir(exist_ok=True)
VIDEO_FILE.write_bytes(b'\x00' * 2000)  # dummy video file large enough to be streamed


@pytest.fixture
def secret_file(tmp_path: Path) -> Path:
    secret_path = tmp_path / '.env'
    secret_path.write_text('TOP SECRET DATA')
    return secret_path


def assert_video_file_streaming(path: str) -> None:
    with httpx2.Client() as http_client:
        r = http_client.get(
            path if 'http' in path else f'http://localhost:{Screen.PORT}{path}',
            headers={'Range': 'bytes=0-1000'},
        )
        assert r.status_code == 206
        assert r.headers['Accept-Ranges'] == 'bytes'
        assert r.headers['Content-Range'].startswith('bytes 0-1000/')
        assert r.headers['Content-Length'] == '1001'
        assert r.headers['Content-Type'] == 'video/mp4'


def test_media_files_can_be_streamed(screen: Screen):
    app.add_media_files('/media', Path(TEST_DIR) / 'media')

    @ui.page('/')
    def page():
        ui.label('Hello, world!')

    screen.open('/')
    assert_video_file_streaming('/media/test.mp4')


def test_media_files_against_path_traversal(screen: Screen, secret_file: Path):
    media_dir = secret_file.parent / 'media'
    media_dir.mkdir()
    app.add_media_files('/media', media_dir)

    @ui.page('/')
    def page():
        ui.label('Hello, world!')

    screen.open('/')

    with httpx2.Client() as http_client:
        r = http_client.get(f'http://localhost:{Screen.PORT}/media/%2e%2e/.env')
        assert 'TOP SECRET DATA' not in r.text
        assert r.status_code == 404


def test_adding_single_media_file(screen: Screen):
    url_path = app.add_media_file(local_file=VIDEO_FILE)

    @ui.page('/')
    def page():
        ui.label('Hello, world!')

    screen.open('/')
    assert_video_file_streaming(url_path)


def test_media_file_ranges(tmp_path: Path, screen: Screen):
    media = tmp_path / 'clip.bin'
    media.write_bytes(b'abcdefghij')
    url_path = app.add_media_file(local_file=media)

    @ui.page('/')
    def page():
        ui.label('Hello, world!')

    screen.open('/')
    cases = [
        ('bytes=-4', 206, 'bytes 6-9/10', b'ghij'),
        ('bytes=-10', 206, 'bytes 0-9/10', b'abcdefghij'),
        ('bytes=-100', 206, 'bytes 0-9/10', b'abcdefghij'),
        ('bytes=6-', 206, 'bytes 6-9/10', b'ghij'),
        ('bytes=2-5', 206, 'bytes 2-5/10', b'cdef'),
        ('bytes=2-500', 206, 'bytes 2-9/10', b'cdefghij'),
        ('bytes=-0', 416, 'bytes */10', b''),
        ('bytes=5-2', 416, 'bytes */10', b''),
        ('bytes=10-20', 416, 'bytes */10', b''),
        ('bytes=abc-def', 416, 'bytes */10', b''),
        ('invalid', 200, None, b'abcdefghij'),
        ('items=0-5', 200, None, b'abcdefghij'),
        ('bytes=0-1,5-6', 200, None, b'abcdefghij'),
    ]
    url = f'http://localhost:{Screen.PORT}{url_path}'
    with httpx2.Client() as http_client:
        for range_header, status_code, content_range, content in cases:
            response = http_client.get(url, headers={'Range': range_header})
            assert response.status_code == status_code, f'Range: {range_header} should return {status_code}'
            assert response.headers.get('Content-Range') == content_range, f'Range: {range_header}'
            assert response.headers['Content-Length'] == str(len(content)), f'Range: {range_header}'
            assert response.content == content, f'Range: {range_header}'

        etag = http_client.get(url).headers['ETag']
        matching = http_client.get(url, headers={'Range': 'bytes=-4', 'If-Range': etag})
        assert matching.status_code == 206, 'a matching If-Range should keep the range'
        stale = http_client.get(url, headers={'Range': 'bytes=-4', 'If-Range': '"other"'})
        assert stale.status_code == 200, 'a stale If-Range should serve the whole file'
        assert stale.content == b'abcdefghij'


def test_malicious_chunk_size_is_clamped(screen: Screen):
    app.add_media_files('/media', Path(TEST_DIR) / 'media')

    @ui.page('/')
    def page():
        ui.label('Hello, world!')

    screen.open('/')
    with httpx2.Client() as http_client:
        for chunk_size in [-1, 0, -9999]:
            r = http_client.get(
                f'http://localhost:{Screen.PORT}/media/test.mp4?nicegui_chunk_size={chunk_size}',
                headers={'Range': 'bytes=0-1000'},
            )
            assert r.status_code == 206


@pytest.mark.parametrize('url_path', ['/static', '/static/'])
def test_get_from_static_files_dir(url_path: str, screen: Screen):
    app.add_static_files(url_path, Path(TEST_DIR).parent, max_cache_age=3456)

    @ui.page('/')
    def page():
        ui.label('Hello, world!')

    screen.open('/')
    with httpx2.Client() as http_client:
        r = http_client.get(f'http://localhost:{Screen.PORT}/static/examples/slideshow/slides/slide1.jpg')
        assert r.status_code == 200
        assert 'max-age=3456' in r.headers['Cache-Control']


def test_404_for_non_existing_static_file(screen: Screen):
    app.add_static_files('/static', Path(TEST_DIR))

    @ui.page('/')
    def page():
        ui.label('Hello, world!')

    screen.open('/')
    with httpx2.Client() as http_client:
        r = http_client.get(f'http://localhost:{Screen.PORT}/static/does_not_exist.jpg')
        assert r.status_code == 404
        assert 'static/_nicegui' not in r.text, 'should use root_path, see https://github.com/zauberzeug/nicegui/issues/2570'


def test_adding_single_static_file(screen: Screen):
    url_path = app.add_static_file(local_file=IMAGE_FILE, max_cache_age=3456)

    @ui.page('/')
    def page():
        ui.label('Hello, world!')

    screen.open('/')
    with httpx2.Client() as http_client:
        r = http_client.get(f'http://localhost:{Screen.PORT}{url_path}')
        assert r.status_code == 200
        assert 'max-age=3456' in r.headers['Cache-Control']


@pytest.mark.parametrize('add_file', [app.add_static_file, app.add_media_file], ids=['static', 'media'])
def test_single_use_file_is_served_exactly_once(screen: Screen, secret_file: Path, add_file: Callable[..., str]):
    @ui.page('/')
    def page():
        ui.label('Hello, world!')

    screen.open('/')
    url_path = add_file(local_file=secret_file, single_use=True)
    assert helpers.hash_file_path(secret_file.resolve()) not in url_path, 'URL must not be derivable from the file path'
    assert add_file(local_file=secret_file, single_use=True) != url_path, 'URLs must not repeat'
    route_count = len(app.routes)

    with httpx2.Client() as http_client:
        url = f'http://localhost:{Screen.PORT}{url_path}'
        with ThreadPoolExecutor(max_workers=12) as pool:
            responses = list(pool.map(lambda _: http_client.get(url), range(12)))
        served = [r for r in responses if r.status_code == 200]
        assert len(served) == 1, 'a single-use route must be served exactly once'
        assert all(r.status_code == 404 for r in responses if r is not served[0]), 'all other requests must get 404'
        assert served[0].text == 'TOP SECRET DATA'
        assert served[0].headers['Cache-Control'] == 'no-store'
        assert len(app.routes) == route_count - 1, 'the consumed route should be gone'
        assert http_client.get(url).status_code == 404


def test_single_use_media_file_partial_content_is_not_cacheable(screen: Screen, secret_file: Path):
    @ui.page('/')
    def page():
        ui.label('Hello, world!')

    screen.open('/')
    url_path = app.add_media_file(local_file=secret_file, single_use=True)

    with httpx2.Client() as http_client:
        ranged = http_client.get(f'http://localhost:{Screen.PORT}{url_path}', headers={'Range': 'bytes=0-3'})
        assert ranged.status_code == 206
        assert ranged.headers['Cache-Control'] == 'no-store', 'partial content must not be cacheable either'


def test_media_file_revalidation(screen: Screen):
    @ui.page('/')
    def page():
        ui.label('Hello, world!')

    screen.open('/')
    url = f'http://localhost:{Screen.PORT}{app.add_media_file(local_file=VIDEO_FILE)}'

    with httpx2.Client() as http_client:
        first = http_client.get(url)
        assert first.status_code == 200
        etag = first.headers['ETag']
        assert etag.startswith('"') and etag.endswith('"'), 'an entity tag must be a quoted string'

        for header in [etag, f'W/{etag}', f'"other", {etag}']:
            revalidated = http_client.get(url, headers={'If-None-Match': header})
            assert revalidated.status_code == 304, f'{header} should match the current file'
            assert revalidated.headers['ETag'] == etag
            assert not revalidated.content

        assert http_client.get(url, headers={'If-None-Match': '"other"'}).status_code == 200


def test_auto_serving_file_from_image_source(screen: Screen):
    @ui.page('/')
    def page():
        ui.image(IMAGE_FILE)

    screen.open('/')
    img = screen.find_by_tag('img')
    assert '/_nicegui/auto/static/' in (img.get_attribute('src') or '')
    screen.wait_for(lambda: screen.selenium.execute_script('''
    return arguments[0].complete &&
        typeof arguments[0].naturalWidth != "undefined" &&
        arguments[0].naturalWidth > 0
    ''', img))


def test_auto_serving_file_from_video_source(screen: Screen):
    @ui.page('/')
    def page():
        ui.video(VIDEO_FILE)

    screen.open('/')
    video = screen.find_by_tag('video')
    src = video.get_attribute('src')
    assert src is not None
    assert '/_nicegui/auto/media/' in src
    assert_video_file_streaming(src)


def test_mimetypes_of_static_files(screen: Screen):
    @ui.page('/')
    def page():
        ui.label('Hello, world!')

    screen.open('/')

    response = httpx2.get(f'http://localhost:{Screen.PORT}/_nicegui/{__version__}/static/vue.esm-browser.js', timeout=5)
    assert response.status_code == 200
    assert response.headers['Content-Type'].startswith('text/javascript')

    response = httpx2.get(f'http://localhost:{Screen.PORT}/_nicegui/{__version__}/static/dompurify.mjs', timeout=5)
    assert response.status_code == 200
    assert response.headers['Content-Type'].startswith('text/javascript')

    response = httpx2.get(f'http://localhost:{Screen.PORT}/_nicegui/{__version__}/static/nicegui.css', timeout=5)
    assert response.status_code == 200
    assert response.headers['Content-Type'].startswith('text/css')


def test_cache_control_header_of_static_files(screen: Screen):
    app.add_static_files('/static', Path(TEST_DIR).parent)

    @ui.page('/')
    def page():
        ui.markdown()

    screen.open('/')

    # resources are served with cache-control headers from `ui.run`
    response1 = httpx2.get(f'http://localhost:{Screen.PORT}/_nicegui/{__version__}/static/nicegui.css', timeout=5)
    assert 'immutable' in response1.headers.get('Cache-Control', '')

    # dynamic resources are _not_ served with cache-control headers from `ui.run`
    response2 = httpx2.get(
        f'http://localhost:{Screen.PORT}/_nicegui/{__version__}/dynamic_resources/codehilite.css', timeout=5)
    assert 'immutable' not in response2.headers.get('Cache-Control', '')

    # static resources are _not_ served with cache-control headers from `ui.run`
    response3 = httpx2.get(f'http://localhost:{Screen.PORT}/static/examples/slideshow/slides/slide1.jpg', timeout=5)
    assert 'immutable' not in response3.headers.get('Cache-Control', '')


def test_streamed_media_file_handle_is_released_on_teardown(monkeypatch: pytest.MonkeyPatch):
    """Abandoning a range stream must close the file handle even if the event loop is already gone.

    A client (e.g. a browser playing a video) can disconnect mid-stream. Starlette does not
    ``aclose()`` the response body iterator on disconnect, so the generator is only finalized by the
    garbage collector. If that happens once the event loop is gone, an *async* close cannot run and
    the handle leaks, surfacing as a sporadic ``PytestUnraisableExceptionWarning`` at teardown.
    """
    opened_files = []
    real_open = open

    def tracking_open(*args, **kwargs):
        file = real_open(*args, **kwargs)
        opened_files.append(file)
        return file

    monkeypatch.setattr('builtins.open', tracking_open)

    async def _first_chunk(gen):
        return await gen.__anext__()  # created inside the loop so the finalizer hook is captured

    response = get_range_response(VIDEO_FILE, cast(Request, SimpleNamespace(headers={'range': 'bytes=0-1999'})),
                                  chunk_size=64)
    assert isinstance(response, StreamingResponse)
    generator = response.body_iterator
    loop = asyncio.new_event_loop()
    try:
        # First-iterate *inside* the running loop, as uvicorn/Starlette does: this captures the asyncio
        # finalizer hook on the generator, so a later GC on the closed loop cannot run its `finally:`
        # (the only path that reproduces the CI leak; iterating from outside the loop hides it).
        loop.run_until_complete(_first_chunk(generator))  # open the file and yield once, then suspend
    finally:
        loop.close()  # tear down without aclose(), as Starlette does on a client disconnect

    del generator, response
    gc.collect()

    media_files = [f for f in opened_files if f.name == str(VIDEO_FILE)]
    assert media_files, 'the media file was never opened'
    assert all(f.closed for f in media_files), 'file handle was not closed on teardown'
