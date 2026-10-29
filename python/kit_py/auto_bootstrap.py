from __future__ import annotations

import importlib.util
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

MAX_IMAGE_PIXELS = 64_000_000
REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DL_DIR = Path("D:/kit/downloads") if os.name == "nt" else Path("./downloads")
GITHUB_REMOTE_URL = "https://github.com/LimitlessDaoist/Kit.git"

REQUIRED_PACKAGES: Dict[str, str] = {
    "yt_dlp": "yt-dlp>=2024.8.6",
    "imageio_ffmpeg": "imageio-ffmpeg>=0.5.1",
    "PIL": "Pillow>=10.0.0",
    "pypdf": "pypdf>=4.0.0",
    "qrcode": "qrcode>=7.4.2",
    "cryptography": "cryptography>=42.0.0",
    "psutil": "psutil>=5.9.0",
    "rapidocr_onnxruntime": "rapidocr-onnxruntime>=1.3.0",
}


def ensure_dependencies(force: bool = False, packages: List[str] | None = None) -> None:
    targets = packages if packages is not None else ["yt_dlp", "imageio_ffmpeg", "PIL", "pypdf", "qrcode", "cryptography", "psutil"]
    missing_specs: List[str] = []
    for mod_name in targets:
        if mod_name not in REQUIRED_PACKAGES:
            raise ValueError(f"Security policy: package '{mod_name}' is not in the allowed package list.")
        pip_spec = REQUIRED_PACKAGES[mod_name]
        if force or importlib.util.find_spec(mod_name) is None:
            missing_specs.append(pip_spec)
    if not missing_specs:
        return
    print(f"[Kit] Updating Python packages ({', '.join(missing_specs)})...")
    subprocess.run(
        [sys.executable, "-m", "pip", "install", "--disable-pip-version-check", "--upgrade"] + missing_specs,
        check=True,
    )


def get_ffmpeg_path() -> Optional[str]:
    sys_ffmpeg = shutil.which("ffmpeg")
    if sys_ffmpeg:
        return sys_ffmpeg
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return None


def copy_to_clipboard(text: str) -> bool:
    try:
        if os.name == "nt":
            subprocess.run(["clip"], input=text.encode("utf-16le"), check=True)
            return True
        for cmd in (["pbcopy"], ["wl-copy"], ["xclip", "-selection", "clipboard"]):
            if shutil.which(cmd[0]):
                subprocess.run(cmd, input=text.encode("utf-8"), check=True)
                return True
    except Exception:
        pass
    return False


def run_self_update(skip_deps: bool = False, check_only: bool = False) -> Dict[str, Any]:
    print("Kit Self-Updater (v2.0)")
    print("=======================")
    print(f"Installation Root : {REPO_ROOT}")

    result: Dict[str, Any] = {
        "repo_root": str(REPO_ROOT),
        "old_commit": "unknown",
        "new_commit": "unknown",
        "commits_pulled": 0,
        "updated_git": False,
        "updated_deps": False,
        "messages": [],
    }

    git_bin = shutil.which("git")
    git_dir = REPO_ROOT / ".git"

    if git_bin and git_dir.exists():
        try:
            subprocess.run([git_bin, "config", "core.fileMode", "false"], cwd=REPO_ROOT, capture_output=True)
            old_rev = subprocess.run(
                [git_bin, "rev-parse", "--short", "HEAD"],
                cwd=REPO_ROOT,
                capture_output=True,
                text=True,
            ).stdout.strip() or "unknown"
            result["old_commit"] = old_rev
            result["new_commit"] = old_rev

            rem = subprocess.run([git_bin, "remote"], cwd=REPO_ROOT, capture_output=True, text=True).stdout.split()
            if "origin" not in rem:
                subprocess.run([git_bin, "remote", "add", "origin", GITHUB_REMOTE_URL], cwd=REPO_ROOT, capture_output=True)

            print(f"Current Version   : commit {old_rev}")
            print("Checking GitHub   : fetching origin/main...")
            fetch_res = subprocess.run(
                [git_bin, "fetch", "origin", "main"],
                cwd=REPO_ROOT,
                capture_output=True,
                text=True,
                timeout=20,
            )

            if fetch_res.returncode == 0:
                behind_out = subprocess.run(
                    [git_bin, "rev-list", "--count", "HEAD..origin/main"],
                    cwd=REPO_ROOT,
                    capture_output=True,
                    text=True,
                ).stdout.strip()
                behind_count = int(behind_out) if behind_out.isdigit() else 0

                if check_only:
                    if behind_count > 0:
                        msg = f"Update available! {behind_count} new commit(s) on origin/main. Run 'kit update' to install."
                        print(f"  [!] {msg}")
                    else:
                        msg = f"Kit is already on the latest version (commit {old_rev})."
                        print(f"  [OK] {msg}")
                    result["commits_pulled"] = behind_count
                    result["messages"].append(msg)
                    return result

                if behind_count > 0:
                    print(f"Pulling {behind_count} new commit(s) from origin/main...")
                    pull_res = subprocess.run(
                        [git_bin, "pull", "--rebase", "--autostash", "origin", "main"],
                        cwd=REPO_ROOT,
                        capture_output=True,
                        text=True,
                        timeout=30,
                    )
                    if pull_res.returncode == 0:
                        new_rev = subprocess.run(
                            [git_bin, "rev-parse", "--short", "HEAD"],
                            cwd=REPO_ROOT,
                            capture_output=True,
                            text=True,
                        ).stdout.strip() or old_rev
                        result["new_commit"] = new_rev
                        result["commits_pulled"] = behind_count
                        result["updated_git"] = True
                        msg = f"Updated Git repository: {old_rev} -> {new_rev} ({behind_count} commit(s))."
                        print(f"  [OK] {msg}")
                        result["messages"].append(msg)
                    else:
                        err = (pull_res.stderr or pull_res.stdout).strip()
                        msg = f"Git pull encountered an issue: {err}"
                        print(f"  [!] {msg}")
                        result["messages"].append(msg)
                else:
                    msg = f"Git repository is already on the latest commit ({old_rev})."
                    print(f"  [OK] {msg}")
                    result["messages"].append(msg)
            else:
                msg = "Could not reach GitHub remote. Continuing with local maintenance."
                print(f"  [--] {msg}")
                result["messages"].append(msg)
        except Exception as exc:
            msg = f"Git update check skipped: {exc}"
            print(f"  [--] {msg}")
            result["messages"].append(msg)

    if check_only:
        return result

    pycache_removed = 0
    for pyc_dir in (REPO_ROOT / "python").rglob("__pycache__"):
        try:
            shutil.rmtree(pyc_dir, ignore_errors=True)
            pycache_removed += 1
        except Exception:
            pass
    if pycache_removed:
        print(f"  [OK] Cleared {pycache_removed} bytecode cache folder(s).")

    if not skip_deps:
        try:
            ensure_dependencies(force=True)
            result["updated_deps"] = True
            msg = "Upgraded core Python dependencies (yt-dlp, Pillow, pypdf, cryptography, psutil)."
            print(f"  [OK] {msg}")
            result["messages"].append(msg)
        except Exception as exc:
            msg = f"Dependency upgrade warning: {exc}"
            print(f"  [!] {msg}")
            result["messages"].append(msg)

    rust_exe = REPO_ROOT / "target" / "release" / ("kit.exe" if os.name == "nt" else "kit")
    cargo_bin = shutil.which("cargo")
    if rust_exe.exists() and cargo_bin:
        print("Rebuilding native Rust binary (cargo build --release)...")
        subprocess.run([cargo_bin, "build", "--release"], cwd=REPO_ROOT)

    print("\n✓ Kit update finished.")
    return result
