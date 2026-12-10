"""Defaults loading. All thresholds live in defaults.yaml."""
from __future__ import annotations

import copy
import threading
from contextlib import contextmanager
from contextvars import ContextVar
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

DEFAULTS_PATH = Path(__file__).with_name("defaults.yaml")
_MISSING = object()
_overrides: dict[str, Any] = {}
_effective: dict | None = None
_lock = threading.Lock()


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


def _merge(base: Any, over: Any) -> Any:
    if isinstance(base, dict) and isinstance(over, dict):
        out = dict(base)
        for k, v in over.items():
            out[k] = _merge(base.get(k), v)
        return out
    return over


def apply_overrides(base: dict, flat: dict[str, Any]) -> dict:
    """Deep copy of base with dotted-key overrides set; keys not present in base are ignored."""
    out = copy.deepcopy(base)
    for key, value in flat.items():
        parts = key.split(".")
        cur = out
        for part in parts[:-1]:
            if not isinstance(cur, dict) or part not in cur:
                cur = None
                break
            cur = cur[part]
        if isinstance(cur, dict) and parts[-1] in cur and not isinstance(cur[parts[-1]], dict):
            cur[parts[-1]] = value
    return out


def set_overrides(flat: dict[str, Any]) -> None:
    global _overrides, _effective
    with _lock:
        _overrides = dict(flat)
        _effective = None


def get_overrides() -> dict[str, Any]:
    with _lock:
        return dict(_overrides)


def effective_defaults() -> dict:
    global _effective
    with _lock:
        if _effective is None:
            _effective = apply_overrides(load_defaults(), _overrides)
        return _effective


_strategy: ContextVar[str | None] = ContextVar("strategy", default=None)


@contextmanager
def strategy_scope(name: str | None):
    """While the engine works on one strategy, get_param reads that strategy's own settings first
    (strategies.<name>.<market>.<path>, then strategies.<name>.<path>), then the general ones. A strategy's settings
    therefore never reach another strategy (design: docs/superpowers/specs/2026-12-10-strategies-design.md)."""
    token = _strategy.set(name)
    try:
        yield
    finally:
        _strategy.reset(token)


def current_strategy() -> str | None:
    return _strategy.get()


def get_param(path: str, market: str | None = None) -> Any:
    d = effective_defaults()
    v = _lookup(d, path)
    if market == "crypto":
        o = _lookup(d.get("crypto_overrides", {}), path)
        if o is not _MISSING:
            v = _merge(v if v is not _MISSING else None, o)
    if (name := _strategy.get()) and isinstance(strat := d.get("strategies", {}).get(name), dict):
        layers = [_lookup(strat, path)] + ([_lookup(strat.get(market) or {}, path)] if market in ("stocks", "crypto") else [])
        for o in layers:
            if o is not _MISSING:
                v = _merge(v if v is not _MISSING else None, o)
    if v is _MISSING:
        raise KeyError(path)
    return v


def has_crypto_override(path: str) -> bool:
    """True when defaults.yaml gives `path` a crypto-only value under crypto_overrides."""
    return _lookup(load_defaults().get("crypto_overrides", {}), path) is not _MISSING
