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
Role: Unit & FastAPI Integration Test Suite for Assets Vault Spokesperson Studio (`tests/unit/test_vault_spokesperson_workflow.py`).
Purpose: Verifies Shard 03 marketer reference calibration (`calibrate_spokesperson_reference`),
  inline cloned-voice TTS with graceful preset fallback (`synthesize_cloned_spokesperson_tts`),
  guided spokesperson enrollment (`POST /api/studio/presenters/enroll-guided`, `GET /api/studio/presenters`),
  spokesperson hero-lock + cloned-voice lip-sync DAG execution (`POST /api/studio/dag/video-benchmark-pipeline`),
  and strict DOM/CSS/privacy hygiene across all spokesperson wizard and Studio/Pro Graph frontend files.
How It Is Used: Executed via `uv run pytest tests/unit/test_vault_spokesperson_workflow.py -q`.
"""

from __future__ import annotations

import array
import io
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

from app.dag_runner import (
    DAGExecutionCache,
    DAGRunner,
    build_studio_dag_handlers,
    create_dag_router,
)
from app.lipsync_engine import (
    SAMPLE_RATE_HZ,
    _escape_textproto_bytes,
    apply_pronunciation_overrides,
    build_lipsync_video_request,
    calibrate_spokesperson_reference,
    synthesize_cloned_spokesperson_tts,
)
from app.presenter_avatar_engine import PresenterStore
from app.studio_api import router as studio_router
import server as server_mod

PROJECT_ROOT = pathlib.Path(__file__).resolve().parents[2]


def _make_synthetic_webcam_mp4(
    dst: pathlib.Path,
    *,
    duration_sec: float = 3.5,
    width: int = 1280,
    height: int = 720,
) -> pathlib.Path:
    ffmpeg = shutil.which("ffmpeg")
    assert ffmpeg, "ffmpeg must be installed for spokesperson calibration tests"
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
            f"testsrc2=size={width}x{height}:rate=24:duration={duration_sec:.3f}",
            "-f",
            "lavfi",
            "-i",
            f"sine=frequency=240:sample_rate=24000:duration={duration_sec:.3f}",
            "-af",
            "volume=-14dB",
            "-c:v",
            "libx264",
            "-preset",
            "ultrafast",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-b:a",
            "128k",
            "-shortest",
            str(dst),
        ],
        check=True,
    )
    return dst


def _write_speech_wav(path: pathlib.Path, *, duration_sec: float = 2.0, amp: float = 0.25) -> pathlib.Path:
    n = int(round(duration_sec * SAMPLE_RATE_HZ))
    samples = array.array("h", [0] * n)
    for i in range(n):
        t = i / float(SAMPLE_RATE_HZ)
        env = 0.75 + 0.25 * math.sin(2.0 * math.pi * 3.0 * t)
        val = amp * env * math.sin(2.0 * math.pi * 230.0 * t)
        samples[i] = max(-32767, min(32767, int(round(val * 32767.0))))
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(SAMPLE_RATE_HZ)
        wf.writeframes(samples.tobytes())
    return path


def _make_photo_bytes(width: int = 800, height: int = 600) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (width, height), color=(28, 52, 46)).save(buf, format="JPEG", quality=92)
    return buf.getvalue()


def _build_studio_client() -> TestClient:
    app = FastAPI()
    app.include_router(studio_router)
    return TestClient(app)


def test_calibrate_spokesperson_reference_from_mp4_and_photo_audio(tmp_path):
    webcam_mp4 = _make_synthetic_webcam_mp4(tmp_path / "marketer_webcam.mp4", duration_sec=3.6)
    out_wav = tmp_path / "voice_ref_24k.wav"
    out_hero = tmp_path / "hero_1280x720.jpg"

    cal = calibrate_spokesperson_reference(
        str(webcam_mp4),
        out_voice_ref_wav=str(out_wav),
        out_hero_jpg=str(out_hero),
        start_sec=0.0,
        duration_sec=24.0,
    )
    assert cal["ok"] is True
    assert out_wav.is_file() and out_hero.is_file()
    assert cal["hero_width"] == 1280 and cal["hero_height"] == 720
    assert cal["sample_rate"] == 24000 and cal["channels"] == 1
    assert 1.5 <= cal["voice_duration_sec"] <= 28.0
    assert cal["active_rms_dbfs"] > -40.0
    assert cal["clipping_detected"] is False
    assert cal["ideal_20_28s"] is False
    assert cal["readiness_tier"] in {"usable_short", "ideal_20_28s"}

    with wave.open(str(out_wav), "rb") as wf:
        assert wf.getnchannels() == 1
        assert wf.getsampwidth() == 2
        assert wf.getframerate() == 24000
        assert wf.getnframes() / float(wf.getframerate()) <= 28.0

    with Image.open(out_hero) as im:
        assert im.size == (1280, 720)
        assert im.format == "JPEG"

    # Ideal 20-28s readiness window + <=28s hard clamp on a 30s audio sample
    long_wav = _write_speech_wav(tmp_path / "long_30s.wav", duration_sec=30.0, amp=0.18)
    photo_file = tmp_path / "headshot.jpg"
    photo_file.write_bytes(_make_photo_bytes(900, 900))
    cal_long = calibrate_spokesperson_reference(
        "",
        out_voice_ref_wav=str(tmp_path / "long_ref.wav"),
        out_hero_jpg=str(tmp_path / "long_hero.jpg"),
        duration_sec=35.0,  # Must be clamped <= 28.0s
        photo_path=str(photo_file),
        audio_path=str(long_wav),
    )
    assert cal_long["ok"] is True
    assert cal_long["voice_duration_sec"] <= 28.0
    assert cal_long["ideal_20_28s"] is True
    assert cal_long["readiness_tier"] == "ideal_20_28s"
    with Image.open(tmp_path / "long_hero.jpg") as im_l:
        assert im_l.size == (1280, 720)


def test_synthesize_cloned_spokesperson_tts_overrides_rpc_and_fallback(tmp_path, monkeypatch):
    # 1. Inline pronunciation override + zero colon-prefix prompt leakage
    resolved = apply_pronunciation_overrides(
        "Style: energetic: Launch CloudHost Antigravity campaigns faster.",
        {"Antigravity": "Anti-Gravity", "CloudHost": "Cloud-Host"},
    )
    assert "Style:" not in resolved
    assert "Anti-Gravity" in resolved
    assert "Cloud-Host" in resolved

    ref_wav = _write_speech_wav(tmp_path / "ref_24k.wav", duration_sec=2.0)
    out_cloned = tmp_path / "cloned_out.wav"
    captured_textproto: list[str] = []

    pcm_payload = b"\x10\x04" * 12000  # 0.5s 24kHz mono PCM16
    resp_textproto = (
        'candidates { content { parts { inline_data { mime_type: "audio/pcm" '
        f'data: "{_escape_textproto_bytes(pcm_payload)}" '
        "} } } }"
    )

    def _mock_rpc_cli(cmd: list[str]):
        assert "generativelanguage.googleapis.com:443" in cmd
        assert "google.ai.generativelanguage.v1beta.GenerativeService.GenerateContent" in cmd
        in_arg = next(a for a in cmd if a.startswith("--infile=")).split("=", 1)[1]
        out_arg = next(a for a in cmd if a.startswith("--outfile=")).split("=", 1)[1]
        req_txt = pathlib.Path(in_arg).read_text(encoding="utf-8")
        captured_textproto.append(req_txt)
        pathlib.Path(out_arg).write_text(resp_textproto, encoding="utf-8")
        return SimpleNamespace(returncode=0, stdout="", stderr="")

    res = synthesize_cloned_spokesperson_tts(
        "Meet Antigravity for faster marketing launches.",
        voice_ref_wav=str(ref_wav),
        out_wav=str(out_cloned),
        pronunciation_overrides={"Antigravity": "Anti-Gravity"},
        run_cmd_fn=_mock_rpc_cli,
    )
    assert res["ok"] is True
    assert res["voice_cloned"] is True
    assert res["fallback_to_preset_tts"] is False
    assert res["model_used"] == "models/gemini-3.8-flash-tts"
    assert "Anti-Gravity" in res["spoken_text_resolved"]
    assert out_cloned.is_file()
    with wave.open(str(out_cloned), "rb") as wf:
        assert wf.getframerate() == 24000
        assert wf.getnchannels() == 1
        assert wf.getnframes() == 12000

    assert len(captured_textproto) == 1
    assert 'model: "models/gemini-3.8-flash-tts"' in captured_textproto[0]
    assert "replicated_voice_config {" in captured_textproto[0]
    assert "speech_metadata" not in captured_textproto[0]  # Neutral style="" invariant
    assert "Anti-Gravity" in captured_textproto[0]

    # 2. Graceful fallback to preset Gemini 3.8 TTS when RPC CLI is unavailable
    out_fb = tmp_path / "fallback_out.wav"

    def _fake_preset_tts(text, *, voice_name="Aoede", style="", output_path=None):
        _write_speech_wav(pathlib.Path(output_path), duration_sec=1.2)
        return {
            "ok": True,
            "path": str(output_path),
            "engine": "gemini_native_tts",
            "model_used": "gemini-3.8-flash-tts",
        }

    monkeypatch.setattr("app.genai_media_engines.synthesize_native_tts", _fake_preset_tts)
    res_fb = synthesize_cloned_spokesperson_tts(
        "Fallback spoken line for Cloud Run.",
        voice_ref_wav=str(ref_wav),
        out_wav=str(out_fb),
        rpc_cli_bin="",
        run_cmd_fn=None,
    )
    assert res_fb["ok"] is True
    assert res_fb["voice_cloned"] is False
    assert res_fb["fallback_to_preset_tts"] is True
    assert res_fb["reason"] == "rpc_cli_unavailable"
    assert out_fb.is_file()


def test_enroll_guided_spokesperson_api_consent_persistence_and_media_routes(tmp_path, monkeypatch):
    monkeypatch.setenv("AMS_PRESENTERS_DIR", str(tmp_path / "presenters"))
    client = _build_studio_client()

    mp4_path = _make_synthetic_webcam_mp4(tmp_path / "guided_clip.mp4", duration_sec=3.0)
    mp4_bytes = mp4_path.read_bytes()

    # 1. Reject missing/false consent with HTTP 400
    r_no_consent = client.post(
        "/api/studio/presenters/enroll-guided",
        data={
            "display_name": "Jordan Lee",
            "role": "Demand Gen Lead",
            "posture": "seated",
            "eyewear_enabled": "false",
            "consent_confirmed": "false",
        },
        files={"media_file": ("clip.mp4", mp4_bytes, "video/mp4")},
    )
    assert r_no_consent.status_code == 400

    # 2. Enroll via uploaded MP4 with consent_confirmed=true & default eyewear_enabled=false
    r_ok = client.post(
        "/api/studio/presenters/enroll-guided",
        data={
            "display_name": "Jordan Lee",
            "role": "Demand Gen Lead",
            "posture": "standing",
            "pronunciation_overrides_json": json.dumps({"EdgeCache": "Edge-Cache"}),
            "consent_confirmed": "true",
        },
        files={"media_file": ("clip.mp4", mp4_bytes, "video/mp4")},
    )
    assert r_ok.status_code == 200, r_ok.text
    prof = r_ok.json()["presenter"]
    pid = prof["presenter_id"]
    assert prof["display_name"] == "Jordan Lee"
    assert prof["role"] == "Demand Gen Lead"
    assert prof["posture"] == "standing"
    assert prof["eyewear_enabled"] is False
    assert prof["consent_recorded"] is True
    assert prof["explainer_calibrated"] is True
    assert prof["pronunciation_overrides"] == {"EdgeCache": "Edge-Cache"}
    assert prof["hero_image_url"] == f"/api/studio/presenters/{pid}/hero"
    assert pathlib.Path(prof["voice_ref_wav"]).is_file()
    assert prof["voice_duration_sec"] >= 1.5

    # 3. Persists into GET /api/studio/presenters & serves /hero + /voice
    r_list = client.get("/api/studio/presenters")
    assert r_list.status_code == 200
    listed = r_list.json()["presenters"]
    matched = [p for p in listed if p["presenter_id"] == pid]
    assert len(matched) == 1
    assert matched[0]["display_name"] == "Jordan Lee"
    assert matched[0]["explainer_calibrated"] is True

    r_hero = client.get(f"/api/studio/presenters/{pid}/hero")
    assert r_hero.status_code == 200
    assert r_hero.headers["content-type"].startswith("image/jpeg")

    r_voice = client.get(f"/api/studio/presenters/{pid}/voice")
    assert r_voice.status_code == 200
    assert r_voice.headers["content-type"].startswith("audio/wav")

    # 4. Also supports photo + audio fallback upload
    wav_bytes = _write_speech_wav(tmp_path / "sample.wav", duration_sec=2.0).read_bytes()
    r_pair = client.post(
        "/api/studio/presenters/enroll-guided",
        data={
            "display_name": "Samira Patel",
            "role": "Brand Director",
            "consent_confirmed": "true",
        },
        files={
            "photo": ("headshot.jpg", _make_photo_bytes(), "image/jpeg"),
            "audio": ("voice.wav", wav_bytes, "audio/wav"),
        },
    )
    assert r_pair.status_code == 200, r_pair.text
    assert r_pair.json()["presenter"]["eyewear_enabled"] is False
    assert r_pair.json()["presenter"]["explainer_calibrated"] is True

    # 5. Rejects traversal on new hero/voice routes
    assert client.get("/api/studio/presenters/.hidden/hero").status_code == 403
    assert client.get("/api/studio/presenters/.hidden/voice").status_code == 403


def test_dag_pipeline_with_enrolled_spokesperson_locks_hero_and_clones_voice_only_on_talking_beats(
    tmp_path, monkeypatch
):
    presenters_dir = tmp_path / "presenters"
    monkeypatch.setenv("AMS_PRESENTERS_DIR", str(presenters_dir))

    store = PresenterStore(presenters_dir)
    mp4_path = _make_synthetic_webcam_mp4(tmp_path / "spokes.mp4", duration_sec=3.0)
    enrolled = store.enroll_guided_spokesperson(
        "Taylor Morgan",
        "Product Marketing Lead",
        video_bytes=mp4_path.read_bytes(),
        posture="seated",
        eyewear_enabled=False,
        pronunciation_overrides={"CloudBoost": "Cloud-Boost"},
        consent_confirmed=True,
        media_ext=".mp4",
    )
    pid = enrolled["presenter_id"]
    hero_path = enrolled["hero_image_path"]

    created_media: list[pathlib.Path] = []
    nb3_calls: list[dict] = []
    cloned_tts_calls: list[dict] = []
    lipsync_calls: list[dict] = []
    std_omni_calls: list[dict] = []

    def _fake_nb3(prompt_text, **kwargs):
        nb3_calls.append({"prompt": prompt_text, "refs": kwargs.get("reference_image_paths")})
        out_p = pathlib.Path(kwargs["output_path"])
        out_p.parent.mkdir(parents=True, exist_ok=True)
        Image.new("RGB", (1280, 720), color=(20, 34, 48)).save(out_p)
        created_media.append(out_p)
        return {"ok": True, "path": str(out_p), "engine": "nano_banana_3"}

    def _fake_cloned_tts(text, **kwargs):
        cloned_tts_calls.append({"text": text, **kwargs})
        out_p = pathlib.Path(kwargs["out_wav"])
        _write_speech_wav(out_p, duration_sec=1.8)
        created_media.append(out_p)
        return {
            "ok": True,
            "path": str(out_p),
            "voice_cloned": True,
            "fallback_to_preset_tts": False,
            "engine": "rpc_replicated_gemini_38_tts",
            "model_used": "models/gemini-3.8-flash-tts",
        }

    def _fake_lipsync_video(**kwargs):
        lipsync_calls.append(dict(kwargs))
        # Verify Shard 03 prompt contract when building Omni 1.2 Flash request with spokesperson_profile
        req_check = build_lipsync_video_request(
            prompt=kwargs["prompt"],
            first_frame_jpg=kwargs["first_frame_path"],
            frozen_audio_wav=kwargs["dry_tts_wav"],
            lead_s=0.36,
            speech_end_s=2.1,
            duration_sec=2.6,
            aspect_ratio=kwargs.get("aspect_ratio", "16:9"),
            spokesperson_profile=kwargs.get("spokesperson_profile"),
        )
        req_txt = req_check["contents"][0]["parts"][2]["text"].lower()
        assert "zero mid-sentence smiles" in req_txt
        assert "hands resting calmly down" in req_txt
        assert "eyewear" not in req_txt and "glasses" not in req_txt

        out_p = pathlib.Path(kwargs["output_path"])
        out_p.parent.mkdir(parents=True, exist_ok=True)
        _make_synthetic_webcam_mp4(out_p, duration_sec=2.5)
        aligned_vo = out_p.parent / f"{out_p.stem}_vo_aligned.wav"
        _write_speech_wav(aligned_vo, duration_sec=2.5)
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
            "start_frame": 0,
        }

    def _fake_std_omni(prompt_text, **kwargs):
        std_omni_calls.append({"prompt": prompt_text, **kwargs})
        out_p = pathlib.Path(kwargs["output_path"])
        out_p.parent.mkdir(parents=True, exist_ok=True)
        _make_synthetic_webcam_mp4(out_p, duration_sec=3.0)
        created_media.append(out_p)
        return {
            "ok": True,
            "path": str(out_p),
            "engine": "gemini_omni_1.2",
            "interaction_id": "int_broll_ok",
        }

    monkeypatch.setattr("app.genai_media_engines.generate_nano_banana_image", _fake_nb3)
    monkeypatch.setattr("app.lipsync_engine.synthesize_cloned_spokesperson_tts", _fake_cloned_tts)
    monkeypatch.setattr("app.lipsync_engine.generate_lipsynced_beat_video", _fake_lipsync_video)
    monkeypatch.setattr("app.genai_media_engines.generate_omni_or_veo_video", _fake_std_omni)
    monkeypatch.setattr(
        "app.decision_benchmark_gate.inspect_keyframe_physical_realism",
        lambda *a, **kw: {"passed": True, "score_pct": 95.0, "defects": [], "fix_instruction": "", "judge_mode": "mock"},
    )

    runner = DAGRunner(cache=DAGExecutionCache(max_entries=64))
    app = FastAPI()
    app.include_router(create_dag_router(runner, build_studio_dag_handlers(), prefix="/api/studio/dag"))
    tc = TestClient(app)

    try:
        resp = tc.post(
            "/api/studio/dag/video-benchmark-pipeline",
            json={
                "campaign_name": "Spokesperson Vault Launch",
                "aspect_ratio": "16:9",
                "presenter_id": pid,
                "live_media": True,
                "render_media": True,
                "enable_captions": True,
                "enable_tts": True,
                "beats": [
                    {
                        "title": "Beat 1 Spokesperson Hook",
                        "script": "Spokesperson speaking directly to camera introducing CloudBoost speed.",
                        "caption": "Meet CloudBoost in action.",
                        "duration_seconds": 3,
                        "lipsync_mode": "auto",
                    },
                    {
                        "title": "Beat 2 Product Macro B-Roll",
                        "script": "Macro studio shot of sleek hardware console on clean plinth.",
                        "caption": "Three times faster loads.",
                        "duration_seconds": 3,
                        "lipsync_mode": "auto",
                    },
                ],
                "simulated_beat_scores": {"1": {"1": 0.94}, "2": {"1": 0.92}},
            },
        )
        assert resp.status_code == 200, resp.text
        data = resp.json()
        assert data["presenter_id"] == pid
        assert data["presenter_name"] == "Taylor Morgan"

        b1, b2 = data["beats"]
        # Beat 1: talking beat -> spokesperson hero locked (0 NB3 face regen), cloned voice + Omni 1.2 Flash lip-sync
        assert b1["presenter_id"] == pid
        assert b1["presenter_name"] == "Taylor Morgan"
        assert b1["voice_cloned"] is True
        assert b1["lipsync_applied"] is True
        assert b1["engine"] == "omni_12_lipsync_frozen_audio"
        assert b1["first_frame_path"] == hero_path

        # Beat 2: B-roll -> stays on standard NB3 + Omni 1.2 without spokesperson face lock
        assert b2["presenter_id"] == ""
        assert b2["voice_cloned"] is False
        assert b2["lipsync_applied"] is False
        assert b2["engine"] == "gemini_omni_1.2"

        # Exactly 1 NB3 call (Beat 2 only, with zero spokesperson face leaked into reference_image_paths!)
        assert len(nb3_calls) == 1
        assert nb3_calls[0]["refs"] is None
        assert len(cloned_tts_calls) == 1
        assert cloned_tts_calls[0]["voice_ref_wav"] == enrolled["voice_ref_wav"]
        assert cloned_tts_calls[0]["pronunciation_overrides"] == {"CloudBoost": "Cloud-Boost"}
        assert len(lipsync_calls) == 1
        assert lipsync_calls[0]["first_frame_path"] == hero_path
        assert len(std_omni_calls) == 1

        if data.get("master_video") and data["master_video"].get("video_path"):
            created_media.append(pathlib.Path(data["master_video"]["video_path"]))
    finally:
        for p in created_media:
            p.unlink(missing_ok=True)


def test_vault_spokesperson_static_serving_dom_css_hygiene_and_user_agnostic_guard():
    client = TestClient(server_mod.app)

    for asset_path, expected_ct in (
        ("/static/js/vault_spokesperson_wizard.js", "javascript"),
        ("/static/css/vault_spokesperson_wizard.css", "text/css"),
        ("/static/js/guided_studio_app.js", "javascript"),
        ("/static/js/pro_graph_dag.js", "javascript"),
    ):
        resp = client.get(asset_path)
        assert resp.status_code == 200, f"Failed static serve for {asset_path}: {resp.status_code}"
        assert expected_ct in resp.headers.get("content-type", "")

    vsw_js = (PROJECT_ROOT / "static" / "js" / "vault_spokesperson_wizard.js").read_text(encoding="utf-8")
    vsw_css = (PROJECT_ROOT / "static" / "css" / "vault_spokesperson_wizard.css").read_text(encoding="utf-8")
    gs_js = (PROJECT_ROOT / "static" / "js" / "guided_studio_app.js").read_text(encoding="utf-8")
    pg_js = (PROJECT_ROOT / "static" / "js" / "pro_graph_dag.js").read_text(encoding="utf-8")
    ls_py = (PROJECT_ROOT / "app" / "lipsync_engine.py").read_text(encoding="utf-8")
    html_txt = (PROJECT_ROOT / "index.html").read_text(encoding="utf-8")

    # 1. Zero unsafe DOM sinks across all wizard & Studio/Pro Graph JS files
    for fname, src in (
        ("vault_spokesperson_wizard.js", vsw_js),
        ("guided_studio_app.js", gs_js),
        ("pro_graph_dag.js", pg_js),
    ):
        for sink in (".innerHTML", ".outerHTML", "insertAdjacentHTML", "document.write", "eval("):
            assert sink not in src, f"Unsafe DOM sink {sink} found in {fname}"

    # 2. Zero CSS gradients or purple/pink tokens + >= 12px font floor in vault_spokesperson_wizard.css
    css_rules = re.sub(r"/\*.*?\*/", "", vsw_css, flags=re.S).lower()
    for banned in ("linear-gradient", "radial-gradient", "conic-gradient", "purple", "pink", "#a855f7", "#ec4899"):
        assert banned not in css_rules, f"Banned CSS token {banned!r} in vault_spokesperson_wizard.css"

    font_sizes = [float(m) for m in re.findall(r"font-size\s*:\s*([0-9.]+)px", css_rules)]
    assert font_sizes, "Expected explicit font-size rules in vault_spokesperson_wizard.css"
    assert min(font_sizes) >= 12.0, f"Font size below 12px floor detected: {min(font_sizes)}px"

    # 3. 100% user-agnostic: zero hardcoded personal identifiers or persona traits in new/edited files
    import hashlib as _hl
    import re as _re

    _blocked_hashes = {
        "f4cdde86ce9ba1f27679ca97cd4412ffb8cbb02716a6f066339130d554160baf",
        "788b532e2ef47c80d6221b8d33f7f446b9bf3f05c838a463313d6c87c1182c7d",
    }
    for fname, src in (
        ("vault_spokesperson_wizard.js", vsw_js),
        ("vault_spokesperson_wizard.css", vsw_css),
        ("lipsync_engine.py", ls_py),
        ("guided_studio_app.js", gs_js),
        ("pro_graph_dag.js", pg_js),
    ):
        low = src.lower()
        assert "stubble" not in low, f"Personal persona trait leaked into {fname}"
        for tok in set(_re.findall(r"[a-z0-9_]{4,}", low)):
            assert _hl.sha256(tok.encode("utf-8")).hexdigest() not in _blocked_hashes, (
                f"Personal identifier leaked into {fname}"
            )

    # 4. Wiring contracts across HTML, Guided Studio, and Pro Graph
    for hook in (
        "/static/css/vault_spokesperson_wizard.css",
        "/static/js/vault_spokesperson_wizard.js",
        'id="btn-mode-vault"',
        'id="assets-vault"',
        'id="gs-input-presenter"',
        'id="gs-btn-record-spokesperson"',
    ):
        assert hook in html_txt, f"Missing expected HTML hook {hook!r}"

    assert "presenter_id" in gs_js
    assert "Cloned Voice + Omni 1.2 Flash" in gs_js
    assert "pg-insp-presenter" in pg_js
    assert "Cloned Voice + Omni 1.2 Flash" in pg_js
    assert "/api/studio/presenters/enroll-guided" in vsw_js
    assert "vault-spokesperson-studio" in vsw_js
