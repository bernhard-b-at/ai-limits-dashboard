"""
16:9 4K Leitstand (Mission Control) HTML/SVG dashboard for HDMI, desktop, tablet & mobile browsers.
Served at /leitstand by web_ui.py.
Features: 22-language i18n, LED/Smooth gauge toggle, status-colored ambient & neon LED glow,
thin inner 7d arc, 5h+7d details for every subscription (incl. dual Claude & dual GPT),
24h sparklines, 7-day reset timeline with 5h/7d filter, mobile horizontal LED bar view (<=640px),
Claude & Codex session tabs, and clickable session detail modal.
"""

LEITSTAND_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, maximum-scale=1, user-scalable=no, viewport-fit=cover">
<meta name="apple-mobile-web-app-capable" content="yes">
<meta name="mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-status-bar-style" content="black-translucent">
<meta name="apple-mobile-web-app-title" content="AI Limits">
<meta name="theme-color" content="#080705">
<link rel="manifest" href="/manifest.json">
<link rel="apple-touch-icon" href="/apple-touch-icon.png">
<title>AI LIMITS // LEITSTAND</title>
<style>
  :root {
    --bg: #080705;
    --panel: #120f0b;
    --panel-2: #18140e;
    --border: #2e2519;
    --text: #f3ead9;
    --warm: #b59766;
    --dim: #735f40;
    --green: #30bc76;
    --amber: #e09c38;
    --red: #d94e3b;
  }
  * { box-sizing: border-box; margin: 0; padding: 0; }
  [hidden] { display: none !important; }
  .language-control { display:flex; gap:.45rem; align-items:center; font-size:clamp(.72rem, 0.85vw, 0.95rem); }
  #languagePicker { max-width: 10rem; background:var(--panel); color:var(--text); border:1px solid var(--border); border-radius:4px; padding:2px 6px; font:inherit; }
  html[dir=rtl] .main-split { direction:rtl; }
  .gauge-center, .clock, .cd { direction:ltr; }
  html { width: 100%; height: 100%; background-color: #080705; scrollbar-width: none; -ms-overflow-style: none; }
  html::-webkit-scrollbar, body::-webkit-scrollbar, .shell::-webkit-scrollbar { display: none; width: 0; height: 0; }
  body {
    position: fixed; inset: 0; width: 100%; height: 100%;
    background-color: #080705;
    background-image: radial-gradient(circle at 50% 0%, #17120c 0%, var(--bg) 70%);
    color: var(--text);
    font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, "DejaVu Sans Mono", monospace;
    overflow: hidden;
    scrollbar-width: none; -ms-overflow-style: none;
  }
  .shell {
    display: grid;
    grid-template-rows: 6.0% 1fr 15.2% 3.2%;
    height: 100%;
    padding: max(1.0vh, env(safe-area-inset-top)) max(1.5vw, env(safe-area-inset-right)) max(1.0vh, env(safe-area-inset-bottom)) max(1.5vw, env(safe-area-inset-left));
    gap: 1.1vh;
    scrollbar-width: none; -ms-overflow-style: none;
    user-select: none; -webkit-user-select: none;
    touch-action: pan-y;
  }
  @media (max-aspect-ratio: 11/10) {
    .shell { grid-template-rows: auto 1fr auto auto; overflow-y: auto; }
    .gauge-row:not([data-single]) { grid-template-columns: repeat(2, 1fr); }
    .pct-main { font-size: 5vw !important; }
    .card-title { font-size: 2.3vw !important; }
    .timeline-panel { min-height: 145px; }
  }

  /* Top Leitstand Bar */
  .topbar {
    display: flex; align-items: center; justify-content: space-between; gap: 0.8vw;
    background: var(--panel); border: 1px solid var(--border);
    border-radius: 0.8vw; padding: 0 1.4vw;
  }
  .brand { display: flex; align-items: center; gap: 0.9vw; font-size: 1.4vw; font-weight: 800; letter-spacing: 0.08em; }
  .pulse-dot {
    width: 0.75vw; height: 0.75vw; border-radius: 50%;
    background: var(--green); box-shadow: 0 0 12px var(--green);
    animation: pulse 2s infinite;
  }
  .pulse-dot.demo { background: var(--amber); box-shadow: 0 0 12px var(--amber); }
  @keyframes pulse { 0%,100% { opacity: 1; transform: scale(1); } 50% { opacity: 0.45; transform: scale(0.85); } }
  .pill {
    font-size: 0.82vw; padding: 0.25vh 0.6vw; border-radius: 0.35vw;
    border: 1px solid var(--green); color: var(--green); background: #0f2017; font-weight: 700;
  }
  .pill.demo { border-color: var(--amber); color: var(--amber); background: #22190c; }
  #alertBadge { display: none !important; }

  .telemetry { display: flex; align-items: center; gap: 1.6vw; font-size: 1.0vw; color: var(--warm); }
  .telemetry span strong { color: var(--text); }
  .top-right { display: flex; align-items: center; gap: 1.0vw; }
  .style-btn {
    font-family: inherit; font-size: 0.76vw; font-weight: 700; letter-spacing: 0.05em;
    color: var(--warm); background: #16120c; border: 1px solid var(--border);
    border-radius: 0.35vw; padding: 0.3vh 0.6vw; cursor: pointer;
    transition: border-color 0.2s, color 0.2s, background 0.2s;
  }
  .style-btn:hover { border-color: var(--amber); color: var(--text); background: #201a11; }
  .clock { font-size: 1.55vw; font-weight: 800; color: var(--text); letter-spacing: 0.06em; }

  /* Main 2-column split */
  .main-split {
    display: grid; grid-template-columns: 1fr 25.5vw; gap: 1.2vw; min-height: 0;
  }
  .main-split.no-sessions { grid-template-columns: 1fr; }
  .grid-wrap {
    display: flex; flex-direction: column; gap: 1.2vh; height: 100%; min-height: 0;
    scrollbar-width: none; -ms-overflow-style: none;
  }
  .grid-wrap::-webkit-scrollbar { display: none; width: 0; height: 0; }
  .grid-wrap.scrollable { overflow-y: auto; -webkit-overflow-scrolling: touch; }
  .grid-wrap.scrollable .gauge-row { flex: 0 0 auto; min-height: max(210px, 47%); }
  .gauge-row {
    display: grid; grid-template-columns: repeat(var(--columns, 1), minmax(0, 1fr));
    gap: 0.9vw; flex: 1; min-height: 0;
  }
  .empty-dashboard { align-self: center; justify-self: center; color: var(--warm); }

  /* Agent View Sidebar */
  .agent-panel {
    background: linear-gradient(180deg, #16120c 0%, var(--panel) 100%);
    border: 1px solid #4a3a22; border-radius: 1vw; padding: 1.1vh 0.95vw;
    display: flex; flex-direction: column; justify-content: space-between;
    min-height: 0; overflow: hidden;
    box-shadow: inset 0 0 2vw rgba(224, 156, 56, 0.06);
  }
  .agent-head {
    display: flex; align-items: center; justify-content: space-between; gap: 0.5vw;
    border-bottom: 1px solid var(--border); padding-bottom: 0.85vh; margin-bottom: 0.75vh;
  }
  .agent-tabs { display: flex; align-items: center; gap: 0.45vw; min-width: 0; }
  .agent-tab {
    display: inline-flex; align-items: center; gap: 0.42vw;
    background: #100d09; border: 1px solid #2b2216; border-radius: 0.45vw;
    padding: 0.42vh 0.65vw; cursor: pointer;
    color: var(--warm); font-family: inherit; font-size: 0.86vw; font-weight: 800;
    transition: border-color 0.2s, background 0.2s, color 0.2s;
  }
  .agent-tab img { width: 1.15vw; height: 1.15vw; object-fit: contain; display: block; flex-shrink: 0; }
  .agent-tab .tab-cnt {
    font-size: 0.72vw; padding: 0.08vh 0.35vw; border-radius: 0.25vw;
    background: #1c160e; color: var(--amber); border: 1px solid #3c2f1c;
  }
  .agent-tab.active {
    background: #231b0f; border-color: #8f6c35; color: var(--text);
    box-shadow: 0 0 10px rgba(224, 156, 56, 0.14);
  }
  .agent-tab:hover:not(.active) { border-color: #5b4628; color: var(--text); }

  .agent-body {
    flex: 1; overflow-y: auto; overflow-x: hidden;
    display: flex; flex-direction: column; gap: 0.55vh;
    min-height: 0; padding-right: 0.25vw;
    scrollbar-width: thin; scrollbar-color: #4a3a22 #100d09;
  }
  .agent-body::-webkit-scrollbar { width: 6px; }
  .agent-body::-webkit-scrollbar-track { background: #100d09; border-radius: 3px; }
  .agent-body::-webkit-scrollbar-thumb { background: #4a3a22; border-radius: 3px; }
  .agent-body::-webkit-scrollbar-thumb:hover { background: #735a34; }

  .codex-split { display: flex; flex-direction: column; gap: 0.7vh; height: 100%; min-height: 0; }
  .codex-half {
    flex: 1; min-height: 0; display: flex; flex-direction: column;
    background: #0e0b08; border: 1px solid #241d14; border-radius: 0.55vw; padding: 0.65vh 0.55vw;
  }
  .codex-half-hdr {
    display: flex; align-items: center; justify-content: space-between;
    font-size: 0.74vw; font-weight: 800; letter-spacing: 0.07em; color: var(--warm);
    border-bottom: 1px solid #221b12; padding-bottom: 0.4vh; margin-bottom: 0.5vh;
  }
  .codex-half-body {
    flex: 1; overflow-y: auto; overflow-x: hidden; padding-right: 0.2vw;
    scrollbar-width: thin; scrollbar-color: #4a3a22 #0e0b08;
  }

  .sec-hdr { font-size: 0.76vw; font-weight: 800; letter-spacing: 0.06em; margin: 0.25vh 0 0.3vh; }
  .sec-hdr.warn { color: var(--amber); }
  .sec-hdr.run { color: var(--green); }
  .sec-hdr.done { color: var(--dim); }

  .sess-row {
    display: flex; flex-direction: column; align-items: stretch !important; gap: 0.35vh;
    width: 100%; box-sizing: border-box;
    background: #100d09; border: 1px solid #261f15; border-radius: 0.55vw;
    padding: 0.9vh 0.8vw; margin-bottom: 0.45vh;
    cursor: pointer; transition: border-color 0.2s, background 0.2s;
  }
  .sess-row:hover { border-color: #6b522c; background: #18130d; }
  .sess-row.live { border-color: #264d36; background: #0e1812; }
  .sess-row.live:hover { border-color: #3a7553; background: #122017; }
  .sess-row.input { border-color: #6b4c1b; background: #1e160b; }
  .sess-row.input:hover { border-color: #a67629; background: #261c0e; }

  .sess-top {
    display: flex; align-items: center; justify-content: space-between; gap: 0.5vw;
    width: 100%; min-width: 0;
  }
  .sess-title {
    flex: 1; min-width: 0; text-align: left;
    font-size: 0.96vw; font-weight: 700; color: var(--text);
    white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
  }
  .sess-meta {
    display: flex; align-items: center; gap: 0.45vw; flex-wrap: nowrap;
    width: 100%; min-width: 0; overflow: hidden;
    font-size: 0.78vw; color: var(--warm);
  }
  .sess-meta-txt { min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .ctx-pill {
    flex-shrink: 0; font-size: 0.72vw; font-weight: 800;
    padding: 0.12vh 0.38vw; border-radius: 0.25vw;
    border: 1px solid #264d36; color: #7cd4a3; background: #0f2117;
  }
  .ctx-pill.warn { border-color: #7c561d; color: var(--amber); background: #251a0a; }
  .ctx-pill.crit { border-color: #8c3024; color: #ff7a68; background: #2c120e; animation: pulse 1.3s infinite; }

  .sess-badge {
    flex-shrink: 0; font-size: 0.72vw; font-weight: 800; padding: 0.28vh 0.48vw; border-radius: 0.32vw;
    white-space: nowrap; display: inline-flex; align-items: center; gap: 0.32vw;
  }
  .sess-badge.run { color: var(--green); background: #102619; border: 1px solid #235237; }
  .sess-badge.input { color: var(--amber); background: #261b0b; border: 1px solid #6b4c1b; }
  .sess-badge.done { color: #7fa88e; background: #121c16; border: 1px solid #23382b; }
  .blink-dot {
    width: 0.5vw; height: 0.5vw; border-radius: 50%; background: var(--green);
    box-shadow: 0 0 8px var(--green); animation: pulse 1.1s infinite;
  }
  .blink-dot.amber { background: var(--amber); box-shadow: 0 0 8px var(--amber); }

  /* Per-session vibrant colors, 3D animated mascots, 3-line cards & PRV/BRF account bar */
  .sess-row.live {
    border-color: var(--sess-border, #264d36);
    border-left: 3px solid var(--sess-col, #30bc76);
    background: linear-gradient(95deg, var(--sess-bg, rgba(48,188,118,0.12)) 0%, #100d09 78%);
    box-shadow: inset 0 1px 0 rgba(255,255,255,0.03), 0 3px 12px var(--sess-glow, rgba(0,0,0,0.25));
  }
  .sess-row.live:hover {
    border-color: var(--sess-col, #3a7553);
    background: linear-gradient(95deg, var(--sess-bg-hi, rgba(48,188,118,0.20)) 0%, #16110b 78%);
  }
  .sess-row.input {
    border-left: 3px solid var(--amber);
    box-shadow: 0 3px 14px rgba(245, 158, 11, 0.22);
  }
  .sess-row.done-colored {
    border-left: 2px solid var(--sess-border, #2a241a);
  }
  .sess-row.has-mascot {
    flex-direction: row; align-items: center !important; gap: 0.65vw;
  }
  .sess-content {
    flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 0.32vh;
  }
  .sess-pills {
    display: flex; align-items: center; gap: 0.35vw; flex-wrap: nowrap; min-width: 0;
  }
  .mascot-wrap {
    position: relative; width: 2.55vw; height: 2.55vw; flex-shrink: 0;
    display: inline-flex; align-items: center; justify-content: center; overflow: visible;
  }
  .mascot-img {
    width: 100%; height: 100%; object-fit: contain; display: block;
    filter: drop-shadow(0 3px 5px rgba(0,0,0,0.72)) drop-shadow(0 0 7px var(--sess-glow, rgba(255,255,255,0.15)));
    transform-origin: 50% 80%;
  }
  .mascot-wrap.sleep .mascot-img {
    animation: mascotBreathe 3.2s ease-in-out infinite; opacity: 0.94;
  }
  .mascot-wrap.work .mascot-img {
    animation: mascotDance 0.92s ease-in-out infinite;
    filter: drop-shadow(0 4px 6px rgba(0,0,0,0.75)) drop-shadow(0 0 11px var(--sess-col, #30bc76));
  }
  .mascot-wrap.alert .mascot-img {
    animation: mascotDance 0.65s ease-in-out infinite;
    filter: drop-shadow(0 3px 6px rgba(0,0,0,0.75)) drop-shadow(0 0 11px rgba(245,158,11,0.85));
  }
  .mascot-wrap.hot .mascot-img {
    animation: mascotHot 0.42s ease-in-out infinite;
    filter: drop-shadow(0 3px 6px rgba(0,0,0,0.8)) drop-shadow(0 0 14px rgba(255,75,35,0.92));
  }
  @keyframes mascotBreathe {
    0%, 100% { transform: translateY(0) scale(1, 1) rotate(-2deg); }
    50% { transform: translateY(1.5px) scale(1.05, 0.94) rotate(1.5deg); }
  }
  @keyframes mascotDance {
    0%, 100% { transform: translateY(0) rotate(-6deg) scale(1, 1); }
    25% { transform: translateY(-4px) rotate(6deg) scale(1.06, 0.95); }
    50% { transform: translateY(0.5px) rotate(5deg) scale(0.95, 1.05); }
    75% { transform: translateY(-4px) rotate(-6deg) scale(1.06, 0.95); }
  }
  @keyframes mascotHot {
    0%, 100% { transform: translate(0, 0) rotate(-3deg) scale(1.03); }
    25% { transform: translate(-1.5px, -2px) rotate(3deg) scale(1.07); }
    50% { transform: translate(1.5px, -1px) rotate(-2deg) scale(1.04); }
    75% { transform: translate(-1px, -2.5px) rotate(2.5deg) scale(1.08); }
  }
  .mascot-zzz {
    position: absolute; right: -0.18vw; top: -0.25vh; pointer-events: none;
    font-weight: 900; font-style: italic; line-height: 1;
    color: var(--sess-col, #93c5fd);
    text-shadow: 0 0 6px rgba(0,0,0,0.9), 0 0 8px var(--sess-col, #93c5fd);
    opacity: 0; animation: floatZzz 2.7s ease-in-out infinite;
  }
  .mascot-zzz.z1 { font-size: 0.56vw; animation-delay: 0s; right: 0.05vw; top: 0.05vh; }
  .mascot-zzz.z2 { font-size: 0.70vw; animation-delay: 0.9s; right: -0.12vw; top: -0.22vh; }
  .mascot-zzz.z3 { font-size: 0.82vw; animation-delay: 1.8s; right: -0.28vw; top: -0.45vh; }
  @keyframes floatZzz {
    0% { opacity: 0; transform: translate(0, 3px) scale(0.65); }
    25% { opacity: 0.95; }
    80% { opacity: 0.65; }
    100% { opacity: 0; transform: translate(6px, -11px) scale(1.12); }
  }
  .mascot-spark {
    position: absolute; width: 0.28vw; height: 0.28vw; border-radius: 50%;
    background: var(--sess-col, #34d399); box-shadow: 0 0 7px var(--sess-col, #34d399);
    pointer-events: none; opacity: 0; animation: sparkPop 1.15s ease-in-out infinite;
  }
  .mascot-spark.ember { background: #ff5722; box-shadow: 0 0 8px #ff5722, 0 0 12px #fbbf24; }
  .mascot-spark.s1 { top: -0.15vh; left: -0.1vw; animation-delay: 0s; }
  .mascot-spark.s2 { top: -0.2vh; right: -0.1vw; animation-delay: 0.38s; }
  .mascot-spark.s3 { bottom: 0.1vh; right: -0.15vw; animation-delay: 0.76s; }
  @keyframes sparkPop {
    0%, 100% { opacity: 0; transform: scale(0.3) translateY(2px); }
    45% { opacity: 1; transform: scale(1.25) translateY(-3px); }
  }
  .acc-bar {
    display: flex; align-items: center; gap: 0.35vw;
    margin-bottom: 0.55vh; padding: 0.28vh;
    background: #0d0a07; border: 1px solid #2b2216; border-radius: 0.45vw;
  }
  .acc-btn {
    flex: 1; display: inline-flex; align-items: center; justify-content: center; gap: 0.28vw;
    background: transparent; border: 1px solid transparent; border-radius: 0.32vw;
    padding: 0.3vh 0.35vw; cursor: pointer;
    color: var(--warm); font-family: inherit; font-size: 0.72vw; font-weight: 800;
    letter-spacing: 0.04em; transition: all 0.18s;
  }
  .acc-btn:hover:not(.active) { color: var(--text); background: #18130d; }
  .acc-btn.active {
    background: #231b0f; border-color: #7c5c2b; color: var(--text);
    box-shadow: 0 0 8px rgba(224,156,56,0.14);
  }
  .acc-dot { width: 0.42vw; height: 0.42vw; border-radius: 50%; flex-shrink: 0; }
  .acc-dot.prv { background: #f59e0b; box-shadow: 0 0 6px rgba(245,158,11,0.7); }
  .acc-dot.brf { background: #38bdf8; box-shadow: 0 0 6px rgba(56,189,248,0.7); }
  .acc-cnt {
    font-size: 0.66vw; padding: 0.04vh 0.26vw; border-radius: 0.2vw;
    background: rgba(255,255,255,0.06); color: var(--warm);
  }
  .acc-pill {
    flex-shrink: 0; font-size: 0.64vw; font-weight: 900; letter-spacing: 0.05em;
    padding: 0.1vh 0.32vw; border-radius: 0.22vw; text-transform: uppercase;
  }
  .acc-pill.prv { color: #fbbf24; background: rgba(245,158,11,0.14); border: 1px solid rgba(245,158,11,0.38); }
  .acc-pill.brf { color: #38bdf8; background: rgba(56,189,248,0.14); border: 1px solid rgba(56,189,248,0.40); }
  @media (max-width: 900px), (max-aspect-ratio: 11/10) {
    .mascot-wrap { width: 38px; height: 38px; }
    .mascot-zzz.z1 { font-size: 9px; }
    .mascot-zzz.z2 { font-size: 11px; }
    .mascot-zzz.z3 { font-size: 13px; }
    .mascot-spark { width: 5px; height: 5px; }
    .acc-btn { font-size: 11px; padding: 4px 6px; }
    .acc-cnt { font-size: 10px; padding: 1px 4px; }
    .acc-pill { font-size: 10px; padding: 1px 5px; }
    .acc-dot { width: 7px; height: 7px; }
  }
  .agent-foot {
    border-top: 1px solid var(--border); padding-top: 0.65vh; margin-top: 0.5vh;
    display: flex; justify-content: space-between; font-size: 0.76vw; color: var(--warm);
  }
  @media (max-aspect-ratio: 11/10) {
    .main-split { grid-template-columns: 1fr; }
    .agent-panel { max-height: 36dvh; }
    .sess-title { font-size: 1.9vw; }
    .sess-meta, .sess-badge, .sec-hdr, .agent-foot { font-size: 1.4vw; }
  }

  /* Provider Cards with status-colored ambient & neon glow */
  .card {
    background:
      radial-gradient(ellipse 85% 42% at 50% 0%, var(--glow-top, rgba(48,188,118,0.14)) 0%, transparent 74%),
      radial-gradient(circle at 50% 54%, var(--glow-mid, rgba(48,188,118,0.08)) 0%, transparent 56%),
      linear-gradient(180deg, var(--panel-2) 0%, var(--panel) 100%);
    border: 1px solid var(--card-border, var(--border));
    border-radius: 1vw;
    padding: 1.25vh 1.05vw 1.05vh;
    display: flex; flex-direction: column; justify-content: space-between;
    position: relative; overflow: hidden; min-height: 0;
    box-shadow: inset 0 1px 0 var(--glow-edge, rgba(255,255,255,0.04)), 0 6px 22px rgba(0,0,0,0.35);
    transition: border-color 0.3s, box-shadow 0.3s;
  }
  .card.st-ok {
    --glow-top: rgba(48, 188, 118, 0.18);
    --glow-mid: rgba(48, 188, 118, 0.08);
    --glow-edge: rgba(48, 188, 118, 0.25);
    --card-border: rgba(48, 188, 118, 0.26);
    --accent-col: #30bc76;
    --accent-shadow: rgba(48, 188, 118, 0.55);
  }
  .card.st-warn {
    --glow-top: rgba(224, 156, 56, 0.20);
    --glow-mid: rgba(224, 156, 56, 0.09);
    --glow-edge: rgba(224, 156, 56, 0.28);
    --card-border: rgba(224, 156, 56, 0.34);
    --accent-col: #e09c38;
    --accent-shadow: rgba(224, 156, 56, 0.55);
  }
  .card.st-crit, .card.alert {
    --glow-top: rgba(217, 78, 59, 0.24);
    --glow-mid: rgba(217, 78, 59, 0.11);
    --glow-edge: rgba(217, 78, 59, 0.35);
    --card-border: rgba(217, 78, 59, 0.52);
    --accent-col: #d94e3b;
    --accent-shadow: rgba(217, 78, 59, 0.65);
    box-shadow: inset 0 0 2.6vw rgba(217, 78, 59, 0.16), 0 6px 24px rgba(0,0,0,0.4);
  }
  .card-accent {
    position: absolute; top: 0; left: 0; right: 0; height: 2.5px;
    background: var(--accent-col, var(--warm)) !important;
    box-shadow: 0 0 14px 2px var(--accent-shadow, rgba(224,156,56,0.4));
  }
  .card-head { display: flex; align-items: center; justify-content: space-between; gap: 0.45vw; flex-wrap: nowrap; }
  .card-title {
    display: flex; align-items: center; gap: 0.5vw; min-width: 0;
    font-size: 1.12vw; font-weight: 800; letter-spacing: 0.02em;
    white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
  }
  .icon-box {
    position: relative; width: 2.0vw; height: 2.0vw; border-radius: 0.45vw; flex-shrink: 0;
    background: #0c0a08; border: 1px solid var(--border);
    display: flex; align-items: center; justify-content: center;
  }
  .icon-err-dot {
    position: absolute; bottom: -3px; right: -3px; width: 10px; height: 10px; border-radius: 50%;
    background: #ff4b3a; border: 1.5px solid #0c0a08; box-shadow: 0 0 8px #ff4b3a;
    animation: pulse 1.1s infinite;
  }
  .pace-tag {
    flex-shrink: 0; white-space: nowrap;
    font-size: 0.74vw; padding: 0.22vh 0.45vw; border-radius: 0.32vw;
    border: 1px solid var(--border); color: var(--warm); background: #14100b; font-weight: 700;
  }
  .pace-tag.fast { border-color: var(--red); color: var(--red); background: #21100d; }
  .pace-tag.steady { border-color: var(--amber); color: var(--amber); background: #1f170c; }

  .gauge-wrap { position: relative; display: flex; align-items: center; justify-content: center; flex: 1; min-height: 0; }
  .gauge-wrap svg { width: 100%; height: 100%; max-height: 20.5vh; overflow: visible; }
  .gauge-center { position: absolute; text-align: center; top: 55%; left: 50%; transform: translate(-50%, -50%); }
  .pct-main {
    font-size: 2.75vw; font-weight: 900; line-height: 1;
    text-shadow: 0 0 22px var(--accent-shadow, rgba(255,255,255,0.25));
  }
  .pct-main .pct-sym { font-size: 0.56em; font-weight: 800; opacity: 0.9; margin-left: 1px; }
  .pct-sub { font-size: 0.88vw; color: var(--warm); margin-top: 0.35vh; white-space: nowrap; }

  .eta-line {
    text-align: center; font-size: 0.74vw; color: #a78e65;
    min-height: 1.4vh; line-height: 1.4vh; margin-bottom: 0.25vh;
    white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
  }
  .eta-line.warn { color: var(--amber); }
  .eta-line.crit { color: var(--red); font-weight: 700; }
  .spark-wrap { width: 100%; height: 1.9vh; margin-bottom: 0.4vh; display: flex; align-items: flex-end; }
  .spark-wrap svg { width: 100%; height: 100%; display: block; overflow: visible; }

  .card-foot {
    display: flex; align-items: center; justify-content: space-between; gap: 0.4vw;
    border-top: 1px solid #241d14; padding-top: 0.75vh;
    font-size: 0.84vw; color: #c9b084; white-space: nowrap;
  }
  .rst-lbl { color: #c9b084; overflow: hidden; text-overflow: ellipsis; }
  .cd { font-weight: 800; color: var(--text); flex-shrink: 0; }

  /* 7-Day Reset Timeline */
  .timeline-panel {
    background: linear-gradient(180deg, #13100b 0%, #0d0b08 100%);
    border: 1px solid var(--border); border-radius: 0.9vw;
    padding: 0.85vh 1.25vw 0.7vh;
    display: flex; flex-direction: column; min-height: 0; overflow: hidden;
  }
  .tl-head {
    display: flex; align-items: center; justify-content: space-between; gap: 0.8vw;
    font-size: 0.78vw; font-weight: 800; letter-spacing: 0.08em;
    color: var(--warm); margin-bottom: 0.45vh; flex-shrink: 0;
  }
  .tl-head-left { display: flex; align-items: center; gap: 0.7vw; }
  .tl-filter-btn {
    font-family: inherit; font-size: 0.66vw; font-weight: 800; letter-spacing: 0.05em;
    color: var(--warm); background: #18130c; border: 1px solid #3c2f1d;
    border-radius: 0.28vw; padding: 0.16vh 0.45vw; cursor: pointer;
    transition: border-color 0.2s, color 0.2s;
  }
  .tl-filter-btn:hover { border-color: var(--amber); color: var(--text); }
  .tl-next { font-weight: 700; letter-spacing: 0.03em; color: var(--dim); }
  .tl-next strong { font-weight: 800; }
  .tl-win {
    display: inline-block; font-size: 0.60vw; font-weight: 800;
    padding: 0.05vh 0.26vw; margin-left: 0.25vw; border-radius: 0.2vw;
    border: 1px solid #3c2f1d; color: var(--warm); background: #17120b; vertical-align: middle;
  }
  .tl-win.w5 { border-color: #28563c; color: #7cd4a3; background: #0f2017; }
  .tl-win.w7 { border-color: #6b4c1b; color: #e8b566; background: #21180b; }
  .tl-stage { position: relative; flex: 1; min-height: 0; width: 100%; }
  .tl-axis { position: absolute; left: 0; right: 0; top: 50%; height: 1px; background: #2e2519; transform: translateY(-50%); }
  .tl-now {
    position: absolute; left: 0; top: 50%; transform: translateY(-50%);
    width: 3px; height: 1.9vh; border-radius: 2px;
    background: var(--green); box-shadow: 0 0 10px var(--green); z-index: 4;
  }
  .tl-day-line { position: absolute; top: 8%; bottom: 8%; width: 1px; border-left: 1px dashed rgba(115, 95, 64, 0.22); pointer-events: none; }
  .tl-day-lbl { position: absolute; top: calc(50% - 1.55vh); transform: translateX(4px); font-size: 0.68vw; color: #6e5b3f; font-weight: 700; white-space: nowrap; pointer-events: none; }
  .tl-pin { position: absolute; top: 50%; transform: translate(-50%, -50%); z-index: 5; }
  .tl-dot { width: 0.62vw; height: 0.62vw; border-radius: 50%; position: relative; z-index: 6; }
  .tl-links { position: absolute; inset: 0; width: 100%; height: 100%; pointer-events: none; z-index: 4; overflow: visible; }
  .tl-card { position: absolute; display: flex; align-items: center; gap: 0.42vw; white-space: nowrap; pointer-events: none; z-index: 6; }
  .tl-card.up { bottom: calc(50% + 1.55vh); }
  .tl-card.down { top: calc(50% + 1.55vh); }
  .tl-icon {
    width: 1.45vw; height: 1.45vw; border-radius: 0.32vw; flex-shrink: 0;
    background: #0c0a08; border: 1px solid #352a1b; display: flex; align-items: center; justify-content: center;
  }
  .tl-icon img { width: 76%; height: 76%; object-fit: contain; display: block; }
  .tl-txt { display: flex; flex-direction: column; line-height: 1.15; }
  .tl-line1 { font-size: 0.78vw; font-weight: 800; color: var(--text); }
  .tl-line1 .tl-time { margin-left: 0.3vw; font-weight: 800; }
  .tl-line2 { font-size: 0.68vw; color: var(--warm); }

  /* Footer */
  .footer { display: flex; align-items: center; justify-content: space-between; font-size: 0.85vw; color: var(--dim); padding: 0 0.5vw; }
  a { color: var(--warm); text-decoration: none; }

  /* Horizontal LED Bar & Mobile Timeline Styles (shared by <=640px auto mode & explicit data-layout="mobile") */
  .mobile-bars { display: none; }
  .tl-mobile-list { display: none; }
  .m-row {
    display: grid; grid-template-columns: 108px 1fr 56px; align-items: center; gap: 8px;
    background: linear-gradient(180deg, var(--panel-2) 0%, var(--panel) 100%);
    border: 1px solid var(--border); border-left: 3px solid var(--border);
    border-radius: 8px; padding: 7px 9px;
  }
  .m-row.alert { border-color: var(--red); box-shadow: inset 0 0 14px rgba(217, 78, 59, 0.14); }
  .m-left { display: flex; align-items: center; gap: 7px; min-width: 0; }
  .m-icon {
    position: relative; width: 22px; height: 22px; border-radius: 5px; flex-shrink: 0;
    background: #0c0a08; border: 1px solid var(--border);
    display: flex; align-items: center; justify-content: center;
  }
  .m-icon img { width: 76%; height: 76%; object-fit: contain; display: block; }
  .m-name-wrap { min-width: 0; display: flex; flex-direction: column; }
  .m-name { font-size: 12px; font-weight: 800; color: var(--text); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; line-height: 1.15; }
  .m-sub { font-size: 9.5px; color: var(--warm); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; line-height: 1.2; }
  .m-mid { display: flex; flex-direction: column; gap: 4px; min-width: 0; }
  .m-segs { display: grid; grid-template-columns: repeat(20, 1fr); gap: 2px; height: 10px; }
  .m-seg { border-radius: 1px; }
  .m-subbar-wrap { display: flex; align-items: center; gap: 6px; margin-top: 1px; }
  .m-subbar-bg { flex: 1; height: 3px; background: #221c13; border-radius: 2px; overflow: hidden; }
  .m-subbar-fill { height: 100%; border-radius: 2px; }
  .m-subbar-lbl { font-size: 9px; color: var(--warm); white-space: nowrap; }
  .m-bar-meta { display: flex; justify-content: space-between; font-size: 9.5px; color: #b59c72; }
  .m-right { text-align: right; display: flex; flex-direction: column; align-items: flex-end; }
  .m-pct { font-size: 15px; font-weight: 900; line-height: 1.05; }
  .m-cd { font-size: 10px; font-weight: 700; color: var(--text); margin-top: 2px; }
  .tlm-chip {
    display: flex; align-items: center; gap: 7px;
    background: #100d09; border: 1px solid #282015; border-radius: 7px; padding: 6px 7px; min-width: 0;
  }
  .tlm-icon {
    width: 20px; height: 20px; border-radius: 4px; flex-shrink: 0;
    background: #0c0a08; border: 1px solid #352a1b; display: flex; align-items: center; justify-content: center;
  }
  .tlm-icon img { width: 76%; height: 76%; object-fit: contain; display: block; }
  .tlm-info { min-width: 0; flex: 1; }
  .tlm-l1 { font-size: 11px; font-weight: 800; color: var(--text); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .tlm-l2 { font-size: 10px; color: var(--warm); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .tlm-win { font-size: 9px; font-weight: 800; padding: 0 3px; border-radius: 3px; margin-left: 3px; }
  .tlm-win.w5 { background: #0f2017; color: #7cd4a3; border: 1px solid #28563c; }
  .tlm-win.w7 { background: #21180b; color: #e8b566; border: 1px solid #6b4c1b; }

  @media (max-width: 700px) { .telemetry { display: none !important; } }

  /* Per-device screen rotation (0 / 90 / 180 / 270) & display layout (desktop / compact / mobile LED bars) */
  body[data-rot="180"] .shell { transform: rotate(180deg); transform-origin: center center; }
  body[data-rot="90"] .shell {
    position: fixed; top: 50%; left: 50%;
    width: 100dvh; height: 100vw;
    transform: translate(-50%, -50%) rotate(90deg);
  }
  body[data-rot="270"] .shell {
    position: fixed; top: 50%; left: 50%;
    width: 100dvh; height: 100vw;
    transform: translate(-50%, -50%) rotate(270deg);
  }

  /* Explicit Tacho modes: strictly Tachos only (never horizontal bars) */
  body[data-layout="desktop"] .grid-wrap,
  body[data-layout="compact"] .grid-wrap { display: flex !important; }
  body[data-layout="desktop"] .mobile-bars,
  body[data-layout="compact"] .mobile-bars { display: none !important; }
  body[data-layout="compact"] .timeline-panel { display: none !important; }
  body[data-layout="compact"] .shell { grid-template-rows: auto 1fr auto; gap: 0.7vh; padding: 0.8vh 0.9vw; }
  body[data-layout="compact"] .telemetry { display: none !important; }

  /* Explicit Horizontal LED Bars mode: strictly horizontal bars only (never Tachos) */
  body[data-layout="mobile"] .grid-wrap { display: none !important; }
  body[data-layout="mobile"] #tachoToggle,
  body[data-layout="mobile"] .telemetry { display: none !important; }
  body[data-layout="mobile"] .shell {
    display: flex !important; flex-direction: column; gap: 8px;
    padding: 8px 10px; overflow-y: auto; -webkit-overflow-scrolling: touch;
  }
  body[data-layout="mobile"] .topbar { border-radius: 10px; padding: 6px 10px; gap: 8px; flex-shrink: 0; }
  body[data-layout="mobile"] .brand { font-size: 13px; gap: 7px; letter-spacing: 0.05em; }
  body[data-layout="mobile"] .pulse-dot { width: 8px; height: 8px; }
  body[data-layout="mobile"] .pill { font-size: 10px; padding: 2px 6px; border-radius: 4px; }
  body[data-layout="mobile"] .clock { font-size: 13px; }
  body[data-layout="mobile"] .main-split { display: flex !important; flex-direction: column; gap: 8px; flex-shrink: 0; }
  body[data-layout="mobile"] .mobile-bars { display: flex !important; flex-direction: column; gap: 5px; }
  @media (min-width: 641px) {
    body[data-layout="mobile"] .mobile-bars {
      display: grid !important; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 6px;
    }
  }
  body[data-layout="mobile"] .timeline-panel { border-radius: 10px; padding: 8px 10px; min-height: auto !important; flex-shrink: 0; }
  body[data-layout="mobile"] .tl-head { font-size: 11px; margin-bottom: 6px; flex-wrap: wrap; }
  body[data-layout="mobile"] .tl-filter-btn { font-size: 10px; padding: 2px 7px; border-radius: 4px; }
  body[data-layout="mobile"] .tl-stage { display: none !important; }
  body[data-layout="mobile"] .tl-mobile-list { display: grid !important; grid-template-columns: repeat(2, 1fr); gap: 6px; }
  body[data-layout="mobile"] .agent-panel { border-radius: 10px; padding: 9px; max-height: none !important; flex-shrink: 0; }
  body[data-layout="mobile"] .agent-head { padding-bottom: 6px; margin-bottom: 6px; }
  body[data-layout="mobile"] .agent-tab { font-size: 11px; padding: 4px 8px; border-radius: 6px; gap: 5px; }
  body[data-layout="mobile"] .agent-tab img { width: 14px; height: 14px; }
  body[data-layout="mobile"] .agent-tab .tab-cnt { font-size: 10px; padding: 1px 5px; border-radius: 4px; }
  body[data-layout="mobile"] .agent-body { max-height: 260px; gap: 5px; }
  body[data-layout="mobile"] .sec-hdr { font-size: 10px; }
  body[data-layout="mobile"] .sess-row { padding: 7px 8px; border-radius: 7px; margin-bottom: 4px; gap: 4px; }
  body[data-layout="mobile"] .sess-title { font-size: 12px; }
  body[data-layout="mobile"] .sess-meta { font-size: 10px; gap: 6px; }
  body[data-layout="mobile"] .sess-badge { font-size: 10px; padding: 2px 6px; border-radius: 4px; gap: 4px; }
  body[data-layout="mobile"] .ctx-pill { font-size: 10px; padding: 1px 5px; border-radius: 4px; }
  body[data-layout="mobile"] .blink-dot { width: 7px; height: 7px; }
  body[data-layout="mobile"] .agent-foot { font-size: 10.5px; padding-top: 6px; margin-top: 5px; }
  body[data-layout="mobile"] .footer { font-size: 11px; padding: 2px 4px; flex-wrap: wrap; gap: 8px; flex-shrink: 0; }

  @media (max-width: 640px) {
    html, body {
      position: static !important; height: auto !important; min-height: 100%;
      overflow-y: auto !important; overflow-x: hidden !important; -webkit-overflow-scrolling: touch;
    }
    .shell {
      display: flex !important; flex-direction: column; height: auto !important; gap: 10px;
      padding: max(10px, env(safe-area-inset-top)) 10px max(16px, env(safe-area-inset-bottom)) 10px;
    }
    .topbar { border-radius: 10px; padding: 8px 12px; gap: 8px; }
    .brand { font-size: 14px; gap: 7px; letter-spacing: 0.05em; }
    .pulse-dot { width: 8px; height: 8px; }
    .pill { font-size: 10px; padding: 2px 6px; border-radius: 4px; }
    .telemetry, #tachoToggle, #notifToggle { display: none !important; }
    .clock { font-size: 14px; }

    .main-split { display: flex !important; flex-direction: column; gap: 10px; }
    .grid-wrap { display: none !important; }
    .mobile-bars { display: flex !important; flex-direction: column; gap: 5px; }

    .timeline-panel { border-radius: 10px; padding: 9px 10px; min-height: auto !important; }
    .tl-head { font-size: 11px; margin-bottom: 8px; flex-wrap: wrap; }
    .tl-filter-btn { font-size: 10px; padding: 2px 7px; border-radius: 4px; }
    .tl-stage { display: none !important; }
    .tl-mobile-list { display: grid !important; grid-template-columns: repeat(2, 1fr); gap: 6px; }

    .agent-panel { border-radius: 10px; padding: 10px; max-height: none !important; }
    .agent-head { padding-bottom: 8px; margin-bottom: 8px; }
    .agent-tab { font-size: 12px; padding: 5px 9px; border-radius: 6px; gap: 6px; }
    .agent-tab img { width: 15px; height: 15px; }
    .agent-tab .tab-cnt { font-size: 10px; padding: 1px 5px; border-radius: 4px; }
    .agent-body { max-height: 360px; gap: 6px; }
    .sec-hdr { font-size: 10px; }
    .sess-row { padding: 8px 9px; border-radius: 7px; margin-bottom: 5px; gap: 4px; }
    .sess-title { font-size: 12.5px; }
    .sess-meta { font-size: 10.5px; gap: 6px; }
    .sess-badge { font-size: 10px; padding: 3px 6px; border-radius: 4px; gap: 4px; }
    .ctx-pill { font-size: 10px; padding: 1px 5px; border-radius: 4px; }
    .blink-dot { width: 7px; height: 7px; }
    .agent-foot { font-size: 11px; padding-top: 7px; margin-top: 6px; }
    .codex-half-hdr { font-size: 10.5px; }
    .footer { font-size: 11px; padding: 2px 4px; flex-wrap: wrap; gap: 8px; }
  }

  /* Session Detail Modal */
  .modal-backdrop {
    position: fixed; inset: 0; z-index: 999;
    background: rgba(5, 4, 3, 0.78); backdrop-filter: blur(4px);
    display: none; align-items: center; justify-content: center;
  }
  .modal-backdrop.open { display: flex; }
  .modal-box {
    width: min(560px, 90vw);
    background: linear-gradient(180deg, #1a150f 0%, #110e0a 100%);
    border: 1px solid #5c4729; border-radius: 14px;
    padding: 20px 22px; color: var(--text);
    box-shadow: 0 24px 64px rgba(0,0,0,0.75);
  }
  .modal-hdr { display: flex; align-items: flex-start; justify-content: space-between; gap: 12px; border-bottom: 1px solid #2e2519; padding-bottom: 12px; margin-bottom: 14px; }
  .modal-title { font-size: 1.08rem; font-weight: 800; line-height: 1.3; word-break: break-word; }
  .modal-close { background: #1d1710; border: 1px solid #3c2f1d; color: var(--warm); border-radius: 6px; padding: 4px 10px; cursor: pointer; font: inherit; font-weight: 800; }
  .modal-close:hover { border-color: var(--amber); color: var(--text); }
  .modal-grid { display: grid; grid-template-columns: 120px 1fr; gap: 8px 12px; font-size: 0.86rem; margin-bottom: 16px; }
  .modal-k { color: var(--warm); }
  .modal-v { color: var(--text); word-break: break-all; }
  .ctx-bar-bg { width: 100%; height: 10px; background: #1d1812; border: 1px solid #33291b; border-radius: 5px; overflow: hidden; margin-top: 6px; }
  .ctx-bar-fill { height: 100%; transition: width 0.3s; }
  .modal-warn { background: #2b130f; border: 1px solid #8c3024; color: #ff8e7e; border-radius: 8px; padding: 9px 12px; font-size: 0.82rem; margin-bottom: 14px; }
  .modal-actions { display: flex; justify-content: flex-end; gap: 10px; }
  .modal-btn {
    display: inline-flex; align-items: center; gap: 6px;
    background: #271e11; border: 1px solid #8f6c35; color: var(--text);
    padding: 8px 14px; border-radius: 7px; font: inherit; font-size: 0.85rem; font-weight: 800;
    cursor: pointer; text-decoration: none;
  }
  .modal-btn:hover { background: #362916; border-color: var(--amber); }

  @keyframes spinSlow { from { transform: rotate(0deg); } to { transform: rotate(360deg); } }
  @keyframes pulseScale { 0%,100% { transform: scale(0.92); } 50% { transform: scale(1.06); } }
  .anim-spin { transform-origin: center; animation: spinSlow 14s linear infinite; }
  .anim-pulse { transform-origin: center; animation: pulseScale 3s ease-in-out infinite; }
</style>
</head>
<body>
<div class="shell">
  <header class="topbar">
    <div class="brand">
      <div id="topDot" class="pulse-dot"></div>
      <span>AI LIMITS</span>
      <span id="topBadge" class="pill">LIVE</span>
      <span id="alertBadge" class="pill alert" style="display:none" data-text="alert"></span>
    </div>
    <div class="telemetry">
      <span id="wrapTemp" style="display:none">TEMP <strong id="tTemp">--°C</strong></span>
      <span id="wrapCpu" style="display:none">CPU <strong id="tCpu">--%</strong></span>
      <span id="wrapRam" style="display:none">RAM <strong id="tRam">--%</strong></span>
      <span id="wrapWifi" style="display:none"><span data-text="wifi"></span> <strong id="tWifi">--</strong></span>
      <span><span data-text="last_update"></span> <strong id="tFetch">--:--</strong></span>
    </div>
    <div class="top-right">
      <button id="notifToggle" class="style-btn" onclick="toggleNotifications()" title="Browser Notifications">🔔 OFF</button>
      <button id="tachoToggle" class="style-btn" onclick="toggleTachoStyle()">TACHO: LED</button>
      <div class="clock" id="clock">--:--:--</div>
    </div>
  </header>

  <div class="main-split" id="dashboard">
    <section class="mobile-bars" id="mobileBars"></section>
    <main class="grid-wrap">
      <section class="gauge-row" id="rowTop"></section>
      <section class="gauge-row" id="rowBot" hidden></section>
    </main>

    <aside class="agent-panel" id="agentPanel">
      <div class="agent-head">
        <div class="agent-tabs">
          <button id="tabClaude" class="agent-tab active" onclick="setAgentTab('claude')">
            <img src="/icons/claude.png" alt="Claude">
            <span>Claude</span>
            <span id="cntClaude" class="tab-cnt">0</span>
          </button>
          <button id="tabCodex" class="agent-tab" onclick="setAgentTab('codex')">
            <img src="/icons/gpt.png" alt="Codex">
            <span>Codex</span>
            <span id="cntCodex" class="tab-cnt">0</span>
          </button>
        </div>
        <div id="agentLiveDot" class="blink-dot"></div>
      </div>
      <div class="agent-body" id="agentBody">
        <div class="sess-meta">…</div>
      </div>
      <div class="agent-foot" id="agentFoot"></div>
    </aside>
  </div>

  <section class="timeline-panel" id="timelinePanel">
    <div class="tl-head">
      <div class="tl-head-left">
        <span>RESETS · 7D</span>
        <button id="tlFilterBtn" class="tl-filter-btn" onclick="toggleTlMode()">ALL (5H+7D)</button>
      </div>
      <span class="tl-next" id="tlNext">–</span>
    </div>
    <div class="tl-stage" id="tlStage"></div>
    <div class="tl-mobile-list" id="tlMobileList"></div>
  </section>

  <footer class="footer">
    <a href="/settings" data-text="settings"></a>
    <span id="languageFeedback" role="status"></span>
    <label class="language-control"><span data-text="language"></span><select id="languagePicker"></select></label>
  </footer>
</div>

<div id="sessModal" class="modal-backdrop" onclick="if(event.target===this)closeModal()">
  <div class="modal-box">
    <div class="modal-hdr">
      <div id="mTitle" class="modal-title">Session</div>
      <button class="modal-close" onclick="closeModal()">✕</button>
    </div>
    <div id="mWarn" class="modal-warn" style="display:none">
      ⚠ Context window &gt; 80% — consider running <strong>/compact</strong>.
    </div>
    <div id="mGrid" class="modal-grid"></div>
    <div class="modal-actions">
      <a id="mOpenLink" class="modal-btn" href="#" target="_blank" rel="noopener">↗ Open</a>
    </div>
  </div>
</div>

<script src="/i18n.js"></script>
<script>
let tachoStyle = localStorage.getItem('tachoStyle') || 'led';
let activeAgentTab = localStorage.getItem('agentTab') || 'claude';
let tlMode = localStorage.getItem('tlMode') || 'all';
let notifEnabled = localStorage.getItem('notifEnabled') === '1';
let prevPctMap = {};
let prevInputIds = new Set();
let lastState = null;
let sessionRegistry = {};

function updateNotifBtn() {
  const b = document.getElementById('notifToggle');
  if (!b) return;
  if (!('Notification' in window)) { b.hidden = true; return; }
  const active = notifEnabled && Notification.permission === 'granted';
  b.textContent = active ? '🔔 ON' : '🔕 OFF';
  b.style.borderColor = active ? 'var(--green)' : '';
  b.style.color = active ? 'var(--green)' : '';
}
async function toggleNotifications() {
  if (!('Notification' in window)) return;
  if (notifEnabled && Notification.permission === 'granted') {
    notifEnabled = false;
    localStorage.setItem('notifEnabled', '0');
    updateNotifBtn();
    return;
  }
  const perm = Notification.permission === 'granted' ? 'granted' : await Notification.requestPermission();
  notifEnabled = (perm === 'granted');
  localStorage.setItem('notifEnabled', notifEnabled ? '1' : '0');
  updateNotifBtn();
  if (notifEnabled) {
    try { new Notification('AI Limits Monitor', { body: 'Desktop notifications enabled.' }); } catch (e) {}
  }
}
function checkNotifications(items, data) {
  if (!notifEnabled || !('Notification' in window) || Notification.permission !== 'granted') return;
  if (data.is_demo) return;
  const thresh = data.config?.alert_threshold ?? 85;
  for (const it of items) {
    if (!Number.isFinite(it.pct)) continue;
    const prev = prevPctMap[it.histKey];
    if (prev !== undefined) {
      if (prev < thresh && it.pct >= thresh) {
        try { new Notification(`${it.name} · ${Math.round(it.pct)}%`, { body: `Limit reached ${Math.round(it.pct)}%` }); } catch (e) {}
      } else if (prev >= 90 && it.pct <= 20) {
        try { new Notification(`${it.name} · Reset`, { body: `Quota is available again (${Math.round(it.pct)}%).` }); } catch (e) {}
      }
    }
    prevPctMap[it.histKey] = it.pct;
  }
  const curInput = new Set((data.sessions || []).filter(s => s.needs_input && s.id).map(s => s.id));
  for (const s of (data.sessions || [])) {
    if (s.needs_input && s.id && !prevInputIds.has(s.id)) {
      try { new Notification(`Claude Code · Needs Input`, { body: s.title || s.repo || s.id }); } catch (e) {}
    }
  }
  prevInputIds = curInput;
}

function updateTachoBtn() {
  const b = document.getElementById('tachoToggle');
  if (b) b.textContent = 'TACHO: ' + (tachoStyle === 'led' ? 'LED' : 'SMOOTH');
}
function toggleTachoStyle() {
  tachoStyle = (tachoStyle === 'led') ? 'smooth' : 'led';
  localStorage.setItem('tachoStyle', tachoStyle);
  updateTachoBtn();
  if (lastState) paint(lastState);
}
function updateTlBtn() {
  const b = document.getElementById('tlFilterBtn');
  if (b) b.textContent = tlMode === '7d' ? '7D ONLY' : 'ALL (5H+7D)';
}
function toggleTlMode() {
  tlMode = (tlMode === 'all') ? '7d' : 'all';
  localStorage.setItem('tlMode', tlMode);
  updateTlBtn();
  if (lastState) paint(lastState);
}
function setAgentTab(tab) {
  activeAgentTab = tab;
  localStorage.setItem('agentTab', tab);
  document.getElementById('tabClaude').classList.toggle('active', tab === 'claude');
  document.getElementById('tabCodex').classList.toggle('active', tab === 'codex');
  if (lastState) paintSidebar(lastState);
}

function escapeHtml(value) {
  return String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
}
function colForPct(p) { return p >= 80 ? '#d94e3b' : (p >= 40 ? '#e09c38' : '#30bc76'); }
function offForPct(p) { return p >= 80 ? '#2b1410' : (p >= 40 ? '#2b2010' : '#11291c'); }

function fmtCd(sec) {
  sec = Math.max(0, Math.floor(sec || 0));
  const d = Math.floor(sec / 86400);
  const h = Math.floor((sec % 86400) / 3600);
  const m = Math.floor((sec % 3600) / 60);
  const s = sec % 60;
  if (d > 0) return `${d}${tr('days')} ${String(h).padStart(2,'0')}${tr('hours')}`;
  if (h > 0) return `${String(h).padStart(2,'0')}:${String(m).padStart(2,'0')}:${String(s).padStart(2,'0')}`;
  return `${String(m).padStart(2,'0')}:${String(s).padStart(2,'0')}`;
}

function fmtResetUnified(resetAt) {
  if (!resetAt) return '–';
  const now = new Date();
  const dt = new Date(resetAt * 1000);
  const loc = activeLanguage || undefined;
  const hhmm = dt.toLocaleTimeString(loc, { hour: '2-digit', minute: '2-digit' });
  const dayStart = d => new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime();
  const diffDays = Math.round((dayStart(dt) - dayStart(now)) / 86400000);
  if (diffDays <= 0) return `↻ ${hhmm}`;
  const wd = dt.toLocaleDateString(loc, { weekday: 'short' });
  return `↻ ${wd} ${hhmm}`;
}

function fmtRelTime(iso) {
  if (!iso) return '';
  const ts = Date.parse(iso);
  if (isNaN(ts)) return '';
  const diff = Math.max(0, Math.floor((Date.now() - ts) / 1000));
  if (diff < 60) return `${diff}s`;
  if (diff < 3600) return `${Math.floor(diff / 60)}m`;
  if (diff < 86400) return `${Math.floor(diff / 3600)}h`;
  return `${Math.floor(diff / 86400)}d`;
}

function fmtEtaLine(it, nowSec) {
  if (!Number.isFinite(it.pct) || it.pct >= 100) return { text: '', cls: '' };
  if (it.etaSec && it.etaSec > 60 && it.etaSec < 86400 && it.pct >= 25) {
    const mins = Math.round(it.etaSec / 60);
    const txt = mins >= 90 ? `100% ~${(mins/60).toFixed(1)}h` : `100% ~${mins}m`;
    return { text: txt, cls: mins < 45 ? 'crit' : 'warn' };
  }
  const remSec = it.rst ? (it.rst - nowSec) : 0;
  if (remSec > 86400 && it.pct > 0) {
    const daysLeft = remSec / 86400;
    const perDay = Math.floor(Math.max(0, 100 - it.pct) / daysLeft);
    if (perDay > 0 && perDay < 100) return { text: `~${perDay}%/${tr('days')}`, cls: '' };
  }
  return { text: '', cls: '' };
}

function polar(cx, cy, r, deg) {
  const rad = (deg * Math.PI) / 180;
  return [cx + r * Math.cos(rad), cy + r * Math.sin(rad)];
}

function buildGaugeArc(cx, cy, r, sw, pct, segs = 24) {
  const start = 145, sweep = 250;
  const clamped = Math.max(0, Math.min(100, pct));
  const onCol = colForPct(clamped), offCol = offForPct(clamped);

  if (tachoStyle === 'smooth') {
    const [sx, sy] = polar(cx, cy, r, start);
    const [ex, ey] = polar(cx, cy, r, start + sweep);
    let out = `<path d="M ${sx.toFixed(1)} ${sy.toFixed(1)} A ${r} ${r} 0 1 1 ${ex.toFixed(1)} ${ey.toFixed(1)}" fill="none" stroke="${offCol}" stroke-width="${sw}" stroke-linecap="round"/>`;
    if (clamped > 0.5) {
      const a = Math.max(2, (clamped / 100) * sweep);
      const [vx, vy] = polar(cx, cy, r, start + a);
      const large = a > 180 ? 1 : 0;
      out += `<path d="M ${sx.toFixed(1)} ${sy.toFixed(1)} A ${r} ${r} 0 ${large} 1 ${vx.toFixed(1)} ${vy.toFixed(1)}" fill="none" stroke="${onCol}" stroke-width="${sw}" stroke-linecap="round" style="filter:drop-shadow(0 0 5px ${onCol})"/>`;
    }
    return out;
  }

  const gap = 3.4;
  const step = sweep / segs;
  const lit = Math.floor((clamped / 100) * segs);
  let offPaths = '', onPaths = '';
  for (let i = 0; i < segs; i++) {
    const a1 = start + i * step + gap / 2;
    const a2 = start + (i + 1) * step - gap / 2;
    const [x1, y1] = polar(cx, cy, r, a1);
    const [x2, y2] = polar(cx, cy, r, a2);
    const isOn = i < lit || (i === 0 && clamped > 0 && lit === 0);
    const p = `<path d="M ${x1.toFixed(1)} ${y1.toFixed(1)} A ${r} ${r} 0 0 1 ${x2.toFixed(1)} ${y2.toFixed(1)}" fill="none" stroke="${isOn ? onCol : offCol}" stroke-width="${sw}" stroke-linecap="butt"/>`;
    if (isOn) onPaths += p; else offPaths += p;
  }
  return offPaths + (onPaths ? `<g style="filter:drop-shadow(0 0 4.5px ${onCol})">${onPaths}</g>` : '');
}

function buildInnerThinArc(cx, cy, r, sw, pct) {
  const start = 145, sweep = 250;
  const clamped = Math.max(0, Math.min(100, pct));
  const onCol = colForPct(clamped);
  const [sx, sy] = polar(cx, cy, r, start);
  const [ex, ey] = polar(cx, cy, r, start + sweep);
  let out = `<path d="M ${sx.toFixed(1)} ${sy.toFixed(1)} A ${r} ${r} 0 1 1 ${ex.toFixed(1)} ${ey.toFixed(1)}" fill="none" stroke="rgba(255,255,255,0.06)" stroke-width="${sw}" stroke-linecap="round"/>`;
  if (clamped > 0.2) {
    const a = Math.max(2.5, (clamped / 100) * sweep);
    const [vx, vy] = polar(cx, cy, r, start + a);
    const large = a > 180 ? 1 : 0;
    out += `<path d="M ${sx.toFixed(1)} ${sy.toFixed(1)} A ${r} ${r} 0 ${large} 1 ${vx.toFixed(1)} ${vy.toFixed(1)}" fill="none" stroke="${onCol}" stroke-width="${sw}" stroke-linecap="round" style="filter:drop-shadow(0 0 3.5px ${onCol})"/>`;
  }
  return out;
}

function buildSparkline(points, color) {
  if (!points || points.length < 2) {
    return `<svg viewBox="0 0 180 22" preserveAspectRatio="none"><line x1="0" y1="18" x2="180" y2="18" stroke="#241d14" stroke-width="1" stroke-dasharray="3 4"/></svg>`;
  }
  const w = 180, h = 22, pad = 2, n = points.length;
  const coords = points.map((pt, idx) => {
    const x = (idx / Math.max(1, n - 1)) * w;
    const v = Math.max(0, Math.min(100, Number(pt[1]) || 0));
    const y = (h - pad) - (v / 100) * (h - pad * 2);
    return `${x.toFixed(1)},${y.toFixed(1)}`;
  });
  const poly = coords.join(' ');
  return `<svg viewBox="0 0 ${w} ${h}" preserveAspectRatio="none">
    <polygon points="0,${h} ${poly} ${w},${h}" fill="${color}" fill-opacity="0.10"/>
    <polyline points="${poly}" fill="none" stroke="${color}" stroke-width="1.4" stroke-opacity="0.72" stroke-linejoin="round"/>
  </svg>`;
}

function svgIcon(id) {
  if (!['claude','gpt','gemini','kimi','glm','grok'].includes(id)) return '';
  const cls = (id === 'claude' || id === 'gpt') ? 'anim-spin' : 'anim-pulse';
  return `<img src="/icons/${id}.png" class="${cls}" style="width:78%;height:78%;object-fit:contain;display:block" alt="${id}">`;
}

function buildDualWindowItem({ id, histKey, name, color, p5, r5At, p7, r7At, pace, etaSec }) {
  const lbl5 = `5${tr('hours')}`;
  const lbl7 = `7${tr('days')}`;
  const use7Primary = p7 > p5;
  const pct = use7Primary ? p7 : p5;
  const sub = use7Primary ? p5 : p7;
  const mainWin = use7Primary ? '7d' : '5h';
  const mainLbl = use7Primary ? lbl7 : lbl5;
  const otherLbl = use7Primary ? lbl5 : lbl7;
  const rst = use7Primary ? (r7At || r5At) : (r5At || r7At);
  const rstWin = use7Primary ? (r7At ? '7d' : '5h') : (r5At ? '5h' : '7d');
  return {
    id, histKey, name, color,
    pct, sub,
    mainWinLbl: mainLbl,
    subLbl: `${otherLbl}: ${Math.round(sub)}%`,
    centerSubLbl: `${mainLbl} · ${otherLbl}: ${Math.round(sub)}%`,
    rst, rstWin,
    rst7d: r7At || 0, pct7d: p7 || 0,
    pace, etaSec: use7Primary ? 0 : (etaSec || 0),
    winLbl: `${lbl5} / ${lbl7}`,
    err: false,
  };
}

function expandCards(providers) {
  const out = [];
  const nowSec = Date.now() / 1000;
  for (const p of providers) {
    if (p.configured === false) {
      out.push({ id:p.id, histKey:p.id, name:providerName(p), pct:null, sub:null, rst:0, rst7d:0, err:true, winLbl:localizedStatus(p.status_msg) });
      continue;
    }
    if (Array.isArray(p.accounts) && p.accounts.length > 0 && !(p.accounts.length === 2 && p.label_top === 'Pv' && p.label_bot === 'Bf')) {
      const baseCol = Array.isArray(p.color) && p.color.length === 3 ? `rgb(${p.color.map(Number).join(',')})` : '';
      for (const acc of p.accounts) {
        const lbl = acc.label || providerName(p);
        const histKey = acc.id || `${p.id}_${lbl}`;
        if (!acc.ok) {
          out.push({ id:p.id, histKey, name:lbl, color:baseCol, pct:null, sub:null, subLbl:'', rst:0, rstWin:'7d', rst7d:0, pct7d:0, pace:p.pace, etaSec:0, winLbl:localizedStatus(acc.status || p.status_msg), err:true });
          continue;
        }
        const r5At = acc.reset_5h_at || (acc.r5 ? nowSec + acc.r5 : 0);
        const r7At = acc.reset_7d_at || (acc.r7 ? nowSec + acc.r7 : 0);
        if (acc.has_5h && acc.has_7d) {
          out.push(buildDualWindowItem({
            id:p.id, histKey, name:lbl, color:baseCol,
            p5:acc.pct5 || 0, r5At, p7:acc.pct7 || 0, r7At,
            pace:p.pace, etaSec:p.eta_sec || 0,
          }));
        } else {
          const use7 = acc.has_7d && !acc.has_5h;
          out.push({
            id:p.id, histKey, name:lbl, color:baseCol,
            pct:use7 ? acc.pct7 : acc.pct5, sub:null, subLbl:'',
            rst:use7 ? r7At : r5At, rstWin:use7 ? '7d' : '5h',
            rst7d:r7At, pct7d:acc.pct7 || 0,
            pace:p.pace, etaSec:0, winLbl:use7 ? `7${tr('days')}` : `5${tr('hours')}`, err:false
          });
        }
      }
      continue;
    }
    if ((p.id === 'claude' || p.id === 'gpt') && p.label_top === 'Pv' && p.label_bot === 'Bf') {
      const col1 = p.id === 'claude' ? 'rgb(232,123,79)' : 'rgb(16,163,127)';
      const col2 = p.id === 'claude' ? 'rgb(251,146,60)' : 'rgb(52,211,153)';
      const name1 = p.id === 'gpt' ? tr('gpt_private') : 'Claude Prv';
      const name2 = p.id === 'gpt' ? tr('gpt_work') : 'Claude Brf';

      const mkDual = (name, histKey, col, hasFallback, fbPct, fbRstAt, fbTitle, det, accStatus) => {
        if (!hasFallback && !det) {
          return { id:p.id, histKey, name, color:col, pct:null, sub:null, subLbl:'', rst:0, rstWin:'7d', rst7d:0, pct7d:0, pace:p.pace, etaSec:0, winLbl:localizedStatus(accStatus || p.status_msg), err:true };
        }
        if (det && det.has_5h && det.has_7d) {
          const r5At = det.r5_at || (det.r5 ? nowSec + det.r5 : 0);
          const r7At = det.r7_at || (det.r7 ? nowSec + det.r7 : 0);
          return buildDualWindowItem({
            id:p.id, histKey, name, color:col,
            p5:det.pct5 || 0, r5At, p7:det.pct7 || 0, r7At,
            pace:p.pace, etaSec:p.eta_sec || 0,
          });
        }
        const pct = det ? (det.has_7d ? det.pct7 : det.pct5) : fbPct;
        const rAt = det ? (det.has_7d ? (det.r7_at || (det.r7 ? nowSec + det.r7 : 0)) : (det.r5_at || (det.r5 ? nowSec + det.r5 : 0))) : fbRstAt;
        const win = det ? (det.has_7d ? '7d' : '5h') : (fbTitle === '5-HOUR' ? '5h' : '7d');
        const r7At = det ? (det.r7_at || (det.r7 ? nowSec + det.r7 : 0)) : (win === '7d' ? fbRstAt : 0);
        return {
          id:p.id, histKey, name, color:col,
          pct, sub:null, subLbl:'', rst:rAt, rstWin:win,
          rst7d:r7At, pct7d:det ? det.pct7 : fbPct,
          pace:p.pace, etaSec:0, winLbl:win === '7d' ? `7${tr('days')}` : `5${tr('hours')}`, err:false
        };
      };

      out.push(mkDual(name1, `${p.id}_priv`, col1, p.has_5h !== false, p.limit_5h, p.reset_5h_at, p.title_top, p.priv_detail, p.priv_status));
      out.push(mkDual(name2, `${p.id}_work`, col2, p.has_7d !== false, p.limit_7d, p.reset_7d_at, p.title_bot, p.work_detail, p.work_status));
    } else {
      const has5 = p.has_5h !== false, has7 = p.has_7d !== false;
      const name = providerName(p);
      const color = Array.isArray(p.color) && p.color.length === 3 ? `rgb(${p.color.map(Number).join(',')})` : '';
      if (has5 && has7) {
        out.push(buildDualWindowItem({
          id:p.id, histKey:p.id, name, color,
          p5:p.limit_5h || 0, r5At:p.reset_5h_at || 0,
          p7:p.limit_7d || 0, r7At:p.reset_7d_at || 0,
          pace:p.pace, etaSec:p.eta_sec || 0,
        }));
      } else if (has7) {
        out.push({
          id:p.id, histKey:p.id, name, color,
          pct:p.limit_7d, sub:null, subLbl:'', rst:p.reset_7d_at, rstWin:'7d',
          rst7d:p.reset_7d_at || 0, pct7d:p.limit_7d || 0,
          pace:p.pace, etaSec:p.eta_sec||0, winLbl:`7${tr('days')}`, err:false
        });
      } else {
        out.push({
          id:p.id, histKey:p.id, name, color,
          pct:p.limit_5h, sub:null, subLbl:'', rst:p.reset_5h_at, rstWin:'5h',
          rst7d:0, pct7d:0,
          pace:p.pace, etaSec:p.eta_sec||0, winLbl:`5${tr('hours')}`, err:false
        });
      }
    }
  }
  return out;
}

function renderCard(it, historyMap, nowSec) {
  const available = Number.isFinite(it.pct);
  const mainCol = available ? colForPct(it.pct) : '#d94e3b';
  const isAlert = !available || it.pct >= 85;
  const stCls = (!available || it.pct >= 80) ? 'st-crit' : (it.pct >= 40 ? 'st-warn' : 'st-ok');
  const paceCls = !available ? 'fast' : (it.pace === 'fast' ? 'fast' : (it.pace === 'steady' ? 'steady' : ''));
  const paceTxt = !available ? '⚠' : (paceCls === 'fast' ? `▲ ${tr('pace_fast')}` : (paceCls === 'steady' ? `→ ${tr('pace_steady')}` : it.winLbl));
  const innerArc = (available && it.sub !== null) ? buildInnerThinArc(100, 102, 60, 2.8, it.sub) : '';
  const mainTxt = available ? `${Math.round(it.pct)}<span class="pct-sym">%</span>` : '–';
  const resetAt = available && Number.isFinite(it.rst) ? it.rst : 0;
  const eta = fmtEtaLine(it, nowSec);
  const spark = buildSparkline((historyMap && historyMap[it.histKey]) || [], mainCol);
  return `
  <article class="card ${stCls} ${isAlert ? 'alert' : ''}">
    <div class="card-accent"></div>
    <div class="card-head">
      <div class="card-title">
        <div class="icon-box">
          ${svgIcon(it.id)}
          ${!available ? '<span class="icon-err-dot"></span>' : ''}
        </div>
        <span>${escapeHtml(it.name)}</span>
      </div>
      <span class="pace-tag ${paceCls}">${escapeHtml(paceTxt)}</span>
    </div>
    <div class="gauge-wrap">
      <svg viewBox="0 0 200 180">
        ${buildGaugeArc(100, 102, 76, 11, available ? it.pct : 0, 24)}
        ${innerArc}
      </svg>
      <div class="gauge-center">
        <div class="pct-main" style="color:${mainCol}">${mainTxt}</div>
        <div class="pct-sub">${escapeHtml(it.centerSubLbl || it.subLbl || it.winLbl)}</div>
      </div>
    </div>
    <div class="eta-line ${eta.cls}">${escapeHtml(eta.text)}</div>
    <div class="spark-wrap">${spark}</div>
    <div class="card-foot">
      <span class="rst-lbl">${fmtResetUnified(resetAt)}</span>
      <span class="cd" data-reset="${resetAt}"></span>
    </div>
  </article>`;
}

function renderMobileBar(it) {
  const available = Number.isFinite(it.pct);
  const mainCol = available ? colForPct(it.pct) : '#d94e3b';
  const offCol = available ? offForPct(it.pct) : '#2b1410';
  const isAlert = !available || it.pct >= 85;
  const lit = !available ? 0 : Math.floor((Math.max(0, Math.min(100, it.pct)) / 100) * 20);
  let segs = '';
  for (let i = 0; i < 20; i++) {
    const on = i < lit || (i === 0 && available && it.pct > 0 && lit === 0);
    const glow = on ? `;box-shadow:0 0 6px ${mainCol}` : '';
    segs += `<span class="m-seg" style="background:${on ? mainCol : offCol}${glow}"></span>`;
  }
  const sub = !available ? (it.winLbl || 'ERR') : (it.mainWinLbl || it.winLbl);
  const subBarHtml = (available && it.sub !== null)
    ? `<div class="m-subbar-wrap"><div class="m-subbar-bg"><div class="m-subbar-fill" style="width:${Math.max(2, Math.min(100, it.sub))}%;background:${colForPct(it.sub)}"></div></div><span class="m-subbar-lbl">${escapeHtml(it.subLbl)}</span></div>`
    : '';
  const resetAt = available && Number.isFinite(it.rst) ? it.rst : 0;
  return `
    <div class="m-row ${isAlert ? 'alert' : ''}" style="border-left-color:${mainCol}">
      <div class="m-left">
        <div class="m-icon">
          ${svgIcon(it.id)}
          ${!available ? '<span class="icon-err-dot"></span>' : ''}
        </div>
        <div class="m-name-wrap">
          <div class="m-name">${escapeHtml(it.name)}</div>
          <div class="m-sub">${escapeHtml(sub)}</div>
        </div>
      </div>
      <div class="m-mid">
        <div class="m-segs">${segs}</div>
        ${subBarHtml}
        <div class="m-bar-meta">
          <span>${fmtResetUnified(resetAt)}</span>
          <span>${it.pace === 'fast' ? `▲ ${tr('pace_fast')}` : (it.pace === 'steady' ? `→ ${tr('pace_steady')}` : '')}</span>
        </div>
      </div>
      <div class="m-right">
        <div class="m-pct" style="color:${mainCol};text-shadow:0 0 12px ${mainCol}66">${available ? Math.round(it.pct) + '%' : '–'}</div>
        <div class="m-cd" data-reset="${resetAt}"></div>
      </div>
    </div>`;
}

function updateCountdowns() {
  const now = Date.now() / 1000;
  document.querySelectorAll('[data-reset]').forEach(el => {
    const resetAt = Number(el.dataset.reset);
    el.textContent = resetAt ? fmtCd(Math.ceil(resetAt - now)) : '–';
  });
}

function paint(data) {
  lastState = data;
  syncLanguage(data.config || {});
  const nowSec = Date.now() / 1000;
  const items = expandCards(data.providers || []);
  const hist = data.history || {};
  const maxPerRow = 4;
  const rows = [];
  if (items.length <= maxPerRow) {
    rows.push(items);
  } else if (items.length <= maxPerRow * 2) {
    const split = Math.ceil(items.length / 2);
    rows.push(items.slice(0, split), items.slice(split));
  } else {
    for (let i = 0; i < items.length; i += maxPerRow) {
      rows.push(items.slice(i, i + maxPerRow));
    }
  }
  const patchRowCards = (rowEl, cardHtmlArr) => {
    if (!rowEl) return;
    if (rowEl.children.length !== cardHtmlArr.length) {
      rowEl.innerHTML = cardHtmlArr.join('');
      Array.from(rowEl.children).forEach((ch, idx) => ch.setAttribute('data-ch', cardHtmlArr[idx]));
      return;
    }
    cardHtmlArr.forEach((h, idx) => {
      const ch = rowEl.children[idx];
      if (ch.getAttribute('data-ch') !== h) {
        const tmp = document.createElement('div');
        tmp.innerHTML = h.trim();
        const nextEl = tmp.firstElementChild;
        if (nextEl) {
          nextEl.setAttribute('data-ch', h);
          ch.replaceWith(nextEl);
        }
      }
    });
  };
  const gridWrap = document.querySelector('.grid-wrap');
  if (gridWrap) {
    gridWrap.classList.toggle('scrollable', rows.length > 2);
    while (gridWrap.children.length < Math.max(2, rows.length)) {
      const sec = document.createElement('section');
      sec.className = 'gauge-row';
      gridWrap.appendChild(sec);
    }
    while (gridWrap.children.length > Math.max(2, rows.length)) {
      gridWrap.lastElementChild.remove();
    }
    Array.from(gridWrap.children).forEach((row, index) => {
      const cards = rows[index] || [];
      row.style.setProperty('--columns', Math.max(1, cards.length));
      row.toggleAttribute('data-single', cards.length <= 1);
      row.hidden = index > 0 && !cards.length;
      patchRowCards(row, cards.map(it => renderCard(it, hist, nowSec)));
    });
  }
  const mb = document.getElementById('mobileBars');
  if (mb) {
    const mbHtml = items.map(renderMobileBar).join('');
    if (mb.getAttribute('data-ch') !== mbHtml) {
      mb.innerHTML = mbHtml;
      mb.setAttribute('data-ch', mbHtml);
    }
  }

  if (!items.length) {
    document.getElementById('rowTop').innerHTML = `<span class="empty-dashboard">${escapeHtml(tr('empty'))} <a href="/settings">${escapeHtml(tr('settings'))}</a></span>`;
  }
  updateCountdowns();

  const dot = document.getElementById('topDot');
  const badge = document.getElementById('topBadge');
  const hasLive = data.data_source === 'live';
  dot.className = 'pulse-dot' + (hasLive ? '' : ' demo');
  badge.textContent = tr(data.data_source || 'offline');
  badge.className = 'pill' + (hasLive ? '' : ' demo');

  const sys = data.sys || {};
  applyDeviceDisplayPrefs();
  const hasTemp = sys.temp !== undefined && sys.temp !== null && sys.temp > 0;
  const hasCpu = sys.cpu !== undefined && sys.cpu !== null;
  const hasRam = sys.ram !== undefined && sys.ram !== null;
  document.getElementById('wrapTemp').style.display = hasTemp ? '' : 'none';
  document.getElementById('wrapCpu').style.display = hasCpu ? '' : 'none';
  document.getElementById('wrapRam').style.display = hasRam ? '' : 'none';
  if (hasTemp) document.getElementById('tTemp').textContent = `${Math.round(sys.temp)}°C`;
  if (hasCpu) document.getElementById('tCpu').textContent = `${Math.round(sys.cpu)}%`;
  if (hasRam) document.getElementById('tRam').textContent = `${Math.round(sys.ram)}%`;

  const w = data.wifi || {};
  const showWifi = !!data.pi_display && (w.connected || w.ssid);
  document.getElementById('wrapWifi').style.display = showWifi ? '' : 'none';
  if (showWifi) document.getElementById('tWifi').textContent = w.connected ? `${w.ssid} (${w.signal}%)` : tr('offline');
  document.getElementById('tFetch').textContent = data.last_fetch_str || '--:--';

  paintTimeline(items, nowSec);
  checkNotifications(items, data);

  const selected = data.config?.enabled_providers;
  const showSessions = !data.pi_display && (!Array.isArray(selected) || selected.includes('claude') || selected.includes('gpt'));
  document.getElementById('agentPanel').hidden = !showSessions;
  document.getElementById('dashboard').classList.toggle('no-sessions', !showSessions);
  if (showSessions) paintSidebar(data);
}

function fmtTlTime(resetAt) {
  const now = new Date();
  const dt = new Date(resetAt * 1000);
  const loc = activeLanguage || undefined;
  const hhmm = dt.toLocaleTimeString(loc, { hour: '2-digit', minute: '2-digit' });
  const dayStart = d => new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime();
  const diffDays = Math.round((dayStart(dt) - dayStart(now)) / 86400000);
  if (diffDays <= 0) return hhmm;
  const wd = dt.toLocaleDateString(loc, { weekday: 'short' });
  return `${wd} ${hhmm}`;
}

function fmtTlRel(sec) {
  sec = Math.max(0, Math.floor(sec || 0));
  const d = Math.floor(sec / 86400);
  const h = Math.floor((sec % 86400) / 3600);
  const m = Math.floor((sec % 3600) / 60);
  if (d > 0) return `${d}${tr('days')} ${String(h).padStart(2,'0')}${tr('hours')}`;
  if (h > 0) return m >= 15 ? `${h}${tr('hours')} ${m}m` : `${h} ${tr('hours')}`;
  return `${Math.max(1, m)} min`;
}

function paintTimeline(items, nowSec) {
  const stage = document.getElementById('tlStage');
  const nextEl = document.getElementById('tlNext');
  const mobTl = document.getElementById('tlMobileList');
  if (!stage || !nextEl) return;

  const HORIZON = 7 * 86400;
  const now = new Date();
  const nowMs = now.getTime();
  const loc = activeLanguage || undefined;
  const posPct = sec => Math.pow(Math.max(0, Math.min(sec, HORIZON)) / HORIZON, 0.70) * 100;

  const evs = [];
  for (const it of items) {
    if (!Number.isFinite(it.pct)) continue;
    if (tlMode === '7d') {
      const rem = it.rst7d ? Math.max(0, it.rst7d - nowSec) : 0;
      if (rem > 0) {
        evs.push({ ...it, tlRst: rem, tlAt: it.rst7d, tlPct: it.pct7d != null ? it.pct7d : it.pct, tlWin: '7d', xPct: Math.max(1.2, Math.min(98.8, posPct(rem))) });
      }
    } else {
      const rem = it.rst ? Math.max(0, it.rst - nowSec) : 0;
      if (rem > 0) {
        evs.push({ ...it, tlRst: rem, tlAt: it.rst, tlPct: it.pct, tlWin: it.rstWin || (rem > 21600 ? '7d' : '5h'), xPct: Math.max(1.2, Math.min(98.8, posPct(rem))) });
      }
    }
  }
  evs.sort((a, b) => a.tlRst - b.tlRst);

  for (let i = 1; i < evs.length; i++) {
    if (evs[i].xPct - evs[i - 1].xPct < 2.2) {
      evs[i].xPct = Math.min(98.8, evs[i - 1].xPct + 2.2);
    }
  }

  let html = '<div class="tl-axis"></div><div class="tl-now"></div>';
  for (let d = 1; d <= 7; d++) {
    const mid = new Date(now.getFullYear(), now.getMonth(), now.getDate() + d, 0, 0, 0, 0);
    const secFromNow = (mid.getTime() - nowMs) / 1000;
    if (secFromNow <= 0 || secFromNow > HORIZON) continue;
    const pctX = posPct(secFromNow);
    const lbl = `${mid.toLocaleDateString(loc, { weekday: 'short' })} ${mid.getDate()}`;
    html += `<div class="tl-day-line" style="left:${pctX.toFixed(2)}%"></div>`;
    if (pctX < 94 && !evs.some(e => Math.abs(e.xPct - pctX) < 3.2)) {
      html += `<div class="tl-day-lbl" style="left:${pctX.toFixed(2)}%">${escapeHtml(lbl)}</div>`;
    }
  }

  if (evs.length) {
    const first = evs[0];
    const fCol = colForPct(first.tlPct);
    nextEl.innerHTML = `<strong style="color:${fCol}">${escapeHtml(first.name)} (${first.tlWin}) · ${fmtCd(first.tlRst)}</strong>`;
  } else {
    nextEl.textContent = '–';
  }

  // 2-row interval relaxation solver: guarantees ZERO overlap across full 0%..100% axis
  const CARD_W = 14.5;
  const GAP = 1.2;
  const rows = { up: [], down: [] };
  evs.forEach((ev, idx) => {
    const side = (idx % 2 === 0) ? 'up' : 'down';
    const idealX = Math.max(0.5, Math.min(99.5 - CARD_W, ev.xPct - CARD_W * 0.25));
    rows[side].push({ ev, side, x: idealX });
  });

  const relaxRow = (list) => {
    if (!list.length) return;
    // Forward pass (left -> right)
    list[0].x = Math.max(0.5, Math.min(99.5 - CARD_W, list[0].x));
    for (let i = 1; i < list.length; i++) {
      const minX = list[i - 1].x + CARD_W + GAP;
      if (list[i].x < minX) list[i].x = minX;
    }
    // Backward pass (right -> left) to keep every card inside [0.5%, 99.5%]
    const last = list.length - 1;
    if (list[last].x + CARD_W > 99.5) list[last].x = 99.5 - CARD_W;
    for (let i = last - 1; i >= 0; i--) {
      const maxX = list[i + 1].x - CARD_W - GAP;
      if (list[i].x > maxX) list[i].x = maxX;
    }
    if (list[0].x < 0.5) {
      const shift = 0.5 - list[0].x;
      for (const item of list) item.x += shift;
    }
  };
  relaxRow(rows.up);
  relaxRow(rows.down);

  const placed = [...rows.up, ...rows.down];
  let svgLines = '';
  let pinsHtml = '';
  let cardsHtml = '';
  for (const item of placed) {
    const { ev, side, x } = item;
    const col = colForPct(ev.tlPct);
    const winCls = ev.tlWin === '5h' ? 'w5' : 'w7';
    const anchorX = Math.max(x + 1.0, Math.min(x + CARD_W - 1.0, ev.xPct));
    const y2 = side === 'up' ? 32 : 68;
    svgLines += `<line x1="${ev.xPct.toFixed(2)}" y1="50" x2="${anchorX.toFixed(2)}" y2="${y2}" stroke="${col}" stroke-opacity="0.55" stroke-width="0.16" vector-effect="non-scaling-stroke"/>`;
    pinsHtml += `<div class="tl-pin ${side}" style="left:${ev.xPct.toFixed(2)}%"><div class="tl-dot" style="background:${col};box-shadow:0 0 8px ${col}"></div></div>`;
    cardsHtml += `
      <div class="tl-card ${side}" style="left:${x.toFixed(2)}%">
        <div class="tl-icon">${svgIcon(ev.id)}</div>
        <div class="tl-txt">
          <div class="tl-line1">${escapeHtml(ev.name)}<span class="tl-win ${winCls}">${ev.tlWin}</span><span class="tl-time" style="color:${col}">${escapeHtml(fmtTlTime(ev.tlAt))}</span></div>
          <div class="tl-line2">${escapeHtml(fmtTlRel(ev.tlRst))}</div>
        </div>
      </div>`;
  }
  html += `<svg class="tl-links" viewBox="0 0 100 100" preserveAspectRatio="none">${svgLines}</svg>${pinsHtml}${cardsHtml}`;
  if (stage.getAttribute('data-tl') !== html) {
    stage.innerHTML = html;
    stage.setAttribute('data-tl', html);
  }

  if (mobTl) {
    mobTl.innerHTML = evs.map(ev => {
      const col = colForPct(ev.tlPct);
      const winCls = ev.tlWin === '5h' ? 'w5' : 'w7';
      return `
        <div class="tlm-chip" style="border-left:2px solid ${col}">
          <div class="tlm-icon">${svgIcon(ev.id)}</div>
          <div class="tlm-info">
            <div class="tlm-l1">${escapeHtml(ev.name)}<span class="tlm-win ${winCls}">${ev.tlWin}</span></div>
            <div class="tlm-l2"><strong style="color:${col}">${escapeHtml(fmtTlTime(ev.tlAt))}</strong> · ${escapeHtml(fmtTlRel(ev.tlRst))}</div>
          </div>
        </div>`;
    }).join('');
  }
}

let activeAccountFilter = 'all';
let lastSidebarData = null;
function setAccountFilter(f) {
  activeAccountFilter = f;
  if (lastSidebarData) paintSidebar(lastSidebarData);
}

const SESS_PALETTE = [
  { col: '#f97316', bg: 'rgba(249,115,22,0.14)', bgHi: 'rgba(249,115,22,0.23)', border: 'rgba(249,115,22,0.42)', glow: 'rgba(249,115,22,0.26)' },
  { col: '#10b981', bg: 'rgba(16,185,129,0.14)', bgHi: 'rgba(16,185,129,0.23)', border: 'rgba(16,185,129,0.42)', glow: 'rgba(16,185,129,0.26)' },
  { col: '#38bdf8', bg: 'rgba(56,189,248,0.14)', bgHi: 'rgba(56,189,248,0.23)', border: 'rgba(56,189,248,0.42)', glow: 'rgba(56,189,248,0.26)' },
  { col: '#a78bfa', bg: 'rgba(167,139,250,0.14)', bgHi: 'rgba(167,139,250,0.23)', border: 'rgba(167,139,250,0.42)', glow: 'rgba(167,139,250,0.26)' },
  { col: '#f472b6', bg: 'rgba(244,114,182,0.14)', bgHi: 'rgba(244,114,182,0.23)', border: 'rgba(244,114,182,0.42)', glow: 'rgba(244,114,182,0.26)' },
  { col: '#facc15', bg: 'rgba(250,204,21,0.13)', bgHi: 'rgba(250,204,21,0.22)', border: 'rgba(250,204,21,0.40)', glow: 'rgba(250,204,21,0.24)' },
  { col: '#22d3ee', bg: 'rgba(34,211,238,0.14)', bgHi: 'rgba(34,211,238,0.23)', border: 'rgba(34,211,238,0.42)', glow: 'rgba(34,211,238,0.26)' },
  { col: '#a3e635', bg: 'rgba(163,230,53,0.13)', bgHi: 'rgba(163,230,53,0.22)', border: 'rgba(163,230,53,0.40)', glow: 'rgba(163,230,53,0.24)' },
];

function sessColorFor(idStr) {
  const s = String(idStr || '0');
  let h = 2166136261;
  for (let i = 0; i < s.length; i++) {
    h ^= s.charCodeAt(i);
    h = Math.imul(h, 16777619);
  }
  return SESS_PALETTE[Math.abs(h) % SESS_PALETTE.length];
}

function buildMascotHtml(providerType, kind, active, isHot) {
  const p = providerType === 'codex' ? 'codex' : 'claude';
  if (isHot) {
    return `<span class="mascot-wrap hot" title="Context ≥ 80% (/compact)"><img class="mascot-img" src="/icons/mascot-${p}-hot.png" alt="${p} overheating"><span class="mascot-spark ember s1"></span><span class="mascot-spark ember s2"></span><span class="mascot-spark ember s3"></span></span>`;
  }
  if (kind === 'input') {
    return `<span class="mascot-wrap alert" title="${escapeHtml(tr('needs_input'))}"><img class="mascot-img" src="/icons/mascot-${p}-work.png" alt="${p} alert"></span>`;
  }
  if (active) {
    return `<span class="mascot-wrap work" title="${escapeHtml(tr('running'))}"><img class="mascot-img" src="/icons/mascot-${p}-work.png" alt="${p} working"><span class="mascot-spark s1"></span><span class="mascot-spark s2"></span><span class="mascot-spark s3"></span></span>`;
  }
  return `<span class="mascot-wrap sleep" title="${escapeHtml(tr('ready'))}"><img class="mascot-img" src="/icons/mascot-${p}-sleep.png" alt="${p} sleeping"><span class="mascot-zzz z1">z</span><span class="mascot-zzz z2">Z</span><span class="mascot-zzz z3">z</span></span>`;
}

function renderSessionRow(s, kind, providerType, showAccountPill) {
  const key = `${providerType}:${s.account || 'privat'}:${s.id || s.title || Math.random()}`;
  sessionRegistry[key] = { ...s, _kind: kind, _provider: providerType };
  const pal = sessColorFor(s.id || s.title);
  const styleVar = `--sess-col:${pal.col};--sess-bg:${pal.bg};--sess-bg-hi:${pal.bgHi};--sess-border:${pal.border};--sess-glow:${pal.glow}`;

  const metaParts = [];
  if (s.repo) metaParts.push(s.repo);
  if (s.model) metaParts.push(s.model);
  const rel = fmtRelTime(s.updated_at);
  if (rel) metaParts.push(`⏱ ${rel}`);
  const metaTxt = metaParts.join(' · ') || tr('sessions');

  let ctxPill = '';
  if (s.ctx_pct > 0) {
    const cp = Math.round(s.ctx_pct);
    const cls = cp >= 80 ? 'crit' : (cp >= 60 ? 'warn' : '');
    ctxPill = `<span class="ctx-pill ${cls}">${cp >= 80 ? `⚠ ${cp}%` : `${cp}% ctx`}</span>`;
  }
  let accPill = '';
  if (showAccountPill && s.account) {
    const isBrf = s.account === 'beruf';
    const lblBrf = (activeLanguage || '').startsWith('de') ? 'BRF' : 'WRK';
    accPill = `<span class="acc-pill ${isBrf ? 'brf' : 'prv'}">${isBrf ? lblBrf : 'PRV'}</span>`;
  }
  const pillsRow = (accPill || ctxPill) ? `<div class="sess-pills">${accPill}${ctxPill}</div>` : '';
  const isHot = (s.ctx_pct || 0) >= 80;
  const cls = kind === 'input' ? 'input' : (kind === 'run' ? 'live' : 'done-colored');

  if (kind === 'run' || kind === 'input') {
    const mascotLeft = buildMascotHtml(providerType, kind, !!s.active, isHot);
    const rightBadge = kind === 'input'
      ? `<span class="sess-badge input"><span class="blink-dot amber"></span>${escapeHtml(tr('needs_input'))}</span>`
      : '';
    return `
      <div class="sess-row has-mascot ${cls}" data-sid="${escapeHtml(key)}" style="${styleVar}" onclick="openModal('${escapeHtml(key)}')">
        ${mascotLeft}
        <div class="sess-content">
          <div class="sess-top">
            <div class="sess-title">${escapeHtml(s.title)}</div>
            ${rightBadge}
          </div>
          ${pillsRow}
          <div class="sess-meta">
            <span class="sess-meta-txt">${escapeHtml(metaTxt)}</span>
          </div>
        </div>
      </div>`;
  }
  const badge = `<span class="sess-badge done">${escapeHtml(tr('done'))}</span>`;
  return `
    <div class="sess-row ${cls}" data-sid="${escapeHtml(key)}" style="${styleVar}" onclick="openModal('${escapeHtml(key)}')">
      <div class="sess-top">
        <div class="sess-title">${escapeHtml(s.title)}</div>
        ${badge}
      </div>
      ${pillsRow}
      <div class="sess-meta">
        <span class="sess-meta-txt">${escapeHtml(metaTxt)}</span>
      </div>
    </div>`;
}

function syncSessionContainer(container, items, kind, providerType, showAccountPill, emptyMsg) {
  if (!items.length) {
    if (!container.querySelector('.sess-empty')) {
      container.innerHTML = emptyMsg ? `<div class="sess-meta sess-empty" style="padding:0.4vh 0">${escapeHtml(emptyMsg)}</div>` : '';
    }
    return;
  }
  const emptyEl = container.querySelector('.sess-empty');
  if (emptyEl) emptyEl.remove();

  const existingMap = new Map();
  const prevTops = new Map();
  Array.from(container.children).forEach(el => {
    const sid = el.getAttribute('data-sid');
    if (sid) {
      existingMap.set(sid, el);
      prevTops.set(sid, el.getBoundingClientRect().top);
    }
  });

  const desiredKeys = [];
  items.forEach(s => {
    const key = `${providerType}:${s.account || 'privat'}:${s.id || s.title}`;
    sessionRegistry[key] = { ...s, _kind: kind, _provider: providerType };
    desiredKeys.push(key);

    const isHot = (kind === 'run' || kind === 'input') && (s.ctx_pct || 0) >= 80;
    const mstate = (kind === 'run' || kind === 'input')
      ? `${providerType}:${isHot ? 'hot' : (kind === 'input' ? 'input' : (s.active ? 'work' : 'sleep'))}`
      : 'done';

    const metaParts = [];
    if (s.repo) metaParts.push(s.repo);
    if (s.model) metaParts.push(s.model);
    const rel = fmtRelTime(s.updated_at);
    if (rel) metaParts.push(`⏱ ${rel}`);
    const metaTxt = metaParts.join(' · ') || tr('sessions');

    let ctxPill = '';
    if (s.ctx_pct > 0) {
      const cp = Math.round(s.ctx_pct);
      const cls = cp >= 80 ? 'crit' : (cp >= 60 ? 'warn' : '');
      ctxPill = `<span class="ctx-pill ${cls}">${cp >= 80 ? `⚠ ${cp}%` : `${cp}% ctx`}</span>`;
    }
    let accPill = '';
    if (showAccountPill && s.account) {
      const isBrf = s.account === 'beruf';
      accPill = `<span class="acc-pill ${isBrf ? 'brf' : 'prv'}">${isBrf ? 'BRF' : 'PRV'}</span>`;
    }
    const pillsHtml = `${accPill}${ctxPill}`;

    let el = existingMap.get(key);
    if (el && el.getAttribute('data-kind') === kind) {
      const titleEl = el.querySelector('.sess-title');
      if (titleEl && titleEl.textContent !== (s.title || '')) titleEl.textContent = s.title || '';
      const metaEl = el.querySelector('.sess-meta-txt');
      if (metaEl && metaEl.textContent !== metaTxt) metaEl.textContent = metaTxt;
      let pillsEl = el.querySelector('.sess-pills');
      if (pillsHtml) {
        if (!pillsEl) {
          pillsEl = document.createElement('div');
          pillsEl.className = 'sess-pills';
          const topEl = el.querySelector('.sess-top');
          if (topEl) topEl.after(pillsEl);
        }
        if (pillsEl.getAttribute('data-ph') !== pillsHtml) {
          pillsEl.innerHTML = pillsHtml;
          pillsEl.setAttribute('data-ph', pillsHtml);
        }
      } else if (pillsEl) {
        pillsEl.remove();
      }
      if (el.getAttribute('data-mstate') !== mstate) {
        const oldM = el.querySelector('.mascot-wrap');
        if (oldM && (kind === 'run' || kind === 'input')) {
          const tmp = document.createElement('div');
          tmp.innerHTML = buildMascotHtml(providerType, kind, !!s.active, isHot);
          oldM.replaceWith(tmp.firstElementChild);
          el.setAttribute('data-mstate', mstate);
        }
      }
    } else {
      const tmp = document.createElement('div');
      tmp.innerHTML = renderSessionRow(s, kind, providerType, showAccountPill).trim();
      el = tmp.firstElementChild;
      el.setAttribute('data-kind', kind);
      el.setAttribute('data-mstate', mstate);
      const pEl = el.querySelector('.sess-pills');
      if (pEl) pEl.setAttribute('data-ph', pillsHtml);
      existingMap.set(key, el);
    }
  });

  const desiredSet = new Set(desiredKeys);
  Array.from(container.children).forEach(child => {
    const sid = child.getAttribute('data-sid');
    if (!sid || !desiredSet.has(sid)) child.remove();
  });

  desiredKeys.forEach((key, idx) => {
    const el = existingMap.get(key);
    if (!el) return;
    const curAtIdx = container.children[idx];
    if (curAtIdx !== el) container.insertBefore(el, curAtIdx || null);
  });

  desiredKeys.forEach(key => {
    const el = existingMap.get(key);
    const oldTop = prevTops.get(key);
    if (el && oldTop !== undefined) {
      const dy = oldTop - el.getBoundingClientRect().top;
      if (Math.abs(dy) > 3) {
        el.style.transition = 'none';
        el.style.transform = `translateY(${dy}px)`;
        requestAnimationFrame(() => {
          el.style.transition = 'transform 0.45s cubic-bezier(0.22, 1, 0.36, 1), border-color 0.25s, background 0.25s';
          el.style.transform = 'translateY(0)';
        });
      }
    }
  });
}

function paintSidebar(data) {
  lastSidebarData = data;
  sessionRegistry = {};
  const claude = (data.sessions || []).map(s => ({ ...s, account: s.account || 'privat' }));
  const codex = data.codex_sessions || { privat: [], beruf: [] };
  const cPrv = (codex.privat || []).map(s => ({ ...s, account: 'privat' }));
  const cBrf = (codex.beruf || []).map(s => ({ ...s, account: 'beruf' }));
  const claudeLive = claude.filter(s => s.connected || s.needs_input).length;
  document.getElementById('cntClaude').textContent = claudeLive;
  document.getElementById('cntCodex').textContent = [...cPrv, ...cBrf].filter(s => s.connected || s.needs_input).length;

  const bodyEl = document.getElementById('agentBody');

  if (activeAgentTab === 'codex') {
    if (bodyEl.getAttribute('data-view') !== 'codex') {
      bodyEl.setAttribute('data-view', 'codex');
      bodyEl.innerHTML = `
        <div class="codex-split">
          <div class="codex-half">
            <div class="codex-half-hdr"><span>${escapeHtml(tr('gpt_private'))}</span><span id="cntCPrv">0</span></div>
            <div class="codex-half-body" id="codexPrvList"></div>
          </div>
          <div class="codex-half">
            <div class="codex-half-hdr"><span>${escapeHtml(tr('gpt_work'))}</span><span id="cntCBrf">0</span></div>
            <div class="codex-half-body" id="codexBrfList"></div>
          </div>
        </div>`;
    }
    document.getElementById('cntCPrv').textContent = cPrv.length;
    document.getElementById('cntCBrf').textContent = cBrf.length;
    syncSessionContainer(document.getElementById('codexPrvList'), cPrv.slice(0, 8), 'run', 'codex', false, tr('no_sessions'));
    syncSessionContainer(document.getElementById('codexBrfList'), cBrf.slice(0, 8), 'run', 'codex', false, tr('no_sessions'));
    const allC = [...cPrv, ...cBrf];
    const runC = allC.filter(s => s.connected && !s.needs_input).length;
    const inpC = allC.filter(s => s.needs_input).length;
    const doneC = allC.filter(s => !s.connected && !s.needs_input).length;
    document.getElementById('agentLiveDot').style.opacity = (runC + inpC) > 0 ? '1' : '0.25';
    document.getElementById('agentFoot').innerHTML = `
      <span>● ${runC} ${escapeHtml(tr('running'))}</span>
      <span>● ${inpC} ${escapeHtml(tr('needs_input'))}</span>
      <span>✓ ${doneC} ${escapeHtml(tr('done'))}</span>`;
    return;
  }

  if (bodyEl.getAttribute('data-view') !== 'claude') {
    bodyEl.setAttribute('data-view', 'claude');
    bodyEl.innerHTML = `
      <div id="accBarWrap"></div>
      <div id="secInpHdr" class="sec-hdr warn" style="display:none"></div>
      <div id="secInpList"></div>
      <div id="secRunHdr" class="sec-hdr run"></div>
      <div id="secRunList"></div>
      <div id="secDoneHdr" class="sec-hdr done" style="margin-top:0.35vh;display:none"></div>
      <div id="secDoneList"></div>`;
  }

  const claudeProv = (data.providers || []).find(p => p.id === 'claude');
  const hasDualClaude = claude.some(s => s.account === 'beruf') || !!(claudeProv && claudeProv.title_bot && claudeProv.title_bot.toUpperCase().includes('WORK'));
  const prvAll = claude.filter(s => s.account !== 'beruf');
  const brfAll = claude.filter(s => s.account === 'beruf');
  const prvLiveCnt = prvAll.filter(s => s.connected || s.needs_input).length;
  const brfLiveCnt = brfAll.filter(s => s.connected || s.needs_input).length;

  const accWrap = document.getElementById('accBarWrap');
  const isDe = (activeLanguage || '').startsWith('de');
  const lblAll = isDe ? 'ALLE' : 'ALL';
  const lblBrf = isDe ? 'BRF' : 'WRK';
  if (hasDualClaude) {
    if (!accWrap.querySelector('.acc-bar') || accWrap.getAttribute('data-lang') !== (activeLanguage || '')) {
      accWrap.setAttribute('data-lang', activeLanguage || '');
      accWrap.innerHTML = `
        <div class="acc-bar">
          <button id="accBtnAll" class="acc-btn" onclick="setAccountFilter('all')">${lblAll} <span id="accCntAll" class="acc-cnt">0</span></button>
          <button id="accBtnPrv" class="acc-btn" onclick="setAccountFilter('privat')"><span class="acc-dot prv"></span>PRV <span id="accCntPrv" class="acc-cnt">0</span></button>
          <button id="accBtnBrf" class="acc-btn" onclick="setAccountFilter('beruf')"><span class="acc-dot brf"></span>${lblBrf} <span id="accCntBrf" class="acc-cnt">0</span></button>
        </div>`;
    }
    document.getElementById('accBtnAll').classList.toggle('active', activeAccountFilter === 'all');
    document.getElementById('accBtnPrv').classList.toggle('active', activeAccountFilter === 'privat');
    document.getElementById('accBtnBrf').classList.toggle('active', activeAccountFilter === 'beruf');
    document.getElementById('accCntAll').textContent = claudeLive;
    document.getElementById('accCntPrv').textContent = prvLiveCnt;
    document.getElementById('accCntBrf').textContent = brfLiveCnt;
  } else {
    activeAccountFilter = 'all';
    if (accWrap.innerHTML) accWrap.innerHTML = '';
  }

  const sortByActivity = (arr) => [...arr].sort((a, b) => {
    const aInp = a.needs_input ? 1 : 0, bInp = b.needs_input ? 1 : 0;
    if (aInp !== bInp) return bInp - aInp;
    const aAct = a.active ? 1 : 0, bAct = b.active ? 1 : 0;
    if (aAct !== bAct) return bAct - aAct;
    const ta = a.updated_at ? Date.parse(a.updated_at) || 0 : 0;
    const tb = b.updated_at ? Date.parse(b.updated_at) || 0 : 0;
    return tb - ta;
  });

  const filtered = activeAccountFilter === 'privat' ? prvAll : (activeAccountFilter === 'beruf' ? brfAll : claude);
  const inp = sortByActivity(filtered.filter(s => s.needs_input));
  const run = sortByActivity(filtered.filter(s => s.connected && !s.needs_input));
  const done = sortByActivity(filtered.filter(s => !s.connected && !s.needs_input)).slice(0, 8);

  const inpHdr = document.getElementById('secInpHdr');
  inpHdr.style.display = inp.length ? '' : 'none';
  if (inp.length) inpHdr.textContent = `${tr('needs_input')} (${inp.length})`;
  syncSessionContainer(document.getElementById('secInpList'), inp, 'input', 'claude', hasDualClaude, '');

  document.getElementById('secRunHdr').textContent = `${tr('running')} (${run.length})`;
  const emptyMessage = data.sessions_status && data.sessions_status !== 'OK' ? localizedStatus(data.sessions_status) : tr('no_sessions');
  syncSessionContainer(document.getElementById('secRunList'), run, 'run', 'claude', hasDualClaude, emptyMessage);

  const doneHdr = document.getElementById('secDoneHdr');
  doneHdr.style.display = done.length ? '' : 'none';
  if (done.length) doneHdr.textContent = `${tr('done')} (${done.length})`;
  syncSessionContainer(document.getElementById('secDoneList'), done, 'done', 'claude', hasDualClaude, '');

  document.getElementById('agentLiveDot').style.opacity = (run.length + inp.length) > 0 ? '1' : '0.25';
  document.getElementById('agentFoot').innerHTML = `
    <span>● ${run.length} ${escapeHtml(tr('running'))}</span>
    <span>● ${inp.length} ${escapeHtml(tr('needs_input'))}</span>
    <span>✓ ${done.length} ${escapeHtml(tr('done'))}</span>`;
}

function openModal(key) {
  const s = sessionRegistry[key];
  if (!s) return;
  document.getElementById('mTitle').textContent = s.title || 'Session';
  const cp = Math.round(s.ctx_pct || 0);
  document.getElementById('mWarn').style.display = cp >= 80 ? 'block' : 'none';
  const stTxt = s.needs_input ? tr('needs_input') : (s.connected ? (s.active ? tr('running') : tr('ready')) : tr('done'));
  const tsStr = s.updated_at ? new Date(s.updated_at).toLocaleString(activeLanguage || undefined) : '–';
  let ctxHtml = `${cp}%`;
  if (cp > 0) ctxHtml += `<div class="ctx-bar-bg"><div class="ctx-bar-fill" style="width:${Math.min(100,cp)}%;background:${colForPct(cp)}"></div></div>`;
  const isDe = (activeLanguage || '').startsWith('de');
  document.getElementById('mWarn').innerHTML = isDe
    ? '⚠ Context-Window &gt; 80% — bitte <strong>/compact</strong> ausführen.'
    : '⚠ Context window &gt; 80% — consider running <strong>/compact</strong>.';
  document.getElementById('mGrid').innerHTML = `
    <div class="modal-k">Status</div><div class="modal-v"><strong>${escapeHtml(stTxt)}</strong></div>
    <div class="modal-k">${isDe ? 'Aktualisiert' : 'Updated'}</div><div class="modal-v">${escapeHtml(tsStr)}</div>
    <div class="modal-k">${isDe ? 'Repository' : 'Repo'}</div><div class="modal-v">${escapeHtml(s.repo || '–')}</div>
    <div class="modal-k">${isDe ? 'Modell' : 'Model'}</div><div class="modal-v">${escapeHtml(s.model || '–')}</div>
    <div class="modal-k">Context</div><div class="modal-v">${ctxHtml}</div>
    <div class="modal-k">ID</div><div class="modal-v">${escapeHtml(s.id || '–')}</div>
  `;
  const link = document.getElementById('mOpenLink');
  const url = s.url || (s._provider === 'codex' ? 'https://chatgpt.com/codex' : (s.id ? `https://claude.ai/code/${s.id}` : ''));
  if (url) {
    link.href = url;
    link.textContent = s._provider === 'codex'
      ? (isDe ? '↗ In Codex öffnen' : '↗ Open in Codex')
      : (isDe ? '↗ In Claude Code öffnen' : '↗ Open in Claude Code');
    link.style.display = 'inline-flex';
  } else {
    link.style.display = 'none';
  }
  document.getElementById('sessModal').classList.add('open');
}
function closeModal() { document.getElementById('sessModal').classList.remove('open'); }
document.addEventListener('keydown', e => { if (e.key === 'Escape') closeModal(); });

async function poll() {
  try {
    const r = await fetch('/api/state');
    if (!r.ok) throw new Error('HTTP ' + r.status);
    paint(await r.json());
  } catch (e) {
    document.getElementById('topBadge').textContent = tr('offline');
    document.getElementById('topBadge').className = 'pill demo';
    document.getElementById('topDot').className = 'pulse-dot demo';
  }
}

function applyDeviceDisplayPrefs() {
  let layoutPref = 'auto', rotPref = '0';
  try {
    layoutPref = localStorage.getItem('aiLimitsLayout') || 'auto';
    rotPref = localStorage.getItem('aiLimitsRot') || '0';
  } catch {}
  document.body.dataset.layout = layoutPref;
  document.body.dataset.rot = String(rotPref);
}

function enableTouchSwipeScroll() {
  const shell = document.querySelector('.shell');
  if (!shell) return;
  let dragging = false, moved = false, suppressClick = false;
  let target = null, startX = 0, startY = 0, lastY = 0, startScroll = 0, vel = 0, raf = 0;

  const findScrollable = (el) => {
    let cur = el;
    while (cur && cur !== document.body && cur !== document.documentElement) {
      const st = getComputedStyle(cur);
      if ((st.overflowY === 'auto' || st.overflowY === 'scroll') && cur.scrollHeight > cur.clientHeight + 2) {
        return cur;
      }
      cur = cur.parentElement;
    }
    if (shell.scrollHeight > shell.clientHeight + 2) return shell;
    const docEl = document.scrollingElement || document.documentElement;
    return docEl.scrollHeight > docEl.clientHeight + 2 ? docEl : shell;
  };

  const axisDelta = (dx, dy) => {
    const rot = document.body.dataset.rot || '0';
    if (rot === '180') return -dy;
    if (rot === '90') return dx;
    if (rot === '270') return -dx;
    return dy;
  };

  const glide = () => {
    if (!target || Math.abs(vel) < 0.5) { raf = 0; return; }
    target.scrollTop += vel;
    vel *= 0.92;
    raf = requestAnimationFrame(glide);
  };

  shell.addEventListener('pointerdown', (e) => {
    if (e.button !== 0) return;
    if (e.target && e.target.closest('select, input, textarea')) return;
    if (raf) { cancelAnimationFrame(raf); raf = 0; }
    target = findScrollable(e.target);
    dragging = true;
    moved = false;
    vel = 0;
    startX = e.clientX;
    startY = e.clientY;
    lastY = 0;
    startScroll = target.scrollTop;
  });

  window.addEventListener('pointermove', (e) => {
    if (!dragging || !target) return;
    const d = axisDelta(e.clientX - startX, e.clientY - startY);
    if (!moved && Math.abs(d) > 6) moved = true;
    if (!moved) return;
    const nextScroll = startScroll - d;
    vel = (lastY - d) * 0.65;
    lastY = d;
    target.scrollTop = nextScroll;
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
  shell.addEventListener('click', (e) => {
    if (suppressClick) { e.preventDefault(); e.stopPropagation(); }
  }, true);
}

applyDeviceDisplayPrefs();
enableTouchSwipeScroll();
updateTachoBtn();
updateTlBtn();
updateNotifBtn();
document.getElementById('tabClaude').classList.toggle('active', activeAgentTab === 'claude');
document.getElementById('tabCodex').classList.toggle('active', activeAgentTab === 'codex');

setInterval(() => {
  document.getElementById('clock').textContent = new Date().toLocaleTimeString(activeLanguage || undefined);
  updateCountdowns();
}, 1000);

connectLanguagePicker(poll);
poll();
setInterval(poll, 5000);
if ('serviceWorker' in navigator) {
  navigator.serviceWorker.register('/sw.js').catch(() => {});
}
</script>
</body>
</html>
"""
