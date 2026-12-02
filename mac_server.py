#!/usr/bin/env python3
"""
macOS / Desktop standalone server for AI Limits Monitor & 4K Leitstand.
Zero external dependencies (Python 3 stdlib only).
Runs Web UI at http://localhost:8080 and 4K Leitstand at http://localhost:8080/leitstand.
"""

import argparse
import json
import os
import signal
import socket
import threading
import time
import urllib.request
import webbrowser
from datetime import datetime

import fetcher
import web_ui
from local_data import CONFIG_PATH, DATA_DIR, LIMITS_PATH, read_json, write_json

HISTORY_PATH = DATA_DIR / "history.json"
_last_history_ts = 0.0

DEFAULT_CONFIG = {
    "mode": "tacho",
    "demo_mode": False,
    "language": "auto",
    "enabled_providers": None,
    "carousel_interval_sec": 8,
    "smart_focus_alert": True,
    "alert_threshold": 85,
    "poll_interval_sec": 180,
    "night_mode_enabled": False,
    "night_start_hour": 22,
    "night_end_hour": 7,
    "night_brightness": 30,
    "manual_dim": False,
    "display_layout": "auto",
    "display_rotation": 0,
}

lock = threading.Lock()
config = dict(DEFAULT_CONFIG)
state = {
    "running": True,
    "providers": [],
    "sessions": [],
    "sessions_status": "",
    "codex_sessions": {"privat": [], "beruf": []},
    "codex_status": {"privat": "", "beruf": ""},
    "history": {},
    "manual_limits": [],
    "fetch_status": {},
    "creds_status": {},
    "last_fetch_wall": None,
    "fetch_now": threading.Event(),
}


def load_config():
    loaded = read_json(CONFIG_PATH)
    if isinstance(loaded, dict):
        config.update(web_ui.config_patch(loaded, DEFAULT_CONFIG))


def load_history():
    loaded = read_json(HISTORY_PATH)
    if isinstance(loaded, dict):
        with lock:
            state["history"] = loaded


def record_history(providers):
    global _last_history_ts
    now = time.time()
    if now - _last_history_ts < 120:
        return
    _last_history_ts = now
    cutoff = now - 86400
    pts = {}
    for p in providers:
        if p.get("configured") is False:
            continue
        pid = p.get("id")
        if not pid:
            continue
        if pid in ("claude", "gpt") and p.get("label_top") == "Pv" and p.get("label_bot") == "Bf":
            pd = p.get("priv_detail") or {}
            wd = p.get("work_detail") or {}
            pv = pd.get("pct5") if (pd.get("has_5h") and float(pd.get("pct7") or 0) < 95) else p.get("limit_5h")
            wv = wd.get("pct5") if (wd.get("has_5h") and float(wd.get("pct7") or 0) < 95) else p.get("limit_7d")
            pts[f"{pid}_priv"] = round(float(pv or 0), 1)
            pts[f"{pid}_work"] = round(float(wv or 0), 1)
        else:
            has5 = p.get("has_5h", True)
            has7 = p.get("has_7d", True)
            val = p.get("limit_5h") if has5 else (p.get("limit_7d") if has7 else p.get("limit_5h"))
            pts[pid] = round(float(val or 0), 1)
    if not pts:
        return
    with lock:
        hist = dict(state.get("history") or {})
        for k, v in pts.items():
            arr = [x for x in (hist.get(k) or []) if isinstance(x, list) and len(x) == 2 and x[0] >= cutoff]
            arr.append([int(now), v])
            hist[k] = arr[-360:]
        state["history"] = hist
    try:
        write_json(HISTORY_PATH, hist)
    except OSError:
        pass


def fetch_worker():
    while state["running"]:
        state["fetch_now"].clear()
        try:
            with lock:
                enabled = config["enabled_providers"]
            results, statuses, any_live = fetcher.fetch_all_live(enabled)
            creds = fetcher.get_credentials_status()
            with lock:
                state["providers"] = results
                state["fetch_status"] = statuses
                state["creds_status"] = creds
                state["last_fetch_wall"] = time.time()
                interval = max(120, int(config.get("poll_interval_sec", 180)))
            if any_live:
                record_history(results)
        except Exception as error:
            with lock:
                state["providers"] = []
                state["fetch_status"] = {"state": type(error).__name__}
            interval = 60
        state["fetch_now"].wait(timeout=interval)


def sessions_worker():
    """Poll Claude Code remote sessions every 30s for the Leitstand Agent View sidebar."""
    tick = 0
    while state["running"]:
        try:
            with lock:
                enabled = config["enabled_providers"]
            if enabled is None or "claude" in enabled:
                sess, st = fetcher.fetch_claude_sessions(limit=25)
            else:
                sess, st = [], "Claude is disabled in provider selection"
            with lock:
                state["sessions"] = sess
                state["sessions_status"] = st
        except Exception as error:
            with lock:
                state["sessions"] = []
                state["sessions_status"] = type(error).__name__
        if tick % 2 == 0:
            try:
                with lock:
                    enabled = config["enabled_providers"]
                if enabled is None or "gpt" in enabled:
                    codex_home = os.environ.get("CODEX_HOME") or os.path.expanduser("~/.codex")
                    cp, stp = fetcher.fetch_codex_sessions(fetcher.CODEX_AUTH_PATH, os.path.join(codex_home, "sessions"), limit=12)
                    cb, stb = fetcher.fetch_codex_sessions(fetcher.CODEX_WORK_AUTH_PATH, None, limit=12)
                    with lock:
                        state["codex_sessions"] = {"privat": cp, "beruf": cb}
                        state["codex_status"] = {"privat": stp, "beruf": stb}
            except Exception:
                pass
        tick += 1
        time.sleep(20)


def _demo_history():
    now = int(time.time())
    curves = {
        "claude":     [18, 22, 29, 34, 41, 52, 61, 68, 74, 82, 89, 94],
        "gpt_priv":   [42, 44, 48, 55, 61, 67, 72, 79, 84, 88, 92, 95],
        "gpt_work":   [12, 15, 19, 24, 28, 31, 35, 39, 42, 45, 47, 49],
        "gemini":     [4, 6, 9, 14, 18, 15, 12, 16, 21, 19, 17, 16],
        "kimi":       [2, 5, 8, 11, 9, 7, 12, 15, 13, 11, 10, 11],
        "glm":        [0, 1, 2, 1, 0, 1, 2, 1, 0, 1, 0, 0],
        "grok":       [20, 24, 28, 31, 36, 40, 44, 48, 50, 52, 54, 55],
    }
    return {k: [[now - (len(v) - 1 - i) * 3600, val] for i, val in enumerate(v)] for k, v in curves.items()}


def _demo_sessions():
    now = time.time()
    iso = lambda mins: datetime.fromtimestamp(now - mins * 60).isoformat()
    return [
        {"id": "demo-1", "title": "API Rate-Limiter Refactor", "repo": "backend-api", "model": "opus-4", "account": "privat", "connected": True, "active": True, "needs_input": False, "ctx_pct": 42.0, "updated_at": iso(1), "url": ""},
        {"id": "demo-2", "title": "Auth Middleware Migration", "repo": "web-app", "model": "sonnet-4", "account": "beruf", "connected": True, "active": True, "needs_input": False, "ctx_pct": 84.0, "updated_at": iso(3), "url": ""},
        {"id": "demo-3", "title": "Mobile Responsive Layout", "repo": "dashboard-ui", "model": "sonnet-4", "account": "privat", "connected": True, "active": False, "needs_input": False, "ctx_pct": 28.0, "updated_at": iso(14), "url": ""},
        {"id": "demo-4", "title": "CI Matrix & Unit Tests", "repo": "core-cli", "model": "opus-4", "account": "beruf", "connected": False, "active": False, "needs_input": False, "ctx_pct": 61.0, "updated_at": iso(47), "url": ""},
    ]


def web_get_state():
    with lock:
        lf = state["last_fetch_wall"]
        is_demo = config["demo_mode"]
        enabled = config["enabled_providers"]
        providers, source = fetcher.select_limits(state["providers"], state["manual_limits"], is_demo, enabled)
        sessions = _demo_sessions() if is_demo else (state["sessions"] if enabled is None or "claude" in enabled else [])
        history = _demo_history() if is_demo else state["history"]
        return {
            "config": dict(config),
            "providers": providers,
            "sessions": sessions,
            "sessions_status": "OK" if is_demo else state["sessions_status"],
            "codex_sessions": state["codex_sessions"] if enabled is None or "gpt" in enabled else {"privat": [], "beruf": []},
            "codex_status": state["codex_status"],
            "history": history,
            "is_demo": is_demo,
            "data_source": source,
            "pi_display": False,
            "effective_dim": False,
            "touch_active": False,
            "sys": {},
            "wifi": {},
            "creds": state["creds_status"],
            "fetch_status": state["fetch_status"],
            "last_fetch_str": datetime.fromtimestamp(lf).strftime("%H:%M:%S") if lf else datetime.now().strftime("%H:%M:%S") if is_demo else None,
        }


def web_update_config(patch):
    patch = web_ui.config_patch(patch, DEFAULT_CONFIG)
    with lock:
        if patch:
            write_json(CONFIG_PATH, {**config, **patch})
            config.update(patch)
    if "poll_interval_sec" in patch or "enabled_providers" in patch:
        state["fetch_now"].set()


def web_handle_action(data):
    if data.get("action") == "refresh_now":
        state["fetch_now"].set()


def web_save_limits(data):
    providers = fetcher.parse_limits(data)
    with lock:
        write_json(LIMITS_PATH, providers)
        state["manual_limits"] = providers
        state["providers"] = []
        config["demo_mode"] = False


def web_save_keys(data):
    fetcher.save_api_keys(data)
    with lock:
        enabled = config["enabled_providers"]
    if enabled is not None:
        selected = set(enabled) | {fetcher.KEY_PROVIDERS[key] for key, val in data.items() if val and key in fetcher.KEY_PROVIDERS}
        if selected != set(enabled):
            web_update_config({"enabled_providers": list(selected)})
    state["fetch_now"].set()


def _is_own_monitor_running(port):
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/summary", timeout=1.5) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            return isinstance(data, dict) and "providers" in data and "sessions" in data
    except Exception:
        return False


def _port_in_use(port):
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.settimeout(0.3)
            return s.connect_ex(("127.0.0.1", port)) == 0
    except OSError:
        return False


def _start_server_with_fallback():
    explicit_port = os.environ.get("AI_LIMITS_PORT")
    if explicit_port is not None:
        port = int(explicit_port)
        return web_ui.start_web_server(
            web_get_state, web_update_config, web_handle_action, web_save_limits, web_save_keys, port=port
        ), False

    if _is_own_monitor_running(8080):
        return None, True

    last_err = None
    for cand in range(8080, 8100):
        if _port_in_use(cand):
            if _is_own_monitor_running(cand):
                return None, cand
            continue
        try:
            srv = web_ui.start_web_server(
                web_get_state, web_update_config, web_handle_action, web_save_limits, web_save_keys, port=cand
            )
            if cand != 8080:
                print(f"Notice: Port 8080 is in use by another program -> falling back to port {cand}.")
            return srv, False
        except OSError as err:
            last_err = err
            if _is_own_monitor_running(cand):
                return None, cand
    raise last_err or OSError("No free port found between 8080 and 8099.")


def main(open_browser=False):
    load_config()
    load_history()
    state["manual_limits"] = fetcher.read_manual_limits()
    signal.signal(signal.SIGINT, lambda *_: state.update(running=False))
    signal.signal(signal.SIGTERM, lambda *_: state.update(running=False))

    try:
        server, already_running = _start_server_with_fallback()
    except OSError as err:
        port = os.environ.get("AI_LIMITS_PORT", "8080")
        print(f"Error: Could not bind port {port} ({err}).")
        print("Tip: Set a different port with AI_LIMITS_PORT=8100")
        raise SystemExit(1)

    if server is None and already_running:
        running_port = 8080 if already_running is True else int(already_running)
        url = f"http://127.0.0.1:{running_port}/leitstand"
        print(f"AI Limits Dashboard is already running at {url}")
        if open_browser:
            webbrowser.open(url)
        return
    threading.Thread(target=fetch_worker, daemon=True).start()
    if os.environ.get("AI_LIMITS_CLAUDE_SESSIONS") == "0":
        with lock:
            state["sessions_status"] = "Session polling disabled"
    else:
        threading.Thread(target=sessions_worker, daemon=True).start()
    url = f"http://127.0.0.1:{server.server_port}"
    print(f"AI Limits Monitor: {url}/")
    print(f"4K Leitstand:     {url}/leitstand")
    try:
        if open_browser:
            webbrowser.open(f"{url}/leitstand")
        while state["running"]:
            time.sleep(1)
    finally:
        server.shutdown()
        server.server_close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="AI Limits Monitor web server")
    parser.add_argument("--open", action="store_true", help="open the dashboard in the browser")
    main(open_browser=parser.parse_args().open)
