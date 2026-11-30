"""Registries: dictionaries that change a name into code.

Records and parameters contain only names (text in YAML): ``step: rheology.crs``,
``outputs.type: CRSResult``, ``model: [KWW, KWW]``. A registry maps each name to its
function or class. Python fills the registries during the import, when it runs a decorator
or defines a subclass.

The registries of the package:

- ``REGISTRY`` (``analysis_steps.py``): step name → ``AnalysisStep``;
- ``RESULT_TYPES`` (``result_types.py``): class name → ``Result`` subclass;
- ``CURVE_TYPES`` (``data.py``): class name → ``CurveSet`` subclass;
- ``MODELS`` (``fitting/model.py``): model name → ``Model`` subclass;
- ``READERS`` (``io/readers.py``): (format, kind) → reader function.

A second registration of the same name replaces the first one if it comes from the same
module and has the same name (for example, a notebook cell runs again). A registration from
a different module causes an error.
"""

from __future__ import annotations

from typing import Any

from .errors import UserError


def origin(obj: Any) -> str:
    """Return the module and the name of the code of ``obj``."""
    code = getattr(obj, "func", obj)            # an AnalysisStep keeps its function in .func
    module = getattr(code, "__module__", None) or "?"
    name = getattr(code, "__qualname__", None) or type(code).__name__
    return f"{module}.{name}"


def register(table: dict, key: Any, obj: Any, what: str) -> Any:
    """Put ``obj`` into ``table`` under ``key``. See the module docstring for the rule."""
    old = table.get(key)
    if old is not None and old is not obj and origin(old) != origin(obj):
        raise UserError(f"{what} '{key}' is already registered by {origin(old)}",
                        hint=f"Use a different name in {origin(obj)}")
    table[key] = obj
    return obj
