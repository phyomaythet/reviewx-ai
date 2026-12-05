import React, { useMemo } from 'react';
import {
  Background,
  BackgroundVariant,
  Controls,
  ReactFlow,
  type EdgeTypes,
  type NodeTypes,
} from '@xyflow/react';
import '@xyflow/react/dist/style.css';
import { Activity, Swords } from 'lucide-react';
import { AGENT_META, SPECIALIST_IDS } from '../constants/agents';
import type { ActiveDebateEdge, AgentNodeId, NodeRuntimeInfo } from '../types/review';
import { AgentNode, type CustomAgentNode } from './graph/AgentNode';
import { AnimatedEdge, type CustomAnimatedEdge } from './graph/AnimatedEdge';

interface AgentGraphProps {
  nodeStates: Record<AgentNodeId, NodeRuntimeInfo>;
  activeEdgeIds: string[];
  debateEdges: ActiveDebateEdge[];
  selectedNodeId: AgentNodeId | null;
  speakingAgentId: AgentNodeId | null;
  pipelineStage: string;
  isRunning: boolean;
  onSelectNode: (nodeId: AgentNodeId) => void;
}

const NODE_POSITIONS: Record<AgentNodeId, { x: number; y: number }> = {
  orchestrator: { x: 350, y: 18 },
  agent_sci: { x: 16, y: 188 },
  agent_evi: { x: 264, y: 188 },
  agent_risk: { x: 512, y: 188 },
  agent_inn: { x: 760, y: 188 },
  debate_arena: { x: 350, y: 374 },
  agent_chair: { x: 350, y: 548 },
};

const nodeTypes: NodeTypes = {
  agentNode: AgentNode,
};

const edgeTypes: EdgeTypes = {
  animatedEdge: AnimatedEdge,
};

export const AgentGraph: React.FC<AgentGraphProps> = ({
  nodeStates,
  activeEdgeIds,
  debateEdges,
  selectedNodeId,
  speakingAgentId,
  pipelineStage,
  isRunning,
  onSelectNode,
}) => {
  const nodes = useMemo<CustomAgentNode[]>(() => {
    const ids: AgentNodeId[] = [
      'orchestrator',
      'agent_sci',
      'agent_evi',
      'agent_risk',
      'agent_inn',
      'debate_arena',
      'agent_chair',
    ];
    return ids.map((id) => ({
      id,
      type: 'agentNode',
      position: NODE_POSITIONS[id],
      draggable: false,
      selectable: true,
      data: {
        agentId: id,
        runtime: nodeStates[id],
        selectedNode: selectedNodeId === id,
        isSpeaking: speakingAgentId === id,
      },
    }));
  }, [nodeStates, selectedNodeId, speakingAgentId]);

  const edges = useMemo<CustomAnimatedEdge[]>(() => {
    const staticEdges: CustomAnimatedEdge[] = [];

    // Orchestrator -> 4 specialists
    for (const specId of SPECIALIST_IDS) {
      const edgeId = `orchestrator->${specId}`;
      const isActive =
        activeEdgeIds.includes(edgeId) ||
        nodeStates[specId].state === 'active';
      staticEdges.push({
        id: edgeId,
        source: 'orchestrator',
        target: specId,
        sourceHandle: 'bottom',
        targetHandle: 'top',
        type: 'animatedEdge',
        data: {
          active: isActive,
          color: AGENT_META[specId].accentHex,
        },
      });
    }

    // 4 specialists -> Debate Arena
    for (const specId of SPECIALIST_IDS) {
      const edgeId = `${specId}->debate_arena`;
      const isActive =
        activeEdgeIds.includes(edgeId) ||
        nodeStates.debate_arena.state === 'debating';
      staticEdges.push({
        id: edgeId,
        source: specId,
        target: 'debate_arena',
        sourceHandle: 'bottom',
        targetHandle: 'top',
        type: 'animatedEdge',
        data: {
          active: isActive,
          color: nodeStates.debate_arena.state === 'debating' ? '#FB923C' : AGENT_META[specId].accentHex,
        },
      });
    }

    // Debate Arena -> Review Chair
    const chairEdgeId = 'debate_arena->agent_chair';
    const chairActive =
      activeEdgeIds.includes(chairEdgeId) ||
      nodeStates.agent_chair.state === 'active';
    staticEdges.push({
      id: chairEdgeId,
      source: 'debate_arena',
      target: 'agent_chair',
      sourceHandle: 'bottom',
      targetHandle: 'top',
      type: 'animatedEdge',
      data: {
        active: chairActive,
        color: '#8B5CF6',
      },
    });

    // Dynamic cross-agent debate edges showing CHALLENGE / COUNTER / VERIFY pills
    const latestDebateEdges = debateEdges.slice(-3).map<CustomAnimatedEdge>((de) => {
      const sourceX = NODE_POSITIONS[de.source].x;
      const targetX = NODE_POSITIONS[de.target].x;
      const goRight = sourceX <= targetX;
      return {
        id: de.id,
        source: de.source,
        target: de.target,
        sourceHandle: goRight ? 'right' : 'left',
        targetHandle: goRight ? 'left' : 'right',
        type: 'animatedEdge',
        zIndex: 20,
        data: {
          active: true,
          isDebate: true,
          label: `R${de.round} · ${de.label}`,
          stance: de.stance,
        },
      };
    });

    return [...staticEdges, ...latestDebateEdges];
  }, [activeEdgeIds, debateEdges, nodeStates]);

  const debateActive = nodeStates.debate_arena.state === 'debating';

  return (
    <div className="relative flex-1 h-full w-full bg-[#070B14] overflow-hidden">
      {/* Subtle radial ambient glow */}
      <div
        aria-hidden
        className="pointer-events-none absolute inset-0"
        style={{
          background:
            'radial-gradient(ellipse 65% 50% at 50% 42%, rgba(99, 102, 241, 0.08), transparent 70%)',
        }}
      />

      {/* Top-Left Live Mission Status Bar */}
      <div className="absolute top-3.5 left-3.5 z-10 flex items-center gap-2 pointer-events-none">
        <div className="pointer-events-auto mission-card rounded-xl px-3 py-1.5 flex items-center gap-2.5 shadow-lg">
          {debateActive ? (
            <Swords className="w-3.5 h-3.5 text-orange-400 animate-pulse" />
          ) : (
            <Activity
              className={`w-3.5 h-3.5 ${isRunning ? 'text-cyan-400 animate-pulse' : 'text-indigo-400'}`}
            />
          )}
          <div className="flex items-center gap-2">
            <span className="text-[11px] font-mono uppercase tracking-wider text-slate-400">
              Status
            </span>
            <span className="text-xs font-medium text-slate-100">{pipelineStage}</span>
          </div>
        </div>
      </div>

      {/* Top-Right Hint (removed so View Mode Switcher sits cleanly at top-right) */}

      {/* Main React Flow Canvas */}
      <ReactFlow
        nodes={nodes}
        edges={edges}
        nodeTypes={nodeTypes}
        edgeTypes={edgeTypes}
        onNodeClick={(_, node) => onSelectNode(node.id as AgentNodeId)}
        fitView
        fitViewOptions={{ padding: 0.16, maxZoom: 1.08 }}
        minZoom={0.45}
        maxZoom={1.5}
        nodesDraggable={false}
        nodesConnectable={false}
        proOptions={{ hideAttribution: true }}
      >
        <Background
          variant={BackgroundVariant.Dots}
          gap={22}
          size={1.2}
          color="rgba(148, 163, 184, 0.18)"
        />
        <Controls position="bottom-left" showInteractive={false} />
      </ReactFlow>

      {/* Bottom-Right Compact Legend */}
      <div className="absolute bottom-3.5 right-3.5 z-10 hidden sm:flex items-center gap-3 mission-card rounded-xl px-3 py-1.5 text-[10px] font-mono text-slate-400">
        <span className="flex items-center gap-1.5">
          <span className="w-2 h-2 rounded-full bg-cyan-400" />
          Active
        </span>
        <span className="flex items-center gap-1.5">
          <span className="w-2 h-2 rounded-full bg-rose-500" />
          Challenge
        </span>
        <span className="flex items-center gap-1.5">
          <span className="w-2 h-2 rounded-full bg-amber-400" />
          Counter
        </span>
        <span className="flex items-center gap-1.5">
          <span className="w-2 h-2 rounded-full bg-emerald-400" />
          Verify / Done
        </span>
        <span className="flex items-center gap-1.5">
          <span className="w-2 h-2 rounded-full bg-violet-400" />
          Speaking
        </span>
      </div>
    </div>
  );
};
