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
