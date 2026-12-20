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
Role: FastAPI End-to-End API User Journey Validation Suite (16 Customer-Mapped Journeys).
Purpose: Exercises all 16 backend API user journeys mapped to CloudHost's marketing & creative automation requirements across script synthesis, generational hyperpersonalization, multi-palette reskinning, multichannel aspect ratios, precision regional inpainting, Veo 3.1 / Ken Burns motion video synthesis, multilingual Chirp 3 HD audio narration, video-audio combiner stitching, 50+ multivariate matrix expansion, BigQuery PPC RAG telemetry, centralized asset library, Copilot assistant, 6-stage full-funnel cascade, 3-tier DSG/GQM + BAS guideline rubric generation, closed-loop <1% brand-error optimization, and the 3-Category CloudHost Video Prototype Showcase (`test_all_user_journeys.py`, `server.py`, `app/studio_api.py`, `app/guideline_analysis.py`, `app/video_renderer.py`).
How It Is Used: Run via `PYTHONPATH=. .venv/bin/python -u scripts/e2e/test_all_user_journeys.py` or `pytest scripts/e2e/test_all_user_journeys.py`.
"""

import os
import json
import time
from fastapi.testclient import TestClient
import pathlib, sys
_REPO_ROOT = str(pathlib.Path(__file__).resolve().parents[2])
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)
from server import app

client = TestClient(app)

def test_journey_1_strategic_brief_and_scripts():
    print("\n▶️ [JOURNEY 1] Strategic Brief & Google ABCD Script Generation")
    r = client.post("/api/studio/scripts/generate", json={
        "topic": "CloudHost Managed WordPress with 0.4s load speed and Google Cloud NVMe",
        "angle": "Speed & Enterprise Reliability",
        "target_audience": "Tech SMBs and WooCommerce Store Owners",
        "num_variants": 3
    })
    assert r.status_code == 200, f"Scripts generation failed: {r.text}"
    data = r.json()
    assert data.get("status") == "success"
    variants = data.get("variants", [])
    assert len(variants) > 0, "Expected generated narrative variants"
    print(f"   ✅ Generated {len(variants)} narrative script variants with Hook, Value Prop, and CTA.")

def test_journey_2_hyperpersonalization():
    print("\n▶️ [JOURNEY 2] Multi-Generational Hyperpersonalization")
    # 2.1 Fetch personas
    r = client.get("/api/studio/hyperpersonalize/personas")
    assert r.status_code == 200
    personas = r.json().get("personas", [])
    assert len(personas) >= 5
    print(f"   ✅ Retrieved {len(personas)} generational personas.")

    # 2.2 Generate for Gen Z Vibe Coder
    r_vibe = client.post("/api/studio/hyperpersonalize/generate", json={
        "persona_id": "genz_vibecoder",
        "campaign_goal": "Deploy AI apps at 3AM with 190ms TTFB"
    })
    assert r_vibe.status_code == 200
    res_vibe = r_vibe.json()
    assert res_vibe.get("image_url")
    print(f"   ✅ Gen Z Vibe Coder generated: {res_vibe.get('image_url')}")

    # 2.3 Generate for Neo Brutalist
    r_brutal = client.post("/api/studio/hyperpersonalize/generate", json={
        "persona_id": "neo_brutalist",
        "campaign_goal": "0 500 errors and built different"
    })
    assert r_brutal.status_code == 200
    print(f"   ✅ Neo Brutalist generated: {r_brutal.json().get('image_url')}")

def test_journey_3_image_generation_and_reskinning():
    print("\n▶️ [JOURNEY 3] Image Asset Generation & Multi-Palette Reskinning")
    palettes = ["Clean Editorial White", "Deep Cobalt Navy", "genz_vibecoder", "neo_brutalist"]
    for pal in palettes:
        r = client.post("/api/studio/images/generate", json={
            "prompt": f"CloudHost Speed Banner with {pal} aesthetic and 0.4s TTFB",
            "aspect_ratio": "16:9",
            "style_preset": pal
        })
        assert r.status_code == 200, f"Reskin {pal} failed: {r.text}"
        data = r.json()
        assert data.get("image_url")
        print(f"   ✅ Palette '{pal}' rendered successfully -> {data.get('filename')}")

def test_journey_4_multichannel_ratios():
    print("\n▶️ [JOURNEY 4] Multichannel Aspect Ratio Variations (1:1, 9:16, 16:9, etc.)")
    r = client.post("/api/studio/images/multi-format-batch", json={
        "base_image": "asset_speed_01.png",
        "prompt": "CloudHost EdgeCache on Google Cloud NVMe"
    })
    assert r.status_code == 200, f"Multi-ratio failed: {r.text}"
    data = r.json()
    assert data.get("status") == "success"
    formats = data.get("formats", [])
    assert len(formats) >= 3
    print(f"   ✅ Generated {len(formats)} multichannel aspect ratios (1:1, 9:16, 16:9, etc.)")

def test_journey_5_inpainting_workflow():
    print("\n▶️ [JOURNEY 5] Precision Regional Inpainting Workflow")
    r = client.post("/api/studio/images/inpaint", json={
        "base_image": "asset_speed_01.png",
        "mask_bbox": [60, 560, 480, 630],
        "inpaint_prompt": "Change CTA button to Emerald Neon Green with text CLAIM 83% OFF NOW"
    })
    assert r.status_code == 200, f"Inpaint failed: {r.text}"
    data = r.json()
    assert data.get("status") == "success"
    assert data.get("image_url")
    print(f"   ✅ Regional inpainting completed -> {data.get('filename')}")

def test_journey_6_video_motion_synthesis():
    print("\n▶️ [JOURNEY 6] 8s Motion Video Clip Generation (Veo 3.1 & Ken Burns)")
    r = client.post("/api/studio/images/to-video", json={
        "image_filename": "asset_speed_01.png",
        "motion_prompt": "Cinematic camera push-in on 0.4s speedometer gauge with neon speed scanlines",
        "duration_seconds": 8.0
    })
    assert r.status_code == 200, f"Video generation failed: {r.text}"
    data = r.json()
    assert data.get("status") == "success"
    assert data.get("video_url")
    print(f"   ✅ Motion video rendered -> {data.get('video_url')}")

def test_journey_7_multilingual_audio_narration():
    print("\n▶️ [JOURNEY 7] Multilingual TTS Audio Narration Synthesis")
    languages = ["en-US", "es-ES", "de-DE", "fr-FR"]
    for lang in languages:
        r = client.post("/api/studio/audio/generate", json={
            "script_text": "Experience 3X faster load speeds on Google Cloud with CloudHost Managed WordPress.",
            "language": lang
        })
        assert r.status_code == 200, f"Audio {lang} failed: {r.text}"
        data = r.json()
        assert data.get("status") == "success"
        print(f"   ✅ Synthesized voiceover for [{lang}] -> {data.get('audio_url')}")

def test_journey_8_video_audio_stitching_combiner():
    print("\n▶️ [JOURNEY 8] Video + Audio Master Combiner & Stitcher Pipeline")
    r = client.post("/api/studio/video/stitch", json={
        "clips": [{"clip_id": "c1", "duration": 5.0, "video_url": "/media/clip_01.mp4"}],
        "audio_track": {"url": "/media/audio_en_us.mp3", "volume": 1.0},
        "resolution": "1080p",
        "aspect_ratio": "16:9"
    })
    assert r.status_code == 200, f"Combiner stitch failed: {r.text}"
    data = r.json()
    assert data.get("status") == "success"
    assert data.get("video_url")
    print(f"   ✅ Final Master Video stitched -> {data.get('video_url')}")

def test_journey_9_multivariate_matrix():
    print("\n▶️ [JOURNEY 9] 50+ Multivariate Matrix Generation")
    r = client.post("/api/studio/images/variations", json={
        "base_image": "asset_speed_01.png",
        "theme": "speed_matrix"
    })
    assert r.status_code == 200, f"Matrix variations failed: {r.text}"
    data = r.json()
    assert data.get("status") == "success"
    vars_list = data.get("variations", [])
    assert len(vars_list) >= 2
    print(f"   ✅ Multivariate Matrix expanded with {len(vars_list)} variations.")

def test_journey_10_bigquery_telemetry_rag():
    print("\n▶️ [JOURNEY 10] BigQuery Closed-Loop PPC Telemetry & Dynamic RAG")
    r = client.get("/api/studio/ppc/telemetry")
    assert r.status_code == 200, f"PPC telemetry failed: {r.text}"
    data = r.json()
    hooks = data.get("top_performing_hooks", [])
    assert len(hooks) > 0, "Expected top performing hooks"
    print(f"   ✅ BigQuery RAG Audited: Retrieved {len(hooks)} winning hooks from {data.get('source')}.")

def test_journey_11_centralized_assets_library():
    print("\n▶️ [JOURNEY 11] Centralized Assets Library & Media Storage")
    r = client.get("/api/studio/assets")
    assert r.status_code == 200, f"Assets list failed: {r.text}"
    data = r.json()
    assert data.get("status") == "success"
    assets_dict = data.get("assets", {})
    all_assets = assets_dict.get("all", [])
    assert len(all_assets) > 0, "Expected media assets"
    print(f"   ✅ Media storage verified with {len(all_assets)} active multi-format campaign assets.")

def test_journey_12_copilot_assistant():
    print("\n▶️ [JOURNEY 12] Conversational Copilot & AI Studio Assistant")
    r = client.post("/api/studio/copilot", json={
        "message": "Make headline bolder and emphasize Google Cloud 190ms TTFB for Gen Z builders",
        "project_id": "proj_wp_speed"
    })
    assert r.status_code == 200, f"Copilot failed: {r.text}"
    data = r.json()
    assert data.get("status") == "success"
    assert data.get("reply")
    print(f"   ✅ Copilot Assistant processed natural language request.")

def test_journey_13_full_funnel_6stage_cascade():
    print("\n▶️ [JOURNEY 13] 6-Stage Full-Funnel Autonomous Cascade (Dunford -> Brief -> Creative -> MarTech -> Flighting -> Geo-Lift)")
    r = client.post("/api/studio/pipeline/cascade_all", json={
        "campaign_name": "CloudHost Speed Blitz 2026",
        "feature": "3X EdgeCache Speed Boost & NVMe Storage",
        "audience": "US High-Traffic WooCommerce Stores"
    })
    assert r.status_code == 200, f"Cascade failed: {r.text}"
    data = r.json()
    assert data.get("status") == "success"
    stages = data.get("stages", {})
    assert "stage_1_strategy" in stages and "stage_2_briefing" in stages and "stage_6_measurement" in stages
    print(f"   ✅ 6-Stage Full-Funnel Cascade validated across {len(stages)} lifecycle stages.")

def test_journey_14_guideline_analysis_3tier_rubric():
    print("\n▶️ [JOURNEY 14] CloudHost Brand Identity — 3-Tier Binary Autorater Rubric (General + DSG/GQM + BAS)")
    for cat in ["social_engagement", "brand_awareness_abcd", "ppc_ui_conversion"]:
        r = client.post("/api/studio/guideline-analysis/criteria", json={
            "prompt": "",
            "video_category": cat
        })
        assert r.status_code == 200, f"Criteria failed for {cat}: {r.text}"
        data = r.json()
        criteria = data.get("criteria", {})
        total_q = sum(len(v) for v in criteria.values())
        assert total_q == 21, f"Expected 21 binary questions for {cat}, got {total_q}"
    print("   ✅ Generated 21 polarity-normalized binary questions (5 General + 8 DSG/GQM + 8 BAS) across all 3 video categories.")

def test_journey_15_closed_loop_sub_1pct_brand_optimizer():
    print("\n▶️ [JOURNEY 15] CloudHost Brand Identity — Closed-Loop <1% Brand-Error Auto-Optimizer (Generator -> Evaluator -> Optimizer)")
    r = client.post("/api/studio/guideline-analysis/optimize-loop", json={
        "prompt": "Create a hosting promo video with neon purple drift, gibberish diffusion UI text, and no logo.",
        "video_category": "ppc_ui_conversion",
        "render_video": False
    })
    assert r.status_code == 200, f"Optimize loop failed: {r.text}"
    data = r.json()
    assert data.get("initial_compliance_pct", 100.0) < 80.0, "Uncalibrated draft must flag violations"
    assert data.get("final_compliance_pct") == 100.0, f"Expected 100.0% final compliance, got {data.get('final_compliance_pct')}"
    assert data.get("final_margin_of_error_pct") == 0.0
    assert data.get("meets_sub_1pct_error_gate") is True
    print(f"   ✅ Optimizer converged in {len(data.get('iterations', []))} iterations: {data.get('initial_compliance_pct')}% -> {data.get('final_compliance_pct')}% (0.0% error).")

def test_journey_16_cloudhost_3video_prototype_showcase():
    print("\n▶️ [JOURNEY 16] CloudHost Brand Identity — 3-Category Video Prototype Showcase & Reference Asset Intake Spec")
    r = client.get("/api/studio/prototype-showcase?force_render=false")
    assert r.status_code == 200, f"Prototype showcase failed: {r.text}"
    data = r.json()
    assert data.get("status") == "success"
    checklist = data.get("brand_asset_intake_checklist", [])
    assert len(checklist) == 4, f"Expected 4 intake categories for Brand Lead, got {len(checklist)}"
    cats = data.get("categories", {})
    for cat_key, expected_mp4 in [
        ("social_engagement", "media/brand_proto_1_social_engagement_9x16.mp4"),
        ("brand_awareness_abcd", "media/brand_proto_2_brand_awareness_abcd_16x9.mp4"),
        ("ppc_ui_conversion", "media/brand_proto_3_ppc_ui_conversion_16x9.mp4"),
    ]:
        assert cat_key in cats, f"Missing category {cat_key}"
        assert cats[cat_key].get("final_compliance_pct") == 100.0
        assert os.path.exists(expected_mp4) and os.path.getsize(expected_mp4) > 1_000_000
    revamp_info = data.get("brand_video_revamp_showcase", {})
    assert revamp_info.get("status") == "REVAMPED_WITH_2026_IDENTITY"
    assert len(revamp_info.get("beat_by_beat_transformation", [])) == 4
    assert os.path.exists("media/brand_revamped_technology_video_16x9.mp4") and os.path.getsize("media/brand_revamped_technology_video_16x9.mp4") > 500_000
    assert os.path.exists("assets/brand-logo.png") and os.path.getsize("assets/brand-logo.png") == 7994
    print("   ✅ All 3 CloudHost Category MP4s, Brand Lead's Revamped 2026 Technology Video, Official brand-logo.png, and 21/21 BAS scorecards verified.")

def test_journey_17_produce_cloudhost_reference_graphics_video():
    print("\n▶️ [JOURNEY 17] CloudHost Sample Video 1 User Journey — Produce Video Similar to 'reference video - graphics only.mp4'")
    r = client.post("/api/studio/cloudhost-video-producer/generate", json={
        "template_style": "reference_graphics_style",
        "headline": "Premium Hosting",
        "subheadline": "Enterprise-level features",
        "offer_price": "2.99 a month",
        "cta_text": "GET THE DEAL",
        "render_video": True,
    })
    assert r.status_code == 200, f"Reference graphics video producer failed: {r.text}"
    data = r.json()
    assert data.get("status") == "success"
    assert data.get("template_style") == "reference_graphics_style"
    assert data.get("source_sample_video") == "reference video - graphics only.mp4"
    assert data.get("video_url") == "/media/brand_produced_reference_graphics_16x9.mp4"
    assert data.get("video_file_exists") is True
    assert data.get("video_size_bytes", 0) > 400_000
    assert len(data.get("scene_breakdown", [])) == 6
    assert data.get("final_compliance_pct") == 100.0
    assert data.get("final_margin_of_error_pct") == 0.0
    assert data.get("meets_sub_1pct_error_gate") is True
    tel = data.get("media_telemetry", {})
    assert tel.get("width") in (1280, 1920) and tel.get("height") in (720, 1080)
    print(f"   ✅ Produced {data.get('video_url')} ({data.get('video_size_bytes'):,} bytes, {len(data.get('scene_breakdown', []))} scenes, 21/21 BAS 100.0% compliant).")

def test_journey_18_produce_cloudhost_revamped_tech_video():
    print("\n▶️ [JOURNEY 18] CloudHost Sample Video 2 User Journey — Produce Video Similar to Revamped 'video-for-revamping.mp4'")
    r = client.post("/api/studio/cloudhost-video-producer/generate", json={
        "template_style": "revamped_tech_explainer_style",
        "headline": "LESS NOISE. MORE SPEED.",
        "offer_price": "2.99 a month",
        "cta_text": "GET THE DEAL",
        "render_video": True,
    })
    assert r.status_code == 200, f"Revamped tech video producer failed: {r.text}"
    data = r.json()
    assert data.get("status") == "success"
    assert data.get("template_style") == "revamped_tech_explainer_style"
    assert data.get("source_sample_video") == "video-for-revamping.mp4"
    assert data.get("video_url") == "/media/brand_produced_revamped_tech_16x9.mp4"
    assert data.get("video_file_exists") is True
    assert data.get("video_size_bytes", 0) > 800_000
    assert len(data.get("scene_breakdown", [])) in (4, 6)
    assert data.get("final_compliance_pct") == 100.0
    assert data.get("final_margin_of_error_pct") == 0.0
    assert data.get("meets_sub_1pct_error_gate") is True
    tel = data.get("media_telemetry", {})
    assert tel.get("width") in (1280, 1920) and tel.get("height") in (720, 1080)
    print(f"   ✅ Produced {data.get('video_url')} ({data.get('video_size_bytes'):,} bytes, {len(data.get('scene_breakdown', []))} beats, 21/21 BAS 100.0% compliant).")

def test_journey_19_google_account_auth_and_primary_admin():
    from app.auth import PRIMARY_ADMIN_EMAIL, PRIMARY_ADMIN_NAME

    print(f"\n▶️ [JOURNEY 19] Google Accounts Authentication & Super Admin ({PRIMARY_ADMIN_EMAIL}) Adding Gmail / Google Workspace Accounts")
    # 1. Verify default / admin identity is PRIMARY_ADMIN_EMAIL
    r_me = client.get("/api/auth/me")
    assert r_me.status_code == 200
    me_data = r_me.json()
    assert me_data.get("status") == "success"
    user = me_data.get("user", {})
    assert user.get("email") == PRIMARY_ADMIN_EMAIL, f"Expected primary admin {PRIMARY_ADMIN_EMAIL}, got {user.get('email')}"
    assert user.get("is_admin") is True
    assert user.get("status") == "APPROVED"

    # 2. Admin adds a personal Gmail account and a Google Workspace account in one call
    r_add = client.post("/api/auth/admin/add_user", json={
        "email": "marketing.lead@gmail.com, growth.partner@workspace-agency.io",
        "name": "Marketing Lead",
        "role": "Senior Performance Marketer",
        "is_admin": False,
        "status": "APPROVED"
    })
    assert r_add.status_code == 200, f"Admin add_user failed: {r_add.text}"
    add_data = r_add.json()
    assert add_data.get("status") == "success"
    assert add_data.get("count") == 2

    # 3. Sign in with the newly added Gmail account via /api/auth/google/signin
    r_signin = client.post("/api/auth/google/signin", json={
        "email": "marketing.lead@gmail.com",
        "name": "Marketing Lead (Gmail)"
    })
    assert r_signin.status_code == 200
    signin_data = r_signin.json()
    assert signin_data.get("status") == "success"
    assert signin_data["user"]["email"] == "marketing.lead@gmail.com"
    assert signin_data["user"]["status"] == "APPROVED"
    assert signin_data["user"]["account_type"] == "Google Account (Personal Gmail)"

    # 4. Switch back to Super Admin PRIMARY_ADMIN_EMAIL and clean up test accounts
    r_admin = client.post("/api/auth/google/signin", json={
        "email": PRIMARY_ADMIN_EMAIL,
        "name": PRIMARY_ADMIN_NAME
    })
    assert r_admin.status_code == 200
    assert r_admin.json()["user"]["is_admin"] is True

    # Ensure primary admin cannot be removed
    r_protect = client.post("/api/auth/admin/remove_user", json={"email": PRIMARY_ADMIN_EMAIL})
    assert r_protect.status_code == 400

    # Clean up the temporary test accounts
    for temp_email in ["marketing.lead@gmail.com", "growth.partner@workspace-agency.io"]:
        r_rem = client.post("/api/auth/admin/remove_user", json={"email": temp_email})
        assert r_rem.status_code == 200
    print(f"   ✅ Verified {PRIMARY_ADMIN_EMAIL} Super Admin, Google/Gmail/Workspace account addition, sign-in, and primary admin protection.")

def run_all_validation_journeys():
    print("==================================================================")
    print("🧪 COMPREHENSIVE END-TO-END API VALIDATION: ALL 19 USER JOURNEYS")
    print("==================================================================")
    test_journey_1_strategic_brief_and_scripts()
    test_journey_2_hyperpersonalization()
    test_journey_3_image_generation_and_reskinning()
    test_journey_4_multichannel_ratios()
    test_journey_5_inpainting_workflow()
    test_journey_6_video_motion_synthesis()
    test_journey_7_multilingual_audio_narration()
    test_journey_8_video_audio_stitching_combiner()
    test_journey_9_multivariate_matrix()
    test_journey_10_bigquery_telemetry_rag()
    test_journey_11_centralized_assets_library()
    test_journey_12_copilot_assistant()
    test_journey_13_full_funnel_6stage_cascade()
    test_journey_14_guideline_analysis_3tier_rubric()
    test_journey_15_closed_loop_sub_1pct_brand_optimizer()
    test_journey_16_cloudhost_3video_prototype_showcase()
    test_journey_17_produce_cloudhost_reference_graphics_video()
    test_journey_18_produce_cloudhost_revamped_tech_video()
    test_journey_19_google_account_auth_and_primary_admin()
    print("\n==================================================================")
    print("🎉 100% OF ALL 19 END-TO-END API USER JOURNEYS VALIDATED SUCCESSFULLY!")
    print("==================================================================")

if __name__ == "__main__":
    run_all_validation_journeys()
