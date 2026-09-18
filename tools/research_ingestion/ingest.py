"""CLI entry point for Probit Research Ingestion - Phase 1."""

import argparse
import logging
import sys
from typing import Optional

from tools.research_ingestion.config import is_firestore_ready, logger
from tools.research_ingestion.sources.openalex import search_candidates
from tools.research_ingestion.sources.semantic_scholar import enrich_record
from tools.research_ingestion.sources.crossref import verify_record
from tools.research_ingestion.dedup import check_duplicate
from tools.research_ingestion.relevance import evaluate_marketing_relevance, is_eligible_for_ai_drafting
from tools.research_ingestion.storage import IngestionStorage


def run_pipeline(
    query: Optional[str] = None,
    limit: int = 5,
    dry_run: bool = False,
    storage_instance: Optional[IngestionStorage] = None,
) -> tuple[int, int, int]:
    """Execute Phase 1 research ingestion pipeline.
    
    Returns: (candidates_found, enriched_count, duplicates_count)
    """
    mode = "DRY-RUN (Simulated)" if dry_run else "LIVE (Firestore)"
    print(f"\n========================================================")
    print(f" Probit Research Ingestion (Phase 1) - Mode: {mode}")
    print(f"========================================================\n")

    storage = storage_instance or IngestionStorage(dry_run=dry_run)
    existing_records = storage.fetch_existing_records()
    print(f"[Storage] Loaded {len(existing_records)} existing research record(s).\n")

    print(f"[1/4 Discovery] Querying OpenAlex for candidates...")
    candidates = search_candidates(query=query, limit=limit)
    print(f"[1/4 Discovery] Discovered {len(candidates)} candidate paper(s).\n")

    enriched_count = 0
    duplicate_count = 0
    relevant_count = 0
    review_required_count = 0
    irrelevant_count = 0

    for idx, candidate in enumerate(candidates, start=1):
        doi = candidate.get("doi") or "NO_DOI"
        title = candidate.get("title", "Untitled")
        print(f"[{idx}/{len(candidates)}] Candidate: {title[:75]}...")
        print(f"    DOI: {doi} | OpenAlex ID: {candidate.get('openAlexId')}")

        # Step 2 & 3: Check duplicates using strict 6-step hierarchy
        dup_match = check_duplicate(candidate, existing_records)
        if dup_match:
            matched_id, reason = dup_match
            print(f"    -> DUPLICATE DETECTED: {reason}")
            print(f"    -> Duplicate of: {matched_id}")
            candidate["status"] = "duplicate"
            candidate["duplicateOf"] = matched_id
            # Also evaluate relevance for metadata completeness
            candidate = evaluate_marketing_relevance(candidate)
            doc_id = storage.save_record(candidate)
            print(f"    -> Stored duplicate record idempotently (ID: {doc_id})\n")
            duplicate_count += 1
            # Add to local existing list to prevent duplicates within the same batch
            existing_records.append(candidate)
            continue

        # Step 4: Semantic Scholar Enrichment
        print(f"    -> Enriching via Semantic Scholar...")
        candidate = enrich_record(candidate)

        # Step 5: Crossref Metadata Verification
        print(f"    -> Verifying metadata via Crossref...")
        candidate = verify_record(candidate)

        # Step 6: Deterministic Marketing-Relevance Filter (5 criteria)
        candidate["status"] = "enriched"
        candidate = evaluate_marketing_relevance(candidate)
        score = candidate.get("relevanceScore", 0.0)
        status = candidate.get("status")
        matched = candidate.get("matchedSubtopics", [])
        review_req = candidate.get("reviewRequired", False)
        ai_eligible = is_eligible_for_ai_drafting(candidate)

        print(f"    -> Relevance Score: {score:.2f} | Status: {status.upper()}")
        print(f"    -> Matched Subtopics: {matched if matched else 'None'}")
        print(f"    -> Review Required: {review_req} | AI Draft Eligible: {ai_eligible}")
        print(f"    -> Reason: {candidate.get('relevanceReason', '')[:95]}...")

        # Step 7: Idempotent save to Firestore research_records (no records deleted)
        doc_id = storage.save_record(candidate)
        print(f"    -> STORED successfully in research_records (ID: {doc_id})")
        print(f"       Journal: {candidate.get('journal')}")
        print(f"       Year: {candidate.get('publicationYear')} | Citations: {candidate.get('citationCount', 0)}")
        print(f"       Open Access: {candidate.get('openAccessUrl') or 'None detected'}\n")

        if status == "enriched":
            relevant_count += 1
        elif status == "review_required":
            review_required_count += 1
        elif status == "irrelevant":
            irrelevant_count += 1

        enriched_count += 1
        existing_records.append(candidate)

    print("--------------------------------------------------------")
    print(f"Phase 1 Ingestion Complete:")
    print(f"  Candidates Discovered:     {len(candidates)}")
    print(f"  Clearly Relevant Enriched: {relevant_count}")
    print(f"  Review Required (Border):  {review_required_count}")
    print(f"  Irrelevant Records Stored: {irrelevant_count}")
    print(f"  Duplicates Detected:       {duplicate_count}")
    print(f"  Total Processed & Stored:  {enriched_count}")
    print("--------------------------------------------------------\n")
    return len(candidates), enriched_count, duplicate_count


def main():
    parser = argparse.ArgumentParser(
        description="Probit Research Ingestion - Phase 1 CLI",
    )
    parser.add_argument(
        "--query",
        type=str,
        default="marketing consumer behavior advertising pricing decision-making",
        help="Custom search query for OpenAlex discovery",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=5,
        help="Number of candidate records to discover and process",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Execute pipeline without writing to Firestore",
    )
    parser.add_argument(
        "--status",
        action="store_true",
        help="Check database connection and configuration readiness",
    )

    args = parser.parse_args()

    if args.status:
        from tools.research_ingestion.config import get_credential_source, FIREBASE_PROJECT_ID
        ready = is_firestore_ready()
        source = get_credential_source()
        print("\n========================================================")
        print(" Probit Research Ingestion - Status Report")
        print("========================================================")
        print(f"Firebase Project:          {FIREBASE_PROJECT_ID}")
        print(f"Firestore Credentials:     {'Available & Connected' if ready else 'NOT AVAILABLE'}")
        if ready:
            print(f"Active Credential Source:  {source}")
        else:
            print("Action Needed for Live:    Provide serviceAccountKey.json or run 'firebase login'")

        if ready:
            try:
                storage = IngestionStorage(dry_run=False)
                existing = storage.fetch_existing_records()
                print(f"Target Collection:         'research_records'")
                print(f"Live Records in Firestore: {len(existing)}")
            except Exception as e:
                print(f"Firestore Read Error:      {e}")
        else:
            print("Live Mode Status:          Blocked (live mode will halt with error)")
            print("Dry-Run Mode:              Available via '--dry-run'")
        print("========================================================\n")
        return

    # Fail fast if live mode requested without credentials
    if not args.dry_run and not is_firestore_ready():
        print(
            "\n[ERROR] Cannot run in live mode because Firestore credentials are not available.\n"
            "Live mode requires valid credentials so it never silently falls back to local cache.\n"
            "Options:\n"
            "  - Run with '--dry-run' to simulate discovery and deduplication.\n"
            "  - Authenticate with 'firebase login' or place serviceAccountKey.json in tools/research_ingestion/.\n",
            file=sys.stderr,
        )
        sys.exit(1)

    run_pipeline(query=args.query, limit=args.limit, dry_run=args.dry_run)


if __name__ == "__main__":
    main()
