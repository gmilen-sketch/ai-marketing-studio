# ⚡ Cloud & Web Hosting AI Marketing Studio (v2.0.0)

> **Customer-Agnostic Enterprise Autonomous Marketing Production Suite** built on an Infinite Node Workbench Canvas powered by **Gemini 3.8 Flash Multimodal Reasoning**, **Google Veo 3.1 Video Generation**, and **Google Chirp 3 HD Multilingual Speech Synthesis**.

---

## 🌟 Key Capabilities

### 1. ♾️ Infinite Visual Node Canvas (ComfyUI / Magnific AI Style)
- **Fluid Drag-and-Drop Wires**: Connect narrative hooks ➔ visual banners ➔ motion video clips ➔ voiceover audio ➔ stitched master ads.
- **Dedicated Port Color Sockets**:
  - `[🚀]` Prompt & Initial Launcher Port
  - `[🖼️]` Visual / Image Asset Port (Emerald `#10b981`)
  - `[📹]` Motion Video Stream Port (Teal `#06b6d4`)
  - `[🎙️]` Multilingual Audio Stream Port (Violet `#a855f7`)
- **Interactive Workbench Tools**: Smooth camera panning, zooming, Full-Frame Cinema Focus Mode, Categorized Action Hub, 2-Tier On-Card Action Strips, Version Forking, 1-click **Fit View** (`♾️`), **Reset Canvas** (`100%`), and **Radar Minimap** (`🗺️`).

### 2. 🎯 6-Stage Full-Funnel Marketing Lifecycle & BigQuery RAG
- **Stage 1 — Market & Strategic Positioning**: April Dunford Positioning Engine (`pullBigQueryForDunford`, `regenerateDunfordAI`) and TOWS Strategic Matrix (`regenerateTowsAI`) grounded in live BigQuery cohort telemetry (`customer_cohorts_ltv`, `competitor_benchmarks`).
- **Stage 2 — Executive Briefing & Ideation**: Strategic Brief synthesis with BigQuery Top Hooks (`pullBigQueryTopHooksForBrief`) and 1-click Markdown export.
- **Stage 3 — Creative Production & Hyperpersonalization**: Synthesizes high-CTR narrative angles (`gemini-3.8-flash`), 50+ Multivariate Matrix variations, and Multi-Generational Personas (Gen Z Vibe Coder, TikTok Creator Bento, Neo-Brutalism, SaaS Growth).
- **Stage 4 — Campaign Execution & Media Buying**: RACE Flighting BigQuery Optimizer (`optimizeRaceFlightingBigQuery`) and automated Lifecycle Email Sequence Generator (`regenerateSingleEmailAI`).
- **Stage 5 — MarTech & AdOps Activation**: Server-Side Google Tag Manager (`sGTM`) Container JSON export and Dynamic Creative Optimization (`DCO`) CSV feed export.
- **Stage 6 — Attribution & Post-Mortem Analytics**: Incremental ROAS / LTV attribution modeling and automated Campaign Post-Mortem Markdown export.

### 3. 🖼️ Fluid Glassmorphic Image Asset Synthesis & Precision Typography
- Generates high-resolution brand posters with dark-mode glassmorphism, precision text-bounding-box adherence, dynamic pill scaling, ABCD validation score pills (`9.6/10`), and 4-way palette switching (`#96CB4C` Green, `#00A88F` Navy, Emerald, White).

### 4. 🎙️ Multilingual Multi-Stream Audio Narration (Google Chirp 3 HD)
- Spawns parallel audio streams across 8 languages (🇺🇸 English, 🇪🇸 Spanish, 🇩🇪 German, 🇫🇷 French, 🇮🇹 Italian, 🇧🇷 Portuguese, 🇧🇬 Bulgarian, 🇯🇵 Japanese).
- 1-click presets: `[⚡ Top 3 (US/ES/DE)]`, `[🌍 EU Pack]`, `[Toggle All]`.
- In-card real-time language switcher with live translation and re-synthesis.

### 5. 🎬 Connected Multi-Stream Video Combiner & Stitcher
- Gathers connected video clips and voiceover tracks, normalizes frame rates/dimensions, and stitches them with **Gemini Omni Visual Cohesion** (`98.8%`).
- Direct aspect ratio transformation (`16:9`, `9:16`, `1:1`, `4:5`).

### 6. 🔐 Enterprise RBAC & Admin Access Control
- Role-Based Access Control (`app/auth.py`, `users_access_db.json`) with Super Admin approval workflows, role assignment, and domain whitelisting.

---

## 🏗️ Architecture & Project Structure

```
ai-marketing-studio/
├── app/
│   ├── agent.py               # ADK agent reasoning loop & tool declarations
│   ├── auth.py                # RBAC authentication, user approval & domain allowlist API
│   ├── briefing_engine.py     # Executive Brief & BigQuery top-hook synthesis engine
│   ├── strategy_engine.py     # April Dunford positioning & TOWS strategic matrix engine
│   ├── execution_engine.py    # RACE flighting optimizer & lifecycle email generator
│   ├── martech_engine.py      # sGTM container JSON & DCO feed CSV generator
│   ├── measurement_engine.py  # Full-funnel attribution & post-mortem analytics engine
│   ├── fast_api_app.py        # Production FastAPI server & SSE streaming routes
│   ├── studio_api.py          # REST endpoints for scripts, images, audio, RAG & lifecycle
│   ├── image_studio.py        # Branded image synthesis & precision bounding-box typography
│   ├── video_renderer.py      # Video clip compositor & frame animation engine
│   ├── script_engine.py       # Narrative generation & CTR estimation
│   ├── compositor.py          # Video concat & audio muxing pipeline
│   └── app_utils/             # A2A protocol and reasoning engine adapters
├── index.html                 # 9,471-line glassmorphic Web App UI & 6-stage canvas frontend
├── tests/
│   ├── unit/                  # Unit tests for auth, BigQuery RAG, strategy/lifecycle engines
│   └── integration/           # Server and ADK streaming integration tests
├── run_10_journeys.py                 # Standalone 10-journey automated browser runner
├── run_all_lifecycle_user_journeys.py # 14-journey full-funnel lifecycle E2E browser runner
├── test_6_stages_lifecycle_e2e.py     # 6-stage marketing lifecycle Playwright verification
├── Dockerfile                 # Cloud Run deployment container
├── pyproject.toml             # Python 3.11+ dependencies & metadata
└── README.md                  # Comprehensive documentation
```

---

## 🚀 Quick Start

### 1. Prerequisites
- Python 3.11+
- `uv` package manager (`pip install uv`)
- Google Cloud SDK (`gcloud`)

### 2. Local Development
```bash
# Install dependencies
uv sync

# Run local development server
uv run uvicorn server:app --host 0.0.0.0 --port 8080 --reload
```
Open **`http://localhost:8080/`** in your browser.

---

## 🧪 Testing

Run the unit and integration test suite:
```bash
uv run pytest tests/unit tests/integration -v
```

Run the **E2E User Journey Suites**:
```bash
uv run python run_10_journeys.py
uv run python test_6_stages_lifecycle_e2e.py
uv run python run_all_lifecycle_user_journeys.py
```

---

## 🌐 Production Deployment (Cloud Run)

```bash
# Automated Turnkey Deployment
./deploy_to_project.sh <YOUR-GCP-PROJECT-ID> us-east1

# Direct gcloud deploy
gcloud config set project <YOUR-GCP-PROJECT-ID>
gcloud run deploy ai-marketing-studio \
  --source . \
  --region us-east1 \
  --allow-unauthenticated
```
