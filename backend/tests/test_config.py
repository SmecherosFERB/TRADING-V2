from app.config import get_param, load_defaults


def test_crypto_override_wins():
    assert get_param("setups.momentum_burst.min_return", "stocks") == 0.04
    assert get_param("setups.momentum_burst.min_return", "crypto") == 0.06


def test_defaults_have_account_and_costs():
    d = load_defaults()
    assert d["account"]["capital"] == 10000
    assert d["account"]["risk_pct"] == 1.0
    assert get_param("costs.stocks") == 0.001
    assert get_param("costs.crypto") == 0.002


def test_crypto_override_dict_is_deep_merged():
    mb = get_param("setups.momentum_burst", "crypto")
    assert mb["min_return"] == 0.06
    assert mb["min_range_pos"] == 0.70   # not overridden for crypto: inherited


def test_override_changes_get_param():
    from app.config import set_overrides

    set_overrides({"odds.max_bars": 30})
    assert get_param("odds.max_bars") == 30
    set_overrides({})
    assert get_param("odds.max_bars") == 20


def test_unknown_override_key_ignored():
    from app.config import set_overrides

    set_overrides({"nope.x": 1, "odds.gone.y": 2})
    assert get_param("odds.max_bars") == 20


def test_crypto_override_key():
    from app.config import set_overrides

    set_overrides({"crypto_overrides.setups.momentum_burst.min_return": 0.2})
    assert get_param("setups.momentum_burst.min_return", "crypto") == 0.2
    assert get_param("setups.momentum_burst.min_return", "stocks") == 0.04
