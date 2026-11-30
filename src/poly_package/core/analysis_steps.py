"""The registry of the analysis steps.

An analysis step is a plain Python function with a decorator::

    @analysis_step("rheology.crs", code_version=1,
                   inputs={"mc": "rheology.import_mc"}, output=CRSResult)
    def crs(mc, *, ns=110, FreqEnd=3): ...

- The step name has the form ``<technique>.<action>``.
- The keyword-only arguments are the parameters. Their defaults are the code defaults.
  A keyword-only argument without a default is a necessary parameter.
- ``inputs`` gives the input source of each positional argument:
  an ``Upstream`` step, a ``DataFile`` or a ``MaterialProperty``.
- ``one_result_per``: the kind of target. ``"measurement"`` (the default) or ``"material"``.
- ``code_version``: increase it when the calculation changes. Then old results are out of date.
- The docstring is the help text. The store also writes it into ``AA_README.md``.

A value that the step can calculate from its inputs (for example start values of a fit) is
not an input and not a parameter source. The step function calculates it when the parameter
is ``None``, and puts it into its result.

A step function can also have the argument ``ctx``. Then the runner gives it an
``AnalysisContext``: the target id, a folder for extra files, and the parameters of the
upstream records. ``ctx`` is not a parameter.

The type annotation of an upstream argument is the contract between the steps. Before the
first target, the runner checks that the upstream step gives this result type (``check_inputs``).
"""

from __future__ import annotations

import difflib
import inspect
import types
import typing
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Optional

import pandas as pd

from .errors import StepError
from .registry import register

REQUIRED = object()
"""Marker for a parameter that has no default value."""

TARGET_KINDS = ("measurement", "material")
"""The values of ``one_result_per``."""


@dataclass(frozen=True)
class DataFile:
    """An input source: a data file of the measurement.

    ``key`` is the file key, for example ``"mc_file"``. The file path comes from the
    measurement row or from the template in ``project.yaml``.
    If ``required`` is False and the file does not exist, the step receives ``None``.
    """

    key: str
    required: bool = True


@dataclass(frozen=True)
class MaterialProperty:
    """An input source: a property of the material of the target.

    ``name`` is the column of the materials sheet without the unit, for example ``"Mw"``.
    The step function receives the value. The value is part of the fingerprint, so a change
    in the sheet makes the result out of date.
    If ``required`` is False and the material has no value, the step receives ``None``.
    """

    name: str
    required: bool = True


@dataclass(frozen=True)
class Upstream:
    """An input source: the result of an upstream step for the same target.

    - ``step``: the upstream step name.
    - ``version``: the default version. ``on={name: version}`` in ``proj.run`` replaces it.
    - ``required``: if False and the result does not exist, the step receives ``None``.

    In ``inputs=``, the text ``"<step>"`` or ``"<step>@<version>"`` is a short form.
    """

    step: str
    version: str = "main"
    required: bool = True

    @classmethod
    def parse(cls, value):
        if isinstance(value, Upstream):
            return value
        step_name, _, version = str(value).partition("@")
        return cls(step_name, version or "main")

    def __str__(self) -> str:
        text = self.step if self.version == "main" else f"{self.step}@{self.version}"
        return text if self.required else f"{text} (optional)"


@dataclass
class AnalysisContext:
    """Data that the runner gives to a step function with a ``ctx`` argument.

    - ``target``, ``material``, ``version``: the ids of this result;
    - ``files_dir``: a folder for extra files of the result (only for ``writes_files=True``);
    - ``input_params``: for each upstream input, the parameter values of its record.

    A material property is an input (``MaterialProperty``), not a part of the context.
    """

    target: str
    material: str
    version: str
    files_dir: Optional[Path] = None
    input_params: dict[str, dict[str, Any]] = field(default_factory=dict)


@dataclass
class AnalysisStep:
    """One registered analysis step: its function and its fixed data.

    The ``@analysis_step`` decorator makes it one time, at import. It is the same for all targets.
    """

    name: str
    technique: str
    action: str
    func: Callable
    code_version: int
    inputs: dict[str, Any]
    output: type
    one_result_per: str
    params: dict[str, Any]
    doc: str
    wants_ctx: bool
    writes_files: bool
    subdir_param: Optional[str] = None
    extra: dict[str, Any] = field(default_factory=dict)

    def upstream_steps(self) -> dict[str, "Upstream"]:
        """Return the inputs that are upstream steps (not files)."""
        return {k: v for k, v in self.inputs.items() if isinstance(v, Upstream)}

    def data_files(self) -> dict[str, DataFile]:
        """Return the inputs that are data files."""
        return {k: v for k, v in self.inputs.items() if isinstance(v, DataFile)}

    def material_properties(self) -> dict[str, MaterialProperty]:
        """Return the inputs that are material properties."""
        return {k: v for k, v in self.inputs.items() if isinstance(v, MaterialProperty)}

    def wants_number(self, arg: str) -> bool:
        """True if the annotation of the argument ``arg`` is ``float`` or ``int``."""
        ann = getattr(self.func, "__annotations__", {}).get(arg)
        return ann in (float, int, "float", "int")


REGISTRY: dict[str, AnalysisStep] = {}


def analysis_step(name: str, *, code_version: int, output: type,
                  inputs: dict[str, Any] | None = None, one_result_per: str = "measurement",
                  writes_files: bool = False, subdir_param: str | None = None):
    """Register a function as an analysis step. See the module docstring."""
    if name.count(".") != 1:
        raise ValueError(f"Step name '{name}' must have the form '<technique>.<action>'")
    if one_result_per not in TARGET_KINDS:
        raise ValueError(f"one_result_per must be one of {TARGET_KINDS}")
    technique, action = name.split(".")

    def deco(func: Callable) -> Callable:
        sig = inspect.signature(func)
        params, wants_ctx = {}, False
        for p in sig.parameters.values():
            if p.name == "ctx":
                wants_ctx = True
            elif p.kind is inspect.Parameter.KEYWORD_ONLY:
                params[p.name] = REQUIRED if p.default is inspect.Parameter.empty else p.default
        spec = AnalysisStep(
            name=name, technique=technique, action=action, func=func,
            code_version=int(code_version),
            inputs={k: (v if isinstance(v, (DataFile, MaterialProperty)) else Upstream.parse(v))
                    for k, v in (inputs or {}).items()},
            output=output, one_result_per=one_result_per, params=params,
            doc=inspect.cleandoc(func.__doc__ or ""), wants_ctx=wants_ctx,
            writes_files=writes_files, subdir_param=subdir_param)
        func.analysis_step = register(REGISTRY, name, spec, "Step")
        if f"{technique}.average" not in REGISTRY:
            from .average import make_average_step
            make_average_step(technique)
        return func

    return deco


def register_analysis_step(spec: AnalysisStep) -> AnalysisStep:
    """Register an ``AnalysisStep`` that was made without the decorator."""
    return register(REGISTRY, spec.name, spec, "Step")


def get(name: str) -> AnalysisStep:
    """Return the step ``name``. An unknown name causes an error with the nearest names."""
    _load_plugins()
    if name in REGISTRY:
        return REGISTRY[name]
    near = difflib.get_close_matches(name, REGISTRY.keys(), n=3)
    hint = f"Did you mean: {', '.join(near)}?" if near else "Use poly_package.analysis_steps.list()"
    raise StepError(f"Unknown step '{name}'", hint=hint)


def input_types(spec: AnalysisStep) -> dict[str, type]:
    """Return the annotated class of each upstream input of ``spec`` (``Optional`` removed).

    An input without an annotation, or with an annotation that is not a class, is not in the result.
    """
    try:
        hints = typing.get_type_hints(spec.func)
    except Exception:
        return {}
    out = {}
    for name in spec.upstream_steps():
        tp = hints.get(name)
        if typing.get_origin(tp) in (typing.Union, types.UnionType):
            args = [a for a in typing.get_args(tp) if a is not type(None)]
            tp = args[0] if len(args) == 1 else None
        if isinstance(tp, type):
            out[name] = tp
    return out


def check_inputs(spec: AnalysisStep) -> None:
    """Make sure that each upstream step gives the result type that the annotation asks for.

    Raise ``StepError`` for an unknown upstream step or for a wrong result type.
    """
    types_ = input_types(spec)
    for name, src in spec.upstream_steps().items():
        up = get(src.step)
        want = types_.get(name)
        if want is not None and not issubclass(up.output, want):
            raise StepError(f"{spec.name}: input '{name}' expects {want.__name__}, "
                            f"but {up.name} gives {up.output.__name__}",
                            hint=f"Correct inputs= or the annotation of '{name}'")


def techniques() -> set[str]:
    """Return the techniques that have at least one step."""
    _load_plugins()
    return {s.technique for s in REGISTRY.values()}


def list() -> pd.DataFrame:  # noqa: A001 - the name is part of the public API
    """Return a table of all steps."""
    _load_plugins()
    rows = []
    for s in sorted(REGISTRY.values(), key=lambda s: s.name):
        rows.append({
            "step": s.name, "plugin": plugin_name(s), "one_result_per": s.one_result_per,
            "inputs": ", ".join(f"{k}={_source_text(v)}" for k, v in s.inputs.items()),
            "parameters": ", ".join(s.params),
            "summary": s.doc.splitlines()[0] if s.doc else ""})
    return pd.DataFrame(rows)


def plugin_name(spec: AnalysisStep) -> str:
    """Return the name of the plugin of a step: ``rheology``, ``core`` or ``notebook``."""
    module = getattr(spec.func, "__module__", "") or ""
    if module.startswith("poly_package.plugins."):
        return module.split(".")[2]
    if module.startswith("poly_plugin_"):
        return module[len("poly_plugin_"):].split(".")[0]
    if module.startswith("poly_package."):
        return "core"
    if module == "__main__":
        return "notebook"
    return module.split(".")[0]


def _source_text(src) -> str:
    """Return a short text for an input source (for ``list()``)."""
    if isinstance(src, DataFile):
        return src.key
    if isinstance(src, MaterialProperty):
        return f"material.{src.name}"
    return str(src)


def describe(name: str) -> str:
    """Return the help text of a step: inputs, parameters with defaults, and docstring."""
    s = get(name)
    lines = [f"{s.name}  (code version {s.code_version}, one result per {s.one_result_per})", ""]
    if s.inputs:
        lines.append("Inputs:")
        kinds = input_types(s)
        for k, v in s.inputs.items():
            optional = "" if v.required else " (optional)"
            if isinstance(v, DataFile):
                lines.append(f"  {k}: data file '{v.key}'{optional}")
            elif isinstance(v, MaterialProperty):
                lines.append(f"  {k}: material property '{v.name}' (materials sheet){optional}")
            else:
                kind = f", {kinds[k].__name__}" if k in kinds else ""
                lines.append(f"  {k}: result of {v}{kind} (other version: on={{'{k}': ...}})")
        lines.append("")
    lines.append("Parameters:")
    for k, v in s.params.items():
        default = "necessary" if v is REQUIRED else repr(v)
        lines.append(f"  {k} = {default}")
    if s.doc:
        lines += ["", s.doc]
    return "\n".join(lines)


def help(name: str) -> None:  # noqa: A001 - the name is part of the public API
    """Print the help text of a step."""
    import sys
    text = describe(name)
    enc = getattr(sys.stdout, "encoding", None) or "utf-8"
    print(text.encode(enc, errors="replace").decode(enc, errors="replace"))


def _load_plugins():
    """Import the modules of the plugin folder (one time). See ``plugins.py``."""
    from .plugins import ensure_loaded
    ensure_loaded()
