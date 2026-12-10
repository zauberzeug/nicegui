from selenium.webdriver.common.by import By

from nicegui import ui
from nicegui.testing import Screen


def test_markdown(screen: Screen):
    @ui.page('/')
    def page():
        m = ui.markdown('This is **Markdown**')
        ui.button('Set new content', on_click=lambda: m.set_content('New **content**'))

    screen.open('/')
    element = screen.find('This is')
    assert element.text == 'This is Markdown'
    assert element.get_attribute('innerHTML') == 'This is <strong>Markdown</strong>'

    screen.click('Set new content')
    element = screen.find('New')
    assert element.text == 'New content'
    assert element.get_attribute('innerHTML') == 'New <strong>content</strong>'


def test_markdown_with_mermaid(screen: Screen):
    m: ui.markdown

    @ui.page('/')
    def page():
        nonlocal m
        m = ui.markdown('''
            Mermaid:

            ```mermaid
            graph TD;
                Node_A --> Node_B;
            ```
        ''', extras=['mermaid', 'fenced-code-blocks'])
        ui.button('Set new content', on_click=lambda: m.set_content('''
            New:

            ```mermaid
            graph TD;
                Node_C --> Node_D;
            ```
        '''))

    screen.open('/')
    screen.should_contain('Mermaid')
    screen.wait_for(lambda: screen.find_by_tag('svg').get_attribute('id') == f'{m.html_id}_mermaid_0')
    assert screen.selenium.find_element(By.XPATH, '//span[p[contains(text(), "Node_A")]]').is_displayed()

    screen.click('Set new content')
    screen.should_contain('New')
    assert screen.selenium.find_element(By.XPATH, '//span[p[contains(text(), "Node_C")]]').is_displayed()
    screen.should_not_contain('Node_A')


def test_markdown_with_mermaid_on_demand(screen: Screen):
    @ui.page('/')
    def page():
        ui.button('Create Mermaid', on_click=lambda: ui.markdown('''
            ```mermaid
            graph TD;
                Node_A --> Node_B;
            ```
        ''', extras=['mermaid', 'fenced-code-blocks']))

    screen.open('/')
    screen.click('Create Mermaid')
    assert screen.selenium.find_element(By.XPATH, '//span[p[contains(text(), "Node_A")]]').is_displayed()
    assert screen.selenium.find_element(By.XPATH, '//span[p[contains(text(), "Node_B")]]').is_displayed()


def test_default_extras(screen: Screen):
    ui.markdown.default_extras = []

    @ui.page('/')
    def page():
        ui.markdown('| First |\n| --- |\n| A |')
        ui.markdown('| Second |\n| --- |\n| B |', extras=['tables'])
        ui.markdown('| Third |\n| --- |\n| C |', extras={'tables': None})

    screen.open('/')
    screen.should_contain('Second')
    tables = screen.selenium.find_elements(By.TAG_NAME, 'table')
    assert len(tables) == 2, 'only the markdown elements with an explicit "tables" extra should render a table'
    assert 'Second' in tables[0].text
    assert 'Third' in tables[1].text


def test_strip_indentation(screen: Screen):
    @ui.page('/')
    def page():
        ui.markdown('''
            **This is Markdown.**
        ''')

    screen.open('/')
    screen.should_contain('This is Markdown.')
    screen.should_not_contain('**This is Markdown.**')  # '**' are translated to formatting and not visible


def test_replace_markdown(screen: Screen):
    @ui.page('/')
    def page():
        with ui.row() as container:
            ui.markdown('A')

        def replace():
            with container.clear():
                ui.markdown('B')
        ui.button('Replace', on_click=replace)

    screen.open('/')
    screen.should_contain('A')

    screen.click('Replace')
    screen.should_contain('B')
    screen.should_not_contain('A')


def test_xss_sanitization(screen: Screen):
    @ui.page('/')
    def page():
        ui.markdown('<img src=x onerror="alert(\'XSS\')">')

    screen.allowed_js_errors.append('/x - Failed to load resource')
    screen.open('/')
    assert screen.find_by_tag('img').get_attribute('onerror') is None


def test_extras_mapping(screen: Screen):
    ui.markdown.default_extras = {'middle-word-em': False}
    m: ui.markdown

    @ui.page('/')
    def page():
        nonlocal m
        ui.markdown('my_snake_case_name', extras={'middle-word-em': True})
        ui.markdown('my_snake_case_name', extras={'middle-word-em': False})
        ui.markdown('my_snake_case_name')
        m = ui.markdown('a_b_c')
        ui.button('Set new content', on_click=lambda: m.set_content('d_e_f'))

    screen.open('/')
    assert [element.text for element in screen.selenium.find_elements(By.TAG_NAME, 'em')] == ['snake'], \
        'only the first element should emphasize the middle word'
    screen.should_contain('a_b_c')

    screen.click('Set new content')
    screen.should_contain('d_e_f')
    assert [element.text for element in screen.selenium.find_elements(By.TAG_NAME, 'em')] == ['snake'], \
        'changing the content must keep using the mapping of the default extras'
