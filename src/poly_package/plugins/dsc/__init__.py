"""DSC (differential scanning calorimetry). Importing this package registers its parts.

- ``data.DSCData``: the heat flow H(T) of one cycle, with dH/dT and the time.
- ``readers``: the TA Instruments reader (one curve set for each ``[step]`` block).
- ``dsc.import``: the cycles of one run, cleaned, with dH/dT (``DSCResult``).
- ``dsc.tg``: the glass transition of one cycle, by the tangent method (``ScalarResult``).
- ``dsc.enthalpy``: the enthalpy of one peak, by integration (``ScalarResult``).
- ``plots``: ``plot_dsc``, ``plot_tg``, ``plot_enthalpy``. Import them as
  ``from poly_package.plugins.dsc import plots as dp``.

The average step ``dsc.average`` comes from the core: ``proj.average("dsc.tg")``.
"""

from . import analyses, import_steps, readers  # noqa: F401
from .data import DSCData  # noqa: F401
from .result_types import DSCResult  # noqa: F401
