import asyncio
import copy
import os

import pytest

from nicegui.outbox import Message, Outbox
from nicegui.testing import Screen

os.environ.setdefault('MPLBACKEND', 'Agg')  # force a non-GUI Matplotlib backend during tests

pytest_plugins = ['nicegui.testing.plugin']

Screen.SCREENSHOT_PASSED_TESTS = False  # screenshots of failed tests suffice and save time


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
