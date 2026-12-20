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

"""Automatic default-where-required Omni 1.2 Flash frozen-audio lip-sync engine.

Role:
    Native Lip-Sync Detection, Frozen-Audio DSP Preparation, and Omni 1.2 Flash Video
    Generation Engine (`app/lipsync_engine.py`) for AI Marketing Studio.

Purpose:
    1. Automatically classifies storyboard beats (`should_enable_lipsync`) so talking
       presenter/founder/UGC shots default to frame-accurate Omni 1.2 Flash lip-sync while
       product macros, datacenters, UI wireframes, and logo end-cards stay on standard
       video generation (`mode` in `{"auto", "always", "off"}`).
    2. Prepares frame-exact `24 fps` (`1000` samples/frame @ `24 kHz` mono PCM16)
       master-aligned and Omni-normalized (`-20.5 dBFS` active speech RMS,
       `<= -3.5 dBTP` peak, soft-sibilant-safe `< -40 dBFS` >=160ms digital silence
       gating with `15ms` ramps) WAV tracks (`prepare_frozen_audio_wav`).
    3. Builds `gemini-omni-1.2-flash` `frozen_audio` JSON payloads with dynamic speech onset
       and closing sealed-lips timing (`build_lipsync_video_request`), invokes the
       `generate` CLI with automatic `INPUT_SPEECH_SAFETY` non-branded retry, and
       resamples from `start_frame=0` (`30 fps`, BT.709, `yuv420p`) with `48 kHz`
       stereo AAC aligned master audio muxed directly into the beat MP4
       (`generate_lipsynced_beat_video`).

How It Is Used:
    - Imported by `app/dag_runner.py` inside `handle_omni_video_beat` for live beats.
    - Verified via `uv run pytest tests/unit/test_lipsync_default_pipeline.py`.
"""

from __future__ import annotations

import array
import json
import math
import os
import re
import shutil
import subprocess
import tempfile
import wave
from pathlib import Path
from typing import Any, Callable

from PIL import Image, ImageChops, ImageFilter, ImageStat

from app.model_router import get_lipsync_model

SAMPLE_RATE_HZ = 24000
OMNI_FPS = 24
SAMPLES_PER_24FPS_FRAME = SAMPLE_RATE_HZ // OMNI_FPS  # 1000 samples / frame
MAX_OMNI_DURATION_SEC = 11.5
MAX_OMNI_SAMPLES = int(round(MAX_OMNI_DURATION_SEC * SAMPLE_RATE_HZ))  # 276,000 samples
MAX_VOICE_REF_DURATION_SEC = 28.0
IDEAL_VOICE_REF_MIN_SEC = 20.0
IDEAL_VOICE_REF_MAX_SEC = 28.0
DEFAULT_LIPSYNC_GENERATE_BIN = os.environ.get("AMS_MEDIA_GENERATE_BIN", "").strip()
RPC_TTS_MODEL = "models/gemini-3.8-flash-tts"
RPC_GATEWAY_TARGET = os.environ.get(
    "AMS_TTS_RPC_TARGET", "generativelanguage.googleapis.com:443"
).strip()
RPC_GENERATE_METHOD = (
    "google.ai.generativelanguage.v1beta.GenerativeService.GenerateContent"
)

_TALKING_PRESENTER_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("presenter", re.compile(r"\bpresenter\b", re.I)),
    ("spokesperson", re.compile(r"\bspokesperson\b", re.I)),
    ("talking", re.compile(r"\btalking\b", re.I)),
    ("speaks", re.compile(r"\bspeaks\b", re.I)),
    ("speaking", re.compile(r"\bspeaking\b", re.I)),
    ("direct to camera", re.compile(r"\bdirect[\s-]+to[\s-]+camera\b", re.I)),
    ("to camera", re.compile(r"\bto\s+camera\b", re.I)),
    ("at camera", re.compile(r"\bat\s+camera\b", re.I)),
    ("into camera", re.compile(r"\binto\s+(?:the\s+)?camera\b", re.I)),
    ("founder", re.compile(r"\bfounder\b", re.I)),
    ("host", re.compile(r"\bhost\b", re.I)),
    ("owner", re.compile(r"\bowner\b", re.I)),
    ("barista", re.compile(r"\bbarista\b", re.I)),
    ("creator", re.compile(r"\bcreator\b", re.I)),
    ("narrator", re.compile(r"\bnarrator\b", re.I)),
    ("interview", re.compile(r"\binterview\b", re.I)),
    ("avatar", re.compile(r"\bavatar\b", re.I)),
    ("testimonial", re.compile(r"\btestimonial\b", re.I)),
    ("face-to-camera", re.compile(r"\bface[\s-]+to[\s-]+camera\b", re.I)),
    ("podcast", re.compile(r"\bpodcast\b", re.I)),
    ("ugc", re.compile(r"\bugc\b", re.I)),
    ("vlog", re.compile(r"\bvlog\b", re.I)),
    ("explaining on camera", re.compile(r"\bexplaining\s+on\s+camera\b", re.I)),
    ("addresses camera", re.compile(r"\baddresses\s+(?:the\s+)?camera\b", re.I)),
    ("looks at camera and says", re.compile(r"\blooks\s+at\s+(?:the\s+)?camera\s+and\s+says\b", re.I)),
)

_EXPLICIT_SPEAKING_VERBS: frozenset[str] = frozenset(
    {
        "talking",
        "speaks",
        "speaking",
        "direct to camera",
        "to camera",
        "at camera",
        "into camera",
        "face-to-camera",
        "explaining on camera",
        "addresses camera",
        "looks at camera and says",
    }
)

_NON_TALKING_OVERRIDE_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("product only", re.compile(r"\bproduct[\s-]+only\b", re.I)),
    ("no face", re.compile(r"\bno\s+face\b", re.I)),
    ("hands-only", re.compile(r"\bhands[\s-]+only\b", re.I)),
    ("screen capture", re.compile(r"\bscreen[\s-]+capture\b", re.I)),
    ("ui walkthrough", re.compile(r"\bui\s+walkthrough\b", re.I)),
    ("browser wireframe", re.compile(r"\bbrowser\s+wireframe\b", re.I)),
    ("datacenter", re.compile(r"\bdata\s*center\b", re.I)),
    ("server room", re.compile(r"\bserver\s+room\b", re.I)),
    ("atrium", re.compile(r"\batrium\b", re.I)),
    ("end-card", re.compile(r"\bend[\s-]?card\b", re.I)),
    ("logo lockup", re.compile(r"\blogo\s+lockup\b", re.I)),
    ("text only", re.compile(r"\btext[\s-]+only\b", re.I)),
    ("b-roll", re.compile(r"\bb[\s-]?roll\b", re.I)),
    ("unfolded", re.compile(r"\bunfolded\b", re.I)),
    ("studio plinth", re.compile(r"\bstudio\s+plinth\b", re.I)),
)

_KNOWN_BRAND_TERMS: tuple[str, ...] = (
    "CloudHost",
    "SiteBuilder",
    "EdgeCache",
    "WooCommerce",
    "WordPress",
    "Google Cloud",
    "AI Marketing Studio",
    "Google",
    "Gemini",
    "Vertex AI",
    "Vertex",
    "Nano Banana",
    "Omni 1.2 Flash",
    "Omni 1.2",
    "Veo",
    "Lyria",
    "Shopify",
    "Stripe",
    "Salesforce",
    "HubSpot",
    "Cloudflare",
    "Amazon",
    "AWS",
    "Azure",
    "Microsoft",
    "Apple",
    "Meta",
    "TikTok",
    "YouTube",
    "Instagram",
    "Pixel",
    "iPhone",
    "Android",
    "NVMe",
)


def normalize_lipsync_mode(mode: str | None) -> str:
    """Normalizes lip-sync mode strings into 'auto', 'always', or 'off'."""
    raw = str(mode or "auto").strip().lower()
    if raw in {"always", "on", "true", "yes", "1"}:
        return "always"
    if raw in {"off", "false", "none", "no", "0", "disabled"}:
        return "off"
    return "auto"


def should_enable_lipsync(
    prompt: str,
    *,
    title: str = "",
    caption: str = "",
    mode: str = "auto",
) -> dict[str, Any]:
    """Determines whether a beat should use Omni 1.2 Flash frozen-audio lip-sync."""
    norm_mode = normalize_lipsync_mode(mode)
    if norm_mode == "off":
        return {
            "enabled": False,
            "mode": "off",
            "reason": "explicitly_disabled",
            "matched_cues": [],
        }
    if norm_mode == "always":
        return {
            "enabled": True,
            "mode": "always",
            "reason": "explicitly_enabled",
            "matched_cues": ["explicit_always"],
        }

    prompt_clean = (prompt or "").strip()
    title_clean = (title or "").strip()
    caption_clean = (caption or "").strip()
    if not (caption_clean or prompt_clean or title_clean):
        return {
            "enabled": False,
            "mode": "auto",
            "reason": "no_spoken_copy",
            "matched_cues": [],
        }

    scene_text = f"{title_clean}\n{prompt_clean}"
    matched_talking = [
        label for label, pat in _TALKING_PRESENTER_PATTERNS if pat.search(scene_text)
    ]
    matched_overrides = [
        label for label, pat in _NON_TALKING_OVERRIDE_PATTERNS if pat.search(scene_text)
    ]

    if not matched_talking:
        return {
            "enabled": False,
            "mode": "auto",
            "reason": "no_talking_presenter_cue",
            "matched_cues": [],
        }

    has_explicit_speaking = any(c in _EXPLICIT_SPEAKING_VERBS for c in matched_talking)
    if matched_overrides and not has_explicit_speaking:
        return {
            "enabled": False,
            "mode": "auto",
            "reason": f"suppressed_visual_only:{','.join(matched_overrides[:3])}",
            "matched_cues": matched_talking,
        }

    return {
        "enabled": True,
        "mode": "auto",
        "reason": f"matched_talking_cues:{','.join(matched_talking[:4])}",
        "matched_cues": matched_talking,
    }


def _strip_file_scheme(path_str: str) -> str:
    raw = str(path_str or "").strip()
    if raw.startswith("file://"):
        raw = raw[len("file://") :]
    return raw


def _read_audio_as_24k_mono_i16(src_wav: str) -> array.array:
    """Loads any audio file as 24 kHz mono signed 16-bit PCM samples."""
    src_path = Path(src_wav)
    if not src_path.is_file():
        raise FileNotFoundError(f"Dry TTS audio not found: {src_wav}")

    try:
        with wave.open(str(src_path), "rb") as wf:
            if (
                wf.getframerate() == SAMPLE_RATE_HZ
                and wf.getnchannels() == 1
                and wf.getsampwidth() == 2
                and wf.getcomptype() == "NONE"
            ):
                s = array.array("h")
                s.frombytes(wf.readframes(wf.getnframes()))
                return s
    except (wave.Error, EOFError, OSError):
        # Non-WAV or compressed audio; decode to 24kHz mono PCM16 via ffmpeg below.
        s = array.array("h")

    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("ffmpeg not found on PATH to convert dry TTS audio to 24kHz mono PCM16")
    raw_bytes = subprocess.check_output(
        [
            ffmpeg,
            "-v",
            "error",
            "-i",
            str(src_path),
            "-ar",
            str(SAMPLE_RATE_HZ),
            "-ac",
            "1",
            "-f",
            "s16le",
            "-",
        ],
        timeout=30,
    )
    samples = array.array("h")
    samples.frombytes(raw_bytes)
    return samples


def _write_wav_24k_mono_i16(path: str | Path, samples: array.array) -> None:
    out_p = Path(path)
    out_p.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(out_p), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(SAMPLE_RATE_HZ)
        wf.writeframes(samples.tobytes())


def _window_rms_dbfs(samples: array.array, step: int) -> list[float]:
    win_db: list[float] = []
    n = len(samples)
    for i in range(0, n, step):
        seg = samples[i : min(n, i + step)]
        if not seg:
            continue
        rms = math.sqrt(sum(x * x for x in seg) / float(len(seg))) / 32768.0
        win_db.append(20.0 * math.log10(max(rms, 1e-7)))
    return win_db


def _measure_active_rms_and_peak(
    samples: array.array, *, active_thresh_dbfs: float = -38.0
) -> tuple[float, float]:
    step = SAMPLE_RATE_HZ // 100  # 10ms = 240 samples
    n = len(samples)
    if n == 0:
        return -140.0, -140.0
    act_sq = 0.0
    act_cnt = 0
    for i in range(0, n, step):
        seg = samples[i : min(n, i + step)]
        if not seg:
            continue
        sq = sum(x * x for x in seg)
        r = math.sqrt(sq / float(len(seg))) / 32768.0
        if 20.0 * math.log10(max(r, 1e-7)) > active_thresh_dbfs:
            act_sq += sq
            act_cnt += len(seg)
    if act_cnt > 0:
        act_rms = math.sqrt(act_sq / float(act_cnt)) / 32768.0
    else:
        act_rms = math.sqrt(sum(x * x for x in samples) / float(n)) / 32768.0
    peak = max(abs(x) for x in samples) / 32768.0
    return (
        20.0 * math.log10(max(act_rms, 1e-7)),
        20.0 * math.log10(max(peak, 1e-7)),
    )


def prepare_frozen_audio_wav(
    dry_tts_wav: str,
    *,
    out_aligned_master_wav: str,
    out_frozen_omni_wav: str,
    lead_silence_sec: float = 0.36,
    trail_silence_sec: float = 0.52,
    target_active_dbfs: float = -20.5,
    max_peak_dbfs: float = -3.5,
) -> dict[str, Any]:
    """Prepares 24fps-locked master & normalized/silence-gated Omni 1.2 Flash frozen_audio WAVs."""
    raw_samples = _read_audio_as_24k_mono_i16(dry_tts_wav)
    step = SAMPLE_RATE_HZ // 100  # 10ms = 240 samples

    # 1. Trim leading/trailing dead silence (< -42 dBFS) preserving 60ms sibilant margin
    win_db = _window_rms_dbfs(raw_samples, step)
    active_win_indices = [idx for idx, db in enumerate(win_db) if db >= -42.0]
    margin_samples = int(round(0.060 * SAMPLE_RATE_HZ))  # 60ms = 1440 samples
    if active_win_indices:
        trim_i0 = max(0, active_win_indices[0] * step - margin_samples)
        trim_i1 = min(len(raw_samples), (active_win_indices[-1] + 1) * step + margin_samples)
        trimmed = array.array("h", raw_samples[trim_i0:trim_i1])
    else:
        trimmed = array.array("h", raw_samples)

    # 2. Apply 20ms fade-in and 40ms fade-out on the trimmed speech region
    fade_in_n = min(int(round(0.020 * SAMPLE_RATE_HZ)), len(trimmed))
    for k in range(fade_in_n):
        trimmed[k] = int(round(trimmed[k] * (k / float(max(1, fade_in_n)))))
    fade_out_n = min(int(round(0.040 * SAMPLE_RATE_HZ)), len(trimmed))
    for k in range(fade_out_n):
        idx = len(trimmed) - fade_out_n + k
        trimmed[idx] = int(round(trimmed[idx] * (1.0 - (k + 1) / float(max(1, fade_out_n)))))

    # 3. Pad exact lead_silence_sec + trail_silence_sec
    lead_n = max(0, int(round(float(lead_silence_sec) * SAMPLE_RATE_HZ)))
    trail_n = max(0, int(round(float(trail_silence_sec) * SAMPLE_RATE_HZ)))
    aligned = array.array("h", [0] * lead_n)
    aligned.extend(trimmed)
    aligned.extend([0] * trail_n)

    # 4. Snap exact length to 24 fps frame multiple (1000 samples/frame @ 24 kHz), clamp <= 11.5s
    if len(aligned) > MAX_OMNI_SAMPLES:
        aligned = array.array("h", aligned[:MAX_OMNI_SAMPLES])
        clamp_fade = min(int(round(0.040 * SAMPLE_RATE_HZ)), len(aligned))
        for k in range(clamp_fade):
            idx = len(aligned) - clamp_fade + k
            aligned[idx] = int(round(aligned[idx] * (1.0 - (k + 1) / float(max(1, clamp_fade)))))
        target_samples = MAX_OMNI_SAMPLES
    else:
        nframes_needed = max(1, int(math.ceil(len(aligned) / float(SAMPLES_PER_24FPS_FRAME))))
        target_samples = min(MAX_OMNI_SAMPLES, nframes_needed * SAMPLES_PER_24FPS_FRAME)
        if target_samples > len(aligned):
            aligned.extend([0] * (target_samples - len(aligned)))
        elif target_samples < len(aligned):
            aligned = array.array("h", aligned[:target_samples])

    nframes_24fps = len(aligned) // SAMPLES_PER_24FPS_FRAME
    dur_sec = nframes_24fps / float(OMNI_FPS)

    # 5. Write untouched natural-dynamics aligned master WAV
    _write_wav_24k_mono_i16(out_aligned_master_wav, aligned)

    # 6. Build Omni 1.2 Flash input-only normalized + soft-sibilant-safe silence-gated WAV
    n = len(aligned)
    act_rms_db, peak_db = _measure_active_rms_and_peak(aligned, active_thresh_dbfs=-38.0)
    act_rms_lin = 10.0 ** (act_rms_db / 20.0)
    peak_lin = 10.0 ** (peak_db / 20.0)
    if act_rms_lin > 1e-6 and peak_lin > 1e-6:
        target_rms_lin = 10.0 ** (float(target_active_dbfs) / 20.0)
        max_peak_lin = 10.0 ** (float(max_peak_dbfs) / 20.0)
        gain = min(target_rms_lin / act_rms_lin, max_peak_lin / peak_lin)
    else:
        gain = 1.0

    # Evaluate silence gate (< -40 dBFS contiguous spans >= 160ms) on gain-scaled windows
    scaled_win_db: list[float] = []
    for i in range(0, n, step):
        seg = aligned[i : min(n, i + step)]
        if not seg:
            continue
        rms = (math.sqrt(sum(x * x for x in seg) / float(len(seg))) * gain) / 32768.0
        scaled_win_db.append(20.0 * math.log10(max(rms, 1e-7)))

    sil_flags = [db < -40.0 for db in scaled_win_db]
    gated_spans_samples: list[tuple[int, int]] = []
    run_st: int | None = None
    for idx, is_sil in enumerate(sil_flags + [False]):
        if is_sil and run_st is None:
            run_st = idx
        elif not is_sil and run_st is not None:
            if idx - run_st >= 16:  # >= 160ms
                s0 = run_st * step
                s1 = min(n, idx * step)
                gated_spans_samples.append((s0, s1))
            run_st = None

    ramp_samples = int(round(0.015 * SAMPLE_RATE_HZ))  # 15ms = 360 samples
    mask = [1.0] * n
    for s0, s1 in gated_spans_samples:
        for i in range(s0, s1):
            mask[i] = 0.0
        # Ramp down over 15ms entering silence (preserves trailing sibilants)
        if s0 > 0:
            r_end = min(s1, s0 + ramp_samples)
            r_len = max(1, r_end - s0)
            for i in range(s0, r_end):
                mask[i] = 1.0 - ((i - s0 + 1) / float(r_len))
        # Ramp up over 15ms exiting silence into speech
        if s1 < n:
            r_start = max(s0, s1 - ramp_samples)
            r_len = max(1, s1 - r_start)
            for i in range(r_start, s1):
                up_val = (i - r_start) / float(r_len)
                mask[i] = max(mask[i], up_val)

    frozen_out = array.array("h", [0] * n)
    for i in range(n):
        val = int(round(aligned[i] * gain * mask[i]))
        frozen_out[i] = max(-32767, min(32767, val))

    _write_wav_24k_mono_i16(out_frozen_omni_wav, frozen_out)

    # 7. Measure speech bounds and final levels on frozen WAV
    frozen_win_db = _window_rms_dbfs(frozen_out, step)
    lead_s = float(lead_silence_sec)
    speech_end_s = max(lead_s, dur_sec - float(trail_silence_sec))
    for idx, db in enumerate(frozen_win_db):
        if db > -35.0:
            lead_s = (idx * step) / float(SAMPLE_RATE_HZ)
            break
    for idx in range(len(frozen_win_db) - 1, -1, -1):
        if frozen_win_db[idx] > -38.0:
            speech_end_s = min(dur_sec, ((idx + 1) * step) / float(SAMPLE_RATE_HZ))
            break
    trail_s = max(0.0, dur_sec - speech_end_s)
    out_act_rms_db, out_peak_db = _measure_active_rms_and_peak(
        frozen_out, active_thresh_dbfs=-38.0
    )

    return {
        "ok": True,
        "aligned_master_wav": str(out_aligned_master_wav),
        "frozen_omni_wav": str(out_frozen_omni_wav),
        "duration_sec": round(dur_sec, 4),
        "nframes_24fps": nframes_24fps,
        "sample_count": n,
        "sample_rate": SAMPLE_RATE_HZ,
        "lead_s": round(lead_s, 3),
        "speech_end_s": round(speech_end_s, 3),
        "trail_s": round(trail_s, 3),
        "active_rms_dbfs": round(out_act_rms_db, 2),
        "peak_dbfs": round(out_peak_db, 2),
    }


def _strip_brand_and_product_nouns(text: str) -> str:
    """Strips brand/product names, URLs, and quoted ad copy for safety-filter resilience."""
    cleaned = str(text or "")
    # Remove quoted speech lines and URLs/domains
    cleaned = re.sub(r'["“”][^"“”]{1,160}["“”]', "", cleaned)
    cleaned = re.sub(r"'[^']{2,160}'", "", cleaned)
    cleaned = re.sub(r"https?://\S+", "", cleaned, flags=re.I)
    cleaned = re.sub(r"\b[\w-]+\.(?:com|ai|io|net|org|co|dev|app)\b", "", cleaned, flags=re.I)
    cleaned = re.sub(r"[®™©]", "", cleaned)
    # Remove known cloud/SaaS/commerce brand nouns
    for term in _KNOWN_BRAND_TERMS:
        cleaned = re.sub(rf"\b{re.escape(term)}\b", "", cleaned, flags=re.I)
    # Remove CamelCase/PascalCase brand identifiers (e.g. AcmePro, CloudBoost, SpeedBlitz)
    cleaned = re.sub(r"\b[A-Z][a-z]+[A-Z][A-Za-z0-9]*\b", "", cleaned)
    # Remove trailing "for <Proper Noun>" brand callouts
    cleaned = re.sub(r"\b(?:for|about|promoting|featuring)\s+[A-Z][A-Za-z0-9]*(?:\s+[A-Z][A-Za-z0-9]*)*", "", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" ,.;:-")
    return cleaned or "friendly presenter in a warm modern studio"


def build_lipsync_video_request(
    *,
    prompt: str,
    first_frame_jpg: str,
    frozen_audio_wav: str,
    lead_s: float,
    speech_end_s: float,
    duration_sec: float,
    aspect_ratio: str = "16:9",
    model_name: str | None = None,
    clean_non_branded: bool = False,
    spokesperson_profile: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Builds a gemini-omni-1.2-flash frozen_audio lip-sync JSON request payload."""
    img_path = _strip_file_scheme(first_frame_jpg)
    aud_path = _strip_file_scheme(frozen_audio_wav)
    resolved_model = (model_name or get_lipsync_model()).strip() or "gemini-omni-1.2-flash"
    lead_val = max(0.0, float(lead_s))
    end_val = max(lead_val, min(float(duration_sec), float(speech_end_s)))
    dur_val = max(end_val, float(duration_sec))
    is_vertical = str(aspect_ratio).strip() == "9:16"
    framing_note = (
        "Keep the speaker centered horizontally inside the central vertical band for clean 9:16 framing. "
        if is_vertical
        else ""
    )

    profile = spokesperson_profile if isinstance(spokesperson_profile, dict) else {}
    posture_raw = str(profile.get("posture") or "seated").strip().lower()
    posture = "standing" if posture_raw == "standing" else "seated"
    eyewear_enabled = bool(profile.get("eyewear_enabled", False))
    eyewear_clause = (
        " Preserve the presenter's exact observed eyewear frame geometry and natural reflections with zero distortion."
        if eyewear_enabled
        else ""
    )
    spokesperson_motion_clause = (
        f"Natural {posture} posture with subtle organic torso micro-movement (zero camera-axis rocking), "
        "composed attentive expression throughout speech with zero mid-sentence smiles or theatrical grins, "
        "natural conversational head micro-nods, natural eye-blink rhythm (zero cut-frame blinks), "
        "natural 5-finger anatomy with hands resting calmly down at the sides out of frame during lead silence "
        "and returning calmly down out of frame at least 0.6s before the end."
        f"{eyewear_clause}"
    )

    if clean_non_branded:
        safe_scene = _strip_brand_and_product_nouns(prompt)
        prompt_txt = (
            f"Natural warm live-action shot of the exact person in the reference frame ({safe_scene}), "
            "preserving 100% of their exact facial features, hair, wardrobe, and locked background. "
            f"{framing_note}"
            "They speak directly and clearly to the camera with frame-accurate lip, tongue, and jaw "
            "articulation matching frozen_audio: holding a calm relaxed closed-lip expression "
            f"during the opening pause (0.00s to {lead_val:.2f}s), articulating crisply from "
            f"{lead_val:.2f}s with zero frozen-mouth delay through {end_val:.2f}s, and immediately "
            "closing their lips into a calm, composed closed-lip expression (eyes naturally open looking "
            f"calmly at camera, zero silent mouthing or jaw twitching) from {end_val:.2f}s through {dur_val:.2f}s. "
            f"{spokesperson_motion_clause} 100% locked camera framing, zero baked-in captions, zero text, "
            "zero subtitles, zero watermarks."
        )
    else:
        scene_desc = re.sub(r"\s+", " ", (prompt or "presenter speaking to camera").strip())
        prompt_txt = (
            "Natural warm commercial live-action shot of the exact presenter in the reference frame "
            "(preserving 100% of their exact facial features, hair, wardrobe, and locked environment; "
            f"scene direction: {scene_desc}) speaking directly and clearly to the camera in a confident, "
            f"composed modern delivery. {framing_note}"
            "Their lip, tongue, and jaw movements match the frozen_audio track with frame-accurate precision. "
            f"EXACT SPEECH TIMING: Speech begins crisply at {lead_val:.2f}s and ends cleanly at "
            f"{end_val:.2f}s. During the opening silence (0.00s to {lead_val:.2f}s), keep lips "
            "calmly sealed with zero premature jaw movement, then open crisply on the first syllable "
            f"at {lead_val:.2f}s with ZERO frozen-mouth delay. "
            f"CRITICAL CLOSING SILENCE ({end_val:.2f}s to {dur_val:.2f}s): As soon as the final spoken "
            f"syllable finishes at {end_val:.2f}s, immediately seal lips calmly into a relaxed composed "
            "closed-lip expression (eyes naturally open looking calmly at camera, zero silent mouthing "
            f"or jaw twitching) through the final frame at {dur_val:.2f}s. "
            f"POSTURE & HANDS: {spokesperson_motion_clause} "
            "The camera framing, angle, lighting, and background remain 100% locked. "
            "ZERO baked-in captions, ZERO text overlays, ZERO graphics, ZERO watermarks.\n"
            "Important instruction for visual description: Output strictly a single visual description "
            "entry at timestamp 00:00.000 covering the entire video duration (do not generate any "
            "subsequent timestamps). In that 00:00.000 visual description, explicitly describe the exact "
            f"speaker maintaining frame-accurate lip-sync to frozen_audio starting at {lead_val:.2f}s, "
            f"composed delivery with zero mid-sentence smiles, hands resting down out of frame, natural "
            f"5-finger anatomy, and sealed lips with eyes naturally open from {end_val:.2f}s to "
            f"{dur_val:.2f}s with zero baked-in text or watermarks."
        )

    return {
        "model": resolved_model,
        "contents": [
            {
                "role": "user",
                "parts": [
                    {
                        "inline_data": {
                            "mime_type": "image/jpeg",
                            "data": img_path,
                        },
                        "asset_metadata": {"label": "first_frame"},
                    },
                    {
                        "inline_data": {
                            "mime_type": "audio/wav",
                            "data": aud_path,
                        },
                        "asset_metadata": {"label": "frozen_audio"},
                    },
                    {"text": prompt_txt},
                ],
            }
        ],
        "generation_config": {
            "response_modalities": ["TEXT", "VIDEO", "AUDIO"],
            "video_config": {
                "aspect_ratio": "16:9",
                "resolution": "RESOLUTION_RES720",
            },
        },
    }


def resolve_lipsync_generate_bin(generate_bin: str | None = None) -> str | None:
    """Resolves the Omni 1.2 Flash `generate` CLI binary path or returns None if unavailable."""
    if generate_bin is not None:
        candidate = str(generate_bin).strip()
        if candidate and os.path.isfile(candidate) and os.access(candidate, os.X_OK):
            return candidate
        return None
    env_val = os.environ.get("AMS_LIPSYNC_GENERATE_BIN")
    if env_val is not None:
        candidate = env_val.strip()
        if candidate and os.path.isfile(candidate) and os.access(candidate, os.X_OK):
            return candidate
        return None
    if (
        DEFAULT_LIPSYNC_GENERATE_BIN
        and os.path.isfile(DEFAULT_LIPSYNC_GENERATE_BIN)
        and os.access(DEFAULT_LIPSYNC_GENERATE_BIN, os.X_OK)
    ):
        return DEFAULT_LIPSYNC_GENERATE_BIN
    return shutil.which("generate")


def _prepare_first_frame_1280x720_jpg(
    first_frame_path: str,
    dst_jpg: Path,
    *,
    aspect_ratio: str = "16:9",
) -> None:
    """Converts first_frame_path to a 1280x720 JPG suitable for Omni 1.2 Flash frozen_audio input."""
    dst_jpg.parent.mkdir(parents=True, exist_ok=True)
    is_vertical = str(aspect_ratio).strip() == "9:16"
    with Image.open(first_frame_path) as im:
        rgb = im.convert("RGB")
        src_w, src_h = rgb.size
        target_w, target_h = 1280, 720
        if is_vertical and src_h > src_w:
            # Pillarbox portrait frame cleanly at full 720p height so center 9:16 output crop is 1:1
            scale = target_h / float(src_h)
            fit_w = max(2, min(target_w, int(round(src_w * scale))))
            resized = rgb.resize((fit_w, target_h), Image.Resampling.LANCZOS)
            canvas = Image.new("RGB", (target_w, target_h), (11, 17, 32))
            canvas.paste(resized, ((target_w - fit_w) // 2, 0))
            canvas.save(dst_jpg, format="JPEG", quality=95)
        else:
            # Cover-resize and center-crop cleanly to 1280x720
            scale = max(target_w / float(src_w), target_h / float(src_h))
            new_w = max(target_w, int(round(src_w * scale)))
            new_h = max(target_h, int(round(src_h * scale)))
            resized = rgb.resize((new_w, new_h), Image.Resampling.LANCZOS)
            left = (new_w - target_w) // 2
            top = (new_h - target_h) // 2
            cropped = resized.crop((left, top, left + target_w, top + target_h))
            cropped.save(dst_jpg, format="JPEG", quality=95)


def generate_lipsynced_beat_video(
    *,
    prompt: str,
    first_frame_path: str,
    dry_tts_wav: str,
    output_path: str,
    aspect_ratio: str = "16:9",
    work_dir: str | None = None,
    generate_bin: str | None = None,
    run_cmd_fn: Callable[..., Any] | None = None,
    spokesperson_profile: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Generates a frame-accurate 0.0ms lip-synced beat MP4 via Omni 1.2 Flash frozen_audio."""
    resolved_bin = resolve_lipsync_generate_bin(generate_bin)
    if resolved_bin is None and run_cmd_fn is None:
        return {
            "ok": False,
            "fallback_to_standard_omni": True,
            "reason": "lipsync_cli_unavailable",
        }
    if resolved_bin is None:
        resolved_bin = str(generate_bin or DEFAULT_LIPSYNC_GENERATE_BIN)

    if not first_frame_path or not os.path.isfile(first_frame_path):
        return {
            "ok": False,
            "fallback_to_standard_omni": True,
            "reason": "missing_first_frame",
        }
    if not dry_tts_wav or not os.path.isfile(dry_tts_wav):
        return {
            "ok": False,
            "fallback_to_standard_omni": True,
            "reason": "missing_dry_tts_wav",
        }
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        return {
            "ok": False,
            "fallback_to_standard_omni": True,
            "reason": "ffmpeg_unavailable",
        }

    out_path = Path(output_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    aligned_master_wav = out_path.parent / f"{out_path.stem}_vo_aligned.wav"

    tmp_ctx: tempfile.TemporaryDirectory[str] | None = None
    if work_dir:
        wdir = Path(work_dir)
        wdir.mkdir(parents=True, exist_ok=True)
    else:
        tmp_ctx = tempfile.TemporaryDirectory(prefix="ams_omni12_lipsync_")
        wdir = Path(tmp_ctx.name)

    def _exec_generate(req_path: Path, raw_mp4: Path) -> tuple[int, str, str]:
        cmd = [
            resolved_bin,
            "-prod",
            "-timeout=120s",
            f"-request={req_path}",
            f"-output={raw_mp4}",
        ]
        if run_cmd_fn is not None:
            res = run_cmd_fn(cmd)
            if isinstance(res, dict):
                return (
                    int(res.get("returncode", 0)),
                    str(res.get("stdout", "")),
                    str(res.get("stderr", "")),
                )
            return (
                int(getattr(res, "returncode", 0)),
                str(getattr(res, "stdout", "") or ""),
                str(getattr(res, "stderr", "") or ""),
            )
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=150, check=False)
        return proc.returncode, proc.stdout or "", proc.stderr or ""

    try:
        hero_jpg = wdir / "first_frame_1280x720.jpg"
        _prepare_first_frame_1280x720_jpg(
            first_frame_path, hero_jpg, aspect_ratio=aspect_ratio
        )

        frozen_omni_wav = wdir / "frozen_omni_24k.wav"
        prep = prepare_frozen_audio_wav(
            dry_tts_wav,
            out_aligned_master_wav=str(aligned_master_wav),
            out_frozen_omni_wav=str(frozen_omni_wav),
        )

        raw_mp4 = wdir / "raw_lipsync.mp4"
        req1 = build_lipsync_video_request(
            prompt=prompt,
            first_frame_jpg=str(hero_jpg),
            frozen_audio_wav=str(frozen_omni_wav),
            lead_s=prep["lead_s"],
            speech_end_s=prep["speech_end_s"],
            duration_sec=prep["duration_sec"],
            aspect_ratio=aspect_ratio,
            clean_non_branded=False,
            spokesperson_profile=spokesperson_profile,
        )
        req1_path = wdir / "req_try1.json"
        req1_path.write_text(json.dumps(req1, indent=2) + "\n", encoding="utf-8")

        rc, stdout_s, stderr_s = _exec_generate(req1_path, raw_mp4)
        ok_raw = rc == 0 and raw_mp4.is_file() and raw_mp4.stat().st_size > 512
        safety_retry_used = False

        if not ok_raw:
            combined_err = f"{stderr_s}\n{stdout_s}"
            if "INPUT_SPEECH_SAFETY" in combined_err.upper() or "SAFETY" in combined_err.upper():
                safety_retry_used = True
                raw_mp4.unlink(missing_ok=True)
                req2 = build_lipsync_video_request(
                    prompt=prompt,
                    first_frame_jpg=str(hero_jpg),
                    frozen_audio_wav=str(aligned_master_wav),
                    lead_s=prep["lead_s"],
                    speech_end_s=prep["speech_end_s"],
                    duration_sec=prep["duration_sec"],
                    aspect_ratio=aspect_ratio,
                    clean_non_branded=True,
                    spokesperson_profile=spokesperson_profile,
                )
                req2_path = wdir / "req_try2_clean.json"
                req2_path.write_text(json.dumps(req2, indent=2) + "\n", encoding="utf-8")
                rc, stdout_s, stderr_s = _exec_generate(req2_path, raw_mp4)
                ok_raw = rc == 0 and raw_mp4.is_file() and raw_mp4.stat().st_size > 512

        if not ok_raw:
            err_tail = (stderr_s or stdout_s or f"rc={rc}").strip()[-280:]
            return {
                "ok": False,
                "fallback_to_standard_omni": True,
                "reason": f"lipsync_generation_failed: {err_tail}",
                "safety_retry_used": safety_retry_used,
            }

        # Resample strictly from start_frame=0 (30fps, BT.709, yuv420p) + mux 48kHz stereo AAC aligned master audio
        is_vertical = str(aspect_ratio).strip() == "9:16"
        if is_vertical:
            vf = (
                "fps=30:round=near,setpts=PTS-STARTPTS,"
                "crop=ih*9/16:ih:(iw-ih*9/16)/2:0,"
                "scale=720:1280:flags=lanczos,setsar=1,format=yuv420p"
            )
        else:
            vf = (
                "fps=30:round=near,setpts=PTS-STARTPTS,"
                "scale=1280:720:force_original_aspect_ratio=increase:flags=lanczos,"
                "crop=1280:720,setsar=1,format=yuv420p"
            )

        dur_s = float(prep["duration_sec"])
        mux_cmd = [
            ffmpeg,
            "-y",
            "-v",
            "error",
            "-i",
            str(raw_mp4),
            "-i",
            str(aligned_master_wav),
            "-map",
            "0:v:0",
            "-map",
            "1:a:0",
            "-vf",
            vf,
            "-c:v",
            "libx264",
            "-preset",
            "superfast",
            "-crf",
            "19",
            "-pix_fmt",
            "yuv420p",
            "-colorspace",
            "bt709",
            "-color_primaries",
            "bt709",
            "-color_trc",
            "bt709",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            "-ar",
            "48000",
            "-ac",
            "2",
            "-t",
            f"{dur_s:.4f}",
            "-movflags",
            "+faststart",
            str(out_path),
        ]
        mux_proc = subprocess.run(
            mux_cmd, capture_output=True, text=True, timeout=120, check=False
        )
        if mux_proc.returncode != 0 or not out_path.is_file() or out_path.stat().st_size == 0:
            return {
                "ok": False,
                "fallback_to_standard_omni": True,
                "reason": f"lipsync_mux_failed: {(mux_proc.stderr or '')[-260:]}",
                "safety_retry_used": safety_retry_used,
            }

        return {
            "ok": True,
            "path": str(out_path),
            "filename": out_path.name,
            "video_url": f"/media/{out_path.name}",
            "engine": "omni_12_lipsync_frozen_audio",
            "model_used": get_lipsync_model(),
            "lipsync_applied": True,
            "beat_voiceover_path": str(aligned_master_wav),
            "duration_sec": prep["duration_sec"],
            "nframes_24fps": prep["nframes_24fps"],
            "lead_s": prep["lead_s"],
            "speech_end_s": prep["speech_end_s"],
            "trail_s": prep["trail_s"],
            "safety_retry_used": safety_retry_used,
            "start_frame": 0,
        }
    finally:
        if tmp_ctx is not None:
            tmp_ctx.cleanup()


def _probe_media_duration_sec(path: str | Path) -> float:
    ffprobe = shutil.which("ffprobe")
    if not ffprobe:
        return 0.0
    try:
        out = subprocess.check_output(
            [
                ffprobe,
                "-v",
                "error",
                "-show_entries",
                "format=duration",
                "-of",
                "default=noprint_wrappers=1:nokey=1",
                str(path),
            ],
            text=True,
            timeout=20,
        ).strip()
        return max(0.0, float(out))
    except Exception:
        return 0.0


def _score_hero_sharpness(img: Image.Image) -> float:
    """Computes sharpness score in center-upper face zone using edge standard deviation."""
    gray = img.convert("L")
    w, h = gray.size
    face_box = gray.crop((int(w * 0.2), int(h * 0.08), int(w * 0.8), int(h * 0.85)))
    edges = face_box.filter(ImageFilter.FIND_EDGES)
    edge_stat = ImageStat.Stat(edges)
    lum_mean = float(ImageStat.Stat(face_box).mean[0])
    # Penalize pitch-black or severely blown-out frames softly
    exposure_penalty = 0.0
    if lum_mean < 18.0:
        exposure_penalty = (18.0 - lum_mean) * 0.4
    elif lum_mean > 240.0:
        exposure_penalty = (lum_mean - 240.0) * 0.4
    return float(edge_stat.stddev[0]) - exposure_penalty


def _mouth_zone_motion_mad(img_a: Image.Image, img_b: Image.Image) -> float:
    """Computes grayscale MAD in the lower-center mouth region between adjacent frames."""
    a = img_a.convert("L")
    b = img_b.convert("L")
    if a.size != b.size:
        b = b.resize(a.size, Image.Resampling.BILINEAR)
    w, h = a.size
    box = (int(w * 0.35), int(h * 0.36), int(w * 0.65), int(h * 0.72))
    diff = ImageChops.difference(a.crop(box), b.crop(box))
    return float(ImageStat.Stat(diff).mean[0])


def _extract_single_frame_jpg(
    ffmpeg: str,
    video_path: str | Path,
    ts_sec: float,
    dst_jpg: Path,
) -> bool:
    cmd = [
        ffmpeg,
        "-y",
        "-v",
        "error",
        "-ss",
        f"{max(0.0, float(ts_sec)):.3f}",
        "-i",
        str(video_path),
        "-frames:v",
        "1",
        "-q:v",
        "2",
        str(dst_jpg),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=30, check=False)
    return proc.returncode == 0 and dst_jpg.is_file() and dst_jpg.stat().st_size > 256


def calibrate_spokesperson_reference(
    media_path: str,
    *,
    out_voice_ref_wav: str,
    out_hero_jpg: str,
    start_sec: float = 0.0,
    duration_sec: float = 24.0,
    photo_path: str | None = None,
    audio_path: str | None = None,
) -> dict[str, Any]:
    """Calibrates a marketer recording (or photo + audio) into Shard 03 voice ref WAV + 1280x720 hero JPG."""
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("ffmpeg not found on PATH for spokesperson reference calibration")

    video_src = str(media_path or "").strip()
    photo_src = str(photo_path or "").strip()
    audio_src = str(audio_path or "").strip()

    voice_input = audio_src if (audio_src and os.path.isfile(audio_src)) else video_src
    if not voice_input or not os.path.isfile(voice_input):
        raise FileNotFoundError("Valid audio or video media source is required for voice calibration")
    if not (photo_src and os.path.isfile(photo_src)) and not (video_src and os.path.isfile(video_src)):
        raise FileNotFoundError("Valid photo or video media source is required for hero frame calibration")

    req_start = max(0.0, float(start_sec))
    req_dur = min(MAX_VOICE_REF_DURATION_SEC, max(1.0, float(duration_sec)))

    out_wav_p = Path(out_voice_ref_wav)
    out_wav_p.parent.mkdir(parents=True, exist_ok=True)
    out_hero_p = Path(out_hero_jpg)
    out_hero_p.parent.mkdir(parents=True, exist_ok=True)

    # 1. Extract 24 kHz mono PCM16 WAV with Shard 03 leading-silence trim (capped <= 28.0s)
    extract_cmd = [
        ffmpeg,
        "-y",
        "-v",
        "error",
        "-ss",
        f"{req_start:.3f}",
        "-t",
        f"{req_dur:.3f}",
        "-i",
        voice_input,
        "-vn",
        "-af",
        "silenceremove=start_periods=1:start_threshold=-45dB:start_silence=0.1",
        "-ac",
        "1",
        "-ar",
        str(SAMPLE_RATE_HZ),
        "-c:a",
        "pcm_s16le",
        str(out_wav_p),
    ]
    proc = subprocess.run(extract_cmd, capture_output=True, text=True, timeout=60, check=False)
    samples = array.array("h")
    if proc.returncode == 0 and out_wav_p.is_file() and out_wav_p.stat().st_size > 44:
        try:
            samples = _read_audio_as_24k_mono_i16(str(out_wav_p))
        except Exception:
            samples = array.array("h")

    # Fallback without silenceremove if silence threshold trimmed entire short clip
    if len(samples) < int(0.05 * SAMPLE_RATE_HZ):
        fallback_cmd = [
            ffmpeg,
            "-y",
            "-v",
            "error",
            "-ss",
            f"{req_start:.3f}",
            "-t",
            f"{req_dur:.3f}",
            "-i",
            voice_input,
            "-vn",
            "-ac",
            "1",
            "-ar",
            str(SAMPLE_RATE_HZ),
            "-c:a",
            "pcm_s16le",
            str(out_wav_p),
        ]
        fb_proc = subprocess.run(fallback_cmd, capture_output=True, text=True, timeout=60, check=False)
        if fb_proc.returncode != 0 or not out_wav_p.is_file():
            raise RuntimeError(
                f"Failed to extract 24kHz voice reference WAV: {(fb_proc.stderr or proc.stderr or '').strip()[-240:]}"
            )
        samples = _read_audio_as_24k_mono_i16(str(out_wav_p))

    max_ref_samples = int(round(MAX_VOICE_REF_DURATION_SEC * SAMPLE_RATE_HZ))
    if len(samples) > max_ref_samples:
        samples = array.array("h", samples[:max_ref_samples])
        _write_wav_24k_mono_i16(out_wav_p, samples)

    voice_dur = len(samples) / float(SAMPLE_RATE_HZ)
    act_rms_db, peak_db = _measure_active_rms_and_peak(samples, active_thresh_dbfs=-38.0)
    clipped_samples = sum(1 for s in samples if abs(s) >= 32760)
    clipping_detected = bool(peak_db >= -0.35 and clipped_samples >= 8)
    ideal_20_28s = bool(IDEAL_VOICE_REF_MIN_SEC <= voice_dur <= IDEAL_VOICE_REF_MAX_SEC)
    if ideal_20_28s and not clipping_detected and act_rms_db > -42.0:
        readiness_tier = "ideal_20_28s"
    elif voice_dur >= 3.0 and not clipping_detected and act_rms_db > -48.0:
        readiness_tier = "usable_short"
    elif voice_dur >= 0.5 and act_rms_db > -55.0:
        readiness_tier = "short_sample"
    else:
        readiness_tier = "needs_review"

    # 2. Extract sharp, low-mouth-motion 1280x720 front-facing hero JPG
    selected_ts = 0.0
    if photo_src and os.path.isfile(photo_src):
        _prepare_first_frame_1280x720_jpg(photo_src, out_hero_p, aspect_ratio="16:9")
    else:
        vid_dur = _probe_media_duration_sec(video_src)
        raw_candidates: list[float]
        if vid_dur >= 2.0:
            raw_candidates = [
                min(req_start + 0.15, max(0.0, vid_dur - 0.15)),
                min(req_start + 0.45, max(0.0, vid_dur - 0.15)),
                min(req_start + 0.90, max(0.0, vid_dur - 0.15)),
                max(0.0, vid_dur - 0.70),
                max(0.0, vid_dur - 0.30),
            ]
        elif vid_dur > 0.25:
            raw_candidates = [0.05, vid_dur * 0.25, max(0.05, vid_dur - 0.15)]
        else:
            raw_candidates = [0.0]

        candidates: list[float] = []
        for ts in raw_candidates:
            ts_clamped = round(max(0.0, ts), 3)
            if all(abs(ts_clamped - prev) >= 0.12 for prev in candidates):
                candidates.append(ts_clamped)

        with tempfile.TemporaryDirectory(prefix="ams_hero_cal_") as tmp_dir:
            tmp_p = Path(tmp_dir)
            best_score = -1e9
            best_img_path: Path | None = None
            for idx, ts in enumerate(candidates):
                cand_jpg = tmp_p / f"cand_{idx}.jpg"
                if not _extract_single_frame_jpg(ffmpeg, video_src, ts, cand_jpg):
                    continue
                with Image.open(cand_jpg) as im_c:
                    rgb_c = im_c.convert("RGB")
                    sharp = _score_hero_sharpness(rgb_c)
                    motion_mad = 0.0
                    adj_ts = ts + 0.08
                    if vid_dur > adj_ts + 0.04:
                        adj_jpg = tmp_p / f"cand_{idx}_adj.jpg"
                        if _extract_single_frame_jpg(ffmpeg, video_src, adj_ts, adj_jpg):
                            with Image.open(adj_jpg) as im_a:
                                motion_mad = _mouth_zone_motion_mad(rgb_c, im_a.convert("RGB"))
                    score = sharp - 2.2 * motion_mad
                    if score > best_score:
                        best_score = score
                        best_img_path = cand_jpg
                        selected_ts = ts

            if best_img_path is None:
                fallback_jpg = tmp_p / "fallback_0.jpg"
                if not _extract_single_frame_jpg(ffmpeg, video_src, 0.0, fallback_jpg):
                    raise RuntimeError("Could not extract hero frame from spokesperson video")
                best_img_path = fallback_jpg
                selected_ts = 0.0

            _prepare_first_frame_1280x720_jpg(str(best_img_path), out_hero_p, aspect_ratio="16:9")

    with Image.open(out_hero_p) as hero_im:
        hero_w, hero_h = hero_im.size

    return {
        "ok": True,
        "voice_ref_wav": str(out_wav_p),
        "hero_jpg": str(out_hero_p),
        "hero_width": hero_w,
        "hero_height": hero_h,
        "voice_duration_sec": round(voice_dur, 3),
        "sample_rate": SAMPLE_RATE_HZ,
        "channels": 1,
        "active_rms_dbfs": round(act_rms_db, 2),
        "peak_dbfs": round(peak_db, 2),
        "clipping_detected": clipping_detected,
        "ideal_20_28s": ideal_20_28s,
        "readiness_tier": readiness_tier,
        "selected_frame_ts": round(selected_ts, 3),
    }


def apply_pronunciation_overrides(
    text: str,
    pronunciation_overrides: dict[str, str] | None = None,
) -> str:
    """Applies inline pronunciation overrides with zero colon-prefixed instruction leakage."""
    resolved = str(text or "").strip()
    # Strip any accidental leading directive prefix like "Style: calm:" or "Instruction: ..."
    resolved = re.sub(
        r"^(?:style|instruction|direction|delivery|tone|prompt)\s*:\s*[^:\n]{1,60}:\s*",
        "",
        resolved,
        flags=re.I,
    )
    if not isinstance(pronunciation_overrides, dict) or not pronunciation_overrides:
        return resolved

    pairs = sorted(
        (
            (str(k).strip(), str(v).strip())
            for k, v in pronunciation_overrides.items()
            if str(k or "").strip() and str(v or "").strip()
        ),
        key=lambda kv: len(kv[0]),
        reverse=True,
    )
    for src_term, replacement in pairs:
        # Ensure replacement itself never introduces a colon-prefixed instruction
        clean_rep = re.sub(
            r"^(?:style|instruction|direction|delivery|tone|prompt)\s*:\s*",
            "",
            replacement,
            flags=re.I,
        ).strip()
        if not clean_rep:
            continue
        if re.match(r"^\w[\w\s-]*\w$|^\w$", src_term):
            pattern = re.compile(rf"(?<!\w){re.escape(src_term)}(?!\w)", re.I)
            resolved = pattern.sub(lambda _m, rep=clean_rep: rep, resolved)
        else:
            resolved = resolved.replace(src_term, clean_rep)
    return resolved


def _resolve_rpc_cli_bin(rpc_cli_bin: str | None = None) -> str | None:
    if rpc_cli_bin is not None:
        cand = str(rpc_cli_bin).strip()
        if cand and os.path.isfile(cand) and os.access(cand, os.X_OK):
            return cand
        return None
    env_val = os.environ.get("AMS_RPC_CLI_BIN")
    if env_val is not None:
        cand = env_val.strip()
        if cand and os.path.isfile(cand) and os.access(cand, os.X_OK):
            return cand
        return None
    return None


def _escape_textproto_bytes(raw: bytes) -> str:
    return "".join(
        f"\\{b:03o}" if (b < 32 or b > 126 or b in (34, 92)) else chr(b)
        for b in raw
    )


def _unescape_textproto_bytes(escaped: str) -> bytes:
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


def _build_rpc_cloned_tts_textproto(
    text: str,
    ref_wav_bytes: bytes,
    *,
    model_id: str = RPC_TTS_MODEL,
) -> str:
    """Builds neutral style='' Gemini 3.8 RPC Voice Clone textproto with inline replicated_voice_config."""
    escaped_text = (text or "").strip().replace("\\", "\\\\").replace('"', '\\"')
    sample_escaped = _escape_textproto_bytes(ref_wav_bytes)
    return (
        f'model: "{model_id}"\n'
        "contents {\n"
        '  role: "user"\n'
        "  parts {\n"
        f'    text: "{escaped_text}"\n'
        "  }\n"
        "}\n"
        "generation_config {\n"
        "  response_modalities: AUDIO\n"
        "  speech_config {\n"
        "    voice_config {\n"
        "      replicated_voice_config {\n"
        '        mime_type: "audio/wav"\n'
        f'        voice_sample_audio: "{sample_escaped}"\n'
        "      }\n"
        "    }\n"
        "  }\n"
        "}\n"
    )


def _decode_rpc_tts_response_to_wav(resp_text: str, out_wav: str | Path) -> float:
    chunks = re.findall(r'data:\s*"((?:[^"\\]|\\.)*)"', resp_text or "")
    if not chunks:
        raise RuntimeError(f"No audio data chunks found in RPC TTS response (len={len(resp_text or '')})")
    pcm_bytes = b"".join(_unescape_textproto_bytes(c) for c in chunks)
    out_p = Path(out_wav)
    out_p.parent.mkdir(parents=True, exist_ok=True)
    if pcm_bytes[:4] == b"RIFF":
        out_p.write_bytes(pcm_bytes)
        samples = _read_audio_as_24k_mono_i16(str(out_p))
        _write_wav_24k_mono_i16(out_p, samples)
        return round(len(samples) / float(SAMPLE_RATE_HZ), 3)
    with wave.open(str(out_p), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(SAMPLE_RATE_HZ)
        wf.writeframes(pcm_bytes)
    return round(len(pcm_bytes) / float(SAMPLE_RATE_HZ * 2), 3)


def synthesize_cloned_spokesperson_tts(
    text: str,
    *,
    voice_ref_wav: str,
    out_wav: str,
    pronunciation_overrides: dict[str, str] | None = None,
    rpc_cli_bin: str | None = None,
    run_cmd_fn: Callable[..., Any] | None = None,
    fallback_voice_name: str = "Aoede",
) -> dict[str, Any]:
    """Synthesizes cloned spokesperson audio via configured RPC TTS or graceful Gemini preset TTS fallback."""
    resolved_text = apply_pronunciation_overrides(text, pronunciation_overrides)
    if not resolved_text:
        return {
            "ok": False,
            "path": "",
            "voice_cloned": False,
            "fallback_to_preset_tts": False,
            "reason": "empty_spoken_text",
            "spoken_text_resolved": "",
        }

    ref_path = Path(voice_ref_wav) if voice_ref_wav else None
    resolved_rpc_cli = _resolve_rpc_cli_bin(rpc_cli_bin)
    can_invoke_rpc_cli = (
        ref_path is not None
        and ref_path.is_file()
        and (resolved_rpc_cli is not None or run_cmd_fn is not None)
    )
    fallback_reason = ""

    if can_invoke_rpc_cli:
        assert ref_path is not None
        rpc_exec = resolved_rpc_cli or str(rpc_cli_bin or "grpc_cli")
        try:
            ref_bytes = ref_path.read_bytes()
            req_textproto = _build_rpc_cloned_tts_textproto(
                resolved_text, ref_bytes, model_id=RPC_TTS_MODEL
            )
            with tempfile.TemporaryDirectory(prefix="ams_cloned_tts_") as tmp_dir:
                req_file = Path(tmp_dir) / "req.textproto"
                resp_file = Path(tmp_dir) / "resp.textproto"
                req_file.write_text(req_textproto, encoding="utf-8")
                cmd = [
                    rpc_exec,
                    "call",
                    "--proto2",
                    f"--infile={req_file}",
                    f"--outfile={resp_file}",
                    RPC_GATEWAY_TARGET,
                    RPC_GENERATE_METHOD,
                ]
                if run_cmd_fn is not None:
                    res = run_cmd_fn(cmd)
                    if isinstance(res, dict):
                        rc = int(res.get("returncode", 0))
                        stdout_s = str(res.get("stdout", "") or "")
                        stderr_s = str(res.get("stderr", "") or "")
                    else:
                        rc = int(getattr(res, "returncode", 0))
                        stdout_s = str(getattr(res, "stdout", "") or "")
                        stderr_s = str(getattr(res, "stderr", "") or "")
                else:
                    proc = subprocess.run(
                        cmd, capture_output=True, text=True, timeout=120, check=False
                    )
                    rc, stdout_s, stderr_s = proc.returncode, proc.stdout or "", proc.stderr or ""

                resp_text = resp_file.read_text(encoding="utf-8", errors="ignore") if resp_file.is_file() else stdout_s
                if rc == 0 and resp_text.strip():
                    dur = _decode_rpc_tts_response_to_wav(resp_text, out_wav)
                    return {
                        "ok": True,
                        "path": str(out_wav),
                        "voice_cloned": True,
                        "fallback_to_preset_tts": False,
                        "engine": "rpc_replicated_gemini_38_tts",
                        "model_used": RPC_TTS_MODEL,
                        "spoken_text_resolved": resolved_text,
                        "duration_sec": dur,
                    }
                fallback_reason = f"rpc_tts_failed:{(stderr_s or stdout_s or f'rc={rc}').strip()[-180:]}"
        except Exception as exc:
            fallback_reason = f"rpc_tts_exception:{exc}"
    else:
        if ref_path is None or not ref_path.is_file():
            fallback_reason = "missing_voice_ref_wav"
        else:
            fallback_reason = "rpc_cli_unavailable"

    # Graceful fallback to Gemini 3.8 preset TTS so Cloud Run / offline runs never break
    from app.genai_media_engines import synthesize_native_tts

    try:
        fb_res = synthesize_native_tts(
            resolved_text,
            voice_name=fallback_voice_name,
            style="",
            output_path=str(out_wav),
        )
        ok_fb = bool(fb_res.get("ok") and fb_res.get("path") and os.path.isfile(str(fb_res["path"])))
        fb_path = str(fb_res.get("path") or out_wav) if ok_fb else ""
        fb_dur = _probe_media_duration_sec(fb_path) if ok_fb else 0.0
        return {
            "ok": ok_fb,
            "path": fb_path,
            "voice_cloned": False,
            "fallback_to_preset_tts": True,
            "engine": str(fb_res.get("engine") or "gemini_native_tts"),
            "model_used": str(fb_res.get("model_used") or ""),
            "spoken_text_resolved": resolved_text,
            "duration_sec": round(fb_dur, 3),
            "reason": fallback_reason,
        }
    except Exception as fb_exc:
        return {
            "ok": False,
            "path": "",
            "voice_cloned": False,
            "fallback_to_preset_tts": True,
            "engine": "gemini_native_tts",
            "model_used": "",
            "spoken_text_resolved": resolved_text,
            "duration_sec": 0.0,
            "reason": f"{fallback_reason}; preset_tts_error:{fb_exc}",
        }
