"""Data models and validation schemas for Probit concept drafts (Phase 2)."""

from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field, field_validator


class ConceptSource(BaseModel):
    """Source publication reference."""
    title: str
    authors: List[str] = Field(default_factory=list)
    journal: Optional[str] = None
    publicationYear: Optional[int] = None
    doi: Optional[str] = None
    url: Optional[str] = None


class ConceptDraft(BaseModel):
    """Structured, verified concept draft generated from research_records."""
    title: str = Field(..., description="Short, punchy title explaining the core insight (under 15 words)")
    summary: str = Field(
        ...,
        min_length=150,
        description=(
            "Comprehensive synthesis paragraph (approx 150-220 words) covering 5 key facets: "
            "1) research question, 2) study design and participants when available, "
            "3) main empirical findings, 4) limitations/boundary conditions, and 5) concise interpretation."
        ),
    )
    evidenceSummary: str = Field(..., description="Concise summary of empirical basis, methodology, sample size, or scope (40-60 words)")
    evidenceLevel: Literal["meta_analysis", "systematic_review", "randomized_experiment", "observational", "mixed"] = Field(
        ..., description="Empirical evidence hierarchy level"
    )
    whatResearchFound: List[str] = Field(..., min_length=1, description="Concrete empirical findings grounded in research text")
    howYouMightApplyIt: List[str] = Field(..., min_length=1, description="Conservative, practical professional takeaways")
    limitations: List[str] = Field(..., min_length=1, description="Explicit boundary conditions or methodological caveats")
    sources: List[ConceptSource] = Field(..., min_length=1, description="Original academic sources")
    sourceRecordIds: List[str] = Field(..., min_length=1, description="IDs of source records from research_records")
    confidence: float = Field(..., ge=0.0, le=1.0, description="Confidence score in synthesis fidelity")
    reviewStatus: Literal["ready_for_review", "needs_review", "approved", "rejected", "auto_published"] = Field(
        ..., description="Editorial review flag or publication status"
    )
    professionalApplications: Optional[Dict[str, str]] = Field(
        default_factory=dict,
        description="Optional profession-specific practical applications (e.g. marketing, psychology, medicine, education, product_design, business)",
    )

    # Optional bookkeeping and versioning fields
    id: Optional[str] = None
    documentId: Optional[str] = None
    createdAt: Optional[Any] = None
    updatedAt: Optional[Any] = None
    rawAiOutput: Optional[str] = None
    revision: int = 1
    previousDraftId: Optional[str] = None
    refreshReason: Optional[str] = None
    refreshedAt: Optional[str] = None
    auditHistory: List[Dict[str, Any]] = Field(default_factory=list)
    targetConceptId: Optional[str] = None

    @field_validator("title")
    @classmethod
    def validate_title_length(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("Title cannot be empty")
        return v.strip()

    @field_validator("summary")
    @classmethod
    def validate_summary_word_count(cls, v: str) -> str:
        words = v.strip().split()
        if len(words) < 150 or len(words) > 220:
            raise ValueError(
                f"Summary must be strictly between 150 and 220 words (got {len(words)} words)."
            )
        return v

    @field_validator("reviewStatus")
    @classmethod
    def validate_review_status_rules(cls, v: str, info) -> str:
        # Published or post-review statuses remain intact
        if v in ["approved", "auto_published", "rejected"]:
            return v
        # During initial drafting, if evidenceLevel is observational or mixed or conf < 0.65, enforce needs_review
        data = info.data
        level = data.get("evidenceLevel")
        conf = data.get("confidence", 1.0)
        if (level in ["observational", "mixed"] or conf < 0.65) and v != "needs_review":
            return "needs_review"
        return v

    @field_validator("professionalApplications")
    @classmethod
    def validate_professional_applications(
        cls, v: Optional[Dict[str, str]]
    ) -> Dict[str, str]:
        if not v:
            return {}
        cleaned = {}
        for key, val in v.items():
            k = str(key).strip().lower()
            val_str = str(val).strip()
            if not k:
                continue
            if len(val_str) < 10:
                raise ValueError(
                    f"Professional application for '{k}' must be at least 10 characters long."
                )
            cleaned[k] = val_str
        return cleaned

