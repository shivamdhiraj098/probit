"""Dynamic Skill Loader for Probit's Gemini Video Pipeline.

Loads distilled motion design, character rigging, art-style, Vox explainer,
Three.js 3D, and sound-design skills from `skills_knowledge.json` (compiled from
all 39 installed agent skill repositories) and injects the exact style-matched
instructions into Gemini's script and scene-coding prompts.
"""

import json
import logging
from pathlib import Path
from typing import Any, Dict, List

logger = logging.getLogger("probit.video.skills")

KNOWLEDGE_FILE = Path(__file__).resolve().parent / "skills_knowledge.json"
_CACHE: Dict[str, Any] = {}


def _load_knowledge() -> Dict[str, Any]:
    global _CACHE
    if _CACHE:
        return _CACHE
    if not KNOWLEDGE_FILE.is_file():
        logger.warning(f"Skills knowledge pack not found at {KNOWLEDGE_FILE}.")
        return {}
    try:
        _CACHE = json.loads(KNOWLEDGE_FILE.read_text(encoding="utf-8"))
        return _CACHE
    except Exception as exc:
        logger.warning(f"Failed to load skills knowledge pack: {exc}")
        return {}


def _bucket_for_style(style: Dict[str, Any]) -> str:
    cat = str(style.get("category") or "").lower()
    if "3d" in cat or "retro" in cat or "craft" in cat:
        return "threejs_3d"
    if "editorial" in cat or "ui" in cat or "line" in cat:
        return "editorial_ui"
    return "traditional_and_2d"


def _collect_snippets(entries: List[Dict[str, Any]], budget: int, per_entry_cap: int) -> str:
    parts: List[str] = []
    used = 0
    for item in entries:
        repo = item.get("repo", "skill")
        text = (item.get("guidance") or "").strip()[:per_entry_cap]
        if not text:
            continue
        block = f"### Skill: {repo}\n{text}"
        if used + len(block) > budget:
            remaining = budget - used
            if remaining > 160:
                parts.append(block[:remaining])
            break
        parts.append(block)
        used += len(block) + 2
    return "\n\n".join(parts)


def get_script_skill_context(style: Dict[str, Any], max_chars: int = 2400) -> str:
    """Return distilled storytelling, pacing, and visual-direction skill rules for script_generator."""
    data = _load_knowledge()
    buckets = data.get("buckets") or {}
    if not buckets:
        return ""

    entries = (
        buckets.get("sound_and_pacing", [])[:2]
        + buckets.get("core_motion", [])[:2]
        + buckets.get(_bucket_for_style(style), [])[:2]
    )
    snippets = _collect_snippets(entries, budget=max_chars, per_entry_cap=420)
    if not snippets:
        return ""
    return (
        f"INSTALLED MOTION & STORYTELLING SKILLS ({data.get('totalRepos', 0)} repos / "
        f"{data.get('totalSkillMdFiles', 0)} SKILL.md files active):\n{snippets}"
    )


def get_animation_skill_context(style: Dict[str, Any], max_chars: int = 5200) -> str:
    """Return distilled core motion + character rigging + category-matched art-style skill rules for scene_coder."""
    data = _load_knowledge()
    buckets = data.get("buckets") or {}
    if not buckets:
        return ""

    primary_bucket = _bucket_for_style(style)
    # Prioritize core motion/rigging + exact category playbook + curated collections
    ordered_entries = (
        buckets.get(primary_bucket, [])
        + buckets.get("core_motion", [])
        + buckets.get("sound_and_pacing", [])
        + buckets.get("collections", [])
    )
    snippets = _collect_snippets(ordered_entries, budget=max_chars, per_entry_cap=480)
    if not snippets:
        return ""
    return (
        f"ACTIVE MOTION, RIGGING & ART-STYLE SKILLS ({data.get('totalRepos', 0)} skill repos loaded, "
        f"matched to '{style.get('name')}' / {style.get('category')}):\n{snippets}"
    )
