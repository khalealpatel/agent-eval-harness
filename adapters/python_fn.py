"""Wrap any Python callable ``fn(message: str) -> str`` as an agent.

Spec formats accepted by :func:`load`:

* ``package.module:function``  (importable from the current directory)
* ``path/to/file.py:function``
"""

from __future__ import annotations

import importlib
import importlib.util
from pathlib import Path
from typing import Callable, Optional


class FunctionAgent:
    def __init__(self, fn: Callable[[str], str], name: Optional[str] = None, model: Optional[str] = None) -> None:
        if not callable(fn):
            raise TypeError("fn must be callable")
        self._fn = fn
        self.name = name or getattr(fn, "__name__", "python-function")
        self.model = model

    def respond(self, message: str) -> str:
        return self._fn(message)


def load(spec: str) -> FunctionAgent:
    target, sep, attr = spec.rpartition(":")
    if not sep or not target or not attr:
        raise ValueError(f"expected 'module:function' or 'file.py:function', got {spec!r}")
    if target.endswith(".py"):
        path = Path(target).resolve()
        mod_spec = importlib.util.spec_from_file_location(path.stem, path)
        if mod_spec is None or mod_spec.loader is None:
            raise ImportError(f"cannot load {path}")
        module = importlib.util.module_from_spec(mod_spec)
        mod_spec.loader.exec_module(module)
        short = path.stem
    else:
        module = importlib.import_module(target)
        short = target.rsplit(".", 1)[-1]
    fn = getattr(module, attr)
    return FunctionAgent(fn, name=f"{short}.{attr}")
