"""Normalize supported CLI credential formats without retaining extra tokens."""

import base64
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys

from local_data import read_json

OAUTH_FILES = {
    "claude": "claude_credentials.json",
    "claude-work": "claude_work_credentials.json",
    "codex": "codex_auth.json",
    "codex-work": "codex_work_auth.json",
    "gemini": "gemini_oauth.json",
    "kimi": "kimi_credentials.json",
    "grok": "grok_auth.json",
}
SOURCE_FIELD = "_ai_limits_source"


def normalize_oauth(slot, value, *, include_refresh=False):
    if not isinstance(value, dict):
        return None
    kind = str(slot or "").split("-")[0]
    if kind == "claude":
        group, fields, refresh = "claudeAiOauth", ("accessToken", "expiresAt"), ("refreshToken",)
    elif kind in ("codex", "gpt"):
        group, fields, refresh = "tokens", ("access_token", "account_id"), ("refresh_token", "client_id")
    elif kind == "grok":
        group = "https://accounts.x.ai/sign-in"
        if group not in value:
            group = next((key for key, item in value.items() if isinstance(item, dict) and item.get("key")), None)
            if group is None:
                return None
        fields, refresh = ("key", "expires_at"), ("refresh_token", "oidc_client_id", "oidc_issuer")
    elif kind == "gemini":
        group, fields, refresh = None, ("access_token", "expiry_date"), ("refresh_token", "client_id", "client_secret")
    elif kind == "kimi":
        group, fields, refresh = None, ("access_token", "expires_at"), ("refresh_token",)
        if "access_token" not in value:
            value = {
                **value, "access_token": value.get("accessToken"),
                "refresh_token": value.get("refreshToken"), "expires_at": value.get("expiresAt"),
            }
    else:
        return None

    tokens = value if group is None else value.get(group)
    if not isinstance(tokens, dict) or not isinstance(tokens.get(fields[0]), str) or not tokens[fields[0]].strip():
        return None
    permitted = fields + refresh if include_refresh else fields
    clean = {key: tokens[key] for key in permitted if key in tokens and type(tokens[key]) in (int, float, str)}
    if kind in ("codex", "gpt"):
        if include_refresh and isinstance(value.get("client_id"), str):
            clean.setdefault("client_id", value["client_id"])
    if kind == "kimi" and isinstance(clean.get("expires_at"), (int, float)) and clean["expires_at"] > 1e12:
        clean["expires_at"] /= 1000
    return clean if group is None else {group: clean}


def _parse_agy_gemini_blob(raw_bytes):
    if not raw_bytes:
        return None
    txt = raw_bytes.decode("utf-8", errors="ignore").strip("\x00").strip()
    if not txt.startswith("{") and not txt.startswith("go-keyring"):
        txt = raw_bytes.decode("utf-16-le", errors="ignore").strip("\x00").strip()
    m = re.match(r"^go-keyring-base64[:;](.*)$", txt, re.S)
    if m:
        try:
            txt = base64.b64decode(m.group(1)).decode("utf-8", "replace")
        except Exception:
            return None
    elif txt.startswith("go-keyring-chunked"):
        return None
    try:
        blob = json.loads(txt)
    except ValueError:
        return None
    tok = blob.get("token", blob) if isinstance(blob, dict) else None
    if not isinstance(tok, dict) or not tok.get("access_token"):
        return None
    out = {"access_token": tok["access_token"]}
    if tok.get("refresh_token"):
        out["refresh_token"] = tok["refresh_token"]
    exp = tok.get("expiry") or tok.get("expiry_date")
    if isinstance(exp, (int, float)):
        out["expiry_date"] = exp
    elif isinstance(exp, str) and exp.strip():
        try:
            dt = datetime.fromisoformat(exp.replace("Z", "+00:00"))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            out["expiry_date"] = int(dt.timestamp() * 1000)
        except ValueError:
            pass
    return out


def read_agy_gemini_keyring():
    """Read Gemini OAuth token stored by Antigravity CLI (agy) from the OS keyring (macOS/Windows/Linux)."""
    try:
        if sys.platform == "win32":
            import ctypes
            from ctypes import wintypes

            class _Cred(ctypes.Structure):
                _fields_ = [
                    ("flags", wintypes.DWORD), ("type", wintypes.DWORD),
                    ("target", wintypes.LPWSTR), ("comment", wintypes.LPWSTR),
                    ("modified", wintypes.FILETIME), ("size", wintypes.DWORD),
                    ("blob", ctypes.c_void_p), ("persistence", wintypes.DWORD),
                    ("attribute_count", wintypes.DWORD), ("attributes", ctypes.c_void_p),
                    ("alias", wintypes.LPWSTR), ("username", wintypes.LPWSTR),
                ]

            advapi = ctypes.windll.advapi32
            cred = ctypes.POINTER(_Cred)()
            advapi.CredReadW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.POINTER(type(cred))]
            advapi.CredReadW.restype = wintypes.BOOL
            advapi.CredFree.argtypes = [ctypes.c_void_p]
            advapi.CredFree.restype = None
            if not advapi.CredReadW("gemini:antigravity", 1, 0, ctypes.byref(cred)):
                return None
            try:
                raw = ctypes.string_at(cred.contents.blob, cred.contents.size)
            finally:
                advapi.CredFree(cred)
            return _parse_agy_gemini_blob(raw)
        if sys.platform == "darwin":
            res = subprocess.run(
                ["/usr/bin/security", "find-generic-password", "-s", "gemini", "-a", "antigravity", "-w"],
                capture_output=True, timeout=15, check=False,
            )
            return _parse_agy_gemini_blob(res.stdout) if res.returncode == 0 else None
        if shutil.which("secret-tool"):
            res = subprocess.run(
                ["secret-tool", "lookup", "service", "gemini", "username", "antigravity"],
                capture_output=True, timeout=10, check=False,
            )
            return _parse_agy_gemini_blob(res.stdout) if res.returncode == 0 else None
    except Exception:
        return None
    return None


def read_credential(path):
    value = read_json(path)
    if not isinstance(value, dict):
        return None
    source = value.get(SOURCE_FIELD)
    if not isinstance(source, str):
        return value
    if source == "keyring:agy-gemini":
        res = normalize_oauth("gemini", read_agy_gemini_keyring()) or value
        if isinstance(res, dict):
            res[SOURCE_FIELD] = source
        return res
    slot = next((slot for slot, filename in OAUTH_FILES.items() if filename == Path(path).name), None)
    source_path = Path(source)
    if slot is None or not source_path.is_absolute():
        return None
    # Reload access tokens after the owning CLI rotates them. A CLI logout or
    # removed source also disables its monitor copy.
    res = normalize_oauth(slot, read_json(source_path))
    if isinstance(res, dict):
        res[SOURCE_FIELD] = source
    return res
