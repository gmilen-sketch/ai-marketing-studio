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

"""Unit tests for Phase 2 native GenAI media engines and Phase 4 VLM judge + Embedding 2 vault."""

from __future__ import annotations

import base64
import io
import json
import os
from types import SimpleNamespace
from unittest.mock import MagicMock

from fastapi import FastAPI
from fastapi.testclient import TestClient
from PIL import Image

from app.genai_media_engines import (
    edit_nano_banana_image,
    generate_nano_banana_image,
    generate_omni_or_veo_video,
    normalize_gemini_tts_voice,
    synthesize_native_lyria_music,
    synthesize_native_tts,
)
from app.studio_api import router as studio_router
from app.vault_embedding_index import BrandVaultEmbeddingIndex
from app.vlm_visual_judge import (
    evaluate_creative_with_vlm_judge,
    generate_and_judge_variations,
)


def _make_png_bytes(color=(150, 203, 76), size=(1200, 720)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", size, color=color).save(buf, format="PNG")
    return buf.getvalue()


def _build_client() -> TestClient:
    api = FastAPI()
    api.include_router(studio_router)
    return TestClient(api)


def test_nano_banana_image_generate_and_multiturn_edit(tmp_path):
    png_bytes = _make_png_bytes((20, 40, 80), (640, 360))
    mock_client = MagicMock()
    mock_client.models.generate_content.return_value = SimpleNamespace(
        parts=[SimpleNamespace(text="ok", inline_data=SimpleNamespace(data=png_bytes))]
    )

    out_path = tmp_path / "hero.png"
    res = generate_nano_banana_image(
        "CloudHost Cloud C4D speed visual",
        aspect_ratio="16:9",
        image_size="2K",
        output_path=str(out_path),
        client=mock_client,
    )
    assert res["ok"] is True
    assert res["engine"] == "nano_banana_3"
    assert res["model_used"] == "gemini-nano-banana-3"
    assert out_path.exists()
    assert res["width"] == 640 and res["height"] == 360

    call_kw = mock_client.models.generate_content.call_args.kwargs
    assert call_kw["model"] == "gemini-nano-banana-3"
    assert call_kw["config"].image_config.aspect_ratio == "16:9"
    assert call_kw["config"].image_config.image_size == "2K"

    # Fast mode + fallback chain verification (first fallback is gemini-nano-banana-2.1)
    mock_fast_client = MagicMock()
    mock_fast_client.models.generate_content.side_effect = [
        RuntimeError("transient failure"),
        SimpleNamespace(parts=[SimpleNamespace(inline_data=SimpleNamespace(data=png_bytes))]),
    ]
    res_fast = generate_nano_banana_image(
        "Fast preview",
        fast=True,
        output_path=str(tmp_path / "fast.png"),
        client=mock_fast_client,
    )
    assert res_fast["ok"] is True
    assert res_fast["model_used"] == "gemini-nano-banana-2.1"

    # Multi-turn edit via client.chats.create
    edited_bytes = _make_png_bytes((10, 200, 120), (640, 360))
    mock_chat = MagicMock()
    mock_chat.send_message.return_value = SimpleNamespace(
        parts=[SimpleNamespace(inline_data=SimpleNamespace(data=edited_bytes))]
    )
    mock_client.chats.create.return_value = mock_chat

    edited_path = tmp_path / "edited.png"
    edit_res = edit_nano_banana_image(
        str(out_path),
        "Add emerald trust badge in corner",
        output_path=str(edited_path),
        client=mock_client,
    )
    assert edit_res["ok"] is True
    assert edit_res["model_used"] == "gemini-nano-banana-3"
    assert edited_path.exists()
    mock_client.chats.create.assert_called_once()
    sent_payload = mock_chat.send_message.call_args.args[0]
    assert sent_payload[0] == "Add emerald trust badge in corner"
    assert isinstance(sent_payload[1], Image.Image)


def test_omni_and_veo_video_engines_polling(tmp_path):
    ref_img = tmp_path / "frame1.png"
    ref_img.write_bytes(_make_png_bytes((15, 23, 42), (320, 180)))

    fake_mp4 = b"\x00\x00\x00\x18ftypmp42"
    fake_b64 = base64.b64encode(fake_mp4).decode("utf-8")

    # 1. Gemini Omni 1.2 Flash via client.interactions.create(background=True) + polling
    mock_omni = MagicMock()
    mock_omni.interactions.create.return_value = SimpleNamespace(
        id="inter_123", status="in_progress", steps=[]
    )
    mock_omni.interactions.get.side_effect = [
        SimpleNamespace(id="inter_123", status="in_progress", steps=[]),
        SimpleNamespace(
            id="inter_123",
            status="completed",
            steps=[
                SimpleNamespace(
                    type="model_output",
                    content=[SimpleNamespace(type="video", data=fake_b64, uri="")],
                )
            ],
        ),
    ]
    logs: list[str] = []
    omni_out = tmp_path / "omni.mp4"
    res_omni = generate_omni_or_veo_video(
        "Smooth cloud infrastructure flythrough",
        task="image_to_video",
        aspect_ratio="16:9",
        duration_seconds=8,
        resolution="1080p",
        reference_image_paths=[str(ref_img)],
        model_choice="gemini-omni-flash-preview",
        output_path=str(omni_out),
        log_callback=logs.append,
        poll_interval=0.0,
        client=mock_omni,
    )
    assert res_omni["ok"] is True
    assert res_omni["engine"] == "gemini_omni_1.2"
    assert res_omni["model_used"] == "gemini-omni-1.2-flash"
    assert omni_out.read_bytes() == fake_mp4
    assert any("Polling" in line for line in logs)

    create_kw = mock_omni.interactions.create.call_args.kwargs
    assert create_kw["model"] == "gemini-omni-1.2-flash"
    assert create_kw["background"] is True
    assert create_kw["generation_config"].video_config.task == "image_to_video"
    assert create_kw["response_format"].resolution == "1080p"
    assert create_kw["input"][1]["type"] == "image"

    # 2. Veo 3.1 via models.generate_videos + operations polling
    mock_veo = MagicMock()
    op_pending = SimpleNamespace(done=False, name="op_veo_1")
    op_done = SimpleNamespace(
        done=True,
        name="op_veo_1",
        error=None,
        result=SimpleNamespace(
            generated_videos=[
                SimpleNamespace(
                    video=SimpleNamespace(
                        video_bytes=fake_mp4,
                        uri="gs://bucket/veo.mp4",
                    )
                )
            ]
        ),
    )
    mock_veo.models.generate_videos.return_value = op_pending
    mock_veo.operations.get.return_value = op_done

    veo_out = tmp_path / "veo.mp4"
    res_veo = generate_omni_or_veo_video(
        "Datacenter telemetry tracking shot",
        aspect_ratio="9:16",
        duration_seconds=7,  # clamped to 6
        model_choice="veo-3.1-lite",
        output_path=str(veo_out),
        poll_interval=0.0,
        client=mock_veo,
    )
    assert res_veo["ok"] is True
    assert res_veo["engine"] == "veo_3.1"
    assert res_veo["model_used"] == "veo-3.1-fast-generate-001"
    assert veo_out.read_bytes() == fake_mp4
    veo_kw = mock_veo.models.generate_videos.call_args.kwargs
    assert veo_kw["model"] == "veo-3.1-fast-generate-001"
    assert veo_kw["config"].duration_seconds == 6
    assert veo_kw["config"].aspect_ratio == "9:16"


def test_native_tts_single_multispeaker_and_lyria_music(tmp_path):
    assert normalize_gemini_tts_voice("en-US-Chirp3-HD-Aoede") == "Aoede"
    assert normalize_gemini_tts_voice("de-DE-Chirp3-HD-Gradius") == "Puck"
    assert normalize_gemini_tts_voice("es-ES-Chirp3-HD-Euterpe") == "Leda"
    assert normalize_gemini_tts_voice("Kore") == "Kore"

    wav_bytes = b"RIFFxxxxWAVEfmt "
    mock_client = MagicMock()
    mock_client.models.generate_content.return_value = SimpleNamespace(
        candidates=[
            SimpleNamespace(
                content=SimpleNamespace(
                    parts=[SimpleNamespace(inline_data=SimpleNamespace(data=wav_bytes))]
                )
            )
        ]
    )

    # Single-speaker TTS with SpeechMetadata
    single_out = tmp_path / "single.wav"
    res_single = synthesize_native_tts(
        "Pages load in 190 milliseconds.",
        voice_name="en-US-Chirp3-HD-Aoede",
        style="warm studio narration",
        output_path=str(single_out),
        client=mock_client,
    )
    assert res_single["ok"] is True
    assert res_single["voice_used"] == "Aoede"
    assert res_single["model_used"] == "gemini-3.8-flash-tts"
    assert single_out.read_bytes() == wav_bytes
    call_kw = mock_client.models.generate_content.call_args.kwargs
    assert call_kw["contents"][0].parts[0].speech_metadata.style == "warm studio narration"
    assert call_kw["config"].speech_config.voice_config.prebuilt_voice_config.voice_name == "Aoede"

    # Two-speaker TTS with MultiSpeakerVoiceConfig
    multi_out = tmp_path / "dialogue.wav"
    res_multi = synthesize_native_tts(
        "",
        fast=True,
        multi_speaker_turns=[
            {"speaker": "Alex", "voice": "Kore", "style": "energetic", "text": "Ready for 3X speed?"},
            {"speaker": "Sam", "voice": "Puck", "style": "warm", "text": "Deployed in 3 seconds."},
        ],
        output_path=str(multi_out),
        client=mock_client,
    )
    assert res_multi["ok"] is True
    assert res_multi["multi_speaker"] is True
    assert res_multi["model_used"] == "gemini-3.8-flash-lite-tts"
    multi_kw = mock_client.models.generate_content.call_args.kwargs
    spk_cfgs = multi_kw["config"].speech_config.multi_speaker_voice_config.speaker_voice_configs
    assert len(spk_cfgs) == 2
    assert spk_cfgs[0].speaker == "Alex"
    assert multi_kw["contents"][0].parts[1].speech_metadata.speaker == "Sam"

    # Lyria 3 music generation via client.interactions.create
    mp3_bytes = b"ID3fake_mp3_data"
    mock_client.interactions.create.return_value = SimpleNamespace(
        id="lyria_1",
        status="completed",
        steps=[
            SimpleNamespace(
                type="model_output",
                content=[SimpleNamespace(type="audio", data=base64.b64encode(mp3_bytes).decode(), uri="")],
            )
        ],
    )
    mus_out = tmp_path / "bed.mp3"
    res_mus = synthesize_native_lyria_music(
        "Uplifting electronic corporate bed, no vocals",
        duration_mode="clip",
        output_path=str(mus_out),
        client=mock_client,
    )
    assert res_mus["ok"] is True
    assert res_mus["engine"] == "lyria_3"
    assert res_mus["model_used"] == "lyria-3-clip-preview"
    assert mus_out.read_bytes() == mp3_bytes


def test_vlm_visual_judge_retry_loop_and_routes(tmp_path):
    c1 = tmp_path / "cand1.png"
    c2 = tmp_path / "cand2.png"
    c1.write_bytes(_make_png_bytes((20, 40, 80), (1200, 720)))
    c2.write_bytes(_make_png_bytes((150, 203, 76), (1200, 720)))

    # Mock VLM critic response: verify ThinkingConfig HIGH + include_thoughts=True
    mock_vlm = MagicMock()
    r1 = {
        "candidates": [
            {
                "index": 0,
                "brand_fidelity": 62,
                "typography_safe_zone": 65,
                "visual_hierarchy": 60,
                "cta_clarity": 58,
                "overall_score": 61,
                "verdict": "RETRY",
                "critique": "Low headline contrast",
                "prompt_correction_hint": "Increase white headline contrast on dark slate card",
            },
            {
                "index": 1,
                "brand_fidelity": 74,
                "typography_safe_zone": 72,
                "visual_hierarchy": 75,
                "cta_clarity": 70,
                "overall_score": 73,
                "verdict": "RETRY",
                "critique": "CTA slightly muted",
                "prompt_correction_hint": "Use high-contrast emerald CTA pill in safe zone",
            },
        ]
    }
    r2 = {
        "candidates": [
            {
                "index": 0,
                "brand_fidelity": 92,
                "typography_safe_zone": 90,
                "visual_hierarchy": 91,
                "cta_clarity": 94,
                "overall_score": 92,
                "verdict": "PASS",
                "critique": "Crisp hierarchy and brand safe-zone compliance",
                "prompt_correction_hint": "",
            },
            {
                "index": 1,
                "brand_fidelity": 86,
                "typography_safe_zone": 87,
                "visual_hierarchy": 85,
                "cta_clarity": 84,
                "overall_score": 86,
                "verdict": "PASS",
                "critique": "Solid variant",
                "prompt_correction_hint": "",
            },
        ]
    }
    mock_vlm.models.generate_content.side_effect = [
        SimpleNamespace(
            text=json.dumps(r1),
            candidates=[
                SimpleNamespace(
                    content=SimpleNamespace(
                        parts=[
                            SimpleNamespace(thought=True, text="Checking safe zone contrast..."),
                            SimpleNamespace(thought=False, text=json.dumps(r1)),
                        ]
                    )
                )
            ],
        ),
        SimpleNamespace(
            text=json.dumps(r2),
            candidates=[
                SimpleNamespace(
                    content=SimpleNamespace(
                        parts=[
                            SimpleNamespace(thought=True, text="Contrast now passes WCAG & brand gate."),
                            SimpleNamespace(thought=False, text=json.dumps(r2)),
                        ]
                    )
                )
            ],
        ),
    ]

    prompts_seen: list[str] = []

    def _gen_fn(prompt: str, idx: int, attempt: int, ratio: str) -> str:
        prompts_seen.append(prompt)
        return str(c1 if idx == 0 else c2)

    loop_res = generate_and_judge_variations(
        "CloudHost Black Friday Banner",
        num_variations=2,
        judge_threshold=85,
        max_judge_retries=1,
        generator_fn=_gen_fn,
        judge_fn=lambda paths, **kw: evaluate_creative_with_vlm_judge(
            paths, client=mock_vlm, **{k: v for k, v in kw.items() if k != "client"}
        ),
    )
    assert loop_res["passed_gate"] is True
    assert loop_res["attempts"] == 2
    assert loop_res["winner"]["overall_score"] == 92
    assert loop_res["variations"][0]["rank"] == 1
    assert "emerald CTA pill" in prompts_seen[-1]
    vlm_cfg = mock_vlm.models.generate_content.call_args.kwargs["config"]
    assert vlm_cfg.thinking_config.include_thoughts is True
    assert str(vlm_cfg.thinking_config.thinking_level).endswith("HIGH")

    # Deterministic offline fallback
    offline = evaluate_creative_with_vlm_judge([str(c2)], prompt="CloudHost Banner", client=None)
    assert offline["judge_mode"] == "deterministic_offline_fallback"
    assert offline["best_candidate"]["overall_score"] > 0

    # HTTP routes: /media/judge_variations, /images/generate (with enable_vlm_judge), and traversal rejection
    client = _build_client()
    r_http = client.post(
        "/api/studio/media/judge_variations",
        json={
            "prompt": "CloudHost 3X Speed Banner",
            "num_variations": 2,
            "judge_threshold": 50,
            "max_judge_retries": 0,
        },
    )
    assert r_http.status_code == 200
    assert r_http.json()["winner"]["overall_score"] > 0

    r_gen_judge = client.post(
        "/api/studio/images/generate",
        json={
            "asset_type": "speed",
            "prompt_text": "CloudHost 190ms NVMe",
            "enable_vlm_judge": True,
            "judge_threshold": 50,
        },
    )
    assert r_gen_judge.status_code == 200
    assert "vlm_judge" in r_gen_judge.json()

    r_bad = client.post(
        "/api/studio/media/judge_variations",
        json={"prompt": "test", "image_paths": ["/media/../../app/auth.py"]},
    )
    assert r_bad.status_code == 403


def test_vault_embedding_index_mocked_and_offline_endpoints(tmp_path):
    idx_file = tmp_path / "vault_embeddings_v1.json"

    # 1. Mocked gemini-embedding-2 client
    mock_embed_client = MagicMock()

    def _fake_embed(*, model, contents, config):
        vecs = []
        for c in contents:
            txt = str(c).lower()
            if "woo" in txt or "ecommerce" in txt or "cart" in txt:
                vecs.append([0.95, 0.05] + [0.0] * 766)
            elif "security" in txt or "waf" in txt or "shield" in txt:
                vecs.append([0.05, 0.95] + [0.0] * 766)
            else:
                vecs.append([0.5, 0.5] + [0.0] * 766)
        return SimpleNamespace(embeddings=[SimpleNamespace(values=v) for v in vecs])

    mock_embed_client.models.embed_content.side_effect = _fake_embed

    idx = BrandVaultEmbeddingIndex(index_path=idx_file)
    reidx = idx.reindex(force=True, client=mock_embed_client)
    assert reidx["status"] == "success"
    assert reidx["embedding_mode"] == "gemini-embedding-2"
    assert reidx["count"] > 10
    assert idx_file.is_file()

    search_res = idx.search(
        "WooCommerce checkout speed holiday surge",
        asset_type="video",
        top_k=3,
        similarity_threshold=0.25,
        client=mock_embed_client,
    )
    assert search_res["embedding_mode"] == "gemini-embedding-2"
    assert search_res["cache_hit"] is True
    assert search_res["latency_ms"] < 1000.0
    assert len(search_res["hits"]) >= 1
    assert search_res["hits"][0]["similarity_score"] >= 0.25

    # Check embed_content config output_dimensionality == 768
    embed_kw = mock_embed_client.models.embed_content.call_args.kwargs
    assert embed_kw["model"] == "gemini-embedding-2"
    assert embed_kw["config"].output_dimensionality == 768

    # 2. Offline lexical fallback
    idx_offline = BrandVaultEmbeddingIndex(index_path=tmp_path / "vault_offline.json")
    off_reidx = idx_offline.reindex(force=True, client=None)
    assert off_reidx["embedding_mode"] == "lexical_fallback"
    off_search = idx_offline.search(
        "CloudHost WooCommerce Holiday Surge",
        top_k=5,
        similarity_threshold=0.2,
        client=None,
    )
    assert off_search["embedding_mode"] == "lexical_fallback"
    assert off_search["cache_hit"] is True
    assert any("woo" in (h["title"] or "").lower() for h in off_search["hits"])

    # 3. HTTP endpoints: /vault/reindex & /vault/semantic_search
    client = _build_client()
    r_reidx = client.post("/api/studio/vault/reindex")
    assert r_reidx.status_code == 200
    assert r_reidx.json()["count"] > 10

    r_search = client.post(
        "/api/studio/vault/semantic_search",
        json={"query": "AI Security Shield defense", "asset_type": "video", "top_k": 4},
    )
    assert r_search.status_code == 200
    payload = r_search.json()
    assert payload["status"] == "success"
    assert payload["latency_ms"] < 1000.0
    assert len(payload["hits"]) >= 1


def test_studio_routes_wire_native_engines_with_mocked_and_offline_fallbacks(tmp_path, monkeypatch):
    import app.genai_media_engines as media_eng
    import app.image_studio as img_studio

    png_bytes = _make_png_bytes((30, 60, 120), (640, 360))
    mock_client = MagicMock()
    mock_client.models.generate_content.return_value = SimpleNamespace(
        parts=[SimpleNamespace(inline_data=SimpleNamespace(data=png_bytes))]
    )
    monkeypatch.setattr(media_eng, "create_genai_client", lambda *a, **k: mock_client)

    created_files: list[str] = []
    # image_studio.generate_campaign_asset with engine="nano_banana" + overlay
    nb_fn = img_studio.generate_campaign_asset(
        "speed",
        "CloudHost Cloud C4D test",
        engine="nano_banana",
        apply_brand_overlay=True,
    )
    assert nb_fn.startswith("asset_nb_")
    assert (media_eng.MEDIA_DIR / nb_fn).exists()
    created_files.extend([str(media_eng.MEDIA_DIR / nb_fn), str(media_eng.PROJECT_DIR / nb_fn)])

    # /video/produce with render_mode="omni" mocked to succeed
    fake_mp4 = tmp_path / "omni_produced.mp4"
    fake_mp4.write_bytes(b"\x00\x00\x00\x18ftypmp42")
    monkeypatch.setattr(
        media_eng,
        "generate_omni_or_veo_video",
        lambda prompt, **kw: {
            "ok": True,
            "engine": "gemini_omni_1.2",
            "model_used": "gemini-omni-1.2-flash",
            "path": kw.get("output_path"),
            "uri": "",
        },
    )

    client = _build_client()
    r_prod = client.post(
        "/api/studio/video/produce",
        json={
            "aspect_ratio": "16:9",
            "variant_id": "variant_1",
            "model_choice": "gemini-omni-flash-preview",
            "render_mode": "omni",
            "edit_prompt": "CloudHost C4D launch",
        },
    )
    assert r_prod.status_code == 200
    d_prod = r_prod.json()
    assert d_prod["engine"] == "gemini_omni_1.2"
    assert d_prod["model_used"] == "gemini-omni-1.2-flash"

    r_i2v = client.post(
        "/api/studio/images/to-video",
        json={
            "image_url": f"/media/{nb_fn}",
            "prompt_text": "Animate server dashboard",
            "render_mode": "omni",
            "model_choice": "gemini-omni-1.2-flash",
            "duration_seconds": 6,
        },
    )
    assert r_i2v.status_code == 200
    assert r_i2v.json()["engine"] == "gemini_omni_1.2"
    assert r_i2v.json()["model_used"] == "gemini-omni-1.2-flash"

    # /images/inpaint offline fallback stays green
    r_inpaint = client.post(
        "/api/studio/images/inpaint",
        json={"image_url": f"/media/{nb_fn}", "prompt": "Verified Badge", "engine": "pillow"},
    )
    assert r_inpaint.status_code == 200
    inp_url = r_inpaint.json()["image_url"]
    assert inp_url.startswith("/media/asset_inpaint_")
    inp_bn = inp_url.split("/")[-1]
    created_files.extend([str(media_eng.MEDIA_DIR / inp_bn), str(media_eng.PROJECT_DIR / inp_bn)])
    for fp in created_files:
        try:
            if os.path.exists(fp):
                os.remove(fp)
        except OSError:
            pass


def test_nb3_v1beta1_cutout_mask_upscale_svg_and_studio_routes(tmp_path):
    """Verifies Dec 8 Nano Banana 3 wire contracts (RGBA cutout + alpha floor, binary mask, 4K upscale, SVG localization) & REST routes."""
    from app.genai_media_engines import (
        MEDIA_DIR,
        clean_transparent_alpha_floor,
        generate_nb3_layered_svg,
        generate_nb3_transparent_cutout,
        inpaint_nb3_masked_image,
        localize_nb3_svg_card,
        upscale_nb3_image,
    )

    # 1. RGBA cutout with faint corner noise -> alpha < 10 clamped to 0
    rgba_buf = io.BytesIO()
    rgba_im = Image.new("RGBA", (64, 64), (10, 20, 30, 5))
    for y in range(16, 48):
        for x in range(16, 48):
            rgba_im.putpixel((x, y), (148, 200, 76, 255))
    rgba_im.save(rgba_buf, format="PNG")
    rgba_b64 = base64.b64encode(rgba_buf.getvalue()).decode("ascii")

    captured_payloads: list[dict] = []

    def fake_post(url, headers=None, json=None, timeout=None):
        captured_payloads.append({"url": url, "json": json})
        img_cfg = (json or {}).get("generationConfig", {}).get("imageConfig", {})
        if img_cfg.get("task") == "SVG_LAYERING":
            svg_raw = (
                '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1920 1080">'
                '<g id="bg"><rect width="1920" height="1080" fill="#0B231C"/></g>'
                '<g id="copy"><text x="960" y="240">CLOUDHOST</text>'
                '<text x="960" y="340">BADGE</text>'
                '<text x="960" y="460">Old Headline</text>'
                '<text x="960" y="560">Old Sub</text>'
                '<rect x="780" y="690" width="360" height="76" rx="38" fill="#94C84C"/>'
                '<text x="960" y="738">Start Now</text></g></svg>'
            ).encode("utf-8")
            parts = [
                {"inlineData": {"mimeType": "image/svg+xml", "data": base64.b64encode(svg_raw).decode("ascii")}},
                {"inlineData": {"mimeType": "image/png", "data": rgba_b64}},
            ]
        else:
            parts = [{"inlineData": {"mimeType": "image/png", "data": rgba_b64}}]
        return SimpleNamespace(
            status_code=200,
            text="ok",
            json=lambda: {"candidates": [{"content": {"parts": parts}, "finishReason": "STOP"}]},
        )

    cut_path = tmp_path / "cutout.png"
    res_cut = generate_nb3_transparent_cutout(
        "C4D server blade", output_path=str(cut_path), http_post=fake_post
    )
    assert res_cut["ok"] is True
    assert res_cut["alpha_stats"]["clamped_pixels"] > 0
    assert captured_payloads[-1]["json"]["generationConfig"]["imageConfig"]["background"] == "TRANSPARENT"
    with Image.open(cut_path) as check_im:
        assert check_im.getpixel((0, 0))[3] == 0
        assert check_im.getpixel((32, 32))[3] == 255

    # 2. Binary mask edit (`BASE_IMAGE` + `MASK`)
    base_p = tmp_path / "base.png"
    mask_p = tmp_path / "mask.png"
    Image.new("RGB", (64, 64), (20, 40, 30)).save(base_p, format="PNG")
    Image.new("L", (64, 64), 255).save(mask_p, format="PNG")
    res_mask = inpaint_nb3_masked_image(
        base_p, mask_p, "Dark emerald broadcast studio", output_path=str(tmp_path / "masked.png"), http_post=fake_post
    )
    assert res_mask["ok"] is True
    assert res_mask["engine"] == "nano_banana_3_binary_mask"
    sent_parts = captured_payloads[-1]["json"]["contents"][0]["parts"]
    assert sent_parts[1]["imageMetadata"]["referenceType"] == "BASE_IMAGE"
    assert sent_parts[2]["imageMetadata"]["referenceType"] == "MASK"

    # 3. Direct 4K Upscale (`task=UPSCALE`, image-only parts)
    res_up = upscale_nb3_image(base_p, target_size="4K", output_path=str(tmp_path / "up4k.png"), http_post=fake_post)
    assert res_up["ok"] is True
    assert res_up["engine"] == "nano_banana_3_upscale"
    up_payload = captured_payloads[-1]["json"]
    assert up_payload["generationConfig"]["imageConfig"]["task"] == "UPSCALE"
    assert up_payload["generationConfig"]["imageConfig"]["imageSize"] == "4K"
    assert len(up_payload["contents"][0]["parts"]) == 1
    assert "inlineData" in up_payload["contents"][0]["parts"][0]

    # 4. Layered SVG generation + instant localized mutation & CTA rect widening
    res_svg = generate_nb3_layered_svg(
        "CloudHost CTA endcard",
        output_svg_path=str(tmp_path / "master.svg"),
        output_png_path=str(tmp_path / "master.png"),
        http_post=fake_post,
    )
    assert res_svg["ok"] is True
    assert res_svg["raster_image_count"] == 0
    loc = localize_nb3_svg_card(
        res_svg["svg_path"],
        headline="Schnelleres WordPress in der Google Cloud",
        subtitle="Bis zu 40% schnellere TTFB",
        cta_text="Jetzt kostenlos zu CloudHost migrieren →",
        badge_text="CLOUDHOST AUF GOOGLE CLOUD",
        out_svg_path=tmp_path / "de.svg",
        out_png_path=tmp_path / "de.png",
    )
    assert loc["ok"] is True
    assert loc["xml_swap_ms"] < 200.0
    de_xml = (tmp_path / "de.svg").read_text(encoding="utf-8")
    assert "Schnelleres WordPress in der Google Cloud" in de_xml
    assert "Jetzt kostenlos zu CloudHost migrieren" in de_xml

    # 5. Studio API endpoints /images/cutout & /images/layered-svg
    client = _build_client()
    r_cut = client.post("/api/studio/images/cutout", json={"prompt": "AI Security Shield"})
    assert r_cut.status_code == 200
    cut_fn = r_cut.json()["filename"]
    assert r_cut.json()["image_url"].startswith("/media/nb3_cutout_")
    r_svg = client.post("/api/studio/images/layered-svg", json={"mode": "localize", "locale": "de"})
    assert r_svg.status_code == 200
    svg_fn = r_svg.json()["svg_filename"]
    png_fn = r_svg.json()["filename"]
    assert r_svg.json()["svg_url"].startswith("/media/nb3_endcard_de_")
    assert r_svg.json()["image_url"].startswith("/media/nb3_endcard_de_")
    for fn in (cut_fn, svg_fn, png_fn):
        fp = MEDIA_DIR / fn
        if fp.exists():
            fp.unlink()

