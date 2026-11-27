"""Automated Instagram Reels Publisher via Meta Instagram Graph API.

Required environment variables / GitHub Secrets:
- INSTAGRAM_ACCOUNT_ID (Instagram Business/Creator Account ID)
- INSTAGRAM_ACCESS_TOKEN (Long-lived Page/IG Graph API token)
- PUBLIC_VIDEO_BASE_URL or Firebase Storage bucket (Meta requires a public HTTPS video URL)
"""

import logging
import os
import time
from typing import Any, Dict, Optional

import requests

logger = logging.getLogger("probit.video.instagram")

GRAPH_API_VERSION = "v21.0"


def publish_to_instagram_reels(
    public_video_url: Optional[str],
    caption: str,
    dry_run: bool = False,
) -> Dict[str, Any]:
    """Create a REELS media container, wait for processing, and publish to Instagram."""
    if dry_run:
        logger.info(f"[Dry-Run] Would publish Instagram Reel from URL '{public_video_url}'.")
        return {"platform": "instagram", "status": "dry_run_skipped", "mediaId": None}

    ig_user_id = os.environ.get("INSTAGRAM_ACCOUNT_ID")
    access_token = os.environ.get("INSTAGRAM_ACCESS_TOKEN")

    if not ig_user_id or not access_token:
        logger.warning("Instagram Graph API credentials not configured; skipping Instagram upload.")
        return {
            "platform": "instagram",
            "status": "skipped_missing_credentials",
            "mediaId": None,
        }

    if not public_video_url:
        logger.warning("No public HTTPS video URL available for Instagram Graph API; skipping.")
        return {
            "platform": "instagram",
            "status": "skipped_missing_video_url",
            "mediaId": None,
        }

    base = f"https://graph.facebook.com/{GRAPH_API_VERSION}"

    # 1. Create Reels container
    create_resp = requests.post(
        f"{base}/{ig_user_id}/media",
        data={
            "media_type": "REELS",
            "video_url": public_video_url,
            "caption": caption[:2200],
            "share_to_feed": "true",
            "access_token": access_token,
        },
        timeout=30,
    )
    create_resp.raise_for_status()
    creation_id = create_resp.json().get("id")

    # 2. Poll container status until FINISHED (max ~2 minutes)
    for _ in range(24):
        status_resp = requests.get(
            f"{base}/{creation_id}",
            params={"fields": "status_code", "access_token": access_token},
            timeout=15,
        )
        status_resp.raise_for_status()
        code = status_resp.json().get("status_code")
        if code == "FINISHED":
            break
        if code == "ERROR":
            raise RuntimeError(f"Instagram Reels processing failed for container {creation_id}.")
        time.sleep(5)

    # 3. Publish container
    pub_resp = requests.post(
        f"{base}/{ig_user_id}/media_publish",
        data={"creation_id": creation_id, "access_token": access_token},
        timeout=30,
    )
    pub_resp.raise_for_status()
    media_id = pub_resp.json().get("id")
    logger.info(f"Published Instagram Reel successfully (media_id={media_id}).")
    return {"platform": "instagram", "status": "published", "mediaId": media_id}
