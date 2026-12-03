-- =============================================================================
-- Migration 002 (DOWN): Rollback Verification Metadata Columns
-- =============================================================================

ALTER TABLE kb.video_test
    DROP COLUMN IF EXISTS unpublished_reason;

ALTER TABLE kb.mcq_question_concept
    DROP COLUMN IF EXISTS verified_by,
    DROP COLUMN IF EXISTS relevance_score;

ALTER TABLE kb.mcq_question
    DROP COLUMN IF EXISTS verification_method,
    DROP COLUMN IF EXISTS generated_at,
    DROP COLUMN IF EXISTS generation_model,
    DROP COLUMN IF EXISTS generated;
