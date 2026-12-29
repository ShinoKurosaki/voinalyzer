"""End-to-end local acoustic analysis pipeline and A/B report comparator."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional

from . import __version__
from .advanced_acoustics import analyze_advanced_acoustics
from .audio_io import load_audio
from .core_acoustics import analyze_core_acoustics
from .diagnostics import build_custom_target_from_report, generate_diagnostics
from .models import AnalysisReport, DEFAULT_TARGET_RANGES, TargetProfile, TargetRanges
from .perceptual import analyze_perceptual_impression
from .quality import evaluate_audio_quality
from .stability_health import analyze_stability_health
from .style_prosody import analyze_style_prosody
from .vad import detect_speech_segments


def analyze_audio(
    audio_path: str | Path,
    target_profile: TargetProfile = TargetProfile.MTF,
    custom_target: Optional[TargetRanges] = None,
    reference_audio_path: Optional[str | Path] = None,
) -> AnalysisReport:
    """Run the full local Voinalyzer evaluation pipeline on an audio file."""
    if custom_target is not None:
        target = custom_target
    elif reference_audio_path is not None:
        ref_report = analyze_audio(reference_audio_path, target_profile=TargetProfile.ANDROGYNOUS)
        target = build_custom_target_from_report(ref_report)
    else:
        target = DEFAULT_TARGET_RANGES[target_profile]

    audio = load_audio(audio_path)
    vad_res = detect_speech_segments(audio.samples, audio.sample_rate)
    quality = evaluate_audio_quality(audio, vad_res.segments)

    pitch, resonance, weight, fullness, cache = analyze_core_acoustics(
        audio.samples, audio.sample_rate, vad_res.segments, target
    )
    style = analyze_style_prosody(audio.samples, audio.sample_rate, vad_res.segments, cache)
    health = analyze_stability_health(audio.samples, audio.sample_rate, vad_res.segments, cache, weight)
    advanced = analyze_advanced_acoustics(
        audio.samples, audio.sample_rate, vad_res.segments, cache, resonance
    )
    perceptual = analyze_perceptual_impression(
        health, target, y=audio.samples, sr=audio.sample_rate
    )
    diagnostics = generate_diagnostics(
        target, quality, pitch, resonance, weight, fullness, style, health, advanced
    )

    return AnalysisReport(
        engine_version=__version__,
        analyzed_at=datetime.now(timezone.utc),
        audio_path=audio.source_path,
        vad_backend=vad_res.backend,
        target_ranges=target,
        quality=quality,
        pitch=pitch,
        resonance=resonance,
        weight=weight,
        fullness=fullness,
        style_prosody=style,
        stability_health=health,
        advanced=advanced,
        perceptual=perceptual,
        diagnostics=diagnostics,
    )


def _delta(a: Optional[float], b: Optional[float], digits: int = 2) -> Optional[float]:
    if a is None or b is None:
        return None
    return round(b - a, digits)


def compare_reports(before: AnalysisReport, after: AnalysisReport) -> Dict[str, Any]:
    """Compute structured deltas from `before` to `after` for progress tracking or ref comparison."""
    return {
        "before_path": before.audio_path,
        "after_path": after.audio_path,
        "target_label_zh": after.target_ranges.label_zh,
        "metrics": [
            {
                "name": "习惯音高 F0 中位数 (Hz)",
                "before": before.pitch.f0_median_hz,
                "after": after.pitch.f0_median_hz,
                "delta": _delta(before.pitch.f0_median_hz, after.pitch.f0_median_hz, 1),
            },
            {
                "name": "表观声道长度 VTL (cm)",
                "before": before.resonance.apparent_vtl_cm,
                "after": after.resonance.apparent_vtl_cm,
                "delta": _delta(before.resonance.apparent_vtl_cm, after.resonance.apparent_vtl_cm, 2),
            },
            {
                "name": "共鸣明亮度 Size (0-100)",
                "before": before.resonance.size_index_0_100,
                "after": after.resonance.size_index_0_100,
                "delta": _delta(before.resonance.size_index_0_100, after.resonance.size_index_0_100, 1),
            },
            {
                "name": "声带重量 Weight (0-100)",
                "before": before.weight.weight_index_0_100,
                "after": after.weight.weight_index_0_100,
                "delta": _delta(before.weight.weight_index_0_100, after.weight.weight_index_0_100, 1),
            },
            {
                "name": "气声指数 Breathiness (0-100)",
                "before": before.weight.breathiness_index_0_100,
                "after": after.weight.breathiness_index_0_100,
                "delta": _delta(
                    before.weight.breathiness_index_0_100, after.weight.breathiness_index_0_100, 1
                ),
            },
            {
                "name": "LTAS Alpha Ratio (dB)",
                "before": before.weight.ltas_alpha_ratio_db,
                "after": after.weight.ltas_alpha_ratio_db,
                "delta": _delta(
                    before.weight.ltas_alpha_ratio_db, after.weight.ltas_alpha_ratio_db, 2
                ),
            },
            {
                "name": "H1-H2 谐波差 (dB)",
                "before": before.weight.h1_h2_db,
                "after": after.weight.h1_h2_db,
                "delta": _delta(before.weight.h1_h2_db, after.weight.h1_h2_db, 2),
            },
            {
                "name": "谐噪比 HNR (dB)",
                "before": before.weight.hnr_db,
                "after": after.weight.hnr_db,
                "delta": _delta(before.weight.hnr_db, after.weight.hnr_db, 2),
            },
            {
                "name": "清擦音频谱重心 COG (Hz)",
                "before": before.style_prosody.fricative_cog_hz,
                "after": after.style_prosody.fricative_cog_hz,
                "delta": _delta(
                    before.style_prosody.fricative_cog_hz, after.style_prosody.fricative_cog_hz, 1
                ),
            },
            {
                "name": "宏观语调起伏 (半音 SD)",
                "before": before.style_prosody.macro_intonation_sd_st,
                "after": after.style_prosody.macro_intonation_sd_st,
                "delta": _delta(
                    before.style_prosody.macro_intonation_sd_st,
                    after.style_prosody.macro_intonation_sd_st,
                    2,
                ),
            },
        ],
        "fullness_before": before.fullness.quadrant_label_zh,
        "fullness_after": after.fullness.quadrant_label_zh,
        "strain_before": before.stability_health.strain_risk_level,
        "strain_after": after.stability_health.strain_risk_level,
    }
