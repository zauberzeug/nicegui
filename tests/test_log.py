from selenium.webdriver.common.by import By

from nicegui import ui
from nicegui.testing import Screen


def test_log(screen: Screen):
    log: ui.log

    @ui.page('/')
    def page():
        nonlocal log
        log = ui.log(max_lines=3)
        log.push('A')
        log.push('B')
        log.push('C')
        log.push('D')

    screen.open('/')
    assert screen.find_element(log).text == 'B\nC\nD'

    log.clear()
    screen.wait_for(lambda: screen.find_element(log).text == '')


def test_log_with_newlines(screen: Screen):
    log: ui.log

    @ui.page('/')
    def page():
        nonlocal log
        log = ui.log(max_lines=5)
        log.push('A')
        log.push('B')
        log.push('')
        log.push('C\n\nD')

    screen.open('/')
    lines = screen.find_element(log).find_elements(By.CSS_SELECTOR, '.q-scrollarea__content > *')
    assert [line.text for line in lines] == ['B', '', 'C', '', 'D']
    assert len({line.size['height'] for line in lines}) == 1, 'blank lines should be as high as the others'


def test_replace_log(screen: Screen):
    @ui.page('/')
    def page():
        with ui.row().classes('w-full') as container:
            ui.log().push('A')

        def replace():
            with container.clear():
                ui.log().push('B')
        ui.button('Replace', on_click=replace)

    screen.open('/')
    screen.should_contain('A')

    screen.click('Replace')
    screen.should_contain('B')
    screen.should_not_contain('A')


def test_scroll_to_bottom_after_clearing(screen: Screen):
    @ui.page('/')
    def page():
        log = ui.log().classes('h-40')

        def run(name: str) -> None:
            log.clear()
            log.push(f'{name} started')
            ui.timer(0.5, lambda: log.push('\n'.join(f'{name} line {i}' for i in range(30))), once=True)

        ui.button('First', on_click=lambda: run('First'))
        ui.button('Second', on_click=lambda: run('Second'))

    screen.open('/')
    log = 'document.querySelector(".nicegui-log .q-scrollarea__container")'
    for name in ['First', 'Second']:
        screen.click(name)
        screen.should_contain(f'{name} line 29')
        screen.wait_for_js(f'{log}.scrollTop > 0', True)
        screen.wait_for_js(f'{log}.scrollTop + {log}.clientHeight >= {log}.scrollHeight - 1', True)


def test_special_characters(screen: Screen):
    @ui.page('/')
    def page():
        log = ui.log()
        log.push('50%')
        ui.button('push', on_click=lambda: log.push('100%'))

    screen.open('/')
    screen.should_contain('50%')

    screen.click('push')
    screen.should_contain('100%')


def test_log_against_defaults(screen: Screen):
    @ui.page('/')
    def page():
        ui.label.default_classes('text-red')
        ui.label.default_style('margin: 1rem')
        ui.label.default_props('my-prop=A')

        log = ui.log()
        log.push('Log line', classes='text-green', style='margin: 2rem', props='my-prop=B')

    screen.open('/')
    line = screen.find('Log line')
    assert line.get_attribute('my-prop') == 'B'
    assert line.get_attribute('class') == 'text-green'
    assert line.get_attribute('style') == 'margin: 2rem;'
