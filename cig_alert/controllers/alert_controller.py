"""Main controller: behavior for cig-alert's Tkinter app.

Mediates between the network model, the view, and the models. No widget
construction; the view wires buttons to these callbacks. Holds a ``tk.Tk``
reference only to schedule the poll loop (``after``) and ring the bell.
"""

from __future__ import annotations

import platform
import queue
import time
import tkinter as tk

from ..models import AlertLog, PRESETS
from ..views import AppView


EVENT_POLL_MS = 100

_STATUS_ONLINE = "• ONLINE"
_STATUS_OFFLINE = "• OFFLINE"
_ACK_GREEN = "#2ecc71"
_MAX_OVERLAYS = 3


class AppController:
    """Top-level control logic: peer list, composer, events, mute, ack."""

    HOST_LABEL_PORT = 50505

    def __init__(self, root: tk.Tk, network, *, inbox: queue.Queue | None = None,
                 start_minimized: bool = False) -> None:
        self.root = root
        self.network = network
        self.inbox: queue.Queue = inbox if inbox is not None else queue.Queue(maxsize=0)
        self.log = AlertLog()
        self._overlays: dict[str, AlertOverlay] = {}
        self._ip: str | None = None
        self._ip_ts: float = 0.0
        # Deadline (time.monotonic) until which inbound alerts are suppressed
        # after the user acknowledges/dismisses one. 0.0 = not muted.
        self._mute_until: float = 0.0

        self.view = AppView(
            root,
            on_broadcast=self._broadcast_alert,
            on_send_selected=self._send_selected,
            on_use_preset=self._use_preset,
            on_close=self._on_close,
        )
        # Some discovery events may have fired before the controller was wired
        # to the live Network pump; seed from the current peer snapshot so the
        # list is not empty until the next heartbeat (up to ~5s later).
        self._on_peers()
        self._loop()
        if start_minimized:
            self.view.withdraw()

    def set_pump(self, pump) -> None:
        """Attach the live network pump (owned by the composition root)."""
        try:
            self.network.on_event = pump
        except Exception:
            pass

    # -------------------------------------------------------------- actions

    def _use_preset(self, text: str) -> None:
        self.view.set_peer_message(text)

    def _broadcast_alert(self) -> None:
        msg = self.view.current_message()
        if not msg:
            self.log.add("No message to send.")
            self._refresh_log()
            return
        self.log.add("Broadcasting alert to ALL nodes.")
        try:
            self.network.broadcast_alert(msg)
            self.log.add("Alert sent to all nodes.")
        except Exception as exc:
            self.log.add(f"Failed to broadcast: {exc}")
        self._refresh_log()

    def _send_selected(self) -> None:
        ip = self.view.peer_index_of_selection()
        if ip is None:
            self.view.show_warning("Send to Selected", "pick one node at least")
            self._refresh_log()
            return
        msg = self.view.current_message()
        if not msg:
            self.log.add("No message to send.")
            self._refresh_log()
            return
        self.log.add(f"Sending alert to {ip}.")
        try:
            self.network.send_alert(ip, msg)
            self.log.add(f"Alert sent to {ip}.")
        except Exception as exc:
            self.log.add(f"Failed to send: {exc}")
        self._refresh_log()

    # ------------------------------------------------------------ peer view

    def _on_peers(self) -> None:
        self.view.populate_peers(self.network.peers())

    # -------------------------------------------------------------- events

    def _loop(self) -> None:
        self._drain_queue()
        try:
            self._refresh_header()
        except tk.TclError:
            pass
        if self.root.winfo_exists():
            self.root.after(EVENT_POLL_MS, self._loop)

    def _drain_queue(self) -> None:
        try:
            while True:
                name, data = self.inbox.get_nowait()
                if name == "peers_updated":
                    self._on_peers()
                elif name == "alert_received":
                    self._on_alert(data)
                elif name == "ack_received":
                    self._on_ack(data)
                elif name == "network_error":
                    self._on_error(data)
        except queue.Empty:
            pass

    def _on_alert(self, data: dict) -> None:
        if data["id"] in self._overlays:
            return  # Already shown (dedup).
        if data["message"] not in PRESETS:
            # Only the three preset alert messages raise the full-screen
            # overlay. Log anything else so it is not silently lost.
            self.log.add(f"ALERT from {data['sender_name']} ({data['sender_ip']}): "
                         f"{data['message'] or '(no message)'}")
            return
        if self._muted():
            return  # Dormant 5-min mute after a dismiss; still acked by sender.
        # Cap concurrent fullscreen overlays to a small bound so a burst of
        # distinct-id alert packets cannot stack overlays / runaway memory.
        while len(self._overlays) >= _MAX_OVERLAYS:
            oldest_id = next(iter(self._overlays))
            oldest = self._overlays.pop(oldest_id, None)
            if oldest is not None:
                # Evicted for the cap: tear down its blink loop + window so no
                # blinking topmost overlay leaks (do NOT ack the sender here).
                oldest._stop_flag = True
                if oldest._flash_id is not None:
                    try:
                        oldest.after_cancel(oldest._flash_id)
                    except tk.TclError:
                        pass
                    oldest._flash_id = None
                try:
                    oldest.destroy()
                except tk.TclError:
                    pass
        self.log.add(f"ALERT from {data['sender_name']} ({data['sender_ip']}): "
                     f"{data['message'] or '(no message)'}")
        # Resolve the overlay class through the ui facade at call time so the
        # gateway tests, which patch ui.AlertOverlay, see their mock.
        from cig_alert.ui import AlertOverlay
        overlay = AlertOverlay(
            sender_name=data["sender_name"],
            sender_ip=data["sender_ip"],
            message=data["message"],
            timestamp=data["timestamp"],
            alert_id=data["id"],
            on_dismiss=self._acknowledge,
            on_bell=lambda: self.root.after(0, self.root.bell),
        )
        self._overlays[data["id"]] = overlay
        self._refresh_log()

    def _on_ack(self, data: dict) -> None:
        self.log.add(f"ACK from {data['ack_from']} ({data['ack_ip']}) "
                     f"for alert {data['alert_id'][:8]}")
        self._refresh_log()

    def _on_error(self, data: dict) -> None:
        message = (data or {}).get("message", "Unknown network error") if isinstance(data, dict) \
            else "Unknown network error"
        self.log.add(f"Network error: {message}")
        self._refresh_log()

    def _acknowledge(self, overlay) -> None:
        # User dismissed/acknowledged: arm the 5-minute mute so no inbound
        # alert is presented until it lapses. The outbound ack below still runs.
        self._arm_mute()
        alert_id = overlay.alert_id
        if alert_id in self._overlays:
            del self._overlays[alert_id]
        # Send the ack back to the alert's sender so their UI shows delivery.
        sender_ip = getattr(overlay, "sender_ip", None)
        if sender_ip:
            try:
                self.network.send_ack(sender_ip, alert_id)
                self.log.add(f"Acknowledged and acked {sender_ip}.")
            except Exception as exc:
                self.log.add(f"Ack failed for {sender_ip}: {exc}")
        else:
            self.log.add("Alert acknowledged (no sender IP for ack).")
        self._refresh_log()

    def _arm_mute(self, seconds: float = 300.0) -> None:
        # Each dismiss re-anchors a fresh window. All UI state is
        # Tk-main-thread-only, so no locking is needed.
        self._mute_until = time.monotonic() + seconds

    def _muted(self) -> bool:
        return time.monotonic() < self._mute_until

    # ------------------------------------------------------------ header

    def _refresh_header(self) -> None:
        ip = self._cached_ip()
        node = getattr(self.network, "node_name", platform.node())
        self.view.set_header(f"{node}  |  {ip or 'no network'}  |  UDP 50505")
        running = self._is_listening()
        if running:
            self.view.set_status(_STATUS_ONLINE, _ACK_GREEN)
        else:
            self.view.set_status(_STATUS_OFFLINE, "#e74c3c")

    def _cached_ip(self) -> str:
        # local_ip() opens a UDP connection; avoid calling it every 100ms poll.
        now = time.monotonic()
        if self._ip is None or (now - self._ip_ts) > 30.0:
            try:
                self._ip = self._network_ip()
            except Exception:
                self._ip = ""
            self._ip_ts = now
        return self._ip

    def _network_ip(self) -> str:
        from cig_alert.network import local_ip
        return local_ip() or ""

    def _is_listening(self) -> bool:
        running = getattr(self.network, "_running_threads", None)
        return bool(running and running())

    def _refresh_log(self) -> None:
        self.view.set_log(self.log.tail())

    # -------------------------------------------------------------- window

    def _on_close(self) -> None:
        from tkinter import messagebox
        answer = messagebox.askyesno(
            "Keep listening?",
            "Quit cig-alert? The node will stop listening for incoming alerts.\n"
            "Choose No to keep it running in the background.",
            default="no",
        )
        if not answer:
            self.view.withdraw()
            return
        self.network.stop()
        self.root.destroy()


# Backward-compatible name: historically the top-level control window was `App`.
App = AppController
