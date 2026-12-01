"""Thread-safe event bridge between the network layer and the Tk main loop."""

from __future__ import annotations

import queue


class EventPump:
    """Forward Network events to a Tk main loop thread-safely.

    Called from network threads only; it must never touch Tk itself. It pushes
    ``(name, data)`` tuples onto the caller-supplied ``queue.Queue`` which the
    app's poll loop drains on the main thread.
    """

    def __init__(self, inbox: queue.Queue) -> None:
        self.inbox = inbox

    def __call__(self, name: str, data: dict | None = None) -> None:
        try:
            self.inbox.put_nowait((name, data))
        except queue.Full:
            pass
