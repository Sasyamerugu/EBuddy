"""
Read-only textbook data for the Learn & practise screen (additive).

1. Syllabus textbooks: the "Text Books" and "Reference Books" columns of the official curriculum tables
   (data/raw/ee/curriculum_semester_table.csv, data/raw/ee/curriculum_syllabus_only.csv,
   data/raw/mme/curriculum_semester_table.csv). Cells that hold only a dash are treated as "no list in the source".
   Any undecodable character (U+FFFD) is shown as a plain quote.
2. Books and book chapters by Institute authors from the Central Library publications list
   (data/raw/library/publications.csv). Journal and conference papers are not included.

Nothing here says whether the library holds a copy: the dataset has no holdings data.
"""
import csv
import os
import re
from functools import lru_cache
from typing import Any, Dict, List, Optional

_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
_CURRICULA = [os.path.join(_ROOT, "data", "raw", "ee", "curriculum_semester_table.csv"),
              os.path.join(_ROOT, "data", "raw", "ee", "curriculum_syllabus_only.csv"),
              os.path.join(_ROOT, "data", "raw", "mme", "curriculum_semester_table.csv")]
_PUBLICATIONS = os.path.join(_ROOT, "data", "raw", "library", "publications.csv")

_HAS_WORDS = re.compile(r"[A-Za-z]{3}")
_ITEM_SPLIT = re.compile(r"(?<![\d.])(?:\d{1,2})\.\s+(?=[A-Z])")
_STOP = {"and", "the", "for", "with", "from", "into", "using", "based", "via", "its", "their", "of", "in", "on", "to", "a",
         "an", "engineering", "systems", "system", "analysis", "design", "applications", "application", "study", "approach",
         "core", "career", "track", "role", "roles", "students", "student", "through", "towards", "studies", "higher", "research"}


def _clean(text: str) -> str:
    t = (text or "").replace("�", '"').replace("\r", " ")
    return re.sub(r"\s+", " ", t).strip(" .;")


def _split_books(cell: str) -> List[str]:
    """'1. A ... 2006.2. B ...' -> ['A ... 2006', 'B ...']; a dash or a cross-reference -> []."""
    if not cell or not _HAS_WORDS.search(cell) or cell.strip().lower().startswith("(see text books"):
        return []
    parts = [_clean(p) for p in _ITEM_SPLIT.split(cell)]
    return [p for p in parts if _HAS_WORDS.search(p)]


@lru_cache(maxsize=1)
def syllabus_books() -> Dict[str, Dict[str, Any]]:
    """course code -> {name, textbooks, references, source}. Codes listed together ('PH1L001 / CY1L001') each get the list."""
    out: Dict[str, Dict[str, Any]] = {}
    for path in _CURRICULA:
        if not os.path.exists(path):
            continue
        branch = "EE" if os.sep + "ee" + os.sep in path else "MME"
        with open(path, encoding="utf-8", errors="replace") as f:
            for r in csv.DictReader(f):
                tb, rb = _split_books(r.get("Text Books", "")), _split_books(r.get("Reference Books", ""))
                for code in re.split(r"\s*/\s*", (r.get("Course Code") or "").strip()):
                    code = code.strip().upper()
                    if not code:
                        continue
                    cur = out.setdefault(code, {"course_code": code, "course_name": _clean(r.get("Course Name", "")),
                                                "textbooks": [], "references": [], "source": set()})
                    for b in tb:
                        if b not in cur["textbooks"]:
                            cur["textbooks"].append(b)
                    for b in rb:
                        if b not in cur["references"]:
                            cur["references"].append(b)
                    cur["source"].add(branch)
    for v in out.values():
        v["source"] = sorted(v["source"])
    return out


def books_for_course(course_code: Optional[str]) -> Dict[str, Any]:
    entry = syllabus_books().get((course_code or "").strip().upper())
    if not entry:
        return {"course_code": course_code, "textbooks": [], "references": []}
    return {"course_code": entry["course_code"], "textbooks": list(entry["textbooks"]), "references": list(entry["references"])}


def _tokens(text: str) -> set:
    return {w for w in re.findall(r"[a-z]{3,}", (text or "").lower()) if w not in _STOP}


@lru_cache(maxsize=1)
def _faculty_books() -> List[Dict[str, Any]]:
    if not os.path.exists(_PUBLICATIONS):
        return []
    out = []
    with open(_PUBLICATIONS, encoding="utf-8", errors="replace") as f:
        for r in csv.DictReader(f):
            kind = (r.get("document_type") or "").strip()
            if kind not in ("Book", "Book Chapter"):
                continue
            out.append({"title": _clean(r.get("title", "")), "authors": _clean(r.get("authors", "")),
                        "book_title": _clean(r.get("source_title", "")) or None, "document_type": kind,
                        "school": _clean(r.get("school", "")), "doi": (r.get("doi") or "").strip() or None,
                        "_tokens": _tokens(f"{r.get('title', '')} {r.get('source_title', '')}")})
    return out


def faculty_books_matching(keywords: List[str], limit: int = 10) -> List[Dict[str, Any]]:
    """Books / chapters whose title shares meaningful words with the goal keywords, best overlap first."""
    want = set()
    for k in keywords:
        want |= _tokens(k)
    scored = []
    for b in _faculty_books():
        hit = sorted(want & b["_tokens"])
        if hit:
            scored.append((len(hit), b, hit))
    scored.sort(key=lambda x: (-x[0], x[1]["title"]))
    return [{**{k: v for k, v in b.items() if k != "_tokens"}, "matched_words": hit} for _, b, hit in scored[:limit]]
