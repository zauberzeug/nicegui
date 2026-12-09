import ipaddress
import socket
import threading
import time
import webbrowser
from typing import TYPE_CHECKING
from urllib.parse import quote

if TYPE_CHECKING:
    from starlette.requests import Request

# Without a timeout, `connect` blocks until the OS gives up on the far end,
# and `schedule_browser` cannot read its cancel event meanwhile.
PORT_PROBE_TIMEOUT_SECONDS = 0.3


def is_port_open(host: str, port: int) -> bool:
    """Check if the port is open by checking if a TCP connection can be established."""
    try:
        with socket.create_connection((host, port), timeout=PORT_PROBE_TIMEOUT_SECONDS):
            return True
    except OSError:
        return False


def find_free_port() -> int:
    """Find a free port usable by ui.run (which binds to all interfaces by default).

    Best-effort only: another process may grab the port between this call returning and ui.run binding.
    """
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(('0.0.0.0', 0))
        return sock.getsockname()[1]


def loopback_host(host: str) -> str:
    """Map a wildcard address the server listens on to the loopback address of the same family."""
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        return host  # a hostname
    if not address.is_unspecified:
        return host
    return '::1' if address.version == 6 else '127.0.0.1'


def format_url(protocol: str, host: str, port: int) -> str:
    """Format a URL, bracketing IPv6 hosts and omitting the port for http:80 / https:443."""
    if ':' in host and not host.startswith('['):
        host = f'[{host}]'
    if (protocol, port) in (('http', 80), ('https', 443)):
        return f'{protocol}://{host}'
    return f'{protocol}://{host}:{port}'


def schedule_browser(protocol: str, host: str, port: int, path: str) -> tuple[threading.Thread, threading.Event]:
    """Wait non-blockingly for the port to be open, then start a webbrowser.

    This function launches a thread in order to be non-blocking.
    This thread then uses ``is_port_open`` to check when the port opens.
    When connectivity is confirmed, the webbrowser is launched using ``webbrowser.open``.

    The thread is created as a daemon thread, in order to not interfere with Ctrl+C.

    If you need to stop this thread, you can do this by setting the Event, that gets returned.
    The thread will stop with the next loop without opening the browser.

    :param protocol: URL scheme, e.g. ``http``
    :param host: host to connect to
    :param port: port to wait for
    :param path: path to open in the browser
    :return: A tuple consisting of the actual thread object and an event for stopping the thread.
    """
    cancel = threading.Event()

    def in_thread(protocol: str, host: str, port: int, path: str) -> None:
        while not is_port_open(host, port):
            if cancel.is_set():
                return
            time.sleep(0.1)
        webbrowser.open(f'{format_url(protocol, host, port)}/{path.lstrip("/")}')

    host = loopback_host(host)
    thread = threading.Thread(target=in_thread, args=(protocol, host, port, path), daemon=True)
    thread.start()
    return thread, cancel


def get_forwarded_prefix(request: 'Request') -> str:
    """Get the X-Forwarded-Prefix header as a relative path that is safe to put into URLs, or an empty string.

    The header is client-controllable on a directly exposed app or behind a pass-through proxy.
    Percent-encoding it with the RFC 3986 path-legal characters as the safe set
    (unreserved + sub-delims + ":" "@" "/", plus "%" so an already-encoded prefix isn't double-encoded)
    only touches characters illegal in a URL path (quotes, angle brackets, backslash, space, control characters, non-ASCII),
    so it can't break out of an HTML, CSS or JS sink, yet it's a no-op for any well-formed ASCII prefix.
    The only exception is "&", which is encoded as well,
    because an HTML attribute would otherwise decode character references like "&sol;" into "/".
    Requiring a single leading slash additionally rejects absolute and protocol-relative URLs,
    which would otherwise move resources and redirects to another origin.
    """
    prefix = quote(request.headers.get('X-Forwarded-Prefix', ''), safe="/:@!$'()*+,;=%").rstrip('/')
    return prefix if prefix.startswith('/') and not prefix.startswith('//') else ''
