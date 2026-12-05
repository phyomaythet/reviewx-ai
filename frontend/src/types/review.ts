export type Severity = 'low' | 'medium' | 'high' | 'critical';
export type RiskLevel = 'low' | 'medium' | 'high';
export type Stance = 'support' | 'question' | 'refute';
export type DebateStance = 'challenge' | 'counter' | 'verify';
export type Priority = 'P0' | 'P1' | 'P2';

export type AgentNodeId =
  | 'orchestrator'
  | 'agent_sci'
  | 'agent_evi'
  | 'agent_risk'
  | 'agent_inn'
  | 'debate_arena'
  | 'agent_chair';

export type NodeVisualState = 'idle' | 'active' | 'debating' | 'complete' | 'speaking' | 'error';

export type InspectorTab = 'feed' | 'agent' | 'claims' | 'verdict' | 'delta';

export interface HealthStatus {
  status: string;
  mode: 'live' | 'simulation';
  model: string;
  tts_model: string;
  audio_available: boolean;
}

export interface SampleProposal {
  id: string;
  title: string;
  domain: string;
  description: string;
  content: string;
  revised_content: string;
}

export interface UploadResponse {
  filename: string;
  format: string;
  title?: string | null;
  content: string;
  char_count: number;
}

export type ExportFormat = 'md' | 'docx' | 'pdf';

export interface ExportProposalRequest {
  title: string;
  content: string;
  format: ExportFormat;
  session_id?: string | null;
  include_review_appendix?: boolean;
}

export interface Claim {
  id: string;
  text: string;
  metric?: string | null;
  category?: string | null;
}

export interface Methodology {
  dataset_size?: string | null;
  validation_strategy?: string | null;
  model_architecture?: string | null;
  baselines?: string[];
}

export interface Assumption {
  id: string;
  text: string;
  risk_level: RiskLevel;
}

export interface ExtractedProposal {
  claims: Claim[];
  methodology: Methodology;
  assumptions: Assumption[];
}

export interface Citation {
  title: string;
  url?: string | null;
}

export interface ClaimAssessment {
  claim_id: string;
  stance: Stance;
  severity: Severity;
  rationale: string;
  citations?: Citation[];
}

export interface AgentFinding {
  agent_id: string;
  agent_name: string;
  dimension: string;
  score: number;
  severity: Severity;
  summary: string;
  claim_assessments: ClaimAssessment[];
  recommendations: string[];
}

export interface DebateTurn {
  turn_id: string;
  round: number;
  claim_id: string;
  from_agent: string;
  to_agent: string;
  stance: DebateStance | string;
  message: string;
  citations?: Citation[];
}

export interface PrioritizedRevision {
  id: string;
  priority: Priority;
  title: string;
  rationale: string;
  suggested_edit: string;
  target_section?: string | null;
}

export interface DimensionScores {
  scientific: number;
  evidence: number;
  risk: number;
  innovation: number;
}

export interface ChairVerdict {
  readiness_score: number;
  dimension_scores: DimensionScores;
  executive_summary: string;
  consensus_points: string[];
  unresolved_risks: string[];
  prioritized_revisions: PrioritizedRevision[];
}

export interface VersionDelta {
  previous_session_id: string;
  previous_version: number;
  current_version: number;
  previous_score: number;
  current_score: number;
  score_delta: number;
  dimension_deltas: DimensionScores;
  resolved_issues: string[];
  remaining_issues: string[];
}

export type ReviewEventType =
  | 'session_started'
  | 'ingestion_started'
  | 'extraction_completed'
  | 'agent_started'
  | 'agent_thinking'
  | 'agent_completed'
  | 'debate_triggered'
  | 'debate_turn'
  | 'debate_resolved'
  | 'chair_started'
  | 'chair_completed'
  | 'delta_computed'
  | 'review_completed'
  | 'error';

export interface ReviewEvent {
  id: string;
  type: ReviewEventType | string;
  timestamp: string;
  agent_id?: string | null;
  payload: Record<string, unknown>;
}

export interface ReviewSession {
  session_id: string;
  version: number;
  parent_session_id?: string | null;
  title: string;
  content: string;
  status: string;
  created_at: string;
  extracted?: ExtractedProposal | null;
  findings: AgentFinding[];
  debates: DebateTurn[];
  verdict?: ChairVerdict | null;
  delta?: VersionDelta | null;
  events?: ReviewEvent[];
}

export interface AudioSegment {
  speaker_id: string;
  speaker_name: string;
  text: string;
}

export interface AudioBriefingResponse {
  session_id: string;
  mode: 'summary' | 'debate';
  audio_base64?: string | null;
  mime_type?: string | null;
  fallback_speech: boolean;
  audio_source?: 'gemini_live' | 'gemini_tts' | 'browser_speech' | string | null;
  fallback_reason?: string | null;
  segments: AudioSegment[];
}

export interface TranscribeResponse {
  transcript: string;
  suggested_revision?: string | null;
  mode: 'live' | 'simulation';
}

export interface ActiveDebateEdge {
  id: string;
  source: AgentNodeId;
  target: AgentNodeId;
  label: string;
  stance: DebateStance | string;
  round: number;
  claimId: string;
}

export interface NodeRuntimeInfo {
  state: NodeVisualState;
  subtitle?: string;
  score?: number;
  severity?: Severity;
  round?: number;
  maxRounds?: number;
  conflictClaim?: string;
  resolved?: boolean;
}
