"""Temporal stability, passaggio pitch breaks, jitter/shimmer, roughness, and vocal health alerts."""

from __future__ import annotations

from typing import List, Optional, Tuple

import numpy as np
from parselmouth.praat import call
from scipy.signal import butter, filtfilt, hilbert

from .core_acoustics import CoreFrameCache
from .models import StabilityHealthMetrics, TimelinePoint, WeightMetrics


def _compute_jitter_shimmer(cache: CoreFrameCache) -> Tuple[Optional[float], Optional[float]]:
    """Compute local Jitter (%) and local Shimmer (%) using Praat PointProcess."""
    try:
        pp = call(cache.sound, "To PointProcess (periodic, cc)", 60.0, 520.0)
        jitter = call(pp, "Get jitter (local)", 0.0, 0.0, 0.0001, 0.02, 1.3)
        shimmer = call(
            [cache.sound, pp],
            "Get shimmer (local)",
            0.0,
            0.0,
            0.0001,
            0.02,
            1.3,
            1.6,
        )
        j_pct = float(jitter * 100.0) if np.isfinite(jitter) else None
        s_pct = float(shimmer * 100.0) if np.isfinite(shimmer) else None
        return j_pct, s_pct
    except Exception:
        return None, None


def _compute_roughness_proxy(
    y: np.ndarray,
    sr: int,
    speech_segments: List[Tuple[float, float]],
) -> Optional[float]:
    """Estimate acoustic roughness proxy (0-100) from 30-150 Hz amplitude modulation depth."""
    chunks = []
    n = len(y)
    for s, e in speech_segments:
        si, ei = max(0, int(s * sr)), min(n, int(e * sr))
        if ei - si > int(0.1 * sr):
            chunks.append(y[si:ei])
    if not chunks:
        return None
    sig = np.concatenate(chunks).astype(np.float64)
    if len(sig) < int(0.2 * sr):
        return None

    # Bandpass speech core 300-4000 Hz
    nyq = sr / 2.0
    lo = 300.0 / nyq
    hi = min(4000.0 / nyq, 0.95)
    if lo >= hi:
        return None
    b, a = butter(3, [lo, hi], btype="band")
    bp = filtfilt(b, a, sig)

    # Analytic envelope downsampled to ~1000 Hz for fast modulation filtering
    env = np.abs(hilbert(bp))
    decim = max(1, int(sr // 1000))
    env_ds = env[::decim]
    fs_env = sr / decim
    if len(env_ds) < 64 or fs_env <= 320.0:
        return None

    b_m, a_m = butter(3, [30.0 / (fs_env / 2.0), 150.0 / (fs_env / 2.0)], btype="band")
    mod_band = filtfilt(b_m, a_m, env_ds)
    mod_rms = float(np.sqrt(np.mean(mod_band * mod_band) + 1e-15))
    env_mean = float(np.mean(env_ds) + 1e-12)
    ratio = mod_rms / env_mean  # Typical clean voice ~0.06-0.18, rough/pressed ~0.25-0.55
    score = max(0.0, min(100.0, (ratio - 0.05) / 0.40 * 100.0))
    return float(score)


def _count_pitch_breaks(cache: CoreFrameCache) -> int:
    """Count abrupt frame-to-frame pitch discontinuities (> 5 semitones within 30ms)."""
    voiced_idx = np.where(cache.voiced_mask)[0]
    if voiced_idx.size < 2:
        return 0
    breaks = 0
    for i in range(1, voiced_idx.size):
        prev_i = voiced_idx[i - 1]
        curr_i = voiced_idx[i]
        dt = float(cache.times[curr_i] - cache.times[prev_i])
        if dt <= 0.035:
            jump_st = abs(12.0 * np.log2(cache.f0_hz[curr_i] / cache.f0_hz[prev_i]))
            if jump_st >= 5.0:
                breaks += 1
    return breaks


def _max_continuous_voiced_sec(cache: CoreFrameCache) -> float:
    dt = float(cache.times[1] - cache.times[0]) if len(cache.times) > 1 else 0.01
    best = 0
    cur = 0
    for v in cache.voiced_mask:
        if v:
            cur += 1
            if cur > best:
                best = cur
        else:
            cur = 0
    return float(best * dt)


def _build_timeline_and_drift(
    y: np.ndarray,
    sr: int,
    cache: CoreFrameCache,
) -> Tuple[List[TimelinePoint], Optional[float], Optional[float], Optional[float]]:
    total_sec = len(y) / sr
    win_sec = 2.0 if total_sec >= 5.0 else 1.0
    step_sec = 1.0 if total_sec >= 5.0 else 0.5
    c_cm_s = 35000.0

    points: List[TimelinePoint] = []
    t_cursor = 0.0
    while t_cursor < total_sec - 0.15:
        t_end = min(total_sec, t_cursor + win_sec)
        t_mid = (t_cursor + t_end) / 2.0
        in_win = (cache.times >= t_cursor) & (cache.times <= t_end) & cache.voiced_mask
        if np.sum(in_win) >= 5:
            f0_w = float(np.median(cache.f0_hz[in_win]))
            f3_vals = cache.f3_hz[in_win & np.isfinite(cache.f3_hz)]
            f4_vals = cache.f4_hz[in_win & np.isfinite(cache.f4_hz)]
            vtl_parts = []
            if f3_vals.size >= 3:
                vtl_parts.append((0.45, 5.0 * c_cm_s / (4.0 * float(np.median(f3_vals)))))
            if f4_vals.size >= 3:
                vtl_parts.append((0.55, 7.0 * c_cm_s / (4.0 * float(np.median(f4_vals)))))
            vtl_w = (
                float(sum(w * v for w, v in vtl_parts) / sum(w for w, _ in vtl_parts))
                if vtl_parts
                else None
            )

            hnr_vals = cache.hnr_db[in_win & np.isfinite(cache.hnr_db)]
            hnr_w = float(np.median(hnr_vals)) if hnr_vals.size >= 3 else None

            si, ei = int(t_cursor * sr), min(len(y), int(t_end * sr))
            seg = y[si:ei]
            rms_db = float(20.0 * np.log10(np.sqrt(np.mean(seg * seg) + 1e-12) + 1e-12))

            # Quick local high/low spectral weight proxy
            w_score_w: Optional[float] = None
            if len(seg) >= 256:
                spec = np.abs(np.fft.rfft(seg * np.hanning(len(seg)))) ** 2
                freqs = np.fft.rfftfreq(len(seg), d=1.0 / sr)
                lo_e = float(np.sum(spec[(freqs >= 50.0) & (freqs < 1000.0)]))
                hi_e = float(np.sum(spec[(freqs >= 1000.0) & (freqs <= min(5000.0, sr * 0.48))]))
                alpha_w = float(10.0 * np.log10((hi_e + 1e-15) / (lo_e + 1e-15)))
                w_score_w = float(max(0.0, min(100.0, (alpha_w - (-22.0)) / 18.0 * 100.0)))

            points.append(
                TimelinePoint(
                    time_sec=round(t_mid, 2),
                    f0_hz=round(f0_w, 1),
                    vtl_cm=round(vtl_w, 2) if vtl_w is not None else None,
                    weight_score=round(w_score_w, 1) if w_score_w is not None else None,
                    hnr_db=round(hnr_w, 1) if hnr_w is not None else None,
                    rms_db=round(rms_db, 1),
                )
            )
        t_cursor += step_sec

    # Compute drift per minute via linear slope only when timeline spans >= 8s to avoid short-clip exaggeration
    f0_drift: Optional[float] = None
    vtl_drift: Optional[float] = None
    weight_drift: Optional[float] = None

    if len(points) >= 5 and (points[-1].time_sec - points[0].time_sec) >= 8.0:
        ts = np.array([p.time_sec for p in points], dtype=np.float64)
        f0s = np.array([p.f0_hz for p in points], dtype=np.float64)
        f0_ref = float(np.median(f0s))
        st_series = 12.0 * np.log2(f0s / f0_ref)
        slope_st_s, _ = np.polyfit(ts, st_series, 1)
        f0_drift = float(slope_st_s * 60.0)

        vtl_pts = [(p.time_sec, p.vtl_cm) for p in points if p.vtl_cm is not None]
        if len(vtl_pts) >= 4:
            vt_t = np.array([a for a, _ in vtl_pts])
            vt_v = np.array([b for _, b in vtl_pts])
            slope_vtl_s, _ = np.polyfit(vt_t, vt_v, 1)
            vtl_drift = float(slope_vtl_s * 60.0)

        w_pts = [(p.time_sec, p.weight_score) for p in points if p.weight_score is not None]
        if len(w_pts) >= 4:
            wt_t = np.array([a for a, _ in w_pts])
            wt_v = np.array([b for _, b in w_pts])
            slope_w_s, _ = np.polyfit(wt_t, wt_v, 1)
            weight_drift = float(slope_w_s * 60.0)

    return points, f0_drift, vtl_drift, weight_drift


def analyze_stability_health(
    y: np.ndarray,
    sr: int,
    speech_segments: List[Tuple[float, float]],
    cache: CoreFrameCache,
    weight: WeightMetrics,
) -> StabilityHealthMetrics:
    jitter_pct, shimmer_pct = _compute_jitter_shimmer(cache)
    roughness = _compute_roughness_proxy(y, sr, speech_segments)
    pitch_breaks = _count_pitch_breaks(cache)
    max_voiced = _max_continuous_voiced_sec(cache)
    timeline, f0_drift, vtl_drift, weight_drift = _build_timeline_and_drift(y, sr, cache)

    health_notes: List[str] = []

    # Strain / False Vocal Fold Constriction risk heuristic
    strain_flags = 0
    if jitter_pct is not None and jitter_pct > 1.8:
        strain_flags += 1
    if shimmer_pct is not None and shimmer_pct > 6.5:
        strain_flags += 1
    if roughness is not None and roughness > 58.0:
        strain_flags += 1
    if weight.h1_h2_db is not None and weight.h1_h2_db < -2.0:
        strain_flags += 1
    if weight.cpps_db is not None and weight.cpps_db < 8.5 and (weight.hnr_db is not None and weight.hnr_db < 13.0):
        strain_flags += 1

    if strain_flags >= 3:
        strain_risk = "high"
        health_notes.append(
            "检测到较明显的声带紧绷/假声带挤压代偿特征（微扰、粗糙度或紧闭合偏高），建议立即暂停高强度练习，进行哼鸣或吹吸管（SOVT）放松。"
        )
    elif strain_flags >= 2:
        strain_risk = "moderate"
        health_notes.append(
            "发声存在轻度紧张/挤压倾向，注意放松下颌、舌根与颈前肌群，避免靠“憋紧喉咙”强行维持音高或共鸣。"
        )
    else:
        strain_risk = "low"

    # Excessive breathiness risk heuristic
    breath_flags = 0
    if weight.breathiness_index_0_100 is not None and weight.breathiness_index_0_100 >= 68.0:
        breath_flags += 1
    if weight.hnr_db is not None and weight.hnr_db < 10.5:
        breath_flags += 1
    if weight.h1_h2_db is not None and weight.h1_h2_db > 10.5:
        breath_flags += 1

    if breath_flags >= 3:
        breath_risk = "high"
        health_notes.append(
            "气声/漏气成分偏重（HNR 偏低且 H1-H2 偏高），长时间这样说话容易导致嗓子干哑和发声疲劳；建议把“大漏气”调整为“轻触闭合的薄声带振动”。"
        )
    elif breath_flags >= 2:
        breath_risk = "moderate"
        health_notes.append("声音带有一定气声感，如需长时间对话，可适度微增声门闭合度提升发声效率。")
    else:
        breath_risk = "low"

    if pitch_breaks >= 3:
        health_notes.append(
            f"检测到 {pitch_breaks} 次明显音高断层（>5 半音跳变），可能处于真假声换声点（Passaggio）附近，建议通过滑音练习平滑过渡。"
        )

    if not health_notes:
        health_notes.append("声带振动稳定性与发声效率处于安全舒适区间，未发现明显代偿挤压或过度漏气风险。")

    return StabilityHealthMetrics(
        f0_drift_st_per_min=round(f0_drift, 2) if f0_drift is not None else None,
        vtl_drift_cm_per_min=round(vtl_drift, 2) if vtl_drift is not None else None,
        weight_drift_per_min=round(weight_drift, 2) if weight_drift is not None else None,
        pitch_break_count=pitch_breaks,
        jitter_local_pct=round(jitter_pct, 3) if jitter_pct is not None else None,
        shimmer_local_pct=round(shimmer_pct, 3) if shimmer_pct is not None else None,
        roughness_proxy_0_100=round(roughness, 1) if roughness is not None else None,
        strain_risk_level=strain_risk,
        breathiness_risk_level=breath_risk,
        max_continuous_voiced_sec=round(max_voiced, 2),
        health_notes=health_notes,
        timeline=timeline,
    )
