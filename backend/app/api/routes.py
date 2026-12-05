"""REST and SSE API routes for ReviewX AI."""

from __future__ import annotations

from typing import Literal, Optional
from fastapi import APIRouter, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import Response, StreamingResponse

from app.config import get_settings
from app.models.schemas import (
    AudioBriefingRequest,
    AudioBriefingResponse,
    AudioTranscribeResponse,
    CreateReviewRequest,
    CreateReviewResponse,
    ExportProposalRequest,
    HealthResponse,
    ReviewListResponse,
    ReviewSession,
    SamplesResponse,
    UploadResponse,
)
from app.services.exporter import export_proposal
from app.services.gemini_client import gemini_client
from app.services.orchestrator import orchestrator
from app.services.parser import parse_uploaded_file
from app.services.samples import get_sample_proposals
from app.services.store import session_store

router = APIRouter(prefix="/api", tags=["reviewx"])


@router.get("/health", response_model=HealthResponse)
async def health_check() -> HealthResponse:
    settings = get_settings()
    return HealthResponse(
        status="ok",
        mode=settings.mode,  # type: ignore[arg-type]
        model=settings.gemini_model,
        tts_model=settings.gemini_tts_model,
        audio_available=True,
    )


@router.get("/samples", response_model=SamplesResponse)
async def list_samples() -> SamplesResponse:
    return SamplesResponse(samples=get_sample_proposals())


@router.post("/proposals/upload", response_model=UploadResponse)
async def upload_proposal(file: UploadFile = File(...)) -> UploadResponse:
    return await parse_uploaded_file(file)


@router.post("/proposals/export")
async def export_proposal_endpoint(request: ExportProposalRequest) -> Response:
    session = session_store.get(request.session_id) if request.session_id else None
    payload, mime_type, filename = export_proposal(
        title=request.title,
        content=request.content,
        fmt=request.format,
        session=session,
        include_review_appendix=request.include_review_appendix,
    )
    return Response(
        content=payload,
        media_type=mime_type,
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Access-Control-Expose-Headers": "Content-Disposition",
        },
    )


@router.post("/reviews", response_model=CreateReviewResponse)
async def create_review(request: CreateReviewRequest) -> CreateReviewResponse:
    session = session_store.create_session(
        title=request.title,
        content=request.content,
        parent_session_id=request.parent_session_id,
        enable_audio=request.enable_audio,
    )
    orchestrator.start_session(session.session_id)
    return CreateReviewResponse(
        session_id=session.session_id,
        version=session.version,
        status="queued",
    )


@router.get("/reviews/{session_id}/stream")
async def stream_review(session_id: str) -> StreamingResponse:
    session = session_store.get(session_id)
    if session is None:
        raise HTTPException(status_code=404, detail=f"Review session '{session_id}' not found.")
    return StreamingResponse(
        orchestrator.stream_events(session_id),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.get("/reviews/{session_id}/export")
async def export_review_session(
    session_id: str,
    format: Literal["md", "docx", "pdf"] = Query(default="pdf"),
    include_review_appendix: bool = Query(default=True),
) -> Response:
    session = session_store.get(session_id)
    if session is None:
        raise HTTPException(status_code=404, detail=f"Review session '{session_id}' not found.")
    payload, mime_type, filename = export_proposal(
        title=session.title,
        content=session.content,
        fmt=format,
        session=session,
        include_review_appendix=include_review_appendix,
    )
    return Response(
        content=payload,
        media_type=mime_type,
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Access-Control-Expose-Headers": "Content-Disposition",
        },
    )


@router.get("/reviews/{session_id}", response_model=ReviewSession)
async def get_review(session_id: str) -> ReviewSession:
    session = session_store.get(session_id)
    if session is None:
        raise HTTPException(status_code=404, detail=f"Review session '{session_id}' not found.")
    return session


@router.get("/reviews", response_model=ReviewListResponse)
async def list_reviews() -> ReviewListResponse:
    return ReviewListResponse(sessions=session_store.list_sessions())


@router.post("/audio/briefing", response_model=AudioBriefingResponse)
async def audio_briefing(request: AudioBriefingRequest) -> AudioBriefingResponse:
    session = session_store.get(request.session_id)
    if session is None:
        raise HTTPException(status_code=404, detail=f"Review session '{request.session_id}' not found.")

    (
        audio_b64,
        mime_type,
        fallback_speech,
        segments,
        audio_source,
        fallback_reason,
    ) = await gemini_client.synthesize_audio_briefing(
        session=session,
        mode=request.mode,
    )
    return AudioBriefingResponse(
        session_id=session.session_id,
        mode=request.mode,
        audio_base64=audio_b64,
        mime_type=mime_type,
        fallback_speech=fallback_speech,
        audio_source=audio_source,  # type: ignore[arg-type]
        fallback_reason=fallback_reason,
        segments=segments,
    )


@router.post("/audio/transcribe", response_model=AudioTranscribeResponse)
async def transcribe_audio(
    audio: UploadFile = File(...),
    context: Optional[str] = Form(default=None),
) -> AudioTranscribeResponse:
    audio_bytes = await audio.read()
    if not audio_bytes:
        raise HTTPException(status_code=400, detail="Uploaded audio payload is empty.")
    mime_type = audio.content_type or "audio/webm"
    transcript, suggested_revision, mode = await gemini_client.transcribe_audio(
        audio_bytes=audio_bytes,
        mime_type=mime_type,
        context=context,
    )
    return AudioTranscribeResponse(
        transcript=transcript,
        suggested_revision=suggested_revision,
        mode=mode,  # type: ignore[arg-type]
    )
