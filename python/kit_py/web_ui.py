from __future__ import annotations

import base64
import hmac
import json
import os
import secrets
import socket
import subprocess
import sys
import tempfile
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict

from kit_py import __version__
from kit_py.auto_bootstrap import DEFAULT_DL_DIR
from kit_py.cli import HELP_BANNER

SESSION_TOKEN = secrets.token_urlsafe(32)
MAX_BODY_BYTES = 25 * 1024 * 1024
ALLOWED_OCR_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".pdf"}


def _clean_path_str(val: Any) -> str:
    return str(val or "").strip().strip('"').strip("'")


HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>KIT // WORKSTATION v3.0</title>
<style>
  :root {
    --bg: #09090b; --sidebar: #0e0e11; --surface: #141418; --surface-hover: #1c1c22;
    --input-bg: #09090b; --border: #26262c; --border-focus: #52525b; --text: #fafafa;
    --text-secondary: #a1a1aa; --text-muted: #71717a; --accent: #f4f4f5; --accent-fg: #09090b;
    --green: #10b981; --warn: #f59e0b; --danger: #ef4444; --mono: Consolas, 'JetBrains Mono', monospace;
    --sans: system-ui, -apple-system, sans-serif;
  }
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body { background: var(--bg); color: var(--text); font-family: var(--sans); font-size: 13.5px; line-height: 1.5; height: 100vh; display: flex; overflow: hidden; }
  aside { width: 266px; background: var(--sidebar); border-right: 1px solid var(--border); display: flex; flex-direction: column; flex-shrink: 0; user-select: none; }
  .brand-bar { height: 52px; padding: 0 16px; display: flex; align-items: center; justify-content: space-between; border-bottom: 1px solid var(--border); }
  .brand-title { font-family: var(--mono); font-weight: 700; font-size: 13px; letter-spacing: 0.08em; display: flex; align-items: center; gap: 8px; }
  .status-dot { width: 7px; height: 7px; border-radius: 50%; background: var(--green); box-shadow: 0 0 8px var(--green); }
  .version-tag { font-family: var(--mono); font-size: 11px; color: var(--green); background: rgba(16, 185, 129, 0.12); padding: 2px 7px; border-radius: 4px; border: 1px solid rgba(16, 185, 129, 0.35); }
  .search-box { padding: 10px 12px; border-bottom: 1px solid var(--border); }
  .search-box input { width: 100%; background: var(--input-bg); border: 1px solid var(--border); color: var(--text); padding: 6px 10px; border-radius: 5px; font-size: 12px; font-family: var(--mono); outline: none; }
  .nav-scroll { flex: 1; overflow-y: auto; padding: 8px; }
  .nav-group-label { font-family: var(--mono); font-size: 10px; text-transform: uppercase; color: var(--text-muted); padding: 10px 8px 4px; letter-spacing: 0.06em; }
  .nav-item { display: flex; align-items: center; justify-content: space-between; width: 100%; text-align: left; background: transparent; color: var(--text-secondary); border: none; padding: 6.5px 10px; border-radius: 5px; cursor: pointer; font-size: 12.8px; font-weight: 500; }
  .nav-item:hover { background: var(--surface); color: var(--text); }
  .nav-item.active { background: #1f1f26; color: var(--text); }
  .nav-cmd { font-family: var(--mono); font-size: 10.5px; color: var(--text-muted); }
  .sidebar-footer { padding: 10px 12px; border-top: 1px solid var(--border); display: flex; flex-direction: column; gap: 6px; }
  main { flex: 1; display: flex; flex-direction: column; overflow: hidden; }
  .topbar { height: 52px; border-bottom: 1px solid var(--border); padding: 0 24px; display: flex; align-items: center; justify-content: space-between; background: var(--sidebar); }
  .topbar-path { font-family: var(--mono); font-size: 12px; color: var(--text-secondary); }
  .workspace { flex: 1; overflow-y: auto; padding: 26px 32px; max-width: 1040px; }
  .panel { display: none; flex-direction: column; gap: 16px; }
  .panel.active { display: flex; }
  .panel-header { border-bottom: 1px solid var(--border); padding-bottom: 12px; }
  .panel-title { font-size: 18px; font-weight: 600; display: flex; align-items: center; gap: 10px; }
  .cmd-pill { font-family: var(--mono); font-size: 11px; background: var(--surface); color: var(--text-secondary); border: 1px solid var(--border); padding: 2px 8px; border-radius: 4px; }
  .panel-desc { color: var(--text-secondary); font-size: 13px; margin-top: 4px; }
  .card-box { background: var(--surface); border: 1px solid var(--border); border-radius: 6px; padding: 18px; display: flex; flex-direction: column; gap: 12px; }
  .field-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); gap: 12px; }
  label { display: block; font-size: 12px; font-weight: 500; color: var(--text-secondary); margin-bottom: 4px; }
  input[type="text"], input[type="password"], input[type="number"], select, textarea { width: 100%; background: var(--input-bg); border: 1px solid var(--border); color: var(--text); padding: 8px 11px; border-radius: 5px; font-size: 13px; outline: none; }
  .mono-input { font-family: var(--mono) !important; font-size: 12.5px !important; }
  .btn-row { display: flex; gap: 8px; align-items: center; flex-wrap: wrap; }
  button.btn { background: var(--accent); color: var(--accent-fg); border: 1px solid var(--accent); padding: 7px 14px; border-radius: 5px; font-size: 12.5px; font-weight: 600; cursor: pointer; }
  button.btn-ghost { background: #1a1a20; color: var(--text); border: 1px solid var(--border); }
  button.btn-danger { background: rgba(239, 68, 68, 0.14); color: #fca5a5; border: 1px solid rgba(239, 68, 68, 0.35); }
  .terminal-out { background: #060608; border: 1px solid var(--border); border-radius: 5px; padding: 12px 14px; font-family: var(--mono); font-size: 12px; color: #d4d4d8; white-space: pre-wrap; word-break: break-all; min-height: 90px; max-height: 360px; overflow-y: auto; }
  .metrics-row { display: grid; grid-template-columns: repeat(4, 1fr); gap: 10px; }
  .metric-cell { background: var(--input-bg); border: 1px solid var(--border); border-radius: 5px; padding: 10px 14px; }
  .metric-label { font-family: var(--mono); font-size: 10px; color: var(--text-muted); text-transform: uppercase; }
  .metric-val { font-family: var(--mono); font-size: 17px; font-weight: 700; color: var(--text); margin-top: 3px; }
  #toast { position: fixed; bottom: 18px; right: 22px; background: #18181b; color: var(--text); border: 1px solid #3f3f46; padding: 9px 14px; border-radius: 5px; font-family: var(--mono); font-size: 12px; display: none; z-index: 1000; }
</style>
</head>
<body>
  <aside>
    <div class="brand-bar"><div class="brand-title"><span class="status-dot"></span> KIT // STUDIO</div><span class="version-tag">v3.0</span></div>
    <div class="search-box"><input type="text" id="nav-filter" placeholder="Filter tools ( / )..." oninput="filterNav(this.value)"></div>
    <div class="nav-scroll" id="nav-list">
      <div class="nav-group-label">Active Defense</div>
      <button class="nav-item active" onclick="switchPanel('scan', this)"><span>Local PE Threat Scanner</span><span class="nav-cmd">scan</span></button>
      <button class="nav-item" onclick="switchPanel('net', this)"><span>Network & RAT Inspector</span><span class="nav-cmd">net</span></button>
      <button class="nav-item" onclick="switchPanel('startup', this)"><span>Startup Persistence Audit</span><span class="nav-cmd">startup</span></button>
      <button class="nav-item" onclick="switchPanel('watch', this)"><span>Game Watchdog</span><span class="nav-cmd">watch</span></button>
      <div class="nav-group-label">Gamer & Audio Pro</div>
      <button class="nav-item" onclick="switchPanel('boost', this)"><span>Game Mode Booster</span><span class="nav-cmd">boost</span></button>
      <button class="nav-item" onclick="switchPanel('compress', this)"><span>Discord 10MB Compressor</span><span class="nav-cmd">compress</span></button>
      <button class="nav-item" onclick="switchPanel('dl', this)"><span>Video Downloader</span><span class="nav-cmd">dl</span></button>
      <button class="nav-item" onclick="switchPanel('audio', this)"><span>Audio Ripper & Norm</span><span class="nav-cmd">audio</span></button>
      <div class="nav-group-label">Privacy & Vault</div>
      <button class="nav-item" onclick="switchPanel('pass', this)"><span>Password & Key Gen</span><span class="nav-cmd">pass</span></button>
      <button class="nav-item" onclick="switchPanel('crypt', this)"><span>AES-256 File Vault</span><span class="nav-cmd">encrypt</span></button>
      <button class="nav-item" onclick="switchPanel('meta', this)"><span>Metadata Inspector</span><span class="nav-cmd">meta</span></button>
      <button class="nav-item" onclick="switchPanel('shred', this)"><span>Secure File Shredder</span><span class="nav-cmd">shred</span></button>
      <div class="nav-group-label">Dev & System</div>
      <button class="nav-item" onclick="switchPanel('ports', this)"><span>Port & Server Killer</span><span class="nav-cmd">ports</span></button>
      <button class="nav-item" onclick="switchPanel('ns', this)"><span>Speed Benchmark</span><span class="nav-cmd">ns</span></button>
      <button class="nav-item" onclick="switchPanel('help', this)"><span>Command Reference</span><span class="nav-cmd">help</span></button>
    </div>
    <div class="sidebar-footer">
      <button class="btn" style="width:100%;" onclick="launchDesktopApp('mixer')">🎛 Open Audio Matrix Pro</button>
      <button class="btn btn-ghost" style="width:100%;" onclick="openDownloads()">Open Downloads Dir</button>
    </div>
  </aside>
  <main>
    <div class="topbar"><div class="topbar-path" id="breadcrumb">kit / scan</div><div class="topbar-path">KIT WORKSTATION v3.0.0 // 127.0.0.1</div></div>
    <div class="workspace">
      <section class="panel active" id="panel-scan">
        <div class="panel-header"><div class="panel-title">Local PE Binary & DFA Threat Scanner <span class="cmd-pill">kit scan</span></div></div>
        <div class="card-box">
          <div class="field-grid">
            <div style="grid-column: span 2;"><label>Target Path</label><input type="text" id="scan-path" class="mono-input" value="D:\kit"></div>
            <div><label>Mode</label><select id="scan-cache"><option value="1" selected>Incremental Cache</option><option value="0">Force Deep Re-Scan</option></select></div>
          </div>
          <div class="btn-row"><button class="btn" onclick="runScan()">Execute Local Scan</button></div>
          <div class="terminal-out" id="scan-out">Ready.</div>
        </div>
      </section>

      <section class="panel" id="panel-net">
        <div class="panel-header"><div class="panel-title">Live Network & RAT Connection Inspector <span class="cmd-pill">kit net</span></div><div class="panel-desc">Inspect active outbound sockets, catch hidden stealers/miners, kill PIDs, or block IPs in Windows Firewall.</div></div>
        <div class="card-box">
          <div class="btn-row">
            <button class="btn" onclick="runNet()">Scan Active Connections</button>
            <input type="number" id="net-kill-pid" class="mono-input" placeholder="PID to kill" style="width:130px;">
            <button class="btn btn-danger" onclick="killNetPid()">Kill PID</button>
            <input type="text" id="net-block-ip" class="mono-input" placeholder="IP to block" style="width:150px;">
            <button class="btn btn-danger" onclick="blockNetIp()">Block IP</button>
          </div>
          <div class="terminal-out" id="net-out">Click "Scan Active Connections" to inspect live sockets.</div>
        </div>
      </section>

      <section class="panel" id="panel-startup">
        <div class="panel-header"><div class="panel-title">Windows Startup & Persistence Auditor <span class="cmd-pill">kit startup</span></div><div class="panel-desc">Audits HKCU/HKLM Registry Run keys and Startup folders for hidden malware persistence.</div></div>
        <div class="card-box">
          <div class="btn-row"><button class="btn" onclick="runStartup()">Audit Startup Entries</button></div>
          <div class="terminal-out" id="startup-out">Ready.</div>
        </div>
      </section>

      <section class="panel" id="panel-watch">
        <div class="panel-header"><div class="panel-title">Game Watchdog & Stealth Miner Hunter <span class="cmd-pill">kit watch</span></div></div>
        <div class="card-box">
          <div class="btn-row"><button class="btn" onclick="pollWatch()">Snapshot Background Processes</button></div>
          <div class="terminal-out" id="watch-out">Ready.</div>
        </div>
      </section>

      <section class="panel" id="panel-boost">
        <div class="panel-header"><div class="panel-title">1-Click Game Mode Booster <span class="cmd-pill">kit boost</span></div><div class="panel-desc">Activates Ultimate/High Performance power plan, flushes DNS, and trims background RAM working sets.</div></div>
        <div class="card-box">
          <div class="btn-row">
            <button class="btn" onclick="runBoost(false)">⚡ Activate Game Mode Boost</button>
            <button class="btn btn-ghost" onclick="runBoost(true)">Restore Normal Power Plan</button>
          </div>
          <div class="terminal-out" id="boost-out">Ready.</div>
        </div>
      </section>

      <section class="panel" id="panel-compress">
        <div class="panel-header"><div class="panel-title">Discord 10MB Smart Video Compressor <span class="cmd-pill">kit compress</span></div><div class="panel-desc">Automatically computes exact H.264/AAC bitrates to shrink any gameplay clip under 9.5 MB.</div></div>
        <div class="card-box">
          <div class="field-grid">
            <div style="grid-column: span 2;"><label>Input Video File Path</label><input type="text" id="comp-path" class="mono-input" placeholder="D:\Clips\highlight.mp4"></div>
            <div><label>Target Size (MB)</label><input type="number" id="comp-mb" class="mono-input" value="9.5" step="0.5" min="1" max="500"></div>
          </div>
          <div class="btn-row"><button class="btn" onclick="runCompress()">Compress Video</button></div>
          <div class="terminal-out" id="comp-out">Ready.</div>
        </div>
      </section>

      <section class="panel" id="panel-dl">
        <div class="panel-header"><div class="panel-title">Video Downloader <span class="cmd-pill">kit dl</span></div></div>
        <div class="card-box">
          <div><label>URL</label><input type="text" id="dl-url" class="mono-input" placeholder="https://..."></div>
          <div class="btn-row"><button class="btn" onclick="runDl()">Download</button></div>
          <div class="terminal-out" id="dl-out">Ready.</div>
        </div>
      </section>

      <section class="panel" id="panel-audio">
        <div class="panel-header"><div class="panel-title">Audio Ripper & Normalizer <span class="cmd-pill">kit audio</span></div></div>
        <div class="card-box">
          <div><label>Source File or URL</label><input type="text" id="audio-src" class="mono-input"></div>
          <div class="btn-row"><button class="btn" onclick="runAudio()">Extract Audio</button></div>
          <div class="terminal-out" id="audio-out">Ready.</div>
        </div>
      </section>

      <section class="panel" id="panel-pass">
        <div class="panel-header"><div class="panel-title">CSPRNG Password Generator <span class="cmd-pill">kit pass</span></div></div>
        <div class="card-box">
          <div class="btn-row"><button class="btn" onclick="runPass()">Generate 24-Char Passwords</button></div>
          <div class="terminal-out" id="pass-out">Ready.</div>
        </div>
      </section>

      <section class="panel" id="panel-crypt">
        <div class="panel-header"><div class="panel-title">AES-256-GCM File Vault <span class="cmd-pill">kit encrypt / decrypt</span></div></div>
        <div class="card-box">
          <div class="field-grid">
            <div><label>Mode</label><select id="crypt-op"><option value="encrypt">Encrypt</option><option value="decrypt">Decrypt</option></select></div>
            <div><label>File Path</label><input type="text" id="crypt-path" class="mono-input"></div>
            <div><label>Passphrase</label><input type="password" id="crypt-pw" class="mono-input"></div>
          </div>
          <div class="btn-row"><button class="btn" onclick="runCrypt()">Run Vault</button></div>
          <div class="terminal-out" id="crypt-out">Ready.</div>
        </div>
      </section>

      <section class="panel" id="panel-meta">
        <div class="panel-header"><div class="panel-title">Metadata Inspector & Scrubber <span class="cmd-pill">kit meta</span></div></div>
        <div class="card-box">
          <div><label>File Path</label><input type="text" id="meta-path" class="mono-input"></div>
          <div class="btn-row"><button class="btn" onclick="runMeta(false)">Inspect</button><button class="btn btn-ghost" onclick="runMeta(true)">Strip Metadata</button></div>
          <div class="terminal-out" id="meta-out">Ready.</div>
        </div>
      </section>

      <section class="panel" id="panel-shred">
        <div class="panel-header"><div class="panel-title">Secure File Shredder <span class="cmd-pill">kit shred</span></div></div>
        <div class="card-box">
          <div><label>File Path</label><input type="text" id="shred-path" class="mono-input"></div>
          <div class="btn-row"><button class="btn btn-danger" onclick="runShred()">Permanently Shred</button></div>
          <div class="terminal-out" id="shred-out">WARNING: Irreversible.</div>
        </div>
      </section>

      <section class="panel" id="panel-ports">
        <div class="panel-header"><div class="panel-title">Local Port & Dev Server Killer <span class="cmd-pill">kit ports</span></div></div>
        <div class="card-box">
          <div class="btn-row">
            <button class="btn" onclick="runPorts()">Scan Listening Ports</button>
            <input type="number" id="port-kill-num" class="mono-input" placeholder="Port #" style="width:120px;">
            <button class="btn btn-danger" onclick="killPortNum()">Kill Port</button>
          </div>
          <div class="terminal-out" id="ports-out">Ready.</div>
        </div>
      </section>

      <section class="panel" id="panel-ns">
        <div class="panel-header"><div class="panel-title">Network Speed Benchmark <span class="cmd-pill">kit ns</span></div></div>
        <div class="card-box">
          <div class="btn-row"><button class="btn" onclick="runNs()">Run Speed Benchmark</button></div>
          <div class="terminal-out" id="ns-out">Idle.</div>
        </div>
      </section>

      <section class="panel" id="panel-help">
        <div class="panel-header"><div class="panel-title">Kit v3.0.0 Command Reference <span class="cmd-pill">kit help</span></div></div>
        <div class="card-box"><div class="terminal-out" style="max-height:540px;">__KIT_HELP_BANNER__</div></div>
      </section>
    </div>
  </main>
  <div id="toast"></div>
<script>
const KIT_TOKEN = "__KIT_SESSION_TOKEN__";
function showToast(m) { const t = document.getElementById('toast'); t.textContent = m; t.style.display = 'block'; clearTimeout(window._tt); window._tt = setTimeout(() => t.style.display = 'none', 2500); }
function switchPanel(id, btn) {
  document.querySelectorAll('.panel').forEach(p => p.classList.remove('active'));
  document.querySelectorAll('.nav-item').forEach(b => b.classList.remove('active'));
  const el = document.getElementById('panel-' + id); if (el) el.classList.add('active');
  if (btn) btn.classList.add('active');
  document.getElementById('breadcrumb').textContent = 'kit / ' + id;
}
function filterNav(q) {
  const s = q.toLowerCase().trim();
  document.querySelectorAll('#nav-list .nav-item').forEach(b => { b.style.display = b.textContent.toLowerCase().includes(s) ? 'flex' : 'none'; });
}
document.addEventListener('keydown', e => { if (e.key === '/' && document.activeElement.tagName !== 'INPUT') { e.preventDefault(); document.getElementById('nav-filter').focus(); } });
async function api(path, body) {
  const r = await fetch(path, { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-Kit-Token': KIT_TOKEN }, body: JSON.stringify(body || {}) });
  return await r.json();
}
async function openDownloads() { await api('/api/open-downloads', {}); showToast('Opened downloads folder'); }
async function launchDesktopApp(app) { await api('/api/launch-desktop', { app }); showToast('Launched ' + app); }
async function runScan() {
  const out = document.getElementById('scan-out'); out.textContent = 'Scanning...';
  const d = await api('/api/scan', { path: document.getElementById('scan-path').value, use_cache: document.getElementById('scan-cache').value === '1' });
  out.textContent = d.error ? ('Error: ' + d.error) : JSON.stringify({ engine: d.engine, scanned: d.total_scanned, cached: d.cached_hits, clean: d.clean, suspicious: d.suspicious, malicious: d.malicious, flagged: (d.results || []).filter(r => r.status !== 'CLEAN') }, null, 2);
}
async function runNet() {
  const out = document.getElementById('net-out'); out.textContent = 'Inspecting active sockets...';
  const d = await api('/api/net', {});
  if (d.error) { out.textContent = 'Error: ' + d.error; return; }
  const lines = ['Active Outbound: ' + d.total_active + ' | Suspicious: ' + d.suspicious_count, ''];
  (d.connections || []).slice(0, 35).forEach(c => lines.push(String(c.pid).padEnd(7) + ' | ' + c.name.padEnd(20) + ' | ' + c.remote.padEnd(22) + ' | ' + (c.flags.length ? '[!] ' + c.flags.join(',') + ' ' : '') + c.exe));
  out.textContent = lines.join('\n');
}
async function killNetPid() {
  const pid = parseInt(document.getElementById('net-kill-pid').value); if (!pid) return;
  const d = await api('/api/net-kill', { pid }); showToast(d.error || 'Killed PID ' + pid); runNet();
}
async function blockNetIp() {
  const ip = document.getElementById('net-block-ip').value.trim(); if (!ip) return;
  const d = await api('/api/net-block', { ip }); showToast(d.error || 'Blocked ' + ip);
}
async function runStartup() {
  const out = document.getElementById('startup-out'); out.textContent = 'Auditing Registry & Startup folders...';
  const d = await api('/api/startup', {});
  if (d.error) { out.textContent = 'Error: ' + d.error; return; }
  const lines = ['Total Entries: ' + d.total_entries + ' | Suspicious: ' + d.suspicious_count, ''];
  (d.entries || []).forEach(e => lines.push((e.suspicious ? '[SUSPICIOUS] ' : '[OK]         ') + '[' + e.source + '] ' + e.name + ' -> ' + e.command));
  out.textContent = lines.join('\n');
}
async function pollWatch() {
  const out = document.getElementById('watch-out'); out.textContent = 'Sampling...';
  const d = await api('/api/watch-snapshot', {});
  out.textContent = d.error ? ('Error: ' + d.error) : (d.processes || []).map(p => String(p.pid).padEnd(7) + ' | ' + p.cpu_percent + '% | ' + p.mem_mb + 'MB | ' + p.name).join('\n');
}
async function runBoost(restore) {
  const out = document.getElementById('boost-out'); out.textContent = restore ? 'Restoring...' : 'Activating Game Mode Boost...';
  const d = await api('/api/boost', { restore });
  out.textContent = d.error ? ('Error: ' + d.error) : (d.actions || []).join('\n');
}
async function runCompress() {
  const out = document.getElementById('comp-out'); out.textContent = 'Compressing video via FFmpeg...';
  const d = await api('/api/compress', { path: document.getElementById('comp-path').value, size_mb: parseFloat(document.getElementById('comp-mb').value) || 9.5 });
  out.textContent = d.error ? ('Error: ' + d.error) : ('Saved (' + d.final_mb + ' MB): ' + d.output);
}
async function runPorts() {
  const out = document.getElementById('ports-out'); out.textContent = 'Scanning ports...';
  const d = await api('/api/ports', {});
  out.textContent = d.error ? ('Error: ' + d.error) : (d.ports || []).map(p => String(p.port).padEnd(7) + ' | PID ' + String(p.pid).padEnd(7) + ' | ' + p.ip.padEnd(16) + ' | ' + p.process).join('\n');
}
async function killPortNum() {
  const port = parseInt(document.getElementById('port-kill-num').value); if (!port) return;
  const d = await api('/api/ports-kill', { port }); showToast(d.error || 'Killed port ' + port); runPorts();
}
async function runDl() { const d = await api('/api/dl', { url: document.getElementById('dl-url').value }); document.getElementById('dl-out').textContent = JSON.stringify(d, null, 2); }
async function runAudio() { const d = await api('/api/audio', { source: document.getElementById('audio-src').value }); document.getElementById('audio-out').textContent = JSON.stringify(d, null, 2); }
async function runPass() { const d = await api('/api/pass', { length: 24, count: 5 }); document.getElementById('pass-out').textContent = d.error || d.items.join('\n'); }
async function runCrypt() { const d = await api('/api/crypt', { mode: document.getElementById('crypt-op').value, path: document.getElementById('crypt-path').value, password: document.getElementById('crypt-pw').value }); document.getElementById('crypt-out').textContent = d.error || ('Output: ' + d.output); }
async function runMeta(strip) { const d = await api('/api/meta', { path: document.getElementById('meta-path').value, strip }); document.getElementById('meta-out').textContent = JSON.stringify(d, null, 2); }
async function runShred() { const p = document.getElementById('shred-path').value; if (!confirm('Destroy ' + p + '?')) return; const d = await api('/api/shred', { path: p, passes: 3 }); document.getElementById('shred-out').textContent = JSON.stringify(d, null, 2); }
async function runNs() { document.getElementById('ns-out').textContent = 'Running benchmark...'; const d = await api('/api/ns', { size_mb: 10 }); document.getElementById('ns-out').textContent = JSON.stringify(d, null, 2); }
</script>
</body>
</html>"""

_HTML_BYTES = (
    HTML_TEMPLATE.replace("__KIT_SESSION_TOKEN__", SESSION_TOKEN)
    .replace("__KIT_HELP_BANNER__", HELP_BANNER.strip())
    .encode("utf-8")
)


def is_authorized_request(headers: Any, server_port: int) -> tuple[bool, str]:
    host = (headers.get("Host") or "").lower().strip()
    allowed_hosts = {f"127.0.0.1:{server_port}", f"localhost:{server_port}", "127.0.0.1", "localhost"}
    if host not in allowed_hosts:
        return False, "Forbidden Host header."
    origin = (headers.get("Origin") or "").lower().strip()
    if origin and origin not in {f"http://127.0.0.1:{server_port}", f"http://localhost:{server_port}"}:
        return False, "Forbidden Cross-Origin request."
    provided_token = headers.get("X-Kit-Token") or ""
    if not hmac.compare_digest(provided_token, SESSION_TOKEN):
        return False, "Missing or invalid X-Kit-Token."
    return True, "ok"


class ReusableThreadingHTTPServer(ThreadingHTTPServer):
    allow_reuse_address = True


class KitUiHandler(BaseHTTPRequestHandler):
    def log_message(self, format: str, *args: Any) -> None:
        pass

    def _add_security_headers(self) -> None:
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cache-Control", "no-store, no-cache, must-revalidate, max-age=0")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; script-src 'self' 'unsafe-inline';",
        )

    def _send_json(self, data: Dict[str, Any], status: int = 200) -> None:
        raw = json.dumps(data).encode("utf-8")
        self.send_response(status)
        self._add_security_headers()
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self) -> None:
        if self.path not in {"/", "/index.html"}:
            self._send_json({"error": "Not found"}, status=404)
            return
        self.send_response(200)
        self._add_security_headers()
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(_HTML_BYTES)))
        self.end_headers()
        self.wfile.write(_HTML_BYTES)

    def do_POST(self) -> None:
        ok, reason = is_authorized_request(self.headers, self.server.server_port)
        if not ok:
            self._send_json({"error": reason}, status=403)
            return
        length = int(self.headers.get("Content-Length", "0"))
        if length > MAX_BODY_BYTES:
            self._send_json({"error": "Payload exceeds 25 MB limit."}, status=413)
            return
        body = json.loads(self.rfile.read(length).decode("utf-8") or "{}")
        try:
            if self.path == "/api/open-downloads":
                DEFAULT_DL_DIR.mkdir(parents=True, exist_ok=True)
                if os.name == "nt":
                    subprocess.Popen(["explorer", str(DEFAULT_DL_DIR.resolve())])
                self._send_json({"ok": True})
            elif self.path == "/api/launch-desktop":
                app = str(body.get("app", "mixer"))
                if app not in {"mixer", "launcher"}:
                    raise ValueError("Invalid desktop app.")
                subprocess.Popen([sys.executable, "-m", "kit_py.cli", app])
                self._send_json({"ok": True})
            elif self.path == "/api/scan":
                from kit_py.scanner import scan_target
                res = scan_target(target_path=Path(_clean_path_str(body.get("path", ""))), as_json=True, use_cache=bool(body.get("use_cache", True)))
                self._send_json(res)
            elif self.path == "/api/net":
                from kit_py.defense_tools import inspect_network_connections
                self._send_json(inspect_network_connections(as_json=True))
            elif self.path == "/api/net-kill":
                from kit_py.defense_tools import kill_process_by_pid
                kill_process_by_pid(int(body["pid"]))
                self._send_json({"ok": True})
            elif self.path == "/api/net-block":
                from kit_py.defense_tools import block_ip_firewall
                block_ip_firewall(str(body["ip"]))
                self._send_json({"ok": True})
            elif self.path == "/api/startup":
                from kit_py.defense_tools import audit_startup_persistence
                self._send_json(audit_startup_persistence(as_json=True))
            elif self.path == "/api/watch-snapshot":
                from kit_py.game_watch import snapshot_processes_native
                procs = snapshot_processes_native()
                sorted_p = sorted(procs, key=lambda x: (x["cpu_percent"], x["mem_mb"]), reverse=True)
                self._send_json({"processes": sorted_p[:25]})
            elif self.path == "/api/boost":
                from kit_py.gamer_tools import run_game_boost
                self._send_json(run_game_boost(restore=bool(body.get("restore", False))))
            elif self.path == "/api/compress":
                from kit_py.gamer_tools import compress_video_for_discord
                res = compress_video_for_discord(Path(_clean_path_str(body.get("path", ""))), target_mb=float(body.get("size_mb", 9.5)))
                self._send_json(res)
            elif self.path == "/api/ports":
                from kit_py.dev_tools import list_listening_ports
                self._send_json(list_listening_ports(as_json=True))
            elif self.path == "/api/ports-kill":
                from kit_py.dev_tools import kill_port
                killed = kill_port(int(body["port"]))
                self._send_json({"killed": killed})
            elif self.path == "/api/dl":
                from kit_py.media_dl import download_url
                self._send_json(download_url(url=_clean_path_str(body.get("url", "")), open_folder=True))
            elif self.path == "/api/audio":
                from kit_py.audio_tools import run_audio_extract
                self._send_json(run_audio_extract(source=_clean_path_str(body.get("source", ""))))
            elif self.path == "/api/pass":
                from kit_py.security_tools import generate_passwords
                self._send_json(generate_passwords(length=int(body.get("length", 24)), count=int(body.get("count", 5))))
            elif self.path == "/api/crypt":
                from kit_py.security_tools import decrypt_file, encrypt_file
                t = Path(_clean_path_str(body.get("path", "")))
                pw = str(body.get("password", ""))
                out_p = decrypt_file(t, password=pw) if body.get("mode") == "decrypt" else encrypt_file(t, password=pw)
                self._send_json({"output": str(out_p)})
            elif self.path == "/api/meta":
                from kit_py.meta_tools import inspect_or_strip_meta
                self._send_json(inspect_or_strip_meta(input_path=Path(_clean_path_str(body.get("path", ""))), strip=bool(body.get("strip", False)), as_json=True))
            elif self.path == "/api/shred":
                from kit_py.security_tools import shred_file
                self._send_json(shred_file(target_path=Path(_clean_path_str(body.get("path", ""))), passes=int(body.get("passes", 3))))
            elif self.path == "/api/ns":
                from kit_py.net_speed import run_speedtest
                self._send_json(run_speedtest(size_mb=int(body.get("size_mb", 10)), as_json=True))
            else:
                self._send_json({"error": "Unknown endpoint"}, status=404)
        except Exception as exc:
            self._send_json({"error": str(exc)}, status=400)


def find_available_port(preferred: int = 8420) -> int:
    for candidate in range(preferred, preferred + 15):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            if s.connect_ex(("127.0.0.1", candidate)) != 0:
                return candidate
    return preferred


def launch_ui(port: int = 8420, open_browser: bool = True) -> None:
    actual_port = find_available_port(port)
    url = f"http://127.0.0.1:{actual_port}"
    server = ReusableThreadingHTTPServer(("127.0.0.1", actual_port), KitUiHandler)
    print(f"KIT // STUDIO v{__version__} running at: {url}")
    print("Press Ctrl+C in this terminal to stop the server.")
    if open_browser:
        threading.Timer(0.4, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down Kit Workstation.")
        server.server_close()
