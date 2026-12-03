import os
import tempfile
import sys
import subprocess
from urllib.parse import urlparse, urlunparse
import pytest

# Ensure all tests use the deterministic FakeLLM with zero network access
os.environ["LLM_MODEL"] = "fake"
# Engine/service tests are hermetic: no mirroring of in-memory state to PostgreSQL
os.environ["EBUDDY_DB_SYNC"] = "off"
os.environ["LITELLM_TELEMETRY"] = "False"
os.environ["LITELLM_LOCAL_MODEL_COST_MAP"] = "True"
# Admin endpoints open unless a test opts in: an ADMIN_TOKEN in the shell or container must not change results
os.environ["ADMIN_TOKEN"] = ""
# Scorecard tests write their reports here instead of overwriting the committed files in docs/
os.environ.setdefault("EBUDDY_REPORTS_DIR", tempfile.mkdtemp(prefix="ebuddy_reports_"))

def _default_test_db_url() -> str:
    """ebuddy_test on the same server as DATABASE_URL (host 'db' inside the compose network), else local 127.0.0.1."""
    base = (os.getenv("DATABASE_URL") or "").replace("postgresql+psycopg://", "postgresql://")
    if base.startswith("postgresql://") and "@" in base:
        return urlunparse(urlparse(base)._replace(path="/ebuddy_test"))
    return "postgresql://ebuddy_user:ebuddy_password@127.0.0.1:5432/ebuddy_test"


_DEFAULT_TEST_DB_URL = _default_test_db_url()


def _normalize_test_db_url(raw_url: str) -> str:
    url = raw_url.strip()
    if not os.path.exists("/.dockerenv"):
        url = url.replace("@db:", "@127.0.0.1:").replace("@localhost:", "@127.0.0.1:")
    return url


def _extract_db_name(url: str) -> str:
    return urlparse(url).path.lstrip("/").split("?")[0]


_TEST_DB_URL = _normalize_test_db_url(os.getenv("TEST_DATABASE_URL") or _DEFAULT_TEST_DB_URL)
_TEST_DB_NAME = _extract_db_name(_TEST_DB_URL)
if _TEST_DB_NAME != "ebuddy_test":
    raise RuntimeError(
        f"Refusing to run tests against database '{_TEST_DB_NAME}': "
        "effective test database must be 'ebuddy_test'."
    )

# Set DB environment variables BEFORE any app module is imported
os.environ["TEST_DATABASE_URL"] = _TEST_DB_URL
os.environ["DATABASE_URL"] = _TEST_DB_URL
os.environ["LOCAL_DATABASE_URL"] = _TEST_DB_URL


def _recreate_and_seed_test_db() -> None:
    """Create/recreate and seed ebuddy_test before test collection imports app.*."""
    import psycopg

    parsed = urlparse(_TEST_DB_URL.replace("postgresql+psycopg://", "postgresql://"))
    admin_url = urlunparse(parsed._replace(path="/postgres"))
    with psycopg.connect(admin_url, autocommit=True, connect_timeout=5) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT pg_terminate_backend(pid)
                FROM pg_stat_activity
                WHERE datname = 'ebuddy_test' AND pid <> pg_backend_pid();
                """
            )
            cur.execute("DROP DATABASE IF EXISTS ebuddy_test;")
            cur.execute("CREATE DATABASE ebuddy_test;")

    repo_root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    env = os.environ.copy()
    env["TEST_DATABASE_URL"] = _TEST_DB_URL
    env["DATABASE_URL"] = _TEST_DB_URL
    env["LOCAL_DATABASE_URL"] = _TEST_DB_URL
    subprocess.run(
        [sys.executable, os.path.join(repo_root, "scripts", "seed_loader.py"), "--reset"],
        cwd=repo_root,
        env=env,
        check=True,
    )


def pytest_configure(config):
    # The engine/service suite is hermetic and runs without PostgreSQL; only the database tests need it.
    # When PostgreSQL is reachable, ebuddy_test is dropped, recreated and seeded (never the dev database).
    try:
        _recreate_and_seed_test_db()
        os.environ["EBUDDY_TEST_DB_READY"] = "1"
    except Exception as e:  # PostgreSQL not running: the hermetic suite still runs
        os.environ["EBUDDY_TEST_DB_READY"] = "0"
        print(f"[conftest] ebuddy_test not prepared ({str(e).splitlines()[0][:120]}); the PostgreSQL tests (tests/test_db_dependent.py) will fail.")


@pytest.fixture(scope="session", autouse=True)
def setup_test_database():
    """Fail-fast guard verifying app.config points to ebuddy_test."""
    from app.config import settings

    effective_name = _extract_db_name(settings.effective_db_url)
    if effective_name != "ebuddy_test":
        pytest.fail(
            f"Fail-fast guard: settings.effective_db_url resolved to '{effective_name}' instead of 'ebuddy_test'."
        )


@pytest.fixture(autouse=True)
def block_llm_network(monkeypatch):
    """Enforce zero-outbound network access for LLMs during test runs."""
    monkeypatch.setenv("LLM_MODEL", "")
    monkeypatch.setenv("LITELLM_TELEMETRY", "False")
    monkeypatch.setenv("LITELLM_LOCAL_MODEL_COST_MAP", "True")
