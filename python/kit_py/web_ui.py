from __future__ import annotations

import base64
import hmac
import json
import os
import secrets
import socket
import subprocess
import tempfile
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict

from kit_py.audio_tools import run_audio_extract, run_silence_strip
from kit_py.auto_bootstrap import DEFAULT_DL_DIR
from kit_py.cli import HELP_BANNER
from kit_py.game_watch import snapshot_processes_native
from kit_py.media_dl import download_url
from kit_py.meta_tools import inspect_or_strip_meta
from kit_py.native_fallback import run_encode
from kit_py.net_speed import run_speedtest
from kit_py.qr_tools import render_qr
from kit_py.scanner import clear_scan_cache, scan_target
from kit_py.security_tools import decrypt_file, encrypt_file, generate_passwords, shred_file
from kit_py.textract_tools import run_textract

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
<title>KIT // WORKSTATION v2.0</title>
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
  aside { width: 262px; background: var(--sidebar); border-right: 1px solid var(--border); display: flex; flex-direction: column; flex-shrink: 0; user-select: none; }
  .brand-bar { height: 52px; padding: 0 16px; display: flex; align-items: center; justify-content: space-between; border-bottom: 1px solid var(--border); }
  .brand-title { font-family: var(--mono); font-weight: 700; font-size: 13px; letter-spacing: 0.08em; display: flex; align-items: center; gap: 8px; }
  .status-dot { width: 7px; height: 7px; border-radius: 50%; background: var(--green); box-shadow: 0 0 8px var(--green); }
  .version-tag { font-family: var(--mono); font-size: 11px; color: var(--green); background: rgba(16, 185, 129, 0.1); padding: 2px 7px; border-radius: 4px; border: 1px solid rgba(16, 185, 129, 0.3); }
  .search-box { padding: 10px 12px; border-bottom: 1px solid var(--border); }
  .search-box input { width: 100%; background: var(--input-bg); border: 1px solid var(--border); color: var(--text); padding: 6px 10px; border-radius: 5px; font-size: 12px; font-family: var(--mono); outline: none; }
  .search-box input:focus { border-color: var(--border-focus); }
  .nav-scroll { flex: 1; overflow-y: auto; padding: 10px 8px; }
  .nav-group-label { font-family: var(--mono); font-size: 10.5px; text-transform: uppercase; color: var(--text-muted); padding: 10px 8px 4px; letter-spacing: 0.05em; }
  .nav-item { display: flex; align-items: center; justify-content: space-between; width: 100%; text-align: left; background: transparent; color: var(--text-secondary); border: none; padding: 7px 10px; border-radius: 5px; cursor: pointer; font-size: 13px; font-weight: 500; transition: background 0.12s; }
  .nav-item:hover { background: var(--surface); color: var(--text); }
  .nav-item.active { background: #1f1f26; color: var(--text); }
  .nav-cmd { font-family: var(--mono); font-size: 11px; color: var(--text-muted); }
  .sidebar-footer { padding: 12px; border-top: 1px solid var(--border); display: flex; flex-direction: column; gap: 6px; }
  main { flex: 1; display: flex; flex-direction: column; overflow: hidden; }
  .topbar { height: 52px; border-bottom: 1px solid var(--border); padding: 0 24px; display: flex; align-items: center; justify-content: space-between; background: var(--sidebar); }
  .topbar-path { font-family: var(--mono); font-size: 12px; color: var(--text-secondary); }
  .workspace { flex: 1; overflow-y: auto; padding: 28px 32px; max-width: 1020px; }
  .panel { display: none; flex-direction: column; gap: 18px; }
  .panel.active { display: flex; }
  .panel-header { border-bottom: 1px solid var(--border); padding-bottom: 14px; }
  .panel-title { font-size: 18px; font-weight: 600; display: flex; align-items: center; gap: 10px; }
  .cmd-pill { font-family: var(--mono); font-size: 11.5px; font-weight: 500; background: var(--surface); color: var(--text-secondary); border: 1px solid var(--border); padding: 2px 8px; border-radius: 4px; }
  .panel-desc { color: var(--text-secondary); font-size: 13px; margin-top: 4px; }
  .card-box { background: var(--surface); border: 1px solid var(--border); border-radius: 6px; padding: 18px; display: flex; flex-direction: column; gap: 14px; }
  .field-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); gap: 12px; }
  label { display: block; font-size: 12px; font-weight: 500; color: var(--text-secondary); margin-bottom: 5px; }
  input[type="text"], input[type="password"], input[type="number"], select, textarea { width: 100%; background: var(--input-bg); border: 1px solid var(--border); color: var(--text); padding: 8px 11px; border-radius: 5px; font-size: 13px; outline: none; }
  input:focus, select:focus, textarea:focus { border-color: var(--border-focus); }
  .mono-input { font-family: var(--mono) !important; font-size: 12.5px !important; }
  .btn-row { display: flex; gap: 8px; align-items: center; flex-wrap: wrap; }
  button.btn { background: var(--accent); color: var(--accent-fg); border: 1px solid var(--accent); padding: 7px 14px; border-radius: 5px; font-size: 12.5px; font-weight: 600; cursor: pointer; }
  button.btn:disabled { opacity: 0.45; cursor: not-allowed; }
  button.btn-ghost { background: #1a1a20; color: var(--text); border: 1px solid var(--border); }
  button.btn-ghost:hover { background: var(--surface-hover); }
  button.btn-danger { background: rgba(239, 68, 68, 0.14); color: #fca5a5; border: 1px solid rgba(239, 68, 68, 0.35); }
  .terminal-out { background: #060608; border: 1px solid var(--border); border-radius: 5px; padding: 12px 14px; font-family: var(--mono); font-size: 12px; color: #d4d4d8; white-space: pre-wrap; word-break: break-all; min-height: 90px; max-height: 340px; overflow-y: auto; }
  .metrics-row { display: grid; grid-template-columns: repeat(4, 1fr); gap: 10px; }
  .metric-cell { background: var(--input-bg); border: 1px solid var(--border); border-radius: 5px; padding: 11px 14px; }
  .metric-label { font-family: var(--mono); font-size: 10.5px; color: var(--text-muted); text-transform: uppercase; }
  .metric-val { font-family: var(--mono); font-size: 18px; font-weight: 700; color: var(--text); margin-top: 3px; }
  #toast { position: fixed; bottom: 18px; right: 22px; background: #18181b; color: var(--text); border: 1px solid #3f3f46; padding: 9px 14px; border-radius: 5px; font-family: var(--mono); font-size: 12px; display: none; z-index: 1000; }
</style>
</head>
<body>
  <aside>
    <div class="brand-bar"><div class="brand-title"><span class="status-dot"></span> KIT // STUDIO</div><span class="version-tag">v2.0</span></div>
    <div class="search-box"><input type="text" id="nav-filter" placeholder="Filter tools ( / )..." oninput="filterNav(this.value)"></div>
    <div class="nav-scroll" id="nav-list">
      <div class="nav-group-label">Threat & Security</div>
      <button class="nav-item active" onclick="switchPanel('scan', this)"><span>Local PE Threat Scanner</span><span class="nav-cmd">scan</span></button>
      <button class="nav-item" onclick="switchPanel('watch', this)"><span>Game Watchdog & Miner Hunter</span><span class="nav-cmd">watch</span></button>
      <button class="nav-item" onclick="switchPanel('pass', this)"><span>Password & Key Gen</span><span class="nav-cmd">pass</span></button>
      <button class="nav-item" onclick="switchPanel('crypt', this)"><span>AES-256 File Vault</span><span class="nav-cmd">encrypt</span></button>
      <button class="nav-item" onclick="switchPanel('meta', this)"><span>Metadata Inspector</span><span class="nav-cmd">meta</span></button>
      <button class="nav-item" onclick="switchPanel('shred', this)"><span>Secure File Shredder</span><span class="nav-cmd">shred</span></button>
      <div class="nav-group-label">Media & Audio</div>
      <button class="nav-item" onclick="switchPanel('dl', this)"><span>Video Downloader</span><span class="nav-cmd">dl</span></button>
      <button class="nav-item" onclick="switchPanel('audio', this)"><span>Audio Ripper & Norm</span><span class="nav-cmd">audio</span></button>
      <button class="nav-item" onclick="switchPanel('silence', this)"><span>Silence Trimmer</span><span class="nav-cmd">silence</span></button>
      <div class="nav-group-label">Documents & OCR</div>
      <button class="nav-item" onclick="switchPanel('textract', this)"><span>OCR & PDF Textract</span><span class="nav-cmd">textract</span></button>
      <div class="nav-group-label">Network & Dev</div>
      <button class="nav-item" onclick="switchPanel('ns', this)"><span>Speed Benchmark</span><span class="nav-cmd">ns</span></button>
      <button class="nav-item" onclick="switchPanel('qr', this)"><span>QR & Encoding</span><span class="nav-cmd">qr/enc</span></button>
      <button class="nav-item" onclick="switchPanel('help', this)"><span>Command Reference</span><span class="nav-cmd">help</span></button>
    </div>
    <div class="sidebar-footer"><button class="btn btn-ghost" style="width:100%;" onclick="openDownloads()">Open Downloads Dir</button></div>
  </aside>
  <main>
    <div class="topbar"><div class="topbar-path" id="breadcrumb">kit / scan</div><div class="topbar-path">LOCAL ENGINE v2.0 // 127.0.0.1</div></div>
    <div class="workspace">
      <section class="panel active" id="panel-scan">
        <div class="panel-header">
          <div class="panel-title">Local PE Binary & Heuristic Threat Scanner <span class="cmd-pill">kit scan</span></div>
          <div class="panel-desc">100% offline PE header dissection (RWX sections, UPX/VMProtect packers, Win32 API clusters), magic-byte spoofing, single-pass DFA rules & stratified entropy.</div>
        </div>
        <div class="card-box">
          <div class="metrics-row">
            <div class="metric-cell"><div class="metric-label">Scanned / Cached</div><div class="metric-val" id="sc-count">0 / 0</div></div>
            <div class="metric-cell"><div class="metric-label">Throughput</div><div class="metric-val" id="sc-speed">-- MB/s</div></div>
            <div class="metric-cell"><div class="metric-label">Suspicious</div><div class="metric-val" id="sc-susp">0</div></div>
            <div class="metric-cell"><div class="metric-label">Malicious</div><div class="metric-val" id="sc-mal">0</div></div>
          </div>
          <div class="field-grid">
            <div style="grid-column: span 2;"><label>Target File or Folder Path</label><input type="text" id="scan-path" class="mono-input" value="D:\kit" placeholder="D:\Downloads or D:\file.exe"></div>
            <div><label>Scan Mode</label><select id="scan-cache"><option value="1" selected>Incremental Cache (Fastest)</option><option value="0">Force Full Deep Re-Scan (--no-cache)</option></select></div>
          </div>
          <div class="btn-row">
            <button class="btn" id="scan-btn" onclick="runScan()">Execute Local Threat Scan</button>
            <button class="btn btn-ghost" onclick="clearScanCache()">Clear Scan Cache</button>
          </div>
          <div class="terminal-out" id="scan-out">Ready. Engine v2.0-local-pe active.</div>
        </div>
      </section>

      <section class="panel" id="panel-watch">
        <div class="panel-header">
          <div class="panel-title">Game Watchdog & Anti-Evasion Stealth Miner Hunter <span class="cmd-pill">kit watch</span></div>
          <div class="panel-desc">Continuously samples background processes without opening Task Manager, catching evasive miners and inspecting suspicious binaries with the PE engine.</div>
        </div>
        <div class="card-box">
          <div class="metrics-row">
            <div class="metric-cell"><div class="metric-label">Watchdog Status</div><div class="metric-val" id="wt-status">IDLE</div></div>
            <div class="metric-cell"><div class="metric-label">Active Processes</div><div class="metric-val" id="wt-procs">--</div></div>
            <div class="metric-cell"><div class="metric-label">Peak CPU Hog</div><div class="metric-val" id="wt-top">--</div></div>
            <div class="metric-cell"><div class="metric-label">Anomalies Flagged</div><div class="metric-val" id="wt-alerts">0</div></div>
          </div>
          <div class="field-grid">
            <div><label>CPU Alert Threshold (%)</label><input type="number" id="wt-thresh" class="mono-input" value="15" min="1" max="100"></div>
            <div><label>Poll Interval (seconds)</label><input type="number" id="wt-interval" class="mono-input" value="2" min="1" max="30"></div>
          </div>
          <div class="btn-row">
            <button class="btn" id="wt-live-btn" onclick="toggleLiveWatch()">Start Live Watchdog</button>
            <button class="btn btn-ghost" onclick="pollWatchOnce()">Snapshot Once</button>
            <button class="btn btn-ghost" onclick="openDownloads()">Open CSV Logs Folder</button>
          </div>
          <div class="terminal-out" id="watch-out">Click "Start Live Watchdog" before launching your game, or "Snapshot Once" for an immediate inspection.</div>
        </div>
      </section>

      <section class="panel" id="panel-pass">
        <div class="panel-header"><div class="panel-title">CSPRNG Password & Passphrase Generator <span class="cmd-pill">kit pass</span></div><div class="panel-desc">Cryptographically secure credentials generated from OS urandom entropy.</div></div>
        <div class="card-box">
          <div class="field-grid">
            <div><label>Mode</label><select id="pass-mode"><option value="pw" selected>Random Password</option><option value="phrase">Multi-Word Passphrase</option></select></div>
            <div><label>Password Length / Words</label><input type="number" id="pass-len" class="mono-input" value="24" min="4" max="128"></div>
            <div><label>Batch Count</label><input type="number" id="pass-count" class="mono-input" value="5" min="1" max="50"></div>
            <div><label>Character Set</label><select id="pass-sym"><option value="1" selected>Include Symbols (!@#$)</option><option value="0">Alphanumeric Only</option></select></div>
          </div>
          <div class="btn-row"><button class="btn" onclick="runPass()">Generate Credentials</button><button class="btn btn-ghost" onclick="copyText('pass-out')">Copy Output</button></div>
          <div class="terminal-out" id="pass-out">Click "Generate Credentials" to sample from OS CSPRNG.</div>
        </div>
      </section>

      <section class="panel" id="panel-crypt">
        <div class="panel-header"><div class="panel-title">AES-256-GCM Authenticated File Vault <span class="cmd-pill">kit encrypt / decrypt</span></div><div class="panel-desc">PBKDF2-HMAC-SHA256 (600,000 iterations) + 96-bit Nonce + 128-bit GCM Tag.</div></div>
        <div class="card-box">
          <div class="field-grid">
            <div><label>Operation</label><select id="crypt-op"><option value="encrypt" selected>Encrypt File (.kitenc)</option><option value="decrypt">Decrypt File</option></select></div>
            <div><label>File Path</label><input type="text" id="crypt-path" class="mono-input" placeholder="D:\secret.pdf"></div>
          </div>
          <div><label>Passphrase</label><input type="password" id="crypt-pw" class="mono-input" placeholder="Enter vault passphrase"></div>
          <div class="btn-row"><button class="btn" onclick="runCrypt()">Run Vault Operation</button></div>
          <div class="terminal-out" id="crypt-out">Ready.</div>
        </div>
      </section>

      <section class="panel" id="panel-meta">
        <div class="panel-header"><div class="panel-title">Metadata Inspector & Privacy Scrubber <span class="cmd-pill">kit meta</span></div><div class="panel-desc">Inspect or scrub EXIF, GPS coordinates, camera serials, and PDF author tags.</div></div>
        <div class="card-box">
          <div><label>Image or PDF File Path</label><input type="text" id="meta-path" class="mono-input" placeholder="D:\photo.jpg or D:\doc.pdf"></div>
          <div class="btn-row"><button class="btn" onclick="runMeta(false)">Inspect Metadata</button><button class="btn btn-ghost" onclick="runMeta(true)">Strip & Create Clean Copy</button></div>
          <div class="terminal-out" id="meta-out">Select an image or PDF path to inspect embedded tags.</div>
        </div>
      </section>

      <section class="panel" id="panel-shred">
        <div class="panel-header"><div class="panel-title">Multi-Pass Cryptographic File Shredder <span class="cmd-pill">kit shred</span></div><div class="panel-desc">Overwrites disk blocks with random passes + zero pass + filename obfuscation before unlinking.</div></div>
        <div class="card-box">
          <div class="field-grid">
            <div style="grid-column: span 2;"><label>File Path to Destroy</label><input type="text" id="shred-path" class="mono-input" placeholder="D:\confidential.txt"></div>
            <div><label>Overwrite Passes</label><input type="number" id="shred-passes" class="mono-input" value="3" min="1" max="10"></div>
          </div>
          <div class="btn-row"><button class="btn btn-danger" onclick="runShred()">Permanently Shred File</button></div>
          <div class="terminal-out" id="shred-out">WARNING: Shredded files cannot be recovered.</div>
        </div>
      </section>

      <section class="panel" id="panel-dl">
        <div class="panel-header"><div class="panel-title">Video & Stream Downloader <span class="cmd-pill">kit dl</span></div><div class="panel-desc">Downloads and merges high-bitrate video or audio streams via yt-dlp + bundled FFmpeg.</div></div>
        <div class="card-box">
          <div><label>Source URL</label><input type="text" id="dl-url" class="mono-input" placeholder="https://www.youtube.com/watch?v=..."></div>
          <div class="field-grid">
            <div><label>Max Resolution</label><select id="dl-quality"><option value="1080" selected>1080p Full HD</option><option value="720">720p HD</option><option value="480">480p</option><option value="best">Best Available (4K)</option></select></div>
            <div><label>Mode</label><select id="dl-audio"><option value="0" selected>Video + Audio (MP4)</option><option value="1">Audio Only (MP3)</option></select></div>
            <div><label>Clip Range (optional)</label><input type="text" id="dl-clip" class="mono-input" placeholder="00:01:00-00:02:30"></div>
          </div>
          <div class="btn-row"><button class="btn" onclick="runDownload()">Execute Download</button><button class="btn btn-ghost" onclick="openDownloads()">Open Folder</button></div>
          <div class="terminal-out" id="dl-out">Ready. Output directory: D:\kit\downloads</div>
        </div>
      </section>

      <section class="panel" id="panel-audio">
        <div class="panel-header"><div class="panel-title">Audio Ripper & Loudness Normalizer <span class="cmd-pill">kit audio</span></div><div class="panel-desc">Extract high-bitrate audio from local videos or URLs with optional EBU R128 loudness normalization.</div></div>
        <div class="card-box">
          <div><label>Source File Path or URL</label><input type="text" id="audio-src" class="mono-input" placeholder="D:\video.mp4 or https://..."></div>
          <div class="field-grid">
            <div><label>Codec Format</label><select id="audio-fmt"><option value="mp3" selected>MP3</option><option value="flac">FLAC (Lossless)</option><option value="m4a">M4A (AAC)</option><option value="wav">WAV (PCM)</option><option value="opus">Opus</option></select></div>
            <div><label>Bitrate</label><select id="audio-br"><option value="320k" selected>320 kbps</option><option value="256k">256 kbps</option><option value="192k">192 kbps</option><option value="128k">128 kbps</option></select></div>
            <div><label>Loudness Normalization</label><select id="audio-norm"><option value="0" selected>Standard Level</option><option value="1">EBU R128 Loudnorm (-16 LUFS)</option></select></div>
          </div>
          <div class="btn-row"><button class="btn" onclick="runAudio()">Process Audio</button></div>
          <div class="terminal-out" id="audio-out">Waiting for input.</div>
        </div>
      </section>

      <section class="panel" id="panel-silence">
        <div class="panel-header"><div class="panel-title">Dead-Air Silence Trimmer <span class="cmd-pill">kit silence</span></div><div class="panel-desc">Automatically strips dead air and pauses below your dB threshold.</div></div>
        <div class="card-box">
          <div class="field-grid">
            <div style="grid-column: span 2;"><label>Input Audio/Video Path</label><input type="text" id="sil-input" class="mono-input" placeholder="D:\recording.mp4"></div>
            <div><label>Threshold (dB)</label><input type="number" id="sil-db" class="mono-input" value="-38" min="-80" max="-10"></div>
            <div><label>Min Silence (sec)</label><input type="number" id="sil-dur" class="mono-input" value="0.35" step="0.05" min="0.05" max="10"></div>
          </div>
          <div class="btn-row"><button class="btn" onclick="runSilence()">Strip Silence</button></div>
          <div class="terminal-out" id="sil-out">Ready.</div>
        </div>
      </section>

      <section class="panel" id="panel-textract">
        <div class="panel-header"><div class="panel-title">OCR & PDF Textract <span class="cmd-pill">kit textract</span></div><div class="panel-desc">Extract text offline from images, PDFs, or directly from your Windows clipboard screenshot.</div></div>
        <div class="card-box">
          <div class="btn-row"><input type="file" id="ocr-file" accept=".png,.jpg,.jpeg,.webp,.bmp,.pdf" style="flex:1;"><button class="btn" onclick="runOcrFile()">Extract File</button><button class="btn btn-ghost" onclick="runOcrClip()">Read Clipboard Screenshot</button></div>
          <textarea id="ocr-out" class="mono-input" rows="8" placeholder="Extracted text will appear here..."></textarea>
          <div class="btn-row"><button class="btn btn-ghost" onclick="copyText('ocr-out', true)">Copy Text</button></div>
        </div>
      </section>

      <section class="panel" id="panel-ns">
        <div class="panel-header"><div class="panel-title">Multi-Stream Network Speed Benchmark <span class="cmd-pill">kit ns</span></div><div class="panel-desc">Measures TCP/HTTPS latency, jitter, and parallel download/upload bandwidth.</div></div>
        <div class="card-box">
          <div class="metrics-row">
            <div class="metric-cell"><div class="metric-label">Latency</div><div class="metric-val" id="ns-ping">--</div></div>
            <div class="metric-cell"><div class="metric-label">Jitter</div><div class="metric-val" id="ns-jitter">--</div></div>
            <div class="metric-cell"><div class="metric-label">Download</div><div class="metric-val" id="ns-down">--</div></div>
            <div class="metric-cell"><div class="metric-label">Upload</div><div class="metric-val" id="ns-up">--</div></div>
          </div>
          <div class="btn-row"><button class="btn" onclick="runSpeedTest()">Run Benchmark</button></div>
          <div class="terminal-out" id="ns-out">Idle.</div>
        </div>
      </section>

      <section class="panel" id="panel-qr">
        <div class="panel-header"><div class="panel-title">QR Matrix & Encoders <span class="cmd-pill">kit qr / encode</span></div></div>
        <div class="card-box">
          <div><label>Payload</label><input type="text" id="util-input" class="mono-input" value="https://github.com/LimitlessDaoist/Kit"></div>
          <div class="btn-row">
            <button class="btn" onclick="runQr()">Render QR</button>
            <button class="btn btn-ghost" onclick="runEncode('base64-enc')">Base64 Encode</button>
            <button class="btn btn-ghost" onclick="runEncode('base64-dec')">Base64 Decode</button>
            <button class="btn btn-ghost" onclick="runEncode('hex-enc')">Hex Encode</button>
            <button class="btn btn-ghost" onclick="runEncode('uuid')">New UUIDv4</button>
          </div>
          <div class="terminal-out" id="util-out">Ready.</div>
          <div id="qr-img-wrap" style="margin-top:8px;"></div>
        </div>
      </section>

      <section class="panel" id="panel-help">
        <div class="panel-header"><div class="panel-title">Kit v2.0 CLI & Workstation Command Reference <span class="cmd-pill">kit help</span></div><div class="panel-desc">Full reference for all terminal commands and flags. Run 'kit help &lt;tool&gt;' in PowerShell for detailed option flags.</div></div>
        <div class="card-box">
          <div class="terminal-out" style="max-height: 520px;">__KIT_HELP_BANNER__</div>
        </div>
      </section>
    </div>
  </main>
  <div id="toast"></div>
<script>
const KIT_TOKEN = "__KIT_SESSION_TOKEN__";
let _watchTimer = null;
let _watchTotalAnomalies = 0;

function showToast(msg) {
  const t = document.getElementById('toast');
  t.textContent = msg; t.style.display = 'block';
  clearTimeout(window._toastTimer);
  window._toastTimer = setTimeout(() => { t.style.display = 'none'; }, 2600);
}
function switchPanel(id, btn) {
  document.querySelectorAll('.panel').forEach(p => p.classList.remove('active'));
  document.querySelectorAll('.nav-item').forEach(b => b.classList.remove('active'));
  const target = document.getElementById('panel-' + id);
  if (target) target.classList.add('active');
  if (btn) btn.classList.add('active');
  document.getElementById('breadcrumb').textContent = 'kit / ' + id;
}
function filterNav(q) {
  const query = q.toLowerCase().trim();
  document.querySelectorAll('#nav-list .nav-item').forEach(btn => {
    btn.style.display = btn.textContent.toLowerCase().includes(query) ? 'flex' : 'none';
  });
}
document.addEventListener('keydown', e => {
  if (e.key === '/' && document.activeElement.tagName !== 'INPUT' && document.activeElement.tagName !== 'TEXTAREA') {
    e.preventDefault(); document.getElementById('nav-filter').focus();
  }
});
function copyText(elId, isInput) {
  const el = document.getElementById(elId);
  navigator.clipboard.writeText((isInput ? el.value : el.textContent) || '');
  showToast('Copied to clipboard');
}
async function api(path, body) {
  const res = await fetch(path, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', 'X-Kit-Token': KIT_TOKEN },
    body: JSON.stringify(body || {})
  });
  return await res.json();
}
async function openDownloads() { await api('/api/open-downloads', {}); showToast('Opened downloads folder'); }

async function runScan() {
  const path = document.getElementById('scan-path').value.trim();
  const useCache = document.getElementById('scan-cache').value === '1';
  if (!path) { showToast('Enter a file or folder path'); return; }
  const out = document.getElementById('scan-out');
  const btn = document.getElementById('scan-btn');
  btn.disabled = true;
  out.textContent = 'Running Local PE Dissector, Magic-Byte Verifier & Single-Pass DFA Scan...';
  try {
    const data = await api('/api/scan', { path, use_cache: useCache });
    if (data.error) { out.textContent = 'Error: ' + data.error; return; }
    document.getElementById('sc-count').textContent = data.total_scanned + ' (' + (data.cached_hits || 0) + ' cached)';
    document.getElementById('sc-speed').textContent = (data.throughput_mb_s || 0) + ' MB/s (' + (data.elapsed_seconds || 0) + 's)';
    document.getElementById('sc-susp').textContent = data.suspicious;
    document.getElementById('sc-mal').textContent = data.malicious;

    let lines = [
      'Engine : ' + (data.engine || '2.0-local-pe'),
      'Target : ' + data.target,
      'Summary: ' + data.total_scanned + ' scanned (' + (data.cached_hits || 0) + ' cached) in ' + data.elapsed_seconds + 's | Clean: ' + data.clean + ' | Suspicious: ' + data.suspicious + ' | Malicious: ' + data.malicious,
      '================================================================'
    ];
    const flagged = (data.results || []).filter(r => r.status !== 'CLEAN');
    if (!flagged.length) {
      lines.push('✓ All scanned files verified clean (PE headers, magic bytes, entropy & DFA rules).');
    } else {
      flagged.forEach(f => {
        lines.push('[' + f.status + ' | Score:' + (f.threat_score || 0) + '] ' + f.file);
        if (f.pe_info) {
          lines.push('  • PE Binary: ' + f.pe_info.arch + ' ' + (f.pe_info.is_dll ? 'DLL' : 'EXE') + ' (' + f.pe_info.sections + ' sections)');
        }
        (f.findings || []).forEach(d => lines.push('  - ' + d));
        lines.push('  SHA-256: ' + f.sha256 + '\n');
      });
    }
    out.textContent = lines.join('\n');
  } catch (e) { out.textContent = 'Error: ' + e; }
  finally { btn.disabled = false; }
}

async function clearScanCache() {
  const data = await api('/api/scan-clear-cache', {});
  showToast(data.cleared ? 'Scan cache cleared' : 'Cache already empty');
}

async function pollWatchOnce() {
  const out = document.getElementById('watch-out');
  const thresh = parseFloat(document.getElementById('wt-thresh').value) || 15.0;
  try {
    const data = await api('/api/watch-snapshot', { threshold: thresh });
    if (data.error) { out.textContent = 'Error: ' + data.error; return; }
    const procs = data.processes || [];
    document.getElementById('wt-procs').textContent = data.total_processes || procs.length;
    if (procs.length > 0) {
      document.getElementById('wt-top').textContent = procs[0].name.slice(0, 14) + ' (' + procs[0].cpu_percent + '%)';
    }
    const flagged = procs.filter(p => (p.findings && p.findings.length > 0));
    _watchTotalAnomalies += flagged.length;
    document.getElementById('wt-alerts').textContent = _watchTotalAnomalies;

    let lines = [
      'Snapshot @ ' + new Date().toLocaleTimeString() + ' | Active Processes: ' + (data.total_processes || procs.length),
      'PID     | CPU %  | RAM MB  | PROCESS NAME           | STATUS / PATH',
      '-----------------------------------------------------------------------------------------'
    ];
    procs.slice(0, 18).forEach(p => {
      const pidStr = String(p.pid).padEnd(7, ' ');
      const cpuStr = (p.cpu_percent.toFixed(1) + '%').padEnd(6, ' ');
      const memStr = (p.mem_mb.toFixed(1) + 'M').padEnd(7, ' ');
      const nameStr = (p.name || 'unknown').slice(0, 22).padEnd(22, ' ');
      const statusStr = (p.findings && p.findings.length) ? ('[ALERT: ' + p.findings.join(', ') + '] ') : '';
      lines.push(pidStr + ' | ' + cpuStr + ' | ' + memStr + ' | ' + nameStr + ' | ' + statusStr + (p.exe || p.cmd || '').slice(0, 65));
    });
    out.textContent = lines.join('\n');
  } catch (e) { out.textContent = 'Error: ' + e; }
}

function toggleLiveWatch() {
  const btn = document.getElementById('wt-live-btn');
  const statusEl = document.getElementById('wt-status');
  if (_watchTimer) {
    clearInterval(_watchTimer);
    _watchTimer = null;
    btn.textContent = 'Start Live Watchdog';
    statusEl.textContent = 'IDLE';
    statusEl.style.color = 'var(--text)';
    showToast('Stopped live watchdog');
  } else {
    const sec = Math.max(1, parseInt(document.getElementById('wt-interval').value) || 2);
    btn.textContent = 'Stop Live Watchdog';
    statusEl.textContent = 'MONITORING';
    statusEl.style.color = 'var(--green)';
    pollWatchOnce();
    _watchTimer = setInterval(pollWatchOnce, sec * 1000);
    showToast('Live watchdog active (' + sec + 's interval)');
  }
}

async function runDownload() {
  const url = document.getElementById('dl-url').value.trim();
  const quality = document.getElementById('dl-quality').value;
  const audio_only = document.getElementById('dl-audio').value === '1';
  const clip = document.getElementById('dl-clip').value.trim() || null;
  if (!url) { showToast('Enter a URL first'); return; }
  const out = document.getElementById('dl-out');
  out.textContent = 'Running stream extraction...';
  try {
    const data = await api('/api/dl', { url, quality, audio_only, clip });
    out.textContent = data.error ? ('Error: ' + data.error) : ('Completed: ' + (data.title || url) + '\nSaved in: ' + data.output_dir);
  } catch (e) { out.textContent = 'Error: ' + e; }
}
async function runAudio() {
  const source = document.getElementById('audio-src').value.trim();
  const format = document.getElementById('audio-fmt').value;
  const bitrate = document.getElementById('audio-br').value;
  const normalize = document.getElementById('audio-norm').value === '1';
  if (!source) { showToast('Enter source path or URL'); return; }
  const out = document.getElementById('audio-out');
  out.textContent = 'Extracting audio (' + format.toUpperCase() + ' @ ' + bitrate + ')...';
  try {
    const data = await api('/api/audio', { source, format, bitrate, normalize });
    out.textContent = data.error ? ('Error: ' + data.error) : ('Saved audio: ' + data.output);
  } catch (e) { out.textContent = 'Error: ' + e; }
}
async function runSilence() {
  const input = document.getElementById('sil-input').value.trim();
  const threshold_db = parseInt(document.getElementById('sil-db').value) || -38;
  const min_silence = parseFloat(document.getElementById('sil-dur').value) || 0.35;
  if (!input) { showToast('Enter input path'); return; }
  const out = document.getElementById('sil-out');
  out.textContent = 'Trimming silence...';
  try {
    const data = await api('/api/silence', { input, threshold_db, min_silence });
    out.textContent = data.error ? ('Error: ' + data.error) : ('Saved: ' + data.output);
  } catch (e) { out.textContent = 'Error: ' + e; }
}
async function runPass() {
  const out = document.getElementById('pass-out');
  const passphrase = document.getElementById('pass-mode').value === 'phrase';
  const lenOrWords = parseInt(document.getElementById('pass-len').value) || 24;
  const count = parseInt(document.getElementById('pass-count').value) || 5;
  const use_symbols = document.getElementById('pass-sym').value === '1';
  const data = await api('/api/pass', {
    length: passphrase ? 20 : lenOrWords,
    words: passphrase ? Math.min(12, Math.max(3, lenOrWords)) : 5,
    passphrase,
    use_symbols,
    count
  });
  out.textContent = data.error ? ('Error: ' + data.error) : (data.items.join('\n') + '\n\n[Entropy: ~' + data.entropy_bits + ' bits | CSPRNG: os.urandom]');
}
async function runCrypt() {
  const mode = document.getElementById('crypt-op').value;
  const path = document.getElementById('crypt-path').value.trim();
  const password = document.getElementById('crypt-pw').value;
  if (!path || !password) { showToast('Provide file and password'); return; }
  const out = document.getElementById('crypt-out');
  out.textContent = 'Processing vault...';
  try {
    const data = await api('/api/crypt', { mode, path, password });
    out.textContent = data.error ? ('Error: ' + data.error) : ('Success: ' + data.output);
  } catch (e) { out.textContent = 'Error: ' + e; }
}
async function runMeta(strip) {
  const path = document.getElementById('meta-path').value.trim();
  if (!path) { showToast('Enter file path'); return; }
  const out = document.getElementById('meta-out');
  out.textContent = 'Reading metadata...';
  const data = await api('/api/meta', { path, strip });
  if (data.error) { out.textContent = 'Error: ' + data.error; return; }
  const lines = Object.entries(data.metadata || {}).map(([k, v]) => k.padEnd(20, ' ') + ': ' + v);
  if (data.stripped_output) lines.push('\nStripped clean file: ' + data.stripped_output);
  out.textContent = lines.length ? lines.join('\n') : 'No metadata tags present.';
}
async function runShred() {
  const path = document.getElementById('shred-path').value.trim();
  const passes = parseInt(document.getElementById('shred-passes').value) || 3;
  if (!path) { showToast('Enter path to shred'); return; }
  if (!confirm('Permanently overwrite and destroy ' + path + '?')) return;
  const out = document.getElementById('shred-out');
  out.textContent = 'Overwriting and destroying...';
  const data = await api('/api/shred', { path, passes });
  out.textContent = data.error ? ('Error: ' + data.error) : ('Destroyed: ' + data.shredded + ' (' + data.bytes + ' bytes)');
}
async function runSpeedTest() {
  const out = document.getElementById('ns-out');
  out.textContent = 'Running benchmark...';
  try {
    const data = await api('/api/ns', { size_mb: 10 });
    if (data.error) out.textContent = 'Error: ' + data.error;
    else {
      document.getElementById('ns-ping').textContent = data.ping_ms + ' ms';
      document.getElementById('ns-jitter').textContent = data.jitter_ms + ' ms';
      document.getElementById('ns-down').textContent = data.download_mbps + ' Mbps';
      document.getElementById('ns-up').textContent = data.upload_mbps + ' Mbps';
      out.textContent = 'Benchmark complete.';
    }
  } catch (e) { out.textContent = 'Error: ' + e; }
}
async function runOcrClip() {
  const out = document.getElementById('ocr-out');
  out.value = 'Reading clipboard...';
  const data = await api('/api/textract', { clip: true });
  out.value = data.error ? ('Error: ' + data.error) : (data.text || '[No text detected]');
}
async function runOcrFile() {
  const fileInput = document.getElementById('ocr-file');
  const out = document.getElementById('ocr-out');
  if (!fileInput.files.length) { showToast('Select an image or PDF'); return; }
  const file = fileInput.files[0];
  out.value = 'Extracting...';
  const reader = new FileReader();
  reader.onload = async () => {
    const b64 = reader.result.split(',')[1];
    const data = await api('/api/textract', { filename: file.name, data_b64: b64 });
    out.value = data.error ? ('Error: ' + data.error) : (data.text || '[No text detected]');
  };
  reader.readAsDataURL(file);
}
async function runQr() {
  const payload = document.getElementById('util-input').value.trim();
  const data = await api('/api/qr', { payload });
  document.getElementById('util-out').textContent = data.ascii || '';
  const wrap = document.getElementById('qr-img-wrap');
  wrap.textContent = '';
  if (data.png_b64) {
    const img = document.createElement('img');
    img.src = 'data:image/png;base64,' + data.png_b64;
    img.style.maxWidth = '168px'; img.style.border = '1px solid #26262c'; img.style.borderRadius = '4px';
    wrap.appendChild(img);
  }
}
async function runEncode(mode) {
  const input = document.getElementById('util-input').value;
  const data = await api('/api/encode', { mode, input });
  document.getElementById('qr-img-wrap').textContent = '';
  document.getElementById('util-out').textContent = data.error ? ('Error: ' + data.error) : data.result;
}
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
            elif self.path == "/api/scan":
                target_str = _clean_path_str(body.get("path", ""))
                use_cache = bool(body.get("use_cache", True))
                res = scan_target(target_path=Path(target_str), as_json=True, use_cache=use_cache)
                self._send_json(res)
            elif self.path == "/api/scan-clear-cache":
                cleared = clear_scan_cache()
                self._send_json({"cleared": cleared})
            elif self.path == "/api/watch-snapshot":
                procs = snapshot_processes_native()
                sorted_p = sorted(procs, key=lambda x: (x["cpu_percent"], x["mem_mb"]), reverse=True)
                self._send_json({"total_processes": len(procs), "processes": sorted_p[:25]})
            elif self.path == "/api/dl":
                res = download_url(
                    url=_clean_path_str(body.get("url", "")),
                    quality=str(body.get("quality", "1080")),
                    audio_only=bool(body.get("audio_only", False)),
                    clip=body.get("clip") or None,
                    open_folder=True,
                )
                self._send_json(res)
            elif self.path == "/api/audio":
                res = run_audio_extract(
                    source=_clean_path_str(body.get("source", "")),
                    audio_format=str(body.get("format", "mp3")),
                    bitrate=str(body.get("bitrate", "320k")),
                    normalize=bool(body.get("normalize", False)),
                )
                self._send_json(res)
            elif self.path == "/api/silence":
                out = run_silence_strip(
                    input_path=Path(_clean_path_str(body.get("input", ""))),
                    threshold_db=int(body.get("threshold_db", -38)),
                    min_silence=float(body.get("min_silence", 0.35)),
                )
                self._send_json({"output": str(out)})
            elif self.path == "/api/pass":
                res = generate_passwords(
                    length=int(body.get("length", 24)),
                    use_symbols=bool(body.get("use_symbols", True)),
                    passphrase=bool(body.get("passphrase", False)),
                    words=int(body.get("words", 5)),
                    count=int(body.get("count", 5)),
                )
                self._send_json(res)
            elif self.path == "/api/crypt":
                mode = str(body.get("mode", "encrypt"))
                target = Path(_clean_path_str(body.get("path", "")))
                pw = str(body.get("password", ""))
                out_p = decrypt_file(target, password=pw) if mode == "decrypt" else encrypt_file(target, password=pw)
                self._send_json({"output": str(out_p)})
            elif self.path == "/api/meta":
                res = inspect_or_strip_meta(
                    input_path=Path(_clean_path_str(body.get("path", ""))),
                    strip=bool(body.get("strip", False)),
                    as_json=True,
                )
                self._send_json(res)
            elif self.path == "/api/shred":
                res = shred_file(
                    target_path=Path(_clean_path_str(body.get("path", ""))),
                    passes=int(body.get("passes", 3)),
                )
                self._send_json(res)
            elif self.path == "/api/ns":
                res = run_speedtest(size_mb=int(body.get("size_mb", 10)), as_json=True)
                self._send_json(res)
            elif self.path == "/api/textract":
                if body.get("clip"):
                    text = run_textract(from_clipboard=True)
                else:
                    suffix = Path(str(body.get("filename", "upload.png"))).suffix.lower() or ".png"
                    if suffix not in ALLOWED_OCR_EXTS:
                        raise ValueError(f"Unsupported file extension '{suffix}'. Allowed: {sorted(ALLOWED_OCR_EXTS)}")
                    with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
                        tmp.write(base64.b64decode(body["data_b64"]))
                        tmp_path = Path(tmp.name)
                    try:
                        text = run_textract(input_path=tmp_path)
                    finally:
                        tmp_path.unlink(missing_ok=True)
                self._send_json({"text": text})
            elif self.path == "/api/qr":
                with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tmp:
                    tmp_path = Path(tmp.name)
                try:
                    ascii_art = render_qr(str(body.get("payload", "https://kit.local"))[:2048], output=tmp_path)
                    b64 = base64.b64encode(tmp_path.read_bytes()).decode("ascii")
                finally:
                    tmp_path.unlink(missing_ok=True)
                self._send_json({"ascii": ascii_art, "png_b64": b64})
            elif self.path == "/api/encode":
                res = run_encode(str(body["mode"]), body.get("input"))
                self._send_json({"result": res})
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
    print(f"KIT // STUDIO v2.0 running at: {url} (Local PE Threat Scanner & Game Watchdog active)")
    print("Press Ctrl+C in this terminal to stop the server.")
    if open_browser:
        threading.Timer(0.4, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down Kit Workstation.")
        server.server_close()
