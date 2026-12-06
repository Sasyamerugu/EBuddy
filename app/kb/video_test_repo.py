"""
Read-only in-memory repository for video-wise MCQ tests, concepts, questions,
and video <-> concept mappings (loaded once from data/seed/video_tests/).

Respects strict import boundaries: app/kb never imports app/api, app/llm, or app/services.
"""
from __future__ import annotations

import csv
import json
import os
from typing import Any, Dict, List, Optional


BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
DEFAULT_SEED_DIR = os.path.join(BASE_DIR, "data", "seed", "video_tests")
DEFAULT_SDE_CSV = os.path.join(BASE_DIR, "sde", "output", "curriculum", "02_phase_learning_content.csv")
DEFAULT_DA_CSV = os.path.join(BASE_DIR, "da", "output", "curriculum", "02_phase_learning_content.csv")
DEFAULT_UPSC_CSV = os.path.join(BASE_DIR, "upsc", "output", "curriculum", "02_phase_learning_content.csv")
DEFAULT_HS_EE_CSV = os.path.join(BASE_DIR, "hs_ee", "output", "curriculum", "02_phase_learning_content.csv")
DEFAULT_HS_MME_CSV = os.path.join(BASE_DIR, "hs_mme", "output", "curriculum", "02_phase_learning_content.csv")


def _read_json(path: str) -> Any:
    if not os.path.exists(path):
        return []
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


class VideoTestRepository:
    """In-memory indexed store for per-video MCQ tests and metadata."""

    def __init__(
        self,
        seed_dir: str = DEFAULT_SEED_DIR,
        sde_csv: str = DEFAULT_SDE_CSV,
        da_csv: str = DEFAULT_DA_CSV,
        upsc_csv: str = DEFAULT_UPSC_CSV,
        hs_ee_csv: str = DEFAULT_HS_EE_CSV,
        hs_mme_csv: str = DEFAULT_HS_MME_CSV,
    ) -> None:
        self.seed_dir = seed_dir
        self.sde_csv = sde_csv
        self.da_csv = da_csv
        self.upsc_csv = upsc_csv
        self.hs_ee_csv = hs_ee_csv
        self.hs_mme_csv = hs_mme_csv
        self.concepts_by_id: Dict[str, Dict[str, Any]] = {}
        self.questions_by_id: Dict[str, Dict[str, Any]] = {}
        self.options_by_id: Dict[str, Dict[str, Any]] = {}
        self.correct_option_by_question: Dict[str, str] = {}
        self.tests_by_video: Dict[str, Dict[str, Any]] = {}
        self.tests_by_id: Dict[str, Dict[str, Any]] = {}
        self.mappings_by_video: Dict[str, List[Dict[str, Any]]] = {}
        self.videos_by_id: Dict[str, Dict[str, Any]] = {}
        self.videos_by_phase: Dict[str, List[Dict[str, Any]]] = {}
        self.reload()

    def reload(self) -> None:
        concepts = _read_json(os.path.join(self.seed_dir, "concepts.json"))
        questions = _read_json(os.path.join(self.seed_dir, "questions.json"))
        mappings = _read_json(os.path.join(self.seed_dir, "video_concept_map.json"))
        tests = _read_json(os.path.join(self.seed_dir, "video_tests.json"))

        self.concepts_by_id = {c["concept_id"]: c for c in concepts if isinstance(c, dict) and c.get("concept_id")}

        self.questions_by_id = {}
        self.options_by_id = {}
        self.correct_option_by_question = {}
        for q in questions:
            if not isinstance(q, dict) or not q.get("question_id"):
                continue
            qid = q["question_id"]
            self.questions_by_id[qid] = q
            for opt in q.get("options", []):
                oid = opt.get("option_id")
                if not oid:
                    continue
                self.options_by_id[oid] = {**opt, "question_id": qid}
                if opt.get("is_correct"):
                    self.correct_option_by_question[qid] = oid

        self.mappings_by_video = {}
        for m in mappings:
            if not isinstance(m, dict) or not m.get("video_id"):
                continue
            self.mappings_by_video.setdefault(m["video_id"], []).append(m)
        for vid_maps in self.mappings_by_video.values():
            vid_maps.sort(key=lambda x: (-float(x.get("confidence", 0.0)), x.get("concept_id", "")))

        self.tests_by_video = {}
        self.tests_by_id = {}
        self.tests_by_step: Dict[Tuple[str, int], Dict[str, Any]] = {}
        for t in tests:
            if not isinstance(t, dict) or not t.get("test_id") or not t.get("video_id"):
                continue
            self.tests_by_id[t["test_id"]] = t
            if t.get("step_number") is not None:
                dom = (t.get("domain") or "sde").strip().lower()
                self.tests_by_step[(dom, int(t["step_number"]))] = t
            pvids = t.get("playlist_video_ids") or [t["video_id"]]
            for pvid in pvids:
                self.tests_by_video[pvid] = t

        self.videos_by_id = {}
        self.videos_by_phase = {}
        self._load_track_videos(self.sde_csv, "SDE", "sde")
        self._load_track_videos(self.da_csv, "DA", "da")
        self._load_track_videos(self.upsc_csv, "UPSC", "upsc")
        self._load_track_videos(self.hs_ee_csv, "HS_EE", "hs_ee")
        self._load_track_videos(self.hs_mme_csv, "HS_MME", "hs_mme")

    def _load_track_videos(self, csv_path: str, prefix: str, domain: str) -> None:
        if not csv_path or not os.path.exists(csv_path):
            return
        with open(csv_path, "r", encoding="utf-8-sig", newline="") as f:
            for row in csv.DictReader(f):
                url = (row.get("url") or "").strip()
                if not url:
                    continue
                step = int(float(row["step_number"]))
                tier = (row.get("tier") or "A").strip()
                vid = f"{prefix}-R{step:02d}{tier}"
                phase_id = (row.get("phase_id") or "").strip()
                meta = {
                    "video_id": vid,
                    "domain": domain,
                    "step_number": step,
                    "phase_id": phase_id,
                    "topic_skill": (row.get("topic_skill") or "").strip(),
                    "what_to_learn": (row.get("what_to_learn") or "").strip(),
                    "tier": tier,
                    "tier_meaning": (row.get("tier_meaning") or "").strip(),
                    "resource_title": (row.get("resource_title") or "").strip(),
                    "creator": (row.get("creator") or "").strip(),
                    "url": url,
                    "link_type": (row.get("link_type") or "").strip(),
                }
                self.videos_by_id[vid] = meta
                self.videos_by_phase.setdefault(phase_id, []).append(meta)

    def get_video(self, video_id: str) -> Optional[Dict[str, Any]]:
        return self.videos_by_id.get(video_id)

    def get_test_by_video(self, video_id: str) -> Optional[Dict[str, Any]]:
        return self.tests_by_video.get(video_id)

    def get_test_by_step(self, step_number: int, domain: str = "sde") -> Optional[Dict[str, Any]]:
        return self.tests_by_step.get(((domain or "sde").strip().lower(), int(step_number)))

    def get_test_by_id(self, test_id: str) -> Optional[Dict[str, Any]]:
        return self.tests_by_id.get(test_id)

    def get_mappings(self, video_id: str) -> List[Dict[str, Any]]:
        return list(self.mappings_by_video.get(video_id, []))

    def get_concept(self, concept_id: str) -> Optional[Dict[str, Any]]:
        return self.concepts_by_id.get(concept_id)

    def get_question(self, question_id: str) -> Optional[Dict[str, Any]]:
        return self.questions_by_id.get(question_id)

    @staticmethod
    def resolve_subtopic(q: Optional[Dict[str, Any]], valid_subtopics: Optional[List[str]] = None) -> str:
        """Resolve a question's sub-topic for the target test (supporting multi-track reused items)."""
        if not q:
            return "General"
        st = q.get("sub_topic") or ""
        if valid_subtopics:
            if st in valid_subtopics:
                return st
            by_c = q.get("sub_topics_by_concept") or {}
            for cand in by_c.values():
                if cand in valid_subtopics:
                    return cand
        return st or "General"

    def get_questions_for_test(self, test_id: str) -> List[Dict[str, Any]]:
        test = self.tests_by_id.get(test_id)
        if not test:
            return []
        return [self.questions_by_id[qid] for qid in test.get("question_ids", []) if qid in self.questions_by_id]

    def list_tests(
        self,
        domain: Optional[str] = "sde",
        phase_id: Optional[str] = None,
        published_only: bool = True,
    ) -> List[Dict[str, Any]]:
        out: List[Dict[str, Any]] = []
        for t in self.tests_by_id.values():
            if published_only and not t.get("is_published", True):
                continue
            if domain and t.get("domain") != domain:
                continue
            pvids = t.get("playlist_video_ids") or [t["video_id"]]
            for pvid in pvids:
                vid_meta = self.videos_by_id.get(pvid, {})
                if phase_id and vid_meta.get("phase_id") != phase_id:
                    continue
                out.append({**t, "video_id": pvid, "anchor_video_id": t["video_id"]})
        out.sort(key=lambda t: t["video_id"])
        return out


video_test_repo = VideoTestRepository()
