"""Strict multi-level duplicate detection engine adhering to Probit Phase 1 hierarchy."""

import difflib
import logging
import re
from typing import Any, Dict, List, Optional, Tuple

logger = logging.getLogger("probit.ingestion.dedup")

STOPWORDS = {
    "a", "an", "the", "and", "or", "of", "in", "on", "at", "to", "for",
    "with", "by", "from", "about", "into", "through", "during", "effect",
    "effects", "study", "analysis", "evidence", "role", "impact"
}


def normalize_title(title: str) -> str:
    """Normalize paper title: lowercased, punctuation removed, stopwords stripped."""
    if not title:
        return ""
    cleaned = re.sub(r"[^\w\s]", "", title.lower())
    words = [w for w in cleaned.split() if w not in STOPWORDS]
    return " ".join(words)


def extract_first_author_surname(authors: List[str]) -> str:
    """Extract lowercase surname of the first author."""
    if not authors:
        return ""
    first = authors[0].strip()
    parts = first.split()
    return parts[-1].lower() if parts else ""


def generate_stable_id(
    doi: Optional[str],
    openalex_id: Optional[str],
    title: Optional[str] = None,
) -> str:
    """Generate deterministic document ID based on strongest available identifier."""
    if doi:
        clean = re.sub(r"[^a-zA-Z0-9]+", "_", doi.lower().strip()).strip("_")
        return f"doi_{clean}"
    if openalex_id:
        clean = re.sub(r"[^a-zA-Z0-9]+", "_", openalex_id.lower().strip()).strip("_")
        return f"oa_{clean}"
    if title:
        clean = re.sub(r"[^a-zA-Z0-9]+", "_", title.lower().strip()).strip("_")[:40]
        return f"title_{clean}"
    return "record_unknown"


def check_duplicate(
    candidate: Dict[str, Any],
    existing_records: List[Dict[str, Any]],
) -> Optional[Tuple[str, str]]:
    """Evaluate candidate against existing records using the strict 6-step hierarchy:
    
    1. DOI
    2. OpenAlex ID
    3. Semantic Scholar ID
    4. Normalized title
    5. Author and year combination
    6. Abstract and topic similarity
    
    Returns: (duplicate_of_id, reason) or None if novel.
    """
    cand_doi = (candidate.get("doi") or "").lower().strip()
    cand_oa = (candidate.get("openAlexId") or "").strip()
    cand_s2 = (candidate.get("semanticScholarId") or "").strip()
    cand_title_norm = normalize_title(candidate.get("title", ""))
    cand_surname = extract_first_author_surname(candidate.get("authors", []))
    cand_year = candidate.get("publicationYear")
    cand_topics = set(t.lower() for t in candidate.get("topics", []))
    cand_abstract_words = set(re.findall(r"\w+", (candidate.get("abstract") or "").lower()))

    for rec in existing_records:
        rec_id = rec.get("id") or rec.get("documentId") or rec.get("doi") or "existing"

        # 1. Check DOI
        rec_doi = (rec.get("doi") or "").lower().strip()
        if cand_doi and rec_doi and cand_doi == rec_doi:
            return (rec_id, f"1. Exact DOI match ({cand_doi})")

        # 2. Check OpenAlex ID
        rec_oa = (rec.get("openAlexId") or "").strip()
        if cand_oa and rec_oa and cand_oa == rec_oa:
            return (rec_id, f"2. Exact OpenAlex ID match ({cand_oa})")

        # 3. Check Semantic Scholar ID
        rec_s2 = (rec.get("semanticScholarId") or "").strip()
        if cand_s2 and rec_s2 and cand_s2 == rec_s2:
            return (rec_id, f"3. Exact Semantic Scholar ID match ({cand_s2})")

        # 4. Check Normalized title
        rec_title_norm = normalize_title(rec.get("title", ""))
        if cand_title_norm and rec_title_norm:
            title_similarity = difflib.SequenceMatcher(None, cand_title_norm, rec_title_norm).ratio()
            if title_similarity >= 0.88:
                return (rec_id, f"4. High normalized title similarity ({title_similarity:.1%})")

            # 5. Check Author and year combination with partial title overlap
            if title_similarity >= 0.70:
                rec_surname = extract_first_author_surname(rec.get("authors", []))
                rec_year = rec.get("publicationYear")
                author_matches = bool(cand_surname and rec_surname and cand_surname == rec_surname)
                year_matches = bool(cand_year and rec_year and abs(cand_year - rec_year) <= 1)
                if author_matches and year_matches:
                    return (rec_id, f"5. Author ({cand_surname}) and publication year match with similar title")

        # 6. Check Abstract and topic similarity
        if cand_topics:
            rec_topics = set(t.lower() for t in rec.get("topics", []))
            topic_intersection = cand_topics.intersection(rec_topics)
            if len(topic_intersection) >= 3 and len(cand_abstract_words) > 30:
                rec_abstract_words = set(re.findall(r"\w+", (rec.get("abstract") or "").lower()))
                if rec_abstract_words:
                    word_overlap = len(cand_abstract_words.intersection(rec_abstract_words)) / max(len(cand_abstract_words), 1)
                    if word_overlap >= 0.80:
                        return (rec_id, f"6. High abstract and topic overlap ({word_overlap:.1%})")

    return None
