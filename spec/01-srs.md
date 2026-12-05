# System Requirements Specification (SRS) — ReviewX AI

| Attribute | Value |
| :--- | :--- |
| **Document ID** | `RX-SRS-001` |
| **System Name** | ReviewX AI — Adversarial Multi-Agent Research Quality Assurance & Critical Thinking Platform |
| **Version** | `1.0.0` |
| **Status** | Final Specification |
| **Owner** | System Architecture |

---

## 1. Introduction

### 1.1 Purpose
This System Requirements Specification (SRS) defines the functional requirements, non-functional requirements, operational modes, and verification criteria for **ReviewX AI v1.0**. It serves as the authoritative technical contract for backend engineering, frontend engineering, infrastructure/deployment automation, and quality assurance verification.

### 1.2 Scope
ReviewX AI is a web-based research quality assurance and critical evaluation platform. Given an unstructured research proposal or technical manuscript (`.pdf`, `.docx`, `.md`, `.txt`, or inline text), the system:
1. Parses and extracts structured scientific artifacts (`claims`, `methodology`, `assumptions`).
2. Evaluates the proposal concurrently across four specialized LLM-backed reviewer personas with external search grounding for empirical verification.
3. Detects inter-agent conflicts and executes a bounded, asynchronous multi-round adversarial debate protocol.
4. Synthesizes an aggregated readiness verdict with prioritized, actionable text revisions via a Review Chair agent.
5. Tracks version lineage and computes quantitative before-and-after evaluation deltas across iterative proposal revisions.
6. Optionally supports multimodal voice dictation/transcription and synthesized audio briefings via Gemini Audio APIs with deterministic browser fallback.

### 1.3 Definitions, Acronyms, and Abbreviations

| Term / Acronym | Definition |
| :--- | :--- |
| **Claim** | A discrete, falsifiable scientific, technical, or empirical assertion extracted from a proposal. |
| **Grounding** | Verification of claims against external web/literature sources via Google Search Grounding in the `google-genai` SDK. |
| **SSE** | Server-Sent Events (`text/event-stream`), a unidirectional HTTP streaming protocol used to push real-time pipeline and debate events from backend to client. |
| **Readiness Score** | A normalized integer score in `[0, 100]` synthesized by `agent_chair` representing overall proposal rigor and execution readiness. |
| **Debate Thread** | A bounded multi-turn exchange (`1..3` rounds) among specialist agents triggered by conflicting assessments on a specific claim. |
| **Version Lineage** | A directed chain of `ReviewSession` records linked via `parent_session_id`, enabling longitudinal score and issue delta computation. |
| **Simulation Mode** | A deterministic local execution mode automatically engaged when `GEMINI_API_KEY` is absent or `REVIEWX_MOCK_MODE=true`. |
| **SPA** | Single-Page Application served by Vite/Nginx (local) or FastAPI static mount (Cloud Run). |
| **TTS** | Text-to-Speech synthesis using `gemini-2.5-flash-preview-tts` or browser `window.speechSynthesis`. |

### 1.4 System Overview
ReviewX AI operates as a decoupled client-server architecture:
- **Backend Service (FastAPI / Python 3.12)**: Manages document parsing, multi-agent orchestration via `google-genai`, adversarial debate execution, session state/lineage persistence, SSE event streaming, and optional audio processing.
- **Frontend Application (React 18 / TypeScript / Vite / React Flow)**: Provides the proposal studio, live interactive agent collaboration graph, real-time debate feed, structured findings inspector, before-and-after delta comparator, and optional audio control bar.

### 1.5 Operational Modes
The system SHALL support two runtime modes reported via `GET /api/health`:
1. **Live Mode (`"live"`)**: Active when `GEMINI_API_KEY` is configured and `REVIEWX_MOCK_MODE` is not `"true"`. Invokes Gemini models (`GEMINI_MODEL`, default `gemini-2.5-flash`) with Google Search Grounding and `GEMINI_TTS_MODEL` (`gemini-2.5-flash-preview-tts`) for audio briefings.
2. **Simulation Mode (`"simulation"`)**: Active when `GEMINI_API_KEY` is unset/empty or `REVIEWX_MOCK_MODE="true"`, or as a per-request fallback if an upstream Gemini API invocation fails. Uses a deterministic, content-aware analysis engine so all functional pipelines, debates, deltas, and audio fallbacks operate reliably without external credentials.

---

## 2. Functional Requirements

### 2.1 FR-1: Document Ingestion & Structured Claim Extraction

| Req ID | Requirement Description | Priority |
| :--- | :--- | :--- |
| **FR-1.1** | The system SHALL accept research proposals via two input channels: (a) multipart file upload (`POST /api/proposals/upload`) supporting `.pdf`, `.docx`, `.md`, and `.txt` formats, and (b) direct inline UTF-8 text submission (`POST /api/reviews`). | Must |
| **FR-1.2** | The document parser SHALL extract clean plain text from `.pdf` files using `pypdf`, from `.docx` files (paragraphs and tables) using `python-docx`, and from `.md`/`.txt` files using UTF-8 decoding with graceful encoding fallback. | Must |
| **FR-1.3** | The system SHALL validate uploaded files for supported extensions, non-empty extracted text, and maximum payload size (default `10 MB`), returning HTTP `400` or `413` with structured error details upon violation. | Must |
| **FR-1.4** | Upon review session initialization, the orchestrator SHALL emit `ingestion_started` and extract a structured intermediate representation containing: (a) `claims[]` (each with `id`, `text`, `metric`, `category`), (b) `methodology{}` (`dataset_size`, `validation_strategy`, `model_architecture`, `baselines[]`), and (c) `assumptions[]` (each with `id`, `text`, `risk_level` in `low\|medium\|high`). | Must |
| **FR-1.5** | Upon successful extraction, the orchestrator SHALL persist the extracted structure on the `ReviewSession` and emit `extraction_completed` over SSE. | Must |
| **FR-1.6** | The system SHALL provide built-in realistic sample proposals (`GET /api/samples`), each containing an initial proposal (`content`) and an improved revision (`revised_content`) suitable for verifying extraction, debate, and delta workflows. | Must |

---

### 2.2 FR-2: Parallel Specialist Agent Evaluation

| Req ID | Requirement Description | Priority |
| :--- | :--- | :--- |
| **FR-2.1** | Following claim extraction, the orchestrator SHALL dispatch four independent specialist reviewer agents concurrently using asynchronous fan-out (`asyncio.gather`). | Must |
| **FR-2.2** | The four specialist agents SHALL have distinct domain mandates and identifiers: | Must |
| | - **`agent_sci` (Scientific Reviewer)**: Evaluates experimental design, statistical rigor, sample size adequacy, data leakage, validation splits, control baselines, and reproducibility. | |
| | - **`agent_evi` (Evidence Reviewer)**: Evaluates factual accuracy, literature alignment, benchmark validity, and citation support. In Live Mode, `agent_evi` SHALL enable **Google Search Grounding** via the `google-genai` SDK and attach structured external `citations[]` (`title`, `url`). | |
| | - **`agent_risk` (Risk & Red-Team Reviewer)**: Evaluates failure modes, edge-case brittleness, clinical/operational safety, ethical/regulatory compliance, bias, and deployment risks. | |
| | - **`agent_inn` (Innovation Reviewer)**: Evaluates novelty, differentiation from state-of-the-art approaches, technical ambition, and translational or research impact. | |
| **FR-2.3** | Each specialist agent SHALL emit lifecycle SSE events: `agent_started`, one or more `agent_thinking` status updates, and `agent_completed`. | Must |
| **FR-2.4** | Each specialist agent SHALL produce a schema-validated `AgentFinding` containing: `agent_id`, `agent_name`, `dimension`, `score` (`0..100`), `severity` (`low\|medium\|high\|critical`), `summary`, `claim_assessments[]` (each referencing a `claim_id` with `stance` in `support\|question\|refute`, `severity`, `rationale`, `citations[]`), and `recommendations[]`. | Must |
| **FR-2.5** | Failure of any individual agent's upstream LLM call SHALL NOT crash the review pipeline; the agent SHALL degrade gracefully to the deterministic fallback analyzer and log the fallback reason. | Must |

---

### 2.3 FR-3: Multi-Agent Adversarial Debate Engine

| Req ID | Requirement Description | Priority |
| :--- | :--- | :--- |
| **FR-3.1** | After all four specialist findings are collected, the Adversarial Debate Engine SHALL scan per-claim assessments across agents to detect substantive conflicts. | Must |
| **FR-3.2** | **Conflict Trigger Criteria**: A debate thread SHALL be triggered for a claim `C` when at least two specialist agents evaluate `C` and satisfy one or more of the following conditions: (a) opposing stances (`support` vs `refute`, or `support` vs `question` with severity `high`/`critical`), or (b) a severity disparity of two or more levels (e.g., `low` vs `high`/`critical`) on the same claim, or (c) an inter-agent dimension score spread `>= 20` points involving a `high`/`critical` finding when claim-level stances are partially aligned. | Must |
| **FR-3.3** | When a conflict is detected, the engine SHALL emit `debate_triggered` identifying the disputed `claim_id`, participating agents, and conflict summary. | Must |
| **FR-3.4** | For each triggered conflict, the engine SHALL execute an asynchronous turn-taking protocol bounded to **at most 3 rounds**: | Must |
| | - **Round 1 (`stance: "challenge"`)**: The higher-severity / skeptical agent (e.g., `agent_risk` or `agent_sci`) issues a targeted critique to the supporting or opposing agent referencing the claim and methodology flaw. | |
| | - **Round 2 (`stance: "counter"`)**: The challenged agent (e.g., `agent_inn` or `agent_sci`) responds with a structured defense, scope qualification, or conditional concession. | |
| | - **Round 3 (`stance: "verify"`)**: The empirical verifier (`agent_evi`, or a third impartial specialist if `agent_evi` was a primary disputant) adjudicates the disputed point using grounded literature/evidence citations and issues a verification finding. | |
| **FR-3.5** | Each completed turn SHALL be persisted in `DebateTurn` format (`turn_id`, `round`, `claim_id`, `from_agent`, `to_agent`, `stance`, `message`, `citations[]`) and emitted immediately via `debate_turn`. | Must |
| **FR-3.6** | Upon completing up to 3 rounds (or earlier if consensus is reached), the engine SHALL emit `debate_resolved` summarizing the debate outcome and updated risk consensus for the claim. | Must |
| **FR-3.7** | **Review Chair (`agent_chair`) Consensus & Readiness Scoring**: Following debate resolution (or immediately after FR-2 if zero conflicts are detected), `agent_chair` SHALL emit `chair_started`, synthesize all specialist findings and debate transcripts, and emit `chair_completed` with a `ChairVerdict`. | Must |
| **FR-3.8** | **Readiness Score Weighting**: The Chair's `readiness_score` (`0..100`) SHALL be derived from the four specialist dimension scores using deterministic base weights adjusted by unresolved critical risk penalties: | Must |
| | $$\text{BaseScore} = 0.30 \cdot S_{\text{sci}} + 0.25 \cdot S_{\text{evi}} + 0.25 \cdot S_{\text{risk}} + 0.20 \cdot S_{\text{inn}}$$ | |
| | Unresolved `critical` debate outcomes apply a bounded penalty (up to `-10` points, clamped to `[0, 100]`). | |
| **FR-3.9** | The `ChairVerdict` SHALL include `executive_summary`, `consensus_points[]`, `unresolved_risks[]`, and `prioritized_revisions[]` tagged with priority (`P0`, `P1`, `P2`), `title`, `rationale`, `target_section`, and a concrete `suggested_edit` text snippet ready for direct insertion into the proposal. | Must |

---

### 2.4 FR-4: Before-and-After Delta Re-evaluation

| Req ID | Requirement Description | Priority |
| :--- | :--- | :--- |
| **FR-4.1** | Users SHALL be able to modify a reviewed proposal directly inside an inline editor—either manually, via voice dictation, or via one-click insertion of `suggested_edit` snippets from `prioritized_revisions[]`—and submit a re-evaluation referencing `parent_session_id`. | Must |
| **FR-4.2** | When `POST /api/reviews` receives a valid `parent_session_id`, the backend SHALL assign `version = parent.version + 1` and record the lineage link on the new `ReviewSession`. | Must |
| **FR-4.3** | Upon completing `agent_chair` synthesis for a child version (`version > 1`), the orchestrator SHALL compute a `VersionDelta` object comparing the current session against the referenced parent session: `previous_score`, `current_score`, `score_delta`, `dimension_deltas` (`scientific`, `evidence`, `risk`, `innovation`), `resolved_issues[]`, and `remaining_issues[]`. | Must |
| **FR-4.4** | The orchestrator SHALL persist `delta` on the `ReviewSession` and emit `delta_computed` prior to `review_completed`. | Must |
| **FR-4.5** | Both Live Mode and Simulation Mode SHALL evaluate the revised proposal text substantively so that addressing flagged methodological, evidence, or risk deficiencies produces a measurable positive `score_delta` and migrates fixed items into `resolved_issues[]`. | Must |

---

### 2.5 FR-5: Optional Gemini Audio Capabilities

| Req ID | Requirement Description | Priority |
| :--- | :--- | :--- |
| **FR-5.1** | Audio capabilities SHALL be strictly **opt-in** via a dedicated UI toggle (`Gemini Audio Mode`). Core review, graph, debate, and delta workflows SHALL remain fully functional when audio mode is disabled. | Must |
| **FR-5.2** | **Audio Briefing Synthesis (`POST /api/audio/briefing`)**: Given a `session_id` and `mode` (`"summary"` for Review Chair briefing or `"debate"` for multi-speaker debate highlights), the backend SHALL construct structured speaker `segments[]` (`speaker_id`, `speaker_name`, `text`). | Must |
| **FR-5.3** | In Live Mode, the backend SHALL invoke `GEMINI_TTS_MODEL` (`gemini-2.5-flash-preview-tts`) via `google-genai`, package raw linear PCM audio output with a valid RIFF/WAV header, and return `audio_base64` (`mime_type: "audio/wav"`, `fallback_speech: false`) alongside `segments[]`. | Must |
| **FR-5.4** | In Simulation Mode, or if the Gemini TTS API call fails or times out, the backend SHALL return `audio_base64: null`, `mime_type: null`, `fallback_speech: true`, and populated `segments[]`. The frontend SHALL gracefully play those segments via browser `window.speechSynthesis` with per-agent voice differentiation and synchronized caption/node highlighting. | Must |
| **FR-5.5** | **Voice Dictation & Transcription (`POST /api/audio/transcribe`)**: The backend SHALL accept multipart audio uploads (`audio`, supporting WebM/WAV/MP3/OGG/M4A) plus optional proposal `context`. In Live Mode, Gemini multimodal input SHALL transcribe the audio and optionally format a `suggested_revision` snippet. In Simulation Mode, the endpoint SHALL return a deterministic structured revision transcript so the client workflow remains testable end-to-end. | Must |

---

## 3. Non-Functional Requirements

### 3.1 NFR-1: Latency & Real-Time Streaming
- **SSE First-Event Latency**: The backend SHALL emit `session_started` within `500 ms` of SSE client connection establishment.
- **Unbuffered Streaming**: All HTTP layers (FastAPI `StreamingResponse`, Nginx reverse proxy, and Google Cloud Run ingress) SHALL disable response buffering (`Cache-Control: no-cache`, `X-Accel-Buffering: no`, `proxy_buffering off`) so events reach the browser immediately upon emission.
- **Stream Replayability**: Reconnecting to `GET /api/reviews/{session_id}/stream` for an already-completed session SHALL deterministically replay all stored session events in chronological order and terminate cleanly.
- **Configurable Simulation Pacing**: Simulation mode inter-step delay SHALL be configurable via `REVIEWX_SIM_DELAY_MS` (default `350` ms for interactive visual cadence; `0` ms for automated tests).
- **Request Timeout**: Long-running SSE streams and Cloud Run services SHALL support request durations up to `300` seconds.

### 3.2 NFR-2: Cloud Run Statelessness & Scalability
- **Single-Service Production Packaging**: Production Cloud Run deployment SHALL package both the FastAPI backend and the pre-built Vite static SPA into a single container (`Dockerfile.cloudrun`) bound to `${PORT:-8080}`, eliminating cross-origin configuration and inter-service hops.
- **Session State Isolation**: Session data SHALL reside in a thread-safe in-memory store with optional local JSON persistence (`/tmp/reviewx_sessions.json`). Cloud Run deployments SHALL enable `--session-affinity` and run `--workers 1` per container instance so active SSE connections and session reads remain consistent within an instance without requiring an external database.
- **Auto-Scaling Bounds**: Production container defaults (`1 vCPU`, `1 GiB RAM`, `--min-instances=0`, `--max-instances=5`) SHALL support scale-to-zero idle efficiency and horizontal concurrency.

### 3.3 NFR-3: Security, PII, and Secret Handling
- **Secret Protection**: `GEMINI_API_KEY` SHALL never be hardcoded in source code, Docker images, or client bundles. In Google Cloud Run, it SHALL be injected via Google Cloud Secret Manager (`--set-secrets`).
- **Least-Privilege Runtime**: Production and local backend containers SHALL execute as a non-root OS user.
- **Input Validation & Sanitization**: All API request bodies SHALL be strictly validated with Pydantic v2 schemas. Uploaded files SHALL be checked for extension allowlist (`.pdf`, `.docx`, `.md`, `.txt`) and size limits prior to parsing; no uploaded binary SHALL be executed or written to web-accessible directories.
- **PII & Logging Hygiene**: Application logs SHALL NOT emit raw `GEMINI_API_KEY` values or full uploaded proposal contents at `INFO` level; only session IDs, timings, status transitions, and sanitized error summaries SHALL be logged.

### 3.4 NFR-4: Deterministic Simulation Mode Fallback
- The platform SHALL operate with zero external API dependencies when `GEMINI_API_KEY` is omitted or `REVIEWX_MOCK_MODE=true`.
- The simulation engine SHALL perform deterministic heuristic analysis of the actual submitted proposal text (inspecting signals such as sample size, temporal/external validation, baseline comparisons, safety/bias mitigations, ablation design, and statistical confidence intervals) so that:
  - Flawed proposals receive realistic lower scores (e.g., `~58–66 / 100`) and trigger multi-round adversarial debates.
  - Revised proposals addressing identified flaws receive measurably higher scores (e.g., `~82–90 / 100`) with positive `score_delta` values.

### 3.5 NFR-5: Observability & Reliability
- **Health Endpoint**: `GET /api/health` SHALL return HTTP `200` with operational mode (`live` or `simulation`), configured model identifiers, and audio availability status for Docker healthchecks and Cloud Run startup/liveness probes.
- **Structured Error Handling**: Unhandled exceptions inside asynchronous review pipelines SHALL be caught, persisted on the session (`status: "failed"`), and transmitted via an SSE `error` event so clients never hang indefinitely.

### 3.6 NFR-6: Accessibility & Usability
- **Visual Contrast**: UI text and status badges SHALL meet WCAG 2.1 AA contrast ratios against dark slate/obsidian surfaces.
- **Keyboard & Screen-Reader Support**: All primary controls (file upload, editor, tabs, node inspector, audio controls, revision apply buttons) SHALL be keyboard-accessible with semantic ARIA labels.
- **Audio Captions**: Whenever audio briefing playback is active (Gemini TTS or browser fallback), synchronized text captions identifying the current speaker SHALL be displayed on screen.

---

## 4. Verification & Acceptance Criteria Matrix

| Requirement | Verification Method | Acceptance Criterion |
| :--- | :--- | :--- |
| **FR-1** | Unit/Integration Test (`pytest`) | Uploading `.txt`, `.md`, `.docx`, `.pdf` returns extracted text; invalid formats return `400`; `extraction_completed` emits valid `claims[]`, `methodology{}`, `assumptions[]`. |
| **FR-2** | Integration Test + SSE Inspection | All 4 agents (`agent_sci`, `agent_evi`, `agent_risk`, `agent_inn`) execute concurrently and emit `agent_started`, `agent_thinking`, `agent_completed` with schema-valid findings. |
| **FR-3** | Integration Test + SSE Inspection | Conflicting claim findings trigger `debate_triggered`, 1–3 `debate_turn` events (`challenge` -> `counter` -> `verify`), `debate_resolved`, and `chair_completed` with valid `readiness_score` and `prioritized_revisions[]`. |
| **FR-4** | End-to-End Test | Submitting a revised proposal with `parent_session_id` increments `version`, emits `delta_computed`, and produces `score_delta > 0` when flagged flaws are corrected. |
| **FR-5** | API + UI Functional Test | `POST /api/audio/briefing` returns WAV base64 (Live) or `fallback_speech: true` with `segments[]` (Simulation); `POST /api/audio/transcribe` returns structured transcript. |
| **NFR-1..NFR-6** | Docker Compose E2E + Build Checks | `make start` yields healthy services (`8000` & `3000`); SSE streams unbuffered through Nginx; `npm run build` and `tsc --noEmit` succeed with zero errors; `Dockerfile.cloudrun` builds cleanly as non-root. |
