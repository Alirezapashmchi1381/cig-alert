"""Entry point for cig-alert.

Wires the Network (dual-role UDP) to the Tkinter App via a thread-safe event
queue and supports a ``--minimized`` flag for background autostart.
"""

from __future__ import annotations

import argparse
import platform
import sys
import tkinter as tk

# Allow running directly as a script (`python3 cig_alert/main.py`), where the
# parent package is not on sys.path.
if __package__ in (None, ""):
    sys.path.insert(0, __file__.rsplit("/", 2)[0])

from cig_alert.network import Network
from cig_alert.ui import App
from cig_alert.models.events import EventPump

PORT_LABEL = "UDP 50505"


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="cig-alert",
        description="Zero-config P2P emergency alerts over the local network.",
    )
    parser.add_argument(
        "--minimized", action="store_true",
        help="Start the main window minimized to the background (for autostart).",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)

    root = tk.Tk()
    root.withdraw()

    inbox = _make_queue()
    pump = EventPump(inbox)

    node_name = platform.node()
    network = Network(node_name=node_name, on_event=pump)
    try:
        network.start()
    except Exception as exc:
        print(f"cig-alert: failed to start networking: {exc}", file=sys.stderr)
        root.destroy()
        return 1

    app = App(root, network, inbox=inbox, start_minimized=args.minimized)
    app.set_pump(pump)
    if not args.minimized:
        # Show the control window for an interactive launch (App withdraws when
        # running minimized, so leave the default visible state otherwise).
        try:
            root.deiconify()
            root.lift()
        except tk.TclError:
            pass
    root.mainloop()
    return 0


def _make_queue():
    import queue as _queue
    return _queue.Queue()


if __name__ == "__main__":
    raise SystemExit(main())
