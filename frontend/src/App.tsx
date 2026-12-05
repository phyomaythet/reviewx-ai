import React, { useCallback, useState } from 'react';
import { ReactFlowProvider } from '@xyflow/react';
import { AnimatePresence, motion } from 'framer-motion';
import { AlertCircle, Network, Sparkles, X } from 'lucide-react';
import { AgentGraph } from './components/AgentGraph';
import { AgentStudio } from './components/AgentStudio';
import { AudioControlBar } from './components/AudioControlBar';
import { InspectorPanel } from './components/InspectorPanel';
import { ProposalStudio } from './components/ProposalStudio';
import { TopNav } from './components/TopNav';
import { useReviewSession } from './hooks/useReviewSession';
import type { AgentNodeId } from './types/review';

type CenterViewMode = 'studio' | 'graph';

export const App: React.FC = () => {
  const [studioCollapsed, setStudioCollapsed] = useState(false);
  const [viewMode, setViewMode] = useState<CenterViewMode>('studio');
  const review = useReviewSession();
  const { setSpeakingAgentId, setSpeakingText } = review;

  const handleSpeakingAgentChange = useCallback(
    (id: AgentNodeId | null, caption?: string | null) => {
      setSpeakingAgentId(id);
      setSpeakingText(caption ?? null);
    },
    [setSpeakingAgentId, setSpeakingText]
  );

  return (
    <div className="h-screen w-screen flex flex-col bg-[#070B14] text-slate-100 overflow-hidden">
      {/* Top Navigation Bar */}
      <TopNav
        health={review.health}
        samples={review.samples}
        activeSampleId={review.activeSampleId}
        sessions={review.sessions}
        activeSessionId={review.activeSessionId}
        hasVerdictRevisions={review.hasVerdictRevisions}
        allRevisionsApplied={review.allRevisionsApplied}
        audioEnabled={review.audioEnabled}
        isRunning={review.isRunning}
        studioCollapsed={studioCollapsed}
        onToggleStudio={() => setStudioCollapsed((c) => !c)}
        onToggleAudio={review.setAudioEnabled}
        onLoadSample={review.loadSample}
        onLoadImprovedRevision={review.loadImprovedRevision}
        onSelectSession={review.selectSessionVersion}
      />

      {/* Global Dismissible Error Toast */}
      <AnimatePresence>
        {review.error && (
          <motion.div
            initial={{ opacity: 0, y: -12 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -12 }}
            className="mx-4 mt-2.5 px-3.5 py-2 rounded-xl border border-rose-500/45 bg-rose-500/15 text-rose-200 text-xs flex items-center justify-between gap-3 z-40"
          >
            <div className="flex items-center gap-2 min-w-0">
              <AlertCircle className="w-4 h-4 text-rose-400 shrink-0" />
              <span className="truncate">{review.error}</span>
            </div>
            <button
              type="button"
              onClick={() => review.setError(null)}
              className="p-0.5 rounded hover:bg-rose-500/20 text-rose-300"
            >
              <X className="w-3.5 h-3.5" />
            </button>
          </motion.div>
        )}
      </AnimatePresence>

      {/* Main 3-Pane Research Mission-Control Workspace */}
      <main className="relative z-10 flex-1 flex flex-col lg:flex-row min-h-0 overflow-y-auto lg:overflow-hidden">
        {/* Left Collapsible Proposal Studio */}
        <ProposalStudio
          collapsed={studioCollapsed}
          title={review.title}
          content={review.content}
          uploading={review.uploading}
          uploadNotice={review.uploadNotice}
          exportingFormat={review.exportingFormat}
          isRunning={review.isRunning}
          isReevaluationMode={review.isReevaluationMode}
          audioEnabled={review.audioEnabled}
          activeVersion={review.activeVersion}
          appliedCount={review.appliedRevisionIds.length}
          onTitleChange={review.updateTitle}
          onContentChange={review.updateContent}
          onUploadFile={review.handleFileUpload}
          onDismissUploadNotice={() => review.setUploadNotice(null)}
          onExportProposal={review.handleExportProposal}
          onLaunchReview={review.launchReview}
          onAppendVoiceRevision={review.appendVoiceRevision}
          onError={review.setError}
        />

        {/* Center Stage: Agent Studio (default) & React Flow Node Graph */}
        <section className="flex-1 min-h-[480px] lg:min-h-0 relative flex flex-col">
          {/* Segmented View Mode Switcher */}
          <div className="absolute top-3.5 right-3.5 z-30">
            <div
              role="tablist"
              aria-label="Workspace visualization mode"
              className="mission-card rounded-xl p-1 inline-flex items-center gap-1 shadow-xl"
            >
              <button
                type="button"
                role="tab"
                aria-selected={viewMode === 'studio'}
                onClick={() => setViewMode('studio')}
                className={`px-2.5 py-1 rounded-lg text-[11px] font-medium inline-flex items-center gap-1.5 transition-all ${
                  viewMode === 'studio'
                    ? 'bg-indigo-500/25 text-indigo-100 border border-indigo-400/50 shadow-[0_0_12px_rgba(99,102,241,0.3)]'
                    : 'text-slate-400 hover:text-slate-200 border border-transparent'
                }`}
              >
                <Sparkles className="w-3.5 h-3.5 text-cyan-300" />
                Agent Studio
              </button>
              <button
                type="button"
                role="tab"
                aria-selected={viewMode === 'graph'}
                onClick={() => setViewMode('graph')}
                className={`px-2.5 py-1 rounded-lg text-[11px] font-medium inline-flex items-center gap-1.5 transition-all ${
                  viewMode === 'graph'
                    ? 'bg-indigo-500/25 text-indigo-100 border border-indigo-400/50 shadow-[0_0_12px_rgba(99,102,241,0.3)]'
                    : 'text-slate-400 hover:text-slate-200 border border-transparent'
                }`}
              >
                <Network className="w-3.5 h-3.5 text-indigo-300" />
                Node Graph
              </button>
            </div>
          </div>

          {viewMode === 'studio' ? (
            <AgentStudio
              title={review.title}
              nodeStates={review.nodeStates}
              activeEdgeIds={review.activeEdgeIds}
              debateEdges={review.debateEdges}
              extracted={review.extracted}
              findings={review.findings}
              debates={review.debates}
              verdict={review.verdict}
              delta={review.delta}
              selectedNodeId={review.selectedNodeId}
              speakingAgentId={review.speakingAgentId}
              speakingText={review.speakingText}
              pipelineStage={review.pipelineStage}
              isRunning={review.isRunning}
              onSelectNode={review.selectNode}
            />
          ) : (
            <ReactFlowProvider>
              <AgentGraph
                nodeStates={review.nodeStates}
                activeEdgeIds={review.activeEdgeIds}
                debateEdges={review.debateEdges}
                selectedNodeId={review.selectedNodeId}
                speakingAgentId={review.speakingAgentId}
                pipelineStage={review.pipelineStage}
                isRunning={review.isRunning}
                onSelectNode={review.selectNode}
              />
            </ReactFlowProvider>
          )}
        </section>

        {/* Right Tabbed Inspector Panel */}
        <InspectorPanel
          activeTab={review.activeTab}
          onTabChange={review.setActiveTab}
          selectedNodeId={review.selectedNodeId}
          onSelectNode={review.selectNode}
          events={review.events}
          extracted={review.extracted}
          findings={review.findings}
          debates={review.debates}
          verdict={review.verdict}
          delta={review.delta}
          appliedRevisionIds={review.appliedRevisionIds}
          exportingFormat={review.exportingFormat}
          onApplyRevision={review.applyRevisionToEditor}
          onApplyAllRevisions={review.applyAllRevisionsToEditor}
          onExportProposal={review.handleExportProposal}
          isRunning={review.isRunning}
        />
      </main>

      {/* Dockable Gemini Audio Control Bar */}
      <AnimatePresence>
        {review.audioEnabled && (
          <motion.div
            className="shrink-0"
            initial={{ height: 0, opacity: 0 }}
            animate={{ height: 'auto', opacity: 1 }}
            exit={{ height: 0, opacity: 0 }}
            transition={{ duration: 0.2 }}
          >
            <AudioControlBar
              sessionId={review.activeSessionId}
              hasVerdict={Boolean(review.verdict)}
              hasDebates={review.debates.length > 0}
              onSpeakingAgentChange={handleSpeakingAgentChange}
              onError={review.setError}
            />
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
};

export default App;
