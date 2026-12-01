> **Languages:** [English](README.md) · [Deutsch](README.de.md) · **简体中文** · [日本語](README.ja.md) · [Español](README.es.md)

# AI Limits Monitor

本地运行的 AI 订阅额度监控面板，支持 **Claude**（个人与工作双账号）、**OpenAI Codex**（个人与工作双账号）、**Gemini**、**Kimi**、**z.ai GLM** 和 **Grok**。仅依赖 Python 3.10+ 标准库（桌面/浏览器模式零外部依赖），提供 4K/Retina 控制台、7 天重置时间轴、手机端水平 LED 进度条视图、22 种界面语言（自动识别，默认回退英文）、Prometheus `/metrics`、Home Assistant `/api/summary`、浏览器桌面通知、Docker Compose 以及原生 320 × 240 树莓派 SPI 触摸屏界面。

![AI Limits Leitstand Desktop](docs/screenshots/leitstand-desktop.png)

| 手机视图（&le; 640px） | 树莓派 3.2″ SPI 触摸屏（`320×240`） | 设置页面（`/settings`） |
| :---: | :---: | :---: |
| <img src="docs/screenshots/leitstand-mobile.png" alt="AI Limits Mobile View" width="220"> | <img src="docs/screenshots/pi-spi-tacho.png" alt="Raspberry Pi 3.2 inch SPI Touch Display" width="320"> | <img src="docs/screenshots/settings.png" alt="AI Limits Settings" width="320"> |

## 为什么做这个项目？

每天同时使用多个 AI 编码订阅（Claude Code、OpenAI Codex、Gemini、Kimi、GLM、Grok）时，每个平台都有各自的 5 小时和 7 天滚动额度窗口，分散在不同的网页和终端命令中。写代码正投入时突然触达限额，却不知道哪个订阅还有余量或何时重置。

**AI Limits Monitor** 将所有额度汇总到一个本地控制台——无论是副屏、4K 大屏、手机还是桌面上的树莓派小屏。100% 本地运行、无云端依赖、一条命令即可启动。

## 一键快速启动

先登录你常用的 AI CLI（Claude Code、Codex、Gemini CLI、Kimi、Grok），然后执行一条命令即可自动下载、识别本地登录、自动选择空闲端口（`8080`–`8099`）并打开浏览器：

**macOS / Linux / 树莓派：**
```bash
curl -fsSL https://raw.githubusercontent.com/bernhard-b-at/ai-limits-dashboard/v1.0.3/install.sh | bash
```

**Windows (PowerShell)：**
```powershell
irm https://raw.githubusercontent.com/bernhard-b-at/ai-limits-dashboard/v1.0.3/install.ps1 | iex
```

### 常见部署方式

| 场景 | 工作方式 | 目标设备需要安装 CLI 吗？ |
| :--- | :--- | :---: |
| **直接在主力电脑 / Mac 上运行** | 执行上面的一键命令，自动读取本地 CLI 登录并打开面板。 | 是（已安装） |
| **树莓派 + 局域网电脑** | 电脑端运行监控并仅通过局域网提供百分比数据（绝不暴露 Token），树莓派通过 `AI_LIMITS_UPSTREAM_URL` 读取。 | **不需要** |
| **树莓派 24/7 独立运行** | 将 `secrets/` 目录从电脑复制一次到树莓派（或使用 `--owned-oauth`），树莓派自动直连各平台并自动刷新 OAuth Token。 | **不需要** |

## 语言设置（22 种语言）

- **默认行为：** `Auto`（自动匹配浏览器/系统语言，未覆盖时回退为英文）。
- **手动切换：** 在 `/leitstand` 右下角或 `/settings` 右上角的语言下拉框中即可即时切换并自动保存。

## Docker、Home Assistant 与 Prometheus

```bash
docker compose up -d --build
# 控制台地址: http://127.0.0.1:8080/leitstand
```

- **Home Assistant：** 通过 `GET /api/summary` 提供扁平 JSON 数据（配置示例见 [README.md](README.md#docker-home-assistant--prometheus)）。
- **Prometheus：** 通过 `GET /metrics` 暴露各平台 5h/7d 额度与重置倒计时指标。

## 安全与开源协议

- **隐私与安全：** 详见 [SECURITY.md](SECURITY.md) — 默认仅监听 `127.0.0.1`，无任何遥测。
- **开源协议：** [MIT License](LICENSE)（非官方开源社区项目，所有商标归各自版权方所有）。
