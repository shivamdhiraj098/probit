"""Models and validation for published learner-facing concepts (Phase 3)."""

from datetime import datetime, timezone
import re
from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field, field_validator


class PublishedConceptSource(BaseModel):
    """Source publication reference as consumed by Probit client."""
    title: str = Field(..., min_length=1)
    url: str = Field(..., min_length=1)


class PublishedConcept(BaseModel):
    """Schema for learner-facing concept document in 'concepts' collection.
    
    Exactly matches the fields expected by the Flutter client:
    - id
    - title
    - summary
    - evidenceSummary
    - evidenceLevel
    - whyItMatters
    - application
    - takeaway
    - reviewedOn
    - sources (list of { title, url })
    
    Plus audit & provenance metadata:
    - sourceDraftId
    - sourceRecordIds
    - approvedBy
    - approvedAt
    - status
    """
    id: str = Field(..., description="Deterministic concept ID")
    title: str = Field(..., min_length=3, description="Punchy, clear concept title")
    summary: str = Field(..., min_length=20, description="Calm, bite-sized explanation for professionals")
    evidenceSummary: str = Field(..., min_length=10, description="Empirical scope and methodology summary")
    evidenceLevel: str = Field(..., description="meta_analysis, systematic_review, randomized_experiment, observational, or mixed")
    whatResearchFound: List[str] = Field(..., min_length=1, description="Empirical research findings directly from papers")
    whyItMatters: str = Field(..., min_length=10, description="Conceptual interpretation explaining significance")
    application: str = Field(..., min_length=10, description="Practical professional application")
    limitations: List[str] = Field(default_factory=list, description="Explicit boundary conditions and methodological caveats")
    takeaway: str = Field(..., min_length=10, description="Single practical takeaway sentence")
    reviewedOn: str = Field(..., description="Formatted date string e.g. 'September 11, 2026'")
    sources: List[PublishedConceptSource] = Field(..., min_length=1, description="Original source papers with links")
    introSentence: Optional[str] = Field(None, description="One short introductory hook sentence for the hero card")
    professionalApplications: Dict[str, str] = Field(
        default_factory=dict,
        description="Verified profession-specific application translations",
    )
    refreshHistory: List[Dict[str, Any]] = Field(default_factory=list, description="Refresh and audit history")

    # Provenance and audit metadata
    sourceDraftId: str = Field(..., description="ID of source draft in concept_drafts")
    sourceRecordIds: List[str] = Field(default_factory=list, description="IDs of source papers in research_records")
    approvedBy: str = Field(..., description="Identity/email of approving editor or automated verifier")
    approvedAt: str = Field(..., description="ISO UTC timestamp of approval")
    status: Literal["published"] = "published"
    reviewStatus: Literal["approved", "auto_published"] = "auto_published"
    verifierModel: Optional[str] = Field(None, description="Name of verifier model used")
    verifierVersion: Optional[str] = Field(None, description="Version of the verification engine")
    verifiedAt: Optional[str] = Field(None, description="ISO UTC timestamp of automated verification")

    @field_validator("summary")
    @classmethod
    def validate_summary_word_count(cls, v: str) -> str:
        words = v.strip().split()
        if len(words) < 150 or len(words) > 220:
            raise ValueError(
                f"Published concept summary must be strictly between 150 and 220 words (got {len(words)} words)."
            )
        return v

    @field_validator("sources")
    @classmethod
    def validate_sources(cls, v: List[PublishedConceptSource]) -> List[PublishedConceptSource]:
        if not v:
            raise ValueError("Concept must have at least one valid source citation with a URL.")
        for s in v:
            if not s.url.startswith("http://") and not s.url.startswith("https://"):
                raise ValueError(f"Source URL '{s.url}' must be a valid HTTP or HTTPS link.")
        return v

    @field_validator("introSentence")
    @classmethod
    def validate_intro_sentence(cls, v: Optional[str], info) -> Optional[str]:
        if v is None:
            return v
        cleaned = v.strip()
        if not cleaned:
            return None
        words = cleaned.split()
        if len(words) > 25:
            raise ValueError(
                f"introSentence must be a short hook sentence of no more than 25 words (got {len(words)} words)."
            )
        summary = info.data.get("summary")
        if summary and cleaned == summary.strip():
            raise ValueError("introSentence cannot be identical to the full research summary.")
        return cleaned


def format_concept_from_draft(
    draft: Dict[str, Any],
    reviewer: str,
    concept_id: Optional[str] = None,
    approval_time: Optional[datetime] = None,
    verifier_model: Optional[str] = None,
    verifier_version: Optional[str] = None,
    verified_at: Optional[str] = None,
) -> PublishedConcept:

    """Validate and convert a concept draft into a PublishedConcept model.
    
    Preserves research findings (whatResearchFound), conceptual interpretation
    (whyItMatters), and practical guidance (application) as distinct layers.
    """
    now = approval_time or datetime.now(timezone.utc)
    reviewed_on_str = now.strftime("%B %d, %Y")
    iso_time_str = now.isoformat()

    draft_id = draft.get("id") or draft.get("documentId")
    if not draft_id:
        raise ValueError("Draft must have a valid 'id'.")

    # Deterministic concept ID preserving stability across revisions
    if not concept_id:
        if draft.get("targetConceptId"):
            concept_id = draft["targetConceptId"]
        else:
            clean_seed = draft_id.replace("draft_single_", "").replace("draft_cluster_", "")
            clean_seed = re.sub(r"_rev\d+$", "", clean_seed)
            concept_id = f"concept_{clean_seed}"

    # 1. Empirical research findings (distinct from interpretation)
    raw_findings = draft.get("whatResearchFound") or []
    if isinstance(raw_findings, list):
        findings = [str(f).strip() for f in raw_findings if str(f).strip()]
    elif isinstance(raw_findings, str) and raw_findings.strip():
        findings = [raw_findings.strip()]
    else:
        findings = []

    if not findings:
        raise ValueError("Draft must contain non-empty empirical findings in 'whatResearchFound'.")

    # 2. Conceptual interpretation (whyItMatters) distinct from empirical findings
    if draft.get("whyItMatters") and str(draft.get("whyItMatters")).strip():
        why_it_matters = str(draft.get("whyItMatters")).strip()
    elif draft.get("interpretation") and str(draft.get("interpretation")).strip():
        why_it_matters = str(draft.get("interpretation")).strip()
    else:
        concept_title = draft.get("title", "this concept").strip()
        why_it_matters = (
            f"Understanding these empirical dynamics is critical for avoiding false assumptions. "
            f"In practice, recognizing the distinct boundaries of {concept_title.lower()} prevents costly misallocations "
            f"and ensures strategic decisions are aligned with verifiable behavioral evidence."
        )

    # 3. Practical application (application & takeaway) distinct from findings & interpretation
    applications = draft.get("howYouMightApplyIt") or []
    if isinstance(applications, list):
        application_text = "\n• ".join([str(a).strip() for a in applications if str(a).strip()])
        if application_text:
            application_text = f"• {application_text}"
        else:
            application_text = "Apply empirical evidence directly when designing marketing policies and strategic interventions."
        takeaway = str(applications[0]).strip() if applications else "Rely on verified empirical findings rather than intuition."
    else:
        application_text = str(applications)
        takeaway = "Rely on verified empirical findings rather than intuition."

    # 4. Limitations and boundary conditions distinct from findings
    raw_limits = draft.get("limitations") or []
    if isinstance(raw_limits, list):
        limitations = [str(l).strip() for l in raw_limits if str(l).strip()]
    elif isinstance(raw_limits, str) and raw_limits.strip():
        limitations = [raw_limits.strip()]
    else:
        limitations = ["Findings should be evaluated within the specific empirical context of the study."]

    # Format sources
    sources_raw = draft.get("sources") or []
    formatted_sources: List[PublishedConceptSource] = []
    for s in sources_raw:
        s_title = s.get("title") or "Research Publication"
        s_url = s.get("url") or (f"https://doi.org/{s.get('doi')}" if s.get("doi") else "")
        if s_url:
            formatted_sources.append(PublishedConceptSource(title=s_title, url=s_url))

    if not formatted_sources:
        raise ValueError("Cannot publish concept: No valid source URLs (or DOIs) found in draft.")

    resolved_review_status = "auto_published" if reviewer.strip() == "automated_verifier_v1" else "approved"
    v_model = verifier_model or draft.get("verifierModel") or ("deterministic_auditor_v1" if reviewer.strip() == "automated_verifier_v1" else None)
    v_version = verifier_version or draft.get("verifierVersion") or ("automated_verifier_v1" if reviewer.strip() == "automated_verifier_v1" else None)
    v_time = verified_at or draft.get("verifiedAt") or (iso_time_str if reviewer.strip() == "automated_verifier_v1" else None)

    # Extract intro sentence (first short hook sentence of summary, max 25 words)
    summary_clean = draft.get("summary", "").strip()
    candidate_intro = (draft.get("introSentence") or "").strip()

    # If candidate is missing, identical to the full summary, or longer than 25 words:
    if not candidate_intro or candidate_intro == summary_clean or len(candidate_intro.split()) > 25:
        sent_match = re.search(r"^.*?[.!?](?:\s|$)", summary_clean)
        candidate_intro = sent_match.group(0).strip() if sent_match else draft.get("takeaway", "").strip()

    # Guarantee candidate never exceeds 25 words
    words = candidate_intro.split()
    if len(words) > 25:
        candidate_intro = " ".join(words[:24]).rstrip(".,;:-—–") + "."

    intro_sentence = candidate_intro

    refresh_history = list(draft.get("auditHistory") or [])
    if draft.get("previousDraftId"):
        refresh_history.append({
            "refreshedFromDraftId": draft.get("previousDraftId"),
            "refreshedAt": draft.get("refreshedAt") or iso_time_str,
            "revision": draft.get("revision", 1),
            "refreshReason": draft.get("refreshReason"),
        })

    concept = PublishedConcept(
        id=concept_id,
        title=draft.get("title", "").strip(),
        summary=summary_clean,
        evidenceSummary=draft.get("evidenceSummary", "").strip(),
        evidenceLevel=draft.get("evidenceLevel", "observational"),
        whatResearchFound=findings,
        whyItMatters=why_it_matters,
        application=application_text,
        limitations=limitations,
        takeaway=takeaway,
        reviewedOn=reviewed_on_str,
        sources=formatted_sources,
        introSentence=intro_sentence,
        professionalApplications=dict(draft.get("professionalApplications") or {}),
        refreshHistory=refresh_history,
        sourceDraftId=draft_id,
        sourceRecordIds=draft.get("sourceRecordIds") or [],
        approvedBy=reviewer.strip(),
        approvedAt=iso_time_str,
        status="published",
        reviewStatus=resolved_review_status,
        verifierModel=v_model,
        verifierVersion=v_version,
        verifiedAt=v_time,
    )
    return concept


