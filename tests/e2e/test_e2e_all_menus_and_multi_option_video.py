#!/usr/bin/env python3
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
Role: End-to-End Playwright Browser Menu-by-Menu Click Runner & Multi-Option Video Producer.

Purpose:
  Boots (or connects to) the FastAPI AI Marketing Studio server (`app.fast_api_app:app`),
  launches headless Chromium via Playwright at `1920x1080`, and clicks through all 18 Studio
  menus, modals, sidebars, context menus, and lifecycle stages in strict visual order (first
  menu `#project-select` through last menu `#btn-cascade-full-funnel`) using real browser UI
  events (`.click()`, `.select_option()`, `.fill()`, right-click context menu, dialogs, and
  downloads). Inside Stage 3 (`3. Production`), creates one brand-new Full HD `1920x1080 @ 30 FPS`
  H.264/AAC campaign video (`media/brand_multi_option_e2e_agency_blitz_1080p.mp4`) by combining
  multiple non-default options together: custom Topbar `+ New` project, Gen-Z Creator
  hyperpersonalization card, EMEA Agencies cohort, SiteBuilder AI & Accelerated PHP Agency offering,
  Hybrid asset sourcing mode, Creative Inspector custom Beat 1 hook + Competitive trigger +
  `"LAUNCH AGENCY CLOUD"` CTA (`v2` fork), Image Inspector `2X Upscale` + `Inpaint`, 3-source
  per-beat keyframe & segment swaps (Brand Lead Brand Video 1 + Brand Lead Brand Video 2 Original + 3 newly
  rendered 2026 `MotionSDK` vector beats), transition-locked `1.0x` Gemini Aoede + Lyria 3
  voiceover WAV + `.timings.json`, elastic-`setpts` Master Video Combiner + `.srt`, and Google
  Ads PMax live deployment. Audits HTTP status codes, browser console/page errors, DOM geometry
  (`scrollableTextareaCount`, `clippedInputCount`, `brokenImageCount`), and output media health.

How It Is Used:
  PYTHONUNBUFFERED=1 .venv/bin/python -u tests/e2e/test_e2e_all_menus_and_multi_option_video.py \
      --out-dir /tmp/brand_e2e_all_menus
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path
from typing import Any

from playwright.sync_api import Dialog, Page, Response, sync_playwright


REPO_ROOT = Path(__file__).resolve().parents[2]
MEDIA_DIR = REPO_ROOT / "media"


def log_step(msg: str) -> None:
    print(f"[e2e-all-menus {time.strftime('%H:%M:%S')}] {msg}", file=sys.stderr, flush=True)


def wait_for_server(base_url: str, timeout_sec: float = 35.0) -> None:
    deadline = time.time() + timeout_sec
    last_err = ""
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(f"{base_url}/api/studio/antigravity/status", timeout=3.0) as resp:
                if resp.status == 200:
                    return
        except Exception as exc:  # noqa: BLE001
            last_err = str(exc)
        time.sleep(0.4)
    raise RuntimeError(f"Studio server at {base_url} did not start within {timeout_sec}s: {last_err}")


def collect_dom_geometry(page: Page) -> dict[str, Any]:
    return page.evaluate(
        """() => {
            const visible = (el) => {
                if (!el) return false;
                const st = window.getComputedStyle(el);
                if (st.display === 'none' || st.visibility === 'hidden' || parseFloat(st.opacity || '1') === 0) return false;
                const r = el.getBoundingClientRect();
                return r.width > 2 && r.height > 2;
            };
            const scrollableTextareas = [];
            document.querySelectorAll('textarea').forEach((ta) => {
                if (!visible(ta)) return;
                const st = window.getComputedStyle(ta);
                if (st.overflowY === 'auto' || st.overflowY === 'scroll') {
                    if (ta.scrollHeight > ta.clientHeight + 4) {
                        scrollableTextareas.push(ta.id || ta.placeholder || 'textarea');
                    }
                }
            });
            const clippedInputs = [];
            document.querySelectorAll('input[type="text"], input[type="email"]').forEach((inp) => {
                if (!visible(inp) || inp === document.activeElement) return;
                if (inp.id && (inp.id.startsWith('omni-prompt-') || inp.id.includes('prompt-') || inp.id.includes('goal-'))) return;
                if (inp.value && inp.scrollWidth > inp.clientWidth + 28 && inp.clientWidth < 120) {
                    clippedInputs.push(inp.id || inp.value.slice(0, 24));
                }
            });
            const brokenImages = [];
            document.querySelectorAll('img').forEach((im) => {
                if (!visible(im)) return;
                if (im.complete && im.naturalWidth === 0) {
                    const src = im.getAttribute('src') || '';
                    if (!src.startsWith('https://api.dicebear.com')) {
                        brokenImages.push(src);
                    }
                }
            });
            return {
                scrollableTextareaCount: scrollableTextareas.length,
                scrollableTextareas,
                clippedInputCount: clippedInputs.length,
                clippedInputs,
                brokenImageCount: brokenImages.length,
                brokenImages
            };
        }"""
    )


def run_all_menus_e2e(base_url: str, out_dir: Path) -> dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)
    shots_dir = out_dir / "screenshots"
    dl_dir = out_dir / "downloads"
    shots_dir.mkdir(parents=True, exist_ok=True)
    dl_dir.mkdir(parents=True, exist_ok=True)

    media_before = {p.name for p in MEDIA_DIR.iterdir() if p.is_file()}

    http_errors: list[dict[str, Any]] = []
    api_calls: list[dict[str, Any]] = []
    console_errors: list[str] = []
    page_errors: list[str] = []
    dialogs_handled: list[dict[str, str]] = []
    downloads_saved: list[str] = []
    menu_results: list[dict[str, Any]] = []

    project_prompts = [
        "CloudHost Multi Option E2E Agency Blitz",
        "EMEA Digital Agencies ($1,450 LTV)",
        "SiteBuilder AI & Accelerated PHP Agency Suite",
    ]
    prompt_cursor = {"idx": 0}

    def record_menu(menu_num: int, name: str, shot_slug: str, page: Page, details: str) -> None:
        page.wait_for_timeout(250)
        geom = collect_dom_geometry(page)
        shot_path = shots_dir / f"{shot_slug}.png"
        page.screenshot(path=str(shot_path), full_page=False)
        entry = {
            "menu_num": menu_num,
            "name": name,
            "screenshot": str(shot_path),
            "details": details,
            "geometry": geom,
        }
        menu_results.append(entry)
        log_step(
            f"✅ Menu #{menu_num:02d} [{name}] -> {details} | "
            f"scrollTA={geom['scrollableTextareaCount']} brokenImg={geom['brokenImageCount']}"
        )

    def cleanup_ephemeral_media() -> list[str]:
        keep_prefixes = ("brand_multi_option_e2e_agency_blitz",)
        removed: list[str] = []
        for p_item in MEDIA_DIR.iterdir():
            if p_item.is_file() and p_item.name not in media_before:
                if not p_item.name.startswith(keep_prefixes):
                    p_item.unlink(missing_ok=True)
                    removed.append(p_item.name)
        return removed

    try:
      with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=["--autoplay-policy=no-user-gesture-required"])
        context = browser.new_context(
            viewport={"width": 1920, "height": 1080},
            accept_downloads=True,
        )
        context.grant_permissions(["clipboard-read", "clipboard-write"], origin=base_url)
        page = context.new_page()

        def on_dialog(dialog: Dialog) -> None:
            dtype = dialog.type
            msg = dialog.message
            if dtype == "prompt":
                idx = prompt_cursor["idx"]
                val = project_prompts[idx] if idx < len(project_prompts) else "Custom Value"
                prompt_cursor["idx"] += 1
                dialogs_handled.append({"type": dtype, "message": msg, "accepted_with": val})
                dialog.accept(val)
            else:
                dialogs_handled.append({"type": dtype, "message": msg, "accepted_with": "OK"})
                dialog.accept()

        def on_response(resp: Response) -> None:
            url = resp.url
            if "/api/" in url or "/media/" in url:
                rec = {"method": resp.request.method, "url": url, "status": resp.status}
                if "/api/" in url:
                    api_calls.append(rec)
                if resp.status >= 400:
                    http_errors.append(rec)
                    log_step(f"⚠️ HTTP {resp.status}: {resp.request.method} {url}")

        page.on("dialog", on_dialog)
        page.on("response", on_response)
        page.on("console", lambda m: console_errors.append(m.text) if m.type == "error" and "dicebear" not in m.text else None)
        page.on("pageerror", lambda exc: page_errors.append(str(exc)))

        log_step(f"Opening AI Marketing Studio at {base_url} ...")
        page.goto(base_url, wait_until="domcontentloaded", timeout=45000)
        page.locator("#project-select").wait_for(state="visible", timeout=15000)
        page.locator("#node-launcher_node").wait_for(state="visible", timeout=15000)
        page.wait_for_timeout(800)

        # ------------------------------------------------------------------
        # MENU 1: Topbar Project Switcher (`#project-select`)
        # ------------------------------------------------------------------
        log_step("Menu #01: Clicking Topbar Project Switcher (#project-select -> proj_cloud_247)...")
        with page.expect_response(lambda r: "/api/studio/projects/proj_cloud_247" in r.url and r.status == 200, timeout=15000):
            page.locator("#project-select").select_option("proj_cloud_247")
        assert page.locator("#project-select").input_value() == "proj_cloud_247"
        record_menu(1, "Topbar Project Switcher", "01_menu01_project_switcher", page, "Switched workspace to proj_cloud_247")

        # ------------------------------------------------------------------
        # MENU 2: Topbar `+ New` Project Creator (`openNewProjectModal`)
        # ------------------------------------------------------------------
        log_step("Menu #02: Clicking Topbar '+ New' Project button with custom E2E campaign metadata...")
        with page.expect_response(lambda r: "/api/studio/projects/create" in r.url and r.status == 200, timeout=15000):
            page.locator("header.studio-topbar button:has-text('+ New')").click()
        page.wait_for_timeout(500)
        active_proj_id = page.locator("#project-select").input_value()
        active_proj_label = page.locator("#project-select option:checked").inner_text()
        assert active_proj_id not in ("proj_wp_speed", "proj_cloud_247"), f"Unexpected project id: {active_proj_id}"
        assert "Multi Option E2E Agency Blitz" in active_proj_label
        record_menu(2, "Topbar + New Project", "02_menu02_new_project", page, f"Created & activated {active_proj_id} ({active_proj_label})")

        # ------------------------------------------------------------------
        # MENU 3: `📚 Assets Vault` Modal (All 6 Tabs + Search + Extract Vault)
        # ------------------------------------------------------------------
        log_step("Menu #03: Clicking '📚 Assets Vault' and exercising all 6 filter tabs, search, and vault extraction...")
        with page.expect_response(lambda r: "/api/studio/assets" in r.url and r.status == 200, timeout=20000):
            page.locator("header.studio-topbar button:has-text('Assets Vault')").click()
        page.locator("#assets-library-modal").wait_for(state="visible", timeout=10000)
        page.wait_for_timeout(600)
        badge_txt = page.locator("#library-total-count-badge").inner_text()
        for tab_id in ["#lib-tab-images", "#lib-tab-videos", "#lib-tab-brand_video_1", "#lib-tab-brand_video_2", "#lib-tab-audios", "#lib-tab-all"]:
            page.locator(tab_id).click()
            page.wait_for_timeout(180)
        page.locator("#library-search-input").fill("brand")
        page.wait_for_timeout(250)
        grid_txt = page.locator("#library-asset-grid").inner_text()
        brand_cards = page.locator("#library-asset-grid > div").count()
        assert "No Assets Found" not in grid_txt and brand_cards >= 2, (
            f"Expected >=2 'brand' assets in Vault search, got {brand_cards} ({grid_txt[:120]})"
        )
        page.locator("#library-search-input").fill("")
        page.wait_for_timeout(250)
        with page.expect_response(lambda r: "/api/studio/assets/extract_from_cloudhost_videos" in r.url and r.status == 200, timeout=120000):
            page.locator("#btn-sync-brand-vault").click()
        page.wait_for_timeout(500)
        # Wait briefly for eager visible thumbnails in viewport
        page.evaluate(
            """() => Promise.all(Array.from(document.querySelectorAll('#library-asset-grid img')).slice(0, 16).map(img =>
                img.complete ? Promise.resolve() : new Promise(res => { img.onload = res; img.onerror = res; setTimeout(res, 2500); })
            ))"""
        )
        record_menu(3, "Assets Vault (6 Tabs + Search + Sync Brand Videos)", "03_menu03_assets_vault", page, f"Badge='{badge_txt}', brand_hits={brand_cards}, synced SG V1 & V2")
        page.locator("#assets-library-modal button[title='Close']").click()
        page.locator("#assets-library-modal").wait_for(state="hidden", timeout=5000)

        # ------------------------------------------------------------------
        # MENU 4: `Audiences` Persona Modal (`#btn-open-personas`)
        # ------------------------------------------------------------------
        log_step("Menu #04: Clicking 'Audiences' (#btn-open-personas) and selecting non-default 'genz_creator' persona...")
        page.locator("#btn-open-personas").click()
        page.locator("#hyperpersonalization-modal").wait_for(state="visible", timeout=8000)
        record_menu(4, "Audience Personas Modal", "04_menu04_hyperpersonalize", page, "Opened 5-persona modal & triggering non-default Creator & Flash-Drop Seller")
        with page.expect_response(lambda r: "/api/studio/hyperpersonalize/generate" in r.url and r.status == 200, timeout=30000):
            page.locator("#hyperpersonalization-modal button:has-text('Generate Creator Campaign')").click()
        page.locator("#hyperpersonalization-modal").wait_for(state="hidden", timeout=10000)
        page.wait_for_timeout(400)

        # ------------------------------------------------------------------
        # MENU 5: `Cost & ROI ($0.18)` Unit Economics Modal (`#btn-open-roi`)
        # ------------------------------------------------------------------
        log_step("Menu #05: Clicking 'Cost & ROI ($0.18)' Unit Economics modal...")
        page.locator("#btn-open-roi").click()
        page.locator("#roi-economics-modal").wait_for(state="visible", timeout=8000)
        roi_text = page.locator("#roi-economics-modal").inner_text()
        assert "$0.184" in roi_text
        record_menu(5, "ROI Unit Economics Modal", "05_menu05_roi_economics", page, "Verified Vertex AI unit breakdown ($0.184 total)")
        page.locator("#roi-economics-modal button:has-text('✕')").first.click()
        page.locator("#roi-economics-modal").wait_for(state="hidden", timeout=5000)

        # ------------------------------------------------------------------
        # MENU 6: `🛡️ Access` Enterprise SSO & Admin Governance Modal
        # ------------------------------------------------------------------
        log_step("Menu #06: Clicking '🛡️ Access' Admin Governance modal, testing role selector & Refresh...")
        with page.expect_response(lambda r: "/api/auth/admin/users" in r.url and r.status == 200, timeout=15000):
            page.locator("#btn-open-admin-access").click()
        page.locator("#admin-access-modal").wait_for(state="visible", timeout=8000)
        page.locator("#admin-add-user-role").select_option("Senior Marketing Director")
        with page.expect_response(lambda r: "/api/auth/admin/users" in r.url and r.status == 200, timeout=15000):
            page.locator("#admin-access-modal button:has-text('Refresh')").click()
        allowed_txt = page.locator("#admin-allowlist-badges").inner_text()
        assert "@example.com" in allowed_txt
        record_menu(6, "Enterprise Access Governance Modal", "06_menu06_admin_access", page, "Selected Marketing Director role & refreshed SSO user registry")
        page.locator("#admin-access-modal button:has-text('Done')").click()
        page.locator("#admin-access-modal").wait_for(state="hidden", timeout=5000)

        # ------------------------------------------------------------------
        # MENU 7: Topbar Viewport Navigation Dock (`-`, `+`, `Fit`)
        # ------------------------------------------------------------------
        log_step("Menu #07: Clicking Topbar Zoom '-', '+', and 'Fit' viewport controls...")
        page.locator("header.studio-topbar button[title='Zoom Out']").click()
        page.wait_for_timeout(120)
        page.locator("header.studio-topbar button[title='Zoom In']").click()
        page.wait_for_timeout(120)
        page.locator("header.studio-topbar button[title='Fit Stage to Screen']").click()
        record_menu(7, "Viewport Zoom (- / + / Fit)", "07_menu07_viewport_controls", page, "Exercised Zoom Out, Zoom In, and Fit Stage to Screen")

        # ------------------------------------------------------------------
        # MENU 8: Google SSO User Profile Capsule (`#user-profile-capsule`)
        # ------------------------------------------------------------------
        log_step("Menu #08: Clicking Google SSO User Profile Capsule (#user-profile-capsule)...")
        page.locator("#user-profile-capsule").click()
        page.locator("#user-profile-modal").wait_for(state="visible", timeout=8000)
        prof_txt = page.locator("#user-profile-modal").inner_text()
        assert "campaign.deploy" in prof_txt
        record_menu(8, "Google SSO User Profile Modal", "08_menu08_user_profile", page, "Verified Admin SSO profile & active permissions")
        page.locator("#user-profile-modal button[title='Close']").click()
        page.locator("#user-profile-modal").wait_for(state="hidden", timeout=5000)

        # ------------------------------------------------------------------
        # MENU 9: Safety & Utilities Menu (`•••` -> Export 50x + Auto-Layout)
        # ------------------------------------------------------------------
        log_step("Menu #09: Clicking Topbar '•••' Utilities dropdown (Export 50x modal + Auto-Layout Graph)...")
        page.locator("header.studio-topbar button[title='Canvas Utilities & Export']").click()
        page.locator("#safety-more-dropdown").wait_for(state="visible", timeout=5000)
        page.locator("#safety-more-dropdown button:has-text('Export 50x Assets')").click()
        page.locator("#prompt-options-modal").wait_for(state="visible", timeout=5000)
        # Close prompt modal (`✕` or Cancel button inside prompt-options-modal)
        page.locator("#prompt-options-modal button").filter(has_text="Cancel").or_(
            page.locator("#prompt-options-modal button:has-text('✕')")
        ).first.click()
        page.locator("#prompt-options-modal").wait_for(state="hidden", timeout=5000)
        page.locator("header.studio-topbar button[title='Canvas Utilities & Export']").click()
        page.locator("#safety-more-dropdown").wait_for(state="visible", timeout=5000)
        record_menu(9, "Canvas Utilities Dropdown (•••)", "09_menu09_safety_dropdown", page, "Tested Export 50x modal trigger & Auto-Layout Graph menu")
        page.locator("#safety-more-dropdown button:has-text('Auto-Layout Graph')").click()
        page.wait_for_timeout(250)

        # ------------------------------------------------------------------
        # MENU 10: `💬 Assistant` Copilot Sidebar (`#btn-toggle-sidebar`)
        # ------------------------------------------------------------------
        log_step("Menu #10: Opening '💬 Assistant' Copilot sidebar and sending live strategic prompt...")
        page.locator("#btn-toggle-sidebar").click()
        page.locator("#copilot-sidebar-panel").wait_for(state="visible", timeout=8000)
        page.locator("#workbench-copilot-input").fill(
            "Give me our crispest EMEA digital agency angle combining Brand Lead Video 1, Video 2 isolation cube, and SiteBuilder AI."
        )
        with page.expect_response(lambda r: "/api/studio/copilot" in r.url and r.status == 200, timeout=45000):
            page.locator("#btn-copilot-send").click()
        page.wait_for_timeout(400)
        chat_msgs = page.locator("#copilot-chat-stream .chat-msg").count()
        assert chat_msgs >= 3, f"Expected >=3 chat bubbles after Copilot exchange, got {chat_msgs}"
        record_menu(10, "Studio Assistant Copilot Sidebar", "10_menu10_assistant_copilot", page, f"Sent live prompt & received Gemini reply ({chat_msgs} messages)")
        page.locator("#copilot-sidebar-panel button[title='Hide Sidebar']").click()
        page.locator("#copilot-sidebar-panel").wait_for(state="hidden", timeout=5000)

        # ------------------------------------------------------------------
        # MENU 11: Lifecycle Stage 1 (`1. Strategy` — Positioning + SWOT + Goals)
        # ------------------------------------------------------------------
        log_step("Menu #11: Clicking Lifecycle Stage '1. Strategy' and exercising Product Positioning, SWOT, and Campaign Goals...")
        page.locator("#stage-nav-1").click()
        page.locator(".canvas-node:has-text('Product Positioning')").wait_for(state="visible", timeout=10000)
        with page.expect_response(lambda r: "/api/studio/strategy/dunford/query_bigquery" in r.url and r.status == 200, timeout=25000):
            page.locator("button:has-text('Load Benchmarks')").click()
        page.locator("input[id^='dunford-prompt-']").first.fill(
            "Position SiteBuilder AI & Accelerated PHP on Google Cloud C4D for 50-site EMEA digital agencies"
        )
        with page.expect_response(lambda r: "/api/studio/strategy/dunford/query_bigquery" in r.url and r.status == 200, timeout=35000):
            page.locator("button:has-text('Rewrite with AI')").click()
        page.locator("input[id^='tows-prompt-']").first.fill(
            "Exploit legacy managed-WP price hikes with isolated CloudHost Cloud containers and 2s 24/7 chat"
        )
        with page.expect_response(lambda r: "/api/studio/strategy/tows" in r.url and r.status == 200, timeout=35000):
            page.locator("button:has-text('Refresh SWOT')").click()
        sell_input = page.locator(".canvas-node:has(.canvas-node-header:has-text('Campaign Goals & KPIs')) input[type='text']").first
        sell_input.fill("+34% EMEA Agency Cloud Accounts (CPA <= $21.00)")
        page.wait_for_timeout(300)
        record_menu(11, "Stage 1: Strategy (Positioning + SWOT + Goals)", "11_menu11_stage1_strategy", page, "Loaded benchmarks, AI rewrite, refreshed SWOT, edited KPI #1")
        # Push directly into Stage 2 via primary button click!
        page.locator("button:has-text('Save & Continue to Brief')").click()
        page.locator(".canvas-node:has(.canvas-node-header:has-text('Creative Brief'))").first.wait_for(state="visible", timeout=10000)

        # ------------------------------------------------------------------
        # MENU 12: Lifecycle Stage 2 (`2. Brief` — Creative Brief + Formats + Approvals)
        # ------------------------------------------------------------------
        log_step("Menu #12: Clicking Stage '2. Brief' actions (Load Top Ad Hooks, Rewrite Brief, Export Brief .md)...")
        page.locator("#stage-nav-2").click()
        with page.expect_response(lambda r: "/api/studio/briefs/master" in r.url and r.status == 200, timeout=35000):
            page.locator("button:has-text('Load Top Ad Hooks')").click()
        page.locator("input[id^='brief-prompt-']").first.fill(
            "EMEA Agency hybrid campaign blending Brand Lead FaceTime hook, 3D Cloud isolation cube, SiteBuilder AI velocity, and 24/7 support"
        )
        with page.expect_response(lambda r: "/api/studio/briefs/master" in r.url and r.status == 200, timeout=35000):
            page.locator("button:has-text('Rewrite Brief')").click()
        with page.expect_download(timeout=75000) as dl_info:
            page.locator("button:has-text('Export Brief (.md)')").click()
        dl_brief = dl_info.value
        dl_brief_path = dl_dir / dl_brief.suggested_filename
        dl_brief.save_as(str(dl_brief_path))
        downloads_saved.append(dl_brief_path.name)
        assert page.locator(".canvas-node:has(.canvas-node-header:has-text('Ad Formats & Sizes'))").first.is_visible()
        assert page.locator(".canvas-node:has(.canvas-node-header:has-text('Team Roles & Approvals'))").first.is_visible()
        record_menu(12, "Stage 2: Brief (Creative Brief + Formats + Approvals)", "12_menu12_stage2_briefing", page, f"Rewrote brief via AI & exported {dl_brief_path.name}")
        page.locator("button:has-text('Continue to Create Ads')").click()
        page.locator("#node-launcher_node").wait_for(state="visible", timeout=10000)

        # ------------------------------------------------------------------
        # MENU 13: Lifecycle Stage 3 (`3. Create Ads` — Workflow Bar + All Options + Full 1080p Video!)
        # ------------------------------------------------------------------
        log_step("Menu #13: Stage 3 Create Ads — exercising Guided Workflow Bar, Launcher tabs, non-default options, Inspector, Variants, Inpaint, 3-Source Swaps, Clips, Audio, Combiner & Deploy...")
        page.locator("#stage-nav-3").click()
        page.locator("#stage3-workflow-bar").wait_for(state="visible", timeout=5000)
        # Remove the hyperpersonalized banner spawned in Menu 4 so Stage 3 canvas focuses cleanly on the 6-beat campaign DAG
        for extra_close in page.locator(".canvas-node[id^='node-hyper_'] button[title='Remove Image Asset']").all():
            extra_close.click()
            page.wait_for_timeout(100)

        # 13a. Launcher Segmented Tabs: Insights (+ Re-Query + SQL details) -> Channels -> Brief
        page.locator("#node-launcher_node button.seg-tab:has-text('Insights')").click()
        with page.expect_response(lambda r: "/api/studio/analytics/dynamic_rag" in r.url and r.status == 200, timeout=25000):
            page.locator("#node-launcher_node button:has-text('Re-Query')").click()
        page.locator("#node-launcher_node details summary").click()
        page.wait_for_timeout(150)
        page.locator("#node-launcher_node button.seg-tab:has-text('Channels')").click()
        page.wait_for_timeout(150)
        page.locator("#node-launcher_node button.seg-tab:has-text('Brief')").click()

        # 13b. Select ALL non-default options on Campaign Setup
        custom_goal = "Scale 50+ agency client stores cleanly with SiteBuilder AI speed, isolated Google Cloud containers, and 24/7 support"
        page.locator("#launch-goal-launcher_node").fill(custom_goal)
        page.locator("#launch-aud-launcher_node").select_option("EMEA Digital Agencies ($1,450 LTV)")
        page.locator("#launch-feat-launcher_node").select_option("SiteBuilder AI & Accelerated PHP Agency Suite")
        page.locator("#launch-asset-mode-launcher_node").select_option("hybrid")

        # Generate Ad Scripts
        with page.expect_response(lambda r: "/api/studio/scripts/generate" in r.url and r.status == 200, timeout=60000):
            page.locator("#btn-launch-launcher_node").click()
        first_nar = page.locator(".canvas-node[id^='node-narrative_']").first
        first_nar.wait_for(state="visible", timeout=20000)
        nar_dom_id = first_nar.get_attribute("id") or ""
        nar_id = nar_dom_id.replace("node-", "", 1)

        # 13c. Exercise all 4 Ad Script Segmented Tabs
        for tab_label in ["Storyboard", "Ad Copy", "Audience Fit", "Hook & Angle"]:
            first_nar.locator(f"button.seg-tab:has-text('{tab_label}')").click()
            page.wait_for_timeout(120)

        # 13d. Open Right-Side Creative Studio Inspector on Ad Script 1, rewrite hook, customize Beat 1 VO & Beat 6 CTA, save v2, test Focus HUD
        first_nar.locator("button:has-text('Edit')").click()
        page.locator("#studio-creative-inspector").wait_for(state="visible", timeout=8000)
        with page.expect_response(lambda r: "/api/studio/narratives/generate" in r.url and r.status == 200, timeout=45000):
            page.locator("#btn-insp-regen-hook").click()
        page.wait_for_timeout(300)
        custom_beat1_hook = "Scaling fifty client stores cleanly takes SiteBuilder AI speed and ironclad CloudHost Cloud isolation."
        custom_beat6_cta = "LAUNCH AGENCY CLOUD"
        page.locator("#insp-hook-text").fill(custom_beat1_hook)
        # Select non-default buyer motivation (index 2 if available, else 1)
        trig_count = page.locator("#insp-hook-trigger option").count()
        if trig_count > 1:
            page.locator("#insp-hook-trigger").select_option(index=min(2, trig_count - 1))
        page.locator("#insp-pas-cta").fill(custom_beat6_cta)
        page.locator("#btn-inspector-apply").click()
        page.wait_for_timeout(250)
        # Test Focus Navigation HUD (`Next`, `Prev`, `Overview`)
        if page.locator("#focus-navigation-hud").is_visible():
            page.locator("#focus-navigation-hud button:has-text('Next')").click()
            page.wait_for_timeout(150)
            page.locator("#focus-navigation-hud button:has-text('Prev')").click()
            page.wait_for_timeout(150)
            page.locator("#focus-navigation-hud button:has-text('Overview')").click()
        else:
            page.locator("#studio-creative-inspector button:has-text('Close')").click()
        page.wait_for_timeout(250)

        # 13e. Test `50+ Ad Variants` Expansion Card (non-default Palette + Locale + Aspect Ratio)
        first_nar = page.locator(f"#node-{nar_id}")
        with page.expect_response(lambda r: "/api/studio/images/variations" in r.url and r.status == 200, timeout=45000):
            first_nar.locator("button:has-text('50+ Ad Variants')").click()
        matrix_card = page.locator(".canvas-node[id^='node-matrix_']").first
        matrix_card.wait_for(state="visible", timeout=15000)
        matrix_card.locator("[id^='matrix-badge-tag-']").wait_for(state="visible", timeout=15000)
        matrix_card.locator("button:has-text('Obsidian')").click()
        matrix_card.locator("button:has-text('Cyan')").click()
        matrix_card.locator("button:has-text('🇩🇪')").click()
        matrix_card.locator("button:has-text('9:16')").click()
        badge_tag = matrix_card.locator("[id^='matrix-badge-tag-']").inner_text()
        assert "de-DE" in badge_tag and "9:16" in badge_tag, f"Unexpected matrix badge: {badge_tag}"
        # Exit Focus Inspector (auto-opened by spawnMatrixCardForNarrative) & remove matrix card so 6-beat grid stays crisp
        if page.locator("#studio-creative-inspector.inspector-open").count() > 0:
            page.locator("#studio-creative-inspector button:has-text('Close')").click()
            page.wait_for_timeout(150)
        matrix_card.locator("button[title='Remove Matrix']").click()
        page.wait_for_timeout(200)

        # 13f. Create 6 Storyboard Frames in Hybrid Mode
        with page.expect_response(lambda r: "/api/studio/images/generate" in r.url and r.status == 200, timeout=35000):
            page.locator(f"#btn-nar-{nar_id}").click()
        for b_i in range(1, 7):
            page.locator(f"#node-img_beat_{b_i}").wait_for(state="visible", timeout=15000)

        # 13g. Exercise Image Inspector (`Obsidian`, `4K Upscale` NB3, `Inpaint` Binary Mask modal) on Beat 1 BEFORE applying final 6-beat swaps
        page.locator("#node-img_beat_1 button:has-text('Edit')").click()
        page.locator("#studio-creative-inspector").wait_for(state="visible", timeout=8000)
        page.locator("#studio-creative-inspector button:has-text('Obsidian')").click()
        with page.expect_response(lambda r: "/api/studio/images/upscale" in r.url and r.status == 200, timeout=90000):
            page.locator("#btn-insp-upscale").click()
        page.locator("#btn-insp-inpaint").click()
        page.locator("#inpaint-modal").wait_for(state="visible", timeout=8000)
        reg_opts = page.locator("#inpaint-region-select option").count()
        if reg_opts > 1:
            page.locator("#inpaint-region-select").select_option(index=1)
        page.locator("#inpaint-prompt-input").fill("Add subtle CloudHost #94C84C agency badge polish")
        with page.expect_response(lambda r: "/api/studio/images/inpaint" in r.url and r.status == 200, timeout=90000):
            page.locator("#btn-submit-inpaint").click()
        page.locator("#inpaint-modal").wait_for(state="hidden", timeout=10000)
        # Note: submitInpaintRequest forks a new v2 node; close inspector if still open
        if page.locator("#studio-creative-inspector.inspector-open").count() > 0:
            page.locator("#studio-creative-inspector button:has-text('Close')").click()
        page.wait_for_timeout(250)

        # 13h. Select our 3-Source Multi-Option Hybrid Combination across Beats 1..6 via real UI `<select>` dropdowns!
        #   Beat 1 -> Brand Video 1 (Brand Lead 1080p FaceTime Call Hook)
        #   Beat 2 -> Newly Generated 2026 MotionSDK AI (SiteBuilder AI & Google Cloud Stack)
        #   Beat 3 -> Brand Video 2 Original (Brand Lead 1080p 3D Container Isolation Cube)
        #   Beat 4 -> Newly Generated 2026 MotionSDK AI (SiteBuilder AI Kinetic Word-Box + Airplanes)
        #   Beat 5 -> Brand Video 2 Original Browser Gauge on Image card, then swapped on Clip card to Brand Video 1 Support 24/7!
        #   Beat 6 -> Newly Generated 2026 MotionSDK AI (Orbital Endcard with custom "LAUNCH AGENCY CLOUD" CTA!)
        desired_image_swaps = {
            1: "/media/brand_ref_img_1_facetime_call.png",
            2: "__generate_new__",
            3: "/media/brand_v2_orig_img_3_isolation_cube.png",
            4: "__generate_new__",
            5: "/media/brand_v2_orig_img_5_browser_gauge.png",
            6: "__generate_new__",
        }
        page.locator("header.studio-topbar button[title='Fit Stage to Screen']").click()
        page.wait_for_timeout(200)
        for b_idx, opt_val in desired_image_swaps.items():
            sel = page.locator(f"#node-img_beat_{b_idx} select").last
            sel.select_option(opt_val)
            page.wait_for_timeout(120)
        shots_dir_kf = shots_dir / "13a_stage3_hybrid_keyframes_swapped.png"
        page.screenshot(path=str(shots_dir_kf), full_page=False)
        log_step("Stage 3: Swapped Beats 1..6 keyframes across Brand Video 1 + Brand Video 2 Original + 2026 MotionSDK AI.")

        # 13i. Click new Guided Workflow Bar `4. + Video Clip` (`#wf-step-clips`) -> Render all 6 `1080p @ 30fps` Beat Clips!
        log_step("Stage 3: Clicking Guided Workflow Bar '4. + Video Clip' (#wf-step-clips) to render 3 fresh 1080p @ 30fps MotionSDK beats + attach 3 reused 1080p SG segments...")
        page.locator("#wf-step-clips").click()
        page.locator("#prompt-options-modal").wait_for(state="visible", timeout=5000)
        page.locator("#modal-prompt-input").fill(
            "30 FPS 1080p SiteBuilder AI agency choreography paired seamlessly with Brand Lead Video 1 and Video 2 Original segments"
        )
        page.locator("#modal-submit-btn").click()
        # Rendering 3 fresh 1080p @ 30fps Skia Canvas2D beats takes ~25-90s
        page.locator("#prompt-options-modal").wait_for(state="hidden", timeout=240000)
        for b_i in range(1, 7):
            page.locator(f"#node-clip_beat_{b_i}").wait_for(state="visible", timeout=30000)

        # Test Clip-level `♻️ Swap Segment` dropdown on Beat 5 -> Brand Lead Brand Video 1 Real Human Support 24/7 (`1080p`)!
        page.locator("#node-clip_beat_5 select").last.select_option("/media/brand_ref_seg_5_support_24_7.mp4")
        page.wait_for_timeout(300)
        page.screenshot(path=str(shots_dir / "13b_stage3_6_clips_rendered_and_swapped.png"), full_page=False)
        log_step("Stage 3: All 6 1080p clips ready on canvas + swapped Beat 5 clip to brand_ref_seg_5_support_24_7.mp4.")

        # 13j. Click Guided Workflow Bar `5. + Voiceover` (`#wf-step-audio`) -> Toggle locale chip + synthesize transition-safe `1.0x` Aoede + Lyria 3 WAV
        log_step("Stage 3: Clicking Guided Workflow Bar '5. + Voiceover' (#wf-step-audio) for 1.0x Gemini Aoede + Lyria 3 transition-locked WAV...")
        page.locator("#wf-step-audio").click()
        page.locator("#prompt-options-modal").wait_for(state="visible", timeout=5000)
        de_cb = page.locator("#modal-audio-lang-chips input[type='checkbox'][value='de-DE']")
        if de_cb.count() > 0:
            de_cb.click()
            page.wait_for_timeout(100)
            de_cb.click()  # Verified multi-language chip click while keeping primary English VO clean
        en_cb = page.locator("#modal-audio-lang-chips input[type='checkbox'][value='en-US']")
        if en_cb.count() > 0 and not en_cb.is_checked():
            en_cb.check()
        page.locator("#modal-prompt-input").fill(
            "Confident 1.0x Aoede narration aligned to all 6 hybrid scene transitions with warm Lyria 3 underscore"
        )
        with page.expect_response(lambda r: "/api/studio/audio/synthesize" in r.url and r.status == 200, timeout=180000):
            page.locator("#modal-submit-btn").click()
        page.locator("#prompt-options-modal").wait_for(state="hidden", timeout=30000)
        page.locator(".canvas-node[id^='node-audio_']").first.wait_for(state="visible", timeout=15000)
        page.screenshot(path=str(shots_dir / "13c_stage3_audio_track_synthesized.png"), full_page=False)

        # 13k. Right-click Canvas -> `⚡ Master Video Combiner` -> Stitch Final `1920x1080 @ 30 FPS` Elastic-Mux MP4 + `.srt` + Deploy!
        log_step("Stage 3: Right-clicking canvas -> '⚡ Master Video Combiner' (stitching final 1920x1080 @ 30fps multi-option MP4)...")
        page.locator("#infinite-canvas-container").click(button="right", position={"x": 40, "y": 40})
        page.locator("#canvas-context-menu").wait_for(state="visible", timeout=5000)
        page.locator("#canvas-context-menu .context-menu-item:has-text('Master Video Combiner')").click()
        page.locator("#prompt-options-modal").wait_for(state="visible", timeout=5000)
        page.locator("#modal-prompt-input").fill(
            "Transition-locked 1920x1080 30fps H.264/AAC master combining Brand Video 1, Brand Video 2 Original, and SiteBuilder AI MotionSDK"
        )
        with page.expect_response(lambda r: "/api/studio/video/stitch" in r.url and r.status == 200, timeout=180000) as stitch_resp_info:
            page.locator("#modal-submit-btn").click()
        stitch_payload = stitch_resp_info.value.json()
        page.locator("#prompt-options-modal").wait_for(state="hidden", timeout=30000)

        master_card = page.locator(".canvas-node[id^='node-master_']").first
        master_card.wait_for(state="visible", timeout=20000)
        master_text_pre = master_card.inner_text()
        assert "3 Reused" in master_text_pre and "3 Generated" in master_text_pre, (
            f"Expected '3 Reused • 3 Generated' provenance badge on master_video card, got: {master_text_pre}"
        )

        # Click Deploy Ad Campaign on the newly created Master Video card!
        with page.expect_response(lambda r: "/api/studio/ads/deploy" in r.url and r.status == 200, timeout=25000):
            master_card.locator("button[id^='btn-deploy-']").click()
        master_card.locator("[id^='deploy-status-']").wait_for(state="visible", timeout=10000)

        # Wait for the HTML5 <video> element inside master_card to load metadata (`1920x1080`)
        video_meta = page.evaluate(
            """() => new Promise((resolve) => {
                const v = document.querySelector(".canvas-node[id^='node-master_'] video");
                if (!v) return resolve({ ok: false, reason: 'no video el' });
                const done = () => resolve({
                    ok: v.videoWidth === 1920 && v.videoHeight === 1080 && v.duration > 20,
                    src: v.getAttribute('src'),
                    videoWidth: v.videoWidth,
                    videoHeight: v.videoHeight,
                    duration: v.duration,
                    readyState: v.readyState
                });
                if (v.readyState >= 1 && v.videoWidth > 0) return done();
                v.addEventListener('loadedmetadata', done, { once: true });
                v.load();
                setTimeout(done, 8000);
            })"""
        )
        assert video_meta.get("ok"), f"Master <video> metadata failed check: {video_meta}"
        # Center camera on Master Video card briefly for crisp proof screenshot
        master_node_id = (master_card.get_attribute("id") or "").replace("node-", "", 1)
        page.evaluate("(nid) => { if (typeof focusNode === 'function') focusNode(nid); }", master_node_id)
        page.wait_for_timeout(350)
        record_menu(
            13,
            "Stage 3: Production (All Options + Full 1080p Video Gen & Deploy)",
            "13_menu13_stage3_master_video_deployed",
            page,
            f"Produced {stitch_payload.get('video_url')} ({video_meta['videoWidth']}x{video_meta['videoHeight']}, {video_meta['duration']:.2f}s, 3 Reused + 3 Generated) & Deployed Live",
        )

        # ------------------------------------------------------------------
        # MENU 14: Lifecycle Stage 4 (`4. Tracking` — Consent v2 + sGTM + UTM)
        # ------------------------------------------------------------------
        log_step("Menu #14: Clicking Stage '4. Tracking' (Consent Mode v2, Copy Consent Snippet, sGTM JSON export, UTM slug)...")
        page.locator("#stage-nav-4").click()
        consent_card = page.locator(".canvas-node:has(.canvas-node-header:has-text('Cookie & Consent Mode v2'))").first
        consent_card.wait_for(state="visible", timeout=10000)
        consent_card.locator("button:has-text('Basic Mode')").click()
        page.wait_for_timeout(120)
        consent_card.locator("button:has-text('Advanced Mode')").click()
        page.locator("button:has-text('Copy Consent Snippet')").first.click()
        page.locator("#sgtm-container-id").fill("GTM-BRAND_AGENCY_E2E")
        with page.expect_download(timeout=10000) as dl_sgtm_info:
            page.locator("button:has-text('Download sGTM JSON')").first.click()
        dl_sgtm = dl_sgtm_info.value
        dl_sgtm_path = dl_dir / dl_sgtm.suggested_filename
        dl_sgtm.save_as(str(dl_sgtm_path))
        downloads_saved.append(dl_sgtm_path.name)
        utm_card = page.locator(".canvas-node:has(.canvas-node-header:has-text('Campaign Tracking Links (UTM)'))").first
        utm_inp = utm_card.locator("input[type='text']").first
        utm_inp.fill("agency_multi_opt_e2e_2026")
        page.wait_for_timeout(200)
        assert "agency_multi_opt_e2e_2026" in page.locator(".canvas-node:has(.canvas-node-header:has-text('Campaign Tracking Links (UTM)'))").first.inner_text()
        record_menu(14, "Stage 4: Tracking (Consent v2 + sGTM + UTM)", "14_menu14_stage4_martech", page, f"Toggled Basic/Advanced, copied snippet, exported {dl_sgtm_path.name}, updated UTM")

        # ------------------------------------------------------------------
        # MENU 15: Lifecycle Stage 5 (`5. Launch` — Budget Split + 5 Emails + Ad Feed CSV)
        # ------------------------------------------------------------------
        log_step("Menu #15: Clicking Stage '5. Launch' (Suggest Budget Split, sliders, Launch Campaign, 5 Email tabs + Rewrite + HTML + CSV)...")
        page.locator("#stage-nav-5").click()
        race_card = page.locator(".canvas-node:has(.canvas-node-header:has-text('Channel Budget Split'))").first
        race_card.wait_for(state="visible", timeout=10000)
        race_card.locator("input[type='number']").fill("42000")
        with page.expect_response(lambda r: "/api/studio/execution/flighting/optimize_ltv" in r.url and r.status == 200, timeout=25000):
            race_card.locator("button:has-text('Suggest Budget Split')").click()
        race_card.locator("input[type='range']").first.evaluate(
            "(el) => { el.value = '40'; el.dispatchEvent(new Event('input', { bubbles: true })); }"
        )
        race_card.locator("button:has-text('Launch Campaign')").click()

        email_card = page.locator(".canvas-node:has(.canvas-node-header:has-text('Customer Email Sequence'))").first
        for step_lbl in ["2. Proof", "3. Migration", "4. 80% Off", "5. Retain", "1. Welcome"]:
            email_card.locator(f"button.seg-tab:has-text('{step_lbl}')").click()
            page.wait_for_timeout(100)
        page.locator("input[id^='email-step-prompt-']").first.fill(
            "Add zero-downtime 50-site agency migration proof and white-label SiteBuilder AI onboarding"
        )
        with page.expect_response(lambda r: "/api/studio/execution/emails/edit_step" in r.url and r.status == 200, timeout=35000):
            email_card.locator("button:has-text('Rewrite Email')").click()
        email_card.locator("details summary").click()
        with page.expect_download(timeout=75000) as dl_html_info:
            email_card.locator("button:has-text('Download HTML Email')").click()
        dl_html = dl_html_info.value
        dl_html_path = dl_dir / dl_html.suggested_filename
        dl_html.save_as(str(dl_html_path))
        downloads_saved.append(dl_html_path.name)
        with page.expect_download(timeout=45000) as dl_dco_info:
            page.locator("button:has-text('Export Ad Feed (.csv)')").first.click()
        dl_dco = dl_dco_info.value
        dl_dco_path = dl_dir / dl_dco.suggested_filename
        dl_dco.save_as(str(dl_dco_path))
        downloads_saved.append(dl_dco_path.name)
        record_menu(15, "Stage 5: Launch (Budget Split + Customer Emails + Ad Feed)", "15_menu15_stage5_execution", page, f"Optimized $42k budget split, rewrote Email 1, exported {dl_html_path.name} & {dl_dco_path.name}")

        # ------------------------------------------------------------------
        # MENU 16: Lifecycle Stage 6 (`6. Results` — Performance + Regional Lift + Fatigue + Summary)
        # ------------------------------------------------------------------
        log_step("Menu #16: Clicking Stage '6. Results' (Attribution slider, Regional Lift math, Ad Fatigue, Export Summary)...")
        page.locator("#stage-nav-6").click()
        tri_card = page.locator(".canvas-node:has(.canvas-node-header:has-text('Campaign Performance Overview'))").first
        tri_card.wait_for(state="visible", timeout=10000)
        tri_card.locator("input[type='range']").first.evaluate(
            "(el) => { el.value = '48'; el.dispatchEvent(new Event('input', { bubbles: true })); }"
        )
        page.locator("input[id^='lift-test-']").first.fill("185000")
        page.locator("input[id^='lift-ctrl-']").first.fill("124000")
        page.locator("input[id^='lift-spend-']").first.fill("21000")
        page.locator("input[id^='lift-spend-']").first.dispatch_event("input")
        lift_res_txt = page.locator("[id^='lift-result-']").first.inner_text()
        assert "61,000" in lift_res_txt, f"Expected +$61,000 Regional Lift delta, got: {lift_res_txt}"
        assert page.locator(".canvas-node:has(.canvas-node-header:has-text('Ad Fatigue Tracker'))").first.is_visible()
        with page.expect_download(timeout=75000) as dl_pm_info:
            page.locator("button:has-text('Export Summary (.md)')").first.click()
        dl_pm = dl_pm_info.value
        dl_pm_path = dl_dir / dl_pm.suggested_filename
        dl_pm.save_as(str(dl_pm_path))
        downloads_saved.append(dl_pm_path.name)
        record_menu(16, "Stage 6: Results (Performance + Regional Lift + Summary)", "16_menu16_stage6_triangulation", page, f"Verified +$61,000 Regional Lift & exported {dl_pm_path.name}")

        # ------------------------------------------------------------------
        # MENU 17: `Brand & Samples` Modal (21-Q Rubric + Compliance Checker + Brand Lead Revamp)
        # ------------------------------------------------------------------
        log_step("Menu #17: Clicking 'Brand & Samples' (4 tabs, 21-question brand scorecard, compliance check, Brand Lead comparison)...")
        with page.expect_response(lambda r: "/api/studio/prototype-showcase" in r.url and r.status == 200, timeout=45000):
            page.locator("#btn-open-guideline-studio").click()
        page.locator("#guideline-video-studio-modal").wait_for(state="visible", timeout=10000)
        page.wait_for_function(
            "() => document.querySelectorAll('#proto-studio-rubric-tbody tr').length >= 21",
            timeout=15000,
        )
        rubric_rows = page.locator("#proto-studio-rubric-tbody tr").count()
        for cat_id in ["brand_awareness_abcd", "ppc_ui_conversion", "social_engagement"]:
            page.locator(f"#guideline-video-studio-modal button[data-cat='{cat_id}']").click()
            page.wait_for_timeout(180)
        page.locator("#proto-custom-prompt-input").fill("Neon purple cloud banner with off-brand comic font")
        with page.expect_response(lambda r: "/api/studio/guideline-analysis/optimize-loop" in r.url and r.status == 200, timeout=45000):
            page.locator("#btn-check-brand-prompt").click()
        page.wait_for_timeout(300)
        page.locator("#tab-brand-revamp-comparison").click()
        page.wait_for_timeout(400)
        brand_videos = page.locator("#proto-brand-revamp-view video").count()
        assert brand_videos >= 3, f"Expected >=3 <video> players in Brand Lead revamp tab, got {brand_videos}"
        record_menu(17, "Brand Guidelines & Sample Ads Modal", "17_menu17_guideline_studio", page, f"Verified {rubric_rows} brand checks, prompt compliance check, and {brand_videos} Brand Lead revamp videos")
        page.locator("#guideline-video-studio-modal button[title='Close']").click()
        page.locator("#guideline-video-studio-modal").wait_for(state="hidden", timeout=5000)

        # ------------------------------------------------------------------
        # MENU 18 (LAST MENU): `Auto-Fill All Stages` + `All Stages` Mega-Canvas
        # ------------------------------------------------------------------
        log_step("Menu #18 (Final Menu): Clicking 'Auto-Fill All Stages' and verifying All-Stages Mega-Canvas...")
        with page.expect_response(lambda r: "/api/studio/pipeline/cascade_all" in r.url and r.status == 200, timeout=180000):
            page.locator("#btn-cascade-full-funnel").click()
        page.wait_for_timeout(600)
        mega_btn_vis = page.locator("#btn-toggle-megaview").is_visible()
        mega_node_count = page.locator("#canvas-nodes-layer .canvas-node").count()
        assert mega_node_count >= 14, f"Expected >=14 multi-stage nodes in Mega-Canvas after Auto-Fill, got {mega_node_count}"
        record_menu(
            18,
            "Auto-Fill All Stages & Mega-Canvas",
            "18_menu18_cascade_full_funnel",
            page,
            f"Auto-filled full 6-stage funnel ({mega_node_count} visible nodes, All-Stages toggle visible={mega_btn_vis})",
        )
        if mega_btn_vis:
            page.locator("#btn-toggle-megaview").click()
            page.wait_for_timeout(200)

        # Copy ephemeral stitched E2E test MP4 into out_dir BEFORE cleanup_ephemeral_media() purges media/stitched_*.mp4,
        # keeping media/ 100% clean with all canonical MP4s byte-identical!
        raw_video_rel = (stitch_payload.get("video_url") or "").split("?")[0].lstrip("/")
        raw_video_src = REPO_ROOT / raw_video_rel
        saved_e2e_video = out_dir / (raw_video_src.name or "e2e_stitched_output.mp4")
        if raw_video_src.is_file():
            import shutil as _shutil
            _shutil.copy2(raw_video_src, saved_e2e_video)

        context.close()
        browser.close()
    finally:
        # Clean up ephemeral media files created during the E2E run so repo media/ stays 100% clean
        cleaned_temp_files = cleanup_ephemeral_media()

    produced_video_path = saved_e2e_video if saved_e2e_video.exists() else (REPO_ROOT / raw_video_rel)
    assert produced_video_path.exists(), f"Produced video missing on disk: {produced_video_path}"

    total_scroll_ta = sum(m["geometry"]["scrollableTextareaCount"] for m in menu_results)
    total_clipped_inp = sum(m["geometry"]["clippedInputCount"] for m in menu_results)
    total_broken_img = sum(m["geometry"]["brokenImageCount"] for m in menu_results)

    summary = {
        "status": "PASS"
        if (
            len(menu_results) == 18
            and not http_errors
            and not console_errors
            and not page_errors
            and total_scroll_ta == 0
            and total_clipped_inp == 0
            and total_broken_img == 0
        )
        else "FAIL",
        "menus_exercised": len(menu_results),
        "api_calls_count": len(api_calls),
        "http_error_count": len(http_errors),
        "http_errors": http_errors,
        "console_error_count": len(console_errors),
        "console_errors": console_errors,
        "page_error_count": len(page_errors),
        "page_errors": page_errors,
        "total_scrollable_textareas": total_scroll_ta,
        "total_clipped_inputs": total_clipped_inp,
        "total_broken_images": total_broken_img,
        "dialogs_handled": dialogs_handled,
        "downloads_saved": downloads_saved,
        "cleaned_temp_files": cleaned_temp_files,
        "produced_video": str(produced_video_path),
        "stitch_response": stitch_payload,
        "video_dom_metadata": video_meta,
        "menu_results": menu_results,
    }
    report_path = out_dir / "e2e_all_menus_report.json"
    report_path.write_text(json.dumps(summary, indent=2))
    log_step(f"Saved full E2E JSON report to {report_path} (status={summary['status']})")
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description="Run full 18-menu Playwright UI click-through & multi-option video generation.")
    parser.add_argument("--base-url", default="", help="Existing server URL (if empty, boots local uvicorn on --port).")
    parser.add_argument("--port", type=int, default=8097, help="Local port when booting uvicorn subprocess.")
    parser.add_argument("--gcp-project", default=os.environ.get("GOOGLE_CLOUD_PROJECT", "your-gcp-project-id"), help="GCP project ID for Vertex AI & Cloud TTS.")
    parser.add_argument("--adc-file", default=os.environ.get("GOOGLE_APPLICATION_CREDENTIALS", ""), help="Optional ADC credentials file override.")
    parser.add_argument("--out-dir", default="/tmp/brand_e2e_all_menus", help="Directory for screenshots, downloads, and JSON report.")
    args = parser.parse_args()

    out_dir = Path(args.out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    server_proc: subprocess.Popen[str] | None = None
    server_log_fh = None
    base_url = args.base_url.rstrip("/")
    server_log_path = out_dir / "uvicorn_server.log"

    try:
        if not base_url:
            base_url = f"http://127.0.0.1:{args.port}"
            log_step(f"Booting local FastAPI AI Marketing Studio server on {base_url} (log: {server_log_path}) ...")
            env = os.environ.copy()
            env["PYTHONUNBUFFERED"] = "1"
            env["GOOGLE_CLOUD_PROJECT"] = args.gcp_project
            env["CLOUDSDK_CONTEXT_AWARE_USE_ECP_HTTP_PROXY"] = "false"
            env["CLOUDSDK_CONTEXT_AWARE_USE_CLIENT_CERTIFICATE"] = "false"
            if args.adc_file and Path(args.adc_file).is_file():
                env["GOOGLE_APPLICATION_CREDENTIALS"] = str(Path(args.adc_file).resolve())
            server_log_fh = server_log_path.open("w", encoding="utf-8")
            server_proc = subprocess.Popen(
                [
                    str(REPO_ROOT / ".venv" / "bin" / "python"),
                    "-m",
                    "uvicorn",
                    "app.fast_api_app:app",
                    "--host",
                    "127.0.0.1",
                    "--port",
                    str(args.port),
                ],
                cwd=str(REPO_ROOT),
                env=env,
                stdout=server_log_fh,
                stderr=subprocess.STDOUT,
                text=True,
            )
            try:
                wait_for_server(base_url, timeout_sec=75.0)
            except Exception:
                server_log_fh.flush()
                tail_txt = server_log_path.read_text(encoding="utf-8", errors="replace")[-3000:]
                log_step(f"Uvicorn server log tail:\n{tail_txt}")
                raise
            log_step("Local AI Marketing Studio server is UP and responding HTTP 200.")

        summary = run_all_menus_e2e(base_url=base_url, out_dir=out_dir)
        print(json.dumps({
            "status": summary["status"],
            "menus_exercised": summary["menus_exercised"],
            "api_calls_count": summary["api_calls_count"],
            "http_error_count": summary["http_error_count"],
            "console_error_count": summary["console_error_count"],
            "page_error_count": summary["page_error_count"],
            "total_scrollable_textareas": summary["total_scrollable_textareas"],
            "total_clipped_inputs": summary["total_clipped_inputs"],
            "total_broken_images": summary["total_broken_images"],
            "downloads_saved": summary["downloads_saved"],
            "produced_video": summary["produced_video"],
            "video_dom_metadata": summary["video_dom_metadata"],
        }, indent=2))
        return 0 if summary["status"] == "PASS" else 1
    finally:
        if server_proc is not None:
            log_step("Shutting down local uvicorn server subprocess...")
            server_proc.terminate()
            try:
                server_proc.wait(timeout=8)
            except subprocess.TimeoutExpired:
                server_proc.kill()


if __name__ == "__main__":
    raise SystemExit(main())
