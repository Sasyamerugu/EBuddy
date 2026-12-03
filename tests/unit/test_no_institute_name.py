"""Submission rule: code, data and docs must not reveal the institute's name (use the team code).

Professor names are data and stay as they are; this only looks for the institute name, its short forms,
its web domain, and the city/state that would identify it.
"""
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PATTERN = re.compile(rb"bhubaneswar|bhubaneshwar|iit[ _-]?bbs|iitbbs|odisha|\bbbsr\b", re.I)
SKIP = {"tests/unit/test_no_institute_name.py", "scripts/package_submission.py"}  # both hold the search pattern


def test_no_tracked_file_names_the_institute():
    files = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True).stdout.splitlines()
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
    files = subprocess.run(["git", "ls-files", "*.xlsx"], cwd=ROOT, capture_output=True, text=True).stdout.splitlines()
    bad = [f for f in files if any(PATTERN.search(zipfile.ZipFile(ROOT / f).read(n)) for n in zipfile.ZipFile(ROOT / f).namelist())]
    assert not bad, bad
