"""CLI interface for Probit Editorial Review & Concept Publishing (Phase 3)."""

import argparse
import json
import logging
import sys
from typing import Optional

from tools.research_ingestion.config import (
    is_firestore_ready,
    FIREBASE_PROJECT_ID,
    get_authenticated_editor_identity,
)
from tools.research_ingestion.editorial.publisher import (
    list_pending_drafts,
    get_draft_details,
    preview_concept_from_draft,
    approve_draft,
    reject_draft,
)
from tools.research_ingestion.storage import IngestionStorage

logger = logging.getLogger("probit.editorial.cli")


def print_draft_summary(draft: dict, index: Optional[int] = None):
    """Print a concise single-line summary of a concept draft."""
    prefix = f"[{index}] " if index is not None else ""
    d_id = draft.get("id") or "UNKNOWN_ID"
    title = draft.get("title") or "Untitled"
    status = draft.get("reviewStatus", "unknown").upper()
    level = draft.get("evidenceLevel", "unknown")
    conf = draft.get("confidence", 0.0)
    print(f"{prefix}{d_id}")
    print(f"    Title:          {title}")
    print(f"    Evidence Level: {level} | Confidence: {conf:.2f} | Status: {status}\n")


def print_full_draft(draft: dict):
    """Print comprehensive draft details across all facets."""
    print("=" * 64)
    print(f" CONCEPT DRAFT INSPECTION: {draft.get('id')}")
    print("=" * 64)
    print(f"Title:           {draft.get('title')}")
    print(f"Review Status:   {draft.get('reviewStatus', '').upper()}")
    print(f"Evidence Level:  {draft.get('evidenceLevel')}")
    print(f"AI Confidence:   {draft.get('confidence', 0.0):.2f}")
    print(f"Source Records:  {draft.get('sourceRecordIds')}")
    print("-" * 64)
    print("1. SUMMARY:")
    print(f"   {draft.get('summary')}")
    print("\n2. EVIDENCE SUMMARY:")
    print(f"   {draft.get('evidenceSummary')}")
    print("\n3. WHAT RESEARCH FOUND:")
    findings = draft.get("whatResearchFound") or []
    if isinstance(findings, list):
        for f in findings:
            print(f"   • {f}")
    else:
        print(f"   {findings}")
    print("\n4. HOW YOU MIGHT APPLY IT (PRACTICAL APPLICATION):")
    apps = draft.get("howYouMightApplyIt") or []
    if isinstance(apps, list):
        for a in apps:
            print(f"   • {a}")
    else:
        print(f"   {apps}")
    print("\n5. LIMITATIONS & BOUNDARY CONDITIONS:")
    limits = draft.get("limitations") or []
    if isinstance(limits, list):
        for l in limits:
            print(f"   • {l}")
    else:
        print(f"   {limits}")
    print("\n6. SOURCE PUBLICATIONS & URLS:")
    sources = draft.get("sources") or []
    for s in sources:
        authors = ", ".join(s.get("authors") or []) or "Authors"
        year = s.get("publicationYear") or "Year"
        journal = s.get("journal") or "Journal"
        url = s.get("url") or (f"https://doi.org/{s.get('doi')}" if s.get("doi") else "No URL")
        print(f"   • {s.get('title')}")
        print(f"     {authors} ({year}) — {journal}")
        print(f"     Link: {url}")
    print("=" * 64 + "\n")


def main():
    parser = argparse.ArgumentParser(
        description="Probit Editorial Review & Publishing Tool (Phase 3)",
    )
    parser.add_argument(
        "--list",
        action="store_true",
        help="List all concept drafts awaiting review",
    )
    parser.add_argument(
        "--show",
        type=str,
        metavar="DRAFT_ID",
        help="Display full details for a specific concept draft",
    )
    parser.add_argument(
        "--preview",
        type=str,
        metavar="DRAFT_ID",
        help="Display the exact published concept document without writing to Firestore",
    )
    parser.add_argument(
        "--approve",
        type=str,
        metavar="DRAFT_ID",
        help="Validate and publish a concept draft to learner-facing 'concepts'",
    )
    parser.add_argument(
        "--reject",
        type=str,
        metavar="DRAFT_ID",
        help="Reject a concept draft with a documented reason",
    )
    parser.add_argument(
        "--reason",
        type=str,
        default="Does not meet Probit empirical evidence standards",
        help="Rejection rationale (required when --reject is used)",
    )
    parser.add_argument(
        "--reviewer",
        type=str,
        default=None,
        help="Editor identity/email executing review (must match authenticated account or protected env)",
    )
    parser.add_argument(
        "--set-today",
        action="store_true",
        help="Update app_config/today to make the approved concept active immediately",
    )
    parser.add_argument(
        "--verify",
        type=str,
        metavar="DRAFT_ID",
        help="Run automated two-stage 5-gate verification pass on a draft",
    )
    parser.add_argument(
        "--auto-publish",
        action="store_true",
        help="Automatically publish if all 5 verification gates pass with confidence >= 0.90",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Execute review operations using simulated local cache",
    )
    parser.add_argument(
        "--status",
        action="store_true",
        help="Report status of drafts, published concepts, and today's lesson",
    )

    args = parser.parse_args()

    # Fail fast if live mode requested without credentials
    if not args.dry_run and not is_firestore_ready():
        print("\nERROR: Cannot run editorial actions without Firestore credentials.", file=sys.stderr)
        print("Run 'firebase login' or use '--dry-run' for offline testing.\n", file=sys.stderr)
        sys.exit(1)

    storage = IngestionStorage(dry_run=args.dry_run)

    # If dry-run mode and Firestore is available, pre-populate target draft into mock cache
    if args.dry_run and is_firestore_ready():
        target_id = args.show or args.preview or args.approve or args.reject or args.verify
        if target_id and not storage.fetch_draft(target_id):
            live_storage = IngestionStorage(dry_run=False)
            live_draft = live_storage.fetch_draft(target_id)
            if live_draft:
                storage.save_draft(live_draft)
                for rid in live_draft.get("sourceRecordIds") or []:
                    rec = live_storage.fetch_record(rid)
                    if rec:
                        storage.save_record(rec)

    if args.status:
        print("\n========================================================")
        print(" Probit Editorial & Publishing - Status Report")
        print("========================================================")
        print(f"Firebase Project:           {FIREBASE_PROJECT_ID}")
        print(f"Mode:                       {'DRY-RUN (Simulated)' if args.dry_run else 'LIVE (Firestore)'}")
        all_drafts = storage.fetch_existing_drafts()
        pending = [d for d in all_drafts if d.get("reviewStatus") in ["ready_for_review", "needs_review"]]
        approved = [d for d in all_drafts if d.get("reviewStatus") == "approved"]
        rejected = [d for d in all_drafts if d.get("reviewStatus") == "rejected"]
        published = storage.fetch_all_published_concepts()
        today_id = storage.get_today_concept_id()
        print(f"Pending Drafts in Queue:    {len(pending)}")
        print(f"  - Ready for Review:       {sum(1 for d in pending if d.get('reviewStatus') == 'ready_for_review')}")
        print(f"  - Needs Review:           {sum(1 for d in pending if d.get('reviewStatus') == 'needs_review')}")
        print(f"Approved Drafts:            {len(approved)}")
        print(f"Rejected Drafts:            {len(rejected)}")
        print(f"Published Concepts Count:   {len(published)}")
        print(f"Today's Configured Concept: {today_id or 'None (using fallback)'}")
        print("========================================================\n")
        return

    if args.list:
        pending = list_pending_drafts(storage)
        print("\n========================================================")
        print(f" PENDING CONCEPT DRAFTS AWAITING REVIEW ({len(pending)})")
        print("========================================================\n")
        if not pending:
            print("No drafts currently awaiting review.\n")
            return
        for idx, d in enumerate(pending, start=1):
            print_draft_summary(d, index=idx)
        return

    if args.show:
        draft = get_draft_details(storage, args.show)
        if not draft:
            print(f"\nERROR: Draft '{args.show}' not found.\n", file=sys.stderr)
            sys.exit(1)
        print_full_draft(draft)
        return

    if args.preview:
        try:
            resolved_identity = get_authenticated_editor_identity(
                requested_reviewer=args.reviewer,
                allow_mock=True,
            )
            concept = preview_concept_from_draft(
                storage=storage,
                draft_id=args.preview,
                reviewer=resolved_identity,
            )
            print("\n" + "=" * 64)
            print(" DRY-RUN PUBLISHED CONCEPT PREVIEW")
            print("=" * 64)
            print("Target Collection:   concepts")
            print(f"Document ID:         {concept.get('id')}")
            print(f"Title:               {concept.get('title')}")
            print(f"Reviewer:            {concept.get('approvedBy')}")
            print(f"Reviewed On:         {concept.get('reviewedOn')}")
            print("-" * 64)
            print("EXACT FIRESTORE PAYLOAD (JSON):")
            print(json.dumps(concept, indent=2, ensure_ascii=False))
            print("=" * 64)
            print("[Dry-run preview: Zero writes committed to Firestore]\n")
        except Exception as exc:
            print(f"\nERROR: Failed to generate preview for '{args.preview}': {exc}\n", file=sys.stderr)
            sys.exit(1)
        return

    if args.verify:
        from tools.research_ingestion.verification.pipeline import verify_and_evaluate_draft
        try:
            eval_result = verify_and_evaluate_draft(
                storage=storage,
                draft_id=args.verify,
                auto_publish=args.auto_publish,
                force_deterministic_grounding=args.dry_run,
            )
            print("\n" + "=" * 64)
            print(" AUTOMATED TWO-STAGE VERIFICATION PASS RESULTS")
            print(" (Audits source consistency & grounding; does not claim universal truth)")
            print("=" * 64)
            print(f"Draft ID:              {args.verify}")
            print(f"Overall Status:        {'PASSED (ELIGIBLE)' if eval_result.passed else 'FAILED / QUARANTINED'}")
            print(f"Composite Confidence: {eval_result.compositeConfidence:.2f} (Threshold: 0.90)")
            print(f"Auto-Published:        {eval_result.autoPublished}")
            if eval_result.publishedConceptId:
                print(f"Published Concept ID:  {eval_result.publishedConceptId}")
                print(f"Review Status:         AUTO_PUBLISHED")
                print(f"Approved By:           automated_verifier_v1")
                print(f"Today's Lesson:        UNTOUCHED (app_config/today isolated)")

            print("-" * 64)
            print("GATES BREAKDOWN:")
            for gate, state in eval_result.gatesPassed.items():
                print(f"  • {gate.replace('_', ' ').title():<28}: {'PASS' if state else 'FAIL'}")
            if eval_result.failureReasons:
                print("\nFAILURE / QUARANTINE REASONS:")
                for r in eval_result.failureReasons:
                    print(f"  ! {r}")
            print("=" * 64 + "\n")
        except Exception as exc:
            print(f"\nERROR: Verification failed on draft '{args.verify}': {exc}\n", file=sys.stderr)
            sys.exit(1)
        return

    if args.approve:
        try:
            resolved_reviewer = get_authenticated_editor_identity(
                requested_reviewer=args.reviewer,
                allow_mock=args.dry_run,
            )

            # In dry-run mode, display the exact concept document preview first
            if args.dry_run:
                preview_doc = preview_concept_from_draft(
                    storage=storage,
                    draft_id=args.approve,
                    reviewer=resolved_reviewer,
                )
                print("\n" + "=" * 64)
                print(" DRY-RUN APPROVAL PREVIEW")
                print("=" * 64)
                print(f"Target Collection:   concepts")
                print(f"Document ID:         {preview_doc.get('id')}")
                print("-" * 64)
                print(json.dumps(preview_doc, indent=2, ensure_ascii=False))
                print("=" * 64)
                print("[Dry-run: Schema verified. Zero writes committed to live Firestore.]\n")

            concept_id, concept = approve_draft(
                storage=storage,
                draft_id=args.approve,
                reviewer=resolved_reviewer,
                set_today=args.set_today,
            )
            print("\n" + "=" * 60)
            print(" DRAFT APPROVED & PUBLISHED SUCCESSFULLY" if not args.dry_run else " DRAFT APPROVED (DRY-RUN)")
            print("=" * 60)
            print(f"Published Concept ID:  {concept_id}")
            print(f"Title:                 {concept.get('title')}")
            print(f"Reviewer:              {concept.get('approvedBy')}")
            print(f"Reviewed On:           {concept.get('reviewedOn')}")
            print(f"Evidence Level:        {concept.get('evidenceLevel')}")
            print(f"Target Collection:     'concepts'")
            if args.set_today:
                print(f"Today's Active Lesson: UPDATED (app_config/today -> {concept_id})")
            print("=" * 60 + "\n")
        except Exception as exc:
            print(f"\nERROR: Failed to approve draft '{args.approve}': {exc}\n", file=sys.stderr)
            sys.exit(1)
        return

    if args.reject:
        try:
            resolved_reviewer = get_authenticated_editor_identity(
                requested_reviewer=args.reviewer,
                allow_mock=args.dry_run,
            )
            rejected = reject_draft(
                storage=storage,
                draft_id=args.reject,
                reviewer=resolved_reviewer,
                reason=args.reason,
            )
            print("\n" + "=" * 60)
            print(" DRAFT REJECTED" if not args.dry_run else " DRAFT REJECTED (DRY-RUN)")
            print("=" * 60)
            print(f"Draft ID:        {rejected.get('id')}")
            print(f"Title:           {rejected.get('title')}")
            print(f"Reviewer:        {rejected.get('rejectedBy')}")
            print(f"Reason:          {rejected.get('rejectionReason')}")
            print(f"Learner Status:  UNTOUCHED (Zero writes to 'concepts')")
            print("=" * 60 + "\n")
        except Exception as exc:
            print(f"\nERROR: Failed to reject draft '{args.reject}': {exc}\n", file=sys.stderr)
            sys.exit(1)
        return

    parser.print_help()


if __name__ == "__main__":
    main()
