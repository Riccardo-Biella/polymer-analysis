"""Result types of the DSC analysis steps.

- ``DSCResult``: the cycles of one DSC run (``dsc.import``). Each cycle is one ``DSCData``
  (one step of the method, for example heat, cool, heat).

``dsc.tg`` and ``dsc.enthalpy`` give a ``ScalarResult`` (named numbers and arrays for the plots).
"""

from __future__ import annotations

from dataclasses import dataclass, field

from poly_package.api import Result

from .data import DSCData


@dataclass(repr=False)
class DSCResult(Result):
    """The cycles of one DSC run. The average is cycle by cycle (all members need the same cycles)."""

    cycles: list[DSCData] = field(default_factory=list)

    def pack(self):
        arrays, scalars = super().pack()
        scalars["n_cycles"] = len(self.cycles)
        return arrays, scalars
