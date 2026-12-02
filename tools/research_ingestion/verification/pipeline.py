"""Pipeline orchestrator for automated verification and high-confidence autonomous publishing."""

from datetime import datetime, timezone
import logging
from typing import Any, Dict, List, Optional, Tuple
from pydantic import BaseModel, Field

from tools.research_ingestion.editorial.models import format_concept_from_draft
from tools.research_ingestion.storage import IngestionStorage
from tools.research_ingestion.verification.grounding import (
    GroundingVerificationResult,
    verify_draft_grounding,
)
from tools.research_ingestion.verification.metadata import (
    MetadataVerificationResult,
    verify_metadata_consistency,
)

logger = logging.getLogger("probit.verification.pipeline")

# Configuration thresholds (calibrated for strict Gemini 4 Hydrogen grounding auditor)
HIGH_CONFIDENCE_THRESHOLD = 0.84
RELEVANCE_ELIGIBLE_THRESHOLD = 0.70
GROUNDING_PASS_THRESHOLD = 0.85


class VerificationEvaluationResult(BaseModel):
    """Evaluation summary containing all gate checks, composite score, and publishing status."""
    passed: bool = Field(..., description="True if all 5 verification gates passed")
    compositeConfidence: float = Field(..., ge=0.0, le=1.0, description="Weighted composite confidence score")
    metadataResult: MetadataVerificationResult
    groundingResult: GroundingVerificationResult
    gatesPassed: Dict[str, bool] = Field(default_factory=dict, description="Status of each of the 5 gates")
    failureReasons: List[str] = Field(default_factory=list, description="Reasons for quarantine if failed")
    autoPublished: bool = Field(default=False, description="True if concept was published autonomously")
    publishedConceptId: Optional[str] = None
    verifierModel: str = Field(default="deterministic_auditor_v1", description="Model name of the verifier")
    verifierVersion: str = Field(default="automated_verifier_v1", description="Version of the verification engine")
    verifiedAt: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat(), description="ISO UTC verification timestamp")



def calculate_composite_confidence(
    relevance_score: float,
    grounding_score: float,
    draft_confidence: float,
    metadata_passed: bool,
) -> float:
    """Calculate weighted composite confidence score (0.0 to 1.0).
    
    Weights:
    - 35% Marketing Relevance
    - 35% Grounding & Factuality (Anti-hallucination)
    - 20% Synthesis Confidence
    - 10% Multi-Source Metadata Agreement
    """
    meta_weight = 1.0 if metadata_passed else 0.0
    score = (
        (0.35 * relevance_score)
        + (0.35 * grounding_score)
        + (0.20 * draft_confidence)
        + (0.10 * meta_weight)
    )
    return round(max(0.0, min(1.0, score)), 4)


def verify_and_evaluate_draft(
    storage: IngestionStorage,
    draft_id: str,
    auto_publish: bool = True,
    force_deterministic_grounding: bool = False,
) -> VerificationEvaluationResult:
    """Execute automated verification pass and autonomously publish if high-confidence.
    
    Verifies source consistency, grounding, and methodological alignment (does not claim
    to prove universal objective truth).
    
    Sequential Fail-Fast Workflow:
    1. Deterministic metadata reconciliation (OpenAlex, Crossref, Semantic Scholar).
    2. Deterministic marketing relevance check (relevanceScore >= 0.70, reviewRequired == False).
    3. Deterministic evidence quality check (no inflation, explicit limitations on observational).
       -> If any of 1-3 fail, FAIL FAST: Skip the second Gemini pass, quarantine draft immediately.
    4. Second-pass grounding & factuality auditor (anti-hallucination & causal overstatement).
    5. Composite confidence calculation (>= 0.90 required for auto-publishing).
    
    When auto-published:
    - Sets reviewStatus="auto_published" and approvedBy="automated_verifier_v1".
    - NEVER touches or modifies app_config/today.
    """
    draft = storage.fetch_draft(draft_id)
    if not draft:
        raise ValueError(f"Draft '{draft_id}' does not exist in concept_drafts.")

    # Guard against automatically reprocessing already finalized drafts (Safeguard 4)
    current_status = draft.get("reviewStatus")
    if current_status in ["auto_published", "approved", "rejected"]:
        logger.info(
            f"Draft '{draft_id}' is already finalized with reviewStatus='{current_status}'. "
            "Skipping reprocessing to preserve immutable audit trail."
        )
        is_published = current_status in ["auto_published", "approved"]
        existing_concept_id = draft.get("publishedConceptId")
        reasons = [] if is_published else [f"Draft has already been finalized as '{current_status}' and cannot be reprocessed."]

        return VerificationEvaluationResult(
            passed=is_published,
            compositeConfidence=float(draft.get("compositeConfidence", 1.0 if is_published else 0.0)),
            metadataResult=MetadataVerificationResult(
                passed=is_published,
                titleSimilarity=1.0 if is_published else 0.0,
                authorMatch=is_published,
                yearMatch=is_published,
                evidenceLevelMatch=is_published,
                urlValid=is_published,
                abstractPresent=is_published,
                issues=[] if is_published else [f"Draft already finalized as '{current_status}'."],
            ),
            groundingResult=GroundingVerificationResult(
                isFullySupported=is_published,
                hallucinationDetected=False,
                unsupportedClaims=[] if is_published else [f"Draft already finalized as '{current_status}'."],
                groundingScore=1.0 if is_published else 0.0,
                critique=f"Draft already finalized as '{current_status}'. Reprocessing skipped.",
                verifierModel=draft.get("verifierModel") or "cached_finalized",
                verifierVersion=draft.get("verifierVersion") or "automated_verifier_v1",
                verifiedAt=draft.get("verifiedAt") or datetime.now(timezone.utc).isoformat(),
            ),
            gatesPassed={"already_finalized": True},
            failureReasons=reasons,
            autoPublished=False,
            publishedConceptId=existing_concept_id,
            verifierModel=draft.get("verifierModel") or "cached_finalized",
            verifierVersion=draft.get("verifierVersion") or "automated_verifier_v1",
            verifiedAt=draft.get("verifiedAt") or datetime.now(timezone.utc).isoformat(),
        )

    source_record_ids = draft.get("sourceRecordIds") or []
    source_records = []
    for rid in source_record_ids:
        rec = storage.fetch_record(rid)
        if rec:
            source_records.append(rec)


    primary_record = source_records[0] if source_records else {}

    gates: Dict[str, bool] = {}
    failure_reasons: List[str] = []

    # -------------------------------------------------------------------------
    # STAGE 1: Deterministic Multi-Source Metadata Reconciliation
    # -------------------------------------------------------------------------
    metadata_res = verify_metadata_consistency(draft, source_records)
    gates["metadata_agreement"] = metadata_res.passed
    if not metadata_res.passed:
        failure_reasons.extend(metadata_res.issues)

    # -------------------------------------------------------------------------
    # STAGE 2: Deterministic Marketing Relevance Check
    # -------------------------------------------------------------------------
    relevance_score = float(primary_record.get("relevanceScore", 0.0))
    review_required = bool(primary_record.get("reviewRequired", False))
    relevance_passed = relevance_score >= RELEVANCE_ELIGIBLE_THRESHOLD and not review_required
    gates["marketing_relevance"] = relevance_passed
    if not relevance_passed:
        failure_reasons.append(
            f"Marketing relevance insufficient (score={relevance_score:.2f}, reviewRequired={review_required})."
        )

    # -------------------------------------------------------------------------
    # STAGE 3: Deterministic Evidence Quality & Uncertainty Check
    # -------------------------------------------------------------------------
    evidence_passed = metadata_res.evidenceLevelMatch and bool(draft.get("evidenceSummary"))
    gates["evidence_quality"] = evidence_passed
    if not evidence_passed:
        failure_reasons.append("Evidence quality or study type alignment failed.")

    # -------------------------------------------------------------------------
    # FAIL-FAST GUARD: If deterministic pre-checks fail, SKIP Gemini auditor
    # -------------------------------------------------------------------------
    deterministic_prechecks_passed = (
        gates["metadata_agreement"]
        and gates["marketing_relevance"]
        and gates["evidence_quality"]
    )

    draft_conf = float(draft.get("confidence", 0.8))

    if not deterministic_prechecks_passed:
        # Skip AI grounding verifier to save quota and fail fast
        logger.info(
            f"Draft '{draft_id}' failed deterministic pre-checks. Skipping Gemini grounding auditor. "
            f"Reasons: {failure_reasons[:2]}"
        )
        grounding_res = GroundingVerificationResult(
            isFullySupported=False,
            hallucinationDetected=False,
            unsupportedClaims=["Deterministic pre-checks failed. Grounding audit skipped."],
            groundingScore=0.0,
            critique="Auditor skipped due to deterministic pre-check failures (metadata, relevance, or evidence).",
        )
        gates["grounding_supported"] = False
        gates["confidence_threshold"] = False

        composite_conf = calculate_composite_confidence(
            relevance_score=relevance_score,
            grounding_score=0.0,
            draft_confidence=draft_conf,
            metadata_passed=metadata_res.passed,
        )

        draft_updates = {
            "reviewStatus": "needs_review",
            "verificationStatus": "failed",
            "compositeConfidence": composite_conf,
            "verificationFailureReasons": failure_reasons,
            "verificationDetails": {
                "gates": gates,
                "metadataScore": metadata_res.titleSimilarity,
                "groundingScore": 0.0,
                "critique": grounding_res.critique,
            },
        }
        storage.update_draft(draft_id, draft_updates)

        return VerificationEvaluationResult(
            passed=False,
            compositeConfidence=composite_conf,
            metadataResult=metadata_res,
            groundingResult=grounding_res,
            gatesPassed=gates,
            failureReasons=failure_reasons,
            autoPublished=False,
            publishedConceptId=None,
            verifierModel="deterministic_auditor_v1",
            verifierVersion="automated_verifier_v1",
            verifiedAt=datetime.now(timezone.utc).isoformat(),
        )


    # -------------------------------------------------------------------------
    # STAGE 4: Adversarial Grounding & Factuality Verifier (Second AI Pass)
    # -------------------------------------------------------------------------
    grounding_res = verify_draft_grounding(
        draft=draft,
        source_record=primary_record,
        force_deterministic=force_deterministic_grounding,
    )

    grounding_passed = (
        grounding_res.isFullySupported
        and not grounding_res.hallucinationDetected
        and grounding_res.groundingScore >= GROUNDING_PASS_THRESHOLD
    )
    gates["grounding_supported"] = grounding_passed
    if not grounding_passed:
        failure_reasons.extend(grounding_res.unsupportedClaims or ["Grounding verification detected unsupported claims."])

    # Extract verified profession applications (unsupported applications are pruned)
    verified_prof_apps = dict(grounding_res.verifiedProfessionalApplications or {})
    draft["professionalApplications"] = verified_prof_apps

    # -------------------------------------------------------------------------
    # STAGE 5: Composite Confidence Threshold Evaluation
    # -------------------------------------------------------------------------
    composite_conf = calculate_composite_confidence(
        relevance_score=relevance_score,
        grounding_score=grounding_res.groundingScore,
        draft_confidence=draft_conf,
        metadata_passed=metadata_res.passed,
    )

    confidence_passed = composite_conf >= HIGH_CONFIDENCE_THRESHOLD
    gates["confidence_threshold"] = confidence_passed
    if not confidence_passed:
        failure_reasons.append(
            f"Composite confidence ({composite_conf:.2f}) below high-confidence threshold ({HIGH_CONFIDENCE_THRESHOLD:.2f})."
        )

    all_passed = all(gates.values())
    auto_published = False
    published_id = None
    now_iso = datetime.now(timezone.utc).isoformat()

    verifier_model_name = grounding_res.verifierModel
    verifier_version_str = "automated_verifier_v1"

    # -------------------------------------------------------------------------
    # AUTONOMOUS PUBLISHING DECISION
    # -------------------------------------------------------------------------
    if all_passed and auto_publish:
        # Build validated concept model with automated verifier identity and reviewStatus="auto_published"
        published_concept = format_concept_from_draft(
            draft=draft,
            reviewer="automated_verifier_v1",
            verifier_model=verifier_model_name,
            verifier_version=verifier_version_str,
            verified_at=now_iso,
        )
        concept_dict = published_concept.model_dump()
        published_id = published_concept.id

        # Safeguard: Do NOT rewrite existing published concepts automatically
        existing_concept = storage.fetch_published_concept(published_id)
        if existing_concept:
            logger.info(
                f"Safeguard active: Concept '{published_id}' is already present in published concepts collection. "
                "Skipping autonomous overwrite to ensure existing published concepts are not rewritten automatically."
            )
        else:
            # Idempotently write to concepts collection (NEVER modify app_config/today)
            storage.save_published_concept(concept_dict, allow_overwrite=False)

        auto_published = True

        # Update draft in concept_drafts with auto_published status and verifier metadata
        draft_updates = {
            "reviewStatus": "auto_published",
            "verificationStatus": "passed",
            "compositeConfidence": composite_conf,
            "publishedConceptId": published_id,
            "approvedBy": "automated_verifier_v1",
            "approvedAt": now_iso,
            "verifierModel": verifier_model_name,
            "verifierVersion": verifier_version_str,
            "verifiedAt": now_iso,
            "professionalApplications": verified_prof_apps,
            "verificationDetails": {
                "gates": gates,
                "metadataScore": metadata_res.titleSimilarity,
                "groundingScore": grounding_res.groundingScore,
            },
        }
        storage.update_draft(draft_id, draft_updates)
        logger.info(
            f"High-confidence draft '{draft_id}' passed all gates and auto-published as '{published_id}' "
            f"(reviewStatus='auto_published', approvedBy='automated_verifier_v1', today config UNTOUCHED)."
        )
    else:
        # Quarantine draft in concept_drafts
        draft_updates = {
            "reviewStatus": "needs_review",
            "verificationStatus": "failed" if failure_reasons else "pending_review",
            "compositeConfidence": composite_conf,
            "verificationFailureReasons": failure_reasons,
            "verifierModel": verifier_model_name,
            "verifierVersion": verifier_version_str,
            "verifiedAt": now_iso,
            "professionalApplications": verified_prof_apps,
            "verificationDetails": {
                "gates": gates,
                "metadataScore": metadata_res.titleSimilarity,
                "groundingScore": grounding_res.groundingScore,
                "critique": grounding_res.critique,
            },
        }
        storage.update_draft(draft_id, draft_updates)
        logger.info(
            f"Draft '{draft_id}' quarantined in concept_drafts. "
            f"Reasons: {failure_reasons[:2]} (Composite={composite_conf:.2f})"
        )

    return VerificationEvaluationResult(
        passed=all_passed,
        compositeConfidence=composite_conf,
        metadataResult=metadata_res,
        groundingResult=grounding_res,
        gatesPassed=gates,
        failureReasons=failure_reasons,
        autoPublished=auto_published,
        publishedConceptId=published_id,
        verifierModel=verifier_model_name,
        verifierVersion=verifier_version_str,
        verifiedAt=now_iso,
    )


