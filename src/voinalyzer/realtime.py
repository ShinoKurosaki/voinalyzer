"""Low-latency real-time acoustic frame analyzer for Live Monitor WebSocket streaming."""

from __future__ import annotations

from typing import Any, Dict, Optional

import numpy as np
import parselmouth

from .core_acoustics import _correct_h1_h2_for_f1, _extract_physical_formants_at_time
from .models import DEFAULT_TARGET_RANGES, TargetProfile, TargetRanges


def _clamp(val: float, lo: float = 0.0, hi: float = 100.0) -> float:
    return float(max(lo, min(hi, val)))


def analyze_live_chunk(
    samples: np.ndarray,
    sr: int,
    target: Optional[TargetRanges] = None,
) -> Dict[str, Any]:
    """Analyze a short mono float32 PCM window (~120-200 ms) in < 15 ms CPU time.

    Returns real-time pitch (F0), apparent VTL / Size (0-100), Weight (0-100),
    Fullness quadrant, RMS dB, and clipping flag.
    """
    target = target or DEFAULT_TARGET_RANGES[TargetProfile.MTF]
    y = np.asarray(samples, dtype=np.float32)
    if y.size < 256:
        return {"voiced": False, "rms_db": -80.0, "clipping": False}

    # Decimate ultra-high interface sample rates (> 48 kHz) cleanly for fast, stable DSP
    eff_sr = float(sr)
    if sr > 48000:
        decim = max(1, int(round(sr / 48000.0)))
        y = y[::decim]
        eff_sr = sr / float(decim)

    y = y - float(np.mean(y))
    rms = float(np.sqrt(np.mean(y * y) + 1e-12))
    rms_db = float(20.0 * np.log10(rms + 1e-12))
    clipping = bool(np.max(np.abs(y)) >= 0.985)

    # Silence gate
    if rms_db < -46.0:
        return {
            "voiced": False,
            "rms_db": round(rms_db, 1),
            "clipping": clipping,
            "f0_hz": None,
            "vtl_cm": None,
            "size_score": None,
            "weight_score": None,
            "quadrant": None,
        }

    dur_sec = len(y) / eff_sr
    # Praat autocorrelation requires duration >= 3 / pitch_floor
    safe_pitch_floor = max(65.0, min(180.0, 3.3 / max(dur_sec, 0.01)))
    if safe_pitch_floor >= 220.0:
        return {
            "voiced": False,
            "rms_db": round(rms_db, 1),
            "clipping": clipping,
            "f0_hz": None,
            "vtl_cm": None,
            "size_score": None,
            "weight_score": None,
            "quadrant": None,
        }

    try:
        sound = parselmouth.Sound(y.astype(np.float64), sampling_frequency=eff_sr)
        pitch_obj = sound.to_pitch(
            time_step=0.015, pitch_floor=safe_pitch_floor, pitch_ceiling=520.0
        )
        f0_vals = pitch_obj.selected_array["frequency"]
        voiced_f0 = f0_vals[f0_vals > 60.0]
    except Exception:
        return {
            "voiced": False,
            "rms_db": round(rms_db, 1),
            "clipping": clipping,
            "f0_hz": None,
            "vtl_cm": None,
            "size_score": None,
            "weight_score": None,
            "quadrant": None,
        }

    if voiced_f0.size < 1:
        return {
            "voiced": False,
            "rms_db": round(rms_db, 1),
            "clipping": clipping,
            "f0_hz": None,
            "vtl_cm": None,
            "size_score": None,
            "weight_score": None,
            "quadrant": None,
        }

    f0_med = float(np.median(voiced_f0))
    max_formant = 5000.0 if f0_med < 145.0 else (5500.0 if f0_med < 200.0 else 5800.0)
    max_formant = min(max_formant, eff_sr * 0.47)

    f1 = f2 = f3 = f4 = b1 = np.nan
    try:
        formant_obj = sound.to_formant_burg(
            time_step=0.02,
            max_number_of_formants=5.0,
            maximum_formant=max_formant,
            window_length=min(0.025, dur_sec * 0.45),
            pre_emphasis_from=50.0,
        )
        mid_t = float(dur_sec * 0.5)
        f1, f2, f3, f4, b1 = _extract_physical_formants_at_time(formant_obj, mid_t)
    except Exception:
        pass

    c_cm_s = 35000.0
    vtl_parts = []
    if np.isfinite(f3) and 1700.0 < f3 < 4200.0:
        vtl_parts.append((0.45, 5.0 * c_cm_s / (4.0 * float(f3))))
    if np.isfinite(f4) and 2700.0 < f4 < 5400.0:
        vtl_parts.append((0.55, 7.0 * c_cm_s / (4.0 * float(f4))))

    if vtl_parts:
        vtl_cm = float(sum(w * v for w, v in vtl_parts) / sum(w for w, _ in vtl_parts))
        size_score = _clamp((19.2 - vtl_cm) / (19.2 - 12.8) * 100.0)
    else:
        vtl_cm = None
        size_score = None

    # Fast FFT H1-H2 + Alpha Ratio for live Vocal Weight
    win = np.hanning(len(y))
    nfft = 1
    while nfft < len(y) * 2:
        nfft *= 2
    spec = np.abs(np.fft.rfft(y * win, n=nfft))
    freqs = np.fft.rfftfreq(nfft, d=1.0 / eff_sr)
    spec_db = 20.0 * np.log10(spec + 1e-12)
    power = spec * spec

    h1_m = (freqs >= f0_med * 0.85) & (freqs <= f0_med * 1.15)
    h2_m = (freqs >= 2.0 * f0_med * 0.85) & (freqs <= 2.0 * f0_med * 1.15)
    w_parts = []
    if np.any(h1_m) and np.any(h2_m):
        raw_h1_h2 = float(np.max(spec_db[h1_m]) - np.max(spec_db[h2_m]))
        h1_h2 = _correct_h1_h2_for_f1(
            raw_h1_h2,
            f0_med,
            float(f1) if np.isfinite(f1) else None,
            float(b1) if np.isfinite(b1) else None,
            eff_sr,
        )
        w_parts.append((0.60, _clamp((15.0 - h1_h2) / 14.0 * 100.0)))
    lo_m = (freqs >= 50.0) & (freqs < 1000.0)
    hi_m = (freqs >= 1000.0) & (freqs <= min(5000.0, eff_sr * 0.48))
    if np.any(lo_m) and np.any(hi_m):
        alpha = float(10.0 * np.log10((float(np.sum(power[hi_m])) + 1e-15) / (float(np.sum(power[lo_m])) + 1e-15)))
        w_parts.append((0.40, _clamp((alpha - (-24.0)) / 18.0 * 100.0)))

    weight_score = (
        float(sum(w * v for w, v in w_parts) / sum(w for w, _ in w_parts)) if w_parts else None
    )

    quadrant = None
    if size_score is not None and weight_score is not None:
        gap = weight_score - (84.0 - 0.64 * size_score)
        if gap > 18.0:
            quadrant = "overfull_buzzy"
        elif gap < -18.0:
            quadrant = "underfull_hollow"
        elif size_score >= 60.0:
            quadrant = "balanced_bright"
        elif size_score <= 40.0:
            quadrant = "balanced_dark"
        else:
            quadrant = "balanced_neutral"

    return {
        "voiced": True,
        "rms_db": round(rms_db, 1),
        "clipping": clipping,
        "f0_hz": round(f0_med, 1),
        "in_pitch_target": bool(target.f0_min_hz <= f0_med <= target.f0_max_hz),
        "f1_hz": round(float(f1), 1) if np.isfinite(f1) else None,
        "f2_hz": round(float(f2), 1) if np.isfinite(f2) else None,
        "vtl_cm": round(vtl_cm, 2) if vtl_cm is not None else None,
        "size_score": round(size_score, 1) if size_score is not None else None,
        "weight_score": round(weight_score, 1) if weight_score is not None else None,
        "quadrant": quadrant,
    }
