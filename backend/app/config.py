"""Runtime configuration for ReviewX AI backend."""

from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    gemini_api_key: str
    gemini_model: str
    gemini_tts_model: str
    mock_mode_raw: str
    sim_delay_ms: int
    static_dir: str
    port: int
    store_path: str
    max_upload_bytes: int = 10 * 1024 * 1024

    @property
    def is_simulation_mode(self) -> bool:
        raw = self.mock_mode_raw.strip().lower()
        if raw in ("true", "1", "yes", "on", "simulation"):
            return True
        if not self.gemini_api_key:
            return True
        return False

    @property
    def mode(self) -> str:
        return "simulation" if self.is_simulation_mode else "live"

    @property
    def sim_delay_seconds(self) -> float:
        return max(0, self.sim_delay_ms) / 1000.0


def get_settings() -> Settings:
    """Read current settings from environment variables."""
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    model = os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip() or "gemini-2.5-flash"
    tts_model = (
        os.getenv("GEMINI_TTS_MODEL", "gemini-2.5-flash-preview-tts").strip()
        or "gemini-2.5-flash-preview-tts"
    )
    mock_mode_raw = os.getenv("REVIEWX_MOCK_MODE", "auto")

    try:
        sim_delay_ms = int(os.getenv("REVIEWX_SIM_DELAY_MS", "350"))
    except ValueError:
        sim_delay_ms = 350

    try:
        port = int(os.getenv("PORT", "8000"))
    except ValueError:
        port = 8000

    static_dir = os.getenv("STATIC_DIR", "").strip()
    store_path = os.getenv("REVIEWX_STORE_PATH", "/tmp/reviewx_sessions.json").strip()

    return Settings(
        gemini_api_key=api_key,
        gemini_model=model,
        gemini_tts_model=tts_model,
        mock_mode_raw=mock_mode_raw,
        sim_delay_ms=max(0, sim_delay_ms),
        static_dir=static_dir,
        port=port,
        store_path=store_path,
    )
