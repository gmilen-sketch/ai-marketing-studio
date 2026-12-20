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
from pathlib import Path
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from app.model_router import get_health_model_catalog
from app.studio_api import (
    _SAFE_STATIC_EXTENSIONS,
    resolve_safe_media_path,
    router as studio_router,
    serve_cloudrun_safe_media_response,
)
from app.auth import router as auth_router

PROJECT_DIR = os.path.dirname(os.path.abspath(__file__))

app = FastAPI(title="CloudHost AI Marketing Studio")
app.include_router(studio_router)
app.include_router(auth_router)

@app.get("/")
@app.get("/studio")
@app.get("/index.html")
async def serve_index():
    return FileResponse(
        os.path.join(PROJECT_DIR, "index.html"),
        headers={
            "Cache-Control": "no-cache, no-store, must-revalidate, max-age=0",
            "Pragma": "no-cache",
            "Expires": "0",
        },
    )

@app.get("/health")
async def health_check():
    """Returns active SDK versions, Vertex inference location, compute profiles, and routed model catalog."""
    return get_health_model_catalog()


@app.api_route("/media/{filename:path}", methods=["GET", "HEAD"])
async def serve_media(filename: str, request: Request):
    media_roots = [
        Path(PROJECT_DIR) / "media",
        Path(PROJECT_DIR) / "assets",
        Path(PROJECT_DIR) / "uploads",
        Path(PROJECT_DIR),
    ]
    safe_path = resolve_safe_media_path(filename, media_roots)
    file_path = str(safe_path)
    safe_name = safe_path.name

    if not os.path.exists(file_path):
        os.makedirs(os.path.dirname(file_path), exist_ok=True)
        if safe_name.startswith("asset_") or safe_name in ("slide.png", "brand_logo_badge.png", "gcp_cloud_badge.png"):
            from app.image_studio import generate_campaign_asset
            asset_type = "speed"
            if "error" in safe_name:
                asset_type = "error"
            elif "support" in safe_name or "trustpilot" in safe_name:
                asset_type = "support"
            elif "discount" in safe_name or "promo" in safe_name:
                asset_type = "discount"
            generate_campaign_asset(asset_type, "")
            safe_path = resolve_safe_media_path(safe_name, media_roots)
            file_path = str(safe_path)
        elif safe_name.endswith(".mp4"):
            try:
                from app.video_renderer import render_marketing_video
                render_marketing_video(variant_id="variant_1", aspect_ratio="16:9", target_path=file_path)
            except Exception as e:
                print(f"Fallback video rendering: {e}")
        elif safe_name.endswith(".mp3"):
            try:
                from gtts import gTTS
                tts = gTTS(text="CloudHost Ultra-Fast Managed WordPress Hosting with Google Cloud Infrastructure.", lang="en")
                tts.save(file_path)
            except Exception as e:
                print(f"Fallback audio rendering: {e}")

    if os.path.exists(file_path):
        return serve_cloudrun_safe_media_response(
            file_path,
            safe_name,
            request=request,
            extra_headers={
                "Cache-Control": "no-cache, no-store, must-revalidate, max-age=0",
                "Pragma": "no-cache",
                "Expires": "0"
            }
        )
    raise HTTPException(status_code=404, detail="File not found")


@app.api_route("/static/{filename:path}", methods=["GET", "HEAD"])
async def serve_static(filename: str):
    """Serves verified static CSS/JS/asset modules strictly under static/."""
    safe_path = resolve_safe_media_path(
        filename,
        [Path(PROJECT_DIR) / "static"],
        allow_subdirs=True,
        allowed_extensions=_SAFE_STATIC_EXTENSIONS,
    )
    if not os.path.isfile(str(safe_path)):
        raise HTTPException(status_code=404, detail="Static asset not found")
    ext = safe_path.suffix.lower()
    mime_map = {
        ".css": "text/css; charset=utf-8",
        ".js": "application/javascript; charset=utf-8",
        ".svg": "image/svg+xml",
        ".png": "image/png",
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".webp": "image/webp",
        ".woff2": "font/woff2",
    }
    return FileResponse(
        str(safe_path),
        media_type=mime_map.get(ext, "application/octet-stream"),
        headers={"Cache-Control": "no-cache, must-revalidate"},
    )


@app.api_route("/uploads/{filename:path}", methods=["GET", "HEAD"])
async def serve_upload(filename: str, request: Request):
    safe_path = resolve_safe_media_path(filename, [Path(PROJECT_DIR) / "uploads"])
    upload_path = str(safe_path)
    if os.path.exists(upload_path):
        return serve_cloudrun_safe_media_response(
            upload_path,
            safe_path.name,
            request=request,
            extra_headers={
                "Cache-Control": "no-cache, no-store, must-revalidate, max-age=0",
                "Pragma": "no-cache",
                "Expires": "0",
            },
        )
    raise HTTPException(status_code=404, detail="Uploaded asset not found")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8000)
