from scripts.crypto_short_term_lab import decide_long, decide_short


def m(n, exp):
    return {"n": n, "expectancy": exp}


def test_long_rule_needs_both_periods_counts_and_bear_sample():
    good = {"older": m(80, 0.1), "recent": m(40, 0.05), "all": m(120, 0.08)}
    assert decide_long(good, {"older": m(0, None), "recent": m(0, None), "all": m(30, 0.01)})
    assert not decide_long(good, {"older": m(0, None), "recent": m(0, None), "all": m(29, 0.5)})     # bear too small
    assert not decide_long(good, {"older": m(0, None), "recent": m(0, None), "all": m(40, -0.01)})   # bear loses
    assert not decide_long({**good, "recent": m(40, -0.01)}, {"all": m(40, 0.2)})                     # recent loses
    assert not decide_long({**good, "recent": m(29, 0.3)}, {"all": m(40, 0.2)})                       # too few recent


def test_short_rule_uses_the_bear_sample():
    assert decide_short({"older": m(70, 0.1), "recent": m(30, 0.02), "all": m(100, 0.07)})
    assert not decide_short({"older": m(70, 0.1), "recent": m(30, -0.02), "all": m(100, 0.07)})
    assert not decide_short({"older": m(60, 0.1), "recent": m(30, 0.02), "all": m(90, 0.07)})
