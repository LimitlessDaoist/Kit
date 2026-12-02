#!/usr/bin/env python3
from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import List, Optional

from kit_py import __version__
from kit_py.auto_bootstrap import DEFAULT_DL_DIR

HELP_BANNER = f"""
Kit (v{__version__}) — Local Security, Audio Matrix Pro, Gamer & Dev Workstation
========================================================================

AUDIO MATRIX PRO & MEDIA
  kit mixer [-l 150] [-r 100] [-m 200]    Pop-up Audio Matrix Pro (Virtual Mic, Noise Gate, EQ, VU, Soundboard)
  kit dl <url> [-q 1080] [-x] [--clip]    Download video/audio streams (auto-merges via FFmpeg)
  kit audio <src> [-f mp3] [-b 320k] [-n] Extract audio from file/URL with EBU R128 normalization
  kit silence <file> [-t -38] [-d 0.35]   Strip dead-air silence from audio or video recordings
  kit compress <video> [--size 9.5]       Discord 10MB smart video compressor (exact bitrate calc)
  kit rec [-d 15] [--fps 30] [--gif]      Lightweight FFmpeg desktop & gameplay screen recorder
  kit media <in> -o <out> [--crf 23]      Convert/trim video or audio containers
  kit img <in> [-f webp] [-r 1920x1080]   Resize, convert & strip EXIF from images

THREAT DEFENSE & PRIVACY
  kit scan <path> [--no-cache] [--json]   Local PE binary dissector, magic-byte & DFA malware scanner
  kit guard [dir] [--quarantine]          Live Downloads threat watchdog + Quarantine Vault
  kit watch [-i 2] [--threshold 15]       Game watchdog & anti-evasion stealth miner hunter
  kit net [--kill PID] [--block IP]       Live Network & RAT connection inspector (+ Firewall blocker)
  kit startup [--json]                    Windows Registry & Startup persistence auditor
  kit pass [len] [-p] [-w 5] [-c 3]       CSPRNG password & multi-word passphrase generator
  kit encrypt / decrypt <file> [-p PASS]  AES-256-GCM authenticated file vault (.kitenc)
  kit shred <file> [-p 3]                 Multi-pass cryptographic file shredder
  kit meta <file> [--strip] [--json]      Inspect or scrub EXIF, GPS & PDF metadata

GAMER, LAN & DEV UTILITIES
  kit ui [-p 8420]                        Launch KIT // STUDIO v3.0 browser workstation
  kit launcher                            Open Raycast-style floating quick-launcher pop-up
  kit boost [--restore]                   1-Click Game Mode Booster (Ultimate Power + DNS + RAM trim)
  kit ping <host> [-c 12] [-i 0.5]        Live latency, jitter & packet-loss sparkline monitor
  kit ns [-s 15] [--json]                 Multi-threaded network speed benchmark
  kit share [file_or_dir] [-p 8090]       Instant Phone <-> PC LAN File Drop with QR code
  kit ports [--kill PORT] [--json]        List open local ports & kill stuck dev servers
  kit textract [file | --clip] [--copy]   Offline OCR text extraction from images, PDFs or clipboard
  kit pdf <merge|split|text> ...          Merge PDFs, split page ranges, or extract text
  kit qr / hash / dedup / encode / json   Developer hashing, encoding, QR & JSON utilities

SYSTEM, UPDATES & HELP
  kit update [--check] [--no-deps]        Pull latest version from GitHub & upgrade packages
  kit help [command]                      Show this command reference or flags for a specific tool
  kit clean                               Clear local scan cache and temporary artifacts
  kit doctor / setup                      Verify or install system dependencies
"""


def print_full_help(parser: argparse.ArgumentParser, topic: Optional[str] = None) -> int:
    if topic:
        topic_clean = topic.strip().lower()
        try:
            parser.parse_args([topic_clean, "--help"])
        except SystemExit:
            return 0
        return 0
    print(HELP_BANNER.strip())
    print("\nTip: Run 'kit help <command>' (e.g. 'kit help mixer', 'kit help net', 'kit help compress') for flags.")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="kit",
        description=f"Kit (v{__version__}): Local Security, Audio Matrix Pro, Gamer & Dev Workstation",
    )
    parser.add_argument("-v", "--version", action="version", version=f"Kit v{__version__}")
    sub = parser.add_subparsers(dest="command", required=False)

    p_help = sub.add_parser("help", help="Show command guide or detailed help for a specific tool")
    p_help.add_argument("topic", nargs="?", help="Optional command name")

    p_upd = sub.add_parser("update", help="Update Kit to the latest version from GitHub")
    p_upd.add_argument("--check", action="store_true", help="Only check if new commits are available")
    p_upd.add_argument("--no-deps", action="store_true", help="Pull latest Git code without pip upgrades")

    # Audio Matrix Pro v3.0
    p_mixer = sub.add_parser("mixer", help="Open Audio Matrix Pro v3.0 (Virtual Mic, Noise Gate, EQ, VU, Soundboard)")
    p_mixer.add_argument("-l", "--left", type=float, help="Set Left Ear gain (0-300%%)")
    p_mixer.add_argument("-r", "--right", type=float, help="Set Right Ear gain (0-300%%)")
    p_mixer.add_argument("-m", "--mic", type=float, help="Set Mic Pre-Amp gain (0-600%%)")
    p_mixer.add_argument("--mic-boost", type=float, help="Optional mic boost alias")
    p_mixer.add_argument("-a", "--app", action="append", help="Per-app volume preset")
    p_mixer.add_argument("--gui", action="store_true", help="Force GUI window even with CLI flags")

    # Active Defense Suite (v3.0)
    p_guard = sub.add_parser("guard", help="Live Downloads Threat Guard & Quarantine Vault")
    p_guard.add_argument("dir", type=Path, nargs="?", help="Directory to watch (defaults to Downloads)")
    p_guard.add_argument("-i", "--interval", type=float, default=2.0, help="Polling interval in seconds")
    p_guard.add_argument("--quarantine", action="store_true", help="Automatically quarantine MALICIOUS files")
    p_guard.add_argument("--list-vault", action="store_true", help="List currently quarantined files")
    p_guard.add_argument("--restore", help="Restore a quarantined file by ID (e.g. Q-a1b2c3d4e5f6)")
    p_guard.add_argument("-d", "--duration", type=int, help="Optional duration in seconds")

    p_net = sub.add_parser("net", help="Live Process Network & RAT Connection Inspector")
    p_net.add_argument("--kill", type=int, help="Terminate a process by PID")
    p_net.add_argument("--block", help="Block an outbound IPv4 address in Windows Firewall")
    p_net.add_argument("--suspicious", action="store_true", help="Show only flagged suspicious connections")
    p_net.add_argument("--json", action="store_true", help="Output JSON")

    p_startup = sub.add_parser("startup", help="Windows Registry & Startup Persistence Auditor")
    p_startup.add_argument("--json", action="store_true", help="Output JSON")

    # Gamer & Media Power Tools (v3.0)
    p_boost = sub.add_parser("boost", help="1-Click Game Mode Booster (Ultimate Power Plan + DNS + RAM trim)")
    p_boost.add_argument("--restore", action="store_true", help="Restore previous Windows power plan")

    p_comp = sub.add_parser("compress", help="Discord 10MB Smart Video Compressor")
    p_comp.add_argument("input", type=Path, help="Input video file")
    p_comp.add_argument("-s", "--size", type=float, default=9.5, help="Target size in MB (default: 9.5)")
    p_comp.add_argument("-o", "--output", type=Path, help="Optional output path")

    p_rec = sub.add_parser("rec", help="Lightweight FFmpeg Desktop Screen Recorder")
    p_rec.add_argument("-d", "--duration", type=int, default=15, help="Recording length in seconds (default: 15)")
    p_rec.add_argument("--fps", type=int, default=30, help="Frames per second (default: 30)")
    p_rec.add_argument("--gif", action="store_true", help="Export as an optimized animated GIF")
    p_rec.add_argument("-o", "--output", type=Path, help="Optional output file path")

    p_ping = sub.add_parser("ping", help="Live Game Server Latency, Jitter & Packet-Loss Monitor")
    p_ping.add_argument("host", nargs="?", default="1.1.1.1", help="Target host or IP (default: 1.1.1.1)")
    p_ping.add_argument("-c", "--count", type=int, default=12, help="Number of probes (default: 12)")
    p_ping.add_argument("-i", "--interval", type=float, default=0.5, help="Seconds between probes")
    p_ping.add_argument("-p", "--port", type=int, default=443, help="TCP port to probe (default: 443)")

    # Power-User & Dev Utilities (v3.0)
    p_share = sub.add_parser("share", help="Instant Phone <-> PC LAN File Drop with QR code")
    p_share.add_argument("path", type=Path, nargs="?", help="File or folder to share (defaults to D:\\kit\\downloads)")
    p_share.add_argument("-p", "--port", type=int, default=8090, help="Local port (default: 8090)")

    p_ports = sub.add_parser("ports", help="List open local ports & kill stuck dev servers")
    p_ports.add_argument("--kill", type=int, help="Kill process listening on this port number")
    p_ports.add_argument("--json", action="store_true", help="Output JSON")

    sub.add_parser("launcher", help="Open Raycast-style floating quick-launcher pop-up")

    # Core v1/v2 Tools
    p_scan = sub.add_parser("scan", help="Local PE binary dissector, magic-byte & DFA malware scanner")
    p_scan.add_argument("path", type=Path, help="File or directory path to scan")
    p_scan.add_argument("--no-cache", action="store_true")
    p_scan.add_argument("--vt", action="store_true")
    p_scan.add_argument("--vt-key")
    p_scan.add_argument("--json", action="store_true")

    p_watch = sub.add_parser("watch", help="Monitor background resource usage to catch stealth cryptominers")
    p_watch.add_argument("-i", "--interval", type=float, default=2.0)
    p_watch.add_argument("-t", "--top", type=int, default=5)
    p_watch.add_argument("--threshold", type=float, default=15.0)
    p_watch.add_argument("-d", "--duration", type=int)
    p_watch.add_argument("-l", "--log", type=Path)

    p_dl = sub.add_parser("dl", help="Download video or audio by URL (via yt-dlp)")
    p_dl.add_argument("url")
    p_dl.add_argument("-x", "--audio-only", action="store_true")
    p_dl.add_argument("--audio-format", default="mp3")
    p_dl.add_argument("-q", "--quality", default="1080")
    p_dl.add_argument("-o", "--output-dir", type=Path, default=DEFAULT_DL_DIR)
    p_dl.add_argument("--clip")
    p_dl.add_argument("--subs", action="store_true")
    p_dl.add_argument("--info-only", action="store_true")

    p_aud = sub.add_parser("audio", help="Extract audio from video or URL with optional normalization")
    p_aud.add_argument("source")
    p_aud.add_argument("-o", "--output", type=Path)
    p_aud.add_argument("-f", "--format", default="mp3", choices=["mp3", "flac", "m4a", "wav", "opus"])
    p_aud.add_argument("-b", "--bitrate", default="320k", choices=["96k", "128k", "192k", "256k", "320k"])
    p_aud.add_argument("-n", "--normalize", action="store_true")

    p_sil = sub.add_parser("silence", help="Strip silence from audio/video")
    p_sil.add_argument("input", type=Path)
    p_sil.add_argument("-o", "--output", type=Path)
    p_sil.add_argument("-t", "--threshold-db", type=int, default=-38)
    p_sil.add_argument("-d", "--min-silence", type=float, default=0.35)

    p_pass = sub.add_parser("pass", help="Generate passwords or passphrases")
    p_pass.add_argument("length", type=int, nargs="?", default=20)
    p_pass.add_argument("--no-symbols", action="store_true")
    p_pass.add_argument("-p", "--passphrase", action="store_true")
    p_pass.add_argument("-w", "--words", type=int, default=5)
    p_pass.add_argument("-c", "--count", type=int, default=1)
    p_pass.add_argument("--copy", action="store_true")

    p_enc_file = sub.add_parser("encrypt", help="Encrypt file with AES-256-GCM")
    p_enc_file.add_argument("input", type=Path)
    p_enc_file.add_argument("-o", "--output", type=Path)
    p_enc_file.add_argument("-p", "--password")

    p_dec_file = sub.add_parser("decrypt", help="Decrypt .kitenc file")
    p_dec_file.add_argument("input", type=Path)
    p_dec_file.add_argument("-o", "--output", type=Path)
    p_dec_file.add_argument("-p", "--password")

    p_shred = sub.add_parser("shred", help="Shred and destroy a file")
    p_shred.add_argument("target", type=Path)
    p_shred.add_argument("-p", "--passes", type=int, default=3)

    p_meta = sub.add_parser("meta", help="Inspect or strip EXIF/PDF metadata")
    p_meta.add_argument("input", type=Path)
    p_meta.add_argument("-s", "--strip", action="store_true")
    p_meta.add_argument("-o", "--output", type=Path)
    p_meta.add_argument("--json", action="store_true")

    p_ns = sub.add_parser("ns", help="Speed test")
    p_ns.add_argument("-s", "--size-mb", type=int, default=15)
    p_ns.add_argument("--json", action="store_true")

    p_tx = sub.add_parser("textract", help="OCR textract")
    p_tx.add_argument("input", type=Path, nargs="?")
    p_tx.add_argument("-c", "--clip", action="store_true")
    p_tx.add_argument("-o", "--output", type=Path)
    p_tx.add_argument("--copy", action="store_true")

    p_ui = sub.add_parser("ui", help="Launch KIT // STUDIO v3.0 Web UI")
    p_ui.add_argument("-p", "--port", type=int, default=8420)
    p_ui.add_argument("--no-open", action="store_true")

    p_media = sub.add_parser("media", help="Convert media")
    p_media.add_argument("input", type=Path)
    p_media.add_argument("-o", "--output", type=Path, required=True)
    p_media.add_argument("--start")
    p_media.add_argument("--end")
    p_media.add_argument("--crf", type=int, default=23)

    p_img = sub.add_parser("img", help="Convert image")
    p_img.add_argument("input", type=Path)
    p_img.add_argument("-o", "--output", type=Path)
    p_img.add_argument("-f", "--format")
    p_img.add_argument("-r", "--resize")
    p_img.add_argument("-q", "--quality", type=int, default=85)
    p_img.add_argument("--strip-exif", action="store_true")

    p_pdf = sub.add_parser("pdf", help="PDF tools")
    pdf_sub = p_pdf.add_subparsers(dest="pdf_action", required=True)
    p_pdf_merge = pdf_sub.add_parser("merge")
    p_pdf_merge.add_argument("-o", "--output", type=Path, required=True)
    p_pdf_merge.add_argument("inputs", type=Path, nargs="+")
    p_pdf_split = pdf_sub.add_parser("split")
    p_pdf_split.add_argument("input", type=Path)
    p_pdf_split.add_argument("-p", "--pages", required=True)
    p_pdf_split.add_argument("-o", "--output", type=Path, required=True)
    p_pdf_text = pdf_sub.add_parser("text")
    p_pdf_text.add_argument("input", type=Path)
    p_pdf_text.add_argument("-o", "--output", type=Path)

    p_qr = sub.add_parser("qr", help="QR tools")
    p_qr.add_argument("payload")
    p_qr.add_argument("-o", "--output", type=Path)

    p_hash = sub.add_parser("hash", help="Hash files")
    p_hash.add_argument("files", type=Path, nargs="+")
    p_hash.add_argument("-a", "--algo", choices=["blake3", "sha256", "sha512", "md5"], default="blake3")
    p_hash.add_argument("-c", "--check")

    p_dedup = sub.add_parser("dedup", help="Find duplicates")
    p_dedup.add_argument("dir", type=Path, nargs="?", default=Path("."))
    p_dedup.add_argument("--min-size", type=int, default=1024)
    p_dedup.add_argument("--json", action="store_true")

    p_enc = sub.add_parser("encode", help="Encoders")
    p_enc.add_argument("mode", choices=["base64-enc", "base64-dec", "hex-enc", "hex-dec", "jwt-decode", "uuid"])
    p_enc.add_argument("input", nargs="?")

    p_json = sub.add_parser("json", help="JSON tools")
    p_json.add_argument("input", nargs="?", default="-")
    p_json.add_argument("-m", "--minify", action="store_true")
    p_json.add_argument("-q", "--query")

    sub.add_parser("clean", help="Clear local scan cache and temporary artifacts")
    sub.add_parser("doctor", help="Check dependencies")
    sub.add_parser("setup", help="Setup dependencies")
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    cmd = args.command
    if not cmd or cmd == "help":
        return print_full_help(parser, getattr(args, "topic", None))
    try:
        if cmd == "setup":
            from kit_py.auto_bootstrap import ensure_dependencies
            ensure_dependencies(force=True)
        elif cmd == "update":
            from kit_py.auto_bootstrap import run_self_update
            run_self_update(skip_deps=args.no_deps, check_only=args.check)
        elif cmd == "mixer":
            from kit_py.audio_mixer import launch_mixer_window
            return launch_mixer_window(
                initial_left=args.left,
                initial_right=args.right,
                initial_mic=args.mic,
                initial_mic_boost=args.mic_boost,
                app_presets=args.app,
            )
        elif cmd == "guard":
            from kit_py.defense_tools import list_quarantine, restore_quarantined_file, run_downloads_guard
            if args.list_vault:
                items = list_quarantine()
                if not items:
                    print("Quarantine vault is empty.")
                for it in items:
                    print(f"  {it['id']} | {it['quarantined_at']} | {it['original_path']} ({it['reason']})")
            elif args.restore:
                restore_quarantined_file(args.restore)
            else:
                run_downloads_guard(args.dir, interval=args.interval, auto_quarantine=args.quarantine, duration_secs=args.duration)
        elif cmd == "net":
            from kit_py.defense_tools import block_ip_firewall, inspect_network_connections, kill_process_by_pid
            if args.kill:
                kill_process_by_pid(args.kill)
            elif args.block:
                block_ip_firewall(args.block)
            else:
                inspect_network_connections(as_json=args.json, only_suspicious=args.suspicious)
        elif cmd == "startup":
            from kit_py.defense_tools import audit_startup_persistence
            audit_startup_persistence(as_json=args.json)
        elif cmd == "boost":
            from kit_py.gamer_tools import run_game_boost
            run_game_boost(restore=args.restore)
        elif cmd == "compress":
            from kit_py.gamer_tools import compress_video_for_discord
            compress_video_for_discord(args.input, target_mb=args.size, output_path=args.output)
        elif cmd == "rec":
            from kit_py.gamer_tools import record_screen_clip
            record_screen_clip(duration_secs=args.duration, fps=args.fps, as_gif=args.gif, output_path=args.output)
        elif cmd == "ping":
            from kit_py.gamer_tools import run_ping_monitor
            run_ping_monitor(host=args.host, count=args.count, interval=args.interval, port=args.port)
        elif cmd == "share":
            from kit_py.dev_tools import run_lan_share
            run_lan_share(target_path=args.path, port=args.port)
        elif cmd == "ports":
            from kit_py.dev_tools import kill_port, list_listening_ports
            if args.kill:
                kill_port(args.kill)
            else:
                list_listening_ports(as_json=args.json)
        elif cmd == "launcher":
            from kit_py.dev_tools import launch_quick_launcher
            return launch_quick_launcher()
        elif cmd == "clean":
            from kit_py.scanner import clear_scan_cache
            removed = clear_scan_cache()
            print("✓ Cleared local threat scanner cache." if removed else "✓ Scan cache is already clean.")
        elif cmd == "scan":
            from kit_py.scanner import scan_target
            scan_target(args.path, check_vt=args.vt, vt_key=args.vt_key, as_json=args.json, use_cache=not args.no_cache)
        elif cmd == "watch":
            from kit_py.game_watch import run_watchdog
            run_watchdog(interval=args.interval, top_n=args.top, cpu_threshold=args.threshold, duration_secs=args.duration, log_csv=args.log)
        elif cmd == "dl":
            from kit_py.media_dl import download_url
            download_url(args.url, args.output_dir, args.quality, args.audio_only, args.audio_format, args.clip, args.subs, args.info_only)
        elif cmd == "audio":
            from kit_py.audio_tools import run_audio_extract
            run_audio_extract(args.source, args.output, args.format, args.bitrate, args.normalize)
        elif cmd == "silence":
            from kit_py.audio_tools import run_silence_strip
            run_silence_strip(args.input, args.output, args.threshold_db, args.min_silence)
        elif cmd in {"pass", "encrypt", "decrypt", "shred"}:
            from kit_py.security_tools import decrypt_file, encrypt_file, generate_passwords, shred_file
            if cmd == "pass":
                generate_passwords(args.length, not args.no_symbols, args.passphrase, args.words, args.count, args.copy)
            elif cmd == "encrypt":
                encrypt_file(args.input, args.output, args.password)
            elif cmd == "decrypt":
                decrypt_file(args.input, args.output, args.password)
            else:
                shred_file(args.target, args.passes)
        elif cmd == "meta":
            from kit_py.meta_tools import inspect_or_strip_meta
            inspect_or_strip_meta(args.input, args.strip, args.output, args.json)
        elif cmd == "ns":
            from kit_py.net_speed import run_speedtest
            run_speedtest(size_mb=args.size_mb, as_json=args.json)
        elif cmd == "textract":
            from kit_py.textract_tools import run_textract
            run_textract(args.input, args.clip, args.output, args.copy)
        elif cmd == "ui":
            from kit_py.web_ui import launch_ui
            launch_ui(port=args.port, open_browser=not args.no_open)
        elif cmd == "media":
            from kit_py.media_conv import convert_media
            convert_media(args.input, args.output, start=args.start, end=args.end, crf=args.crf)
        elif cmd == "img":
            from kit_py.image_tools import process_image
            process_image(args.input, output_path=args.output, target_format=args.format, resize_spec=args.resize, quality=args.quality, strip_exif=args.strip_exif)
        elif cmd == "pdf":
            from kit_py.pdf_tools import extract_pdf_text, merge_pdfs, split_pdf
            if args.pdf_action == "merge":
                merge_pdfs(args.inputs, args.output)
            elif args.pdf_action == "split":
                split_pdf(args.input, args.pages, args.output)
            elif args.pdf_action == "text":
                extract_pdf_text(args.input, args.output)
        elif cmd == "qr":
            from kit_py.qr_tools import render_qr
            render_qr(args.payload, args.output)
        elif cmd in {"hash", "dedup", "encode", "json", "doctor"}:
            from kit_py.native_fallback import run_dedup, run_doctor, run_encode, run_hash, run_json
            if cmd == "hash":
                run_hash(args.files, algo=args.algo, check=args.check)
            elif cmd == "dedup":
                run_dedup(args.dir, min_size=args.min_size, as_json=args.json)
            elif cmd == "encode":
                run_encode(args.mode, args.input)
            elif cmd == "json":
                run_json(args.input, minify=args.minify, query=args.query)
            else:
                run_doctor()
        return 0
    except Exception as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
