# ReviewX AI — 3-Minute Hackathon Demo Pitch Script

| Field | Value |
| :--- | :--- |
| **Event** | JustBuildLah with Gemini 4 for Everyone! |
| **Project** | ReviewX AI — Adversarial Multi-Agent Research Quality Assurance Platform |
| **Developer** | Developed by Phyo May Thet |
| **Built With** | Gemini 4 Neon (`gemini-4-neon`, `gemini-4-carbon`, `gemini-3.8-flash`, `gemini-4-live`, `gemini-3.8-flash-preview-tts`) |
| **Live Demo (Cloud Run)** | `https://reviewx-ai-bkjcv5lbfa-uc.a.run.app/` |
| **Target Runtime** | ~3 minutes (175–185 seconds) |
| **Scene Manifest** | [`docs/demo/scenes.json`](scenes.json) |

---

## Scene 1 (0:00–0:22) — Intro & Hook
- **Visual Type**: `hero`
- **Visual Cues**: Animated reveal of `docs/assets/reviewx-hero.png` on obsidian (`#070B14`) canvas with luminous indigo/cyan sweeps, **JustBuildLah with Gemini 4 for Everyone!** and **Built with Gemini 4 Neon** badges, prominent presenter credit pill (**Developed by Phyo May Thet**), and bold animated tagline: *"Don't just generate ideas. Challenge them."*
- **Developer Credit**: `Developed by Phyo May Thet`
- **On-Screen Highlights**: `ReviewX AI` · `Developed by Phyo May Thet` · `Built with Gemini 4 Neon` · `JustBuildLah with Gemini 4 for Everyone!`

### Narration
> **[Narrator]**  
> ReviewX AI — don't just generate ideas. Challenge them. Built with Gemini 4 Neon for JustBuildLah with Gemini 4 for Everyone, ReviewX AI is an adversarial multi-agent research quality assurance platform. Six specialized AI reviewers interrogate your methodology, debate claims live, and verify whether revisions truly raise rigor.

*Speaker Notes*: Deliver the opening tagline with a brief beat after "Challenge them." Maintain confident, crisp editorial cadence.

---

## Scene 2 (0:22–0:55) — Problem Statement
- **Visual Type**: `problem`
- **Visual Cues**: High-contrast split screen — Left: *"Conventional Generative AI (Writes Faster, Hides Flaws)"* with animated red-flag diagnostic chips popping over a polished manuscript (`Small N=38`, `ERA5 t+6h Leakage`, `No SOTA Baselines`, `Omitted Safety Envelopes`); Right: *"ReviewX AI (Challenges Ideas Rigorously)"* lighting up with structured verification checks.
- **On-Screen Highlights**: `Small-N Bias` · `Temporal Data Leakage` · `Missing SOTA Baselines` · `Certification Gaps`

### Narration
> **[Narrator]**  
> Modern AI tools help researchers write faster, not think more critically. Polished proposals routinely conceal fatal weaknesses: small-N underpowered cohorts, temporal data leakage, missing baselines, and omitted safety envelopes. Teams discover those flaws only after months of wasted compute or peer-review rejections. Researchers don't need another yes-man co-author — they need a relentless, evidence-grounded review board before execution begins.

*Speaker Notes*: Emphasize "write faster, not think more critically" and "yes-man co-author."

---

## Scene 3 (0:55–1:42) — How ReviewX AI Works & Which Parts Are Helped by Gemini 4
- **Visual Type**: `gemini4_arch`
- **Visual Cues**: Animated four-stage architectural pipeline lighting up each layer sequentially as named, displaying exact Gemini model chips on every active module:
  1. **Ingestion & Structured Extraction** (`.pdf`/`.docx`/`.md` → `claims[]`, `methodology{}`, `assumptions[]`) → `gemini-3.8-flash` / `gemini-4-neon`
  2. **4 Parallel Specialist Reviewers** (`Dr. Sci`, `Scout Evi` + Google Search Grounding, `Red Risk`, `Spark Inn`) → `gemini-4-neon` / `gemini-3.8-flash`
  3. **3-Round Adversarial Debate Engine** (`CHALLENGE` → `COUNTER` → `VERIFY`) + **Review Chair (`Chair Aura`)** consensus & `P0`/`P1`/`P2` edits → `gemini-4-neon` / `gemini-4-carbon`
  4. **Interactive Gemini Audio & Live Voice** (Chair Briefing, Debate Highlights, Voice Dictation) → `gemini-4-live` / `gemini-3.8-flash-preview-tts`
- **On-Screen Highlights**: `gemini-3.8-flash` · `gemini-4-neon` · `gemini-4-carbon` · `Google Search Grounding` · `gemini-4-live` · `gemini-3.8-flash-preview-tts`

### Narration
> **[Narrator]**  
> Here is how ReviewX AI orchestrates the Gemini 4 and 3.8 family live over Server-Sent Events. First, fast ingestion parses PDF, Word, and Markdown drafts via Gemini 3.8 Flash and Gemini 4 Neon to extract structured claims, methodology, and assumptions. Second, four specialist reviewers run in parallel: Dr. Sci audits statistical rigor, Scout Evi verifies evidence via Google Search Grounding, Red Risk hunts safety failure modes, and Spark Inn evaluates novelty — powered by Gemini 4 Neon and Gemini 3.8 Flash. Third, when reviewers conflict, Gemini 4 Neon runs a three-round debate — Challenge, Counter, Verify — while Gemini 4 Carbon powers Review Chair Aura to lock consensus and P0 edits. Finally, Gemini 4 Live and Gemini 3.8 Flash Preview TTS enable voice dictation and audio briefings.

*Speaker Notes*: Pause slightly at each numbered stage ("First...", "Second...", "Third...", "Finally...") so the visual layer highlights sync cleanly with the narration.

---

## Scene 4 (1:42–2:25) — Live Walkthrough Demo (Aviation Research Challenge)
- **Visual Type**: `agent_studio_demo`
- **Visual Cues**: Animated **Interactive Agent Studio** roundtable featuring a live browser status pill (`LIVE ON CLOUD RUN · https://reviewx-ai-bkjcv5lbfa-uc.a.run.app/`) and all 6 expressive agent personas (**Orbi**, **Dr. Sci**, **Scout Evi**, **Red Risk**, **Spark Inn**, **Chair Aura**) around the holographic *Zero-Contrail Commercial Aviation 4D Trajectory AI* proposal desk. Live popping speech bubbles sync to each agent's voice, directional packets fly across the desk (`CHALLENGE!` → `COUNTER!` → `VERIFY!`), followed by an animated Readiness Score gauge sweeping **`53/100 → 89/100 (+36 pts)`** and `.DOCX` / `.PDF` / `.MD` export badges lighting up.
- **Live Demo URL**: `https://reviewx-ai-bkjcv5lbfa-uc.a.run.app/`
- **On-Screen Highlights**: `LIVE: reviewx-ai-bkjcv5lbfa-uc.a.run.app` · `3-Round Live Debate` · `53/100 → 89/100 (+36 pts)` · `Export .DOCX / .PDF / .MD`

### Narration (Multi-Voice Debate Clip)
> **[Narrator]**  
> Watch ReviewX AI review a frontier proposal: Zero-Contrail Commercial Aviation 4D Trajectory AI. Inside the Interactive Agent Studio, six expressive agents inspect it live.
>
> **[Dr. Sci — `agent_sci`]**  
> Only thirty-eight summer flights in one corridor, and ERA5 leaks future humidity six hours ahead.
>
> **[Red Risk — `agent_risk`]**  
> Worse, ICAO Doc 4444 separation and EASA AI Level 2A safety envelopes are completely deferred.
>
> **[Spark Inn — `agent_inn`]**  
> Counterpoint: switching to causal fifty-one-member ECMWF ensemble forecasts preserves our physics-informed trajectory breakthrough.
>
> **[Scout Evi — `agent_evi`]**  
> Verified via Search Grounding: without CoCiP baselines, the forty-one percent contrail claim cannot stand.
>
> **[Chair Aura — `agent_chair`]**  
> Consensus locked. Applying P0 revisions lifts readiness from fifty-three to eighty-nine out of one hundred — plus thirty-six points — ready to export as Word, PDF, or Markdown.

*Speaker Notes*: Distinct voice timbres for each specialist turn create immediate auditory contrast during the 3-round adversarial debate clip.

---

## Scene 5 (2:25–2:50) — Real-World Use Cases & Production Deployment
- **Visual Type**: `use_cases`
- **Visual Cues**: Four-card animated impact grid:
  1. **Academic & PhD Labs**: Pre-submission manuscript & grant stress-testing.
  2. **Frontier R&D Teams**: Aviation/Aerospace, Embodied Robotics, Materials & Energy catching leakage and certification gaps (`DO-178C`, `EASA AI Level 2A`, `ISO 15066`).
  3. **Grant & R&D Investment Committees**: Auditable version-over-version rigor deltas (`v1 → v2`).
  4. **Live on Google Cloud Run**: Deployed right now at `https://reviewx-ai-bkjcv5lbfa-uc.a.run.app/` + `make start` local Docker Compose.
- **Live Demo URL**: `https://reviewx-ai-bkjcv5lbfa-uc.a.run.app/`
- **On-Screen Highlights**: `Academic & Grants` · `DO-178C / EASA 2A / ISO 15066` · `Version Rigor Deltas` · `Live: reviewx-ai-bkjcv5lbfa-uc.a.run.app`

### Narration
> **[Narrator]**  
> ReviewX AI delivers immediate real-world value. Academic and PhD labs stress-test papers and grants pre-submission. Frontier R and D teams across aviation, embodied robotics, and energy materials catch data leakage and DO-178C, EASA Level 2A, or ISO 15066 gaps early. Grant committees audit version-over-version rigor deltas. And it is live right now on Google Cloud Run, or runs locally in seconds with make start.

*Speaker Notes*: Clean, steady delivery highlighting concrete standards and zero-friction deployment.

---

## Scene 6 (2:50–3:05) — Closing Call to Action
- **Visual Type**: `closing`
- **Visual Cues**: Crisp dark-obsidian outro card featuring a prominent glowing **TRY LIVE DEMO · GOOGLE CLOUD RUN** pill card displaying **`https://reviewx-ai-bkjcv5lbfa-uc.a.run.app/`** alongside `make start`, bold closing tagline *"ReviewX AI — Don't just generate ideas. Challenge them."*, and footer attribution **Built with Gemini 4 Neon · JustBuildLah with Gemini 4 for Everyone!**.
- **Live Demo URL**: `https://reviewx-ai-bkjcv5lbfa-uc.a.run.app/`
- **On-Screen Highlights**: `https://reviewx-ai-bkjcv5lbfa-uc.a.run.app/` · `make start` · `Built with Gemini 4 Neon` · `JustBuildLah with Gemini 4 for Everyone!`

### Narration
> **[Narrator]**  
> Rigorous science deserves rigorous challenge. ReviewX AI is live right now on Google Cloud Run — try the live demo at the URL on screen, or run locally with make start. ReviewX AI — don't just generate ideas. Challenge them. Built with Gemini 4 Neon for JustBuildLah with Gemini 4 for Everyone.

*Speaker Notes*: End cleanly with a confident downward inflection on "JustBuildLah with Gemini 4 for Everyone."
