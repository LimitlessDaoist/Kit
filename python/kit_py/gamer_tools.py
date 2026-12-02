"""
Kit Gamer & Media Power Tools (v3.0.0):
1. `kit boost [--restore]`           — 1-Click Game Mode Booster (Ultimate/High Performance power plan + DNS flush + RAM trim).
2. `kit compress <video> [--size 9.5]`— Discord 10MB Smart Video Compressor (calculates exact target bitrate via FFmpeg).
3. `kit rec [-d 15] [--fps 30] [--gif]`— Lightweight FFmpeg Desktop Screen & Gameplay Clipper.
4. `kit ping <host> [-c 15]`         — Real-time Game Server Latency, Jitter & Packet-Loss Sparkline Monitor.
"""

from __future__ import annotations

import json
import os
import re
import socket
import statistics
import subprocess
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from kit_py.auto_bootstrap import DEFAULT_DL_DIR, ensure_dependencies, get_ffmpeg_path

HIGH_PERF_GUID = "8c5e7fda-e8bf-4a96-9a85-a6e23a8c635c"
ULTIMATE_PERF_GUID = "e9a42b02-d5df-448d-aa00-03f14749eb61"
BALANCED_GUID = "381b4222-f694-41f0-9685-ff5bb260df2e"


def _boost_state_path() -> Path:
    d = Path.home() / ".kit_cache"
    d.mkdir(parents=True, exist_ok=True)
    return d / "boost_state.json"


def run_game_boost(restore: bool = False) -> Dict[str, Any]:
    """
    Toggles Windows Game Mode Boost: switches power scheme to High/Ultimate Performance,
    flushes DNS cache, and trims idle process working sets to free RAM for gaming.
    """
    state_file = _boost_state_path()
    actions: List[str] = []

    if restore:
        prev_guid = BALANCED_GUID
        if state_file.exists():
            try:
                prev_guid = json.loads(state_file.read_text(encoding="utf-8")).get("previous_power_guid", BALANCED_GUID)
            except Exception:
                pass
        if os.name == "nt":
            subprocess.run(["powercfg", "/setactive", prev_guid], capture_output=True)
            actions.append(f"Restored Windows power plan ({prev_guid}).")
        else:
            actions.append("Restored standard power profile (non-Windows simulation).")
        print("Kit Game Mode Booster: Restored normal system profile.")
        for a in actions:
            print(f"  [OK] {a}")
        return {"mode": "restored", "actions": actions}

    # Save current active power scheme on Windows
    if os.name == "nt":
        try:
            out = subprocess.run(["powercfg", "/getactivescheme"], capture_output=True, text=True).stdout
            m = re.search(r"([0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12})", out)
            if m:
                state_file.write_text(json.dumps({"previous_power_guid": m.group(1)}), encoding="utf-8")
        except Exception:
            pass

        # Activate Ultimate Performance if available, else High Performance
        r_ult = subprocess.run(["powercfg", "/setactive", ULTIMATE_PERF_GUID], capture_output=True)
        if r_ult.returncode == 0:
            actions.append("Activated Windows Ultimate Performance power plan.")
        else:
            r_hi = subprocess.run(["powercfg", "/setactive", HIGH_PERF_GUID], capture_output=True)
            if r_hi.returncode == 0:
                actions.append("Activated Windows High Performance power plan.")

        # Flush DNS resolver cache
        subprocess.run(["ipconfig", "/flushdns"], capture_output=True)
        actions.append("Flushed Windows DNS resolver cache for fresher game server routing.")

        # Trim working sets of non-critical background processes using EmptyWorkingSet
        trimmed_count = 0
        try:
            import ctypes
            import psutil

            psapi = ctypes.windll.psapi
            kernel32 = ctypes.windll.kernel32
            PROCESS_SET_QUOTA = 0x0100
            PROCESS_QUERY_INFORMATION = 0x0400

            for p in psutil.process_iter(["pid", "name"]):
                try:
                    pid = p.info["pid"]
                    if pid <= 4 or pid == os.getpid():
                        continue
                    handle = kernel32.OpenProcess(PROCESS_QUERY_INFORMATION | PROCESS_SET_QUOTA, False, pid)
                    if handle:
                        if psapi.EmptyWorkingSet(handle):
                            trimmed_count += 1
                        kernel32.CloseHandle(handle)
                except Exception:
                    continue
            actions.append(f"Trimmed standby working-set RAM across {trimmed_count} background processes.")
        except Exception:
            pass
    else:
        actions.append("Simulated Game Mode Boost (Windows powercfg & EmptyWorkingSet run natively on Windows).")

    print("\nKit 1-Click Game Mode Booster (v3.0.0)")
    print("======================================")
    for a in actions:
        print(f"  [OK] {a}")
    print("\nTip: Run 'kit boost --restore' after your gaming session to revert your power plan.")
    return {"mode": "boosted", "actions": actions}


def probe_video_duration(input_path: Path, ffmpeg_bin: str) -> float:
    """Extracts video duration in seconds using FFmpeg stderr output (no ffprobe binary required)."""
    res = subprocess.run([ffmpeg_bin, "-i", str(input_path)], capture_output=True, text=True)
    m = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", res.stderr or "")
    if not m:
        return 30.0
    hours, mins, secs = int(m.group(1)), int(m.group(2)), float(m.group(3))
    return max(1.0, hours * 3600.0 + mins * 60.0 + secs)


def calculate_target_bitrates(duration_secs: float, target_mb: float = 9.5) -> Dict[str, int]:
    """Calculates optimal video & audio bitrates (kbps) to fit cleanly within target_mb (e.g. Discord 10MB limit)."""
    safe_mb = max(1.0, min(500.0, float(target_mb)))
    total_kbits = safe_mb * 8192.0 * 0.94  # 6% container & muxing safety margin
    total_kbps = total_kbits / max(1.0, duration_secs)

    audio_kbps = 128 if total_kbps >= 600 else (96 if total_kbps >= 300 else 64)
    video_kbps = max(120, int(total_kbps - audio_kbps))
    return {"video_kbps": video_kbps, "audio_kbps": audio_kbps}


def compress_video_for_discord(
    input_path: Path | str,
    target_mb: float = 9.5,
    output_path: Optional[Path] = None,
) -> Dict[str, Any]:
    """
    Discord 10MB Smart Video Compressor (`kit compress`).
    Computes exact target bitrate from clip duration and encodes an H.264/AAC MP4 under target_mb.
    """
    src = Path(str(input_path).strip().strip('"')).resolve()
    if not src.exists() or not src.is_file():
        raise FileNotFoundError(f"Video file not found: {src}")

    ensure_dependencies(packages=["imageio_ffmpeg"])
    ffmpeg_bin = get_ffmpeg_path()
    if not ffmpeg_bin:
        raise RuntimeError("FFmpeg binary not available.")

    duration = probe_video_duration(src, ffmpeg_bin)
    rates = calculate_target_bitrates(duration, target_mb=target_mb)
    out = (
        Path(output_path).resolve()
        if output_path
        else src.with_name(f"{src.stem}_discord_{str(target_mb).replace('.', '_')}mb.mp4")
    )
    out.parent.mkdir(parents=True, exist_ok=True)

    print(f"Compressing '{src.name}' ({duration:.1f}s) -> target {target_mb} MB (Video: {rates['video_kbps']}k, Audio: {rates['audio_kbps']}k)...")
    cmd = [
        ffmpeg_bin, "-y", "-i", str(src),
        "-c:v", "libx264", "-preset", "medium",
        "-b:v", f"{rates['video_kbps']}k",
        "-maxrate", f"{int(rates['video_kbps'] * 1.15)}k",
        "-bufsize", f"{int(rates['video_kbps'] * 2)}k",
        "-c:a", "aac", "-b:a", f"{rates['audio_kbps']}k",
        "-movflags", "+faststart",
        str(out),
    ]
    subprocess.run(cmd, check=True)
    final_mb = round(out.stat().st_size / (1024 * 1024), 2)
    print(f"✓ Compressed video saved ({final_mb} MB) -> {out}")
    return {
        "input": str(src),
        "output": str(out),
        "duration_secs": round(duration, 1),
        "final_mb": final_mb,
        "video_kbps": rates["video_kbps"],
        "audio_kbps": rates["audio_kbps"],
    }


def record_screen_clip(
    duration_secs: int = 15,
    fps: int = 30,
    as_gif: bool = False,
    output_path: Optional[Path] = None,
) -> Path:
    """
    Lightweight FFmpeg Desktop Screen Recorder (`kit rec`).
    Uses Windows `gdigrab` to capture crisp gameplay/desktop clips straight to D:\\kit\\downloads.
    """
    ensure_dependencies(packages=["imageio_ffmpeg"])
    ffmpeg_bin = get_ffmpeg_path()
    if not ffmpeg_bin:
        raise RuntimeError("FFmpeg binary not available.")

    DEFAULT_DL_DIR.mkdir(parents=True, exist_ok=True)
    ts = time.strftime("%Y%m%d_%H%M%S")
    ext = ".gif" if as_gif else ".mp4"
    out = Path(output_path).resolve() if output_path else (DEFAULT_DL_DIR / f"kit_rec_{ts}{ext}")
    out.parent.mkdir(parents=True, exist_ok=True)

    safe_dur = max(1, min(600, int(duration_secs)))
    safe_fps = max(5, min(60, int(fps)))

    if os.name == "nt":
        in_args = ["-f", "gdigrab", "-framerate", str(safe_fps), "-i", "desktop"]
    else:
        display = os.environ.get("DISPLAY", ":0.0")
        in_args = ["-f", "x11grab", "-framerate", str(safe_fps), "-i", display]

    print(f"Recording desktop for {safe_dur}s @ {safe_fps} FPS -> {out}")
    if as_gif:
        vf = f"fps={min(safe_fps, 15)},scale=960:-1:flags=lanczos,split[s0][s1];[s0]palettegen[p];[s1][p]paletteuse"
        cmd = [ffmpeg_bin, "-y"] + in_args + ["-t", str(safe_dur), "-vf", vf, str(out)]
    else:
        cmd = [
            ffmpeg_bin, "-y",
        ] + in_args + [
            "-t", str(safe_dur),
            "-c:v", "libx264", "-preset", "ultrafast", "-crf", "23", "-pix_fmt", "yuv420p",
            str(out),
        ]

    subprocess.run(cmd, check=True)
    print(f"✓ Saved recording -> {out}")
    return out


def run_ping_monitor(host: str = "1.1.1.1", count: int = 12, interval: float = 0.5, port: int = 443) -> Dict[str, Any]:
    """
    Live Game Server Latency, Jitter & Packet-Loss Monitor (`kit ping`).
    Uses fast non-privileged TCP connect timing with ASCII sparkline visualization.
    """
    clean_host = host.strip().replace("https://", "").replace("http://", "").split("/")[0]
    samples: List[float] = []
    lost = 0
    bars = "▁▂▃▄▅▆▇█"

    print(f"\nKit Live Latency Monitor -> {clean_host}:{port} ({count} probes)")
    print("=" * 60)

    for i in range(1, max(1, int(count)) + 1):
        t0 = time.perf_counter()
        try:
            with socket.create_connection((clean_host, port), timeout=2.0):
                ms = round((time.perf_counter() - t0) * 1000.0, 1)
                samples.append(ms)
                bar_idx = min(len(bars) - 1, int(ms / 25.0))
                print(f"  [{i:02d}/{count:02d}] {ms:>6.1f} ms  {bars[bar_idx] * max(1, bar_idx + 1)}")
        except Exception:
            lost += 1
            print(f"  [{i:02d}/{count:02d}] TIMEOUT  [PACKET LOST]")
        if i < count:
            time.sleep(max(0.1, float(interval)))

    avg_ms = round(statistics.mean(samples), 1) if samples else 0.0
    min_ms = round(min(samples), 1) if samples else 0.0
    max_ms = round(max(samples), 1) if samples else 0.0
    jitter_ms = round(statistics.stdev(samples), 1) if len(samples) >= 2 else 0.0
    loss_pct = round((lost / max(1, count)) * 100.0, 1)

    print("-" * 60)
    print(f"Min: {min_ms} ms | Avg: {avg_ms} ms | Max: {max_ms} ms | Jitter: {jitter_ms} ms | Loss: {loss_pct}%")
    return {
        "host": clean_host,
        "port": port,
        "min_ms": min_ms,
        "avg_ms": avg_ms,
        "max_ms": max_ms,
        "jitter_ms": jitter_ms,
        "loss_pct": loss_pct,
        "samples": samples,
    }
