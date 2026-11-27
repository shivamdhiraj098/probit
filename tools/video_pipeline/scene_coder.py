"""Hand-Crafted Scene Animation Code Loader for Probit 60-Second Videos.

Loads art-directed HTML5 Canvas / SVG / Three.js scene code directly from
`tools/video_pipeline/episodes/<slug>/scenes.json` (or `story.html`), with zero
automated external LLM API calls.
"""

import json
import logging
from pathlib import Path
from typing import Any, Dict, List, Optional

from tools.video_pipeline.script_generator import EPISODES_DIR, VideoStoryboard

logger = logging.getLogger("probit.video.scene_coder")


def load_custom_story_html(episode_slug: Optional[str]) -> Optional[Path]:
    """Return path to a bespoke full-screen `story.html` if crafted for this episode."""
    if not episode_slug:
        return None
    html_path = EPISODES_DIR / episode_slug / "story.html"
    if html_path.is_file():
        logger.info(f"Using bespoke hand-crafted story.html for episode '{episode_slug}'.")
        return html_path
    return None


def generate_scene_renderers(
    storyboard: VideoStoryboard,
    style: Dict[str, Any],
    dry_run: bool = False,
    episode_slug: Optional[str] = None,
) -> List[str]:
    """Load hand-crafted per-scene JS Canvas renderers from `episodes/<slug>/scenes.json` if present."""
    num_scenes = len(storyboard.scenes)
    if episode_slug:
        scenes_file = EPISODES_DIR / episode_slug / "scenes.json"
        if scenes_file.is_file():
            raw = json.loads(scenes_file.read_text(encoding="utf-8"))
            funcs = raw.get("sceneFunctions") or []
            logger.info(f"Loaded {len(funcs)} hand-crafted Canvas scene(s) from {scenes_file}.")
            return [funcs[i] if i < len(funcs) else "" for i in range(num_scenes)]

    return [""] * num_scenes
