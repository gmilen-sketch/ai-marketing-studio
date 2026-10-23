"""
Role: Unit and integration test suite for the SiteGround Guideline Analysis & 3-Video Prototype Studio.
Purpose: Verifies the 3-tier DSG/GQM + BAS binary autorater rubric generator, polarity-normalized scoring,
closed-loop <1% brand error optimizer, and physical MP4 rendering for all 3 SiteGround video categories.
How It Is Used: Executed via `uv run pytest tests/unit/test_guideline_analysis_and_prototype.py`.
"""

from pathlib import Path
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.guideline_analysis import (
    SITEGROUND_DEFAULT_BRAND_GUIDELINES,
    SITEGROUND_VIDEO_CATEGORY_PRESETS,
    build_siteground_prototype_showcase,
    evaluate_media_with_questions,
    generate_guideline_criteria,
    run_closed_loop_brand_optimizer,
)
from app.studio_api import router as studio_router


def _build_client() -> TestClient:
    api_app = FastAPI()
    api_app.include_router(studio_router)
    return TestClient(api_app)


def test_generate_three_tier_guideline_criteria():
    """Verify General, DSG/GQM scene-graph tuples, and polarity-normalized BAS questions are generated."""
    res = generate_guideline_criteria(
        prompt="SiteGround SuperCacher split-screen with developer and real UI dashboard.",
        video_category="ppc_ui_conversion",
        additional_guidance="DO NOT allow purple neon drift.\nDO lock official SiteGround logo.",
        brand_profile=SITEGROUND_DEFAULT_BRAND_GUIDELINES.model_dump(),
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
        media_path="assets/sg_chat_agents.png",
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
    preset = SITEGROUND_VIDEO_CATEGORY_PRESETS["ppc_ui_conversion"]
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


def test_render_all_three_siteground_category_videos_and_api():
    """Verify all 3 SiteGround category MP4 videos render on disk and the FastAPI endpoints respond 200."""
    repo_root = Path(__file__).resolve().parents[2]
    showcase = build_siteground_prototype_showcase(force_render=False)
    assert showcase["status"] == "success"
    assert len(showcase["categories"]) == 3
    assert len(showcase["asset_intake_checklist_for_stela"]) == 4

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
