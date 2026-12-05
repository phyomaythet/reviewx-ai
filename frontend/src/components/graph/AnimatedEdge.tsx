import React from 'react';
import {
  BaseEdge,
  EdgeLabelRenderer,
  getBezierPath,
  type Edge,
  type EdgeProps,
} from '@xyflow/react';

export interface AnimatedEdgeData extends Record<string, unknown> {
  active?: boolean;
  isDebate?: boolean;
  label?: string;
  stance?: string;
  color?: string;
}

export type CustomAnimatedEdge = Edge<AnimatedEdgeData, 'animatedEdge'>;

function stanceColors(stance?: string): { stroke: string; badge: string } {
  const s = (stance || '').toLowerCase();
  if (s === 'challenge') {
    return {
      stroke: '#F43F5E',
      badge: 'bg-rose-500/25 text-rose-200 border-rose-400/60 shadow-[0_0_12px_rgba(244,63,94,0.45)]',
    };
  }
  if (s === 'counter') {
    return {
      stroke: '#F59E0B',
      badge: 'bg-amber-500/25 text-amber-200 border-amber-400/60 shadow-[0_0_12px_rgba(245,158,11,0.45)]',
    };
  }
  if (s === 'verify') {
    return {
      stroke: '#10B981',
      badge: 'bg-emerald-500/25 text-emerald-200 border-emerald-400/60 shadow-[0_0_12px_rgba(16,185,129,0.45)]',
    };
  }
  return {
    stroke: '#6366F1',
    badge: 'bg-indigo-500/25 text-indigo-200 border-indigo-400/60',
  };
}

export const AnimatedEdge: React.FC<EdgeProps<CustomAnimatedEdge>> = ({
  id,
  sourceX,
  sourceY,
  targetX,
  targetY,
  sourcePosition,
  targetPosition,
  data,
}) => {
  const active = Boolean(data?.active);
  const isDebate = Boolean(data?.isDebate);
  const stanceStyle = stanceColors(data?.stance);

  const strokeColor = isDebate
    ? stanceStyle.stroke
    : active
      ? data?.color || '#38BDF8'
      : '#334155';

  // Give cross-agent horizontal debate edges a smooth upward arc so they don't collide with node cards
  const curvature = isDebate ? 0.45 : 0.25;
  const [edgePath, labelX, labelY] = getBezierPath({
    sourceX,
    sourceY,
    sourcePosition,
    targetX,
    targetY,
    targetPosition,
    curvature,
  });

  return (
    <>
      {/* Subtle glow underlay when active or debating */}
      {(active || isDebate) && (
        <path
          d={edgePath}
          fill="none"
          stroke={strokeColor}
          strokeWidth={isDebate ? 6 : 5}
          strokeOpacity={0.22}
          className="pointer-events-none"
        />
      )}

      <BaseEdge
        id={id}
        path={edgePath}
        style={{
          stroke: strokeColor,
          strokeWidth: isDebate ? 2.4 : active ? 2.2 : 1.35,
          strokeDasharray: active || isDebate ? '6 6' : undefined,
          opacity: active || isDebate ? 1 : 0.5,
        }}
        className={active || isDebate ? 'edge-dash-animated' : ''}
      />

      {/* Travelling luminous pulse orb along active/debate edges */}
      {(active || isDebate) && (
        <circle r={isDebate ? 4 : 3.2} fill={strokeColor} filter="drop-shadow(0 0 6px currentColor)">
          <animateMotion dur={isDebate ? '1.35s' : '1.6s'} repeatCount="indefinite" path={edgePath} />
        </circle>
      )}

      {/* Directional Message Pill */}
      {data?.label && (
        <EdgeLabelRenderer>
          <div
            style={{
              position: 'absolute',
              transform: `translate(-50%, -50%) translate(${labelX}px, ${labelY}px)`,
              pointerEvents: 'none',
            }}
            className={`px-2 py-0.5 rounded-full text-[9px] font-mono font-bold tracking-wider uppercase border backdrop-blur-md ${stanceStyle.badge}`}
          >
            {data.label}
          </div>
        </EdgeLabelRenderer>
      )}
    </>
  );
};
