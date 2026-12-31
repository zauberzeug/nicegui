import contextlib
import platform
import weakref
from pathlib import Path

import pytest
from selenium.webdriver.common.by import By

from nicegui import background_tasks, ui
from nicegui.props import Props
from nicegui.style import Style
from nicegui.testing import Screen, User


def test_classes(screen: Screen):
    label: ui.label

    @ui.page('/')
    def page():
        nonlocal label
        label = ui.label('Some label')

    def assert_classes(classes: str) -> None:
        screen.selenium.find_element(By.XPATH, f'//*[normalize-space(@class)="{classes}" and text()="Some label"]')

    screen.open('/')
    assert_classes('')

    label.classes('one')
    assert_classes('one')

    label.classes('one')
    assert_classes('one')

    label.classes('two three')
    assert_classes('one two three')

    label.classes(remove='two')
    assert_classes('one three')

    label.classes(replace='four')
    assert_classes('four')

    label.classes(toggle='bg-red-500')
    assert_classes('four bg-red-500')

    label.classes(toggle='bg-red-500')
    assert_classes('four')

    label.classes.append('five')
    assert_classes('four five')


@pytest.mark.parametrize('value,expected', [
    (None, {}),
    ('color: red; background-color: blue', {'color': 'red', 'background-color': 'blue'}),
    ('width:12em;height:34.5em', {'width': '12em', 'height': '34.5em'}),
    ('transform: translate(120.0px, 50%)', {'transform': 'translate(120.0px, 50%)'}),
    ('box-shadow: 0 0 0.5em #1976d2', {'box-shadow': '0 0 0.5em #1976d2'}),
    ('background-image: url(data:image/png;base64,iVBORw0KGgo=); color: red',
     {'background-image': 'url(data:image/png;base64,iVBORw0KGgo=)', 'color': 'red'}),
    ("font-family: 'a;b', serif", {'font-family': "'a;b', serif"}),
    (r"font-family: 'D\'Angelo; Sans', serif; color: red",
     {'font-family': r"'D\'Angelo; Sans', serif", 'color': 'red'}),
    (r'content: "a\";b"; color: red', {'content': r'"a\";b"', 'color': 'red'}),
    (r'background: url("a\");b"); color: red', {'background': r'url("a\");b")', 'color': 'red'}),
    (r"content: 'a\\'; color: red", {'content': r"'a\\'", 'color': 'red'}),
    ("content: 'a\\\nb;c'; color: red", {'content': "'a\\\nb;c'", 'color': 'red'}),
    ('''background: url("data:image/svg+xml;utf8,<svg style='fill:rgb(0,0,0);stroke:red'/>"); color: red''',
     {'background': '''url("data:image/svg+xml;utf8,<svg style='fill:rgb(0,0,0);stroke:red'/>")''', 'color': 'red'}),
    ("/* it's */ color: red; /* a: b; c */ background: blue /* end */", {'color': 'red', 'background': 'blue'}),
    ('margin: 1px/**/2px; width: calc(1px /* :) */+ 2px); color: red /* unclosed; top: 0',
     {'margin': '1px/**/2px', 'width': 'calc(1px + 2px)', 'color': 'red'}),
    ('font-family: a\\/*x*/b; color: red', {'font-family': 'a\\/*x*/b', 'color': 'red'}),
    ('content: "/* a */"; background: url(a/*b.png); color: red',
     {'content': '"/* a */"', 'background': 'url(a/*b.png)', 'color': 'red'}),
])
def test_style_parsing(value: str | None, expected: dict[str, str]):
    assert Style.parse(value) == expected


@pytest.mark.parametrize('value,expected', [
    (None, {}),
    ('one two=1 three="abc def"', {'one': True, 'two': '1', 'three': 'abc def'}),
    ('loading percentage=12.5', {'loading': True, 'percentage': '12.5'}),
    ('size=50%', {'size': '50%'}),
    ('href=http://192.168.42.100/', {'href': 'http://192.168.42.100/'}),
    ('href=http://192.168.42.100/?foo=bar&baz=qux#anchor', {'href': 'http://192.168.42.100/?foo=bar&baz=qux#anchor'}),
    ('hint="Your \\"given\\" name"', {'hint': 'Your "given" name'}),
    ('input-style="{ color: #ff0000 }"', {'input-style': '{ color: #ff0000 }'}),
    ('accept=.jpeg,.jpg,.png', {'accept': '.jpeg,.jpg,.png'}),
    ('empty=""', {'empty': ''}),
    ("empty=''", {'empty': ''}),
    ("""hint='Your \\"given\\" name'""", {'hint': 'Your "given" name'}),
    ("one two=1 three='abc def'", {'one': True, 'two': '1', 'three': 'abc def'}),
    ('''three='abc def' four="hhh jjj"''', {'three': 'abc def', 'four': 'hhh jjj', }),
    ('''foo="quote'quote"''', {'foo': "quote'quote"}),
    ("""foo='quote"quote'""", {'foo': 'quote"quote'}),
    ("""foo="single '" bar='double "'""", {'foo': "single '", 'bar': 'double "'}),
    ("""foo="single '" bar='double \\"'""", {'foo': "single '", 'bar': 'double "'}),
    ("input-style='{ color: #ff0000 }'", {'input-style': '{ color: #ff0000 }'}),
    ("""input-style='{ myquote: "quote" }'""", {'input-style': '{ myquote: "quote" }'}),
    ('filename=foo=bar.txt', {'filename': 'foo=bar.txt'}),
    ('src=/img/a(1).png color=primary dense flat',
     {'src': '/img/a(1).png', 'color': 'primary', 'dense': True, 'flat': True}),
    ('href=https://en.wikipedia.org/wiki/Nice_(GUI)', {'href': 'https://en.wikipedia.org/wiki/Nice_(GUI)'}),
    ('href=http://[::1]:8080/img.png?x=1&y=2', {'href': 'http://[::1]:8080/img.png?x=1&y=2'}),
    ('mask=(###)###-####', {'mask': '(###)###-####'}),
    ('array=["one"]', {'array': ['one']}),
    ('array=["one", "two"]', {'array': ['one', 'two']}),
    ('''object={'one': "foo"} baz''', {'object': {'one': 'foo'}, 'baz': True}),
    ('''object={'one': "foo", "two": "bar"}''', {'object': {'one': 'foo', 'two': 'bar'}}),
    (':title=[1,2]', {':title': [1, 2]}),
    (':title="[1,2]"', {':title': '[1,2]'}),
    # #6493: Vue bindings keep raw text that is not a Python literal
    (':options=[true,false]', {':options': '[true,false]'}),
    (':x={"a":null}', {':x': '{"a":null}'}),
    ('options=[[1, 2], [3, 4]]', {'options': [[1, 2], [3, 4]]}),
    ('x={"a": {"b": 1}} dense', {'x': {'a': {'b': 1}}, 'dense': True}),
    ('''x=["a]", "b"] y={'c': '}'}''', {'x': ['a]', 'b'], 'y': {'c': '}'}}),
    (':x=["a] b"] dense', {':x': ['a] b'], 'dense': True}),
    (':x={"a": {"b": null}}', {':x': '{"a": {"b": null}}'}),
    (':rules=[v => [1, 2].includes(v) || "no"] dense', {':rules': '[v => [1, 2].includes(v) || "no"]', 'dense': True}),
    (r':rules=[v => /[a-z\]]+/.test(v)] dense', {':rules': r'[v => /[a-z\]]+/.test(v)]', 'dense': True}),
    (":hint=[`it's`] :options=['a', 'b'] dense", {':hint': "[`it's`]", ':options': ['a', 'b'], 'dense': True}),
    (''':rules=[v => /"/.test(v) || 'no'] label="x" dense''',
     {':rules': '''[v => /"/.test(v) || 'no']''', 'label': 'x', 'dense': True}),
    # values that only start with a bracket or never close it stay raw
    ('mask=[0-9]+', {'mask': '[0-9]+'}),
    ('pattern=[A-Z][0-9]', {'pattern': '[A-Z][0-9]'}),
    (':x=[[1, 2]', {':x': '[[1, 2]'}),
    (':x=[a } b] dense', {':x': '[a } b]', 'dense': True}),
    ('label={{name}} a=[[x]]', {'label': '{{name}}', 'a': '[[x]]'}),
    ('label={{1}} :x={{}}', {'label': '{{1}}', ':x': '{{}}'}),
    ('x=[f("]")] dense', {'x': '[f("]")]', 'dense': True}),
    ('''pattern=[^"]+ label="x" options=["a"]''', {'pattern': '[^"]+', 'label': 'x', 'options': ['a']}),
])
def test_props_parsing(value: str | None, expected: dict[str, str]):
    assert Props.parse(value) == expected


@pytest.mark.parametrize('value', [
    'x={"a": null}',
    'x={"a": {"b": null}} dense',
    'x=[[1, a], 2]',
    'x={[1]: 2}',
])
def test_props_parsing_rejects_non_literals(value: str):
    with pytest.raises(ValueError, match="Value of prop 'x' is not a Python literal"):
        Props.parse(value)


def test_style(screen: Screen):
    label: ui.label
    button: ui.button

    @ui.page('/')
    def page():
        nonlocal label, button
        label = ui.label('Some label')
        button = ui.button('Some button')

    def assert_style(style: str) -> None:
        screen.selenium.find_element(By.XPATH, f'//*[normalize-space(@style)="{style}" and text()="Some label"]')

    screen.open('/')
    assert_style('')

    label.style('color: red')
    assert_style('color: red;')

    label.style('color: red')
    assert_style('color: red;')

    label.style('color: blue')
    assert_style('color: blue;')

    label.style('font-weight: bold')
    assert_style('color: blue; font-weight: bold;')

    label.style(remove='color: blue')
    assert_style('font-weight: bold;')

    label.style(replace='text-decoration: underline')
    assert_style('text-decoration: underline;')

    label.style('color: blue;')
    assert_style('text-decoration: underline; color: blue;')

    label.style.update({'color': 'red'})
    assert_style('text-decoration: underline; color: red;')

    # Quasar components merge the style with their own, so a semicolon in quotes must survive this as well
    button.style("font-family: 'a;b', serif")
    screen.selenium.find_element(By.XPATH, '//button[normalize-space(@style)=\'font-family: "a;b", serif;\']')

    # client-side style changes on plain HTML elements survive re-renders (#6657)
    screen.selenium.execute_script(f'getHtmlElement({label.id}).style.color = "green"')
    label.classes('client-style-check')
    screen.selenium.find_element(By.XPATH, '//*[contains(@class, "client-style-check")]')
    assert_style('text-decoration: underline; color: green;')
    label.style('color: blue')
    assert_style('text-decoration: underline; color: blue;')


def test_props(screen: Screen):
    input_: ui.input

    @ui.page('/')
    def page():
        nonlocal input_
        input_ = ui.input()

    def assert_props(*props: str) -> None:
        class_conditions = [f'contains(@class, "q-field--{prop}")' for prop in props]
        screen.selenium.find_element(By.XPATH, f'//label[{" and ".join(class_conditions)}]')

    screen.open('/')
    assert_props('standard')

    input_.props('dark')
    assert_props('standard', 'dark')

    input_.props('dark')
    assert_props('standard', 'dark')

    input_.props(remove='dark')
    assert_props('standard')

    input_.props.update({'dark': True})
    assert_props('standard', 'dark')


def test_move(screen: Screen):
    @ui.page('/')
    def page():
        with ui.card() as a:
            ui.label('A')
            x = ui.label('X')

        with ui.card() as b:
            ui.label('B')

        ui.button('Move X to A', on_click=lambda: x.move(a))
        ui.button('Move X to B', on_click=lambda: x.move(b))
        ui.button('Move X to top', on_click=lambda: x.move(target_index=0))

    screen.open('/')
    assert screen.find('A').location['y'] < screen.find('X').location['y'] < screen.find('B').location['y']

    screen.click('Move X to B')
    screen.wait_for(lambda: screen.find('A').location['y'] < screen.find(
        'B').location['y'] < screen.find('X').location['y'])

    screen.click('Move X to A')
    screen.wait_for(lambda: screen.find('A').location['y'] < screen.find(
        'X').location['y'] < screen.find('B').location['y'])

    screen.click('Move X to top')
    screen.wait_for(lambda: screen.find('X').location['y'] < screen.find(
        'A').location['y'] < screen.find('B').location['y'])


def test_move_slots(screen: Screen):
    @ui.page('/')
    def page():
        with ui.expansion(value=True) as a:
            with a.add_slot('header'):
                ui.label('A')
            x = ui.label('X')

        with ui.expansion(value=True) as b:
            with b.add_slot('header'):
                ui.label('B')

        ui.button('Move X to header', on_click=lambda: x.move(target_slot='header'))
        ui.button('Move X to B', on_click=lambda: x.move(b))
        ui.button('Move X to top', on_click=lambda: x.move(target_index=0))

    screen.open('/')
    assert screen.find('A').location['y'] < screen.find('X').location['y'], 'X is in A.default'

    screen.click('Move X to header')
    screen.wait_for(lambda: screen.find('A').location['y'] == screen.find('X').location['y'])  # X is in A.header

    screen.click('Move X to top')
    screen.wait_for(lambda: screen.find('A').location['y'] < screen.find('X').location['y'])  # X is in A.default

    screen.click('Move X to B')
    screen.wait_for(lambda: screen.find('B').location['y'] < screen.find('X').location['y'])  # X is in B.default


async def test_replacing_slot_deletes_its_content(user: User):
    labels: list[ui.label] = []

    @ui.page('/')
    def page():
        expansion = ui.expansion()

        def set_header(text: str) -> None:
            with expansion.add_slot('header'):
                labels.append(ui.label(text))

        set_header('Old header')
        ui.button('Replace', on_click=lambda: set_header('New header'))

    await user.open('/')
    await user.should_see('Old header')

    user.find('Replace').click()
    await user.should_see('New header')
    await user.should_not_see('Old header')
    assert [label.is_deleted for label in labels] == [True, False]


def test_replacing_slot_template(screen: Screen):
    @ui.page('/')
    def page():
        expansion = ui.expansion()
        expansion.add_slot('header', '<span>Old header</span>')
        ui.button('Replace', on_click=lambda: expansion.add_slot('header', '<span>New header</span>'))

    screen.open('/')
    screen.should_contain('Old header')

    screen.click('Replace')
    screen.should_contain('New header')
    screen.should_not_contain('Old header')


async def test_move_to_invalid_slot_keeps_element_in_place(user: User):
    card: ui.card
    label: ui.label
    other: ui.card

    @ui.page('/')
    def page():
        nonlocal card, label, other
        card = ui.card()
        with card:
            label = ui.label('X')
        other = ui.card()

    await user.open('/')
    assert isinstance(card, ui.card) and isinstance(label, ui.label) and isinstance(other, ui.card)

    with pytest.raises(ValueError, match='does not exist'):
        label.move(other, target_slot='does-not-exist')

    assert label in card.default_slot.children, 'a failed move must keep the element in its original slot'
    await user.should_see('X')
    label.delete()  # used to raise ValueError('list.remove(x): x not in list')
    await user.should_not_see('X')


async def test_move_into_descendant_is_rejected(user: User):
    outer: ui.card
    inner: ui.card
    label: ui.label
    other: ui.card

    @ui.page('/')
    def page():
        nonlocal outer, inner, label, other
        with ui.card() as outer:
            with ui.card() as inner:
                label = ui.label('X')
        other = ui.card()

    await user.open('/')
    root = outer.parent_slot
    with pytest.raises(ValueError, match='itself or one of its descendants'):
        outer.move(inner)
    with pytest.raises(ValueError, match='itself or one of its descendants'):
        outer.move(outer)
    assert root is not None
    assert outer in root.children, 'a rejected move must keep the element in its original slot'
    assert list(outer.descendants()) == [inner, label]
    await user.should_see('X')
    label.move(other)
    assert list(other.descendants()) == [label]


def test_xss(screen: Screen):
    @ui.page('/')
    def page():
        ui.label('</script><script>alert(1)</script>')
        ui.label('<b>Bold 1</b>, `code`, copy&paste, multi\nline')
        ui.button('Button', on_click=lambda: (
            ui.label('</script><script>alert(2)</script>'),
            ui.label('<b>Bold 2</b>, `code`, copy&paste, multi\nline'),
        ))

    screen.open('/')
    screen.click('Button')
    screen.should_contain('</script><script>alert(1)</script>')
    screen.should_contain('</script><script>alert(2)</script>')
    screen.should_contain('<b>Bold 1</b>, `code`, copy&paste, multi\nline')
    screen.should_contain('<b>Bold 2</b>, `code`, copy&paste, multi\nline')


def test_run_method_xss(screen: Screen):
    @ui.page('/')
    def page():
        ui.button('XSS 1', on_click=lambda e: e.sender.run_method('console.error("X" + "SS")'))
        ui.button('XSS 2', on_click=lambda e: e.sender.run_method('x", console.error("X" + "SS"), "y'))

    screen.allowed_js_errors.append('Method "console.error("X" + "SS")" not found.')
    screen.allowed_js_errors.append('Method "x", console.error("X" + "SS"), "y" not found.')
    screen.open('/')
    screen.click('XSS 1')
    screen.click('XSS 2')
    screen.wait(1)
    assert 'XSS' not in screen.render_js_logs()
    screen.assert_py_logger('ERROR', 'Method "console.error("X" + "SS")" not found.')
    screen.assert_py_logger('ERROR', 'Method "x", console.error("X" + "SS"), "y" not found.')


def test_get_computed_prop_xss(screen: Screen):
    @ui.page('/')
    def page():
        ui.button('XSS 1', on_click=lambda e: e.sender.get_computed_prop('console.error("X" + "SS")'))
        ui.button('XSS 2', on_click=lambda e: e.sender.get_computed_prop('x", console.error("X" + "SS"), "y'))

    screen.allowed_js_errors.append('Method "console.error("X" + "SS")" not found.')
    screen.allowed_js_errors.append('Method "x", console.error("X" + "SS"), "y" not found.')
    screen.open('/')
    screen.click('XSS 1')
    screen.click('XSS 2')
    screen.wait(1)
    assert 'XSS' not in screen.render_js_logs()


def test_default_props(screen: Screen):
    @ui.page('/')
    def page():
        ui.button.default_props('rounded outline')
        button_a = ui.button('Button A')
        button_b = ui.button('Button B')
        assert button_a.props.get('rounded') is True, 'default props are set'
        assert button_a.props.get('outline') is True
        assert button_b.props.get('rounded') is True
        assert button_b.props.get('outline') is True

        ui.button.default_props(remove='outline')
        button_c = ui.button('Button C')
        assert button_c.props.get('outline') is None, '"outline" prop was removed'
        assert button_c.props.get('rounded') is True, 'other props are still there'

        ui.input.default_props('filled')
        input_a = ui.input()
        assert input_a.props.get('filled') is True
        assert input_a.props.get('rounded') is None, 'default props of ui.button do not affect ui.input'

        class MyButton(ui.button):
            pass
        MyButton.default_props('flat')
        button_d = MyButton()
        button_e = ui.button()
        assert button_d.props.get('flat') is True
        assert button_d.props.get('rounded') is True, 'default props are inherited'
        assert button_e.props.get('flat') is None, 'default props of MyButton do not affect ui.button'
        assert button_e.props.get('rounded') is True

        ui.button.default_props('no-caps').default_props('no-wrap')
        button_f = ui.button()
        assert button_f.props.get('no-caps') is True
        assert button_f.props.get('no-wrap') is True

    screen.open('/')


def test_default_classes(screen: Screen):
    @ui.page('/')
    def page():
        ui.button.default_classes('bg-white text-green')
        button_a = ui.button('Button A')
        button_b = ui.button('Button B')
        assert 'bg-white' in button_a.classes, 'default classes are set'
        assert 'text-green' in button_a.classes
        assert 'bg-white' in button_b.classes
        assert 'text-green' in button_b.classes

        ui.button.default_classes(remove='text-green')
        button_c = ui.button('Button C')
        assert 'text-green' not in button_c.classes, '"text-green" class was removed'
        assert 'bg-white' in button_c.classes, 'other classes are still there'

        ui.input.default_classes('text-black')
        input_a = ui.input()
        assert 'text-black' in input_a.classes
        assert 'bg-white' not in input_a.classes, 'default classes of ui.button do not affect ui.input'

        class MyButton(ui.button):
            pass
        MyButton.default_classes('w-full')
        button_d = MyButton()
        button_e = ui.button()
        assert 'w-full' in button_d.classes
        assert 'bg-white' in button_d.classes, 'default classes are inherited'
        assert 'w-full' not in button_e.classes, 'default classes of MyButton do not affect ui.button'
        assert 'bg-white' in button_e.classes

        ui.button.default_classes('h-40').default_classes('max-h-80')
        button_f = ui.button()
        assert 'h-40' in button_f.classes
        assert 'max-h-80' in button_f.classes

    screen.open('/')


def test_default_style(screen: Screen):
    @ui.page('/')
    def page():
        ui.button.default_style('color: green; font-size: 200%')
        button_a = ui.button('Button A')
        button_b = ui.button('Button B')
        assert button_a.style.get('color') == 'green', 'default style is set'
        assert button_a.style.get('font-size') == '200%'
        assert button_b.style.get('color') == 'green'
        assert button_b.style.get('font-size') == '200%'

        ui.button.default_style(remove='color: green')
        button_c = ui.button('Button C')
        assert button_c.style.get('color') is None, '"color" style was removed'
        assert button_c.style.get('font-size') == '200%', 'other style are still there'

        ui.input.default_style('font-weight: 300')
        input_a = ui.input()
        assert input_a.style.get('font-weight') == '300'
        assert input_a.style.get('font-size') is None, 'default style of ui.button does not affect ui.input'

        class MyButton(ui.button):
            pass
        MyButton.default_style('font-family: courier')
        button_d = MyButton()
        button_e = ui.button()
        assert button_d.style.get('font-family') == 'courier'
        assert button_d.style.get('font-size') == '200%', 'default style is inherited'
        assert button_e.style.get('font-family') is None, 'default style of MyButton does not affect ui.button'
        assert button_e.style.get('font-size') == '200%'

        ui.button.default_style('border: 2px').default_style('padding: 30px')
        button_f = ui.button()
        assert button_f.style.get('border') == '2px'
        assert button_f.style.get('padding') == '30px'

    screen.open('/')


def test_invalid_tags(screen: Screen):
    @ui.page('/')
    def page():
        good_tags = ['div', 'div-1', 'DIV', 'däv', 'div_x']
        bad_tags = ['<div>', 'hi hi', 'hi/ho', 'foo$bar']
        for tag in good_tags:
            ui.element(tag)
        for tag in bad_tags:
            with pytest.raises(ValueError):
                ui.element(tag)

    screen.open('/')


def test_bad_characters(screen: Screen):
    @ui.page('/')
    def page():
        ui.label(r'& <test> ` ${foo} </script> \ \u003c')

    screen.open('/')
    screen.should_contain(r'& <test> ` ${foo} </script> \ \u003c')


def test_update_before_client_connection(screen: Screen):
    @ui.page('/')
    def page():
        label = ui.label('Hello world!')

        async def update():
            label.text = 'Hello again!'
        background_tasks.create(update())

    screen.open('/')
    screen.should_contain('Hello again!')


@pytest.mark.skipif(platform.python_implementation() == 'PyPy', reason='PyPy has no reference counting')
def test_no_cyclic_references_when_deleting_elements(screen: Screen):
    elements: weakref.WeakSet = weakref.WeakSet()

    @ui.page('/')
    def page():
        with ui.card() as card:
            for _ in range(10):
                elements.add(ui.element())
                elements.add(ui.pyplot())
                elements.add(ui.query('div'))
        ui.button('Clear', on_click=card.clear).on_click(lambda: ui.notify('Cleared'))

    screen.open('/')
    screen.click('Clear')
    screen.should_contain('Cleared')
    assert len(elements) == 0, 'all elements should be deleted immediately'


@pytest.mark.skipif(platform.python_implementation() == 'PyPy', reason='PyPy has no reference counting')
def test_no_cyclic_references_when_deleting_clients(screen: Screen):
    labels: weakref.WeakSet[ui.label] = weakref.WeakSet()

    @ui.page('/', reconnect_timeout=1.0)
    def main():
        labels.add(ui.label())

    screen.open('/')
    assert len(labels) == 1

    screen.close()
    screen.wait(1.5)
    assert len(labels) == 0


def test_even_special_elements_have_an_html_id(screen: Screen):

    @ui.page('/')
    def page():
        elements = [
            ui.input(),
            ui.textarea(),
            ui.number(),
            ui.date_input(),
            ui.time_input(),
            ui.color_input(),
            ui.select([]),
            ui.select([], with_input=True),  # #6114: with_input select dropped its html_id
            ui.input_chips(),
            ui.toggle([]),
            ui.radio([]),
            ui.upload(),
            ui.codemirror(),
        ]
        with ui.tabs() as tabs:
            elements += [ui.tab('One')]
        with ui.tab_panels(tabs, value='One'):
            elements += [ui.tab_panel('One')]

        @ui.button('Check IDs').on_click
        async def check_ids():
            for element in elements:
                assert await ui.run_javascript(f'document.getElementById("{element.html_id}") !== null')
            ui.notify('All IDs found')

    screen.open('/')
    screen.click('Check IDs')
    screen.should_contain('All IDs found')


def test_template_slot_survives_rerender(screen: Screen):
    @ui.page('/')
    def page():
        element = ui.element()
        element.add_slot('default', '<input placeholder="type here">')
        ui.button('Update', on_click=lambda: element.classes('bg-red-100'))

    screen.open('/')
    element = screen.selenium.find_element(By.XPATH, '//input[@placeholder="type here"]')
    element.send_keys('hello')
    assert element.get_attribute('value') == 'hello'

    screen.click('Update')  # #6284: an unrelated re-render must not discard the slot's DOM
    screen.find_by_class('bg-red-100')  # the re-render has reached the browser
    assert element.get_attribute('value') == 'hello'


async def test_element_unregistered_when_constructor_raises(user: User):
    class FailingComponent(ui.element):

        def __init__(self, text: str) -> None:
            super().__init__()
            with self:
                ui.label(text)
            raise RuntimeError

    class RecoveringComponent(FailingComponent):

        def __init__(self, text: str) -> None:
            with contextlib.suppress(RuntimeError):
                super().__init__(text)

    @ui.page('/')
    def page():
        with pytest.raises(ValueError):
            ui.html('<script>alert("xss")</script>')
        with pytest.raises(FileNotFoundError):
            ui.image(Path('does_not_exist.png'))
        with pytest.raises(RuntimeError):
            FailingComponent('failed')
        RecoveringComponent('recovered')

    await user.open('/')
    await user.should_not_see(kind=ui.html)
    await user.should_not_see(kind=ui.image)
    await user.should_not_see('failed')
    await user.should_see('recovered')


def test_unquoted_lists_in_vue_bindings(screen: Screen):
    @ui.page('/')
    def page():
        ui.label('numbers').props(':title=[1,2]')
        ui.label('strings').props(':title=["name","status"]')
        label = ui.label('assigned')
        label.props[':title'] = [3, 4]

    screen.open('/')
    assert screen.find('numbers').get_attribute('title') == '1,2'  # #6493: was "2", the last item
    assert screen.find('strings').get_attribute('title') == 'name,status'  # was the value of window.status
    assert screen.find('assigned').get_attribute('title') == '3,4'
