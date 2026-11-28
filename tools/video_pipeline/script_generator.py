"""60-Second Storyboard & Script Generator for Probit Daily Research Videos.

Enforces the exact creative structure:
1. Hook: Curiosity question from today's paper + punchy intro ("We turn groundbreaking research into 60-second stories.")
2. Pop-Culture / Current-Day Example: Connects the study to a recognizable brand/moment today.
3. The Research: Plain-English finding & study proof.
4. Actionable Takeaway: Practical marketing edge.
5. Outro: "Follow for more videos like this."
"""

import json
import logging
import os
import re
from typing import Any, Dict, List

from pydantic import BaseModel, Field

logger = logging.getLogger("probit.video.script")

PUNCHY_INTRO = "We turn groundbreaking research into 60-second stories."
STANDARD_OUTRO = "Follow for more videos like this."


class StoryScene(BaseModel):
    sceneNumber: int
    role: str = Field(..., description="hook | pop_culture | research | takeaway | outro")
    headline: str = Field(..., description="Short 3-5 word visual cue/chapter title")
    visualCue: str = Field(..., description="human_chat | brand_scene | experiment_lab | lightbulb_action | outro_wave")
    visualAction: str = Field(
        default="",
        description="Detailed visual direction describing the animated human figures, poses, expressions, props, and environment for this scene",
    )
    statCallout: str = Field(default="", description="Optional short 2-3 word visual stamp")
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


def _build_fallback_storyboard(
    concept: Dict[str, Any],
    style: Dict[str, Any],
    day_number: int,
) -> VideoStoryboard:
    """Deterministic storyboard used in dry-run or if AI response is unavailable."""
    title = concept.get("title") or "Why Small Brand Details Drive Big Decisions"
    summary = (concept.get("summary") or "").strip()
    takeaway = (concept.get("takeaway") or "Focus on authentic, evidence-backed customer touchpoints.").strip()
    citation = _extract_citation(concept)

    # First two sentences of summary for concise narration
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", summary) if s.strip()]
    research_line = " ".join(sentences[:2]) if sentences else "Researchers found that subtle psychological cues dramatically shift how consumers trust and engage with brands."

    hook_q = f"Why does {title.lower().rstrip('?.!')}?" if not title.endswith("?") else title

    scenes = [
        StoryScene(
            sceneNumber=1,
            role="hook",
            headline=title[:44],
            visualCue="human_chat",
            visualAction="A curious person stands in a warm glowing environment holding a smartphone; animated question sparks and friendly glowing chat bubbles rise upward from the phone toward their face as they tilt their head and smile.",
            statCallout=f"Day {day_number}/31",
            narration=f"{hook_q} {PUNCHY_INTRO}",
        ),
        StoryScene(
            sceneNumber=2,
            role="pop_culture",
            headline="Today's Biggest Brands",
            visualCue="brand_scene",
            visualAction="Two expressive shoppers walk past a vibrant modern storefront and coffee shop; one looks excitedly at their phone showing a playful brand mascot waving, while glowing hearts and stars drift overhead.",
            statCallout="Pop Culture",
            narration="Think about how brands like Duolingo, Nike, and Apple hook millions every day—it isn't luck, it's behavioral science.",
        ),
        StoryScene(
            sceneNumber=3,
            role="research",
            headline="What the Study Proved",
            visualCue="experiment_lab",
            visualAction="Split-screen animated comparison of two human figures: on the left, a bored person looks away from a cold robotic screen; on the right, an engaged person leans forward smiling at a warm, human-like glowing interaction while an upward trust meter rises.",
            statCallout=str(concept.get("evidenceLevel") or "Peer-Reviewed").replace("_", " ").title(),
            narration=research_line[:260],
        ),
        StoryScene(
            sceneNumber=4,
            role="takeaway",
            headline="Your Marketing Edge",
            visualCue="lightbulb_action",
            visualAction="A confident marketer/creator stands at a creative desk pointing upward as a glowing golden lightbulb illuminates above them, radiating warm beams toward happy customers nodding in agreement.",
            statCallout="Apply Today",
            narration=f"Here is the takeaway: {takeaway[:200]}",
        ),
        StoryScene(
            sceneNumber=5,
            role="outro",
            headline="More Research Tomorrow",
            visualCue="outro_wave",
            visualAction="A friendly animated storyteller figure waves cheerfully to the viewer amidst swirling decorative motifs and rising glowing stars in the signature art style.",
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


def generate_storyboard(
    concept: Dict[str, Any],
    style: Dict[str, Any],
    day_number: int,
    dry_run: bool = False,
) -> VideoStoryboard:
    """Generate a 60-second story video storyboard using Gemini (or fallback in dry_run)."""
    if dry_run:
        logger.info("[Dry-Run] Generating deterministic storyboard without Gemini API call.")
        return _build_fallback_storyboard(concept, style, day_number)

    api_key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
    if not api_key:
        logger.warning("GEMINI_API_KEY not found; using deterministic storyboard fallback.")
        return _build_fallback_storyboard(concept, style, day_number)

    try:
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=api_key)
        citation = _extract_citation(concept)

        prompt = f"""You are a viral short-form video scriptwriter for Probit (60-second marketing research stories).
Turn this peer-reviewed marketing paper into a tight, punchy 5-scene vertical video script (total spoken word count: 120-145 words, ~50-58 seconds).

PAPER DATA:
- Title: {concept.get('title')}
- Summary: {concept.get('summary')}
- Takeaway: {concept.get('takeaway')}
- Evidence: {concept.get('evidenceSummary')}
- Citation: {citation}
- Animation Style Today: Day {day_number}/31 — {style['name']} ({style['category']})

MANDATORY RULES:
1. Scene 1 (role="hook"): Start IMMEDIATELY with a sharp curiosity question about the paper, followed directly by: "{PUNCHY_INTRO}"
2. Scene 2 (role="pop_culture"): MUST connect the study's concept to a famous, recognizable pop-culture moment, viral brand, or current-day execution (e.g., Duolingo, Nike, Apple, Netflix, ChatGPT, Zomato, Starbucks, etc.).
3. Scene 3 (role="research"): Explain what the research actually found in crystal-clear, simple English. Do NOT invent fake statistics not in the paper.
4. Scene 4 (role="takeaway"): Give 1 concrete, actionable takeaway marketers or creators can use today.
5. Scene 5 (role="outro"): Narration MUST be exactly: "{STANDARD_OUTRO}"
6. For EVERY scene, write a vivid `visualAction` (1-2 sentences) directing an animator on what **animated human figures** (poses, facial expressions, gestures, interactions, props, setting, motion) should act out on screen while the voiceover plays. Never describe text cards!

Return ONLY valid JSON matching this schema:
{{
  "youtubeTitle": "Catchy <75 char title ending with #Shorts",
  "captionDescription": "2-3 sentence social caption with source citation",
  "hashtags": ["#MarketingScience", "#ConsumerPsychology", "#Shorts", "#Reels", "#Probit"],
  "scenes": [
    {{"sceneNumber": 1, "role": "hook", "headline": "...", "visualCue": "human_chat", "visualAction": "...", "statCallout": "Day {day_number}/31", "narration": "..."}},
    {{"sceneNumber": 2, "role": "pop_culture", "headline": "...", "visualCue": "brand_scene", "visualAction": "...", "statCallout": "Pop Culture", "narration": "..."}},
    {{"sceneNumber": 3, "role": "research", "headline": "...", "visualCue": "experiment_lab", "visualAction": "...", "statCallout": "...", "narration": "..."}},
    {{"sceneNumber": 4, "role": "takeaway", "headline": "...", "visualCue": "lightbulb_action", "visualAction": "...", "statCallout": "Apply Today", "narration": "..."}},
    {{"sceneNumber": 5, "role": "outro", "headline": "Follow for Day {day_number + 1 if day_number < 31 else 1}", "visualCue": "outro_wave", "visualAction": "...", "statCallout": "{style['name']}", "narration": "{STANDARD_OUTRO}"}}
  ]
}}"""

        response = client.models.generate_content(
            model="gemini-2.5-flash",
            contents=prompt,
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                temperature=0.6,
            ),
        )
        raw = json.loads(response.text)
        scenes = [StoryScene(**s) for s in raw["scenes"]]
        return VideoStoryboard(
            conceptId=concept.get("id", "unknown"),
            title=concept.get("title", "Marketing Research"),
            styleIndex=style["index"],
            styleName=style["name"],
            dayNumber=day_number,
            citation=citation,
            youtubeTitle=raw.get("youtubeTitle", f"{concept.get('title', 'Marketing Study')[:70]} #Shorts"),
            captionDescription=raw.get("captionDescription", ""),
            hashtags=raw.get("hashtags", ["#MarketingScience", "#Shorts", "#Reels", "#Probit"]),
            scenes=scenes,
        )
    except Exception as exc:
        logger.warning(f"Gemini storyboard generation failed ({exc}); using deterministic fallback.")
        return _build_fallback_storyboard(concept, style, day_number)
