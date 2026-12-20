# Copyright 2026 Enterprise Architect
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""2026 Performance Ad Grammar stitcher, kinetic captioner, and Storyboard Draft renderer.

Role:
    2026 Broadcast Ad Post-Production Stitcher & Storyboard Draft Preview Renderer
    (`app/guided_video_renderer.py`).

Purpose:
    1. Enriches Nano Banana 3 and Gemini Omni 1.2 prompts with 2026 YouTube ABCD /
       TikTok / Reels camera-motion choreography and 9:16 platform HUD safe zones.
    2. Stitches winning live Omni 1.2 / Veo 3.1 (or Storyboard Draft) beat MP4s with
       subtractive dead-air trimming, snappy FFmpeg `xfade` beat transitions, burned-in
       word-by-word sound-off ASS captions inside 9:16 / 16:9 safe zones, and optional
       Gemini 3.8 Flash TTS narration mixed & loudness-normalized to `-16 LUFS`.
    3. Provides fast, zero-Ken-Burns Storyboard Draft Preview plates with explicit
       9:16 TikTok/Shorts HUD safe-zone guides for instant copy & pacing verification.

How It Is Used:
    Imported by `app/dag_runner.py` inside `handle_nb3_keyframe_anchor`,
    `handle_omni_video_beat`, and `handle_master_video`.
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import subprocess
import tempfile
import textwrap
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont

PROJECT_DIR = Path(__file__).resolve().parent.parent
MEDIA_DIR = PROJECT_DIR / "media"
ASSETS_FONT_DIR = PROJECT_DIR / "assets" / "fonts"

# Snappy 2026 performance-ad FFmpeg xfade transitions cycled across beat boundaries
_XFADE_CYCLE: tuple[str, ...] = ("smoothleft", "slideleft", "wipeleft")


def _dimensions_for_aspect(aspect_ratio: str) -> tuple[int, int]:
    return (720, 1280) if str(aspect_ratio).strip() == "9:16" else (1280, 720)


def _slugify(text: str, max_len: int = 28) -> str:
    slug = re.sub(r"[^a-z0-9]+", "_", (text or "campaign").lower()).strip("_")
    return slug[:max_len].strip("_") or "campaign"


def _load_font(size: int, bold: bool = True) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = [
        ASSETS_FONT_DIR / ("Poppins-Bold.ttf" if bold else "Poppins-Medium.ttf"),
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
        Path("/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"),
    ]
    for path in candidates:
        if path.is_file():
            try:
                return ImageFont.truetype(str(path), size=size)
            except Exception:
                continue
    return ImageFont.load_default()


def strip_beat_label(title: str) -> str:
    """Strips internal 'Beat N:' / '0-2s' prefixes so models never draw director labels."""
    cleaned = re.sub(r"^\s*beat\s*\d+\s*[:\-|]\s*", "", (title or "").strip(), flags=re.I)
    cleaned = re.sub(r"^\s*\d+\s*[-–]\s*\d+\s*s\s*[:\-|]?\s*", "", cleaned, flags=re.I)
    return cleaned.strip() or "Brand Spotlight"


def build_2026_camera_choreography_prompt(
    prompt: str,
    *,
    title: str = "",
    campaign_name: str = "AI Marketing Studio",
    beat_index: int = 1,
    total_beats: int = 3,
    aspect_ratio: str = "16:9",
    brand_rules: str = "",
    stage: str = "video",
    has_hero_reference: bool = False,
) -> str:
    """Builds 2026 ABCD camera-choreography & platform HUD safe-zone prompt for NB3 / Omni 1.2."""
    scene_title = strip_beat_label(title)
    base_prompt = re.sub(r"^Preserve existing composition.*?Base brief:\s*", "", (prompt or "").strip(), flags=re.I)
    is_vertical = str(aspect_ratio).strip() == "9:16"

    if beat_index <= 1:
        role_cue = (
            "Opening 0-2s scroll-stop pattern-interrupt hook: immediate high-contrast focal subject in frame 0 "
            "with zero slow fade-in or dead air, dynamic quick push-in or energetic creator-authentic handheld motion, "
            "crisp directional commercial lighting."
        )
    elif total_beats >= 2 and beat_index >= total_beats:
        role_cue = (
            "Closing conversion beat: crisp locked-off hero commercial showcase with clean uncluttered breathing room "
            "in the center-lower-third for CTA overlay, sharp focus, zero camera drift."
        )
    else:
        role_cue = (
            "Product proof & demonstration beat: smooth tactile macro tracking shot or authentic over-the-shoulder "
            "product reveal with natural parallax depth, stable locked product geometry, zero morphing."
        )

    if is_vertical:
        safe_zone_cue = (
            "9:16 TikTok/Shorts/Reels safe-zone framing: keep hero subject, product, and faces inside the central "
            "vertical band; keep top 14%, bottom 22% (caption/CTA HUD), and right 14% (like/share rail) visually clean."
        )
    else:
        safe_zone_cue = (
            "16:9 YouTube/Demand Gen safe-zone framing: keep focal subject centered with clean 10% outer broadcast margins "
            "and uncluttered lower-third space for kinetic sound-off captions."
        )

    realism_guard = (
        "Strict industrial-design and anatomical realism: accurate real-world physical mechanics "
        "(exact panel, hinge, and camera-lens counts; standard 2-panel book bi-fold only when depicting "
        "a foldable phone, zero extra screens, zero accordion flaps, natural 5-finger hands). "
        "When showing a device screen UI, display clean minimalist visual photography, histograms, or icon controls "
        "with zero tiny gibberish slider labels."
    )
    hero_lock_cue = (
        " PRODUCT IDENTITY LOCK: Match the EXACT physical product hardware, chassis color/finish, "
        "camera module lens count and placement, hinge geometry, and proportions shown in the attached "
        "Hero Reference image with zero hardware mutations."
        if has_hero_reference
        else ""
    )
    no_gibberish_cue = (
        "Pure cinematic live-action or 3D commercial photography (diegetic device screens allowed); "
        "do NOT bake floating marketing headlines, overlay captions, drawn CTA buttons, beat numbers, "
        "timestamps, or watermarks into the pixels so post-production kinetic captions never collide with baked text."
    )
    brand_part = f" Brand kit: {brand_rules.strip()}." if brand_rules.strip() else ""

    if stage == "keyframe":
        return (
            f"Commercial marketing ad hero keyframe ({aspect_ratio}) for {campaign_name}. "
            f"Scene ({scene_title}): {base_prompt}. {role_cue} {safe_zone_cue}{brand_part} "
            f"{realism_guard}{hero_lock_cue} {no_gibberish_cue}"
        )
    return (
        f"2026 high-converting commercial video beat ({aspect_ratio}) for {campaign_name}. "
        f"Action ({scene_title}): {base_prompt}. {role_cue} {safe_zone_cue}{brand_part} "
        f"{realism_guard}{hero_lock_cue} {no_gibberish_cue}"
    )


def derive_beat_caption_text(script: str, title: str = "", explicit_caption: str = "") -> str:
    """Derives crisp 4-10 word spoken/caption ad copy from explicit caption, script, or title."""
    if explicit_caption and explicit_caption.strip():
        return re.sub(r"\s+", " ", explicit_caption.strip())[:110]

    raw = re.sub(r"^Preserve existing composition.*?Base brief:\s*", "", (script or "").strip(), flags=re.I)
    # Prefer quoted ad copy if author embedded a callout phrase like "Launch Faster Today"
    quoted = re.findall(r'["\']([^"\']{4,64})["\']', raw)
    if quoted:
        return re.sub(r"\s+", " ", quoted[0].strip())

    # Strip visual camera boilerplate so captions & TTS read like crisp ad copy
    cleaned = re.sub(
        r"^(open with|showcase|present|deliver|show|cut to|camera|close-up of|macro shot of)\s+",
        "",
        raw,
        flags=re.I,
    )
    cleaned = re.split(r"[.;\n]", cleaned)[0].strip()
    words = cleaned.split()
    if 3 <= len(words) <= 10:
        return " ".join(words)
    if len(words) > 10:
        return " ".join(words[:9]).rstrip(",:") + "."
    return strip_beat_label(title)


def _format_ass_ts(seconds: float) -> str:
    sec = max(0.0, float(seconds))
    h = int(sec // 3600)
    m = int((sec % 3600) // 60)
    s = int(sec % 60)
    cs = int(round((sec - int(sec)) * 100))
    if cs >= 100:
        s += 1
        cs = 0
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def _escape_ass_text(text: str) -> str:
    return (
        (text or "")
        .replace("\\", r"\\")
        .replace("{", r"\{")
        .replace("}", r"\}")
        .replace("\n", " ")
        .strip()
    )


def build_kinetic_captions_ass(
    caption_segments: list[tuple[float, float, str]],
    *,
    width: int,
    height: int,
    aspect_ratio: str = "16:9",
    output_path: str | Path,
) -> Path:
    """Generates a 2026 sound-off kinetic word-chunk ASS subtitle file positioned in HUD safe zones."""
    is_vertical = str(aspect_ratio).strip() == "9:16" or height > width
    font_size = 50 if is_vertical else 46
    # 9:16 TikTok/Shorts/Reels safe zone: clear bottom 22% HUD and right 14% engagement rail
    margin_v = int(height * 0.25) if is_vertical else int(height * 0.11)
    margin_l = 60 if is_vertical else 96
    margin_r = int(width * 0.16) if is_vertical else 96
    font_name = "Poppins" if (ASSETS_FONT_DIR / "Poppins-Bold.ttf").is_file() else "DejaVu Sans"

    header = [
        "[Script Info]",
        "ScriptType: v4.00+",
        f"PlayResX: {width}",
        f"PlayResY: {height}",
        "ScaledBorderAndShadow: yes",
        "WrapStyle: 2",
        "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, "
        "Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, "
        "Alignment, MarginL, MarginR, MarginV, Encoding",
        # ASS alpha is inverted (00=opaque, FF=transparent): &H200B1120 = 87% opaque crisp dark pill
        f"Style: Kinetic,{font_name},{font_size},&H00FFFFFF,&H0081B910,&H200B1120,&H200B1120,"
        f"-1,0,0,0,100,100,0.5,0,3,14,0,2,{margin_l},{margin_r},{margin_v},1",
        "",
        "[Events]",
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
    ]

    events: list[str] = []
    for seg_start, seg_end, raw_text in caption_segments:
        clean = re.sub(r"\s+", " ", (raw_text or "").strip())
        if not clean or seg_end <= seg_start + 0.15:
            continue
        words = clean.upper().split()
        # Kinetic 2-3 word chunks pop on screen so sound-off viewers read effortlessly in 0.5-1.0s bursts
        chunk_size = 2 if is_vertical else 3
        chunks = [" ".join(words[i : i + chunk_size]) for i in range(0, len(words), chunk_size)]
        seg_dur = seg_end - seg_start
        step = seg_dur / max(1, len(chunks))
        for c_idx, chunk in enumerate(chunks):
            c_start = seg_start + c_idx * step
            c_end = min(seg_end, c_start + step)
            if c_end <= c_start + 0.08:
                continue
            c_words = chunk.split()
            # Highlight the final punch word of each chunk in high-contrast emerald (#10B981 -> ASS BGR 81B910)
            if len(c_words) >= 2:
                lead = _escape_ass_text(" ".join(c_words[:-1]))
                accent = _escape_ass_text(c_words[-1])
                styled_line = rf"{{\fscx96\fscy96\t(0,90,\fscx100\fscy100)}}{lead} {{\c&H0081B910&}}{accent}{{\c&H00FFFFFF&}}"
            else:
                accent = _escape_ass_text(c_words[0])
                styled_line = rf"{{\fscx96\fscy96\t(0,90,\fscx100\fscy100)\c&H0081B910&}}{accent}"
            events.append(
                f"Dialogue: 0,{_format_ass_ts(c_start)},{_format_ass_ts(c_end)},Kinetic,,0,0,0,,{styled_line}"
            )

    out_p = Path(output_path)
    out_p.parent.mkdir(parents=True, exist_ok=True)
    out_p.write_text("\n".join(header + events) + "\n", encoding="utf-8")
    return out_p


def probe_media_file(video_path: str | Path) -> dict[str, Any]:
    """Probes an MP4 or WAV media file with ffprobe and returns resolution, duration, audio, and byte size."""
    p = Path(video_path)
    if not p.is_file():
        return {"ok": False, "exists": False}
    size_bytes = p.stat().st_size
    ffprobe = shutil.which("ffprobe")
    if not ffprobe:
        return {"ok": size_bytes > 0, "exists": True, "size_bytes": size_bytes}
    try:
        proc = subprocess.run(
            [
                ffprobe,
                "-v",
                "error",
                "-show_entries",
                "stream=codec_type,codec_name,width,height,r_frame_rate:format=duration,size",
                "-of",
                "json",
                str(p),
            ],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        if proc.returncode != 0:
            return {"ok": False, "exists": True, "size_bytes": size_bytes}
        data = json.loads(proc.stdout or "{}")
        streams = data.get("streams") or []
        v_stream = next((s for s in streams if s.get("codec_type") == "video"), {})
        a_stream = next((s for s in streams if s.get("codec_type") == "audio"), None)
        fmt = data.get("format") or {}
        width = int(v_stream.get("width") or 0)
        height = int(v_stream.get("height") or 0)
        duration = round(float(fmt.get("duration") or 0.0), 2)
        return {
            "ok": (width > 0 and height > 0 and duration > 0.0) or (a_stream is not None and duration > 0.0),
            "exists": True,
            "width": width,
            "height": height,
            "video_codec": str(v_stream.get("codec_name") or ""),
            "has_audio": a_stream is not None,
            "audio_codec": str(a_stream.get("codec_name") or "") if a_stream else "",
            "duration_sec": duration,
            "size_bytes": int(fmt.get("size") or size_bytes),
        }
    except Exception:
        return {"ok": False, "exists": True, "size_bytes": size_bytes}


def render_branded_keyframe_png(
    prompt: str,
    *,
    title: str = "",
    campaign_name: str = "AI Marketing Studio",
    beat_index: int = 1,
    attempt: int = 1,
    aspect_ratio: str = "16:9",
    brand_rules: str = "",
    output_path: str | Path | None = None,
) -> dict[str, Any]:
    """Renders a crisp Storyboard Draft Preview keyframe PNG with 9:16/16:9 HUD safe-zone guides."""
    MEDIA_DIR.mkdir(parents=True, exist_ok=True)
    w, h = _dimensions_for_aspect(aspect_ratio)
    digest = hashlib.sha256(
        f"draft_v2|{campaign_name}|{title}|{prompt}|{aspect_ratio}|{beat_index}|{attempt}".encode("utf-8")
    ).hexdigest()[:10]
    target = Path(output_path) if output_path else (MEDIA_DIR / f"gs_kf_b{beat_index}_a{attempt}_{digest}.png")
    target.parent.mkdir(parents=True, exist_ok=True)

    palettes = [
        ((10, 25, 23), (16, 185, 129), (20, 48, 42)),
        ((15, 23, 42), (56, 189, 248), (30, 41, 59)),
        ((13, 30, 26), (52, 211, 153), (22, 54, 46)),
        ((17, 24, 39), (251, 191, 36), (31, 41, 55)),
    ]
    bg_rgb, accent_rgb, panel_rgb = palettes[(max(1, beat_index) - 1) % len(palettes)]
    is_vertical = h > w

    img = Image.new("RGB", (w, h), bg_rgb)
    draw = ImageDraw.Draw(img)

    # 2026 platform HUD safe-zone frame (9:16 clears top 14%, bottom 22%, right 14%)
    if is_vertical:
        x1 = int(w * 0.06)
        x2 = int(w * 0.86)
        y1 = int(h * 0.14)
        y2 = int(h * 0.78)
        # Subtle muted HUD exclusion bands so marketers see TikTok/Shorts overlay zones immediately
        hud_band = (7, 13, 22)
        draw.rectangle([0, 0, w, y1], fill=hud_band)
        draw.rectangle([0, y2, w, h], fill=hud_band)
        draw.rectangle([x2, y1, w, y2], fill=hud_band)
        f_hud = _load_font(15, bold=False)
        draw.text((x1, int(y1 * 0.45)), "TOP HUD SAFE MARGIN (14%)", font=f_hud, fill=(100, 116, 139))
        draw.text((x1, y2 + 24), "BOTTOM SHORTS / TIKTOK HUD ZONE (22%)", font=f_hud, fill=(100, 116, 139))
    else:
        x1 = int(w * 0.07)
        x2 = int(w * 0.93)
        y1 = int(h * 0.08)
        y2 = int(h * 0.90)

    draw.rounded_rectangle([x1, y1, x2, y2], radius=22, fill=panel_rgb, outline=accent_rgb, width=3)

    f_badge = _load_font(18 if is_vertical else 22, bold=True)
    f_title = _load_font(38 if is_vertical else 48, bold=True)
    f_body = _load_font(23 if is_vertical else 26, bold=False)
    f_cta = _load_font(22 if is_vertical else 26, bold=True)

    clean_camp = textwrap.shorten(campaign_name.strip() or "AI MARKETING STUDIO", width=20, placeholder="").upper()
    badge_text = f"DRAFT PREVIEW  |  BEAT {beat_index}  |  {clean_camp}"
    if attempt > 1:
        badge_text += f"  |  R{attempt}"
    pill_h = 42
    draw.rounded_rectangle([x1 + 24, y1 + 24, x2 - 24, y1 + 24 + pill_h], radius=21, fill=bg_rgb, outline=accent_rgb, width=2)
    draw.text((x1 + 42, y1 + 34), badge_text, font=f_badge, fill=accent_rgb)

    clean_title = strip_beat_label(title)
    wrap_title_chars = 20 if is_vertical else 32
    title_lines = textwrap.wrap(clean_title, width=wrap_title_chars)[:3]
    y_cursor = y1 + (108 if is_vertical else 104)
    for line in title_lines:
        draw.text((x1 + 32, y_cursor), line, font=f_title, fill=(248, 250, 252))
        y_cursor += 48 if is_vertical else 58

    draw.rounded_rectangle([x1 + 32, y_cursor + 6, x1 + 200, y_cursor + 14], radius=4, fill=accent_rgb)
    y_cursor += 34

    display_script = re.sub(r"^Preserve existing composition.*?Base brief:\s*", "", (prompt or "").strip(), flags=re.I)
    wrap_body_chars = 30 if is_vertical else 58
    body_lines = textwrap.wrap(display_script or clean_title, width=wrap_body_chars)[:4]
    for line in body_lines:
        draw.text((x1 + 32, y_cursor), line, font=f_body, fill=(203, 213, 225))
        y_cursor += 34 if is_vertical else 38

    # Place compact status pill right beneath body copy so lower-third caption slot stays unobstructed
    cta_label = "SAFE-ZONE CTA SLOT" if beat_index >= 3 else f"2026 ABCD DRAFT  |  {aspect_ratio}"
    cta_w = min((x2 - x1) - 64, max(260, len(cta_label) * 13 + 48))
    cta_x1 = x1 + 32
    cta_y1 = min(y_cursor + 18, y2 - 190)
    cta_y2 = cta_y1 + 46
    draw.rounded_rectangle([cta_x1, cta_y1, cta_x1 + cta_w, cta_y2], radius=23, fill=accent_rgb)
    draw.text((cta_x1 + 20, cta_y1 + 10), cta_label, font=f_cta, fill=(6, 20, 16))

    if brand_rules.strip():
        tag_font = _load_font(15, bold=False)
        draw.text((x1 + 32, y2 - 22), "HUD SAFE-ZONE LOCKED  |  USE LIVE 4-MODEL FOR FINAL AD", font=tag_font, fill=(148, 163, 184))

    img.save(target, format="PNG")
    return {
        "ok": True,
        "path": str(target),
        "filename": target.name,
        "keyframe_url": f"/media/{target.name}",
        "width": w,
        "height": h,
        "engine": "storyboard_draft_keyframe",
    }


def render_studio_beat_mp4(
    keyframe_path: str | Path,
    *,
    prompt: str = "",
    title: str = "",
    campaign_name: str = "AI Marketing Studio",
    beat_index: int = 1,
    attempt: int = 1,
    aspect_ratio: str = "16:9",
    duration_seconds: int = 3,
    output_path: str | Path | None = None,
) -> dict[str, Any]:
    """Renders a fast zero-Ken-Burns Storyboard Draft Preview beat MP4 (no sluggish linear zoompan)."""
    MEDIA_DIR.mkdir(parents=True, exist_ok=True)
    w, h = _dimensions_for_aspect(aspect_ratio)
    dur = max(2, min(15, int(duration_seconds or 3)))
    fps = 30

    kf = Path(keyframe_path) if keyframe_path else None
    if kf is None or not kf.is_file():
        kf_res = render_branded_keyframe_png(
            prompt or title or f"Beat {beat_index}",
            title=title,
            campaign_name=campaign_name,
            beat_index=beat_index,
            attempt=attempt,
            aspect_ratio=aspect_ratio,
        )
        kf = Path(kf_res["path"])

    digest = hashlib.sha256(
        f"draft_v2|{kf.name}|{prompt}|{aspect_ratio}|{dur}|{beat_index}|{attempt}".encode("utf-8")
    ).hexdigest()[:10]
    target = Path(output_path) if output_path else (MEDIA_DIR / f"gs_beat_b{beat_index}_a{attempt}_{digest}.mp4")
    target.parent.mkdir(parents=True, exist_ok=True)

    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        return {"ok": False, "error": "ffmpeg not found on PATH"}

    # Clean static storyboard wireframe (zero Ken Burns creep) + snappy 0.10s fade-in + safe-zone bottom bar
    vf = (
        f"scale={w}:{h}:force_original_aspect_ratio=increase,"
        f"crop={w}:{h},fps={fps},"
        f"fade=t=in:st=0:d=0.10,"
        f"drawbox=x=0:y={h - 8}:w={w}:h=8:color=0x10b981@0.85:t=fill,"
        f"format=yuv420p"
    )
    af = f"anullsrc=r=48000:cl=stereo:d={dur}"

    cmd = [
        ffmpeg,
        "-y",
        "-loop",
        "1",
        "-framerate",
        str(fps),
        "-t",
        str(dur),
        "-i",
        str(kf),
        "-f",
        "lavfi",
        "-t",
        str(dur),
        "-i",
        af,
        "-vf",
        vf,
        "-t",
        str(dur),
        "-threads",
        "4",
        "-c:v",
        "libx264",
        "-preset",
        "ultrafast",
        "-tune",
        "stillimage",
        "-crf",
        "22",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        "-b:a",
        "128k",
        "-ar",
        "48000",
        "-ac",
        "2",
        "-movflags",
        "+faststart",
        "-shortest",
        str(target),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=60, check=False)
    if proc.returncode != 0 or not target.is_file() or target.stat().st_size == 0:
        return {"ok": False, "error": f"ffmpeg beat render failed: {(proc.stderr or '')[-300:]}"}

    probe = probe_media_file(target)
    return {
        "ok": True,
        "path": str(target),
        "filename": target.name,
        "video_url": f"/media/{target.name}",
        "keyframe_path": str(kf),
        "keyframe_url": f"/media/{kf.name}",
        "engine": "storyboard_draft_preview",
        "probe": probe,
    }


def _escape_ffmpeg_filter_path(p: str | Path) -> str:
    """Escapes a file path for FFmpeg libass filter option values."""
    s = str(p).replace("\\", "/")
    return s.replace(":", r"\:").replace("'", r"\'")


def stitch_master_benchmark_video(
    beat_video_paths: list[str],
    *,
    aspect_ratio: str = "16:9",
    campaign_name: str = "AI Marketing Studio",
    output_path: str | Path | None = None,
    beat_durations: list[float] | None = None,
    beat_captions: list[str] | None = None,
    beat_audio_paths: list[str | None] | None = None,
    beat_lipsync_flags: list[bool] | None = None,
    voiceover_audio_path: str | Path | None = None,
    transition_duration: float = 0.25,
    burn_captions: bool = True,
) -> dict[str, Any]:
    """Stitches winning beat MP4s with 2026 subtractive pacing, xfade transitions, kinetic captions, and TTS/lip-sync audio."""
    valid_indices = [
        idx
        for idx, p in enumerate(beat_video_paths)
        if p and Path(p).is_file() and Path(p).stat().st_size > 0
    ]
    if not valid_indices:
        return {"ok": False, "error": "No valid beat MP4 files available to stitch"}

    valid_paths = [str(Path(beat_video_paths[i])) for i in valid_indices]
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        return {"ok": False, "error": "ffmpeg not found on PATH"}

    MEDIA_DIR.mkdir(parents=True, exist_ok=True)
    w, h = _dimensions_for_aspect(aspect_ratio)
    ratio_slug = "9x16" if str(aspect_ratio).strip() == "9:16" else "16x9"

    resolved_beat_audios: dict[int, Path] = {}
    if beat_audio_paths:
        for orig_idx in valid_indices:
            if orig_idx < len(beat_audio_paths) and beat_audio_paths[orig_idx]:
                ba_p = Path(str(beat_audio_paths[orig_idx]))
                if ba_p.is_file() and ba_p.stat().st_size > 256:
                    resolved_beat_audios[orig_idx] = ba_p
    has_per_beat_audio = bool(resolved_beat_audios)

    vo_path: Path | None = None
    if (
        not has_per_beat_audio
        and voiceover_audio_path
        and Path(voiceover_audio_path).is_file()
        and Path(voiceover_audio_path).stat().st_size > 256
    ):
        vo_path = Path(voiceover_audio_path)

    sig_parts = [f"{Path(p).name}:{Path(p).stat().st_size}" for p in valid_paths]
    if beat_durations:
        sig_parts.append("durs=" + ",".join(f"{float(d):.2f}" for d in beat_durations))
    if beat_captions and burn_captions:
        sig_parts.append("caps=" + "|".join(str(c) for c in beat_captions))
    if has_per_beat_audio:
        sig_parts.append(
            "ba="
            + ",".join(
                f"{idx}:{resolved_beat_audios[idx].name}:{resolved_beat_audios[idx].stat().st_size}"
                for idx in sorted(resolved_beat_audios)
            )
        )
    if beat_lipsync_flags:
        sig_parts.append("ls=" + ",".join("1" if f else "0" for f in beat_lipsync_flags))
    if vo_path:
        sig_parts.append(f"vo={vo_path.name}:{vo_path.stat().st_size}")
    digest = hashlib.sha256(
        f"v2026|{campaign_name}|{aspect_ratio}|{'|'.join(sig_parts)}".encode("utf-8")
    ).hexdigest()[:10]
    target = (
        Path(output_path)
        if output_path
        else (MEDIA_DIR / f"gs_master_{_slugify(campaign_name)}_{ratio_slug}_{digest}.mp4")
    )
    target.parent.mkdir(parents=True, exist_ok=True)

    # Probe every beat and compute subtractive dead-air trim windows (preserving lip-synced beats untouched!)
    clip_specs: list[dict[str, Any]] = []
    for out_idx, orig_idx in enumerate(valid_indices):
        vp = valid_paths[out_idx]
        info = probe_media_file(vp)
        src_dur = max(0.8, float(info.get("duration_sec") or 4.0))
        req_dur = None
        if beat_durations and orig_idx < len(beat_durations) and beat_durations[orig_idx]:
            req_dur = max(1.2, float(beat_durations[orig_idx]))
        ba_p = resolved_beat_audios.get(orig_idx)
        ba_dur = 0.0
        if ba_p is not None:
            ba_dur = float(probe_media_file(ba_p).get("duration_sec") or 0.0)
        if beat_lipsync_flags is not None and orig_idx < len(beat_lipsync_flags):
            is_lipsync = bool(beat_lipsync_flags[orig_idx])
        else:
            is_lipsync = ba_p is not None

        if is_lipsync:
            # Never subtractively trim a lip-synced beat shorter than its synced audio or shift start_frame=0
            trim_start = 0.0
            if req_dur is not None:
                eff_dur = min(src_dur, max(req_dur, min(src_dur, ba_dur))) if ba_dur > 0.0 else src_dur
            else:
                eff_dur = src_dur
        elif req_dur is not None and src_dur > req_dur + 0.1:
            # Subtractive editing: skip 0.25s lead-in dead air when source exceeds requested punch cut
            trim_start = 0.25 if (src_dur - req_dur) >= 0.4 else 0.0
            eff_dur = min(req_dur, max(0.8, src_dur - trim_start))
        else:
            trim_start = 0.0
            eff_dur = src_dur
        cap_text = ""
        if beat_captions and orig_idx < len(beat_captions):
            cap_text = str(beat_captions[orig_idx] or "").strip()
        clip_specs.append(
            {
                "path": vp,
                "src_dur": src_dur,
                "trim_start": trim_start,
                "eff_dur": round(eff_dur, 3),
                "has_audio": bool(info.get("has_audio")),
                "caption": cap_text,
                "beat_audio_path": ba_p,
                "beat_audio_dur": ba_dur,
                "is_lipsync": is_lipsync,
            }
        )

    n = len(clip_specs)
    min_dur = min(c["eff_dur"] for c in clip_specs)
    xfade_d = round(min(max(0.0, float(transition_duration)), min_dur * 0.30), 3) if n > 1 else 0.0
    if xfade_d < 0.08:
        xfade_d = 0.0

    # Compute exact beat onset timestamps & xfade offsets so per-beat lip-sync audio locks at 0.0ms
    beat_starts: list[float] = [0.0]
    xfade_offsets: list[float] = []
    cum_dur = clip_specs[0]["eff_dur"]
    for idx in range(1, n):
        if xfade_d > 0.0:
            offset = max(0.05, round(cum_dur - xfade_d, 3))
            xfade_offsets.append(offset)
            beat_starts.append(offset)
            cum_dur = offset + clip_specs[idx]["eff_dur"]
        else:
            beat_starts.append(round(cum_dur, 3))
            cum_dur = cum_dur + clip_specs[idx]["eff_dur"]
    master_dur = max(1.0, round(cum_dur, 3))

    caption_segments: list[tuple[float, float, str]] = []
    for idx, c in enumerate(clip_specs):
        seg_start = beat_starts[idx] + (0.06 if idx == 0 else xfade_d * 0.5)
        seg_end = beat_starts[idx] + c["eff_dur"] - (xfade_d * 0.5 if idx < n - 1 else 0.06)
        if c["caption"]:
            caption_segments.append((seg_start, max(seg_start + 0.2, seg_end), c["caption"]))

    cmd: list[str] = [ffmpeg, "-y"]
    filter_segments: list[str] = []

    for idx, c in enumerate(clip_specs):
        cmd.extend(["-i", c["path"]])
        v_in = f"[{idx}:v]"
        trim_filter = f"trim=start={c['trim_start']:.3f}:duration={c['eff_dur']:.3f},setpts=PTS-STARTPTS"
        filter_segments.append(
            f"{v_in}{trim_filter},"
            f"scale={w}:{h}:force_original_aspect_ratio=increase,"
            f"crop={w}:{h},fps=30,setsar=1,format=yuv420p[v{idx}]"
        )
        if not has_per_beat_audio:
            if c["has_audio"]:
                filter_segments.append(
                    f"[{idx}:a]atrim=start={c['trim_start']:.3f}:duration={c['eff_dur']:.3f},asetpts=PTS-STARTPTS,"
                    f"aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo[a{idx}]"
                )
            else:
                filter_segments.append(
                    f"anullsrc=r=48000:cl=stereo:d={c['eff_dur']:.3f},"
                    f"aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo[a{idx}]"
                )

    next_input_idx = n
    per_beat_audio_inputs: list[tuple[int, int, dict[str, Any]]] = []
    vo_input_idx: int | None = None
    if has_per_beat_audio:
        for idx, c in enumerate(clip_specs):
            if c["beat_audio_path"] is not None:
                per_beat_audio_inputs.append((idx, next_input_idx, c))
                cmd.extend(["-i", str(c["beat_audio_path"])])
                next_input_idx += 1
    elif vo_path is not None:
        vo_input_idx = next_input_idx
        cmd.extend(["-i", str(vo_path)])
        next_input_idx += 1

    # Chain snappy xfade video transitions + acrossfade audio across beats (omit native audio chain when per-beat lip-sync audio replaces it)
    transitions_used: list[str] = []
    if n == 1:
        v_chain_label = "v0"
        a_chain_label = "" if has_per_beat_audio else "a0"
    elif xfade_d > 0.0:
        prev_v = "v0"
        prev_a = "" if has_per_beat_audio else "a0"
        for idx in range(1, n):
            t_name = _XFADE_CYCLE[(idx - 1) % len(_XFADE_CYCLE)]
            transitions_used.append(t_name)
            offset = xfade_offsets[idx - 1]
            next_v = f"vx{idx}"
            filter_segments.append(
                f"[{prev_v}][v{idx}]xfade=transition={t_name}:duration={xfade_d:.3f}:offset={offset:.3f}[{next_v}]"
            )
            prev_v = next_v
            if not has_per_beat_audio:
                next_a = f"ax{idx}"
                filter_segments.append(
                    f"[{prev_a}][a{idx}]acrossfade=d={xfade_d:.3f}:c1=tri:c2=tri[{next_a}]"
                )
                prev_a = next_a
        v_chain_label = prev_v
        a_chain_label = prev_a
    else:
        if has_per_beat_audio:
            concat_in = "".join(f"[v{i}]" for i in range(n))
            filter_segments.append(f"{concat_in}concat=n={n}:v=1:a=0[vcat]")
            v_chain_label = "vcat"
            a_chain_label = ""
        else:
            concat_in = "".join(f"[v{i}][a{i}]" for i in range(n))
            filter_segments.append(f"{concat_in}concat=n={n}:v=1:a=1[vcat][acat]")
            v_chain_label = "vcat"
            a_chain_label = "acat"

    # Burn high-contrast 2026 sound-off kinetic ASS captions if provided
    captions_burned = False
    tmp_ass_dir: tempfile.TemporaryDirectory[str] | None = None
    try:
        if burn_captions and caption_segments:
            tmp_ass_dir = tempfile.TemporaryDirectory(prefix="ams_caps_")
            ass_path = build_kinetic_captions_ass(
                caption_segments,
                width=w,
                height=h,
                aspect_ratio=aspect_ratio,
                output_path=Path(tmp_ass_dir.name) / "kinetic.ass",
            )
            escaped_ass = _escape_ffmpeg_filter_path(ass_path)
            if ASSETS_FONT_DIR.is_dir():
                escaped_fonts = _escape_ffmpeg_filter_path(ASSETS_FONT_DIR)
                filter_segments.append(
                    f"[{v_chain_label}]ass='{escaped_ass}':fontsdir='{escaped_fonts}',format=yuv420p[vfinal]"
                )
            else:
                filter_segments.append(f"[{v_chain_label}]ass='{escaped_ass}',format=yuv420p[vfinal]")
            v_chain_label = "vfinal"
            captions_burned = True

        # Mix per-beat lip-sync aligned audio tracks OR single-pass Gemini 3.8 Flash TTS narration (-16 LUFS)
        audio_engine = "native_beat_audio" if any(c["has_audio"] for c in clip_specs) else "silent_draft_track"
        audio_sync_mode = "standard_single_pass"
        lipsync_beats_count = sum(1 for c in clip_specs if c["is_lipsync"])
        if per_beat_audio_inputs:
            ba_labels: list[str] = []
            for idx, inp_idx, c in per_beat_audio_inputs:
                delay_ms = int(round(beat_starts[idx] * 1000.0))
                tempo_part = ""
                slot_trim = ""
                if not c["is_lipsync"]:
                    ba_dur = float(c["beat_audio_dur"] or 0.0)
                    if ba_dur > c["eff_dur"] + 0.15 and c["eff_dur"] > 0.8:
                        ratio = min(1.25, round(ba_dur / c["eff_dur"], 3))
                        tempo_part = f"atempo={ratio:.3f},"
                    slot_trim = f"atrim=0:{c['eff_dur']:.3f},asetpts=PTS-STARTPTS,"
                delay_part = f"adelay={delay_ms}|{delay_ms}," if delay_ms > 0 else ""
                lbl = f"ba{idx}"
                filter_segments.append(
                    f"[{inp_idx}:a]{tempo_part}{slot_trim}"
                    f"aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo,"
                    f"{delay_part}apad=whole_dur={master_dur:.3f},atrim=0:{master_dur:.3f}[{lbl}]"
                )
                ba_labels.append(lbl)
            if len(ba_labels) == 1:
                filter_segments.append(
                    f"[{ba_labels[0]}]loudnorm=I=-16:TP=-1.5:LRA=11[afinal]"
                )
            else:
                mix_in = "".join(f"[{lb}]" for lb in ba_labels)
                filter_segments.append(
                    f"{mix_in}amix=inputs={len(ba_labels)}:duration=first:dropout_transition=0:normalize=0,"
                    "loudnorm=I=-16:TP=-1.5:LRA=11[afinal]"
                )
            a_chain_label = "afinal"
            audio_engine = "omni_12_lipsync_lipsync_per_beat_tts"
            audio_sync_mode = "per_beat_lipsync_aligned"
        elif vo_input_idx is not None:
            vo_probe = probe_media_file(vo_path)
            vo_dur = float(vo_probe.get("duration_sec") or 0.0)
            # Gently speed up narration slightly (<= 1.25x) if voiceover runs longer than master ad duration
            tempo_filter = ""
            if vo_dur > master_dur + 0.25 and master_dur > 1.0:
                ratio = min(1.25, round(vo_dur / master_dur, 3))
                tempo_filter = f"atempo={ratio:.3f},"
            filter_segments.append(
                f"[{vo_input_idx}:a]{tempo_filter}aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo,"
                f"apad=whole_dur={master_dur:.3f},atrim=0:{master_dur:.3f},volume=1.35[avo]"
            )
            filter_segments.append(f"[{a_chain_label}]volume=0.28[abed]")
            filter_segments.append(
                "[abed][avo]amix=inputs=2:duration=first:dropout_transition=0.2,"
                "loudnorm=I=-16:TP=-1.5:LRA=11[afinal]"
            )
            a_chain_label = "afinal"
            audio_engine = "gemini_3.8_flash_tts"

        filter_complex = ";".join(filter_segments)
        cmd.extend(
            [
                "-filter_complex",
                filter_complex,
                "-map",
                f"[{v_chain_label}]",
                "-map",
                f"[{a_chain_label}]",
                "-threads",
                "4",
                "-c:v",
                "libx264",
                "-preset",
                "superfast",
                "-crf",
                "20",
                "-pix_fmt",
                "yuv420p",
                "-c:a",
                "aac",
                "-b:a",
                "160k",
                "-ar",
                "48000",
                "-ac",
                "2",
                "-movflags",
                "+faststart",
                "-t",
                f"{master_dur:.3f}",
                str(target),
            ]
        )
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=180, check=False)
        except subprocess.TimeoutExpired:
            if target.exists() and target.stat().st_size == 0:
                target.unlink(missing_ok=True)
            return {"ok": False, "error": "ffmpeg stitch timed out after 180s"}
        if proc.returncode != 0 or not target.is_file() or target.stat().st_size == 0:
            if target.exists() and target.stat().st_size == 0:
                target.unlink(missing_ok=True)
            return {"ok": False, "error": f"ffmpeg stitch failed: {(proc.stderr or '')[-450:]}"}
    finally:
        if tmp_ass_dir is not None:
            tmp_ass_dir.cleanup()

    probe = probe_media_file(target)
    eff_durs = [c["eff_dur"] for c in clip_specs]
    is_variable_abcd = (len(set(round(d, 1) for d in eff_durs)) > 1) or (eff_durs[0] <= 3.0)
    return {
        "ok": True,
        "path": str(target),
        "filename": target.name,
        "video_url": f"/media/{target.name}",
        "beats_stitched": n,
        "width": probe.get("width", w),
        "height": probe.get("height", h),
        "duration_sec": probe.get("duration_sec", 0.0),
        "has_audio": probe.get("has_audio", False),
        "size_bytes": probe.get("size_bytes", target.stat().st_size),
        "transitions_used": transitions_used,
        "captions_burned": captions_burned,
        "audio_engine": audio_engine,
        "audio_sync_mode": audio_sync_mode,
        "lipsync_beats_count": lipsync_beats_count,
        "beat_starts": [round(s, 3) for s in beat_starts],
        "pacing_profile": "2026_abcd_variable" if is_variable_abcd else "custom",
        "probe": probe,
    }
