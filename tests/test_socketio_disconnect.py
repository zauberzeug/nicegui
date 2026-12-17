import socket

import httpx2

from nicegui import ui
from nicegui.testing import Screen


def test_aborted_polling_request(screen: Screen, capfd) -> None:
    @ui.page('/')
    def page():
        ui.label('Hello')

    screen.start_server()
    with socket.create_connection(('127.0.0.1', Screen.PORT)) as s:
        s.sendall(b'GET /_nicegui_ws/socket.io/?EIO=4&transport=polling HTTP/1.1\r\nHost: localhost\r\n\r\n')
    with socket.create_connection(('127.0.0.1', Screen.PORT)) as s:
        s.sendall(
            b'POST /_nicegui_ws/socket.io/?EIO=4&transport=polling HTTP/1.1\r\n'
            b'Host: localhost\r\n'
            b'Content-Length: 10\r\n\r\n'
        )
    url = f'http://localhost:{Screen.PORT}/_nicegui_ws/socket.io/?EIO=4&transport=polling'
    assert httpx2.get(url, timeout=5).status_code == 200, 'the server still answers complete requests'
    assert 'Exception in ASGI application' not in capfd.readouterr().err
