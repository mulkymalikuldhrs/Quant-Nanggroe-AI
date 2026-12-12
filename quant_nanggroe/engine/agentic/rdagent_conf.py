"""RD-Agent configuration adapter for QNA.

Maps RD-Agent-style scenario/proposal settings to QNA-owned config objects.
Behind a feature flag: QNA_RDAGENT_ENABLED=1.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional


@dataclass
class RDAgentConfig:
    """QNA-owned RD-Agent config with safe defaults."""

    enabled: bool = False
    scen: str = "quant"
    hypothesis_gen: str = "default"
    hypothesis2experiment: str = "default"
    coder: str = "default"
    runner: str = "default"
    summarizer: str = "default"
    evolving_n: int = 3
    date_start: Optional[str] = None
    date_end: Optional[str] = None

    @classmethod
    def from_env(cls) -> "RDAgentConfig":
        import os
        enabled = os.getenv("QNA_RDAGENT_ENABLED", "0") == "1"
        return cls(
            enabled=enabled,
            scen=os.getenv("QNA_RDAGENT_SCEN", "quant"),
            hypothesis_gen=os.getenv("QNA_RDAGENT_HYPOTHESIS_GEN", "default"),
            hypothesis2experiment=os.getenv("QNA_RDAGENT_HYP2EXP", "default"),
            coder=os.getenv("QNA_RDAGENT_CODER", "default"),
            runner=os.getenv("QNA_RDAGENT_RUNNER", "default"),
            summarizer=os.getenv("QNA_RDAGENT_SUMMARIZER", "default"),
            evolving_n=int(os.getenv("QNA_RDAGENT_EVOLVING_N", "3")),
            date_start=os.getenv("QNA_RDAGENT_DATE_START"),
            date_end=os.getenv("QNA_RDAGENT_DATE_END"),
        )


__all__ = ["RDAgentConfig"]
