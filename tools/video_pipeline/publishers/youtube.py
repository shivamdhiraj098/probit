"""Automated YouTube Shorts Publisher via YouTube Data API v3.

Required environment variables / GitHub Secrets:
- YOUTUBE_CLIENT_ID
- YOUTUBE_CLIENT_SECRET
- YOUTUBE_REFRESH_TOKEN
"""

import logging
import os
from pathlib import Path
from typing import Any, Dict, List

logger = logging.getLogger("probit.video.youtube")


def publish_to_youtube_shorts(
    video_path: Path,
    title: str,
    description: str,
    tags: List[str],
    privacy_status: str = "public",
    dry_run: bool = False,
) -> Dict[str, Any]:
    """Upload a vertical 60-second MP4 to YouTube Shorts."""
    if dry_run:
        logger.info(f"[Dry-Run] Would upload '{video_path}' to YouTube Shorts: '{title}'")
        return {"platform": "youtube", "status": "dry_run_skipped", "videoId": None}

    client_id = os.environ.get("YOUTUBE_CLIENT_ID")
    client_secret = os.environ.get("YOUTUBE_CLIENT_SECRET")
    refresh_token = os.environ.get("YOUTUBE_REFRESH_TOKEN")

    if not all([client_id, client_secret, refresh_token]):
        logger.warning("YouTube API credentials not configured; skipping YouTube upload.")
        return {
            "platform": "youtube",
            "status": "skipped_missing_credentials",
            "videoId": None,
        }

    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build
    from googleapiclient.http import MediaFileUpload

    creds = Credentials(
        token=None,
        refresh_token=refresh_token,
        token_uri="https://oauth2.googleapis.com/token",
        client_id=client_id,
        client_secret=client_secret,
        scopes=["https://www.googleapis.com/auth/youtube.upload"],
    )

    youtube = build("youtube", "v3", credentials=creds)
    clean_tags = [t.lstrip("#") for t in tags if t]
    if "Shorts" not in clean_tags:
        clean_tags.append("Shorts")

    body = {
        "snippet": {
            "title": title[:100],
            "description": description[:4800],
            "tags": clean_tags[:20],
            "categoryId": "27",  # Education
        },
        "status": {
            "privacyStatus": privacy_status,
            "selfDeclaredMadeForKids": False,
        },
    }

    media = MediaFileUpload(str(video_path), mimetype="video/mp4", resumable=True)
    request = youtube.videos().insert(part="snippet,status", body=body, media_body=media)
    response = request.execute()
    video_id = response.get("id")
    logger.info(f"Published YouTube Short successfully: https://youtube.com/shorts/{video_id}")
    return {
        "platform": "youtube",
        "status": "published",
        "videoId": video_id,
        "url": f"https://youtube.com/shorts/{video_id}",
    }
