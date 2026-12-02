"""Registry of setup detectors."""
from app.engine.setups.base import BaseSetup
from app.engine.setups.high52 import High52
from app.engine.setups.pullback import Pullback

SETUPS: dict[str, BaseSetup] = {s.name: s for s in (High52(), Pullback())}
