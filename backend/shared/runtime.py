from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from types import MappingProxyType


class RuntimeProfile(StrEnum):
    HYBRID_CLOUD = "HYBRID_CLOUD"
    HYBRID_RESEARCH = "HYBRID_RESEARCH"
    STANDALONE_LOCAL = "STANDALONE_LOCAL"


_CAPABILITIES: Mapping[RuntimeProfile, frozenset[str]] = MappingProxyType(
    {
        RuntimeProfile.HYBRID_CLOUD: frozenset(
            {
                "WEB",
                "API",
                "OPERATIONAL_DB",
                "MARKET_COLLECTOR",
                "FEATURE_ENGINE",
                "MARKET_AGENT",
                "SCANNER_AGENT",
                "STRATEGY_AGENT",
                "AI_INFERENCE",
                "PAPER_EXECUTION",
                "RISK_AGENT",
                "OUTCOME_AGENT",
                "STRATEGY_REGISTRY",
                "MODEL_REGISTRY",
                "AUDIT_LOG",
            }
        ),
        RuntimeProfile.HYBRID_RESEARCH: frozenset(
            {
                "CLOUD_SYNC",
                "LOCAL_RESEARCH_CACHE",
                "DATASET_AGENT",
                "TRAINING_AGENT",
                "BACKTEST_AGENT",
                "WALK_FORWARD_AGENT",
                "OPTIMIZER_AGENT",
                "RESEARCH_SUPERVISOR",
                "STRATEGY_REGISTRY",
                "MODEL_REGISTRY",
                "AUDIT_LOG",
            }
        ),
        RuntimeProfile.STANDALONE_LOCAL: frozenset(
            {
                "WEB",
                "API",
                "LOCAL_DB",
                "MARKET_COLLECTOR",
                "FEATURE_ENGINE",
                "MARKET_AGENT",
                "SCANNER_AGENT",
                "STRATEGY_AGENT",
                "AI_INFERENCE",
                "PAPER_EXECUTION",
                "RISK_AGENT",
                "OUTCOME_AGENT",
                "DATASET_AGENT",
                "TRAINING_AGENT",
                "BACKTEST_AGENT",
                "WALK_FORWARD_AGENT",
                "OPTIMIZER_AGENT",
                "RESEARCH_SUPERVISOR",
                "MODEL_REGISTRY",
                "STRATEGY_REGISTRY",
                "AUDIT_LOG",
                "LOCAL_RESEARCH_CACHE",
            }
        ),
    }
)


@dataclass(frozen=True, slots=True)
class RuntimeCapabilities:
    profile: RuntimeProfile

    @property
    def enabled(self) -> frozenset[str]:
        return _CAPABILITIES[self.profile]

    def has(self, capability: str) -> bool:
        return capability.upper() in self.enabled

    def as_dict(self) -> dict[str, bool]:
        all_names = set().union(*_CAPABILITIES.values())
        # LIVE_TRADING is deliberately present and always false for auditable UI output.
        all_names.add("LIVE_TRADING")
        return {name: name in self.enabled for name in sorted(all_names)}


def parse_runtime_profile(value: str | RuntimeProfile) -> RuntimeProfile:
    if isinstance(value, RuntimeProfile):
        return value
    try:
        return RuntimeProfile(value.strip().upper())
    except ValueError as exc:
        allowed = ", ".join(item.value for item in RuntimeProfile)
        raise ValueError(f"RUNTIME_PROFILE은 {allowed} 중 하나여야 합니다") from exc


def capabilities_for(profile: str | RuntimeProfile) -> RuntimeCapabilities:
    return RuntimeCapabilities(parse_runtime_profile(profile))

