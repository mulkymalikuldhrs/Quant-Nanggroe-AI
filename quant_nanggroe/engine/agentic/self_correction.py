"""Self-correction engine — record, retrieve, and learn from lessons.

Extracted from autonomous.py (2973 lines) for maintainability.
"""
from __future__ import annotations

import json
import logging
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)


class LessonSeverity(str, Enum):
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"
    CRITICAL = "critical"


@dataclass
class Lesson:
    id: str = ""
    category: str = ""
    severity: LessonSeverity = LessonSeverity.INFO
    summary: str = ""
    detail: str = ""
    context: dict[str, Any] = field(default_factory=dict)
    occurred_at: str = ""
    resolved: bool = False
    resolution: str = ""

    def __post_init__(self):
        if not self.id:
            self.id = str(uuid.uuid4())[:12]
        if not self.occurred_at:
            self.occurred_at = datetime.now(timezone.utc).isoformat()


class SelfCorrection:
    """Record, retrieve, and learn from lessons."""

    def __init__(self, lesson_path: str | None = None):
        if lesson_path is None:
            base = Path(__file__).resolve().parent.parent.parent
            self._path = base / "data" / "lessons.json"
        else:
            self._path = Path(lesson_path)
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._lessons: list[Lesson] = []
        self._load()

    def record(self, category: str, summary: str, detail: str = "", severity: LessonSeverity = LessonSeverity.INFO, context: dict[str, Any] | None = None) -> Lesson:
        lesson = Lesson(category=category, severity=severity, summary=summary, detail=detail, context=context or {})
        self._lessons.append(lesson)
        self._save()
        return lesson

    def get_prompt(self, max_lessons: int = 5, severity_min: LessonSeverity = LessonSeverity.WARNING) -> str:
        _SEVERITY_ORDER = {"critical": 4, "error": 3, "warning": 2, "info": 1}
        min_level = _SEVERITY_ORDER.get(severity_min.value, 2)
        unresolved = [lesson for lesson in self._lessons if not lesson.resolved]
        filtered = [lesson for lesson in unresolved if _SEVERITY_ORDER.get(lesson.severity.value if isinstance(lesson.severity, LessonSeverity) else lesson.severity, 1) >= min_level]
        recent = sorted(filtered, key=lambda lesson: lesson.occurred_at, reverse=True)[:max_lessons]
        if not recent:
            return ""
        lines = ["[SELF-CORRECTION: Lessons from previous runs]"]
        for lesson in recent:
            lines.append(f"- [{lesson.severity.value}] {lesson.category}: {lesson.summary}")
            if lesson.detail:
                lines.append(f"  → {lesson.detail[:200]}")
        lines.append("[END LESSONS]")
        return "\n".join(lines)

    def resolve(self, lesson_id: str, resolution: str = "") -> bool:
        for lesson in self._lessons:
            if lesson.id == lesson_id:
                lesson.resolved = True
                lesson.resolution = resolution or "resolved"
                self._save()
                return True
        return False

    def list_lessons(self, category: str | None = None, unresolved_only: bool = False, limit: int = 20) -> list[dict[str, Any]]:
        items = self._lessons
        if category:
            items = [lesson for lesson in items if lesson.category == category]
        if unresolved_only:
            items = [lesson for lesson in items if not lesson.resolved]
        items.sort(key=lambda lesson: lesson.occurred_at, reverse=True)
        return [{"id": lesson.id, "category": lesson.category, "severity": lesson.severity.value if isinstance(lesson.severity, LessonSeverity) else lesson.severity,
                 "summary": lesson.summary, "detail": lesson.detail[:200], "occurred_at": lesson.occurred_at, "resolved": lesson.resolved}
                for lesson in items[:limit]]

    def get_stats(self) -> dict[str, Any]:
        total = len(self._lessons)
        resolved = sum(1 for lesson in self._lessons if lesson.resolved)
        by_category: dict[str, int] = {}
        for lesson in self._lessons:
            by_category[lesson.category] = by_category.get(lesson.category, 0) + 1
        now = datetime.now(timezone.utc)
        sla_breached = 0
        total_cycle_time = 0.0
        cycle_count = 0
        oldest_age_hours = 0.0
        for lesson in self._lessons:
            if not lesson.occurred_at:
                continue
            try:
                occurred = datetime.fromisoformat(lesson.occurred_at)
                age_hours = (now - occurred).total_seconds() / 3600
            except Exception:
                continue
            if not lesson.resolved:
                if age_hours > oldest_age_hours:
                    oldest_age_hours = age_hours
                if age_hours > 24:
                    sla_breached += 1
            if lesson.resolved and lesson.context and 'eval_duration_ms' in lesson.context:
                total_cycle_time += lesson.context.get('eval_duration_ms', 0)
                cycle_count += 1
        avg_cycle_time = total_cycle_time / cycle_count if cycle_count > 0 else 0
        return {
            "total": total, "resolved": resolved, "unresolved": total - resolved,
            "by_category": by_category,
            "sla": {
                "total_breaches": sla_breached,
                "avg_cycle_time_ms": round(avg_cycle_time, 2),
                "resolution_rate": round(resolved / total * 100, 1) if total > 0 else 0.0,
                "unresolved_aging_hours": round(oldest_age_hours, 1),
            },
        }

    def _load(self) -> None:
        if not self._path.exists():
            self._lessons = []
            return
        try:
            raw = json.loads(self._path.read_text(encoding="utf-8"))
            self._lessons = [Lesson(**item) for item in raw]
            for lesson in self._lessons:
                if isinstance(lesson.severity, str):
                    lesson.severity = LessonSeverity(lesson.severity)
        except Exception as exc:
            logger.warning("Failed to load lessons: %s", exc)
            self._lessons = []

    def _save(self) -> None:
        raw = [{"id": lesson.id, "category": lesson.category, "severity": lesson.severity.value if isinstance(lesson.severity, LessonSeverity) else lesson.severity,
                "summary": lesson.summary, "detail": lesson.detail, "context": {**lesson.context, "_sla_tracked": True},
                "occurred_at": lesson.occurred_at, "resolved": lesson.resolved, "resolution": lesson.resolution}
               for lesson in self._lessons]
        self._path.write_text(json.dumps(raw, indent=2, default=str), encoding="utf-8")
