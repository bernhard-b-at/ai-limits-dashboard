# Changelog

## v1.0.0 — Initial Public Release

- **4K Leitstand & Mobile PWA:** Live glowing LED & smooth gauge views, 7-day reset timeline, horizontal mobile LED bars, and 22 auto-detected UI languages (including RTL support).
- **Live 3D Agent Mascots:** Transparent 3D Claude & Codex mascots (sleeping, dancing while active, overheating head at ≥ 80% context), per-session color accents, dual-account (`PRV`/`WRK`) filter bar, active-first smooth FLIP slide-up sorting, and zero-reset in-place DOM updates.
- **Multi-Provider Support:** Claude (Personal & Work), OpenAI Codex (Personal & Work), Gemini, Kimi, z.ai GLM, and Grok.
- **Self-Healing Polling:** Per-provider & per-account rate-limit cooldowns honoring `Retry-After`, transient 5xx retries, 2-hour last-known-good grace cache, and human-friendly error labels.
- **Raspberry Pi 3.2″ SPI Touchscreen:** Native `320×240` framebuffer UI with 6 switchable views (`overview` bars, `tacho`, `focus`, `hud`, `spotlight`, `carousel`), touch + GPIO buttons, and on-screen Wi-Fi setup.
- **Integrations & Security:** Localhost-only default bind, Origin/Host checks (with Docker port-mapping support), Prometheus `/metrics`, Home Assistant `/api/summary`, Docker Compose, and zero external Python dependencies for desktop/browser.
