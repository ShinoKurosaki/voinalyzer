"""Style, articulation, and Mandarin-aware prosody metrics."""

from __future__ import annotations

from typing import List, Optional, Tuple

import numpy as np
from scipy.ndimage import gaussian_filter1d
from scipy.spatial import ConvexHull

from .core_acoustics import CoreFrameCache
from .models import StyleProsodyMetrics


def _fricative_cog(
    y: np.ndarray,
    sr: int,
    cache: CoreFrameCache,
) -> Tuple[Optional[float], float]:
    """Compute spectral Center of Gravity (COG) on unvoiced high-frequency fricative frames."""
    unvoiced_speech = cache.speech_mask & (~cache.voiced_mask)
    total_speech = max(1, int(np.sum(cache.speech_mask)))
    cand_indices = np.where(unvoiced_speech)[0]
    if cand_indices.size == 0:
        return None, 0.0

    win_len = max(64, int(0.025 * sr))
    half = win_len // 2
    window = np.hanning(win_len)
    freqs = np.fft.rfftfreq(win_len, d=1.0 / sr)
    high_mask = freqs >= 2500.0
    low_mask = (freqs >= 200.0) & (freqs < 2500.0)
    n = len(y)

    cogs: List[float] = []
    for idx in cand_indices:
        c = int(cache.times[idx] * sr)
        if c - half < 0 or c + half > n:
            continue
        frame = y[c - half : c - half + win_len]
        rms = float(np.sqrt(np.mean(frame * frame) + 1e-12))
        if rms < 0.004:
            continue
        zcr = float(np.mean(np.abs(np.diff(np.signbit(frame)))))
        if zcr < 0.14:
            continue
        mag = np.abs(np.fft.rfft(frame * window))
        power = mag * mag
        e_high = float(np.sum(power[high_mask]))
        e_low = float(np.sum(power[low_mask]))
        if e_high > e_low * 0.8 and e_high > 1e-10:
            cog = float(np.sum(freqs[high_mask] * power[high_mask]) / (e_high + 1e-12))
            cogs.append(cog)

    ratio = float(len(cogs) / total_speech)
    return (float(np.median(cogs)) if cogs else None), ratio


def _approx_vowel_space_area(cache: CoreFrameCache) -> Optional[float]:
    """Approximate Vowel Space Area (Hz^2) from 90%-trimmed convex hull of voiced (F1, F2)."""
    valid = cache.voiced_mask & np.isfinite(cache.f1_hz) & np.isfinite(cache.f2_hz)
    f1 = cache.f1_hz[valid]
    f2 = cache.f2_hz[valid]
    if f1.size < 15:
        return None

    # Trim extreme 5% outliers on both axes to avoid formant tracking glitches
    f1_lo, f1_hi = np.percentile(f1, [5, 95])
    f2_lo, f2_hi = np.percentile(f2, [5, 95])
    keep = (f1 >= f1_lo) & (f1 <= f1_hi) & (f2 >= f2_lo) & (f2 <= f2_hi)
    pts = np.column_stack([f1[keep], f2[keep]])
    if pts.shape[0] < 6:
        return None
    try:
        hull = ConvexHull(pts)
        # In 2D scipy ConvexHull, `.volume` is the polygon area
        return float(hull.volume)
    except Exception:
        return None


def _onset_attack_metrics(
    y: np.ndarray,
    sr: int,
    speech_segments: List[Tuple[float, float]],
) -> Tuple[Optional[float], Optional[float]]:
    """Measure envelope rise time (10% -> 90% of local onset peak) for hard vs soft glottal attack."""
    if not speech_segments:
        return None, None
    attacks_ms: List[float] = []
    n = len(y)
    win = max(1, int(0.005 * sr))  # 5ms smoothing
    kernel = np.ones(win, dtype=np.float64) / win

    for s, e in speech_segments:
        if e - s < 0.12:
            continue
        start_i = max(0, int(max(0.0, s - 0.02) * sr))
        end_i = min(n, int(min(e, s + 0.18) * sr))
        if end_i - start_i < win * 4:
            continue
        seg = np.abs(y[start_i:end_i].astype(np.float64))
        env = np.convolve(seg, kernel, mode="same")
        peak_idx = int(np.argmax(env))
        peak_val = float(env[peak_idx])
        if peak_val < 0.008 or peak_idx < 2:
            continue
        pre = env[: peak_idx + 1]
        idx_90 = int(np.argmax(pre >= 0.90 * peak_val))
        idx_10_candidates = np.where(pre[: idx_90 + 1] <= 0.15 * peak_val)[0]
        idx_10 = int(idx_10_candidates[-1]) if idx_10_candidates.size > 0 else 0
        attack_ms = max(1.0, (idx_90 - idx_10) / sr * 1000.0)
        attacks_ms.append(attack_ms)

    if not attacks_ms:
        return None, None
    med_ms = float(np.median(attacks_ms))
    hard_ratio = float(np.mean(np.asarray(attacks_ms) < 28.0))
    return med_ms, hard_ratio


def _mandarin_macro_prosody(
    cache: CoreFrameCache,
    speech_segments: List[Tuple[float, float]],
) -> Tuple[Optional[float], Optional[float], Optional[float]]:
    """Phrase-level F0 SD (smoothed to suppress single-syllable Mandarin tones), final slope, and F0-intensity corr."""
    voiced_f0 = cache.f0_hz[cache.voiced_mask]
    if voiced_f0.size < 10:
        return None, None, None

    f0_med = float(np.median(voiced_f0))
    # Convert voiced F0 to semitones relative to median
    st_arr = np.full(len(cache.times), np.nan, dtype=np.float64)
    st_arr[cache.voiced_mask] = 12.0 * np.log2(cache.f0_hz[cache.voiced_mask] / f0_med)

    # Interpolate short unvoiced consonant gaps (<= 22 frames = 220ms) within each speech segment
    macro_values: List[np.ndarray] = []
    final_slopes: List[float] = []
    dt = float(cache.times[1] - cache.times[0]) if len(cache.times) > 1 else 0.01

    for s, e in speech_segments:
        if e - s < 0.35:
            continue
        seg_idx = np.where((cache.times >= s) & (cache.times <= e))[0]
        if seg_idx.size < 15:
            continue
        seg_st = st_arr[seg_idx].copy()
        valid = np.isfinite(seg_st)
        if np.sum(valid) < 8:
            continue
        x = np.arange(seg_st.size, dtype=np.float64)
        interp = np.interp(x, x[valid], seg_st[valid])
        # Gaussian smoothing sigma=0.25s suppresses ~150-220ms Mandarin lexical tones, keeping phrase intonation
        sigma_frames = max(1.0, 0.25 / dt)
        smooth = gaussian_filter1d(interp, sigma=sigma_frames)
        macro_values.append(smooth[valid])

        # Phrase-final slope over last 0.30s of voiced portion
        if (e - s) >= 0.60:
            v_pos = np.where(valid)[0]
            tail_n = max(6, int(0.30 / dt))
            tail_idx = v_pos[v_pos >= (v_pos[-1] - tail_n)]
            if tail_idx.size >= 5:
                t_tail = tail_idx * dt
                slope, _ = np.polyfit(t_tail, smooth[tail_idx], 1)
                final_slopes.append(float(slope))

    macro_sd = (
        float(np.std(np.concatenate(macro_values)))
        if macro_values and sum(len(a) for a in macro_values) >= 10
        else None
    )
    final_slope = float(np.median(final_slopes)) if final_slopes else None

    # Pitch-intensity correlation (high positive corr -> loudness-coupled pitch; low -> independent control)
    both_valid = cache.voiced_mask & np.isfinite(cache.intensity_db) & np.isfinite(st_arr)
    corr: Optional[float] = None
    if np.sum(both_valid) >= 15:
        x_st = st_arr[both_valid]
        y_int = cache.intensity_db[both_valid]
        if np.std(x_st) > 1e-4 and np.std(y_int) > 1e-4:
            corr = float(np.corrcoef(x_st, y_int)[0, 1])

    return macro_sd, final_slope, corr


def _vocal_fry_and_nasality(
    y: np.ndarray,
    sr: int,
    cache: CoreFrameCache,
) -> Tuple[Optional[float], Optional[float]]:
    """Estimate vocal fry (low-F0 / subharmonic) ratio and nasality A1-P0 (dB)."""
    idx_list = np.where(cache.voiced_mask)[0]
    if idx_list.size < 5:
        return None, None

    f0_med = float(np.median(cache.f0_hz[idx_list]))
    sample_idx = (
        idx_list[np.linspace(0, idx_list.size - 1, 220, dtype=int)]
        if idx_list.size > 220
        else idx_list
    )

    win_len = int(0.045 * sr)
    nfft = 1
    while nfft < win_len * 4:
        nfft *= 2
    window = np.hanning(win_len)
    freqs = np.fft.rfftfreq(nfft, d=1.0 / sr)
    half = win_len // 2
    n = len(y)

    fry_hits = 0
    a1_p0_list: List[float] = []

    for idx in sample_idx:
        f0 = float(cache.f0_hz[idx])
        c = int(cache.times[idx] * sr)
        if c - half < 0 or c + half > n:
            continue
        frame = y[c - half : c - half + win_len] * window
        spec_db = 20.0 * np.log10(np.abs(np.fft.rfft(frame, n=nfft)) + 1e-12)

        # Fry check: very low pulse F0 or strong subharmonic at 0.5*F0
        is_fry = f0 < min(82.0, 0.58 * f0_med)
        if not is_fry and f0 >= 90.0:
            h1_m = (freqs >= f0 * 0.88) & (freqs <= f0 * 1.12)
            sub_m = (freqs >= f0 * 0.42) & (freqs <= f0 * 0.58)
            if np.any(h1_m) and np.any(sub_m):
                if float(np.max(spec_db[sub_m])) > float(np.max(spec_db[h1_m])) - 6.0:
                    is_fry = True
        if is_fry:
            fry_hits += 1

        # Nasality A1 - P0 on open/mid vowels (F1 > 460 Hz so F1 and P0~300Hz separate)
        f1 = cache.f1_hz[idx]
        if np.isfinite(f1) and f1 > 460.0:
            a1_m = (freqs >= f1 - 80.0) & (freqs <= f1 + 80.0)
            p0_m = (freqs >= 220.0) & (freqs <= 400.0)
            if np.any(a1_m) and np.any(p0_m):
                a1_p0_list.append(float(np.max(spec_db[a1_m]) - np.max(spec_db[p0_m])))

    fry_ratio = float(fry_hits / len(sample_idx))
    a1_p0 = float(np.median(a1_p0_list)) if len(a1_p0_list) >= 5 else None
    return fry_ratio, a1_p0


def _rhythm_metrics(cache: CoreFrameCache) -> Tuple[Optional[float], Optional[float]]:
    """Compute voiced duration ratio (%V proxy) and normalized PVI across voiced runs."""
    speech_n = int(np.sum(cache.speech_mask))
    if speech_n < 10:
        return None, None
    v_pct = float(np.sum(cache.voiced_mask) / speech_n * 100.0)

    # Extract contiguous voiced run lengths (seconds)
    dt = float(cache.times[1] - cache.times[0]) if len(cache.times) > 1 else 0.01
    runs: List[float] = []
    run_len = 0
    for val in cache.voiced_mask:
        if val:
            run_len += 1
        elif run_len > 0:
            dur = run_len * dt
            if dur >= 0.03:
                runs.append(dur)
            run_len = 0
    if run_len > 0 and run_len * dt >= 0.03:
        runs.append(run_len * dt)

    pvi: Optional[float] = None
    if len(runs) >= 3:
        diffs = [
            abs(runs[i] - runs[i + 1]) / ((runs[i] + runs[i + 1]) / 2.0)
            for i in range(len(runs) - 1)
        ]
        pvi = float(100.0 * np.mean(diffs))
    return v_pct, pvi


def analyze_style_prosody(
    y: np.ndarray,
    sr: int,
    speech_segments: List[Tuple[float, float]],
    cache: CoreFrameCache,
) -> StyleProsodyMetrics:
    fric_cog, fric_ratio = _fricative_cog(y, sr, cache)
    vsa = _approx_vowel_space_area(cache)
    attack_ms, hard_ratio = _onset_attack_metrics(y, sr, speech_segments)
    macro_sd, final_slope, pitch_int_corr = _mandarin_macro_prosody(cache, speech_segments)
    fry_ratio, a1_p0 = _vocal_fry_and_nasality(y, sr, cache)
    v_pct, pvi = _rhythm_metrics(cache)

    return StyleProsodyMetrics(
        fricative_cog_hz=round(fric_cog, 1) if fric_cog is not None else None,
        fricative_frame_ratio=round(fric_ratio, 3),
        vsa_hz2=round(vsa, 0) if vsa is not None else None,
        onset_attack_ms=round(attack_ms, 1) if attack_ms is not None else None,
        hard_onset_ratio=round(hard_ratio, 3) if hard_ratio is not None else None,
        macro_intonation_sd_st=round(macro_sd, 2) if macro_sd is not None else None,
        final_pitch_slope_st_per_sec=round(final_slope, 2) if final_slope is not None else None,
        pitch_intensity_corr=round(pitch_int_corr, 3) if pitch_int_corr is not None else None,
        vocal_fry_ratio=round(fry_ratio, 3) if fry_ratio is not None else None,
        nasality_a1_p0_db=round(a1_p0, 2) if a1_p0 is not None else None,
        vowel_duration_ratio_pct=round(v_pct, 1) if v_pct is not None else None,
        rhythm_pvi=round(pvi, 1) if pvi is not None else None,
    )
