"""Main control window widgets (view layer). Pure Tkinter widget building.

No model or network calls: this class only constructs and lays out widgets and
exposes commanded UI reads/writes. The controller owns behavior and wires the
buttons to itself.
"""

from __future__ import annotations

import tkinter as tk

from ..models import PRESETS
from .text import _bare_text, _display_text

_BG = "#1e1e2e"
_FG = "#e6e6e6"
_STATUS_OFFLINE = "• OFFLINE"
_ALERT_RED = "#D32F2F"
_ACK_GREEN = "#2ecc71"


class AppView:
    """Builds the main window widget tree; no business logic."""

    def __init__(self, root: tk.Tk, *, on_broadcast, on_send_selected,
                 on_use_preset, on_close) -> None:
        self.root = root
        self._on_broadcast = on_broadcast
        self._on_send_selected = on_send_selected
        self._on_use_preset = on_use_preset
        self._on_close = on_close
        self._peer_index: list[str] = []
        self._build_main_window()

    # ------------------------------------------------------------ window

    def _build_main_window(self) -> None:
        self.root.title("cig-alert — P2P Emergency Alerts")
        self.root.configure(bg=_BG)
        self.root.geometry("620x620")

        self._header = tk.Label(
            self.root, text="", bg=_BG, fg=_FG, justify="left", anchor="w",
            font=("Helvetica", 11),
        )
        self._header.pack(fill="x", padx=12, pady=(12, 4))

        self._status = tk.Label(self.root, text=_STATUS_OFFLINE, bg=_BG,
                                fg="#e74c3c", font=("Helvetica", 10, "bold"))
        self._status.pack(anchor="w", padx=12)

        peers_frame = tk.Frame(self.root, bg=_BG)
        peers_frame.pack(fill="both", expand=True, padx=12, pady=8)
        tk.Label(peers_frame, text="Online LAN peers:", bg=_BG, fg=_FG,
                 font=("Helvetica", 10, "bold")).pack(anchor="w")
        self.peer_list = tk.Listbox(
            peers_frame, bg="#2b2b3d", fg=_FG, selectbackground="#40405a",
            activestyle="none", height=7, font=("Helvetica", 10),
        )
        self.peer_list.pack(fill="both", expand=True, pady=(4, 4))
        self.populate_peers([])

        input_frame = tk.Frame(self.root, bg=_BG)
        input_frame.pack(fill="both", padx=12, pady=(4, 8))
        tk.Label(input_frame, text="Alert message:", bg=_BG, fg=_FG,
                 font=("Helvetica", 10, "bold")).pack(anchor="w")
        self.entry = tk.Text(input_frame, height=4, bg="#2b2b3d", fg=_FG,
                             insertbackground=_FG, wrap="word", font=("Helvetica", 10),
                             state="disabled")
        self.entry.pack(fill="x", pady=(4, 6))

        presets = tk.Frame(input_frame, bg=_BG)
        presets.pack(fill="x", pady=(0, 6))
        for text in PRESETS:
            tk.Button(
                presets, text=_display_text(text), command=lambda t=text: self._on_use_preset(t),
                bg="#3b3b4f", fg=_FG, activebackground="#4b4b63",
                activeforeground=_FG, relief="flat", padx=8, pady=4,
                cursor="hand2", font=("Helvetica", 9),
            ).pack(side="left", padx=(0, 6))

        buttons = tk.Frame(input_frame, bg=_BG)
        buttons.pack(fill="x", pady=(6, 4))
        self.all_btn = tk.Button(
            buttons, text="SEND ALERT TO ALL NODES", command=self._on_broadcast,
            bg=_ALERT_RED, fg="#ffffff", activebackground="#b71c1c",
            activeforeground="#ffffff", relief="flat", padx=12, pady=10,
            font=("Helvetica", 12, "bold"), cursor="hand2",
        )
        self.all_btn.pack(side="left", expand=True, fill="x", padx=(0, 6))
        self.sel_btn = tk.Button(
            buttons, text="Send to Selected Node", command=self._on_send_selected,
            bg="#3b3b4f", fg=_FG, activebackground="#4b4b63", activeforeground=_FG,
            relief="flat", padx=12, pady=10, font=("Helvetica", 11), cursor="hand2",
        )
        self.sel_btn.pack(side="left", expand=True, fill="x")

        self._logbox = tk.Text(
            self.root, height=7, bg="#2b2b3d", fg=_FG, state="disabled",
            wrap="word", font=("Helvetica", 9),
        )
        self._logbox.pack(fill="x", padx=12, pady=(4, 12))

        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    # ------------------------------------------------------------ helpers

    def populate_peers(self, peers: list) -> None:
        """Replace the peer list; ``i``-th row maps to ``self.peer_index[i]``."""
        self.peer_list.delete(0, "end")
        self._peer_index = []
        for name, ip in peers:
            self._peer_index.append(ip)
            self.peer_list.insert("end", f"{name} — {ip}")
        if not peers:
            self.peer_list.insert("end", "(no peers discovered yet)")

    def peer_index_of_selection(self) -> str | None:
        """IP of the first selected row, or None if nothing is selected."""
        sel = self.peer_list.curselection()
        if not sel:
            return None
        return self._peer_index[sel[0]]

    def current_message(self) -> str:
        return _bare_text(self.entry.get("1.0", "end").strip())

    def set_peer_message(self, text: str) -> None:
        self.entry.configure(state="normal")
        self.entry.delete("1.0", "end")
        # Embed LTR markers so an RTL preset like "نسخم" renders left-to-right
        # inside this read-only Text widget; _bare_text in current_message keeps
        # the stored/sent byte sequence bare of U+202A/U+202C.
        self.entry.insert("1.0", _display_text(text))
        self.entry.configure(state="disabled")

    def set_header(self, text: str) -> None:
        self._header.configure(text=text)

    def set_status(self, text: str, fg: str) -> None:
        self._status.configure(text=text, fg=fg)

    def set_log(self, text: str) -> None:
        self._logbox.configure(state="normal")
        self._logbox.delete("1.0", "end")
        self._logbox.insert("1.0", _display_text(text))
        self._logbox.configure(state="disabled")
        self._logbox.see("end")

    def show_warning(self, title: str, message: str) -> None:
        from tkinter import messagebox
        messagebox.showwarning(title, message)

    def withdraw(self) -> None:
        try:
            self.root.withdraw()
        except tk.TclError:
            pass
