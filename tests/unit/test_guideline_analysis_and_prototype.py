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
Role: Unit and integration test suite for the CloudHost Guideline Analysis & 3-Video Prototype Studio.
Purpose: Verifies the 3-tier DSG/GQM + BAS binary autorater rubric generator, polarity-normalized scoring,
closed-loop <1% brand error optimizer, and physical MP4 rendering for all 3 CloudHost video categories.
How It Is Used: Executed via `uv run pytest tests/unit/test_guideline_analysis_and_prototype.py`.
"""

from pathlib import Path
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.guideline_analysis import (
    CLOUDHOST_DEFAULT_BRAND_GUIDELINES,
    CLOUDHOST_VIDEO_CATEGORY_PRESETS,
    build_cloudhost_prototype_showcase,
    evaluate_media_with_questions,
    generate_guideline_criteria,
    produce_cloudhost_sample_style_video,
    run_closed_loop_brand_optimizer,
)
from app.auth import router as auth_router
from app.studio_api import router as studio_router


def _build_client() -> TestClient:
    api_app = FastAPI()
    api_app.include_router(studio_router)
    api_app.include_router(auth_router)
    return TestClient(api_app)


def test_generate_three_tier_guideline_criteria():
    """Verify General, DSG/GQM scene-graph tuples, and polarity-normalized BAS questions are generated."""
    res = generate_guideline_criteria(
        prompt="CloudHost EdgeCache split-screen with developer and real UI dashboard.",
        video_category="ppc_ui_conversion",
        additional_guidance="DO NOT allow purple neon drift.\nDO lock official CloudHost logo.",
        brand_profile=CLOUDHOST_DEFAULT_BRAND_GUIDELINES.model_dump(),
    )
    assert res["status"] == "success"
    criteria = res["criteria"]
    assert "General" in criteria
    assert "DSG/GQM" in criteria
    assert "Brand Alignment (BAS)" in criteria
    assert len(criteria["General"]) == 5
    assert len(criteria["DSG/GQM"]) >= 5
    assert len(criteria["Brand Alignment (BAS)"]) >= 6
    assert "{1}[" in res["dsg_annotated_keywords"]
    # Polarity normalization check: DO NOT rules are converted to "Is the asset completely free of ...?" where "yes" == compliant
    assert any("completely free of" in q.lower() for q in criteria["Brand Alignment (BAS)"])


def test_polarity_normalized_evaluation_detects_faulty_prompt():
    """Verify uncalibrated/faulty prompts fail BAS checks and calibrated prompts achieve 100% compliance (0% error)."""
    faulty_prompt = (
        "Show a purple neon warning banner with gibberish text and raw diffusion ui without logo."
    )
    rubric = generate_guideline_criteria(
        prompt=faulty_prompt,
        video_category="ppc_ui_conversion",
    )
    faulty_eval = evaluate_media_with_questions(
        media_path="assets/brand_chat_agents.png",
        criteria=rubric["criteria"],
        prompt=faulty_prompt,
        uncalibrated_draft_mode=True,
    )
    assert faulty_eval["overall_compliance_pct"] < 100.0
    assert faulty_eval["margin_of_error_pct"] > 1.0
    assert faulty_eval["meets_sub_1pct_error_gate"] is False
    assert faulty_eval["failed_count"] >= 2


def test_closed_loop_brand_optimizer_converges_under_one_percent_error():
    """Verify the Generator -> Evaluator -> Optimizer loop converges to < 1.0% margin of error."""
    preset = CLOUDHOST_VIDEO_CATEGORY_PRESETS["ppc_ui_conversion"]
    loop_res = run_closed_loop_brand_optimizer(
        prompt=preset["default_prompt"],
        video_category="ppc_ui_conversion",
        render_video=False,
    )
    assert loop_res["status"] == "success"
    assert len(loop_res["iterations"]) == 2
    assert loop_res["initial_compliance_pct"] < 100.0
    assert loop_res["final_compliance_pct"] == 100.0
    assert loop_res["final_margin_of_error_pct"] == 0.0
    assert loop_res["meets_sub_1pct_error_gate"] is True


def test_render_all_three_cloudhost_category_videos_and_api():
    """Verify all 3 CloudHost category MP4 videos render on disk and the FastAPI endpoints respond 200."""
    repo_root = Path(__file__).resolve().parents[2]
    showcase = build_cloudhost_prototype_showcase(force_render=False)
    assert showcase["status"] == "success"
    assert len(showcase["categories"]) == 3
    assert len(showcase["brand_asset_intake_checklist"]) == 4

    for cat_key in ("social_engagement", "brand_awareness_abcd", "ppc_ui_conversion"):
        cat_data = showcase["categories"][cat_key]
        assert cat_data["meets_sub_1pct_error_gate"] is True
        assert cat_data["final_margin_of_error_pct"] == 0.0
        mp4_path = repo_root / "media" / cat_data["preset_metadata"]["output_filename"]
        assert mp4_path.exists(), f"Missing rendered MP4 for {cat_key}: {mp4_path}"
        assert mp4_path.stat().st_size > 20_000

    client = _build_client()
    resp = client.get("/api/studio/prototype-showcase?force_render=false")
    assert resp.status_code == 200
    payload = resp.json()
    assert len(payload["categories"]) == 3


def test_produce_cloudhost_sample_style_videos_and_api():
    """Verify the user journeys producing videos modeled on both CloudHost sample videos ('reference video - graphics only.mp4' & 'video-for-revamping.mp4')."""
    client = _build_client()
    for style_key, expected_url, expected_scenes in [
        ("reference_graphics_style", "/media/brand_produced_reference_graphics_16x9.mp4", 6),
        ("revamped_tech_explainer_style", "/media/brand_produced_revamped_tech_16x9.mp4", 6),
    ]:
        res = produce_cloudhost_sample_style_video(
            template_style=style_key,
            headline="Premium Cloud Hosting",
            offer_price="2.99 a month",
            cta_text="GET THE DEAL",
            render_video=False,
        )
        assert res["status"] == "success"
        assert res["video_url"] == expected_url
        assert len(res["scene_breakdown"]) == expected_scenes
        assert res["final_compliance_pct"] == 100.0
        assert res["final_margin_of_error_pct"] == 0.0
        assert res["meets_sub_1pct_error_gate"] is True

        api_resp = client.post(
            "/api/studio/cloudhost-video-producer/generate",
            json={"template_style": style_key, "render_video": False},
        )
        assert api_resp.status_code == 200
        assert api_resp.json()["video_url"] == expected_url


def test_google_account_auth_and_primary_admin():
    """Verify Google Account / Gmail / Google Workspace authentication and primary admin protection."""
    from app.auth import PRIMARY_ADMIN_EMAIL

    client = _build_client()
    r_me = client.get("/api/auth/me")
    assert r_me.status_code == 200
    me_payload = r_me.json()
    assert me_payload["status"] == "success"
    assert me_payload["user"]["email"] == PRIMARY_ADMIN_EMAIL
    assert me_payload["user"]["is_admin"] is True

    # Add a Gmail account and a Workspace account
    r_add = client.post(
        "/api/auth/admin/add_user",
        json={
            "email": "unit.test.user@gmail.com, unit.workspace@company.io",
            "name": "Unit Test User",
            "role": "Senior Performance Marketer",
        },
    )
    assert r_add.status_code == 200
    assert r_add.json()["count"] == 2

    # Sign in with Google account
    r_signin = client.post(
        "/api/auth/google/signin",
        json={"email": "unit.test.user@gmail.com", "name": "Unit Test User"},
    )
    assert r_signin.status_code == 200
    assert r_signin.json()["user"]["account_type"] == "Google Account (Personal Gmail)"
    assert r_signin.json()["user"]["status"] == "APPROVED"

    # Switch back to PRIMARY_ADMIN_EMAIL and clean up
    client.post("/api/auth/google/signin", json={"email": PRIMARY_ADMIN_EMAIL})
    for email_addr in ("unit.test.user@gmail.com", "unit.workspace@company.io"):
        r_del = client.post("/api/auth/admin/remove_user", json={"email": email_addr})
        assert r_del.status_code == 200


def test_parameterized_studio_6beat_specs_in_scripts_generate():
    """Verify /api/studio/scripts/generate returns general-purpose 6-beat 1080p @ 30 FPS scene_specs."""
    client = _build_client()
    r = client.post(
        "/api/studio/scripts/generate",
        json={
            "feature": "Google Cloud C4D + Accelerated PHP + SiteBuilder AI",
            "audience": "Scaling E-Commerce & SaaS Brands",
            "hook_style": "Result-First",
            "duration": 27,
        },
    )
    assert r.status_code == 200
    payload = r.json()
    assert payload["status"] == "success"
    specs = payload.get("studio_6beat_scene_specs", [])
    assert len(specs) == 6
    assert sum(int(s["frames"]) for s in specs) == 810
    assert [s["template"] for s in specs] == [
        "customer_reviews",
        "cloud_stack",
        "container_cube",
        "paper_airplanes",
        "speed_gauge_ui",
        "brand_endcard",
    ]


def test_encode_frames_to_mp4_clears_closed_stdin_for_py311_communicate(tmp_path, monkeypatch):
    """Regression guard for CPython 3.11 Popen._communicate() raising ValueError('flush of closed file')."""
    import subprocess
    from app import video_renderer

    real_popen = subprocess.Popen

    class _Py311StrictPopen(real_popen):
        def communicate(self, input=None, timeout=None):
            # Reproduce CPython 3.11 subprocess.Popen._communicate() behavior:
            # if self.stdin is not None, it unconditionally calls self.stdin.flush().
            if self.stdin is not None:
                self.stdin.flush()
            return super().communicate(input=input, timeout=timeout)

    monkeypatch.setattr(video_renderer.subprocess, "Popen", _Py311StrictPopen)
    monkeypatch.setenv("AMS_FAST_PIL_RENDER", "1")

    w, h = 64, 64
    frames = [bytes([16, 48, 36]) * (w * h) for _ in range(4)]
    out_mp4 = tmp_path / "py311_regression.mp4"
    result = video_renderer._encode_frames_to_mp4(
        frames_bytes_list=frames,
        w=w,
        h=h,
        fps=4,
        duration_sec=1,
        target_path=str(out_mp4),
        master_audio_rel="assets/__nonexistent_audio__.wav",
    )
    assert result == str(out_mp4)
    assert out_mp4.exists() and out_mp4.stat().st_size > 100


