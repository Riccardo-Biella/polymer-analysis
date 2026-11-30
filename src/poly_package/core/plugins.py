"""Plugins: modules that add analysis steps, result types, curve sets, models and readers.

A plugin is a Python module or package. When Python imports it, its decorators and class
definitions fill the registries (see ``registry.py``). The core does not know the techniques.

The package loads plugins from three places:

1. the plugin folder ``poly_package/plugins/`` (``PLUGIN_FOLDER``). The package imports each
   module and each package in this folder one time, at start. ``rheology`` and ``dsc`` are here;
2. ``plugins:`` in ``project.yaml``: module names, or paths of ``.py`` files or package folders
   (relative to the project folder). ``Project`` loads them when it reads ``project.yaml``;
3. a plain ``import`` in a notebook.

A plugin that does not load gives a warning. ``proj.check()`` shows it as an error.
The other plugins load.
"""

from __future__ import annotations

import hashlib
import importlib
import importlib.machinery
import importlib.util
import pkgutil
import sys
import traceback
import warnings
from pathlib import Path
from typing import Iterable, Optional

from .fingerprint import sha1_file

PLUGIN_FOLDER = Path(__file__).resolve().parents[1] / "plugins"
PLUGIN_PACKAGE = "poly_package.plugins"

_errors: dict[str, str] = {}
_sources: dict[str, tuple[str, str]] = {}   # module name -> (path, SHA-1) of the loaded source
_folder_loaded = False


def load_folder(folder: Optional[Path] = None) -> list[str]:
    """Import each module and each package in the plugin folder. Return the module names.

    ``folder``: a different folder (for tests). Its modules get the names ``poly_plugin_<name>``.
    """
    global _folder_loaded
    default = folder is None
    folder = PLUGIN_FOLDER if default else Path(folder)
    if default:
        _folder_loaded = True
    names = []
    for info in sorted(pkgutil.iter_modules([str(folder)]), key=lambda i: i.name):
        if info.name.startswith("_"):
            continue
        if default:
            mod = _safe(info.name, lambda n=info.name: importlib.import_module(f"{PLUGIN_PACKAGE}.{n}"))
        else:
            path = folder / (info.name if info.ispkg else f"{info.name}.py")
            mod = _safe(info.name, lambda p=path: import_path(p))
        if mod is not None:
            names.append(mod.__name__)
    return names


def ensure_loaded() -> None:
    """Load the plugin folder if it is not loaded yet."""
    if not _folder_loaded:
        load_folder()


def load_project_plugins(names: Iterable[str], root: Path) -> None:
    """Load the plugins of ``plugins:`` in ``project.yaml``.

    A name that ends with ``.py``, or that is an existing path, is a file or a package folder.
    A relative path is relative to the project folder. Any other name is a module name.
    """
    ensure_loaded()
    for name in names:
        path = Path(name)
        if not path.is_absolute():
            path = Path(root) / path
        if str(name).endswith(".py") or path.exists():
            _safe(str(name), lambda p=path: import_path(p))
        else:
            _safe(str(name), lambda n=str(name): importlib.import_module(n))


class _SourceLoader(importlib.machinery.SourceFileLoader):
    """Load a plugin file from its source, never from ``__pycache__``.

    Python checks a cached file only by the size and the time (in seconds) of the source.
    An edit in the same second that keeps the size would load the old code.
    """

    def get_code(self, fullname):
        path = self.get_filename(fullname)
        return compile(self.get_data(path), path, "exec", dont_inherit=True)


def _source_sha1(path: Path) -> str:
    """Return the SHA-1 of a plugin file, or of all ``.py`` files of a plugin folder."""
    if path.is_file():
        return sha1_file(path)
    h = hashlib.sha1()
    for f in sorted(path.rglob("*.py")):
        h.update(f.relative_to(path).as_posix().encode() + sha1_file(f).encode())
    return h.hexdigest()


def import_path(path: Path):
    """Import a ``.py`` file or a package folder as the module ``poly_plugin_<name>``.

    If the module is loaded and its file did not change, the function returns it.
    If the file changed (or it is a different file with the same name), the function
    executes the file again. Thus an edit of a plugin applies at the next ``Project`` call,
    without a restart of the notebook. The steps of the plugin replace the old steps.
    """
    path = Path(path).resolve()
    if not path.exists():
        raise FileNotFoundError(f"plugin {path} does not exist")
    name = f"poly_plugin_{path.stem}"
    source = (str(path), _source_sha1(path))
    if name in sys.modules and _sources.get(name) == source:
        return sys.modules[name]
    file = path / "__init__.py" if path.is_dir() else path
    spec = importlib.util.spec_from_file_location(
        name, file, loader=_SourceLoader(name, str(file)),
        submodule_search_locations=[str(path)] if path.is_dir() else None)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot import {path}")
    module = importlib.util.module_from_spec(spec)
    old = sys.modules.get(name)
    sys.modules[name] = module                # dataclasses and relative imports need this
    try:
        spec.loader.exec_module(module)
    except BaseException:
        if old is None:
            del sys.modules[name]
        else:                                 # keep the last version that loaded
            sys.modules[name] = old
        raise
    _sources[name] = source
    return module


def errors() -> dict[str, str]:
    """Return the plugins that did not load, with the error of each one."""
    return dict(_errors)


def _safe(name: str, load):
    """Run ``load()``. If it fails, keep the error and give a warning."""
    try:
        module = load()
    except Exception as e:  # one broken plugin must not stop the others
        last = traceback.extract_tb(e.__traceback__)[-1]
        text = f"{type(e).__name__}: {e} ({Path(last.filename).name}, line {last.lineno})"
        _errors[name] = text
        warnings.warn(f"Plugin '{name}' did not load: {text}", stacklevel=3)
        return None
    _errors.pop(name, None)
    return module
