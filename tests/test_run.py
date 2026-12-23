import asyncio
import multiprocessing
import multiprocessing.forkserver
import os
import subprocess
import sys
import time
from collections.abc import Callable, Generator
from concurrent.futures.process import BrokenProcessPool
from pathlib import Path
from pickle import PicklingError
from textwrap import dedent

import pytest

from nicegui import app, run, ui
from nicegui.testing import User


@pytest.fixture(scope='module', autouse=True)
def check_blocking_ui() -> Generator[None, None, None]:
    """This fixture ensures that we see a warning if the UI is blocked for too long.

    The warning would then automatically fail the test.
    """
    def configure() -> None:
        loop = asyncio.get_running_loop()
        loop.set_debug(True)
        loop.slow_callback_duration = 0.02
    app.on_startup(configure)
    yield


def delayed_hello() -> str:
    """Test function that blocks for 1 second."""
    time.sleep(1)
    return 'hello'


@pytest.mark.parametrize('func', [run.cpu_bound, run.io_bound])
async def test_delayed_hello(user: User, func: Callable):
    @ui.page('/', response_timeout=30)  # starting a worker process can take a while
    async def index():
        ui.label(await func(delayed_hello))

    await user.open('/')
    await user.should_see('hello')


async def test_run_unpickable_exception_in_cpu_bound_callback(user: User):
    class UnpicklableException(Exception):
        def __reduce__(self):
            raise NotImplementedError('This local object cannot be pickled')

    def raise_unpicklable_exception():
        raise UnpicklableException('test')

    @ui.page('/')
    async def index():
        with pytest.raises((AttributeError, PicklingError), match=r"Can't pickle (local object|<)|Can't get local object"):
            ui.label(await run.cpu_bound(raise_unpicklable_exception))

    await user.open('/')


class ExceptionWithSuperParameter(Exception):
    def __init__(self) -> None:
        super().__init__('some parameter which does not appear in the custom exceptions init')


def raise_exception_with_super_parameter():
    raise ExceptionWithSuperParameter


async def test_run_cpu_bound_function_which_raises_problematic_exception(user: User):
    @ui.page('/', response_timeout=30)  # starting a worker process can take a while
    async def index():
        with pytest.raises(run.SubprocessException, match='some parameter which does not appear in the custom exceptions init'):
            ui.label(await run.cpu_bound(raise_exception_with_super_parameter))

    await user.open('/')


def bad_function() -> None:
    os._exit(1)  # pylint: disable=protected-access


def good_function() -> bool:
    return True


async def test_run_cpu_bound_survive_bad_function(user: User):
    @ui.page('/', response_timeout=30)  # starting a worker process can take a while
    async def index():
        with pytest.raises(BrokenProcessPool):
            await run.cpu_bound(bad_function)
        assert await run.cpu_bound(good_function)
        ui.label('excellent')

    await user.open('/')
    await user.should_see('excellent')


@pytest.fixture
def isolate_pool_state() -> Generator[None, None, None]:
    """Restore run.process_pool_start_method and the forkserver preload and drop the pool."""
    original = run.process_pool_start_method
    forkserver = multiprocessing.forkserver._forkserver  # pylint: disable=protected-access
    original_preload = forkserver._preload_modules  # type: ignore[attr-defined]  # pylint: disable=protected-access
    try:
        yield
    finally:
        run.process_pool_start_method = original
        forkserver.set_forkserver_preload(original_preload)
        run.reset()


@pytest.mark.usefixtures('isolate_pool_state')
@pytest.mark.parametrize('method', [None, 'spawn', 'fork', 'forkserver'])
def test_pool_uses_configured_start_method(method):
    """setup() builds the pool with the configured start method (or the platform default for None)."""
    if method is not None and method not in multiprocessing.get_all_start_methods():
        pytest.skip(f'{method} is not available on this platform')
    run.process_pool_start_method = method
    run.setup()
    expected = multiprocessing.get_start_method() if method is None else method
    assert run.process_pool is not None
    assert run.process_pool._mp_context is not None  # pylint: disable=protected-access
    assert run.process_pool._mp_context.get_start_method() == expected  # pylint: disable=protected-access


@pytest.mark.usefixtures('isolate_pool_state')
async def test_forkserver_pool_does_not_preload_main():
    """A "forkserver" pool must drop the __main__ preload (it would re-run ui.run()) but keep user modules (#6166)."""
    if 'forkserver' not in multiprocessing.get_all_start_methods():
        pytest.skip('forkserver is not available on this platform')
    multiprocessing.set_forkserver_preload(['json', '__main__'])
    run.process_pool_start_method = 'forkserver'
    run.setup()
    forkserver = multiprocessing.forkserver._forkserver  # pylint: disable=protected-access
    assert forkserver._preload_modules == ['json']  # type: ignore[attr-defined]  # pylint: disable=protected-access
    assert await run.cpu_bound(good_function)


def test_guarded_main_module_keeps_nicegui_out_of_workers(tmp_path: Path):
    """Workers are named "NiceGUIWorker-<n>", so a main module can skip its NiceGUI code in them (#5684)."""
    (tmp_path / 'main.py').write_text(dedent('''\
        import multiprocessing
        import sys

        def probe():
            return multiprocessing.current_process().name, 'nicegui' in sys.modules

        if not multiprocessing.current_process().name.startswith('NiceGUIWorker'):
            import asyncio

            from nicegui import run

            run.setup()
            print(*asyncio.run(run.cpu_bound(probe)))
    '''), encoding='utf-8')
    result = subprocess.run([sys.executable, 'main.py'], cwd=tmp_path,
                            capture_output=True, text=True, timeout=30, check=False)
    assert result.returncode == 0, result.stderr
    name, nicegui_imported = result.stdout.split()[-2:]
    assert name.startswith('NiceGUIWorker-')
    assert nicegui_imported == 'False'


@pytest.mark.usefixtures('isolate_pool_state')
def test_invalid_start_method_fails_at_setup():
    """An unknown value (or one the platform lacks, e.g. "fork" on Windows) makes setup() fail fast."""
    run.process_pool_start_method = 'bogus'  # type: ignore[assignment]
    with pytest.raises(ValueError, match=r'Invalid run\.process_pool_start_method'):
        run.setup()


@pytest.mark.parametrize('state', ['open', 'missing', 'closed'])
def test_stop_and_exit_with_unusable_standard_streams(tmp_path: Path, state: str):
    result = subprocess.run([sys.executable, '-c', dedent('''\
        import sys
        from nicegui import core

        for name in ('stdout', 'stderr'):
            stream = None if sys.argv[1] == 'missing' else open(name, 'w', encoding='utf-8')
            if stream is not None:
                stream.write('pending output')
                if sys.argv[1] == 'closed':
                    stream.close()
            setattr(sys, name, stream)

        core.stop_and_exit()
    '''), state], cwd=tmp_path, capture_output=True, text=True, timeout=30, check=False)
    assert result.returncode == 0
    if state == 'open':
        assert (tmp_path / 'stdout').read_text() == 'pending output'
        assert (tmp_path / 'stderr').read_text() == 'pending output'
