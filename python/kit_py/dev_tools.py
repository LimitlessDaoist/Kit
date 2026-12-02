"""
Kit Power-User & Developer Utilities (v3.0.0):
1. `kit share [file_or_dir]` — Instant Phone <-> PC LAN File Drop with QR code + two-way upload/download web page.
2. `kit ports [--kill PORT]` — Lists every process listening on local TCP/UDP ports and kills stuck dev servers.
3. `kit launcher`            — Raycast-style floating dark quick-launcher pop-up window.
"""

from __future__ import annotations

import cgi
import html
import json
import os
import secrets
import socket
import subprocess
import sys
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, List, Optional

from kit_py.auto_bootstrap import DEFAULT_DL_DIR


def get_lan_ip() -> str:
    """Detects the active local Wi-Fi/Ethernet IPv4 address for LAN sharing."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 80))
            return str(s.getsockname()[0])
    except Exception:
        return "127.0.0.1"


def list_listening_ports(as_json: bool = False) -> Dict[str, Any]:
    """Lists all local listening TCP/UDP ports with owning PID and process name."""
    rows: List[Dict[str, Any]] = []
    try:
        import psutil
        proc_names: Dict[int, str] = {}
        for p in psutil.process_iter(["pid", "name"]):
            try:
                proc_names[p.info["pid"]] = p.info.get("name") or "unknown"
            except Exception:
                continue

        seen = set()
        for c in psutil.net_connections(kind="inet"):
            if c.status != "LISTEN" or not c.laddr:
                continue
            key = (c.laddr.ip, c.laddr.port, c.pid or 0)
            if key in seen:
                continue
            seen.add(key)
            pid = c.pid or 0
            rows.append({
                "port": c.laddr.port,
                "ip": c.laddr.ip,
                "pid": pid,
                "process": proc_names.get(pid, "System" if pid <= 4 else "unknown"),
            })
    except Exception:
        pass

    rows.sort(key=lambda x: x["port"])
    summary = {"total_ports": len(rows), "ports": rows}

    if as_json:
        print(json.dumps(summary, indent=2))
    else:
        print("\nKit Active Local Ports & Dev Servers (v3.0.0)")
        print("=" * 60)
        if not rows:
            print("No listening TCP ports found.")
        else:
            print(f"{'PORT':<8} | {'PID':<8} | {'BIND ADDRESS':<18} | {'PROCESS'}")
            print("-" * 60)
            for r in rows:
                print(f"{r['port']:<8} | {r['pid']:<8} | {r['ip']:<18} | {r['process']}")
            print("\nTip: Kill a stuck server on a port with 'kit ports --kill <PORT>'.")
    return summary


def kill_port(port: int) -> int:
    """Terminates all processes listening on the specified local port."""
    import psutil
    killed = 0
    pids = set()
    for c in psutil.net_connections(kind="inet"):
        if c.laddr and c.laddr.port == int(port) and c.pid:
            pids.add(c.pid)

    for pid in pids:
        try:
            p = psutil.Process(pid)
            pname = p.name()
            p.terminate()
            try:
                p.wait(timeout=3)
            except psutil.TimeoutExpired:
                p.kill()
            print(f"✓ Killed PID {pid} ({pname}) listening on port {port}.")
            killed += 1
        except Exception as exc:
            print(f"Could not kill PID {pid}: {exc}", file=sys.stderr)

    if killed == 0:
        print(f"No process found listening on port {port}.")
    return killed


def run_lan_share(target_path: Optional[Path] = None, port: int = 8090) -> None:
    """
    Instant Phone <-> PC LAN File Drop (`kit share`).
    Serves a single file or folder over local Wi-Fi with a scannable QR code and phone-to-PC upload form.
    """
    shared = Path(target_path).resolve() if target_path else DEFAULT_DL_DIR.resolve()
    shared.mkdir(parents=True, exist_ok=True) if not shared.exists() and target_path is None else None
    if not shared.exists():
        raise FileNotFoundError(f"Path not found: {shared}")

    token = secrets.token_urlsafe(8)
    lan_ip = get_lan_ip()
    base_url = f"http://{lan_ip}:{port}/?t={token}"

    class LanDropHandler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:
            pass

        def _check_token(self) -> bool:
            parsed = urllib.parse.urlparse(self.path)
            qs = urllib.parse.parse_qs(parsed.query)
            return qs.get("t", [""])[0] == token

        def do_GET(self) -> None:
            if not self._check_token():
                self.send_error(403, "Invalid or missing share token.")
                return
            parsed = urllib.parse.urlparse(self.path)
            if parsed.path == "/download":
                qs = urllib.parse.parse_qs(parsed.query)
                fname = qs.get("f", [""])[0]
                file_to_send = shared if shared.is_file() else (shared / Path(fname).name)
                if not file_to_send.exists() or not file_to_send.is_file():
                    self.send_error(404, "File not found.")
                    return
                data = file_to_send.read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", "application/octet-stream")
                self.send_header("Content-Disposition", f'attachment; filename="{file_to_send.name}"')
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
                return

            files = [shared] if shared.is_file() else sorted([p for p in shared.iterdir() if p.is_file()], key=lambda x: x.name.lower())
            items_html = "".join(
                f'<li><a href="/download?t={token}&f={urllib.parse.quote(p.name)}">{html.escape(p.name)}</a> <span>({round(p.stat().st_size / 1024, 1)} KB)</span></li>'
                for p in files[:100]
            )
            page = f"""<!DOCTYPE html>
<html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>KIT // LAN DROP</title>
<style>
  body {{ background:#09090b; color:#fafafa; font-family:system-ui,sans-serif; max-width:640px; margin:24px auto; padding:0 16px; }}
  h2 {{ font-family:Consolas,monospace; color:#10b981; }}
  .card {{ background:#141418; border:1px solid #26262c; border-radius:8px; padding:16px; margin-bottom:16px; }}
  ul {{ list-style:none; padding:0; margin:0; }}
  li {{ padding:8px 0; border-bottom:1px solid #26262c; display:flex; justify-content:space-between; }}
  a {{ color:#fafafa; text-decoration:none; font-weight:600; }}
  a:hover {{ color:#10b981; }}
  span {{ color:#71717a; font-family:Consolas,monospace; font-size:12px; }}
  button {{ background:#10b981; color:#09090b; border:none; padding:8px 14px; border-radius:5px; font-weight:700; cursor:pointer; }}
</style></head>
<body>
  <h2>● KIT // LAN FILE DROP</h2>
  <div class="card">
    <h3>Send File from Phone to PC</h3>
    <form method="POST" action="/upload?t={token}" enctype="multipart/form-data">
      <input type="file" name="file" required style="margin-bottom:10px;display:block;color:#a1a1aa;">
      <button type="submit">Upload to PC</button>
    </form>
  </div>
  <div class="card">
    <h3>Download from PC ({html.escape(shared.name)})</h3>
    <ul>{items_html or '<li><span>No files in folder yet.</span></li>'}</ul>
  </div>
</body></html>""".encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(page)))
            self.end_headers()
            self.wfile.write(page)

        def do_POST(self) -> None:
            if not self._check_token():
                self.send_error(403, "Forbidden")
                return
            content_type = self.headers.get("Content-Type", "")
            if "multipart/form-data" not in content_type:
                self.send_error(400, "Expected multipart upload")
                return
            length = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(length)
            boundary_match = content_type.split("boundary=")[-1].strip().strip('"').encode("utf-8")
            parts = raw.split(b"--" + boundary_match)
            saved_name = None
            for part in parts:
                if b'filename="' in part and b"\r\n\r\n" in part:
                    hdr, body = part.split(b"\r\n\r\n", 1)
                    body = body.rstrip(b"\r\n--")
                    fname_raw = hdr.split(b'filename="', 1)[1].split(b'"', 1)[0].decode("utf-8", errors="ignore")
                    safe_name = Path(fname_raw).name or f"upload_{secrets.token_hex(4)}.bin"
                    dest_dir = shared if shared.is_dir() else DEFAULT_DL_DIR
                    dest_dir.mkdir(parents=True, exist_ok=True)
                    dest = dest_dir / safe_name
                    dest.write_bytes(body)
                    saved_name = safe_name
                    print(f"[LAN Drop] Received from phone -> {dest}")
                    break
            self.send_response(303)
            self.send_header("Location", f"/?t={token}")
            self.end_headers()

    class ReusableLanServer(ThreadingHTTPServer):
        allow_reuse_address = True

    server = ReusableLanServer(("0.0.0.0", port), LanDropHandler)
    print("\nKit Instant LAN File Drop (Phone <-> PC)")
    print("========================================")
    print(f"Sharing : {shared}")
    print(f"URL     : {base_url}\n")
    try:
        from kit_py.qr_tools import render_qr
        print(render_qr(base_url))
    except Exception:
        pass
    print("Scan the QR code with your phone camera (same Wi-Fi). Press Ctrl+C to stop.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped LAN File Drop.")
        server.server_close()


def launch_quick_launcher() -> int:
    """
    Raycast-style Floating Quick-Launcher (`kit launcher`).
    Type to fuzzy-filter any Kit v3.0 command and press Enter to execute immediately.
    """
    import tkinter as tk

    COMMANDS = [
        ("mixer", "Audio Matrix Pro v3.0 — Virtual Mic, Noise Gate, EQ, Soundboard & L/R Ear Boost", ["mixer"]),
        ("ui", "KIT // STUDIO v3.0 — Open Full Browser Workstation", ["ui"]),
        ("scan D:\\kit", "Local PE & DFA Malware Scanner (Scan D:\\kit)", ["scan", "D:\\kit"]),
        ("guard", "Live Downloads Threat Guard & Quarantine Vault", ["guard"]),
        ("watch", "Game Watchdog & Anti-Evasion Stealth Miner Hunter", ["watch"]),
        ("net", "Live Network & RAT Connection Inspector", ["net"]),
        ("startup", "Windows Startup & Registry Persistence Auditor", ["startup"]),
        ("boost", "1-Click Game Mode Booster (Ultimate Power + RAM Trim)", ["boost"]),
        ("boost --restore", "Restore Normal Windows Power Plan", ["boost", "--restore"]),
        ("share", "Instant Phone <-> PC LAN File Drop with QR Code", ["share"]),
        ("ports", "List Open Local Ports & Stuck Dev Servers", ["ports"]),
        ("ping 1.1.1.1", "Live Latency, Jitter & Packet-Loss Sparkline Monitor", ["ping", "1.1.1.1"]),
        ("ns", "Multi-Threaded Network Speed Benchmark", ["ns"]),
        ("pass", "Generate CSPRNG 24-Char Password", ["pass", "24", "-c", "3"]),
        ("update", "Pull Latest Kit Version from GitHub", ["update"]),
        ("help", "Show Complete Kit v3.0 Command Reference", ["help"]),
    ]

    root = tk.Tk()
    root.title("KIT // LAUNCHER")
    root.overrideredirect(True)
    root.attributes("-topmost", True)
    root.configure(bg="#141418")

    w, h = 580, 380
    root.update_idletasks()
    x = max(0, (root.winfo_screenwidth() - w) // 2)
    y = max(0, (root.winfo_screenheight() - h) // 3)
    root.geometry(f"{w}x{h}+{x}+{y}")

    frame = tk.Frame(root, bg="#141418", highlightthickness=1, highlightbackground="#3f3f46", padx=12, pady=12)
    frame.pack(fill="both", expand=True)

    tk.Label(frame, text="● KIT // QUICK LAUNCHER (Type command & press Enter, Esc to close)", bg="#141418", fg="#10b981", font=("Consolas", 9, "bold"), anchor="w").pack(fill="x", pady=(0, 8))

    query_var = tk.StringVar()
    entry = tk.Entry(frame, textvariable=query_var, bg="#09090b", fg="#fafafa", insertbackground="#10b981", font=("Consolas", 13), relief="flat", highlightthickness=1, highlightbackground="#26262c")
    entry.pack(fill="x", ipady=8, pady=(0, 8))
    entry.focus_set()

    listbox = tk.Listbox(frame, bg="#09090b", fg="#d4d4d8", selectbackground="#18362b", selectforeground="#10b981", font=("Consolas", 10), relief="flat", highlightthickness=0, activestyle="none")
    listbox.pack(fill="both", expand=True)

    filtered: List[tuple] = []

    def update_list(*_: Any) -> None:
        nonlocal filtered
        q = query_var.get().strip().lower()
        listbox.delete(0, "end")
        filtered = [c for c in COMMANDS if not q or q in c[0].lower() or q in c[1].lower()]
        for cmd_lbl, desc, _ in filtered:
            listbox.insert("end", f"  kit {cmd_lbl:<16}  —  {desc}")
        if filtered:
            listbox.selection_set(0)

    def execute_selected(_: Any = None) -> None:
        sel = listbox.curselection()
        if not filtered:
            raw_cmd = query_var.get().strip()
            if not raw_cmd:
                return
            args = raw_cmd.split()
        else:
            idx = sel[0] if sel else 0
            args = filtered[idx][2]
        root.destroy()
        if os.name == "nt":
            if args[0] in {"mixer", "launcher"}:
                subprocess.Popen([sys.executable, "-m", "kit_py.cli"] + args)
            else:
                cmd_str = "kit " + " ".join(args)
                subprocess.Popen(["powershell", "-NoExit", "-Command", cmd_str])
        else:
            subprocess.Popen([sys.executable, "-m", "kit_py.cli"] + args)

    query_var.trace_add("write", update_list)
    entry.bind("<Return>", execute_selected)
    listbox.bind("<Double-Button-1>", execute_selected)
    listbox.bind("<Return>", execute_selected)
    root.bind("<Escape>", lambda _: root.destroy())

    def move_sel(delta: int) -> str:
        if not filtered:
            return "break"
        sel = listbox.curselection()
        idx = (sel[0] if sel else 0) + delta
        idx = max(0, min(len(filtered) - 1, idx))
        listbox.selection_clear(0, "end")
        listbox.selection_set(idx)
        listbox.see(idx)
        return "break"

    entry.bind("<Down>", lambda _: move_sel(1))
    entry.bind("<Up>", lambda _: move_sel(-1))

    update_list()
    root.mainloop()
    return 0
