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

"""Unit tests for Phase 1 model_router + SDK/location hygiene and Phase 5a security hardening."""

from __future__ import annotations

import json
import pathlib
import re
from unittest.mock import MagicMock

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from app import model_router
from app.auth import router as auth_router
from app.studio_api import resolve_safe_media_path, router as studio_router


def _build_studio_client() -> TestClient:
    api = FastAPI()
    api.include_router(studio_router)
    api.include_router(auth_router)
    return TestClient(api)


def test_model_router_defaults_and_runtime_env_overrides(monkeypatch):
    for key in (
        "GOOGLE_CLOUD_LOCATION",
        "GEMINI_LOCATION",
        "AMS_AGENT_MODEL",
        "GEMINI_MODEL",
        "AMS_STRATEGY_CRITIC_MODEL",
        "AMS_FAST_MODEL",
        "AMS_FALLBACK_MODEL",
        "AMS_HERO_MODEL",
        "AMS_IMAGE_MODEL",
        "AMS_IMAGE_FAST_MODEL",
        "AMS_VIDEO_MODEL",
        "AMS_VIDEO_FALLBACK_MODEL",
        "AMS_TTS_MODEL",
        "AMS_MUSIC_MODEL",
        "AMS_EMBEDDING_MODEL",
    ):
        monkeypatch.delenv(key, raising=False)

    assert model_router.get_inference_location() == "global"
    assert model_router.get_agent_model() == "gemini-4-hydrogen"
    assert model_router.get_strategy_critic_model() == "gemini-4-neon"
    assert model_router.get_fast_model() == "gemini-3.5-flash-lite"
    assert model_router.get_fallback_model() == "gemini-3.8-flash"
    assert model_router.get_hero_model() == "gemini-4-carbon"
    assert model_router.get_image_model() == "gemini-nano-banana-3"
    assert model_router.get_image_fallback_models()[0] == "gemini-nano-banana-2.1"
    assert model_router.get_image_fast_model() == "gemini-nano-banana-2.1"
    assert model_router.get_video_model() == "gemini-omni-1.2-flash"
    assert model_router.get_video_fallback_model() == "veo-3.1-fast-generate-001"
    assert model_router.get_tts_model() == "gemini-3.8-flash-tts"
    assert model_router.get_music_model() == "lyria-3-clip-preview"
    assert model_router.get_embedding_model() == "gemini-embedding-2"

    # Confirm runtime overrides work immediately without module reload
    monkeypatch.setenv("AMS_AGENT_MODEL", "gemini-4-argon")
    monkeypatch.setenv("GOOGLE_CLOUD_LOCATION", "europe-west4")
    monkeypatch.setenv("AMS_IMAGE_MODEL", "gemini-nano-banana-2.1")
    assert model_router.get_agent_model() == "gemini-4-argon"
    assert model_router.get_inference_location() == "europe-west4"
    assert model_router.get_image_model() == "gemini-nano-banana-2.1"


def test_compute_profiles_and_hero_hitl_gating():
    fast = model_router.resolve_profile_models("Live_Demo_Fast")
    assert fast["profile"] == "Live_Demo_Fast"
    assert fast["thinking_level"] == "LOW"
    assert fast["image_model"] == model_router.get_image_fast_model()

    balanced = model_router.resolve_profile_models("Balanced_Production")
    assert balanced["profile"] == "Balanced_Production"
    assert balanced["thinking_level"] == "MEDIUM"
    assert balanced["critic_thinking_level"] == "HIGH"
    assert balanced["critic_model"] == model_router.get_strategy_critic_model()

    hero_unconfirmed = model_router.resolve_profile_models(
        "Hero_Campaign", confirm_hero_compute=False
    )
    assert hero_unconfirmed["profile"] == "Balanced_Production"
    assert hero_unconfirmed["hero_confirmed"] is False
    assert hero_unconfirmed["downgraded_warning"]

    hero_confirmed = model_router.resolve_profile_models(
        "Hero_Campaign", confirm_hero_compute=True
    )
    assert hero_confirmed["profile"] == "Hero_Campaign"
    assert hero_confirmed["hero_confirmed"] is True
    assert hero_confirmed["agent_model"] == model_router.get_hero_model()
    assert hero_confirmed["thinking_level"] == "HIGH"
    assert hero_confirmed["image_resolution"] == "4K"
    assert hero_confirmed["video_resolution"] == "4K"


def test_thinking_normalization_and_config_builder():
    assert model_router.normalize_thinking_level("MINIMAL", "gemini-4-hydrogen") == "LOW"
    assert model_router.normalize_thinking_level("MINIMAL", "gemini-3.8-flash") == "MINIMAL"
    assert model_router.normalize_thinking_level("XHIGH", "gemini-4-neon") == "XHIGH"
    assert model_router.normalize_thinking_level("XHIGH", "gemini-3.8-flash") == "HIGH"

    cfg = model_router.build_generate_content_config(
        "gemini-4-hydrogen",
        thinking_level="MINIMAL",
        include_thoughts=True,
        response_mime_type="application/json",
    )
    assert cfg.temperature is None
    assert cfg.thinking_config is not None
    assert cfg.thinking_config.thinking_budget is None
    assert str(cfg.thinking_config.thinking_level).endswith("LOW")

    assert (
        model_router.normalize_video_model_choice("gemini-omni-flash-preview")
        == "gemini-omni-1.2-flash"
    )
    assert (
        model_router.normalize_video_model_choice("veo-3.1-lite")
        == "veo-3.1-fast-generate-001"
    )
    assert (
        model_router.normalize_video_model_choice("veo-3.1-generate-001")
        == "veo-3.1-generate-001"
    )


def test_health_endpoints_return_catalog_and_sdk_versions():
    client = _build_studio_client()
    r_studio = client.get("/api/studio/health")
    assert r_studio.status_code == 200
    data = r_studio.json()
    assert data["status"] == "ok"
    assert data["location"] == "global"
    assert "google_genai_version" in data
    assert "google_adk_version" in data
    assert data["compute_profiles"] == list(model_router.COMPUTE_PROFILES)
    assert data["models"]["agent"] == model_router.get_agent_model()

    import server

    server_client = TestClient(server.app)
    r_root = server_client.get("/health")
    assert r_root.status_code == 200
    assert r_root.json()["models"]["image"] == model_router.get_image_model()


def test_no_retired_or_banned_model_slugs_in_code():
    repo_root = pathlib.Path(__file__).resolve().parents[2]
    banned = re.compile(
        r"\b(gemini-3\.6-flash|imagen-3\.0-generate-[a-z0-9-]+|gemini-omni-flash-preview|gemini-flash-latest|gemini-3\.5-flash(?!-lite)|gemini-3\.5-pro)\b"
    )
    violations: list[str] = []
    for base in ("app", "src", "tests/eval"):
        for py_file in (repo_root / base).rglob("*.py"):
            if py_file.name == "model_router.py":
                continue
            for idx, line in enumerate(py_file.read_text(encoding="utf-8").splitlines(), 1):
                if line.lstrip().startswith("#"):
                    continue
                m = banned.search(line)
                if m:
                    violations.append(f"{py_file.relative_to(repo_root)}:{idx}: {m.group(0)}")
    assert violations == [], f"Found retired/banned model slugs: {violations}"


def test_auth_rejects_forged_jwt_cookies_and_strict_unauth(monkeypatch):
    client = _build_studio_client()
    fake_jwt = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiIxMjMiLCJlbWFpbCI6ImF0dGFja2VyQGV2aWwuY29tIiwibmFtZSI6IkF0dGFja2VyIn0.invalidsig"

    # Forged Bearer token -> 401
    r_bearer = client.get("/api/auth/me", headers={"Authorization": f"Bearer {fake_jwt}"})
    assert r_bearer.status_code == 401

    # Forged /google/signin JWT -> 401
    r_signin = client.post(
        "/api/auth/google/signin",
        json={"email": "attacker@evil.com", "credential": fake_jwt},
    )
    assert r_signin.status_code == 401

    # Forged /google/verify JWT -> 401
    r_verify = client.post(
        "/api/auth/google/verify",
        json={"email": "attacker@evil.com", "credential": fake_jwt},
    )
    assert r_verify.status_code == 401

    # Tampered/unsigned brand_user_profile cookie -> 401
    client.cookies.set("brand_user_profile", json.dumps({"email": "admin@example.com"}))
    r_cookie = client.get("/api/auth/me")
    assert r_cookie.status_code == 401
    client.cookies.clear()

    # Strict Cloud Run mode -> unauthenticated /me and demo_login rejected
    monkeypatch.setenv("K_SERVICE", "prod")
    r_strict_me = client.get("/api/auth/me")
    assert r_strict_me.status_code == 401

    r_strict_spoof_iap = client.get(
        "/api/auth/me",
        headers={"x-goog-authenticated-user-email": "accounts.google.com:attacker@evil.com"},
    )
    assert r_strict_spoof_iap.status_code == 401

    r_strict_demo = client.post("/api/auth/demo_login")
    assert r_strict_demo.status_code == 403


def test_media_path_traversal_blocked_across_all_servers():
    import server
    from app import fast_api_app

    repo_root = pathlib.Path(__file__).resolve().parents[2]
    allowed_roots = [repo_root / "media", repo_root / "uploads", repo_root]

    for bad_name in ("../app/auth.py", "..\\app\\auth.py", "/etc/passwd", "users_access_db.json", ".env"):
        with pytest.raises(HTTPException) as exc_info:
            resolve_safe_media_path(bad_name, allowed_roots)
        assert exc_info.value.status_code == 403

    clients = (
        (_build_studio_client(), ("/api/studio/media/",)),
        (TestClient(server.app), ("/media/", "/uploads/")),
        (TestClient(fast_api_app.app), ("/media/", "/uploads/")),
    )
    traversal_payloads = ("..%2f..%2fetc%2fpasswd", "..%2fapp%2fauth.py", "/etc/passwd", "users_access_db.json")
    for test_client, prefixes in clients:
        for prefix in prefixes:
            for payload in traversal_payloads:
                resp = test_client.get(f"{prefix}{payload}")
                assert resp.status_code == 403, f"Expected 403 for {prefix}{payload}, got {resp.status_code}"


def test_dynamic_bigquery_rag_uses_parameterized_sql(monkeypatch):
    client = _build_studio_client()
    captured: dict = {}

    class _MockQueryJob:
        def result(self):
            return []

    class _MockBQClient:
        def __init__(self, project=None):
            captured["project"] = project

        def query(self, sql, job_config=None):
            captured["sql"] = sql
            captured["job_config"] = job_config
            return _MockQueryJob()

    monkeypatch.setattr("google.cloud.bigquery.Client", _MockBQClient)

    res = client.post(
        "/api/studio/analytics/dynamic_rag",
        json={
            "goal": "developer agency cloud speed",
            "audience": "EMEA WooCommerce",
            "feature": "3X EdgeCache cost reduction",
        },
    )
    assert res.status_code == 200
    sql = captured["sql"]
    assert "@cat_filter" in sql
    assert "@cohort_filter" in sql
    assert "@comp_filter" in sql
    assert "'{cat_filter}'" not in sql
    assert captured["job_config"] is not None
    param_names = {p.name: p.value for p in captured["job_config"].query_parameters}
    assert param_names["cat_filter"] == "cloud_hosting"
    assert param_names["cohort_filter"] == "COH-EMEA-DEV"
    assert param_names["comp_filter"] == "WP Engine"
