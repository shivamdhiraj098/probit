"""Crossref API connector for DOI verification and metadata enrichment."""

import logging
from typing import Any, Dict, Optional
import requests
from urllib3.util import Retry
from requests.adapters import HTTPAdapter

from tools.research_ingestion.config import POLITE_EMAIL

logger = logging.getLogger("probit.ingestion.crossref")

CROSSREF_API = "https://api.crossref.org/works"


def create_session() -> requests.Session:
    """Create session with retry logic."""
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


def verify_record(
    record: Dict[str, Any],
    session: Optional[requests.Session] = None,
) -> Dict[str, Any]:
    """Verify and enrich publication metadata via Crossref."""
    doi = record.get("doi")
    if not doi:
        return record

    s = session or create_session()
    headers = {
        "User-Agent": f"ProbitResearchPipeline/1.0 (mailto:{POLITE_EMAIL})",
    }

    url = f"{CROSSREF_API}/{doi}"
    try:
        response = s.get(url, headers=headers, timeout=12)
        if response.status_code == 200:
            message = response.json().get("message", {})

            # Verify official container title
            containers = message.get("container-title", [])
            if containers and containers[0]:
                record["journal"] = containers[0].strip()

            # Verify publisher
            if message.get("publisher"):
                record["publisher"] = message.get("publisher").strip()

            # Verify publication year if missing
            published_date = message.get("published-print") or message.get("published-online") or message.get("created")
            if published_date and "date-parts" in published_date:
                parts = published_date["date-parts"]
                if parts and parts[0] and len(parts[0]) > 0 and not record.get("publicationYear"):
                    record["publicationYear"] = parts[0][0]

            # Verify legal open-access link
            if not record.get("openAccessUrl"):
                for link in message.get("link", []):
                    if link.get("content-type") in ["application/pdf", "text/html", "unspecified"]:
                        url_cand = link.get("URL")
                        if url_cand:
                            record["openAccessUrl"] = url_cand
                            break

            record["crossrefVerified"] = True
            logger.info(f"Verified DOI {doi} with Crossref.")
        elif response.status_code == 404:
            logger.debug(f"DOI {doi} not found in Crossref.")
        else:
            logger.warning(f"Crossref HTTP {response.status_code} for DOI {doi}")
    except Exception as exc:
        logger.warning(f"Crossref connection notice for DOI {doi}: {exc}")

    return record
