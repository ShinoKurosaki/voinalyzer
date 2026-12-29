"""Local-first FastAPI + WebSocket backend for Voinalyzer Web & Desktop UI."""

from __future__ import annotations

import asyncio
import json
import mimetypes
import sys
from pathlib import Path
from typing import Any, Dict, Optional

import numpy as np
from fastapi import FastAPI, File, Form, HTTPException, Query, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import __version__
from .model_manager import (
    delete_model,
    download_model,
    get_models_dir,
    import_model_from_path,
    list_model_status,
    open_models_dir,
)
from .models import DEFAULT_TARGET_RANGES, TargetProfile
from .perceptual import clear_perceptual_model_cache
from .vad import clear_vad_model_cache
from .pipeline import analyze_audio, compare_reports
from .realtime import analyze_live_chunk
from .storage import HistoryStore


class RenameRequest(BaseModel):
    label: str


def _project_root() -> Path:
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        return Path(meipass)
    return Path(__file__).resolve().parents[2]


def _resolve_target_profile(raw: str) -> TargetProfile:
    try:
        return TargetProfile(raw.lower())
    except ValueError:
        return TargetProfile.MTF


def create_app(store: Optional[HistoryStore] = None) -> FastAPI:
    history = store or HistoryStore()
    app = FastAPI(
        title="Voinalyzer Local Engine",
        version=__version__,
        description="100% local offline acoustic analysis API for transgender voice training.",
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=[
            "http://127.0.0.1:8765",
            "http://localhost:8765",
            "http://127.0.0.1:5173",
            "http://localhost:5173",
            "tauri://localhost",
            "http://tauri.localhost",
            "https://tauri.localhost",
        ],
        allow_origin_regex=r"^(https?|tauri)://(localhost|127\.0\.0\.1|tauri\.localhost)(:\d+)?$",
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.get("/api/health")
    def health() -> Dict[str, Any]:
        return {
            "status": "ok",
            "version": __version__,
            "privacy_mode": "local_only",
            "models": list_model_status(),
        }

    @app.get("/api/protocol")
    def get_protocol() -> Dict[str, Any]:
        proto_path = _project_root() / "protocols" / "mandarin_90s.json"
        if not proto_path.exists():
            raise HTTPException(status_code=404, detail="Protocol definition not found.")
        return json.loads(proto_path.read_text(encoding="utf-8"))

    @app.get("/api/targets")
    def get_targets() -> Dict[str, Any]:
        return {k.value: v.model_dump() for k, v in DEFAULT_TARGET_RANGES.items()}

    @app.get("/api/models")
    def get_models() -> Dict[str, Any]:
        return {
            "models_dir": str(get_models_dir()),
            "models": list_model_status(),
        }

    @app.post("/api/models/download/{model_id}")
    async def download_local_model(model_id: str) -> Dict[str, Any]:
        try:
            res = await asyncio.to_thread(download_model, model_id)
            clear_perceptual_model_cache()
            clear_vad_model_cache()
            return res
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except Exception as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc

    @app.post("/api/models/import/{model_id}")
    async def import_local_model(
        model_id: str,
        file: UploadFile = File(...),
    ) -> Dict[str, Any]:
        # Stream large ONNX files (up to 1.5+ GB) in 4 MB chunks directly to disk to keep RAM low
        tmp_path = get_models_dir() / f".{model_id}.upload.tmp"
        total_bytes = 0
        try:
            with open(tmp_path, "wb") as out_f:
                while True:
                    chunk = await file.read(4 * 1024 * 1024)
                    if not chunk:
                        break
                    out_f.write(chunk)
                    total_bytes += len(chunk)
            if total_bytes == 0:
                tmp_path.unlink(missing_ok=True)
                raise HTTPException(status_code=400, detail="导入的模型文件为空。")
            res = await asyncio.to_thread(
                import_model_from_path, model_id, tmp_path, file.filename or ""
            )
            clear_perceptual_model_cache()
            clear_vad_model_cache()
            return res
        except HTTPException:
            raise
        except ValueError as exc:
            tmp_path.unlink(missing_ok=True)
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except Exception as exc:
            tmp_path.unlink(missing_ok=True)
            raise HTTPException(status_code=422, detail=f"ONNX 模型校验失败: {exc}") from exc

    @app.delete("/api/models/{model_id}")
    def remove_local_model(model_id: str) -> Dict[str, Any]:
        try:
            res = delete_model(model_id)
            clear_perceptual_model_cache()
            clear_vad_model_cache()
            return res
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/models/open-dir")
    def open_local_models_dir() -> Dict[str, Any]:
        try:
            path = open_models_dir()
            return {"opened": True, "path": path}
        except Exception as exc:
            raise HTTPException(status_code=500, detail=f"无法打开目录: {exc}") from exc

    @app.post("/api/analyze")
    async def analyze_upload(
        file: UploadFile = File(...),
        target: str = Form("mtf"),
        label: Optional[str] = Form(None),
        reference_session_id: Optional[str] = Form(None),
    ) -> Dict[str, Any]:
        content = await file.read()
        if not content:
            raise HTTPException(status_code=400, detail="上传的音频文件为空。")

        filename = file.filename or "recording.wav"
        target_profile = _resolve_target_profile(target)

        ref_path: Optional[Path] = None
        if reference_session_id:
            ref_path = history.get_audio_path(reference_session_id)
            if ref_path is None:
                raise HTTPException(status_code=404, detail="找不到指定的参考音色录音。")

        session_id, saved_path = history.save_audio_bytes(content, filename)
        try:
            report = await asyncio.to_thread(
                analyze_audio,
                saved_path,
                target_profile,
                None,
                ref_path,
            )
        except Exception as exc:
            saved_path.unlink(missing_ok=True)
            raise HTTPException(status_code=422, detail=f"声学分析失败: {exc}") from exc

        summary = history.save_session(
            session_id=session_id,
            report=report,
            audio_file_path=saved_path,
            original_filename=filename,
            label=label,
        )
        return {
            "id": session_id,
            "created_at": summary.get("created_at"),
            "label": summary.get("label"),
            "original_filename": filename,
            "audio_url": f"/api/history/{session_id}/audio",
            "report": report.model_dump(mode="json"),
        }

    @app.get("/api/history")
    def list_history(limit: int = Query(100, ge=1, le=500)) -> Dict[str, Any]:
        return {"items": history.list_sessions(limit=limit)}

    @app.get("/api/history/{session_id}")
    def get_history_item(session_id: str) -> Dict[str, Any]:
        detail = history.get_session_detail(session_id)
        if not detail:
            raise HTTPException(status_code=404, detail="找不到该历史分析记录。")
        return {
            "id": detail["id"],
            "created_at": detail["created_at"],
            "label": detail["label"],
            "original_filename": detail["original_filename"],
            "audio_url": detail["audio_url"],
            "report": detail["report"].model_dump(mode="json"),
        }

    @app.patch("/api/history/{session_id}")
    def rename_history_item(session_id: str, body: RenameRequest) -> Dict[str, Any]:
        if not body.label.strip():
            raise HTTPException(status_code=400, detail="名称不能为空。")
        ok = history.rename_session(session_id, body.label)
        if not ok:
            raise HTTPException(status_code=404, detail="找不到该记录。")
        return {"id": session_id, "label": body.label.strip()}

    @app.get("/api/history/{session_id}/audio")
    def stream_history_audio(session_id: str) -> FileResponse:
        audio_path = history.get_audio_path(session_id)
        if audio_path is None:
            raise HTTPException(status_code=404, detail="找不到本地录音文件。")
        media_type, _ = mimetypes.guess_type(str(audio_path))
        return FileResponse(path=str(audio_path), media_type=media_type or "audio/wav")

    @app.delete("/api/history/{session_id}")
    def delete_history_item(session_id: str) -> Dict[str, Any]:
        ok = history.delete_session(session_id)
        if not ok:
            raise HTTPException(status_code=404, detail="找不到该记录。")
        return {"deleted": True, "id": session_id}

    @app.get("/api/compare")
    def compare_history_items(
        before_id: str = Query(...),
        after_id: str = Query(...),
    ) -> Dict[str, Any]:
        det_a = history.get_session_detail(before_id)
        det_b = history.get_session_detail(after_id)
        if not det_a or not det_b:
            raise HTTPException(status_code=404, detail="对比记录不存在。")
        diff = compare_reports(det_a["report"], det_b["report"])
        return {
            "before": {
                "id": det_a["id"],
                "label": det_a["label"],
                "created_at": det_a["created_at"],
                "audio_url": det_a["audio_url"],
                "report": det_a["report"].model_dump(mode="json"),
            },
            "after": {
                "id": det_b["id"],
                "label": det_b["label"],
                "created_at": det_b["created_at"],
                "audio_url": det_b["audio_url"],
                "report": det_b["report"].model_dump(mode="json"),
            },
            "diff": diff,
        }

    @app.websocket("/ws/live")
    async def live_monitor_ws(
        websocket: WebSocket,
        target: str = Query("mtf"),
        sr: int = Query(16000, ge=8000, le=384000),
    ) -> None:
        await websocket.accept()
        active_target = DEFAULT_TARGET_RANGES.get(
            _resolve_target_profile(target), DEFAULT_TARGET_RANGES[TargetProfile.MTF]
        )
        sample_rate = sr
        ring = np.zeros(0, dtype=np.float32)
        try:
            while True:
                message = await websocket.receive()
                if message["type"] == "websocket.disconnect":
                    break
                if message.get("text"):
                    try:
                        cfg = json.loads(message["text"])
                        if cfg.get("target"):
                            active_target = DEFAULT_TARGET_RANGES.get(
                                _resolve_target_profile(cfg["target"]), active_target
                            )
                        if cfg.get("sr"):
                            sample_rate = max(8000, min(384000, int(cfg["sr"])))
                            ring = np.zeros(0, dtype=np.float32)
                    except Exception:
                        pass
                elif message.get("bytes"):
                    raw = message["bytes"]
                    if len(raw) >= 256 and len(raw) % 4 == 0:
                        arr = np.frombuffer(raw, dtype=np.float32).copy()
                        # Maintain a rolling ~160 ms analysis window regardless of mic sample rate
                        win_samples = max(2048, int(sample_rate * 0.16))
                        ring = np.concatenate([ring, arr])
                        if ring.size > win_samples:
                            ring = ring[-win_samples:]
                        try:
                            res = await asyncio.to_thread(
                                analyze_live_chunk, ring, sample_rate, active_target
                            )
                        except Exception as exc:
                            res = {"voiced": False, "rms_db": -80.0, "clipping": False, "error": str(exc)}
                        try:
                            await websocket.send_json(res)
                        except (WebSocketDisconnect, RuntimeError):
                            break
        except (WebSocketDisconnect, RuntimeError):
            pass

    # Serve built frontend SPA when available (enables single-command `voinalyzer web`)
    dist_dir = _project_root() / "frontend" / "dist"
    if dist_dir.exists() and (dist_dir / "index.html").exists():
        assets_dir = dist_dir / "assets"
        if assets_dir.exists():
            app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

        @app.get("/{full_path:path}")
        def serve_spa(full_path: str) -> FileResponse:
            if full_path.startswith("api/") or full_path.startswith("ws/"):
                raise HTTPException(status_code=404, detail="Not found")
            candidate = dist_dir / full_path
            if full_path and candidate.exists() and candidate.is_file():
                return FileResponse(str(candidate))
            return FileResponse(str(dist_dir / "index.html"))

    return app


app = create_app()
