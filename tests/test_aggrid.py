import inspect
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pandas as pd
import polars as pl
import pytest
from fastapi.responses import FileResponse
from selenium.webdriver.common.action_chains import ActionChains
from selenium.webdriver.common.keys import Keys

from nicegui import Event, app, ui
from nicegui.testing import Screen, User


def test_update_table(screen: Screen):
    @ui.page('/')
    def page():
        grid = ui.aggrid({
            'columnDefs': [{'field': 'name'}, {'field': 'age'}],
            'rowData': [{'name': 'Alice', 'age': 18}],
        })

        def replace_options() -> None:
            grid.options = {'columnDefs': [{'field': 'name'}], 'rowData': [{'name': 'Bob'}]}

        def reset_theme() -> None:
            grid.theme = None
            grid.options['rowData'].append({'name': 'Carol'})

        ui.button('Change age', on_click=lambda: grid.options['rowData'][0].update(age=42))
        ui.button('Replace options', on_click=replace_options)
        ui.button('Reset theme', on_click=reset_theme)

    screen.open('/')
    screen.should_contain('Name')
    screen.should_contain('Age')
    screen.should_contain('Alice')
    screen.should_contain('18')

    screen.click('Change age')
    screen.should_contain('42')

    screen.click('Replace options')
    screen.should_contain('Bob')

    screen.click('Reset theme')
    screen.should_contain('Carol')


def test_add_row(screen: Screen):
    @ui.page('/')
    def page():
        grid = ui.aggrid({
            'columnDefs': [{'field': 'name'}, {'field': 'age'}],
            'rowData': [],
        })
        ui.button('Update', on_click=grid.update)
        ui.button('Add Alice', on_click=lambda: grid.options['rowData'].append({'name': 'Alice', 'age': 18}))
        ui.button('Add Bob', on_click=lambda: grid.options['rowData'].append({'name': 'Bob', 'age': 21}))

    screen.open('/')
    screen.click('Add Alice')
    screen.click('Update')
    screen.should_contain('Alice')
    screen.should_contain('18')

    screen.click('Add Bob')
    screen.click('Update')
    screen.should_contain('Bob')
    screen.should_contain('21')


def test_click_cell(screen: Screen):
    @ui.page('/')
    def page():
        grid = ui.aggrid({
            'columnDefs': [{'field': 'name'}, {'field': 'age'}],
            'rowData': [{'name': 'Alice', 'age': 18}],
        })
        grid.on('cellClicked', lambda e: ui.label(f'{e.args["data"]["name"]} has been clicked!'))

    screen.open('/')
    screen.click('Alice')
    screen.should_contain('Alice has been clicked!')


def test_html_columns(screen: Screen):
    @ui.page('/')
    def page():
        ui.aggrid({
            'columnDefs': [{'field': 'name'}, {'field': 'count'}, {'field': 'active'}, {'field': 'empty'}],
            'rowData': [{'name': '<span class="text-bold">Alice</span>', 'count': 0, 'active': False, 'empty': None}],
        }, html_columns=[0, 1, 2, 3])

    screen.open('/')
    screen.should_contain('Alice')
    screen.should_not_contain('<span')
    assert 'text-bold' in (screen.find('Alice').get_attribute('class') or '')
    cells = screen.selenium.execute_script(
        'return Array.from(document.querySelectorAll(".ag-cell")).map(el => el.textContent);'
    )
    assert cells == ['Alice', '0', 'false', '']


def test_dynamic_method(screen: Screen):
    @ui.page('/')
    def page():
        ui.aggrid({
            'columnDefs': [{'field': 'name'}, {'field': 'age'}],
            'rowData': [{'name': 'Alice', 'age': '18'}, {'name': 'Bob', 'age': '21'}, {'name': 'Carol', 'age': '42'}],
            ':getRowHeight': 'params => params.data.age > 35 ? 50 : 25',
        })

    screen.open('/')
    trs = screen.find_all_by_class('ag-row')
    assert len(trs) == 3
    heights = [int(tr.get_attribute('clientHeight') or 0) for tr in trs]
    assert 23 <= heights[0] <= 25
    assert 23 <= heights[1] <= 25
    assert 48 <= heights[2] <= 50


def test_run_grid_method_with_argument(screen: Screen):
    @ui.page('/')
    def page():
        grid = ui.aggrid({
            'columnDefs': [{'field': 'name', 'filter': True}],
            'rowData': [{'name': 'Alice'}, {'name': 'Bob'}, {'name': 'Carol'}],
        })
        filter_model = {'name': {'filterType': 'text', 'type': 'equals', 'filter': 'Alice'}}
        ui.button('Filter', on_click=lambda: grid.run_grid_method('setFilterModel', filter_model))

    screen.open('/')
    screen.should_contain('Alice')
    screen.should_contain('Bob')
    screen.should_contain('Carol')

    screen.click('Filter')
    screen.should_not_contain('Bob')
    screen.should_not_contain('Carol')
    screen.should_contain('Alice')


def test_get_selected_rows(screen: Screen):
    @ui.page('/')
    def page():
        grid = ui.aggrid({
            'columnDefs': [{'field': 'name'}],
            'rowData': [{'name': 'Alice'}, {'name': 'Bob'}, {'name': 'Carol'}],
            'rowSelection': {'mode': 'multiRow', 'enableClickSelection': True},
        })

        async def get_selected_rows():
            ui.label(str(await grid.get_selected_rows()))
        ui.button('Get selected rows', on_click=get_selected_rows)

        async def get_selected_row():
            ui.label(str(await grid.get_selected_row()))
        ui.button('Get selected row', on_click=get_selected_row)

    screen.open('/')
    screen.click('Alice')
    screen.find('Bob')
    ActionChains(screen.selenium).key_down(Keys.SHIFT).click(screen.find('Bob')).key_up(Keys.SHIFT).perform()
    screen.click('Get selected rows')
    screen.should_contain("[{'name': 'Alice'}, {'name': 'Bob'}]")

    screen.click('Get selected row')
    screen.should_contain("{'name': 'Alice'}")


def test_replace_aggrid(screen: Screen):
    @ui.page('/')
    def page():
        with ui.row().classes('w-full') as container:
            ui.aggrid({'columnDefs': [{'field': 'name'}], 'rowData': [{'name': 'Alice'}]})

        def replace():
            with container.clear():
                ui.aggrid({'columnDefs': [{'field': 'name'}], 'rowData': [{'name': 'Bob'}]})
        ui.button('Replace', on_click=replace)

    screen.open('/')
    screen.should_contain('Alice')

    screen.click('Replace')
    screen.should_contain('Bob')
    screen.should_not_contain('Alice')


@pytest.mark.parametrize('df_type', ['pandas', 'polars'])
def test_create_from_dataframe(screen: Screen, df_type: str):
    @ui.page('/')
    def page():
        if df_type == 'pandas':
            pandas_df = pd.DataFrame({'name': ['Alice', 'Bob'], 'age': [18, 21], 42: 'answer', True: 'yes'})
            ui.aggrid.from_pandas(pandas_df)
            ui.aggrid.from_pandas(pd.DataFrame([['Foo', 'Bar', 'Baz']], columns=['sameName', 'sameName', 'sameName_0']))
            ui.aggrid.from_pandas(pd.DataFrame([['Corge', 'Grault']],
                                  columns=pd.to_datetime(['2024-01-01', '2024-01-02'])))
        else:
            polars_df = pl.DataFrame({'name': ['Alice', 'Bob'], 'age': [18, 21], '42': 'answer'})
            ui.aggrid.from_polars(polars_df)

    screen.open('/')
    screen.should_contain('Alice')
    screen.should_contain('Bob')
    screen.should_contain('18')
    screen.should_contain('21')
    screen.should_contain('42')
    screen.should_contain('answer')
    if df_type == 'pandas':
        screen.should_contain('yes')
        screen.should_contain('Foo')
        screen.should_contain('Bar')
        screen.should_contain('Baz')
        screen.should_contain('Same Name_0')
        screen.should_not_contain('Same Name_1')
        screen.should_contain('2024-01-02')
        screen.should_not_contain('00:00:00')
        screen.should_contain('Corge')
        screen.should_contain('Grault')


def test_create_dynamically(screen: Screen):
    @ui.page('/')
    def page():
        ui.button('Create',
                  on_click=lambda: ui.aggrid({'columnDefs': [{'field': 'name'}], 'rowData': [{'name': 'Alice'}]}))

    screen.open('/')
    screen.click('Create')
    screen.should_contain('Alice')


def test_api_method_after_creation(screen: Screen):
    @ui.page('/')
    def page():
        options = {'columnDefs': [{'field': 'name'}], 'rowData': [{'name': 'Ed'}], 'rowSelection': {'mode': 'multiRow'}}
        ui.button('Create', on_click=lambda: ui.aggrid(options).run_grid_method('selectAll'))

    screen.open('/')
    screen.click('Create')
    screen.find_by_class('ag-row-selected')


def test_set_module_source(screen: Screen):
    get_aggrid: Event[[]] = Event()

    @app.get('/custom-aggrid.js')
    def custom_aggrid():
        get_aggrid.emit()
        return FileResponse(Path(inspect.getfile(ui.aggrid)).parent / 'dist' / 'index.js')

    ui.aggrid.set_module_source('/custom-aggrid.js')

    @ui.page('/')
    async def page():
        get_aggrid.subscribe(lambda: ui.notify('Load custom bundle'))

        aggrid = ui.aggrid({}, modules=['ClientSideRowModelModule', 'ColumnAutoSizeModule', 'EventApiModule'])

        await ui.context.client.connected()
        for module in ['ClipboardModule', 'ColumnAutoSizeModule', 'EventApiModule']:
            is_registered = await ui.run_javascript(f'getElement({aggrid.id}).api.isModuleRegistered("{module}")')
            ui.label(f'{module}: {is_registered}')

    screen.open('/')
    screen.should_contain('Load custom bundle')
    screen.should_contain('ClipboardModule: False')
    screen.should_contain('ColumnAutoSizeModule: True')
    screen.should_contain('EventApiModule: True')


@pytest.mark.parametrize('df_type', ['pandas', 'polars'])
def test_problematic_datatypes(screen: Screen, df_type: str):
    @ui.page('/')
    def page():
        if df_type == 'pandas':
            pandas_df = pd.DataFrame({
                'datetime_col': [datetime(2020, 1, 1)],
                'datetime_col_tz': [datetime(2020, 1, 2, tzinfo=UTC)],
                'timedelta_col': [timedelta(days=5)],
                'complex_col': [1 + 2j],
                'period_col': pd.Series([pd.Period('2021-01')]),
            })
            ui.aggrid.from_pandas(pandas_df)
        else:
            polars_df = pl.DataFrame({
                'datetime_col': [datetime(2020, 1, 1)],
                'datetime_col_tz': [datetime(2020, 1, 2, tzinfo=UTC)],
                'timedelta_col': [timedelta(days=5)],
                'binary_col': ['hällo'.encode()],
            })
            ui.aggrid.from_polars(polars_df)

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


def test_run_row_method(screen: Screen):
    @ui.page('/')
    def page():
        grid = ui.aggrid({
            'columnDefs': [{'field': 'name'}, {'field': 'age'}],
            'rowData': [{'name': 'Alice', 'age': 18}],
            ':getRowId': '(params) => params.data.name',
        })
        ui.button('Update', on_click=lambda: grid.run_row_method('Alice', 'setDataValue', 'age', 42))

    screen.open('/')
    screen.should_contain('Alice')
    screen.should_contain('18')

    screen.click('Update')
    screen.should_contain('Alice')
    screen.should_contain('42')


def test_run_row_method_with_unknown_row_id(screen: Screen):
    @ui.page('/')
    def page():
        grid = ui.aggrid({
            'columnDefs': [{'field': 'name'}, {'field': 'age'}],
            'rowData': [{'name': 'Alice', 'age': 18}],
            ':getRowId': '(params) => params.data.name',
        })
        ui.button('Update', on_click=lambda: grid.run_row_method('Bob', 'setDataValue', 'age', 42))

    screen.allowed_js_errors.append('Row \\"Bob\\" not found.')
    screen.open('/')
    screen.click('Update')
    screen.wait_for(lambda: bool(screen.caplog.records))
    screen.should_contain('18')
    screen.assert_py_logger('ERROR', 'Row "Bob" not found.')


def test_run_grid_method_xss(screen: Screen):
    @ui.page('/')
    def page():
        grid = ui.aggrid({
            'columnDefs': [{'field': 'name'}],
            'rowData': [{'name': 'Alice'}, {'name': 'Bob'}],
        })
        ui.button('XSS 1', on_click=lambda: grid.run_grid_method('console.error("X" + "SS")'))
        ui.button('XSS 2', on_click=lambda: grid.run_grid_method('x", console.error("X" + "SS"), "y'))

    screen.allowed_js_errors.append('Method "console.error("X" + "SS")" not found.')
    screen.allowed_js_errors.append('Method "x", console.error("X" + "SS"), "y" not found.')
    screen.open('/')
    screen.click('XSS 1')
    screen.click('XSS 2')
    screen.wait(1)
    assert 'XSS' not in screen.render_js_logs()
    screen.assert_py_logger('ERROR', 'Method "console.error("X" + "SS")" not found.')
    screen.assert_py_logger('ERROR', 'Method "x", console.error("X" + "SS"), "y" not found.')


def test_get_client_data(screen: Screen):
    data: list = []

    @ui.page('/')
    def page():
        grid = ui.aggrid({
            'columnDefs': [
                {'field': 'name'},
                {'field': 'age', 'sort': 'desc'},
            ],
            'rowData': [
                {'name': 'Alice', 'age': 18},
                {'name': 'Bob', 'age': 21},
                {'name': 'Carol', 'age': 42},
            ],
        })

        async def get_data():
            data[:] = await grid.get_client_data()
        ui.button('Get Data', on_click=get_data)

        async def get_sorted_data():
            data[:] = await grid.get_client_data(method='filtered_sorted')
        ui.button('Get Sorted Data', on_click=get_sorted_data)

    screen.open('/')
    screen.click('Get Data')
    screen.wait_for(lambda: data == [
        {'name': 'Alice', 'age': 18}, {'name': 'Bob', 'age': 21}, {'name': 'Carol', 'age': 42},
    ])

    screen.click('Get Sorted Data')
    screen.wait_for(lambda: data == [
        {'name': 'Carol', 'age': 42}, {'name': 'Bob', 'age': 21}, {'name': 'Alice', 'age': 18},
    ])


def test_dark_mode(screen: Screen):
    @ui.page('/')
    def page():
        dark = ui.dark_mode()
        ui.aggrid({'columnDefs': [{'field': 'name'}], 'rowData': [{'name': 'Alice'}]})
        ui.button('Dark', on_click=dark.enable)

    screen.open('/')
    light_color = screen.find('Alice').value_of_css_property('color')
    screen.click('Dark')
    screen.wait_for(lambda: screen.find('Alice').value_of_css_property('color') != light_color)


def test_version_matches_js(screen: Screen):
    @ui.page('/')
    async def page():
        ui.label(await ui.run_javascript('return (await import("nicegui-aggrid")).AllCommunityModule.version'))

    screen.open('/')
    screen.should_contain(ui.aggrid.VERSION)


@pytest.mark.parametrize('index,expected,unexpected', [
    (pd.Index([100, 200], name='id'), ['Id', '100', '200'], []),
    (pd.RangeIndex(start=100, stop=102, name='index'), ['Index', '100', '101'], []),
    (pd.Index(['x', 'y']), ['Index', 'x', 'y'], []),
    (pd.MultiIndex.from_tuples([('A', 1), ('B', 2)], names=['char', 'num']), ['Char', 'Num', 'A', 'B', '1', '2'], []),
    (pd.RangeIndex(start=0, stop=2), [], ['Index']),
    (pd.Index([1, 2], name='value'), [], ['Index']),
])
def test_pandas_with_index(screen: Screen, index: Any, expected: list[str], unexpected: list[str]):
    @ui.page('/')
    def page():
        df = pd.DataFrame({'value': [42, 43]}, index=index)
        ui.aggrid.from_pandas(df)

    screen.open('/')
    screen.should_contain('Value')
    screen.should_contain('42')
    screen.should_contain('43')
    for item in expected:
        screen.should_contain(item)
    for item in unexpected:
        screen.should_not_contain(item)


@pytest.mark.parametrize('source', ['pandas', 'polars', 'setGridOption', 'updateGridOptions', 'applyTransaction', 'setData'])
def test_colon_column_is_not_evaluated(screen: Screen, source: str):
    row = {':x': 'document.title = 6 * 7'}

    @ui.page('/')
    def page():
        if source == 'pandas':
            ui.aggrid.from_pandas(pd.DataFrame([row]))
        elif source == 'polars':
            ui.aggrid.from_polars(pl.DataFrame([row]))
        else:
            grid = ui.aggrid({'columnDefs': [{'field': ':x'}], 'rowData': [{':x': 'initial'}]})
            if source == 'setGridOption':
                ui.button('Load', on_click=lambda: grid.run_grid_method('setGridOption', 'rowData', [row]))
            elif source == 'updateGridOptions':
                ui.button('Load', on_click=lambda: grid.run_grid_method('updateGridOptions', {'rowData': [row]}))
            elif source == 'applyTransaction':
                ui.button('Load', on_click=lambda: grid.run_grid_method('applyTransaction', {'add': [row]}))
            else:
                ui.button('Load', on_click=lambda: grid.run_row_method('0', 'setData', row))

    screen.open('/')
    if source not in {'pandas', 'polars'}:
        screen.should_contain('initial')
        screen.click('Load')
    screen.should_contain('document.title = 6 * 7')
    assert screen.selenium.title != '42'


@pytest.mark.parametrize('args,theme_expected', [
    ({}, 'balham'),
    ({'theme': 'material'}, 'material'),
])
async def test_theme_argument_overrides_options(user: User, args: dict, theme_expected: str):
    @ui.page('/')
    def page():
        grid = ui.aggrid({'theme': 'balham', 'columnDefs': [], 'rowData': []}, **args)
        assert grid.theme == theme_expected

    await user.open('/')


@pytest.mark.parametrize('args,auto_size_strategy_expected', [
    ({'options': {'columnDefs': [{'field': 'a'}]}}, True),
    ({'options': {'columnDefs': [{'field': 'a'}], 'defaultColDef': {'flex': 1}}}, False),
    ({'options': {'columnDefs': [{'field': 'a', 'flex': 0}]}}, True),
    ({'options': {'columnDefs': [{'field': 'a', ':flex': '1'}]}}, False),
    ({'options': {'columnDefs': [{'field': 'a'}]}, 'auto_size_columns': False}, False),
    ({'options': {'defaultColDef': {'flex': 1}}, 'auto_size_columns': True}, True),
])
async def test_auto_size_columns_vs_flex(user: User, args: dict[str, Any], auto_size_strategy_expected: bool):
    @ui.page('/')
    def page():
        grid = ui.aggrid(**args)
        assert ('autoSizeStrategy' in grid.options) == auto_size_strategy_expected

    await user.open('/')
