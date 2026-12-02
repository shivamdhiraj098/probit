"""12-16 Micro-Beat Word-Synced Storyboard & Script Generator for Probit Videos.

Breaks every 45-58 second simple-English research story into 12-16 rapid visual beats
(2-4 seconds each) where EVERY phrase has:
- A bold top keyword stamp (`topStamp`, e.g., "IN 2023", "4 EXPERIMENTS", "TRUST +")
- Literal visual action (`visualAction`) showing human figures & props matching the exact words
- Timed pop-in cues (`popCues`) tied to specific trigger words in the narration, driving both
  visual reveals (symbols, crosses, checkmarks, counters) and synced pop/ding/whoosh SFX.

Flow (simple everyday English):
  Intro (who + when) -> What Happened in the study -> What Was Proved -> Takeaway -> End
"""

import json
import logging
import os
import re
import time
from typing import Any, Dict, List

from pydantic import BaseModel, Field

from tools.video_pipeline.skill_loader import get_script_skill_context
from tools.video_pipeline.styles import ANIMATION_STYLES

logger = logging.getLogger("probit.video.script")

STANDARD_OUTRO = "Follow for more videos like this."
SCRIPT_MODELS = [
    "gemini-4-hydrogen",
    "gemini-3.6-flash",
    "gemini-3.8-flash",
    "gemini-3.7-flash",
    "gemini-3.5-flash-lite",
]


class PopCue(BaseModel):
    triggerWord: str = Field(..., description="Exact word in narration that triggers this pop-in visual & SFX")
    label: str = Field(..., description="Short symbol or 1-2 word badge (e.g. '1', '✓', '✕', '♥', '2023', 'AI')")
    sfx: str = Field(default="pop", description="pop | ding | cross | whoosh")


class StoryScene(BaseModel):
    sceneNumber: int
    role: str = Field(..., description="intro | what_happened | findings | takeaway | outro")
    headline: str = Field(..., description="Short 2-4 word visual chapter title")
    topStamp: str = Field(default="", description="Bold 1-3 word top banner stamp (e.g. '4 STUDIES', 'IN 2012')")
    visualCue: str = Field(default="human_chat")
    visualAction: str = Field(
        default="",
        description="Literal visual action describing the exact human figures, costumes, props, and pop-in motion matching the spoken words",
    )
    statCallout: str = Field(default="")
    popCues: List[PopCue] = Field(default_factory=list)
    narration: str = Field(..., description="Short 6-14 word spoken phrase in simple English")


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


def _split_into_short_phrases(text: str, max_words: int = 12) -> List[str]:
    """Split prose into crisp 6-12 word spoken phrases for rapid visual beats."""
    clean = re.sub(r"\s+", " ", (text or "").strip())
    if not clean:
        return []
    raw_clauses = [c.strip() for c in re.split(r"(?<=[.!?;])\s+", clean) if c.strip()]
    phrases: List[str] = []
    for clause in raw_clauses:
        words = clause.split()
        if len(words) <= max_words:
            phrases.append(clause)
        else:
            for i in range(0, len(words), max_words):
                chunk = " ".join(words[i : i + max_words]).strip()
                if chunk:
                    phrases.append(chunk)
    return phrases


def _build_fallback_storyboard(
    concept: Dict[str, Any],
    style: Dict[str, Any],
    day_number: int,
) -> VideoStoryboard:
    """Deterministic 12-beat micro-storyboard used in dry-run or if Gemini fails."""
    title = concept.get("title") or "How Simple Brand Choices Shape Decisions"
    summary = (concept.get("summary") or "").strip()
    takeaway = (concept.get("takeaway") or "Use clear, human, research-backed ideas in your marketing.").strip()
    evidence = (concept.get("evidenceSummary") or "").strip()
    citation = _extract_citation(concept)
    facts = _research_facts(concept)
    total_styles = len(ANIMATION_STYLES)
    year_label = facts["year"] or f"DAY {day_number}"

    ev_phrases = _split_into_short_phrases(evidence, 11)
    sum_phrases = _split_into_short_phrases(summary, 11)
    tk_phrases = _split_into_short_phrases(takeaway, 11)

    p_ev1 = ev_phrases[0] if len(ev_phrases) > 0 else "They tested how real people react to different brand experiences."
    p_ev2 = ev_phrases[1] if len(ev_phrases) > 1 else "Each group saw a carefully controlled version of the interaction."
    p_ev3 = ev_phrases[2] if len(ev_phrases) > 2 else "Then researchers measured trust, feelings, and real buying actions."

    p_f1 = sum_phrases[0] if len(sum_phrases) > 0 else title
    p_f2 = sum_phrases[1] if len(sum_phrases) > 1 else "Small human details created a huge difference in how people responded."
    p_f3 = sum_phrases[2] if len(sum_phrases) > 2 else "The cold, robotic approach lost attention almost immediately."
    p_f4 = sum_phrases[3] if len(sum_phrases) > 3 else "Meanwhile, the warm, responsive version built much stronger brand loyalty."

    p_t1 = tk_phrases[0] if len(tk_phrases) > 0 else takeaway
    p_t2 = tk_phrases[1] if len(tk_phrases) > 1 else "Apply this simple shift to your brand starting today."

    scenes = [
        StoryScene(
            sceneNumber=1, role="intro", headline="Meet The Paper", topStamp=year_label,
            visualCue="human_chat",
            visualAction="A curious everyday person holds up a glowing research journal as sparkles burst outward.",
            popCues=[PopCue(triggerWord=facts["year"] or "study", label=year_label, sfx="pop")],
            narration=f"In {facts['year']}, a groundbreaking marketing study changed how brands think." if facts["year"] else "A groundbreaking marketing study changed how brands think.",
        ),
        StoryScene(
            sceneNumber=2, role="intro", headline="Who Did It", topStamp="THE RESEARCHERS",
            visualCue="crowd_row",
            visualAction="Three distinctly dressed researchers step forward one by one holding notebooks and clipboards.",
            popCues=[
                PopCue(triggerWord="researchers", label="★", sfx="pop"),
                PopCue(triggerWord="study", label="PAPER", sfx="ding"),
            ],
            narration=f"{facts['researchers']} ran this study on {title.rstrip('.!?').lower()}.",
        ),
        StoryScene(
            sceneNumber=3, role="intro", headline="Published In", topStamp=facts["journal"][:18].upper() if facts["journal"] else "PEER REVIEWED",
            visualCue="badge_stamp",
            visualAction="A golden seal stamps onto an illustrated academic journal while two observers nod in approval.",
            popCues=[PopCue(triggerWord="published", label="✓", sfx="ding")],
            narration=f"Their work was published in the {facts['journal']}." if facts["journal"] else "Their findings passed strict academic peer review.",
        ),
        StoryScene(
            sceneNumber=4, role="what_happened", headline="Inside The Study", topStamp="WHAT HAPPENED",
            visualCue="experiment_lab",
            visualAction="Four differently dressed participants walk into a bright study room one by one as numbered bubbles pop above their heads.",
            popCues=[
                PopCue(triggerWord="tested", label="1", sfx="pop"),
                PopCue(triggerWord="people", label="2", sfx="pop"),
            ],
            narration=f"Here is what happened in the study. {p_ev1}",
        ),
        StoryScene(
            sceneNumber=5, role="what_happened", headline="Two Groups Tested", topStamp="THE TEST",
            visualCue="split_compare",
            visualAction="Split screen: left group stares at a cold grey screen; right group chats excitedly with a warm glowing interface.",
            popCues=[
                PopCue(triggerWord="group", label="A vs B", sfx="whoosh"),
            ],
            narration=p_ev2,
        ),
        StoryScene(
            sceneNumber=6, role="what_happened", headline="Measuring Reactions", topStamp="MEASURED",
            visualCue="meter_rise",
            visualAction="A researcher with a clipboard watches a clock tick while three live gauge bars pulse upward.",
            popCues=[
                PopCue(triggerWord="measured", label="DATA", sfx="pop"),
                PopCue(triggerWord="trust", label="♥", sfx="ding"),
            ],
            narration=p_ev3,
        ),
        StoryScene(
            sceneNumber=7, role="findings", headline="What They Proved", topStamp="THE RESULT",
            visualCue="lightbulb_action",
            visualAction="A bright discovery burst radiates behind the main character as a bold checkmark stamps into place.",
            popCues=[PopCue(triggerWord="proved", label="✓", sfx="ding")],
            narration=f"And here is what they proved. {p_f1}",
        ),
        StoryScene(
            sceneNumber=8, role="findings", headline="Why It Worked", topStamp="KEY DISCOVERY",
            visualCue="human_chat",
            visualAction="A smiling customer leans toward their glowing phone as floating hearts and connection rings drift between them and a brand mascot.",
            popCues=[PopCue(triggerWord="difference", label="↑", sfx="pop")],
            narration=p_f2,
        ),
        StoryScene(
            sceneNumber=9, role="findings", headline="What Failed", topStamp="WHAT FAILED",
            visualCue="cross_out",
            visualAction="Three stiff robotic figures appear in a row and bold red X crosses stamp over them one by one with crisp pops.",
            popCues=[
                PopCue(triggerWord="cold", label="✕", sfx="cross"),
                PopCue(triggerWord="lost", label="✕", sfx="cross"),
            ],
            narration=p_f3,
        ),
        StoryScene(
            sceneNumber=10, role="findings", headline="The Winning Way", topStamp="LOYALTY ↑",
            visualCue="crowd_celebrate",
            visualAction="A crowd of four diverse happy customers cheer as a golden trust meter shoots to the top.",
            popCues=[
                PopCue(triggerWord="warm", label="♥", sfx="pop"),
                PopCue(triggerWord="loyalty", label="100%", sfx="ding"),
            ],
            narration=p_f4,
        ),
        StoryScene(
            sceneNumber=11, role="takeaway", headline="Simple Takeaway", topStamp="TAKEAWAY",
            visualCue="lightbulb_action",
            visualAction="A confident creator points up to a glowing golden lightbulb illuminating ideas above nodding listeners.",
            popCues=[PopCue(triggerWord="takeaway", label="✦", sfx="ding")],
            narration=f"The simple takeaway: {p_t1}",
        ),
        StoryScene(
            sceneNumber=12, role="outro", headline="See You Tomorrow", topStamp=f"DAY {day_number}/{total_styles}",
            visualCue="outro_wave",
            visualAction="The friendly host waves cheerfully to the viewer as glowing stars rise and a follow button pulses below.",
            popCues=[PopCue(triggerWord="Follow", label="FOLLOW", sfx="ding")],
            narration=f"{p_t2} {STANDARD_OUTRO}" if len(p_t2.split()) <= 8 else STANDARD_OUTRO,
        ),
    ]

    return VideoStoryboard(
        conceptId=concept.get("id", "unknown"),
        title=title,
        styleIndex=style["index"],
        styleName=style["name"],
        dayNumber=day_number,
        totalStyles=total_styles,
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
    """Generate a 12-16 micro-beat simple-English storyboard with literal visual-action sync."""
    if dry_run:
        logger.info("[Dry-Run] Generating deterministic 12-beat storyboard without Gemini API call.")
        return _build_fallback_storyboard(concept, style, day_number)

    api_key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
    if not api_key:
        logger.warning("GEMINI_API_KEY not found; using deterministic 12-beat fallback.")
        return _build_fallback_storyboard(concept, style, day_number)

    citation = _extract_citation(concept)
    facts = _research_facts(concept)
    total_styles = len(ANIMATION_STYLES)
    extra_fields = {
        k: concept.get(k)
        for k in ("keyFindings", "findings", "limitations", "evidenceLevel", "professionalApplications")
        if concept.get(k)
    }

    skill_context = get_script_skill_context(style)
    skill_block = f"\n{skill_context}\n" if skill_context else ""

    prompt = f"""You are a viral animated explainer director (like the creators of rapid-cut animated Shorts where EVERY spoken phrase has a literal matching visual gag & pop-in SFX).
Break this research paper into **12 to 16 rapid visual beats** (EXACTLY 12, 13, 14, 15, or 16 beats; total 115-150 words across all beats, 7-13 words per beat = 2.5-4.0 seconds per beat!).
{skill_block}
PAPER DATA (ONLY use facts from here — never invent numbers or fake studies):
- Title: {concept.get('title')}
- Researchers / authors: {facts['authors']}
- Published Year: {facts['year'] or 'Not specified'}
- Journal: {facts['journal'] or 'Not specified'}
- Summary: {concept.get('summary')}
- Study Details / Evidence: {concept.get('evidenceSummary')}
- Takeaway: {concept.get('takeaway')}
- Other fields: {json.dumps(extra_fields, default=str)[:1500]}
- Animation style today: Day {day_number}/{total_styles} - {style['name']} ({style['category']}, engine={style.get('engine', 'canvas2d')})

MANDATORY SIMPLE-ENGLISH STORY FLOW (across 12-16 beats):
- Beats 1-3 (`role="intro"`): Simple-English intro of the paper + WHO did it + WHEN (year published).
- Beats 4-6 (`role="what_happened"`): WHAT HAPPENED in the paper/study (what the researchers did, tested, or counted — strictly from PAPER DATA).
- Beats 7-10 (`role="findings"`): WHAT WAS PROVED / FOUND in crystal-clear everyday English.
- Beats 11-13 (`role="takeaway"`): Simple, practical real-world takeaway.
- Last Beat (`role="outro"`): `narration` MUST be exactly: "{STANDARD_OUTRO}"

NON-NEGOTIABLE VISUAL & WORD-SYNC RULES:
1. **MANDATORY HUMAN FIGURES + OTHER ELEMENTS IN EVERY SINGLE BEAT**:
   - EVERY beat's `visualAction` MUST feature **at least one expressive human figure** (researcher, shopper, everyday person, presenter, crowd) **actively interacting with concrete story elements & props** (storefronts, phones, charts, glowing orbs, speech bubbles, notebooks, giant stamps, meters, clocks, icons).
   - NEVER write an abstract-only beat with just floating boxes, shapes, or symbols without human characters!
2. Every beat MUST have ONE specific, literal `visualAction` directly illustrating the exact words spoken in THAT beat!
   - Example: If narration says "4 studies tested this", `visualAction` MUST show a researcher plus 4 distinct human participants/props popping in one by one!
   - Example: If narration says "cold robotic replies failed", `visualAction` MUST show a frustrated customer next to a cold bot with a red cross (✕) stamping above it!
   - Example: If narration says "trust went up", `visualAction` MUST show smiling humans with a rising trust meter & glowing hearts!
3. Every beat MUST have a bold 1-3 word `topStamp` in ALL CAPS (e.g. "IN 2012", "4 STUDIES", "WHAT FAILED", "TRUST ↑", "TAKEAWAY").
4. Every beat MUST include 1 to 3 `popCues`:
   - `triggerWord`: an EXACT word that appears in that beat's `narration` (case-insensitive)
   - `label`: short 1-word or symbol pop-in badge ("1", "2", "✓", "✕", "♥", "2023", "+")
   - `sfx`: `"pop"` (element appears), `"ding"` (positive proof/result), `"cross"` (rejected/failed/X mark), or `"whoosh"` (comparison/transition)
5. Choose `visualCue` from: `human_chat`, `crowd_row`, `split_compare`, `cross_out`, `meter_rise`, `experiment_lab`, `lightbulb_action`, `crowd_celebrate`, `badge_stamp`, `outro_wave`.

Return ONLY valid JSON:
{{
  "youtubeTitle": "Clear catchy title under 75 chars ending with #Shorts",
  "captionDescription": "2-3 simple sentences naming researchers, year, and source",
  "hashtags": ["#MarketingScience", "#ConsumerPsychology", "#Shorts", "#Reels", "#Probit"],
  "scenes": [
    {{
      "sceneNumber": 1,
      "role": "intro",
      "headline": "...",
      "topStamp": "IN 2023",
      "visualCue": "human_chat",
      "visualAction": "...",
      "statCallout": "",
      "popCues": [{{"triggerWord": "2023", "label": "2023", "sfx": "pop"}}],
      "narration": "..."
    }}
  ]
}}"""

    try:
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=api_key, http_options={"timeout": 90000})
    except Exception as exc:
        logger.warning(f"Gemini client unavailable ({exc}); using deterministic 12-beat fallback.")
        return _build_fallback_storyboard(concept, style, day_number)

    for model_id in SCRIPT_MODELS:
        for attempt in (1, 2):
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
                if len(scenes) < 12 or len(scenes) > 16:
                    raise ValueError(f"Expected 12-16 rapid visual beats, got {len(scenes)}")
                # Ensure numbering & exact outro narration
                for idx, sc in enumerate(scenes, start=1):
                    sc.sceneNumber = idx
                scenes[-1].role = "outro"
                scenes[-1].narration = STANDARD_OUTRO
                logger.info(f"Generated {len(scenes)}-beat word-synced storyboard with {model_id}.")
                return VideoStoryboard(
                    conceptId=concept.get("id", "unknown"),
                    title=concept.get("title", "Marketing Research"),
                    styleIndex=style["index"],
                    styleName=style["name"],
                    dayNumber=day_number,
                    totalStyles=total_styles,
                    citation=citation,
                    youtubeTitle=raw.get("youtubeTitle", f"{concept.get('title', 'Marketing Study')[:70]} #Shorts"),
                    captionDescription=raw.get("captionDescription", ""),
                    hashtags=raw.get("hashtags", ["#MarketingScience", "#Shorts", "#Reels", "#Probit"]),
                    scenes=scenes,
                )
            except Exception as exc:
                logger.warning(
                    f"Micro-beat storyboard with {model_id} (attempt {attempt}/2) failed ({exc})."
                )
                if attempt == 1 and ("503" in str(exc) or "UNAVAILABLE" in str(exc)):
                    time.sleep(2.5)
                    continue
                break

    logger.warning("All Gemini models failed; using deterministic 12-beat fallback storyboard.")
    return _build_fallback_storyboard(concept, style, day_number)
