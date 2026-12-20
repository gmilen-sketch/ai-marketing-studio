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
Role: Unit & Integration Test Suite for CloudHost Reusable Video Asset Extraction and Marketer Sourcing Choice.
Purpose: Verifies that both official CloudHost videos (`reference video - graphics only.mp4` and `video-for-revamping.mp4`
+ revamped 1080p master) are decomposed into reusable 1920x1080 PNG keyframes and 1920x1080 @ 30 FPS MP4 segments,
and that marketers can choose to generate new assets (`asset_mode="generate_new"`), reuse previous CloudHost assets
(`asset_mode="reuse_brand_video_1"`, `"reuse_brand_video_2_orig"`, `"reuse_existing"`), or combine both in hybrid mode
(`asset_mode="hybrid"`) via `/api/studio/images/generate`, `/api/studio/images/to-video`, and `/api/studio/video/stitch`.
How It Is Used: Executed via `pytest tests/unit/test_reusable_brand_assets.py` during CI and pre-release verification.
"""

import os
import unittest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.auth import router as auth_router
from app.studio_api import router as studio_router
from app.brand_reusable_assets import (
    PROJECT_DIR,
    MEDIA_DIR,
    extract_reusable_assets_from_cloudhost_videos,
)


def _build_client() -> TestClient:
    api_app = FastAPI()
    api_app.include_router(studio_router)
    api_app.include_router(auth_router)
    return TestClient(api_app)


client = _build_client()


def test_extract_reusable_assets_from_both_cloudhost_videos():
    """Verifies extraction of reusable 1080p images and video segments from CloudHost Video 1 and Video 2."""
    res = client.post("/api/studio/assets/extract_from_cloudhost_videos", json={"force": False})
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "success"
    assert data["total_reusable_images"] >= 18
    assert data["total_reusable_segments"] >= 18

    sources = data["sources"]
    assert "brand_video_1_reference_graphics" in sources
    assert "brand_video_2_original" in sources
    assert "brand_video_2_revamped_tech" in sources

    v1_imgs = sources["brand_video_1_reference_graphics"]["images"]
    v1_segs = sources["brand_video_1_reference_graphics"]["segments"]
    assert len(v1_imgs) == 6
    assert len(v1_segs) == 6

    v2_orig_imgs = sources["brand_video_2_original"]["images"]
    v2_orig_segs = sources["brand_video_2_original"]["segments"]
    assert len(v2_orig_imgs) == 6
    assert len(v2_orig_segs) == 6

    # Confirm physical files exist on disk in media/
    for item in v1_imgs + v2_orig_imgs:
        fn = os.path.basename(item["file_path"])
        full_p = os.path.join(MEDIA_DIR, fn)
        assert os.path.exists(full_p), f"Missing extracted image: {full_p}"
        assert os.path.getsize(full_p) > 5000

    for seg in v1_segs + v2_orig_segs:
        fn = os.path.basename(seg["video_url"])
        full_p = os.path.join(MEDIA_DIR, fn)
        assert os.path.exists(full_p), f"Missing extracted video segment: {full_p}"
        assert os.path.getsize(full_p) > 10000

    # Verify /api/studio/assets exposes brand_video_1, brand_video_2, images, videos, and audios for the Assets Vault Modal
    res_lib = client.get("/api/studio/assets?project_id=proj_wp_speed")
    assert res_lib.status_code == 200
    lib_data = res_lib.json()
    assert lib_data["status"] == "success"
    assert len(lib_data["assets"]["brand_video_1"]) >= 16
    assert len(lib_data["assets"]["brand_video_2"]) >= 24
    assert len(lib_data["assets"]["audios"]) >= 8

    all_paths = {item["file_path"] for item in lib_data["assets"]["all"]}
    for expected_path in (
        "/media/brand-logo.png",
        "/media/brand_logo_white.svg",
        "/media/brand_logo_black.png",
        "/media/brand_logo_black.svg",
        "/media/brand_reference_graphics_only.mp4",
        "/media/brand_legacy_video_for_revamping.mp4",
        "/media/brand_tech_2026_hero.png",
        "/media/brand_tech_2026_cloud_bento.png",
        "/media/brand_tech_2026_security_speed.png",
        "/media/brand_tech_2026_ai_sitebuilder.png",
        "/media/brand_chat_agents.png",
        "/media/brand_ref_presenter_clean.png",
        "/media/brand_ref_presenter_icons.png",
        "/media/brand_ref_endcard_deal.png",
    ):
        assert expected_path in all_paths, f"Missing brand kit asset in Assets Vault: {expected_path}"

    for optional_bn in (
        "brand_presenter_live_motion.mp4",
        "brand_reference_graphics_original_audio.mp3",
        "brand_legacy_video_original_audio.mp3",
        "brand_lyria3_upbeat_tech_bed.mp3",
        "brand_studio_produced_aoede_lyria_27s.wav",
    ):
        if os.path.exists(os.path.join(MEDIA_DIR, optional_bn)) or os.path.exists(os.path.join(PROJECT_DIR, "assets", optional_bn)):
            assert f"/media/{optional_bn}" in all_paths, f"Missing disk-present asset in Assets Vault: /media/{optional_bn}"

    res_ready = client.get("/api/studio/library/ready_videos?project_id=proj_wp_speed")
    assert res_ready.status_code == 200
    ready_urls = {v["video_url"] for v in res_ready.json()["videos"]}
    assert "/media/brand_reference_graphics_only.mp4" in ready_urls
    assert "/media/brand_legacy_video_for_revamping.mp4" in ready_urls
    if os.path.exists(os.path.join(MEDIA_DIR, "brand_studio_native_produced_1080p.mp4")):
        assert "/media/brand_studio_native_produced_1080p.mp4" in ready_urls

    # Verify Cloud Run >32 MiB safe Range windows (8 MiB cap on open-ended Range: bytes=0-) & SVG MIME
    v2_path = os.path.join(MEDIA_DIR, "brand_legacy_video_for_revamping.mp4")
    expected_range_len = min(8 * 1024 * 1024, os.path.getsize(v2_path))
    res_range = client.get("/api/studio/media/brand_legacy_video_for_revamping.mp4", headers={"Range": "bytes=0-"})
    assert res_range.status_code == 206
    assert res_range.headers["content-range"].startswith(f"bytes 0-{expected_range_len - 1}/")
    assert len(res_range.content) == expected_range_len
    res_svg = client.get("/api/studio/media/brand_logo_black.svg")
    assert res_svg.status_code == 200
    assert res_svg.headers["content-type"].startswith("image/svg+xml")


def test_marketer_choice_reuse_vs_generate_new_images():
    """Verifies a marketer can choose to reuse CloudHost Video 1 / Video 2 keyframes or generate new ones."""
    # Choice A: Reuse CloudHost Video 1 keyframes
    res_v1 = client.post(
        "/api/studio/images/generate",
        json={
            "asset_mode": "reuse_brand_video_1",
            "generate_6beat_keyframes": True,
            "prompt_text": "Reuse CloudHost Video 1 Reference Graphics",
        },
    )
    assert res_v1.status_code == 200
    d_v1 = res_v1.json()
    assert d_v1["status"] == "success"
    assert d_v1["reuse_hit"] is True
    assert len(d_v1["keyframes"]) == 6
    assert d_v1["keyframes"][0]["image_url"] == "/media/brand_ref_img_1_facetime_call.png"
    assert d_v1["keyframes"][3]["image_url"] == "/media/brand_ref_img_4_monoline_pills.png"
    assert d_v1["keyframes"][5]["image_url"] == "/media/brand_ref_img_6_deal_endcard.png"

    # Choice B: Reuse CloudHost Video 2 Original keyframes
    res_v2 = client.post(
        "/api/studio/images/generate",
        json={
            "asset_mode": "reuse_brand_video_2_orig",
            "generate_6beat_keyframes": True,
            "prompt_text": "Reuse CloudHost Video 2 Original Assets",
        },
    )
    assert res_v2.status_code == 200
    d_v2 = res_v2.json()
    assert d_v2["reuse_hit"] is True
    assert d_v2["keyframes"][0]["image_url"] == "/media/brand_v2_orig_img_1_reviews.png"
    assert d_v2["keyframes"][2]["image_url"] == "/media/brand_v2_orig_img_3_isolation_cube.png"

    # Choice C: Generate New Assets
    res_new = client.post(
        "/api/studio/images/generate",
        json={
            "asset_mode": "generate_new",
            "generate_6beat_keyframes": True,
            "campaign_prefix": "woo_",
            "prompt_text": "WooCommerce Holiday Surge 3X EdgeCache",
        },
    )
    assert res_new.status_code == 200
    d_new = res_new.json()
    assert d_new["reuse_hit"] is False
    assert d_new["keyframes"][0]["image_url"] == "/media/keyframe_woo_beat_1.png"
    assert all(k["asset_mode"] == "generate_new" for k in d_new["keyframes"])


def test_marketer_choice_reuse_vs_generate_new_video_segments_and_hybrid_stitch():
    """Verifies reusing video segments from CloudHost Video 1 & 2 and stitching a hybrid campaign video."""
    # 1. Reuse Video 1 Segment 1 (FaceTime Call Hook) via /api/studio/images/to-video
    res_seg1 = client.post(
        "/api/studio/images/to-video",
        json={
            "asset_mode": "reuse_existing",
            "reuse_segment_id": "brand_ref_seg_1",
        },
    )
    assert res_seg1.status_code == 200
    d_seg1 = res_seg1.json()
    assert d_seg1["reuse_hit"] is True
    assert d_seg1["asset_mode"] == "reuse_existing"
    assert d_seg1["video_url"] == "/media/brand_ref_seg_1_facetime_call.mp4"

    # 2. Reuse Video 2 Original Segment 3 (3D Container Isolation Cube) via image_url auto-pairing
    res_seg3 = client.post(
        "/api/studio/images/to-video",
        json={
            "image_url": "/media/brand_v2_orig_img_3_isolation_cube.png",
        },
    )
    assert res_seg3.status_code == 200
    d_seg3 = res_seg3.json()
    assert d_seg3["reuse_hit"] is True
    assert d_seg3["video_url"] == "/media/brand_v2_orig_seg_3_isolation_cube.mp4"

    # Ensure beat clip fixtures exist in lean CI checkouts where large generated clips are excluded from git
    fallback_clip = os.path.join(MEDIA_DIR, "brand_produced_revamped_tech_16x9.mp4")
    _temp_created = []
    if os.path.exists(fallback_clip):
        import shutil as _shutil
        for _bn in ("studio_gen_beat_2.mp4", "studio_gen_beat_5.mp4"):
            _dst = os.path.join(MEDIA_DIR, _bn)
            if not os.path.exists(_dst):
                _shutil.copy2(fallback_clip, _dst)
                _temp_created.append(_dst)

    # 3. Stitch a 6-beat Hybrid Campaign Video combining Reused CloudHost Video 1 & 2 segments + Generated segments
    hybrid_scenes = [
        {"video_url": "/media/brand_ref_seg_1_facetime_call.mp4", "asset_mode": "reuse_existing"},
        {"video_url": "/media/studio_gen_beat_2.mp4", "asset_mode": "generate_new"},
        {"video_url": "/media/brand_v2_orig_seg_3_isolation_cube.mp4", "asset_mode": "reuse_existing"},
        {"video_url": "/media/brand_ref_seg_4_monoline_pills.mp4", "asset_mode": "reuse_existing"},
        {"video_url": "/media/studio_gen_beat_5.mp4", "asset_mode": "generate_new"},
        {"video_url": "/media/brand_ref_seg_6_deal_endcard.mp4", "asset_mode": "reuse_existing"},
    ]
    try:
        res_stitch = client.post(
            "/api/studio/video/stitch",
            json={
                "preserve_1080p_30fps": True,
                "aspect_ratio": "16:9",
                "scenes": hybrid_scenes,
                "audio_url": "/media/brand_studio_produced_aoede_lyria_27s.wav",
                "output_filename": "brand_hybrid_reused_and_generated_1080p.mp4",
            },
        )
    finally:
        for _p in _temp_created:
            if os.path.exists(_p):
                os.remove(_p)
    assert res_stitch.status_code == 200
    d_stitch = res_stitch.json()
    assert d_stitch["status"] == "success"
    assert d_stitch["scene_count"] == 6
    assert d_stitch["reused_count"] == 4
    assert d_stitch["generated_count"] == 2
    assert d_stitch["resolution"] == "1920x1080"
    assert d_stitch["fps"] == 30
    assert d_stitch["video_url"] == "/media/brand_hybrid_reused_and_generated_1080p.mp4"

    master_path = os.path.join(MEDIA_DIR, "brand_hybrid_reused_and_generated_1080p.mp4")
    assert os.path.exists(master_path)
    assert os.path.getsize(master_path) > 50_000


def test_partial_video_2_original_reuse_and_new_3_video_set():
    """Verifies partial reuse (some, but not all) of CloudHost Video 2 Original (`video-for-revamping.mp4`) across 3 new marketing videos."""
    # 1. Partial Video 2 Original Keyframe Selection (Beats 1, 2, 3 from Video 2 Orig + Beats 4, 5, 6 Newly Generated)
    res_kf = client.post(
        "/api/studio/images/generate",
        json={
            "asset_mode": "hybrid_v2_orig",
            "v2_orig_beats": [1, 2, 3],
            "generate_6beat_keyframes": True,
            "prompt_text": "Partial Reuse of CloudHost Video 2 Original + New 2026 C4D Keyframes",
        },
    )
    assert res_kf.status_code == 200
    d_kf = res_kf.json()
    assert d_kf["status"] == "success"
    assert d_kf["partial_v2_orig_reuse"] is True
    assert d_kf["v2_orig_reused_count"] == 3
    assert d_kf["generated_count"] == 3
    assert d_kf["keyframes"][0]["image_url"] == "/media/brand_v2_orig_img_1_reviews.png"
    assert d_kf["keyframes"][1]["image_url"] == "/media/brand_v2_orig_img_2_cloud_stack.png"
    assert d_kf["keyframes"][2]["image_url"] == "/media/brand_v2_orig_img_3_isolation_cube.png"
    assert d_kf["keyframes"][3]["asset_mode"] == "generate_new"
    assert d_kf["keyframes"][4]["asset_mode"] == "generate_new"
    assert d_kf["keyframes"][5]["asset_mode"] == "generate_new"

    # Ensure beat clip fixtures exist in lean CI checkouts where large generated clips are excluded from git
    fallback_clip = os.path.join(MEDIA_DIR, "brand_produced_revamped_tech_16x9.mp4")
    _temp_created = []
    if os.path.exists(fallback_clip):
        import shutil as _shutil
        for _bn in (
            "studio_gen_beat_4.mp4",
            "studio_gen_beat_5.mp4",
            "studio_gen_beat_6.mp4",
            "woo_beat_1.mp4",
            "woo_beat_2.mp4",
            "woo_beat_3.mp4",
            "woo_beat_6.mp4",
            "agency_beat_1.mp4",
            "agency_beat_4.mp4",
            "agency_beat_5.mp4",
        ):
            _dst = os.path.join(MEDIA_DIR, _bn)
            if not os.path.exists(_dst):
                _shutil.copy2(fallback_clip, _dst)
                _temp_created.append(_dst)

    try:
        # 2. Produce New Video Set Item 1: Cloud Speed & Container Isolation (V2 Orig Beats 1, 2, 3 + New AI Beats 4, 5, 6)
        res_v1 = client.post(
            "/api/studio/video/stitch",
            json={
                "preserve_1080p_30fps": True,
                "aspect_ratio": "16:9",
                "audio_url": "/media/brand_studio_produced_aoede_lyria_27s.wav",
                "output_filename": "brand_v2_partial_hybrid_1_cloud_speed_1080p.mp4",
                "scenes": [
                    {"video_url": "/media/brand_v2_orig_seg_1_reviews.mp4", "asset_mode": "reuse_existing"},
                    {"video_url": "/media/brand_v2_orig_seg_2_cloud_stack.mp4", "asset_mode": "reuse_existing"},
                    {"video_url": "/media/brand_v2_orig_seg_3_isolation_cube.mp4", "asset_mode": "reuse_existing"},
                    {"video_url": "/media/studio_gen_beat_4.mp4", "asset_mode": "generate_new"},
                    {"video_url": "/media/studio_gen_beat_5.mp4", "asset_mode": "generate_new"},
                    {"video_url": "/media/studio_gen_beat_6.mp4", "asset_mode": "generate_new"},
                ],
            },
        )
        assert res_v1.status_code == 200
        d_v1 = res_v1.json()
        assert d_v1["status"] == "success"
        assert d_v1["partial_v2_orig_reuse"] is True
        assert d_v1["v2_orig_reused_count"] == 3
        assert d_v1["generated_count"] == 3

        # 3. Produce New Video Set Item 2: WooCommerce Velocity & Storefront Gauge (V2 Orig Beats 4, 5 + New Woo Beats 1, 2, 3, 6)
        res_v2 = client.post(
            "/api/studio/video/stitch",
            json={
                "preserve_1080p_30fps": True,
                "aspect_ratio": "16:9",
                "audio_url": "/media/woo_campaign_aoede_lyria_27s.wav",
                "output_filename": "brand_v2_partial_hybrid_2_woocommerce_velocity_1080p.mp4",
                "scenes": [
                    {"video_url": "/media/woo_beat_1.mp4", "asset_mode": "generate_new"},
                    {"video_url": "/media/woo_beat_2.mp4", "asset_mode": "generate_new"},
                    {"video_url": "/media/woo_beat_3.mp4", "asset_mode": "generate_new"},
                    {"video_url": "/media/brand_v2_orig_seg_4_paper_airplanes.mp4", "asset_mode": "reuse_existing"},
                    {"video_url": "/media/brand_v2_orig_seg_5_browser_gauge.mp4", "asset_mode": "reuse_existing"},
                    {"video_url": "/media/woo_beat_6.mp4", "asset_mode": "generate_new"},
                ],
            },
        )
        assert res_v2.status_code == 200
        d_v2 = res_v2.json()
        assert d_v2["status"] == "success"
        assert d_v2["partial_v2_orig_reuse"] is True
        assert d_v2["v2_orig_reused_count"] == 2
        assert d_v2["generated_count"] == 4

        # 4. Produce New Video Set Item 3: SiteBuilder AI Agency & "Less Noise. More Speed." (V2 Orig Beats 2, 3, 6 + New Agency Beats 1, 4, 5)
        res_v3 = client.post(
            "/api/studio/video/stitch",
            json={
                "preserve_1080p_30fps": True,
                "aspect_ratio": "16:9",
                "audio_url": "/media/agency_campaign_aoede_lyria_27s.wav",
                "output_filename": "brand_v2_partial_hybrid_3_agency_less_noise_1080p.mp4",
                "scenes": [
                    {"video_url": "/media/agency_beat_1.mp4", "asset_mode": "generate_new"},
                    {"video_url": "/media/brand_v2_orig_seg_2_cloud_stack.mp4", "asset_mode": "reuse_existing"},
                    {"video_url": "/media/brand_v2_orig_seg_3_isolation_cube.mp4", "asset_mode": "reuse_existing"},
                    {"video_url": "/media/agency_beat_4.mp4", "asset_mode": "generate_new"},
                    {"video_url": "/media/agency_beat_5.mp4", "asset_mode": "generate_new"},
                    {"video_url": "/media/brand_v2_orig_seg_6_less_noise_endcard.mp4", "asset_mode": "reuse_existing"},
                ],
            },
        )
        assert res_v3.status_code == 200
        d_v3 = res_v3.json()
        assert d_v3["status"] == "success"
        assert d_v3["partial_v2_orig_reuse"] is True
        assert d_v3["v2_orig_reused_count"] == 3
        assert d_v3["generated_count"] == 3
    finally:
        for _p in _temp_created:
            if os.path.exists(_p):
                os.remove(_p)


def test_antigravity_sdk_status_and_skills_pipeline():
    """Verifies the Antigravity SDK CLI + Skills integration across all wired core Studio backend routes."""
    from app.antigravity_sdk_engine import ANTIGRAVITY_SDK_VERSION, run_antigravity_sdk_cli

    res_status = client.get("/api/studio/antigravity/status")
    assert res_status.status_code == 200
    status_data = res_status.json()
    assert status_data["status"] == "ok"
    assert status_data["engine_mode"] == "closed_loop_antigravity_sdk_skills"
    assert isinstance(status_data["antigravity_sdk_cli"]["available"], bool)
    assert "stationary_clean" in status_data["walkthrough_explainer_policy"]
    assert status_data["sidecar_bridge"]["plugin_manifest"].endswith("plugin.json")
    assert status_data["sidecar_bridge"]["sidecar_manifest"].endswith("sidecar.json")
    assert "/api/studio/scripts/generate" in status_data["wired_backend_routes"]
    assert "/api/studio/copilot/chat" in status_data["wired_backend_routes"]
    assert "/api/studio/generate-video" in status_data["wired_backend_routes"]
    assert "/api/studio/video/stitch" in status_data["wired_backend_routes"]
    skills_ids = [s["id"] for s in status_data["active_skills"]]
    assert "motion-pitch-studio" in skills_ids
    assert "explainer-video-producer" in skills_ids
    assert "black-hat-analysis" in skills_ids

    # Verify execution path of run_antigravity_sdk_cli (CLI if configured, else Gemini / deterministic fallback)
    live_cli = run_antigravity_sdk_cli(
        prompt='Reply with exact JSON: {"sdk":"antigravity_sdk_cli","status":"ok"}',
        mode="generate",
        timeout_sec=10.0,
    )
    assert live_cli["status"] in ("ok", "fallback_schema")
    assert live_cli["backend"] in (
        "antigravity_sdk_cli",
        "antigravity_sdk_genai_fallback",
        "antigravity_sdk_deterministic_skills",
    )

    # Verify wired `/api/studio/copilot/chat` route
    res_copilot = client.post(
        "/api/studio/copilot/chat",
        json={"message": "What motion mode do we use for the explainer walkthrough vs the generated video?"},
    )
    assert res_copilot.status_code == 200
    cop_data = res_copilot.json()
    assert cop_data["status"] == "success"
    assert cop_data["sdk_engine"] == ANTIGRAVITY_SDK_VERSION
    assert "motion-pitch-studio" in cop_data["active_skills"]

    # Verify wired `/api/studio/scripts/generate` route with Offering 4 (`AI Security Shield & Zero-Day Malware Defense`)
    res_scripts = client.post(
        "/api/studio/scripts/generate",
        json={"product_feature": "AI Security Shield & Zero-Day Malware Defense"},
    )
    assert res_scripts.status_code == 200
    sc_data = res_scripts.json()
    assert sc_data["status"] == "success"
    assert sc_data["sdk_engine"] == ANTIGRAVITY_SDK_VERSION
    assert len(sc_data["studio_6beat_scene_specs"]) == 6
    assert sc_data["studio_6beat_scene_specs"][0]["badge"] == "AI SECURITY SHIELD"

    res_gen = client.post(
        "/api/studio/antigravity/generate-video",
        json={"offering_id": "c4_ai_security_shield"},
    )
    assert res_gen.status_code == 200
    gen_data = res_gen.json()
    assert gen_data["status"] == "ok"
    assert gen_data["motion_brief"]["schema_version"] == "motion-brief-v2.0-antigravity-sdk"
    assert gen_data["motion_brief"]["context"]["walkthrough_motion_mode"] == "stationary_clean_with_click_targets"
    assert gen_data["self_grill_report"]["all_gates_passed"] is True




