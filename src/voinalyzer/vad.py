"""Voice Activity Detection (Silero VAD ONNX when available, adaptive DSP fallback)."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Tuple

import numpy as np
from scipy.signal import resample_poly

_SILERO_CACHE: Dict[str, Any] = {"path": None, "mtime": None, "session": None}


def clear_vad_model_cache() -> None:
    _SILERO_CACHE.update({"path": None, "mtime": None, "session": None})


@dataclass
class VADResult:
    segments: List[Tuple[float, float]]
    backend: str


def _default_silero_path() -> Path:
    return Path.home() / ".voinalyzer" / "models" / "silero_vad.onnx"


def _merge_and_pad_segments(
    mask: np.ndarray,
    hop_sec: float,
    total_sec: float,
    min_speech_sec: float = 0.12,
    min_silence_sec: float = 0.18,
    pad_sec: float = 0.04,
) -> List[Tuple[float, float]]:
    if mask.size == 0 or not np.any(mask):
        return []

    raw: List[Tuple[float, float]] = []
    in_seg = False
    start_idx = 0
    for idx, val in enumerate(mask):
        if val and not in_seg:
            in_seg = True
            start_idx = idx
        elif not val and in_seg:
            in_seg = False
            raw.append((start_idx * hop_sec, idx * hop_sec))
    if in_seg:
        raw.append((start_idx * hop_sec, min(total_sec, len(mask) * hop_sec)))

    # Merge short silences
    merged: List[Tuple[float, float]] = []
    for s, e in raw:
        if merged and (s - merged[-1][1]) < min_silence_sec:
            merged[-1] = (merged[-1][0], e)
        else:
            merged.append((s, e))

    # Filter short blips and pad
    result: List[Tuple[float, float]] = []
    for s, e in merged:
        if (e - s) >= min_speech_sec:
            ps = max(0.0, s - pad_sec)
            pe = min(total_sec, e + pad_sec)
            if result and ps <= result[-1][1]:
                result[-1] = (result[-1][0], max(result[-1][1], pe))
            else:
                result.append((ps, pe))
    return result


def _dsp_vad(y: np.ndarray, sr: int) -> VADResult:
    frame_sec = 0.025
    hop_sec = 0.010
    frame_len = max(1, int(frame_sec * sr))
    hop_len = max(1, int(hop_sec * sr))
    total_sec = len(y) / sr

    if len(y) < frame_len:
        rms = float(np.sqrt(np.mean(y * y) + 1e-12))
        return VADResult(
            segments=[(0.0, total_sec)] if rms > 1e-3 else [],
            backend="dsp_adaptive_vad",
        )

    n_frames = 1 + (len(y) - frame_len) // hop_len
    rms = np.empty(n_frames, dtype=np.float64)
    zcr = np.empty(n_frames, dtype=np.float64)
    for i in range(n_frames):
        seg = y[i * hop_len : i * hop_len + frame_len]
        rms[i] = np.sqrt(np.mean(seg * seg) + 1e-12)
        zcr[i] = float(np.mean(np.abs(np.diff(np.signbit(seg)))))

    rms_db = 20.0 * np.log10(rms + 1e-12)
    noise_floor = float(np.percentile(rms_db, 15))
    speech_peak = float(np.percentile(rms_db, 95))
    dynamic_range = speech_peak - noise_floor

    if dynamic_range < 4.0:
        # Either constant speech (e.g. sustained vowel) or pure silence
        if speech_peak > -45.0:
            return VADResult(segments=[(0.0, total_sec)], backend="dsp_adaptive_vad")
        return VADResult(segments=[], backend="dsp_adaptive_vad")

    # Adaptive threshold: keeps soft breathy onsets and unvoiced fricatives
    energy_thresh = max(noise_floor + min(10.0, dynamic_range * 0.25), speech_peak - 32.0, -52.0)
    mask = rms_db > energy_thresh
    # Also include soft high-ZCR unvoiced fricatives slightly below main threshold
    fricative_mask = (rms_db > (energy_thresh - 6.0)) & (zcr > 0.15)
    mask = mask | fricative_mask

    segments = _merge_and_pad_segments(mask, hop_sec, total_sec)
    if not segments and speech_peak > -42.0:
        segments = [(0.0, total_sec)]
    return VADResult(segments=segments, backend="dsp_adaptive_vad")


def _silero_onnx_vad(y: np.ndarray, sr: int, model_path: Path) -> VADResult:
    import onnxruntime as ort

    # Silero VAD v5 expects 16 kHz audio in 512-sample chunks
    if sr != 16000:
        gcd = int(np.gcd(sr, 16000))
        y16 = resample_poly(y, 16000 // gcd, sr // gcd).astype(np.float32)
    else:
        y16 = y.astype(np.float32)

    mtime = model_path.stat().st_mtime
    if (
        _SILERO_CACHE["session"] is not None
        and _SILERO_CACHE["path"] == str(model_path)
        and _SILERO_CACHE["mtime"] == mtime
    ):
        sess = _SILERO_CACHE["session"]
    else:
        sess = ort.InferenceSession(str(model_path), providers=["CPUExecutionProvider"])
        _SILERO_CACHE.update({"path": str(model_path), "mtime": mtime, "session": sess})
    input_names = [inp.name for inp in sess.get_inputs()]
    chunk_size = 512
    context_size = 64
    probs: List[float] = []

    if "state" in input_names:
        # Silero v5 signature: input [B, 576], state [2, B, 128], sr []
        state = np.zeros((2, 1, 128), dtype=np.float32)
        context = np.zeros((1, context_size), dtype=np.float32)
        sr_arr = np.array(16000, dtype=np.int64)
        for start in range(0, len(y16), chunk_size):
            chunk = y16[start : start + chunk_size]
            if len(chunk) < chunk_size:
                chunk = np.pad(chunk, (0, chunk_size - len(chunk)))
            x = np.concatenate([context, chunk[None, :]], axis=1)
            out, state = sess.run(None, {"input": x, "state": state, "sr": sr_arr})
            probs.append(float(out.squeeze()))
            context = x[:, -context_size:]
    else:
        # Fallback if model signature differs
        return _dsp_vad(y, sr)

    hop_sec = chunk_size / 16000.0
    mask = np.asarray(probs, dtype=np.float32) > 0.40
    segments = _merge_and_pad_segments(mask, hop_sec, len(y) / sr)
    return VADResult(segments=segments, backend="silero_vad_onnx")


def detect_speech_segments(
    y: np.ndarray,
    sr: int,
    silero_model_path: Path | None = None,
) -> VADResult:
    """Detect speech segments using Silero ONNX if installed & model present, else DSP VAD."""
    model_path = silero_model_path or _default_silero_path()
    if model_path.exists():
        try:
            return _silero_onnx_vad(y, sr, model_path)
        except Exception:
            pass
    return _dsp_vad(y, sr)
