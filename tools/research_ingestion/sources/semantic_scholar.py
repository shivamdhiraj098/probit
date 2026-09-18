"""Semantic Scholar API connector for enriching research records."""

import logging
from typing import Any, Dict, Optional
import requests
from urllib3.util import Retry
from requests.adapters import HTTPAdapter

from tools.research_ingestion.config import SEMANTIC_SCHOLAR_API_KEY

logger = logging.getLogger("probit.ingestion.semanticscholar")

SEMANTIC_SCHOLAR_API = "https://api.semanticscholar.org/graph/v1/paper"


def create_session() -> requests.Session:
    """Create session with retry logic."""
    session = requests.Session()
    retries = Retry(
        total=3,
        backoff_factor=1.5,
        status_forcelist=[429, 500, 502, 503, 504],
        raise_on_status=False,
    )
    adapter = HTTPAdapter(max_retries=retries)
    session.mount("https://", adapter)
    session.mount("http://", adapter)
    return session


def enrich_record(
    record: Dict[str, Any],
    session: Optional[requests.Session] = None,
) -> Dict[str, Any]:
    """Enrich candidate with citations, TLDR, abstract, and Semantic Scholar ID."""
    doi = record.get("doi")
    if not doi:
        return record

    s = session or create_session()
    headers: Dict[str, str] = {}
    if SEMANTIC_SCHOLAR_API_KEY:
        headers["x-api-key"] = SEMANTIC_SCHOLAR_API_KEY

    params = {
        "fields": "paperId,title,abstract,year,citationCount,influentialCitationCount,tldr,openAccessPdf"
    }

    url = f"{SEMANTIC_SCHOLAR_API}/DOI:{doi}"
    try:
        response = s.get(url, params=params, headers=headers, timeout=12)
        if response.status_code == 200:
            data = response.json()
            record["semanticScholarId"] = data.get("paperId")

            # Fill missing abstract if available
            if not record.get("abstract") and data.get("abstract"):
                record["abstract"] = data.get("abstract").strip()

            # Fill open access URL if available
            oa_pdf = data.get("openAccessPdf")
            if oa_pdf and isinstance(oa_pdf, dict) and not record.get("openAccessUrl"):
                record["openAccessUrl"] = oa_pdf.get("url")

            record["citationCount"] = data.get("citationCount", 0)
            record["influentialCitationCount"] = data.get("influentialCitationCount", 0)

            tldr = data.get("tldr")
            if tldr and isinstance(tldr, dict) and tldr.get("text"):
                record["tldr"] = tldr.get("text").strip()

            logger.info(f"Enriched DOI {doi} with Semantic Scholar data (citations={record['citationCount']})")
        elif response.status_code == 404:
            logger.debug(f"DOI {doi} not found in Semantic Scholar.")
        else:
            logger.warning(f"Semantic Scholar HTTP {response.status_code} for DOI {doi}")
    except Exception as exc:
        logger.warning(f"Semantic Scholar connection notice for DOI {doi}: {exc}")

    return record
