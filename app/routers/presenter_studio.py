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

"""FastAPI router for Team Presenter enrollment, portrait serving, and dual-lane talking video synthesis."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse

from app.presenter_avatar_engine import (
    DEFAULT_PRESENTER_ID,
    PresenterStore,
    generate_presenter_video,
    get_engine_availability,
    validate_presenter_id,
)
from app.studio_api import resolve_safe_media_path

router = APIRouter(tags=["Presenter Studio"])

_PORTRAIT_EXTENSIONS: frozenset[str] = frozenset({".png"})
_HERO_EXTENSIONS: frozenset[str] = frozenset({".jpg", ".jpeg", ".png"})
_VOICE_EXTENSIONS: frozenset[str] = frozenset({".wav"})


def _parse_bool_flag(raw: Any) -> bool:
    if isinstance(raw, bool):
        return raw
    return str(raw or "").strip().lower() in {"1", "true", "yes", "on"}


@router.get("/presenters")
async def list_presenters_endpoint() -> dict[str, Any]:
    """Lists consented team presenters (auto-seeding brand_source_presenter) and engine availability."""
    store = PresenterStore()
    presenters = await run_in_threadpool(store.list_presenters)
    return {
        "status": "success",
        "presenters": presenters,
        "engines": get_engine_availability(),
    }


@router.get("/presenters/{presenter_id}/portrait")
async def get_presenter_portrait_endpoint(presenter_id: str) -> FileResponse:
    """Safely serves an enrolled presenter's 1280x720 portrait PNG."""
    store = PresenterStore()
    validate_presenter_id(presenter_id, store.root)
    await run_in_threadpool(store.get_portrait_path, presenter_id)
    safe_portrait = resolve_safe_media_path(
        f"{presenter_id}/portrait.png",
        [store.root],
        allow_subdirs=True,
        allowed_extensions=_PORTRAIT_EXTENSIONS,
    )
    if not safe_portrait.is_file():
        raise HTTPException(status_code=404, detail="Presenter portrait not found")
    return FileResponse(
        str(safe_portrait),
        media_type="image/png",
        headers={"Cache-Control": "no-cache"},
    )


@router.get("/presenters/{presenter_id}/hero")
async def get_presenter_hero_endpoint(presenter_id: str) -> FileResponse:
    """Safely serves an enrolled spokesperson's calibrated 1280x720 hero JPG (or portrait PNG)."""
    store = PresenterStore()
    validate_presenter_id(presenter_id, store.root)
    hero_path = await run_in_threadpool(store.get_hero_path, presenter_id)
    rel_name = f"{presenter_id}/{hero_path.name}"
    safe_hero = resolve_safe_media_path(
        rel_name,
        [store.root],
        allow_subdirs=True,
        allowed_extensions=_HERO_EXTENSIONS,
    )
    if not safe_hero.is_file():
        raise HTTPException(status_code=404, detail="Presenter hero frame not found")
    media_type = "image/jpeg" if safe_hero.suffix.lower() in {".jpg", ".jpeg"} else "image/png"
    return FileResponse(
        str(safe_hero),
        media_type=media_type,
        headers={"Cache-Control": "no-cache"},
    )


@router.get("/presenters/{presenter_id}/voice")
async def get_presenter_voice_endpoint(presenter_id: str) -> FileResponse:
    """Safely serves an enrolled spokesperson's calibrated 24 kHz mono voice reference WAV."""
    store = PresenterStore()
    validate_presenter_id(presenter_id, store.root)
    await run_in_threadpool(store.get_voice_ref_path, presenter_id)
    safe_voice = resolve_safe_media_path(
        f"{presenter_id}/voice_ref_24k.wav",
        [store.root],
        allow_subdirs=True,
        allowed_extensions=_VOICE_EXTENSIONS,
    )
    if not safe_voice.is_file():
        raise HTTPException(status_code=404, detail="Presenter voice reference not found")
    return FileResponse(
        str(safe_voice),
        media_type="audio/wav",
        headers={"Cache-Control": "no-cache"},
    )


@router.post("/presenters/enroll-guided")
async def enroll_guided_spokesperson_endpoint(
    display_name: str = Form(""),
    name: str = Form(""),
    role: str = Form("Team Spokesperson"),
    posture: str = Form("seated"),
    eyewear_enabled: str = Form("false"),
    pronunciation_overrides_json: str = Form("{}"),
    consent_confirmed: str = Form("false"),
    source_label: str = Form("vault_guided_recording"),
    presenter_id: str = Form(""),
    start_sec: float = Form(0.0),
    duration_sec: float = Form(24.0),
    media_file: UploadFile | None = File(default=None),
    video: UploadFile | None = File(default=None),
    photo: UploadFile | None = File(default=None),
    portrait_file: UploadFile | None = File(default=None),
    audio: UploadFile | None = File(default=None),
    voice_file: UploadFile | None = File(default=None),
) -> dict[str, Any]:
    """Enrolls and calibrates a marketer spokesperson with Shard 03 24kHz voice + 1280x720 hero."""
    consent = _parse_bool_flag(consent_confirmed)
    if not consent:
        raise HTTPException(
            status_code=400,
            detail="Explicit voice and likeness consent confirmation is required",
        )

    resolved_name = (display_name or name or "").strip()
    if not resolved_name:
        raise HTTPException(status_code=400, detail="display_name is required")

    try:
        parsed_overrides = json.loads(pronunciation_overrides_json or "{}")
    except json.JSONDecodeError as exc:
        raise HTTPException(
            status_code=400, detail=f"Invalid pronunciation_overrides_json: {exc}"
        ) from exc
    if not isinstance(parsed_overrides, dict):
        raise HTTPException(
            status_code=400, detail="pronunciation_overrides_json must be a JSON object"
        )

    vid_upload = media_file or video
    photo_upload = photo or portrait_file
    audio_upload = audio or voice_file

    video_bytes = await vid_upload.read() if vid_upload is not None else None
    photo_bytes = await photo_upload.read() if photo_upload is not None else None
    audio_bytes = await audio_upload.read() if audio_upload is not None else None

    media_ext = Path(vid_upload.filename).suffix if (vid_upload and vid_upload.filename) else ".webm"
    photo_ext = Path(photo_upload.filename).suffix if (photo_upload and photo_upload.filename) else ".jpg"
    audio_ext = Path(audio_upload.filename).suffix if (audio_upload and audio_upload.filename) else ".wav"

    store = PresenterStore()
    try:
        profile = await run_in_threadpool(
            store.enroll_guided_spokesperson,
            resolved_name,
            role,
            video_bytes=video_bytes if video_bytes else None,
            photo_bytes=photo_bytes if photo_bytes else None,
            audio_bytes=audio_bytes if audio_bytes else None,
            posture=posture,
            eyewear_enabled=_parse_bool_flag(eyewear_enabled),
            pronunciation_overrides=parsed_overrides,
            consent_confirmed=consent,
            source_label=source_label,
            presenter_id=presenter_id.strip() or None,
            media_ext=media_ext or ".webm",
            photo_ext=photo_ext or ".jpg",
            audio_ext=audio_ext or ".wav",
            start_sec=start_sec,
            duration_sec=duration_sec,
        )
    except HTTPException:
        raise
    except (ValueError, FileNotFoundError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    return {
        "status": "success",
        "presenter": profile,
        "calibration": profile.get("voice_readiness", {}),
    }


@router.post("/presenters/enroll")
async def enroll_presenter_endpoint(
    name: str = Form(...),
    role: str = Form("Team Presenter"),
    consent_confirmed: str = Form("false"),
    source_label: str = Form("webcam_recording"),
    presenter_id: str = Form(""),
    upgrade_studio_backdrop: str = Form("false"),
    media_file: UploadFile | None = File(default=None),
    portrait_file: UploadFile | None = File(default=None),
    voice_file: UploadFile | None = File(default=None),
) -> dict[str, Any]:
    """Enrolls a team presenter from webcam recording or portrait + voice sample (with optional NB3 studio backdrop)."""
    consent = _parse_bool_flag(consent_confirmed)
    if not consent:
        raise HTTPException(
            status_code=400,
            detail="Explicit voice and likeness consent confirmation is required",
        )

    video_bytes = await media_file.read() if media_file is not None else None
    portrait_bytes = await portrait_file.read() if portrait_file is not None else None
    voice_bytes = await voice_file.read() if voice_file is not None else None

    media_ext = Path(media_file.filename).suffix if (media_file and media_file.filename) else ".webm"
    portrait_ext = Path(portrait_file.filename).suffix if (portrait_file and portrait_file.filename) else ".png"
    voice_ext = Path(voice_file.filename).suffix if (voice_file and voice_file.filename) else ".wav"

    store = PresenterStore()
    try:
        profile = await run_in_threadpool(
            store.enroll_presenter,
            name,
            role,
            video_bytes=video_bytes if video_bytes else None,
            portrait_bytes=portrait_bytes if portrait_bytes else None,
            voice_bytes=voice_bytes if voice_bytes else None,
            consent_confirmed=consent,
            source_label=source_label,
            presenter_id=presenter_id.strip() or None,
            media_ext=media_ext or ".webm",
            portrait_ext=portrait_ext or ".png",
            voice_ext=voice_ext or ".wav",
            upgrade_studio_backdrop=_parse_bool_flag(upgrade_studio_backdrop),
        )
    except HTTPException:
        raise
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    return {
        "status": "success",
        "presenter": profile,
    }


@router.post("/presenters/{presenter_id}/studio-backdrop")
async def upgrade_presenter_backdrop_endpoint(presenter_id: str, request: Request) -> dict[str, Any]:
    """Upgrades an enrolled presenter portrait to a dark-emerald broadcast studio via NB3 Binary Mask."""
    body = await request.json() if request.headers.get("content-type", "").startswith("application/json") else {}
    engine = str(body.get("engine") or "auto") if isinstance(body, dict) else "auto"
    store = PresenterStore()
    validate_presenter_id(presenter_id, store.root)
    try:
        out = await run_in_threadpool(store.upgrade_backdrop, presenter_id, engine=engine)
    except HTTPException:
        raise
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {"status": "success", **out}


@router.post("/presenters/generate")
async def generate_presenter_video_endpoint(request: Request) -> dict[str, Any]:
    """Synthesizes cloned presenter speech and lip-synced 1080p video in split/fullscreen/PiP layout."""
    body = await request.json() if request.headers.get("content-type", "").startswith("application/json") else {}
    if not isinstance(body, dict):
        raise HTTPException(status_code=400, detail="JSON body required")

    consent = _parse_bool_flag(body.get("consent_confirmed"))
    if not consent:
        raise HTTPException(
            status_code=400,
            detail="Explicit voice and likeness consent confirmation is required",
        )

    presenter_id = str(body.get("presenter_id") or DEFAULT_PRESENTER_ID).strip()
    store = PresenterStore()
    validate_presenter_id(presenter_id, store.root)

    script = str(body.get("script") or "").strip()
    if not script:
        raise HTTPException(status_code=400, detail="script is required")

    layout = str(body.get("layout") or "marketing_commercial").strip()
    aspect_ratio = str(body.get("aspect_ratio") or "16:9").strip()
    voice_engine = str(body.get("voice_engine") or "auto").strip()
    video_engine = str(body.get("video_engine") or "auto").strip()
    style = str(body.get("style") or "").strip()
    headline = str(body.get("headline") or "").strip()
    offer_badge = str(body.get("offer_badge") or "").strip()
    cta_text = str(body.get("cta_text") or "").strip()
    music_bed = str(body.get("music_bed") or "auto").strip()
    nb3_visual_pack = str(body.get("nb3_visual_pack") or "auto").strip()
    locale = str(body.get("locale") or "en").strip().lower()
    use_studio_backdrop = _parse_bool_flag(body.get("use_studio_backdrop"))
    raw_pills = body.get("feature_pills")
    if isinstance(raw_pills, list):
        feature_pills = [str(p).strip() for p in raw_pills if str(p or "").strip()]
    elif isinstance(raw_pills, str) and raw_pills.strip():
        feature_pills = [p.strip() for p in re.split(r"[\n,;]+", raw_pills) if p.strip()]
    else:
        feature_pills = None
    slide_image_url = body.get("slide_image_url")
    background_video_url = body.get("background_video_url")
    output_basename = body.get("output_basename")

    try:
        result = await run_in_threadpool(
            generate_presenter_video,
            presenter_id=presenter_id,
            script=script,
            layout=layout,
            aspect_ratio=aspect_ratio,
            slide_image_url=str(slide_image_url) if slide_image_url else None,
            background_video_url=str(background_video_url) if background_video_url else None,
            voice_engine=voice_engine,
            video_engine=video_engine,
            consent_confirmed=consent,
            style=style,
            headline=headline,
            offer_badge=offer_badge,
            cta_text=cta_text,
            feature_pills=feature_pills,
            music_bed=music_bed,
            nb3_visual_pack=nb3_visual_pack,
            locale=locale,
            use_studio_backdrop=use_studio_backdrop,
            output_basename=str(output_basename) if output_basename else None,
        )
    except HTTPException:
        raise
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    return result
