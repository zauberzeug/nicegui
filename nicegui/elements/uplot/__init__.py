from typing import TYPE_CHECKING

from ...dependencies import setup_esm_package

__getattr__, __dir__ = setup_esm_package(__file__, __name__, 'nicegui-uplot', {'UPlot': '.uplot'})
__all__ = ['UPlot']

if TYPE_CHECKING:
    from .uplot import UPlot
