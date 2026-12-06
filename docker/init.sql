-- =============================================================================
-- Adobe Personalised Learning Buddy - PostgreSQL DDL Initialization Script
-- Schemas: kb, student, plan, ops
-- =============================================================================

CREATE SCHEMA IF NOT EXISTS kb;
CREATE SCHEMA IF NOT EXISTS student;
CREATE SCHEMA IF NOT EXISTS plan;
CREATE SCHEMA IF NOT EXISTS ops;

-- =============================================================================
-- SCHEMA: kb (Knowledge Base)
-- =============================================================================

CREATE TABLE IF NOT EXISTS kb.source (
    source_id VARCHAR(100) PRIMARY KEY,
    title VARCHAR(255) NOT NULL,
    url TEXT,
    publisher VARCHAR(255),
    licence VARCHAR(100),
    retrieved_on DATE,
    doc_type VARCHAR(50),
    reliability VARCHAR(50),
    academic_year VARCHAR(50),
    notes TEXT
);

CREATE TABLE IF NOT EXISTS kb.department (
    department_id VARCHAR(50) PRIMARY KEY,
    name VARCHAR(255) NOT NULL
);

CREATE TABLE IF NOT EXISTS kb.programme (
    programme_id VARCHAR(50) PRIMARY KEY,
    name VARCHAR(255) NOT NULL,
    department_id VARCHAR(50) REFERENCES kb.department(department_id),
    total_credits_required NUMERIC(5, 1) NULL, -- NULL if unsourced
    duration_semesters INT NOT NULL DEFAULT 8,
    curriculum_version VARCHAR(50) DEFAULT '2016-17',
    status VARCHAR(50) DEFAULT 'verified',
    source_id VARCHAR(100) REFERENCES kb.source(source_id)
);

CREATE TABLE IF NOT EXISTS kb.course (
    course_id VARCHAR(50) PRIMARY KEY,
    course_code VARCHAR(20) NOT NULL,
    display_code VARCHAR(20) NOT NULL,
    code_conflict BOOLEAN NOT NULL DEFAULT FALSE,
    title VARCHAR(255) NOT NULL,
    department_id VARCHAR(50),
    credits NUMERIC(4, 1) NOT NULL,
    ltp VARCHAR(20),
    mode VARCHAR(20) DEFAULT 'offline',
    level VARCHAR(20) DEFAULT 'UG',
    syllabus_text TEXT,
    learning_objectives TEXT,
    in_semester_table BOOLEAN DEFAULT TRUE,
    status VARCHAR(50) DEFAULT 'verified',
    source_id VARCHAR(100) REFERENCES kb.source(source_id),
    is_placeholder BOOLEAN DEFAULT FALSE
);

CREATE TABLE IF NOT EXISTS kb.course_alias (
    alias_name VARCHAR(255) PRIMARY KEY,
    target_course_id VARCHAR(50) REFERENCES kb.course(course_id) ON DELETE CASCADE
);

-- Student-facing notes where the official curriculum is inconsistent (duplicate codes, conflicting credits /
-- codes / names, a prerequisite that names no course). The chosen value stays in kb.course; the note says so.
CREATE TABLE IF NOT EXISTS kb.course_note (
    note_id VARCHAR(100) PRIMARY KEY,
    course_id VARCHAR(50) NOT NULL REFERENCES kb.course(course_id) ON DELETE CASCADE,
    note_type VARCHAR(50) NOT NULL, -- code_conflict, prerequisite_wording, code_discrepancy, credit_discrepancy, name_discrepancy
    note_text TEXT NOT NULL,
    source_id VARCHAR(100) REFERENCES kb.source(source_id),
    issue_id VARCHAR(100)
);

CREATE TABLE IF NOT EXISTS kb.course_prerequisite (
    course_id VARCHAR(50) REFERENCES kb.course(course_id) ON DELETE CASCADE,
    prereq_id VARCHAR(50) REFERENCES kb.course(course_id) ON DELETE CASCADE,
    relation VARCHAR(50) DEFAULT 'required',
    PRIMARY KEY (course_id, prereq_id)
);

CREATE TABLE IF NOT EXISTS kb.course_offering (
    id SERIAL PRIMARY KEY,
    course_id VARCHAR(50) REFERENCES kb.course(course_id) ON DELETE CASCADE,
    semester_number INT NOT NULL,
    parity VARCHAR(10) NOT NULL, -- 'odd' / 'even'
    track VARCHAR(10) DEFAULT 'ALL', -- 'A' / 'B' / 'ALL'
    offering_basis VARCHAR(100) DEFAULT 'inferred_from_semester_table'
);

CREATE TABLE IF NOT EXISTS kb.programme_requirement (
    slot_id VARCHAR(100) PRIMARY KEY,
    programme_id VARCHAR(50) REFERENCES kb.programme(programme_id),
    semester_number INT,
    slot_name VARCHAR(255),
    slot_type VARCHAR(50), -- core, lateral, breadth, elective, common_core
    min_credits NUMERIC(4, 1) DEFAULT 0.0,
    max_credits NUMERIC(4, 1) DEFAULT 0.0,
    option_pool VARCHAR(255),
    course_id VARCHAR(50) REFERENCES kb.course(course_id) ON DELETE CASCADE,
    course_type VARCHAR(50) NOT NULL,
    status VARCHAR(50) DEFAULT 'verified',
    source_id VARCHAR(100) REFERENCES kb.source(source_id)
);

CREATE TABLE IF NOT EXISTS kb.slot_option (
    slot_id VARCHAR(100) REFERENCES kb.programme_requirement(slot_id) ON DELETE CASCADE,
    course_id VARCHAR(50) REFERENCES kb.course(course_id) ON DELETE CASCADE,
    PRIMARY KEY (slot_id, course_id)
);

CREATE TABLE IF NOT EXISTS kb.minor (
    minor_id VARCHAR(50) PRIMARY KEY,
    name VARCHAR(255) NOT NULL,
    offering_department VARCHAR(50) REFERENCES kb.department(department_id),
    min_cgpa NUMERIC(4, 2) NOT NULL DEFAULT 8.00,
    min_credits NUMERIC(4, 1) NOT NULL DEFAULT 18.0,
    status VARCHAR(50) DEFAULT 'unsourced_baseline',
    source_id VARCHAR(100) REFERENCES kb.source(source_id)
);

CREATE TABLE IF NOT EXISTS kb.minor_course (
    minor_id VARCHAR(50) REFERENCES kb.minor(minor_id) ON DELETE CASCADE,
    course_id VARCHAR(50) REFERENCES kb.course(course_id) ON DELETE CASCADE,
    is_mandatory BOOLEAN DEFAULT FALSE,
    status VARCHAR(50) DEFAULT 'draft_for_review',
    source_id VARCHAR(100) REFERENCES kb.source(source_id),
    PRIMARY KEY (minor_id, course_id)
);

CREATE TABLE IF NOT EXISTS kb.academic_rule (
    rule_id VARCHAR(100) PRIMARY KEY,
    rule_type VARCHAR(50) NOT NULL, -- credit_cap, min_credits, minor_eligibility, prereq, online_credit, other
    parameters JSONB NOT NULL DEFAULT '{}',
    human_text TEXT NOT NULL,
    status VARCHAR(50) DEFAULT 'unsourced_baseline',
    source_id VARCHAR(100) REFERENCES kb.source(source_id)
);

CREATE TABLE IF NOT EXISTS kb.skill (
    skill_id VARCHAR(100) PRIMARY KEY,
    name VARCHAR(255) NOT NULL,
    domain VARCHAR(100) NOT NULL,
    description TEXT,
    level_scale VARCHAR(50) DEFAULT '0-100',
    status VARCHAR(50) DEFAULT 'draft_for_review',
    source_id VARCHAR(100) REFERENCES kb.source(source_id)
);

CREATE TABLE IF NOT EXISTS kb.skill_prerequisite (
    skill_id VARCHAR(100) REFERENCES kb.skill(skill_id) ON DELETE CASCADE,
    prereq_skill_id VARCHAR(100) REFERENCES kb.skill(skill_id) ON DELETE CASCADE,
    PRIMARY KEY (skill_id, prereq_skill_id)
);

CREATE TABLE IF NOT EXISTS kb.course_skill (
    course_id VARCHAR(50) REFERENCES kb.course(course_id) ON DELETE CASCADE,
    skill_id VARCHAR(100) REFERENCES kb.skill(skill_id) ON DELETE CASCADE,
    level_taught NUMERIC(5, 2) NOT NULL, -- 0-100
    weight NUMERIC(4, 2) DEFAULT 1.0,
    mapping_method VARCHAR(50) DEFAULT 'inferred_from_course_title',
    status VARCHAR(50) DEFAULT 'draft_for_review',
    source_id VARCHAR(100) REFERENCES kb.source(source_id),
    PRIMARY KEY (course_id, skill_id)
);

CREATE TABLE IF NOT EXISTS kb.module (
    module_id VARCHAR(100) PRIMARY KEY,
    course_id VARCHAR(50) REFERENCES kb.course(course_id) ON DELETE CASCADE,
    resource_id VARCHAR(100),
    title VARCHAR(255) NOT NULL,
    order_no INT NOT NULL DEFAULT 1,
    est_minutes INT DEFAULT 60,
    objectives TEXT,
    is_placeholder BOOLEAN DEFAULT FALSE
);

CREATE TABLE IF NOT EXISTS kb.module_skill (
    module_id VARCHAR(100) REFERENCES kb.module(module_id) ON DELETE CASCADE,
    skill_id VARCHAR(100) REFERENCES kb.skill(skill_id) ON DELETE CASCADE,
    level_taught NUMERIC(5, 2) NOT NULL,
    PRIMARY KEY (module_id, skill_id)
);

CREATE TABLE IF NOT EXISTS kb.resource (
    resource_id VARCHAR(100) PRIMARY KEY,
    title VARCHAR(255) NOT NULL,
    provider VARCHAR(100) NOT NULL, -- NPTEL, SWAYAM, MIT OCW, third-party
    url TEXT,                       -- NULL for books / offline references (never fabricated)
    licence VARCHAR(100),
    resource_type VARCHAR(50) DEFAULT 'playlist',
    coverage_status VARCHAR(50),
    link_verified BOOLEAN DEFAULT FALSE,
    est_hours NUMERIC(5, 1),
    difficulty VARCHAR(20),
    source_id VARCHAR(100) REFERENCES kb.source(source_id)
);

CREATE TABLE IF NOT EXISTS kb.resource_skill (
    resource_id VARCHAR(100) REFERENCES kb.resource(resource_id) ON DELETE CASCADE,
    skill_id VARCHAR(100) REFERENCES kb.skill(skill_id) ON DELETE CASCADE,
    level_taught NUMERIC(5, 2) NOT NULL,
    PRIMARY KEY (resource_id, skill_id)
);

CREATE TABLE IF NOT EXISTS kb.resource_course (
    resource_id VARCHAR(100) REFERENCES kb.resource(resource_id) ON DELETE CASCADE,
    course_id VARCHAR(50) REFERENCES kb.course(course_id) ON DELETE CASCADE,
    role VARCHAR(50) DEFAULT 'primary', -- primary, backup1, backup2, lab_theory
    PRIMARY KEY (resource_id, course_id, role)
);

CREATE TABLE IF NOT EXISTS kb.exercise (
    exercise_id VARCHAR(100) PRIMARY KEY,
    skill_id VARCHAR(100) REFERENCES kb.skill(skill_id),
    module_id VARCHAR(100) REFERENCES kb.module(module_id) ON DELETE SET NULL,
    kind VARCHAR(50) NOT NULL, -- mcq, numeric, short, project, case_study, mock_test
    difficulty INT NOT NULL CHECK (difficulty BETWEEN 1 AND 100),
    prompt TEXT NOT NULL,
    options JSONB,
    answer_key JSONB,
    rubric TEXT,
    est_minutes INT DEFAULT 15,
    status VARCHAR(50) DEFAULT 'draft_for_review',
    source_id VARCHAR(100) REFERENCES kb.source(source_id),
    licence VARCHAR(100) DEFAULT 'CC-BY-4.0',
    source_url TEXT DEFAULT 'data/seed/kb/exercise.csv'
);

CREATE TABLE IF NOT EXISTS kb.goal (
    goal_id VARCHAR(100) PRIMARY KEY,
    name VARCHAR(255) NOT NULL,
    category VARCHAR(50) NOT NULL, -- career, higher_studies, competitive_exam, startup
    track VARCHAR(50) NOT NULL CHECK (track IN ('core_course','mba','upsc','startup','mtech','sde_data','research')),
    description TEXT,
    status VARCHAR(50) DEFAULT 'draft_for_review',
    source_id VARCHAR(100) REFERENCES kb.source(source_id)
);

CREATE TABLE IF NOT EXISTS kb.goal_skill_requirement (
    goal_id VARCHAR(100) REFERENCES kb.goal(goal_id) ON DELETE CASCADE,
    skill_id VARCHAR(100) REFERENCES kb.skill(skill_id) ON DELETE CASCADE,
    required_level NUMERIC(5, 2) NOT NULL,
    importance NUMERIC(4, 2) DEFAULT 1.0,
    status VARCHAR(50) DEFAULT 'draft_for_review',
    source_id VARCHAR(100) REFERENCES kb.source(source_id),
    PRIMARY KEY (goal_id, skill_id)
);

CREATE TABLE IF NOT EXISTS kb.goal_milestone (
    milestone_id SERIAL PRIMARY KEY,
    goal_id VARCHAR(100) REFERENCES kb.goal(goal_id) ON DELETE CASCADE,
    milestone_type VARCHAR(50) NOT NULL, -- project, internship, exam_timeline, mock_interview
    description TEXT NOT NULL,
    typical_semester INT
);

CREATE TABLE IF NOT EXISTS kb.mastery_criteria (
    criteria_id VARCHAR(100) PRIMARY KEY,
    goal_id VARCHAR(100) REFERENCES kb.goal(goal_id) ON DELETE CASCADE,
    skill_id VARCHAR(100) REFERENCES kb.skill(skill_id) ON DELETE CASCADE,
    criteria JSONB NOT NULL,
    status VARCHAR(50) DEFAULT 'draft_for_review',
    source_id VARCHAR(100) REFERENCES kb.source(source_id)
);

CREATE TABLE IF NOT EXISTS kb.research_area (
    area_id VARCHAR(50) PRIMARY KEY,
    name VARCHAR(255) NOT NULL,
    department VARCHAR(20),          -- Core-to-Core research areas (data/seed/core_to_core/research_areas.csv)
    description TEXT,
    parent_area_id VARCHAR(50),
    source_id VARCHAR(100) REFERENCES kb.source(source_id),
    status VARCHAR(50) DEFAULT 'draft_for_review'
);

CREATE TABLE IF NOT EXISTS kb.faculty (
    faculty_id VARCHAR(100) PRIMARY KEY,
    display_name VARCHAR(255) NOT NULL,
    title VARCHAR(50),
    group_name VARCHAR(255),
    is_person BOOLEAN NOT NULL DEFAULT TRUE,
    -- Core-to-Core faculty profile fields (data/seed/core_to_core/faculty.csv), NULL where not ingested
    department VARCHAR(20),
    designation VARCHAR(100),
    lab_name VARCHAR(255),
    profile_url TEXT,
    email_public VARCHAR(255),
    takes_ug_students VARCHAR(20),
    source_url TEXT,
    retrieved_on DATE,
    verified BOOLEAN
);

CREATE TABLE IF NOT EXISTS kb.research_project (
    project_id VARCHAR(100) PRIMARY KEY,
    area_id VARCHAR(50) REFERENCES kb.research_area(area_id),
    title VARCHAR(500) NOT NULL,
    funding_agency VARCHAR(255),
    grant_lakhs NUMERIC(8, 2),
    start_year INT,
    end_year INT,
    scope_text TEXT,
    source_id VARCHAR(100) REFERENCES kb.source(source_id),
    detail_level VARCHAR(20) NOT NULL DEFAULT 'title_only',
    verified BOOLEAN DEFAULT FALSE,
    source_confidence VARCHAR(50) DEFAULT 'compiled_secondary',
    legibility VARCHAR(20) DEFAULT 'clear', -- 'clear', 'partial'
    amount_suspect BOOLEAN DEFAULT FALSE,
    duplicate_of VARCHAR(100),
    alt_value TEXT
);

CREATE TABLE IF NOT EXISTS kb.consultancy_engagement (
    engagement_id VARCHAR(100) PRIMARY KEY,
    consultant_name VARCHAR(255) NOT NULL,
    faculty_id VARCHAR(100) REFERENCES kb.faculty(faculty_id),
    client VARCHAR(255),
    amount_lakhs NUMERIC(8, 2),
    amount_raw VARCHAR(50),
    duration_years VARCHAR(50),
    start_year INT,
    end_year INT,
    source_id VARCHAR(100) REFERENCES kb.source(source_id)
);

CREATE TABLE IF NOT EXISTS kb.publication (
    publication_id VARCHAR(100) PRIMARY KEY,
    faculty_id VARCHAR(100) REFERENCES kb.faculty(faculty_id),
    title VARCHAR(500) NOT NULL,
    journal_or_venue VARCHAR(255),
    year INT,
    approx_citations INT,
    citations_as_of DATE DEFAULT '2026-11-13',
    selection_only BOOLEAN DEFAULT TRUE,
    doi VARCHAR(100),
    source_id VARCHAR(100) REFERENCES kb.source(source_id)
);

CREATE TABLE IF NOT EXISTS kb.project_faculty (
    project_id VARCHAR(100) REFERENCES kb.research_project(project_id) ON DELETE CASCADE,
    faculty_id VARCHAR(100) REFERENCES kb.faculty(faculty_id) ON DELETE CASCADE,
    role VARCHAR(50) DEFAULT 'PI',
    PRIMARY KEY (project_id, faculty_id)
);

CREATE TABLE IF NOT EXISTS kb.project_keyword (
    id SERIAL PRIMARY KEY,
    project_id VARCHAR(100) REFERENCES kb.research_project(project_id) ON DELETE CASCADE,
    keyword VARCHAR(255) NOT NULL
);

CREATE TABLE IF NOT EXISTS kb.keyword_skill (
    keyword VARCHAR(255) NOT NULL,
    skill_id VARCHAR(100) REFERENCES kb.skill(skill_id) ON DELETE CASCADE,
    mapping_method VARCHAR(50) DEFAULT 'rule_heuristic',
    confidence NUMERIC(3, 2) DEFAULT 0.85,
    PRIMARY KEY (keyword, skill_id)
);

CREATE TABLE IF NOT EXISTS kb.data_issue (
    issue_id VARCHAR(100) PRIMARY KEY,
    entity_type VARCHAR(50) NOT NULL,
    entity_key VARCHAR(255) NOT NULL,
    severity VARCHAR(20) NOT NULL, -- high, medium, low
    description TEXT NOT NULL,
    resolution_notes TEXT,
    status VARCHAR(50) DEFAULT 'unresolved'
);

-- =============================================================================
-- SCHEMA: student (Profiles, Evidence, Constraints)
-- =============================================================================

CREATE TABLE IF NOT EXISTS student.student (
    student_id VARCHAR(100) PRIMARY KEY,
    programme_id VARCHAR(50) REFERENCES kb.programme(programme_id),
    year INT NOT NULL,
    current_semester INT NOT NULL,
    cgpa NUMERIC(4, 2) NOT NULL DEFAULT 8.00,
    is_synthetic BOOLEAN NOT NULL DEFAULT TRUE,
    persona_tag VARCHAR(100),
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    -- v1.4.0 profile fields (editable in Adminer / Admin UI; edits trigger re-processing)
    name VARCHAR(200),
    backlogs INT NOT NULL DEFAULT 0,
    first_year_track VARCHAR(2) NOT NULL DEFAULT 'A',
    edge_case_tags TEXT,                -- semicolon list: ACTIVE_BACKLOG;CGPA_ON_MINOR_CUTOFF;...
    aims TEXT                           -- self-declared aspiration (weak evidence)
);

CREATE TABLE IF NOT EXISTS student.completed_course (
    id SERIAL PRIMARY KEY,
    student_id VARCHAR(100) REFERENCES student.student(student_id) ON DELETE CASCADE,
    course_id VARCHAR(50) REFERENCES kb.course(course_id),
    grade VARCHAR(5) NOT NULL,
    semester INT NOT NULL,
    is_backlog BOOLEAN DEFAULT FALSE,
    UNIQUE (student_id, course_id)
);

CREATE TABLE IF NOT EXISTS student.goal (
    id SERIAL PRIMARY KEY,
    student_id VARCHAR(100) NOT NULL REFERENCES student.student(student_id) ON DELETE CASCADE,
    goal_id VARCHAR(100) NOT NULL REFERENCES kb.goal(goal_id),
    priority INT NOT NULL DEFAULT 1,
    target_date DATE,
    status VARCHAR(20) NOT NULL DEFAULT 'active',   -- active | previous (mid-degree goal switch history)
    since_semester INT,
    UNIQUE (student_id, goal_id)
);

-- At most one active goal per student (goal switches mark the old one 'previous')
CREATE UNIQUE INDEX IF NOT EXISTS uq_student_goal_active
ON student.goal (student_id)
WHERE status = 'active';

CREATE TABLE IF NOT EXISTS student.interest (
    id SERIAL PRIMARY KEY,
    student_id VARCHAR(100) REFERENCES student.student(student_id) ON DELETE CASCADE,
    topic VARCHAR(100) NOT NULL,
    weight NUMERIC(3, 2) DEFAULT 1.0,
    reliability_tier VARCHAR(10) NOT NULL DEFAULT 'weak',   -- self-declared interest is always weak evidence
    declared_strength VARCHAR(20)
);

CREATE TABLE IF NOT EXISTS student.skill_evidence (
    evidence_id SERIAL PRIMARY KEY,
    student_id VARCHAR(100) REFERENCES student.student(student_id) ON DELETE CASCADE,
    skill_id VARCHAR(100) REFERENCES kb.skill(skill_id),
    source_type VARCHAR(50) NOT NULL CHECK (source_type IN (
        'course_grade', 'diagnostic', 'quiz', 'timed_quiz', 'project_rubric', 'mock_interview',
        'exercise', 'self_declaration', 'topic_test', 'full_mock', 'official_gate')),
    score NUMERIC(5, 2) NOT NULL CHECK (score >= 0.0 AND score <= 100.0),
    recorded_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    notes TEXT,
    reliability_tier VARCHAR(10)      -- strong (assessed) | medium (untimed practice) | weak (self-declared); NULL = derive from source_type
);

CREATE TABLE IF NOT EXISTS student.constraint (
    constraint_id SERIAL PRIMARY KEY,
    student_id VARCHAR(100) REFERENCES student.student(student_id) ON DELETE CASCADE,
    constraint_type VARCHAR(50) NOT NULL, -- max_hours_per_week, preferred_timeslot, exam_cycle
    parameters JSONB NOT NULL DEFAULT '{}'
);

CREATE TABLE IF NOT EXISTS student.preference (
    student_id VARCHAR(100) PRIMARY KEY REFERENCES student.student(student_id) ON DELETE CASCADE,
    preferred_learning_mode VARCHAR(50) DEFAULT 'balanced', -- video_heavy, text_heavy, project_oriented
    pace VARCHAR(20) DEFAULT 'standard'
);

-- =============================================================================
-- SCHEMA: plan (Semester Plans, Schedule Items, Diff Audits)
-- =============================================================================

CREATE TABLE IF NOT EXISTS plan.plan (
    plan_id VARCHAR(100) PRIMARY KEY,
    student_id VARCHAR(100) REFERENCES student.student(student_id) ON DELETE CASCADE,
    version INT NOT NULL DEFAULT 1,
    status VARCHAR(20) NOT NULL DEFAULT 'draft', -- draft, active, archived
    trigger VARCHAR(50) NOT NULL CHECK (
        trigger IN ('initial','manual_regen','admin_edit','course_edit','course_added','rule_edit','db_edit','goal_switch',
                    'practice_answer','diagnostic_complete','proposal_commit')
        OR trigger LIKE 'simulator:%' OR trigger LIKE 'evidence:%' OR trigger LIKE 'proposal:%'),
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    goal_id VARCHAR(100),
    reason TEXT,                  -- what changed and why (deterministic text)
    plan_snapshot JSONB           -- full validated plan as served to the student
);

CREATE UNIQUE INDEX IF NOT EXISTS uq_plan_active_student_goal
    ON plan.plan (student_id, goal_id)
    WHERE status = 'active';

CREATE TABLE IF NOT EXISTS plan.plan_item (
    item_id SERIAL PRIMARY KEY,
    plan_id VARCHAR(100) REFERENCES plan.plan(plan_id) ON DELETE CASCADE,
    semester INT NOT NULL,
    item_type VARCHAR(50) NOT NULL, -- course, project, milestone, higher_studies_prep
    entity_id VARCHAR(100) NOT NULL,
    credits NUMERIC(4, 1) DEFAULT 0.0,
    status VARCHAR(20) DEFAULT 'planned'
);

CREATE TABLE IF NOT EXISTS plan.validation_report (
    report_id SERIAL PRIMARY KEY,
    plan_id VARCHAR(100) REFERENCES plan.plan(plan_id) ON DELETE CASCADE,
    passed BOOLEAN NOT NULL,
    checks_run JSONB NOT NULL,
    violations JSONB NOT NULL,
    warnings JSONB NOT NULL,
    validated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS plan.plan_diff (
    diff_id SERIAL PRIMARY KEY,
    student_id VARCHAR(100) REFERENCES student.student(student_id) ON DELETE CASCADE,
    old_plan_id VARCHAR(100) REFERENCES plan.plan(plan_id),
    new_plan_id VARCHAR(100) REFERENCES plan.plan(plan_id),
    trigger VARCHAR(50) NOT NULL CHECK (
        trigger IN ('initial','manual_regen','admin_edit','course_edit','course_added','rule_edit','db_edit','goal_switch',
                    'practice_answer','diagnostic_complete','proposal_commit')
        OR trigger LIKE 'simulator:%' OR trigger LIKE 'evidence:%' OR trigger LIKE 'proposal:%'),
    changes JSONB NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS plan.assessment_attempt (
    attempt_id SERIAL PRIMARY KEY,
    student_id VARCHAR(100) REFERENCES student.student(student_id) ON DELETE CASCADE,
    exercise_id VARCHAR(100) REFERENCES kb.exercise(exercise_id),
    response JSONB NOT NULL,
    score NUMERIC(5, 2) NOT NULL,
    completed_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS plan.decision_log (
    log_id SERIAL PRIMARY KEY,
    student_id VARCHAR(100) REFERENCES student.student(student_id) ON DELETE CASCADE,
    plan_id VARCHAR(100) REFERENCES plan.plan(plan_id),
    engine_step VARCHAR(50) NOT NULL,
    inputs JSONB NOT NULL,
    outputs JSONB NOT NULL,
    rationale TEXT NOT NULL,
    logged_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS plan.change_proposal (
    proposal_id VARCHAR(100) PRIMARY KEY,
    student_id VARCHAR(100) REFERENCES student.student(student_id) ON DELETE CASCADE,
    proposer_agent VARCHAR(50) NOT NULL, -- agent_2_resource, agent_3_assessment, agent_4_query
    proposal_type VARCHAR(50) NOT NULL,  -- resource_swap, remediation_insertion, workload_reduction, pace_change, schedule_shift, goal_pivot
    status VARCHAR(50) NOT NULL DEFAULT 'pending_student_approval', -- pending_student_approval, approved, rejected, committed, validation_failed
    reasoning TEXT NOT NULL,
    target_week INT,
    target_semester INT,
    proposed_modifications JSONB NOT NULL,
    impact_summary TEXT NOT NULL,
    student_feedback TEXT,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    resolved_at TIMESTAMP WITH TIME ZONE
);

CREATE TABLE IF NOT EXISTS plan.roadmap_version (
    version_id SERIAL PRIMARY KEY,
    plan_id VARCHAR(100) NOT NULL REFERENCES plan.plan(plan_id) ON DELETE CASCADE,
    diff_id INT REFERENCES plan.plan_diff(diff_id),
    student_id VARCHAR(100) REFERENCES student.student(student_id) ON DELETE CASCADE,
    version_number INT NOT NULL,
    commit_reason TEXT NOT NULL,
    approved_proposal_id VARCHAR(100) REFERENCES plan.change_proposal(proposal_id),
    plan_snapshot JSONB NOT NULL,
    committed_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- =============================================================================
-- SCHEMA: ops (Operations, LLM Audit, Reprocessing Queue)
-- =============================================================================

CREATE TABLE IF NOT EXISTS ops.seed_state (
    id INT PRIMARY KEY DEFAULT 1 CHECK (id = 1),  -- singleton row
    status VARCHAR(20) NOT NULL DEFAULT 'pending', -- pending, completed, failed
    total_rows INT NOT NULL DEFAULT 0,
    completed_at TIMESTAMP WITH TIME ZONE,
    seed_version VARCHAR(50)
);

CREATE TABLE IF NOT EXISTS ops.reprocess_queue (
    event_id SERIAL PRIMARY KEY,
    entity_type VARCHAR(100) NOT NULL,
    entity_id TEXT NOT NULL,
    action VARCHAR(20) NOT NULL, -- INSERT, UPDATE, DELETE
    status VARCHAR(20) NOT NULL DEFAULT 'pending', -- pending, processing, completed, failed
    enqueued_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    processed_at TIMESTAMP WITH TIME ZONE,
    result TEXT                   -- outcome written by the re-processing worker (plans rebuilt, versions)
);

CREATE TABLE IF NOT EXISTS ops.llm_call_log (
    call_id SERIAL PRIMARY KEY,
    student_id VARCHAR(100),
    model_name VARCHAR(100) NOT NULL,
    purpose VARCHAR(100) NOT NULL, -- assessment_gen, explanation, hint
    prompt_tokens INT NOT NULL DEFAULT 0,
    completion_tokens INT NOT NULL DEFAULT 0,
    cost_usd NUMERIC(8, 6) DEFAULT 0.000000,
    duration_ms INT NOT NULL,
    called_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS ops.conversation (
    conversation_id VARCHAR(100) PRIMARY KEY,
    student_id VARCHAR(100) REFERENCES student.student(student_id) ON DELETE CASCADE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS ops.message (
    message_id SERIAL PRIMARY KEY,
    conversation_id VARCHAR(100) REFERENCES ops.conversation(conversation_id) ON DELETE CASCADE,
    role VARCHAR(20) NOT NULL, -- user, assistant, system
    content TEXT NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS ops.memory_summary (
    summary_id SERIAL PRIMARY KEY,
    student_id VARCHAR(100) REFERENCES student.student(student_id) ON DELETE CASCADE,
    summary_text TEXT NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- =============================================================================
-- RE-PROCESSING TRIGGERS (Hard Rule 7 & Section 6.4)
-- Native PostgreSQL function & triggers to notify queue on direct SQL edits (Adminer / API / Admin UI)
-- =============================================================================

CREATE OR REPLACE FUNCTION ops.notify_reprocess_event()
RETURNS TRIGGER AS $$
DECLARE
    target_student VARCHAR(100);
    ent_type VARCHAR(100);
    ent_id TEXT;
BEGIN
    ent_type := TG_TABLE_SCHEMA || '.' || TG_TABLE_NAME;
    
    IF TG_TABLE_SCHEMA = 'student' THEN
        IF TG_OP = 'DELETE' THEN
            target_student := OLD.student_id;
            ent_id := OLD.student_id;
        ELSE
            target_student := NEW.student_id;
            ent_id := NEW.student_id;
        END IF;
    ELSIF TG_TABLE_NAME IN ('course', 'course_prerequisite', 'course_skill', 'course_offering', 'slot_option') THEN
        IF TG_OP = 'DELETE' THEN
            ent_id := OLD.course_id;
        ELSE
            ent_id := NEW.course_id;
        END IF;
        target_student := 'ALL';
    ELSE
        IF TG_OP = 'DELETE' THEN
            ent_id := CAST(OLD AS TEXT);
        ELSE
            ent_id := CAST(NEW AS TEXT);
        END IF;
        target_student := 'ALL';
    END IF;

    -- Writes made by the application itself are re-processed synchronously by the API;
    -- they are logged as already completed so the worker does not re-plan the same edit twice.
    IF current_setting('ebuddy.source', true) = 'api' THEN
        INSERT INTO ops.reprocess_queue (entity_type, entity_id, action, status, processed_at, result)
        VALUES (ent_type, ent_id, TG_OP, 'completed', CURRENT_TIMESTAMP, 're-processed synchronously by the API');
        RETURN COALESCE(NEW, OLD);
    END IF;

    -- Enqueue into ops.reprocess_queue (direct SQL / Adminer edits)
    INSERT INTO ops.reprocess_queue (entity_type, entity_id, action, status)
    VALUES (ent_type, ent_id, TG_OP, 'pending');

    -- Send PostgreSQL notification event for async listener
    PERFORM pg_notify('reprocess_channel', json_build_object(
        'schema', TG_TABLE_SCHEMA,
        'table', TG_TABLE_NAME,
        'action', TG_OP,
        'student_id', target_student,
        'entity_id', ent_id,
        'timestamp', CURRENT_TIMESTAMP
    )::text);

    RETURN COALESCE(NEW, OLD);
END;
$$ LANGUAGE plpgsql;

-- Attach triggers to editable tables
DROP TRIGGER IF EXISTS trg_student_completed_course ON student.completed_course;
CREATE TRIGGER trg_student_completed_course
AFTER INSERT OR UPDATE OR DELETE ON student.completed_course
FOR EACH ROW EXECUTE FUNCTION ops.notify_reprocess_event();

DROP TRIGGER IF EXISTS trg_student_skill_evidence ON student.skill_evidence;
CREATE TRIGGER trg_student_skill_evidence
AFTER INSERT OR UPDATE OR DELETE ON student.skill_evidence
FOR EACH ROW EXECUTE FUNCTION ops.notify_reprocess_event();

DROP TRIGGER IF EXISTS trg_student_goal ON student.goal;
CREATE TRIGGER trg_student_goal
AFTER INSERT OR UPDATE OR DELETE ON student.goal
FOR EACH ROW EXECUTE FUNCTION ops.notify_reprocess_event();

DROP TRIGGER IF EXISTS trg_student_constraint ON student.constraint;
CREATE TRIGGER trg_student_constraint
AFTER INSERT OR UPDATE OR DELETE ON student.constraint
FOR EACH ROW EXECUTE FUNCTION ops.notify_reprocess_event();

DROP TRIGGER IF EXISTS trg_student_student ON student.student;
CREATE TRIGGER trg_student_student
AFTER INSERT OR UPDATE OR DELETE ON student.student
FOR EACH ROW EXECUTE FUNCTION ops.notify_reprocess_event();

DROP TRIGGER IF EXISTS trg_student_interest ON student.interest;
CREATE TRIGGER trg_student_interest
AFTER INSERT OR UPDATE OR DELETE ON student.interest
FOR EACH ROW EXECUTE FUNCTION ops.notify_reprocess_event();

DROP TRIGGER IF EXISTS trg_kb_course ON kb.course;
CREATE TRIGGER trg_kb_course
AFTER INSERT OR UPDATE OR DELETE ON kb.course
FOR EACH ROW EXECUTE FUNCTION ops.notify_reprocess_event();

DROP TRIGGER IF EXISTS trg_kb_course_prerequisite ON kb.course_prerequisite;
CREATE TRIGGER trg_kb_course_prerequisite
AFTER INSERT OR UPDATE OR DELETE ON kb.course_prerequisite
FOR EACH ROW EXECUTE FUNCTION ops.notify_reprocess_event();

DROP TRIGGER IF EXISTS trg_kb_course_skill ON kb.course_skill;
CREATE TRIGGER trg_kb_course_skill
AFTER INSERT OR UPDATE OR DELETE ON kb.course_skill
FOR EACH ROW EXECUTE FUNCTION ops.notify_reprocess_event();

DROP TRIGGER IF EXISTS trg_kb_slot_option ON kb.slot_option;
CREATE TRIGGER trg_kb_slot_option
AFTER INSERT OR UPDATE OR DELETE ON kb.slot_option
FOR EACH ROW EXECUTE FUNCTION ops.notify_reprocess_event();

DROP TRIGGER IF EXISTS trg_kb_course_offering ON kb.course_offering;
CREATE TRIGGER trg_kb_course_offering
AFTER INSERT OR UPDATE OR DELETE ON kb.course_offering
FOR EACH ROW EXECUTE FUNCTION ops.notify_reprocess_event();

DROP TRIGGER IF EXISTS trg_kb_academic_rule ON kb.academic_rule;
CREATE TRIGGER trg_kb_academic_rule
AFTER INSERT OR UPDATE OR DELETE ON kb.academic_rule
FOR EACH ROW EXECUTE FUNCTION ops.notify_reprocess_event();

-- =============================================================================
-- CORE TO CORE SCHEMA EXTENSIONS (Section 5)
-- =============================================================================

CREATE TABLE IF NOT EXISTS kb.academic_calendar (
    id SERIAL PRIMARY KEY,
    semester VARCHAR(20) NOT NULL,
    week_number INT NOT NULL,
    week_start DATE NOT NULL,
    week_type VARCHAR(50) NOT NULL, -- teaching, midsem, endsem, break, holiday
    calendar_factor NUMERIC(3, 2) NOT NULL DEFAULT 1.0,
    source_url TEXT,
    verified BOOLEAN DEFAULT TRUE
);

CREATE TABLE IF NOT EXISTS student.student_enrollment (
    id SERIAL PRIMARY KEY,
    student_id VARCHAR(100) REFERENCES student.student(student_id) ON DELETE CASCADE,
    course_code VARCHAR(50) NOT NULL,
    semester INT NOT NULL,
    status VARCHAR(20) NOT NULL, -- current, completed
    grade VARCHAR(5),
    grade_source VARCHAR(50) DEFAULT 'institute_transcript'
);

CREATE TABLE IF NOT EXISTS kb.area_skill (
    area_id VARCHAR(50) REFERENCES kb.research_area(area_id) ON DELETE CASCADE,
    skill_id VARCHAR(100) REFERENCES kb.skill(skill_id) ON DELETE CASCADE,
    required_level NUMERIC(5, 2) NOT NULL,
    PRIMARY KEY (area_id, skill_id)
);

CREATE TABLE IF NOT EXISTS kb.faculty_area (
    faculty_id VARCHAR(100) REFERENCES kb.faculty(faculty_id) ON DELETE CASCADE,
    area_id VARCHAR(50) REFERENCES kb.research_area(area_id) ON DELETE CASCADE,
    weight NUMERIC(3, 2) DEFAULT 1.0,
    PRIMARY KEY (faculty_id, area_id)
);

CREATE TABLE IF NOT EXISTS kb.paper (
    paper_id VARCHAR(100) PRIMARY KEY,
    title VARCHAR(500) NOT NULL,
    year INT,
    venue VARCHAR(255),
    doi_or_url TEXT,
    abstract TEXT,
    open_access BOOLEAN DEFAULT FALSE,
    licence VARCHAR(100),
    fulltext_path TEXT,
    source_url TEXT,
    retrieved_on DATE,
    verified BOOLEAN DEFAULT TRUE
);

CREATE TABLE IF NOT EXISTS kb.paper_author (
    id SERIAL PRIMARY KEY,
    paper_id VARCHAR(100) REFERENCES kb.paper(paper_id) ON DELETE CASCADE,
    faculty_id VARCHAR(100) REFERENCES kb.faculty(faculty_id) ON DELETE SET NULL,
    author_name VARCHAR(255) NOT NULL,
    author_order INT NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS kb.paper_chunk (
    chunk_id VARCHAR(100) PRIMARY KEY,
    paper_id VARCHAR(100) REFERENCES kb.paper(paper_id) ON DELETE CASCADE,
    page INT NOT NULL,
    chunk_index INT NOT NULL,
    text TEXT NOT NULL,
    embedding JSONB
);

CREATE TABLE IF NOT EXISTS kb.paper_skill (
    paper_id VARCHAR(100) REFERENCES kb.paper(paper_id) ON DELETE CASCADE,
    skill_id VARCHAR(100) REFERENCES kb.skill(skill_id) ON DELETE CASCADE,
    level NUMERIC(5, 2) NOT NULL,
    reviewed BOOLEAN DEFAULT FALSE,
    PRIMARY KEY (paper_id, skill_id)
);

CREATE TABLE IF NOT EXISTS kb.taster_task (
    id VARCHAR(100) PRIMARY KEY,
    area_id VARCHAR(50) REFERENCES kb.research_area(area_id) ON DELETE CASCADE,
    kind VARCHAR(50) NOT NULL, -- read_abstract, solve_problem, short_writeup
    prompt TEXT NOT NULL,
    rubric TEXT NOT NULL,
    est_minutes INT DEFAULT 30
);

CREATE TABLE IF NOT EXISTS plan.weekly_focus (
    id SERIAL PRIMARY KEY,
    student_id VARCHAR(100) REFERENCES student.student(student_id) ON DELETE CASCADE,
    week_start DATE NOT NULL,
    budget_hours NUMERIC(4, 1) NOT NULL,
    focus_items JSONB NOT NULL DEFAULT '[]',
    version INT NOT NULL DEFAULT 1,
    created_by VARCHAR(50) DEFAULT 'system'
);

CREATE TABLE IF NOT EXISTS student.reflection (
    id SERIAL PRIMARY KEY,
    student_id VARCHAR(100) REFERENCES student.student(student_id) ON DELETE CASCADE,
    week_start DATE NOT NULL,
    worked TEXT,
    didnt_work TEXT,
    self_rating INT CHECK (self_rating BETWEEN 1 AND 5),
    hours_spent NUMERIC(4, 1)
);

CREATE TABLE IF NOT EXISTS student.interest_signal (
    id SERIAL PRIMARY KEY,
    student_id VARCHAR(100) REFERENCES student.student(student_id) ON DELETE CASCADE,
    area_id VARCHAR(50) REFERENCES kb.research_area(area_id) ON DELETE CASCADE,
    kind VARCHAR(50) NOT NULL, -- stated, taster_score, quiz, project
    value NUMERIC(5, 2) NOT NULL,
    source VARCHAR(100),
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS student.faculty_match (
    id SERIAL PRIMARY KEY,
    student_id VARCHAR(100) REFERENCES student.student(student_id) ON DELETE CASCADE,
    faculty_id VARCHAR(100) REFERENCES kb.faculty(faculty_id) ON DELETE CASCADE,
    score NUMERIC(5, 2) NOT NULL,
    score_breakdown JSONB NOT NULL,
    reasons JSONB NOT NULL,
    computed_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    rank INT NOT NULL
);

CREATE TABLE IF NOT EXISTS student.approach (
    id SERIAL PRIMARY KEY,
    student_id VARCHAR(100) REFERENCES student.student(student_id) ON DELETE CASCADE,
    faculty_id VARCHAR(100) REFERENCES kb.faculty(faculty_id) ON DELETE CASCADE,
    status VARCHAR(50) NOT NULL DEFAULT 'drafting', -- drafting, sent, replied, meeting, accepted, declined, no_reply
    sent_on DATE,
    last_update TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    notes TEXT
);

CREATE TABLE IF NOT EXISTS student.project (
    id VARCHAR(100) PRIMARY KEY,
    student_id VARCHAR(100) REFERENCES student.student(student_id) ON DELETE CASCADE,
    faculty_id VARCHAR(100) REFERENCES kb.faculty(faculty_id) ON DELETE SET NULL,
    title VARCHAR(500) NOT NULL,
    status VARCHAR(50) NOT NULL DEFAULT 'active',
    started_on DATE DEFAULT CURRENT_DATE
);

CREATE TABLE IF NOT EXISTS student.project_milestone (
    id SERIAL PRIMARY KEY,
    project_id VARCHAR(100) REFERENCES student.project(id) ON DELETE CASCADE,
    order_no INT NOT NULL,
    name VARCHAR(255) NOT NULL,
    due_week INT NOT NULL,
    checkpoint_kind VARCHAR(50) NOT NULL,
    rubric TEXT NOT NULL,
    status VARCHAR(50) DEFAULT 'pending'
);

CREATE TABLE IF NOT EXISTS student.research_log (
    id SERIAL PRIMARY KEY,
    project_id VARCHAR(100) REFERENCES student.project(id) ON DELETE CASCADE,
    week_start DATE NOT NULL,
    done TEXT,
    blockers TEXT,
    next TEXT
);

CREATE TABLE IF NOT EXISTS kb.industry_milestone (
    id VARCHAR(100) PRIMARY KEY,
    department VARCHAR(50) NOT NULL,
    name VARCHAR(255) NOT NULL,
    kind VARCHAR(50) NOT NULL, -- exam, tool_skill, club, internship
    typical_timing VARCHAR(100),
    related_exam_id VARCHAR(100),
    source_url TEXT
);

-- Triggers for Core-to-Core updates
DROP TRIGGER IF EXISTS trg_student_approach ON student.approach;
CREATE TRIGGER trg_student_approach
AFTER INSERT OR UPDATE OR DELETE ON student.approach
FOR EACH ROW EXECUTE FUNCTION ops.notify_reprocess_event();

DROP TRIGGER IF EXISTS trg_student_reflection ON student.reflection;
CREATE TRIGGER trg_student_reflection
AFTER INSERT OR UPDATE OR DELETE ON student.reflection
FOR EACH ROW EXECUTE FUNCTION ops.notify_reprocess_event();

-- =============================================================================
-- SCHEMA: kb & student (MBA & Core-to-MBA Extensions)
-- =============================================================================

CREATE TABLE IF NOT EXISTS kb.mba_route (
    id VARCHAR(50) PRIMARY KEY,
    name VARCHAR(255) NOT NULL,
    description TEXT,
    typical_timing TEXT
);

CREATE TABLE IF NOT EXISTS kb.mba_exam (
    id VARCHAR(50) PRIMARY KEY,
    name VARCHAR(100) NOT NULL,
    conducting_body TEXT,
    route_ids TEXT,
    pattern TEXT,
    total_questions VARCHAR(50),
    total_minutes INT,
    marking_scheme TEXT,
    score_scale TEXT,
    attempts_rule TEXT,
    eligibility TEXT,
    official_url TEXT,
    source_url TEXT,
    source_type VARCHAR(50) DEFAULT 'official',
    retrieved_on DATE,
    verified BOOLEAN DEFAULT FALSE,
    verified_by VARCHAR(100)
);

CREATE TABLE IF NOT EXISTS kb.mba_exam_cycle (
    id SERIAL PRIMARY KEY,
    exam_id VARCHAR(50) REFERENCES kb.mba_exam(id) ON DELETE CASCADE,
    cycle VARCHAR(50) NOT NULL,
    organiser TEXT,
    reg_open TEXT,                   -- free text as published (some cycles are 'Rolling')
    reg_close TEXT,
    exam_dates TEXT,
    admit_card_date TEXT,
    result_date TEXT,
    fee TEXT,                        -- free text as published (e.g. category-wise fees)
    notes TEXT,
    source_url TEXT,
    source_type VARCHAR(50) DEFAULT 'official',
    retrieved_on DATE,
    verified BOOLEAN DEFAULT FALSE,
    verified_by VARCHAR(100)
);

CREATE TABLE IF NOT EXISTS kb.mba_exam_section (
    id SERIAL PRIMARY KEY,
    exam_id VARCHAR(50) REFERENCES kb.mba_exam(id) ON DELETE CASCADE,
    section VARCHAR(100) NOT NULL,
    questions VARCHAR(50),
    minutes INT,
    notes TEXT,
    source_url TEXT,
    source_type VARCHAR(50) DEFAULT 'official',
    retrieved_on DATE,
    verified BOOLEAN DEFAULT FALSE,
    verified_by VARCHAR(100)
);

CREATE TABLE IF NOT EXISTS kb.mba_syllabus_topic (
    id VARCHAR(50) PRIMARY KEY,
    exam_id VARCHAR(50) REFERENCES kb.mba_exam(id) ON DELETE CASCADE,
    section VARCHAR(100) NOT NULL,
    topic VARCHAR(150) NOT NULL,
    subtopics TEXT,
    source_type VARCHAR(50) DEFAULT 'team_curated',
    verified BOOLEAN DEFAULT FALSE,
    verified_by VARCHAR(100)
);

CREATE TABLE IF NOT EXISTS kb.mba_institution (
    id VARCHAR(50) PRIMARY KEY,
    name VARCHAR(255) NOT NULL,
    type VARCHAR(50),
    city VARCHAR(100),
    official_url TEXT,
    source_url TEXT,
    source_type VARCHAR(50) DEFAULT 'official',
    retrieved_on DATE,
    verified BOOLEAN DEFAULT FALSE,
    verified_by VARCHAR(100)
);

CREATE TABLE IF NOT EXISTS kb.mba_programme (
    id VARCHAR(50) PRIMARY KEY,
    institution_id VARCHAR(50) REFERENCES kb.mba_institution(id) ON DELETE CASCADE,
    programme_name VARCHAR(255) NOT NULL,
    degree VARCHAR(50),
    duration_months INT,
    exams_accepted TEXT,
    work_ex_policy TEXT,
    selection_process TEXT,
    application_deadline DATE,
    fees TEXT,                       -- free text as published
    official_url TEXT,
    source_url TEXT,
    source_type VARCHAR(50) DEFAULT 'official',
    retrieved_on DATE,
    verified BOOLEAN DEFAULT FALSE,
    verified_by VARCHAR(100)
);

CREATE TABLE IF NOT EXISTS kb.mba_admission_stat (
    id SERIAL PRIMARY KEY,
    programme_id VARCHAR(50) REFERENCES kb.mba_programme(id) ON DELETE CASCADE,
    year INT,
    category VARCHAR(20),
    stage VARCHAR(50),
    cutoff_value NUMERIC(6,2),
    cutoff_type VARCHAR(50),
    source_url TEXT,
    source_type VARCHAR(50) DEFAULT 'official',
    retrieved_on DATE,
    verified BOOLEAN DEFAULT FALSE,
    verified_by VARCHAR(100)
);

CREATE TABLE IF NOT EXISTS kb.mba_milestone (
    id VARCHAR(50) PRIMARY KEY,
    route_id VARCHAR(50) REFERENCES kb.mba_route(id) ON DELETE CASCADE,
    name VARCHAR(255) NOT NULL,
    typical_timing TEXT,
    depends_on VARCHAR(50),
    exam_id VARCHAR(50)
);

CREATE TABLE IF NOT EXISTS kb.mba_prep_template (
    id VARCHAR(50) PRIMARY KEY,
    exam_id VARCHAR(50),
    speed_months INT NOT NULL,
    weekly_hours INT NOT NULL,
    phases_summary TEXT,
    readiness_rule TEXT
);

CREATE TABLE IF NOT EXISTS kb.mba_template_phase (
    id SERIAL PRIMARY KEY,
    template_id VARCHAR(50) REFERENCES kb.mba_prep_template(id) ON DELETE CASCADE,
    "order" INT NOT NULL,
    name VARCHAR(255) NOT NULL,
    share_of_weeks NUMERIC(4,3) NOT NULL,
    sections TEXT,
    checkpoint TEXT
);

CREATE TABLE IF NOT EXISTS kb.mba_practice_item (
    id VARCHAR(50) PRIMARY KEY,
    exam_id VARCHAR(50),
    section VARCHAR(100) NOT NULL,
    topic VARCHAR(150) NOT NULL,
    difficulty NUMERIC(3,1),
    type VARCHAR(50),
    stem TEXT NOT NULL,
    option_a TEXT,
    option_b TEXT,
    option_c TEXT,
    option_d TEXT,
    answer TEXT NOT NULL,
    explanation TEXT,
    source_type VARCHAR(50) DEFAULT 'team_written',
    reviewed BOOLEAN DEFAULT FALSE,
    reviewed_by VARCHAR(100)
);

CREATE TABLE IF NOT EXISTS kb.mba_interview_question (
    id VARCHAR(50) PRIMARY KEY,
    category VARCHAR(100) NOT NULL,
    question TEXT NOT NULL,
    what_good_looks_like TEXT,
    source_type VARCHAR(50) DEFAULT 'team_written'
);

CREATE TABLE IF NOT EXISTS kb.mba_interview_rubric (
    criterion VARCHAR(100) PRIMARY KEY,
    score_1 TEXT NOT NULL,
    score_2 TEXT NOT NULL,
    score_3 TEXT NOT NULL,
    score_4 TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS kb.mba_application_checklist_item (
    id VARCHAR(50) PRIMARY KEY,
    item TEXT NOT NULL,
    applies_to TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS kb.mba_learning_method (
    id VARCHAR(50) PRIMARY KEY,
    name VARCHAR(100) NOT NULL,
    when_to_use TEXT,
    how TEXT
);

CREATE TABLE IF NOT EXISTS kb.mba_resource (
    id VARCHAR(50) PRIMARY KEY,
    title VARCHAR(255) NOT NULL,
    url TEXT NOT NULL,
    provider VARCHAR(100),
    type VARCHAR(50),
    exam_ids TEXT,
    free BOOLEAN DEFAULT TRUE
);

-- Core to MBA Specific Tables
CREATE TABLE IF NOT EXISTS kb.career_path (
    id VARCHAR(50) PRIMARY KEY,
    branch VARCHAR(10) NOT NULL, -- EE, MM, any
    name VARCHAR(255) NOT NULL,
    description TEXT,
    typical_roles TEXT,
    skills_valued TEXT,
    sectors TEXT,
    source_type VARCHAR(50) DEFAULT 'team_curated',
    reviewed BOOLEAN DEFAULT FALSE,
    reviewed_by VARCHAR(100)
);

CREATE TABLE IF NOT EXISTS kb.branch_pi_topic (
    id VARCHAR(50) PRIMARY KEY,
    branch VARCHAR(10) NOT NULL,
    topic VARCHAR(255) NOT NULL,
    subtopics TEXT,
    interview_level_notes TEXT,
    reviewed BOOLEAN DEFAULT FALSE,
    reviewed_by VARCHAR(100)
);

CREATE TABLE IF NOT EXISTS kb.branch_pi_question (
    id VARCHAR(50) PRIMARY KEY,
    branch VARCHAR(10) NOT NULL,
    topic_id VARCHAR(50) REFERENCES kb.branch_pi_topic(id) ON DELETE CASCADE,
    question TEXT NOT NULL,
    what_good_looks_like TEXT,
    source_type VARCHAR(50) DEFAULT 'team_curated',
    reviewed BOOLEAN DEFAULT FALSE,
    reviewed_by VARCHAR(100)
);

CREATE TABLE IF NOT EXISTS kb.profile_audit_rubric (
    criterion VARCHAR(100) PRIMARY KEY,
    level_1 TEXT NOT NULL,
    level_2 TEXT NOT NULL,
    level_3 TEXT NOT NULL,
    level_4 TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS kb.profile_action (
    id VARCHAR(50) PRIMARY KEY,
    branch VARCHAR(10) NOT NULL,
    action TEXT NOT NULL,
    criterion_improved VARCHAR(100) NOT NULL,
    effort_hours INT NOT NULL,
    timing VARCHAR(100),
    course_code VARCHAR(50),
    reviewed BOOLEAN DEFAULT FALSE,
    reviewed_by VARCHAR(100)
);

CREATE TABLE IF NOT EXISTS student.story_draft (
    id SERIAL PRIMARY KEY,
    student_id VARCHAR(100) REFERENCES student.student(student_id) ON DELETE CASCADE,
    kind VARCHAR(50) NOT NULL,
    version INT NOT NULL DEFAULT 1,
    text TEXT NOT NULL,
    rubric_scores_json JSONB DEFAULT '{}',
    feedback TEXT,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS student.decision_option (
    id SERIAL PRIMARY KEY,
    student_id VARCHAR(100) REFERENCES student.student(student_id) ON DELETE CASCADE,
    option VARCHAR(50) NOT NULL,
    timeline_json JSONB DEFAULT '{}',
    tradeoffs_text TEXT,
    chosen BOOLEAN DEFAULT FALSE,
    decided_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS student.mba_mock_result (
    id SERIAL PRIMARY KEY,
    student_id VARCHAR(100) REFERENCES student.student(student_id) ON DELETE CASCADE,
    exam_id VARCHAR(50) NOT NULL,
    mock_name VARCHAR(255) NOT NULL,
    raw_score NUMERIC(6,2),
    scaled_score NUMERIC(6,2),
    percentile NUMERIC(5,2),
    accuracy NUMERIC(5,2),
    section_scores_json JSONB DEFAULT '{}',
    taken_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS student.mba_error_log (
    id SERIAL PRIMARY KEY,
    student_id VARCHAR(100) REFERENCES student.student(student_id) ON DELETE CASCADE,
    item_id VARCHAR(50),
    section VARCHAR(100),
    topic VARCHAR(150),
    mistake_type VARCHAR(50) NOT NULL,
    review_notes TEXT,
    logged_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS student.mba_application (
    id SERIAL PRIMARY KEY,
    student_id VARCHAR(100) REFERENCES student.student(student_id) ON DELETE CASCADE,
    institution_id VARCHAR(50),
    programme_id VARCHAR(50),
    stage VARCHAR(50) DEFAULT 'shortlisted',
    deadline DATE,
    status VARCHAR(50) DEFAULT 'pending',
    notes TEXT
);

CREATE TABLE IF NOT EXISTS student.mba_interview_session (
    id SERIAL PRIMARY KEY,
    student_id VARCHAR(100) REFERENCES student.student(student_id) ON DELETE CASCADE,
    question_id VARCHAR(50),
    response_text TEXT,
    rubric_scores_json JSONB DEFAULT '{}',
    feedback TEXT,
    conducted_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS student.mba_exam_result (
    id SERIAL PRIMARY KEY,
    student_id VARCHAR(100) REFERENCES student.student(student_id) ON DELETE CASCADE,
    exam_id VARCHAR(50) NOT NULL,
    score NUMERIC(6,2),
    percentile NUMERIC(5,2),
    sectional_scores_json JSONB DEFAULT '{}',
    recorded_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- Triggers for MBA re-processing
DROP TRIGGER IF EXISTS trg_mba_programme ON kb.mba_programme;
CREATE TRIGGER trg_mba_programme
AFTER INSERT OR UPDATE OR DELETE ON kb.mba_programme
FOR EACH ROW EXECUTE FUNCTION ops.notify_reprocess_event();

DROP TRIGGER IF EXISTS trg_mba_admission_stat ON kb.mba_admission_stat;
CREATE TRIGGER trg_mba_admission_stat
AFTER INSERT OR UPDATE OR DELETE ON kb.mba_admission_stat
FOR EACH ROW EXECUTE FUNCTION ops.notify_reprocess_event();

DROP TRIGGER IF EXISTS trg_career_path ON kb.career_path;
CREATE TRIGGER trg_career_path
AFTER INSERT OR UPDATE OR DELETE ON kb.career_path
FOR EACH ROW EXECUTE FUNCTION ops.notify_reprocess_event();

-- Core to M.Tech & Higher Studies Tables
-- =============================================================================

CREATE TABLE IF NOT EXISTS kb.route (
    id VARCHAR(50) PRIMARY KEY,
    name VARCHAR(255) NOT NULL,
    description TEXT
);

CREATE TABLE IF NOT EXISTS kb.exam (
    id VARCHAR(50) PRIMARY KEY,
    name VARCHAR(255) NOT NULL,
    conducting_body VARCHAR(255),
    route_ids TEXT,
    pattern_json TEXT,
    marking_scheme TEXT,
    score_scale VARCHAR(100),
    score_validity_years INT DEFAULT 3,
    official_url TEXT,
    source_url TEXT,
    source_type VARCHAR(50) DEFAULT 'official',
    retrieved_on DATE,
    cycle VARCHAR(50),
    verified BOOLEAN DEFAULT FALSE,
    verified_by VARCHAR(255)
);

CREATE TABLE IF NOT EXISTS kb.exam_cycle (
    id VARCHAR(100) PRIMARY KEY,
    exam_id VARCHAR(50) REFERENCES kb.exam(id) ON DELETE CASCADE,
    cycle VARCHAR(50) NOT NULL,
    organiser VARCHAR(255),
    reg_open TEXT,                   -- free text as published (dates may be ranges or conflicting sources)
    reg_close TEXT,
    exam_dates TEXT,
    admit_card_date DATE,
    result_date DATE,
    fee NUMERIC(10, 2),
    source_url TEXT,
    source_type VARCHAR(50) DEFAULT 'official',
    retrieved_on DATE,
    verified BOOLEAN DEFAULT FALSE,
    verified_by VARCHAR(255)
);

CREATE TABLE IF NOT EXISTS kb.exam_paper (
    id VARCHAR(50) PRIMARY KEY,
    exam_id VARCHAR(50) REFERENCES kb.exam(id) ON DELETE CASCADE,
    paper_code VARCHAR(50) NOT NULL,
    name VARCHAR(255) NOT NULL,
    branches_mapped TEXT,
    allowed_second_papers TEXT,
    syllabus_url TEXT,
    source_url TEXT,
    source_type VARCHAR(50) DEFAULT 'official',
    retrieved_on DATE,
    cycle VARCHAR(50),
    verified BOOLEAN DEFAULT FALSE,
    verified_by VARCHAR(255)
);

CREATE TABLE IF NOT EXISTS kb.syllabus_topic (
    id VARCHAR(100) PRIMARY KEY,
    paper_code VARCHAR(50) NOT NULL,
    section VARCHAR(100) NOT NULL,
    topic VARCHAR(255) NOT NULL,
    subtopics TEXT,
    source_url TEXT,
    source_type VARCHAR(50) DEFAULT 'official',
    retrieved_on DATE,
    cycle VARCHAR(50),
    verified BOOLEAN DEFAULT FALSE,
    verified_by VARCHAR(255)
);

CREATE TABLE IF NOT EXISTS kb.topic_weightage (
    id VARCHAR(100) PRIMARY KEY,
    paper_code VARCHAR(50) NOT NULL,
    topic_id VARCHAR(100) REFERENCES kb.syllabus_topic(id) ON DELETE CASCADE,
    year INT NOT NULL,
    marks NUMERIC(5, 2) NOT NULL,
    source_url TEXT,
    source_type VARCHAR(50) DEFAULT 'official',
    retrieved_on DATE,
    cycle VARCHAR(50),
    verified BOOLEAN DEFAULT FALSE,
    verified_by VARCHAR(255)
);

CREATE TABLE IF NOT EXISTS kb.course_topic_map (
    id VARCHAR(100) PRIMARY KEY,
    course_code VARCHAR(50) NOT NULL,
    topic_id VARCHAR(100) REFERENCES kb.syllabus_topic(id) ON DELETE CASCADE,
    coverage VARCHAR(50) NOT NULL DEFAULT 'partial', -- 'full' / 'partial'
    reviewed_by VARCHAR(255),
    source_url TEXT,
    source_type VARCHAR(50) DEFAULT 'official',
    retrieved_on DATE,
    cycle VARCHAR(50),
    verified BOOLEAN DEFAULT FALSE,
    verified_by VARCHAR(255)
);

CREATE TABLE IF NOT EXISTS kb.pyq_item (
    id VARCHAR(100) PRIMARY KEY,
    paper_code VARCHAR(50) NOT NULL,
    year INT NOT NULL,
    topic_id VARCHAR(100) REFERENCES kb.syllabus_topic(id) ON DELETE CASCADE,
    question_ref TEXT NOT NULL,
    marks NUMERIC(4, 1) DEFAULT 1.0,
    type VARCHAR(50) DEFAULT 'MCQ', -- MCQ / MSQ / NAT
    answer_key_source TEXT,
    source_url TEXT,
    source_type VARCHAR(50) DEFAULT 'official',
    retrieved_on DATE,
    cycle VARCHAR(50),
    verified BOOLEAN DEFAULT FALSE,
    verified_by VARCHAR(255)
);

CREATE TABLE IF NOT EXISTS kb.institution (
    id VARCHAR(100) PRIMARY KEY,
    name VARCHAR(255) NOT NULL,
    type VARCHAR(50) NOT NULL, -- IIT / IISc / NIT / IIIT / other
    city VARCHAR(100),
    official_url TEXT,
    source_url TEXT,
    source_type VARCHAR(50) DEFAULT 'official',
    retrieved_on DATE,
    cycle VARCHAR(50),
    verified BOOLEAN DEFAULT FALSE,
    verified_by VARCHAR(255)
);

CREATE TABLE IF NOT EXISTS kb.higher_programme (
    id VARCHAR(100) PRIMARY KEY,
    institution_id VARCHAR(100) REFERENCES kb.institution(id) ON DELETE CASCADE,
    degree VARCHAR(50) NOT NULL, -- M.Tech / ME / MS(R) / Direct PhD
    department VARCHAR(100) NOT NULL,
    specialisation VARCHAR(255) NOT NULL,
    exams_accepted TEXT,
    gate_papers_accepted TEXT,
    branches_eligible TEXT,
    min_qualifying_criteria TEXT,
    selection_mode VARCHAR(100) DEFAULT 'GATE score', -- GATE score / written test / interview
    application_portal VARCHAR(50) DEFAULT 'COAP', -- COAP / CCMT / institute
    application_deadline DATE,
    fees NUMERIC(10, 2),
    stipend_or_assistantship TEXT,
    research_areas TEXT,
    source_url TEXT,
    source_type VARCHAR(50) DEFAULT 'official',
    retrieved_on DATE,
    cycle VARCHAR(50),
    verified BOOLEAN DEFAULT FALSE,
    verified_by VARCHAR(255)
);

CREATE TABLE IF NOT EXISTS kb.admission_stat (
    id VARCHAR(100) PRIMARY KEY,
    programme_id VARCHAR(100) REFERENCES kb.higher_programme(id) ON DELETE CASCADE,
    year INT NOT NULL,
    category VARCHAR(50) NOT NULL, -- GEN / OBC-NCL / EWS / SC / ST / PwD
    round VARCHAR(50) NOT NULL,
    closing_score_or_rank NUMERIC(8, 2) NOT NULL,
    score_type VARCHAR(50) DEFAULT 'GATE score', -- 'GATE score' / 'AIR'
    source_url TEXT,
    source_type VARCHAR(50) DEFAULT 'official',
    retrieved_on DATE,
    cycle VARCHAR(50),
    verified BOOLEAN DEFAULT FALSE,
    verified_by VARCHAR(255)
);

CREATE TABLE IF NOT EXISTS kb.psu (
    id VARCHAR(100) PRIMARY KEY,
    name VARCHAR(255) NOT NULL,
    recruits_via_gate BOOLEAN DEFAULT TRUE,
    disciplines TEXT,
    source_url TEXT,
    source_type VARCHAR(50) DEFAULT 'official',
    retrieved_on DATE,
    cycle VARCHAR(50),
    verified BOOLEAN DEFAULT FALSE,
    verified_by VARCHAR(255)
);

CREATE TABLE IF NOT EXISTS kb.psu_cycle (
    id VARCHAR(100) PRIMARY KEY,
    psu_id VARCHAR(100) REFERENCES kb.psu(id) ON DELETE CASCADE,
    cycle VARCHAR(50) NOT NULL,
    gate_year_used INT,
    application_window TEXT,
    disciplines TEXT,
    past_cutoff NUMERIC(8, 2),
    source_url TEXT,
    source_type VARCHAR(50) DEFAULT 'official',
    retrieved_on DATE,
    verified BOOLEAN DEFAULT FALSE,
    verified_by VARCHAR(255)
);

CREATE TABLE IF NOT EXISTS kb.counselling_cycle (
    id VARCHAR(100) PRIMARY KEY,
    portal VARCHAR(50) NOT NULL, -- COAP / CCMT
    cycle VARCHAR(50) NOT NULL,
    round_dates TEXT,
    source_url TEXT,
    source_type VARCHAR(50) DEFAULT 'official',
    retrieved_on DATE,
    verified BOOLEAN DEFAULT FALSE,
    verified_by VARCHAR(255)
);

CREATE TABLE IF NOT EXISTS kb.prep_template (
    id VARCHAR(100) PRIMARY KEY,
    paper_code VARCHAR(50) NOT NULL,
    speed_months INT NOT NULL, -- 12 / 6 / 3
    readiness_rule_json TEXT,
    source_url TEXT,
    source_type VARCHAR(50) DEFAULT 'official',
    retrieved_on DATE,
    cycle VARCHAR(50),
    verified BOOLEAN DEFAULT FALSE,
    verified_by VARCHAR(255)
);

CREATE TABLE IF NOT EXISTS kb.template_phase (
    id VARCHAR(100) PRIMARY KEY,
    template_id VARCHAR(100) REFERENCES kb.prep_template(id) ON DELETE CASCADE,
    phase_order INT NOT NULL,
    name VARCHAR(255) NOT NULL,
    share_of_weeks NUMERIC(4, 3) NOT NULL,
    topic_selector VARCHAR(255),
    checkpoint VARCHAR(255),
    activities TEXT,
    source_url TEXT,
    source_type VARCHAR(50) DEFAULT 'official',
    retrieved_on DATE,
    cycle VARCHAR(50),
    verified BOOLEAN DEFAULT FALSE,
    verified_by VARCHAR(255)
);

CREATE TABLE IF NOT EXISTS student.mock_result (
    id VARCHAR(100) PRIMARY KEY,
    student_id VARCHAR(100) REFERENCES student.student(student_id) ON DELETE CASCADE,
    mock_id VARCHAR(100) NOT NULL,
    kind VARCHAR(50) NOT NULL, -- topic test / subject test / full mock / official result
    score NUMERIC(6, 2) NOT NULL,
    max_score NUMERIC(6, 2) NOT NULL DEFAULT 100.0,
    percentile NUMERIC(5, 2),
    time_taken INT,
    topic_breakdown_json TEXT,
    taken_on DATE DEFAULT CURRENT_DATE
);

CREATE TABLE IF NOT EXISTS student.error_log (
    id VARCHAR(100) PRIMARY KEY,
    student_id VARCHAR(100) REFERENCES student.student(student_id) ON DELETE CASCADE,
    item_ref VARCHAR(255) NOT NULL,
    topic_id VARCHAR(100) NOT NULL,
    mistake_type VARCHAR(50) NOT NULL, -- concept / calculation / reading / time
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS student.application (
    id VARCHAR(100) PRIMARY KEY,
    student_id VARCHAR(100) REFERENCES student.student(student_id) ON DELETE CASCADE,
    target_id VARCHAR(100) NOT NULL, -- programme_id or psu_id
    target_type VARCHAR(50) NOT NULL DEFAULT 'programme', -- programme / psu
    tier VARCHAR(50), -- Reach / Target / Safe
    status VARCHAR(50) DEFAULT 'draft', -- draft / submitted / shortlisted / offered / rejected
    checklist_json TEXT,
    deadline DATE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS student.interview_session (
    id VARCHAR(100) PRIMARY KEY,
    student_id VARCHAR(100) REFERENCES student.student(student_id) ON DELETE CASCADE,
    programme_id VARCHAR(100),
    kind VARCHAR(50) NOT NULL DEFAULT 'technical', -- technical / research
    transcript_summary TEXT,
    rubric_scores TEXT,
    feedback TEXT,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS student.gate_result (
    id VARCHAR(100) PRIMARY KEY,
    student_id VARCHAR(100) REFERENCES student.student(student_id) ON DELETE CASCADE,
    cycle VARCHAR(50) NOT NULL,
    paper_code VARCHAR(50) NOT NULL,
    score NUMERIC(6, 2) NOT NULL,
    rank INT,
    verified_by_student BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- Triggers for Core-to-MTech student updates to trigger re-processing
DROP TRIGGER IF EXISTS trg_student_mock_result ON student.mock_result;
CREATE TRIGGER trg_student_mock_result
AFTER INSERT OR UPDATE OR DELETE ON student.mock_result
FOR EACH ROW EXECUTE FUNCTION ops.notify_reprocess_event();

DROP TRIGGER IF EXISTS trg_student_application ON student.application;
CREATE TRIGGER trg_student_application
AFTER INSERT OR UPDATE OR DELETE ON student.application
FOR EACH ROW EXECUTE FUNCTION ops.notify_reprocess_event();

DROP TRIGGER IF EXISTS trg_student_gate_result ON student.gate_result;
CREATE TRIGGER trg_student_gate_result
AFTER INSERT OR UPDATE OR DELETE ON student.gate_result
FOR EACH ROW EXECUTE FUNCTION ops.notify_reprocess_event();

-- =============================================================================
-- CAREER TRACK KNOWLEDGE BASE (SDE / Data Analyst / AI-ML) - v1.4.0
-- Loaded by scripts/seed_loader.py from sde/output, da/output, aiml/output via app/kb/track_repo.py
-- =============================================================================

CREATE TABLE IF NOT EXISTS kb.track (
    track_id VARCHAR(20) PRIMARY KEY,
    goal_id VARCHAR(100) REFERENCES kb.goal(goal_id),
    name VARCHAR(200) NOT NULL,
    total_est_hours NUMERIC(8, 1),
    source_id VARCHAR(100) REFERENCES kb.source(source_id)
);

CREATE TABLE IF NOT EXISTS kb.track_phase (
    track_id VARCHAR(20) REFERENCES kb.track(track_id) ON DELETE CASCADE,
    phase_id VARCHAR(100) NOT NULL,
    phase_order INT NOT NULL,
    name VARCHAR(200) NOT NULL,
    objective TEXT,
    est_hours NUMERIC(8, 1),
    hours_basis VARCHAR(30),          -- source | design_default
    pass_threshold_pct NUMERIC(5, 2),
    PRIMARY KEY (track_id, phase_id)
);

CREATE TABLE IF NOT EXISTS kb.track_phase_skill (
    track_id VARCHAR(20) NOT NULL,
    phase_id VARCHAR(100) NOT NULL,
    skill_id VARCHAR(100) REFERENCES kb.skill(skill_id),
    required_level NUMERIC(5, 2) NOT NULL,
    status VARCHAR(50) DEFAULT 'draft_for_review',
    source_id VARCHAR(100) REFERENCES kb.source(source_id),
    PRIMARY KEY (track_id, phase_id, skill_id)
);

CREATE TABLE IF NOT EXISTS kb.track_resource (
    resource_id VARCHAR(100) PRIMARY KEY,
    track_id VARCHAR(20) REFERENCES kb.track(track_id) ON DELETE CASCADE,
    phase_id VARCHAR(100) NOT NULL,
    title TEXT NOT NULL,
    provider TEXT,
    url TEXT,
    resource_type VARCHAR(100),
    topic TEXT,
    link_verified BOOLEAN DEFAULT FALSE
);

CREATE TABLE IF NOT EXISTS kb.track_event (
    event_id VARCHAR(100) PRIMARY KEY,
    track_id VARCHAR(20) REFERENCES kb.track(track_id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    category VARCHAR(30),
    organiser TEXT,
    expected_window TEXT,
    start_month VARCHAR(10),
    min_phase_required VARCHAR(100),
    is_home_campus BOOLEAN DEFAULT FALSE
);

CREATE TABLE IF NOT EXISTS kb.track_question (
    question_id VARCHAR(100) PRIMARY KEY,
    track_id VARCHAR(20) REFERENCES kb.track(track_id) ON DELETE CASCADE,
    phase_id VARCHAR(100),
    kb_skill_id VARCHAR(100) REFERENCES kb.skill(skill_id),
    difficulty_num INT,
    question_type VARCHAR(20),
    stem TEXT NOT NULL,
    options JSONB,
    correct_option_text TEXT,
    explanation TEXT
);

-- =============================================================================
-- Dates: institute calendar events and parsed key dates (scripts/seed_loader.py)
-- =============================================================================
CREATE TABLE IF NOT EXISTS kb.calendar_event (
    id SERIAL PRIMARY KEY,
    session VARCHAR(20) NOT NULL,
    semester_label VARCHAR(50) NOT NULL,
    event_key VARCHAR(100) NOT NULL,
    event TEXT NOT NULL,
    start_date DATE,
    end_date DATE,
    source_url TEXT,
    retrieved_on DATE,
    verified BOOLEAN DEFAULT FALSE
);

CREATE TABLE IF NOT EXISTS kb.key_date (
    key_date_id VARCHAR(120) PRIMARY KEY,
    context_type VARCHAR(30) NOT NULL CHECK (context_type IN ('exam_cycle', 'programme', 'calendar', 'upsc', 'gate')),
    context_id VARCHAR(100) NOT NULL,
    event_type VARCHAR(60) NOT NULL,
    date_start DATE,
    date_end DATE,
    precision VARCHAR(20) NOT NULL CHECK (precision IN ('day', 'window', 'month', 'rolling')),
    certainty VARCHAR(30) NOT NULL CHECK (certainty IN ('official_verified', 'official_unverified', 'aggregator_unverified', 'indicative')),
    label TEXT NOT NULL,
    basis TEXT,
    source_url TEXT,
    original_text TEXT NOT NULL,
    CONSTRAINT chk_key_date_indicative_basis CHECK (certainty <> 'indicative' OR (basis IS NOT NULL AND btrim(basis) <> ''))
);

-- =============================================================================
-- Video-Wise MCQ Tests, Concepts, Mappings & Student Attempts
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
    generated BOOLEAN NOT NULL DEFAULT FALSE,
    generation_model VARCHAR(120),
    generated_at TIMESTAMP WITH TIME ZONE,
    verification_method VARCHAR(80),
    sub_topic VARCHAR(160),
    language_tag VARCHAR(30) DEFAULT 'agnostic',
    question_type VARCHAR(20) NOT NULL DEFAULT 'unknown' CHECK (question_type IN ('conceptual', 'applied', 'unknown')),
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
    relevance_score NUMERIC(4, 3) NOT NULL DEFAULT 1.000 CHECK (relevance_score >= 0.0 AND relevance_score <= 1.0),
    verified_by VARCHAR(80) NOT NULL DEFAULT 'rule_and_llm',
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
    unpublished_reason TEXT,
    step_number INT,
    subtopics JSONB NOT NULL DEFAULT '[]',
    draw_count INT NOT NULL DEFAULT 10,
    test_mode VARCHAR(30) NOT NULL DEFAULT 'step',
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
    conceptual_pct NUMERIC(5, 2),
    applied_pct NUMERIC(5, 2),
    conceptual_n INT NOT NULL DEFAULT 0,
    applied_n INT NOT NULL DEFAULT 0,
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

CREATE TABLE IF NOT EXISTS student.student_tier (
    student_id VARCHAR(100) NOT NULL REFERENCES student.student(student_id) ON DELETE CASCADE,
    track_id VARCHAR(20) NOT NULL DEFAULT 'sde' CHECK (track_id IN ('sde', 'da', 'upsc', 'hs_ee', 'hs_mme')),
    tier VARCHAR(5) NOT NULL DEFAULT 'A' CHECK (tier IN ('A', 'B', 'C')),
    streak_reset_at TIMESTAMP WITH TIME ZONE,
    updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (student_id, track_id)
);

CREATE TABLE IF NOT EXISTS student.student_offer (
    offer_id VARCHAR(100) PRIMARY KEY,
    student_id VARCHAR(100) NOT NULL REFERENCES student.student(student_id) ON DELETE CASCADE,
    track_id VARCHAR(20) NOT NULL DEFAULT 'sde' CHECK (track_id IN ('sde', 'da', 'upsc', 'hs_ee', 'hs_mme')),
    kind VARCHAR(20) NOT NULL CHECK (kind IN ('relearn', 'switch', 'return')),
    step_number INT,
    payload JSONB NOT NULL DEFAULT '{}',
    status VARCHAR(20) NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'accepted', 'declined', 'expired')),
    source_attempt_id VARCHAR(100) REFERENCES student.video_test_attempt(attempt_id) ON DELETE SET NULL,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    resolved_at TIMESTAMP WITH TIME ZONE
);

CREATE INDEX IF NOT EXISTS idx_student_offer_student_status ON student.student_offer (student_id, status);
CREATE INDEX IF NOT EXISTS idx_student_offer_student_track_status ON student.student_offer (student_id, track_id, status);

CREATE TABLE IF NOT EXISTS student.student_revision (
    student_id VARCHAR(100) NOT NULL REFERENCES student.student(student_id) ON DELETE CASCADE,
    track_id VARCHAR(20) NOT NULL DEFAULT 'sde' CHECK (track_id IN ('sde', 'da', 'upsc', 'hs_ee', 'hs_mme')),
    step_number INT NOT NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'done')),
    weak_subtopics JSONB NOT NULL DEFAULT '[]',
    source_offer_id VARCHAR(100) REFERENCES student.student_offer(offer_id) ON DELETE SET NULL,
    updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (student_id, track_id, step_number)
);

CREATE TABLE IF NOT EXISTS student.student_resource_done (
    student_id VARCHAR(100) NOT NULL REFERENCES student.student(student_id) ON DELETE CASCADE,
    resource_id VARCHAR(100) NOT NULL,
    track_id VARCHAR(20) NOT NULL,
    marked_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (student_id, resource_id)
);

CREATE INDEX IF NOT EXISTS idx_student_resource_done_student_track
    ON student.student_resource_done (student_id, track_id);
