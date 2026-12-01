# cig-alert

Zero-configuration peer-to-peer emergency alerts over the local network.

Every node runs as both client and server (UDP `50505`) with no central server.
Computers on the same LAN running cig-alert auto-discover each other and can
trigger an unmissable, full-screen, topmost red desktop alert on one or all
other nodes.

## Features

- Dual-role UDP: each node listens and sends simultaneously (stdlib only).
- Automatic peer discovery via broadcast heartbeats (5s) with 15s pruning.
- Reliable-ish alert delivery: 3 rapid UDP bursts, deduplicated by alert id.
- Full-screen red `AlertOverlay` with flashing banner, looping chime, and
  `notify-send -u critical` (Wayland-friendly).
- Acknowledge-and-dismiss sends an `ack` back to the sender.
- Strictly thread-safe Tkinter UI; network threads only use a `queue.Queue`.

## Install

```bash
./install.sh
```

The installer detects your distribution (apt / dnf / zypper / pacman / apk),
installs missing `python3` + `tkinter` (optionally `notify-send` and audio tools),
installs the `cig-alert` script, creates a desktop entry, and then asks how you
want to run it: **always minimized in the background** (a `systemd --user`
autostart service) or **open the control window now**.

## Usage

Run `cig-alert`, or `cig-alert --minimized` to start in the background.
During install you chose between background autostart and opening the window
immediately.

- Type an alert message (or pick a preset) and choose **SEND ALERT TO ALL
  NODES** or **Send to Selected Node**.
- Incoming alerts appear as an unmissable red overlay; press
  **ACKNOWLEDGE & DISMISS** (or Enter/Escape) to dismiss and ack the sender.

## Requirements

- Python 3.10+ and Tkinter (`python3-tk`).
- Optional: `libnotify` (`notify-send`), PulseAudio/PipeWire tools
  (`paplay`, `canberra-gtk-play`, `aplay`, `pw-play`).
