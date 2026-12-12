"""Forensic Analysis Engine for QNA."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import numpy as np


@dataclass
class ForensicFinding:
    type: str
    severity: str
    description: str
    confidence: float
    evidence: list[str] = field(default_factory=list)
    recommendation: str = "INVESTIGATE"

class ForensicAnalyzer:
    """Complete forensic analysis engine."""
    
    def __init__(self):
        self.findings: list[ForensicFinding] = []
        self.baseline_established = False
    
    def detect_anomalies(self, data: np.ndarray, threshold: float = 2.5) -> list[dict]:
        """Detect statistical anomalies using z-score."""
        anomalies = []
        mean = np.mean(data)
        std = np.std(data)
        if std == 0:
            return anomalies
        z_scores = np.abs((data - mean) / std)
        for i, z in enumerate(z_scores):
            if z > threshold:
                anomalies.append({"index": i, "z_score": round(z, 3), "value": data[i]})
        return anomalies
    
    def detect_market_manipulation(self, order_flow: dict) -> list[ForensicFinding]:
        """Detect potential market manipulation patterns."""
        findings = []
        volume = order_flow.get("volume", [])
        if len(volume) > 10:
            cancel_ratio = order_flow.get("cancel_ratio", 0)
            if cancel_ratio > 0.7:
                findings.append(ForensicFinding(
                    type="SPOOFING", severity="HIGH",
                    description=f"High cancel ratio: {cancel_ratio:.2f}",
                    confidence=0.85, evidence=["cancel_ratio > 0.7"]
                ))
            if order_flow.get("layer_count", 0) > 5:
                findings.append(ForensicFinding(
                    type="LAYERING", severity="HIGH",
                    description="Multiple price levels detected",
                    confidence=0.8, evidence=["layer_count > 5"]
                ))
            if order_flow.get("wash_trade_ratio", 0) > 0.3:
                findings.append(ForensicFinding(
                    type="WASH_TRADING", severity="CRITICAL",
                    description="Suspicious self-trading pattern",
                    confidence=0.9, evidence=["wash_trade_ratio > 0.3"]
                ))
        return findings
    
    def data_forensics(self, data_source: str, data: list) -> ForensicFinding | None:
        """Perform data forensics on a data source."""
        if not data:
            return ForensicFinding(
                type="DATA_INTEGRITY", severity="CRITICAL",
                description="Empty data source detected",
                confidence=1.0, evidence=["data_length == 0"],
                recommendation="RESTORE_FROM_BACKUP"
            )
        timestamps = [d.get("timestamp", 0) for d in data if isinstance(d, dict)]
        if len(timestamps) > 1:
            gaps = [timestamps[i+1] - timestamps[i] for i in range(len(timestamps)-1)]
            avg_gap = np.mean(gaps) if gaps else 0
            max_gap = max(gaps) if gaps else 0
            if max_gap > avg_gap * 3:
                return ForensicFinding(
                    type="DATA_GAP", severity="MEDIUM",
                    description=f"Data gap detected: max_gap={max_gap:.0f}, avg_gap={avg_gap:.0f}",
                    confidence=0.75, evidence=["max_gap > 3 * avg_gap"]
                )
        return None
    
    def analyze(self, market_data: dict) -> list[ForensicFinding]:
        """Complete forensic analysis."""
        self.findings = []
        if "prices" in market_data:
            prices = np.array(market_data["prices"])
            anomalies = self.detect_anomalies(prices)
            for a in anomalies:
                self.findings.append(ForensicFinding(
                    type="PRICE_ANOMALY", severity="MEDIUM",
                    description=f"Anomaly at index {a['index']}: z={a['z_score']}",
                    confidence=0.7, evidence=["z_score > 2.5"]
                ))
        if "order_flow" in market_data:
            manipulation = self.detect_market_manipulation(market_data["order_flow"])
            self.findings.extend(manipulation)
        if "data_source" in market_data:
            integrity = self.data_forensics(market_data["data_source"], market_data.get("data", []))
            if integrity:
                self.findings.append(integrity)
        return self.findings
    
    def get_report(self) -> dict:
        """Get forensic report summary."""
        severities = {}
        for f in self.findings:
            sev = f.severity
            severities[sev] = severities.get(sev, 0) + 1
        return {
            "total_findings": len(self.findings),
            "severity_breakdown": severities,
            "risk_level": "CRITICAL" if severities.get("CRITICAL", 0) > 0 else "HIGH" if severities.get("HIGH", 0) > 0 else "MODERATE" if severities.get("MEDIUM", 0) > 0 else "CLEAN",
            "recommendation": "INVESTIGATE" if self.findings else "CLEAR"
        }
