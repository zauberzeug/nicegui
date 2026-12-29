import re
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import polars as pl
import pytest
from selenium.webdriver.common.by import By

from nicegui import ui
from nicegui.testing import Screen, User


def columns() -> list:
    return [
        {'name': 'name', 'label': 'Name', 'field': 'name', 'required': True},
        {'name': 'age', 'label': 'Age', 'field': 'age', 'sortable': True},
    ]


def rows() -> list:
    return [
        {'id': 0, 'name': 'Alice', 'age': 18},
        {'id': 1, 'name': 'Bob', 'age': 21},
        {'id': 2, 'name': 'Lionel', 'age': 19},
    ]


def test_table(screen: Screen):
    @ui.page('/')
    def page():
        ui.table(title='My Team', columns=columns(), rows=rows())

    screen.open('/')
    screen.should_contain('My Team')
    screen.should_contain('Name')
    screen.should_contain('Alice')
    screen.should_contain('Bob')
    screen.should_contain('Lionel')
    screen.should_not_contain('Records per page')


def test_pagination_int(screen: Screen):
    @ui.page('/')
    def page():
        ui.table(columns=columns(), rows=rows(), pagination=2)

    screen.open('/')
    screen.should_contain('Alice')
    screen.should_contain('Bob')
    screen.should_not_contain('Lionel')
    screen.should_contain('1–2 of 3')  # noqa: RUF001


def test_pagination_dict(screen: Screen):
    @ui.page('/')
    def page():
        ui.table(columns=columns(), rows=rows(), pagination={'rowsPerPage': 2})

    screen.open('/')
    screen.should_contain('Alice')
    screen.should_contain('Bob')
    screen.should_not_contain('Lionel')
    screen.should_contain('1–2 of 3')  # noqa: RUF001


@pytest.mark.parametrize('pagination,pagination_controls,expected', [
    (None, None, False),
    (5, None, True),
    (5, False, False),
    (None, True, True),
])
def test_pagination(screen: Screen, pagination: int | None, pagination_controls: bool | None, expected: bool):
    @ui.page('/')
    def page():
        ui.table(columns=columns(), rows=rows(), pagination=pagination, pagination_controls=pagination_controls)

    screen.open('/')
    if expected:
        screen.should_contain('Records per page')
    else:
        screen.should_not_contain('Records per page')


@pytest.mark.parametrize('pagination_controls', [None, False])
def test_pagination_setter(screen: Screen, pagination_controls: bool | None):
    @ui.page('/')
    def page():
        table = ui.table(columns=columns(), rows=rows(), pagination_controls=pagination_controls)
        table.pagination = {'rowsPerPage': 2}

    screen.open('/')
    screen.should_contain('Alice')
    screen.should_contain('Bob')
    screen.should_not_contain('Lionel')
    if pagination_controls is None:
        screen.should_contain('1–2 of 3')  # noqa: RUF001
    else:
        screen.should_not_contain('Records per page')


def test_server_side_rows_number_survives_mount(screen: Screen):
    @ui.page('/')
    def page():
        table = ui.table(columns=[{'name': 'id', 'label': 'ID', 'field': 'id'}], rows=[], row_key='id',
                         pagination={'page': 1, 'rowsPerPage': 10, 'rowsNumber': 0})

        def load():
            table.update_rows([{'id': 1}, {'id': 2}])
            table.pagination = {**table.pagination, 'rowsNumber': 2}
        ui.timer(0, load, once=True)

    screen.open('/')
    screen.should_contain('1–2 of 2')  # noqa: RUF001


def test_filter(screen: Screen):
    @ui.page('/')
    def page():
        table = ui.table(columns=columns(), rows=rows())
        ui.input('Search by name').bind_value(table, 'filter')
        ui.label().bind_text_from(table, 'filter', lambda value: f'Filter: {value}')

    screen.open('/')
    screen.should_contain('Alice')
    screen.should_contain('Bob')
    screen.should_contain('Lionel')

    element = screen.selenium.find_element(By.XPATH, '//*[@aria-label="Search by name"]')
    element.send_keys('e')
    screen.should_contain('Filter: e')
    screen.should_contain('Alice')
    screen.should_not_contain('Bob')
    screen.should_contain('Lionel')


def test_add_remove(screen: Screen):
    @ui.page('/')
    def page():
        table = ui.table(columns=columns(), rows=rows())
        ui.button('Add', on_click=lambda: table.add_row({'id': 3, 'name': 'Carol', 'age': 32}))
        ui.button('Remove', on_click=lambda: table.remove_row(table.rows[0]))

    screen.open('/')
    screen.click('Add')
    screen.should_contain('Carol')

    screen.click('Remove')
    screen.should_not_contain('Alice')


def test_slots(screen: Screen):
    @ui.page('/')
    def page():
        with ui.table(columns=columns(), rows=rows()) as table:
            table.add_slot('top-row', '''
                <q-tr>
                    <q-th>This is the top slot.</q-th>
                </q-tr>
            ''')
            table.add_slot('body', '''
                <q-tr :props="props">
                    <q-td key="name" :props="props">overridden</q-td>
                    <q-td key="age" :props="props">
                        <q-badge color="green">{{ props.row.age }}</q-badge>
                    </q-td>
                </q-tr>
            ''')

    screen.open('/')
    screen.should_contain('This is the top slot.')
    screen.should_not_contain('Alice')
    screen.should_contain('overridden')
    screen.should_contain('21')


def test_selection(screen: Screen):
    table: ui.table

    @ui.page('/')
    def page():
        nonlocal table
        table = ui.table(columns=columns(), rows=rows(), selection='single')
        ui.radio({None: 'none', 'single': 'single', 'multiple': 'multiple'},
                 on_change=lambda e: table.set_selection(e.value))

    screen.open('/')
    screen.find('Alice').find_element(By.XPATH, 'preceding-sibling::td').click()
    screen.should_contain('1 record selected.')

    screen.find('Bob').find_element(By.XPATH, 'preceding-sibling::td').click()
    screen.wait(0.5)
    screen.should_contain('1 record selected.')

    screen.click('multiple')
    screen.wait(0.5)

    screen.find('Lionel').find_element(By.XPATH, 'preceding-sibling::td').click()
    screen.should_contain('2 records selected.')
    assert table.selection == 'multiple'

    screen.click('none')
    screen.should_not_contain('1 record selected.', duration=1.0)
    assert table.selection is None


def test_dynamic_column_attributes(screen: Screen):
    @ui.page('/')
    def page():
        ui.table(columns=[{'name': 'age', 'label': 'Age', 'field': 'age', ':format': 'value => value + " years"'}],
                 rows=[{'name': 'Alice', 'age': 18}])

    screen.open('/')
    screen.should_contain('18 years')


def test_remove_selection(screen: Screen):
    @ui.page('/')
    def page():
        t = ui.table(columns=columns(), rows=rows(), selection='single')
        ui.button('Remove first row', on_click=lambda: t.remove_row(t.rows[0]))

    screen.open('/')
    screen.find('Alice').find_element(By.XPATH, 'preceding-sibling::td').click()
    screen.should_contain('1 record selected.')

    screen.click('Remove first row')
    screen.should_not_contain('Alice')
    screen.should_not_contain('1 record selected.')


async def test_replace_rows_after_selecting_all(user: User):
    @ui.page('/')
    def page():
        table = ui.table(columns=columns(), rows=rows(), selection='multiple')
        ui.button('Select all', on_click=lambda: setattr(table, 'selected', table.rows))
        ui.button('Replace', on_click=lambda: table.update_rows([{'id': 3, 'name': 'Daniel', 'age': 33}]))

    await user.open('/')
    table = user.find(ui.table).elements.pop()
    user.find('Select all').click()
    assert table.selected == rows()

    user.find('Replace').click()
    assert table.rows == [{'id': 3, 'name': 'Daniel', 'age': 33}]
    assert table.selected == []


def test_replace_rows(screen: Screen):
    @ui.page('/')
    def page():
        t = ui.table(columns=columns(), rows=rows())

        def replace_rows_with_carol():
            t.rows = [{'id': 3, 'name': 'Carol', 'age': 32}]

        def replace_rows_with_daniel():
            t.update_rows([{'id': 4, 'name': 'Daniel', 'age': 33}])

        ui.button('Replace rows with C.', on_click=replace_rows_with_carol)
        ui.button('Replace rows with D.', on_click=replace_rows_with_daniel)

    screen.open('/')
    screen.should_contain('Alice')
    screen.should_contain('Bob')
    screen.should_contain('Lionel')

    screen.click('Replace rows with C.')
    screen.should_not_contain('Alice')
    screen.should_not_contain('Bob')
    screen.should_not_contain('Lionel')
    screen.should_contain('Carol')

    screen.click('Replace rows with D.')
    screen.should_not_contain('Carol')
    screen.should_contain('Daniel')


@pytest.mark.parametrize('df_type', ['pandas', 'polars'])
def test_create_and_update_from_df(screen: Screen, df_type: str):
    @ui.page('/')
    def page():
        DataFrame: Any
        update_from_df: Callable[..., None]
        if df_type == 'pandas':
            DataFrame = pd.DataFrame
            df = DataFrame({'name': ['Alice', 'Bob'], 'age': [18, 21]})
            table = ui.table.from_pandas(df)
            update_from_df = table.update_from_pandas
            ui.table.from_pandas(DataFrame([['Foo', 'Bar', 'Baz', 'Qux', 'Quux']],
                                 columns=['same', 'same', 'same_0', 1, '1']))
            ui.table.from_pandas(DataFrame([['Corge', 'Grault', 'Garply', 'Waldo']],
                                 columns=[pd.Timestamp('2024-01-01'), pd.Timestamp('2024-01-02'), pd.NaT, 'All']))
        else:
            DataFrame = pl.DataFrame
            df = DataFrame({'name': ['Alice', 'Bob'], 'age': [18, 21]})
            table = ui.table.from_polars(df)
            update_from_df = table.update_from_polars

        ui.button('Update', on_click=lambda: update_from_df(DataFrame({'name': ['Lionel'], 'age': [19]})))

    screen.open('/')
    screen.should_contain('Alice')
    screen.should_contain('Bob')
    screen.should_contain('18')
    screen.should_contain('21')
    if df_type == 'pandas':
        screen.should_contain('Foo')
        screen.should_contain('Bar')
        screen.should_contain('Baz')
        screen.should_contain('Qux')
        screen.should_contain('Quux')
        screen.should_contain('same_0')
        screen.should_not_contain('same_1')
        screen.should_contain('2024-01-02')
        screen.should_not_contain('00:00:00')
        screen.should_contain('Corge')
        screen.should_contain('Grault')
        screen.should_contain('NaT')
        screen.should_contain('Garply')
        screen.should_contain('Waldo')

    screen.click('Update')
    screen.should_contain('Lionel')
    screen.should_contain('19')


@pytest.mark.parametrize('df_type', ['pandas', 'polars'])
def test_problematic_datatypes(screen: Screen, df_type: str):
    @ui.page('/')
    def page():
        if df_type == 'pandas':
            pandas_df = pd.DataFrame({
                'Datetime_col': [datetime(2020, 1, 1)],
                'Datetime_col_tz': [datetime(2020, 1, 2, tzinfo=UTC)],
                'Timedelta_col': [timedelta(days=5)],
                'Complex_col': [1 + 2j],
                'Period_col': pd.Series([pd.Period('2021-01')]),
            })
            ui.table.from_pandas(pandas_df)
        else:
            polars_df = pl.DataFrame({
                'Datetime_col': [datetime(2020, 1, 1)],
                'Datetime_col_tz': [datetime(2020, 1, 2, tzinfo=UTC)],
                'Timedelta_col': [timedelta(days=5)],
                'Binary_col': ['hällo'.encode()],
            })
            ui.table.from_polars(polars_df)

    screen.open('/')
    screen.should_contain('Datetime_col')
    screen.should_contain('2020-01-01')
    screen.should_contain('Datetime_col_tz')
    screen.should_contain('2020-01-02')
    if df_type == 'pandas':
        screen.should_contain('Timedelta_col')
        screen.should_contain('5 days')
        screen.should_contain('Complex_col')
        screen.should_contain('(1+2j)')
        screen.should_contain('Period_col')
        screen.should_contain('2021-01')
    else:
        screen.should_contain('Timedelta_col')
        screen.should_contain('5 days, 0:00:00')
        screen.should_contain('Binary_col')
        screen.should_contain('hällo')


async def test_categorical_datatypes(user: User):
    table: ui.table

    class CustomValue:
        def __str__(self) -> str:
            return 'custom'

    @ui.page('/')
    def page():
        nonlocal table
        df = pd.DataFrame({
            'Interval_col': pd.cut([5, 30, 500], bins=[0, 18, 65]),
            'Datetime_col': pd.Categorical([datetime(2020, 1, 1), datetime(2020, 1, 2), None]),
            'String_col': pd.Categorical(['a', 'b', None]),
            'Mixed_col': pd.Categorical([1, 'a', None]),
            'Mixed_interval_col': pd.Categorical([pd.Interval(0, 18), 'unknown', None]),
            'Mixed_timedelta_col': pd.Categorical([timedelta(days=1, hours=2), 'later', None]),
            'Mixed_custom_col': pd.Categorical([CustomValue(), 'other', None]),
            'Mixed_complex_col': pd.Categorical([np.complex64(1 + 2j), 'real', None]),
            'Mixed_path_col': pd.Categorical([Path('a'), 'b', None]),
            'Merged_interval_col': pd.Categorical([pd.Interval(0, 18), '(0, 18]', None]),
            'Overlapping_interval_col': pd.Categorical([pd.Interval(0, 18), pd.Interval(10, 65), None],
                                                       categories=pd.Index([pd.Interval(0, 18), pd.Interval(10, 65)],
                                                                           dtype=object)),
            'Mixed_bytes_col': pd.Categorical([b'\xff', 'text', None]),
            'Unused_interval_col': pd.Categorical([datetime(2020, 1, 1, 12), datetime(2020, 1, 2, 12), None],
                                                  categories=pd.Index([datetime(2020, 1, 1, 12),
                                                                       datetime(2020, 1, 2, 12),
                                                                       pd.Interval(0, 18)], dtype=object)),
        })
        table = ui.table.from_pandas(df)

    await user.open('/')
    assert table.rows[:2] == [
        {'Interval_col': '(0, 18]', 'Datetime_col': '2020-01-01', 'String_col': 'a', 'Mixed_col': 1,
         'Mixed_interval_col': '(0, 18]', 'Mixed_timedelta_col': '1 day, 2:00:00', 'Mixed_custom_col': 'custom',
         'Mixed_complex_col': '(1+2j)', 'Mixed_path_col': 'a', 'Merged_interval_col': '(0, 18]',
         'Overlapping_interval_col': '(0, 18]', 'Mixed_bytes_col': '\\xff',
         'Unused_interval_col': datetime(2020, 1, 1, 12)},
        {'Interval_col': '(18, 65]', 'Datetime_col': '2020-01-02', 'String_col': 'b', 'Mixed_col': 'a',
         'Mixed_interval_col': 'unknown', 'Mixed_timedelta_col': 'later', 'Mixed_custom_col': 'other',
         'Mixed_complex_col': 'real', 'Mixed_path_col': 'b', 'Merged_interval_col': '(0, 18]',
         'Overlapping_interval_col': '(10, 65]', 'Mixed_bytes_col': 'text',
         'Unused_interval_col': datetime(2020, 1, 2, 12)},
    ]
    assert all(pd.isna(value) for value in table.rows[2].values()), 'missing values should stay missing'


async def test_nested_polars_datatypes(user: User):
    table: ui.table

    @ui.page('/')
    def page():
        nonlocal table
        df = pl.DataFrame({
            'Binary_list': [[b'hello', None]],
            'Duration_list': [[timedelta(days=1)]],
            'Struct': [{'binary': b'world', 'duration': timedelta(days=2), 'count': 3}],
            'Int128': [2**70],
            'Object': pl.Series([{'set': {1, 2}, 'count': 5}], dtype=pl.Object),
        }, schema_overrides={'Int128': pl.Int128})
        table = ui.table.from_polars(df)

    await user.open('/')
    assert table.rows == [{
        'Binary_list': ['hello', None],
        'Duration_list': ['1 day, 0:00:00'],
        'Struct': {'binary': 'world', 'duration': '2 days, 0:00:00', 'count': 3},
        'Int128': str(2**70),
        'Object': {'set': '{1, 2}', 'count': 5},
    }]


async def test_bytes_datatypes(user: User):
    table: ui.table

    @ui.page('/')
    def page():
        nonlocal table
        table = ui.table.from_pandas(pd.DataFrame(
            {'data': [b'abc', b'\xff', None], b'\xfe': [1, 2, 3]}))

    await user.open('/')
    assert table.rows[0] == {'data': 'abc', '\\xfe': 1}
    assert table.rows[1] == {'data': '\\xff', '\\xfe': 2}
    assert pd.isna(table.rows[2]['data']), 'missing values should stay missing'


def test_table_computed_props(screen: Screen):
    all_rows = rows()
    filtered_rows = [row for row in all_rows if 'e' in row['name']]
    filtered_sorted_rows = sorted(filtered_rows, key=lambda row: row['age'], reverse=True)

    @ui.page('/')
    async def page():
        table = ui.table(
            columns=columns(),
            rows=all_rows,
            row_key='id',
            selection='multiple',
            pagination={'rowsPerPage': 1, 'sortBy': 'age', 'descending': True})
        table.filter = 'e'

        await ui.context.client.connected()
        assert filtered_sorted_rows == await table.get_filtered_sorted_rows()
        assert filtered_sorted_rows[:1] == await table.get_computed_rows()
        assert len(filtered_sorted_rows) == await table.get_computed_rows_number()

    screen.open('/')
    screen.should_contain('Lionel')
    screen.should_not_contain('Alice')
    screen.should_not_contain('Bob')


def test_infer_columns(screen: Screen):
    @ui.page('/')
    def page():
        ui.table(rows=[
            {'name': 'Alice', 'age': 18},
            {'name': 'Bob', 'age': 21},
        ])

    screen.open('/')
    screen.should_contain('NAME')
    screen.should_contain('AGE')
    screen.should_contain('Alice')
    screen.should_contain('Bob')
    screen.should_contain('18')
    screen.should_contain('21')


def test_default_column_parameters(screen: Screen):
    @ui.page('/')
    def page():
        ui.table(rows=[
            {'name': 'Alice', 'age': 18, 'city': 'London'},
            {'name': 'Bob', 'age': 21, 'city': 'Paris'},
        ], columns=[
            {'name': 'name', 'label': 'Name', 'field': 'name'},
            {'name': 'age', 'label': 'Age', 'field': 'age'},
            {'name': 'city', 'label': 'City', 'field': 'city', 'sortable': False},
        ], column_defaults={'sortable': True})

    screen.open('/')
    screen.should_contain('Name')
    screen.should_contain('Age')
    screen.should_contain('Alice')
    screen.should_contain('Bob')
    screen.should_contain('18')
    screen.should_contain('21')
    screen.should_contain('London')
    screen.should_contain('Paris')
    assert len(screen.find_all_by_class('sortable')) == 2


async def test_update_from_pandas_with_column_defaults(user: User):
    table: ui.table

    @ui.page('/')
    def page():
        nonlocal table
        table = ui.table(rows=[], columns=[
            {'name': 'a', 'field': 'a'},
            {'name': 'b', 'field': 'b', 'align': 'left'},
        ])

    await user.open('/')
    table.update_from_pandas(pd.DataFrame({'a': [1], 'b': [2]}), column_defaults={'align': 'right'})
    assert table.columns == [
        {'name': 'a', 'field': 'a', 'align': 'right'},
        {'name': 'b', 'field': 'b', 'align': 'left'},
    ]


@pytest.mark.parametrize('df_type', ['pandas', 'polars'])
def test_columns_from_df(screen: Screen, df_type: str):
    @ui.page('/')
    def page():
        DataFrame: Any
        update_persons_from_df: Callable[..., None]
        update_cars_from_df: Callable[..., None]
        if df_type == 'pandas':
            persons = ui.table.from_pandas(pd.DataFrame({'name': ['Alice', 'Bob'], 'age': [18, 21]}))
            cars = ui.table.from_pandas(pd.DataFrame({'make': ['Ford', 'Toyota'], 'model': ['Focus', 'Corolla']}),
                                        columns=[{'name': 'make', 'label': 'make', 'field': 'make'}])
            DataFrame = pd.DataFrame
            update_persons_from_df = persons.update_from_pandas
            update_cars_from_df = cars.update_from_pandas
        else:
            persons = ui.table.from_polars(pl.DataFrame({'name': ['Alice', 'Bob'], 'age': [18, 21]}))
            cars = ui.table.from_polars(pl.DataFrame({'make': ['Ford', 'Toyota'], 'model': ['Focus', 'Corolla']}),
                                        columns=[{'name': 'make', 'label': 'make', 'field': 'make'}])
            DataFrame = pl.DataFrame
            update_persons_from_df = persons.update_from_polars
            update_cars_from_df = cars.update_from_polars

        ui.button('Update persons without columns',
                  on_click=lambda: update_persons_from_df(DataFrame({'name': ['Dan'], 'age': [5], 'sex': ['male']})))

        ui.button('Update persons with columns',
                  on_click=lambda: update_persons_from_df(DataFrame({'name': ['Stephen'], 'age': [33]}),
                                                          columns=[{'name': 'name', 'label': 'Name', 'field': 'name'}]))

        ui.button('Update cars without columns',
                  on_click=lambda: update_cars_from_df(DataFrame({'make': ['Honda'], 'model': ['Civic']})))

        ui.button('Update cars with columns',
                  on_click=lambda: update_cars_from_df(DataFrame({'make': ['Hyundai'], 'model': ['i30']}),
                                                       columns=[{'name': 'make', 'label': 'make', 'field': 'make'},
                                                                {'name': 'model', 'label': 'model', 'field': 'model'}]))

    screen.open('/')
    screen.should_contain('name')
    screen.should_contain('age')
    screen.should_contain('make')
    screen.should_not_contain('model')

    screen.click('Update persons without columns')  # infer columns (like during instantiation)
    screen.should_contain('Dan')
    screen.should_contain('5')
    screen.should_contain('male')

    screen.click('Update persons with columns')  # update columns via parameter
    screen.should_contain('Stephen')
    screen.should_not_contain('32')

    screen.click('Update cars without columns')  # don't change columns
    screen.should_contain('Honda')
    screen.should_not_contain('Civic')

    screen.click('Update cars with columns')  # update columns via parameter
    screen.should_contain('Hyundai')
    screen.should_contain('i30')


def test_new_slots(screen: Screen):
    @ui.page('/')
    def page():
        table = ui.table(rows=[{'name': 'Alice'}, {'name': 'Bob'}, {'name': 'Carol'}])
        with table.add_slot('body-cell-name'):
            with table.cell():
                ui.button().props(':label="props.value"') \
                    .on('click', js_handler='() => emit(props.value)', handler=lambda e: ui.notify(f'Clicked {e.args}'))

    screen.open('/')
    screen.should_contain('Alice')

    screen.click('Alice')
    screen.should_contain('Clicked Alice')


def test_fullscreen_scroll_behavior(screen: Screen):
    @ui.page('/')
    def page():
        ui.add_css('html { scroll-behavior: smooth }')
        ui.link('Go to bottom', '#bottom')
        ui.link_target('bottom').classes('mt-[2000px]')
        table = ui.table(rows=[{'name': 'Alice'}])
        with table.add_slot('bottom'):
            ui.button('Toggle fullscreen', on_click=table.toggle_fullscreen).props('flat')

    screen.open('/')
    screen.click('Go to bottom')
    screen.wait(1)
    position = screen.selenium.execute_script('return window.scrollY')
    assert position > 1000

    screen.click('Toggle fullscreen')
    screen.wait(0.5)
    screen.click('Toggle fullscreen')
    screen.wait(0.5)
    assert screen.selenium.execute_script('return window.scrollY') == position


def test_client_side_fullscreen_syncs_back(screen: Screen):
    table: ui.table

    @ui.page('/')
    def page():
        nonlocal table
        table = ui.table(rows=[{'name': 'Alice'}])
        table.add_slot('top', '<q-btn dense flat label="FS" @click="props.toggleFullscreen" />')

    screen.open('/')
    assert table.is_fullscreen is False

    screen.click('FS')
    screen.wait_for(lambda: table.is_fullscreen is True)
    screen.wait(0.5)  # HACK: wait for the echoed fullscreen update, so the button is not re-rendered mid-click

    screen.click('FS')
    screen.wait_for(lambda: table.is_fullscreen is False)


@pytest.mark.parametrize('index,expected,unexpected', [
    (pd.Index([100, 200], name='id'), ['id', '100', '200'], []),
    (pd.RangeIndex(start=100, stop=102, name='index'), ['index', '100', '101'], []),
    (pd.Index(['x', 'y']), ['index', 'x', 'y'], []),
    (pd.MultiIndex.from_tuples([('A', 1), ('B', 2)], names=['char', 'num']), ['char', 'num', 'A', 'B', '1', '2'], []),
    (pd.RangeIndex(start=0, stop=2), [], ['index']),
])
def test_pandas_with_index(screen: Screen, index: Any, expected: list[str], unexpected: list[str]):
    @ui.page('/')
    def page():
        df = pd.DataFrame({'value': [42, 43]}, index=index)
        ui.table.from_pandas(df)

    screen.open('/')
    screen.should_contain('value')
    screen.should_contain('42')
    screen.should_contain('43')
    for item in expected:
        screen.should_contain(item)
    for item in unexpected:
        screen.should_not_contain(item)


def test_list_cells_follow_column_settings(screen: Screen):
    @ui.page('/')
    def page():
        ui.table(columns=[{'name': 'tags', 'label': 'Tags', 'field': 'tags', 'align': 'left', 'classes': 'text-red'}],
                 rows=[{'id': 0, 'tags': ['a', 'b']}])

    screen.open('/')
    assert screen.find('a, b').value_of_css_property('text-align') == 'left'
    assert screen.find('a, b').value_of_css_property('color') == 'rgba(244, 67, 54, 1)'
    screen.assert_py_logger('WARNING', re.compile('Found list in column "tags"'))


def test_own_slot_for_list_cells(screen: Screen):
    @ui.page('/')
    def page():
        table = ui.table(rows=[{'id': 0, 'tags': ['a', 'b']}])
        table.add_slot('body-cell', '<q-td :props="props">own cell for {{ props.col.name }}</q-td>')

    screen.open('/')
    screen.should_contain('own cell for id')
    screen.should_contain('own cell for tags')


@pytest.mark.parametrize('df,expected_rows', [
    (pd.DataFrame({'id': [1, 2], 'value': [42, 43]}).set_index('id', drop=False),
     [{'id': 1, 'value': 42}, {'id': 2, 'value': 43}]),
    (pd.DataFrame({'id': [1, 2]}, index=pd.MultiIndex.from_arrays([[7, 8], ['a', 'b']], names=['id', 0])),
     [{0: 'a', 'id': 1}, {0: 'b', 'id': 2}]),
    (pd.DataFrame({'id': [1, 2]}, index=pd.MultiIndex.from_product([[7], [0, 1]], names=['id', None])),
     [{'level_1': 0, 'id': 1}, {'level_1': 1, 'id': 2}]),
    (pd.DataFrame({'id': [1, 2]}, index=pd.MultiIndex.from_arrays([[7, 8], ['a', 'b']], names=['x', 'x'])),
     [{'x_0': 7, 'x_1': 'a', 'id': 1}, {'x_0': 8, 'x_1': 'b', 'id': 2}]),
    (pd.DataFrame([[1, 3], [2, 4]], columns=pd.Index(['id', pd.NA], dtype=object), index=pd.Index([7, 8], name='x')),
     [{'x': 7, 'id': 1, '<NA>': 3}, {'x': 8, 'id': 2, '<NA>': 4}]),
    (pd.DataFrame({'id': [1, 2]}, index=pd.Index([7, 8], name='x')).set_flags(allows_duplicate_labels=False),
     [{'x': 7, 'id': 1}, {'x': 8, 'id': 2}]),
], ids=['repeated_column', 'multilevel_index', 'unnamed_level', 'repeated_level', 'missing_column_label',
        'forbidden_duplicates'])
async def test_pandas_with_index_name(user: User, df: pd.DataFrame, expected_rows: list[dict]):
    table: ui.table

    @ui.page('/')
    def page():
        nonlocal table
        table = ui.table.from_pandas(df)

    await user.open('/')
    assert table.rows == expected_rows
    assert [column['field'] for column in table.columns] == list(expected_rows[0])

    updated = df.copy()
    updated.iloc[1, 0] = 8
    table.update_from_pandas(updated)
    assert [column['field'] for column in table.columns] == list(expected_rows[0])
    assert table.rows == [expected_rows[0], {**expected_rows[1], df.columns[0]: 8}]

    table.remove_rows(table.rows[1:])
    assert table.rows == expected_rows[:1]
