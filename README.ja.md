> **Languages:** [English](README.md) · [Deutsch](README.de.md) · [简体中文](README.zh-CN.md) · **日本語** · [Español](README.es.md)

# AI Limits Monitor

**Claude**（個人・仕事）、**OpenAI Codex**（個人・仕事）、**Gemini**、**Kimi**、**z.ai GLM**、**Grok** の利用制限をまとめて監視する完全ローカルのダッシュボードです。Python 3.10+ 標準ライブラリのみで動作（デスクトップ・ブラウザ利用時は外部パッケージ不要）、4K/Retina 対応ダッシュボード、7日間リセットタイムライン、スマホ向け横型 LED バー表示、22言語対応（自動検出＋英語フォールバック）、Prometheus `/metrics`、Home Assistant `/api/summary`、デスクトップ通知、Docker Compose、さらに Raspberry Pi 3.2インチ SPI タッチディスプレイ（320×240）にネイティブ対応しています。

![AI Limits Leitstand Desktop](docs/screenshots/leitstand-desktop.png)

| モバイル表示（&le; 640px） | Raspberry Pi 3.2″ SPI タッチ（`320×240`） | 設定画面（`/settings`） |
| :---: | :---: | :---: |
| <img src="docs/screenshots/leitstand-mobile.png" alt="AI Limits Mobile View" width="220"> | <img src="docs/screenshots/pi-spi-tacho.png" alt="Raspberry Pi 3.2 inch SPI Touch Display" width="320"> | <img src="docs/screenshots/settings.png" alt="AI Limits Settings" width="320"> |

## クイックスタート（1コマンド）

普段利用している AI CLI（Claude Code、Codex、Gemini CLI、Kimi、Grok）にサインインした状態で以下を実行するだけで、自動ダウンロード・ローカル認証情報の検出・空きポート自動選択（`8080`–`8099`）・ブラウザ起動まで完了します：

**macOS / Linux / Raspberry Pi:**
```bash
curl -fsSL https://raw.githubusercontent.com/bernhard-b-at/ai-limits-dashboard/v1.2.2/install.sh | bash
```

**Windows (PowerShell):**
```powershell
irm https://raw.githubusercontent.com/bernhard-b-at/ai-limits-dashboard/v1.2.2/install.ps1 | iex
```

### 構成パターン

| シナリオ | 仕組み | 対象端末への CLI 導入 |
| :--- | :--- | :---: |
| **PC / Mac 単体** | 上記の1コマンドを実行するだけでローカル CLI 認証を自動取得。 | 必要（導入済み） |
| **Raspberry Pi + PC/Mac（同一LAN）** | PC/Mac 側で起動し、使用率データのみ（トークンは非公開）を配信。Pi は `AI_LIMITS_UPSTREAM_URL` で取得。 | **不要** |
| **Raspberry Pi 24/7 単独運用** | PC/Mac から `secrets/` を一度コピーするだけで、Pi が直接各プロバイダを取得・OAuth 自動更新。 | **不要** |

## 言語設定（22言語対応）

- **デフォルト:** `Auto`（ブラウザ/OS 言語を自動選択、非対応時は英語 `en` にフォールバック）。
- **変更方法:** `/leitstand` 右下、または `/settings` 右上の言語セレクターから即座に切り替え・保存できます。

## Docker・Home Assistant・Prometheus

```bash
docker compose up -d --build
# ダッシュボード: http://127.0.0.1:8080/leitstand
```

- **Home Assistant:** `GET /api/summary`（YAML 例は [README.md](README.md#docker-home-assistant--prometheus) を参照）
- **Prometheus:** `GET /metrics`

## セキュリティとライセンス

- **セキュリティ:** [SECURITY.md](SECURITY.md) — デフォルトで `127.0.0.1` のみバインド、テレメトリ一切なし。
- **ライセンス:** [MIT License](LICENSE)（非公式のオープンソース・コミュニティプロジェクトです）。
