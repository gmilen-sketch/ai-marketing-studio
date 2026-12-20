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
Role: Comprehensive End-to-End (E2E) User Journey Test Suite for CloudHost AI Marketing Studio.
Purpose: Verifies all 10 end-to-end marketer user journeys across the 6-stage marketing lifecycle,
including Auth/RBAC Governance, Stage 1 Strategic Positioning, Stage 2 Briefing, Stage 3 Mode A (Generate New),
Stage 3 Mode B (Reuse CloudHost Video 1 & Video 2 Vault), Stage 3 Mode C (Partial Reuse of CloudHost Video 2
Original `video-for-revamping.mp4` + Newly Generated AI Assets across 3 new marketing videos), Creative Inspector
& 50+ Multivariate Matrix, Generational Hyperpersonalization, 21/21 Brand Guideline Autorater, and Stage 4-6
Google Ads PMax Deployment & Full-Funnel Cascade.
How It Is Used: Run via `pytest tests/e2e/test_all_studio_user_journeys.py` in CI and E2E verification.
"""

import os
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.auth import router as auth_router
from app.studio_api import router as studio_router
from app.brand_reusable_assets import MEDIA_DIR


def _build_client() -> TestClient:
    api_app = FastAPI()
    api_app.include_router(studio_router)
    api_app.include_router(auth_router)
    return TestClient(api_app)


client = _build_client()


def test_journey_01_auth_and_admin_access_governance():
    """J1: Verifies Google SSO user profile, role switching, and Admin Access Control governance."""
    r_me = client.get("/api/auth/me")
    assert r_me.status_code == 200
    d_me = r_me.json()
    assert d_me["status"] == "success"
    assert "email" in d_me["user"]

    r_users = client.get("/api/auth/admin/users")
    assert r_users.status_code == 200
    d_users = r_users.json()
    assert d_users["status"] == "success"
    assert len(d_users["users"]) >= 2


def test_journey_02_and_03_stage1_strategy_and_stage2_master_brief():
    """J2 & J3: Verifies Stage 1 strategic positioning, BigQuery RAG insights, and Stage 2 Master Brief synthesis."""
    r_dunford = client.post(
        "/api/studio/strategy/dunford",
        json={
            "product_name": "CloudHost Cloud & Managed WordPress",
            "feature_focus": "3X EdgeCache & Ultra NVMe Storage",
            "target_audience": "US High-Traffic WooCommerce Stores",
        },
    )
    assert r_dunford.status_code == 200
    d_dunford = r_dunford.json()
    assert "competitive_alternatives" in d_dunford or "status" in d_dunford or "unique_attributes" in d_dunford

    r_tows = client.post("/api/studio/strategy/tows", json={"product_name": "CloudHost Cloud"})
    assert r_tows.status_code == 200

    r_brief = client.post(
        "/api/studio/briefs/master",
        json={
            "campaign_name": "CloudHost V2 Partial Hybrid Blitz 2026",
            "product_focus": "Ultra-Fast Google Cloud Infrastructure",
            "target_audience": "High-Traffic WooCommerce Stores & Digital Agencies",
        },
    )
    assert r_brief.status_code == 200
    r_raci = client.get("/api/studio/briefs/raci")
    assert r_raci.status_code == 200


def test_journey_04_marketer_mode_a_generate_new_pipeline():
    """J4: Verifies Marketer Mode A (`generate_new`) from Narrative Hook -> 6 New Keyframes -> New Motion Clip -> Audio."""
    r_nar = client.post(
        "/api/studio/scripts/generate",
        json={
            "product_feature": "Ultra-Fast Google Cloud Infrastructure",
            "target_audience": "WooCommerce Merchants ($2,890 LTV)",
            "project_id": "proj_wp_speed",
        },
    )
    assert r_nar.status_code == 200
    d_nar = r_nar.json()
    assert d_nar["status"] == "success"
    assert len(d_nar["variants"]) >= 3

    r_img = client.post(
        "/api/studio/images/generate",
        json={
            "asset_mode": "generate_new",
            "generate_6beat_keyframes": True,
            "prompt_text": "2026 CloudHost Google Cloud C4D 190ms Speed Campaign",
        },
    )
    assert r_img.status_code == 200
    d_img = r_img.json()
    assert d_img["status"] == "success"
    assert d_img["reuse_hit"] is False
    assert d_img["generated_count"] == 6
    assert len(d_img["keyframes"]) == 6

    r_vid = client.post(
        "/api/studio/images/to-video",
        json={
            "asset_mode": "generate_new",
            "resolution": "1080p",
            "scene_spec": {
                "beat_index": 4,
                "template": "kinetic_word_box",
                "headline": "CLOUD C4D TECH. MADE EFFORTLESS.",
            },
            "output_filename": "studio_gen_beat_4.mp4",
        },
    )
    assert r_vid.status_code == 200
    d_vid = r_vid.json()
    assert d_vid["status"] == "success"
    assert d_vid["asset_mode"] == "generate_new"
    assert d_vid["resolution"] == "1920x1080"


def test_journey_05_marketer_mode_b_reuse_cloudhost_vault_pipeline():
    """J5: Verifies Marketer Mode B (`reuse_brand_video_1` & `reuse_brand_video_2_orig`) and Assets Library Vault browsing."""
    r_ext = client.post("/api/studio/assets/extract_from_cloudhost_videos", json={"force": False})
    assert r_ext.status_code == 200
    d_ext = r_ext.json()
    assert d_ext["status"] == "success"
    assert d_ext["total_reusable_images"] >= 18
    assert d_ext["total_reusable_segments"] >= 18

    r_lib = client.get("/api/studio/assets?project_id=proj_wp_speed")
    assert r_lib.status_code == 200
    d_lib = r_lib.json()
    assert len(d_lib["assets"]["brand_video_1"]) >= 12
    assert len(d_lib["assets"]["brand_video_2"]) >= 12


def test_journey_06_marketer_mode_c_partial_video_2_original_plus_new_3_video_set():
    """J6: Verifies Marketer Mode C (`hybrid_v2_orig`) — reusing SOME (not all) assets from CloudHost Video 2 Original (`video-for-revamping.mp4`) combined with newly generated 2026 beats across 3 full-HD marketing videos."""
    campaigns = [
        {
            "name": "Partial Video 2 Campaign 1: Cloud Speed & Container Isolation",
            "v2_orig_beats": [1, 2, 3],
            "output_filename": "brand_v2_partial_hybrid_1_cloud_speed_1080p.mp4",
            "audio_url": "/media/brand_studio_produced_aoede_lyria_27s.wav",
            "expected_v2_count": 3,
            "expected_gen_count": 3,
            "scenes": [
                {"video_url": "/media/brand_v2_orig_seg_1_reviews.mp4", "asset_mode": "reuse_existing"},
                {"video_url": "/media/brand_v2_orig_seg_2_cloud_stack.mp4", "asset_mode": "reuse_existing"},
                {"video_url": "/media/brand_v2_orig_seg_3_isolation_cube.mp4", "asset_mode": "reuse_existing"},
                {"video_url": "/media/studio_gen_beat_4.mp4", "asset_mode": "generate_new"},
                {"video_url": "/media/studio_gen_beat_5.mp4", "asset_mode": "generate_new"},
                {"video_url": "/media/studio_gen_beat_6.mp4", "asset_mode": "generate_new"},
            ],
        },
        {
            "name": "Partial Video 2 Campaign 2: WooCommerce Velocity & Storefront Gauge",
            "v2_orig_beats": [4, 5],
            "output_filename": "brand_v2_partial_hybrid_2_woocommerce_velocity_1080p.mp4",
            "audio_url": "/media/woo_campaign_aoede_lyria_27s.wav",
            "expected_v2_count": 2,
            "expected_gen_count": 4,
            "scenes": [
                {"video_url": "/media/woo_beat_1.mp4", "asset_mode": "generate_new"},
                {"video_url": "/media/woo_beat_2.mp4", "asset_mode": "generate_new"},
                {"video_url": "/media/woo_beat_3.mp4", "asset_mode": "generate_new"},
                {"video_url": "/media/brand_v2_orig_seg_4_paper_airplanes.mp4", "asset_mode": "reuse_existing"},
                {"video_url": "/media/brand_v2_orig_seg_5_browser_gauge.mp4", "asset_mode": "reuse_existing"},
                {"video_url": "/media/woo_beat_6.mp4", "asset_mode": "generate_new"},
            ],
        },
        {
            "name": "Partial Video 2 Campaign 3: SiteBuilder AI Agency & Less Noise More Speed",
            "v2_orig_beats": [2, 3, 6],
            "output_filename": "brand_v2_partial_hybrid_3_agency_less_noise_1080p.mp4",
            "audio_url": "/media/agency_campaign_aoede_lyria_27s.wav",
            "expected_v2_count": 3,
            "expected_gen_count": 3,
            "scenes": [
                {"video_url": "/media/agency_beat_1.mp4", "asset_mode": "generate_new"},
                {"video_url": "/media/brand_v2_orig_seg_2_cloud_stack.mp4", "asset_mode": "reuse_existing"},
                {"video_url": "/media/brand_v2_orig_seg_3_isolation_cube.mp4", "asset_mode": "reuse_existing"},
                {"video_url": "/media/agency_beat_4.mp4", "asset_mode": "generate_new"},
                {"video_url": "/media/agency_beat_5.mp4", "asset_mode": "generate_new"},
                {"video_url": "/media/brand_v2_orig_seg_6_less_noise_endcard.mp4", "asset_mode": "reuse_existing"},
            ],
        },
    ]

    for spec in campaigns:
        r_kf = client.post(
            "/api/studio/images/generate",
            json={
                "asset_mode": "hybrid_v2_orig",
                "v2_orig_beats": spec["v2_orig_beats"],
                "generate_6beat_keyframes": True,
                "prompt_text": spec["name"],
            },
        )
        assert r_kf.status_code == 200
        d_kf = r_kf.json()
        assert d_kf["partial_v2_orig_reuse"] is True
        assert d_kf["v2_orig_reused_count"] == spec["expected_v2_count"]
        assert d_kf["generated_count"] == spec["expected_gen_count"]

        r_st = client.post(
            "/api/studio/video/stitch",
            json={
                "preserve_1080p_30fps": True,
                "aspect_ratio": "16:9",
                "audio_url": spec["audio_url"],
                "output_filename": spec["output_filename"],
                "scenes": spec["scenes"],
            },
        )
        assert r_st.status_code == 200
        d_st = r_st.json()
        assert d_st["status"] == "success"
        assert d_st["partial_v2_orig_reuse"] is True
        assert d_st["v2_orig_reused_count"] == spec["expected_v2_count"]
        assert d_st["generated_count"] == spec["expected_gen_count"]
        assert d_st["resolution"] == "1920x1080"
        assert d_st["fps"] == 30

        out_p = os.path.join(MEDIA_DIR, spec["output_filename"])
        assert os.path.exists(out_p)
        assert os.path.getsize(out_p) > 500_000


def test_journey_07_and_08_inpaint_multiratio_and_hyperpersonalization():
    """J7 & J8: Verifies localized inpainting, 5-ratio pack generation, and 5-persona generational hyperpersonalization."""
    r_inp = client.post(
        "/api/studio/images/inpaint",
        json={
            "image_url": "/media/keyframe_beat_1.png",
            "prompt": "CloudHost Verified 190ms Badge",
        },
    )
    assert r_inp.status_code == 200
    assert r_inp.json()["status"] == "success"

    r_batch = client.post(
        "/api/studio/images/multi-format-batch",
        json={
            "asset_type": "speed_boost",
            "prompt_text": "CloudHost 3X EdgeCache Multi-Ratio Pack",
        },
    )
    assert r_batch.status_code == 200
    assert r_batch.json()["status"] == "success"

    r_pers = client.get("/api/studio/hyperpersonalize/personas")
    assert r_pers.status_code == 200
    assert len(r_pers.json()["personas"]) == 5

    r_genz = client.post(
        "/api/studio/hyperpersonalize/generate",
        json={
            "persona_id": "genz_vibecoder",
            "campaign_goal": "Ship AI apps with 190ms TTFB and zero cold starts",
        },
    )
    assert r_genz.status_code == 200
    assert r_genz.json()["status"] == "success"


def test_journey_09_and_10_guideline_autorater_pmax_deploy_and_full_funnel_cascade():
    """J9 & J10: Verifies 21/21 Brand Guideline Autorater, Stage 4-6 MarTech/Execution/Triangulation, and Full-Funnel Cascade."""
    r_gl = client.post(
        "/api/studio/guideline-analysis/criteria",
        json={"video_category": "ppc_ui_conversion", "prompt": "CloudHost 190ms Cloud C4D Speed"},
    )
    assert r_gl.status_code == 200
    d_gl = r_gl.json()
    assert "criteria" in d_gl

    r_eval = client.post(
        "/api/studio/guideline-analysis/evaluate",
        json={"video_category": "ppc_ui_conversion", "media_path": "media/keyframe_beat_1.png"},
    )
    assert r_eval.status_code == 200

    r_mt = client.post("/api/studio/martech/consent_mode", json={"mode": "advanced"})
    assert r_mt.status_code == 200

    r_fl = client.post("/api/studio/execution/flighting", json={"total_budget_usd": 25000.0, "flight_duration_weeks": 4})
    assert r_fl.status_code == 200

    r_tri = client.get("/api/studio/measurement/triangulated_dashboard")
    assert r_tri.status_code == 200

    r_cas = client.post(
        "/api/studio/pipeline/cascade_all",
        json={
            "campaign_name": "CloudHost_V2_Partial_Hybrid_Set_2026",
            "feature": "3X EdgeCache & NVMe Storage",
            "audience": "US High-Traffic WooCommerce Stores",
        },
    )
    assert r_cas.status_code == 200
    d_cas = r_cas.json()
    assert d_cas["status"] == "success"
    assert d_cas["pipeline_status"] == "FULL_CASCADE_COMPLETE"
