#!/usr/bin/env python3
"""
Lightweight Web UI & JSON API for AI Limits Monitor (port 8080).
Includes live status, settings, touch calibration, and local-only credentials management.
"""

import json
import os
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

from leitstand import LEITSTAND_HTML
from fetcher import PROVIDER_IDS
from local_data import ICONS_DIR
from languages import NAMES, browser_script

CONFIG_RANGES = {
    "carousel_interval_sec": (3, 300), "alert_threshold": (0, 100),
    "poll_interval_sec": (120, 3600), "night_start_hour": (0, 23),
    "night_end_hour": (0, 23), "night_brightness": (1, 100),
}
MODES = {"overview", "tacho", "focus", "hud", "spotlight", "carousel", "settings"}
DISPLAY_LAYOUTS = {"auto", "desktop", "compact", "mobile"}
DISPLAY_ROTATIONS = {0, 90, 180, 270}


def config_patch(data, defaults):
    result = {}
    for key, value in data.items():
        if key not in defaults:
            continue
        if key == "language":
            if not isinstance(value, str) or value not in (*NAMES, "auto"):
                continue
        elif key == "display_layout":
            if not isinstance(value, str) or value not in DISPLAY_LAYOUTS:
                continue
        elif key == "display_rotation":
            if type(value) is not int or value not in DISPLAY_ROTATIONS:
                continue
        elif key == "enabled_providers":
            if value is not None and (
                not isinstance(value, list) or any(pid not in PROVIDER_IDS for pid in value)
            ):
                continue
            value = None if value is None else [pid for pid in PROVIDER_IDS if pid in value]
        elif key == "mode":
            if not isinstance(value, str) or value not in MODES:
                continue
        elif key in CONFIG_RANGES:
            low, high = CONFIG_RANGES[key]
            if type(value) is not int or not low <= value <= high:
                continue
        elif type(value) is not type(defaults[key]):
            continue
        result[key] = value
    return result

HTML_PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>AI Limits Monitor</title>
<style>
.language-control { display: flex; flex-direction: row; gap: .5rem; align-items: center; font-size: .875rem; }
#languagePicker { max-width: 12rem; padding: .35rem; color: var(--text); background: var(--card); }
#providerSettings { display: flex; flex-wrap: wrap; gap: .5rem 1rem; margin-bottom: .75rem; }
#providerSettings label { flex-direction: row; align-items: center; }
html[dir=rtl] .provider-row { direction: rtl; }
@media (max-width: 560px) { h1 { flex-wrap: wrap; } }
[hidden] { display:none !important; }
  :root {
    --bg: #080705;
    --card: #120f0b;
    --card-2: #18140e;
    --border: #2e2519;
    --text: #f3ead9;
    --warm: #b59766;
    --dim: #735f40;
    --amber: #e09c38;
    --red: #d94e3b;
    --green: #30bc76;
  }
  * { box-sizing: border-box; }
  html, body { scrollbar-width: none; -ms-overflow-style: none; }
  html::-webkit-scrollbar, body::-webkit-scrollbar { display: none; width: 0; height: 0; }
  body {
    margin: 0; padding: 18px 16px 28px;
    background-color: var(--bg);
    background-image: radial-gradient(circle at 50% 0%, #1a140d 0%, var(--bg) 65%);
    color: var(--text);
    font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
    max-width: 820px; margin-inline: auto; min-height: 100vh;
    touch-action: pan-y;
  }
  h1 {
    font-size: 1.15rem; font-weight: 800; letter-spacing: 0.08em;
    margin: 0 0 16px; padding: 12px 16px;
    display: flex; align-items: center; gap: 10px;
    background: linear-gradient(180deg, var(--card-2) 0%, var(--card) 100%);
    border: 1px solid var(--border); border-radius: 12px;
    box-shadow: 0 8px 24px rgba(0,0,0,0.4);
  }
  h1 .language-control { margin-inline-start: auto; }
  .dot {
    width: 10px; height: 10px; border-radius: 50%;
    background: var(--green); box-shadow: 0 0 12px var(--green);
  }
  .badge {
    font-size: 0.72rem; font-weight: 800; padding: 3px 8px; border-radius: 5px;
    border: 1px solid var(--amber); color: var(--amber); background: #22190c;
  }
  .badge.live { border-color: var(--green); color: var(--green); background: #0f2017; box-shadow: 0 0 10px rgba(48,188,118,0.22); }
  .card {
    position: relative; overflow: hidden;
    background:
      radial-gradient(ellipse 80% 35% at 50% 0%, rgba(224,156,56,0.09) 0%, transparent 72%),
      linear-gradient(180deg, var(--card-2) 0%, var(--card) 100%);
    border: 1px solid var(--border);
    border-radius: 12px; padding: 16px; margin-bottom: 14px;
    box-shadow: inset 0 1px 0 rgba(255,255,255,0.04), 0 8px 24px rgba(0,0,0,0.35);
  }
  .card::before {
    content: ""; position: absolute; top: 0; left: 0; right: 0; height: 2px;
    background: linear-gradient(90deg, transparent, rgba(224,156,56,0.55), transparent);
  }
  .card h2 {
    font-size: 0.8rem; font-weight: 800; color: var(--warm);
    margin: 0 0 12px; text-transform: uppercase; letter-spacing: 0.1em;
  }
  .btn-row { display: flex; flex-wrap: wrap; gap: 8px; }
  button {
    background: #17130d; color: var(--text); border: 1px solid #352a1b;
    padding: 9px 13px; min-height: 38px; border-radius: 7px;
    cursor: pointer; font: inherit; font-size: 0.82rem; font-weight: 700;
    transition: border-color 0.2s, background 0.2s, box-shadow 0.2s;
  }
  button:hover { border-color: var(--amber); background: #211a10; }
  button.active {
    background: #281f11; border-color: var(--amber); color: var(--amber);
    box-shadow: 0 0 12px rgba(224,156,56,0.22);
  }
  .provider-row {
    display: grid; grid-template-columns: 112px 1fr 56px; align-items: center; gap: 12px;
    padding: 10px 8px; border-radius: 8px; border-bottom: 1px solid #221c13; cursor: pointer;
    transition: background 0.2s;
  }
  .provider-row:last-child { border-bottom: none; }
  .provider-row:hover { background: rgba(224,156,56,0.06); }
  .segs { display: grid; grid-template-columns: repeat(20, 1fr); gap: 2px; height: 11px; }
  .seg { border-radius: 1.5px; background: #2b2318; }
  .seg.on.g { background: var(--green); box-shadow: 0 0 6px rgba(48,188,118,0.65); }
  .seg.on.a { background: var(--amber); box-shadow: 0 0 6px rgba(224,156,56,0.65); }
  .seg.on.r { background: var(--red); box-shadow: 0 0 6px rgba(217,78,59,0.7); }
  .seg.off.g { background: #11291c; }
  .seg.off.a { background: #2b2010; }
  .seg.off.r { background: #2b1410; }
  .grid2 { display: grid; grid-template-columns: repeat(auto-fit, minmax(210px, 1fr)); gap: 12px; }
  label { display: flex; flex-direction: column; gap: 5px; font-size: 0.78rem; color: var(--warm); }
  label.inline { flex-direction: row; align-items: center; gap: 9px; cursor: pointer; min-height: 32px; }
  input[type=checkbox] { accent-color: var(--amber); width: 16px; height: 16px; cursor: pointer; }
  input[type=number], input[type=password], input[type=text], select {
    background: #0d0b08; color: var(--text); border: 1px solid #352a1b;
    border-radius: 6px; padding: 8px 10px; font: inherit; font-size: 0.84rem;
    transition: border-color 0.2s;
  }
  input:focus, select:focus { outline: none; border-color: var(--amber); box-shadow: 0 0 0 2px rgba(224,156,56,0.16); }
  a { color: var(--amber); text-decoration: none; }
  a:hover { text-decoration: underline; }
  .btn-row a {
    display: inline-flex; align-items: center; justify-content: center;
    background: #241b0f; color: var(--text); border: 1px solid #7d5d2b;
    padding: 9px 14px; min-height: 38px; border-radius: 7px;
    font: inherit; font-size: 0.82rem; font-weight: 800; text-decoration: none;
    transition: border-color 0.2s, background 0.2s, box-shadow 0.2s;
  }
  .btn-row a:hover { border-color: var(--amber); background: #2f2313; box-shadow: 0 0 12px rgba(224,156,56,0.22); text-decoration: none; }
  .muted { color: var(--dim); font-size: 0.78rem; }
  .ok { color: var(--green); }
  .warn { color: var(--amber); }
  .err { color: var(--red); }
</style>
</head>
<body>
  <h1>
    <span class="dot"></span>
    AI LIMITS MONITOR
    <span id="modeBadge" class="badge"></span>
    <label class="language-control"><span data-text="language"></span><select id="languagePicker"></select></label>
  </h1>

  <div class="muted" id="languageFeedback" role="status"></div>
  <div class="card" data-pi hidden>
    <h2 data-text="display"></h2>
    <div class="btn-row" style="margin-bottom:10px">
      <button id="btn-overview" onclick="setMode('overview')" data-text="overview"></button>
      <button id="btn-tacho" onclick="setMode('tacho')" data-text="tacho"></button>
      <button id="btn-focus" onclick="setMode('focus')" data-text="focus"></button>
      <button id="btn-hud" onclick="setMode('hud')" data-text="hud"></button>
      <button id="btn-spotlight" onclick="setMode('spotlight')" data-text="spotlight"></button>
      <button id="btn-carousel" onclick="setMode('carousel')" data-text="carousel"></button>
      <button onclick="doAction('prev')">◀</button>
      <button onclick="doAction('next')">▶</button>
      <button id="btn-dim" onclick="doAction('toggle_dim')" data-text="dim"></button>
      <button onclick="doAction('open_settings')" data-text="wifi"></button>
    </div>
  </div>
  <div class="card">
    <div class="btn-row" style="margin-bottom:10px">
      <button onclick="doAction('refresh_now')" data-text="refresh"></button>
      <a href="/leitstand" data-text="dashboard"></a>
    </div>
    <div class="muted" id="statusLine">Lade Status…</div>
  </div>

  <div class="card">
    <h2 data-text="providers"></h2>
    <div id="providerSettings"></div>
    <div id="providersList"></div>
  </div>

  <div class="card">
    <h2 data-text="credentials"></h2>
    <div class="muted" id="credSummary" style="margin-bottom:10px"></div>
    <div class="btn-row" style="margin-bottom:12px">
      <button id="btnDiscover" onclick="discoverAccounts()">🔍 Auto-detect CLI accounts</button>
    </div>
    <div class="muted" id="discoverFeedback" style="margin-bottom:10px"></div>
    <div class="grid2" style="margin-bottom:10px">
      <label>GLM / z.ai API Key<input type="password" autocomplete="off" id="key_zai"></label>
      <label>Gemini Token / API Key<input type="password" autocomplete="off" id="key_gemini"></label>
      <label>Kimi Token / API Key<input type="password" autocomplete="off" id="key_kimi"></label>
      <label>Grok API Key<input type="password" autocomplete="off" id="key_grok"></label>
    </div>
    <div class="btn-row">
      <button onclick="saveKeys()" data-text="remember_keys"></button>
      <button onclick="forgetKeys()" data-text="forget_keys"></button>
    </div>
    <div class="muted" id="keyFeedback" style="margin-top:6px"></div>
    <hr style="border:0;border-top:1px solid #2a2217;margin:14px 0 12px">
    <div class="muted" id="extraAccHint" style="margin-bottom:8px">+ Add extra API-key account (multi-account for any provider)</div>
    <div class="grid2" style="margin-bottom:8px">
      <label>Provider
        <select id="extra_provider">
          <option value="glm">GLM / z.ai</option>
          <option value="kimi">Kimi</option>
          <option value="grok">Grok</option>
          <option value="gemini">Gemini</option>
        </select>
      </label>
      <label>Name / Label<input type="text" id="extra_label" placeholder="e.g. Client A / Team"></label>
    </div>
    <div style="display:flex;gap:8px;align-items:end;margin-bottom:8px">
      <label style="flex:1">API Key / Token<input type="password" autocomplete="off" id="extra_key"></label>
      <button onclick="addExtraAccount()">+ Add</button>
    </div>
    <div id="extraAccountsList"></div>
  </div>

  <div class="card">
    <h2 data-text="settings"></h2>
    <div class="grid2">
      <label class="inline"><input type="checkbox" id="cfg_demo" onchange="saveCfg()"> <span data-text="demo"></span></label>
      <label class="inline" data-pi hidden><input type="checkbox" id="cfg_smart" onchange="saveCfg()"> <span data-text="focus"></span></label>
      <label class="inline" data-pi hidden><input type="checkbox" id="cfg_night" onchange="saveCfg()"> <span data-text="night"></span></label>
      <label data-pi hidden><span data-text="carousel_interval"></span><input type="number" id="cfg_carousel" min="3" max="120" onchange="saveCfg()"></label>
      <label><span data-text="threshold"></span><input type="number" id="cfg_alert" min="50" max="99" onchange="saveCfg()"></label>
      <label><span data-text="poll_interval"></span><input type="number" id="cfg_poll" min="120" max="3600" onchange="saveCfg()"></label>
      <label><span data-text="display"></span>
        <select id="cfg_layout" onchange="saveDevicePrefs()">
          <option value="auto">Auto</option>
          <option value="desktop">Tacho (Desktop / 4K)</option>
          <option value="compact">Tacho Compact (4.3″ DSI 800×480)</option>
          <option value="mobile">LED Bars (Horizontal)</option>
        </select>
      </label>
      <label><span data-text="rotate"></span>
        <select id="cfg_rot" onchange="saveDevicePrefs()">
          <option value="0">0°</option>
          <option value="90">90°</option>
          <option value="180">180°</option>
          <option value="270">270°</option>
        </select>
      </label>
      <label data-pi hidden><span data-text="night_start"></span><input type="number" id="cfg_nstart" min="0" max="23" onchange="saveCfg()"></label>
      <label data-pi hidden><span data-text="night_end"></span><input type="number" id="cfg_nend" min="0" max="23" onchange="saveCfg()"></label>
      <label data-pi hidden><span data-text="brightness"></span><input type="number" id="cfg_nbright" min="10" max="100" onchange="saveCfg()"></label>
    </div>
  </div>

  <div class="card" data-pi hidden>
    <h2 data-text="calibration"></h2>
    <div class="grid2">
      <label class="inline"><input type="checkbox" id="cfg_rot180" onchange="saveCfg()"> <span data-text="rotate"></span></label>
      <label class="inline"><input type="checkbox" id="cfg_tswap" onchange="saveCfg()"> <span data-text="swap_xy"></span></label>
      <label class="inline"><input type="checkbox" id="cfg_tinvx" onchange="saveCfg()"> <span data-text="invert_x"></span></label>
      <label class="inline"><input type="checkbox" id="cfg_tinvy" onchange="saveCfg()"> <span data-text="invert_y"></span></label>
    </div>
  </div>

<script src="/i18n.js"></script>
<script>
function escapeHtml(value) {
  return String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
}
function colorClass(p) { return p >= 80 ? 'r' : (p >= 40 ? 'a' : 'g'); }
function renderSegs(pct) {
  const c = colorClass(pct);
  const lit = Math.round((pct / 100) * 20);
  let html = '<div class="segs">';
  for (let i = 0; i < 20; i++) html += `<div class="seg ${i < lit ? 'on' : 'off'} ${c}"></div>`;
  return html + '</div>';
}

async function refresh() {
  try {
    const res = await fetch('/api/state');
    const data = await res.json();
    const cfg = data.config;
    syncLanguage(cfg);
    paintProviderSettings(cfg.enabled_providers);
    document.querySelectorAll('[data-pi]').forEach(el => { el.hidden = !data.pi_display; });
    document.getElementById('cfg_poll').min = 120;

    const badge = document.getElementById('modeBadge');
    const hasLive = data.data_source === 'live';
    badge.textContent = tr(data.data_source || 'offline');
    badge.className = 'badge' + (hasLive ? ' live' : '');

    ['overview','tacho','focus','hud','spotlight','carousel'].forEach(m => {
      const b = document.getElementById('btn-' + m);
      if (b) b.classList.toggle('active', cfg.mode === m);
    });
    document.getElementById('btn-dim').classList.toggle('active', !!cfg.manual_dim);

    const displayStatus = data.pi_display ? `${tr('display')}: ${tr(cfg.mode)} · ${tr('brightness')}: ${data.effective_dim ? cfg.night_brightness + '%' : '100%'} · ${tr('touch')}: ${tr(data.touch_active ? 'enabled' : 'disabled')} · ` : '';
    const status = displayStatus + `${tr('last_update')}: ${data.last_fetch_str || '–'}`;
    document.getElementById('statusLine').textContent = status;

    // Credentials + fetch status summary
    const cs = data.creds || {};
    const fs = data.fetch_status || {};
    const names = {claude:'Claude OAuth', gpt:'GPT OAuth', gemini:'Gemini', glm:'z.ai Key', kimi:'Kimi OAuth', grok:'Grok OAuth'};
    const selected = cfg.enabled_providers ?? Object.keys(names);
    document.getElementById('credSummary').innerHTML = selected.map(k => {
      const has = cs[k];
      const st = fs[k] ? ` (${localizedStatus(fs[k])})` : '';
      const cls = st.includes('OK') ? 'ok' : (has ? 'warn' : 'muted');
      return `<span class="${cls}" style="margin-right:10px">${has ? '✓' : '○'} ${names[k]}${escapeHtml(st)}</span>`;
    }).join(' ');

    const setVal = (id, val, isCheck=false) => {
      const el = document.getElementById(id);
      if (document.activeElement === el) return;
      if (isCheck) el.checked = !!val; else el.value = val;
    };
    setVal('cfg_demo', cfg.demo_mode, true);
    setVal('cfg_smart', cfg.smart_focus_alert, true);
    setVal('cfg_night', cfg.night_mode_enabled, true);
    setVal('cfg_carousel', cfg.carousel_interval_sec);
    setVal('cfg_alert', cfg.alert_threshold);
    setVal('cfg_poll', cfg.poll_interval_sec);
    setVal('cfg_layout', (function(){ try { return localStorage.getItem('aiLimitsLayout'); } catch { return null; } })() || 'auto');
    setVal('cfg_rot', (function(){ try { return localStorage.getItem('aiLimitsRot'); } catch { return null; } })() || '0');
    setVal('cfg_nstart', cfg.night_start_hour);
    setVal('cfg_nend', cfg.night_end_hour);
    setVal('cfg_nbright', cfg.night_brightness);
    setVal('cfg_rot180', cfg.rotate_180, true);
    setVal('cfg_tswap', cfg.touch_swap_xy, true);
    setVal('cfg_tinvx', cfg.touch_invert_x, true);
    setVal('cfg_tinvy', cfg.touch_invert_y, true);

    const rows = [];
    data.providers.forEach((p, idx) => {
      const uncfg = (p.configured === false);
      if (!uncfg && Array.isArray(p.accounts) && p.accounts.length >= 2 && !(p.accounts.length === 2 && p.label_top === 'Pv' && p.label_bot === 'Bf')) {
        p.accounts.forEach(acc => {
          rows.push({
            idx, id:p.id, name:acc.label || providerName(p), uncfg:!acc.ok,
            status:localizedStatus(acc.status || p.status_msg),
            has5:!!acc.has_5h, p5:acc.pct5||0, has7:!!acc.has_7d, p7:acc.pct7||0
          });
        });
      } else if (!uncfg && (p.id === 'claude' || p.id === 'gpt') && p.label_top === 'Pv' && p.label_bot === 'Bf') {
        const mk = (name, det, fbPct, fbHas) => {
          if (det) {
            rows.push({ idx, id:p.id, name, uncfg:false, has5:!!det.has_5h, p5:det.pct5||0, has7:!!det.has_7d, p7:det.pct7||0 });
          } else {
            rows.push({ idx, id:p.id, name, uncfg:!fbHas, has5:false, p5:0, has7:!!fbHas, p7:fbPct||0, status:tr('no_data') });
          }
        };
        mk(p.id === 'gpt' ? tr('gpt_private') : 'Claude Prv', p.priv_detail, p.limit_5h, p.has_5h !== false);
        mk(p.id === 'gpt' ? tr('gpt_work') : 'Claude Brf', p.work_detail, p.limit_7d, p.has_7d !== false);
      } else {
        rows.push({
          idx, id:p.id, name:providerName(p), uncfg, status:localizedStatus(p.status_msg),
          has5:p.has_5h !== false, p5:p.limit_5h||0, has7:p.has_7d !== false, p7:p.limit_7d||0
        });
      }
    });
    const list = document.getElementById('providersList');
    list.innerHTML = rows.map(r => {
      const sub = r.uncfg ? (r.status || 'N/A') : (r.has5 && r.has7 ? `5${tr('hours')} / 7${tr('days')}` : (r.has7 ? `7${tr('days')}` : `5${tr('hours')}`));
      const bars = r.uncfg
        ? renderSegs(0)
        : (r.has5 && r.has7
          ? `${renderSegs(r.p5)}<div style="height:4px"></div>${renderSegs(r.p7)}`
          : renderSegs(r.has5 ? r.p5 : r.p7));
      const pcts = r.uncfg
        ? '<div>–</div>'
        : (r.has5 && r.has7
          ? `<div>${Math.round(r.p5)}%</div><div class="muted">${Math.round(r.p7)}%</div>`
          : `<div>${Math.round(r.has5 ? r.p5 : r.p7)}%</div>`);
      return `
      <div class="provider-row" ${data.pi_display ? `onclick="selectProvider(${r.idx})"` : ''}>
        <div><strong>${escapeHtml(r.name)}</strong><div class="muted">${escapeHtml(sub)}</div></div>
        <div>${bars}</div>
        <div style="text-align:right">${pcts}</div>
      </div>`;
    }).join('');
  } catch (e) {}
}

const providerLabels = {claude:'Claude', gpt:'GPT', gemini:'Gemini', kimi:'Kimi', glm:'GLM', grok:'Grok'};
let providerPreference;
let providerSaving = false;
function paintProviderSettings(selected) {
  if (providerSaving) return;
  const signature = JSON.stringify([selected, activeLanguage]);
  if (signature === providerPreference) return;
  providerPreference = signature;
  const container = document.getElementById('providerSettings');
  container.innerHTML = Object.entries(providerLabels).map(([id, label]) =>
    `<label><input type="checkbox" value="${id}" ${selected === null || selected.includes(id) ? 'checked' : ''}> ${label}</label>`
  ).join('') + `<button type="button">${escapeHtml(tr('use_all'))}</button>`;
  container.querySelector('button').onclick = () => changeProviders(null);
  container.querySelectorAll('input').forEach(input => {
    input.onchange = () => changeProviders([...container.querySelectorAll('input:checked')].map(el => el.value));
  });
}
async function changeProviders(ids) {
  providerSaving = true;
  const container = document.getElementById('providerSettings');
  container.querySelectorAll('input, button').forEach(el => { el.disabled = true; });
  try {
    const res = await fetch('/api/config', {
      method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({enabled_providers:ids}),
    });
    if (!res.ok) throw new Error('Settings could not be saved');
  } catch {
    document.getElementById('languageFeedback').textContent = tr('save_failed');
  } finally {
    providerSaving = false;
    providerPreference = null;
    refresh();
  }
}

async function setMode(mode) {
  await fetch('/api/config', { method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({mode}) });
  refresh();
}
async function doAction(action) {
  await fetch('/api/action', { method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({action}) });
  setTimeout(refresh, 500);
}
async function selectProvider(index) {
  await fetch('/api/action', { method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({action:'select', index}) });
  refresh();
}
async function saveKeys() {
  const payload = {};
  const z = document.getElementById('key_zai').value.trim();
  const gm = document.getElementById('key_gemini').value.trim();
  const k = document.getElementById('key_kimi').value.trim();
  const g = document.getElementById('key_grok').value.trim();
  if (z) payload.z_ai_key = z;
  if (gm) payload.gemini_token = gm;
  if (k) payload.kimi_token = k;
  if (g) payload.grok_key = g;
  if (!Object.keys(payload).length) {
    document.getElementById('keyFeedback').textContent = tr('enter_key');
    return;
  }
  if (!await submitKeys(payload)) return;
  document.getElementById('key_zai').value = '';
  document.getElementById('key_gemini').value = '';
  document.getElementById('key_kimi').value = '';
  document.getElementById('key_grok').value = '';
  document.getElementById('keyFeedback').textContent = tr('keys_saved');
  setTimeout(refresh, 1500);
}
async function submitKeys(payload) {
  try {
    const res = await fetch('/api/keys', { method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify(payload) });
    if (res.ok) return true;
  } catch (e) {}
  document.getElementById('keyFeedback').textContent = tr('keys_failed');
  return false;
}
async function forgetKeys() {
  if (!confirm(tr('confirm_forget'))) return;
  if (await submitKeys({z_ai_key:'', gemini_token:'', kimi_token:'', grok_key:''})) {
    document.getElementById('keyFeedback').textContent = tr('keys_removed');
    setTimeout(refresh, 1500);
  }
}
async function loadExtraAccounts() {
  const isDe = (activeLanguage || '').startsWith('de');
  const btn = document.getElementById('btnDiscover');
  if (btn) btn.textContent = isDe ? '🔍 Konten automatisch suchen' : '🔍 Auto-detect CLI accounts';
  const hint = document.getElementById('extraAccHint');
  if (hint) hint.textContent = isDe
    ? '+ Weiteres API-Key-Konto hinzufügen (beliebig viele pro Anbieter)'
    : '+ Add extra API-key account (unlimited per provider)';
  try {
    const r = await fetch('/api/accounts');
    if (!r.ok) return;
    const list = await r.json();
    const wrap = document.getElementById('extraAccountsList');
    if (!wrap) return;
    if (!Array.isArray(list) || !list.length) {
      wrap.innerHTML = '';
      return;
    }
    wrap.innerHTML = list.map(a => `
      <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;padding:6px 8px;border:1px solid #2b2217;border-radius:6px;margin-top:6px;background:#0e0b08">
        <div><strong>${escapeHtml(a.label)}</strong> <span class="muted">(${escapeHtml(a.provider.toUpperCase())} · ${a.kind === 'oauth' ? 'CLI' : 'API Key'})</span></div>
        <button type="button" style="padding:4px 9px;min-height:28px" onclick="removeExtraAccount('${escapeHtml(a.id)}')">✕</button>
      </div>`).join('');
  } catch {}
}
async function discoverAccounts() {
  const isDe = (activeLanguage || '').startsWith('de');
  const fb = document.getElementById('discoverFeedback');
  if (fb) fb.textContent = isDe ? 'Suche lokale CLI-Konten…' : 'Scanning local CLI sign-ins…';
  try {
    const res = await fetch('/api/discover', { method:'POST', headers:{'Content-Type':'application/json'}, body: '{}' });
    const data = await res.json();
    if (!res.ok) throw new Error('failed');
    const items = data.discovered || [];
    const added = items.filter(x => x.status === 'added');
    if (added.length) {
      fb.textContent = (isDe ? `✓ ${added.length} neue(s) Konto/Konten gefunden: ` : `✓ Found ${added.length} new account(s): `)
        + added.map(x => x.label).join(', ');
    } else if (items.length) {
      fb.textContent = isDe
        ? `✓ Alle ${items.length} lokalen CLI-Konten sind bereits verbunden.`
        : `✓ All ${items.length} local CLI account(s) are already connected.`;
    } else {
      fb.textContent = isDe
        ? 'Keine weiteren lokalen CLI-Logins (~/.claude*, ~/.codex*, ~/.gemini*, …) gefunden.'
        : 'No additional local CLI logins (~/.claude*, ~/.codex*, ~/.gemini*, …) found.';
    }
    loadExtraAccounts();
    setTimeout(refresh, 1200);
  } catch {
    if (fb) fb.textContent = tr('save_failed');
  }
}
async function addExtraAccount() {
  const provider = document.getElementById('extra_provider').value;
  const label = document.getElementById('extra_label').value.trim();
  const api_key = document.getElementById('extra_key').value.trim();
  if (!api_key) {
    document.getElementById('keyFeedback').textContent = tr('enter_key');
    return;
  }
  try {
    const res = await fetch('/api/accounts', {
      method:'POST', headers:{'Content-Type':'application/json'},
      body: JSON.stringify({ action:'add', provider, label, api_key }),
    });
    if (!res.ok) throw new Error('failed');
    document.getElementById('extra_label').value = '';
    document.getElementById('extra_key').value = '';
    document.getElementById('keyFeedback').textContent = tr('keys_saved');
    loadExtraAccounts();
    setTimeout(refresh, 1200);
  } catch {
    document.getElementById('keyFeedback').textContent = tr('keys_failed');
  }
}
async function removeExtraAccount(id) {
  try {
    await fetch('/api/accounts', {
      method:'POST', headers:{'Content-Type':'application/json'},
      body: JSON.stringify({ action:'remove', id }),
    });
    loadExtraAccounts();
    setTimeout(refresh, 800);
  } catch {}
}
function saveDevicePrefs() {
  try {
    localStorage.setItem('aiLimitsLayout', document.getElementById('cfg_layout').value || 'auto');
    localStorage.setItem('aiLimitsRot', String(parseInt(document.getElementById('cfg_rot').value, 10) || 0));
  } catch {}
}
async function saveCfg() {
  saveDevicePrefs();
  const payload = {
    demo_mode: document.getElementById('cfg_demo').checked,
    smart_focus_alert: document.getElementById('cfg_smart').checked,
    night_mode_enabled: document.getElementById('cfg_night').checked,
    carousel_interval_sec: parseInt(document.getElementById('cfg_carousel').value) || 8,
    alert_threshold: document.getElementById('cfg_alert').valueAsNumber,
    poll_interval_sec: parseInt(document.getElementById('cfg_poll').value) || 180,
    night_start_hour: document.getElementById('cfg_nstart').valueAsNumber,
    night_end_hour: document.getElementById('cfg_nend').valueAsNumber,
    night_brightness: parseInt(document.getElementById('cfg_nbright').value) || 30,
    rotate_180: document.getElementById('cfg_rot180').checked,
    touch_swap_xy: document.getElementById('cfg_tswap').checked,
    touch_invert_x: document.getElementById('cfg_tinvx').checked,
    touch_invert_y: document.getElementById('cfg_tinvy').checked,
  };
  try {
    await fetch('/api/config', { method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify(payload) });
  } catch {}
  refresh();
}

(function enableSettingsSwipe() {
  let dragging = false, moved = false, suppressClick = false, startY = 0, lastY = 0, startScroll = 0, vel = 0, raf = 0;
  const glide = () => {
    if (Math.abs(vel) < 0.5) { raf = 0; return; }
    window.scrollBy(0, vel);
    vel *= 0.92;
    raf = requestAnimationFrame(glide);
  };
  document.addEventListener('pointerdown', (e) => {
    if (e.button !== 0) return;
    if (e.target && e.target.closest('input, select, textarea')) return;
    if (raf) { cancelAnimationFrame(raf); raf = 0; }
    dragging = true; moved = false; vel = 0; startY = e.clientY; lastY = 0; startScroll = window.scrollY;
  });
  window.addEventListener('pointermove', (e) => {
    if (!dragging) return;
    const d = e.clientY - startY;
    if (!moved && Math.abs(d) > 6) moved = true;
    if (!moved) return;
    vel = (lastY - d) * 0.65;
    lastY = d;
    window.scrollTo(0, startScroll - d);
  }, { passive: true });
  const endDrag = () => {
    if (!dragging) return;
    dragging = false;
    if (moved) {
      suppressClick = true;
      setTimeout(() => { suppressClick = false; }, 120);
      if (Math.abs(vel) > 1.2) raf = requestAnimationFrame(glide);
    }
  };
  window.addEventListener('pointerup', endDrag);
  window.addEventListener('pointercancel', endDrag);
  document.addEventListener('click', (e) => {
    if (suppressClick) { e.preventDefault(); e.stopPropagation(); }
  }, true);
})();

connectLanguagePicker(() => { refresh(); loadExtraAccounts(); });
refresh();
loadExtraAccounts();
setInterval(refresh, 2500);
</script>
</body>
</html>
"""


MANIFEST_JSON = json.dumps({
    "name": "AI Limits Leitstand",
    "short_name": "AI Limits",
    "start_url": "/leitstand",
    "scope": "/",
    "display": "standalone",
    "orientation": "landscape",
    "background_color": "#080705",
    "theme_color": "#080705",
    "icons": [
        {"src": "/apple-touch-icon.png", "sizes": "640x640", "type": "image/png"},
    ],
})

SW_JS = "self.addEventListener('fetch', () => {});"


def start_web_server(get_state_fn, update_config_fn, handle_action_fn, save_limits_fn, save_keys_fn, port=None):
    if port is None:
        port = int(os.environ.get("AI_LIMITS_PORT", "8080"))
        if not 1 <= port <= 65535:
            raise ValueError("AI_LIMITS_PORT must be between 1 and 65535")
    public_origin = os.environ.get("AI_LIMITS_PUBLIC_ORIGIN", "")
    public = urlsplit(public_origin)
    if public_origin and (
        public.scheme != "https" or not public.hostname or public.username is not None
        or public.password is not None or public.path or public.query or public.fragment
        or public_origin != f"https://{public.netloc}"
    ):
        raise ValueError("AI_LIMITS_PUBLIC_ORIGIN must be an HTTPS origin without a trailing slash")
    allowed_hosts = {
        h.strip().lower()
        for h in os.environ.get("AI_LIMITS_ALLOWED_HOSTS", "").split(",")
        if h.strip()
    }

    i18n = browser_script().encode("utf-8")

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):
            pass

        def end_headers(self):
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            super().end_headers()

        def _expected_origin(self):
            host = self.headers.get("Host", "").lower()
            xf_host = self.headers.get("X-Forwarded-Host", "").split(",")[0].strip().lower()
            active_port = self.server.server_port
            if host in (f"localhost:{active_port}", f"127.0.0.1:{active_port}"):
                return f"http://{host}"
            # Allow Docker / port-forwarded loopback access (e.g. -p 9000:8080, IPv4 & IPv6)
            if host.startswith("[::1]"):
                rest = host[5:]
                if not rest or (rest.startswith(":") and rest[1:].isdigit()):
                    return f"http://{host}"
            host_only, _, host_port = host.partition(":")
            if host_only in ("localhost", "127.0.0.1") and (not host_port or host_port.isdigit()):
                return f"http://{host}"
            if public_origin and (host == public.netloc.lower() or xf_host == public.netloc.lower()):
                return public_origin
            if host in allowed_hosts:
                return public_origin or f"http://{host}"
            return None

        def _send_json(self, obj, status=200):
            body = json.dumps(obj, allow_nan=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_HEAD(self):
            if not self._expected_origin():
                self.send_response(403)
                self.end_headers()
                return
            path = self.path.split("?", 1)[0]
            if path in ("/", "/settings", "/leitstand", "/api/state", "/api/summary", "/metrics", "/manifest.json", "/sw.js", "/i18n.js"):
                self.send_response(200)
                ct = (
                    "text/plain; version=0.0.4; charset=utf-8" if path == "/metrics"
                    else ("application/json; charset=utf-8" if path in ("/api/state", "/api/summary") else "text/html; charset=utf-8")
                )
                self.send_header("Content-Type", ct)
                self.send_header("Cache-Control", "no-store")
                self.send_header("Content-Length", "0")
                self.end_headers()
            else:
                self.send_response(404)
                self.end_headers()

        def do_GET(self):
            if not self._expected_origin():
                self._send_json({"error": "invalid host"}, 403)
                return
            if self.path.split("?", 1)[0] in ("/", "/settings"):
                body = HTML_PAGE.encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Cache-Control", "no-store")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            elif self.path.startswith("/leitstand"):
                body = LEITSTAND_HTML.encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Cache-Control", "no-store")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            elif self.path == "/manifest.json":
                body = MANIFEST_JSON.encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/manifest+json; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            elif self.path == "/i18n.js":
                self.send_response(200)
                self.send_header("Content-Type", "application/javascript; charset=utf-8")
                self.send_header("Cache-Control", "no-store")
                self.send_header("Content-Length", str(len(i18n)))
                self.end_headers()
                self.wfile.write(i18n)
            elif self.path == "/sw.js":
                body = SW_JS.encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/javascript; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            elif self.path == "/apple-touch-icon.png":
                fpath = os.path.join(ICONS_DIR, "claude.png")
                if os.path.isfile(fpath):
                    with open(fpath, "rb") as f:
                        body = f.read()
                    self.send_response(200)
                    self.send_header("Content-Type", "image/png")
                    self.send_header("Cache-Control", "public, max-age=86400")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                else:
                    self._send_json({"error": "not found"}, 404)
            elif self.path.startswith("/icons/"):
                fname = os.path.basename(self.path.split("?")[0])
                fpath = os.path.join(ICONS_DIR, fname)
                if fname.endswith(".png") and os.path.isfile(fpath):
                    with open(fpath, "rb") as f:
                        body = f.read()
                    self.send_response(200)
                    self.send_header("Content-Type", "image/png")
                    self.send_header("Cache-Control", "public, max-age=86400")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                else:
                    self._send_json({"error": "not found"}, 404)
            elif self.path == "/api/state":
                self._send_json(get_state_fn())
            elif self.path == "/api/accounts":
                import fetcher as _fetcher
                items = [
                    {
                        "id": a["id"],
                        "provider": a["provider"],
                        "label": a["label"],
                        "kind": "api_key" if a.get("api_key") else "oauth",
                    }
                    for a in _fetcher.load_extra_accounts()
                ]
                self._send_json(items)
            elif self.path == "/api/summary":
                st = get_state_fn()
                summary = {
                    "data_source": st.get("data_source", "offline"),
                    "last_fetch": st.get("last_fetch_str"),
                    "providers": {},
                    "sessions": {
                        "total": len(st.get("sessions") or []),
                        "running": sum(1 for s in (st.get("sessions") or []) if s.get("connected") and not s.get("needs_input")),
                        "needs_input": sum(1 for s in (st.get("sessions") or []) if s.get("needs_input")),
                    },
                }
                for p in (st.get("providers") or []):
                    pid = p.get("id")
                    if not pid:
                        continue
                    summary["providers"][pid] = {
                        "name": p.get("name") or pid,
                        "configured": p.get("configured", True),
                        "pct_5h": round(float(p.get("limit_5h") or 0), 1),
                        "pct_7d": round(float(p.get("limit_7d") or 0), 1),
                        "reset_5h_sec": int(p.get("reset_5h_sec") or 0),
                        "reset_7d_sec": int(p.get("reset_7d_sec") or 0),
                        "pace": p.get("pace", "idle"),
                    }
                self._send_json(summary)
            elif self.path == "/metrics":
                st = get_state_fn()
                lines = [
                    "# HELP ai_limit_5h_pct Current 5h (or primary) AI limit usage percent",
                    "# TYPE ai_limit_5h_pct gauge",
                    "# HELP ai_limit_7d_pct Current 7d (or secondary) AI limit usage percent",
                    "# TYPE ai_limit_7d_pct gauge",
                    "# HELP ai_limit_reset_5h_sec Seconds until 5h/primary reset",
                    "# TYPE ai_limit_reset_5h_sec gauge",
                    "# HELP ai_limit_reset_7d_sec Seconds until 7d/secondary reset",
                    "# TYPE ai_limit_reset_7d_sec gauge",
                    "# HELP ai_limit_configured Whether provider credentials are configured and live",
                    "# TYPE ai_limit_configured gauge",
                ]
                for p in (st.get("providers") or []):
                    pid = str(p.get("id") or "unknown").replace('"', "")
                    name = str(p.get("name") or pid).replace('"', "")
                    lbl = f'provider="{pid}",name="{name}"'
                    lines.append(f"ai_limit_5h_pct{{{lbl}}} {float(p.get('limit_5h') or 0):.2f}")
                    lines.append(f"ai_limit_7d_pct{{{lbl}}} {float(p.get('limit_7d') or 0):.2f}")
                    lines.append(f"ai_limit_reset_5h_sec{{{lbl}}} {int(p.get('reset_5h_sec') or 0)}")
                    lines.append(f"ai_limit_reset_7d_sec{{{lbl}}} {int(p.get('reset_7d_sec') or 0)}")
                    lines.append(f"ai_limit_configured{{{lbl}}} {1 if p.get('configured', True) else 0}")
                sess = st.get("sessions") or []
                lines.append("# HELP ai_limit_sessions_total Total Claude Code sessions")
                lines.append("# TYPE ai_limit_sessions_total gauge")
                lines.append(f"ai_limit_sessions_total {len(sess)}")
                lines.append(f"ai_limit_sessions_running {sum(1 for s in sess if s.get('connected') and not s.get('needs_input'))}")
                lines.append(f"ai_limit_sessions_needs_input {sum(1 for s in sess if s.get('needs_input'))}")
                body = ("\n".join(lines) + "\n").encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/plain; version=0.0.4; charset=utf-8")
                self.send_header("Cache-Control", "no-store")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            else:
                self._send_json({"error": "not found"}, 404)

        def do_POST(self):
            expected = self._expected_origin()
            origin = self.headers.get("Origin")
            if not expected or (origin is not None and origin != expected):
                self._send_json({"error": "invalid origin"}, 403)
                return
            if self.headers.get_content_type() != "application/json":
                self._send_json({"error": "expected application/json"}, 415)
                return
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if not 0 < length <= 65536:
                    self._send_json({"error": "invalid request size"}, 413)
                    return
                data = json.loads(self.rfile.read(length).decode("utf-8"))
                expected_type = list if self.path == "/api/limits" else dict
                if not isinstance(data, expected_type):
                    raise ValueError("invalid request shape")
                if self.path == "/api/keys":
                    if any(not isinstance(value, str) or len(value) > 8192 for value in data.values()):
                        raise ValueError("invalid key")
                    data = {key: value.strip() for key, value in data.items()}
                if self.path == "/api/action" and data.get("action") == "select":
                    if type(data.get("index")) is not int:
                        raise ValueError("invalid selection")
            except (ValueError, RecursionError):
                self._send_json({"error": "invalid json"}, 400)
                return

            try:
                if self.path == "/api/config":
                    update_config_fn(data)
                elif self.path == "/api/action":
                    handle_action_fn(data)
                elif self.path == "/api/limits":
                    save_limits_fn(data)
                elif self.path == "/api/keys":
                    save_keys_fn(data)
                elif self.path == "/api/discover":
                    import setup_monitor as _setup_monitor
                    discovered = _setup_monitor.auto_discover_and_import()
                    try:
                        handle_action_fn({"action": "refresh_now"})
                    except Exception:
                        pass
                    self._send_json({"ok": True, "discovered": discovered})
                    return
                elif self.path == "/api/accounts":
                    import fetcher as _fetcher
                    act = data.get("action")
                    if act == "add":
                        _fetcher.add_extra_account(
                            data.get("provider", ""),
                            data.get("label", ""),
                            api_key=data.get("api_key", ""),
                        )
                    elif act == "remove":
                        _fetcher.remove_extra_account(data.get("id", ""))
                    else:
                        raise ValueError("invalid account action")
                    try:
                        handle_action_fn({"action": "refresh_now"})
                    except Exception:
                        pass
                else:
                    self._send_json({"error": "not found"}, 404)
                    return
            except (ValueError, OverflowError):
                self._send_json({"error": "invalid data"}, 400)
            except OSError:
                self._send_json({"error": "local storage unavailable"}, 500)
            else:
                self._send_json({"ok": True})

    class ReusableThreadingHTTPServer(ThreadingHTTPServer):
        allow_reuse_address = (os.name != "nt")

    bind_host = os.environ.get("AI_LIMITS_BIND", "127.0.0.1").strip() or "127.0.0.1"
    server = ReusableThreadingHTTPServer((bind_host, port), Handler)
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()
    return server
