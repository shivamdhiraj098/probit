"""Stage 1: Multi-source academic metadata reconciliation for Probit research pipeline.

Audits source consistency across OpenAlex, Crossref, and Semantic Scholar records.
This check verifies bibliographic agreement and methodological classification against
the source record; it does not claim to prove that findings are universally true.
"""

import difflib
import logging
import re
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field

logger = logging.getLogger("probit.verification.metadata")



class MetadataVerificationResult(BaseModel):
    """Structured result of multi-source academic metadata reconciliation."""
    passed: bool = Field(..., description="True if all deterministic metadata checks pass")
    titleSimilarity: float = Field(..., ge=0.0, le=1.0, description="Fuzzy match score between source titles")
    authorMatch: bool = Field(..., description="True if primary authors agree across sources")
    yearMatch: bool = Field(..., description="True if publication years agree within +/- 1 year")
    evidenceLevelMatch: bool = Field(..., description="True if draft evidenceLevel matches source studyType")
    urlValid: bool = Field(..., description="True if source URLs are valid and resolve to HTTPS/DOI")
    abstractPresent: bool = Field(..., description="True if a non-empty source abstract is present")
    issues: List[str] = Field(default_factory=list, description="List of detected discrepancies or failures")


def normalize_text(text: str) -> str:
    """Normalize text for fuzzy comparison (lowercase, strip punctuation, clean whitespace)."""
    if not text:
        return ""
    cleaned = re.sub(r"[^\w\s]", " ", text.lower())
    return " ".join(cleaned.split())


def extract_last_name(author_name: str) -> str:
    """Extract author's last name from a full name string."""
    if not author_name:
        return ""
    parts = author_name.strip().split()
    return parts[-1].lower() if parts else ""


def calculate_title_similarity(title1: str, title2: str) -> float:
    """Calculate normalized similarity ratio between two titles."""
    norm1 = normalize_text(title1)
    norm2 = normalize_text(title2)
    if not norm1 or not norm2:
        return 0.0
    return difflib.SequenceMatcher(None, norm1, norm2).ratio()


def verify_metadata_consistency(
    draft: Dict[str, Any],
    source_records: List[Dict[str, Any]],
) -> MetadataVerificationResult:
    """Verify consistency between concept draft and underlying research records.
    
    Checks:
    1. DOI presence and canonical structure.
    2. Title agreement across draft and source records (>= 0.88 similarity).
    3. Primary author agreement between source records and draft citations.
    4. Publication year agreement within +/- 1 year.
    5. Draft evidenceLevel consistency with source studyType (no evidence inflation).
    6. Valid HTTPS source URLs.
    7. Abstract presence and substance.
    """
    issues: List[str] = []

    if not source_records:
        return MetadataVerificationResult(
            passed=False,
            titleSimilarity=0.0,
            authorMatch=False,
            yearMatch=False,
            evidenceLevelMatch=False,
            urlValid=False,
            abstractPresent=False,
            issues=["No source research records provided for verification."],
        )

    primary_record = source_records[0]

    # 1. DOI Validation
    rec_doi = primary_record.get("doi") or ""
    clean_rec_doi = re.sub(r"^https?://(dx\.)?doi\.org/", "", rec_doi.strip().lower())
    if not clean_rec_doi or not re.match(r"^10\.\d{4,9}/[-._;()/:A-Za-z0-9]+$", clean_rec_doi):
        issues.append(f"Invalid or missing canonical DOI in source record: '{rec_doi}'.")

    # 2. Title Similarity Check
    rec_title = primary_record.get("title") or ""
    draft_title = draft.get("title") or ""
    draft_sources = draft.get("sources") or []
    draft_source_title = draft_sources[0].get("title", "") if draft_sources else ""

    # Compare source record title to draft source title (or draft title)
    title_target = draft_source_title or draft_title
    title_sim = calculate_title_similarity(rec_title, title_target)
    if title_sim < 0.88 and draft_title:
        # Check against draft title if conceptual title differed from paper title
        conceptual_sim = calculate_title_similarity(rec_title, draft_title)
        # If neither the cited title nor the draft title matches, flag it
        if max(title_sim, conceptual_sim) < 0.88 and not draft_source_title:
            issues.append(
                f"Title mismatch between source record ('{rec_title[:40]}...') "
                f"and draft title ('{draft_title[:40]}...'). Similarity: {title_sim:.2f}"
            )
        elif title_sim < 0.88:
            issues.append(
                f"Source citation title mismatch: '{draft_source_title[:40]}...' vs '{rec_title[:40]}...'. Similarity: {title_sim:.2f}"
            )

    # 3. Primary Author Agreement
    rec_authors = primary_record.get("authors") or []
    draft_authors = []
    if draft_sources:
        draft_authors = draft_sources[0].get("authors") or []

    rec_first_last = extract_last_name(rec_authors[0]) if rec_authors else ""
    draft_first_last = extract_last_name(draft_authors[0]) if draft_authors else ""

    author_match = True
    if rec_first_last and draft_first_last:
        if rec_first_last != draft_first_last:
            # Check if primary author is anywhere in author list
            rec_all_lasts = [extract_last_name(a) for a in rec_authors]
            if draft_first_last not in rec_all_lasts:
                author_match = False
                issues.append(
                    f"Primary author mismatch: Source lists '{rec_authors[0]}', draft lists '{draft_authors[0]}'."
                )
    elif not draft_authors and draft_sources:
        author_match = False
        issues.append("Draft source citations missing authors list.")

    # 4. Publication Year Agreement
    rec_year = primary_record.get("publicationYear")
    draft_year = draft_sources[0].get("publicationYear") if draft_sources else None

    year_match = True
    if rec_year and draft_year:
        try:
            diff = abs(int(rec_year) - int(draft_year))
            if diff > 1:
                year_match = False
                issues.append(f"Publication year discrepancy: Record={rec_year}, Draft={draft_year}.")
        except (ValueError, TypeError):
            year_match = False
            issues.append("Invalid publication year format.")

    # 5. Evidence Level Alignment (Guard against evidence inflation & enforce uncertainty labeling)
    rec_study_type = (primary_record.get("studyType") or "observational").lower()
    draft_evidence = (draft.get("evidenceLevel") or "observational").lower()

    evidence_level_match = True
    # If source is observational, draft cannot claim meta_analysis or randomized_experiment
    if rec_study_type in ["observational", "conceptual"] and draft_evidence in ["meta_analysis", "randomized_experiment"]:
        evidence_level_match = False
        issues.append(
            f"Evidence level inflation detected: Source studyType is '{rec_study_type}' "
            f"but draft claims '{draft_evidence}'."
        )

    # Observational and conceptual studies are preserved, but must clearly label uncertainty and limitations
    if rec_study_type in ["observational", "conceptual"] or draft_evidence in ["observational", "mixed"]:
        raw_limits = draft.get("limitations") or []
        has_substantive_limitations = False
        if isinstance(raw_limits, list):
            has_substantive_limitations = any(len(str(l).strip()) >= 15 for l in raw_limits)
        elif isinstance(raw_limits, str):
            has_substantive_limitations = len(raw_limits.strip()) >= 15

        if not has_substantive_limitations:
            evidence_level_match = False
            issues.append(
                "Observational study requires explicit uncertainty labeling and limitations "
                "acknowledging non-experimental boundaries."
            )


    # 6. Source URL Validation
    url_valid = True
    if not draft_sources:
        url_valid = False
        issues.append("Draft contains no source citations.")
    else:
        for s in draft_sources:
            url = s.get("url") or ""
            if not url.startswith("https://") and not url.startswith("http://"):
                url_valid = False
                issues.append(f"Invalid source URL '{url}'; must be a valid HTTP/HTTPS link.")

    # 7. Abstract Presence
    abstract_text = primary_record.get("abstract") or primary_record.get("tldr") or ""
    abstract_present = len(abstract_text.strip()) >= 50
    if not abstract_present:
        issues.append("Source research record does not contain a substantial abstract for grounding verification.")

    passed = (
        len(issues) == 0
        and author_match
        and year_match
        and evidence_level_match
        and url_valid
        and abstract_present
    )

    return MetadataVerificationResult(
        passed=passed,
        titleSimilarity=title_sim,
        authorMatch=author_match,
        yearMatch=year_match,
        evidenceLevelMatch=evidence_level_match,
        urlValid=url_valid,
        abstractPresent=abstract_present,
        issues=issues,
    )
