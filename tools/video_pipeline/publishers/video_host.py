"""Temporary Public HTTPS Video Uploader for Instagram Reels & LinkedIn Webhooks.

Instagram (via Make.com or Meta Graph API) requires a public HTTPS URL pointing
directly to the MP4 file. This module uploads the rendered MP4 to a free,
zero-config temporary file host (tmpfiles.org / litterbox.catbox.moe) and returns
the direct HTTPS download URL.
"""

import logging
from pathlib import Path
from typing import Optional

import requests

logger = logging.getLogger("probit.video.host")


def upload_video_for_social(video_path: Path) -> Optional[str]:
    """Upload an MP4 file and return a direct public HTTPS URL, or None on failure."""
    if not video_path.is_file():
        logger.warning(f"Video file not found for public upload: {video_path}")
        return None

    # 1. Try litterbox.catbox.moe (free 72-hour direct MP4 hosting, great for Reels/LinkedIn)
    try:
        with open(video_path, "rb") as f:
            resp = requests.post(
                "https://litterbox.catbox.moe/resources/internals/api.php",
                data={"reqtype": "fileupload", "time": "72h"},
                files={"fileToUpload": (video_path.name, f, "video/mp4")},
                timeout=120,
            )
        if resp.status_code == 200 and resp.text.strip().startswith("https://"):
            url = resp.text.strip()
            logger.info(f"Uploaded MP4 to temporary public host (litterbox): {url}")
            return url
    except Exception as exc:
        logger.warning(f"litterbox upload failed ({exc}); trying tmpfiles.org fallback.")

    # 2. Fallback: tmpfiles.org
    try:
        with open(video_path, "rb") as f:
            resp = requests.post(
                "https://tmpfiles.org/api/v1/upload",
                files={"file": (video_path.name, f, "video/mp4")},
                timeout=120,
            )
        if resp.status_code == 200:
            raw_url = resp.json().get("data", {}).get("url", "")
            if raw_url.startswith("https://tmpfiles.org/"):
                direct_url = raw_url.replace("https://tmpfiles.org/", "https://tmpfiles.org/dl/", 1)
                logger.info(f"Uploaded MP4 to temporary public host (tmpfiles): {direct_url}")
                return direct_url
    except Exception as exc:
        logger.warning(f"tmpfiles.org upload failed ({exc}).")

    return None
