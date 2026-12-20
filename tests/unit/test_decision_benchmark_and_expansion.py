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

"""Unit & API tests for All-Google 4-Model Video Benchmark Loop, Dynamic DAG Expansion, and App Mode assets."""

from __future__ import annotations

import pathlib
import re
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app import model_router
from app.dag_runner import DAGExecutionCache, DAGRunner, build_studio_dag_handlers, create_dag_router
from app.decision_benchmark_gate import (
    MARKETING_BENCHMARK_CRITERIA,
    build_decision1_benchmark_payload,
    diagnose_benchmark_failures_with_gemini4,
    evaluate_video_marketing_benchmarks,
)
from app.genai_media_engines import generate_omni_or_veo_video
from app.studio_api import router as studio_router
import server as server_mod

PROJECT_ROOT = pathlib.Path(__file__).resolve().parents[2]


def _make_uniform_decisions(prob: float, readiness: float | None = None) -> dict:
    out = {c.key: {"noul": prob, "confidence": max(prob, 1.0 - prob)} for c in MARKETING_BENCHMARK_CRITERIA}
    out["broadcast_readiness"] = {"score": readiness if readiness is not None else round(prob * 4.0, 3)}
    return {"decisions": out, "usage": {"total_input_tokens": 1240, "total_output_tokens": 0}}


def test_decision_model_router_and_health_catalog(monkeypatch):
    monkeypatch.delenv("AMS_DECISION_MODEL", raising=False)
    assert model_router.get_decision_model() == "gemini-decision-1"
    catalog = model_router.get_health_model_catalog()
    assert catalog["models"]["decision"] == "gemini-decision-1"
    assert model_router.resolve_profile_models("Balanced_Production")["decision_model"] == "gemini-decision-1"

    monkeypatch.setenv("AMS_DECISION_MODEL", "gemini-decision-1-custom")
    assert model_router.get_decision_model() == "gemini-decision-1-custom"


def test_decision1_payload_and_three_way_routing(tmp_path):
    kf = tmp_path / "hero.png"
    kf.write_bytes(b"\x89PNG\r\n\x1a\nfake")
    vid = tmp_path / "beat.mp4"
    vid.write_bytes(b"ftypmp42fakevideo")

    payload = build_decision1_benchmark_payload(
        prompt="3s scroll-stop hook for CloudHost speed",
        brand_rules="Emerald brand palette, crisp CTA",
        aspect_ratio="9:16",
        video_path=str(vid),
        keyframe_paths=[str(kf)],
    )
    assert payload["model"] == "gemini-decision-1"
    assert len(payload["questions"]) == len(MARKETING_BENCHMARK_CRITERIA) + 1
    assert any(p["type"] == "video" for p in payload["input"])
    assert any(p["type"] == "image" for p in payload["input"])

    # 1. SDK path -> PASS (>=0.85)
    fake_sdk_client = MagicMock()
    fake_sdk_client.decisions.create.return_value = _make_uniform_decisions(0.92)
    pass_res = evaluate_video_marketing_benchmarks(
        prompt="Hero spot",
        video_path=str(vid),
        client=fake_sdk_client,
    )
    assert pass_res["judge_mode"] == "gemini_decision_1_sdk"
    assert pass_res["passed"] is True
    assert pass_res["route_action"] == "PASS"
    assert pass_res["total_output_tokens"] == 0

    # 2. REST path -> SURGICAL_OMNI_EDIT (0.60..0.85)
    def _mock_post_edit(url, headers, json, timeout):
        assert url.endswith("/v1beta/decisions")
        return SimpleNamespace(status_code=200, json=lambda: _make_uniform_decisions(0.73))

    edit_res = evaluate_video_marketing_benchmarks(
        prompt="Needs polish",
        video_path=str(vid),
        http_post_fn=_mock_post_edit,
    )
    assert edit_res["judge_mode"] == "gemini_decision_1_rest"
    assert edit_res["passed"] is False
    assert edit_res["route_action"] == "SURGICAL_OMNI_EDIT"

    # 3. REST path -> REGENERATE_NB3_ANCHOR (<0.60)
    def _mock_post_rebuild(url, headers, json, timeout):
        return SimpleNamespace(status_code=200, json=lambda: _make_uniform_decisions(0.45))

    rebuild_res = evaluate_video_marketing_benchmarks(
        prompt="Broken logo",
        video_path=str(vid),
        http_post_fn=_mock_post_rebuild,
    )
    assert rebuild_res["passed"] is False
    assert rebuild_res["route_action"] == "REGENERATE_NB3_ANCHOR"

    diag = diagnose_benchmark_failures_with_gemini4(
        edit_res, original_prompt="Original beat prompt", client=None
    )
    assert diag["surgical_edit_prompt"]
    assert diag["keyframe_anchor_prompt"]


def test_omni_video_previous_interaction_id_and_keyframes(tmp_path):
    kf_first = tmp_path / "first.png"
    kf_last = tmp_path / "last.png"
    kf_first.write_bytes(b"\x89PNG\r\n\x1a\nfirst")
    kf_last.write_bytes(b"\x89PNG\r\n\x1a\nlast")
    out_mp4 = tmp_path / "edited.mp4"

    captured_kwargs = {}

    class _FakeInteractions:
        def create(self, **kwargs):
            captured_kwargs.update(kwargs)
            return SimpleNamespace(
                id="int_omni_turn_2",
                status="completed",
                steps=[
                    SimpleNamespace(
                        type="model_output",
                        content=[SimpleNamespace(type="video", data=b"MP4BYTES", uri="")],
                    )
                ],
            )

        def get(self, id):
            raise AssertionError("Should not poll already-completed interaction")

    fake_client = SimpleNamespace(interactions=_FakeInteractions())
    res = generate_omni_or_veo_video(
        "Tighten headline contrast and smooth camera dolly",
        task="edit",
        first_frame_path=str(kf_first),
        last_frame_path=str(kf_last),
        previous_interaction_id="int_omni_turn_1",
        model_choice="gemini-omni-1.2-flash",
        output_path=str(out_mp4),
        poll_interval=0.0,
        client=fake_client,
    )
    assert res["ok"] is True
    assert res["interaction_id"] == "int_omni_turn_2"
    assert res["previous_interaction_id"] == "int_omni_turn_1"
    assert res["task_used"] == "edit"
    assert captured_kwargs["previous_interaction_id"] == "int_omni_turn_1"
    assert isinstance(captured_kwargs["input"], list)
    img_parts = [p for p in captured_kwargs["input"] if p.get("type") == "image"]
    assert len(img_parts) == 2
    assert out_mp4.read_bytes() == b"MP4BYTES"


def test_dynamic_subgraph_expansion_self_healing_video_pipeline_and_partial_cache():
    runner = DAGRunner(cache=DAGExecutionCache(max_entries=128))
    app = FastAPI()
    app.include_router(create_dag_router(runner, build_studio_dag_handlers(), prefix="/api/studio/dag"))
    client = TestClient(app)

    # Beat 1 passes cold (0.91), Beat 2 triggers SURGICAL_OMNI_EDIT (0.72 -> 0.94),
    # Beat 3 triggers REGENERATE_NB3_ANCHOR (0.48 -> 0.90)
    req_body = {
        "campaign_name": "Self-Healing Benchmark Test",
        "aspect_ratio": "9:16",
        "pass_threshold": 0.85,
        "edit_threshold": 0.60,
        "max_repair_rounds": 2,
        "beats": [
            {"title": "Beat 1 Hook", "script": "Fast scroll-stop hook with CTA"},
            {"title": "Beat 2 Demo", "script": "Product UI walkthrough"},
            {"title": "Beat 3 Endcard", "script": "Final brand offer CTA"},
        ],
        "simulated_beat_scores": {
            "1": {"1": 0.91},
            "2": {"1": 0.72, "2": 0.94},
            "3": {"1": 0.48, "2": 0.90},
        },
    }
    r1 = client.post("/api/studio/dag/video-benchmark-pipeline", json=req_body)
    assert r1.status_code == 200
    d1 = r1.json()
    assert d1["all_benchmarks_passed"] is True
    assert d1["expansion_count"] == 2
    assert d1["models"]["benchmark_gate"] == "gemini-decision-1"

    b1, b2, b3 = d1["beats"]
    assert b1["attempts"] == 1 and b1["repaired"] is False and b1["passed"] is True
    assert b2["attempts"] == 2 and b2["repaired"] is True and b2["passed"] is True
    assert b2["history"][0]["route_action"] == "SURGICAL_OMNI_EDIT"
    assert b3["attempts"] == 2 and b3["repaired"] is True and b3["passed"] is True
    assert b3["history"][0]["route_action"] == "REGENERATE_NB3_ANCHOR"

    # Confirm expanded NB3 node existed only for Beat 3 (<0.60) and NOT Beat 2 (0.72 edit-only)
    all_added = [nid for exp in d1["expansions"] for nid in exp["added_nodes"]]
    assert "beat_3_nb3_a2" in all_added
    assert "beat_2_nb3_a2" not in all_added
    assert "beat_2_omni_a2" in all_added

    # Confirm master_video_export waited and merged the final repaired gates
    assert d1["master_video"]["status"] == "stitched"

    # Edit ONLY Beat 1 script on warm run -> unchanged Beat 2 & Beat 3 anchors/beats hit cache!
    req_body_warm = dict(req_body)
    req_body_warm["beats"] = [
        {"title": "Beat 1 Hook", "script": "Updated hook copy v2 with CTA"},
        {"title": "Beat 2 Demo", "script": "Product UI walkthrough"},
        {"title": "Beat 3 Endcard", "script": "Final brand offer CTA"},
    ]
    req_body_warm["simulated_beat_scores"] = {"1": {"1": 0.93}, "2": {"1": 0.93}, "3": {"1": 0.92}}
    r2 = client.post("/api/studio/dag/video-benchmark-pipeline", json=req_body_warm)
    assert r2.status_code == 200
    d2 = r2.json()
    assert d2["cached_count"] >= 5  # brief + beat2 nb3/omni + beat3 nb3/omni cached!


def test_default_offline_guided_studio_self_heals_without_simulated_overrides():
    runner = DAGRunner(cache=DAGExecutionCache(max_entries=128))
    app = FastAPI()
    app.include_router(create_dag_router(runner, build_studio_dag_handlers(), prefix="/api/studio/dag"))
    client = TestClient(app)

    # Exact default beats from Guided Studio UI with ZERO simulated_beat_scores override
    resp = client.post(
        "/api/studio/dag/video-benchmark-pipeline",
        json={
            "campaign_name": "CloudHost Speed Blitz 2026",
            "audience": "Performance Marketers & WooCommerce Merchants",
            "goal": "Maximize 3s hook retention and paid-media conversion",
            "brand_rules": "High-contrast typography, locked brand logo & palette, clean CTA in safe zone",
            "aspect_ratio": "16:9",
            "pass_threshold": 0.85,
            "max_repair_rounds": 2,
            "beats": [
                {
                    "title": "Beat 1: 3s Scroll-Stop Hook",
                    "script": "Open with high-contrast product hero reveal and instant speed counter to hook WooCommerce merchants in 3 seconds.",
                    "duration_seconds": 5,
                },
                {
                    "title": "Beat 2: Proof & Product Demo",
                    "script": "Showcase locked brand UI and 3X EdgeCache performance gauge with consistent brand palette and zero morphing.",
                    "duration_seconds": 5,
                },
                {
                    "title": "Beat 3: Offer & CTA Endcard",
                    "script": 'Present crisp layered CTA pill "Launch Faster Today" centered inside safe-zone margins with official logo lockup.',
                    "duration_seconds": 5,
                },
            ],
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["all_benchmarks_passed"] is True
    assert data["overall_score_pct"] >= 85.0
    assert data["expansion_count"] == 1
    assert data["beats"][0]["repaired"] is False and data["beats"][0]["passed"] is True
    assert data["beats"][1]["repaired"] is True and data["beats"][1]["passed"] is True
    assert data["beats"][1]["history"][0]["route_action"] == "SURGICAL_OMNI_EDIT"
    assert data["beats"][2]["repaired"] is False and data["beats"][2]["passed"] is True


def test_mounted_studio_endpoints_and_guided_studio_asset_hygiene():
    api = FastAPI()
    api.include_router(studio_router)
    client = TestClient(api)

    r_sub = client.get("/api/studio/dag/subgraphs")
    assert r_sub.status_code == 200
    assert len(r_sub.json()["subgraphs"]) == 4

    r_eval = client.post(
        "/api/studio/dag/evaluate-video",
        json={"prompt": "Hero brand launch video with clear CTA", "aspect_ratio": "16:9"},
    )
    assert r_eval.status_code == 200
    eval_data = r_eval.json()
    assert len(eval_data["criteria"]) == 8
    assert eval_data["model_used"] == "gemini-decision-1"

    # Static serving + strict DOM/CSS hygiene on Guided Studio & Pro Graph DAG assets
    srv_client = TestClient(server_mod.app)
    for static_path in (
        "/static/css/guided_studio.css",
        "/static/js/guided_studio_app.js",
        "/static/css/pro_graph_dag.css",
        "/static/js/pro_graph_dag.js",
    ):
        assert srv_client.get(static_path).status_code == 200, f"Failed static serve: {static_path}"

    for js_rel in ("static/js/guided_studio_app.js", "static/js/pro_graph_dag.js"):
        js_text = (PROJECT_ROOT / js_rel).read_text(encoding="utf-8")
        for unsafe_sink in (".innerHTML", ".outerHTML", "insertAdjacentHTML", "document.write", "eval("):
            assert unsafe_sink not in js_text, f"{unsafe_sink} found in {js_rel}"

    for css_rel in ("static/css/guided_studio.css", "static/css/pro_graph_dag.css"):
        css_text = (PROJECT_ROOT / css_rel).read_text(encoding="utf-8")
        css_clean = re.sub(r"/\*.*?\*/", "", css_text, flags=re.S).lower()
        for banned_css in ("linear-gradient", "radial-gradient", "conic-gradient", "purple", "#a855f7", "#ec4899"):
            assert banned_css not in css_clean, f"{banned_css} found in {css_rel}"
        sub12 = re.findall(r"font-size\s*:\s*([0-9]+(?:\.[0-9]+)?)px", css_clean)
        assert all(float(sz) >= 12.0 for sz in sub12), f"Sub-12px font size in {css_rel}: {sub12}"

    gs_css = (PROJECT_ROOT / "static" / "css" / "guided_studio.css").read_text(encoding="utf-8")
    assert "button.gs-step-tab" in gs_css and "height: auto !important" in gs_css


def test_guided_video_renderer_produces_real_playable_stitched_mp4(tmp_path):
    from app.guided_video_renderer import (
        probe_media_file,
        render_branded_keyframe_png,
        render_studio_beat_mp4,
        stitch_master_benchmark_video,
    )

    kf1 = render_branded_keyframe_png(
        "Open with 3-second speed hook for WooCommerce.",
        title="Beat 1 Hook",
        campaign_name="Unit Render Test",
        beat_index=1,
        aspect_ratio="9:16",
        output_path=tmp_path / "kf1.png",
    )
    kf2 = render_branded_keyframe_png(
        "Present Launch Faster Today CTA inside safe zones.",
        title="Beat 2 CTA",
        campaign_name="Unit Render Test",
        beat_index=2,
        aspect_ratio="9:16",
        output_path=tmp_path / "kf2.png",
    )
    assert kf1["ok"] is True and kf2["ok"] is True

    b1 = render_studio_beat_mp4(
        kf1["path"],
        title="Beat 1 Hook",
        beat_index=1,
        aspect_ratio="9:16",
        duration_seconds=3,
        output_path=tmp_path / "b1.mp4",
    )
    b2 = render_studio_beat_mp4(
        kf2["path"],
        title="Beat 2 CTA",
        beat_index=2,
        aspect_ratio="9:16",
        duration_seconds=3,
        output_path=tmp_path / "b2.mp4",
    )
    assert b1["ok"] is True and b2["ok"] is True

    master = stitch_master_benchmark_video(
        [b1["path"], b2["path"]],
        aspect_ratio="9:16",
        campaign_name="Unit Render Test",
        output_path=tmp_path / "master.mp4",
    )
    assert master["ok"] is True
    probe = probe_media_file(master["path"])
    assert probe["ok"] is True
    assert probe["width"] == 720 and probe["height"] == 1280
    assert probe["has_audio"] is True
    assert probe["duration_sec"] >= 5.5


def test_2026_ad_grammar_choreography_xfade_captions_and_tts_mix(tmp_path):
    import math
    import struct
    import wave
    from app.guided_video_renderer import (
        build_2026_camera_choreography_prompt,
        build_kinetic_captions_ass,
        probe_media_file,
        render_branded_keyframe_png,
        render_studio_beat_mp4,
        stitch_master_benchmark_video,
    )

    # 1. Zero legacy Ken Burns zoompan in renderer source
    renderer_src = (PROJECT_ROOT / "app" / "guided_video_renderer.py").read_text(encoding="utf-8")
    assert "zoompan=" not in renderer_src

    # 2. Camera choreography injects 0-2s hook + 9:16 TikTok/Shorts HUD safe zones without beat labels
    hook_prompt = build_2026_camera_choreography_prompt(
        "Founder sees instant page speed jump",
        title="Beat 1: 0-2s Hook",
        campaign_name="Speed Blitz",
        beat_index=1,
        total_beats=3,
        aspect_ratio="9:16",
        stage="video",
    )
    assert "0-2s" in hook_prompt
    assert "bottom 22%" in hook_prompt and "right 14%" in hook_prompt
    assert "Beat 1:" not in hook_prompt

    # 3. Kinetic ASS captions honor 9:16 safe-zone margins
    ass_file = build_kinetic_captions_ass(
        [(0.1, 2.0, "Still losing clicks to slow pages?"), (2.0, 5.0, "Launch faster today.")],
        width=720,
        height=1280,
        aspect_ratio="9:16",
        output_path=tmp_path / "caps.ass",
    )
    ass_text = ass_file.read_text(encoding="utf-8")
    assert "Dialogue: 0," in ass_text
    assert ",320," in ass_text  # MarginV=int(1280*0.25)=320 clears bottom 22% platform HUD

    # 4. Stitch with subtractive trim (4s source -> 2s hook), xfade, kinetic captions, and WAV TTS mix
    kf1 = render_branded_keyframe_png("Hook scene", title="0-2s Hook", beat_index=1, aspect_ratio="9:16", output_path=tmp_path / "k1.png")
    kf2 = render_branded_keyframe_png("Proof scene", title="2-6s Proof", beat_index=2, aspect_ratio="9:16", output_path=tmp_path / "k2.png")
    kf3 = render_branded_keyframe_png("CTA scene", title="6-9s CTA", beat_index=3, aspect_ratio="9:16", output_path=tmp_path / "k3.png")
    b1 = render_studio_beat_mp4(kf1["path"], beat_index=1, aspect_ratio="9:16", duration_seconds=4, output_path=tmp_path / "b1.mp4")
    b2 = render_studio_beat_mp4(kf2["path"], beat_index=2, aspect_ratio="9:16", duration_seconds=4, output_path=tmp_path / "b2.mp4")
    b3 = render_studio_beat_mp4(kf3["path"], beat_index=3, aspect_ratio="9:16", duration_seconds=3, output_path=tmp_path / "b3.mp4")
    assert b1["ok"] and b2["ok"] and b3["ok"]

    # Create valid 4s PCM WAV voiceover fixture
    vo_wav = tmp_path / "voiceover.wav"
    sr = 24000
    n_samples = sr * 4
    with wave.open(str(vo_wav), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        frames = bytearray()
        for i in range(n_samples):
            val = int(4000 * math.sin(2 * math.pi * 440.0 * (i / sr)))
            frames.extend(struct.pack("<h", val))
        wf.writeframes(bytes(frames))

    master = stitch_master_benchmark_video(
        [b1["path"], b2["path"], b3["path"]],
        aspect_ratio="9:16",
        campaign_name="ABCD 2026 Test",
        beat_durations=[2.0, 4.0, 3.0],
        beat_captions=[
            "Still losing clicks to slow pages?",
            "3X faster loads on Google Cloud.",
            "Launch faster today. Start free.",
        ],
        voiceover_audio_path=vo_wav,
        transition_duration=0.25,
        burn_captions=True,
        output_path=tmp_path / "master_2026.mp4",
    )
    assert master["ok"] is True, master
    assert master["captions_burned"] is True
    assert master["transitions_used"] == ["smoothleft", "slideleft"]
    assert master["audio_engine"] == "gemini_3.8_flash_tts"
    assert master["pacing_profile"] == "2026_abcd_variable"
    probe = probe_media_file(master["path"])
    assert probe["ok"] is True
    assert probe["width"] == 720 and probe["height"] == 1280
    assert probe["has_audio"] is True
    # 2.0 + 4.0 + 3.0 - 2*0.25 = 8.5s (subtractive trim from 4+4+3=11s)
    assert 8.0 <= probe["duration_sec"] <= 9.0

    # 5. Guided Studio HTML defaults to live_google and relabels fast_studio as Storyboard Draft Preview
    html_text = (PROJECT_ROOT / "index.html").read_text(encoding="utf-8")
    assert 'value="live_google" selected' in html_text
    assert "Storyboard Draft Preview" in html_text


def test_vertex_vlm_critic_hard_veto_and_cross_beat_hero_reference_lock(tmp_path, monkeypatch):
    import json
    from PIL import Image
    from app.decision_benchmark_gate import (
        evaluate_video_marketing_benchmarks,
        inspect_keyframe_physical_realism,
    )
    from app.guided_video_renderer import build_2026_camera_choreography_prompt

    kf1 = tmp_path / "hero_b1.png"
    kf2 = tmp_path / "hero_b2.png"
    Image.new("RGB", (128, 224), color=(30, 40, 50)).save(kf1)
    Image.new("RGB", (128, 224), color=(35, 45, 55)).save(kf2)

    # 1. Vertex VLM multimodal critic catches impossible 4-panel accordion phone & hard-vetoes PASS
    # even when the other 7 criteria average >0.92!
    high_scores = {c.key: {"noul": 0.94} for c in MARKETING_BENCHMARK_CRITERIA}
    high_scores["product_consistency"] = {"noul": 0.34}
    high_scores["broadcast_readiness"] = {"score": 3.2}
    vlm_payload = {
        "decisions": high_scores,
        "defects_found": ["Frame 1: 4-panel accordion phone hallucination; 2 lenses mutated to 3"],
        "visual_critique": "Product geometry broken with extra hinges.",
        "repair_hint": "Render a standard 2-panel book bi-fold phone with 2 rear lenses only.",
    }
    fake_vertex_client = SimpleNamespace(
        models=SimpleNamespace(
            generate_content=lambda **kwargs: SimpleNamespace(text=json.dumps(vlm_payload))
        )
    )
    monkeypatch.delenv("AMS_DECISION_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)

    res = evaluate_video_marketing_benchmarks(
        prompt="Unfolding matte titanium foldable phone",
        brand_rules="2-panel book foldable, consistent lens module",
        aspect_ratio="9:16",
        keyframe_paths=[str(kf2)],
        hero_reference_path=str(kf1),
        beat_index=2,
        total_beats=3,
        pre_overlay_stage=True,
        client=fake_vertex_client,
    )
    assert res["judge_mode"] == "vertex_vlm_multimodal_critic"
    assert res["visual_inspection_performed"] is True
    assert res["hero_reference_checked"] is True
    assert res["passed"] is False
    assert res["route_action"] == "REGENERATE_NB3_ANCHOR"
    assert "product_consistency_severe_defect_below_55pct" in res["hard_veto_reasons"]
    assert "4-panel" in res["defects_found"][0]

    # 2. Diagnosis passes observed pixel defects into surgical repair prompt
    diag = diagnose_benchmark_failures_with_gemini4(res, original_prompt="Foldable reveal", client=None)
    assert "2-panel book" in diag["surgical_edit_prompt"]

    # 3. Pre-motion NB3 keyframe sanity gate flags extra screens/accordion flaps
    bad_kf_client = SimpleNamespace(
        models=SimpleNamespace(
            generate_content=lambda **kwargs: SimpleNamespace(
                text=json.dumps({
                    "passed": False,
                    "score_pct": 42,
                    "defects": ["Extra folding screen panel creating 4 accordion slabs"],
                    "fix_instruction": "Show a standard 2-panel book bi-fold phone with 1 center hinge only.",
                })
            )
        )
    )
    sanity = inspect_keyframe_physical_realism(str(kf1), prompt="Foldable phone", client=bad_kf_client)
    assert sanity["passed"] is False
    assert "accordion" in sanity["defects"][0].lower()

    # 4. Choreography prompt enforces industrial-design realism & Hero Reference lock for Beat > 1
    p_locked = build_2026_camera_choreography_prompt(
        "Unfolded RAW editing",
        beat_index=2,
        total_beats=3,
        aspect_ratio="9:16",
        stage="keyframe",
        has_hero_reference=True,
    )
    assert "PRODUCT IDENTITY LOCK" in p_locked
    assert "2-panel book bi-fold" in p_locked

    # 5. Live DAG pipeline wires beat_1_nb3_a1 as hero parent of beat_2_nb3_a1 & beat_3_nb3_a1
    captured_refs: list[tuple[int, list[str] | None]] = []

    def _fake_nb3(prompt_text, **kwargs):
        out_p = pathlib.Path(kwargs["output_path"])
        out_p.parent.mkdir(parents=True, exist_ok=True)
        Image.new("RGB", (128, 224), color=(20, 30, 40)).save(out_p)
        b_match = re.search(r"nb3_kf_b(\d+)_", out_p.name)
        b_idx = int(b_match.group(1)) if b_match else 0
        captured_refs.append((b_idx, kwargs.get("reference_image_paths")))
        return {"ok": True, "path": str(out_p), "engine": "nano_banana_3"}

    def _fake_omni(prompt_text, **kwargs):
        out_p = pathlib.Path(kwargs["output_path"])
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_bytes(b"fake_mp4")
        return {"ok": True, "path": str(out_p), "engine": "gemini_omni_1.2", "interaction_id": "int_ok"}

    monkeypatch.setattr("app.genai_media_engines.generate_nano_banana_image", _fake_nb3)
    monkeypatch.setattr("app.genai_media_engines.generate_omni_or_veo_video", _fake_omni)
    monkeypatch.setattr(
        "app.decision_benchmark_gate.inspect_keyframe_physical_realism",
        lambda *a, **kw: {"passed": True, "score_pct": 95.0, "defects": [], "fix_instruction": "", "judge_mode": "mock"},
    )

    runner = DAGRunner(cache=DAGExecutionCache(max_entries=64))
    app = FastAPI()
    app.include_router(create_dag_router(runner, build_studio_dag_handlers(), prefix="/api/studio/dag"))
    tc = TestClient(app)
    r_live = tc.post(
        "/api/studio/dag/video-benchmark-pipeline",
        json={
            "campaign_name": "Hero Lock Unit Test",
            "aspect_ratio": "9:16",
            "live_media": True,
            "render_media": False,
            "enable_captions": False,
            "enable_tts": False,
            "beats": [
                {"title": "Hook", "script": "Phone reveal", "duration_seconds": 2},
                {"title": "Proof", "script": "Phone editing", "duration_seconds": 4},
                {"title": "CTA", "script": "Phone hero", "duration_seconds": 3},
            ],
            "simulated_beat_scores": {"1": {"1": 0.92}, "2": {"1": 0.91}, "3": {"1": 0.93}},
        },
    )
    assert r_live.status_code == 200
    b1_ref = [refs for idx, refs in captured_refs if idx == 1][0]
    b2_ref = [refs for idx, refs in captured_refs if idx == 2][0]
    b3_ref = [refs for idx, refs in captured_refs if idx == 3][0]
    assert b1_ref is None
    assert b2_ref and len(b2_ref) == 1 and "nb3_kf_b1_" in b2_ref[0]
    assert b3_ref and len(b3_ref) == 1 and "nb3_kf_b1_" in b3_ref[0]
    # Cleanup test-generated media files
    for p in (PROJECT_ROOT / "media").glob("nb3_kf_b*_a1_*"):
        if p.stat().st_size < 4096:
            p.unlink(missing_ok=True)
    for p in (PROJECT_ROOT / "media").glob("omni_beat_b*_a1_*"):
        if p.stat().st_size < 64:
            p.unlink(missing_ok=True)
