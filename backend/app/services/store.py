"""Thread-safe session store with optional JSON file persistence."""

from __future__ import annotations

import json
import logging
import os
import threading
from datetime import datetime, timezone
from typing import Optional
import uuid

from app.config import get_settings
from app.models.schemas import ReviewSession

logger = logging.getLogger(__name__)


class SessionStore:
    """In-memory thread-safe ReviewSession store with best-effort JSON persistence."""

    def __init__(self, persist_path: Optional[str] = None) -> None:
        self._lock = threading.RLock()
        self._sessions: dict[str, ReviewSession] = {}
        self._persist_path = persist_path
        self._load_from_disk()

    def _get_persist_path(self) -> str:
        if self._persist_path is not None:
            return self._persist_path
        return get_settings().store_path

    def _load_from_disk(self) -> None:
        path = self._get_persist_path()
        if not path or not os.path.exists(path):
            return
        try:
            with open(path, "r", encoding="utf-8") as fh:
                raw = json.load(fh)
            if isinstance(raw, list):
                for item in raw:
                    try:
                        session = ReviewSession.model_validate(item)
                        self._sessions[session.session_id] = session
                    except Exception:
                        continue
        except Exception as exc:
            logger.debug("Skipping persisted session load from %s: %s", path, exc)

    def _save_to_disk(self) -> None:
        path = self._get_persist_path()
        if not path:
            return
        try:
            parent_dir = os.path.dirname(path)
            if parent_dir:
                os.makedirs(parent_dir, exist_ok=True)
            tmp_path = f"{path}.tmp"
            payload = [s.model_dump(mode="json") for s in self._sessions.values()]
            with open(tmp_path, "w", encoding="utf-8") as fh:
                json.dump(payload, fh)
            os.replace(tmp_path, path)
        except Exception as exc:
            logger.debug("Skipping persisted session save to %s: %s", path, exc)

    def create_session(
        self,
        title: str,
        content: str,
        parent_session_id: Optional[str] = None,
        enable_audio: bool = False,
    ) -> ReviewSession:
        with self._lock:
            version = 1
            resolved_parent: Optional[str] = None
            if parent_session_id:
                parent = self._sessions.get(parent_session_id)
                if parent is not None:
                    version = parent.version + 1
                    resolved_parent = parent.session_id
                else:
                    resolved_parent = parent_session_id

            session_id = f"rev_{uuid.uuid4().hex[:12]}"
            session = ReviewSession(
                session_id=session_id,
                version=version,
                parent_session_id=resolved_parent,
                title=title.strip(),
                content=content.strip(),
                status="queued",
                created_at=datetime.now(timezone.utc).isoformat(),
                enable_audio=enable_audio,
            )
            self._sessions[session_id] = session
            self._save_to_disk()
            return session

    def get(self, session_id: str) -> Optional[ReviewSession]:
        with self._lock:
            return self._sessions.get(session_id)

    def save(self, session: ReviewSession) -> None:
        with self._lock:
            self._sessions[session.session_id] = session
            self._save_to_disk()

    def list_sessions(self) -> list[ReviewSession]:
        with self._lock:
            return sorted(
                self._sessions.values(),
                key=lambda s: s.created_at,
                reverse=True,
            )

    def clear(self) -> None:
        with self._lock:
            self._sessions.clear()
            self._save_to_disk()


session_store = SessionStore()
