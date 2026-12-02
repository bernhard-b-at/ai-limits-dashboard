> **Languages:** [English](README.md) · [Deutsch](README.de.md) · [简体中文](README.zh-CN.md) · [日本語](README.ja.md) · **Español**

# AI Limits Monitor

Panel local de control para monitorear límites de uso de suscripciones de IA: **Claude** (Personal y Trabajo), **OpenAI Codex** (Personal y Trabajo), **Gemini**, **Kimi**, **z.ai GLM** y **Grok**. Funciona **100 % en local** con Python 3.10+ (sin dependencias externas para escritorio/navegador), incluye vista 4K/Retina con línea de tiempo de reinicios a 7 días, vista móvil compacta con barras LED horizontales, 22 idiomas (autodetección con respaldo en inglés), Prometheus `/metrics`, Home Assistant `/api/summary`, notificaciones de escritorio, Docker Compose e interfaz nativa 320 × 240 para pantallas táctiles SPI de Raspberry Pi.

![AI Limits Leitstand Desktop](docs/screenshots/leitstand-desktop.png)

| Vista Móvil (&le; 640px) | Raspberry Pi 3.2″ SPI Táctil (`320×240`) | Ajustes (`/settings`) |
| :---: | :---: | :---: |
| <img src="docs/screenshots/leitstand-mobile.png" alt="AI Limits Mobile View" width="220"> | <img src="docs/screenshots/pi-spi-tacho.png" alt="Raspberry Pi 3.2 inch SPI Touch Display" width="320"> | <img src="docs/screenshots/settings.png" alt="AI Limits Settings" width="320"> |

## Inicio Rápido (1 Comando)

Inicia sesión primero en tus CLIs de IA habituales (Claude Code, Codex, Gemini CLI, Kimi, Grok). Un solo comando descarga el monitor, detecta tus sesiones locales, elige un puerto libre (`8080`–`8099`), inicia el servidor y abre el panel en tu navegador:

**macOS / Linux / Raspberry Pi:**
```bash
curl -fsSL https://raw.githubusercontent.com/bernhard-b-at/ai-limits-dashboard/v1.1.1/install.sh | bash
```

**Windows (PowerShell):**
```powershell
irm https://raw.githubusercontent.com/bernhard-b-at/ai-limits-dashboard/v1.1.1/install.ps1 | iex
```

### ¿Qué configuración encaja contigo?

| Escenario | Cómo funciona | ¿Requiere CLIs en el destino? |
| :--- | :--- | :---: |
| **Directo en tu PC / Mac** | Ejecuta el comando superior — lee los inicios de sesión locales y abre el panel. | Sí (ya instalados) |
| **Raspberry Pi + PC/Mac (misma red)** | El monitor corre en tu PC/Mac y expone solo porcentajes en LAN (nunca tokens). La Pi consulta `AI_LIMITS_UPSTREAM_URL`. | **No** |
| **Raspberry Pi 24/7 independiente** | Copia la carpeta `secrets/` una vez desde tu PC/Mac a la Pi. La Pi consulta y renueva OAuth automáticamente. | **No** |

## Idioma y Ajustes (22 Idiomas)

- **Por defecto:** `Auto` — detecta el idioma del navegador y usa **inglés (`en`)** como respaldo.
- **Cómo cambiarlo:** Usa el selector de idioma en la esquina inferior derecha de `/leitstand` o superior derecha de `/settings`.

## Docker, Home Assistant y Prometheus

```bash
docker compose up -d --build
# Panel: http://127.0.0.1:8080/leitstand
```

- **Home Assistant:** `GET /api/summary` (ver ejemplo YAML en [README.md](README.md#docker-home-assistant--prometheus)).
- **Prometheus:** `GET /metrics`.

## Seguridad y Licencia

- **Seguridad:** Ver [SECURITY.md](SECURITY.md) — solo `127.0.0.1` por defecto, cero telemetría.
- **Licencia:** [Licencia MIT](LICENSE) (proyecto comunitario no oficial; todas las marcas pertenecen a sus respectivos propietarios).
