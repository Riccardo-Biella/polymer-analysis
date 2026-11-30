"""The record of one result.

The record is a YAML file. It is the only source of truth for a result.
It gives the step, the version, the inputs, the parameters with their sources,
the status and the outputs. The arrays are in a separate ``.npz`` file.
"""

from __future__ import annotations

from dataclasses import dataclass, field, fields
from pathlib import Path
from typing import Any, Optional

import yaml

SCHEMA_VERSION = 1


@dataclass
class Record:
    """One result record. See the module docstring.

    - ``kind``: ``"measurement"`` or ``"material"``.
    - ``inputs``: by input name, ``{step, version, fingerprint}`` (upstream results).
    - ``raw_files``: by input name, ``{key, path, sha1}`` (data files).
    - ``properties``: by input name, ``{property, value}`` (material properties).
    - ``params``: by parameter name, ``{value, from}``.
    - ``param_set``: the name of the saved parameter set of the run (``params=`` of ``proj.run``).
    - ``outputs``: ``{type, arrays}`` plus the scalars of the result.
    - ``members``, ``excluded``, ``history``, ``mixed``: only for averages.
    """

    step: str
    version: str
    id: str
    kind: str
    material: str
    status: str
    fingerprint: str
    params: dict[str, dict[str, Any]] = field(default_factory=dict)
    param_set: Optional[str] = None
    inputs: dict[str, dict[str, Any]] = field(default_factory=dict)
    raw_files: dict[str, dict[str, Any]] = field(default_factory=dict)
    properties: dict[str, dict[str, Any]] = field(default_factory=dict)
    outputs: dict[str, Any] = field(default_factory=dict)
    subdir: Optional[str] = None
    members: Optional[list[str]] = None
    excluded: Optional[dict[str, str]] = None
    history: Optional[dict[str, Any]] = None
    mixed: Optional[dict[str, Any]] = None
    error: Optional[str] = None
    traceback: Optional[str] = None
    created: str = ""
    runtime_s: Optional[float] = None
    code: dict[str, Any] = field(default_factory=dict)
    schema_version: int = SCHEMA_VERSION

    @property
    def ok(self) -> bool:
        return self.status == "ok"

    def param_values(self) -> dict[str, Any]:
        """Return the parameter values without the sources."""
        return {k: v.get("value") for k, v in self.params.items()}

    def to_dict(self) -> dict[str, Any]:
        """Return the record as a dictionary. Empty optional fields are not included."""
        order = ["schema_version", "step", "version", "id", "kind", "material", "status",
                 "error", "inputs", "raw_files", "properties", "params", "param_set", "members", "excluded",
                 "mixed",
                 "history", "outputs", "fingerprint", "subdir", "created", "runtime_s",
                 "code", "traceback"]
        d = {}
        for name in order:
            v = getattr(self, name)
            if v is None or (isinstance(v, (dict, list)) and not v and name not in ("params",)):
                continue
            d[name] = v
        return d

    def to_yaml(self) -> str:
        return yaml.safe_dump(self.to_dict(), sort_keys=False, default_flow_style=None,
                              allow_unicode=True, width=100)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "Record":
        known = {f.name for f in fields(cls)}
        return cls(**{k: v for k, v in d.items() if k in known})

    @classmethod
    def read(cls, path: Path) -> "Record":
        """Read a record file."""
        d = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
        return cls.from_dict(d)
