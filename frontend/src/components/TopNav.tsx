import React, { useEffect, useRef, useState } from 'react';
import {
  AudioLines,
  Check,
  ChevronDown,
  FileCode2,
  GitCompareArrows,
  PanelLeftClose,
  PanelLeftOpen,
  Radio,
  Sparkles,
  Wand2,
} from 'lucide-react';
import type { HealthStatus, ReviewSession, SampleProposal } from '../types/review';

interface TopNavProps {
  health: HealthStatus | null;
  samples: SampleProposal[];
  activeSampleId: string | null;
  sessions: ReviewSession[];
  activeSessionId: string | null;
  hasVerdictRevisions: boolean;
  allRevisionsApplied: boolean;
  audioEnabled: boolean;
  isRunning: boolean;
  studioCollapsed: boolean;
  onToggleStudio: () => void;
  onToggleAudio: (enabled: boolean) => void;
  onLoadSample: (sampleId: string, useRevised?: boolean) => void;
  onLoadImprovedRevision: () => void;
  onSelectSession: (sessionId: string) => void;
}

export const TopNav: React.FC<TopNavProps> = ({
  health,
  samples,
  activeSampleId,
  sessions,
  activeSessionId,
  hasVerdictRevisions,
  allRevisionsApplied,
  audioEnabled,
  isRunning,
  studioCollapsed,
  onToggleStudio,
  onToggleAudio,
  onLoadSample,
  onLoadImprovedRevision,
  onSelectSession,
}) => {
  const [samplesOpen, setSamplesOpen] = useState(false);
  const dropdownRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const onClickOutside = (e: MouseEvent) => {
      if (dropdownRef.current && !dropdownRef.current.contains(e.target as Node)) {
        setSamplesOpen(false);
      }
    };
    document.addEventListener('mousedown', onClickOutside);
    return () => document.removeEventListener('mousedown', onClickOutside);
  }, []);

  const isLive = health?.mode === 'live';
  // Match ONLY the exact activeSampleId — NEVER fall back to samples[0] when editing an uploaded/custom draft!
  const activeSample = activeSampleId ? samples.find((s) => s.id === activeSampleId) ?? null : null;

  return (
    <header className="relative z-50 h-14 shrink-0 border-b border-slate-800 bg-[#0A101E] px-3 lg:px-4 flex items-center justify-between gap-3">
      {/* Left: Panel toggle + Brand + Mode Badge */}
      <div className="flex items-center gap-3 min-w-0">
        <button
          type="button"
          onClick={onToggleStudio}
          title={studioCollapsed ? 'Expand Proposal Studio' : 'Collapse Proposal Studio'}
          className="p-1.5 rounded-lg border border-slate-800 bg-slate-900/80 text-slate-400 hover:text-slate-100 hover:border-slate-700 transition-colors"
        >
          {studioCollapsed ? <PanelLeftOpen className="w-4 h-4" /> : <PanelLeftClose className="w-4 h-4" />}
        </button>

        <div className="flex items-center gap-2.5">
          <div className="relative w-8 h-8 rounded-lg bg-gradient-to-br from-indigo-500 via-cyan-500 to-violet-600 p-[1px] shadow-[0_0_20px_rgba(99,102,241,0.35)]">
            <div className="w-full h-full rounded-[7px] bg-[#070B14] flex items-center justify-center">
              <Sparkles className="w-4 h-4 text-cyan-300" />
            </div>
          </div>
          <div className="leading-tight">
            <div className="flex items-center gap-2">
              <span className="font-semibold tracking-tight text-slate-100 text-sm sm:text-base">
                ReviewX <span className="text-transparent bg-clip-text bg-gradient-to-r from-indigo-400 to-cyan-300">AI</span>
              </span>
              <span
                title={health ? `Model: ${health.model} | TTS: ${health.tts_model}` : 'Connecting to backend…'}
                className={`inline-flex items-center gap-1.5 px-2 py-0.5 rounded-full text-[11px] font-medium border ${
                  !health
                    ? 'bg-slate-800/80 text-slate-400 border-slate-700'
                    : isLive
                      ? 'bg-emerald-500/15 text-emerald-300 border-emerald-500/40'
                      : 'bg-amber-500/15 text-amber-300 border-amber-500/40'
                }`}
              >
                <span
                  className={`w-1.5 h-1.5 rounded-full ${
                    !health
                      ? 'bg-slate-500 animate-pulse'
                      : isLive
                        ? 'bg-emerald-400 shadow-[0_0_8px_#10B981]'
                        : 'bg-amber-400'
                  }`}
                />
                {!health ? 'Connecting' : isLive ? 'Gemini Live' : 'Simulation Mode'}
              </span>
            </div>
            <p className="hidden xl:block text-[11px] text-slate-400 font-mono">
              Adversarial Multi-Agent Research Peer Review
            </p>
          </div>
        </div>
      </div>

      {/* Center: Version History Pills */}
      <div className="hidden md:flex items-center gap-1.5 overflow-x-auto max-w-[42%] py-1">
        {sessions.length > 0 && (
          <div className="flex items-center gap-1 bg-slate-900/80 border border-slate-800/90 rounded-full px-1.5 py-1">
            <GitCompareArrows className="w-3.5 h-3.5 text-slate-500 ml-1 mr-0.5 shrink-0" />
            {sessions.slice(-4).map((sess, idx) => {
              const isSelected = sess.session_id === activeSessionId;
              const score = sess.verdict?.readiness_score;
              const dScore = sess.delta?.score_delta;
              return (
                <React.Fragment key={sess.session_id}>
                  {idx > 0 && <span className="text-slate-600 text-[10px]">→</span>}
                  <button
                    type="button"
                    disabled={isRunning}
                    onClick={() => onSelectSession(sess.session_id)}
                    className={`px-2.5 py-0.5 rounded-full text-xs font-mono transition-all whitespace-nowrap flex items-center gap-1 ${
                      isSelected
                        ? 'bg-indigo-500/25 text-indigo-200 border border-indigo-400/50 shadow-[0_0_12px_rgba(99,102,241,0.25)]'
                        : 'text-slate-400 hover:text-slate-200 hover:bg-slate-800/80 border border-transparent'
                    }`}
                  >
                    <span>v{sess.version}</span>
                    {typeof score === 'number' && (
                      <>
                        <span className="text-slate-500">·</span>
                        <span className={score >= 80 ? 'text-emerald-300' : score >= 65 ? 'text-cyan-300' : 'text-amber-300'}>
                          {score}/100
                        </span>
                      </>
                    )}
                    {typeof dScore === 'number' && (
                      <span
                        className={`text-[10px] font-semibold px-1 rounded ${
                          dScore >= 0 ? 'bg-emerald-500/20 text-emerald-300' : 'bg-rose-500/20 text-rose-300'
                        }`}
                      >
                        {dScore >= 0 ? `+${dScore}` : dScore}
                      </span>
                    )}
                  </button>
                </React.Fragment>
              );
            })}
          </div>
        )}
      </div>

      {/* Right: Sample Proposals Dropdown + Improved Revision Helper + Gemini Audio Toggle */}
      <div className="flex items-center gap-2 shrink-0">
        {/* Smart Improved Revision action:
            - Active sample -> "Load Improved Revision" (loads that exact sample's revised_content)
            - Uploaded/custom draft + verdict -> "Apply Improved Revision" (applies Chair revisions onto user's draft)
            - Uploaded/custom draft without verdict -> disabled with clear tooltip (never overwrites with default sample) */}
        {!isRunning &&
          (activeSample !== null ? (
            <button
              type="button"
              onClick={onLoadImprovedRevision}
              title={`Load the improved revision of "${activeSample.title}" to test Before/After Delta immediately`}
              className="hidden lg:inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg text-xs font-medium bg-emerald-500/15 text-emerald-300 border border-emerald-500/35 hover:bg-emerald-500/25 transition-colors"
            >
              <Wand2 className="w-3.5 h-3.5" />
              Load Improved Revision
            </button>
          ) : hasVerdictRevisions ? (
            <button
              type="button"
              onClick={onLoadImprovedRevision}
              disabled={allRevisionsApplied}
              title={
                allRevisionsApplied
                  ? 'All Review Chair revisions are already applied to your current draft — click Re-evaluate Revision to compute score delta'
                  : 'Apply all Review Chair prioritized revisions directly to your current uploaded/working draft'
              }
              className={`hidden lg:inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg text-xs font-medium border transition-colors ${
                allRevisionsApplied
                  ? 'bg-emerald-500/10 text-emerald-300/80 border-emerald-500/30 cursor-default'
                  : 'bg-emerald-500/15 text-emerald-300 border-emerald-500/35 hover:bg-emerald-500/25'
              }`}
            >
              {allRevisionsApplied ? <Check className="w-3.5 h-3.5" /> : <Wand2 className="w-3.5 h-3.5" />}
              {allRevisionsApplied ? 'Revisions Applied' : 'Apply Improved Revision'}
            </button>
          ) : (
            <button
              type="button"
              disabled
              title="Run the Review Panel on your uploaded draft first to generate an improved revision"
              className="hidden lg:inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg text-xs font-medium bg-slate-900 text-slate-500 border border-slate-800 cursor-not-allowed"
            >
              <Wand2 className="w-3.5 h-3.5 opacity-60" />
              Apply Improved Revision
            </button>
          ))}

        {/* Samples Dropdown */}
        <div className="relative" ref={dropdownRef}>
          <button
            type="button"
            disabled={isRunning}
            onClick={() => setSamplesOpen((o) => !o)}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium bg-slate-900 border border-slate-700/80 text-slate-200 hover:border-indigo-500/60 hover:bg-slate-800/80 transition-all disabled:opacity-50"
          >
            <FileCode2 className="w-3.5 h-3.5 text-indigo-400" />
            <span>Sample Proposals</span>
            <ChevronDown className={`w-3.5 h-3.5 text-slate-400 transition-transform ${samplesOpen ? 'rotate-180' : ''}`} />
          </button>

          {samplesOpen && (
            <div className="absolute right-0 mt-2 w-80 sm:w-96 max-h-[75vh] overflow-y-auto rounded-xl border border-slate-700 bg-[#0B1222] shadow-2xl shadow-black/90 p-2 z-[100]">
              <div className="px-2.5 py-1.5 text-[11px] font-semibold uppercase tracking-wider text-slate-400 flex items-center justify-between">
                <span>Built-in Research Proposals</span>
                <span className="font-mono text-indigo-400">{samples.length} ready</span>
              </div>
              <div className="space-y-2 mt-1">
                {samples.length === 0 ? (
                  <div className="px-3 py-4 text-xs text-slate-500 text-center">
                    No sample proposals returned by backend yet.
                  </div>
                ) : (
                  samples.map((s) => (
                    <div
                      key={s.id}
                      className={`p-2.5 rounded-lg border transition-colors ${
                        activeSampleId === s.id
                          ? 'bg-[#151E38] border-indigo-500/60'
                          : 'bg-[#10182C] border-slate-800 hover:border-slate-700'
                      }`}
                    >
                      <div className="flex items-start justify-between gap-2">
                        <div>
                          <div className="text-xs font-semibold text-slate-100">{s.title}</div>
                          <div className="text-[11px] text-cyan-400 font-mono mt-0.5">{s.domain}</div>
                        </div>
                      </div>
                      <p className="text-[11px] text-slate-400 mt-1 leading-relaxed">{s.description}</p>
                      <div className="flex items-center gap-2 mt-2.5">
                        <button
                          type="button"
                          onClick={() => {
                            onLoadSample(s.id, false);
                            setSamplesOpen(false);
                          }}
                          className="flex-1 px-2.5 py-1 rounded-md text-[11px] font-medium bg-indigo-500/20 text-indigo-200 border border-indigo-500/40 hover:bg-indigo-500/30 transition-colors"
                        >
                          Load Initial Draft (v1)
                        </button>
                        <button
                          type="button"
                          onClick={() => {
                            onLoadSample(s.id, true);
                            setSamplesOpen(false);
                          }}
                          className="flex-1 px-2.5 py-1 rounded-md text-[11px] font-medium bg-emerald-500/15 text-emerald-300 border border-emerald-500/35 hover:bg-emerald-500/25 transition-colors flex items-center justify-center gap-1"
                        >
                          <Wand2 className="w-3 h-3" />
                          Improved Revision
                        </button>
                      </div>
                    </div>
                  ))
                )}
              </div>
            </div>
          )}
        </div>

        {/* Gemini Audio Mode Toggle */}
        <button
          type="button"
          role="switch"
          aria-checked={audioEnabled}
          onClick={() => onToggleAudio(!audioEnabled)}
          className={`inline-flex items-center gap-2 px-2.5 py-1.5 rounded-lg text-xs font-medium border transition-all ${
            audioEnabled
              ? 'bg-violet-500/20 border-violet-400/60 text-violet-200 shadow-[0_0_18px_rgba(139,92,246,0.3)]'
              : 'bg-slate-900 border-slate-700/80 text-slate-400 hover:text-slate-200 hover:border-slate-600'
          }`}
        >
          {audioEnabled ? (
            <AudioLines className="w-3.5 h-3.5 text-violet-300 animate-pulse" />
          ) : (
            <Radio className="w-3.5 h-3.5 text-slate-500" />
          )}
          <span className="hidden sm:inline">Gemini Audio</span>
          <span
            className={`w-7 h-4 rounded-full p-0.5 transition-colors flex items-center ${
              audioEnabled ? 'bg-violet-500 justify-end' : 'bg-slate-700 justify-start'
            }`}
          >
            <span className="w-3 h-3 rounded-full bg-white shadow-sm" />
          </span>
        </button>
      </div>
    </header>
  );
};
