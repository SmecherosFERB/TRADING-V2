"""Registry of setup detectors."""
from app.engine.setups.base import BaseSetup
from app.engine.setups.high52 import High52
from app.engine.setups.momentum_burst import MomentumBurst
from app.engine.setups.pullback import Pullback
from app.engine.setups.vcp import VCP

SETUPS: dict[str, BaseSetup] = {s.name: s for s in (VCP(), MomentumBurst(), Pullback(), High52())}
