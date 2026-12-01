# Changelog

## v1.0.3 — Active CLI Refresh Guard, Settings Min-Interval Sync & Final i18n Cleanup

- **Active CLI Refresh Guard (`oauth_import.py`):** `read_credential()` now preserves `_ai_limits_source` on reloaded CLI-linked credentials so the monitor's refresh guard actively blocks refresh attempts even if a refresh token is present (verified by new unit test `test_cli_linked_credential_preserves_source_and_skips_refresh`).
- **Settings UI Poll Minimum:** Synced `cfg_poll` HTML `min="120"` and JS minimum (`120`) in `web_ui.py` with the server-side 120s minimum.
- **Final English Cleanup:** Translated remaining German error in `setup_monitor.py:123` and Gemini comment in `fetcher.py:837`.

## v1.0.2 — Honest User-Agent, Gentle Polling & CLI-Safe Token Refresh

- **Honest `User-Agent`:** Replaced spoofed CLI User-Agent headers with a configurable `ai-limits-dashboard/1.0` User-Agent (`AI_LIMITS_USER_AGENT`) across Claude, Codex, Kimi, Grok, and GLM (verified live against all providers).
- **CLI-Safe Refresh Guard:** Credentials linked to local CLI files (`_source_file`) are never refreshed by the monitor — token refresh runs strictly for dedicated `--owned-oauth` logins.
- **Gentle Polling Defaults:** Raised default poll interval to 180s (3 min) with a 120s minimum (Claude usage stays at 300s / 5 min).

## v1.0.1 — Release Polish & Security Hardening

- **Pinned Installers:** `install.sh`, `install.ps1`, and all 5 `README*.md` files now pin the release tag (`v1.0.1`) instead of tracking `main`, with automatic tag archive fallback.
- **Consistent Docs:** Resolved the contradiction between the `--owned-oauth` warning and the 3-scenario table in `README.md` / `README.de.md`.
- **100% English Codebase:** Converted remaining German status and CLI messages in `fetcher.py`, `mac_server.py`, and `setup_monitor.py` to English (while keeping all 22 UI translations in `languages.json` / `languages.js`).
- **Docker & IPv6 Loopback:** Added `[::1]` loopback support alongside `localhost:<port>` / `127.0.0.1:<port>` for Docker port mappings (`-p 9000:8080`) and added a dedicated unit test.

## v1.0.0 — Initial Public Release

- **4K Leitstand & Mobile PWA:** Live glowing LED & smooth gauge views, 7-day reset timeline, horizontal mobile LED bars, and 22 auto-detected UI languages (including RTL support).
- **Live 3D Agent Mascots:** Transparent 3D Claude & Codex mascots (sleeping, dancing while active, overheating head at ≥ 80% context), per-session color accents, dual-account (`PRV`/`WRK`) filter bar, active-first smooth FLIP slide-up sorting, and zero-reset in-place DOM updates.
- **Multi-Provider Support:** Claude (Personal & Work), OpenAI Codex (Personal & Work), Gemini, Kimi, z.ai GLM, and Grok.
- **Self-Healing Polling:** Per-provider & per-account rate-limit cooldowns honoring `Retry-After`, transient 5xx retries, 2-hour last-known-good grace cache, and human-friendly error labels.
- **Raspberry Pi 3.2″ SPI Touchscreen:** Native `320×240` framebuffer UI with 6 switchable views (`overview` bars, `tacho`, `focus`, `hud`, `spotlight`, `carousel`), touch + GPIO buttons, and on-screen Wi-Fi setup.
- **Integrations & Security:** Localhost-only default bind, Origin/Host checks (with Docker port-mapping support), Prometheus `/metrics`, Home Assistant `/api/summary`, Docker Compose, and zero external Python dependencies for desktop/browser.
