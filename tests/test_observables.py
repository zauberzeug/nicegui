import asyncio
import copy
import gc
import pickle
import weakref
from typing import Any

import pytest

from nicegui import ui
from nicegui.observables import ObservableDict, ObservableList, ObservableSet
from nicegui.testing import Screen, User

# pylint: disable=global-statement
count = 0


def reset_counter():
    global count  # noqa: PLW0603
    count = 0


def increment_counter():
    global count  # noqa: PLW0603
    count += 1


async def increment_counter_slowly(_):
    global count  # noqa: PLW0603
    await asyncio.sleep(0.1)
    count += 1


def test_observable_dict():
    reset_counter()
    data: ObservableDict[str, int] = ObservableDict(on_change=increment_counter)
    data['a'] = 1
    assert count == 1
    del data['a']
    assert count == 2
    data.update({'b': 2, 'c': 3})
    assert count == 3
    data.pop('b')
    assert count == 4
    data.popitem()
    assert count == 5
    data.clear()
    assert count == 6
    data.setdefault('a', 1)
    assert count == 7
    data |= {'b': 2}
    assert count == 8


def test_observable_list():
    reset_counter()
    data: ObservableList[int] = ObservableList(on_change=increment_counter)
    data.append(1)
    assert count == 1
    data.extend([2, 3, 4])
    assert count == 2
    data.insert(0, 0)
    assert count == 3
    data.remove(1)
    assert count == 4
    data.pop(-1)
    assert count == 5
    data.sort()
    assert count == 6
    data.reverse()
    assert count == 7
    data[0] = 1
    assert count == 8
    data[0:2] = [1, 2, 3]
    assert count == 9
    del data[0]
    assert count == 10
    del data[0:1]
    assert count == 11
    data.clear()
    assert count == 12
    data += [1, 2, 3]
    assert count == 13


def test_observable_set():
    reset_counter()
    data = ObservableSet({1, 2, 3, 4, 5}, on_change=increment_counter)
    data.add(6)
    assert count == 1
    data.remove(1)
    assert count == 2
    data.discard(2)
    assert count == 3
    data.pop()
    assert count == 4
    data.clear()
    assert count == 5
    data.update({1, 2, 3})
    assert count == 6
    data.intersection_update({1, 2})
    assert count == 7
    data.difference_update({1})
    assert count == 8
    data.symmetric_difference_update({1, 2})
    assert count == 9
    data |= {1, 2, 3}
    assert count == 10
    data &= {1, 2}
    assert count == 11
    data -= {1}
    assert count == 12
    data ^= {1, 2}
    assert count == 13


def test_nested_observables():
    reset_counter()
    data: ObservableDict[str, Any] = ObservableDict({
        'a': 1,
        'b': [1, 2, 3, {'x': 1, 'y': 2, 'z': 3}],
        'c': {'x': 1, 'y': 2, 'z': 3, 't': [1, 2, 3]},
        'd': {1, 2, 3},
    }, on_change=increment_counter)
    data['a'] = 42
    assert count == 1
    data['b'].append(4)
    assert count == 2
    data['b'][3].update(t=4)
    assert count == 3
    data['c']['x'] = 2
    assert count == 4
    data['c']['t'].append(4)
    assert count == 5
    data['d'].add(4)
    assert count == 6


def test_async_handler(screen: Screen):
    reset_counter()
    data: ObservableList[int] = ObservableList(on_change=increment_counter_slowly)

    @ui.page('/')
    def page():
        ui.button('Append 42', on_click=lambda: data.append(42))

    screen.open('/')
    assert count == 0

    screen.click('Append 42')
    screen.wait_for(lambda: count > 0)
    screen.wait(0.1)
    assert count == 1


def test_setting_change_handler():
    reset_counter()
    data: ObservableList[int] = ObservableList()
    data.append(1)
    assert count == 0

    data.on_change(increment_counter)
    data.append(2)
    assert count == 1


def test_copy():
    changes: list[object] = []
    root = ObservableDict({'a': [[1, 2, 3], [4, 5, 6]]}, on_change=changes.append)
    a = root['a']
    b = copy.copy(a)
    c = copy.deepcopy(a)
    d = copy.deepcopy(root)
    a.append([7, 8, 9])
    a[0][0] = 0

    assert a == [[0, 2, 3], [4, 5, 6], [7, 8, 9]]
    assert b == [[0, 2, 3], [4, 5, 6]]
    assert c == [[1, 2, 3], [4, 5, 6]]
    assert d == {'a': [[1, 2, 3], [4, 5, 6]]}

    changes.clear()
    b.append([10])
    c[0].append(11)
    d['a'][0].append(12)
    assert changes == [], 'changing a copy should not notify the original'


async def test_no_infinite_recursion(user: User):
    @ui.page('/')
    def page():
        list_ = ObservableList([1, 2, 3])
        list_ += list_
        ui.label(str(list_))

    await user.open('/')
    await user.should_see('[1, 2, 3, 1, 2, 3]')


def test_rebuilding_list_in_place_does_not_accumulate_handlers():
    reset_counter()
    data: ObservableList[dict[str, int]] = ObservableList([{}], on_change=increment_counter)
    for _ in range(3):
        data[:] = list(data)
    assert count == 3
    data[0]['x'] = 1
    assert count == 4, 'mutating a surviving item should fire exactly one change event'


def test_replacing_list_does_not_accumulate_handlers():
    reset_counter()
    data: ObservableDict[str, list[dict[str, int]]] = ObservableDict({'items': [{}]}, on_change=increment_counter)
    for _ in range(3):
        data['items'] = list(data['items'])
    assert count == 3
    data['items'][0]['x'] = 1
    assert count == 4, 'mutating a surviving item should fire exactly one change event'


def test_removed_dict_values_are_detached():
    reset_counter()
    data: ObservableDict[str, dict[str, int]] = ObservableDict(
        {'a': {}, 'b': {}, 'c': {}, 'd': {}}, on_change=increment_counter)
    detached = [data.pop('a'), data.popitem()[1], data['b'], data['c']]
    del data['b']
    data['c'] = {'new': True}
    data.update(e={})
    detached.append(data['e'])
    data.update(e={})
    n = count
    for item in detached:
        item['x'] = 1
    assert count == n, 'detached items should not fire change events anymore'
    data['c']['x'] = 1
    assert count == n + 1, 'items which are still contained should fire change events'
    item = data['c']
    data.clear()
    item['y'] = 2
    assert count == n + 2, 'items removed by clearing the dict should not fire change events anymore'


def test_removed_list_items_are_detached():
    reset_counter()
    data: ObservableList[dict[str, int]] = ObservableList([{}, {}, {}, {}, {}, {}, {}], on_change=increment_counter)
    detached = [data.pop(), data[0], data[1], data[2], *data[3:5]]
    data.remove(data[0])
    del data[0]
    data[0] = {'new': True}
    del data[1:3]
    data.clear()
    n = count
    for item in detached:
        item['x'] = 1
    assert count == n, 'detached items should not fire change events anymore'


def test_items_from_failed_list_operations_are_not_observed():
    reset_counter()
    data: ObservableList[dict[str, int]] = ObservableList([{}, {}], on_change=increment_counter)
    orphans: list[ObservableDict[str, int]] = [ObservableDict(), ObservableDict(), ObservableDict(), ObservableDict()]

    def failing_iterable():
        yield orphans[0]
        raise RuntimeError('boom')

    with pytest.raises(RuntimeError, match='boom'):
        data.extend(failing_iterable())
    with pytest.raises(RuntimeError, match='boom'):
        data[:] = failing_iterable()
    with pytest.raises(ValueError):
        data[::2] = [orphans[1], orphans[2]]
    with pytest.raises(TypeError):
        data.insert('a', orphans[3])  # type: ignore[arg-type]
    assert count == 0

    for orphan in orphans:
        orphan['x'] = 1
    assert count == 0, 'items which were never added should not fire change events'

    with pytest.raises(TypeError):
        data.insert('a', data[0])  # type: ignore[arg-type]
    data[0]['x'] = 1
    with pytest.raises(ValueError):
        data[::2] = [data[0], data[1]]
    data[0]['y'] = 2
    assert count == 2, 'items which are still contained should fire change events'


def test_multiplying_list_in_place():
    reset_counter()
    data: ObservableList[dict[str, int]] = ObservableList([{}], on_change=increment_counter)
    item = data[0]
    data *= 2
    assert count == 1
    item['x'] = 1
    assert count == 2, 'items contained multiple times should fire only one change event'
    data *= 0
    assert count == 3
    item['y'] = 2
    assert count == 3, 'items removed by multiplying with zero should not fire change events anymore'


def test_items_contained_multiple_times_are_detached_on_last_removal():
    reset_counter()
    data: ObservableList[dict[str, int]] = ObservableList(on_change=increment_counter)
    item: ObservableDict[str, int] = ObservableDict()
    data.extend([item, item, item])
    item['x'] = 1
    assert count == 2, 'items contained multiple times should fire only one change event'
    data.pop()
    data.pop()
    item['y'] = 2
    assert count == 5, 'items which are still contained once should fire change events'
    data.pop()
    item['z'] = 3
    assert count == 6, 'items removed completely should not fire change events anymore'


def test_items_shared_between_collections():
    counts = {'a': 0, 'b': 0}
    item: ObservableDict[str, int] = ObservableDict()
    a = ObservableList([item], on_change=lambda: counts.update(a=counts['a'] + 1))
    b = ObservableList([item], on_change=lambda: counts.update(b=counts['b'] + 1))
    item['x'] = 1
    assert counts == {'a': 1, 'b': 1}
    a.clear()
    item['y'] = 2
    assert counts == {'a': 2, 'b': 2}, 'item should only notify the collection which still contains it'
    assert b == [item]


def test_discarded_collections_are_garbage_collected():
    data: ObservableDict[str, list[dict[str, int]]] = ObservableDict({'items': [{}]})
    refs = [weakref.ref(data['items'])]
    for _ in range(3):
        data['items'] = list(data['items'])
        refs.append(weakref.ref(data['items']))
    child = data['items'][0]
    del data
    gc.collect()
    assert [ref() for ref in refs] == [None, None, None, None], 'discarded collections should be garbage-collected'
    assert child == {}


def test_nested_observables_are_picklable():
    reset_counter()
    data = ObservableList([{'id': 1, 'tags': ['a', 'b']}, {'id': 2}])
    restored = pickle.loads(pickle.dumps(data))
    assert restored == [{'id': 1, 'tags': ['a', 'b']}, {'id': 2}]
    assert isinstance(restored, ObservableList)
    assert isinstance(restored[0], ObservableDict)
    assert isinstance(restored[0]['tags'], ObservableList)
    root = ObservableList(restored, on_change=increment_counter)
    root[0]['x'] = 1
    assert count == 1, 'a restored tree should wire up freshly and notify exactly once'


def test_pop_missing_key_raises_keyerror():
    reset_counter()
    data = ObservableDict({'a': 1}, on_change=increment_counter)
    with pytest.raises(KeyError):
        data.pop('missing')  # like dict.pop, a missing key without default raises
    assert count == 0, 'a failed pop must not fire a change event'
    assert data.pop('missing', 'default') == 'default'
    assert count == 0, 'popping a missing key with a default must not fire a change event'
    assert data.pop('a') == 1
    assert count == 1, 'popping an existing key fires exactly one change event'
    assert data.pop('a', None) is None, 'the default is returned when the key is gone'
    assert count == 1, 'popping a now-missing key with a default must not fire another change event'


def test_no_op_dict_mutations_do_not_fire_change_events():
    reset_counter()
    data = ObservableDict({'a': 1}, on_change=increment_counter)
    assert data.setdefault('a', 2) == 1, 'setdefault must not overwrite an existing key'
    data.update({})
    data |= {}
    assert count == 0, 'no-op mutations must not fire a change event'
    assert data.setdefault('b', 2) == 2
    data.update({'c': 3})
    assert count == 2, 'real mutations still fire exactly one change event each'


def test_no_op_list_mutations_do_not_fire_change_events():
    reset_counter()
    data = ObservableList([1], on_change=increment_counter)
    data.extend([])
    data += []
    data *= 1
    assert count == 0, 'no-op mutations must not fire a change event'
    data.extend([2])
    assert count == 1, 'a real mutation still fires exactly one change event'


def test_no_op_set_mutations_do_not_fire_change_events():
    reset_counter()
    data = ObservableSet({1, 2}, on_change=increment_counter)
    data.add(1)
    data.discard(3)
    data.update({1})
    data.intersection_update({1, 2, 3})
    data.difference_update({4})
    data.symmetric_difference_update(set())
    assert count == 0, 'no-op mutations must not fire a change event'
    data.add(3)
    data.discard(3)
    assert count == 2, 'real mutations still fire exactly one change event each'


async def test_collections_reject_arbitrary_attributes(user: User):
    @ui.page('/')
    def page():
        ui.label('Hello')

    await user.open('/')
    label = user.find(ui.label).elements.pop()
    for data in [ObservableDict(), ObservableList(), ObservableSet(), label.props, label.classes, label.style]:
        with pytest.raises(AttributeError):
            data.foo = 1  # type: ignore[attr-defined]


def test_item_shared_between_branches_notifies_common_ancestor_once():
    counts = {'b': 0, 'c': 0, 'root': 0}
    item: ObservableDict[str, int] = ObservableDict()
    b = ObservableList([item], on_change=lambda: counts.update(b=counts['b'] + 1))
    c = ObservableList([item], on_change=lambda: counts.update(c=counts['c'] + 1))
    root = ObservableList([b, c], on_change=lambda: counts.update(root=counts['root'] + 1))
    assert len(root) == 2
    item['x'] = 1
    assert counts == {'b': 1, 'c': 1, 'root': 1}, 'a shared item should notify a common ancestor only once'


def test_cyclic_collections_notify_once():
    counts = {'a': 0, 'b': 0}
    a: ObservableList = ObservableList(on_change=lambda: counts.update(a=counts['a'] + 1))
    b: ObservableList = ObservableList([a], on_change=lambda: counts.update(b=counts['b'] + 1))
    a.append(b)
    counts.update(a=0, b=0)
    a.append(1)
    assert counts == {'a': 1, 'b': 1}, 'cyclic collections should not recurse endlessly'


def test_nested_change_refreshes_ancestors_last_modified():
    root = ObservableList([[1]])
    root.last_modified = 0
    root[0].append(2)
    assert root.last_modified > 0, 'mutating a nested collection should refresh the ancestor'
