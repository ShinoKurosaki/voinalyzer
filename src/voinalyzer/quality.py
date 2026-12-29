"""Audio recording quality gating (bandwidth, SNR, clipping, proximity effect)."""

from __future__ import annotations

from typing import List, Tuple

import numpy as np
from scipy.signal import welch

from .audio_io import LoadedAudio
from .models import AudioQualityReport


def _extract_speech_samples(
    y: np.ndarray, sr: int, segments: List[Tuple[float, float]]
) -> np.ndarray:
    if not segments:
        return y
    chunks = []
    n = len(y)
    for start, end in segments:
        s = max(0, int(start * sr))
        e = min(n, int(end * sr))
        if e > s:
            chunks.append(y[s:e])
    return np.concatenate(chunks) if chunks else y


def evaluate_audio_quality(
    audio: LoadedAudio,
    speech_segments: List[Tuple[float, float]],
) -> AudioQualityReport:
    y = audio.samples
    sr = audio.sample_rate
    duration = audio.duration_sec

    speech_duration = sum(max(0.0, e - s) for s, e in speech_segments)
    speech_ratio = speech_duration / max(duration, 1e-6)
    speech_y = _extract_speech_samples(y, sr, speech_segments)

    # 1. Clipping detection
    clipping_ratio = float(np.mean(np.abs(y) >= 0.995))

    # 2. Frame-based SNR estimate (90th pct speech RMS vs 10th pct noise floor RMS)
    frame_len = max(1, int(0.025 * sr))
    hop_len = max(1, int(0.010 * sr))
    n_frames = max(1, 1 + (len(y) - frame_len) // hop_len)
    rms_vals = np.empty(n_frames, dtype=np.float64)
    for i in range(n_frames):
        seg = y[i * hop_len : i * hop_len + frame_len]
        rms_vals[i] = np.sqrt(np.mean(seg * seg) + 1e-12)
    rms_db = 20.0 * np.log10(rms_vals + 1e-12)
    p90 = float(np.percentile(rms_db, 90))
    p10 = float(np.percentile(rms_db, 10))
    snr_db = max(0.0, min(60.0, p90 - p10))

    # 3. Effective bandwidth via Welch PSD on active speech
    nperseg = min(2048, len(speech_y))
    if nperseg >= 128:
        freqs, psd = welch(speech_y, fs=sr, nperseg=nperseg)
        psd_db = 10.0 * np.log10(psd + 1e-18)
        speech_core_mask = (freqs >= 250.0) & (freqs <= min(3000.0, sr * 0.45))
        core_peak = float(np.max(psd_db[speech_core_mask])) if np.any(speech_core_mask) else float(np.max(psd_db))
        # Highest frequency staying within 42 dB of core speech peak (robust across vowels/fricatives)
        above_thresh = freqs[psd_db >= (core_peak - 42.0)]
        eff_bw = float(np.max(above_thresh)) if above_thresh.size > 0 else float(sr / 2.0)
        # Cap by Nyquist of original sample rate
        eff_bw = min(eff_bw, audio.original_sample_rate / 2.0)

        # 4. Proximity effect proxy: 80-200 Hz band energy vs 300-1000 Hz band energy
        low_mask = (freqs >= 80.0) & (freqs <= 200.0)
        mid_mask = (freqs >= 300.0) & (freqs <= 1000.0)
        low_e = float(np.mean(psd[low_mask])) if np.any(low_mask) else 1e-12
        mid_e = float(np.mean(psd[mid_mask])) if np.any(mid_mask) else 1e-12
        proximity_boost_db = float(10.0 * np.log10((low_e + 1e-15) / (mid_e + 1e-15)))
    else:
        eff_bw = float(audio.original_sample_rate / 2.0)
        proximity_boost_db = 0.0

    warnings: List[str] = []
    low_conf: List[str] = []

    if audio.original_sample_rate < 16000 or eff_bw < 6000.0:
        warnings.append(
            f"有效频宽偏窄（原始采样率 {audio.original_sample_rate} Hz，有效频宽约 {eff_bw:.0f} Hz），可能经过通话/通讯压缩，清擦音 COG 与高频声带重量指标置信度降低。"
        )
        low_conf.extend(["fricative_cog_hz", "ltas_alpha_ratio_db", "spectral_tilt_db_per_oct"])

    if snr_db < 12.0:
        warnings.append(
            f"环境信噪比偏低（约 {snr_db:.1f} dB），背景噪声会影响 HNR、CPPS、气声与微扰（Jitter/Shimmer）精度。"
        )
        low_conf.extend(["hnr_db", "cpps_db", "jitter_local_pct", "shimmer_local_pct"])

    if clipping_ratio > 0.002:
        warnings.append(
            f"检测到音频削波失真（占比 {clipping_ratio * 100:.2f}%），请调低麦克风增益或拉远距离，否则会导致声带重量与粗糙度偏高。"
        )
        low_conf.extend(["roughness_proxy_0_100", "hnr_db", "h1_h2_db"])

    if proximity_boost_db > 9.5:
        warnings.append(
            f"低频（80–200 Hz）能量异常突出（相对中频 +{proximity_boost_db:.1f} dB），可能存在麦克风近讲效应，建议保持 15–20 cm 距离以防听感与重量指标偏厚重。"
        )
        low_conf.append("ltas_alpha_ratio_db")

    if speech_duration < 2.0:
        warnings.append(
            f"有效纯人声时长仅 {speech_duration:.1f} 秒，建议至少录制 5 秒以上（完整体检建议 30–90 秒）以获得稳定统计。"
        )
        low_conf.extend(["f0_drift_st_per_min", "vtl_drift_cm_per_min", "macro_intonation_sd_st"])

    if speech_duration < 1.0 or snr_db < 8.0 or clipping_ratio > 0.02:
        status = "poor"
    elif warnings:
        status = "warn"
    else:
        status = "good"

    return AudioQualityReport(
        original_sample_rate_hz=audio.original_sample_rate,
        analysis_sample_rate_hz=sr,
        duration_sec=round(duration, 3),
        speech_duration_sec=round(speech_duration, 3),
        speech_ratio=round(speech_ratio, 3),
        effective_bandwidth_hz=round(eff_bw, 1),
        snr_db=round(snr_db, 1),
        clipping_ratio=round(clipping_ratio, 5),
        proximity_low_boost_db=round(proximity_boost_db, 2),
        status=status,
        warnings=warnings,
        low_confidence_metrics=sorted(set(low_conf)),
    )
