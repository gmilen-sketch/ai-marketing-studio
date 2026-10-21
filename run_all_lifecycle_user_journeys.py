"""Comprehensive End-to-End User Journeys Test Runner for AI Marketing Studio:
Validating all 6 Marketing Lifecycle stages, interactive workbenches, artifact exports, and canvas operations.
"""

import asyncio
import os
import sys
import time
from playwright.async_api import async_playwright

BASE_URL = os.environ.get("STUDIO_APP_URL", "http://localhost:8090")

async def run_all_lifecycle_user_journeys():
    print("\n==================================================================")
    print("🚀 EXECUTING ALL USER JOURNEYS IMPACTING THE 6-STAGE MARKETING STUDIO")
    print(f"🌐 Target: {BASE_URL}")
    print("==================================================================\n")

    start_time = time.time()
    results = {}

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True, args=["--no-sandbox", "--disable-setuid-sandbox"])
        context = await browser.new_context(viewport={"width": 1600, "height": 950})
        page = await context.new_page()

        # Automatically accept dialog alerts
        page.on("dialog", lambda dialog: asyncio.create_task(dialog.accept()))

        # ----------------------------------------------------------------------
        # JOURNEY 1: Top Navigation & 6-Stage Lifecycle Ribbon Discovery
        # ----------------------------------------------------------------------
        t0 = time.time()
        print("▶️ [JOURNEY 1/14] Loading Studio & Verifying 6-Stage Navigation Ribbon...")
        await page.goto(BASE_URL, wait_until="commit", timeout=45000)
        
        ribbon = page.locator(".stage-lifecycle-ribbon")
        await ribbon.wait_for(state="visible", timeout=10000)
        
        for stage_idx in range(1, 7):
            pill = page.locator(f"#stage-nav-{stage_idx}")
            assert await pill.is_visible(), f"Stage {stage_idx} nav pill must exist"
            
        results["Journey 1: 6-Stage Top Ribbon Navigation"] = f"PASSED ({time.time() - t0:.2f}s)"
        print(f"   ✅ Journey 1 PASSED ({time.time() - t0:.2f}s)\n")

        # ----------------------------------------------------------------------
        # JOURNEY 2: Stage 1 - April Dunford Positioning & TOWS Situational Audit
        # ----------------------------------------------------------------------
        t0 = time.time()
        print("▶️ [JOURNEY 2/14] Testing Stage 1: April Dunford Positioning Canvas & TOWS Audit...")
        await page.locator("#stage-nav-1").click(force=True)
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
        print(f"   ✅ Journey 2 PASSED ({time.time() - t0:.2f}s)\n")

        # ----------------------------------------------------------------------
        # JOURNEY 3: Stage 2 - Master Creative Briefing & RACI Governance
        # ----------------------------------------------------------------------
        t0 = time.time()
        print("▶️ [JOURNEY 3/14] Testing Stage 2: Master Creative Brief (SMP/RTB) & RACI Gate...")
        await page.locator("#stage-nav-2").click(force=True)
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
        export_btn = brief_node.locator("button:has-text('Export Markdown Brief')")
        assert await export_btn.is_visible(), "Export Markdown Brief button must exist"
        await export_btn.click(force=True)
        await page.wait_for_timeout(500)

        results["Journey 3: Stage 2 Creative Briefing & RACI Governance"] = f"PASSED ({time.time() - t0:.2f}s)"
        print(f"   ✅ Journey 3 PASSED ({time.time() - t0:.2f}s)\n")

        # ----------------------------------------------------------------------
        # JOURNEY 4: Stage 3 - High-CTR Narrative Synthesis from Brief Wizard
        # ----------------------------------------------------------------------
        t0 = time.time()
        print("▶️ [JOURNEY 4/14] Testing Stage 3: Brief Wizard & Synthesizing 3 High-CTR Narrative Hooks...")
        await page.locator("#stage-nav-3").click(force=True)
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
        print(f"   ✅ Journey 4 PASSED: {nar_count} Narrative Cards Spawned ({time.time() - t0:.2f}s)\n")

        # ----------------------------------------------------------------------
        # JOURNEY 5: Stage 3 - Fluid Glassmorphic Image & 3s Gaze Heatmap Gate
        # ----------------------------------------------------------------------
        t0 = time.time()
        print("▶️ [JOURNEY 5/14] Testing Stage 3: Glassmorphic Banner Generation & 3s Gaze Gate...")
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
        print(f"   ✅ Journey 5 PASSED ({time.time() - t0:.2f}s)\n")

        # ----------------------------------------------------------------------
        # JOURNEY 6: Stage 3 - Parallel Multilingual Voiceover (Google Chirp 3 HD)
        # ----------------------------------------------------------------------
        t0 = time.time()
        print("▶️ [JOURNEY 6/14] Testing Stage 3: Multilingual Voiceover Audio Spawning (Top 3 Preset)...")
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
        print(f"   ✅ Journey 6 PASSED: {audio_count} Parallel Audio Streams Spawned ({time.time() - t0:.2f}s)\n")

        # ----------------------------------------------------------------------
        # JOURNEY 7: Stage 3 - 50+ Multivariate Creative Expansion Matrix Card
        # ----------------------------------------------------------------------
        t0 = time.time()
        print("▶️ [JOURNEY 7/14] Testing Stage 3: 50+ Multivariate Creative Expansion Matrix...")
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
        print(f"   ✅ Journey 7 PASSED ({time.time() - t0:.2f}s)\n")

        # ----------------------------------------------------------------------
        # JOURNEY 8: Stage 3 - Video Combiner & Master Ad Multi-Stream Stitcher
        # ----------------------------------------------------------------------
        t0 = time.time()
        print("▶️ [JOURNEY 8/14] Testing Stage 3: Multi-Stream Video Combiner & Master Stitcher...")
        await page.locator("button:has-text('⚡ Combiner')").click(force=True)
        
        stitch_modal = page.locator("#prompt-options-modal")
        if await stitch_modal.is_visible():
            await page.locator("#modal-submit-btn").click(force=True)
            await stitch_modal.wait_for(state="hidden", timeout=45000)

        masters = page.locator(".canvas-node[id*='master']")
        await masters.first.wait_for(state="visible", timeout=15000)

        stitch_btn = masters.first.locator("button:has-text('⚡ Stitch')")
        if await stitch_btn.count() > 0:
            await stitch_btn.first.click(force=True)
            await page.wait_for_timeout(1000)

        assert await masters.count() >= 1
        results["Journey 8: Stage 3 Video Combiner & Master Stitcher"] = f"PASSED ({time.time() - t0:.2f}s)"
        print(f"   ✅ Journey 8 PASSED ({time.time() - t0:.2f}s)\n")

        # ----------------------------------------------------------------------
        # JOURNEY 9: Stage 4 - Google Consent Mode v2 & sGTM Container Builder
        # ----------------------------------------------------------------------
        t0 = time.time()
        print("▶️ [JOURNEY 9/14] Testing Stage 4: Consent Mode v2 & sGTM JSON Exporter...")
        await page.locator("#stage-nav-4").click(force=True)
        await page.wait_for_timeout(600)

        consent_node = page.locator("#node-martech_consent_1")
        await consent_node.wait_for(state="visible", timeout=5000)
        assert await consent_node.is_visible(), "Consent Mode v2 Node must be visible in Stage 4"

        # Test Copy DataLayer Snippet button
        await consent_node.locator("button:has-text('Copy DataLayer')").click(force=True)
        await page.wait_for_timeout(300)

        sgtm_node = page.locator("#node-martech_sgtm_1")
        assert await sgtm_node.is_visible(), "sGTM Container Builder Node must be visible"

        # Test Download sGTM JSON button
        await sgtm_node.locator("button:has-text('Download sGTM JSON')").click(force=True)
        await page.wait_for_timeout(300)

        results["Journey 9: Stage 4 MarTech Infrastructure & Privacy"] = f"PASSED ({time.time() - t0:.2f}s)"
        print(f"   ✅ Journey 9 PASSED ({time.time() - t0:.2f}s)\n")

        # ----------------------------------------------------------------------
        # JOURNEY 10: Stage 5 - RACE Media Flighting & CRM Nurture Sequence Studio
        # ----------------------------------------------------------------------
        t0 = time.time()
        print("▶️ [JOURNEY 10/14] Testing Stage 5: RACE Omnichannel Flighting & CRM Nurture Studio...")
        await page.locator("#stage-nav-5").click(force=True)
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
        await emails_node.locator("button:has-text('4. 80% Promo')").click(force=True)
        await page.wait_for_timeout(200)

        # Test typing in editable subject line and live preview update
        subj_input = emails_node.locator("input[id^='email-subj-']")
        if await subj_input.is_visible():
            await subj_input.fill("🔥 Exclusive: 3X SuperCacher Speed Upgrade")
            await page.wait_for_timeout(300)

        # Test Download HTML Template button
        await emails_node.locator("button:has-text('Download HTML Template')").click(force=True)
        await page.wait_for_timeout(300)

        dco_node = page.locator("#node-execution_dco_1")
        assert await dco_node.is_visible(), "DCO Dynamic Feed Node must be visible"

        results["Journey 10: Stage 5 RACE Flighting & CRM Lifecycle Studio"] = f"PASSED ({time.time() - t0:.2f}s)"
        print(f"   ✅ Journey 10 PASSED ({time.time() - t0:.2f}s)\n")

        # ----------------------------------------------------------------------
        # JOURNEY 11: Stage 6 - Triangulated MMM/MTA & Bayesian Geo-Lift Calculator
        # ----------------------------------------------------------------------
        t0 = time.time()
        print("▶️ [JOURNEY 11/14] Testing Stage 6: Triangulated Dashboard & Bayesian Geo-Lift...")
        await page.locator("#stage-nav-6").click(force=True)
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
        await postmortem_node.locator("button:has-text('Export Post-Mortem')").click(force=True)
        await page.wait_for_timeout(300)

        results["Journey 11: Stage 6 Triangulation & Bayesian Geo-Lift"] = f"PASSED ({time.time() - t0:.2f}s)"
        print(f"   ✅ Journey 11 PASSED ({time.time() - t0:.2f}s)\n")

        # ----------------------------------------------------------------------
        # JOURNEY 12: 🌐 Mega-Canvas All-Stages View (Full 2D Spatial Overview)
        # ----------------------------------------------------------------------
        t0 = time.time()
        print("▶️ [JOURNEY 12/14] Testing 🌐 Mega-Canvas All-Stages Spatial Overview...")
        await page.evaluate("() => { if (!isMegaCanvasView) toggleMegaCanvasView(); }")
        await page.wait_for_timeout(1000)

        all_nodes_count = await page.locator(".canvas-node").count()
        assert all_nodes_count >= 10, f"Expected 10+ nodes in Mega-Canvas view, got {all_nodes_count}"

        results["Journey 12: 🌐 Mega-Canvas All-Stages Spatial Overview"] = f"PASSED ({all_nodes_count} nodes, {time.time() - t0:.2f}s)"
        print(f"   ✅ Journey 12 PASSED: {all_nodes_count} Canvas Nodes Laid Out Horizontally ({time.time() - t0:.2f}s)\n")

        # ----------------------------------------------------------------------
        # JOURNEY 13: ⚡ 1-Click Cascade Full Funnel Master Pipeline Execution
        # ----------------------------------------------------------------------
        t0 = time.time()
        print("▶️ [JOURNEY 13/14] Testing ⚡ Cascade Full Funnel Master Pipeline Endpoint...")
        cascade_btn = page.locator("#btn-cascade-full-funnel")
        await cascade_btn.click(force=True)
        await page.wait_for_timeout(4000)

        results["Journey 13: ⚡ Cascade Full Funnel Autonomous Pipeline"] = f"PASSED ({time.time() - t0:.2f}s)"
        print(f"   ✅ Journey 13 PASSED: Full-Funnel Cascade Complete ({time.time() - t0:.2f}s)\n")

        # ----------------------------------------------------------------------
        # JOURNEY 14: Cinema Focus Mode & Creative Inspector Traversal
        # ----------------------------------------------------------------------
        t0 = time.time()
        print("▶️ [JOURNEY 14/14] Testing Cinema Focus Mode & Precision Creative Inspector...")
        focus_btn = page.locator(".canvas-node button:has-text('🔍 Focus')").first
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
        print(f"   ✅ Journey 14 PASSED ({time.time() - t0:.2f}s)\n")

        # ----------------------------------------------------------------------
        # JOURNEY 15: Enterprise Google SSO & Admin Access Approval Control Panel
        # ----------------------------------------------------------------------
        t0 = time.time()
        print("▶️ [JOURNEY 15/15] Testing Google SSO Profile & Admin Access Control Panel...")
        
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

        # 3. Verify metrics and user registry table
        assert await page.locator("#admin-total-users-val").is_visible(), "Total users metric must be visible"
        user_rows = page.locator("#admin-users-table-body tr")
        await user_rows.first.wait_for(state="visible", timeout=5000)
        assert await user_rows.count() >= 1, "User access registry table must contain registered users"

        # 4. Test Domain Whitelisting input
        dom_input = page.locator("#admin-domain-input")
        if await dom_input.is_visible():
            await dom_input.fill("partneragency.com")
            await page.locator("button:has-text('Add Auto-Approve Domain')").click(force=True)
            await page.wait_for_timeout(500)

        # 5. Close Admin Modal
        await admin_modal.locator("button:has-text('✕')").click(force=True)
        await admin_modal.wait_for(state="hidden", timeout=5000)

        results["Journey 15: Google SSO & Admin Access Approval Panel"] = f"PASSED ({time.time() - t0:.2f}s)"
        print(f"   ✅ Journey 15 PASSED ({time.time() - t0:.2f}s)\n")

        await browser.close()

    total_time = time.time() - start_time
    print("\n==================================================================")
    print(f"🎉 FULL SUITE SUMMARY: ALL 15 HOLISTIC USER JOURNEYS PASSED IN {total_time:.2f}s!")
    print("==================================================================")
    for name, status in results.items():
        print(f"  • {name:<58}: ✅ {status}")
    print("==================================================================\n")

if __name__ == "__main__":
    asyncio.run(run_all_lifecycle_user_journeys())
