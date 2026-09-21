"""Editorial publisher module orchestrating approval, rejection, and publishing to concepts."""

from datetime import datetime, timezone
import logging
from typing import Any, Dict, List, Optional, Tuple

from tools.research_ingestion.editorial.models import (
    PublishedConcept,
    format_concept_from_draft,
)
from tools.research_ingestion.storage import IngestionStorage

logger = logging.getLogger("probit.editorial.publisher")


def list_pending_drafts(storage: IngestionStorage) -> List[Dict[str, Any]]:
    """Retrieve all drafts awaiting editorial review (ready_for_review or needs_review)."""
    all_drafts = storage.fetch_existing_drafts()
    pending = [
        d for d in all_drafts
        if d.get("reviewStatus") in ["ready_for_review", "needs_review"]
    ]
    # Sort by created timestamp descending
    pending.sort(
        key=lambda d: str(d.get("createdAt") or d.get("updatedAt") or ""),
        reverse=True,
    )
    return pending


def get_draft_details(storage: IngestionStorage, draft_id: str) -> Optional[Dict[str, Any]]:
    """Fetch complete details for a specific concept draft."""
    return storage.fetch_draft(draft_id)


def preview_concept_from_draft(
    storage: IngestionStorage,
    draft_id: str,
    reviewer: Optional[str] = None,
    custom_concept_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Validate and format a draft into a PublishedConcept document without writing to Firestore.
    
    Provides a full dry-run preview of the exact document payload that would be stored.
    """
    draft = storage.fetch_draft(draft_id)
    if not draft:
        raise ValueError(f"Draft '{draft_id}' does not exist in concept_drafts.")

    reviewer_identity = reviewer.strip() if (reviewer and reviewer.strip()) else "preview-editor@probit.app"
    validated_concept: PublishedConcept = format_concept_from_draft(
        draft=draft,
        reviewer=reviewer_identity,
        concept_id=custom_concept_id,
    )
    return validated_concept.model_dump()


def approve_draft(
    storage: IngestionStorage,
    draft_id: str,
    reviewer: str,
    set_today: bool = False,
    custom_concept_id: Optional[str] = None,
) -> Tuple[str, Dict[str, Any]]:
    """Validate, approve, and copy a concept draft into the learner-facing 'concepts' collection.
    
    Ensures idempotency, provenance preservation, and optional today-concept assignment.
    """
    if not reviewer or not reviewer.strip():
        raise ValueError("Reviewer identity/email is required to approve a draft.")

    draft = storage.fetch_draft(draft_id)
    if not draft:
        raise ValueError(f"Draft '{draft_id}' does not exist in concept_drafts.")

    if draft.get("reviewStatus") == "rejected":
        raise ValueError(f"Cannot approve draft '{draft_id}' because it has already been rejected.")

    # 1. Validate all required fields and format into PublishedConcept model
    validated_concept: PublishedConcept = format_concept_from_draft(
        draft=draft,
        reviewer=reviewer.strip(),
        concept_id=custom_concept_id,
    )
    concept_dict = validated_concept.model_dump()
    concept_id = validated_concept.id

    # 2. Write to learner-facing 'concepts' collection (explicit editorial approval permits overwrite)
    storage.save_published_concept(concept_dict, allow_overwrite=True)

    # 3. Update original draft in 'concept_drafts'
    now_iso = datetime.now(timezone.utc).isoformat()
    storage.update_draft(
        draft_id,
        {
            "reviewStatus": "approved",
            "publishedConceptId": concept_id,
            "approvedAt": now_iso,
            "approvedBy": reviewer.strip(),
        },
    )

    # 4. Optionally update app_config/today
    if set_today:
        storage.set_today_concept(concept_id)
        logger.info(f"Updated app_config/today to point to published concept '{concept_id}'")

    logger.info(f"Draft '{draft_id}' successfully approved and published as '{concept_id}'.")
    return concept_id, concept_dict


def reject_draft(
    storage: IngestionStorage,
    draft_id: str,
    reviewer: str,
    reason: str,
) -> Dict[str, Any]:
    """Reject a concept draft with a documented rationale without copying to concepts."""
    if not reviewer or not reviewer.strip():
        raise ValueError("Reviewer identity/email is required to reject a draft.")
    if not reason or not reason.strip():
        raise ValueError("A clear rejection rationale is required.")

    draft = storage.fetch_draft(draft_id)
    if not draft:
        raise ValueError(f"Draft '{draft_id}' does not exist in concept_drafts.")

    now_iso = datetime.now(timezone.utc).isoformat()
    updates = {
        "reviewStatus": "rejected",
        "rejectedAt": now_iso,
        "rejectedBy": reviewer.strip(),
        "rejectionReason": reason.strip(),
    }
    storage.update_draft(draft_id, updates)
    draft.update(updates)

    logger.info(f"Draft '{draft_id}' marked rejected by '{reviewer}'. Reason: {reason}")
    return draft
