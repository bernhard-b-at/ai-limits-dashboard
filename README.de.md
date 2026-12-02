> **Languages:** [English](README.md) · **Deutsch** · [简体中文](README.zh-CN.md) · [日本語](README.ja.md) · [Español](README.es.md)

# AI Limits Monitor

Lokales Dashboard für KI-Nutzungslimits von Claude (Privat & Beruf), OpenAI Codex (Privat & Beruf), Gemini, Kimi, z.ai GLM und Grok. Läuft **100 % lokal** mit Python 3.10+ (keine externen Python-Pakete für Desktop/Browser nötig), bietet einen 4K-Leitstand mit 7-Tage-Reset-Zeitstrahl, eine kompakte Handy-Ansicht mit horizontalen LED-Balken, 22 Sprachen, Prometheus `/metrics` sowie eine native 320 × 240 Oberfläche für Raspberry Pi SPI-Touchscreens.

![AI Limits Leitstand Desktop](docs/screenshots/leitstand-desktop.png)

| Mobile-Ansicht (Handy &le; 640px) | Raspberry Pi 3,2″ SPI-Touch (`320×240`) | Einstellungen (`/settings`) |
| :---: | :---: | :---: |
| <img src="docs/screenshots/leitstand-mobile.png" alt="AI Limits Mobile View" width="220"> | <img src="docs/screenshots/pi-spi-tacho.png" alt="Raspberry Pi 3.2 inch SPI Touch Display" width="320"> | <img src="docs/screenshots/settings.png" alt="AI Limits Settings" width="320"> |

## Warum gibt es dieses Projekt?

Wer täglich mit mehreren KI-Abos arbeitet (z. B. Claude Code, OpenAI Codex, Gemini, Kimi, GLM und Grok – teils privat und beruflich parallel), kennt das Problem: Jeder Anbieter hat eigene 5-Stunden- und 7-Tage-Limits, versteckt in verschiedenen Dashboards oder CLI-Befehlen. Mitten im Flow läuft man plötzlich gegen eine Wand und weiß nicht, welches Kontingent noch frei ist oder wann der nächste Reset kommt.

**AI Limits Monitor** entstand genau aus diesem Alltag: ein einziger, ruhiger Leitstand – egal ob auf dem Zweitmonitor, einem 80″-4K-Agentur-TV, dem Handy oder einem kleinen Raspberry-Pi-Touchdisplay auf dem Schreibtisch. Komplett lokal, ohne Cloud-Zwang, ohne externe Python-Abhängigkeiten und in einem einzigen Befehl startbar.

## Schnellstart (1 Befehl)

Melde dich zuerst wie gewohnt in deinen KI-CLIs an (z. B. Claude Code, Codex, Gemini CLI, Kimi, Grok). Ein einziger Befehl lädt den Monitor herunter, erkennt deine lokalen Tokens automatisch, startet den Server und öffnet den Leitstand im Browser (keine externen Python-Pakete nötig, nur Python 3.10+):

**macOS / Linux / Raspberry Pi:**
```bash
curl -fsSL https://raw.githubusercontent.com/bernhard-b-at/ai-limits-dashboard/v1.2.1/install.sh | bash
```

**Windows (PowerShell):**
```powershell
irm https://raw.githubusercontent.com/bernhard-b-at/ai-limits-dashboard/v1.2.1/install.ps1 | iex
```

> **Lieber erst in den Code schauen?** Einfach manuell klonen und starten:
> ```bash
> git clone https://github.com/bernhard-b-at/ai-limits-dashboard.git
> cd ai-limits-dashboard && python3 setup_monitor.py --keyring --start
> ```

### Funktionsweise & Hinweise

- **Inoffizielle Endpunkte:** Da die meisten KI-Anbieter noch keine offiziellen Abo-Quota-APIs anbieten, fragt dieses Tool lokal dieselben internen Endpunkte ab wie die jeweiligen CLIs (Claude Code, Codex, Gemini CLI, Kimi, Grok). Diese Schnittstellen sind inoffiziell, können sich jederzeit ändern und werden auf eigene Verantwortung genutzt.
- **Standalone-Pi (`--owned-oauth`) & rotierende Refresh-Tokens:** Einige Anbieter (u. a. Anthropic und OpenAI) entwerten alte Refresh-Tokens bei der Erneuerung. Wird derselbe Login gleichzeitig auf PC/Mac und einem eigenständigen Pi genutzt, kann ein Refresh das andere Gerät abmelden. Für 24/7-Pi-Setups empfiehlt sich daher entweder der **LAN-Upstream-Modus** (`AI_LIMITS_UPSTREAM_URL`) oder ein eigener Login für den Pi.

### Welches Setup passt zu dir?

| Szenario | Wie es funktioniert | CLIs am Zielgerät nötig? |
| :--- | :--- | :---: |
| **Direkt am Arbeits-PC / Mac** | Ein-Befehl-Installer oben ausführen – liest lokale CLI-Logins automatisch aus und öffnet den Leitstand. | Ja (bereits vorhanden) |
| **Raspberry Pi + Arbeits-PC (im selben WLAN)** | Monitor läuft am PC/Mac und stellt im LAN nur die Prozentzahlen bereit (nie Tokens). Der Pi zeigt diese per `AI_LIMITS_UPSTREAM_URL` an (siehe unten). | **Nein** |
| **Raspberry Pi 24/7 komplett autark (PC aus)** | Eigene **dedizierte** CLI-Anmeldung am Pi nutzen (`--owned-oauth`, damit rotierende Refresh-Tokens nicht deinen PC/Mac abmelden) — oder den LAN-Upstream-Modus oben bevorzugen. | Eigener Pi-Login |

## Manueller Start

| Plattform | Befehl | Voraussetzung |
| --- | --- | --- |
| macOS | `python3 mac_server.py --open` | Python 3.10+, alternativ `start_mac.command` per Doppelklick |
| Windows | `py -3 mac_server.py --open` | Python 3.10+ mit Python Launcher, alternativ `python mac_server.py --open` |
| Raspberry Pi OS / Linux | `python3 mac_server.py --open` | Python 3.10+ und ein Browser für `--open` |
| Raspberry Pi mit 3.2″ SPI-Display (`320×240`) | `python3 monitor.py` | Automatisch von `install.sh` erkannt (Abschnitt zum Raspberry Pi unten) |
| Raspberry Pi mit 4.3″–7″ DSI/HDMI-Touch (`800×480+`) | Opt-in via `AI_LIMITS_KIOSK=1` mit `install.sh` | Persistenter XDG-Autostart + Chromium-Kiosk (Abschalten jederzeit mit `AI_LIMITS_KIOSK=off`; optional `AI_LIMITS_KIOSK_URL` für LAN-Server) |

Der Server läuft lokal auf [127.0.0.1:8080](http://127.0.0.1:8080/). Den [Leitstand](http://127.0.0.1:8080/leitstand) kannst du auch im Browser-Kioskmodus verwenden. Ohne Zugangsdaten zeigt die App fehlende Daten an. In den Einstellungen kannst du den Demo-Modus mit Beispieldaten aktivieren. Mit `AI_LIMITS_PORT` lässt sich der Port ändern.

## Einrichtungsassistent

Melde dich zuerst in den Anbieter-CLIs an, deren Kontingente du sehen willst. Starte danach auf demselben Gerät den Assistenten.

| Plattform | Einrichtung und Start |
| --- | --- |
| macOS | `python3 setup_monitor.py --keyring --start` |
| Windows | `py -3 setup_monitor.py --keyring --start` |
| Raspberry Pi OS / Linux | `python3 setup_monitor.py --start` |
| Raspberry Pi mit SPI-Display | `python3 setup_monitor.py --pi-display` |

Der Assistent erkennt unterstützte Anmeldedateien von Claude Code, Codex, Gemini CLI, Kimi Code und Grok Build. Mit `--keyring` berücksichtigt er auf macOS auch passende Einträge von Claude Code und Codex und unter Windows passende Codex-Einträge. Bei macOS kann der Schlüsselbund eine Freigabe anfragen. Codex-Installationen mit anderen Speichern und verschlüsselte Gemini-Speicher können ein unterstütztes Anbieterprofil oder eine explizite Quelldatei erfordern. [Claude-Code-Anmeldung](https://code.claude.com/docs/en/authentication#credential-management) · [Codex-Anmeldespeicher](https://learn.chatgpt.com/docs/auth#login-caching) · [Gemini CLI](https://github.com/google-gemini/gemini-cli/blob/main/packages/core/src/code_assist/oauth2.ts)

Der Assistent zeigt die erkannten Anmeldungen vor dem Speichern an. Der Leitstand passt Anzahl und Anordnung der Karten an. `--check` fragt anschließend bei den Anbietern ab, ob die erkannten Konten für die jeweilige Limit-API freigeschaltet sind. Ein Login allein bestätigt keinen bestimmten Tarif. Bereits eingerichtete API-Keys aus der Monitor-Umgebung zählen ebenfalls zur Auswahl. z.ai GLM kannst du über die Weboberfläche hinzufügen.

- `--dry-run` zeigt die erkannten Anmeldungen ohne Schreibzugriffe. `--yes` wendet die Einrichtung ohne Terminalabfrage an.
- `--only claude gpt` beschränkt den Leitstand auf die ausgewählten Anbieter. Für das zweite Codex-Konto verwende `--codex-work-home PFAD` oder `--oauth codex-work=PFAD_ZUR_AUTH_JSON`. `--codex-role work` behandelt das primäre Codex-Profil als Berufskonto.
- `--oauth gemini=PFAD_ZUR_JSON` importiert aus einer expliziten Datei. Unterstützte Anmeldungen für dieses Argument sind `claude`, `codex`, `codex-work`, `gemini`, `kimi` und `grok`. `--replace` ersetzt bereits vorhandene Monitor-Kopien der ausgewählten Anmeldungen.

Beim normalen Import kopiert der Assistent nur das Zugriffstoken und die für die Abfrage nötigen Felder. Bei dateibasierten Anmeldungen liest der Monitor neuere Zugriffstokens aus der ursprünglichen CLI-Datei nach. Die Anbieter-CLI bleibt für die Verlängerung ihrer eigenen Anmeldung zuständig. Bei Importen aus einem Schlüsselbund kannst du die Kopie mit `--keyring --replace` erneuern. `--owned-oauth ANMELDUNG=DATEI` übernimmt zusätzlich Refresh-Daten für eine separate, nur vom Monitor genutzte Anmeldung.

## Mehrere Konten (1 bis N pro Anbieter)

Das Dashboard unterstützt **beliebig viele Konten** bei allen 6 Anbietern (`Claude`, `GPT/Codex`, `Gemini`, `Kimi`, `GLM`, `Grok`) — ganz ohne JSON-Dateien von Hand anzufassen:

- **1-Klick-Auto-Suche:** Öffne `/settings` und klicke auf **🔍 Konten automatisch suchen**. Die App durchsucht automatisch dein Home- und `~/.config`-Verzeichnis (`~/.claude*`, `~/.codex*`, `~/.gemini*`, `~/.kimi*`, `~/.grok*`), benennt jedes Profil nach dem Ordner (z. B. `~/.claude-kunde1` → `Claude Kunde1`) und überspringt Duplikate automatisch.
- **Zusätzliche API-Keys:** Über **+ Weiteres API-Key-Konto hinzufügen** in `/settings` kannst du beliebig viele `GLM`-, `Kimi`-, `Grok`- oder `Gemini`-Keys mit eigenem Namen anlegen und wieder entfernen.
- **Flexibles Display (2 bis 20+ Konten):** Im Tacho-Modus werden maximal 4 Tachos pro Zeile angezeigt (ab 9 Konten sanft per Finger-Swipe scrollbar, ohne Scrollbalken); im **LED Bars (Horizontal)**-Modus skaliert die Liste beliebig weiter.

## Sprache und Einstellungen

Der Sprachwähler im [Leitstand](http://127.0.0.1:8080/leitstand) und unter [Einstellungen](http://127.0.0.1:8080/settings) speichert die Sprache für die jeweilige Monitor-Instanz. »Automatisch« verwendet die bevorzugte unterstützte Browsersprache bzw. auf dem SPI-Display die System-Sprache. Arabisch und Hebräisch verwenden im Browser ein Rechts-nach-links-Layout.

Mitgeliefert werden 22 Sprachen. Dazu gehören Deutsch, Englisch, Spanisch, Französisch, Italienisch, Portugiesisch, Niederländisch, Polnisch, Türkisch, Russisch, Ukrainisch, Arabisch, Hebräisch, Hindi, Bengalisch, Japanisch, Koreanisch, vereinfachtes und traditionelles Chinesisch, Thai, Vietnamesisch und Indonesisch. Weitere Sprachen kannst du in [languages.json](languages.json) ergänzen. Jeder Eintrag enthält den Sprachnamen, die Schreibrichtung und die Texte als Schlüssel-Wert-Paare. Bei unbekannten Sprachen oder fehlenden Texten verwendet die Oberfläche Englisch.

Unter `/settings` kannst du Anbieter, API-Keys, Abrufintervalle, Warnschwelle und Sprache verwalten. Im SPI-Modus kommen Anzeige, Dimmung, Nachtmodus und Touch-Kalibrierung hinzu. Auf dem Touchdisplay öffnet das Zahnrad oben rechts das Kurzmenü für Sprache, Ansicht, Dimmung, Nachtmodus, Rotation, Demo, Aktualisierung und WLAN.

## Zugangsdaten und lokale Dateien

| Plattform | Standardverzeichnis |
| --- | --- |
| macOS | `~/Library/Application Support/AI Limits Monitor` |
| Windows | `%LOCALAPPDATA%\AI Limits Monitor` |
| Raspberry Pi OS / Linux | `${XDG_DATA_HOME:-$HOME/.local/share}/ai-limits-monitor` |

`python local_data.py path` zeigt den aktiven Pfad. Verwende je nach Plattform `python3` oder `py -3` für die folgenden Befehle. `AI_LIMITS_DATA_DIR` kann den Pfad auf ein anderes privates Verzeichnis außerhalb des Git-Checkouts setzen. Starte den Monitor unter demselben Benutzerkonto, dem die Dateien gehören.

- **API-Keys** aus der Weboberfläche gelten bis zum Serverneustart. Für einen Dienst kannst du `AI_LIMITS_Z_AI_KEY`, `AI_LIMITS_KIMI_TOKEN`, `AI_LIMITS_GROK_KEY` oder `AI_LIMITS_GEMINI_TOKEN` über dessen Umgebung setzen. Umgebungswerte haben Vorrang. »Lokale API-Keys löschen« entfernt die eingegebenen Werte und die entsprechenden Einträge aus einer migrierten `keys.json`.
- **OAuth** benötigt Dateien im Unterordner `secrets`. Lege die privaten Ordner zuerst mit `python local_data.py init` an. Dateinamen und Strukturen stehen unten. Der Monitor aktualisiert seine Kopien bei Bedarf auf der Festplatte. Verwende pro Anbieter nur eine Monitor-Instanz mit derselben OAuth-Kopie, damit sich rotierende Refresh-Tokens nicht überschreiben. Unter macOS und Linux sollten die Ordner dem Benutzer gehören und Modus `0700` haben, OAuth-Dateien Modus `0600`. Unter Windows gelten die Berechtigungen des Benutzerprofils.
- **Laufzeitdaten** wie automatisch abgefragte Limits und Claude-Sessions bleiben im Speicher. Die App speichert Einstellungen bei Änderungen und weiterhin ausdrücklich importierte Limits über `POST /api/limits`. Importierte oder migrierte Limits werden als `IMPORT` angezeigt. Mit `AI_LIMITS_CLAUDE_SESSIONS=0` lässt sich die Sessionabfrage am Webserver abschalten.

| Anbieter | Datei in `secrets/` | Erwartete Felder |
| --- | --- | --- |
| Claude | `claude_credentials.json` | `claudeAiOauth` mit `accessToken`, optional `refreshToken` und `expiresAt` |
| OpenAI Codex | `codex_auth.json`, `codex_work_auth.json` | `tokens` mit `access_token`, optional `refresh_token` und `account_id` |
| Gemini | `gemini_oauth.json` | `access_token`, für Refresh zusätzlich `refresh_token`, `client_id`, `client_secret` |
| Kimi | `kimi_credentials.json` | `access_token`, optional `refresh_token` und `expires_at` |
| Grok | `grok_auth.json` | Benannter Eintrag mit `key`, optional `refresh_token`, `expires_at` und OIDC-Daten |

Einige Anbieter verwenden Client-Endpunkte, deren Antworten sich ändern können. Welche Abfragen funktionieren, siehst du im Anbieterstatus.

### Umstieg von der bisherigen Version

1. Beende den alten Monitor auf dem jeweiligen Gerät.
2. Führe im neuen Checkout `python local_data.py migrate --from PFAD_ZUM_ALTEN_CHECKOUT` aus. Bei einem Update im selben Checkout reicht `python local_data.py migrate`. Der Befehl verschiebt bekannte JSON-Dateien in den privaten Ordner und lässt belegte Ziele unangetastet. Auf einem älteren Pi war der Pfad häufig `/home/pi/ai-limits-monitor`.
3. Starte den neuen Monitor. Um sämtliche vom Monitor verwalteten Zugangsdaten eines Geräts zu entfernen, beende ihn und führe `python local_data.py forget` aus. Entferne gegebenenfalls auch die Umgebungsvariablen des Dienstes. Der Befehl löscht die Monitor-Dateien im aktiven Datenordner. Eine serverseitige Sperre eines Tokens erfolgt beim jeweiligen Anbieter.

### iPad im LAN und Pi als Client

Für ein iPad im LAN bleibt der Python-Server auf `127.0.0.1`. Ein Reverse Proxy auf demselben Gerät übernimmt HTTPS und die Anmeldung für **alle** Routen und reicht den öffentlichen `Host` an Python durch. Setze dafür beim Monitor `AI_LIMITS_PUBLIC_ORIGIN` auf den exakten HTTPS-Ursprung ohne abschließenden Schrägstrich, etwa `https://monitor.home.arpa`.

Beispiel für [Caddy mit HTTPS und Basic Auth](https://caddyserver.com/docs/caddyfile/directives/basic_auth). Verwende den Hash aus `caddy hash-password` und lege die Proxy-Konfiguration außerhalb des Repo ab.

```caddyfile
monitor.home.arpa {
    tls internal
    basic_auth {
        monitor PASSWORT_HASH_EINSETZEN
    }
    reverse_proxy 127.0.0.1:8080 {
        header_up -Authorization
    }
}
```

Der Hostname muss im LAN auflösbar sein. Das iPad muss dem Zertifikat des Proxys vertrauen. Öffne danach `https://monitor.home.arpa/leitstand` in Safari und wähle »Zum Home-Bildschirm«.

Ein Pi kann seine Quoten von einem zentralen Monitor beziehen, damit die Anbieter-Tokens nur auf einem Gerät liegen. Setze dafür `AI_LIMITS_UPSTREAM_URL` auf dessen `https://…/api/state` und bei Basic Auth `AI_LIMITS_UPSTREAM_AUTH` auf `benutzer:passwort` in der Umgebung des Pi-Dienstes. Der Pi muss dem HTTPS-Zertifikat des Proxys vertrauen. `MAC_UPSTREAM_URL` und `mac_upstream_url` aus einer alten `keys.json` werden weiterhin gelesen. Unverschlüsseltes HTTP ist als Upstream nur über Loopback erlaubt.

## Raspberry Pi 3, 4 und 5

Der Browsermodus richtet sich an Raspberry Pi OS mit Python 3.10 oder neuer, vom Pi 3 mit 32-Bit-Userspace (`armhf`) bis zum Pi 5 mit 64-Bit-Userspace (`arm64`). Für HDMI oder DSI genügt `python3 mac_server.py` und ein Browser mit `/leitstand`. Die [Raspberry-Pi-OS-Dokumentation](https://www.raspberrypi.com/documentation/computers/os.html) beschreibt die verfügbaren Betriebssystemvarianten.

### 320 × 240 SPI-Display

Der Hardwaremodus sucht einen passenden `/dev/fb*`-Framebuffer mit 16, 24 oder 32 Bit Farbtiefe und berücksichtigt den Zeilenabstand des Treibers. Mit `AI_LIMITS_FRAMEBUFFER=/dev/fb1` bzw. `AI_LIMITS_TOUCH_DEVICE=/dev/input/eventX` lässt sich das Gerät festlegen. Das Benutzerkonto braucht Zugriff auf Framebuffer, Touch-Eingabe und gegebenenfalls GPIO. Das WLAN-Menü verwendet NetworkManager mit `nmcli` und den Netzwerkberechtigungen des Benutzerkontos. Auf Pi 5 ist für Tasten eine aktuelle GPIO-Zero-Version mit `lgpio` vorgesehen. [Linux-Framebuffer-Schnittstelle](https://docs.kernel.org/fb/api.html) · [Raspberry Pi GPIO](https://pip-assets.raspberrypi.com/categories/685-app-notes-guides-whitepapers/documents/RP-006553-WP-2-A%20history%20of%20GPIO%20usage%20on%20Raspberry%20Pi%20devices%2C%20and%20current%20best%20practices.pdf)

Das folgende Beispiel gilt für das Waveshare 3,2″ SPI-Display mit passender Pinbelegung und ADS7846-Touch. Prüfe das Overlay für deine Panelrevision und deinen Kernel. Pi 5 verwendet einen anderen SPI-Controller. Die Boot-Konfiguration liegt bei Bookworm und neuer üblicherweise in `/boot/firmware/config.txt`. [Waveshare-Display](https://www.waveshare.com/wiki/3.2inch_RPi_LCD_%28B%29) · [SPI auf Raspberry Pi](https://github.com/raspberrypi/documentation/blob/master/documentation/asciidoc/computers/raspberry-pi/spi-bus-on-raspberry-pi.adoc)

```ini
dtoverlay=fbtft,spi0-0,waveshare32b,dc_pin=22,reset_pin=27,speed=16000000,rotate=270
dtoverlay=ads7846,cs=1,penirq=17,penirq_pull=2,speed=50000,xohms=150
```

```bash
sudo apt install python3-pil python3-numpy python3-evdev python3-gpiozero python3-lgpio fonts-dejavu-core
# Zusätzliche Schriften für CJK, Arabisch, Hebräisch, Hindi, Bengalisch und Thai
sudo apt install fonts-noto-core fonts-noto-cjk
python3 monitor.py --check-hardware
python3 monitor.py
```

Fehlen optionale Schriften, verwendet das native Touchmenü für die betroffene Schriftgruppe Englisch. Im Browser greift die Schriftwahl des Geräts.

## Docker & Home Assistant

### Docker Compose
Kein `pip install`, leichtgewichtiges `python:3.12-slim` Image:

```bash
docker compose up -d --build
# Leitstand: http://127.0.0.1:8080/leitstand
```

### Home Assistant (`configuration.yaml`) & Prometheus
Unter `/api/summary` liefert der Server ein flaches JSON für Home-Assistant-REST-Sensoren (und unter `/metrics` Prometheus-Metriken):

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

## Tests

`python -m unittest discover -s tests -v` prüft den Webserver, Spracheinstellungen, Speicherung, Migration und Framebuffer-Formate. Die GitHub-Actions-Matrix enthält Linux, macOS und Windows sowie emulierte Linux-Userspaces für ARMv7 und ARM64. Für SPI-Display, GPIO, Touchscreen, iPad und Live-Provider sind zusätzlich Tests auf dem jeweiligen Gerät bzw. mit einem eigenen Konto erforderlich.

## Sicherheit, Lizenz & Markenhinweis

- **Sicherheit & Datenschutz:** Siehe [SECURITY.md](SECURITY.md) — der Server bindet standardmäßig ausschließlich auf `127.0.0.1`, sammelt keinerlei Telemetrie und speichert lokale Daten außerhalb des Git-Checkouts.
- **Lizenz:** Veröffentlicht unter der [MIT-Lizenz](LICENSE).
- **Markenhinweis:** Inoffizielles Open-Source-Community-Projekt ohne Verbindung zu Anthropic, OpenAI, Google, Moonshot AI, Zhipu AI / z.ai oder xAI. Alle genannten Marken, Logos und Produktnamen sind Eigentum der jeweiligen Rechteinhaber.
