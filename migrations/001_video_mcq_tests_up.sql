-- =============================================================================
-- Migration 001 (UP): Video-Wise MCQ Tests, Concepts, Mappings & Attempts
-- Additive, domain-extensible (default domain='sde'; supports future tracks/courses)
-- =============================================================================

CREATE TABLE IF NOT EXISTS kb.concept (
    concept_id VARCHAR(100) PRIMARY KEY,
    name VARCHAR(255) NOT NULL,
    domain VARCHAR(50) NOT NULL DEFAULT 'sde',
    category VARCHAR(100) NOT NULL DEFAULT 'General',
    description TEXT,
    kb_skill_id VARCHAR(100) REFERENCES kb.skill(skill_id) ON DELETE SET NULL,
    status VARCHAR(50) NOT NULL DEFAULT 'draft_for_review',
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_kb_concept_domain ON kb.concept (domain);
CREATE INDEX IF NOT EXISTS idx_kb_concept_skill ON kb.concept (kb_skill_id);

CREATE TABLE IF NOT EXISTS kb.mcq_question (
    question_id VARCHAR(100) PRIMARY KEY,
    domain VARCHAR(50) NOT NULL DEFAULT 'sde',
    stem TEXT NOT NULL,
    code_snippet TEXT,
    difficulty VARCHAR(20) NOT NULL CHECK (difficulty IN ('easy', 'medium', 'hard')),
    explanation TEXT NOT NULL,
    explanation_generated BOOLEAN NOT NULL DEFAULT FALSE,
    source_name VARCHAR(255) NOT NULL,
    source_url TEXT NOT NULL,
    licence VARCHAR(100) NOT NULL DEFAULT 'MIT',
    content_hash VARCHAR(64) NOT NULL UNIQUE,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_kb_mcq_question_domain_diff ON kb.mcq_question (domain, difficulty) WHERE is_active = TRUE;

CREATE TABLE IF NOT EXISTS kb.mcq_option (
    option_id VARCHAR(120) PRIMARY KEY,
    question_id VARCHAR(100) NOT NULL REFERENCES kb.mcq_question(question_id) ON DELETE CASCADE,
    option_order INT NOT NULL CHECK (option_order BETWEEN 1 AND 4),
    option_text TEXT NOT NULL,
    is_correct BOOLEAN NOT NULL DEFAULT FALSE,
    CONSTRAINT uq_mcq_option_order UNIQUE (question_id, option_order)
);

CREATE UNIQUE INDEX IF NOT EXISTS uq_mcq_one_correct_option ON kb.mcq_option (question_id) WHERE is_correct = TRUE;
CREATE INDEX IF NOT EXISTS idx_kb_mcq_option_question ON kb.mcq_option (question_id);

CREATE TABLE IF NOT EXISTS kb.mcq_question_concept (
    question_id VARCHAR(100) NOT NULL REFERENCES kb.mcq_question(question_id) ON DELETE CASCADE,
    concept_id VARCHAR(100) NOT NULL REFERENCES kb.concept(concept_id) ON DELETE CASCADE,
    is_primary BOOLEAN NOT NULL DEFAULT TRUE,
    PRIMARY KEY (question_id, concept_id)
);

CREATE INDEX IF NOT EXISTS idx_kb_mcq_question_concept_cid ON kb.mcq_question_concept (concept_id);

CREATE TABLE IF NOT EXISTS kb.video_concept_map (
    id SERIAL PRIMARY KEY,
    video_id VARCHAR(100) NOT NULL,
    video_source VARCHAR(30) NOT NULL DEFAULT 'track_resource' CHECK (video_source IN ('track_resource', 'kb_resource')),
    track_resource_id VARCHAR(100) REFERENCES kb.track_resource(resource_id) ON DELETE CASCADE,
    kb_resource_id VARCHAR(100) REFERENCES kb.resource(resource_id) ON DELETE CASCADE,
    concept_id VARCHAR(100) NOT NULL REFERENCES kb.concept(concept_id) ON DELETE CASCADE,
    confidence NUMERIC(4, 3) NOT NULL CHECK (confidence >= 0.0 AND confidence <= 1.0),
    verified BOOLEAN NOT NULL DEFAULT FALSE,
    mapping_method VARCHAR(50) NOT NULL DEFAULT 'keyword_metadata',
    notes TEXT,
    CONSTRAINT uq_video_concept_pair UNIQUE (video_id, concept_id),
    CONSTRAINT chk_video_concept_source CHECK (
        (video_source = 'track_resource' AND track_resource_id = video_id AND kb_resource_id IS NULL) OR
        (video_source = 'kb_resource' AND kb_resource_id = video_id AND track_resource_id IS NULL)
    )
);

CREATE INDEX IF NOT EXISTS idx_kb_video_concept_video ON kb.video_concept_map (video_id);
CREATE INDEX IF NOT EXISTS idx_kb_video_concept_concept ON kb.video_concept_map (concept_id);

CREATE TABLE IF NOT EXISTS kb.video_test (
    test_id VARCHAR(100) PRIMARY KEY,
    video_id VARCHAR(100) NOT NULL UNIQUE,
    video_source VARCHAR(30) NOT NULL DEFAULT 'track_resource' CHECK (video_source IN ('track_resource', 'kb_resource')),
    track_resource_id VARCHAR(100) REFERENCES kb.track_resource(resource_id) ON DELETE CASCADE,
    kb_resource_id VARCHAR(100) REFERENCES kb.resource(resource_id) ON DELETE CASCADE,
    domain VARCHAR(50) NOT NULL DEFAULT 'sde',
    title VARCHAR(255) NOT NULL,
    description TEXT,
    time_limit_seconds INT DEFAULT 600,
    pass_percentage NUMERIC(5, 2) NOT NULL DEFAULT 70.00,
    is_published BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT chk_video_test_source CHECK (
        (video_source = 'track_resource' AND track_resource_id = video_id AND kb_resource_id IS NULL) OR
        (video_source = 'kb_resource' AND kb_resource_id = video_id AND track_resource_id IS NULL)
    )
);

CREATE INDEX IF NOT EXISTS idx_kb_video_test_domain ON kb.video_test (domain) WHERE is_published = TRUE;

CREATE TABLE IF NOT EXISTS kb.video_test_question (
    test_id VARCHAR(100) NOT NULL REFERENCES kb.video_test(test_id) ON DELETE CASCADE,
    question_id VARCHAR(100) NOT NULL REFERENCES kb.mcq_question(question_id) ON DELETE CASCADE,
    position INT NOT NULL CHECK (position >= 1),
    PRIMARY KEY (test_id, question_id),
    CONSTRAINT uq_video_test_position UNIQUE (test_id, position)
);

CREATE INDEX IF NOT EXISTS idx_kb_video_test_question_test ON kb.video_test_question (test_id);

CREATE TABLE IF NOT EXISTS student.video_test_attempt (
    attempt_id VARCHAR(100) PRIMARY KEY,
    student_id VARCHAR(100) NOT NULL REFERENCES student.student(student_id) ON DELETE CASCADE,
    test_id VARCHAR(100) NOT NULL REFERENCES kb.video_test(test_id) ON DELETE CASCADE,
    video_id VARCHAR(100) NOT NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'in_progress' CHECK (status IN ('in_progress', 'submitted')),
    seed BIGINT NOT NULL,
    question_order JSONB NOT NULL DEFAULT '[]',
    option_orders JSONB NOT NULL DEFAULT '{}',
    score_percentage NUMERIC(5, 2),
    correct_count INT NOT NULL DEFAULT 0,
    incorrect_count INT NOT NULL DEFAULT 0,
    unattempted_count INT NOT NULL DEFAULT 0,
    total_questions INT NOT NULL DEFAULT 0,
    time_taken_seconds INT,
    started_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    submitted_at TIMESTAMP WITH TIME ZONE
);

CREATE INDEX IF NOT EXISTS idx_student_video_attempt_sv ON student.video_test_attempt (student_id, video_id, started_at DESC);
CREATE INDEX IF NOT EXISTS idx_student_video_attempt_sts ON student.video_test_attempt (student_id, test_id, status);

CREATE TABLE IF NOT EXISTS student.video_test_attempt_answer (
    id SERIAL PRIMARY KEY,
    attempt_id VARCHAR(100) NOT NULL REFERENCES student.video_test_attempt(attempt_id) ON DELETE CASCADE,
    question_id VARCHAR(100) NOT NULL REFERENCES kb.mcq_question(question_id) ON DELETE CASCADE,
    selected_option_id VARCHAR(120) REFERENCES kb.mcq_option(option_id) ON DELETE SET NULL,
    marked_for_review BOOLEAN NOT NULL DEFAULT FALSE,
    is_correct BOOLEAN,
    updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_attempt_question_answer UNIQUE (attempt_id, question_id)
);

CREATE INDEX IF NOT EXISTS idx_student_attempt_answer_attempt ON student.video_test_attempt_answer (attempt_id);
