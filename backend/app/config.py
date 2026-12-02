"""Defaults loading. All thresholds live in defaults.yaml."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

DEFAULTS_PATH = Path(__file__).with_name("defaults.yaml")
_MISSING = object()


@lru_cache(maxsize=1)
def load_defaults() -> dict:
    with DEFAULTS_PATH.open(encoding="utf-8") as f:
        return yaml.safe_load(f)


def _lookup(d: dict, path: str) -> Any:
    cur: Any = d
    for part in path.split("."):
        if not isinstance(cur, dict) or part not in cur:
            return _MISSING
        cur = cur[part]
    return cur


def get_param(path: str, market: str | None = None) -> Any:
    d = load_defaults()
    if market == "crypto":
        v = _lookup(d.get("crypto_overrides", {}), path)
        if v is not _MISSING:
            return v
    v = _lookup(d, path)
    if v is _MISSING:
        raise KeyError(path)
    return v
