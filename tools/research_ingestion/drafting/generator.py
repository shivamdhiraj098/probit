"""Draft generator orchestrating single-paper and multi-paper synthesis (Phase 2)."""

import hashlib
import logging
from typing import Any, Dict, List, Optional

from tools.research_ingestion.drafting.models import ConceptDraft, ConceptSource
from tools.research_ingestion.storage import IngestionStorage

logger = logging.getLogger("probit.ingestion.drafting.generator")

RELEVANCE_THRESHOLD_ELIGIBLE = 0.70


def is_eligible_for_drafting(record: Dict[str, Any]) -> bool:
    """Evaluate whether a research record qualifies for AI concept drafting.
    
    Requirements:
      1. status == 'enriched'
      2. relevanceScore >= 0.70
      3. reviewRequired == False
    """
    if record.get("status") != "enriched":
        return False
    if record.get("relevanceScore", 0.0) < RELEVANCE_THRESHOLD_ELIGIBLE:
        return False
    if record.get("reviewRequired") is True:
        return False
    return True


def get_eligible_records(records: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Filter records to only those meeting strict eligibility criteria."""
    return [r for r in records if is_eligible_for_drafting(r)]


def generate_single_draft(
    record: Dict[str, Any],
    ai_client: Any,
    storage: IngestionStorage,
) -> Dict[str, Any]:
    """Generate a structured concept draft from a single eligible research record.
    
    Deterministic ID: draft_single_{record_id}
    Ensures idempotency, strict schema validation, and persistence to concept_drafts.
    """
    if not is_eligible_for_drafting(record):
        raise ValueError(
            f"Record '{record.get('id')}' is not eligible for drafting. "
            f"Status={record.get('status')}, score={record.get('relevanceScore')}, reviewRequired={record.get('reviewRequired')}"
        )

    record_id = record.get("id") or record.get("documentId")
    draft_id = f"draft_single_{record_id}"

    logger.info(f"Generating concept draft for record '{record_id}' (Draft ID: {draft_id})...")
    raw_draft = ai_client.generate_draft([record])

    # Enforce exact source traceability
    raw_draft["id"] = draft_id
    raw_draft["documentId"] = draft_id
    raw_draft["sourceRecordIds"] = [record_id]
    raw_draft["sources"] = [{
        "title": record.get("title"),
        "authors": record.get("authors") or ["Author"],
        "journal": record.get("journal"),
        "publicationYear": record.get("publicationYear"),
        "doi": record.get("doi"),
        "url": record.get("sourceUrl") or record.get("openAccessUrl"),
    }]

    # Validate against strict Pydantic model
    validated_draft = ConceptDraft(**raw_draft).model_dump()

    # Save to concept_drafts collection (NEVER concepts)
    storage.save_draft(validated_draft)

    # Establish bidirectional link in research_records
    storage.update_record_draft_ref(record_id, draft_id)

    return validated_draft


def synthesize_cluster_draft(
    records: List[Dict[str, Any]],
    ai_client: Any,
    storage: IngestionStorage,
) -> Dict[str, Any]:
    """Synthesize multiple eligible records on a common topic into a single unified draft.
    
    Deterministic ID: draft_cluster_{sha256(sorted_ids)[:16]}
    Combines sources, validates schema, and saves to concept_drafts.
    """
    if not records:
        raise ValueError("Cannot synthesize cluster from empty records list.")

    for r in records:
        if not is_eligible_for_drafting(r):
            raise ValueError(f"Record '{r.get('id')}' in cluster is not eligible for drafting.")

    sorted_ids = sorted([r.get("id") or r.get("documentId") for r in records])
    hash_seed = "_".join(sorted_ids).encode("utf-8")
    cluster_hash = hashlib.sha256(hash_seed).hexdigest()[:16]
    draft_id = f"draft_cluster_{cluster_hash}"

    logger.info(f"Synthesizing multi-paper draft for {len(records)} records (Draft ID: {draft_id})...")
    raw_draft = ai_client.generate_draft(records)

    # Enforce multi-paper source traceability
    raw_draft["id"] = draft_id
    raw_draft["documentId"] = draft_id
    raw_draft["sourceRecordIds"] = sorted_ids
    raw_draft["sources"] = []
    for r in records:
        raw_draft["sources"].append({
            "title": r.get("title"),
            "authors": r.get("authors") or ["Author"],
            "journal": r.get("journal"),
            "publicationYear": r.get("publicationYear"),
            "doi": r.get("doi"),
            "url": r.get("sourceUrl") or r.get("openAccessUrl"),
        })

    # Validate against Pydantic schema
    validated_draft = ConceptDraft(**raw_draft).model_dump()

    # Save to concept_drafts collection (NEVER concepts)
    storage.save_draft(validated_draft)

    # Update all source records with reference to this unified draft
    for r_id in sorted_ids:
        storage.update_record_draft_ref(r_id, draft_id)

    return validated_draft
