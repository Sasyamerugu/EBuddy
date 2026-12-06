-- Migration 006 (DOWN): remove per-student per-resource done state

DROP INDEX IF EXISTS student.idx_student_resource_done_student_track;
DROP TABLE IF EXISTS student.student_resource_done;
