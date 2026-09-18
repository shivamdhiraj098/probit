"""Unit tests for the deterministic marketing-relevance filter."""

import unittest

from tools.research_ingestion.relevance import (
    ALLOWED_SUBTOPICS,
    extract_matched_subtopics,
    evaluate_marketing_relevance,
    is_eligible_for_ai_drafting,
)
from tools.research_ingestion.storage import IngestionStorage


class TestMarketingRelevanceFilter(unittest.TestCase):

    def test_allowed_subtopics_contract(self):
        """Verify the 8 canonical marketing subtopics specified in requirements."""
        expected = [
            "Advertising",
            "Branding",
            "Consumer behaviour",
            "Pricing",
            "Marketing strategy",
            "Digital marketing",
            "Customer decision-making",
            "Marketing measurement",
        ]
        self.assertEqual(ALLOWED_SUBTOPICS, expected)

    def test_subtopic_extraction_canonical_and_spelling(self):
        """Verify UK/US spellings both map strictly to 'Consumer behaviour'."""
        us_text = "Analysis of consumer behavior in retail stores"
        uk_text = "Analysis of consumer behaviour in retail stores"
        self.assertEqual(extract_matched_subtopics(us_text), ["Consumer behaviour"])
        self.assertEqual(extract_matched_subtopics(uk_text), ["Consumer behaviour"])

        multi_text = "Digital advertising campaigns, dynamic pricing models, and brand equity metrics"
        subtopics = extract_matched_subtopics(multi_text)
        self.assertIn("Advertising", subtopics)
        self.assertIn("Pricing", subtopics)
        self.assertIn("Branding", subtopics)
        self.assertIn("Digital marketing", subtopics)
        for s in subtopics:
            self.assertIn(s, ALLOWED_SUBTOPICS)

    def test_clearly_relevant_paper(self):
        """Clearly relevant paper in top marketing journal with explicit subtopics."""
        record = {
            "title": "The Impact of Algorithmic Pricing on Customer Trust and Purchase Decisions",
            "abstract": (
                "We examine how algorithmic dynamic pricing affects consumer purchase decisions "
                "across three field experiments. Findings show transparent pricing strategies "
                "bolster brand loyalty and mitigate choice overload."
            ),
            "journal": "Journal of Marketing Research",
            "topics": ["Marketing", "Pricing Strategies", "Consumer Behavior"],
            "status": "enriched",
        }

        evaluated = evaluate_marketing_relevance(record)

        self.assertGreaterEqual(evaluated["relevanceScore"], 0.70)
        self.assertEqual(evaluated["status"], "enriched")
        self.assertFalse(evaluated["reviewRequired"])
        self.assertIn("Pricing", evaluated["matchedSubtopics"])
        self.assertIn("Customer decision-making", evaluated["matchedSubtopics"])
        self.assertTrue(is_eligible_for_ai_drafting(evaluated))
        self.assertIn("Journal of Marketing Research", evaluated["relevanceReason"])

    def test_borderline_paper_review_required(self):
        """Borderline paper touching decision architecture but in an adjacent/general journal."""
        record = {
            "title": "Choice Architecture in Cafeterias: How Item Positioning Influences Selection",
            "abstract": (
                "We test default positioning heuristics on food selection in a university cafeteria. "
                "Participants were randomized into two display conditions to record choices."
            ),
            "journal": "Appetite",
            "topics": ["Behavioral Economics", "Decision Making"],
            "status": "enriched",
        }

        evaluated = evaluate_marketing_relevance(record)

        self.assertGreaterEqual(evaluated["relevanceScore"], 0.40)
        self.assertLess(evaluated["relevanceScore"], 0.70)
        self.assertEqual(evaluated["status"], "review_required")
        self.assertTrue(evaluated["reviewRequired"])
        # Borderline records MUST NOT be eligible for AI drafting
        self.assertFalse(is_eligible_for_ai_drafting(evaluated))

    def test_irrelevant_paper_medical(self):
        """Irrelevant medical/clinical trial paper."""
        record = {
            "title": "Phase III Trial of Monoclonal Antibodies in Advanced Melanoma Patients",
            "abstract": (
                "Patients with metastatic melanoma were randomized to receive pembrolizumab or chemotherapy. "
                "Progression-free survival and tumor regression were evaluated in surgical cohorts."
            ),
            "journal": "New England Journal of Medicine",
            "topics": ["Oncology", "Immunology", "Surgery"],
            "status": "candidate",
        }

        evaluated = evaluate_marketing_relevance(record)

        self.assertLess(evaluated["relevanceScore"], 0.40)
        self.assertEqual(evaluated["status"], "irrelevant")
        self.assertFalse(evaluated["reviewRequired"])
        self.assertEqual(evaluated["matchedSubtopics"], [])
        self.assertFalse(is_eligible_for_ai_drafting(evaluated))

    def test_irrelevant_paper_astrophysics(self):
        """Irrelevant STEM paper."""
        record = {
            "title": "Gravitational wave observations from binary black hole coalescences",
            "abstract": "We report the detection of gravitational waves produced by colliding black holes.",
            "journal": "Physical Review Letters",
            "topics": ["Astrophysics", "General Relativity"],
            "status": "candidate",
        }

        evaluated = evaluate_marketing_relevance(record)

        self.assertLess(evaluated["relevanceScore"], 0.40)
        self.assertEqual(evaluated["status"], "irrelevant")
        self.assertFalse(is_eligible_for_ai_drafting(evaluated))

    def test_irrelevant_and_borderline_records_persisted_not_deleted(self):
        """Rule: Do not delete irrelevant or review_required records; persist with status."""
        storage = IngestionStorage(dry_run=True)

        irrelevant_record = {
            "doi": "10.1056/nejmoa1503093",
            "openAlexId": "W12345",
            "title": "Clinical Trial in Oncology",
            "status": "irrelevant",
            "relevanceScore": 0.05,
            "relevanceReason": "Medical trial",
            "matchedSubtopics": [],
            "reviewRequired": False,
        }
        id1 = storage.save_record(irrelevant_record)
        self.assertIn(id1, storage.local_cache)
        self.assertEqual(storage.local_cache[id1]["status"], "irrelevant")

        borderline_record = {
            "doi": "10.1016/j.appet.2020.104777",
            "openAlexId": "W67890",
            "title": "Cafeteria Choice Architecture",
            "status": "review_required",
            "relevanceScore": 0.52,
            "relevanceReason": "General behavioural journal",
            "matchedSubtopics": ["Customer decision-making"],
            "reviewRequired": True,
        }
        id2 = storage.save_record(borderline_record)
        self.assertIn(id2, storage.local_cache)
        self.assertEqual(storage.local_cache[id2]["status"], "review_required")
        self.assertTrue(storage.local_cache[id2]["reviewRequired"])


if __name__ == "__main__":
    unittest.main()
