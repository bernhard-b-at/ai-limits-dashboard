# Security & Privacy Policy

AI Limits Monitor is designed to run **100% locally** on your own machine or Raspberry Pi.

## Security Model

- **Loopback-only by default:** The web server binds strictly to `127.0.0.1` and validates `Host` and `Origin` headers on every request.
- **No telemetry, no third-party servers:** The app only talks directly to the provider usage/quota endpoints (including undocumented/unofficial client endpoints used by the providers' own CLIs) for providers you explicitly enable — never to any intermediary or tracking server.
- **Minimal credential handling:** By default, `setup_monitor.py` copies only the short-lived access token fields needed for quota polling and re-reads rotated tokens from your local CLI files. Refresh tokens are not copied unless you explicitly pass `--owned-oauth`.
- **Private storage outside the repo:** All local configuration, history, and credentials are stored in your OS user data directory (`local_data.py`), never inside the Git checkout, with `0700` / `0600` permissions on POSIX systems.
- **Easy cleanup:** Run `python3 local_data.py forget` at any time to wipe all monitor-managed credentials and local state.

## Reporting a Vulnerability

If you discover a security issue, please open a private security advisory on GitHub instead of posting sensitive details in a public issue.
