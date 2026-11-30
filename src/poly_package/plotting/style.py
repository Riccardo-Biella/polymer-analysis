"""Plot styles, figure sizes and colors.

- ``use_style("paper")``: sizes for print at the real column width.
- ``use_style("notebook")``: larger text for the screen.
- ``figsize("single" | "double", aspect)``: width of one or two journal columns.
- ``PALETTE`` and ``shades(color, n)``: one color for each material and darker shades for its runs.
"""

from __future__ import annotations

from contextlib import contextmanager
from importlib import resources

import matplotlib as mpl
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.colors import to_hex, to_rgb

STYLES = ("paper", "notebook")

#: Column widths in inches (85 mm and 178 mm, typical for two-column journals).
WIDTHS = {"single": 3.35, "double": 7.0}

#: One color for each material. The same colors as the legacy plots (tab10).
PALETTE = ["#1f77b4", "#ff7f0e", "#2ca02c", "#d62728", "#9467bd",
           "#8c564b", "#e377c2", "#7f7f7f", "#bcbd22", "#17becf"]

MARKERS = ["o", "s", "^", "v", "D", "p", "*", "h", "<", ">"]


def style_path(name: str) -> str:
    """Return the path of the style file ``name``."""
    if name not in STYLES:
        raise ValueError(f"Unknown style '{name}'. Known styles: {', '.join(STYLES)}")
    return str(resources.files("poly_package.plotting") / f"{name}.mplstyle")


def use_style(name: str = "paper") -> None:
    """Apply a style to all figures that you make after this call."""
    plt.style.use(style_path(name))


@contextmanager
def style(name: str = "paper"):
    """Apply a style only inside a ``with`` block."""
    with plt.style.context(style_path(name)):
        yield


def figsize(width: str | float = "double", aspect: float = 0.6) -> tuple[float, float]:
    """Return (width, height) in inches. ``aspect`` is height / width."""
    w = WIDTHS[width] if isinstance(width, str) else float(width)
    return (w, w * aspect)


def color(i: int) -> str:
    """Return the palette color number ``i`` (the palette repeats)."""
    return PALETTE[i % len(PALETTE)]


def shades(base: str, n: int, step: float = 0.15) -> list[str]:
    """Return ``n`` shades of ``base``. Each shade is darker than the one before."""
    rgb = np.array(to_rgb(base))
    return [to_hex(np.clip(rgb * (1 - i * step), 0, 1)) for i in range(n)]


def current_style() -> str:
    """Return a short description of the active font size (for the figure record)."""
    return f"font.size={mpl.rcParams['font.size']}"
