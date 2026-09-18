"""Unit tests verifying Daily Concept Rotation logic, safety gates, and telemetry."""

import unittest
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
            "status": "published",
            "reviewStatus": "auto_published",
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
            "status": "published",
            "reviewStatus": "approved",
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
            "status": "published",
            "reviewStatus": "approved",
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


if __name__ == "__main__":
    unittest.main()
