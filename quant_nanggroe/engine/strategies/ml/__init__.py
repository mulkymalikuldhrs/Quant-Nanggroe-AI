"""ML strategy orchestration package.

Integrates:
- FreqAI model interface contract for training/prediction lifecycle
- QuantMuse strategy runner as ML-augmented strategy container
- Future LangGraph agent orchestration hooks for multi-agent strategy flow
"""
from __future__ import annotations

import logging
from typing import Any, Dict, Optional

logger = logging.getLogger(__name__)
