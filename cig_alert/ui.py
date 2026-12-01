"""Compatibility facade for cig-alert's UI layer.

The app has been restructured into models/ views/ and controllers/. This module
re-exports the historically `cig_alert.ui` names so existing importers and the
test suite keep working unmodified:

    App           -> AppController (controllers.alert_controller)
    AlertOverlay  -> AlertOverlay (views.alert_overlay)
    EventPump     -> EventPump    (models.events)
    AlertLog      -> AlertLog     (models.alert_log)
    PRESETS       -> PRESETS      (models.alert_log)
    _display_text -> _display_text (views.text)
"""

from __future__ import annotations

from .controllers.alert_controller import App as App
from .models.alert_log import PRESETS as PRESETS
from .models.alert_log import AlertLog as AlertLog
from .models.events import EventPump as EventPump
from .views.alert_overlay import AlertOverlay as AlertOverlay
from .views.text import _display_text as _display_text

__all__ = [
    "App",
    "AlertLog",
    "AlertOverlay",
    "EventPump",
    "PRESETS",
    "_display_text",
]
