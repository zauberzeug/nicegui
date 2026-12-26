import pytest

from nicegui import ui
from nicegui.testing import Screen, User


@pytest.mark.parametrize('new_tab', [False, True])
def test_navigate_to(screen: Screen, new_tab: bool):
    @ui.page('/test_page')
    def test_page():
        ui.label('Test page')
        ui.button('Back', on_click=ui.navigate.back)

    @ui.page('/')
    def page():
        ui.button('Open test page', on_click=lambda: ui.navigate.to('/test_page', new_tab=new_tab))
        ui.button('Forward', on_click=ui.navigate.forward)

    screen.open('/')
    screen.click('Open test page')
    screen.wait(0.5)
    screen.switch_to(1 if new_tab else 0)
    screen.should_contain('Test page')

    if not new_tab:
        screen.click('Back')
        screen.should_contain('Open test page')

        screen.click('Forward')
        screen.should_contain('Test page')


def test_navigate_to_absolute_url(screen: Screen):
    @ui.page('/external')
    def external():
        ui.label('External page')

    @ui.page('/')
    def page():
        ui.button('Go external', on_click=lambda: ui.navigate.to(f'{screen.url}/external'))

    screen.open('/')
    screen.click('Go external')
    screen.should_contain('External page')
    assert screen.selenium.current_url == f'{screen.url}/external'


def test_navigate_to_relative_url(screen: Screen):
    @ui.page('/')
    def page():
        ui.label('Index page')
        ui.button('Go test page', on_click=lambda: ui.navigate.to('/test_page'))

    @ui.page('/test_page')
    def test_page():
        ui.label('Test page')
        ui.button('Back', on_click=ui.navigate.back)

    screen.open('/')
    screen.click('Go test page')
    screen.should_contain('Test page')

    screen.click('Back')
    screen.should_contain('Index page')


@pytest.mark.parametrize('sub_pages', [False, True])
def test_navigate_to_mailto_url(screen: Screen, sub_pages: bool):
    @ui.page('/')
    def page():
        ui.button('Send mail', on_click=lambda: ui.navigate.to('mailto:test@example.com'))
        if sub_pages:
            ui.sub_pages({'/': lambda: ui.label('sub page')})

    screen.open('/')
    # Override window.open to capture calls instead of triggering the system mail client
    screen.selenium.execute_script('window.__open_calls = [];'
                                   'window.open = (url, target) => window.__open_calls.push([url, target]);')
    screen.click('Send mail')
    screen.wait_for_js('window.__open_calls', [['mailto:test@example.com', '_self']])


@pytest.mark.parametrize('target, expected_path, expected_tab', [
    ('#section', '/other?tab=1#section', '1'),
    ('?tab=2', '/other?tab=2', '2'),
])
async def test_navigate_to_query_or_fragment_in_sub_pages(user: User, target: str, expected_path: str, expected_tab: str):
    @ui.page('/')
    @ui.page('/other')
    def page():
        ui.context.client.sub_pages_router.on_path_changed(lambda path: ui.notify(f'Navigated to {path}'))
        ui.button('Go', on_click=lambda: ui.navigate.to(target))
        ui.sub_pages({
            '/': lambda: ui.label('Main'),
            '/other': lambda tab: ui.label(f'Other tab {tab}'),
        })

    await user.open('/other?tab=1')
    await user.should_see('Other tab 1')

    user.find('Go').click()
    await user.should_see(f'Navigated to {expected_path}')
    await user.should_see(f'Other tab {expected_tab}')


def test_xss_via_history_push(screen: Screen):
    @ui.page('/')
    def page():
        ui.button('Push', on_click=lambda: ui.navigate.history.push('/");console.log("XSS");//'))

    screen.open('/')
    screen.click('Push')
    screen.wait(1)
    assert 'XSS' not in screen.render_js_logs()
