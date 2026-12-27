import math
from collections.abc import Callable
from contextlib import suppress
from typing import TYPE_CHECKING, Any, Literal, Self

from .pyplot import Pyplot

if TYPE_CHECKING:
    from matplotlib.axis import Axis

with suppress(ImportError):
    import numpy as np


class LinePlot(Pyplot):

    def __init__(self, *,
                 n: int = 1,
                 limit: int = 100,
                 update_every: int = 1,
                 close: bool = True,
                 **kwargs: Any,
                 ) -> None:
        r"""Line Plot

        Create a line plot using pyplot.
        The ``push`` method provides live updating when utilized in combination with ``ui.timer``.

        :param n: number of lines
        :param limit: maximum number of datapoints per line (new points will displace the oldest)
        :param update_every: update plot only after pushing new data multiple times to save CPU and bandwidth
        :param close: whether the figure should be closed after exiting the context; set to ``False`` if you want to update it later (default: ``True``)
        :param \*\*kwargs: arguments like ``figsize`` which should be passed to `pyplot.figure <https://matplotlib.org/stable/api/_as_gen/matplotlib.pyplot.figure.html>`_
        """
        super().__init__(close=close, **kwargs)

        self.x: list[float] = []
        self.Y: list[list[float]] = [[] for _ in range(n)]
        self.lines = [self.fig.gca().plot([], [])[0] for _ in range(n)]
        self.slice = slice(0 if limit is None else -limit, None)
        self.update_every = update_every
        self.push_counter = 0

    def with_legend(self, titles: list[str], **kwargs: Any):
        r"""Add a legend to the plot.

        :param titles: list of titles for the lines
        :param \*\*kwargs: additional arguments which should be passed to `pyplot.legend <https://matplotlib.org/stable/api/_as_gen/matplotlib.pyplot.legend.html>`_
        """
        self.fig.gca().legend(titles, **kwargs)
        self._convert_to_html()
        return self

    def push(self,
             x: list[float],
             Y: list[list[float]],
             *,
             x_limits: Literal['auto'] | tuple[float, float] | None = 'auto',
             y_limits: Literal['auto'] | tuple[float, float] | None = 'auto',
             ) -> None:
        """Push new data to the plot.

        :param x: list of x values
        :param Y: list of lists of y values (one list per line)
        :param x_limits: new x limits (tuple of floats, or "auto" to fit the data points, or ``None`` to leave unchanged, *added in version 2.10.0*)
        :param y_limits: new y limits (tuple of floats, or "auto" to fit the data points, or ``None`` to leave unchanged, *added in version 2.10.0*)
        """
        self.push_counter += 1

        self.x = [*self.x, *x][self.slice]
        for i in range(len(self.lines)):
            self.Y[i] = [*self.Y[i], *Y[i]][self.slice]

        if self.push_counter % self.update_every != 0:
            return

        for i, line in enumerate(self.lines):
            line.set_xdata(self.x)
            line.set_ydata(self.Y[i])

        if isinstance(x_limits, tuple):
            self.fig.gca().set_xlim(*x_limits)
        elif x_limits == 'auto' and self.lines:
            x_values = _remove_gaps(self.lines[0].get_xdata(orig=False))
            min_x = x_values.min(initial=np.inf)
            max_x = x_values.max(initial=-np.inf)
            if min_x < max_x:
                pad_x = 0.01 * (max_x - min_x)
                self.fig.gca().set_xlim(min_x - pad_x, max_x + pad_x)
            elif min_x == max_x:
                self._include_constant(self.fig.gca().xaxis, min_x, self.fig.gca().set_xlim)

        if isinstance(y_limits, tuple):
            self.fig.gca().set_ylim(*y_limits)
        elif y_limits == 'auto':
            y_values = _remove_gaps(np.concatenate([line.get_ydata(orig=False) for line in self.lines] or [[]]))
            min_y = y_values.min(initial=np.inf)
            max_y = y_values.max(initial=-np.inf)
            if min_y < max_y:
                pad_y = 0.01 * (max_y - min_y)
                self.fig.gca().set_ylim(min_y - pad_y, max_y + pad_y)
            elif min_y == max_y:
                self._include_constant(self.fig.gca().yaxis, min_y, self.fig.gca().set_ylim)

        self._convert_to_html()

    def clear(self) -> Self:
        """Clear the line plot."""
        super().clear()
        self.x.clear()
        for y in self.Y:
            y.clear()
        for line in self.lines:
            line.set_data([], [])
        self._convert_to_html()
        return self

    @staticmethod
    def _include_constant(axis: 'Axis', value: Any, set_limits: Callable[..., Any]) -> None:
        """Keep a constant coordinate visible without asking Matplotlib for identical limits."""
        if value is None:
            return
        axis.update_units([value])  # e.g. convert datetime coordinates to the current axis units
        value = axis.convert_units(value)
        if not math.isfinite(value):
            return
        if min(axis.get_view_interval()) <= value <= max(axis.get_view_interval()):
            return  # keep an existing range that already displays the data
        scale = axis.get_scale()
        if (scale == 'log' and value <= 0) or (scale == 'logit' and not 0 < value < 1):
            return  # these coordinates cannot be displayed on the current scale
        if scale == 'logit':
            # LogitLocator's range for equal inputs can exclude a value close to 1.
            padding = 0.05 * min(value, 1 - value)
            lower = max(math.nextafter(0.0, 1.0), math.nextafter(value - padding, 0.0))
            upper = min(math.nextafter(1.0, 0.0), math.nextafter(value + padding, 1.0))
            set_limits(lower, upper)
        else:
            set_limits(*axis.get_major_locator().nonsingular(value, value))


def _remove_gaps(values: Any) -> 'np.ndarray':
    """Remove NaN and infinity, which Matplotlib draws as gaps (it converts ``None`` and NaT to NaN)."""
    array = np.asarray(values)
    return array[np.isfinite(array)]
