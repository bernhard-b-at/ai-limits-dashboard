# Changelog

## v1.2.2 — Clean Legacy `labwc/autostart` Migration & Removal

- **Clean Legacy `labwc/autostart` Cleanup (`install.sh`):** Both `AI_LIMITS_KIOSK=1` (upgrade from `v1.2.0`) and `AI_LIMITS_KIOSK=off` now remove the legacy `labwc/autostart` entry via `cleanup_legacy_labwc_autostart()` and delete `~/.config/labwc/autostart` if it becomes empty (preventing double-launch and ensuring `/etc/xdg/labwc/autostart` is never shadowed by an empty file, while preserving any custom user entries).

## v1.2.1 — Safe XDG Pi Kiosk Autostart & Clean `AI_LIMITS_KIOSK=off` Uninstall

- **Safe XDG Desktop Autostart (`install.sh`):** Always registers `~/.config/autostart/ai-limits-kiosk.desktop` instead of creating `~/.config/labwc/autostart`, so Raspberry Pi OS desktop users never lose `/etc/xdg/labwc/autostart` (panel, wallpaper, and normal autostart apps).
- **One-Command Kiosk Disable (`AI_LIMITS_KIOSK=off`):** Running `install.sh` with `AI_LIMITS_KIOSK=off` cleanly disables and removes `ai-limits-dashboard.service`, `~/.config/autostart/ai-limits-kiosk.desktop`, and `~/start-ai-limits-kiosk.sh`.
- **Transparent `0700` Permission Notice (`local_data.py`):** Logs a concise `stderr` notice whenever an existing user-owned directory is tightened to `0700`.

## v1.2.0 — Persistent Pi Kiosk Autostart & Automatic `0700` Directory Repair

- **Persistent Raspberry Pi Kiosk Autostart (`install.sh`):** Running `AI_LIMITS_KIOSK=1` on a Raspberry Pi with a DSI/HDMI display now installs a user `systemd` service (`ai-limits-dashboard.service`, when running locally), writes a reusable `$HOME/start-ai-limits-kiosk.sh` launcher, and registers Wayland (`~/.config/labwc/autostart`) or XDG (`~/.config/autostart/ai-limits-kiosk.desktop`) autostart so the dashboard automatically comes back up after every reboot.
- **Automatic `0700` Directory Self-Repair (`local_data.py`):** `private_directory()` now automatically tightens existing user-owned `0755` data/`secrets` folders to `0700` on POSIX (while still rejecting symlinks and directories owned by other users), seamlessly healing any installation affected by `v1.1.0`.
- **Unit Tests (`tests/test_monitor.py`):** Added `test_private_directory_auto_repairs_user_owned_0755` (25/25 tests verified on Windows and POSIX).

## v1.1.1 — Strict `0700` Secrets Directory Fix & Opt-In Pi Kiosk Mode

- **Fix Fresh-Install `secrets/` Permissions (`setup_monitor.py`):** `auto_discover_and_import()` now creates `DATA_DIR` and `SECRETS_DIR` via `local_data.private_directory()` (`0700`) instead of `mkdir()` (`0755`), preventing `local storage unavailable` errors on Linux/macOS/Docker when adding accounts after running Auto-Detect on a brand-new installation.
- **Opt-In Raspberry Pi DSI/HDMI Kiosk (`install.sh`):** Fullscreen Chromium Wayland Kiosk is now opt-in via `AI_LIMITS_KIOSK=1` so running `install.sh` on a normal Raspberry Pi desktop no longer takes over the screen unexpectedly (3.2″ SPI framebuffer displays continue to auto-launch `monitor.py`).
- **POSIX Regression Test Coverage (`tests/test_monitor.py`):** Fixed `MultiAccountTests` `0700` directory setup on POSIX and added `test_discover_on_fresh_dir_then_add_extra_account` verifying fresh-directory discovery followed by saving an extra account (24/24 tests verified on both Windows and POSIX).

## v1.1.0 — Unlimited Multi-Account Auto-Discovery, Flexible N-Account Grid & Touchscreen Swipe

- **Unlimited Accounts per Provider (1..N):** All 6 providers (`Claude`, `GPT/Codex`, `Gemini`, `Kimi`, `GLM`, `Grok`) now support arbitrary numbers of accounts via `secrets/accounts.json` while remaining 100% backwards-compatible with existing single- and dual-account setups.
- **One-Click CLI Auto-Discovery (`setup_monitor.py` & `/settings`):** Click **Auto-detect CLI accounts** (`POST /api/discover`) to automatically scan `~/.claude*`, `~/.codex*`, `~/.gemini*`, `~/.kimi*`, `~/.grok*`, and `~/.config/*` for all local profiles, derive human-readable labels from folder names, and deduplicate by path & token fingerprint.
- **Extra API-Key Account Manager (`/settings`):** Add or remove unlimited additional API-key accounts (`GLM`, `Kimi`, `Grok`, `Gemini`) directly in `/settings` (`GET/POST /api/accounts`).
- **Flexible Dashboard Grid (1 to 20+ Accounts):** Tacho view caps rows at 4 gauges per row and smoothly enables swipe-scrolling for 9+ accounts so gauges never squish; horizontal LED bars scale effortlessly in 1 or 2 columns.
- **Per-Device Display Layout & Rotation:** `Display Layout` (`Auto`, `Tacho Desktop`, `Tacho Compact 4.3″ DSI`, `LED Bars Horizontal`) and `Screen Rotation` (`0° / 90° / 180° / 270°`) are now stored strictly per device (`localStorage`) so a 4.3″ Pi and a 4K desktop monitor never overwrite each other.
- **Touchscreen Swipe-to-Scroll & Hidden Scrollbars:** Native-feeling pointer/touch drag-to-scroll with inertia (rotation-aware) and hidden scrollbars on `/leitstand` and `/settings`, plus Raspberry Pi 4.3″–7″ DSI/HDMI Wayland Kiosk auto-detection in `install.sh` (keeping 3.2″ SPI framebuffer support intact).
- **Timeline Collision Solver:** 2-pass relaxation solver eliminates label overlaps across the entire 0%–100% 7-day reset timeline.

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
