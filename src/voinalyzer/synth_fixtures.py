"""Physically grounded synthetic voice fixtures for automated regression & self-testing."""

from __future__ import annotations

from pathlib import Path
from typing import Dict, List, Tuple

import numpy as np
import soundfile as sf
from scipy.signal import butter, lfilter


def _resonator(x: np.ndarray, freq_hz: float, bw_hz: float, sr: int) -> np.ndarray:
    """Second-order all-pole formant resonator (Klatt-style)."""
    r = np.exp(-np.pi * bw_hz / sr)
    theta = 2.0 * np.pi * freq_hz / sr
    a = np.array([1.0, -2.0 * r * np.cos(theta), r * r], dtype=np.float64)
    b = np.array([1.0 - 2.0 * r * np.cos(theta) + r * r], dtype=np.float64)
    return lfilter(b, a, x)


def _synth_vowel_segment(
    duration_sec: float,
    sr: int,
    f0_base: float,
    f0_mod_st: float,
    formants: List[Tuple[float, float]],
    harmonic_rolloff_exp: float,
    breath_noise_level: float,
    attack_sec: float = 0.04,
    rng: np.random.Generator | None = None,
) -> np.ndarray:
    rng = rng or np.random.default_rng(42)
    n = int(duration_sec * sr)
    t = np.arange(n, dtype=np.float64) / sr

    # Smooth F0 contour (slow phrase-like modulation)
    f0_t = f0_base * (2.0 ** ((f0_mod_st * np.sin(2.0 * np.pi * 0.45 * t)) / 12.0))
    phase = 2.0 * np.pi * np.cumsum(f0_t) / sr

    # Additive glottal harmonic source with controllable spectral rolloff (controls Vocal Weight!)
    # harmonic_rolloff_exp: ~0.9 = heavy/bright buzz, ~1.55 = balanced, ~2.2 = very light/soft
    source = np.zeros(n, dtype=np.float64)
    max_k = int(min(45, (sr * 0.42) / max(f0_base, 60.0)))
    for k in range(1, max_k + 1):
        amp = 1.0 / (k ** harmonic_rolloff_exp)
        source += amp * np.sin(k * phase)

    if breath_noise_level > 0.0:
        noise = rng.standard_normal(n)
        b_hp, a_hp = butter(2, 1200.0 / (sr / 2.0), btype="high")
        source += breath_noise_level * lfilter(b_hp, a_hp, noise)

    # Cascade 4 formant resonators
    y = source
    for freq, bw in formants:
        if freq < sr * 0.45:
            y = _resonator(y, freq, bw, sr)

    # Envelope (controls Onset Attack Time!)
    env = np.ones(n, dtype=np.float64)
    atk_n = max(1, min(n // 3, int(attack_sec * sr)))
    rel_n = max(1, min(n // 4, int(0.05 * sr)))
    env[:atk_n] = np.linspace(0.0, 1.0, atk_n)
    env[-rel_n:] = np.linspace(1.0, 0.0, rel_n)
    y = y * env
    peak = float(np.max(np.abs(y)) + 1e-9)
    return (y / peak * 0.65).astype(np.float32)


def _synth_fricative(
    duration_sec: float,
    sr: int,
    center_lo: float,
    center_hi: float,
    rng: np.random.Generator,
) -> np.ndarray:
    n = int(duration_sec * sr)
    noise = rng.standard_normal(n)
    nyq = sr / 2.0
    b, a = butter(3, [center_lo / nyq, min(center_hi / nyq, 0.95)], btype="band")
    y = lfilter(b, a, noise)
    env = np.hanning(n)
    y = y * env
    y = y / (np.max(np.abs(y)) + 1e-9) * 0.22
    return y.astype(np.float32)


def generate_synthetic_suite(out_dir: str | Path, sr: int = 44100) -> Dict[str, Path]:
    """Generate 4 contrasting synthetic voice WAV files covering distinct Size/Weight profiles."""
    out_path = Path(out_dir)
    out_path.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(2026)

    # 3 vowel templates scaled by VTL factor (scale=1.0 ~ male 17.4cm, scale=1.22 ~ female 14.2cm)
    base_vowels = [
        [(680, 70), (1150, 95), (2420, 120), (3450, 160)],  # /a/
        [(310, 55), (2180, 100), (2750, 130), (3600, 165)],  # /i/
        [(360, 60), (820, 85), (2350, 120), (3400, 160)],  # /u/
    ]

    configs = {
        "fem_balanced": {
            "f0": 215.0,
            "f0_mod": 2.4,
            "scale": 1.22,
            "rolloff": 1.85,
            "breath": 0.06,
            "attack": 0.055,
            "fric": (5800.0, 9200.0),
        },
        "masc_balanced": {
            "f0": 115.0,
            "f0_mod": 1.0,
            "scale": 0.98,
            "rolloff": 0.95,
            "breath": 0.015,
            "attack": 0.016,
            "fric": (3400.0, 5600.0),
        },
        "overfull_buzzy": {
            "f0": 205.0,
            "f0_mod": 1.6,
            "scale": 1.21,
            "rolloff": 0.65,  # Heavy pressed harmonics with small vocal tract!
            "breath": 0.01,
            "attack": 0.014,
            "fric": (5500.0, 8500.0),
        },
        "underfull_hollow": {
            "f0": 135.0,
            "f0_mod": 1.2,
            "scale": 0.99,
            "rolloff": 2.35,  # Very light/soft harmonics with large vocal tract!
            "breath": 0.14,
            "attack": 0.065,
            "fric": (3600.0, 5800.0),
        },
    }

    paths: Dict[str, Path] = {}
    silence_short = np.zeros(int(0.22 * sr), dtype=np.float32)
    bg_noise_amp = 0.0008

    for name, cfg in configs.items():
        parts: List[np.ndarray] = [silence_short]
        for rep in range(2):
            for v_formants in base_vowels:
                scaled = [(f * cfg["scale"], bw) for f, bw in v_formants]
                parts.append(
                    _synth_fricative(0.14, sr, cfg["fric"][0], cfg["fric"][1], rng)
                )
                parts.append(
                    _synth_vowel_segment(
                        duration_sec=0.75,
                        sr=sr,
                        f0_base=cfg["f0"],
                        f0_mod_st=cfg["f0_mod"],
                        formants=scaled,
                        harmonic_rolloff_exp=cfg["rolloff"],
                        breath_noise_level=cfg["breath"],
                        attack_sec=cfg["attack"],
                        rng=rng,
                    )
                )
                parts.append(silence_short)
        wav = np.concatenate(parts)
        wav = wav + rng.standard_normal(len(wav)).astype(np.float32) * bg_noise_amp
        wav = np.clip(wav, -0.95, 0.95)
        file_path = out_path / f"{name}.wav"
        sf.write(str(file_path), wav, sr, subtype="PCM_16")
        paths[name] = file_path

    return paths
