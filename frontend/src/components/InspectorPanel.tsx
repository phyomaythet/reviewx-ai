import React, { useState } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import {
  AlertTriangle,
  ArrowRight,
  Award,
  Check,
  CheckCheck,
  CheckCircle2,
  ClipboardList,
  Download,
  ExternalLink,
  FileDown,
  Flame,
  GitCompareArrows,
  Layers,
  Loader2,
  MessageSquareText,
  PlusCircle,
  ShieldAlert,
  Sparkles,
  Swords,
  TrendingUp,
  UserCheck,
} from 'lucide-react';
import {
  AGENT_META,
  normalizeAgentId,
  scoreColorClass,
  scoreStrokeHex,
  SEVERITY_STYLES,
  SPECIALIST_IDS,
} from '../constants/agents';
import type {
  AgentFinding,
  AgentNodeId,
  ChairVerdict,
  DebateTurn,
  ExportFormat,
  ExtractedProposal,
  InspectorTab,
  PrioritizedRevision,
  ReviewEvent,
  VersionDelta,
} from '../types/review';

interface InspectorPanelProps {
  activeTab: InspectorTab;
  onTabChange: (tab: InspectorTab) => void;
  selectedNodeId: AgentNodeId | null;
  onSelectNode: (id: AgentNodeId) => void;
  events: ReviewEvent[];
  extracted: ExtractedProposal | null;
  findings: AgentFinding[];
  debates: DebateTurn[];
  verdict: ChairVerdict | null;
  delta: VersionDelta | null;
  appliedRevisionIds: string[];
  exportingFormat: ExportFormat | null;
  onApplyRevision: (rev: PrioritizedRevision) => void;
  onApplyAllRevisions: (revs: PrioritizedRevision[]) => void;
  onExportProposal: (format: ExportFormat, includeReviewAppendix?: boolean) => void;
  isRunning: boolean;
}

const PRIORITY_STYLES: Record<string, string> = {
  P0: 'bg-rose-500/20 text-rose-300 border-rose-500/45',
  P1: 'bg-amber-500/20 text-amber-300 border-amber-500/45',
  P2: 'bg-cyan-500/20 text-cyan-300 border-cyan-500/45',
};

const STANCE_STYLES: Record<string, string> = {
  support: 'bg-emerald-500/15 text-emerald-300 border-emerald-500/35',
  question: 'bg-amber-500/15 text-amber-300 border-amber-500/35',
  refute: 'bg-rose-500/20 text-rose-300 border-rose-500/40',
};

const DEBATE_STANCE_META: Record<string, { label: string; badge: string; border: string }> = {
  challenge: {
    label: 'CHALLENGE',
    badge: 'bg-rose-500/20 text-rose-300 border-rose-500/45',
    border: 'border-l-rose-500',
  },
  counter: {
    label: 'COUNTER / DEFENSE',
    badge: 'bg-amber-500/20 text-amber-300 border-amber-500/45',
    border: 'border-l-amber-400',
  },
  verify: {
    label: 'EMPIRICAL VERIFY',
    badge: 'bg-emerald-500/20 text-emerald-300 border-emerald-500/45',
    border: 'border-l-emerald-400',
  },
};

const RISK_STYLES: Record<string, string> = {
  low: 'bg-emerald-500/15 text-emerald-300 border-emerald-500/35',
  medium: 'bg-amber-500/15 text-amber-300 border-amber-500/35',
  high: 'bg-rose-500/20 text-rose-300 border-rose-500/45',
};

function formatEventLabel(evt: ReviewEvent): string {
  const p = evt.payload || {};
  switch (evt.type) {
    case 'session_started':
      return `Review session started (v${p.version ?? 1})`;
    case 'ingestion_started':
      return 'Parsing document and extracting structured claims';
    case 'extraction_completed': {
      const claimsCount =
        (p.claim_count as number) ??
        (Array.isArray(p.claims) ? p.claims.length : (p.extracted as ExtractedProposal)?.claims?.length);
      return `Extraction complete (${claimsCount ?? '—'} claims)`;
    }
    case 'agent_started':
      return `${AGENT_META[normalizeAgentId(evt.agent_id) || 'orchestrator'].name} started evaluation`;
    case 'agent_thinking':
      return String(p.thought || p.message || 'Analyzing proposal…');
    case 'agent_completed': {
      const f = (p.finding || p) as Partial<AgentFinding>;
      const name = AGENT_META[normalizeAgentId(evt.agent_id || f.agent_id) || 'orchestrator'].name;
      return `${name} completed · Score ${f.score ?? '—'}/100`;
    }
    case 'debate_triggered':
      return `Conflict detected on ${p.claim_id || 'claim'} — Adversarial Debate initiated`;
    case 'debate_turn': {
      const t = (p.turn || p) as Partial<DebateTurn>;
      return `Round ${t.round ?? 1} ${String(t.stance || 'turn').toUpperCase()} on ${t.claim_id || 'claim'}`;
    }
    case 'debate_resolved':
      return String(p.resolution || 'Adversarial debate resolved for Chair synthesis');
    case 'chair_started':
      return 'Review Chair synthesizing cross-agent findings';
    case 'chair_completed': {
      const v = (p.verdict || p) as Partial<ChairVerdict>;
      return `Chair Verdict finalized · Readiness ${v.readiness_score ?? '—'}/100`;
    }
    case 'delta_computed': {
      const d = (p.delta || p) as Partial<VersionDelta>;
      const sign = (d.score_delta ?? 0) >= 0 ? '+' : '';
      return `Before/After Delta: ${d.previous_score} → ${d.current_score} (${sign}${d.score_delta})`;
    }
    case 'review_completed':
      return 'Multi-agent review pipeline complete';
    case 'error':
      return String(p.message || p.error || 'Error encountered');
    default:
      return evt.type;
  }
}

export const InspectorPanel: React.FC<InspectorPanelProps> = ({
  activeTab,
  onTabChange,
  selectedNodeId,
  onSelectNode,
  events,
  extracted,
  findings,
  debates,
  verdict,
  delta,
  appliedRevisionIds,
  exportingFormat,
  onApplyRevision,
  onApplyAllRevisions,
  onExportProposal,
  isRunning,
}) => {
  const [includeAppendix, setIncludeAppendix] = useState(true);
  const tabs: { id: InspectorTab; label: string; icon: React.ReactNode; badge?: string | number }[] = [
    {
      id: 'feed',
      label: 'Debate',
      icon: <Swords className="w-3.5 h-3.5" />,
      badge: debates.length > 0 ? debates.length : undefined,
    },
    {
      id: 'agent',
      label: 'Agents',
      icon: <UserCheck className="w-3.5 h-3.5" />,
      badge: findings.length > 0 ? `${findings.length}/4` : undefined,
    },
    {
      id: 'claims',
      label: 'Claims',
      icon: <ClipboardList className="w-3.5 h-3.5" />,
      badge: extracted?.claims?.length || undefined,
    },
    {
      id: 'verdict',
      label: 'Verdict',
      icon: <Award className="w-3.5 h-3.5" />,
      badge: verdict ? verdict.readiness_score : undefined,
    },
    {
      id: 'delta',
      label: 'Delta',
      icon: <GitCompareArrows className="w-3.5 h-3.5" />,
      badge: delta ? `${delta.score_delta >= 0 ? '+' : ''}${delta.score_delta}` : undefined,
    },
  ];

  const selectedFinding =
    selectedNodeId && SPECIALIST_IDS.includes(selectedNodeId)
      ? findings.find((f) => normalizeAgentId(f.agent_id) === selectedNodeId) || null
      : null;

  const gaugeRadius = 46;
  const gaugeCircumference = 2 * Math.PI * gaugeRadius;
  const readiness = verdict?.readiness_score ?? 0;
  const gaugeOffset = gaugeCircumference - (readiness / 100) * gaugeCircumference;

  return (
    <aside className="w-full lg:w-[410px] xl:w-[450px] shrink-0 border-l border-slate-800/90 bg-[#0A101E]/90 flex flex-col h-full overflow-hidden">
      {/* Tab Strip */}
      <div className="px-2.5 pt-2.5 pb-2 border-b border-slate-800/90 bg-[#080D1A]/80">
        <div className="grid grid-cols-5 gap-1">
          {tabs.map((t) => {
            const active = activeTab === t.id;
            return (
              <button
                key={t.id}
                type="button"
                onClick={() => onTabChange(t.id)}
                className={`relative px-1.5 py-2 rounded-lg text-[11px] font-medium flex flex-col items-center justify-center gap-1 transition-all border ${
                  active
                    ? 'bg-indigo-500/20 text-indigo-200 border-indigo-400/50 shadow-[0_0_14px_rgba(99,102,241,0.2)]'
                    : 'bg-slate-900/50 text-slate-400 border-transparent hover:text-slate-200 hover:bg-slate-800/60'
                }`}
              >
                <div className="flex items-center gap-1">
                  {t.icon}
                  {t.badge !== undefined && (
                    <span
                      className={`text-[9px] font-mono px-1 rounded ${
                        t.id === 'delta' && delta
                          ? delta.score_delta >= 0
                            ? 'bg-emerald-500/25 text-emerald-300'
                            : 'bg-rose-500/25 text-rose-300'
                          : active
                            ? 'bg-indigo-400/25 text-indigo-100'
                            : 'bg-slate-800 text-slate-300'
                      }`}
                    >
                      {t.badge}
                    </span>
                  )}
                </div>
                <span className="truncate">{t.label}</span>
              </button>
            );
          })}
        </div>
      </div>

      {/* Tab Content */}
      <div className="flex-1 overflow-y-auto p-3.5 space-y-4 min-h-0">
        {/* TAB 1: LIVE DEBATE & FEED */}
        {activeTab === 'feed' && (
          <>
            {/* Adversarial Debate Thread Section */}
            <section className="space-y-2.5">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <Flame className="w-4 h-4 text-orange-400" />
                  <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-200">
                    Adversarial Debate Thread
                  </h3>
                </div>
                {debates.length > 0 && (
                  <span className="text-[10px] font-mono px-2 py-0.5 rounded-full bg-orange-500/15 text-orange-300 border border-orange-500/35">
                    {debates.length} turn{debates.length > 1 ? 's' : ''}
                  </span>
                )}
              </div>

              {debates.length === 0 ? (
                <div className="rounded-xl border border-slate-800 bg-slate-900/40 p-4 text-center space-y-1.5">
                  <Swords className="w-5 h-5 text-slate-600 mx-auto" />
                  <p className="text-xs text-slate-400">
                    {isRunning
                      ? 'Monitoring specialist evaluations for cross-agent conflicts…'
                      : 'Launch a review panel to watch agents debate conflicting claims in real time.'}
                  </p>
                </div>
              ) : (
                <div className="space-y-2.5">
                  <AnimatePresence initial={false}>
                    {debates.map((turn, idx) => {
                      const fromId = normalizeAgentId(turn.from_agent) || 'agent_risk';
                      const toId = normalizeAgentId(turn.to_agent) || 'agent_sci';
                      const fromMeta = AGENT_META[fromId];
                      const toMeta = AGENT_META[toId];
                      const stanceKey = String(turn.stance || 'challenge').toLowerCase();
                      const stanceCfg = DEBATE_STANCE_META[stanceKey] || DEBATE_STANCE_META.challenge;

                      return (
                        <motion.div
                          key={turn.turn_id || `turn-${idx}`}
                          initial={{ opacity: 0, y: 10 }}
                          animate={{ opacity: 1, y: 0 }}
                          transition={{ duration: 0.25, delay: Math.min(idx * 0.05, 0.2) }}
                          className={`rounded-xl border border-slate-800/90 border-l-[3px] ${stanceCfg.border} bg-[#0E1629]/95 p-3 space-y-2`}
                        >
                          <div className="flex items-center justify-between gap-2 flex-wrap">
                            <div className="flex items-center gap-1.5 text-[11px] font-semibold">
                              <span style={{ color: fromMeta.accentHex }}>{fromMeta.shortName}</span>
                              <ArrowRight className="w-3 h-3 text-slate-500" />
                              <span style={{ color: toMeta.accentHex }}>{toMeta.shortName}</span>
                            </div>
                            <div className="flex items-center gap-1.5">
                              <span className="px-1.5 py-0.5 rounded text-[9px] font-mono bg-slate-800 text-slate-300 border border-slate-700">
                                R{turn.round}/3 · {turn.claim_id}
                              </span>
                              <span
                                className={`px-1.5 py-0.5 rounded text-[9px] font-mono font-semibold border ${stanceCfg.badge}`}
                              >
                                {stanceCfg.label}
                              </span>
                            </div>
                          </div>

                          <p className="text-xs text-slate-200 leading-relaxed">{turn.message}</p>

                          {turn.citations && turn.citations.length > 0 && (
                            <div className="flex flex-wrap gap-1.5 pt-1">
                              {turn.citations.map((c, ci) =>
                                c.url ? (
                                  <a
                                    key={ci}
                                    href={c.url}
                                    target="_blank"
                                    rel="noopener noreferrer"
                                    className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md text-[10px] bg-emerald-500/10 text-emerald-300 border border-emerald-500/30 hover:bg-emerald-500/20 transition-colors"
                                  >
                                    <ExternalLink className="w-2.5 h-2.5" />
                                    <span className="truncate max-w-[200px]">{c.title}</span>
                                  </a>
                                ) : (
                                  <span
                                    key={ci}
                                    className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md text-[10px] bg-slate-800/80 text-slate-300 border border-slate-700"
                                  >
                                    {c.title}
                                  </span>
                                )
                              )}
                            </div>
                          )}
                        </motion.div>
                      );
                    })}
                  </AnimatePresence>
                </div>
              )}
            </section>

            {/* Real-Time Pipeline Stream */}
            <section className="space-y-2 pt-2 border-t border-slate-800/80">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <MessageSquareText className="w-3.5 h-3.5 text-cyan-400" />
                  <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-300">
                    Live Event Stream
                  </h3>
                </div>
                <span className="text-[10px] font-mono text-slate-500">{events.length} events</span>
              </div>

              {events.length === 0 ? (
                <p className="text-[11px] text-slate-500 font-mono">No telemetry events yet.</p>
              ) : (
                <div className="space-y-1.5 max-h-[260px] overflow-y-auto pr-1">
                  {[...events].reverse().map((evt) => {
                    const aid = normalizeAgentId(evt.agent_id);
                    const accent = aid ? AGENT_META[aid].accentHex : '#6366F1';
                    const timeStr = evt.timestamp
                      ? new Date(evt.timestamp).toLocaleTimeString([], {
                          hour12: false,
                          hour: '2-digit',
                          minute: '2-digit',
                          second: '2-digit',
                        })
                      : '';
                    return (
                      <div
                        key={evt.id}
                        className="flex items-start gap-2 rounded-lg bg-slate-900/55 border border-slate-800/70 px-2.5 py-1.5 text-[11px]"
                      >
                        <span
                          style={{ backgroundColor: accent }}
                          className="w-1.5 h-1.5 rounded-full mt-1.5 shrink-0"
                        />
                        <div className="flex-1 min-w-0">
                          <div className="text-slate-200 leading-snug">{formatEventLabel(evt)}</div>
                          <div className="text-[10px] font-mono text-slate-500 mt-0.5 flex items-center gap-2">
                            <span>{evt.type}</span>
                            {timeStr && <span>· {timeStr}</span>}
                          </div>
                        </div>
                      </div>
                    );
                  })}
                </div>
              )}
            </section>
          </>
        )}

        {/* TAB 2: AGENT DETAILS */}
        {activeTab === 'agent' && (
          <div className="space-y-3.5">
            {/* Specialist Selector Pills */}
            <div className="flex flex-wrap gap-1.5">
              {SPECIALIST_IDS.map((id) => {
                const meta = AGENT_META[id];
                const f = findings.find((item) => normalizeAgentId(item.agent_id) === id);
                const selected = selectedNodeId === id;
                return (
                  <button
                    key={id}
                    type="button"
                    onClick={() => onSelectNode(id)}
                    className={`px-2.5 py-1 rounded-lg text-[11px] font-medium border transition-all flex items-center gap-1.5 ${
                      selected
                        ? 'bg-slate-800 text-white border-slate-500'
                        : 'bg-slate-900/60 text-slate-400 border-slate-800 hover:border-slate-700 hover:text-slate-200'
                    }`}
                  >
                    <span
                      style={{ backgroundColor: meta.accentHex }}
                      className="w-2 h-2 rounded-full"
                    />
                    <span>{meta.shortName}</span>
                    {f && <span className="font-mono text-[10px] text-slate-300">{f.score}</span>}
                  </button>
                );
              })}
            </div>

            {selectedFinding ? (
              <AgentFindingDetail finding={selectedFinding} />
            ) : findings.length === 0 ? (
              <div className="rounded-xl border border-slate-800 bg-slate-900/40 p-5 text-center space-y-2">
                <Layers className="w-5 h-5 text-slate-600 mx-auto" />
                <p className="text-xs text-slate-400">
                  Specialist agent findings will appear here once evaluation runs.
                </p>
              </div>
            ) : (
              /* Overview of all 4 specialists */
              <div className="space-y-2.5">
                <p className="text-[11px] text-slate-400">
                  Overview of all specialist reviewers. Click any card or graph node to drill down.
                </p>
                {findings.map((f) => {
                  const id = normalizeAgentId(f.agent_id) || 'agent_sci';
                  const meta = AGENT_META[id];
                  return (
                    <button
                      key={f.agent_id}
                      type="button"
                      onClick={() => onSelectNode(id)}
                      className="w-full text-left rounded-xl border border-slate-800 bg-slate-900/60 hover:border-slate-600 p-3 space-y-2 transition-all"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <div className="flex items-center gap-2">
                          <span
                            style={{ backgroundColor: meta.accentHex }}
                            className="w-2.5 h-2.5 rounded-full"
                          />
                          <span className="text-xs font-semibold text-slate-100">{f.agent_name}</span>
                        </div>
                        <div className="flex items-center gap-1.5">
                          <span
                            className={`px-1.5 py-0.5 rounded text-[9px] font-mono uppercase border ${
                              SEVERITY_STYLES[f.severity]
                            }`}
                          >
                            {f.severity}
                          </span>
                          <span className={`text-xs font-mono font-bold ${scoreColorClass(f.score)}`}>
                            {f.score}/100
                          </span>
                        </div>
                      </div>
                      <p className="text-xs text-slate-300 leading-relaxed line-clamp-2">{f.summary}</p>
                      <div className="text-[10px] font-mono text-indigo-300">
                        {f.claim_assessments?.length ?? 0} claim assessments · {f.recommendations?.length ?? 0}{' '}
                        recommendations →
                      </div>
                    </button>
                  );
                })}
              </div>
            )}
          </div>
        )}

        {/* TAB 3: CLAIMS & ASSUMPTIONS */}
        {activeTab === 'claims' && (
          <div className="space-y-4">
            {!extracted ? (
              <div className="rounded-xl border border-slate-800 bg-slate-900/40 p-5 text-center space-y-2">
                <ClipboardList className="w-5 h-5 text-slate-600 mx-auto" />
                <p className="text-xs text-slate-400">
                  Run the review panel to extract structured claims, methodology, and hidden assumptions.
                </p>
              </div>
            ) : (
              <>
                {/* Claims */}
                <section className="space-y-2">
                  <h3 className="text-xs font-semibold uppercase tracking-wider text-indigo-300">
                    Extracted Claims ({extracted.claims?.length ?? 0})
                  </h3>
                  <div className="space-y-2">
                    {(extracted.claims || []).map((c) => (
                      <div
                        key={c.id}
                        className="rounded-xl border border-slate-800 bg-slate-900/65 p-3 space-y-1.5"
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="px-2 py-0.5 rounded text-[10px] font-mono font-semibold bg-indigo-500/20 text-indigo-300 border border-indigo-500/35">
                            {c.id}
                          </span>
                          <div className="flex items-center gap-1.5">
                            {c.category && (
                              <span className="text-[10px] font-mono text-slate-400">{c.category}</span>
                            )}
                            {c.metric && (
                              <span className="px-2 py-0.5 rounded text-[10px] font-mono bg-cyan-500/15 text-cyan-300 border border-cyan-500/30">
                                {c.metric}
                              </span>
                            )}
                          </div>
                        </div>
                        <p className="text-xs text-slate-200 leading-relaxed">{c.text}</p>
                      </div>
                    ))}
                  </div>
                </section>

                {/* Methodology */}
                {extracted.methodology && (
                  <section className="space-y-2">
                    <h3 className="text-xs font-semibold uppercase tracking-wider text-cyan-300">
                      Methodology Profile
                    </h3>
                    <div className="rounded-xl border border-slate-800 bg-slate-900/65 p-3 grid grid-cols-1 gap-2.5 text-xs">
                      <MethodRow label="Dataset Size" value={extracted.methodology.dataset_size} />
                      <MethodRow
                        label="Validation Strategy"
                        value={extracted.methodology.validation_strategy}
                      />
                      <MethodRow
                        label="Model Architecture"
                        value={extracted.methodology.model_architecture}
                      />
                      <div>
                        <div className="text-[10px] font-mono uppercase text-slate-500 mb-1">
                          Baselines
                        </div>
                        <div className="flex flex-wrap gap-1.5">
                          {(extracted.methodology.baselines || []).length > 0 ? (
                            extracted.methodology.baselines!.map((b, i) => (
                              <span
                                key={i}
                                className="px-2 py-0.5 rounded-md text-[11px] bg-slate-800 text-slate-200 border border-slate-700"
                              >
                                {b}
                              </span>
                            ))
                          ) : (
                            <span className="text-slate-500 text-[11px]">None specified</span>
                          )}
                        </div>
                      </div>
                    </div>
                  </section>
                )}

                {/* Assumptions */}
                <section className="space-y-2">
                  <h3 className="text-xs font-semibold uppercase tracking-wider text-amber-300">
                    Implicit & Explicit Assumptions ({extracted.assumptions?.length ?? 0})
                  </h3>
                  <div className="space-y-2">
                    {(extracted.assumptions || []).map((a) => (
                      <div
                        key={a.id}
                        className="rounded-xl border border-slate-800 bg-slate-900/65 p-2.5 flex items-start justify-between gap-2.5"
                      >
                        <div className="space-y-0.5">
                          <span className="text-[10px] font-mono text-slate-500">{a.id}</span>
                          <p className="text-xs text-slate-200 leading-snug">{a.text}</p>
                        </div>
                        <span
                          className={`shrink-0 px-2 py-0.5 rounded text-[9px] font-mono uppercase font-semibold border ${
                            RISK_STYLES[a.risk_level] || RISK_STYLES.medium
                          }`}
                        >
                          {a.risk_level} risk
                        </span>
                      </div>
                    ))}
                  </div>
                </section>
              </>
            )}
          </div>
        )}

        {/* TAB 4: CHAIR VERDICT & REVISIONS */}
        {activeTab === 'verdict' && (
          <div className="space-y-4">
            {!verdict ? (
              <div className="rounded-xl border border-slate-800 bg-slate-900/40 p-5 text-center space-y-2">
                <Award className="w-5 h-5 text-slate-600 mx-auto" />
                <p className="text-xs text-slate-400">
                  The Review Chair verdict, readiness score, and prioritized P0/P1/P2 revisions will appear here.
                </p>
              </div>
            ) : (
              <>
                {/* Readiness Score Gauge + Dimension Bars */}
                <div className="rounded-2xl border border-violet-500/35 bg-gradient-to-br from-violet-500/10 via-slate-900/90 to-indigo-500/10 p-4 flex items-center gap-4">
                  <div className="relative w-28 h-28 shrink-0 flex items-center justify-center">
                    <svg className="w-28 h-28 -rotate-90" viewBox="0 0 112 112">
                      <circle
                        cx="56"
                        cy="56"
                        r={gaugeRadius}
                        stroke="rgba(51, 65, 85, 0.55)"
                        strokeWidth="8"
                        fill="none"
                      />
                      <motion.circle
                        cx="56"
                        cy="56"
                        r={gaugeRadius}
                        stroke={scoreStrokeHex(readiness)}
                        strokeWidth="8"
                        strokeLinecap="round"
                        fill="none"
                        strokeDasharray={gaugeCircumference}
                        initial={{ strokeDashoffset: gaugeCircumference }}
                        animate={{ strokeDashoffset: gaugeOffset }}
                        transition={{ duration: 0.9, ease: 'easeOut' }}
                      />
                    </svg>
                    <div className="absolute inset-0 flex flex-col items-center justify-center">
                      <span className={`text-2xl font-mono font-bold ${scoreColorClass(readiness)}`}>
                        {readiness}
                      </span>
                      <span className="text-[9px] font-mono uppercase tracking-wider text-slate-400">
                        Readiness
                      </span>
                    </div>
                  </div>

                  <div className="flex-1 space-y-2 min-w-0">
                    {(
                      [
                        ['Scientific', verdict.dimension_scores.scientific, '#06B6D4'],
                        ['Evidence', verdict.dimension_scores.evidence, '#10B981'],
                        ['Risk', verdict.dimension_scores.risk, '#F43F5E'],
                        ['Innovation', verdict.dimension_scores.innovation, '#F59E0B'],
                      ] as const
                    ).map(([label, val, color]) => (
                      <div key={label} className="space-y-0.5">
                        <div className="flex items-center justify-between text-[11px]">
                          <span className="text-slate-300">{label}</span>
                          <span className="font-mono font-semibold text-slate-100">{val}</span>
                        </div>
                        <div className="h-1.5 rounded-full bg-slate-800 overflow-hidden">
                          <motion.div
                            initial={{ width: 0 }}
                            animate={{ width: `${Math.min(100, Math.max(0, val))}%` }}
                            transition={{ duration: 0.65, ease: 'easeOut' }}
                            style={{ backgroundColor: color }}
                            className="h-full rounded-full"
                          />
                        </div>
                      </div>
                    ))}
                  </div>
                </div>

                {/* Executive Summary */}
                <div className="rounded-xl border border-slate-800 bg-slate-900/65 p-3 space-y-1.5">
                  <div className="text-[11px] font-semibold uppercase tracking-wider text-violet-300 flex items-center gap-1.5">
                    <Sparkles className="w-3.5 h-3.5" />
                    Executive Consensus
                  </div>
                  <p className="text-xs text-slate-200 leading-relaxed">{verdict.executive_summary}</p>
                </div>

                {/* Export Approved / Revised Final Proposal Card */}
                <div className="rounded-xl border border-cyan-500/35 bg-gradient-to-br from-cyan-500/10 via-slate-900/90 to-indigo-500/10 p-3.5 space-y-2.5">
                  <div className="flex items-center justify-between gap-2">
                    <div className="text-[11px] font-semibold uppercase tracking-wider text-cyan-300 flex items-center gap-1.5">
                      <FileDown className="w-3.5 h-3.5" />
                      Export Approved / Revised Final Proposal
                    </div>
                  </div>
                  <div className="grid grid-cols-3 gap-2">
                    {(
                      [
                        ['docx', '.DOCX', 'Word Doc'],
                        ['pdf', '.PDF', 'Typeset PDF'],
                        ['md', '.MD', 'Markdown'],
                      ] as const
                    ).map(([fmt, label, sub]) => (
                      <button
                        key={fmt}
                        type="button"
                        disabled={exportingFormat !== null}
                        onClick={() => onExportProposal(fmt, includeAppendix)}
                        className="px-2.5 py-2 rounded-lg bg-[#090F1E] border border-slate-700/90 hover:border-cyan-400/60 hover:bg-cyan-500/10 transition-all flex flex-col items-center justify-center gap-0.5 disabled:opacity-50"
                      >
                        <div className="flex items-center gap-1 text-xs font-mono font-semibold text-slate-100">
                          {exportingFormat === fmt ? (
                            <Loader2 className="w-3 h-3 animate-spin text-cyan-300" />
                          ) : (
                            <Download className="w-3 h-3 text-cyan-400" />
                          )}
                          {label}
                        </div>
                        <span className="text-[9.5px] text-slate-400">{sub}</span>
                      </button>
                    ))}
                  </div>
                  <label className="flex items-center gap-2 text-[11px] text-slate-300 cursor-pointer select-none pt-0.5">
                    <input
                      type="checkbox"
                      checked={includeAppendix}
                      onChange={(e) => setIncludeAppendix(e.target.checked)}
                      className="rounded border-slate-600 bg-slate-900 text-cyan-500 focus:ring-cyan-500/40"
                    />
                    <span>Include Review Chair Approval Summary</span>
                  </label>
                </div>

                {/* Prioritized Revisions with "Apply to Editor" + "Apply All" */}
                <section className="space-y-2.5">
                  <div className="flex items-center justify-between gap-2">
                    <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-200">
                      Prioritized Revisions ({verdict.prioritized_revisions?.length ?? 0})
                    </h3>
                    {(verdict.prioritized_revisions?.length ?? 0) > 0 && (
                      <button
                        type="button"
                        disabled={
                          isRunning ||
                          verdict.prioritized_revisions.every((r) => appliedRevisionIds.includes(r.id))
                        }
                        onClick={() => onApplyAllRevisions(verdict.prioritized_revisions)}
                        className="inline-flex items-center gap-1 px-2 py-1 rounded-lg text-[10.5px] font-medium bg-emerald-500/15 text-emerald-300 border border-emerald-500/35 hover:bg-emerald-500/25 transition-colors disabled:opacity-50"
                      >
                        <CheckCheck className="w-3 h-3" />
                        Apply All Revisions to Editor
                      </button>
                    )}
                  </div>

                  <div className="space-y-2.5">
                    {(verdict.prioritized_revisions || []).map((rev) => {
                      const applied = appliedRevisionIds.includes(rev.id);
                      return (
                        <div
                          key={rev.id}
                          className="rounded-xl border border-slate-800 bg-[#0D1528] p-3 space-y-2"
                        >
                          <div className="flex items-start justify-between gap-2">
                            <div className="flex items-center gap-2 flex-wrap">
                              <span
                                className={`px-1.5 py-0.5 rounded text-[10px] font-mono font-bold border ${
                                  PRIORITY_STYLES[rev.priority] || PRIORITY_STYLES.P1
                                }`}
                              >
                                {rev.priority}
                              </span>
                              <span className="text-xs font-semibold text-slate-100">{rev.title}</span>
                            </div>
                          </div>

                          <p className="text-[11px] text-slate-400 leading-relaxed">{rev.rationale}</p>

                          <div className="rounded-lg bg-[#070B14] border border-slate-800 p-2 text-[11px] font-mono text-cyan-200/90 leading-relaxed">
                            {rev.suggested_edit}
                          </div>

                          <div className="flex items-center justify-between pt-0.5">
                            <span className="text-[10px] font-mono text-slate-500">
                              {rev.target_section ? `Section: ${rev.target_section}` : 'Proposal Revision'}
                            </span>
                            <button
                              type="button"
                              disabled={isRunning || applied}
                              onClick={() => onApplyRevision(rev)}
                              className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg text-[11px] font-medium border transition-all ${
                                applied
                                  ? 'bg-emerald-500/20 text-emerald-300 border-emerald-500/40'
                                  : 'bg-indigo-500/20 text-indigo-200 border-indigo-400/50 hover:bg-indigo-500/30'
                              }`}
                            >
                              {applied ? (
                                <>
                                  <Check className="w-3 h-3" />
                                  Applied to Editor
                                </>
                              ) : (
                                <>
                                  <PlusCircle className="w-3 h-3" />
                                  Apply to Editor
                                </>
                              )}
                            </button>
                          </div>
                        </div>
                      );
                    })}
                  </div>
                </section>

                {/* Consensus Points & Unresolved Risks */}
                <div className="grid grid-cols-1 gap-3">
                  {verdict.consensus_points?.length > 0 && (
                    <div className="rounded-xl border border-emerald-500/25 bg-emerald-500/5 p-3 space-y-1.5">
                      <div className="text-[11px] font-semibold uppercase tracking-wider text-emerald-300 flex items-center gap-1.5">
                        <CheckCircle2 className="w-3.5 h-3.5" />
                        Consensus Points
                      </div>
                      <ul className="space-y-1 text-xs text-slate-300">
                        {verdict.consensus_points.map((pt, i) => (
                          <li key={i} className="flex items-start gap-2">
                            <span className="text-emerald-400 mt-0.5">•</span>
                            <span>{pt}</span>
                          </li>
                        ))}
                      </ul>
                    </div>
                  )}

                  {verdict.unresolved_risks?.length > 0 && (
                    <div className="rounded-xl border border-rose-500/25 bg-rose-500/5 p-3 space-y-1.5">
                      <div className="text-[11px] font-semibold uppercase tracking-wider text-rose-300 flex items-center gap-1.5">
                        <ShieldAlert className="w-3.5 h-3.5" />
                        Unresolved Risks
                      </div>
                      <ul className="space-y-1 text-xs text-slate-300">
                        {verdict.unresolved_risks.map((rk, i) => (
                          <li key={i} className="flex items-start gap-2">
                            <span className="text-rose-400 mt-0.5">•</span>
                            <span>{rk}</span>
                          </li>
                        ))}
                      </ul>
                    </div>
                  )}
                </div>
              </>
            )}
          </div>
        )}

        {/* TAB 5: BEFORE & AFTER DELTA */}
        {activeTab === 'delta' && (
          <div className="space-y-4">
            {!delta ? (
              <div className="rounded-2xl border border-slate-800 bg-slate-900/50 p-5 text-center space-y-2.5">
                <GitCompareArrows className="w-6 h-6 text-cyan-400 mx-auto" />
                <div className="text-xs font-semibold text-slate-200">
                  No Revision Delta Computed Yet
                </div>
                <p className="text-[11px] text-slate-400 leading-relaxed">
                  Apply prioritized revisions from the <strong className="text-slate-200">Verdict</strong>{' '}
                  tab (or click <strong className="text-emerald-300">Load Improved Revision</strong> in the
                  top bar), then click <strong className="text-cyan-300">Re-evaluate Revision</strong> to
                  measure Before &amp; After score improvements.
                </p>
              </div>
            ) : (
              <>
                {/* Hero Score Jump Card */}
                <div className="rounded-2xl border border-emerald-500/40 bg-gradient-to-br from-emerald-500/15 via-slate-900/95 to-cyan-500/10 p-4 space-y-3">
                  <div className="flex items-center justify-between">
                    <span className="text-[11px] font-mono uppercase tracking-wider text-emerald-300 flex items-center gap-1.5">
                      <TrendingUp className="w-3.5 h-3.5" />
                      Before &amp; After Readiness Delta
                    </span>
                    <span className="text-[11px] font-mono text-slate-400">
                      v{delta.previous_version} → v{delta.current_version}
                    </span>
                  </div>

                  <div className="flex items-center justify-between gap-2">
                    <div className="flex items-baseline gap-2.5">
                      <span className="text-xl font-mono text-slate-400 line-through">
                        {delta.previous_score}/100
                      </span>
                      <ArrowRight className="w-4 h-4 text-slate-500" />
                      <span className="text-3xl font-mono font-bold text-emerald-300">
                        {delta.current_score}
                        <span className="text-sm text-slate-400 font-normal">/100</span>
                      </span>
                    </div>

                    <span
                      className={`px-3 py-1 rounded-full text-sm font-mono font-bold border ${
                        delta.score_delta >= 0
                          ? 'bg-emerald-500/20 text-emerald-300 border-emerald-400/50'
                          : 'bg-rose-500/20 text-rose-300 border-rose-400/50'
                      }`}
                    >
                      {delta.score_delta >= 0 ? `+${delta.score_delta}` : delta.score_delta} pts
                    </span>
                  </div>
                </div>

                {/* Per-Dimension Delta Bars */}
                <div className="rounded-xl border border-slate-800 bg-slate-900/65 p-3.5 space-y-3">
                  <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-300">
                    Dimension Score Changes
                  </div>
                  {(
                    [
                      ['Scientific Rigor', delta.dimension_deltas.scientific, '#06B6D4'],
                      ['Evidence Grounding', delta.dimension_deltas.evidence, '#10B981'],
                      ['Risk & Red-Team', delta.dimension_deltas.risk, '#F43F5E'],
                      ['Innovation', delta.dimension_deltas.innovation, '#F59E0B'],
                    ] as const
                  ).map(([label, dVal, accent]) => {
                    const positive = dVal >= 0;
                    const pct = Math.min(100, Math.abs(dVal) * 2.5);
                    return (
                      <div key={label} className="space-y-1">
                        <div className="flex items-center justify-between text-xs">
                          <span className="text-slate-300">{label}</span>
                          <span
                            className={`font-mono font-semibold ${
                              positive ? 'text-emerald-300' : 'text-rose-300'
                            }`}
                          >
                            {positive ? `+${dVal}` : dVal} pts
                          </span>
                        </div>
                        <div className="h-2 rounded-full bg-slate-800/90 overflow-hidden">
                          <motion.div
                            initial={{ width: 0 }}
                            animate={{ width: `${Math.max(6, pct)}%` }}
                            transition={{ duration: 0.6 }}
                            style={{ backgroundColor: positive ? accent : '#F43F5E' }}
                            className="h-full rounded-full"
                          />
                        </div>
                      </div>
                    );
                  })}
                </div>

                {/* Resolved vs Remaining Issues */}
                <div className="space-y-3">
                  <div className="rounded-xl border border-emerald-500/30 bg-emerald-500/5 p-3 space-y-2">
                    <div className="text-[11px] font-semibold uppercase tracking-wider text-emerald-300 flex items-center gap-1.5">
                      <CheckCircle2 className="w-3.5 h-3.5" />
                      Resolved Issues ({delta.resolved_issues?.length ?? 0})
                    </div>
                    {delta.resolved_issues?.length > 0 ? (
                      <ul className="space-y-1.5 text-xs text-slate-200">
                        {delta.resolved_issues.map((item, i) => (
                          <li key={i} className="flex items-start gap-2">
                            <Check className="w-3.5 h-3.5 text-emerald-400 shrink-0 mt-0.5" />
                            <span>{item}</span>
                          </li>
                        ))}
                      </ul>
                    ) : (
                      <p className="text-[11px] text-slate-400">No major resolved issues recorded.</p>
                    )}
                  </div>

                  <div className="rounded-xl border border-amber-500/30 bg-amber-500/5 p-3 space-y-2">
                    <div className="text-[11px] font-semibold uppercase tracking-wider text-amber-300 flex items-center gap-1.5">
                      <AlertTriangle className="w-3.5 h-3.5" />
                      Remaining Issues ({delta.remaining_issues?.length ?? 0})
                    </div>
                    {delta.remaining_issues?.length > 0 ? (
                      <ul className="space-y-1.5 text-xs text-slate-200">
                        {delta.remaining_issues.map((item, i) => (
                          <li key={i} className="flex items-start gap-2">
                            <span className="text-amber-400 mt-0.5">•</span>
                            <span>{item}</span>
                          </li>
                        ))}
                      </ul>
                    ) : (
                      <p className="text-[11px] text-emerald-300">All critical issues addressed!</p>
                    )}
                  </div>
                </div>
              </>
            )}
          </div>
        )}
      </div>
    </aside>
  );
};

function MethodRow({ label, value }: { label: string; value?: string | null }) {
  return (
    <div>
      <div className="text-[10px] font-mono uppercase text-slate-500">{label}</div>
      <div className="text-xs text-slate-200 mt-0.5">{value || 'Not specified'}</div>
    </div>
  );
}

function AgentFindingDetail({ finding }: { finding: AgentFinding }) {
  const id = normalizeAgentId(finding.agent_id) || 'agent_sci';
  const meta = AGENT_META[id];

  return (
    <div className="space-y-3.5">
      <div className="rounded-xl border border-slate-700/80 bg-[#0E1629] p-3.5 space-y-2">
        <div className="flex items-center justify-between gap-2">
          <div>
            <div className="text-sm font-semibold text-slate-100 flex items-center gap-2">
              <span
                style={{ backgroundColor: meta.accentHex }}
                className="w-2.5 h-2.5 rounded-full"
              />
              {finding.agent_name}
            </div>
            <div className="text-[11px] text-slate-400">{meta.role}</div>
          </div>
          <div className="text-right">
            <div className={`text-xl font-mono font-bold ${scoreColorClass(finding.score)}`}>
              {finding.score}
              <span className="text-xs text-slate-500 font-normal">/100</span>
            </div>
            <span
              className={`inline-block px-1.5 py-0.5 rounded text-[9px] font-mono uppercase border ${
                SEVERITY_STYLES[finding.severity]
              }`}
            >
              {finding.severity}
            </span>
          </div>
        </div>
        <p className="text-xs text-slate-200 leading-relaxed pt-1">{finding.summary}</p>
      </div>

      {/* Per-Claim Assessments */}
      <div className="space-y-2">
        <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-300">
          Per-Claim Assessments ({finding.claim_assessments?.length ?? 0})
        </div>
        {(finding.claim_assessments || []).map((ca, idx) => (
          <div
            key={`${ca.claim_id}-${idx}`}
            className="rounded-xl border border-slate-800 bg-slate-900/65 p-3 space-y-2"
          >
            <div className="flex items-center justify-between gap-2">
              <span className="px-2 py-0.5 rounded text-[10px] font-mono font-semibold bg-slate-800 text-slate-200 border border-slate-700">
                {ca.claim_id}
              </span>
              <div className="flex items-center gap-1.5">
                <span
                  className={`px-1.5 py-0.5 rounded text-[9px] font-mono uppercase border ${
                    STANCE_STYLES[ca.stance] || STANCE_STYLES.question
                  }`}
                >
                  {ca.stance}
                </span>
                <span
                  className={`px-1.5 py-0.5 rounded text-[9px] font-mono uppercase border ${
                    SEVERITY_STYLES[ca.severity]
                  }`}
                >
                  {ca.severity}
                </span>
              </div>
            </div>
            <p className="text-xs text-slate-200 leading-relaxed">{ca.rationale}</p>
            {ca.citations && ca.citations.length > 0 && (
              <div className="flex flex-wrap gap-1.5">
                {ca.citations.map((cit, ci) =>
                  cit.url ? (
                    <a
                      key={ci}
                      href={cit.url}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="inline-flex items-center gap-1 px-2 py-0.5 rounded text-[10px] bg-emerald-500/10 text-emerald-300 border border-emerald-500/30 hover:bg-emerald-500/20"
                    >
                      <ExternalLink className="w-2.5 h-2.5" />
                      <span className="truncate max-w-[210px]">{cit.title}</span>
                    </a>
                  ) : (
                    <span
                      key={ci}
                      className="px-2 py-0.5 rounded text-[10px] bg-slate-800 text-slate-300 border border-slate-700"
                    >
                      {cit.title}
                    </span>
                  )
                )}
              </div>
            )}
          </div>
        ))}
      </div>

      {/* Recommendations */}
      {finding.recommendations?.length > 0 && (
        <div className="rounded-xl border border-slate-800 bg-slate-900/65 p-3 space-y-1.5">
          <div className="text-[11px] font-semibold uppercase tracking-wider text-cyan-300">
            Recommendations
          </div>
          <ul className="space-y-1.5 text-xs text-slate-300">
            {finding.recommendations.map((rec, i) => (
              <li key={i} className="flex items-start gap-2">
                <span className="text-cyan-400 mt-0.5">→</span>
                <span>{rec}</span>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}
