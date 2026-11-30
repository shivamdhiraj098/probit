"""Unified Make.com Webhook Publisher for Instagram Reels & LinkedIn.

Sends a single structured JSON payload to `MAKE_SOCIAL_WEBHOOK_URL` containing:
- `video_url`: Direct public HTTPS URL to the rendered 1080x1920 MP4
- `title`: Short title of today's marketing research paper
- `caption`: Instagram Reels caption with hashtags & source citation
- `linkedin_text`: Professional LinkedIn post text with key insight & citation
- `youtube_url`: Published YouTube Shorts link (if available)
- `day_number` & `style_name`: Series metadata

In Make.com, connect this one Custom Webhook to:
  1. Instagram for Business -> Create a Reel Post (video_url + caption)
  2. LinkedIn -> Create a Share / Video Post (linkedin_text + video_url/youtube_url)
"""

import logging
import os
from typing import Any, Dict, Optional

import requests

logger = logging.getLogger("probit.video.make_webhook")


def publish_to_make_webhook(
    video_url: Optional[str],
    title: str,
    caption: str,
    linkedin_text: str,
    youtube_url: Optional[str],
    day_number: int,
    style_name: str,
    dry_run: bool = False,
) -> Dict[str, Any]:
    """Trigger Make.com webhook to auto-post to Instagram Reels and LinkedIn."""
    if dry_run:
        logger.info("[Dry-Run] Would POST video payload to MAKE_SOCIAL_WEBHOOK_URL (Instagram + LinkedIn).")
        return {"platform": "instagram_and_linkedin", "status": "dry_run_skipped"}

    webhook_url = os.environ.get("MAKE_SOCIAL_WEBHOOK_URL", "").strip()
    if not webhook_url:
        logger.warning("MAKE_SOCIAL_WEBHOOK_URL not configured; skipping Make.com Instagram/LinkedIn publish.")
        return {"platform": "instagram_and_linkedin", "status": "skipped_missing_webhook"}

    payload = {
        "video_url": video_url or "",
        "title": title,
        "caption": caption[:2200],
        "linkedin_text": linkedin_text[:2800],
        "youtube_url": youtube_url or "",
        "day_number": day_number,
        "style_name": style_name,
    }

    try:
        resp = requests.post(webhook_url, json=payload, timeout=30)
        resp.raise_for_status()
        logger.info(f"Triggered Make.com Instagram + LinkedIn webhook successfully (HTTP {resp.status_code}).")
        return {
            "platform": "instagram_and_linkedin",
            "status": "triggered",
            "httpStatus": resp.status_code,
            "videoUrl": video_url,
        }
    except Exception as exc:
        logger.error(f"Failed to trigger Make.com webhook: {exc}")
        return {"platform": "instagram_and_linkedin", "status": "failed", "error": str(exc)}
