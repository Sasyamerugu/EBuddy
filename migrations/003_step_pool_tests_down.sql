-- =============================================================================
-- Migration 003 (DOWN): Rollback Step-Level Question Pool Columns
-- =============================================================================

DROP INDEX IF EXISTS kb.idx_kb_video_test_step;

ALTER TABLE kb.video_test
    DROP COLUMN IF EXISTS test_mode,
    DROP COLUMN IF EXISTS draw_count,
    DROP COLUMN IF EXISTS subtopics,
    DROP COLUMN IF EXISTS step_number;

ALTER TABLE kb.mcq_question
    DROP COLUMN IF EXISTS language_tag,
    DROP COLUMN IF EXISTS sub_topic;
