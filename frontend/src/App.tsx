import { useEffect, useRef, useState } from "react";
import {
  Activity,
  ArrowRightLeft,
  Check,
  ClipboardList,
  Cpu,
  Download,
  FolderOpen,
  Loader2,
  Lock,
  Radio,
  Trash2,
  Upload,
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
      setModelMsg({
        type: "ok",
        text: `已下载并校验 ${id} (${res.size_mb} MB)，下次分析将自动启用。`,
      });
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
      setModelMsg({
        type: "ok",
        text: `已校验并导入 ${id} (${res.size_mb} MB)，下次分析将自动启用。`,
      });
      refreshModels();
    } catch (e) {
      setModelMsg({ type: "err", text: `导入失败：${e instanceof Error ? e.message : "未知错误"}` });
    } finally {
      setBusyModelId(null);
      importTargetRef.current = null;
    }
  };

  const handleDeleteModel = async (id: string) => {
    if (!window.confirm(`确定删除本地模型 ${id} 吗？（删除后自动切回 0 参数物理 DSP 引擎）`)) {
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

  const navItems: Array<{ key: TabKey; label: string; shortLabel: string; icon: typeof Radio }> = [
    { key: "live", label: "实时练声台", shortLabel: "实时", icon: Radio },
    { key: "assess", label: "90秒体检与导入", shortLabel: "体检", icon: ClipboardList },
    { key: "report", label: "全景诊断报告", shortLabel: "报告", icon: Activity },
    { key: "history", label: "历史与对比", shortLabel: "历史", icon: ArrowRightLeft },
  ];

  return (
    <div className="min-h-screen bg-[#13161B] text-[#E3E7EE]">
      {/* MD3 Low-Saturation Slate-Gray Top App Bar */}
      <header className="sticky top-0 z-20 border-b border-[#2D3440] bg-[#181C22]/95 backdrop-blur-sm">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-3 px-4 py-2.5 md:px-6">
          {/* Brand */}
          <div className="flex items-center gap-2.5">
            <div className="flex h-8 w-8 items-center justify-center rounded-md border border-[#D4D8E0] bg-white shadow-xs">
              <svg viewBox="0 0 100 100" className="h-6 w-6" aria-hidden="true">
                <line x1="23" y1="45" x2="23" y2="55" stroke="#949496" strokeWidth="7" strokeLinecap="round" />
                <line x1="36.5" y1="36" x2="36.5" y2="64" stroke="#949496" strokeWidth="7.8" strokeLinecap="round" />
                <line x1="50" y1="25" x2="50" y2="75" stroke="#949496" strokeWidth="8.6" strokeLinecap="round" />
                <line x1="63.5" y1="36" x2="63.5" y2="64" stroke="#949496" strokeWidth="7.8" strokeLinecap="round" />
                <line x1="77" y1="45" x2="77" y2="55" stroke="#949496" strokeWidth="7" strokeLinecap="round" />
              </svg>
            </div>
            <div>
              <div className="flex items-center gap-2">
                <h1 className="text-sm font-semibold tracking-tight text-[#F1F3F6]">Voinalyzer</h1>
                <span className="rounded border border-[#383D47] bg-[#23262C] px-1.5 py-0.5 font-mono text-[10px] text-[#9BA1AD]">
                  {isTauriDesktop() ? "Desktop" : "Local Lab"}
                </span>
              </div>
              <div className="hidden items-center gap-1 text-[11px] text-[#8AC4A0] sm:flex">
                <Lock className="h-2.5 w-2.5" />
                100% 本地离线 · 音频不出本机
              </div>
            </div>
          </div>

          {/* Desktop MD3 Navigation Tabs */}
          <nav className="hidden items-center gap-1 rounded-md border border-[#303744] bg-[#14181E] p-1 md:flex">
            {navItems.map((item) => {
              const Icon = item.icon;
              const active = tab === item.key;
              return (
                <button
                  key={item.key}
                  onClick={() => setTab(item.key)}
                  className={`flex items-center gap-1.5 rounded px-3 py-1.5 text-xs font-medium transition ${
                    active
                      ? "bg-[#2B3746] text-[#E2ECF7]"
                      : "text-[#9AA4B4] hover:bg-[#222832] hover:text-[#E3E7EE]"
                  }`}
                >
                  <Icon className="h-3.5 w-3.5" />
                  {item.label}
                  {item.key === "history" && history.length > 0 && (
                    <span className="rounded bg-[#22252C] px-1.5 py-0.5 font-mono text-[10px] text-[#B8BDC7]">
                      {history.length}
                    </span>
                  )}
                </button>
              );
            })}
          </nav>

          {/* Right Controls: MD3 Segmented Target Button + Models */}
          <div className="flex flex-wrap items-center gap-2">
            <div className="inline-flex overflow-hidden rounded-md border border-[#384150] bg-[#14181E] text-xs">
              {(
                [
                  { id: "mtf", label: "女性化" },
                  { id: "androgynous", label: "中性化" },
                  { id: "ftm", label: "男性化" },
                ] as const
              ).map((t, idx) => {
                const active = targetProfile === t.id;
                return (
                  <button
                    key={t.id}
                    onClick={() => setTargetProfile(t.id)}
                    className={`flex items-center gap-1 px-2.5 py-1.5 transition ${
                      idx > 0 ? "border-l border-[#384150]" : ""
                    } ${
                      active
                        ? "bg-[#2B3746] font-semibold text-[#E2ECF7]"
                        : "text-[#9AA4B4] hover:bg-[#222832] hover:text-[#E3E7EE]"
                    }`}
                  >
                    {active && <Check className="h-3 w-3 text-[#9CB4CC]" />}
                    {t.label}
                  </button>
                );
              })}
            </div>

            <button
              onClick={() => {
                refreshModels();
                setModelsOpen(true);
              }}
              className="md-btn-tonal flex items-center gap-1.5 px-2.5 py-1.5 text-xs"
              title="管理本地 ONNX 增强模型"
            >
              <Cpu className="h-3.5 w-3.5 text-[#B8BDC7]" />
              <span className="hidden sm:inline">本地模型</span>
            </button>

            {refSession && (
              <span className="flex items-center gap-1 rounded border border-[#474D59] bg-[#262930] px-2 py-1 text-[11px] text-[#E4E6EB]">
                参考：{refSession.label}
                <button
                  onClick={() => setRefSession(null)}
                  className="text-[#9BA1AD] hover:text-white"
                  title="清除自定义参考音色"
                >
                  <X className="h-3 w-3" />
                </button>
              </span>
            )}
          </div>
        </div>
      </header>

      {/* Main Content (bottom padding reserves space for mobile MD3 navigation bar) */}
      <main className="mx-auto max-w-7xl px-4 py-5 pb-24 md:px-6 md:pb-8">
        {!engineReady ? (
          <div className="md-card flex flex-col items-center justify-center py-24 text-center">
            {engineError ? (
              <>
                <p className="text-sm font-semibold text-[#DF8B8B]">{engineError}</p>
                <button
                  onClick={() => window.location.reload()}
                  className="md-btn-filled mt-4 px-4 py-2 text-xs"
                >
                  重新连接引擎
                </button>
              </>
            ) : (
              <>
                <Loader2 className="h-8 w-8 animate-spin text-[#B8BDC7]" />
                <p className="mt-4 text-sm font-medium text-[#E4E6EB]">
                  正在本机启动 Voinalyzer 离线声学引擎...
                </p>
                <p className="mt-1 text-xs text-[#8E95A2]">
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

      {/* Mobile MD3 Bottom Navigation Bar (Android-ready) */}
      <nav className="fixed inset-x-0 bottom-0 z-30 border-t border-[#2B2F37] bg-[#181A1E]/98 px-2 py-1.5 backdrop-blur md:hidden">
        <div className="grid grid-cols-4 gap-1">
          {navItems.map((item) => {
            const Icon = item.icon;
            const active = tab === item.key;
            return (
              <button
                key={item.key}
                onClick={() => setTab(item.key)}
                className="flex flex-col items-center justify-center gap-1 py-1 text-[11px]"
              >
                <span
                  className={`flex h-7 w-12 items-center justify-center rounded-md transition ${
                    active ? "bg-[#303540] text-[#F1F3F6]" : "text-[#8E95A2]"
                  }`}
                >
                  <Icon className="h-4 w-4" />
                </span>
                <span className={active ? "font-semibold text-[#F1F3F6]" : "text-[#8E95A2]"}>
                  {item.shortLabel}
                </span>
              </button>
            );
          })}
        </div>
      </nav>

      {/* MD3 Local ONNX Models Manager Dialog */}
      {modelsOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/65 p-4 backdrop-blur-xs">
          <div className="w-full max-w-2xl rounded-lg border border-[#3A3F4A] bg-[#1E2025] p-5 shadow-2xl">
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

            <div className="flex items-start justify-between gap-3 border-b border-[#2F333C] pb-3.5">
              <div>
                <h3 className="flex items-center gap-2 text-base font-semibold text-[#F1F3F6]">
                  <Cpu className="h-4 w-4 text-[#B8BDC7]" />
                  本地 ONNX 增强模型管理器
                </h3>
                <p className="mt-1 font-mono text-[11px] text-[#8E95A2]">
                  目录：{modelsDir || "~/.voinalyzer/models/"}
                </p>
              </div>
              <div className="flex items-center gap-2">
                <button
                  onClick={() => openLocalModelsDir().catch(() => {})}
                  className="md-btn-tonal flex items-center gap-1.5 px-2.5 py-1.5 text-xs"
                >
                  <FolderOpen className="h-3.5 w-3.5" />
                  打开目录
                </button>
                <button
                  onClick={() => setModelsOpen(false)}
                  className="rounded-md p-1.5 text-[#9BA1AD] hover:bg-[#2B2F38] hover:text-white"
                >
                  <X className="h-4 w-4" />
                </button>
              </div>
            </div>

            {modelMsg && (
              <div
                className={`mt-3 rounded-md border px-3 py-2 text-xs ${
                  modelMsg.type === "ok"
                    ? "border-[#354B3E] bg-[#1C2721] text-[#A4D4B7]"
                    : "border-[#543438] bg-[#291B1D] text-[#E6A3A3]"
                }`}
              >
                {modelMsg.text}
              </div>
            )}

            <div className="mt-4 max-h-[65vh] space-y-4 overflow-y-auto pr-1">
              <div className="space-y-2.5">
                <div className="text-xs font-semibold text-[#C5CBD6]">
                  已接入 ONNX 神经引擎（支持自动校验导入 / 删除，未装时 DSP 自动接管）
                </div>
                {models
                  .filter((m) => m.engine_ready)
                  .map((m) => (
                    <div
                      key={m.id}
                      className="space-y-2 rounded-md border border-[#32363F] bg-[#16181C] p-3.5"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-3">
                        <div>
                          <div className="flex flex-wrap items-center gap-2">
                            <span className="font-mono text-xs font-semibold text-[#F1F3F6]">
                              {m.id}
                            </span>
                            <span className="rounded bg-[#262930] px-1.5 py-0.5 text-[10px] text-[#9BA1AD]">
                              {m.tier} · {m.params} · ~{m.size_mb} MB
                            </span>
                            {m.installed && (
                              <span className="rounded border border-[#354B3E] bg-[#1C2721] px-1.5 py-0.5 text-[10px] font-medium text-[#8AC4A0]">
                                已启用 ({m.installed_size_mb} MB)
                              </span>
                            )}
                          </div>
                          <div className="mt-1 text-xs text-[#C5CBD6]">{m.role_zh}</div>
                        </div>

                        <div className="flex flex-wrap items-center gap-1.5">
                          {m.can_auto_download && !m.installed && (
                            <button
                              disabled={busyModelId !== null}
                              onClick={() => handleDownloadModel(m.id)}
                              className="md-btn-filled flex items-center gap-1 px-2.5 py-1.5 text-xs"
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
                              className="md-btn-tonal flex items-center gap-1 px-2.5 py-1.5 text-xs"
                            >
                              {busyModelId === m.id && importTargetRef.current === m.id ? (
                                <Loader2 className="h-3.5 w-3.5 animate-spin" />
                              ) : (
                                <Upload className="h-3.5 w-3.5" />
                              )}
                              {m.installed ? "替换 .onnx" : "导入本地 .onnx"}
                            </button>
                          )}

                          {m.installed && (
                            <button
                              disabled={busyModelId !== null}
                              onClick={() => handleDeleteModel(m.id)}
                              className="flex items-center gap-1 rounded-md border border-[#543438] bg-[#291B1D] px-2 py-1.5 text-xs text-[#DF8B8B] hover:bg-[#362225] disabled:opacity-40"
                              title="删除该本地模型"
                            >
                              <Trash2 className="h-3.5 w-3.5" />
                            </button>
                          )}
                        </div>
                      </div>
                      {m.format_hint_zh && (
                        <div className="text-[11px] text-[#8E95A2]">
                          格式：{m.format_hint_zh} · 参考：<span className="font-mono">{m.repo_hint}</span>
                        </div>
                      )}
                    </div>
                  ))}
              </div>

              <div className="space-y-2 border-t border-[#2F333C] pt-3">
                <div className="text-xs font-semibold text-[#8E95A2]">
                  后续扩展路线图（暂未接入 ONNX 推理，当前由 0 参数物理 DSP 运行）
                </div>
                {models
                  .filter((m) => !m.engine_ready)
                  .map((m) => (
                    <div
                      key={m.id}
                      className="flex flex-wrap items-center justify-between gap-2 rounded-md border border-[#2B2F37] bg-[#16181C]/70 px-3.5 py-2.5"
                    >
                      <div>
                        <div className="flex items-center gap-2">
                          <span className="font-mono text-xs text-[#B8BDC7]">{m.id}</span>
                          <span className="rounded bg-[#23262C] px-1.5 py-0.5 text-[10px] text-[#8E95A2]">
                            {m.tier} · {m.params}
                          </span>
                        </div>
                        <div className="mt-0.5 text-[11px] text-[#8E95A2]">{m.role_zh}</div>
                      </div>
                      <span className="rounded bg-[#23262C] px-2 py-1 text-[11px] text-[#8E95A2]">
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
