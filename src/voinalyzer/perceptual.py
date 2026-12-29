"""Time-sliced perceptual impression curve & outlier locator (real Wav2Vec2 ONNX + acoustic fallback)."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
from scipy.signal import resample_poly

from .model_manager import get_models_dir
from .models import (
    PerceptualImpressionReport,
    PerceptualSlice,
    StabilityHealthMetrics,
    TargetProfile,
    TargetRanges,
    TimelinePoint,
)

# Cached singleton ONNX session for wav2vec2_age_gender so repeat runs stay fast
_W2V2_CACHE: Dict[str, Any] = {"path": None, "mtime": None, "session": None, "in_name": None, "out_idx": None}


def clear_perceptual_model_cache() -> None:
    _W2V2_CACHE.update({"path": None, "mtime": None, "session": None, "in_name": None, "out_idx": None})


def _get_wav2vec2_session(model_path: Optional[Path] = None) -> Optional[Tuple[Any, str, int]]:
    path = model_path or (get_models_dir() / "wav2vec2_large_age_gender_int8.onnx")
    if not path.exists() or path.stat().st_size < 1000:
        return None
    mtime = path.stat().st_mtime
    if (
        _W2V2_CACHE["session"] is not None
        and _W2V2_CACHE["path"] == str(path)
        and _W2V2_CACHE["mtime"] == mtime
    ):
        return _W2V2_CACHE["session"], _W2V2_CACHE["in_name"], _W2V2_CACHE["out_idx"]

    try:
        import onnxruntime as ort

        sess = ort.InferenceSession(str(path), providers=["CPUExecutionProvider"])
        in_name = sess.get_inputs()[0].name
        outputs = sess.get_outputs()
        out_idx = -1
        for i, o in enumerate(outputs):
            if "gender" in o.name.lower():
                out_idx = i
                break
        if out_idx < 0:
            for i, o in enumerate(outputs):
                if len(o.shape) >= 1 and o.shape[-1] in (2, 3):
                    out_idx = i
                    break
        if out_idx < 0:
            return None

        _W2V2_CACHE.update(
            {"path": str(path), "mtime": mtime, "session": sess, "in_name": in_name, "out_idx": out_idx}
        )
        return sess, in_name, out_idx
    except Exception:
        return None


def _softmax(x: np.ndarray) -> np.ndarray:
    e = np.exp(x - np.max(x))
    return e / (np.sum(e) + 1e-12)


def _infer_wav2vec2_feminine_score(
    sess: Any, in_name: str, out_idx: int, seg_16k: np.ndarray
) -> Optional[float]:
    """Run audEERING wav2vec2-age-gender ONNX on a 16kHz segment.

    Verified audEERING `logits_gender` label order:
      index 0 = female, index 1 = male, index 2 = child.
    Returns adult female vs. male continuum in [0, 100].
    """
    if seg_16k.size < 4000:  # < 0.25s too short for wav2vec2 conv stack
        return None
    x = seg_16k.astype(np.float32)
    x = (x - float(np.mean(x))) / float(np.sqrt(np.var(x) + 1e-7))
    outs = sess.run(None, {in_name: x[None, :]})
    raw = np.asarray(outs[out_idx], dtype=np.float64).reshape(-1)
    if raw.size < 2:
        return None
    # Detect whether model already emitted softmax probabilities or raw logits
    if np.all(raw >= 0.0) and np.all(raw <= 1.0) and abs(float(np.sum(raw)) - 1.0) < 0.05:
        probs = raw
    else:
        probs = _softmax(raw)
    p_fem = float(probs[0])
    p_masc = float(probs[1])
    denom = p_fem + p_masc
    if denom <= 1e-9:
        return 50.0
    return float(max(0.0, min(100.0, (p_fem / denom) * 100.0)))


def _sigmoid(x: float) -> float:
    return float(1.0 / (1.0 + np.exp(-max(-20.0, min(20.0, x)))))


def _score_slice_acoustic(pt: TimelinePoint) -> Optional[float]:
    """Compute a 0-100 perceptual feminine-tendency score (0=masc, 50=neutral, 100=fem) for one slice."""
    parts = []
    if pt.vtl_cm is not None:
        s_vtl = _sigmoid((15.75 - pt.vtl_cm) * 1.15) * 100.0
        parts.append((0.45, s_vtl))
    if pt.f0_hz is not None:
        s_f0 = _sigmoid((pt.f0_hz - 165.0) / 28.0) * 100.0
        parts.append((0.30, s_f0))
    if pt.weight_score is not None:
        s_w = _sigmoid((50.0 - pt.weight_score) / 18.0) * 100.0
        parts.append((0.25, s_w))

    if not parts:
        return None
    w_sum = sum(w for w, _ in parts)
    return float(sum(w * v for w, v in parts) / w_sum)


def _describe_outlier(sl: PerceptualSlice, target: TargetRanges) -> str:
    reasons: List[str] = []
    if target.profile == TargetProfile.MTF:
        if sl.f0_hz is not None and sl.f0_hz < target.f0_min_hz:
            reasons.append(f"音高回落至 {sl.f0_hz:.0f} Hz")
        if sl.vtl_cm is not None and sl.vtl_cm > target.vtl_max_cm:
            reasons.append(f"喉位偏低 (VTL {sl.vtl_cm:.2f} cm)")
        if sl.weight_score is not None and sl.weight_score > target.weight_score_max:
            reasons.append(f"声带偏重 ({sl.weight_score:.0f}/100)")
    elif target.profile == TargetProfile.FTM:
        if sl.f0_hz is not None and sl.f0_hz > target.f0_max_hz:
            reasons.append(f"音高上飘至 {sl.f0_hz:.0f} Hz")
        if sl.vtl_cm is not None and sl.vtl_cm < target.vtl_min_cm:
            reasons.append(f"共鸣偏亮 (VTL {sl.vtl_cm:.2f} cm)")
        if sl.weight_score is not None and sl.weight_score < target.weight_score_min:
            reasons.append(f"声音偏轻 ({sl.weight_score:.0f}/100)")
    else:
        if sl.f0_hz is not None:
            reasons.append(f"F0={sl.f0_hz:.0f} Hz")
        if sl.vtl_cm is not None:
            reasons.append(f"VTL={sl.vtl_cm:.2f} cm")

    return "、".join(reasons) if reasons else f"听觉倾向值 {sl.feminine_tendency_0_100:.0f}/100 偏离目标带"


def analyze_perceptual_impression(
    health: StabilityHealthMetrics,
    target: TargetRanges,
    y: Optional[np.ndarray] = None,
    sr: Optional[int] = None,
    onnx_model_path: Optional[Path] = None,
) -> PerceptualImpressionReport:
    """Build time-sliced perceptual impression curve using Wav2Vec2 ONNX if installed, else acoustic model."""
    timeline = health.timeline
    if not timeline:
        return PerceptualImpressionReport(backend="acoustic_perceptual_model")

    # Try real ONNX gender perception runner when waveform is provided and model is installed
    onnx_bundle = _get_wav2vec2_session(onnx_model_path) if (y is not None and sr is not None) else None
    y16: Optional[np.ndarray] = None
    backend = "acoustic_perceptual_model"
    if onnx_bundle is not None and y is not None and sr is not None:
        try:
            if sr != 16000:
                gcd = int(np.gcd(sr, 16000))
                y16 = resample_poly(y, 16000 // gcd, sr // gcd).astype(np.float32)
            else:
                y16 = y.astype(np.float32)
            backend = "wav2vec2_age_gender_onnx"
        except Exception:
            onnx_bundle = None
            backend = "acoustic_perceptual_model"

    slices: List[PerceptualSlice] = []
    # Cap neural ONNX inference to at most 30 evenly-spaced slices for long recordings so CPU stays snappy
    if onnx_bundle is not None and len(timeline) > 30:
        pick_idx = np.linspace(0, len(timeline) - 1, 30, dtype=int)
        active_timeline = [timeline[int(i)] for i in pick_idx]
        half_win = 1.0
    else:
        active_timeline = timeline
        half_win = 0.75 if len(timeline) >= 4 else 0.5
    onnx_success_count = 0

    for pt in active_timeline:
        start_s = max(0.0, pt.time_sec - half_win)
        end_s = pt.time_sec + half_win
        score: Optional[float] = None

        if onnx_bundle is not None and y16 is not None:
            sess, in_name, out_idx = onnx_bundle
            si = max(0, int(start_s * 16000))
            ei = min(len(y16), int(end_s * 16000))
            try:
                score = _infer_wav2vec2_feminine_score(sess, in_name, out_idx, y16[si:ei])
                if score is not None:
                    onnx_success_count += 1
            except Exception:
                score = None

        if score is None:
            score = _score_slice_acoustic(pt)
        if score is None:
            continue

        slices.append(
            PerceptualSlice(
                start_sec=round(start_s, 2),
                end_sec=round(end_s, 2),
                feminine_tendency_0_100=round(score, 1),
                f0_hz=pt.f0_hz,
                vtl_cm=pt.vtl_cm,
                weight_score=pt.weight_score,
            )
        )

    if backend == "wav2vec2_age_gender_onnx" and onnx_success_count == 0:
        backend = "acoustic_perceptual_model"

    if not slices:
        return PerceptualImpressionReport(backend=backend)

    vals = np.array([s.feminine_tendency_0_100 for s in slices], dtype=np.float64)
    overall = float(np.median(vals))
    consistency_sd = float(np.std(vals))

    if target.profile == TargetProfile.MTF:
        ideal = 82.0
        scored = sorted(slices, key=lambda s: s.feminine_tendency_0_100)
        candidates = [s for s in scored if s.feminine_tendency_0_100 < 62.0]
    elif target.profile == TargetProfile.FTM:
        ideal = 18.0
        scored = sorted(slices, key=lambda s: -s.feminine_tendency_0_100)
        candidates = [s for s in scored if s.feminine_tendency_0_100 > 38.0]
    else:
        ideal = 50.0
        scored = sorted(slices, key=lambda s: -abs(s.feminine_tendency_0_100 - ideal))
        candidates = [s for s in scored if abs(s.feminine_tendency_0_100 - 50.0) > 22.0]

    outliers: List[PerceptualSlice] = []
    for cand in candidates:
        if all(abs(cand.start_sec - o.start_sec) >= 2.0 for o in outliers):
            cand_copy = cand.model_copy(update={"note_zh": _describe_outlier(cand, target)})
            outliers.append(cand_copy)
        if len(outliers) >= 3:
            break

    return PerceptualImpressionReport(
        backend=backend,
        overall_feminine_tendency_0_100=round(overall, 1),
        consistency_sd=round(consistency_sd, 1),
        slices=slices,
        outlier_moments=outliers,
    )
