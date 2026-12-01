"""Dual-role peer-to-peer UDP networking for cig-alert.

Every node binds ``0.0.0.0:50505`` and both serves (receives heartbeats, alerts
and acks) and sends (broadcast/unicast heartbeats and alerts). The wire protocol
is a JSON envelope (see ``packet``). Incoming network data is handed to the UI
strictly through a ``queue.Queue`` so Tkinter methods are never called from
network threads (see the ``on_event`` callback contract).

Threading model:
    - ``start()`` spawns one daemon ``server`` thread (receive loop) and one
      daemon ``heartbeat`` thread (periodic discovery broadcast). Neither ever
      touches Tkinter; both push events onto the caller-supplied queue.
    - All mutable peer state is guarded by a ``threading.Lock``.
"""

from __future__ import annotations

import json
import queue
import socket
import threading
import time
from collections import deque
import uuid


HOST = "0.0.0.0"
PORT = 50505
BROADCAST_ADDR = "255.255.255.255"

_HEARTBEAT_INTERVAL = 5.0
_PRUNE_TIMEOUT = 15.0
_ALERT_BURSTS = 3
_BURST_DELAY = 0.05
_SEEN_CAPACITY = 512
_DEDUP_WINDOW = 60.0
_ACK_TTL = 60.0
# Limit distinct alerts a single sender may raise per rolling window, so a LAN
# forgery stream of unique-id alerts cannot stack full-screen overlays.
_SENDER_ALERT_WINDOW = 5.0
_SENDER_ALERT_MAX = 5

#: Reserved event types consumed by the UI event pump.
EVT_PEERS = "peers_updated"
EVT_ALERT = "alert_received"
EVT_ACK = "ack_received"
EVT_ERROR = "network_error"


def local_ip() -> str | None:
    """Best-effort local LAN IPv4 address via a throwaway UDP socket."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        try:
            sock.connect(("8.8.8.8", 80))
        except OSError:
            sock.connect(("10.255.255.255", 1))
        addr = sock.getsockname()[0]
    except OSError:
        return None
    finally:
        sock.close()
    return addr


class Network:
    """Thread-safe peer-to-peer transport with discovery, alerts and acks.

    The ``on_event`` callable is invoked from network threads with a single
    string argument ``name`` and a data dict. It MUST only push into the UI
    event queue and never call Tkinter directly.
    """

    def __init__(self, node_name: str, on_event) -> None:
        self.node_id = str(uuid.uuid4())
        self.node_name = node_name
        self.on_event = on_event

        self._lock = threading.Lock()
        self._peers: dict[str, dict] = {}  # sender_id -> {name, ip, last_seen}
        self._seen: dict[str, float] = {}  # alert id -> first-seen timestamp
        self._ack_waiters = {}  # alert id -> (Queue, created_ts)
        self._alert_stamps = {}  # sender_id -> deque of recent alert arrival times
        self._alert_stamps_lock = threading.Lock()

        self.broadcast_sock: socket.socket | None = None
        self.server_sock: socket.socket | None = None
        self._running = threading.Event()
        self._threads: list[threading.Thread] = []

    # ------------------------------------------------------------------ life

    def start(self) -> None:
        if self._running.is_set():
            return
        self._running.set()
        self._setup_sockets()
        server = threading.Thread(target=self._server_loop, name="cig-alert-server", daemon=True)
        hb = threading.Thread(target=self._heartbeat_loop, name="cig-alert-heartbeat", daemon=True)
        self._threads = [server, hb]
        server.start()
        hb.start()

    def _setup_sockets(self) -> None:
        self.server_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.server_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.server_sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        try:
            self.server_sock.bind((HOST, PORT))
        except OSError:
            # Port already in use by another instance of this app; keep the
            # broadcast sender usable even if this receiver cannot bind.
            self.server_sock = None

        self.broadcast_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.broadcast_sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        self.broadcast_sock.settimeout(0.05)

    def stop(self) -> None:
        self._running.clear()
        for sock in (self.server_sock, self.broadcast_sock):
            if sock is not None:
                try:
                    sock.close()
                except OSError:
                    pass

    def _running_threads(self) -> bool:
        # Any server thread still alive means we listen for incoming alerts, so
        # a "running" indicator can reflect live listening even while sending.
        server = self._threads[0] if self._threads else None
        return bool(server and server.is_alive())

    # ------------------------------------------------------------- peer view

    def peers(self) -> list[tuple[str, str]]:
        """Snapshot of live peers as ``[(hostname, ip), ...]`` sorted by name."""
        with self._lock:
            return sorted(
                ((p["name"], p["ip"]) for p in self._peers.values()),
                key=lambda pair: pair[0].casefold(),
            )

    def _touch_peer(self, sender_id: str, name: str, ip: str) -> None:
        with self._lock:
            self._peers[sender_id] = {"name": name, "ip": ip, "last_seen": time.time()}

    def _prune(self) -> None:
        cutoff = time.time() - _PRUNE_TIMEOUT
        with self._lock:
            stale = [sid for sid, p in self._peers.items() if p["last_seen"] < cutoff]
            for sid in stale:
                del self._peers[sid]
            # Evict long-unacked alert waiters so _ack_waiters stays bounded on
            # a long-running node even when acks never arrive.
            ack_cutoff = time.time() - _ACK_TTL
            for sid in [a for a, (_, ts) in self._ack_waiters.items() if ts < ack_cutoff]:
                del self._ack_waiters[sid]

    # ----------------------------------------------------------- packet wire

    def _packet(self, ptype: str, message: str = "", target_id: str = "") -> dict:
        return {
            "id": str(uuid.uuid4()),
            "type": ptype,
            "sender_id": self.node_id,
            "sender_name": self.node_name,
            "message": message,
            "timestamp": time.time(),
        }

    def _encode(self, payload: dict) -> bytes:
        return json.dumps(payload, ensure_ascii=False).encode("utf-8")

    # ------------------------------------------------------------------ send

    def broadcast_alert(self, message: str) -> str:
        """Deliver an alert to all reachable peers. Returns the sent alert id."""
        payload = self._packet("alert", message=message)
        self._watch_ack(payload)
        for _ in range(_ALERT_BURSTS):
            self._fire(payload)
            time.sleep(_BURST_DELAY)
        return payload["id"]

    def send_alert(self, target_ip: str, message: str) -> str:
        """Deliver an alert unicast to a single peer IP. Returns the sent alert id."""
        payload = self._packet("alert", message=message)
        self._watch_ack(payload)
        for _ in range(_ALERT_BURSTS):
            self._send_to(payload, target_ip)
            time.sleep(_BURST_DELAY)
        return payload["id"]

    def _watch_ack(self, payload: dict) -> None:
        # Track that we await an ack for this alert so the sender UI can show
        # delivery/acknowledgment status when it arrives.
        with self._lock:
            self._ack_waiters[payload["id"]] = (queue.Queue(maxsize=1), payload["timestamp"])

    def send_ack(self, target_ip: str, for_alert_id: str) -> None:
        """Acknowledge receipt of an alert back to its sender."""
        payload = self._packet("ack", message=for_alert_id)
        self._send_to(payload, target_ip)

    def send_heartbeat(self) -> None:
        payload = self._packet("heartbeat")
        self._fire(payload)

    def _fire(self, payload: dict) -> None:
        """Best-effort broadcast to 255.255.255.255, then subnet broadcast."""
        raw = self._encode(payload)
        targets = {BROADCAST_ADDR}
        ip = local_ip()
        if ip:
            dot = ip.rfind(".")
            if dot != -1:
                targets.add(f"{ip[:dot + 1]}255")
        for target in targets:
            if self.broadcast_sock is not None:
                try:
                    self.broadcast_sock.sendto(raw, (target, PORT))
                except OSError:
                    continue

    def _send_to(self, payload: dict, target_ip: str) -> None:
        raw = self._encode(payload)
        if self.broadcast_sock is not None:
            try:
                self.broadcast_sock.sendto(raw, (target_ip, PORT))
            except OSError:
                pass

    # -------------------------------------------------------------- receiving

    def _server_loop(self) -> None:
        if self.server_sock is None:
            self._emit(EVT_ERROR, "Unable to bind/listen on UDP 50505")
            return
        last_prune = time.time()
        while self._running.is_set():
            try:
                data, addr = self.server_sock.recvfrom(65535)
            except OSError:
                if self._running.is_set():
                    continue
                break
            self._handle(data, addr)
            now = time.time()
            if now - last_prune > _PRUNE_TIMEOUT:
                self._prune()
                last_prune = now

    def _handle(self, data: bytes, addr: tuple) -> None:
        try:
            payload = json.loads(data.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            return
        if not isinstance(payload, dict):
            return
        sender_id = payload.get("sender_id")
        if not sender_id or sender_id == self.node_id:
            return  # Ignore packets originating from self.
        ptype = payload.get("type")
        ip = addr[0]
        name = str(payload.get("sender_name", "unknown"))

        if ptype == "heartbeat":
            self._touch_peer(sender_id, name, ip)
            self._emit(EVT_PEERS)
        elif ptype == "alert":
            self._touch_peer(sender_id, name, ip)
            alert_id = payload.get("id")
            if self._is_new(alert_id) and self._allowed_alert(sender_id):
                self._emit(EVT_ALERT, {
                    "id": alert_id,
                    "sender_id": sender_id,
                    "sender_name": name,
                    "sender_ip": ip,
                    "message": payload.get("message", ""),
                    "timestamp": payload.get("timestamp", time.time()),
                })
        elif ptype == "ack":
            alert_id = payload.get("message", "")
            name = str(payload.get("sender_name", "unknown"))
            with self._lock:
                waiter_entry = self._ack_waiters.pop(alert_id, None)
            if waiter_entry is not None:
                try:
                    waiter_entry[0].put_nowait(name)
                except queue.Full:
                    pass
            # Surface ack to the UI regardless of whether a waiter was
            # registered, so the sender's log always records it.
            self._emit(EVT_ACK, {
                "alert_id": alert_id,
                "ack_from": name,
                "ack_ip": ip,
            })

    def _allowed_alert(self, sender_id: str) -> bool:
        """Per-sender rate-limit: cap distinct alerts within a short window."""
        now = time.time()
        with self._alert_stamps_lock:
            stamps = self._alert_stamps.setdefault(sender_id, deque())
            while stamps and stamps[0] < now - _SENDER_ALERT_WINDOW:
                stamps.popleft()
            if len(stamps) >= _SENDER_ALERT_MAX:
                return False
            stamps.append(now)
            if len(self._alert_stamps) > 256:
                cutoff = now - _SENDER_ALERT_WINDOW
                for sid in [s for s, q in self._alert_stamps.items()
                            if not q or q[-1] < cutoff]:
                    del self._alert_stamps[sid]
            return True

    def _is_new(self, alert_id) -> bool:
        """Dedupe: bounded set of seen alert ids with a sliding time window."""
        if not alert_id:
            return False
        now = time.time()
        with self._lock:
            if alert_id in self._seen:
                return False
            self._seen[alert_id] = now
            if len(self._seen) > _SEEN_CAPACITY:
                cutoff = now - _DEDUP_WINDOW
                for old_id in [a for a, ts in self._seen.items() if ts < cutoff]:
                    del self._seen[old_id]
                if len(self._seen) > _SEEN_CAPACITY:
                    # Still over budget: drop oldest entries.
                    for old_id in \
                            list(self._seen.keys())[:len(self._seen) - (_SEEN_CAPACITY // 2)]:
                        del self._seen[old_id]
        return True

    def wait_for_ack(self, alert_id: str, timeout: float = 10.0) -> str | None:
        """Block the calling thread for an ack name; evicts stale waiters."""
        now = time.time()
        with self._lock:
            # Prune long-unacked alerts so _ack_waiters cannot grow unbounded on
            # a long-running node when acks never arrive.
            cutoff = now - 60.0
            for sid in [a for a, (_, ts) in self._ack_waiters.items() if ts < cutoff]:
                del self._ack_waiters[sid]
            waiter_entry = self._ack_waiters.pop(alert_id, None)
        if waiter_entry is None:
            return None
        try:
            return waiter_entry[0].get(timeout=timeout)
        except queue.Empty:
            return None

    # ---------------------------------------------------------------- events

    def _emit(self, name: str, data: dict | None = None) -> None:
        try:
            self.on_event(name, data)
        except Exception:
            # A dead/busy queue must never kill a network thread.
            pass

    def _heartbeat_loop(self) -> None:
        while self._running.is_set():
            self.send_heartbeat()
            self._running.wait(_HEARTBEAT_INTERVAL)
