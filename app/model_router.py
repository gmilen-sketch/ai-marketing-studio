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

"""Dynamic, environment-driven Gemini & media model router for AI Marketing Studio.

Reads all configuration from ``os.environ`` at call time so runtime overrides
and tests never suffer from import-time model or region lock-in.
"""

from __future__ import annotations

import os
import time
from typing import Any, Callable, TypeVar

from google import genai
from google.genai import types

T = TypeVar("T")

COMPUTE_PROFILES: tuple[str, ...] = (
    "Live_Demo_Fast",
    "Balanced_Production",
    "Hero_Campaign",
)

_LEGACY_VIDEO_ALIASES: dict[str, str] = {
    "gemini-omni-flash-preview": "video",
    "gemini-omni-flash": "video",
    "gemini-omni": "video",
    "veo-3.1-lite": "video_fallback",
    "veo-3.1-fast": "video_fallback",
    "veo-3.0-generate-001": "video_fallback",
    "veo-3.0-fast-generate-001": "video_fallback",
    "veo-2.0-generate-001": "video_fallback",
    "veo-3": "video_fallback",
    "veo-2": "video_fallback",
}

_TRANSIENT_TOKENS: tuple[str, ...] = (
    "429",
    "503",
    "504",
    "resource_exhausted",
    "unavailable",
    "deadline_exceeded",
    "too many requests",
    "service unavailable",
    "rate limit",
    "temporarily unavailable",
)


def get_gcp_project() -> str:
    """Returns configured GCP project ID at call time, or empty string if unset."""
    return (
        os.environ.get("GOOGLE_CLOUD_PROJECT")
        or os.environ.get("GCP_PROJECT")
        or ""
    ).strip()


def get_inference_location() -> str:
    """Returns Vertex AI / Gemini inference location at call time (default: 'global')."""
    return (
        os.environ.get("GOOGLE_CLOUD_LOCATION")
        or os.environ.get("GEMINI_LOCATION")
        or "global"
    ).strip() or "global"


def get_agent_model() -> str:
    """Primary conversational & copy generation model."""
    return (
        os.environ.get("AMS_AGENT_MODEL")
        or os.environ.get("GEMINI_MODEL")
        or "gemini-4-hydrogen"
    ).strip() or "gemini-4-hydrogen"


def get_strategy_critic_model() -> str:
    """High-reasoning strategy & visual quality critic model."""
    return (
        os.environ.get("AMS_STRATEGY_CRITIC_MODEL") or "gemini-4-neon"
    ).strip() or "gemini-4-neon"


def get_fast_model() -> str:
    """Ultra-low-latency utility & classification model."""
    return (
        os.environ.get("AMS_FAST_MODEL") or "gemini-3.5-flash-lite"
    ).strip() or "gemini-3.5-flash-lite"


def get_fallback_model() -> str:
    """GA fallback model when primary tier is unavailable."""
    return (
        os.environ.get("AMS_FALLBACK_MODEL") or "gemini-3.8-flash"
    ).strip() or "gemini-3.8-flash"


def get_hero_model() -> str:
    """Frontier Hero Campaign reasoning model (requires explicit HITL confirmation)."""
    return (
        os.environ.get("AMS_HERO_MODEL") or "gemini-4-carbon"
    ).strip() or "gemini-4-carbon"


def get_image_model() -> str:
    """Primary high-fidelity image generation/editing model (Nano Banana 3 GA)."""
    return (
        os.environ.get("AMS_IMAGE_MODEL") or "gemini-nano-banana-3"
    ).strip() or "gemini-nano-banana-3"


def get_image_fast_model() -> str:
    """Low-latency image generation model for Live Demo Fast profile."""
    return (
        os.environ.get("AMS_IMAGE_FAST_MODEL") or "gemini-nano-banana-2.1"
    ).strip() or "gemini-nano-banana-2.1"


def get_image_fallback_models() -> tuple[str, ...]:
    """Ordered tuple of fallback image generation model slugs."""
    raw = os.environ.get(
        "AMS_IMAGE_FALLBACK_MODELS",
        "gemini-nano-banana-2.1",
    )
    items = tuple(part.strip() for part in raw.split(",") if part.strip())
    return items or ("gemini-nano-banana-2.1",)


def get_video_model() -> str:
    """Primary multimodal video generation model."""
    return (
        os.environ.get("AMS_VIDEO_MODEL") or "gemini-omni-1.2-flash"
    ).strip() or "gemini-omni-1.2-flash"


def get_video_fallback_model() -> str:
    """Fallback Veo video generation model."""
    return (
        os.environ.get("AMS_VIDEO_FALLBACK_MODEL") or "veo-3.1-fast-generate-001"
    ).strip() or "veo-3.1-fast-generate-001"


def get_lipsync_model() -> str:
    """Primary frame-accurate frozen-audio lip-sync video model (Omni 1.2 Flash)."""
    return (
        os.environ.get("AMS_LIPSYNC_MODEL") or "gemini-omni-1.2-flash"
    ).strip() or "gemini-omni-1.2-flash"


def get_tts_model() -> str:
    """Primary Gemini speech synthesis model."""
    return (
        os.environ.get("AMS_TTS_MODEL") or "gemini-3.8-flash-tts"
    ).strip() or "gemini-3.8-flash-tts"


def get_tts_fast_model() -> str:
    """Low-latency Gemini speech synthesis model."""
    return (
        os.environ.get("AMS_TTS_FAST_MODEL") or "gemini-3.8-flash-lite-tts"
    ).strip() or "gemini-3.8-flash-lite-tts"


def get_music_model() -> str:
    """Primary Lyria instrumental/music clip model."""
    return (
        os.environ.get("AMS_MUSIC_MODEL") or "lyria-3-clip-preview"
    ).strip() or "lyria-3-clip-preview"


def get_music_pro_model() -> str:
    """Pro Lyria full-composition music model."""
    return (
        os.environ.get("AMS_MUSIC_PRO_MODEL") or "lyria-3-pro-preview"
    ).strip() or "lyria-3-pro-preview"


def get_music_fallback_model() -> str:
    """Fallback GA Lyria model."""
    return (
        os.environ.get("AMS_MUSIC_FALLBACK_MODEL") or "lyria-002"
    ).strip() or "lyria-002"


def get_embedding_model() -> str:
    """Primary multimodal embedding model."""
    return (
        os.environ.get("AMS_EMBEDDING_MODEL") or "gemini-embedding-2"
    ).strip() or "gemini-embedding-2"


def get_decision_model() -> str:
    """Primary calibrated multimodal decision & marketing benchmark gate model."""
    return (
        os.environ.get("AMS_DECISION_MODEL") or "gemini-decision-1"
    ).strip() or "gemini-decision-1"


def normalize_thinking_level(level: str, model_name: str = "") -> str:
    """Normalizes thinking effort labels for Gemini 3.x/4.x API compatibility."""
    lvl = (level or "MEDIUM").strip().upper()
    model_lower = (model_name or "").strip().lower()

    if lvl == "MINIMAL" and model_lower.startswith("gemini-4"):
        return "LOW"

    if lvl not in {"MINIMAL", "LOW", "MEDIUM", "HIGH", "XHIGH"}:
        return "MEDIUM"

    if lvl == "XHIGH" and not (
        model_lower.startswith("gemini-4-neon")
        or model_lower.startswith("gemini-4-hydrogen")
    ):
        return "HIGH"

    if lvl == "MINIMAL" and not model_lower:
        return "MEDIUM"

    return lvl


def resolve_profile_models(
    profile: str,
    confirm_hero_compute: bool = False,
) -> dict[str, Any]:
    """Resolves model and thinking effort settings for the requested compute profile."""
    raw_profile = (profile or "Balanced_Production").strip()
    canonical_map = {p.lower(): p for p in COMPUTE_PROFILES}
    canonical = canonical_map.get(raw_profile.lower())

    warning: str | None = None
    if canonical is None:
        canonical = "Balanced_Production"
        warning = f"Unknown compute profile '{raw_profile}'; defaulted to Balanced_Production."

    if canonical == "Live_Demo_Fast":
        agent = get_agent_model()
        return {
            "profile": "Live_Demo_Fast",
            "requested_profile": raw_profile,
            "agent_model": agent,
            "thinking_level": normalize_thinking_level("LOW", agent),
            "image_model": get_image_fast_model(),
            "critic_model": agent,
            "critic_thinking_level": normalize_thinking_level("LOW", agent),
            "video_model": get_video_model(),
            "decision_model": get_decision_model(),
            "resolution": "1K",
            "hero_confirmed": False,
            "downgraded_warning": warning,
        }

    if canonical == "Hero_Campaign":
        if not confirm_hero_compute:
            agent = get_agent_model()
            critic = get_strategy_critic_model()
            return {
                "profile": "Balanced_Production",
                "requested_profile": raw_profile,
                "agent_model": agent,
                "thinking_level": normalize_thinking_level("MEDIUM", agent),
                "image_model": get_image_model(),
                "critic_model": critic,
                "critic_thinking_level": normalize_thinking_level("HIGH", critic),
                "video_model": get_video_model(),
                "decision_model": get_decision_model(),
                "resolution": "2K",
                "hero_confirmed": False,
                "downgraded_warning": (
                    "Hero_Campaign requires confirm_hero_compute=True; "
                    "downgraded to Balanced_Production."
                ),
            }
        hero = get_hero_model()
        critic = get_strategy_critic_model()
        return {
            "profile": "Hero_Campaign",
            "requested_profile": raw_profile,
            "agent_model": hero,
            "thinking_level": normalize_thinking_level("HIGH", hero),
            "image_model": get_image_model(),
            "critic_model": critic,
            "critic_thinking_level": normalize_thinking_level("HIGH", critic),
            "video_model": get_video_model(),
            "decision_model": get_decision_model(),
            "resolution": "4K",
            "image_resolution": "4K",
            "video_resolution": "4K",
            "hero_confirmed": True,
            "downgraded_warning": None,
        }

    agent = get_agent_model()
    critic = get_strategy_critic_model()
    return {
        "profile": "Balanced_Production",
        "requested_profile": raw_profile,
        "agent_model": agent,
        "thinking_level": normalize_thinking_level("MEDIUM", agent),
        "image_model": get_image_model(),
        "critic_model": critic,
        "critic_thinking_level": normalize_thinking_level("HIGH", critic),
        "video_model": get_video_model(),
        "decision_model": get_decision_model(),
        "resolution": "2K",
        "hero_confirmed": False,
        "downgraded_warning": warning,
    }


def _coerce_thinking_level(level_str: str) -> Any:
    """Converts normalized thinking string to SDK ThinkingLevel enum when supported."""
    enum_cls = getattr(types, "ThinkingLevel", None)
    if enum_cls is not None:
        member = getattr(enum_cls, level_str, None)
        if member is not None:
            return member
        if level_str == "XHIGH":
            high_member = getattr(enum_cls, "HIGH", None)
            if high_member is not None:
                return high_member
    return level_str


def build_generate_content_config(
    model_name: str,
    *,
    thinking_level: str | None = None,
    include_thoughts: bool = False,
    response_mime_type: str | None = None,
    response_schema: Any = None,
    temperature: float | None = None,
    system_instruction: Any = None,
    image_config: Any = None,
    response_modalities: list[str] | None = None,
    speech_config: Any = None,
) -> types.GenerateContentConfig:
    """Builds a types.GenerateContentConfig without unsupported thinking_budget or forced penalties."""
    cfg_kwargs: dict[str, Any] = {}

    if thinking_level is not None or include_thoughts:
        norm = normalize_thinking_level(thinking_level or "MEDIUM", model_name)
        thinking_cls = getattr(types, "ThinkingConfig", None)
        if thinking_cls is not None:
            cfg_kwargs["thinking_config"] = thinking_cls(
                thinking_level=_coerce_thinking_level(norm),
                include_thoughts=bool(include_thoughts),
            )

    if response_mime_type is not None:
        cfg_kwargs["response_mime_type"] = response_mime_type
    if response_schema is not None:
        cfg_kwargs["response_schema"] = response_schema
    if temperature is not None:
        cfg_kwargs["temperature"] = temperature
    if system_instruction is not None:
        cfg_kwargs["system_instruction"] = system_instruction
    if image_config is not None:
        cfg_kwargs["image_config"] = image_config
    if response_modalities is not None:
        cfg_kwargs["response_modalities"] = response_modalities
    if speech_config is not None:
        cfg_kwargs["speech_config"] = speech_config

    return types.GenerateContentConfig(**cfg_kwargs)


def normalize_video_model_choice(choice: str | None) -> str:
    """Maps legacy/preview video model slugs to active GA video models while preserving active slugs."""
    raw = (choice or "").strip()
    if not raw:
        return get_video_model()
    alias_kind = _LEGACY_VIDEO_ALIASES.get(raw.lower())
    if alias_kind == "video":
        return get_video_model()
    if alias_kind == "video_fallback":
        return get_video_fallback_model()
    return raw


_GCLOUD_TOKEN_CACHE: dict[str, tuple[str, float]] = {}


def _fetch_gcloud_cli_token(account: str = "") -> str:
    """Fetches a short-lived OAuth2 bearer token from local gcloud CLI with 30m in-memory cache."""
    import shutil
    import subprocess

    cache_key = account or "__active__"
    cached = _GCLOUD_TOKEN_CACHE.get(cache_key)
    now = time.monotonic()
    if cached and (now - cached[1]) < 1800.0 and cached[0]:
        return cached[0]

    gcloud_bin = shutil.which("gcloud")
    if not gcloud_bin:
        return ""
    cmd = [gcloud_bin, "auth", "print-access-token"]
    if account:
        cmd.append(f"--account={account}")
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=10, check=False)
        tok = (proc.stdout or "").strip()
        if proc.returncode == 0 and len(tok) > 20:
            _GCLOUD_TOKEN_CACHE[cache_key] = (tok, now)
            return tok
    except Exception:
        pass
    return ""


def resolve_vertex_credentials() -> tuple[Any, str]:
    """Resolves Google OAuth2 credentials and project ID, falling back to active gcloud CLI token if ADC is stale."""
    explicit_tok = (os.environ.get("AMS_GCLOUD_ACCESS_TOKEN") or "").strip()
    gcloud_acct = (os.environ.get("AMS_GCLOUD_ACCOUNT") or "").strip()
    prefer_gcloud = (os.environ.get("AMS_USE_GCLOUD_CLI_TOKEN") or "").strip().lower() in ("1", "true", "yes")
    project = get_gcp_project()

    if explicit_tok or prefer_gcloud or gcloud_acct:
        tok = explicit_tok or _fetch_gcloud_cli_token(gcloud_acct)
        if tok:
            from google.oauth2.credentials import Credentials

            return Credentials(token=tok), project

    try:
        import google.auth
        from google.auth.transport.requests import Request as GoogleAuthRequest

        creds, detected_project = google.auth.default(
            scopes=["https://www.googleapis.com/auth/cloud-platform"]
        )
        if not getattr(creds, "valid", False) or not getattr(creds, "token", None):
            creds.refresh(GoogleAuthRequest())
        return creds, (project or (detected_project or ""))
    except Exception:
        tok = _fetch_gcloud_cli_token(gcloud_acct)
        if tok:
            from google.oauth2.credentials import Credentials

            return Credentials(token=tok), project
        raise


def create_genai_client(
    location: str | None = None,
    client_cls: Any = None,
) -> genai.Client:
    """Creates a google.genai.Client honoring Vertex ADC ('global'), gcloud CLI fallback, or explicit API key."""
    factory = client_cls or genai.Client
    api_key = (
        os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY") or ""
    ).strip()
    use_vertex_raw = (os.environ.get("GOOGLE_GENAI_USE_VERTEXAI") or "").strip().lower()
    project = get_gcp_project()
    loc = (location or get_inference_location()).strip() or "global"

    if use_vertex_raw in ("1", "true", "yes") or (not api_key and project):
        kwargs: dict[str, Any] = {"vertexai": True, "location": loc}
        if project:
            kwargs["project"] = project
        if client_cls is None:
            try:
                creds, resolved_proj = resolve_vertex_credentials()
                if creds is not None:
                    kwargs["credentials"] = creds
                if not kwargs.get("project") and resolved_proj:
                    kwargs["project"] = resolved_proj
            except Exception:
                pass
        return factory(**kwargs)

    if api_key:
        return factory(api_key=api_key)

    return factory(vertexai=True, location=loc)


def _is_transient_error(exc: Exception) -> bool:
    code = getattr(exc, "code", None) or getattr(exc, "status_code", None)
    if code in (429, 503, 504):
        return True
    msg = str(exc).lower()
    return any(tok in msg for tok in _TRANSIENT_TOKENS)


def with_genai_retry(
    fn: Callable[[], T],
    attempts: int = 3,
    base_delay: float = 0.8,
) -> T:
    """Executes ``fn`` with exponential backoff on transient 429/503/504 errors."""
    max_attempts = max(1, int(attempts))
    last_exc: Exception | None = None
    for idx in range(max_attempts):
        try:
            return fn()
        except Exception as exc:
            last_exc = exc
            if idx + 1 >= max_attempts or not _is_transient_error(exc):
                raise
            if base_delay > 0:
                time.sleep(base_delay * (2**idx))
    assert last_exc is not None
    raise last_exc


def get_health_model_catalog() -> dict[str, Any]:
    """Returns active SDK versions, inference location, compute profiles, and resolved model catalog."""
    import importlib.metadata

    try:
        adk_ver = importlib.metadata.version("google-adk")
    except Exception:
        try:
            import google.adk

            adk_ver = getattr(google.adk, "__version__", "unknown")
        except Exception:
            adk_ver = "unknown"

    genai_ver = getattr(genai, "__version__", "unknown")
    return {
        "status": "ok",
        "google_genai_version": genai_ver,
        "google_adk_version": adk_ver,
        "location": get_inference_location(),
        "gcp_project": get_gcp_project() or None,
        "compute_profiles": list(COMPUTE_PROFILES),
        "models": {
            "agent": get_agent_model(),
            "strategy_critic": get_strategy_critic_model(),
            "fast": get_fast_model(),
            "fallback": get_fallback_model(),
            "hero": get_hero_model(),
            "image": get_image_model(),
            "image_fast": get_image_fast_model(),
            "image_fallbacks": list(get_image_fallback_models()),
            "image_capabilities": [
                "2k_medium_fast",
                "lossless_png_multiturn",
                "transparent_rgba_cutout",
                "binary_mask_inpaint",
                "upscale_4k",
                "svg_layering",
            ],
            "video": get_video_model(),
            "video_fallback": get_video_fallback_model(),
            "lipsync": get_lipsync_model(),
            "tts": get_tts_model(),
            "tts_fast": get_tts_fast_model(),
            "music": get_music_model(),
            "music_pro": get_music_pro_model(),
            "music_fallback": get_music_fallback_model(),
            "embedding": get_embedding_model(),
            "decision": get_decision_model(),
        },
    }
