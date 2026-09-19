"""CLI entry point for Phase 2: AI-Generated Concept Drafts."""

import argparse
import logging
import sys
from typing import Dict, List

from tools.research_ingestion.config import is_firestore_ready, FIREBASE_PROJECT_ID
from tools.research_ingestion.drafting.ai_client import get_ai_client
from tools.research_ingestion.drafting.generator import (
    is_eligible_for_drafting,
    get_eligible_records,
    generate_single_draft,
    synthesize_cluster_draft,
)
from tools.research_ingestion.storage import IngestionStorage

logger = logging.getLogger("probit.ingestion.draft_cli")


def run_drafting_pipeline(
    limit: int = 5,
    cluster: bool = False,
    dry_run: bool = False,
    storage_instance: IngestionStorage = None,
    record_id: str = None,
    force: bool = False,
    refresh_reason: str = None,
) -> tuple[int, int, int, int]:
    """Execute AI drafting pipeline for eligible research records.
    
    Returns: (eligible_found, drafts_created, ready_count, needs_review_count)
    """
    mode = "DRY-RUN (Simulated)" if dry_run else "LIVE (Firestore)"
    print(f"\n========================================================")
    print(f" Probit AI Concept Drafting (Phase 2) - Mode: {mode}")
    print(f"========================================================\n")

    storage = storage_instance or IngestionStorage(dry_run=dry_run)

    if record_id:
        target_rec = storage.fetch_record(record_id)
        if not target_rec:
            print(f"[Error] Research record '{record_id}' not found in research_records.\n")
            return 0, 0, 0, 0
        if not is_eligible_for_drafting(target_rec):
            print(f"[Error] Research record '{record_id}' is not eligible for drafting.")
            print(f"        Status: {target_rec.get('status')}, Relevance: {target_rec.get('relevanceScore')}\n")
            return 0, 0, 0, 0
        eligible_records = [target_rec]
        records_to_process = [target_rec]
        print(f"[Storage] Targeting single record: '{record_id}'")
        if force:
            print(f"[Storage] Force mode enabled: versioned refresh will be created if draft exists.")
    else:
        all_records = storage.fetch_existing_records()
        eligible_records = get_eligible_records(all_records)
        print(f"[Storage] Total Research Records: {len(all_records)}")
        print(f"[Storage] Eligible for Drafting:  {len(eligible_records)}")
        print(f"          (status == 'enriched', score >= 0.70, reviewRequired == False)\n")
        if not eligible_records:
            print("[Notice] No eligible research records found to draft.")
            print("         Run Phase 1 ingestion first: 'python -m tools.research_ingestion.ingest'\n")
            return 0, 0, 0, 0
        records_to_process = eligible_records[:limit]

    ai_client = get_ai_client(dry_run=dry_run)

    drafts_created = 0
    ready_count = 0
    needs_review_count = 0

    if cluster and len(records_to_process) >= 2:
        print(f"[Synthesizer] Synthesizing {len(records_to_process)} records into a unified cluster draft...")
        draft = synthesize_cluster_draft(records_to_process, ai_client, storage)
        drafts_created += 1
        if draft.get("reviewStatus") == "ready_for_review":
            ready_count += 1
        else:
            needs_review_count += 1
        print(f"    -> Draft Created: {draft.get('title')}")
        print(f"       ID: {draft.get('id')}")
        print(f"       Evidence Level: {draft.get('evidenceLevel')} | Status: {draft.get('reviewStatus')}")
        print(f"       Sources Combined: {len(draft.get('sources', []))}\n")
    else:
        for idx, rec in enumerate(records_to_process, start=1):
            title = rec.get("title", "Untitled")
            rec_id = rec.get("id")
            print(f"[{idx}/{len(records_to_process)}] Processing Record: {title[:70]}...")
            print(f"    Record ID: {rec_id} | Score: {rec.get('relevanceScore')} | Journal: {rec.get('journal')}")

            draft = generate_single_draft(rec, ai_client, storage, force=force, refresh_reason=refresh_reason)
            drafts_created += 1
            status = draft.get("reviewStatus")
            if status == "ready_for_review":
                ready_count += 1
            else:
                needs_review_count += 1

            print(f"    -> Draft Created: {draft.get('title')}")
            print(f"       ID: {draft.get('id')}")
            print(f"       Revision: {draft.get('revision', 1)}")
            print(f"       Evidence Level: {draft.get('evidenceLevel')} | Review Status: {status}")
            print(f"       Confidence: {draft.get('confidence'):.2f}\n")

    print("--------------------------------------------------------")
    print(f"Phase 2 Drafting Complete:")
    print(f"  Records Processed: {len(records_to_process)}")
    print(f"  Drafts Generated:  {drafts_created}")
    print(f"  Ready for Review:  {ready_count}")
    print(f"  Needs Review:      {needs_review_count}")
    print(f"  Destination:       Firestore collection 'concept_drafts'")
    print(f"  Learner Concepts:  UNMODIFIED (Zero writes to 'concepts')")
    print("--------------------------------------------------------\n")
    return len(eligible_records), drafts_created, ready_count, needs_review_count


def main():
    parser = argparse.ArgumentParser(
        description="Probit AI Concept Drafting - Phase 2 CLI",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=5,
        help="Maximum number of eligible records to draft",
    )
    parser.add_argument(
        "--record",
        type=str,
        default=None,
        metavar="RECORD_ID",
        help="Draft a specific eligible research record by ID",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Force create a versioned revision if draft is already finalized",
    )
    parser.add_argument(
        "--reason",
        type=str,
        default=None,
        help="Documented reason for draft refresh",
    )
    parser.add_argument(
        "--cluster",
        action="store_true",
        help="Combine eligible records into a multi-study concept draft",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Execute pipeline using local mock cache and offline synthesizer",
    )
    parser.add_argument(
        "--status",
        action="store_true",
        help="Report status of concept_drafts and eligible records",
    )

    args = parser.parse_args()

    if args.status:
        ready = is_firestore_ready()
        print("\n========================================================")
        print(" Probit Concept Drafting - Status Report")
        print("========================================================")
        print(f"Firebase Project:          {FIREBASE_PROJECT_ID}")
        print(f"Firestore Credentials:     {'Available & Connected' if ready else 'NOT AVAILABLE'}")

        if ready:
            try:
                storage = IngestionStorage(dry_run=False)
                records = storage.fetch_existing_records()
                eligible = get_eligible_records(records)
                drafts = storage.fetch_existing_drafts()
                print(f"Total Research Records:    {len(records)}")
                print(f"Eligible for Drafting:     {len(eligible)}")
                print(f"Existing Concept Drafts:   {len(drafts)}")
                print(f"Target Drafts Collection:  'concept_drafts'")
                print(f"Learner Collection:        'concepts' (Strictly Untouched)")
            except Exception as e:
                print(f"Firestore Read Error:      {e}")
        else:
            print("Action Needed for Live:    Provide serviceAccountKey.json or run 'firebase login'")
        print("========================================================\n")
        return

    # Fail fast if live mode requested without credentials
    if not args.dry_run and not is_firestore_ready():
        print("\nERROR: Cannot run live drafting without Firestore credentials.", file=sys.stderr)
        print("Either authenticate or run with '--dry-run' for local simulated execution.\n", file=sys.stderr)
        sys.exit(1)

    run_drafting_pipeline(
        limit=args.limit,
        cluster=args.cluster,
        dry_run=args.dry_run,
        record_id=args.record,
        force=args.force,
        refresh_reason=args.reason,
    )


if __name__ == "__main__":
    main()
