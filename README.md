> **Languages:** **English** · [Deutsch](README.de.md) · [简体中文](README.zh-CN.md) · [日本語](README.ja.md) · [Español](README.es.md)

# AI Limits Monitor

Local-first mission-control dashboard for AI subscription usage limits across **Claude** (Personal & Work), **OpenAI Codex** (Personal & Work), **Gemini**, **Kimi**, **z.ai GLM**, and **Grok**. Runs **100% locally** on Python 3.10+ (zero external Python packages required for desktop/browser), featuring a 4K/Retina dashboard with a 7-day reset timeline, a compact mobile phone view with horizontal LED bars, 22 UI languages (auto-detected with English fallback), Prometheus `/metrics`, Home Assistant `/api/summary`, optional desktop notifications, Docker Compose, and a native 320 × 240 Raspberry Pi SPI touchscreen UI.

![AI Limits Leitstand Desktop](docs/screenshots/leitstand-desktop.png)

| Mobile View (Phone &le; 640px) | Raspberry Pi 3.2″ SPI Touch (`320×240`) | Settings (`/settings`) |
| :---: | :---: | :---: |
| <img src="docs/screenshots/leitstand-mobile.png" alt="AI Limits Mobile View" width="220"> | <img src="docs/screenshots/pi-spi-tacho.png" alt="Raspberry Pi 3.2 inch SPI Touch Display" width="320"> | <img src="docs/screenshots/settings.png" alt="AI Limits Settings" width="320"> |

## Why does this project exist?

If you use multiple AI coding subscriptions every day (Claude Code, OpenAI Codex, Gemini, Kimi, GLM, Grok — often split across personal and work accounts), every provider has its own 5-hour and 7-day rolling windows hidden across different web dashboards and CLI commands. You hit a limit mid-flow without knowing which subscription still has headroom or when the next window resets.

**AI Limits Monitor** solves that with one calm, distraction-free mission control — whether on a second monitor, an 80″ 4K office TV, your phone, or a tiny Raspberry Pi desk display. Completely local, zero cloud lock-in, zero external dependencies, and launchable with a single command.

## Quick Start (1 Command)

Sign in to the AI CLIs you already use (Claude Code, Codex, Gemini CLI, Kimi, Grok). One command downloads the monitor, auto-detects your local logins, picks a free port automatically (`8080`–`8099`), starts the server, and opens the dashboard in your browser (only Python 3.10+ required):

**macOS / Linux / Raspberry Pi:**
```bash
curl -fsSL https://raw.githubusercontent.com/bernhard-b-at/ai-limits-dashboard/v1.2.2/install.sh | bash
```

**Windows (PowerShell):**
```powershell
irm https://raw.githubusercontent.com/bernhard-b-at/ai-limits-dashboard/v1.2.2/install.ps1 | iex
```

> **Prefer to inspect before running?** Clone and run manually instead:
> ```bash
> git clone https://github.com/bernhard-b-at/ai-limits-dashboard.git
> cd ai-limits-dashboard && python3 setup_monitor.py --keyring --start
> ```

### How it works & Limitations

- **Unofficial endpoints:** Most AI subscription providers do not publish official quota APIs yet. This project queries the same internal usage endpoints used by the official CLIs (Claude Code, Codex, Gemini CLI, Kimi, Grok) locally from your own machine. These endpoints are unofficial, may change or break without notice, and are used at your own risk.
- **Standalone Pi (`--owned-oauth`) & rotating refresh tokens:** Some providers (such as Anthropic and OpenAI) rotate refresh tokens on renewal. If you copy a refresh token to a standalone Raspberry Pi while keeping the same CLI session active on your PC/Mac, refreshing on one device can sign out the other. For 24/7 Pi setups, either use the **LAN upstream mode** (`AI_LIMITS_UPSTREAM_URL`) or a dedicated CLI sign-in on the Pi.

### Which setup fits you?

| Scenario | How it works | CLIs required on target? |
| :--- | :--- | :---: |
| **Directly on your PC / Mac** | Run the 1-command installer above — automatically reads local CLI sign-ins and opens the dashboard. | Yes (already installed) |
| **Raspberry Pi + PC/Mac (same LAN)** | Monitor runs on your PC/Mac and exposes only usage percentages over LAN (never tokens). The Pi pulls from `AI_LIMITS_UPSTREAM_URL`. | **No** |
| **Raspberry Pi 24/7 standalone (PC off)** | Use a **dedicated** CLI sign-in on the Pi (`--owned-oauth`) so rotating refresh tokens don't sign out your PC/Mac, or prefer the LAN upstream setup above. | Dedicated Pi login |

## Manual Start & Setup Wizard

| Platform | Setup & Start |
| :--- | :--- |
| macOS | `python3 setup_monitor.py --keyring --start` |
| Windows | `py -3 setup_monitor.py --keyring --start` |
| Linux / Raspberry Pi OS | `python3 setup_monitor.py --start` |
| Raspberry Pi with 3.2″ SPI Display (`320×240`) | `python3 setup_monitor.py --pi-display` *(auto-detected by `install.sh`)* |
| Raspberry Pi with 4.3″–7″ DSI/HDMI Touch (`800×480+`) | Opt-in via `AI_LIMITS_KIOSK=1` with `install.sh` (persistent XDG autostart + Chromium Wayland Kiosk; disable anytime with `AI_LIMITS_KIOSK=off`; set `AI_LIMITS_KIOSK_URL` for a LAN server) |

Manual server start: `python3 mac_server.py --open` (Windows: `py -3 mac_server.py --open`).
If port `8080` is occupied by another app, the server automatically falls back to the next free port (`8081`–`8099`). If another instance of AI Limits Monitor is already running, it opens that running instance directly. Set `AI_LIMITS_PORT` to pin a specific port.

## Multiple Accounts (1 to N per Provider)

AI Limits Dashboard supports **unlimited accounts** across all 6 providers (`Claude`, `GPT/Codex`, `Gemini`, `Kimi`, `GLM`, `Grok`) — no manual JSON editing required:

- **One-Click Auto-Detect:** Open `/settings` and click **🔍 Auto-detect CLI accounts**. The app automatically scans your home and `~/.config` folders (`~/.claude*`, `~/.codex*`, `~/.gemini*`, `~/.kimi*`, `~/.grok*`), names each profile after its folder (e.g. `~/.claude-clientA` → `Claude ClientA`), and deduplicates identical tokens.
- **Extra API Keys:** Use **+ Add extra API-key account** in `/settings` to add as many `GLM`, `Kimi`, `Grok`, or `Gemini` keys as you need with custom labels.
- **Flexible Layout (2 to 20+ Accounts):** The Tacho grid caps each row at 4 gauges and switches to smooth swipe-scrolling for 9+ accounts, while the horizontal **LED Bars** mode scales effortlessly to any count.

## Language & Settings (22 Languages)

- **Default:** `Auto` — automatically matches your browser/system language and falls back to **English** (`en`).
- **How to switch:** Use the **Language** dropdown in the bottom-right corner of `/leitstand`, the top-right corner of `/settings`, or the gear menu on the Raspberry Pi SPI touchscreen. Your choice is saved automatically.
- **Included (22 languages, full RTL support for Arabic & Hebrew):** English, German, Spanish, French, Portuguese, Italian, Dutch, Polish, Turkish, Russian, Ukrainian, Arabic, Hebrew, Hindi, Bengali, Japanese, Korean, Simplified Chinese, Traditional Chinese, Thai, Vietnamese, and Indonesian (`languages.json`).

## Docker, Home Assistant & Prometheus

### Docker Compose
Lightweight `python:3.12-slim` image with zero `pip install`:

```bash
docker compose up -d --build
# Dashboard: http://127.0.0.1:8080/leitstand
```

### Home Assistant (`configuration.yaml`) & Prometheus
- **Home Assistant:** `GET /api/summary` returns a flat JSON payload for REST sensors:

```yaml
rest:
  - resource: http://127.0.0.1:8080/api/summary
    scan_interval: 60
    sensor:
      - name: "Claude 5h Usage"
        value_template: "{{ value_json.providers.claude.pct_5h | default(0) }}"
        unit_of_measurement: "%"
      - name: "Claude 7d Usage"
        value_template: "{{ value_json.providers.claude.pct_7d | default(0) }}"
        unit_of_measurement: "%"
      - name: "Codex 5h Usage"
        value_template: "{{ value_json.providers.gpt.pct_5h | default(0) }}"
        unit_of_measurement: "%"
      - name: "Claude Needs Input"
        value_template: "{{ value_json.sessions.needs_input | default(0) }}"
```

- **Prometheus:** `GET /metrics` exposes `ai_limit_5h_pct`, `ai_limit_7d_pct`, `ai_limit_reset_5h_sec`, `ai_limit_reset_7d_sec`, `ai_limit_configured`, and Claude session gauges.

## Raspberry Pi (Pi 3, 4 & 5 — 32-bit & 64-bit)

- **Browser / Server mode:** Runs smoothly on Raspberry Pi 3, 4, and 5 (`armhf` 32-bit & `arm64` 64-bit) using ~25–35 MB RAM.
- **3.2″ SPI Touch Display (`320×240`):** Full framebuffer & XPT2046/ADS7846 touch support:

```bash
sudo apt install python3-pil python3-numpy python3-evdev python3-gpiozero python3-lgpio fonts-dejavu-core
python3 monitor.py --check-hardware
python3 monitor.py
```

## Credentials & Local Data

All local settings, history, and credentials are stored outside the Git checkout (`python3 local_data.py path` shows your active folder). To wipe all monitor-managed credentials and local state at any time, run:

```bash
python3 local_data.py forget
```

## Tests

```bash
python3 -m unittest discover -s tests -v
```

GitHub Actions tests Linux, macOS, Windows, ARMv7 (32-bit), ARM64 (64-bit), and Playwright Chromium/WebKit browser checks.

## Security, License & Trademarks

- **Security & Privacy:** See [SECURITY.md](SECURITY.md) — loopback-only (`127.0.0.1`) by default, zero telemetry, private storage outside the repo.
- **License:** Released under the [MIT License](LICENSE).
- **Trademarks:** Unofficial open-source community project not affiliated with Anthropic, OpenAI, Google, Moonshot AI, Zhipu AI / z.ai, or xAI. All trademarks and logos belong to their respective owners.
