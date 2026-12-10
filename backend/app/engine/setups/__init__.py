"""Registry of setup detectors."""
from app.engine.setups.base import BaseSetup
from app.engine.setups.break_retest import BreakRetest, BreakRetestShort
from app.engine.setups.breakdown import Breakdown
from app.engine.setups.failed_rally import FailedRally
from app.engine.setups.gap_up import GapUp
from app.engine.setups.high52 import High52
from app.engine.setups.momentum_burst import MomentumBurst
from app.engine.setups.oversold_bounce import OversoldBounce
from app.engine.setups.pullback import Pullback
from app.engine.setups.vcp import VCP

SETUPS: dict[str, BaseSetup] = {s.name: s for s in (VCP(), MomentumBurst(), Pullback(), High52(), GapUp(),
                                                      Breakdown(), FailedRally(),
                                                      OversoldBounce(), BreakRetest(), BreakRetestShort())}
