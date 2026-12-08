"""Minimal .env loader (no extra dependency). Existing environment variables win."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Dict, MutableMapping, Optional


def parse_dotenv(text: str) -> Dict[str, str]:
    values: Dict[str, str] = {}
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        if line.startswith("export "):
            line = line[len("export ") :]
        key, _, value = line.partition("=")
        key, value = key.strip(), value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        elif " #" in value:
            value = value.split(" #", 1)[0].rstrip()
        if key:
            values[key] = value
    return values


def load_dotenv(path: Path = Path(".env"), environ: Optional[MutableMapping[str, str]] = None) -> Dict[str, str]:
    """Load KEY=VALUE pairs from ``path`` into ``environ`` without overriding set values."""
    environ = os.environ if environ is None else environ
    p = Path(path)
    if not p.is_file():
        return {}
    loaded = {}
    for key, value in parse_dotenv(p.read_text(encoding="utf-8")).items():
        if value and not environ.get(key):
            environ[key] = value
            loaded[key] = value
    return loaded
