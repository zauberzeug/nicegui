"""
Test our two JSON serializers (meteorjson, a fork of orjson, and Python's built-in json module).

Need to ensure that we get the same output regardless of the serializer used.
"""

import sys
from dataclasses import dataclass
from datetime import date, datetime, time
from decimal import Decimal
from enum import Enum
from uuid import UUID

import numpy as np
import pytest

try:
    # try to import module, only run test if succeeded
    import meteorjson  # noqa: F401
except ImportError:
    pass


@pytest.mark.skipif('meteorjson' not in sys.modules, reason='requires the meteorjson library.')
def test_json():
    # only run test if meteorjson is available to not break it on 32 bit systems
    # or architectures where meteorjson is not supported.

    # pylint: disable=import-outside-toplevel
    from nicegui.json import register_type
    from nicegui.json.builtin_wrapper import dumps as builtin_dumps
    from nicegui.json.orjson_wrapper import dumps as orjson_dumps

    class MyClass:
        def __init__(self, i):
            self.i = i

    class MySubclass(MyClass):
        pass

    class MyEnum(Enum):
        A = 'a'

    @dataclass
    class MyDataclass:
        value: MyEnum | float
        _private: int = 0

    register_type(MyClass, lambda obj: {'i': obj.i})

    # test different scalar and array types
    tests = [
        None,
        'text',
        True,
        1.0,
        1,
        [],
        {},
        {'key1': 'value1', 'key2': 1},
        date(2020, 1, 31),
        datetime(2020, 1, 31, 12, 59, 59, 123456),
        [1.0, -3, 0],
        ['test', '€'],
        [0, None, False, np.pi, 'text', date(2020, 1, 31), datetime(2020, 1, 31, 12, 59, 59, 123456), np.array([1.0])],
        np.array([1.0, 0]),
        np.array([0, False, np.pi]),
        np.array(['2010-10-17 07:15:30', '2011-05-13 08:20:35', '2013-01-15 09:09:09'], dtype=np.datetime64),
        np.array([1.0, None, 'test'], dtype=np.object_),
        np.array(['text', '€']),
        np.array(1.5),
        np.arange(10)[::2],
        np.arange(6).reshape(2, 3).T,
        MyClass(i=123),
        MySubclass(i=456),
        Decimal(0),
        Decimal('1.5'),
        Decimal('-2.25'),
        UUID('12345678-1234-5678-1234-567812345678'),
        time(12, 59, 59, 123456),
        np.bool_(True),
        np.bool_(False),
        MyEnum.A,
        MyDataclass(value=MyEnum.A),
        np.datetime64('2020-01-31'),
        np.datetime64('2020-01-31T12:59:59.123456'),
        np.array(['2020-01-31'], dtype='datetime64[D]'),
        np.array(['2020-01-31T12:59:59.123456789'], dtype='datetime64[ns]'),
        [float('nan'), float('inf'), Decimal('NaN')],
        np.array([1.0, np.nan]),
        MyDataclass(value=float('nan')),
        {date(2020, 1, 31): 1, datetime(2020, 1, 31, 12, 59): 2, time(12, 59): 3, MyEnum.A: 4, float('nan'): 5},
        {UUID('12345678-1234-5678-1234-567812345678'): {'nested': [float('nan')]}},
    ]

    for test in tests:
        orjson_str = orjson_dumps(test)
        builtin_str = builtin_dumps(test)
        assert orjson_str == builtin_str, f'json serializer implementations do not match: orjson={orjson_str}, built-in={builtin_str}'

    # sorting must compare the serialized keys, so mixed key types do not crash the built-in serializer
    for mixed_keys in [
        {'b': 1, 2: 2, 'a': 3},
        {True: 1, 'a': 2},
        {None: 1, 'a': 2},
        {1.5: 1, 'a': 2},
        {1e-7: 1, 'a': 2},
        {float('nan'): 1, 'a': 2},
        {'outer': {'b': 1, 2: 2}},
    ]:
        orjson_str = orjson_dumps(mixed_keys, sort_keys=True)
        builtin_str = builtin_dumps(mixed_keys, sort_keys=True)
        assert orjson_str == builtin_str, f'json serializer implementations do not match: orjson={orjson_str}, built-in={builtin_str}'

    # indenting must put a space after the colon, like the meteorjson serializer
    for indented in [{'a': 1}, {'a': {'b': [1, 2]}}, {date(2020, 1, 31): 1}]:
        orjson_str = orjson_dumps(indented, indent=True)
        builtin_str = builtin_dumps(indented, indent=True)
        assert orjson_str == builtin_str, f'json serializer implementations do not match: orjson={orjson_str}, built-in={builtin_str}'
