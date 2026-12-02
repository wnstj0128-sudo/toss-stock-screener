from agents.research_supervisor import score_by_category


def test_scalping_intraday_and_swing_use_separate_scores() -> None:
    metrics = {
        "expectancy": .02, "fill_quality": .9, "cost_resilience": .8,
        "max_intraday_drawdown": .03, "profit_factor": 1.5, "mdd": .1,
        "session_stability": .7, "total_return": .2, "walk_forward": .6,
    }
    scalping = score_by_category("SCALPING", metrics)
    intraday = score_by_category("INTRADAY", metrics)
    swing = score_by_category("SWING", metrics)
    assert scalping.components.keys() != swing.components.keys()
    assert intraday.components.keys() != scalping.components.keys()
    assert {scalping.category, intraday.category, swing.category} == {
        "SCALPING", "INTRADAY", "SWING"
    }
