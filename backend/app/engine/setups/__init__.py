"""Registry of setup detectors: the daily signal strategies (design: docs/superpowers/specs/2026-12-10-strategies-design.md)."""
from app.engine.setups.base import BaseSetup
from app.engine.setups.high52 import High52
from app.engine.setups.momentum_burst import MomentumBurst
from app.engine.setups.pullback import Pullback

SETUPS: dict[str, BaseSetup] = {s.name: s for s in (Pullback(), High52(), MomentumBurst())}
