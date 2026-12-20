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

"""Pre-spend VLM visual quality judge and auto-retry variation loop (Phase 4a)."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from typing import Any, Callable

from PIL import Image, ImageStat

from app.model_router import (
    build_generate_content_config,
    create_genai_client,
    get_strategy_critic_model,
    with_genai_retry,
)


def _clamp_score(val: Any, default: int = 75) -> int:
    try:
        return max(0, min(100, int(round(float(val)))))
    except Exception:
        return default


def _deterministic_pil_scorecard(
    image_path: str,
    *,
    prompt: str,
    threshold: int,
) -> dict[str, Any]:
    """Computes an honest offline PIL pixel-telemetry scorecard when no live VLM API is reachable."""
    if not image_path or not os.path.exists(image_path):
        return {
            "image_path": image_path,
            "image_url": f"/media/{Path(image_path).name}" if image_path else "",
            "brand_fidelity": 0,
            "typography_safe_zone": 0,
            "visual_hierarchy": 0,
            "cta_clarity": 0,
            "overall_score": 0,
            "verdict": "RETRY",
            "critique": f"Candidate image missing on disk: {image_path}",
            "prompt_correction_hint": "Ensure valid high-contrast 16:9 composition is saved to disk.",
        }

    with Image.open(image_path) as im:
        rgb = im.convert("RGB")
        w, h = rgb.size
        stat = ImageStat.Stat(rgb)
        mean_luma = sum(stat.mean) / 3.0
        std_luma = sum(stat.stddev) / 3.0

        # Sample pixels efficiently for brand palette & entropy diagnostics
        small = rgb.resize((120, 75))
        pixels = list(small.get_flattened_data()) if hasattr(small, "get_flattened_data") else list(small.getdata())
        total_px = max(1, len(pixels))
        brand_green_px = sum(
            1
            for r, g, b in pixels
            if (g > r + 15 and g > 100 and b < 170) or (g > 130 and b > 120 and r < 80)
        )
        green_ratio = brand_green_px / total_px
        unique_buckets = len({(r >> 4, g >> 4, b >> 4) for r, g, b in pixels})

    res_score = 92 if (w >= 1000 and h >= 600) else (78 if (w >= 640 and h >= 360) else 55)
    contrast_score = 90 if 28.0 <= std_luma <= 115.0 else (68 if std_luma >= 14.0 else 35)
    brand_score = min(98, max(62, int(68 + min(green_ratio * 220.0, 26) + min(unique_buckets / 4.0, 4))))
    if "no green" in prompt.lower() or "white background" in prompt.lower():
        brand_score = max(brand_score, 86 if mean_luma > 170 else 72)

    hierarchy_score = min(96, max(40, int(0.55 * contrast_score + 0.45 * min(98, 55 + unique_buckets * 1.1))))
    safe_zone_score = min(96, max(50, int(0.6 * res_score + 0.4 * contrast_score)))
    cta_score = min(95, max(45, int(0.5 * contrast_score + 0.5 * brand_score)))

    overall = int(round((brand_score + safe_zone_score + hierarchy_score + cta_score) / 4.0))
    verdict = "PASS" if overall >= threshold else "RETRY"
    hint = ""
    if verdict == "RETRY":
        hint = "Increase headline-to-background contrast, reinforce brand emerald/cyan accent hierarchy, and center CTA in lower-third safe zone."
    critique = (
        f"Offline PIL audit ({w}x{h}, contrast_std={std_luma:.1f}, mean_luma={mean_luma:.1f}, "
        f"palette_buckets={unique_buckets}, brand_accent_pct={green_ratio*100:.1f}%)."
    )
    return {
        "image_path": image_path,
        "image_url": f"/media/{Path(image_path).name}",
        "brand_fidelity": brand_score,
        "typography_safe_zone": safe_zone_score,
        "visual_hierarchy": hierarchy_score,
        "cta_clarity": cta_score,
        "overall_score": overall,
        "verdict": verdict,
        "critique": critique,
        "prompt_correction_hint": hint,
    }


def evaluate_creative_with_vlm_judge(
    image_paths: list[str],
    *,
    prompt: str,
    brand_rules: str = "",
    threshold: int = 85,
    model_name: str | None = None,
    thinking_level: str = "HIGH",
    log_callback: Callable[[str], None] | None = None,
    client: Any = None,
) -> dict[str, Any]:
    """Grades 1..N creative image candidates with Gemini 4 Neon (or deterministic PIL fallback offline)."""
    target_model = (model_name or get_strategy_critic_model()).strip()

    def _emit(msg: str) -> None:
        if log_callback:
            log_callback(msg)

    valid_paths = [p for p in (image_paths or []) if p]
    if not valid_paths:
        return {
            "status": "error",
            "judge_mode": "deterministic_offline_fallback",
            "model_used": target_model,
            "threshold": threshold,
            "thought_summary": "",
            "results": [],
            "best_candidate": None,
        }

    existing_paths = [p for p in valid_paths if os.path.exists(p)]
    if existing_paths:
        try:
            active_client = client or create_genai_client()
            opened_imgs: list[Image.Image] = []
            try:
                for p in existing_paths:
                    opened_imgs.append(Image.open(p))

                rubric_prompt = (
                    "You are the Principal Creative Brand Judge for AI Marketing Studio. "
                    f"Evaluate these {len(existing_paths)} marketing visual candidate(s) (indexed 0..{len(existing_paths)-1}) "
                    f"generated for prompt: {prompt!r}.\n"
                    f"Brand & Compliance Rules: {brand_rules or 'High-contrast typography, safe zones, clean hierarchy, clear CTA.'}\n"
                    f"Approval threshold: {threshold}/100.\n"
                    "Calibrated 0-100 Scoring Anchors (use the full scale without artificial compression): "
                    "90-100 = broadcast-ready hero visual with crisp typography and brand compliance; "
                    "75-89 = strong production PASS with at most minor polish opportunities; "
                    "60-74 = usable draft requiring targeted refinement; "
                    "<60 = clear defect (cropped text, gibberish, or off-brand) requiring RETRY.\n"
                    "Return valid JSON ONLY as an object with key 'candidates': an array of objects matching each index with fields: "
                    "index (int), brand_fidelity (0-100), typography_safe_zone (0-100), visual_hierarchy (0-100), "
                    "cta_clarity (0-100), overall_score (0-100), verdict ('PASS' or 'RETRY'), critique (string), prompt_correction_hint (string)."
                )
                cfg = build_generate_content_config(
                    target_model,
                    thinking_level=thinking_level,
                    include_thoughts=True,
                    response_mime_type="application/json",
                )
                _emit(f"Running VLM Visual Judge ({target_model}, thinking={thinking_level}) on {len(existing_paths)} candidates...")
                resp = with_genai_retry(
                    lambda: active_client.models.generate_content(
                        model=target_model,
                        contents=[rubric_prompt, *opened_imgs],
                        config=cfg,
                    )
                )
            finally:
                for im in opened_imgs:
                    try:
                        im.close()
                    except Exception:
                        pass

            thought_chunks: list[str] = []
            text_chunks: list[str] = []
            cands = getattr(resp, "candidates", None) or []
            if cands and getattr(cands[0], "content", None):
                for part in getattr(cands[0].content, "parts", None) or []:
                    if getattr(part, "thought", False) and getattr(part, "text", None):
                        thought_chunks.append(part.text)
                    elif getattr(part, "text", None):
                        text_chunks.append(part.text)
            raw_json_text = "\n".join(text_chunks).strip() or (getattr(resp, "text", "") or "").strip()
            parsed = json.loads(raw_json_text)
            raw_list = parsed.get("candidates") if isinstance(parsed, dict) else parsed
            if not isinstance(raw_list, list):
                raw_list = [parsed] if isinstance(parsed, dict) else []

            scored: list[dict[str, Any]] = []
            by_idx = {int(item.get("index", i)): item for i, item in enumerate(raw_list) if isinstance(item, dict)}
            for i, p in enumerate(existing_paths):
                item = by_idx.get(i, {})
                overall = _clamp_score(item.get("overall_score"), 80)
                verdict = "PASS" if overall >= threshold else "RETRY"
                scored.append(
                    {
                        "image_path": p,
                        "image_url": f"/media/{Path(p).name}",
                        "brand_fidelity": _clamp_score(item.get("brand_fidelity"), overall),
                        "typography_safe_zone": _clamp_score(item.get("typography_safe_zone"), overall),
                        "visual_hierarchy": _clamp_score(item.get("visual_hierarchy"), overall),
                        "cta_clarity": _clamp_score(item.get("cta_clarity"), overall),
                        "overall_score": overall,
                        "verdict": verdict,
                        "critique": str(item.get("critique") or "Evaluated by VLM brand critic."),
                        "prompt_correction_hint": str(item.get("prompt_correction_hint") or ""),
                    }
                )

            scored.sort(key=lambda r: r["overall_score"], reverse=True)
            for rank_idx, row in enumerate(scored, start=1):
                row["rank"] = rank_idx
            return {
                "status": "success",
                "judge_mode": "vlm_critic",
                "model_used": target_model,
                "threshold": threshold,
                "thought_summary": "\n".join(thought_chunks).strip(),
                "results": scored,
                "best_candidate": scored[0] if scored else None,
            }
        except Exception as exc:
            _emit(f"VLM Visual Judge falling back to deterministic PIL heuristic: {exc}")

    # Deterministic offline fallback
    fallback_rows = [
        _deterministic_pil_scorecard(p, prompt=prompt, threshold=threshold)
        for p in valid_paths
    ]
    fallback_rows.sort(key=lambda r: r["overall_score"], reverse=True)
    for rank_idx, row in enumerate(fallback_rows, start=1):
        row["rank"] = rank_idx
    return {
        "status": "success",
        "judge_mode": "deterministic_offline_fallback",
        "model_used": target_model,
        "threshold": threshold,
        "thought_summary": "Evaluated via deterministic local PIL pixel-telemetry rubric (no live VLM credentials).",
        "results": fallback_rows,
        "best_candidate": fallback_rows[0] if fallback_rows else None,
    }


def _default_variation_generator(prompt: str, idx: int, attempt: int, aspect_ratio: str) -> str:
    """Generates a candidate creative image via Nano Banana 3 (default), falling back cleanly to Pillow."""
    from app.genai_media_engines import MEDIA_DIR, generate_nano_banana_image
    from app.image_studio import PROJECT_DIR, generate_campaign_asset

    MEDIA_DIR.mkdir(parents=True, exist_ok=True)
    h = hashlib.md5(f"{prompt}:{idx}:{attempt}:{aspect_ratio}".encode()).hexdigest()[:8]
    out_file = MEDIA_DIR / f"judged_var_{h}_v{idx+1}_a{attempt+1}.png"
    res = generate_nano_banana_image(
        f"{prompt} (Variation #{idx+1})",
        aspect_ratio=aspect_ratio,
        output_path=str(out_file),
    )
    if res.get("ok") and res.get("path"):
        return str(res["path"])

    pillow_fn = generate_campaign_asset("speed", f"{prompt} variation {idx+1} attempt {attempt+1}")
    media_cand = Path(PROJECT_DIR) / "media" / pillow_fn
    if media_cand.exists():
        return str(media_cand)
    return str(Path(PROJECT_DIR) / pillow_fn)


def generate_and_judge_variations(
    prompt: str,
    *,
    num_variations: int = 2,
    judge_threshold: int = 85,
    max_judge_retries: int = 1,
    aspect_ratio: str = "16:9",
    brand_rules: str = "",
    generator_fn: Callable[[str, int, int, str], str] | None = None,
    judge_fn: Callable[..., dict[str, Any]] | None = None,
    log_callback: Callable[[str], None] | None = None,
) -> dict[str, Any]:
    """Generates candidate variations, scores them via VLM Visual Judge, and auto-retries with critique hints."""
    gen = generator_fn or _default_variation_generator
    judge = judge_fn or evaluate_creative_with_vlm_judge

    curr_prompt = prompt
    history: list[dict[str, Any]] = []
    best_overall: dict[str, Any] | None = None
    latest_ranked: list[dict[str, Any]] = []

    for attempt in range(max(0, int(max_judge_retries)) + 1):
        if log_callback:
            log_callback(f"Variation round {attempt + 1}: generating {num_variations} candidates...")
        cand_paths = [
            gen(curr_prompt, idx, attempt, aspect_ratio)
            for idx in range(max(1, int(num_variations)))
        ]
        eval_res = judge(
            cand_paths,
            prompt=curr_prompt,
            brand_rules=brand_rules,
            threshold=judge_threshold,
            log_callback=log_callback,
        )
        ranked = list(eval_res.get("results") or [])
        ranked.sort(key=lambda r: r.get("overall_score", 0), reverse=True)
        for rank_idx, row in enumerate(ranked, start=1):
            row["rank"] = rank_idx

        latest_ranked = ranked
        round_best = ranked[0] if ranked else None
        if round_best and (
            best_overall is None
            or round_best.get("overall_score", 0) > best_overall.get("overall_score", 0)
        ):
            best_overall = dict(round_best)

        history.append(
            {
                "attempt": attempt + 1,
                "prompt_used": curr_prompt,
                "judge_mode": eval_res.get("judge_mode"),
                "model_used": eval_res.get("model_used"),
                "thought_summary": eval_res.get("thought_summary", ""),
                "best_score": round_best.get("overall_score", 0) if round_best else 0,
                "results": ranked,
            }
        )

        if round_best and round_best.get("overall_score", 0) >= judge_threshold:
            break

        hint = (round_best or {}).get("prompt_correction_hint") or (
            "Improve typography legibility, safe-zone spacing, and primary brand color contrast."
        )
        curr_prompt = f"{curr_prompt}\n[Judge Refinement]: {hint}"

    passed_gate = bool(best_overall and best_overall.get("overall_score", 0) >= judge_threshold)
    return {
        "status": "success",
        "passed_gate": passed_gate,
        "judge_threshold": judge_threshold,
        "attempts": len(history),
        "winner": best_overall,
        "variations": latest_ranked,
        "history": history,
    }
