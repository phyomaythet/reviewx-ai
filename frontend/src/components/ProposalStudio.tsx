import React, { useRef, useState } from 'react';
import {
  CheckCircle2,
  Download,
  FileText,
  FileUp,
  GitCompareArrows,
  Loader2,
  Mic,
  Play,
  RotateCcw,
  Square,
  Upload,
  Wand2,
  X,
} from 'lucide-react';
import { transcribeAudio } from '../api/client';
import type { ExportFormat } from '../types/review';

interface ProposalStudioProps {
  collapsed: boolean;
  title: string;
  content: string;
  uploading: boolean;
  uploadNotice: string | null;
  exportingFormat: ExportFormat | null;
  isRunning: boolean;
  isReevaluationMode: boolean;
  audioEnabled: boolean;
  activeVersion: number;
  appliedCount: number;
  onTitleChange: (val: string) => void;
  onContentChange: (val: string) => void;
  onUploadFile: (file: File) => void;
  onDismissUploadNotice: () => void;
  onExportProposal: (format: ExportFormat, includeReviewAppendix?: boolean) => void;
  onLaunchReview: (forceNew?: boolean) => void;
  onAppendVoiceRevision: (text: string) => void;
  onError: (msg: string) => void;
}

export const ProposalStudio: React.FC<ProposalStudioProps> = ({
  collapsed,
  title,
  content,
  uploading,
  uploadNotice,
  exportingFormat,
  isRunning,
  isReevaluationMode,
  audioEnabled,
  activeVersion,
  appliedCount,
  onTitleChange,
  onContentChange,
  onUploadFile,
  onDismissUploadNotice,
  onExportProposal,
  onLaunchReview,
  onAppendVoiceRevision,
  onError,
}) => {
  const [dragOver, setDragOver] = useState(false);
  const [recording, setRecording] = useState(false);
  const [transcribing, setTranscribing] = useState(false);
  const [recordSeconds, setRecordSeconds] = useState(0);
  const [voiceFeedback, setVoiceFeedback] = useState<string | null>(null);

  const fileInputRef = useRef<HTMLInputElement>(null);
  const audioInputRef = useRef<HTMLInputElement>(null);
  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const audioChunksRef = useRef<Blob[]>([]);
  const timerRef = useRef<number | null>(null);

  const wordCount = content.trim() ? content.trim().split(/\s+/).length : 0;

  const handleDrop = (e: React.DragEvent) => {
    e.preventDefault();
    setDragOver(false);
    const file = e.dataTransfer.files?.[0];
    if (file) onUploadFile(file);
  };

  const stopTimer = () => {
    if (timerRef.current) {
      window.clearInterval(timerRef.current);
      timerRef.current = null;
    }
  };

  const processAudioBlob = async (blob: Blob, filename: string) => {
    setTranscribing(true);
    setVoiceFeedback(null);
    try {
      const res = await transcribeAudio(blob, filename, content.slice(0, 800));
      const insertion = res.suggested_revision || res.transcript;
      if (insertion) {
        onAppendVoiceRevision(insertion);
        setVoiceFeedback(
          res.mode === 'live'
            ? 'Gemini transcribed & inserted revision'
            : 'Transcribed (simulation) & inserted revision'
        );
      }
    } catch (err) {
      onError(err instanceof Error ? err.message : 'Audio transcription failed');
    } finally {
      setTranscribing(false);
    }
  };

  const toggleRecording = async () => {
    if (recording) {
      mediaRecorderRef.current?.stop();
      setRecording(false);
      stopTimer();
      return;
    }

    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      onError('Microphone capture is unavailable in this browser. Use the audio file upload button instead.');
      return;
    }

    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const preferredMimes = [
        'audio/webm;codecs=opus',
        'audio/webm',
        'audio/mp4',
        'audio/ogg;codecs=opus',
      ];
      const detectedMime =
        typeof MediaRecorder !== 'undefined' && typeof MediaRecorder.isTypeSupported === 'function'
          ? preferredMimes.find((m) => MediaRecorder.isTypeSupported(m)) || ''
          : '';
      const recorder = detectedMime ? new MediaRecorder(stream, { mimeType: detectedMime }) : new MediaRecorder(stream);
      audioChunksRef.current = [];
      recorder.ondataavailable = (ev) => {
        if (ev.data.size > 0) audioChunksRef.current.push(ev.data);
      };
      recorder.onstop = () => {
        stream.getTracks().forEach((t) => t.stop());
        const actualMime = recorder.mimeType || detectedMime || 'audio/webm';
        const lowerMime = actualMime.toLowerCase();
        const ext = lowerMime.includes('mp4')
          ? 'mp4'
          : lowerMime.includes('ogg')
            ? 'ogg'
            : 'webm';
        const blob = new Blob(audioChunksRef.current, { type: actualMime });
        if (blob.size <= 0) {
          onError('No audio was captured. Please try recording again or upload an audio clip.');
          return;
        }
        void processAudioBlob(blob, `voice-revision.${ext}`);
      };

      mediaRecorderRef.current = recorder;
      recorder.start();
      setRecording(true);
      setRecordSeconds(0);
      timerRef.current = window.setInterval(() => {
        setRecordSeconds((s) => s + 1);
      }, 1000);
    } catch {
      onError('Microphone access denied. You can upload an audio clip (.wav/.mp3/.webm) instead.');
    }
  };

  const handleAudioFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (file) {
      void processAudioBlob(file, file.name);
      e.target.value = '';
    }
  };

  if (collapsed) {
    return null;
  }

  return (
    <aside className="w-full lg:w-[340px] xl:w-[370px] shrink-0 border-r border-slate-800/90 bg-[#0A101E]/85 flex flex-col h-full overflow-hidden">
      {/* Studio Header */}
      <div className="px-4 py-3 border-b border-slate-800/80 flex items-center justify-between">
        <div className="flex items-center gap-2">
          <FileText className="w-4 h-4 text-indigo-400" />
          <h2 className="text-xs font-semibold uppercase tracking-wider text-slate-200">
            Proposal Studio
          </h2>
        </div>
        <div className="flex items-center gap-2">
          {appliedCount > 0 && (
            <span className="text-[10px] font-mono px-2 py-0.5 rounded-full bg-emerald-500/15 text-emerald-300 border border-emerald-500/35">
              {appliedCount} edit{appliedCount > 1 ? 's' : ''} applied
            </span>
          )}
          <span className="text-[11px] font-mono text-slate-500">{wordCount} words</span>
        </div>
      </div>

      {/* Scrollable Editor Area */}
      <div className="flex-1 flex flex-col p-3.5 gap-3 overflow-y-auto min-h-0">
        {/* Drag-and-drop Upload Zone */}
        <div
          onDragOver={(e) => {
            e.preventDefault();
            setDragOver(true);
          }}
          onDragLeave={() => setDragOver(false)}
          onDrop={handleDrop}
          onClick={() => fileInputRef.current?.click()}
          className={`group cursor-pointer rounded-xl border border-dashed px-3 py-2.5 transition-all flex items-center gap-3 ${
            dragOver
              ? 'border-cyan-400 bg-cyan-500/10'
              : 'border-slate-700/80 bg-slate-900/50 hover:border-indigo-500/60 hover:bg-slate-900/80'
          }`}
        >
          <input
            ref={fileInputRef}
            type="file"
            accept=".pdf,.docx,.md,.txt"
            className="hidden"
            onChange={(e) => {
              const f = e.target.files?.[0];
              if (f) {
                onUploadFile(f);
                e.target.value = '';
              }
            }}
          />
          <div className="w-8 h-8 rounded-lg bg-indigo-500/15 border border-indigo-500/30 flex items-center justify-center shrink-0 text-indigo-300 group-hover:scale-105 transition-transform">
            {uploading ? <Loader2 className="w-4 h-4 animate-spin" /> : <Upload className="w-4 h-4" />}
          </div>
          <div className="min-w-0">
            <div className="text-xs font-medium text-slate-200 truncate">
              {uploading ? 'Parsing document…' : 'Drop proposal or browse files'}
            </div>
            <div className="text-[11px] text-slate-400 font-mono">.pdf · .docx · .md · .txt</div>
          </div>
        </div>

        {/* Upload Success Notice Banner */}
        {uploadNotice && (
          <div className="rounded-lg border border-emerald-500/40 bg-emerald-500/15 px-2.5 py-1.5 text-[11px] text-emerald-200 flex items-center justify-between gap-2">
            <div className="flex items-start gap-1.5 min-w-0">
              <CheckCircle2 className="w-3.5 h-3.5 text-emerald-400 shrink-0 mt-0.5" />
              <span className="leading-snug font-mono">{uploadNotice}</span>
            </div>
            <button
              type="button"
              onClick={onDismissUploadNotice}
              className="p-0.5 rounded hover:bg-emerald-500/20 text-emerald-300 shrink-0"
              aria-label="Dismiss upload notice"
            >
              <X className="w-3 h-3" />
            </button>
          </div>
        )}

        {/* Title Input */}
        <div>
          <label className="block text-[11px] font-medium text-slate-400 mb-1">
            Proposal Title
          </label>
          <input
            type="text"
            value={title}
            disabled={isRunning}
            onChange={(e) => onTitleChange(e.target.value)}
            placeholder="e.g., Zero-Shot Sim-to-Real Humanoid Manipulation via Latent World Models"
            className="w-full rounded-lg bg-[#070B14] border border-slate-700/80 px-3 py-2 text-xs text-slate-100 placeholder:text-slate-600 focus:outline-none focus:border-indigo-500/80 focus:ring-1 focus:ring-indigo-500/40 transition-all disabled:opacity-60"
          />
        </div>

        {/* Voice Dictation Bar (shown when Gemini Audio Mode is ON) */}
        {audioEnabled && (
          <div className="rounded-xl border border-violet-500/35 bg-violet-500/10 p-2.5 space-y-2">
            <div className="flex items-center justify-between gap-2">
              <div className="flex items-center gap-1.5 text-[11px] font-medium text-violet-200">
                <Wand2 className="w-3.5 h-3.5 text-violet-400" />
                <span>Gemini Voice Dictation</span>
              </div>
              {recording && (
                <span className="text-[11px] font-mono text-rose-300 flex items-center gap-1">
                  <span className="w-1.5 h-1.5 rounded-full bg-rose-400 animate-ping" />
                  0:{String(recordSeconds).padStart(2, '0')}
                </span>
              )}
            </div>
            <div className="flex items-center gap-2">
              <button
                type="button"
                disabled={isRunning || transcribing}
                onClick={toggleRecording}
                className={`flex-1 inline-flex items-center justify-center gap-1.5 px-2.5 py-1.5 rounded-lg text-xs font-medium border transition-all ${
                  recording
                    ? 'bg-rose-500/25 border-rose-400 text-rose-200 animate-pulse'
                    : 'bg-violet-500/20 border-violet-400/50 text-violet-100 hover:bg-violet-500/30'
                }`}
              >
                {transcribing ? (
                  <>
                    <Loader2 className="w-3.5 h-3.5 animate-spin" />
                    Transcribing…
                  </>
                ) : recording ? (
                  <>
                    <Square className="w-3 h-3 fill-current" />
                    Stop & Insert
                  </>
                ) : (
                  <>
                    <Mic className="w-3.5 h-3.5" />
                    Dictate Revision
                  </>
                )}
              </button>

              <button
                type="button"
                disabled={isRunning || transcribing || recording}
                onClick={() => audioInputRef.current?.click()}
                title="Upload voice note audio (.wav, .mp3, .webm)"
                className="px-2.5 py-1.5 rounded-lg text-xs font-medium bg-slate-900/90 border border-slate-700 text-slate-300 hover:text-slate-100 hover:border-violet-400/50 transition-colors inline-flex items-center gap-1"
              >
                <FileUp className="w-3.5 h-3.5" />
                Audio
              </button>
              <input
                ref={audioInputRef}
                type="file"
                accept="audio/*"
                className="hidden"
                onChange={handleAudioFileChange}
              />
            </div>
            {voiceFeedback && (
              <div className="text-[11px] text-emerald-300 font-mono">{voiceFeedback}</div>
            )}
          </div>
        )}

        {/* Inline Markdown/Text Proposal Editor */}
        <div className="flex-1 flex flex-col min-h-[220px]">
          <div className="flex items-center justify-between gap-2 mb-1.5 flex-wrap">
            <label className="text-[11px] font-medium text-slate-400">
              Research Proposal Content (Markdown)
            </label>
            <div className="flex items-center gap-1">
              <span className="text-[10px] font-mono text-slate-500 mr-0.5 flex items-center gap-1">
                <Download className="w-2.5 h-2.5" />
                Export:
              </span>
              {(['md', 'docx', 'pdf'] as const).map((fmt) => (
                <button
                  key={fmt}
                  type="button"
                  disabled={!content.trim() || exportingFormat !== null}
                  onClick={() => onExportProposal(fmt, true)}
                  title={`Download proposal as .${fmt.toUpperCase()}`}
                  className="px-1.5 py-0.5 rounded text-[10px] font-mono uppercase bg-slate-900 border border-slate-700/90 text-slate-300 hover:text-cyan-200 hover:border-cyan-500/50 transition-colors disabled:opacity-40 inline-flex items-center gap-1"
                >
                  {exportingFormat === fmt && <Loader2 className="w-2.5 h-2.5 animate-spin" />}
                  {fmt}
                </button>
              ))}
            </div>
          </div>
          {isReevaluationMode && (
            <div className="text-[10px] font-mono text-cyan-300 mb-1">
              Editing revision of v{activeVersion} — ready to compute delta
            </div>
          )}
          <textarea
            value={content}
            disabled={isRunning}
            onChange={(e) => onContentChange(e.target.value)}
            placeholder="Paste your research proposal, claims, dataset details, validation protocol, and baselines..."
            spellCheck={false}
            className="flex-1 w-full resize-none rounded-xl bg-[#070B14] border border-slate-700/80 p-3 text-xs leading-relaxed font-mono text-slate-200 placeholder:text-slate-600 focus:outline-none focus:border-indigo-500/80 focus:ring-1 focus:ring-indigo-500/35 transition-all disabled:opacity-60"
          />
        </div>
      </div>

      {/* Primary Action Footer */}
      <div className="p-3.5 border-t border-slate-800/90 bg-[#080D1A]/90 space-y-2">
        <button
          type="button"
          disabled={isRunning || !content.trim()}
          onClick={() => onLaunchReview(false)}
          className={`w-full py-2.5 px-4 rounded-xl text-xs font-semibold tracking-wide flex items-center justify-center gap-2 transition-all shadow-lg disabled:opacity-50 disabled:cursor-not-allowed ${
            isReevaluationMode
              ? 'bg-gradient-to-r from-emerald-500 to-cyan-500 hover:from-emerald-400 hover:to-cyan-400 text-slate-950 shadow-emerald-500/20'
              : 'bg-gradient-to-r from-indigo-500 via-indigo-500 to-cyan-500 hover:from-indigo-400 hover:to-cyan-400 text-white shadow-indigo-500/25'
          }`}
        >
          {isRunning ? (
            <>
              <Loader2 className="w-4 h-4 animate-spin" />
              Running Multi-Agent Panel…
            </>
          ) : isReevaluationMode ? (
            <>
              <GitCompareArrows className="w-4 h-4" />
              Re-evaluate Revision (Compute Delta)
            </>
          ) : (
            <>
              <Play className="w-3.5 h-3.5 fill-current" />
              Launch Review Panel
            </>
          )}
        </button>

        {isReevaluationMode && !isRunning && (
          <button
            type="button"
            onClick={() => onLaunchReview(true)}
            className="w-full py-1.5 px-3 rounded-lg text-[11px] font-medium text-slate-400 hover:text-slate-200 hover:bg-slate-800/60 transition-colors flex items-center justify-center gap-1.5"
          >
            <RotateCcw className="w-3 h-3" />
            Or launch as fresh v1 (ignore parent)
          </button>
        )}
      </div>
    </aside>
  );
};
