"""Safe Clean Submission ZIP Builder (`backend/scripts/build_clean_submission_zip.py`).

Packages all tracked AND newly created non-ignored project files (`git ls-files --cached
--others --exclude-standard -z`) so newly added source/test/benchmark/deliverable files are
NEVER silently dropped, while strictly excluding secrets (`.env`), databases, caches,
generated archives, and internal working notes/audit reports. Scans every packaged byte for
leaked API keys / DB credentials / private keys before publishing the ZIP atomically.
"""

from __future__ import annotations

import hashlib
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

_EXCLUDED_REL_PATHS = frozenset(
    {
        "AGENT_STATE.md",
        "PROMPT_CAI_TIEN_GIU_LOI_2_0.txt",
        "giu-loi-2.0-clean-submission.zip",
    }
)

_EXCLUDED_FILENAME_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"^THAM_DINH_.*\.pdf$", re.IGNORECASE),
    re.compile(r"^PROMPT_.*\.txt$", re.IGNORECASE),
    re.compile(r".*\.(?:db|sqlite|sqlite3|db-wal|db-shm|zip|pyc|pyo)$", re.IGNORECASE),
)

_EXCLUDED_DIR_PARTS = frozenset(
    {
        ".git",
        ".venv",
        "venv",
        "node_modules",
        ".next",
        "__pycache__",
        ".pytest_cache",
        ".ruff_cache",
        ".mypy_cache",
    }
)


def _should_exclude(rel_path: str) -> bool:
    norm = rel_path.replace("\\", "/")
    if norm in _EXCLUDED_REL_PATHS:
        return True
    parts = Path(norm).parts
    if any(part in _EXCLUDED_DIR_PARTS for part in parts):
        return True
    filename = parts[-1] if parts else norm
    low_name = filename.lower()
    if low_name == ".env" or (low_name.startswith(".env.") and low_name != ".env.example"):
        return True
    return any(pat.match(filename) for pat in _EXCLUDED_FILENAME_PATTERNS)


def collect_clean_project_files(repo_root: Path) -> list[str]:
    """Return sorted relative POSIX paths for tracked + new non-ignored clean project files."""
    proc = subprocess.run(
        ["git", "-C", str(repo_root), "ls-files", "--cached", "--others", "--exclude-standard", "-z"],
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    candidates = sorted({name.replace("\\", "/") for name in proc.stdout.split("\0") if name})
    included: list[str] = []
    for rel_path in candidates:
        if _should_exclude(rel_path):
            continue
        if (repo_root / rel_path).is_file():
            included.append(rel_path)
    return included


def build_clean_zip() -> tuple[Path, int, str]:
    repo_root = Path(__file__).resolve().parents[2]
    out_zip = repo_root / "giu-loi-2.0-clean-submission.zip"

    clean_files = collect_clean_project_files(repo_root)
    if not clean_files:
        raise RuntimeError("No clean project files found.")

    # Publish only a fully scanned archive. A failed check keeps the prior ZIP intact.
    with tempfile.TemporaryDirectory(dir=repo_root) as staging:
        staged_zip = Path(staging) / out_zip.name
        with zipfile.ZipFile(staged_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            _write_sources(repo_root, clean_files, zf)
        sha256 = hashlib.sha256(staged_zip.read_bytes()).hexdigest()
        staged_zip.replace(out_zip)
    return out_zip, len(clean_files), sha256


def _write_sources(repo_root: Path, rel_paths: list[str], zf: zipfile.ZipFile) -> None:
    for rel_path in rel_paths:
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
    z, count, digest = build_clean_zip()
    print(f"Clean submission ZIP created ({count} files, 0 secrets, SHA-256={digest}) -> {z}")
