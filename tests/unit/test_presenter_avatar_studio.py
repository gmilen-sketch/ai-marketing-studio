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

"""Unit tests for AI Marketing Team Presenter Studio (profiles, dual-lane voice/video, compositor, UI hygiene)."""

from __future__ import annotations

import io
import json
import math
import pathlib
import re
import struct
import subprocess
import wave
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from PIL import Image

from app.presenter_avatar_engine import (
    DEFAULT_PRESENTER_ID,
    PresenterStore,
    build_rpc_tts_request_textproto,
    build_lipsync_beat_request,
    build_lipsync_trim_cmd,
    clone_presenter_voice,
    composite_presenter_video,
    decode_rpc_tts_response_to_wav,
    ensure_smooth_scrim_png,
    escape_textproto_bytes,
    generate_presenter_video,
    master_presenter_audio,
    normalize_audio_for_lipsync,
    prepare_lipsync_beats,
    render_lipsync_beat,
    unescape_textproto_bytes,
    validate_presenter_id,
)
from app.studio_api import router as studio_router

PROJECT_ROOT = pathlib.Path(__file__).resolve().parents[2]


def _make_png_bytes(width: int = 320, height: int = 180, color: tuple[int, int, int] = (16, 50, 39)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (width, height), color).save(buf, format="PNG")
    return buf.getvalue()


def _make_wav_bytes(duration_sec: float = 2.0, freq_hz: float = 220.0, sr: int = 24000) -> bytes:
    n = int(round(duration_sec * sr))
    samples = [int(round(6000.0 * math.sin(2.0 * math.pi * freq_hz * (i / sr)))) for i in range(n)]
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(struct.pack(f"<{n}h", *samples))
    return buf.getvalue()


def _write_speech_like_wav(path: pathlib.Path, duration_sec: float = 3.0, sr: int = 24000) -> None:
    n = int(round(duration_sec * sr))
    samples: list[int] = []
    for i in range(n):
        t = i / sr
        if t < 0.4 or t > duration_sec - 0.5:
            samples.append(0)
        else:
            env = 0.5 * (1.0 - math.cos(2.0 * math.pi * 2.5 * t))
            samples.append(int(round(8000.0 * env * math.sin(2.0 * math.pi * 240.0 * t))))
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(struct.pack(f"<{n}h", *samples))


def _make_api_client() -> TestClient:
    app = FastAPI()
    app.include_router(studio_router)
    return TestClient(app)


def test_presenter_store_seeding_and_enrollment_with_consent(tmp_path, monkeypatch):
    presenters_dir = tmp_path / "presenters"
    monkeypatch.setenv("AMS_PRESENTERS_DIR", str(presenters_dir))

    store = PresenterStore()
    seeded = store.ensure_seeded()
    assert seeded["presenter_id"] == DEFAULT_PRESENTER_ID
    assert seeded["consent_confirmed"] is True
    assert pathlib.Path(seeded["portrait_path"]).is_file()
    assert pathlib.Path(seeded["voice_ref_path"]).is_file()
    with Image.open(seeded["portrait_path"]) as im:
        assert im.size == (1280, 720)
    with wave.open(seeded["voice_ref_path"], "rb") as wf:
        assert wf.getnchannels() == 1
        assert wf.getframerate() == 24000
        assert wf.getsampwidth() == 2

    # Reject missing consent
    with pytest.raises(ValueError, match="consent"):
        store.enroll_presenter(
            "No Consent User",
            "PM",
            portrait_bytes=_make_png_bytes(),
            voice_bytes=_make_wav_bytes(),
            consent_confirmed=False,
        )

    # Enroll custom teammate via portrait + voice sample
    enrolled = store.enroll_presenter(
        "Brand Lead Test",
        "Product Marketing Lead",
        portrait_bytes=_make_png_bytes(640, 480),
        voice_bytes=_make_wav_bytes(1.6),
        consent_confirmed=True,
    )
    assert enrolled["name"] == "Brand Lead Test"
    with Image.open(enrolled["portrait_path"]) as im2:
        assert im2.size == (1280, 720)
    with wave.open(enrolled["voice_ref_path"], "rb") as wf2:
        assert wf2.getnchannels() == 1
        assert wf2.getframerate() == 24000

    # API round-trip: GET list, POST enroll 400 without consent, POST enroll 200 with consent, GET portrait 200
    client = _make_api_client()
    r_list = client.get("/api/studio/presenters")
    assert r_list.status_code == 200
    payload = r_list.json()
    assert any(p["presenter_id"] == DEFAULT_PRESENTER_ID for p in payload["presenters"])
    assert "omni_12_lipsync" in payload["engines"]

    r_bad = client.post(
        "/api/studio/presenters/enroll",
        data={"name": "Blocked User", "role": "Marketer", "consent_confirmed": "false"},
        files={
            "portrait_file": ("p.png", _make_png_bytes(), "image/png"),
            "voice_file": ("v.wav", _make_wav_bytes(), "audio/wav"),
        },
    )
    assert r_bad.status_code == 400

    r_ok = client.post(
        "/api/studio/presenters/enroll",
        data={"name": "Elena Cloud", "role": "Cloud Evangelist", "consent_confirmed": "true"},
        files={
            "portrait_file": ("p.png", _make_png_bytes(), "image/png"),
            "voice_file": ("v.wav", _make_wav_bytes(1.5), "audio/wav"),
        },
    )
    assert r_ok.status_code == 200
    new_pid = r_ok.json()["presenter"]["presenter_id"]
    r_port = client.get(f"/api/studio/presenters/{new_pid}/portrait")
    assert r_port.status_code == 200
    assert r_port.headers["content-type"].startswith("image/png")


def test_presenter_id_traversal_rejected_with_403(tmp_path, monkeypatch):
    monkeypatch.setenv("AMS_PRESENTERS_DIR", str(tmp_path / "presenters"))
    client = _make_api_client()

    for evil in ("../escape", "a/b", ".hidden", "..%2fetc", "foo\\bar"):
        with pytest.raises(HTTPException) as exc:
            validate_presenter_id(evil, tmp_path / "presenters")
        assert exc.value.status_code == 403

        r_gen = client.post(
            "/api/studio/presenters/generate",
            json={"presenter_id": evil, "script": "Hello CloudHost", "consent_confirmed": True},
        )
        assert r_gen.status_code == 403

    r_port = client.get("/api/studio/presenters/..%2fetc/portrait")
    assert r_port.status_code in (403, 404)
    r_port2 = client.get("/api/studio/presenters/.hidden/portrait")
    assert r_port2.status_code == 403


def test_vertex_replicated_voice_clone_and_pcm_wrap(tmp_path):
    ref_wav = tmp_path / "ref.wav"
    ref_wav.write_bytes(_make_wav_bytes(1.2))
    out_wav = tmp_path / "out_vertex.wav"

    raw_pcm = b"\x00\x10" * 12000  # 0.5s 24kHz mono PCM16
    mock_client = MagicMock()
    mock_client.models.generate_content.return_value = SimpleNamespace(
        parts=[SimpleNamespace(inline_data=SimpleNamespace(data=raw_pcm, mime_type="audio/L16;rate=24000"))]
    )

    res = clone_presenter_voice(
        "CloudHost runs on Google Cloud C4D compute.",
        ref_wav,
        output_wav_path=out_wav,
        voice_engine="vertex_replicated",
        style="",
        client=mock_client,
    )
    assert res["ok"] is True
    assert res["voice_engine_used"] == "vertex_replicated"
    assert out_wav.is_file()
    with wave.open(str(out_wav), "rb") as wf:
        assert wf.getnchannels() == 1
        assert wf.getframerate() == 24000
        assert wf.getnframes() == 12000

    call_kwargs = mock_client.models.generate_content.call_args.kwargs
    cfg = call_kwargs["config"]
    assert cfg.speech_config.voice_config.replicated_voice_config.mime_type == "audio/wav"
    assert cfg.speech_config.voice_config.replicated_voice_config.voice_sample_audio == ref_wav.read_bytes()
    # Neutral style="" omits speech_metadata on Part
    part0 = call_kwargs["contents"][0].parts[0]
    assert getattr(part0, "speech_metadata", None) is None


def test_rpc_replicated_textproto_and_decode(tmp_path, monkeypatch):
    sample_bytes = b"RIFF\x00\x01\xff\"\\\nWAVDATA"
    escaped = escape_textproto_bytes(sample_bytes)
    assert unescape_textproto_bytes(escaped) == sample_bytes

    req_txt = build_rpc_tts_request_textproto("Hello CloudHost!", sample_bytes, style="")
    assert 'model: "models/gemini-3.8-flash-tts"' in req_txt
    assert "replicated_voice_config {" in req_txt
    assert "speech_metadata" not in req_txt

    pcm_payload = b"\x01\x02" * 6000
    resp_txt = f'candidates {{ content {{ parts {{ inline_data {{ mime_type: "audio/pcm" data: "{escape_textproto_bytes(pcm_payload)}" }} }} }} }}'
    decoded_wav = tmp_path / "rpc_decoded.wav"
    dur = decode_rpc_tts_response_to_wav(resp_txt, decoded_wav)
    assert dur == pytest.approx(0.25, abs=0.01)
    assert decoded_wav.is_file()

    # Mock RPC CLI call inside clone_presenter_voice(..., voice_engine="rpc_replicated")
    ref_wav = tmp_path / "ref.wav"
    ref_wav.write_bytes(_make_wav_bytes(1.0))
    out_wav = tmp_path / "out_rpc_tts.wav"
    monkeypatch.setattr("app.presenter_avatar_engine._resolve_rpc_cli_bin", lambda: "/usr/bin/grpc_cli")

    def _fake_rpc_run(cmd, capture_output=True, text=True, timeout=120):
        out_arg = next(c for c in cmd if c.startswith("--outfile="))
        out_file = pathlib.Path(out_arg.split("=", 1)[1])
        out_file.write_text(resp_txt, encoding="utf-8")
        return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

    monkeypatch.setattr("app.presenter_avatar_engine.subprocess.run", _fake_rpc_run)
    res = clone_presenter_voice(
        "Hello CloudHost!",
        ref_wav,
        output_wav_path=out_wav,
        voice_engine="rpc_replicated",
    )
    assert res["voice_engine_used"] == "rpc_replicated"
    assert res["model_used"] == "models/gemini-3.8-flash-tts"


def test_lipsync_request_trim_cmd_and_omni12_flash_lane(tmp_path):
    portrait = tmp_path / "portrait.png"
    portrait.write_bytes(_make_png_bytes(1280, 720))
    norm_wav = tmp_path / "beat_norm.wav"
    norm_wav.write_bytes(_make_wav_bytes(3.0))

    req = build_lipsync_beat_request(
        portrait,
        norm_wav,
        duration_sec=4.5,
        lead_silence_sec=0.40,
        last_word_end_sec=3.65,
        is_closing_beat=True,
        aspect_ratio="16:9",
    )
    assert req["model"] == "gemini-omni-1.2-flash"
    parts = req["contents"][0]["parts"]
    assert parts[0]["asset_metadata"]["label"] == "first_frame"
    assert parts[1]["asset_metadata"]["label"] == "last_frame"
    assert parts[2]["asset_metadata"]["label"] == "frozen_audio"
    assert parts[2]["inline_data"]["data"] == str(norm_wav.resolve())
    assert req["generation_config"]["video_config"]["resolution"] == "RESOLUTION_RES720"
    assert "CRITICAL CLOSING SILENCE RULE" in parts[3]["text"]
    assert "opening 0.40s of silence" in parts[3]["text"]

    cmd = build_lipsync_trim_cmd("in.mp4", "out.mp4", nframes=72, pad_pre_frames=0)
    cmd_str = " ".join(cmd)
    assert "fps=24:round=near,tpad=stop=30:stop_mode=clone,trim=start_frame=1:end_frame=73,setpts=N/(24*TB)" in cmd_str

    # Mocked Vertex Omni 1.2 Flash (`reference_to_video`)
    tiny_mp4 = tmp_path / "tiny_src.mp4"
    subprocess.check_call([
        "ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "color=c=#103227:s=320x180:r=24:d=2.0",
        "-c:v", "libx264", "-pix_fmt", "yuv420p", str(tiny_mp4),
    ])
    tiny_bytes = tiny_mp4.read_bytes()

    mock_client = MagicMock()
    pending_inter = SimpleNamespace(id="inter_123", status="in_progress")
    done_inter = SimpleNamespace(
        id="inter_123",
        status="completed",
        steps=[SimpleNamespace(type="model_output", content=[SimpleNamespace(type="video", data=tiny_bytes, uri="")])],
    )
    mock_client.interactions.create.return_value = pending_inter
    mock_client.interactions.get.return_value = done_inter

    beat = {
        "id": "b01",
        "wav_path": str(norm_wav),
        "norm_wav_path": str(norm_wav),
        "beat_dur_sec": 3.0,
        "lead_silence_sec": 0.40,
        "last_word_end_sec": 2.40,
        "is_closing_beat": True,
        "pad_pre_sec": 0.0,
    }
    out_beat_mp4 = tmp_path / "beat_omni12.mp4"
    res = render_lipsync_beat(
        beat,
        portrait,
        out_beat_mp4,
        nframes=48,
        video_engine="omni_12_flash",
        client=mock_client,
        poll_interval=0.0,
    )
    assert res["video_engine_used"] == "omni_12_flash"
    assert out_beat_mp4.is_file()
    create_kw = mock_client.interactions.create.call_args.kwargs
    assert create_kw["generation_config"].video_config.task == "reference_to_video"
    assert create_kw["response_format"].resolution == "720p"


def test_audio_master_beat_prep_and_compositor_layouts(tmp_path, monkeypatch):
    presenters_dir = tmp_path / "presenters"
    media_dir = tmp_path / "media"
    monkeypatch.setenv("AMS_PRESENTERS_DIR", str(presenters_dir))

    raw_speech = tmp_path / "raw_speech.wav"
    _write_speech_like_wav(raw_speech, duration_sec=4.0)

    # 1. Master audio (-16 LUFS + room tone)
    master_m4a = tmp_path / "master.m4a"
    master_wav = tmp_path / "master.wav"
    m_res = master_presenter_audio(raw_speech, master_m4a, out_wav_path=master_wav)
    assert -18.5 <= m_res["integrated_lufs"] <= -13.5
    assert master_wav.is_file()
    assert master_m4a.is_file()

    # 2. Input-only headroom norm preserves exact sample count
    norm_wav = tmp_path / "norm205.wav"
    n_res = normalize_audio_for_lipsync(raw_speech, norm_wav)
    with wave.open(str(raw_speech), "rb") as w1, wave.open(str(norm_wav), "rb") as w2:
        assert w1.getnframes() == w2.getnframes() == n_res["sample_count"]
    assert n_res["peak_db"] <= -3.4

    # 3. Beat splitting respects closing beat <= 9.5s & >= 280ms lead silence
    long_wav = tmp_path / "long_speech.wav"
    _write_speech_like_wav(long_wav, duration_sec=15.0)
    beats = prepare_lipsync_beats(long_wav, tmp_path / "beats")
    assert len(beats) >= 2
    assert beats[-1]["beat_dur_sec"] <= 9.6
    for b in beats:
        assert b["lead_silence_sec"] >= 0.25

    # 4. Smooth scrim PNG per-pixel alpha check
    scrim = ensure_smooth_scrim_png(tmp_path / "scrim.png", width=477, height=42, max_alpha=0.48)
    with Image.open(scrim) as sim:
        assert sim.size == (477, 42)
        assert sim.mode == "RGBA"
        assert sim.getpixel((10, 0))[3] == 0
        assert 115 <= sim.getpixel((10, 41))[3] <= 128

    # 5. Deterministic end-to-end presenter video generation for all 3 layouts
    for layout_name, ar, exp_w, exp_h in (
        ("split_screen_meet", "16:9", 1920, 1080),
        ("fullscreen", "9:16", 1080, 1920),
        ("pip_overlay", "16:9", 1920, 1080),
    ):
        res = generate_presenter_video(
            presenter_id=DEFAULT_PRESENTER_ID,
            script="CloudHost delivers fast Google Cloud hosting with twenty-four-seven support.",
            layout=layout_name,
            aspect_ratio=ar,
            voice_engine="deterministic",
            video_engine="deterministic",
            consent_confirmed=True,
            presenters_dir=presenters_dir,
            media_dir=media_dir,
        )
        assert res["status"] == "success"
        assert res["width"] == exp_w
        assert res["height"] == exp_h
        mp4_file = media_dir / res["video_filename"]
        assert mp4_file.is_file()
        probe = json.loads(
            subprocess.check_output(
                ["ffprobe", "-v", "error", "-show_streams", "-of", "json", str(mp4_file)],
                text=True,
            )
        )
        types_present = {s["codec_type"] for s in probe["streams"]}
        assert types_present == {"video", "audio"}


def test_presenter_frontend_xss_and_css_hygiene():
    html_text = (PROJECT_ROOT / "index.html").read_text(encoding="utf-8")
    js_text = (PROJECT_ROOT / "static" / "js" / "presenter_studio_modal.js").read_text(encoding="utf-8")
    css_text = (PROJECT_ROOT / "static" / "css" / "presenter_studio.css").read_text(encoding="utf-8")
    dock_js = (PROJECT_ROOT / "static" / "js" / "studio_telemetry_dock.js").read_text(encoding="utf-8")

    assert "/static/css/presenter_studio.css" in html_text
    assert "/static/js/presenter_studio_modal.js" in html_text
    assert 'id="btn-open-presenter-studio"' in html_text
    assert "ams-open-presenter-btn" in dock_js

    # Zero innerHTML / unsafe DOM sinks / inline style overrides
    for unsafe_sink in (".innerHTML", ".outerHTML", "insertAdjacentHTML", "document.write", "eval("):
        assert unsafe_sink not in js_text, f"Unsafe DOM sink in presenter_studio_modal.js: {unsafe_sink}"
    assert "setAttribute('style'" not in js_text and 'setAttribute("style"' not in js_text

    # Zero inline style= on topbar Team Presenter button
    m_btn = re.search(r'<button[^>]*id="btn-open-presenter-studio"[^>]*>', html_text)
    assert m_btn is not None
    assert "style=" not in m_btn.group(0)

    # Zero CSS gradients or purple/pink colors
    css_rules = re.sub(r"/\*.*?\*/", "", css_text, flags=re.S).lower()
    for banned in ("linear-gradient", "radial-gradient", "conic-gradient", "purple", "#a855f7", "#ec4899"):
        assert banned not in css_rules, f"Banned CSS token {banned} in presenter_studio.css"

    # Commercial studio UI defaults & controls present
    for ui_token in (
        "marketing_commercial",
        "ps-commercial-pack",
        "ps-headline-input",
        "ps-offer-input",
        "ps-cta-input",
        "ps-music-select",
        "ps-pills-input",
    ):
        assert ui_token in js_text, f"Missing commercial control {ui_token} in presenter_studio_modal.js"


def test_ducked_lyria_music_mastering_and_clean_voice_split(tmp_path):
    raw_speech = tmp_path / "raw_commercial_speech.wav"
    _write_speech_like_wav(raw_speech, duration_sec=4.2)

    comm_m4a = tmp_path / "comm_master.m4a"
    comm_wav = tmp_path / "comm_master.wav"
    vo_wav = tmp_path / "voice_only.wav"
    res_comm = master_presenter_audio(
        raw_speech,
        comm_m4a,
        out_wav_path=comm_wav,
        voice_only_wav_path=vo_wav,
        music_bed="auto",
        layout="marketing_commercial",
    )
    assert res_comm["music_bed_used"] == "lyria_upbeat"
    assert -17.5 <= res_comm["integrated_lufs"] <= -14.5
    assert res_comm["true_peak_dbtp"] <= -1.2
    assert vo_wav.is_file() and comm_wav.is_file() and comm_m4a.is_file()

    # Clean voice-only WAV tail stays quiet (-54dB room tone), whereas mixed WAV tail holds music swell
    with wave.open(str(vo_wav), "rb") as w_vo, wave.open(str(comm_wav), "rb") as w_mix:
        sr = w_vo.getframerate()
        n_vo = w_vo.getnframes()
        tail_n = int(1.0 * sr)
        w_vo.setpos(max(0, n_vo - tail_n))
        w_mix.setpos(max(0, w_mix.getnframes() - tail_n))
        vo_tail = struct.unpack(f"<{tail_n * w_vo.getnchannels()}h", w_vo.readframes(tail_n))
        mix_tail = struct.unpack(f"<{tail_n * w_mix.getnchannels()}h", w_mix.readframes(tail_n))
    vo_tail_rms = math.sqrt(sum(s * s for s in vo_tail) / max(len(vo_tail), 1))
    mix_tail_rms = math.sqrt(sum(s * s for s in mix_tail) / max(len(mix_tail), 1))
    assert mix_tail_rms > vo_tail_rms * 5.0

    # Meet layout keeps music_bed="auto" silent (-54 dBFS room tone only)
    meet_m4a = tmp_path / "meet_master.m4a"
    res_meet = master_presenter_audio(
        raw_speech,
        meet_m4a,
        music_bed="auto",
        layout="split_screen_meet",
    )
    assert res_meet["music_bed_used"] == "none"


def test_marketing_commercial_4_scene_16_9_and_9_16(tmp_path, monkeypatch):
    presenters_dir = tmp_path / "presenters"
    media_dir = tmp_path / "media"
    monkeypatch.setenv("AMS_PRESENTERS_DIR", str(presenters_dir))

    custom_pills = ["Fast NVMe Edge Cache", "Zero-Downtime Migrations", "AI Shield Protection"]
    for ar, exp_w, exp_h in (("16:9", 1920, 1080), ("9:16", 1080, 1920)):
        res = generate_presenter_video(
            presenter_id=DEFAULT_PRESENTER_ID,
            script=(
                "Tired of slow pages costing you customers? Switch to managed cloud hosting "
                "for blazing speed, AI security, and twenty-four-seven expert care. Launch faster today."
            ),
            aspect_ratio=ar,
            voice_engine="deterministic",
            video_engine="deterministic",
            headline="Launch Faster on Cloud",
            offer_badge="UP TO 40% FASTER TTFB",
            cta_text="Migrate Free Now",
            feature_pills=custom_pills,
            consent_confirmed=True,
            presenters_dir=presenters_dir,
            media_dir=media_dir,
        )
        assert res["status"] == "success"
        assert res["layout"] == "marketing_commercial"
        assert res["commercial_scenes"] == 4
        assert res["music_bed_used"] == "lyria_upbeat"
        assert res["width"] == exp_w
        assert res["height"] == exp_h
        assert res["headline"] == "Launch Faster on Cloud"
        assert res["offer_badge"] == "UP TO 40% FASTER TTFB"
        assert res["cta_text"] == "Migrate Free Now"
        assert res["feature_pills"] == custom_pills

        mp4_file = media_dir / res["video_filename"]
        probe = json.loads(
            subprocess.check_output(
                ["ffprobe", "-v", "error", "-show_streams", "-of", "json", str(mp4_file)],
                text=True,
            )
        )
        v_s = next(s for s in probe["streams"] if s["codec_type"] == "video")
        a_s = next(s for s in probe["streams"] if s["codec_type"] == "audio")
        assert abs(float(v_s["duration"]) - float(a_s["duration"])) < 0.08


def test_presenter_api_commercial_defaults_and_creative_payload(tmp_path, monkeypatch):
    monkeypatch.setenv("AMS_PRESENTERS_DIR", str(tmp_path / "presenters"))
    captured: dict[str, object] = {}

    def _fake_generate(**kwargs):
        captured.update(kwargs)
        return {
            "status": "success",
            "presenter_id": kwargs["presenter_id"],
            "layout": kwargs["layout"],
            "aspect_ratio": kwargs["aspect_ratio"],
            "video_url": "/media/fake.mp4",
            "audio_url": "/media/fake.wav",
            "video_filename": "fake.mp4",
            "audio_filename": "fake.wav",
            "width": 1920,
            "height": 1080,
            "duration_sec": 12.0,
            "nb_frames": 288,
            "beat_count": 2,
            "voice_engine_used": "deterministic",
            "voice_model_used": "deterministic_offline",
            "video_engine_used": "deterministic",
            "video_model_used": "ffmpeg",
            "audio_lufs": -16.0,
            "audio_true_peak_dbtp": -1.5,
            "music_bed_used": "lyria_upbeat",
            "commercial_scenes": 4,
        }

    monkeypatch.setattr("app.routers.presenter_studio.generate_presenter_video", _fake_generate)
    client = _make_api_client()
    r = client.post(
        "/api/studio/presenters/generate",
        json={
            "presenter_id": DEFAULT_PRESENTER_ID,
            "script": "Launch faster today with managed cloud hosting.",
            "headline": "Scale Without Limits",
            "offer_badge": "NEW C4D TIER",
            "cta_text": "Deploy Now",
            "feature_pills": "Instant Cache, AI WAF, 24/7 Experts",
            "consent_confirmed": True,
        },
    )
    assert r.status_code == 200
    assert captured["layout"] == "marketing_commercial"
    assert captured["music_bed"] == "auto"
    assert captured["headline"] == "Scale Without Limits"
    assert captured["offer_badge"] == "NEW C4D TIER"
    assert captured["cta_text"] == "Deploy Now"
    assert captured["feature_pills"] == ["Instant Cache", "AI WAF", "24/7 Experts"]

