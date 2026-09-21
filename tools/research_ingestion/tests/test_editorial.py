"""Comprehensive unit tests for Probit Editorial Review & Publishing Workflow (Phase 3)."""

import unittest
from datetime import datetime, timezone

from tools.research_ingestion.editorial.models import (
    PublishedConcept,
    format_concept_from_draft,
)
from tools.research_ingestion.editorial.publisher import (
    list_pending_drafts,
    get_draft_details,
    approve_draft,
    reject_draft,
)
from tools.research_ingestion.storage import IngestionStorage


class TestPhase3EditorialWorkflow(unittest.TestCase):

    def setUp(self):
        self.storage = IngestionStorage(dry_run=True)
        self.sample_draft = {
            "id": "draft_single_doi_10_1086_209080",
            "documentId": "draft_single_doi_10_1086_209080",
            "title": "Experience Is Not Expertise: How Consumers Process Product Information",
            "summary": (
                "Product experience does not automatically equal consumer expertise. In this foundational psychological "
                "review, Alba and Hutchinson synthesize empirical findings on consumer knowledge to establish that true "
                "expertise comprises five distinct cognitive dimensions: cognitive effort (the mental energy needed to "
                "process information), cognitive structure (how knowledge is organized in the mind), analysis (the ability "
                "to isolate relevant facts), elaboration (connecting new information to existing knowledge), and memory "
                "(retrieving product facts). The researchers show that improving cognitive effort and cognitive structure "
                "naturally enhances a consumer's downstream capacity to analyze complex attributes, elaborate on subtle "
                "benefits, and accurately recall brand information. Importantly, experience merely reflects repeated product "
                "usage, which can produce familiarity without organized understanding. For business and marketing professionals, "
                "this empirical distinction demonstrates that communicating with experienced users requires fundamentally "
                "different messaging than communicating with expert users who possess structured mental models. However, "
                "because this research serves as a conceptual synthesis across prior psychological literature, specific "
                "boundary conditions and decision hypotheses require targeted empirical testing across individual product "
                "categories. Overall, marketing architectures should measure cognitive structure directly rather than "
                "assuming customer tenure guarantees decision sophistication."
            ),
            "evidenceSummary": (
                "This paper is a conceptual review synthesizing empirical findings from psychological "
                "literature to establish a framework for consumer knowledge and decision-making."
            ),
            "evidenceLevel": "observational",
            "confidence": 0.92,
            "reviewStatus": "needs_review",
            "whatResearchFound": [
                "Consumer expertise is conceptually distinct from simple product-related experience.",
                "Expertise comprises five distinct cognitive dimensions: effort, structure, analysis, elaboration, and memory.",
                "Improving cognitive structure directly bolsters information processing efficiency.",
            ],
            "howYouMightApplyIt": [
                "Design distinct communication strategies for experienced users versus expert users.",
                "Reduce the cognitive effort required to navigate product choices.",
            ],
            "limitations": [
                "Conceptual synthesis; hypotheses require empirical verification in specific retail domains."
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
            "sourceRecordIds": ["doi_10_1086_209080"],
            "createdAt": datetime.now(timezone.utc),
        }
        self.storage.save_draft(self.sample_draft)

    def test_list_and_inspect_pending_drafts(self):
        """1 & 2: Read eligible drafts and inspect all required facets."""
        pending = list_pending_drafts(self.storage)
        self.assertEqual(len(pending), 1)
        self.assertEqual(pending[0]["id"], "draft_single_doi_10_1086_209080")

        # Fetch and verify full details
        details = get_draft_details(self.storage, "draft_single_doi_10_1086_209080")
        self.assertIsNotNone(details)
        self.assertIn("title", details)
        self.assertIn("summary", details)
        self.assertIn("evidenceLevel", details)
        self.assertIn("confidence", details)
        self.assertIn("whatResearchFound", details)
        self.assertIn("howYouMightApplyIt", details)
        self.assertIn("limitations", details)
        self.assertIn("sources", details)
        self.assertEqual(details["sources"][0]["url"], "https://doi.org/10.1086/209080")

    def test_approve_draft_success_and_provenance(self):
        """3, 4, & 5: Owner approval, schema validation, copy to concepts, provenance preservation."""
        reviewer_id = "editor@probit.app"
        concept_id, concept = approve_draft(
            storage=self.storage,
            draft_id="draft_single_doi_10_1086_209080",
            reviewer=reviewer_id,
            set_today=True,
        )

        # Verify concept ID is deterministic
        expected_concept_id = "concept_doi_10_1086_209080"
        self.assertEqual(concept_id, expected_concept_id)

        # Verify existence in concepts collection
        published = self.storage.fetch_published_concept(expected_concept_id)
        self.assertIsNotNone(published)

        # Check all learner-facing fields
        self.assertEqual(published["title"], self.sample_draft["title"])
        self.assertEqual(published["summary"], self.sample_draft["summary"])
        self.assertEqual(published["evidenceSummary"], self.sample_draft["evidenceSummary"])
        self.assertEqual(published["evidenceLevel"], "observational")
        self.assertEqual(len(published["whatResearchFound"]), 3)
        self.assertEqual(
            published["whatResearchFound"][0],
            "Consumer expertise is conceptually distinct from simple product-related experience.",
        )
        self.assertIn("Understanding these empirical dynamics", published["whyItMatters"])
        self.assertIn("• Design distinct communication strategies", published["application"])
        self.assertEqual(published["takeaway"], "Design distinct communication strategies for experienced users versus expert users.")
        self.assertGreater(len(published["reviewedOn"]), 5)
        self.assertEqual(len(published["sources"]), 1)
        self.assertEqual(published["sources"][0]["title"], "Dimensions of Consumer Expertise")
        self.assertEqual(published["sources"][0]["url"], "https://doi.org/10.1086/209080")

        # Check provenance and audit trail
        self.assertEqual(published["sourceDraftId"], "draft_single_doi_10_1086_209080")
        self.assertEqual(published["sourceRecordIds"], ["doi_10_1086_209080"])
        self.assertEqual(published["approvedBy"], reviewer_id)
        self.assertIn("approvedAt", published)
        self.assertEqual(published["status"], "published")

        # Verify original draft in concept_drafts was updated
        updated_draft = self.storage.fetch_draft("draft_single_doi_10_1086_209080")
        self.assertEqual(updated_draft["reviewStatus"], "approved")
        self.assertEqual(updated_draft["publishedConceptId"], expected_concept_id)
        self.assertEqual(updated_draft["approvedBy"], reviewer_id)

        # Verify today's concept was updated in app_config
        self.assertEqual(self.storage.get_today_concept_id(), expected_concept_id)

    def test_distinct_what_research_found_field(self):
        """1: Verify whatResearchFound is preserved as a distinct field separate from whyItMatters and application."""
        concept_id, concept = approve_draft(
            storage=self.storage,
            draft_id="draft_single_doi_10_1086_209080",
            reviewer="editor@probit.app",
        )

        published = self.storage.fetch_published_concept(concept_id)
        self.assertIsNotNone(published)

        # 1. Verify whatResearchFound exists and is a List[str]
        self.assertIn("whatResearchFound", published)
        self.assertIsInstance(published["whatResearchFound"], list)
        self.assertEqual(len(published["whatResearchFound"]), 3)
        self.assertEqual(
            published["whatResearchFound"][0],
            "Consumer expertise is conceptually distinct from simple product-related experience.",
        )

        # 2. Verify whyItMatters is distinct conceptual interpretation
        self.assertIn("whyItMatters", published)
        self.assertIsInstance(published["whyItMatters"], str)
        self.assertNotEqual(published["whyItMatters"], published["whatResearchFound"])
        self.assertIn("Understanding these empirical dynamics", published["whyItMatters"])

        # 3. Verify application is distinct practical guidance
        self.assertIn("application", published)
        self.assertIsInstance(published["application"], str)
        self.assertIn("Design distinct communication strategies", published["application"])

    def test_dry_run_preview_behavior(self):
        """3: Verify dry-run preview returns exact concept document without writing to Firestore or modifying draft."""
        from tools.research_ingestion.editorial.publisher import preview_concept_from_draft

        preview_doc = preview_concept_from_draft(
            storage=self.storage,
            draft_id="draft_single_doi_10_1086_209080",
            reviewer="preview-editor@probit.app",
        )

        # Confirm all 15 required fields exist in preview
        self.assertEqual(preview_doc["id"], "concept_doi_10_1086_209080")
        self.assertEqual(preview_doc["title"], self.sample_draft["title"])
        self.assertIn("whatResearchFound", preview_doc)
        self.assertIn("whyItMatters", preview_doc)
        self.assertIn("application", preview_doc)
        self.assertIn("takeaway", preview_doc)
        self.assertIn("sources", preview_doc)
        self.assertIn("sourceDraftId", preview_doc)
        self.assertEqual(preview_doc["approvedBy"], "preview-editor@probit.app")
        self.assertEqual(preview_doc["status"], "published")

        # Verify ZERO writes were made to concepts collection
        all_published = self.storage.fetch_all_published_concepts()
        self.assertEqual(len(all_published), 0)

        # Verify original draft in concept_drafts was NOT modified
        original_draft = self.storage.fetch_draft("draft_single_doi_10_1086_209080")
        self.assertEqual(original_draft["reviewStatus"], "needs_review")
        self.assertNotIn("publishedConceptId", original_draft)

    def test_authenticated_editor_identity_resolution(self):
        """2: Verify identity resolution from env, Firebase CLI, and spoofing prevention."""
        import os
        from unittest.mock import patch
        from tools.research_ingestion.config import get_authenticated_editor_identity

        # 1. Protected environment variable takes precedence
        with patch.dict(os.environ, {"PROBIT_EDITOR_IDENTITY": "admin-editor@probit.app"}):
            identity = get_authenticated_editor_identity()
            self.assertEqual(identity, "admin-editor@probit.app")

            # Mismatched requested reviewer raises ValueError
            with self.assertRaises(ValueError) as ctx:
                get_authenticated_editor_identity(requested_reviewer="unauthorized@attacker.com")
            self.assertIn("does not match protected environment identity", str(ctx.exception))

        # 2. Allow mock in test/dry-run mode
        from pathlib import Path
        with patch.dict(os.environ, {"PROBIT_EDITOR_IDENTITY": "", "EDITOR_EMAIL": ""}):
            with patch.object(Path, "is_file", return_value=False):
                mock_identity = get_authenticated_editor_identity(allow_mock=True)
                self.assertEqual(mock_identity, "test-editor@probit.app")

                # Live mode without credentials fails fast
                with self.assertRaises(ValueError) as ctx:
                    get_authenticated_editor_identity(allow_mock=False)
                self.assertIn("Unauthorized: Cannot verify editor identity", str(ctx.exception))

    def test_reject_draft_flow(self):
        """3: Editor rejection updates status with reason and never writes to concepts."""
        reviewer_id = "editor@probit.app"
        reason = "Methodology is purely observational without empirical validation."
        rejected = reject_draft(
            storage=self.storage,
            draft_id="draft_single_doi_10_1086_209080",
            reviewer=reviewer_id,
            reason=reason,
        )

        self.assertEqual(rejected["reviewStatus"], "rejected")
        self.assertEqual(rejected["rejectedBy"], reviewer_id)
        self.assertEqual(rejected["rejectionReason"], reason)
        self.assertIn("rejectedAt", rejected)

        # Verify zero documents written to concepts
        published_concepts = self.storage.fetch_all_published_concepts()
        self.assertEqual(len(published_concepts), 0)

        # Verify rejected draft is excluded from pending queue
        pending = list_pending_drafts(self.storage)
        self.assertEqual(len(pending), 0)

    def test_invalid_draft_fails_validation_without_writing_to_concepts(self):
        """4: Incomplete draft fails validation and aborts publishing."""
        invalid_draft = {
            "id": "draft_invalid_missing_sources",
            "title": "Title Without Any Sources",
            "summary": "Short summary text that is valid length but has no academic sources.",
            "evidenceSummary": "Empirical summary with adequate length.",
            "evidenceLevel": "meta_analysis",
            "reviewStatus": "ready_for_review",
            "whatResearchFound": ["Finding 1"],
            "howYouMightApplyIt": ["Takeaway 1"],
            "sources": [],  # Empty sources violates validation!
        }
        self.storage.save_draft(invalid_draft)

        with self.assertRaises(ValueError) as ctx:
            approve_draft(
                storage=self.storage,
                draft_id="draft_invalid_missing_sources",
                reviewer="editor@probit.app",
            )
        self.assertIn("source", str(ctx.exception).lower())

        # Verify zero writes to concepts
        self.assertEqual(len(self.storage.fetch_all_published_concepts()), 0)

    def test_idempotent_duplicate_approval(self):
        """8: Approving the same draft twice updates existing concept without duplicating."""
        reviewer_id = "editor@probit.app"

        # First approval
        id1, _ = approve_draft(
            storage=self.storage,
            draft_id="draft_single_doi_10_1086_209080",
            reviewer=reviewer_id,
        )
        self.assertEqual(len(self.storage.fetch_all_published_concepts()), 1)

        # Second approval of the same draft
        id2, _ = approve_draft(
            storage=self.storage,
            draft_id="draft_single_doi_10_1086_209080",
            reviewer=reviewer_id,
        )
        self.assertEqual(id1, id2)

        # Concepts collection count MUST remain exactly 1
        all_published = self.storage.fetch_all_published_concepts()
        self.assertEqual(len(all_published), 1)

    def test_unauthorized_access_security_contract(self):
        """6: Security rules contract verification (learners cannot read/write concept_drafts)."""
        # Read firestore.rules and verify rules contract
        from tools.research_ingestion.config import PROJECT_ROOT
        rules_path = PROJECT_ROOT / "firestore.rules"
        self.assertTrue(rules_path.is_file(), "firestore.rules must exist")

        with open(rules_path, "r", encoding="utf-8") as f:
            rules_content = f.read()

        # Verify concept_drafts rule is completely locked: allow read, write: if false;
        self.assertIn("match /concept_drafts/{draftId}", rules_content)
        draft_rule_idx = rules_content.find("match /concept_drafts/{draftId}")
        segment = rules_content[draft_rule_idx:draft_rule_idx + 120]
        self.assertIn("allow read, write: if false;", segment)

        # Verify concepts collection allows read to authenticated learners but write is false
        self.assertIn("match /concepts/{conceptId}", rules_content)
        concept_rule_idx = rules_content.find("match /concepts/{conceptId}")
        concept_segment = rules_content[concept_rule_idx:concept_rule_idx + 120]
        self.assertIn("allow write: if false;", concept_segment)

    def test_intro_sentence_length_and_separation_validation(self):
        """IntroSentence must not exceed 25 words and cannot duplicate the full summary."""
        long_summary = (
            "When given a default choice, most people stick with it. Behavioral scientists study why people "
            "frequently accept preselected settings in digital environments, consumer contracts, and organizational "
            "workflows. Across dozens of empirical experiments, researchers find that default options significantly "
            "increase adoption rates because they conserve mental effort and carry an implied endorsement from the choice architect. "
            "Cognitive structure (how knowledge is organized in the mind) plays an essential role in how novices evaluate "
            "complex trade-offs when facing decision fatigue. When individuals lack domain familiarity, thinking through all "
            "available options requires substantial cognitive effort, making standard alternatives far more appealing. "
            "System designers can use this insight to set responsible standards that support long-term consumer welfare "
            "without restricting user autonomy. However, defaults must never replace informed consent or clear transparency. "
            "In critical financial and medical decisions, individuals frequently override preselected options when high "
            "personal stakes or distinct personal preferences are present. Understanding these dynamics helps professionals "
            "distinguish between simple inertia and deliberate user choice across varied operational contexts."
        )
        # Test 1: PublishedConcept rejects introSentence identical to full summary
        with self.assertRaises(Exception) as ctx:
            PublishedConcept(
                id="concept_test_intro",
                title="Test Title",
                summary=long_summary,
                evidenceSummary="Evidence summary.",
                evidenceLevel="observational",
                whatResearchFound=["Finding 1"],
                whyItMatters="Why it matters.",
                application="Application.",
                limitations=["Limitation."],
                takeaway="Takeaway.",
                reviewedOn="September 19, 2026",
                sources=[{"title": "Source", "url": "https://doi.org/10.1000/182"}],
                introSentence=long_summary,
                sourceDraftId="draft_test",
                approvedBy="editor@probit.app",
                approvedAt="2026-09-19T00:00:00Z",
            )
        self.assertTrue("introSentence" in str(ctx.exception) or "full research summary" in str(ctx.exception))

        # Test 2: PublishedConcept rejects introSentence > 25 words
        long_intro = (
            "This is an introductory sentence that goes on and on and contains far too many words "
            "to be a concise hook for the hero card exceeding the limit."
        )
        with self.assertRaises(Exception) as ctx:
            PublishedConcept(
                id="concept_test_intro",
                title="Test Title",
                summary=long_summary,
                evidenceSummary="Evidence summary.",
                evidenceLevel="observational",
                whatResearchFound=["Finding 1"],
                whyItMatters="Why it matters.",
                application="Application.",
                limitations=["Limitation."],
                takeaway="Takeaway.",
                reviewedOn="September 19, 2026",
                sources=[{"title": "Source", "url": "https://doi.org/10.1000/182"}],
                introSentence=long_intro,
                sourceDraftId="draft_test",
                approvedBy="editor@probit.app",
                approvedAt="2026-09-19T00:00:00Z",
            )
        self.assertTrue("introSentence" in str(ctx.exception) or "25 words" in str(ctx.exception))

        # Test 3: format_concept_from_draft automatically sanitizes candidate intro that is the full summary or > 25 words
        draft_with_long_intro = dict(self.sample_draft)
        draft_with_long_intro["introSentence"] = long_summary
        concept = format_concept_from_draft(draft_with_long_intro, reviewer="editor@probit.app")
        self.assertLessEqual(len(concept.introSentence.split()), 25)
        self.assertNotEqual(concept.introSentence, concept.summary)
        self.assertEqual(concept.introSentence, "Product experience does not automatically equal consumer expertise.")

    def test_published_concept_supports_and_formats_professional_applications(self):
        """Rule: PublishedConcept and format_concept_from_draft handle verified professionalApplications properly."""
        # 1. Draft with verified professional applications
        draft_with_apps = dict(self.sample_draft)
        draft_with_apps["professionalApplications"] = {
            "marketing": "Design segmented messaging for experienced versus expert cohorts.",
            "product_design": "Structure settings to minimize cognitive effort for novice users.",
        }
        concept = format_concept_from_draft(draft_with_apps, reviewer="automated_verifier_v1")
        self.assertEqual(len(concept.professionalApplications), 2)
        self.assertEqual(
            concept.professionalApplications["marketing"],
            "Design segmented messaging for experienced versus expert cohorts.",
        )
        self.assertIn("product_design", concept.professionalApplications)

        # 2. Draft without professional applications defaults safely to {}
        draft_without_apps = dict(self.sample_draft)
        draft_without_apps.pop("professionalApplications", None)
        concept_empty = format_concept_from_draft(draft_without_apps, reviewer="automated_verifier_v1")
        self.assertEqual(concept_empty.professionalApplications, {})


if __name__ == "__main__":
    unittest.main()


