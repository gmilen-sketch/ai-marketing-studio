# AI Marketing Studio (`v2.1.0`)

[![Release](https://img.shields.io/badge/Release-v2.1.0-brightgreen.svg)](VERSION)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776ab.svg)](pyproject.toml)
[![License: Apache 2.0](https://img.shields.io/badge/License-Apache%202.0-blue.svg)](LICENSE)

A **customer-agnostic enterprise autonomous marketing production suite** (shipped with the synthetic `CloudHost` reference brand kit) built on an interactive Infinite Node Workbench Canvas powered by **Google ADK**, **FastAPI**, **Vertex AI Gemini 4 / 3.8 / 3.5-Lite**, **Nano Banana 3**, **Gemini Omni 1.2 Flash**, **Veo 3.1**, **Lyria 3**, and **BigQuery RAG**.

---

## 🏗️ System Architecture

```mermaid
flowchart LR
    UI["Infinite Node Workbench UI\n(index.html + static/js/)"] -->|"REST + SSE"| API["FastAPI Server\n(app/fast_api_app.py / server.py)"]
    API --> Auth["RBAC & IAP Guard\n(app/auth.py)"]
    API --> Router["Dynamic Model Router\n(app/model_router.py)"]
    API --> Lifecycle["6-Stage Lifecycle Engines\nstrategy · briefing · execution\nmartech · measurement"]
    API --> Media["Multimodal Media & QA Engines\nimage_studio · video_renderer\nskia_canvas · lipsync · presenter\nvlm_visual_judge · guideline_analysis"]
    API --> DAG["Orchestration & Telemetry\ndag_runner · run_store · telemetry_broker"]
    Router --> Vertex["Vertex AI / Gemini API\nGemini 4 · 3.8 · Nano Banana 3\nOmni 1.2 · Veo 3.1 · Lyria 3"]
    Lifecycle --> BQ[("BigQuery Cohorts &\nTelemetry RAG")]
```

---

## 🌟 Core Capabilities

1. **Infinite Visual Node Workbench (`index.html`, `static/js/`)**: Drag-and-drop workflow canvas linking narrative prompts, generated visual banners, motion video clips, lip-synced presenter beats, multilingual voiceovers, and stitched master ads with version forking and live telemetry streams.
2. **6-Stage Full-Funnel Marketing Lifecycle & BigQuery RAG**:
   - **Stage 1 — Market & Positioning (`app/strategy_engine.py`)**: April Dunford positioning and TOWS matrices grounded in BigQuery cohort telemetry.
   - **Stage 2 — Executive Briefing (`app/briefing_engine.py`)**: Top-hook synthesis and Markdown executive briefs.
   - **Stage 3 — Creative Production (`app/image_studio.py`, `app/video_renderer.py`, `app/skia_canvas_video_engine.py`, `app/genai_media_engines.py`)**: Brand-locked dark-emerald glassmorphic posters, 1080p Canvas2D motion graphics, Omni 1.2 Flash / Veo 3.1 clips, and Gemini 3.8 Flash TTS + Lyria 3 broadcast audio mixes.
   - **Stage 4 — Campaign Execution (`app/execution_engine.py`)**: RACE flighting optimization and automated lifecycle email sequencing.
   - **Stage 5 — MarTech & AdOps (`app/martech_engine.py`)**: Server-Side GTM (`sGTM`) container JSON and Dynamic Creative Optimization (`DCO`) CSV feed exports.
   - **Stage 6 — Attribution & Post-Mortem (`app/measurement_engine.py`)**: Incremental ROAS / LTV modeling and post-mortem reporting.
3. **Closed-Loop Brand Governance & Spokesperson Pipeline**:
   - **3-Tier Visual QA (`app/guideline_analysis.py`, `app/vlm_visual_judge.py`, `app/decision_benchmark_gate.py`)**: General intent, DSG/GQM prompt fidelity, and Brand Adherence Score (BAS) auto-retry loop.
   - **Spokesperson & Lip-Sync Pipeline (`app/presenter_avatar_engine.py`, `app/lipsync_engine.py`, `app/routers/presenter_studio.py`)**: Consent-gated presenter enrollment, `ReplicatedVoiceConfig` voice cloning / `gemini-3.8-flash-tts` fallback, and frame-accurate `gemini-omni-1.2-flash` lip-sync.
   - **Semantic Asset Vault (`app/brand_reusable_assets.py`, `app/vault_embedding_index.py`)**: `gemini-embedding-2` search over reusable brand props and keyframes.

---

## 🤖 Active Model Tiers (`app/model_router.py`)

All model slugs are resolved dynamically from `os.environ` at call time (zero import-time lock-in):

| Workload Tier | Env Var Override | Default GA Model |
| :--- | :--- | :--- |
| Primary Agent & Copy | `AMS_AGENT_MODEL` / `GEMINI_MODEL` | `gemini-4-hydrogen` |
| Strategy & Visual Critic | `AMS_STRATEGY_CRITIC_MODEL` | `gemini-4-neon` |
| Ultra-Fast Classifier | `AMS_FAST_MODEL` | `gemini-3.5-flash-lite` |
| GA Fallback | `AMS_FALLBACK_MODEL` | `gemini-3.8-flash` |
| Hero Campaign Reasoning | `AMS_HERO_MODEL` | `gemini-4-carbon` |
| Primary Image Generation | `AMS_IMAGE_MODEL` | `gemini-nano-banana-3` |
| Primary Video & Lip-Sync | `AMS_VIDEO_MODEL` / `AMS_LIPSYNC_MODEL` | `gemini-omni-1.2-flash` |
| Fallback Video Generation | `AMS_VIDEO_FALLBACK_MODEL` | `veo-3.1-fast-generate-001` |
| Speech Synthesis (TTS) | `AMS_TTS_MODEL` / `AMS_TTS_FAST_MODEL` | `gemini-3.8-flash-tts` / `gemini-3.8-flash-lite-tts` |
| Instrumental Music Bed | `AMS_MUSIC_MODEL` / `AMS_MUSIC_PRO_MODEL` | `lyria-3-clip-preview` / `lyria-3-pro-preview` |
| Asset Vault Embeddings | `AMS_EMBEDDING_MODEL` | `gemini-embedding-2` |

---

## ⚙️ Key Environment Variables

Start by copying `.env.example` to `.env`:

```bash
cp .env.example .env
```

| Variable | Default | Purpose |
| :--- | :--- | :--- |
| `GOOGLE_GENAI_USE_VERTEXAI` | `true` | Route `google-genai` SDK calls through Vertex AI ADC |
| `GOOGLE_CLOUD_PROJECT` | *(required)* | Target GCP project with Vertex AI & BigQuery enabled |
| `GOOGLE_CLOUD_LOCATION` | `global` | Vertex AI inference location (`global`, `us-east1`, etc.) |
| `AMS_BQ_PROJECT` | *(optional)* | Override GCP project ID for BigQuery cohort telemetry RAG |
| `GEMINI_API_KEY` | *(optional)* | Direct Gemini API key when `GOOGLE_GENAI_USE_VERTEXAI=false` |
| `AMS_STRICT_AUTH` | `false` | Set `true` in production to enforce authenticated RBAC on all API routes |
| `AMS_TRUST_IAP_HEADERS` | `false` | Set `true` only behind Google Cloud IAP (pair with `AMS_IAP_AUDIENCE`) |
| `AMS_SESSION_SECRET` | *(generated)* | Stable HMAC secret for signing session cookies across Cloud Run instances |
| `ALLOWED_AUTH_DOMAINS` | *(optional)* | Comma-separated allowlist of corporate email domains for self-registration |
| `ALLOW_ORIGINS` | `*` | Restrict CORS origins in production deployments |
| `AMS_FAST_PIL_RENDER` | `0` | Set `1` in CI/E2E to accelerate deterministic Pillow video rendering |
| `PORT` | `8080` | HTTP server port (honored by `Dockerfile` and `uvicorn`) |

---

## 📁 Repository Layout

```text
ai-marketing-studio/
├── app/
│   ├── fast_api_app.py              # Production ASGI entrypoint (used by Dockerfile)
│   ├── studio_api.py                # Core REST endpoints (scripts, images, video, audio, RAG)
│   ├── routers/
│   │   ├── presenter_studio.py      # Guided spokesperson enrollment & media streaming routes
│   │   └── telemetry_and_runs.py    # Live run persistence & SSE telemetry routes
│   ├── model_router.py              # Dynamic env-driven Gemini/Veo/Lyria/Nano Banana router
│   ├── agent.py                     # ADK root agent & tool declarations
│   ├── antigravity_sdk_engine.py    # Antigravity SDK integration engine
│   ├── auth.py                      # RBAC auth, domain allowlisting, IAP JWT verification
│   ├── briefing_engine.py           # Stage 2: Executive briefs & top-hook synthesis
│   ├── strategy_engine.py           # Stage 1: April Dunford positioning & TOWS matrix
│   ├── execution_engine.py          # Stage 4: RACE flighting & lifecycle emails
│   ├── martech_engine.py            # Stage 5: sGTM JSON & DCO CSV exports
│   ├── measurement_engine.py        # Stage 6: ROAS / LTV attribution & post-mortems
│   ├── dag_runner.py                # Directed acyclic graph creative execution runner
│   ├── image_studio.py              # Brand-locked image generation & typography layout
│   ├── video_renderer.py            # Deterministic FFmpeg/Pillow beat compositor
│   ├── skia_canvas_video_engine.py  # 1080p HTML Canvas2D motion video renderer
│   ├── guided_video_renderer.py     # Guided studio multi-beat video assembly
│   ├── genai_media_engines.py       # Vertex AI image, TTS, and Lyria audio synthesis adapters
│   ├── lipsync_engine.py            # Frame-accurate Omni 1.2 frozen-audio lip-sync pipeline
│   ├── presenter_avatar_engine.py   # Spokesperson calibration, voice cloning & mastering
│   ├── guideline_analysis.py        # 3-tier rubric (General + DSG/GQM + BAS) & auto-optimizer
│   ├── vlm_visual_judge.py          # Multimodal VLM visual critic & retry hints
│   ├── decision_benchmark_gate.py   # Automated creative quality benchmark gate
│   ├── brand_reusable_assets.py     # Reusable brand asset catalog & manifest builder
│   ├── vault_embedding_index.py     # Semantic asset retrieval index (gemini-embedding-2)
│   ├── run_store.py                 # Persistent run state manager
│   ├── telemetry_broker.py          # Real-time SSE event broker
│   └── app_utils/                   # A2A protocol & reasoning engine adapters
├── server.py                        # Local dev convenience ASGI wrapper (`server:app`)
├── index.html                       # Glassmorphic Web Workbench SPA (12,816 lines)
├── static/                          # Modular JS/CSS front-end workbench & presenter wizard
├── assets/ & media/                 # Synthetic CloudHost brand kit & reference test fixtures
├── deployment/terraform/            # Single-project Terraform Cloud Run & BigQuery stack
├── scripts/e2e/                     # Standalone Playwright & API user-journey runners
├── tests/
│   ├── unit/                        # 15 hermetic unit test suites (115 tests)
│   ├── integration/                 # FastAPI, ADK, and asset upload integration tests
│   ├── e2e/                         # Playwright E2E test suites
│   └── eval/                        # Prompt/response quality evaluation datasets
├── users_access_db.json             # Sample local RBAC fixture (use secret/DB store in prod)
├── Dockerfile                       # Cloud Run container (`app.fast_api_app:app`)
└── deploy_to_project.sh             # Turnkey Cloud Run deployment & smoke-test script
```

---

## 🚀 Quick Start

### Prerequisites

- **Python 3.11+** and [`uv`](https://docs.astral.sh/uv/) (`pip install uv`)
- **`ffmpeg`** installed locally for media compositing and audio/video unit tests
- **Google Cloud SDK (`gcloud`)** authenticated with Application Default Credentials (`gcloud auth application-default login`)

### Local Development

> **Entrypoints**: `server:app` (`server.py`) is the thin local development entrypoint (`--reload` friendly), while `app.fast_api_app:app` (`app/fast_api_app.py`) is the production ASGI entrypoint executed inside `Dockerfile` on Cloud Run.

```bash
cp .env.example .env
uv sync --all-groups

# Start local development server (http://127.0.0.1:8080)
uv run uvicorn server:app --host 0.0.0.0 --port 8080 --reload
```

---

## 🔐 Security & Production RBAC Notes

- `users_access_db.json` contains **synthetic sample accounts only** for local development and tests — never commit real customer or employee identities.
- For production deployments on Cloud Run:
  1. Remove `--allow-unauthenticated` and front the service with **Google Cloud Identity-Aware Proxy (IAP)** or IAM invoker bindings.
  2. Set `AMS_STRICT_AUTH=true`, `AMS_TRUST_IAP_HEADERS=true`, `AMS_IAP_AUDIENCE`, `ALLOWED_AUTH_DOMAINS`, and a secret-backed `AMS_SESSION_SECRET`.
  3. Restrict `ALLOW_ORIGINS` to your production frontend origin.

---

## 🧪 Testing & Verification

### Hermetic Unit Test Suite (`115` Tests Across `15` Suites)

```bash
uv run pytest tests/unit -v
```

### Integration & Playwright E2E Runners

```bash
# Integration tests
uv run pytest tests/integration -v

# Browser E2E suites (against a running local server on :8080)
STUDIO_APP_URL="http://127.0.0.1:8080" uv run python scripts/e2e/test_6_stages_lifecycle_e2e.py
STUDIO_APP_URL="http://127.0.0.1:8080" uv run python scripts/e2e/run_all_lifecycle_user_journeys.py
```

---

## 🌐 Production Deployment (Cloud Run)

```bash
# Automated turnkey deployment (enables APIs, builds container, runs smoke test)
./deploy_to_project.sh <YOUR-GCP-PROJECT-ID> us-east1

# Or deploy directly via gcloud (pair with IAP / IAM authentication for production)
gcloud run deploy ai-marketing-studio \
  --source . \
  --project "<YOUR-GCP-PROJECT-ID>" \
  --region us-east1 \
  --set-env-vars "GOOGLE_CLOUD_PROJECT=<YOUR-GCP-PROJECT-ID>,GOOGLE_CLOUD_LOCATION=global,AMS_STRICT_AUTH=true" \
  --memory 2Gi \
  --cpu 2
```

---

## 📄 Contributing & License

Contributions are welcome; see [CONTRIBUTING.md](CONTRIBUTING.md). Licensed under the Apache License, Version 2.0 — see [LICENSE](LICENSE).
