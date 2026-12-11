# MCP Bridge - integrates external data into QNA pipeline.
from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

logger = logging.getLogger(__name__)

@dataclass
class FOMOSentiment:
    top_traders: list = field(default_factory=list)
    trending_tokens: list = field(default_factory=list)
    leaderboard_24h: list = field(default_factory=list)
    timestamp: str = field(default_factory=lambda: datetime.now().isoformat())
    @property
    def sentiment_score(self) -> float:
        if not self.leaderboard_24h: return 0.0
        return sum(t.get("pnl",0) for t in self.leaderboard_24h)/len(self.leaderboard_24h)

@dataclass
class HNTrending:
    stories: list = field(default_factory=list)
    trending_topics: list = field(default_factory=list)

@dataclass
class AcademicPaper:
    title: str = ""
    source: str = ""
    relevance_score: float = 0.0

class FOMOBridge:
    def __init__(self): self._connected=False
    async def connect(self): self._connected=True; return True
    async def get_sentiment(self): return FOMOSentiment()
    async def get_leaderboard(self, period="24h"): return []

class HNBridge:
    def __init__(self): self._connected=False
    async def connect(self): self._connected=True; return True
    async def get_trending(self): return HNTrending()
    async def search(self, query): return []

class PapersBridge:
    def __init__(self): self._connected=False
    async def connect(self): self._connected=True; return True
    async def search(self, query, sources=None): return []

class MCPBridge:
    def __init__(self):
        self.fomo=FOMOBridge(); self.hn=HNBridge(); self.papers=PapersBridge()
    async def initialize(self):
        await asyncio.gather(self.fomo.connect(),self.hn.connect(),self.papers.connect(),return_exceptions=True)
        return True
    async def get_market_sentiment(self):
        fs=await self.fomo.get_sentiment(); ht=await self.hn.get_trending()
        return {"fomo":{"score":fs.sentiment_score,"traders":len(fs.leaderboard_24h)},"hn":{"topics":ht.trending_topics[:5]},"timestamp":datetime.now().isoformat()}
    async def research_factors(self,query):
        return await self.papers.search(query,sources=["ssrn","arxiv"])

_mcp_bridge=None
def get_mcp_bridge():
    global _mcp_bridge
    if _mcp_bridge is None: _mcp_bridge=MCPBridge()
    return _mcp_bridge
