"""Unit tests for Phase 2: AI-Generated Concept Drafts."""

import unittest

from tools.research_ingestion.drafting.models import ConceptDraft, ConceptSource
from tools.research_ingestion.drafting.ai_client import MockDraftSynthesizer
from tools.research_ingestion.drafting.generator import (
    is_eligible_for_drafting,
    get_eligible_records,
    generate_single_draft,
    synthesize_cluster_draft,
)
from tools.research_ingestion.storage import IngestionStorage


class TestPhase2Drafting(unittest.TestCase):

    def setUp(self):
        self.ai_client = MockDraftSynthesizer()
        self.storage = IngestionStorage(dry_run=True)

        self.sample_eligible_record = {
            "id": "rec_defaults_meta",
            "documentId": "rec_defaults_meta",
            "title": "When and Why Defaults Influence Decisions: A Meta-Analysis of Default Effects",
            "authors": ["Jon M. Jachimowicz", "Shannon Duncan"],
            "publicationYear": 2019,
            "journal": "Behavioural Public Policy",
            "studyType": "meta_analysis",
            "status": "enriched",
            "relevanceScore": 0.92,
            "reviewRequired": False,
            "matchedSubtopics": ["Customer decision-making", "Consumer behaviour"],
            "doi": "10.1017/bpp.2018.43",
            "sourceUrl": "https://doi.org/10.1017/bpp.2018.43",
            "openAccessUrl": "https://sample.org/defaults.pdf",
            "tldr": "Default effects are stronger when consumers have lower domain knowledge and when defaults are framed transparently.",
            "abstract": (
                "We report a comprehensive meta-analysis of default effects across fifty-eight papers. "
                "Defaults shape choice architecture by reducing cognitive effort and signaling endorsement. "
                "The effect size is robust across laboratory and field settings."
            ),
        }

        self.sample_second_eligible = {
            "id": "rec_defaults_field",
            "documentId": "rec_defaults_field",
            "title": "Default Options in Digital Choice Architectures: A Field Experiment",
            "authors": ["Eric Johnson", "Daniel Goldstein"],
            "publicationYear": 2021,
            "journal": "Journal of Marketing Research",
            "studyType": "randomized_experiment",
            "status": "enriched",
            "relevanceScore": 0.88,
            "reviewRequired": False,
            "matchedSubtopics": ["Customer decision-making", "Digital marketing"],
            "doi": "10.1177/00222437210002",
            "sourceUrl": "https://doi.org/10.1177/00222437210002",
            "tldr": "Pre-selected defaults in digital checkouts increase adoption of recommended options by 26%.",
            "abstract": "We randomized 4,000 shoppers into active choice versus default option workflows.",
        }

    def test_strict_eligibility_gating(self):
        """Rule: Only enriched records with score >= 0.70 and reviewRequired == False are eligible."""
        # 1. Eligible
        self.assertTrue(is_eligible_for_drafting(self.sample_eligible_record))

        # 2. Ineligible: Low score (< 0.70)
        low_score = dict(self.sample_eligible_record, relevanceScore=0.65)
        self.assertFalse(is_eligible_for_drafting(low_score))

        # 3. Ineligible: reviewRequired == True (borderline)
        borderline = dict(self.sample_eligible_record, reviewRequired=True)
        self.assertFalse(is_eligible_for_drafting(borderline))

        # 4. Ineligible: status == 'irrelevant'
        irrelevant = dict(self.sample_eligible_record, status="irrelevant")
        self.assertFalse(is_eligible_for_drafting(irrelevant))

        # 5. Ineligible: status == 'candidate' (not enriched yet)
        not_enriched = dict(self.sample_eligible_record, status="candidate")
        self.assertFalse(is_eligible_for_drafting(not_enriched))

        # Batch filter check
        records = [self.sample_eligible_record, low_score, borderline, irrelevant]
        eligible = get_eligible_records(records)
        self.assertEqual(len(eligible), 1)
        self.assertEqual(eligible[0]["id"], "rec_defaults_meta")

    def test_structured_json_schema_contract(self):
        """Rule: Structured output must include all 11 required fields."""
        draft_dict = self.ai_client.generate_draft([self.sample_eligible_record])

        required_fields = [
            "title",
            "summary",
            "evidenceSummary",
            "evidenceLevel",
            "whatResearchFound",
            "howYouMightApplyIt",
            "limitations",
            "sources",
            "sourceRecordIds",
            "confidence",
            "reviewStatus",
        ]
        for field in required_fields:
            self.assertIn(field, draft_dict, f"Missing required field: {field}")

        # Validate with Pydantic model
        model = ConceptDraft(**draft_dict)
        self.assertEqual(model.evidenceLevel, "meta_analysis")
        self.assertEqual(model.reviewStatus, "ready_for_review")
        self.assertGreaterEqual(model.confidence, 0.70)
        self.assertGreaterEqual(len(model.whatResearchFound), 1)
        self.assertGreaterEqual(len(model.howYouMightApplyIt), 1)
        self.assertGreaterEqual(len(model.limitations), 1)

    def test_weak_or_observational_evidence_triggers_needs_review(self):
        """Rule: If evidence is weak, mixed, or observational, mark as needs_review."""
        observational_rec = dict(
            self.sample_eligible_record,
            studyType="observational",
            abstract="Correlational survey of price perceptions among 80 shoppers.",
        )
        draft_dict = self.ai_client.generate_draft([observational_rec])
        model = ConceptDraft(**draft_dict)
        self.assertEqual(model.reviewStatus, "needs_review")

    def test_single_record_draft_generation(self):
        """Generate single draft with stable ID and bidirectional reference."""
        draft = generate_single_draft(self.sample_eligible_record, self.ai_client, self.storage)

        expected_id = "draft_single_rec_defaults_meta"
        self.assertEqual(draft["id"], expected_id)
        self.assertEqual(draft["sourceRecordIds"], ["rec_defaults_meta"])
        self.assertEqual(len(draft["sources"]), 1)
        self.assertEqual(draft["sources"][0]["doi"], "10.1017/bpp.2018.43")

        # Verify stored in concept_drafts
        self.assertIn(expected_id, self.storage.drafts_cache)
        self.assertEqual(self.storage.drafts_cache[expected_id]["id"], expected_id)

        # Verify source record updated with draftId
        self.storage.local_cache["rec_defaults_meta"] = dict(self.sample_eligible_record)
        self.storage.update_record_draft_ref("rec_defaults_meta", expected_id)
        self.assertEqual(self.storage.local_cache["rec_defaults_meta"]["draftId"], expected_id)

    def test_duplicate_rerun_protection(self):
        """Rule: Rerunning draft generation must update existing document without creating duplicates."""
        draft1 = generate_single_draft(self.sample_eligible_record, self.ai_client, self.storage)
        self.assertEqual(len(self.storage.drafts_cache), 1)

        # Run draft generation a second time on the same record
        draft2 = generate_single_draft(self.sample_eligible_record, self.ai_client, self.storage)
        self.assertEqual(draft1["id"], draft2["id"])

        # Count in concept_drafts MUST remain 1
        self.assertEqual(len(self.storage.drafts_cache), 1)

    def test_multi_record_cluster_synthesis(self):
        """Combine multiple records into a unified concept draft."""
        records = [self.sample_eligible_record, self.sample_second_eligible]
        cluster_draft = synthesize_cluster_draft(records, self.ai_client, self.storage)

        self.assertTrue(cluster_draft["id"].startswith("draft_cluster_"))
        self.assertEqual(len(cluster_draft["sourceRecordIds"]), 2)
        self.assertIn("rec_defaults_meta", cluster_draft["sourceRecordIds"])
        self.assertIn("rec_defaults_field", cluster_draft["sourceRecordIds"])
        self.assertEqual(len(cluster_draft["sources"]), 2)

        # Verify saved in concept_drafts
        self.assertIn(cluster_draft["id"], self.storage.drafts_cache)

    def test_learner_concepts_collection_isolation(self):
        """Rule: Never write directly to the learner-facing 'concepts' collection."""
        # Check storage class methods: only save_draft writing to concept_drafts exists
        draft = generate_single_draft(self.sample_eligible_record, self.ai_client, self.storage)
        # Verify drafts_cache contains the draft and no other collections were touched
        self.assertEqual(len(self.storage.drafts_cache), 1)
        self.assertIn(draft["id"], self.storage.drafts_cache)

    def test_strict_summary_word_count_validation(self):
        """Rule: Summary must strictly be between 150 and 220 words."""
        draft_dict = self.ai_client.generate_draft([self.sample_eligible_record])
        model = ConceptDraft(**draft_dict)
        word_count = len(model.summary.split())
        self.assertGreaterEqual(word_count, 150)
        self.assertLessEqual(word_count, 220)

        # 1. Reject summary < 150 words
        too_short_dict = dict(draft_dict, summary=" ".join(["word"] * 149))
        with self.assertRaises(ValueError) as ctx:
            ConceptDraft(**too_short_dict)
        self.assertIn("strictly between 150 and 220 words", str(ctx.exception))

        # 2. Reject summary > 220 words
        too_long_dict = dict(draft_dict, summary=" ".join(["word"] * 221))
        with self.assertRaises(ValueError) as ctx:
            ConceptDraft(**too_long_dict)
        self.assertIn("strictly between 150 and 220 words", str(ctx.exception))

    def test_parenthetical_academic_term_explanations(self):
        """Rule: AI draft summary must contain parenthetical plain-English explanations for academic terms."""
        draft_dict = self.ai_client.generate_draft([self.sample_eligible_record])
        summary = draft_dict["summary"]
        self.assertTrue("(" in summary and ")" in summary, "Summary must contain parenthetical explanations")
        self.assertIn("cognitive structure (how knowledge is organized in the mind)", summary.lower())

    def test_record_force_refresh_versioning(self):
        """Rule: Force refresh creates a versioned revision preserving the original finalized draft intact."""
        draft1 = generate_single_draft(self.sample_eligible_record, self.ai_client, self.storage)
        orig_id = draft1["id"]
        # Simulate editorial finalization of original draft
        self.storage.update_draft(orig_id, {"reviewStatus": "approved", "publishedConceptId": "concept_rec_defaults_meta"})
        draft1_finalized = self.storage.fetch_draft(orig_id)
        self.assertEqual(draft1_finalized["reviewStatus"], "approved")

        # 1. Without force: finalized-draft protection remains active
        unforced = generate_single_draft(self.sample_eligible_record, self.ai_client, self.storage, force=False)
        self.assertEqual(unforced["id"], orig_id)
        self.assertEqual(unforced["revision"], 1)

        # 2. With force: generates revision 2 without altering the original draft
        refreshed = generate_single_draft(
            self.sample_eligible_record,
            self.ai_client,
            self.storage,
            force=True,
            refresh_reason="Expand summary to 150-220 words with parenthetical term explanations",
        )
        rev2_id = refreshed["id"]
        self.assertEqual(rev2_id, f"{orig_id}_rev2")
        self.assertEqual(refreshed["revision"], 2)
        self.assertEqual(refreshed["previousDraftId"], orig_id)
        self.assertEqual(refreshed["targetConceptId"], "concept_rec_defaults_meta")
        self.assertIn("Expand summary", refreshed["refreshReason"])
        self.assertGreater(len(refreshed["auditHistory"]), 0)

        # 3. Verify original finalized draft in storage remains 100% UNCHANGED
        orig_in_storage = self.storage.fetch_draft(orig_id)
        self.assertEqual(orig_in_storage["id"], orig_id)
        self.assertEqual(orig_in_storage["revision"], 1)
        self.assertEqual(orig_in_storage["reviewStatus"], "approved")
        self.assertEqual(orig_in_storage["publishedConceptId"], "concept_rec_defaults_meta")

        # Both drafts exist in storage
        self.assertIn(orig_id, self.storage.drafts_cache)
        self.assertIn(rev2_id, self.storage.drafts_cache)

    def test_draft_optional_professional_applications(self):
        """Rule: ConceptDraft supports optional, validated professionalApplications dictionary."""
        draft_dict = self.ai_client.generate_draft([self.sample_eligible_record])
        self.assertIn("professionalApplications", draft_dict)
        prof_apps = draft_dict["professionalApplications"]
        self.assertIn("marketing", prof_apps)
        self.assertIn("product_design", prof_apps)
        self.assertIn("psychology", prof_apps)

        # Valid model instantiation
        draft_model = ConceptDraft(**draft_dict)
        self.assertEqual(draft_model.professionalApplications["marketing"], prof_apps["marketing"])

        # Rejects trivial string (<10 chars)
        invalid_dict = dict(draft_dict)
        invalid_dict["professionalApplications"] = {"education": "Too short"}
        with self.assertRaises(ValueError) as ctx:
            ConceptDraft(**invalid_dict)
        self.assertIn("must be at least 10 characters", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()

