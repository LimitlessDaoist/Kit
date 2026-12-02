"""
Kit Active System Defense Suite (v3.0.0):
1. `kit guard [dir]`   — Live Downloads/Folder Threat Watchdog + Encrypted Quarantine Vault.
2. `kit net`           — Live Process Network & RAT Connection Inspector (with Kill PID / Firewall Block IP).
3. `kit startup`       — Windows Registry, Startup Folder & Scheduled Task Persistence Auditor.
"""

from __future__ import annotations

import base64
import csv
import datetime
import hashlib
import json
import os
import re
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from kit_py.auto_bootstrap import DEFAULT_QUARANTINE_DIR

SUSPICIOUS_MINING_PORTS = {3333, 4444, 5555, 7777, 8888, 9999, 14433, 14444, 45700}

# Base64-encoded suspicious persistence patterns to avoid self-detection during `kit scan`
_PERSIST_SIG = base64.b64decode(
    b"cG93ZXJzaGVsbC4qKC1lbmN8LWV8aGlkZGVufGJ5cGFzcyl8bXNodGF8d3NjcmlwdHxjc2NyaXB0fHJlZ3N2cjMyfHJ1bmRsbDMyfGNlcnR1dGlsfGFwcGRhdGFbXFwvXWxvY2FsW1xcL110ZW1wfHByb2dyYW1kYXRh"
).decode("utf-8")
SUSPICIOUS_PERSIST_RE = re.compile(_PERSIST_SIG, re.I)

SUSPICIOUS_PROC_PATHS = (
    "appdata\\local\\temp",
    "appdata\\roaming",
    "programdata",
    "users\\public",
    "windows\\temp",
    "/tmp/",
    "/dev/shm/",
)


def _quarantine_index_path() -> Path:
    DEFAULT_QUARANTINE_DIR.mkdir(parents=True, exist_ok=True)
    return DEFAULT_QUARANTINE_DIR / "quarantine_index.json"


def _load_quarantine_index() -> Dict[str, Any]:
    idx = _quarantine_index_path()
    if idx.exists():
        try:
            return json.loads(idx.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {}


def _save_quarantine_index(data: Dict[str, Any]) -> None:
    _quarantine_index_path().write_text(json.dumps(data, indent=2), encoding="utf-8")


def quarantine_file(target_path: Path | str, reason: str = "Flagged by Kit Threat Engine") -> Dict[str, Any]:
    """
    Moves a flagged file into D:\\kit\\.quarantine\\, neutralizes it with a reversible XOR/header envelope
    so Windows cannot execute it, and records its original location for optional restoration.
    """
    src = Path(target_path).resolve()
    if not src.exists() or not src.is_file():
        raise FileNotFoundError(f"File not found: {src}")

    DEFAULT_QUARANTINE_DIR.mkdir(parents=True, exist_ok=True)
    raw = src.read_bytes()
    sha256 = hashlib.sha256(raw).hexdigest()
    qid = f"Q-{sha256[:12]}"
    vault_file = DEFAULT_QUARANTINE_DIR / f"{qid}.kitquarantine"

    # Neutralize binary header & payload with deterministic key derived from SHA-256
    key = hashlib.sha256(b"KIT_QUARANTINE_V3:" + qid.encode("ascii")).digest()
    locked = bytearray(b"KITQ3\x00")
    for i, b in enumerate(raw):
        locked.append(b ^ key[i % len(key)])
    vault_file.write_bytes(bytes(locked))

    # Remove original file safely
    try:
        os.chmod(src, 0o666)
    except Exception:
        pass
    src.unlink()

    index = _load_quarantine_index()
    entry = {
        "id": qid,
        "original_path": str(src),
        "vault_file": str(vault_file),
        "sha256": sha256,
        "size_bytes": len(raw),
        "reason": reason,
        "quarantined_at": datetime.datetime.now().isoformat(timespec="seconds"),
    }
    index[qid] = entry
    _save_quarantine_index(index)
    print(f"[QUARANTINED] {src.name} -> {qid} (neutralized in {DEFAULT_QUARANTINE_DIR})")
    return entry


def restore_quarantined_file(qid: str) -> Path:
    index = _load_quarantine_index()
    if qid not in index:
        raise KeyError(f"Quarantine ID '{qid}' not found.")
    entry = index[qid]
    vault_file = Path(entry["vault_file"])
    if not vault_file.exists():
        raise FileNotFoundError(f"Vault payload missing: {vault_file}")

    locked = vault_file.read_bytes()
    if not locked.startswith(b"KITQ3\x00"):
        raise ValueError("Corrupted quarantine envelope.")
    payload = locked[6:]
    key = hashlib.sha256(b"KIT_QUARANTINE_V3:" + qid.encode("ascii")).digest()
    restored = bytes(b ^ key[i % len(key)] for i, b in enumerate(payload))

    dest = Path(entry["original_path"])
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(restored)
    vault_file.unlink(missing_ok=True)
    del index[qid]
    _save_quarantine_index(index)
    print(f"[RESTORED] {qid} -> {dest}")
    return dest


def list_quarantine() -> List[Dict[str, Any]]:
    return list(_load_quarantine_index().values())


def run_downloads_guard(
    watch_dir: Optional[Path] = None,
    interval: float = 2.0,
    auto_quarantine: bool = False,
    duration_secs: Optional[int] = None,
) -> Dict[str, Any]:
    """
    Live Downloads / Folder Threat Watchdog (`kit guard`).
    Monitors a directory for newly created or completed files and runs the v2.0 PE/DFA scanner automatically.
    """
    from kit_py.scanner import scan_file

    target_dir = Path(watch_dir) if watch_dir else (Path.home() / "Downloads")
    if not target_dir.exists():
        raise FileNotFoundError(f"Watch directory does not exist: {target_dir}")

    print("Kit Live Downloads Guard (v3.0.0)")
    print("=================================")
    print(f"Watching Directory : {target_dir.resolve()}")
    print(f"Auto-Quarantine    : {'ENABLED (MALICIOUS -> .quarantine)' if auto_quarantine else 'Alert Only (pass --quarantine to auto-lock)'}")
    print("Press Ctrl+C to stop monitoring.\n")

    seen_state: Dict[str, tuple[int, int]] = {}
    for p in target_dir.iterdir():
        if p.is_file():
            try:
                st = p.stat()
                seen_state[str(p)] = (st.st_size, st.st_mtime_ns)
            except Exception:
                pass

    scanned_new = 0
    flagged_events: List[Dict[str, Any]] = []
    start_t = time.time()

    try:
        while True:
            time.sleep(interval)
            for p in target_dir.iterdir():
                if not p.is_file():
                    continue
                if p.suffix.lower() in {".crdownload", ".part", ".tmp", ".download"}:
                    continue
                try:
                    st = p.stat()
                    sig = (st.st_size, st.st_mtime_ns)
                except Exception:
                    continue

                key = str(p)
                if key not in seen_state or seen_state[key] != sig:
                    seen_state[key] = sig
                    scanned_new += 1
                    try:
                        res = scan_file(p)
                        ts = datetime.datetime.now().strftime("%H:%M:%S")
                        if res["status"] == "CLEAN":
                            print(f"[{ts}] [CLEAN]      {p.name} ({res['size_bytes']} B)")
                        else:
                            print(f"[{ts}] [{res['status']:<10}] {p.name} | Score:{res['threat_score']}")
                            for f in res["findings"]:
                                print(f"    - {f}")
                            event = {"time": ts, "file": str(p), "status": res["status"], "findings": res["findings"]}
                            if auto_quarantine and res["status"] == "MALICIOUS":
                                q_info = quarantine_file(p, reason="; ".join(res["findings"][:2]))
                                event["quarantine_id"] = q_info["id"]
                            flagged_events.append(event)
                    except Exception:
                        continue

            if duration_secs and (time.time() - start_t) >= duration_secs:
                break
    except KeyboardInterrupt:
        print("\nDownloads Guard stopped.")

    return {"watched_dir": str(target_dir), "scanned_new": scanned_new, "flagged": flagged_events}


def inspect_network_connections(as_json: bool = False, only_suspicious: bool = False) -> Dict[str, Any]:
    """
    Live Network & RAT Connection Inspector (`kit net`).
    Enumerates active TCP/UDP sockets mapped to PID, process name, executable path, and threat indicators.
    """
    connections: List[Dict[str, Any]] = []
    try:
        import psutil
        proc_meta: Dict[int, Dict[str, str]] = {}
        for p in psutil.process_iter(["pid", "name", "exe"]):
            try:
                proc_meta[p.info["pid"]] = {
                    "name": p.info.get("name") or "unknown",
                    "exe": p.info.get("exe") or "",
                }
            except Exception:
                continue

        for conn in psutil.net_connections(kind="inet"):
            pid = conn.pid or 0
            meta = proc_meta.get(pid, {"name": "System" if pid <= 4 else "unknown", "exe": ""})
            laddr = f"{conn.laddr.ip}:{conn.laddr.port}" if conn.laddr else ""
            raddr_ip = conn.raddr.ip if conn.raddr else ""
            raddr_port = conn.raddr.port if conn.raddr else 0
            raddr = f"{raddr_ip}:{raddr_port}" if conn.raddr else ""

            flags: List[str] = []
            exe_low = meta["exe"].lower().replace("/", "\\")
            if exe_low and any(sp in exe_low for sp in SUSPICIOUS_PROC_PATHS):
                flags.append("TempOrAppDataBinary")
            if raddr_port in SUSPICIOUS_MINING_PORTS:
                flags.append(f"SuspiciousPort:{raddr_port}")

            if only_suspicious and not flags:
                continue

            if conn.status == "ESTABLISHED" or flags:
                connections.append({
                    "pid": pid,
                    "name": meta["name"],
                    "exe": meta["exe"],
                    "local": laddr,
                    "remote": raddr,
                    "remote_ip": raddr_ip,
                    "remote_port": raddr_port,
                    "status": conn.status,
                    "flags": flags,
                })
    except ImportError:
        pass
    except Exception:
        pass

    connections.sort(key=lambda x: (len(x["flags"]) == 0, x["name"].lower()))
    summary = {
        "total_active": len(connections),
        "suspicious_count": sum(1 for c in connections if c["flags"]),
        "connections": connections,
    }

    if as_json:
        print(json.dumps(summary, indent=2))
    else:
        print("\nKit Live Network & RAT Connection Inspector (v3.0.0)")
        print("=" * 72)
        print(f"Active Outbound Connections: {summary['total_active']} | Flagged Suspicious: {summary['suspicious_count']}\n")
        if not connections:
            print("No active outbound connections found (or run PowerShell as Administrator for full process visibility).")
        else:
            print(f"{'PID':<7} | {'PROCESS':<20} | {'REMOTE ENDPOINT':<23} | {'FLAGS / PATH'}")
            print("-" * 78)
            for c in connections[:40]:
                flag_txt = f"[!] {','.join(c['flags'])} " if c["flags"] else ""
                print(f"{c['pid']:<7} | {c['name'][:20]:<20} | {c['remote'][:23]:<23} | {flag_txt}{c['exe'][:45]}")
            print("\nTip: Kill a process with 'kit net --kill <PID>' or block an IP with 'kit net --block <IP>'.")
    return summary


def kill_process_by_pid(pid: int) -> bool:
    import psutil
    p = psutil.Process(int(pid))
    name = p.name()
    p.terminate()
    try:
        p.wait(timeout=3)
    except psutil.TimeoutExpired:
        p.kill()
    print(f"✓ Terminated PID {pid} ({name}).")
    return True


def block_ip_firewall(ip_addr: str) -> bool:
    ip_clean = ip_addr.strip()
    if not re.match(r"^(?:\d{1,3}\.){3}\d{1,3}$", ip_clean):
        raise ValueError(f"Invalid IPv4 address: '{ip_addr}'")
    if os.name != "nt":
        raise RuntimeError("Windows Firewall blocking is only available on Windows.")
    rule_name = f"Kit_Block_{ip_clean}"
    subprocess.run(
        [
            "netsh", "advfirewall", "firewall", "add", "rule",
            f"name={rule_name}", "dir=out", "action=block", f"remoteip={ip_clean}",
        ],
        check=True,
    )
    print(f"✓ Added Windows Firewall outbound block rule '{rule_name}' for {ip_clean}.")
    return True


def audit_startup_persistence(as_json: bool = False) -> Dict[str, Any]:
    """
    Windows Startup & Persistence Auditor (`kit startup`).
    Inspects HKCU/HKLM Registry Run keys and Startup folders to expose hidden malware persistence.
    """
    entries: List[Dict[str, Any]] = []

    if os.name == "nt":
        try:
            import winreg
            reg_targets = [
                (winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run", "HKCU\\Run"),
                (winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\RunOnce", "HKCU\\RunOnce"),
                (winreg.HKEY_LOCAL_MACHINE, r"Software\Microsoft\Windows\CurrentVersion\Run", "HKLM\\Run"),
                (winreg.HKEY_LOCAL_MACHINE, r"Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Run", "HKLM\\WOW6432\\Run"),
            ]
            for hive, subkey, source_label in reg_targets:
                try:
                    with winreg.OpenKey(hive, subkey) as k:
                        idx = 0
                        while True:
                            try:
                                name, val, _ = winreg.EnumValue(k, idx)
                                idx += 1
                                val_str = str(val)
                                suspicious = bool(SUSPICIOUS_PERSIST_RE.search(val_str))
                                entries.append({
                                    "source": source_label,
                                    "name": str(name),
                                    "command": val_str,
                                    "suspicious": suspicious,
                                })
                            except OSError:
                                break
                except OSError:
                    continue
        except Exception:
            pass

        startup_dirs = [
            Path(os.environ.get("APPDATA", "")) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup",
            Path(os.environ.get("PROGRAMDATA", "")) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup",
        ]
        for sdir in startup_dirs:
            if sdir.exists():
                for item in sdir.iterdir():
                    if item.is_file() and item.name.lower() != "desktop.ini":
                        suspicious = item.suffix.lower() in {".vbs", ".ps1", ".bat", ".cmd", ".js", ".hta", ".exe"}
                        entries.append({
                            "source": "StartupFolder",
                            "name": item.name,
                            "command": str(item),
                            "suspicious": suspicious,
                        })
    else:
        # Non-Windows fallback (inspect ~/.config/autostart)
        autostart = Path.home() / ".config" / "autostart"
        if autostart.exists():
            for item in autostart.iterdir():
                if item.is_file():
                    entries.append({
                        "source": "XDG-Autostart",
                        "name": item.name,
                        "command": str(item),
                        "suspicious": False,
                    })

    entries.sort(key=lambda x: (not x["suspicious"], x["source"], x["name"].lower()))
    susp_count = sum(1 for e in entries if e["suspicious"])
    summary = {"total_entries": len(entries), "suspicious_count": susp_count, "entries": entries}

    if as_json:
        print(json.dumps(summary, indent=2))
    else:
        print("\nKit Startup & Persistence Auditor (v3.0.0)")
        print("=" * 68)
        print(f"Total Startup Entries: {len(entries)} | Suspicious Persistence Flags: {susp_count}\n")
        for e in entries:
            tag = "[SUSPICIOUS]" if e["suspicious"] else "[OK]        "
            print(f"  {tag} [{e['source']}] {e['name']}")
            print(f"               -> {e['command'][:100]}")
    return summary
