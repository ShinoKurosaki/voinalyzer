"""Acoustic separation & end-to-end pipeline verification tests for Voinalyzer."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest
import soundfile as sf

from voinalyzer.models import TargetProfile
from voinalyzer.pipeline import analyze_audio, compare_reports
from voinalyzer.synth_fixtures import generate_synthetic_suite


@pytest.fixture(scope="module")
def synth_suite(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Path]:
    out = tmp_path_factory.mktemp("voinalyzer_fixtures")
    return generate_synthetic_suite(out)


def test_feminine_vs_masculine_acoustic_separation(synth_suite: dict[str, Path]) -> None:
    rep_fem = analyze_audio(synth_suite["fem_balanced"], target_profile=TargetProfile.MTF)
    rep_masc = analyze_audio(synth_suite["masc_balanced"], target_profile=TargetProfile.FTM)

    # Pitch separation
    assert rep_fem.pitch.f0_median_hz is not None and rep_masc.pitch.f0_median_hz is not None
    assert rep_fem.pitch.f0_median_hz > 190.0
    assert rep_masc.pitch.f0_median_hz < 140.0

    # Vocal Tract Length / Resonance separation
    assert rep_fem.resonance.apparent_vtl_cm is not None
    assert rep_masc.resonance.apparent_vtl_cm is not None
    assert rep_fem.resonance.apparent_vtl_cm < rep_masc.resonance.apparent_vtl_cm - 1.5
    assert (rep_fem.resonance.size_index_0_100 or 0) > (rep_masc.resonance.size_index_0_100 or 100) + 25.0

    # Vocal Weight separation (feminine lighter than masculine)
    assert rep_fem.weight.weight_index_0_100 is not None
    assert rep_masc.weight.weight_index_0_100 is not None
    assert rep_fem.weight.weight_index_0_100 < rep_masc.weight.weight_index_0_100 - 15.0

    # Fricative COG separation
    assert rep_fem.style_prosody.fricative_cog_hz is not None
    assert rep_masc.style_prosody.fricative_cog_hz is not None
    assert rep_fem.style_prosody.fricative_cog_hz > rep_masc.style_prosody.fricative_cog_hz + 1200.0

    # Both balanced fixtures must land in their respective balanced quadrants
    assert rep_fem.fullness.quadrant == "balanced_bright"
    assert rep_masc.fullness.quadrant == "balanced_dark"

    # Per-metric dynamic interpretations should be populated across all 3 sections
    expected_keys = {
        "pitch",
        "resonance",
        "weight",
        "fullness",
        "fricative_cog",
        "vsa",
        "onset",
        "macro_intonation",
        "final_slope_corr",
        "fry_nasality",
        "rhythm",
        "drift",
        "perturbation_roughness",
        "risk_mpt",
    }
    assert expected_keys.issubset(rep_fem.diagnostics.metric_interpretations.keys())
    assert all(len(rep_fem.diagnostics.metric_interpretations[k]) > 5 for k in expected_keys)
    assert len(rep_fem.diagnostics.training_plan) >= 1
    assert all(len(ex.steps) >= 2 for ex in rep_fem.diagnostics.training_plan)

    # Phase 3 advanced acoustics & perceptual impression checks
    assert rep_fem.advanced.b1_median_hz is not None
    assert rep_fem.advanced.sharpness_acum is not None
    assert rep_masc.advanced.sharpness_acum is not None
    assert rep_fem.advanced.sharpness_acum > rep_masc.advanced.sharpness_acum
    assert rep_fem.perceptual.overall_feminine_tendency_0_100 is not None
    assert rep_masc.perceptual.overall_feminine_tendency_0_100 is not None
    assert (
        rep_fem.perceptual.overall_feminine_tendency_0_100
        > rep_masc.perceptual.overall_feminine_tendency_0_100 + 30.0
    )
    assert "iaif_glottal" in rep_fem.diagnostics.metric_interpretations
    assert "psychoacoustics" in rep_fem.diagnostics.metric_interpretations
    assert len(rep_fem.diagnostics.advanced_details) == 5
    assert all(
        "None" not in d.diagnosis_zh and "None" not in d.tuning_tip_zh
        for d in rep_fem.diagnostics.advanced_details
    )


def test_overfull_vs_underfull_fullness_detection(synth_suite: dict[str, Path]) -> None:
    rep_over = analyze_audio(synth_suite["overfull_buzzy"], target_profile=TargetProfile.MTF)
    rep_under = analyze_audio(synth_suite["underfull_hollow"], target_profile=TargetProfile.FTM)

    assert rep_over.fullness.balance_gap is not None
    assert rep_under.fullness.balance_gap is not None
    # Overfull should have clearly positive balance gap, underfull clearly negative
    assert rep_over.fullness.balance_gap > 10.0
    assert rep_under.fullness.balance_gap < -10.0
    assert rep_over.fullness.quadrant == "overfull_buzzy"
    assert rep_under.fullness.quadrant in ("underfull_hollow", "breathy_weak")


def test_narrowband_quality_gating(tmp_path: Path) -> None:
    sr = 8000
    t = np.arange(sr * 3, dtype=np.float32) / sr
    y = 0.5 * np.sin(2 * np.pi * 180.0 * t) + 0.25 * np.sin(2 * np.pi * 360.0 * t)
    wav_path = tmp_path / "phone_8k.wav"
    sf.write(str(wav_path), y, sr)

    rep = analyze_audio(wav_path, target_profile=TargetProfile.MTF)
    assert rep.quality.original_sample_rate_hz == 8000
    assert "fricative_cog_hz" in rep.quality.low_confidence_metrics
    assert rep.quality.status in ("warn", "poor")


def test_custom_reference_and_compare(synth_suite: dict[str, Path]) -> None:
    rep_self = analyze_audio(
        synth_suite["fem_balanced"],
        reference_audio_path=synth_suite["fem_balanced"],
    )
    assert rep_self.target_ranges.profile == TargetProfile.CUSTOM
    assert (rep_self.diagnostics.pillar_scores["pitch"] or 0) >= 95.0
    assert (rep_self.diagnostics.pillar_scores["resonance"] or 0) >= 95.0

    rep_masc = analyze_audio(synth_suite["masc_balanced"], target_profile=TargetProfile.MTF)
    diff = compare_reports(rep_masc, rep_self)
    f0_row = next(m for m in diff["metrics"] if "F0" in m["name"])
    assert f0_row["delta"] is not None and f0_row["delta"] > 70.0


def test_edge_cases_silence_short_and_no_none_strings(tmp_path: Path) -> None:
    # 1. Too-short audio (<0.3s) raises clean ValueError instead of PraatError
    tiny_wav = tmp_path / "tiny.wav"
    sf.write(str(tiny_wav), np.zeros(2205, dtype=np.float32), 44100)
    with pytest.raises(ValueError, match="时长过短"):
        analyze_audio(tiny_wav)

    # 2. Pure silence 2s completes cleanly with valid JSON and no "None" in Chinese text
    sil_wav = tmp_path / "silence.wav"
    sf.write(str(sil_wav), np.zeros(44100 * 2, dtype=np.float32), 44100)
    rep_sil = analyze_audio(sil_wav)
    js = rep_sil.model_dump_json()
    assert "NaN" not in js and "Infinity" not in js
    assert rep_sil.quality.status == "poor"
    assert "None" not in rep_sil.diagnostics.summary_zh
    assert all("None" not in v for v in rep_sil.diagnostics.metric_interpretations.values())
    assert all("None" not in ex.target_issue for ex in rep_sil.diagnostics.training_plan)
    assert all(
        "None" not in d.diagnosis_zh and "None" not in d.tuning_tip_zh and "None" not in d.measured_summary
        for d in rep_sil.diagnostics.advanced_details
    )

    # 3. Stereo 96 kHz clipped audio completes cleanly and flags clipping
    sr = 96000
    t = np.arange(sr * 1, dtype=np.float32) / sr
    mono = np.clip(np.sin(2 * np.pi * 200.0 * t) * 4.0, -1.0, 1.0).astype(np.float32)
    stereo_wav = tmp_path / "stereo_clipped_96k.wav"
    sf.write(str(stereo_wav), np.column_stack([mono, mono]), sr)
    rep_clip = analyze_audio(stereo_wav)
    assert rep_clip.quality.clipping_ratio > 0.01
    assert rep_clip.quality.status == "poor"
