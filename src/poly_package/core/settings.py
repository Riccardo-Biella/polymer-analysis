"""Project settings (``project.yaml``).

The file has these top-level keys:

- ``data_root``: the folder with the instrument files. It can be absolute or relative to the project root.
- one block for each technique (for example ``rheology:``). A block contains:
    - file templates: keys that end with ``_file``, for example ``mc_file: MC/{id}.tts``;
    - parameter values for the steps of the technique, for example ``mc_format: RepTate``.
- ``plot_style``: the name of the plot style.
- ``trash_days``: the number of days that replaced results stay in the trash.
- ``params``: saved parameter sets, by step and by name.
- ``plugins``: extra plugins for this project: module names, or paths of ``.py`` files or
  package folders (relative to the project folder). See ``plugins.py``.

An unknown top-level key causes an error.
The step registry checks the parameter keys in the technique blocks (see ``check.py``).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from .errors import ConfigError

SETTINGS_FILE = "project.yaml"


class _Loader(yaml.SafeLoader):
    """A YAML loader that also reads ``1e5`` and ``1.5e8`` as numbers.

    The default PyYAML loader (YAML 1.1) needs a sign in the exponent (``1e+5``).
    """


_Loader.add_implicit_resolver(
    "tag:yaml.org,2002:float",
    __import__("re").compile(r"""^(?:[-+]?(?:[0-9][0-9_]*)\.[0-9_]*(?:[eE][-+]?[0-9]+)?
    |[-+]?(?:[0-9][0-9_]*)(?:[eE][-+]?[0-9]+)
    |\.[0-9_]+(?:[eE][-+]?[0-9]+)?
    |[-+]?\.(?:inf|Inf|INF)
    |\.(?:nan|NaN|NAN))$""", __import__("re").X),
    list("-+0123456789."))


def load_yaml(text: str):
    """Read YAML text. Numbers such as ``1e5`` become floats."""
    return yaml.load(text, Loader=_Loader)
GENERAL_KEYS = {"data_root", "plot_style", "trash_days", "params", "plugins"}


@dataclass
class ProjectSettings:
    """The contents of ``project.yaml``."""

    root: Path
    data_root: Path
    techniques: dict[str, dict[str, Any]] = field(default_factory=dict)
    plot_style: str = "paper"
    trash_days: int = 30
    params: dict[str, dict[str, dict[str, Any]]] = field(default_factory=dict)
    plugins: list[str] = field(default_factory=list)

    def file_templates(self, technique: str) -> dict[str, str]:
        """Return the file templates of a technique (keys that end with ``_file``)."""
        block = self.techniques.get(technique, {})
        return {k: v for k, v in block.items() if k.endswith("_file")}

    def step_values(self, technique: str) -> dict[str, Any]:
        """Return the parameter values of a technique block (all keys that are not templates)."""
        block = self.techniques.get(technique, {})
        return {k: v for k, v in block.items() if not k.endswith("_file")}

    def saved_set(self, step: str, name: str) -> dict[str, Any]:
        """Return the saved parameter set ``name`` of ``step``."""
        sets = self.params.get(step, {})
        if name not in sets:
            known = ", ".join(sorted(sets)) or "none"
            raise ConfigError(
                f"No saved parameter set '{name}' for step '{step}' in {SETTINGS_FILE}",
                hint=f"Known sets for this step: {known}")
        return dict(sets[name] or {})


def load_settings(root: Path) -> ProjectSettings:
    """Read ``project.yaml`` in the project folder ``root``."""
    root = Path(root).resolve()
    path = root / SETTINGS_FILE
    if not path.is_file():
        raise ConfigError(f"{SETTINGS_FILE} not found in {root}",
                          hint="Copy templates/project.yaml into the project folder")
    try:
        raw = load_yaml(path.read_text(encoding="utf-8")) or {}
    except yaml.YAMLError as e:
        raise ConfigError(f"{SETTINGS_FILE} is not valid YAML: {e}")
    if not isinstance(raw, dict):
        raise ConfigError(f"{SETTINGS_FILE} must contain keys and values")

    if "data_root" not in raw:
        raise ConfigError(f"{SETTINGS_FILE} has no 'data_root'",
                          hint="Add the folder that contains the instrument files")
    data_root = Path(str(raw["data_root"]))
    if not data_root.is_absolute():
        data_root = (root / data_root).resolve()

    techniques: dict[str, dict[str, Any]] = {}
    for key, value in raw.items():
        if key in GENERAL_KEYS:
            continue
        if not isinstance(value, dict):
            raise ConfigError(
                f"Unknown key '{key}' in {SETTINGS_FILE}",
                hint=f"Valid general keys: {', '.join(sorted(GENERAL_KEYS))}. "
                     "A technique block (for example 'rheology:') must contain keys and values")
        techniques[key] = dict(value)

    params = raw.get("params") or {}
    if not isinstance(params, dict) or any(not isinstance(v, dict) for v in params.values()):
        raise ConfigError(f"'params' in {SETTINGS_FILE} must have the form "
                          "params: {<step>: {<set name>: {<parameter>: <value>}}}")

    plugins = raw.get("plugins") or []
    if isinstance(plugins, str):
        plugins = [plugins]
    if not isinstance(plugins, list) or not all(isinstance(p, str) for p in plugins):
        raise ConfigError(f"'plugins' in {SETTINGS_FILE} must be a list of module names or paths")

    try:
        trash_days = int(raw.get("trash_days", 30))
    except (TypeError, ValueError):
        raise ConfigError(f"'trash_days' in {SETTINGS_FILE} must be an integer")

    return ProjectSettings(root=root, data_root=data_root, techniques=techniques,
                           plot_style=str(raw.get("plot_style", "paper")),
                           trash_days=trash_days, params=params, plugins=list(plugins))
