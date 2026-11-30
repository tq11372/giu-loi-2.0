"""Safe Git-Tracked Submission ZIP Builder (`backend/scripts/build_clean_submission_zip.py`).

Packages ONLY clean Git-tracked source/deliverable files (`git ls-files`, excluding
internal agent state files like `AGENT_STATE.md` and any `.env` secret files) into
`giu-loi-2.0-clean-submission.zip` and verifies ZERO leaked Google/OpenAI/private-key
secret tokens exist inside the archive.
"""

from __future__ import annotations

import re
import subprocess
import tempfile
import zipfile
from pathlib import Path

_SECRET_PATTERNS: tuple[tuple[str, re.Pattern[bytes]], ...] = (
    ("Google API key", re.compile(rb"AIzaSy[A-Za-z0-9_-]{30,}")),
    ("OpenAI API key", re.compile(rb"sk-(?:proj-)?[A-Za-z0-9_-]{24,}")),
    ("Groq API key", re.compile(rb"\bgsk_[A-Za-z0-9]{30,}")),
    ("GitHub access token", re.compile(rb"\b(?:gh[pousr]_|github_pat_)[A-Za-z0-9_]{30,}")),
    (
        "Hosted PostgreSQL credential",
        re.compile(
            rb"postgres(?:ql)?(?:\+pg8000)?://[^/\s:@]+:[^/\s@]+@[^/\s]+"
            rb"(?:\.neon\.tech|\.supabase\.(?:co|com))\b",
            re.I,
        ),
    ),
    ("Private key block", re.compile(rb"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
)

_EXCLUDED_REL_PATHS = frozenset({"AGENT_STATE.md"})


def build_clean_zip() -> Path:
    repo_root = Path(__file__).resolve().parents[2]
    out_zip = repo_root / "giu-loi-2.0-clean-submission.zip"

    proc = subprocess.run(
        ["git", "-C", str(repo_root), "ls-files", "-z"],
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    tracked_files = [name for name in proc.stdout.split("\0") if name]
    if not tracked_files:
        raise RuntimeError("No git-tracked files found.")

    # Publish only a fully scanned archive. A failed check keeps the prior ZIP intact.
    with tempfile.TemporaryDirectory(dir=repo_root) as staging:
        staged_zip = Path(staging) / out_zip.name
        with zipfile.ZipFile(staged_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            _write_sources(repo_root, tracked_files, zf)
        staged_zip.replace(out_zip)
    return out_zip


def _write_sources(repo_root: Path, tracked_files: list[str], zf: zipfile.ZipFile) -> None:
    for rel_path in tracked_files:
        if rel_path in _EXCLUDED_REL_PATHS:
            continue
        name = Path(rel_path).name.lower()
        if name == ".env" or (name.startswith(".env.") and name != ".env.example"):
            raise RuntimeError(f"Refusing to package secret file: {rel_path}")
        abs_file = repo_root / rel_path
        if abs_file.is_file():
            raw_bytes = abs_file.read_bytes()
            for label, pat in _SECRET_PATTERNS:
                if pat.search(raw_bytes):
                    raise RuntimeError(f"{label} pattern detected in {rel_path}!")
            zf.write(abs_file, arcname=f"giu-loi-2.0/{rel_path}")


if __name__ == "__main__":
    z = build_clean_zip()
    print(f"Clean submission ZIP created (0 secrets, clean tracked files only) -> {z}")
