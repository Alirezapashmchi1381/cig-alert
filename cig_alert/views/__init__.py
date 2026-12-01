"""Views: Tkinter widget construction, no DB or model/business logic.

Widgets and callbacks only. Business behavior lives in the controller, which
the view receives as callbacks (``on_*``) at construction.
"""

from __future__ import annotations

from .alert_overlay import AlertOverlay
from .app_view import AppView
from .text import _display_text

__all__ = ["AlertOverlay", "AppView", "_display_text"]
