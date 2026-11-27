"""60-Second Storyboard Loader for Probit Daily Research Videos.

Loads hand-crafted, user-approved storyboards from `tools/video_pipeline/episodes/<slug>/storyboard.json`
(no automated LLM API calls). Falls back to a deterministic template only if no episode file is provided.
"""

import json
import logging
from pathlib import Path
import re
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field

logger = logging.getLogger("probit.video.script")

PUNCHY_INTRO = "We turn groundbreaking research into 60-second stories."
STANDARD_OUTRO = "Follow for more videos like this."
EPISODES_DIR = Path(__file__).resolve().parent / "episodes"


class StoryScene(BaseModel):
    sceneNumber: int
    role: str = Field(..., description="hook | pop_culture | research | takeaway | outro")
    headline: str = Field(..., description="Short 3-5 word visual cue/chapter title")
    visualCue: str = Field(default="human_chat")
    visualAction: str = Field(
        default="",
        description="Visual direction describing animated human figures, poses, props, and environment",
    )
    statCallout: str = Field(default="")
    narration: str = Field(..., description="Spoken voiceover line for this scene")


class VideoStoryboard(BaseModel):
    conceptId: str
    title: str
    styleIndex: int
    styleName: str
    dayNumber: int
    totalStyles: int = 31
    citation: str
    youtubeTitle: str
    captionDescription: str
    hashtags: List[str] = Field(default_factory=list)
    scenes: List[StoryScene]


def _extract_citation(concept: Dict[str, Any]) -> str:
    sources = concept.get("sources") or []
    if sources and isinstance(sources[0], dict):
        s_title = sources[0].get("title", "")
        s_url = sources[0].get("url", "")
        if s_title:
            return s_title[:90]
        if s_url:
            return s_url
    return concept.get("title", "Peer-Reviewed Marketing Study")[:90]


def load_episode_storyboard(episode_slug: str) -> VideoStoryboard:
    """Load an approved hand-crafted storyboard JSON for the given episode slug."""
    sb_path = EPISODES_DIR / episode_slug / "storyboard.json"
    if not sb_path.is_file():
        raise FileNotFoundError(f"Episode storyboard not found: {sb_path}")
    raw = json.loads(sb_path.read_text(encoding="utf-8"))
    logger.info(f"Loaded hand-crafted storyboard from {sb_path}")
    return VideoStoryboard(**raw)


def generate_storyboard(
    concept: Dict[str, Any],
    style: Dict[str, Any],
    day_number: int,
    dry_run: bool = False,
    episode_slug: Optional[str] = None,
) -> VideoStoryboard:
    """Load an approved episode storyboard if provided, else build a deterministic draft."""
    if episode_slug:
        return load_episode_storyboard(episode_slug)

    title = concept.get("title") or "Why Small Brand Details Drive Big Decisions"
    summary = (concept.get("summary") or "").strip()
    takeaway = (concept.get("takeaway") or "Focus on authentic, evidence-backed customer touchpoints.").strip()
    citation = _extract_citation(concept)

    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", summary) if s.strip()]
    research_line = (
        " ".join(sentences[:2])
        if sentences
        else "Researchers found that subtle psychological cues dramatically shift how consumers trust and engage with brands."
    )
    hook_q = f"Why does {title.lower().rstrip('?.!')}?" if not title.endswith("?") else title

    scenes = [
        StoryScene(
            sceneNumber=1,
            role="hook",
            headline=title[:44],
            visualCue="human_chat",
            visualAction="Expressive human holding a smartphone as glowing chat bubbles rise toward their face.",
            statCallout=f"Day {day_number}/31",
            narration=f"{hook_q} {PUNCHY_INTRO}",
        ),
        StoryScene(
            sceneNumber=2,
            role="pop_culture",
            headline="Today's Biggest Brands",
            visualCue="brand_scene",
            visualAction="Two shoppers walking past a bustling modern storefront reacting to a playful brand mascot.",
            statCallout="Pop Culture",
            narration="Think about how brands like Duolingo, Nike, and Apple hook millions every day—it isn't luck, it's behavioral science.",
        ),
        StoryScene(
            sceneNumber=3,
            role="research",
            headline="What the Study Proved",
            visualCue="experiment_lab",
            visualAction="Split-screen comparison: skeptical human vs. smiling engaged human with rising trust meter.",
            statCallout=str(concept.get("evidenceLevel") or "Peer-Reviewed").replace("_", " ").title(),
            narration=research_line[:260],
        ),
        StoryScene(
            sceneNumber=4,
            role="takeaway",
            headline="Your Marketing Edge",
            visualCue="lightbulb_action",
            visualAction="Confident marketer pointing upward as a golden lightbulb illuminates above happy customers.",
            statCallout="Apply Today",
            narration=f"Here is the takeaway: {takeaway[:200]}",
        ),
        StoryScene(
            sceneNumber=5,
            role="outro",
            headline="More Research Tomorrow",
            visualCue="outro_wave",
            visualAction="Friendly storyteller waving warmly surrounded by art-style motifs and rising stars.",
            statCallout=style["name"],
            narration=STANDARD_OUTRO,
        ),
    ]

    return VideoStoryboard(
        conceptId=concept.get("id", "unknown"),
        title=title,
        styleIndex=style["index"],
        styleName=style["name"],
        dayNumber=day_number,
        citation=citation,
        youtubeTitle=f"{title[:70]} #Shorts",
        captionDescription=f"{hook_q}\n\n{takeaway}\n\nSource: {citation}\nDay {day_number}/31 • {style['name']} Animation Style",
        hashtags=["#MarketingScience", "#ConsumerPsychology", "#Shorts", "#Reels", "#Probit"],
        scenes=scenes,
    )
