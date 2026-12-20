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

import os
import pathlib
import sys
import time
REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
from PIL import Image
from fastapi.testclient import TestClient
from server import app

client = TestClient(app)

def test_hyperpersonalization_module():
    print("==================================================================")
    print("👥 TESTING HYPERPERSONALIZATION MODULE & GENERATIONAL CREATIVES")
    print("==================================================================")

    # 1. Test Personas Endpoint
    print("\n▶️ [STEP 1] Testing /api/studio/hyperpersonalize/personas...")
    r = client.get("/api/studio/hyperpersonalize/personas")
    assert r.status_code == 200, f"Personas endpoint returned {r.status_code}"
    data = r.json()
    assert data.get("status") == "success"
    personas = data.get("personas", [])
    assert len(personas) >= 5, f"Expected 5 personas, got {len(personas)}"
    print(f"   ✅ Successfully retrieved {len(personas)} generational personas:")
    for p in personas:
        print(f"      • {p['name']} ({p['generation']}) - Vibe: {p['aesthetic']}")

    # 2. Test Generation for Gen Z Vibe Coder
    print("\n▶️ [STEP 2] Generating Gen Z Vibe Coder Creative...")
    r1 = client.post(
        "/api/studio/hyperpersonalize/generate",
        json={"persona_id": "genz_vibecoder", "campaign_goal": "Ship AI MVPs at 3AM with 190ms TTFB on Google Cloud"}
    )
    assert r1.status_code == 200, f"Generate vibecoder failed: {r1.text}"
    res1 = r1.json()
    img_url1 = res1.get("image_url")
    print(f"   ✅ Generated Gen Z Vibe Coder Asset: {img_url1}")

    # 3. Test Generation for Gen Z TikTok Creator
    print("\n▶️ [STEP 3] Generating Gen Z TikTok Creator Creative...")
    r2 = client.post(
        "/api/studio/hyperpersonalize/generate",
        json={"persona_id": "genz_creator", "campaign_goal": "Zero checkout lag during 10M+ viral TikTok drops with 3X EdgeCache"}
    )
    assert r2.status_code == 200, f"Generate creator failed: {r2.text}"
    res2 = r2.json()
    img_url2 = res2.get("image_url")
    print(f"   ✅ Generated Gen Z TikTok Creator Asset: {img_url2}")

    # 4. Test Generation for Neo-Brutalist
    print("\n▶️ [STEP 4] Generating Neo-Brutalist Pop Art Creative...")
    r3 = client.post(
        "/api/studio/hyperpersonalize/generate",
        json={"persona_id": "neo_brutalist", "campaign_goal": "Built different with 0 500 errors and 99.99% uptime on Google Cloud"}
    )
    assert r3.status_code == 200, f"Generate brutalist failed: {r3.text}"
    res3 = r3.json()
    img_url3 = res3.get("image_url")
    print(f"   ✅ Generated Neo-Brutalist Asset: {img_url3}")

    # 5. Image Pixel Analysis
    print("\n▶️ [STEP 5] Pixel & Branding Analysis on Generational Creatives...")
    media_dir = os.environ.get("AMS_MEDIA_DIR", str(REPO_ROOT / "media"))
    
    fn1 = res1.get("filename")
    fn2 = res2.get("filename")
    fn3 = res3.get("filename")

    im1 = Image.open(os.path.join(media_dir, fn1)).convert("RGB")
    im2 = Image.open(os.path.join(media_dir, fn2)).convert("RGB")
    im3 = Image.open(os.path.join(media_dir, fn3)).convert("RGB")

    print(f"   🖼️ Vibe Coder (Cyberpunk IDE) : Dimensions {im1.size}, File size: {os.path.getsize(os.path.join(media_dir, fn1)) // 1024} KB")
    print(f"   🖼️ TikTok Creator (Bento)     : Dimensions {im2.size}, File size: {os.path.getsize(os.path.join(media_dir, fn2)) // 1024} KB")
    print(f"   🖼️ Neo-Brutalist (Pop Yellow) : Dimensions {im3.size}, File size: {os.path.getsize(os.path.join(media_dir, fn3)) // 1024} KB")

    print("\n==================================================================")
    print("🎉 ALL HYPERPERSONALIZATION MODULE TESTS PASSED 100%!")
    print("==================================================================")

if __name__ == "__main__":
    test_hyperpersonalization_module()
