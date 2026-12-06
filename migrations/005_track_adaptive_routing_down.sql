-- =============================================================================
-- Migration 005 (DOWN): Rollback Track-Partitioned Adaptive Routing Columns
-- =============================================================================

DELETE FROM student.student_revision WHERE track_id <> 'sde';
ALTER TABLE student.student_revision
    DROP CONSTRAINT IF EXISTS student_revision_pkey;
ALTER TABLE student.student_revision
    DROP CONSTRAINT IF EXISTS student_revision_track_check;
ALTER TABLE student.student_revision
    DROP COLUMN IF EXISTS track_id;
ALTER TABLE student.student_revision
    ADD PRIMARY KEY (student_id, step_number);

DROP INDEX IF EXISTS student.idx_student_offer_student_track_status;
ALTER TABLE student.student_offer
    DROP CONSTRAINT IF EXISTS student_offer_track_check;
ALTER TABLE student.student_offer
    DROP COLUMN IF EXISTS track_id;

DELETE FROM student.student_tier WHERE track_id <> 'sde';
ALTER TABLE student.student_tier
    DROP CONSTRAINT IF EXISTS student_tier_pkey;
ALTER TABLE student.student_tier
    DROP CONSTRAINT IF EXISTS student_tier_track_check;
ALTER TABLE student.student_tier
    DROP COLUMN IF EXISTS track_id;
ALTER TABLE student.student_tier
    ADD PRIMARY KEY (student_id);
