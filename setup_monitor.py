"""Configure AI Limits Monitor from your existing local CLI sign-ins."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

import fetcher
import local_data
from oauth_import import OAUTH_FILES, SOURCE_FIELD, normalize_oauth, read_agy_gemini_keyring

SLOT_PROVIDER = {
    "claude": "claude", "claude-work": "claude",
    "codex": "gpt", "codex-work": "gpt",
    **{p: p for p in ("gemini", "kimi", "grok")},
}
SLOT_NAMES = {
    "claude": "Claude Code", "claude-work": "Claude Beruf",
    "codex": "Codex Privat", "codex-work": "Codex Beruf",
    "gemini": "Gemini CLI", "kimi": "Kimi Code", "grok": "Grok Build",
}


def cli_paths(home, codex_work_home, codex_role):
    def profile(env, relative):
        return Path(os.environ.get(env) or home / relative).expanduser()

    claude = profile("CLAUDE_CONFIG_DIR", ".claude")
    codex = profile("CODEX_HOME", ".codex")
    gemini = profile("GEMINI_CLI_HOME", "") / ".gemini"
    kimi = profile("KIMI_SHARE_DIR", ".kimi")
    kimi_code = profile("KIMI_CODE_HOME", ".kimi-code")
    grok = profile("GROK_HOME", ".grok")
    paths = {
        "claude": [claude / ".credentials.json"],
        "codex": [codex / "auth.json"] if codex_role == "private" else [],
        "codex-work": [codex / "auth.json"] if codex_role == "work" else [],
        "gemini": [gemini / "oauth_creds.json"],
        "kimi": [
            kimi_code / "credentials" / "kimi-code.json",
            kimi_code / "credentials" / "managed:kimi-code.json",
            kimi / "credentials" / "kimi-code.json",
        ],
        "grok": [grok / "auth.json"],
    }
    if codex_work_home:
        paths["codex-work"] = [Path(codex_work_home).expanduser() / "auth.json"]
    return paths


def windows_codex_login(account):
    import ctypes
    from ctypes import wintypes

    class Credential(ctypes.Structure):
        _fields_ = [
            ("flags", wintypes.DWORD), ("type", wintypes.DWORD),
            ("target", wintypes.LPWSTR), ("comment", wintypes.LPWSTR),
            ("modified", wintypes.FILETIME), ("size", wintypes.DWORD),
            ("blob", ctypes.c_void_p), ("persistence", wintypes.DWORD),
            ("attribute_count", wintypes.DWORD), ("attributes", ctypes.c_void_p),
            ("alias", wintypes.LPWSTR), ("username", wintypes.LPWSTR),
        ]

    advapi = ctypes.windll.advapi32
    credential = ctypes.POINTER(Credential)()
    advapi.CredReadW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.POINTER(type(credential))]
    advapi.CredReadW.restype = wintypes.BOOL
    advapi.CredFree.argtypes = [ctypes.c_void_p]
    advapi.CredFree.restype = None
    if not advapi.CredReadW(f"{account}.Codex Auth", 1, 0, ctypes.byref(credential)):
        return None
    try:
        return json.loads(ctypes.string_at(credential.contents.blob, credential.contents.size))
    finally:
        advapi.CredFree(credential)


def native_login(slot, candidates):
    if slot == "gemini":
        return read_agy_gemini_keyring()
    if slot == "claude" and sys.platform == "darwin":
        import pwd
        cli_dir = os.environ.get("CLAUDE_CONFIG_DIR")
        suffix = "-" + hashlib.sha256(cli_dir.encode()).hexdigest()[:8] if cli_dir else ""
        service = f"Claude Code-credentials{suffix}"
        account = pwd.getpwuid(os.getuid()).pw_name
    elif slot in ("codex", "codex-work") and candidates:
        profile = candidates[0].parent.resolve()
        service = "Codex Auth"
        account = "cli|" + hashlib.sha256(str(profile).encode()).hexdigest()[:16]
    else:
        return None
    try:
        if sys.platform == "win32":
            return windows_codex_login(account)
        result = subprocess.run(
            ["/usr/bin/security", "find-generic-password", "-s", service, "-a", account, "-w"],
            capture_output=True, timeout=20, check=False,
        )
        if result.returncode == 0:
            try:
                return json.loads(result.stdout)
            except ValueError:
                return json.loads(bytes.fromhex(result.stdout.decode("ascii")))
    except (OSError, ValueError, subprocess.TimeoutExpired):
        pass
    return None


import re

ACCOUNTS_PATH_NAME = "accounts.json"

_PROVIDER_DISPLAY = {
    "claude": "Claude",
    "gpt": "GPT",
    "gemini": "Gemini",
    "kimi": "Kimi",
    "glm": "GLM",
    "grok": "Grok",
}


def _slugify(text):
    s = re.sub(r"[^a-z0-9]+", "-", str(text or "").lower()).strip("-")
    return s[:32] or "extra"


def _label_from_dir(provider, dir_name, default_dir):
    base = _PROVIDER_DISPLAY.get(provider, provider.title())
    name = str(dir_name or "")
    if name in (default_dir, default_dir.lstrip(".")):
        return base
    prefix = default_dir.lstrip(".")
    suffix = name.lstrip(".")
    if suffix.lower().startswith(prefix.lower()):
        suffix = suffix[len(prefix):]
    suffix = re.sub(r"^[-_\s]+", "", suffix).strip()
    if not suffix:
        return base
    nice = " ".join(part.capitalize() for part in re.split(r"[-_\s]+", suffix) if part)
    return f"{base} {nice}"


def _token_fingerprint(kind, tokens):
    if not isinstance(tokens, dict):
        return ""
    if kind == "claude":
        val = (tokens.get("claudeAiOauth") or {}).get("accessToken") or ""
    elif kind in ("codex", "gpt"):
        t = tokens.get("tokens") or {}
        val = t.get("account_id") or t.get("access_token") or ""
    elif kind == "grok":
        val = next((v.get("key") for v in tokens.values() if isinstance(v, dict) and v.get("key")), "") or ""
    else:
        val = tokens.get("access_token") or ""
    return hashlib.sha256(f"{kind}:{val}".encode("utf-8", errors="ignore")).hexdigest()[:20] if val else ""


def scan_cli_profiles(home=None):
    """Automatically scan the user's home & ~/.config directories for ALL CLI login profiles (1..N per provider)."""
    home = Path(home or Path.home()).expanduser()
    roots = [home]
    cfg_root = home / ".config"
    if cfg_root.is_dir():
        roots.append(cfg_root)

    # (provider_id, oauth_kind, default_dirname, dir_globs, rel_cred_files)
    specs = [
        ("claude", "claude", ".claude", [".claude", ".claude-*", ".claude_*", "claude", "claude-*", "claude_*"], [".credentials.json"]),
        ("gpt", "codex", ".codex", [".codex", ".codex-*", ".codex_*", "codex", "codex-*", "codex_*"], ["auth.json"]),
        ("gemini", "gemini", ".gemini", [".gemini", ".gemini-*", ".gemini_*", "gemini", "gemini-*", "gemini_*"], ["oauth_creds.json"]),
        ("kimi", "kimi", ".kimi-code", [".kimi-code", ".kimi-code-*", ".kimi-code_*", ".kimi", ".kimi-*", ".kimi_*"],
         ["credentials/kimi-code.json", "credentials/managed:kimi-code.json"]),
        ("grok", "grok", ".grok", [".grok", ".grok-*", ".grok_*", "grok", "grok-*", "grok_*"], ["auth.json"]),
    ]

    discovered = []
    seen_paths = set()
    seen_fps = set()

    for provider, kind, default_dir, dir_globs, rel_files in specs:
        cand_dirs = []
        # Include env-var configured directories first
        env_map = {
            "claude": os.environ.get("CLAUDE_CONFIG_DIR"),
            "gpt": os.environ.get("CODEX_HOME"),
            "gemini": os.environ.get("GEMINI_CLI_HOME"),
            "kimi": os.environ.get("KIMI_CODE_HOME") or os.environ.get("KIMI_SHARE_DIR"),
            "grok": os.environ.get("GROK_HOME"),
        }
        if env_map.get(provider):
            cand_dirs.append(Path(env_map[provider]).expanduser())

        for root in roots:
            for pattern in dir_globs:
                try:
                    for match in sorted(root.glob(pattern)):
                        if match.is_dir():
                            cand_dirs.append(match)
                except OSError:
                    pass

        for d in cand_dirs:
            for rel in rel_files:
                cred_path = d / rel
                if not cred_path.is_file():
                    continue
                try:
                    resolved = cred_path.resolve()
                except OSError:
                    continue
                if resolved in seen_paths:
                    continue
                raw = local_data.read_json(resolved)
                tokens = normalize_oauth(kind, raw)
                if not tokens:
                    continue
                fp = _token_fingerprint(kind, tokens)
                if fp and fp in seen_fps:
                    continue
                seen_paths.add(resolved)
                if fp:
                    seen_fps.add(fp)
                label = _label_from_dir(provider, d.name, default_dir)
                discovered.append({
                    "provider": provider,
                    "kind": kind,
                    "label": label,
                    "source": str(resolved),
                    "tokens": tokens,
                    "fingerprint": fp,
                    "is_default": d.name in (default_dir, default_dir.lstrip(".")),
                })
                break  # one cred file per profile dir
    return discovered


def auto_discover_and_import(home=None, keychain=False):
    """One-click Omi-proof auto-discovery: scans CLI logins (1..N per provider) and registers any new accounts."""
    secrets_dir = local_data.SECRETS_DIR
    local_data.private_directory(local_data.DATA_DIR)
    local_data.private_directory(secrets_dir)
    accounts_path = secrets_dir / ACCOUNTS_PATH_NAME
    existing_accounts = local_data.read_json(accounts_path)
    if not isinstance(existing_accounts, list):
        existing_accounts = []

    # Track already-imported sources & fingerprints (both legacy slots and accounts.json)
    known_sources = set()
    known_fps = set()
    legacy_map = {
        "claude": [("claude", OAUTH_FILES["claude"]), ("claude-work", OAUTH_FILES["claude-work"])],
        "gpt": [("codex", OAUTH_FILES["codex"]), ("codex-work", OAUTH_FILES["codex-work"])],
        "gemini": [("gemini", OAUTH_FILES["gemini"])],
        "kimi": [("kimi", OAUTH_FILES["kimi"])],
        "grok": [("grok", OAUTH_FILES["grok"])],
    }

    for prov, slots in legacy_map.items():
        kind = "codex" if prov == "gpt" else prov
        for _slot, fname in slots:
            fp_path = secrets_dir / fname
            if fp_path.is_file():
                try:
                    known_sources.add(str(fp_path.resolve()))
                except OSError:
                    pass
                data = local_data.read_json(fp_path)
                if isinstance(data, dict):
                    if data.get(SOURCE_FIELD):
                        try:
                            known_sources.add(str(Path(data[SOURCE_FIELD]).expanduser().resolve()))
                        except OSError:
                            known_sources.add(str(data[SOURCE_FIELD]))
                    fp = _token_fingerprint(kind, data)
                    if fp:
                        known_fps.add(fp)

    for acc in existing_accounts:
        if not isinstance(acc, dict):
            continue
        cf = acc.get("cred_file")
        if cf:
            cpath = secrets_dir / cf
            if cpath.is_file():
                data = local_data.read_json(cpath)
                if isinstance(data, dict):
                    if data.get(SOURCE_FIELD):
                        try:
                            known_sources.add(str(Path(data[SOURCE_FIELD]).expanduser().resolve()))
                        except OSError:
                            known_sources.add(str(data[SOURCE_FIELD]))
                    kind = "codex" if acc.get("provider") == "gpt" else acc.get("provider")
                    fp = _token_fingerprint(kind, data)
                    if fp:
                        known_fps.add(fp)

    scanned = scan_cli_profiles(home=home)
    results = []
    changed_accounts = False

    for item in scanned:
        prov = item["provider"]
        source = item["source"]
        fp = item["fingerprint"]
        if source in known_sources or (fp and fp in known_fps):
            results.append({"provider": prov, "label": item["label"], "status": "existing"})
            continue

        tokens = dict(item["tokens"])
        tokens[SOURCE_FIELD] = source

        # Prefer filling empty legacy slots first (100% backwards-compatible), then accounts.json for 2nd/3rd/..Nth
        placed_legacy = False
        for slot_name, fname in legacy_map.get(prov, []):
            target = secrets_dir / fname
            if not target.exists():
                # Only put a non-default profile into the -work slot if primary exists or suffix hints work
                if slot_name.endswith("-work") and item["is_default"]:
                    continue
                local_data.write_json(target, tokens, overwrite=False)
                placed_legacy = True
                break

        if not placed_legacy:
            slug = _slugify(item["label"])
            acc_id = slug if slug.startswith(prov) else f"{prov}-{slug}"
            used_ids = {a.get("id") for a in existing_accounts if isinstance(a, dict)}
            n = 2
            base_id = acc_id
            while acc_id in used_ids:
                acc_id = f"{base_id}-{n}"
                n += 1
            cred_file = f"acc_{acc_id.replace('-', '_')}.json"
            local_data.write_json(secrets_dir / cred_file, tokens, overwrite=True)
            existing_accounts.append({
                "id": acc_id,
                "provider": prov,
                "label": item["label"],
                "cred_file": cred_file,
            })
            changed_accounts = True

        known_sources.add(source)
        if fp:
            known_fps.add(fp)
        results.append({"provider": prov, "label": item["label"], "status": "added"})

    if changed_accounts:
        local_data.write_json(accounts_path, existing_accounts, overwrite=True)

    return results


def discover(paths, explicit, owned, selected, keychain):
    found = {}
    for slot, candidates in paths.items():
        if SLOT_PROVIDER[slot] not in selected:
            continue
        if slot in explicit or slot in owned:
            path = (owned.get(slot) or explicit[slot]).expanduser().resolve()
            tokens = normalize_oauth(slot, local_data.read_json(path), include_refresh=slot in owned)
            if tokens is None:
                raise ValueError(f"{SLOT_NAMES[slot]}: no usable OAuth data found in the specified file")
            found[slot] = (path, tokens)
            continue
        if keychain:
            tokens = normalize_oauth(slot, native_login(slot, candidates))
            if tokens:
                found[slot] = (None, tokens)
                continue
        for path in candidates:
            tokens = normalize_oauth(slot, local_data.read_json(path))
            if tokens:
                found[slot] = (path.resolve(), tokens)
                break
    primary = found.get("codex")
    work = found.get("codex-work")
    if primary and work:
        a, b = primary[1]["tokens"], work[1]["tokens"]
        if a["access_token"] == b["access_token"] or (a.get("account_id") and a["account_id"] == b.get("account_id")):
            raise ValueError("Codex Personal and Work use the same sign-in. Please select separate profiles.")
    return found


def credential_argument(value):
    slot, sep, path = value.partition("=")
    if not sep or slot not in OAUTH_FILES or not path:
        raise argparse.ArgumentTypeError("Specify OAuth file as LOGIN=PATH")
    return slot, Path(path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--only", choices=fetcher.PROVIDER_IDS, nargs="+", help="only inspect and show these providers")
    parser.add_argument("--oauth", action="append", type=credential_argument, default=[], metavar="LOGIN=FILE",
                        help="import the access token from an explicitly supplied CLI file")
    parser.add_argument("--owned-oauth", action="append", type=credential_argument, default=[], metavar="LOGIN=FILE",
                        help="allow refresh for a separate monitor-only OAuth login")
    parser.add_argument("--codex-role", choices=("private", "work"), default="private")
    parser.add_argument("--codex-work-home", default=os.environ.get("AI_LIMITS_CODEX_WORK_HOME"))
    parser.add_argument("--keyring", "--keychain", action="store_true",
                        help="read matching entries from macOS Keychain or Windows Credential Manager")
    parser.add_argument("--replace", action="store_true", help="replace existing Monitor copies for discovered logins")
    parser.add_argument("--yes", action="store_true", help="apply this setup without the interactive confirmation")
    parser.add_argument("--dry-run", action="store_true", help="list detected sign-ins without writing files")
    parser.add_argument("--check", action="store_true", help="check quota access against the selected providers after setup")
    start = parser.add_mutually_exclusive_group()
    start.add_argument("--start", action="store_true", help="start the desktop dashboard and open your browser")
    start.add_argument("--pi-display", action="store_true", help="start the Raspberry Pi framebuffer app")
    args = parser.parse_args()

    if args.dry_run and (args.check or args.start or args.pi_display):
        parser.error("--dry-run cannot be combined with --check or starting the server")
    if args.keyring and sys.platform not in ("darwin", "win32", "linux"):
        parser.error("--keyring is supported on macOS, Windows, and Linux")
    if args.codex_role == "work" and args.codex_work_home:
        parser.error("Use either --codex-role work or --codex-work-home, not both")
    if not args.yes and not args.dry_run and not sys.stdin.isatty():
        parser.error("Pass --yes for non-interactive setup")
    explicit, owned = dict(args.oauth), dict(args.owned_oauth)
    if len(explicit) + len(owned) != len(args.oauth) + len(args.owned_oauth) or explicit.keys() & owned.keys():
        parser.error("Specify at most one source file per login")
    requested = set(args.only or fetcher.PROVIDER_IDS)
    if any(SLOT_PROVIDER[slot] not in requested for slot in explicit.keys() | owned.keys()):
        parser.error("Explicit OAuth file belongs to a provider excluded by --only")

    try:
        paths = cli_paths(Path.home(), args.codex_work_home, args.codex_role)
        found = discover(paths, explicit, owned, requested, args.keyring)
        detected = fetcher.get_credentials_status()
        available = {SLOT_PROVIDER[slot] for slot in found} | {pid for pid, present in detected.items() if present}
        enabled = [pid for pid in fetcher.PROVIDER_IDS if pid in requested and (pid in available or args.only)]
        upstream = fetcher.upstream_url()
        if upstream and not args.only:
            enabled = None

        print(f"Monitor data directory: {local_data.DATA_DIR}")
        for slot, name in SLOT_NAMES.items():
            if SLOT_PROVIDER[slot] not in requested:
                continue
            target = local_data.SECRETS_DIR / OAUTH_FILES[slot]
            if target.is_file() and not args.replace:
                status = "keeping existing monitor file"
            elif slot in found:
                status = "dedicated monitor login" if slot in owned else "access token detected"
            else:
                status = "no matching sign-in found"
            print(f"{name}: {status}")
        print("Dashboard: " + ("providers from upstream monitor" if enabled is None else
                               ", ".join(name for pid, name, _ in fetcher.PROVIDER_META if pid in enabled) or "no providers"))
        if args.dry_run:
            return 0
        if not args.yes and input("Apply setup? [y/N] ").strip().lower() not in ("j", "ja", "y", "yes"):
            return 0

        settings = local_data.read_json(local_data.CONFIG_PATH)
        if local_data.CONFIG_PATH.exists() and not isinstance(settings, dict):
            raise ValueError("Existing config.json is invalid. Please inspect it before running setup.")
        for slot, (source, tokens) in found.items():
            target = local_data.SECRETS_DIR / OAUTH_FILES[slot]
            if source == target.resolve() or (target.exists() and not args.replace):
                continue
            if source is not None and slot not in owned:
                tokens[SOURCE_FIELD] = str(source)
            elif source is None and slot == "gemini" and slot not in owned:
                tokens[SOURCE_FIELD] = "keyring:agy-gemini"
            local_data.write_json(target, tokens, overwrite=args.replace)
        local_data.write_json(local_data.CONFIG_PATH, {**(settings or {}), "enabled_providers": enabled, "demo_mode": False})

        if args.check:
            _, statuses, _ = fetcher.fetch_all_live(enabled)
            for pid, name, _ in fetcher.PROVIDER_META:
                if pid in statuses:
                    print(f"{name}: {statuses[pid]}")
        if args.start:
            import mac_server
            mac_server.main(open_browser=True)
        elif args.pi_display:
            import monitor
            monitor.main()
        else:
            print("Setup saved. Run with --start to open the dashboard.")
        return 0
    except (OSError, ValueError) as error:
        print(f"Setup incomplete: {error}", file=sys.stderr)
        return 1
    except (EOFError, KeyboardInterrupt):
        return 1


if __name__ == "__main__":
    sys.exit(main())
