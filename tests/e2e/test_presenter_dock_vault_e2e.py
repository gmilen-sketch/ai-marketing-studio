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
Role: Upgraded Studio Capabilities End-to-End (E2E) Browser & API Test Suite (Suite F).
Purpose: Validates all upgraded AI Marketing Studio capabilities end-to-end against a live local
  FastAPI + Playwright Chromium (1920x1080) instance with isolated temporary presenter/run storage:
  (F1) Live Model Health catalog (/api/studio/health), Bottom Telemetry Dock (#ams-bottom-dock)
       collision-free geometry, compute profile switching, Save Run persistence, SSE /api/studio/stream/logs
       and cursor /api/studio/node_logs telemetry;
  (F2) Embedding 2 Semantic Brand Vault API + Drawer UI search, Pre-Spend VLM Visual Judge
       (/api/studio/media/judge_variations), and strict HTTP 403 path-traversal guards;
  (F3) Team Presenter Studio full browser lifecycle: Topbar & Bottom Dock openers, auto-seeded
       CloudHost Spokesperson portrait verification, consent rejection guard, synthetic PNG + 3s WAV
       enrollment, 4-Scene Marketing Commercial creative pack customization + 1080p MP4 render,
       Stage 3 Canvas node delivery, screenshot verification, and zero-error hygiene.
How It Is Used: Run via `uv run pytest -v tests/e2e/test_presenter_dock_vault_e2e.py` against live local server.
"""

from __future__ import annotations

import http.client
import math
import os
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import time
import urllib.parse
import wave
from pathlib import Path
from typing import Any

import pytest
import requests
from PIL import Image, ImageDraw
from playwright.sync_api import sync_playwright

PROJECT_DIR = Path(__file__).resolve().parents[2]
MEDIA_DIR = PROJECT_DIR / "media"
SCREENSHOT_DIR = Path(
    os.environ.get("AMS_E2E_SCREENSHOT_DIR", "/tmp/brand_full_e2e_audit/screenshots")
)


def _find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _make_synthetic_portrait_png(target: Path) -> Path:
    img = Image.new("RGB", (1280, 720), color=(14, 38, 30))
    draw = ImageDraw.Draw(img)
    # Studio dark-emerald backdrop + crisp centered stylized speaker silhouette
    draw.rectangle([0, 0, 1280, 720], fill=(11, 35, 28))
    draw.ellipse([480, 110, 800, 430], fill=(226, 190, 165), outline=(148, 200, 76), width=4)
    draw.rounded_rectangle([390, 430, 890, 720], radius=48, fill=(28, 96, 74), outline=(148, 200, 76), width=3)
    draw.ellipse([580, 220, 610, 250], fill=(24, 32, 38))
    draw.ellipse([670, 220, 700, 250], fill=(24, 32, 38))
    draw.arc([595, 290, 685, 345], start=15, end=165, fill=(110, 50, 45), width=5)
    img.save(target, format="PNG")
    return target


def _make_synthetic_voice_wav(target: Path, duration_sec: float = 3.2, sample_rate: int = 24000) -> Path:
    n_samples = int(duration_sec * sample_rate)
    frames = bytearray()
    for i in range(n_samples):
        t = i / sample_rate
        # Modulated speech-like dual-formant tone with clean envelope
        env = 0.55 * (0.6 + 0.4 * math.sin(2.0 * math.pi * 2.8 * t))
        val = env * (
            0.65 * math.sin(2.0 * math.pi * 210.0 * t)
            + 0.35 * math.sin(2.0 * math.pi * 430.0 * t)
        )
        pcm = max(-32767, min(32767, int(val * 16000)))
        frames.extend(struct.pack("<h", pcm))
    with wave.open(str(target), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(bytes(frames))
    return target


@pytest.fixture(scope="module")
def live_studio_server():
    """Boots isolated local FastAPI Studio server on a free port with temp presenter/run dirs."""
    port = _find_free_port()
    base_url = f"http://127.0.0.1:{port}"
    tmp_root = Path(tempfile.mkdtemp(prefix="ams_suite_f_"))
    presenters_dir = tmp_root / "presenters"
    runs_dir = tmp_root / "runs"
    presenters_dir.mkdir(parents=True, exist_ok=True)
    runs_dir.mkdir(parents=True, exist_ok=True)
    SCREENSHOT_DIR.mkdir(parents=True, exist_ok=True)

    # Track pre-existing files in media/ so any generated presenter test media is cleaned up
    pre_existing_media = {p.name for p in MEDIA_DIR.iterdir()} if MEDIA_DIR.is_dir() else set()

    env = os.environ.copy()
    env["AMS_PRESENTERS_DIR"] = str(presenters_dir)
    env["AMS_RUNS_DIR"] = str(runs_dir)
    env["CLOUDSDK_CONTEXT_AWARE_USE_ECP_HTTP_PROXY"] = "false"
    env["CLOUDSDK_CONTEXT_AWARE_USE_CLIENT_CERTIFICATE"] = "false"
    env.setdefault("GOOGLE_CLOUD_PROJECT", os.environ.get("GOOGLE_CLOUD_PROJECT", "your-gcp-project-id"))
    env.setdefault("GOOGLE_CLOUD_LOCATION", "global")
    env.setdefault("GOOGLE_GENAI_USE_VERTEXAI", "true")

    log_path = SCREENSHOT_DIR.parent / "uvicorn_suite_f.log"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    log_file = open(log_path, "w", encoding="utf-8")
    proc = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "app.fast_api_app:app",
            "--host",
            "127.0.0.1",
            "--port",
            str(port),
        ],
        cwd=str(PROJECT_DIR),
        env=env,
        stdout=log_file,
        stderr=subprocess.STDOUT,
    )

    ready = False
    deadline = time.monotonic() + 120.0
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            break
        try:
            r = requests.get(f"{base_url}/api/studio/health", timeout=2.5)
            if r.status_code == 200:
                ready = True
                break
        except Exception:
            pass
        time.sleep(1.0)

    if not ready:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()
        log_file.close()
        tail = log_path.read_text(encoding="utf-8", errors="replace")[-3000:]
        shutil.rmtree(tmp_root, ignore_errors=True)
        pytest.fail(f"Local Studio server failed to start on {base_url}:\n{tail}")

    yield {
        "base_url": base_url,
        "port": port,
        "tmp_root": tmp_root,
        "presenters_dir": presenters_dir,
        "runs_dir": runs_dir,
        "log_path": log_path,
    }

    proc.terminate()
    try:
        proc.wait(timeout=10)
    except subprocess.TimeoutExpired:
        proc.kill()
    log_file.close()

    # Clean up temporary generated presenter media in media/ created during Suite F
    if MEDIA_DIR.is_dir():
        for item in MEDIA_DIR.iterdir():
            if item.name not in pre_existing_media and (
                item.name.startswith("presenter_") or item.name.startswith("e2e_test_")
            ):
                try:
                    item.unlink()
                except Exception:
                    pass

    shutil.rmtree(tmp_root, ignore_errors=True)


def _open_studio_stage3(page, base_url: str) -> None:
    page.goto(base_url, wait_until="domcontentloaded", timeout=30000)
    page.wait_for_selector("#ams-bottom-dock", state="visible", timeout=15000)
    page.evaluate(
        """() => {
            const overlay = document.getElementById('login-modal-overlay');
            if (overlay) overlay.style.display = 'none';
            if (typeof switchStageView === 'function') switchStageView(3, true);
        }"""
    )
    page.wait_for_timeout(350)


def _rects_overlap(a: dict[str, float] | None, b: dict[str, float] | None) -> bool:
    if not a or not b:
        return False
    return not (
        a["x"] + a["width"] <= b["x"] + 2
        or b["x"] + b["width"] <= a["x"] + 2
        or a["y"] + a["height"] <= b["y"] + 2
        or b["y"] + b["height"] <= a["y"] + 2
    )


def test_journey_f1_live_model_health_and_bottom_telemetry_dock(live_studio_server):
    """F1: Validates /api/studio/health active GA models, #ams-bottom-dock geometry/profile/runs, and SSE/cursor telemetry."""
    base_url = live_studio_server["base_url"]

    # 1. API Health catalog assertions
    r_health = requests.get(f"{base_url}/api/studio/health", timeout=10)
    assert r_health.status_code == 200
    health = r_health.json()
    assert health.get("status") == "ok"
    assert health.get("location") == "global"
    models = health.get("models") or {}
    expected_models = {
        "agent": "gemini-4-hydrogen",
        "strategy_critic": "gemini-4-neon",
        "image": "gemini-nano-banana-3",
        "video": "gemini-omni-1.2-flash",
        "tts": "gemini-3.8-flash-tts",
        "music": "lyria-3-clip-preview",
        "embedding": "gemini-embedding-2",
    }
    for key, expected_val in expected_models.items():
        assert models.get(key) == expected_val, f"Model mismatch for {key}: got {models.get(key)}"

    # 2. Verify live SSE endpoint (/api/studio/stream/logs) returns text/event-stream snapshot
    with requests.get(f"{base_url}/api/studio/stream/logs", stream=True, timeout=10) as sse_resp:
        assert sse_resp.status_code == 200
        assert "text/event-stream" in sse_resp.headers.get("content-type", "")
        sse_lines: list[str] = []
        for raw_line in sse_resp.iter_lines(decode_unicode=True):
            if raw_line:
                sse_lines.append(raw_line)
            if len(sse_lines) >= 2:
                break
        assert any("snapshot" in ln or "data:" in ln for ln in sse_lines), f"Unexpected SSE lines: {sse_lines}"

    console_errors: list[str] = []
    page_errors: list[str] = []
    http_errors: list[str] = []

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=["--no-sandbox", "--disable-setuid-sandbox"])
        context = browser.new_context(viewport={"width": 1920, "height": 1080})
        page = context.new_page()
        page.on("console", lambda m: console_errors.append(m.text) if m.type == "error" else None)
        page.on("pageerror", lambda err: page_errors.append(str(err)))
        page.on(
            "response",
            lambda resp: http_errors.append(f"{resp.status} {resp.url}")
            if resp.status >= 400 and base_url in resp.url
            else None,
        )

        _open_studio_stage3(page, base_url)

        # 3. Verify bottom dock visibility and non-overlap with Copilot sidebar & Inspector
        dock = page.locator("#ams-bottom-dock")
        assert dock.is_visible()
        dock_box = dock.bounding_box()
        assert dock_box is not None and dock_box["width"] > 200 and dock_box["height"] > 24

        # Open Copilot sidebar and confirm zero overlap with #ams-bottom-dock
        page.locator("#btn-toggle-sidebar").click(force=True)
        page.wait_for_timeout(300)
        copilot_panel = page.locator("#copilot-sidebar-panel")
        if copilot_panel.is_visible():
            cop_box = copilot_panel.bounding_box()
            dock_box_with_copilot = dock.bounding_box()
            assert not _rects_overlap(dock_box_with_copilot, cop_box), (
                f"Bottom dock {dock_box_with_copilot} overlaps Copilot {cop_box}"
            )
        page.locator("#btn-toggle-sidebar").click(force=True)
        page.wait_for_timeout(200)

        # Check Inspector non-overlap if opened
        insp_panel = page.locator("#studio-creative-inspector")
        if insp_panel.is_visible():
            assert not _rects_overlap(dock.bounding_box(), insp_panel.bounding_box())

        # 4. Switch compute profile: Live_Demo_Fast -> Balanced_Production
        prof_select = page.locator("#ams-compute-profile")
        prof_select.select_option("Live_Demo_Fast")
        page.wait_for_timeout(150)
        assert page.evaluate("() => window.AMS_COMPUTE_PROFILE") == "Live_Demo_Fast"
        prof_select.select_option("Balanced_Production")
        page.wait_for_timeout(150)
        assert page.evaluate("() => window.AMS_COMPUTE_PROFILE") == "Balanced_Production"

        # 5. Click Save Run and confirm persistence in GET /api/studio/runs
        page.locator("#ams-save-run-btn").click()
        page.wait_for_timeout(600)
        r_runs = requests.get(f"{base_url}/api/studio/runs", timeout=10)
        assert r_runs.status_code == 200
        runs_data = r_runs.json()
        assert runs_data.get("status") == "success"
        assert len(runs_data.get("runs") or []) >= 1
        saved_run_id = runs_data["active_run_id"]
        assert saved_run_id

        # 6. Verify cursor telemetry /api/studio/node_logs recorded the save event
        r_logs = requests.get(f"{base_url}/api/studio/node_logs?since_seq=0", timeout=10)
        assert r_logs.status_code == 200
        logs_data = r_logs.json()
        assert int(logs_data.get("seq", 0)) >= 1
        assert "run_store" in (logs_data.get("nodes") or {})

        # 7. Open Logs & Vault drawer, verify Compute Logs + Models & Runs + Brand Vault UI
        page.locator("#ams-dock-toggle-btn").click()
        drawer = page.locator("#ams-dock-drawer")
        drawer.wait_for(state="visible", timeout=5000)
        logs_text = page.locator("#ams-telemetry-logs-list").inner_text()
        assert "run_store" in logs_text or "Saved campaign run" in logs_text

        # Switch to Brand Vault tab and run live semantic query in UI
        page.locator("#ams-dock-drawer .ams-tab-btn", has_text="Brand Vault").click()
        page.locator("#ams-vault-search-input").fill("fast cloud hosting security bento")
        page.locator("#ams-vault-search-btn").click()
        page.locator("#ams-vault-results .ams-vault-row").first.wait_for(state="visible", timeout=20000)
        vault_rows = page.locator("#ams-vault-results .ams-vault-row")
        assert vault_rows.count() >= 1
        first_row_text = vault_rows.first.inner_text()
        assert "%" in first_row_text, f"Expected similarity score percentage in vault row, got: {first_row_text}"

        page.screenshot(path=str(SCREENSHOT_DIR / "f1_dock_and_vault_drawer.png"), full_page=False)

        # Verify broken image count is 0
        broken_imgs = page.evaluate(
            """() => Array.from(document.querySelectorAll('img')).filter(img => {
                const st = window.getComputedStyle(img);
                return st.display !== 'none' && st.visibility !== 'hidden' && img.complete && img.naturalWidth === 0;
            }).map(img => img.src)"""
        )
        assert len(broken_imgs) == 0, f"Broken images detected: {broken_imgs}"
        browser.close()

    assert len(console_errors) == 0, f"Console errors: {console_errors}"
    assert len(page_errors) == 0, f"Page errors: {page_errors}"
    assert len(http_errors) == 0, f"HTTP errors: {http_errors}"


def test_journey_f2_semantic_vault_vlm_judge_and_path_traversal_guards(live_studio_server):
    """F2: Validates Embedding 2 semantic search API, Pre-Spend VLM visual judge, and strict 403 traversal guards."""
    base_url = live_studio_server["base_url"]
    port = live_studio_server["port"]

    # 1. Semantic Brand Vault Search API
    r_vault = requests.post(
        f"{base_url}/api/studio/vault/semantic_search",
        json={
            "query": "fast cloud hosting security bento",
            "top_k": 5,
            "similarity_threshold": 0.10,
        },
        timeout=30,
    )
    assert r_vault.status_code == 200, f"Semantic search failed: {r_vault.text}"
    v_data = r_vault.json()
    assert v_data.get("status") == "success"
    hits = v_data.get("hits") or []
    assert len(hits) >= 1, f"Expected ranked semantic vault hits, got: {v_data}"
    assert all("similarity_score" in h and isinstance(h["similarity_score"], (int, float)) for h in hits)
    scores = [h["similarity_score"] for h in hits]
    assert scores == sorted(scores, reverse=True), f"Hits not sorted descending: {scores}"

    # 2. Pre-Spend VLM Visual Judge API on real workspace images
    r_judge = requests.post(
        f"{base_url}/api/studio/media/judge_variations",
        json={
            "prompt": "CloudHost 2026 Dark-Emerald Google Cloud Security & Speed Bento Ad",
            "image_paths": [
                "assets/brand_tech_2026_cloud_bento.png",
                "assets/brand_tech_2026_security_speed.png",
            ],
            "judge_threshold": 75,
        },
        timeout=90,
    )
    assert r_judge.status_code == 200, f"VLM Judge failed: {r_judge.text}"
    j_data = r_judge.json()
    assert j_data.get("status") == "success"
    assert j_data.get("model_used") == "gemini-4-neon"
    assert j_data.get("judge_mode") in {"vlm_critic", "deterministic_offline_fallback"}
    j_results = j_data.get("results") or []
    assert len(j_results) == 2
    for row in j_results:
        for metric in ("brand_fidelity", "typography_safe_zone", "visual_hierarchy", "cta_clarity", "overall_score"):
            assert isinstance(row.get(metric), int) and 0 <= row[metric] <= 100
        assert row.get("verdict") in {"PASS", "RETRY"}

    # 3. Strict Path-Traversal Rejection (raw un-normalized paths via http.client)
    # Note: Starlette blocks raw decoded '/' inside single-segment `{presenter_id}` with 404 before routing;
    # single-segment traversal tokens (`.hidden`, `..%252Fetc`), POST body traversal, and `{filename:path}` return 403.
    conn_seg = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    conn_seg.request("GET", "/api/studio/presenters/..%2F..%2Fetc%2Fpasswd/portrait")
    resp_seg = conn_seg.getresponse()
    resp_seg.read(256)
    conn_seg.close()
    assert resp_seg.status in (403, 404), f"Expected 403/404 for encoded slash traversal, got {resp_seg.status}"

    strict_403_paths = [
        "/api/studio/presenters/.hidden/portrait",
        "/api/studio/presenters/..%252F..%252Fetc%252Fpasswd/portrait",
        "/api/studio/media/..%2Fserver.py",
    ]
    for raw_path in strict_403_paths:
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
        conn.request("GET", raw_path)
        resp = conn.getresponse()
        body_preview = resp.read(256)
        conn.close()
        assert resp.status == 403, f"Expected 403 for traversal path {raw_path}, got {resp.status}: {body_preview!r}"

    r_gen_trav = requests.post(
        f"{base_url}/api/studio/presenters/generate",
        json={"presenter_id": "../../etc/passwd", "script": "Traversal test", "consent_confirmed": True},
        timeout=10,
    )
    assert r_gen_trav.status_code == 403, f"Expected 403 for presenter_id traversal, got {r_gen_trav.status_code}"


def test_journey_f3_team_presenter_studio_full_browser_lifecycle(live_studio_server):
    """F3: Full Team Presenter Studio browser lifecycle: seed portrait, consent guard, enroll, 4-scene ad render, Stage 3 canvas."""
    base_url = live_studio_server["base_url"]
    tmp_root = live_studio_server["tmp_root"]

    portrait_png = _make_synthetic_portrait_png(tmp_root / "e2e_test_presenter_portrait.png")
    voice_wav = _make_synthetic_voice_wav(tmp_root / "e2e_test_presenter_voice.wav", duration_sec=3.2)

    # API-level consent guard check (expect strict HTTP 400 when consent_confirmed=false)
    with open(portrait_png, "rb") as pf, open(voice_wav, "rb") as vf:
        r_no_consent = requests.post(
            f"{base_url}/api/studio/presenters/enroll",
            data={
                "name": "e2e_test_no_consent",
                "role": "QA Guard Test",
                "consent_confirmed": "false",
            },
            files={
                "portrait_file": ("portrait.png", pf, "image/png"),
                "voice_file": ("voice.wav", vf, "audio/wav"),
            },
            timeout=15,
        )
    assert r_no_consent.status_code == 400, f"Expected 400 without consent, got {r_no_consent.status_code}"

    console_errors: list[str] = []
    page_errors: list[str] = []
    http_errors: list[str] = []

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=["--no-sandbox", "--disable-setuid-sandbox"])
        context = browser.new_context(viewport={"width": 1920, "height": 1080})
        page = context.new_page()
        page.on("console", lambda m: console_errors.append(m.text) if m.type == "error" else None)
        page.on("pageerror", lambda err: page_errors.append(str(err)))
        page.on(
            "response",
            lambda resp: http_errors.append(f"{resp.status} {resp.url}")
            if resp.status >= 400 and base_url in resp.url
            else None,
        )

        _open_studio_stage3(page, base_url)

        # 1. Open Presenter Studio from Topbar #btn-open-presenter-studio
        page.locator("#btn-open-presenter-studio").click()
        modal = page.locator("#presenter-studio-modal")
        modal.wait_for(state="visible", timeout=10000)

        # Verify auto-seeded CloudHost Spokesperson card renders with crisp portrait
        brand_card = page.locator("#ps-presenter-gallery .ps-presenter-card", has_text="CloudHost Spokesperson")
        brand_card.wait_for(state="visible", timeout=10000)
        page.wait_for_function(
            """() => {
                const img = document.querySelector('#ps-presenter-gallery img.ps-presenter-thumb');
                return Boolean(img && img.complete && img.naturalWidth > 0);
            }""",
            timeout=10000,
        )
        assert page.locator("#ps-layout-select").input_value() == "marketing_commercial"

        # 2. Switch to Tab 1 (Record / Enroll Team Member) & verify consent guard in UI
        page.locator("#ps-tab-enroll-btn").click()
        page.locator("#ps-panel-enroll").wait_for(state="visible", timeout=5000)
        page.locator("#ps-enroll-name").fill("Elena Dimitrova E2E")
        page.locator("#ps-enroll-role").fill("VP Cloud Marketing")
        # Leave consent unchecked and click Save -> must reject cleanly
        page.locator("#ps-save-profile-btn").click()
        enroll_status = page.locator("#ps-enroll-status")
        assert "is-error" in (enroll_status.get_attribute("class") or "")
        assert "consent" in enroll_status.inner_text().lower()

        # Upload real synthetic portrait PNG + 3.2s WAV, check consent, and enroll
        page.locator("#ps-upload-portrait").set_input_files(str(portrait_png))
        page.locator("#ps-upload-voice").set_input_files(str(voice_wav))
        page.locator("#ps-enroll-consent").check()
        page.locator("#ps-save-profile-btn").click()

        # Should enroll, reload gallery, and switch automatically to Tab 2
        page.locator("#ps-panel-generate").wait_for(state="visible", timeout=20000)
        new_card = page.locator("#ps-presenter-gallery .ps-presenter-card", has_text="Elena Dimitrova E2E")
        new_card.wait_for(state="visible", timeout=15000)
        page.wait_for_function(
            """() => {
                const imgs = Array.from(document.querySelectorAll('#ps-presenter-gallery img.ps-presenter-thumb'));
                return imgs.length >= 2 && imgs.every(img => img.complete && img.naturalWidth > 0);
            }""",
            timeout=10000,
        )

        # 3. Customize 4-Scene Marketing Commercial Creative Pack & generate deterministic 1080p MP4
        page.locator("#ps-use-active-script-btn").click()
        assert len(page.locator("#ps-script-input").input_value().strip()) >= 20

        page.locator("#ps-layout-select").select_option("marketing_commercial")
        page.locator("#ps-headline-input").fill("CloudHost Cloud C4D 2026")
        page.locator("#ps-offer-input").fill("99.99% UPTIME · 190MS TTFB")
        page.locator("#ps-cta-input").fill("Launch Faster Now")
        page.locator("#ps-music-select").select_option("lyria_upbeat")
        page.locator("#ps-pills-input").fill("190ms TTFB Speed, AI Anti-Bot Shield, 24/7 Cloud Experts")
        page.locator("#ps-nb3-pack-select").select_option("nb3_enhanced")
        page.locator("#ps-locale-select").select_option("en")
        page.locator("#ps-studio-backdrop-toggle").check()
        page.locator("#ps-engine-select").select_option("deterministic")

        # Click Generate Talking Video and wait for real 200 MP4 render
        with page.expect_response(
            lambda r: "/api/studio/presenters/generate" in r.url,
            timeout=150000,
        ) as gen_resp_info:
            page.locator("#ps-generate-video-btn").click()
        gen_resp = gen_resp_info.value
        assert gen_resp.status == 200, (
            f"Presenter generate failed HTTP {gen_resp.status}: {gen_resp.text()} | "
            f"UI status: {page.locator('#ps-generate-status').inner_text()}"
        )
        out_video = page.locator("#ps-output-video")
        out_video.wait_for(state="visible", timeout=30000)
        page.wait_for_function(
            """() => {
                const v = document.getElementById('ps-output-video');
                return Boolean(v && !v.classList.contains('ps-hidden') && v.readyState >= 1 && v.duration > 3.0);
            }""",
            timeout=30000,
        )
        vid_meta = page.evaluate(
            """() => {
                const v = document.getElementById('ps-output-video');
                return {
                    src: v ? v.src : '',
                    readyState: v ? v.readyState : 0,
                    duration: v ? v.duration : 0,
                    videoWidth: v ? v.videoWidth : 0,
                    videoHeight: v ? v.videoHeight : 0,
                };
            }"""
        )
        assert vid_meta["readyState"] >= 1
        assert vid_meta["duration"] > 3.0, f"Expected duration > 3s, got {vid_meta}"
        assert vid_meta["videoWidth"] == 1920 and vid_meta["videoHeight"] == 1080, f"Expected 1920x1080, got {vid_meta}"

        meta_badges = page.locator("#ps-output-meta .ps-meta-tag")
        assert meta_badges.count() >= 5
        badges_text = page.locator("#ps-output-meta").inner_text()
        assert "1920x1080" in badges_text and "4-Scene Ad" in badges_text and "NB3 Enhanced" in badges_text

        page.screenshot(path=str(SCREENSHOT_DIR / "f3_presenter_generated_preview.png"), full_page=False)

        # 4. Deliver rendered video to Stage 3 Canvas workbench
        before_canvas_videos = page.locator(".canvas-node video").count()
        page.locator("#ps-add-to-canvas-btn").click()
        modal.wait_for(state="hidden", timeout=10000)
        page.wait_for_function(
            f"() => document.querySelectorAll('.canvas-node video').length > {before_canvas_videos}",
            timeout=10000,
        )
        page.screenshot(path=str(SCREENSHOT_DIR / "f3_presenter_added_to_stage3_canvas.png"), full_page=False)

        # 5. Open Presenter Studio via Bottom Dock #ams-open-presenter-btn shortcut
        page.locator("#ams-dock-toggle-btn").click()
        page.locator("#ams-dock-drawer").wait_for(state="visible", timeout=5000)
        page.locator("#ams-open-presenter-btn").click()
        modal.wait_for(state="visible", timeout=10000)
        page.locator("#ps-modal-close-btn").click()
        modal.wait_for(state="hidden", timeout=5000)

        # Check zero broken visible images across the entire workbench
        broken_imgs = page.evaluate(
            """() => Array.from(document.querySelectorAll('img')).filter(img => {
                const st = window.getComputedStyle(img);
                return st.display !== 'none' && st.visibility !== 'hidden' && img.complete && img.naturalWidth === 0;
            }).map(img => img.src)"""
        )
        assert len(broken_imgs) == 0, f"Broken images detected: {broken_imgs}"
        browser.close()

    assert len(console_errors) == 0, f"Console errors: {console_errors}"
    assert len(page_errors) == 0, f"Page errors: {page_errors}"
    assert len(http_errors) == 0, f"HTTP errors: {http_errors}"
