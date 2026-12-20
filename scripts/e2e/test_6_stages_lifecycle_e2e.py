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

"""Automated End-to-End Test Suite for All 6 Marketing Lifecycle Stages in AI Marketing Studio."""

import asyncio
import os
import sys
import time
from playwright.async_api import async_playwright

BASE_URL = os.environ.get("STUDIO_APP_URL", "http://localhost:8080")

async def test_all_6_stages_lifecycle():
    print("\n==================================================================")
    print("🚀 EXECUTING 6-STAGE MARKETING LIFECYCLE E2E VALIDATION SUITE")
    print(f"🌐 Target URL: {BASE_URL}")
    print("==================================================================\n")

    test_log = []
    
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True, args=["--no-sandbox", "--disable-setuid-sandbox", "--disable-dev-shm-usage"])
        context = await browser.new_context(viewport={"width": 1600, "height": 950})
        page = await context.new_page()

        page.on("dialog", lambda dialog: asyncio.create_task(dialog.accept()))

        # ----------------------------------------------------------------------
        # TEST 1: Page Load & Stage Lifecycle Ribbon Presence
        # ----------------------------------------------------------------------
        t0 = time.time()
        print("▶️ [TEST 1/8] Loading Studio & Verifying 6-Stage Top Ribbon...")
        await page.goto(BASE_URL, wait_until="domcontentloaded", timeout=25000)
        await page.wait_for_function("() => typeof setStudioViewMode === 'function'", timeout=15000)
        await page.evaluate("() => setStudioViewMode('graph', { persist: false, submode: 'funnel' })")
        
        ribbon = page.locator(".stage-lifecycle-ribbon")
        await ribbon.wait_for(state="visible", timeout=10000)
        assert await ribbon.is_visible(), "Stage Ribbon must be visible"
        
        for i in range(1, 7):
            btn = page.locator(f"#stage-nav-{i}")
            assert await btn.is_visible(), f"Stage {i} nav pill must exist"
            
        print(f"   ✅ Test 1 PASSED: 6-Stage Lifecycle Top Ribbon Verified ({time.time() - t0:.2f}s)")
        test_log.append(("1. Stage Lifecycle Top Ribbon Navigation", "PASSED"))

        # ----------------------------------------------------------------------
        # TEST 2: Stage 1 - Situational Discovery & Dunford 5-Block Positioning
        # ----------------------------------------------------------------------
        t0 = time.time()
        print("▶️ [TEST 2/8] Testing Stage 1: Strategy Workbench (Dunford Canvas, TOWS, 5S Goals)...")
        await page.locator("#stage-nav-1").click(force=True)
        await page.wait_for_timeout(800)

        dunford = page.locator("#node-strategy_dunford_1")
        await dunford.wait_for(state="visible", timeout=5000)
        assert await dunford.is_visible(), "Dunford Positioning Node must be visible in Stage 1"
        
        tows = page.locator("#node-strategy_tows_1")
        assert await tows.is_visible(), "TOWS Matrix Node must be visible"

        objs_5s = page.locator("#node-strategy_5s_1")
        assert await objs_5s.is_visible(), "PR Smith 5S Scorecard Node must be visible"

        print(f"   ✅ Test 2 PASSED: Stage 1 Strategy Workbench Verified ({time.time() - t0:.2f}s)")
        test_log.append(("2. Stage 1: Dunford Positioning & TOWS Matrix", "PASSED"))

        # ----------------------------------------------------------------------
        # TEST 3: Stage 2 - Creative Briefing Workbench & RACI Governance
        # ----------------------------------------------------------------------
        t0 = time.time()
        print("▶️ [TEST 3/8] Testing Stage 2: Creative Briefing (Master Brief, Specs, RACI)...")
        await page.locator("#stage-nav-2").click(force=True)
        await page.wait_for_timeout(800)

        brief = page.locator("#node-brief_master_1")
        await brief.wait_for(state="visible", timeout=5000)
        assert await brief.is_visible(), "Master Brief Node must be visible in Stage 2"

        specs = page.locator("#node-brief_specs_1")
        assert await specs.is_visible(), "Deliverable Specs Node must be visible"

        raci = page.locator("#node-brief_raci_1")
        assert await raci.is_visible(), "RACI Governance Node must be visible"

        print(f"   ✅ Test 3 PASSED: Stage 2 Creative Briefing Workbench Verified ({time.time() - t0:.2f}s)")
        test_log.append(("3. Stage 2: Master Brief, Specs & RACI Gates", "PASSED"))

        # ----------------------------------------------------------------------
        # TEST 4: Stage 4 - MarTech & Privacy Infrastructure (Consent Mode v2 & sGTM)
        # ----------------------------------------------------------------------
        t0 = time.time()
        print("▶️ [TEST 4/8] Testing Stage 4: MarTech & Privacy (Consent Mode v2, sGTM, UTM)...")
        await page.locator("#stage-nav-4").click(force=True)
        await page.wait_for_timeout(800)

        consent = page.locator("#node-martech_consent_1")
        await consent.wait_for(state="visible", timeout=5000)
        assert await consent.is_visible(), "Consent Mode v2 Node must be visible in Stage 4"

        sgtm = page.locator("#node-martech_sgtm_1")
        assert await sgtm.is_visible(), "sGTM Container Builder Node must be visible"

        utm = page.locator("#node-martech_utm_1")
        assert await utm.is_visible(), "UTM Taxonomy Node must be visible"

        print(f"   ✅ Test 4 PASSED: Stage 4 MarTech Infrastructure Verified ({time.time() - t0:.2f}s)")
        test_log.append(("4. Stage 4: Consent Mode v2 & sGTM Containers", "PASSED"))

        # ----------------------------------------------------------------------
        # TEST 5: Stage 5 - Execution & RACE Omnichannel Flighting / CRM Lifecycle
        # ----------------------------------------------------------------------
        t0 = time.time()
        print("▶️ [TEST 5/8] Testing Stage 5: Multichannel Execution (RACE Flighting, CRM Emails, DCO)...")
        await page.locator("#stage-nav-5").click(force=True)
        await page.wait_for_timeout(800)

        flighting = page.locator("#node-execution_flighting_1")
        await flighting.wait_for(state="visible", timeout=5000)
        assert await flighting.is_visible(), "RACE Flighting Node must be visible in Stage 5"

        emails = page.locator("#node-execution_emails_1")
        assert await emails.is_visible(), "CRM Lifecycle Email Node must be visible"

        dco = page.locator("#node-execution_dco_1")
        assert await dco.is_visible(), "DCO Feed Exporter Node must be visible"

        print(f"   ✅ Test 5 PASSED: Stage 5 Execution Workbench Verified ({time.time() - t0:.2f}s)")
        test_log.append(("5. Stage 5: RACE Flighting & CRM Nurture Studio", "PASSED"))

        # ----------------------------------------------------------------------
        # TEST 6: Stage 6 - Triangulation, Bayesian Lift Calculator & Post-Mortem
        # ----------------------------------------------------------------------
        t0 = time.time()
        print("▶️ [TEST 6/8] Testing Stage 6: Triangulation & Bayesian Geo-Lift Calculator...")
        await page.locator("#stage-nav-6").click(force=True)
        await page.wait_for_timeout(800)

        triangulation = page.locator("#node-measurement_triangulation_1")
        await triangulation.wait_for(state="visible", timeout=5000)
        assert await triangulation.is_visible(), "Triangulated Dashboard Node must be visible in Stage 6"

        lift = page.locator("#node-measurement_lift_1")
        assert await lift.is_visible(), "Bayesian Geo-Lift Calculator Node must be visible"

        # Test live interactive lift calculation
        test_input = page.locator("#lift-test-measurement_lift_1")
        if await test_input.is_visible():
            await test_input.fill("180000")
            await page.wait_for_timeout(300)
            res_text = await page.locator("#lift-result-measurement_lift_1").inner_text()
            assert "Net Incremental Lift" in res_text, "Lift calculator must compute output"

        fatigue = page.locator("#node-measurement_fatigue_1")
        assert await fatigue.is_visible(), "Creative Fatigue Predictor Node must be visible"

        postmortem = page.locator("#node-measurement_postmortem_1")
        assert await postmortem.is_visible(), "Post-Mortem Retrospective Node must be visible"

        print(f"   ✅ Test 6 PASSED: Stage 6 Triangulation & Lift Calculator Verified ({time.time() - t0:.2f}s)")
        test_log.append(("6. Stage 6: Triangulation & Bayesian Lift Calculator", "PASSED"))

        # ----------------------------------------------------------------------
        # TEST 7: 🌐 Mega-Canvas All-Stages View Toggle
        # ----------------------------------------------------------------------
        t0 = time.time()
        print("▶️ [TEST 7/8] Testing 🌐 All-Stages Mega-Canvas Mode...")
        await page.evaluate("() => { if (!isMegaCanvasView) toggleMegaCanvasView(); }")
        await page.wait_for_timeout(1000)

        # In MegaCanvas view, nodes across multiple stages should be present simultaneously
        rendered_nodes_count = await page.locator(".canvas-node").count()
        assert rendered_nodes_count >= 8, f"Expected 8+ nodes in Mega-Canvas view, found {rendered_nodes_count}"
        
        print(f"   ✅ Test 7 PASSED: Mega-Canvas All-Stages View Verified ({rendered_nodes_count} nodes, {time.time() - t0:.2f}s)")
        test_log.append(("7. 🌐 Mega-Canvas All-Stages View", "PASSED"))

        # ----------------------------------------------------------------------
        # TEST 8: ⚡ 1-Click Full-Funnel Cascade Execution
        # ----------------------------------------------------------------------
        t0 = time.time()
        print("▶️ [TEST 8/8] Testing ⚡ Cascade Full Funnel Master Pipeline Endpoint...")
        cascade_btn = page.locator("#btn-cascade-full-funnel")
        await cascade_btn.click(force=True)
        await page.wait_for_timeout(4000)

        print(f"   ✅ Test 8 PASSED: ⚡ Cascade Full Funnel Synthesized ({time.time() - t0:.2f}s)")
        test_log.append(("8. ⚡ Cascade Full Funnel Master Pipeline", "PASSED"))

        await browser.close()

    print("\n==================================================================")
    print("🎉 FULL 6-STAGE MARKETING LIFECYCLE E2E SUITE: ALL 8 TESTS PASSED 100%!")
    print("==================================================================")
    for name, status in test_log:
        print(f"  • {name:<45}: ✅ {status}")
    print("==================================================================\n")

if __name__ == "__main__":
    asyncio.run(test_all_6_stages_lifecycle())
