-- =============================================================================
-- Migration 003 (UP): Step-Level Question Pools, Sub-Topic Coverage & Language Tags
-- =============================================================================

ALTER TABLE kb.mcq_question
    ADD COLUMN IF NOT EXISTS sub_topic VARCHAR(160),
    ADD COLUMN IF NOT EXISTS language_tag VARCHAR(30) DEFAULT 'agnostic';

ALTER TABLE kb.video_test
    ADD COLUMN IF NOT EXISTS step_number INT,
    ADD COLUMN IF NOT EXISTS subtopics JSONB NOT NULL DEFAULT '[]',
    ADD COLUMN IF NOT EXISTS draw_count INT NOT NULL DEFAULT 10,
    ADD COLUMN IF NOT EXISTS test_mode VARCHAR(30) NOT NULL DEFAULT 'step';

CREATE INDEX IF NOT EXISTS idx_kb_video_test_step ON kb.video_test (step_number);
