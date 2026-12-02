"""OpenAlex API connector for discovering marketing research."""

import logging
import re
from typing import Any, Dict, List, Optional
import requests
from urllib3.util import Retry
from requests.adapters import HTTPAdapter

from tools.research_ingestion.config import POLITE_EMAIL

logger = logging.getLogger("probit.ingestion.openalex")

OPENALEX_API_URL = "https://api.openalex.org/works"

MARKETING_TOPICS = [
    "marketing",
    "advertising",
    "branding",
    "consumer behaviour",
    "consumer behavior",
    "pricing",
    "marketing strategy",
    "digital marketing",
    "customer decision-making",
    "marketing measurement",
]


def create_session() -> requests.Session:
    """Create requests session with exponential backoff and retry strategy."""
    session = requests.Session()
    retries = Retry(
        total=3,
        backoff_factor=1.0,
        status_forcelist=[429, 500, 502, 503, 504],
        raise_on_status=False,
    )
    adapter = HTTPAdapter(max_retries=retries)
    session.mount("https://", adapter)
    session.mount("http://", adapter)
    return session


def normalize_doi(raw_doi: Optional[str]) -> Optional[str]:
    """Normalize DOI string to lowercase, clean prefix format (e.g. 10.xxxx/yyyy)."""
    if not raw_doi:
        return None
    doi = raw_doi.strip().lower()
    doi = re.sub(r"^https?://(dx\.)?doi\.org/", "", doi)
    doi = doi.strip("/ ")
    return doi if doi else None


def normalize_openalex_id(raw_id: Optional[str]) -> Optional[str]:
    """Normalize OpenAlex ID into canonical form."""
    if not raw_id:
        return None
    cleaned = raw_id.strip()
    return cleaned


def restore_abstract(inverted_index: Optional[Dict[str, List[int]]]) -> str:
    """Reconstruct continuous plain-text abstract from OpenAlex inverted index."""
    if not inverted_index:
        return ""
    token_positions: List[tuple[int, str]] = []
    for word, positions in inverted_index.items():
        for pos in positions:
            token_positions.append((pos, word))
    token_positions.sort(key=lambda item: item[0])
    return " ".join(word for _, word in token_positions)


def infer_study_type(title: str, abstract: str, work_type: str) -> str:
    """Infer evidence study type adhering to Probit hierarchy."""
    text = f"{title.lower()} {abstract.lower()}"
    if "meta-analysis" in text or "meta analysis" in text or "meta-analytic" in text:
        return "meta_analysis"
    if "systematic review" in text or work_type == "review":
        return "systematic_review"
    if any(term in text for term in ["randomized", "experiment 1", "field experiment", "lab experiment", "controlled trial"]):
        return "randomized_experiment"
    return "observational"


def search_candidates(
    query: Optional[str] = None,
    limit: int = 10,
    page: int = 1,
    session: Optional[requests.Session] = None,
) -> List[Dict[str, Any]]:
    """Discover marketing research papers via OpenAlex with pagination and polite rate limits."""
    s = session or create_session()
    headers = {
        "User-Agent": f"ProbitResearchPipeline/1.0 (mailto:{POLITE_EMAIL})",
    }

    search_query = query if query else " OR ".join(MARKETING_TOPICS[:4])
    clean_doi = normalize_doi(query) if query and ("10." in query or "doi.org" in query) else None

    logger.info(f"Querying OpenAlex with search query: '{search_query}' (limit={limit}, page={page})")
    try:
        if clean_doi:
            response = s.get(f"{OPENALEX_API_URL}/https://doi.org/{clean_doi}", headers=headers, timeout=15)
            if response.status_code == 200:
                data = {"results": [response.json()]}
            else:
                logger.warning(f"OpenAlex direct DOI lookup for '{clean_doi}' returned HTTP {response.status_code}")
                data = {"results": []}
        else:
            params = {
                "search": search_query,
                "per_page": min(limit, 50),
                "page": max(1, int(page)),
                "sort": "cited_by_count:desc",
                "filter": "has_doi:true,has_abstract:true",
            }
            response = s.get(OPENALEX_API_URL, params=params, headers=headers, timeout=15)
            if response.status_code != 200:
                logger.error(f"OpenAlex HTTP {response.status_code}: {response.text[:200]}")
                return []
            data = response.json()
    except Exception as exc:
        logger.error(f"OpenAlex connection error: {exc}")
        return []

    candidates = []
    for item in data.get("results", []):
        doi = normalize_doi(item.get("doi"))
        openalex_id = normalize_openalex_id(item.get("id"))
        title = (item.get("title") or "Untitled").strip()
        abstract = restore_abstract(item.get("abstract_inverted_index"))
        work_type = item.get("type") or "article"
        study_type = infer_study_type(title, abstract, work_type)

        authors = []
        for authorship in item.get("authorships", []):
            author_name = authorship.get("author", {}).get("display_name")
            if author_name:
                authors.append(author_name.strip())

        journal = "Unknown Journal"
        venue = item.get("primary_location", {}).get("source") or {}
        if venue.get("display_name"):
            journal = venue.get("display_name").strip()

        open_access = item.get("open_access", {})
        oa_url = open_access.get("oa_url")
        source_url = item.get("doi") or item.get("id")

        topics = []
        for topic in item.get("topics", []):
            name = topic.get("display_name")
            if name:
                topics.append(name.strip())

        candidate = {
            "openAlexId": openalex_id,
            "semanticScholarId": None,
            "doi": doi,
            "title": title,
            "authors": authors,
            "abstract": abstract,
            "publicationYear": item.get("publication_year"),
            "journal": journal,
            "studyType": study_type,
            "topics": topics,
            "sourceUrl": source_url,
            "openAccessUrl": oa_url,
            "status": "candidate",
            "duplicateOf": None,
        }
        candidates.append(candidate)

    logger.info(f"Retrieved {len(candidates)} candidate research records from OpenAlex.")
    return candidates
