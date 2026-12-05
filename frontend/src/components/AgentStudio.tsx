import React, { useMemo } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import {
  Activity,
  Award,
  CheckCircle2,
  Send,
  Sparkles,
  Swords,
  TrendingUp,
  Volume2,
} from 'lucide-react';
import {
  AGENT_META,
  normalizeAgentId,
  scoreColorClass,
  SEVERITY_STYLES,
  SPECIALIST_IDS,
} from '../constants/agents';
import type {
  ActiveDebateEdge,
  AgentFinding,
  AgentNodeId,
  ChairVerdict,
  DebateTurn,
  ExtractedProposal,
  NodeRuntimeInfo,
  VersionDelta,
} from '../types/review';
import { CuteAgentAvatar } from './avatars/CuteAgentAvatar';

interface AgentStudioProps {
  title: string;
  nodeStates: Record<AgentNodeId, NodeRuntimeInfo>;
  activeEdgeIds: string[];
  debateEdges: ActiveDebateEdge[];
  extracted: ExtractedProposal | null;
  findings: AgentFinding[];
  debates: DebateTurn[];
  verdict: ChairVerdict | null;
  delta: VersionDelta | null;
  selectedNodeId: AgentNodeId | null;
  speakingAgentId: AgentNodeId | null;
  speakingText: string | null;
  pipelineStage: string;
  isRunning: boolean;
  onSelectNode: (nodeId: AgentNodeId) => void;
}

type StudioAgentId = Exclude<AgentNodeId, 'debate_arena'>;

interface StationLayout {
  id: StudioAgentId;
  x: number; // percent 0..100
  y: number; // percent 0..100
  bubbleAlign: 'left' | 'right' | 'center-below' | 'center-above';
}

const STATIONS: StationLayout[] = [
  { id: 'orchestrator', x: 50, y: 15, bubbleAlign: 'center-below' },
  { id: 'agent_sci', x: 15, y: 37, bubbleAlign: 'right' },
  { id: 'agent_evi', x: 85, y: 37, bubbleAlign: 'left' },
  { id: 'agent_risk', x: 15, y: 71, bubbleAlign: 'right' },
  { id: 'agent_inn', x: 85, y: 71, bubbleAlign: 'left' },
  { id: 'agent_chair', x: 50, y: 86, bubbleAlign: 'center-above' },
];

const STATION_MAP: Record<StudioAgentId, StationLayout> = STATIONS.reduce(
  (acc, s) => {
    acc[s.id] = s;
    return acc;
  },
  {} as Record<StudioAgentId, StationLayout>
);

function stanceStyle(stance?: string) {
  const s = (stance || '').toLowerCase();
  if (s === 'challenge') {
    return {
      color: '#F43F5E',
      badge: 'bg-rose-500/25 text-rose-200 border-rose-400/70',
      label: 'CHALLENGE!',
    };
  }
  if (s === 'counter') {
    return {
      color: '#F59E0B',
      badge: 'bg-amber-500/25 text-amber-200 border-amber-400/70',
      label: 'COUNTER!',
    };
  }
  if (s === 'verify') {
    return {
      color: '#10B981',
      badge: 'bg-emerald-500/25 text-emerald-200 border-emerald-400/70',
      label: 'VERIFY!',
    };
  }
  return {
    color: '#6366F1',
    badge: 'bg-indigo-500/25 text-indigo-200 border-indigo-400/70',
    label: 'SYNC',
  };
}

function buildCurvedPath(x1: number, y1: number, x2: number, y2: number, bend = 0.16): string {
  const sx = x1 * 10;
  const sy = y1 * 6.8;
  const tx = x2 * 10;
  const ty = y2 * 6.8;
  const mx = (sx + tx) / 2;
  const my = (sy + ty) / 2;
  const dx = tx - sx;
  const dy = ty - sy;
  const cx = mx - dy * bend;
  const cy = my + dx * bend;
  return `M ${sx} ${sy} Q ${cx} ${cy} ${tx} ${ty}`;
}

export const AgentStudio: React.FC<AgentStudioProps> = ({
  title,
  nodeStates,
  activeEdgeIds,
  debateEdges,
  extracted,
  findings,
  debates,
  verdict,
  delta,
  selectedNodeId,
  speakingAgentId,
  speakingText,
  pipelineStage,
  isRunning,
  onSelectNode,
}) => {
  const debateRuntime = nodeStates.debate_arena;
  const isDebatingNow = debateRuntime.state === 'debating';
  const latestTurn: DebateTurn | null = debates.length > 0 ? debates[debates.length - 1] : null;
  const latestFromId = normalizeAgentId(latestTurn?.from_agent);
  const latestToId = normalizeAgentId(latestTurn?.to_agent);

  // Determine active speech/thought bubble for each agent so the studio stays vivid & uncluttered
  const bubbles = useMemo(() => {
    const map: Partial<
      Record<
        StudioAgentId,
        {
          kind: 'speaking' | 'debate' | 'thought' | 'verdict';
          tag?: string;
          text: string;
          accent?: string;
        }
      >
    > = {};

    // 1. Live Gemini Audio speaking bubble takes highest priority
    if (speakingAgentId && speakingAgentId !== 'debate_arena') {
      map[speakingAgentId] = {
        kind: 'speaking',
        tag: 'GEMINI AUDIO',
        text: speakingText || 'Narrating research review findings…',
        accent: '#A78BFA',
      };
    }

    // 2. Active Debate speech bubble for latest turn speaker
    if (latestTurn && latestFromId && latestFromId !== 'debate_arena' && (isDebatingNow || !verdict)) {
      if (!map[latestFromId]) {
        const st = stanceStyle(latestTurn.stance);
        const toName = latestToId ? AGENT_META[latestToId].mascotName : 'Panel';
        map[latestFromId] = {
          kind: 'debate',
          tag: `R${latestTurn.round} ${st.label} → ${toName}`,
          text:
            latestTurn.message.length > 98
              ? `${latestTurn.message.slice(0, 96)}…`
              : latestTurn.message,
          accent: st.color,
        };
      }
    }

    // 3. Active working / thinking clouds
    for (const station of STATIONS) {
      const id = station.id;
      if (map[id]) continue;
      const rt = nodeStates[id];
      if (rt.state === 'active' && rt.subtitle) {
        map[id] = {
          kind: 'thought',
          tag: id === 'orchestrator' ? 'PARSING' : id === 'agent_chair' ? 'SYNTHESIZING' : 'THINKING',
          text: rt.subtitle.length > 78 ? `${rt.subtitle.slice(0, 76)}…` : rt.subtitle,
          accent: AGENT_META[id].accentHex,
        };
      } else if (id === 'agent_chair' && rt.state === 'complete' && verdict && !isRunning) {
        map[id] = {
          kind: 'verdict',
          tag: delta
            ? `DELTA ${delta.score_delta >= 0 ? '+' : ''}${delta.score_delta} PTS!`
            : 'CONSENSUS READY',
          text:
            verdict.executive_summary.length > 90
              ? `${verdict.executive_summary.slice(0, 88)}…`
              : verdict.executive_summary,
          accent: '#8B5CF6',
        };
      }
    }

    return map;
  }, [
    speakingAgentId,
    speakingText,
    latestTurn,
    latestFromId,
    latestToId,
    isDebatingNow,
    verdict,
    nodeStates,
    isRunning,
    delta,
  ]);

  // Dispatching orbs from Orbi to specialists during active evaluation
  const dispatchActive =
    activeEdgeIds.some((e) => e.startsWith('orchestrator->')) ||
    SPECIALIST_IDS.some((id) => nodeStates[id].state === 'active');

  // Escalating orbs from specialists/debate to Chair Aura
  const chairFlowActive =
    activeEdgeIds.includes('debate_arena->agent_chair') || nodeStates.agent_chair.state === 'active';

  // Active debate arcs to visualize between agents
  const visibleDebateArcs = useMemo(() => {
    const arcs = debateEdges.slice(-3).filter((e) => e.source !== 'debate_arena' && e.target !== 'debate_arena');
    return arcs as Array<ActiveDebateEdge & { source: StudioAgentId; target: StudioAgentId }>;
  }, [debateEdges]);

  return (
    <div className="relative flex-1 h-full w-full bg-[#070B14] overflow-hidden select-none">
      {/* Studio Backdrop: subtle perspective floor grid + ambient spotlights */}
      <div
        aria-hidden
        className="pointer-events-none absolute inset-0"
        style={{
          backgroundImage: `
            radial-gradient(ellipse 55% 45% at 50% 50%, ${
              isDebatingNow
                ? 'rgba(244, 63, 94, 0.14)'
                : verdict
                  ? 'rgba(139, 92, 246, 0.13)'
                  : 'rgba(99, 102, 241, 0.10)'
            }, transparent 72%),
            radial-gradient(circle at 15% 37%, rgba(6, 182, 212, 0.07), transparent 28%),
            radial-gradient(circle at 85% 37%, rgba(16, 185, 129, 0.07), transparent 28%),
            radial-gradient(circle at 15% 71%, rgba(244, 63, 94, 0.07), transparent 28%),
            radial-gradient(circle at 85% 71%, rgba(245, 158, 11, 0.07), transparent 28%)
          `,
        }}
      />

      {/* Precision studio dot-grid floor */}
      <div
        aria-hidden
        className="pointer-events-none absolute inset-0 opacity-35"
        style={{
          backgroundImage: 'radial-gradient(rgba(148, 163, 184, 0.28) 1px, transparent 1px)',
          backgroundSize: '26px 26px',
        }}
      />

      {/* Subtle roundtable orbital ring */}
      <div
        aria-hidden
        className="pointer-events-none absolute left-1/2 top-1/2 -translate-x-1/2 -translate-y-1/2 w-[74%] h-[64%] rounded-[50%] border border-slate-800/70"
        style={{
          boxShadow: isDebatingNow
            ? 'inset 0 0 80px rgba(244,63,94,0.08), 0 0 40px rgba(251,146,60,0.08)'
            : 'inset 0 0 60px rgba(99,102,241,0.06)',
        }}
      />

      {/* Top-Left Live Mission Status Pill */}
      <div className="absolute top-3.5 left-3.5 z-20 flex items-center gap-2 pointer-events-none">
        <div className="pointer-events-auto mission-card rounded-xl px-3 py-1.5 flex items-center gap-2 shadow-lg">
          {isDebatingNow ? (
            <Swords className="w-3.5 h-3.5 text-orange-400 animate-pulse" />
          ) : (
            <Activity
              className={`w-3.5 h-3.5 ${isRunning ? 'text-cyan-400 animate-pulse' : 'text-indigo-400'}`}
            />
          )}
          <span className="text-[10px] font-mono uppercase tracking-wider text-slate-400 hidden sm:inline">
            Live Room
          </span>
          <span className="text-xs font-medium text-slate-100 truncate max-w-[200px] xl:max-w-[280px]">
            {pipelineStage}
          </span>
        </div>
      </div>

      {/* === SVG COLLABORATION ARCS, FLYING CLAIM ORBS & DEBATE PACKETS === */}
      <svg
        viewBox="0 0 1000 680"
        preserveAspectRatio="none"
        className="pointer-events-none absolute inset-0 w-full h-full z-10"
      >
        {/* Ambient static roundtable links from Orbi -> Specialists & Specialists -> Center */}
        {SPECIALIST_IDS.map((specId) => {
          const id = specId as StudioAgentId;
          const s = STATION_MAP[id];
          const fromOrbi = buildCurvedPath(50, 15, s.x, s.y, s.x < 50 ? 0.12 : -0.12);
          const toCenter = buildCurvedPath(s.x, s.y, 50, 50, 0.05);
          const isSpecActive = nodeStates[id].state === 'active' || dispatchActive;
          const accent = AGENT_META[id].accentHex;

          return (
            <g key={`links-${id}`}>
              {/* Subtle base path Orbi -> Specialist */}
              <path
                d={fromOrbi}
                fill="none"
                stroke={isSpecActive ? accent : '#1E293B'}
                strokeWidth={isSpecActive ? 2.2 : 1.3}
                strokeDasharray={isSpecActive ? '6 6' : '3 6'}
                strokeOpacity={isSpecActive ? 0.7 : 0.45}
                className={isSpecActive ? 'edge-dash-animated' : ''}
              />
              {/* Flying claim document orbs from Orbi -> Specialist */}
              {isSpecActive && (
                <circle r="4.8" fill={accent}>
                  <animateMotion dur="1.35s" repeatCount="indefinite" path={fromOrbi} />
                </circle>
              )}

              {/* Subtle link Specialist -> Central Desk */}
              <path
                d={toCenter}
                fill="none"
                stroke={nodeStates[id].state === 'complete' ? accent : '#1E293B'}
                strokeWidth={1.3}
                strokeOpacity={nodeStates[id].state === 'complete' ? 0.45 : 0.3}
              />
            </g>
          );
        })}

        {/* Center Desk -> Chair Aura path */}
        {(() => {
          const toChair = buildCurvedPath(50, 52, 50, 86, 0);
          return (
            <g>
              <path
                d={toChair}
                fill="none"
                stroke={chairFlowActive || verdict ? '#8B5CF6' : '#1E293B'}
                strokeWidth={chairFlowActive ? 2.8 : 1.5}
                strokeDasharray={chairFlowActive ? '6 6' : undefined}
                strokeOpacity={chairFlowActive || verdict ? 0.75 : 0.4}
                className={chairFlowActive ? 'edge-dash-animated' : ''}
              />
              {chairFlowActive && (
                <circle r="5" fill="#A78BFA">
                  <animateMotion dur="1.1s" repeatCount="indefinite" path={toChair} />
                </circle>
              )}
            </g>
          );
        })()}

        {/* Live Cross-Agent Adversarial Debate Arcs */}
        {visibleDebateArcs.map((arc, idx) => {
          const from = STATION_MAP[arc.source];
          const to = STATION_MAP[arc.target];
          if (!from || !to) return null;
          const st = stanceStyle(arc.stance);
          const bend = idx % 2 === 0 ? 0.18 : -0.18;
          const d = buildCurvedPath(from.x, from.y, to.x, to.y, bend);
          const isLatest = idx === visibleDebateArcs.length - 1;
          return (
            <g key={arc.id}>
              {/* Glow underlay */}
              <path
                d={d}
                fill="none"
                stroke={st.color}
                strokeWidth={isLatest ? 7 : 4}
                strokeOpacity={isLatest ? 0.22 : 0.1}
              />
              {/* Animated dashed path */}
              <path
                d={d}
                fill="none"
                stroke={st.color}
                strokeWidth={isLatest ? 2.6 : 1.6}
                strokeDasharray="7 6"
                strokeOpacity={isLatest ? 0.95 : 0.55}
                className="edge-dash-animated"
              />
              {/* Travelling debate energy orb */}
              <circle r={isLatest ? 5.5 : 3.8} fill={st.color}>
                <animateMotion
                  dur={isLatest ? '1.15s' : '1.7s'}
                  repeatCount="indefinite"
                  path={d}
                />
              </circle>
            </g>
          );
        })}
      </svg>

      {/* === FLOATING ANIMATED PAPER-PLANE DEBATE PACKET & STANCE BADGE === */}
      <AnimatePresence>
        {latestTurn &&
          latestFromId &&
          latestToId &&
          latestFromId !== 'debate_arena' &&
          latestToId !== 'debate_arena' &&
          latestFromId !== latestToId && (
            <DebateFlightBadge
              key={latestTurn.turn_id}
              from={STATION_MAP[latestFromId]}
              to={STATION_MAP[latestToId]}
              turn={latestTurn}
              active={isDebatingNow}
            />
          )}
      </AnimatePresence>

      {/* === CENTRAL HOLOGRAPHIC RESEARCH DESK === */}
      <div className="absolute left-1/2 top-1/2 -translate-x-1/2 -translate-y-1/2 z-20 w-[235px] sm:w-[280px] xl:w-[310px]">
        <motion.div
          animate={
            isDebatingNow
              ? {
                  boxShadow: [
                    '0 0 28px rgba(244,63,94,0.28)',
                    '0 0 46px rgba(251,146,60,0.42)',
                    '0 0 28px rgba(244,63,94,0.28)',
                  ],
                }
              : { boxShadow: '0 0 34px rgba(99,102,241,0.18)' }
          }
          transition={{ duration: 1.6, repeat: isDebatingNow ? Infinity : 0 }}
          className={`rounded-2xl border backdrop-blur-xl px-4 py-3 text-center transition-colors ${
            isDebatingNow
              ? 'bg-[#170F1E] border-orange-400/65'
              : verdict
                ? 'bg-[#101327] border-violet-400/55'
                : 'bg-[#0C1426] border-slate-700/80'
          }`}
        >
          {/* Desk top status strip */}
          <div className="flex items-center justify-center gap-1.5 mb-1.5">
            {isDebatingNow ? (
              <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-mono font-bold bg-rose-500/20 text-rose-200 border border-rose-400/50 animate-pulse">
                <Swords className="w-3 h-3 text-orange-300" />
                DEBATE ROUND {debateRuntime.round || 1}/3 · {debateRuntime.conflictClaim || 'C1'}
              </span>
            ) : verdict ? (
              <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-mono font-semibold bg-violet-500/20 text-violet-200 border border-violet-400/50">
                <Award className="w-3 h-3 text-violet-300" />
                CHAIR VERDICT FINALIZED
              </span>
            ) : (
              <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-mono text-cyan-300 bg-cyan-500/10 border border-cyan-500/30">
                <Sparkles className="w-3 h-3" />
                HOLOGRAPHIC RESEARCH DESK
              </span>
            )}
          </div>

          {/* Active Proposal Title */}
          <div className="text-xs font-semibold text-slate-100 line-clamp-2 leading-snug">
            {title || 'Untitled Research Proposal'}
          </div>

          {/* Extracted Claim Chips popping in */}
          {extracted && extracted.claims?.length > 0 && (
            <div className="mt-2 flex flex-wrap items-center justify-center gap-1">
              {extracted.claims.slice(0, 4).map((c, i) => {
                const isConflict = isDebatingNow && debateRuntime.conflictClaim === c.id;
                return (
                  <motion.span
                    key={c.id}
                    initial={{ opacity: 0, scale: 0.7 }}
                    animate={{ opacity: 1, scale: 1 }}
                    transition={{ delay: i * 0.06 }}
                    title={c.text}
                    className={`px-1.5 py-0.5 rounded text-[9px] font-mono border ${
                      isConflict
                        ? 'bg-rose-500/25 text-rose-200 border-rose-400 font-bold animate-pulse'
                        : 'bg-indigo-500/15 text-indigo-200 border-indigo-500/35'
                    }`}
                  >
                    {c.id}
                    {c.metric ? ` · ${c.metric.slice(0, 14)}` : ''}
                  </motion.span>
                );
              })}
            </div>
          )}

          {/* Readiness Score & Before/After Delta Celebration Banner */}
          {verdict && (
            <motion.div
              initial={{ opacity: 0, y: 6 }}
              animate={{ opacity: 1, y: 0 }}
              className="mt-2.5 pt-2 border-t border-slate-800/80 flex items-center justify-center gap-2.5 flex-wrap"
            >
              <div className="flex items-baseline gap-1">
                <span className="text-[10px] font-mono uppercase text-slate-400">Readiness</span>
                <span className={`text-lg font-mono font-bold ${scoreColorClass(verdict.readiness_score)}`}>
                  {verdict.readiness_score}
                  <span className="text-[10px] text-slate-500 font-normal">/100</span>
                </span>
              </div>

              {delta && (
                <span
                  className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-mono font-bold border ${
                    delta.score_delta >= 0
                      ? 'bg-emerald-500/20 text-emerald-300 border-emerald-400/50'
                      : 'bg-rose-500/20 text-rose-300 border-rose-400/50'
                  }`}
                >
                  <TrendingUp className="w-3 h-3" />
                  {delta.previous_score} → {delta.current_score} (
                  {delta.score_delta >= 0 ? `+${delta.score_delta}` : delta.score_delta})
                </span>
              )}
            </motion.div>
          )}
        </motion.div>
      </div>

      {/* === 6 CUTE INTERACTIVE AGENT STATIONS === */}
      {STATIONS.map((station) => {
        const id = station.id;
        const meta = AGENT_META[id];
        const runtime = nodeStates[id];
        const isSpeaking = speakingAgentId === id;
        const effectiveState = isSpeaking ? 'speaking' : runtime.state;
        const isSelected = selectedNodeId === id;
        const finding = findings.find((f) => normalizeAgentId(f.agent_id) === id);
        const bubble = bubbles[id];

        const bubblePositionClass =
          station.bubbleAlign === 'right'
            ? 'left-[72px] -top-8'
            : station.bubbleAlign === 'left'
              ? 'right-[72px] -top-8'
              : station.bubbleAlign === 'center-below'
                ? 'left-1/2 -translate-x-1/2 top-[96px]'
                : 'left-1/2 -translate-x-1/2 -top-[74px]';

        return (
          <div
            key={id}
            style={{ left: `${station.x}%`, top: `${station.y}%` }}
            className="absolute -translate-x-1/2 -translate-y-1/2 z-30"
          >
            <div className="relative flex flex-col items-center">
              {/* Live Comic-Tech Speech Bubble / Thought Cloud */}
              <AnimatePresence mode="wait">
                {bubble && (
                  <motion.div
                    key={`${id}-${bubble.kind}-${bubble.text.slice(0, 18)}`}
                    initial={{ opacity: 0, scale: 0.86, y: 6 }}
                    animate={{ opacity: 1, scale: 1, y: 0 }}
                    exit={{ opacity: 0, scale: 0.88, y: 4 }}
                    transition={{ type: 'spring', stiffness: 360, damping: 26 }}
                    style={{
                      borderColor: `${bubble.accent || meta.accentHex}80`,
                      boxShadow: `0 10px 28px rgba(0,0,0,0.55), 0 0 18px ${bubble.accent || meta.accentHex}26`,
                    }}
                    className={`pointer-events-none absolute ${bubblePositionClass} w-[200px] sm:w-[224px] rounded-2xl border bg-[#0C1326] px-3 py-2 z-40`}
                  >
                    <div className="flex items-center justify-between gap-1.5 mb-1">
                      <span
                        style={{ color: bubble.accent || meta.accentHex }}
                        className="text-[9px] font-mono font-bold uppercase tracking-wider truncate"
                      >
                        {bubble.tag}
                      </span>
                      {bubble.kind === 'speaking' && (
                        <div className="flex items-end gap-[2px] h-3 shrink-0">
                          <Volume2 className="w-2.5 h-2.5 text-violet-300 mr-0.5 self-center" />
                          <span className="w-[2px] h-2.5 bg-violet-300 rounded-full eq-bar-1 origin-bottom" />
                          <span className="w-[2px] h-2.5 bg-cyan-300 rounded-full eq-bar-2 origin-bottom" />
                          <span className="w-[2px] h-2.5 bg-violet-300 rounded-full eq-bar-3 origin-bottom" />
                        </div>
                      )}
                    </div>
                    <p className="text-[10.5px] leading-snug text-slate-100 line-clamp-3">
                      {bubble.text}
                    </p>
                  </motion.div>
                )}
              </AnimatePresence>

              {/* Clickable Cute Mascot Button */}
              <motion.button
                type="button"
                whileHover={{ scale: 1.07 }}
                whileTap={{ scale: 0.96 }}
                onClick={() => onSelectNode(id)}
                title={`${meta.mascotName} (${meta.name})${
                  typeof runtime.score === 'number' ? ` · Score ${runtime.score}/100` : ''
                }${finding ? ` · ${finding.severity.toUpperCase()}` : ''} — Click to inspect`}
                className={`group relative rounded-2xl p-1.5 transition-all focus:outline-none ${
                  isSelected
                    ? 'bg-slate-800/80 ring-2 ring-indigo-400/80 shadow-[0_0_26px_rgba(99,102,241,0.4)]'
                    : 'hover:bg-slate-900/60'
                }`}
              >
                {/* Chair Aura Celebration Sparkles on Consensus / Delta */}
                {id === 'agent_chair' && effectiveState === 'complete' && (
                  <>
                    <motion.span
                      aria-hidden
                      animate={{ opacity: [0.2, 1, 0.2], scale: [0.7, 1.2, 0.7] }}
                      transition={{ duration: 1.5, repeat: Infinity }}
                      className="pointer-events-none absolute -top-2 -left-2 text-amber-300"
                    >
                      <Sparkles className="w-4 h-4" />
                    </motion.span>
                    <motion.span
                      aria-hidden
                      animate={{ opacity: [0.2, 1, 0.2], scale: [0.8, 1.25, 0.8] }}
                      transition={{ duration: 1.7, delay: 0.4, repeat: Infinity }}
                      className="pointer-events-none absolute -top-2 -right-2 text-emerald-300"
                    >
                      <Sparkles className="w-4 h-4" />
                    </motion.span>
                  </>
                )}

                <CuteAgentAvatar agentId={id} state={effectiveState} size={68} />

                {/* Floating Score Pill on Corner */}
                {typeof runtime.score === 'number' && (
                  <motion.div
                    initial={{ scale: 0 }}
                    animate={{ scale: 1 }}
                    className={`absolute -top-1 -right-2 px-1.5 py-0.5 rounded-lg text-[10px] font-mono font-bold bg-[#080E1C] border border-slate-700 shadow-lg ${scoreColorClass(
                      runtime.score
                    )}`}
                  >
                    {runtime.score}
                  </motion.div>
                )}

                {/* Completed check dot for orchestrator */}
                {id === 'orchestrator' && effectiveState === 'complete' && (
                  <span className="absolute -top-0.5 -right-1 rounded-full bg-[#070B14]">
                    <CheckCircle2 className="w-4 h-4 text-emerald-400" />
                  </span>
                )}
              </motion.button>

              {/* Agent Nameplate */}
              <button
                type="button"
                onClick={() => onSelectNode(id)}
                className={`mt-1 px-2.5 py-1 rounded-xl border text-center transition-all backdrop-blur-md ${
                  isSelected
                    ? 'bg-slate-800/95 border-indigo-400/70 shadow-lg'
                    : 'bg-[#0B1222]/90 border-slate-800/90 hover:border-slate-600'
                }`}
              >
                <div className="flex items-center justify-center gap-1.5">
                  <span
                    style={{ backgroundColor: meta.accentHex }}
                    className="w-1.5 h-1.5 rounded-full shrink-0"
                  />
                  <span className="text-[11px] font-semibold text-slate-100 whitespace-nowrap">
                    {meta.mascotName}
                  </span>
                  {runtime.severity && (
                    <span
                      className={`px-1 py-0 rounded text-[8px] font-mono uppercase border ${
                        SEVERITY_STYLES[runtime.severity]
                      }`}
                    >
                      {runtime.severity}
                    </span>
                  )}
                </div>
                <div className="text-[9.5px] text-slate-400 whitespace-nowrap">{meta.shortName}</div>
              </button>
            </div>
          </div>
        );
      })}

      {/* Bottom-Left Helpful Interaction Hint */}
      <div className="absolute bottom-3 left-3.5 z-20 hidden sm:flex items-center gap-2 mission-card rounded-xl px-3 py-1.5 text-[10px] font-mono text-slate-400">
        <span>Click any mascot to inspect scores &amp; citations</span>
      </div>

      {/* Bottom-Right Compact Mood Legend */}
      <div className="absolute bottom-3 right-3.5 z-20 hidden xl:flex items-center gap-3 mission-card rounded-xl px-3 py-1.5 text-[10px] font-mono text-slate-400">
        <span className="flex items-center gap-1">
          <span className="w-2 h-2 rounded-full bg-cyan-400" />
          Working
        </span>
        <span className="flex items-center gap-1">
          <span className="w-2 h-2 rounded-full bg-rose-500" />
          Debate
        </span>
        <span className="flex items-center gap-1">
          <span className="w-2 h-2 rounded-full bg-violet-400" />
          Speaking
        </span>
        <span className="flex items-center gap-1">
          <span className="w-2 h-2 rounded-full bg-emerald-400" />
          Done
        </span>
      </div>
    </div>
  );
};

function DebateFlightBadge({
  from,
  to,
  turn,
  active,
}: {
  from: StationLayout;
  to: StationLayout;
  turn: DebateTurn;
  active: boolean;
}) {
  const st = stanceStyle(turn.stance);
  const midX = (from.x + to.x) / 2;
  const midY = (from.y + to.y) / 2 - 4;

  return (
    <>
      {/* Flying paper-plane message packet */}
      {active && (
        <motion.div
          initial={{ left: `${from.x}%`, top: `${from.y}%`, opacity: 0, scale: 0.7 }}
          animate={{
            left: [`${from.x}%`, `${midX}%`, `${to.x}%`],
            top: [`${from.y}%`, `${midY - 6}%`, `${to.y}%`],
            opacity: [0, 1, 1, 0],
            scale: [0.8, 1.15, 0.9],
          }}
          transition={{ duration: 1.45, repeat: Infinity, ease: 'easeInOut' }}
          style={{ color: st.color }}
          className="pointer-events-none absolute -translate-x-1/2 -translate-y-1/2 z-30 drop-shadow-[0_0_10px_currentColor]"
        >
          <div className="p-1.5 rounded-full bg-[#090F1E] border border-current">
            <Send className="w-3.5 h-3.5" />
          </div>
        </motion.div>
      )}

      {/* Midpoint Stance Pill */}
      <motion.div
        initial={{ opacity: 0, scale: 0.8 }}
        animate={{ opacity: 1, scale: 1 }}
        exit={{ opacity: 0, scale: 0.8 }}
        style={{ left: `${midX}%`, top: `${midY}%` }}
        className={`pointer-events-none absolute -translate-x-1/2 -translate-y-1/2 z-25 px-2.5 py-0.5 rounded-full text-[9.5px] font-mono font-bold uppercase tracking-wider border backdrop-blur-md shadow-lg ${st.badge}`}
      >
        R{turn.round} · {st.label}
      </motion.div>
    </>
  );
}
