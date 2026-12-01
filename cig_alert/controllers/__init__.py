"""Controllers: request handlers / behavior mediators, no widget construction.

``AppController`` receives events from the network model, drives the models
(mute, log), and commands the view. It never builds widgets; the view injects
its own callbacks.
"""

from __future__ import annotations

from .alert_controller import App, AppController

__all__ = ["App", "AppController"]
