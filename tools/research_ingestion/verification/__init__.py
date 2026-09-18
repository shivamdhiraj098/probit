"""Verification package for Probit research ingestion (Phase 4).

Provides automated multi-source metadata reconciliation, dual-pass AI grounding
verification, and deterministic high-confidence autonomous publishing gates.
"""

from tools.research_ingestion.verification.metadata import (
    MetadataVerificationResult,
    verify_metadata_consistency,
)
from tools.research_ingestion.verification.grounding import (
    GroundingVerificationResult,
    verify_draft_grounding,
)
from tools.research_ingestion.verification.pipeline import (
    VerificationEvaluationResult,
    verify_and_evaluate_draft,
)

__all__ = [
    "MetadataVerificationResult",
    "verify_metadata_consistency",
    "GroundingVerificationResult",
    "verify_draft_grounding",
    "VerificationEvaluationResult",
    "verify_and_evaluate_draft",
]
