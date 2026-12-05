"""The submission packager: what it refuses to pack, and that it never writes an unencrypted archive."""
import importlib.util
import shutil
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("package_submission", ROOT / "scripts" / "package_submission.py")
pkg = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pkg)


def _tree(tmp_path, files):
    for rel, data in files.items():
        p = tmp_path / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)
    return tmp_path


REQ = {r: b"%PDF-1.7\n\0binary" for r in pkg.REQUIRED}


def test_clean_tree_passes(tmp_path):
    root = _tree(tmp_path, {**REQ, "app/main.py": b"print('hi')\n", ".env.example": b"LLM_API_KEY=\n"})
    assert pkg.check(sorted([*REQ, "app/main.py", ".env.example"]), root) == []


@pytest.mark.parametrize("rel", [".env", "backups/db.sql", ".claude/launch.json", ".git/config", "app/__pycache__/x.pyc"])
def test_excluded_paths_are_refused(tmp_path, rel):
    root = _tree(tmp_path, {**REQ, rel: b"x"})
    assert any("excluded path" in p for p in pkg.check(sorted([*REQ, rel]), root))


def test_institute_name_and_keys_are_refused(tmp_path):
    root = _tree(tmp_path, {**REQ, "docs/a.md": b"Made at IIT " + b"BBS", "docs/b.md": b"key sk-" + b"a" * 30,
                            "README.md": b"LLM_API_KEY=your_api_key_here\n", "data/prof.csv": b"Prof. A. Kumar\n"})
    problems = pkg.check(sorted([*REQ, "docs/a.md", "docs/b.md", "README.md", "data/prof.csv"]), root)
    assert "names the institute: docs/a.md" in problems
    assert "looks like a real API key: docs/b.md" in problems
    assert not any("README.md" in p or "prof.csv" in p for p in problems), "placeholders and professor names are fine"


def test_missing_required_files(tmp_path):
    root = _tree(tmp_path, {"app/main.py": b"x"})
    problems = pkg.check(["app/main.py"], root, require_demo=True)
    assert sum("required file missing" in p for p in problems) == len(pkg.REQUIRED) + 1


def test_never_writes_without_encryption(tmp_path, monkeypatch):
    root = _tree(tmp_path, {"a.txt": b"x"})
    monkeypatch.setattr(pkg, "backend", lambda: None)   # as on a machine with neither pyzipper nor 7-Zip
    with pytest.raises(SystemExit):
        pkg.build(["a.txt"], tmp_path / "out.zip", "password123", root, use=None)
    assert not (tmp_path / "out.zip").exists()


def test_the_repository_itself_passes_the_checks():
    if not shutil.which("git") or not (ROOT / ".git").exists():
        pytest.skip("Requires git checkout and submission PDFs (excluded from the runtime Docker image).")
    files, _ = pkg.collect()
    assert pkg.check(files) == []
    assert not any(f == ".env" or f.startswith(("backups/", ".claude/", ".git/")) for f in files)
