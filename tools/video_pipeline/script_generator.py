"""60-Second Storyboard & Script Generator for Probit Daily Research Videos.

Story structure (5 scenes):
1. Hook          - A sharp question built on a clear, relatable real-world example
                   ("What happens when...? Why did that happen?").
2. Study Setup   - "To find the answer, <researchers> ran a study..." - who did it, how many
                   people took part, how many studies/experiments, and how long it lasted
                   (only facts present in the paper data; nothing invented).
3. Findings      - "And they found out..." in plain English.
4. Confirmation  - Other confirmation / backing evidence (meta-analysis, repeated studies,
                   peer review) - only if it really exists in the paper data.
5. Outro         - "Follow for more videos like this."
"""

import json
import logging
import os
import re
from typing import Any, Dict, List

from pydantic import BaseModel, Field

logger = logging.getLogger("probit.video.script")

STANDARD_OUTRO = "Follow for more videos like this."
SCRIPT_MODELS = ["gemini-3.5-flash-lite", "gemini-2.5-flash"]


class StoryScene(BaseModel):
    sceneNumber: int
    role: str = Field(..., description="hook | study_setup | findings | confirmation | outro")
    headline: str = Field(..., description="Short 3-5 word visual cue/chapter title")
    visualCue: str = Field(default="human_chat")
    visualAction: str = Field(
        default="",
        description="Visual direction for the animated human figures, poses, props and environment",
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
    """Collect who/where/when facts about the study from the concept's source metadata."""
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
    return {
        "researchers": researchers,
        "authors": ", ".join(authors) or "Not specified",
        "journal": str(src.get("journal") or "").strip(),
        "year": str(src.get("publicationYear") or "").strip(),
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
    """Deterministic, fact-only storyboard used in dry-run or if the AI response is unavailable."""
    title = concept.get("title") or "Why Small Brand Details Drive Big Decisions"
    summary = (concept.get("summary") or "").strip()
    takeaway = (concept.get("takeaway") or "").strip()
    evidence = (concept.get("evidenceSummary") or "").strip()
    citation = _extract_citation(concept)
    facts = _research_facts(concept)

    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", summary) if s.strip()]
    findings_line = " ".join(sentences[:2]) if sentences else title
    evidence_first = re.split(r"(?<=[.!?])\s+", evidence)[0] if evidence else ""

    hook_line = (
        f"You've seen it happen a hundred times—but why does it happen? "
        f"{title.rstrip('.!?')}—what's really going on?"
    )

    where = ""
    if facts["journal"]:
        where = f" Their work was published in the {facts['journal']}"
        where += f" in {facts['year']}." if facts["year"] else "."
    setup_line = f"To find the answer, {facts['researchers']} ran a study.{where} {evidence_first}".strip()

    evidence_level = str(concept.get("evidenceLevel") or "").lower()
    if evidence_level == "meta_analysis":
        confirm_line = "And this wasn't a one-off result—it pooled findings from many earlier studies."
    elif facts["journal"]:
        confirm_line = f"It passed peer review at the {facts['journal']} before it was published."
    else:
        confirm_line = "It passed expert peer review before it was published."
    if takeaway:
        confirm_line += f" So here's the lesson: {_clip(takeaway, 180)}"

    scenes = [
        StoryScene(
            sceneNumber=1,
            role="hook",
            headline="What Really Happens?",
            visualCue="human_chat",
            visualAction="A curious person reacts to an everyday moment on their phone; glowing question marks rise around their head as they tilt it, puzzled.",
            statCallout=f"Day {day_number}/31",
            narration=hook_line,
        ),
        StoryScene(
            sceneNumber=2,
            role="study_setup",
            headline="The Researchers Step In",
            visualCue="experiment_lab",
            visualAction="Two researchers with clipboards welcome a line of participants walking into a study room while a ticking clock and calendar float overhead.",
            statCallout=(facts["year"] or "The Study"),
            narration=_clip(setup_line, 320),
        ),
        StoryScene(
            sceneNumber=3,
            role="findings",
            headline="What They Found",
            visualCue="experiment_lab",
            visualAction="Split-screen of two people: one unconvinced and turning away, the other leaning in and smiling as a meter rises beside them.",
            statCallout="The Result",
            narration=f"And they found out this: {_clip(findings_line, 260)}",
        ),
        StoryScene(
            sceneNumber=4,
            role="confirmation",
            headline="Backed by Evidence",
            visualCue="lightbulb_action",
            visualAction="A confident presenter points up at a glowing golden lightbulb as approval stamps and checkmarks pop in around a stack of papers.",
            statCallout=str(concept.get("evidenceLevel") or "Peer-Reviewed").replace("_", " ").title(),
            narration=confirm_line,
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
            f"{title}\n\nResearch by {facts['authors']}"
            f"{' (' + facts['journal'] + (', ' + facts['year'] if facts['year'] else '') + ')' if facts['journal'] else ''}.\n"
            f"Source: {citation}\nDay {day_number}/31 • {style['name']} Animation Style"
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
    """Generate the 5-scene storyboard with Gemini (deterministic fallback in dry-run / on failure)."""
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

    prompt = f"""You are a viral short-form video scriptwriter for Probit (60-second research stories).
Turn this peer-reviewed marketing paper into a tight, punchy 5-scene vertical video script
(total spoken word count: 120-150 words, about 50-58 seconds).

PAPER DATA (the ONLY facts you may use):
- Title: {concept.get('title')}
- Researchers / authors: {facts['authors']}
- Journal: {facts['journal'] or 'Not specified'}
- Year: {facts['year'] or 'Not specified'}
- Summary: {concept.get('summary')}
- Evidence (study design, participants, number of studies, duration): {concept.get('evidenceSummary')}
- Takeaway: {concept.get('takeaway')}
- Other fields: {json.dumps(extra_fields, default=str)[:1500]}
- Animation style today: Day {day_number}/31 - {style['name']} ({style['category']})

MANDATORY STRUCTURE:
1. Scene 1 (role="hook"): Open IMMEDIATELY with a sharp question built on a clear-cut, relatable example
   from everyday life, pop culture, or a well-known current brand moment - e.g. "What happens when...?",
   "Why did...?". Make the viewer need the answer. No channel intro, no greetings.
2. Scene 2 (role="study_setup"): Start with "To find the answer," then name the researchers
   (use "<first author> and colleagues" for 3+ authors) and describe the research: how many people took part,
   how many studies/experiments, and how long it lasted.
   STRICT: only state numbers that appear in the PAPER DATA. If participants, study count or duration are
   not given, skip that detail naturally - never guess or invent.
3. Scene 3 (role="findings"): Start with "And they found out" and explain the result in simple, vivid English.
4. Scene 4 (role="confirmation"): Give other confirmation/backing ONLY if it is in the PAPER DATA
   (meta-analysis, several converging studies, replication across contexts, peer review in the named journal).
   Never invent other studies, researchers or statistics. End with one short line on why it matters today.
5. Scene 5 (role="outro"): Narration MUST be exactly: "{STANDARD_OUTRO}"
6. For EVERY scene write a vivid `visualAction` (1-2 sentences) telling an animator what animated human figures
   (poses, expressions, gestures, props, setting, motion) act out while the voiceover plays. Never text cards.

Return ONLY valid JSON:
{{
  "youtubeTitle": "Catchy question-style title under 75 chars ending with #Shorts",
  "captionDescription": "2-3 sentence social caption naming the researchers and the source",
  "hashtags": ["#MarketingScience", "#ConsumerPsychology", "#Shorts", "#Reels", "#Probit"],
  "scenes": [
    {{"sceneNumber": 1, "role": "hook", "headline": "...", "visualCue": "human_chat", "visualAction": "...", "statCallout": "Day {day_number}/31", "narration": "..."}},
    {{"sceneNumber": 2, "role": "study_setup", "headline": "...", "visualCue": "experiment_lab", "visualAction": "...", "statCallout": "...", "narration": "To find the answer, ..."}},
    {{"sceneNumber": 3, "role": "findings", "headline": "...", "visualCue": "experiment_lab", "visualAction": "...", "statCallout": "...", "narration": "And they found out ..."}},
    {{"sceneNumber": 4, "role": "confirmation", "headline": "...", "visualCue": "lightbulb_action", "visualAction": "...", "statCallout": "...", "narration": "..."}},
    {{"sceneNumber": 5, "role": "outro", "headline": "Follow for Day {day_number + 1 if day_number < 31 else 1}", "visualCue": "outro_wave", "visualAction": "...", "statCallout": "{style['name']}", "narration": "{STANDARD_OUTRO}"}}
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
                    temperature=0.6,
                ),
            )
            raw = json.loads(response.text)
            scenes = [StoryScene(**s) for s in raw["scenes"]]
            expected_roles = ["hook", "study_setup", "findings", "confirmation", "outro"]
            if [s.role for s in scenes] != expected_roles:
                raise ValueError(f"Unexpected scene roles: {[s.role for s in scenes]}")
            scenes[-1].narration = STANDARD_OUTRO
            logger.info(f"Generated storyboard with {model_id}.")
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
