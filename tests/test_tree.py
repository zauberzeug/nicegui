import asyncio

import pytest

from nicegui import ui
from nicegui.testing import Screen, User


def test_tree(screen: Screen):
    @ui.page('/')
    def page():
        ui.tree([
            {'id': 'numbers', 'children': [{'id': '1'}, {'id': '2'}]},
            {'id': 'letters', 'children': [{'id': 'A'}, {'id': 'B'}]},
        ], label_key='id')

    screen.open('/')
    screen.should_contain('numbers')
    screen.should_contain('letters')
    screen.should_not_contain('1')
    screen.should_not_contain('2')
    screen.should_not_contain('A')
    screen.should_not_contain('B')

    screen.find_by_class('q-icon').click()
    screen.should_contain('1')
    screen.should_contain('2')


def test_expand_and_collapse_nodes(screen: Screen):
    @ui.page('/')
    def page():
        tree = ui.tree([
            {'id': 'numbers', 'children': [{'id': '1'}, {'id': '2'}]},
            {'id': 'letters', 'children': [{'id': 'A'}, {'id': 'B'}]},
        ], label_key='id')

        ui.button('Expand all', on_click=tree.expand)
        ui.button('Collapse all', on_click=tree.collapse)
        ui.button('Expand numbers', on_click=lambda: tree.expand(['numbers']))
        ui.button('Collapse numbers', on_click=lambda: tree.collapse(['numbers']))

    screen.open('/')
    screen.click('Expand all')
    screen.should_contain('1')
    screen.should_contain('2')
    screen.should_contain('A')
    screen.should_contain('B')

    screen.click('Collapse all')
    screen.should_not_contain('1')
    screen.should_not_contain('2')
    screen.should_not_contain('A')
    screen.should_not_contain('B')

    screen.click('Expand numbers')
    screen.should_contain('1')
    screen.should_contain('2')
    screen.should_not_contain('A')
    screen.should_not_contain('B')

    screen.click('Expand all')
    screen.click('Collapse numbers')
    screen.should_not_contain('1')
    screen.should_not_contain('2')
    screen.should_contain('A')
    screen.should_contain('B')


def test_select_deselect_node(screen: Screen):
    @ui.page('/')
    def page():
        tree = ui.tree([
            {'id': 'numbers', 'children': [{'id': '1'}, {'id': '2'}]},
            {'id': 'letters', 'children': [{'id': 'A'}, {'id': 'B'}]},
        ], label_key='id')

        ui.button('Select', on_click=lambda: tree.select('2'))
        ui.button('Deselect', on_click=tree.deselect)
        ui.label().bind_text_from(tree.props, 'selected', lambda x: f'Selected: {x}')

    screen.open('/')
    screen.click('Select')
    screen.should_contain('Selected: 2')

    screen.click('Deselect')
    screen.should_contain('Selected: None')


def test_tick_untick_node_or_nodes(screen: Screen):
    @ui.page('/')
    def page():
        tree = ui.tree([
            {'id': 'numbers', 'children': [{'id': '1'}, {'id': '2'}]},
            {'id': 'letters', 'children': [{'id': 'A'}, {'id': 'B'}]},
        ], label_key='id', tick_strategy='leaf')

        ui.button('Tick some', on_click=lambda: tree.tick(['1', '2', 'B']))
        ui.button('Untick some', on_click=lambda: tree.untick(['1', 'B']))
        ui.button('Tick all', on_click=tree.tick)
        ui.button('Untick all', on_click=tree.untick)
        ui.label().bind_text_from(tree.props, 'ticked', lambda x: f'Ticked: {sorted(x)}')

    screen.open('/')
    screen.should_contain('Ticked: []')

    screen.click('Tick some')
    screen.should_contain("Ticked: ['1', '2', 'B']")

    screen.click('Untick some')
    screen.should_contain("Ticked: ['2']")

    screen.click('Tick all')
    screen.should_contain("Ticked: ['1', '2', 'A', 'B', 'letters', 'numbers']")

    screen.click('Untick all')
    screen.should_contain('Ticked: []')


def test_filter(screen: Screen):
    @ui.page('/')
    def page():
        t = ui.tree([
            {'id': 'fruits', 'children': [{'id': 'Apple'}, {'id': 'Banana'}, {'id': 'Cherry'}]},
        ], label_key='id', tick_strategy='leaf-filtered').expand()
        ui.button('Filter', on_click=lambda: t.set_filter('a'))
        ui.label().bind_text_from(t.props, 'filter', lambda x: f'Filter: {x}')

    screen.open('/')
    screen.should_contain('Apple')
    screen.should_contain('Banana')
    screen.should_contain('Cherry')

    screen.click('Filter')
    screen.should_contain('Filter: a')
    screen.should_contain('Apple')
    screen.should_contain('Banana')
    screen.should_not_contain('Cherry')


async def test_nodes_visibility(user: User):
    trees: dict[str, ui.tree] = {}

    @ui.page('/')
    def page():
        trees['default'] = ui.tree([{'id': 'a', 'children': [{'id': 'b'}]}], label_key='id')
        trees['expanded'] = ui.tree([{'id': 'a', 'children': [{'id': 'b'}]}], label_key='id').expand(['a'])
        trees['collapsed'] = ui.tree([{'id': 'a', 'children': [{'id': 'b'}]}], label_key='id').collapse()
        trees['deep'] = ui.tree([{'id': 'A', 'children': [{'id': 'B', 'children': [{'id': 'C'}]}]}],
                                label_key='id').expand(['B'])
        trees['filtered'] = ui.tree([{'id': 'fruits', 'children': [
            {'id': 'Apple'}, {'id': 'Banana'}, {'id': 'Cherry', 'children': None},
        ]}], label_key='id').expand().set_filter('a')
        trees['filtered_parent'] = ui.tree([{'id': 'fruits', 'children': [{'id': 'Apple'}, {'id': 'Banana'}]}],
                                           label_key='id').expand().set_filter('fruit')
        trees['incomplete'] = ui.tree([  # no ids, no label on a
            {'label': 'orphan'},
            {'id': 'a', 'children': [{'label': 'leaf', 'children': None}]},
        ])

    await user.open('/')

    def ids(tree: ui.tree, *, visible: bool) -> list[str | None]:
        return [node.get('id') for node in tree.nodes(visible=visible)]

    assert ids(trees['default'], visible=False) == ['b']
    assert ids(trees['expanded'], visible=False) == []
    assert ids(trees['collapsed'], visible=False) == ['b']
    assert ids(trees['deep'], visible=False) == ['B', 'C']
    assert ids(trees['filtered'], visible=False) == ['Cherry']
    assert ids(trees['filtered_parent'], visible=False) == ['Apple', 'Banana']
    assert ids(trees['incomplete'], visible=False) == [None]

    assert ids(trees['default'], visible=True) == ['a']
    assert ids(trees['expanded'], visible=True) == ['a', 'b']
    assert ids(trees['collapsed'], visible=True) == ['a']
    assert ids(trees['deep'], visible=True) == ['A']
    assert ids(trees['filtered'], visible=True) == ['fruits', 'Apple', 'Banana']
    assert ids(trees['filtered_parent'], visible=True) == ['fruits']
    assert ids(trees['incomplete'], visible=True) == [None, 'a']

    await user.should_not_see('leaf')  # ElementFilter must cope with the incomplete tree
    user.find('orphan').click()  # a node without key cannot be expanded, but must not raise
    assert ids(trees['incomplete'], visible=True) == [None, 'a']
    trees['incomplete'].expand()  # must skip the nodes without key
    await user.should_see('leaf')


@pytest.mark.usefixtures('slow_updates')  # a slow connection must not lose quick consecutive tree actions (#6652)
def test_quick_consecutive_actions_on_slow_connection(screen: Screen):
    selected_events: list[str | None] = []

    @ui.page('/')
    def page():
        tree = ui.tree([
            {'id': 'a', 'label': 'Alpha', 'children': [{'id': 'a1', 'label': 'Alpha 1'}]},
            {'id': 'b', 'label': 'Beta', 'children': [{'id': 'b1', 'label': 'Beta 1'}]},
        ], tick_strategy='leaf', on_expand=lambda _: None, on_select=lambda e: selected_events.append(e.value))
        ui.label().bind_text_from(tree.props, 'expanded', lambda x: f'Expanded: {sorted(x)}')
        ui.label().bind_text_from(tree.props, 'ticked', lambda x: f'Ticked: {sorted(x)}')

    screen.open('/')
    for arrow in screen.find_all_by_class('q-tree__arrow'):
        arrow.click()
    screen.should_contain("Expanded: ['a', 'b']")

    for checkbox in screen.find_all_by_class('q-checkbox')[1::2]:  # the two leaf nodes
        checkbox.click()
    screen.should_contain("Ticked: ['a1', 'b1']")
    assert len(screen.find_all_by_class('q-checkbox__inner--truthy')) == 4  # 2 leaves + 2 parents

    label = screen.find('Alpha')
    label.click()
    label.click()
    screen.wait_for(lambda: selected_events == ['a', None])


def test_lazy_load(screen: Screen):
    calls: list[str] = []

    @ui.page('/')
    def page():
        async def load(e):
            calls.append(e.key)
            if e.key in ('B', 'C') and calls.count(e.key) == 1:
                raise RuntimeError(f'failed to load {e.key}')
            return [{'id': f'{e.key}1', 'lazy': True}, {'id': f'{e.key}2'}]

        ui.tree([{'id': 'A', 'lazy': True}, {'id': 'B', 'lazy': True, 'children': []}, {'id': 'C', 'lazy': True}],
                label_key='id',
                on_lazy_load=load, on_expand=lambda e: ui.label(f'Expanded: {sorted(e.value)}'))

    screen.open('/')
    screen.should_not_contain('A1')

    screen.find_all_by_class('q-tree__arrow')[0].click()
    screen.should_contain('A1')
    screen.should_contain('A2')
    screen.should_contain("Expanded: ['A']")
    assert calls == ['A']

    screen.find_all_by_class('q-tree__arrow')[1].click()
    screen.should_contain('A11')
    screen.should_contain("Expanded: ['A', 'A1']")
    screen.should_contain('A2')
    assert calls == ['A', 'A1']

    for key in ['B', 'C']:  # with and without an empty children list
        screen.find_all_by_class('q-tree__arrow')[-2 if key == 'B' else -1].click()
        screen.wait(0.5)
        screen.should_not_contain(f'{key}1')
        screen.assert_py_logger('ERROR', f'failed to load {key}')
        screen.find_all_by_class('q-tree__arrow')[-2 if key == 'B' else -1].click()
        screen.should_contain(f'{key}1')
    assert calls == ['A', 'A1', 'B', 'B', 'C', 'C']


def test_lazy_load_returning_task(screen: Screen):
    tasks: list[asyncio.Task] = []

    @ui.page('/')
    def page():
        async def load(key: str):
            if len(tasks) == 1:
                await asyncio.sleep(60)
            return [{'id': f'{key}1'}]

        def start(e):
            tasks.append(asyncio.create_task(load(e.key)))
            return tasks[-1]

        ui.tree([{'id': 'A', 'lazy': True}], label_key='id', on_lazy_load=start)
        ui.button('Cancel', on_click=lambda: tasks[0].cancel())

    screen.open('/')
    screen.find_by_class('q-tree__arrow').click()
    screen.click('Cancel')
    screen.wait(0.5)
    screen.find_by_class('q-tree__arrow').click()
    screen.should_contain('A1')


def test_lazy_load_ignores_expand_while_loading(screen: Screen):
    calls: list[str] = []
    loaded = asyncio.Event()

    @ui.page('/')
    def page():
        async def load(e):
            calls.append(e.key)
            await loaded.wait()
            return [{'id': f'{e.key}1'}]

        tree = ui.tree([{'id': 'A', 'lazy': True}], label_key='id', on_lazy_load=load)
        ui.button('Update', on_click=tree.update)
        ui.button('Finish', on_click=loaded.set)

    screen.open('/')
    screen.selenium.execute_script('const a = document.querySelector(".q-tree__arrow"); a.click(); a.click();')
    screen.click('Update')
    screen.wait(0.5)
    screen.find_by_class('q-spinner')
    screen.click('A')
    screen.click('Finish')
    screen.should_contain('A1')
    assert calls == ['A']


def test_lazy_load_retry_with_placeholder_children(screen: Screen):
    calls: list[str] = []

    @ui.page('/')
    def page():
        def load(e):
            calls.append(e.key)
            if len(calls) == 1:
                raise RuntimeError('failed to load')
            return [{'id': f'{e.key}1'}]

        ui.tree([{'id': 'A', 'lazy': True, 'children': [{'id': 'A0'}]}], label_key='id', on_lazy_load=load)

    screen.open('/')
    screen.find_by_class('q-tree__arrow').click()
    screen.wait(0.5)
    screen.assert_py_logger('ERROR', 'failed to load')
    screen.find_by_class('q-tree__arrow').click()
    screen.should_contain('A1')
    assert calls == ['A', 'A']


def test_lazy_load_after_nodes_were_replaced(screen: Screen):
    calls: list[str] = []
    loaded = asyncio.Event()

    @ui.page('/')
    def page():
        async def load(e):
            calls.append(e.key)
            await loaded.wait()
            return [{'id': f'{e.key}1'}]

        tree = ui.tree([{'id': 'A', 'lazy': True}], label_key='id', on_lazy_load=load)
        ui.button('Replace', on_click=lambda: tree.props.update(nodes=[{'id': 'A', 'lazy': True, 'children': []}]))
        ui.button('Finish', on_click=loaded.set)

    screen.open('/')
    screen.find_by_class('q-tree__arrow').click()
    screen.click('Replace')
    screen.click('Finish')
    screen.wait(0.5)
    screen.should_not_contain('A1')
    assert calls == ['A']

    screen.find_by_class('q-tree__arrow').click()
    screen.should_contain('A1')
    assert calls == ['A', 'A']
