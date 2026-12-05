# System Architecture & API Specification — ReviewX AI

| Attribute | Value |
| :--- | :--- |
| **Document ID** | `RX-ARCH-002` |
| **System Name** | ReviewX AI |
| **Version** | `1.0.0` |
| **Status** | Final Specification |
| **Related Specs** | [01-srs.md](01-srs.md), [03-ui-interaction-spec.md](03-ui-interaction-spec.md), [04-deployment-cloudrun.md](04-deployment-cloudrun.md) |

---

## 1. High-Level Component Architecture

ReviewX AI separates interactive visualization from asynchronous multi-agent orchestration via a clean REST + Server-Sent Events (SSE) boundary. In local development, Nginx fronts the React SPA and proxies `/api/*` to FastAPI; in Google Cloud Run, FastAPI serves both the REST/SSE API and the compiled Vite SPA from a single unified container.

```mermaid
flowchart TD
    subgraph Client["Browser Client (React 18 + TypeScript + Vite)"]
        UI_Studio["Proposal Studio & Inline Editor"]
        UI_Graph["Agent Collaboration Graph (@xyflow/react + Framer Motion)"]
        UI_Inspector["Tabbed Inspector (Debate / Agents / Claims / Verdict / Delta)"]
        UI_Audio["Optional Gemini Audio Control Bar & Voice Recorder"]
        SSE_Client["EventSource SSE Stream Consumer"]
        REST_Client["REST API Client"]
    end

    subgraph Edge["HTTP Ingress / Reverse Proxy"]
        Proxy["Local: Nginx (:3000) | Cloud Run: Unified FastAPI Static + API (:8080)"]
    end

    subgraph Backend["FastAPI Backend Service (Python 3.12 + Uvicorn)"]
        Router["API Router (/api/*)"]
        Parser["Document Parser (pypdf / python-docx / UTF-8)"]
        Orch["Async Multi-Agent Orchestrator"]
        Debate["Adversarial Debate Engine (<= 3 Rounds)"]
        Delta["Version Lineage & Delta Engine"]
        AudioSvc["Audio Service (TTS Packaging & Transcription)"]
        Store["Session Store (Thread-Safe Memory + /tmp JSON)"]
    end

    subgraph AI["Inference & Grounding Layer"]
        GeminiClient["Gemini Client Wrapper (google-genai SDK)"]
        GeminiLLM["Gemini 2.5 Flash (+ Google Search Grounding)"]
        GeminiTTS["Gemini 2.5 Flash Preview TTS"]
        SimEngine["Deterministic Content-Aware Simulation Engine"]
    end

    UI_Studio --> REST_Client
    UI_Audio --> REST_Client
    SSE_Client --> UI_Graph
    SSE_Client --> UI_Inspector
    REST_Client --> Proxy
    SSE_Client --> Proxy
    Proxy --> Router

    Router --> Parser
    Router --> Orch
    Router --> AudioSvc
    Router --> Store

    Orch --> GeminiClient
    Orch --> Debate
    Debate --> GeminiClient
    Orch --> Delta
    Orch --> Store
    AudioSvc --> GeminiClient

    GeminiClient -->|"Live Mode"| GeminiLLM
    GeminiClient -->|"Live Mode TTS"| GeminiTTS
    GeminiClient -->|"Simulation / Fallback"| SimEngine
```

---

## 2. Multi-Agent Pipeline State Machine & Debate Sequence

### 2.1 Review Session Lifecycle State Machine

```mermaid
stateDiagram-v2
    [*] --> Queued : POST /api/reviews
    Queued --> Ingesting : SSE stream connected / worker started
    Ingesting --> Evaluating : extraction_completed
    Evaluating --> Debating : conflicts detected (>=2 agents)
    Evaluating --> Synthesizing : zero conflicts
    Debating --> Synthesizing : debate_resolved (<= 3 rounds)
    Synthesizing --> ComputingDelta : parent_session_id present
    Synthesizing --> Completed : parent_session_id null
    ComputingDelta --> Completed : delta_computed
    Ingesting --> Failed : unhandled error
    Evaluating --> Failed : unhandled error
    Debating --> Failed : unhandled error
    Synthesizing --> Failed : unhandled error
    Completed --> [*]
    Failed --> [*]
```

### 2.2 Multi-Agent Orchestration & Adversarial Debate Sequence

```mermaid
sequenceDiagram
    participant C as React Client
    participant API as FastAPI Orchestrator
    participant P as Specialist Panel (4x Parallel)
    participant D as Debate Engine
    participant E as Evidence Agent (Search Grounded)
    participant Ch as Review Chair (agent_chair)

    C->>API: POST /api/reviews {title, content, parent_session_id?}
    API-->>C: 200 {session_id, version, status: "queued"}
    C->>API: GET /api/reviews/{session_id}/stream (SSE)
    API-->>C: event: session_started
    API-->>C: event: ingestion_started
    API-->>C: event: extraction_completed {claims, methodology, assumptions}

    par Parallel Specialist Fan-Out (asyncio.gather)
        API->>P: Dispatch agent_sci, agent_evi, agent_risk, agent_inn
        P-->>API: agent_started / agent_thinking / agent_completed (x4)
        API-->>C: Stream specialist lifecycle events
    end

    API->>D: Evaluate cross-agent claim conflicts
    alt Conflict Detected on Claim C
        D-->>C: event: debate_triggered {claim_id, participants, reason}
        D-->>C: event: debate_turn (Round 1: challenge)
        D-->>C: event: debate_turn (Round 2: counter)
        D->>E: Empirical verification check (Search Grounding)
        E-->>D: Grounded citations & verification stance
        D-->>C: event: debate_turn (Round 3: verify)
        D-->>C: event: debate_resolved {claim_id, resolution}
    end

    API->>Ch: Synthesize findings + debate transcripts
    Ch-->>C: event: chair_started
    Ch-->>C: event: chair_completed {ChairVerdict}

    opt parent_session_id != null
        API-->>C: event: delta_computed {VersionDelta}
    end

    API-->>C: event: review_completed {session_id, readiness_score}
```

---

## 3. Technology Stack & Module Decomposition

### 3.1 Backend (`backend/`)
- **Runtime**: Python 3.12, FastAPI, Uvicorn (ASGI), Pydantic v2.
- **AI & Grounding**: `google-genai` official SDK (`gemini-2.5-flash` with `google_search` tool for `agent_evi`; `gemini-2.5-flash-preview-tts` for audio briefing synthesis; multimodal audio input for dictation transcription).
- **Document Parsing & Export**: `pypdf` (`.pdf` ingestion), `python-docx` (`.docx` ingestion of paragraphs/tables and `.docx` export), `fpdf2` (`.pdf` export with pure-Python fallback), and native UTF-8 Markdown/plain-text handling.
- **Module Layout**:
  - `backend/app/config.py`: Environment variable loading, mode resolution (`live` vs `simulation`), static directory detection.
  - `backend/app/models/schemas.py`: Canonical Pydantic v2 request, response, domain, and SSE event models.
  - `backend/app/services/parser.py`: Multi-format document extraction (`.pdf`, `.docx` paragraphs & tables, `.md`, `.txt`), automatic title derivation, and input validation.
  - `backend/app/services/exporter.py`: Formatted export engine generating `.md`, `.docx`, and `.pdf` deliverables with optional Review Chair approval and readiness appendix.
  - `backend/app/services/gemini_client.py`: `google-genai` integration, Search Grounding, PCM-to-WAV audio packaging, multimodal transcription, and deterministic content-aware simulation fallback.
  - `backend/app/services/orchestrator.py`: Asynchronous pipeline coordinator, `asyncio.gather` fan-out, adversarial debate loop, Chair synthesis, and version delta computation.
  - `backend/app/services/store.py`: Thread-safe in-memory session registry with optional `/tmp/reviewx_sessions.json` write-through persistence and async event queue pub/sub.
  - `backend/app/api/routes.py`: REST and SSE route handlers mounted under `/api`.
  - `backend/app/main.py`: FastAPI app factory, CORS middleware, router inclusion, and conditional SPA static mount (`STATIC_DIR`).

### 3.2 Frontend (`frontend/`)
- **Framework**: React 18, TypeScript, Vite, Tailwind CSS.
- **Graph & Animation**: `@xyflow/react` (React Flow v12) for the interactive agent DAG/debate canvas; `framer-motion` for node/edge transitions, debate thread choreography, and inspector panels; `lucide-react` for iconography.
- **Network Layer**: Fetch API for REST mutations/queries and native `EventSource` for `GET /api/reviews/{session_id}/stream`.

---

## 4. Complete REST API Specification

All API endpoints are prefixed with `/api`. Error responses follow FastAPI standard JSON shape `{"detail": "<human-readable message>"}`.

### 4.1 `GET /api/health`
Returns service liveness, active execution mode, and configured models.
- **Response `200 OK`**:
```json
{
  "status": "ok",
  "mode": "live",
  "model": "gemini-2.5-flash",
  "tts_model": "gemini-2.5-flash-preview-tts",
  "audio_available": true
}
```
> `mode` is `"live"` when `GEMINI_API_KEY` is configured and `REVIEWX_MOCK_MODE != "true"`; otherwise `"simulation"`.

### 4.2 `GET /api/samples`
Returns curated built-in research proposals with paired improved revisions for deterministic testing and before/after delta evaluation.
- **Response `200 OK`**:
```json
{
  "samples": [
    {
      "id": "sepsis-ews",
      "title": "Early Sepsis Prediction via Temporal Graph Transformers",
      "domain": "Clinical Machine Learning",
      "description": "Retrospective ICU early-warning proposal containing temporal leakage and small-cohort limitations.",
      "content": "...initial proposal markdown...",
      "revised_content": "...improved proposal markdown addressing leakage, external validation, and subgroup fairness..."
    }
  ]
}
```

### 4.3 `POST /api/proposals/upload`
Parses an uploaded document into plain text (extracting both paragraphs and tables for `.docx`) and derives a clean proposal `title` (from the first Markdown `# Heading` or leading title line, falling back to a human-readable filename stem) for immediate editor ingestion.
- **Request**: `multipart/form-data` with field `file` (`.pdf`, `.docx`, `.md`, or `.txt`; max 10 MB).
- **Response `200 OK`**:
```json
{
  "filename": "proposal.pdf",
  "format": "pdf",
  "title": "Physics-Informed Neural Trajectory Optimization for Zero-Contrail Commercial Aviation",
  "content": "Extracted plain text content...",
  "char_count": 4820
}
```
- **Error Codes**: `400 Bad Request` (unsupported extension, corrupted file, or image-only PDF with no extractable text), `413 Payload Too Large` (exceeds size limit).

### 4.4 `POST /api/reviews`
Creates a new review session and queues asynchronous execution.
- **Request (`application/json`)**:
```json
{
  "title": "Early Sepsis Prediction via Temporal Graph Transformers",
  "content": "Full proposal text...",
  "parent_session_id": null,
  "enable_audio": false
}
```
- **Response `200 OK`**:
```json
{
  "session_id": "rev_a1b2c3d4e5f6",
  "version": 1,
  "status": "queued"
}
```
- **Error Codes**: `400 Bad Request` (empty content or invalid `parent_session_id`), `422 Unprocessable Entity` (schema validation error).

### 4.5 `GET /api/reviews/{session_id}/stream`
Opens a real-time Server-Sent Events (`text/event-stream`) feed for the review session.
- **Response Headers**:
  - `Content-Type: text/event-stream`
  - `Cache-Control: no-cache`
  - `Connection: keep-alive`
  - `X-Accel-Buffering: no`
- **Behavior**:
  - If the session is `queued`, connecting starts (or attaches to) the background orchestration pipeline and streams live events until `review_completed` or `error`.
  - If the session is already `completed`, the endpoint replays all recorded events sequentially and closes the stream cleanly.
  - Returns `404 Not Found` if `session_id` does not exist.

### 4.6 `GET /api/reviews/{session_id}`
Retrieves the complete hydrated `ReviewSession` snapshot.
- **Response `200 OK`**: Full `ReviewSession` JSON object (see Section 5.6).
- **Error Codes**: `404 Not Found`.

### 4.7 `GET /api/reviews`
Lists all stored review sessions ordered by creation timestamp descending.
- **Response `200 OK`**:
```json
{
  "sessions": [
    {
      "session_id": "rev_a1b2c3d4e5f6",
      "version": 1,
      "parent_session_id": null,
      "title": "Early Sepsis Prediction via Temporal Graph Transformers",
      "status": "completed",
      "created_at": "2026-12-05T02:40:00Z",
      "readiness_score": 62
    }
  ]
}
```

### 4.8 `POST /api/audio/briefing`
Generates a spoken audio briefing (and structured transcript segments) for a completed review session.
- **Request (`application/json`)**:
```json
{
  "session_id": "rev_a1b2c3d4e5f6",
  "mode": "summary"
}
```
> `mode` accepts `"summary"` (Review Chair executive briefing) or `"debate"` (multi-speaker adversarial debate highlights).
- **Response `200 OK`**:
```json
{
  "session_id": "rev_a1b2c3d4e5f6",
  "mode": "summary",
  "audio_base64": "UklGRiQAAABXQVZFZm10IBAAAAABAAEA...",
  "mime_type": "audio/wav",
  "fallback_speech": false,
  "segments": [
    {
      "speaker_id": "agent_chair",
      "speaker_name": "Review Chair",
      "text": "The proposal achieved a readiness score of 62 out of 100..."
    }
  ]
}
```
> In Simulation Mode or upon TTS API fallback, `audio_base64` and `mime_type` are `null`, `fallback_speech` is `true`, and `segments` contains the full script for client-side `window.speechSynthesis`.

### 4.9 `POST /api/audio/transcribe`
Transcribes spoken audio input into text and an optional structured proposal revision snippet.
- **Request**: `multipart/form-data` with required file field `audio` and optional form field `context` (current proposal excerpt).
- **Response `200 OK`**:
```json
{
  "transcript": "Add prospective multi-center external validation across three independent hospital cohorts and enforce strict patient-level temporal splits.",
  "suggested_revision": "## Validation Protocol Update\nWe will enforce strict patient-level temporal holdouts and conduct prospective external validation across three independent ICU cohorts (N >= 2,400).",
  "mode": "live"
}
```

### 4.10 `POST /api/proposals/export`
Exports an approved or revised proposal as a downloadable `.md`, `.docx`, or `.pdf` artifact, optionally appending a Review Chair Approval & Readiness Summary when `session_id` is supplied and `include_review_appendix` is `true`.
- **Request (`application/json`)**:
```json
{
  "title": "Physics-Informed Neural Trajectory Optimization for Zero-Contrail Commercial Aviation",
  "content": "Full revised proposal markdown...",
  "format": "pdf",
  "session_id": "rev_a1b2c3d4e5f6",
  "include_review_appendix": true
}
```
> `format` accepts `"md"`, `"docx"`, or `"pdf"`.
- **Response `200 OK`**: Binary or UTF-8 file download with `Content-Disposition: attachment; filename="<safe-slug>.<ext>"` and format-specific `Content-Type`:
  - `md`: `text/markdown; charset=utf-8`
  - `docx`: `application/vnd.openxmlformats-officedocument.wordprocessingml.document`
  - `pdf`: `application/pdf` (typeset via `fpdf2` with Unicode-safe normalization and deterministic pure-Python PDF fallback)
- **Error Codes**: `400 Bad Request` (empty content or unsupported format), `422 Unprocessable Entity` (schema validation error).

### 4.11 `GET /api/reviews/{session_id}/export`
Exports a stored review session's proposal and Review Chair verdict directly by session identifier.
- **Query Parameters**:
  - `format`: `"md" | "docx" | "pdf"` (default `"md"`).
  - `include_review_appendix`: `boolean` (default `true`).
- **Response `200 OK`**: Same MIME types and `Content-Disposition: attachment` framing as `POST /api/proposals/export`.
- **Error Codes**: `404 Not Found` (unknown `session_id`), `400 Bad Request` (unsupported format).

---

## 5. Canonical Data Models & JSON Schemas

### 5.1 Extraction Schemas (`Claim`, `Methodology`, `Assumption`)
```json
{
  "claims": [
    {
      "id": "C1",
      "text": "Model achieves 0.94 AUROC predicting sepsis 6 hours prior to clinical onset.",
      "metric": "0.94 AUROC @ 6h lead time",
      "category": "performance"
    }
  ],
  "methodology": {
    "dataset_size": "N = 320 retrospective single-center ICU admissions",
    "validation_strategy": "Random 80/20 row-level split without patient grouping",
    "model_architecture": "Temporal Graph Transformer (6 layers)",
    "baselines": ["SOFA score", "Logistic Regression"]
  },
  "assumptions": [
    {
      "id": "A1",
      "text": "Lab measurements are uniformly sampled every 30 minutes without informative missingness.",
      "risk_level": "high"
    }
  ]
}
```
- `assumptions[].risk_level`: `"low" | "medium" | "high"`.

### 5.2 `AgentFinding`
```json
{
  "agent_id": "agent_sci",
  "agent_name": "Scientific Reviewer",
  "dimension": "scientific",
  "score": 54,
  "severity": "critical",
  "summary": "Row-level random splitting on longitudinal patient trajectories introduces severe temporal data leakage.",
  "claim_assessments": [
    {
      "claim_id": "C1",
      "stance": "refute",
      "severity": "critical",
      "rationale": "Without patient-level chronological splitting, 0.94 AUROC reflects memorization rather than prospective generalization.",
      "citations": [
        {
          "title": "TRIPOD+AI Statement for Clinical Prediction Models",
          "url": "https://www.bmj.com/content/385/bmj-2023-078378"
        }
      ]
    }
  ],
  "recommendations": [
    "Replace row-level random split with patient-level temporal split and external hospital validation."
  ]
}
```
- `agent_id`: `"agent_sci" | "agent_evi" | "agent_risk" | "agent_inn"`.
- `dimension`: `"scientific" | "evidence" | "risk" | "innovation"`.
- `severity`: `"low" | "medium" | "high" | "critical"`.
- `claim_assessments[].stance`: `"support" | "question" | "refute"`.

### 5.3 `DebateTurn` & Debate Thread
```json
{
  "turn_id": "turn_c1_r1",
  "round": 1,
  "claim_id": "C1",
  "from_agent": "agent_risk",
  "to_agent": "agent_inn",
  "stance": "challenge",
  "message": "Claim C1 (0.94 AUROC) relies on leaked single-center data; deploying this threshold risks excessive alarm fatigue and missed late-onset sepsis.",
  "citations": []
}
```
- `round`: `1 | 2 | 3`.
- `stance`: `"challenge" | "counter" | "verify"`.

### 5.4 `ChairVerdict`
```json
{
  "readiness_score": 62,
  "dimension_scores": {
    "scientific": 54,
    "evidence": 60,
    "risk": 52,
    "innovation": 84
  },
  "executive_summary": "The proposed Temporal Graph Transformer architecture demonstrates strong novelty, but methodological leakage and unmitigated clinical false-alarm risks preclude immediate deployment.",
  "consensus_points": [
    "Graph-based multi-modal physiological encoding is well-motivated.",
    "Patient-level temporal splitting is mandatory prior to benchmark reporting."
  ],
  "unresolved_risks": [
    "Absence of external multi-center validation cohort.",
    "Lack of subgroup calibration across age and comorbidity strata."
  ],
  "prioritized_revisions": [
    {
      "id": "REV-1",
      "priority": "P0",
      "title": "Enforce Patient-Level Temporal Split & External Validation",
      "rationale": "Eliminates temporal leakage identified by Scientific and Risk reviewers.",
      "target_section": "Methodology & Validation",
      "suggested_edit": "We enforce strict patient-level chronological splitting (2019-2022 train, 2023 internal test) and evaluate prospective generalizability on an external multi-center cohort (N = 2,400 across 3 hospitals)."
    }
  ]
}
```
- `prioritized_revisions[].priority`: `"P0" | "P1" | "P2"`.

### 5.5 `VersionDelta`
```json
{
  "previous_session_id": "rev_a1b2c3d4e5f6",
  "previous_version": 1,
  "current_version": 2,
  "previous_score": 62,
  "current_score": 86,
  "score_delta": 24,
  "dimension_deltas": {
    "scientific": 30,
    "evidence": 22,
    "risk": 28,
    "innovation": 6
  },
  "resolved_issues": [
    "Eliminated row-level temporal leakage via patient-level chronological splits.",
    "Added external multi-center validation cohort."
  ],
  "remaining_issues": [
    "Prospective silent-mode clinical shadowing still required prior to EHR integration."
  ]
}
```

### 5.6 `ReviewSession`
```json
{
  "session_id": "rev_a1b2c3d4e5f6",
  "version": 1,
  "parent_session_id": null,
  "title": "Early Sepsis Prediction via Temporal Graph Transformers",
  "content": "...",
  "status": "completed",
  "created_at": "2026-12-05T02:40:00Z",
  "extracted": { "claims": [], "methodology": {}, "assumptions": [] },
  "findings": [],
  "debates": [],
  "verdict": {},
  "delta": null,
  "events": []
}
```

---

## 6. Server-Sent Events (SSE) Protocol Contract

### 6.1 Wire Format & Envelope
Every SSE message MUST adhere to standard event-stream framing:

```text
event: <event_type>
data: {"id":"evt_001","type":"<event_type>","timestamp":"2026-12-05T02:40:01.120Z","agent_id":"agent_sci","payload":{...}}

```

| Field | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `id` | `string` | Yes | Unique monotonic event identifier within the session. |
| `type` | `string` | Yes | Event type matching the `event:` header line. |
| `timestamp` | `string` (ISO-8601 UTC) | Yes | Emission timestamp. |
| `agent_id` | `string \| null` | No | Originating agent (`orchestrator`, `agent_sci`, `agent_evi`, `agent_risk`, `agent_inn`, `debate_arena`, `agent_chair`). |
| `payload` | `object` | Yes | Event-specific structured payload (defined below). |

### 6.2 Complete SSE Event Catalog

| Event Type | `agent_id` | Payload Contract |
| :--- | :--- | :--- |
| `session_started` | `orchestrator` | `{"session_id": str, "version": int, "title": str, "mode": "live"\|"simulation"}` |
| `ingestion_started` | `orchestrator` | `{"char_count": int, "message": str}` |
| `extraction_completed` | `orchestrator` | `{"extracted": ExtractedProposal, "claim_count": int, "assumption_count": int}` |
| `agent_started` | `agent_*` | `{"agent_id": str, "agent_name": str, "dimension": str}` |
| `agent_thinking` | `agent_*` | `{"agent_id": str, "status": str}` |
| `agent_completed` | `agent_*` | `{"finding": AgentFinding}` |
| `debate_triggered` | `debate_arena` | `{"claim_id": str, "claim_text": str, "participants": [str], "reason": str, "max_rounds": 3}` |
| `debate_turn` | `from_agent` | `{"turn": DebateTurn}` |
| `debate_resolved` | `debate_arena` | `{"claim_id": str, "rounds_completed": int, "resolution": str, "consensus_severity": str}` |
| `chair_started` | `agent_chair` | `{"message": str}` |
| `chair_completed` | `agent_chair` | `{"verdict": ChairVerdict}` |
| `delta_computed` | `agent_chair` | `{"delta": VersionDelta}` |
| `review_completed` | `orchestrator` | `{"session_id": str, "status": "completed", "readiness_score": int}` |
| `error` | `orchestrator` | `{"message": str, "code": str}` |

---

## 7. Gemini SDK Integration & Simulation Fallback Design

### 7.1 Live Mode (`google-genai`)
1. **Structured JSON Generation**: Extraction, specialist evaluations, debate turns, and Chair synthesis use `google.genai.Client(api_key=GEMINI_API_KEY)` targeting `GEMINI_MODEL` (`gemini-2.5-flash`) with strict JSON schema guidance and Pydantic validation on parse.
2. **Google Search Grounding**: For `agent_evi` and Round 3 empirical verification turns, the client configures `types.Tool(google_search=types.GoogleSearch())` and extracts verified `grounding_chunks` (`web.title`, `web.uri`) into `citations[]`.
3. **Gemini TTS Packaging**: Audio briefing requests call `GEMINI_TTS_MODEL` (`gemini-2.5-flash-preview-tts`) requesting `response_modalities=["AUDIO"]`. Raw PCM (`24 kHz`, 16-bit signed little-endian, mono) bytes are wrapped in a standard 44-byte RIFF/WAV header via Python's `wave` module and Base64-encoded for direct browser `<audio>` playback.
4. **Multimodal Audio Transcription**: Uploaded audio bytes are passed with their detected MIME type alongside an instruction prompt and optional proposal context to `GEMINI_MODEL` to extract `transcript` and `suggested_revision`.

### 7.2 Deterministic Content-Aware Simulation Engine
When `GEMINI_API_KEY` is absent, `REVIEWX_MOCK_MODE=true`, or a live API call raises a transient/auth exception:
- The simulation engine parses structural and methodological cues directly from the proposal text (e.g., presence/absence of patient-level or temporal splits, external multi-center cohorts, sample size `N`, confidence intervals, baseline comparisons, ablation studies, safety/fairness audits, or materials characterization controls).
- Scores, claim stances, debate arguments, and unresolved risks deterministically reflect the submitted text. Consequently, applying `suggested_edit` revisions or loading an improved revision yields an authentic, reproducible score jump (e.g., `~62 -> ~86`) and issue resolution diff.
