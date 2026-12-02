from app.config import effective_defaults
from app.store import BarStore
from scripts.compare_rules import DEFAULT_VARIANTS, run
from tests.engine.setups.helpers import pullback_series
from tests.factories import make_bars


def _wave_bars(seed):
    import numpy as np

    rng = np.random.default_rng(seed)
    closes, p = [], 50.0
    for i in range(900):
        p *= 1 + 0.0015 + 0.02 * np.sin(i / 9) / 9 + rng.normal(0, 0.012)
        closes.append(p)
    return make_bars(closes)


def test_compare_rules_one_row_per_variant(tmp_path):
    store = BarStore(tmp_path)
    for k in range(3):
        store.save("stocks", f"S{k}", _wave_bars(k))
    store.save("stocks", "PB", pullback_series())
    before = effective_defaults()
    rows = run(store, "stocks", DEFAULT_VARIANTS)
    assert [r["variant"] for r in rows] == list(DEFAULT_VARIANTS)
    for r in rows:
        assert {"n", "win_rate", "win_ci", "expectancy", "expectancy_ci", "not_triggered", "symbols"} <= set(r)
        assert isinstance(r["n"], int) and r["symbols"] == 4
    base = rows[0]
    assert base["variant"] == "baseline" and all(r["n"] <= base["n"] + 2 for r in rows)
    assert effective_defaults() == before  # overrides restored



def test_cli_loads_saved_overrides_from_db(tmp_path):
    from app import db
    from app.config import get_overrides, set_overrides
    from scripts.compare_rules import load_saved_overrides

    conn = db.connect(tmp_path / "trading.db")
    db.put_overrides(conn, {"odds.max_bars": 30})
    try:
        load_saved_overrides(tmp_path / "trading.db")
        assert get_overrides() == {"odds.max_bars": 30}
    finally:
        set_overrides({})
