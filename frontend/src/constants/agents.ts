import type { AgentNodeId, Severity } from '../types/review';

export interface AgentMeta {
  id: AgentNodeId;
  name: string;
  mascotName: string;
  shortName: string;
  role: string;
  dimension?: 'scientific' | 'evidence' | 'risk' | 'innovation';
  accent: string;
  accentHex: string;
  ringClass: string;
  bgTintClass: string;
  badgeClass: string;
  textClass: string;
  glowShadow: string;
  speechPitch: number;
  speechRate: number;
}

export const AGENT_META: Record<AgentNodeId, AgentMeta> = {
  orchestrator: {
    id: 'orchestrator',
    name: 'Orchestrator',
    mascotName: 'Orbi',
    shortName: 'Orchestrator',
    role: 'Document Parser & Claim Extractor',
    accent: 'indigo',
    accentHex: '#6366F1',
    ringClass: 'ring-indigo-500/60 border-indigo-400/70',
    bgTintClass: 'bg-indigo-500/10',
    badgeClass: 'bg-indigo-500/20 text-indigo-300 border-indigo-500/40',
    textClass: 'text-indigo-400',
    glowShadow: '0 0 28px rgba(99, 102, 241, 0.38)',
    speechPitch: 1.0,
    speechRate: 0.96,
  },
  agent_sci: {
    id: 'agent_sci',
    name: 'Scientific Reviewer',
    mascotName: 'Dr. Sci',
    shortName: 'Scientific',
    role: 'Methodology, Rigor & Statistical Validity',
    dimension: 'scientific',
    accent: 'cyan',
    accentHex: '#06B6D4',
    ringClass: 'ring-cyan-400/60 border-cyan-400/70',
    bgTintClass: 'bg-cyan-500/10',
    badgeClass: 'bg-cyan-500/20 text-cyan-300 border-cyan-500/40',
    textClass: 'text-cyan-400',
    glowShadow: '0 0 28px rgba(6, 182, 212, 0.38)',
    speechPitch: 0.98,
    speechRate: 0.96,
  },
  agent_evi: {
    id: 'agent_evi',
    name: 'Evidence Reviewer',
    mascotName: 'Scout Evi',
    shortName: 'Evidence',
    role: 'Search-Grounded Literature & Citations',
    dimension: 'evidence',
    accent: 'emerald',
    accentHex: '#10B981',
    ringClass: 'ring-emerald-400/60 border-emerald-400/70',
    bgTintClass: 'bg-emerald-500/10',
    badgeClass: 'bg-emerald-500/20 text-emerald-300 border-emerald-500/40',
    textClass: 'text-emerald-400',
    glowShadow: '0 0 28px rgba(16, 185, 129, 0.38)',
    speechPitch: 1.02,
    speechRate: 0.97,
  },
  agent_risk: {
    id: 'agent_risk',
    name: 'Risk & Red-Team',
    mascotName: 'Red Risk',
    shortName: 'Risk / Red-Team',
    role: 'Failure Modes, Leakage & Safety Audit',
    dimension: 'risk',
    accent: 'rose',
    accentHex: '#F43F5E',
    ringClass: 'ring-rose-400/60 border-rose-400/70',
    bgTintClass: 'bg-rose-500/10',
    badgeClass: 'bg-rose-500/20 text-rose-300 border-rose-500/40',
    textClass: 'text-rose-400',
    glowShadow: '0 0 28px rgba(244, 63, 94, 0.42)',
    speechPitch: 0.95,
    speechRate: 0.95,
  },
  agent_inn: {
    id: 'agent_inn',
    name: 'Innovation Reviewer',
    mascotName: 'Spark Inn',
    shortName: 'Innovation',
    role: 'Novelty, Impact & Feasibility',
    dimension: 'innovation',
    accent: 'amber',
    accentHex: '#F59E0B',
    ringClass: 'ring-amber-400/60 border-amber-400/70',
    bgTintClass: 'bg-amber-500/10',
    badgeClass: 'bg-amber-500/20 text-amber-300 border-amber-500/40',
    textClass: 'text-amber-400',
    glowShadow: '0 0 28px rgba(245, 158, 11, 0.38)',
    speechPitch: 1.04,
    speechRate: 0.99,
  },
  debate_arena: {
    id: 'debate_arena',
    name: 'Adversarial Debate Engine',
    mascotName: 'Debate Arena',
    shortName: 'Debate Arena',
    role: 'Cross-Agent Conflict & Verification',
    accent: 'orange',
    accentHex: '#FB923C',
    ringClass: 'ring-orange-400/70 border-rose-400/70',
    bgTintClass: 'bg-gradient-to-r from-amber-500/10 via-rose-500/10 to-amber-500/10',
    badgeClass: 'bg-orange-500/20 text-orange-300 border-orange-500/40',
    textClass: 'text-orange-400',
    glowShadow: '0 0 32px rgba(251, 146, 60, 0.44)',
    speechPitch: 0.99,
    speechRate: 0.96,
  },
  agent_chair: {
    id: 'agent_chair',
    name: 'Review Chair',
    mascotName: 'Chair Aura',
    shortName: 'Review Chair',
    role: 'Consensus & Readiness Score',
    accent: 'violet',
    accentHex: '#8B5CF6',
    ringClass: 'ring-violet-400/65 border-violet-400/75',
    bgTintClass: 'bg-violet-500/10',
    badgeClass: 'bg-violet-500/20 text-violet-300 border-violet-500/40',
    textClass: 'text-violet-400',
    glowShadow: '0 0 30px rgba(139, 92, 246, 0.45)',
    speechPitch: 0.97,
    speechRate: 0.94,
  },
};

export const SPECIALIST_IDS: AgentNodeId[] = ['agent_sci', 'agent_evi', 'agent_risk', 'agent_inn'];

export function normalizeAgentId(raw?: string | null): AgentNodeId | null {
  if (!raw) return null;
  const cleaned = raw.trim().toLowerCase();
  if (cleaned in AGENT_META) return cleaned as AgentNodeId;
  if (cleaned.includes('sci')) return 'agent_sci';
  if (cleaned.includes('evi')) return 'agent_evi';
  if (cleaned.includes('risk') || cleaned.includes('red')) return 'agent_risk';
  if (cleaned.includes('inn')) return 'agent_inn';
  if (cleaned.includes('chair')) return 'agent_chair';
  if (cleaned.includes('debate')) return 'debate_arena';
  if (cleaned.includes('orch')) return 'orchestrator';
  return null;
}

export const SEVERITY_STYLES: Record<Severity, string> = {
  low: 'bg-emerald-500/15 text-emerald-300 border-emerald-500/35',
  medium: 'bg-amber-500/15 text-amber-300 border-amber-500/35',
  high: 'bg-orange-500/20 text-orange-300 border-orange-500/40',
  critical: 'bg-rose-500/20 text-rose-300 border-rose-500/45',
};

export function scoreColorClass(score: number): string {
  if (score >= 80) return 'text-emerald-400';
  if (score >= 65) return 'text-cyan-400';
  if (score >= 50) return 'text-amber-400';
  return 'text-rose-400';
}

export function scoreStrokeHex(score: number): string {
  if (score >= 80) return '#10B981';
  if (score >= 65) return '#06B6D4';
  if (score >= 50) return '#F59E0B';
  return '#F43F5E';
}
