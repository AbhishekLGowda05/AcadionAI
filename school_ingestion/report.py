"""
Ingestion report builder.

Accumulates results across pipeline phases and produces a JSON-serialisable report.
"""

from __future__ import annotations

import time
from datetime import datetime, timezone
from typing import Any


class IngestionReport:
    """Builds a structured JSON report for a school ingestion run."""

    def __init__(self) -> None:
        self._start = time.monotonic()
        self.school_id: int | None = None
        self.status: str = "running"
        self.phases: dict[str, Any] = {}
        self.warnings: list[str] = []
        self.errors: list[str] = []

    def set_phase(self, name: str, data: dict[str, Any]) -> None:
        self.phases[name] = data

    def add_phase_warning(self, name: str, message: str) -> None:
        if name not in self.phases:
            self.phases[name] = {}
        if "warnings" not in self.phases[name]:
            self.phases[name]["warnings"] = []
        self.phases[name]["warnings"].append(message)

    def warn(self, message: str) -> None:
        self.warnings.append(message)

    def error(self, message: str) -> None:
        self.errors.append(message)

    def finalize(self) -> dict[str, Any]:
        elapsed = round(time.monotonic() - self._start, 2)
        self.status = "completed" if not self.errors else "completed_with_errors"
        return {
            "school_id": self.school_id,
            "status": self.status,
            "duration_seconds": elapsed,
            "completed_at": datetime.now(timezone.utc).isoformat(),
            "phases": self.phases,
            "warnings": self.warnings,
            "errors": self.errors,
        }
