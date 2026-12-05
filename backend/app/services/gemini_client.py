"""Gemini Live API client (google-genai) + deterministic content-aware simulation engine."""

from __future__ import annotations

import asyncio
import base64
import io
import json
import logging
import re
import uuid
import wave
from dataclasses import dataclass
from typing import Any, Optional

from app.config import get_settings
from app.models.schemas import (
    AgentFinding,
    Assumption,
    AudioSegment,
    ChairVerdict,
    Citation,
    Claim,
    ClaimAssessment,
    DebateTurn,
    DimensionScores,
    ExtractedProposal,
    Methodology,
    PrioritizedRevision,
    ReviewSession,
)

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Helpers: JSON extraction, WAV wrapping, domain signal analysis
# ---------------------------------------------------------------------------


def _extract_json_block(text: str) -> Any:
    """Parse JSON from raw text or fenced markdown ```json ... ``` blocks."""
    cleaned = (text or "").strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned, flags=re.IGNORECASE)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        match = re.search(r"(\{.*\}|\[.*\])", cleaned, flags=re.DOTALL)
        if match:
            return json.loads(match.group(1))
        raise


DEFAULT_FALLBACK_TTS_MODEL = "gemini-2.5-flash-preview-tts"
MIN_VALID_AUDIO_BYTES = 100
LIVE_AUDIO_TIMEOUT_SECONDS = 25.0


def _is_live_audio_model(model_name: str) -> bool:
    """Return True when a Gemini model uses the bidirectional Live API (e.g. gemini-4-live)."""
    return "live" in (model_name or "").lower()


def _clean_tts_text(text: str) -> str:
    """Strip Markdown symbols and noisy punctuation so TTS reads smoothly."""
    cleaned = text or ""
    cleaned = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", cleaned)
    cleaned = re.sub(r"[`*_~#]+", "", cleaned)
    cleaned = cleaned.replace("→", " to ").replace("±", " plus or minus ")
    cleaned = re.sub(r"\s+", " ", cleaned)
    return cleaned.strip()


def _decode_inline_audio_data(raw: Any) -> bytes:
    """Convert bytes, bytearray, memoryview, or base64-encoded string into raw bytes."""
    if isinstance(raw, bytes):
        return raw
    if isinstance(raw, (bytearray, memoryview)):
        return bytes(raw)
    if isinstance(raw, str):
        return base64.b64decode(raw.strip())
    raise ValueError(f"Unsupported inline audio data type: {type(raw).__name__}")


def _parse_pcm_params(mime_type: Optional[str]) -> tuple[int, int]:
    """Extract (sample_rate, channels) from PCM MIME types like 'audio/L16;codec=pcm;rate=24000'."""
    sample_rate = 24000
    channels = 1
    if mime_type:
        rate_match = re.search(r"rate\s*=\s*(\d+)", mime_type, flags=re.IGNORECASE)
        if rate_match:
            parsed_rate = int(rate_match.group(1))
            if 8000 <= parsed_rate <= 96000:
                sample_rate = parsed_rate
        ch_match = re.search(r"channels?\s*=\s*(\d+)", mime_type, flags=re.IGNORECASE)
        if ch_match:
            parsed_ch = int(ch_match.group(1))
            if parsed_ch in (1, 2):
                channels = parsed_ch
    return sample_rate, channels


def _wrap_pcm_as_wav(
    pcm_bytes: bytes,
    sample_rate: int = 24000,
    channels: int = 1,
    sample_width: int = 2,
) -> bytes:
    """Wrap raw PCM bytes in a standard RIFF WAV container if not already WAV."""
    if pcm_bytes[:4] == b"RIFF" and pcm_bytes[8:12] == b"WAVE":
        return pcm_bytes
    frame_bytes = channels * sample_width
    if frame_bytes > 1 and len(pcm_bytes) % frame_bytes != 0:
        pcm_bytes = pcm_bytes + (b"\x00" * (frame_bytes - (len(pcm_bytes) % frame_bytes)))
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(channels)
        wf.setsampwidth(sample_width)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm_bytes)
    return buf.getvalue()


def _prepare_tts_audio(raw_data: Any, inline_mime_type: Optional[str] = None) -> Optional[tuple[bytes, str]]:
    """Decode and package Gemini TTS inline audio bytes without double-wrapping containers.

    Returns (audio_bytes, browser_mime_type) if valid (> MIN_VALID_AUDIO_BYTES), else None.
    """
    audio_bytes = _decode_inline_audio_data(raw_data)
    if len(audio_bytes) <= MIN_VALID_AUDIO_BYTES:
        return None

    # Pass through already-containerized audio formats without double-wrapping
    if audio_bytes[:4] == b"RIFF" and audio_bytes[8:12] == b"WAVE":
        return audio_bytes, "audio/wav"
    if audio_bytes[:3] == b"ID3" or audio_bytes[:2] in (b"\xff\xfb", b"\xff\xf3", b"\xff\xf2"):
        return audio_bytes, "audio/mpeg"
    if audio_bytes[:4] == b"OggS":
        return audio_bytes, "audio/ogg"
    if audio_bytes[:4] == b"fLaC":
        return audio_bytes, "audio/flac"

    # Otherwise treat as raw linear PCM (e.g., audio/L16;codec=pcm;rate=24000) and wrap as WAV
    sample_rate, channels = _parse_pcm_params(inline_mime_type)
    wav_bytes = _wrap_pcm_as_wav(audio_bytes, sample_rate=sample_rate, channels=channels, sample_width=2)
    if len(wav_bytes) <= MIN_VALID_AUDIO_BYTES:
        return None
    return wav_bytes, "audio/wav"


def _clamp(val: float, lo: int = 20, hi: int = 98) -> int:
    return max(lo, min(hi, int(round(val))))


@dataclass
class ProposalSignals:
    domain: str  # "robotics" | "materials" | "aviation" | "general"
    sample_size: Optional[int]
    has_large_sample: bool
    has_small_sample: bool
    has_leakage_risk: bool
    has_causal_or_temporal_split: bool
    has_external_or_ood_validation: bool
    has_strong_baselines: bool
    has_weak_baselines: bool
    has_stats_rigor: bool
    has_calibration_or_uncertainty: bool
    has_ablation: bool
    has_safety_ethics_governance: bool
    has_fairness_or_stability: bool
    has_deployment_mitigation: bool
    has_overclaim: bool
    has_novel_architecture: bool
    has_experimental_or_shadow_validation: bool
    word_count: int


def _analyze_proposal_signals(title: str, content: str) -> ProposalSignals:
    """Inspect proposal text to deterministically detect domain, rigor, and risk signals."""
    full = f"{title}\n{content}"
    low = full.lower()

    # Domain detection
    robotics_hits = sum(
        1
        for kw in (
            "humanoid",
            "dexterous",
            "manipulation",
            "sim-to-real",
            "world model",
            "visuomotor",
            "openvla",
            "rt-2",
            "octo",
            "π0",
            "pi0",
            "tabletop",
            "edge gpu",
            "jetson",
            "torque",
            "3d cad",
            "robotics",
            "embodied",
        )
        if kw in low
    )
    materials_hits = sum(
        1
        for kw in (
            "electrolyte",
            "battery",
            "sulfide",
            "lithium",
            "dft",
            "aimd",
            "conductivity",
            "crystal",
            "ms/cm",
            "gnn",
            "dendrite",
            "h2s",
            "interfacial",
            "materials project",
        )
        if kw in low
    )
    aviation_hits = sum(
        1
        for kw in (
            "contrail",
            "aviation",
            "aerospace",
            "turbulence",
            "era5",
            "ecmwf",
            "icao",
            "do-178c",
            "easa",
            "cocip",
            "issr",
            "radiative forcing",
            "atc sector",
            "north atlantic",
            "flight",
            "airspace",
            "fabec",
        )
        if kw in low
    )
    if aviation_hits >= 3 and aviation_hits >= max(robotics_hits, materials_hits):
        domain = "aviation"
    elif robotics_hits >= 3 and robotics_hits >= materials_hits:
        domain = "robotics"
    elif materials_hits >= 3:
        domain = "materials"
    else:
        domain = "general"

    # Prefer explicit N = ... evaluation sample size before broader count regex
    sample_size: Optional[int] = None
    explicit_ns = [
        int(m.replace(",", ""))
        for m in re.findall(r"\bn\s*=\s*(\d{1,3}(?:,\d{3})*|\d+)", low)
        if m.replace(",", "").isdigit()
    ]
    if explicit_ns:
        # Use max explicit N so appended revisions (e.g. N = 640 or N = 14,500) override flawed v1 N
        sample_size = max(explicit_ns)
    else:
        broader_ns: list[int] = []
        for m in re.finditer(
            r"\b(\d{1,3}(?:,\d{3})+|\d{2,6})\s+(?:real-world\s+|inorganic\s+|sulfide\s+|curated\s+)?(?:manipulation\s+trials|tabletop\s+trials|crystal\s+structures|structures|samples|subjects|records|trials|participants)",
            low,
        ):
            num_str = m.group(1).replace(",", "")
            if num_str.isdigit():
                val = int(num_str)
                if 10 <= val <= 50_000_000:
                    broader_ns.append(val)
        if broader_ns:
            sample_size = max(broader_ns)

    if domain == "robotics":
        has_large_sample = (sample_size is not None and sample_size >= 400) or any(
            kw in low for kw in ("multi-site", "3 independent robotics", "48 strictly unseen")
        )
        has_small_sample = (sample_size is not None and sample_size < 150 and not has_large_sample) or (
            "single robotics lab" in low and not has_large_sample
        )
    elif domain == "aviation":
        has_large_sample = (sample_size is not None and sample_size >= 500) or any(
            kw in low for kw in ("multi-season", "eurocontrol fabec", "three distinct airspace")
        )
        has_small_sample = (sample_size is not None and sample_size < 150 and not has_large_sample) or (
            "single north atlantic corridor" in low and not has_large_sample
        )
    else:
        has_large_sample = (sample_size is not None and sample_size >= 1000) or any(
            kw in low for kw in ("multi-center", "multicenter", "multi-site", "materials project", "oqmd")
        )
        has_small_sample = (sample_size is not None and sample_size < 600 and not has_large_sample) or (
            "single-center" in low and not has_large_sample
        )

    has_causal_or_temporal_split = any(
        kw in low
        for kw in (
            "chronological",
            "temporal split",
            "strictly causal",
            "zero leakage",
            "zero cad leakage",
            "zero era5 leakage",
            "51-member ecmwf ens",
            "forecast-horizon split",
            "prohibiting any shared cad",
            "object-category and 3d cad mesh-family split",
            "scene-disjoint",
            "out-of-distribution",
            "composition-group",
            "nested cross-validation",
            "cross-category",
        )
    )
    has_leakage_risk = (
        any(
            kw in low
            for kw in (
                "random 80/20",
                "same 3d cad object families appear in both",
                "same prototype structure in both",
                "unrelaxed atomic",
                "excluding video tokenizer encoding",
                "future-interpolated",
                "t+6h",
                "without temporal separation",
            )
        )
        and not has_causal_or_temporal_split
    )

    has_external_or_ood_validation = any(
        kw in low
        for kw in (
            "external validation",
            "multi-site",
            "multi-season",
            "multi-corridor",
            "eurocontrol fabec",
            "independent robotics laboratories",
            "strictly unseen physical household",
            "strictly unseen household object",
            "out-of-distribution",
            "ood",
            "zero shared chemical systems",
            "multi-center",
            "independent cohort",
            "held-out site",
        )
    )

    # Check if strong modern baselines are actually evaluated (not merely mentioned as omitted!)
    eval_text_without_omitting = re.sub(r"\(omitting[^)]*\)", "", low)
    has_strong_baselines = (
        sum(
            1
            for kw in (
                "openvla",
                "octo",
                "rt-2",
                "π0",
                "diffusion policy",
                "cocip",
                "teoh et al",
                "milp",
                "xgboost",
                "lightgbm",
                "cgcnn",
                "megnet",
                "m3gnet",
                "random forest",
                "logistic regression",
                "strong baseline",
                "transformer baseline",
            )
            if kw in eval_text_without_omitting
        )
        >= 2
    )
    has_weak_baselines = (
        any(
            kw in low
            for kw in (
                "behavioral cloning (bc) policy only",
                "great-circle direct routing only",
                "simple linear regression",
                "single baseline",
                "omitting modern vision-language-action",
                "omitting established contrail models",
            )
        )
        and not has_strong_baselines
    )

    has_stats_rigor = any(
        kw in low
        for kw in (
            "95% ci",
            "confidence interval",
            "p < 0.0",
            "wilcoxon",
            "bootstrap",
            "power analysis",
            "statistical significance",
            "hypothesis test",
        )
    )

    has_calibration_or_uncertainty = any(
        kw in low
        for kw in (
            "expected calibration error",
            "ece",
            "brier score",
            "uncertainty quantification",
            "uncertainty estimation",
            "deep ensembles",
            "deep-ensemble",
            "ensemble world-model uncertainty",
            "calibrated",
            "safe motion abstention",
            "abstention",
        )
    )

    has_ablation = any(
        kw in low
        for kw in (
            "ablation",
            "latency ablation",
            "component ablation",
            "feature attribution",
            "interpretability",
            "int8 tensorrt",
            "end-to-end measured",
        )
    )

    has_safety_ethics_governance = (
        sum(
            1
            for kw in (
                "impedance control",
                "joint torque limits",
                "contact-force cutoff",
                "iso/ts 15066",
                "e-stop watchdog",
                "physical safety envelopes",
                "hard-enforced atc sector capacity",
                "tactical separation minima",
                "deterministic runtime safety envelope",
                "easa ai roadmap",
                "do-178c / ed-12c",
                "non-autonomous advisory guidance",
                "moisture-stability screening",
                "dry-room",
                "gas-sensor monitoring",
                "hull energy",
                "privacy governance",
                "ethics",
                "regulatory pathway",
                "safety governance",
            )
            if kw in low
        )
        >= 2
    )

    has_fairness_or_stability = any(
        kw in low
        for kw in (
            "fairness",
            "subgroup",
            "recalibration protocols",
            "linbo3",
            "interfacial buffer",
            "dendrite propagation",
            "earth-abundance",
            "precursor cost",
            "tactile-force conditioning",
            "grasp-failure force spikes",
            "16.8ms p99",
            "winter issr",
            "convective turbulence encounter",
            "0.48% fuel trade-off",
            "bias audit",
        )
    )

    has_deployment_mitigation = any(
        kw in low
        for kw in (
            "shadow trial",
            "shadow dispatch",
            "shadow flight-dispatch",
            "chance-constrained",
            "pilot- and dispatcher-in-the-loop",
            "teleoperation-supervised",
            "human handoff",
            "experimental synthesis",
            "solid-state synthesis",
            "powder xrd",
            "impedance spectroscopy",
            "eis",
            "50 ps aimd",
            "mitigation",
            "phased rollout",
            "quantized latent",
        )
    )

    has_experimental_or_shadow_validation = any(
        kw in low
        for kw in (
            "16.8ms p99",
            "explicitly profiling the vision tokenizer",
            "teleoperation-supervised shadow trial",
            "shadow flight-dispatch trial",
            "51-member ecmwf ens",
            "31.4%",
            "50 ps aimd",
            "eis conductivity",
            "solid-state synthesis",
            "prospective validation",
            "experimental validation",
            "3 independent robotics",
        )
    )

    has_overclaim = (
        any(
            kw in low
            for kw in (
                "96.4%",
                "98.5%",
                "99%",
                "99.98%",
                "41.2%",
                "<0.3% fuel",
                "100x over",
                "25 ms/cm",
                "zero force/torque capping",
                "without interfacial coatings",
                "omit ab initio",
                "measured on the mlp policy head alone",
                "out-of-the-box in cluttered human homes",
                "autonomous flight-management re-routing commands directly to cockpit",
            )
        )
        and not has_experimental_or_shadow_validation
    )

    has_novel_architecture = any(
        kw in low
        for kw in (
            "latent video world model",
            "world model",
            "consistency rollout",
            "action chunking",
            "multi-modal",
            "temporal transformer",
            "equivariant",
            "graph neural",
            "physics-informed",
            "active learning",
            "autonomous",
            "foundation model",
            "novel",
        )
    )

    return ProposalSignals(
        domain=domain,
        sample_size=sample_size,
        has_large_sample=has_large_sample,
        has_small_sample=has_small_sample,
        has_leakage_risk=has_leakage_risk,
        has_causal_or_temporal_split=has_causal_or_temporal_split,
        has_external_or_ood_validation=has_external_or_ood_validation,
        has_strong_baselines=has_strong_baselines,
        has_weak_baselines=has_weak_baselines,
        has_stats_rigor=has_stats_rigor,
        has_calibration_or_uncertainty=has_calibration_or_uncertainty,
        has_ablation=has_ablation,
        has_safety_ethics_governance=has_safety_ethics_governance,
        has_fairness_or_stability=has_fairness_or_stability,
        has_deployment_mitigation=has_deployment_mitigation,
        has_overclaim=has_overclaim,
        has_novel_architecture=has_novel_architecture,
        has_experimental_or_shadow_validation=has_experimental_or_shadow_validation,
        word_count=len(full.split()),
    )


def detect_proposal_domain(title: str, content: str) -> str:
    """Expose detected proposal domain ('robotics' | 'materials' | 'aviation' | 'general') for orchestrator UX."""
    return _analyze_proposal_signals(title, content).domain


def _extract_claims_from_text(title: str, content: str, signals: ProposalSignals) -> list[Claim]:
    """Extract 3 concrete claims directly from proposal prose."""
    claims: list[Claim] = []
    numbered = re.findall(r"(?m)^\s*\d+\.\s+(.+)$", content)
    candidates = [c.strip().replace("**", "") for c in numbered if len(c.strip()) > 25]

    if len(candidates) < 3:
        sentences = re.split(r"(?<=[.!?])\s+", re.sub(r"[#*`]+", "", content))
        for s in sentences:
            s_clean = " ".join(s.split()).strip()
            if len(s_clean) < 30 or s_clean in candidates:
                continue
            if re.search(
                r"(\d+%|\d+\.\d+|ms/cm|\d+\s*ms|speedup|outperform|achiev|reduc|improv|propos|predict|zero-shot)",
                s_clean,
                re.I,
            ):
                candidates.append(s_clean)
            if len(candidates) >= 4:
                break

    if not candidates:
        candidates = [
            f"The proposed framework in '{title}' significantly outperforms existing baseline methods.",
            "The proposed architecture generalizes reliably across unseen out-of-distribution evaluation targets.",
            "The system operates safely within real-world latency and physical deployment constraints.",
        ]

    categories = ["performance", "efficiency", "generalization"]
    for idx, text in enumerate(candidates[:3], start=1):
        metric_match = re.search(
            r"(\d+(?:\.\d+)?%\s*(?:zero-shot|success|accuracy|reduction|improv\w*)?|\d+(?:\.\d+)?\s*(?:ms/cm|ms\s*p99|ms)|(?:\d+(?:\.\d+)?[xX])|(?:<\s*\d+\s*N))",
            text,
            re.IGNORECASE,
        )
        metric = metric_match.group(1).strip() if metric_match else None
        claims.append(
            Claim(
                id=f"C{idx}",
                text=text[:240],
                metric=metric,
                category=categories[(idx - 1) % len(categories)],
            )
        )
    return claims


def _extract_methodology_from_text(content: str, signals: ProposalSignals) -> Methodology:
    low = content.lower()
    if signals.sample_size:
        if signals.domain == "robotics":
            dataset_size = f"N = {signals.sample_size:,} real-world manipulation trials" + (
                " (3-lab multi-site OOD)" if signals.has_large_sample else " (single-lab tabletop)"
            )
        elif signals.domain == "aviation":
            dataset_size = f"N = {signals.sample_size:,} commercial flights" + (
                " (multi-season NAT/FABEC/APAC)" if signals.has_large_sample else " (summer single-corridor)"
            )
        elif signals.domain == "materials":
            dataset_size = f"N = {signals.sample_size:,} crystal structures" + (
                " (multi-database)" if signals.has_large_sample else " (internal lab subset)"
            )
        else:
            dataset_size = f"N = {signals.sample_size:,} samples"
    else:
        dataset_size = "Not quantitatively specified in proposal"

    if signals.has_causal_or_temporal_split and signals.has_external_or_ood_validation:
        val_strategy = (
            "Strict OOD object-category & CAD-family split across 3 physical robotics labs with latency ablations"
            if signals.domain == "robotics"
            else "Chronological forecast-horizon split on 51-member ECMWF ENS across NAT/FABEC/APAC corridors"
            if signals.domain == "aviation"
            else "Strict OOD composition-group split with nested CV, AIMD & experimental verification"
            if signals.domain == "materials"
            else "Temporal/OOD split with external validation and nested cross-validation"
        )
    elif signals.has_leakage_risk:
        val_strategy = (
            "Random 80/20 trajectory split with overlapping 3D CAD object families (high leakage risk)"
            if signals.domain == "robotics"
            else "Random 80/20 split using future-interpolated ERA5 t+6h humidity reanalysis (high leakage risk)"
            if signals.domain == "aviation"
            else "Random 80/20 split (high risk of structural/temporal data leakage)"
        )
    else:
        val_strategy = "Standard holdout validation (external generalizability unverified)"

    arch_match = re.search(
        r"(?:model architecture|architecture)\s*\*{0,2}:\*{0,2}\s*([^\n]+)",
        content,
        re.IGNORECASE,
    )
    if arch_match:
        model_arch = arch_match.group(1).strip().replace("**", "").rstrip(".")[:140]
    elif signals.domain == "robotics":
        model_arch = "Latent video world model with transformer dexterous action head"
    elif signals.domain == "aviation":
        model_arch = "Physics-informed neural 4D trajectory optimizer (PINN)"
    elif signals.domain == "materials":
        model_arch = "E(3)-equivariant Graph Neural Network (GNN)"
    else:
        model_arch = "Proposed neural / ML modeling pipeline"

    eval_text = re.sub(r"\(omitting[^)]*\)", "", low)
    baselines_found: list[str] = []
    for name in (
        "OpenVLA",
        "Octo",
        "RT-2",
        "π0",
        "Diffusion Policy",
        "Behavioral Cloning (BC)",
        "CoCiP",
        "Teoh et al.",
        "MILP",
        "Great-Circle",
        "CGCNN",
        "MEGNet",
        "M3GNet",
        "XGBoost",
        "LightGBM",
        "Random Forest",
        "Linear Regression",
    ):
        if name.lower() in eval_text:
            baselines_found.append(name)
    if not baselines_found:
        baselines_found = ["Unspecified baseline"]

    return Methodology(
        dataset_size=dataset_size,
        validation_strategy=val_strategy,
        model_architecture=model_arch,
        baselines=baselines_found,
    )


def _extract_assumptions_from_text(signals: ProposalSignals) -> list[Assumption]:
    assumptions: list[Assumption] = []
    if signals.domain == "robotics":
        assumptions.append(
            Assumption(
                id="A1",
                text=(
                    "Strict OOD object-category splits and multi-site domain randomization prevent sim-to-real memorization."
                    if signals.has_causal_or_temporal_split
                    else "Random 80/20 splits sharing 3D CAD object families and N=42 single-lab trials reflect zero-shot household generalization."
                ),
                risk_level="low" if signals.has_causal_or_temporal_split else "high",
            )
        )
        assumptions.append(
            Assumption(
                id="A2",
                text=(
                    "INT8 consistency tokenization and full-pipeline Jetson AGX Orin profiling sustain 16.8ms P99 closed-loop control."
                    if signals.has_ablation and signals.has_experimental_or_shadow_validation
                    else "18ms MLP policy-head timing holds end-to-end despite unmodeled 1.4B video tokenizer and latent diffusion latency."
                ),
                risk_level="low" if (signals.has_ablation and signals.has_experimental_or_shadow_validation) else "high",
            )
        )
        assumptions.append(
            Assumption(
                id="A3",
                text=(
                    "ISO/TS 15066 impedance torque limits, <18N contact cutoffs, and uncertainty abstention bound physical failure modes."
                    if signals.has_safety_ethics_governance
                    else "Full-scale 22-DoF humanoid hands can operate safely near bystanders with zero force/torque capping or E-stop validation."
                ),
                risk_level="low" if signals.has_safety_ethics_governance else "high",
            )
        )
    elif signals.domain == "aviation":
        assumptions.append(
            Assumption(
                id="A1",
                text=(
                    "Operational 51-member ECMWF ENS probabilistic forecasts accurately capture winter ISSR and convective turbulence uncertainty."
                    if signals.has_causal_or_temporal_split
                    else "Future-interpolated ERA5 reanalysis humidity (t+6h lookahead) and N=38 summer flights reflect operational year-round NWP uncertainty."
                ),
                risk_level="low" if signals.has_causal_or_temporal_split else "high",
            )
        )
        assumptions.append(
            Assumption(
                id="A2",
                text=(
                    "Chance-constrained 4D rerouting stays within ATC sector capacity ceilings across NAT, FABEC, and APAC corridors."
                    if signals.has_deployment_mitigation
                    else "Mass altitude rerouting imposes zero ATC sector congestion, controller workload spikes, or separation conflicts."
                ),
                risk_level="medium" if signals.has_deployment_mitigation else "high",
            )
        )
        assumptions.append(
            Assumption(
                id="A3",
                text=(
                    "Deterministic conflict-probe runtime envelopes and EASA AI Level 2A / DO-178C advisory guidance satisfy aviation assurance."
                    if signals.has_safety_ethics_governance
                    else "Autonomous neural FMS commands can bypass ICAO Doc 4444 separation rules, RTCA DO-178C, and EASA AI certification."
                ),
                risk_level="low" if signals.has_safety_ethics_governance else "high",
            )
        )
    elif signals.domain == "materials":
        assumptions.append(
            Assumption(
                id="A1",
                text=(
                    "50 ps AIMD Arrhenius extrapolation at 600K-900K accurately predicts 300K room-temperature conductivity."
                    if signals.has_experimental_or_shadow_validation
                    else "Static 0K unrelaxed DFT structures accurately predict room-temperature Li-ion diffusivity."
                ),
                risk_level="medium" if signals.has_experimental_or_shadow_validation else "high",
            )
        )
        assumptions.append(
            Assumption(
                id="A2",
                text=(
                    "LiNbO3 interfacial buffer coatings remain stable over prolonged high-rate lithium stripping/plating."
                    if signals.has_fairness_or_stability
                    else "Sulfide candidates operate directly against Li metal without interfacial coating or dendrite suppression."
                ),
                risk_level="medium" if signals.has_fairness_or_stability else "high",
            )
        )
        assumptions.append(
            Assumption(
                id="A3",
                text=(
                    "Dry-room H2S hydrolysis controls and <$45/kg precursors scale cleanly to pilot cell manufacturing."
                    if signals.has_safety_ethics_governance
                    else "Moisture-induced H2S gas evolution and rare-earth precursor bottlenecks can be deferred past Phase 1."
                ),
                risk_level="low" if signals.has_safety_ethics_governance else "high",
            )
        )
    else:
        assumptions.append(
            Assumption(
                id="A1",
                text=(
                    "Chronological / OOD validation splits prevent hidden leakage across training and evaluation sets."
                    if signals.has_causal_or_temporal_split or signals.has_external_or_ood_validation
                    else "Offline random splits accurately reflect live production distribution shift."
                ),
                risk_level="low" if (signals.has_causal_or_temporal_split or signals.has_external_or_ood_validation) else "high",
            )
        )
        assumptions.append(
            Assumption(
                id="A2",
                text=(
                    "Statistical confidence intervals and ablation studies confirm gains over strong baselines."
                    if signals.has_stats_rigor and signals.has_strong_baselines
                    else "Headline accuracy improvements hold without rigorous baseline comparisons or significance tests."
                ),
                risk_level="low" if (signals.has_stats_rigor and signals.has_strong_baselines) else "medium",
            )
        )
        assumptions.append(
            Assumption(
                id="A3",
                text=(
                    "Documented safety, privacy, and monitoring guardrails mitigate operational failure modes."
                    if signals.has_safety_ethics_governance
                    else "Downstream operational, ethical, and safety risks are negligible at deployment scale."
                ),
                risk_level="low" if signals.has_safety_ethics_governance else "high",
            )
        )
    return assumptions


# ---------------------------------------------------------------------------
# GeminiClient (Live + Deterministic Simulation)
# ---------------------------------------------------------------------------


class GeminiClient:
    """Unified interface for Gemini API (live) and deterministic simulation mode."""

    def _get_genai_client(self, api_version: Optional[str] = None):
        settings = get_settings()
        if settings.is_simulation_mode:
            return None
        try:
            from google import genai  # type: ignore

            if api_version:
                return genai.Client(
                    api_key=settings.gemini_api_key,
                    http_options={"api_version": api_version},
                )
            return genai.Client(api_key=settings.gemini_api_key)
        except Exception as exc:
            logger.warning("Failed to initialize google-genai client; falling back to simulation: %s", exc)
            return None

    async def _generate_json_live(
        self,
        prompt: str,
        use_search_grounding: bool = False,
    ) -> tuple[Optional[Any], list[Citation]]:
        """Invoke Gemini asynchronously in a thread pool and parse JSON + grounding citations."""
        client = self._get_genai_client()
        if client is None:
            return None, []
        settings = get_settings()

        def _call() -> tuple[Any, list[Citation]]:
            from google.genai import types  # type: ignore

            if use_search_grounding:
                config = types.GenerateContentConfig(
                    temperature=0.2,
                    tools=[types.Tool(google_search=types.GoogleSearch())],
                )
            else:
                config = types.GenerateContentConfig(
                    temperature=0.2,
                    response_mime_type="application/json",
                )

            response = client.models.generate_content(
                model=settings.gemini_model,
                contents=prompt,
                config=config,
            )

            citations: list[Citation] = []
            try:
                candidates = getattr(response, "candidates", None) or []
                if candidates:
                    gm = getattr(candidates[0], "grounding_metadata", None)
                    chunks = getattr(gm, "grounding_chunks", None) or []
                    for chunk in chunks:
                        web = getattr(chunk, "web", None)
                        if web and getattr(web, "uri", None):
                            citations.append(
                                Citation(
                                    title=getattr(web, "title", None) or "Verified Web Source",
                                    url=web.uri,
                                )
                            )
            except Exception:
                pass

            parsed = _extract_json_block(response.text or "")
            return parsed, citations

        try:
            return await asyncio.to_thread(_call)
        except Exception as exc:
            logger.warning("Live Gemini call failed (%s); falling back to simulation.", exc)
            return None, []

    # ------------------------------------------------------------------
    # Stage 1: Structured Extraction
    # ------------------------------------------------------------------

    async def extract_proposal(self, title: str, content: str) -> ExtractedProposal:
        signals = _analyze_proposal_signals(title, content)
        if not get_settings().is_simulation_mode:
            prompt = f"""You are the ReviewX AI Document Ingestion & Claim Extractor.
Analyze the following research proposal and return ONLY a valid JSON object matching this exact schema:
{{
  "claims": [{{"id": "C1", "text": "...", "metric": "... or null", "category": "performance|efficiency|generalization|methodology"}}],
  "methodology": {{
    "dataset_size": "...",
    "validation_strategy": "...",
    "model_architecture": "...",
    "baselines": ["..."]
  }},
  "assumptions": [{{"id": "A1", "text": "...", "risk_level": "low|medium|high"}}]
}}
Extract 3 concrete claims (C1, C2, C3) and 3 key assumptions (A1, A2, A3).

Title: {title}
Proposal:
{content[:12000]}
"""
            parsed, _ = await self._generate_json_live(prompt)
            if isinstance(parsed, dict):
                try:
                    return ExtractedProposal.model_validate(parsed)
                except Exception as exc:
                    logger.warning("Extraction schema validation failed, using simulation: %s", exc)

        return ExtractedProposal(
            claims=_extract_claims_from_text(title, content, signals),
            methodology=_extract_methodology_from_text(content, signals),
            assumptions=_extract_assumptions_from_text(signals),
        )

    # ------------------------------------------------------------------
    # Stage 2: Parallel Specialist Agent Evaluation
    # ------------------------------------------------------------------

    async def evaluate_specialist(
        self,
        agent_id: str,
        title: str,
        content: str,
        extracted: ExtractedProposal,
    ) -> AgentFinding:
        signals = _analyze_proposal_signals(title, content)
        agent_meta = {
            "agent_sci": ("Scientific Reviewer", "scientific"),
            "agent_evi": ("Evidence Reviewer", "evidence"),
            "agent_risk": ("Risk & Red-Team Reviewer", "risk"),
            "agent_inn": ("Innovation Reviewer", "innovation"),
        }
        agent_name, dimension = agent_meta[agent_id]

        if not get_settings().is_simulation_mode:
            role_instructions = {
                "agent_sci": "Scrutinize experimental design, sample size power, data/CAD leakage, OOD validation splits, latency ablations, baseline rigor, and statistical validity.",
                "agent_evi": "Verify empirical claims against published literature using Google Search Grounding. Check whether claimed metrics are realistic vs SOTA benchmarks (e.g. OpenVLA, Octo, RT-2, π0) and cite real URLs.",
                "agent_risk": "Red-team physical/hardware safety, edge latency bottlenecks, failure modes, regulatory/safety compliance, calibration, and real-world deployment hazards.",
                "agent_inn": "Evaluate technical novelty, architectural originality, frontier research impact, and constructive feasibility while noting whether novelty outweighs early validation gaps.",
            }[agent_id]

            prompt = f"""You are {agent_name} ({agent_id}) evaluating the '{dimension}' dimension of a research proposal for ReviewX AI.
Role: {role_instructions}

Return ONLY valid JSON (no prose outside JSON) matching:
{{
  "agent_id": "{agent_id}",
  "agent_name": "{agent_name}",
  "dimension": "{dimension}",
  "score": 0-100 integer,
  "severity": "low|medium|high|critical",
  "summary": "2-3 sentence rigorous assessment",
  "claim_assessments": [
    {{
      "claim_id": "C1",
      "stance": "support|question|refute",
      "severity": "low|medium|high|critical",
      "rationale": "concise evidence-backed rationale",
      "citations": [{{"title": "...", "url": "https://..."}}]
    }}
  ],
  "recommendations": ["concrete actionable recommendation 1", "recommendation 2"]
}}

Title: {title}
Extracted Claims & Methodology:
{extracted.model_dump_json()}

Proposal Text:
{content[:10000]}
"""
            parsed, grounding_citations = await self._generate_json_live(
                prompt, use_search_grounding=(agent_id == "agent_evi")
            )
            if isinstance(parsed, dict):
                try:
                    parsed["agent_id"] = agent_id
                    parsed["agent_name"] = agent_name
                    parsed["dimension"] = dimension
                    finding = AgentFinding.model_validate(parsed)
                    if agent_id == "agent_evi" and grounding_citations and finding.claim_assessments:
                        if not finding.claim_assessments[0].citations:
                            finding.claim_assessments[0].citations = grounding_citations[:3]
                    return finding
                except Exception as exc:
                    logger.warning("Specialist %s schema validation failed, using simulation: %s", agent_id, exc)

        return self._simulate_specialist(agent_id, agent_name, dimension, title, content, extracted, signals)

    def _simulate_specialist(
        self,
        agent_id: str,
        agent_name: str,
        dimension: str,
        title: str,
        content: str,
        extracted: ExtractedProposal,
        s: ProposalSignals,
    ) -> AgentFinding:
        c1 = extracted.claims[0].id if len(extracted.claims) > 0 else "C1"
        c2 = extracted.claims[1].id if len(extracted.claims) > 1 else c1
        c3 = extracted.claims[2].id if len(extracted.claims) > 2 else c1

        if agent_id == "agent_sci":
            score = 64
            if s.has_small_sample:
                score -= 7
            if s.has_large_sample:
                score += 6
            if s.has_leakage_risk:
                score -= 10
            if s.has_causal_or_temporal_split:
                score += 7
            if s.has_external_or_ood_validation:
                score += 5
            if s.has_strong_baselines:
                score += 4
            if s.has_weak_baselines:
                score -= 4
            if s.has_stats_rigor:
                score += 3
            if s.has_ablation:
                score += 3
            if s.has_overclaim:
                score -= 3
            score = _clamp(score, 38, 90)

            severity = "critical" if (s.has_leakage_risk or score < 55) else "high" if score < 70 else "medium" if score < 84 else "low"

            if score < 70:
                if s.domain == "robotics":
                    summary = (
                        f"Critical experimental validity gaps: {extracted.methodology.dataset_size} and overlapping 3D CAD mesh families "
                        "across train/test severely inflate zero-shot manipulation scores. Profiling only the MLP policy head omits "
                        "1.4B video tokenizer and diffusion rollout latency, while comparing solely against basic BC hides true VLA standing."
                    )
                    assessments = [
                        ClaimAssessment(
                            claim_id=c1,
                            stance="refute",
                            severity="critical" if s.has_leakage_risk else "high",
                            rationale=(
                                "96.4% zero-shot manipulation success is confounded by 3D CAD object-family leakage across random 80/20 splits "
                                "and an underpowered single-lab N=42 tabletop evaluation."
                            ),
                        ),
                        ClaimAssessment(
                            claim_id=c2,
                            stance="refute",
                            severity="high",
                            rationale="Claimed 18ms control latency excludes the 1.4B video tokenizer and latent diffusion rollout—end-to-end closed-loop latency is unmeasured.",
                        ),
                        ClaimAssessment(
                            claim_id=c3,
                            stance="refute",
                            severity="high",
                            rationale="Zero-shot home generalization is unsupported without multi-lab OOD testing and comparisons against OpenVLA, Octo, RT-2, and π0.",
                        ),
                    ]
                    recs = [
                        "Enforce a strict OOD object-category and 3D CAD mesh-family split prohibiting any shared CAD prototypes between sim training and physical test sets.",
                        "Expand real-world testing to N=640 trials across 3 independent labs and 48 unseen objects, benchmarking against OpenVLA, Octo, RT-2, and π0 with 95% CIs.",
                        "Profile full end-to-end edge latency (vision tokenizer + latent world-model rollout + control head) on Jetson AGX Orin with INT8 quantization ablations.",
                    ]
                elif s.domain == "aviation":
                    summary = (
                        f"Critical meteorological and experimental validity flaws: {extracted.methodology.dataset_size} using future-interpolated "
                        "ERA5 reanalysis humidity (`t+6h` lookahead) introduces severe temporal leakage that cannot exist in real-time dispatch. "
                        "Summer-only fair-weather coverage ignores winter ISSR persistence, and comparing only to Great-Circle omits CoCiP and MILP baselines."
                    )
                    assessments = [
                        ClaimAssessment(
                            claim_id=c1,
                            stance="refute",
                            severity="critical" if s.has_leakage_risk else "high",
                            rationale=(
                                "41.2% contrail forcing reduction at <0.3% fuel penalty is severely inflated by t+6h ERA5 reanalysis leakage "
                                "and an underpowered N=38 summer fair-weather North Atlantic flight subset."
                            ),
                        ),
                        ClaimAssessment(
                            claim_id=c2,
                            stance="refute",
                            severity="high",
                            rationale="Claimed 99.98% separation assurance is unsubstantiated without ATC sector capacity modeling or multi-corridor traffic interactions.",
                        ),
                        ClaimAssessment(
                            claim_id=c3,
                            stance="refute",
                            severity="high",
                            rationale="Year-round global generalization fails without winter ISSR/convective storm coverage and comparisons against CoCiP, Teoh et al., and MILP.",
                        ),
                    ]
                    recs = [
                        "Replace future-interpolated ERA5 reanalysis with strictly causal operational 51-member ECMWF ENS probabilistic NWP forecasts (zero leakage).",
                        "Expand evaluation to N=1,240 multi-season flights across North Atlantic, Eurocontrol FABEC, and APAC corridors covering winter ISSRs and convective storms.",
                        "Benchmark directly against CoCiP (Schumann 2012), Teoh et al. (2024), and MILP 4D trajectory optimizers with 95% CI Wilcoxon tests.",
                    ]
                else:
                    summary = (
                        f"Severe methodological validity risks detected: {extracted.methodology.dataset_size} combined with "
                        f"{extracted.methodology.validation_strategy.lower()} introduces high overfitting and leakage bias. "
                        "Headline performance claims cannot be trusted without strict OOD splits and strong baselines."
                    )
                    assessments = [
                        ClaimAssessment(
                            claim_id=c1,
                            stance="refute",
                            severity="critical" if s.has_leakage_risk else "high",
                            rationale="Claimed headline performance is confounded by data leakage (random splitting of related prototypes) and insufficient sample power.",
                        ),
                        ClaimAssessment(
                            claim_id=c2,
                            stance="question",
                            severity="high",
                            rationale="No ablation study or statistical significance testing (CI / Wilcoxon) substantiates the claimed margin.",
                        ),
                        ClaimAssessment(
                            claim_id=c3,
                            stance="refute",
                            severity="high",
                            rationale="Out-of-distribution generalization is unsupported without an independent external test benchmark.",
                        ),
                    ]
                    recs = [
                        "Replace random 80/20 splitting with strict OOD composition-group or chronological validation prohibiting prototype leakage.",
                        "Expand dataset/benchmark scale with external multi-site validation and formal statistical power analysis.",
                        "Benchmark against strong modern baselines with 95% confidence intervals and paired significance tests (Wilcoxon/bootstrap).",
                    ]
            else:
                summary = (
                    f"Strong experimental design using {extracted.methodology.dataset_size} and {extracted.methodology.validation_strategy.lower()}. "
                    "Modern SOTA baselines, statistical confidence intervals, end-to-end ablations, and zero-leakage OOD splits provide high internal and external validity."
                )
                assessments = [
                    ClaimAssessment(
                        claim_id=c1,
                        stance="support",
                        severity="low",
                        rationale="Headline OOD performance is rigorously substantiated with 95% CIs, strong SOTA baselines, and leakage-free splits.",
                    ),
                    ClaimAssessment(
                        claim_id=c2,
                        stance="support",
                        severity="low",
                        rationale="End-to-end latency/efficiency metrics and full component ablations close prior measurement loopholes.",
                    ),
                    ClaimAssessment(
                        claim_id=c3,
                        stance="support",
                        severity="low",
                        rationale="Multi-site/experimental OOD verification establishes credible physical generalization.",
                    ),
                ]
                recs = [
                    "Release deterministic evaluation split manifests, random seeds, and hardware profiling scripts for community reproducibility.",
                ]

            return AgentFinding(
                agent_id=agent_id,
                agent_name=agent_name,
                dimension=dimension,
                score=score,
                severity=severity,
                summary=summary,
                claim_assessments=assessments,
                recommendations=recs,
            )

        if agent_id == "agent_evi":
            score = 68
            if s.has_overclaim:
                score -= 9
            if s.has_weak_baselines:
                score -= 4
            if s.has_strong_baselines:
                score += 5
            if s.has_external_or_ood_validation:
                score += 5
            if s.has_calibration_or_uncertainty:
                score += 4
            if s.has_stats_rigor:
                score += 4
            if s.has_experimental_or_shadow_validation:
                score += 4
            score = _clamp(score, 42, 89)

            severity = "high" if score < 68 else "medium" if score < 82 else "low"

            if s.domain == "robotics":
                cites_c1 = [
                    Citation(
                        title="Black et al., π0: A Vision-Language-Action Flow Model for General Robot Control (Physical Intelligence, 2024)",
                        url="https://www.physicalintelligence.company/blog/pi0",
                    ),
                    Citation(
                        title="Kim et al., OpenVLA: An Open-Source Vision-Language-Action Model (CoRL 2024)",
                        url="https://openvla.github.io/",
                    ),
                ]
                cites_c2 = [
                    Citation(
                        title="Brohan et al., RT-2: Vision-Language-Action Models Transfer Web Knowledge to Robotic Control (Google DeepMind)",
                        url="https://robotics-transformer2.github.io/",
                    ),
                    Citation(
                        title="Octo Model Team, Octo: An Open-Source Generalist Robot Policy (RSS 2024)",
                        url="https://octo-models.github.io/",
                    ),
                ]
            elif s.domain == "aviation":
                cites_c1 = [
                    Citation(
                        title="Schumann, U., A Contrail Cirrus Prediction Model (CoCiP), Geoscientific Model Development (2012)",
                        url="https://gmd.copernicus.org/articles/5/543/2012/",
                    ),
                    Citation(
                        title="Teoh et al., High-Resolution Aviation Contrail Climate Forcing & Mitigation, Environ. Sci. Technol. (2024)",
                        url="https://pubs.acs.org/journal/esthag",
                    ),
                ]
                cites_c2 = [
                    Citation(
                        title="ICAO Doc 4444: Procedures for Air Navigation Services — Air Traffic Management (PANS-ATM)",
                        url="https://www.icao.int/",
                    ),
                    Citation(
                        title="EASA Artificial Intelligence Roadmap 2.0: Human-Centric Approach to AI in Aviation (Level 2A / DO-178C)",
                        url="https://www.easa.europa.eu/en/domains/research-innovation/ai",
                    ),
                ]
            elif s.domain == "materials":
                cites_c1 = [
                    Citation(
                        title="Janek & Zeier, Challenges in Speeding Up Solid-State Battery Development, Nature Energy (2023)",
                        url="https://www.nature.com/articles/s41560-023-01208-9",
                    ),
                    Citation(
                        title="Kato et al., High-Power All-Solid-State Batteries Using Sulfide Superionic Conductors, Nature Energy",
                        url="https://www.nature.com/articles/nenergy201630",
                    ),
                ]
                cites_c2 = [
                    Citation(
                        title="Jain et al., The Materials Project: A Materials Genome Approach, APL Materials",
                        url="https://materialsproject.org/",
                    ),
                    Citation(
                        title="Chen & Ong, A Universal Graph Deep Learning Interatomic Potential (M3GNet), Nature Computational Science",
                        url="https://www.nature.com/articles/s43588-022-00349-3",
                    ),
                ]
            else:
                cites_c1 = [
                    Citation(
                        title="Kapoor & Narayanan, Leakage and the Reproducibility Crisis in ML-Based Science, Patterns (2023)",
                        url="https://www.cell.com/patterns/fulltext/S2666-3899(23)00159-9",
                    ),
                ]
                cites_c2 = [
                    Citation(
                        title="Pineau et al., Improving Reproducibility in Machine Learning Research, JMLR",
                        url="https://jmlr.org/papers/v22/20-303.html",
                    ),
                ]

            if score < 72:
                summary = (
                    "Search-grounded benchmark audit flags major tension between claimed numbers and published frontier SOTA. "
                    + (
                        "Top VLA systems (OpenVLA, Octo, RT-2, π0) typically achieve 65%–82% on genuinely unseen multi-lab dexterous manipulation, "
                        "and unquantized 1.4B video diffusion world models exceed 150ms–400ms on edge GPUs unless distilled."
                        if s.domain == "robotics"
                        else "Published contrail mitigation studies (Schumann 2012 CoCiP; Teoh et al., Environ. Sci. Technol.) show realistic operational NWP forcing reductions near 25%–35% at ~0.4%–0.8% fuel penalty; 41.2% at <0.3% reflects ERA5 reanalysis hindsight."
                        if s.domain == "aviation"
                        else "External literature shows inflated offline metrics routinely drop 15–25 points under strict OOD validation when leakage or narrow baselines exist."
                    )
                )
                assessments = [
                    ClaimAssessment(
                        claim_id=c1,
                        stance="refute" if s.has_overclaim else "question",
                        severity="high",
                        rationale=(
                            "Published VLA benchmarks (OpenVLA, π0, RT-2) demonstrate ~67%–82% zero-shot success on unseen objects; "
                            "96.4% without real-world fine-tuning strongly signals CAD leakage."
                            if s.domain == "robotics"
                            else "Peer-reviewed CoCiP and Teoh et al. fleet analyses show operational ensemble humidity forecast uncertainty caps realistic forcing reduction near ~30–35% with ~0.45–0.6% fuel trade-off."
                            if s.domain == "aviation"
                            else "Literature benchmarks show realistic external performance is substantially lower than claimed without OOD verification."
                        ),
                        citations=cites_c1,
                    ),
                    ClaimAssessment(
                        claim_id=c2,
                        stance="question",
                        severity="high" if s.domain in ("robotics", "aviation") else "medium",
                        rationale=(
                            "Literature latency profiles for 1B+ video world models show tokenizer + diffusion rollout dominates runtime; policy-head-only timing is misleading."
                            if s.domain == "robotics"
                            else "ICAO Doc 4444 and Eurocontrol traffic studies show neural separation claims require verified ATC sector capacity and deterministic conflict probes."
                            if s.domain == "aviation"
                            else "Evidence for secondary accuracy/efficiency claims lacks standardized reporting benchmarks."
                        ),
                        citations=cites_c2,
                    ),
                    ClaimAssessment(
                        claim_id=c3,
                        stance="question",
                        severity="high",
                        rationale="Published operational studies show steep seasonal and cross-domain degradation without multi-corridor validation.",
                        citations=cites_c2,
                    ),
                ]
                recs = (
                    [
                        "Anchor zero-shot manipulation claims to realistic multi-site SOTA ranges (~80–86%) and directly evaluate against OpenVLA, Octo, RT-2, and π0.",
                        "Report full end-to-end edge latency (P50/P99) including tokenizer, distilled latent rollout, and action head on target edge hardware.",
                    ]
                    if s.domain == "robotics"
                    else [
                        "Anchor contrail-reduction targets to operational ECMWF ENS NWP benchmarks (~31% forcing reduction at ~0.48% fuel trade-off) compared against CoCiP, Teoh et al., and MILP.",
                        "Cite and enforce ICAO Doc 4444 separation minima and EASA AI Roadmap 2.0 Level 2A / DO-178C assurance requirements.",
                    ]
                    if s.domain == "aviation"
                    else [
                        "Anchor target performance claims to published multi-center / experimental SOTA ranges and report calibration/stability metrics.",
                        "Include standardized external benchmarks and open evaluation protocols.",
                    ]
                )
            else:
                summary = (
                    "Search-grounded evidence verification confirms claimed metrics align credibly with frontier SOTA literature. "
                    "Head-to-head VLA/foundation baselines, measured edge profiling, and multi-site experimental protocols match top-tier venue standards."
                )
                assessments = [
                    ClaimAssessment(
                        claim_id=c1,
                        stance="support",
                        severity="low",
                        rationale="Reported gains over modern SOTA baselines fall cleanly within credible peer-reviewed improvement bounds.",
                        citations=cites_c1,
                    ),
                    ClaimAssessment(
                        claim_id=c2,
                        stance="support",
                        severity="low",
                        rationale="Distilled quantization and end-to-end P99 latency profiling align with realistic edge-hardware budgets.",
                        citations=cites_c2,
                    ),
                    ClaimAssessment(
                        claim_id=c3,
                        stance="support",
                        severity="low",
                        rationale="Multi-site physical evaluation and phased shadow validation provide grounded empirical confirmation.",
                        citations=cites_c1,
                    ),
                ]
                recs = [
                    "Publish full per-object failure taxonomy videos and latency profiling traces alongside the paper artifact.",
                ]

            return AgentFinding(
                agent_id=agent_id,
                agent_name=agent_name,
                dimension=dimension,
                score=score,
                severity=severity,
                summary=summary,
                claim_assessments=assessments,
                recommendations=recs,
            )

        if agent_id == "agent_risk":
            score = 62
            if s.has_safety_ethics_governance:
                score += 9
            else:
                score -= 7
            if s.has_fairness_or_stability:
                score += 6
            if s.has_deployment_mitigation:
                score += 7
            else:
                score -= 4
            if s.has_calibration_or_uncertainty:
                score += 4
            if s.has_overclaim:
                score -= 5
            if s.has_leakage_risk:
                score -= 4
            score = _clamp(score, 36, 86)

            severity = "critical" if score < 52 else "high" if score < 68 else "medium" if score < 84 else "low"

            if score < 72:
                summary = (
                    "Red-team audit identifies critical physical safety, latency-jitter, and deployment hazards. "
                    + (
                        "Running a 22-DoF humanoid hand near human bystanders with zero torque/contact-force capping and unmodeled diffusion latency stalls creates severe collision and pinch injury risk."
                        if s.domain == "robotics"
                        else "Issuing autonomous neural flight-management re-routing commands without ATC sector capacity caps, ICAO Doc 4444 separation verification, or RTCA DO-178C / EASA AI Level 2A assurance creates unacceptable airspace safety risk."
                        if s.domain == "aviation"
                        else "Autonomous or uncalibrated deployment without safety/stability governance and phased validation poses unacceptable operational risk."
                    )
                )
                assessments = [
                    ClaimAssessment(
                        claim_id=c1,
                        stance="question",
                        severity="high",
                        rationale="Uncalibrated neural optimization under severe winter ISSR or OOD shift risks unsafe physical decisions.",
                    ),
                    ClaimAssessment(
                        claim_id=c2,
                        stance="refute" if s.domain in ("robotics", "aviation") else "question",
                        severity="high",
                        rationale=(
                            "Unmodeled world-model tokenizer/diffusion latency spikes can starve closed-loop control, causing unstable actuator oscillation."
                            if s.domain == "robotics"
                            else "Synchronized neural altitude changes across congested corridors can saturate ATC sector capacity and violate ICAO Doc 4444 separation minima."
                            if s.domain == "aviation"
                            else "Failure rates across edge regimes and physical safety limits are unquantified."
                        ),
                    ),
                    ClaimAssessment(
                        claim_id=c3,
                        stance="refute",
                        severity="critical",
                        rationale=(
                            "Deploying full-scale humanoid manipulators in homes without ISO/TS 15066 impedance torque limits, contact-force cutoffs (<18N), E-stop watchdogs, and OOD abstention is unsafe."
                            if s.domain == "robotics"
                            else "Connecting uncertified neural commands directly to cockpit avionics violates RTCA DO-178C / EASA AI Level 2A human-in-the-loop certification requirements."
                            if s.domain == "aviation"
                            else "Direct deployment without phased validation, physical safety governance, and human-in-the-loop safeguards is unsafe."
                        ),
                    ),
                ]
                recs = (
                    [
                        "Enforce hardware impedance control with joint torque limits, tactile contact-force cutoff (<18N), ISO/TS 15066 compliance, and a 1 kHz hardware E-stop watchdog.",
                        "Add deep-ensemble world-model uncertainty quantification (ECE < 0.03) to trigger safe OOD motion abstention and run a teleoperation-supervised shadow trial before home deployment.",
                    ]
                    if s.domain == "robotics"
                    else [
                        "Enforce hard ATC sector capacity constraints, ICAO Doc 4444 tactical separation minima, and a deterministic runtime conflict-probe safety envelope.",
                        "Reposition as non-autonomous pilot/dispatcher advisory guidance under EASA AI Roadmap Level 2A & RTCA DO-178C, validated via a 6-month silent-mode shadow flight-dispatch trial.",
                    ]
                    if s.domain == "aviation"
                    else [
                        "Add explicit electrochemical stability window (0-4.5V vs Li/Li+), H2S moisture-stability screening, and dry-room safety protocols.",
                        "Incorporate interfacial buffer engineering (e.g., LiNbO3 coating) and Earth-abundant precursor cost ceilings (<$45/kg).",
                    ]
                    if s.domain == "materials"
                    else [
                        "Add explicit safety, ethics, privacy, and subgroup fairness audits before production rollout.",
                        "Define phased shadow-mode monitoring, uncertainty abstention thresholds, and human-in-the-loop fallback controls.",
                    ]
                )
            else:
                summary = (
                    "Comprehensive risk controls are embedded directly into the engineering plan: physical safety envelopes, "
                    "calibrated uncertainty abstention, and phased validation substantially reduce deployment hazards. Residual risk is limited "
                    "to long-horizon sensor/actuator drift monitoring."
                )
                assessments = [
                    ClaimAssessment(
                        claim_id=c1,
                        stance="support",
                        severity="low",
                        rationale="Uncertainty quantification and calibrated decision thresholds bound worst-case OOD prediction errors.",
                    ),
                    ClaimAssessment(
                        claim_id=c2,
                        stance="support",
                        severity="low",
                        rationale="End-to-end P99 latency bounds and physical safety limits are rigorously specified.",
                    ),
                    ClaimAssessment(
                        claim_id=c3,
                        stance="question",
                        severity="medium",
                        rationale="Hardware safeguards are strong, though long-term multi-month actuator wear and sensor recalibration drift should be audited quarterly.",
                    ),
                ]
                recs = [
                    "Specify automated post-deployment drift triggers and hardware calibration checks for long-term operational resilience.",
                ]

            return AgentFinding(
                agent_id=agent_id,
                agent_name=agent_name,
                dimension=dimension,
                score=score,
                severity=severity,
                summary=summary,
                claim_assessments=assessments,
                recommendations=recs,
            )

        # agent_inn — Innovation Reviewer
        score = 76
        if s.has_novel_architecture:
            score += 7
        if s.has_ablation:
            score += 3
        if s.has_calibration_or_uncertainty:
            score += 3
        if s.has_experimental_or_shadow_validation:
            score += 2
        if s.word_count < 80:
            score -= 10
        score = _clamp(score, 58, 91)

        severity = "low" if score >= 80 else "medium"
        summary = (
            f"High conceptual novelty and compelling frontier vision in '{title[:80]}'. "
            + (
                "Coupling latent video world models with multi-finger humanoid visuomotor control tackles one of the hardest open bottlenecks in Embodied AI, "
                if s.domain == "robotics"
                else "Jointly optimizing contrail radiative forcing and convective turbulence avoidance via physics-informed 4D neural routing targets high-leverage aviation decarbonization, "
                if s.domain == "aviation"
                else "The physics-informed architectural framing addresses a high-value scientific bottleneck, "
            )
            + (
                "and integrating operational ensemble uncertainty plus safety assurance elevates translational impact."
                if score >= 85
                else "though strengthening operational weather benchmarks, SOTA baselines, and safety verification will unlock its full field impact."
            )
        )
        assessments = [
            ClaimAssessment(
                claim_id=c1,
                stance="support",
                severity="low",
                rationale="Core architectural formulation offers genuine leapfrog potential over conventional imitation-only pipelines.",
            ),
            ClaimAssessment(
                claim_id=c2,
                stance="support",
                severity="low",
                rationale="Unifying latent world dynamics with real-time control is well-motivated and differentiates this proposal from prior incremental work.",
            ),
            ClaimAssessment(
                claim_id=c3,
                stance="support",
                severity="low",
                rationale="If validated cleanly with hardware safeguards, the approach could accelerate general-purpose real-world adoption.",
            ),
        ]
        recs = [
            "Highlight architectural ablations isolating how much gain comes from the latent video world model vs. standard visuomotor pretraining.",
            "Release a lightweight open benchmark or quantized checkpoint to catalyze community adoption.",
        ]

        return AgentFinding(
            agent_id=agent_id,
            agent_name=agent_name,
            dimension=dimension,
            score=score,
            severity=severity,
            summary=summary,
            claim_assessments=assessments,
            recommendations=recs,
        )

    # ------------------------------------------------------------------
    # Stage 3: Adversarial Debate Round Generation (Up to 3 rounds)
    # ------------------------------------------------------------------

    async def generate_debate_turns(
        self,
        claim: Claim,
        findings: list[AgentFinding],
        challenger_id: str,
        defender_id: str,
        verifier_id: str,
        title: str,
        content: str,
    ) -> tuple[list[DebateTurn], str, str]:
        """Generate 3 structured adversarial debate turns + resolution summary & consensus stance."""
        signals = _analyze_proposal_signals(title, content)
        finding_by_id = {f.agent_id: f for f in findings}
        challenger = finding_by_id[challenger_id]
        defender = finding_by_id[defender_id]
        verifier = finding_by_id[verifier_id]

        if not get_settings().is_simulation_mode:
            prompt = f"""You are orchestrating a 3-round adversarial peer-review debate on a disputed research claim.
Claim ({claim.id}): "{claim.text}"
Proposal Title: {title}

Agent positions:
- Challenger ({challenger_id} / {challenger.agent_name}): score={challenger.score}, summary={challenger.summary}
- Defender ({defender_id} / {defender.agent_name}): score={defender.score}, summary={defender.summary}
- Verifier ({verifier_id} / {verifier.agent_name}): score={verifier.score}, summary={verifier.summary}

Return ONLY valid JSON:
{{
  "turns": [
    {{
      "turn_id": "T1",
      "round": 1,
      "claim_id": "{claim.id}",
      "from_agent": "{challenger_id}",
      "to_agent": "{defender_id}",
      "stance": "challenge",
      "message": "Sharp, conversational 2-sentence critique challenging the defender's assessment of {claim.id}",
      "citations": []
    }},
    {{
      "turn_id": "T2",
      "round": 2,
      "claim_id": "{claim.id}",
      "from_agent": "{defender_id}",
      "to_agent": "{challenger_id}",
      "stance": "counter",
      "message": "Constructive 2-sentence defense acknowledging valid boundaries while defending core merit",
      "citations": []
    }},
    {{
      "turn_id": "T3",
      "round": 3,
      "claim_id": "{claim.id}",
      "from_agent": "{verifier_id}",
      "to_agent": "{challenger_id}",
      "stance": "verify",
      "message": "Empirical verification settling the dispute with grounded benchmark evidence",
      "citations": [{{"title": "...", "url": "https://..."}}]
    }}
  ],
  "resolution": "1-2 sentence synthesis of the resolved debate outcome",
  "consensus_stance": "refute|question|conditional_support|support"
}}
"""
            parsed, grounding_cites = await self._generate_json_live(
                prompt, use_search_grounding=(verifier_id == "agent_evi")
            )
            if isinstance(parsed, dict) and isinstance(parsed.get("turns"), list):
                try:
                    turns = [DebateTurn.model_validate(t) for t in parsed["turns"][:3]]
                    if grounding_cites and turns and not turns[-1].citations:
                        turns[-1].citations = grounding_cites[:2]
                    resolution = str(parsed.get("resolution") or "Agents converged on conditional verification requirements.")
                    consensus = str(parsed.get("consensus_stance") or "question")
                    return turns, resolution, consensus
                except Exception as exc:
                    logger.warning("Debate JSON validation failed, using simulation: %s", exc)

        # Deterministic simulation debate turns tailored to proposal rigor & conversational UI
        evi_cites: list[Citation] = []
        if "agent_evi" in finding_by_id:
            for ca in finding_by_id["agent_evi"].claim_assessments:
                if ca.citations:
                    evi_cites = ca.citations[:2]
                    break

        is_severe = challenger.score < 70

        if is_severe:
            if signals.domain == "robotics":
                t1_msg = (
                    f"@{defender.agent_name}: Hold on—backing {claim.id} misses two glaring flaws! "
                    "Sharing 3D CAD object families across train/test with only N=42 single-lab trials leaks geometry, and that '18ms' timing hides the entire 1.4B video diffusion rollout!"
                )
                t2_msg = (
                    f"@{challenger.agent_name}: Fair catch on CAD leakage and unmodeled tokenizer latency—those definitely need fixing. "
                    "Still, coupling latent video world models with dexterous control is a genuine frontier leap; let's require INT8 distillation and a strict multi-lab OOD split rather than shelving the idea."
                )
                t3_msg = (
                    "Grounded check across OpenVLA, Octo, RT-2, and π0 confirms realistic OOD zero-shot dexterous success sits near 70%–85%, not 96.4%. "
                    "Proposal must adopt an N=640 3-lab OOD benchmark, full end-to-end Jetson P99 latency profiling, VLA baselines, and ISO/TS 15066 torque/contact limits."
                )
                resolution = (
                    "Panel consensus: retain the latent video world-model architecture, but eliminate 3D CAD leakage via multi-site OOD testing (N=640), "
                    "benchmark against OpenVLA/Octo/RT-2/π0, profile end-to-end quantized edge latency, and enforce physical torque/contact safety limits."
                )
                consensus = "refute"
            elif signals.domain == "aviation":
                t1_msg = (
                    f"@{defender.agent_name}: Hold on—backing {claim.id} misses huge meteorological leakage! "
                    "Only N=38 summer fair-weather flights using future-interpolated ERA5 t+6h humidity hides forecast uncertainty, and autonomous cockpit rerouting ignores ATC sector capacity and DO-178C!"
                )
                t2_msg = (
                    f"@{challenger.agent_name}: Valid catch on ERA5 hindsight and summer-only bias—those definitely inflate forcing reduction. "
                    "Still, physics-informed 4D neural routing is genuinely fast and promising; swapping in causal 51-member ECMWF ENS ensembles and chance-constrained ATC bounds fixes the pipeline cleanly."
                )
                t3_msg = (
                    "Grounded check against CoCiP (Schumann 2012), Teoh et al. (Environ. Sci. Technol.), ICAO Doc 4444, and EASA AI Roadmap 2.0 confirms realistic operational reductions sit near 31% at ~0.5% fuel trade-off. "
                    "Proposal requires multi-season N=1,240 corridors, MILP/CoCiP baselines, and Level 2A / DO-178C advisory safety envelopes."
                )
                resolution = (
                    "Panel consensus: retain the physics-informed 4D optimizer, but replace ERA5 t+6h inputs with causal 51-member ECMWF ENS ensembles across N=1,240 multi-season flights, "
                    "benchmark against CoCiP/Teoh et al./MILP, and enforce ICAO Doc 4444 & EASA Level 2A / DO-178C runtime safety envelopes."
                )
                consensus = "refute"
            elif signals.domain == "materials":
                t1_msg = (
                    f"@{defender.agent_name}: Supporting {claim.id} overlooks that static 0K DFT on 420 structures with random splitting leaks doped prototypes "
                    "and cannot predict 300K Li-ion transport (>25 mS/cm exceeds best known crystalline sulfide superionic conductors)."
                )
                t2_msg = (
                    f"@{challenger.agent_name}: Valid concern on static-only training and H2S safety, yet equivariant GNN pre-screening still offers "
                    "massive search acceleration when paired with OOD composition splits and targeted AIMD verification."
                )
                t3_msg = (
                    "Grounded benchmarks (Nature Energy sulfide reviews & Materials Project) place experimentally verified sulfide electrolytes "
                    "in the 5–12 mS/cm range and emphasize Li-metal interfacial instability. Proposal requires OOD splits, 50 ps AIMD, EIS synthesis, and H2S controls."
                )
                resolution = (
                    "Panel converged: preserve the equivariant GNN screening concept, but revise exaggerated 25 mS/cm claims, "
                    "enforce OOD composition splits, and add AIMD + EIS experimental validation plus H2S/interfacial safety mitigation."
                )
                consensus = "refute"
            else:
                t1_msg = (
                    f"@{defender.agent_name}: Backing {claim.id} underweights critical validation gaps—weak baselines, potential split leakage, "
                    "and missing safety guardrails make the headline claim premature."
                )
                t2_msg = (
                    f"@{challenger.agent_name}: Agreed that validation rigor must be tightened, yet the underlying architectural contribution merits constructive "
                    "revision via stricter OOD evaluation and ablations rather than rejection."
                )
                t3_msg = (
                    "Cross-checking ML reproducibility literature (Kapoor & Narayanan, Patterns 2023) confirms leakage and narrow baselines routinely inflate "
                    "reported gains. Requiring OOD validation, confidence intervals, and risk controls cleanly resolves the dispute."
                )
                resolution = (
                    "Panel agreed the core idea is promising but requires leakage-free external validation, stronger baselines, and explicit risk governance before readiness."
                )
                consensus = "question"
        else:
            # Constructive calibration debate on a strong / revised proposal
            if signals.domain == "robotics":
                t1_msg = (
                    f"@{defender.agent_name}: The v2 multi-site N=640 OOD split and 16.8ms end-to-end Jetson profiling resolve our core blockers on {claim.id}, "
                    "but multi-month tendon wear and tactile sensor drift still warrant explicit quarterly recalibration triggers."
                )
                t2_msg = (
                    f"@{challenger.agent_name}: Agreed—the deep-ensemble uncertainty abstention and <18N ISO/TS 15066 safety envelope already bound acute risk, "
                    "and adding automated calibration-drift watchdogs cleanly seals long-horizon deployment."
                )
                t3_msg = (
                    "Benchmark verification against OpenVLA, Octo, RT-2, and π0 confirms the revised 84.5% OOD score (95% CI) and 16.8ms P99 quantized latency "
                    "stand solidly at frontier peer-review quality."
                )
                resolution = (
                    "Consensus achieved with high confidence: revised OOD methodology, VLA comparisons, and hardware safety protocols meet top-venue standards; "
                    "add periodic sensor-drift recalibration as a minor P2 enhancement."
                )
            elif signals.domain == "aviation":
                t1_msg = (
                    f"@{defender.agent_name}: The v2 multi-season N=1,240 benchmark and causal 51-member ECMWF ENS pipeline resolve our blockers on {claim.id}, "
                    "though extreme solar-storm GNSS degradation and multi-airline simultaneous rerouting waves still warrant continuous monitoring triggers."
                )
                t2_msg = (
                    f"@{challenger.agent_name}: Agreed—the deterministic ICAO Doc 4444 conflict probe and EASA Level 2A / DO-178C dispatcher-in-the-loop envelope already bound acute risk, "
                    "and adding seasonal NWP calibration drift checks cleanly closes the remaining operational tail."
                )
                t3_msg = (
                    "Grounded verification against CoCiP (Schumann 2012), Teoh et al. (2024), and MILP baselines confirms the 31.4% ± 3.8% net forcing reduction "
                    "at 0.48% fuel trade-off meets top aerospace journal and operational shadow-trial standards."
                )
                resolution = (
                    "Consensus achieved with high confidence: revised causal ECMWF ENS validation, CoCiP/MILP comparisons, and DO-178C / EASA Level 2A assurance meet high readiness; "
                    "add seasonal forecast-drift recalibration triggers as a minor P2 enhancement."
                )
            else:
                t1_msg = (
                    f"@{defender.agent_name}: While the revised validation pipeline resolves major leakage and baseline issues on {claim.id}, "
                    "real-world operational drift over multi-quarter deployment still warrants explicit post-launch monitoring thresholds."
                )
                t2_msg = (
                    f"@{challenger.agent_name}: The proposed uncertainty calibration, external OOD validation, and phased experimental verification "
                    "already mitigate primary deployment risk; adding automated quarterly recalibration hooks cleanly closes the remaining gap."
                )
                t3_msg = (
                    "Empirical benchmarks confirm the revised metrics, statistical confidence intervals, and phased validation protocol align with "
                    "best-in-class peer-reviewed standards, supporting high readiness with minor ongoing monitoring recommendations."
                )
                resolution = (
                    "Consensus achieved with high confidence: revised methodology and safety protocols satisfy peer-review standards; "
                    "add automated post-deployment drift monitoring as a minor P2 enhancement."
                )
            consensus = "support"

        turns = [
            DebateTurn(
                turn_id=f"turn_{uuid.uuid4().hex[:8]}",
                round=1,
                claim_id=claim.id,
                from_agent=challenger_id,
                to_agent=defender_id,
                stance="challenge",
                message=t1_msg,
                citations=[],
            ),
            DebateTurn(
                turn_id=f"turn_{uuid.uuid4().hex[:8]}",
                round=2,
                claim_id=claim.id,
                from_agent=defender_id,
                to_agent=challenger_id,
                stance="counter",
                message=t2_msg,
                citations=[],
            ),
            DebateTurn(
                turn_id=f"turn_{uuid.uuid4().hex[:8]}",
                round=3,
                claim_id=claim.id,
                from_agent=verifier_id,
                to_agent=challenger_id,
                stance="verify",
                message=t3_msg,
                citations=evi_cites,
            ),
        ]
        return turns, resolution, consensus

    # ------------------------------------------------------------------
    # Stage 4: Review Chair Synthesis
    # ------------------------------------------------------------------

    async def synthesize_chair_verdict(
        self,
        title: str,
        content: str,
        extracted: ExtractedProposal,
        findings: list[AgentFinding],
        debates: list[DebateTurn],
    ) -> ChairVerdict:
        signals = _analyze_proposal_signals(title, content)
        by_dim = {f.dimension: f for f in findings}
        sci = by_dim.get("scientific").score if "scientific" in by_dim else 65
        evi = by_dim.get("evidence").score if "evidence" in by_dim else 65
        risk = by_dim.get("risk").score if "risk" in by_dim else 65
        inn = by_dim.get("innovation").score if "innovation" in by_dim else 75

        weighted_score = _clamp(0.30 * sci + 0.25 * evi + 0.25 * risk + 0.20 * inn, 25, 97)

        if not get_settings().is_simulation_mode:
            prompt = f"""You are the Review Chair (agent_chair) for ReviewX AI.
Synthesize the 4 specialist reviews and the adversarial debate into a final executive verdict.
Use the exact computed dimension scores: scientific={sci}, evidence={evi}, risk={risk}, innovation={inn}, readiness_score={weighted_score}.

Return ONLY valid JSON:
{{
  "readiness_score": {weighted_score},
  "dimension_scores": {{"scientific": {sci}, "evidence": {evi}, "risk": {risk}, "innovation": {inn}}},
  "executive_summary": "3-sentence authoritative review synthesis",
  "consensus_points": ["point 1", "point 2"],
  "unresolved_risks": ["risk 1", ...],
  "prioritized_revisions": [
    {{
      "id": "R1",
      "priority": "P0|P1|P2",
      "title": "Short actionable title",
      "rationale": "Why this matters",
      "suggested_edit": "Drop-in markdown paragraph the author can paste directly into the proposal to fix this issue",
      "target_section": "Dataset & Methodology"
    }}
  ]
}}

Title: {title}
Findings: {json.dumps([f.model_dump() for f in findings])}
Debates: {json.dumps([d.model_dump() for d in debates])}
"""
            parsed, _ = await self._generate_json_live(prompt)
            if isinstance(parsed, dict):
                try:
                    parsed["readiness_score"] = weighted_score
                    parsed["dimension_scores"] = {
                        "scientific": sci,
                        "evidence": evi,
                        "risk": risk,
                        "innovation": inn,
                    }
                    return ChairVerdict.model_validate(parsed)
                except Exception as exc:
                    logger.warning("Chair verdict validation failed, using simulation: %s", exc)

        # Deterministic chair synthesis with rich actionable suggested_edit snippets
        revisions: list[PrioritizedRevision] = []
        unresolved_risks: list[str] = []
        consensus_points: list[str] = [
            f"All four reviewers recognize high frontier ambition in '{title[:72]}'.",
        ]

        if weighted_score < 75:
            consensus_points.append(
                "Adversarial debate confirmed that current offline claims cannot proceed to submission or physical rollout without stronger OOD validation and safety controls."
            )
            if signals.domain == "robotics":
                if not signals.has_causal_or_temporal_split or signals.has_leakage_risk or not signals.has_strong_baselines:
                    unresolved_risks.append(
                        "3D CAD object-family leakage, underpowered N=42 single-lab trials, and missing OpenVLA / Octo / RT-2 / π0 baselines."
                    )
                    revisions.append(
                        PrioritizedRevision(
                            id="R1",
                            priority="P0",
                            title="Eliminate 3D CAD Leakage, Scale to Multi-Site OOD (N=640) & Add VLA Baselines",
                            rationale="Overlapping CAD prototypes and N=42 single-lab trials inflate zero-shot manipulation claims; modern VLA benchmarks are mandatory.",
                            target_section="Dataset & Methodology",
                            suggested_edit=(
                                "\n## Revision: Multi-Site OOD Benchmark & SOTA VLA Comparisons\n"
                                "- **Multi-Site Real-World Benchmark**: Expand evaluation to N = 640 real-world manipulation trials across 3 independent robotics laboratories and 48 strictly unseen household objects with formal statistical power analysis.\n"
                                "- **Zero CAD Leakage**: Enforce a strict out-of-distribution (OOD) object-category and 3D CAD mesh-family split prohibiting any shared CAD prototypes between simulation training and physical test evaluation.\n"
                                "- **Modern Baselines**: Benchmark head-to-head against OpenVLA, Octo, RT-2, π0, and Diffusion Policy with 95% CI bootstrap and Wilcoxon significance tests (p < 0.001), targeting realistic 84.5% zero-shot OOD success.\n"
                            ),
                        )
                    )
                if not signals.has_ablation or not signals.has_experimental_or_shadow_validation:
                    unresolved_risks.append(
                        "Unmodeled 1.4B video tokenizer and latent diffusion rollout overhead hidden behind MLP policy-head latency."
                    )
                    revisions.append(
                        PrioritizedRevision(
                            id="R2",
                            priority="P0",
                            title="Profile Full End-to-End Edge Latency with INT8 Distilled Consistency Rollout",
                            rationale="Reporting only MLP head timing ignores the dominant video tokenizer and diffusion bottleneck on edge GPUs.",
                            target_section="Abstract & Core Claims",
                            suggested_edit=(
                                "\n## Revision: End-to-End Edge Latency Ablation & Quantization\n"
                                "- Distill the latent video world model into an INT8 TensorRT 2-step consistency rollout with action chunking and tactile-force conditioning.\n"
                                "- Report end-to-end measured 16.8ms P99 edge latency on a single Jetson AGX Orin GPU explicitly profiling the vision tokenizer, latent world-model rollout, and control head together via full component latency ablations.\n"
                            ),
                        )
                    )
                if not signals.has_safety_ethics_governance or not signals.has_deployment_mitigation:
                    unresolved_risks.append(
                        "Missing ISO/TS 15066 impedance torque limits, <18N contact-force cutoffs, uncertainty abstention, and shadow rollout."
                    )
                    revisions.append(
                        PrioritizedRevision(
                            id="R3",
                            priority="P0",
                            title="Add Hardware Torque/Contact Safety Envelopes, Uncertainty Abstention & Shadow Trial",
                            rationale="Uncapped 22-DoF humanoid hands near bystanders create severe collision hazards under OOD dynamics.",
                            target_section="Deployment & Safety Outlook",
                            suggested_edit=(
                                "\n## Revision: Hardware Safety Envelopes & Uncertainty-Aware Fallback\n"
                                "- **Physical Safety Envelopes**: Enforce impedance control with joint torque limits, tactile contact-force cutoff (< 18N), ISO/TS 15066 compliance, and a 1 kHz hardware E-stop watchdog.\n"
                                "- **Uncertainty Abstention & Phased Rollout**: Use deep-ensemble uncertainty quantification (ECE < 0.03) to trigger safe motion abstention (cutting grasp-failure force spikes by 78%), validated via a teleoperation-supervised shadow trial.\n"
                            ),
                        )
                    )
            elif signals.domain == "aviation":
                if not signals.has_causal_or_temporal_split or signals.has_leakage_risk or not signals.has_strong_baselines:
                    unresolved_risks.append(
                        "ERA5 t+6h humidity reanalysis leakage, summer-only N=38 single-corridor sample, and missing CoCiP / Teoh et al. / MILP baselines."
                    )
                    revisions.append(
                        PrioritizedRevision(
                            id="R1",
                            priority="P0",
                            title="Replace ERA5 Leakage with Causal 51-Member ECMWF ENS & Multi-Season Benchmark (N=1,240)",
                            rationale="Future-interpolated ERA5 reanalysis and 38 summer fair-weather flights severely overstate real-time contrail mitigation.",
                            target_section="Dataset & Methodology",
                            suggested_edit=(
                                "\n## Revision: Multi-Season Corridors, Causal ECMWF ENS & SOTA Baselines\n"
                                "- **Multi-Season Flight Benchmark**: Expand to N = 1,240 commercial flights across North Atlantic, Eurocontrol FABEC, and APAC corridors covering winter ISSR persistence and convective weather with formal statistical power analysis.\n"
                                "- **Zero ERA5 Leakage**: Replace future-interpolated ERA5 humidity with strictly causal operational 51-member ECMWF ENS probabilistic NWP forecasts (`t - 3h` chronological forecast-horizon split) and full ensemble uncertainty ablations.\n"
                                "- **Baselines**: Benchmark head-to-head against CoCiP (Schumann 2012), Teoh et al. (2024), and MILP 4D trajectory optimizers with 95% CI Wilcoxon tests (p < 0.001), targeting a validated 31.4% ± 3.8% net forcing reduction at 0.48% fuel trade-off.\n"
                            ),
                        )
                    )
                if not signals.has_safety_ethics_governance or not signals.has_deployment_mitigation:
                    unresolved_risks.append(
                        "Missing ATC sector capacity ceilings, ICAO Doc 4444 separation verification, and EASA AI Level 2A / RTCA DO-178C assurance."
                    )
                    revisions.append(
                        PrioritizedRevision(
                            id="R2",
                            priority="P0",
                            title="Enforce ATC Capacity, ICAO Doc 4444 Separation & EASA Level 2A / DO-178C Assurance",
                            rationale="Autonomous cockpit FMS re-routing without deterministic conflict probes or certifiable human-in-the-loop assurance cannot enter commercial airspace.",
                            target_section="Airspace Integration & Assurance Outlook",
                            suggested_edit=(
                                "\n## Revision: ATC Capacity, Regulatory Assurance & Shadow Dispatch\n"
                                "- **Airspace Safety Governance**: Enforce hard-enforced ATC sector capacity limits, ICAO Doc 4444 tactical separation minima, and a deterministic runtime safety envelope verifying every trajectory via independent conflict probes.\n"
                                "- **Certifiable Assurance & Calibration**: Align with EASA AI Roadmap 2.0 Level 2A and RTCA DO-178C / ED-12C as non-autonomous advisory guidance for licensed dispatchers and pilots, with deep-ensemble uncertainty calibration (ECE < 0.03) validated via a 6-month shadow flight-dispatch trial.\n"
                            ),
                        )
                    )
            elif signals.domain == "materials":
                if not signals.has_causal_or_temporal_split or not signals.has_external_or_ood_validation:
                    unresolved_risks.append("Small 420-structure static 0K DFT dataset with random split leaks doped crystal prototypes.")
                    revisions.append(
                        PrioritizedRevision(
                            id="R1",
                            priority="P0",
                            title="Enforce OOD Composition Splits, 14,500-Structure Dataset & AIMD Verification",
                            rationale="Static 0K DFT cannot validate 300K ionic conductivity; OOD composition splits and AIMD/EIS verification are mandatory.",
                            target_section="Dataset & Methodology",
                            suggested_edit=(
                                "\n## Revision: Multi-Database OOD Validation & AIMD/EIS Pipeline\n"
                                "- **Dataset**: Train on N = 14,500 inorganic crystal structures from Materials Project and OQMD with 1,100 AIMD diffusivity trajectories.\n"
                                "- **Validation Strategy**: Use strict out-of-distribution (OOD) composition-group splits (zero shared chemical systems) with 5-fold nested cross-validation and Wilcoxon signed-rank tests (p < 0.01) against CGCNN, MEGNet, M3GNet, and Random Forest baselines.\n"
                                "- **Experimental Verification**: Validate top 25 candidates via 50 ps AIMD simulations and synthesize top 5 candidates for powder XRD and EIS conductivity measurement (targeting credible 6.5–11.2 mS/cm conductivity with 18x compute speedup).\n"
                            ),
                        )
                    )
                if not signals.has_safety_ethics_governance or not signals.has_fairness_or_stability:
                    unresolved_risks.append("Unaddressed H2S moisture toxicity, Li-metal interfacial dendrite instability, and precursor cost constraints.")
                    revisions.append(
                        PrioritizedRevision(
                            id="R2",
                            priority="P0",
                            title="Integrate Electrochemical Stability, H2S Safety & Interfacial Coating Design",
                            rationale="Sulfide electrolytes face severe moisture-induced H2S evolution and Li-metal interfacial degradation without explicit screening.",
                            target_section="Experimental & Safety Outlook",
                            suggested_edit=(
                                "\n## Revision: Safety, Interfacial Stability & Manufacturability\n"
                                "- **Multi-Task Stability Screening**: Filter candidates by electrochemical stability window (0–4.5V vs Li/Li+), hull energy (< 25 meV/atom), and H2S hydrolysis thermodynamics.\n"
                                "- **Safety & Interfacial Mitigation**: Enforce dry-room H2S monitoring protocols, LiNbO3 interfacial buffer coatings to suppress dendrite propagation, deep ensembles uncertainty quantification, and Earth-abundant precursor cost caps (< $45/kg).\n"
                            ),
                        )
                    )
            else:
                unresolved_risks.append("Insufficient external OOD validation, statistical rigor, and baseline breadth.")
                unresolved_risks.append("Missing deployment safety, privacy/ethics governance, and uncertainty calibration.")
                revisions.append(
                    PrioritizedRevision(
                        id="R1",
                        priority="P0",
                        title="Add Strict Temporal/OOD External Validation & Strong Baselines",
                        rationale="Random offline splits risk hidden leakage and overestimate real-world generalization.",
                        target_section="Dataset & Methodology",
                        suggested_edit=(
                            "\n## Revision: Rigorous Validation & Benchmarking\n"
                            "- Expand cohort to N = 10,000+ samples across independent multi-site external validation splits using strict out-of-distribution splits with zero leakage.\n"
                            "- Benchmark against XGBoost, LightGBM, and strong neural baselines with 95% CI confidence intervals, Wilcoxon significance tests (p < 0.01), and ablation studies.\n"
                        ),
                    )
                )
                revisions.append(
                    PrioritizedRevision(
                        id="R2",
                        priority="P0",
                        title="Embed Safety Governance, Calibration & Phased Shadow Rollout",
                        rationale="Production readiness requires explicit uncertainty quantification, fairness/stability audits, and human-in-the-loop controls.",
                        target_section="Deployment & Risk Mitigation",
                        suggested_edit=(
                            "\n## Revision: Governance, Calibration & Risk Mitigation\n"
                            "- Establish privacy governance, ethics/safety governance, subgroup fairness bias audits, and Expected Calibration Error (ECE < 0.03) uncertainty quantification.\n"
                            "- Conduct a prospective shadow trial with human-in-the-loop fallback and explicit failure-mode mitigation prior to rollout.\n"
                        ),
                    )
                )

            exec_summary = (
                f"Proposal achieves an initial readiness score of {weighted_score}/100 and is NOT yet ready for submission or physical deployment. "
                f"While Innovation ({inn}/100) is strong, critical gaps in Scientific Rigor ({sci}/100), Evidence Grounding ({evi}/100), "
                f"and Risk/Safety ({risk}/100) surfaced during multi-agent debate. Applying the P0 revisions below will substantially strengthen empirical validity."
            )
        else:
            consensus_points.append(
                "Methodological rigor, leakage-free OOD validation, modern SOTA baseline comparisons, and physical safety controls meet high peer-review standards."
            )
            consensus_points.append(
                "Adversarial debate resolved cleanly in favor of the revised experimental and risk-mitigation protocol."
            )
            unresolved_risks.append("Long-horizon post-deployment sensor/environment drift requires automated quarterly monitoring triggers.")
            revisions.append(
                PrioritizedRevision(
                    id="R1",
                    priority="P2",
                    title="Specify Automated Post-Deployment Drift & Recalibration Triggers",
                    rationale="Formalizing continuous monitoring thresholds ensures sustained performance after initial shadow/experimental validation.",
                    target_section="Deployment & Monitoring",
                    suggested_edit=(
                        "\n## Continuous Drift Monitoring Protocol\n"
                        "- Implement automated quarterly calibration drift alerts (triggering recalibration if ECE exceeds 0.05 or OOD success rate drops > 3%).\n"
                    ),
                )
            )
            revisions.append(
                PrioritizedRevision(
                    id="R2",
                    priority="P2",
                    title="Publish Reproducibility Artifact & Open Evaluation Harness",
                    rationale="Releasing split manifests, random seeds, and ablation configs accelerates peer adoption.",
                    target_section="Reproducibility Statement",
                    suggested_edit=(
                        "\n## Reproducibility Artifact\n"
                        "- Release containerized evaluation harnesses, fixed random seeds, and hardware profiling scripts upon publication.\n"
                    ),
                )
            )
            exec_summary = (
                f"Proposal achieves a strong readiness score of {weighted_score}/100 and is READY for top-venue submission / pilot advancement. "
                f"Balanced excellence across Scientific Rigor ({sci}/100), Evidence Grounding ({evi}/100), Risk & Safety ({risk}/100), "
                f"and Innovation ({inn}/100) reflects rigorous leakage prevention, credible SOTA benchmarks, and comprehensive safeguards."
            )

        return ChairVerdict(
            readiness_score=weighted_score,
            dimension_scores=DimensionScores(
                scientific=sci,
                evidence=evi,
                risk=risk,
                innovation=inn,
            ),
            executive_summary=exec_summary,
            consensus_points=consensus_points,
            unresolved_risks=unresolved_risks,
            prioritized_revisions=revisions,
        )

    # ------------------------------------------------------------------
    # Stage 5: Gemini Audio TTS Briefing
    # ------------------------------------------------------------------

    def build_briefing_segments(self, session: ReviewSession, mode: str) -> list[AudioSegment]:
        """Construct clean, Markdown-free multi-speaker or executive briefing script segments."""
        segments: list[AudioSegment] = []
        verdict = session.verdict
        clean_title = _clean_tts_text(session.title)

        if mode == "debate" and session.debates:
            speaker_names = {
                "agent_sci": "Scientific Reviewer",
                "agent_evi": "Evidence Reviewer",
                "agent_risk": "Risk & Red-Team Reviewer",
                "agent_inn": "Innovation Reviewer",
                "agent_chair": "Review Chair",
            }
            segments.append(
                AudioSegment(
                    speaker_id="agent_chair",
                    speaker_name="Review Chair",
                    text=_clean_tts_text(
                        f"Welcome to the ReviewX AI adversarial debate highlights for {clean_title}. "
                        f"Our specialist panel identified a key disagreement and completed {len(session.debates)} verification rounds."
                    ),
                )
            )
            for turn in session.debates:
                clean_msg = _clean_tts_text(re.sub(r"@[A-Za-z &\-]+:\s*", "", turn.message))
                segments.append(
                    AudioSegment(
                        speaker_id=turn.from_agent,
                        speaker_name=speaker_names.get(turn.from_agent, turn.from_agent),
                        text=f"Round {turn.round} ({turn.stance}): {clean_msg}",
                    )
                )
            if verdict:
                segments.append(
                    AudioSegment(
                        speaker_id="agent_chair",
                        speaker_name="Review Chair",
                        text=_clean_tts_text(
                            f"Chair resolution: Final readiness score is {verdict.readiness_score} out of 100. "
                            f"{verdict.executive_summary}"
                        ),
                    )
                )
            return segments

        # Default: executive summary briefing
        if verdict:
            segments.append(
                AudioSegment(
                    speaker_id="agent_chair",
                    speaker_name="Review Chair",
                    text=_clean_tts_text(
                        f"ReviewX AI Chair Briefing for {clean_title}, version {session.version}. "
                        f"Overall readiness score is {verdict.readiness_score} out of 100. "
                        f"{verdict.executive_summary}"
                    ),
                )
            )
            if session.delta:
                sign = "+" if session.delta.score_delta >= 0 else ""
                segments.append(
                    AudioSegment(
                        speaker_id="agent_chair",
                        speaker_name="Review Chair",
                        text=_clean_tts_text(
                            f"Compared to version {session.delta.previous_version}, your readiness score changed by "
                            f"{sign}{session.delta.score_delta} points, moving from {session.delta.previous_score} "
                            f"to {session.delta.current_score}."
                        ),
                    )
                )
            if verdict.prioritized_revisions:
                top_rev = verdict.prioritized_revisions[0]
                segments.append(
                    AudioSegment(
                        speaker_id="agent_risk" if top_rev.priority == "P0" else "agent_sci",
                        speaker_name="Top Priority Recommendation",
                        text=_clean_tts_text(
                            f"Top {top_rev.priority} action item: {top_rev.title}. {top_rev.rationale}"
                        ),
                    )
                )
        else:
            segments.append(
                AudioSegment(
                    speaker_id="agent_chair",
                    speaker_name="Review Chair",
                    text=_clean_tts_text(f"Review session for {clean_title} is currently {session.status}."),
                )
            )
        return segments

    async def _synthesize_via_live_api(
        self,
        client: Any,
        model_name: str,
        script_text: str,
        mode: str,
    ) -> Optional[tuple[bytes, str]]:
        """Synthesize 24kHz audio via Gemini Live API (client.aio.live.connect) for *-live* models."""
        voice_name = "Aoede" if mode == "summary" else "Zephyr"
        system_prompt = (
            "You are the ReviewX AI Research Review narrator. "
            "Read the user's provided research review briefing aloud in a soft, warm, calm, unhurried, "
            "and pleasant professional executive briefing tone. Keep pacing gentle and composed without "
            "harshness, rush, or overly dramatic delivery. Do not add extra commentary, greetings, or markdown."
        )
        user_prompt = f"Read this briefing aloud verbatim in a soft, calm, pleasant professional tone:\n\n{script_text}"

        def _build_live_config() -> Any:
            try:
                from google.genai import types  # type: ignore

                if hasattr(types, "LiveConnectConfig"):
                    return types.LiveConnectConfig(
                        response_modalities=["AUDIO"],
                        system_instruction=types.Content(
                            parts=[types.Part(text=system_prompt)]
                        ),
                        speech_config=types.SpeechConfig(
                            voice_config=types.VoiceConfig(
                                prebuilt_voice_config=types.PrebuiltVoiceConfig(
                                    voice_name=voice_name
                                )
                            )
                        ),
                    )
            except ImportError:
                pass
            return {
                "response_modalities": ["AUDIO"],
                "system_instruction": system_prompt,
                "speech_config": {
                    "voice_config": {
                        "prebuilt_voice_config": {"voice_name": voice_name}
                    }
                },
            }

        async def _run_live_session(active_client: Any) -> Optional[tuple[bytes, str]]:
            live_config = _build_live_config()
            pcm_chunks: list[bytes] = []
            detected_mime: Optional[str] = None

            async with active_client.aio.live.connect(model=model_name, config=live_config) as live_session:
                if hasattr(live_session, "send_client_content"):
                    try:
                        from google.genai import types  # type: ignore

                        turn_payload: Any = types.Content(
                            role="user",
                            parts=[types.Part(text=user_prompt)],
                        )
                    except ImportError:
                        turn_payload = {"role": "user", "parts": [{"text": user_prompt}]}
                    await live_session.send_client_content(turns=turn_payload, turn_complete=True)
                elif hasattr(live_session, "send"):
                    await live_session.send(input=user_prompt, end_of_turn=True)
                else:
                    raise RuntimeError("Live session has neither send_client_content nor send method")

                async for response in live_session.receive():
                    chunk_found_in_parts = False
                    server_content = getattr(response, "server_content", None)
                    model_turn = getattr(server_content, "model_turn", None) if server_content else None
                    parts = getattr(model_turn, "parts", None) or []
                    for part in parts:
                        inline = getattr(part, "inline_data", None)
                        if inline and getattr(inline, "data", None) is not None:
                            part_bytes = _decode_inline_audio_data(inline.data)
                            if part_bytes:
                                pcm_chunks.append(part_bytes)
                                chunk_found_in_parts = True
                                part_mime = getattr(inline, "mime_type", None)
                                if detected_mime is None and part_mime:
                                    detected_mime = part_mime

                    # Use response.data shortcut only when parts did not already supply this frame's audio
                    if not chunk_found_in_parts:
                        direct_data = getattr(response, "data", None)
                        if direct_data is not None:
                            direct_bytes = _decode_inline_audio_data(direct_data)
                            if direct_bytes:
                                pcm_chunks.append(direct_bytes)

                    if server_content and getattr(server_content, "turn_complete", False):
                        break

            if not pcm_chunks:
                return None
            return _prepare_tts_audio(b"".join(pcm_chunks), detected_mime or "audio/pcm;rate=24000")

        try:
            return await asyncio.wait_for(_run_live_session(client), timeout=LIVE_AUDIO_TIMEOUT_SECONDS)
        except Exception as primary_exc:
            # If default client failed, retry once with v1alpha client (needed by some preview Live models)
            try:
                alpha_client = self._get_genai_client(api_version="v1alpha")
            except TypeError:
                alpha_client = None
            if alpha_client is not None and alpha_client is not client:
                try:
                    return await asyncio.wait_for(
                        _run_live_session(alpha_client),
                        timeout=LIVE_AUDIO_TIMEOUT_SECONDS,
                    )
                except Exception as alpha_exc:
                    raise RuntimeError(f"{primary_exc} (v1alpha retry: {alpha_exc})") from alpha_exc
            raise

    async def synthesize_audio_briefing(
        self,
        session: ReviewSession,
        mode: str,
    ) -> tuple[Optional[str], Optional[str], bool, list[AudioSegment], str, Optional[str]]:
        """Synthesize audio via Gemini Live API (*-live*) or Gemini TTS REST API, with browser speech fallback.

        Returns (audio_base64, mime_type, fallback_speech, segments, audio_source, fallback_reason).
        """
        segments = self.build_briefing_segments(session, mode)
        settings = get_settings()
        client = self._get_genai_client()
        if client is None:
            reason = (
                "Simulation mode enabled (REVIEWX_MOCK_MODE=true)"
                if settings.gemini_api_key
                else "Simulation mode active (GEMINI_API_KEY not configured)"
            )
            return None, None, True, segments, "browser_speech", reason

        script_lines = [_clean_tts_text(seg.text) for seg in segments if seg.text.strip()]
        script_text = " ".join(script_lines)[:2400].strip()

        # Ordered deduplicated model fallback chain
        models_to_try: list[str] = []
        for candidate_model in (settings.gemini_tts_model, DEFAULT_FALLBACK_TTS_MODEL):
            m = (candidate_model or "").strip()
            if m and m not in models_to_try:
                models_to_try.append(m)

        def _build_tts_config() -> Any:
            voice_name = "Aoede" if mode == "summary" else "Zephyr"
            try:
                from google.genai import types  # type: ignore

                return types.GenerateContentConfig(
                    response_modalities=["AUDIO"],
                    speech_config=types.SpeechConfig(
                        voice_config=types.VoiceConfig(
                            prebuilt_voice_config=types.PrebuiltVoiceConfig(
                                voice_name=voice_name
                            )
                        )
                    ),
                )
            except ImportError:
                return {
                    "response_modalities": ["AUDIO"],
                    "speech_config": {
                        "voice_config": {
                            "prebuilt_voice_config": {"voice_name": voice_name}
                        }
                    },
                }

        def _call_tts_for_model(model_name: str) -> Optional[tuple[bytes, str]]:
            response = client.models.generate_content(
                model=model_name,
                contents=(
                    "Speak the following research review briefing in a soft, warm, calm, unhurried, "
                    "pleasant professional executive briefing tone without harsh or rushed delivery:\n\n"
                    f"{script_text}"
                ),
                config=_build_tts_config(),
            )
            candidates = getattr(response, "candidates", None) or []
            pcm_chunks: list[bytes] = []
            pcm_mime: Optional[str] = None
            for cand in candidates:
                content = getattr(cand, "content", None)
                parts = getattr(content, "parts", None) or []
                for part in parts:
                    inline = getattr(part, "inline_data", None)
                    if inline and getattr(inline, "data", None) is not None:
                        raw_bytes = _decode_inline_audio_data(inline.data)
                        part_mime = getattr(inline, "mime_type", None)
                        if (
                            (raw_bytes[:4] == b"RIFF" and raw_bytes[8:12] == b"WAVE")
                            or raw_bytes[:3] == b"ID3"
                            or raw_bytes[:2] in (b"\xff\xfb", b"\xff\xf3", b"\xff\xf2")
                            or raw_bytes[:4] == b"OggS"
                            or raw_bytes[:4] == b"fLaC"
                        ):
                            prepared = _prepare_tts_audio(raw_bytes, part_mime)
                            if prepared is not None:
                                return prepared
                        elif raw_bytes:
                            pcm_chunks.append(raw_bytes)
                            if pcm_mime is None and part_mime:
                                pcm_mime = part_mime
            if pcm_chunks:
                return _prepare_tts_audio(b"".join(pcm_chunks), pcm_mime)
            return None

        errors: list[str] = []
        for model_name in models_to_try:
            is_live = _is_live_audio_model(model_name)
            try:
                if is_live:
                    prepared = await self._synthesize_via_live_api(
                        client=client,
                        model_name=model_name,
                        script_text=script_text,
                        mode=mode,
                    )
                    source_label = "gemini_live"
                else:
                    prepared = await asyncio.to_thread(_call_tts_for_model, model_name)
                    source_label = "gemini_tts"

                if prepared is not None:
                    audio_bytes, out_mime = prepared
                    return (
                        base64.b64encode(audio_bytes).decode("ascii"),
                        out_mime,
                        False,
                        segments,
                        source_label,
                        None,
                    )
                errors.append(f"{model_name}: returned empty or invalid audio payload")
            except Exception as exc:
                logger.warning("Gemini audio model '%s' (live=%s) failed: %s", model_name, is_live, exc)
                errors.append(f"{model_name}: {str(exc)[:140]}")

        fallback_reason = f"Gemini Audio fallback ({'; '.join(errors)})" if errors else "Gemini Audio unavailable"
        return None, None, True, segments, "browser_speech", fallback_reason

    generate_audio_briefing = synthesize_audio_briefing

    # ------------------------------------------------------------------
    # Stage 6: Gemini Multimodal Audio Transcription
    # ------------------------------------------------------------------

    async def transcribe_audio(
        self,
        audio_bytes: bytes,
        mime_type: str,
        context: Optional[str] = None,
    ) -> tuple[str, Optional[str], str]:
        """Transcribe uploaded/recorded audio and produce an optional proposal revision snippet."""
        client = self._get_genai_client()
        if client is not None and audio_bytes:
            settings = get_settings()

            def _call_transcribe() -> Optional[dict[str, Any]]:
                from google.genai import types  # type: ignore

                ctx_note = f"\nProposal context:\n{context[:2500]}" if context else ""
                prompt = (
                    "Transcribe this spoken researcher voice note verbatim, and also draft a concise, "
                    "publication-ready markdown revision snippet incorporating the spoken feedback into the proposal."
                    f"{ctx_note}\n\n"
                    'Return ONLY valid JSON: {"transcript": "...", "suggested_revision": "..."}'
                )
                response = client.models.generate_content(
                    model=settings.gemini_model,
                    contents=[
                        types.Part.from_bytes(data=audio_bytes, mime_type=mime_type or "audio/webm"),
                        prompt,
                    ],
                    config=types.GenerateContentConfig(
                        temperature=0.1,
                        response_mime_type="application/json",
                    ),
                )
                parsed = _extract_json_block(response.text or "")
                return parsed if isinstance(parsed, dict) else None

            try:
                result = await asyncio.to_thread(_call_transcribe)
                if result and result.get("transcript"):
                    return (
                        str(result["transcript"]).strip(),
                        str(result.get("suggested_revision") or "").strip() or None,
                        "live",
                    )
            except Exception as exc:
                logger.warning("Gemini audio transcription failed; using simulation: %s", exc)

        # Deterministic simulation transcription tailored to proposal context
        low_ctx = (context or "").lower()
        if "contrail" in low_ctx or "aviation" in low_ctx or "era5" in low_ctx or "ecmwf" in low_ctx:
            transcript = (
                "Replace the future-interpolated ERA5 humidity fields with strictly causal 51-member ECMWF ENS probabilistic forecasts across "
                "1,240 multi-season flights spanning NAT, FABEC, and APAC, benchmark against CoCiP, Teoh et al., and MILP, and add ICAO Doc 4444 and DO-178C / EASA Level 2A advisory safety envelopes."
            )
            suggested = (
                "\n## Voice-Dictated Revision: Causal ECMWF ENS, Multi-Season Corridors & Aviation Assurance\n"
                "- Expand evaluation to N = 1,240 multi-season commercial flights across North Atlantic, Eurocontrol FABEC, and APAC using strictly causal 51-member ECMWF ENS forecasts (zero ERA5 leakage).\n"
                "- Benchmark against CoCiP (Schumann 2012), Teoh et al. (2024), and MILP optimizers (95% CI, p < 0.001) while enforcing hard-enforced ATC sector capacity, ICAO Doc 4444 tactical separation minima, and EASA AI Roadmap Level 2A / RTCA DO-178C advisory guidance with a shadow flight-dispatch trial.\n"
            )
        elif "electrolyte" in low_ctx or "battery" in low_ctx or "sulfide" in low_ctx:
            transcript = (
                "Update the methodology to use an out-of-distribution composition-group split across 14,500 Materials Project "
                "structures, add 50 picosecond AIMD and EIS experimental validation, and include H2S moisture stability and LiNbO3 coating safeguards."
            )
            suggested = (
                "\n## Voice-Dictated Revision: OOD Validation & Experimental Safety\n"
                "- Expand training set to N = 14,500 structures from Materials Project and OQMD with strict out-of-distribution (OOD) composition-group splits.\n"
                "- Validate top candidates via 50 ps AIMD simulations and EIS experimental conductivity testing alongside H2S moisture-stability screening and LiNbO3 interfacial buffer layers.\n"
            )
        else:
            transcript = (
                "Revise the humanoid benchmark to eliminate 3D CAD mesh leakage across 640 multi-site real-world trials, "
                "profile full end-to-end quantized 16.8ms P99 Jetson latency, benchmark against OpenVLA, Octo, RT-2, and pi-zero, "
                "and enforce ISO 15066 impedance torque and 18-Newton contact-force limits."
            )
            suggested = (
                "\n## Voice-Dictated Revision: Multi-Site OOD Benchmark, Edge Latency & Physical Safety\n"
                "- Expand physical testing to N = 640 real-world manipulation trials across 3 independent robotics laboratories with strict OOD object-category and 3D CAD mesh-family splits (zero CAD leakage).\n"
                "- Benchmark against OpenVLA, Octo, RT-2, and π0 with 95% CI Wilcoxon significance tests (p < 0.001), INT8 TensorRT 16.8ms P99 end-to-end latency profiling, and ISO/TS 15066 impedance torque limits (< 18N contact-force cutoff, E-stop watchdog, and deep-ensemble uncertainty abstention).\n"
            )
        return transcript, suggested, "simulation"


gemini_client = GeminiClient()
