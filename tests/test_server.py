"""API & WebSocket integration tests for Voinalyzer Phase 2 local server."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient

from voinalyzer.server import create_app
from voinalyzer.storage import HistoryStore
from voinalyzer.synth_fixtures import generate_synthetic_suite


@pytest.fixture(scope="module")
def server_env(tmp_path_factory: pytest.TempPathFactory):
    root = tmp_path_factory.mktemp("voinalyzer_server")
    store = HistoryStore(db_path=root / "test.db", recordings_dir=root / "recordings")
    fixtures = generate_synthetic_suite(root / "fixtures")
    app = create_app(store=store)
    client = TestClient(app)
    return client, fixtures


def test_health_protocol_targets(server_env) -> None:
    client, _ = server_env
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.json()["privacy_mode"] == "local_only"

    proto = client.get("/api/protocol")
    assert proto.status_code == 200
    assert len(proto.json()["steps"]) == 5

    targets = client.get("/api/targets")
    assert targets.status_code == 200
    assert set(targets.json().keys()) >= {"mtf", "ftm", "androgynous"}

    models = client.get("/api/models")
    assert models.status_code == 200
    body = models.json()
    assert "models_dir" in body
    by_id = {m["id"]: m for m in body["models"]}
    assert by_id["silero_vad_v5"]["engine_ready"] is True
    assert by_id["wav2vec2_age_gender"]["engine_ready"] is True
    assert by_id["wav2vec2_age_gender"]["can_manual_import"] is True
    assert by_id["fcpe_pitch"]["engine_ready"] is False
    assert by_id["fcpe_pitch"]["can_manual_import"] is False

    # Reject importing unimplemented roadmap model
    bad_road = client.post(
        "/api/models/import/fcpe_pitch",
        files={"file": ("fcpe.onnx", b"0" * 2048, "application/octet-stream")},
    )
    assert bad_road.status_code == 400

    # Reject corrupted non-ONNX file for ready model
    bad_onnx = client.post(
        "/api/models/import/wav2vec2_age_gender",
        files={"file": ("broken.onnx", b"not_an_onnx_graph" * 200, "application/octet-stream")},
    )
    assert bad_onnx.status_code in (400, 422)


def test_wav2vec2_gender_score_mapping() -> None:
    from voinalyzer.perceptual import _infer_wav2vec2_feminine_score

    class FakeSession:
        def __init__(self, logits):
            self._logits = logits

        def run(self, _out, _feed):
            return [np.array([0.25], dtype=np.float32), np.array([self._logits], dtype=np.float32)]

    audio = np.sin(2 * np.pi * 200.0 * np.arange(16000, dtype=np.float32) / 16000.0).astype(np.float32)
    # Verified audEERING order: [female, male, child]
    s_fem = _infer_wav2vec2_feminine_score(FakeSession([2.5, -1.5, -2.0]), "input_values", 1, audio)
    s_masc = _infer_wav2vec2_feminine_score(FakeSession([-1.5, 2.5, -2.0]), "input_values", 1, audio)
    assert s_fem is not None and s_fem > 95.0
    assert s_masc is not None and s_masc < 5.0


def test_analyze_history_audio_compare_delete_flow(server_env) -> None:
    client, fixtures = server_env

    # 1. Analyze masculine fixture
    with open(fixtures["masc_balanced"], "rb") as f:
        r1 = client.post(
            "/api/analyze",
            files={"file": ("masc.wav", f, "audio/wav")},
            data={"target": "mtf", "label": "训练前样本"},
        )
    assert r1.status_code == 200, r1.text
    id1 = r1.json()["id"]
    assert r1.json()["report"]["pitch"]["f0_median_hz"] < 140.0

    # 2. Analyze feminine fixture using id1 or default mtf
    with open(fixtures["fem_balanced"], "rb") as f:
        r2 = client.post(
            "/api/analyze",
            files={"file": ("fem.wav", f, "audio/wav")},
            data={"target": "mtf", "label": "训练后样本"},
        )
    assert r2.status_code == 200, r2.text
    id2 = r2.json()["id"]
    assert r2.json()["report"]["fullness"]["quadrant"] == "balanced_bright"

    # 3. History listing & detail & audio streaming
    hist = client.get("/api/history")
    assert hist.status_code == 200
    ids = [item["id"] for item in hist.json()["items"]]
    assert id1 in ids and id2 in ids

    audio_resp = client.get(f"/api/history/{id2}/audio")
    assert audio_resp.status_code == 200
    assert len(audio_resp.content) > 1000

    # 4. A/B Compare
    cmp_resp = client.get("/api/compare", params={"before_id": id1, "after_id": id2})
    assert cmp_resp.status_code == 200
    assert cmp_resp.json()["diff"]["fullness_after"].startswith("明亮平衡")

    # 5. Rename & Delete
    ren = client.patch(f"/api/history/{id1}", json={"label": "重命名测试"})
    assert ren.status_code == 200
    assert ren.json()["label"] == "重命名测试"

    dele = client.delete(f"/api/history/{id1}")
    assert dele.status_code == 200
    assert client.get(f"/api/history/{id1}").status_code == 404


def test_live_websocket_stream(server_env) -> None:
    client, _ = server_env
    sr = 16000
    t = np.arange(int(0.18 * sr), dtype=np.float32) / sr
    # Synthesize clean 210 Hz harmonic tone
    sig = (
        0.4 * np.sin(2 * np.pi * 210.0 * t)
        + 0.2 * np.sin(2 * np.pi * 420.0 * t)
        + 0.1 * np.sin(2 * np.pi * 630.0 * t)
    ).astype(np.float32)

    with client.websocket_connect(f"/ws/live?target=mtf&sr={sr}") as ws:
        ws.send_bytes(sig.tobytes())
        data = ws.receive_json()
        assert data["voiced"] is True
        assert 195.0 <= data["f0_hz"] <= 225.0
        assert data["in_pitch_target"] is True

    # High sample-rate studio audio interface (192 kHz, 4096-sample chunks) must not fail
    sr_hi = 192000
    chunk_hi = (0.4 * np.sin(2 * np.pi * 210.0 * (np.arange(4096, dtype=np.float32) / sr_hi))).astype(np.float32)
    with client.websocket_connect(f"/ws/live?target=mtf&sr={sr_hi}") as ws:
        for _ in range(5):
            ws.send_bytes(chunk_hi.tobytes())
            res = ws.receive_json()
        assert res["voiced"] is True
        assert 195.0 <= res["f0_hz"] <= 225.0
