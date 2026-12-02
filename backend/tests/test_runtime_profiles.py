from shared.runtime import RuntimeProfile, capabilities_for


def test_runtime_capability_matrix() -> None:
    cloud = capabilities_for(RuntimeProfile.HYBRID_CLOUD)
    research = capabilities_for(RuntimeProfile.HYBRID_RESEARCH)
    standalone = capabilities_for(RuntimeProfile.STANDALONE_LOCAL)
    assert cloud.has("WEB") and cloud.has("PAPER_EXECUTION")
    assert not cloud.has("TRAINING_AGENT")
    assert research.has("CLOUD_SYNC") and research.has("WALK_FORWARD_AGENT")
    assert not research.has("PAPER_EXECUTION")
    assert standalone.has("WEB") and standalone.has("PAPER_EXECUTION")
    assert standalone.has("TRAINING_AGENT") and standalone.has("BACKTEST_AGENT")


def test_local_research_off_does_not_remove_cloud_operations() -> None:
    cloud = capabilities_for(RuntimeProfile.HYBRID_CLOUD)
    assert cloud.has("MARKET_COLLECTOR")
    assert cloud.has("SCANNER_AGENT")
    assert cloud.has("RISK_AGENT")
    assert cloud.has("OUTCOME_AGENT")

