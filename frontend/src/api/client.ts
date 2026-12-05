import type {
  AudioBriefingResponse,
  ExportProposalRequest,
  HealthStatus,
  ReviewEvent,
  ReviewEventType,
  ReviewSession,
  SampleProposal,
  TranscribeResponse,
  UploadResponse,
} from '../types/review';

const API_BASE = '/api';

async function handleJson<T>(res: Response): Promise<T> {
  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const data = await res.json();
      detail = data.detail || data.message || detail;
    } catch {
      const text = await res.text().catch(() => '');
      if (text) detail = text;
    }
    throw new Error(detail);
  }
  return res.json() as Promise<T>;
}

export async function fetchHealth(): Promise<HealthStatus> {
  const res = await fetch(`${API_BASE}/health`);
  return handleJson<HealthStatus>(res);
}

export async function fetchSamples(): Promise<SampleProposal[]> {
  const res = await fetch(`${API_BASE}/samples`);
  const data = await handleJson<{ samples: SampleProposal[] }>(res);
  return data.samples ?? [];
}

export async function uploadProposal(file: File): Promise<UploadResponse> {
  const form = new FormData();
  form.append('file', file);
  // Intentionally omit Content-Type so the browser sets multipart boundary automatically
  const res = await fetch(`${API_BASE}/proposals/upload`, {
    method: 'POST',
    body: form,
  });
  return handleJson<UploadResponse>(res);
}

export async function exportProposal(body: ExportProposalRequest): Promise<{ filename: string }> {
  const res = await fetch(`${API_BASE}/proposals/export`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  });

  if (!res.ok) {
    let detail = `Export failed (${res.status})`;
    try {
      const data = await res.json();
      detail = data.detail || data.message || detail;
    } catch {
      const text = await res.text().catch(() => '');
      if (text) detail = text;
    }
    throw new Error(detail);
  }

  const blob = await res.blob();
  const cd = res.headers.get('Content-Disposition') || '';
  const match = cd.match(/filename\*?=(?:UTF-8''|")?([^";\n]+)"?/i);
  const safeSlug =
    (body.title || 'reviewx-proposal')
      .toLowerCase()
      .replace(/[^a-z0-9]+/g, '-')
      .replace(/^-+|-+$/g, '')
      .slice(0, 60) || 'reviewx-proposal';
  const filename = match?.[1] ? decodeURIComponent(match[1].replace(/"/g, '')) : `${safeSlug}.${body.format}`;

  const url = URL.createObjectURL(blob);
  const anchor = document.createElement('a');
  anchor.href = url;
  anchor.download = filename;
  document.body.appendChild(anchor);
  anchor.click();
  document.body.removeChild(anchor);
  window.setTimeout(() => URL.revokeObjectURL(url), 1500);

  return { filename };
}

export interface CreateReviewRequest {
  title: string;
  content: string;
  parent_session_id?: string | null;
  enable_audio?: boolean;
}

export interface CreateReviewResponse {
  session_id: string;
  version: number;
  status: string;
}

export async function createReview(body: CreateReviewRequest): Promise<CreateReviewResponse> {
  const res = await fetch(`${API_BASE}/reviews`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  });
  return handleJson<CreateReviewResponse>(res);
}

export async function fetchReview(sessionId: string): Promise<ReviewSession> {
  const res = await fetch(`${API_BASE}/reviews/${encodeURIComponent(sessionId)}`);
  return handleJson<ReviewSession>(res);
}

export async function fetchReviews(): Promise<ReviewSession[]> {
  const res = await fetch(`${API_BASE}/reviews`);
  const data = await handleJson<{ sessions: ReviewSession[] }>(res);
  return data.sessions ?? [];
}

export async function fetchAudioBriefing(
  sessionId: string,
  mode: 'summary' | 'debate'
): Promise<AudioBriefingResponse> {
  const res = await fetch(`${API_BASE}/audio/briefing`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ session_id: sessionId, mode }),
  });
  return handleJson<AudioBriefingResponse>(res);
}

export async function transcribeAudio(
  audioBlob: Blob,
  filename = 'voice-note.webm',
  context?: string
): Promise<TranscribeResponse> {
  const form = new FormData();
  form.append('audio', audioBlob, filename);
  if (context) {
    form.append('context', context);
  }
  const res = await fetch(`${API_BASE}/audio/transcribe`, {
    method: 'POST',
    body: form,
  });
  return handleJson<TranscribeResponse>(res);
}

const STREAM_EVENT_TYPES: ReviewEventType[] = [
  'session_started',
  'ingestion_started',
  'extraction_completed',
  'agent_started',
  'agent_thinking',
  'agent_completed',
  'debate_triggered',
  'debate_turn',
  'debate_resolved',
  'chair_started',
  'chair_completed',
  'delta_computed',
  'review_completed',
  'error',
];

export function subscribeReviewStream(
  sessionId: string,
  callbacks: {
    onEvent: (event: ReviewEvent) => void;
    onComplete?: () => void;
    onError?: (err: string) => void;
  }
): () => void {
  const url = `${API_BASE}/reviews/${encodeURIComponent(sessionId)}/stream`;
  const es = new EventSource(url);
  let closed = false;
  let completed = false;
  const seenIds = new Set<string>();

  const cleanup = () => {
    if (!closed) {
      closed = true;
      es.close();
    }
  };

  const handleFrame = (fallbackType: string, rawData: string) => {
    if (closed || !rawData) return;
    try {
      const parsed = JSON.parse(rawData) as Partial<ReviewEvent>;
      const event: ReviewEvent = {
        id: parsed.id || `${fallbackType}-${Date.now()}-${Math.random().toString(36).slice(2, 7)}`,
        type: (parsed.type || fallbackType) as ReviewEventType,
        timestamp: parsed.timestamp || new Date().toISOString(),
        agent_id: parsed.agent_id ?? null,
        payload: (parsed.payload && typeof parsed.payload === 'object' ? parsed.payload : {}) as Record<
          string,
          unknown
        >,
      };

      if (seenIds.has(event.id)) return;
      seenIds.add(event.id);

      callbacks.onEvent(event);

      if (event.type === 'review_completed') {
        completed = true;
        cleanup();
        callbacks.onComplete?.();
      } else if (event.type === 'error') {
        const msg = String(event.payload.message || event.payload.error || 'Review pipeline error');
        cleanup();
        callbacks.onError?.(msg);
      }
    } catch {
      // Ignore malformed heartbeat frames
    }
  };

  for (const eventType of STREAM_EVENT_TYPES) {
    es.addEventListener(eventType, (evt: MessageEvent) => {
      handleFrame(eventType, evt.data);
    });
  }

  es.onmessage = (evt: MessageEvent) => {
    handleFrame('message', evt.data);
  };

  es.onerror = () => {
    if (closed || completed) return;
    cleanup();
    callbacks.onError?.('Stream connection closed unexpectedly.');
  };

  return cleanup;
}
