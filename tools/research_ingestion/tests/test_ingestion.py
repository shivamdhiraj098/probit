"""Unit tests for Probit Research Ingestion (Phase 1) using mocked API responses."""

import unittest
from unittest.mock import MagicMock, patch

from tools.research_ingestion.sources.openalex import (
    normalize_doi,
    normalize_openalex_id,
    restore_abstract,
    infer_study_type,
    search_candidates,
)
from tools.research_ingestion.sources.semantic_scholar import enrich_record
from tools.research_ingestion.sources.crossref import verify_record
from tools.research_ingestion.dedup import (
    normalize_title,
    extract_first_author_surname,
    generate_stable_id,
    check_duplicate,
)
from tools.research_ingestion.storage import IngestionStorage


class TestPhase1Ingestion(unittest.TestCase):

    def test_normalize_doi_and_ids(self):
        self.assertEqual(normalize_doi("https://doi.org/10.1017/bpp.2018.43"), "10.1017/bpp.2018.43")
        self.assertEqual(normalize_doi("http://dx.doi.org/10.1177/0022242918815886/ "), "10.1177/0022242918815886")
        self.assertIsNone(normalize_doi(None))
        self.assertEqual(normalize_openalex_id("  https://openalex.org/W2911964249  "), "https://openalex.org/W2911964249")

    def test_restore_abstract_and_study_type(self):
        inverted = {"Defaults": [0], "influence": [1], "consumer": [2], "decisions": [3]}
        self.assertEqual(restore_abstract(inverted), "Defaults influence consumer decisions")

        self.assertEqual(infer_study_type("When defaults influence: a meta-analysis", "", "article"), "meta_analysis")
        self.assertEqual(infer_study_type("Systematic review of digital branding", "", "review"), "systematic_review")
        self.assertEqual(infer_study_type("A randomized controlled field experiment", "", "article"), "randomized_experiment")
        self.assertEqual(infer_study_type("Observations on price trends", "", "article"), "observational")

    def test_stable_id_generation(self):
        id_from_doi = generate_stable_id("10.1017/bpp.2018.43", "W123", "Title")
        self.assertEqual(id_from_doi, "doi_10_1017_bpp_2018_43")

        id_from_oa = generate_stable_id(None, "https://openalex.org/W2911964249", "Title")
        self.assertEqual(id_from_oa, "oa_https_openalex_org_w2911964249")

    def test_strict_six_step_duplicate_hierarchy(self):
        existing = [{
            "id": "rec_target",
            "doi": "10.1017/bpp.2018.43",
            "openAlexId": "https://openalex.org/W2911964249",
            "semanticScholarId": "S2_CORPUS_123",
            "title": "When and Why Defaults Influence Decisions: A Meta-Analysis of Default Effects",
            "authors": ["Jon M. Jachimowicz", "Shannon Duncan"],
            "publicationYear": 2019,
            "topics": ["Marketing", "Consumer psychology", "Decision making"],
            "abstract": "We analyze fifty eight studies on default effects in consumer choice architectures.",
        }]

        # 1. Test DOI match
        dup1 = check_duplicate({"doi": "10.1017/BPP.2018.43"}, existing)
        self.assertIsNotNone(dup1)
        self.assertIn("1. Exact DOI match", dup1[1])

        # 2. Test OpenAlex ID match
        dup2 = check_duplicate({"doi": "10.9999/other", "openAlexId": "https://openalex.org/W2911964249"}, existing)
        self.assertIsNotNone(dup2)
        self.assertIn("2. Exact OpenAlex ID match", dup2[1])

        # 3. Test Semantic Scholar ID match
        dup3 = check_duplicate({"doi": "10.9999/other", "semanticScholarId": "S2_CORPUS_123"}, existing)
        self.assertIsNotNone(dup3)
        self.assertIn("3. Exact Semantic Scholar ID match", dup3[1])

        # 4. Test Normalized Title match
        dup4 = check_duplicate({
            "doi": "10.9999/diff",
            "title": "When and why default effects influence decisions a meta analysis of default effect",
        }, existing)
        self.assertIsNotNone(dup4)
        self.assertIn("4. High normalized title similarity", dup4[1])

        # 5. Test Author and Year match with partial title
        dup5 = check_duplicate({
            "doi": "10.9999/diff",
            "title": "When and Why Defaults Influence Decisions",
            "authors": ["J. Jachimowicz"],
            "publicationYear": 2019,
        }, existing)
        self.assertIsNotNone(dup5)
        self.assertIn("5. Author", dup5[1])

        # 6. Test Novel paper
        novel = check_duplicate({
            "doi": "10.1016/j.jbusres.2023.114123",
            "openAlexId": "https://openalex.org/W999999999",
            "title": "The Impact of Algorithmic Pricing on Customer Trust",
            "authors": ["Elena Rostova"],
            "publicationYear": 2023,
            "topics": ["Pricing", "Algorithms"],
            "abstract": "We study customer perceptions when dynamic pricing algorithms adjust rates.",
        }, existing)
        self.assertIsNone(novel)

    def test_mocked_openalex_discovery(self):
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "results": [{
                "id": "https://openalex.org/W100",
                "doi": "https://doi.org/10.1016/j.sample.2021.01",
                "title": "Digital Advertising and Consumer Memory",
                "type": "article",
                "publication_year": 2021,
                "authorships": [{"author": {"display_name": "Maria Garcia"}}],
                "primary_location": {"source": {"display_name": "Journal of Advertising"}},
                "open_access": {"oa_url": "https://sample.org/paper.pdf"},
                "topics": [{"display_name": "Digital Marketing"}],
                "abstract_inverted_index": {"Digital": [0], "ads": [1], "boost": [2], "recall.": [3]},
            }]
        }

        mock_session = MagicMock()
        mock_session.get.return_value = mock_response

        candidates = search_candidates(query="advertising", limit=1, session=mock_session)
        self.assertEqual(len(candidates), 1)
        self.assertEqual(candidates[0]["doi"], "10.1016/j.sample.2021.01")
        self.assertEqual(candidates[0]["journal"], "Journal of Advertising")
        self.assertEqual(candidates[0]["abstract"], "Digital ads boost recall.")

    def test_mocked_semantic_scholar_enrichment(self):
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "paperId": "S2_CORPUS_888",
            "citationCount": 142,
            "influentialCitationCount": 15,
            "tldr": {"text": "Digital advertising significantly increases brand recognition."},
            "openAccessPdf": {"url": "https://semanticscholar.org/open.pdf"},
        }
        mock_session = MagicMock()
        mock_session.get.return_value = mock_response

        cand = {"doi": "10.1016/j.sample.2021.01"}
        enriched = enrich_record(cand, session=mock_session)
        self.assertEqual(enriched["semanticScholarId"], "S2_CORPUS_888")
        self.assertEqual(enriched["citationCount"], 142)
        self.assertEqual(enriched["tldr"], "Digital advertising significantly increases brand recognition.")
        self.assertEqual(enriched["openAccessUrl"], "https://semanticscholar.org/open.pdf")

    def test_mocked_crossref_verification(self):
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "message": {
                "container-title": ["Journal of Marketing Research"],
                "publisher": "SAGE Publications",
                "published-print": {"date-parts": [[2021, 5]]},
                "link": [{"content-type": "application/pdf", "URL": "https://sage.com/paper.pdf"}],
            }
        }
        mock_session = MagicMock()
        mock_session.get.return_value = mock_response

        cand = {"doi": "10.1177/00222437210001"}
        verified = verify_record(cand, session=mock_session)
        self.assertEqual(verified["journal"], "Journal of Marketing Research")
        self.assertEqual(verified["publisher"], "SAGE Publications")
        self.assertEqual(verified["publicationYear"], 2021)
        self.assertTrue(verified.get("crossrefVerified"))

    def test_idempotent_storage_persistence(self):
        storage = IngestionStorage(dry_run=True)
        record = {
            "doi": "10.1017/bpp.2018.43",
            "openAlexId": "W2911964249",
            "title": "When and Why Defaults Influence Decisions",
            "status": "candidate",
        }

        doc_id1 = storage.save_record(record)
        self.assertEqual(len(storage.local_cache), 1)

        # Run save a second time on the same record with enriched status
        record["status"] = "enriched"
        doc_id2 = storage.save_record(record)

        self.assertEqual(doc_id1, doc_id2)
        # Verify it updated the existing record rather than creating a duplicate
        self.assertEqual(len(storage.local_cache), 1)
        self.assertEqual(storage.local_cache[doc_id1]["status"], "enriched")

    @patch("tools.research_ingestion.storage.get_db", return_value=None)
    def test_live_mode_stops_without_credentials(self, mock_get_db):
        with self.assertRaises(RuntimeError) as ctx:
            IngestionStorage(dry_run=False)
        self.assertIn("Firebase credentials not found", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
