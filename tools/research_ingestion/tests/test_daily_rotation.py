"""Unit tests verifying Daily Concept Rotation logic, safety gates, and telemetry."""

import unittest
from unittest.mock import patch
from datetime import datetime, timezone
from typing import Any, Dict

from tools.research_ingestion.daily_rotation import (
    is_concept_eligible,
    rank_eligible_concepts,
    rotate_daily_concept,
    parse_args,
    DailyRotationResult,
)
from tools.research_ingestion.storage import IngestionStorage


class TestDailyRotation(unittest.TestCase):
    """Test suite for daily concept rotation engine."""

    def setUp(self):
        """Set up in-memory mock storage with test published concepts."""
        self.storage = IngestionStorage(dry_run=True)

        # Baseline concepts
        self.concept_meta = {
            "id": "concept_meta_analysis",
            "title": "Meta-Analysis of Relationship Marketing",
            "summary": "Comprehensive synthesis of relationship marketing effectiveness.",
            "takeaway": "Focus marketing budgets on individual key champions rather than broad accounts.",
            "status": "published",
            "reviewStatus": "auto_published",
            "approvedBy": "automated_verifier_v1",
            "evidenceLevel": "meta_analysis",
            "citationCount": 3200,
            "compositeConfidence": 0.96,
            "sources": [
                {"title": "Meta-Analysis Study", "url": "https://doi.org/10.1509/jmkg.70.4.136", "doi": "10.1509/jmkg.70.4.136"}
            ],
        }
        self.concept_exp = {
            "id": "concept_experiment",
            "title": "Randomized Pricing Experiment in Consumer Choice",
            "summary": "Field experiment on anchor pricing and behavioral framing.",
            "takeaway": "Anchor prices create enduring reference points in purchase decisions.",
            "status": "published",
            "reviewStatus": "approved",
            "approvedBy": "editor@probit.app",
            "approvedAt": "2026-09-18T00:00:00Z",
            "evidenceLevel": "randomized_experiment",
            "citationCount": 1100,
            "compositeConfidence": 0.94,
            "sources": [
                {"title": "Pricing Field Study", "url": "https://doi.org/10.1086/209080", "doi": "10.1086/209080"}
            ],
        }
        self.concept_obs = {
            "id": "concept_observational",
            "title": "Observational Study on Brand Trust Across Generations",
            "summary": "Longitudinal survey on generational brand trust patterns.",
            "takeaway": "Generational brand trust requires differentiated communication channels.",
            "status": "published",
            "reviewStatus": "approved",
            "approvedBy": "editor@probit.app",
            "approvedAt": "2026-09-18T00:00:00Z",
            "evidenceLevel": "observational",
            "citationCount": 450,
            "compositeConfidence": 0.91,
            "sources": [
                {"title": "Survey Data", "url": "https://doi.org/10.1007/s11747-014-0403-8", "doi": "10.1007/s11747-014-0403-8"}
            ],
        }

        # Store baseline concepts in mock published cache
        self.storage.published_concepts_cache["concept_meta_analysis"] = self.concept_meta
        self.storage.published_concepts_cache["concept_experiment"] = self.concept_exp
        self.storage.published_concepts_cache["concept_observational"] = self.concept_obs

        # Set initial Today concept
        self.storage.set_today_concept("concept_observational")

    def test_daily_selection_highest_evidence(self):
        """Phase 6.1: Rotation selects the highest-evidence eligible concept when fresh."""
        result = rotate_daily_concept(
            storage=self.storage,
            target_date="2026-09-18",
            dry_run=False,
        )

        self.assertEqual(result.status, "rotated")
        self.assertTrue(result.todayUpdated)
        # concept_meta_analysis has evidenceLevel='meta_analysis' (weight 40 vs 20/10)
        self.assertEqual(result.selectedConceptId, "concept_meta_analysis")
        self.assertIn("Fresh candidate", result.selectionReason)

        # Confirm Firestore app_config/today reflects new selection
        today_config = self.storage.get_today_config()
        self.assertEqual(today_config.get("conceptId"), "concept_meta_analysis")
        self.assertEqual(today_config.get("rotationDate"), "2026-09-18")
        self.assertEqual(len(today_config.get("recentRotationHistory", [])), 1)

    def test_same_day_idempotency(self):
        """Phase 6.2: Re-running on the same calendar day makes zero writes and skips safely."""
        # 1. First run on 2026-09-18
        res1 = rotate_daily_concept(
            storage=self.storage,
            target_date="2026-09-18",
            dry_run=False,
        )
        self.assertEqual(res1.status, "rotated")
        self.assertTrue(res1.todayUpdated)

        # 2. Immediate second run on the same date
        res2 = rotate_daily_concept(
            storage=self.storage,
            target_date="2026-09-18",
            dry_run=False,
        )
        self.assertEqual(res2.status, "skipped_already_rotated")
        self.assertFalse(res2.todayUpdated)
        self.assertIn("already been rotated", res2.selectionReason)
        self.assertEqual(res2.selectedConceptId, "concept_meta_analysis")

    def test_force_flag_bypasses_same_day_check(self):
        """Phase 6.3: Force flag permits manual re-rotation on the same day."""
        rotate_daily_concept(storage=self.storage, target_date="2026-09-18", dry_run=False)

        res_force = rotate_daily_concept(
            storage=self.storage,
            target_date="2026-09-18",
            dry_run=False,
            force=True,
        )
        self.assertEqual(res_force.status, "rotated")
        self.assertTrue(res_force.todayUpdated)

    def test_recent_concept_avoidance(self):
        """Phase 6.4: Recently featured concepts are avoided in favor of fresh candidates."""
        # Seed history where concept_meta_analysis was featured yesterday
        self.storage.update_today_rotation(
            concept_id="concept_meta_analysis",
            rotation_date="2026-09-17",
            selection_reason="Yesterday's selection",
            recent_history=[{"conceptId": "concept_meta_analysis", "rotationDate": "2026-09-17"}],
        )

        # Run rotation for today
        result = rotate_daily_concept(
            storage=self.storage,
            target_date="2026-09-18",
            dry_run=False,
        )

        self.assertEqual(result.status, "rotated")
        # concept_meta is in history, so concept_experiment should be chosen as best fresh candidate
        self.assertEqual(result.selectedConceptId, "concept_experiment")
        self.assertIn("Fresh candidate", result.selectionReason)

    def test_quarantined_and_draft_concept_exclusion(self):
        """Phase 6.5: Quarantined, failed, or draft concepts are strictly excluded from rotation."""
        # Add invalid concepts to the cache
        self.storage.published_concepts_cache["quarantined_concept"] = {
            "id": "quarantined_concept",
            "title": "Quarantined Concept",
            "summary": "Summary",
            "status": "published",
            "reviewStatus": "auto_published",
            "quarantined": True,
            "sources": [{"title": "Source", "url": "https://doi.org/10.123/456"}],
        }
        self.storage.published_concepts_cache["unapproved_draft"] = {
            "id": "unapproved_draft",
            "title": "Draft in Concepts",
            "summary": "Summary",
            "status": "draft",
            "reviewStatus": "needs_review",
            "sources": [{"title": "Source", "url": "https://doi.org/10.123/456"}],
        }
        self.storage.published_concepts_cache["failed_concept"] = {
            "id": "failed_concept",
            "title": "Failed Concept",
            "summary": "Summary",
            "status": "published",
            "reviewStatus": "approved",
            "failed": True,
            "rejectionReasons": ["Data conflict"],
            "sources": [{"title": "Source", "url": "https://doi.org/10.123/456"}],
        }

        # Validate eligibility filter directly
        q_ok, q_reason = is_concept_eligible(self.storage.published_concepts_cache["quarantined_concept"])
        self.assertFalse(q_ok)
        self.assertIn("quarantined", q_reason)

        d_ok, d_reason = is_concept_eligible(self.storage.published_concepts_cache["unapproved_draft"])
        self.assertFalse(d_ok)

        f_ok, f_reason = is_concept_eligible(self.storage.published_concepts_cache["failed_concept"])
        self.assertFalse(f_ok)
        self.assertIn("failure", f_reason)

    def test_no_eligible_concept_fallback(self):
        """Phase 6.6: If no eligible concepts exist, existing Today concept is kept unchanged."""
        # Clear all concepts
        self.storage.published_concepts_cache.clear()
        self.storage.set_today_concept("fallback_existing_concept")

        result = rotate_daily_concept(
            storage=self.storage,
            target_date="2026-09-18",
            dry_run=False,
        )

        self.assertEqual(result.status, "skipped_no_eligible")
        self.assertFalse(result.todayUpdated)
        self.assertEqual(result.selectedConceptId, "fallback_existing_concept")
        self.assertIn("No eligible published concepts", result.selectionReason)

    def test_dry_run_mode_makes_zero_writes(self):
        """Phase 6.7: Dry-run calculates selection but leaves Firestore app_config/today unchanged."""
        self.storage.set_today_concept("concept_observational")

        result = rotate_daily_concept(
            storage=self.storage,
            target_date="2026-09-18",
            dry_run=True,
        )

        self.assertEqual(result.status, "rotated")
        self.assertEqual(result.mode, "dry_run")
        self.assertFalse(result.todayUpdated)
        self.assertEqual(result.selectedConceptId, "concept_meta_analysis")

        # Confirm app_config/today in cache was NOT updated to concept_meta_analysis
        today_config = self.storage.get_today_config()
        self.assertEqual(today_config.get("conceptId"), "concept_observational")

    def test_learner_progress_preservation(self):
        """Phase 6.8: Daily rotation never modifies the 'users' collection."""
        result = rotate_daily_concept(
            storage=self.storage,
            target_date="2026-09-18",
            dry_run=False,
        )
        self.assertTrue(result.learnerProgressPreserved)

    def test_fifo_cycling_when_all_concepts_seen(self):
        """Phase 6.9: When all eligible concepts are in history, cycles least recently seen (FIFO)."""
        # History order: concept_meta (oldest), concept_exp (middle), concept_obs (newest)
        history = [
            {"conceptId": "concept_meta_analysis", "rotationDate": "2026-09-15"},
            {"conceptId": "concept_experiment", "rotationDate": "2026-09-16"},
            {"conceptId": "concept_observational", "rotationDate": "2026-09-17"},
        ]
        self.storage.update_today_rotation(
            concept_id="concept_observational",
            rotation_date="2026-09-17",
            selection_reason="Previous run",
            recent_history=history,
        )

        result = rotate_daily_concept(
            storage=self.storage,
            target_date="2026-09-18",
            dry_run=False,
        )

        self.assertEqual(result.status, "rotated")
        # concept_meta_analysis was featured 3 days ago (oldest in history), so FIFO selects it
        self.assertEqual(result.selectedConceptId, "concept_meta_analysis")
        self.assertIn("FIFO cycle", result.selectionReason)

    def test_cli_argument_parsing(self):
        """Phase 6.10: CLI arguments parse dry-run, force, date, and json correctly."""
        args_default = parse_args([])
        self.assertFalse(args_default.dry_run)
        self.assertFalse(args_default.force)
        self.assertIsNone(args_default.date)
        self.assertFalse(args_default.json)

        args_custom = parse_args(["--dry-run", "--force", "--date", "2026-10-01", "--json"])
        self.assertTrue(args_custom.dry_run)
        self.assertTrue(args_custom.force)
        self.assertEqual(args_custom.date, "2026-10-01")
        self.assertTrue(args_custom.json)

    def test_human_approved_concept_without_review_status_accepted(self):
        """Safeguard 3: Existing human-approved concept without reviewStatus is accepted."""
        concept = {
            "id": "concept_doi_10_1086_209080",
            "title": "Consumer Expertise and Experience Are Not the Same",
            "summary": "Synthesizes 5 cognitive dimensions distinguishing expertise from experience.",
            "takeaway": "Design distinct communication strategies for experienced versus expert users.",
            "status": "published",
            "reviewStatus": None,
            "approvedBy": "shivamdhiraj32@gmail.com",
            "approvedAt": "2026-09-12T10:45:00.000000+00:00",
            "sources": [
                {"title": "Dimensions of Consumer Expertise", "url": "https://doi.org/10.1086/209080"}
            ],
        }
        eligible, reason = is_concept_eligible(concept)
        self.assertTrue(eligible, f"Expected concept to be eligible, but rejected: {reason}")
        self.assertIsNone(reason)

    def test_automated_concept_low_confidence_rejected(self):
        """Safeguard 5: Automated concepts with composite confidence < 0.90 are rejected."""
        concept = {
            "id": "concept_low_conf",
            "title": "Low Confidence Study",
            "summary": "This study has insufficient statistical grounding.",
            "takeaway": "Do not implement ungrounded findings.",
            "status": "published",
            "reviewStatus": "auto_published",
            "approvedBy": "automated_verifier_v1",
            "compositeConfidence": 0.88,
            "sources": [
                {"title": "Study", "url": "https://doi.org/10.1234/test"}
            ],
        }
        eligible, reason = is_concept_eligible(concept)
        self.assertFalse(eligible)
        self.assertIn("below threshold", reason)

    def test_automated_concept_wrong_approver_rejected(self):
        """Safeguard 5: Automated concepts must have approvedBy='automated_verifier_v1'."""
        concept = {
            "id": "concept_spoofed_auto",
            "title": "Spoofed Auto Concept",
            "summary": "Summary text with sufficient length.",
            "takeaway": "Takeaway sentence for professionals.",
            "status": "published",
            "reviewStatus": "auto_published",
            "approvedBy": "unauthorized_user",
            "sources": [
                {"title": "Study", "url": "https://doi.org/10.1234/test"}
            ],
        }
        eligible, reason = is_concept_eligible(concept)
        self.assertFalse(eligible)
        self.assertIn("Invalid approval provenance", reason)

    def test_concept_missing_takeaway_rejected(self):
        """Safeguard 4: Every eligible concept must have a non-empty takeaway."""
        concept = dict(self.concept_meta)
        concept["takeaway"] = ""
        eligible, reason = is_concept_eligible(concept)
        self.assertFalse(eligible)
        self.assertEqual(reason, "Concept has empty or missing takeaway")

        del concept["takeaway"]
        eligible, reason = is_concept_eligible(concept)
        self.assertFalse(eligible)
        self.assertEqual(reason, "Concept has empty or missing takeaway")

    def test_concept_invalid_source_url_rejected(self):
        """Safeguard 4: Sources must contain a valid HTTP/HTTPS URL."""
        concept = dict(self.concept_meta)
        concept["sources"] = [
            {"title": "Paper Without URL", "doi": "10.1234/nourl", "url": ""}
        ]
        eligible, reason = is_concept_eligible(concept)
        self.assertFalse(eligible)
        self.assertIn("valid HTTP/HTTPS URL", reason)

    def test_seed_concept_without_publication_metadata_rejected(self):
        """Safeguard 6: Seed concept is excluded until it has valid publication & provenance metadata."""
        seed_concept = {
            "id": "default-options-shape-choice",
            "title": "Defaults shape decisions",
            "summary": "Defaults can be powerful.",
            "takeaway": "Defaults preserve real choice.",
            "status": None,
            "reviewStatus": None,
            "approvedBy": None,
            "sources": [
                {"title": "Study", "url": "https://example.com/study.pdf"}
            ],
        }
        eligible, reason = is_concept_eligible(seed_concept)
        self.assertFalse(eligible)
        self.assertIn("Invalid status", reason)

    @patch("tools.research_ingestion.daily_rotation.is_firestore_ready", return_value=False)
    def test_dry_run_fails_fast_when_credentials_unavailable(self, mock_ready):
        """Safeguard 2: When credentials are unavailable, dry-run fails fast without silent empty cache."""
        with self.assertRaises(RuntimeError) as ctx:
            rotate_daily_concept(storage=None, dry_run=True)
        self.assertIn("CRITICAL: Firestore credentials unavailable", str(ctx.exception))

    def test_target_date_blank_uses_utc_today(self):
        """Target-Date Test 1: Blank or None target_date defaults to current UTC date."""
        today_utc = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        result_none = rotate_daily_concept(storage=self.storage, target_date=None, dry_run=True, force=True)
        self.assertEqual(result_none.rotationDate, today_utc)

        result_blank = rotate_daily_concept(storage=self.storage, target_date="", dry_run=True, force=True)
        self.assertEqual(result_blank.rotationDate, today_utc)

        result_spaces = rotate_daily_concept(storage=self.storage, target_date="   ", dry_run=True, force=True)
        self.assertEqual(result_spaces.rotationDate, today_utc)

    def test_target_date_valid_format_accepted(self):
        """Target-Date Test 2: Valid YYYY-MM-DD format is accepted and used as rotationDate."""
        result = rotate_daily_concept(storage=self.storage, target_date="2026-10-15", dry_run=True)
        self.assertEqual(result.rotationDate, "2026-10-15")

    def test_target_date_invalid_format_raises_value_error(self):
        """Target-Date Test 3: Malformed or impossible dates raise ValueError fail-fast."""
        invalid_dates = ["2026/10/15", "15-10-2026", "bad-date", "2026-02-30", "2026-13-01", "not-a-date"]
        for bad_date in invalid_dates:
            with self.subTest(bad_date=bad_date):
                with self.assertRaises(ValueError) as ctx:
                    rotate_daily_concept(storage=self.storage, target_date=bad_date, dry_run=True)
                self.assertIn("Invalid target_date format", str(ctx.exception))

    def test_target_date_dry_run_commits_zero_writes(self):
        """Target-Date Test 4: Dry-run with target_date evaluates candidate but commits zero writes."""
        initial_today = self.storage.get_today_config()
        result = rotate_daily_concept(storage=self.storage, target_date="2026-11-01", dry_run=True)
        self.assertEqual(result.status, "rotated")
        self.assertEqual(result.rotationDate, "2026-11-01")
        self.assertFalse(result.todayUpdated)

        current_today = self.storage.get_today_config()
        self.assertEqual(current_today.get("conceptId"), initial_today.get("conceptId"))
        self.assertNotEqual(current_today.get("rotationDate"), "2026-11-01")

    def test_target_date_live_commits_rotation(self):
        """Target-Date Test 5: Live run with target_date commits rotation to app_config/today."""
        result = rotate_daily_concept(storage=self.storage, target_date="2026-11-01", dry_run=False)
        self.assertEqual(result.status, "rotated")
        self.assertEqual(result.rotationDate, "2026-11-01")
        self.assertTrue(result.todayUpdated)

        current_today = self.storage.get_today_config()
        self.assertEqual(current_today.get("rotationDate"), "2026-11-01")
        self.assertEqual(current_today.get("conceptId"), result.selectedConceptId)

    def test_target_date_same_day_idempotency(self):
        """Target-Date Test 6: Second run on same target_date triggers idempotent skip with zero writes."""
        res1 = rotate_daily_concept(storage=self.storage, target_date="2026-11-05", dry_run=False)
        self.assertEqual(res1.status, "rotated")
        self.assertTrue(res1.todayUpdated)

        # Re-run for identical date without force
        res2 = rotate_daily_concept(storage=self.storage, target_date="2026-11-05", dry_run=False, force=False)
        self.assertEqual(res2.status, "skipped_already_rotated")
        self.assertFalse(res2.todayUpdated)
        self.assertIn("already been rotated", res2.selectionReason)



if __name__ == "__main__":
    unittest.main()
