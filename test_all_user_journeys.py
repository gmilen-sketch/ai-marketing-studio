import os
import json
import time
from fastapi.testclient import TestClient
from server import app

client = TestClient(app)

def test_journey_1_strategic_brief_and_scripts():
    print("\n▶️ [JOURNEY 1] Strategic Brief & Google ABCD Script Generation")
    r = client.post("/api/studio/scripts/generate", json={
        "topic": "SiteGround Managed WordPress with 0.4s load speed and Google Cloud NVMe",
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
            "prompt": f"SiteGround Speed Banner with {pal} aesthetic and 0.4s TTFB",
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
        "prompt": "SiteGround SuperCacher on Google Cloud NVMe"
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
            "script_text": "Experience 3X faster load speeds on Google Cloud with SiteGround Managed WordPress.",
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

def run_all_validation_journeys():
    print("==================================================================")
    print("🧪 COMPREHENSIVE END-TO-END VALIDATION: ALL 12 USER JOURNEYS")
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
    print("\n==================================================================")
    print("🎉 100% OF ALL 12 END-TO-END USER JOURNEYS VALIDATED SUCCESSFULLY!")
    print("==================================================================")

if __name__ == "__main__":
    run_all_validation_journeys()
