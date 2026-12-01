"""Shared bounded event log and the bare alert-message presets (models layer).

No Tkinter here: these are pure data / threading constructs consumed by the
view layer (footer log) and controller (alert gate).
"""

from __future__ import annotations

import threading
import time


# Quick presets shown in the main window. Kept bare (no LTR markers) so wire
# format, PRESETS comparison and the alert gate all use the exact text.
PRESETS = (
    "نسخم",
    "power-off",
    "molavi",
)


class AlertLog:
    """Thread-safe bounded event log (latest last)."""

    def __init__(self, limit: int = 200) -> None:
        self._limit = limit
        self._lock = threading.Lock()
        self._entries: list[str] = []

    def add(self, line: str) -> None:
        stamp = time.strftime("%H:%M:%S")
        with self._lock:
            self._entries.append(f"[{stamp}] {line}")
            if len(self._entries) > self._limit:
                del self._entries[: len(self._entries) - self._limit]

    def tail(self, count: int = 30) -> str:
        with self._lock:
            return "\n".join(self._entries[-count:]) or "(idle)"
