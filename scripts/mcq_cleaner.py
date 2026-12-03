"""
Cleaning, validation, shuffle-safety, deduplication, and concept classification
utilities for scraped MCQ data.

Pure functions so both scripts/scrape_sde_mcqs.py and unit tests can import and
verify them deterministically without network access.
"""
import hashlib
import html
import re
from typing import Any, Dict, List, Optional, Set, Tuple

# Options that depend on visual ordering and break when shuffled
_POSITIONAL_OPTION_RE = re.compile(
    r"^(?:"
    r"all\s+of\s+the\s+above|"
    r"none\s+of\s+the\s+above|"
    r"all\s+of\s+these|"
    r"none\s+of\s+these|"
    r"both\s+[a-d]\s+and\s+[a-d]|"
    r"either\s+[a-d]\s+or\s+[a-d]|"
    r"neither\s+[a-d]\s+nor\s+[a-d]|"
    r"only\s+[a-d]\s+and\s+[a-d]|"
    r"options?\s+[a-d]\s+and\s+[a-d]|"
    r"[a-d]\s+and\s+[a-d]\s+both"
    r")[\.\s!]*$",
    re.IGNORECASE,
)

# Stems that depend on unembedded external images/diagrams
_IMAGE_DEPENDENT_RE = re.compile(
    r"\b(?:following\s+(?:figure|diagram|image|picture|graph|chart|flowchart|table\s+below)|"
    r"shown\s+in\s+the\s+(?:figure|diagram|image|picture)|"
    r"figure\s+below|diagram\s+below|image\s+above|picture\s+below|"
    r"in\s+the\s+above\s+(?:figure|diagram|image))\b",
    re.IGNORECASE,
)

_OPT_PREFIX_RE = re.compile(r"^\s*(?:\[[ xX]?\]\s*|(?:[A-Da-d1-4])[\)\.\:]\s+)")
_PRE_CODE_RE = re.compile(r"<pre[^>]*>\s*(?:<code[^>]*>)?(.*?)(?:</code>)?\s*</pre>", re.DOTALL | re.IGNORECASE)
_INLINE_CODE_RE = re.compile(r"<code[^>]*>(.*?)</code>", re.DOTALL | re.IGNORECASE)
_HTML_TAG_RE = re.compile(
    r"</?(?:p|div|span|br|hr|ul|ol|li|pre|code|tt|strong|em|b|i|a|h[1-6]|table|tr|td|th|sup|sub|blockquote|img|font)\b[^>]*>",
    re.IGNORECASE,
)
_WORD_RE = re.compile(r"[a-z0-9_+#]+")


def strip_html_preserve_code(text: str) -> str:
    """Unescape HTML entities, preserve <code>/<pre> blocks as Markdown, strip other HTML tags."""
    if not text:
        return ""
    s = html.unescape(html.unescape(str(text)))
    s = s.replace("\r\n", "\n").replace("\r", "\n").replace("\xa0", " ")

    def _pre_repl(m):
        body = html.unescape(m.group(1)).strip("\n")
        return f"\n```\n{body}\n```\n"

    def _code_repl(m):
        body = html.unescape(m.group(1)).strip()
        if "\n" in body:
            return f"\n```\n{body}\n```\n"
        return f"`{body}`"

    s = _PRE_CODE_RE.sub(_pre_repl, s)
    s = _INLINE_CODE_RE.sub(_code_repl, s)
    s = re.sub(r"<br\s*/?>", "\n", s, flags=re.IGNORECASE)
    s = re.sub(r"</p>|</div>|</li>", "\n", s, flags=re.IGNORECASE)
    s = _HTML_TAG_RE.sub("", s)
    # Normalize trailing spaces per line and collapse 3+ blank lines
    lines = [ln.rstrip() for ln in s.split("\n")]
    s = "\n".join(lines)
    s = re.sub(r"\n{3,}", "\n\n", s).strip()
    return s


def normalize_code_blocks(text: str) -> str:
    """Clean up malformed inline/fenced code formatting while preserving indentation inside fences."""
    if not text:
        return ""
    s = strip_html_preserve_code(text)
    # Remove leading 'Question: ' prefix common in dataset dumps
    s = re.sub(r"^\s*Question:\s*", "", s, flags=re.IGNORECASE)
    # Collapse excessive inline whitespace outside fenced blocks
    parts = re.split(r"(```[\s\S]*?```)", s)
    out = []
    for idx, part in enumerate(parts):
        if idx % 2 == 1:
            out.append(part.strip())
        else:
            cleaned = re.sub(r"[ \t]{2,}", " ", part)
            out.append(cleaned)
    return "\n".join(p for p in out if p).strip() if len(parts) > 1 else out[0].strip()


def normalize_option_text(opt: str) -> str:
    """Strip option letters ('A) ', 'A. ', '[x] ') and HTML so options are safe to shuffle."""
    s = strip_html_preserve_code(opt)
    s = _OPT_PREFIX_RE.sub("", s).strip()
    s = re.sub(r"\s+", " ", s).strip()
    return s


def is_shuffle_safe_options(options: List[str]) -> bool:
    """Verify exactly 4 non-empty distinct options without positional references."""
    if len(options) != 4:
        return False
    normed = []
    for o in options:
        if not o or not o.strip():
            return False
        if _POSITIONAL_OPTION_RE.match(o.strip()):
            return False
        key = re.sub(r"\s+", " ", o.strip().lower())
        normed.append(key)
    return len(set(normed)) == 4


def is_self_contained_stem(stem: str) -> bool:
    """Reject empty, garbled, or image-dependent stems."""
    if not stem or len(stem.strip()) < 12:
        return False
    if _IMAGE_DEPENDENT_RE.search(stem):
        return False
    # Reject high ratio of replacement/control chars
    bad_chars = sum(1 for ch in stem if ch == "\ufffd" or (ord(ch) < 32 and ch not in "\n\t"))
    if bad_chars > 0:
        return False
    return True


def stem_tokens(stem: str) -> Set[str]:
    return set(_WORD_RE.findall((stem or "").lower()))


def compute_content_hash(stem: str, options: List[str]) -> str:
    """Order-independent content hash for exact deduplication (even across shuffled options)."""
    s_norm = re.sub(r"\s+", " ", (stem or "").strip().lower())
    opt_norms = sorted(re.sub(r"\s+", " ", o.strip().lower()) for o in options)
    payload = s_norm + "||" + "||".join(opt_norms)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def jaccard_similarity(a: Set[str], b: Set[str]) -> float:
    if not a or not b:
        return 0.0
    inter = len(a & b)
    union = len(a | b)
    return inter / union if union else 0.0


def is_near_duplicate(stem: str, existing_token_sets: List[Set[str]], threshold: float = 0.85) -> bool:
    toks = stem_tokens(stem)
    if len(toks) < 4:
        return False
    for other in existing_token_sets:
        if jaccard_similarity(toks, other) >= threshold:
            return True
    return False


def normalize_difficulty(raw_diff: Any, stem: str = "", explanation: str = "") -> str:
    """Map varied difficulty representations to easy | medium | hard."""
    if isinstance(raw_diff, (int, float)):
        v = float(raw_diff)
        if v <= 1 or v <= 35:
            return "easy"
        if v <= 2 or v <= 70:
            return "medium"
        return "hard"
    d = str(raw_diff or "").strip().lower()
    if d in ("easy", "beginner", "basic", "1", "knowledge"):
        return "easy"
    if d in ("hard", "difficult", "advanced", "3", "reasoning"):
        return "hard"
    if d in ("medium", "intermediate", "moderate", "2"):
        return "medium"
    # Infer heuristically from code length / multi-step / conceptual keywords
    text = f"{stem} {explanation}"
    text_l = text.lower()
    if (
        ("```" in stem and len(stem) > 220)
        or len(stem) > 280
        or "recurrence" in text_l
        or "master theorem" in text_l
        or "amortized" in text_l
        or "np-complete" in text_l
        or "bcnf" in text_l
        or "cap theorem" in text_l
        or "consistent hashing" in text_l
        or "virtual memory" in text_l
        or ("complexity" in text_l and ("o(" in text_l or "theta(" in text_l or "worst" in text_l))
    ):
        return "hard"
    if len(stem) < 130 and "```" not in stem:
        return "easy"
    return "medium"


_CONCEPT_MATCHERS: Dict[str, Tuple[Optional[re.Pattern], List[str]]] = {}


def _get_concept_matcher(c: Dict[str, Any]) -> Tuple[Optional[re.Pattern], List[str]]:
    cid = c["concept_id"]
    cached = _CONCEPT_MATCHERS.get(cid)
    if cached is not None:
        return cached
    alnum_kws: List[str] = []
    sym_kws: List[str] = []
    for kw in c.get("keywords", []):
        kw_l = kw.lower()
        if re.fullmatch(r"[a-z0-9 ]+", kw_l):
            alnum_kws.append(kw_l)
        else:
            sym_kws.append(kw_l)
    # Sort longest-first so multi-word keywords match cleanly
    alnum_kws.sort(key=len, reverse=True)
    pat = re.compile(r"\b(?:" + "|".join(re.escape(k) for k in alnum_kws) + r")\b") if alnum_kws else None
    _CONCEPT_MATCHERS[cid] = (pat, sym_kws)
    return pat, sym_kws


def classify_concepts(
    stem: str,
    explanation: str,
    source_hint: str,
    concepts: List[Dict[str, Any]],
    max_tags: int = 3,
) -> List[str]:
    """
    Match a cleaned MCQ against canonical concepts using keyword/phrase scoring.
    source_hint can carry upstream topic/subdomain metadata (e.g. 'Data Structure and Algorithm | Tree').
    """
    stem_l = (stem or "").lower()
    exp_l = (explanation or "").lower()
    hint_l = (source_hint or "").lower()
    scored: List[Tuple[float, str]] = []

    for c in concepts:
        score = 0.0
        pat, sym_kws = _get_concept_matcher(c)
        if pat is not None:
            if hint_l:
                score += 4.0 * len(set(pat.findall(hint_l)))
            if stem_l:
                score += 3.0 * len(set(pat.findall(stem_l)))
            if exp_l:
                score += 1.5 * len(set(pat.findall(exp_l)))
        for kw_l in sym_kws:
            if kw_l in hint_l:
                score += 4.0
            if kw_l in stem_l:
                score += 3.0
            if kw_l in exp_l:
                score += 1.5
        if score > 0:
            scored.append((score, c["concept_id"]))

    scored.sort(key=lambda x: (-x[0], x[1]))
    return [cid for _, cid in scored[:max_tags]]


def validate_and_normalize_mcq(raw: Dict[str, Any]) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
    """
    Validates a raw scraped question record and normalizes it into the DB-ready shape.
    Expects raw keys:
      stem, options (list[str] len 4), correct_index (0..3), difficulty (optional),
      explanation (optional), explanation_generated (optional bool),
      source_name, source_url, licence, concept_ids (list[str])
    Returns (normalized_dict, None) or (None, rejection_reason).
    """
    stem = normalize_code_blocks(raw.get("stem") or "")
    if not is_self_contained_stem(stem):
        return None, "invalid_or_image_dependent_stem"

    raw_opts = raw.get("options") or []
    if len(raw_opts) != 4:
        return None, "not_4_options"

    correct_idx = raw.get("correct_index")
    if not isinstance(correct_idx, int) or not (0 <= correct_idx <= 3):
        return None, "unverified_or_invalid_correct_index"

    norm_opts = [normalize_option_text(o) for o in raw_opts]
    if not is_shuffle_safe_options(norm_opts):
        return None, "unsafe_or_duplicate_options"

    explanation = normalize_code_blocks(raw.get("explanation") or "")
    if not explanation or len(explanation) < 10:
        return None, "missing_explanation"

    concept_ids = [c for c in dict.fromkeys(raw.get("concept_ids") or []) if c]
    if not concept_ids:
        return None, "no_concept_tag"

    source_name = str(raw.get("source_name") or "").strip()
    source_url = str(raw.get("source_url") or "").strip()
    licence = str(raw.get("licence") or "").strip()
    if not source_name or not source_url or not licence:
        return None, "missing_provenance"

    difficulty = normalize_difficulty(raw.get("difficulty"), stem, explanation)
    chash = compute_content_hash(stem, norm_opts)

    return {
        "domain": raw.get("domain", "sde"),
        "stem": stem,
        "code_snippet": raw.get("code_snippet"),
        "difficulty": difficulty,
        "explanation": explanation,
        "explanation_generated": bool(raw.get("explanation_generated", False)),
        "source_name": source_name,
        "source_url": source_url,
        "licence": licence,
        "content_hash": chash,
        "concept_ids": concept_ids,
        "options": [
            {"option_order": idx + 1, "text": txt, "is_correct": (idx == correct_idx)}
            for idx, txt in enumerate(norm_opts)
        ],
    }, None
