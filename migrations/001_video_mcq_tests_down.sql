-- =============================================================================
-- Migration 001 (DOWN): Rollback Video-Wise MCQ Tests Schema
-- Drops tables in reverse foreign-key dependency order.
-- =============================================================================

DROP TABLE IF EXISTS student.video_test_attempt_answer;
DROP TABLE IF EXISTS student.video_test_attempt;
DROP TABLE IF EXISTS kb.video_test_question;
DROP TABLE IF EXISTS kb.video_test;
DROP TABLE IF EXISTS kb.video_concept_map;
DROP TABLE IF EXISTS kb.mcq_question_concept;
DROP TABLE IF EXISTS kb.mcq_option;
DROP TABLE IF EXISTS kb.mcq_question;
DROP TABLE IF EXISTS kb.concept;
