from __future__ import annotations

import asyncio
import atexit
import os
import sys
from collections.abc import Callable
from typing import TYPE_CHECKING

from . import _lazy
from .logging import log

if TYPE_CHECKING:
    from socketio import AsyncServer

    from .air import Air
    from .app import App
    from .client import Client

app: App
sio: AsyncServer
loop: asyncio.AbstractEventLoop | None = None
air: Air | None = None
root: Callable | None = None
script_mode: bool = False
script_client: Client | None = None


def __getattr__(name: str) -> object:
    # lazily build the App and AsyncServer on first access by importing the nicegui module which assigns them
    return _lazy.resolve(__name__, 'nicegui', {'app': ('.nicegui', 'app'), 'sio': ('.nicegui', 'sio')}, name)


def is_loop_running() -> bool:
    """Return whether the NiceGUI event loop is running and tasks can be scheduled."""
    return loop is not None and loop.is_running()


def get_loop() -> asyncio.AbstractEventLoop:
    """Return the event loop to schedule work on.

    This is the NiceGUI event loop while the app runs, also for callers in other threads.
    Outside the app, e.g. in async tests that never started it, ``loop`` is unset or holds the closed loop
    of a previous run, so the loop running in the current thread is used instead.
    """
    app_loop = loop
    if app_loop is not None and app_loop.is_running():
        return app_loop
    try:
        return asyncio.get_running_loop()
    except RuntimeError:
        raise RuntimeError('No running event loop. '
                           'Start the NiceGUI app or call from within a running asyncio loop.') from None


def is_script_mode_preflight() -> bool:
    """Return whether this is the preflight run of the script mode."""
    return script_mode and not app.is_started  # pylint: disable=undefined-variable # noqa: F821


def is_script_mode_re_execution() -> bool:
    """Return whether the script is being re-executed for a per-client connection in script mode."""
    return script_mode and app.is_started  # pylint: disable=undefined-variable # noqa: F821


def stop_and_exit() -> None:
    """Run the app's ``on_shutdown`` callbacks and ``atexit`` handlers, then hard-exit.

    Skips uvicorn's connection drain, which runs before lifespan shutdown and can hang forever on a ghost Windows
    connection (#5443). ``os._exit`` skips normal interpreter teardown, so ``atexit`` handlers are run explicitly first.
    Code after ``ui.run()`` (e.g. a trailing ``finally``) still does not run — a documented limitation.
    """
    from . import run  # pylint: disable=import-outside-toplevel,cyclic-import
    if loop is not None and loop.is_running() and not app.is_stopped:  # pylint: disable=undefined-variable # noqa: F821
        try:
            future = asyncio.run_coroutine_threadsafe(app.stop(), loop)  # pylint: disable=undefined-variable # noqa: F821
            future.result(timeout=30)
        except Exception:
            log.exception('Error or timeout awaiting graceful shutdown before hard exit')
    try:
        run.tear_down()  # kill the process/thread pools before atexit, so multiprocessing's atexit join can't block
    except Exception:
        log.exception('Error tearing down process and thread pools before hard exit')
    try:
        atexit._run_exitfuncs()  # pylint: disable=protected-access
        if sys.stdout is not None:
            sys.stdout.flush()
        if sys.stderr is not None:
            sys.stderr.flush()
    finally:
        os._exit(0)


def reset() -> None:
    """Reset core variables. (Useful for testing.)"""
    global loop, air, root, script_mode, script_client  # pylint: disable=global-statement # noqa: PLW0603
    loop = None
    air = None
    root = None
    script_mode = False
    script_client = None
