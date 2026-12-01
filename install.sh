#!/usr/bin/env bash
# One-command installer & launcher for AI Limits Monitor (macOS, Linux, Raspberry Pi).
# Zero external Python dependencies (Python 3.10+ stdlib only).
set -euo pipefail

REPO_URL="${AI_LIMITS_REPO_URL:-https://github.com/bernhard-b-at/ai-limits-dashboard}"
BRANCH="${AI_LIMITS_BRANCH:-v1.0.2}"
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

# 4. Start server (mac_server.py automatically detects running instances or picks next free port 8080..8099)
SERVER_ARGS=()
if [ "$(uname -s)" = "Darwin" ] || [ -n "${DISPLAY:-}" ] || [ -n "${WAYLAND_DISPLAY:-}" ]; then
  SERVER_ARGS+=(--open)
fi

info "Starting AI Limits Dashboard (auto-selecting free port from $PORT) ..."
exec "$PYTHON_BIN" mac_server.py "${SERVER_ARGS[@]}"
