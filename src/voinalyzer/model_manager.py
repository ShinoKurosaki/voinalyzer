"""Local ONNX model registry, validation-backed import/delete, and one-click downloader."""

from __future__ import annotations

import os
import platform
import subprocess
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional


@dataclass(frozen=True)
class ModelSpec:
    model_id: str
    tier: str  # "standard" | "pro"
    role_zh: str
    params: str
    size_mb_approx: int
    filename: str
    repo_hint: str
    engine_ready: bool = False
    format_hint_zh: str = ""
    download_urls: tuple[str, ...] = ()


MODEL_REGISTRY: List[ModelSpec] = [
    ModelSpec(
        model_id="silero_vad_v5",
        tier="standard",
        role_zh="人声活动检测 (Silero VAD v5 ONNX，已接入推理引擎)",
        params="~0.5M",
        size_mb_approx=2,
        filename="silero_vad.onnx",
        repo_hint="snakers4/silero-vad",
        engine_ready=True,
        format_hint_zh="Silero VAD v5 官方 ONNX（含 input / state / sr 输入节点）",
        download_urls=(
            "https://raw.githubusercontent.com/snakers4/silero-vad/master/src/silero_vad/data/silero_vad.onnx",
            "https://hf-mirror.com/onnx-community/silero-vad/resolve/main/onnx/model.onnx",
        ),
    ),
    ModelSpec(
        model_id="wav2vec2_age_gender",
        tier="pro",
        role_zh="听觉性别神经打分模型 (audEERING wav2vec2-age-gender ONNX，已接入切片推理)",
        params="~95M–315M",
        size_mb_approx=320,
        filename="wav2vec2_large_age_gender_int8.onnx",
        repo_hint="audeering/wav2vec2-large-robust-24-ft-age-gender (Zenodo / HF ONNX)",
        engine_ready=True,
        format_hint_zh="支持 audEERING 官方 6层/24层或 HF 量化 ONNX（输入 16kHz 波形，输出 [female, male, child] 3 维或 2 维性别 logits）",
    ),
    ModelSpec(
        model_id="fcpe_pitch",
        tier="standard",
        role_zh="抗噪神经基频提取 (当前由 Praat 双通自适应 F0 引擎运行)",
        params="~4M",
        size_mb_approx=16,
        filename="fcpe.onnx",
        repo_hint="CNChTu/FCPE",
        engine_ready=False,
    ),
    ModelSpec(
        model_id="zipformer_zh",
        tier="standard",
        role_zh="中文语音识别与音素级强制对齐 (当前由声学元音/清浊音分段引擎运行)",
        params="~60M",
        size_mb_approx=70,
        filename="zipformer_zh_int8.onnx",
        repo_hint="k2-fsa/sherpa-onnx",
        engine_ready=False,
    ),
    ModelSpec(
        model_id="sensevoice_small",
        tier="pro",
        role_zh="中文高精度对齐 + 笑声/咳嗽副语言检测 (后续扩展路线图)",
        params="~234M",
        size_mb_approx=230,
        filename="sensevoice_small_int8.onnx",
        repo_hint="FunAudioLLM/SenseVoiceSmall",
        engine_ready=False,
    ),
]


def get_models_dir() -> Path:
    d = Path.home() / ".voinalyzer" / "models"
    d.mkdir(parents=True, exist_ok=True)
    return d


def get_model_spec(model_id: str) -> Optional[ModelSpec]:
    for spec in MODEL_REGISTRY:
        if spec.model_id == model_id:
            return spec
    return None


def _validate_onnx_for_spec(spec: ModelSpec, onnx_path: Path) -> Dict[str, object]:
    """Load the ONNX file with onnxruntime to verify integrity and expected IO schema."""
    import onnxruntime as ort

    sess = ort.InferenceSession(str(onnx_path), providers=["CPUExecutionProvider"])
    inputs = [{"name": i.name, "shape": [str(x) for x in i.shape]} for i in sess.get_inputs()]
    outputs = [{"name": o.name, "shape": [str(x) for x in o.shape]} for o in sess.get_outputs()]

    if spec.model_id == "silero_vad_v5":
        in_names = {i["name"] for i in inputs}
        if "state" not in in_names or "input" not in in_names:
            raise ValueError(
                f"该 ONNX 节点与 Silero VAD v5 不匹配（检测到输入: {sorted(in_names)}，需要包含 input 和 state）。"
            )
    elif spec.model_id == "wav2vec2_age_gender":
        if not inputs or not outputs:
            raise ValueError("该 ONNX 模型缺少有效的输入或输出张量。")
        has_gender_out = any(
            ("gender" in o["name"].lower())
            or (len(o["shape"]) >= 1 and o["shape"][-1] in ("2", "3"))
            for o in outputs
        )
        if not has_gender_out:
            raise ValueError(
                f"未检测到 2 维或 3 维性别输出张量（检测到输出: {outputs}），请确认导入的是 audEERING wav2vec2-age-gender ONNX 模型。"
            )

    return {"inputs": inputs, "outputs": outputs}


def list_model_status() -> List[Dict[str, object]]:
    models_dir = get_models_dir()
    rows = []
    for spec in MODEL_REGISTRY:
        local_path = models_dir / spec.filename
        size_bytes = local_path.stat().st_size if local_path.exists() else 0
        rows.append(
            {
                "id": spec.model_id,
                "tier": spec.tier,
                "role_zh": spec.role_zh,
                "params": spec.params,
                "size_mb": spec.size_mb_approx,
                "engine_ready": spec.engine_ready,
                "installed": spec.engine_ready and local_path.exists() and size_bytes > 1000,
                "installed_size_mb": round(size_bytes / (1024 * 1024), 2) if size_bytes else 0.0,
                "can_auto_download": spec.engine_ready and len(spec.download_urls) > 0,
                "can_manual_import": spec.engine_ready,
                "format_hint_zh": spec.format_hint_zh,
                "path": str(local_path),
                "repo_hint": spec.repo_hint,
            }
        )
    return rows


def import_model_from_path(
    model_id: str, tmp_path: Path, original_filename: str = ""
) -> Dict[str, object]:
    """Validate and install an already-staged local .onnx temp file with O(1) RAM overhead."""
    spec = get_model_spec(model_id)
    if spec is None:
        raise ValueError(f"未知模型 ID: {model_id}")
    if not spec.engine_ready:
        raise ValueError(f"模型 {model_id} 尚未接入推理管线，暂不支持导入。")
    if original_filename and not original_filename.lower().endswith(".onnx"):
        raise ValueError("仅支持导入 .onnx 格式的模型文件。")
    if not tmp_path.exists() or tmp_path.stat().st_size < 1000:
        raise ValueError("导入的模型文件过小或为空，请检查文件是否完整。")

    dest = get_models_dir() / spec.filename
    size_bytes = tmp_path.stat().st_size
    try:
        io_info = _validate_onnx_for_spec(spec, tmp_path)
        tmp_path.replace(dest)
        return {
            "id": spec.model_id,
            "installed": True,
            "path": str(dest),
            "size_mb": round(size_bytes / (1024 * 1024), 2),
            "io": io_info,
        }
    except Exception:
        if tmp_path.exists():
            tmp_path.unlink(missing_ok=True)
        raise


def import_model_file(model_id: str, content: bytes, original_filename: str = "") -> Dict[str, object]:
    """Validate and install a user-provided local .onnx model bytes into ~/.voinalyzer/models/."""
    spec = get_model_spec(model_id)
    if spec is None:
        raise ValueError(f"未知模型 ID: {model_id}")
    dest = get_models_dir() / spec.filename
    tmp = dest.with_suffix(".import.tmp")
    tmp.write_bytes(content)
    return import_model_from_path(model_id, tmp, original_filename)


def delete_model(model_id: str) -> Dict[str, object]:
    spec = get_model_spec(model_id)
    if spec is None:
        raise ValueError(f"未知模型 ID: {model_id}")
    dest = get_models_dir() / spec.filename
    existed = dest.exists()
    if existed:
        dest.unlink(missing_ok=True)
    return {"id": spec.model_id, "deleted": existed}


def open_models_dir() -> str:
    d = get_models_dir()
    sys_name = platform.system()
    if sys_name == "Windows":
        os.startfile(str(d))  # type: ignore[attr-defined]
    elif sys_name == "Darwin":
        subprocess.Popen(["open", str(d)])
    else:
        subprocess.Popen(["xdg-open", str(d)])
    return str(d)


def download_model(model_id: str, timeout_sec: int = 45) -> Dict[str, object]:
    """Download a registered auto-downloadable ONNX model into ~/.voinalyzer/models/."""
    spec = get_model_spec(model_id)
    if spec is None:
        raise ValueError(f"未知模型 ID: {model_id}")
    if not spec.engine_ready or not spec.download_urls:
        raise ValueError(
            f"模型 {model_id} 不支持自动直链下载，请下载后点击「导入本地 .onnx」按钮导入。"
        )

    dest = get_models_dir() / spec.filename
    tmp = dest.with_suffix(".tmp")
    last_err: Optional[Exception] = None

    for url in spec.download_urls:
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Voinalyzer/0.3"})
            with urllib.request.urlopen(req, timeout=timeout_sec) as resp:
                data = resp.read()
            if len(data) < 50_000:
                raise RuntimeError(f"下载文件异常偏小 ({len(data)} bytes)")
            tmp.write_bytes(data)
            _validate_onnx_for_spec(spec, tmp)
            tmp.replace(dest)
            return {
                "id": spec.model_id,
                "installed": True,
                "path": str(dest),
                "size_mb": round(len(data) / (1024 * 1024), 2),
                "source_url": url,
            }
        except Exception as exc:
            last_err = exc
            if tmp.exists():
                tmp.unlink(missing_ok=True)

    raise RuntimeError(f"下载 {model_id} 失败（请检查网络或代理）: {last_err}")
