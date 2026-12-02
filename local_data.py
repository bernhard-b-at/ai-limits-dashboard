"""Per-user runtime storage shared by the desktop and Raspberry Pi entry points."""

import argparse
import json
import os
from pathlib import Path
import sys
import tempfile

SOURCE_DIR = Path(__file__).resolve().parent
ICONS_DIR = SOURCE_DIR / "icons"


def data_directory():
    home = Path.home()
    if sys.platform == "win32":
        base = Path(os.environ.get("LOCALAPPDATA") or home / "AppData" / "Local")
        default = base / "AI Limits Monitor"
    elif sys.platform == "darwin":
        default = home / "Library" / "Application Support" / "AI Limits Monitor"
    else:
        base = Path(os.environ.get("XDG_DATA_HOME") or home / ".local" / "share")
        default = base / "ai-limits-monitor"
    path = Path(os.environ.get("AI_LIMITS_DATA_DIR") or default).expanduser().resolve()
    if path == SOURCE_DIR or SOURCE_DIR in path.parents:
        raise ValueError("AI_LIMITS_DATA_DIR must be outside the source checkout")
    return path


DATA_DIR = data_directory()
CONFIG_PATH = DATA_DIR / "config.json"
LIMITS_PATH = DATA_DIR / "limits.json"
SECRETS_DIR = DATA_DIR / "secrets"
CREDENTIAL_FILES = (
    "claude_credentials.json", "claude_work_credentials.json",
    "codex_auth.json", "codex_work_auth.json",
    "gemini_oauth.json", "kimi_credentials.json", "grok_auth.json", "keys.json",
)


def read_json(path):
    try:
        with open(path, encoding="utf-8") as stream:
            return json.load(stream)
    except (OSError, ValueError):
        return None


def private_directory(path):
    if path.is_symlink():
        raise PermissionError(f"Expected a private directory, got a symbolic link: {path}")
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    if os.name == "posix":
        st = path.stat()
        if st.st_mode & 0o077:
            if st.st_uid == os.getuid():
                os.chmod(path, 0o700)
                print(f"[AI Limits] Tightened permissions on {path} to 0700", file=sys.stderr)
                st = path.stat()
            if st.st_mode & 0o077:
                raise PermissionError(f"Restrict access to {path} with chmod 700")


def write_json(path, value, *, overwrite=True):
    path = Path(path)
    private_directory(DATA_DIR)
    if path.parent != DATA_DIR:
        private_directory(path.parent)
    fd, temporary = tempfile.mkstemp(prefix=".ai-limits-", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(value, stream, indent=2, allow_nan=False)
        if overwrite:
            os.replace(temporary, path)
        else:
            os.link(temporary, path)
    finally:
        Path(temporary).unlink(missing_ok=True)


def migrate(source):
    """Move known, readable JSON files after writing them to private storage."""
    pairs = [(source / "config.json", CONFIG_PATH), (source / "limits.json", LIMITS_PATH)]
    pairs.extend((source / "secrets" / name, SECRETS_DIR / name) for name in CREDENTIAL_FILES)
    failed = False
    for old, new in pairs:
        if not old.is_file():
            continue
        try:
            with old.open(encoding="utf-8") as stream:
                value = json.load(stream)
            write_json(new, value, overwrite=False)
            os.utime(new, ns=(old.stat().st_atime_ns, old.stat().st_mtime_ns))
            old.unlink()
            print(f"Migrated: {old.name}")
        except (OSError, ValueError) as error:
            failed = True
            print(f"{old.name}: migration incomplete ({type(error).__name__})", file=sys.stderr)
    try:
        (source / "secrets").rmdir()
    except OSError:
        pass
    return 1 if failed else 0


def forget_credentials():
    if SECRETS_DIR.is_symlink():
        raise PermissionError("Refusing to remove credentials through a symbolic link")
    for name in CREDENTIAL_FILES:
        (SECRETS_DIR / name).unlink(missing_ok=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("path", "init", "migrate", "forget"))
    parser.add_argument("--from", dest="source", type=Path, default=SOURCE_DIR)
    args = parser.parse_args()
    print(DATA_DIR)
    if args.command == "init":
        private_directory(DATA_DIR)
        private_directory(SECRETS_DIR)
    elif args.command == "migrate":
        sys.exit(migrate(args.source.expanduser().resolve()))
    elif args.command == "forget":
        forget_credentials()
