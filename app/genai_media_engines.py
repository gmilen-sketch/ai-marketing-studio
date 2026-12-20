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

"""Native google-genai 2.34+ & Vertex AI v1beta1 multimodal media generation engines.

Covers:
1. Nano Banana 3 (`gemini-nano-banana-3`, default) & NB 2.1 fallback:
   - Fast 2K MEDIUM image generation & lossless PNG multi-turn editing
   - Native `background="TRANSPARENT"` RGBA cutouts with alpha-floor matte cleanup (`alpha < 10 -> 0`)
   - Binary mask precision editing (`BASE_IMAGE` + lossless PNG `MASK`)
   - Native `task="UPSCALE"` 2K/4K resolution enhancement (image-only parts)
   - Native `task="SVG_LAYERING"` pure-vector layered SVG generation + `<1ms` multilingual localization
2. Gemini Omni 1.2 Flash (`client.interactions.create` + `background=True`) & Veo 3.1 (`generate_videos`) video synthesis
3. Native Gemini 3.8 Flash TTS (`SpeechMetadata`, single & 2-speaker WAV output)
4. Native Lyria 3 music generation (`lyria-3-clip-preview` / `lyria-3-pro-preview` via `client.interactions.create`)
"""

from __future__ import annotations

import base64
import hashlib
import io
import mimetypes
import os
import re
import subprocess
import tempfile
import time
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any, Callable

import requests
from google.genai import interactions, types
from PIL import Image, ImageDraw

from app.model_router import (
    build_generate_content_config,
    create_genai_client,
    get_gcp_project,
    get_image_fallback_models,
    get_image_fast_model,
    get_image_model,
    get_inference_location,
    get_music_model,
    get_music_pro_model,
    get_tts_fast_model,
    get_tts_model,
    normalize_video_model_choice,
    with_genai_retry,
)

PROJECT_DIR = Path(__file__).resolve().parent.parent
MEDIA_DIR = PROJECT_DIR / "media"

_LEGACY_CHIRP_TO_GEMINI_VOICE: dict[str, str] = {
    "en-us-chirp3-hd-aoede": "Aoede",
    "de-de-chirp3-hd-gradius": "Puck",
    "es-es-chirp3-hd-euterpe": "Leda",
    "fr-fr-chirp3-hd-aoede": "Aoede",
    "it-it-chirp3-hd-leda": "Leda",
    "pt-br-chirp3-hd-kore": "Kore",
}

_NATIVE_GEMINI_VOICES: frozenset[str] = frozenset({
    "Aoede",
    "Kore",
    "Leda",
    "Puck",
    "Charon",
    "Fenrir",
    "Zephyr",
    "Orus",
})


def _resolve_output_path(output_path: str | None, default_name: str) -> Path:
    if output_path:
        p = Path(output_path)
    else:
        MEDIA_DIR.mkdir(parents=True, exist_ok=True)
        p = MEDIA_DIR / default_name
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


def _guess_mime(path: str | Path, default: str = "image/png") -> str:
    guessed, _ = mimetypes.guess_type(str(path))
    return guessed or default


def _decode_bytes_or_b64(raw: bytes | str | None) -> bytes:
    if raw is None:
        return b""
    if isinstance(raw, (bytes, bytearray)):
        return bytes(raw)
    if isinstance(raw, str):
        return base64.b64decode(raw)
    return bytes(raw)


def _extract_image_bytes_from_response(response: Any) -> bytes:
    parts = getattr(response, "parts", None)
    if not parts:
        cands = getattr(response, "candidates", None) or []
        if cands and getattr(cands[0], "content", None):
            parts = getattr(cands[0].content, "parts", None) or []
    for part in parts or []:
        inline = getattr(part, "inline_data", None)
        if inline is not None and getattr(inline, "data", None):
            return _decode_bytes_or_b64(inline.data)
    return b""


def _get_vertex_bearer_token() -> tuple[str, str]:
    """Resolves OAuth2 bearer token and GCP project ID via ADC or active gcloud CLI session."""
    from app.model_router import resolve_vertex_credentials

    creds, detected_project = resolve_vertex_credentials()
    project_id = get_gcp_project() or (detected_project or "")
    if not project_id:
        raise RuntimeError("GOOGLE_CLOUD_PROJECT is not configured for Vertex AI v1beta1 request")
    return str(getattr(creds, "token", "") or ""), str(project_id)


def _encode_rest_image_part(
    path: str | Path,
    *,
    mime_type: str | None = None,
    reference_type: str | None = None,
) -> dict[str, Any]:
    raw = Path(path).read_bytes()
    part: dict[str, Any] = {
        "inlineData": {
            "mimeType": mime_type or _guess_mime(path, "image/png"),
            "data": base64.b64encode(raw).decode("utf-8"),
        }
    }
    if reference_type:
        part["imageMetadata"] = {"referenceType": reference_type}
    return part


def call_nb3_vertex_v1beta1(
    contents: list[dict[str, Any]],
    generation_config: dict[str, Any],
    *,
    model_name: str | None = None,
    timeout_sec: int = 210,
    max_retries: int = 2,
    http_post: Callable[..., Any] | None = None,
) -> dict[str, Any]:
    """Invokes Vertex AI v1beta1 :generateContent directly for Dec 8 Nano Banana 3 fields."""
    model = (model_name or get_image_model()).strip()
    location = get_inference_location()
    post_fn = http_post or requests.post

    if http_post is None:
        token, project_id = _get_vertex_bearer_token()
    else:
        token = "injected-test-token"
        project_id = get_gcp_project() or "test-project"

    url = (
        f"https://aiplatform.googleapis.com/v1beta1/projects/{project_id}"
        f"/locations/{location}/publishers/google/models/{model}:generateContent"
    )
    payload = {"contents": contents, "generationConfig": generation_config}
    last_err = "Unknown Vertex v1beta1 error"
    for attempt in range(max_retries + 1):
        headers = {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        }
        t0 = time.perf_counter()
        resp = post_fn(url, headers=headers, json=payload, timeout=timeout_sec)
        elapsed = round(time.perf_counter() - t0, 3)
        status_code = getattr(resp, "status_code", 500)
        if status_code == 200:
            data = resp.json()
            cands = data.get("candidates") or []
            parts = []
            if cands and cands[0].get("content"):
                parts = cands[0]["content"].get("parts") or []
            media: list[dict[str, Any]] = []
            texts: list[str] = []
            thoughts: list[str] = []
            for idx, part in enumerate(parts):
                if part.get("thought") and "text" in part:
                    thoughts.append(part["text"])
                elif "text" in part:
                    texts.append(part["text"])
                inline = part.get("inlineData")
                if inline and inline.get("data"):
                    raw_b = base64.b64decode(inline["data"])
                    media.append(
                        {
                            "part_index": idx,
                            "mime_type": inline.get("mimeType", ""),
                            "bytes": raw_b,
                            "size_bytes": len(raw_b),
                        }
                    )
            return {
                "ok": True,
                "status_code": 200,
                "model": model,
                "latency_sec": elapsed,
                "media": media,
                "texts": texts,
                "thoughts": thoughts,
                "finish_reason": cands[0].get("finishReason") if cands else None,
            }
        resp_text = getattr(resp, "text", "") or ""
        last_err = f"HTTP {status_code}: {resp_text[:800]}"
        if status_code in (429, 500, 502, 503, 504) and attempt < max_retries:
            if http_post is None:
                time.sleep(3.0 * (attempt + 1))
                token, project_id = _get_vertex_bearer_token()
            continue
        return {
            "ok": False,
            "status_code": status_code,
            "model": model,
            "latency_sec": elapsed,
            "error": last_err,
        }
    return {"ok": False, "model": model, "error": last_err}


def clean_transparent_alpha_floor(image_path: str | Path, *, alpha_floor: int = 10) -> dict[str, Any]:
    """Clamps faint corner matte noise (`alpha < alpha_floor -> 0`) in-place on RGBA PNG cutouts."""
    p = Path(image_path)
    with Image.open(p) as raw_im:
        rgba = raw_im.convert("RGBA")
        w, h = rgba.size
        alpha_band = rgba.getchannel("A")
        alpha_bytes = bytearray(alpha_band.tobytes())
        clamped_count = 0
        if alpha_floor > 0:
            for idx, a_val in enumerate(alpha_bytes):
                if 0 < a_val < alpha_floor:
                    alpha_bytes[idx] = 0
                    clamped_count += 1
        clean_alpha = Image.frombytes("L", (w, h), bytes(alpha_bytes))
        rgba.putalpha(clean_alpha)
        rgba.save(p, format="PNG")
        total = max(1, w * h)
        zero_px = alpha_bytes.count(0)
        opaque_px = alpha_bytes.count(255)
        edge_px = total - zero_px - opaque_px
    return {
        "width": w,
        "height": h,
        "has_alpha": True,
        "alpha_floor_applied": alpha_floor,
        "clamped_pixels": clamped_count,
        "transparent_pct": round(100.0 * zero_px / total, 2),
        "edge_pct": round(100.0 * edge_px / total, 2),
        "opaque_pct": round(100.0 * opaque_px / total, 2),
    }


def _engine_tag_for_image_model(model_name: str) -> str:
    return "nano_banana_3" if "nano-banana-3" in (model_name or "").lower() else "nano_banana_2.1"


def generate_nano_banana_image(
    prompt: str,
    *,
    aspect_ratio: str = "16:9",
    image_size: str = "2K",
    fast: bool = False,
    thinking_level: str = "MEDIUM",
    output_mime_type: str | None = None,
    transparent_background: bool = False,
    alpha_floor: int = 10,
    reference_image_paths: list[str] | None = None,
    output_path: str | None = None,
    client: Any = None,
    http_post: Callable[..., Any] | None = None,
) -> dict[str, Any]:
    """Generates an image via Nano Banana 3 (`gemini-nano-banana-3`, MEDIUM fast 2K default) or fallback tier."""
    prompt_hash = hashlib.md5(
        f"{prompt}:{aspect_ratio}:{image_size}:{transparent_background}:{output_mime_type}".encode()
    ).hexdigest()[:10]
    target = _resolve_output_path(output_path, f"nano_banana_{prompt_hash}.png")

    primary = get_image_fast_model() if fast else get_image_model()
    candidates = [primary, *(m for m in get_image_fallback_models() if m != primary)]

    # Use direct Vertex v1beta1 REST when NB3-only fields are active and no mock SDK client is injected
    use_nb3_rest = (
        client is None
        and "nano-banana-3" in primary.lower()
        and (
            http_post is not None
            or transparent_background
            or bool(output_mime_type)
            or bool(get_gcp_project())
            or (os.environ.get("GOOGLE_GENAI_USE_VERTEXAI") or "").strip().lower() in {"1", "true", "yes"}
        )
    )
    if use_nb3_rest:
        parts: list[dict[str, Any]] = [{"text": prompt}]
        for ref_path in reference_image_paths or []:
            if ref_path and os.path.exists(ref_path):
                parts.append(_encode_rest_image_part(ref_path))
        img_cfg_rest: dict[str, Any] = {
            "aspectRatio": aspect_ratio,
            "imageSize": image_size,
        }
        if transparent_background:
            img_cfg_rest["background"] = "TRANSPARENT"
            img_cfg_rest["imageOutputOptions"] = {"mimeType": "image/png"}
        elif output_mime_type:
            img_cfg_rest["imageOutputOptions"] = {"mimeType": output_mime_type}
        gen_cfg_rest: dict[str, Any] = {
            "responseModalities": ["TEXT", "IMAGE"],
            "imageConfig": img_cfg_rest,
        }
        if thinking_level:
            gen_cfg_rest["thinkingConfig"] = {"thinkingLevel": thinking_level.upper()}
        try:
            rest_res = call_nb3_vertex_v1beta1(
                [{"role": "user", "parts": parts}],
                gen_cfg_rest,
                model_name=primary,
                http_post=http_post,
            )
            if rest_res.get("ok") and rest_res.get("media"):
                img_media = next(
                    (m for m in rest_res["media"] if m.get("mime_type", "").startswith("image/")),
                    rest_res["media"][0],
                )
                target.write_bytes(img_media["bytes"])
                alpha_meta: dict[str, Any] | None = None
                if transparent_background:
                    alpha_meta = clean_transparent_alpha_floor(target, alpha_floor=alpha_floor)
                    width, height = alpha_meta["width"], alpha_meta["height"]
                else:
                    with Image.open(target) as saved_img:
                        width, height = saved_img.size
                out_payload: dict[str, Any] = {
                    "ok": True,
                    "engine": _engine_tag_for_image_model(primary),
                    "model_used": primary,
                    "path": str(target),
                    "filename": target.name,
                    "width": width,
                    "height": height,
                    "mime_type": img_media.get("mime_type") or "image/png",
                    "latency_sec": rest_res.get("latency_sec"),
                }
                if alpha_meta is not None:
                    out_payload["alpha_stats"] = alpha_meta
                return out_payload
        except Exception:
            # Fall through cleanly to google-genai SDK path / fallback models
            pass

    try:
        active_client = client or create_genai_client()
    except Exception as exc:
        return {"ok": False, "engine": "fallback_required", "error": str(exc)}

    contents: list[Any] = [prompt]
    opened_refs: list[Image.Image] = []
    try:
        for ref_path in reference_image_paths or []:
            if ref_path and os.path.exists(ref_path):
                img_obj = Image.open(ref_path)
                opened_refs.append(img_obj)
                contents.append(img_obj)

        last_err: Exception | None = None
        for model_name in candidates:
            try:
                img_cfg = types.ImageConfig(aspect_ratio=aspect_ratio, image_size=image_size)
                cfg = build_generate_content_config(
                    model_name,
                    thinking_level=thinking_level if "nano-banana-3" in model_name.lower() else None,
                    image_config=img_cfg,
                )
                resp = with_genai_retry(
                    lambda m=model_name, c=cfg: active_client.models.generate_content(
                        model=m,
                        contents=contents if len(contents) > 1 else prompt,
                        config=c,
                    )
                )
                img_bytes = _extract_image_bytes_from_response(resp)
                if not img_bytes:
                    raise ValueError(f"Model {model_name} returned no image bytes")
                target.write_bytes(img_bytes)
                with Image.open(target) as saved_img:
                    width, height = saved_img.size
                return {
                    "ok": True,
                    "engine": _engine_tag_for_image_model(model_name),
                    "model_used": model_name,
                    "path": str(target),
                    "filename": target.name,
                    "width": width,
                    "height": height,
                }
            except Exception as exc:
                last_err = exc
        return {
            "ok": False,
            "engine": "fallback_required",
            "error": str(last_err or "Image generation failed"),
        }
    finally:
        for img_obj in opened_refs:
            try:
                img_obj.close()
            except Exception:
                pass


def generate_nb3_transparent_cutout(
    prompt: str,
    *,
    aspect_ratio: str = "1:1",
    image_size: str = "2K",
    alpha_floor: int = 10,
    output_path: str | None = None,
    http_post: Callable[..., Any] | None = None,
) -> dict[str, Any]:
    """Generates a native NB3 RGBA PNG cutout (`background=TRANSPARENT`) with `alpha < 10` matte cleanup."""
    clean_prompt = (
        f"{prompt.strip()}. Isolated single hero object centered with generous margin, "
        "crisp studio lighting, clean edges, completely transparent background with zero checkerboard."
    )
    return generate_nano_banana_image(
        clean_prompt,
        aspect_ratio=aspect_ratio,
        image_size=image_size,
        thinking_level="MEDIUM",
        output_mime_type="image/png",
        transparent_background=True,
        alpha_floor=alpha_floor,
        output_path=output_path,
        http_post=http_post,
    )


def inpaint_nb3_masked_image(
    base_image_path: str | Path,
    mask_image_path: str | Path,
    edit_instruction: str,
    *,
    output_path: str | None = None,
    thinking_level: str = "MEDIUM",
    http_post: Callable[..., Any] | None = None,
) -> dict[str, Any]:
    """Edits strictly the white (`255`) region of a lossless PNG binary mask while locking black (`0`) pixels."""
    base_p = Path(base_image_path)
    mask_p = Path(mask_image_path)
    if not base_p.is_file() or not mask_p.is_file():
        return {
            "ok": False,
            "engine": "fallback_required",
            "error": f"Base ({base_p}) or mask ({mask_p}) image not found",
        }
    edit_hash = hashlib.md5(f"{base_p}:{mask_p}:{edit_instruction}".encode()).hexdigest()[:10]
    target = _resolve_output_path(output_path, f"nb3_masked_edit_{edit_hash}.png")
    model_name = get_image_model()
    parts = [
        {"text": edit_instruction},
        _encode_rest_image_part(base_p, mime_type=_guess_mime(base_p, "image/png"), reference_type="BASE_IMAGE"),
        _encode_rest_image_part(mask_p, mime_type="image/png", reference_type="MASK"),
    ]
    gen_cfg: dict[str, Any] = {
        "responseModalities": ["TEXT", "IMAGE"],
        "imageConfig": {
            "imageOutputOptions": {"mimeType": "image/png"},
        },
        "thinkingConfig": {"thinkingLevel": (thinking_level or "MEDIUM").upper()},
    }
    try:
        res = call_nb3_vertex_v1beta1(
            [{"role": "user", "parts": parts}],
            gen_cfg,
            model_name=model_name,
            http_post=http_post,
        )
        if not res.get("ok") or not res.get("media"):
            return {
                "ok": False,
                "engine": "fallback_required",
                "model_used": model_name,
                "error": res.get("error") or "No edited image returned by NB3 binary mask edit",
            }
        img_media = next(
            (m for m in res["media"] if m.get("mime_type", "").startswith("image/")),
            res["media"][0],
        )
        target.write_bytes(img_media["bytes"])
        with Image.open(target) as out_im:
            width, height = out_im.size
        return {
            "ok": True,
            "engine": "nano_banana_3_binary_mask",
            "model_used": model_name,
            "path": str(target),
            "filename": target.name,
            "width": width,
            "height": height,
            "latency_sec": res.get("latency_sec"),
        }
    except Exception as exc:
        return {"ok": False, "engine": "fallback_required", "model_used": model_name, "error": str(exc)}


def upscale_nb3_image(
    source_image_path: str | Path,
    *,
    target_size: str = "4K",
    output_path: str | None = None,
    http_post: Callable[..., Any] | None = None,
) -> dict[str, Any]:
    """Upscales an image natively via Nano Banana 3 (`task=UPSCALE`, image-only parts, PNG output)."""
    src_p = Path(source_image_path)
    if not src_p.is_file():
        return {"ok": False, "engine": "fallback_required", "error": f"Source image not found: {src_p}"}
    sz_norm = "4K" if str(target_size or "4K").strip().upper() in {"4K", "4X", "4"} else "2K"
    up_hash = hashlib.md5(f"{src_p}:{sz_norm}:{time.time()}".encode()).hexdigest()[:10]
    target = _resolve_output_path(output_path, f"nb3_upscale_{sz_norm.lower()}_{up_hash}.png")
    model_name = get_image_model()
    parts = [_encode_rest_image_part(src_p, mime_type=_guess_mime(src_p, "image/png"))]
    gen_cfg: dict[str, Any] = {
        "responseModalities": ["IMAGE"],
        "imageConfig": {
            "task": "UPSCALE",
            "imageSize": sz_norm,
            "imageOutputOptions": {"mimeType": "image/png"},
        },
    }
    try:
        res = call_nb3_vertex_v1beta1(
            [{"role": "user", "parts": parts}],
            gen_cfg,
            model_name=model_name,
            http_post=http_post,
        )
        if not res.get("ok") or not res.get("media"):
            return {
                "ok": False,
                "engine": "fallback_required",
                "model_used": model_name,
                "error": res.get("error") or "No upscaled image returned by NB3 UPSCALE",
            }
        img_media = next(
            (m for m in res["media"] if m.get("mime_type", "").startswith("image/")),
            res["media"][0],
        )
        target.write_bytes(img_media["bytes"])
        with Image.open(target) as out_im:
            width, height = out_im.size
        return {
            "ok": True,
            "engine": "nano_banana_3_upscale",
            "model_used": model_name,
            "target_size": sz_norm,
            "path": str(target),
            "filename": target.name,
            "width": width,
            "height": height,
            "resolution": f"{width}x{height}",
            "latency_sec": res.get("latency_sec"),
        }
    except Exception as exc:
        return {"ok": False, "engine": "fallback_required", "model_used": model_name, "error": str(exc)}


def generate_nb3_layered_svg(
    prompt: str,
    *,
    output_svg_path: str | None = None,
    output_png_path: str | None = None,
    http_post: Callable[..., Any] | None = None,
) -> dict[str, Any]:
    """Generates a pure-vector layered SVG master (`task=SVG_LAYERING`, omitting aspectRatio for GA reliability)."""
    svg_hash = hashlib.md5(prompt.encode("utf-8")).hexdigest()[:10]
    svg_target = _resolve_output_path(output_svg_path, f"nb3_layered_{svg_hash}.svg")
    png_target = _resolve_output_path(output_png_path, f"nb3_layered_{svg_hash}.png")
    model_name = get_image_model()
    gen_cfg: dict[str, Any] = {
        "responseModalities": ["TEXT", "IMAGE"],
        "imageConfig": {
            "task": "SVG_LAYERING",
        },
    }
    try:
        res = call_nb3_vertex_v1beta1(
            [{"role": "user", "parts": [{"text": prompt}]}],
            gen_cfg,
            model_name=model_name,
            timeout_sec=240,
            http_post=http_post,
        )
        if not res.get("ok") or not res.get("media"):
            return {
                "ok": False,
                "engine": "fallback_required",
                "model_used": model_name,
                "error": res.get("error") or "No SVG/PNG returned by NB3 SVG_LAYERING",
            }
        svg_part = next((m for m in res["media"] if "svg" in m.get("mime_type", "").lower()), None)
        png_part = next((m for m in res["media"] if "png" in m.get("mime_type", "").lower()), None)
        if svg_part is None:
            return {
                "ok": False,
                "engine": "fallback_required",
                "model_used": model_name,
                "error": "NB3 SVG_LAYERING response did not contain an image/svg+xml part",
            }
        svg_target.write_bytes(svg_part["bytes"])
        if png_part is not None:
            png_target.write_bytes(png_part["bytes"])

        svg_text = svg_part["bytes"].decode("utf-8", errors="replace")
        g_count = len(re.findall(r"<g\b", svg_text))
        text_count = len(re.findall(r"<text\b", svg_text))
        raster_count = len(re.findall(r"<image\b", svg_text))
        return {
            "ok": True,
            "engine": "nano_banana_3_svg_layering",
            "model_used": model_name,
            "svg_path": str(svg_target),
            "svg_filename": svg_target.name,
            "png_path": str(png_target) if png_part else None,
            "png_filename": png_target.name if png_part else None,
            "svg_bytes": len(svg_part["bytes"]),
            "group_count": g_count,
            "text_node_count": text_count,
            "raster_image_count": raster_count,
            "latency_sec": res.get("latency_sec"),
        }
    except Exception as exc:
        return {"ok": False, "engine": "fallback_required", "model_used": model_name, "error": str(exc)}


def _build_local_poppins_font_css() -> str:
    """Inlines local Poppins TTFs as base64 @font-face rules so offline Chromium renders zero system-font fallback."""
    font_dir = PROJECT_DIR / "assets" / "fonts"
    rules: list[str] = []
    for weight, fname in ((500, "Poppins-Medium.ttf"), (600, "Poppins-SemiBold.ttf"), (700, "Poppins-Bold.ttf")):
        fpath = font_dir / fname
        if fpath.is_file():
            b64 = base64.b64encode(fpath.read_bytes()).decode("ascii")
            rules.append(
                f"@font-face {{ font-family: 'Poppins'; font-weight: {weight}; "
                f"src: url('data:font/ttf;base64,{b64}') format('truetype'); }}"
            )
    return "\n".join(rules)


def localize_nb3_svg_card(
    master_svg_path: str | Path,
    *,
    headline: str,
    subtitle: str,
    cta_text: str,
    badge_text: str = "",
    out_svg_path: str | Path | None = None,
    out_png_path: str | Path | None = None,
    width: int = 1920,
    height: int = 1080,
) -> dict[str, Any]:
    """Mutates live `<text>` nodes in an NB3 Layered SVG in <2ms, widens CTA `<rect>`, and renders 1080p PNG."""
    src_svg = Path(master_svg_path)
    if not src_svg.is_file():
        return {"ok": False, "error": f"Master SVG not found: {src_svg}"}

    t0 = time.perf_counter()
    raw_xml = src_svg.read_text(encoding="utf-8")
    # Strip external Google Font @import so offline Chromium renders cleanly with local Poppins TTFs
    raw_xml = re.sub(r"@import\s+url\([^)]+\)\s*;", "", raw_xml)
    ET.register_namespace("", "http://www.w3.org/2000/svg")
    root = ET.fromstring(raw_xml)

    # Inject local Poppins @font-face inside <style> (or create <defs><style>)
    font_css = _build_local_poppins_font_css()
    if font_css:
        style_el = next((el for el in root.iter() if el.tag.endswith("style")), None)
        if style_el is not None:
            style_el.text = font_css + "\n" + (style_el.text or "")
        else:
            defs = next((el for el in root.iter() if el.tag.endswith("defs")), None)
            if defs is None:
                defs = ET.SubElement(root, "{http://www.w3.org/2000/svg}defs")
            st = ET.SubElement(defs, "{http://www.w3.org/2000/svg}style")
            st.text = font_css

    text_nodes = [el for el in root.iter() if el.tag.endswith("text")]
    # Classify text nodes by vertical position / id / font-size
    def _num(val: str | None, default: float = 0.0) -> float:
        try:
            return float(re.sub(r"[^0-9.-]", "", val or ""))
        except Exception:
            return default

    # Preserve brand mark text ('CloudHost') untouched while updating badge/headline/subtitle/CTA
    editable_nodes = [
        el for el in text_nodes
        if "cloudhost" not in ("".join(el.itertext()).strip().lower())
    ]
    editable_nodes.sort(key=lambda el: _num(el.attrib.get("y"), 500.0))

    if len(editable_nodes) >= 4:
        if badge_text:
            editable_nodes[0].text = badge_text.upper()
        editable_nodes[1].text = headline
        editable_nodes[2].text = subtitle
        editable_nodes[3].text = cta_text
        cta_node = editable_nodes[3]
    elif len(editable_nodes) == 3:
        editable_nodes[0].text = headline
        editable_nodes[1].text = subtitle
        editable_nodes[2].text = cta_text
        cta_node = editable_nodes[2]
    elif len(editable_nodes) == 2:
        editable_nodes[0].text = headline
        editable_nodes[1].text = cta_text
        cta_node = editable_nodes[1]
    elif len(editable_nodes) == 1:
        editable_nodes[0].text = headline
        cta_node = editable_nodes[0]
    else:
        cta_node = None

    # Auto-widen CTA pill <rect> for longer German/French/Spanish copy so text never clips pill borders
    if cta_node is not None and cta_text:
        cta_y = _num(cta_node.attrib.get("y"), 720.0)
        cta_x = _num(cta_node.attrib.get("x"), 960.0)
        needed_w = max(320.0, len(cta_text) * 16.5 + 84.0)
        for rect in root.iter():
            if not rect.tag.endswith("rect"):
                continue
            ry = _num(rect.attrib.get("y"), -1.0)
            rh = _num(rect.attrib.get("height"), 0.0)
            rw = _num(rect.attrib.get("width"), 0.0)
            if 40.0 <= rh <= 130.0 and 180.0 <= rw <= 900.0 and (ry <= cta_y <= ry + rh + 24.0):
                if needed_w > rw:
                    new_w = min(860.0, round(needed_w, 1))
                    new_x = round(cta_x - new_w / 2.0, 1)
                    rect.attrib["width"] = str(new_w)
                    rect.attrib["x"] = str(new_x)
                break

    loc_hash = hashlib.md5(f"{headline}:{subtitle}:{cta_text}:{badge_text}".encode("utf-8")).hexdigest()[:8]
    svg_out = _resolve_output_path(str(out_svg_path) if out_svg_path else None, f"nb3_svg_card_{loc_hash}.svg")
    png_out = _resolve_output_path(str(out_png_path) if out_png_path else None, f"nb3_svg_card_{loc_hash}.png")
    svg_out.write_text(ET.tostring(root, encoding="unicode"), encoding="utf-8")
    swap_ms = round((time.perf_counter() - t0) * 1000.0, 3)

    # Render crisp 1080p PNG via Playwright headless Chromium (fallback to Pillow if unavailable)
    t_ren = time.perf_counter()
    render_mode = "chromium_svg"
    try:
        from playwright.sync_api import sync_playwright

        html_doc = (
            "<!doctype html><html><body style='margin:0;padding:0;overflow:hidden;background:#0B231C;'>"
            f"<div style='width:{width}px;height:{height}px;'>{svg_out.read_text(encoding='utf-8')}</div>"
            "</body></html>"
        )
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, args=["--no-sandbox", "--disable-setuid-sandbox"])
            page = browser.new_page(viewport={"width": width, "height": height})
            page.set_content(html_doc, wait_until="load")
            page.screenshot(path=str(png_out), type="png")
            browser.close()
    except Exception:
        render_mode = "pillow_fallback"
        im = Image.new("RGB", (width, height), (11, 35, 28))
        dr = ImageDraw.Draw(im)
        dr.rounded_rectangle([width // 2 - 220, int(height * 0.68), width // 2 + 220, int(height * 0.77)], radius=36, fill=(148, 200, 76))
        dr.text((width // 2 - 360, int(height * 0.36)), headline[:48], fill=(255, 255, 255))
        dr.text((width // 2 - 360, int(height * 0.48)), subtitle[:68], fill=(180, 220, 205))
        dr.text((width // 2 - 140, int(height * 0.71)), cta_text[:34], fill=(11, 35, 28))
        im.save(png_out, format="PNG")
    render_sec = round(time.perf_counter() - t_ren, 3)

    return {
        "ok": True,
        "svg_path": str(svg_out),
        "svg_filename": svg_out.name,
        "png_path": str(png_out),
        "png_filename": png_out.name,
        "xml_swap_ms": swap_ms,
        "render_sec": render_sec,
        "render_mode": render_mode,
        "width": width,
        "height": height,
    }


def edit_nano_banana_image(
    source_image_path: str,
    edit_instruction: str,
    *,
    aspect_ratio: str | None = None,
    image_size: str = "2K",
    mask_image_path: str | None = None,
    output_mime_type: str = "image/png",
    output_path: str | None = None,
    client: Any = None,
    http_post: Callable[..., Any] | None = None,
) -> dict[str, Any]:
    """Edits/inpaints an image iteratively via Nano Banana 3 (lossless PNG or binary mask edit)."""
    if not source_image_path or not os.path.exists(source_image_path):
        return {
            "ok": False,
            "engine": "fallback_required",
            "error": f"Source image not found: {source_image_path}",
        }

    # Route directly to NB3 Binary Mask Edit when mask_image_path is provided
    if mask_image_path and os.path.exists(mask_image_path) and client is None:
        masked_res = inpaint_nb3_masked_image(
            source_image_path,
            mask_image_path,
            edit_instruction,
            output_path=output_path,
            http_post=http_post,
        )
        if masked_res.get("ok"):
            return masked_res

    edit_hash = hashlib.md5(f"{source_image_path}:{edit_instruction}".encode()).hexdigest()[:10]
    target = _resolve_output_path(output_path, f"nano_edit_{edit_hash}.png")
    model_name = get_image_model()

    # Use Vertex v1beta1 lossless PNG output when live NB3 without injected SDK mock client
    if (
        client is None
        and "nano-banana-3" in model_name.lower()
        and (
            http_post is not None
            or bool(get_gcp_project())
            or (os.environ.get("GOOGLE_GENAI_USE_VERTEXAI") or "").strip().lower() in {"1", "true", "yes"}
        )
    ):
        parts = [
            {"text": edit_instruction},
            _encode_rest_image_part(source_image_path, mime_type=_guess_mime(source_image_path, "image/png")),
        ]
        img_cfg_rest: dict[str, Any] = {
            "imageSize": image_size,
            "imageOutputOptions": {"mimeType": output_mime_type or "image/png"},
        }
        if aspect_ratio:
            img_cfg_rest["aspectRatio"] = aspect_ratio
        gen_cfg_rest = {
            "responseModalities": ["TEXT", "IMAGE"],
            "imageConfig": img_cfg_rest,
            "thinkingConfig": {"thinkingLevel": "MEDIUM"},
        }
        try:
            rest_res = call_nb3_vertex_v1beta1(
                [{"role": "user", "parts": parts}],
                gen_cfg_rest,
                model_name=model_name,
                http_post=http_post,
            )
            if rest_res.get("ok") and rest_res.get("media"):
                img_media = next(
                    (m for m in rest_res["media"] if m.get("mime_type", "").startswith("image/")),
                    rest_res["media"][0],
                )
                target.write_bytes(img_media["bytes"])
                with Image.open(target) as out_img:
                    width, height = out_img.size
                return {
                    "ok": True,
                    "engine": _engine_tag_for_image_model(model_name),
                    "model_used": model_name,
                    "path": str(target),
                    "filename": target.name,
                    "width": width,
                    "height": height,
                    "mime_type": img_media.get("mime_type") or "image/png",
                }
        except Exception:
            pass

    try:
        active_client = client or create_genai_client()
        with Image.open(source_image_path) as src_img:
            img_copy = src_img.copy()
        cfg_kwargs: dict[str, Any] = {"image_size": image_size}
        if aspect_ratio:
            cfg_kwargs["aspect_ratio"] = aspect_ratio
        chat_cfg = build_generate_content_config(
            model_name,
            image_config=types.ImageConfig(**cfg_kwargs),
        )
        chat = active_client.chats.create(model=model_name, config=chat_cfg)
        resp = with_genai_retry(lambda: chat.send_message([edit_instruction, img_copy]))
        img_bytes = _extract_image_bytes_from_response(resp)
        if not img_bytes:
            return {
                "ok": False,
                "engine": "fallback_required",
                "error": "No image bytes returned from Nano Banana edit chat",
            }
        target.write_bytes(img_bytes)
        with Image.open(target) as out_img:
            width, height = out_img.size
        return {
            "ok": True,
            "engine": _engine_tag_for_image_model(model_name),
            "model_used": model_name,
            "path": str(target),
            "filename": target.name,
            "width": width,
            "height": height,
        }
    except Exception as exc:
        return {"ok": False, "engine": "fallback_required", "error": str(exc)}


def _extract_media_from_interaction(interaction: Any, media_type: str) -> tuple[bytes, str]:
    """Extracts decoded media bytes and/or URI from an Interaction steps/output payload."""
    # 1. Check interaction.steps (canonical google-genai Interaction output)
    for step in getattr(interaction, "steps", None) or []:
        if getattr(step, "type", None) not in ("model_output", None):
            continue
        for item in getattr(step, "content", None) or []:
            if getattr(item, "type", None) == media_type:
                raw_data = getattr(item, "data", None)
                uri = getattr(item, "uri", None) or ""
                if raw_data:
                    return _decode_bytes_or_b64(raw_data), uri
                if uri:
                    return b"", uri

    # 2. Check convenience top-level properties (output_video / output_audio)
    prop_name = "output_video" if media_type == "video" else "output_audio"
    top_item = getattr(interaction, prop_name, None)
    if top_item is not None:
        raw_data = getattr(top_item, "data", None)
        uri = getattr(top_item, "uri", None) or ""
        if raw_data:
            return _decode_bytes_or_b64(raw_data), uri
        if uri:
            return b"", uri

    # 3. Check optional outputs list if provided by mocks
    for item in getattr(interaction, "outputs", None) or []:
        if getattr(item, "type", None) == media_type or hasattr(item, "data"):
            raw_data = getattr(item, "data", None)
            uri = getattr(item, "uri", None) or ""
            if raw_data:
                return _decode_bytes_or_b64(raw_data), uri
            if uri:
                return b"", uri

    return b"", ""


def _build_omni_input(
    prompt: str,
    task: str,
    reference_image_paths: list[str] | None,
    source_video_path: str | None,
    first_frame_path: str | None = None,
    last_frame_path: str | None = None,
) -> Any:
    ordered_refs: list[str] = []
    for candidate in [first_frame_path, *(reference_image_paths or []), last_frame_path]:
        if candidate and os.path.exists(candidate) and candidate not in ordered_refs:
            ordered_refs.append(candidate)
    has_video = bool(source_video_path and os.path.exists(source_video_path))
    if task == "text_to_video" and not ordered_refs and not has_video:
        return prompt

    payload: list[dict[str, Any]] = [{"type": "text", "text": prompt}]
    for img_path in ordered_refs:
        raw = Path(img_path).read_bytes()
        payload.append(
            {
                "type": "image",
                "mime_type": _guess_mime(img_path, "image/png"),
                "data": base64.b64encode(raw).decode("utf-8"),
            }
        )
    if has_video and source_video_path:
        raw_vid = Path(source_video_path).read_bytes()
        payload.append(
            {
                "type": "video",
                "mime_type": _guess_mime(source_video_path, "video/mp4"),
                "data": base64.b64encode(raw_vid).decode("utf-8"),
            }
        )
    return payload


def generate_omni_or_veo_video(
    prompt: str,
    *,
    task: str = "text_to_video",
    aspect_ratio: str = "16:9",
    duration_seconds: int = 8,
    resolution: str = "1080p",
    reference_image_paths: list[str] | None = None,
    first_frame_path: str | None = None,
    last_frame_path: str | None = None,
    source_video_path: str | None = None,
    previous_interaction_id: str | None = None,
    model_choice: str | None = None,
    output_path: str | None = None,
    log_callback: Callable[[str], None] | None = None,
    poll_interval: float = 5.0,
    max_wait_sec: float = 240.0,
    client: Any = None,
) -> dict[str, Any]:
    """Generates video via Gemini Omni 1.2 Flash (`interactions`) or Veo 3.1 (`generate_videos`)."""
    model_name = normalize_video_model_choice(model_choice)
    vid_hash = hashlib.md5(f"{model_name}:{prompt}:{aspect_ratio}".encode()).hexdigest()[:10]
    target = _resolve_output_path(output_path, f"genai_video_{vid_hash}.mp4")

    def _emit(msg: str) -> None:
        if log_callback:
            log_callback(msg)

    try:
        active_client = client or create_genai_client()
    except Exception as exc:
        return {
            "ok": False,
            "engine": "fallback_required",
            "model_used": model_name,
            "path": None,
            "uri": "",
            "error": str(exc),
        }

    # Path A: Gemini Omni via Interactions API (background=True)
    if model_name.startswith("gemini-omni"):
        valid_tasks = {"text_to_video", "image_to_video", "reference_to_video", "edit", "extend", "upscale"}
        omni_task = task if task in valid_tasks else "text_to_video"
        if omni_task == "text_to_video" and (
            (first_frame_path and os.path.exists(first_frame_path))
            or (last_frame_path and os.path.exists(last_frame_path))
        ):
            omni_task = "image_to_video"
        if previous_interaction_id and omni_task == "text_to_video":
            omni_task = "edit"
        omni_res = resolution.lower() if resolution.lower() in {"360p", "720p", "1080p", "4k"} else "1080p"
        omni_dur_val = max(3, min(15, int(duration_seconds)))
        omni_input = _build_omni_input(
            prompt,
            omni_task,
            reference_image_paths,
            source_video_path,
            first_frame_path=first_frame_path,
            last_frame_path=last_frame_path,
        )

        try:
            _emit(
                f"Submitting {model_name} interaction ({omni_task}, {aspect_ratio}, {omni_dur_val}s, {omni_res}"
                + (f", prev={previous_interaction_id}" if previous_interaction_id else "")
                + ")..."
            )
            create_kwargs: dict[str, Any] = {
                "model": model_name,
                "input": omni_input,
                "background": True,
                "generation_config": interactions.GenerationConfig(
                    video_config=interactions.VideoConfig(task=omni_task)
                ),
                "response_format": interactions.VideoResponseFormat(
                    aspect_ratio=aspect_ratio if aspect_ratio in {"16:9", "9:16"} else "16:9",
                    duration=f"{omni_dur_val}s",
                    resolution=omni_res,
                ),
            }
            if previous_interaction_id:
                create_kwargs["previous_interaction_id"] = previous_interaction_id
            try:
                interaction = with_genai_retry(
                    lambda: active_client.interactions.create(**create_kwargs)
                )
            except Exception as first_exc:
                # Some Vertex Gemini Omni previews reject nested VideoResponseFormat/VideoConfig; retry lean payload.
                if any(tok in str(first_exc).lower() for tok in ("400", "invalid", "unknown", "unexpected", "schema")):
                    lean_kwargs: dict[str, Any] = {
                        "model": model_name,
                        "input": omni_input,
                        "background": True,
                    }
                    if previous_interaction_id:
                        lean_kwargs["previous_interaction_id"] = previous_interaction_id
                    interaction = with_genai_retry(
                        lambda: active_client.interactions.create(**lean_kwargs)
                    )
                else:
                    raise
            started = time.monotonic()
            while getattr(interaction, "status", None) not in ("completed", "failed", "cancelled"):
                if time.monotonic() - started > max_wait_sec:
                    return {
                        "ok": False,
                        "engine": "gemini_omni_1.2",
                        "model_used": model_name,
                        "path": None,
                        "uri": "",
                        "error": f"Interaction timed out after {max_wait_sec}s",
                    }
                _emit(f"Polling {model_name} interaction {getattr(interaction, 'id', '')} (status={getattr(interaction, 'status', '')})...")
                if poll_interval > 0:
                    time.sleep(poll_interval)
                interaction = active_client.interactions.get(id=interaction.id)

            if getattr(interaction, "status", None) != "completed":
                errs = getattr(interaction, "errors", None)
                return {
                    "ok": False,
                    "engine": "gemini_omni_1.2",
                    "model_used": model_name,
                    "path": None,
                    "uri": "",
                    "error": f"Interaction status={interaction.status}: {errs}",
                }

            vid_bytes, vid_uri = _extract_media_from_interaction(interaction, "video")
            written_path: str | None = None
            if vid_bytes:
                target.write_bytes(vid_bytes)
                written_path = str(target)
            elif vid_uri and vid_uri.startswith(("https://", "http://")):
                try:
                    dl_headers: dict[str, str] = {}
                    try:
                        tok, _ = _get_vertex_bearer_token()
                        if tok:
                            dl_headers["Authorization"] = f"Bearer {tok}"
                    except Exception:
                        pass
                    dl_resp = requests.get(vid_uri, headers=dl_headers, timeout=60)
                    if dl_resp.status_code == 200 and len(dl_resp.content) > 1024:
                        target.write_bytes(dl_resp.content)
                        written_path = str(target)
                except Exception:
                    written_path = None
            elif not vid_uri:
                return {
                    "ok": False,
                    "engine": "gemini_omni_1.2",
                    "model_used": model_name,
                    "path": None,
                    "uri": "",
                    "error": "Completed interaction contained neither inline video bytes nor URI",
                }
            return {
                "ok": True,
                "engine": "gemini_omni_1.2",
                "model_used": model_name,
                "task_used": omni_task,
                "interaction_id": getattr(interaction, "id", None),
                "previous_interaction_id": previous_interaction_id,
                "path": written_path,
                "filename": target.name if written_path else None,
                "uri": vid_uri,
                "error": None,
            }
        except Exception as exc:
            return {
                "ok": False,
                "engine": "fallback_required",
                "model_used": model_name,
                "path": None,
                "uri": "",
                "error": str(exc),
            }

    # Path B: Veo 3.1 via models.generate_videos + operations polling
    clamped_dur = 4 if duration_seconds <= 5 else (6 if duration_seconds <= 7 else 8)
    first_image = None
    for ref_path in reference_image_paths or []:
        if ref_path and os.path.exists(ref_path):
            first_image = types.Image.from_file(location=ref_path)
            break

    try:
        _emit(f"Submitting {model_name} Veo video operation ({aspect_ratio}, {clamped_dur}s)...")
        op_kwargs: dict[str, Any] = {
            "model": model_name,
            "prompt": prompt,
            "config": types.GenerateVideosConfig(
                aspect_ratio=aspect_ratio if aspect_ratio in {"16:9", "9:16"} else "16:9",
                duration_seconds=clamped_dur,
                number_of_videos=1,
            ),
        }
        if first_image is not None:
            op_kwargs["image"] = first_image

        operation = with_genai_retry(lambda: active_client.models.generate_videos(**op_kwargs))
        started = time.monotonic()
        while not getattr(operation, "done", False):
            if time.monotonic() - started > max_wait_sec:
                return {
                    "ok": False,
                    "engine": "veo_3.1",
                    "model_used": model_name,
                    "path": None,
                    "uri": "",
                    "error": f"Veo operation timed out after {max_wait_sec}s",
                }
            _emit(f"Polling {model_name} operation {getattr(operation, 'name', '')}...")
            if poll_interval > 0:
                time.sleep(poll_interval)
            operation = active_client.operations.get(operation)

        op_err = getattr(operation, "error", None)
        if op_err:
            return {
                "ok": False,
                "engine": "veo_3.1",
                "model_used": model_name,
                "path": None,
                "uri": "",
                "error": str(op_err),
            }

        res_obj = getattr(operation, "result", None) or getattr(operation, "response", None)
        gen_vids = getattr(res_obj, "generated_videos", None) or []
        if not gen_vids:
            return {
                "ok": False,
                "engine": "veo_3.1",
                "model_used": model_name,
                "path": None,
                "uri": "",
                "error": "Veo operation returned no generated_videos",
            }
        vid_obj = getattr(gen_vids[0], "video", None)
        vid_bytes = _decode_bytes_or_b64(getattr(vid_obj, "video_bytes", None))
        vid_uri = getattr(vid_obj, "uri", None) or ""
        written_path = None
        if vid_bytes:
            target.write_bytes(vid_bytes)
            written_path = str(target)
        return {
            "ok": True,
            "engine": "veo_3.1",
            "model_used": model_name,
            "path": written_path,
            "filename": target.name if written_path else None,
            "uri": vid_uri,
            "error": None,
        }
    except Exception as exc:
        return {
            "ok": False,
            "engine": "fallback_required",
            "model_used": model_name,
            "path": None,
            "uri": "",
            "error": str(exc),
        }


def normalize_gemini_tts_voice(voice_name: str) -> str:
    """Normalizes legacy Chirp 3 HD voice names into native Gemini 3.8 TTS voice names."""
    raw = (voice_name or "Aoede").strip()
    mapped = _LEGACY_CHIRP_TO_GEMINI_VOICE.get(raw.lower())
    if mapped:
        return mapped
    if raw in _NATIVE_GEMINI_VOICES:
        return raw
    for native in _NATIVE_GEMINI_VOICES:
        if raw.lower().endswith(f"-{native.lower()}") or raw.lower() == native.lower():
            return native
    return "Aoede"


def synthesize_native_tts(
    text: str,
    *,
    voice_name: str = "Aoede",
    style: str = "confident, clear studio commercial narration",
    fast: bool = False,
    multi_speaker_turns: list[dict[str, str]] | None = None,
    output_path: str | None = None,
    client: Any = None,
) -> dict[str, Any]:
    """Synthesizes native WAV audio via `gemini-3.8-flash-tts` / `gemini-3.8-flash-lite-tts`."""
    tts_model = get_tts_fast_model() if fast else get_tts_model()
    norm_voice = normalize_gemini_tts_voice(voice_name)
    tts_hash = hashlib.md5(f"{tts_model}:{norm_voice}:{text}".encode()).hexdigest()[:10]
    target = _resolve_output_path(output_path, f"native_tts_{tts_hash}.wav")

    try:
        active_client = client or create_genai_client()
    except Exception as exc:
        return {
            "ok": False,
            "engine": "fallback_required",
            "model_used": tts_model,
            "voice_used": norm_voice,
            "error": str(exc),
        }

    if multi_speaker_turns:
        speaker_voices: dict[str, str] = {}
        parts: list[types.Part] = []
        for turn in multi_speaker_turns:
            spk = (turn.get("speaker") or "Speaker1").strip()
            t_voice = normalize_gemini_tts_voice(turn.get("voice") or norm_voice)
            if spk not in speaker_voices and len(speaker_voices) < 2:
                speaker_voices[spk] = t_voice
            parts.append(
                types.Part(
                    text=turn.get("text", ""),
                    speech_metadata=types.SpeechMetadata(
                        speaker=spk,
                        style=turn.get("style") or style,
                    ),
                )
            )
        speech_cfg = types.SpeechConfig(
            multi_speaker_voice_config=types.MultiSpeakerVoiceConfig(
                speaker_voice_configs=[
                    types.SpeakerVoiceConfig(
                        speaker=spk,
                        voice_config=types.VoiceConfig(
                            prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=v)
                        ),
                    )
                    for spk, v in speaker_voices.items()
                ]
            )
        )
        content_obj = types.Content(role="user", parts=parts)
    else:
        speech_cfg = types.SpeechConfig(
            voice_config=types.VoiceConfig(
                prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=norm_voice)
            )
        )
        content_obj = types.Content(
            role="user",
            parts=[
                types.Part(
                    text=text,
                    speech_metadata=types.SpeechMetadata(style=style),
                )
            ],
        )

    cfg = build_generate_content_config(
        tts_model,
        response_modalities=["AUDIO"],
        speech_config=speech_cfg,
    )

    try:
        resp = with_genai_retry(
            lambda: active_client.models.generate_content(
                model=tts_model,
                contents=[content_obj],
                config=cfg,
            )
        )
        audio_bytes = _extract_image_bytes_from_response(resp)
        if not audio_bytes:
            return {
                "ok": False,
                "engine": "fallback_required",
                "model_used": tts_model,
                "voice_used": norm_voice,
                "error": "TTS model returned no inline audio bytes",
            }
        target.write_bytes(audio_bytes)
        return {
            "ok": True,
            "engine": "gemini_native_tts",
            "model_used": tts_model,
            "voice_used": norm_voice,
            "multi_speaker": bool(multi_speaker_turns),
            "path": str(target),
            "filename": target.name,
            "bytes_written": len(audio_bytes),
        }
    except Exception as exc:
        return {
            "ok": False,
            "engine": "fallback_required",
            "model_used": tts_model,
            "voice_used": norm_voice,
            "error": str(exc),
        }


def synthesize_native_lyria_music(
    prompt: str,
    *,
    duration_mode: str = "clip",
    output_path: str | None = None,
    client: Any = None,
) -> dict[str, Any]:
    """Synthesizes instrumental audio/mp3 bed via Lyria 3 (`lyria-3-clip-preview` / `lyria-3-pro-preview`)."""
    model_name = get_music_pro_model() if duration_mode == "pro" else get_music_model()
    mus_hash = hashlib.md5(f"{model_name}:{prompt}".encode()).hexdigest()[:10]
    target = _resolve_output_path(output_path, f"lyria3_{mus_hash}.mp3")

    try:
        active_client = client or create_genai_client(location="global")
        interaction = with_genai_retry(
            lambda: active_client.interactions.create(
                model=model_name,
                input=prompt,
            )
        )
        audio_bytes, audio_uri = _extract_media_from_interaction(interaction, "audio")
        if not audio_bytes:
            return {
                "ok": False,
                "engine": "fallback_required",
                "model_used": model_name,
                "uri": audio_uri,
                "error": "Lyria interaction returned no audio bytes",
            }
        target.write_bytes(audio_bytes)
        return {
            "ok": True,
            "engine": "lyria_3",
            "model_used": model_name,
            "path": str(target),
            "filename": target.name,
            "uri": audio_uri,
            "bytes_written": len(audio_bytes),
        }
    except Exception as exc:
        return {
            "ok": False,
            "engine": "fallback_required",
            "model_used": model_name,
            "uri": "",
            "error": str(exc),
        }
