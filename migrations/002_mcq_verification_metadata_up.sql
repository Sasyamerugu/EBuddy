-- =============================================================================
-- Migration 002 (UP): Provenance, LLM Generation Metadata, Concept Relevance
-- Scores & Video Test Unpublished Reasons
-- =============================================================================

ALTER TABLE kb.mcq_question
    ADD COLUMN IF NOT EXISTS generated BOOLEAN NOT NULL DEFAULT FALSE,
    ADD COLUMN IF NOT EXISTS generation_model VARCHAR(120),
    ADD COLUMN IF NOT EXISTS generated_at TIMESTAMP WITH TIME ZONE,
    ADD COLUMN IF NOT EXISTS verification_method VARCHAR(80);

ALTER TABLE kb.mcq_question_concept
    ADD COLUMN IF NOT EXISTS relevance_score NUMERIC(4, 3) NOT NULL DEFAULT 1.000
        CHECK (relevance_score >= 0.0 AND relevance_score <= 1.0),
    ADD COLUMN IF NOT EXISTS verified_by VARCHAR(80) NOT NULL DEFAULT 'rule_and_llm';

ALTER TABLE kb.video_test
    ADD COLUMN IF NOT EXISTS unpublished_reason TEXT;
