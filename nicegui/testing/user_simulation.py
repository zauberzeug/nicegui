import os
import runpy
import sys
from collections.abc import AsyncGenerator, Callable
from contextlib import asynccontextmanager
from pathlib import Path

import httpx2

from .. import core, ui
from .general import nicegui_reset_globals, prepare_simulation
from .user import User


@asynccontextmanager
async def user_simulation(
    root: Callable | None = None, *, main_file: str | os.PathLike | None = None,
) -> AsyncGenerator[User]:
    """Context manager for test user simulation.

    This context manager yields a ``User`` connected to a NiceGUI app within an isolated test context.

    :param root: root function which is passed directly to ``ui.run``; mutually exclusive with ``main_file`` argument.
    :param main_file: path to a NiceGUI main file executed via ``runpy.run_path``; mutually exclusive with ``root`` argument.
    """
    if main_file is not None and root is not None:
        raise ValueError('Cannot specify both `main_file` and `root` function simultaneously.')

    with nicegui_reset_globals():
        os.environ['NICEGUI_USER_SIMULATION'] = 'true'
        try:
            if main_file is not None:
                if not Path(main_file).exists():  # noqa: ASYNC240 (a single check during test setup)
                    raise FileNotFoundError(f'Main file not found at {main_file}')
                # Running `python main.py` puts the script's directory at the front of `sys.path`;
                # `runpy.run_path` does not, so a main file importing a sibling module would fail
                # here although it works from the command line.
                script_dir = str(Path(main_file).resolve().parent)  # noqa: ASYNC240 (test setup)
                sys.path.insert(0, script_dir)
                try:
                    runpy.run_path(str(main_file), run_name='__main__')
                finally:
                    if script_dir in sys.path:
                        sys.path.remove(script_dir)
            else:
                prepare_simulation()
                ui.run(root, storage_secret='simulated secret')

            async with core.app.router.lifespan_context(core.app):
                async with httpx2.AsyncClient(transport=httpx2.ASGITransport(core.app), base_url='http://test') as client:
                    yield User(client)
        finally:
            os.environ.pop('NICEGUI_USER_SIMULATION', None)
