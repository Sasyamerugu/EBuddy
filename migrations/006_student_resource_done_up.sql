-- Migration 006 (UP): per-student per-resource done state for plan pull-forward

CREATE TABLE IF NOT EXISTS student.student_resource_done (
    student_id VARCHAR(100) NOT NULL REFERENCES student.student(student_id) ON DELETE CASCADE,
    resource_id VARCHAR(100) NOT NULL,
    track_id VARCHAR(20) NOT NULL,
    marked_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (student_id, resource_id)
);

CREATE INDEX IF NOT EXISTS idx_student_resource_done_student_track
    ON student.student_resource_done (student_id, track_id);
