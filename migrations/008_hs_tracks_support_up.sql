-- Migration 008 (UP): allow 'hs_ee' and 'hs_mme' in track_id CHECK constraints for adaptive routing tables

ALTER TABLE student.student_tier DROP CONSTRAINT IF EXISTS student_tier_track_id_check;
ALTER TABLE student.student_tier ADD CONSTRAINT student_tier_track_id_check CHECK (track_id IN ('sde', 'da', 'upsc', 'hs_ee', 'hs_mme'));

ALTER TABLE student.student_offer DROP CONSTRAINT IF EXISTS student_offer_track_id_check;
ALTER TABLE student.student_offer ADD CONSTRAINT student_offer_track_id_check CHECK (track_id IN ('sde', 'da', 'upsc', 'hs_ee', 'hs_mme'));

ALTER TABLE student.student_revision DROP CONSTRAINT IF EXISTS student_revision_track_id_check;
ALTER TABLE student.student_revision ADD CONSTRAINT student_revision_track_id_check CHECK (track_id IN ('sde', 'da', 'upsc', 'hs_ee', 'hs_mme'));
