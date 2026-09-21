"""Comprehensive unit tests for Phase 4 Automated Verification & Autonomous Publishing."""

from datetime import datetime, timezone
import unittest

from tools.research_ingestion.storage import IngestionStorage
from tools.research_ingestion.verification.metadata import (
    calculate_title_similarity,
    extract_last_name,
    verify_metadata_consistency,
)
from tools.research_ingestion.verification.grounding import (
    deterministic_grounding_check,
    extract_numbers,
)
from tools.research_ingestion.verification.pipeline import (
    calculate_composite_confidence,
    verify_and_evaluate_draft,
)


class TestPhase4VerificationPipeline(unittest.TestCase):

    def setUp(self):
        self.storage = IngestionStorage(dry_run=True)

        # Baseline high-relevance marketing research record
        self.record_id = "doi_10_1086_209080"
        self.sample_record = {
            "id": self.record_id,
            "documentId": self.record_id,
            "doi": "10.1086/209080",
            "title": "Dimensions of Consumer Expertise",
            "authors": ["Joseph W. Alba", "J. Wesley Hutchinson"],
            "journal": "Journal of Consumer Research",
            "publicationYear": 1987,
            "studyType": "observational",
            "relevanceScore": 0.92,
            "reviewRequired": False,
            "matchedSubtopics": ["Branding", "Consumer behaviour"],
            "abstract": (
                "Consumer expertise is defined as the ability to perform product-related tasks successfully. "
                "It has two components: familiarity, the number of product-related experiences that have been accumulated "
                "by the consumer; and expertise, the ability to perform product-related tasks successfully. "
                "The article examines five cognitive dimensions of expertise: cognitive effort, cognitive structure, "
                "analysis, elaboration, and memory. Improvements in cognitive effort and structure facilitate "
                "analysis, elaboration, and memory. The implications for consumer decision-making and marketing are discussed."
            ),
            "sourceUrl": "https://doi.org/10.1086/209080",
            "status": "enriched",
        }
        self.storage.save_record(self.sample_record)

        # Baseline high-quality draft with expanded 150-220 word summary
        self.draft_id = "draft_single_doi_10_1086_209080"
        self.sample_draft = {
            "id": self.draft_id,
            "documentId": self.draft_id,
            "title": "Consumer Expertise and Experience Are Not the Same",
            "summary": (
                "What fundamentally separates experienced consumers from genuine product experts in complex buying environments? "
                "This conceptual synthesis investigates how product familiarity, defined as accumulated usage history, differs from structured consumer expertise. "
                "Drawing on foundational cognitive psychology, the authors analyze the mental mechanisms underlying how consumers acquire, organize, and retrieve product knowledge. "
                "The analysis identifies five distinct dimensions of expertise: cognitive effort, cognitive structure, analysis, elaboration, and memory recall. "
                "Crucially, the research demonstrates that simple accumulation of product experience does not automatically generate expertise. "
                "Instead, developing refined cognitive structure is the critical driver that reduces cognitive effort and enables superior analysis, meaningful elaboration of brand attributes, and rapid memory retrieval. "
                "Because this framework is grounded in theoretical synthesis across prior laboratory studies, the authors emphasize that its hypotheses require domain-specific empirical verification in specific retail and e-commerce settings. "
                "For marketing professionals, this finding warns against confusing customer tenure with product expertise, highlighting that experienced users and structured experts require fundamentally different communication architectures, choice environments, and educational support."
            ),
            "evidenceSummary": (
                "Conceptual review synthesizing psychological findings across consumer knowledge. "
                "Examines cognitive effort and structure across five dimensions."
            ),
            "evidenceLevel": "observational",
            "whatResearchFound": [
                "Consumer expertise is conceptually distinct from simple product-related experience.",
                "Expertise comprises five distinct cognitive dimensions: effort, structure, analysis, elaboration, and memory.",
                "Improvements in cognitive structure reduce cognitive effort and facilitate memory and analytical performance.",
            ],
            "whyItMatters": (
                "Marketers frequently conflate customer tenure with product mastery. Recognizing this distinction prevents "
                "costly miscommunications and ensures messaging aligns with actual cognitive capabilities."
            ),
            "howYouMightApplyIt": [
                "Design distinct communication strategies for experienced users versus expert users.",
                "Reduce the cognitive effort required to navigate complex product options.",
            ],
            "limitations": [
                "Conceptual framework synthesizing psychological studies; hypotheses require empirical verification in specific retail domains."
            ],
            "sources": [
                {
                    "title": "Dimensions of Consumer Expertise",
                    "authors": ["Joseph W. Alba", "J. Wesley Hutchinson"],
                    "journal": "Journal of Consumer Research",
                    "publicationYear": 1987,
                    "doi": "10.1086/209080",
                    "url": "https://doi.org/10.1086/209080",
                }
            ],
            "sourceRecordIds": [self.record_id],
            "confidence": 0.92,
            "reviewStatus": "ready_for_review",
            "createdAt": datetime.now(timezone.utc),
        }
        self.storage.save_draft(self.sample_draft)

    def test_expanded_summary_word_count(self):
        """9: Verify summary contains approximately 150-220 words and all 5 components."""
        summary = self.sample_draft["summary"]
        words = summary.split()
        word_count = len(words)
        self.assertGreaterEqual(word_count, 150, f"Summary word count {word_count} is too short")
        self.assertLessEqual(word_count, 220, f"Summary word count {word_count} is too long")

        # Check for presence of research question, design/method, findings, limits, interpretation
        self.assertIn("?", summary)  # Research question
        self.assertTrue("synthesis" in summary or "investigates" in summary)  # Design
        self.assertIn("dimensions", summary)  # Findings
        self.assertTrue("bounded" in summary or "limit" in summary or "verification" in summary)  # Limits
        self.assertTrue("marketing" in summary or "professionals" in summary)  # Interpretation

    def test_unsupported_claims_rejected(self):
        """5, 6, 8: Invented statistics and unsupported claims are flagged and block publication."""
        hallucinated_draft = dict(self.sample_draft)
        hallucinated_draft["id"] = "draft_hallucinated"
        # Inject invented statistical figures and sample size not in the abstract
        hallucinated_draft["summary"] = (
            "A randomized trial of 4,850 participants revealed that consumers who used brand apps "
            "experienced a 78.4% increase in brand loyalty and spent $450 more per transaction. "
            "These findings prove that all digital loyalty programs yield massive ROI."
        )
        self.storage.save_draft(hallucinated_draft)

        eval_res = verify_and_evaluate_draft(
            storage=self.storage,
            draft_id="draft_hallucinated",
            auto_publish=True,
            force_deterministic_grounding=True,
        )

        # Must NOT pass verification
        self.assertFalse(eval_res.passed)
        self.assertFalse(eval_res.autoPublished)
        self.assertFalse(eval_res.gatesPassed["grounding_supported"])
        self.assertTrue(eval_res.groundingResult.hallucinationDetected)
        self.assertGreater(len(eval_res.groundingResult.unsupportedClaims), 0)

        # Must NOT write to concepts collection
        published = self.storage.fetch_published_concept("concept_hallucinated")
        self.assertIsNone(published)
        self.assertEqual(len(self.storage.fetch_all_published_concepts()), 0)

        # Draft in concept_drafts must be marked needs_review with logged reasons
        updated_draft = self.storage.fetch_draft("draft_hallucinated")
        self.assertEqual(updated_draft["reviewStatus"], "needs_review")
        self.assertEqual(updated_draft["verificationStatus"], "failed")
        self.assertIn("verificationFailureReasons", updated_draft)

    def test_conflicting_metadata_rejected(self):
        """Conflicting metadata between sources fails Stage 1 and skips AI verifier."""
        conflict_draft = dict(self.sample_draft)
        conflict_draft["id"] = "draft_conflict_metadata"
        # Mismatch authors and publication year drastically
        conflict_draft["sources"] = [
            {
                "title": "A Completely Different Marketing Paper on Neuromarketing",
                "authors": ["Z. Smith", "K. Taylor"],
                "journal": "Nature Neuroscience",
                "publicationYear": 2024,
                "doi": "10.1086/209080",
                "url": "https://doi.org/10.1086/209080",
            }
        ]
        self.storage.save_draft(conflict_draft)

        eval_res = verify_and_evaluate_draft(
            storage=self.storage,
            draft_id="draft_conflict_metadata",
            auto_publish=True,
            force_deterministic_grounding=True,
        )

        # Must fail metadata agreement gate
        self.assertFalse(eval_res.passed)
        self.assertFalse(eval_res.autoPublished)
        self.assertFalse(eval_res.gatesPassed["metadata_agreement"])
        self.assertFalse(eval_res.metadataResult.passed)
        self.assertFalse(eval_res.metadataResult.authorMatch)
        self.assertFalse(eval_res.metadataResult.yearMatch)

        # Zero writes to concepts
        self.assertEqual(len(self.storage.fetch_all_published_concepts()), 0)

    def test_causal_overstatement_rejected(self):
        """Observational study asserting definitive causality is flagged and quarantined."""
        causal_draft = dict(self.sample_draft)
        causal_draft["id"] = "draft_causal_overstatement"
        # Inject unhedged causal claim into observational draft
        causal_draft["summary"] = (
            "This research directly causes customer behavior to change. The study definitively causes "
            "all consumers to purchase faster and proves that customer experience is the single cause of expertise. "
            "There is no doubt that tenure directly causes higher cognitive ability in every market."
        )
        self.storage.save_draft(causal_draft)

        eval_res = verify_and_evaluate_draft(
            storage=self.storage,
            draft_id="draft_causal_overstatement",
            auto_publish=True,
            force_deterministic_grounding=True,
        )

        self.assertFalse(eval_res.passed)
        self.assertFalse(eval_res.autoPublished)
        self.assertFalse(eval_res.gatesPassed["grounding_supported"])
        self.assertIn("causal overstatement", str(eval_res.failureReasons).lower())

        # Zero writes to concepts
        self.assertEqual(len(self.storage.fetch_all_published_concepts()), 0)

    def test_evidence_level_inflation_rejected(self):
        """Claiming meta-analysis when source study is observational blocks auto-publishing."""
        inflated_draft = dict(self.sample_draft)
        inflated_draft["id"] = "draft_inflated_evidence"
        # Source is observational, but draft claims meta_analysis
        inflated_draft["evidenceLevel"] = "meta_analysis"
        self.storage.save_draft(inflated_draft)

        eval_res = verify_and_evaluate_draft(
            storage=self.storage,
            draft_id="draft_inflated_evidence",
            auto_publish=True,
            force_deterministic_grounding=True,
        )

        self.assertFalse(eval_res.passed)
        self.assertFalse(eval_res.autoPublished)
        self.assertFalse(eval_res.metadataResult.evidenceLevelMatch)
        self.assertIn("evidence level inflation", str(eval_res.failureReasons).lower())

    def test_observational_without_limitations_rejected(self):
        """Observational study lacking explicit limitations is rejected in deterministic Stage 3."""
        no_limits_draft = dict(self.sample_draft)
        no_limits_draft["id"] = "draft_no_limits"
        no_limits_draft["limitations"] = []  # Missing limitations
        self.storage.save_draft(no_limits_draft)

        eval_res = verify_and_evaluate_draft(
            storage=self.storage,
            draft_id="draft_no_limits",
            auto_publish=True,
            force_deterministic_grounding=True,
        )

        self.assertFalse(eval_res.passed)
        self.assertFalse(eval_res.autoPublished)
        self.assertFalse(eval_res.gatesPassed["evidence_quality"])
        self.assertIn("uncertainty labeling and limitations", str(eval_res.failureReasons).lower())

    def test_deterministic_precheck_failfast_skips_ai(self):
        """Failing deterministic pre-checks skips the Gemini verifier to save cost and latency."""
        low_rel_rec = dict(self.sample_record)
        low_rel_rec["id"] = "rec_low_relevance"
        low_rel_rec["relevanceScore"] = 0.20  # Irrelevant
        self.storage.save_record(low_rel_rec)

        low_rel_draft = dict(self.sample_draft)
        low_rel_draft["id"] = "draft_low_relevance"
        low_rel_draft["sourceRecordIds"] = ["rec_low_relevance"]
        self.storage.save_draft(low_rel_draft)

        eval_res = verify_and_evaluate_draft(
            storage=self.storage,
            draft_id="draft_low_relevance",
            auto_publish=True,
            force_deterministic_grounding=True,
        )

        self.assertFalse(eval_res.passed)
        self.assertFalse(eval_res.gatesPassed["marketing_relevance"])
        # Grounding check was skipped (score 0.0 and critique notes skipped)
        self.assertEqual(eval_res.groundingResult.groundingScore, 0.0)
        self.assertIn("skipped", eval_res.groundingResult.critique.lower())

    def test_low_confidence_quarantined(self):
        """Drafts with composite confidence < 0.90 remain quarantined."""
        low_rec = dict(self.sample_record)
        low_rec["id"] = "rec_borderline"
        low_rec["relevanceScore"] = 0.72
        self.storage.save_record(low_rec)

        low_draft = dict(self.sample_draft)
        low_draft["id"] = "draft_borderline"
        low_draft["sourceRecordIds"] = ["rec_borderline"]
        low_draft["confidence"] = 0.75
        self.storage.save_draft(low_draft)

        eval_res = verify_and_evaluate_draft(
            storage=self.storage,
            draft_id="draft_borderline",
            auto_publish=True,
            force_deterministic_grounding=True,
        )

        self.assertLess(eval_res.compositeConfidence, 0.90)
        self.assertFalse(eval_res.passed)
        self.assertFalse(eval_res.autoPublished)
        self.assertFalse(eval_res.gatesPassed["confidence_threshold"])

        # Zero writes to concepts
        self.assertEqual(len(self.storage.fetch_all_published_concepts()), 0)

        # Quarantined in concept_drafts
        quarantined = self.storage.fetch_draft("draft_borderline")
        self.assertEqual(quarantined["reviewStatus"], "needs_review")

    def test_successful_high_confidence_publication(self):
        """High-confidence observational draft passing all 5 gates publishes autonomously."""
        eval_res = verify_and_evaluate_draft(
            storage=self.storage,
            draft_id=self.draft_id,
            auto_publish=True,
            force_deterministic_grounding=True,
        )

        # All 5 gates must pass
        self.assertTrue(eval_res.passed, f"Failed with reasons: {eval_res.failureReasons}")
        self.assertTrue(eval_res.autoPublished)
        self.assertGreaterEqual(eval_res.compositeConfidence, 0.90)
        self.assertTrue(all(eval_res.gatesPassed.values()))

        # Verify concept published in concepts collection
        expected_concept_id = "concept_doi_10_1086_209080"
        self.assertEqual(eval_res.publishedConceptId, expected_concept_id)

        published = self.storage.fetch_published_concept(expected_concept_id)
        self.assertIsNotNone(published)

        # Verify all 6 layers remain distinct fields
        self.assertIn("summary", published)
        self.assertIsInstance(published["summary"], str)

        self.assertIn("whatResearchFound", published)
        self.assertIsInstance(published["whatResearchFound"], list)
        self.assertEqual(len(published["whatResearchFound"]), 3)

        self.assertIn("whyItMatters", published)
        self.assertIsInstance(published["whyItMatters"], str)

        self.assertIn("application", published)
        self.assertIsInstance(published["application"], str)

        self.assertIn("limitations", published)
        self.assertIsInstance(published["limitations"], list)
        self.assertGreater(len(published["limitations"]), 0)

        self.assertIn("takeaway", published)
        self.assertIsInstance(published["takeaway"], str)

        # Verify audit identity and auto_published status
        self.assertEqual(published["approvedBy"], "automated_verifier_v1")
        self.assertEqual(published["reviewStatus"], "auto_published")
        self.assertEqual(published["sourceDraftId"], self.draft_id)
        self.assertEqual(published["sourceRecordIds"], [self.record_id])

        # Verify draft marked auto_published in concept_drafts
        updated_draft = self.storage.fetch_draft(self.draft_id)
        self.assertEqual(updated_draft["reviewStatus"], "auto_published")
        self.assertEqual(updated_draft["verificationStatus"], "passed")
        self.assertEqual(updated_draft["approvedBy"], "automated_verifier_v1")

    def test_no_automatic_today_change(self):
        """Proves that auto-publishing never modifies app_config/today."""
        initial_today = "concept_baseline_today_active"
        self.storage.set_today_concept(initial_today)

        eval_res = verify_and_evaluate_draft(
            storage=self.storage,
            draft_id=self.draft_id,
            auto_publish=True,
            force_deterministic_grounding=True,
        )

        self.assertTrue(eval_res.autoPublished)

        # app_config/today must remain completely untouched
        current_today = self.storage.get_today_concept_id()
        self.assertEqual(current_today, initial_today)
        self.assertNotEqual(current_today, eval_res.publishedConceptId)


    def test_duplicate_publication_idempotency(self):
        """Running verification twice on the same draft skips reprocessing per Safeguard 4 without duplicating."""
        # First verification & auto-publication
        res1 = verify_and_evaluate_draft(
            storage=self.storage,
            draft_id=self.draft_id,
            auto_publish=True,
            force_deterministic_grounding=True,
        )
        self.assertTrue(res1.autoPublished)
        self.assertEqual(len(self.storage.fetch_all_published_concepts()), 1)

        # Second run on the already auto_published draft skips reprocessing
        res2 = verify_and_evaluate_draft(
            storage=self.storage,
            draft_id=self.draft_id,
            auto_publish=True,
            force_deterministic_grounding=True,
        )
        self.assertFalse(res2.autoPublished)  # Skipped reprocessing
        self.assertEqual(res1.publishedConceptId, res2.publishedConceptId)

        # Published count in concepts collection MUST remain strictly 1
        all_published = self.storage.fetch_all_published_concepts()
        self.assertEqual(len(all_published), 1)

    def test_never_reprocess_approved_or_rejected_drafts(self):
        """Safeguard 4: Drafts already marked approved or rejected are never automatically reprocessed."""
        # 1. Approved draft
        approved_draft = dict(self.sample_draft)
        approved_draft["id"] = "draft_already_approved"
        approved_draft["reviewStatus"] = "approved"
        approved_draft["approvedBy"] = "human_editor@probit.app"
        approved_draft["publishedConceptId"] = "concept_already_approved"
        self.storage.save_draft(approved_draft)

        res_app = verify_and_evaluate_draft(
            storage=self.storage,
            draft_id="draft_already_approved",
            auto_publish=True,
            force_deterministic_grounding=True,
        )
        self.assertFalse(res_app.autoPublished)
        self.assertEqual(res_app.publishedConceptId, "concept_already_approved")

        # 2. Rejected draft
        rejected_draft = dict(self.sample_draft)
        rejected_draft["id"] = "draft_already_rejected"
        rejected_draft["reviewStatus"] = "rejected"
        rejected_draft["rejectionReason"] = "Empirical sample too small"
        self.storage.save_draft(rejected_draft)

        res_rej = verify_and_evaluate_draft(
            storage=self.storage,
            draft_id="draft_already_rejected",
            auto_publish=True,
            force_deterministic_grounding=True,
        )
        self.assertFalse(res_rej.passed)
        self.assertFalse(res_rej.autoPublished)
        self.assertIn("rejected", str(res_rej.failureReasons).lower())

    def test_forbid_mock_ai_in_live_mode(self):
        """Safeguard 2: In live mode (force_deterministic=False), verifier fails closed if API key is missing."""
        from tools.research_ingestion.verification.grounding import GroundingVerifier

        # Instantiate verifier with empty API key
        verifier = GroundingVerifier(api_key="")
        result = verifier.verify(
            draft=self.sample_draft,
            source_record=self.sample_record,
            force_deterministic=False,  # Live mode
        )

        # Must fail closed immediately, never fall back to mock
        self.assertFalse(result.isFullySupported)
        self.assertEqual(result.groundingScore, 0.0)
        self.assertIn("Missing GEMINI_API_KEY", str(result.unsupportedClaims))

    def test_fail_closed_on_gemini_error_or_invalid_json(self):
        """Safeguard 1: Fails closed when the Gemini verifier errors, times out, or returns invalid JSON."""
        from unittest.mock import patch
        from tools.research_ingestion.verification.grounding import GroundingVerifier

        verifier = GroundingVerifier(api_key="mock_key_for_test")

        # 1. Simulate network timeout / runtime exception
        with patch.object(verifier, "_generate_content") as mock_gen:
            mock_gen.side_effect = RuntimeError("Gemini API connection timed out.")

            result = verifier.verify(
                draft=self.sample_draft,
                source_record=self.sample_record,
                force_deterministic=False,
            )

            # Must FAIL CLOSED (score 0.0, not supported, failure reason recorded)
            self.assertFalse(result.isFullySupported)
            self.assertEqual(result.groundingScore, 0.0)
            self.assertIn("failed closed", result.critique.lower())
            self.assertIn("timed out", str(result.unsupportedClaims).lower())

        # 2. Simulate unparseable or malformed JSON
        with patch.object(verifier, "_generate_content") as mock_gen:
            mock_gen.return_value = "<html>Error 500: Internal Server Error</html>"

            result_bad_json = verifier.verify(
                draft=self.sample_draft,
                source_record=self.sample_record,
                force_deterministic=False,
            )

            self.assertFalse(result_bad_json.isFullySupported)
            self.assertEqual(result_bad_json.groundingScore, 0.0)
            self.assertIn("failed closed", result_bad_json.critique.lower())

    def test_verifier_provenance_stored_in_concept_and_draft(self):
        """Safeguard 3: verifierModel, verifierVersion, and verifiedAt stored in result, draft, and concept."""
        eval_res = verify_and_evaluate_draft(
            storage=self.storage,
            draft_id=self.draft_id,
            auto_publish=True,
            force_deterministic_grounding=True,
        )
        self.assertTrue(eval_res.autoPublished)

        # 1. In VerificationEvaluationResult
        self.assertEqual(eval_res.verifierVersion, "automated_verifier_v1")
        self.assertIsNotNone(eval_res.verifierModel)
        self.assertIsNotNone(eval_res.verifiedAt)

        # 2. In published concept
        published = self.storage.fetch_published_concept(eval_res.publishedConceptId)
        self.assertIsNotNone(published)
        self.assertEqual(published["verifierVersion"], "automated_verifier_v1")
        self.assertEqual(published["verifierModel"], "deterministic_auditor_v1")
        self.assertIsNotNone(published["verifiedAt"])

        # 3. In updated draft
        updated_draft = self.storage.fetch_draft(self.draft_id)
        self.assertEqual(updated_draft["verifierVersion"], "automated_verifier_v1")
        self.assertEqual(updated_draft["verifierModel"], "deterministic_auditor_v1")
        self.assertIsNotNone(updated_draft["verifiedAt"])

    def test_grounding_accepts_grounded_profession_applications(self):
        """Rule: Grounded profession-specific applications pass verification and publish."""
        draft = dict(self.sample_draft)
        draft_id = "draft_with_prof_apps"
        draft["id"] = draft_id
        draft["documentId"] = draft_id
        draft["professionalApplications"] = {
            "marketing": "Audit customer touchpoints to align choice defaults with consumer cognitive structures.",
            "product_design": "Structure interface flows so the safest setting is preselected for novice users.",
        }
        self.storage.save_draft(draft)

        eval_res = verify_and_evaluate_draft(
            storage=self.storage,
            draft_id=draft_id,
            auto_publish=True,
            force_deterministic_grounding=True,
        )
        self.assertTrue(eval_res.passed)
        self.assertTrue(eval_res.autoPublished)
        self.assertIn("marketing", eval_res.groundingResult.verifiedProfessionalApplications)
        self.assertIn("product_design", eval_res.groundingResult.verifiedProfessionalApplications)
        self.assertEqual(len(eval_res.groundingResult.rejectedProfessionalApplications), 0)

        # Published concept retains verified applications
        pub_concept = self.storage.fetch_published_concept(eval_res.publishedConceptId)
        self.assertIsNotNone(pub_concept)
        self.assertEqual(len(pub_concept.get("professionalApplications", {})), 2)
        self.assertIn("marketing", pub_concept["professionalApplications"])
        self.assertIn("product_design", pub_concept["professionalApplications"])

    def test_grounding_prunes_unsupported_profession_applications(self):
        """Rule: Unsupported/invented recommendations are pruned while grounded applications are preserved."""
        draft = dict(self.sample_draft)
        draft_id = "draft_with_ungrounded_apps"
        draft["id"] = draft_id
        draft["documentId"] = draft_id
        draft["professionalApplications"] = {
            # Grounded translation:
            "marketing": "Audit customer touchpoints to align choice defaults with consumer cognitive structures.",
            # Fabricated statistic:
            "medicine": "Reduces clinical prescribing errors by 88.5% across 4,200 hospitals.",
            # Causal overstatement in observational paper:
            "psychology": "Proves that default options definitively cause long-term personality transformation.",
        }
        self.storage.save_draft(draft)

        eval_res = verify_and_evaluate_draft(
            storage=self.storage,
            draft_id=draft_id,
            auto_publish=True,
            force_deterministic_grounding=True,
        )
        self.assertTrue(eval_res.passed)
        self.assertTrue(eval_res.autoPublished)

        # Only marketing passed
        self.assertIn("marketing", eval_res.groundingResult.verifiedProfessionalApplications)
        self.assertNotIn("medicine", eval_res.groundingResult.verifiedProfessionalApplications)
        self.assertNotIn("psychology", eval_res.groundingResult.verifiedProfessionalApplications)

        # Medicine and psychology were rejected
        self.assertIn("medicine", eval_res.groundingResult.rejectedProfessionalApplications)
        self.assertIn("psychology", eval_res.groundingResult.rejectedProfessionalApplications)

        # Stored published concept contains ONLY the 1 verified application
        pub_concept = self.storage.fetch_published_concept(eval_res.publishedConceptId)
        self.assertEqual(len(pub_concept["professionalApplications"]), 1)
        self.assertIn("marketing", pub_concept["professionalApplications"])
        self.assertNotIn("medicine", pub_concept["professionalApplications"])

    def test_grounding_safe_fallback_when_all_applications_rejected(self):
        """Rule: When all profession applications fail verification, concept publishes with empty map for safe client fallback."""
        draft = dict(self.sample_draft)
        draft_id = "draft_with_all_rejected_apps"
        draft["id"] = draft_id
        draft["documentId"] = draft_id
        draft["professionalApplications"] = {
            # Fabricated statistic 1:
            "medicine": "Prevents 97.4% of surgical errors in 12,000 surgeries.",
            # Fabricated statistic 2:
            "education": "Improves standardized test scores by 45.8% across 500 schools.",
        }
        self.storage.save_draft(draft)

        eval_res = verify_and_evaluate_draft(
            storage=self.storage,
            draft_id=draft_id,
            auto_publish=True,
            force_deterministic_grounding=True,
        )
        self.assertTrue(eval_res.passed)
        self.assertTrue(eval_res.autoPublished)

        # Both were rejected
        self.assertEqual(len(eval_res.groundingResult.verifiedProfessionalApplications), 0)
        self.assertEqual(len(eval_res.groundingResult.rejectedProfessionalApplications), 2)

        # Published concept has empty professionalApplications map
        pub_concept = self.storage.fetch_published_concept(eval_res.publishedConceptId)
        self.assertEqual(pub_concept.get("professionalApplications"), {})

    def test_safeguard_existing_published_concept_not_rewritten_automatically(self):
        """Safeguard: Automated publishing never rewrites existing published concepts automatically."""
        # 1. Pre-publish concept with existing canonical content
        concept_id = "concept_doi_10_1086_209080"
        original_payload = {
            "id": concept_id,
            "title": "Original Immutable Concept Title",
            "whatResearchFound": ["Original canonical finding."],
            "summary": "Original summary text.",
            "professionalApplications": {"marketing": "Original marketing translation."},
        }
        self.storage.save_published_concept(original_payload, allow_overwrite=True)

        # 2. Run automated verification on a draft targeting the same concept ID
        eval_res = verify_and_evaluate_draft(
            storage=self.storage,
            draft_id=self.draft_id,
            auto_publish=True,
            force_deterministic_grounding=True,
        )
        self.assertTrue(eval_res.passed)
        self.assertTrue(eval_res.autoPublished)
        self.assertEqual(eval_res.publishedConceptId, concept_id)

        # 3. Verify the existing published concept was NOT overwritten
        current_concept = self.storage.fetch_published_concept(concept_id)
        self.assertIsNotNone(current_concept)
        self.assertEqual(current_concept["title"], "Original Immutable Concept Title")
        self.assertEqual(current_concept["whatResearchFound"], ["Original canonical finding."])
        self.assertEqual(current_concept["professionalApplications"], {"marketing": "Original marketing translation."})


if __name__ == "__main__":
    unittest.main()



