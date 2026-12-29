import { useEffect, useRef, useState } from "react";
import {
  Activity,
  ArrowRightLeft,
  ClipboardList,
  Cpu,
  Download,
  FolderOpen,
  Loader2,
  Lock,
  Radio,
  Trash2,
  Upload,
  Waves,
  X,
} from "lucide-react";
import {
  deleteLocalModel,
  downloadLocalModel,
  fetchHistory,
  fetchModels,
  fetchSessionDetail,
  fetchTargets,
  importLocalModel,
  initApiBridge,
  isTauriDesktop,
  openLocalModelsDir,
} from "./api";
import AssessmentPage from "./pages/AssessmentPage";
import CompareHistoryPage from "./pages/CompareHistoryPage";
import LiveMonitorPage from "./pages/LiveMonitorPage";
import ReportPage from "./pages/ReportPage";
import type {
  LocalModelInfo,
  SessionDetail,
  SessionSummary,
  TargetProfile,
  TargetRanges,
} from "./types";

type TabKey = "assess" | "live" | "report" | "history";

const FALLBACK_TARGETS: Record<string, TargetRanges> = {
  mtf: {
    profile: "mtf",
    label_zh: "女性化目标区 (MTF)",
    f0_min_hz: 175,
    f0_max_hz: 245,
    vtl_min_cm: 13.5,
    vtl_max_cm: 15.3,
    size_score_min: 62,
    size_score_max: 92,
    weight_score_min: 18,
    weight_score_max: 48,
    fricative_cog_min_hz: 5800,
    fricative_cog_max_hz: 9000,
  },
  ftm: {
    profile: "ftm",
    label_zh: "男性化目标区 (FTM)",
    f0_min_hz: 90,
    f0_max_hz: 145,
    vtl_min_cm: 16.2,
    vtl_max_cm: 18.5,
    size_score_min: 10,
    size_score_max: 42,
    weight_score_min: 55,
    weight_score_max: 85,
    fricative_cog_min_hz: 3500,
    fricative_cog_max_hz: 5800,
  },
  androgynous: {
    profile: "androgynous",
    label_zh: "中性化目标区 (Androgynous)",
    f0_min_hz: 145,
    f0_max_hz: 185,
    vtl_min_cm: 15.0,
    vtl_max_cm: 16.5,
    size_score_min: 42,
    size_score_max: 65,
    weight_score_min: 38,
    weight_score_max: 62,
    fricative_cog_min_hz: 4800,
    fricative_cog_max_hz: 6800,
  },
};

export default function App() {
  const [tab, setTab] = useState<TabKey>("assess");
  const [targetProfile, setTargetProfile] = useState<TargetProfile>("mtf");
  const [targets, setTargets] = useState<Record<string, TargetRanges>>(FALLBACK_TARGETS);
  const [history, setHistory] = useState<SessionSummary[]>([]);
  const [currentReport, setCurrentReport] = useState<SessionDetail | null>(null);
  const [refSession, setRefSession] = useState<{ id: string; label: string } | null>(null);
  const [modelsOpen, setModelsOpen] = useState(false);
  const [models, setModels] = useState<LocalModelInfo[]>([]);
  const [modelsDir, setModelsDir] = useState("");
  const [busyModelId, setBusyModelId] = useState<string | null>(null);
  const [modelMsg, setModelMsg] = useState<{ type: "ok" | "err"; text: string } | null>(null);
  const [engineReady, setEngineReady] = useState(!isTauriDesktop());
  const [engineError, setEngineError] = useState<string | null>(null);
  const onnxInputRef = useRef<HTMLInputElement>(null);
  const importTargetRef = useRef<string | null>(null);

  const refreshHistory = () => {
    fetchHistory()
      .then(setHistory)
      .catch(() => {});
  };

  const refreshModels = () => {
    fetchModels()
      .then((res) => {
        setModels(res.models);
        setModelsDir(res.models_dir);
      })
      .catch(() => {});
  };

  useEffect(() => {
    let active = true;
    initApiBridge()
      .then(() => {
        if (!active) return;
        setEngineReady(true);
        fetchTargets()
          .then(setTargets)
          .catch(() => {});
        refreshHistory();
        refreshModels();
      })
      .catch((e) => {
        if (!active) return;
        setEngineError(e instanceof Error ? e.message : "本地声学引擎启动失败");
      });
    return () => {
      active = false;
    };
  }, []);

  const handleDownloadModel = async (id: string) => {
    setModelMsg(null);
    setBusyModelId(id);
    try {
      const res = await downloadLocalModel(id);
      setModelMsg({ type: "ok", text: `✓ 已成功下载并校验 ${id} (${res.size_mb} MB)，下次分析将自动启用！` });
      refreshModels();
    } catch (e) {
      setModelMsg({ type: "err", text: `下载失败：${e instanceof Error ? e.message : "未知错误"}` });
    } finally {
      setBusyModelId(null);
    }
  };

  const handleImportModelFile = async (id: string, file: File) => {
    setModelMsg({
      type: "ok",
      text: `正在流式导入并校验 ${id}（${(file.size / 1024 / 1024).toFixed(1)} MB），请稍候...`,
    });
    setBusyModelId(id);
    try {
      const res = await importLocalModel(id, file);
      setModelMsg({ type: "ok", text: `✓ 已校验并导入 ${id} (${res.size_mb} MB)，下次分析将自动启用！` });
      refreshModels();
    } catch (e) {
      setModelMsg({ type: "err", text: `导入失败：${e instanceof Error ? e.message : "未知错误"}` });
    } finally {
      setBusyModelId(null);
      importTargetRef.current = null;
    }
  };

  const handleDeleteModel = async (id: string) => {
    if (!window.confirm(`确定删除本地模型 ${id} 吗？（删除后将自动切回 0 参数物理 DSP 引擎）`)) {
      return;
    }
    setModelMsg(null);
    setBusyModelId(id);
    try {
      await deleteLocalModel(id);
      setModelMsg({ type: "ok", text: `已删除本地模型 ${id}。` });
      refreshModels();
    } catch (e) {
      setModelMsg({ type: "err", text: `删除失败：${e instanceof Error ? e.message : "未知错误"}` });
    } finally {
      setBusyModelId(null);
    }
  };

  const openReport = async (id: string) => {
    try {
      const detail = await fetchSessionDetail(id);
      setCurrentReport(detail);
      setTab("report");
    } catch {
      refreshHistory();
    }
  };

  const activeTargetRanges = targets[targetProfile] ?? FALLBACK_TARGETS.mtf;

  const navItems: Array<{ key: TabKey; label: string; icon: typeof Radio }> = [
    { key: "live", label: "实时练声台", icon: Radio },
    { key: "assess", label: "90秒体检与导入", icon: ClipboardList },
    { key: "report", label: "全景诊断报告", icon: Activity },
    { key: "history", label: "历史与 A/B 对比", icon: ArrowRightLeft },
  ];

  return (
    <div className="min-h-screen bg-[#060913] text-slate-100">
      {/* Top Studio Header */}
      <header className="sticky top-0 z-20 border-b border-slate-800/80 bg-[#060913]/90 backdrop-blur">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-4 px-5 py-3">
          <div className="flex items-center gap-3">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-cyan-500 to-fuchsia-500 text-slate-950">
              <Waves className="h-5 w-5" />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <h1 className="text-base font-bold tracking-tight text-white">Voinalyzer</h1>
                <span className="rounded bg-slate-800 px-1.5 py-0.5 font-mono text-[10px] text-cyan-300">
                  {isTauriDesktop() ? "Desktop" : "Web Lab"}
                </span>
              </div>
              <div className="flex items-center gap-1 text-[11px] text-emerald-400">
                <Lock className="h-3 w-3" />
                100% 本地离线运算 · 录音不出本机
              </div>
            </div>
          </div>

          {/* Nav Pills */}
          <nav className="flex flex-wrap items-center gap-1.5 rounded-xl border border-slate-800 bg-slate-900/70 p-1">
            {navItems.map((item) => {
              const Icon = item.icon;
              const active = tab === item.key;
              return (
                <button
                  key={item.key}
                  onClick={() => setTab(item.key)}
                  className={`flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium transition ${
                    active
                      ? "bg-cyan-500 text-slate-950 font-semibold"
                      : "text-slate-300 hover:bg-slate-800 hover:text-white"
                  }`}
                >
                  <Icon className="h-3.5 w-3.5" />
                  {item.label}
                  {item.key === "history" && history.length > 0 && (
                    <span
                      className={`rounded-full px-1.5 text-[10px] ${
                        active ? "bg-slate-950/20 text-slate-950" : "bg-slate-800 text-slate-400"
                      }`}
                    >
                      {history.length}
                    </span>
                  )}
                </button>
              );
            })}
          </nav>

          {/* Target Profile Selector */}
          <div className="flex items-center gap-2">
            <div className="flex rounded-xl border border-slate-800 bg-slate-900/70 p-1 text-xs">
              {(
                [
                  { id: "mtf", label: "女性化 MTF" },
                  { id: "androgynous", label: "中性化" },
                  { id: "ftm", label: "男性化 FTM" },
                ] as const
              ).map((t) => (
                <button
                  key={t.id}
                  onClick={() => setTargetProfile(t.id)}
                  className={`rounded-lg px-2.5 py-1 transition ${
                    targetProfile === t.id
                      ? "bg-fuchsia-500 text-slate-950 font-semibold"
                      : "text-slate-400 hover:text-slate-200"
                  }`}
                >
                  {t.label}
                </button>
              ))}
            </div>

            <button
              onClick={() => {
                refreshModels();
                setModelsOpen(true);
              }}
              className="flex items-center gap-1 rounded-xl border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs text-slate-300 transition hover:border-cyan-500/60 hover:text-cyan-200"
              title="管理本地 ONNX AI 增强模型"
            >
              <Cpu className="h-3.5 w-3.5 text-cyan-400" />
              本地模型
            </button>

            {refSession && (
              <span className="flex items-center gap-1 rounded-lg border border-fuchsia-500/40 bg-fuchsia-950/40 px-2 py-1 text-[11px] text-fuchsia-200">
                参考：{refSession.label}
                <button onClick={() => setRefSession(null)} title="清除自定义参考音色">
                  <X className="h-3 w-3" />
                </button>
              </span>
            )}
          </div>
        </div>
      </header>

      {/* Main Content */}
      <main className="mx-auto max-w-7xl px-5 py-6">
        {!engineReady ? (
          <div className="flex flex-col items-center justify-center rounded-2xl border border-slate-800 bg-slate-900/60 py-24 text-center">
            {engineError ? (
              <>
                <p className="text-base font-semibold text-rose-300">{engineError}</p>
                <button
                  onClick={() => window.location.reload()}
                  className="mt-4 rounded-xl bg-cyan-500 px-4 py-2 text-xs font-semibold text-slate-950"
                >
                  重新连接引擎
                </button>
              </>
            ) : (
              <>
                <Loader2 className="h-10 w-10 animate-spin text-cyan-400" />
                <p className="mt-4 text-sm font-semibold text-slate-200">
                  正在本机启动 Voinalyzer 离线声学引擎...
                </p>
                <p className="mt-1 text-xs text-slate-400">
                  首次冷启动约需 2–4 秒，所有计算与录音均在本机完成
                </p>
              </>
            )}
          </div>
        ) : (
          <>
            {tab === "live" && (
              <LiveMonitorPage
                targetProfile={targetProfile}
                targetRanges={activeTargetRanges}
              />
            )}
            {tab === "assess" && (
              <AssessmentPage
                targetProfile={targetProfile}
                referenceSessionId={refSession?.id ?? null}
                referenceLabel={refSession?.label ?? null}
                onAnalysisComplete={(detail) => {
                  setCurrentReport(detail);
                  refreshHistory();
                  setTab("report");
                }}
              />
            )}
            {tab === "report" && (
              <ReportPage
                session={currentReport}
                onSetAsReference={(id, label) => setRefSession({ id, label })}
                onGoAssess={() => setTab("assess")}
              />
            )}
            {tab === "history" && (
              <CompareHistoryPage
                history={history}
                onRefresh={refreshHistory}
                onOpenReport={openReport}
                onSetAsReference={(id, label) => {
                  setRefSession({ id, label });
                  setTab("assess");
                }}
                onDeleted={(deletedId) => {
                  if (refSession?.id === deletedId) setRefSession(null);
                  if (currentReport?.id === deletedId) setCurrentReport(null);
                }}
              />
            )}
          </>
        )}
      </main>

      {/* Local ONNX Models Manager Modal */}
      {modelsOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4 backdrop-blur-sm">
          <div className="w-full max-w-2xl rounded-2xl border border-slate-700 bg-slate-900 p-5 shadow-2xl">
            <input
              ref={onnxInputRef}
              type="file"
              accept=".onnx"
              className="hidden"
              onChange={(e) => {
                const f = e.target.files?.[0];
                e.target.value = "";
                if (f && importTargetRef.current) {
                  handleImportModelFile(importTargetRef.current, f);
                }
              }}
            />

            <div className="flex items-start justify-between gap-3 border-b border-slate-800 pb-3">
              <div>
                <h3 className="flex items-center gap-2 text-base font-bold text-white">
                  <Cpu className="h-4 w-4 text-cyan-400" />
                  本地 ONNX 增强模型管理器
                </h3>
                <p className="mt-0.5 font-mono text-[11px] text-slate-400">
                  本地目录：{modelsDir || "~/.voinalyzer/models/"}
                </p>
              </div>
              <div className="flex items-center gap-2">
                <button
                  onClick={() => openLocalModelsDir().catch(() => {})}
                  className="flex items-center gap-1 rounded-lg border border-slate-700 bg-slate-800 px-2.5 py-1 text-xs text-slate-200 hover:border-cyan-500/60"
                >
                  <FolderOpen className="h-3.5 w-3.5 text-cyan-400" />
                  打开目录
                </button>
                <button
                  onClick={() => setModelsOpen(false)}
                  className="rounded-lg p-1 text-slate-400 hover:bg-slate-800 hover:text-white"
                >
                  <X className="h-5 w-5" />
                </button>
              </div>
            </div>

            {modelMsg && (
              <div
                className={`mt-3 rounded-lg border px-3 py-2 text-xs ${
                  modelMsg.type === "ok"
                    ? "border-cyan-500/30 bg-cyan-950/30 text-cyan-200"
                    : "border-rose-500/40 bg-rose-950/40 text-rose-200"
                }`}
              >
                {modelMsg.text}
              </div>
            )}

            <div className="mt-4 max-h-[65vh] space-y-4 overflow-y-auto pr-1">
              {/* Group 1: Ready ONNX Engines */}
              <div className="space-y-2.5">
                <div className="text-xs font-semibold text-cyan-300">
                  已接入 ONNX 神经引擎（支持自动校验导入 / 删除，未装时 DSP 自动接管）
                </div>
                {models
                  .filter((m) => m.engine_ready)
                  .map((m) => (
                    <div
                      key={m.id}
                      className="rounded-xl border border-slate-700/80 bg-slate-950/75 p-3.5 space-y-2"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-3">
                        <div>
                          <div className="flex items-center gap-2">
                            <span className="font-mono text-xs font-bold text-cyan-300">{m.id}</span>
                            <span className="rounded bg-slate-800 px-1.5 py-0.5 text-[10px] text-slate-300">
                              {m.tier} · {m.params} · ~{m.size_mb} MB
                            </span>
                            {m.installed && (
                              <span className="rounded-full border border-emerald-500/40 bg-emerald-500/15 px-2 py-0.5 text-[10px] font-semibold text-emerald-300">
                                已启用 ({m.installed_size_mb} MB)
                              </span>
                            )}
                          </div>
                          <div className="mt-1 text-xs text-slate-200">{m.role_zh}</div>
                        </div>

                        <div className="flex flex-wrap items-center gap-1.5">
                          {m.can_auto_download && !m.installed && (
                            <button
                              disabled={busyModelId !== null}
                              onClick={() => handleDownloadModel(m.id)}
                              className="flex items-center gap-1 rounded-lg bg-cyan-500 px-2.5 py-1.5 text-xs font-semibold text-slate-950 hover:bg-cyan-400 disabled:opacity-40"
                            >
                              {busyModelId === m.id ? (
                                <Loader2 className="h-3.5 w-3.5 animate-spin" />
                              ) : (
                                <Download className="h-3.5 w-3.5" />
                              )}
                              一键下载
                            </button>
                          )}

                          {m.can_manual_import && (
                            <button
                              disabled={busyModelId !== null}
                              onClick={() => {
                                importTargetRef.current = m.id;
                                onnxInputRef.current?.click();
                              }}
                              className="flex items-center gap-1 rounded-lg border border-slate-700 bg-slate-800 px-2.5 py-1.5 text-xs font-medium text-slate-200 hover:border-cyan-500/60 disabled:opacity-40"
                            >
                              {busyModelId === m.id && importTargetRef.current === m.id ? (
                                <Loader2 className="h-3.5 w-3.5 animate-spin" />
                              ) : (
                                <Upload className="h-3.5 w-3.5 text-cyan-400" />
                              )}
                              {m.installed ? "替换 .onnx" : "导入本地 .onnx"}
                            </button>
                          )}

                          {m.installed && (
                            <button
                              disabled={busyModelId !== null}
                              onClick={() => handleDeleteModel(m.id)}
                              className="flex items-center gap-1 rounded-lg border border-rose-500/35 bg-rose-500/15 px-2 py-1.5 text-xs text-rose-300 hover:bg-rose-500/25 disabled:opacity-40"
                              title="删除该本地模型"
                            >
                              <Trash2 className="h-3.5 w-3.5" />
                            </button>
                          )}
                        </div>
                      </div>
                      {m.format_hint_zh && (
                        <div className="text-[11px] text-slate-400">
                          格式要求：{m.format_hint_zh} · 来源参考：<span className="font-mono">{m.repo_hint}</span>
                        </div>
                      )}
                    </div>
                  ))}
              </div>

              {/* Group 2: Roadmap models not yet wired */}
              <div className="space-y-2 border-t border-slate-800 pt-3">
                <div className="text-xs font-semibold text-slate-400">
                  后续扩展路线图（暂未接入 ONNX 推理，当前由 0 参数物理 DSP 引擎运行）
                </div>
                {models
                  .filter((m) => !m.engine_ready)
                  .map((m) => (
                    <div
                      key={m.id}
                      className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-slate-800/80 bg-slate-950/40 px-3.5 py-2.5 opacity-80"
                    >
                      <div>
                        <div className="flex items-center gap-2">
                          <span className="font-mono text-xs text-slate-300">{m.id}</span>
                          <span className="rounded bg-slate-800/80 px-1.5 py-0.5 text-[10px] text-slate-400">
                            {m.tier} · {m.params}
                          </span>
                        </div>
                        <div className="mt-0.5 text-[11px] text-slate-400">{m.role_zh}</div>
                      </div>
                      <span className="rounded-lg bg-slate-800/80 px-2 py-1 text-[11px] text-slate-400">
                        待接入（DSP 运行中）
                      </span>
                    </div>
                  ))}
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
