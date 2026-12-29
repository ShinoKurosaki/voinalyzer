import type {
  CompareResponse,
  LocalModelInfo,
  ProtocolSpec,
  SessionDetail,
  SessionSummary,
  TargetProfile,
  TargetRanges,
} from "./types";

let apiBase = "";

export function isTauriDesktop(): boolean {
  return typeof window !== "undefined" && "__TAURI_INTERNALS__" in window;
}

export function getApiBase(): string {
  return apiBase;
}

export function resolveApiUrl(path: string): string {
  if (!path) return path;
  if (path.startsWith("http://") || path.startsWith("https://")) return path;
  return `${apiBase}${path}`;
}

export async function initApiBridge(): Promise<string> {
  if (!isTauriDesktop()) {
    apiBase = "";
    return apiBase;
  }

  // Dynamically import Tauri core only in desktop shell so pure web mode has zero overhead
  const { invoke } = await import("@tauri-apps/api/core");
  const baseUrl = await invoke<string>("get_engine_url");
  apiBase = baseUrl.replace(/\/$/, "");

  // Wait up to 25 seconds for bundled Python sidecar cold start
  const deadline = Date.now() + 25_000;
  while (Date.now() < deadline) {
    try {
      const resp = await fetch(`${apiBase}/api/health`);
      if (resp.ok) return apiBase;
    } catch {
      // sidecar still warming up
    }
    await new Promise((r) => setTimeout(r, 300));
  }
  throw new Error("本地声学计算引擎启动超时，请尝试重启 Voinalyzer 桌面端。");
}

async function jsonOrThrow<T>(resp: Response): Promise<T> {
  if (!resp.ok) {
    let detail = `HTTP ${resp.status}`;
    try {
      const body = await resp.json();
      if (body?.detail) detail = body.detail;
    } catch {
      // ignore
    }
    throw new Error(detail);
  }
  return resp.json() as Promise<T>;
}

function patchSessionDetail(detail: SessionDetail): SessionDetail {
  return {
    ...detail,
    audio_url: resolveApiUrl(detail.audio_url),
  };
}

export async function fetchProtocol(): Promise<ProtocolSpec> {
  return jsonOrThrow(await fetch(resolveApiUrl("/api/protocol")));
}

export async function fetchTargets(): Promise<Record<string, TargetRanges>> {
  return jsonOrThrow(await fetch(resolveApiUrl("/api/targets")));
}

export async function fetchHistory(): Promise<SessionSummary[]> {
  const data = await jsonOrThrow<{ items: SessionSummary[] }>(
    await fetch(resolveApiUrl("/api/history"))
  );
  return data.items;
}

export async function fetchSessionDetail(id: string): Promise<SessionDetail> {
  const detail = await jsonOrThrow<SessionDetail>(
    await fetch(resolveApiUrl(`/api/history/${encodeURIComponent(id)}`))
  );
  return patchSessionDetail(detail);
}

export async function analyzeAudioFile(
  file: File | Blob,
  filename: string,
  target: TargetProfile,
  label?: string,
  referenceSessionId?: string | null
): Promise<SessionDetail> {
  const form = new FormData();
  form.append("file", file, filename);
  form.append("target", target);
  if (label && label.trim()) form.append("label", label.trim());
  if (referenceSessionId) form.append("reference_session_id", referenceSessionId);

  const detail = await jsonOrThrow<SessionDetail>(
    await fetch(resolveApiUrl("/api/analyze"), {
      method: "POST",
      body: form,
    })
  );
  return patchSessionDetail(detail);
}

export async function renameSession(id: string, label: string): Promise<void> {
  await jsonOrThrow(
    await fetch(resolveApiUrl(`/api/history/${encodeURIComponent(id)}`), {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ label }),
    })
  );
}

export async function deleteSession(id: string): Promise<void> {
  await jsonOrThrow(
    await fetch(resolveApiUrl(`/api/history/${encodeURIComponent(id)}`), {
      method: "DELETE",
    })
  );
}

export async function compareSessions(
  beforeId: string,
  afterId: string
): Promise<CompareResponse> {
  const qs = new URLSearchParams({ before_id: beforeId, after_id: afterId });
  const data = await jsonOrThrow<CompareResponse>(
    await fetch(resolveApiUrl(`/api/compare?${qs.toString()}`))
  );
  return {
    ...data,
    before: patchSessionDetail(data.before),
    after: patchSessionDetail(data.after),
  };
}

export async function fetchModels(): Promise<{ models_dir: string; models: LocalModelInfo[] }> {
  return jsonOrThrow<{ models_dir: string; models: LocalModelInfo[] }>(
    await fetch(resolveApiUrl("/api/models"))
  );
}

export async function downloadLocalModel(
  modelId: string
): Promise<{ installed: boolean; size_mb: number }> {
  return jsonOrThrow(
    await fetch(resolveApiUrl(`/api/models/download/${encodeURIComponent(modelId)}`), {
      method: "POST",
    })
  );
}

export async function importLocalModel(
  modelId: string,
  file: File
): Promise<{ installed: boolean; size_mb: number }> {
  const form = new FormData();
  form.append("file", file, file.name);
  return jsonOrThrow(
    await fetch(resolveApiUrl(`/api/models/import/${encodeURIComponent(modelId)}`), {
      method: "POST",
      body: form,
    })
  );
}

export async function deleteLocalModel(modelId: string): Promise<{ deleted: boolean }> {
  return jsonOrThrow(
    await fetch(resolveApiUrl(`/api/models/${encodeURIComponent(modelId)}`), {
      method: "DELETE",
    })
  );
}

export async function openLocalModelsDir(): Promise<{ opened: boolean; path: string }> {
  return jsonOrThrow(
    await fetch(resolveApiUrl("/api/models/open-dir"), {
      method: "POST",
    })
  );
}

export function buildLiveWsUrl(target: TargetProfile, sr: number): string {
  if (apiBase) {
    const wsBase = apiBase.replace(/^http:/, "ws:").replace(/^https:/, "wss:");
    return `${wsBase}/ws/live?target=${encodeURIComponent(target)}&sr=${Math.round(sr)}`;
  }
  const proto = window.location.protocol === "https:" ? "wss:" : "ws:";
  const host = window.location.host || "127.0.0.1:8765";
  return `${proto}//${host}/ws/live?target=${encodeURIComponent(target)}&sr=${Math.round(sr)}`;
}
