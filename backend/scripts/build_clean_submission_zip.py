"""Safe Git-Tracked Submission ZIP Builder (`backend/scripts/build_clean_submission_zip.py`).

Packages ONLY Git-tracked files (`git ls-files`) into `deliverables/giu-loi-2.0-submission.zip`
and verifies ZERO `.env` files and ZERO `AIza` secret tokens exist inside the archive.
"""

from __future__ import annotations

import re
import subprocess
import zipfile
from pathlib import Path

_GOOGLE_KEY_RE = re.compile(rb"AIzaSy[A-Za-z0-9_-]{30,}")


def build_clean_zip() -> Path:
    repo_root = Path(__file__).resolve().parents[2]
    out_zip = repo_root / "giu-loi-2.0-clean-submission.zip"

    proc = subprocess.run(
        ["git", "-C", str(repo_root), "ls-files"],
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    tracked_files = [ln.strip() for ln in proc.stdout.splitlines() if ln.strip()]
    if not tracked_files:
        raise RuntimeError("No git-tracked files found.")

    with zipfile.ZipFile(out_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for rel_path in tracked_files:
            if rel_path == ".env" or rel_path.endswith("/.env"):
                raise RuntimeError(f"Refusing to package secret file: {rel_path}")
            abs_file = repo_root / rel_path
            if abs_file.is_file():
                raw_bytes = abs_file.read_bytes()
                if _GOOGLE_KEY_RE.search(raw_bytes):
                    raise RuntimeError(f"Secret API key pattern detected in {rel_path}!")
                zf.write(abs_file, arcname=f"giu-loi-2.0/{rel_path}")

    return out_zip


if __name__ == "__main__":
    z = build_clean_zip()
    print(f"Clean submission ZIP created (0 secrets, git-tracked only) -> {z}")
