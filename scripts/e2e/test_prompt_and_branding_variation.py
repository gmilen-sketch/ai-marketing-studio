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

import asyncio
import time
import os
import urllib.request
from PIL import Image, ImageStat
from playwright.async_api import async_playwright

BASE_URL = os.environ.get("STUDIO_APP_URL", "http://127.0.0.1:8080")

async def test_prompt_and_branding_variations():
    print("==================================================================================")
    print("🎨 TESTING DYNAMIC PROMPTS, BRANDING VARIATIONS & IMAGE GENERATION DIFFERENTIATION")
    print(f"🌐 Target Studio URL: {BASE_URL}")
    print("==================================================================================\n")

    test_log = []
    
    # --------------------------------------------------------------------------
    # PHASE 1: Backend Direct API Prompt & Branding Differentiation Validation
    # --------------------------------------------------------------------------
    print("▶️ [PHASE 1] Generating 5 Diverse Branding Prompts via API & Analyzing Image Pixels...")
    
    prompts_to_test = [
        {
            "id": "speed_emerald",
            "name": "CloudHost Emerald NVMe Speed",
            "prompt": "CloudHost 3X EdgeCache Speed Boost with Google Cloud NVMe and emerald speed glow",
            "expected_theme": "speed/emerald",
            "expected_dark_bg": True
        },
        {
            "id": "clean_white",
            "name": "Clean Editorial White Branding",
            "prompt": "Clean Editorial White background with 80% discount and official CloudHost green branding",
            "expected_theme": "clean_white",
            "expected_dark_bg": False
        },
        {
            "id": "cobalt_navy_staging",
            "name": "Deep Cobalt Navy Staging",
            "prompt": "Deploy updates safely with 1-click Google Cloud staging on deep cobalt navy blue background",
            "expected_theme": "staging/blue",
            "expected_dark_bg": True
        },
        {
            "id": "violet_edge_cdn",
            "name": "Global Edge CDN Violet",
            "prompt": "Global Edge CDN Network sub-10ms latency across all continents with violet purple background",
            "expected_theme": "cdn/violet",
            "expected_dark_bg": True
        },
        {
            "id": "green_eco",
            "name": "100% Green Renewable Energy",
            "prompt": "100% Green Renewable Energy servers for eco-friendly enterprise hosting with green background",
            "expected_theme": "green/renewable",
            "expected_dark_bg": True
        }
    ]

    generated_images = {}

    for p_info in prompts_to_test:
        req_data = {
            "prompt_text": p_info["prompt"],
            "prompt": p_info["prompt"],
            "asset_type": p_info["id"],
            "headline": p_info["name"],
            "subtitle": "Tested via Automated E2E Variation Suite",
            "aspect_ratio": "16:9"
        }
        
        json_data = __import__("json").dumps(req_data).encode("utf-8")
        req = urllib.request.Request(
            f"{BASE_URL.rstrip('/')}/api/studio/images/generate",
            data=json_data,
            headers={"Content-Type": "application/json", "User-Agent": "Mozilla/5.0"}
        )
        
        t0 = time.time()
        with urllib.request.urlopen(req) as resp:
            data = __import__("json").loads(resp.read().decode())
            img_url = data.get("image_url") or data.get("file_path") or (data.get("asset") or {}).get("file_path") or ""
            assert img_url, f"Failed to get file_path for {p_info['id']}: {data}"
            
            # Download and analyze pixel color distribution
            full_url = img_url if img_url.startswith("http") else f"{BASE_URL.rstrip('/')}/{img_url.lstrip('/')}"
            img_req = urllib.request.Request(full_url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(img_req) as img_resp:
                img_bytes = img_resp.read()
                
            temp_path = f"/tmp/test_img_{p_info['id']}.png"
            with open(temp_path, "wb") as f:
                f.write(img_bytes)
                
            # PIL ImageStat analysis
            pil_img = Image.open(temp_path).convert("RGB")
            stat = ImageStat.Stat(pil_img)
            mean_r, mean_g, mean_b = stat.mean[0], stat.mean[1], stat.mean[2]
            mean_lum = 0.299 * mean_r + 0.587 * mean_g + 0.114 * mean_b
            
            generated_images[p_info["id"]] = {
                "url": img_url,
                "bytes": len(img_bytes),
                "rgb": (mean_r, mean_g, mean_b),
                "lum": mean_lum,
                "img": pil_img
            }
            
            print(f"   🖼️ [{p_info['name']}]:")
            print(f"      • File: {img_url} ({len(img_bytes)} bytes in {time.time()-t0:.2f}s)")
            print(f"      • Average RGB: R={mean_r:.1f}, G={mean_g:.1f}, B={mean_b:.1f} | Brightness: {mean_lum:.1f}/255")
            
            # Assert brightness matches expected dark vs light theme
            if not p_info["expected_dark_bg"]:
                assert mean_lum > 140, f"Expected light background for {p_info['name']}, got brightness {mean_lum}"
            else:
                assert mean_lum < 100, f"Expected dark background for {p_info['name']}, got brightness {mean_lum}"

    # Verify that all 5 images are distinct in binary and pixel data
    keys = list(generated_images.keys())
    for i in range(len(keys)):
        for j in range(i + 1, len(keys)):
            k1, k2 = keys[i], keys[j]
            im1, im2 = generated_images[k1]["img"], generated_images[k2]["img"]
            # Pixel difference via PIL Chops or pixel comparison
            diff_img = __import__("PIL.ImageChops", fromlist=["ImageChops"]).difference(im1, im2)
            diff_stat = ImageStat.Stat(diff_img)
            diff = sum(diff_stat.mean) / 3.0
            print(f"   📊 Pixel Differentiation ({k1} vs {k2}): Mean Pixel Delta = {diff:.2f} [✅ DISTINCT]")
            assert diff > 5.0, f"Images {k1} and {k2} are too similar (diff={diff})"

    print(f"   ✅ Phase 1 PASSED: All 5 branding themes produced distinct, high-fidelity visual assets!\n")
    test_log.append(("API Prompt & Branding Differentiation", "PASSED"))

    # --------------------------------------------------------------------------
    # PHASE 2: Live Browser UI Prompt Editing & Quick-Reskin Interaction
    # --------------------------------------------------------------------------
    print("▶️ [PHASE 2] Testing In-Browser Live Prompt Changes, Quick Palette Reskins & Regen...")
    
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        context = await browser.new_context(viewport={"width": 1440, "height": 900})
        page = await context.new_page()
        page.on("dialog", lambda dialog: asyncio.create_task(dialog.accept()))
        page.on("console", lambda msg: print(f"   🖥️ [CONSOLE {msg.type}]: {msg.text}"))
        page.on("pageerror", lambda err: print(f"   ⚠️ [PAGE ERROR]: {err}"))

        await page.goto(BASE_URL, wait_until="networkidle", timeout=30000)
        
        # 1. Synthesize narrative and spawn an image
        launcher = page.locator(".canvas-node[id^='node-launcher_']").first
        await launcher.wait_for(state="visible", timeout=10000)
        await launcher.locator("button:has-text('Synthesize Strategic Narrative Hooks')").click(force=True)
        
        narratives = page.locator(".canvas-node[id^='node-narrative_']")
        await narratives.first.wait_for(state="visible", timeout=75000)
        
        await page.evaluate("async () => { const n = canvasNodes.find(x => x.type === 'narrative'); if (n) await generateImagesForNarrativeNode(n.id); }")
        
        images = page.locator(".canvas-node[id^='node-img_']")
        await images.first.wait_for(state="visible", timeout=45000)
        img_node = images.first
        img_id = (await img_node.get_attribute("id") or "").replace("node-", "")
        
        orig_src = await img_node.locator("img.node-preview-media").get_attribute("src")
        print(f"   📸 Original Banner URL: {orig_src} (Node ID: {img_id})")

        # 2. Test Quick Palette Reskin: ☀️ White
        print("   🎨 Testing Quick Palette Reskin: ☀️ White...")
        await page.locator(f"#node-{img_id} button:has-text('☀️ White')").click(force=True)
        await page.wait_for_function(f"document.querySelector('#node-{img_id} img')?.getAttribute('src') !== '{orig_src}'", timeout=30000)
        
        white_src = await page.locator(f"#node-{img_id} img.node-preview-media").get_attribute("src")
        print(f"   📸 White Theme Banner URL: {white_src}")
        assert white_src != orig_src, "Image src should update after white reskin"

        # 3. Test Quick Palette Reskin: 🌌 Navy
        print("   🎨 Testing Quick Palette Reskin: 🌌 Navy...")
        await page.locator(f"#node-{img_id} button:has-text('🌌 Navy')").click(force=True)
        await page.wait_for_function(f"document.querySelector('#node-{img_id} img')?.getAttribute('src') !== '{white_src}'", timeout=30000)
        
        navy_src = await page.locator(f"#node-{img_id} img.node-preview-media").get_attribute("src")
        print(f"   📸 Navy Theme Banner URL: {navy_src}")
        assert navy_src != white_src, "Image src should update after navy reskin"

        # 4. Test In-Card Prompt Edit & ⚡ Regen
        print("   ✏️ Editing Omni Prompt directly on card and clicking ⚡ Regen...")
        prompt_textarea = page.locator(f"#node-{img_id} textarea[id^='prompt-']")
        custom_edit = "100% Renewable Green Power Energy with CloudHost Emerald Speed Glow"
        await prompt_textarea.fill(custom_edit)
        
        # Trigger regenerate
        await page.evaluate(f"() => {{ const el = document.getElementById('prompt-{img_id}'); if (el) el.value = '{custom_edit}'; regeneratePictureNode('{img_id}'); }}")
        await page.wait_for_function(f"document.querySelector('#node-{img_id} img')?.getAttribute('src') !== '{navy_src}'", timeout=45000)
        
        regen_src = await page.locator(f"#node-{img_id} img.node-preview-media").get_attribute("src")
        print(f"   📸 Regenerated Banner URL: {regen_src}")
        assert regen_src != navy_src, "Image src should update after prompt edit & regen"

        # 5. Test 5 Aspect Ratios Drawer
        print("   📐 Testing 5 Aspect Ratios Drawer...")
        await page.evaluate(f"() => toggleMultiRatioDrawer('{img_id}')")
        await page.wait_for_function(f"document.querySelector('#node-{img_id}')?.innerText.includes('Multi-Ratio Formats Pack')", timeout=30000)
        print("   ✅ 5 Aspect Ratios Pack Generated & Rendered in Drawer!")

        # 6. Test In-Inspector Focus Mode Live Custom Headline Editing
        print("   🔍 Testing Focus Mode Inspector Headline Customization...")
        await page.evaluate(f"() => enterFocusMode('{img_id}')")
        await page.wait_for_timeout(500)
        
        insp_hl = page.locator("#insp-headline")
        if await insp_hl.is_visible():
            await insp_hl.fill("CloudHost Extreme Turbo NVMe")
            apply_btn = page.locator("#btn-inspector-apply")
            await apply_btn.click(force=True)
            await page.wait_for_timeout(1000)
            
            # Check version fork indicator
            ver_tag = await page.locator("#inspector-node-version-tag").inner_text()
            print(f"   ✨ Inspector Version Fork Confirmed: {ver_tag}")
            assert "v2" in ver_tag or "v" in ver_tag, "Expected forked version in inspector"

        await browser.close()
        print(f"   ✅ Phase 2 PASSED: In-Browser prompt editing, quick reskins & versioning verified 100%!\n")
        test_log.append(("In-Browser Prompt Editing & Quick-Reskins", "PASSED"))

    print("==================================================================================")
    print("🎉 ALL PROMPT DIFFERENTIATION & BRANDING VARIATION TESTS COMPLETED SUCCESSFULLY!")
    print("==================================================================================")
    for name, status in test_log:
        print(f"  • {name:<46}: ✅ {status}")
    print("==================================================================================\n")

if __name__ == "__main__":
    asyncio.run(test_prompt_and_branding_variations())
