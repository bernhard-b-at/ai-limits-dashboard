#!/usr/bin/env bash
# One-command installer & launcher for AI Limits Monitor (macOS, Linux, Raspberry Pi).
# Zero external Python dependencies (Python 3.10+ stdlib only).
set -euo pipefail

REPO_URL="${AI_LIMITS_REPO_URL:-https://github.com/bernhard-b-at/ai-limits-dashboard}"
BRANCH="${AI_LIMITS_BRANCH:-main}"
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
  warn "Python 3.10 oder neuer wurde nicht gefunden."
  case "$(uname -s)" in
    Darwin) warn "Installiere Python mit: brew install python3  (oder von https://www.python.org/downloads/)" ;;
    Linux)  warn "Installiere Python mit: sudo apt update && sudo apt install -y python3" ;;
  esac
  error "Abbruch: Python 3.10+ erforderlich."
fi
info "Verwende Python: $("$PYTHON_BIN" --version)"

# 2. Download or update repository (git preferred, curl/tar fallback if git missing)
if [ -d "$INSTALL_DIR/.git" ] && command -v git >/dev/null 2>&1; then
  info "Aktualisiere bestehende Installation in $INSTALL_DIR ..."
  git -C "$INSTALL_DIR" pull --ff-only origin "$BRANCH" || warn "Git-Update uebersprungen (lokale Aenderungen?)."
elif command -v git >/dev/null 2>&1; then
  info "Lade AI Limits Monitor nach $INSTALL_DIR ..."
  rm -rf "$INSTALL_DIR"
  git clone --depth 1 --branch "$BRANCH" "$REPO_URL.git" "$INSTALL_DIR" || error "Download via git fehlgeschlagen ($REPO_URL)."
elif command -v curl >/dev/null 2>&1 && command -v tar >/dev/null 2>&1; then
  info "Lade Archiv nach $INSTALL_DIR (ohne git) ..."
  TMP_TGZ="$(mktemp)"
  trap 'rm -f "$TMP_TGZ"' EXIT
  curl -fsSL "$REPO_URL/archive/refs/heads/$BRANCH.tar.gz" -o "$TMP_TGZ" || error "Archiv-Download fehlgeschlagen."
  rm -rf "$INSTALL_DIR"
  mkdir -p "$INSTALL_DIR"
  tar -xzf "$TMP_TGZ" --strip-components=1 -C "$INSTALL_DIR" || error "Entpacken fehlgeschlagen."
else
  error "Weder git noch curl+tar gefunden. Bitte installiere git oder curl."
fi

cd "$INSTALL_DIR"

# 3. Auto-detect local CLI tokens (Claude Code, Codex, Antigravity/Gemini, Kimi, Grok)
SETUP_ARGS=(--yes --keyring)
info "Suche lokale CLI-Anmeldungen (Claude, Codex, Gemini, Kimi, Grok) ..."
if ! "$PYTHON_BIN" setup_monitor.py "${SETUP_ARGS[@]}"; then
  warn "Automatische Token-Erkennung meldete einen Hinweis - du kannst Anbieter jederzeit unter http://127.0.0.1:$PORT/settings hinzufuegen."
fi

# 4. Start server (mac_server.py automatically detects running instances or picks next free port 8080..8099)
SERVER_ARGS=()
if [ "$(uname -s)" = "Darwin" ] || [ -n "${DISPLAY:-}" ] || [ -n "${WAYLAND_DISPLAY:-}" ]; then
  SERVER_ARGS+=(--open)
fi

info "Starte AI Limits Monitor (automatische Portwahl ab $PORT) ..."
exec "$PYTHON_BIN" mac_server.py "${SERVER_ARGS[@]}"
