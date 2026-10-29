#!/usr/bin/env python3
from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import List, Optional

from kit_py.auto_bootstrap import DEFAULT_DL_DIR

HELP_BANNER = """
Kit (v2.0) — High-Speed Hybrid CLI & Local Security Workstation
===============================================================

THREAT & SECURITY
  kit scan <path> [--no-cache] [--json]   Local PE binary dissector, magic-byte & DFA malware scanner
  kit watch [-i 2] [--threshold 15]       Game watchdog & anti-evasion stealth miner hunter
  kit pass [len] [-p] [-w 5] [-c 3]       CSPRNG password & multi-word passphrase generator
  kit encrypt <file> [-p PASS]            AES-256-GCM authenticated file encryption (.kitenc)
  kit decrypt <file.kitenc> [-p PASS]     AES-256-GCM authenticated file decryption
  kit shred <file> [-p 3]                 Multi-pass cryptographic file shredder
  kit meta <file> [--strip] [--json]      Inspect or scrub EXIF, GPS & PDF metadata

MEDIA & AUDIO
  kit dl <url> [-q 1080] [-x] [--clip]    Download video/audio streams (auto-merges via FFmpeg)
  kit audio <src> [-f mp3] [-b 320k] [-n] Extract audio from file/URL with EBU R128 normalization
  kit silence <file> [-t -38] [-d 0.35]   Strip dead-air silence from audio or video recordings
  kit media <in> -o <out> [--crf 23]      Convert/trim video or audio containers
  kit img <in> [-f webp] [-r 1920x1080]   Resize, convert & strip EXIF from images

DOCUMENTS & OCR
  kit textract [file | --clip] [--copy]   Offline OCR text extraction from images, PDFs or clipboard
  kit pdf <merge|split|text> ...          Merge PDFs, split page ranges, or extract text

NETWORK, WEB UI & DEV UTILITIES
  kit ui [-p 8420]                        Launch KIT // STUDIO v2.0 browser workstation
  kit ns [-s 15] [--json]                 Multi-threaded network speed, ping & jitter benchmark
  kit qr <payload> [-o qr.png]            Generate terminal ASCII & PNG QR codes
  kit hash <files...> [-a sha256]         Compute or verify file cryptographic digests
  kit dedup [dir] [--min-size 1024]       Locate duplicate files by size and content hash
  kit encode <mode> [input]               Base64, Hex, JWT decoder & UUIDv4 generator
  kit json [file] [-m] [-q key.path]      Format, minify or query JSON data

SYSTEM & HELP
  kit update [--check] [--no-deps]        Pull latest version from GitHub & upgrade packages
  kit help [command]                      Show this command reference or flags for a specific tool
  kit clean                               Clear local scan cache and temporary session artifacts
  kit doctor                              Verify Python, FFmpeg, Crypto, OCR & system dependencies
  kit setup                               Install or upgrade optional toolkit dependencies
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
    print("\nTip: Run 'kit help <command>' (e.g. 'kit help scan' or 'kit help watch') for tool-specific flags.")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="kit",
        description="Kit (v2.0): High-Speed CLI & Local Security Workstation",
    )
    sub = parser.add_subparsers(dest="command", required=False)

    p_upd = sub.add_parser("update", help="Update Kit to the latest version from GitHub and upgrade dependencies")
    p_upd.add_argument("--check", action="store_true", help="Only check if new commits are available on GitHub")
    p_upd.add_argument("--no-deps", action="store_true", help="Pull latest Git code without running pip package upgrades")

    p_help = sub.add_parser("help", help="Show command guide or detailed help for a specific tool")
    p_help.add_argument("topic", nargs="?", help="Optional command name (e.g. scan, watch, dl, ui)")

    p_scan = sub.add_parser("scan", help="Local PE binary dissector, magic-byte & DFA malware scanner")
    p_scan.add_argument("path", type=Path, help="File or directory path to scan")
    p_scan.add_argument("--no-cache", action="store_true", help="Bypass incremental mtime/size cache and force full scan")
    p_scan.add_argument("--vt", action="store_true", help="Optional VirusTotal SHA-256 lookup (requires API key)")
    p_scan.add_argument("--vt-key", help="VirusTotal API key")
    p_scan.add_argument("--json", action="store_true", help="Output structured JSON report")

    p_watch = sub.add_parser("watch", help="Monitor background resource usage to catch stealth cryptominers")
    p_watch.add_argument("-i", "--interval", type=float, default=2.0, help="Sampling interval in seconds (default: 2.0)")
    p_watch.add_argument("-t", "--top", type=int, default=5, help="Number of top processes to track per sample")
    p_watch.add_argument("--threshold", type=float, default=15.0, help="CPU %% spike threshold for anomaly alerts")
    p_watch.add_argument("-d", "--duration", type=int, help="Optional duration in seconds before auto-stopping")
    p_watch.add_argument("-l", "--log", type=Path, help="Custom output path for session CSV log")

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

    p_ui = sub.add_parser("ui", help="Launch Web UI")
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
        if cmd == "update":
            from kit_py.auto_bootstrap import run_self_update
            run_self_update(skip_deps=args.no_deps, check_only=args.check)
        elif cmd == "setup":
            from kit_py.auto_bootstrap import ensure_dependencies
            ensure_dependencies(force=True)
        elif cmd == "clean":
            from kit_py.scanner import clear_scan_cache
            removed = clear_scan_cache()
            print("✓ Cleared local threat scanner cache." if removed else "✓ Scan cache is already clean.")
        elif cmd == "scan":
            from kit_py.scanner import scan_target
            scan_target(
                args.path,
                check_vt=args.vt,
                vt_key=args.vt_key,
                as_json=args.json,
                use_cache=not args.no_cache,
            )
        elif cmd == "watch":
            from kit_py.game_watch import run_watchdog
            run_watchdog(
                interval=args.interval,
                top_n=args.top,
                cpu_threshold=args.threshold,
                duration_secs=args.duration,
                log_csv=args.log,
            )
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

