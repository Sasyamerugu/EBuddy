"""Submission rule: code, data and docs must not reveal the institute's name (use the team code).

Professor names are data and stay as they are; this only looks for the institute name, its short forms,
its web domain, and the city/state that would identify it.
"""
import base64
import re
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
# The institute's name, its short forms and the place names that would identify it, kept encoded so this
# guard does not spell out the very name it hides. scripts/package_submission.py holds the same value.
_NAME_PATTERN = "Ymh1YmFuZXN3YXJ8Ymh1YmFuZXNod2FyfGJodWJuZXN3YXJ8aWl0WyBfLi1dKmJic3xpaXRiYnN8b2Rpc2hhfG9yaXNzYXxcYmJic3JcYnxcYmphdG5pXGJ8XGJhcmd1bFxi"
PATTERN = re.compile(base64.b64decode(_NAME_PATTERN), re.I)
SKIP: set[str] = set()  # the pattern is encoded, so every file is scanned, this one included
_EXCLUDE_DIRS = {".git", "__pycache__", ".pytest_cache", "backups", ".claude"}


def _repo_files(suffix: str | None = None) -> list[str]:
    """Use git ls-files when in a git checkout; fall back to walking ROOT inside the Docker image."""
    if shutil.which("git") and (ROOT / ".git").exists():
        cmd = ["git", "ls-files"] + ([f"*{suffix}"] if suffix else [])
        return subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, check=True).stdout.splitlines()
    out = []
    for p in sorted(ROOT.rglob("*")):
        if not p.is_file() or any(part in _EXCLUDE_DIRS for part in p.parts):
            continue
        if suffix and not p.name.endswith(suffix):
            continue
        out.append(p.relative_to(ROOT).as_posix())
    return out


def test_no_tracked_file_names_the_institute():
    files = _repo_files()
    hits = []
    for f in files:
        if f in SKIP or f.endswith(".xlsx"):
            continue
        data = (ROOT / f).read_bytes() if (ROOT / f).exists() else b""
        if b"\0" in data[:8000]:
            continue
        m = PATTERN.search(data)
        if m:
            hits.append(f"{f}: {data[max(0, m.start() - 30):m.end() + 20]!r}")
    assert not hits, "Institute name found:\n" + "\n".join(hits[:20])


def test_spreadsheets_do_not_name_the_institute():
    import zipfile
    files = _repo_files(".xlsx")
    bad = [f for f in files if any(PATTERN.search(zipfile.ZipFile(ROOT / f).read(n)) for n in zipfile.ZipFile(ROOT / f).namelist())]
    assert not bad, bad
