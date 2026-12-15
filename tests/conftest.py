import asyncio
import os
from types import SimpleNamespace

import uvicorn.server

from nicegui.testing import Screen

os.environ.setdefault('MPLBACKEND', 'Agg')  # force a non-GUI Matplotlib backend during tests

pytest_plugins = ['nicegui.testing.plugin']

Screen.SCREENSHOT_PASSED_TESTS = False  # screenshots of failed tests suffice and save time


async def _short_sleep(delay: float, result=None):
    return await asyncio.sleep(min(delay, 0.01), result)


# uvicorn waits a fixed 0.1 s on every shutdown; remove once https://github.com/Kludex/uvicorn/issues/3216 is fixed
uvicorn.server.asyncio = SimpleNamespace(**{**vars(asyncio), 'sleep': _short_sleep})  # type: ignore[assignment]


def pytest_collection_modifyitems(items) -> None:
    for item in items:
        if 'screen' in item.fixturenames:
            item.add_marker('screen')
