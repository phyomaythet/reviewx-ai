import React from 'react';
import { Handle, Position, type Node, type NodeProps } from '@xyflow/react';
import { AnimatePresence, motion } from 'framer-motion';
import { CheckCircle2, Swords, Volume2 } from 'lucide-react';
import { AGENT_META, scoreColorClass, SEVERITY_STYLES } from '../../constants/agents';
import type { AgentNodeId, NodeRuntimeInfo } from '../../types/review';
import { CuteAgentAvatar } from '../avatars/CuteAgentAvatar';

export interface AgentNodeData extends Record<string, unknown> {
  agentId: AgentNodeId;
  runtime: NodeRuntimeInfo;
  selectedNode: boolean;
  isSpeaking: boolean;
}

export type CustomAgentNode = Node<AgentNodeData, 'agentNode'>;

export const AgentNode: React.FC<NodeProps<CustomAgentNode>> = ({ data }) => {
  const { agentId, runtime, selectedNode, isSpeaking } = data;
  const meta = AGENT_META[agentId];
  const effectiveState = isSpeaking ? 'speaking' : runtime.state;

  const isWide = agentId === 'orchestrator' || agentId === 'debate_arena' || agentId === 'agent_chair';
  const isDebateArena = agentId === 'debate_arena';

  const isActive = effectiveState === 'active';
  const isDebating = effectiveState === 'debating';
  const isComplete = effectiveState === 'complete';

  const borderStyle = isSpeaking
    ? 'border-violet-400 ring-2 ring-violet-400/50'
    : isDebating
      ? 'border-orange-400 ring-2 ring-rose-500/45'
      : isActive
        ? `${meta.ringClass} ring-2`
        : selectedNode
          ? 'border-slate-300/80 ring-2 ring-indigo-400/40'
          : isComplete
            ? 'border-slate-600/90'
            : 'border-slate-800/90 hover:border-slate-600/80';

  const boxShadow = isSpeaking
    ? '0 0 34px rgba(139, 92, 246, 0.6)'
    : isDebating
      ? '0 0 34px rgba(244, 63, 94, 0.45), 0 0 18px rgba(245, 158, 11, 0.35)'
      : isActive
        ? meta.glowShadow
        : selectedNode
          ? '0 0 22px rgba(99, 102, 241, 0.25)'
          : '0 8px 24px rgba(0, 0, 0, 0.4)';

  const showLiveBubble =
    !isDebateArena && (isActive || isDebating || isSpeaking) && Boolean(runtime.subtitle);

  return (
    <motion.div
      initial={{ opacity: 0, scale: 0.96 }}
      animate={{
        opacity: 1,
        scale: isSpeaking ? 1.04 : isDebating ? 1.03 : isActive ? 1.02 : 1,
      }}
      transition={{ duration: 0.25, ease: 'easeOut' }}
      style={{ boxShadow }}
      className={`relative rounded-2xl border bg-[#0C1324]/95 backdrop-blur-xl transition-colors cursor-pointer select-none ${borderStyle} ${
        isWide ? 'w-[310px] px-4 py-3' : 'w-[224px] px-3.5 py-2.5'
      }`}
    >
      {/* Compact live speech/thought bubble above active/debating/speaking node */}
      <AnimatePresence>
        {showLiveBubble && (
          <motion.div
            initial={{ opacity: 0, y: 6, scale: 0.92 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={{ opacity: 0, y: 4, scale: 0.92 }}
            style={{
              borderColor: isDebating ? '#FB7185' : isSpeaking ? '#A78BFA' : `${meta.accentHex}88`,
            }}
            className="pointer-events-none absolute -top-11 left-1/2 -translate-x-1/2 max-w-[230px] w-max px-2.5 py-1 rounded-xl border bg-[#0A1124] text-[10px] text-slate-100 shadow-xl truncate z-30"
          >
            <span
              style={{ color: isDebating ? '#FDA4AF' : isSpeaking ? '#C4B5FD' : meta.accentHex }}
              className="font-mono font-bold mr-1"
            >
              {isSpeaking ? 'AUDIO:' : isDebating ? 'DEBATE:' : 'LIVE:'}
            </span>
            <span>{isSpeaking ? 'Narrating via Gemini Audio…' : runtime.subtitle}</span>
          </motion.div>
        )}
      </AnimatePresence>

      {/* Pulsing ambient aura for active / debating / speaking */}
      {(isActive || isDebating || isSpeaking) && (
        <motion.div
          aria-hidden
          animate={{ opacity: [0.25, 0.65, 0.25], scale: [1, 1.03, 1] }}
          transition={{ duration: isDebating ? 1.1 : 1.8, repeat: Infinity, ease: 'easeInOut' }}
          style={{
            borderColor: isSpeaking ? '#8B5CF6' : isDebating ? '#F43F5E' : meta.accentHex,
          }}
          className="pointer-events-none absolute -inset-[3px] rounded-[18px] border opacity-40"
        />
      )}

      {/* Connection Handles */}
      <Handle
        type="target"
        position={Position.Top}
        id="top"
        className="!w-2.5 !h-2.5 !bg-slate-700 !border-2 !border-slate-900"
      />
      <Handle
        type="source"
        position={Position.Bottom}
        id="bottom"
        className="!w-2.5 !h-2.5 !bg-slate-700 !border-2 !border-slate-900"
      />
      <Handle
        type="source"
        position={Position.Right}
        id="right"
        className="!w-2 !h-2 !bg-transparent !border-0"
      />
      <Handle
        type="target"
        position={Position.Left}
        id="left"
        className="!w-2 !h-2 !bg-transparent !border-0"
      />

      {/* Top Row: Cute Mascot Avatar + Name + Status/Score Pill */}
      <div className="flex items-start justify-between gap-2">
        <div className="flex items-center gap-2 min-w-0">
          {isDebateArena ? (
            <div
              style={{
                backgroundColor: `${meta.accentHex}1F`,
                borderColor: `${meta.accentHex}55`,
                color: meta.accentHex,
              }}
              className="w-9 h-9 rounded-xl border flex items-center justify-center shrink-0"
            >
              <Swords className="w-4 h-4" />
            </div>
          ) : (
            <CuteAgentAvatar agentId={agentId} state={effectiveState} size={42} />
          )}
          <div className="min-w-0">
            <div className="text-xs font-semibold text-slate-100 truncate flex items-center gap-1.5">
              <span>{isDebateArena ? meta.name : meta.mascotName}</span>
              {!isDebateArena && (
                <span className="text-[9.5px] font-normal text-slate-400 truncate">
                  · {meta.shortName}
                </span>
              )}
            </div>
            <div className="text-[10px] text-slate-400 truncate">{meta.role}</div>
          </div>
        </div>

        {/* Right Badge: Speaking EQ / Score Pill / Active Dot */}
        <div className="shrink-0 flex items-center gap-1">
          {isSpeaking ? (
            <div className="flex items-end gap-[2px] h-4 px-1.5 py-0.5 rounded-md bg-violet-500/25 border border-violet-400/50">
              <Volume2 className="w-3 h-3 text-violet-300 mr-0.5 self-center" />
              <span className="w-[2px] h-3 bg-violet-300 rounded-full eq-bar-1 origin-bottom" />
              <span className="w-[2px] h-3 bg-cyan-300 rounded-full eq-bar-2 origin-bottom" />
              <span className="w-[2px] h-3 bg-violet-300 rounded-full eq-bar-3 origin-bottom" />
            </div>
          ) : typeof runtime.score === 'number' ? (
            <div
              className={`px-2 py-0.5 rounded-lg text-xs font-mono font-bold bg-slate-900/90 border border-slate-700/80 ${scoreColorClass(
                runtime.score
              )}`}
            >
              {runtime.score}
              <span className="text-[9px] text-slate-500 font-normal">/100</span>
            </div>
          ) : isDebating ? (
            <span className="px-1.5 py-0.5 rounded-md text-[9px] font-mono font-semibold uppercase tracking-wider bg-rose-500/20 text-rose-300 border border-rose-500/40 animate-pulse">
              Debate
            </span>
          ) : isActive ? (
            <span className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded-md text-[9px] font-mono uppercase bg-indigo-500/20 text-indigo-300 border border-indigo-400/40">
              <span className="w-1.5 h-1.5 rounded-full bg-cyan-400 animate-ping" />
              Live
            </span>
          ) : isComplete ? (
            <CheckCircle2 className="w-4 h-4 text-emerald-400" />
          ) : (
            <span className="w-2 h-2 rounded-full bg-slate-700" />
          )}
        </div>
      </div>

      {/* Debate Arena Round Progress & Conflict Pill */}
      {isDebateArena && (runtime.round || runtime.conflictClaim) && (
        <div className="mt-2.5 pt-2 border-t border-slate-800/80 flex items-center justify-between gap-2">
          <div className="flex items-center gap-1">
            {[1, 2, 3].map((r) => {
              const reached = (runtime.round || 0) >= r;
              const current = runtime.round === r && !runtime.resolved;
              return (
                <span
                  key={r}
                  className={`px-1.5 py-0.5 rounded text-[10px] font-mono border transition-colors ${
                    current
                      ? 'bg-orange-500/30 border-orange-400 text-orange-200 font-semibold'
                      : reached
                        ? 'bg-rose-500/20 border-rose-500/40 text-rose-200'
                        : 'bg-slate-900/70 border-slate-800 text-slate-500'
                  }`}
                >
                  R{r}/3
                </span>
              );
            })}
          </div>
          {runtime.conflictClaim && (
            <span className="px-2 py-0.5 rounded-full text-[10px] font-mono bg-amber-500/15 text-amber-300 border border-amber-500/35 truncate max-w-[130px]">
              Claim {runtime.conflictClaim}
            </span>
          )}
        </div>
      )}

      {/* Subtitle / Live Status / Severity */}
      <div className="mt-2 flex items-center justify-between gap-2">
        <p className="text-[11px] text-slate-300/90 leading-snug line-clamp-2 flex-1">
          {isSpeaking ? 'Narrating via Gemini Audio…' : runtime.subtitle || 'Standby'}
        </p>
        {runtime.severity && (
          <span
            className={`shrink-0 px-1.5 py-0.5 rounded text-[9px] font-mono font-semibold uppercase border ${
              SEVERITY_STYLES[runtime.severity]
            }`}
          >
            {runtime.severity}
          </span>
        )}
      </div>
    </motion.div>
  );
};
