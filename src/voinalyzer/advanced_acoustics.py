"""Phase 3 research-grade acoustics: IAIF glottal inverse filtering, formant bandwidths,
piriform fossa anti-formant, Bark psychoacoustics, breath/VOT acoustics, and passaggio events.
"""

from __future__ import annotations

from typing import List, Optional, Tuple

import numpy as np
from scipy.linalg import solve_toeplitz
from scipy.signal import butter, filtfilt, hilbert, lfilter, welch

from .core_acoustics import CoreFrameCache
from .models import AdvancedAcousticsMetrics, PassaggioEvent, ResonanceMetrics


def _lpc_autocorr(x: np.ndarray, order: int) -> np.ndarray:
    """Compute LPC polynomial coefficients [1, a1, ..., a_order] via Levinson/Toeplitz."""
    n = len(x)
    if n <= order + 2:
        return np.array([1.0], dtype=np.float64)
    r = np.correlate(x, x, mode="full")[n - 1 : n + order]
    if r[0] <= 1e-12:
        return np.array([1.0], dtype=np.float64)
    # Small ridge for numerical stability
    r[0] *= 1.0 + 1e-6
    try:
        a = solve_toeplitz((r[:order], r[:order]), -r[1 : order + 1])
        return np.concatenate([[1.0], a])
    except Exception:
        return np.array([1.0], dtype=np.float64)


def _compute_iaif_glottal_params(
    y: np.ndarray,
    sr: int,
    cache: CoreFrameCache,
) -> Tuple[Optional[float], Optional[float]]:
    """Estimate Glottal Open Quotient (OQ) and Normalized Amplitude Quotient (NAQ) via Alku IAIF."""
    idx_list = np.where(cache.voiced_mask)[0]
    if idx_list.size < 5:
        return None, None

    # Downsample to ~16 kHz for standard LPC order (p = fs/1000 + 2 ≈ 18)
    decim = max(1, int(round(sr / 16000.0)))
    y_ds = y[::decim].astype(np.float64)
    fs = sr / float(decim)
    p_vt = max(10, min(22, int(round(fs / 1000.0)) + 2))
    p_gl = 4

    sample_idx = (
        idx_list[np.linspace(0, idx_list.size - 1, 90, dtype=int)]
        if idx_list.size > 90
        else idx_list
    )

    win_len = int(0.032 * fs)
    half = win_len // 2
    if win_len < p_vt + 16:
        return None, None
    window = np.hanning(win_len)
    n_ds = len(y_ds)

    oqs: List[float] = []
    naqs: List[float] = []

    for idx in sample_idx:
        f0 = float(cache.f0_hz[idx])
        if f0 < 70.0 or f0 > 380.0:
            continue
        center = int(cache.times[idx] * fs)
        if center - half < 0 or center + half > n_ds:
            continue
        frame = y_ds[center - half : center - half + win_len]
        frame = frame - np.mean(frame)
        if np.std(frame) < 1e-4:
            continue

        # Step 1: Coarse glottal contribution (1st-order LPC)
        hg1 = _lpc_autocorr(frame * window, 1)
        y1 = lfilter(hg1, [1.0], frame)

        # Step 2: Coarse vocal tract model
        hvt1 = _lpc_autocorr(y1 * window, p_vt)
        g1_deriv = lfilter(hvt1, [1.0], frame)
        # Integrate glottal derivative with leaky integrator (r=0.99)
        g1 = lfilter([1.0], [1.0, -0.99], g1_deriv)

        # Step 3: Refined glottal model (order p_gl)
        hg2 = _lpc_autocorr(g1 * window, p_gl)
        y2 = lfilter(hg2, [1.0], frame)
        # Lip radiation cancellation (1st-order diff)
        y2_rad = lfilter([1.0, -0.99], [1.0], y2)

        # Step 4: Final vocal tract inverse filter -> glottal flow derivative & glottal flow
        hvt2 = _lpc_autocorr(y2_rad * window, p_vt)
        g_deriv = lfilter(hvt2, [1.0], frame)
        g_flow = lfilter([1.0], [1.0, -0.99], g_deriv)
        g_flow = g_flow - np.min(g_flow)

        t0_sec = 1.0 / f0
        f_ac = float(np.max(g_flow) - np.min(g_flow))
        d_peak = float(np.max(np.abs(g_deriv)) + 1e-12)
        if f_ac > 1e-7 and d_peak > 1e-7:
            # NAQ = f_ac / (d_peak * T0) in samples -> scale by fs
            naq = (f_ac / (d_peak * (t0_sec * fs)))
            if 0.02 <= naq <= 0.45:
                naqs.append(float(naq))

            # Quasi-Open Quotient (QOQ): fraction of frame where glottal flow exceeds 50% peak
            qoq = float(np.mean(g_flow >= (0.50 * f_ac)))
            if 0.15 <= qoq <= 0.90:
                oqs.append(qoq)

    oq_med = float(np.median(oqs)) if len(oqs) >= 5 else None
    naq_med = float(np.median(naqs)) if len(naqs) >= 5 else None
    return oq_med, naq_med


def _compute_vocal_tract_details(
    y: np.ndarray,
    sr: int,
    cache: CoreFrameCache,
    resonance: ResonanceMetrics,
) -> Tuple[
    Optional[float],
    Optional[float],
    Optional[float],
    Optional[float],
    Optional[float],
    Optional[float],
    Optional[float],
]:
    """Extract Praat formant bandwidths B1-B4, non-uniform ratios F2/F1 & F3/F2, and piriform zero."""
    voiced_idx = np.where(cache.voiced_mask)[0]
    b1 = b2 = b3 = b4 = None
    if voiced_idx.size >= 5:
        try:
            formant_obj = cache.sound.to_formant_burg(
                time_step=0.01,
                max_number_of_formants=5.0,
                maximum_formant=cache.max_formant_ceiling_hz,
                window_length=0.025,
                pre_emphasis_from=50.0,
            )
            sample_idx = (
                voiced_idx[np.linspace(0, voiced_idx.size - 1, 120, dtype=int)]
                if voiced_idx.size > 120
                else voiced_idx
            )
            b_lists: List[List[float]] = [[], [], [], []]
            for idx in sample_idx:
                t = float(cache.times[idx])
                for k in range(4):
                    bw = formant_obj.get_bandwidth_at_time(k + 1, t)
                    if np.isfinite(bw) and 20.0 < bw < 1500.0:
                        b_lists[k].append(float(bw))
            b1 = float(np.median(b_lists[0])) if len(b_lists[0]) >= 3 else None
            b2 = float(np.median(b_lists[1])) if len(b_lists[1]) >= 3 else None
            b3 = float(np.median(b_lists[2])) if len(b_lists[2]) >= 3 else None
            b4 = float(np.median(b_lists[3])) if len(b_lists[3]) >= 3 else None
        except Exception:
            pass

    f2_f1 = (
        float(resonance.f2_median_hz / resonance.f1_median_hz)
        if resonance.f1_median_hz and resonance.f2_median_hz and resonance.f1_median_hz > 0
        else None
    )
    f3_f2 = (
        float(resonance.f3_median_hz / resonance.f2_median_hz)
        if resonance.f2_median_hz and resonance.f3_median_hz and resonance.f2_median_hz > 0
        else None
    )

    # Piriform fossa anti-formant (spectral trough in 3500-5500 Hz on voiced LTAS)
    piriform_zero: Optional[float] = None
    if voiced_idx.size >= 10 and sr >= 12000:
        hop = max(1, int(0.010 * sr))
        chunks = []
        n = len(y)
        for idx in voiced_idx:
            c = int(cache.times[idx] * sr)
            s, e = max(0, c - hop // 2), min(n, c + hop // 2)
            if e > s:
                chunks.append(y[s:e])
        if chunks:
            vy = np.concatenate(chunks)
            nperseg = min(2048, len(vy))
            if nperseg >= 512:
                freqs, psd = welch(vy, fs=sr, nperseg=nperseg)
                psd_db = 10.0 * np.log10(psd + 1e-18)
                band = (freqs >= 3400.0) & (freqs <= min(5600.0, sr * 0.45))
                if np.sum(band) >= 10:
                    sub_f = freqs[band]
                    sub_db = psd_db[band]
                    # Remove linear trend across the 3.4-5.6 kHz band and search interior bins only
                    trend = np.polyval(np.polyfit(sub_f, sub_db, 1), sub_f)
                    resid = sub_db - trend
                    inner = resid[2:-2]
                    if inner.size > 0:
                        min_i = int(np.argmin(inner)) + 2
                        if resid[min_i] < -1.5:  # genuine interior trough depth > 1.5 dB
                            piriform_zero = float(sub_f[min_i])

    return b1, b2, b3, b4, f2_f1, f3_f2, piriform_zero


def _compute_psychoacoustics(
    y: np.ndarray,
    sr: int,
    speech_segments: List[Tuple[float, float]],
) -> Tuple[Optional[float], Optional[float]]:
    """Compute Zwicker Bark-band Sharpness (acum approx) and 4 Hz Fluctuation Strength (0-100)."""
    chunks = []
    n = len(y)
    for s, e in speech_segments:
        si, ei = max(0, int(s * sr)), min(n, int(e * sr))
        if ei - si > int(0.1 * sr):
            chunks.append(y[si:ei])
    if not chunks:
        return None, None
    sig = np.concatenate(chunks).astype(np.float64)
    if len(sig) < int(0.25 * sr):
        return None, None

    # 1. Bark-band Sharpness (Zwicker DIN 45692 approximation)
    nperseg = min(2048, len(sig))
    freqs, psd = welch(sig, fs=sr, nperseg=nperseg)
    bark_edges = np.array(
        [
            20, 100, 200, 300, 400, 510, 630, 770, 920, 1080, 1270, 1480,
            1720, 2000, 2320, 2700, 3150, 3700, 4400, 5300, 6400, 7700, 9500, 12000, 15500,
        ],
        dtype=np.float64,
    )
    specific_loudness = np.zeros(24, dtype=np.float64)
    for b_idx in range(24):
        lo, hi = bark_edges[b_idx], min(bark_edges[b_idx + 1], sr * 0.49)
        if lo >= hi:
            continue
        m = (freqs >= lo) & (freqs < hi)
        if np.any(m):
            band_e = float(np.trapezoid(psd[m], freqs[m]))
            # Zwicker loudness compression ~ E^0.23
            specific_loudness[b_idx] = (max(band_e, 0.0)) ** 0.23

    total_n = float(np.sum(specific_loudness))
    sharpness: Optional[float] = None
    if total_n > 1e-12:
        z = np.arange(1, 25, dtype=np.float64)
        # DIN 45692 weighting g(z)
        g = np.where(z <= 15.8, 1.0, 0.066 * np.exp(0.171 * z))
        sharpness = float(0.11 * np.sum(specific_loudness * g * z) / total_n)

    # 2. Fluctuation Strength proxy: 2-8 Hz modulation depth of speech envelope
    fluct: Optional[float] = None
    nyq = sr / 2.0
    if len(sig) >= int(0.8 * sr) and nyq > 3500.0:
        b, a = butter(3, [200.0 / nyq, min(4000.0 / nyq, 0.92)], btype="band")
        bp = filtfilt(b, a, sig)
        env = np.abs(hilbert(bp))
        decim = max(1, int(sr // 200))
        env_ds = env[::decim]
        fs_e = sr / float(decim)
        if len(env_ds) >= 80 and fs_e > 25.0:
            b_f, a_f = butter(2, [2.0 / (fs_e / 2.0), 8.0 / (fs_e / 2.0)], btype="band")
            mod = filtfilt(b_f, a_f, env_ds)
            ratio = float(np.sqrt(np.mean(mod * mod) + 1e-15) / (np.mean(env_ds) + 1e-12))
            fluct = float(max(0.0, min(100.0, (ratio - 0.10) / 0.65 * 100.0)))

    return sharpness, fluct


def _compute_breath_and_vot(
    y: np.ndarray,
    sr: int,
    speech_segments: List[Tuple[float, float]],
    cache: CoreFrameCache,
) -> Tuple[Optional[float], int, Optional[float], Optional[float]]:
    """Estimate VOT proxy (ms) at speech/voicing onsets and detect inter-segment inhalation acoustics."""
    # 1. VOT proxy: gap between unvoiced burst onset (energy rise) and first voiced frame inside segments
    vot_list: List[float] = []
    dt = float(cache.times[1] - cache.times[0]) if len(cache.times) > 1 else 0.01
    for s, e in speech_segments:
        if e - s < 0.15:
            continue
        seg_idx = np.where((cache.times >= s) & (cache.times <= min(e, s + 0.25)))[0]
        if seg_idx.size < 4:
            continue
        voiced_in = seg_idx[cache.voiced_mask[seg_idx]]
        if voiced_in.size == 0:
            continue
        first_v = int(voiced_in[0])
        lead_frames = first_v - int(seg_idx[0])
        lead_ms = lead_frames * dt * 1000.0
        # Typical aspirated stop VOT sits in 18-120 ms
        if 18.0 <= lead_ms <= 125.0:
            # Confirm unvoiced lead has broadband burst energy (not pure silence)
            si = max(0, int(cache.times[seg_idx[0]] * sr))
            ei = min(len(y), int(cache.times[first_v] * sr))
            if ei > si + 32:
                lead_rms = float(np.sqrt(np.mean(y[si:ei] ** 2) + 1e-12))
                if lead_rms > 0.004:
                    vot_list.append(float(lead_ms))

    vot_ms = float(np.median(vot_list)) if vot_list else None

    # 2. Breath groups & inter-segment inhalation noise detection
    breath_groups = [e - s for s, e in speech_segments if (e - s) >= 0.4]
    avg_bg = float(np.mean(breath_groups)) if breath_groups else None

    # Compute overall active speech RMS for relative inhalation loudness check
    speech_rms_vals = []
    n = len(y)
    for s, e in speech_segments:
        si, ei = max(0, int(s * sr)), min(n, int(e * sr))
        if ei > si:
            speech_rms_vals.append(float(np.sqrt(np.mean(y[si:ei] ** 2) + 1e-12)))
    ref_rms = float(np.median(speech_rms_vals)) if speech_rms_vals else 0.05

    inhalation_count = 0
    inhalation_cogs: List[float] = []
    # Inspect inter-segment gaps of 0.18-1.5s for soft broadband breath/inhalation noise
    for i in range(len(speech_segments) - 1):
        g_start = speech_segments[i][1]
        g_end = speech_segments[i + 1][0]
        g_dur = g_end - g_start
        if not (0.18 <= g_dur <= 1.8):
            continue
        si, ei = max(0, int(g_start * sr)), min(n, int(g_end * sr))
        if ei - si < int(0.12 * sr):
            continue
        gap_sig = y[si:ei].astype(np.float64)
        gap_rms = float(np.sqrt(np.mean(gap_sig * gap_sig) + 1e-12))
        # Inhalation is softer than main speech (-30 to -10 dB relative) but clearly above digital floor
        rel_db = 20.0 * np.log10((gap_rms + 1e-12) / (ref_rms + 1e-12))
        if -34.0 <= rel_db <= -9.0 and gap_rms > 0.0015:
            freqs, psd = welch(gap_sig, fs=sr, nperseg=min(1024, len(gap_sig)))
            m_broad = (freqs >= 500.0) & (freqs <= min(6000.0, sr * 0.45))
            if np.any(m_broad):
                p_b = psd[m_broad]
                # Broadband noise has relatively high spectral flatness (> 0.12)
                flatness = float(
                    np.exp(np.mean(np.log(p_b + 1e-18))) / (np.mean(p_b) + 1e-18)
                )
                if flatness >= 0.10:
                    inhalation_count += 1
                    cog = float(np.sum(freqs[m_broad] * p_b) / (np.sum(p_b) + 1e-18))
                    inhalation_cogs.append(cog)

    inh_cog = float(np.median(inhalation_cogs)) if inhalation_cogs else None
    return vot_ms, inhalation_count, inh_cog, avg_bg


def _detect_passaggio_events(cache: CoreFrameCache) -> List[PassaggioEvent]:
    """Locate exact timestamps and Hz jumps for abrupt voiced pitch breaks (> 5 semitones)."""
    voiced_idx = np.where(cache.voiced_mask)[0]
    if voiced_idx.size < 2:
        return []
    events: List[PassaggioEvent] = []
    for i in range(1, voiced_idx.size):
        prev_i = voiced_idx[i - 1]
        curr_i = voiced_idx[i]
        dt = float(cache.times[curr_i] - cache.times[prev_i])
        if dt <= 0.035:
            f_prev = float(cache.f0_hz[prev_i])
            f_curr = float(cache.f0_hz[curr_i])
            jump = float(12.0 * np.log2(f_curr / f_prev))
            if abs(jump) >= 5.0:
                events.append(
                    PassaggioEvent(
                        time_sec=round(float(cache.times[curr_i]), 2),
                        from_hz=round(f_prev, 1),
                        to_hz=round(f_curr, 1),
                        jump_semitones=round(jump, 1),
                    )
                )
    return events[:12]


def _compute_phrase_intonation_profile(
    cache: CoreFrameCache,
    speech_segments: List[Tuple[float, float]],
) -> Tuple[Optional[float], Optional[float]]:
    """Compute fraction of rising phrase endings and median phrase declination (head-to-tail st)."""
    rising_flags: List[bool] = []
    declinations: List[float] = []

    for s, e in speech_segments:
        if e - s < 0.55:
            continue
        seg_v = np.where((cache.times >= s) & (cache.times <= e) & cache.voiced_mask)[0]
        if seg_v.size < 12:
            continue
        f0s = cache.f0_hz[seg_v]
        # Head (first 30%) vs Tail (last 30%) median in semitones
        k = max(3, int(len(f0s) * 0.30))
        head_f0 = float(np.median(f0s[:k]))
        tail_f0 = float(np.median(f0s[-k:]))
        decl_st = float(12.0 * np.log2(tail_f0 / head_f0))
        declinations.append(decl_st)

        # Final 25% slope
        tail_idx = seg_v[-max(4, int(len(seg_v) * 0.25)) :]
        t_tail = cache.times[tail_idx]
        st_tail = 12.0 * np.log2(cache.f0_hz[tail_idx] / head_f0)
        if len(t_tail) >= 4 and (t_tail[-1] - t_tail[0]) > 0.05:
            slope, _ = np.polyfit(t_tail, st_tail, 1)
            rising_flags.append(bool(slope > 1.2))

    rising_ratio = float(np.mean(rising_flags)) if rising_flags else None
    decl_med = float(np.median(declinations)) if declinations else None
    return rising_ratio, decl_med


def analyze_advanced_acoustics(
    y: np.ndarray,
    sr: int,
    speech_segments: List[Tuple[float, float]],
    cache: CoreFrameCache,
    resonance: ResonanceMetrics,
) -> AdvancedAcousticsMetrics:
    oq, naq = _compute_iaif_glottal_params(y, sr, cache)
    b1, b2, b3, b4, f2_f1, f3_f2, piriform_zero = _compute_vocal_tract_details(
        y, sr, cache, resonance
    )
    sharpness, fluct = _compute_psychoacoustics(y, sr, speech_segments)
    vot_ms, inh_cnt, inh_cog, avg_bg = _compute_breath_and_vot(y, sr, speech_segments, cache)
    passaggio = _detect_passaggio_events(cache)
    rising_ratio, decl_st = _compute_phrase_intonation_profile(cache, speech_segments)

    return AdvancedAcousticsMetrics(
        glottal_open_quotient=round(oq, 3) if oq is not None else None,
        glottal_naq=round(naq, 3) if naq is not None else None,
        b1_median_hz=round(b1, 1) if b1 is not None else None,
        b2_median_hz=round(b2, 1) if b2 is not None else None,
        b3_median_hz=round(b3, 1) if b3 is not None else None,
        b4_median_hz=round(b4, 1) if b4 is not None else None,
        f2_f1_ratio=round(f2_f1, 2) if f2_f1 is not None else None,
        f3_f2_ratio=round(f3_f2, 2) if f3_f2 is not None else None,
        piriform_zero_hz=round(piriform_zero, 1) if piriform_zero is not None else None,
        sharpness_acum=round(sharpness, 2) if sharpness is not None else None,
        fluctuation_strength_0_100=round(fluct, 1) if fluct is not None else None,
        vot_proxy_ms=round(vot_ms, 1) if vot_ms is not None else None,
        inhalation_count=inh_cnt,
        inhalation_centroid_hz=round(inh_cog, 1) if inh_cog is not None else None,
        avg_breath_group_sec=round(avg_bg, 2) if avg_bg is not None else None,
        rising_final_ratio=round(rising_ratio, 3) if rising_ratio is not None else None,
        phrase_declination_st=round(decl_st, 2) if decl_st is not None else None,
        passaggio_events=passaggio,
    )
