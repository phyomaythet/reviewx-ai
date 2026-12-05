"""Comprehensive end-to-end API, SSE streaming, debate, delta, and audio tests for ReviewX AI."""

from __future__ import annotations

import io
import json
from typing import Any

import pytest
from docx import Document
from fastapi.testclient import TestClient


@pytest.fixture(autouse=True)
def configure_test_env(monkeypatch: pytest.MonkeyPatch, tmp_path):
    """Run tests fast and deterministically in simulation mode with isolated persistence."""
    monkeypatch.setenv("REVIEWX_MOCK_MODE", "true")
    monkeypatch.setenv("REVIEWX_SIM_DELAY_MS", "0")
    monkeypatch.setenv("REVIEWX_STORE_PATH", str(tmp_path / "sessions.json"))
    from app.services.store import session_store

    session_store._persist_path = str(tmp_path / "sessions.json")
    session_store.clear()
    yield
    session_store.clear()


@pytest.fixture
def client() -> TestClient:
    from app.main import app

    return TestClient(app)


def _parse_sse_stream(raw_text: str) -> list[dict[str, Any]]:
    """Parse SSE frames into a list of (event_name, parsed_json_data) dicts."""
    frames: list[dict[str, Any]] = []
    for block in raw_text.strip().split("\n\n"):
        event_name = None
        data_lines: list[str] = []
        for line in block.splitlines():
            if line.startswith("event:"):
                event_name = line.split(":", 1)[1].strip()
            elif line.startswith("data:"):
                data_lines.append(line.split(":", 1)[1].strip())
        if event_name and data_lines:
            parsed = json.loads("\n".join(data_lines))
            frames.append({"event": event_name, "data": parsed})
    return frames


def test_health_endpoint(client: TestClient):
    resp = client.get("/api/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["mode"] == "simulation"
    assert body["model"] == "gemini-2.5-flash"
    assert body["tts_model"] == "gemini-2.5-flash-preview-tts"
    assert body["audio_available"] is True


def test_samples_endpoint(client: TestClient):
    resp = client.get("/api/samples")
    assert resp.status_code == 200
    samples = resp.json()["samples"]
    assert len(samples) == 3
    ids = [s["id"] for s in samples]
    assert ids == ["embodied-world-models", "solid-state-battery", "aviation-trajectory-ai"]
    assert samples[0]["domain"] == "Embodied AI & World Models"
    assert samples[2]["domain"] == "Aviation & Aerospace AI"
    for sample in samples:
        assert sample["id"]
        assert sample["title"]
        assert sample["domain"]
        assert len(sample["content"]) > 200
        assert len(sample["revised_content"]) > 200


def test_upload_txt_md_docx_pdf_and_validation(client: TestClient):
    # .txt upload
    txt_content = (
        "Latent Video World Models for Robotics\n\n"
        "This research proposal investigates latent video world models for zero-shot dexterous manipulation across multi-site robotics labs."
    )
    resp_txt = client.post(
        "/api/proposals/upload",
        files={"file": ("proposal.txt", txt_content.encode("utf-8"), "text/plain")},
    )
    assert resp_txt.status_code == 200
    data_txt = resp_txt.json()
    assert data_txt["format"] == "txt"
    assert data_txt["title"] == "Latent Video World Models for Robotics"
    assert data_txt["char_count"] == len(txt_content)
    assert "world models" in data_txt["content"]

    # .md upload
    md_content = "# Solid-State Battery Study\n\nWe propose a physics-informed equivariant GNN for sulfide electrolytes validated with AIMD."
    resp_md = client.post(
        "/api/proposals/upload",
        files={"file": ("battery.md", md_content.encode("utf-8"), "text/markdown")},
    )
    assert resp_md.status_code == 200
    data_md = resp_md.json()
    assert data_md["format"] == "md"
    assert data_md["title"] == "Solid-State Battery Study"

    # .docx upload (paragraphs + table)
    doc = Document()
    doc.add_heading("Humanoid Manipulation Benchmark", level=1)
    doc.add_paragraph(
        "Multi-site out-of-distribution evaluation of quantized latent video world models with N = 640 physical manipulation trials."
    )
    tbl = doc.add_table(rows=2, cols=2)
    tbl.rows[0].cells[0].text = "Baseline"
    tbl.rows[0].cells[1].text = "OOD Success"
    tbl.rows[1].cells[0].text = "OpenVLA"
    tbl.rows[1].cells[1].text = "71.2%"
    buf = io.BytesIO()
    doc.save(buf)
    buf.seek(0)
    resp_docx = client.post(
        "/api/proposals/upload",
        files={
            "file": (
                "protocol.docx",
                buf.getvalue(),
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
    )
    assert resp_docx.status_code == 200
    data_docx = resp_docx.json()
    assert data_docx["format"] == "docx"
    assert data_docx["title"] == "Humanoid Manipulation Benchmark"
    assert "N = 640 physical manipulation trials" in data_docx["content"]
    assert "OpenVLA" in data_docx["content"]
    assert "71.2%" in data_docx["content"]

    # .pdf upload (generated minimal valid PDF via exporter)
    from app.services.exporter import export_pdf

    pdf_bytes = export_pdf(
        title="Zero-Contrail 4D Aviation Proposal",
        content=(
            "## Abstract\n"
            "Operational 51-member ECMWF ENS forecasts reduce contrail forcing by 31.4% across N = 1,240 multi-season flights."
        ),
        include_review_appendix=False,
    )
    resp_pdf = client.post(
        "/api/proposals/upload",
        files={"file": ("aviation_contrail_study.pdf", pdf_bytes, "application/pdf")},
    )
    assert resp_pdf.status_code == 200
    data_pdf = resp_pdf.json()
    assert data_pdf["format"] == "pdf"
    assert data_pdf["title"]
    assert "ECMWF ENS" in data_pdf["content"]

    # Image-only / empty-text PDF -> 400
    empty_pdf = (
        b"%PDF-1.4\n"
        b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n"
        b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n"
        b"3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] >>\nendobj\n"
        b"xref\n0 4\n0000000000 65535 f \n0000000009 00000 n \n0000000058 00000 n \n0000000115 00000 n \n"
        b"trailer\n<< /Size 4 /Root 1 0 R >>\nstartxref\n190\n%%EOF\n"
    )
    resp_empty_pdf = client.post(
        "/api/proposals/upload",
        files={"file": ("scanned.pdf", empty_pdf, "application/pdf")},
    )
    assert resp_empty_pdf.status_code == 400
    assert "extractable text" in resp_empty_pdf.json()["detail"].lower()

    # Unsupported format -> 400
    resp_bad = client.post(
        "/api/proposals/upload",
        files={"file": ("malware.exe", b"binary payload here", "application/octet-stream")},
    )
    assert resp_bad.status_code == 400


def test_full_review_sse_stream_debate_and_replay(client: TestClient):
    samples = client.get("/api/samples").json()["samples"]
    robotics = samples[0]
    assert robotics["id"] == "embodied-world-models"

    create_resp = client.post(
        "/api/reviews",
        json={
            "title": robotics["title"],
            "content": robotics["content"],
            "enable_audio": True,
        },
    )
    assert create_resp.status_code == 200
    created = create_resp.json()
    session_id = created["session_id"]
    assert created["version"] == 1
    assert created["status"] == "queued"

    # Stream live SSE events
    with client.stream("GET", f"/api/reviews/{session_id}/stream") as stream_resp:
        assert stream_resp.status_code == 200
        assert "text/event-stream" in stream_resp.headers["content-type"]
        assert stream_resp.headers.get("x-accel-buffering") == "no"
        raw_sse = "".join(stream_resp.iter_text())

    frames = _parse_sse_stream(raw_sse)
    event_types = [f["event"] for f in frames]

    for required in (
        "session_started",
        "ingestion_started",
        "extraction_completed",
        "agent_started",
        "agent_thinking",
        "agent_completed",
        "debate_triggered",
        "debate_turn",
        "debate_resolved",
        "chair_started",
        "chair_completed",
        "review_completed",
    ):
        assert required in event_types, f"Missing SSE event '{required}' in {event_types}"

    # Verify all 4 specialists completed
    completed_agents = {
        f["data"]["payload"]["agent_id"] for f in frames if f["event"] == "agent_completed"
    }
    assert completed_agents == {"agent_sci", "agent_evi", "agent_risk", "agent_inn"}

    # Verify 3 adversarial debate turns (challenge -> counter -> verify)
    debate_turns = [f["data"]["payload"] for f in frames if f["event"] == "debate_turn"]
    assert len(debate_turns) == 3
    assert [t["round"] for t in debate_turns] == [1, 2, 3]
    assert [t["stance"] for t in debate_turns] == ["challenge", "counter", "verify"]

    # Verify GET /api/reviews/{session_id}
    session_resp = client.get(f"/api/reviews/{session_id}")
    assert session_resp.status_code == 200
    session = session_resp.json()
    assert session["status"] == "completed"
    assert len(session["extracted"]["claims"]) == 3
    assert len(session["findings"]) == 4
    assert len(session["debates"]) == 3
    assert session["verdict"] is not None
    assert 45 <= session["verdict"]["readiness_score"] <= 68
    assert len(session["verdict"]["prioritized_revisions"]) >= 2

    # Verify SSE replay on completed session returns the same complete event sequence
    replay_resp = client.get(f"/api/reviews/{session_id}/stream")
    assert replay_resp.status_code == 200
    replay_frames = _parse_sse_stream(replay_resp.text)
    assert len(replay_frames) == len(frames)
    assert replay_frames[-1]["event"] == "review_completed"

    # Verify GET /api/reviews list includes session
    list_resp = client.get("/api/reviews")
    assert list_resp.status_code == 200
    ids = [s["session_id"] for s in list_resp.json()["sessions"]]
    assert session_id in ids


def test_delta_reevaluation_shows_measurable_improvement(client: TestClient):
    samples = client.get("/api/samples").json()["samples"]

    for sample in samples:
        # Version 1 (flawed initial draft)
        r1 = client.post(
            "/api/reviews",
            json={"title": sample["title"], "content": sample["content"]},
        ).json()
        with client.stream("GET", f"/api/reviews/{r1['session_id']}/stream") as s1:
            _ = "".join(s1.iter_text())
        v1 = client.get(f"/api/reviews/{r1['session_id']}").json()
        v1_score = v1["verdict"]["readiness_score"]

        # Version 2 (revised proposal referencing parent_session_id)
        r2 = client.post(
            "/api/reviews",
            json={
                "title": f"{sample['title']} (Revised)",
                "content": sample["revised_content"],
                "parent_session_id": r1["session_id"],
            },
        ).json()
        assert r2["version"] == 2

        with client.stream("GET", f"/api/reviews/{r2['session_id']}/stream") as s2:
            raw_v2 = "".join(s2.iter_text())
        v2_frames = _parse_sse_stream(raw_v2)
        v2_event_types = [f["event"] for f in v2_frames]
        assert "delta_computed" in v2_event_types

        v2 = client.get(f"/api/reviews/{r2['session_id']}").json()
        v2_score = v2["verdict"]["readiness_score"]
        delta = v2["delta"]
        assert delta is not None
        assert delta["previous_session_id"] == r1["session_id"]
        assert delta["previous_version"] == 1
        assert delta["current_version"] == 2
        assert delta["previous_score"] == v1_score
        assert delta["current_score"] == v2_score
        assert delta["score_delta"] == v2_score - v1_score
        assert delta["score_delta"] >= 20, f"Expected >=20 pt gain for {sample['id']}, got {v1_score} -> {v2_score}"
        assert v2_score >= 82, f"Expected revised score >=82 for {sample['id']}, got {v2_score}"
        assert len(delta["resolved_issues"]) >= 1


def test_applying_suggested_edits_improves_score(client: TestClient):
    """Verify that appending Chair's suggested_edit snippets into v1 improves score on re-evaluation."""
    samples = client.get("/api/samples").json()["samples"]
    for sample in (samples[0], samples[2]):
        r1 = client.post(
            "/api/reviews",
            json={"title": sample["title"], "content": sample["content"]},
        ).json()
        with client.stream("GET", f"/api/reviews/{r1['session_id']}/stream") as s1:
            _ = "".join(s1.iter_text())
        v1 = client.get(f"/api/reviews/{r1['session_id']}").json()
        assert len(v1["debates"]) == 3

        edits = "\n".join(rev["suggested_edit"] for rev in v1["verdict"]["prioritized_revisions"])
        improved_content = sample["content"] + "\n" + edits

        r2 = client.post(
            "/api/reviews",
            json={
                "title": sample["title"],
                "content": improved_content,
                "parent_session_id": r1["session_id"],
            },
        ).json()
        with client.stream("GET", f"/api/reviews/{r2['session_id']}/stream") as s2:
            _ = "".join(s2.iter_text())
        v2 = client.get(f"/api/reviews/{r2['session_id']}").json()
        assert v2["delta"]["score_delta"] >= 20, f"Suggested edits lift too small for {sample['id']}"


def test_audio_briefing_and_transcribe_endpoints(client: TestClient):
    robotics = client.get("/api/samples").json()["samples"][0]
    created = client.post(
        "/api/reviews",
        json={"title": robotics["title"], "content": robotics["content"], "enable_audio": True},
    ).json()
    session_id = created["session_id"]

    with client.stream("GET", f"/api/reviews/{session_id}/stream") as stream_resp:
        _ = "".join(stream_resp.iter_text())

    # Summary briefing
    summary_resp = client.post(
        "/api/audio/briefing",
        json={"session_id": session_id, "mode": "summary"},
    )
    assert summary_resp.status_code == 200
    summary = summary_resp.json()
    assert summary["session_id"] == session_id
    assert summary["mode"] == "summary"
    assert summary["fallback_speech"] is True
    assert summary["audio_source"] == "browser_speech"
    assert summary["fallback_reason"]
    assert len(summary["segments"]) >= 1
    assert summary["segments"][0]["speaker_id"] == "agent_chair"

    # Debate highlights briefing
    debate_resp = client.post(
        "/api/audio/briefing",
        json={"session_id": session_id, "mode": "debate"},
    )
    assert debate_resp.status_code == 200
    debate = debate_resp.json()
    assert debate["mode"] == "debate"
    assert len(debate["segments"]) >= 4

    # Voice transcribe endpoint
    transcribe_resp = client.post(
        "/api/audio/transcribe",
        files={"audio": ("note.webm", b"fake-audio-bytes-for-sim", "audio/webm")},
        data={"context": robotics["content"][:500]},
    )
    assert transcribe_resp.status_code == 200
    tr = transcribe_resp.json()
    assert tr["mode"] == "simulation"
    assert len(tr["transcript"]) > 20
    assert tr["suggested_revision"] is not None


def test_spa_static_fallback(monkeypatch: pytest.MonkeyPatch, tmp_path):
    static_dir = tmp_path / "static"
    static_dir.mkdir()
    (static_dir / "index.html").write_text("<html><body>ReviewX SPA</body></html>", encoding="utf-8")
    monkeypatch.setenv("STATIC_DIR", str(static_dir))

    from app.main import create_app

    spa_app = create_app()
    spa_client = TestClient(spa_app)

    root_resp = spa_client.get("/")
    assert root_resp.status_code == 200
    assert "ReviewX SPA" in root_resp.text

    nested_resp = spa_client.get("/sessions/rev_123")
    assert nested_resp.status_code == 200
    assert "ReviewX SPA" in nested_resp.text

    health_resp = spa_client.get("/api/health")
    assert health_resp.status_code == 200


def test_export_proposal_md_docx_pdf(client: TestClient):
    """Verify POST /api/proposals/export and GET /api/reviews/{session_id}/export for md, docx, and pdf."""
    aviation = client.get("/api/samples").json()["samples"][2]
    assert aviation["id"] == "aviation-trajectory-ai"

    created = client.post(
        "/api/reviews",
        json={"title": aviation["title"], "content": aviation["revised_content"]},
    ).json()
    session_id = created["session_id"]
    with client.stream("GET", f"/api/reviews/{session_id}/stream") as stream_resp:
        _ = "".join(stream_resp.iter_text())

    unicode_content = (
        aviation["revised_content"]
        + "\n\n## Symbol Normalization Check\n- Targets: 58/100 → 89/100, ±3.8%, π0 baseline — verified.\n"
    )

    # POST /api/proposals/export (.md, .docx, .pdf)
    for fmt, expected_mime in (
        ("md", "text/markdown"),
        ("docx", "application/vnd.openxmlformats-officedocument.wordprocessingml.document"),
        ("pdf", "application/pdf"),
    ):
        resp = client.post(
            "/api/proposals/export",
            json={
                "title": aviation["title"],
                "content": unicode_content,
                "format": fmt,
                "session_id": session_id,
                "include_review_appendix": True,
            },
        )
        assert resp.status_code == 200
        assert expected_mime in resp.headers["content-type"]
        assert "attachment; filename=" in resp.headers["content-disposition"]
        assert f".{fmt}" in resp.headers["content-disposition"]

        if fmt == "md":
            text = resp.content.decode("utf-8")
            assert "Review Chair Approval" in text
            assert "31.4%" in text
        elif fmt == "docx":
            assert resp.content[:2] == b"PK"
            parsed_doc = Document(io.BytesIO(resp.content))
            joined = "\n".join(p.text for p in parsed_doc.paragraphs)
            assert "Review Chair Approval Summary" in joined
        elif fmt == "pdf":
            assert resp.content[:5] == b"%PDF-"
            assert len(resp.content) > 500

    # GET /api/reviews/{session_id}/export (.md, .docx, .pdf)
    for fmt in ("md", "docx", "pdf"):
        resp_get = client.get(f"/api/reviews/{session_id}/export?format={fmt}&include_review_appendix=true")
        assert resp_get.status_code == 200
        assert f".{fmt}" in resp_get.headers["content-disposition"]
        if fmt == "pdf":
            assert resp_get.content[:5] == b"%PDF-"
        elif fmt == "docx":
            assert resp_get.content[:2] == b"PK"
        else:
            assert b"Review Chair Approval" in resp_get.content


def test_tts_pcm_to_wav_wrapping_and_fallback_chain(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
):
    """Verify PCM->WAV container wrapping via wave.open, format pass-through, model fallback, and error fallback."""
    import base64
    import types
    import wave

    from app.services.gemini_client import (
        DEFAULT_FALLBACK_TTS_MODEL,
        _clean_tts_text,
        _prepare_tts_audio,
        gemini_client,
    )

    # 1. Clean markdown stripping for TTS scripts
    assert _clean_tts_text("**Bold** # Heading `code` 58 → 89 ± 2") == "Bold Heading code 58 to 89 plus or minus 2"

    # 2. Raw PCM (24kHz default & 16kHz parsed from mime_type) -> valid RIFF WAV verified via wave.open
    pcm_payload = b"\x00\x01" * 1200  # 2400 bytes of 16-bit mono PCM
    res_24k = _prepare_tts_audio(pcm_payload, "audio/L16;codec=pcm;rate=24000")
    assert res_24k is not None
    wav_24k, mime_24k = res_24k
    assert mime_24k == "audio/wav"
    assert wav_24k[:4] == b"RIFF" and wav_24k[8:12] == b"WAVE"
    with wave.open(io.BytesIO(wav_24k), "rb") as wf:
        assert wf.getnchannels() == 1
        assert wf.getsampwidth() == 2
        assert wf.getframerate() == 24000
        assert wf.getnframes() == 1200

    # Base64 string PCM with 16kHz rate
    res_16k = _prepare_tts_audio(base64.b64encode(pcm_payload).decode("ascii"), "audio/L16; rate=16000")
    assert res_16k is not None
    wav_16k, _ = res_16k
    with wave.open(io.BytesIO(wav_16k), "rb") as wf:
        assert wf.getframerate() == 16000
        assert wf.getnframes() == 1200

    # 3. Container pass-through without double-wrapping (WAV, MP3, OGG)
    res_wav_pass = _prepare_tts_audio(wav_24k, "audio/wav")
    assert res_wav_pass == (wav_24k, "audio/wav")
    mp3_fake = b"ID3" + b"\x00" * 200
    assert _prepare_tts_audio(mp3_fake, "audio/mpeg") == (mp3_fake, "audio/mpeg")
    ogg_fake = b"OggS" + b"\x00" * 200
    assert _prepare_tts_audio(ogg_fake, "audio/ogg") == (ogg_fake, "audio/ogg")

    # 4. Tiny / empty audio payload rejected
    assert _prepare_tts_audio(b"\x00" * 32, "audio/L16;rate=24000") is None

    # Create a completed review session to test live TTS fallback chain via API
    sample = client.get("/api/samples").json()["samples"][0]
    created = client.post(
        "/api/reviews",
        json={"title": sample["title"], "content": sample["content"]},
    ).json()
    session_id = created["session_id"]
    with client.stream("GET", f"/api/reviews/{session_id}/stream") as stream_resp:
        _ = "".join(stream_resp.iter_text())

    # 5. Model fallback chain: custom GEMINI_TTS_MODEL fails (404), fallback gemini-2.5-flash-preview-tts succeeds
    attempted_models: list[str] = []

    class FakeModels:
        def generate_content(self, *, model, contents, config):
            attempted_models.append(model)
            if model != DEFAULT_FALLBACK_TTS_MODEL:
                raise RuntimeError("404 model not found for AUDIO modality")
            inline = types.SimpleNamespace(data=pcm_payload, mime_type="audio/L16;codec=pcm;rate=24000")
            part = types.SimpleNamespace(inline_data=inline)
            cand = types.SimpleNamespace(content=types.SimpleNamespace(parts=[part]))
            return types.SimpleNamespace(candidates=[cand])

    fake_client = types.SimpleNamespace(models=FakeModels())
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setenv("REVIEWX_MOCK_MODE", "false")
    monkeypatch.setenv("GEMINI_TTS_MODEL", "custom-bad-tts-model")
    monkeypatch.setattr(gemini_client, "_get_genai_client", lambda: fake_client)

    resp_live = client.post("/api/audio/briefing", json={"session_id": session_id, "mode": "summary"})
    assert resp_live.status_code == 200
    body_live = resp_live.json()
    assert attempted_models == ["custom-bad-tts-model", DEFAULT_FALLBACK_TTS_MODEL]
    assert body_live["audio_source"] == "gemini_tts"
    assert body_live["fallback_speech"] is False
    assert body_live["fallback_reason"] is None
    assert body_live["mime_type"] == "audio/wav"
    decoded_wav = base64.b64decode(body_live["audio_base64"])
    with wave.open(io.BytesIO(decoded_wav), "rb") as wf:
        assert wf.getframerate() == 24000
        assert wf.getnframes() == 1200

    # 6. Graceful fallback when ALL TTS models fail
    class AlwaysFailModels:
        def generate_content(self, *, model, contents, config):
            raise RuntimeError("quota exceeded")

    monkeypatch.setattr(gemini_client, "_get_genai_client", lambda: types.SimpleNamespace(models=AlwaysFailModels()))
    resp_fail = client.post("/api/audio/briefing", json={"session_id": session_id, "mode": "debate"})
    assert resp_fail.status_code == 200
    body_fail = resp_fail.json()
    assert body_fail["audio_base64"] is None
    assert body_fail["mime_type"] is None
    assert body_fail["fallback_speech"] is True
    assert body_fail["audio_source"] == "browser_speech"
    assert "quota exceeded" in (body_fail["fallback_reason"] or "")
    assert len(body_fail["segments"]) >= 4


def test_gemini_live_audio_synthesis_and_fallbacks(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
):
    """Verify native Gemini Live API (client.aio.live.connect) for GEMINI_TTS_MODEL=gemini-4-live + REST/browser fallbacks."""
    import base64
    import types
    import wave

    from app.services.gemini_client import DEFAULT_FALLBACK_TTS_MODEL, gemini_client

    # Create a completed review session
    sample = client.get("/api/samples").json()["samples"][2]
    created = client.post(
        "/api/reviews",
        json={"title": sample["title"], "content": sample["revised_content"]},
    ).json()
    session_id = created["session_id"]
    with client.stream("GET", f"/api/reviews/{session_id}/stream") as stream_resp:
        _ = "".join(stream_resp.iter_text())

    chunk1 = b"\x01\x02" * 600  # 1200 bytes (600 frames)
    chunk2 = b"\x03\x04" * 600  # 1200 bytes (600 frames) -> total 1200 frames at 24kHz
    live_calls: list[str] = []

    class FakeLiveSession:
        def __init__(self) -> None:
            self.sent = False

        async def send_client_content(self, *, turns, turn_complete=True):
            self.sent = True

        async def receive(self):
            # Frame 1: server_content.model_turn.parts[].inline_data.data AND duplicate response.data (must NOT double-count!)
            part1 = types.SimpleNamespace(
                inline_data=types.SimpleNamespace(data=chunk1, mime_type="audio/pcm;rate=24000")
            )
            yield types.SimpleNamespace(
                data=chunk1,
                server_content=types.SimpleNamespace(
                    model_turn=types.SimpleNamespace(parts=[part1]),
                    turn_complete=False,
                ),
            )
            # Frame 2: direct response.data shortcut + turn_complete=True
            yield types.SimpleNamespace(
                data=chunk2,
                server_content=types.SimpleNamespace(model_turn=None, turn_complete=True),
            )

    class FakeLiveCtx:
        def __init__(self, model: str, should_fail: bool = False) -> None:
            self.model = model
            self.should_fail = should_fail

        async def __aenter__(self):
            live_calls.append(self.model)
            if self.should_fail:
                raise RuntimeError("WebSocket 1008 live endpoint unavailable")
            return FakeLiveSession()

        async def __aexit__(self, exc_type, exc, tb):
            return False

    class FakeLiveConnector:
        def __init__(self, should_fail: bool = False) -> None:
            self.should_fail = should_fail

        def connect(self, *, model, config):
            return FakeLiveCtx(model, should_fail=self.should_fail)

    class FakeRestModels:
        def __init__(self, should_fail: bool = False) -> None:
            self.should_fail = should_fail
            self.called_models: list[str] = []

        def generate_content(self, *, model, contents, config):
            self.called_models.append(model)
            if self.should_fail:
                raise RuntimeError("REST TTS 503 unavailable")
            inline = types.SimpleNamespace(data=chunk1 + chunk2, mime_type="audio/L16;codec=pcm;rate=24000")
            part = types.SimpleNamespace(inline_data=inline)
            return types.SimpleNamespace(
                candidates=[types.SimpleNamespace(content=types.SimpleNamespace(parts=[part]))]
            )

    monkeypatch.setenv("GEMINI_API_KEY", "test-live-key")
    monkeypatch.setenv("REVIEWX_MOCK_MODE", "false")
    monkeypatch.setenv("GEMINI_TTS_MODEL", "gemini-4-live")

    # 1. Success via Gemini Live API (audio_source="gemini_live")
    rest_ok = FakeRestModels(should_fail=False)
    live_client_ok = types.SimpleNamespace(
        aio=types.SimpleNamespace(live=FakeLiveConnector(should_fail=False)),
        models=rest_ok,
    )
    monkeypatch.setattr(gemini_client, "_get_genai_client", lambda api_version=None: live_client_ok)

    resp_live = client.post("/api/audio/briefing", json={"session_id": session_id, "mode": "summary"})
    assert resp_live.status_code == 200
    body_live = resp_live.json()
    assert live_calls == ["gemini-4-live"]
    assert rest_ok.called_models == []
    assert body_live["audio_source"] == "gemini_live"
    assert body_live["fallback_speech"] is False
    assert body_live["fallback_reason"] is None
    assert body_live["mime_type"] == "audio/wav"
    decoded_live = base64.b64decode(body_live["audio_base64"])
    with wave.open(io.BytesIO(decoded_live), "rb") as wf:
        assert wf.getnchannels() == 1
        assert wf.getsampwidth() == 2
        assert wf.getframerate() == 24000
        assert wf.getnframes() == 1200  # exactly chunk1 + chunk2, zero double-counting

    # 2. Live API fails -> automatic fallback to REST gemini-2.5-flash-preview-tts (audio_source="gemini_tts")
    rest_fb = FakeRestModels(should_fail=False)
    live_fail_rest_ok = types.SimpleNamespace(
        aio=types.SimpleNamespace(live=FakeLiveConnector(should_fail=True)),
        models=rest_fb,
    )
    monkeypatch.setattr(gemini_client, "_get_genai_client", lambda api_version=None: live_fail_rest_ok)

    resp_fb = client.post("/api/audio/briefing", json={"session_id": session_id, "mode": "summary"})
    assert resp_fb.status_code == 200
    body_fb = resp_fb.json()
    assert rest_fb.called_models == [DEFAULT_FALLBACK_TTS_MODEL]
    assert body_fb["audio_source"] == "gemini_tts"
    assert body_fb["fallback_speech"] is False
    assert body_fb["mime_type"] == "audio/wav"

    # 3. Both Live API and REST TTS fail -> clean browser_speech fallback with fallback_reason
    rest_fail = FakeRestModels(should_fail=True)
    both_fail = types.SimpleNamespace(
        aio=types.SimpleNamespace(live=FakeLiveConnector(should_fail=True)),
        models=rest_fail,
    )
    monkeypatch.setattr(gemini_client, "_get_genai_client", lambda api_version=None: both_fail)

    resp_browser = client.post("/api/audio/briefing", json={"session_id": session_id, "mode": "debate"})
    assert resp_browser.status_code == 200
    body_browser = resp_browser.json()
    assert body_browser["audio_source"] == "browser_speech"
    assert body_browser["fallback_speech"] is True
    assert body_browser["audio_base64"] is None
    assert "gemini-4-live" in (body_browser["fallback_reason"] or "")
    assert DEFAULT_FALLBACK_TTS_MODEL in (body_browser["fallback_reason"] or "")



