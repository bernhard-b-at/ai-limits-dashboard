#!/usr/bin/env python3
"""
Standalone live quota fetcher for AI Limits Monitor (runs directly on Raspberry Pi).
Supports:
  - Claude (OAuth from claude_credentials.json with automatic token refresh)
  - GPT / Codex (OAuth from codex_auth.json with automatic token refresh)
  - GLM / z.ai Coding Plan (API key via api.z.ai/api/monitor/usage/quota/limit)
  - Kimi Code (Token/API key via api.kimi.com/coding/v1/usages)
  - Grok (OAuth/API key from grok_auth.json or keys.json)
"""

import base64
import json
import os
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from local_data import LIMITS_PATH, SECRETS_DIR, read_json as _read_json, write_json as _write_json_secure
from oauth_import import OAUTH_FILES, SOURCE_FIELD, read_agy_gemini_keyring, read_credential

CLAUDE_CRED_PATH = SECRETS_DIR / OAUTH_FILES["claude"]
CLAUDE_WORK_CRED_PATH = SECRETS_DIR / OAUTH_FILES["claude-work"]
CODEX_AUTH_PATH = SECRETS_DIR / OAUTH_FILES["codex"]
CODEX_WORK_AUTH_PATH = SECRETS_DIR / OAUTH_FILES["codex-work"]
GROK_AUTH_PATH = SECRETS_DIR / OAUTH_FILES["grok"]
GEMINI_CRED_PATH = SECRETS_DIR / OAUTH_FILES["gemini"]
KEYS_PATH = os.path.join(SECRETS_DIR, "keys.json")
KIMI_CRED_PATH = SECRETS_DIR / OAUTH_FILES["kimi"]
KEY_ENV = {
    "z_ai_key": "AI_LIMITS_Z_AI_KEY",
    "kimi_token": "AI_LIMITS_KIMI_TOKEN",
    "grok_key": "AI_LIMITS_GROK_KEY",
    "gemini_token": "AI_LIMITS_GEMINI_TOKEN",
}
_session_keys = {}
_keys_lock = threading.Lock()
_claude_refresh_lock = threading.Lock()

USER_AGENT = os.environ.get(
    "AI_LIMITS_USER_AGENT",
    "ai-limits-dashboard/1.0 (+https://github.com/bernhard-b-at/ai-limits-dashboard)",
)
CLAUDE_CLIENT_ID = "9d1c250a-e61b-44d9-88ed-5944d1962f5e"
OPENAI_CLIENT_ID = "app_EMoamEEZ73f0CkXaXp7hrann"

PROVIDER_META = [
    ("claude", "Claude", [232, 123, 79]),
    ("gpt", "GPT", [16, 163, 127]),
    ("gemini", "Gemini", [96, 165, 250]),
    ("kimi", "Kimi", [56, 189, 248]),
    ("glm", "GLM", [167, 139, 250]),
    ("grok", "Grok", [226, 232, 240]),
]
PROVIDER_IDS = tuple(item[0] for item in PROVIDER_META)
KEY_PROVIDERS = {"z_ai_key": "glm", "kimi_token": "kimi", "grok_key": "grok", "gemini_token": "gemini"}

# Previous samples for real burn-rate estimation: {id: (ts, pct_5h)}
_prev_samples = {}
_demo_started = time.time()


def _keys():
    with _keys_lock:
        saved = _read_json(KEYS_PATH)
        keys = {name: value for name, value in saved.items() if isinstance(value, str)} if isinstance(saved, dict) else {}
        keys.update(_session_keys)
        keys.update({field: os.environ[env] for field, env in KEY_ENV.items() if os.environ.get(env)})
        return keys


class SameOriginRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        old = urllib.parse.urlsplit(req.full_url)
        new = urllib.parse.urlsplit(newurl)
        if (old.scheme, old.netloc) != (new.scheme, new.netloc):
            raise urllib.error.HTTPError(req.full_url, code, "Cross-origin redirect", headers, fp)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


_opener = urllib.request.build_opener(SameOriginRedirect())


def _http_json(url, headers=None, data=None, method=None, timeout=15):
    req_headers = {"Accept": "application/json"}
    if headers:
        req_headers.update(headers)
    body = None
    if data is not None:
        if isinstance(data, (dict, list)):
            body = json.dumps(data).encode("utf-8")
            req_headers.setdefault("Content-Type", "application/json")
        elif isinstance(data, str):
            body = data.encode("utf-8")
        else:
            body = data
    req = urllib.request.Request(url, data=body, headers=req_headers, method=method)
    last_err = None
    for attempt in range(3):
        try:
            with _opener.open(req, timeout=timeout) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            last_err = e
            # Never immediately retry HTTP 429 (rate limit) — immediate retries worsen the ban!
            if e.code in (500, 502, 503, 504) and attempt < 2:
                time.sleep(1.2 * (attempt + 1))
                continue
            raise
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            last_err = e
            if attempt < 2:
                time.sleep(1.2 * (attempt + 1))
                continue
            raise
    raise last_err


def _parse_iso_to_sec_remaining(val):
    if val is None:
        return 0
    if isinstance(val, (int, float)):
        # Epoch ms or epoch sec or relative sec
        now = time.time()
        if val > 1e12:
            return max(0, int(val / 1000.0 - now))
        if val > 1e9:
            return max(0, int(val - now))
        return max(0, int(val))
    if isinstance(val, str):
        s = val.strip()
        if not s:
            return 0
        try:
            if s.endswith("Z"):
                s = s[:-1] + "+00:00"
            dt = datetime.fromisoformat(s)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return max(0, int((dt - datetime.now(timezone.utc)).total_seconds()))
        except Exception:
            return 0
    return 0


def _compute_pace(pid, pct_5h):
    now = time.time()
    prev = _prev_samples.get(pid)
    _prev_samples[pid] = (now, pct_5h)
    if not prev:
        if pct_5h >= 80:
            return "fast", 0
        if pct_5h >= 30:
            return "steady", 0
        return "idle", 0
    dt = now - prev[0]
    dp = pct_5h - prev[1]
    if dt < 30 or dp <= 0.05:
        return ("fast" if pct_5h >= 85 else "idle"), 0
    rate_per_sec = dp / dt
    remaining = max(0.0, 100.0 - pct_5h)
    eta = int(remaining / rate_per_sec) if rate_per_sec > 0 else 0
    if rate_per_sec * 3600 >= 25.0:
        return "fast", min(eta, 86400)
    return "steady", min(eta, 86400)


# ---------------- 1. Claude (OAuth + Auto-Refresh) ----------------

def _refresh_claude_token(cred, cred_path=None):
    target_path = cred_path or CLAUDE_CRED_PATH
    with _claude_refresh_lock:
        latest = read_credential(target_path)
        previous = cred.get("claudeAiOauth") or {}
        current = (latest or {}).get("claudeAiOauth") or {}
        if current.get("accessToken") and current != previous:
            cred.update(latest)
            return True
        if not latest:
            return False
        return _refresh_claude_token_locked(cred, target_path)


def _refresh_claude_token_locked(cred, cred_path=None):
    if cred.get(SOURCE_FIELD):
        return False
    oauth = cred.get("claudeAiOauth") or {}
    rt = oauth.get("refreshToken")
    if not rt:
        return False
    payload = {
        "grant_type": "refresh_token",
        "refresh_token": rt,
        "client_id": CLAUDE_CLIENT_ID,
    }
    resp = _http_json(
        "https://platform.claude.com/v1/oauth/token",
        headers={"User-Agent": USER_AGENT},
        data=payload,
        method="POST",
    )
    if "access_token" in resp:
        oauth["accessToken"] = resp["access_token"]
        if resp.get("refresh_token"):
            oauth["refreshToken"] = resp["refresh_token"]
        if resp.get("expires_in"):
            oauth["expiresAt"] = int((time.time() + int(resp["expires_in"])) * 1000)
        cred["claudeAiOauth"] = oauth
        _write_json_secure(cred_path or CLAUDE_CRED_PATH, cred)
        return True
    return False


def _detail_with_timestamps(det):
    if not det:
        return None
    now = time.time()
    out = dict(det)
    out["r5_at"] = round(now + det["r5"], 1) if det.get("r5") else 0
    out["r7_at"] = round(now + det["r7"], 1) if det.get("r7") else 0
    return out


def _fetch_single_claude(cred_path):
    cred = read_credential(cred_path)
    if not cred or not (cred.get("claudeAiOauth") or {}).get("accessToken"):
        return None, "No OAuth token"

    oauth = cred["claudeAiOauth"]
    exp = oauth.get("expiresAt") or 0
    if exp > 1e12:
        exp = exp / 1000.0
    if exp and time.time() > (exp - 120):
        try:
            _refresh_claude_token(cred, cred_path)
            oauth = cred["claudeAiOauth"]
        except Exception:
            pass

    def _call(token):
        return _http_json(
            "https://api.anthropic.com/api/oauth/usage",
            headers={
                "Authorization": f"Bearer {token}",
                "anthropic-beta": "oauth-2025-04-20",
                "User-Agent": USER_AGENT,
            },
        )

    cache_key = str(cred_path)
    single_lkg = globals().setdefault("_CLAUDE_SINGLE_LKG", {})
    single_cd = globals().setdefault("_CLAUDE_SINGLE_CD", {})
    now_ts = time.time()
    cached = single_lkg.get(cache_key)
    cd = single_cd.get(cache_key)
    if cached and cd and now_ts < cd["until"]:
        return dict(cached["data"]), f"OK (cooldown {int(cd['until'] - now_ts)}s)"

    try:
        data = _call(oauth["accessToken"])
    except urllib.error.HTTPError as e:
        if e.code == 401:
            if cred.get(SOURCE_FIELD):
                return None, "CLI token expired"
            try:
                if _refresh_claude_token(cred, cred_path):
                    data = _call(cred["claudeAiOauth"]["accessToken"])
                else:
                    return None, "HTTP 401"
            except Exception as re_err:
                return None, f"Refresh: {type(re_err).__name__}"
        else:
            err_msg = f"HTTP {e.code}"
            if e.code == 429 or e.code >= 500:
                fails = (cached["fails"] if cached else 0) + 1
                ra_raw = e.headers.get("Retry-After") if getattr(e, "headers", None) else None
                try:
                    ra_sec = int(float(ra_raw)) if ra_raw else 0
                except (TypeError, ValueError):
                    ra_sec = 0
                if e.code == 429:
                    wait_sec = max(min(900, 180 * (2 ** min(fails - 1, 3))), min(3600, ra_sec + 15) if ra_sec > 0 else 0)
                else:
                    wait_sec = min(480, 120 * fails)
                single_cd[cache_key] = {"until": now_ts + wait_sec}
                if cached and (now_ts - cached["ts"] < (7200 if e.code == 429 else 1800)):
                    cached["fails"] = fails
                    return dict(cached["data"]), f"OK (cached: {err_msg})"
            return None, err_msg
    except Exception as e:
        err_msg = type(e).__name__
        if cached and (now_ts - cached["ts"] < 1800):
            cached["fails"] = cached.get("fails", 0) + 1
            return dict(cached["data"]), f"OK (cached: {err_msg})"
        return None, err_msg

    five = data.get("five_hour") or {}
    seven = data.get("seven_day") or {}
    has_5h = "utilization" in five
    has_7d = "utilization" in seven
    pct5 = float(five.get("utilization") or 0.0)
    pct7 = float(seven.get("utilization") or 0.0)
    r5 = _parse_iso_to_sec_remaining(five.get("resets_at"))
    r7 = _parse_iso_to_sec_remaining(seven.get("resets_at"))
    out = {
        "has_5h": has_5h,
        "has_7d": has_7d,
        "pct5": pct5,
        "r5": r5,
        "pct7": pct7,
        "r7": r7,
    }
    single_lkg[cache_key] = {"data": dict(out), "ts": now_ts, "fails": 0}
    single_cd.pop(cache_key, None)
    return out, "OK"


def fetch_claude():
    priv, st_priv = _fetch_single_claude(CLAUDE_CRED_PATH)
    work_exists = os.path.exists(CLAUDE_WORK_CRED_PATH)

    if not work_exists or not os.path.exists(CLAUDE_CRED_PATH):
        if work_exists and not os.path.exists(CLAUDE_CRED_PATH):
            priv, st_priv = _fetch_single_claude(CLAUDE_WORK_CRED_PATH)
        if priv is None:
            return None, st_priv
        pace, eta = _compute_pace("claude", priv["pct5"] if priv["has_5h"] else priv["pct7"])
        return {
            "has_5h": priv["has_5h"],
            "has_7d": priv["has_7d"],
            "limit_5h": priv["pct5"],
            "reset_5h_sec": priv["r5"],
            "limit_7d": priv["pct7"],
            "reset_7d_sec": priv["r7"],
            "pace": pace,
            "eta_sec": eta,
        }, "OK"

    work, st_work = _fetch_single_claude(CLAUDE_WORK_CRED_PATH)
    if priv is None and work is None:
        return None, f"Prv:{st_priv} Brf:{st_work}"

    p_pct = (priv["pct7"] if priv["has_7d"] else priv["pct5"]) if priv else 0.0
    p_rst = (priv["r7"] if priv["has_7d"] else priv["r5"]) if priv else 0
    w_pct = (work["pct7"] if work["has_7d"] else work["pct5"]) if work else 0.0
    w_rst = (work["r7"] if work["has_7d"] else work["r5"]) if work else 0
    pace, eta = _compute_pace("claude", max(p_pct, w_pct))
    st = "OK" if (priv and work) else (f"Prv:{st_priv}" if not priv else f"Brf:{st_work}")
    return {
        "has_5h": bool(priv and (priv["has_5h"] or priv["has_7d"])),
        "has_7d": bool(work and (work["has_5h"] or work["has_7d"])),
        "label_top": "Pv",
        "label_bot": "Bf",
        "title_top": "7-DAY" if priv and priv["has_7d"] else "5-HOUR",
        "title_bot": "7-DAY" if work and work["has_7d"] else "5-HOUR",
        "limit_5h": p_pct,
        "reset_5h_sec": p_rst,
        "limit_7d": w_pct,
        "reset_7d_sec": w_rst,
        "priv_detail": _detail_with_timestamps(priv),
        "work_detail": _detail_with_timestamps(work),
        "priv_status": st_priv,
        "work_status": st_work,
        "pace": pace,
        "eta_sec": eta,
    }, st


# ---------------- 2. GPT / Codex (OAuth + Auto-Refresh, Private + Work) ----------------

def _refresh_codex_token(auth, auth_path):
    if auth.get(SOURCE_FIELD):
        return False
    tokens = auth.get("tokens") or {}
    rt = tokens.get("refresh_token")
    if not rt:
        return False
    payload = {
        "grant_type": "refresh_token",
        "refresh_token": rt,
        "client_id": tokens.get("client_id") or auth.get("client_id") or OPENAI_CLIENT_ID,
    }
    resp = _http_json(
        "https://auth.openai.com/oauth/token",
        headers={"User-Agent": USER_AGENT},
        data=payload,
        method="POST",
    )
    if "access_token" in resp:
        tokens["access_token"] = resp["access_token"]
        if resp.get("refresh_token"):
            tokens["refresh_token"] = resp["refresh_token"]
        tokens.pop("id_token", None)
        auth["tokens"] = tokens
        auth["last_refresh"] = datetime.now(timezone.utc).isoformat()
        _write_json_secure(auth_path, auth)
        return True
    return False


def _fetch_single_codex(auth_path):
    auth = read_credential(auth_path)
    tokens = (auth or {}).get("tokens") or {}
    at = tokens.get("access_token")
    if not at:
        return None, "No OAuth token"

    def _call(token):
        hdrs = {
            "Authorization": f"Bearer {token}",
            "User-Agent": USER_AGENT,
        }
        if tokens.get("account_id"):
            hdrs["ChatGPT-Account-Id"] = tokens["account_id"]
        return _http_json("https://chatgpt.com/backend-api/wham/usage", headers=hdrs)

    try:
        data = _call(at)
    except urllib.error.HTTPError as e:
        if e.code == 401:
            try:
                if _refresh_codex_token(auth, auth_path):
                    data = _call(auth["tokens"]["access_token"])
                else:
                    return None, "Refresh fehlgeschlagen"
            except Exception as re:
                return None, f"Refresh: {type(re).__name__}"
        else:
            return None, f"HTTP {e.code}"
    except Exception as e:
        return None, type(e).__name__

    rl = data.get("rate_limit") or {}
    pct5, r5, pct7, r7 = 0.0, 0, 0.0, 0
    has_5h, has_7d = False, False
    for win in (rl.get("primary_window"), rl.get("secondary_window")):
        if not win:
            continue
        pct = float(win.get("used_percent") or 0.0)
        rst = int(win.get("reset_after_seconds") or 0) or _parse_iso_to_sec_remaining(win.get("reset_at"))
        if int(win.get("limit_window_seconds") or 0) <= 6 * 3600:
            pct5, r5, has_5h = pct, rst, True
        else:
            pct7, r7, has_7d = pct, rst, True
    return {
        "has_5h": has_5h,
        "has_7d": has_7d,
        "pct5": pct5,
        "r5": r5,
        "pct7": pct7,
        "r7": r7,
    }, "OK"


def fetch_gpt():
    priv, st_priv = _fetch_single_codex(CODEX_AUTH_PATH)
    work_exists = os.path.exists(CODEX_WORK_AUTH_PATH)

    if not work_exists or not os.path.exists(CODEX_AUTH_PATH):
        work_only = work_exists
        if work_only:
            priv, st_priv = _fetch_single_codex(CODEX_WORK_AUTH_PATH)
        if priv is None:
            return None, st_priv
        pct_main = priv["pct5"] if priv["has_5h"] else priv["pct7"]
        pace, eta = _compute_pace("gpt", pct_main)
        return {
            "has_5h": priv["has_5h"],
            "has_7d": priv["has_7d"],
            "gpt_account": "work" if work_only else "private",
            "limit_5h": priv["pct5"],
            "reset_5h_sec": priv["r5"],
            "limit_7d": priv["pct7"],
            "reset_7d_sec": priv["r7"],
            "pace": pace,
            "eta_sec": eta,
        }, "OK"

    work, st_work = _fetch_single_codex(CODEX_WORK_AUTH_PATH)
    if priv is None and work is None:
        return None, f"Prv:{st_priv} Brf:{st_work}"

    p_pct = (priv["pct7"] if priv["has_7d"] else priv["pct5"]) if priv else 0.0
    p_rst = (priv["r7"] if priv["has_7d"] else priv["r5"]) if priv else 0
    w_pct = (work["pct7"] if work["has_7d"] else work["pct5"]) if work else 0.0
    w_rst = (work["r7"] if work["has_7d"] else work["r5"]) if work else 0
    pace, eta = _compute_pace("gpt", max(p_pct, w_pct))
    st = "OK" if (priv and work) else (f"Prv:{st_priv}" if not priv else f"Brf:{st_work}")
    return {
        "has_5h": bool(priv and (priv["has_5h"] or priv["has_7d"])),
        "has_7d": bool(work and (work["has_5h"] or work["has_7d"])),
        "label_top": "Pv",
        "label_bot": "Bf",
        "title_top": "7-DAY" if priv and priv["has_7d"] else "5-HOUR",
        "title_bot": "7-DAY" if work and work["has_7d"] else "5-HOUR",
        "limit_5h": p_pct,
        "reset_5h_sec": p_rst,
        "limit_7d": w_pct,
        "reset_7d_sec": w_rst,
        "priv_detail": _detail_with_timestamps(priv),
        "work_detail": _detail_with_timestamps(work),
        "priv_status": st_priv,
        "work_status": st_work,
        "pace": pace,
        "eta_sec": eta,
    }, st


# ---------------- 3. GLM / z.ai Coding Plan (API Key) ----------------

def fetch_glm():
    keys = _keys()
    key = (keys.get("z_ai_key") or "").strip()
    if not key:
        return None, "No API key"
    try:
        data = _http_json(
            "https://api.z.ai/api/monitor/usage/quota/limit",
            headers={"Authorization": f"Bearer {key}", "User-Agent": USER_AGENT},
        )
    except urllib.error.HTTPError as e:
        return None, f"HTTP {e.code}"
    except Exception as e:
        return None, type(e).__name__

    limits = (data.get("data") or {}).get("limits") or data.get("limits") or []
    pct5, r5, pct7, r7 = 0.0, 0, 0.0, 0
    for lim in limits:
        ltype = str(lim.get("type") or "").upper()
        unit = lim.get("unit")
        pct = float(lim.get("percentage") or 0.0)
        rst = _parse_iso_to_sec_remaining(lim.get("nextResetTime"))
        if "TOKEN" in ltype or unit in (3, 6):
            if unit == 3 or (pct5 == 0.0 and unit != 6):
                pct5, r5 = pct, rst
            elif unit == 6:
                pct7, r7 = pct, rst
    if pct7 == 0.0 and len(limits) >= 2:
        pct7 = float(limits[1].get("percentage") or 0.0)
        r7 = _parse_iso_to_sec_remaining(limits[1].get("nextResetTime"))
    pace, eta = _compute_pace("glm", pct5)
    return {
        "limit_5h": pct5,
        "reset_5h_sec": r5,
        "limit_7d": pct7,
        "reset_7d_sec": r7,
        "pace": pace,
        "eta_sec": eta,
    }, "OK"


# ---------------- 4. Kimi (kimi.ai / Kimi Code OAuth + Auto-Refresh) ----------------

KIMI_CLIENT_ID = "17e5f671-d194-4dfb-9706-5516cb48c098"


def _refresh_kimi_token(cred):
    if cred.get(SOURCE_FIELD):
        return False
    rt = cred.get("refresh_token")
    if not rt:
        return False
    form = urllib.parse.urlencode({
        "grant_type": "refresh_token",
        "refresh_token": rt,
        "client_id": KIMI_CLIENT_ID,
    })
    resp = _http_json(
        "https://auth.kimi.com/api/oauth/token",
        headers={"Content-Type": "application/x-www-form-urlencoded", "User-Agent": USER_AGENT},
        data=form,
        method="POST",
    )
    if "access_token" in resp:
        cred["access_token"] = resp["access_token"]
        if resp.get("refresh_token"):
            cred["refresh_token"] = resp["refresh_token"]
        cred["expires_at"] = int(time.time() + int(resp.get("expires_in") or 900))
        _write_json_secure(KIMI_CRED_PATH, cred)
        return True
    return False


def fetch_kimi():
    cred = read_credential(KIMI_CRED_PATH)
    keys = _keys()
    token = None
    if cred and cred.get("access_token"):
        if time.time() > float(cred.get("expires_at") or 0) - 60:
            try:
                _refresh_kimi_token(cred)
            except Exception:
                pass
        token = cred.get("access_token")
    else:
        token = (keys.get("kimi_token") or "").strip()
    if not token:
        return None, "No token"

    def _call(tok):
        return _http_json(
            "https://api.kimi.com/coding/v1/usages",
            headers={"Authorization": f"Bearer {tok}", "User-Agent": USER_AGENT},
        )

    try:
        data = _call(token)
    except urllib.error.HTTPError as e:
        if e.code == 401 and cred:
            try:
                if _refresh_kimi_token(cred):
                    data = _call(cred["access_token"])
                else:
                    return None, "HTTP 401"
            except urllib.error.HTTPError as re_err:
                return None, f"HTTP {re_err.code}"
            except Exception as re_err:
                return None, type(re_err).__name__
        else:
            return None, f"HTTP {e.code}"
    except Exception as e:
        return None, type(e).__name__

    pct5, r5, pct7, r7 = 0.0, 0, 0.0, 0
    has5, has7 = False, False
    usage = data.get("usage") or {}
    if usage.get("limit"):
        used = float(usage.get("used") or 0)
        lim = float(usage.get("limit") or 1)
        pct7 = min(100.0, (used / lim) * 100.0)
        r7 = _parse_iso_to_sec_remaining(usage.get("resetTime"))
        has7 = True
    for item in data.get("limits") or []:
        det = item.get("detail") or item
        if "used" not in det and "percentage" not in det:
            continue
        used = float(det.get("used") or 0)
        lim = float(det.get("limit") or 0)
        pct = min(100.0, (used / lim) * 100.0) if lim > 0 else float(det.get("percentage") or 0)
        rst = _parse_iso_to_sec_remaining(det.get("resetTime"))
        win = item.get("window") or {}
        dur = int(win.get("duration") or 0)
        if dur <= 600:
            pct5, r5, has5 = pct, rst, True
        else:
            pct7, r7, has7 = pct, rst, True
    usages = data.get("usages") or {}
    for names, present in ((("limit5h", "limit_5h"), has5), (("limit7d", "limit_7d"), has7)):
        if present:
            continue
        bucket = usages.get(names[0]) or usages.get(names[1]) or {}
        ratio = bucket.get("usedRatio", bucket.get("used_ratio"))
        if ratio is None:
            continue
        pct = max(0.0, min(100.0, float(ratio) * 100.0))
        rst = _parse_iso_to_sec_remaining(bucket.get("resetAt") or bucket.get("reset_at"))
        if names[0] == "limit5h":
            pct5, r5, has5 = pct, rst, True
        else:
            pct7, r7, has7 = pct, rst, True
    pace, eta = _compute_pace("kimi", pct5)
    return {
        "has_5h": has5,
        "has_7d": has7,
        "limit_5h": pct5,
        "reset_5h_sec": r5,
        "limit_7d": pct7,
        "reset_7d_sec": r7,
        "pace": pace,
        "eta_sec": eta,
    }, "OK"


# ---------------- 5. Grok (xAI CLI Proxy OIDC + Auto-Refresh) ----------------

def _get_grok_entry(auth):
    if not isinstance(auth, dict):
        return None, None
    for k, v in auth.items():
        if isinstance(v, dict) and v.get("key"):
            return k, v
    return None, None


def _refresh_grok_token(auth):
    if auth.get(SOURCE_FIELD):
        return False
    k, entry = _get_grok_entry(auth)
    if not entry or not entry.get("refresh_token"):
        return False
    issuer = (entry.get("oidc_issuer") or "https://auth.x.ai").rstrip("/")
    authority = urllib.parse.urlsplit(issuer)
    if authority.scheme != "https" or not authority.hostname or authority.username is not None:
        return False
    client_id = entry.get("oidc_client_id") or "b1a00492-073a-47ea-816f-4c329264a828"
    form = urllib.parse.urlencode({
        "grant_type": "refresh_token",
        "refresh_token": entry["refresh_token"],
        "client_id": client_id,
    })
    resp = _http_json(
        f"{issuer}/oauth2/token",
        headers={"Content-Type": "application/x-www-form-urlencoded", "User-Agent": USER_AGENT},
        data=form,
        method="POST",
    )
    new_tok = resp.get("access_token") or resp.get("id_token")
    if new_tok:
        entry["key"] = new_tok
        if resp.get("refresh_token"):
            entry["refresh_token"] = resp["refresh_token"]
        if resp.get("expires_in"):
            exp_dt = datetime.fromtimestamp(time.time() + int(resp["expires_in"]), tz=timezone.utc)
            entry["expires_at"] = exp_dt.isoformat()
        auth[k] = entry
        _write_json_secure(GROK_AUTH_PATH, auth)
        return True
    return False


def fetch_grok():
    auth = read_credential(GROK_AUTH_PATH)
    keys = _keys()
    _, entry = _get_grok_entry(auth) if auth else (None, None)
    token = None
    if entry:
        exp_rem = _parse_iso_to_sec_remaining(entry.get("expires_at"))
        if entry.get("expires_at") and exp_rem < 120:
            try:
                _refresh_grok_token(auth)
                _, entry = _get_grok_entry(auth)
            except Exception:
                pass
        token = entry.get("key")
    else:
        token = (keys.get("grok_key") or "").strip()

    if not token:
        return None, "No token"

    def _call(tok):
        headers = {"Authorization": f"Bearer {tok}", "User-Agent": USER_AGENT}
        if entry:
            headers["X-XAI-Token-Auth"] = "xai-grok-cli"
        return _http_json(
            "https://cli-chat-proxy.grok.com/v1/billing?format=credits",
            headers=headers,
        )

    try:
        data = _call(token)
    except urllib.error.HTTPError as e:
        if e.code == 401 and auth and _refresh_grok_token(auth):
            _, entry = _get_grok_entry(auth)
            data = _call(entry["key"])
        else:
            return None, f"HTTP {e.code}"
    except Exception as e:
        return None, type(e).__name__

    cfg = data.get("config") or data
    if "creditUsagePercent" not in cfg:
        return None, "No limit data"
    pct = float(cfg.get("creditUsagePercent") or 0.0)
    period = cfg.get("currentPeriod") or {}
    end_iso = period.get("end") or cfg.get("billingPeriodEnd")
    r_sec = _parse_iso_to_sec_remaining(end_iso)
    ptype = str(period.get("type") or "").upper()
    if "WEEKLY" in ptype or r_sec > 86400:
        pct5, r5, pct7, r7 = 0.0, 0, pct, r_sec
        has_5h, has_7d = False, True
    else:
        pct5, r5, pct7, r7 = pct, r_sec, pct, r_sec
        has_5h, has_7d = True, False
    pace, eta = _compute_pace("grok", pct)
    return {
        "has_5h": has_5h,
        "has_7d": has_7d,
        "limit_5h": pct5,
        "reset_5h_sec": r5,
        "limit_7d": pct7,
        "reset_7d_sec": r7,
        "pace": pace,
        "eta_sec": eta,
    }, "OK"


# ---------------- 6. Gemini (Google Gemini CLI OAuth + Auto-Refresh) ----------------

def _refresh_gemini_token(cred):
    if cred.get(SOURCE_FIELD):
        return False
    rt = cred.get("refresh_token")
    cid = cred.get("client_id")
    csec = cred.get("client_secret")
    if not rt or not cid or not csec:
        return False
    params = {
        "grant_type": "refresh_token",
        "refresh_token": rt,
        "client_id": cid,
    }
    if csec:
        params["client_secret"] = csec
    resp = _http_json(
        "https://oauth2.googleapis.com/token",
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        data=urllib.parse.urlencode(params),
        method="POST",
    )
    if "access_token" in resp:
        cred["access_token"] = resp["access_token"]
        if resp.get("expires_in"):
            cred["expiry_date"] = int((time.time() + int(resp["expires_in"])) * 1000)
        _write_json_secure(GEMINI_CRED_PATH, cred)
        return True
    return False


def fetch_gemini():
    cred = read_credential(GEMINI_CRED_PATH) or {}
    keys = _keys()
    token = cred.get("access_token") or (keys.get("gemini_token") or "").strip()
    if not token:
        return None, "No token"

    exp = float(cred.get("expiry_date") or 0)
    if exp > 1e12:
        exp = exp / 1000.0
    if cred.get("refresh_token") and exp and time.time() > (exp - 120):
        try:
            _refresh_gemini_token(cred)
            token = cred.get("access_token") or token
        except Exception:
            pass

    # Server-side quota grouping depends on the 'aidev_client' token in the User-Agent;
    # without it, the Gemini quota group is omitted from the response.
    UA = ("antigravity/cli/1.5.19 (aidev_client; os_type=linux; "
          "arch=arm64; cl=1031513713; auth_method=consumer)")

    def _call(tok):
        hdrs = {"Authorization": f"Bearer {tok}", "User-Agent": UA}
        return _http_json(
            "https://daily-cloudcode-pa.googleapis.com/v1internal:retrieveUserQuotaSummary",
            headers=hdrs,
            data={},
            method="POST",
        )

    try:
        data = _call(token)
    except urllib.error.HTTPError as e:
        if e.code == 401:
            refreshed = False
            if cred.get("refresh_token"):
                try:
                    refreshed = bool(_refresh_gemini_token(cred))
                except Exception:
                    refreshed = False
            if not refreshed:
                import shutil, subprocess
                agy_bin = shutil.which("agy")
                if agy_bin:
                    try:
                        subprocess.run(
                            [agy_bin, "--print", "/usage", "--print-timeout", "30s"],
                            timeout=35, check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                        )
                        fresh = read_agy_gemini_keyring()
                        if fresh and fresh.get("access_token") and fresh["access_token"] != token:
                            cred = {**cred, "access_token": fresh["access_token"]}
                            if fresh.get("expiry_date"):
                                cred["expiry_date"] = fresh["expiry_date"]
                            refreshed = True
                    except Exception:
                        pass
            if refreshed:
                try:
                    data = _call(cred["access_token"])
                except Exception as e2:
                    return None, type(e2).__name__
            else:
                return None, f"HTTP {e.code}"
        else:
            return None, f"HTTP {e.code}"
    except Exception as e:
        return None, type(e).__name__

    # Gemini-Gruppe waehlen (Fallback: erste Gruppe)
    groups = data.get("groups") or []
    gem = None
    for g in groups:
        bids = [str(b.get("bucketId") or "").lower() for b in (g.get("buckets") or [])]
        name = str(g.get("displayName") or "").lower()
        if any(b.startswith("gemini") for b in bids) or "gemini" in name:
            gem = g
            break
    if gem is None and groups:
        gem = groups[0]

    pct5, r5, pct7, r7 = 0.0, 0, 0.0, 0
    has5, has7 = False, False
    for b in (gem.get("buckets") or []) if gem else []:
        rem = b.get("remainingFraction")
        if rem is None:
            continue
        used = max(0.0, min(100.0, (1.0 - float(rem)) * 100.0))
        rst = _parse_iso_to_sec_remaining(b.get("resetTime"))
        win = str(b.get("window") or "").lower()
        if win == "5h":
            has5 = True
            pct5, r5 = used, rst
        elif "week" in win:
            has7 = True
            pct7, r7 = used, rst
    pace, eta = _compute_pace("gemini", pct5)
    return {
        "has_5h": has5,
        "has_7d": has7,
        "limit_5h": pct5,
        "reset_5h_sec": r5,
        "limit_7d": pct7,
        "reset_7d_sec": r7,
        "pace": pace,
        "eta_sec": eta,
    }, "OK"


FETCHERS = {
    "claude": fetch_claude,
    "gpt": fetch_gpt,
    "gemini": fetch_gemini,
    "kimi": fetch_kimi,
    "glm": fetch_glm,
    "grok": fetch_grok,
}


def get_credentials_status():
    def loaded_dict(path):
        return read_credential(path) or {}

    def nested_access(auth, group, field):
        tokens = auth.get(group)
        return isinstance(tokens, dict) and bool(tokens.get(field))

    keys = _keys()
    codex_files = (CODEX_AUTH_PATH, CODEX_WORK_AUTH_PATH)
    _, grok = _get_grok_entry(loaded_dict(GROK_AUTH_PATH))
    return {
        "claude": nested_access(loaded_dict(CLAUDE_CRED_PATH), "claudeAiOauth", "accessToken"),
        "gpt": any(nested_access(loaded_dict(path), "tokens", "access_token") for path in codex_files),
        "gemini": bool(loaded_dict(GEMINI_CRED_PATH).get("access_token") or (keys.get("gemini_token") or "").strip()),
        "glm": bool((keys.get("z_ai_key") or "").strip()),
        "kimi": bool(loaded_dict(KIMI_CRED_PATH).get("access_token") or (keys.get("kimi_token") or "").strip()),
        "grok": bool(grok or (keys.get("grok_key") or "").strip()),
    }


def save_api_keys(patch):
    with _keys_lock:
        saved = _read_json(KEYS_PATH)
        saved = dict(saved) if isinstance(saved, dict) else {}
        updated = dict(saved)
        for field, value in patch.items():
            if field in KEY_ENV and not value:
                updated.pop(field, None)
        if updated != saved:
            if updated:
                _write_json_secure(KEYS_PATH, updated)
            else:
                os.unlink(KEYS_PATH)
        for field, value in patch.items():
            if field in KEY_ENV:
                if value:
                    _session_keys[field] = value
                else:
                    _session_keys.pop(field, None)


def reset_times(providers, sampled_at=None):
    sampled_at = time.time() if sampled_at is None else sampled_at
    result = []
    for provider in providers:
        item = dict(provider)
        for window in ("5h", "7d"):
            relative, absolute = f"reset_{window}_sec", f"reset_{window}_at"
            if absolute not in item:
                seconds = item.get(relative, 0)
                item[absolute] = sampled_at + seconds if seconds > 0 else 0
        result.append(item)
    return result


def current_limits(providers):
    now = time.time()
    return [
        {**p, "reset_5h_sec": max(0, int(p["reset_5h_at"] - now)),
         "reset_7d_sec": max(0, int(p["reset_7d_at"] - now))}
        for p in providers
    ]


def parse_limits(data, sampled_at=None):
    """Validate the provider shape accepted from a push, cache or upstream."""
    if not isinstance(data, list) or not 1 <= len(data) <= len(PROVIDER_META):
        raise ValueError("Expected a non-empty list of providers")
    known = {pid: (name, color) for pid, name, color in PROVIDER_META}
    result = []
    for item in data:
        if not isinstance(item, dict) or not isinstance(item.get("id"), str) or item["id"] not in known:
            raise ValueError("Unknown provider")
        pid = item["id"]
        name, color = known.pop(pid)
        provider = {"id": pid, "name": name, "color": color}
        for field in ("limit_5h", "limit_7d", "reset_5h_sec", "reset_7d_sec",
                      "reset_5h_at", "reset_7d_at", "eta_sec"):
            if field in item or not field.endswith("_at"):
                value = item.get(field, 0)
                if type(value) not in (int, float) or not 0 <= value <= 253402300799:
                    raise ValueError(f"Invalid {field}")
                provider[field] = min(100, value) if field.startswith("limit_") else value
        for field in ("configured", "has_5h", "has_7d"):
            if field in item:
                if type(item[field]) is not bool:
                    raise ValueError(f"Invalid {field}")
                provider[field] = item[field]
        for field in ("pace", "status_msg", "label_top", "label_bot", "title_top", "title_bot"):
            if field in item:
                if not isinstance(item[field], str):
                    raise ValueError(f"Invalid {field}")
                provider[field] = item[field][:120]
        if pid == "gpt" and item.get("gpt_account") in ("private", "work"):
            provider["gpt_account"] = item["gpt_account"]
            provider["name"] = "GPT Beruf" if item["gpt_account"] == "work" else "GPT Privat"
        provider.setdefault("pace", "idle")
        result.append(provider)
    return reset_times(result, sampled_at)


def read_manual_limits():
    try:
        return parse_limits(_read_json(LIMITS_PATH), LIMITS_PATH.stat().st_mtime)
    except (OSError, ValueError):
        return []


def demo_limits():
    specs = (
        (47, 96, 0, 165600, False, True),      # Claude: 7d reset in ~1d 22h
        (62, 38, 11400, 384000, True, True),   # GPT: 5h + 7d
        (37, 52, 9600, 468000, True, True),    # Gemini: 5h + 7d
        (24, 19, 2580, 512000, True, True),    # Kimi: 5h in 43m + 7d
        (74, 55, 0, 392400, False, True),      # GLM: 7d in ~4d 13h
        (89, 71, 0, 273600, False, True),      # Grok: 7d in ~3d 04h
    )
    results = []
    for (pid, name, color), (short_pct, long_pct, r5, r7, has5, has7) in zip(PROVIDER_META, specs):
        main_pct = short_pct if has5 else long_pct
        results.append({
            "id": pid, "name": name, "color": color,
            "has_5h": has5, "has_7d": has7,
            "limit_5h": short_pct, "limit_7d": long_pct,
            "reset_5h_sec": r5, "reset_7d_sec": r7,
            "pace": "fast" if main_pct >= 80 else ("steady" if main_pct >= 55 else "idle"),
            "eta_sec": 0,
        })
    return reset_times(results, _demo_started)


def select_limits(live, manual, is_demo, enabled=None):
    if is_demo:
        return current_limits([p for p in demo_limits() if not enabled or p["id"] in enabled]), "demo"
    if enabled is not None:
        live = [p for p in live if p["id"] in enabled]
        manual = [p for p in manual if p["id"] in enabled]
    if any(p.get("configured", True) for p in live):
        return current_limits(live), "live"
    if any(p.get("configured", True) for p in manual):
        return current_limits(manual), "manual"
    return current_limits(live), "offline"


def upstream_url():
    return (os.environ.get("AI_LIMITS_UPSTREAM_URL") or os.environ.get("MAC_UPSTREAM_URL")
            or _keys().get("mac_upstream_url") or "").strip()


def fetch_all_live(enabled=None):
    """Fetch live limits from Mac upstream (if configured) or directly from all providers."""
    upstream = upstream_url()
    if upstream and (enabled is None or enabled):
        try:
            url = urllib.parse.urlsplit(upstream)
            auth = os.environ.get("AI_LIMITS_UPSTREAM_AUTH", "")
            local = url.hostname in ("127.0.0.1", "::1", "localhost")
            if url.username or url.password or (url.scheme != "https" and not (url.scheme == "http" and local and not auth)):
                raise ValueError("Upstream requires HTTPS or local HTTP without credentials")
            headers = {"Authorization": "Basic " + base64.b64encode(auth.encode()).decode()} if auth else None
            data = _http_json(upstream, headers=headers, timeout=8)
            provs = parse_limits(data.get("providers"))
            if enabled is not None:
                provs = [p for p in provs if p["id"] in enabled]
            statuses = {p["id"]: "UPSTREAM" if p.get("configured", True) else p.get("status_msg", "Keine Daten") for p in provs}
            if (not data.get("is_demo") and data.get("data_source", "live") == "live"
                    and any(p.get("configured", True) for p in provs)):
                return provs, statuses, True
        except Exception:
            pass  # Fall back to locally configured providers.

    results = []
    statuses = {}
    any_live = False

    now_ts = time.time()
    lkg = globals().setdefault("_LKG_CACHE", {})
    cooldowns = globals().setdefault("_PROVIDER_COOLDOWN", {})
    for pid, name, color in PROVIDER_META:
        if enabled is not None and pid not in enabled:
            continue

        # Respect active rate-limit / backoff cooldown or Claude's gentle 180s usage cadence
        fn = FETCHERS[pid]
        cached = lkg.get(pid)
        cd = cooldowns.get(pid)
        if cached and cd and now_ts < cd["until"] and cached.get("fn_id") == id(fn):
            any_live = True
            healed = dict(cached["entry"])
            healed["stale"] = True
            statuses[pid] = f"OK (cooldown {int(cd['until'] - now_ts)}s)"
            results.append(healed)
            continue
        if pid == "claude" and fn is fetch_claude and cached and cached.get("fn_id") == id(fn) and (now_ts - cached["ts"] < 300) and cached.get("fails", 0) == 0:
            any_live = True
            statuses[pid] = "OK"
            results.append(dict(cached["entry"]))
            continue

        try:
            res, status_msg = fn()
        except Exception as e:
            res, status_msg = None, type(e).__name__
        statuses[pid] = status_msg
        if res is not None and (res.get("has_5h", True) or res.get("has_7d", True)):
            any_live = True
            if pid == "gpt" and res.get("gpt_account"):
                name = "GPT Beruf" if res["gpt_account"] == "work" else "GPT Privat"
            entry = reset_times([{
                "id": pid,
                "name": name,
                "color": color,
                "configured": True,
                **res,
            }])[0]
            lkg[pid] = {"entry": dict(entry), "ts": now_ts, "fails": 0, "fn_id": id(fn)}
            cooldowns.pop(pid, None)
            results.append(entry)
        else:
            if res is not None:
                statuses[pid] = status_msg = "No limit data"
            s_msg = str(status_msg)
            is_rate_limit = "429" in s_msg
            is_transient = is_rate_limit or any(
                k in s_msg for k in ("HTTP 5", "Timeout", "URLError", "Reset", "timed out", "Temporary")
            )
            if is_rate_limit:
                prev_fails = (cached["fails"] if cached else 0) + 1
                wait_sec = min(900, 180 * (2 ** min(prev_fails - 1, 3)))
                cooldowns[pid] = {"until": now_ts + wait_sec, "reason": s_msg}
            elif is_transient:
                prev_fails = (cached["fails"] if cached else 0) + 1
                wait_sec = min(480, 120 * (2 ** min(prev_fails - 1, 2)))
                cooldowns[pid] = {"until": now_ts + wait_sec, "reason": s_msg}

            max_age = 7200 if is_rate_limit else 1800
            if cached and is_transient and (now_ts - cached["ts"] < max_age):
                cached["fails"] = cached.get("fails", 0) + 1
                any_live = True
                healed = dict(cached["entry"])
                healed["stale"] = True
                healed["status_msg"] = f"Cached ({status_msg})"
                statuses[pid] = f"OK (cached: {status_msg})"
                results.append(healed)
            else:
                results.append({
                    "id": pid,
                    "name": name,
                    "color": color,
                    "configured": False,
                    "limit_5h": 0.0,
                    "reset_5h_sec": 0,
                    "limit_7d": 0.0,
                    "reset_7d_sec": 0,
                    "pace": "idle",
                    "eta_sec": 0,
                    "status_msg": status_msg,
                })

    return reset_times(results), statuses, any_live


def _fetch_claude_sessions_single(cred_path, account_label="privat", limit=25):
    """Fetch Claude Code remote sessions for a single account credential file."""
    cred = read_credential(cred_path)
    if not cred or not (cred.get("claudeAiOauth") or {}).get("accessToken"):
        return [], "No OAuth token"

    def _call(token):
        return _http_json(
            f"https://api.anthropic.com/v1/code/sessions?limit={int(limit)}",
            headers={
                "Authorization": f"Bearer {token}",
                "anthropic-beta": "ccr-byoc-2025-07-29",
                "anthropic-version": "2023-06-01",
                "User-Agent": USER_AGENT,
            },
        )

    oauth = cred["claudeAiOauth"]
    try:
        resp = _call(oauth["accessToken"])
    except urllib.error.HTTPError as e:
        if e.code == 401 and _refresh_claude_token(cred, cred_path=cred_path):
            resp = _call(cred["claudeAiOauth"]["accessToken"])
        else:
            return [], f"HTTP {e.code}"
    except Exception as e:
        return [], type(e).__name__

    out = []
    for s in resp.get("data") or []:
        conn = s.get("connection_status") == "connected"
        st_raw = str(s.get("session_status") or "").lower()
        top_status = str(s.get("status") or "").lower()
        worker_st = str(s.get("worker_status") or "").lower()
        bucket_st = str(s.get("status_bucket") or "").lower()
        meta = s.get("external_metadata") or {}
        cfg = s.get("config") or {}
        turn = meta.get("turn") or {}
        turn_st = str(turn.get("status") or "").lower()
        turn_running = bool(turn.get("started_at")) and (not turn.get("ended_at") or int(turn.get("started_at") or 0) > int(turn.get("ended_at") or 0))
        is_archived = top_status == "archived" or bucket_st == "completed"
        needs_input = (not is_archived) and (
            st_raw in ("requires_action", "waiting_for_input", "needs_input", "permission_required")
            or worker_st in ("requires_action", "permission_required", "awaiting_permission")
            or turn_st in ("requires_action", "waiting_for_input", "needs_input", "permission_required")
            or bool(meta.get("pending_permission") or turn.get("pending_permission"))
        )
        active = (not is_archived) and (
            worker_st in ("running", "working", "busy", "streaming", "active")
            or bucket_st in ("working", "running")
            or bool(s.get("foreground_active"))
            or turn_running
            or st_raw in ("running", "working", "active")
        )

        ctx = meta.get("context_usage") or {}
        max_t = float(ctx.get("max_tokens") or 0)
        used_t = float(ctx.get("used_tokens") or 0)
        ctx_pct = round((used_t / max_t) * 100.0, 1) if max_t > 0 else 0.0

        repo = ""
        for o in cfg.get("outcomes") or []:
            gi = o.get("git_info") or {}
            if gi.get("repo"):
                repo = gi["repo"].split("/")[-1]
                break

        model = str(cfg.get("model") or s.get("configured_model") or "").replace("claude-", "")
        out.append({
            "id": s.get("id"),
            "title": s.get("title") or repo or s.get("id") or "Session",
            "repo": repo,
            "model": model,
            "account": account_label,
            "connected": conn,
            "active": active,
            "needs_input": needs_input,
            "ctx_pct": ctx_pct,
            "updated_at": s.get("updated_at") or s.get("created_at") or "",
            "url": f"https://claude.ai/code/{s.get('id')}" if s.get("id") else "",
        })
    return out, "OK"


def fetch_claude_sessions(limit=25):
    """Fetch Claude Code remote sessions via /v1/code/sessions for primary and optional 2nd account."""
    accounts = [("privat", CLAUDE_CRED_PATH)]
    if os.path.exists(CLAUDE_WORK_CRED_PATH):
        accounts.append(("beruf", CLAUDE_WORK_CRED_PATH))

    combined = []
    seen_ids = set()
    statuses = []
    for label, path in accounts:
        items, st = _fetch_claude_sessions_single(path, account_label=label, limit=limit)
        statuses.append(st)
        for item in items:
            sid = item.get("id")
            if sid and sid in seen_ids:
                continue
            if sid:
                seen_ids.add(sid)
            combined.append(item)

    if not combined and all(s != "OK" for s in statuses):
        return [], statuses[0] if statuses else "No OAuth token"

    connected = sorted(
        [x for x in combined if x["connected"]],
        key=lambda x: (1 if x["needs_input"] else 0, 1 if x["active"] else 0, x["updated_at"] or ""),
        reverse=True,
    )
    disconnected = sorted(
        [x for x in combined if not x["connected"]],
        key=lambda x: x["updated_at"] or "",
        reverse=True,
    )
    return (connected + disconnected)[:24], ("OK" if "OK" in statuses else statuses[0])


def fetch_codex_sessions(auth_path, local_sessions_dir=None, limit=12):
    """Fetch OpenAI Codex Cloud Tasks and local CLI sessions (best-effort, zero extra deps)."""
    out = []
    seen_ids = set()
    cloud_status = "no-auth"

    auth = read_credential(auth_path) if auth_path else None
    tokens = (auth or {}).get("tokens") or {}
    access_token = tokens.get("access_token") or (auth or {}).get("access_token")
    account_id = tokens.get("account_id") or (auth or {}).get("account_id")
    if access_token:
        hdrs = {
            "Authorization": f"Bearer {access_token}",
            "User-Agent": USER_AGENT,
            "Accept": "application/json",
        }
        if account_id:
            hdrs["ChatGPT-Account-Id"] = str(account_id)
        try:
            resp = _http_json(
                f"https://chatgpt.com/backend-api/wham/tasks/list?limit={int(limit)}&task_filter=current",
                headers=hdrs,
                timeout=8,
            )
            items = resp.get("items") or resp.get("tasks") or []
            for t in items:
                tid = str(t.get("id") or "")
                if not tid or tid in seen_ids:
                    continue
                seen_ids.add(tid)
                td = t.get("task_status_display") or {}
                st_raw = str(t.get("status") or td.get("state") or "").lower()
                is_run = st_raw in ("in_progress", "running", "pending", "queued", "working")
                needs_inp = st_raw in ("needs_input", "requires_action", "waiting_for_input")
                ts_val = t.get("updated_at") or t.get("created_at") or ""
                if isinstance(ts_val, (int, float)) and ts_val > 1e9:
                    ts_iso = datetime.fromtimestamp(ts_val, tz=timezone.utc).isoformat()
                else:
                    ts_iso = str(ts_val)
                repo = ""
                env = t.get("environment") or {}
                if isinstance(env, dict):
                    repo = str(env.get("label") or env.get("repo_name") or "").split("/")[-1]
                out.append({
                    "id": tid,
                    "title": t.get("title") or repo or f"Task {tid[:8]}",
                    "repo": repo,
                    "model": str(t.get("model") or "codex-cloud"),
                    "connected": is_run or needs_inp,
                    "active": is_run,
                    "needs_input": needs_inp,
                    "ctx_pct": 0.0,
                    "updated_at": ts_iso,
                    "url": f"https://chatgpt.com/codex/tasks/{tid}",
                    "source": "cloud",
                })
            cloud_status = "OK"
        except urllib.error.HTTPError as e:
            cloud_status = f"HTTP {e.code}"
        except Exception as e:
            cloud_status = type(e).__name__

    if local_sessions_dir:
        sdir = os.path.expanduser(str(local_sessions_dir))
        if os.path.isdir(sdir):
            cand = []
            for root, _dirs, files in os.walk(sdir):
                for fn in files:
                    if fn.endswith(".jsonl"):
                        fp = os.path.join(root, fn)
                        try:
                            cand.append((os.path.getmtime(fp), fp))
                        except OSError:
                            pass
            cand.sort(reverse=True)
            now = time.time()
            for mtime, fp in cand[:limit]:
                sid = os.path.splitext(os.path.basename(fp))[0]
                if sid in seen_ids:
                    continue
                seen_ids.add(sid)
                title, repo, model = sid, "", "codex-cli"
                try:
                    with open(fp, "r", encoding="utf-8", errors="ignore") as f:
                        for _ in range(12):
                            line = f.readline()
                            if not line:
                                break
                            obj = json.loads(line)
                            p = obj.get("payload") or {}
                            if obj.get("type") == "session_meta" and isinstance(p, dict):
                                cwd = p.get("cwd") or ""
                                if cwd:
                                    repo = os.path.basename(cwd.rstrip("/\\"))
                                if p.get("model"):
                                    model = str(p.get("model"))
                            elif obj.get("type") == "event_msg" and isinstance(p, dict):
                                msg = p.get("message") or ""
                                if msg and title == sid:
                                    title = str(msg).strip().splitlines()[0][:64]
                            elif obj.get("type") == "response_item" and isinstance(p, dict) and p.get("role") == "user":
                                content = p.get("content") or []
                                if isinstance(content, list):
                                    for c in content:
                                        txt = (c.get("text") or "").strip() if isinstance(c, dict) else ""
                                        if txt and not txt.startswith("<") and title == sid:
                                            title = txt.splitlines()[0][:64]
                                            break
                except Exception:
                    pass
                is_recent = (now - mtime) < 180
                out.append({
                    "id": sid,
                    "title": title if title != sid else (repo or f"Codex {sid[-8:]}"),
                    "repo": repo,
                    "model": model,
                    "connected": is_recent,
                    "active": is_recent,
                    "needs_input": False,
                    "ctx_pct": 0.0,
                    "updated_at": datetime.fromtimestamp(mtime, tz=timezone.utc).isoformat(),
                    "url": "https://chatgpt.com/codex",
                    "source": "local",
                })

    active_list = [x for x in out if x["connected"] or x["needs_input"]]
    done_list = sorted([x for x in out if not (x["connected"] or x["needs_input"])], key=lambda x: x["updated_at"], reverse=True)
    status = "OK" if (cloud_status == "OK" or out) else cloud_status
    return (active_list + done_list)[:limit], status
