import numpy as np
import plotly.graph_objects as go

from nicegui import ui
from nicegui.testing import Screen


def test_plotly(screen: Screen):
    @ui.page('/')
    def page():
        fig = go.Figure(go.Scatter(x=[1, 2, 3], y=[1, 2, 3], name='Trace 1'))
        fig.update_layout(title='Test Figure')
        plot = ui.plotly(fig)
        ui.button('Add trace', on_click=lambda: (
            # test NumPy array support for value arrays
            fig.add_trace(go.Scatter(x=np.array([0, 1, 2]), y=np.array([2, 1, 0]), name='Trace 2')),
            plot.update(),  # type: ignore[func-returns-value]
        ))

    screen.open('/')
    screen.should_contain('Test Figure')

    screen.click('Add trace')
    screen.should_contain('Trace 1')
    screen.should_contain('Trace 2')


def test_replace_plotly(screen: Screen):
    @ui.page('/')
    def page():
        with ui.row() as container:
            ui.plotly(go.Figure(go.Scatter(x=[1], y=[1], text=['A'], mode='text')))

        def replace():
            with container.clear():
                ui.plotly(go.Figure(go.Scatter(x=[1], y=[1], text=['B'], mode='text')))
        ui.button('Replace', on_click=replace)

    screen.open('/')
    assert screen.find_by_tag('text').text == 'A'

    screen.click('Replace')
    screen.wait_for(lambda: screen.find_by_tag('text').text == 'B')


def test_removed_plots_do_not_affect_others(screen: Screen):
    figure = {'data': [{'type': 'scattergl', 'x': [1, 2], 'y': [1, 2]}]}

    @ui.page('/')
    def page():
        ui.plotly(figure).on('plotly_webglcontextlost', lambda: ui.label('Context lost'), [])
        container = ui.row()

        def replace():
            with container.clear():
                for _ in range(3):
                    ui.plotly(figure)
        ui.button('Replace', on_click=replace)

    screen.open('/')
    for _ in range(5):  # each plot uses two WebGL contexts and Chrome drops the oldest one if there are more than 16
        screen.click('Replace')
    screen.should_not_contain('Context lost', duration=1)


def test_create_dynamically(screen: Screen):
    @ui.page('/')
    def page():
        ui.button('Create', on_click=lambda: ui.plotly(go.Figure(go.Scatter(x=[], y=[]))))

    screen.open('/')
    screen.click('Create')
    screen.find_by_tag('svg')


def test_run_plot_method(screen: Screen):
    @ui.page('/')
    def page():
        plot = ui.plotly({'data': [{'type': 'scatter', 'mode': 'text', 'x': [1], 'y': [1], 'text': ['Alpha']}]})
        button = ui.button('Extend')
        button.on_click(lambda: plot.run_plot_method('extendTraces', {'x': [[2]], 'y': [[2]], 'text': [['Beta']]}, [0]))

    screen.open('/')
    screen.should_contain('Alpha')
    screen.should_not_contain('Beta')

    screen.click('Extend')
    screen.should_contain('Beta')
    screen.should_contain('Alpha')


def test_run_plot_method_awaited(screen: Screen):
    @ui.page('/')
    def page():
        plot = ui.plotly(go.Figure(go.Scatter(x=[1, 2, 3], y=[1, 2, 3])))

        async def extend():
            # functions like extendTraces resolve to the graph element; awaiting must not time out
            result = await plot.run_plot_method('extendTraces', {'y': [[4]]}, [0])
            ui.label(f'result: {result!r}')
        ui.button('Extend', on_click=extend)

    screen.open('/')
    screen.click('Extend')
    screen.should_contain('result: None')
