"""Fingerprints.

A fingerprint identifies a result by its origin:

- the step name and its ``code_version``;
- the parameter values (not their sources);
- the fingerprints of the inputs (for a data file: the SHA-1 of the file).

The package version is not part of the fingerprint.
Two runs with the same fingerprint give the same result, so the runner skips the second run.
"""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from typing import Any

FINGERPRINT_LENGTH = 16
CACHE_FILE = ".filehash_cache.json"


def canonical_json(obj: Any) -> str:
    """Return JSON with sorted keys and no spaces. Equal data gives equal text."""
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True, default=str)


def fingerprint(step: str, code_version: int, param_values: dict[str, Any],
                input_fingerprints: dict[str, Any]) -> str:
    """Return the fingerprint of a result (16 hex characters)."""
    payload = canonical_json({"step": step, "code_version": int(code_version),
                              "params": param_values, "inputs": input_fingerprints})
    return hashlib.sha1(payload.encode("utf-8")).hexdigest()[:FINGERPRINT_LENGTH]


def sha1_file(path: Path) -> str:
    """Return the SHA-1 of a file."""
    h = hashlib.sha1()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


class FileHashCache:
    """A cache of file hashes, kept in ``analysis/.filehash_cache.json``.

    The key is the absolute path. The cache entry is valid while the size and the
    modification time of the file do not change.
    """

    def __init__(self, analysis_root: Path):
        self.path = Path(analysis_root) / CACHE_FILE
        self._data: dict[str, dict[str, Any]] = {}
        self._dirty = False
        if self.path.is_file():
            try:
                self._data = json.loads(self.path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                self._data = {}

    def hash(self, path: Path) -> str:
        """Return the SHA-1 of ``path``. Use the cache if the file did not change."""
        path = Path(path).resolve()
        st = path.stat()
        key = str(path)
        entry = self._data.get(key)
        if entry and entry["size"] == st.st_size and entry["mtime_ns"] == st.st_mtime_ns:
            return entry["sha1"]
        digest = sha1_file(path)
        self._data[key] = {"size": st.st_size, "mtime_ns": st.st_mtime_ns, "sha1": digest}
        self._dirty = True
        return digest

    def save(self) -> None:
        """Write the cache to the disk if it changed."""
        if not self._dirty:
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_name(self.path.name + ".tmp")
        tmp.write_text(json.dumps(self._data, indent=0), encoding="utf-8")
        os.replace(tmp, self.path)
        self._dirty = False
