from app.config import get_param, load_defaults


def test_crypto_override_wins():
    assert get_param("setups.vcp.max_last_contraction", "stocks") == 0.08
    assert get_param("setups.vcp.max_last_contraction", "crypto") == 0.15


def test_defaults_have_account_and_costs():
    d = load_defaults()
    assert d["account"]["capital"] == 10000
    assert d["account"]["risk_pct"] == 1.0
    assert get_param("costs.stocks") == 0.001
    assert get_param("costs.crypto") == 0.002


def test_crypto_override_dict_is_deep_merged():
    vcp = get_param("setups.vcp", "crypto")
    assert vcp["max_last_contraction"] == 0.15
    assert vcp["base_bars"] == 40
