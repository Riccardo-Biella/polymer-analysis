"""Parameter resolution.

The runner collects the parameter values of a step from these sources.
A later source replaces an earlier source:

1. ``default``: the default value in the step function.
2. ``project.yaml``: a value in the technique block of ``project.yaml``.
3. ``set:<name>``: a saved parameter set in ``project.yaml``.
4. ``notebook``: a keyword argument of ``proj.run``.
5. ``sheet``: a column ``<action>.<param>`` in the measurements sheet.
6. ``override``: ``overrides={id: {...}}`` in ``proj.run``.

Each value keeps its source. The record shows the source.
The fingerprint uses only the values.

Material properties are not parameters. They are inputs (``MaterialProperty``).
Values that a step calculates from its inputs (for example the start values of a fit) are
not parameter sources. The step calculates them and puts them into its result.
Records made before this change can also contain the sources ``estimated (...)`` and
``material:<property>``.
"""

from __future__ import annotations

import difflib
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

from .analysis_steps import REQUIRED, AnalysisStep
from .errors import StepError


@dataclass
class Param:
    """One resolved parameter: its value and its source."""

    value: Any
    source: str

    def to_dict(self) -> dict[str, Any]:
        return {"value": self.value, "from": self.source}


def normalize(value: Any) -> Any:
    """Change a value into plain Python types (for YAML and for the fingerprint)."""
    if isinstance(value, np.ndarray):
        return [normalize(v) for v in value.tolist()]
    if isinstance(value, (list, tuple)):
        return [normalize(v) for v in value]
    if isinstance(value, dict):
        return {str(k): normalize(v) for k, v in value.items()}
    if isinstance(value, np.generic):
        return value.item()
    if isinstance(value, Path):
        return str(value)
    return value


def check_names(spec: AnalysisStep, values: dict[str, Any], source: str, *, id: str | None = None):
    """Make sure that all names in ``values`` are parameters of ``spec``."""
    for name in values:
        if name not in spec.params:
            near = difflib.get_close_matches(name, spec.params.keys(), n=1)
            hint = (f"Did you mean '{near[0]}'?" if near else
                    f"Parameters of {spec.name}: {', '.join(spec.params) or 'none'}")
            raise StepError(f"Unknown parameter '{name}' for step {spec.name} (from {source})",
                            id=id, hint=hint)


def is_number_param(spec: AnalysisStep, name: str) -> bool:
    """True if the code default of a parameter is a number (int or float, not bool)."""
    d = spec.params.get(name)
    return isinstance(d, (int, float)) and not isinstance(d, bool)


def check_type(spec: AnalysisStep, name: str, value: Any, source: str, *,
               id: str | None = None):
    """Raise ``StepError`` if a number parameter has a text value."""
    if is_number_param(spec, name) and isinstance(value, str):
        where = (f"Correct the column '{spec.action}.{name}' in the measurements sheet"
                 if source == "sheet" else f"Correct the value (from {source})")
        raise StepError(f"Parameter '{name}' of {spec.name} must be a number, not '{value}'",
                        id=id, hint=where)


def resolve(spec: AnalysisStep, layers: list[tuple[str, dict[str, Any]]], *,
            id: str | None = None) -> dict[str, Param]:
    """Resolve the parameters of ``spec``.

    ``layers`` is a list of (source, values) in the order of the module docstring,
    without the defaults. The function adds the defaults first.
    The values of the source ``project.yaml`` can contain keys of other steps; the
    function ignores keys that are not parameters of ``spec`` for that source only.
    """
    out: dict[str, Param] = {}
    for name, default in spec.params.items():
        if default is not REQUIRED:
            out[name] = Param(normalize(default), "default")
    for source, values in layers:
        if not values:
            continue
        if source == "project.yaml":
            values = {k: v for k, v in values.items() if k in spec.params}
        else:
            check_names(spec, values, source, id=id)
        for name, value in values.items():
            out[name] = Param(normalize(value), source)
    for name, p in out.items():
        check_type(spec, name, p.value, p.source, id=id)
    missing = [n for n, d in spec.params.items() if d is REQUIRED and n not in out]
    if missing:
        raise StepError(f"Step {spec.name} needs a value for: {', '.join(missing)}", id=id,
                        hint="Give the value as a keyword argument of proj.run")
    return {n: out[n] for n in spec.params}


def values(params: dict[str, Param]) -> dict[str, Any]:
    """Return only the values."""
    return {k: p.value for k, p in params.items()}


def to_record(params: dict[str, Param]) -> dict[str, dict[str, Any]]:
    """Return the parameters in the format of the record."""
    return {k: p.to_dict() for k, p in params.items()}
