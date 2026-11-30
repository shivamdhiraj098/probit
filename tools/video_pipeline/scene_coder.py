"""Beat-Synced AI-Coded Full-Screen Animation Generator (Canvas 2D + Three.js 3D).

Receives 12-16 rapid visual beats WITH exact millisecond durations and resolved
`popCues` timestamps (from edge-tts WordBoundary events) so Gemini codes literal,
word-synced visual animations where characters, symbols, crosses, and props pop in
at the exact millisecond the narrator speaks each keyword.
"""

import json
import logging
import os
import re
from typing import Any, Dict, List, Optional

from tools.video_pipeline.script_generator import VideoStoryboard
from tools.video_pipeline.skill_loader import get_animation_skill_context

logger = logging.getLogger("probit.video.scene_coder")


def _strip_code_fences(code: str) -> str:
    text = (code or "").strip()
    text = re.sub(r"^```(?:javascript|js)?\s*", "", text, flags=re.IGNORECASE)
    text = re.sub(r"\s*```$", "", text)
    return text.strip()


def _is_safe_js_body(code: str) -> bool:
    if not code or len(code) < 35:
        return False
    forbidden = ["fetch(", "XMLHttpRequest", "window.location", "document.cookie", "eval("]
    if any(tok in code for tok in forbidden):
        return False
    if code.count("{") != code.count("}"):
        return False
    if code.count("(") != code.count(")"):
        return False
    return True


def generate_scene_renderers(
    storyboard: VideoStoryboard,
    style: Dict[str, Any],
    dry_run: bool = False,
    beat_timings: Optional[List[Dict[str, Any]]] = None,
) -> List[str]:
    """Generate one JS function body per beat with exact word-synced `cues` timings."""
    num_scenes = len(storyboard.scenes)
    if dry_run:
        logger.info("[Dry-Run] Using built-in beat-synced procedural character scenes (no Gemini call).")
        return [""] * num_scenes

    api_key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
    if not api_key:
        logger.warning("GEMINI_API_KEY not found; using built-in beat-synced character scenes.")
        return [""] * num_scenes

    try:
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=api_key, http_options={"timeout": 120000})

        scenes_spec = []
        for i, s in enumerate(storyboard.scenes):
            bt = beat_timings[i] if (beat_timings and i < len(beat_timings)) else {}
            scenes_spec.append({
                "sceneNumber": s.sceneNumber,
                "role": s.role,
                "topStamp": s.topStamp,
                "visualCue": s.visualCue,
                "visualAction": s.visualAction,
                "narration": s.narration,
                "durationSec": round(float(bt.get("duration", 3.5)), 2),
                "timedCues": bt.get("cues", []),
            })

        is_threejs = style.get("engine") == "threejs"
        skill_context = get_animation_skill_context(style)
        skill_block = f"\n{skill_context}\n" if skill_context else ""

        if is_threejs:
            engine_spec = """RENDERING ENGINE: THREE.JS WEBGL 3D (THREE r147 + HDR Studio EnvMap pre-attached to `scene.environment` + GSAP available)
ARGUMENTS IN EVERY BEAT FUNCTION BODY:
- `THREE`, `scene` (fresh THREE.Scene with studio envMap), `camera` (pre-positioned at (0, 1.9, 8.2) looking at (0, 1.1, 0)), `renderer`, `t` (local sec), `progress` (0..1), `style`, `helpers`, `cues`
- `cues` is an array of `{ triggerWord, label, sfx, triggerTime, active, age }` (where `active = t >= triggerTime`, `age = Math.max(0, t - triggerTime)`).
- ALWAYS call `helpers.setupThreeLights(THREE, scene, style, t)` FIRST!
- ALWAYS use `helpers.createStyleMaterial(THREE, style, colorHex)` for your 3D meshes so Glass & Refraction 3D gets real refractive crystal glass, Chrome gets liquid metal, Low Poly gets flat shading, etc.!
- `helpers.buildThreeHuman(THREE, { x, y, z, scale, rotY, pose, color, accent, t, slug: style.slug })`
- Keep 3D subjects nicely framed in x=-2.2..2.2, y=0..3.0, z=-1.5..1.5.
- Pop 3D meshes/prisms/characters/symbols in using `helpers.springPop(cue.age)` at the exact `cue.active` moment!
- NEVER reference `ctx` or call 2D helpers (`drawCuePop`, `drawHuman`, `drawStyleBackdrop`) in Three.js beats — 2D cue badges are automatically overlaid on top!"""
        else:
            engine_spec = """RENDERING ENGINE: HTML5 CANVAS 2D (GSAP 3.12 available)
ARGUMENTS IN EVERY BEAT FUNCTION BODY:
- `ctx` (1080x1920), `W` (1080), `H` (1920), `t` (local sec), `progress` (0..1), `style`, `helpers`, `cues`
- `cues` is an array of `{ triggerWord, label, sfx, triggerTime, active, age }` (where `active = t >= triggerTime`, `age = Math.max(0, t - triggerTime)`).
- `helpers.drawStyleBackdrop(ctx, W, H, t, style)` -> ALWAYS call first!
- `helpers.springPop(age)` -> crisp elastic bounce scale (0 -> 1.18 -> 1.0 over 0.25s)
- `helpers.drawHuman(ctx, { x, y, scale, facing, mood, pose, outfitColor, accentColor, t, style, prop })`
- `helpers.drawCrowd(ctx, count, y, style, t, cues)` -> draws `count` differently dressed humans in a row & pops each cue symbol/cross/check above their heads one by one right on `cue.triggerTime`!
- `helpers.drawCuePop(ctx, x, y, cue, t, style)` -> springs a crisp icon/symbol/cross/check badge at `(x, y)` ONLY when `cue.active` is true!
- `helpers.drawCrossMark(ctx, x, y, size, age)` -> bold animated red X stamp
- `helpers.drawCheckMark(ctx, x, y, size, age)` -> bold animated green checkmark stamp
- `helpers.drawBubble(ctx, x, y, r, color, symbol, t)`
- `helpers.drawStorefront(ctx, x, y, scale, style, t)`
- `helpers.drawBotOrb(ctx, x, y, r, style, t, friendly)`
- `helpers.drawTrustMeter(ctx, x, y, w, h, ratio, style, label)`
- `helpers.drawParticles(ctx, W, H, t, color, shape, count)`"""

        prompt = f"""You are an elite viral animated-explainer coder.
Write custom, LITERAL, WORD-SYNCED full-screen animation code for each of the {num_scenes} rapid visual beats (2-4 seconds each).
{skill_block}
ART STYLE TODAY:
- Style Name: {style['name']} ({style['category']})
- Engine: {style.get('engine', 'canvas2d')}
- Art Direction: {style['art_direction']}
- Palette: bg={style['bg']}, surface={style['surface']}, primary={style['primary']}, secondary={style['secondary']}, accent={style['accent']}, text={style['text']}

BEATS WITH EXACT WORD-BOUNDARY CUE TIMESTAMPS:
{json.dumps(scenes_spec, indent=2)}

{engine_spec}

CRITICAL LITERAL-SYNC RULES:
1. Each beat MUST visually act out the EXACT words in `narration` & `visualAction` — NEVER generic filler!
2. Whenever `cues` has items, use `if (cues[k] && cues[k].active)` + `helpers.springPop(cues[k].age)` or `helpers.drawCuePop(...)` / `helpers.drawCrowd(...)` so symbols, characters, crosses (`✕`), or checkmarks (`✓`) pop in at the EXACT millisecond the narrator says `triggerWord`!
3. Keep main character artwork inside y=340..1360 (top 0..320 is reserved for the bold topStamp banner, bottom 1420..1920 is reserved for synced subtitles).
4. Pure synchronous JavaScript (no external images, no async, no DOM). Keep each beat's function concise (15-45 lines) so all {num_scenes} beats fit cleanly in valid JSON!

Return ONLY valid JSON:
{{
  "sceneFunctions": [
    "// JS body for beat 1",
    "// JS body for beat 2",
    ...
  ]
}}"""

        raw = None
        for model_id in (
            "gemini-3.6-flash",
            "gemini-3.8-flash",
            "gemini-3.7-flash",
            "gemini-3.5-flash-lite",
        ):
            try:
                response = client.models.generate_content(
                    model=model_id,
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        response_mime_type="application/json",
                        temperature=0.5,
                    ),
                )
                raw = json.loads(response.text)
                logger.info(f"Coded {num_scenes} beat-synced scenes using {model_id}.")
                break
            except Exception as model_exc:
                logger.warning(f"Scene coding with {model_id} failed ({model_exc}).")
        if raw is None:
            raise RuntimeError("All Gemini models failed for scene coding.")

        funcs = raw.get("sceneFunctions") or []
        validated: List[str] = []
        for idx in range(num_scenes):
            body = _strip_code_fences(funcs[idx]) if idx < len(funcs) and isinstance(funcs[idx], str) else ""
            if _is_safe_js_body(body):
                validated.append(body)
            else:
                validated.append("")
        logger.info(
            f"Validated beat-synced animations for {sum(1 for x in validated if x)}/{num_scenes} beat(s) in '{style['name']}'."
        )
        return validated
    except Exception as exc:
        logger.warning(f"AI scene coding failed ({exc}); using built-in beat-synced character scenes.")
        return [""] * num_scenes
