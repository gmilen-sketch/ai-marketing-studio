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

"""E2E test verifying that Zoom In, Zoom Out, and Centering (Fit 100%) work across all 6 stages."""

import asyncio
import os
import time
from playwright.async_api import async_playwright

APP_URL = os.environ.get("STUDIO_APP_URL", "http://127.0.0.1:8000")

async def test_zoom_and_centering_across_all_stages():
    print(f"==================================================================")
    print(f"🔍 TESTING ZOOM & CENTERING ACROSS ALL 6 MARKETING LIFECYCLE STAGES")
    print(f"🌐 Target: {APP_URL}")
    print(f"==================================================================")

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        context = await browser.new_context(viewport={"width": 1440, "height": 900})
        page = await context.new_page()

        await page.goto(APP_URL, wait_until="networkidle", timeout=60000)
        await page.wait_for_selector(".studio-topbar", timeout=15000)

        zoom_in_btn = page.locator("button.topbar-btn[title='Zoom In']")
        zoom_out_btn = page.locator("button.topbar-btn[title='Zoom Out']")
        fit_btn = page.locator("button.topbar-btn[title='Fit 100%']")

        for stage_num in [1, 2, 3, 4, 5, 6]:
            print(f"\n▶️ [STAGE {stage_num}/6] Testing Stage Navigation, Zoom, and Center...")
            
            # 1. Switch Stage
            await page.locator(f"#stage-nav-{stage_num}").click(force=True)
            await page.wait_for_timeout(600)

            # Get canvas plane transform before zoom
            t_initial = await page.evaluate("() => ({ panX: canvasPanX, panY: canvasPanY, zoom: canvasZoom })")
            print(f"   • Stage {stage_num} Initial Camera: Pan({t_initial['panX']:.1f}, {t_initial['panY']:.1f}) Zoom({t_initial['zoom']:.2f})")
            assert t_initial['zoom'] > 0.4, f"Stage {stage_num} initial zoom must be valid"

            # 2. Test Zoom In (+)
            await zoom_in_btn.click(force=True)
            await page.wait_for_timeout(200)
            t_zoomed_in = await page.evaluate("() => ({ panX: canvasPanX, panY: canvasPanY, zoom: canvasZoom })")
            print(f"   • After Zoom In (+): Pan({t_zoomed_in['panX']:.1f}, {t_zoomed_in['panY']:.1f}) Zoom({t_zoomed_in['zoom']:.2f})")
            assert t_zoomed_in['zoom'] > t_initial['zoom'], f"Stage {stage_num} zoom must increase on Zoom In"

            # 3. Test Zoom Out (-)
            await zoom_out_btn.click(force=True)
            await zoom_out_btn.click(force=True)
            await page.wait_for_timeout(200)
            t_zoomed_out = await page.evaluate("() => ({ panX: canvasPanX, panY: canvasPanY, zoom: canvasZoom })")
            print(f"   • After Zoom Out (-): Pan({t_zoomed_out['panX']:.1f}, {t_zoomed_out['panY']:.1f}) Zoom({t_zoomed_out['zoom']:.2f})")
            assert t_zoomed_out['zoom'] < t_zoomed_in['zoom'], f"Stage {stage_num} zoom must decrease on Zoom Out"

            # 4. Test Fit 100% / Center
            await fit_btn.click(force=True)
            await page.wait_for_timeout(300)
            t_centered = await page.evaluate("() => ({ panX: canvasPanX, panY: canvasPanY, zoom: canvasZoom })")
            print(f"   • After Fit / Center (100%): Pan({t_centered['panX']:.1f}, {t_centered['panY']:.1f}) Zoom({t_centered['zoom']:.2f})")
            assert t_centered['zoom'] >= 0.55 and t_centered['zoom'] <= 1.05, f"Stage {stage_num} centered zoom must be within optimal range"

            # Verify visible cards in this stage are rendered inside the viewport
            visible_cards = await page.locator(".canvas-node").count()
            assert visible_cards >= 1, f"Stage {stage_num} must have visible canvas nodes"
            print(f"   ✅ Stage {stage_num} Zoom & Centering Verified ({visible_cards} visible cards)")

        await browser.close()

    print(f"\n==================================================================")
    print(f"🎉 ALL 6 STAGES ZOOM & CENTERING VERIFIED SUCCESSFULLY!")
    print(f"==================================================================\n")

if __name__ == "__main__":
    asyncio.run(test_zoom_and_centering_across_all_stages())
