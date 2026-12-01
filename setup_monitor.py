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


def discover(paths, explicit, owned, selected, keychain):
    found = {}
    for slot, candidates in paths.items():
        if SLOT_PROVIDER[slot] not in selected:
            continue
        if slot in explicit or slot in owned:
            path = (owned.get(slot) or explicit[slot]).expanduser().resolve()
            tokens = normalize_oauth(slot, local_data.read_json(path), include_refresh=slot in owned)
            if tokens is None:
                raise ValueError(f"{SLOT_NAMES[slot]}: keine verwendbaren OAuth-Daten in der angegebenen Datei")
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
            raise ValueError("Codex Privat und Beruf verwenden dieselbe Anmeldung. Bitte getrennte Profile auswählen.")
    return found


def credential_argument(value):
    slot, sep, path = value.partition("=")
    if not sep or slot not in OAUTH_FILES or not path:
        raise argparse.ArgumentTypeError("OAuth-Datei als ANMELDUNG=PFAD angeben")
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
        parser.error("--dry-run kann nur ohne --check und ohne Serverstart verwendet werden")
    if args.keyring and sys.platform not in ("darwin", "win32", "linux"):
        parser.error("--keyring ist für macOS, Windows oder Linux vorgesehen")
    if args.codex_role == "work" and args.codex_work_home:
        parser.error("Für das Berufskonto --codex-role work oder --codex-work-home verwenden")
    if not args.yes and not args.dry_run and not sys.stdin.isatty():
        parser.error("Für nicht interaktive Einrichtung --yes angeben")
    explicit, owned = dict(args.oauth), dict(args.owned_oauth)
    if len(explicit) + len(owned) != len(args.oauth) + len(args.owned_oauth) or explicit.keys() & owned.keys():
        parser.error("Pro Anmeldung genau eine Quelldatei angeben")
    requested = set(args.only or fetcher.PROVIDER_IDS)
    if any(SLOT_PROVIDER[slot] not in requested for slot in explicit.keys() | owned.keys()):
        parser.error("Die explizite OAuth-Datei gehört zu einem Anbieter außerhalb von --only")

    try:
        paths = cli_paths(Path.home(), args.codex_work_home, args.codex_role)
        found = discover(paths, explicit, owned, requested, args.keyring)
        detected = fetcher.get_credentials_status()
        available = {SLOT_PROVIDER[slot] for slot in found} | {pid for pid, present in detected.items() if present}
        enabled = [pid for pid in fetcher.PROVIDER_IDS if pid in requested and (pid in available or args.only)]
        upstream = fetcher.upstream_url()
        if upstream and not args.only:
            enabled = None

        print(f"Monitor-Datenordner: {local_data.DATA_DIR}")
        for slot, name in SLOT_NAMES.items():
            if SLOT_PROVIDER[slot] not in requested:
                continue
            target = local_data.SECRETS_DIR / OAUTH_FILES[slot]
            if target.is_file() and not args.replace:
                status = "vorhandene Monitor-Datei bleibt erhalten"
            elif slot in found:
                status = "separate Monitor-Anmeldung" if slot in owned else "Zugriffstoken gefunden"
            else:
                status = "keine passende Anmeldung gefunden"
            print(f"{name}: {status}")
        print("Leitstand: " + ("Anbieter vom zentralen Monitor" if enabled is None else
                                ", ".join(name for pid, name, _ in fetcher.PROVIDER_META if pid in enabled) or "keine Anbieter"))
        if args.dry_run:
            return 0
        if not args.yes and input("Einrichtung anwenden? [j/N] ").strip().lower() not in ("j", "ja", "y", "yes"):
            return 0

        settings = local_data.read_json(local_data.CONFIG_PATH)
        if local_data.CONFIG_PATH.exists() and not isinstance(settings, dict):
            raise ValueError("Vorhandene config.json ist ungültig. Bitte vor der Einrichtung prüfen.")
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
            print("Einrichtung gespeichert. Mit --start kannst du den Leitstand direkt öffnen.")
        return 0
    except (OSError, ValueError) as error:
        print(f"Einrichtung unvollständig: {error}", file=sys.stderr)
        return 1
    except (EOFError, KeyboardInterrupt):
        return 1


if __name__ == "__main__":
    sys.exit(main())
