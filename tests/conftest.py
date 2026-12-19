import asyncio
import os
from types import SimpleNamespace

import uvicorn.server

import pytest
from selenium import webdriver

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


@pytest.fixture(scope='session')
def nicegui_chrome_options(nicegui_chrome_options: webdriver.ChromeOptions) -> webdriver.ChromeOptions:
    nicegui_chrome_options.add_argument('use-fake-ui-for-media-stream')
    nicegui_chrome_options.add_argument('use-fake-device-for-media-stream')
    return nicegui_chrome_options
