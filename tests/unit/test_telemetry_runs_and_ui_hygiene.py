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

"""Unit tests for Phase 3 telemetry broker, persistent run store, /static security, and Phase 5b UI hygiene."""

from __future__ import annotations

import asyncio
import json
import pathlib
import re
import time

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from app.run_store import WorkflowRunStore
from app.studio_api import _SAFE_STATIC_EXTENSIONS, resolve_safe_media_path, router as studio_router
from app.telemetry_broker import StudioTelemetryBroker, telemetry_broker
import server as server_mod


PROJECT_ROOT = pathlib.Path(__file__).resolve().parents[2]


def _build_api_client() -> TestClient:
    app = FastAPI()
    app.include_router(studio_router)
    return TestClient(app)


def test_telemetry_broker_cursor_cap_clear_and_stale_reset():
    broker = StudioTelemetryBroker()
    for i in range(270):
        broker.emit(
            "images",
            f"step {i}",
            state="RUNNING",
            progress_pct=min(99, i % 100),
            stage="images",
            model="gemini-nano-banana-2.1",
        )

    snap_all = broker.snapshot()
    assert snap_all["seq"] == 270
    assert len(snap_all["nodes"]["images"]["logs"]) == 250
    assert snap_all["nodes"]["images"]["logs"][0]["seq"] == 21
    assert snap_all["nodes"]["images"]["logs"][-1]["seq"] == 270

    snap_since = broker.snapshot(node_id="images", since_seq=265)
    assert [e["seq"] for e in snap_since["nodes"]["images"]["logs"]] == [266, 267, 268, 269, 270]

    # Verify 60s stale RUNNING reset
    with broker._lock:  # noqa: SLF001 - intentional state clock check
        broker._nodes["images"]["updated_at"] = time.time() - 65.0  # noqa: SLF001
    stale_snap = broker.snapshot(node_id="images")
    assert stale_snap["nodes"]["images"]["state"] == "IDLE"

    broker.clear("images")
    assert "images" not in broker.snapshot()["nodes"]


def test_telemetry_broker_sse_generator_yields_snapshot_and_live_event():
    broker = StudioTelemetryBroker()
    broker.emit("scripts", "Started script gen", state="RUNNING", progress_pct=20, model="gemini-4-hydrogen")

    async def _run_sse_check():
        gen = broker.stream_sse(request=None)
        first_chunk = await asyncio.wait_for(anext(gen), timeout=2.0)
        broker.emit("scripts", "Finished script gen", state="COMPLETED", progress_pct=100, model="gemini-4-hydrogen")
        second_chunk = await asyncio.wait_for(anext(gen), timeout=2.0)
        await gen.aclose()
        return first_chunk, second_chunk

    first, second = asyncio.run(_run_sse_check())
    assert "event: snapshot" in first
    assert "Started script gen" in first
    assert "data:" in second
    assert "Finished script gen" in second


def test_run_store_persistence_and_traversal_rejection(tmp_path, monkeypatch):
    monkeypatch.setenv("AMS_RUNS_DIR", str(tmp_path))
    store = WorkflowRunStore()

    saved = store.save_run(
        {
            "run_id": "run_demo_01",
            "title": "Demo Campaign Run",
            "project_id": "proj_wp_speed",
            "compute_profile": "Balanced_Production",
            "active_stage": 3,
            "canvas_nodes": [{"id": "launcher_node", "type": "launcher"}],
            "canvas_wires": [],
        }
    )
    assert saved["status"] == "success"
    assert saved["active_run_id"] == "run_demo_01"
    manifest_file = tmp_path / "run_demo_01" / "manifest.json"
    assert manifest_file.is_file()
    assert json.loads(manifest_file.read_text(encoding="utf-8"))["title"] == "Demo Campaign Run"

    listed = store.list_runs()
    assert listed["active_run_id"] == "run_demo_01"
    assert len(listed["runs"]) == 1
    assert listed["runs"][0]["node_count"] == 1

    loaded = store.select_run("run_demo_01")
    assert loaded["manifest"]["canvas_nodes"][0]["id"] == "launcher_node"

    # Reject path traversal
    for evil_id in ("../escape", "a/b", "..%2fetc", ".hidden", "foo\\bar"):
        with pytest.raises(HTTPException) as exc_info:
            store.select_run(evil_id)
        assert exc_info.value.status_code == 403
        with pytest.raises(HTTPException) as exc_save:
            store.save_run({"run_id": evil_id})
        assert exc_save.value.status_code == 403

    # Empty run_id auto-allocates a fresh run cleanly
    auto_run = store.select_run("")
    assert auto_run["active_run_id"].startswith("run_")

    # Projects store round-trip
    merged = store.load_projects_store({"proj_wp_speed": {"id": "proj_wp_speed", "name": "Default"}})
    merged["proj_custom"] = {"id": "proj_custom", "name": "Persisted Project"}
    store.save_projects_store(merged)
    reloaded = store.load_projects_store({"proj_wp_speed": {"id": "proj_wp_speed", "name": "Default"}})
    assert "proj_custom" in reloaded
    assert reloaded["proj_custom"]["name"] == "Persisted Project"


def test_telemetry_and_runs_api_endpoints(tmp_path, monkeypatch):
    monkeypatch.setenv("AMS_RUNS_DIR", str(tmp_path))
    client = _build_api_client()

    r_clear = client.post("/api/studio/node_logs/clear", json={})
    assert r_clear.status_code == 200

    # Endpoint calls emit live telemetry
    r_vault = client.post("/api/studio/vault/semantic_search", json={"query": "edgecache speed", "top_k": 2})
    assert r_vault.status_code == 200

    r_cascade = client.post("/api/studio/pipeline/cascade_all", json={"campaign_name": "Telemetry Audit"})
    assert r_cascade.status_code == 200

    r_logs = client.get("/api/studio/node_logs")
    assert r_logs.status_code == 200
    nodes = r_logs.json()["nodes"]
    assert "vault_search" in nodes
    assert "cascade_all" in nodes
    assert nodes["cascade_all"]["state"] == "COMPLETED"

    # Run save / list / select / reject traversal
    r_save = client.post(
        "/api/studio/runs/save",
        json={
            "run_id": "run_api_check",
            "title": "API Snapshot",
            "project_id": "proj_wp_speed",
            "canvas_nodes": [{"id": "n1"}, {"id": "n2"}],
        },
    )
    assert r_save.status_code == 200
    assert r_save.json()["active_run_id"] == "run_api_check"

    r_list = client.get("/api/studio/runs")
    assert r_list.status_code == 200
    assert any(r["run_id"] == "run_api_check" for r in r_list.json()["runs"])

    r_select = client.post("/api/studio/runs/select", json={"run_id": "run_api_check"})
    assert r_select.status_code == 200
    assert len(r_select.json()["manifest"]["canvas_nodes"]) == 2

    r_evil = client.post("/api/studio/runs/select", json={"run_id": "../evil"})
    assert r_evil.status_code == 403

    r_missing = client.post("/api/studio/runs/select", json={"run_id": "run_does_not_exist"})
    assert r_missing.status_code == 404

    # Project create persistence
    r_proj = client.post(
        "/api/studio/projects/create",
        json={"name": "Persisted Test Campaign", "target_audience": "Agencies"},
    )
    assert r_proj.status_code == 200
    assert (tmp_path / "projects_store.json").is_file()

    # Clean up live singleton logs
    telemetry_broker.clear()


def test_no_private_route_endpoint_names_on_studio_router():
    for route in studio_router.routes:
        ep = getattr(route, "endpoint", None)
        if ep is not None:
            assert not ep.__name__.startswith("_"), f"Private endpoint registered: {ep.__name__}"


def test_static_asset_serving_and_traversal_defense():
    client = TestClient(server_mod.app)

    css_resp = client.get("/static/css/studio_dock.css")
    assert css_resp.status_code == 200
    assert "text/css" in css_resp.headers.get("content-type", "")
    assert "#ams-bottom-dock" in css_resp.text

    js_resp = client.get("/static/js/studio_telemetry_dock.js")
    assert js_resp.status_code == 200
    assert "javascript" in js_resp.headers.get("content-type", "")
    assert "amsTelemetryStart" in js_resp.text

    for bad_path in (
        "/static/..%2fapp%2fauth.py",
        "/static/..%5capp%5cauth.py",
        "/static/.hidden.css",
        "/static/js/not_allowed.py",
    ):
        resp = client.get(bad_path)
        assert resp.status_code == 403, f"Expected 403 for {bad_path}, got {resp.status_code}"

    # Verify normalized paths passed straight to resolve_safe_media_path also raise 403
    for raw_bad in ("../app/auth.py", "css/../../pyproject.toml", ".env"):
        with pytest.raises(HTTPException) as exc_static:
            resolve_safe_media_path(
                raw_bad,
                [PROJECT_ROOT / "static"],
                allow_subdirs=True,
                allowed_extensions=_SAFE_STATIC_EXTENSIONS,
            )
        assert exc_static.value.status_code == 403

    missing = client.get("/static/css/missing_file.css")
    assert missing.status_code == 404

    # Also verify media allow_subdirs=False still rejects nested slashes
    with pytest.raises(HTTPException) as exc_info:
        resolve_safe_media_path("css/studio_dock.css", [PROJECT_ROOT / "static"])
    assert exc_info.value.status_code == 403


def test_frontend_xss_hygiene_models_and_dock_contracts():
    html_text = (PROJECT_ROOT / "index.html").read_text(encoding="utf-8")
    js_text = (PROJECT_ROOT / "static" / "js" / "studio_telemetry_dock.js").read_text(encoding="utf-8")
    css_text = (PROJECT_ROOT / "static" / "css" / "studio_dock.css").read_text(encoding="utf-8")

    # Modular dock assets wired
    assert "/static/css/studio_dock.css" in html_text
    assert "/static/js/studio_telemetry_dock.js" in html_text

    # Dynamic health & canvas persistence hooks present
    for required_id in ("sku-llm-model", "sku-image-model", "sku-video-model", "sku-audio-model"):
        assert f'id="{required_id}"' in html_text
    assert "function sanitizeSafeHtml(" in html_text
    assert "function sanitizeUrl(" in html_text
    assert "window.getAmsCanvasState" in html_text
    assert "window.restoreAmsCanvasState" in html_text

    # Zero fake 88% progress intervals and zero retired model labels
    assert not re.search(r"Math\.min\([^)]*,\s*88\s*\)", html_text)
    for retired_tok in ("Gemini 3.6", "imagen-3.0", "veo-3.1-lite", "Chirp 3 HD"):
        assert retired_tok not in html_text, f"Stale model label still present: {retired_tok}"

    # Zero innerHTML / unsafe sinks / button style overrides in telemetry dock JS
    for unsafe_sink in (".innerHTML", ".outerHTML", "insertAdjacentHTML", "document.write", "eval("):
        assert unsafe_sink not in js_text, f"Unsafe DOM sink in studio_telemetry_dock.js: {unsafe_sink}"
    assert "setAttribute('style'" not in js_text and 'setAttribute("style"' not in js_text

    # Zero CSS gradients or purple/pink colors in dock CSS rules
    css_rules = re.sub(r"/\*.*?\*/", "", css_text, flags=re.S).lower()
    for banned_css in ("linear-gradient", "radial-gradient", "conic-gradient", "purple", "#a855f7", "#ec4899"):
        assert banned_css not in css_rules, f"Banned CSS token {banned_css} in studio_dock.css"


def test_root_directory_hygiene_preserves_referenced_assets():
    for keep in (
        "index.html",
        "server.py",
        "pyproject.toml",
        "Dockerfile",
        "media/slide.png",
        "media/brand-logo.png",
        "media/voiceover_en-US_Aoede.mp3",
        "media/voiceover_fr-FR_Aoede.mp3",
    ):
        assert (PROJECT_ROOT / keep).is_file(), f"Missing preserved repo asset: {keep}"

    stale_bulk_orphans = (
        list(PROJECT_ROOT.glob("asset_inpaint_*.png"))
        + list(PROJECT_ROOT.glob("stitch_clip_*.mp4"))
        + list(PROJECT_ROOT.glob("stitch_img_clip_*.mp4"))
    )
    assert stale_bulk_orphans == [], f"Unexpected orphaned root artifacts remain: {len(stale_bulk_orphans)}"
    # Allow a handful of ephemeral test-generated custom assets if tests ran out of order, never 250+ bulk archive files
    assert len(list(PROJECT_ROOT.glob("asset_custom_*.png"))) < 20
    assert len(list(PROJECT_ROOT.glob("video_segment_*.mp4"))) < 10
