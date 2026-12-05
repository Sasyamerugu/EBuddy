-- =============================================================================
-- Migration 004 (DOWN): Rollback Adaptive SDE Routing Schema
-- =============================================================================

DROP TABLE IF EXISTS student.student_revision;
DROP INDEX IF EXISTS student.idx_student_offer_student_status;
DROP TABLE IF EXISTS student.student_offer;
DROP TABLE IF EXISTS student.student_tier;

ALTER TABLE student.video_test_attempt
    DROP COLUMN IF EXISTS applied_n,
    DROP COLUMN IF EXISTS conceptual_n,
    DROP COLUMN IF EXISTS applied_pct,
    DROP COLUMN IF EXISTS conceptual_pct;

ALTER TABLE kb.mcq_question
    DROP COLUMN IF EXISTS question_type;
