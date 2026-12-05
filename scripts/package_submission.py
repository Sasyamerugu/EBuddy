"""Build the end-term submission archive: 0000_endterm_submission.zip (AES-256, password-protected).

What goes in
  - every file tracked by git (so .git, .env, backups/, .claude/, caches and local outputs stay out),
  - the demo video demo/0000_demo.mp4 if it exists (it is not tracked: too large for git).
Everything is placed under one top folder, 0000_endterm_submission/.

Checks before anything is written (the archive is not built if one fails)
  - no excluded path slipped in (.env, backups/, .claude/, .git/),
  - no file names the institute (same rule as tests/unit/test_no_institute_name.py; professor names are data
    and are not touched),
  - no file holds something that looks like a real API key,
  - the three required PDFs are present; a missing demo video is reported, not fatal (--require-demo makes it fatal).

Password
  Read from the EBUDDY_ZIP_PASSWORD environment variable, otherwise asked for twice at the prompt.
  It is never printed, logged or written to disk.

Encryption backends (first one available is used)
  1. pyzipper (pip install pyzipper)        -> AES-256
  2. 7-Zip    (7z / 7za on PATH or in Program Files) -> AES-256
  No backend: the script stops and says what to install. It never falls back to an unencrypted archive.

Usage
  python scripts/package_submission.py --dry-run          # list contents and run the checks, write nothing
  python scripts/package_submission.py                    # build ../0000_endterm_submission.zip
  python scripts/package_submission.py --out D:/send/x.zip --require-demo
"""
from __future__ import annotations

import argparse
import base64
import getpass
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TEAM = "0000"
TOP = f"{TEAM}_endterm_submission"
DEFAULT_OUT = ROOT.parent / f"{TOP}.zip"   # outside the repo, so the archive never packs itself
DEMO = "demo/0000_demo.mp4"
REQUIRED = ["report/0000_endterm_report.pdf", "product/0000_ux_design.pdf", "data/survey_summary.pdf"]

# The institute's name, short forms and identifying place names, kept encoded so this script does not spell
# out the very name it hides. tests/unit/test_no_institute_name.py holds the same value.
_NAME_PATTERN = "Ymh1YmFuZXN3YXJ8Ymh1YmFuZXNod2FyfGJodWJuZXN3YXJ8aWl0WyBfLi1dKmJic3xpaXRiYnN8b2Rpc2hhfG9yaXNzYXxcYmJic3JcYnxcYmphdG5pXGJ8XGJhcmd1bFxi"
INSTITUTE = re.compile(base64.b64decode(_NAME_PATTERN), re.I)
SECRET = re.compile(rb"(?m)sk-[A-Za-z0-9]{20,}|AIza[0-9A-Za-z_-]{30,}|^\s*LLM_API_KEY\s*=\s*(?!your_|<)[^\s#]{8,}")
EXCLUDED = re.compile(r"(^|/)(\.git|backups|\.claude|__pycache__|\.pytest_cache)(/|$)|(^|/)\.env$|(^|/)[^/]*\.env$")
NAME_SCAN_SKIP: set[str] = set()  # the pattern is encoded, so no file needs skipping


def tracked_files(root: Path = ROOT) -> list[str]:
    out = subprocess.run(["git", "ls-files", "-z"], cwd=root, capture_output=True, check=True).stdout
    return sorted(p for p in out.decode("utf-8").split("\0") if p and (root / p).is_file())


def collect(root: Path = ROOT) -> tuple[list[str], list[str]]:
    """Files to pack and notes for the report."""
    files, notes = tracked_files(root), []
    if (root / DEMO).is_file():
        files.append(DEMO)
    else:
        notes.append(f"demo video missing: {DEMO} (record it, then run this again)")
    return sorted(set(files)), notes


def _text_parts(path: Path, rel: str) -> list[bytes]:
    data = path.read_bytes()
    if rel.endswith((".xlsx", ".docx", ".pptx")):
        try:
            with zipfile.ZipFile(path) as z:
                return [z.read(n) for n in z.namelist()]
        except zipfile.BadZipFile:
            return [data]
    if b"\0" in data[:8000]:      # other binaries (images, PDFs, video): their sources are scanned instead
        return []
    return [data]


def check(files: list[str], root: Path = ROOT, require_demo: bool = False) -> list[str]:
    """Problems that must stop the build (empty list = good to go)."""
    problems = []
    for rel in files:
        if EXCLUDED.search(rel) and not rel.endswith(".env.example"):
            problems.append(f"excluded path would be packed: {rel}")
            continue
        for part in _text_parts(root / rel, rel):
            if rel not in NAME_SCAN_SKIP and INSTITUTE.search(part):
                problems.append(f"names the institute: {rel}")
                break
            if SECRET.search(part):
                problems.append(f"looks like a real API key: {rel}")
                break
    for req in REQUIRED:
        if req not in files:
            problems.append(f"required file missing: {req}")
    if require_demo and DEMO not in files:
        problems.append(f"required file missing: {DEMO}")
    return problems


def _seven_zip() -> str | None:
    for name in ("7z", "7za"):
        if shutil.which(name):
            return shutil.which(name)
    for base in (os.environ.get("ProgramFiles", r"C:\Program Files"), os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")):
        exe = Path(base) / "7-Zip" / "7z.exe"
        if exe.is_file():
            return str(exe)
    return None


def backend() -> str | None:
    try:
        import pyzipper  # noqa: F401
        return "pyzipper"
    except ImportError:
        return "7z" if _seven_zip() else None


def build(files: list[str], out: Path, password: str, root: Path = ROOT, use: str | None = None) -> Path:
    use = use or backend()
    out.parent.mkdir(parents=True, exist_ok=True)
    if out.exists():
        out.unlink()
    if use == "pyzipper":
        import pyzipper
        with pyzipper.AESZipFile(out, "w", compression=pyzipper.ZIP_DEFLATED, encryption=pyzipper.WZ_AES) as z:
            z.setpassword(password.encode("utf-8"))
            z.setencryption(pyzipper.WZ_AES, nbits=256)
            for rel in files:
                z.write(root / rel, f"{TOP}/{rel}")
        return out
    if use == "7z":
        exe = _seven_zip()
        with tempfile.TemporaryDirectory() as tmp:
            stage = Path(tmp) / TOP
            for rel in files:
                dst = stage / rel
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(root / rel, dst)
            # -p with the password as one argument: it is not echoed; -mem=AES256 encrypts every entry
            subprocess.run([exe, "a", "-tzip", "-mem=AES256", f"-p{password}", "-y", str(out.resolve()), TOP],
                           cwd=tmp, check=True, stdout=subprocess.DEVNULL)
        return out
    raise SystemExit("No encryption tool found. Install one of:\n  pip install pyzipper\n  7-Zip (https://www.7-zip.org/)\n"
                     "The archive is never written without a password.")


def _password() -> str:
    pw = os.environ.get("EBUDDY_ZIP_PASSWORD")
    if pw:
        return pw
    pw = getpass.getpass("Archive password: ")
    if pw != getpass.getpass("Repeat password: "):
        raise SystemExit("Passwords do not match; nothing was written.")
    if len(pw) < 8:
        raise SystemExit("Use at least 8 characters; nothing was written.")
    return pw


def verify(out: Path, files: list[str], password: str, use: str) -> None:
    """Re-open the archive: every entry encrypted, names match, and the password opens one entry."""
    if use == "pyzipper":
        import pyzipper
        with pyzipper.AESZipFile(out) as z:
            infos = z.infolist()
            assert all(i.flag_bits & 0x1 for i in infos), "an entry is not encrypted"
            z.setpassword(password.encode("utf-8"))
            z.read(infos[0])
    else:
        with zipfile.ZipFile(out) as z:   # stdlib can list names and flags of an AES zip, not decrypt it
            infos = z.infolist()
            assert all(i.flag_bits & 0x1 for i in infos), "an entry is not encrypted"
    names = {i.filename for i in infos if not i.filename.endswith("/")}
    expected = {f"{TOP}/{f}" for f in files}
    assert names == expected, f"archive contents differ: missing {sorted(expected - names)[:5]}, extra {sorted(names - expected)[:5]}"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT, help=f"archive path (default: {DEFAULT_OUT})")
    ap.add_argument("--dry-run", action="store_true", help="list contents and run the checks; write nothing")
    ap.add_argument("--require-demo", action="store_true", help=f"fail if {DEMO} is missing")
    args = ap.parse_args(argv)

    files, notes = collect()
    size = sum((ROOT / f).stat().st_size for f in files)
    top = {}
    for f in files:
        top[f.split("/")[0] if "/" in f else "(top level)"] = top.get(f.split("/")[0] if "/" in f else "(top level)", 0) + 1
    print(f"{len(files)} files, {size / 1e6:.1f} MB before compression")
    for k in sorted(top):
        print(f"  {k:<22} {top[k]}")
    for n in notes:
        print(f"NOTE: {n}")

    problems = check(files, require_demo=args.require_demo)
    if problems:
        print("\nNot packed. Fix these first:")
        for p in problems:
            print(f"  - {p}")
        return 1
    print("Checks passed: no excluded paths, no institute name, no API keys, required PDFs present.")

    if args.dry_run:
        print(f"Dry run: nothing written. Encryption tool available: {backend() or 'none (see --help)'}")
        return 0
    use = backend()
    if not use:
        build(files, args.out, "", use=None)   # raises with install instructions
    pw = _password()
    out = build(files, args.out, pw, use=use)
    verify(out, files, pw, use)
    print(f"Wrote {out} ({out.stat().st_size / 1e6:.1f} MB, AES-256 via {use}). Share the password separately from the file.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
