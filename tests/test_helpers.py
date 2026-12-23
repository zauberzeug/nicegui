import contextlib
import socket
import time
import webbrowser
from pathlib import Path

import pytest

from nicegui import helpers, native

TEST_DIR = Path(__file__).parent


@pytest.mark.parametrize('family, address', [(socket.AF_INET, '127.0.0.1'), (socket.AF_INET6, '::1')])
def test_is_port_open(family: socket.AddressFamily, address: str):
    with contextlib.closing(socket.socket(family, socket.SOCK_STREAM)) as sock:
        try:
            sock.bind((address, 0))  # port = 0 => the OS chooses a port for us
        except OSError:
            pytest.skip(f'{address} is not available on this platform')
        sock.listen(1)
        host, port = sock.getsockname()[:2]
    assert not helpers.is_port_open(host, port), 'after closing the socket, the port should be free'

    with contextlib.closing(socket.socket(family, socket.SOCK_STREAM)) as sock:
        sock.bind((address, port))
        sock.listen(1)
        assert helpers.is_port_open(host, port), 'after opening the socket, the port should be detected'


def test_find_open_port_binds_the_given_host():
    port = helpers.find_free_port()
    with contextlib.closing(socket.socket(socket.AF_INET6, socket.SOCK_STREAM)) as sock:
        try:
            sock.bind(('::1', port))
        except OSError:
            pytest.skip('::1 is not available on this platform')
        sock.listen(1)
        assert native.find_open_port(port, port, host='127.0.0.1') == port, 'the port is free on IPv4'
        with pytest.raises(OSError):
            native.find_open_port(port, port, host='::1')


def test_is_port_open_on_bad_ip():
    assert not helpers.is_port_open('256.0.0.1', 0), 'should not be able to connect to a bad IP'


@pytest.mark.parametrize('host, expected', [
    ('0.0.0.0', '127.0.0.1'),
    ('::', '::1'),
    ('::0', '::1'),
    ('127.0.0.1', '127.0.0.1'),
    ('::1', '::1'),
    ('localhost', 'localhost'),
])
def test_loopback_host(host: str, expected: str):
    assert helpers.loopback_host(host) == expected


def test_format_url():
    assert helpers.format_url('http', 'localhost', 80) == 'http://localhost'  # default port 80 is omitted
    assert helpers.format_url('http', 'localhost', 8080) == 'http://localhost:8080'  # non-default port is included
    assert helpers.format_url('https', 'xyz.com', 443) == 'https://xyz.com'  # default port 443 is omitted
    assert helpers.format_url('https', 'xyz.com', 8443) == 'https://xyz.com:8443'  # non-default port is included
    assert helpers.format_url('http', '::', 8080) == 'http://[::]:8080'  # IPv6 address is enclosed in brackets
    assert helpers.format_url('http', '[::]', 8080) == 'http://[::]:8080'  # already bracketed IPv6 address is unchanged


def test_schedule_browser(monkeypatch):
    called_with_url = None

    def mock_webbrowser_open(url):
        nonlocal called_with_url
        called_with_url = url

    monkeypatch.setattr(webbrowser, 'open', mock_webbrowser_open)

    with contextlib.closing(socket.socket(socket.AF_INET, socket.SOCK_STREAM)) as sock:
        sock.bind(('127.0.0.1', 0))
        host, port = sock.getsockname()

        _, cancel_event = helpers.schedule_browser('http', host, port, '/my-path')

        try:
            # port bound, but not opened yet
            assert called_with_url is None

            sock.listen()
            # port opened
            time.sleep(1)
            assert called_with_url == f'http://{host}:{port}/my-path'
        finally:
            cancel_event.set()


def test_canceling_schedule_browser(monkeypatch):
    called_with_url = None

    def mock_webbrowser_open(url):
        nonlocal called_with_url
        called_with_url = url

    monkeypatch.setattr(webbrowser, 'open', mock_webbrowser_open)

    # find a free port ...
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind(('127.0.0.1', 0))
    sock.listen(1)
    host, port = sock.getsockname()
    # ... and close it so schedule_browser does not launch the browser
    sock.close()

    thread, cancel_event = helpers.schedule_browser('http', host, port, '/my-path')
    time.sleep(0.2)
    cancel_event.set()
    time.sleep(0.2)
    assert not thread.is_alive()
    assert called_with_url is None


def test_is_file():
    assert helpers.is_file(TEST_DIR / 'test_helpers.py')
    assert helpers.is_file(str(TEST_DIR / 'test_helpers.py'))
    assert not helpers.is_file(TEST_DIR / 'nonexistent_file')
    assert not helpers.is_file(str(TEST_DIR / 'nonexistent_file'))
    assert not helpers.is_file('data:image/png;base64,...')
    assert not helpers.is_file(None)
    assert not helpers.is_file('x' * 100_000), 'a very long filepath should not lead to OSError 63'
    assert not helpers.is_file('https://nicegui.io/logo.png')


def test_event_type_to_camel_case():
    assert helpers.event_type_to_camel_case('click') == 'click'
    assert helpers.event_type_to_camel_case('row-click') == 'rowClick'
    assert helpers.event_type_to_camel_case('update:model-value') == 'update:modelValue'
    assert helpers.event_type_to_camel_case('keydown.enter') == 'keydown.enter'
    assert helpers.event_type_to_camel_case('keydown.+') == 'keydown.+'
    assert helpers.event_type_to_camel_case('keydown.-') == 'keydown.-'
    assert helpers.event_type_to_camel_case('keydown.page-down') == 'keydown.page-down'
    assert helpers.event_type_to_camel_case('keydown.arrow-left') == 'keydown.arrow-left'


@pytest.mark.parametrize('text, expected', [
    ('', ''),
    ('\n    \n', ''),
    ('\n    a\n      b\n\n    c\n', 'a\n  b\n\nc'),
    ('a\n    b', 'a\n    b'),
    ('    a\nb', '    a\nb'),
    ('\n    1. Install it\n  Then restart', '  1. Install it\nThen restart'),
    ('\n        return result\n    print(result)\n', '    return result\nprint(result)'),
])
def test_remove_indentation(text: str, expected: str):
    assert helpers.remove_indentation(text) == expected
