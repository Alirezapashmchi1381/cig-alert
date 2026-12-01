"""cig-alert: P2P emergency desktop alerts over the local network.

Every node is simultaneously a client and a server (UDP 50505) with no central
configuration. Peer discovery is via broadcast heartbeats; alerts are delivered
over broadcast or unicast and surfaced as unmissable red full-screen overlays.

Modules:
    network:      dual-role UDP networking (server loop, client sends, discovery).
    models:       EventPump (event bridge), AlertLog, PRESETS (bare data/logic).
    views:        AppView (main window widgets), AlertOverlay (alert popup).
    controllers:  AppController (behavior: events, mute, ack, send).
    ui:           compatibility facade re-exporting the historical names.
    main:         entry point, composition root, and CLI wiring.
"""

__version__ = "1.0.0"
__all__ = ["__version__"]
