import contextlib
import socket
import time
import webbrowser
from pathlib import Path

from nicegui import helpers

TEST_DIR = Path(__file__).parent


def test_is_port_open():
    with contextlib.closing(socket.socket(socket.AF_INET, socket.SOCK_STREAM)) as sock:
        sock.bind(('127.0.0.1', 0))  # port = 0 => the OS chooses a port for us
        sock.listen(1)
        host, port = sock.getsockname()
    assert not helpers.is_port_open(host, port), 'after closing the socket, the port should be free'

    with contextlib.closing(socket.socket(socket.AF_INET, socket.SOCK_STREAM)) as sock:
        sock.bind(('127.0.0.1', port))
        sock.listen(1)
        assert helpers.is_port_open(host, port), 'after opening the socket, the port should be detected'


def test_is_port_open_on_bad_ip():
    assert not helpers.is_port_open('256.0.0.1', 0), 'should not be able to connect to a bad IP'


def test_is_port_open_bounds_the_connection_attempt(monkeypatch):
    """A new socket has no timeout, so ``connect`` can block for seconds.

    ``schedule_browser`` reads its cancel event once per loop, so an unbounded
    ``connect`` keeps that thread alive regardless of the event. Measured before this
    was bounded: ~2 s for a closed local port and ~21 s for an address that never
    answers.
    """
    from nicegui.helpers import network

    timeouts = []

    class FakeSocket:
        def __init__(self, *args, **kwargs):
            pass

        def settimeout(self, value):
            timeouts.append(value)

        def connect(self, address):
            raise ConnectionRefusedError

        def close(self):
            pass

    monkeypatch.setattr(network.socket, 'socket', FakeSocket)

    assert not helpers.is_port_open('127.0.0.1', 9)
    assert timeouts == [network.PORT_PROBE_TIMEOUT_SECONDS]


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
