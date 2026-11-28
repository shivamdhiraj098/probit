"""AI-Coded Full-Screen Canvas Scene Generator for Probit 60-Second Videos.

Uses Gemini to write custom JavaScript HTML5 Canvas 2D animation code for each scene
of the storyboard—featuring animated human figures, expressive poses, props, lighting,
camera movement, and art-style environments—while providing a rich procedural helper
library and rock-solid animated character fallbacks so zero frames ever break.
"""

import json
import logging
import os
import re
from typing import Any, Dict, List

from tools.video_pipeline.script_generator import VideoStoryboard
from tools.video_pipeline.skill_loader import get_animation_skill_context

logger = logging.getLogger("probit.video.scene_coder")


def _strip_code_fences(code: str) -> str:
    text = (code or "").strip()
    text = re.sub(r"^```(?:javascript|js)?\s*", "", text, flags=re.IGNORECASE)
    text = re.sub(r"\s*```$", "", text)
    return text.strip()


def _is_safe_js_body(code: str) -> bool:
    """Basic sanity check that generated JS body is non-empty and balanced enough to wrap."""
    if not code or len(code) < 40:
        return False
    forbidden = ["fetch(", "XMLHttpRequest", "window.location", "document.cookie", "eval("]
    if any(tok in code for tok in forbidden):
        return False
    # Check rough brace balance
    if code.count("{") != code.count("}"):
        return False
    if code.count("(") != code.count(")"):
        return False
    return True


def generate_scene_renderers(
    storyboard: VideoStoryboard,
    style: Dict[str, Any],
    dry_run: bool = False,
) -> List[str]:
    """Return a list of JavaScript function bodies (one per scene) with signature:
    (ctx, W, H, t, progress, style, helpers) => { ... }

    Empty strings tell the HTML5 harness to invoke the built-in rich character animator
    for that scene's role.
    """
    num_scenes = len(storyboard.scenes)
    if dry_run:
        logger.info("[Dry-Run] Using built-in rich procedural character scenes (no Gemini code-gen call).")
        return [""] * num_scenes

    api_key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
    if not api_key:
        logger.warning("GEMINI_API_KEY not found; using built-in rich character scenes.")
        return [""] * num_scenes

    try:
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=api_key)

        scenes_spec = [
            {
                "sceneNumber": s.sceneNumber,
                "role": s.role,
                "headline": s.headline,
                "visualCue": s.visualCue,
                "visualAction": s.visualAction,
                "narration": s.narration,
            }
            for s in storyboard.scenes
        ]

        is_threejs = style.get("engine") == "threejs"
        skill_context = get_animation_skill_context(style)
        skill_block = f"\n{skill_context}\n" if skill_context else ""

        if is_threejs:
            engine_spec = """RENDERING ENGINE: THREE.JS WEBGL 3D (THREE r128 + GSAP available globally)
AVAILABLE ARGUMENTS IN EVERY SCENE FUNCTION BODY:
- `THREE`: global Three.js library
- `scene`: a clean THREE.Scene() ready for your 3D meshes & lights (reset automatically between scenes)
- `camera`: THREE.PerspectiveCamera(45, 1080/1920, 0.1, 100) — animate camera.position & camera.lookAt(...)
- `renderer`: THREE.WebGLRenderer (1080x1920)
- `t`: local elapsed seconds in this scene (0.0 -> duration)
- `progress`: normalized 0.0 -> 1.0 across this scene
- `style`: object with `.slug, .bg, .surface, .primary, .secondary, .accent, .text`
- `helpers`: `helpers.buildThreeHuman(THREE, { x, y, z, scale, rotY, pose, mood, color, accent, t, slug })` returns an articulated 3D human character Group; `helpers.setupThreeLights(THREE, scene, style, t)` sets up studio directional + rim lighting.
Build expressive 3D environments (low-poly islands, cutaway rooms, voxel blocks, floating 3D props, pedestals, glowing orbs, smooth camera orbits) matching the style's art direction. Remember: renderer.render(scene, camera) is called automatically after your function!"""
        else:
            engine_spec = """RENDERING ENGINE: HTML5 CANVAS 2D (GSAP 3.12 available globally)
AVAILABLE ARGUMENTS IN EVERY SCENE FUNCTION BODY:
- `ctx`: CanvasRenderingContext2D (1080 x 1920)
- `W`: 1080, `H`: 1920
- `t`: local elapsed seconds in this scene (0.0 -> duration)
- `progress`: normalized 0.0 -> 1.0 progress across this scene
- `style`: object with `.slug, .bg, .surface, .primary, .secondary, .accent, .text`
- `helpers`: rich art-style toolkit you SHOULD combine with your own custom Canvas artwork:
  - `helpers.drawStyleBackdrop(ctx, W, H, t, style)` -> draws authentic procedural art-style background, textures, folk/architectural borders, sky, hills/horizon. ALWAYS call this first!
  - `helpers.drawHuman(ctx, { x, y, scale, facing, mood, pose, outfitColor, accentColor, t, style, prop })`
      * `x, y`: foot/ground position (e.g. x=540, y=1340; keep characters above y=1400 so lower-third subtitles stay clear!)
      * `scale`: 0.7 to 1.6, `facing`: 1 (right) or -1 (left)
      * `mood`: 'happy' | 'curious' | 'amazed' | 'skeptical' | 'confident'
      * `pose`: 'idle' | 'walk' | 'wave' | 'point_up' | 'phone' | 'think' | 'celebrate'
      * `prop`: 'none' | 'phone' | 'coffee' | 'bag' | 'megaphone' | 'heart' | 'laptop'
  - `helpers.drawBubble(ctx, x, y, r, color, symbol, t)`
  - `helpers.drawStorefront(ctx, x, y, scale, style, t)`
  - `helpers.drawBotOrb(ctx, x, y, r, style, t, friendly)`
  - `helpers.drawTrustMeter(ctx, x, y, w, h, ratio, style, label)`
  - `helpers.drawParticles(ctx, W, H, t, color, shape, count)`"""

        prompt = f"""You are an elite 2D/3D motion-graphics & procedural artist (like the creators of viral Claude/Gemini coded animation reels).
Write custom, expressive, FULL-SCREEN JavaScript animation code for each of the {num_scenes} scenes of this vertical 1080x1920 video.
Apply Disney's 12 animation principles (anticipation, squash/stretch, follow-through, spring easing), smooth continuous camera motion (never static slides), and expressive character acting from the active skills below.
{skill_block}
ART STYLE TODAY:
- Style Name: {style['name']} ({style['category']})
- Engine: {style.get('engine', 'canvas2d')}
- Art Direction: {style['art_direction']}
- Palette: bg={style['bg']}, surface={style['surface']}, primary={style['primary']}, secondary={style['secondary']}, accent={style['accent']}, text={style['text']}

SCENES TO ANIMATE:
{json.dumps(scenes_spec, indent=2)}

{engine_spec}

STRICT VISUAL RULES:
1. NEVER draw big text paragraphs or text cards! Subtitles are overlaid separately in the lower third.
2. EVERY scene MUST include animated human figure(s) acting out the scene's `visualAction` + custom environment details and smooth continuous camera motion.
3. Keep code pure synchronous JavaScript (no external images/textures, no async, no DOM access).

Return ONLY valid JSON:
{{
  "sceneFunctions": [
    "// JS function body for scene 1...",
    "// JS function body for scene 2...",
    ...
  ]
}}"""

        raw = None
        for model_id in (
            "gemini-3.8-flash",
            "gemini-3.7-flash",
            "gemini-3.6-flash",
            "gemini-2.5-flash",
            "gemini-3.5-flash-lite",
        ):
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
                logger.warning(f"Scene {idx + 1} generated JS failed safety/syntax check; using rich built-in character scene.")
                validated.append("")
        logger.info(
            f"Generated AI-coded Canvas animations for {sum(1 for x in validated if x)}/{num_scenes} scene(s) in '{style['name']}' style."
        )
        return validated
    except Exception as exc:
        logger.warning(f"AI scene coding failed ({exc}); using built-in rich character scenes.")
        return [""] * num_scenes
