"""Unit tests for Phase 5 weekly automated ingestion, drafting, and verification pipeline."""

import json
from unittest.mock import patch, MagicMock
import unittest

from tools.research_ingestion.storage import IngestionStorage
from tools.research_ingestion.weekly_pipeline import (
    run_weekly_pipeline,
    WeeklyPipelineSummary,
    parse_args,
)


class TestWeeklyPipeline(unittest.TestCase):
    """Test suite verifying weekly pipeline execution, safety gates, and telemetry."""

    def setUp(self):
        """Set up in-memory mock storage and standard candidate fixtures."""
        self.storage = IngestionStorage(dry_run=True)
        self.storage.set_today_concept("concept_doi_10_1086_209080")

        self.sample_candidates = [
            {
                "id": "oa_w12345",
                "doi": "10.1509/jmkg.70.4.136",
                "openAlexId": "https://openalex.org/W12345",
                "title": "Factors Influencing the Effectiveness of Relationship Marketing: A Meta-Analysis",
                "abstract": (
                    "Relationship marketing has emerged as one of the dominant mantras in business strategy circles. "
                    "We synthesize empirical research in a meta-analytic framework across multiple prior investigations. "
                    "Objective performance is influenced most by relationship quality and least by commitment alone. "
                    "Relationship marketing is more effective when relationships are critical to customers."
                ),
                "journal": "Journal of Marketing",
                "publicationYear": 2006,
                "studyType": "meta_analysis",
                "topics": ["Marketing strategy", "Digital marketing"],
                "authors": ["Robert W. Palmatier", "Rajiv P. Dant", "Dhruv Grewal"],
            },
            {
                "id": "oa_w67890",
                "doi": "10.1086/209080",
                "openAlexId": "https://openalex.org/W67890",
                "title": "Dimensions of Consumer Expertise",
                "abstract": "We investigate cognitive dimensions of consumer expertise across multiple cohorts.",
                "journal": "Journal of Consumer Research",
                "publicationYear": 1987,
                "studyType": "observational",
                "topics": ["Consumer behaviour", "Branding"],
                "authors": ["Joseph W. Alba", "J. Wesley Hutchinson"],
            },
        ]

    @patch("tools.research_ingestion.weekly_pipeline.search_candidates")
    @patch("tools.research_ingestion.weekly_pipeline.enrich_record")
    @patch("tools.research_ingestion.weekly_pipeline.verify_record")
    def test_weekly_pipeline_end_to_end_dry_run(self, mock_verify, mock_enrich, mock_search):
        """Phase 5.1: End-to-end dry-run execution generates drafts, runs verification, and isolates today pointer."""
        mock_search.return_value = self.sample_candidates
        mock_enrich.side_effect = lambda r: {**r, "citationCount": 3150}
        mock_verify.side_effect = lambda r: {**r, "crossrefVerified": True, "publisher": "SAGE Publications"}

        summary = run_weekly_pipeline(
            limit=2,
            dry_run=True,
            auto_publish=True,
            storage_instance=self.storage,
        )

        self.assertTrue(summary.success)
        self.assertEqual(summary.mode, "dry_run")
        self.assertEqual(summary.candidatesDiscovered, 2)
        self.assertEqual(summary.candidatesEnriched, 2)
        self.assertEqual(summary.eligibleForDrafting, 2)
        self.assertGreaterEqual(summary.draftsGenerated, 1)
        self.assertTrue(summary.todayConfigUntouched)
        self.assertFalse(summary.mockAiUsedInLiveMode)

        # Baseline app_config/today must remain strictly intact
        self.assertEqual(self.storage.get_today_concept_id(), "concept_doi_10_1086_209080")

    @patch("tools.research_ingestion.weekly_pipeline.search_candidates")
    @patch("tools.research_ingestion.weekly_pipeline.enrich_record")
    @patch("tools.research_ingestion.weekly_pipeline.verify_record")
    def test_weekly_pipeline_skips_finalized_drafts(self, mock_verify, mock_enrich, mock_search):
        """Phase 5.2: Safeguard 4 - Drafts already marked auto_published or approved are never reprocessed."""
        mock_search.return_value = self.sample_candidates[:1]
        mock_enrich.side_effect = lambda r: r
        mock_verify.side_effect = lambda r: r

        # Seed an existing finalized draft
        target_rec = self.sample_candidates[0]
        finalized_draft_id = f"draft_single_doi_10_1509_jmkg_70_4_136"
        self.storage.save_draft({
            "id": finalized_draft_id,
            "title": target_rec["title"],
            "summary": "Existing published synthesis paragraph.",
            "whatResearchFound": ["Finding 1"],
            "howYouMightApplyIt": ["Application 1"],
            "limitations": ["Limitation 1"],
            "sources": [{"title": target_rec["title"], "doi": target_rec["doi"]}],
            "sourceRecordIds": [target_rec["id"]],
            "reviewStatus": "auto_published",
            "publishedConceptId": "concept_doi_10_1509_jmkg_70_4_136",
        })

        summary = run_weekly_pipeline(
            limit=1,
            dry_run=True,
            auto_publish=True,
            storage_instance=self.storage,
        )

        self.assertTrue(summary.success)
        self.assertEqual(summary.draftsGenerated, 0)
        self.assertEqual(summary.skippedFinalizedCount, 1)

    def test_weekly_pipeline_fails_closed_in_live_mode_without_credentials(self):
        """Phase 5.3: Live mode strictly fails closed when GEMINI_API_KEY is missing (no mock AI)."""
        with patch.dict("os.environ", {"GEMINI_API_KEY": "", "GOOGLE_API_KEY": ""}):
            summary = run_weekly_pipeline(
                limit=1,
                dry_run=False,
                auto_publish=True,
                storage_instance=self.storage,
            )

            self.assertFalse(summary.success)
            self.assertEqual(summary.mode, "live")
            self.assertFalse(summary.mockAiUsedInLiveMode)
            self.assertTrue(any("GEMINI_API_KEY" in err for err in summary.errors))
            self.assertEqual(summary.draftsGenerated, 0)
            self.assertEqual(summary.autoPublishedCount, 0)

    @patch("tools.research_ingestion.weekly_pipeline.search_candidates")
    @patch("tools.research_ingestion.weekly_pipeline.enrich_record")
    @patch("tools.research_ingestion.weekly_pipeline.verify_record")
    def test_weekly_pipeline_preserves_today_config_strictly(self, mock_verify, mock_enrich, mock_search):
        """Phase 5.4: Automated publishing never modifies app_config/today."""
        mock_search.return_value = self.sample_candidates
        mock_enrich.side_effect = lambda r: r
        mock_verify.side_effect = lambda r: r

        baseline_today = "concept_doi_10_1086_209080"
        self.storage.set_today_concept(baseline_today)

        summary = run_weekly_pipeline(
            limit=2,
            dry_run=True,
            auto_publish=True,
            storage_instance=self.storage,
        )

        self.assertTrue(summary.todayConfigUntouched)
        self.assertEqual(self.storage.get_today_concept_id(), baseline_today)

    def test_weekly_pipeline_machine_readable_summary_schema(self):
        """Phase 5.5: WeeklyPipelineSummary exports valid, complete machine-readable telemetry JSON."""
        summary = WeeklyPipelineSummary(
            runId="weekly_test_123",
            mode="dry_run",
            candidatesDiscovered=5,
            candidatesEnriched=4,
            duplicatesDetected=1,
            recordsPersisted=4,
            eligibleForDrafting=2,
            borderlineOrIrrelevant=2,
            draftsGenerated=2,
            autoPublishedCount=1,
            quarantinedCount=1,
            skippedFinalizedCount=0,
            publishedConceptIds=["concept_1"],
            quarantinedDraftIds=["draft_2"],
            todayConfigUntouched=True,
            mockAiUsedInLiveMode=False,
            success=True,
        )

        json_str = summary.model_dump_json()
        parsed = json.loads(json_str)

        self.assertEqual(parsed["runId"], "weekly_test_123")
        self.assertEqual(parsed["autoPublishedCount"], 1)
        self.assertEqual(parsed["publishedConceptIds"], ["concept_1"])
        self.assertTrue(parsed["todayConfigUntouched"])
        self.assertFalse(parsed["mockAiUsedInLiveMode"])

    def test_argument_parsing_auto_publish_flags(self):
        """Phase 5.6: CLI argument parsing defaults auto_publish to True and respects overrides."""
        # 1. Default invocation (no flags) -> auto_publish is True
        args_default = parse_args([])
        self.assertTrue(args_default.auto_publish)
        self.assertEqual(args_default.limit, 12)
        self.assertEqual(args_default.pool_size, 6)
        self.assertTrue(args_default.refresh_pool)
        self.assertFalse(args_default.dry_run)
        self.assertFalse(args_default.json)

        # 2. Explicit --auto-publish flag -> auto_publish is True
        args_explicit = parse_args(["--auto-publish", "--limit", "5", "--json"])
        self.assertTrue(args_explicit.auto_publish)
        self.assertEqual(args_explicit.limit, 5)
        self.assertTrue(args_explicit.json)

        # 3. Safety override --no-auto-publish -> auto_publish is False
        args_no_publish = parse_args(["--no-auto-publish"])
        self.assertFalse(args_no_publish.auto_publish)


if __name__ == "__main__":
    unittest.main()
