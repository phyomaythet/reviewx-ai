"""Asynchronous multi-agent review orchestrator with real-time SSE streaming."""

from __future__ import annotations

import asyncio
import json
import logging
import uuid
from datetime import datetime, timezone
from typing import Any, AsyncGenerator, Optional

from app.config import get_settings
from app.models.schemas import (
    AgentFinding,
    ChairVerdict,
    Claim,
    ReviewSession,
    SSEEvent,
    VersionDelta,
)
from app.services.gemini_client import detect_proposal_domain, gemini_client
from app.services.store import session_store

logger = logging.getLogger(__name__)

SPECIALIST_AGENTS: list[tuple[str, str, str]] = [
    ("agent_sci", "Scientific Reviewer", "scientific"),
    ("agent_evi", "Evidence Reviewer", "evidence"),
    ("agent_risk", "Risk & Red-Team Reviewer", "risk"),
    ("agent_inn", "Innovation Reviewer", "innovation"),
]

DOMAIN_THOUGHTS: dict[str, dict[str, str]] = {
    "robotics": {
        "agent_sci": "Wait—checking sample size power, 3D CAD split leakage, and full latency ablations...",
        "agent_evi": "Cross-checking zero-shot claims against OpenVLA, Octo, RT-2, and π0 benchmarks!",
        "agent_risk": "Red-teaming humanoid torque limits, <18N contact cutoffs, and edge latency stalls...",
        "agent_inn": "Ooh, latent video world models for dexterous hands—evaluating frontier novelty!",
    },
    "materials": {
        "agent_sci": "Auditing DFT dataset scale, OOD composition splits, and AIMD diffusivity rigor...",
        "agent_evi": "Checking conductivity claims against Nature Energy & Materials Project SOTA!",
        "agent_risk": "Red-teaming H2S moisture hazards, Li-metal dendrites, and precursor cost limits...",
        "agent_inn": "Equivariant GNNs for superionic discovery—assessing scientific originality!",
    },
    "aviation": {
        "agent_sci": "Hold on—checking N=38 summer coverage, ERA5 t+6h humidity leakage, and MILP baselines!",
        "agent_evi": "Cross-checking contrail forcing claims against CoCiP (Schumann 2012) & Teoh et al.!",
        "agent_risk": "Red-teaming ATC sector capacity, ICAO Doc 4444 separation, and DO-178C / EASA Level 2A!",
        "agent_inn": "Ooh, 4D physics-informed zero-contrail routing—evaluating aerospace frontier novelty!",
    },
    "general": {
        "agent_sci": "Auditing experimental design, sample power, leakage controls, and baseline rigor...",
        "agent_evi": "Running Search Grounding against peer-reviewed SOTA benchmarks and literature!",
        "agent_risk": "Red-teaming failure modes, calibration bounds, safety envelopes, and rollout risk...",
        "agent_inn": "Evaluating architectural novelty, frontier impact, and translational upside!",
    },
}

SEVERITY_RANK = {"low": 1, "medium": 2, "high": 3, "critical": 4}
STANCE_SKEPTICISM = {"support": 1, "question": 2, "refute": 3}


def format_sse_frame(event: SSEEvent) -> str:
    """Format an SSEEvent as a valid Server-Sent Events wire frame."""
    data_str = json.dumps(event.model_dump(mode="json"), ensure_ascii=False)
    return f"event: {event.type}\ndata: {data_str}\n\n"


class ReviewOrchestrator:
    """Coordinates parallel specialist evaluation, adversarial debate, chair synthesis, and SSE fan-out."""

    def __init__(self) -> None:
        self._tasks: dict[str, asyncio.Task[Any]] = {}
        self._subscribers: dict[str, list[asyncio.Queue[Optional[SSEEvent]]]] = {}

    def _emit(
        self,
        session: ReviewSession,
        event_type: str,
        payload: dict[str, Any],
        agent_id: Optional[str] = None,
    ) -> SSEEvent:
        event = SSEEvent(
            id=f"evt_{uuid.uuid4().hex[:10]}",
            type=event_type,
            timestamp=datetime.now(timezone.utc).isoformat(),
            agent_id=agent_id,
            payload=payload,
        )
        session.events.append(event)
        session_store.save(session)

        for queue in list(self._subscribers.get(session.session_id, [])):
            try:
                queue.put_nowait(event)
            except Exception:
                pass
        return event

    def _close_subscribers(self, session_id: str) -> None:
        for queue in list(self._subscribers.get(session_id, [])):
            try:
                queue.put_nowait(None)
            except Exception:
                pass

    async def _pace(self, multiplier: float = 1.0) -> None:
        settings = get_settings()
        if settings.is_simulation_mode and settings.sim_delay_seconds > 0:
            await asyncio.sleep(settings.sim_delay_seconds * multiplier)

    def start_session(self, session_id: str) -> None:
        """Schedule asynchronous pipeline execution if not already started."""
        existing = self._tasks.get(session_id)
        if existing is not None and not existing.done():
            return
        session = session_store.get(session_id)
        if session is None or session.status in ("completed", "error"):
            return
        task = asyncio.create_task(self._run_pipeline(session_id))
        self._tasks[session_id] = task

    async def wait_for_session(self, session_id: str) -> Optional[ReviewSession]:
        """Await completion of a running session (helper for tests/diagnostics)."""
        task = self._tasks.get(session_id)
        if task is not None:
            await task
        return session_store.get(session_id)

    async def stream_events(self, session_id: str) -> AsyncGenerator[str, None]:
        """Yield SSE frames for a session, replaying past events and streaming live updates."""
        session = session_store.get(session_id)
        if session is None:
            err = SSEEvent(
                id=f"evt_{uuid.uuid4().hex[:10]}",
                type="error",
                timestamp=datetime.now(timezone.utc).isoformat(),
                payload={"message": f"Session '{session_id}' not found."},
            )
            yield format_sse_frame(err)
            return

        # If already finished, replay recorded events cleanly without waiting
        if session.status in ("completed", "error"):
            for evt in list(session.events):
                yield format_sse_frame(evt)
            return

        queue: asyncio.Queue[Optional[SSEEvent]] = asyncio.Queue()
        self._subscribers.setdefault(session_id, []).append(queue)
        sent_ids: set[str] = set()

        try:
            self.start_session(session_id)

            for evt in list(session.events):
                if evt.id not in sent_ids:
                    sent_ids.add(evt.id)
                    yield format_sse_frame(evt)
                    if evt.type in ("review_completed", "error"):
                        return

            while True:
                try:
                    evt = await asyncio.wait_for(queue.get(), timeout=25.0)
                except asyncio.TimeoutError:
                    yield ": keep-alive\n\n"
                    latest = session_store.get(session_id)
                    if latest and latest.status in ("completed", "error"):
                        for missed in list(latest.events):
                            if missed.id not in sent_ids:
                                sent_ids.add(missed.id)
                                yield format_sse_frame(missed)
                        return
                    continue

                if evt is None:
                    return
                if evt.id in sent_ids:
                    continue
                sent_ids.add(evt.id)
                yield format_sse_frame(evt)
                if evt.type in ("review_completed", "error"):
                    return
        finally:
            subs = self._subscribers.get(session_id, [])
            if queue in subs:
                subs.remove(queue)

    def _detect_conflict(
        self,
        claims: list[Claim],
        findings: list[AgentFinding],
    ) -> Optional[tuple[Claim, str, str, str, str]]:
        """Detect highest-contrast claim disagreement across >=2 specialist agents."""
        if not claims or len(findings) < 2:
            return None

        best_candidate: Optional[tuple[int, Claim, str, str, str, str]] = None

        for claim in claims:
            assessments: list[tuple[str, Any]] = []
            for finding in findings:
                for ca in finding.claim_assessments:
                    if ca.claim_id == claim.id:
                        assessments.append((finding.agent_id, ca))
                        break
            if len(assessments) < 2:
                continue

            stances = {ca.stance for _, ca in assessments}
            severities = {ca.severity for _, ca in assessments}
            sev_spread = max(SEVERITY_RANK[s] for s in severities) - min(SEVERITY_RANK[s] for s in severities)

            if len(stances) < 2 and sev_spread < 2:
                continue

            sorted_skeptical = sorted(
                assessments,
                key=lambda item: (
                    STANCE_SKEPTICISM[item[1].stance],
                    SEVERITY_RANK[item[1].severity],
                    1 if item[0] in ("agent_sci", "agent_risk") else 0,
                ),
                reverse=True,
            )
            sorted_supportive = sorted(
                assessments,
                key=lambda item: (
                    STANCE_SKEPTICISM[item[1].stance],
                    SEVERITY_RANK[item[1].severity],
                    0 if item[0] == "agent_inn" else 1,
                ),
            )

            challenger_id, challenger_ca = sorted_skeptical[0]
            defender_id, defender_ca = sorted_supportive[0]
            if challenger_id == defender_id:
                continue

            if "agent_evi" not in (challenger_id, defender_id):
                verifier_id = "agent_evi"
            else:
                remaining = [f.agent_id for f in findings if f.agent_id not in (challenger_id, defender_id)]
                verifier_id = remaining[0] if remaining else "agent_evi"

            contrast_score = (
                (STANCE_SKEPTICISM[challenger_ca.stance] - STANCE_SKEPTICISM[defender_ca.stance]) * 10
                + (SEVERITY_RANK[challenger_ca.severity] - SEVERITY_RANK[defender_ca.severity]) * 5
            )
            reason = (
                f"Conflicting assessments on {claim.id}: {challenger_id} ({challenger_ca.stance}/{challenger_ca.severity}) "
                f"challenges {defender_id} ({defender_ca.stance}/{defender_ca.severity})."
            )
            if best_candidate is None or contrast_score > best_candidate[0]:
                best_candidate = (contrast_score, claim, challenger_id, defender_id, verifier_id, reason)

        if best_candidate is None:
            return None
        _, claim, challenger_id, defender_id, verifier_id, reason = best_candidate
        return claim, challenger_id, defender_id, verifier_id, reason

    def _compute_delta(
        self,
        parent: ReviewSession,
        current: ReviewSession,
        verdict: ChairVerdict,
    ) -> Optional[VersionDelta]:
        if parent.verdict is None:
            return None

        prev = parent.verdict
        prev_dims = prev.dimension_scores.model_dump()
        curr_dims = verdict.dimension_scores.model_dump()
        dim_deltas = {k: curr_dims[k] - prev_dims[k] for k in ("scientific", "evidence", "risk", "innovation")}

        curr_risks_lower = {r.lower() for r in verdict.unresolved_risks}
        resolved_issues = [r for r in prev.unresolved_risks if r.lower() not in curr_risks_lower]
        if not resolved_issues and verdict.readiness_score > prev.readiness_score:
            resolved_issues = [
                f"Addressed {rev.priority} revision: {rev.title}"
                for rev in prev.prioritized_revisions
                if rev.priority in ("P0", "P1")
            ][:3]

        return VersionDelta(
            previous_session_id=parent.session_id,
            previous_version=parent.version,
            current_version=current.version,
            previous_score=prev.readiness_score,
            current_score=verdict.readiness_score,
            score_delta=verdict.readiness_score - prev.readiness_score,
            dimension_deltas=dim_deltas,
            resolved_issues=resolved_issues,
            remaining_issues=list(verdict.unresolved_risks),
        )

    async def _run_pipeline(self, session_id: str) -> None:
        session = session_store.get(session_id)
        if session is None:
            return

        settings = get_settings()
        try:
            session.status = "running"
            session_store.save(session)

            domain = detect_proposal_domain(session.title, session.content)
            thoughts_map = DOMAIN_THOUGHTS.get(domain, DOMAIN_THOUGHTS["general"])

            # 1. Session Started & Document Ingestion
            self._emit(
                session,
                "session_started",
                {
                    "session_id": session.session_id,
                    "version": session.version,
                    "title": session.title,
                    "mode": settings.mode,
                    "parent_session_id": session.parent_session_id,
                },
                agent_id="orchestrator",
            )
            await self._pace(0.6)

            self._emit(
                session,
                "ingestion_started",
                {
                    "char_count": len(session.content),
                    "message": "Parsing proposal and extracting core claims, methodology, and hidden assumptions...",
                },
                agent_id="orchestrator",
            )
            await self._pace(0.9)

            extracted = await gemini_client.extract_proposal(session.title, session.content)
            session.extracted = extracted
            session_store.save(session)

            self._emit(
                session,
                "extraction_completed",
                extracted.model_dump(mode="json"),
                agent_id="orchestrator",
            )
            await self._pace(0.7)

            # 2. Concurrent Specialist Agent Evaluation
            async def _run_agent(
                idx: int,
                agent_id: str,
                agent_name: str,
                dimension: str,
                thought_text: str,
            ) -> AgentFinding:
                await self._pace(0.25 * idx)
                self._emit(
                    session,
                    "agent_started",
                    {
                        "agent_id": agent_id,
                        "agent_name": agent_name,
                        "dimension": dimension,
                        "status": "evaluating",
                    },
                    agent_id=agent_id,
                )
                await self._pace(0.75)

                self._emit(
                    session,
                    "agent_thinking",
                    {
                        "agent_id": agent_id,
                        "agent_name": agent_name,
                        "thought": thought_text,
                    },
                    agent_id=agent_id,
                )
                await self._pace(0.95)

                finding = await gemini_client.evaluate_specialist(
                    agent_id=agent_id,
                    title=session.title,
                    content=session.content,
                    extracted=extracted,
                )
                self._emit(
                    session,
                    "agent_completed",
                    finding.model_dump(mode="json"),
                    agent_id=agent_id,
                )
                return finding

            findings = list(
                await asyncio.gather(
                    *[
                        _run_agent(idx, aid, name, dim, thoughts_map[aid])
                        for idx, (aid, name, dim) in enumerate(SPECIALIST_AGENTS)
                    ]
                )
            )
            session.findings = findings
            session_store.save(session)
            await self._pace(0.8)

            # 3. Conflict Detection & Adversarial Debate Engine (up to 3 rounds)
            conflict = self._detect_conflict(extracted.claims, findings)
            if conflict is not None:
                claim, challenger_id, defender_id, verifier_id, reason = conflict
                participating = list(dict.fromkeys([challenger_id, defender_id, verifier_id]))
                self._emit(
                    session,
                    "debate_triggered",
                    {
                        "claim_id": claim.id,
                        "claim_text": claim.text,
                        "participating_agents": participating,
                        "challenger": challenger_id,
                        "defender": defender_id,
                        "verifier": verifier_id,
                        "reason": reason,
                        "max_rounds": 3,
                    },
                    agent_id="debate_arena",
                )
                await self._pace(0.9)

                turns, resolution, consensus_stance = await gemini_client.generate_debate_turns(
                    claim=claim,
                    findings=findings,
                    challenger_id=challenger_id,
                    defender_id=defender_id,
                    verifier_id=verifier_id,
                    title=session.title,
                    content=session.content,
                )

                for turn in turns:
                    session.debates.append(turn)
                    session_store.save(session)
                    self._emit(
                        session,
                        "debate_turn",
                        turn.model_dump(mode="json"),
                        agent_id=turn.from_agent,
                    )
                    await self._pace(1.1)

                self._emit(
                    session,
                    "debate_resolved",
                    {
                        "claim_id": claim.id,
                        "rounds_completed": len(turns),
                        "resolution": resolution,
                        "consensus_stance": consensus_stance,
                        "participating_agents": participating,
                    },
                    agent_id="debate_arena",
                )
                await self._pace(0.8)

            # 4. Review Chair Synthesis
            self._emit(
                session,
                "chair_started",
                {
                    "agent_id": "agent_chair",
                    "agent_name": "Review Chair",
                    "status": "synthesizing",
                    "message": "Weighing all four critiques and debate consensus to score readiness...",
                },
                agent_id="agent_chair",
            )
            await self._pace(1.0)

            verdict = await gemini_client.synthesize_chair_verdict(
                title=session.title,
                content=session.content,
                extracted=extracted,
                findings=findings,
                debates=session.debates,
            )
            session.verdict = verdict
            session_store.save(session)

            self._emit(
                session,
                "chair_completed",
                verdict.model_dump(mode="json"),
                agent_id="agent_chair",
            )
            await self._pace(0.6)

            # 5. Before-and-After Delta Calculation (if parent_session_id provided)
            if session.parent_session_id:
                parent = session_store.get(session.parent_session_id)
                if parent is not None and parent.verdict is not None:
                    delta = self._compute_delta(parent, session, verdict)
                    if delta is not None:
                        session.delta = delta
                        session_store.save(session)
                        self._emit(
                            session,
                            "delta_computed",
                            delta.model_dump(mode="json"),
                            agent_id="agent_chair",
                        )
                        await self._pace(0.5)

            # 6. Complete Session
            session.status = "completed"
            session_store.save(session)
            self._emit(
                session,
                "review_completed",
                {
                    "session_id": session.session_id,
                    "version": session.version,
                    "status": "completed",
                    "readiness_score": verdict.readiness_score,
                    "debate_turns": len(session.debates),
                    "has_delta": session.delta is not None,
                },
                agent_id="agent_chair",
            )
        except Exception as exc:
            logger.exception("Review pipeline failed for session %s", session_id)
            session.status = "error"
            session_store.save(session)
            self._emit(
                session,
                "error",
                {"message": f"Review pipeline error: {exc}"},
                agent_id="orchestrator",
            )
        finally:
            self._close_subscribers(session_id)


orchestrator = ReviewOrchestrator()
