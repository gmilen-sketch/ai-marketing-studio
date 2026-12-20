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

"""
Role: Dual-Lane AI Marketing Team Presenter / Spokesperson Engine.
Purpose: Manages enrolled team presenter profiles (portrait + 24kHz voice reference),
  clones authentic speaker voices via Vertex AI (`ReplicatedVoiceConfig`) or RPC Voice Clone
  (`models/gemini-3.8-flash-tts`), masters broadcast audio (-16 LUFS, -54 dBFS room tone),
  renders lip-synced talking-head beats via `gemini-omni-1.2-flash` (+1 frame trim),
  Vertex `gemini-omni-1.2-flash`, or deterministic offline FFmpeg preview, and composites
  1080p deliverables in `marketing_commercial` (4-scene ad director + ducked Lyria 3 music),
  `split_screen_meet`, `fullscreen`, or `pip_overlay` layouts.
How It Is Used: Imported by `app/routers/presenter_studio.py` and tested by
  `tests/unit/test_presenter_avatar_studio.py`.
"""

from __future__ import annotations

import base64
import hashlib
import json
import math
import os
import re
import shutil
import struct
import subprocess
import tempfile
import time
import uuid
import wave
from pathlib import Path
from typing import Any

from fastapi import HTTPException
from google.genai import interactions, types
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

from app.genai_media_engines import (
    _extract_image_bytes_from_response,
    _extract_media_from_interaction,
    synthesize_native_tts,
)
from app.model_router import (
    build_generate_content_config,
    create_genai_client,
    get_gcp_project,
    get_tts_model,
    get_video_model,
    with_genai_retry,
)
from app.telemetry_broker import telemetry_broker

PROJECT_DIR = Path(__file__).resolve().parent.parent
MEDIA_DIR = PROJECT_DIR / "media"
ASSETS_DIR = PROJECT_DIR / "assets"

MEDIA_GENERATE_BIN = os.environ.get("AMS_MEDIA_GENERATE_BIN", "").strip()
RPC_TTS_MODEL = "models/gemini-3.8-flash-tts"
LIPSYNC_VIDEO_MODEL = "gemini-omni-1.2-flash"
RPC_GATEWAY_TARGET = os.environ.get(
    "AMS_TTS_RPC_TARGET", "generativelanguage.googleapis.com:443"
).strip()
RPC_GENERATE_METHOD = "google.ai.generativelanguage.v1beta.GenerativeService.GenerateContent"

DEFAULT_PRESENTER_ID = "brand_source_presenter"
_SAFE_PRESENTER_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")

FPS = 24
DEFAULT_ROBOTO_FONT = "/usr/share/fonts/truetype/roboto/unhinted/RobotoTTF/Roboto-Regular.ttf"
FALLBACK_DEJAVU_FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
POPPINS_FONT_PATHS = {
    "bold": str(ASSETS_DIR / "fonts" / "Poppins-Bold.ttf"),
    "semibold": str(ASSETS_DIR / "fonts" / "Poppins-SemiBold.ttf"),
    "medium": str(ASSETS_DIR / "fonts" / "Poppins-Medium.ttf"),
    "regular": str(ASSETS_DIR / "fonts" / "Poppins-Medium.ttf"),
}
DEFAULT_LYRIA_MUSIC_BED = ASSETS_DIR / "brand_lyria3_upbeat_tech_bed.mp3"
BRAND_LOGO_WHITE_PATH = ASSETS_DIR / "brand_logo_white.png"
NB3_ASSETS_DIR = ASSETS_DIR / "nb3"
NB3_PARALLAX_PROPS = (
    NB3_ASSETS_DIR / "prop_ai_security_shield.png",
    NB3_ASSETS_DIR / "prop_c4d_server_rack.png",
    NB3_ASSETS_DIR / "prop_ttfb_speedometer_gauge.png",
)
NB3_ENDCARD_SVG = NB3_ASSETS_DIR / "brand_endcard_master.svg"
NB3_OMNI_HERO_MP4 = NB3_ASSETS_DIR / "c4d_hero_omni12_1080p.mp4"
COMMERCIAL_BROLL_CLIPS = (
    MEDIA_DIR / "brand_v2_orig_seg_3_isolation_cube.mp4",
    MEDIA_DIR / "brand_v2_orig_seg_2_cloud_stack.mp4",
    MEDIA_DIR / "brand_v2_orig_seg_5_browser_gauge.mp4",
)


def get_presenters_root() -> Path:
    raw = os.environ.get("AMS_PRESENTERS_DIR") or str(PROJECT_DIR / "artifacts" / "presenters")
    return Path(raw).resolve()


def _resolve_font_path() -> str:
    if os.path.isfile(DEFAULT_ROBOTO_FONT):
        return DEFAULT_ROBOTO_FONT
    if os.path.isfile(FALLBACK_DEJAVU_FONT):
        return FALLBACK_DEJAVU_FONT
    return ""


def _resolve_rpc_cli_bin() -> str | None:
    cand = os.environ.get("AMS_RPC_CLI_BIN", "").strip()
    if cand and os.path.isfile(cand) and os.access(cand, os.X_OK):
        return cand
    return None


def _resolve_media_generate_bin() -> str | None:
    if MEDIA_GENERATE_BIN and os.path.isfile(MEDIA_GENERATE_BIN) and os.access(MEDIA_GENERATE_BIN, os.X_OK):
        return MEDIA_GENERATE_BIN
    return shutil.which("generate")


def get_engine_availability() -> dict[str, Any]:
    """Reports runtime availability of Vertex AI and optional RPC voice/video lanes."""
    has_rpc_cli = bool(_resolve_rpc_cli_bin())
    has_lipsync_gen = bool(_resolve_media_generate_bin())
    has_vertex_env = bool(
        get_gcp_project()
        or os.environ.get("GEMINI_API_KEY")
        or os.environ.get("GOOGLE_API_KEY")
        or (os.environ.get("GOOGLE_GENAI_USE_VERTEXAI") or "").strip().lower() in {"1", "true", "yes"}
    )
    return {
        "vertex_replicated": has_vertex_env,
        "rpc_replicated": has_rpc_cli,
        "omni_12_lipsync": has_lipsync_gen,
        "omni_12_flash": has_vertex_env,
        "nb3_visual_pack": all(p.is_file() for p in NB3_PARALLAX_PROPS) and NB3_ENDCARD_SVG.is_file(),
        "nb3_omni_broll": NB3_OMNI_HERO_MP4.is_file(),
        "prebuilt": True,
        "deterministic": True,
        "tts_model": get_tts_model(),
        "video_model": get_video_model(),
        "rpc_tts_model": RPC_TTS_MODEL,
        "lipsync_video_model": LIPSYNC_VIDEO_MODEL,
    }


def validate_presenter_id(presenter_id: str, root: Path | None = None) -> Path:
    """Validates presenter_id strictly against traversal and returns contained directory."""
    raw = (presenter_id or "").strip()
    lower = raw.lower()
    if (
        not raw
        or "\x00" in raw
        or "/" in raw
        or "\\" in raw
        or "%2f" in lower
        or "%5c" in lower
        or ".." in raw
        or raw.startswith(".")
        or not _SAFE_PRESENTER_ID_RE.match(raw)
    ):
        raise HTTPException(status_code=403, detail="Invalid presenter_id")

    base = (root or get_presenters_root()).resolve()
    target = (base / raw).resolve()
    if not target.is_relative_to(base) or target == base:
        raise HTTPException(status_code=403, detail="Invalid presenter_id")
    return target


def _slugify_presenter_id(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "_", (name or "presenter").strip().lower()).strip("_")
    slug = slug[:36] or "presenter"
    return f"{slug}_{uuid.uuid4().hex[:6]}"


def _ffprobe_duration(path: str | Path) -> float:
    try:
        out = subprocess.check_output(
            [
                "ffprobe",
                "-v",
                "error",
                "-show_entries",
                "format=duration",
                "-of",
                "default=noprint_wrappers=1:nokey=1",
                str(path),
            ],
            text=True,
        ).strip()
        return max(0.0, float(out))
    except Exception:
        return 0.0


def _ffprobe_video_info(path: str | Path) -> dict[str, Any]:
    out = subprocess.check_output(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_format",
            "-show_streams",
            "-of",
            "json",
            str(path),
        ],
        text=True,
    )
    info = json.loads(out)
    v_stream = next((s for s in info.get("streams", []) if s.get("codec_type") == "video"), {})
    a_stream = next((s for s in info.get("streams", []) if s.get("codec_type") == "audio"), {})
    return {
        "duration_sec": round(float(info.get("format", {}).get("duration") or 0.0), 3),
        "width": int(v_stream.get("width") or 0),
        "height": int(v_stream.get("height") or 0),
        "nb_frames": int(v_stream.get("nb_frames") or 0),
        "has_audio": bool(a_stream),
        "audio_sample_rate": int(a_stream.get("sample_rate") or 0) if a_stream else 0,
    }


def _normalize_portrait_image(src_path: Path, dst_png: Path) -> None:
    dst_png.parent.mkdir(parents=True, exist_ok=True)
    subprocess.check_call(
        [
            "ffmpeg",
            "-y",
            "-v",
            "error",
            "-i",
            str(src_path),
            "-vf",
            "scale=1280:720:force_original_aspect_ratio=decrease,"
            "pad=1280:720:(ow-iw)/2:(oh-ih)/2:color=#0B231C,setsar=1,format=rgb24",
            "-frames:v",
            "1",
            str(dst_png),
        ]
    )


def _extract_portrait_from_video(video_path: Path, dst_png: Path, timestamp_sec: float | None = None) -> None:
    dur = _ffprobe_duration(video_path)
    ts = timestamp_sec if timestamp_sec is not None else min(1.5, max(0.05, dur * 0.25))
    dst_png.parent.mkdir(parents=True, exist_ok=True)
    subprocess.check_call(
        [
            "ffmpeg",
            "-y",
            "-v",
            "error",
            "-ss",
            f"{ts:.3f}",
            "-i",
            str(video_path),
            "-vf",
            "scale=1280:720:force_original_aspect_ratio=decrease,"
            "pad=1280:720:(ow-iw)/2:(oh-ih)/2:color=#0B231C,setsar=1,format=rgb24",
            "-frames:v",
            "1",
            str(dst_png),
        ]
    )


def _normalize_voice_to_24k_wav(src_path: Path, dst_wav: Path, *, max_sec: float = 25.0) -> float:
    dst_wav.parent.mkdir(parents=True, exist_ok=True)
    subprocess.check_call(
        [
            "ffmpeg",
            "-y",
            "-v",
            "error",
            "-i",
            str(src_path),
            "-vn",
            "-t",
            f"{max_sec:.2f}",
            "-af",
            "silenceremove=start_periods=1:start_threshold=-45dB:start_silence=0.1",
            "-ac",
            "1",
            "-ar",
            "24000",
            "-c:a",
            "pcm_s16le",
            str(dst_wav),
        ]
    )
    dur = _ffprobe_duration(dst_wav)
    if dur < 0.05:
        subprocess.check_call(
            [
                "ffmpeg",
                "-y",
                "-v",
                "error",
                "-i",
                str(src_path),
                "-vn",
                "-t",
                f"{max_sec:.2f}",
                "-ac",
                "1",
                "-ar",
                "24000",
                "-c:a",
                "pcm_s16le",
                str(dst_wav),
            ]
        )
        dur = _ffprobe_duration(dst_wav)
    return round(dur, 3)


def _wrap_pcm16_as_wav(pcm_bytes: bytes, out_wav: Path, *, sample_rate: int = 24000, channels: int = 1) -> float:
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(out_wav), "wb") as wf:
        wf.setnchannels(channels)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm_bytes)
    return round(len(pcm_bytes) / float(sample_rate * channels * 2), 3)


def _sanitize_pronunciation_overrides(raw: Any) -> dict[str, str]:
    if not isinstance(raw, dict):
        return {}
    clean: dict[str, str] = {}
    for k, v in raw.items():
        ks = str(k or "").strip()
        vs = str(v or "").strip()
        if ks and vs:
            clean[ks[:80]] = vs[:120]
    return clean


def _hydrate_presenter_profile(data: dict[str, Any], pid: str, pdir: Path) -> dict[str, Any]:
    """Ensures every presenter record exposes consistent Assets Vault + legacy fields."""
    hydrated = dict(data)
    portrait_p = (pdir / "portrait.png").resolve()
    hero_jpg_p = (pdir / "hero_1280x720.jpg").resolve()
    voice_p = (pdir / "voice_ref_24k.wav").resolve()

    display_name = str(hydrated.get("display_name") or hydrated.get("name") or pid).strip() or pid
    role = str(hydrated.get("role") or "Team Spokesperson").strip() or "Team Spokesperson"
    posture_raw = str(hydrated.get("posture") or "seated").strip().lower()
    posture = "standing" if posture_raw == "standing" else "seated"
    consent_ok = bool(hydrated.get("consent_recorded", hydrated.get("consent_confirmed", False)))
    has_hero_jpg = hero_jpg_p.is_file()

    hydrated["presenter_id"] = pid
    hydrated["display_name"] = display_name
    hydrated["name"] = display_name
    hydrated["role"] = role
    hydrated["portrait_path"] = str(portrait_p)
    hydrated["portrait_url"] = f"/api/studio/presenters/{pid}/portrait"
    hydrated["hero_image_path"] = str(hero_jpg_p) if has_hero_jpg else str(portrait_p)
    hydrated["hero_image_url"] = (
        f"/api/studio/presenters/{pid}/hero" if has_hero_jpg else f"/api/studio/presenters/{pid}/portrait"
    )
    hydrated["voice_ref_path"] = str(voice_p)
    hydrated["voice_ref_wav"] = str(voice_p)
    hydrated["voice_ref_url"] = f"/api/studio/presenters/{pid}/voice"
    hydrated["voice_duration_sec"] = round(float(hydrated.get("voice_duration_sec") or 0.0), 3)
    hydrated["posture"] = posture
    hydrated["eyewear_enabled"] = bool(hydrated.get("eyewear_enabled", False))
    hydrated["pronunciation_overrides"] = _sanitize_pronunciation_overrides(
        hydrated.get("pronunciation_overrides")
    )
    hydrated["consent_confirmed"] = consent_ok
    hydrated["consent_recorded"] = consent_ok
    hydrated["explainer_calibrated"] = bool(hydrated.get("explainer_calibrated", has_hero_jpg))
    return hydrated


class PresenterStore:
    """Persistent registry of consented team presenters under artifacts/presenters/."""

    def __init__(self, presenters_dir: str | Path | None = None) -> None:
        self._explicit_dir = Path(presenters_dir).resolve() if presenters_dir else None

    @property
    def root(self) -> Path:
        base = self._explicit_dir or get_presenters_root()
        base.mkdir(parents=True, exist_ok=True)
        return base

    def ensure_seeded(self) -> dict[str, Any]:
        """Auto-seeds the official CloudHost real-person source presenter (`brand_source_presenter`)."""
        pdir = validate_presenter_id(DEFAULT_PRESENTER_ID, self.root)
        pdir.mkdir(parents=True, exist_ok=True)
        profile_path = pdir / "profile.json"
        portrait_path = pdir / "portrait.png"
        voice_path = pdir / "voice_ref_24k.wav"

        motion_clip = ASSETS_DIR / "brand_presenter_live_motion.mp4"
        ref_clip = MEDIA_DIR / "brand_reference_graphics_only.mp4"
        fallback_png = ASSETS_DIR / "brand_ref_presenter_clean.png"

        if not portrait_path.is_file():
            if motion_clip.is_file():
                _extract_portrait_from_video(motion_clip, portrait_path, timestamp_sec=5.85)
            elif fallback_png.is_file():
                _normalize_portrait_image(fallback_png, portrait_path)
            elif ref_clip.is_file():
                _extract_portrait_from_video(ref_clip, portrait_path, timestamp_sec=2.15)
            else:
                Image.new("RGB", (1280, 720), (11, 35, 28)).save(portrait_path, format="PNG")

        if not voice_path.is_file():
            if motion_clip.is_file():
                _normalize_voice_to_24k_wav(motion_clip, voice_path, max_sec=25.0)
            elif ref_clip.is_file():
                _normalize_voice_to_24k_wav(ref_clip, voice_path, max_sec=25.0)
            else:
                # 2s silent fallback WAV if repo media absent
                _wrap_pcm16_as_wav(b"\x00\x00" * 48000, voice_path)

        if profile_path.is_file():
            try:
                data = json.loads(profile_path.read_text(encoding="utf-8"))
                return _hydrate_presenter_profile(data, DEFAULT_PRESENTER_ID, pdir)
            except Exception:
                pass

        voice_dur = _ffprobe_duration(voice_path)
        profile = _hydrate_presenter_profile(
            {
                "presenter_id": DEFAULT_PRESENTER_ID,
                "name": "CloudHost Spokesperson",
                "display_name": "CloudHost Spokesperson",
                "role": "Official Brand Presenter",
                "consent_confirmed": True,
                "consent_recorded": True,
                "source_label": "brand_source_video",
                "voice_duration_sec": round(voice_dur, 3),
                "posture": "seated",
                "eyewear_enabled": False,
                "pronunciation_overrides": {},
                "explainer_calibrated": False,
                "is_default": True,
                "created_at": int(time.time()),
            },
            DEFAULT_PRESENTER_ID,
            pdir,
        )
        profile_path.write_text(json.dumps(profile, indent=2), encoding="utf-8")
        return profile

    def list_presenters(self) -> list[dict[str, Any]]:
        self.ensure_seeded()
        items: list[dict[str, Any]] = []
        for child in self.root.iterdir():
            if not child.is_dir():
                continue
            prof_file = child / "profile.json"
            if not prof_file.is_file():
                continue
            try:
                data = json.loads(prof_file.read_text(encoding="utf-8"))
                pid = str(data.get("presenter_id") or child.name)
                items.append(_hydrate_presenter_profile(data, pid, child))
            except Exception:
                continue
        items.sort(
            key=lambda p: (
                0 if p.get("presenter_id") == DEFAULT_PRESENTER_ID else 1,
                -int(p.get("created_at") or 0),
            )
        )
        return items

    def get_presenter(self, presenter_id: str) -> dict[str, Any]:
        pdir = validate_presenter_id(presenter_id, self.root)
        if presenter_id == DEFAULT_PRESENTER_ID and not (pdir / "profile.json").is_file():
            return self.ensure_seeded()
        prof_file = pdir / "profile.json"
        if not prof_file.is_file():
            raise HTTPException(status_code=404, detail=f"Presenter '{presenter_id}' not found")
        data = json.loads(prof_file.read_text(encoding="utf-8"))
        return _hydrate_presenter_profile(data, presenter_id, pdir)

    def get_portrait_path(self, presenter_id: str) -> Path:
        pdir = validate_presenter_id(presenter_id, self.root)
        if presenter_id == DEFAULT_PRESENTER_ID and not (pdir / "portrait.png").is_file():
            self.ensure_seeded()
        portrait = (pdir / "portrait.png").resolve()
        if not portrait.is_relative_to(pdir) or not portrait.is_file():
            raise HTTPException(status_code=404, detail=f"Portrait not found for '{presenter_id}'")
        return portrait

    def get_hero_path(self, presenter_id: str) -> Path:
        pdir = validate_presenter_id(presenter_id, self.root)
        if presenter_id == DEFAULT_PRESENTER_ID and not (pdir / "portrait.png").is_file():
            self.ensure_seeded()
        hero_jpg = (pdir / "hero_1280x720.jpg").resolve()
        if hero_jpg.is_relative_to(pdir) and hero_jpg.is_file():
            return hero_jpg
        return self.get_portrait_path(presenter_id)

    def get_voice_ref_path(self, presenter_id: str) -> Path:
        pdir = validate_presenter_id(presenter_id, self.root)
        if presenter_id == DEFAULT_PRESENTER_ID and not (pdir / "voice_ref_24k.wav").is_file():
            self.ensure_seeded()
        voice = (pdir / "voice_ref_24k.wav").resolve()
        if not voice.is_relative_to(pdir) or not voice.is_file():
            raise HTTPException(status_code=404, detail=f"Voice reference not found for '{presenter_id}'")
        return voice

    def enroll_guided_spokesperson(
        self,
        display_name: str,
        role: str = "Team Spokesperson",
        *,
        video_bytes: bytes | None = None,
        photo_bytes: bytes | None = None,
        audio_bytes: bytes | None = None,
        posture: str = "seated",
        eyewear_enabled: bool = False,
        pronunciation_overrides: dict[str, str] | None = None,
        consent_confirmed: bool = False,
        source_label: str = "vault_guided_recording",
        presenter_id: str | None = None,
        media_ext: str = ".webm",
        photo_ext: str = ".jpg",
        audio_ext: str = ".wav",
        start_sec: float = 0.0,
        duration_sec: float = 24.0,
    ) -> dict[str, Any]:
        """Enrolls and calibrates a marketer spokesperson using Shard 03 reference calibration."""
        from app.lipsync_engine import calibrate_spokesperson_reference

        if not consent_confirmed:
            raise ValueError("Explicit voice and likeness consent is required")
        clean_name = (display_name or "").strip()
        clean_role = (role or "Team Spokesperson").strip() or "Team Spokesperson"
        if not clean_name:
            raise ValueError("Display name is required")
        if not video_bytes and not (photo_bytes and audio_bytes):
            raise ValueError(
                "Provide either a recorded video (.webm/.mp4) or both a photo and an audio sample"
            )

        clean_posture = "standing" if str(posture or "").strip().lower() == "standing" else "seated"
        clean_overrides = _sanitize_pronunciation_overrides(pronunciation_overrides)
        pid = presenter_id.strip() if presenter_id else _slugify_presenter_id(clean_name)
        pdir = validate_presenter_id(pid, self.root)
        pdir.mkdir(parents=True, exist_ok=True)
        hero_jpg_out = pdir / "hero_1280x720.jpg"
        portrait_png_out = pdir / "portrait.png"
        voice_wav_out = pdir / "voice_ref_24k.wav"

        with tempfile.TemporaryDirectory(prefix="ams_guided_enroll_") as tmp:
            tmp_dir = Path(tmp)
            raw_vid_str = ""
            raw_photo_str: str | None = None
            raw_audio_str: str | None = None

            if video_bytes:
                vid_ext = media_ext if media_ext.startswith(".") else f".{media_ext}"
                raw_vid = tmp_dir / f"source{vid_ext}"
                raw_vid.write_bytes(video_bytes)
                raw_vid_str = str(raw_vid)
            if photo_bytes:
                p_ext = photo_ext if photo_ext.startswith(".") else f".{photo_ext}"
                raw_photo = tmp_dir / f"photo{p_ext}"
                raw_photo.write_bytes(photo_bytes)
                raw_photo_str = str(raw_photo)
            if audio_bytes:
                a_ext = audio_ext if audio_ext.startswith(".") else f".{audio_ext}"
                raw_audio = tmp_dir / f"audio{a_ext}"
                raw_audio.write_bytes(audio_bytes)
                raw_audio_str = str(raw_audio)

            cal = calibrate_spokesperson_reference(
                raw_vid_str,
                out_voice_ref_wav=str(voice_wav_out),
                out_hero_jpg=str(hero_jpg_out),
                start_sec=start_sec,
                duration_sec=duration_sec,
                photo_path=raw_photo_str,
                audio_path=raw_audio_str,
            )

        # Keep portrait.png synced with hero_1280x720.jpg for full Team Presenter Studio compatibility
        with Image.open(hero_jpg_out) as hero_im:
            hero_im.convert("RGB").save(portrait_png_out, format="PNG")

        profile = _hydrate_presenter_profile(
            {
                "presenter_id": pid,
                "name": clean_name,
                "display_name": clean_name,
                "role": clean_role,
                "posture": clean_posture,
                "eyewear_enabled": bool(eyewear_enabled),
                "pronunciation_overrides": clean_overrides,
                "consent_confirmed": True,
                "consent_recorded": True,
                "explainer_calibrated": True,
                "source_label": (source_label or "vault_guided_recording").strip(),
                "voice_duration_sec": cal["voice_duration_sec"],
                "voice_readiness": {
                    "active_rms_dbfs": cal["active_rms_dbfs"],
                    "peak_dbfs": cal["peak_dbfs"],
                    "clipping_detected": cal["clipping_detected"],
                    "ideal_20_28s": cal["ideal_20_28s"],
                    "readiness_tier": cal["readiness_tier"],
                    "selected_frame_ts": cal["selected_frame_ts"],
                    "hero_width": cal["hero_width"],
                    "hero_height": cal["hero_height"],
                },
                "is_default": False,
                "created_at": int(time.time()),
            },
            pid,
            pdir,
        )
        (pdir / "profile.json").write_text(json.dumps(profile, indent=2), encoding="utf-8")
        return profile

    def enroll_presenter(
        self,
        name: str,
        role: str,
        *,
        video_bytes: bytes | None = None,
        portrait_bytes: bytes | None = None,
        voice_bytes: bytes | None = None,
        consent_confirmed: bool = False,
        source_label: str = "webcam_recording",
        presenter_id: str | None = None,
        media_ext: str = ".webm",
        portrait_ext: str = ".png",
        voice_ext: str = ".wav",
        upgrade_studio_backdrop: bool = False,
    ) -> dict[str, Any]:
        """Enrolls a team presenter after verifying explicit consent and normalizing media."""
        if not consent_confirmed:
            raise ValueError("Explicit voice and likeness consent is required")
        clean_name = (name or "").strip()
        clean_role = (role or "Team Presenter").strip() or "Team Presenter"
        if not clean_name:
            raise ValueError("Presenter name is required")
        if not video_bytes and not (portrait_bytes and voice_bytes):
            raise ValueError("Provide either a recorded video file or both portrait and voice sample files")

        pid = presenter_id.strip() if presenter_id else _slugify_presenter_id(clean_name)
        pdir = validate_presenter_id(pid, self.root)
        pdir.mkdir(parents=True, exist_ok=True)
        portrait_out = pdir / "portrait.png"
        voice_out = pdir / "voice_ref_24k.wav"

        with tempfile.TemporaryDirectory(prefix="brand_enroll_") as tmp:
            tmp_dir = Path(tmp)
            if video_bytes:
                vid_ext = media_ext if media_ext.startswith(".") else f".{media_ext}"
                raw_vid = tmp_dir / f"source{vid_ext}"
                raw_vid.write_bytes(video_bytes)
                if portrait_bytes:
                    p_ext = portrait_ext if portrait_ext.startswith(".") else f".{portrait_ext}"
                    raw_img = tmp_dir / f"portrait{p_ext}"
                    raw_img.write_bytes(portrait_bytes)
                    _normalize_portrait_image(raw_img, portrait_out)
                else:
                    _extract_portrait_from_video(raw_vid, portrait_out)
                if voice_bytes:
                    v_ext = voice_ext if voice_ext.startswith(".") else f".{voice_ext}"
                    raw_aud = tmp_dir / f"voice{v_ext}"
                    raw_aud.write_bytes(voice_bytes)
                    voice_dur = _normalize_voice_to_24k_wav(raw_aud, voice_out, max_sec=25.0)
                else:
                    voice_dur = _normalize_voice_to_24k_wav(raw_vid, voice_out, max_sec=25.0)
            else:
                assert portrait_bytes is not None and voice_bytes is not None
                p_ext = portrait_ext if portrait_ext.startswith(".") else f".{portrait_ext}"
                v_ext = voice_ext if voice_ext.startswith(".") else f".{voice_ext}"
                raw_img = tmp_dir / f"portrait{p_ext}"
                raw_aud = tmp_dir / f"voice{v_ext}"
                raw_img.write_bytes(portrait_bytes)
                raw_aud.write_bytes(voice_bytes)
                _normalize_portrait_image(raw_img, portrait_out)
                voice_dur = _normalize_voice_to_24k_wav(raw_aud, voice_out, max_sec=25.0)

        backdrop_meta: dict[str, Any] = {"upgraded": False}
        if upgrade_studio_backdrop:
            raw_backup = pdir / "portrait_raw.png"
            if not raw_backup.is_file():
                shutil.copy2(portrait_out, raw_backup)
            backdrop_meta = upgrade_presenter_studio_backdrop(raw_backup, output_path=portrait_out)

        profile = _hydrate_presenter_profile(
            {
                "presenter_id": pid,
                "name": clean_name,
                "display_name": clean_name,
                "role": clean_role,
                "consent_confirmed": True,
                "consent_recorded": True,
                "source_label": (source_label or "webcam_recording").strip(),
                "voice_duration_sec": round(voice_dur, 3),
                "posture": "seated",
                "eyewear_enabled": False,
                "pronunciation_overrides": {},
                "explainer_calibrated": False,
                "studio_backdrop_upgraded": bool(backdrop_meta.get("upgraded")),
                "studio_backdrop_engine": backdrop_meta.get("engine", "original"),
                "is_default": False,
                "created_at": int(time.time()),
            },
            pid,
            pdir,
        )
        (pdir / "profile.json").write_text(json.dumps(profile, indent=2), encoding="utf-8")
        return profile

    def upgrade_backdrop(self, presenter_id: str, *, engine: str = "auto") -> dict[str, Any]:
        """Upgrades an enrolled presenter portrait to a dark-emerald broadcast studio via NB3 Binary Mask."""
        profile = self.get_presenter(presenter_id)
        pdir = validate_presenter_id(presenter_id, self.root)
        portrait_p = pdir / "portrait.png"
        raw_backup = pdir / "portrait_raw.png"
        if not raw_backup.is_file() and portrait_p.is_file():
            shutil.copy2(portrait_p, raw_backup)
        src_p = raw_backup if raw_backup.is_file() else portrait_p
        res = upgrade_presenter_studio_backdrop(src_p, output_path=portrait_p, engine=engine)
        profile["studio_backdrop_upgraded"] = bool(res.get("upgraded"))
        profile["studio_backdrop_engine"] = res.get("engine", "original")
        profile["portrait_url"] = f"/api/studio/presenters/{presenter_id}/portrait?v={int(time.time())}"
        (pdir / "profile.json").write_text(json.dumps(profile, indent=2), encoding="utf-8")
        return {"presenter": profile, "backdrop": res}


def upgrade_presenter_studio_backdrop(
    portrait_path: str | Path,
    *,
    output_path: str | Path | None = None,
    engine: str = "auto",
) -> dict[str, Any]:
    """Replaces casual presenter room backdrop with dark-emerald studio via NB3 Binary Mask (5.4x less drift)."""
    src_p = Path(portrait_path)
    dst_p = Path(output_path) if output_path else src_p
    if not src_p.is_file():
        return {"upgraded": False, "engine": "missing_source", "error": str(src_p)}

    with Image.open(src_p) as im:
        rgb = im.convert("RGB")
        w, h = rgb.size

    # Binary mask: 255 = editable room backdrop, 0 = locked centered presenter face/hair/shoulders/torso
    mask = Image.new("L", (w, h), 255)
    md = ImageDraw.Draw(mask)
    md.ellipse([int(w * 0.34), int(h * 0.05), int(w * 0.66), int(h * 0.56)], fill=0)
    md.polygon(
        [
            (int(w * 0.25), h),
            (int(w * 0.30), int(h * 0.55)),
            (int(w * 0.40), int(h * 0.48)),
            (int(w * 0.60), int(h * 0.48)),
            (int(w * 0.70), int(h * 0.55)),
            (int(w * 0.75), h),
        ],
        fill=0,
    )

    eng_norm = (engine or "auto").strip().lower()
    has_creds = bool(
        get_gcp_project()
        or (os.environ.get("GOOGLE_GENAI_USE_VERTEXAI") or "").strip().lower() in {"1", "true", "yes"}
    )
    use_nb3 = eng_norm in {"nb3", "nano_banana_3", "binary_mask"} or (
        eng_norm == "auto" and has_creds and not os.environ.get("PYTEST_CURRENT_TEST")
    )
    if use_nb3:
        try:
            from app.genai_media_engines import inpaint_nb3_masked_image

            with tempfile.NamedTemporaryFile(prefix="ps_mask_", suffix=".png", delete=False) as mf:
                mask_file = Path(mf.name)
            try:
                mask.save(mask_file, format="PNG")
                prompt = (
                    "Replace ONLY the background behind the presenter with a sleek modern dark-emerald (#0B231C) "
                    "enterprise broadcast studio featuring subtle out-of-focus architectural lime green (#94C84C) "
                    "LED light strips, soft acoustic glass depth panels, and gentle studio bokeh. "
                    "Keep the presenter's face, eyes, expression, hair, skin tone, and clothing 100% identical."
                )
                res = inpaint_nb3_masked_image(src_p, mask_file, prompt, output_path=str(dst_p))
                if res.get("ok") and dst_p.is_file():
                    return {
                        "upgraded": True,
                        "engine": "nano_banana_3_binary_mask",
                        "model_used": res.get("model_used"),
                        "path": str(dst_p),
                        "latency_sec": res.get("latency_sec"),
                    }
            finally:
                mask_file.unlink(missing_ok=True)
        except Exception:
            pass

    # Deterministic offline studio grade fallback preserving locked subject pixels cleanly
    studio_bg = Image.new("RGB", (w, h), (11, 35, 28))
    s_draw = ImageDraw.Draw(studio_bg)
    s_draw.rectangle([0, int(h * 0.22), w, int(h * 0.235)], fill=(70, 130, 82))
    s_draw.rectangle([int(w * 0.08), 0, int(w * 0.10), h], fill=(18, 56, 44))
    s_draw.rectangle([int(w * 0.90), 0, int(w * 0.92), h], fill=(18, 56, 44))
    studio_bg = studio_bg.filter(ImageFilter.GaussianBlur(radius=14))
    soft_mask = mask.filter(ImageFilter.GaussianBlur(radius=18))
    composited = Image.composite(studio_bg, rgb, soft_mask)
    composited.save(dst_p, format="PNG")
    return {
        "upgraded": True,
        "engine": "deterministic_studio_grade",
        "path": str(dst_p),
    }


def escape_textproto_bytes(raw: bytes) -> str:
    return "".join(
        f"\\{b:03o}" if (b < 32 or b > 126 or b in (34, 92)) else chr(b)
        for b in raw
    )


def unescape_textproto_bytes(escaped: str) -> bytes:
    out = bytearray()
    i = 0
    n = len(escaped)
    while i < n:
        ch = escaped[i]
        if ch != "\\":
            out.append(ord(ch))
            i += 1
            continue
        i += 1
        if i >= n:
            break
        nxt = escaped[i]
        if nxt in "01234567":
            oct_digits = nxt
            i += 1
            for _ in range(2):
                if i < n and escaped[i] in "01234567":
                    oct_digits += escaped[i]
                    i += 1
                else:
                    break
            out.append(int(oct_digits, 8) & 0xFF)
        else:
            simple = {
                "n": 10,
                "r": 13,
                "t": 9,
                "\\": 92,
                '"': 34,
                "'": 39,
                "a": 7,
                "b": 8,
                "f": 12,
                "v": 11,
            }
            out.append(simple.get(nxt, ord(nxt)))
            i += 1
    return bytes(out)


def build_rpc_tts_request_textproto(
    text: str,
    ref_wav_bytes: bytes,
    *,
    style: str = "",
    model_id: str = RPC_TTS_MODEL,
) -> str:
    """Builds exact textproto GenerateContent request with ReplicatedVoiceConfig for RPC Voice Clone."""
    clean_text = (text or "").strip()
    escaped_text = clean_text.replace("\\", "\\\\").replace('"', '\\"')
    sample_escaped = escape_textproto_bytes(ref_wav_bytes)
    style_block = ""
    if (style or "").strip():
        escaped_style = style.strip().replace("\\", "\\\\").replace('"', '\\"')
        style_block = f'\n      speech_metadata {{ style: "{escaped_style}" }}'

    return (
        f'model: "{model_id}"\n'
        f"contents {{\n"
        f'  role: "user"\n'
        f"  parts {{\n"
        f'    text: "{escaped_text}"{style_block}\n'
        f"  }}\n"
        f"}}\n"
        f"generation_config {{\n"
        f"  response_modalities: AUDIO\n"
        f"  speech_config {{\n"
        f"    voice_config {{\n"
        f"      replicated_voice_config {{\n"
        f'        mime_type: "audio/wav"\n'
        f'        voice_sample_audio: "{sample_escaped}"\n'
        f"      }}\n"
        f"    }}\n"
        f"  }}\n"
        f"}}\n"
    )


def decode_rpc_tts_response_to_wav(resp_text: str, out_wav: str | Path) -> float:
    """Extracts octal-escaped inline PCM chunks from RPC textproto response and writes 24kHz mono WAV."""
    chunks = re.findall(r'data:\s*"((?:[^"\\]|\\.)*)"', resp_text or "")
    if not chunks:
        raise RuntimeError(f"No audio data chunks found in RPC response (len={len(resp_text or '')})")
    pcm_bytes = b"".join(unescape_textproto_bytes(c) for c in chunks)
    if pcm_bytes[:4] == b"RIFF":
        out_p = Path(out_wav)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_bytes(pcm_bytes)
        return round(_ffprobe_duration(out_p), 3)
    return _wrap_pcm16_as_wav(pcm_bytes, Path(out_wav), sample_rate=24000, channels=1)


def _write_audio_bytes_as_24k_wav(audio_bytes: bytes, out_wav: Path) -> float:
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    if audio_bytes[:4] == b"RIFF":
        with tempfile.TemporaryDirectory(prefix="brand_wav_norm_") as tmp:
            raw_p = Path(tmp) / "raw.wav"
            raw_p.write_bytes(audio_bytes)
            subprocess.check_call(
                [
                    "ffmpeg",
                    "-y",
                    "-v",
                    "error",
                    "-i",
                    str(raw_p),
                    "-ac",
                    "1",
                    "-ar",
                    "24000",
                    "-c:a",
                    "pcm_s16le",
                    str(out_wav),
                ]
            )
        return round(_ffprobe_duration(out_wav), 3)
    return _wrap_pcm16_as_wav(audio_bytes, out_wav, sample_rate=24000, channels=1)


def _synthesize_deterministic_speech_wav(text: str, out_wav: Path) -> float:
    """Generates clean speech-paced deterministic tone bursts offline for unit tests / fast preview."""
    words = [w for w in re.split(r"\s+", (text or "").strip()) if w]
    speech_dur = max(2.2, min(14.0, len(words) / 2.2))
    sr = 24000
    total_samples = int(round(speech_dur * sr))
    samples: list[int] = []
    syll_hz = 3.2
    for i in range(total_samples):
        t = i / sr
        env = 0.5 * (1.0 - math.cos(2.0 * math.pi * syll_hz * t))
        # Modulate pause gaps around ~3s intervals
        gap = 0.15 if (int(t * 10) % 25 in (23, 24)) else 1.0
        val = int(round(3600.0 * env * gap * (0.65 * math.sin(2 * math.pi * 210 * t) + 0.35 * math.sin(2 * math.pi * 420 * t))))
        samples.append(max(-32767, min(32767, val)))
    pcm = struct.pack(f"<{len(samples)}h", *samples)
    return _wrap_pcm16_as_wav(pcm, out_wav, sample_rate=sr, channels=1)


def clone_presenter_voice(
    text: str,
    ref_wav_path: str | Path,
    *,
    output_wav_path: str | Path,
    voice_engine: str = "auto",
    style: str = "",
    prebuilt_voice: str = "Aoede",
    client: Any = None,
) -> dict[str, Any]:
    """Synthesizes cloned speech via Vertex ReplicatedVoiceConfig, Gemini 3.8 RPC Voice Clone, or Prebuilt TTS."""
    clean_text = (text or "").strip()
    if not clean_text:
        raise ValueError("Spoken script text is required")

    ref_path = Path(ref_wav_path)
    out_wav = Path(output_wav_path)
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    mode = (voice_engine or "auto").strip().lower()
    errors: list[dict[str, str]] = []

    if mode == "deterministic":
        dur = _synthesize_deterministic_speech_wav(clean_text, out_wav)
        return {
            "ok": True,
            "wav_path": str(out_wav),
            "voice_engine_used": "deterministic",
            "model_used": "deterministic_offline",
            "duration_sec": dur,
            "errors": errors,
        }

    if mode in {"auto", "vertex_replicated"}:
        try:
            ref_bytes = ref_path.read_bytes()
            active_client = client or create_genai_client()
            tts_model = get_tts_model()
            part_kwargs: dict[str, Any] = {"text": clean_text}
            if (style or "").strip():
                part_kwargs["speech_metadata"] = types.SpeechMetadata(style=style.strip())
            speech_cfg = types.SpeechConfig(
                voice_config=types.VoiceConfig(
                    replicated_voice_config=types.ReplicatedVoiceConfig(
                        mime_type="audio/wav",
                        voice_sample_audio=ref_bytes,
                    )
                )
            )
            cfg = build_generate_content_config(
                tts_model,
                response_modalities=["AUDIO"],
                speech_config=speech_cfg,
            )
            resp = with_genai_retry(
                lambda: active_client.models.generate_content(
                    model=tts_model,
                    contents=[types.Content(role="user", parts=[types.Part(**part_kwargs)])],
                    config=cfg,
                )
            )
            audio_bytes = _extract_image_bytes_from_response(resp)
            if not audio_bytes:
                raise RuntimeError("Vertex ReplicatedVoiceConfig returned no inline audio bytes")
            dur = _write_audio_bytes_as_24k_wav(audio_bytes, out_wav)
            return {
                "ok": True,
                "wav_path": str(out_wav),
                "voice_engine_used": "vertex_replicated",
                "model_used": tts_model,
                "duration_sec": dur,
                "errors": errors,
            }
        except Exception as exc:
            errors.append({"lane": "vertex_replicated", "error": str(exc)})
            if mode == "vertex_replicated":
                raise RuntimeError(f"vertex_replicated failed: {exc}") from exc

    if mode in {"auto", "rpc_replicated"}:
        rpc_cli_bin = _resolve_rpc_cli_bin()
        if not rpc_cli_bin:
            err_msg = "RPC CLI not configured on host (set AMS_RPC_CLI_BIN)"
            errors.append({"lane": "rpc_replicated", "error": err_msg})
            if mode == "rpc_replicated":
                raise RuntimeError(f"rpc_replicated unavailable: {err_msg}")
        else:
            try:
                ref_bytes = ref_path.read_bytes()
                req_txt = build_rpc_tts_request_textproto(
                    clean_text,
                    ref_bytes,
                    style=style,
                    model_id=RPC_TTS_MODEL,
                )
                with tempfile.TemporaryDirectory(prefix="brand_rpc_tts_") as tmp:
                    req_file = Path(tmp) / "req.textpb"
                    resp_file = Path(tmp) / "resp.textpb"
                    req_file.write_text(req_txt, encoding="utf-8")
                    proc = subprocess.run(
                        [
                            rpc_cli_bin,
                            "call",
                            "--proto2",
                            RPC_GATEWAY_TARGET,
                            RPC_GENERATE_METHOD,
                            f"--infile={req_file}",
                            f"--outfile={resp_file}",
                        ],
                        capture_output=True,
                        text=True,
                        timeout=120,
                    )
                    if proc.returncode != 0 or not resp_file.is_file():
                        raise RuntimeError(
                            f"rpc_cli rc={proc.returncode}: {(proc.stderr or proc.stdout or '').strip()[-260:]}"
                        )
                    resp_txt = resp_file.read_text(encoding="utf-8", errors="ignore")
                dur = decode_rpc_tts_response_to_wav(resp_txt, out_wav)
                return {
                    "ok": True,
                    "wav_path": str(out_wav),
                    "voice_engine_used": "rpc_replicated",
                    "model_used": RPC_TTS_MODEL,
                    "duration_sec": dur,
                    "errors": errors,
                }
            except Exception as exc:
                errors.append({"lane": "rpc_replicated", "error": str(exc)})
                if mode == "rpc_replicated":
                    raise RuntimeError(f"rpc_replicated failed: {exc}") from exc

    if mode in {"auto", "prebuilt"}:
        try:
            tts_res = synthesize_native_tts(
                clean_text,
                voice_name=prebuilt_voice,
                style=style or "clear, warm, confident marketing presenter",
                output_path=str(out_wav),
                client=client,
            )
            if not tts_res.get("ok"):
                raise RuntimeError(str(tts_res.get("error") or "Prebuilt TTS failed"))
            dur = _ffprobe_duration(out_wav)
            return {
                "ok": True,
                "wav_path": str(out_wav),
                "voice_engine_used": "prebuilt",
                "model_used": str(tts_res.get("model_used") or get_tts_model()),
                "duration_sec": round(dur, 3),
                "errors": errors,
            }
        except Exception as exc:
            errors.append({"lane": "prebuilt", "error": str(exc)})
            if mode == "prebuilt":
                raise RuntimeError(f"prebuilt failed: {exc}") from exc

    raise RuntimeError(f"All voice cloning lanes failed: {errors}")


def _run_two_pass_loudnorm(src_wav: Path, dst_wav: Path) -> dict[str, Any]:
    """Runs two-pass linear EBU R128 loudnorm (-16 LUFS / -1.5 dBTP / LRA 11) @ 48kHz stereo."""
    p1 = subprocess.run(
        [
            "ffmpeg",
            "-v",
            "info",
            "-i",
            str(src_wav),
            "-af",
            "loudnorm=I=-16:TP=-1.5:LRA=11:print_format=json",
            "-f",
            "null",
            "-",
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    match = re.search(r'\{\s*"input_i".*?\}', p1.stderr, re.DOTALL)
    if not match:
        raise RuntimeError(f"Failed to parse loudnorm stats: {p1.stderr[-400:]}")
    stats = json.loads(match.group(0))
    af_pass2 = (
        f"loudnorm=I=-16:TP=-1.5:LRA=11:linear=true"
        f":measured_I={stats['input_i']}"
        f":measured_LRA={stats['input_lra']}"
        f":measured_TP={stats['input_tp']}"
        f":measured_thresh={stats['input_thresh']}"
        f":offset={stats['target_offset']}"
    )

    dst_wav.parent.mkdir(parents=True, exist_ok=True)
    subprocess.check_call(
        [
            "ffmpeg",
            "-y",
            "-v",
            "error",
            "-i",
            str(src_wav),
            "-af",
            af_pass2,
            "-ar",
            "48000",
            "-ac",
            "2",
            "-c:a",
            "pcm_s16le",
            str(dst_wav),
        ]
    )

    p2 = subprocess.run(
        [
            "ffmpeg",
            "-v",
            "info",
            "-i",
            str(dst_wav),
            "-af",
            "loudnorm=I=-16:TP=-1.5:LRA=11:print_format=json",
            "-f",
            "null",
            "-",
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    m2 = re.search(r'\{\s*"input_i".*?\}', p2.stderr, re.DOTALL)
    return json.loads(m2.group(0)) if m2 else stats


def master_presenter_audio(
    raw_wav_path: str | Path,
    out_audio_path: str | Path,
    *,
    out_wav_path: str | Path | None = None,
    voice_only_wav_path: str | Path | None = None,
    music_bed: str = "auto",
    layout: str = "marketing_commercial",
    music_bed_path: str | Path | None = None,
) -> dict[str, Any]:
    """
    Masters raw presenter speech at pure 1.0x:
    - 35ms fade-in, 60ms fade-out, 0.40s leading silence + trailing CTA pause (2.40s commercial, 0.85s meet)
    - Continuous subtle -54 dBFS warm pink room-tone bed
    - Saves normalized voice-only WAV (for clean lip-sync conditioning) before optional Lyria 3 sidechain ducking
    - Mixes upbeat commercial music bed when selected (-10.5 dB intro/CTA swell, voice-triggered ducking)
    - Two-pass linear EBU R128 loudnorm (-16 LUFS / -1.5 dBTP / LRA 11) @ 48kHz stereo
    """
    src = Path(raw_wav_path)
    dst_main = Path(out_audio_path)
    dst_main.parent.mkdir(parents=True, exist_ok=True)
    layout_norm = (layout or "marketing_commercial").strip().lower()
    music_req = (music_bed or "auto").strip().lower()
    bed_candidate = Path(music_bed_path) if music_bed_path else DEFAULT_LYRIA_MUSIC_BED

    if music_req == "auto":
        music_bed_used = (
            "lyria_upbeat"
            if (layout_norm == "marketing_commercial" and bed_candidate.is_file())
            else "none"
        )
    elif music_req in {"lyria_upbeat", "lyria", "upbeat", "music"}:
        if not bed_candidate.is_file():
            raise FileNotFoundError(f"Lyria 3 music bed file not found: {bed_candidate}")
        music_bed_used = "lyria_upbeat"
    elif music_req in {"none", "off", "false", "0"}:
        music_bed_used = "none"
    else:
        raise ValueError(f"Unsupported music_bed '{music_bed}'; use 'auto', 'lyria_upbeat', or 'none'")

    raw_dur = max(0.2, _ffprobe_duration(src))
    fade_out_st = max(0.0, raw_dur - 0.060)
    lead_pad_s = 0.40
    voice_trail_s = 0.85
    voice_only_dur = raw_dur + lead_pad_s + voice_trail_s
    extra_cta_pad_s = 1.65 if layout_norm == "marketing_commercial" else 0.0
    padded_dur = voice_only_dur + extra_cta_pad_s

    with tempfile.TemporaryDirectory(prefix="brand_master_aud_") as tmp:
        tmp_dir = Path(tmp)
        padded_wav = tmp_dir / "padded_bed.wav"
        fc_voice = (
            f"[0:a]atempo=1.0,"
            f"afade=t=in:st=0:d=0.035,"
            f"afade=t=out:st={fade_out_st:.3f}:d=0.060,"
            f"adelay=400|400,apad=pad_dur={voice_trail_s:.2f},"
            f"aresample=48000,aformat=channel_layouts=stereo[sp];"
            f"anoisesrc=c=pink:r=48000:d={voice_only_dur + 0.2:.3f},"
            f"bandpass=f=450:w=2.0,volume=-54dB,"
            f"aformat=channel_layouts=stereo[bed];"
            f"[sp][bed]amix=inputs=2:duration=first:normalize=0[outa]"
        )
        subprocess.check_call(
            [
                "ffmpeg",
                "-y",
                "-v",
                "error",
                "-i",
                str(src),
                "-filter_complex",
                fc_voice,
                "-map",
                "[outa]",
                "-ar",
                "48000",
                "-ac",
                "2",
                "-c:a",
                "pcm_s16le",
                str(padded_wav),
            ]
        )

        # Normalize clean isolated speech + -54 dBFS room tone first (lip-sync safe, zero music bleed)
        voice_norm_wav = tmp_dir / "voice_only_norm.wav"
        voice_stats = _run_two_pass_loudnorm(padded_wav, voice_norm_wav)
        if voice_only_wav_path:
            vo_dst = Path(voice_only_wav_path)
            vo_dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(voice_norm_wav, vo_dst)

        norm_wav = Path(out_wav_path) if out_wav_path else (tmp_dir / "norm.wav")
        norm_wav.parent.mkdir(parents=True, exist_ok=True)

        if music_bed_used == "lyria_upbeat":
            mixed_wav = tmp_dir / "voice_plus_music.wav"
            fade_out_music_st = max(0.0, padded_dur - 0.75)
            pad_tail_filter = f",apad=pad_dur={extra_cta_pad_s:.2f}" if extra_cta_pad_s > 0 else ""
            # Gentle sidechain ducking keeps intro 0.40s & closing CTA swell lively while voice cuts through cleanly
            fc_mix = (
                f"[0:a]aresample=48000,aformat=channel_layouts=stereo{pad_tail_filter},"
                f"atrim=duration={padded_dur:.4f},asetpts=PTS-STARTPTS,asplit=2[sp_mix][sp_sc];"
                f"[1:a]atrim=duration={padded_dur:.4f},asetpts=PTS-STARTPTS,"
                f"aresample=48000,aformat=channel_layouts=stereo,"
                f"volume=-10.5dB,afade=t=in:st=0:d=0.35,afade=t=out:st={fade_out_music_st:.4f}:d=0.75[mus_raw];"
                f"[mus_raw][sp_sc]sidechaincompress=threshold=0.015:ratio=6:attack=20:release=320:knee=6[mus_ducked];"
                f"[sp_mix][mus_ducked]amix=inputs=2:duration=first:normalize=0[outa]"
            )
            subprocess.check_call(
                [
                    "ffmpeg",
                    "-y",
                    "-v",
                    "error",
                    "-i",
                    str(voice_norm_wav),
                    "-stream_loop",
                    "-1",
                    "-i",
                    str(bed_candidate),
                    "-filter_complex",
                    fc_mix,
                    "-map",
                    "[outa]",
                    "-ar",
                    "48000",
                    "-ac",
                    "2",
                    "-c:a",
                    "pcm_s16le",
                    str(mixed_wav),
                ]
            )
            out_stats = _run_two_pass_loudnorm(mixed_wav, norm_wav)
        elif extra_cta_pad_s > 0:
            cta_padded_wav = tmp_dir / "cta_voice_only.wav"
            fc_pad = (
                f"[0:a]apad=pad_dur={extra_cta_pad_s:.2f},atrim=duration={padded_dur:.4f},"
                f"aresample=48000,aformat=channel_layouts=stereo[sp];"
                f"anoisesrc=c=pink:r=48000:d={padded_dur + 0.2:.3f},"
                f"bandpass=f=450:w=2.0,volume=-54dB,aformat=channel_layouts=stereo[bed];"
                f"[sp][bed]amix=inputs=2:duration=first:normalize=0[outa]"
            )
            subprocess.check_call(
                [
                    "ffmpeg",
                    "-y",
                    "-v",
                    "error",
                    "-i",
                    str(voice_norm_wav),
                    "-filter_complex",
                    fc_pad,
                    "-map",
                    "[outa]",
                    "-ar",
                    "48000",
                    "-ac",
                    "2",
                    "-c:a",
                    "pcm_s16le",
                    str(cta_padded_wav),
                ]
            )
            out_stats = _run_two_pass_loudnorm(cta_padded_wav, norm_wav)
        else:
            shutil.copy2(voice_norm_wav, norm_wav)
            out_stats = voice_stats

        if dst_main.suffix.lower() == ".wav":
            if dst_main.resolve() != norm_wav.resolve():
                shutil.copy2(norm_wav, dst_main)
        else:
            subprocess.check_call(
                [
                    "ffmpeg",
                    "-y",
                    "-v",
                    "error",
                    "-i",
                    str(norm_wav),
                    "-c:a",
                    "aac",
                    "-b:a",
                    "192k",
                    str(dst_main),
                ]
            )

    return {
        "master_path": str(dst_main),
        "master_wav_path": str(out_wav_path or dst_main),
        "voice_only_wav_path": str(voice_only_wav_path or out_wav_path or dst_main),
        "music_bed_used": music_bed_used,
        "duration_sec": round(_ffprobe_duration(dst_main), 3),
        "integrated_lufs": float(out_stats.get("input_i", -16.0)),
        "true_peak_dbtp": float(out_stats.get("input_tp", -1.5)),
        "lra": float(out_stats.get("input_lra", 0.0)),
    }


def normalize_audio_for_lipsync(
    src_wav: str | Path,
    dst_wav: str | Path,
    *,
    target_rms_db: float = -20.5,
    peak_cap_db: float = -3.5,
    gate_thresh_db: float = -40.0,
    min_gate_ms: int = 160,
) -> dict[str, Any]:
    """
    Creates an input-only -20.5 dBFS RMS / <= -3.5 dBTP silence-gated 24kHz mono PCM16 WAV
    copy for lip-sync conditioning while preserving exact sample count.
    """
    src_p = Path(src_wav)
    dst_p = Path(dst_wav)
    dst_p.parent.mkdir(parents=True, exist_ok=True)

    with wave.open(str(src_p), "rb") as wf:
        ch = wf.getnchannels()
        sw = wf.getsampwidth()
        sr = wf.getframerate()
        nframes = wf.getnframes()
        raw = wf.readframes(nframes)

    if ch != 1 or sw != 2 or sr != 24000:
        with tempfile.TemporaryDirectory(prefix="brand_24k_") as tmp:
            mono_p = Path(tmp) / "mono24k.wav"
            subprocess.check_call(
                [
                    "ffmpeg",
                    "-y",
                    "-v",
                    "error",
                    "-i",
                    str(src_p),
                    "-ac",
                    "1",
                    "-ar",
                    "24000",
                    "-c:a",
                    "pcm_s16le",
                    str(mono_p),
                ]
            )
            with wave.open(str(mono_p), "rb") as wf2:
                sr = wf2.getframerate()
                nframes = wf2.getnframes()
                raw = wf2.readframes(nframes)

    if nframes == 0:
        _wrap_pcm16_as_wav(b"", dst_p)
        return {"sample_count": 0, "rms_db": -120.0, "peak_db": -120.0}

    samples = list(struct.unpack(f"<{nframes}h", raw))
    win = max(1, int(round(sr * 0.010)))  # 10ms frames
    n_wins = (nframes + win - 1) // win
    win_db: list[float] = []
    for wi in range(n_wins):
        seg = samples[wi * win : min(nframes, (wi + 1) * win)]
        rms = math.sqrt(sum(s * s for s in seg) / max(len(seg), 1)) / 32768.0
        win_db.append(20.0 * math.log10(max(rms, 1e-7)))

    # Mark contiguous quiet spans < gate_thresh_db lasting >= min_gate_ms
    min_quiet_wins = max(1, int(math.ceil(min_gate_ms / 10.0)))
    quiet_mask = [False] * n_wins
    run_start: int | None = None
    for wi, db in enumerate(win_db):
        if db < gate_thresh_db:
            if run_start is None:
                run_start = wi
        else:
            if run_start is not None and (wi - run_start) >= min_quiet_wins:
                for k in range(run_start, wi):
                    quiet_mask[k] = True
            run_start = None
    if run_start is not None and (n_wins - run_start) >= min_quiet_wins:
        for k in range(run_start, n_wins):
            quiet_mask[k] = True

    gated = list(samples)
    for wi, is_q in enumerate(quiet_mask):
        if is_q:
            s0 = wi * win
            s1 = min(nframes, (wi + 1) * win)
            for idx in range(s0, s1):
                gated[idx] = 0

    active_sq = [gated[i] * gated[i] for i in range(nframes) if gated[i] != 0]
    if active_sq:
        active_rms = math.sqrt(sum(active_sq) / len(active_sq)) / 32768.0
        active_rms_db = 20.0 * math.log10(max(active_rms, 1e-7))
        gain = 10.0 ** ((target_rms_db - active_rms_db) / 20.0)
        peak_val = max(abs(x) for x in gated) / 32768.0
        peak_cap = 10.0 ** (peak_cap_db / 20.0)
        if peak_val * gain > peak_cap and peak_val > 0:
            gain = peak_cap / peak_val
        scaled = [max(-32767, min(32767, int(round(x * gain)))) for x in gated]
    else:
        scaled = gated

    out_pcm = struct.pack(f"<{len(scaled)}h", *scaled)
    _wrap_pcm16_as_wav(out_pcm, dst_p, sample_rate=sr, channels=1)

    final_rms = math.sqrt(sum(x * x for x in scaled) / max(len(scaled), 1)) / 32768.0
    final_peak = max((abs(x) for x in scaled), default=0) / 32768.0
    return {
        "sample_count": len(scaled),
        "rms_db": round(20.0 * math.log10(max(final_rms, 1e-7)), 2),
        "peak_db": round(20.0 * math.log10(max(final_peak, 1e-7)), 2),
    }


def _analyze_wav_timing(wav_path: Path) -> tuple[float, float, float]:
    """Returns (duration_sec, lead_silence_sec, last_word_end_sec) from 24kHz mono WAV."""
    with wave.open(str(wav_path), "rb") as wf:
        sr = wf.getframerate()
        nf = wf.getnframes()
        raw = wf.readframes(nf)
    dur = nf / float(sr) if sr else 0.0
    if nf == 0:
        return 0.0, 0.0, 0.0
    samples = struct.unpack(f"<{nf}h", raw)
    step = max(1, int(sr * 0.020))  # 20ms bins
    active_bins: list[int] = []
    for bi in range((nf + step - 1) // step):
        seg = samples[bi * step : min(nf, (bi + 1) * step)]
        rms = math.sqrt(sum(s * s for s in seg) / max(len(seg), 1)) / 32768.0
        db = 20.0 * math.log10(max(rms, 1e-7))
        if db > -38.0:
            active_bins.append(bi)
    if not active_bins:
        return round(dur, 3), round(dur, 3), 0.0
    lead_s = active_bins[0] * 0.020
    last_s = min(dur, (active_bins[-1] + 1) * 0.020)
    return round(dur, 3), round(lead_s, 3), round(last_s, 3)


def prepare_lipsync_beats(
    master_wav_path: str | Path,
    work_dir: str | Path,
    *,
    max_beat_sec: float = 12.8,
    closing_beat_max_sec: float = 9.5,
    min_lead_silence_ms: int = 280,
) -> list[dict[str, Any]]:
    """
    Splits mastered WAV on natural silence valleys into <= 12.8s beats (closing beat <= 9.5s),
    ensures >= 280ms lead silence per beat, and creates input-only -20.5 dBFS gated WAVs.
    """
    wdir = Path(work_dir)
    wdir.mkdir(parents=True, exist_ok=True)
    mono_master = wdir / "master_24k_mono.wav"
    subprocess.check_call(
        [
            "ffmpeg",
            "-y",
            "-v",
            "error",
            "-i",
            str(master_wav_path),
            "-ac",
            "1",
            "-ar",
            "24000",
            "-c:a",
            "pcm_s16le",
            str(mono_master),
        ]
    )

    with wave.open(str(mono_master), "rb") as wf:
        sr = wf.getframerate()
        nframes = wf.getnframes()
        raw = wf.readframes(nframes)
    total_dur = nframes / float(sr)
    samples = struct.unpack(f"<{nframes}h", raw)

    # Compute 20ms RMS bins to locate silence valleys
    bin_s = 0.020
    step = int(round(sr * bin_s))
    n_bins = max(1, (nframes + step - 1) // step)
    bin_db: list[float] = []
    for bi in range(n_bins):
        seg = samples[bi * step : min(nframes, (bi + 1) * step)]
        rms = math.sqrt(sum(s * s for s in seg) / max(len(seg), 1)) / 32768.0
        bin_db.append(20.0 * math.log10(max(rms, 1e-7)))

    # Identify silence valleys: prefer >= 0.28s breaks, fall back to >= 0.14s inter-clause breaks
    lead_req_s = min_lead_silence_ms / 1000.0
    long_valleys: list[float] = []
    short_valleys: list[float] = []
    q_start: int | None = None
    for bi, db in enumerate(bin_db):
        if db < -38.0:
            if q_start is None:
                q_start = bi
        else:
            if q_start is not None:
                q_len_s = (bi - q_start) * bin_s
                if q_len_s >= max(0.28, lead_req_s):
                    cut_s = max(q_start * bin_s + 0.04, bi * bin_s - lead_req_s)
                    long_valleys.append(round(cut_s, 3))
                elif q_len_s >= 0.14:
                    cut_s = q_start * bin_s + min(0.08, q_len_s * 0.5)
                    short_valleys.append(round(cut_s, 3))
            q_start = None

    # Greedily partition timeline [0, total_dur] honoring max_beat_sec and closing_beat_max_sec
    cuts: list[float] = [0.0]
    cur = 0.0
    while (total_dur - cur) > closing_beat_max_sec:
        max_next = cur + max_beat_sec
        # Keep tail short enough or leave room for next split
        if total_dur - cur <= max_beat_sec + closing_beat_max_sec:
            target_cut = total_dur - min(closing_beat_max_sec - 0.3, (total_dur - cur) * 0.45)
        else:
            target_cut = cur + max_beat_sec - 0.5
        cands_long = [v for v in long_valleys if (cur + 2.5) <= v <= max_next]
        cands_short = [v for v in short_valleys if (cur + 2.5) <= v <= max_next]
        if cands_long:
            best = min(cands_long, key=lambda v: abs(v - target_cut))
        elif cands_short:
            best = min(cands_short, key=lambda v: abs(v - target_cut))
        else:
            # Find quietest bin in [cur + 3.0, min(max_next, total_dur - 2.0)]
            lo_b = min(n_bins - 1, max(0, int((cur + 3.0) / bin_s)))
            hi_b = min(n_bins - 1, max(lo_b + 1, int(min(max_next, total_dur - 2.0) / bin_s)))
            quietest_b = min(range(lo_b, hi_b), key=lambda b: bin_db[b])
            best = round(quietest_b * bin_s, 3)
        if best <= cur + 1.0:
            best = round(min(cur + max_beat_sec - 0.5, total_dur - 2.0), 3)
        cuts.append(best)
        cur = best
    cuts.append(round(total_dur, 3))

    beats: list[dict[str, Any]] = []
    for idx in range(len(cuts) - 1):
        bid = f"b{idx + 1:02d}"
        t0 = cuts[idx]
        t1 = cuts[idx + 1]
        s0 = max(0, int(round(t0 * sr)))
        s1 = min(nframes, int(round(t1 * sr)))
        beat_slice = samples[s0:s1]
        beat_wav = wdir / f"{bid}.wav"
        beat_norm_wav = wdir / f"{bid}_norm205.wav"

        # Guarantee >= min_lead_silence_ms on the beat WAV sent to Omni 1.2 Flash
        slot_dur = (s1 - s0) / float(sr)
        raw_tmp = wdir / f"{bid}_raw_slice.wav"
        _wrap_pcm16_as_wav(struct.pack(f"<{len(beat_slice)}h", *beat_slice), raw_tmp, sample_rate=sr, channels=1)
        _, raw_lead_s, _ = _analyze_wav_timing(raw_tmp)

        pad_pre_s = 0.0
        if raw_lead_s < lead_req_s:
            pad_pre_s = round(lead_req_s - raw_lead_s + 0.02, 3)
            pad_samples = int(round(pad_pre_s * sr))
            padded_slice = ([0] * pad_samples) + list(beat_slice)
            _wrap_pcm16_as_wav(struct.pack(f"<{len(padded_slice)}h", *padded_slice), beat_wav, sample_rate=sr, channels=1)
            raw_tmp.unlink(missing_ok=True)
        else:
            raw_tmp.replace(beat_wav)

        norm_stats = normalize_audio_for_lipsync(beat_wav, beat_norm_wav)
        beat_dur, lead_s, last_word_s = _analyze_wav_timing(beat_wav)
        beats.append(
            {
                "id": bid,
                "index": idx,
                "start_sec": t0,
                "end_sec": t1,
                "slot_dur_sec": round(slot_dur, 3),
                "pad_pre_sec": pad_pre_s,
                "beat_dur_sec": beat_dur,
                "lead_silence_sec": lead_s,
                "last_word_end_sec": last_word_s,
                "is_closing_beat": (idx == len(cuts) - 2),
                "wav_path": str(beat_wav),
                "norm_wav_path": str(beat_norm_wav),
                "norm_stats": norm_stats,
            }
        )
    return beats


def build_lipsync_beat_prompt(
    *,
    lead_silence_sec: float,
    last_word_end_sec: float,
    duration_sec: float,
    is_closing_beat: bool,
    presenter_role: str = "CloudHost presenter",
) -> str:
    """Builds dynamic Omni 1.2 Flash prompt with exact onset timing & sealed closing-silence rule."""
    lead_str = f"{max(0.15, lead_silence_sec):.2f}s"
    prompt = (
        f"A continuous, unbroken webcam presenter shot of this {presenter_role} speaking directly into the camera "
        f"with calm, engaging eye contact and natural physical presence. During the opening {lead_str} of silence, "
        f"keep lips gently closed in a relaxed neutral expression and keep both hands completely lowered out of frame. "
        f"Once speech begins after {lead_str}, synchronize lip articulation precisely to the exact spoken words in the "
        f"frozen audio, nodding subtly to speech cadence, blinking naturally, and keeping subtle torso posture steady. "
        f"At least 0.50s before the clip ends, return hands smoothly out of frame to the exact relaxed hero resting pose. "
        f"The background, webcam angle, lighting, and field of view stay 100% locked and stationary.\n"
        f"Important instruction for visual description: Output strictly a single visual description entry at timestamp "
        f"00:00.000 covering the entire video duration (do not generate any subsequent timestamps)."
    )
    if is_closing_beat:
        end_word = f"{min(duration_sec, max(0.5, last_word_end_sec)):.2f}s"
        prompt += (
            f"\nCRITICAL CLOSING SILENCE RULE: After the final spoken word ends at {end_word} through the final frame "
            f"at {duration_sec:.2f}s, keep lips completely and calmly sealed, keep eyes naturally open looking directly "
            f"into the camera lens, and hold the calm resting hero pose with zero phantom mouthing."
        )
    return prompt


def build_lipsync_beat_request(
    portrait_path: str | Path,
    norm_audio_path: str | Path,
    *,
    duration_sec: float,
    lead_silence_sec: float,
    last_word_end_sec: float,
    is_closing_beat: bool,
    aspect_ratio: str = "16:9",
    presenter_role: str = "CloudHost presenter",
) -> dict[str, Any]:
    """Builds exact `gemini-omni-1.2-flash` frozen_audio + first_frame + last_frame JSON payload."""
    ar = aspect_ratio if aspect_ratio in {"16:9", "9:16"} else "16:9"
    p_str = str(Path(portrait_path).resolve())
    a_str = str(Path(norm_audio_path).resolve())
    p_mime = "image/jpeg" if p_str.lower().endswith((".jpg", ".jpeg")) else "image/png"
    prompt = build_lipsync_beat_prompt(
        lead_silence_sec=lead_silence_sec,
        last_word_end_sec=last_word_end_sec,
        duration_sec=duration_sec,
        is_closing_beat=is_closing_beat,
        presenter_role=presenter_role,
    )
    return {
        "model": LIPSYNC_VIDEO_MODEL,
        "contents": [
            {
                "role": "user",
                "parts": [
                    {
                        "inline_data": {"mime_type": p_mime, "data": p_str},
                        "asset_metadata": {"label": "first_frame"},
                    },
                    {
                        "inline_data": {"mime_type": p_mime, "data": p_str},
                        "asset_metadata": {"label": "last_frame"},
                    },
                    {
                        "inline_data": {"mime_type": "audio/wav", "data": a_str},
                        "asset_metadata": {"label": "frozen_audio"},
                    },
                    {"text": prompt},
                ],
            }
        ],
        "generation_config": {
            "response_modalities": ["TEXT", "VIDEO", "AUDIO"],
            "video_config": {
                "aspect_ratio": ar,
                "resolution": "RESOLUTION_RES720",
            },
        },
    }


def build_lipsync_trim_cmd(
    raw_mp4_path: str | Path,
    trimmed_mp4_path: str | Path,
    nframes: int,
    *,
    fps: int = FPS,
    width: int = 1280,
    height: int = 720,
    pad_pre_frames: int = 0,
) -> list[str]:
    """
    Constructs FFmpeg command applying the mandatory +1 frame (+41.67ms) trim for Omni 1.2 Flash
    so static frame 0 is dropped and synchronized speech lip motion locks to exact frame budget.
    """
    start_f = 1 + max(0, int(pad_pre_frames))
    end_f = start_f + max(1, int(nframes))
    vf = (
        f"fps={fps}:round=near,"
        f"tpad=stop=30:stop_mode=clone,"
        f"trim=start_frame={start_f}:end_frame={end_f},"
        f"setpts=N/({fps}*TB),"
        f"scale={width}:{height}:force_original_aspect_ratio=increase,"
        f"crop={width}:{height},setsar=1,format=yuv420p,settb=1/{fps}"
    )
    return [
        "ffmpeg",
        "-y",
        "-v",
        "error",
        "-i",
        str(raw_mp4_path),
        "-an",
        "-vf",
        vf,
        "-c:v",
        "libx264",
        "-preset",
        "fast",
        "-crf",
        "14",
        "-pix_fmt",
        "yuv420p",
        str(trimmed_mp4_path),
    ]


def _render_deterministic_beat(
    portrait_path: Path,
    beat_wav_path: Path,
    out_mp4_path: Path,
    *,
    nframes: int,
    width: int = 1280,
    height: int = 720,
    fps: int = FPS,
) -> None:
    """Renders clean breathing portrait + subtle audio-level bar synced to WAV for offline mode."""
    dur = max(0.5, nframes / float(fps))
    out_mp4_path.parent.mkdir(parents=True, exist_ok=True)
    # Generate audio-reactive lower-center waveform overlay + subtle breath motion via FFmpeg
    fc = (
        f"[0:v]scale={width}:{height}:force_original_aspect_ratio=increase,crop={width}:{height},"
        f"setsar=1,format=yuv420p,loop=-1:size=1:start=0,"
        f"zoompan=z='1+0.008*sin(2*PI*on/{fps * 4})':d={nframes}:s={width}x{height}:fps={fps}[bg];"
        f"[1:a]showwaves=s=112x16:mode=cline:rate={fps}:colors=#94C84C@0.85[wave];"
        f"[bg][wave]overlay=W-w-16:14:shortest=1,"
        f"trim=start_frame=0:end_frame={nframes},setpts=N/({fps}*TB),settb=1/{fps}[outv]"
    )
    subprocess.check_call(
        [
            "ffmpeg",
            "-y",
            "-v",
            "error",
            "-i",
            str(portrait_path),
            "-i",
            str(beat_wav_path),
            "-filter_complex",
            fc,
            "-map",
            "[outv]",
            "-an",
            "-t",
            f"{dur:.4f}",
            "-c:v",
            "libx264",
            "-preset",
            "fast",
            "-crf",
            "18",
            "-pix_fmt",
            "yuv420p",
            str(out_mp4_path),
        ]
    )


def render_lipsync_beat(
    beat: dict[str, Any],
    portrait_path: str | Path,
    out_mp4_path: str | Path,
    *,
    nframes: int,
    aspect_ratio: str = "16:9",
    video_engine: str = "auto",
    presenter_role: str = "CloudHost presenter",
    client: Any = None,
    poll_interval: float = 4.0,
    max_wait_sec: float = 180.0,
) -> dict[str, Any]:
    """
    Renders one lip-synced presenter beat via Omni 1.2 Flash (+1 frame trim), Vertex Omni 1.2 Flash
    (`reference_to_video`), or deterministic FFmpeg preview.
    """
    p_path = Path(portrait_path)
    out_p = Path(out_mp4_path)
    out_p.parent.mkdir(parents=True, exist_ok=True)
    ar = aspect_ratio if aspect_ratio in {"16:9", "9:16"} else "16:9"
    target_w, target_h = (720, 1280) if ar == "9:16" else (1280, 720)
    pad_pre_frames = int(round(float(beat.get("pad_pre_sec") or 0.0) * FPS))
    mode = (video_engine or "auto").strip().lower()
    errors: list[dict[str, str]] = []

    if mode in {"auto", "omni_12_lipsync"}:
        gen_bin = _resolve_media_generate_bin()
        if not gen_bin:
            err_msg = "Lip-sync generate CLI not mounted on host"
            errors.append({"lane": "omni_12_lipsync", "error": err_msg})
            if mode == "omni_12_lipsync":
                raise RuntimeError(f"omni_12_lipsync unavailable: {err_msg}")
        else:
            try:
                req_obj = build_lipsync_beat_request(
                    p_path,
                    beat["norm_wav_path"],
                    duration_sec=float(beat["beat_dur_sec"]),
                    lead_silence_sec=float(beat["lead_silence_sec"]),
                    last_word_end_sec=float(beat["last_word_end_sec"]),
                    is_closing_beat=bool(beat.get("is_closing_beat")),
                    aspect_ratio=ar,
                    presenter_role=presenter_role,
                )
                with tempfile.TemporaryDirectory(prefix="brand_lipsync_") as tmp:
                    req_file = Path(tmp) / f"{beat['id']}_req.json"
                    raw_mp4 = Path(tmp) / f"{beat['id']}_raw.mp4"
                    req_file.write_text(json.dumps(req_obj, indent=2), encoding="utf-8")

                    last_err = ""
                    ok_gen = False
                    for attempt in range(1, 3):
                        proc = subprocess.run(
                            [
                                gen_bin,
                                "-prod",
                                "-timeout=180s",
                                f"-request={req_file}",
                                f"-output={raw_mp4}",
                            ],
                            capture_output=True,
                            text=True,
                            timeout=200,
                        )
                        if proc.returncode == 0 and raw_mp4.is_file() and raw_mp4.stat().st_size > 20000:
                            ok_gen = True
                            break
                        combined_log = ((proc.stdout or "") + "\n" + (proc.stderr or "")).strip()
                        last_err = combined_log[:2800] if len(combined_log) > 2800 else combined_log
                        if "INPUT_SPEECH_SAFETY" in combined_log or "FINISH_REASON_SAFETY" in combined_log:
                            break
                        if attempt < 2:
                            time.sleep(5.0)
                    if not ok_gen:
                        raise RuntimeError(f"Omni 1.2 Flash generate failed: {last_err}")

                    trim_cmd = build_lipsync_trim_cmd(
                        raw_mp4,
                        out_p,
                        nframes=nframes,
                        fps=FPS,
                        width=target_w,
                        height=target_h,
                        pad_pre_frames=pad_pre_frames,
                    )
                    subprocess.check_call(trim_cmd)

                return {
                    "ok": True,
                    "beat_id": beat["id"],
                    "mp4_path": str(out_p),
                    "video_engine_used": "omni_12_lipsync",
                    "model_used": LIPSYNC_VIDEO_MODEL,
                    "nframes": nframes,
                    "errors": errors,
                }
            except Exception as exc:
                errors.append({"lane": "omni_12_lipsync", "error": str(exc)})
                if mode == "omni_12_lipsync":
                    raise RuntimeError(f"omni_12_lipsync failed: {exc}") from exc

    if mode in {"auto", "omni_12_flash"}:
        try:
            active_client = client or create_genai_client()
            vid_model = get_video_model()
            prompt = build_lipsync_beat_prompt(
                lead_silence_sec=float(beat["lead_silence_sec"]),
                last_word_end_sec=float(beat["last_word_end_sec"]),
                duration_sec=float(beat["beat_dur_sec"]),
                is_closing_beat=bool(beat.get("is_closing_beat")),
                presenter_role=presenter_role,
            )
            img_b64 = base64.b64encode(p_path.read_bytes()).decode("utf-8")
            aud_b64 = base64.b64encode(Path(beat["norm_wav_path"]).read_bytes()).decode("utf-8")
            dur_int = max(4, min(15, int(math.ceil(float(beat["beat_dur_sec"])))))
            spoken_hint = (beat.get("spoken_hint") or "").strip()
            prompt_with_speech = (
                f"{prompt}\nSpoken delivery context: {spoken_hint}" if spoken_hint else prompt
            )

            def _submit_omni12(include_audio: bool) -> Any:
                payload: list[dict[str, Any]] = [
                    {"type": "text", "text": prompt_with_speech if not include_audio else prompt},
                    {"type": "image", "mime_type": "image/png", "data": img_b64},
                ]
                if include_audio:
                    payload.append({"type": "audio", "mime_type": "audio/wav", "data": aud_b64})
                inter = with_genai_retry(
                    lambda: active_client.interactions.create(
                        model=vid_model,
                        input=payload,
                        background=True,
                        generation_config=interactions.GenerationConfig(
                            video_config=interactions.VideoConfig(task="reference_to_video")
                        ),
                        response_format=interactions.VideoResponseFormat(
                            aspect_ratio=ar,
                            duration=f"{dur_int}s",
                            resolution="720p",
                        ),
                    )
                )
                started = time.monotonic()
                while getattr(inter, "status", None) not in ("completed", "failed", "cancelled"):
                    if time.monotonic() - started > max_wait_sec:
                        raise TimeoutError(f"Omni 1.2 interaction timed out after {max_wait_sec}s")
                    if poll_interval > 0:
                        time.sleep(poll_interval)
                    inter = active_client.interactions.get(id=inter.id)
                return inter

            interaction = _submit_omni12(include_audio=True)
            if getattr(interaction, "status", None) != "completed":
                errs_str = str(getattr(interaction, "errors", None) or "")
                if "does not support audio input" in errs_str.lower() or "audio" in errs_str.lower():
                    interaction = _submit_omni12(include_audio=False)

            if getattr(interaction, "status", None) != "completed":
                raise RuntimeError(f"Omni 1.2 status={getattr(interaction, 'status', None)}: {getattr(interaction, 'errors', None)}")

            vid_bytes, _ = _extract_media_from_interaction(interaction, "video")
            if not vid_bytes:
                raise RuntimeError("Omni 1.2 returned no inline video bytes")

            with tempfile.TemporaryDirectory(prefix="brand_omni12_") as tmp:
                raw_mp4 = Path(tmp) / f"{beat['id']}_omni12.mp4"
                raw_mp4.write_bytes(vid_bytes)
                subprocess.check_call(
                    [
                        "ffmpeg",
                        "-y",
                        "-v",
                        "error",
                        "-i",
                        str(raw_mp4),
                        "-an",
                        "-vf",
                        f"fps={FPS}:round=near,tpad=stop=30:stop_mode=clone,"
                        f"trim=start_frame={pad_pre_frames}:end_frame={pad_pre_frames + nframes},"
                        f"setpts=N/({FPS}*TB),scale={target_w}:{target_h}:force_original_aspect_ratio=increase,"
                        f"crop={target_w}:{target_h},setsar=1,format=yuv420p,settb=1/{FPS}",
                        "-c:v",
                        "libx264",
                        "-preset",
                        "fast",
                        "-crf",
                        "14",
                        "-pix_fmt",
                        "yuv420p",
                        str(out_p),
                    ]
                )
            return {
                "ok": True,
                "beat_id": beat["id"],
                "mp4_path": str(out_p),
                "video_engine_used": "omni_12_flash",
                "model_used": vid_model,
                "nframes": nframes,
                "errors": errors,
            }
        except Exception as exc:
            errors.append({"lane": "omni_12_flash", "error": str(exc)})
            if mode == "omni_12_flash":
                raise RuntimeError(f"omni_12_flash failed: {exc}") from exc

    # Deterministic fallback / explicit deterministic mode
    _render_deterministic_beat(
        p_path,
        Path(beat["wav_path"]),
        out_p,
        nframes=nframes,
        width=target_w,
        height=target_h,
        fps=FPS,
    )
    return {
        "ok": True,
        "beat_id": beat["id"],
        "mp4_path": str(out_p),
        "video_engine_used": "deterministic",
        "model_used": "ffmpeg_breath_waveform",
        "nframes": nframes,
        "errors": errors,
    }


def ensure_smooth_scrim_png(
    out_path: str | Path,
    *,
    width: int = 477,
    height: int = 42,
    max_alpha: float = 0.48,
) -> Path:
    """Generates a smooth per-pixel linear alpha gradient scrim PNG (zero drawbox banding)."""
    target = Path(out_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    img = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    px = img.load()
    denom = max(1, height - 1)
    for y in range(height):
        alpha = int(round(255.0 * max_alpha * (y / denom)))
        for x in range(width):
            px[x, y] = (0, 0, 0, alpha)
    img.save(target, format="PNG")
    return target


def _resolve_optional_media_ref(raw_ref: str | None) -> Path | None:
    raw = (raw_ref or "").strip().split("?")[0]
    if not raw:
        return None
    for prefix in ("/api/studio/media/", "/media/", "/assets/"):
        if raw.startswith(prefix):
            raw = raw[len(prefix) :]
            break
    if "/" in raw or "\\" in raw or ".." in raw or raw.startswith("."):
        return None
    for root in (MEDIA_DIR, ASSETS_DIR):
        cand = (root / raw).resolve()
        if cand.is_relative_to(root.resolve()) and cand.is_file():
            return cand
    return None


def _drawtext_escape(text: str) -> str:
    return (
        (text or "")
        .replace("\\", "\\\\")
        .replace(":", "\\:")
        .replace("'", "\\'")
        .replace(",", "\\,")
    )


def _load_commercial_font(weight: str, size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    """Loads authentic CloudHost Poppins font (Bold/SemiBold/Medium) with safe fallbacks."""
    cands = [
        POPPINS_FONT_PATHS.get(weight, ""),
        POPPINS_FONT_PATHS.get("bold", ""),
        DEFAULT_ROBOTO_FONT,
        FALLBACK_DEJAVU_FONT,
    ]
    for cand in cands:
        if cand and os.path.isfile(cand):
            try:
                return ImageFont.truetype(cand, size=max(10, int(size)))
            except Exception:
                continue
    return ImageFont.load_default()


def _fit_text_block(
    draw: ImageDraw.ImageDraw,
    text: str,
    *,
    weight: str,
    max_px: int,
    min_px: int,
    max_width: int,
    max_lines: int = 1,
) -> tuple[ImageFont.FreeTypeFont | ImageFont.ImageFont, list[str]]:
    """Word-wraps and shrinks text until it fits cleanly within (max_width, max_lines)."""
    clean = " ".join(str(text or "").split()).strip() or "CloudHost"
    for sz in range(max_px, min_px - 1, -2):
        font = _load_commercial_font(weight, sz)
        if max_lines == 1:
            bbox = draw.textbbox((0, 0), clean, font=font)
            if (bbox[2] - bbox[0]) <= max_width:
                return font, [clean]
            continue

        words = clean.split(" ")
        lines: list[str] = []
        cur = ""
        fits = True
        for w in words:
            cand = f"{cur} {w}".strip()
            bbox = draw.textbbox((0, 0), cand, font=font)
            if (bbox[2] - bbox[0]) <= max_width:
                cur = cand
            elif not cur:
                fits = False
                break
            else:
                lines.append(cur)
                cur = w
                if len(lines) >= max_lines:
                    fits = False
                    break
        if fits and cur:
            lines.append(cur)
        if fits and 1 <= len(lines) <= max_lines:
            # Verify final line width
            last_bb = draw.textbbox((0, 0), lines[-1], font=font)
            if (last_bb[2] - last_bb[0]) <= max_width:
                return font, lines

    font = _load_commercial_font(weight, min_px)
    words = clean.split(" ")
    lines = []
    cur = ""
    for w in words:
        cand = f"{cur} {w}".strip()
        if (draw.textbbox((0, 0), cand, font=font)[2]) <= max_width or not cur:
            cur = cand
        else:
            lines.append(cur)
            cur = w
            if len(lines) == max_lines:
                break
    if cur and len(lines) < max_lines:
        lines.append(cur)
    if not lines:
        lines = [clean]
    if len(lines) > max_lines:
        lines = lines[:max_lines]
    # Ellipsis-clamp last line safely if needed
    last = lines[-1]
    while len(last) > 4 and (draw.textbbox((0, 0), last, font=font)[2]) > max_width:
        last = last[:-4].rstrip() + "..."
    lines[-1] = last
    return font, lines


def _resolve_commercial_creative(
    script: str,
    presenter_name: str,
    presenter_role: str,
    *,
    headline: str = "",
    offer_badge: str = "",
    cta_text: str = "",
    feature_pills: list[str] | None = None,
) -> dict[str, Any]:
    """Resolves ad copy defaults cleanly when commercial creative fields are omitted."""
    low = (script or "").lower()
    clean_hl = " ".join(str(headline or "").split()).strip()
    if not clean_hl:
        clean_hl = (
            "CloudHost on Google Cloud"
            if ("cloud" in low or "c4d" in low)
            else "Managed WordPress Built for Speed"
        )

    clean_badge = " ".join(str(offer_badge or "").split()).strip()
    if not clean_badge:
        clean_badge = (
            "NEW · GOOGLE CLOUD C4D"
            if ("c4d" in low or "google cloud" in low)
            else "99.9% UPTIME · AI SECURITY"
        )

    clean_cta = " ".join(str(cta_text or "").split()).strip() or "Start Free Migration"

    raw_pills = [str(p).strip() for p in (feature_pills or []) if str(p or "").strip()]
    if not raw_pills:
        raw_pills = [
            "Up to 40% Faster TTFB",
            "AI Anti-Bot & Daily Backups",
            "24/7 WordPress Cloud Experts",
        ]
    pills = raw_pills[:3]

    return {
        "headline": clean_hl,
        "offer_badge": clean_badge,
        "cta_text": clean_cta,
        "feature_pills": pills,
        "presenter_name": " ".join(str(presenter_name or "CloudHost Spokesperson").split()).strip(),
        "presenter_role": " ".join(str(presenter_role or "Product Marketing Lead").split()).strip(),
    }


def _draw_vector_icon(
    draw: ImageDraw.ImageDraw,
    kind: str,
    cx: int,
    cy: int,
    radius: int,
    *,
    badge_fill: tuple[int, int, int, int] = (148, 200, 76, 46),
    badge_outline: tuple[int, int, int, int] = (148, 200, 76, 175),
    fg: tuple[int, int, int, int] = (148, 200, 76, 255),
) -> None:
    """Draws pure geometric vector icons inside an icon circle (zero missing emoji boxes)."""
    draw.ellipse(
        [cx - radius, cy - radius, cx + radius, cy + radius],
        fill=badge_fill,
        outline=badge_outline,
        width=2,
    )
    r = max(10, int(round(radius * 0.54)))
    if kind == "bolt":
        pts = [
            (cx + int(r * 0.12), cy - r),
            (cx - int(r * 0.56), cy + int(r * 0.08)),
            (cx + int(r * 0.02), cy + int(r * 0.08)),
            (cx - int(r * 0.16), cy + r),
            (cx + int(r * 0.58), cy - int(r * 0.10)),
            (cx + int(r * 0.02), cy - int(r * 0.10)),
        ]
        draw.polygon(pts, fill=fg)
    elif kind == "shield":
        shield = [
            (cx, cy - r),
            (cx + int(r * 0.80), cy - int(r * 0.58)),
            (cx + int(r * 0.66), cy + int(r * 0.34)),
            (cx, cy + int(r * 0.96)),
            (cx - int(r * 0.66), cy + int(r * 0.34)),
            (cx - int(r * 0.80), cy - int(r * 0.58)),
        ]
        draw.polygon(shield, fill=(148, 200, 76, 70), outline=fg, width=3)
        chk = [
            (cx - int(r * 0.34), cy + int(r * 0.04)),
            (cx - int(r * 0.08), cy + int(r * 0.34)),
            (cx + int(r * 0.42), cy - int(r * 0.28)),
        ]
        draw.line(chk, fill=(255, 255, 255, 255), width=max(3, r // 5), joint="curve")
    else:
        chk = [
            (cx - int(r * 0.46), cy + int(r * 0.04)),
            (cx - int(r * 0.12), cy + int(r * 0.40)),
            (cx + int(r * 0.52), cy - int(r * 0.38)),
        ]
        draw.line(chk, fill=fg, width=max(4, r // 4), joint="curve")


def _draw_rounded_card_canvas(
    w: int,
    h: int,
    *,
    pad: int = 16,
    radius: int = 18,
    fill: tuple[int, int, int, int] = (11, 35, 28, 232),
    outline: tuple[int, int, int, int] | None = (46, 133, 102, 200),
    outline_w: int = 2,
    left_stripe_color: tuple[int, int, int, int] | None = None,
    left_stripe_w: int = 6,
) -> tuple[Image.Image, int, int]:
    """Creates an RGBA card with soft blurred drop shadow + optional crisp accent stripe."""
    cw = w + pad * 2
    ch = h + pad * 2
    shadow = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    sd = ImageDraw.Draw(shadow)
    sd.rounded_rectangle(
        [pad, pad + 4, pad + w, pad + h + 4],
        radius=radius,
        fill=(2, 8, 6, 145),
    )
    shadow = shadow.filter(ImageFilter.GaussianBlur(radius=max(4, pad // 2)))

    card = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    cd = ImageDraw.Draw(card)
    cd.rounded_rectangle(
        [pad, pad, pad + w, pad + h],
        radius=radius,
        fill=fill,
        outline=outline,
        width=outline_w if outline else 0,
    )
    if left_stripe_color:
        # Clip crisp vertical lime stripe cleanly to rounded card left interior
        stripe_layer = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
        sld = ImageDraw.Draw(stripe_layer)
        sld.rectangle(
            [pad + outline_w, pad + 10, pad + outline_w + left_stripe_w, pad + h - 10],
            fill=left_stripe_color,
        )
        card = Image.alpha_composite(card, stripe_layer)
    return Image.alpha_composite(shadow, card), pad, pad


def _make_rounded_cameo_assets(
    tmp_dir: Path,
    w: int,
    h: int,
    *,
    radius: int = 24,
    pad: int = 24,
) -> tuple[Path, Path, Path]:
    """Builds 4x-supersampled anti-aliased alpha mask, shadow, and emerald/lime rim PNGs."""
    scale = 4
    mask_hi = Image.new("L", (w * scale, h * scale), 0)
    md = ImageDraw.Draw(mask_hi)
    md.rounded_rectangle([0, 0, w * scale - 1, h * scale - 1], radius=radius * scale, fill=255)
    mask = mask_hi.resize((w, h), Image.Resampling.LANCZOS)
    alpha_p = tmp_dir / "cameo_alpha.png"
    mask.save(alpha_p, format="PNG")

    cw, ch = w + pad * 2, h + pad * 2
    sh = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    shd = ImageDraw.Draw(sh)
    shd.rounded_rectangle([pad, pad + 8, pad + w, pad + h + 8], radius=radius, fill=(2, 8, 6, 175))
    sh = sh.filter(ImageFilter.GaussianBlur(radius=12))
    shadow_p = tmp_dir / "cameo_shadow.png"
    sh.save(shadow_p, format="PNG")

    rim_hi = Image.new("RGBA", (cw * 2, ch * 2), (0, 0, 0, 0))
    rd = ImageDraw.Draw(rim_hi)
    rd.rounded_rectangle(
        [pad * 2, pad * 2, (pad + w) * 2 - 1, (pad + h) * 2 - 1],
        radius=radius * 2,
        outline=(148, 200, 76, 225),
        width=6,
    )
    rim = rim_hi.resize((cw, ch), Image.Resampling.LANCZOS)
    rim_p = tmp_dir / "cameo_rim.png"
    rim.save(rim_p, format="PNG")
    return alpha_p, shadow_p, rim_p


def _make_radial_cta_bg_png(out_path: Path, w: int, h: int) -> Path:
    """Creates dithered dark radial spotlight backdrop (#030A07 -> #103B2C, ~78% alpha)."""
    sw, sh = max(48, w // 6), max(48, h // 6)
    small = Image.new("RGBA", (sw, sh))
    px = small.load()
    cx, cy = sw * 0.50, sh * 0.42
    max_r2 = (sw * 0.62) ** 2 + (sh * 0.62) ** 2
    for yy in range(sh):
        dy2 = (yy - cy) ** 2
        for xx in range(sw):
            r2 = ((xx - cx) ** 2 + dy2) / max_r2
            glow = math.exp(-3.1 * r2)
            rr = int(round(3 + (16 - 3) * glow))
            gg = int(round(10 + (59 - 10) * glow))
            bb = int(round(7 + (44 - 7) * glow))
            aa = int(round(202 - 8 * glow))  # ~76-79% opacity => ~22% blurred presenter visibility
            px[xx, yy] = (rr, gg, bb, aa)
    full = small.resize((w, h), Image.Resampling.BICUBIC)

    # Light tiled deterministic dither to prevent 8-bit gradient banding
    tile = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    tp = tile.load()
    for yy in range(64):
        for xx in range(64):
            v = ((xx * 13 + yy * 29 + (xx ^ yy) * 7) % 5) - 2
            tp[xx, yy] = (max(0, v), max(0, v), max(0, v), 0)
    noise = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    for yy in range(0, h, 64):
        for xx in range(0, w, 64):
            noise.paste(tile, (xx, yy))
    dithered = ImageChops.add(full, noise)
    dithered.save(out_path, format="PNG")
    return out_path


def _load_brand_logo_rgba(target_h: int) -> Image.Image | None:
    """Loads authentic CloudHost white wordmark proportionally scaled to target_h."""
    if not BRAND_LOGO_WHITE_PATH.is_file():
        return None
    with Image.open(BRAND_LOGO_WHITE_PATH) as im:
        rgba = im.convert("RGBA")
        bbox = rgba.getbbox()
        if bbox:
            rgba = rgba.crop(bbox)
        aspect = rgba.width / max(1, rgba.height)
        tw = max(24, int(round(target_h * aspect)))
        return rgba.resize((tw, target_h), Image.Resampling.LANCZOS)


def _render_commercial_overlays(
    tmp_dir: Path,
    out_w: int,
    out_h: int,
    creative: dict[str, Any],
) -> dict[str, Any]:
    """Pre-renders crisp anti-aliased RGBA overlay assets for all 4 commercial scenes."""
    is_portrait = out_h > out_w
    assets: dict[str, Any] = {"is_portrait": is_portrait}

    # 1. Shared brand logo pill (Scenes 1 & 3)
    logo_h = 26 if is_portrait else 28
    logo_img = _load_brand_logo_rgba(logo_h)
    pad_l = 12
    if logo_img is not None:
        lp_w = logo_img.width + 36
        lp_h = logo_img.height + 24
        lp_card, ox, oy = _draw_rounded_card_canvas(
            lp_w,
            lp_h,
            pad=pad_l,
            radius=14,
            fill=(11, 35, 28, 224),
            outline=(46, 133, 102, 185),
            outline_w=1,
        )
        lp_card.alpha_composite(logo_img, (ox + 18, oy + (lp_h - logo_img.height) // 2))
    else:
        lp_w, lp_h = 210, 52
        lp_card, ox, oy = _draw_rounded_card_canvas(lp_w, lp_h, pad=pad_l, radius=14)
        ld = ImageDraw.Draw(lp_card)
        lf = _load_commercial_font("bold", 20)
        ld.text((ox + 18, oy + 14), "CloudHost", font=lf, fill=(255, 255, 255, 255))
    logo_pill_p = tmp_dir / "logo_pill.png"
    lp_card.save(logo_pill_p, format="PNG")
    assets["logo_pill"] = {
        "path": logo_pill_p,
        "x": (44 if is_portrait else 56) - pad_l,
        "y": (76 if is_portrait else 44) - pad_l,
        "w": lp_card.width,
        "h": lp_card.height,
    }

    # 2. Scene 1 Hook Badge
    probe_img = Image.new("RGBA", (10, 10), (0, 0, 0, 0))
    pd = ImageDraw.Draw(probe_img)
    badge_txt = creative["offer_badge"]
    badge_max_w = (out_w - 88 - 80) if is_portrait else min(620, out_w - lp_card.width - 160)
    b_font, b_lines = _fit_text_block(
        pd,
        badge_txt,
        weight="bold",
        max_px=17 if not is_portrait else 15,
        min_px=12,
        max_width=badge_max_w,
        max_lines=1,
    )
    b_bb = pd.textbbox((0, 0), b_lines[0], font=b_font)
    bw = (b_bb[2] - b_bb[0]) + 62
    bh = 46 if not is_portrait else 42
    hb_card, ox, oy = _draw_rounded_card_canvas(
        bw,
        bh,
        pad=pad_l,
        radius=22,
        fill=(7, 26, 20, 232),
        outline=(148, 200, 76, 230),
        outline_w=2,
    )
    hd = ImageDraw.Draw(hb_card)
    dot_cy = oy + bh // 2
    hd.ellipse([ox + 16, dot_cy - 5, ox + 26, dot_cy + 5], fill=(148, 200, 76, 255))
    ty = oy + (bh - (b_bb[3] - b_bb[1])) // 2 - b_bb[1]
    hd.text((ox + 36 - b_bb[0], ty), b_lines[0], font=b_font, fill=(255, 255, 255, 255))
    hook_p = tmp_dir / "hook_badge.png"
    hb_card.save(hook_p, format="PNG")
    if is_portrait and (lp_card.width + hb_card.width + 72 > out_w):
        hb_x = 44 - pad_l
        hb_y = (76 + lp_h + 14) - pad_l
    else:
        hb_x = (out_w - (44 if is_portrait else 56) - bw) - pad_l
        hb_y = (76 if is_portrait else 44) - pad_l
    assets["hook_badge"] = {"path": hook_p, "x": hb_x, "y": hb_y}

    # 3. Scene 1 Kinetic Lower-Third Card
    lt_pad = 16
    lt_w = (out_w - 88) if is_portrait else 760
    lt_h = 152 if not is_portrait else 156
    lt_card, ox, oy = _draw_rounded_card_canvas(
        lt_w,
        lt_h,
        pad=lt_pad,
        radius=18,
        fill=(11, 35, 28, 232),
        outline=(46, 133, 102, 185),
        outline_w=1,
        left_stripe_color=(148, 200, 76, 255),
        left_stripe_w=6,
    )
    ltd = ImageDraw.Draw(lt_card)
    txt_x = ox + 28
    txt_max_w = lt_w - 52
    kf, k_lines = _fit_text_block(
        ltd, creative["headline"].upper(), weight="bold", max_px=14, min_px=11, max_width=txt_max_w, max_lines=1
    )
    nf, n_lines = _fit_text_block(
        ltd,
        creative["presenter_name"],
        weight="bold",
        max_px=31 if not is_portrait else 28,
        min_px=20,
        max_width=txt_max_w,
        max_lines=1,
    )
    rf, r_lines = _fit_text_block(
        ltd,
        creative["presenter_role"],
        weight="medium",
        max_px=19 if not is_portrait else 17,
        min_px=14,
        max_width=txt_max_w,
        max_lines=1,
    )
    ltd.text((txt_x, oy + 22), k_lines[0], font=kf, fill=(148, 200, 76, 255))
    ltd.text((txt_x, oy + 48), n_lines[0], font=nf, fill=(255, 255, 255, 255))
    ltd.text((txt_x, oy + 98), r_lines[0], font=rf, fill=(167, 243, 208, 245))
    lt_p = tmp_dir / "lower_third.png"
    lt_card.save(lt_p, format="PNG")
    assets["lower_third"] = {
        "path": lt_p,
        "x": (44 if is_portrait else 56) - lt_pad,
        "y": (out_h - lt_h - (140 if is_portrait else 52)) - lt_pad,
    }

    # 4. Scene 2 B-Roll Header + 3 Feature Pills + Rounded Cameo Geometry
    if is_portrait:
        cameo_w, cameo_h = 720, 432
        cam_x = (out_w - cameo_w) // 2
        cam_y = 216
        pill_x = 56
        pill_w = out_w - 112
        pill_h = 148
        pill_ys = [736, 916, 1096]
        s2_hdr_x, s2_hdr_y = 44, 68
        s2_hdr_max_w = out_w - 88
    else:
        cameo_w, cameo_h = 600, 360
        cam_x = out_w - cameo_w - 64
        cam_y = (out_h - cameo_h) // 2 - 12
        pill_x = 64
        pill_w = cam_x - pill_x - 86  # generous breathing gap before floating cameo
        pill_h = 142
        pill_ys = [284, 462, 640]
        s2_hdr_x, s2_hdr_y = 64, 56
        s2_hdr_max_w = out_w - 128

    cam_alpha, cam_shadow, cam_rim = _make_rounded_cameo_assets(tmp_dir, cameo_w, cameo_h, radius=24, pad=24)
    assets["cameo"] = {
        "w": cameo_w,
        "h": cameo_h,
        "x": cam_x,
        "y": cam_y,
        "pad": 24,
        "alpha": cam_alpha,
        "shadow": cam_shadow,
        "rim": cam_rim,
    }

    # Scene 2 Top Header Canvas (Logo + Bold Headline)
    hdr_canvas = Image.new("RGBA", (s2_hdr_max_w, 168), (0, 0, 0, 0))
    hd2 = ImageDraw.Draw(hdr_canvas)
    s2_logo = _load_brand_logo_rgba(30 if not is_portrait else 28)
    hx_cursor = 0
    if s2_logo is not None:
        hdr_canvas.alpha_composite(s2_logo, (0, 6))
        hx_cursor = s2_logo.width + 22
    tag_f, tag_l = _fit_text_block(
        hd2,
        creative["offer_badge"],
        weight="bold",
        max_px=16,
        min_px=12,
        max_width=max(160, s2_hdr_max_w - hx_cursor - 20),
        max_lines=1,
    )
    hd2.text((hx_cursor, 11), tag_l[0], font=tag_f, fill=(148, 200, 76, 255))
    hl_f, hl_l = _fit_text_block(
        hd2,
        creative["headline"],
        weight="bold",
        max_px=48 if not is_portrait else 40,
        min_px=26,
        max_width=s2_hdr_max_w,
        max_lines=2,
    )
    hy = 54
    for line in hl_l:
        hd2.text((0, hy), line, font=hl_f, fill=(255, 255, 255, 255))
        bb = hd2.textbbox((0, 0), line, font=hl_f)
        hy += (bb[3] - bb[1]) + 10
    s2_hdr_p = tmp_dir / "s2_header.png"
    hdr_canvas.save(s2_hdr_p, format="PNG")
    assets["s2_header"] = {"path": s2_hdr_p, "x": s2_hdr_x, "y": s2_hdr_y}

    # 3 Frosted Feature Pills
    pill_icons = ("bolt", "shield", "spark")
    pill_assets: list[dict[str, Any]] = []
    pill_pad = 14
    for idx, pill_txt in enumerate(creative["feature_pills"][:3]):
        pc, ox, oy = _draw_rounded_card_canvas(
            pill_w,
            pill_h,
            pad=pill_pad,
            radius=20,
            fill=(7, 26, 20, 232),
            outline=(46, 133, 102, 220),
            outline_w=2,
            left_stripe_color=(148, 200, 76, 255),
            left_stripe_w=5,
        )
        pdraw = ImageDraw.Draw(pc)
        ic_r = 34
        ic_cx = ox + 58
        ic_cy = oy + pill_h // 2
        _draw_vector_icon(pdraw, pill_icons[idx % len(pill_icons)], ic_cx, ic_cy, ic_r)
        text_left = ox + 112
        text_max_w = pill_w - 134
        pf, p_lines = _fit_text_block(
            pdraw,
            pill_txt,
            weight="semibold",
            max_px=29 if not is_portrait else 27,
            min_px=18,
            max_width=text_max_w,
            max_lines=2,
        )
        line_heights = []
        for ln in p_lines:
            bb = pdraw.textbbox((0, 0), ln, font=pf)
            line_heights.append((bb[3] - bb[1], bb[0], bb[1]))
        total_th = sum(lh[0] for lh in line_heights) + max(0, (len(p_lines) - 1) * 8)
        cur_y = oy + (pill_h - total_th) // 2
        for li, ln in enumerate(p_lines):
            lh, bx0, by0 = line_heights[li]
            pdraw.text((text_left - bx0, cur_y - by0), ln, font=pf, fill=(255, 255, 255, 255))
            cur_y += lh + 8
        pp = tmp_dir / f"pill_{idx}.png"
        pc.save(pp, format="PNG")
        pill_assets.append({"path": pp, "x": pill_x - pill_pad, "y": pill_ys[idx] - pill_pad})
    assets["pills"] = pill_assets

    # 5. Scene 3 Animated Proof Stat Card
    pr_pad = 16
    pr_w = 680 if is_portrait else 470
    pr_h = 204 if not is_portrait else 210
    pr_card, ox, oy = _draw_rounded_card_canvas(
        pr_w,
        pr_h,
        pad=pr_pad,
        radius=20,
        fill=(7, 26, 20, 238),
        outline=(148, 200, 76, 225),
        outline_w=2,
    )
    prd = ImageDraw.Draw(pr_card)
    stat_font = _load_commercial_font("bold", 66 if not is_portrait else 62)
    lbl_font = _load_commercial_font("semibold", 18)
    prd.text((ox + 28, oy + 16), "99.9%", font=stat_font, fill=(148, 200, 76, 255))
    prd.text((ox + 30, oy + 98), "UPTIME SLA · ENTERPRISE CLOUD", font=lbl_font, fill=(255, 255, 255, 245))
    tr_f, tr_l = _fit_text_block(
        prd,
        creative["offer_badge"],
        weight="bold",
        max_px=15,
        min_px=12,
        max_width=pr_w - 84,
        max_lines=1,
    )
    tr_bb = prd.textbbox((0, 0), tr_l[0], font=tr_f)
    tw_badge = min(pr_w - 56, (tr_bb[2] - tr_bb[0]) + 28)
    prd.rounded_rectangle(
        [ox + 28, oy + 136, ox + 28 + tw_badge, oy + 174],
        radius=10,
        fill=(16, 59, 44, 240),
        outline=(46, 133, 102, 220),
        width=1,
    )
    prd.text(
        (ox + 42 - tr_bb[0], oy + 136 + (38 - (tr_bb[3] - tr_bb[1])) // 2 - tr_bb[1]),
        tr_l[0],
        font=tr_f,
        fill=(167, 243, 208, 255),
    )
    proof_p = tmp_dir / "proof_card.png"
    pr_card.save(proof_p, format="PNG")
    assets["proof_card"] = {
        "path": proof_p,
        "x": ((out_w - pr_w) // 2 if is_portrait else (out_w - pr_w - 56)) - pr_pad,
        "y": (out_h - pr_h - (150 if is_portrait else 52)) - pr_pad,
    }

    # 6. Scene 4 Radial Glow Backdrop + Lockup + CTA Button + Vector Cursor & Click Ripples
    cta_bg_p = _make_radial_cta_bg_png(tmp_dir / "cta_radial_bg.png", out_w, out_h)
    assets["cta_bg"] = cta_bg_p

    lock_w = out_w - 112 if is_portrait else 1480
    lock_h = 540 if is_portrait else 470
    lock_img = Image.new("RGBA", (lock_w, lock_h), (0, 0, 0, 0))
    lkd = ImageDraw.Draw(lock_img)
    big_logo = _load_brand_logo_rgba(52 if not is_portrait else 46)
    ly = 12
    if big_logo is not None:
        lock_img.alpha_composite(big_logo, ((lock_w - big_logo.width) // 2, ly))
        ly += big_logo.height + 44
    else:
        lf_b = _load_commercial_font("bold", 42)
        bb = lkd.textbbox((0, 0), "CloudHost", font=lf_b)
        lkd.text(((lock_w - (bb[2] - bb[0])) // 2, ly), "CloudHost", font=lf_b, fill=(255, 255, 255, 255))
        ly += 86

    c_hl_f, c_hl_l = _fit_text_block(
        lkd,
        creative["headline"],
        weight="bold",
        max_px=64 if not is_portrait else 52,
        min_px=34,
        max_width=lock_w - 40,
        max_lines=2,
    )
    for ln in c_hl_l:
        bb = lkd.textbbox((0, 0), ln, font=c_hl_f)
        lw = bb[2] - bb[0]
        lh = bb[3] - bb[1]
        tx = (lock_w - lw) // 2 - bb[0]
        ty = ly - bb[1]
        lkd.text((tx, ty + 3), ln, font=c_hl_f, fill=(3, 10, 7, 195))
        lkd.text((tx, ty), ln, font=c_hl_f, fill=(255, 255, 255, 255))
        ly += lh + 18
    ly += 16

    sub_f, sub_l = _fit_text_block(
        lkd,
        creative["offer_badge"],
        weight="semibold",
        max_px=21 if not is_portrait else 18,
        min_px=13,
        max_width=lock_w - 80,
        max_lines=1,
    )
    sbb = lkd.textbbox((0, 0), sub_l[0], font=sub_f)
    spw = (sbb[2] - sbb[0]) + 48
    sph = 46
    sx0 = (lock_w - spw) // 2
    lkd.rounded_rectangle(
        [sx0, ly, sx0 + spw, ly + sph],
        radius=23,
        fill=(11, 35, 28, 228),
        outline=(148, 200, 76, 235),
        width=2,
    )
    lkd.text(
        (sx0 + 24 - sbb[0], ly + (sph - (sbb[3] - sbb[1])) // 2 - sbb[1]),
        sub_l[0],
        font=sub_f,
        fill=(148, 200, 76, 255),
    )
    cta_lockup_p = tmp_dir / "cta_lockup.png"
    lock_img.save(cta_lockup_p, format="PNG")
    assets["cta_lockup"] = {
        "path": cta_lockup_p,
        "x": (out_w - lock_w) // 2,
        "y": (out_h // 2 - 430) if is_portrait else 160,
    }

    # CTA Lime Button (normal + pressed states)
    btn_pad = 16
    cf, clines = _fit_text_block(
        pd,
        creative["cta_text"],
        weight="bold",
        max_px=29 if not is_portrait else 26,
        min_px=18,
        max_width=out_w - 160,
        max_lines=1,
    )
    cbb = pd.textbbox((0, 0), clines[0], font=cf)
    btn_w = max(320, (cbb[2] - cbb[0]) + 116)
    btn_h = 82 if not is_portrait else 78
    btn_y = (out_h // 2 + 110) if is_portrait else 690
    btn_x = (out_w - btn_w) // 2

    for state_key, fill_col in (
        ("normal", (148, 200, 76, 255)),
        ("pressed", (128, 178, 60, 255)),
    ):
        btn_img, box_x, box_y = _draw_rounded_card_canvas(
            btn_w,
            btn_h,
            pad=btn_pad,
            radius=20,
            fill=fill_col,
            outline=(255, 255, 255, 95),
            outline_w=2,
        )
        bd = ImageDraw.Draw(btn_img)
        tx = box_x + 38 - cbb[0]
        ty = box_y + (btn_h - (cbb[3] - cbb[1])) // 2 - cbb[1]
        bd.text((tx, ty), clines[0], font=cf, fill=(7, 26, 20, 255))
        # Crisp drawn vector arrow
        ax0 = box_x + btn_w - 58
        ayc = box_y + btn_h // 2
        bd.line([(ax0, ayc), (ax0 + 22, ayc)], fill=(7, 26, 20, 255), width=4)
        bd.polygon([(ax0 + 16, ayc - 8), (ax0 + 28, ayc), (ax0 + 16, ayc + 8)], fill=(7, 26, 20, 255))
        bp = tmp_dir / f"cta_btn_{state_key}.png"
        btn_img.save(bp, format="PNG")
        assets[f"cta_btn_{state_key}"] = {"path": bp, "x": btn_x - btn_pad, "y": btn_y - btn_pad}

    # Vector pointer cursor (4x supersampled) + 3 click ripple rings
    cur_hi = Image.new("RGBA", (192, 192), (0, 0, 0, 0))
    cd2 = ImageDraw.Draw(cur_hi)
    ptr_poly = [(28, 20), (28, 148), (62, 118), (86, 168), (106, 158), (82, 108), (126, 104)]
    cd2.polygon(ptr_poly, fill=(255, 255, 255, 255), outline=(7, 26, 20, 255), width=8)
    cur_img = cur_hi.resize((48, 48), Image.Resampling.LANCZOS)
    cur_p = tmp_dir / "cursor.png"
    cur_img.save(cur_p, format="PNG")
    target_cx = btn_x + int(btn_w * 0.62)
    target_cy = btn_y + int(btn_h * 0.56)
    assets["cursor"] = {
        "path": cur_p,
        "target_x": target_cx - 7,
        "target_y": target_cy - 5,
        "start_x": target_cx + 200,
        "start_y": target_cy + 150,
    }

    ripples: list[dict[str, Any]] = []
    for ridx, (rrad, ralpha) in enumerate(((26, 220), (48, 155), (72, 85)), start=1):
        rw = 180
        rim_r = Image.new("RGBA", (rw * 2, rw * 2), (0, 0, 0, 0))
        rrd = ImageDraw.Draw(rim_r)
        cx_r = rw
        rrd.ellipse(
            [cx_r - rrad * 2, cx_r - rrad * 2, cx_r + rrad * 2, cx_r + rrad * 2],
            outline=(255, 255, 255, ralpha),
            width=6,
        )
        rip = rim_r.resize((rw, rw), Image.Resampling.LANCZOS)
        rp = tmp_dir / f"ripple_{ridx}.png"
        rip.save(rp, format="PNG")
        ripples.append({"path": rp, "x": target_cx - rw // 2, "y": target_cy - rw // 2})
    assets["ripples"] = ripples
    return assets


def _build_broll_segment(
    tmp_dir: Path,
    out_w: int,
    out_h: int,
    nframes: int,
    background_video_path: Path | None = None,
) -> Path:
    """Assembles moving 1080p CloudHost 3D tech motion B-roll clipped exactly to nframes."""
    clips: list[Path] = []
    if background_video_path and background_video_path.is_file():
        clips = [background_video_path]
    else:
        clips = [p for p in COMMERCIAL_BROLL_CLIPS[:2] if p.is_file()]
        if not clips:
            clips = [p for p in COMMERCIAL_BROLL_CLIPS if p.is_file()]

    broll_mp4 = tmp_dir / "s2_broll.mp4"
    dur_s = nframes / float(FPS)

    if not clips:
        # Fallback dynamic emerald backdrop if repo media folder is empty
        subprocess.check_call(
            [
                "ffmpeg",
                "-y",
                "-v",
                "error",
                "-f",
                "lavfi",
                "-i",
                f"color=c=#081D16:s={out_w}x{out_h}:r={FPS}:d={dur_s + 0.5:.3f}",
                "-vf",
                f"trim=start_frame=0:end_frame={nframes},setpts=N/({FPS}*TB),format=yuv420p",
                "-an",
                "-c:v",
                "libx264",
                "-preset",
                "fast",
                "-crf",
                "16",
                str(broll_mp4),
            ]
        )
        return broll_mp4

    cmd = ["ffmpeg", "-y", "-v", "error"]
    fc_lines: list[str] = []
    if len(clips) == 1:
        is_img = clips[0].suffix.lower() in {".png", ".jpg", ".jpeg", ".webp"}
        if is_img:
            cmd += ["-loop", "1", "-t", f"{dur_s + 1.0:.3f}", "-i", str(clips[0])]
        else:
            cmd += ["-stream_loop", "-1", "-t", f"{dur_s + 1.0:.3f}", "-i", str(clips[0])]
        fc_lines.append(
            f"[0:v]fps={FPS}:round=near,scale={out_w}:{out_h}:force_original_aspect_ratio=increase,"
            f"crop={out_w}:{out_h},setsar=1,trim=start_frame=0:end_frame={nframes},"
            f"setpts=N/({FPS}*TB),format=yuv420p[br]"
        )
    else:
        n_first = max(1, nframes // 2)
        n_second = max(1, nframes - n_first)
        for ci, cpath in enumerate(clips[:2]):
            seg_n = n_first if ci == 0 else n_second
            seg_d = seg_n / float(FPS)
            ss_offset = 1.9 if "seg_2_cloud_stack" in cpath.name else (0.25 if "seg_3_isolation_cube" in cpath.name else 0.0)
            if ss_offset > 0:
                cmd += ["-ss", f"{ss_offset:.2f}", "-stream_loop", "-1", "-t", f"{seg_d + 1.0:.3f}", "-i", str(cpath)]
            else:
                cmd += ["-stream_loop", "-1", "-t", f"{seg_d + 1.0:.3f}", "-i", str(cpath)]
            fc_lines.append(
                f"[{ci}:v]fps={FPS}:round=near,scale={out_w}:{out_h}:force_original_aspect_ratio=increase,"
                f"crop={out_w}:{out_h},setsar=1,trim=start_frame=0:end_frame={seg_n},"
                f"setpts=N/({FPS}*TB),format=yuv420p[b{ci}]"
            )
        fc_lines.append("[b0][b1]concat=n=2:v=1:a=0[br]")

    cmd += [
        "-filter_complex",
        ";".join(fc_lines),
        "-map",
        "[br]",
        "-an",
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-crf",
        "13",
        "-pix_fmt",
        "yuv420p",
        str(broll_mp4),
    ]
    subprocess.check_call(cmd)
    return broll_mp4


def _build_nb3_rgba_parallax_broll(
    tmp_dir: Path,
    out_w: int,
    out_h: int,
    nframes: int,
) -> Path | None:
    """Renders multi-plane depth parallax B-roll from native NB3 2048x2048 RGBA transparent cutouts."""
    props = [p for p in NB3_PARALLAX_PROPS if p.is_file()]
    if len(props) < 3:
        return None
    broll_mp4 = tmp_dir / "s2_nb3_rgba_parallax.mp4"
    dur_s = nframes / float(FPS)

    # Dark-emerald studio stage plate with subtle architectural grid + radial lime accent glow
    bg_plate = tmp_dir / "s2_nb3_stage_plate.png"
    plate = Image.new("RGB", (out_w, out_h), (8, 28, 22))
    dr = ImageDraw.Draw(plate)
    step = 64
    for gx in range(0, out_w, step):
        dr.line([(gx, 0), (gx, out_h)], fill=(14, 44, 34), width=1)
    for gy in range(0, out_h, step):
        dr.line([(0, gy), (out_w, gy)], fill=(14, 44, 34), width=1)
    glow = Image.new("RGBA", (out_w, out_h), (0, 0, 0, 0))
    gdr = ImageDraw.Draw(glow)
    cx, cy = (int(out_w * 0.34), int(out_h * 0.64)) if out_w >= out_h else (out_w // 2, int(out_h * 0.68))
    gdr.ellipse([cx - 380, cy - 260, cx + 380, cy + 260], fill=(148, 200, 76, 42))
    glow = glow.filter(ImageFilter.GaussianBlur(radius=90))
    plate = Image.alpha_composite(plate.convert("RGBA"), glow).convert("RGB")
    plate.save(bg_plate, format="PNG")

    # Position 3 RGBA props in lower-left/center stage (landscape) or lower stage (vertical) without colliding with pills/cameo
    if out_w >= out_h:
        s_shield, s_rack, s_gauge = 290, 460, 295
        x0, y0 = 70, 620
        x1, y1 = 295, 535
        x2, y2 = 710, 650
    else:
        s_shield, s_rack, s_gauge = 250, 410, 260
        x0, y0 = 55, 1340
        x1, y1 = 330, 1260
        x2, y2 = 735, 1365

    # Pre-resize 2048x2048 RGBA cutouts once in Pillow (~0.2s) so FFmpeg never decodes 7MB PNGs per frame
    scaled_props: list[Path] = []
    for idx_p, (src_p, sz_p) in enumerate(zip(props[:3], (s_shield, s_rack, s_gauge))):
        dst_p = tmp_dir / f"s2_nb3_prop_{idx_p}.png"
        with Image.open(src_p) as im_p:
            im_p.convert("RGBA").resize((sz_p, sz_p), Image.Resampling.LANCZOS).save(dst_p, format="PNG")
        scaled_props.append(dst_p)

    fc = ";".join(
        [
            f"[0:v]fps={FPS},trim=start_frame=0:end_frame={nframes},setpts=N/({FPS}*TB),format=rgba[bg]",
            "[1:v]format=rgba[p0]",
            "[2:v]format=rgba[p1]",
            "[3:v]format=rgba[p2]",
            f"[bg][p0]overlay=x='{x0}+14*sin(2*PI*t/3.6)':y='{y0}-10*cos(2*PI*t/3.6)':shortest=0[v1]",
            f"[v1][p1]overlay=x='{x1}+20*sin(2*PI*t/4.2+0.6)':y='{y1}+10*sin(2*PI*t/3.2)':shortest=0[v2]",
            f"[v2][p2]overlay=x='{x2}-16*sin(2*PI*t/3.8)':y='{y2}+12*cos(2*PI*t/3.4)':shortest=0,"
            f"trim=start_frame=0:end_frame={nframes},setpts=N/({FPS}*TB),format=yuv420p[br]",
        ]
    )
    subprocess.check_call(
        [
            "ffmpeg",
            "-y",
            "-v",
            "error",
            "-loop",
            "1",
            "-t",
            f"{dur_s + 0.6:.3f}",
            "-i",
            str(bg_plate),
            "-loop",
            "1",
            "-t",
            f"{dur_s + 0.6:.3f}",
            "-i",
            str(scaled_props[0]),
            "-loop",
            "1",
            "-t",
            f"{dur_s + 0.6:.3f}",
            "-i",
            str(scaled_props[1]),
            "-loop",
            "1",
            "-t",
            f"{dur_s + 0.6:.3f}",
            "-i",
            str(scaled_props[2]),
            "-filter_complex",
            fc,
            "-map",
            "[br]",
            "-an",
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            "14",
            "-pix_fmt",
            "yuv420p",
            str(broll_mp4),
        ]
    )
    return broll_mp4


def _composite_marketing_commercial(
    tmp_dir: Path,
    presenter_stream: Path,
    master_audio_path: str | Path,
    out_mp4: Path,
    *,
    total_frames: int,
    out_w: int,
    out_h: int,
    presenter_name: str,
    presenter_role: str,
    background_video_path: Path | None,
    headline: str,
    offer_badge: str,
    cta_text: str,
    feature_pills: list[str] | None,
    spoken_script: str,
    nb3_visual_pack: str = "auto",
    locale: str = "en",
) -> dict[str, Any]:
    """
    4-Scene Commercial Director (NB3-Enhanced default):
      Scene 1 (0-28%): Full-bleed presenter + SG logo + hook badge + sliding kinetic lower-third
      Scene 2 (28-56%): NB3 Native RGBA 3D Parallax stage (or moving B-roll) + rounded cameo + 3 staggered pills
      Scene 3 (56-79%): Live NB3->Omni 1.2 Flash 1080p hero B-roll + top-left rounded cameo (or full-bleed closer + proof card)
      Scene 4 (79-100%, 2.4-3.6s): NB3 Pure-Vector Layered SVG localized end-card (EN/DE/ES/FR) + pointer glide & click ripple
    """
    pack_norm = (nb3_visual_pack or "auto").strip().lower()
    locale_norm = (locale or "en").strip().lower()
    nb3_enabled = pack_norm in {"auto", "nb3_enhanced", "nb3", "true", "on"}
    nb3_features_used: list[str] = []

    creative = _resolve_commercial_creative(
        spoken_script,
        presenter_name,
        presenter_role,
        headline=headline,
        offer_badge=offer_badge,
        cta_text=cta_text,
        feature_pills=feature_pills,
    )
    assets = _render_commercial_overlays(tmp_dir, out_w, out_h, creative)

    # Exact frame-locked timeline split
    if total_frames >= int(round(6.0 * FPS)):
        s4_vis = max(int(round(2.4 * FPS)), min(int(round(3.6 * FPS)), int(round(0.21 * total_frames))))
        k12, k23, k34 = 6, 6, 7
    else:
        s4_vis = max(4, min(total_frames // 3, int(round(0.24 * total_frames))))
        k12 = max(1, min(4, total_frames // 16))
        k23 = max(1, min(4, total_frames // 16))
        k34 = max(1, min(4, total_frames // 14))

    rem = total_frames - s4_vis
    s1_vis = max(4, int(round(rem * (28.0 / 79.0))))
    s2_vis = max(4, int(round(rem * (28.0 / 79.0))))
    s3_vis = max(2, rem - s1_vis - s2_vis)

    t12 = s1_vis
    t23 = s1_vis + s2_vis
    t34 = s1_vis + s2_vis + s3_vis

    n1 = s1_vis + k12
    n2 = s2_vis + k23
    n3 = s3_vis + k34
    n4 = s4_vis

    top_scrim = ensure_smooth_scrim_png(tmp_dir / "scrim_top.png", width=out_w, height=150, max_alpha=0.45)
    # Invert top scrim vertically so dark edge is at top
    with Image.open(top_scrim) as ts:
        ts.transpose(Image.Transpose.FLIP_TOP_BOTTOM).save(top_scrim, format="PNG")
    bot_scrim = ensure_smooth_scrim_png(tmp_dir / "scrim_bot.png", width=out_w, height=260, max_alpha=0.62)

    # --- Scene 1 ---
    scene1_mp4 = tmp_dir / "scene1.mp4"
    lt = assets["lower_third"]
    lp = assets["logo_pill"]
    hb = assets["hook_badge"]
    lt_x_expr = f"if(lt(t,0.57),{lt['x']}-140*pow(max(0,1-(t-0.12)/0.45),2),{lt['x']})"
    s1_fc_str = ";".join(
        [
            f"[0:v]tpad=stop=30:stop_mode=clone,trim=start_frame=0:end_frame={n1},setpts=N/({FPS}*TB),"
            f"vignette=angle=PI/4.8:mode=forward:eval=init,format=yuv420p[base]",
            "[1:v]format=rgba[tscrim]",
            "[2:v]format=rgba[bscrim]",
            "[3:v]format=rgba[lpic]",
            "[4:v]format=rgba[hpic]",
            "[5:v]format=rgba[ltpic]",
            "[base][tscrim]overlay=0:0:shortest=0[v1]",
            f"[v1][bscrim]overlay=0:{out_h - 260}:shortest=0[v2]",
            f"[v2][lpic]overlay={lp['x']}:{lp['y']}:shortest=0[v3]",
            f"[v3][hpic]overlay={hb['x']}:{hb['y']}:shortest=0[v4]",
            f"[v4][ltpic]overlay=x='{lt_x_expr}':y={lt['y']}:enable='gte(t,0.12)':shortest=0,format=yuv420p[outv]",
        ]
    )
    subprocess.check_call(
        [
            "ffmpeg",
            "-y",
            "-v",
            "error",
            "-i",
            str(presenter_stream),
            "-i",
            str(top_scrim),
            "-i",
            str(bot_scrim),
            "-i",
            str(lp["path"]),
            "-i",
            str(hb["path"]),
            "-i",
            str(lt["path"]),
            "-filter_complex",
            s1_fc_str,
            "-map",
            "[outv]",
            "-an",
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            "13",
            "-pix_fmt",
            "yuv420p",
            str(scene1_mp4),
        ]
    )

    # --- Scene 2 (NB3 Native RGBA 3D Parallax Stage or Moving B-Roll + Rounded Cameo + 3 Staggered Pills) ---
    broll_mp4: Path | None = None
    if nb3_enabled and background_video_path is None:
        broll_mp4 = _build_nb3_rgba_parallax_broll(tmp_dir, out_w, out_h, n2)
        if broll_mp4 is not None:
            nb3_features_used.append("nb3_rgba_3d_parallax")
    if broll_mp4 is None:
        broll_mp4 = _build_broll_segment(tmp_dir, out_w, out_h, n2, background_video_path)
    scene2_mp4 = tmp_dir / "scene2.mp4"
    cam = assets["cameo"]
    hdr2 = assets["s2_header"]
    pills = assets["pills"]
    d2 = n2 / float(FPS)
    p_times = [
        min(0.18, round(d2 * 0.08, 3)),
        min(0.85, round(d2 * 0.32, 3)),
        min(1.50, round(d2 * 0.54, 3)),
    ]
    s2_lines = [
        f"[0:v]trim=start_frame=0:end_frame={n2},setpts=N/({FPS}*TB),"
        f"drawbox=x=0:y=0:w={out_w}:h={out_h}:color=#061812@0.34:t=fill,"
        f"vignette=angle=PI/4.2:mode=forward:eval=init,format=yuv420p[bg]",
        f"[1:v]tpad=stop=30:stop_mode=clone,trim=start_frame={t12}:end_frame={t12 + n2},setpts=N/({FPS}*TB),"
        f"scale={cam['w']}:{cam['h']}:force_original_aspect_ratio=increase,"
        f"crop={cam['w']}:{cam['h']}:(iw-ow)/2:(ih-oh)*0.22,format=rgba[cam_rgb]",
        "[2:v]format=gray[cam_a]",
        "[cam_rgb][cam_a]alphamerge[cam_rnd]",
        "[3:v]format=rgba[cam_sh]",
        "[4:v]format=rgba[cam_rim]",
        "[5:v]format=rgba[hdr2]",
        f"[bg][cam_sh]overlay={cam['x'] - cam['pad']}:{cam['y'] - cam['pad']}:shortest=0[s2a]",
        f"[s2a][cam_rnd]overlay={cam['x']}:{cam['y']}:shortest=0[s2b]",
        f"[s2b][cam_rim]overlay={cam['x'] - cam['pad']}:{cam['y'] - cam['pad']}:shortest=0[s2c]",
        f"[s2c][hdr2]overlay={hdr2['x']}:{hdr2['y']}:shortest=0[s2_base]",
    ]
    cur_lbl = "s2_base"
    s2_inputs = [
        "-i",
        str(broll_mp4),
        "-i",
        str(presenter_stream),
        "-i",
        str(cam["alpha"]),
        "-i",
        str(cam["shadow"]),
        "-i",
        str(cam["rim"]),
        "-i",
        str(hdr2["path"]),
    ]
    for pi, pill_info in enumerate(pills):
        in_idx = 6 + pi
        s2_inputs += ["-i", str(pill_info["path"])]
        t_on = p_times[pi]
        px = pill_info["x"]
        py = pill_info["y"]
        px_expr = f"if(lt(t,{t_on + 0.25:.3f}),{px}-42*pow(max(0,1-(t-{t_on:.3f})/0.25),2),{px})"
        next_lbl = f"s2_p{pi}"
        s2_lines.append(f"[{in_idx}:v]format=rgba[p{pi}]")
        s2_lines.append(
            f"[{cur_lbl}][p{pi}]overlay=x='{px_expr}':y={py}:enable='gte(t,{t_on:.3f})':shortest=0[{next_lbl}]"
        )
        cur_lbl = next_lbl
    s2_lines.append(f"[{cur_lbl}]format=yuv420p[outv]")
    subprocess.check_call(
        [
            "ffmpeg",
            "-y",
            "-v",
            "error",
            *s2_inputs,
            "-filter_complex",
            ";".join(s2_lines),
            "-map",
            "[outv]",
            "-an",
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            "13",
            "-pix_fmt",
            "yuv420p",
            str(scene2_mp4),
        ]
    )

    # --- Scene 3 (NB3->Omni 1.2 Flash 1080p Hero B-Roll + Top-Left Cameo, or Full-Bleed Closer + Proof Card) ---
    scene3_mp4 = tmp_dir / "scene3.mp4"
    pr = assets["proof_card"]
    s3_y_expr = f"if(lt(t,0.45),{pr['y']}+48*pow(max(0,1-(t-0.10)/0.35),2),{pr['y']})"
    if nb3_enabled and NB3_OMNI_HERO_MP4.is_file():
        nb3_features_used.append("nb3_to_omni12_hero_broll")
        c3_w, c3_h = (420, 236) if out_w >= out_h else (360, 480)
        c3_x, c3_y = (56, 56) if out_w >= out_h else (56, 92)
        c3_alpha = tmp_dir / "s3_cam_alpha.png"
        c3_rim = tmp_dir / "s3_cam_rim.png"
        al_im = Image.new("L", (c3_w, c3_h), 0)
        ImageDraw.Draw(al_im).rounded_rectangle([0, 0, c3_w - 1, c3_h - 1], radius=22, fill=255)
        al_im.save(c3_alpha, format="PNG")
        rim_im = Image.new("RGBA", (c3_w + 16, c3_h + 16), (0, 0, 0, 0))
        ImageDraw.Draw(rim_im).rounded_rectangle([6, 6, c3_w + 9, c3_h + 9], radius=24, outline=(148, 200, 76, 235), width=3)
        rim_im.save(c3_rim, format="PNG")
        d3 = n3 / float(FPS)
        s3_fc_str = ";".join(
            [
                f"[0:v]fps={FPS}:round=near,scale={out_w}:{out_h}:force_original_aspect_ratio=increase,"
                f"crop={out_w}:{out_h},setsar=1,trim=start_frame=0:end_frame={n3},setpts=N/({FPS}*TB),format=yuv420p[hero]",
                f"[1:v]tpad=stop=30:stop_mode=clone,trim=start_frame={t23}:end_frame={t23 + n3},setpts=N/({FPS}*TB),"
                f"scale={c3_w}:{c3_h}:force_original_aspect_ratio=increase,crop={c3_w}:{c3_h}:(iw-ow)/2:(ih-oh)*0.20,format=rgba[cam_rgb]",
                "[2:v]format=gray[cam_a]",
                "[cam_rgb][cam_a]alphamerge[cam_rnd]",
                "[3:v]format=rgba[cam_rim]",
                "[4:v]format=rgba[lpic]",
                "[5:v]format=rgba[ppic]",
                f"[hero][cam_rnd]overlay={c3_x}:{c3_y}:shortest=0[v1]",
                f"[v1][cam_rim]overlay={c3_x - 8}:{c3_y - 8}:shortest=0[v2]",
                f"[v2][lpic]overlay={out_w - lp['w'] - 56}:{lp['y']}:shortest=0[v3]",
                f"[v3][ppic]overlay=x=56:y='{s3_y_expr}':enable='gte(t,0.10)':shortest=0,format=yuv420p[outv]",
            ]
        )
        subprocess.check_call(
            [
                "ffmpeg",
                "-y",
                "-v",
                "error",
                "-stream_loop",
                "-1",
                "-t",
                f"{d3 + 1.0:.3f}",
                "-i",
                str(NB3_OMNI_HERO_MP4),
                "-i",
                str(presenter_stream),
                "-i",
                str(c3_alpha),
                "-i",
                str(c3_rim),
                "-i",
                str(lp["path"]),
                "-i",
                str(pr["path"]),
                "-filter_complex",
                s3_fc_str,
                "-map",
                "[outv]",
                "-an",
                "-c:v",
                "libx264",
                "-preset",
                "veryfast",
                "-crf",
                "13",
                "-pix_fmt",
                "yuv420p",
                str(scene3_mp4),
            ]
        )
    else:
        s3_fc_str = ";".join(
            [
                f"[0:v]tpad=stop=30:stop_mode=clone,trim=start_frame={t23}:end_frame={t23 + n3},setpts=N/({FPS}*TB),"
                f"vignette=angle=PI/4.8:mode=forward:eval=init,format=yuv420p[base]",
                "[1:v]format=rgba[tscrim]",
                "[2:v]format=rgba[lpic]",
                "[3:v]format=rgba[ppic]",
                "[base][tscrim]overlay=0:0:shortest=0[v1]",
                f"[v1][lpic]overlay={lp['x']}:{lp['y']}:shortest=0[v2]",
                f"[v2][ppic]overlay=x={pr['x']}:y='{s3_y_expr}':enable='gte(t,0.10)':shortest=0,format=yuv420p[outv]",
            ]
        )
        subprocess.check_call(
            [
                "ffmpeg",
                "-y",
                "-v",
                "error",
                "-i",
                str(presenter_stream),
                "-i",
                str(top_scrim),
                "-i",
                str(lp["path"]),
                "-i",
                str(pr["path"]),
                "-filter_complex",
                s3_fc_str,
                "-map",
                "[outv]",
                "-an",
                "-c:v",
                "libx264",
                "-preset",
                "veryfast",
                "-crf",
                "13",
                "-pix_fmt",
                "yuv420p",
                str(scene3_mp4),
            ]
        )

    # --- Scene 4 (NB3 Pure-Vector Layered SVG End-Card or Branded Blur + Pointer Glide & Click Ripple) ---
    scene4_mp4 = tmp_dir / "scene4.mp4"
    d4 = n4 / float(FPS)
    glide_t0 = max(0.25, round(d4 - 1.25, 3))
    click_t = max(glide_t0 + 0.55, round(d4 - 0.52, 3))
    lk = assets["cta_lockup"]
    btn_n = assets["cta_btn_normal"]
    btn_p = assets["cta_btn_pressed"]
    cur_a = assets["cursor"]
    rips = assets["ripples"]
    cx_expr = (
        f"if(lt(t,{click_t:.3f}),"
        f"{cur_a['target_x']}+({cur_a['start_x'] - cur_a['target_x']})*pow(max(0,1-(t-{glide_t0:.3f})/{click_t - glide_t0:.3f}),2),"
        f"{cur_a['target_x']})"
    )
    cy_expr = (
        f"if(lt(t,{click_t:.3f}),"
        f"{cur_a['target_y']}+({cur_a['start_y'] - cur_a['target_y']})*pow(max(0,1-(t-{glide_t0:.3f})/{click_t - glide_t0:.3f}),2),"
        f"{cur_a['target_y']})"
    )

    svg_card_png: Path | None = None
    svg_swap_ms: float | None = None
    if nb3_enabled and NB3_ENDCARD_SVG.is_file() and out_w >= out_h:
        try:
            from app.genai_media_engines import localize_nb3_svg_card

            loc_sub = {
                "en": "Up to 40% faster TTFB with 99.99% uptime SLA",
                "de": "Bis zu 40% schnellere TTFB mit 99,99% Uptime-SLA",
                "es": "Hasta un 40% menos TTFB y 99,99% de uptime SLA",
                "fr": "TTFB 40% plus rapide avec SLA 99,99% garanti",
            }.get(locale_norm, "Up to 40% faster TTFB with 99.99% uptime SLA")
            svg_res = localize_nb3_svg_card(
                NB3_ENDCARD_SVG,
                headline=creative["headline"],
                subtitle=loc_sub,
                cta_text=creative["cta_text"],
                badge_text=creative["offer_badge"],
                out_svg_path=tmp_dir / "s4_localized.svg",
                out_png_path=tmp_dir / "s4_localized.png",
                width=out_w,
                height=out_h,
            )
            if svg_res.get("ok") and Path(svg_res["png_path"]).is_file():
                svg_card_png = Path(svg_res["png_path"])
                svg_swap_ms = svg_res.get("xml_swap_ms")
                nb3_features_used.append(f"nb3_layered_svg_{locale_norm}")
        except Exception:
            svg_card_png = None

    if svg_card_png is not None:
        # Target SVG CTA button center (~960, 742 on 1920x1080) for pointer glide & click ripple
        svg_tx, svg_ty = int(out_w * 0.50), int(out_h * 0.688)
        svg_sx, svg_sy = svg_tx + 240, svg_ty + 170
        s4_cx = (
            f"if(lt(t,{click_t:.3f}),"
            f"{svg_tx}+({svg_sx - svg_tx})*pow(max(0,1-(t-{glide_t0:.3f})/{click_t - glide_t0:.3f}),2),"
            f"{svg_tx})"
        )
        s4_cy = (
            f"if(lt(t,{click_t:.3f}),"
            f"{svg_ty}+({svg_sy - svg_ty})*pow(max(0,1-(t-{glide_t0:.3f})/{click_t - glide_t0:.3f}),2),"
            f"{svg_ty})"
        )
        s4_lines = [
            f"[0:v]fps={FPS},trim=start_frame=0:end_frame={n4},setpts=N/({FPS}*TB),format=yuv420p[svgbg]",
            "[1:v]format=rgba[cur]",
            "[2:v]format=rgba[rip1]",
            "[3:v]format=rgba[rip2]",
            "[4:v]format=rgba[rip3]",
            f"[svgbg][rip1]overlay=x='{svg_tx}-w/2':y='{svg_ty}-h/2':enable='between(t,{click_t:.3f},{click_t + 0.10:.3f})':shortest=0[v1]",
            f"[v1][rip2]overlay=x='{svg_tx}-w/2':y='{svg_ty}-h/2':enable='between(t,{click_t + 0.10:.3f},{click_t + 0.21:.3f})':shortest=0[v2]",
            f"[v2][rip3]overlay=x='{svg_tx}-w/2':y='{svg_ty}-h/2':enable='between(t,{click_t + 0.21:.3f},{click_t + 0.34:.3f})':shortest=0[v3]",
            f"[v3][cur]overlay=x='{s4_cx}':y='{s4_cy}':enable='gte(t,{glide_t0:.3f})':shortest=0,format=yuv420p[outv]",
        ]
        subprocess.check_call(
            [
                "ffmpeg",
                "-y",
                "-v",
                "error",
                "-loop",
                "1",
                "-t",
                f"{d4 + 0.6:.3f}",
                "-i",
                str(svg_card_png),
                "-i",
                str(cur_a["path"]),
                "-i",
                str(rips[0]["path"]),
                "-i",
                str(rips[1]["path"]),
                "-i",
                str(rips[2]["path"]),
                "-filter_complex",
                ";".join(s4_lines),
                "-map",
                "[outv]",
                "-an",
                "-c:v",
                "libx264",
                "-preset",
                "veryfast",
                "-crf",
                "13",
                "-pix_fmt",
                "yuv420p",
                str(scene4_mp4),
            ]
        )
    else:
        s4_lines = [
            f"[0:v]tpad=stop=30:stop_mode=clone,trim=start_frame={t34}:end_frame={t34 + n4},setpts=N/({FPS}*TB),"
            f"scale={max(160, out_w // 6)}:{max(160, out_h // 6)}:flags=bilinear,gblur=sigma=4,"
            f"scale={out_w}:{out_h}:flags=bilinear,format=yuv420p[blur_bg]",
            "[1:v]format=rgba[rad]",
            "[2:v]format=rgba[lck]",
            "[3:v]format=rgba[btnn]",
            "[4:v]format=rgba[btnp]",
            "[5:v]format=rgba[cur]",
            "[6:v]format=rgba[rip1]",
            "[7:v]format=rgba[rip2]",
            "[8:v]format=rgba[rip3]",
            "[blur_bg][rad]overlay=0:0:shortest=0[v1]",
            f"[v1][lck]overlay={lk['x']}:{lk['y']}:shortest=0[v2]",
            f"[v2][btnn]overlay={btn_n['x']}:{btn_n['y']}:enable='not(between(t,{click_t:.3f},{click_t + 0.16:.3f}))':shortest=0[v3]",
            f"[v3][btnp]overlay={btn_p['x']}:{btn_p['y']}:enable='between(t,{click_t:.3f},{click_t + 0.16:.3f})':shortest=0[v4]",
            f"[v4][rip1]overlay={rips[0]['x']}:{rips[0]['y']}:enable='between(t,{click_t:.3f},{click_t + 0.10:.3f})':shortest=0[v5]",
            f"[v5][rip2]overlay={rips[1]['x']}:{rips[1]['y']}:enable='between(t,{click_t + 0.10:.3f},{click_t + 0.21:.3f})':shortest=0[v6]",
            f"[v6][rip3]overlay={rips[2]['x']}:{rips[2]['y']}:enable='between(t,{click_t + 0.21:.3f},{click_t + 0.34:.3f})':shortest=0[v7]",
            f"[v7][cur]overlay=x='{cx_expr}':y='{cy_expr}':enable='gte(t,{glide_t0:.3f})':shortest=0,format=yuv420p[outv]",
        ]
        subprocess.check_call(
            [
                "ffmpeg",
                "-y",
                "-v",
                "error",
                "-i",
                str(presenter_stream),
                "-i",
                str(assets["cta_bg"]),
                "-i",
                str(lk["path"]),
                "-i",
                str(btn_n["path"]),
                "-i",
                str(btn_p["path"]),
                "-i",
                str(cur_a["path"]),
                "-i",
                str(rips[0]["path"]),
                "-i",
                str(rips[1]["path"]),
                "-i",
                str(rips[2]["path"]),
                "-filter_complex",
                ";".join(s4_lines),
                "-map",
                "[outv]",
                "-an",
                "-c:v",
                "libx264",
                "-preset",
                "veryfast",
                "-crf",
                "13",
                "-pix_fmt",
                "yuv420p",
                str(scene4_mp4),
            ]
        )

    # --- Final xfade Multi-Beat Assembly + Master Audio Mux ---
    mux_fc_str = ";".join(
        [
            f"[0:v]setpts=PTS-STARTPTS,settb=1/{FPS}[s1]",
            f"[1:v]setpts=PTS-STARTPTS,settb=1/{FPS}[s2]",
            f"[2:v]setpts=PTS-STARTPTS,settb=1/{FPS}[s3]",
            f"[3:v]setpts=PTS-STARTPTS,settb=1/{FPS}[s4]",
            f"[s1][s2]xfade=transition=smoothleft:duration={k12 / float(FPS):.6f}:offset={t12 / float(FPS):.6f}[v01]",
            f"[v01][s3]xfade=transition=fade:duration={k23 / float(FPS):.6f}:offset={t23 / float(FPS):.6f}[v012]",
            f"[v012][s4]xfade=transition=fade:duration={k34 / float(FPS):.6f}:offset={t34 / float(FPS):.6f},"
            f"trim=start_frame=0:end_frame={total_frames},setpts=N/({FPS}*TB),format=yuv420p[outv]",
        ]
    )
    subprocess.check_call(
        [
            "ffmpeg",
            "-y",
            "-v",
            "error",
            "-i",
            str(scene1_mp4),
            "-i",
            str(scene2_mp4),
            "-i",
            str(scene3_mp4),
            "-i",
            str(scene4_mp4),
            "-i",
            str(master_audio_path),
            "-filter_complex",
            mux_fc_str,
            "-map",
            "[outv]",
            "-map",
            "4:a:0",
            "-c:v",
            "libx264",
            "-preset",
            "medium",
            "-crf",
            "18",
            "-profile:v",
            "high",
            "-level",
            "4.1",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            "-shortest",
            "-movflags",
            "+faststart",
            str(out_mp4),
        ]
    )
    return {
        "commercial_scenes": 4,
        "headline": creative["headline"],
        "offer_badge": creative["offer_badge"],
        "cta_text": creative["cta_text"],
        "feature_pills": creative["feature_pills"],
        "scene_frames": [s1_vis, s2_vis, s3_vis, s4_vis],
        "nb3_visual_pack": "nb3_enhanced" if nb3_features_used else "standard",
        "nb3_features_used": nb3_features_used,
        "locale": locale_norm,
        "svg_swap_ms": svg_swap_ms,
    }


def composite_presenter_video(
    beat_clips: list[tuple[Path, int]],
    master_audio_path: str | Path,
    output_mp4_path: str | Path,
    *,
    presenter_name: str,
    presenter_role: str = "",
    layout: str = "marketing_commercial",
    aspect_ratio: str = "16:9",
    slide_image_path: Path | None = None,
    background_video_path: Path | None = None,
    headline: str = "",
    offer_badge: str = "",
    cta_text: str = "",
    feature_pills: list[str] | None = None,
    spoken_script: str = "",
    nb3_visual_pack: str = "auto",
    locale: str = "en",
) -> dict[str, Any]:
    """
    Assembles frame-locked 24fps beat clips into 1080p `marketing_commercial` (4-scene ad spot),
    `split_screen_meet`, `fullscreen`, or `pip_overlay` broadcast video muxed with the two-pass
    -16 LUFS master audio track.
    """
    if not beat_clips:
        raise ValueError("At least one rendered beat clip is required")

    out_mp4 = Path(output_mp4_path)
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    ar = aspect_ratio if aspect_ratio in {"16:9", "9:16"} else "16:9"
    layout_norm = (layout or "marketing_commercial").strip().lower()
    if layout_norm not in {"marketing_commercial", "split_screen_meet", "fullscreen", "pip_overlay"}:
        layout_norm = "marketing_commercial"
    if layout_norm == "split_screen_meet":
        out_w, out_h = 1920, 1080
    elif ar == "9:16":
        out_w, out_h = 1080, 1920
    else:
        out_w, out_h = 1920, 1080

    font_path = _resolve_font_path()
    font_opt = f"fontfile='{font_path}':" if font_path else ""
    safe_name = _drawtext_escape(presenter_name or "CloudHost Spokesperson")
    safe_role = _drawtext_escape(presenter_role or "CloudHost Team")

    commercial_meta: dict[str, Any] = {}
    with tempfile.TemporaryDirectory(prefix="brand_comp_") as tmp:
        tmp_dir = Path(tmp)
        beat_frames = sum(max(1, nf) for _, nf in beat_clips)
        audio_dur = _ffprobe_duration(master_audio_path) if Path(master_audio_path).is_file() else 0.0
        extra_tail_frames = max(0, int(round(audio_dur * FPS)) - beat_frames)
        total_frames = beat_frames + extra_tail_frames
        total_dur = total_frames / float(FPS)

        # 1. Single-pass frame-exact concat of all presenter beat clips (+ hold tail for CTA swell if longer)
        presenter_stream = tmp_dir / "presenter_stream.mp4"
        cmd_concat = ["ffmpeg", "-y", "-v", "error"]
        fc_parts: list[str] = []
        tile_w, tile_h = (
            (477, 270)
            if layout_norm == "split_screen_meet"
            else ((420, 236) if layout_norm == "pip_overlay" else (out_w, out_h))
        )
        for idx, (clip_p, nf) in enumerate(beat_clips):
            cmd_concat += ["-i", str(clip_p)]
            fc_parts.append(
                f"[{idx}:v]fps={FPS}:round=near,tpad=stop=30:stop_mode=clone,"
                f"trim=start_frame=0:end_frame={nf},setpts=N/({FPS}*TB),"
                f"scale={tile_w}:{tile_h}:force_original_aspect_ratio=increase,"
                f"crop={tile_w}:{tile_h},setsar=1,format=yuv420p,settb=1/{FPS}[v{idx}]"
            )
        concat_inputs = "".join(f"[v{i}]" for i in range(len(beat_clips)))
        if extra_tail_frames > 0:
            fc_parts.append(
                f"{concat_inputs}concat=n={len(beat_clips)}:v=1:a=0,"
                f"tpad=stop={extra_tail_frames + 4}:stop_mode=clone,"
                f"trim=start_frame=0:end_frame={total_frames},setpts=N/({FPS}*TB)[pres]"
            )
        else:
            fc_parts.append(f"{concat_inputs}concat=n={len(beat_clips)}:v=1:a=0[pres]")
        cmd_concat += [
            "-filter_complex",
            ";".join(fc_parts),
            "-map",
            "[pres]",
            "-an",
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            "13",
            "-pix_fmt",
            "yuv420p",
            str(presenter_stream),
        ]
        subprocess.check_call(cmd_concat)

        # 2. Composite selected layout + smooth per-pixel scrim PNG + master audio
        if layout_norm == "marketing_commercial":
            commercial_meta = _composite_marketing_commercial(
                tmp_dir,
                presenter_stream,
                master_audio_path,
                out_mp4,
                total_frames=total_frames,
                out_w=out_w,
                out_h=out_h,
                presenter_name=presenter_name,
                presenter_role=presenter_role,
                background_video_path=background_video_path,
                headline=headline,
                offer_badge=offer_badge,
                cta_text=cta_text,
                feature_pills=feature_pills,
                spoken_script=spoken_script,
                nb3_visual_pack=nb3_visual_pack,
                locale=locale,
            )
        elif layout_norm == "split_screen_meet":
            scrim_png = ensure_smooth_scrim_png(tmp_dir / "scrim_meet.png", width=477, height=42, max_alpha=0.48)
            slide_src = slide_image_path or background_video_path
            if slide_src is None or not slide_src.is_file():
                for fallback_cand in (
                    ASSETS_DIR / "brand_tech_2026_cloud_bento.png",
                    MEDIA_DIR / "brand_ref_img_4_monoline_pills.png",
                    ASSETS_DIR / "brand_tech_2026_hero.png",
                ):
                    if fallback_cand.is_file():
                        slide_src = fallback_cand
                        break

            cmd_comp = ["ffmpeg", "-y", "-v", "error"]
            if slide_src and slide_src.is_file():
                is_img = slide_src.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp"}
                if is_img:
                    cmd_comp += ["-loop", "1", "-t", f"{total_dur + 1.0:.4f}", "-i", str(slide_src)]
                else:
                    cmd_comp += ["-stream_loop", "-1", "-t", f"{total_dur + 1.0:.4f}", "-i", str(slide_src)]
            else:
                cmd_comp += ["-f", "lavfi", "-i", f"color=c=#0B231C:s=1440x810:r={FPS}:d={total_dur + 1.0:.4f}"]

            cmd_comp += ["-i", str(presenter_stream), "-i", str(scrim_png), "-i", str(master_audio_path)]

            # Left 75% #111111 + 1440x810 slide at (0,135), 3px #000000 divider (1440..1442),
            # Right 25% #000000 sidebar + 477x270 tile at (1443, 405) + 42px smooth scrim + 18px white label
            fc = (
                f"color=c=#000000:s=1920x1080:r={FPS}:d={total_dur + 1.0:.4f},settb=1/{FPS},"
                f"drawbox=x=0:y=0:w=1440:h=1080:color=#111111:t=fill,"
                f"drawbox=x=1440:y=0:w=3:h=1080:color=#000000:t=fill[bg];"
                f"[0:v]fps={FPS}:round=near,scale=1440:810:force_original_aspect_ratio=decrease,"
                f"pad=1440:810:(ow-iw)/2:(oh-ih)/2:color=#111111,setsar=1,format=yuv420p,settb=1/{FPS}[slide];"
                f"[1:v]setpts=PTS-STARTPTS,settb=1/{FPS}[tile_raw];"
                f"[2:v]format=rgba[scrim];"
                f"[tile_raw][scrim]overlay=0:228:shortest=0,"
                f"drawtext={font_opt}text='{safe_name}':fontcolor=white@0.96:fontsize=18:"
                f"x=14:y=h-25:shadowcolor=black@0.65:shadowx=0:shadowy=1[tile];"
                f"[bg][slide]overlay=0:135:shortest=1[stage];"
                f"[stage][tile]overlay=1443:405:shortest=1,"
                f"trim=start_frame=0:end_frame={total_frames},setpts=N/({FPS}*TB),format=yuv420p[outv]"
            )
            cmd_comp += [
                "-filter_complex",
                fc,
                "-map",
                "[outv]",
                "-map",
                "3:a:0",
                "-c:v",
                "libx264",
                "-preset",
                "medium",
                "-crf",
                "18",
                "-profile:v",
                "high",
                "-level",
                "4.1",
                "-pix_fmt",
                "yuv420p",
                "-c:a",
                "aac",
                "-b:a",
                "192k",
                "-shortest",
                "-movflags",
                "+faststart",
                str(out_mp4),
            ]
            subprocess.check_call(cmd_comp)

        elif layout_norm == "pip_overlay":
            scrim_png = ensure_smooth_scrim_png(tmp_dir / "scrim_pip.png", width=420, height=38, max_alpha=0.52)
            bg_src = background_video_path or slide_image_path
            if bg_src is None or not bg_src.is_file():
                for fallback_cand in (
                    ASSETS_DIR / "brand_studio_native_produced_1080p.mp4",
                    ASSETS_DIR / "brand_tech_2026_cloud_bento.png",
                    MEDIA_DIR / "brand_ref_img_4_monoline_pills.png",
                ):
                    if fallback_cand.is_file():
                        bg_src = fallback_cand
                        break

            cmd_comp = ["ffmpeg", "-y", "-v", "error"]
            if bg_src and bg_src.is_file():
                is_img = bg_src.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp"}
                if is_img:
                    cmd_comp += ["-loop", "1", "-t", f"{total_dur + 1.0:.4f}", "-i", str(bg_src)]
                else:
                    cmd_comp += ["-stream_loop", "-1", "-t", f"{total_dur + 1.0:.4f}", "-i", str(bg_src)]
            else:
                cmd_comp += ["-f", "lavfi", "-i", f"color=c=#0B231C:s={out_w}x{out_h}:r={FPS}:d={total_dur + 1.0:.4f}"]

            cmd_comp += ["-i", str(presenter_stream), "-i", str(scrim_png), "-i", str(master_audio_path)]
            pip_x = out_w - 420 - 32
            pip_y = out_h - 236 - 32
            fc = (
                f"[0:v]fps={FPS}:round=near,scale={out_w}:{out_h}:force_original_aspect_ratio=increase,"
                f"crop={out_w}:{out_h},setsar=1,format=yuv420p,settb=1/{FPS}[bg];"
                f"[1:v]setpts=PTS-STARTPTS,settb=1/{FPS}[tile_raw];"
                f"[2:v]format=rgba[scrim];"
                f"[tile_raw][scrim]overlay=0:{236 - 38}:shortest=0,"
                f"drawbox=x=0:y=0:w=420:h=236:color=#94C84C@0.85:t=2,"
                f"drawtext={font_opt}text='{safe_name}':fontcolor=white@0.96:fontsize=16:"
                f"x=12:y=h-24:shadowcolor=black@0.7:shadowx=0:shadowy=1[tile];"
                f"[bg][tile]overlay={pip_x}:{pip_y}:shortest=1,"
                f"trim=start_frame=0:end_frame={total_frames},setpts=N/({FPS}*TB),format=yuv420p[outv]"
            )
            cmd_comp += [
                "-filter_complex",
                fc,
                "-map",
                "[outv]",
                "-map",
                "3:a:0",
                "-c:v",
                "libx264",
                "-preset",
                "medium",
                "-crf",
                "18",
                "-profile:v",
                "high",
                "-level",
                "4.1",
                "-pix_fmt",
                "yuv420p",
                "-c:a",
                "aac",
                "-b:a",
                "192k",
                "-shortest",
                "-movflags",
                "+faststart",
                str(out_mp4),
            ]
            subprocess.check_call(cmd_comp)

        else:  # fullscreen
            scrim_png = ensure_smooth_scrim_png(tmp_dir / "scrim_full.png", width=out_w, height=130, max_alpha=0.58)
            fc = (
                f"[0:v]setpts=PTS-STARTPTS,settb=1/{FPS}[pres];"
                f"[1:v]format=rgba[scrim];"
                f"[pres][scrim]overlay=0:{out_h - 130}:shortest=0,"
                f"drawbox=x=44:y={out_h - 92}:w=4:h=48:color=#94C84C:t=fill,"
                f"drawtext={font_opt}text='{safe_name}':fontcolor=white@0.98:fontsize=28:"
                f"x=60:y={out_h - 92}:shadowcolor=black@0.75:shadowx=0:shadowy=2,"
                f"drawtext={font_opt}text='{safe_role}':fontcolor=#a7f3d0@0.95:fontsize=18:"
                f"x=60:y={out_h - 58}:shadowcolor=black@0.75:shadowx=0:shadowy=1,"
                f"trim=start_frame=0:end_frame={total_frames},setpts=N/({FPS}*TB),format=yuv420p[outv]"
            )
            subprocess.check_call(
                [
                    "ffmpeg",
                    "-y",
                    "-v",
                    "error",
                    "-i",
                    str(presenter_stream),
                    "-i",
                    str(scrim_png),
                    "-i",
                    str(master_audio_path),
                    "-filter_complex",
                    fc,
                    "-map",
                    "[outv]",
                    "-map",
                    "2:a:0",
                    "-c:v",
                    "libx264",
                    "-preset",
                    "medium",
                    "-crf",
                    "18",
                    "-profile:v",
                    "high",
                    "-level",
                    "4.1",
                    "-pix_fmt",
                    "yuv420p",
                    "-c:a",
                    "aac",
                    "-b:a",
                    "192k",
                    "-shortest",
                    "-movflags",
                    "+faststart",
                    str(out_mp4),
                ]
            )

    probe = _ffprobe_video_info(out_mp4)
    return {
        "mp4_path": str(out_mp4),
        "layout": layout_norm,
        "aspect_ratio": ar,
        "width": probe["width"],
        "height": probe["height"],
        "duration_sec": probe["duration_sec"],
        "nb_frames": probe["nb_frames"],
        "has_audio": probe["has_audio"],
        **commercial_meta,
    }


def generate_presenter_video(
    *,
    presenter_id: str,
    script: str,
    layout: str = "marketing_commercial",
    aspect_ratio: str = "16:9",
    slide_image_url: str | None = None,
    background_video_url: str | None = None,
    voice_engine: str = "auto",
    video_engine: str = "auto",
    consent_confirmed: bool = False,
    style: str = "",
    headline: str = "",
    offer_badge: str = "",
    cta_text: str = "",
    feature_pills: list[str] | None = None,
    music_bed: str = "auto",
    nb3_visual_pack: str = "auto",
    locale: str = "en",
    use_studio_backdrop: bool = False,
    output_basename: str | None = None,
    presenters_dir: str | Path | None = None,
    media_dir: str | Path | None = None,
    client: Any = None,
) -> dict[str, Any]:
    """
    End-to-end presenter synthesis pipeline:
    consent check -> voice clone -> -16 LUFS broadcast master (isolated speech + optional ducked music)
    -> beat prep (-20.5 dBFS on clean voice only) -> lip-sync beat rendering -> 1080p multi-layout composite.
    """
    if not consent_confirmed:
        raise ValueError("Explicit voice and likeness consent confirmation is required")
    clean_script = (script or "").strip()
    if not clean_script:
        raise ValueError("Script text is required")

    store = PresenterStore(presenters_dir=presenters_dir)
    profile = store.get_presenter(presenter_id)
    portrait_path = Path(profile["portrait_path"])
    voice_ref_path = Path(profile["voice_ref_path"])

    target_media_dir = Path(media_dir or MEDIA_DIR).resolve()
    target_media_dir.mkdir(parents=True, exist_ok=True)
    run_hash = hashlib.sha1(f"{presenter_id}:{clean_script}:{layout}:{time.time()}".encode()).hexdigest()[:8]
    stem = re.sub(r"[^A-Za-z0-9_-]+", "_", (output_basename or f"presenter_{presenter_id}_{run_hash}")).strip("_")
    final_mp4 = target_media_dir / f"{stem}.mp4"
    final_wav = target_media_dir / f"{stem}.wav"

    telemetry_broker.emit(
        "presenter_studio",
        f"Starting AI Presenter render for {profile['name']} ({layout}, {aspect_ratio})",
        state="RUNNING",
        progress_pct=8,
        stage="presenter_voice_clone",
        model=voice_engine,
    )

    try:
        with tempfile.TemporaryDirectory(prefix="brand_pres_run_") as tmp:
            tmp_dir = Path(tmp)
            active_portrait_path = portrait_path
            studio_backdrop_meta: dict[str, Any] = {"upgraded": False}
            if use_studio_backdrop:
                upgraded_portrait = tmp_dir / "portrait_nb3_studio.png"
                studio_backdrop_meta = upgrade_presenter_studio_backdrop(
                    portrait_path,
                    output_path=upgraded_portrait,
                )
                if studio_backdrop_meta.get("upgraded") and upgraded_portrait.is_file():
                    active_portrait_path = upgraded_portrait
            raw_voice_wav = tmp_dir / "cloned_raw.wav"
            voice_only_wav = tmp_dir / "voice_only_norm.wav"
            master_m4a = tmp_dir / "master_norm.m4a"

            # 1. Clone voice
            voice_res = clone_presenter_voice(
                clean_script,
                voice_ref_path,
                output_wav_path=raw_voice_wav,
                voice_engine=voice_engine,
                style=style,
                client=client,
            )
            telemetry_broker.emit(
                "presenter_studio",
                f"Cloned speaker voice via {voice_res['voice_engine_used']} ({voice_res['duration_sec']:.2f}s)",
                state="RUNNING",
                progress_pct=28,
                stage="presenter_audio_master",
                model=str(voice_res["model_used"]),
            )

            # 2. Master broadcast audio (save isolated voice_only_wav for Omni 1.2 Flash before ducked music mix!)
            master_res = master_presenter_audio(
                raw_voice_wav,
                master_m4a,
                out_wav_path=final_wav,
                voice_only_wav_path=voice_only_wav,
                music_bed=music_bed,
                layout=layout,
            )

            # 3. Beat splitting & input-only -20.5 dBFS headroom normalization strictly on isolated voice WAV
            beats = prepare_lipsync_beats(voice_only_wav, tmp_dir / "beats")
            telemetry_broker.emit(
                "presenter_studio",
                f"Prepared {len(beats)} lip-sync beat(s) (-20.5 dBFS isolated speech)",
                state="RUNNING",
                progress_pct=40,
                stage="presenter_lipsync",
                model=video_engine,
            )

            # 4. Render each lip-synced beat locked to cumulative 24fps frame budget
            beat_clips: list[tuple[Path, int]] = []
            video_engines_used: list[str] = []
            video_models_used: list[str] = []
            video_errors: list[dict[str, Any]] = []
            cum_s = 0.0
            cum_f = 0
            for idx, b in enumerate(beats):
                cum_s += float(b["slot_dur_sec"])
                tgt_f = int(round(cum_s * FPS))
                nframes = max(1, tgt_f - cum_f)
                cum_f = tgt_f

                beat_mp4 = tmp_dir / "beats" / f"{b['id']}.mp4"
                b["spoken_hint"] = clean_script
                b_res = render_lipsync_beat(
                    b,
                    active_portrait_path,
                    beat_mp4,
                    nframes=nframes,
                    aspect_ratio=aspect_ratio,
                    video_engine=video_engine,
                    presenter_role=f"CloudHost {profile.get('role') or 'Presenter'}",
                    client=client,
                )
                beat_clips.append((beat_mp4, nframes))
                video_engines_used.append(str(b_res["video_engine_used"]))
                video_models_used.append(str(b_res["model_used"]))
                if b_res.get("errors"):
                    video_errors.append({"beat_id": b["id"], "errors": b_res["errors"]})

                pct = 40 + int(round(42 * (idx + 1) / max(len(beats), 1)))
                telemetry_broker.emit(
                    "presenter_studio",
                    f"Rendered lip-sync beat {idx + 1}/{len(beats)} via {b_res['video_engine_used']} ({nframes}f)",
                    state="RUNNING",
                    progress_pct=pct,
                    stage="presenter_lipsync",
                    model=str(b_res["model_used"]),
                )

            # 5. Composite 1080p broadcast layout + mux master audio (with ducked Lyria 3 music if active)
            telemetry_broker.emit(
                "presenter_studio",
                f"Compositing 1080p {layout} broadcast video (-16 LUFS master, music={master_res['music_bed_used']})",
                state="RUNNING",
                progress_pct=88,
                stage="presenter_composite",
                model=video_models_used[0] if video_models_used else video_engine,
            )
            slide_p = _resolve_optional_media_ref(slide_image_url)
            bg_p = _resolve_optional_media_ref(background_video_url)
            comp_res = composite_presenter_video(
                beat_clips,
                master_m4a,
                final_mp4,
                presenter_name=profile["name"],
                presenter_role=profile.get("role") or "",
                layout=layout,
                aspect_ratio=aspect_ratio,
                slide_image_path=slide_p,
                background_video_path=bg_p,
                headline=headline,
                offer_badge=offer_badge,
                cta_text=cta_text,
                feature_pills=feature_pills,
                spoken_script=clean_script,
                nb3_visual_pack=nb3_visual_pack,
                locale=locale,
            )

        primary_v_engine = video_engines_used[0] if video_engines_used else "deterministic"
        primary_v_model = video_models_used[0] if video_models_used else "ffmpeg"
        telemetry_broker.emit(
            "presenter_studio",
            f"Completed {final_mp4.name} ({comp_res['duration_sec']:.2f}s, {master_res['integrated_lufs']:.1f} LUFS)",
            state="COMPLETED",
            progress_pct=100,
            stage="presenter_done",
            model=f"{voice_res['model_used']} + {primary_v_model}",
        )
        return {
            "status": "success",
            "presenter_id": presenter_id,
            "presenter_name": profile["name"],
            "presenter_role": profile.get("role") or "",
            "portrait_url": profile["portrait_url"],
            "video_url": f"/media/{final_mp4.name}",
            "audio_url": f"/media/{final_wav.name}",
            "video_filename": final_mp4.name,
            "audio_filename": final_wav.name,
            "layout": comp_res["layout"],
            "aspect_ratio": comp_res["aspect_ratio"],
            "width": comp_res["width"],
            "height": comp_res["height"],
            "duration_sec": comp_res["duration_sec"],
            "nb_frames": comp_res["nb_frames"],
            "beat_count": len(beats),
            "voice_engine_used": voice_res["voice_engine_used"],
            "voice_model_used": voice_res["model_used"],
            "video_engine_used": primary_v_engine,
            "video_model_used": primary_v_model,
            "audio_lufs": master_res["integrated_lufs"],
            "audio_true_peak_dbtp": master_res["true_peak_dbtp"],
            "music_bed_used": master_res["music_bed_used"],
            "commercial_scenes": comp_res.get("commercial_scenes", 1),
            "headline": comp_res.get("headline", ""),
            "offer_badge": comp_res.get("offer_badge", ""),
            "cta_text": comp_res.get("cta_text", ""),
            "feature_pills": comp_res.get("feature_pills", []),
            "nb3_visual_pack": comp_res.get("nb3_visual_pack", "standard"),
            "nb3_features_used": comp_res.get("nb3_features_used", []),
            "locale": comp_res.get("locale", locale),
            "svg_swap_ms": comp_res.get("svg_swap_ms"),
            "studio_backdrop_upgraded": bool(studio_backdrop_meta.get("upgraded")),
            "studio_backdrop_engine": studio_backdrop_meta.get("engine"),
            "voice_errors": voice_res.get("errors") or [],
            "video_errors": video_errors,
        }
    except Exception as exc:
        telemetry_broker.emit(
            "presenter_studio",
            f"Presenter generation failed: {exc}",
            state="ERROR",
            progress_pct=0,
            stage="presenter_error",
        )
        raise
