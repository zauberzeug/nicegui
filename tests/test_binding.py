import copy
import gc
import math
import pickle
import weakref
from collections.abc import Callable
from typing import Any

import pytest
from selenium.webdriver.common.keys import Keys

from nicegui import binding, ui
from nicegui.elements.sortable import Sortable
from nicegui.events import ValueChangeEventArguments
from nicegui.testing import Screen, User


class PicklableModel:
    value = binding.BindableProperty()

    def __init__(self, value: int) -> None:
        self.value = value


def test_ui_select_with_tuple_as_key(screen: Screen):
    class Model:
        selection: tuple[int, int] | None = None
    data = Model()
    options = {
        (2, 1): 'option A',
        (1, 2): 'option B',
    }
    data.selection = next(iter(options))

    @ui.page('/')
    def page():
        ui.select(options).bind_value(data, 'selection')

    screen.open('/')
    screen.should_not_contain('option B')
    element = screen.click('option A')
    screen.click_at_position(element, x=20, y=100)
    screen.should_not_contain('option A')
    screen.should_contain('option B')
    assert data.selection == (1, 2)


def test_ui_select_with_list_of_tuples(screen: Screen):
    class Model:
        selection: tuple[int, int] | None = None
    data = Model()
    options = [(1, 1), (2, 2), (3, 3)]
    data.selection = options[0]

    @ui.page('/')
    def page():
        ui.select(options).bind_value(data, 'selection')

    screen.open('/')
    screen.should_not_contain('2,2')
    element = screen.click('1,1')
    screen.click_at_position(element, x=20, y=100)
    screen.should_not_contain('1,1')
    screen.should_contain('2,2')
    assert data.selection == (2, 2)


def test_ui_select_with_list_of_lists(screen: Screen):
    class Model:
        selection: list[int] | None = None
    data = Model()
    options = [[1, 1], [2, 2], [3, 3]]
    data.selection = options[0]

    @ui.page('/')
    def page():
        ui.select(options).bind_value(data, 'selection')

    screen.open('/')
    screen.should_not_contain('2,2')
    element = screen.click('1,1')
    screen.click_at_position(element, x=20, y=100)
    screen.should_not_contain('1,1')
    screen.should_contain('2,2')
    assert data.selection == [2, 2]


def test_binding_to_input(screen: Screen):
    class Model:
        text = 'one'
    data = Model()
    element: ui.input

    @ui.page('/')
    def page():
        nonlocal element
        element = ui.input().bind_value(data, 'text')

    screen.open('/')
    screen.should_contain_input('one')
    screen.type(Keys.TAB)
    screen.type('two')
    screen.should_contain_input('two')
    screen.wait_for(lambda: data.text == 'two')
    data.text = 'three'
    screen.should_contain_input('three')
    element.set_value('four')
    screen.should_contain_input('four')
    assert data.text == 'four'
    element.value = 'five'
    screen.should_contain_input('five')
    assert data.text == 'five'


def test_binding_refresh_before_page_delivery(screen: Screen):
    state = {'count': 0}

    @ui.page('/')
    def main_page() -> None:
        ui.label().bind_text_from(state, 'count')
        state['count'] += 1

    screen.open('/')
    screen.should_contain('1')


def test_missing_target_attribute(screen: Screen):
    data: dict = {}

    @ui.page('/')
    def page():
        ui.label('Hello').bind_text_to(data)
        ui.label().bind_text_from(data, 'text', lambda text: f'{text=}')

    screen.open('/')
    screen.should_contain("text='Hello'")


def test_bindable_dataclass(screen: Screen):
    @binding.bindable_dataclass(bindable_fields=['bindable'])
    class TestClass:
        not_bindable: str = 'not_bindable_text'
        bindable: str = 'bindable_text'

    instance = TestClass()

    @ui.page('/')
    def page():
        ui.label().bind_text_from(instance, 'not_bindable')
        ui.label().bind_text_from(instance, 'bindable')

    screen.open('/')
    screen.should_contain('not_bindable_text')
    screen.should_contain('bindable_text')

    assert len(binding.bindings) == 2
    assert len(binding.active_links) == 1
    assert binding.active_links[0][1] == ('not_bindable',)  # Names are now normalized to tuples


async def test_copy_instance_with_bindable_property(user: User):
    @binding.bindable_dataclass
    class Number:
        value: int = 1

    x = Number()
    y = copy.copy(x)

    @ui.page('/')
    def page():
        ui.label().bind_text_from(x, 'value', lambda v: f'x={v}')
        assert len(binding.bindings) == 1
        assert len(binding.active_links) == 0

        ui.label().bind_text_from(y, 'value', lambda v: f'y={v}')
        assert len(binding.bindings) == 2
        assert len(binding.active_links) == 0

    await user.open('/')
    await user.should_see('x=1')
    await user.should_see('y=1')

    y.value = 2
    await user.should_see('x=1')
    await user.should_see('y=2')


def test_automatic_cleanup(screen: Screen):
    class Model:
        value = binding.BindableProperty()

        def __init__(self, value: str) -> None:
            self.value = value

    def create_model_and_label(value: str) -> tuple[weakref.ref, ui.label]:
        model = Model(value)
        label = ui.label(value).bind_text(model, 'value')
        return weakref.ref(model), label

    ref1: weakref.ref
    label1: ui.label
    ref2: weakref.ref
    label2: ui.label

    @ui.page('/')
    def page():
        nonlocal ref1, label1, ref2, label2
        ref1, label1 = create_model_and_label('first label')
        ref2, label2 = create_model_and_label('second label')

    def is_alive(ref: weakref.ref) -> bool:
        return ref() is not None

    screen.open('/')
    screen.should_contain('first label')
    screen.should_contain('second label')
    assert is_alive(ref1)
    assert is_alive(ref2)

    binding.remove([label1])
    assert not is_alive(ref1)
    assert is_alive(ref2)


def test_remove_target_keeps_remaining_target_bound(nicegui_reset_globals) -> None:
    class Model:
        value = binding.BindableProperty()

        def __init__(self) -> None:
            self.value = 'initial'

    class Target:
        text = ''

    source = Model()
    target1 = Target()
    target2 = Target()

    binding.bind_to(source, 'value', target1, 'text')
    binding.bind_to(source, 'value', target2, 'text')

    binding.remove([target1])
    source.value = 'changed'

    assert target1.text == 'initial'
    assert target2.text == 'changed'


def test_remove_source_unbinds_all_targets(nicegui_reset_globals) -> None:
    class Model:
        value = binding.BindableProperty()

        def __init__(self) -> None:
            self.value = 'initial'

    class Target:
        text = ''

    source = Model()
    target = Target()

    binding.bind_to(source, 'value', target, 'text')

    binding.remove([source])
    source.value = 'changed'

    assert target.text == 'initial'
    assert not binding.bindings
    assert not binding._binding_keys_by_object  # pylint: disable=protected-access


def test_remove_rebind_preserves_bindable_property_semantics(nicegui_reset_globals) -> None:
    class Model:
        value = binding.BindableProperty()

        def __init__(self, value: list[int]) -> None:
            self.value = value

    class Target:
        value: list[int] | None = None

    source = Model([1])
    target = Target()

    binding.bind_to(source, 'value', target, 'value', forward=list)
    assert len(binding.active_links) == 0
    assert target.value == [1]

    binding.remove([source])

    binding.bind_to(source, 'value', target, 'value', forward=list)
    source.value.append(2)
    binding._refresh_step()  # pylint: disable=protected-access

    assert len(binding.active_links) == 0
    assert target.value == [1]


def test_pickle_instance_with_bindable_property() -> None:
    model = pickle.loads(pickle.dumps(PicklableModel(42)))
    assert model.value == 42


def test_local_class_with_bindable_property_is_garbage_collected() -> None:
    def create_class() -> weakref.ref:
        class Model:
            value = binding.BindableProperty()

        model = Model()
        model.value = 1
        return weakref.ref(Model)

    ref = create_class()
    gc.collect()
    assert ref() is None


async def test_nested_propagation(user: User):
    class Demo:
        a = binding.BindableProperty()
        b = binding.BindableProperty(on_change=lambda obj, _: obj.change_a())

        def __init__(self) -> None:
            self.a = 0
            self.b = 0

        def change_a(self) -> None:
            self.a = 1
            self.a = 2

    demo = Demo()

    @ui.page('/')
    def page():
        ui.label().bind_text_from(demo, 'a', lambda a: f'a = {a}')
        ui.number().bind_value_to(demo, 'b')  # should set a to 1 and then 2

    await user.open('/')
    await user.should_see('a = 2')  # the final value of a should be 2


@pytest.mark.parametrize('element_type, kwargs, name, value', [
    (ui.table, {'rows': [], 'column_defaults': {'align': 'left'}}, 'columns', [{'name': 'a', 'field': 'a'}]),
    (ui.codemirror, {}, 'decorations', None),
    (ui.codemirror, {}, 'line_anchors', None),
    (ui.notification, {}, 'message', 42),
    (ui.notification, {}, 'timeout', None),
    (ui.notification, {}, 'timeout', 0.0021),
    (ui.notification, {}, 'timeout', float('nan')),
    (Sortable, {'element': ui.row, 'options': None, 'on_end': None, 'animation': 0.15, 'handle': None, 'group': None,
                'ghost_class': ''}, 'animation', 0.0021),
    (ui.select, {'options': [1, 2]}, 'value', 7),
    (ui.select, {'options': {1: 'a'}}, 'value', '1'),
    (ui.select, {'options': [1, 2], 'multiple': True}, 'value', [1, 7]),
    (ui.toggle, {'options': [1, 2]}, 'value', 9),
    (ui.radio, {'options': [1, 2]}, 'value', 9),
])
async def test_polled_binding_to_normalizing_setter(element_type: type, kwargs: dict, name: str, value: Any, user: User):
    updates = []

    class Element(element_type):
        def update(self) -> None:
            updates.append(name)
            super().update()

    @ui.page('/')
    def page():
        element = Element(**{key: arg() if arg is ui.row else arg for key, arg in kwargs.items()})
        binding.bind_from(element, name, {'value': value}, 'value')

    await user.open('/')
    updates.clear()
    for _ in range(3):
        binding._refresh_step()  # pylint: disable=protected-access
    assert not updates


async def test_deleting_bound_elements_during_propagation(user: User):
    @binding.bindable_dataclass
    class Model:
        value: bool = False

    model = Model()
    values_of_deleted_label: list[bool] = []

    @ui.page('/')
    def page():
        with ui.row() as row:
            ui.label().bind_text_from(model, 'value', lambda value: f'Row: {value}')
            label = ui.label()
        ui.checkbox(on_change=row.clear).bind_value_from(model, 'value')
        label.bind_text_from(model, 'value', values_of_deleted_label.append)
        ui.label().bind_text_from(model, 'value', lambda value: f'Label: {value}')

    await user.open('/')
    await user.should_see('Row: False')
    await user.should_see('Label: False')

    model.value = True
    await user.should_not_see('Row:')
    await user.should_see('Label: True')
    assert True not in values_of_deleted_label, 'a deleted element should not be updated'


async def test_deleting_bound_elements_during_refresh_step(user: User):
    state = {'value': False}
    values_of_deleted_label: list[bool] = []

    @ui.page('/')
    def page():
        with ui.row() as row:
            ui.label().bind_text_from(state, 'value', lambda value: f'Row: {value}')
            label = ui.label()
        ui.checkbox(on_change=row.clear).bind_value_from(state, 'value')
        label.bind_text_from(state, 'value', values_of_deleted_label.append)
        nonlocal trailing_label
        trailing_label = ui.label().bind_text_from(state, 'value', lambda value: f'Label: {value}')

    trailing_label: ui.label | None = None
    await user.open('/')
    await user.should_see('Row: False')
    await user.should_see('Label: False')

    state['value'] = True
    binding._refresh_step()  # pylint: disable=protected-access
    assert trailing_label is not None
    assert trailing_label.text == 'Label: True'
    assert True not in values_of_deleted_label, 'a deleted element should not be updated'


def test_remove_and_rebind_during_refresh_step(nicegui_reset_globals):
    state = {'value': False}
    trigger = {'value': False}
    target = {'a': 'init', 'b': 'init'}
    removed_during_transform = {'text': 'init'}

    def rebind(value: bool) -> bool:
        if value:
            binding.remove([target])
            binding.bind_from(target, 'b', state, 'value', lambda v: f'NEW_B:{v}')
        return value

    def self_deleting_transform(value: bool) -> str:
        if value:
            binding.remove([removed_during_transform])
        return f'UPDATED:{value}'

    binding.bind_from(trigger, 'value', state, 'value', rebind)
    binding.bind_from(target, 'a', state, 'value', lambda value: f'OLD_A:{value}')
    binding.bind_from(removed_during_transform, 'text', state, 'value', self_deleting_transform)

    state['value'] = True
    binding._refresh_step()  # pylint: disable=protected-access
    assert target['a'] == 'OLD_A:False'
    assert target['b'] == 'NEW_B:True'
    assert removed_during_transform['text'] == 'UPDATED:False'


async def test_changing_bound_value_during_propagation(user: User):
    @binding.bindable_dataclass
    class Model:
        value: int = 0

    model = Model()

    def limit(e: ValueChangeEventArguments):
        model.value = min(e.value, 10)

    @ui.page('/')
    def page():
        ui.number(on_change=limit).bind_value(model, 'value')
        ui.label().bind_text_from(model, 'value', lambda value: f'Label: {value}')

    await user.open('/')
    await user.should_see('Label: 0')

    model.value = 50
    await user.should_see('Label: 10')


async def test_new_binding_keeps_values_of_other_clients(create_user: Callable[[], User]):
    @binding.bindable_dataclass
    class Defaults:
        name: str = 'Anonymous'

    defaults = Defaults()

    @ui.page('/')
    def page():
        ui.input('Name').bind_value_from(defaults, 'name')

    user = create_user()
    await user.open('/')
    await user.should_see('Anonymous')

    user.find('Name').clear().type('Alice')
    await create_user().open('/')
    await user.should_see('Alice')

    defaults.name = 'Bob'
    await user.should_see('Bob')


async def test_previous_value_of_nested_assignment(user: User):
    events = []

    @ui.page('/')
    def page():
        source = ui.input(value='first', on_change=lambda e: events.append((e.value, e.previous_value)))
        target = ui.input().bind_value_from(source)
        target.on_value_change(lambda e: source.set_value('third') if e.value == 'second' else None)
        source.set_value('second')

    await user.open('/')
    assert events == [('third', 'second'), ('second', 'first')], \
        'each event should report the value replaced by its assignment, even if a handler assigns again'


def test_binding_other_dict_is_strict(screen: Screen):
    data: dict[str, str] = {}

    @ui.page('/')
    def page():
        label = ui.label()
        with pytest.raises(KeyError):
            binding.bind(label, 'text', data, 'non_existent_key', other_strict=True)

    screen.open('/')


def test_binding_object_is_strict(screen: Screen):
    class Model:
        attribute = 'existing-attribute'
    model = Model()

    @ui.page('/')
    def page():
        label = ui.label()
        with pytest.raises(AttributeError):
            binding.bind(model, 'no_attribute', label, 'no_text')

    screen.open('/')


def test_binding_dict_is_not_strict(screen: Screen):
    data: dict[str, str] = {}

    @ui.page('/')
    def page():
        label = ui.label()
        binding.bind(data, 'non_existing_key', label, 'text')  # no exception

    screen.open('/')


def test_binding_refresh_interval_none(screen: Screen):
    class Model:
        value = 0

    @ui.page('/')
    def page():
        ui.label().bind_text_from(Model, 'value', lambda value: f'Value is {value}')

    screen.ui_run_kwargs['binding_refresh_interval'] = None
    screen.open('/')
    screen.should_contain('Value is 0')
    screen.assert_py_logger(
        'WARNING', 'Starting active binding loop even though it was disabled via binding_refresh_interval=None.',
    )


@pytest.mark.parametrize('data_type', ['dict-dict', 'object-dict', 'dict-object'])
@pytest.mark.parametrize('initialize', [True, False])
async def test_nested_binding(data_type: str, initialize: bool, user: User):
    class Data:
        def __init__(self, config: dict[str, int]) -> None:
            self.config = config

    class Config:
        def __init__(self, volume: int) -> None:
            self.volume = volume

    data: Any
    if data_type == 'dict-dict':
        data = {'config': {'volume': 0}} if initialize else {}
    if data_type == 'object-dict':
        data = Data({'volume': 0} if initialize else {})
    if data_type == 'dict-object':
        data = {'config': Config(0)} if initialize else {}

    @ui.page('/')
    def page():
        ui.number('Volume', min=0, max=100, value=50).bind_value_to(data, ('config', 'volume'),
                                                                    forward=lambda v: int(v or 0))
        ui.label().bind_text_from(data, ('config', 'volume'), backward=lambda v: f'Volume: {v}%')
        with pytest.raises((KeyError, AttributeError), match=r'Could not bind non-existing'):
            ui.input().bind_value(data, ('x', 'y'), strict=True)
        with pytest.raises(AssertionError, match='cannot be empty'):
            ui.input().bind_value(data, ())
        with pytest.raises(AssertionError, match='cannot be empty'):
            ui.input().bind_value(data, '')
        with pytest.raises(AssertionError, match='must contain only strings'):
            ui.input().bind_value(data, ('valid', 123))  # type: ignore[arg-type]

    await user.open('/')
    await user.should_see('Volume: 50%')
    if data_type == 'dict-dict':
        assert data == {'config': {'volume': 50}}
    if data_type == 'object-dict':
        assert data.config == {'volume': 50}
    if data_type == 'dict-object':
        if initialize:
            assert data['config'].volume == 50
        else:
            assert data == {'config': {'volume': 50}}


async def test_nan_two_way_binding(user: User):
    changes: list[float] = []

    class Model:
        x = binding.BindableProperty(on_change=lambda _owner, value: changes.append(value))

        def __init__(self) -> None:
            self.x = 0.0

    model = Model()

    @ui.page('/')
    def page():
        ui.input().bind_value(model, 'x')

    await user.open('/')
    inp = user.find(ui.input).elements.pop()

    model.x = math.nan
    assert math.isnan(inp.value)
    assert changes == [math.nan]

    model.x = float('nan')  # a fresh NaN is not a change
    assert changes == [math.nan]

    model.x = 1.5
    assert inp.value == 1.5
    assert changes == [math.nan, 1.5]


def test_bindable_property_with_custom_attribute_name(nicegui_reset_globals) -> None:
    class CustomProperty(binding.BindableProperty):
        def __set_name__(self, owner, name: str) -> None:
            super().__set_name__(owner, name)
            self._attribute_name = f'custom_{name}'

    class Model:
        value = CustomProperty()

        def __init__(self) -> None:
            self.value = 1

    class Target:
        value = 0

    model = Model()
    target = Target()
    binding.bind_to(model, 'value', target, 'value')
    assert len(binding.active_links) == 0

    model.value = 2
    assert target.value == 2


async def test_bind_visibility_with_value(user: User):
    data = {'mode': 'simple', 'debug': True}

    @ui.page('/')
    def page():
        ui.label('Advanced settings').bind_visibility(data, 'mode', value='advanced')
        ui.label('Debug output').bind_visibility(data, 'debug', value=True)

    await user.open('/')
    await user.should_not_see('Advanced settings')
    assert data == {'mode': 'simple', 'debug': True}

    data['mode'] = 'advanced'
    await user.should_see('Advanced settings')

    user.find('Debug output').elements.pop().set_visibility(False)
    assert data == {'mode': 'advanced', 'debug': False}
