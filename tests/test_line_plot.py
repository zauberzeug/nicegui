from typing import Literal

import numpy as np
import pytest

from nicegui import ui
from nicegui.testing import User


async def test_push_empty_data_is_noop(user: User) -> None:
    @ui.page('/')
    def page():
        plot = ui.line_plot(n=1)
        plot.push([], [[]])
        plot.push([1], [[]])
        ui.label('rendered')

    await user.open('/')
    await user.should_see('rendered')


@pytest.mark.parametrize('gap', [None, float('nan'), float('inf')])
async def test_push_gaps(user: User, gap: float) -> None:
    @ui.page('/')
    def page():
        plot = ui.line_plot()
        plot.push([gap], [[gap]])
        plot.push([gap, 1, 2, 3], [[gap, 1, 3, 2]])

    await user.open('/')
    axes = user.find(ui.line_plot).elements.pop().fig.gca()
    assert axes.get_xlim() == pytest.approx((0.98, 3.02))
    assert axes.get_ylim() == pytest.approx((0.98, 3.02))


@pytest.mark.parametrize('axis', ['x', 'y'])
@pytest.mark.parametrize('rollover', [False, True])
async def test_automatic_limits_include_constant_data(user: User, axis: Literal['x', 'y'], rollover: bool) -> None:
    @ui.page('/')
    def page():
        plot = ui.line_plot(n=1, limit=2)
        if rollover:
            plot.push([10, 11], [[5, 6]])
        if axis == 'x':
            plot.push([-25, -25], [[70, 71]])
        else:
            plot.push([12, 13], [[90, 90]])

    await user.open('/')
    plot = user.find(ui.line_plot).elements.pop()
    axes = plot.fig.gca()
    if axis == 'x':
        assert axes.get_xlim()[0] < -25 < axes.get_xlim()[1]
        assert axes.get_ylim()[0] < 70 and axes.get_ylim()[1] > 71
    else:
        assert axes.get_xlim()[0] < 12 and axes.get_xlim()[1] > 13
        assert axes.get_ylim()[0] < 90 < axes.get_ylim()[1]


async def test_constant_data_preserves_limits_when_already_visible(user: User) -> None:
    @ui.page('/')
    def page():
        line_plot = ui.line_plot(n=1, limit=2)
        line_plot.push([4, 4], [[8, 8]], x_limits=(0, 10), y_limits=(0, 10))
        ui.button('Visible', on_click=lambda: line_plot.push([6, 6], [[7, 7]]))
        ui.button('Keep limits', on_click=lambda: line_plot.push([30, 30], [[40, 40]], x_limits=None, y_limits=None))

    await user.open('/')
    plot = user.find(ui.line_plot).elements.pop()
    axes = plot.fig.gca()
    user.find('Visible').click()
    np.testing.assert_array_equal(axes.lines[0].get_xdata(), [6, 6])
    assert axes.get_xlim() == (0, 10)
    assert axes.get_ylim() == (0, 10)
    user.find('Keep limits').click()
    np.testing.assert_array_equal(axes.lines[0].get_xdata(), [30, 30])
    assert axes.get_xlim() == (0, 10)
    assert axes.get_ylim() == (0, 10)


@pytest.mark.parametrize('axis', ['x', 'y'])
async def test_constant_logit_data_near_one_is_visible(user: User, axis: Literal['x', 'y']) -> None:
    @ui.page('/')
    def page():
        plot = ui.line_plot(n=1, limit=2)
        axes = plot.fig.gca()
        if axis == 'x':
            axes.set_xscale('logit')
            plot.push([0.45, 0.55], [[5, 6]], x_limits=(0.4, 0.6))
            plot.push([0.98, 0.98], [[5, 6]])
        else:
            axes.set_yscale('logit')
            plot.push([5, 6], [[0.45, 0.55]], y_limits=(0.4, 0.6))
            plot.push([5, 6], [[0.98, 0.98]])

    await user.open('/')
    axes = user.find(ui.line_plot).elements.pop().fig.gca()
    lower, upper = axes.get_xlim() if axis == 'x' else axes.get_ylim()
    assert 0 < lower < 0.98 < upper < 1
