#!/usr/bin/env bash
#
# cig-alert installer
#
# 1. Detects the distro (apt/dnf/pacman/zypper/microdnf/apk) and installs
#    missing mandatory python3 + tkinter packages (sudo), plus optional
#    notify-send / audio tools when the user wants them.
# 2. Installs the app via pipx (falling back to `pip install --user`).
# 3. Creates a .desktop entry so it shows in the application menu.
# 4. Installs & enables a systemd --user service to autostart --minimized.
# 5. Asks the user how to launch: autostart minimized in the background, or
#    open the control window now.
# 6. Prints the firewall command to open UDP 50505.
#
set -euo pipefail

APP_NAME="cig-alert"
PORT=50505

info() { printf '\033[1;34m[cig-alert]\033[0m %s\n' "$*"; }
warn() { printf '\033[1;33m[cig-alert]\033[0m warning: %s\n' "$*" >&2; }
die()  { printf '\033[1;31m[cig-alert]\033[0m error: %s\n' "$*" >&2; exit 1; }

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# ---------------------------------------------------------------- 1. deps
# Detection: map /etc/os-release ID_LIKE / ID to a package manager and the
# package names that python3 + tkinter go by on that distro.
DISTRO=""
PKG_INSTALL=""
PKG_UPDATE=""
PY_PKG="python3"
TK_PKG="python3-tkinter"

detect_distro() {
    [ -r /etc/os-release ] || return 1
    local id_like id
    id_like="$(. /etc/os-release; echo "${ID_LIKE:-}")"
    id="$(. /etc/os-release; echo "${ID:-}")"
    case "$id_like $id" in
        *debian*|*ubuntu*)
            DISTRO="Debian/Ubuntu (apt)";   PKG_INSTALL="apt-get install -y";  PKG_UPDATE="apt-get update";   TK_PKG="python3-tk"; ;;
        *fedora*|*rhel*|*centos*|fedora|rhel|centos)
            DISTRO="Fedora/RHEL (dnf)";     PKG_INSTALL="dnf install -y";       PKG_UPDATE="";                  TK_PKG="python3-tkinter"; ;;
        *suse*)
            DISTRO="openSUSE/SUSE (zypper)"; PKG_INSTALL="zypper install -y";   PKG_UPDATE="";                  TK_PKG="python3-tk"; ;;
        *arch*|arch)
            DISTRO="Arch (pacman)";         PKG_INSTALL="pacman -S --noconfirm --needed"; PKG_UPDATE="";        TK_PKG="python3"; ;;
        *alpine*)
            DISTRO="Alpine (apk)";          PKG_INSTALL="apk add";              PKG_UPDATE="";                  TK_PKG="python3-tkinter"; ;;
        *)
            DISTRO=""; return 1 ;;
    esac
}

detect_distro || info "Distro not recognized; will check packages, then give manual install hints if anything is missing."

# Packages we can offer as optional extras (notify-send + audio playback).
opt_package() {
    # $1 command (notify-send / paplay / canberra-gtk-play / aplay / pw-play)
    case "$1" in
        notify-send)
            case "$DISTRO" in
                debian*|*apt*) echo "libnotify-bin" ;;
                *fedora*|*dnf*|*suse*|*zypper*) echo "libnotify" ;;
                *arch*|*pacman*) echo "libnotify" ;;
                *alpine*|*apk*) echo "libnotify" ;;
                *) echo "" ;;
            esac ;;
        paplay)
            case "$DISTRO" in
                debian*|*apt*) echo "pulseaudio-utils" ;;
                *fedora*|*dnf*|*suse*|*zypper*) echo "pulseaudio-utils" ;;
                *arch*|*pacman*) echo "libpulse" ;;
                *) echo "" ;;
            esac ;;
        canberra-gtk-play)
            case "$DISTRO" in
                debian*|*apt*) echo "libcanberra-gtk3-module" ;;
                *arch*|*pacman*) echo "libcanberra" ;;
                *) echo "" ;;
            esac ;;
        aplay)
            case "$DISTRO" in
                debian*|*apt*|*fedora*|*dnf*|*suse*|*zypper*|*arch*|*pacman*) echo "alsa-utils" ;;
                *) echo "" ;;
            esac ;;
        pw-play)
            case "$DISTRO" in
                debian*|*apt*|*fedora*|*dnf*|*suse*|*zypper*) echo "pipewire-pulse" ;;
                *arch*|*pacman*) echo "pipewire-pulse" ;;
                *) echo "" ;;
            esac ;;
        *) echo "" ;;
    esac
}

# Install one package with sudo, tolerating the user cancelling the password.
ask_install() {
    # $1 = descriptive label, $2 = package(s)
    warn "Missing: $1. Installing '$2' (you may be prompted for your sudo password)."
    if [ -n "$PKG_UPDATE" ]; then
        sudo sh -c "$PKG_UPDATE" || true
    fi
    sudo sh -c "$PKG_INSTALL $2" && return 0
    warn "Could not install '$2'. You can install it later with:"
    warn "    sudo $PKG_INSTALL $2"
    return 1
}

MISSING=0
if ! command -v python3 >/dev/null 2>&1; then
    if [ -n "$PKG_INSTALL" ]; then
        MISSING=1
        ask_install "python3" "$PY_PKG" || MISSING=1
    else
        die "python3 not found. Install it with one of:
        apt:   sudo apt install python3
        dnf:   sudo dnf install python3
        pacman: sudo pacman -S python"
    fi
fi

if ! python3 -c "import tkinter" >/dev/null 2>&1; then
    if [ -n "$PKG_INSTALL" ]; then
        MISSING=1
        ask_install "tkinter" "$TK_PKG" || MISSING=1
    else
        die "tkinter is not installed. Install it with one of:
    Debian/Ubuntu (apt):  sudo apt install python3-tk
    Fedora (dnf):         sudo dnf install python3-tkinter
    Arch (pacman):        sudo pacman -S tk"
    fi
fi

if [ "$MISSING" = "1" ]; then
    info "Dependencies were installed. Re-checking..."
    if ! command -v python3 >/dev/null 2>&1 || ! python3 -c "import tkinter" >/dev/null 2>&1; then
        die "python3 and tkinter are still missing after the install attempt. Install them manually and re-run."
    fi
fi

info "python3 and tkinter found."

# Optional extras: offer notify-send and one sound player, install with sudo if wanted.
OPTIONAL_SKIPPED=0
for cmd in notify-send paplay canberra-gtk-play aplay pw-play; do
    command -v "$cmd" >/dev/null 2>&1 && continue
    PKG="$(opt_package "$cmd")"
    [ -n "$PKG" ] || continue
    printf '\033[1;36m[cig-alert]\033[0m Optional %s '%s' is missing. Install it? [y/N] ' "$cmd" "$PKG"
    read -r REPLY
    case "$REPLY" in
        y|Y|yes)
            ask_install "$cmd" "$PKG" && info "Optional $cmd installed." ;;
        *)
            OPTIONAL_SKIPPED=1 ;;
    esac
done
if [ "$OPTIONAL_SKIPPED" = "1" ]; then
    warn "One or more optional extras were skipped; alert sound/notifications may be silent."
fi

# ------------------------------------------------------------- 2. install
cd "$SCRIPT_DIR"

if command -v pipx >/dev/null 2>&1; then
    info "Installing via pipx."
    pipx install . --force
elif command -v pip3 >/dev/null 2>&1; then
    info "pipx not found; falling back to 'pip install --user'."
    pip3 install --user --force-reinstall   --break-system-packages  .
else
    die "Neither pipx nor pip3 is available. Install pipx or pip first."
fi

# ------------------------------------------------------------- 3. desktop
BIN="$(command -v cig-alert || true)"
if [ -z "$BIN" ]; then
    BIN="$HOME/.local/bin/cig-alert"
fi

APPS_DIR="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
mkdir -p "$APPS_DIR"
DESKTOP_FILE="$APPS_DIR/cig-alert.desktop"
cat > "$DESKTOP_FILE" <<EOF
[Desktop Entry]
Type=Application
Name=cig-alert
Comment=Zero-config peer-to-peer emergency alerts
Exec=$BIN
Icon=utilities-terminal-symbolic
Terminal=false
Categories=Network;Utility;
StartupNotify=false
EOF
chmod +x "$DESKTOP_FILE"
info "Desktop entry created at $DESKTOP_FILE"

# -------------------------------------------------------- 4. systemd user
SYSD_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"
mkdir -p "$SYSD_DIR"
SERVICE_FILE="$SYSD_DIR/cig-alert.service"

# Detect the active desktop session display so the UI can reach the screen.
# These environment values are baked into the unit; re-run install.sh after a
# display environment change, or edit the Environment= lines below.
DISPLAY_VAR="${DISPLAY:-:0}"
WAYLAND_VAR="${WAYLAND_DISPLAY:-}"
ENV_LINES="Environment=DISPLAY=${DISPLAY_VAR}"
if [ -n "$WAYLAND_VAR" ]; then
    # $WAYLAND is intentionally a distinct pseudo-shell artifact.
    ENV_LINES="$ENV_LINES
Environment=WAYLAND_DISPLAY=${WAYLAND_VAR}"
fi

cat > "$SERVICE_FILE" <<EOF
[Unit]
Description=cig-alert peer-to-peer emergency alert node
After=network-online.target sound.target graphical-session.target
Wants=network-online.target

[Service]
Type=simple
ExecStart=$BIN --minimized
# Pass through the desktop session display so the UI can run after login.
$ENV_LINES
Restart=on-failure

[Install]
WantedBy=default.target
EOF
systemctl --user daemon-reload
info "Systemd --user unit installed at $SERVICE_FILE (autostart enabled below, if you choose background mode)."

# ------------------------------------------------------------ 5. firewall
cat <<EOF

[cig-alert] Open UDP port $PORT so peers can reach this node:
    ufw:        sudo ufw allow $PORT/udp
    firewalld:  sudo firewall-cmd --permanent --add-port=$PORT/udp && sudo firewall-cmd --reload
EOF

# ------------------------------------------- 6. run mode (background vs open)
info "How would you like to run cig-alert?"
printf '  [1] Always run minimized in the background (autostart on login)\n'
printf '  [2] Just open the control window now\n'
printf '  choice [1/2] (default: 1) > '
read -r MODE
case "${MODE:-1}" in
    2|open|o) RUN_MODE="open" ;;
    *)        RUN_MODE="background" ;;
esac

if [ "$RUN_MODE" = "background" ]; then
    systemctl --user daemon-reload
    systemctl --user enable "$APP_NAME.service" 2>/dev/null || true
    systemctl --user start "$APP_NAME.service" 2>/dev/null || true
    info "Autostart enabled and started minimized in the background."
else
    info "Launching the control window now... (closing the window stops it)"
    (cd "$HOME" && nohup "$BIN" >/dev/null 2>&1 &) || warn "Could not launch '$BIN' in the background; run it manually with 'cig-alert'."
fi

cat <<EOF

[cig-alert] Installed.
    - Background minimized autostart: systemd --user service is enabled when you pick option 1.
    - Open the window anytime: run 'cig-alert'
EOF
