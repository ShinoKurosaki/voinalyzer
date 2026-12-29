"""Local-first SQLite history database and private audio vault (~/.voinalyzer/)."""

from __future__ import annotations

import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from .models import AnalysisReport


def get_data_dir() -> Path:
    root = Path.home() / ".voinalyzer"
    root.mkdir(parents=True, exist_ok=True)
    return root


def get_recordings_dir() -> Path:
    d = get_data_dir() / "recordings"
    d.mkdir(parents=True, exist_ok=True)
    return d


def get_db_path() -> Path:
    return get_data_dir() / "voinalyzer.db"


class HistoryStore:
    """Thread-safe lightweight SQLite repository for local voice reports & recordings."""

    def __init__(self, db_path: Optional[Path] = None, recordings_dir: Optional[Path] = None) -> None:
        self.db_path = db_path or get_db_path()
        self.recordings_dir = recordings_dir or get_recordings_dir()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.recordings_dir.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=10.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        return conn

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS sessions (
                    id TEXT PRIMARY KEY,
                    created_at TEXT NOT NULL,
                    label TEXT NOT NULL,
                    target_profile TEXT NOT NULL,
                    target_label_zh TEXT NOT NULL,
                    audio_file_path TEXT NOT NULL,
                    original_filename TEXT NOT NULL,
                    duration_sec REAL,
                    f0_median_hz REAL,
                    vtl_cm REAL,
                    size_score REAL,
                    weight_score REAL,
                    fullness_quadrant TEXT,
                    fullness_label_zh TEXT,
                    strain_risk TEXT,
                    quality_status TEXT,
                    report_json TEXT NOT NULL
                )
                """
            )
            conn.commit()

    def save_audio_bytes(self, content: bytes, original_filename: str) -> tuple[str, Path]:
        session_id = uuid.uuid4().hex[:12]
        suffix = Path(original_filename).suffix.lower() or ".wav"
        if len(suffix) > 8:
            suffix = ".wav"
        dest = self.recordings_dir / f"{session_id}{suffix}"
        dest.write_bytes(content)
        return session_id, dest

    def save_session(
        self,
        session_id: str,
        report: AnalysisReport,
        audio_file_path: Path,
        original_filename: str,
        label: Optional[str] = None,
    ) -> Dict[str, Any]:
        now_iso = datetime.now(timezone.utc).isoformat()
        display_label = (label or "").strip() or Path(original_filename).stem
        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO sessions (
                    id, created_at, label, target_profile, target_label_zh,
                    audio_file_path, original_filename, duration_sec,
                    f0_median_hz, vtl_cm, size_score, weight_score,
                    fullness_quadrant, fullness_label_zh, strain_risk,
                    quality_status, report_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    session_id,
                    now_iso,
                    display_label,
                    report.target_ranges.profile.value,
                    report.target_ranges.label_zh,
                    str(audio_file_path.resolve()),
                    original_filename,
                    report.quality.duration_sec,
                    report.pitch.f0_median_hz,
                    report.resonance.apparent_vtl_cm,
                    report.resonance.size_index_0_100,
                    report.weight.weight_index_0_100,
                    report.fullness.quadrant,
                    report.fullness.quadrant_label_zh,
                    report.stability_health.strain_risk_level,
                    report.quality.status,
                    report.model_dump_json(),
                ),
            )
            conn.commit()
        return self.get_session_summary(session_id) or {"id": session_id}

    def list_sessions(self, limit: int = 100) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT id, created_at, label, target_profile, target_label_zh,
                       original_filename, duration_sec, f0_median_hz, vtl_cm,
                       size_score, weight_score, fullness_quadrant, fullness_label_zh,
                       strain_risk, quality_status
                FROM sessions
                ORDER BY created_at DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return [dict(r) for r in rows]

    def get_session_summary(self, session_id: str) -> Optional[Dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT id, created_at, label, target_profile, target_label_zh,
                       original_filename, duration_sec, f0_median_hz, vtl_cm,
                       size_score, weight_score, fullness_quadrant, fullness_label_zh,
                       strain_risk, quality_status
                FROM sessions WHERE id = ?
                """,
                (session_id,),
            ).fetchone()
        return dict(row) if row else None

    def get_session_detail(self, session_id: str) -> Optional[Dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM sessions WHERE id = ?", (session_id,)).fetchone()
        if not row:
            return None
        report = AnalysisReport.model_validate_json(row["report_json"])
        return {
            "id": row["id"],
            "created_at": row["created_at"],
            "label": row["label"],
            "original_filename": row["original_filename"],
            "audio_file_path": row["audio_file_path"],
            "audio_url": f"/api/history/{row['id']}/audio",
            "report": report,
        }

    def get_audio_path(self, session_id: str) -> Optional[Path]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT audio_file_path FROM sessions WHERE id = ?", (session_id,)
            ).fetchone()
        if not row:
            return None
        p = Path(row["audio_file_path"])
        return p if p.exists() else None

    def rename_session(self, session_id: str, new_label: str) -> bool:
        with self._connect() as conn:
            cur = conn.execute(
                "UPDATE sessions SET label = ? WHERE id = ?", (new_label.strip(), session_id)
            )
            conn.commit()
            return cur.rowcount > 0

    def delete_session(self, session_id: str) -> bool:
        audio_path = self.get_audio_path(session_id)
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM sessions WHERE id = ?", (session_id,))
            conn.commit()
            deleted = cur.rowcount > 0
        if deleted and audio_path is not None and audio_path.exists():
            try:
                # Only delete files stored inside our managed recordings vault
                if self.recordings_dir.resolve() in audio_path.resolve().parents:
                    audio_path.unlink(missing_ok=True)
            except Exception:
                pass
        return deleted

    def clear_all(self) -> int:
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM sessions")
            conn.commit()
            count = cur.rowcount
        if self.recordings_dir.exists():
            for f in self.recordings_dir.iterdir():
                if f.is_file():
                    f.unlink(missing_ok=True)
        return count
