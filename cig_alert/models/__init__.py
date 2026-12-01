"""Models: data and business logic with no HTTP, UI, or Tkinter code.

Consumed by the view (``AlertLog`` for the footer, ``PRESETS`` for buttons)
and the controller (``EventPump`` as the network bridge, ``PRESETS`` for the
alert gate, ``AlertLog`` for logging).
"""

from __future__ import annotations

from .alert_log import AlertLog, PRESETS
from .events import EventPump

__all__ = ["AlertLog", "PRESETS", "EventPump"]
