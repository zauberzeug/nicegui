from collections.abc import Generator

import pytest
from pyecharts import options
from pyecharts.charts import Bar
from pyecharts.commons import utils

from nicegui import app, ui
from nicegui.testing import Screen


@pytest.fixture
def test_route() -> Generator[str, None, None]:
    TEST_ROUTE = '/theme.json'
    yield TEST_ROUTE
    app.remove_route(TEST_ROUTE)


def test_create_dynamically(screen: Screen):
    @ui.page('/')
    def page():
        def create():
            ui.echart({
                'xAxis': {'type': 'value'},
                'yAxis': {'type': 'category', 'data': ['A', 'B', 'C']},
                'series': [{'type': 'line', 'data': [0.1, 0.2, 0.3]}],
            })
        ui.button('Create', on_click=create)

    screen.open('/')
    screen.click('Create')
    assert screen.find_by_tag('canvas') is not None



def test_update(screen: Screen):
    @ui.page('/')
    def page():
        def update():
            chart.options['xAxis'] = {'type': 'value'}
            chart.options['yAxis'] = {'type': 'category', 'data': ['A', 'B', 'C']}
            chart.options['series'] = [{'type': 'line', 'data': [0.1, 0.2, 0.3]}]
        chart = ui.echart({})
        ui.button('Update', on_click=update)

    screen.open('/')
    assert not screen.find_all_by_tag('canvas')

    screen.click('Update')
    assert screen.find_by_tag('canvas') is not None



EVIL = {':x': 'document.title = 6 * 7'}
AXES = {'xAxis': {'type': 'category'}, 'yAxis': {}}


@pytest.mark.parametrize('options', [
    {**AXES, 'dataset': {'source': [EVIL]}, 'series': [{'type': 'bar'}]},
    {**AXES, 'series': [{'type': 'bar', 'data': [{'value': 1, **EVIL}]}]},
    {**AXES, 'xAxis': {'type': 'category', 'data': [{'value': 'A', **EVIL}]}, 'series': [{'type': 'bar', 'data': [1]}]},
    {**AXES, 'series': [{'type': 'line', 'data': [1, 2], 'markPoint': {'data': [{'type': 'max', **EVIL}]}}]},
    {'series': [{'type': 'graph', 'layout': 'circular', 'nodes': [{'name': 'a', **EVIL}, {'name': 'b'}],
                 'links': [{'source': 'a', 'target': 'b'}]}]},
    {'series': [{'type': 'graph', 'layout': 'circular', 'nodes': [{'name': 'a'}, {'name': 'b'}],
                 'links': [{'source': 'a', 'target': 'b', **EVIL}]}]},
    {'series': [{'type': 'graph', 'layout': 'circular', 'nodes': [{'name': 'a', 'category': 0}],
                 'categories': [{'name': 'A', **EVIL}]}]},
    {'radar': {'indicator': [{'name': 'A', 'max': 1, **EVIL}, {'name': 'B', 'max': 1}, {'name': 'C', 'max': 1}]},
     'series': [{'type': 'radar', 'data': [{'value': [1, 1, 1]}]}]},
    {**AXES, 'legend': {'selected': EVIL}, 'series': [{'type': 'bar', 'data': [1]}]},
    {'series': [{'type': 'pie', 'selectedMap': EVIL, 'data': [{'name': 'a', 'value': 1}]}]},
], ids=['dataset.source', 'series.data', 'xAxis.data', 'markPoint.data', 'graph.nodes', 'graph.links',
        'graph.categories', 'radar.indicator', 'legend.selected', 'pie.selectedMap'])
@pytest.mark.parametrize('via_update', [False, True], ids=['create', 'update'])
def test_colon_key_in_data_is_not_evaluated(screen: Screen, options: dict, via_update: bool):
    @ui.page('/')
    def page():
        chart = ui.echart({} if via_update else options)
        ui.button('Update', on_click=lambda: chart.options.update(options))

    screen.open('/')
    if via_update:
        screen.click('Update')
    assert screen.find_by_tag('canvas') is not None

    assert screen.selenium.title != '42'


def test_nested_card(screen: Screen):
    @ui.page('/')
    def page():
        with ui.card().style('height: 200px; width: 600px'):
            ui.echart({
                'xAxis': {'type': 'value'},
                'yAxis': {'type': 'category', 'data': ['A', 'B', 'C']},
                'series': [{'type': 'line', 'data': [0.1, 0.2, 0.3]}],
            })

    screen.open('/')
    canvas = screen.find_by_tag('canvas')
    assert canvas.rect['height'] == 168
    assert canvas.rect['width'] == 568


def test_nested_expansion(screen: Screen):
    @ui.page('/')
    def page():
        with ui.expansion() as expansion:
            with ui.card().style('height: 200px; width: 600px'):
                ui.echart({
                    'xAxis': {'type': 'value'},
                    'yAxis': {'type': 'category', 'data': ['A', 'B', 'C']},
                    'series': [{'type': 'line', 'data': [0.1, 0.2, 0.3]}],
                    'animationDuration': 100,
                })
        ui.button('Open', on_click=expansion.open)

    screen.open('/')
    screen.click('Open')
    screen.wait(0.5)
    canvas = screen.find_by_tag('canvas')
    assert canvas.rect['height'] == 168
    assert canvas.rect['width'] == 568


def test_run_method(screen: Screen):
    @ui.page('/')
    def page():
        echart = ui.echart({
            'xAxis': {'type': 'value'},
            'yAxis': {'type': 'category', 'data': ['A', 'B', 'C']},
            'series': [{'type': 'line', 'data': [0.1, 0.2, 0.3]}],
        }).style('width: 600px')

        async def get_width():
            ui.label(f'Width: {await echart.run_chart_method("getWidth")}px')
        ui.button('Get Width', on_click=get_width)

    screen.open('/')
    screen.click('Get Width')
    screen.should_contain('Width: 600px')


def test_create_from_pyecharts(screen: Screen):
    X_AXIS_FORMATTER = r'(val, idx) => `x for ${val}`'
    Y_AXIS_FORMATTER = r'(val, idx) => `${val} kg`'

    @ui.page('/')
    def page():
        ui.echart.from_pyecharts(
            Bar()
            .add_xaxis(['A', 'B', 'C'])
            .add_yaxis('series A', [0.1, 0.2, 0.3],)
            .set_global_opts(
                xaxis_opts=options.AxisOpts(axislabel_opts={':formatter': X_AXIS_FORMATTER}),
                yaxis_opts=options.AxisOpts(axislabel_opts={'formatter': utils.JsCode(Y_AXIS_FORMATTER)}),
            )
        ).props('renderer=svg')

    screen.open('/')
    screen.should_contain('x for A')
    screen.should_contain('x for B')
    screen.should_contain('x for C')
    screen.should_contain('0.1 kg')
    screen.should_contain('0.2 kg')
    screen.should_contain('0.3 kg')


def test_chart_events(screen: Screen):
    @ui.page('/')
    def page():
        ui.echart({
            'xAxis': {'type': 'category'},
            'yAxis': {'type': 'value'},
            'series': [{'type': 'line', 'data': [1, 2, 3]}],
        }).on('chart:rendered', lambda: ui.label('Chart rendered.'))

    screen.open('/')
    screen.should_contain('Chart rendered.')


def test_theme_dictionary(screen: Screen):
    @ui.page('/')
    def page():
        ui.echart({
            'xAxis': {'type': 'category'},
            'yAxis': {'type': 'value'},
            'series': [{'type': 'line', 'data': [1, 2, 3]}],
        }, theme={'backgroundColor': 'rgba(254,248,239,1)'}, renderer='svg')

    screen.open('/')
    assert screen.find_by_tag('rect').value_of_css_property('fill') == 'rgb(254, 248, 239)'


def test_theme_url(screen: Screen, test_route: str):  # pylint: disable=redefined-outer-name
    @app.get(test_route)
    def theme():
        return {'backgroundColor': 'rgba(254,248,239,1)'}

    @ui.page('/')
    def page():
        ui.echart({
            'xAxis': {'type': 'category'},
            'yAxis': {'type': 'value'},
            'series': [{'type': 'line', 'data': [1, 2, 3]}],
        }, theme=test_route, renderer='svg')

    screen.open('/')
    assert screen.find_by_tag('rect').value_of_css_property('fill') == 'rgb(254, 248, 239)'


def test_click(screen: Screen):
    events = []

    @ui.page('/')
    def page():
        ui.echart({
            'legend': {
                'triggerEvent': True,
            },
            'radar': {
                'triggerEvent': True,
                'indicator': [{'name': name, 'max': 100} for name in ['A', 'B', 'C']],
            },
            'series': [{
                'type': 'radar',
                'data': [{'name': 'Test', 'value': [77.0, 50.0, 90.0]}],
                'animation': False,
            }],
        }, on_point_click=lambda e: events.append(('point', e)), on_click=lambda e: events.append(('component', e))) \
            .style('width: 200px; height: 200px')

    screen.open('/')
    echart = screen.find_by_tag('canvas')
    for x, y in [(20, 20), (0, 70), (60, 30)]:
        screen.click_at_position(echart, x, y)
    screen.wait_for(lambda: len(events) == 4)
    screen.wait(0.1)
    assert [(source, event.component_type, event.name) for source, event in events] == [
        ('point', 'series', 'Test'),
        ('component', 'series', 'Test'),
        ('component', 'legend', None),
        ('component', 'radar', 'C'),
    ]


def test_3d_chart(screen: Screen):
    @ui.page('/')
    def page():
        ui.echart({
            'xAxis3D': {},
            'yAxis3D': {},
            'zAxis3D': {},
            'grid3D': {},
            'series': [{'type': 'scatter3D', 'data': [[1, 2, 3], [4, 5, 6]]}],
        })

    screen.open('/')
    assert screen.find_by_tag('canvas') is not None

    # echarts-gl draws via WebGL, so a GL context proves the lazily imported bundle initialized
    screen.wait_for(lambda: screen.selenium.execute_script(
        'const c = document.querySelector("canvas");'
        'return !!(c && (c.getContext("webgl") || c.getContext("webgl2")));'
    ))
