#!/usr/bin/env bash
# One-command installer & launcher for AI Limits Monitor (macOS, Linux, Raspberry Pi).
# Zero external Python dependencies (Python 3.10+ stdlib only).
set -euo pipefail

REPO_URL="${AI_LIMITS_REPO_URL:-https://github.com/bernhard-b-at/ai-limits-dashboard}"
BRANCH="${AI_LIMITS_BRANCH:-v1.2.2}"
INSTALL_DIR="${AI_LIMITS_INSTALL_DIR:-$HOME/.ai-limits-monitor}"
PORT="${AI_LIMITS_PORT:-8080}"

info()  { printf "\033[1;32m[AI Limits]\033[0m %s\n" "$*"; }
warn()  { printf "\033[1;33m[AI Limits]\033[0m %s\n" "$*" >&2; }
error() { printf "\033[1;31m[AI Limits Error]\033[0m %s\n" "$*" >&2; exit 1; }

# 1. Check Python 3.10+
PYTHON_BIN=""
for cand in python3 python; do
  if command -v "$cand" >/dev/null 2>&1; then
    if "$cand" -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)' 2>/dev/null; then
      PYTHON_BIN="$cand"
      break
    fi
  fi
done

if [ -z "$PYTHON_BIN" ]; then
  warn "Python 3.10 or newer was not found."
  case "$(uname -s)" in
    Darwin) warn "Install Python via: brew install python3  (or from https://www.python.org/downloads/)" ;;
    Linux)  warn "Install Python via: sudo apt update && sudo apt install -y python3" ;;
  esac
  error "Aborted: Python 3.10+ is required."
fi
info "Using Python: $("$PYTHON_BIN" --version)"

# 2. Download or update repository (git preferred, curl/tar fallback if git missing)
if [ -d "$INSTALL_DIR/.git" ] && command -v git >/dev/null 2>&1; then
  info "Updating existing installation in $INSTALL_DIR ..."
  git -C "$INSTALL_DIR" pull --ff-only origin "$BRANCH" || warn "Git update skipped (local modifications?)."
elif command -v git >/dev/null 2>&1; then
  info "Cloning AI Limits Dashboard into $INSTALL_DIR ..."
  rm -rf "$INSTALL_DIR"
  git clone --depth 1 --branch "$BRANCH" "$REPO_URL.git" "$INSTALL_DIR" || error "git clone failed ($REPO_URL)."
elif command -v curl >/dev/null 2>&1 && command -v tar >/dev/null 2>&1; then
  info "Downloading archive into $INSTALL_DIR (without git) ..."
  TMP_TGZ="$(mktemp)"
  trap 'rm -f "$TMP_TGZ"' EXIT
  REF_KIND="heads"
  case "$BRANCH" in v*) REF_KIND="tags" ;; esac
  curl -fsSL "$REPO_URL/archive/refs/$REF_KIND/$BRANCH.tar.gz" -o "$TMP_TGZ" || error "Archive download failed."
  rm -rf "$INSTALL_DIR"
  mkdir -p "$INSTALL_DIR"
  tar -xzf "$TMP_TGZ" --strip-components=1 -C "$INSTALL_DIR" || error "Archive extraction failed."
else
  error "Neither git nor curl+tar found. Please install git or curl."
fi

cd "$INSTALL_DIR"

# 3. Auto-detect local CLI tokens (Claude Code, Codex, Antigravity/Gemini, Kimi, Grok)
SETUP_ARGS=(--yes --keyring)
info "Scanning for local CLI sign-ins (Claude, Codex, Gemini, Kimi, Grok) ..."
if ! "$PYTHON_BIN" setup_monitor.py "${SETUP_ARGS[@]}"; then
  warn "Auto-detection reported a notice — you can configure providers anytime at http://127.0.0.1:$PORT/settings"
fi

# 4. Detect Raspberry Pi display type (small SPI framebuffer vs DSI/HDMI Wayland Kiosk)
IS_PI=0
if [ -r /proc/device-tree/model ] && grep -qi "raspberry pi" /proc/device-tree/model 2>/dev/null; then
  IS_PI=1
fi

HAS_DSI_OR_HDMI=0
for st in /sys/class/drm/card*-DSI-*/status /sys/class/drm/card*-HDMI-*/status; do
  if [ -r "$st" ] && grep -qx "connected" "$st" 2>/dev/null; then
    HAS_DSI_OR_HDMI=1
    break
  fi
done

IS_SMALL_SPI_FB=0
if [ "$IS_PI" -eq 1 ] && [ "$HAS_DSI_OR_HDMI" -eq 0 ] && [ -r /sys/class/graphics/fb0/virtual_size ]; then
  FB_W="$(cut -d, -f1 /sys/class/graphics/fb0/virtual_size 2>/dev/null || echo 0)"
  if [ "${FB_W:-0}" -gt 0 ] && [ "${FB_W:-0}" -le 480 ]; then
    IS_SMALL_SPI_FB=1
  fi
fi

# 4a. Small 3.2" SPI display (320x240) -> keep native framebuffer monitor.py path untouched
if [ "$IS_SMALL_SPI_FB" -eq 1 ]; then
  info "Detected Raspberry Pi SPI framebuffer display (${FB_W}px) — starting native SPI monitor..."
  exec "$PYTHON_BIN" monitor.py
fi

# 4b. Raspberry Pi with DSI / HDMI touchscreen -> opt-in persistent Chromium Wayland Kiosk
#     Enable:  AI_LIMITS_KIOSK=1
#     Disable: AI_LIMITS_KIOSK=off
KIOSK_SCRIPT="$HOME/start-ai-limits-kiosk.sh"
KIOSK_DESKTOP="$HOME/.config/autostart/ai-limits-kiosk.desktop"
cleanup_legacy_labwc_autostart() {
  local labwc_as="$HOME/.config/labwc/autostart"
  if [ -f "$labwc_as" ]; then
    grep -Fv "$KIOSK_SCRIPT" "$labwc_as" > "$labwc_as.tmp" 2>/dev/null || true
    if grep -q '[^[:space:]]' "$labwc_as.tmp" 2>/dev/null; then
      mv -f "$labwc_as.tmp" "$labwc_as"
    else
      rm -f "$labwc_as.tmp" "$labwc_as"
    fi
  fi
}

if [ "${AI_LIMITS_KIOSK:-}" = "off" ] || [ "${AI_LIMITS_KIOSK:-}" = "disable" ]; then
  info "Disabling persistent AI Limits Kiosk..."
  if command -v systemctl >/dev/null 2>&1; then
    systemctl --user disable --now ai-limits-dashboard.service >/dev/null 2>&1 || true
  fi
  rm -f "$HOME/.config/systemd/user/ai-limits-dashboard.service" "$KIOSK_DESKTOP" "$KIOSK_SCRIPT"
  cleanup_legacy_labwc_autostart
  info "Kiosk disabled and cleaned up."
  exit 0
fi

CHROMIUM_BIN="$(command -v chromium || command -v chromium-browser || true)"
if [ "$IS_PI" -eq 1 ] && [ "$HAS_DSI_OR_HDMI" -eq 1 ] && [ -n "$CHROMIUM_BIN" ]; then
  if [ "${AI_LIMITS_KIOSK:-0}" = "1" ]; then
    KIOSK_URL="${AI_LIMITS_KIOSK_URL:-http://127.0.0.1:$PORT/leitstand}"
    info "Configuring persistent fullscreen Wayland Kiosk ($KIOSK_URL)..."

    # Install user systemd service when running local server (skip if pointing to remote LAN server)
    if [ -z "${AI_LIMITS_KIOSK_URL:-}" ]; then
      if command -v systemctl >/dev/null 2>&1; then
        mkdir -p "$HOME/.config/systemd/user"
        cat > "$HOME/.config/systemd/user/ai-limits-dashboard.service" <<EOF
[Unit]
Description=AI Limits Dashboard Server
After=network-online.target

[Service]
Type=simple
WorkingDirectory=$INSTALL_DIR
Environment=AI_LIMITS_PORT=$PORT
ExecStart=$PYTHON_BIN $INSTALL_DIR/mac_server.py
Restart=always
RestartSec=3

[Install]
WantedBy=default.target
EOF
        if systemctl --user daemon-reload >/dev/null 2>&1 && systemctl --user enable --now ai-limits-dashboard.service >/dev/null 2>&1; then
          info "Enabled systemd user service: ai-limits-dashboard.service (auto-starts on desktop login)"
        else
          "$PYTHON_BIN" mac_server.py >/tmp/ai-limits-server.log 2>&1 &
        fi
      else
        "$PYTHON_BIN" mac_server.py >/tmp/ai-limits-server.log 2>&1 &
      fi
    fi

    # Write reusable kiosk launcher script
    cat > "$KIOSK_SCRIPT" <<EOF
#!/usr/bin/env bash
for _ in \$(seq 1 20); do
  curl -sf --max-time 2 "$KIOSK_URL" >/dev/null 2>&1 && break
  sleep 1
done
exec "$CHROMIUM_BIN" \\
  --kiosk \\
  --user-data-dir="\$HOME/.config/chromium-kiosk" \\
  --password-store=basic \\
  --ozone-platform=wayland \\
  --noerrdialogs \\
  --disable-infobars \\
  --disable-session-crashed-bubble \\
  --no-first-run \\
  --disable-features=TranslateUI \\
  --autoplay-policy=no-user-gesture-required \\
  --check-for-update-interval=31536000 \\
  --touch-events=enabled \\
  --enable-features=OverlayScrollbar \\
  --disable-pinch \\
  --overscroll-history-navigation=0 \\
  "$KIOSK_URL"
EOF
    chmod 755 "$KIOSK_SCRIPT"

    # Always use XDG desktop autostart so /etc/xdg/labwc/autostart (panel & desktop) is never shadowed
    cleanup_legacy_labwc_autostart
    mkdir -p "$HOME/.config/autostart"
    cat > "$KIOSK_DESKTOP" <<EOF
[Desktop Entry]
Type=Application
Name=AI Limits Kiosk
Exec=$KIOSK_SCRIPT
X-GNOME-Autostart-enabled=true
EOF
    info "Registered desktop autostart in $KIOSK_DESKTOP (disable anytime with AI_LIMITS_KIOSK=off)"

    exec "$KIOSK_SCRIPT"
  else
    info "Tip: Raspberry Pi DSI/HDMI display detected — re-run with AI_LIMITS_KIOSK=1 for persistent fullscreen Chromium Kiosk."
  fi
fi

# 4c. Standard desktop / server start (mac_server.py automatically picks next free port 8080..8099)
SERVER_ARGS=()
if [ "$(uname -s)" = "Darwin" ] || [ -n "${DISPLAY:-}" ] || [ -n "${WAYLAND_DISPLAY:-}" ]; then
  SERVER_ARGS+=(--open)
fi

info "Starting AI Limits Dashboard (auto-selecting free port from $PORT) ..."
exec "$PYTHON_BIN" mac_server.py "${SERVER_ARGS[@]}"
