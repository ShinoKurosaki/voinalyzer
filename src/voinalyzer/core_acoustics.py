"""Core acoustic metrics: Pitch (F0), Resonance (Formants/VTL), Weight, and Fullness Balance."""

from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional, Tuple

import numpy as np
import parselmouth
from parselmouth.praat import call
from scipy.signal import welch

from .models import FullnessBalance, PitchMetrics, ResonanceMetrics, TargetRanges, WeightMetrics


@dataclass
class CoreFrameCache:
    """Reusable frame-level acoustic arrays passed to downstream style/stability modules."""

    times: np.ndarray
    f0_hz: np.ndarray  # 0.0 when unvoiced
    speech_mask: np.ndarray
    voiced_mask: np.ndarray
    intensity_db: np.ndarray
    f1_hz: np.ndarray
    f2_hz: np.ndarray
    f3_hz: np.ndarray
    f4_hz: np.ndarray
    hnr_db: np.ndarray
    max_formant_ceiling_hz: float
    sound: parselmouth.Sound


def _clamp(val: float, lo: float = 0.0, hi: float = 100.0) -> float:
    return float(max(lo, min(hi, val)))


def _build_speech_mask(times: np.ndarray, segments: List[Tuple[float, float]]) -> np.ndarray:
    mask = np.zeros(len(times), dtype=bool)
    for s, e in segments:
        mask |= (times >= s) & (times <= e)
    return mask


def _two_pass_pitch(sound: parselmouth.Sound, time_step: float = 0.01) -> parselmouth.Pitch:
    """Hirst-style two-pass adaptive F0 tracking to reduce octave jumps and fry halving."""
    pitch_broad = sound.to_pitch(time_step=time_step, pitch_floor=60.0, pitch_ceiling=520.0)
    vals = pitch_broad.selected_array["frequency"]
    voiced = vals[vals > 0]
    if voiced.size < 5:
        return pitch_broad
    q1 = float(np.percentile(voiced, 25))
    q3 = float(np.percentile(voiced, 75))
    floor = max(55.0, min(140.0, 0.70 * q1))
    ceiling = min(560.0, max(260.0, 1.80 * q3))
    if ceiling <= floor + 40.0:
        return pitch_broad
    return sound.to_pitch(time_step=time_step, pitch_floor=floor, pitch_ceiling=ceiling)


def _correct_h1_h2_for_f1(
    raw_h1_h2: float,
    f0_hz: float,
    f1_hz: Optional[float],
    b1_hz: Optional[float],
    sr: float,
) -> float:
    """Iseli-Alwan (2007) F1 resonator correction for H1* - H2*.

    Removes the F1 resonance boost on H1 and H2 so high-F0 voices are not
    falsely scored as heavy vocal weight when H2 approaches F1 (e.g. /i/, /u/).
    """
    if f1_hz is None or not np.isfinite(f1_hz) or f1_hz <= 120.0:
        return raw_h1_h2
    bw = float(b1_hz) if (b1_hz is not None and np.isfinite(b1_hz)) else 90.0
    bw = max(45.0, min(260.0, bw))
    r = float(np.exp(-np.pi * bw / sr))
    theta = float(2.0 * np.pi * f1_hz / sr)

    def _gain_db(freq: float) -> float:
        omega = float(2.0 * np.pi * freq / sr)
        d1 = max(1e-12, 1.0 - 2.0 * r * float(np.cos(omega - theta)) + r * r)
        d2 = max(1e-12, 1.0 - 2.0 * r * float(np.cos(omega + theta)) + r * r)
        return float(-10.0 * np.log10(d1 * d2))

    gain_diff = max(-16.0, min(16.0, _gain_db(f0_hz) - _gain_db(2.0 * f0_hz)))
    return float(raw_h1_h2 - gain_diff)


def _extract_physical_formants_at_time(
    formant_obj: parselmouth.Formant,
    t: float,
) -> Tuple[float, float, float, float, float]:
    """Read Burg formant slots 1..5, reject broad spurious poles, and assign F1-F4 by physical band."""
    candidates: List[Tuple[float, float]] = []
    for slot in range(1, 6):
        f = formant_obj.get_value_at_time(slot, t)
        bw = formant_obj.get_bandwidth_at_time(slot, t)
        if not np.isfinite(f) or f < 140.0 or f > 5600.0:
            continue
        if np.isfinite(bw) and (bw > 950.0 or bw > f * 0.75):
            continue
        candidates.append((float(f), float(bw) if np.isfinite(bw) else 90.0))

    candidates.sort(key=lambda p: p[0])
    p1 = next(((f, bw) for f, bw in candidates if 160.0 <= f <= 1150.0), None)
    p2 = next(
        ((f, bw) for f, bw in candidates if 650.0 <= f <= 3150.0 and (p1 is None or f > p1[0] + 180.0)),
        None,
    )
    p3 = next(
        ((f, bw) for f, bw in candidates if 1750.0 <= f <= 4150.0 and (p2 is None or f > p2[0] + 250.0)),
        None,
    )
    p4 = next(
        ((f, bw) for f, bw in candidates if 2750.0 <= f <= 5350.0 and (p3 is None or f > p3[0] + 300.0)),
        None,
    )
    return (
        p1[0] if p1 else np.nan,
        p2[0] if p2 else np.nan,
        p3[0] if p3 else np.nan,
        p4[0] if p4 else np.nan,
        p1[1] if p1 else np.nan,
    )


def _compute_h1_h2_voiced(
    y: np.ndarray,
    sr: int,
    times: np.ndarray,
    f0_hz: np.ndarray,
    voiced_mask: np.ndarray,
    f1_hz: Optional[np.ndarray] = None,
    b1_hz: Optional[np.ndarray] = None,
) -> Optional[float]:
    """Estimate median formant-corrected H1* - H2* (dB) on steady voiced frames via zero-padded FFT."""
    idx_list = np.where(voiced_mask)[0]
    if idx_list.size < 3:
        return None

    # Sample up to 250 evenly spaced voiced frames for speed
    if idx_list.size > 250:
        idx_list = idx_list[np.linspace(0, idx_list.size - 1, 250, dtype=int)]

    win_sec = 0.040
    win_len = int(win_sec * sr)
    if win_len < 64:
        return None
    nfft = 1
    while nfft < win_len * 4:
        nfft *= 2
    window = np.hanning(win_len)
    freqs = np.fft.rfftfreq(nfft, d=1.0 / sr)
    half = win_len // 2
    n_samples = len(y)

    diffs: List[float] = []
    for idx in idx_list:
        f0 = float(f0_hz[idx])
        if f0 < 65.0 or f0 > 450.0:
            continue
        center = int(times[idx] * sr)
        if center - half < 0 or center + half > n_samples:
            continue
        frame = y[center - half : center - half + win_len] * window
        spec = np.abs(np.fft.rfft(frame, n=nfft))
        spec_db = 20.0 * np.log10(spec + 1e-12)

        h1_mask = (freqs >= f0 * 0.85) & (freqs <= f0 * 1.15)
        h2_mask = (freqs >= 2.0 * f0 * 0.85) & (freqs <= 2.0 * f0 * 1.15)
        if not np.any(h1_mask) or not np.any(h2_mask):
            continue
        h1_db = float(np.max(spec_db[h1_mask]))
        h2_db = float(np.max(spec_db[h2_mask]))
        f1_val = float(f1_hz[idx]) if (f1_hz is not None and np.isfinite(f1_hz[idx])) else None
        b1_val = float(b1_hz[idx]) if (b1_hz is not None and np.isfinite(b1_hz[idx])) else None
        diffs.append(_correct_h1_h2_for_f1(h1_db - h2_db, f0, f1_val, b1_val, float(sr)))

    return float(np.median(diffs)) if diffs else None


def _compute_ltas_and_tilt(
    y: np.ndarray,
    sr: int,
    times: np.ndarray,
    voiced_mask: np.ndarray,
    f0_med: Optional[float] = None,
) -> Tuple[Optional[float], Optional[float]]:
    """Compute LTAS Alpha Ratio (1-5kHz vs 50Hz-1kHz) and Spectral Tilt (dB/oct) on voiced audio."""
    voiced_indices = np.where(voiced_mask)[0]
    if voiced_indices.size < 5:
        return None, None

    hop = max(1, int(0.010 * sr))
    chunks = []
    n = len(y)
    for idx in voiced_indices:
        c = int(times[idx] * sr)
        s = max(0, c - hop // 2)
        e = min(n, c + hop // 2)
        if e > s:
            chunks.append(y[s:e])
    if not chunks:
        return None, None

    voiced_y = np.concatenate(chunks)
    nperseg = min(2048, len(voiced_y))
    if nperseg < 256:
        return None, None

    freqs, psd = welch(voiced_y, fs=sr, nperseg=nperseg)
    low_band = (freqs >= 50.0) & (freqs < 1000.0)
    high_band = (freqs >= 1000.0) & (freqs <= min(5000.0, sr * 0.48))

    alpha_ratio: Optional[float] = None
    if np.any(low_band) and np.any(high_band):
        e_low = float(np.trapezoid(psd[low_band], freqs[low_band]))
        e_high = float(np.trapezoid(psd[high_band], freqs[high_band]))
        alpha_ratio = float(10.0 * np.log10((e_high + 1e-18) / (e_low + 1e-18)))

    tilt_lo = max(120.0, float(f0_med) * 0.90) if f0_med is not None else 120.0
    tilt_band = (freqs >= tilt_lo) & (freqs <= min(4000.0, sr * 0.45))
    spectral_tilt: Optional[float] = None
    if np.sum(tilt_band) >= 10:
        log2_f = np.log2(freqs[tilt_band])
        psd_db = 10.0 * np.log10(psd[tilt_band] + 1e-18)
        slope, _ = np.polyfit(log2_f, psd_db, 1)
        spectral_tilt = float(slope)

    return alpha_ratio, spectral_tilt


def _compute_cpps(sound: parselmouth.Sound) -> Optional[float]:
    """Compute Smoothed Cepstral Peak Prominence (CPPS) via Praat PowerCepstrogram."""
    try:
        cepstrogram = call(sound, "To PowerCepstrogram", 60.0, 0.002, 5000.0, 50.0)
        cpps = call(
            cepstrogram,
            "Get CPPS",
            "yes",
            0.02,
            0.0005,
            60.0,
            330.0,
            0.05,
            "Parabolic",
            0.001,
            0.0,
            "Straight",
            "Robust",
        )
        if np.isfinite(cpps):
            return float(cpps)
    except Exception:
        pass
    return None


def _compute_fullness_balance(
    size_score: Optional[float],
    weight_score: Optional[float],
    breathiness_score: Optional[float],
    hnr_db: Optional[float],
) -> FullnessBalance:
    if size_score is None or weight_score is None:
        return FullnessBalance(
            quadrant="unknown",
            quadrant_label_zh="数据不足",
            size_score=size_score,
            weight_score=weight_score,
            balance_gap=None,
            explanation_zh="有效浊音片段过短，无法判断声道尺寸与声音重量的平衡关系。",
        )

    # Diagonal balance: realistic human Weight spans ~20-80 across Size 0-100
    expected_weight = 84.0 - 0.64 * size_score
    balance_gap = float(weight_score - expected_weight)

    if (breathiness_score is not None and breathiness_score >= 70.0) and (
        hnr_db is not None and hnr_db < 11.0
    ):
        return FullnessBalance(
            quadrant="breathy_weak",
            quadrant_label_zh="漏气偏虚 (Breathy / Weak)",
            size_score=round(size_score, 1),
            weight_score=round(weight_score, 1),
            balance_gap=round(balance_gap, 1),
            explanation_zh="声带闭合偏松、气声成分较高，声音听起来偏虚或发声效率偏低，建议在保持轻重量的同时微增声门闭合度。",
        )

    if balance_gap > 18.0:
        return FullnessBalance(
            quadrant="overfull_buzzy",
            quadrant_label_zh="过满 / 嗡嗡感 (Overfull / Buzzy)",
            size_score=round(size_score, 1),
            weight_score=round(weight_score, 1),
            balance_gap=round(balance_gap, 1),
            explanation_zh="声道共鸣空间相对偏小，但声带重量偏重，容易产生挤压感或“嗡嗡/卡通感”；建议减小发声力度或放松声带厚度。",
        )

    if balance_gap < -18.0:
        return FullnessBalance(
            quadrant="underfull_hollow",
            quadrant_label_zh="空洞 / 发虚 (Underfull / Hollow)",
            size_score=round(size_score, 1),
            weight_score=round(weight_score, 1),
            balance_gap=round(balance_gap, 1),
            explanation_zh="声道共鸣空间偏大，但声带重量偏轻，容易产生类似打哈欠的“空洞感”；可根据目标选择缩小共鸣空间或适度增加声带厚度。",
        )

    if size_score >= 60.0:
        return FullnessBalance(
            quadrant="balanced_bright",
            quadrant_label_zh="明亮平衡 (Balanced Bright)",
            size_score=round(size_score, 1),
            weight_score=round(weight_score, 1),
            balance_gap=round(balance_gap, 1),
            explanation_zh="小巧明亮的共鸣与轻盈的声带重量匹配良好，整体饱满自然，接近典型女性平衡区间。",
        )
    if size_score <= 40.0:
        return FullnessBalance(
            quadrant="balanced_dark",
            quadrant_label_zh="浑厚平衡 (Balanced Dark)",
            size_score=round(size_score, 1),
            weight_score=round(weight_score, 1),
            balance_gap=round(balance_gap, 1),
            explanation_zh="宽阔浑厚的共鸣与扎实的声带重量匹配良好，整体自然沉稳，接近典型男性平衡区间。",
        )
    return FullnessBalance(
        quadrant="balanced_neutral",
        quadrant_label_zh="中性平衡 (Balanced Neutral)",
        size_score=round(size_score, 1),
        weight_score=round(weight_score, 1),
        balance_gap=round(balance_gap, 1),
        explanation_zh="声道尺寸与声带重量处于协调的中性区间，听感自然且无明显挤压或空洞失衡。",
    )


def analyze_core_acoustics(
    y: np.ndarray,
    sr: int,
    speech_segments: List[Tuple[float, float]],
    target: TargetRanges,
) -> Tuple[PitchMetrics, ResonanceMetrics, WeightMetrics, FullnessBalance, CoreFrameCache]:
    sound = parselmouth.Sound(y.astype(np.float64), sampling_frequency=float(sr))
    time_step = 0.01

    # 1. Two-pass Pitch
    pitch_obj = _two_pass_pitch(sound, time_step=time_step)
    times = pitch_obj.xs()
    f0_arr = pitch_obj.selected_array["frequency"].astype(np.float64)
    speech_mask = _build_speech_mask(times, speech_segments)
    voiced_mask = speech_mask & (f0_arr > 50.0)

    # Intensity aligned to pitch grid
    intensity_obj = sound.to_intensity(minimum_pitch=60.0, time_step=time_step)
    intensity_arr = np.array(
        [
            val if np.isfinite(val) else np.nan
            for val in (intensity_obj.get_value(float(t)) for t in times)
        ],
        dtype=np.float64,
    )

    voiced_f0 = f0_arr[voiced_mask]
    speech_frame_count = max(1, int(np.sum(speech_mask)))
    voiced_ratio = float(np.sum(voiced_mask) / speech_frame_count)

    if voiced_f0.size >= 3:
        f0_med = float(np.median(voiced_f0))
        f0_mean = float(np.mean(voiced_f0))
        f0_p10 = float(np.percentile(voiced_f0, 10))
        f0_p90 = float(np.percentile(voiced_f0, 90))
        f0_q25 = float(np.percentile(voiced_f0, 25))
        f0_q75 = float(np.percentile(voiced_f0, 75))
        f0_min = float(np.min(voiced_f0))
        f0_max = float(np.max(voiced_f0))
        f0_iqr_st = float(12.0 * np.log2(max(f0_q75, 1e-6) / max(f0_q25, 1e-6)))
        f0_range_st = float(12.0 * np.log2(max(f0_p90, 1e-6) / max(f0_p10, 1e-6)))
        in_target = (voiced_f0 >= target.f0_min_hz) & (voiced_f0 <= target.f0_max_hz)
        target_zone_ratio = float(np.mean(in_target))
    else:
        f0_med = f0_mean = f0_p10 = f0_p90 = f0_min = f0_max = None
        f0_iqr_st = f0_range_st = target_zone_ratio = None

    pitch_metrics = PitchMetrics(
        f0_median_hz=round(f0_med, 1) if f0_med is not None else None,
        f0_mean_hz=round(f0_mean, 1) if f0_mean is not None else None,
        f0_p10_hz=round(f0_p10, 1) if f0_p10 is not None else None,
        f0_p90_hz=round(f0_p90, 1) if f0_p90 is not None else None,
        f0_min_hz=round(f0_min, 1) if f0_min is not None else None,
        f0_max_hz=round(f0_max, 1) if f0_max is not None else None,
        f0_iqr_semitones=round(f0_iqr_st, 2) if f0_iqr_st is not None else None,
        f0_range_semitones=round(f0_range_st, 2) if f0_range_st is not None else None,
        voiced_ratio=round(voiced_ratio, 3),
        target_zone_ratio=round(target_zone_ratio, 3) if target_zone_ratio is not None else None,
    )

    # 2. Adaptive Formant Tracking (Burg)
    if f0_med is None:
        max_formant = 5500.0
    elif f0_med < 145.0:
        max_formant = 5000.0
    elif f0_med < 200.0:
        max_formant = 5500.0
    else:
        max_formant = 5800.0
    max_formant = min(max_formant, sr * 0.47)

    formant_obj = sound.to_formant_burg(
        time_step=time_step,
        max_number_of_formants=5.0,
        maximum_formant=max_formant,
        window_length=0.025,
        pre_emphasis_from=50.0,
    )

    n_t = len(times)
    f1_arr = np.full(n_t, np.nan, dtype=np.float64)
    f2_arr = np.full(n_t, np.nan, dtype=np.float64)
    f3_arr = np.full(n_t, np.nan, dtype=np.float64)
    f4_arr = np.full(n_t, np.nan, dtype=np.float64)
    b1_arr = np.full(n_t, np.nan, dtype=np.float64)

    for idx in np.where(voiced_mask)[0]:
        t = float(times[idx])
        v1, v2, v3, v4, b1 = _extract_physical_formants_at_time(formant_obj, t)
        f1_arr[idx] = v1
        f2_arr[idx] = v2
        f3_arr[idx] = v3
        f4_arr[idx] = v4
        b1_arr[idx] = b1

    def _safe_med(arr: np.ndarray) -> Optional[float]:
        valid = arr[np.isfinite(arr)]
        return float(np.median(valid)) if valid.size >= 3 else None

    f1_med = _safe_med(f1_arr)
    f2_med = _safe_med(f2_arr)
    f3_med = _safe_med(f3_arr)
    f4_med = _safe_med(f4_arr)

    formant_disp: Optional[float] = None
    if f1_med is not None and f4_med is not None:
        formant_disp = float((f4_med - f1_med) / 3.0)
    elif f1_med is not None and f3_med is not None:
        formant_disp = float((f3_med - f1_med) / 2.0)

    # Apparent Vocal Tract Length (cm) using c = 35000 cm/s at ~37°C; F3 & F4 are least vowel-sensitive
    vtl_estimates: List[Tuple[float, float]] = []
    c_cm_s = 35000.0
    if f3_med is not None:
        vtl_estimates.append((0.45, 5.0 * c_cm_s / (4.0 * f3_med)))
    if f4_med is not None:
        vtl_estimates.append((0.55, 7.0 * c_cm_s / (4.0 * f4_med)))

    if vtl_estimates:
        w_sum = sum(w for w, _ in vtl_estimates)
        vtl_cm = float(sum(w * v for w, v in vtl_estimates) / w_sum)
        # Map VTL ~19.2 cm -> 0 (very large/dark), ~12.8 cm -> 100 (very small/bright)
        size_score = _clamp((19.2 - vtl_cm) / (19.2 - 12.8) * 100.0)
    else:
        vtl_cm = None
        size_score = None

    resonance_metrics = ResonanceMetrics(
        f1_median_hz=round(f1_med, 1) if f1_med is not None else None,
        f2_median_hz=round(f2_med, 1) if f2_med is not None else None,
        f3_median_hz=round(f3_med, 1) if f3_med is not None else None,
        f4_median_hz=round(f4_med, 1) if f4_med is not None else None,
        formant_dispersion_hz=round(formant_disp, 1) if formant_disp is not None else None,
        apparent_vtl_cm=round(vtl_cm, 2) if vtl_cm is not None else None,
        max_formant_ceiling_hz=round(max_formant, 1),
        size_index_0_100=round(size_score, 1) if size_score is not None else None,
    )

    # 3. Vocal Weight & Breathiness (HNR, CPPS, H1-H2, LTAS Alpha Ratio, Spectral Tilt)
    harm_obj = sound.to_harmonicity_cc(time_step=time_step, minimum_pitch=60.0)
    hnr_arr = np.array(
        [
            val if (np.isfinite(val) and val > -100.0) else np.nan
            for val in (harm_obj.get_value(float(t)) for t in times)
        ],
        dtype=np.float64,
    )
    valid_hnr = hnr_arr[voiced_mask & np.isfinite(hnr_arr)]
    hnr_med = float(np.median(valid_hnr)) if valid_hnr.size >= 3 else None

    h1_h2 = _compute_h1_h2_voiced(y, sr, times, f0_arr, voiced_mask, f1_hz=f1_arr, b1_hz=b1_arr)
    alpha_ratio, spectral_tilt = _compute_ltas_and_tilt(y, sr, times, voiced_mask, f0_med=f0_med)
    cpps = _compute_cpps(sound)

    # Composite Weight Index (0=very light/thin, 100=very heavy/thick)
    weight_parts: List[Tuple[float, float]] = []
    if h1_h2 is not None:
        # Formant-corrected H1*-H2*: +15 dB (very light/breathy) -> 0; +1 dB (very heavy/pressed) -> 100
        w_h12 = _clamp((15.0 - h1_h2) / 14.0 * 100.0)
        weight_parts.append((0.50, w_h12))
    if spectral_tilt is not None:
        # Typical voiced tilt: -16 dB/oct (very light/soft) -> 0; -6 dB/oct (heavy/rich harmonics) -> 100
        w_tilt = _clamp((spectral_tilt - (-16.0)) / 10.0 * 100.0)
        weight_parts.append((0.30, w_tilt))
    if alpha_ratio is not None:
        # Typical Alpha Ratio (1-5kHz vs 50-1kHz): -24 dB (very soft/light) -> 0; -6 dB (hard harmonics) -> 100
        w_alpha = _clamp((alpha_ratio - (-24.0)) / 18.0 * 100.0)
        weight_parts.append((0.20, w_alpha))

    if weight_parts:
        weight_score = float(sum(w * v for w, v in weight_parts) / sum(w for w, _ in weight_parts))
    else:
        weight_score = None

    # Composite Breathiness Index (0=crisp closure, 100=very breathy/airy)
    breath_parts: List[Tuple[float, float]] = []
    if h1_h2 is not None:
        breath_parts.append((0.45, _clamp((h1_h2 - 2.5) / 14.0 * 100.0)))
    if hnr_med is not None:
        # HNR 22 dB -> 0 breathy, HNR 6 dB -> 100 breathy/noisy
        breath_parts.append((0.40, _clamp((22.0 - hnr_med) / 16.0 * 100.0)))
    if spectral_tilt is not None:
        breath_parts.append((0.15, _clamp(((-6.0) - spectral_tilt) / 10.0 * 100.0)))

    breathiness_score = (
        float(sum(w * v for w, v in breath_parts) / sum(w for w, _ in breath_parts))
        if breath_parts
        else None
    )

    weight_metrics = WeightMetrics(
        ltas_alpha_ratio_db=round(alpha_ratio, 2) if alpha_ratio is not None else None,
        spectral_tilt_db_per_oct=round(spectral_tilt, 2) if spectral_tilt is not None else None,
        h1_h2_db=round(h1_h2, 2) if h1_h2 is not None else None,
        cpps_db=round(cpps, 2) if cpps is not None else None,
        hnr_db=round(hnr_med, 2) if hnr_med is not None else None,
        weight_index_0_100=round(weight_score, 1) if weight_score is not None else None,
        breathiness_index_0_100=round(breathiness_score, 1) if breathiness_score is not None else None,
    )

    fullness = _compute_fullness_balance(size_score, weight_score, breathiness_score, hnr_med)

    cache = CoreFrameCache(
        times=times,
        f0_hz=f0_arr,
        speech_mask=speech_mask,
        voiced_mask=voiced_mask,
        intensity_db=intensity_arr,
        f1_hz=f1_arr,
        f2_hz=f2_arr,
        f3_hz=f3_arr,
        f4_hz=f4_arr,
        hnr_db=hnr_arr,
        max_formant_ceiling_hz=max_formant,
        sound=sound,
    )
    return pitch_metrics, resonance_metrics, weight_metrics, fullness, cache
