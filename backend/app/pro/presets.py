"""Crypto Pro bot presets: the settings a new bot starts with. Keys are the Crypto Pro page's own setting names; the
page fills anything not listed from its defaults. Every setting stays editable in the bot's own admin panel."""
from __future__ import annotations

PAGE_SETTINGS_VERSION = 2  # the page's SETTINGS_VERSION: without it the page would "migrate" (reset) SL/TP settings

PRESETS: dict[str, dict] = {
    "slow_trend": {
        "label": "Slow trend, no leverage",
        "description": "Daily candles: holds the coin while its 10-day average is above the 50-day one, otherwise cash. Long only, no leverage, about ten "
                       "trades a year. The one Crypto Pro rule that passed our check: 2018–2026, after costs, Bitcoin +863% and Ether +2,176%, where holding "
                       "them made +259% and +113%. It still fell 71% on the way (holding: 81% and 94%), and the first half gave most of the gain.",
        "settings": {
            "strategy": "maCross", "maFast": 10, "maSlow": 50, "allowedDir": "long",
            "leverage": 1, "sizingMode": "pct", "marginPct": 100, "takerFeePct": 0.1, "makerFeePct": 0.1, "slippagePct": 0.02,
            "slMode": "none", "slLiqMode": "ignore", "beEnabled": False, "trailEnabled": False, "tpMode": "pct", "tp1Value": 0, "tp2Value": 0,
            "autoTrade": True, "closeOnReverse": True, "reentryEnabled": False, "cooldownMin": 0, "minConfidence": 0, "maxHoldMin": 0,
            "signalWindowMin": 10080, "regimeFilter": "off", "multiCoin": False,
        },
        "view": {"coin": "BTCUSDT", "tf": "1d", "running": True},
        "start_balance": 1000,
    },
    "default": {
        "label": "Default",
        "description": "Crypto Pro as it ships: indicator score on 1–15 minute crypto charts, SL/TP, 40× leverage. "
                       "It loses in our test on real prices, like the gold rule. Paper trading only.",
        "settings": {},
        "view": {"coin": "BTCUSDT", "tf": "5m", "running": True},
        "start_balance": 1000,
    },
    "gold_ma": {
        "label": "Gold MA 20/60",
        "description": (
            "XAU/USD spot, 15-minute candles. SMA 20 above SMA 60 → long, below → short, decided at each candle "
            "close; always in the market, no stop loss, no take profit; 0.1 lot (10 oz). Rules from a social-media "
            "clip — NOT supported by our check (70 days of gold futures: +$5,032 overall but the first half lost "
            "$1,956, max drawdown −$3,348). Paper trading only."),
        "settings": {
            "strategy": "maCross", "maFast": 20, "maSlow": 60,
            "startBalance": 10000, "leverage": 10, "sizingMode": "units", "unitSize": 10, "mmrPct": 0.5,
            # spread + commission ≈ $0.32 per oz per round trip at ~$3,800 → ~0.004% per side; swap per oz per night
            "takerFeePct": 0.004, "makerFeePct": 0.004, "slippagePct": 0,
            "swapLongPerUnit": -0.5, "swapShortPerUnit": -0.1,
            "slMode": "none", "slLiqMode": "ignore", "beEnabled": False, "trailEnabled": False,
            "tpMode": "pct", "tp1Value": 0, "tp2Value": 0,
            "autoTrade": True, "allowedDir": "both", "closeOnReverse": True, "reentryEnabled": False,
            "cooldownMin": 0, "minConfidence": 0, "maxHoldMin": 0, "signalWindowMin": 10080,
            "regimeFilter": "off", "multiCoin": False,
        },
        "view": {"coin": "XAUUSD", "tf": "15m", "running": True},
        "start_balance": 10000,
    },
}


def public_presets() -> list[dict]:
    return [{"id": k, "label": v["label"], "description": v["description"], "coin": v["view"]["coin"],
             "tf": v["view"]["tf"], "start_balance": v["start_balance"]} for k, v in PRESETS.items()]
