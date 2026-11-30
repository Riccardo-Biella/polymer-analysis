"""Plots. The plot functions read results and return a ``Figure``. They do not calculate.

This module contains the parts that all techniques use: styles, the selection of results
(``collect``), generic plots of curve sets and fits (``plot_curves``, ``plot_model_fit``),
sweeps against a property, drawing helpers, and ``save_fig``. The plot functions of one technique
are in its plugin, for example ``poly_package.plugins.rheology.plots``.

Typical use::

    from poly_package import plotting as pl
    from poly_package.plugins.rheology import plots as rp
    pl.use_style("paper")
    mc = proj.collect("rheology.import_mc", figure="LP2R_params_Mw_sweep")
    crs = proj.collect("rheology.crs", figure="LP2R_params_Mw_sweep")
    fig = rp.plot_mc_crs(mc, crs)
    proj.save_fig(fig, "fig3_Mw_sweep")
"""

from .curves import axis_label, component_labels, draw_model_fit, plot_curves, plot_model_fit
from .draw import draw_band, finish_figure, iter_series, log_axes, make_axes, ylim_to_data
from .save import add_sources, safe_name, save_fig, sources_of
from .select import PlotItem, collect, figure_set
from .style import MARKERS, PALETTE, color, figsize, shades, style, use_style
from .sweeps import plot_sweep

__all__ = [
    "plot_curves", "plot_model_fit", "plot_sweep",
    "save_fig", "add_sources", "sources_of", "safe_name",
    "collect", "figure_set", "PlotItem",
    "use_style", "style", "figsize", "shades", "color", "PALETTE", "MARKERS",
    "iter_series", "draw_band", "make_axes", "log_axes", "ylim_to_data", "finish_figure",
    "draw_model_fit", "component_labels", "axis_label",
]
