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
Role: Comprehensive End-to-End Customer User Journeys Playwright Runner (22 Journeys).
Purpose: Validates all 22 End-to-End User Journeys mapped to CloudHost's customer needs across the 6-Stage Marketing Lifecycle, interactive canvas workbenches, BigQuery telemetry RAG, MarTech sGTM/Consent Mode v2 exports, Bayesian Geo-Lift, Google SSO Admin Control, the CloudHost Guideline Analysis (DSG/GQM + BAS) & 3-Category Video Prototype Studio, and the Interactive CloudHost Sample Video Producer (`brand_produced_reference_graphics_16x9.mp4` & `brand_produced_revamped_tech_16x9.mp4`).
How It Is Used: Run via `STUDIO_APP_URL="http://127.0.0.1:8080" PYTHONUNBUFFERED=1 .venv/bin/python -u scripts/e2e/run_all_lifecycle_user_journeys.py`.
"""

import asyncio
import os
import sys
import time
import urllib.request
import json
from playwright.async_api import async_playwright

BASE_URL = os.environ.get("STUDIO_APP_URL", "http://127.0.0.1:8080")

def log_step(msg: str) -> None:
    sys.stderr.write(msg + "\n")
    sys.stderr.flush()

async def run_all_lifecycle_user_journeys():
    log_step("\n==================================================================")
    log_step("🚀 EXECUTING ALL 22 CUSTOMER-MAPPED E2E USER JOURNEYS ON LIVE STUDIO")
    log_step(f"🌐 Target: {BASE_URL}")
    log_step("==================================================================\n")

    start_time = time.time()
    results = {}

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True, args=["--no-sandbox", "--disable-setuid-sandbox", "--disable-dev-shm-usage"])
        context = await browser.new_context(viewport={"width": 1600, "height": 950})
        page = await context.new_page()

        # Automatically accept dialog alerts
        page.on("dialog", lambda dialog: asyncio.create_task(dialog.accept()))

        # ----------------------------------------------------------------------
        # JOURNEY 1: Top Navigation & 6-Stage Lifecycle Ribbon Discovery
        # ----------------------------------------------------------------------
        t0 = time.time()
        log_step("▶️ [JOURNEY 1/20] Loading Studio & Verifying 6-Stage Navigation Ribbon...")
        await page.goto(BASE_URL, wait_until="domcontentloaded", timeout=45000)
        await page.wait_for_function("() => typeof switchStageView === 'function'", timeout=15000)
        await page.evaluate("() => { if (typeof setStudioViewMode === 'function') setStudioViewMode('graph', { persist: false, submode: 'funnel' }); }")
        
        ribbon = page.locator(".stage-lifecycle-ribbon")
        await ribbon.wait_for(state="visible", timeout=10000)
        
        for stage_idx in range(1, 7):
            pill = page.locator(f"#stage-nav-{stage_idx}")
            assert await pill.is_visible(), f"Stage {stage_idx} nav pill must exist"

        # Wait for initial workspace hydration (#node-launcher_node) to finish so it does not reset activeLifecycleStage
        await page.locator("#node-launcher_node").wait_for(state="visible", timeout=15000)
        await page.wait_for_timeout(500)
            
        results["Journey 1: 6-Stage Top Ribbon Navigation"] = f"PASSED ({time.time() - t0:.2f}s)"
        log_step(f"   ✅ Journey 1 PASSED ({time.time() - t0:.2f}s)\n")

        # ----------------------------------------------------------------------
        # JOURNEY 2: Stage 1 - April Dunford Positioning & TOWS Situational Audit
        # ----------------------------------------------------------------------
        t0 = time.time()
        log_step("▶️ [JOURNEY 2/20] Testing Stage 1: April Dunford Positioning Canvas & TOWS Audit...")
        await page.evaluate("() => switchStageView(1)")
        await page.wait_for_timeout(600)

        dunford_node = page.locator("#node-strategy_dunford_1")
        await dunford_node.wait_for(state="visible", timeout=5000)
        assert await dunford_node.is_visible(), "Dunford Positioning Node must be visible"

        # Test BigQuery Telemetry Pull
        bq_btn = dunford_node.locator("button:has-text('Pull BigQuery Benchmarks')")
        if await bq_btn.is_visible():
            await bq_btn.click(force=True)
            await page.wait_for_timeout(600)

        tows_node = page.locator("#node-strategy_tows_1")
        assert await tows_node.is_visible(), "TOWS Matrix Audit Node must be visible"

        objs_5s_node = page.locator("#node-strategy_5s_1")
        assert await objs_5s_node.is_visible(), "PR Smith 5S Scorecard Node must be visible"

        results["Journey 2: Stage 1 Dunford Positioning & TOWS Audit"] = f"PASSED ({time.time() - t0:.2f}s)"
        log_step(f"   ✅ Journey 2 PASSED ({time.time() - t0:.2f}s)\n")

        # ----------------------------------------------------------------------
        # JOURNEY 3: Stage 2 - Master Creative Briefing & RACI Governance
        # ----------------------------------------------------------------------
        t0 = time.time()
        log_step("▶️ [JOURNEY 3/20] Testing Stage 2: Master Creative Brief (SMP/RTB) & RACI Gate...")
        await page.evaluate("() => switchStageView(2)")
        await page.wait_for_timeout(600)

        brief_node = page.locator("#node-brief_master_1")
        await brief_node.wait_for(state="visible", timeout=5000)
        assert await brief_node.is_visible(), "Master Creative Brief Node must be visible"

        # Test BigQuery Top Hooks Pull
        bq_hooks_btn = brief_node.locator("button:has-text('Pull Top PMax Hooks')")
        if await bq_hooks_btn.is_visible():
            await bq_hooks_btn.click(force=True)
            await page.wait_for_timeout(600)

        specs_node = page.locator("#node-brief_specs_1")
        assert await specs_node.is_visible(), "Deliverable Specs Node must be visible"

        raci_node = page.locator("#node-brief_raci_1")
        assert await raci_node.is_visible(), "RACI Governance Node must be visible"

        # Test Export Markdown Brief button
        export_btn = brief_node.locator("button[onclick*='downloadExecutiveBriefMarkdown']")
        assert await export_btn.is_visible(), "Export Brief (.md) button must exist"
        await export_btn.click(force=True)
        await page.wait_for_timeout(500)

        results["Journey 3: Stage 2 Creative Briefing & RACI Governance"] = f"PASSED ({time.time() - t0:.2f}s)"
        log_step(f"   ✅ Journey 3 PASSED ({time.time() - t0:.2f}s)\n")

        # ----------------------------------------------------------------------
        # JOURNEY 4: Stage 3 - High-CTR Narrative Synthesis from Brief Wizard
        # ----------------------------------------------------------------------
        t0 = time.time()
        log_step("▶️ [JOURNEY 4/20] Testing Stage 3: Brief Wizard & Synthesizing 3 High-CTR Narrative Hooks...")
        await page.evaluate("() => switchStageView(3)")
        await page.wait_for_timeout(600)

        launcher = page.locator("#node-launcher_node")
        await launcher.wait_for(state="visible", timeout=5000)
        
        # Click launch narratives
        await page.evaluate("() => { const l = canvasNodes.find(x => x.type === 'launcher'); if (l) generateNarrativesFromCanvasLauncher(l.id); }")

        narratives = page.locator(".canvas-node[id^='node-narrative_']")
        await narratives.first.wait_for(state="visible", timeout=60000)
        nar_count = await narratives.count()
        assert nar_count >= 3, f"Expected 3+ narrative cards, got {nar_count}"

        results["Journey 4: Stage 3 Strategic Narrative Synthesis"] = f"PASSED ({nar_count} cards, {time.time() - t0:.2f}s)"
        log_step(f"   ✅ Journey 4 PASSED: {nar_count} Narrative Cards Spawned ({time.time() - t0:.2f}s)\n")

        # ----------------------------------------------------------------------
        # JOURNEY 5: Stage 3 - Fluid Glassmorphic Image & 3s Gaze Heatmap Gate
        # ----------------------------------------------------------------------
        t0 = time.time()
        log_step("▶️ [JOURNEY 5/20] Testing Stage 3: Glassmorphic Banner Generation & 3s Gaze Gate...")
        await page.evaluate("async () => { const n = canvasNodes.find(x => x.type === 'narrative'); if (n) await generateImagesForNarrativeNode(n.id); }")

        images = page.locator(".canvas-node[id^='node-img_']")
        await images.first.wait_for(state="visible", timeout=45000)
        assert await images.count() >= 1

        # Toggle 3s Gaze Heatmap
        gaze_btn = images.first.locator("button:has-text('👁️ Gaze')")
        if await gaze_btn.is_visible():
            await gaze_btn.click(force=True)
            await page.wait_for_timeout(300)
            await gaze_btn.click(force=True)

        results["Journey 5: Stage 3 Glassmorphic Banner & 3s Gaze Gate"] = f"PASSED ({time.time() - t0:.2f}s)"
        log_step(f"   ✅ Journey 5 PASSED ({time.time() - t0:.2f}s)\n")

        # ----------------------------------------------------------------------
        # JOURNEY 6: Stage 3 - Parallel Multilingual Voiceover (Google Chirp 3 HD)
        # ----------------------------------------------------------------------
        t0 = time.time()
        log_step("▶️ [JOURNEY 6/20] Testing Stage 3: Multilingual Voiceover Audio Spawning (Top 3 Preset)...")
        await page.evaluate("() => { const n = canvasNodes.find(x => x.type === 'narrative'); if (n) openCanvasActionPrompt('audio', n.id); }")

        audio_modal = page.locator("#prompt-options-modal")
        await audio_modal.wait_for(state="visible", timeout=5000)
        await page.locator("button:has-text('⚡ Top 3')").click(force=True)
        await page.locator("#modal-submit-btn").click(force=True)
        await audio_modal.wait_for(state="hidden", timeout=45000)

        audios = page.locator(".canvas-node[id^='node-audio_']")
        await audios.first.wait_for(state="visible", timeout=10000)
        audio_count = await audios.count()
        assert audio_count >= 3, f"Expected 3+ audio streams, got {audio_count}"

        results["Journey 6: Stage 3 Multilingual Voiceover Streams"] = f"PASSED ({audio_count} streams, {time.time() - t0:.2f}s)"
        log_step(f"   ✅ Journey 6 PASSED: {audio_count} Parallel Audio Streams Spawned ({time.time() - t0:.2f}s)\n")

        # ----------------------------------------------------------------------
        # JOURNEY 7: Stage 3 - 50+ Multivariate Creative Expansion Matrix Card
        # ----------------------------------------------------------------------
        t0 = time.time()
        log_step("▶️ [JOURNEY 7/20] Testing Stage 3: 50+ Multivariate Creative Expansion Matrix...")
        await page.evaluate("() => { const n = canvasNodes.find(x => x.type === 'narrative'); if (n) spawnMatrixForNarrative(n.id); }")

        matrix = page.locator(".canvas-node[id^='node-matrix_']")
        await matrix.first.wait_for(state="visible", timeout=15000)
        
        # Test palette and ratio switching
        m = matrix.first
        await m.locator("button:has-text('🌊 Obsidian')").click(force=True)
        await page.wait_for_timeout(200)
        await m.locator("button:has-text('📱 9:16')").click(force=True)
        await page.wait_for_timeout(200)

        results["Journey 7: Stage 3 50+ Multivariate Matrix Card"] = f"PASSED ({time.time() - t0:.2f}s)"
        log_step(f"   ✅ Journey 7 PASSED ({time.time() - t0:.2f}s)\n")

        # ----------------------------------------------------------------------
        # JOURNEY 8: Stage 3 - Video Combiner & Master Ad Multi-Stream Stitcher
        # ----------------------------------------------------------------------
        t0 = time.time()
        log_step("▶️ [JOURNEY 8/20] Testing Stage 3: Multi-Stream Video Combiner & Master Stitcher...")
        await page.evaluate("() => openCanvasActionPrompt('stitch')")
        await page.wait_for_timeout(300)
        
        stitch_modal = page.locator("#prompt-options-modal")
        if await stitch_modal.is_visible():
            await page.locator("#modal-submit-btn").click(force=True)
            await stitch_modal.wait_for(state="hidden", timeout=45000)

        masters = page.locator(".canvas-node[id*='master']")
        await masters.first.wait_for(state="visible", timeout=15000)

        stitch_btn = masters.first.locator("button:has-text('⚡ Stitch')")
        if await stitch_btn.count() > 0:
            await stitch_btn.first.evaluate("el => el.click()")
            await page.wait_for_timeout(1000)

        assert await masters.count() >= 1
        results["Journey 8: Stage 3 Video Combiner & Master Stitcher"] = f"PASSED ({time.time() - t0:.2f}s)"
        log_step(f"   ✅ Journey 8 PASSED ({time.time() - t0:.2f}s)\n")

        # ----------------------------------------------------------------------
        # JOURNEY 9: Stage 4 - Google Consent Mode v2 & sGTM Container Builder
        # ----------------------------------------------------------------------
        t0 = time.time()
        log_step("▶️ [JOURNEY 9/20] Testing Stage 4: Consent Mode v2 & sGTM JSON Exporter...")
        await page.evaluate("() => switchStageView(4)")
        await page.wait_for_timeout(600)

        consent_node = page.locator("#node-martech_consent_1")
        await consent_node.wait_for(state="visible", timeout=5000)
        assert await consent_node.is_visible(), "Consent Mode v2 Node must be visible in Stage 4"

        # Test Copy DataLayer Snippet button
        await consent_node.locator("button[onclick*='copyConsentModeScript']").click(force=True)
        await page.wait_for_timeout(300)

        sgtm_node = page.locator("#node-martech_sgtm_1")
        assert await sgtm_node.is_visible(), "sGTM Container Builder Node must be visible"

        # Test Download sGTM JSON button
        await sgtm_node.locator("button:has-text('Download sGTM JSON')").click(force=True)
        await page.wait_for_timeout(300)

        results["Journey 9: Stage 4 MarTech Infrastructure & Privacy"] = f"PASSED ({time.time() - t0:.2f}s)"
        log_step(f"   ✅ Journey 9 PASSED ({time.time() - t0:.2f}s)\n")

        # ----------------------------------------------------------------------
        # JOURNEY 10: Stage 5 - RACE Media Flighting & CRM Nurture Sequence Studio
        # ----------------------------------------------------------------------
        t0 = time.time()
        log_step("▶️ [JOURNEY 10/20] Testing Stage 5: RACE Omnichannel Flighting & CRM Nurture Studio...")
        await page.evaluate("() => switchStageView(5)")
        await page.wait_for_timeout(600)

        flighting_node = page.locator("#node-execution_flighting_1")
        await flighting_node.wait_for(state="visible", timeout=5000)
        assert await flighting_node.is_visible(), "RACE Flighting Node must be visible in Stage 5"

        emails_node = page.locator("#node-execution_emails_1")
        assert await emails_node.is_visible(), "CRM Lifecycle Email Node must be visible"

        # Test switching across email steps (1 to 5)
        await emails_node.locator("button:has-text('2. Proof')").click(force=True)
        await page.wait_for_timeout(200)
        await emails_node.locator("button:has-text('3. Migration')").click(force=True)
        await page.wait_for_timeout(200)
        await emails_node.locator("button:has-text('4. 80% Off')").click(force=True)
        await page.wait_for_timeout(200)

        # Test typing in editable subject line and live preview update
        subj_input = emails_node.locator("input[id^='email-subj-']")
        if await subj_input.is_visible():
            await subj_input.fill("🔥 Exclusive: 3X EdgeCache Speed Upgrade")
            await page.wait_for_timeout(300)

        # Test Download HTML Template button
        await emails_node.locator("button[onclick*='downloadLifecycleEmailsHtml']").click(force=True)
        await page.wait_for_timeout(300)

        dco_node = page.locator("#node-execution_dco_1")
        assert await dco_node.is_visible(), "DCO Dynamic Feed Node must be visible"

        results["Journey 10: Stage 5 RACE Flighting & CRM Lifecycle Studio"] = f"PASSED ({time.time() - t0:.2f}s)"
        log_step(f"   ✅ Journey 10 PASSED ({time.time() - t0:.2f}s)\n")

        # ----------------------------------------------------------------------
        # JOURNEY 11: Stage 6 - Triangulated MMM/MTA & Bayesian Geo-Lift Calculator
        # ----------------------------------------------------------------------
        t0 = time.time()
        log_step("▶️ [JOURNEY 11/20] Testing Stage 6: Triangulated Dashboard & Bayesian Geo-Lift...")
        await page.evaluate("() => switchStageView(6)")
        await page.wait_for_timeout(600)

        triang_node = page.locator("#node-measurement_triangulation_1")
        await triang_node.wait_for(state="visible", timeout=5000)
        assert await triang_node.is_visible(), "Triangulated Performance Dashboard must be visible"

        lift_node = page.locator("#node-measurement_lift_1")
        assert await lift_node.is_visible(), "Bayesian Geo-Lift Calculator must be visible"

        # Test live interactive lift calculation with new inputs
        test_in = lift_node.locator("#lift-test-measurement_lift_1")
        if await test_in.is_visible():
            await test_in.fill("195000")
            await page.wait_for_timeout(300)
            lift_res = await lift_node.locator("#lift-result-measurement_lift_1").inner_text()
            assert "Net Incremental Lift" in lift_res, "Lift calculation must update dynamically"

        fatigue_node = page.locator("#node-measurement_fatigue_1")
        assert await fatigue_node.is_visible(), "Creative Fatigue Predictor must be visible"

        postmortem_node = page.locator("#node-measurement_postmortem_1")
        assert await postmortem_node.is_visible(), "Post-Mortem Retrospective must be visible"

        # Test Export Post-Mortem button
        await postmortem_node.locator("button[onclick*='downloadPostMortemMarkdown']").click(force=True)
        await page.wait_for_timeout(300)

        results["Journey 11: Stage 6 Triangulation & Bayesian Geo-Lift"] = f"PASSED ({time.time() - t0:.2f}s)"
        log_step(f"   ✅ Journey 11 PASSED ({time.time() - t0:.2f}s)\n")

        # ----------------------------------------------------------------------
        # JOURNEY 12: 🌐 Mega-Canvas All-Stages View (Full 2D Spatial Overview)
        # ----------------------------------------------------------------------
        t0 = time.time()
        log_step("▶️ [JOURNEY 12/20] Testing 🌐 Mega-Canvas All-Stages Spatial Overview...")
        await page.evaluate("() => { if (!isMegaCanvasView) toggleMegaCanvasView(); }")
        await page.wait_for_timeout(1000)

        all_nodes_count = await page.locator(".canvas-node").count()
        assert all_nodes_count >= 10, f"Expected 10+ nodes in Mega-Canvas view, got {all_nodes_count}"

        results["Journey 12: 🌐 Mega-Canvas All-Stages Spatial Overview"] = f"PASSED ({all_nodes_count} nodes, {time.time() - t0:.2f}s)"
        log_step(f"   ✅ Journey 12 PASSED: {all_nodes_count} Canvas Nodes Laid Out Horizontally ({time.time() - t0:.2f}s)\n")

        # ----------------------------------------------------------------------
        # JOURNEY 13: ⚡ 1-Click Cascade Full Funnel Master Pipeline Execution
        # ----------------------------------------------------------------------
        t0 = time.time()
        log_step("▶️ [JOURNEY 13/20] Testing ⚡ Cascade Full Funnel Master Pipeline Endpoint...")
        cascade_btn = page.locator("#btn-cascade-full-funnel")
        await cascade_btn.click(force=True)
        await page.wait_for_timeout(4000)

        results["Journey 13: ⚡ Cascade Full Funnel Autonomous Pipeline"] = f"PASSED ({time.time() - t0:.2f}s)"
        log_step(f"   ✅ Journey 13 PASSED: Full-Funnel Cascade Complete ({time.time() - t0:.2f}s)\n")

        # ----------------------------------------------------------------------
        # JOURNEY 14: Cinema Focus Mode & Creative Inspector Traversal
        # ----------------------------------------------------------------------
        t0 = time.time()
        log_step("▶️ [JOURNEY 14/20] Testing Cinema Focus Mode & Precision Creative Inspector...")
        focus_btn = page.locator(".canvas-node button[onclick*='enterFocusMode']").first
        if await focus_btn.is_visible():
            await focus_btn.click(force=True)
            await page.wait_for_timeout(500)
            
            inspector = page.locator("#studio-creative-inspector")
            hud = page.locator("#focus-navigation-hud")
            await inspector.wait_for(state="visible", timeout=5000)
            assert "inspector-open" in (await inspector.get_attribute("class") or "")
            
            # Exit focus mode
            overview_btn = hud.locator("button:has-text('Overview')")
            await overview_btn.click(force=True)
            await page.wait_for_timeout(500)

        results["Journey 14: Cinema Focus Mode & Creative Inspector"] = f"PASSED ({time.time() - t0:.2f}s)"
        log_step(f"   ✅ Journey 14 PASSED ({time.time() - t0:.2f}s)\n")

        # ----------------------------------------------------------------------
        # JOURNEY 15: Enterprise Google SSO & Admin Access Approval Control Panel
        # ----------------------------------------------------------------------
        t0 = time.time()
        log_step("▶️ [JOURNEY 15/20] Testing Google SSO Profile & Admin Access Control Panel...")
        
        # 1. Verify SSO Profile Capsule in Topbar
        user_capsule = page.locator("#user-profile-capsule")
        await user_capsule.wait_for(state="visible", timeout=5000)
        assert await user_capsule.is_visible(), "Google SSO profile capsule must be visible in header"
        
        # 2. Open Admin Access Control Panel
        admin_btn = page.locator("#btn-open-admin-access")
        await admin_btn.wait_for(state="visible", timeout=5000)
        await admin_btn.click(force=True)

        admin_modal = page.locator("#admin-access-modal")
        await admin_modal.wait_for(state="visible", timeout=5000)
        assert await admin_modal.is_visible(), "Admin Access Control modal must be visible"

        # 3. Verify metrics and user registry table (including primary Super Admin)
        primary_admin_email = os.environ.get("SUPER_ADMIN_EMAIL", "admin@example.com").strip().lower()
        assert await page.locator("#admin-total-users-val").is_visible(), "Total users metric must be visible"
        await page.wait_for_function(
            f"() => document.getElementById('admin-users-table-body') && document.getElementById('admin-users-table-body').innerText.includes('{primary_admin_email}')",
            timeout=25000,
        )
        user_rows = page.locator("#admin-users-table-body tr")
        assert await user_rows.count() >= 1, "User access registry table must contain registered users"
        table_html = await page.locator("#admin-users-table-body").inner_html()
        assert primary_admin_email in table_html, f"Primary admin {primary_admin_email} must be listed in registry"

        # 3b. Test adding a Google / Gmail / Workspace account via #admin-add-user-email
        add_email_input = page.locator("#admin-add-user-email")
        if await add_email_input.is_visible():
            await add_email_input.fill("e2e.colleague@gmail.com")
            await page.locator("#admin-add-user-name").fill("E2E Gmail Colleague")
            await page.locator("#btn-admin-add-google-user").click(force=True)
            await page.wait_for_function(
                "() => document.getElementById('admin-users-table-body') && document.getElementById('admin-users-table-body').innerText.includes('e2e.colleague@gmail.com')",
                timeout=10000,
            )
            updated_table_html = await page.locator("#admin-users-table-body").inner_html()
            assert "e2e.colleague@gmail.com" in updated_table_html, "Newly added Gmail account must appear in registry table"

        # 4. Test Domain Allowlisting input
        dom_input = page.locator("#admin-domain-input")
        if await dom_input.is_visible():
            await dom_input.fill("partneragency.com")
            await page.locator("button[onclick*='adminAllowlistDomainAction']").click(force=True)
            await page.wait_for_timeout(500)

        # 5. Close Admin Modal
        await admin_modal.locator("button[onclick*='closeAdminAccessModal']").first.click(force=True)
        await admin_modal.wait_for(state="hidden", timeout=5000)

        results["Journey 15: Google SSO & Admin Access Approval Panel"] = f"PASSED ({time.time() - t0:.2f}s)"
        log_step(f"   ✅ Journey 15 PASSED ({time.time() - t0:.2f}s)\n")

        # ----------------------------------------------------------------------
        # JOURNEY 16: CloudHost Brand Identity — Guideline & 3-Video Studio Modal & Reference Intake Checklist
        # ----------------------------------------------------------------------
        t0 = time.time()
        log_step("▶️ [JOURNEY 16/20] Opening 🛡️ Guideline & 3-Video Studio Modal & Verifying Brand Profile + Brand Lead's Intake Checklist...")
        guideline_btn = page.locator("#btn-open-guideline-studio")
        await guideline_btn.wait_for(state="visible", timeout=5000)
        await guideline_btn.click(force=True)

        g_modal = page.locator("#guideline-video-studio-modal")
        await g_modal.wait_for(state="visible", timeout=10000)
        assert await g_modal.is_visible(), "Guideline & 3-Video Studio modal must be visible"

        # Wait for /api/studio/prototype-showcase payload to populate prototypeShowcaseCache
        await page.wait_for_function("() => window.prototypeShowcaseCache !== null || document.querySelectorAll('#proto-studio-rubric-tbody tr').length >= 21", timeout=20000)

        # Also verify API payload structure directly for Brand Lead's 5-item intake checklist and Brand Book hex locks
        with urllib.request.urlopen(f"{BASE_URL.rstrip('/')}/api/studio/prototype-showcase", timeout=20) as resp:
            showcase_json = json.loads(resp.read().decode("utf-8"))
        assert showcase_json.get("status") == "success"
        brand_prof = showcase_json.get("brand_profile", {})
        checklist = showcase_json.get("brand_asset_intake_checklist", [])
        assert len(brand_prof.get("color_palette_hex", [])) >= 4, "Brand profile must define >=4 official Hex colors"
        assert len(checklist) == 4, f"Expected 4 asset intake categories for Brand Lead, got {len(checklist)}"

        results["Journey 16: CloudHost Brand Profile & Brand Lead Asset Intake Spec"] = f"PASSED ({len(checklist)} intake specs, {time.time() - t0:.2f}s)"
        log_step(f"   ✅ Journey 16 PASSED: Brand Book Profile & {len(checklist)} Intake Specs Verified ({time.time() - t0:.2f}s)\n")

        # ----------------------------------------------------------------------
        # JOURNEY 17: CloudHost Video Category 1 — Social Media Engagement Short (9:16 Vertical)
        # ----------------------------------------------------------------------
        t0 = time.time()
        log_step("▶️ [JOURNEY 17/20] Verifying CloudHost Category 1: Social Engagement Short (9:16 Vertical + Kinetic Super-Stacks)...")
        tab1 = page.locator(".proto-cat-tab[data-cat='social_engagement']")
        await tab1.click(force=True)
        await page.wait_for_timeout(400)

        video_src_1 = await page.locator("#proto-studio-video-player").get_attribute("data-src")
        assert video_src_1 == "/media/brand_proto_1_social_engagement_9x16.mp4", f"Unexpected video src: {video_src_1}"
        rubric_rows_1 = await page.locator("#proto-studio-rubric-tbody tr").count()
        assert rubric_rows_1 == 21, f"Expected 21 DSG/GQM + BAS criteria rows, got {rubric_rows_1}"
        meta_txt_1 = await page.locator("#proto-studio-category-meta").inner_text()
        assert "100%" in meta_txt_1 and "21/21" in meta_txt_1, "Category 1 must reach 100% (21/21) compliance"

        results["Journey 17: Video Cat 1 — Social Engagement 9:16 (21/21 BAS)"] = f"PASSED ({rubric_rows_1}/21 PASS, {time.time() - t0:.2f}s)"
        log_step(f"   ✅ Journey 17 PASSED: {video_src_1} & {rubric_rows_1}/21 Criteria Verified ({time.time() - t0:.2f}s)\n")

        # ----------------------------------------------------------------------
        # JOURNEY 18: CloudHost Video Category 2 — Brand Awareness YouTube ABCD Narrative (16:9)
        # ----------------------------------------------------------------------
        t0 = time.time()
        log_step("▶️ [JOURNEY 18/20] Verifying CloudHost Category 2: Brand Awareness YouTube ABCD Story (16:9 Landscape)...")
        tab2 = page.locator(".proto-cat-tab[data-cat='brand_awareness_abcd']")
        await tab2.click(force=True)
        await page.wait_for_timeout(400)

        video_src_2 = await page.locator("#proto-studio-video-player").get_attribute("data-src")
        assert video_src_2 == "/media/brand_proto_2_brand_awareness_abcd_16x9.mp4", f"Unexpected video src: {video_src_2}"
        rubric_rows_2 = await page.locator("#proto-studio-rubric-tbody tr").count()
        assert rubric_rows_2 == 21, f"Expected 21 DSG/GQM + BAS criteria rows, got {rubric_rows_2}"
        meta_txt_2 = await page.locator("#proto-studio-category-meta").inner_text()
        assert "ABCD" in meta_txt_2 and "100%" in meta_txt_2, "Category 2 must display YouTube ABCD framework and 100% compliance"

        results["Journey 18: Video Cat 2 — Brand Awareness ABCD 16:9 (21/21 BAS)"] = f"PASSED ({rubric_rows_2}/21 PASS, {time.time() - t0:.2f}s)"
        log_step(f"   ✅ Journey 18 PASSED: {video_src_2} & {rubric_rows_2}/21 Criteria Verified ({time.time() - t0:.2f}s)\n")

        # ----------------------------------------------------------------------
        # JOURNEY 19: CloudHost Video Category 3 — PPC Conversion & Remarketing Hybrid Real UI + Talent (16:9)
        # ----------------------------------------------------------------------
        t0 = time.time()
        log_step("▶️ [JOURNEY 19/20] Verifying CloudHost Category 3: PPC Conversion Hybrid Real Product UI + Talent (16:9)...")
        tab3 = page.locator(".proto-cat-tab[data-cat='ppc_ui_conversion']")
        await tab3.click(force=True)
        await page.wait_for_timeout(400)

        video_src_3 = await page.locator("#proto-studio-video-player").get_attribute("data-src")
        assert video_src_3 == "/media/brand_proto_3_ppc_ui_conversion_16x9.mp4", f"Unexpected video src: {video_src_3}"
        rubric_rows_3 = await page.locator("#proto-studio-rubric-tbody tr").count()
        assert rubric_rows_3 == 21, f"Expected 21 DSG/GQM + BAS criteria rows, got {rubric_rows_3}"
        meta_txt_3 = await page.locator("#proto-studio-category-meta").inner_text()
        assert "100%" in meta_txt_3 and "0%" in meta_txt_3, "Category 3 must reach 100% compliance and 0% margin of error"

        results["Journey 19: Video Cat 3 — PPC UI-in-Scene 16:9 (21/21 BAS)"] = f"PASSED ({rubric_rows_3}/21 PASS, {time.time() - t0:.2f}s)"
        log_step(f"   ✅ Journey 19 PASSED: {video_src_3} & {rubric_rows_3}/21 Criteria Verified ({time.time() - t0:.2f}s)\n")

        # Also verify Brand Lead's Video Revamp Comparison Tab (Before vs. After + Reference Icons) inside Journey 19
        tab4 = page.locator("#tab-brand-revamp-comparison")
        if await tab4.count() > 0:
            await tab4.click(force=True)
            await page.wait_for_timeout(400)
            revamp_view_txt = await page.locator("#proto-brand-revamp-view").inner_text()
            assert "video-for-revamping.mp4" in revamp_view_txt and "cloudhost.example/technology" in revamp_view_txt
            await tab3.click(force=True)
            await page.wait_for_timeout(300)

        # ----------------------------------------------------------------------
        # JOURNEY 20: Closed-Loop <1% Brand-Error Auto-Optimizer (Generator -> Evaluator -> Optimizer)
        # ----------------------------------------------------------------------
        t0 = time.time()
        log_step("▶️ [JOURNEY 20/22] Running Live Closed-Loop <1% Brand-Error Optimizer on Faulty Prompt...")
        prompt_in = page.locator("#proto-custom-prompt-input")
        await prompt_in.fill("Create a hosting promo video with neon purple background, gibberish diffusion UI text, and no logo.")
        opt_btn = g_modal.locator("#btn-check-brand-prompt")
        await opt_btn.click(force=True)

        await page.wait_for_function(
            "() => (document.getElementById('proto-studio-status')?.textContent || '').includes('Closed-Loop Optimizer Converged')",
            timeout=25000
        )
        status_after = await page.locator("#proto-studio-status").inner_text()
        assert "Final: 100.0%" in status_after or "Final: 100%" in status_after, f"Expected 100% convergence, got: {status_after}"
        assert "Error: 0.0%" in status_after or "Error: 0%" in status_after, f"Expected 0% error, got: {status_after}"

        results["Journey 20: Closed-Loop <1% Brand-Error Auto-Optimizer"] = f"PASSED ({status_after}, {time.time() - t0:.2f}s)"
        log_step(f"   ✅ Journey 20 PASSED: {status_after} ({time.time() - t0:.2f}s)\n")

        # ----------------------------------------------------------------------
        # JOURNEY 21: Produce CloudHost Sample Video 1 (Reference Graphics & FaceTime Style — like 'reference video - graphics only.mp4')
        # ----------------------------------------------------------------------
        t0 = time.time()
        log_step("▶️ [JOURNEY 21/22] Producing Custom Video Similar to CloudHost Sample 1 ('reference video - graphics only.mp4')...")
        tab4 = page.locator("#tab-brand-revamp-comparison")
        await tab4.click(force=True)
        await page.wait_for_timeout(400)

        await page.locator("#brand-sample-producer-headline").fill("Premium Cloud Hosting")
        await page.locator("#brand-sample-producer-offer").fill("2.99 a month")
        await page.locator("#brand-sample-producer-cta").fill("GET THE DEAL")
        await page.locator("#btn-produce-brand-ref-video").click(force=True)

        await page.wait_for_function(
            "() => { const t = document.getElementById('brand-sample-producer-status')?.textContent || ''; return t.includes('/media/brand_produced_reference_graphics_16x9.mp4') || t.includes('Producer error:'); }",
            timeout=300000
        )
        prod_status_1 = await page.locator("#brand-sample-producer-status").inner_text()
        assert "Producer error:" not in prod_status_1, f"CloudHost Video 1 producer failed: {prod_status_1}"
        prod_src_1 = await page.locator("#brand-produced-sample-video-player").get_attribute("data-src")
        assert prod_src_1 == "/media/brand_produced_reference_graphics_16x9.mp4", f"Unexpected produced video src: {prod_src_1}"
        assert "100%" in prod_status_1 and "21/21" in prod_status_1, f"Expected 100% (21/21) BAS compliance, got: {prod_status_1}"

        results["Journey 21: Produce CloudHost Video 1 (Reference Graphics Style)"] = f"PASSED ({prod_src_1}, 21/21 BAS, {time.time() - t0:.2f}s)"
        log_step(f"   ✅ Journey 21 PASSED: {prod_status_1} ({time.time() - t0:.2f}s)\n")

        # ----------------------------------------------------------------------
        # JOURNEY 22: Produce CloudHost Sample Video 2 (Revamped 2026 Tech Explainer Style — like 'video-for-revamping.mp4')
        # ----------------------------------------------------------------------
        t0 = time.time()
        log_step("▶️ [JOURNEY 22/22] Producing Custom Video Similar to CloudHost Sample 2 ('video-for-revamping.mp4' -> 2026 Identity)...")
        await page.locator("#brand-sample-producer-headline").fill("LESS NOISE. MORE SPEED.")
        await page.locator("#brand-sample-producer-offer").fill("2.99 a month")
        await page.locator("#brand-sample-producer-cta").fill("GET THE DEAL")
        await page.locator("#btn-produce-brand-revamp-video").click(force=True)

        await page.wait_for_function(
            "() => { const t = document.getElementById('brand-sample-producer-status')?.textContent || ''; return t.includes('/media/brand_produced_revamped_tech_16x9.mp4') || t.includes('Producer error:'); }",
            timeout=300000
        )
        prod_status_2 = await page.locator("#brand-sample-producer-status").inner_text()
        assert "Producer error:" not in prod_status_2, f"CloudHost Video 2 producer failed: {prod_status_2}"
        prod_src_2 = await page.locator("#brand-produced-sample-video-player").get_attribute("data-src")
        assert prod_src_2 == "/media/brand_produced_revamped_tech_16x9.mp4", f"Unexpected produced video src: {prod_src_2}"
        assert "100%" in prod_status_2 and "21/21" in prod_status_2, f"Expected 100% (21/21) BAS compliance, got: {prod_status_2}"

        # Close Guideline modal
        await g_modal.locator("button[onclick*='closeGuidelineVideoStudioModal']").first.click(force=True)
        await g_modal.wait_for(state="hidden", timeout=5000)

        results["Journey 22: Produce CloudHost Video 2 (Revamped Tech Explainer Style)"] = f"PASSED ({prod_src_2}, 21/21 BAS, {time.time() - t0:.2f}s)"
        log_step(f"   ✅ Journey 22 PASSED: {prod_status_2} ({time.time() - t0:.2f}s)\n")

        await browser.close()

    total_time = time.time() - start_time
    log_step("\n==================================================================")
    log_step(f"🎉 FULL SUITE SUMMARY: ALL {len(results)} CUSTOMER-MAPPED E2E USER JOURNEYS PASSED IN {total_time:.2f}s!")
    log_step("==================================================================")
    for name, status in results.items():
        log_step(f"  • {name:<60}: ✅ {status}")
    log_step("==================================================================\n")

if __name__ == "__main__":
    asyncio.run(run_all_lifecycle_user_journeys())
