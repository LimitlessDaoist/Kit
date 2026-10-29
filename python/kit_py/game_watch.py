from __future__ import annotations

import base64
import csv
import datetime
import os
import re
import subprocess
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from kit_py.auto_bootstrap import DEFAULT_DL_DIR
from kit_py.scanner import SYSTEM_EXE_NAMES, scan_file

SUSPICIOUS_PATH_PATTERNS = [
    re.compile(r"appdata[\\/]local[\\/]temp", re.I),
    re.compile(r"appdata[\\/]roaming", re.I),
    re.compile(r"programdata", re.I),
    re.compile(r"users[\\/]public", re.I),
    re.compile(r"windows[\\/]temp", re.I),
    re.compile(r"/tmp/|/var/tmp/|/dev/shm/", re.I),
]

_MINER_SIG = b"eG1yaWd8bWluZXJnYXRlfGNyeXB0b25pZ2h0fHN0cmF0dW1cK3RjcHxldGhtaW5lcnxyYW5kb214fG5hbm9wb29sfDJtaW5lcnM="
MINER_PATTERNS = re.compile(base64.b64decode(_MINER_SIG).decode("ascii"), re.I)

_BINARY_SCAN_CACHE: Dict[str, Dict[str, Any]] = {}
_PROC_CACHE: Dict[int, Any] = {}
_IDLE_NAMES = {"system idle process", "idle"}


def snapshot_processes_native() -> List[Dict[str, Any]]:
    procs: List[Dict[str, Any]] = []
    try:
        import psutil
        need_prime = len(_PROC_CACHE) == 0
        current_pids = set()

        for p in psutil.process_iter(["pid", "name", "exe", "cmdline", "memory_info"]):
            try:
                pid = p.info["pid"]
                name = (p.info.get("name") or "unknown").strip()
                if pid == 0 or name.lower() in _IDLE_NAMES:
                    continue
                current_pids.add(pid)
                if pid not in _PROC_CACHE:
                    p.cpu_percent(None)
                    _PROC_CACHE[pid] = p
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue

        if need_prime and _PROC_CACHE:
            time.sleep(0.12)

        for pid in [k for k in _PROC_CACHE if k not in current_pids]:
            _PROC_CACHE.pop(pid, None)

        cpu_count = max(1, os.cpu_count() or 1)
        for pid, p in list(_PROC_CACHE.items()):
            try:
                info = p.info
                raw_cpu = p.cpu_percent(None) or 0.0
                norm_cpu = round(min(100.0, raw_cpu / cpu_count) if raw_cpu > 100.0 else raw_cpu, 1)
                cmd = " ".join(info.get("cmdline") or [])
                mem_info = info.get("memory_info")
                mem_mb = round((mem_info.rss / (1024 * 1024)), 1) if mem_info else 0.0
                row: Dict[str, Any] = {
                    "pid": pid,
                    "name": info.get("name") or "unknown",
                    "exe": info.get("exe") or "",
                    "cmd": cmd,
                    "cpu_percent": norm_cpu,
                    "mem_mb": mem_mb,
                }
                row["findings"] = assess_threat(row)
                procs.append(row)
            except (psutil.NoSuchProcess, psutil.AccessDenied, Exception):
                _PROC_CACHE.pop(pid, None)
                continue
        return procs
    except ImportError:
        pass

    if os.name == "nt":
        try:
            res = subprocess.run(["tasklist", "/FO", "CSV", "/NH"], capture_output=True, text=True)
            for row in csv.reader(res.stdout.splitlines()):
                if len(row) >= 5:
                    name = row[0].strip()
                    pid = int(row[1]) if row[1].isdigit() else 0
                    if pid == 0 or name.lower() in _IDLE_NAMES:
                        continue
                    mem_str = row[4].upper().replace("K", "").replace(",", "").replace("\xa0", "").replace(" ", "").strip()
                    mem_mb = round(float(mem_str) / 1024.0, 1) if mem_str.replace(".", "").isdigit() else 0.0
                    item = {"pid": pid, "name": name, "exe": "", "cmd": "", "cpu_percent": 0.0, "mem_mb": mem_mb}
                    item["findings"] = assess_threat(item)
                    procs.append(item)
        except Exception:
            pass

    return procs


def assess_threat(proc: Dict[str, Any], cpu_threshold: float = 15.0) -> List[str]:
    reasons: List[str] = []
    exe_raw = proc.get("exe") or ""
    exe = exe_raw.lower().replace("/", "\\")
    cmd = (proc.get("cmd") or "").lower()
    name = (proc.get("name") or "").lower()
    cpu = proc.get("cpu_percent", 0.0)

    for pat in SUSPICIOUS_PATH_PATTERNS:
        if pat.search(exe) or pat.search(cmd):
            reasons.append(f"UserTempDirectoryExecution ({exe_raw or cmd})")
            break

    if name in SYSTEM_EXE_NAMES and exe and "windows\\system32" not in exe and "windows\\syswow64" not in exe and "windows\\winsxs" not in exe:
        reasons.append(f"MasqueradingSystemProcess ({name} outside System32)")

    if MINER_PATTERNS.search(cmd) or MINER_PATTERNS.search(name) or MINER_PATTERNS.search(exe):
        reasons.append("CryptominerSignatureMatch")

    if cpu >= cpu_threshold and reasons:
        reasons.append(f"HighBackgroundCPU ({cpu}%)")

    if (reasons or cpu >= cpu_threshold * 1.5) and exe_raw and os.path.isfile(exe_raw):
        if exe_raw not in _BINARY_SCAN_CACHE:
            try:
                _BINARY_SCAN_CACHE[exe_raw] = scan_file(Path(exe_raw))
            except Exception:
                _BINARY_SCAN_CACHE[exe_raw] = {}
        scan_res = _BINARY_SCAN_CACHE.get(exe_raw) or {}
        if scan_res.get("status") in {"SUSPICIOUS", "MALICIOUS"}:
            for finding in scan_res.get("findings", [])[:2]:
                reasons.append(f"PE[{scan_res['status']}]: {finding}")

    return reasons


def run_watchdog(
    interval: float = 2.0,
    top_n: int = 5,
    cpu_threshold: float = 15.0,
    duration_secs: Optional[int] = None,
    log_csv: Optional[Path] = None,
    on_sample: Optional[Callable[[Dict[str, Any]], None]] = None,
    interval_seconds: Optional[float] = None,
    duration_seconds: Optional[int] = None,
    output_csv: Optional[Path] = None,
    on_snapshot: Optional[Callable[[Dict[str, Any]], None]] = None,
) -> Dict[str, Any]:
    eff_interval = interval_seconds if interval_seconds is not None else interval
    eff_duration = duration_seconds if duration_seconds is not None else duration_secs
    eff_csv = output_csv if output_csv is not None else log_csv
    eff_cb = on_snapshot if on_snapshot is not None else on_sample

    DEFAULT_DL_DIR.mkdir(parents=True, exist_ok=True)
    session_ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    csv_path = Path(eff_csv or (DEFAULT_DL_DIR / f"gamewatch_{session_ts}.csv")).resolve()

    print("Kit Game Watchdog & Stealth Miner Hunter (v2.0 Local PE + Behavioral Engine)")
    print("=" * 74)
    print(f"Sampling every {eff_interval}s | CPU Spike Threshold: {cpu_threshold}%")
    print(f"Session CSV Log: {csv_path}")
    print("Press Ctrl+C at any time to stop recording and generate the session audit report.\n")

    history: Dict[int, Dict[str, Any]] = {}
    active_high_cpu: Dict[int, Dict[str, Any]] = {}
    evasive_alerts: List[Dict[str, Any]] = []
    samples_count = 0
    start_time = time.time()

    with open(csv_path, "w", newline="", encoding="utf-8") as csv_file:
        writer = csv.writer(csv_file)
        writer.writerow(["Timestamp", "PID", "Name", "CPU_Percent", "Memory_MB", "Executable", "Suspicious_Flags"])

        try:
            snapshot_processes_native()
            while True:
                time.sleep(eff_interval)
                samples_count += 1
                now_iso = datetime.datetime.now().strftime("%H:%M:%S")
                procs = snapshot_processes_native()
                sorted_procs = sorted(procs, key=lambda x: (x["cpu_percent"], x["mem_mb"]), reverse=True)
                current_pids = {p["pid"] for p in procs}

                for p in sorted_procs[: max(top_n, 10)]:
                    pid = p["pid"]
                    flags = assess_threat(p, cpu_threshold=cpu_threshold)
                    exe = p["exe"] or p["cmd"]
                    cpu = p["cpu_percent"]

                    if cpu >= cpu_threshold:
                        active_high_cpu[pid] = {
                            "name": p["name"],
                            "exe": exe,
                            "peak_cpu": max(cpu, active_high_cpu.get(pid, {}).get("peak_cpu", 0.0)),
                            "flags": flags,
                        }

                    if flags:
                        evasive_alerts.append({"time": now_iso, "pid": pid, "name": p["name"], "cpu": cpu, "exe": exe, "flags": flags})
                        print(f"[{now_iso}] [SUSPICIOUS] PID {pid} ({p['name']}) CPU: {cpu}% | {', '.join(flags)}")

                    writer.writerow([now_iso, pid, p["name"], cpu, p["mem_mb"], exe, ";".join(flags) if flags else "none"])

                    if pid not in history:
                        history[pid] = {"name": p["name"], "exe": exe, "peak_cpu": cpu, "peak_mem": p["mem_mb"], "samples": 1, "flags": flags}
                    else:
                        history[pid]["peak_cpu"] = max(history[pid]["peak_cpu"], cpu)
                        history[pid]["peak_mem"] = max(history[pid]["peak_mem"], p["mem_mb"])
                        history[pid]["samples"] += 1

                for vpid in [pid for pid in list(active_high_cpu.keys()) if pid not in current_pids]:
                    info = active_high_cpu.pop(vpid)
                    if info["flags"] or (info["exe"] and any(pat.search(info["exe"]) for pat in SUSPICIOUS_PATH_PATTERNS)):
                        flags = info["flags"] + ["EvasiveProcessTermination"]
                        evasive_alerts.append({"time": now_iso, "pid": vpid, "name": info["name"], "cpu": info["peak_cpu"], "exe": info["exe"], "flags": flags})
                        print(f"[{now_iso}] [EVASIVE]    PID {vpid} ({info['name']}) Peak CPU: {info['peak_cpu']}% exited abruptly!")

                csv_file.flush()
                top_line = ", ".join(f"{p['name']} ({p['cpu_percent']}% CPU, {p['mem_mb']}MB)" for p in sorted_procs[:3]) or "idle"
                print(f"[{now_iso}] Top: {top_line}")

                if eff_cb:
                    eff_cb({"time": now_iso, "top": sorted_procs[:top_n], "alerts": len(evasive_alerts)})
                if eff_duration and (time.time() - start_time) >= eff_duration:
                    break
        except KeyboardInterrupt:
            print("\nRecording stopped by user.")

    elapsed_mins = round((time.time() - start_time) / 60.0, 2)
    ranked = sorted(history.values(), key=lambda x: (x["peak_cpu"], x["peak_mem"]), reverse=True)

    print("\n" + "=" * 64)
    print(f"Session Audit Report ({samples_count} snapshots over {elapsed_mins} mins)")
    print(f"Session CSV: {csv_path}")
    print("=" * 64)
    for item in ranked[:top_n]:
        print(f"  • {item['name']:<22} Peak CPU: {item['peak_cpu']:>5.1f}% | Peak RAM: {item['peak_mem']:>6.1f} MB | {item['exe'][:55]}")

    return {
        "csv_path": str(csv_path),
        "samples": samples_count,
        "snapshots": samples_count,
        "elapsed_mins": elapsed_mins,
        "top_consumers": ranked[:top_n],
        "alerts": evasive_alerts,
        "anomalies": evasive_alerts,
    }


run_game_watch = run_watchdog
