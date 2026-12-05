# Interactive Agent Graph & Audio UX Specification — ReviewX AI

| Attribute | Value |
| :--- | :--- |
| **Document ID** | `RX-UI-003` |
| **System Name** | ReviewX AI |
| **Version** | `1.0.0` |
| **Status** | Final Specification |
| **Related Specs** | [01-srs.md](01-srs.md), [02-architecture.md](02-architecture.md) |

---

## 1. Workspace Layout & Information Architecture

The ReviewX AI web interface is organized as a high-density, dark-mode scientific review workbench built with **React 18**, **TypeScript**, **Tailwind CSS**, **`@xyflow/react` (React Flow v12)**, **`framer-motion`**, and **`lucide-react`**.

### 1.1 Primary Regions
1. **Top Navigation Bar (Fixed Height: 56px)**
   - Brand mark & system title (`ReviewX AI`).
   - Live runtime status pill fetched from `GET /api/health` (`Gemini Live` in emerald or `Simulation Mode` in amber).
   - **Sample Proposals** selector dropdown (`GET /api/samples`) with one-click proposal loading and a companion **Load Improved Revision** action to populate `revised_content` for before/after delta workflows.
   - **Version Lineage Pills**: Interactive session version switcher displaying version number, readiness score, and delta badge (e.g., `v1 · 62/100` -> `v2 · 86/100 (+24)`).
   - **Gemini Audio Mode** opt-in toggle switch (off by default unless explicitly enabled by the user).
2. **Left Collapsible Panel — Proposal Studio & Inline Editor (Width: 340px–420px, collapsible)**
   - Drag-and-drop and file-picker upload zone supporting `.pdf`, `.docx`, `.md`, `.txt` (`POST /api/proposals/upload`).
   - Proposal title text input and full-height inline Markdown/plain-text editor with live character counter.
   - Conditional **Voice Revision / Dictation** control bar (rendered only when Gemini Audio Mode is enabled).
   - Primary submission button:
     - Initial run: **Launch Review Panel** (`POST /api/reviews` with `parent_session_id: null`).
     - Subsequent edit of a reviewed session: **Re-evaluate Revision (Compute Delta)** (`POST /api/reviews` with `parent_session_id: activeSessionId`).
3. **Center Stage — Interactive Agent Collaboration Graph (`AgentGraph.tsx`, Flex Grow)**
   - React Flow canvas displaying the real-time multi-agent orchestration topology, live node states, animated pipeline edges, dynamic cross-agent debate edges, mini legend, and zoom/fit-view controls.
4. **Right Inspector Panel (Width: 400px–460px, Tabbed)**
   - Five tabs synchronized with live SSE state and selected graph nodes:
     1. **Live Debate & Feed**
     2. **Agent Details**
     3. **Claims & Assumptions**
     4. **Chair Verdict & Revisions**
     5. **Before & After Delta**
5. **Bottom / Docked Gemini Audio Control Bar (`AudioControlBar.tsx`, Conditional)**
   - Mounted cleanly when **Gemini Audio Mode** is toggled ON and a session is available, providing briefing playback controls, animated audio equalizer, and live speaker captions.

---

## 2. Design System & Visual Encoding

### 2.1 Surface & Typography Tokens

| Token | Value | Usage |
| :--- | :--- | :--- |
| Canvas Background | `#070B14` (Obsidian) | Primary React Flow canvas & shell background |
| Elevated Panel Surface | `#0F172A` (Slate 900) | Side panels, cards, navigation bar |
| Border / Divider | `#1E293B` (Slate 800) | Panel separators, idle node borders |
| Primary Text | `#F8FAFC` (Slate 50) | Headings, primary copy (>= 12:1 contrast) |
| Secondary Text | `#94A3B8` (Slate 400) | Metadata, subtitles, timestamps (>= 5.5:1 contrast) |
| Sans Typography | `Inter`, system-ui, sans-serif | Interface controls, prose, summaries |
| Monospace Typography | `JetBrains Mono`, ui-monospace, monospace | Claim IDs (`C1`), scores, timestamps, metrics, badges |

### 2.2 Per-Agent Semantic Color System

| Node / Agent ID | Role | Accent Hue | Hex Reference |
| :--- | :--- | :--- | :--- |
| `orchestrator` | Document Parser & Claim Extractor | Indigo | `#6366F1` |
| `agent_sci` | Scientific Reviewer | Cyan | `#06B6D4` |
| `agent_evi` | Evidence Reviewer (Search Grounded) | Emerald | `#10B981` |
| `agent_risk` | Risk & Red-Team Reviewer | Rose / Coral | `#F43F5E` |
| `agent_inn` | Innovation Reviewer | Amber | `#F59E0B` |
| `debate_arena` | Adversarial Debate Engine | Orange / Rose Gradient | `#FB7185` / `#F97316` |
| `agent_chair` | Review Chair (Consensus & Verdict) | Violet | `#8B5CF6` |

---

## 3. Interactive Agent Graph Topology & State Machine

### 3.1 Graph Topology (`@xyflow/react`)
The canvas renders a deterministic, four-tier directed graph with precision dot-grid background (`<Background variant={BackgroundVariant.Dots} />`) and interactive viewport controls (`<Controls />`):

```mermaid
flowchart TD
    O["orchestrator\n(Document Parser & Claim Extractor)"]
    S["agent_sci\n(Scientific Reviewer)"]
    E["agent_evi\n(Evidence Reviewer · Search Grounded)"]
    R["agent_risk\n(Risk & Red-Team)"]
    I["agent_inn\n(Innovation Reviewer)"]
    D["debate_arena\n(Adversarial Debate Engine · Rounds 1–3)"]
    C["agent_chair\n(Review Chair · Readiness Score)"]

    O --> S
    O --> E
    O --> R
    O --> I
    S --> D
    E --> D
    R --> D
    I --> D
    D --> C
```

### 3.2 Node Visual State Specifications
Every custom React Flow node implements a state-driven visual ring and badge set animated via `framer-motion`:

| Node State | Visual Treatment | Triggering SSE Events |
| :--- | :--- | :--- |
| `idle` | Muted slate border (`#1E293B`), subtle 75% opacity, neutral status label (`Standby`). | Initial state before session launch or reset. |
| `active` | Luminous agent-colored border, animated pulsing halo ring (`animate-ping` / Framer Motion scale loop), live italicized subtitle displaying the latest status string. | `ingestion_started`, `agent_started`, `agent_thinking`, `chair_started`. |
| `conflict` | High-contrast rose/amber alert border with oscillating hazard indicator badge (`CONFLICT`) highlighting disputed claim IDs. | `debate_triggered` (applied to `debate_arena` and participating conflicting specialist nodes). |
| `debating` | Synchronized coral/amber animated pulse on active speaker/target nodes and `debate_arena`; displays live round badge (`Round 1/3`, `Round 2/3`, `Round 3/3`) and active claim chip. | `debate_turn` (transitions active `from_agent` and `to_agent` into `debating`). |
| `complete` | Solid agent-colored border, checkmark glyph, compact monospace score pill (e.g., `54/100`) and severity badge (`LOW` / `MED` / `HIGH` / `CRIT`), or final Readiness Score gauge pill on `agent_chair`. | `extraction_completed`, `agent_completed`, `debate_resolved`, `chair_completed`, `review_completed`. |
| `speaking` *(Audio Overlay)* | Overlays an animated 3-bar audio equalizer glow ring around whichever agent node matches the currently playing `speaker_id` in `AudioControlBar`. | Active segment playback in Gemini Audio Mode (TTS or `speechSynthesis`). |

### 3.3 Edge Architecture & Animated Debate Transitions
Two edge layers operate on the React Flow canvas:
1. **Static Pipeline Edges** (`orchestrator -> agent_*`, `agent_* -> debate_arena`, `debate_arena -> agent_chair`):
   - Default to subdued dashed slate strokes when `idle`.
   - Transition to glowing animated strokes (`animated: true`) tinted with the source agent's accent color whenever data flows downstream (extraction fan-out, findings submission, chair synthesis).
2. **Dynamic Cross-Agent Debate Edges** (rendered during active `debate_turn` events):
   - Dynamically connect `from_agent` -> `to_agent` (or via `debate_arena`) using custom SVG bezier edges with an inline floating edge label badge rendered via `EdgeLabelRenderer`:
     - Round 1: **`CHALLENGE`** (Rose `#F43F5E` pill)
     - Round 2: **`COUNTER`** (Amber `#F59E0B` pill)
     - Round 3: **`VERIFY`** (Emerald `#10B981` pill)
   - Moving directional dash animation indicates the direction of argument flow; edge persists dimmed once `debate_resolved` fires to preserve visual traceability.

### 3.4 Canvas Interaction Mechanics
- **Node Selection**: Clicking any node highlights its border ring and automatically switches the Right Inspector Panel to the corresponding contextual view (`orchestrator` -> Claims & Assumptions; `agent_*` -> Agent Details filtered to that specialist; `debate_arena` -> Live Debate & Feed; `agent_chair` -> Chair Verdict & Revisions).
- **Viewport Controls**: Pan, scroll-zoom, fit-view button, and compact corner status legend mapping visual states (`Idle`, `Active`, `Conflict / Debating`, `Complete`, `Speaking`).

---

## 4. Inspector Panels & Interactive Workflows

### 4.1 Tab 1: Live Debate & Feed
- Chronological real-time event timeline with monospace timestamps and agent color tags.
- Dedicated **Adversarial Debate Thread** cards grouped by `claim_id`:
  - Header showing disputed claim badge (`C1`), participating agents, and round progress (`1/3`..`3/3` or `Resolved`).
  - Staggered `framer-motion` turn cards color-coded by stance (`CHALLENGE`, `COUNTER`, `VERIFY`), showing sender -> recipient arrows, rationale text, and clickable external grounding `citations[]`.
  - Resolution footer banner displaying the final consensus severity and outcome upon `debate_resolved`.

### 4.2 Tab 2: Agent Details
- When a specific specialist node is selected, displays:
  - Agent header, dimension score (`0–100`), severity badge, and executive summary.
  - Per-claim assessment cards (`claim_id`, `stance` badge `SUPPORT`/`QUESTION`/`REFUTE`, rationale, and clickable Google Search Grounding links).
  - Bulleted actionable `recommendations[]`.
- When no specific specialist is selected, renders a compact 4-agent comparative summary grid allowing one-click drill-down.

### 4.3 Tab 3: Claims & Assumptions
- Structured display of the `extraction_completed` payload:
  - **Methodology Card**: `dataset_size`, `validation_strategy`, `model_architecture`, and `baselines[]` chips.
  - **Extracted Claims List**: Monospace claim IDs (`C1`, `C2`...), metric tags, category pills, and full text.
  - **Implicit Assumptions List**: Risk-coded badges (`low` emerald, `medium` amber, `high` rose).

### 4.4 Tab 4: Chair Verdict & Revisions
- **Readiness Score Gauge**: Animated SVG radial progress ring (`0–100`) color-graded by threshold (`<60` rose, `60–79` amber, `>=80` emerald).
- **Dimension Breakdown**: Four horizontal animated progress bars for `scientific`, `evidence`, `risk`, and `innovation`.
- **Consensus Points & Unresolved Risks**: Two scannable callout sections.
- **Prioritized Revisions (`P0` / `P1` / `P2`)**: Each revision item displays priority badge, `target_section`, `rationale`, preview of `suggested_edit`, and an interactive **"Apply to Editor"** button.
  - Clicking **"Apply to Editor"** inserts/appends `suggested_edit` into the Proposal Studio editor, highlights the updated button state (`Applied`), and surfaces the **Re-evaluate Revision (Compute Delta)** CTA.

### 4.5 Tab 5: Before & After Delta
- Enabled automatically when viewing a session with `delta != null` (`version >= 2`), or displays an instructional empty state linking to the inline editor when on `v1`.
- **Headline Score Delta Card**: Displays `previous_score -> current_score` with signed delta badge (e.g., `62/100 → 86/100`, `+24 pts`).
- **Dimension Delta Bars**: Side-by-side previous vs current score comparison bars with signed deltas (`+30 Scientific`, `+22 Evidence`, `+28 Risk`, `+6 Innovation`).
- **Issue Resolution Diff**: Two structured lists contrasting `resolved_issues[]` (emerald checkmarks) against `remaining_issues[]` (amber/slate open items).

---

## 5. Proposal Studio & Revision Workflow

1. **Ingestion**: Users either drop/select a file (`.pdf`, `.docx`, `.md`, `.txt`) hitting `POST /api/proposals/upload`, type/paste directly into the inline editor, or choose a built-in sample from the top dropdown.
2. **Initial Evaluation (`v1`)**: Clicking **Launch Review Panel** calls `POST /api/reviews`, opens `EventSource` to `/api/reviews/{session_id}/stream`, resets graph nodes to `idle`, and animates live execution.
3. **Iterative Revision (`v2+`)**: Users either click **"Apply to Editor"** on one or more `P0`/`P1` revisions, dictate edits via Voice Revision, edit manually, or click **"Load Improved Revision"**. Submitting triggers `POST /api/reviews` with `parent_session_id` set to the active session ID.
4. **Delta Inspection**: When `delta_computed` arrives, the top version selector appends the new version pill (`v2 · 86/100 (+24)`), and the **Before & After Delta** tab highlights the improvement badge.

---

## 6. Optional Gemini Audio UX Specification

### 6.1 Opt-In Toggle Behavior
- Controlled by the **Gemini Audio Mode** switch in the Top Navigation Bar (`audioEnabled` state, default `false`).
- When disabled: neither `AudioControlBar` nor microphone/voice dictation controls are mounted, and zero audio API requests are made.

### 6.2 `AudioControlBar.tsx` Playback Modes
When enabled and a review has completed:
- **Play Chair Briefing** (`POST /api/audio/briefing` with `mode: "summary"`): Plays the Review Chair's executive synthesis.
- **Play Debate Highlights** (`POST /api/audio/briefing` with `mode: "debate"`): Plays the multi-speaker adversarial debate sequence across participating specialist agents.
- **Playback Controls**: Play/Pause toggle, Stop button, loading spinner during synthesis, animated multi-bar equalizer, and a synchronized **Live Caption Bar** displaying `[Speaker Name]: <current utterance>`.

### 6.3 Dual-Engine Audio Playback & Graph Synchronization
1. **Live Gemini TTS Playback (`fallback_speech: false`, `audio_base64 != null`)**:
   - Decodes Base64 WAV into a Blob URL and plays via `HTMLAudioElement`.
   - Estimates segment timing proportionally by character length across the audio duration to advance the live caption and activate the `speaking` visual state on the matching agent node in `AgentGraph.tsx`.
2. **Browser SpeechSynthesis Fallback (`fallback_speech: true`)**:
   - Iterates sequentially through `segments[]` using `window.speechSynthesis.speak(new SpeechSynthesisUtterance(seg.text))`.
   - Assigns distinct pitch and rate presets per `speaker_id` (`agent_sci`, `agent_evi`, `agent_risk`, `agent_inn`, `agent_chair`) so multi-speaker debate highlights remain audibly distinguishable.
   - Hooks `utterance.onstart` / `utterance.onend` to update the live caption bar and toggle the `speaking` glow state on the exact active agent node in real time.

### 6.4 Voice Dictation & Transcription (Proposal Studio)
When Gemini Audio Mode is ON, the Proposal Studio exposes a **Voice Revision** toolbar:
- **Record / Stop Button**: Uses browser `navigator.mediaDevices.getUserMedia({ audio: true })` and `MediaRecorder` to capture spoken revision instructions as WebM/OGG audio.
- **Audio File Fallback Button**: Allows uploading a pre-recorded `.wav`, `.mp3`, or `.webm` clip when microphone permission is unavailable or declined.
- Upon capture or upload, submits multipart form data (`audio` + truncated proposal `context`) to `POST /api/audio/transcribe`, displays the returned `transcript`, and inserts `suggested_revision` (or `transcript`) directly at the end of the proposal editor.
