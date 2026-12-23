import asyncio
import copy
import os
from types import SimpleNamespace

import pytest
import uvicorn.server

from nicegui.outbox import Message, Outbox
from nicegui.testing import Screen

os.environ.setdefault('MPLBACKEND', 'Agg')  # force a non-GUI Matplotlib backend during tests

pytest_plugins = ['nicegui.testing.plugin']

Screen.SCREENSHOT_PASSED_TESTS = False  # screenshots of failed tests suffice and save time


async def _short_sleep(delay: float, result=None):
    return await asyncio.sleep(min(delay, 0.01), result)  # not 0, which would make uvicorn's polling loops busy-wait


# shorten uvicorn's 0.1 s sleeps when polling for exit and shutting down;
# remove once uvicorn stops promptly even with open connections (https://github.com/Kludex/uvicorn/issues/3216)
uvicorn.server.asyncio = SimpleNamespace(**{**vars(asyncio), 'sleep': _short_sleep})  # type: ignore[assignment]


def pytest_collection_modifyitems(items) -> None:
    for item in items:
        if 'screen' in item.fixturenames:
            item.add_marker('screen')


@pytest.fixture
def slow_updates(monkeypatch: pytest.MonkeyPatch) -> None:
    """Deliver element updates one second late, so the user can act before the server's answer arrives."""
    emit = Outbox._emit  # pylint: disable=protected-access

    async def emit_updates_late(self: Outbox, message: Message) -> None:
        if message[1] == 'update':
            message = copy.deepcopy(message)  # freeze the props as they were when the update was sent
            await asyncio.sleep(1.0)
        await emit(self, message)
    monkeypatch.setattr(Outbox, '_emit', emit_updates_late)
