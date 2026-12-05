import React from 'react';
import { motion } from 'framer-motion';
import { AGENT_META } from '../../constants/agents';
import type { AgentNodeId, NodeVisualState } from '../../types/review';

interface CuteAgentAvatarProps {
  agentId: AgentNodeId;
  state?: NodeVisualState;
  size?: number;
  className?: string;
}

export const CuteAgentAvatar: React.FC<CuteAgentAvatarProps> = ({
  agentId,
  state = 'idle',
  size = 64,
  className = '',
}) => {
  const meta = AGENT_META[agentId];
  const accent = meta.accentHex;

  const isIdle = state === 'idle';
  const isActive = state === 'active';
  const isDebating = state === 'debating';
  const isSpeaking = state === 'speaking';
  const isComplete = state === 'complete';
  const isError = state === 'error';

  // Body float / bob animation by mood
  const bodyAnimate = isDebating
    ? { y: [0, -4, 0, -3, 0], rotate: [-3, 3, -2, 2, 0] }
    : isSpeaking
      ? { y: [0, -3.5, 0], scale: [1, 1.04, 1] }
      : isActive
        ? { y: [0, -5, 0], rotate: [0, -2, 2, 0] }
        : isComplete
          ? { y: [0, -4, 0], scale: [1, 1.03, 1] }
          : { y: [0, -2.5, 0] };

  const bodyTransition = isDebating
    ? { duration: 0.9, repeat: Infinity, ease: 'easeInOut' as const }
    : isSpeaking
      ? { duration: 0.55, repeat: Infinity, ease: 'easeInOut' as const }
      : isActive
        ? { duration: 1.15, repeat: Infinity, ease: 'easeInOut' as const }
        : { duration: 2.8, repeat: Infinity, ease: 'easeInOut' as const };

  return (
    <div
      style={{ width: size, height: size }}
      className={`relative inline-flex items-center justify-center shrink-0 select-none ${className}`}
    >
      {/* Concentric speaking / debating aura rings */}
      {(isSpeaking || isDebating || isActive) && (
        <motion.div
          aria-hidden
          animate={{ scale: [0.88, 1.18, 0.88], opacity: [0.45, 0.08, 0.45] }}
          transition={{ duration: isSpeaking ? 0.9 : 1.5, repeat: Infinity, ease: 'easeInOut' }}
          style={{
            borderColor: isDebating ? '#F43F5E' : isSpeaking ? '#A78BFA' : accent,
            boxShadow: `0 0 18px ${isDebating ? 'rgba(244,63,94,0.4)' : `${accent}55`}`,
          }}
          className="absolute inset-0 rounded-full border-2 pointer-events-none"
        />
      )}

      <motion.svg
        viewBox="0 0 100 100"
        width={size}
        height={size}
        animate={bodyAnimate}
        transition={bodyTransition}
        className="overflow-visible drop-shadow-[0_6px_14px_rgba(0,0,0,0.55)]"
      >
        <defs>
          <radialGradient id={`glow-${agentId}`} cx="50%" cy="45%" r="55%">
            <stop offset="0%" stopColor={accent} stopOpacity="0.35" />
            <stop offset="100%" stopColor={accent} stopOpacity="0" />
          </radialGradient>
          <linearGradient id={`shell-${agentId}`} x1="0%" y1="0%" x2="100%" y2="100%">
            <stop offset="0%" stopColor="#1E293B" />
            <stop offset="100%" stopColor="#0F172A" />
          </linearGradient>
        </defs>

        {/* Soft ambient back glow */}
        <circle cx="50" cy="54" r="38" fill={`url(#glow-${agentId})`} />

        {/* === CHARACTER-SPECIFIC TOP ACCESSORIES === */}

        {/* ORBI (Orchestrator): Floating mini document sheets */}
        {agentId === 'orchestrator' && (
          <g>
            <motion.g
              animate={isActive ? { y: [-3, 3, -3], rotate: [-8, 4, -8] } : { y: [-1.5, 1.5, -1.5] }}
              transition={{ duration: isActive ? 1.1 : 2.6, repeat: Infinity, ease: 'easeInOut' }}
            >
              <rect
                x="7"
                y="34"
                width="14"
                height="18"
                rx="3"
                fill="#1E1B4B"
                stroke="#818CF8"
                strokeWidth="1.8"
              />
              <line x1="10" y1="39" x2="18" y2="39" stroke="#C7D2FE" strokeWidth="1.5" strokeLinecap="round" />
              <line x1="10" y1="43" x2="16" y2="43" stroke="#818CF8" strokeWidth="1.4" strokeLinecap="round" />
              <line x1="10" y1="47" x2="17" y2="47" stroke="#818CF8" strokeWidth="1.4" strokeLinecap="round" />
            </motion.g>
            <motion.g
              animate={isActive ? { y: [3, -3, 3], rotate: [8, -4, 8] } : { y: [1.5, -1.5, 1.5] }}
              transition={{ duration: isActive ? 1.25 : 2.9, repeat: Infinity, ease: 'easeInOut' }}
            >
              <rect
                x="79"
                y="32"
                width="14"
                height="18"
                rx="3"
                fill="#1E1B4B"
                stroke="#818CF8"
                strokeWidth="1.8"
              />
              <line x1="82" y1="37" x2="90" y2="37" stroke="#C7D2FE" strokeWidth="1.5" strokeLinecap="round" />
              <line x1="82" y1="41" x2="88" y2="41" stroke="#818CF8" strokeWidth="1.4" strokeLinecap="round" />
              <line x1="82" y1="45" x2="89" y2="45" stroke="#818CF8" strokeWidth="1.4" strokeLinecap="round" />
            </motion.g>
            {/* Top antenna orb */}
            <line x1="50" y1="26" x2="50" y2="17" stroke="#818CF8" strokeWidth="2.5" strokeLinecap="round" />
            <circle cx="50" cy="14" r="4.2" fill="#818CF8" />
          </g>
        )}

        {/* DR. SCI: Tiny glowing lab antenna + bubbling beaker */}
        {agentId === 'agent_sci' && (
          <g>
            {/* Lab crest */}
            <path d="M40 27 Q50 18 60 27" fill="none" stroke="#22D3EE" strokeWidth="2.4" strokeLinecap="round" />
            <circle cx="50" cy="18" r="3" fill="#22D3EE" />
            {/* Cute bubbling beaker on right */}
            <motion.g
              animate={isActive || isDebating ? { rotate: [-6, 10, -6], y: [0, -2, 0] } : { rotate: [0, 3, 0] }}
              transition={{ duration: 1.4, repeat: Infinity, ease: 'easeInOut' }}
              style={{ transformOrigin: '86px 70px' }}
            >
              <path
                d="M82 55 L88 55 L88 61 L94 72 Q95 75 92 75 L78 75 Q75 75 76 72 L82 61 Z"
                fill="#083344"
                stroke="#22D3EE"
                strokeWidth="1.8"
              />
              <path d="M78 72 L92 72 L90 68 L80 68 Z" fill="#06B6D4" opacity="0.85" />
              <motion.circle
                cx="85"
                cy="62"
                r="1.8"
                fill="#67E8F9"
                animate={{ cy: [66, 54], opacity: [0.9, 0] }}
                transition={{ duration: 1.2, repeat: Infinity }}
              />
            </motion.g>
          </g>
        )}

        {/* SCOUT EVI: Radar dish antenna + floating magnifying glass */}
        {agentId === 'agent_evi' && (
          <g>
            <line x1="50" y1="27" x2="50" y2="16" stroke="#34D399" strokeWidth="2.5" strokeLinecap="round" />
            <motion.g
              animate={{ rotate: [-14, 14, -14] }}
              transition={{ duration: isActive ? 1.1 : 2.8, repeat: Infinity, ease: 'easeInOut' }}
              style={{ transformOrigin: '50px 16px' }}
            >
              <path d="M41 15 Q50 9 59 15" fill="none" stroke="#34D399" strokeWidth="2.4" strokeLinecap="round" />
              <circle cx="50" cy="14" r="2.8" fill="#6EE7B7" />
            </motion.g>
            {/* Floating Search Magnifier on right */}
            <motion.g
              animate={isActive || isDebating ? { x: [-2, 3, -2], y: [-2, 2, -2] } : { y: [-1, 1.5, -1] }}
              transition={{ duration: 1.5, repeat: Infinity, ease: 'easeInOut' }}
            >
              <circle cx="85" cy="59" r="7" fill="#064E3B" stroke="#34D399" strokeWidth="2.2" />
              <circle cx="83" cy="57" r="2" fill="#A7F3D0" opacity="0.65" />
              <line x1="90" y1="64" x2="95" y2="70" stroke="#34D399" strokeWidth="2.8" strokeLinecap="round" />
            </motion.g>
          </g>
        )}

        {/* RED RISK: Cute alert beacon horn + mini shield emblem */}
        {agentId === 'agent_risk' && (
          <g>
            {/* Cute twin alert ears/horns */}
            <path d="M31 32 L25 18 L39 26 Z" fill="#881337" stroke="#FB7185" strokeWidth="1.8" strokeLinejoin="round" />
            <path d="M69 32 L75 18 L61 26 Z" fill="#881337" stroke="#FB7185" strokeWidth="1.8" strokeLinejoin="round" />
            {/* Flashing alert beacon on top */}
            <motion.circle
              cx="50"
              cy="19"
              r="4.5"
              fill="#F43F5E"
              animate={
                isDebating || isActive
                  ? { opacity: [1, 0.25, 1], scale: [1, 1.35, 1] }
                  : { opacity: [0.85, 0.5, 0.85] }
              }
              transition={{ duration: isDebating ? 0.55 : 1.6, repeat: Infinity }}
              style={{ transformOrigin: '50px 19px' }}
            />
            {/* Floating mini red-team shield */}
            <motion.path
              d="M84 53 L92 56 L92 63 Q92 69 84 73 Q76 69 76 63 L76 56 Z"
              fill="#4C0519"
              stroke="#FB7185"
              strokeWidth="1.9"
              animate={isDebating ? { scale: [1, 1.12, 1] } : { y: [-1, 1, -1] }}
              transition={{ duration: 1.1, repeat: Infinity }}
              style={{ transformOrigin: '84px 63px' }}
            />
          </g>
        )}

        {/* SPARK INN: Glowing lightbulb antenna + orbiting idea sparks */}
        {agentId === 'agent_inn' && (
          <g>
            <line x1="50" y1="27" x2="50" y2="20" stroke="#FBBF24" strokeWidth="2.5" />
            <motion.circle
              cx="50"
              cy="14"
              r="6.2"
              fill="#F59E0B"
              stroke="#FEF08A"
              strokeWidth="1.6"
              animate={{ opacity: [0.85, 1, 0.85], scale: isActive ? [1, 1.18, 1] : [1, 1.05, 1] }}
              transition={{ duration: 1.1, repeat: Infinity }}
              style={{ transformOrigin: '50px 14px' }}
            />
            {/* Idea rays */}
            <motion.g
              stroke="#FDE68A"
              strokeWidth="1.8"
              strokeLinecap="round"
              animate={{ opacity: isActive || isComplete ? [0.3, 1, 0.3] : [0.25, 0.6, 0.25] }}
              transition={{ duration: 1.2, repeat: Infinity }}
            >
              <line x1="50" y1="3" x2="50" y2="5.5" />
              <line x1="39" y1="7" x2="41.5" y2="9" />
              <line x1="61" y1="7" x2="58.5" y2="9" />
            </motion.g>
            {/* Orbiting sparkle */}
            <motion.path
              d="M86 52 L88 57 L93 59 L88 61 L86 66 L84 61 L79 59 L84 57 Z"
              fill="#FBBF24"
              animate={{ scale: [0.8, 1.2, 0.8], rotate: [0, 35, 0] }}
              transition={{ duration: 1.6, repeat: Infinity }}
              style={{ transformOrigin: '86px 59px' }}
            />
          </g>
        )}

        {/* CHAIR AURA: Floating mini-crown/halo + animated consensus gavel */}
        {agentId === 'agent_chair' && (
          <g>
            {/* Glowing mini crown */}
            <motion.path
              d="M36 22 L40 12 L46 18 L50 10 L54 18 L60 12 L64 22 Z"
              fill="#5B21B6"
              stroke="#C4B5FD"
              strokeWidth="1.8"
              strokeLinejoin="round"
              animate={{ y: [-1.5, 1.5, -1.5] }}
              transition={{ duration: 2.2, repeat: Infinity, ease: 'easeInOut' }}
            />
            {/* Animated Consensus Gavel on right */}
            <motion.g
              animate={
                isComplete
                  ? { rotate: [0, -28, 12, -16, 0] }
                  : isActive || isSpeaking
                    ? { rotate: [-10, 8, -10] }
                    : { rotate: [0, 3, 0] }
              }
              transition={{
                duration: isComplete ? 1.4 : 1.8,
                repeat: Infinity,
                repeatDelay: isComplete ? 1.2 : 0,
                ease: 'easeInOut',
              }}
              style={{ transformOrigin: '80px 72px' }}
            >
              <line x1="78" y1="74" x2="88" y2="59" stroke="#C4B5FD" strokeWidth="3" strokeLinecap="round" />
              <rect
                x="82"
                y="50"
                width="13"
                height="7.5"
                rx="2.5"
                transform="rotate(33 88.5 53.75)"
                fill="#8B5CF6"
                stroke="#DDD6FE"
                strokeWidth="1.5"
              />
            </motion.g>
          </g>
        )}

        {/* === CUTE CHASSIS / HEAD === */}
        {/* Side ear pods */}
        <rect x="19" y="47" width="6" height="16" rx="3" fill={accent} opacity="0.85" />
        <rect x="75" y="47" width="6" height="16" rx="3" fill={accent} opacity="0.85" />

        {/* Main rounded head */}
        <rect
          x="23"
          y="26"
          width="54"
          height="50"
          rx="22"
          fill={`url(#shell-${agentId})`}
          stroke={isDebating ? '#FB7185' : isSpeaking ? '#C4B5FD' : accent}
          strokeWidth="2.8"
        />

        {/* Glossy dark visor screen */}
        <rect x="30" y="36" width="40" height="30" rx="13" fill="#060A15" stroke="#1E293B" strokeWidth="1.2" />

        {/* Subtle visor shine */}
        <path d="M36 40 Q42 38 48 39" stroke="white" strokeOpacity="0.16" strokeWidth="2" strokeLinecap="round" fill="none" />

        {/* Cute glowing cheek blushes */}
        <ellipse cx="35.5" cy="56" rx="3.4" ry="2" fill={accent} opacity="0.32" />
        <ellipse cx="64.5" cy="56" rx="3.4" ry="2" fill={accent} opacity="0.32" />

        {/* === EXPRESSIVE EYES === */}
        {isComplete ? (
          /* Happy ^ ^ eyes */
          <g stroke={accent} strokeWidth="2.8" strokeLinecap="round" fill="none">
            <path d="M36.5 50 Q41 44.5 45.5 50" />
            <path d="M54.5 50 Q59 44.5 63.5 50" />
          </g>
        ) : isError ? (
          /* Worried X / slanted eyes */
          <g stroke="#FB7185" strokeWidth="2.5" strokeLinecap="round">
            <line x1="38" y1="46" x2="44" y2="52" />
            <line x1="44" y1="46" x2="38" y2="52" />
            <line x1="56" y1="46" x2="62" y2="52" />
            <line x1="62" y1="46" x2="56" y2="52" />
          </g>
        ) : (
          /* Blinking expressive luminous eyes */
          <motion.g
            animate={
              isIdle
                ? { scaleY: [1, 1, 0.12, 1, 1] }
                : isActive
                  ? { scaleY: [1, 1, 0.2, 1] }
                  : { scaleY: 1 }
            }
            transition={{
              duration: isIdle ? 3.8 : 2.4,
              times: isIdle ? [0, 0.88, 0.92, 0.96, 1] : [0, 0.85, 0.92, 1],
              repeat: Infinity,
            }}
            style={{ transformOrigin: '50px 49px' }}
          >
            <circle cx="41" cy="49" r={isDebating ? 4.3 : 4.1} fill={accent} />
            <circle cx="59" cy="49" r={isDebating ? 4.3 : 4.1} fill={accent} />
            {/* Cute eye sparkle highlights */}
            <circle cx="42.4" cy="47.4" r="1.4" fill="#FFFFFF" />
            <circle cx="60.4" cy="47.4" r="1.4" fill="#FFFFFF" />
          </motion.g>
        )}

        {/* Expressive eyebrows when debating / challenging */}
        {isDebating && (
          <g stroke="#FDA4AF" strokeWidth="2.3" strokeLinecap="round">
            <line x1="36" y1="42" x2="45" y2="45" />
            <line x1="64" y1="42" x2="55" y2="45" />
          </g>
        )}

        {/* Dr. Sci signature round lab glasses */}
        {agentId === 'agent_sci' && (
          <g stroke="#67E8F9" strokeWidth="1.8" fill="rgba(6,182,212,0.08)">
            <circle cx="41" cy="49" r="6.8" />
            <circle cx="59" cy="49" r="6.8" />
            <line x1="47.8" y1="49" x2="52.2" y2="49" />
          </g>
        )}

        {/* === EXPRESSIVE MOUTH === */}
        {isSpeaking ? (
          /* Animated cute talking mouth */
          <motion.ellipse
            cx="50"
            cy="59"
            rx="4.8"
            ry="3.2"
            fill={accent}
            animate={{ ry: [1.3, 4.1, 1.8, 3.6, 1.3], rx: [4.2, 5.2, 4.0, 5.0, 4.2] }}
            transition={{ duration: 0.42, repeat: Infinity, ease: 'easeInOut' }}
          />
        ) : isDebating ? (
          /* Assertive debating 'o' / open shout mouth */
          <motion.ellipse
            cx="50"
            cy="59.5"
            rx="4"
            ry="2.8"
            fill="#FB7185"
            animate={{ ry: [2, 3.6, 2] }}
            transition={{ duration: 0.55, repeat: Infinity }}
          />
        ) : isError ? (
          <path d="M44 61 Q50 56 56 61" stroke="#FB7185" strokeWidth="2.2" strokeLinecap="round" fill="none" />
        ) : isComplete ? (
          /* Big happy smile */
          <path d="M43 57 Q50 64 57 57" stroke={accent} strokeWidth="2.4" strokeLinecap="round" fill="none" />
        ) : (
          /* Gentle cute smile */
          <path d="M45 58 Q50 62 55 58" stroke={accent} strokeWidth="2.1" strokeLinecap="round" fill="none" />
        )}

        {/* Cute hovering base / thruster shadow */}
        <motion.ellipse
          cx="50"
          cy="86"
          rx="16"
          ry="3.2"
          fill={accent}
          opacity="0.28"
          animate={{ rx: [15, 18, 15], opacity: [0.22, 0.38, 0.22] }}
          transition={{ duration: 2.2, repeat: Infinity, ease: 'easeInOut' }}
        />

        {/* Completion Sparkle Badge */}
        {isComplete && (
          <motion.g
            initial={{ scale: 0, opacity: 0 }}
            animate={{ scale: [0.9, 1.15, 0.9], opacity: 1 }}
            transition={{ duration: 1.8, repeat: Infinity }}
            style={{ transformOrigin: '20px 26px' }}
          >
            <path
              d="M20 19 L22 24 L27 26 L22 28 L20 33 L18 28 L13 26 L18 24 Z"
              fill="#34D399"
            />
          </motion.g>
        )}
      </motion.svg>
    </div>
  );
};
