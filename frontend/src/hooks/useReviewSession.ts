import { useCallback, useEffect, useRef, useState } from 'react';
import {
  createReview,
  exportProposal,
  fetchHealth,
  fetchReview,
  fetchReviews,
  fetchSamples,
  subscribeReviewStream,
  uploadProposal,
} from '../api/client';
import { normalizeAgentId, SPECIALIST_IDS } from '../constants/agents';
import type {
  ActiveDebateEdge,
  AgentFinding,
  AgentNodeId,
  ChairVerdict,
  DebateTurn,
  ExportFormat,
  ExtractedProposal,
  HealthStatus,
  InspectorTab,
  NodeRuntimeInfo,
  PrioritizedRevision,
  ReviewEvent,
  ReviewSession,
  SampleProposal,
  VersionDelta,
} from '../types/review';

function createInitialNodeStates(): Record<AgentNodeId, NodeRuntimeInfo> {
  return {
    orchestrator: { state: 'idle', subtitle: 'Awaiting proposal' },
    agent_sci: { state: 'idle', subtitle: 'Standby' },
    agent_evi: { state: 'idle', subtitle: 'Standby · Search ready' },
    agent_risk: { state: 'idle', subtitle: 'Standby' },
    agent_inn: { state: 'idle', subtitle: 'Standby' },
    debate_arena: { state: 'idle', subtitle: 'Monitors cross-agent conflicts' },
    agent_chair: { state: 'idle', subtitle: 'Awaiting specialist consensus' },
  };
}

function hydrateNodesFromSession(session: ReviewSession): {
  nodes: Record<AgentNodeId, NodeRuntimeInfo>;
  activeEdges: string[];
  debateEdges: ActiveDebateEdge[];
} {
  const nodes = createInitialNodeStates();
  const activeEdges: string[] = [];
  const debateEdges: ActiveDebateEdge[] = [];

  if (session.extracted) {
    nodes.orchestrator = {
      state: 'complete',
      subtitle: `${session.extracted.claims?.length ?? 0} claims · ${session.extracted.assumptions?.length ?? 0} assumptions`,
    };
  }

  for (const f of session.findings || []) {
    const id = normalizeAgentId(f.agent_id);
    if (id) {
      nodes[id] = {
        state: 'complete',
        subtitle: f.summary.slice(0, 64) + (f.summary.length > 64 ? '…' : ''),
        score: f.score,
        severity: f.severity,
      };
    }
  }

  if (session.debates && session.debates.length > 0) {
    const maxRound = Math.max(...session.debates.map((d) => d.round || 1));
    const latest = session.debates[session.debates.length - 1];
    nodes.debate_arena = {
      state: 'complete',
      round: maxRound,
      maxRounds: 3,
      conflictClaim: latest.claim_id,
      resolved: true,
      subtitle: `${session.debates.length} turns resolved across ${maxRound} rounds`,
    };
    const seenPairs = new Set<string>();
    for (const turn of session.debates) {
      const from = normalizeAgentId(turn.from_agent);
      const to = normalizeAgentId(turn.to_agent);
      if (from && to && from !== to) {
        const key = `${from}-${to}-${turn.round}`;
        if (!seenPairs.has(key)) {
          seenPairs.add(key);
          debateEdges.push({
            id: `debate-${key}`,
            source: from,
            target: to,
            label: String(turn.stance || 'DEBATE').toUpperCase(),
            stance: turn.stance,
            round: turn.round,
            claimId: turn.claim_id,
          });
        }
      }
    }
  }

  if (session.verdict) {
    nodes.agent_chair = {
      state: 'complete',
      score: session.verdict.readiness_score,
      subtitle: `Readiness ${session.verdict.readiness_score}/100 · ${session.verdict.prioritized_revisions?.length ?? 0} revisions`,
    };
  }

  return { nodes, activeEdges, debateEdges };
}

export function useReviewSession() {
  const [health, setHealth] = useState<HealthStatus | null>(null);
  const [samples, setSamples] = useState<SampleProposal[]>([]);
  const [activeSampleId, setActiveSampleId] = useState<string | null>(null);

  // Proposal editor state
  const [title, setTitle] = useState('');
  const [content, setContent] = useState('');
  const [isDirtySinceRun, setIsDirtySinceRun] = useState(false);
  const [appliedRevisionIds, setAppliedRevisionIds] = useState<string[]>([]);
  const [uploading, setUploading] = useState(false);
  const [uploadNotice, setUploadNotice] = useState<string | null>(null);
  const [exportingFormat, setExportingFormat] = useState<ExportFormat | null>(null);

  // Sessions & lineage
  const [sessions, setSessions] = useState<ReviewSession[]>([]);
  const [activeSessionId, setActiveSessionId] = useState<string | null>(null);
  const [activeVersion, setActiveVersion] = useState<number>(1);
  const [parentSessionId, setParentSessionId] = useState<string | null>(null);

  // Live pipeline state
  const [isRunning, setIsRunning] = useState(false);
  const [pipelineStage, setPipelineStage] = useState<string>('Ready');
  const [error, setError] = useState<string | null>(null);

  const [nodeStates, setNodeStates] = useState<Record<AgentNodeId, NodeRuntimeInfo>>(
    createInitialNodeStates
  );
  const [activeEdgeIds, setActiveEdgeIds] = useState<string[]>([]);
  const [debateEdges, setDebateEdges] = useState<ActiveDebateEdge[]>([]);

  const [events, setEvents] = useState<ReviewEvent[]>([]);
  const [extracted, setExtracted] = useState<ExtractedProposal | null>(null);
  const [findings, setFindings] = useState<AgentFinding[]>([]);
  const [debates, setDebates] = useState<DebateTurn[]>([]);
  const [verdict, setVerdict] = useState<ChairVerdict | null>(null);
  const [delta, setDelta] = useState<VersionDelta | null>(null);

  // UI selection & audio
  const [selectedNodeId, setSelectedNodeId] = useState<AgentNodeId | null>(null);
  const [activeTab, setActiveTab] = useState<InspectorTab>('feed');
  const [audioEnabled, setAudioEnabled] = useState(false);
  const [speakingAgentId, setSpeakingAgentId] = useState<AgentNodeId | null>(null);
  const [speakingText, setSpeakingText] = useState<string | null>(null);

  const unsubRef = useRef<(() => void) | null>(null);
  const lastRunContentRef = useRef<string>('');

  // Load health, samples, and existing sessions on mount
  useEffect(() => {
    let mounted = true;
    (async () => {
      try {
        const [h, sList, existing] = await Promise.all([
          fetchHealth().catch(() => null),
          fetchSamples().catch(() => []),
          fetchReviews().catch(() => []),
        ]);
        if (!mounted) return;
        if (h) setHealth(h);
        if (sList.length > 0) {
          setSamples(sList);
          setActiveSampleId(sList[0].id);
          setTitle(sList[0].title);
          setContent(sList[0].content);
        }
        if (existing.length > 0) {
          setSessions(existing);
        }
      } catch {
        // Backend may still be warming up
      }
    })();

    return () => {
      mounted = false;
      unsubRef.current?.();
    };
  }, []);

  const updateTitle = useCallback(
    (val: string) => {
      setTitle(val);
      if (activeSampleId) {
        const activeSample = samples.find((s) => s.id === activeSampleId);
        if (activeSample && val.trim() !== activeSample.title.trim()) {
          setActiveSampleId(null);
        }
      }
    },
    [activeSampleId, samples]
  );

  const updateContent = useCallback(
    (val: string) => {
      setContent(val);
      if (lastRunContentRef.current && val.trim() !== lastRunContentRef.current.trim()) {
        setIsDirtySinceRun(true);
      }
      if (activeSampleId) {
        const activeSample = samples.find((s) => s.id === activeSampleId);
        if (activeSample) {
          const prefix = activeSample.content.trim().slice(0, 60);
          const revPrefix = activeSample.revised_content.trim().slice(0, 60);
          const trimmed = val.trim();
          if (
            trimmed.length > 0 &&
            !trimmed.startsWith(prefix) &&
            !trimmed.startsWith(revPrefix)
          ) {
            setActiveSampleId(null);
          }
        }
      }
    },
    [activeSampleId, samples]
  );

  const loadSample = useCallback(
    (sampleId: string, useRevised = false) => {
      const sample = samples.find((s) => s.id === sampleId);
      if (!sample) return;
      setActiveSampleId(sample.id);
      setTitle(sample.title);
      setContent(useRevised ? sample.revised_content : sample.content);
      setError(null);
      setUploadNotice(null);

      if (useRevised && activeSessionId) {
        // Keep activeSessionId as parent so user can immediately compute Before/After Delta!
        setParentSessionId(activeSessionId);
        setIsDirtySinceRun(true);
      } else {
        // Fresh sample draft
        setParentSessionId(null);
        setAppliedRevisionIds([]);
        setIsDirtySinceRun(false);
      }
    },
    [samples, activeSessionId]
  );

  const handleFileUpload = useCallback(async (file: File) => {
    setUploading(true);
    setError(null);
    setUploadNotice(null);
    try {
      const res = await uploadProposal(file);
      const cleanedFilename = res.filename
        .replace(/\.[^/.]+$/, '')
        .replace(/[_-]+/g, ' ')
        .trim();
      const resolvedTitle = (res.title && res.title.trim()) || cleanedFilename || 'Uploaded Proposal';
      setTitle(resolvedTitle);
      setContent(res.content);
      setActiveSampleId(null);
      setActiveSessionId(null);
      setParentSessionId(null);
      setActiveVersion(1);
      setExtracted(null);
      setFindings([]);
      setDebates([]);
      setVerdict(null);
      setDelta(null);
      setEvents([]);
      setDebateEdges([]);
      setActiveEdgeIds([]);
      setSpeakingAgentId(null);
      setSpeakingText(null);
      setNodeStates(createInitialNodeStates());
      setPipelineStage('Uploaded draft ready — launch review panel');
      setAppliedRevisionIds([]);
      lastRunContentRef.current = '';
      setIsDirtySinceRun(false);
      const count = typeof res.char_count === 'number' ? res.char_count : res.content.length;
      setUploadNotice(`Uploaded ${res.filename} · ${count.toLocaleString()} chars loaded`);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'File upload failed');
    } finally {
      setUploading(false);
    }
  }, []);

  const handleStreamEvent = useCallback((evt: ReviewEvent) => {
    setEvents((prev) => [...prev, evt]);
    const payload = evt.payload || {};

    switch (evt.type) {
      case 'session_started': {
        setPipelineStage('Session initialized');
        setNodeStates((prev) => ({
          ...prev,
          orchestrator: { state: 'active', subtitle: 'Initializing multi-agent panel…' },
        }));
        break;
      }

      case 'ingestion_started': {
        setPipelineStage('Parsing proposal & extracting claims');
        setNodeStates((prev) => ({
          ...prev,
          orchestrator: { state: 'active', subtitle: 'Extracting claims, methodology & assumptions…' },
        }));
        break;
      }

      case 'extraction_completed': {
        const ext = (payload.extracted || payload) as ExtractedProposal;
        if (ext && (ext.claims || ext.methodology || ext.assumptions)) {
          setExtracted(ext);
        }
        const claimCount = ext?.claims?.length ?? (payload.claim_count as number) ?? 0;
        const assumptionCount = ext?.assumptions?.length ?? 0;
        setPipelineStage(`Extracted ${claimCount} claims · Dispatching 4 specialist reviewers`);
        setNodeStates((prev) => ({
          ...prev,
          orchestrator: {
            state: 'complete',
            subtitle: `${claimCount} claims · ${assumptionCount} assumptions`,
          },
        }));
        setActiveEdgeIds(SPECIALIST_IDS.map((id) => `orchestrator->${id}`));
        break;
      }

      case 'agent_started': {
        const id = normalizeAgentId(evt.agent_id || (payload.agent_id as string));
        if (id) {
          setPipelineStage('Parallel specialist evaluation in progress');
          setNodeStates((prev) => ({
            ...prev,
            [id]: {
              ...prev[id],
              state: 'active',
              subtitle: (payload.message as string) || 'Analyzing claims & evidence…',
            },
          }));
        }
        break;
      }

      case 'agent_thinking': {
        const id = normalizeAgentId(evt.agent_id || (payload.agent_id as string));
        const thought =
          (payload.thought as string) ||
          (payload.message as string) ||
          (payload.status as string) ||
          'Evaluating proposal…';
        if (id) {
          setNodeStates((prev) => ({
            ...prev,
            [id]: {
              ...prev[id],
              state: prev[id].state === 'debating' ? 'debating' : 'active',
              subtitle: thought,
            },
          }));
        }
        break;
      }

      case 'agent_completed': {
        const finding = (payload.finding || payload) as AgentFinding;
        const id = normalizeAgentId(evt.agent_id || finding?.agent_id);
        if (finding && finding.agent_id) {
          setFindings((prev) => {
            const next = prev.filter((f) => f.agent_id !== finding.agent_id);
            return [...next, finding];
          });
        }
        if (id) {
          setNodeStates((prev) => ({
            ...prev,
            [id]: {
              ...prev[id],
              state: 'complete',
              score: typeof finding?.score === 'number' ? finding.score : prev[id].score,
              severity: finding?.severity || prev[id].severity,
              subtitle: finding?.summary
                ? finding.summary.slice(0, 58) + (finding.summary.length > 58 ? '…' : '')
                : 'Evaluation complete',
            },
          }));
        }
        break;
      }

      case 'debate_triggered': {
        const claimId = (payload.claim_id as string) || 'C1';
        const reason = (payload.reason as string) || (payload.conflict as string) || 'Cross-agent disagreement detected';
        const participantsRaw =
          (payload.participating_agents as string[]) ||
          (payload.participants as string[]) ||
          [];
        const participants = participantsRaw
          .map((p) => normalizeAgentId(p))
          .filter((p): p is AgentNodeId => Boolean(p));

        setPipelineStage(`Adversarial debate triggered on ${claimId}`);
        setNodeStates((prev) => {
          const next = { ...prev };
          next.debate_arena = {
            state: 'debating',
            round: 1,
            maxRounds: (payload.max_rounds as number) || 3,
            conflictClaim: claimId,
            resolved: false,
            subtitle: reason,
          };
          for (const p of participants) {
            next[p] = {
              ...next[p],
              state: 'debating',
              subtitle: `Debating ${claimId}…`,
            };
          }
          return next;
        });

        const edgesToArena =
          participants.length > 0
            ? participants.map((p) => `${p}->debate_arena`)
            : SPECIALIST_IDS.map((p) => `${p}->debate_arena`);
        setActiveEdgeIds(edgesToArena);
        break;
      }

      case 'debate_turn': {
        const turn = (payload.turn || payload) as DebateTurn;
        if (turn && turn.message) {
          setDebates((prev) => {
            if (turn.turn_id && prev.some((t) => t.turn_id === turn.turn_id)) return prev;
            return [...prev, turn];
          });
        }

        const from = normalizeAgentId(turn?.from_agent || evt.agent_id);
        const to = normalizeAgentId(turn?.to_agent);
        const round = turn?.round || 1;
        const stance = String(turn?.stance || 'challenge').toUpperCase();
        const claimId = turn?.claim_id || 'C1';

        setPipelineStage(`Adversarial Debate · Round ${round}/3 (${stance})`);

        setNodeStates((prev) => {
          const next = { ...prev };
          next.debate_arena = {
            ...next.debate_arena,
            state: 'debating',
            round,
            maxRounds: 3,
            conflictClaim: claimId,
            subtitle: `Round ${round}/3 · ${stance} on ${claimId}`,
          };
          if (from) {
            next[from] = {
              ...next[from],
              state: 'debating',
              subtitle: `${stance} → ${to ? to.replace('agent_', '').toUpperCase() : 'Panel'}`,
            };
          }
          if (to) {
            next[to] = {
              ...next[to],
              state: 'debating',
              subtitle: `Responding to ${stance.toLowerCase()}…`,
            };
          }
          return next;
        });

        if (from && to && from !== to) {
          setDebateEdges((prev) => {
            const edgeId = `debate-${from}-${to}-${round}`;
            const filtered = prev.filter((e) => e.id !== edgeId);
            return [
              ...filtered,
              {
                id: edgeId,
                source: from,
                target: to,
                label: stance,
                stance: turn.stance,
                round,
                claimId,
              },
            ];
          });
        }
        break;
      }

      case 'debate_resolved': {
        const resolution =
          (payload.resolution as string) ||
          (payload.summary as string) ||
          'Adversarial debate converged for Chair review';
        const rounds =
          (payload.rounds_completed as number) || (payload.rounds as number) || 3;
        setPipelineStage('Debate resolved · Escalating to Review Chair');
        setNodeStates((prev) => {
          const next = { ...prev };
          for (const id of SPECIALIST_IDS) {
            if (next[id].state === 'debating') {
              next[id] = { ...next[id], state: 'complete' };
            }
          }
          next.debate_arena = {
            ...next.debate_arena,
            state: 'complete',
            round: rounds,
            maxRounds: 3,
            resolved: true,
            subtitle: resolution.slice(0, 62) + (resolution.length > 62 ? '…' : ''),
          };
          return next;
        });
        setActiveEdgeIds(['debate_arena->agent_chair']);
        break;
      }

      case 'chair_started': {
        setPipelineStage('Review Chair synthesizing consensus & readiness score');
        setNodeStates((prev) => ({
          ...prev,
          agent_chair: {
            state: 'active',
            subtitle: (payload.message as string) || 'Synthesizing findings & debate consensus…',
          },
        }));
        setActiveEdgeIds(['debate_arena->agent_chair']);
        break;
      }

      case 'chair_completed': {
        const v = (payload.verdict || payload) as ChairVerdict;
        if (v && typeof v.readiness_score === 'number') {
          setVerdict(v);
          setNodeStates((prev) => ({
            ...prev,
            agent_chair: {
              state: 'complete',
              score: v.readiness_score,
              subtitle: `Readiness ${v.readiness_score}/100 · ${v.prioritized_revisions?.length ?? 0} revisions`,
            },
          }));
          setPipelineStage(`Chair Verdict Ready · ${v.readiness_score}/100`);
        }
        break;
      }

      case 'delta_computed': {
        const d = (payload.delta || payload) as VersionDelta;
        if (d && typeof d.score_delta === 'number') {
          setDelta(d);
          const sign = d.score_delta >= 0 ? '+' : '';
          setPipelineStage(`Delta Computed · ${d.previous_score} → ${d.current_score} (${sign}${d.score_delta})`);
        }
        break;
      }

      case 'review_completed': {
        setIsRunning(false);
        setActiveEdgeIds([]);
        setPipelineStage('Review panel complete');
        break;
      }

      case 'error': {
        setIsRunning(false);
        setActiveEdgeIds([]);
        setError(String(payload.message || payload.error || 'Pipeline encountered an error'));
        setPipelineStage('Error');
        break;
      }
    }
  }, []);

  const launchReview = useCallback(
    async (forceNewLineage = false) => {
      if (!content.trim()) {
        setError('Please enter or upload a research proposal before launching the review panel.');
        return;
      }

      unsubRef.current?.();
      setError(null);
      setIsRunning(true);
      setEvents([]);
      setExtracted(null);
      setFindings([]);
      setDebates([]);
      setVerdict(null);
      setDelta(null);
      setDebateEdges([]);
      setActiveEdgeIds([]);
      setSpeakingAgentId(null);
      setSpeakingText(null);
      setAppliedRevisionIds([]);
      setNodeStates(createInitialNodeStates());
      setPipelineStage('Submitting proposal…');
      setActiveTab('feed');

      const useParent = !forceNewLineage && parentSessionId ? parentSessionId : null;

      try {
        const created = await createReview({
          title: title.trim() || 'Untitled Research Proposal',
          content: content.trim(),
          parent_session_id: useParent,
          enable_audio: audioEnabled,
        });

        setActiveSessionId(created.session_id);
        setActiveVersion(created.version);
        setParentSessionId(created.session_id);
        lastRunContentRef.current = content.trim();
        setIsDirtySinceRun(false);

        const unsub = subscribeReviewStream(created.session_id, {
          onEvent: handleStreamEvent,
          onComplete: async () => {
            setIsRunning(false);
            setActiveEdgeIds([]);
            try {
              const full = await fetchReview(created.session_id);
              setExtracted(full.extracted ?? null);
              setFindings(full.findings ?? []);
              setDebates(full.debates ?? []);
              setVerdict(full.verdict ?? null);
              setDelta(full.delta ?? null);
              const hydrated = hydrateNodesFromSession(full);
              setNodeStates(hydrated.nodes);
              if (hydrated.debateEdges.length > 0) {
                setDebateEdges(hydrated.debateEdges);
              }
              setSessions((prev) => {
                const filtered = prev.filter((s) => s.session_id !== full.session_id);
                return [...filtered, full];
              });
              if (full.delta) {
                setActiveTab('delta');
              } else if (full.verdict) {
                setActiveTab('verdict');
              }
            } catch {
              // Keep streamed state if final fetch fails
            }
          },
          onError: (errMsg) => {
            setIsRunning(false);
            setError(errMsg);
            setPipelineStage('Stream interrupted');
          },
        });
        unsubRef.current = unsub;
      } catch (err) {
        setIsRunning(false);
        setError(err instanceof Error ? err.message : 'Failed to start review session');
        setPipelineStage('Failed');
      }
    },
    [content, title, parentSessionId, audioEnabled, handleStreamEvent]
  );

  const selectSessionVersion = useCallback(
    async (sessionId: string) => {
      if (isRunning) return;
      const local = sessions.find((s) => s.session_id === sessionId);
      let target = local;
      try {
        target = await fetchReview(sessionId);
      } catch {
        // Use cached session if offline
      }
      if (!target) return;

      setActiveSessionId(target.session_id);
      setActiveVersion(target.version);
      setParentSessionId(target.session_id);
      const matchedSample = samples.find((s) => s.title.trim() === target!.title.trim());
      setActiveSampleId(matchedSample ? matchedSample.id : null);
      setTitle(target.title);
      setContent(target.content);
      lastRunContentRef.current = target.content;
      setIsDirtySinceRun(false);
      setExtracted(target.extracted ?? null);
      setFindings(target.findings ?? []);
      setDebates(target.debates ?? []);
      setVerdict(target.verdict ?? null);
      setDelta(target.delta ?? null);
      setEvents(target.events ?? []);

      const hydrated = hydrateNodesFromSession(target);
      setNodeStates(hydrated.nodes);
      setActiveEdgeIds([]);
      setDebateEdges(hydrated.debateEdges);
      setPipelineStage(
        target.verdict ? `Loaded v${target.version} · ${target.verdict.readiness_score}/100` : `Loaded v${target.version}`
      );
    },
    [isRunning, sessions, samples]
  );

  const applyRevisionToEditor = useCallback((revision: PrioritizedRevision) => {
    const header = revision.target_section
      ? `\n\n### Revision (${revision.priority} · ${revision.target_section}): ${revision.title}\n`
      : `\n\n### Revision (${revision.priority}): ${revision.title}\n`;
    const snippet = revision.suggested_edit.trim();
    setContent((prev) => {
      if (prev.includes(snippet)) return prev;
      return `${prev.trimEnd()}${header}${snippet}\n`;
    });
    setIsDirtySinceRun(true);
    setAppliedRevisionIds((prev) => (prev.includes(revision.id) ? prev : [...prev, revision.id]));
  }, []);

  const applyAllRevisionsToEditor = useCallback((revisions: PrioritizedRevision[]) => {
    if (!revisions.length) return;
    setContent((prev) => {
      let next = prev.trimEnd();
      for (const rev of revisions) {
        const snippet = rev.suggested_edit.trim();
        if (!snippet || next.includes(snippet)) continue;
        const header = rev.target_section
          ? `\n\n### Revision (${rev.priority} · ${rev.target_section}): ${rev.title}\n`
          : `\n\n### Revision (${rev.priority}): ${rev.title}\n`;
        next = `${next}${header}${snippet}\n`;
      }
      return next;
    });
    setIsDirtySinceRun(true);
    setAppliedRevisionIds((prev) => {
      const merged = new Set(prev);
      for (const r of revisions) merged.add(r.id);
      return Array.from(merged);
    });
  }, []);

  const loadImprovedRevision = useCallback(() => {
    setError(null);

    // Case 1: Active built-in sample -> load ONLY that sample's revised_content (never fall back to samples[0])
    if (activeSampleId !== null) {
      const matchedSample = samples.find((s) => s.id === activeSampleId);
      if (!matchedSample) return;

      setTitle(matchedSample.title);
      setContent(matchedSample.revised_content);
      const nextParent = activeSessionId ?? parentSessionId;
      if (nextParent) {
        setParentSessionId(nextParent);
      }
      setIsDirtySinceRun(true);
      setUploadNotice(
        `Loaded improved revision for "${matchedSample.title}" — click Re-evaluate Revision to compute score delta`
      );
      return;
    }

    // Case 2: Uploaded PDF/DOCX or custom working draft -> preserve exact title & content and apply Chair revisions
    if (!verdict || !verdict.prioritized_revisions || verdict.prioritized_revisions.length === 0) {
      // Never overwrite user's uploaded/custom draft with any sample
      return;
    }

    const revisions = verdict.prioritized_revisions;
    const unapplied = revisions.filter((r) => !appliedRevisionIds.includes(r.id));
    applyAllRevisionsToEditor(revisions);

    const nextParent = activeSessionId ?? parentSessionId;
    if (nextParent) {
      setParentSessionId(nextParent);
    }

    if (unapplied.length > 0) {
      setUploadNotice(
        `Applied ${unapplied.length} Review Chair revision${unapplied.length === 1 ? '' : 's'} to your current draft — click Re-evaluate Revision to measure score improvement`
      );
    } else {
      setUploadNotice(
        `All ${revisions.length} Review Chair revisions are applied to your draft — click Re-evaluate Revision to measure score improvement`
      );
    }
  }, [
    activeSampleId,
    samples,
    activeSessionId,
    parentSessionId,
    verdict,
    appliedRevisionIds,
    applyAllRevisionsToEditor,
  ]);

  const handleExportProposal = useCallback(
    async (format: ExportFormat, includeReviewAppendix = true) => {
      if (!content.trim()) {
        setError('There is no proposal content to export yet.');
        return;
      }
      setExportingFormat(format);
      setError(null);
      try {
        await exportProposal({
          title: title.trim() || 'ReviewX Proposal',
          content,
          format,
          session_id: activeSessionId,
          include_review_appendix: includeReviewAppendix,
        });
      } catch (err) {
        setError(err instanceof Error ? err.message : `Failed to export .${format} proposal`);
      } finally {
        setExportingFormat(null);
      }
    },
    [content, title, activeSessionId]
  );

  const appendVoiceRevision = useCallback((text: string) => {
    const clean = text.trim();
    if (!clean) return;
    setContent((prev) => `${prev.trimEnd()}\n\n### Voice Revision Note\n${clean}\n`);
    setIsDirtySinceRun(true);
  }, []);

  const selectNode = useCallback((nodeId: AgentNodeId) => {
    setSelectedNodeId(nodeId);
    if (nodeId === 'orchestrator') {
      setActiveTab('claims');
    } else if (nodeId === 'debate_arena') {
      setActiveTab('feed');
    } else if (nodeId === 'agent_chair') {
      setActiveTab('verdict');
    } else {
      setActiveTab('agent');
    }
  }, []);

  const isReevaluationMode = Boolean(parentSessionId && (isDirtySinceRun || appliedRevisionIds.length > 0));
  const hasVerdictRevisions = Boolean(verdict && verdict.prioritized_revisions && verdict.prioritized_revisions.length > 0);
  const allRevisionsApplied = Boolean(
    hasVerdictRevisions && verdict!.prioritized_revisions.every((r) => appliedRevisionIds.includes(r.id))
  );

  return {
    health,
    samples,
    activeSampleId,
    title,
    content,
    updateTitle,
    updateContent,
    loadSample,
    loadImprovedRevision,
    hasVerdictRevisions,
    allRevisionsApplied,
    handleFileUpload,
    uploading,
    uploadNotice,
    setUploadNotice,
    exportingFormat,
    handleExportProposal,
    sessions,
    activeSessionId,
    activeVersion,
    parentSessionId,
    isReevaluationMode,
    isRunning,
    pipelineStage,
    error,
    setError,
    nodeStates,
    activeEdgeIds,
    debateEdges,
    events,
    extracted,
    findings,
    debates,
    verdict,
    delta,
    selectedNodeId,
    selectNode,
    activeTab,
    setActiveTab,
    audioEnabled,
    setAudioEnabled,
    speakingAgentId,
    setSpeakingAgentId,
    speakingText,
    setSpeakingText,
    appliedRevisionIds,
    launchReview,
    selectSessionVersion,
    applyRevisionToEditor,
    applyAllRevisionsToEditor,
    appendVoiceRevision,
  };
}
