"""Unit tests verifying automated correction pass logic and safeguards."""

import unittest
from tools.research_ingestion.editorial.correction_pass import (
    rewrite_causal_statement,
    run_automated_correction_pass,
)
from tools.research_ingestion.storage import IngestionStorage


class TestCorrectionPass(unittest.TestCase):
    """Test correction pass behavior, causal rewriting, and isolation safeguards."""

    def test_rewrite_causal_statement(self):
        """Causal overstatements are rewritten into measured evidence-grounded language."""
        original = "Verbal embodiment in AI interfaces leads to more favorable behavioral brand outcomes, specifically greater recommendation acceptance, higher willingness to pay a price premium, increased brand advocacy, and stronger brand loyalty."
        rewritten = rewrite_causal_statement(original)
        self.assertNotIn("leads to more favorable behavioral brand outcomes", rewritten)
        self.assertIn("was associated with", rewritten)
        self.assertIn("contexts requiring mutual understanding", rewritten)

    def test_correction_pass_dry_run(self):
        """Correction pass runs cleanly in dry-run mode and respects today isolation."""
        storage = IngestionStorage(dry_run=True)
        baseline_today = "concept_today_mock"
        storage.set_today_concept(baseline_today)

        # Seed mock draft
        draft_id = "draft_single_doi_10_1093_jcr_ucad014"
        mock_draft = {
            "id": draft_id,
            "documentId": draft_id,
            "title": "Machine Talk: How Verbal Embodiment in Conversational AI Shapes Consumer–Brand Relationships",
            "summary": " ".join(["word"] * 160),
            "evidenceSummary": "Experimental study with 4 laboratory and field evaluations.",
            "evidenceLevel": "randomized_experiment",
            "whatResearchFound": [
                "Verbal embodiment in AI interfaces leads to more favorable behavioral brand outcomes, specifically greater recommendation acceptance, higher willingness to pay a price premium, increased brand advocacy, and stronger brand loyalty."
            ],
            "whyItMatters": "Understanding conversational AI design prevents customer reactance.",
            "howYouMightApplyIt": [
                "Deploy conversational turn-taking in recommendation chatbots."
            ],
            "limitations": [
                "Effects diminished in transactional contexts requiring low mutual understanding."
            ],
            "takeaway": "Calibrate conversational grounding according to task intimacy requirements.",
            "sources": [{
                "title": "Machine Talk: How Verbal Embodiment in Conversational AI Shapes Consumer–Brand Relationships",
                "authors": ["Kim", "Author"],
                "journal": "Journal of Consumer Research",
                "publicationYear": 2023,
                "doi": "10.1093/jcr/ucad014",
                "url": "https://doi.org/10.1093/jcr/ucad014",
            }],
            "sourceRecordIds": ["doi_10_1093_jcr_ucad014"],
            "professionalApplications": {
                "product_design": "Design chatbot dialogue flows that use conversational grounding to increase user trust."
            },
            "reviewStatus": "needs_review",
            "verificationFailureReasons": [
                "Verbal embodiment in AI interfaces leads to more favorable behavioral brand outcomes..."
            ]
        }
        storage.save_draft(mock_draft)

        # Seed mock source record
        storage.save_record({
            "id": "doi_10_1093_jcr_ucad014",
            "doi": "10.1093/jcr/ucad014",
            "title": "Machine Talk: How Verbal Embodiment in Conversational AI Shapes Consumer–Brand Relationships",
            "authors": ["Kim", "Author"],
            "journal": "Journal of Consumer Research",
            "publicationYear": 2023,
            "sourceUrl": "https://doi.org/10.1093/jcr/ucad014",
            "abstract": "Abstract This research shows that AI-based conversational interfaces can have a profound impact on consumer brand relationships. Across four studies, dialogue properties enhance perceived humanness...",
            "relevanceScore": 0.90,
            "reviewRequired": False,
            "studyType": "randomized_experiment",
            "status": "enriched"
        })

        summary = run_automated_correction_pass(
            draft_id=draft_id,
            dry_run=True,
            storage_instance=storage,
        )

        self.assertEqual(summary.draftId, draft_id)
        self.assertTrue(summary.todayPointerUntouched)
        self.assertEqual(storage.get_today_concept_id(), baseline_today)
        self.assertTrue(len(summary.correctionsApplied) > 0)


if __name__ == "__main__":
    unittest.main()
