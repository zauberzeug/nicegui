import atexit
import os
import shutil
import tempfile
import time
from collections.abc import Generator
from pathlib import Path

import pytest
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.webdriver import WebDriver

from nicegui import helpers

from .filelock import FileLock
from .general_fixtures import nicegui_reset_globals, pytest_addoption  # noqa: F401  # pylint: disable=unused-import
from .general_fixtures import pytest_configure as _general_pytest_configure
from .screen import Screen

# pylint: disable=redefined-outer-name

DOWNLOAD_DIR: Path | None = None  # set in pytest_configure()


def pytest_configure(config: pytest.Config) -> None:
    """Configure storage (delegated) and set up session-unique Screen.PORT, SCREENSHOT_DIR, DOWNLOAD_DIR."""
    _general_pytest_configure(config)
    global DOWNLOAD_DIR  # pylint: disable=global-statement # noqa: PLW0603
    Screen.PORT = helpers.find_free_port()
    Screen.SCREENSHOT_DIR = (Path('screenshots') / str(os.getpid())).resolve()
    DOWNLOAD_DIR = Path(tempfile.mkdtemp(prefix='nicegui-test-download-'))
    atexit.register(shutil.rmtree, DOWNLOAD_DIR, ignore_errors=True)  # safety net for aborted session


@pytest.hookimpl(tryfirst=True, hookwrapper=True)
def pytest_runtest_makereport(item, call):  # pylint: disable=unused-argument
    """Store test outcome in the node for fixture access."""
    outcome = yield
    rep = outcome.get_result()
    setattr(item, f'rep_{rep.when}', rep)


@pytest.fixture(scope='session')
def nicegui_chrome_options() -> Options:
    """Configure the Chrome options for the NiceGUI tests."""
    assert DOWNLOAD_DIR is not None, 'pytest_configure must run before this fixture'
    chrome_options = Options()
    chrome_options.add_argument('disable-dev-shm-usage')
    chrome_options.add_argument('disable-renderer-backgrounding')  # hidden and prerendered pages starve on a busy Mac
    chrome_options.add_argument('disable-search-engine-choice-screen')
    chrome_options.add_argument('no-sandbox')
    chrome_options.add_argument('headless')
    if 'GITHUB_ACTIONS' in os.environ:
        chrome_options.add_argument('disable-gpu')
        chrome_options.add_argument('enable-unsafe-swiftshader')
    else:
        chrome_options.add_argument('--use-gl=angle')
    chrome_options.add_argument('window-size=800,600')
    chrome_options.add_argument('disable-features=MacAppCodeSignClone')  # avoid leaving Chrome copies on macOS
    chrome_options.add_experimental_option('prefs', {
        'download.default_directory': str(DOWNLOAD_DIR),
        'download.prompt_for_download': False,  # To auto download the file
        'download.directory_upgrade': True,
    })
    chrome_options.set_capability('goog:loggingPrefs', {'browser': 'ALL'})
    if 'CHROME_BINARY_LOCATION' in os.environ:
        chrome_options.binary_location = os.environ['CHROME_BINARY_LOCATION']
    return chrome_options


@pytest.fixture(scope='session')
def nicegui_remove_all_screenshots() -> None:
    """Prune directories of finished concurrent runs and remove screenshots from previous runs."""
    # Serialize claiming the own screenshot directory and pruning the others with a
    # global startup lock in the parent directory. Without it, one worker can delete
    # a directory another worker has created but not yet locked, breaking that
    # worker before a single test runs (see issue #6609).
    startup_lock = FileLock(Screen.SCREENSHOT_DIR.parent / '.lock')
    deadline = time.monotonic() + 30
    while not startup_lock.acquire():
        assert time.monotonic() < deadline, f'should be able to lock {startup_lock.path} within 30 seconds'
        time.sleep(0.01)
    try:
        # The FileLock is intentionally not stored; the kernel fd keeps the flock until process exit.
        assert FileLock(Screen.SCREENSHOT_DIR / '.lock').acquire(), 'should be able to lock own screenshot dir'
        if Screen.SCREENSHOT_DIR.name == str(os.getpid()):  # siblings of a custom directory are not ours to delete
            for path in Screen.SCREENSHOT_DIR.parent.iterdir():
                if path.is_dir() and path.name.isdigit() and (probe := FileLock(path / '.lock')).acquire():
                    probe.release()
                    shutil.rmtree(path, ignore_errors=True)
        for path in Screen.SCREENSHOT_DIR.glob('*.png'):
            path.unlink()
    finally:
        startup_lock.release()


@pytest.fixture(scope='session')
def nicegui_driver(nicegui_chrome_options: Options) -> Generator[WebDriver, None, None]:
    """Create a new Chrome driver instance (reused across tests in the session).

    Set ``SE_CHROMEDRIVER`` to use a specific ChromeDriver (e.g. ``/snap/bin/chromium.chromedriver`` for snap Chromium)
    and ``CHROME_BINARY_LOCATION`` to use a specific browser binary.
    """
    for executable_path in (None, shutil.which('chromedriver'), 'chromedriver'):  # Required for ARM devcontainers
        try:
            s = Service(executable_path=executable_path)
            driver_ = WebDriver(service=s, options=nicegui_chrome_options)
            break
        except Exception:
            continue
    else:  # no break
        raise RuntimeError('Could not start Chrome WebDriver.')
    driver_.implicitly_wait(Screen.IMPLICIT_WAIT)
    driver_.set_page_load_timeout(4)
    yield driver_
    driver_.quit()


@pytest.fixture
def screen(nicegui_reset_globals,  # noqa: F811, pylint: disable=unused-argument
           nicegui_remove_all_screenshots,  # pylint: disable=unused-argument
           nicegui_driver: WebDriver,
           request: pytest.FixtureRequest,
           caplog: pytest.LogCaptureFixture,
           ) -> Generator[Screen, None, None]:
    """Create a new SeleniumScreen fixture."""
    assert DOWNLOAD_DIR is not None, 'pytest_configure must run before this fixture'
    _reset_browser_state(nicegui_driver)
    for name in ('NICEGUI_HOST', 'NICEGUI_PORT', 'NICEGUI_PROTOCOL'):
        os.environ.pop(name, None)  # inherited from the shell or a parent NiceGUI app; would trigger a warning
    os.environ['NICEGUI_SCREEN_TEST_PORT'] = str(Screen.PORT)
    DOWNLOAD_DIR.mkdir(parents=True, exist_ok=True)
    screen_ = Screen(nicegui_driver, caplog, request)
    try:
        yield screen_

        logs = [record for record in screen_.caplog.get_records('call') if record.levelname == 'ERROR']
        if screen_.is_open:
            failed = (hasattr(request.node, 'rep_call') and request.node.rep_call.failed) or bool(logs)
            if failed or Screen.SCREENSHOT_PASSED_TESTS:
                screen_.shot(request.node.name, failed=failed)
        if logs:
            pytest.fail('There were unexpected ERROR logs.', pytrace=False)
        if screen_.is_open and Screen.CATCH_JS_ERRORS:
            for js_error in screen_.selenium.get_log('browser'):
                if str(js_error.get('level', '')).upper() in ('SEVERE', 'ERROR') and \
                        not any(allowed_error in js_error['message'] for allowed_error in screen_.allowed_js_errors):
                    pytest.fail(f'JavaScript console error:\n{js_error}', pytrace=False)
    finally:
        os.environ.pop('NICEGUI_SCREEN_TEST_PORT', None)
        screen_.stop_server()
        shutil.rmtree(DOWNLOAD_DIR, ignore_errors=True)


def _reset_browser_state(driver: WebDriver) -> None:
    """Reset browser state between tests when reusing the driver."""
    while len(driver.window_handles) > 1:
        driver.switch_to.window(driver.window_handles[-1])
        driver.close()
    driver.switch_to.window(driver.window_handles[0])
    driver.execute_cdp_cmd('Page.bringToFront', {})  # closing the tab switched to does not give focus back
    driver.execute_cdp_cmd('Storage.clearDataForOrigin', {
        'origin': f'http://localhost:{Screen.PORT}',
        'storageTypes': 'cookies,local_storage,session_storage',
    })
    driver.get('about:blank')
    driver.get_log('browser')
