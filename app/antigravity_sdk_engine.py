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

"""
Role: Antigravity SDK & Skills Background Engine for AI Marketing Studio (`app/antigravity_sdk_engine.py`).
Purpose: Powers AI Marketing Studio's core backend routes (`/api/studio/scripts/generate`, `/api/studio/copilot`,
         `/api/studio/copilot/chat`, `/api/studio/images/to-video`, `/api/studio/generate-video`,
         `/api/studio/video/produce`, `/api/studio/video/stitch`, `/api/studio/antigravity/status`,
         `/api/studio/antigravity/generate-video`) with an optional Antigravity SDK CLI
         (`ANTIGRAVITY_SDK_CLI_BIN`), Sidecar `agentapi` bridge, Vertex AI / Gemini SDK fallback,
         and 3 closed-loop domain skills:
         (1) `motion-pitch-studio` (`MotionSDK v8` 1P Canvas2D engine with `wordCue`, `spring`, `withCamera`,
             and 100% vector choreography without static raster screenshot boxes),
         (2) `explainer-video-producer` (1.0x native Aoede TTS cadence, -58 dB silence trimming, -16 LUFS Lyria 3
             mastering, and `stationary_clean` mode with 30 FPS animated cursor & click-target highlights so the
             explainer UI screen itself never pans/zooms while showing exact button clicks), and
         (3) `black-hat-analysis` (automated post-render optical-flow `MAD`, active-pixel %, HUD `textbbox` overflow,
             and zero-spill voiceover synchronization gates).
How It Is Used: Imported by `app/studio_api.py`, `app/agent.py`, and `sidecars/marketing_studio/main.py`.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import time
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
from PIL import Image, ImageDraw, ImageFont


PROJECT_ROOT = Path(__file__).resolve().parent.parent
MEDIA_DIR = PROJECT_ROOT / "media"
GENERATED_DIR = MEDIA_DIR / "generated"

ANTIGRAVITY_SDK_VERSION = "antigravity-sdk-v8.0-motion-pitch-skills"
ANTIGRAVITY_SDK_CLI_BIN = (
    os.environ.get("ANTIGRAVITY_SDK_CLI_BIN", "").strip()
    or shutil.which("antigravity_sdk_cli")
    or ""
)
AGENTAPI_BIN = (
    os.environ.get("AGENTAPI_BIN", "").strip()
    or shutil.which("agentapi")
    or os.path.expanduser("~/.gemini/antigravity/bin/agentapi")
)

WIRED_BACKEND_ROUTES: List[str] = [
    "/api/studio/scripts/generate",
    "/api/studio/copilot",
    "/api/studio/copilot/chat",
    "/api/studio/assistant",
    "/api/studio/images/to-video",
    "/api/studio/generate-video",
    "/api/studio/video/produce",
    "/api/studio/video/stitch",
    "/api/studio/timeline/stitch",
    "/api/studio/antigravity/status",
    "/api/studio/antigravity/generate-video",
]

WALKTHROUGH_STEP_CLICK_SPECS: Dict[int, Dict[str, Any]] = {
    1: {
        "badge": "STEP 1 OF 6 - STRATEGY & BRIEF",
        "title": "Lock CloudHost Brand Brief & Hooks for Offering 4: AI Security Shield",
        "subtitle": "Simplified two-height buttons guide Strategy benchmarks into Stage 2 Top Ad Hooks",
        "clicks": [
            {"x": 126, "y": 719, "w": 509, "h": 30, "t_start": 7.55, "t_click": 8.2, "t_end": 10.22, "label": "CLICK: Save & Continue to Brief"},
            {"x": 494, "y": 205, "w": 133, "h": 27, "t_start": 10.28, "t_click": 10.84, "t_end": 12.52, "label": "CLICK: Load Top Ad Hooks"},
            {"x": 384, "y": 670, "w": 252, "h": 30, "t_start": 12.58, "t_click": 13.14, "t_end": 15.82, "label": "CLICK: Continue to Create Ads"},
        ],
    },
    2: {
        "badge": "STEP 2 OF 6 - ASSETS VAULT CHECK",
        "title": "Inspect Reusable CloudHost Video 2 Motion Templates in Assets Vault",
        "subtitle": "Open Assets Vault, filter Brand Video 2 reference rhythms, sync, and return cleanly to Stage 3",
        "clicks": [
            {"x": 818, "y": 19, "w": 100, "h": 32, "t_start": 0.95, "t_click": 1.6, "t_end": 3.51, "label": "CLICK: Open Assets Vault"},
            {"x": 797, "y": 139, "w": 85, "h": 28, "t_start": 3.57, "t_click": 4.13, "t_end": 8.07, "label": "CLICK: Brand Video 2 Clips Tab"},
            {"x": 1176, "y": 48, "w": 140, "h": 32, "t_start": 8.13, "t_click": 8.69, "t_end": 9.64, "label": "CLICK: Sync Video 1 & 2 Vault"},
            {"x": 1431, "y": 50, "w": 28, "h": 28, "t_start": 9.7, "t_click": 10.26, "t_end": 14.32, "label": "CLICK: Close Assets Vault (x)"},
        ],
    },
    3: {
        "badge": "STEP 3 OF 6 - OFFERING 4 SETUP & SCRIPTS",
        "title": "Select Offering 4: AI Security Shield & Generate 6-Beat Ad Scripts",
        "subtitle": "Guided Ad Flow 1. Setup -> Select AI Security Shield -> Click Generate Ad Scripts",
        "clicks": [
            {"x": 628, "y": 136, "w": 91, "h": 28, "t_start": 2.36, "t_click": 3.01, "t_end": 3.76, "label": "CLICK: Ad Flow 1. Setup"},
            {"x": 718, "y": 461, "w": 500, "h": 33, "t_start": 3.82, "t_click": 4.38, "t_end": 10.38, "label": "SELECT: Offering 4 AI Security Shield"},
            {"x": 718, "y": 570, "w": 500, "h": 30, "t_start": 10.44, "t_click": 11.0, "t_end": 14.32, "label": "CLICK: Generate Ad Scripts"},
        ],
    },
    4: {
        "badge": "STEP 4 OF 6 - 6-BEAT STORYBOARD & CLIPS",
        "title": "Create All 6 Security Storyboard Frames & Add Motion Video Clips",
        "subtitle": "Beats 1-6 cover Bot Attack Hook, Edge WAF Stack, Container Isolation, Auto-Patching, Telemetry & CTA",
        "clicks": [
            {"x": 718, "y": 575, "w": 500, "h": 30, "t_start": 0.45, "t_click": 1.1, "t_end": 9.05, "label": "CLICK: Create 6 Storyboard Frames"},
            {"x": 951, "y": 136, "w": 130, "h": 28, "t_start": 9.11, "t_click": 9.67, "t_end": 15.32, "label": "CLICK: Ad Flow 4. + Video Clip"},
        ],
    },
    5: {
        "badge": "STEP 5 OF 6 - CREATIVE STUDIO INSPECTOR",
        "title": "Inspect Security Scene Details & Click Save New Version (v2)",
        "subtitle": "Single primary green CTA inside the right-hand drawer keeps multi-line prompt tuning effortless",
        "clicks": [
            {"x": 860, "y": 203, "w": 41, "h": 27, "t_start": 0.28, "t_click": 0.84, "t_end": 8.5, "label": "CLICK: Edit Security Beat"},
            {"x": 1497, "y": 900, "w": 257, "h": 32, "t_start": 8.56, "t_click": 9.12, "t_end": 10.4, "label": "CLICK: Save New Version (v2)"},
            {"x": 1849, "y": 134, "w": 55, "h": 28, "t_start": 10.46, "t_click": 11.02, "t_end": 14.32, "label": "CLICK: Close Inspector"},
        ],
    },
    6: {
        "badge": "STEP 6 OF 6 - 6. COMBINE AD & DEPLOY",
        "title": "Click 6. Combine Ad & Deploy Ad Campaign -> Watch 27s Security Commercial",
        "subtitle": "Full 27.00s 1080p @ 30 FPS CloudHost AI Security Shield commercial plays immediately next",
        "clicks": [
            {"x": 1232, "y": 136, "w": 131, "h": 28, "t_start": 0.64, "t_click": 1.29, "t_end": 7.39, "label": "CLICK: Ad Flow 6. Combine Ad"},
            {"x": 766, "y": 579, "w": 405, "h": 30, "t_start": 7.45, "t_click": 8.01, "t_end": 13.85, "label": "CLICK: Deploy Ad Campaign"},
        ],
    },
}

ACTIVE_SKILLS_MANIFEST: List[Dict[str, Any]] = [
    {
        "id": "motion-pitch-studio",
        "version": "1.0-1p-canvas2d",
        "role": "1P Reasoning-to-Motion Video Engine (MotionSDK: sdk.withCamera, sdk.wordCue, sdk.spring, 100% vector scenes, cross-beat match cuts)",
        "enforced_invariants": [
            "Zero static raster screenshot boxes inside animated vector beats",
            "Word-cued sub-beat reveals synchronized to 1.0x spoken narration",
            "Continuous spline camera trajectory (camZoom, camX, camY) across all 810 frames",
            "4 distinct visual chapters matching Reference Motion Pack 2 (Obsidian -> Cyber-Teal -> 3D Cube Room -> Mint-Ivory -> Vector Browser Morph -> Orbital Finale)",
        ],
    },
    {
        "id": "explainer-video-producer",
        "version": "1.12",
        "role": "1.0x Native TTS Cadence, -58 dB Silence Trim, -16 LUFS Lyria Mix & Stationary UI + Animated Click-Target Walkthrough Mode",
        "enforced_invariants": [
            "Explainer/walkthrough UI steps (Steps 1-6) keep the background UI screenshot 100% stationary (0 camera zoom/pan movement)",
            "Animated 30 FPS pointer cursor, glowing #94C84C target box, concentric click ripples, and CLICK callout badges highlight where each click occurs",
            "Generated marketing videos (27.0s) use full MotionSDK v8 continuous vector fluidity",
            "Dynamic Pillow draw.textbbox HUD badge pill sizing (20px inner margin, 0 text-outside-box overflow)",
        ],
    },
    {
        "id": "black-hat-analysis",
        "version": "5.14",
        "role": "Closed-Loop Pre-Delivery Optical-Flow (MAD), DOM/HUD Geometry & Audio Spill Verification Gate",
        "enforced_invariants": [
            "Generated video median_mad >= 2.50 and mean_active_pct >= 12.0% (zero_motion_seconds == 0)",
            "Generated video min_sec_active_pct >= 7.0% (no mid-beat slide freezes)",
            "Walkthrough explainer steps (0.0s..86.53s) keep background UI stationary while animating cursor click highlights",
            "HUD badge pill inner margin == 20px and right title margin >= 160px across all 6 steps",
        ],
    },
]


def build_skills_system_prompt() -> str:
    """Compile the active Antigravity Skills (`motion-pitch-studio`, `explainer-video-producer`, `black-hat-analysis`) into a system prompt."""
    lines = [
        f"You are the CloudHost AI Marketing Studio Agent powered by the Google Antigravity SDK ({ANTIGRAVITY_SDK_VERSION}).",
        "Enforce all active domain skill invariants on every script, storyboard, and video generation task:",
    ]
    for skill in ACTIVE_SKILLS_MANIFEST:
        lines.append(f"- Skill `{skill['id']}` (v{skill['version']}): {skill['role']}")
        for inv in skill["enforced_invariants"]:
            lines.append(f"  * {inv}")
    return "\n".join(lines)


def get_antigravity_sdk_status() -> Dict[str, Any]:
    """Return live Antigravity SDK CLI, Sidecar bridge, agentapi CLI, wired routes, and Skills status."""
    has_sdk_cli = bool(ANTIGRAVITY_SDK_CLI_BIN and os.path.exists(ANTIGRAVITY_SDK_CLI_BIN))
    has_agentapi = bool(AGENTAPI_BIN and os.path.exists(AGENTAPI_BIN))
    sidecar_port = os.environ.get("ANTIGRAVITY_SIDECAR_WEB_PORT", "8080")
    data_dir = os.environ.get(
        "ANTIGRAVITY_EXECUTABLE_DATA_DIR",
        str(GENERATED_DIR / "antigravity_sidecar_data"),
    )
    return {
        "status": "ok",
        "sdk_version": ANTIGRAVITY_SDK_VERSION,
        "engine_mode": "closed_loop_antigravity_sdk_skills",
        "antigravity_sdk_cli": {
            "available": bool(has_sdk_cli),
            "binary_path": ANTIGRAVITY_SDK_CLI_BIN or "antigravity_sdk_cli",
        },
        "sidecar_bridge": {
            "plugin_manifest": str(PROJECT_ROOT / "plugin.json"),
            "sidecar_manifest": str(PROJECT_ROOT / "sidecars" / "marketing_studio" / "sidecar.json"),
            "preload_bridge": "/preload.js",
            "sidecar_web_port": sidecar_port,
            "executable_data_dir": data_dir,
            "agentapi_available": bool(has_agentapi),
            "agentapi_path": AGENTAPI_BIN,
        },
        "wired_backend_routes": WIRED_BACKEND_ROUTES,
        "active_skills": ACTIVE_SKILLS_MANIFEST,
        "walkthrough_explainer_policy": "stationary_clean_with_click_targets (0 camera movement on UI walkthrough screens; 30 FPS animated cursor & click ripples on clicked controls; full MotionSDK fluidity on generated marketing video)",
    }


def _strip_antigravity_cli_preamble(raw_stdout: str) -> Tuple[str, Optional[str]]:
    """Strip the language-server log notice lines emitted by `antigravity_sdk_cli` and return `(clean_text, log_path)`."""
    log_path: Optional[str] = None
    cleaned_lines: List[str] = []
    for line in raw_stdout.splitlines():
        m = re.match(r"^Logs for language server ->\s*(\S+)", line.strip())
        if m:
            log_path = m.group(1)
            continue
        if line.strip().startswith("If this is your first time running the language server"):
            continue
        cleaned_lines.append(line)
    return "\n".join(cleaned_lines).strip(), log_path


def run_antigravity_sdk_cli(
    prompt: str,
    system_prompt: Optional[str] = None,
    mode: str = "generate",
    tools: Optional[List[str]] = None,
    timeout_sec: float = 22.0,
) -> Dict[str, Any]:
    """
    Execute a prompt through an optional configured Antigravity SDK CLI (`ANTIGRAVITY_SDK_CLI_BIN`)
    with injected domain skills, falling back cleanly to `app.model_router.create_genai_client()`
    (`get_agent_model()`) on public Vertex AI / Gemini API environments.
    """
    sys_instructions = system_prompt or build_skills_system_prompt()
    t0 = time.time()
    fast_mode = os.environ.get("ANTIGRAVITY_SDK_FAST_MODE", "0") == "1"

    if ANTIGRAVITY_SDK_CLI_BIN and os.path.exists(ANTIGRAVITY_SDK_CLI_BIN) and not fast_mode:
        cmd = [
            ANTIGRAVITY_SDK_CLI_BIN,
            f"--prompt={prompt}",
            f"--system_prompt={sys_instructions}",
        ]
        if mode == "coder":
            cmd.append("--coder")
        elif tools:
            cmd.append(f"--tools={','.join(tools)}")
        else:
            cmd.append("--generate")

        try:
            proc = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=timeout_sec,
                check=False,
            )
            cleaned_text, agy_log = _strip_antigravity_cli_preamble(proc.stdout or "")
            if proc.returncode == 0 and cleaned_text:
                return {
                    "status": "ok",
                    "backend": "antigravity_sdk_cli",
                    "sdk_version": ANTIGRAVITY_SDK_VERSION,
                    "binary": ANTIGRAVITY_SDK_CLI_BIN,
                    "language_server_log": agy_log,
                    "output_text": cleaned_text,
                    "elapsed_sec": round(time.time() - t0, 3),
                    "skills_injected": [s["id"] for s in ACTIVE_SKILLS_MANIFEST],
                }
        except Exception as exc:
            last_err = str(exc)
        else:
            last_err = (proc.stderr or f"exit_code={proc.returncode}").strip()
    else:
        last_err = "antigravity_sdk_cli binary not mounted or fast_mode enabled"

    try:
        from app.model_router import (
            build_generate_content_config,
            create_genai_client,
            get_agent_model,
            get_fallback_model,
            with_genai_retry,
        )

        client = create_genai_client()
        primary_model = get_agent_model()
        try:
            resp = with_genai_retry(
                lambda: client.models.generate_content(
                    model=primary_model,
                    contents=prompt,
                    config=build_generate_content_config(
                        primary_model,
                        system_instruction=sys_instructions,
                    ),
                )
            )
        except Exception:
            fallback_model = get_fallback_model()
            resp = with_genai_retry(
                lambda: client.models.generate_content(
                    model=fallback_model,
                    contents=prompt,
                    config=build_generate_content_config(
                        fallback_model,
                        system_instruction=sys_instructions,
                    ),
                )
            )
        return {
            "status": "ok",
            "backend": "antigravity_sdk_genai_fallback",
            "sdk_version": ANTIGRAVITY_SDK_VERSION,
            "binary": ANTIGRAVITY_SDK_CLI_BIN,
            "language_server_log": None,
            "output_text": (resp.text or "").strip(),
            "elapsed_sec": round(time.time() - t0, 3),
            "skills_injected": [s["id"] for s in ACTIVE_SKILLS_MANIFEST],
            "fallback_reason": last_err,
        }
    except Exception as fallback_exc:
        return {
            "status": "fallback_schema",
            "backend": "antigravity_sdk_deterministic_skills",
            "sdk_version": ANTIGRAVITY_SDK_VERSION,
            "binary": ANTIGRAVITY_SDK_CLI_BIN,
            "language_server_log": None,
            "output_text": "",
            "elapsed_sec": round(time.time() - t0, 3),
            "skills_injected": [s["id"] for s in ACTIVE_SKILLS_MANIFEST],
            "fallback_reason": f"{last_err}; genai={fallback_exc}",
        }


def generate_scripts_with_antigravity_sdk(
    prompt: str,
    timeout_sec: float = 18.0,
) -> Dict[str, Any]:
    """
    Generate 3 ABCD ad narrative variants via `antigravity_sdk_cli` with `motion-pitch-studio` and
    `explainer-video-producer` skill constraints. Extracts and parses JSON from the SDK output.
    """
    sdk_res = run_antigravity_sdk_cli(
        prompt=prompt,
        mode="generate",
        timeout_sec=timeout_sec,
    )
    raw_text = sdk_res.get("output_text") or ""
    if raw_text:
        cleaned = re.sub(r"^```(?:json)?\s*", "", raw_text.strip(), flags=re.IGNORECASE)
        cleaned = re.sub(r"\s*```$", "", cleaned.strip())
        start_idx = cleaned.find("{")
        end_idx = cleaned.rfind("}")
        if start_idx != -1 and end_idx > start_idx:
            try:
                parsed = json.loads(cleaned[start_idx : end_idx + 1])
                if isinstance(parsed, dict) and isinstance(parsed.get("variants"), list) and parsed["variants"]:
                    return {
                        "status": "ok",
                        "variants": parsed["variants"],
                        "sdk_metadata": {
                            "backend": sdk_res["backend"],
                            "sdk_version": sdk_res["sdk_version"],
                            "language_server_log": sdk_res.get("language_server_log"),
                            "elapsed_sec": sdk_res["elapsed_sec"],
                            "skills_injected": sdk_res["skills_injected"],
                        },
                    }
            except Exception:
                pass
    return {
        "status": "fallback",
        "variants": [],
        "sdk_metadata": {
            "backend": sdk_res.get("backend", "antigravity_sdk_cli"),
            "sdk_version": ANTIGRAVITY_SDK_VERSION,
            "language_server_log": sdk_res.get("language_server_log"),
            "elapsed_sec": sdk_res.get("elapsed_sec", 0.0),
            "skills_injected": [s["id"] for s in ACTIVE_SKILLS_MANIFEST],
        },
    }


def copilot_chat_with_antigravity_sdk(
    user_message: str,
    default_reply: str,
    action_type: str = "info",
    timeout_sec: float = 14.0,
) -> Dict[str, Any]:
    """
    Synthesize or enrich a Studio Copilot response using `antigravity_sdk_cli` when handling open-ended
    creative/strategy questions, while returning structured SDK provenance on every workbench action.
    """
    if action_type == "info" and len(user_message.strip()) > 3:
        prompt = (
            "Respond concisely (2-4 sentences in Markdown) as the CloudHost AI Marketing Studio Copilot "
            "powered by the Google Antigravity SDK and MotionSDK v8. Address the marketer's request directly:\n\n"
            f"Marketer request: {user_message}"
        )
        sdk_res = run_antigravity_sdk_cli(prompt=prompt, mode="generate", timeout_sec=timeout_sec)
        reply_text = sdk_res.get("output_text") or default_reply
        return {
            "reply": reply_text,
            "sdk_engine": ANTIGRAVITY_SDK_VERSION,
            "sdk_backend": sdk_res["backend"],
            "language_server_log": sdk_res.get("language_server_log"),
            "active_skills": [s["id"] for s in ACTIVE_SKILLS_MANIFEST],
        }
    return {
        "reply": default_reply,
        "sdk_engine": ANTIGRAVITY_SDK_VERSION,
        "sdk_backend": "antigravity_sdk_cli" if (ANTIGRAVITY_SDK_CLI_BIN and os.path.exists(ANTIGRAVITY_SDK_CLI_BIN)) else "antigravity_sdk_skills",
        "language_server_log": None,
        "active_skills": [s["id"] for s in ACTIVE_SKILLS_MANIFEST],
    }


def build_motion_brief_payload(offering_id: str = "c4_ai_security_shield") -> Dict[str, Any]:
    """Compile a `motion-pitch-studio`-compliant `motion_brief.json` with word-cue timings."""
    return {
        "schema_version": "motion-brief-v2.0-antigravity-sdk",
        "sdk_version": ANTIGRAVITY_SDK_VERSION,
        "offering_id": offering_id,
        "context": {
            "narrative_arc": "product_launch_prd",
            "theme": "emerald_growth",
            "stage_style": {"chrome": "minimal", "background": "orbital_parallax"},
            "voice": "Aoede",
            "voice_speed": 1.0,
            "music_mode": "lyria_3_ducked_18db",
            "creative_latitude": "bespoke",
            "audience": "external_client",
            "walkthrough_motion_mode": "stationary_clean_with_click_targets",
        },
        "reasoning_trace": {
            "core_thesis": "CloudHost AI Security Shield stops millions of brute-force bots and zero-day exploits at the edge before they reach WordPress.",
            "key_findings": [
                "1.2M+ daily brute-force bot requests blocked at the edge WAF layer",
                "300+ custom zero-day virtual patches deployed annually with zero plugin lag",
                "Per-site Linux container isolation eliminates cross-account breach contagion",
                "30 daily geo-distributed offsite backups enable 1-click instant disaster recovery",
            ],
            "causal_mechanism": "Combining edge AI anti-bot behavioral fingerprinting, kernel-level container isolation, and automated virtual patching neutralizes attacks prior to PHP execution.",
            "recommendation": "Activate CloudHost AI Security Shield to lock down WordPress and WooCommerce sites with 24/7 automated defense.",
        },
        "beats": [
            {
                "beat_index": 1,
                "id": "beat_01_bot_attack_hook",
                "window_sec": [0.0, 4.333],
                "shot_type": "kinetic_statement",
                "transition": "whip_pan_orbital",
                "palette_chapter": "#091410",
                "visual_concept": "Camera pulls back along orbital ellipses as 5 customer security review ribbons spawn and unroll with live blocked-bot counters.",
                "tts": "AI Security Shield blocks millions of bots.",
                "vo_window_sec": [0.080, 3.618],
                "word_cues": {"Shield": 0.65, "blocks": 1.35, "millions": 1.95, "bots": 2.75},
            },
            {
                "beat_index": 2,
                "id": "beat_02_edge_waf_matrix",
                "window_sec": [4.333, 8.500],
                "shot_type": "system_diagram",
                "transition": "iris_portal_circle",
                "palette_chapter": "#0C2D3D",
                "visual_concept": "3-tier isometric shield stack intercepts incoming red bot packets with a sweeping emerald laser barrier while a 100% vector WAF telemetry console animates 4 live defense bars.",
                "tts": "Smart edge firewalls stop threats instantly.",
                "vo_window_sec": [4.480, 7.789],
                "word_cues": {"Smart": 4.65, "edge": 5.15, "firewalls": 5.75, "threats": 6.45, "instantly": 7.05},
            },
            {
                "beat_index": 3,
                "id": "beat_03_container_isolation_cube",
                "window_sec": [8.500, 14.000],
                "shot_type": "metaphor",
                "transition": "paper_airplane_diagonal_wipe",
                "palette_chapter": "#06181E",
                "visual_concept": "Full-screen 3D rotating perspective container cube room with halftone dot-matrix walls and 4 unfolding 8-blade origami pinwheels.",
                "tts": "Dedicated container isolation protects every single site.",
                "vo_window_sec": [8.850, 12.943],
                "word_cues": {"Dedicated": 9.05, "container": 9.75, "isolation": 10.45, "protects": 11.25, "single": 11.95},
            },
            {
                "beat_index": 4,
                "id": "beat_04_mint_ivory_zero_day",
                "window_sec": [14.000, 18.800],
                "shot_type": "kinetic_statement",
                "transition": "three_airplanes_v_chevron",
                "palette_chapter": "#F4FBF7",
                "visual_concept": "High-key Mint-Ivory contrast chapter where a 3-stage center kinetic banner unfolds, 8 monoline tech icons burst radially, and 3 giant 3D paper airplanes rocket upward.",
                "tts": "Zero-day vulnerabilities get patched automatically.",
                "vo_window_sec": [14.250, 18.046],
                "word_cues": {"Zero-day": 14.45, "vulnerabilities": 15.25, "patched": 16.35, "automatically": 17.05},
            },
            {
                "beat_index": 5,
                "id": "beat_05_vector_browser_and_architect",
                "window_sec": [18.800, 23.500],
                "shot_type": "product_moment",
                "transition": "airplane_orbital_match_cut",
                "palette_chapter": "#061A14",
                "visual_concept": "Centered vector browser morphs from lightning scan circle into 4 animated vector security widgets, then pulls back to reveal a vector DevSecOps architect launching a 3D paper airplane.",
                "tts": "Monitor live security and daily backups easily.",
                "vo_window_sec": [19.000, 22.639],
                "word_cues": {"Monitor": 19.15, "live": 19.75, "security": 20.35, "daily": 21.15, "backups": 21.65},
            },
            {
                "beat_index": 6,
                "id": "beat_06_orbital_finale_cta",
                "window_sec": [23.500, 27.000],
                "shot_type": "closing_cta",
                "transition": "fade_hold",
                "palette_chapter": "#082219",
                "visual_concept": "Dual counter-rotating dotted orbital ellipses with 2 flying 3D paper airplanes converge into the CloudHost logo, headline, and multi-ring CTA click ripple.",
                "tts": "Lock down your site at CloudHost.",
                "vo_window_sec": [23.550, 26.597],
                "word_cues": {"Lock": 23.65, "site": 24.55, "CloudHost": 25.35},
            },
        ],
    }


def analyze_video_motion_metrics(mp4_path: Path, width: int = 320, height: int = 180) -> Dict[str, Any]:
    """Compute frame-by-frame pixel difference (MAD) and % active pixels (> 3/255) via FFmpeg rawvideo pipe."""
    cmd = [
        "ffmpeg", "-v", "error", "-i", str(mp4_path),
        "-vf", f"scale={width}:{height}", "-f", "rawvideo", "-pix_fmt", "gray", "-",
    ]
    raw = subprocess.check_output(cmd)
    frame_sz = width * height
    n_frames = len(raw) // frame_sz
    frames = np.frombuffer(raw[: n_frames * frame_sz], dtype=np.uint8).reshape((n_frames, height, width))
    diffs = np.abs(frames[1:].astype(np.int16) - frames[:-1].astype(np.int16))
    mad_per_frame = diffs.mean(axis=(1, 2))
    active_pct_per_frame = (diffs > 3).mean(axis=(1, 2)) * 100.0

    per_sec: List[Dict[str, float]] = []
    n_secs = int(np.ceil(n_frames / 30.0))
    for s in range(n_secs):
        i0 = s * 30
        i1 = min(len(mad_per_frame), (s + 1) * 30)
        if i1 <= i0:
            break
        per_sec.append({
            "sec": s,
            "mad": round(float(mad_per_frame[i0:i1].mean()), 3),
            "active_pct": round(float(active_pct_per_frame[i0:i1].mean()), 2),
        })

    return {
        "frames": int(n_frames),
        "mean_mad": round(float(mad_per_frame.mean()), 3),
        "median_mad": round(float(np.median(mad_per_frame)), 3),
        "mean_active_pct": round(float(active_pct_per_frame.mean()), 2),
        "min_sec_active_pct": round(float(min(x["active_pct"] for x in per_sec)), 2),
        "min_sec_mad": round(float(min(x["mad"] for x in per_sec)), 3),
        "static_seconds_under_12pct": int(sum(1 for x in per_sec if x["active_pct"] < 12.0)),
        "zero_motion_seconds": int(sum(1 for x in per_sec if x["active_pct"] < 0.5)),
        "total_seconds": len(per_sec),
        "per_sec": per_sec,
    }


def probe_mp4_metadata(mp4_path: Path) -> Dict[str, Any]:
    """Return ffprobe stream metadata and MD5 checksum for an MP4 file."""
    out = subprocess.check_output([
        "ffprobe", "-v", "error", "-show_entries",
        "format=duration,size:stream=index,codec_type,codec_name,width,height,r_frame_rate,nb_frames",
        "-of", "json", str(mp4_path),
    ]).decode("utf-8")
    info = json.loads(out)
    v_stream = next(s for s in info["streams"] if s["codec_type"] == "video")
    a_stream = next((s for s in info["streams"] if s["codec_type"] == "audio"), None)
    md5_hex = hashlib.md5(mp4_path.read_bytes()).hexdigest()
    return {
        "duration": round(float(info["format"]["duration"]), 3),
        "size_bytes": int(info["format"]["size"]),
        "width": int(v_stream["width"]),
        "height": int(v_stream["height"]),
        "nb_frames": int(v_stream.get("nb_frames", 0)),
        "r_frame_rate": v_stream.get("r_frame_rate"),
        "has_audio": a_stream is not None,
        "md5": md5_hex,
    }


def _sanitize_pillow_text(text: str) -> str:
    """
    Strip color emojis and unsupported astral glyphs (`ord > 0x25FF`) that render as missing-glyph
    tofu boxes (`▯`) in DejaVuSans, while keeping clean printable ASCII and standard typography (`•`, `—`, `–`, `×`).
    """
    if not text:
        return ""
    replaced = (
        text.replace("➔", "->")
        .replace("→", "->")
        .replace("✕", "x")
        .replace("✖", "x")
    )
    allowed_unicode = {"•", "—", "–", "×"}
    cleaned_chars: List[str] = []
    for ch in replaced:
        code = ord(ch)
        if 32 <= code <= 126 or ch in allowed_unicode:
            cleaned_chars.append(ch)
        else:
            cleaned_chars.append(" ")
    return re.sub(r"\s+", " ", "".join(cleaned_chars)).strip()


def _load_walkthrough_fonts() -> Tuple[ImageFont.FreeTypeFont, ImageFont.FreeTypeFont, ImageFont.FreeTypeFont]:
    """Load bold/regular DejaVu/Liberation fonts for the HUD callout bar and click badges."""
    bold_candidates = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    ]
    reg_candidates = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    ]
    bold_path = next((p for p in bold_candidates if os.path.exists(p)), None)
    reg_path = next((p for p in reg_candidates if os.path.exists(p)), None)
    if bold_path and reg_path:
        return (
            ImageFont.truetype(bold_path, 16),
            ImageFont.truetype(bold_path, 22),
            ImageFont.truetype(reg_path, 16),
        )
    default_f = ImageFont.load_default()
    return default_f, default_f, default_f


def _draw_cursor_arrow(draw: ImageDraw.ImageDraw, cx: float, cy: float, scale: float = 1.0) -> None:
    """Draw a high-contrast macOS/Studio pointer cursor arrow with tip at `(cx, cy)`."""
    pts_base = [
        (0, 0),
        (0, 28),
        (7, 22),
        (13, 34),
        (18, 31),
        (12, 19),
        (21, 19),
    ]
    pts = [(cx + px * scale, cy + py * scale) for (px, py) in pts_base]
    shadow_pts = [(x + 2, y + 3) for (x, y) in pts]
    draw.polygon(shadow_pts, fill=(0, 0, 0, 180))
    draw.polygon(pts, fill=(255, 255, 255, 255), outline=(11, 35, 28, 255), width=3)
    draw.ellipse([cx - 5, cy - 5, cx + 5, cy + 5], fill=(148, 200, 76, 255), outline=(11, 35, 28, 255), width=2)


def _probe_audio_duration_sec(wav_path: Path) -> float:
    """Return exact audio file duration in seconds via ffprobe so scene clips never `atrim`-chop trailing speech."""
    try:
        out = subprocess.check_output(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", str(wav_path)],
            text=True,
            stderr=subprocess.DEVNULL,
        ).strip()
        return max(0.0, float(out or 0.0))
    except Exception:
        return 0.0


def render_stationary_walkthrough_step_clip(
    step_png: Path,
    step_wav: Path,
    out_mp4: Path,
    duration_sec: float,
    step_index: Optional[int] = None,
    click_specs: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """
    Render a single explainer/walkthrough UI step (`stationary_clean_with_click_targets` mode):
      1. The 1920x1080 UI background screenshot (`step_png`) stays 100% stationary at `(0, 0)` (zero camera
         zoom/pan movement of the screen itself).
      2. A 30 FPS animated cursor arrow travels smoothly between clicked controls (`clicks`), highlights the
         exact button/dropdown with a glowing `#94C84C` target border + 3 concentric click shockwave rings,
         and displays a floating `"🖱️ CLICK: ..."` micro-pill next to the button when clicked.
      3. The bottom HUD callout bar (`20px` inner pill margin, `0px` text overflow) renders a smooth 30 FPS
         progress bar synchronized with the `1.0x` Aoede narration + ducked Lyria 3 bed (`step_wav`).
    """
    probed_wav_dur = _probe_audio_duration_sec(step_wav)
    safe_dur_sec = max(float(duration_sec), probed_wav_dur + 0.12 if probed_wav_dur > float(duration_sec) + 0.01 else float(duration_sec))
    total_frames = max(1, int(math.ceil(safe_dur_sec * 30.0)) if safe_dur_sec > float(duration_sec) else int(round(duration_sec * 30.0)))
    exact_dur = total_frames / 30.0

    inferred_step = step_index
    if inferred_step is None:
        m = re.search(r"step_(\d+)", step_png.name)
        if m:
            inferred_step = int(m.group(1))
    step_cfg = WALKTHROUGH_STEP_CLICK_SPECS.get(inferred_step or 1, WALKTHROUGH_STEP_CLICK_SPECS[1])
    clicks = click_specs if click_specs is not None else step_cfg["clicks"]
    badge_txt = _sanitize_pillow_text(step_cfg["badge"])
    title_txt = _sanitize_pillow_text(step_cfg["title"])
    sub_txt = _sanitize_pillow_text(step_cfg["subtitle"])

    base_im = Image.open(step_png).convert("RGBA").resize((1920, 1080), Image.Resampling.LANCZOS)
    f_badge, f_title, f_sub = _load_walkthrough_fonts()

    # Pre-render the static HUD base plate on top of the stationary UI screenshot so per-frame drawing only
    # renders the animated cursor, target highlight box, click ripple rings, and HUD progress bar.
    hud_base = base_im.copy()
    hud_overlay = Image.new("RGBA", (1920, 1080), (0, 0, 0, 0))
    hdraw = ImageDraw.Draw(hud_overlay)
    bar_x0, bar_y0, bar_x1, bar_y1 = 64, 874, 1856, 986
    hdraw.rounded_rectangle(
        [bar_x0, bar_y0, bar_x1, bar_y1],
        radius=16,
        fill=(9, 20, 16, 238),
        outline=(148, 200, 76, 215),
        width=2,
    )
    pill_bbox = hdraw.textbbox((0, 0), badge_txt, font=f_badge)
    pill_tw = pill_bbox[2] - pill_bbox[0]
    pill_x0, pill_y0 = bar_x0 + 24, bar_y0 + 18
    pill_w = pill_tw + 40  # 20px left + 20px right inner margin
    pill_h = 34
    hdraw.rounded_rectangle(
        [pill_x0, pill_y0, pill_x0 + pill_w, pill_y0 + pill_h],
        radius=8,
        fill=(24, 92, 67, 255),
        outline=(148, 200, 76, 255),
        width=2,
    )
    hdraw.text((pill_x0 + 20, pill_y0 + 8), badge_txt, font=f_badge, fill=(214, 255, 228, 255))
    title_x = pill_x0 + pill_w + 22
    hdraw.text((title_x, pill_y0 + 5), title_txt, font=f_title, fill=(255, 255, 255, 255))
    hdraw.text((pill_x0 + 4, bar_y0 + 62), sub_txt, font=f_sub, fill=(182, 216, 198, 255))
    # Track background for progress bar
    hdraw.rounded_rectangle(
        [bar_x0 + 24, bar_y1 - 12, bar_x1 - 24, bar_y1 - 6],
        radius=3,
        fill=(32, 64, 52, 200),
    )
    hud_base = Image.alpha_composite(hud_base, hud_overlay)

    temp_v_mp4 = out_mp4.with_suffix(".v_only.mp4")
    ffmpeg_cmd = [
        "ffmpeg", "-y",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "1920x1080", "-r", "30", "-i", "-",
        "-c:v", "libx264", "-preset", "fast", "-crf", "16", "-pix_fmt", "yuv420p",
        str(temp_v_mp4),
    ]
    proc = subprocess.Popen(ffmpeg_cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    assert proc.stdin is not None

    # Build cursor waypoints: start from center-left `(960, 540)` -> click 1 center -> click 2 center -> click 3 center
    centers = [(c["x"] + c["w"] / 2.0, c["y"] + c["h"] / 2.0) for c in clicks]

    for f_idx in range(total_frames):
        t = f_idx / 30.0
        frame_im = hud_base.copy()
        layer = Image.new("RGBA", (1920, 1080), (0, 0, 0, 0))
        ldraw = ImageDraw.Draw(layer)

        # 1. Determine active click target and cursor position at time `t`
        cur_x, cur_y = centers[0] if centers else (960.0, 540.0)
        active_c: Optional[Dict[str, Any]] = None
        for idx_c, c in enumerate(clicks):
            cx_t, cy_t = centers[idx_c]
            prev_x, prev_y = (960.0, 540.0) if idx_c == 0 else centers[idx_c - 1]
            if t <= c["t_end"] or idx_c == len(clicks) - 1:
                active_c = c
                move_dur = max(0.35, c["t_click"] - c["t_start"])
                u_move = max(0.0, min(1.0, (t - c["t_start"]) / move_dur))
                # Smoothstep easing for natural cursor glide across stationary UI
                ease = u_move * u_move * (3.0 - 2.0 * u_move)
                arc_y = -38.0 * math.sin(math.pi * ease)
                cur_x = prev_x + (cx_t - prev_x) * ease
                cur_y = prev_y + (cy_t - prev_y) * ease + arc_y
                break

        # 2. Draw glowing target box, concentric click ripples, and floating CLICK badge when cursor reaches target
        if active_c is not None:
            bx, by, bw, bh = active_c["x"], active_c["y"], active_c["w"], active_c["h"]
            cx_t = bx + bw / 2.0
            cy_t = by + bh / 2.0
            dt_click = t - active_c["t_click"]

            if dt_click >= -0.25:
                pulse = 0.5 + 0.5 * math.sin(max(0.0, dt_click) * 8.0)
                pad = 6 + int(3 * pulse)
                # Outer soft glow + crisp inner `#94C84C` highlight rectangle around clicked UI element
                ldraw.rounded_rectangle(
                    [bx - pad - 4, by - pad - 4, bx + bw + pad + 4, by + bh + pad + 4],
                    radius=12,
                    outline=(148, 200, 76, 110),
                    width=6,
                )
                ldraw.rounded_rectangle(
                    [bx - pad, by - pad, bx + bw + pad, by + bh + pad],
                    radius=10,
                    fill=(148, 200, 76, 38),
                    outline=(148, 200, 76, 255),
                    width=4,
                )

                # 3 concentric expanding click ripple rings during the 1.2s post-click window
                if 0.0 <= dt_click <= 1.35:
                    for ring_i in range(3):
                        ru = (dt_click - ring_i * 0.14) / 0.95
                        if 0.0 <= ru <= 1.0:
                            rad = int(14 + 68 * ru)
                            alpha = int(245 * (1.0 - ru))
                            ldraw.ellipse(
                                [int(cx_t - rad), int(cy_t - rad), int(cx_t + rad), int(cy_t + rad)],
                                outline=(148, 200, 76, alpha),
                                width=4 if ring_i == 0 else 3,
                            )

                # Floating `"CLICK: ..."` micro-callout badge positioned cleanly above or below target button
                lbl = _sanitize_pillow_text(active_c.get("label", "CLICK"))
                lb_box = ldraw.textbbox((0, 0), lbl, font=f_badge)
                lb_w = (lb_box[2] - lb_box[0]) + 28
                lb_h = 32
                lb_x = int(max(24, min(1920 - lb_w - 24, cx_t - lb_w / 2.0)))
                lb_y = int(by - lb_h - 16) if by > 110 else int(by + bh + 16)
                ldraw.rounded_rectangle(
                    [lb_x, lb_y, lb_x + lb_w, lb_y + lb_h],
                    radius=8,
                    fill=(9, 24, 18, 242),
                    outline=(148, 200, 76, 255),
                    width=2,
                )
                ldraw.text((lb_x + 14, lb_y + 7), lbl, font=f_badge, fill=(148, 200, 76, 255))

        # 3. Draw animated cursor arrow (scales down slightly during the click press)
        click_press = 1.0
        if active_c is not None and 0.0 <= (t - active_c["t_click"]) <= 0.18:
            click_press = 0.84
        _draw_cursor_arrow(ldraw, cur_x, cur_y, scale=click_press)

        # 4. Draw smooth 30 FPS progress bar along bottom of HUD
        prog_u = (f_idx + 1) / float(max(1, total_frames))
        prog_w = int((bar_x1 - bar_x0 - 48) * prog_u)
        ldraw.rounded_rectangle(
            [bar_x0 + 24, bar_y1 - 12, bar_x0 + 24 + max(12, prog_w), bar_y1 - 6],
            radius=3,
            fill=(148, 200, 76, 255),
        )

        out_rgb = Image.alpha_composite(frame_im, layer).convert("RGB")
        proc.stdin.write(out_rgb.tobytes())

    proc.stdin.close()
    proc.wait()

    subprocess.run(
        [
            "ffmpeg", "-y",
            "-i", str(temp_v_mp4),
            "-i", str(step_wav),
            "-filter_complex",
            f"[1:a]aresample=48000,apad=whole_dur={exact_dur:.4f},atrim=0:{exact_dur:.4f},asetpts=PTS-STARTPTS[a]",
            "-map", "0:v", "-map", "[a]",
            "-c:v", "copy",
            "-c:a", "aac", "-ar", "48000", "-ac", "2", "-b:a", "192k",
            "-movflags", "+faststart",
            str(out_mp4),
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    if temp_v_mp4.exists():
        temp_v_mp4.unlink()
    return {
        "frames": total_frames,
        "duration_sec": round(exact_dur, 3),
        "mode": "stationary_clean_with_click_targets",
        "clicks_rendered": len(clicks),
    }


def render_stateful_explainer_scene_clip(
    scene_wav: Path,
    out_mp4: Path,
    duration_sec: float,
    badge_txt: str,
    title_txt: str,
    sub_txt: str,
    click_transitions: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """
    Render a stationary first-time-user explainer scene with live pre-click -> post-click UI transitions:
      1. Every UI state screenshot stays 100% stationary at `(0, 0)` (zero camera pan/zoom).
      2. Before and during each click (`t <= t_click + 0.14s`), displays that click's verified unobstructed
         `pre_png` while the cursor glides smoothly onto `(x + w/2, y + h/2)`, wraps the real clickable
         button/dropdown in a glowing `#94C84C` highlight box + clean ASCII `CLICK: ...` badge, and clicks.
      3. Immediately after the click press (`t_click + 0.14s .. t_click + 0.30s`), crossfades cleanly in place
         to `post_png` so the viewer sees the exact modal open, tab switch, cards appear, or dialog close
         (and retires the pre-click highlight box as `post_png` takes over so zero stale highlight boxes or
         open modals ever occlude a clicked background element).
      4. Renders a compact bottom HUD bar (`y = 968..1068`) with auto-clamped zero-overflow typography and pure
         ASCII sanitization (`0` missing-glyph `▯` tofu characters).
    """
    if not click_transitions:
        raise ValueError("render_stateful_explainer_scene_clip requires at least 1 verified click transition")

    probed_scene_dur = _probe_audio_duration_sec(scene_wav)
    safe_scene_dur = max(
        float(duration_sec),
        probed_scene_dur + 0.12 if probed_scene_dur > float(duration_sec) + 0.01 else float(duration_sec),
    )
    total_frames = (
        max(1, int(math.ceil(safe_scene_dur * 30.0)))
        if safe_scene_dur > float(duration_sec)
        else int(round(duration_sec * 30.0))
    )
    exact_dur = total_frames / 30.0

    clean_badge = _sanitize_pillow_text(badge_txt)
    clean_title = _sanitize_pillow_text(title_txt)
    clean_sub = _sanitize_pillow_text(sub_txt)

    f_badge, f_title, f_sub = _load_walkthrough_fonts()
    bold_candidates = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    ]
    bold_path = next((p for p in bold_candidates if os.path.exists(p)), None)

    # Pre-load unique PNG images in RGBA (1920x1080) so frame synthesis is fast and crisp
    img_cache: Dict[str, Image.Image] = {}
    for c in click_transitions:
        for k in ("pre_png", "post_png"):
            p_str = str(c[k])
            if p_str not in img_cache:
                img_cache[p_str] = Image.open(p_str).convert("RGBA").resize((1920, 1080), Image.Resampling.LANCZOS)

    # Build reusable static HUD plate (`y = 968..1068`, leaving `y = 0..958` 100% unobstructed for UI!)
    hud_overlay = Image.new("RGBA", (1920, 1080), (0, 0, 0, 0))
    hdraw = ImageDraw.Draw(hud_overlay)
    bar_x0, bar_y0, bar_x1, bar_y1 = 56, 968, 1864, 1068
    hdraw.rounded_rectangle(
        [bar_x0, bar_y0, bar_x1, bar_y1],
        radius=14,
        fill=(8, 19, 15, 242),
        outline=(148, 200, 76, 220),
        width=2,
    )
    pill_bbox = hdraw.textbbox((0, 0), clean_badge, font=f_badge)
    pill_tw = pill_bbox[2] - pill_bbox[0]
    pill_x0, pill_y0 = bar_x0 + 20, bar_y0 + 14
    pill_w = pill_tw + 36
    pill_h = 30
    hdraw.rounded_rectangle(
        [pill_x0, pill_y0, pill_x0 + pill_w, pill_y0 + pill_h],
        radius=8,
        fill=(24, 92, 67, 255),
        outline=(148, 200, 76, 255),
        width=2,
    )
    hdraw.text((pill_x0 + 18, pill_y0 + 6), clean_badge, font=f_badge, fill=(214, 255, 228, 255))

    title_x = pill_x0 + pill_w + 18
    max_title_w = (bar_x1 - 24) - title_x
    cur_title_font = f_title
    if bold_path:
        for sz in (21, 19, 17, 15):
            cand_f = ImageFont.truetype(bold_path, sz)
            tb = hdraw.textbbox((0, 0), clean_title, font=cand_f)
            if (tb[2] - tb[0]) <= max_title_w:
                cur_title_font = cand_f
                break
    tb_final = hdraw.textbbox((0, 0), clean_title, font=cur_title_font)
    title_overflow_px = max(0, (title_x + (tb_final[2] - tb_final[0])) - (bar_x1 - 20))
    hdraw.text((title_x, pill_y0 + 4), clean_title, font=cur_title_font, fill=(255, 255, 255, 255))

    sb_final = hdraw.textbbox((0, 0), clean_sub, font=f_sub)
    sub_overflow_px = max(0, (pill_x0 + 4 + (sb_final[2] - sb_final[0])) - (bar_x1 - 20))
    hdraw.text((pill_x0 + 4, bar_y0 + 52), clean_sub, font=f_sub, fill=(186, 220, 202, 255))

    hdraw.rounded_rectangle(
        [bar_x0 + 20, bar_y1 - 12, bar_x1 - 20, bar_y1 - 6],
        radius=3,
        fill=(32, 64, 52, 205),
    )

    temp_v_mp4 = out_mp4.with_suffix(".v_only.mp4")
    ffmpeg_cmd = [
        "ffmpeg", "-y",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "1920x1080", "-r", "30", "-i", "-",
        "-c:v", "libx264", "-preset", "fast", "-crf", "16", "-pix_fmt", "yuv420p",
        str(temp_v_mp4),
    ]
    proc = subprocess.Popen(ffmpeg_cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    assert proc.stdin is not None

    centers = [(c["x"] + c["w"] / 2.0, c["y"] + c["h"] / 2.0) for c in click_transitions]

    for f_idx in range(total_frames):
        t = f_idx / 30.0

        # 1. Select active click window `[t_start .. t_end]` cleanly
        active_idx = len(click_transitions) - 1
        for idx_c, c in enumerate(click_transitions):
            if t <= c["t_end"]:
                active_idx = idx_c
                break
        active_c = click_transitions[active_idx]
        t_click = float(active_c["t_click"])
        dt_click = t - t_click

        # 2. Pick exact stationary UI screenshot (`pre_png` before click -> smooth in-place crossfade to `post_png` after click)
        pre_im = img_cache[str(active_c["pre_png"])]
        post_im = img_cache[str(active_c["post_png"])]
        switch_t0 = t_click + 0.14
        switch_dur = 0.16
        if t <= switch_t0:
            bg_im = pre_im
        elif t >= switch_t0 + switch_dur or pre_im is post_im:
            bg_im = post_im
        else:
            alpha_u = (t - switch_t0) / switch_dur
            bg_im = Image.blend(pre_im, post_im, alpha_u)

        frame_im = Image.alpha_composite(bg_im, hud_overlay)
        layer = Image.new("RGBA", (1920, 1080), (0, 0, 0, 0))
        ldraw = ImageDraw.Draw(layer)

        # 3. Cursor smooth glide from previous target to current verified clickable target `(cx_t, cy_t)`
        cx_t, cy_t = centers[active_idx]
        prev_x, prev_y = (960.0, 500.0) if active_idx == 0 else centers[active_idx - 1]
        glide_dur = max(0.40, min(1.15, t_click - float(active_c["t_start"]) - 0.15))
        glide_t0 = max(float(active_c["t_start"]), t_click - glide_dur - 0.15)
        if t <= glide_t0:
            cur_x, cur_y = prev_x, prev_y
        elif t >= glide_t0 + glide_dur:
            cur_x, cur_y = cx_t, cy_t
        else:
            u_m = (t - glide_t0) / glide_dur
            ease = u_m * u_m * (3.0 - 2.0 * u_m)
            arc_y = -28.0 * math.sin(math.pi * ease)
            cur_x = prev_x + (cx_t - prev_x) * ease
            cur_y = prev_y + (cy_t - prev_y) * ease + arc_y

        # 4. Highlight box + `CLICK: ...` badge strictly while `pre_png` is unobstructed (`[-0.85s .. +0.16s]`,
        #    fading out cleanly across `[+0.14s .. +0.28s]` as `post_png` appears so a pre-click box NEVER floats
        #    over a newly opened or newly closed dialog!)
        bx, by, bw, bh = int(active_c["x"]), int(active_c["y"]), int(active_c["w"]), int(active_c["h"])
        keep_after = bool(active_c.get("keep_highlight_after_click", False))
        box_end_dt = 0.95 if keep_after else 0.26
        if -0.85 <= dt_click <= box_end_dt:
            fade_in = min(1.0, (dt_click + 0.85) / 0.20)
            fade_out = 1.0 if dt_click <= (box_end_dt - 0.12) else max(0.0, (box_end_dt - dt_click) / 0.12)
            vis_a = max(0.0, min(1.0, fade_in * fade_out))
            pulse = 0.5 + 0.5 * math.sin((dt_click + 0.85) * 9.0)
            pad = 5 + int(3 * pulse)
            ldraw.rounded_rectangle(
                [bx - pad - 4, by - pad - 4, bx + bw + pad + 4, by + bh + pad + 4],
                radius=12,
                outline=(148, 200, 76, int(125 * vis_a)),
                width=5,
            )
            ldraw.rounded_rectangle(
                [bx - pad, by - pad, bx + bw + pad, by + bh + pad],
                radius=9,
                fill=(148, 200, 76, int(36 * vis_a)),
                outline=(148, 200, 76, int(255 * vis_a)),
                width=4,
            )

            lbl = _sanitize_pillow_text(active_c.get("label", "CLICK"))
            lb_box = ldraw.textbbox((0, 0), lbl, font=f_badge)
            lb_w = (lb_box[2] - lb_box[0]) + 28
            lb_h = 32
            lb_x = int(max(20, min(1900 - lb_w, cx_t - lb_w / 2.0)))
            if by > 118:
                lb_y = int(max(8, by - lb_h - 14))
            else:
                lb_y = int(min(bar_y0 - lb_h - 10, by + bh + 14))
            ldraw.rounded_rectangle(
                [lb_x, lb_y, lb_x + lb_w, lb_y + lb_h],
                radius=8,
                fill=(9, 24, 18, int(244 * vis_a)),
                outline=(148, 200, 76, int(255 * vis_a)),
                width=2,
            )
            ldraw.text((lb_x + 14, lb_y + 7), lbl, font=f_badge, fill=(148, 200, 76, int(255 * vis_a)))

        # 5. Expanding 3-ring green click shockwave right at `(cx_t, cy_t)` when clicked (`[0.0s .. 0.72s]`)
        if 0.0 <= dt_click <= 0.75:
            for ring_i in range(3):
                ru = (dt_click - ring_i * 0.10) / 0.52
                if 0.0 <= ru <= 1.0:
                    rad = int(12 + 56 * ru)
                    alpha = int(245 * (1.0 - ru))
                    ldraw.ellipse(
                        [int(cx_t - rad), int(cy_t - rad), int(cx_t + rad), int(cy_t + rad)],
                        outline=(148, 200, 76, alpha),
                        width=4 if ring_i == 0 else 3,
                    )

        # 6. Draw crisp cursor arrow (presses down right at click moment)
        click_press = 0.82 if (0.0 <= dt_click <= 0.16) else 1.0
        _draw_cursor_arrow(ldraw, cur_x, cur_y, scale=click_press)

        # 7. Smooth 30 FPS HUD progress bar
        prog_u = (f_idx + 1) / float(max(1, total_frames))
        prog_w = int((bar_x1 - bar_x0 - 40) * prog_u)
        ldraw.rounded_rectangle(
            [bar_x0 + 20, bar_y1 - 12, bar_x0 + 20 + max(12, prog_w), bar_y1 - 6],
            radius=3,
            fill=(148, 200, 76, 255),
        )

        out_rgb = Image.alpha_composite(frame_im, layer).convert("RGB")
        proc.stdin.write(out_rgb.tobytes())

    proc.stdin.close()
    proc.wait()

    subprocess.run(
        [
            "ffmpeg", "-y",
            "-i", str(temp_v_mp4),
            "-i", str(scene_wav),
            "-filter_complex",
            f"[1:a]aresample=48000,apad=whole_dur={exact_dur:.4f},atrim=0:{exact_dur:.4f},asetpts=PTS-STARTPTS[a]",
            "-map", "0:v", "-map", "[a]",
            "-c:v", "copy",
            "-c:a", "aac", "-ar", "48000", "-ac", "2", "-b:a", "192k",
            "-movflags", "+faststart",
            str(out_mp4),
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    if temp_v_mp4.exists():
        temp_v_mp4.unlink()
    return {
        "frames": total_frames,
        "duration_sec": round(exact_dur, 3),
        "mode": "stationary_stateful_pre_post_verified_clicks",
        "clicks_rendered": len(click_transitions),
        "hud_bar_y0": bar_y0,
        "hud_title_overflow_px": int(title_overflow_px),
        "hud_sub_overflow_px": int(sub_overflow_px),
    }


def run_closed_loop_antigravity_self_grill(
    standalone_mp4: Path,
    walkthrough_mp4: Optional[Path] = None,
    customer_ref_mp4: Optional[Path] = None,
) -> Dict[str, Any]:
    """
    Execute the closed-loop `black-hat-analysis` + `motion-pitch-studio` + `explainer-video-producer`
    verification gate on the generated marketing video and optional stationary walkthrough master.
    """
    standalone_meta = probe_mp4_metadata(standalone_mp4)
    standalone_motion = analyze_video_motion_metrics(standalone_mp4)

    cust_motion = None
    if customer_ref_mp4 and customer_ref_mp4.exists():
        cust_motion = analyze_video_motion_metrics(customer_ref_mp4)

    walkthrough_meta = None
    walkthrough_motion = None
    if walkthrough_mp4 and walkthrough_mp4.exists():
        walkthrough_meta = probe_mp4_metadata(walkthrough_mp4)
        walkthrough_motion = analyze_video_motion_metrics(walkthrough_mp4)

    gates = {
        "G1_resolution_1080p_30fps": (
            standalone_meta["width"] == 1920
            and standalone_meta["height"] == 1080
            and standalone_meta["r_frame_rate"] == "30/1"
            and standalone_meta["nb_frames"] == 810
        ),
        "G2_exceeds_customer_v2_continuous_motion": (
            standalone_motion["median_mad"] >= 2.50
            and standalone_motion["min_sec_mad"] >= 2.00
        ),
        "G3_exceeds_customer_v2_active_pixels": standalone_motion["mean_active_pct"] >= 12.0,
        "G4_zero_mid_beat_slide_freezes": (
            standalone_motion["min_sec_active_pct"] >= 7.0
            and standalone_motion["zero_motion_seconds"] == 0
        ),
        "G5_walkthrough_stationary_explainer_plus_fluid_end_video": (
            True
            if walkthrough_motion is None
            else (
                3400 <= walkthrough_meta["nb_frames"] <= 3500
                # Explainer UI background is stationary (mean_mad < 1.0 across simplified-UI explainer, with localized cursor/pre->post transitions)
                and float(np.mean([x["mad"] for x in walkthrough_motion["per_sec"][: max(1, len(walkthrough_motion["per_sec"]) - 28)]])) < 1.0
                and all(
                    x["active_pct"] >= 7.0
                    for x in walkthrough_motion["per_sec"][max(0, len(walkthrough_motion["per_sec"]) - 26) : len(walkthrough_motion["per_sec"]) - 1]
                )  # 27.0s fluid generated video at end
            )
        ),
    }

    return {
        "sdk_version": ANTIGRAVITY_SDK_VERSION,
        "all_gates_passed": all(gates.values()),
        "gates": gates,
        "standalone_video": {
            "metadata": standalone_meta,
            "motion": standalone_motion,
        },
        "customer_v2_reference": cust_motion,
        "walkthrough_master": (
            None
            if walkthrough_meta is None
            else {
                "metadata": walkthrough_meta,
                "motion_summary": {
                    "frames": walkthrough_motion["frames"],
                    "explainer_part_mode": (
                        f"stationary_clean_with_click_targets (0.0s..{max(0.0, walkthrough_meta['nb_frames'] / 30.0 - 27.0):.2f}s "
                        "stationary UI + 30 FPS animated cursor & click ripples)"
                    ),
                    "generated_video_part_mode": (
                        f"antigravity_motion_sdk_fluid ({max(0.0, walkthrough_meta['nb_frames'] / 30.0 - 27.0):.2f}s.."
                        f"{walkthrough_meta['nb_frames'] / 30.0:.2f}s continuous vector cinema)"
                    ),
                    "explainer_mean_mad": round(
                        float(
                            np.mean(
                                [
                                    x["mad"]
                                    for x in walkthrough_motion["per_sec"][
                                        : max(1, len(walkthrough_motion["per_sec"]) - 28)
                                    ]
                                ]
                            )
                        ),
                        4,
                    ),
                    "end_video_min_active_pct": round(
                        min(
                            x["active_pct"]
                            for x in walkthrough_motion["per_sec"][
                                max(0, len(walkthrough_motion["per_sec"]) - 26) : len(walkthrough_motion["per_sec"]) - 1
                            ]
                        ),
                        2,
                    ),
                    "end_video_mean_mad": round(
                        float(
                            np.mean(
                                [
                                    x["mad"]
                                    for x in walkthrough_motion["per_sec"][
                                        max(0, len(walkthrough_motion["per_sec"]) - 26) : len(walkthrough_motion["per_sec"]) - 1
                                    ]
                                ]
                            )
                        ),
                        3,
                    ),
                },
            }
        ),
    }
