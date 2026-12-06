-- =============================================================================
-- Migration 005 (UP): Partition Adaptive Routing Tables by (student_id, track_id)
-- Supports independent adaptive state across tracks ('sde' and 'da').
-- =============================================================================

ALTER TABLE student.student_tier
    ADD COLUMN IF NOT EXISTS track_id VARCHAR(20) NOT NULL DEFAULT 'sde';

ALTER TABLE student.student_tier
    DROP CONSTRAINT IF EXISTS student_tier_track_check;
ALTER TABLE student.student_tier
    ADD CONSTRAINT student_tier_track_check CHECK (track_id IN ('sde', 'da'));

ALTER TABLE student.student_tier
    DROP CONSTRAINT IF EXISTS student_tier_pkey;
ALTER TABLE student.student_tier
    ADD PRIMARY KEY (student_id, track_id);

ALTER TABLE student.student_offer
    ADD COLUMN IF NOT EXISTS track_id VARCHAR(20) NOT NULL DEFAULT 'sde';

ALTER TABLE student.student_offer
    DROP CONSTRAINT IF EXISTS student_offer_track_check;
ALTER TABLE student.student_offer
    ADD CONSTRAINT student_offer_track_check CHECK (track_id IN ('sde', 'da'));

CREATE INDEX IF NOT EXISTS idx_student_offer_student_track_status
    ON student.student_offer (student_id, track_id, status);

ALTER TABLE student.student_revision
    ADD COLUMN IF NOT EXISTS track_id VARCHAR(20) NOT NULL DEFAULT 'sde';

ALTER TABLE student.student_revision
    DROP CONSTRAINT IF EXISTS student_revision_track_check;
ALTER TABLE student.student_revision
    ADD CONSTRAINT student_revision_track_check CHECK (track_id IN ('sde', 'da'));

ALTER TABLE student.student_revision
    DROP CONSTRAINT IF EXISTS student_revision_pkey;
ALTER TABLE student.student_revision
    ADD PRIMARY KEY (student_id, track_id, step_number);
