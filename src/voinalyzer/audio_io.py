"""Audio loading, format decoding via soundfile/ffmpeg, and normalization utilities."""

from __future__ import annotations

import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import soundfile as sf
from scipy.signal import resample_poly


@dataclass
class LoadedAudio:
    samples: np.ndarray  # mono float32 in [-1, 1]
    sample_rate: int
    original_sample_rate: int
    duration_sec: float
    source_path: str


def _decode_with_ffmpeg(path: Path, target_sr: int | None = None) -> tuple[np.ndarray, int]:
    ffmpeg_bin = shutil.which("ffmpeg")
    if not ffmpeg_bin:
        raise RuntimeError(
            f"无法读取音频格式 '{path.suffix}'，且未检测到 ffmpeg。请转换为 WAV 或安装 ffmpeg。"
        )
    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
        tmp_path = Path(tmp.name)
    try:
        cmd = [ffmpeg_bin, "-y", "-v", "error", "-i", str(path), "-ac", "1"]
        if target_sr is not None:
            cmd.extend(["-ar", str(target_sr)])
        cmd.extend(["-c:a", "pcm_f32le", str(tmp_path)])
        proc = subprocess.run(cmd, capture_output=True, text=True)
        if proc.returncode != 0:
            raise RuntimeError(f"ffmpeg 解码失败: {proc.stderr.strip()}")
        data, sr = sf.read(str(tmp_path), dtype="float32", always_2d=False)
        return np.asarray(data, dtype=np.float32), int(sr)
    finally:
        if tmp_path.exists():
            tmp_path.unlink(missing_ok=True)


def load_audio(path: str | Path, max_sr: int = 48000, min_sr: int = 16000) -> LoadedAudio:
    """Load an audio file as mono float32 while preserving its original sample rate info.

    - Keeps sample rates in [min_sr, max_sr] untouched to avoid altering spectral bandwidth.
    - Downsamples > max_sr to max_sr; upsamples < min_sr to min_sr only for downstream DSP safety,
      while recording `original_sample_rate` for quality gating.
    """
    audio_path = Path(path)
    if not audio_path.exists():
        raise FileNotFoundError(f"找不到音频文件: {audio_path}")

    try:
        data, sr = sf.read(str(audio_path), dtype="float32", always_2d=False)
        if data.ndim > 1:
            data = np.mean(data, axis=1, dtype=np.float32)
        sr = int(sr)
    except Exception:
        data, sr = _decode_with_ffmpeg(audio_path)

    if data.size == 0:
        raise ValueError(f"音频文件为空: {audio_path}")

    # Remove DC offset
    data = np.asarray(data, dtype=np.float32)
    data = data - float(np.mean(data))

    original_sr = sr
    if sr > max_sr:
        gcd = int(np.gcd(sr, max_sr))
        data = resample_poly(data, max_sr // gcd, sr // gcd).astype(np.float32)
        sr = max_sr
    elif sr < min_sr:
        gcd = int(np.gcd(sr, min_sr))
        data = resample_poly(data, min_sr // gcd, sr // gcd).astype(np.float32)
        sr = min_sr

    duration_sec = float(len(data) / sr)
    if duration_sec < 0.30:
        raise ValueError(
            f"录音时长过短（仅 {duration_sec:.2f} 秒），至少需要 0.3 秒以上音频（建议 3 秒以上人声）才能进行声学分析。"
        )
    return LoadedAudio(
        samples=data,
        sample_rate=sr,
        original_sample_rate=original_sr,
        duration_sec=duration_sec,
        source_path=str(audio_path.resolve()),
    )
