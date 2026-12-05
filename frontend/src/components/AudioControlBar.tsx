import React, { useCallback, useEffect, useRef, useState } from 'react';
import {
  AlertCircle,
  AudioLines,
  Loader2,
  Pause,
  Play,
  Square,
  Swords,
  Volume2,
  VolumeX,
} from 'lucide-react';
import { fetchAudioBriefing } from '../api/client';
import { AGENT_META, normalizeAgentId } from '../constants/agents';
import type { AgentNodeId, AudioSegment } from '../types/review';

interface AudioControlBarProps {
  sessionId: string | null;
  hasVerdict: boolean;
  hasDebates: boolean;
  onSpeakingAgentChange: (agentId: AgentNodeId | null, caption?: string | null) => void;
  onError: (msg: string) => void;
}

// Minimal 44-byte silent WAV data URI used solely to unlock browser autoplay synchronously inside a click handler
const SILENT_WAV_DATA_URI =
  'data:audio/wav;base64,UklGRigAAABXQVZFZm10IBIAAAABAAEARKwAAIhYAQACABAAAABkYXRhAgAAAAEA';

// Soft, comfortable default playback volumes for a pleasant professional briefing tone
const DEFAULT_AUDIO_VOLUME = 0.78;
const DEFAULT_SPEECH_VOLUME = 0.82;

const PREFERRED_SOFT_VOICES = [
  'ava',
  'samantha',
  'serena',
  'karen',
  'moira',
  'allison',
  'google us english',
  'microsoft aria',
  'microsoft jenny',
];

function splitLongText(text: string, maxChars = 220): string[] {
  const cleaned = text.replace(/\s+/g, ' ').trim();
  if (!cleaned) return [];
  if (cleaned.length <= maxChars) return [cleaned];

  const sentences = cleaned.match(/[^.!?]+[.!?]+|[^.!?]+$/g) || [cleaned];
  const chunks: string[] = [];
  let current = '';

  for (const raw of sentences) {
    const s = raw.trim();
    if (!s) continue;
    if ((current + ' ' + s).trim().length <= maxChars) {
      current = (current + ' ' + s).trim();
    } else {
      if (current) chunks.push(current);
      if (s.length > maxChars) {
        const words = s.split(' ');
        let buf = '';
        for (const w of words) {
          if ((buf + ' ' + w).trim().length <= maxChars) {
            buf = (buf + ' ' + w).trim();
          } else {
            if (buf) chunks.push(buf);
            buf = w;
          }
        }
        current = buf;
      } else {
        current = s;
      }
    }
  }
  if (current) chunks.push(current);
  return chunks;
}

function pickEnglishVoice(voices: SpeechSynthesisVoice[]): SpeechSynthesisVoice | null {
  if (!voices.length) return null;
  const englishVoices = voices.filter((v) => /^en/i.test(v.lang));
  const pool = englishVoices.length > 0 ? englishVoices : voices;

  const isEnhanced = (name: string) => /(enhanced|premium|natural)/i.test(name);

  // 1. Prefer named warm/soft professional voices, prioritizing Enhanced/Premium/Natural variants first
  for (const preferred of PREFERRED_SOFT_VOICES) {
    const enhancedMatch = pool.find(
      (v) => v.name.toLowerCase().includes(preferred) && isEnhanced(v.name)
    );
    if (enhancedMatch) return enhancedMatch;
  }
  for (const preferred of PREFERRED_SOFT_VOICES) {
    const namedMatch = pool.find((v) => v.name.toLowerCase().includes(preferred));
    if (namedMatch) return namedMatch;
  }

  // 2. Any English voice marked Enhanced / Premium / Natural
  const anyNatural = pool.find((v) => isEnhanced(v.name));
  if (anyNatural) return anyNatural;

  // 3. Fall back cleanly to local en-US -> local en -> any en -> first voice
  const localEnUS = pool.find((v) => v.localService && /^en[-_]US/i.test(v.lang));
  if (localEnUS) return localEnUS;
  const localEn = pool.find((v) => v.localService && /^en/i.test(v.lang));
  if (localEn) return localEn;
  return pool[0] || voices[0] || null;
}

export const AudioControlBar: React.FC<AudioControlBarProps> = ({
  sessionId,
  hasVerdict,
  hasDebates,
  onSpeakingAgentChange,
  onError,
}) => {
  const [loadingMode, setLoadingMode] = useState<'summary' | 'debate' | null>(null);
  const [activeMode, setActiveMode] = useState<'summary' | 'debate' | null>(null);
  const [isPlaying, setIsPlaying] = useState(false);
  const [isPaused, setIsPaused] = useState(false);
  const [isMuted, setIsMuted] = useState(false);
  const [sourceType, setSourceType] = useState<'gemini_live' | 'gemini_tts' | 'browser_speech' | null>(null);
  const [statusNote, setStatusNote] = useState<string | null>(null);
  const [segments, setSegments] = useState<AudioSegment[]>([]);
  const [currentIdx, setCurrentIdx] = useState<number>(0);

  // Store callback props in refs so playback callbacks & lifecycle effects NEVER depend on prop identity
  const onSpeakingAgentChangeRef = useRef(onSpeakingAgentChange);
  onSpeakingAgentChangeRef.current = onSpeakingAgentChange;
  const onErrorRef = useRef(onError);
  onErrorRef.current = onError;

  // Persistent <audio> element preserves browser autoplay permission across async fetch
  const audioElRef = useRef<HTMLAudioElement | null>(null);
  const audioUrlRef = useRef<string | null>(null);
  const segmentTimersRef = useRef<number[]>([]);
  const speechKeepAliveRef = useRef<number | null>(null);
  // Keep strong references to active SpeechSynthesisUtterance instances to prevent Chrome GC bug
  const utterancesRef = useRef<SpeechSynthesisUtterance[]>([]);
  const voicesRef = useRef<SpeechSynthesisVoice[]>([]);
  const cancelledRef = useRef<boolean>(false);
  const mutedRef = useRef<boolean>(false);
  // Monotonic token invalidates stale unlock promises, fetch responses, and <audio> events
  const playbackTokenRef = useRef<number>(0);
  const fetchIdRef = useRef<number>(0);
  const prevSessionIdRef = useRef<string | null>(sessionId);

  useEffect(() => {
    mutedRef.current = isMuted;
    if (audioElRef.current) {
      audioElRef.current.muted = isMuted;
      audioElRef.current.volume = isMuted ? 0 : DEFAULT_AUDIO_VOLUME;
    }
  }, [isMuted]);

  // Load browser speech voices safely (handling async voiceschanged on Chrome/Safari)
  useEffect(() => {
    if (typeof window === 'undefined' || !('speechSynthesis' in window)) return;
    const loadVoices = () => {
      const list = window.speechSynthesis.getVoices();
      if (list && list.length > 0) {
        voicesRef.current = list;
      }
    };
    loadVoices();
    window.speechSynthesis.addEventListener?.('voiceschanged', loadVoices);
    return () => {
      window.speechSynthesis.removeEventListener?.('voiceschanged', loadVoices);
    };
  }, []);

  const clearTimers = useCallback(() => {
    for (const t of segmentTimersRef.current) {
      window.clearTimeout(t);
    }
    segmentTimersRef.current = [];
    if (speechKeepAliveRef.current !== null) {
      window.clearInterval(speechKeepAliveRef.current);
      speechKeepAliveRef.current = null;
    }
  }, []);

  const revokeAudioUrl = useCallback(() => {
    if (audioUrlRef.current) {
      URL.revokeObjectURL(audioUrlRef.current);
      audioUrlRef.current = null;
    }
  }, []);

  const stopPlayback = useCallback(
    (preserveNote = false) => {
      playbackTokenRef.current += 1;
      cancelledRef.current = true;
      clearTimers();

      const audio = audioElRef.current;
      if (audio) {
        audio.onloadedmetadata = null;
        audio.onended = null;
        audio.onerror = null;
        try {
          audio.pause();
          audio.currentTime = 0;
        } catch {
          // Ignore pause/seek errors on unloaded media
        }
      }
      revokeAudioUrl();

      utterancesRef.current = [];
      if (typeof window !== 'undefined' && 'speechSynthesis' in window) {
        if (window.speechSynthesis.speaking || window.speechSynthesis.pending) {
          window.speechSynthesis.cancel();
        }
      }

      setIsPlaying(false);
      setIsPaused(false);
      setActiveMode(null);
      if (!preserveNote) {
        setStatusNote(null);
      }
      onSpeakingAgentChangeRef.current(null, null);
    },
    [clearTimers, revokeAudioUrl]
  );

  const stopPlaybackRef = useRef(stopPlayback);
  stopPlaybackRef.current = stopPlayback;

  // Strictly run cleanup once on unmount (empty dependency array prevents self-stopping on re-renders)
  useEffect(() => {
    return () => {
      stopPlaybackRef.current();
    };
  }, []);

  // Reset playback ONLY when sessionId actually changes (never on callback prop identity changes)
  useEffect(() => {
    if (prevSessionIdRef.current !== sessionId) {
      prevSessionIdRef.current = sessionId;
      stopPlaybackRef.current();
      setSegments([]);
      setSourceType(null);
    }
  }, [sessionId]);

  const speakSegmentsWithBrowser = useCallback(
    (segs: AudioSegment[], note?: string | null) => {
      if (!segs.length) {
        stopPlaybackRef.current();
        return;
      }

      const speechToken = ++playbackTokenRef.current;
      cancelledRef.current = false;
      clearTimers();
      utterancesRef.current = [];
      const hasSpeech = typeof window !== 'undefined' && 'speechSynthesis' in window;
      setSourceType('browser_speech');
      setIsPlaying(true);
      setIsPaused(false);
      if (note) setStatusNote(note);

      const queue: Array<{ segIdx: number; seg: AudioSegment; chunk: string }> = [];
      segs.forEach((seg, segIdx) => {
        const chunks = splitLongText(seg.text, 220);
        for (const chunk of chunks) {
          queue.push({ segIdx, seg, chunk });
        }
      });

      if (!queue.length) {
        stopPlaybackRef.current();
        return;
      }

      const startSpeakingQueue = () => {
        if (cancelledRef.current || playbackTokenRef.current !== speechToken) return;

        if (hasSpeech && voicesRef.current.length === 0) {
          voicesRef.current = window.speechSynthesis.getVoices();
        }
        const preferredVoice = hasSpeech ? pickEnglishVoice(voicesRef.current) : null;

        if (hasSpeech) {
          speechKeepAliveRef.current = window.setInterval(() => {
            if (
              !cancelledRef.current &&
              playbackTokenRef.current === speechToken &&
              window.speechSynthesis.speaking &&
              !window.speechSynthesis.paused
            ) {
              window.speechSynthesis.resume();
            }
          }, 5000);
        }

        const speakItem = (qIdx: number) => {
          if (cancelledRef.current || playbackTokenRef.current !== speechToken || qIdx >= queue.length) {
            if (playbackTokenRef.current === speechToken) {
              clearTimers();
              utterancesRef.current = [];
              setIsPlaying(false);
              setIsPaused(false);
              onSpeakingAgentChangeRef.current(null, null);
            }
            return;
          }

          const item = queue[qIdx];
          setCurrentIdx(item.segIdx);
          const nodeId = normalizeAgentId(item.seg.speaker_id) || 'agent_chair';
          onSpeakingAgentChangeRef.current(nodeId, item.seg.text);

          if (hasSpeech) {
            const utterance = new SpeechSynthesisUtterance(item.chunk);
            const meta = AGENT_META[nodeId];
            if (preferredVoice) utterance.voice = preferredVoice;
            utterance.lang = preferredVoice?.lang || 'en-US';
            utterance.pitch = meta.speechPitch;
            utterance.rate = meta.speechRate;
            utterance.volume = mutedRef.current ? 0 : DEFAULT_SPEECH_VOLUME;

            let advanced = false;
            const advance = () => {
              if (advanced || cancelledRef.current || playbackTokenRef.current !== speechToken) return;
              advanced = true;
              speakItem(qIdx + 1);
            };

            utterance.onend = advance;
            utterance.onerror = (ev) => {
              if (cancelledRef.current || playbackTokenRef.current !== speechToken) return;
              if (ev.error === 'interrupted' || ev.error === 'canceled') return;
              setStatusNote(`Browser voice error (${ev.error || 'unknown'}) — advancing caption`);
              advance();
            };

            // Retain strong reference so Chrome GC never drops onend
            utterancesRef.current.push(utterance);

            if (window.speechSynthesis.paused) {
              window.speechSynthesis.resume();
            }
            window.speechSynthesis.speak(utterance);
          } else {
            const durationMs = Math.max(2200, Math.min(6000, item.chunk.length * 48));
            const timer = window.setTimeout(() => {
              if (!cancelledRef.current && playbackTokenRef.current === speechToken) {
                speakItem(qIdx + 1);
              }
            }, durationMs);
            segmentTimersRef.current.push(timer);
          }
        };

        speakItem(0);
      };

      // CRITICAL macOS Chrome/Safari fix: NEVER call cancel() and speak() in the same synchronous tick
      if (hasSpeech && (window.speechSynthesis.speaking || window.speechSynthesis.pending)) {
        window.speechSynthesis.cancel();
        const delayTimer = window.setTimeout(startSpeakingQueue, 80);
        segmentTimersRef.current.push(delayTimer);
      } else {
        startSpeakingQueue();
      }
    },
    [clearTimers]
  );

  const playGeminiAudio = useCallback(
    async (
      base64: string,
      mimeType: string,
      segs: AudioSegment[],
      engineSource: 'gemini_live' | 'gemini_tts' = 'gemini_tts'
    ) => {
      // Bump playback token immediately so any pending silent-unlock promise becomes a no-op
      const clipToken = ++playbackTokenRef.current;
      cancelledRef.current = false;

      let fallbackTriggered = false;
      const triggerFallback = (reason: string) => {
        if (fallbackTriggered || cancelledRef.current || playbackTokenRef.current !== clipToken) return;
        fallbackTriggered = true;
        clearTimers();
        revokeAudioUrl();
        speakSegmentsWithBrowser(segs, reason);
      };

      try {
        const cleaned = base64.replace(/\s+/g, '');
        const binary = atob(cleaned);
        const bytes = new Uint8Array(binary.length);
        for (let i = 0; i < binary.length; i++) {
          bytes[i] = binary.charCodeAt(i);
        }

        const blob = new Blob([bytes], { type: mimeType || 'audio/wav' });
        revokeAudioUrl();
        const objectUrl = URL.createObjectURL(blob);
        audioUrlRef.current = objectUrl;

        const audio = audioElRef.current || new Audio();
        audioElRef.current = audio;

        // Clear any stale handlers from prior clips or silent unlock before swapping src
        audio.onloadedmetadata = null;
        audio.onended = null;
        audio.onerror = null;

        setSourceType(engineSource);
        setIsPlaying(true);
        setIsPaused(false);
        setStatusNote(null);

        const scheduleCaptions = () => {
          if (cancelledRef.current || playbackTokenRef.current !== clipToken) return;
          clearTimers();
          if (!segs.length) return;
          const totalChars = segs.reduce((acc, s) => acc + Math.max(1, s.text.length), 0);
          const totalDurationMs =
            (Number.isFinite(audio.duration) && audio.duration > 0 ? audio.duration : 12) * 1000;
          let elapsed = 0;
          segs.forEach((seg, idx) => {
            const delay = elapsed;
            const timer = window.setTimeout(() => {
              if (cancelledRef.current || playbackTokenRef.current !== clipToken) return;
              setCurrentIdx(idx);
              onSpeakingAgentChangeRef.current(normalizeAgentId(seg.speaker_id) || 'agent_chair', seg.text);
            }, delay);
            segmentTimersRef.current.push(timer);
            elapsed += (Math.max(1, seg.text.length) / totalChars) * totalDurationMs;
          });
        };

        audio.onloadedmetadata = scheduleCaptions;
        audio.onended = () => {
          if (cancelledRef.current || playbackTokenRef.current !== clipToken) return;
          clearTimers();
          revokeAudioUrl();
          setIsPlaying(false);
          setIsPaused(false);
          onSpeakingAgentChangeRef.current(null, null);
        };
        audio.onerror = () => {
          if (cancelledRef.current || playbackTokenRef.current !== clipToken) return;
          triggerFallback('Gemini audio failed to decode — switched to Browser Voice');
        };

        audio.src = objectUrl;
        audio.currentTime = 0;
        audio.load();
        // Explicitly apply active volume/mute right before play()
        audio.muted = mutedRef.current;
        audio.volume = mutedRef.current ? 0 : DEFAULT_AUDIO_VOLUME;

        if (segs.length > 0) {
          setCurrentIdx(0);
          onSpeakingAgentChangeRef.current(normalizeAgentId(segs[0].speaker_id) || 'agent_chair', segs[0].text);
        }

        await audio.play();
      } catch (err) {
        if (cancelledRef.current || playbackTokenRef.current !== clipToken) return;
        const msg = err instanceof Error ? err.message : 'Autoplay blocked';
        triggerFallback(`Switched to Browser Voice (${msg})`);
      }
    },
    [clearTimers, revokeAudioUrl, speakSegmentsWithBrowser]
  );

  // Unlock persistent <audio> element synchronously inside click gesture BEFORE awaiting network fetch
  const unlockAudioGesture = useCallback((unlockToken: number) => {
    const audio = audioElRef.current;
    if (!audio) return;
    try {
      audio.onloadedmetadata = null;
      audio.onended = null;
      audio.onerror = null;
      audio.src = SILENT_WAV_DATA_URI;
      audio.muted = true;
      const playPromise = audio.play();
      if (playPromise && typeof playPromise.then === 'function') {
        playPromise
          .then(() => {
            // Strict token guard: if real playback or stopPlayback already started, do nothing!
            if (playbackTokenRef.current !== unlockToken || audio.src !== SILENT_WAV_DATA_URI) {
              return;
            }
            audio.pause();
            audio.currentTime = 0;
            audio.muted = mutedRef.current;
          })
          .catch(() => {
            if (playbackTokenRef.current !== unlockToken || audio.src !== SILENT_WAV_DATA_URI) {
              return;
            }
            audio.muted = mutedRef.current;
          });
      }
    } catch {
      // Ignore unlock errors; fallback handles playback if autoplay remains blocked
    }
  }, []);

  const handleTriggerBriefing = async (mode: 'summary' | 'debate') => {
    if (!sessionId) {
      onErrorRef.current('Run a review panel first before generating an audio briefing.');
      return;
    }

    stopPlayback();
    cancelledRef.current = false;
    const requestToken = ++playbackTokenRef.current;
    const fetchId = ++fetchIdRef.current;
    setLoadingMode(mode);
    setActiveMode(mode);
    setStatusNote(null);

    // Synchronously unlock browser audio element within user click gesture BEFORE async fetch
    unlockAudioGesture(requestToken);

    try {
      const res = await fetchAudioBriefing(sessionId, mode);
      if (cancelledRef.current || playbackTokenRef.current !== requestToken) return;
      const segs = res.segments || [];
      setSegments(segs);
      setCurrentIdx(0);

      if (res.audio_base64 && !res.fallback_speech) {
        const engineSource = res.audio_source === 'gemini_live' ? 'gemini_live' : 'gemini_tts';
        await playGeminiAudio(res.audio_base64, res.mime_type || 'audio/wav', segs, engineSource);
      } else {
        const note = res.fallback_reason ? `Browser Voice: ${res.fallback_reason}` : null;
        speakSegmentsWithBrowser(segs, note);
      }
    } catch (err) {
      if (cancelledRef.current || playbackTokenRef.current !== requestToken) return;
      const msg = err instanceof Error ? err.message : 'Failed to generate audio briefing';
      setStatusNote(msg);
      onErrorRef.current(msg);
      setActiveMode(null);
    } finally {
      if (fetchIdRef.current === fetchId) {
        setLoadingMode(null);
      }
    }
  };

  const togglePause = () => {
    if (!isPlaying) return;
    if ((sourceType === 'gemini_live' || sourceType === 'gemini_tts') && audioElRef.current) {
      if (isPaused) {
        audioElRef.current.muted = mutedRef.current;
        audioElRef.current.volume = mutedRef.current ? 0 : DEFAULT_AUDIO_VOLUME;
        void audioElRef.current.play().catch((err) => {
          const msg = err instanceof Error ? err.message : 'Resume blocked';
          setStatusNote(msg);
          onErrorRef.current(msg);
        });
        setIsPaused(false);
      } else {
        audioElRef.current.pause();
        setIsPaused(true);
      }
    } else if (sourceType === 'browser_speech' && typeof window !== 'undefined' && 'speechSynthesis' in window) {
      if (isPaused) {
        window.speechSynthesis.resume();
        setIsPaused(false);
      } else {
        window.speechSynthesis.pause();
        setIsPaused(true);
      }
    }
  };

  const activeSegment = segments[currentIdx] || null;
  const activeSpeakerId = activeSegment ? normalizeAgentId(activeSegment.speaker_id) : null;
  const activeSpeakerMeta = activeSpeakerId ? AGENT_META[activeSpeakerId] : null;

  return (
    <div className="shrink-0 border-t border-violet-500/35 bg-[#0C1224] px-4 py-2.5 flex flex-wrap items-center justify-between gap-3 z-30 shadow-[0_-8px_30px_rgba(0,0,0,0.45)]">
      {/* Persistent hidden <audio> element unlocked inside user click gesture */}
      <audio ref={audioElRef} preload="auto" playsInline className="hidden" />

      {/* Left: Gemini Audio Controls */}
      <div className="flex items-center gap-2.5 flex-wrap">
        <div className="flex items-center gap-2 pr-2 border-r border-slate-800">
          <div className="w-7 h-7 rounded-lg bg-violet-500/20 border border-violet-400/40 flex items-center justify-center text-violet-300">
            <AudioLines className={`w-4 h-4 ${isPlaying && !isPaused ? 'animate-pulse' : ''}`} />
          </div>
          <div className="leading-tight">
            <div className="flex items-center gap-1.5">
              <span className="text-xs font-semibold text-violet-200">Gemini Audio Console</span>
              {sourceType && (
                <span
                  title={statusNote || undefined}
                  className={`px-1.5 py-0.5 rounded text-[9px] font-mono font-semibold border ${
                    sourceType === 'gemini_live'
                      ? 'bg-cyan-500/20 text-cyan-200 border-cyan-400/50 shadow-[0_0_10px_rgba(34,211,238,0.28)]'
                      : sourceType === 'gemini_tts'
                        ? 'bg-emerald-500/15 text-emerald-300 border-emerald-500/40'
                        : 'bg-amber-500/15 text-amber-300 border-amber-500/40'
                  }`}
                >
                  {sourceType === 'gemini_live'
                    ? 'Gemini Live Audio'
                    : sourceType === 'gemini_tts'
                      ? 'Gemini TTS Audio'
                      : 'Browser Voice (Fallback)'}
                </span>
              )}
            </div>
            <div className="text-[10px] font-mono text-slate-400 truncate max-w-[230px]" title={statusNote || undefined}>
              {statusNote
                ? statusNote
                : sourceType === 'gemini_live'
                  ? 'Streaming via Gemini Live API'
                  : sourceType === 'gemini_tts'
                    ? 'Playing high-fidelity Gemini WAV'
                    : sourceType === 'browser_speech'
                      ? 'Multi-speaker browser speech synthesis'
                      : 'Chair & Debate Narration'}
            </div>
          </div>
        </div>

        <button
          type="button"
          disabled={!sessionId || !hasVerdict || loadingMode !== null}
          onClick={() => handleTriggerBriefing('summary')}
          title={
            !sessionId || !hasVerdict
              ? 'Run a review panel first to generate the Chair Verdict briefing'
              : 'Play Review Chair executive audio briefing'
          }
          className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium border transition-all disabled:opacity-45 ${
            activeMode === 'summary' && isPlaying
              ? 'bg-violet-500/30 border-violet-400 text-violet-100'
              : 'bg-slate-900 border-slate-700 text-slate-200 hover:border-violet-400/60 hover:bg-violet-500/15'
          }`}
        >
          {loadingMode === 'summary' ? (
            <Loader2 className="w-3.5 h-3.5 animate-spin" />
          ) : (
            <Volume2 className="w-3.5 h-3.5 text-violet-300" />
          )}
          Play Chair Briefing
        </button>

        <button
          type="button"
          disabled={!sessionId || (!hasDebates && !hasVerdict) || loadingMode !== null}
          onClick={() => handleTriggerBriefing('debate')}
          title={
            !sessionId || (!hasDebates && !hasVerdict)
              ? 'Run a review panel first to generate Debate Highlights audio'
              : 'Play multi-agent adversarial debate highlights'
          }
          className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium border transition-all disabled:opacity-45 ${
            activeMode === 'debate' && isPlaying
              ? 'bg-orange-500/25 border-orange-400 text-orange-100'
              : 'bg-slate-900 border-slate-700 text-slate-200 hover:border-orange-400/60 hover:bg-orange-500/15'
          }`}
        >
          {loadingMode === 'debate' ? (
            <Loader2 className="w-3.5 h-3.5 animate-spin" />
          ) : (
            <Swords className="w-3.5 h-3.5 text-orange-300" />
          )}
          Play Debate Highlights
        </button>

        {/* Playback Transport & Volume Mute Controls */}
        <div className="flex items-center gap-1.5 pl-1">
          {isPlaying && (
            <>
              <button
                type="button"
                onClick={togglePause}
                className="p-1.5 rounded-lg bg-slate-800 border border-slate-700 text-slate-200 hover:bg-slate-700 transition-colors"
                title={isPaused ? 'Resume' : 'Pause'}
              >
                {isPaused ? <Play className="w-3.5 h-3.5 fill-current" /> : <Pause className="w-3.5 h-3.5" />}
              </button>
              <button
                type="button"
                onClick={() => stopPlayback()}
                className="p-1.5 rounded-lg bg-rose-500/20 border border-rose-500/40 text-rose-200 hover:bg-rose-500/30 transition-colors"
                title="Stop"
              >
                <Square className="w-3.5 h-3.5 fill-current" />
              </button>
            </>
          )}

          <button
            type="button"
            onClick={() => setIsMuted((m) => !m)}
            className={`p-1.5 rounded-lg border transition-colors ${
              isMuted
                ? 'bg-rose-500/20 border-rose-500/40 text-rose-300'
                : 'bg-slate-900 border-slate-700 text-slate-300 hover:text-slate-100 hover:border-slate-600'
            }`}
            title={isMuted ? 'Unmute Audio' : 'Mute Audio'}
            aria-label={isMuted ? 'Unmute Audio' : 'Mute Audio'}
          >
            {isMuted ? <VolumeX className="w-3.5 h-3.5" /> : <Volume2 className="w-3.5 h-3.5" />}
          </button>
        </div>
      </div>

      {/* Right: Equalizer + Synchronized Live Subtitle Caption */}
      <div className="flex-1 min-w-[260px] max-w-2xl flex items-center gap-3 rounded-xl bg-[#070B14] border border-slate-800 px-3 py-1.5">
        {isPlaying && !isPaused && !isMuted ? (
          <div className="flex items-end gap-[2.5px] h-4 shrink-0">
            <span className="w-[3px] h-4 rounded-full bg-violet-400 eq-bar-1 origin-bottom" />
            <span className="w-[3px] h-4 rounded-full bg-cyan-400 eq-bar-2 origin-bottom" />
            <span className="w-[3px] h-4 rounded-full bg-indigo-400 eq-bar-3 origin-bottom" />
            <span className="w-[3px] h-4 rounded-full bg-emerald-400 eq-bar-4 origin-bottom" />
          </div>
        ) : statusNote && !isPlaying ? (
          <AlertCircle className="w-3.5 h-3.5 text-amber-400 shrink-0" />
        ) : (
          <span className="w-2 h-2 rounded-full bg-slate-600 shrink-0" />
        )}

        <div className="min-w-0 flex-1 text-xs truncate">
          {activeSegment && isPlaying ? (
            <>
              <span
                style={{ color: activeSpeakerMeta?.accentHex || '#A78BFA' }}
                className="font-semibold mr-2"
              >
                {activeSegment.speaker_name}:
              </span>
              <span className="text-slate-200">{activeSegment.text}</span>
            </>
          ) : isMuted ? (
            <span className="text-rose-300">Audio muted — click the volume icon to unmute playback.</span>
          ) : (
            <span className="text-slate-500">
              {hasVerdict
                ? 'Ready — click Play Chair Briefing or Play Debate Highlights to narrate with live graph highlighting.'
                : 'Complete a review run to unlock multi-speaker Gemini Audio narration.'}
            </span>
          )}
        </div>

        {segments.length > 0 && isPlaying && (
          <span className="text-[10px] font-mono text-slate-500 shrink-0">
            {currentIdx + 1}/{segments.length}
          </span>
        )}
      </div>
    </div>
  );
};
