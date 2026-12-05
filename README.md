<div align="center">

# ReviewX AI

**Adversarial Multi-Agent Research Quality Assurance & Critical Thinking Platform (v1.0)**

[![Hackathon](https://img.shields.io/badge/Built%20for-JustBuildLah%20with%20Gemini%204%20for%20Everyone!-6366F1?style=for-the-badge&logo=google-gemini&logoColor=white)](#justbuildlah-with-gemini-4-for-everyone)
[![Built with Gemini 4 Neon](https://img.shields.io/badge/Built%20with-Gemini%204%20Neon-8B5CF6?style=for-the-badge&logo=google-gemini&logoColor=white)](#justbuildlah-with-gemini-4-for-everyone)
[![Gemini](https://img.shields.io/badge/Powered%20by-Google%20GenAI%20SDK-06B6D4?style=for-the-badge&logo=googlecloud&logoColor=white)](#architecture-overview)
[![Cloud Run](https://img.shields.io/badge/Deploy-Google%20Cloud%20Run-10B981?style=for-the-badge&logo=googlecloud&logoColor=white)](#google-cloud-run-deployment)

> **Built for the _JustBuildLah with Gemini 4 for Everyone!_ Hackathon · Built with Gemini 4 Neon**  
> An interactive multi-agent critical review workbench powered by Google Gemini, Google Search Grounding, Gemini Audio TTS/Transcription, Server-Sent Events (SSE), an **Interactive Agent Studio**, and a **React Flow** node graph.

<br />

![ReviewX AI — Adversarial Multi-Agent Research Quality Assurance Illustration](docs/assets/reviewx-hero.png)

</div>

---

ReviewX AI evaluates research proposals and technical manuscripts using a concurrent four-specialist review panel, an automated multi-round adversarial debate engine, a consensus Review Chair, quantitative before-and-after revision delta tracking, and publication-ready proposal export (`.docx`, `.pdf`, `.md`)—streamed live over Server-Sent Events (SSE) into an **Interactive Agent Studio** (default expressive agent personas) with a one-click **`Node Graph`** (React Flow) topology switcher.

---

## Interactive Architecture & Animated Multi-Agent Collaboration Workflow

Observe all six ReviewX AI expressive agent personas—**Orbi** (Orchestrator), **Dr. Sci** (Scientific Reviewer), **Scout Evi** (Evidence Reviewer · Search Grounded), **Red Risk** (Risk & Red-Team Reviewer), **Spark Inn** (Innovation Reviewer), and **Chair Aura** (Review Chair)—collaborating in real time around the Holographic Research Desk, surfacing live critique bubbles, debating across 3 adversarial rounds (`R1 CHALLENGE` → `R2 COUNTER` → `R3 VERIFY`), and computing a verified before-and-after readiness score jump.

### 1. Interactive Agent Studio Animation (GIF — Universal GitHub & Markdown Preview)
*Step-by-step looping roundtable animation showcasing the **Aviation Zero-Contrail 4D Trajectory AI** evaluation (`v1 → v2` readiness lift + live Gemini Audio waveform):*

![ReviewX AI Interactive Agent Studio Workflow (GIF)](docs/assets/reviewx-agent-studio-workflow.gif)

### 2. Vector Animated Agent Studio Scene (SVG)
*Self-contained animated vector scene featuring all six expressive agent personas, live status speech bubbles, flying `CHALLENGE!` / `COUNTER!` / `VERIFY!` debate packets, score delta bar, and animated Gemini Audio equalizer:*

![ReviewX AI Interactive Agent Studio Workflow (SVG)](docs/assets/reviewx-agent-studio-workflow.svg)

### 3. Standalone Interactive Visual Explorer (`docs/interactive-reviewx.html`)
Open the zero-dependency interactive illustration directly in any browser to switch live between **Embodied World Models** and **Aviation Zero-Contrail AI**, click every agent node to inspect sample critiques/citations/suggested edits, trigger **Play Live Debate Simulation**, simulate a revision jump, and preview the live Gemini Audio waveform:

- **Open Interactive Visual**: [`docs/interactive-reviewx.html`](docs/interactive-reviewx.html)

<details>
<summary>How to launch the interactive visual locally in one command</summary>

```bash
# macOS
open docs/interactive-reviewx.html

# Linux
xdg-open docs/interactive-reviewx.html

# Or serve locally via Python
python3 -m http.server 8088 --directory docs
# Then visit http://localhost:8088/interactive-reviewx.html
```

</details>

### 4. Interactive Multi-Agent Debate Flow (GitHub-Native Mermaid)

```mermaid
flowchart TD
    DOC["Research Proposal Input\n(.pdf · .docx · .md · .txt · Inline Editor)"]
    ORCH["Orbi · orchestrator\nStructured Extraction: claims[] · methodology{} · assumptions[]"]

    subgraph PANEL["Parallel Specialist Review Panel (asyncio.gather)"]
        direction LR
        SCI["Dr. Sci · agent_sci\nScientific Reviewer\n(Leakage · Rigor · Baselines)"]
        EVI["Scout Evi · agent_evi\nEvidence Reviewer\n(Google Search Grounding)"]
        RISK["Red Risk · agent_risk\nRisk & Red-Team\n(Safety · Bias · Failure Modes)"]
        INN["Spark Inn · agent_inn\nInnovation Reviewer\n(Novelty · Differentiation)"]
    end

    subgraph DEBATE["Adversarial Debate Engine (Triggered on Cross-Agent Claim Conflicts)"]
        direction LR
        R1["Round 1: CHALLENGE\nHigh-Severity Critique"]
        R2["Round 2: COUNTER\nDefense & Qualification"]
        R3["Round 3: VERIFY\nSearch-Grounded Adjudication"]
        R1 --> R2 --> R3
    end

    CHAIR["Chair Aura · agent_chair\nReadiness Score (0–100) · Consensus · P0/P1/P2 Suggested Edits"]
    DELTA["Before-and-After Delta Engine\nVersion Lineage (v1 → v2) · Score & Dimension Deltas"]
    EXPORT["Final Proposal Export\n(.docx · .pdf · .md + Optional Review Chair Approval Appendix)"]
    AUDIO["Optional Gemini Audio Mode\nGemini TTS Briefing (WAV / Browser Fallback) · Voice Dictation"]

    DOC --> ORCH
    ORCH --> SCI & EVI & RISK & INN
    SCI & EVI & RISK & INN --> DEBATE
    DEBATE --> CHAIR
    CHAIR -->|"Apply Suggested Edits & Re-evaluate"| DELTA
    DELTA -.->|"parent_session_id"| ORCH
    CHAIR --> EXPORT
    CHAIR -.->|"Opt-in Toggle"| AUDIO
```

---

## Built-in Frontier Research Proposal Samples

ReviewX AI ships with three domain-realistic research proposals (`GET /api/samples`), each paired with a flawed `v1` draft and an improved `v2` revision (`revised_content`) for immediate one-click evaluation and before-and-after delta testing:

| Sample ID | Domain | Research Proposal Title | Key Critique & Revision Lift |
| :--- | :--- | :--- | :--- |
| `embodied-world-models` | **Embodied AI & World Models** | *Zero-Shot Sim-to-Real Humanoid Dexterous Manipulation via Latent Video World Models* | Flags narrow sim randomization, small hardware trial count, and safety-envelope gaps; revision lifts readiness score across scientific & risk dimensions. |
| `aviation-trajectory-ai` | **Aviation & Aerospace AI** | *Physics-Informed Neural Trajectory Optimization for Zero-Contrail Commercial Aviation & Turbulence Avoidance* | Exposes `N=38` single-corridor summer flights, future-interpolated `ERA5 t+6h` humidity leakage, missing CoCiP/Teoh baselines, and deferred ICAO Doc 4444 / DO-178C / EASA Level 2A safety envelopes; revision enforces causal 51-member ECMWF ENS forecasts & multi-season validation. |
| `solid-state-battery` | **Materials Science & Energy** | *High-Conductivity Solid-State Battery Electrolyte Discovery via Graph Neural Networks* | Identifies DFT-to-synthesis transfer gaps, unvalidated cycle-life degradation, and baseline coverage; revision adds experimental synthesis controls & thermodynamic stability bounds. |

---

## Core Capabilities

- **Dual Interactive Visualization Modes (`Agent Studio` & `Node Graph`)**:
  - **`Agent Studio` (Default)**: Interactive roundtable where all six expressive agent personas (**Orbi**, **Dr. Sci**, **Scout Evi**, **Red Risk**, **Spark Inn**, **Chair Aura**) animate live around a Holographic Research Desk with status speech bubbles, gavel animations, and directional debate packets.
  - **`Node Graph` (React Flow)**: One-click toggle to a structured `@xyflow/react` + `framer-motion` DAG showing live node states (`idle`, `active`, `conflict`, `debating`, `complete`, `speaking`) and directional cross-agent debate edges.
- **Multi-Format Document Ingestion & Extraction**: Accepts `.pdf`, `.docx` (paragraphs and tables), `.md`, `.txt`, and inline text via `POST /api/proposals/upload`, automatically deriving a clean proposal `title` and extracting structured `claims[]`, `methodology{}`, and `assumptions[]`.
- **Parallel Specialist Review Panel**: Runs four specialized agents concurrently (`asyncio.gather`):
  - **Scientific Reviewer (`agent_sci`)**: Experimental design, data leakage, statistical validity, baselines.
  - **Evidence Reviewer (`agent_evi`)**: Empirical verification with **Google Search Grounding** and structured external citations.
  - **Risk & Red-Team Reviewer (`agent_risk`)**: Failure modes, safety, bias, ethical and deployment risks.
  - **Innovation Reviewer (`agent_inn`)**: Novelty, differentiation, and technical ambition.
- **Adversarial Debate Engine**: Detects cross-agent claim conflicts automatically and executes up to 3 asynchronous turn-taking rounds (`Challenge` -> `Counter/Defense` -> `Empirical Verification`), followed by **Review Chair (`agent_chair`)** readiness scoring (`0–100`) and prioritized revisions (`P0`/`P1`/`P2`) with one-click `suggested_edit` insertion.
- **Before-and-After Delta Re-evaluation**: Tracks version lineage (`parent_session_id`) and computes readiness score deltas, per-dimension deltas, and resolved vs. remaining issues across revisions.
- **Final Proposal Export (`.docx`, `.pdf`, `.md`)**: Download approved and revised final proposals directly from the **Chair Verdict** tab or the **Proposal Studio** toolbar via `POST /api/proposals/export` (or `GET /api/reviews/{session_id}/export`), with an optional **Review Chair Approval & Readiness Appendix** (readiness score, dimension breakdown, score delta, and consensus summary).
- **Optional Gemini Audio Mode**: Opt-in toggle for Gemini TTS audio briefings (`gemini-2.5-flash-preview-tts`, WAV playback) with graceful browser `SpeechSynthesis` multi-speaker fallback, plus voice dictation/transcription (`POST /api/audio/transcribe`).
- **Zero-Key Simulation Mode**: Runs out of the box without a `GEMINI_API_KEY` using a deterministic, content-aware analysis engine so revisions measurably improve scores locally and in CI.

---

## Architecture Overview

```mermaid
flowchart LR
    UI["React 18 + Vite + Framer Motion + @xyflow/react\n(Proposal Studio · Agent Studio / Node Graph Switcher · Inspector · Export · Optional Audio)"]
    API["FastAPI Backend (Python 3.12)\nREST + Unbuffered SSE (/api/*)"]
    ORCH["Multi-Agent Orchestrator\n4x Parallel Agents · 3-Round Debate · Review Chair · Delta Engine · Exporter"]
    AI["google-genai SDK\nGemini 2.5 Flash (+ Search Grounding) · Gemini TTS\nor Deterministic Simulation Fallback"]

    UI <-->|"REST + SSE (text/event-stream)"| API
    API --> ORCH
    ORCH --> AI
```

| Layer | Technologies |
| :--- | :--- |
| **Backend** | Python 3.12, FastAPI, Uvicorn, Pydantic v2, `google-genai`, `pypdf`, `python-docx`, `fpdf2` |
| **Frontend** | React 18, TypeScript, Vite, Tailwind CSS, `framer-motion`, `@xyflow/react` (v12), `lucide-react` |
| **Local Runtime** | Docker Compose (`backend` on `:8000`, Nginx `frontend` on `:3000` with unbuffered SSE proxy) + `Makefile` |
| **Production** | Unified single-container Google Cloud Run image (`Dockerfile.cloudrun`), Cloud Build (`cloudbuild.yaml`), Secret Manager |

---

## Specification Suite

Detailed technical specifications live in [`spec/`](spec/):

1. **[`spec/01-srs.md`](spec/01-srs.md)** — Formal System Requirements Specification (FR-1 through FR-5, NFR-1 through NFR-6, acceptance criteria matrix).
2. **[`spec/02-architecture.md`](spec/02-architecture.md)** — System Architecture, Mermaid State/Sequence Diagrams, complete REST API contract (including upload title derivation and `.docx`/`.pdf`/`.md` export endpoints), canonical JSON schemas, and SSE event catalog.
3. **[`spec/03-ui-interaction-spec.md`](spec/03-ui-interaction-spec.md)** — Interactive Agent Graph (`@xyflow/react` + `framer-motion`) topology, visual states, inspector tabs, inline revision workflow, and Gemini Audio UX.
4. **[`spec/04-deployment-cloudrun.md`](spec/04-deployment-cloudrun.md)** — Local Docker Compose & `Makefile` operations, Nginx SSE proxy tuning, unified `Dockerfile.cloudrun`, Secret Manager, and Google Cloud Run production deployment.

---

## Quickstart (Local Docker)

### Prerequisites
- Docker Desktop / Docker Engine with Docker Compose v2
- `make` (pre-installed on macOS/Linux)
- Optional: A `GEMINI_API_KEY` from Google AI Studio (not required to run in Simulation Mode)

### 1. Configure Environment (Optional)
```bash
cp .env.example .env
# Edit .env and set GEMINI_API_KEY=<your-key> for Live Mode.
# Leave GEMINI_API_KEY blank to run in deterministic Simulation Mode.
```

### 2. Start the Full Stack
```bash
make start
```
Once healthy, open:
- **Frontend Workbench**: `http://localhost:3000`
- **Backend Health Endpoint**: `http://localhost:8000/api/health`

### 3. Common Operations
```bash
make status   # Check running containers and health state
make logs     # Follow live backend and frontend logs
make test     # Run backend pytest suite and frontend TypeScript/Vite build check
make down     # Stop and remove containers and networks cleanly
make clean    # Stop containers and remove volumes/orphans
make help     # Print all available Makefile targets
```

### Local Non-Docker Development (Optional)
- **Backend**:
  ```bash
  cd backend
  python3 -m venv .venv && source .venv/bin/activate
  pip install -r requirements.txt
  uvicorn app.main:app --reload --port 8000
  ```
- **Frontend**:
  ```bash
  cd frontend
  npm install
  npm run dev
  ```
  The Vite dev server proxies `/api/*` to `http://localhost:8000`.

---

## Environment Variables & Model Configuration (`.env.example`)

| Variable | Default | Description |
| :--- | :--- | :--- |
| `GEMINI_API_KEY` | *(empty)* | Google Gemini API key. When empty, ReviewX AI automatically starts in deterministic Simulation Mode. |
| `GEMINI_MODEL` | `gemini-2.5-flash` | Primary Gemini model for extraction, specialist review, Search Grounding, debate, Chair synthesis, and audio transcription. Recommended options: `gemini-3.8-flash`, `gemini-4-neon`, or `gemini-4-carbon` (falls back to `gemini-2.5-flash` if unset in container config). |
| `GEMINI_TTS_MODEL` | `gemini-2.5-flash-preview-tts` | Gemini Text-to-Speech model used for Chair and Debate audio briefings in Live Mode. Supports `gemini-3.8-flash-preview-tts` (and `gemini-4-live` for real-time bidirectional multimodal live audio). |
| `REVIEWX_MOCK_MODE` | `auto` | Execution mode override: `auto` (live if key present, else simulation), `true` (force simulation), `false` (live). |
| `REVIEWX_SIM_DELAY_MS` | `350` | Inter-step delay (ms) in Simulation Mode to make real-time graph animations observable (`0` in unit tests). |
| `PORT` | `8000` (`8080` on Cloud Run) | HTTP listen port for FastAPI/Uvicorn. |
| `STATIC_DIR` | *(unset locally; `/app/static` on Cloud Run)* | Optional directory containing built Vite static assets served directly by FastAPI. |
| `GOOGLE_CLOUD_PROJECT` | *(user-defined)* | Target GCP project ID for Cloud Run deployments. |
| `GOOGLE_CLOUD_REGION` | `us-central1` | Target GCP region for Artifact Registry and Cloud Run. |
| `CLOUD_RUN_SERVICE` | `reviewx-ai` | Cloud Run service name. |
| `ARTIFACT_REGISTRY_REPO` | `reviewx-ai` | Artifact Registry Docker repository name. |
| `GEMINI_API_KEY_SECRET` | *(empty)* | Optional Secret Manager reference (`<secret-name>:<version>`, e.g., `gemini-api-key:latest`) mounted into Cloud Run as `GEMINI_API_KEY`. |

### Supported & Recommended Gemini Models

Set `GEMINI_MODEL` and `GEMINI_TTS_MODEL` in `.env` to match your latency and reasoning depth profile (container config defaults to `gemini-2.5-flash` / `gemini-2.5-flash-preview-tts` when unset):

| Environment Variable | Model Identifier | Recommended Role |
| :--- | :--- | :--- |
| `GEMINI_MODEL` | `gemini-3.8-flash` | Fast, low-latency parallel specialist evaluation and structured claim extraction. |
| `GEMINI_MODEL` | `gemini-4-neon` | Deep analytical reasoning and multi-round adversarial debate across specialist reviewers. |
| `GEMINI_MODEL` | `gemini-4-carbon` | Flagship frontier reasoning for high-rigor synthesis and Review Chair consensus verdicts. |
| `GEMINI_TTS_MODEL` | `gemini-3.8-flash-preview-tts` | Gemini 3.8-series Text-to-Speech synthesis for Chair briefings and multi-speaker debate highlights. |
| Audio / Live Voice | `gemini-4-live` | Real-time bidirectional multimodal live audio option for interactive voice review sessions. |

---

## Gemini Audio Mode Instructions

Gemini Audio capabilities are **opt-in** and disabled by default:

1. **Enable Audio Mode**: Flip the **Gemini Audio** toggle in the top navigation bar.
2. **Play Briefings**: After a review completes, use the docked **Gemini Audio Control Bar** to play:
   - **Play Chair Briefing** (`mode: "summary"`): Spoken executive synthesis of the readiness verdict and key revisions.
   - **Play Debate Highlights** (`mode: "debate"`): Multi-speaker audio replay of the adversarial debate turns.
   - In **Live Mode**, the backend synthesizes WAV audio via `GEMINI_TTS_MODEL` (supporting `gemini-3.8-flash-preview-tts` or default `gemini-2.5-flash-preview-tts`), while `gemini-4-live` is supported as the real-time bidirectional multimodal live audio option for interactive voice sessions. In **Simulation Mode** (or if TTS fails), the UI automatically falls back to browser `window.speechSynthesis` with per-agent voice differentiation while displaying live speaker captions and highlighting the active speaking agent in both **Agent Studio** and **Node Graph**.
3. **Voice Dictation**: With Audio Mode enabled, use the **Voice Revision** microphone button (or audio file upload fallback) in the Proposal Studio to dictate edits via `POST /api/audio/transcribe` and insert the structured revision directly into the proposal editor.

---

## Google Cloud Run Deployment

Production deployment builds a single unified container (`Dockerfile.cloudrun`) serving both the FastAPI backend and the compiled Vite SPA on `${PORT:-8080}` with zero CORS setup.

### 1. Store `GEMINI_API_KEY` in Secret Manager (Recommended for Live Mode)
```bash
printf '%s' "$GEMINI_API_KEY" | gcloud secrets create gemini-api-key --data-file=-
```
Ensure your Cloud Run runtime service account has `roles/secretmanager.secretAccessor` on `gemini-api-key`.

### 2. Deploy via Script / Makefile
```bash
export GOOGLE_CLOUD_PROJECT="your-gcp-project-id"
export GOOGLE_CLOUD_REGION="us-central1"
export CLOUD_RUN_SERVICE="reviewx-ai"
# Optional: attach Secret Manager secret for Live Mode
export GEMINI_API_KEY_SECRET="gemini-api-key:latest"

make deploy-cloudrun
```
Or run `./deploy/deploy-cloudrun.sh --dry-run` to preview the exact `gcloud` commands before executing.

### 3. CI/CD Deployment via Cloud Build
```bash
gcloud builds submit --config cloudbuild.yaml .
```
Cloud Run deployments configure `--timeout=300`, `--session-affinity`, `--memory=1Gi`, `--cpu=1`, `--min-instances=0`, and `--max-instances=5` to support unbuffered SSE streams and consistent session/delta lineage per instance. See [`spec/04-deployment-cloudrun.md`](spec/04-deployment-cloudrun.md) for complete production details.

---

## Repository Structure

```text
.
├── backend/                 # FastAPI service, multi-agent orchestrator, parsers, exporter, Gemini client, pytest suite
├── frontend/                # React 18 + Vite + Tailwind + Agent Studio + @xyflow/react + Framer Motion + Nginx
├── docs/                    # Hero illustration, animated Agent Studio workflow SVG/GIF, interactive HTML explorer
├── spec/                    # Formal engineering specification suite (SRS, Architecture, UI UX, Cloud Run)
├── deploy/                  # Google Cloud Run deployment scripts
├── Dockerfile.cloudrun      # Unified production multi-stage container (Vite SPA + FastAPI)
├── cloudbuild.yaml          # Google Cloud Build CI/CD pipeline
├── docker-compose.yml       # Local full-stack composition (backend + frontend)
├── Makefile                 # Standardized start/down/build/logs/test/deploy workflows
├── .env.example             # Documented environment configuration template
└── README.md                # Project documentation
```

---

<div align="center" id="justbuildlah-with-gemini-4-for-everyone">
  <sub>Built for <strong>JustBuildLah with Gemini 4 for Everyone!</strong> · <strong>Built with Antigravity Gemini 4 Neon</strong></sub>
</div>
