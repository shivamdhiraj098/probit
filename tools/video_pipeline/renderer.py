"""60-Second Vertical Story Video Renderer (1080x1920 MP4).

Pipeline:
1. Generates per-scene neural voiceover audio via `edge-tts` (free, high-quality).
2. Measures exact audio duration per scene via `ffprobe` and concatenates into one track.
3. Generates a self-contained 1080x1920 animated HTML5/SVG/CSS story styled in the
   active day's animation style (from the 31-style registry).
4. Records the animation headlessly via Playwright (Chromium) and muxes video + audio
   into a YouTube Shorts & Instagram Reels compliant H.264/AAC MP4 via FFmpeg.
"""

import asyncio
import html
import json
import logging
import shutil
import subprocess
from pathlib import Path
from typing import Any, Dict, List, Tuple

from tools.video_pipeline.script_generator import VideoStoryboard

logger = logging.getLogger("probit.video.renderer")

DEFAULT_VOICE = "en-US-AndrewNeural"


def _get_audio_duration(audio_path: Path) -> float:
    """Return audio duration in seconds via ffprobe (fallback to 6.0s if unavailable)."""
    ffprobe = shutil.which("ffprobe")
    if not ffprobe or not audio_path.exists():
        return 6.0
    try:
        cmd = [
            ffprobe,
            "-v", "error",
            "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1",
            str(audio_path),
        ]
        out = subprocess.check_output(cmd, text=True).strip()
        return max(2.0, float(out))
    except Exception:
        return 6.0


async def _synthesize_scene_audio(text: str, output_path: Path, voice: str = DEFAULT_VOICE) -> None:
    import edge_tts

    communicate = edge_tts.Communicate(text=text, voice=voice, rate="+6%")
    await communicate.save(str(output_path))


def synthesize_voiceover(
    storyboard: VideoStoryboard,
    work_dir: Path,
    voice: str = DEFAULT_VOICE,
) -> Tuple[Path, List[float]]:
    """Generate per-scene MP3s and concatenate them into a single voiceover track."""
    work_dir.mkdir(parents=True, exist_ok=True)
    scene_paths: List[Path] = []
    durations: List[float] = []

    async def _run_all():
        for scene in storyboard.scenes:
            mp3_path = work_dir / f"scene_{scene.sceneNumber:02d}.mp3"
            await _synthesize_scene_audio(scene.narration, mp3_path, voice=voice)
            scene_paths.append(mp3_path)

    asyncio.run(_run_all())

    for p in scene_paths:
        durations.append(_get_audio_duration(p))

    concat_list = work_dir / "concat.txt"
    with open(concat_list, "w", encoding="utf-8") as f:
        for p in scene_paths:
            escaped = str(p.resolve()).replace("\\", "/").replace("'", "'\\''")
            f.write(f"file '{escaped}'\n")

    full_audio = work_dir / "voiceover.mp3"
    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg:
        subprocess.run(
            [
                ffmpeg, "-y",
                "-f", "concat", "-safe", "0",
                "-i", str(concat_list),
                "-c", "copy",
                str(full_audio),
            ],
            check=True,
            capture_output=True,
        )
    else:
        shutil.copyfile(scene_paths[0], full_audio)

    return full_audio, durations


def _style_background_css(style: Dict[str, Any]) -> str:
    """Return procedural CSS background accents tailored to the style's art direction."""
    border = style.get("border_style", "")
    primary = style["primary"]
    secondary = style["secondary"]

    if border in ("cad-grid", "grid-ui", "hairline-mono"):
        return (
            f"background-image: linear-gradient(rgba(255,255,255,0.08) 1px, transparent 1px), "
            f"linear-gradient(90deg, rgba(255,255,255,0.08) 1px, transparent 1px); "
            f"background-size: 48px 48px;"
        )
    if border in ("comic-halftone", "riso-overprint"):
        return (
            f"background-image: radial-gradient({primary}22 2px, transparent 2px); "
            f"background-size: 20px 20px;"
        )
    if border in ("backlit-stage", "cinematic-soft", "cinematic-flare", "neon-glow", "studio-cgi"):
        return (
            f"background-image: radial-gradient(circle at 50% 35%, {primary}33 0%, transparent 65%), "
            f"radial-gradient(circle at 80% 80%, {secondary}22 0%, transparent 55%);"
        )
    return (
        f"background-image: radial-gradient(circle at 20% 20%, {primary}18 0%, transparent 50%), "
        f"radial-gradient(circle at 85% 75%, {secondary}18 0%, transparent 50%);"
    )


def _visual_cue_svg(cue: str, primary: str, secondary: str, accent: str) -> str:
    """Return an animated vector emblem matching the scene's visualCue."""
    if cue == "question":
        return f"""
        <svg viewBox="0 0 180 180" width="180" height="180" class="emblem float-anim">
          <circle cx="90" cy="90" r="78" fill="{primary}22" stroke="{primary}" stroke-width="5"/>
          <text x="90" y="122" text-anchor="middle" font-size="96" font-weight="900" fill="{primary}">?</text>
        </svg>"""
    if cue == "brand":
        return f"""
        <svg viewBox="0 0 180 180" width="180" height="180" class="emblem float-anim">
          <rect x="20" y="30" width="140" height="120" rx="22" fill="{secondary}22" stroke="{secondary}" stroke-width="5"/>
          <polygon points="90,52 103,80 134,84 111,105 117,135 90,120 63,135 69,105 46,84 77,80" fill="{accent}"/>
        </svg>"""
    if cue == "chart":
        return f"""
        <svg viewBox="0 0 180 180" width="180" height="180" class="emblem float-anim">
          <rect x="26" y="100" width="28" height="54" rx="6" fill="{secondary}"/>
          <rect x="76" y="64" width="28" height="90" rx="6" fill="{primary}"/>
          <rect x="126" y="30" width="28" height="124" rx="6" fill="{accent}"/>
          <line x1="16" y1="158" x2="164" y2="158" stroke="{primary}" stroke-width="5" stroke-linecap="round"/>
        </svg>"""
    if cue == "lightbulb":
        return f"""
        <svg viewBox="0 0 180 180" width="180" height="180" class="emblem float-anim">
          <circle cx="90" cy="76" r="46" fill="{accent}33" stroke="{accent}" stroke-width="5"/>
          <rect x="70" y="124" width="40" height="14" rx="5" fill="{primary}"/>
          <rect x="76" y="142" width="28" height="10" rx="5" fill="{secondary}"/>
        </svg>"""
    return f"""
    <svg viewBox="0 0 180 180" width="180" height="180" class="emblem float-anim">
      <circle cx="90" cy="90" r="76" fill="{primary}22" stroke="{primary}" stroke-width="5"/>
      <polygon points="74,56 132,90 74,124" fill="{primary}"/>
    </svg>"""


def build_animation_html(
    storyboard: VideoStoryboard,
    style: Dict[str, Any],
    scene_durations: List[float],
    output_html_path: Path,
) -> Path:
    """Build a self-contained 1080x1920 animated HTML5/CSS/SVG story file."""
    total_duration = sum(scene_durations)
    bg_extra = _style_background_css(style)

    timeline_data = []
    t_cursor = 0.0
    for scene, dur in zip(storyboard.scenes, scene_durations):
        timeline_data.append({
            "sceneNumber": scene.sceneNumber,
            "role": scene.role,
            "headline": scene.headline,
            "statCallout": scene.statCallout,
            "narration": scene.narration,
            "svg": _visual_cue_svg(scene.visualCue, style["primary"], style["secondary"], style["accent"]),
            "start": round(t_cursor, 3),
            "end": round(t_cursor + dur, 3),
            "duration": round(dur, 3),
        })
        t_cursor += dur

    html_doc = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8" />
<title>Probit Day {storyboard.dayNumber} - {html.escape(style['name'])}</title>
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{
    width: 1080px;
    height: 1920px;
    overflow: hidden;
    background-color: {style['bg']};
    {bg_extra}
    color: {style['text']};
    font-family: {style['font_body']};
    position: relative;
  }}
  .frame-border {{
    position: absolute;
    inset: 34px;
    border: 4px solid {style['primary']}88;
    border-radius: 36px;
    pointer-events: none;
  }}
  .top-bar {{
    position: absolute;
    top: 76px;
    left: 72px;
    right: 72px;
    display: flex;
    justify-content: space-between;
    align-items: center;
  }}
  .pill {{
    background: {style['surface']};
    border: 2px solid {style['primary']};
    color: {style['text']};
    padding: 14px 28px;
    border-radius: 999px;
    font-size: 28px;
    font-weight: 700;
    letter-spacing: 0.5px;
    box-shadow: 0 10px 24px rgba(0,0,0,0.18);
  }}
  .brand-pill {{
    background: {style['primary']};
    color: {style['bg']};
    border: none;
  }}
  .stage {{
    position: absolute;
    top: 220px;
    left: 72px;
    right: 72px;
    bottom: 240px;
    display: flex;
    flex-direction: column;
    justify-content: center;
    align-items: center;
    text-align: center;
    gap: 44px;
  }}
  .card {{
    width: 100%;
    background: {style['surface']}EE;
    border: 3px solid {style['primary']}99;
    border-radius: 36px;
    padding: 58px 52px;
    box-shadow: 0 24px 60px rgba(0,0,0,0.24);
    transform: translateY(0px);
    transition: transform 0.45s cubic-bezier(0.22, 1, 0.36, 1), opacity 0.35s ease;
  }}
  .stat-badge {{
    display: inline-block;
    background: {style['accent']};
    color: #111111;
    padding: 10px 26px;
    border-radius: 999px;
    font-size: 28px;
    font-weight: 800;
    text-transform: uppercase;
    margin-bottom: 28px;
  }}
  .headline {{
    font-family: {style['font_display']};
    font-size: 64px;
    line-height: 1.15;
    font-weight: 900;
    margin-bottom: 36px;
    color: {style['text']};
  }}
  .caption-box {{
    font-size: 44px;
    line-height: 1.4;
    font-weight: 600;
    color: {style['text']};
  }}
  .word {{
    display: inline-block;
    margin: 0 6px;
    opacity: 0.55;
    transition: transform 0.12s ease, opacity 0.12s ease, color 0.12s ease;
  }}
  .word.active {{
    opacity: 1;
    color: {style['primary']};
    transform: scale(1.08);
    font-weight: 800;
  }}
  .word.past {{
    opacity: 0.95;
  }}
  @keyframes floatAnim {{
    0%, 100% {{ transform: translateY(0px) scale(1); }}
    50% {{ transform: translateY(-14px) scale(1.04); }}
  }}
  .float-anim {{
    animation: floatAnim 3.2s ease-in-out infinite;
  }}
  .footer {{
    position: absolute;
    bottom: 84px;
    left: 72px;
    right: 72px;
    display: flex;
    flex-direction: column;
    gap: 20px;
  }}
  .citation {{
    font-size: 24px;
    opacity: 0.78;
    text-align: center;
  }}
  .progress-track {{
    width: 100%;
    height: 12px;
    background: {style['text']}22;
    border-radius: 999px;
    overflow: hidden;
  }}
  .progress-fill {{
    height: 100%;
    width: 0%;
    background: {style['primary']};
  }}
</style>
</head>
<body>
  <div class="frame-border"></div>
  <div class="top-bar">
    <div class="pill brand-pill">PROBIT</div>
    <div class="pill">Day {storyboard.dayNumber}/31 &bull; {html.escape(style['name'])}</div>
  </div>
  <div class="stage">
    <div id="emblem-slot"></div>
    <div class="card" id="scene-card">
      <div class="stat-badge" id="stat-badge"></div>
      <div class="headline" id="headline"></div>
      <div class="caption-box" id="caption-box"></div>
    </div>
  </div>
  <div class="footer">
    <div class="citation">Source: {html.escape(storyboard.citation)}</div>
    <div class="progress-track"><div class="progress-fill" id="progress-fill"></div></div>
  </div>

<script>
  const SCENES = {json.dumps(timeline_data)};
  const TOTAL_DURATION = {round(total_duration, 3)};
  let currentSceneIdx = -1;

  function renderAtTime(t) {{
    const clamped = Math.max(0, Math.min(t, TOTAL_DURATION));
    document.getElementById('progress-fill').style.width = ((clamped / TOTAL_DURATION) * 100).toFixed(2) + '%';

    let idx = SCENES.findIndex(s => clamped >= s.start && clamped < s.end);
    if (idx === -1) idx = SCENES.length - 1;
    const scene = SCENES[idx];

    if (idx !== currentSceneIdx) {{
      currentSceneIdx = idx;
      document.getElementById('emblem-slot').innerHTML = scene.svg;
      const badge = document.getElementById('stat-badge');
      badge.textContent = scene.statCallout || scene.role.toUpperCase();
      badge.style.display = scene.statCallout ? 'inline-block' : 'none';
      document.getElementById('headline').textContent = scene.headline;
      const words = scene.narration.split(/\\s+/);
      document.getElementById('caption-box').innerHTML = words
        .map((w, i) => `<span class="word" data-i="${{i}}">${{w}}</span>`)
        .join(' ');
    }}

    const localT = Math.max(0, clamped - scene.start);
    const ratio = scene.duration > 0 ? Math.min(1, localT / scene.duration) : 1;
    const wordEls = document.querySelectorAll('#caption-box .word');
    const activeIdx = Math.min(wordEls.length - 1, Math.floor(ratio * wordEls.length));
    wordEls.forEach((el, i) => {{
      el.classList.toggle('active', i === activeIdx);
      el.classList.toggle('past', i < activeIdx);
    }});
  }}

  window.__renderAtTime = renderAtTime;
  const startWall = performance.now();
  function tick() {{
    const elapsed = (performance.now() - startWall) / 1000.0;
    renderAtTime(elapsed);
    if (elapsed <= TOTAL_DURATION) requestAnimationFrame(tick);
  }}
  renderAtTime(0);
  requestAnimationFrame(tick);
</script>
</body>
</html>
"""
    output_html_path.write_text(html_doc, encoding="utf-8")
    return output_html_path


def render_video(
    storyboard: VideoStoryboard,
    style: Dict[str, Any],
    output_mp4: Path,
    work_dir: Path,
    dry_run: bool = False,
) -> Path:
    """Render the complete 1080x1920 MP4 video with synced voiceover and animations."""
    work_dir.mkdir(parents=True, exist_ok=True)
    output_mp4.parent.mkdir(parents=True, exist_ok=True)

    if dry_run:
        # In dry-run, generate the HTML storyboard preview without requiring Chromium/FFmpeg
        durations = [max(3.0, len(s.narration.split()) / 2.6) for s in storyboard.scenes]
        html_path = build_animation_html(storyboard, style, durations, work_dir / "story_preview.html")
        logger.info(f"[Dry-Run] Generated animated HTML5 preview at {html_path} (est. {sum(durations):.1f}s).")
        return html_path

    # 1. Voiceover synthesis
    audio_path, scene_durations = synthesize_voiceover(storyboard, work_dir)
    total_duration = sum(scene_durations)
    logger.info(f"Synthesized voiceover ({total_duration:.1f}s across {len(scene_durations)} scenes).")

    # 2. Build styled 1080x1920 HTML5 animation
    html_path = build_animation_html(storyboard, style, scene_durations, work_dir / "story.html")

    # 3. Record with Playwright Chromium
    from playwright.sync_api import sync_playwright

    raw_video_dir = work_dir / "pw_video"
    raw_video_dir.mkdir(parents=True, exist_ok=True)

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(
            viewport={"width": 1080, "height": 1920},
            record_video_dir=str(raw_video_dir),
            record_video_size={"width": 1080, "height": 1920},
        )
        page = context.new_page()
        page.goto(html_path.resolve().as_uri(), wait_until="load")
        page.wait_for_timeout(int((total_duration + 0.8) * 1000))
        raw_webm = Path(page.video.path())
        context.close()
        browser.close()

    # 4. Mux video + voiceover audio into YouTube Shorts / Instagram Reels compliant MP4
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("FFmpeg is required on PATH to encode the final MP4 video.")

    subprocess.run(
        [
            ffmpeg, "-y",
            "-i", str(raw_webm),
            "-i", str(audio_path),
            "-c:v", "libx264",
            "-preset", "medium",
            "-crf", "20",
            "-pix_fmt", "yuv420p",
            "-r", "30",
            "-c:a", "aac",
            "-b:a", "192k",
            "-shortest",
            "-movflags", "+faststart",
            str(output_mp4),
        ],
        check=True,
        capture_output=True,
    )
    logger.info(f"Rendered final 1080x1920 MP4 video: {output_mp4}")
    return output_mp4
