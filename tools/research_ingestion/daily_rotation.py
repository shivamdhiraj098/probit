"""Daily Concept Rotation Module for Probit.

Selects the best eligible published concept from the 'concepts' collection and
updates 'app_config/today' at most once per calendar day.

Safeguards:
1. Selects exclusively from 'concepts' collection (never 'concept_drafts' or 'research_records').
2. Selects only concepts with status='published' and reviewStatus in ['approved', 'auto_published'].
3. Strict negative filters: excludes quarantined, failed, or unverified concepts.
4. Idempotent: re-running on the same calendar day makes zero writes.
5. Anti-repetition: maintains recentRotationHistory and prefers fresh eligible concepts.
6. Graceful fallback: keeps existing Today concept unchanged if no alternatives qualify.
7. Learner progress preservation: never accesses or modifies the 'users' collection.
8. Safe dry-run mode: calculates proposed rotation without writing to Firestore.
"""

import argparse
from datetime import datetime, timezone
import json
import logging
import os
import sys
from typing import Any, Dict, List, Optional, Tuple
from pydantic import BaseModel, Field

from tools.research_ingestion.config import load_env, FIREBASE_PROJECT_ID, is_firestore_ready
from tools.research_ingestion.storage import IngestionStorage
from tools.research_ingestion.verification.pipeline import HIGH_CONFIDENCE_THRESHOLD

logger = logging.getLogger("probit.rotation.daily")
load_env()

MAX_HISTORY_ENTRIES = 14
STUDY_TYPE_WEIGHTS = {
    "meta_analysis": 40,
    "systematic_review": 30,
    "randomized_experiment": 20,
    "observational": 10,
}


class DailyRotationResult(BaseModel):
    """Machine-readable telemetry for daily concept rotation."""
    runId: str = Field(..., description="Unique run identifier")
    timestamp: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    mode: str = Field(..., description="'live' or 'dry_run'")
    firebaseProject: str = Field(default=FIREBASE_PROJECT_ID)
    status: str = Field(..., description="'rotated', 'skipped_already_rotated', 'skipped_sunday_trend_day', 'skipped_no_eligible', 'failed'")
    rotationDate: str = Field(..., description="Target calendar date YYYY-MM-DD (UTC)")
    previousConceptId: Optional[str] = Field(default=None)
    selectedConceptId: Optional[str] = Field(default=None)
    discardedConceptId: Optional[str] = Field(default=None)
    selectedTitle: Optional[str] = Field(default=None)
    selectionReason: str = Field(default="")
    eligibleCount: int = Field(default=0)
    recentHistoryLength: int = Field(default=0)
    todayUpdated: bool = Field(default=False)
    learnerProgressPreserved: bool = Field(default=True)
    errors: List[str] = Field(default_factory=list)


def is_concept_eligible(concept: Dict[str, Any]) -> Tuple[bool, Optional[str]]:
    """Determine whether a concept document meets all publication & quality requirements.
    
    Requirements:
    1. status == 'published'
    2. Approval provenance:
       - Human-approved: non-empty approvedBy != 'automated_verifier_v1', approvedAt present,
         and reviewStatus is either 'approved' or omitted/None.
       - Automated verifier: reviewStatus == 'auto_published' and approvedBy == 'automated_verifier_v1'.
    3. Composite confidence >= 0.90 for automated concepts when available.
    4. Not quarantined and not marked as failed.
    5. Mandatory content fields: non-empty title, summary, and takeaway.
    6. Non-empty sources list with at least one valid HTTP/HTTPS URL.
    
    Returns:
        (True, None) if eligible, or (False, rejection_reason).
    """
    c_id = concept.get("id") or concept.get("documentId")
    if not c_id:
        return False, "Missing concept ID"

    # 1. Publication status must be 'published'
    status = concept.get("status")
    if status != "published":
        return False, f"Invalid status '{status}'; must be 'published'"

    # 2. Must not be quarantined or marked as failed
    if concept.get("quarantined") is True or concept.get("quarantine") is True:
        return False, "Concept is marked as quarantined"
    if concept.get("failed") is True or bool(concept.get("rejectionReasons")):
        return False, "Concept contains failure or rejection flags"

    # 3. Review status & approval provenance
    review_status = concept.get("reviewStatus")
    approved_by = concept.get("approvedBy")
    approved_at = concept.get("approvedAt")

    is_human_approved = (
        bool(approved_by and isinstance(approved_by, str) and approved_by.strip() and approved_by.strip() != "automated_verifier_v1")
        and bool(approved_at)
        and (review_status is None or review_status == "approved")
    )
    is_auto_approved = (
        review_status == "auto_published"
        and approved_by == "automated_verifier_v1"
    )

    if not is_human_approved and not is_auto_approved:
        return False, f"Invalid approval provenance: reviewStatus='{review_status}', approvedBy='{approved_by}'"

    # 4. Confidence rules for automated vs. human-approved concepts
    if is_auto_approved:
        conf_val = concept.get("compositeConfidence")
        if conf_val is None:
            conf_val = concept.get("confidence")
        if conf_val is not None:
            try:
                if float(conf_val) < HIGH_CONFIDENCE_THRESHOLD:
                    return False, f"Automated concept composite confidence ({float(conf_val):.2f}) below threshold ({HIGH_CONFIDENCE_THRESHOLD:.2f})"
            except (ValueError, TypeError):
                return False, f"Invalid confidence value format: {conf_val}"

    # 5. Mandatory content fields: title, summary, takeaway
    title = concept.get("title")
    summary = concept.get("summary")
    takeaway = concept.get("takeaway")
    if not title or not isinstance(title, str) or not title.strip():
        return False, "Concept has empty or missing title"
    if not summary or not isinstance(summary, str) or not summary.strip():
        return False, "Concept has empty or missing summary"
    if not takeaway or not isinstance(takeaway, str) or not takeaway.strip():
        return False, "Concept has empty or missing takeaway"

    # 6. Valid bibliographic sources with at least one HTTP/HTTPS URL
    sources = concept.get("sources")
    if not sources or not isinstance(sources, list) or len(sources) == 0:
        return False, "Concept has empty or missing sources list"

    valid_source = False
    for s in sources:
        if isinstance(s, dict):
            s_title = s.get("title", "")
            s_url = s.get("url", "")
            if s_title and isinstance(s_url, str) and (s_url.startswith("http://") or s_url.startswith("https://")):
                valid_source = True
                break

    if not valid_source:
        return False, "Concept lacks at least one source with title and valid HTTP/HTTPS URL"

    return True, None


def score_concept_priority(concept: Dict[str, Any]) -> Tuple[int, float, int]:
    """Calculate ranking tuple (study_weight, composite_confidence, citation_count)."""
    study_type = str(concept.get("evidenceLevel") or concept.get("studyType") or "").lower()
    study_weight = STUDY_TYPE_WEIGHTS.get(study_type, 0)
    confidence = float(concept.get("compositeConfidence") or 0.90)
    citations = int(concept.get("citationCount") or 0)
    return study_weight, confidence, citations


def rank_eligible_concepts(
    eligible_concepts: List[Dict[str, Any]],
    recent_concept_ids: List[str],
) -> List[Tuple[Dict[str, Any], str]]:
    """Rank eligible concepts prioritizing fresh unseen items over recently seen ones.
    
    Returns:
        Ordered list of (concept, selection_reason).
    """
    if not eligible_concepts:
        return []

    # Partition into fresh (not in recent history) vs recent
    recent_set = set(recent_concept_ids)
    fresh_concepts = [c for c in eligible_concepts if c["id"] not in recent_set]
    seen_concepts = [c for c in eligible_concepts if c["id"] in recent_set]

    ranked_results: List[Tuple[Dict[str, Any], str]] = []

    if fresh_concepts:
        # Sort fresh concepts: highest study weight, highest confidence, highest citations
        fresh_sorted = sorted(fresh_concepts, key=score_concept_priority, reverse=True)
        for c in fresh_sorted:
            s_weight, conf, cites = score_concept_priority(c)
            e_level = c.get("evidenceLevel") or c.get("studyType") or "standard"
            reason = (
                f"Fresh candidate (not featured in last {len(recent_concept_ids)} rotations); "
                f"evidence: {e_level} (confidence: {conf:.2f}, citations: {cites})"
            )
            ranked_results.append((c, reason))

    # For seen concepts: FIFO order (least recently seen first)
    if seen_concepts:
        # Index in recent_concept_ids indicates position (lower index = older / least recently seen)
        def fifo_key(c: Dict[str, Any]) -> int:
            try:
                return recent_concept_ids.index(c["id"])
            except ValueError:
                return -1

        seen_sorted = sorted(seen_concepts, key=fifo_key)
        for c in seen_sorted:
            pos = recent_concept_ids.index(c["id"])
            days_ago = len(recent_concept_ids) - pos
            e_level = c.get("evidenceLevel") or c.get("studyType") or "standard"
            reason = (
                f"FIFO cycle (featured {days_ago} rotation(s) ago); "
                f"evidence: {e_level}"
            )
            ranked_results.append((c, reason))

    return ranked_results


def rotate_daily_concept(
    storage: Optional[IngestionStorage] = None,
    target_date: Optional[str] = None,
    dry_run: bool = False,
    force: bool = False,
    discard_previous: bool = True,
) -> DailyRotationResult:
    """Execute daily concept rotation with strict idempotency and audit provenance."""
    now = datetime.now(timezone.utc)
    if target_date and str(target_date).strip():
        raw_date = str(target_date).strip()
        try:
            parsed_date = datetime.strptime(raw_date, "%Y-%m-%d")
            rotation_date = parsed_date.strftime("%Y-%m-%d")
        except ValueError as exc:
            raise ValueError(f"Invalid target_date format '{target_date}'. Expected YYYY-MM-DD.") from exc
    else:
        parsed_date = now
        rotation_date = now.strftime("%Y-%m-%d")
    run_id = f"rot_{now.strftime('%Y%m%d_%H%M%S')}"
    mode_label = "dry_run" if dry_run else "live"

    logger.info(f"=== Starting Daily Concept Rotation [{run_id}] - Date: {rotation_date} (Mode: {mode_label.upper()}) ===")

    # 0. Sunday Wildcard Trend Day: do NOT rotate or discard a research paper on Sundays!
    # Exiting cleanly lets daily_video_pipeline.yml chain automatically and render the user's greenlit Sunday Trend Video.
    if not force and parsed_date.weekday() == 6:
        reason = f"Sunday Trend Day ({rotation_date}): preserving research papers for Mon-Sat; daily video pipeline will use the greenlit Sunday trend idea."
        logger.info(f"    -> {reason}")
        return DailyRotationResult(
            runId=run_id,
            mode=mode_label,
            status="skipped_sunday_trend_day",
            rotationDate=rotation_date,
            selectionReason=reason,
            todayUpdated=False,
            learnerProgressPreserved=True,
        )

    if storage is not None:
        store = storage
    else:
        # Both live rotation and dry-run simulation require valid Firestore read credentials
        if not is_firestore_ready():
            raise RuntimeError(
                "CRITICAL: Firestore credentials unavailable for daily concept rotation.\n"
                "Both live rotation and dry-run simulation require valid Firestore read credentials.\n"
                "Either authenticate with 'firebase login' or provide FIREBASE_SERVICE_ACCOUNT_KEY."
            )
        store = IngestionStorage(dry_run=False)

    today_config = store.get_today_config()
    current_concept_id = today_config.get("conceptId")
    current_rotation_date = today_config.get("rotationDate")

    # 1. Same-day idempotency check
    if not force and current_rotation_date == rotation_date:
        reason = f"Idempotent skip: Today's concept has already been rotated for date '{rotation_date}'."
        logger.info(f"    -> {reason}")
        return DailyRotationResult(
            runId=run_id,
            mode=mode_label,
            status="skipped_already_rotated",
            rotationDate=rotation_date,
            previousConceptId=current_concept_id,
            selectedConceptId=current_concept_id,
            selectionReason=reason,
            todayUpdated=False,
            learnerProgressPreserved=True,
        )

    # 2. Query learner-facing concepts collection only
    raw_concepts = store.fetch_all_published_concepts()
    logger.info(f"    Fetched {len(raw_concepts)} published concept(s) from 'concepts' collection.")

    # 3. Filter for strict eligibility (and exclude previous concept so we always move on to the next paper)
    eligible_concepts = []
    previous_concept_doc = None
    for c in raw_concepts:
        if c.get("id") == current_concept_id:
            previous_concept_doc = c
        eligible, rejection_reason = is_concept_eligible(c)
        if eligible:
            eligible_concepts.append(c)
        else:
            logger.debug(f"    Excluding concept '{c.get('id')}': {rejection_reason}")

    if current_concept_id and len(eligible_concepts) > 1:
        eligible_concepts = [c for c in eligible_concepts if c.get("id") != current_concept_id]

    logger.info(f"    {len(eligible_concepts)} of {len(raw_concepts)} concept(s) meet strict eligibility criteria.")

    # 4. Fallback if no eligible concepts exist
    if not eligible_concepts:
        reason = "No eligible published concepts found in database. Retaining current Today concept."
        logger.warning(f"    -> {reason}")
        return DailyRotationResult(
            runId=run_id,
            mode=mode_label,
            status="skipped_no_eligible",
            rotationDate=rotation_date,
            previousConceptId=current_concept_id,
            selectedConceptId=current_concept_id,
            selectionReason=reason,
            eligibleCount=0,
            todayUpdated=False,
            learnerProgressPreserved=True,
        )

    # 5. Extract recent rotation history
    raw_history = today_config.get("recentRotationHistory", [])
    recent_history: List[Dict[str, Any]] = []
    if isinstance(raw_history, list):
        for entry in raw_history:
            if isinstance(entry, dict) and "conceptId" in entry:
                recent_history.append(entry)

    recent_concept_ids = [entry["conceptId"] for entry in recent_history]
    logger.info(f"    Current recent rotation history: {len(recent_concept_ids)} entry(ies).")

    # 6. Rank eligible candidates
    ranked = rank_eligible_concepts(eligible_concepts, recent_concept_ids)
    if not ranked:
        reason = "Ranking failed to select candidate. Retaining current Today concept."
        logger.warning(f"    -> {reason}")
        return DailyRotationResult(
            runId=run_id,
            mode=mode_label,
            status="skipped_no_eligible",
            rotationDate=rotation_date,
            previousConceptId=current_concept_id,
            selectedConceptId=current_concept_id,
            selectionReason=reason,
            eligibleCount=len(eligible_concepts),
            todayUpdated=False,
            learnerProgressPreserved=True,
        )

    selected_concept, selection_reason = ranked[0]
    selected_id = selected_concept["id"]
    selected_title = selected_concept.get("title", "Untitled")

    logger.info(f"    -> SELECTED: '{selected_title}' (ID: {selected_id})")
    logger.info(f"       Reason: {selection_reason}")

    # 7. Update rotation history
    new_history_entry = {
        "conceptId": selected_id,
        "rotationDate": rotation_date,
        "rotatedAt": now.isoformat(),
    }
    updated_history = (recent_history + [new_history_entry])[-MAX_HISTORY_ENTRIES:]

    # 8. Write to app_config/today & discard previous used concept (or skip in dry-run)
    discarded_id: Optional[str] = None
    should_discard = (
        discard_previous
        and bool(current_concept_id)
        and current_concept_id != selected_id
    )

    if dry_run:
        logger.info(f"    [DRY-RUN] Would update app_config/today to '{selected_id}' on {rotation_date}.")
        if should_discard:
            logger.info(f"    [DRY-RUN] Would discard used concept '{current_concept_id}' from 'concepts' collection.")
            discarded_id = current_concept_id
        today_updated = False
    else:
        store.update_today_rotation(
            concept_id=selected_id,
            rotation_date=rotation_date,
            selection_reason=selection_reason,
            recent_history=updated_history,
        )
        today_updated = True
        logger.info(f"    Successfully updated app_config/today to '{selected_id}'.")

        if should_discard:
            prev_doi = None
            prev_title = None
            if previous_concept_doc:
                prev_title = previous_concept_doc.get("title")
                prev_doi = previous_concept_doc.get("doi")
                if not prev_doi:
                    sources = previous_concept_doc.get("sources") or []
                    if sources and isinstance(sources[0], dict):
                        url = sources[0].get("url", "")
                        if "doi.org/" in url:
                            prev_doi = url.split("doi.org/", 1)[1]
            store.record_used_paper(concept_id=current_concept_id, doi=prev_doi, title=prev_title)
            store.delete_concept(current_concept_id)
            discarded_id = current_concept_id
            logger.info(f"    Discarded used concept '{current_concept_id}' from active pool.")

    return DailyRotationResult(
        runId=run_id,
        mode=mode_label,
        status="rotated",
        rotationDate=rotation_date,
        previousConceptId=current_concept_id,
        selectedConceptId=selected_id,
        discardedConceptId=discarded_id,
        selectedTitle=selected_title,
        selectionReason=selection_reason,
        eligibleCount=len(eligible_concepts),
        recentHistoryLength=len(updated_history),
        todayUpdated=today_updated,
        learnerProgressPreserved=True,
    )


def parse_args(argv: Optional[List[str]] = None) -> argparse.Namespace:
    """Parse command-line arguments for daily concept rotation."""
    parser = argparse.ArgumentParser(
        description="Probit Daily Concept Rotation Engine"
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Simulate daily rotation without writing to Firestore",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Force rotation even if already rotated for today's date",
    )
    parser.add_argument(
        "--date",
        type=str,
        default=None,
        help="Override rotation date YYYY-MM-DD (defaults to UTC today)",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Output raw JSON summary for machine parsing in CI/CD",
    )
    return parser.parse_args(argv)


def main():
    args = parse_args()
    try:
        result = rotate_daily_concept(
            dry_run=args.dry_run,
            target_date=args.date,
            force=args.force,
        )
    except Exception as exc:
        logger.error(f"Daily concept rotation execution failed: {exc}")
        if args.json:
            now_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")
            err_result = DailyRotationResult(
                runId=f"rot_err_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}",
                mode="dry_run" if args.dry_run else "live",
                status="failed",
                rotationDate=args.date or now_str,
                selectionReason=f"Execution error: {exc}",
                errors=[str(exc)],
            )
            print(err_result.model_dump_json(indent=2))
            sys.exit(1)
        else:
            raise

    if args.json:
        print(result.model_dump_json(indent=2))
    else:
        print("\n" + "=" * 64)
        print(" PROBIT DAILY CONCEPT ROTATION SUMMARY")
        print("=" * 64)
        print(f"Run ID:                    {result.runId}")
        print(f"Mode:                      {result.mode.upper()}")
        print(f"Status:                    {result.status.upper()}")
        print(f"Rotation Date:             {result.rotationDate}")
        print(f"Previous Concept:          {result.previousConceptId or 'None'}")
        print(f"Selected Concept:          {result.selectedConceptId or 'None'}")
        if result.selectedTitle:
            print(f"Selected Title:            {result.selectedTitle}")
        print(f"Selection Reason:          {result.selectionReason}")
        print(f"Eligible Concepts:         {result.eligibleCount}")
        print(f"Recent History Length:     {result.recentHistoryLength}")
        print(f"Today Pointer Updated:     {result.todayUpdated}")
        print(f"Learner Progress Untouched:{result.learnerProgressPreserved}")
        if result.errors:
            print("\nErrors:")
            for e in result.errors:
                print(f"  ! {e}")
        print("=" * 64 + "\n")

    if result.status == "failed":
        sys.exit(1)


if __name__ == "__main__":
    main()
