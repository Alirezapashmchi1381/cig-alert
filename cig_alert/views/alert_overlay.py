"""Full-screen alert overlay (view layer). Pure Tkinter widget construction.

No model calls: it receives its content and callbacks and only draws. Sound
playback and desktop notification are presentation concerns, so they live here.
"""

from __future__ import annotations

import subprocess
import threading
import time
import tkinter as tk

from .text import _display_text

_ALERT_RED = "#D32F2F"
_ALERT_DIM = "#400000"
_HEADER_WHITE = "#ffffff"
_ACK_GREEN = "#2ecc71"

_SOUND_SYSTEM_PATHS = (
    "/usr/share/sounds/freedesktop/stereo/message-new-instant.oga",
    "/usr/share/sounds/freedesktop/stereo/bell.oga",
    "/usr/share/sounds/sound-icons/bell-1.wav",
)


class AlertOverlay(tk.Toplevel):
    """Full-screen topmost red alert with looping sound and ack-on-dismiss."""

    _sound_lock = threading.Lock()

    _sound_procs: list[subprocess.Popen] = []

    def __init__(
        self,
        *,
        sender_name: str,
        sender_ip: str,
        message: str,
        timestamp: float,
        alert_id: str,
        on_dismiss,
        on_bell=None,
    ) -> None:
        super().__init__()
        self.alert_id = alert_id
        self.sender_ip = sender_ip
        self._on_dismiss = on_dismiss
        self._on_bell = on_bell
        self._stop_flag = False
        self._flash_id = None
        self._lit = True
        self._configure_window()
        self._build(sender_name, sender_ip, message, timestamp)
        self._schedule_flash()
        self.after(200, self._start_sound)
        self._notify_desktop(sender_name, message)

    # ------------------------------------------------------------ lifecycle

    def _configure_window(self) -> None:
        w = self.winfo_screenwidth()
        h = self.winfo_screenheight()
        self._screen_w = w
        self._screen_h = h
        self.overrideredirect(True)
        self.attributes("-topmost", True)
        try:
            self.attributes("-fullscreen", True)
        except tk.TclError:
            pass  # Not supported; banner covers the screen anyway.
        self.geometry(f"{w}x{h}+0+0")
        self.configure(bg=_ALERT_RED)

    def _build(self, sender_name: str, sender_ip: str, message: str, ts: float) -> None:
        banner = tk.Frame(self, bg=_ALERT_RED)
        banner.pack(fill="x", pady=(int(self.winfo_screenheight() * 0.22), 0))
        self._banner_label = tk.Label(
            banner, text="⚠ EMERGENCY LAN ALERT ⚠", bg=_ALERT_RED,
            fg=_HEADER_WHITE, font=("Helvetica", int(self.winfo_screenwidth() // 38), "bold"),
        )
        self._banner_label.pack(pady=6)

        mid = tk.Frame(self, bg=_ALERT_RED)
        mid.pack(pady=12)
        who = f"{sender_name}" + (f"  ({sender_ip})" if sender_ip else "")
        tk.Label(mid, text=who, bg=_ALERT_RED, fg=_HEADER_WHITE,
                 font=("Helvetica", int(self.winfo_screenwidth() // 55), "bold")).pack(pady=4)
        tk.Label(mid, text=time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(ts)),
                 bg=_ALERT_RED, fg=_HEADER_WHITE,
                 font=("Helvetica", int(self.winfo_screenwidth() // 90))).pack(pady=4)
        tk.Label(mid, text=_display_text(message or "(no message)"), bg=_ALERT_RED,
                 fg=_HEADER_WHITE,
                 font=("Helvetica", min(max(int(self._screen_h * 0.05), 28), 160), "bold"),
                 wraplength=int(self._screen_w * 0.9), justify="center").pack(pady=12)
        ack = tk.Button(
            self, text="✓ ACKNOWLEDGE & DISMISS", command=self.dismiss,
            bg=_ACK_GREEN, fg="#ffffff", activebackground="#27ae60", activeforeground="#ffffff",
            font=("Helvetica", int(self.winfo_screenwidth() // 70), "bold"),
            padx=30, pady=14, cursor="hand2",
        )
        ack.pack(pady=20)
        self.bind_all("<Return>", lambda e: self.dismiss())
        self.bind_all("<Escape>", lambda e: self.dismiss())

        self.lift()
        self.focus_force()
        try:
            self.grab_set()
        except tk.TclError:
            pass

    def _schedule_flash(self) -> None:
        """Blink the entire overlay red<->dim on a single ~550ms source."""
        if not self.winfo_exists():
            return
        self._lit = not self._lit
        bg = _ALERT_RED if self._lit else _ALERT_DIM
        # Toggle the window bg and propagate to every descendant widget so the
        # message label and layout are part of the blink, without moving any
        # geometry (bg-only change => no jitter).
        for w in (self,) + tuple(self.winfo_children()):
            try:
                w.configure(bg=bg)
            except tk.TclError:
                pass
        self._flash_id = self.after(550, self._schedule_flash)

    # --------------------------------------------------------------- sound

    def _start_sound(self) -> None:
        thread = threading.Thread(target=self._sound_loop, daemon=True)
        thread.start()

    def _sound_loop(self) -> None:
        """Loop an audible chime every ~2s until dismissed."""
        while not self._stop_flag:
            if not self._play_once():
                # Fall back to the Tk bell on the main thread (never call Tk
                # from this background thread).
                if self._on_bell is not None:
                    self._on_bell()
            self._stop_sound_wait(2.0)

    def _stop_sound_wait(self, seconds: float) -> None:
        deadline = time.monotonic() + seconds
        while not self._stop_flag and time.monotonic() < deadline:
            time.sleep(0.1)

    def _play_once(self) -> bool:
        """Play one chime with the first available player; True if it started."""
        for tone in _SOUND_SYSTEM_PATHS:
            for player in ("paplay", "canberra-gtk-play", "aplay", "pw-play"):
                cmd = self._player_cmd(player, tone)
                if cmd is None:
                    continue
                try:
                    proc = subprocess.Popen(
                        cmd, stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL,
                    )
                except OSError:
                    continue
                with self._sound_lock:
                    self._sound_procs.append(proc)
                return True
        return False

    @staticmethod
    def _player_cmd(player: str, tone: str) -> list[str] | None:
        if player == "paplay":
            return ["paplay", tone]
        if player == "canberra-gtk-play":
            return ["canberra-gtk-play", "-i", tone]
        if player == "aplay":
            return ["aplay", "-q", tone]
        if player == "pw-play":
            return ["pw-play", tone]
        return None

    def _stop_sound(self) -> None:
        self._stop_flag = True

    def _notify_desktop(self, sender: str, message: str) -> None:
        """Fire a critical desktop notification (Wayland-friendly, best-effort)."""
        try:
            subprocess.Popen(
                ["notify-send", "-u", "critical", f"{sender}: {message}"],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
        except OSError:
            pass  # libnotify not installed: ignore.

    # ------------------------------------------------------------- dismiss

    def dismiss(self) -> None:
        self._stop_flag = True
        with self._sound_lock:
            for proc in self._sound_procs:
                try:
                    if proc.poll() is None:
                        proc.terminate()
                except OSError:
                    pass
            self._sound_procs.clear()
        if self._flash_id is not None:
            try:
                self.after_cancel(self._flash_id)
            except tk.TclError:
                pass
            self._flash_id = None
        self._lit = False
        try:
            self.configure(bg=_ALERT_RED)
        except tk.TclError:
            pass
        try:
            self.grab_release()
        except tk.TclError:
            pass
        try:
            self.destroy()
        except tk.TclError:
            pass
        self._on_dismiss(self)
