-- =============================================================================
-- Migration 004 (UP): Adaptive SDE Routing (Question Types, Attempt Type Scores,
-- Student Tier, Offers & Revision State)
-- =============================================================================

ALTER TABLE kb.mcq_question
    ADD COLUMN IF NOT EXISTS question_type VARCHAR(20) NOT NULL DEFAULT 'unknown'
        CHECK (question_type IN ('conceptual', 'applied', 'unknown'));

ALTER TABLE student.video_test_attempt
    ADD COLUMN IF NOT EXISTS conceptual_pct NUMERIC(5, 2),
    ADD COLUMN IF NOT EXISTS applied_pct NUMERIC(5, 2),
    ADD COLUMN IF NOT EXISTS conceptual_n INT NOT NULL DEFAULT 0,
    ADD COLUMN IF NOT EXISTS applied_n INT NOT NULL DEFAULT 0;

CREATE TABLE IF NOT EXISTS student.student_tier (
    student_id VARCHAR(100) PRIMARY KEY REFERENCES student.student(student_id) ON DELETE CASCADE,
    tier VARCHAR(5) NOT NULL DEFAULT 'A' CHECK (tier IN ('A', 'B', 'C')),
    streak_reset_at TIMESTAMP WITH TIME ZONE,
    updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS student.student_offer (
    offer_id VARCHAR(100) PRIMARY KEY,
    student_id VARCHAR(100) NOT NULL REFERENCES student.student(student_id) ON DELETE CASCADE,
    kind VARCHAR(20) NOT NULL CHECK (kind IN ('relearn', 'switch', 'return')),
    step_number INT,
    payload JSONB NOT NULL DEFAULT '{}',
    status VARCHAR(20) NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'accepted', 'declined', 'expired')),
    source_attempt_id VARCHAR(100) REFERENCES student.video_test_attempt(attempt_id) ON DELETE SET NULL,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    resolved_at TIMESTAMP WITH TIME ZONE
);

CREATE INDEX IF NOT EXISTS idx_student_offer_student_status ON student.student_offer (student_id, status);

CREATE TABLE IF NOT EXISTS student.student_revision (
    student_id VARCHAR(100) NOT NULL REFERENCES student.student(student_id) ON DELETE CASCADE,
    step_number INT NOT NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'done')),
    weak_subtopics JSONB NOT NULL DEFAULT '[]',
    source_offer_id VARCHAR(100) REFERENCES student.student_offer(offer_id) ON DELETE SET NULL,
    updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (student_id, step_number)
);
