"""60-Second Storyboard & Script Generator for Probit Daily Research Videos.

Simple-English Story Structure (5 scenes):
1. Intro         - Simple-English intro of the paper + who did it + when (publication year).
2. What Happened - What happened in the paper/study (only facts present in the paper data).
3. What Was Found- What was proved / found in simple, everyday English.
4. Takeaway      - One short, practical takeaway in simple English.
5. End           - "Follow for more videos like this."
"""

import json
import logging
import os
import re
from typing import Any, Dict, List

from pydantic import BaseModel, Field

from tools.video_pipeline.skill_loader import get_script_skill_context
from tools.video_pipeline.styles import ANIMATION_STYLES

logger = logging.getLogger("probit.video.script")

STANDARD_OUTRO = "Follow for more videos like this."
SCRIPT_MODELS = [
    "gemini-3.8-flash",
    "gemini-3.7-flash",
    "gemini-3.6-flash",
    "gemini-2.5-flash",
    "gemini-3.5-flash-lite",
]


class StoryScene(BaseModel):
    sceneNumber: int
    role: str = Field(..., description="intro | what_happened | findings | takeaway | outro")
    headline: str = Field(..., description="Short 3-5 word visual cue/chapter title")
    visualCue: str = Field(default="human_chat")
    visualAction: str = Field(
        default="",
        description="Visual direction for the animated human figures, poses, props and environment",
    )
    statCallout: str = Field(default="", description="Optional short 2-3 word visual stamp")
    narration: str = Field(..., description="Spoken voiceover line in simple English")


class VideoStoryboard(BaseModel):
    conceptId: str
    title: str
    styleIndex: int
    styleName: str
    dayNumber: int
    totalStyles: int = len(ANIMATION_STYLES)
    citation: str
    youtubeTitle: str
    captionDescription: str
    hashtags: List[str] = Field(default_factory=list)
    scenes: List[StoryScene]


def _primary_source(concept: Dict[str, Any]) -> Dict[str, Any]:
    sources = concept.get("sources") or []
    if sources and isinstance(sources[0], dict):
        return sources[0]
    return {}


def _extract_citation(concept: Dict[str, Any]) -> str:
    src = _primary_source(concept)
    if src.get("title"):
        return str(src["title"])[:90]
    if src.get("url"):
        return str(src["url"])
    return str(concept.get("title", "Peer-Reviewed Marketing Study"))[:90]


def _research_facts(concept: Dict[str, Any]) -> Dict[str, str]:
    """Extract who did the study, publication year, and journal from the concept's source metadata."""
    src = _primary_source(concept)
    authors = [a for a in (src.get("authors") or []) if isinstance(a, str) and a.strip()]
    authors = [a for a in authors if a.strip().lower() not in ("author", "lead researcher", "unknown")]
    if len(authors) > 2:
        researchers = f"{authors[0]} and colleagues"
    elif len(authors) == 2:
        researchers = f"{authors[0]} and {authors[1]}"
    elif len(authors) == 1:
        researchers = authors[0]
    else:
        researchers = "a team of researchers"

    year = str(src.get("publicationYear") or "").strip()
    if not year:
        # Fallback: extract a 4-digit year (1950-2029) from title/summary/citation if present
        blob = f"{src.get('title', '')} {concept.get('summary', '')}"
        m = re.search(r"\b(19[5-9]\d|20[0-2]\d)\b", blob)
        if m:
            year = m.group(1)

    return {
        "researchers": researchers,
        "authors": ", ".join(authors) or "Not specified",
        "journal": str(src.get("journal") or "").strip(),
        "year": year,
    }


def _clip(text: str, limit: int) -> str:
    """Trim text to a limit without cutting words (prefer the last full sentence)."""
    text = (text or "").strip()
    if len(text) <= limit:
        return text
    cut = text[:limit]
    last_stop = max(cut.rfind(". "), cut.rfind("! "), cut.rfind("? "))
    if last_stop > limit * 0.5:
        return cut[: last_stop + 1]
    return cut.rsplit(" ", 1)[0].rstrip(",;:") + "."


def _build_fallback_storyboard(
    concept: Dict[str, Any],
    style: Dict[str, Any],
    day_number: int,
) -> VideoStoryboard:
    """Deterministic, simple-English fallback storyboard."""
    title = concept.get("title") or "How Simple Brand Choices Shape Decisions"
    summary = (concept.get("summary") or "").strip()
    takeaway = (concept.get("takeaway") or "Use clear, honest, research-backed ideas in your marketing.").strip()
    evidence = (concept.get("evidenceSummary") or "").strip()
    citation = _extract_citation(concept)
    facts = _research_facts(concept)

    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", summary) if s.strip()]
    findings_line = " ".join(sentences[:2]) if sentences else title
    what_happened_line = (
        re.split(r"(?<=[.!?])\s+", evidence)[0]
        if evidence
        else "They tested real consumer reactions to see what actually changed behavior."
    )

    year_phrase = f"In {facts['year']}, " if facts["year"] else ""
    journal_phrase = f" Published in the {facts['journal']}." if facts["journal"] else ""
    intro_line = f"{year_phrase}{facts['researchers']} published a study on {title.rstrip('.!?').lower()}.{journal_phrase}"

    total_styles = len(ANIMATION_STYLES)
    scenes = [
        StoryScene(
            sceneNumber=1,
            role="intro",
            headline=title[:44],
            visualCue="human_chat",
            visualAction="A friendly presenter holds up a glowing research paper while expressive characters look on curiously.",
            statCallout=facts["year"] or f"Day {day_number}/{total_styles}",
            narration=_clip(intro_line, 240),
        ),
        StoryScene(
            sceneNumber=2,
            role="what_happened",
            headline="What Happened in the Study",
            visualCue="experiment_lab",
            visualAction="Researchers welcome participants into a study room and observe their reactions while a clock ticks overhead.",
            statCallout="The Study",
            narration=_clip(f"Here is what happened in the study. {what_happened_line}", 280),
        ),
        StoryScene(
            sceneNumber=3,
            role="findings",
            headline="What They Proved",
            visualCue="experiment_lab",
            visualAction="Split-screen of two everyday people: one turns away unconvinced while the other leans in smiling as a meter rises.",
            statCallout="What Was Found",
            narration=_clip(f"Here is what they proved. {findings_line}", 280),
        ),
        StoryScene(
            sceneNumber=4,
            role="takeaway",
            headline="Simple Takeaway",
            visualCue="lightbulb_action",
            visualAction="A confident creator points up to a glowing golden lightbulb as happy customers nod in agreement.",
            statCallout="Takeaway",
            narration=_clip(f"The simple takeaway: {takeaway}", 200),
        ),
        StoryScene(
            sceneNumber=5,
            role="outro",
            headline="More Research Tomorrow",
            visualCue="outro_wave",
            visualAction="A friendly storyteller figure waves cheerfully to the viewer amid rising stars in the signature art style.",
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
        captionDescription=(
            f"{title}\n\nBy {facts['authors']}"
            f"{' (' + facts['year'] + ')' if facts['year'] else ''}.\n"
            f"Source: {citation}\nDay {day_number}/{total_styles} • {style['name']} Animation Style"
        ),
        hashtags=["#MarketingScience", "#ConsumerPsychology", "#Shorts", "#Reels", "#Probit"],
        scenes=scenes,
    )


def generate_storyboard(
    concept: Dict[str, Any],
    style: Dict[str, Any],
    day_number: int,
    dry_run: bool = False,
) -> VideoStoryboard:
    """Generate the 5-scene simple-English storyboard with Gemini (fallback in dry-run / on failure)."""
    if dry_run:
        logger.info("[Dry-Run] Generating deterministic storyboard without Gemini API call.")
        return _build_fallback_storyboard(concept, style, day_number)

    api_key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
    if not api_key:
        logger.warning("GEMINI_API_KEY not found; using deterministic storyboard fallback.")
        return _build_fallback_storyboard(concept, style, day_number)

    citation = _extract_citation(concept)
    facts = _research_facts(concept)
    extra_fields = {
        k: concept.get(k)
        for k in ("keyFindings", "findings", "limitations", "evidenceLevel", "professionalApplications")
        if concept.get(k)
    }

    total_styles = len(ANIMATION_STYLES)
    next_day = day_number + 1 if day_number < total_styles else 1
    skill_context = get_script_skill_context(style)
    skill_block = f"\n{skill_context}\n" if skill_context else ""

    prompt = f"""You are a short-form video scriptwriter for Probit.
Write a crystal-clear, SIMPLE ENGLISH 5-scene vertical video script (110-140 words total, ~45-55 seconds) explaining this research paper so anyone can understand it effortlessly.
{skill_block}
PAPER DATA (the ONLY facts you may use):
- Title: {concept.get('title')}
- Researchers / authors: {facts['authors']}
- Published Year: {facts['year'] or 'Not specified'}
- Journal: {facts['journal'] or 'Not specified'}
- Summary: {concept.get('summary')}
- Study Details / Evidence: {concept.get('evidenceSummary')}
- Takeaway: {concept.get('takeaway')}
- Other fields: {json.dumps(extra_fields, default=str)[:1500]}
- Animation style today: Day {day_number}/{total_styles} - {style['name']} ({style['category']}, engine={style.get('engine', 'canvas2d')})

MANDATORY FORMAT (SIMPLE, EVERYDAY ENGLISH — NO ACADEMIC JARGON):
1. Scene 1 (role="intro"): Introduce the paper simply, say WHO did it (use "<first author> and colleagues" for 3+ authors, or "a team of researchers" if names are not given), and WHEN it was published (mention the year if given).
2. Scene 2 (role="what_happened"): Explain clearly WHAT HAPPENED in the paper/study — what the researchers tested or observed (include participant count, study count, or duration ONLY if present in PAPER DATA; never invent numbers).
3. Scene 3 (role="findings"): Explain clearly WHAT WAS PROVED / FOUND in plain, everyday English.
4. Scene 4 (role="takeaway"): Give one short, practical simple-English takeaway anyone can remember.
5. Scene 5 (role="outro"): Narration MUST be exactly: "{STANDARD_OUTRO}"
6. For EVERY scene write a vivid `visualAction` (1-2 sentences) describing what animated human figures (poses, expressions, props, setting, motion) act out on screen while the voiceover plays. Never text cards.

Return ONLY valid JSON:
{{
  "youtubeTitle": "Clear, catchy title under 75 chars ending with #Shorts",
  "captionDescription": "2-3 simple sentences naming the researchers, year, and source",
  "hashtags": ["#MarketingScience", "#ConsumerPsychology", "#Shorts", "#Reels", "#Probit"],
  "scenes": [
    {{"sceneNumber": 1, "role": "intro", "headline": "...", "visualCue": "human_chat", "visualAction": "...", "statCallout": "{facts['year'] or f'Day {day_number}/{total_styles}'}", "narration": "..."}},
    {{"sceneNumber": 2, "role": "what_happened", "headline": "...", "visualCue": "experiment_lab", "visualAction": "...", "statCallout": "The Study", "narration": "..."}},
    {{"sceneNumber": 3, "role": "findings", "headline": "...", "visualCue": "experiment_lab", "visualAction": "...", "statCallout": "What Was Found", "narration": "..."}},
    {{"sceneNumber": 4, "role": "takeaway", "headline": "...", "visualCue": "lightbulb_action", "visualAction": "...", "statCallout": "Takeaway", "narration": "..."}},
    {{"sceneNumber": 5, "role": "outro", "headline": "Follow for Day {next_day}", "visualCue": "outro_wave", "visualAction": "...", "statCallout": "{style['name']}", "narration": "{STANDARD_OUTRO}"}}
  ]
}}"""

    try:
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=api_key)
    except Exception as exc:
        logger.warning(f"Gemini client unavailable ({exc}); using deterministic fallback.")
        return _build_fallback_storyboard(concept, style, day_number)

    for model_id in SCRIPT_MODELS:
        try:
            response = client.models.generate_content(
                model=model_id,
                contents=prompt,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    temperature=0.55,
                ),
            )
            raw = json.loads(response.text)
            scenes = [StoryScene(**s) for s in raw["scenes"]]
            expected_roles = ["intro", "what_happened", "findings", "takeaway", "outro"]
            if [s.role for s in scenes] != expected_roles:
                raise ValueError(f"Unexpected scene roles: {[s.role for s in scenes]}")
            scenes[-1].narration = STANDARD_OUTRO
            logger.info(f"Generated simple-English storyboard with {model_id}.")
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
            logger.warning(f"Storyboard generation with {model_id} failed ({exc}).")

    logger.warning("All Gemini models failed; using deterministic fallback storyboard.")
    return _build_fallback_storyboard(concept, style, day_number)
