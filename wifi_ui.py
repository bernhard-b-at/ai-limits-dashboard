#!/usr/bin/env python3
"""
On-screen Wi-Fi Settings & Collapsible Touch Keyboard for Waveshare 3.2" (320x240).
Uses NetworkManager (nmcli) in background threads so the 10 FPS render loop never blocks.
"""

import os
import subprocess
import threading
import time

from languages import message

WIDTH = 320
HEIGHT = 240

BG_COLOR = (10, 9, 7)
HEADER_BG = (17, 14, 11)
HEADER_BORDER = (46, 38, 26)
CARD_BG = (19, 16, 12)
CARD_BORDER = (44, 36, 25)
KEY_BG = (28, 23, 17)
KEY_SPECIAL = (38, 30, 20)
KEY_ENTER = (34, 118, 74)
KEY_BORDER = (62, 50, 34)
TEXT_WHITE = (242, 232, 214)
TEXT_WARM = (166, 138, 92)
TEXT_DIM = (112, 92, 62)
LED_GREEN = (48, 188, 118)
LED_AMBER = (214, 152, 52)
LED_RED = (204, 76, 58)

ROWS_LOWER = [
    list("qwertzuiop"),
    list("asdfghjkl") + ["BS"],
    ["SH"] + list("yxcvbnm.-"),
    ["123", "SPACE", "HIDE", "ENTER"],
]

ROWS_UPPER = [
    list("QWERTZUIOP"),
    list("ASDFGHJKL") + ["BS"],
    ["SH"] + list("YXCVBNM_!"),
    ["123", "SPACE", "HIDE", "ENTER"],
]

ROWS_NUM = [
    list("1234567890"),
    list("@#$%&*+-/=") + ["BS"],
    ["SYM"] + list("?!:;,.()_"),
    ["ABC", "SPACE", "HIDE", "ENTER"],
]


class WifiManager:
    def __init__(self, on_close_cb, on_toggle_rot_cb, on_toggle_dim_cb):
        self.on_close_cb = on_close_cb
        self.on_toggle_rot_cb = on_toggle_rot_cb
        self.on_toggle_dim_cb = on_toggle_dim_cb

        self.lock = threading.Lock()
        self.connected = False
        self.ssid = ""
        self.ip = ""
        self.signal = 0

        # UI state
        self.page = "list"          # "list" or "keyboard"
        self.networks = []          # [(ssid, signal, sec), ...]
        self.scroll = 0
        self.scanning = False
        self.connecting = False
        self.status_msg = ""

        # Keyboard state
        self.selected_ssid = ""
        self.password = ""
        self.show_pw = True
        self.kb_visible = True
        self.kb_layer = "lower"     # "lower", "upper", "num"
        self._key_rects = []        # [(x1, y1, x2, y2, key_val), ...]

        threading.Thread(target=self._status_loop, daemon=True).start()

    def _run(self, cmd, timeout=15):
        try:
            env = dict(os.environ)
            env["LC_ALL"] = "C.UTF-8"
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, env=env)
            return r.returncode, r.stdout.strip(), r.stderr.strip()
        except Exception as e:
            return 1, "", str(e)

    def _poll_status_once(self):
        rc, out, _ = self._run(["nmcli", "-t", "-f", "ACTIVE,SSID,SIGNAL", "dev", "wifi"], timeout=6)
        conn, ssid, sig = False, "", 0
        if rc == 0:
            for line in out.splitlines():
                parts = line.split(":")
                if len(parts) >= 3 and parts[0].lower() in ("yes", "ja"):
                    conn = True
                    ssid = parts[1]
                    try:
                        sig = int(parts[2])
                    except Exception:
                        sig = 0
                    break
        ip = ""
        if conn:
            rc2, out2, _ = self._run(["hostname", "-I"], timeout=3)
            if rc2 == 0 and out2:
                ip = out2.split()[0]
        with self.lock:
            self.connected = conn
            self.ssid = ssid
            self.ip = ip
            self.signal = sig

    def _status_loop(self):
        while True:
            self._poll_status_once()
            time.sleep(10)

    def start_scan(self):
        with self.lock:
            if self.scanning:
                return
            self.scanning = True
            self.status_msg = "scan"

        def _worker():
            rc, out, _ = self._run(
                ["nmcli", "-t", "-f", "SSID,SIGNAL,SECURITY", "dev", "wifi", "list", "--rescan", "yes"],
                timeout=15,
            )
            seen = {}
            if rc == 0:
                for line in out.splitlines():
                    parts = line.split(":")
                    if len(parts) >= 2:
                        s = parts[0].strip()
                        if not s:
                            continue
                        try:
                            sig = int(parts[1])
                        except Exception:
                            sig = 0
                        sec = parts[2] if len(parts) >= 3 else ""
                        if s not in seen or sig > seen[s][0]:
                            seen[s] = (sig, sec)
            nets = sorted([(k, v[0], v[1]) for k, v in seen.items()], key=lambda x: -x[1])
            with self.lock:
                self.networks = nets
                self.scroll = 0
                self.scanning = False
                self.status_msg = "wifi_select" if nets else "no_data"
            self._poll_status_once()

        threading.Thread(target=_worker, daemon=True).start()

    def connect_wifi(self, ssid, password):
        with self.lock:
            if self.connecting:
                return
            self.connecting = True
            self.status_msg = "wifi_connecting"

        def _worker():
            cmd = ["nmcli", "dev", "wifi", "connect", ssid]
            if password:
                cmd += ["password", password]
            rc, out, err = self._run(cmd, timeout=25)
            if rc == 0:
                self._run([
                    "nmcli", "con", "modify", ssid,
                    "connection.autoconnect", "yes",
                    "connection.autoconnect-retries", "0",
                    "802-11-wireless.powersave", "2",
                ], timeout=8)
            self._poll_status_once()
            with self.lock:
                self.connecting = False
                if rc == 0:
                    self.status_msg = "wifi_ready"
                    self.page = "list"
                    self.password = ""
                else:
                    self.status_msg = "wifi_failed"

        threading.Thread(target=_worker, daemon=True).start()

    def open_settings(self):
        with self.lock:
            self.page = "list"
            self.status_msg = ""
        self.start_scan()

    # ---------------- Drawing Helpers ----------------

    def draw_wifi_icon(self, draw, x, y, size=14):
        """Compact Wi-Fi status icon for the top header bar."""
        with self.lock:
            conn = self.connected
            sig = self.signal
        col = LED_GREEN if (conn and sig >= 45) else (LED_AMBER if conn else LED_RED)
        cx = x + size // 2
        cy = y + size - 2
        if conn:
            # 3 arcs + dot
            for r, thresh in [(10, 65), (7, 35), (4, 1)]:
                c = col if sig >= thresh else (50, 42, 30)
                draw.arc([cx - r, cy - r, cx + r, cy + r], start=225, end=315, fill=c, width=2)
            draw.ellipse([cx - 1, cy - 2, cx + 1, cy], fill=col)
        else:
            # Offline red X
            draw.line([(x + 3, y + 3), (x + size - 3, y + size - 3)], fill=LED_RED, width=2)
            draw.line([(x + size - 3, y + 3), (x + 3, y + size - 3)], fill=LED_RED, width=2)

    def render(self, draw, fonts, language='auto'):
        with self.lock:
            page = self.page
        if page == "keyboard":
            self._render_keyboard(draw, fonts, language)
        else:
            self._render_list(draw, fonts, language)

    def _render_list(self, draw, fonts, language):
        f_hdr, f_sm, f_tiny = fonts["header"], fonts["small"], fonts["tiny"]
        with self.lock:
            conn = self.connected
            ssid = self.ssid
            ip = self.ip
            nets = list(self.networks)
            scroll = self.scroll
            scanning = self.scanning
            msg = message(language, self.status_msg) if self.status_msg else ''

        # Header
        draw.rectangle([0, 0, WIDTH, 26], fill=HEADER_BG)
        draw.line([(0, 26), (WIDTH, 26)], fill=HEADER_BORDER, width=1)
        draw.rounded_rectangle([4, 3, 62, 23], radius=4, fill=KEY_SPECIAL, outline=KEY_BORDER, width=1)
        draw.text((10, 7), message(language, "back"), font=f_tiny, fill=TEXT_WHITE)
        draw.text((82, 7), message(language, "wifi"), font=f_hdr, fill=TEXT_WHITE)
        draw.rounded_rectangle([WIDTH - 56, 3, WIDTH - 4, 23], radius=4, fill=KEY_SPECIAL, outline=KEY_BORDER, width=1)
        draw.text((WIDTH - 48, 7), message(language, "scan") if not scanning else "...", font=f_tiny, fill=LED_AMBER)

        # Current status + quick toggles bar (y=30..56)
        draw.rounded_rectangle([6, 30, 210, 56], radius=4, fill=CARD_BG, outline=CARD_BORDER, width=1)
        st_col = LED_GREEN if conn else LED_RED
        st_txt = f"{ssid[:16]} ({ip})" if conn else "Nicht verbunden"
        draw.text((12, 34), message(language, "wifi_ready" if conn else "offline"), font=f_tiny, fill=st_col)
        draw.text((12, 44), st_txt[:28], font=f_tiny, fill=TEXT_WHITE)

        # Quick buttons: 180° & DIM
        draw.rounded_rectangle([216, 30, 264, 56], radius=4, fill=KEY_SPECIAL, outline=KEY_BORDER, width=1)
        draw.text((225, 38), "180°", font=f_tiny, fill=TEXT_WHITE)
        draw.rounded_rectangle([268, 30, 314, 56], radius=4, fill=KEY_SPECIAL, outline=KEY_BORDER, width=1)
        draw.text((279, 38), "DIM", font=f_tiny, fill=TEXT_WHITE)

        # Network list (5 visible rows, y=60..210)
        visible = 5
        y0 = 60
        row_h = 29
        if not nets:
            draw.text((16, 85), msg or message(language, "scan"), font=f_sm, fill=TEXT_WARM)
        else:
            for idx in range(visible):
                ni = scroll + idx
                if ni >= len(nets):
                    break
                n_ssid, n_sig, n_sec = nets[ni]
                ry = y0 + idx * row_h
                is_cur = conn and n_ssid == ssid
                bcol = LED_GREEN if is_cur else CARD_BORDER
                draw.rounded_rectangle([6, ry, WIDTH - 6, ry + row_h - 3], radius=4, fill=CARD_BG, outline=bcol, width=1)
                prefix = "* " if is_cur else ""
                draw.text((14, ry + 7), (prefix + n_ssid)[:24], font=f_sm, fill=LED_GREEN if is_cur else TEXT_WHITE)
                sec_lbl = "🔒" if n_sec else ""
                sig_col = LED_GREEN if n_sig >= 60 else (LED_AMBER if n_sig >= 35 else LED_RED)
                draw.text((WIDTH - 56, ry + 8), f"{n_sig:3d}%", font=f_tiny, fill=sig_col)
                if sec_lbl:
                    draw.text((WIDTH - 76, ry + 8), "*", font=f_tiny, fill=TEXT_DIM)

        # Bottom footer: scroll arrows + status message (y=212..238)
        draw.rectangle([0, 212, WIDTH, HEIGHT], fill=HEADER_BG)
        draw.line([(0, 212), (WIDTH, 212)], fill=HEADER_BORDER, width=1)
        draw.text((8, 220), msg[:28], font=f_tiny, fill=TEXT_WARM)
        draw.rounded_rectangle([WIDTH - 96, 215, WIDTH - 52, 236], radius=4, fill=KEY_SPECIAL, outline=KEY_BORDER, width=1)
        draw.text((WIDTH - 80, 220), "▲", font=f_tiny, fill=TEXT_WHITE)
        draw.rounded_rectangle([WIDTH - 48, 215, WIDTH - 4, 236], radius=4, fill=KEY_SPECIAL, outline=KEY_BORDER, width=1)
        draw.text((WIDTH - 32, 220), "▼", font=f_tiny, fill=TEXT_WHITE)

    def _render_keyboard(self, draw, fonts, language):
        f_hdr, f_sm, f_tiny = fonts["header"], fonts["small"], fonts["tiny"]
        with self.lock:
            ssid = self.selected_ssid
            pw = self.password
            show_pw = self.show_pw
            kb_vis = self.kb_visible
            layer = self.kb_layer
            msg = message(language, self.status_msg) if self.status_msg else ''
            connecting = self.connecting

        # Header
        draw.rectangle([0, 0, WIDTH, 26], fill=HEADER_BG)
        draw.line([(0, 26), (WIDTH, 26)], fill=HEADER_BORDER, width=1)
        draw.rounded_rectangle([4, 3, 62, 23], radius=4, fill=KEY_SPECIAL, outline=KEY_BORDER, width=1)
        draw.text((10, 7), message(language, "back"), font=f_tiny, fill=TEXT_WHITE)
        draw.text((70, 7), f"{message(language, 'wifi')}: {ssid[:18]}", font=f_hdr, fill=LED_AMBER)

        # Password input box (y=32..62)
        draw.rounded_rectangle([6, 32, 236, 62], radius=5, fill=(14, 12, 9), outline=LED_AMBER, width=1)
        disp = pw if show_pw else ("*" * len(pw))
        if len(disp) > 24:
            disp = "…" + disp[-23:]
        draw.text((12, 41), disp + "_", font=f_sm, fill=TEXT_WHITE)

        # Show/Hide PW button + Collapse/Expand KB button
        draw.rounded_rectangle([242, 32, 276, 62], radius=5, fill=KEY_SPECIAL, outline=KEY_BORDER, width=1)
        draw.text((249, 41), "ABC" if not show_pw else "***", font=f_tiny, fill=TEXT_WARM)

        draw.rounded_rectangle([280, 32, 314, 62], radius=5, fill=KEY_SPECIAL, outline=KEY_BORDER, width=1)
        draw.text((290, 41), "▼" if kb_vis else "▲", font=f_sm, fill=TEXT_WHITE)

        # Status line (y=66..80)
        draw.text((8, 68), msg[:42] if msg else message(language, "password"), font=f_tiny, fill=TEXT_WARM)

        key_rects = []
        if kb_vis:
            rows = ROWS_LOWER if layer == "lower" else (ROWS_UPPER if layer == "upper" else ROWS_NUM)
            y_start = 86
            row_h = 37
            gap = 3
            for r_idx, row in enumerate(rows):
                ry = y_start + r_idx * row_h
                if r_idx < 3:
                    # 10 equal-width keys
                    kw = (WIDTH - 8 - gap * (len(row) - 1)) / len(row)
                    for c_idx, key in enumerate(row):
                        x1 = int(4 + c_idx * (kw + gap))
                        x2 = int(4 + c_idx * (kw + gap) + kw) - 1
                        is_sp = key in ("BS", "SH", "SYM")
                        bg = KEY_SPECIAL if is_sp else KEY_BG
                        if key == "SH" and layer == "upper":
                            bg = (78, 56, 22)
                        draw.rounded_rectangle([x1, ry, x2, ry + row_h - 4], radius=4, fill=bg, outline=KEY_BORDER, width=1)
                        lbl = "⌫" if key == "BS" else ("⇧" if key == "SH" else key)
                        lx = x1 + max(4, ((x2 - x1) - len(lbl) * 6) // 2)
                        draw.text((lx, ry + 10), lbl, font=f_sm, fill=TEXT_WHITE)
                        key_rects.append((x1, ry, x2, ry + row_h - 4, key))
                else:
                    # Bottom action row: 123/ABC | SPACE | HIDE | ENTER
                    specs = [
                        (4, 58, row[0], KEY_SPECIAL),
                        (62, 184, "SPACE", KEY_BG),
                        (188, 232, "HIDE", KEY_SPECIAL),
                        (236, 316, "ENTER", KEY_ENTER if not connecting else KEY_SPECIAL),
                    ]
                    for x1, x2, key, bg in specs:
                        draw.rounded_rectangle([x1, ry, x2, ry + row_h - 4], radius=4, fill=bg, outline=KEY_BORDER, width=1)
                        lbl = "▼ KB" if key == "HIDE" else ("VERBINDEN" if key == "ENTER" else key)
                        lx = x1 + max(4, ((x2 - x1) - len(lbl) * 6) // 2)
                        draw.text((lx, ry + 10), lbl, font=f_tiny if len(lbl) > 5 else f_sm, fill=TEXT_WHITE)
                        key_rects.append((x1, ry, x2, ry + row_h - 4, key))
        else:
            # Collapsed keyboard: big buttons to re-open KB or Connect directly
            draw.rounded_rectangle([14, 110, 152, 154], radius=6, fill=KEY_SPECIAL, outline=KEY_BORDER, width=1)
            draw.text((34, 126), f"▲ {message(language, 'password')}", font=f_sm, fill=TEXT_WHITE)
            draw.rounded_rectangle([168, 110, 306, 154], radius=6, fill=KEY_ENTER, outline=KEY_BORDER, width=1)
            draw.text((192, 126), f"{message(language, 'connect')} ✓", font=f_sm, fill=TEXT_WHITE)
            key_rects.append((14, 110, 152, 154, "SHOW"))
            key_rects.append((168, 110, 306, 154, "ENTER"))

        with self.lock:
            self._key_rects = key_rects

    # ---------------- Touch Handler ----------------

    def handle_tap(self, px, py):
        with self.lock:
            page = self.page
        if page == "list":
            self._handle_list_tap(px, py)
        else:
            self._handle_kb_tap(px, py)

    def _handle_list_tap(self, px, py):
        if py <= 26:
            if px <= 68:
                self.on_close_cb()
            elif px >= WIDTH - 62:
                self.start_scan()
            return

        if 28 <= py <= 58:
            if 214 <= px <= 265:
                self.on_toggle_rot_cb()
            elif px >= 266:
                self.on_toggle_dim_cb()
            return

        if py >= 210:
            with self.lock:
                if WIDTH - 98 <= px <= WIDTH - 50:
                    self.scroll = max(0, self.scroll - 1)
                elif px >= WIDTH - 50:
                    max_s = max(0, len(self.networks) - 5)
                    self.scroll = min(max_s, self.scroll + 1)
            return

        # Tap on a network row (y=60..205)
        row = (py - 60) // 29
        with self.lock:
            idx = self.scroll + row
            if 0 <= idx < len(self.networks):
                self.selected_ssid = self.networks[idx][0]
                self.password = ""
                self.kb_visible = True
                self.kb_layer = "lower"
                self.status_msg = ""
                self.page = "keyboard"

    def _handle_kb_tap(self, px, py):
        if py <= 26 and px <= 68:
            with self.lock:
                self.page = "list"
            return

        if 30 <= py <= 64:
            if 240 <= px <= 278:
                with self.lock:
                    self.show_pw = not self.show_pw
                return
            if px >= 279:
                with self.lock:
                    self.kb_visible = not self.kb_visible
                return
            if px < 238:
                with self.lock:
                    self.kb_visible = True
                return

        with self.lock:
            rects = list(self._key_rects)

        for x1, y1, x2, y2, key in rects:
            if x1 <= px <= x2 and y1 <= py <= y2:
                if key == "BS":
                    with self.lock:
                        self.password = self.password[:-1]
                elif key == "SH":
                    with self.lock:
                        self.kb_layer = "upper" if self.kb_layer == "lower" else "lower"
                elif key == "123":
                    with self.lock:
                        self.kb_layer = "num"
                elif key in ("ABC", "SYM"):
                    with self.lock:
                        self.kb_layer = "lower"
                elif key == "SPACE":
                    with self.lock:
                        self.password += " "
                elif key == "HIDE":
                    with self.lock:
                        self.kb_visible = False
                elif key == "SHOW":
                    with self.lock:
                        self.kb_visible = True
                elif key == "ENTER":
                    with self.lock:
                        ssid = self.selected_ssid
                        pw = self.password
                    self.connect_wifi(ssid, pw)
                else:
                    with self.lock:
                        self.password += key
                return
