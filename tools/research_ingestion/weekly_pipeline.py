"""Weekly Automated Research Ingestion, Drafting & Verification Pipeline (Phase 5).

Orchestrates the complete weekly Probit lifecycle:
1. Discovers recent marketing research from OpenAlex across canonical subtopics.
2. Enriches citations via Semantic Scholar and verifies metadata via Crossref.
3. Enforces 6-step deduplication hierarchy and stores records into 'research_records'.
4. Evaluates marketing relevance and evidence quality gates.
5. Synthesizes 150-220 word structured concept drafts using real Gemini AI.
6. Executes dual-pass verification (deterministic pre-checks + adversarial grounding).
7. Autonomously publishes high-confidence drafts (>= 0.90 composite score).
8. Safely quarantines uncertain or unverified drafts in 'concept_drafts'.
9. Strictly preserves 'app_config/today' isolation (never auto-modifies today's lesson).
10. Preserves immutable audit trails (never reprocesses finalized drafts).
11. Strictly forbids mock AI fallback in live mode (fail-closed).
12. Produces a machine-readable execution summary.
"""

import argparse
from datetime import datetime, timezone
import json
import logging
import os
import sys
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field

from tools.research_ingestion.config import load_env, FIREBASE_PROJECT_ID, is_firestore_ready
from tools.research_ingestion.dedup import check_duplicate
from tools.research_ingestion.drafting.ai_client import get_ai_client
from tools.research_ingestion.drafting.generator import generate_single_draft, is_eligible_for_drafting
from tools.research_ingestion.relevance import evaluate_marketing_relevance
from tools.research_ingestion.sources.crossref import verify_record
from tools.research_ingestion.sources.openalex import search_candidates
from tools.research_ingestion.sources.semantic_scholar import enrich_record
from tools.research_ingestion.storage import IngestionStorage
from tools.research_ingestion.verification.pipeline import verify_and_evaluate_draft

logger = logging.getLogger("probit.pipeline.weekly")
load_env()

DEFAULT_WEEKLY_SEARCH_QUERY = (
    '("Journal of Marketing" OR "Journal of Marketing Research" OR "Journal of Consumer Research" '
    'OR "Marketing Science" OR "Journal of the Academy of Marketing Science") '
    'AND (marketing OR consumer OR brand OR pricing OR advertising)'
)


class WeeklyPipelineSummary(BaseModel):
    """Machine-readable execution telemetry for a weekly ingestion run."""
    runId: str = Field(..., description="Unique run identifier")
    timestamp: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    mode: str = Field(..., description="'live' or 'dry_run'")
    firebaseProject: str = Field(default=FIREBASE_PROJECT_ID)
    
    # Discovery & Ingestion metrics
    candidatesDiscovered: int = Field(default=0)
    candidatesEnriched: int = Field(default=0)
    duplicatesDetected: int = Field(default=0)
    recordsPersisted: int = Field(default=0)
    
    # Relevance metrics
    eligibleForDrafting: int = Field(default=0)
    borderlineOrIrrelevant: int = Field(default=0)
    
    # Drafting metrics
    draftsGenerated: int = Field(default=0)
    draftIds: List[str] = Field(default_factory=list)
    
    # Verification & Publishing metrics
    autoPublishedCount: int = Field(default=0)
    quarantinedCount: int = Field(default=0)
    skippedFinalizedCount: int = Field(default=0)
    publishedConceptIds: List[str] = Field(default_factory=list)
    quarantinedDraftIds: List[str] = Field(default_factory=list)
    clearedConceptIds: List[str] = Field(default_factory=list)
    targetPoolSize: int = Field(default=6)
    
    # Safety guarantees
    todayConfigUntouched: bool = Field(default=True, description="Strictly True: today pointer is isolated")
    mockAiUsedInLiveMode: bool = Field(default=False, description="Strictly False in live mode")
    success: bool = Field(default=True)
    errors: List[str] = Field(default_factory=list)


def run_weekly_pipeline(
    limit: int = 12,
    query: Optional[str] = None,
    dry_run: bool = False,
    auto_publish: bool = True,
    storage_instance: Optional[IngestionStorage] = None,
    pool_size: int = 6,
    refresh_pool: bool = True,
) -> WeeklyPipelineSummary:
    """Execute the complete weekly automated ingestion, drafting, and verification workflow.
    
    Safeguards:
    - Maintains a rolling pool of at most `pool_size` (default 6) verified concepts in Firestore.
    - Clears stale/leftover concepts on weekly refresh (preserving today's active concept if set).
    - Never re-ingests previously used/discarded DOIs.
    - Never uses mock AI in live mode (fail-closed if credentials missing).
    - Never modifies 'app_config/today'.
    - Returns structured WeeklyPipelineSummary.
    """
    run_id = f"weekly_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}"
    mode_label = "dry_run" if dry_run else "live"
    
    summary = WeeklyPipelineSummary(
        runId=run_id,
        mode=mode_label,
        targetPoolSize=pool_size,
        todayConfigUntouched=True,
        mockAiUsedInLiveMode=False,
    )

    logger.info(f"=== Starting Weekly Pipeline [{run_id}] - Mode: {mode_label.upper()} (pool_size={pool_size}, refresh={refresh_pool}) ===")

    # Safeguard: Live mode requires Gemini API key and Firestore credentials
    if not dry_run:
        api_key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
        if not api_key:
            err = "CRITICAL: Live mode requested but GEMINI_API_KEY is not configured. Failing closed (no mock AI)."
            logger.error(err)
            summary.success = False
            summary.errors.append(err)
            return summary

        if not is_firestore_ready():
            err = "CRITICAL: Live mode requested but Cloud Firestore credentials are not available. Failing closed."
            logger.error(err)
            summary.success = False
            summary.errors.append(err)
            return summary

    storage = storage_instance or IngestionStorage(dry_run=dry_run)
    baseline_today_id = storage.get_today_concept_id()

    # ---------------------------------------------------------
    # Step 0: Weekly Rolling Pool Refresh (Max 6 papers in DB)
    # ---------------------------------------------------------
    if refresh_pool:
        keep_ids = [baseline_today_id] if baseline_today_id else []
        cleared = storage.clear_concepts_pool(keep_ids=keep_ids)
        summary.clearedConceptIds = cleared
        logger.info(f"[0/5 Pool Refresh] Cleared {len(cleared)} stale concept(s) from active pool (kept={len(keep_ids)}).")

    current_pool_count = len(storage.fetch_all_published_concepts())
    slots_needed = max(0, pool_size - current_pool_count)
    logger.info(f"[0/5 Pool Status] Current concepts in DB: {current_pool_count}/{pool_size}. Slots to fill: {slots_needed}.")

    if slots_needed == 0:
        logger.info("Active concept pool is already at capacity. Skipping discovery.")
        return summary

    used_dois = storage.fetch_used_dois()

    # ---------------------------------------------------------
    # Step 1 & 2: Discover & Enrich Fresh Non-Duplicate Candidates (with Pagination)
    # ---------------------------------------------------------
    existing_records = storage.fetch_existing_records()
    existing_drafts = storage.fetch_existing_drafts()
    finalized_draft_ids = {
        d.get("id")
        for d in existing_drafts
        if d.get("reviewStatus") in ["auto_published", "approved", "rejected"]
    }

    search_query = query or DEFAULT_WEEKLY_SEARCH_QUERY
    target_fresh_candidates = max(limit, slots_needed * 2)
    candidates: List[Dict[str, Any]] = []
    seen_batch_dois: set[str] = set()

    logger.info(
        f"[1/5 Discovery] Paginating OpenAlex for up to {target_fresh_candidates} fresh marketing papers "
        f"(skipping existing records & used DOIs)..."
    )
    max_pages = 1 if (query and ("10." in query or "doi.org" in query)) else 12
    for page_num in range(1, max_pages + 1):
        try:
            page_results = search_candidates(query=search_query, limit=25, page=page_num)
        except Exception as exc:
            err = f"Discovery step failed on page {page_num}: {exc}"
            logger.error(err)
            summary.errors.append(err)
            break
        if not page_results:
            break

        fresh_on_page = 0
        for item in page_results:
            raw_doi = item.get("doi") or ""
            norm_doi = raw_doi.strip().lower() if isinstance(raw_doi, str) else ""
            if norm_doi and (norm_doi in used_dois or norm_doi in seen_batch_dois):
                summary.duplicatesDetected += 1
                continue
            if check_duplicate(item, existing_records):
                summary.duplicatesDetected += 1
                continue
            if norm_doi:
                seen_batch_dois.add(norm_doi)
            candidates.append(item)
            fresh_on_page += 1
            if len(candidates) >= target_fresh_candidates:
                break

        logger.info(
            f"    OpenAlex page {page_num}: found {fresh_on_page} fresh candidate(s) "
            f"(total fresh={len(candidates)}/{target_fresh_candidates})."
        )
        if len(candidates) >= target_fresh_candidates:
            break

    summary.candidatesDiscovered = len(candidates)

    processed_records: List[Dict[str, Any]] = []

    for idx, candidate in enumerate(candidates, start=1):
        doi = candidate.get("doi") or "NO_DOI"
        norm_doi = doi.strip().lower() if isinstance(doi, str) else ""
        title = candidate.get("title", "Untitled")
        logger.info(f"[{idx}/{len(candidates)}] Processing candidate: {title[:60]}... (DOI: {doi})")

        # Skip previously used/discarded DOIs
        if norm_doi and norm_doi in used_dois:
            logger.info(f"    -> Previously used/discarded DOI detected ({doi}). Skipping.")
            summary.duplicatesDetected += 1
            continue

        # Deduplication check
        dup_match = check_duplicate(candidate, existing_records)
        if dup_match:
            matched_id, reason = dup_match
            logger.info(f"    -> Duplicate detected: {reason} (Existing: {matched_id})")
            candidate["status"] = "duplicate"
            candidate["duplicateOf"] = matched_id
            summary.duplicatesDetected += 1
            storage.save_record(candidate)
            continue

        # Enrich via Semantic Scholar & Crossref
        try:
            enriched = enrich_record(candidate)
            verified = verify_record(enriched)
            verified["status"] = "enriched"
        except Exception as exc:
            logger.warning(f"    Enrichment error for DOI {doi}: {exc}. Continuing with base metadata.")
            verified = candidate
            verified["status"] = "enriched"

        # Evaluate marketing relevance
        evaluated = evaluate_marketing_relevance(verified)
        rec_id = storage.save_record(evaluated)
        evaluated["id"] = rec_id
        summary.candidatesEnriched += 1
        summary.recordsPersisted += 1

        if is_eligible_for_drafting(evaluated):
            summary.eligibleForDrafting += 1
            processed_records.append(evaluated)
            if len(processed_records) >= slots_needed + 2:
                logger.info(f"    Reached {len(processed_records)} eligible candidates (slots_needed={slots_needed}); proceeding to drafting.")
                break
        else:
            summary.borderlineOrIrrelevant += 1

    # ---------------------------------------------------------
    # Step 3: AI Drafting (Real Gemini in live mode, Mock in dry_run)
    # ---------------------------------------------------------
    logger.info(f"[2/5 Drafting] Evaluating {len(processed_records)} eligible candidate(s) for AI drafting...")
    ai_client = get_ai_client(dry_run=dry_run)

    new_draft_ids: List[str] = []

    for rec in processed_records:
        rec_id = rec.get("id")
        expected_draft_id = f"draft_single_{rec_id}"

        # Safeguard: Never overwrite already finalized drafts
        if expected_draft_id in finalized_draft_ids:
            logger.info(f"    -> Draft '{expected_draft_id}' is already finalized. Skipping to preserve audit trail.")
            summary.skippedFinalizedCount += 1
            continue

        try:
            draft = generate_single_draft(rec, ai_client, storage)
            d_id = draft.get("id")
            new_draft_ids.append(d_id)
            summary.draftsGenerated += 1
            summary.draftIds.append(d_id)
            logger.info(f"    -> Generated draft: {draft.get('title')} (ID: {d_id}, Status: {draft.get('reviewStatus')})")
        except Exception as exc:
            err = f"Failed to generate draft for record '{rec_id}': {exc}"
            logger.error(err)
            summary.errors.append(err)

    # ---------------------------------------------------------
    # Step 4: Verification & Autonomous Publishing Gate
    # ---------------------------------------------------------
    logger.info(f"[3/5 Verification] Running dual-pass verification on {len(new_draft_ids)} draft(s)...")

    for draft_id in new_draft_ids:
        if summary.autoPublishedCount >= slots_needed:
            logger.info(f"    Pool capacity ({pool_size}) reached. Stopping further publications.")
            break
        try:
            eval_result = verify_and_evaluate_draft(
                storage=storage,
                draft_id=draft_id,
                auto_publish=auto_publish,
                force_deterministic_grounding=dry_run,
            )

            if eval_result.gatesPassed.get("already_finalized"):
                summary.skippedFinalizedCount += 1
                logger.info(f"    Draft '{draft_id}' already finalized. Skipped.")
            elif eval_result.autoPublished:
                summary.autoPublishedCount += 1
                summary.publishedConceptIds.append(eval_result.publishedConceptId)
                logger.info(f"    Draft '{draft_id}' AUTO-PUBLISHED as '{eval_result.publishedConceptId}'.")
            else:
                summary.quarantinedCount += 1
                summary.quarantinedDraftIds.append(draft_id)
                logger.info(f"    Draft '{draft_id}' QUARANTINED in concept_drafts (Composite: {eval_result.compositeConfidence:.2f}).")

        except Exception as exc:
            err = f"Verification failed on draft '{draft_id}': {exc}"
            logger.error(err)
            summary.errors.append(err)
            summary.quarantinedCount += 1
            summary.quarantinedDraftIds.append(draft_id)

    # ---------------------------------------------------------
    # Step 5: Verify app_config/today Isolation
    # ---------------------------------------------------------
    current_today_id = storage.get_today_concept_id()
    if current_today_id != baseline_today_id:
        err = f"SAFETY VIOLATION: app_config/today was modified from '{baseline_today_id}' to '{current_today_id}'."
        logger.critical(err)
        summary.todayConfigUntouched = False
        summary.success = False
        summary.errors.append(err)
    else:
        summary.todayConfigUntouched = True
        logger.info(f"[4/5 Today Isolation] Confirmed: app_config/today untouched ('{current_today_id}').")

    logger.info(f"=== Weekly Pipeline Run Complete: Published={summary.autoPublishedCount}, Quarantined={summary.quarantinedCount} ===")
    return summary


def parse_args(argv: Optional[List[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Probit Weekly Automated Research Ingestion & Publishing Pipeline (Phase 5)"
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=12,
        help="Maximum candidates to inspect from OpenAlex in this weekly pass (default: 12)",
    )
    parser.add_argument(
        "--pool-size",
        type=int,
        default=6,
        help="Maximum verified concepts stored in Firestore at once (default: 6)",
    )
    parser.add_argument(
        "--refresh-pool",
        dest="refresh_pool",
        action="store_true",
        default=True,
        help="Clear stale/unused concepts before filling the weekly pool (default: True)",
    )
    parser.add_argument(
        "--no-refresh-pool",
        dest="refresh_pool",
        action="store_false",
        help="Keep existing concepts and only top up remaining pool slots",
    )
    parser.add_argument(
        "--query",
        type=str,
        default=None,
        help="Custom OpenAlex search query or DOI (defaults to top marketing journals)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Simulate pipeline locally using mock storage and heuristics (zero API charges)",
    )
    parser.add_argument(
        "--auto-publish",
        dest="auto_publish",
        action="store_true",
        default=True,
        help="Automatically publish verified high-confidence concepts (default: True)",
    )
    parser.add_argument(
        "--no-auto-publish",
        dest="auto_publish",
        action="store_false",
        help="Run verification without auto-publishing (quarantine all drafts for review)",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Output raw JSON summary for machine parsing in CI/CD or Task Scheduler",
    )

    return parser.parse_args(argv)


def main():
    args = parse_args()

    summary = run_weekly_pipeline(
        limit=args.limit,
        query=args.query,
        dry_run=args.dry_run,
        auto_publish=args.auto_publish,
        pool_size=args.pool_size,
        refresh_pool=args.refresh_pool,
    )

    if args.json:
        print(summary.model_dump_json(indent=2))
    else:
        print("\n" + "=" * 64)
        print(" PROBIT WEEKLY PIPELINE EXECUTION SUMMARY")
        print("=" * 64)
        print(f"Run ID:                  {summary.runId}")
        print(f"Mode:                    {summary.mode.upper()}")
        print(f"Status:                  {'SUCCESS' if summary.success else 'FAILED'}")
        print(f"Candidates Discovered:   {summary.candidatesDiscovered}")
        print(f"Candidates Enriched:     {summary.candidatesEnriched}")
        print(f"Duplicates Detected:     {summary.duplicatesDetected}")
        print(f"Eligible for Drafting:   {summary.eligibleForDrafting}")
        print(f"Drafts Generated:        {summary.draftsGenerated}")
        print(f"Auto-Published:          {summary.autoPublishedCount}")
        print(f"Quarantined for Review:  {summary.quarantinedCount}")
        print(f"Skipped Finalized:       {summary.skippedFinalizedCount}")
        print(f"Today Pointer Untouched: {summary.todayConfigUntouched}")
        if summary.publishedConceptIds:
            print(f"Published Concepts:      {', '.join(summary.publishedConceptIds)}")
        if summary.quarantinedDraftIds:
            print(f"Quarantined Drafts:      {', '.join(summary.quarantinedDraftIds)}")
        if summary.errors:
            print("\nPipeline Errors / Warnings:")
            for e in summary.errors:
                print(f"  ! {e}")
        print("=" * 64 + "\n")

    if not summary.success:
        sys.exit(1)


if __name__ == "__main__":
    main()
