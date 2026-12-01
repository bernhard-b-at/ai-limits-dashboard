#!/usr/bin/env python3
"""
AI Limits Monitor for Waveshare 3.2" (320x240) SPI Framebuffer (/dev/fb0)
- Hardware LED-segment style with animated provider icons (Claude, GPT, Kimi, GLM, Grok)
- XPT2046 / ADS7846 Touchscreen + 3 physical buttons (KEY1/KEY2/KEY3)
- Auto-Carousel, Smart-Focus Alert, Burn-Rate indicator, Night Schedule
- Built-in Web UI & JSON Push API on port 8080
"""

import argparse
from contextlib import closing, contextmanager
from functools import lru_cache
import glob
import math
import os
import signal
import select
import sys
import threading
import time
from datetime import datetime

from PIL import Image, ImageDraw, ImageFont

from fetcher import (
    KEY_PROVIDERS, fetch_all_live, get_credentials_status, parse_limits, read_manual_limits,
    save_api_keys, select_limits,
)
from languages import NAMES, message, resolve_language
from pi_display import FrameLayout, inspect_framebuffer, pack_pixels, write_frame
from local_data import CONFIG_PATH, ICONS_DIR, LIMITS_PATH, read_json, write_json
from web_ui import config_patch, start_web_server
from wifi_ui import WifiManager

FB_PATH = os.environ.get("AI_LIMITS_FRAMEBUFFER")
WIDTH = 320
HEIGHT = 240
FPS = 6

# Warm dark hardware-console palette
BG_COLOR = (10, 9, 7)
HEADER_BG = (17, 14, 11)
HEADER_BORDER = (46, 38, 26)
CARD_BG = (19, 16, 12)
CARD_BORDER = (44, 36, 25)
ICON_BG = (12, 10, 8)
DIVIDER_COLOR = (52, 42, 28)
TEXT_WHITE = (242, 232, 214)
TEXT_WARM = (166, 138, 92)
TEXT_DIM = (112, 92, 62)

LED_GREEN = (48, 188, 118)
LED_AMBER = (214, 152, 52)
LED_RED = (204, 76, 58)

DEFAULT_CONFIG = {
    "mode": "overview",          # "overview", "spotlight", "carousel"
    "demo_mode": False,
    "language": "auto",
    "enabled_providers": None,
    "carousel_interval_sec": 8,
    "smart_focus_alert": True,
    "alert_threshold": 85,
    "poll_interval_sec": 180,
    "night_mode_enabled": True,
    "night_start_hour": 22,
    "night_end_hour": 7,
    "night_brightness": 30,
    "manual_dim": False,
    "touch_swap_xy": True,
    "touch_invert_x": False,
    "touch_invert_y": True,
    "rotate_180": True,
}

lock = threading.Lock()
wifi_mgr = None
config = dict(DEFAULT_CONFIG)
state = {
    "spotlight_idx": 0,
    "last_carousel_ts": time.monotonic(),
    "last_tap": None,            # (x, y, ts) for subtle touch feedback ripple
    "touch_active": False,
    "wifi_open": False,
    "settings_open": False,
    "running": True,
    "live_providers": [],
    "manual_limits": [],
    "latest_providers": [],
    "data_source": "offline",
    "fetch_now": threading.Event(),
    "fetch_status": {},
    "creds_status": {},
    "last_fetch_wall": None,
}


def load_config():
    loaded = read_json(CONFIG_PATH)
    if isinstance(loaded, dict):
        config.update(config_patch(loaded, DEFAULT_CONFIG))


def save_config():
    try:
        with lock:
            write_json(CONFIG_PATH, config)
    except OSError:
        pass


# ---------------- Fonts ----------------

def load_font(size, bold=False, mono=False):
    if mono:
        candidates = (
            ["/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf"]
            if bold
            else ["/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"]
        )
    else:
        candidates = (
            ["/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"]
            if bold
            else ["/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"]
        )
    for path in candidates:
        if os.path.exists(path):
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()


FONT_HEADER = load_font(11, bold=True, mono=True)
FONT_BADGE = load_font(9, bold=True, mono=True)
FONT_CLOCK = load_font(11, bold=True, mono=True)
FONT_NAME = load_font(12, bold=True)
FONT_NAME_LG = load_font(15, bold=True, mono=True)
FONT_TINY = load_font(9, bold=False, mono=True)
FONT_LABEL_SM = load_font(11, bold=True, mono=True)
FONT_PCT = load_font(10, bold=True, mono=True)
FONT_PCT_MD = load_font(16, bold=True, mono=True)
FONT_PCT_LG = load_font(20, bold=True, mono=True)
FONT_PCT_BIG = load_font(22, bold=True, mono=True)
FONT_PCT_XL = load_font(26, bold=True, mono=True)


def blend(c1, c2, t):
    t = max(0.0, min(1.0, t))
    return (
        int(c1[0] + (c2[0] - c1[0]) * t),
        int(c1[1] + (c2[1] - c1[1]) * t),
        int(c1[2] + (c2[2] - c1[2]) * t),
    )


def led_color_for_pct(pct):
    if pct >= 80:
        return LED_RED
    if pct >= 40:
        return LED_AMBER
    return LED_GREEN


def is_night_time(cfg):
    if not cfg.get("night_mode_enabled"):
        return False
    hr = datetime.now().hour
    start = int(cfg.get("night_start_hour", 22))
    end = int(cfg.get("night_end_hour", 7))
    if start > end:
        return hr >= start or hr < end
    return start <= hr < end


def fmt_countdown_short(sec):
    sec = max(0, int(sec))
    days = sec // 86400
    hrs = (sec % 86400) // 3600
    mins = (sec % 3600) // 60
    if days > 0:
        return f"{days}d {hrs:02d}h"
    if hrs > 0:
        return f"{hrs}h {mins:02d}m"
    return f"{mins}m"


def fmt_countdown_hms(sec):
    sec = max(0, int(sec))
    days = sec // 86400
    hrs = (sec % 86400) // 3600
    mins = (sec % 3600) // 60
    secs = sec % 60
    if days > 0:
        return f"{days}d {hrs:02d}:{mins:02d}"
    return f"{hrs:02d}:{mins:02d}:{secs:02d}"


def fmt_reset_clock(sec, language="en"):
    if not sec:
        return "–"
    target = datetime.fromtimestamp(time.time() + sec)
    return f"{message(language, 'reset')} {target:%H:%M}"


# ---------------- Animated Provider Icons ----------------

def draw_claude_icon(draw, cx, cy, r, t, color):
    angle0 = t * 0.9
    pulse = 0.88 + 0.14 * math.sin(t * 3.0)
    for i in range(8):
        a = angle0 + (2 * math.pi * i) / 8
        length = r * (1.0 if i % 2 == 0 else 0.72) * pulse
        x2 = cx + math.cos(a) * length
        y2 = cy + math.sin(a) * length
        w = max(2, int(r * 0.22))
        c = blend(color, (255, 220, 190), 0.25 if i % 2 == 0 else 0.0)
        draw.line([(cx, cy), (x2, y2)], fill=c, width=w)
    cr = max(2, int(r * 0.28 * pulse))
    draw.ellipse([cx - cr, cy - cr, cx + cr, cy + cr], fill=(255, 235, 215))


def draw_gpt_icon(draw, cx, cy, r, t, color):
    angle0 = -t * 1.1
    orbit = r * 0.42
    pr = r * 0.40
    for i in range(6):
        a = angle0 + (2 * math.pi * i) / 6
        px = cx + math.cos(a) * orbit
        py = cy + math.sin(a) * orbit
        c = blend(color, (110, 231, 183), 0.2 * (1 + math.sin(t * 2.5 + i)))
        draw.ellipse([px - pr, py - pr, px + pr, py + pr], outline=c, width=max(1, int(r * 0.16)))
    cr = max(2, int(r * 0.22))
    draw.ellipse([cx - cr, cy - cr, cx + cr, cy + cr], fill=ICON_BG, outline=color, width=1)


def draw_kimi_icon(draw, cx, cy, r, t, color):
    mr = r * 0.72
    draw.ellipse([cx - mr, cy - mr, cx + mr, cy + mr], fill=color)
    ox = cx + mr * 0.42
    oy = cy - mr * 0.22
    draw.ellipse([ox - mr * 0.85, oy - mr * 0.85, ox + mr * 0.85, oy + mr * 0.85], fill=ICON_BG)
    sa = t * 2.1
    sx = cx + math.cos(sa) * (r * 0.82)
    sy = cy + math.sin(sa) * (r * 0.58)
    twinkle = 0.6 + 0.4 * math.sin(t * 6.0)
    sr = max(2, int(r * 0.24 * twinkle))
    star_c = blend(color, (255, 255, 255), 0.75)
    draw.line([(sx - sr, sy), (sx + sr, sy)], fill=star_c, width=max(1, int(r * 0.12)))
    draw.line([(sx, sy - sr), (sx, sy + sr)], fill=star_c, width=max(1, int(r * 0.12)))


def draw_glm_icon(draw, cx, cy, r, t, color):
    for layer, (scale, speed, col) in enumerate([
        (0.92, 0.85, color),
        (0.58, -1.4, (216, 180, 254)),
    ]):
        a0 = t * speed
        rad = r * scale * (0.94 + 0.08 * math.sin(t * 3.2 + layer))
        pts = [
            (cx + math.cos(a0 + k * math.pi / 2) * rad, cy + math.sin(a0 + k * math.pi / 2) * rad)
            for k in range(4)
        ]
        draw.polygon(pts, outline=col, width=max(1, int(r * 0.16)))
    cr = max(2, int(r * 0.2))
    draw.ellipse([cx - cr, cy - cr, cx + cr, cy + cr], fill=(243, 232, 255))


def draw_grok_icon(draw, cx, cy, r, t, color):
    rr = r * 0.78
    draw.ellipse([cx - rr, cy - rr, cx + rr, cy + rr], outline=color, width=max(2, int(r * 0.16)))
    s = r * 0.92
    draw.line([(cx - s * 0.75, cy + s * 0.75), (cx + s * 0.75, cy - s * 0.75)],
              fill=(255, 255, 255), width=max(2, int(r * 0.18)))
    a = t * 2.8
    px = cx + math.cos(a) * rr
    py = cy + math.sin(a) * rr
    pr = max(2, int(r * 0.22))
    draw.ellipse([px - pr, py - pr, px + pr, py + pr], fill=(251, 146, 60))


def draw_gemini_icon(draw, cx, cy, r, t, color):
    """Animated 4-point Gemini sparkle with gentle pulse & color shimmer."""
    pulse = 0.86 + 0.16 * math.sin(t * 3.2)
    rot = 0.15 * math.sin(t * 1.4)
    c_hi = blend(color, (192, 132, 252), 0.5 + 0.5 * math.sin(t * 2.2))
    pts = []
    for i in range(8):
        a = rot + i * (math.pi / 4.0)
        rad = r * (0.98 if i % 2 == 0 else 0.30) * pulse
        pts.append((cx + math.cos(a) * rad, cy + math.sin(a) * rad))
    draw.polygon(pts, fill=c_hi)
    cr = max(1, int(r * 0.22))
    draw.ellipse([cx - cr, cy - cr, cx + cr, cy + cr], fill=(239, 246, 255))


ICON_DRAWERS = {
    "claude": draw_claude_icon,
    "gpt": draw_gpt_icon,
    "gemini": draw_gemini_icon,
    "kimi": draw_kimi_icon,
    "glm": draw_glm_icon,
    "grok": draw_grok_icon,
}

_raw_icon_cache = {}
_scaled_icon_cache = {}


def _get_real_icon(pid):
    if pid in _raw_icon_cache:
        return _raw_icon_cache[pid]
    path = os.path.join(ICONS_DIR, f"{pid}.png")
    im = None
    if os.path.exists(path):
        try:
            im = Image.open(path).convert("RGBA")
        except Exception:
            im = None
    _raw_icon_cache[pid] = im
    return im


def paste_provider_icon(img, draw, pid, cx, cy, r, t, color):
    """Render official PNG logo with subtle breathing/rotation animation, falling back to vector."""
    raw = _get_real_icon(pid)
    if raw is None:
        ICON_DRAWERS.get(pid, draw_claude_icon)(draw, cx, cy, r, t, color)
        return
    base_sz = max(12, int(round(r * 2.1)))
    # Subtle breathing pulse (quantized to keep cache hit rate high and CPU low)
    pulse = 1.0 + 0.05 * math.sin(t * 2.8)
    sz = max(10, int(round(base_sz * pulse)))
    angle = int(round((t * 18) % 360)) if pid in ("claude", "gpt") else 0
    key = (pid, sz, angle // 6)
    ico = _scaled_icon_cache.get(key)
    if ico is None:
        ico = raw.resize((sz, sz), Image.Resampling.LANCZOS)
        if angle:
            ico = ico.rotate(-angle, resample=Image.Resampling.BICUBIC, expand=False)
        if len(_scaled_icon_cache) > 400:
            _scaled_icon_cache.clear()
        _scaled_icon_cache[key] = ico
    x0 = int(round(cx - ico.width / 2))
    y0 = int(round(cy - ico.height / 2))
    img.paste(ico, (x0, y0), ico)


# ---------------- Segmented LED Step Bar ----------------

def draw_segmented_bar(draw, x, y, w, h, pct, lit_color, t, segments=20, gap=2, pulse_tip=True):
    pct = max(0.0, min(100.0, pct))
    off_color = blend(BG_COLOR, lit_color, 0.22)
    seg_w = (w - gap * (segments - 1)) / segments
    lit_float = (pct / 100.0) * segments
    lit_full = int(lit_float)
    rad = 2 if seg_w >= 6 and h >= 12 else 1

    for i in range(segments):
        sx1 = int(round(x + i * (seg_w + gap)))
        sx2 = int(round(x + i * (seg_w + gap) + seg_w)) - 1
        if sx2 <= sx1:
            sx2 = sx1 + 1

        if i < lit_full:
            col = lit_color
            if pulse_tip and i == lit_full - 1:
                glow = 0.28 * (0.5 + 0.5 * math.sin(t * 4.5))
                col = blend(lit_color, (255, 245, 225), glow)
        elif i == lit_full and ((lit_float - lit_full) >= 0.45 or (i == 0 and pct > 0.0)):
            p = 0.35 + 0.45 * (0.5 + 0.5 * math.sin(t * 4.5))
            col = blend(off_color, lit_color, p)
        else:
            col = off_color

        draw.rounded_rectangle([sx1, y, sx2, y + h], radius=rad, fill=col)


def draw_segmented_arc(draw, cx, cy, r, thickness, pct, lit_color, t, segments=14, start_deg=155, sweep_deg=230, gap_deg=4):
    """Draw a segmented LED tachometer arc."""
    pct = max(0.0, min(100.0, pct))
    off_color = blend(BG_COLOR, lit_color, 0.22)
    bbox = [cx - r, cy - r, cx + r, cy + r]
    lit_float = (pct / 100.0) * segments
    lit_full = int(lit_float)
    step = sweep_deg / segments

    for i in range(segments):
        a1 = start_deg + i * step + gap_deg / 2.0
        a2 = start_deg + (i + 1) * step - gap_deg / 2.0
        if i < lit_full:
            col = lit_color
            if i == lit_full - 1:
                glow = 0.28 * (0.5 + 0.5 * math.sin(t * 4.5))
                col = blend(lit_color, (255, 245, 225), glow)
        elif i == lit_full and (lit_float - lit_full) >= 0.35 or (i == 0 and pct > 0.0 and lit_full == 0):
            p = 0.35 + 0.45 * (0.5 + 0.5 * math.sin(t * 4.5))
            col = blend(off_color, lit_color, p)
        else:
            col = off_color
        draw.arc(bbox, start=a1, end=a2, fill=col, width=thickness)


def expand_items_7(providers):
    """Expand providers into up to 8 display items (splitting Dual-Claude & Dual-GPT into Pv & Bf)."""
    items = []
    for idx, p in enumerate(providers):
        pid = p.get("id")
        if pid in ("claude", "gpt") and p.get("label_top") == "Pv" and p.get("label_bot") == "Bf":
            base = "Claude" if pid == "claude" else "GPT"
            col2 = [251, 146, 60] if pid == "claude" else [52, 211, 153]
            pd = p.get("priv_detail") or {}
            wd = p.get("work_detail") or {}
            p_m = pd["pct5"] if (pd.get("has_5h") and pd.get("has_7d") and pd.get("pct7", 0) < 95) else p["limit_5h"]
            p_s = pd["pct7"] if (pd.get("has_5h") and pd.get("has_7d") and pd.get("pct7", 0) < 95) else None
            p_r = (pd.get("r5") or pd.get("r7")) if (pd.get("has_5h") and pd.get("has_7d") and pd.get("pct7", 0) < 95) else p["reset_5h_sec"]
            w_m = wd["pct5"] if (wd.get("has_5h") and wd.get("has_7d") and wd.get("pct7", 0) < 95) else p["limit_7d"]
            w_s = wd["pct7"] if (wd.get("has_5h") and wd.get("has_7d") and wd.get("pct7", 0) < 95) else None
            w_r = (wd.get("r5") or wd.get("r7")) if (wd.get("has_5h") and wd.get("has_7d") and wd.get("pct7", 0) < 95) else p["reset_7d_sec"]
            items.append({
                "src_idx": idx, "id": pid, "name": f"{base} Pv", "color": p["color"],
                "pct_main": p_m, "pct_sub": p_s,
                "rst_main": p_r, "pace": p.get("pace", "idle"),
                "available": p.get("has_5h", True),
            })
            items.append({
                "src_idx": idx, "id": pid, "name": f"{base} Bf", "color": col2,
                "pct_main": w_m, "pct_sub": w_s,
                "rst_main": w_r, "pace": p.get("pace", "idle"),
                "available": p.get("has_7d", True),
            })
        else:
            has5 = p.get("has_5h", True)
            has7 = p.get("has_7d", True)
            if has5 and has7:
                pct_m, pct_s = p["limit_5h"], p["limit_7d"]
                rst_m = p["reset_5h_sec"] or p["reset_7d_sec"]
            elif has7:
                pct_m, pct_s = p["limit_7d"], None
                rst_m = p["reset_7d_sec"]
            else:
                pct_m, pct_s = p["limit_5h"], None
                rst_m = p["reset_5h_sec"]
            items.append({
                "src_idx": idx, "id": p["id"], "name": p["name"], "color": p["color"],
                "pct_main": pct_m, "pct_sub": pct_s,
                "rst_main": rst_m, "pace": p.get("pace", "idle"),
                "available": p.get("configured", True),
            })
    return items


# ---------------- Provider Data ----------------

def get_providers(cfg):
    with lock:
        live = state["live_providers"]
        manual = state["manual_limits"]
    return select_limits(live, manual, cfg["demo_mode"], cfg["enabled_providers"])


# ---------------- Screen Renderers ----------------

_sys_cache = {"ts": 0.0, "temp": 0.0, "cpu": 0.0, "ram": 0.0, "prev_idle": 0, "prev_tot": 0}


def get_sys_stats():
    """Read Pi CPU temperature (°C), CPU usage (%), and RAM usage (%) cached every 3s."""
    now = time.monotonic()
    if now - _sys_cache["ts"] < 3.0:
        return _sys_cache["temp"], _sys_cache["cpu"], _sys_cache["ram"]
    _sys_cache["ts"] = now
    try:
        with open("/sys/class/thermal/thermal_zone0/temp", "r") as f:
            _sys_cache["temp"] = int(f.read().strip()) / 1000.0
    except Exception:
        pass
    try:
        with open("/proc/stat", "r") as f:
            parts = [int(x) for x in f.readline().split()[1:8]]
        idle = parts[3] + parts[4]
        tot = sum(parts)
        if _sys_cache["prev_tot"] > 0 and tot > _sys_cache["prev_tot"]:
            dt = tot - _sys_cache["prev_tot"]
            di = idle - _sys_cache["prev_idle"]
            _sys_cache["cpu"] = max(0.0, min(100.0, (1.0 - di / dt) * 100.0))
        _sys_cache["prev_idle"] = idle
        _sys_cache["prev_tot"] = tot
    except Exception:
        pass
    try:
        mem_tot, mem_avail = 1, 1
        with open("/proc/meminfo", "r") as f:
            for line in f:
                if line.startswith("MemTotal:"):
                    mem_tot = int(line.split()[1])
                elif line.startswith("MemAvailable:"):
                    mem_avail = int(line.split()[1])
        _sys_cache["ram"] = max(0.0, min(100.0, (1.0 - mem_avail / max(1, mem_tot)) * 100.0))
    except Exception:
        pass
    return _sys_cache["temp"], _sys_cache["cpu"], _sys_cache["ram"]


def draw_header(draw, t, source, cfg, has_alert=False):
    draw.rectangle([0, 0, WIDTH, 22], fill=HEADER_BG)
    draw.line([(0, 22), (WIDTH, 22)], fill=HEADER_BORDER, width=1)

    pulse = 0.5 + 0.5 * math.sin(t * 4.5)
    dot_base = LED_RED if has_alert else LED_AMBER
    dot_c = blend(dot_base, (255, 226, 160), pulse)
    draw.ellipse([7, 7, 14, 14], fill=dot_c)

    badge_txt = {"demo": "DEMO", "live": "LIVE", "manual": "IMPORT", "offline": "OFF"}[source]
    badge_col = LED_GREEN if source == "live" else LED_AMBER
    draw.rounded_rectangle([19, 4, 53, 18], radius=3, fill=(28, 22, 14), outline=badge_col, width=1)
    draw.text((21 if source == "manual" else 24, 6), badge_txt, font=FONT_BADGE, fill=badge_col)

    x_next = 58
    has_second = False
    if cfg.get("mode") == "carousel":
        draw.rounded_rectangle([57, 4, 93, 18], radius=3, fill=(24, 20, 14), outline=TEXT_WARM, width=1)
        draw.text((62, 6), "AUTO", font=FONT_BADGE, fill=TEXT_WARM)
        x_next = 98
        has_second = True
    elif has_alert:
        ac = blend(LED_RED, (255, 180, 160), pulse)
        draw.rounded_rectangle([57, 4, 98, 18], radius=3, fill=(38, 16, 14), outline=ac, width=1)
        draw.text((62, 6), "ALERT", font=FONT_BADGE, fill=ac)
        x_next = 103
        has_second = True

    temp_c, cpu_pct, ram_pct = get_sys_stats()
    t_col = LED_RED if temp_c >= 75 else (LED_AMBER if temp_c >= 62 else LED_GREEN)
    c_col = LED_RED if cpu_pct >= 85 else (LED_AMBER if cpu_pct >= 55 else TEXT_WARM)
    draw.text((x_next, 6), f"{int(round(temp_c))}°C", font=FONT_CLOCK, fill=t_col)
    if has_second:
        draw.text((x_next + 32, 6), f"C:{int(round(cpu_pct))}%", font=FONT_CLOCK, fill=c_col)
    else:
        draw.text((x_next + 34, 6), f"CPU {int(round(cpu_pct))}%", font=FONT_CLOCK, fill=c_col)
        draw.text((x_next + 88, 6), f"RAM {int(round(ram_pct))}%", font=FONT_CLOCK, fill=TEXT_DIM)

    clock_str = datetime.now().strftime("%H:%M:%S")
    draw.text((WIDTH - 101, 5), clock_str, font=FONT_CLOCK, fill=TEXT_WARM)
    if wifi_mgr is not None:
        wifi_mgr.draw_wifi_icon(draw, WIDTH - 42, 4, size=14)
    draw.text((WIDTH - 21, 4), "⚙", font=FONT_HEADER, fill=TEXT_WARM)


def pace_symbol(pace):
    if pace == "fast":
        return "▲", LED_RED
    if pace == "steady":
        return "→", LED_AMBER
    return "·", TEXT_DIM


def render_overview(img, draw, providers, t, source, cfg):
    thresh = int(cfg.get("alert_threshold", 85))
    has_alert = any(p["limit_5h"] >= thresh or p["limit_7d"] >= thresh for p in providers)
    draw_header(draw, t, source, cfg, has_alert=has_alert)
    status_font, language = panel_font(resolve_language(cfg["language"]), 9)

    y0 = 24
    n_show = min(6, len(providers))
    slot_h = 36 if n_show >= 6 else 42
    card_h = 33 if n_show >= 6 else 38
    margin_x = 5

    for i, p in enumerate(providers[:6]):
        y = y0 + i * slot_h
        color = tuple(p["color"])
        pct5 = p["limit_5h"]
        pct7 = p["limit_7d"]

        if pct5 >= thresh or pct7 >= thresh:
            alert_pulse = 0.35 + 0.65 * (0.5 + 0.5 * math.sin(t * 4.5))
            border = blend(CARD_BORDER, LED_RED, alert_pulse)
        else:
            border = CARD_BORDER

        draw.rounded_rectangle(
            [margin_x, y, WIDTH - margin_x, y + card_h],
            radius=5,
            fill=CARD_BG,
            outline=border,
            width=1,
        )

        draw.rounded_rectangle(
            [margin_x + 1, y + 3, margin_x + 4, y + card_h - 3],
            radius=1,
            fill=color,
        )

        # Animated Icon Box
        ib = card_h - 6
        ix = margin_x + 7
        iy = y + 3
        draw.rounded_rectangle([ix, iy, ix + ib, iy + ib], radius=5, fill=ICON_BG)
        paste_provider_icon(img, draw, p["id"], ix + ib // 2, iy + ib // 2, max(9, ib // 2 - 2), t, color)

        # Provider name + pace + reset countdown
        nx = ix + ib + 5
        draw.text((nx, y + 3), p["name"], font=FONT_NAME, fill=TEXT_WHITE)
        if p.get("configured") is False:
            draw.text((134, y + 11), message(language, "no_data"), font=status_font, fill=TEXT_DIM)
            continue
        psym, pcol = pace_symbol(p.get("pace", "steady"))
        rst_show = p["reset_5h_sec"] if p["reset_5h_sec"] > 0 else p["reset_7d_sec"]
        draw.text((nx, y + card_h - 14), fmt_countdown_short(rst_show), font=FONT_TINY, fill=TEXT_WARM)
        draw.text((nx + 44, y + card_h - 15), psym, font=FONT_TINY, fill=pcol)

        # Segmented LED step bars (adaptive: 1 tall bar if only 5h OR 7d, 2 bars if both)
        has_5h = p.get("has_5h", True)
        has_7d = p.get("has_7d", True)
        bx_lbl = 116
        bx = 134
        bw = 146

        if has_5h and has_7d:
            b5_h = 9 if n_show >= 6 else 11
            b7_h = 8 if n_show >= 6 else 9
            y5 = y + 4
            y7 = y + card_h - b7_h - 4

            lbl_top = p.get("label_top", "5h")
            lbl_bot = p.get("label_bot", "7d")

            c5 = led_color_for_pct(pct5)
            draw.text((bx_lbl, y5 - 1), lbl_top, font=FONT_TINY, fill=TEXT_WARM)
            draw_segmented_bar(draw, bx, y5, bw, b5_h, pct5, c5, t + i * 0.4, segments=18, gap=2, pulse_tip=True)
            draw.text((bx + bw + 5, y5 - 1), f"{int(round(pct5)):2d}%", font=FONT_PCT, fill=c5)

            c7 = led_color_for_pct(pct7)
            draw.text((bx_lbl, y7 - 1), lbl_bot, font=FONT_TINY, fill=TEXT_DIM if lbl_bot == "7d" else TEXT_WARM)
            draw_segmented_bar(draw, bx, y7, bw, b7_h, pct7, c7, t + i * 0.7, segments=18, gap=2, pulse_tip=False)
            draw.text((bx + bw + 5, y7 - 1), f"{int(round(pct7)):2d}%", font=FONT_PCT, fill=c7)
        else:
            lbl = p.get("label_bot", "7d") if has_7d else p.get("label_top", "5h")
            pct = pct7 if has_7d else pct5
            col = led_color_for_pct(pct)
            bh = 9 if n_show >= 6 else 11
            by = y + (card_h - bh) // 2
            draw.text((bx_lbl, by - 1), lbl, font=FONT_TINY, fill=TEXT_WARM)
            draw_segmented_bar(draw, bx, by, bw, bh, pct, col, t + i * 0.5, segments=18, gap=2, pulse_tip=True)
            draw.text((bx + bw + 5, by - 1), f"{int(round(pct)):2d}%", font=FONT_PCT, fill=col)


def _grid7_rects(item_count):
    """Return the shared layout rectangles for rendering and touch input."""
    rects = []
    if item_count > 4:
        top = (item_count + 1) // 2
        rows = ((top, 26, 129), (item_count - top, 133, 236))
    else:
        rows = ((item_count, 68, 194),)
    for count, y1, y2 in rows:
        for i in range(count):
            pitch = (WIDTH - 4) / count
            x1 = 4 + round(i * pitch)
            x2 = round((i + 1) * pitch)
            rects.append((x1, y1, x2, y2))
    return rects


def render_tacho_grid(img, draw, providers, t, source, cfg):
    """7-tile segmented tachometer dashboard (4 top + 3 bottom)."""
    items = expand_items_7(providers)
    thresh = int(cfg.get("alert_threshold", 85))
    has_alert = any(it["available"] and it["pct_main"] >= thresh for it in items)
    draw_header(draw, t, source, cfg, has_alert=has_alert)

    rects = _grid7_rects(len(items))
    for i, it in enumerate(items):
        x1, y1, x2, y2 = rects[i]
        cw, ch = x2 - x1, y2 - y1
        cx = (x1 + x2) // 2
        color = tuple(it["color"])
        pct = it["pct_main"]
        pct_sub = it["pct_sub"]

        if it["available"] and pct >= thresh:
            ap = 0.35 + 0.65 * (0.5 + 0.5 * math.sin(t * 4.5))
            border = blend(CARD_BORDER, LED_RED, ap)
        else:
            border = CARD_BORDER

        draw.rounded_rectangle([x1, y1, x2, y2], radius=6, fill=CARD_BG, outline=border, width=1)

        # Tacho arc centered in upper 62% of card
        r_outer = min(cw // 2 - 6, 32)
        cy = y1 + r_outer + 8
        col_m = led_color_for_pct(pct)
        draw_segmented_arc(draw, cx, cy, r_outer, 6, pct, col_m, t + i * 0.3, segments=12, start_deg=150, sweep_deg=240, gap_deg=4)
        if it["available"] and pct_sub is not None:
            col_s = led_color_for_pct(pct_sub)
            draw_segmented_arc(draw, cx, cy, r_outer - 8, 4, pct_sub, col_s, t + i * 0.6, segments=12, start_deg=150, sweep_deg=240, gap_deg=4)

        # Big centered % text
        pct_str = f"{int(round(pct))}%" if it["available"] else "–"
        f_p = FONT_PCT_MD if cw >= 90 else FONT_NAME
        tw = len(pct_str) * (10 if cw >= 90 else 7)
        draw.text((cx - tw // 2, cy - (9 if cw >= 90 else 7)), pct_str, font=f_p, fill=col_m)

        # Bottom label: animated mini icon + name + countdown
        paste_provider_icon(img, draw, it["id"], x1 + 12, y2 - 22, 7, t, color)
        draw.text((x1 + 21, y2 - 28), it["name"][:7], font=FONT_TINY, fill=TEXT_WHITE)
        rst_s = fmt_countdown_short(it["rst_main"]) if it["rst_main"] else "–"
        draw.text((x1 + 21, y2 - 15), rst_s, font=FONT_TINY, fill=TEXT_WARM)


def render_hud_grid(img, draw, providers, t, source, cfg):
    """7-tile Big-Digits HUD dashboard with colored perimeter LED bars."""
    items = expand_items_7(providers)
    thresh = int(cfg.get("alert_threshold", 85))
    has_alert = any(it["available"] and it["pct_main"] >= thresh for it in items)
    draw_header(draw, t, source, cfg, has_alert=has_alert)

    rects = _grid7_rects(len(items))
    for i, it in enumerate(items):
        x1, y1, x2, y2 = rects[i]
        cw = x2 - x1
        cx = (x1 + x2) // 2
        color = tuple(it["color"])
        pct = it["pct_main"]
        col = led_color_for_pct(pct)

        bg = blend(CARD_BG, LED_RED, 0.14) if it["available"] and pct >= thresh else CARD_BG
        if it["available"] and pct >= thresh:
            ap = 0.35 + 0.65 * (0.5 + 0.5 * math.sin(t * 4.5))
            border = blend(CARD_BORDER, LED_RED, ap)
        else:
            border = CARD_BORDER

        draw.rounded_rectangle([x1, y1, x2, y2], radius=6, fill=bg, outline=border, width=1)
        # Top accent bar
        draw.rounded_rectangle([x1 + 4, y1 + 3, x2 - 4, y1 + 6], radius=1, fill=color)

        # Header row inside card: icon + name
        paste_provider_icon(img, draw, it["id"], x1 + 13, y1 + 18, 7, t, color)
        draw.text((x1 + 23, y1 + 12), it["name"][:7], font=FONT_TINY, fill=TEXT_WHITE)

        # Huge percentage
        pct_str = f"{int(round(pct))}%" if it["available"] else "–"
        f_p = FONT_PCT_BIG if cw >= 90 else FONT_PCT_LG
        tw = len(pct_str) * (13 if cw >= 90 else 12)
        draw.text((cx - tw // 2, y1 + 34), pct_str, font=f_p, fill=col)

        # Compact segmented bar at bottom + reset time
        draw_segmented_bar(draw, x1 + 6, y2 - 26, cw - 12, 8, pct, col, t + i * 0.4, segments=10, gap=2, pulse_tip=True)
        rst_s = fmt_countdown_short(it["rst_main"]) if it["rst_main"] else "–"
        draw.text((x1 + 7, y2 - 14), rst_s, font=FONT_TINY, fill=TEXT_WARM)


def render_focus(img, draw, providers, t, source, cfg):
    """Focus + Sidebar: 1 big tachometer on left + 7 clickable mini-pills on right."""
    items = expand_items_7(providers)
    thresh = int(cfg.get("alert_threshold", 85))
    has_alert = any(it["available"] and it["pct_main"] >= thresh for it in items)
    draw_header(draw, t, source, cfg, has_alert=has_alert)
    text_font, language = panel_font(resolve_language(cfg["language"]), 9)

    f_idx = state.get("focus_idx", 0) % len(items)
    cur = items[f_idx]
    color = tuple(cur["color"])
    pct = cur["pct_main"]
    col = led_color_for_pct(pct)

    # Left main panel (x=4..190, y=26..236)
    draw.rounded_rectangle([4, 26, 190, 236], radius=8, fill=CARD_BG, outline=color, width=1)
    paste_provider_icon(img, draw, cur["id"], 22, 44, 10, t, color)
    draw.text((36, 36), cur["name"].upper(), font=FONT_NAME_LG, fill=TEXT_WHITE)

    # Large Tacho
    cx, cy = 97, 134
    draw_segmented_arc(draw, cx, cy, 58, 12, pct, col, t, segments=20, start_deg=145, sweep_deg=250, gap_deg=3)
    if cur["available"] and cur["pct_sub"] is not None:
        col_s = led_color_for_pct(cur["pct_sub"])
        draw_segmented_arc(draw, cx, cy, 42, 7, cur["pct_sub"], col_s, t * 0.8, segments=20, start_deg=145, sweep_deg=250, gap_deg=3)

    pct_str = f"{int(round(pct))}%" if cur["available"] else "–"
    draw.text((cx - len(pct_str) * 8, cy - 16), pct_str, font=FONT_PCT_XL, fill=col)
    draw.text((cx, cy + 20), message(language, "used"), anchor="mm", font=text_font, fill=TEXT_WARM)

    rst_str = fmt_reset_clock(cur["rst_main"], language)
    draw.text((14, 214), rst_str, font=text_font, fill=TEXT_WARM)

    # Right sidebar: 7 mini-cards (x=196..316, y=26..236, 30px each)
    for i, it in enumerate(items):
        ry = 26 + i * 30
        sel = (i == f_idx)
        ic = tuple(it["color"])
        pc = led_color_for_pct(it["pct_main"])
        draw.rounded_rectangle(
            [196, ry, 316, ry + 27],
            radius=4,
            fill=(28, 23, 16) if sel else CARD_BG,
            outline=ic if sel else CARD_BORDER,
            width=2 if sel else 1,
        )
        draw.rounded_rectangle([198, ry + 4, 201, ry + 23], radius=1, fill=ic)
        draw.text((206, ry + 7), it["name"][:7], font=FONT_TINY, fill=TEXT_WHITE)
        p_txt = f"{int(round(it['pct_main'])):3d}%" if it["available"] else "–"
        draw.text((282, ry + 7), p_txt, font=FONT_PCT, fill=pc)


def render_spotlight(img, draw, providers, t, source, cfg):
    p = providers[state["spotlight_idx"] % len(providers)]
    color = tuple(p["color"])
    pct5 = p["limit_5h"]
    pct7 = p["limit_7d"]
    text_font, language = panel_font(resolve_language(cfg["language"]), 10)

    # Header with animated icon + provider name + pace badge
    draw.rectangle([0, 0, WIDTH, 34], fill=HEADER_BG)
    draw.line([(0, 34), (WIDTH, 34)], fill=HEADER_BORDER, width=1)
    draw.rounded_rectangle([8, 4, 34, 30], radius=5, fill=ICON_BG, outline=CARD_BORDER, width=1)
    paste_provider_icon(img, draw, p["id"], 21, 17, 11, t, color)
    draw.text((42, 9), p["name"].upper(), font=FONT_NAME_LG, fill=TEXT_WHITE)

    # Burn-rate pill in header
    psym, pcol = pace_symbol(p.get("pace", "steady"))
    eta = p.get("eta_sec", 0)
    pace_txt = f"{psym} ~{fmt_countdown_short(eta)}" if eta > 0 else f"{psym} IDLE"
    px_badge = 128
    draw.rounded_rectangle([px_badge, 8, px_badge + 78, 25], radius=4, fill=(24, 19, 13), outline=pcol, width=1)
    draw.text((px_badge + 6, 11), pace_txt, font=FONT_BADGE, fill=pcol)

    # Mode + Page indicator dots on right + Wi-Fi icon
    n = len(providers)
    dots_x0 = WIDTH - 28 - (n * 10)
    for idx in range(n):
        dc = color if idx == (state["spotlight_idx"] % n) else HEADER_BORDER
        draw.ellipse([dots_x0 + idx * 10, 14, dots_x0 + idx * 10 + 5, 19], fill=dc)
    if wifi_mgr is not None:
        wifi_mgr.draw_wifi_icon(draw, WIDTH - 42, 9, size=14)
    draw.text((WIDTH - 21, 9), "⚙", font=FONT_HEADER, fill=TEXT_WARM)

    if p.get("configured") is False:
        draw.text((14, 62), message(language, "no_data"), font=text_font, fill=TEXT_DIM)
        return

    has_5h = p.get("has_5h", True)
    has_7d = p.get("has_7d", True)

    if has_5h and has_7d:
        if p.get("label_top") == "Pv" and p.get("label_bot") == "Bf":
            if p.get("id") == "claude":
                title_top, title_bot = "Claude Pv", "Claude Bf"
            else:
                title_top, title_bot = message(language, "gpt_private"), message(language, "gpt_work")
        else:
            title_top, title_bot = f"5 {message(language, 'hours')}", f"7 {message(language, 'days')}"
        # ---- TOP BLOCK ----
        c5 = led_color_for_pct(pct5)
        y1 = 44
        draw.text((14, y1 + 8), title_top, font=text_font, fill=TEXT_WARM)
        pct5_txt = f"{int(round(pct5))}%"
        draw.text((WIDTH - 96, y1 - 2), pct5_txt, font=FONT_PCT_BIG, fill=c5)

        draw_segmented_bar(draw, 14, y1 + 29, WIDTH - 28, 22, pct5, c5, t, segments=20, gap=3, pulse_tip=True)

        draw.text((14, y1 + 57), fmt_reset_clock(p["reset_5h_sec"], language), font=text_font, fill=TEXT_WARM)
        cd5 = fmt_countdown_hms(p["reset_5h_sec"])
        draw.text((WIDTH - 14 - len(cd5) * 7, y1 + 57), cd5, font=FONT_LABEL_SM, fill=TEXT_WARM)

        draw.line([(14, 132), (WIDTH - 14, 132)], fill=DIVIDER_COLOR, width=1)

        # ---- BOTTOM BLOCK ----
        c7 = led_color_for_pct(pct7)
        y2 = 144
        draw.text((14, y2 + 8), title_bot, font=text_font, fill=TEXT_WARM)
        pct7_txt = f"{int(round(pct7))}%"
        draw.text((WIDTH - 96, y2 - 2), pct7_txt, font=FONT_PCT_BIG, fill=c7)

        draw_segmented_bar(draw, 14, y2 + 29, WIDTH - 28, 22, pct7, c7, t * 0.7, segments=20, gap=3, pulse_tip=True)

        draw.text((14, y2 + 57), fmt_reset_clock(p["reset_7d_sec"], language), font=text_font, fill=TEXT_WARM)
        cd7 = fmt_countdown_hms(p["reset_7d_sec"])
        draw.text((WIDTH - 14 - len(cd7) * 7, y2 + 57), cd7, font=FONT_LABEL_SM, fill=TEXT_WARM)
    else:
        # ---- SINGLE CENTERED WINDOW (e.g. Claude Max / GPT Pro / Grok Weekly) ----
        title = f"7 {message(language, 'days')}" if has_7d else f"5 {message(language, 'hours')}"
        pct = pct7 if has_7d else pct5
        rsec = p["reset_7d_sec"] if has_7d else p["reset_5h_sec"]
        col = led_color_for_pct(pct)
        yc = 82
        draw.text((14, yc + 8), title, font=text_font, fill=TEXT_WARM)
        pct_txt = f"{int(round(pct))}%"
        draw.text((WIDTH - 102, yc - 2), pct_txt, font=FONT_PCT_BIG, fill=col)

        draw_segmented_bar(draw, 14, yc + 34, WIDTH - 28, 22, pct, col, t, segments=20, gap=3, pulse_tip=True)

        draw.text((14, yc + 66), fmt_reset_clock(rsec, language), font=text_font, fill=TEXT_WARM)
        cd = fmt_countdown_hms(rsec)
        draw.text((WIDTH - 14 - len(cd) * 7, yc + 66), cd, font=FONT_LABEL_SM, fill=TEXT_WARM)


def image_to_rgb565_bytes(img, brightness_pct=100, rotate_180=False):
    layout = FrameLayout(WIDTH, HEIGHT, WIDTH * 2, 0, 16, ((11, 5, 0), (5, 6, 0), (0, 5, 0)))
    return pack_pixels(img, brightness_pct, rotate_180, layout)


# ---------------- Touchscreen Thread (ADS7846 / XPT2046) ----------------

def find_touch_device():
    override = os.environ.get("AI_LIMITS_TOUCH_DEVICE")
    if override:
        return override
    for path in sorted(glob.glob("/sys/class/input/event*/device/name")):
        try:
            with open(path, encoding="utf-8") as device_name:
                name = device_name.read().strip().lower()
            if any(text in name for text in ("ads7846", "touchscreen", "xpt2046")):
                ev = path.split("/")[4]
                dev = f"/dev/input/{ev}"
                if os.path.exists(dev):
                    return dev
        except Exception:
            pass
    return None


# Two columns of controls with a separate language row.
MENU_ROWS = (
    ("display", "mode"), ("dim", "manual_dim"), ("night", "night_mode_enabled"),
    ("rotate", "rotate_180"), ("demo", "demo_mode"), ("refresh", "refresh"),
    ("wifi", "wifi"), ("close", "close"),
)
DISPLAY_MODES = ("overview", "tacho", "focus", "hud", "spotlight", "carousel")


@lru_cache(maxsize=16)
def panel_font(language, size):
    noto = "/usr/share/fonts/truetype/noto/"
    cjk = {"ja": 0, "ko": 1, "zh-Hans": 2, "zh-Hant": 3}
    other = {"ar": "Arabic", "he": "Hebrew", "hi": "Devanagari", "bn": "Bengali", "th": "Thai"}
    try:
        if language in cjk:
            return ImageFont.truetype("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc", size, index=cjk[language]), language
        if language in other:
            return ImageFont.truetype(f"{noto}NotoSans{other[language]}-Regular.ttf", size), language
    except OSError:
        language = "en"
    return load_font(size), language


def draw_settings(draw, cfg):
    font, language = panel_font(resolve_language(cfg["language"]), 11)

    def cell(rect, caption):
        x1, y1, x2, y2 = rect
        draw.rounded_rectangle(rect, radius=5, fill=CARD_BG, outline=CARD_BORDER)
        draw.text(((x1 + x2) / 2, (y1 + y2) / 2), caption, anchor="mm", font=font, fill=TEXT_WHITE)

    draw.text((12, 9), message(language, "settings"), font=font, fill=TEXT_WHITE)
    cell((6, 32, 57, 65), "<")
    picked = cfg["language"]
    name = message(language, "auto") if picked == "auto" else (NAMES[picked] if picked == language else picked)
    cell((63, 32, 257, 65), f"{message(language, 'language')}: {name}")
    cell((263, 32, 314, 65), ">")
    for i, (label, key) in enumerate(MENU_ROWS):
        x = 6 + (i % 2) * 157
        y = 73 + (i // 2) * 41
        text = message(language, label)
        if key == "mode":
            text += ": " + message(language, cfg["mode"])
        elif isinstance(cfg.get(key), bool):
            text += ": " + message(language, "enabled" if cfg[key] else "disabled")
        cell((x, y, x + 151, y + 34), text)


def tap_settings(px, py):
    save = False
    with lock:
        if 32 <= py <= 65 and (px <= 57 or px >= 263):
            choices = ("auto", *NAMES)
            step = -1 if px <= 57 else 1
            config["language"] = choices[(choices.index(config["language"]) + step) % len(choices)]
            save = True
        elif 73 <= py < 237 and (py - 73) % 41 <= 34 and (6 <= px <= 157 or 163 <= px <= 314):
            _, key = MENU_ROWS[((py - 73) // 41) * 2 + int(px >= 163)]
            if key == "close":
                state["settings_open"] = False
            elif key == "wifi":
                if wifi_mgr is not None:
                    state["wifi_open"] = True
                    wifi_mgr.open_settings()
            elif key == "refresh":
                state["fetch_now"].set()
            elif key == "mode":
                mode = config["mode"]
                index = DISPLAY_MODES.index(mode) if mode in DISPLAY_MODES else -1
                config["mode"] = DISPLAY_MODES[(index + 1) % len(DISPLAY_MODES)]
                state["last_carousel_ts"] = time.monotonic()
                save = True
            else:
                config[key] = not config[key]
                save = True
    if save:
        save_config()


def handle_tap(px, py):
    now = time.monotonic()
    with lock:
        state["last_tap"] = (px, py, now)
        mode = config["mode"]
        n = max(1, len(state["latest_providers"]))
        menu_open = state["settings_open"]
        wifi_open = state["wifi_open"]
    if menu_open:
        if wifi_open and wifi_mgr is not None:
            wifi_mgr.handle_tap(px, py)
        else:
            tap_settings(px, py)
        return

    with lock:
        if mode in ("overview", "tacho", "hud", "focus"):
            if py < 34 and px >= WIDTH - 30:
                state["settings_open"] = True
                return
            elif py < 24:
                config["manual_dim"] = not config["manual_dim"]
            elif mode == "overview":
                slot_h = 36 if n >= 6 else 42
                row = int((py - 24) // slot_h)
                if 0 <= row < n:
                    state["spotlight_idx"] = row
                    config["mode"] = "spotlight"
            elif mode in ("tacho", "hud"):
                items = expand_items_7(state["latest_providers"])
                for idx, (rx1, ry1, rx2, ry2) in enumerate(_grid7_rects(len(items))):
                    if rx1 <= px <= rx2 and ry1 <= py <= ry2:
                        state["spotlight_idx"] = items[idx]["src_idx"]
                        config["mode"] = "spotlight"
                        break
            elif mode == "focus":
                items = expand_items_7(state["latest_providers"])
                if px >= 194:
                    row = int((py - 26) // 30)
                    if 0 <= row < len(items):
                        state["focus_idx"] = row
                elif items:
                    cur = items[state.get("focus_idx", 0) % len(items)]
                    state["spotlight_idx"] = cur["src_idx"]
                    config["mode"] = "spotlight"
        else:
            if py < 40 and px >= WIDTH - 30:
                state["settings_open"] = True
                return
            elif py < 36:
                config["mode"] = "overview"
            elif px < WIDTH * 0.30:
                state["spotlight_idx"] = (state["spotlight_idx"] - 1) % n
                state["last_carousel_ts"] = now
            elif px > WIDTH * 0.70:
                state["spotlight_idx"] = (state["spotlight_idx"] + 1) % n
                state["last_carousel_ts"] = now
            else:
                config["mode"] = "overview"
    save_config()


def touch_worker():
    try:
        from evdev import InputDevice, ecodes
    except ImportError:
        print("Touch input requires python3-evdev", file=sys.stderr)
        return
    while state["running"]:
        path = find_touch_device()
        if not path:
            time.sleep(3)
            continue
        try:
            with closing(InputDevice(path)) as dev:
                x_code, y_code = ecodes.ABS_X, ecodes.ABS_Y
                x_info, y_info = dev.absinfo(x_code), dev.absinfo(y_code)
                if x_info is None or y_info is None:
                    x_code, y_code = ecodes.ABS_MT_POSITION_X, ecodes.ABS_MT_POSITION_Y
                    x_info, y_info = dev.absinfo(x_code), dev.absinfo(y_code)
                if x_info is None or y_info is None or x_info.max <= x_info.min or y_info.max <= y_info.min:
                    raise OSError("Unsupported touch axis range")
                state["touch_active"] = True
                raw_x, raw_y = x_info.value, y_info.value
                touching = False
                last_tap = 0.0
                while state["running"]:
                    if not select.select([dev], [], [], 1)[0]:
                        continue
                    for event in dev.read():
                        if event.type == ecodes.EV_ABS and event.code == x_code:
                            raw_x = event.value
                        elif event.type == ecodes.EV_ABS and event.code == y_code:
                            raw_y = event.value
                        elif (event.type == ecodes.EV_KEY and event.code == ecodes.BTN_TOUCH) or (
                            x_code == ecodes.ABS_MT_POSITION_X and event.type == ecodes.EV_ABS and event.code == ecodes.ABS_MT_TRACKING_ID
                        ):
                            pressed = bool(event.value) if event.type == ecodes.EV_KEY else event.value >= 0
                            if not pressed and touching:
                                now = time.monotonic()
                                if now - last_tap > 0.25:
                                    last_tap = now
                                    with lock:
                                        cfg = dict(config)
                                    x = (raw_x - x_info.min) / (x_info.max - x_info.min)
                                    y = (raw_y - y_info.min) / (y_info.max - y_info.min)
                                    if cfg["touch_swap_xy"]:
                                        x, y = y, x
                                    if cfg["touch_invert_x"] != cfg["rotate_180"]:
                                        x = 1 - x
                                    if cfg["touch_invert_y"] != cfg["rotate_180"]:
                                        y = 1 - y
                                    handle_tap(max(0, min(WIDTH - 1, int(x * WIDTH))),
                                               max(0, min(HEIGHT - 1, int(y * HEIGHT))))
                            touching = pressed
        except (OSError, ValueError, AttributeError):
            time.sleep(2)
        finally:
            state["touch_active"] = False


# ---------------- Physical Buttons (KEY1 / KEY2 / KEY3) ----------------

def setup_buttons():
    buttons = []
    try:
        from gpiozero import Button

        def on_key1():
            with lock:
                if state["settings_open"]:
                    state["settings_open"] = state["wifi_open"] = False
                    return
                order = DISPLAY_MODES
                cur = config.get("mode", "overview")
                config["mode"] = order[(order.index(cur) + 1) % len(order)] if cur in order else "overview"
                state["last_carousel_ts"] = time.monotonic()
            save_config()

        def on_key2():
            with lock:
                n = max(1, len(state["latest_providers"]))
                if config["mode"] == "overview":
                    config["mode"] = "spotlight"
                else:
                    state["spotlight_idx"] = (state["spotlight_idx"] + 1) % n
                    state["last_carousel_ts"] = time.monotonic()
            save_config()

        def on_key3():
            with lock:
                config["manual_dim"] = not config["manual_dim"]
            save_config()

        for pin, fn in [(18, on_key1), (25, on_key1), (23, on_key2), (24, on_key3)]:
            try:
                btn = Button(pin, pull_up=True, bounce_time=0.15)
                btn.when_pressed = fn
                buttons.append(btn)
            except Exception:
                pass
    except Exception:
        pass
    return buttons


# ---------------- Web UI Callbacks ----------------

def web_get_state():
    temp_c, cpu_pct, ram_pct = get_sys_stats()
    w_info = {"connected": False, "ssid": "", "signal": 0}
    if wifi_mgr is not None:
        with wifi_mgr.lock:
            w_info = {"connected": wifi_mgr.connected, "ssid": wifi_mgr.ssid, "signal": wifi_mgr.signal}
    with lock:
        cfg = dict(config)
        eff_dim = cfg["manual_dim"] or is_night_time(cfg)
        lf = state.get("last_fetch_wall")
        lt = state.get("last_tap")
        return {
            "config": cfg,
            "providers": state["latest_providers"],
            "is_demo": state["data_source"] == "demo",
            "data_source": state["data_source"],
            "sessions_status": "Remote-Sessions im Webserver-Modus",
            "pi_display": True,
            "effective_dim": eff_dim,
            "touch_active": state["touch_active"],
            "last_tap": [lt[0], lt[1]] if lt else None,
            "sys": {"temp": round(temp_c, 1), "cpu": round(cpu_pct, 1), "ram": round(ram_pct, 1)},
            "wifi": w_info,
            "creds": state.get("creds_status", {}),
            "fetch_status": state.get("fetch_status", {}),
            "last_fetch_str": datetime.fromtimestamp(lf).strftime("%H:%M:%S") if lf else None,
        }


def web_save_keys(data):
    save_api_keys(data)
    with lock:
        enabled = config["enabled_providers"]
    if enabled is not None:
        selected = set(enabled) | {KEY_PROVIDERS[key] for key, val in data.items() if val and key in KEY_PROVIDERS}
        if selected != set(enabled):
            web_update_config({"enabled_providers": list(selected)})
    state["fetch_now"].set()


def fetch_worker():
    while state["running"]:
        state["fetch_now"].clear()
        try:
            with lock:
                enabled = config["enabled_providers"]
            providers, statuses, _ = fetch_all_live(enabled)
            creds = get_credentials_status()
            with lock:
                state["live_providers"] = providers
                state["fetch_status"] = statuses
                state["creds_status"] = creds
                state["last_fetch_wall"] = time.time()
                interval = max(60, config["poll_interval_sec"])
        except Exception as error:
            with lock:
                state["live_providers"] = []
                state["fetch_status"] = {"state": type(error).__name__}
            interval = 180
        state["fetch_now"].wait(timeout=interval)


def web_update_config(patch):
    patch = config_patch(patch, DEFAULT_CONFIG)
    with lock:
        if patch.get("mode") == "settings":
            state["settings_open"] = True
            state["wifi_open"] = False
            patch.pop("mode")
        if patch:
            write_json(CONFIG_PATH, {**config, **patch})
            config.update(patch)
        state["last_carousel_ts"] = time.monotonic()
    if "poll_interval_sec" in patch or "enabled_providers" in patch:
        state["fetch_now"].set()


def web_handle_action(data):
    act = data.get("action")
    with lock:
        n = max(1, len(state["latest_providers"]))
        if act == "next":
            if config["mode"] == "overview":
                config["mode"] = "spotlight"
            else:
                state["spotlight_idx"] = (state["spotlight_idx"] + 1) % n
                state["last_carousel_ts"] = time.monotonic()
        elif act == "prev":
            if config["mode"] == "overview":
                config["mode"] = "spotlight"
            else:
                state["spotlight_idx"] = (state["spotlight_idx"] - 1) % n
                state["last_carousel_ts"] = time.monotonic()
        elif act == "toggle_dim":
            config["manual_dim"] = not config["manual_dim"]
        elif act == "select":
            idx = int(data.get("index", 0))
            state["spotlight_idx"] = idx % n
            config["mode"] = "spotlight"
            state["last_carousel_ts"] = time.monotonic()
        elif act == "refresh_now":
            state["fetch_now"].set()
        elif act == "open_settings" and wifi_mgr is not None:
            state["settings_open"] = state["wifi_open"] = True
            wifi_mgr.open_settings()
    save_config()


def web_save_limits(data):
    providers = parse_limits(data)
    with lock:
        write_json(LIMITS_PATH, providers)
        state["manual_limits"] = providers
        state["live_providers"] = []
        config["demo_mode"] = False
    save_config()


@contextmanager
def open_panel(mode):
    paths = [FB_PATH] if FB_PATH else sorted(glob.glob("/dev/fb[0-9]*"))
    failures = []
    for path in paths:
        try:
            stream = open(path, mode, buffering=0)
            try:
                layout = inspect_framebuffer(stream, WIDTH, HEIGHT)
            except (OSError, ValueError):
                stream.close()
                raise
        except (OSError, ValueError) as error:
            failures.append(f"{path}: {error}")
            continue
        with stream:
            yield stream, layout, path
        return
    details = "; ".join(failures) or "no /dev/fb* devices found"
    raise OSError(f"No compatible {WIDTH}x{HEIGHT} framebuffer ({details}). For HDMI or a desktop, run mac_server.py.")


def main():
    with open_panel("r+b") as (fb, layout, path):
        print(f"{path}: {layout.width}x{layout.height}, {layout.bits} bpp")
        run_panel(fb, layout)


def run_panel(fb, layout):
    global wifi_mgr

    def handle_sig(signum, frame):
        state["running"] = False

    signal.signal(signal.SIGTERM, handle_sig)
    signal.signal(signal.SIGINT, handle_sig)

    def _close_settings():
        with lock:
            state["wifi_open"] = False

    def _toggle_rot():
        with lock:
            config["rotate_180"] = not config.get("rotate_180", False)
        save_config()

    def _toggle_dim():
        with lock:
            config["manual_dim"] = not config.get("manual_dim", False)
        save_config()

    load_config()
    if config["mode"] == "settings":
        config["mode"] = "overview"
        state["settings_open"] = True
    state["manual_limits"] = read_manual_limits()
    wifi_mgr = WifiManager(_close_settings, _toggle_rot, _toggle_dim)
    _buttons = setup_buttons()
    threading.Thread(target=touch_worker, daemon=True).start()
    threading.Thread(target=fetch_worker, daemon=True).start()
    try:
        server = start_web_server(web_get_state, web_update_config, web_handle_action, web_save_limits, web_save_keys)
        print(f"Dashboard: http://127.0.0.1:{server.server_port}/leitstand")
        print(f"Settings:  http://127.0.0.1:{server.server_port}/settings")
    except (OSError, ValueError) as error:
        print(f"Web UI konnte nicht gestartet werden: {error}")

    t0 = time.monotonic()

    while state["running"]:
        frame_start = time.monotonic()
        t = frame_start - t0

        with lock:
            cfg = dict(config)
            settings_open = state["settings_open"]
            wifi_open = state["wifi_open"]

        providers, source = get_providers(cfg)
        with lock:
            state["latest_providers"] = providers
            state["data_source"] = source

            # Auto-carousel rotation
            if providers and cfg["mode"] == "carousel":
                interval = max(3, int(cfg.get("carousel_interval_sec", 8)))
                if (frame_start - state["last_carousel_ts"]) >= interval:
                    state["last_carousel_ts"] = frame_start
                    thresh = int(cfg.get("alert_threshold", 85))
                    if cfg.get("smart_focus_alert"):
                        alerts = [
                            i for i, p in enumerate(providers)
                            if p.get("configured", True) and max(p["limit_5h"], p["limit_7d"]) >= thresh
                        ]
                        state["spotlight_idx"] = (state["spotlight_idx"] + 1) % len(providers)
                        if alerts and state["spotlight_idx"] not in alerts and int(t / interval) % 2 == 1:
                            state["spotlight_idx"] = alerts[0]
                    else:
                        state["spotlight_idx"] = (state["spotlight_idx"] + 1) % len(providers)

            last_tap = state["last_tap"]

        img = Image.new("RGB", (WIDTH, HEIGHT), BG_COLOR)
        draw = ImageDraw.Draw(img)

        if settings_open:
            if wifi_open:
                language = resolve_language(cfg["language"])
                font, language = panel_font(language, 11)
                wifi_mgr.render(draw, {"header": font, "small": font, "tiny": panel_font(language, 9)[0]}, language)
            else:
                draw_settings(draw, cfg)
        elif source == "offline":
            draw_header(draw, t, source, cfg)
            font, language = panel_font(resolve_language(cfg["language"]), 12)
            draw.text((14, 28), message(language, "no_data"), font=font, fill=TEXT_WHITE)
            draw.text((14, 49), f'{message(language, "settings")} · /settings', font=font, fill=TEXT_DIM)
        elif cfg["mode"] == "overview":
            render_overview(img, draw, providers, t, source, cfg)
        elif cfg["mode"] == "tacho":
            render_tacho_grid(img, draw, providers, t, source, cfg)
        elif cfg["mode"] == "hud":
            render_hud_grid(img, draw, providers, t, source, cfg)
        elif cfg["mode"] == "focus":
            render_focus(img, draw, providers, t, source, cfg)
        else:
            render_spotlight(img, draw, providers, t, source, cfg)
            if source != "live":
                label = "IMPORT" if source == "manual" else "DEMO"
                draw.text((WIDTH - 46, HEIGHT - 13), label, font=FONT_BADGE, fill=LED_AMBER)

        # Subtle visual touch ripple (0.25s fade)
        if last_tap and (frame_start - last_tap[2]) < 0.25:
            tx, ty, tts = last_tap
            prog = (frame_start - tts) / 0.25
            rad = int(4 + prog * 14)
            rc = blend(LED_AMBER, BG_COLOR, prog)
            draw.ellipse([tx - rad, ty - rad, tx + rad, ty + rad], outline=rc, width=2)

        eff_dim = cfg["manual_dim"] or is_night_time(cfg)
        bright = int(cfg.get("night_brightness", 30)) if eff_dim else 100

        write_frame(fb, layout, pack_pixels(img, bright, cfg["rotate_180"], layout))

        dt = time.monotonic() - frame_start
        sleep_s = max(0.01, (1.0 / FPS) - dt)
        time.sleep(sleep_s)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check-hardware", action="store_true", help="probe display and touch without writing to them")
    args = parser.parse_args()
    try:
        if args.check_hardware:
            with open_panel("rb") as (_, layout, path):
                print(f"{path}: {layout.width}x{layout.height}, {layout.bits} bpp, stride {layout.stride}")
            print(f"Touch: {find_touch_device() or 'not detected'}")
        else:
            main()
    except (OSError, ValueError) as error:
        parser.exit(1, f"{error}\n")
