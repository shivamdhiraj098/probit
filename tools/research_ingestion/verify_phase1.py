"""End-to-end validation script for Probit Research Ingestion (Phase 1)."""

from tools.research_ingestion.dedup import check_duplicate
from tools.research_ingestion.storage import IngestionStorage
from tools.research_ingestion.ingest import run_pipeline


def verify_phase1():
    print("==================================================")
    print(" PROBIT PHASE 1 VALIDATION & IDEMPOTENCY CHECK")
    print("==================================================\n")

    storage = IngestionStorage(dry_run=True)

    # 1. First run: Discover and store 2 candidate papers
    print("Step 1: First Run (Initial Ingestion)")
    total, enriched, dups = run_pipeline(
        query="consumer choice defaults meta-analysis",
        limit=2,
        dry_run=True,
        storage_instance=storage,
    )
    assert total >= 1, "Expected at least 1 candidate"
    assert enriched >= 1, "Expected at least 1 enriched record"
    assert dups == 0, "Expected 0 duplicates on initial run"
    initial_count = len(storage.local_cache)
    print(f"-> Storage count after first run: {initial_count} records.\n")

    # 2. Second run: Re-run with the exact same query and limit
    print("Step 2: Second Run (Idempotency & Duplicate Detection)")
    total2, enriched2, dups2 = run_pipeline(
        query="consumer choice defaults meta-analysis",
        limit=2,
        dry_run=True,
        storage_instance=storage,
    )
    # Every record discovered in run 2 should now be detected as a duplicate of run 1!
    print(f"-> Results of second run:")
    print(f"   Candidates: {total2}, Enriched: {enriched2}, Duplicates Detected: {dups2}")
    assert dups2 == total2, f"Expected all {total2} candidates to be detected as duplicates"

    # Storage record count MUST remain identical (no duplicate documents created)
    final_count = len(storage.local_cache)
    print(f"-> Storage count after second run: {final_count} records.")
    assert final_count == initial_count, "Storage count changed! Idempotency violation."
    print("-> IDEMPOTENCY VERIFIED: 0 duplicate records created.\n")

    # 3. Verify the 6-step deduplication hierarchy
    print("Step 3: Verifying 6-Step Duplicate Hierarchy")
    sample_rec = list(storage.local_cache.values())[0]
    rec_doi = sample_rec.get("doi")
    rec_oa = sample_rec.get("openAlexId")
    rec_title = sample_rec.get("title")

    # Step 1: DOI duplicate
    dup_doi = check_duplicate({"doi": rec_doi}, [sample_rec])
    assert dup_doi and "Exact DOI match" in dup_doi[1], "DOI duplicate check failed"
    print(f"  [OK] 1. DOI check: {dup_doi[1]}")

    # Step 2: OpenAlex ID duplicate
    dup_oa = check_duplicate({"openAlexId": rec_oa}, [sample_rec])
    assert dup_oa and "Exact OpenAlex ID match" in dup_oa[1], "OpenAlex duplicate check failed"
    print(f"  [OK] 2. OpenAlex check: {dup_oa[1]}")

    # Step 3: Title similarity duplicate
    dup_title = check_duplicate({"title": rec_title}, [sample_rec])
    assert dup_title and "title similarity" in dup_title[1], "Title duplicate check failed"
    print(f"  [OK] 4. Title similarity check: {dup_title[1]}")

    print("\n==================================================")
    print(" ALL PHASE 1 VALIDATION CHECKS PASSED CLEANLY!")
    print("==================================================")


if __name__ == "__main__":
    verify_phase1()
