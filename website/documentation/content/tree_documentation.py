from nicegui import ui

from . import doc


@doc.demo(ui.tree)
def main_demo() -> None:
    ui.tree([
        {'id': 'numbers', 'children': [{'id': '1'}, {'id': '2'}]},
        {'id': 'letters', 'children': [{'id': 'A'}, {'id': 'B'}]},
    ], label_key='id', on_select=lambda e: ui.notify(e.value))


@doc.demo('Updating nodes', '''
    It's simple to update nodes via the `nodes` property.
''')
def adding_nodes():
    import random

    def add_node():
        tree.props['nodes'].append({'id': random.choice('ABCDEFGHIJKLMNOPQRSTUVWXYZ')})

    tree = ui.tree([], label_key='id', tick_strategy='leaf')
    ui.button('Add node', on_click=add_node)


@doc.demo('Tree with custom header and body', '''
    Scoped slots can be used to insert custom content into the header and body of a tree node.
    See the [Quasar documentation](https://quasar.dev/vue-components/tree#customize-content) for more information.
''')
def tree_with_custom_header_and_body():
    tree = ui.tree([
        {'id': 'numbers', 'description': 'Just some numbers', 'children': [
            {'id': '1', 'description': 'The first number'},
            {'id': '2', 'description': 'The second number'},
        ]},
        {'id': 'letters', 'description': 'Some latin letters', 'children': [
            {'id': 'A', 'description': 'The first letter'},
            {'id': 'B', 'description': 'The second letter'},
        ]},
    ], label_key='id', on_select=lambda e: ui.notify(e.value))

    tree.add_slot('default-header', '''
        <span :props="props">Node <strong>{{ props.node.id }}</strong></span>
    ''')
    tree.add_slot('default-body', '''
        <span :props="props">Description: "{{ props.node.description }}"</span>
    ''')


@doc.demo('Tree with checkboxes', '''
    The tree can be used with checkboxes by setting the "tick-strategy" prop.
''')
def tree_with_checkboxes():
    ui.tree([
        {'id': 'A', 'children': [{'id': 'A1'}, {'id': 'A2'}]},
        {'id': 'B', 'children': [{'id': 'B1'}, {'id': 'B2'}]},
    ], label_key='id', tick_strategy='leaf', on_tick=lambda e: ui.notify(e.value))


@doc.demo('Expand/collapse programmatically', '''
    The whole tree or individual nodes can be toggled programmatically using the `expand()` and `collapse()` methods.
    This even works if a node is disabled (e.g. not clickable by the user).
''')
def expand_programmatically():
    t = ui.tree([
        {'id': 'A', 'children': [{'id': 'A1'}, {'id': 'A2'}], 'disabled': True},
        {'id': 'B', 'children': [{'id': 'B1'}, {'id': 'B2'}]},
    ], label_key='id').expand()

    with ui.row():
        ui.button('+ all', on_click=t.expand)
        ui.button('- all', on_click=t.collapse)
        ui.button('+ A', on_click=lambda: t.expand(['A']))
        ui.button('- A', on_click=lambda: t.collapse(['A']))


@doc.demo('Select/deselect programmatically', '''
    You can select or deselect nodes with the `select()` and `deselect()` methods.
''')
def select_programmatically():
    t = ui.tree([
        {'id': 'numbers', 'children': [{'id': '1'}, {'id': '2'}]},
        {'id': 'letters', 'children': [{'id': 'A'}, {'id': 'B'}]},
    ], label_key='id').expand()

    with ui.row():
        ui.button('Select A', on_click=lambda: t.select('A'))
        ui.button('Deselect A', on_click=t.deselect)


@doc.demo('Tick/untick programmatically', '''
    After setting a `tick_strategy`, you can tick or untick nodes with the `tick()` and `untick()` methods.
    You can either specify a list of node keys or `None` to tick or untick all nodes.
''')
def tick_programmatically():
    t = ui.tree([
        {'id': 'numbers', 'children': [{'id': '1'}, {'id': '2'}]},
        {'id': 'letters', 'children': [{'id': 'A'}, {'id': 'B'}]},
    ], label_key='id', tick_strategy='leaf').expand()

    with ui.row():
        ui.button('Tick 1, 2 and B', on_click=lambda: t.tick(['1', '2', 'B']))
        ui.button('Untick 2 and B', on_click=lambda: t.untick(['2', 'B']))
    with ui.row():
        ui.button('Tick all', on_click=t.tick)
        ui.button('Untick all', on_click=t.untick)


@doc.demo('Filter nodes', '''
    You can filter nodes by setting the `filter` property.
    The tree will only show nodes that match the filter.
''')
def filter_nodes():
    t = ui.tree([
        {'id': 'fruits', 'children': [{'id': 'Apple'}, {'id': 'Banana'}]},
        {'id': 'vegetables', 'children': [{'id': 'Potato'}, {'id': 'Tomato'}]},
    ], label_key='id').expand()
    ui.input('filter').bind_value_to(t, 'filter')


@doc.demo('Lazy loading', '''
    Nodes marked with `'lazy': True` load their children on demand.
    When such a node is expanded for the first time, the `on_lazy_load` callback is called with the node
    and returns its children, which are then stored in the node.
    The callback can be async, e.g. to query a database or an API.
    If it raises an exception, the node can be expanded again to retry.
''')
def lazy_loading():
    import asyncio

    async def load(e):
        await asyncio.sleep(0.5)
        return [{'id': f'{e.key}.{i}', 'lazy': True} for i in range(1, 4)]

    ui.tree([{'id': 'A', 'lazy': True}, {'id': 'B', 'lazy': True}], label_key='id', on_lazy_load=load)


doc.reference(ui.tree)
