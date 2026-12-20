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

"""Unit & FastAPI integration tests for automatic default-where-required Omni 1.2 Flash lip-sync pipeline."""

from __future__ import annotations

import array
import json
import math
import pathlib
import re
import shutil
import subprocess
import wave
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from PIL import Image

from app import model_router
from app.dag_runner import (
    DAGExecutionCache,
    DAGRunner,
    build_studio_dag_handlers,
    create_dag_router,
)
from app.guided_video_renderer import (
    probe_media_file,
    render_branded_keyframe_png,
    render_studio_beat_mp4,
    stitch_master_benchmark_video,
)
from app.lipsync_engine import (
    MAX_OMNI_SAMPLES,
    SAMPLE_RATE_HZ,
    SAMPLES_PER_24FPS_FRAME,
    build_lipsync_video_request,
    generate_lipsynced_beat_video,
    prepare_frozen_audio_wav,
    should_enable_lipsync,
)

PROJECT_ROOT = pathlib.Path(__file__).resolve().parents[2]


def _write_speech_fixture_wav(
    path: pathlib.Path,
    *,
    speech_sec: float = 2.0,
    lead_pad_sec: float = 0.25,
    trail_pad_sec: float = 0.30,
    amp: float = 0.32,
    sample_rate: int = SAMPLE_RATE_HZ,
) -> pathlib.Path:
    """Writes a synthetic multi-harmonic speech-like PCM16 mono WAV with lead/tail quiet floor."""
    lead_n = int(round(lead_pad_sec * sample_rate))
    speech_n = int(round(speech_sec * sample_rate))
    trail_n = int(round(trail_pad_sec * sample_rate))
    samples = array.array("h", [0] * (lead_n + speech_n + trail_n))
    for i in range(speech_n):
        t = i / float(sample_rate)
        # Modulate amplitude like syllable bursts with brief natural dips
        env = 0.75 + 0.25 * math.sin(2.0 * math.pi * 3.5 * t)
        val = (
            amp
            * env
            * (
                0.65 * math.sin(2.0 * math.pi * 220.0 * t)
                + 0.25 * math.sin(2.0 * math.pi * 660.0 * t)
                + 0.10 * math.sin(2.0 * math.pi * 1320.0 * t)
            )
        )
        samples[lead_n + i] = max(-32767, min(32767, int(round(val * 32767.0))))

    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(samples.tobytes())
    return path


def _make_synthetic_24fps_mp4(dst: pathlib.Path, *, duration_sec: float = 3.0) -> pathlib.Path:
    ffmpeg = shutil.which("ffmpeg")
    assert ffmpeg, "ffmpeg must be installed for media tests"
    dst.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            ffmpeg,
            "-y",
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            f"color=c=0x112233:s=1280x720:r=24:d={duration_sec:.3f}",
            "-f",
            "lavfi",
            "-i",
            f"anullsrc=r=24000:cl=mono:d={duration_sec:.3f}",
            "-c:v",
            "libx264",
            "-preset",
            "ultrafast",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-shortest",
            str(dst),
        ],
        check=True,
    )
    return dst


def _read_wav_samples_and_dbfs(wav_path: pathlib.Path) -> tuple[array.array, int, float, float]:
    with wave.open(str(wav_path), "rb") as wf:
        sr = wf.getframerate()
        assert wf.getnchannels() == 1
        assert wf.getsampwidth() == 2
        s = array.array("h")
        s.frombytes(wf.readframes(wf.getnframes()))
    step = sr // 100
    act_sq = 0.0
    act_n = 0
    for i in range(0, len(s), step):
        seg = s[i : i + step]
        if not seg:
            continue
        sq = sum(x * x for x in seg)
        r = math.sqrt(sq / float(len(seg))) / 32768.0
        if 20.0 * math.log10(max(r, 1e-7)) > -38.0:
            act_sq += sq
            act_n += len(seg)
    act_rms_db = 20.0 * math.log10(max(math.sqrt(act_sq / max(act_n, 1)) / 32768.0, 1e-7))
    peak_db = 20.0 * math.log10(max(max(abs(x) for x in s) / 32768.0, 1e-7))
    return s, sr, act_rms_db, peak_db


def test_lipsync_model_router_preserves_existing_defaults(monkeypatch):
    monkeypatch.delenv("AMS_LIPSYNC_MODEL", raising=False)
    assert model_router.get_lipsync_model() == "gemini-omni-1.2-flash"
    catalog = model_router.get_health_model_catalog()["models"]
    assert catalog["lipsync"] == "gemini-omni-1.2-flash"
    # Existing default model names remain untouched
    assert catalog["agent"] == "gemini-4-hydrogen"
    assert catalog["strategy_critic"] == "gemini-4-neon"
    assert catalog["image"] == "gemini-nano-banana-3"
    assert catalog["video"] == "gemini-omni-1.2-flash"
    assert catalog["decision"] == "gemini-decision-1"
    assert catalog["tts"] == "gemini-3.8-flash-tts"

    monkeypatch.setenv("AMS_LIPSYNC_MODEL", "gemini-omni-1.2-flash_custom")
    assert model_router.get_lipsync_model() == "gemini-omni-1.2-flash_custom"


def test_should_enable_lipsync_auto_always_off_and_overrides():
    # Auto -> talking presenter / coffee-shop owner / founder -> True
    for prompt, title, caption in [
        ("Friendly presenter speaking directly to camera in studio", "Hook", "Ready to launch?"),
        ("Warm coffee-shop owner at wooden counter looking into camera", "Story", "Your site is live."),
        ("Energetic founder reacting to instant checkout speed", "0-2s Hook", "Skip the wait."),
        ("Creator recording a podcast testimonial face-to-camera", "Social Proof", "Three times faster."),
    ]:
        dec = should_enable_lipsync(prompt, title=title, caption=caption, mode="auto")
        assert dec["enabled"] is True, f"Expected True for {prompt!r}: {dec}"
        assert dec["mode"] == "auto"
        assert len(dec["matched_cues"]) >= 1

    # Auto -> non-talking visual-only shots -> False
    for prompt, title, caption in [
        ("Macro tracking shot of matte titanium phone camera lens", "Product Hero", "Precision optics."),
        ("Wide aerial sweep of a glowing server room datacenter aisle", "Infra", "99.99% uptime."),
        ("Clean browser wireframe and UI walkthrough of dashboard", "Demo", "One-click deploy."),
        ("Minimal logo lockup end-card on clean slate background", "CTA", "Start free today."),
        ("Founder portrait shown in a datacenter atrium b-roll cutaway", "Cutaway", "Built to scale."),
    ]:
        dec = should_enable_lipsync(prompt, title=title, caption=caption, mode="auto")
        assert dec["enabled"] is False, f"Expected False for {prompt!r}: {dec}"
        assert dec["mode"] == "auto"

    # Explicit speaking verb overrides visual backdrop cue
    dec_explicit_talk = should_enable_lipsync(
        "Founder speaking to camera inside a sunlit glass atrium",
        caption="Welcome to our cloud.",
        mode="auto",
    )
    assert dec_explicit_talk["enabled"] is True

    # Explicit always / on / true
    for m in ("always", "on", "true"):
        dec_on = should_enable_lipsync("Product only studio plinth shot", mode=m)
        assert dec_on["enabled"] is True
        assert dec_on["mode"] == "always"
        assert dec_on["matched_cues"] == ["explicit_always"]

    # Explicit off / false / none
    for m in ("off", "false", "none"):
        dec_off = should_enable_lipsync("Presenter speaking directly to camera", mode=m)
        assert dec_off["enabled"] is False
        assert dec_off["mode"] == "off"
        assert dec_off["reason"] == "explicitly_disabled"


def test_prepare_frozen_audio_wav_frame_lock_normalization_and_silence_gating(tmp_path):
    dry_wav = _write_speech_fixture_wav(
        tmp_path / "dry_tts.wav",
        speech_sec=2.13,
        lead_pad_sec=0.40,
        trail_pad_sec=0.45,
        amp=0.55,
    )
    aligned_wav = tmp_path / "aligned_master.wav"
    frozen_wav = tmp_path / "frozen_omni.wav"

    res = prepare_frozen_audio_wav(
        str(dry_wav),
        out_aligned_master_wav=str(aligned_wav),
        out_frozen_omni_wav=str(frozen_wav),
        lead_silence_sec=0.36,
        trail_silence_sec=0.52,
        target_active_dbfs=-20.5,
        max_peak_dbfs=-3.5,
    )
    assert res["ok"] is True
    assert aligned_wav.is_file() and frozen_wav.is_file()

    aligned_s, sr_a, _, _ = _read_wav_samples_and_dbfs(aligned_wav)
    frozen_s, sr_f, act_rms_db, peak_db = _read_wav_samples_and_dbfs(frozen_wav)
    assert sr_a == SAMPLE_RATE_HZ and sr_f == SAMPLE_RATE_HZ
    assert len(aligned_s) == len(frozen_s)
    assert len(frozen_s) % SAMPLES_PER_24FPS_FRAME == 0
    assert res["nframes_24fps"] == len(frozen_s) // SAMPLES_PER_24FPS_FRAME
    assert len(frozen_s) <= MAX_OMNI_SAMPLES

    # Lead (first 300ms) and tail (last 400ms) must be gated < -40 dBFS (digital silence)
    lead_seg = frozen_s[: int(0.30 * SAMPLE_RATE_HZ)]
    tail_seg = frozen_s[-int(0.40 * SAMPLE_RATE_HZ) :]
    lead_db = 20.0 * math.log10(max(math.sqrt(sum(x * x for x in lead_seg) / len(lead_seg)) / 32768.0, 1e-7))
    tail_db = 20.0 * math.log10(max(math.sqrt(sum(x * x for x in tail_seg) / len(tail_seg)) / 32768.0, 1e-7))
    assert lead_db < -40.0, f"Lead silence too loud: {lead_db} dBFS"
    assert tail_db < -40.0, f"Tail silence too loud: {tail_db} dBFS"

    # Active speech normalized near -20.5 dBFS and peak <= -3.5 dBTP
    assert -22.5 <= act_rms_db <= -18.5, f"Active speech RMS out of target range: {act_rms_db} dBFS"
    assert peak_db <= -3.45, f"Peak exceeded -3.5 dBTP cap: {peak_db} dBTP"
    assert res["lead_s"] >= 0.30
    assert res["trail_s"] >= 0.45

    # Clamping safety check for >11.5s dry audio
    long_wav = _write_speech_fixture_wav(tmp_path / "long.wav", speech_sec=13.0, lead_pad_sec=0.05, trail_pad_sec=0.05)
    res_long = prepare_frozen_audio_wav(
        str(long_wav),
        out_aligned_master_wav=str(tmp_path / "long_aligned.wav"),
        out_frozen_omni_wav=str(tmp_path / "long_frozen.wav"),
    )
    assert res_long["sample_count"] == MAX_OMNI_SAMPLES
    assert res_long["sample_count"] % SAMPLES_PER_24FPS_FRAME == 0
    assert res_long["duration_sec"] == 11.5


def test_build_lipsync_video_request_contract_and_clean_non_branded():
    req = build_lipsync_video_request(
        prompt='Coffee-shop owner talking about CloudHost EdgeCache: "Launch AcmePro fast!"',
        first_frame_jpg="file:///tmp/hero_frame.jpg",
        frozen_audio_wav="file:///tmp/frozen_24k.wav",
        lead_s=0.38,
        speech_end_s=3.42,
        duration_sec=4.0,
        aspect_ratio="16:9",
        clean_non_branded=False,
    )
    assert req["model"] == "gemini-omni-1.2-flash"
    parts = req["contents"][0]["parts"]
    assert parts[0]["asset_metadata"]["label"] == "first_frame"
    assert parts[0]["inline_data"]["data"] == "/tmp/hero_frame.jpg"
    assert not parts[0]["inline_data"]["data"].startswith("file://")
    assert parts[1]["asset_metadata"]["label"] == "frozen_audio"
    assert parts[1]["inline_data"]["data"] == "/tmp/frozen_24k.wav"
    assert not parts[1]["inline_data"]["data"].startswith("file://")
    assert req["generation_config"]["video_config"]["aspect_ratio"] == "16:9"
    assert req["generation_config"]["video_config"]["resolution"] == "RESOLUTION_RES720"
    txt = parts[2]["text"]
    assert "0.38" in txt and "3.42" in txt and "4.00" in txt
    assert "5-finger" in txt

    clean_req = build_lipsync_video_request(
        prompt='Coffee-shop owner talking about CloudHost EdgeCache: "Launch AcmePro fast!"',
        first_frame_jpg="/tmp/hero_frame.jpg",
        frozen_audio_wav="/tmp/aligned_24k.wav",
        lead_s=0.38,
        speech_end_s=3.42,
        duration_sec=4.0,
        clean_non_branded=True,
    )
    clean_txt = clean_req["contents"][0]["parts"][2]["text"]
    for stripped in ("CloudHost", "EdgeCache", "AcmePro"):
        assert stripped.lower() not in clean_txt.lower(), f"{stripped} leaked into clean prompt: {clean_txt}"
    assert "0.38" in clean_txt and "3.42" in clean_txt


def test_generate_lipsynced_beat_video_happy_safety_retry_and_cli_fallback(tmp_path):
    first_frame_16x9 = tmp_path / "hero_16x9.png"
    Image.new("RGB", (1280, 720), color=(28, 44, 62)).save(first_frame_16x9)
    first_frame_9x16 = tmp_path / "hero_9x16.png"
    Image.new("RGB", (720, 1280), color=(32, 48, 66)).save(first_frame_9x16)
    dry_wav = _write_speech_fixture_wav(tmp_path / "dry.wav", speech_sec=1.8)

    # (a) Happy path 16:9 & 9:16 producing real playable MP4 with embedded 48kHz AAC audio
    def _mock_cmd_ok(cmd: list[str]):
        out_arg = next(a for a in cmd if a.startswith("-output=")).split("=", 1)[1]
        req_arg = next(a for a in cmd if a.startswith("-request=")).split("=", 1)[1]
        req_obj = json.loads(pathlib.Path(req_arg).read_text(encoding="utf-8"))
        assert req_obj["model"] == "gemini-omni-1.2-flash"
        assert req_obj["contents"][0]["parts"][1]["asset_metadata"]["label"] == "frozen_audio"
        _make_synthetic_24fps_mp4(pathlib.Path(out_arg), duration_sec=3.0)
        return SimpleNamespace(returncode=0, stdout="ok", stderr="")

    out_16x9 = tmp_path / "beat_lipsync_16x9.mp4"
    res_ok = generate_lipsynced_beat_video(
        prompt="Founder speaking to camera warmly",
        first_frame_path=str(first_frame_16x9),
        dry_tts_wav=str(dry_wav),
        output_path=str(out_16x9),
        aspect_ratio="16:9",
        run_cmd_fn=_mock_cmd_ok,
    )
    assert res_ok["ok"] is True
    assert res_ok["engine"] == "omni_12_lipsync_frozen_audio"
    assert res_ok["lipsync_applied"] is True
    assert res_ok["start_frame"] == 0
    assert pathlib.Path(res_ok["beat_voiceover_path"]).is_file()
    probe16 = probe_media_file(out_16x9)
    assert probe16["ok"] is True
    assert probe16["width"] == 1280 and probe16["height"] == 720
    assert probe16["has_audio"] is True
    assert probe16["audio_codec"] == "aac"

    out_9x16 = tmp_path / "beat_lipsync_9x16.mp4"
    res_9x16 = generate_lipsynced_beat_video(
        prompt="Founder speaking to camera warmly",
        first_frame_path=str(first_frame_9x16),
        dry_tts_wav=str(dry_wav),
        output_path=str(out_9x16),
        aspect_ratio="9:16",
        run_cmd_fn=_mock_cmd_ok,
    )
    assert res_9x16["ok"] is True
    probe9 = probe_media_file(out_9x16)
    assert probe9["ok"] is True
    assert probe9["width"] == 720 and probe9["height"] == 1280
    assert probe9["has_audio"] is True

    # (b) INPUT_SPEECH_SAFETY automatic clean-prompt retry succeeding on try 2
    seen_reqs: list[dict] = []

    def _mock_cmd_safety_retry(cmd: list[str]):
        req_arg = next(a for a in cmd if a.startswith("-request=")).split("=", 1)[1]
        out_arg = next(a for a in cmd if a.startswith("-output=")).split("=", 1)[1]
        req_obj = json.loads(pathlib.Path(req_arg).read_text(encoding="utf-8"))
        seen_reqs.append(req_obj)
        if len(seen_reqs) == 1:
            return SimpleNamespace(returncode=1, stdout="", stderr="RPC failed: INPUT_SPEECH_SAFETY blocked")
        _make_synthetic_24fps_mp4(pathlib.Path(out_arg), duration_sec=3.0)
        return SimpleNamespace(returncode=0, stdout="ok_retry", stderr="")

    out_retry = tmp_path / "beat_lipsync_retry.mp4"
    res_retry = generate_lipsynced_beat_video(
        prompt='Coffee-shop owner talking about CloudHost EdgeCache: "Try AcmePro!"',
        first_frame_path=str(first_frame_16x9),
        dry_tts_wav=str(dry_wav),
        output_path=str(out_retry),
        aspect_ratio="16:9",
        run_cmd_fn=_mock_cmd_safety_retry,
    )
    assert res_retry["ok"] is True
    assert res_retry["safety_retry_used"] is True
    assert len(seen_reqs) == 2
    assert "CloudHost" in seen_reqs[0]["contents"][0]["parts"][2]["text"]
    assert "CloudHost" not in seen_reqs[1]["contents"][0]["parts"][2]["text"]
    assert seen_reqs[1]["contents"][0]["parts"][1]["inline_data"]["data"].endswith("_vo_aligned.wav")

    # (c) Graceful fallback when generate CLI is absent
    res_fb = generate_lipsynced_beat_video(
        prompt="Founder speaking to camera",
        first_frame_path=str(first_frame_16x9),
        dry_tts_wav=str(dry_wav),
        output_path=str(tmp_path / "unused.mp4"),
        generate_bin="",
        run_cmd_fn=None,
    )
    assert res_fb["ok"] is False
    assert res_fb["fallback_to_standard_omni"] is True
    assert res_fb["reason"] == "lipsync_cli_unavailable"


def test_stitch_master_benchmark_video_per_beat_lipsync_alignment(tmp_path):
    kf1 = render_branded_keyframe_png(
        "Presenter speaking hook",
        title="Beat 1 Presenter",
        beat_index=1,
        aspect_ratio="16:9",
        output_path=tmp_path / "kf1.png",
    )
    kf2 = render_branded_keyframe_png(
        "Product macro showcase",
        title="Beat 2 B-Roll",
        beat_index=2,
        aspect_ratio="16:9",
        output_path=tmp_path / "kf2.png",
    )
    b1 = render_studio_beat_mp4(
        kf1["path"], beat_index=1, aspect_ratio="16:9", duration_seconds=4, output_path=tmp_path / "b1.mp4"
    )
    b2 = render_studio_beat_mp4(
        kf2["path"], beat_index=2, aspect_ratio="16:9", duration_seconds=3, output_path=tmp_path / "b2.mp4"
    )
    assert b1["ok"] and b2["ok"]

    # Synced 3.75s voiceover for Beat 1 (must NOT be subtractively trimmed down to 2.0s!)
    vo1 = _write_speech_fixture_wav(tmp_path / "vo_b1.wav", speech_sec=3.0, lead_pad_sec=0.35, trail_pad_sec=0.40)

    master = stitch_master_benchmark_video(
        [b1["path"], b2["path"]],
        aspect_ratio="16:9",
        campaign_name="LipSync Stitch Test",
        beat_durations=[2.0, 3.0],
        beat_captions=["Meet your new studio.", "Launch campaigns in seconds."],
        beat_audio_paths=[str(vo1), None],
        transition_duration=0.25,
        burn_captions=True,
        output_path=tmp_path / "master_lipsync.mp4",
    )
    assert master["ok"] is True, master
    assert master["audio_sync_mode"] == "per_beat_lipsync_aligned"
    assert master["lipsync_beats_count"] == 1
    assert master["beat_starts"][0] == 0.0
    # Beat 1 kept full synced duration (>=3.75s, NOT cut to 2.0s), so Beat 2 starts >= 3.45s
    assert master["beat_starts"][1] >= 3.45
    probe = probe_media_file(master["path"])
    assert probe["ok"] is True
    assert probe["width"] == 1280 and probe["height"] == 720
    assert probe["has_audio"] is True
    assert probe["duration_sec"] >= 6.2


def test_video_benchmark_pipeline_end_to_end_lipsync_routing(tmp_path, monkeypatch):
    created_media: list[pathlib.Path] = []

    def _fake_nb3(prompt_text, **kwargs):
        out_p = pathlib.Path(kwargs["output_path"])
        out_p.parent.mkdir(parents=True, exist_ok=True)
        Image.new("RGB", (1280, 720), color=(24, 38, 52)).save(out_p)
        created_media.append(out_p)
        return {"ok": True, "path": str(out_p), "engine": "nano_banana_3"}

    def _fake_tts(text, **kwargs):
        out_p = pathlib.Path(kwargs["output_path"])
        _write_speech_fixture_wav(out_p, speech_sec=1.6, lead_pad_sec=0.1, trail_pad_sec=0.1)
        created_media.append(out_p)
        return {"ok": True, "path": str(out_p), "engine": "gemini_native_tts"}

    def _fake_lipsync_video(**kwargs):
        out_p = pathlib.Path(kwargs["output_path"])
        out_p.parent.mkdir(parents=True, exist_ok=True)
        _make_synthetic_24fps_mp4(out_p, duration_sec=2.5)
        aligned_vo = out_p.parent / f"{out_p.stem}_vo_aligned.wav"
        _write_speech_fixture_wav(aligned_vo, speech_sec=1.6, lead_pad_sec=0.36, trail_pad_sec=0.54)
        created_media.extend([out_p, aligned_vo])
        return {
            "ok": True,
            "path": str(out_p),
            "filename": out_p.name,
            "video_url": f"/media/{out_p.name}",
            "engine": "omni_12_lipsync_frozen_audio",
            "model_used": "gemini-omni-1.2-flash",
            "lipsync_applied": True,
            "beat_voiceover_path": str(aligned_vo),
            "duration_sec": 2.5,
            "lead_s": 0.36,
            "speech_end_s": 1.96,
        }

    def _fake_std_omni(prompt_text, **kwargs):
        out_p = pathlib.Path(kwargs["output_path"])
        out_p.parent.mkdir(parents=True, exist_ok=True)
        _make_synthetic_24fps_mp4(out_p, duration_sec=3.0)
        created_media.append(out_p)
        return {
            "ok": True,
            "path": str(out_p),
            "engine": "gemini_omni_1.2",
            "interaction_id": "int_std_ok",
        }

    monkeypatch.setattr("app.genai_media_engines.generate_nano_banana_image", _fake_nb3)
    monkeypatch.setattr("app.genai_media_engines.synthesize_native_tts", _fake_tts)
    monkeypatch.setattr("app.lipsync_engine.generate_lipsynced_beat_video", _fake_lipsync_video)
    monkeypatch.setattr("app.genai_media_engines.generate_omni_or_veo_video", _fake_std_omni)
    monkeypatch.setattr(
        "app.decision_benchmark_gate.inspect_keyframe_physical_realism",
        lambda *a, **kw: {"passed": True, "score_pct": 96.0, "defects": [], "fix_instruction": "", "judge_mode": "mock"},
    )

    runner = DAGRunner(cache=DAGExecutionCache(max_entries=64))
    app = FastAPI()
    app.include_router(create_dag_router(runner, build_studio_dag_handlers(), prefix="/api/studio/dag"))
    tc = TestClient(app)

    try:
        resp = tc.post(
            "/api/studio/dag/video-benchmark-pipeline",
            json={
                "campaign_name": "BuiltIn LipSync E2E",
                "aspect_ratio": "16:9",
                "live_media": True,
                "render_media": True,
                "enable_captions": True,
                "enable_tts": True,
                "beats": [
                    {
                        "title": "Beat 1 Talking Hook",
                        "script": "Warm spokesperson speaking directly to camera in sunlit studio.",
                        "caption": "Launch faster today.",
                        "duration_seconds": 3,
                        "lipsync_mode": "auto",
                    },
                    {
                        "title": "Beat 2 Product Macro",
                        "script": "Crisp tactile macro shot of brushed aluminum hardware on plinth.",
                        "caption": "Engineered for speed.",
                        "duration_seconds": 3,
                        "lipsync_mode": "auto",
                    },
                    {
                        "title": "Beat 3 Presenter Opt-Out",
                        "script": "Founder speaking directly to camera at desk.",
                        "caption": "Start free now.",
                        "duration_seconds": 3,
                        "lipsync_mode": "off",
                    },
                ],
                "simulated_beat_scores": {"1": {"1": 0.94}, "2": {"1": 0.93}, "3": {"1": 0.95}},
            },
        )
        assert resp.status_code == 200, resp.text
        data = resp.json()
        assert data["all_benchmarks_passed"] is True
        assert data["models"]["lipsync"] == "gemini-omni-1.2-flash"

        b1, b2, b3 = data["beats"]
        # Beat 1: talking presenter + auto -> omni_12_lipsync_frozen_audio
        assert b1["engine"] == "omni_12_lipsync_frozen_audio"
        assert b1["lipsync_applied"] is True
        assert b1["lipsync_mode"] == "auto"
        assert b1["beat_voiceover_path"]

        # Beat 2: product macro + auto -> stays on gemini_omni_1.2
        assert b2["engine"] == "gemini_omni_1.2"
        assert b2["lipsync_applied"] is False

        # Beat 3: talking founder + explicit off -> stays off on gemini_omni_1.2
        assert b3["engine"] == "gemini_omni_1.2"
        assert b3["lipsync_applied"] is False
        assert b3["lipsync_mode"] == "off"

        # Master video stitched with per_beat_lipsync_aligned and playable audio
        master = data["master_video"]
        assert master["audio_sync_mode"] == "per_beat_lipsync_aligned"
        assert master["lipsync_beats_count"] == 1
        assert master["video_path"] and pathlib.Path(master["video_path"]).is_file()
        created_media.append(pathlib.Path(master["video_path"]))
        m_probe = probe_media_file(master["video_path"])
        assert m_probe["ok"] is True
        assert m_probe["has_audio"] is True
    finally:
        for p in created_media:
            p.unlink(missing_ok=True)


def test_frontend_lipsync_controls_and_strict_dom_hygiene():
    gs_js = (PROJECT_ROOT / "static" / "js" / "guided_studio_app.js").read_text(encoding="utf-8")
    pg_js = (PROJECT_ROOT / "static" / "js" / "pro_graph_dag.js").read_text(encoding="utf-8")

    # Guided Studio controls & payload wiring
    assert "lipsync_mode: 'auto'" in gs_js
    assert "Auto (Talking Shots)" in gs_js
    assert "Always On (Omni 1.2 Flash)" in gs_js
    assert "Off (Standard Motion)" in gs_js
    assert "Lip-Sync: Omni 1.2 Flash Synced" in gs_js
    assert "Lip-Sync Synced" in gs_js

    # Pro Graph inspector & card metadata row
    assert "pg-insp-beat-lipsync" in pg_js
    assert "Omni 1.2 Flash Synced" in pg_js
    assert "Auto (Talking Shots)" in pg_js

    # Strict zero unsafe DOM sinks
    for name, src in (("guided_studio_app.js", gs_js), ("pro_graph_dag.js", pg_js)):
        for sink in (".innerHTML", ".outerHTML", "insertAdjacentHTML", "document.write", "eval("):
            assert sink not in src, f"Unsafe DOM sink {sink} in {name}"
