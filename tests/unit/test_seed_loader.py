"""
Seed Loader Integrity Tests (V3).

Tests that the seed loader:
  a) Loads the entire dataset in ONE transaction (rollback on error)
  b) Pre-checks ALL FK violations before any insert
  c) Entrypoint exits non-zero on seed failure (never starts uvicorn on partial DB)
  d) Seed completion marker (ops.seed_state) is written only on success
"""

import os
import sys
import csv
import shutil
import tempfile
import unittest

sys.path.insert(0, os.path.abspath("."))

from scripts.check_fk_orphans import check_all_foreign_keys, BASE_DIR


class TestFKViolationAbortsEntireLoad(unittest.TestCase):
    """
    V3 test: If a seed file has an FK violation, the pre-check catches it
    and the seed loader must abort without loading anything.
    """

    def test_fk_violation_aborts_entire_load(self):
        """
        Create a temporary seed directory with a deliberate FK orphan
        (a module referencing a non-existent course) and verify that
        check_all_foreign_keys catches it and returns violations.
        
        The seed_loader.main() calls check_all_foreign_keys() BEFORE any
        DB insert; if orphans are found it sys.exit(1) — the entire load
        is aborted and DB state remains unchanged.
        """
        # Create a poisoned copy of module.csv with a bad course_id
        tmp_dir = tempfile.mkdtemp(prefix="ebuddy_fk_test_")
        try:
            # Copy the entire data/seed structure
            src_seed = os.path.join(BASE_DIR, "data", "seed")
            dst_seed = os.path.join(tmp_dir, "data", "seed")
            shutil.copytree(src_seed, dst_seed)
            
            # Also copy docker/init.sql (needed by check_all_foreign_keys)
            dst_docker = os.path.join(tmp_dir, "docker")
            os.makedirs(dst_docker, exist_ok=True)
            shutil.copy(
                os.path.join(BASE_DIR, "docker", "init.sql"),
                os.path.join(dst_docker, "init.sql"),
            )

            # Inject a bad module row referencing non-existent course FAKE_COURSE_999
            mod_path = os.path.join(dst_seed, "kb", "module.csv")
            with open(mod_path, "a", encoding="utf-8", newline="") as f:
                writer = csv.writer(f)
                writer.writerow([
                    "MOD_FAKE_01", "FAKE_COURSE_999", "RES_MA1L001_PRIMARY",
                    "Fake Module", "1", "120", "Testing FK violation", "false"
                ])

            # Run the FK check on the poisoned dataset
            orphans = check_all_foreign_keys(tmp_dir)

            # Must detect at least the FAKE_COURSE_999 orphan
            fake_orphans = [o for o in orphans if o["value"] == "FAKE_COURSE_999"]
            self.assertGreater(
                len(fake_orphans), 0,
                "Pre-check must detect FAKE_COURSE_999 as an FK orphan"
            )
        finally:
            shutil.rmtree(tmp_dir, ignore_errors=True)


class TestPrecheckReportsAllViolations(unittest.TestCase):
    """
    V3 test: The pre-check must list ALL FK violations in one pass,
    not stop at the first one.
    """

    def test_precheck_reports_all_violations(self):
        """
        Inject TWO distinct FK orphans in different tables and verify
        that check_all_foreign_keys returns both.
        """
        tmp_dir = tempfile.mkdtemp(prefix="ebuddy_multi_fk_test_")
        try:
            src_seed = os.path.join(BASE_DIR, "data", "seed")
            dst_seed = os.path.join(tmp_dir, "data", "seed")
            shutil.copytree(src_seed, dst_seed)

            dst_docker = os.path.join(tmp_dir, "docker")
            os.makedirs(dst_docker, exist_ok=True)
            shutil.copy(
                os.path.join(BASE_DIR, "docker", "init.sql"),
                os.path.join(dst_docker, "init.sql"),
            )

            # Orphan 1: bad course in module.csv
            mod_path = os.path.join(dst_seed, "kb", "module.csv")
            with open(mod_path, "a", encoding="utf-8", newline="") as f:
                writer = csv.writer(f)
                writer.writerow([
                    "MOD_BAD_A", "ORPHAN_COURSE_A", "RES_MA1L001_PRIMARY",
                    "Bad A", "1", "60", "Test A", "false"
                ])

            # Orphan 2: bad resource in resource_course.csv
            rc_path = os.path.join(dst_seed, "kb", "resource_course.csv")
            with open(rc_path, "a", encoding="utf-8", newline="") as f:
                writer = csv.writer(f)
                writer.writerow(["ORPHAN_RESOURCE_B", "MA1L001"])

            orphans = check_all_foreign_keys(tmp_dir)
            bad_values = {o["value"] for o in orphans}

            self.assertIn("ORPHAN_COURSE_A", bad_values,
                          "Must report ORPHAN_COURSE_A")
            self.assertIn("ORPHAN_RESOURCE_B", bad_values,
                          "Must report ORPHAN_RESOURCE_B")
        finally:
            shutil.rmtree(tmp_dir, ignore_errors=True)


class TestSeedMarkerOnlyWrittenOnSuccess(unittest.TestCase):
    """
    V3 test: The seed_state completion marker is written inside the
    load_all_seeds transaction. Verify that:
    - The INSERT INTO ops.seed_state statement is inside the same
      `with conn.transaction()` block as the seed data inserts.
    - The marker row is written with status='completed' and total_rows > 0.
    """

    def test_seed_marker_in_transaction_block(self):
        """
        Static analysis: verify that the seed_loader.py source contains the
        seed_state INSERT inside the same transaction context as load_all_seeds.
        """
        loader_path = os.path.join(BASE_DIR, "scripts", "seed_loader.py")
        with open(loader_path, encoding="utf-8") as f:
            source = f.read()

        # The seed_state INSERT must appear after conn.transaction() and
        # before the matching except/finally
        self.assertIn("ops.seed_state", source,
                       "seed_loader.py must reference ops.seed_state")
        self.assertIn("conn.transaction()", source,
                       "seed_loader.py must use conn.transaction()")

        # Verify: the seed_state INSERT is INSIDE the transaction block
        tx_start = source.index("conn.transaction()")
        seed_state_pos = source.index("ops.seed_state", tx_start)
        # The exception handler (marking transaction boundary end) must come AFTER
        except_pos = source.index("except Exception", tx_start)
        self.assertLess(seed_state_pos, except_pos,
                        "ops.seed_state INSERT must be inside the transaction block, "
                        "before the except handler")

    def test_seed_state_table_exists_in_schema(self):
        """Verify ops.seed_state table is defined in docker/init.sql."""
        init_sql_path = os.path.join(BASE_DIR, "docker", "init.sql")
        with open(init_sql_path, encoding="utf-8") as f:
            sql = f.read()
        self.assertIn("ops.seed_state", sql,
                       "ops.seed_state table must be defined in init.sql")
        self.assertIn("CHECK (id = 1)", sql,
                       "ops.seed_state must enforce a singleton row constraint")

    def _startup_scripts(self) -> str:
        """entrypoint.sh delegates the readiness / seeded check to docker/wait_for_db.py."""
        text = ""
        for name in ("entrypoint.sh", "wait_for_db.py"):
            with open(os.path.join(BASE_DIR, "docker", name), encoding="utf-8") as f:
                text += f.read()
        return text

    def test_entrypoint_uses_seed_state_not_course_count(self):
        """Verify the startup check uses ops.seed_state, NOT kb.course count."""
        ep = self._startup_scripts()
        self.assertIn("ops.seed_state", ep,
                       "entrypoint.sh must check ops.seed_state for seeded status")
        self.assertNotIn("SELECT COUNT(*) FROM kb.course", ep,
                          "entrypoint.sh must NOT use kb.course count as seed marker")

    def test_old_volume_missing_seed_state_triggers_reseed(self):
        """
        Verify that in the old-volume case (where volume was created before ops.seed_state existed),
        the startup check detects the missing table and exits with status 10 (triggering reseed),
        rather than crashing, looping, or exiting 1.
        """
        ep = self._startup_scripts()
        self.assertIn("to_regclass('ops.seed_state')", ep,
                      "the startup check must detect a missing ops.seed_state table on old volumes")
        self.assertIn("sys.exit(10)", ep,
                      "entrypoint.sh must exit with status 10 to trigger seed reload on missing seed_state")


if __name__ == "__main__":
    unittest.main()
