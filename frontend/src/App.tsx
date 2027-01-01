import { useEffect, useRef, useState } from "react";
import {
  Activity,
  ArrowRightLeft,
  ClipboardList,
  Cpu,
  Download,
  FolderOpen,
  Loader2,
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

type TabKey = "live" | "assess" | "report" | "history";

const FALLBACK_TARGETS: Record<string, TargetRanges> = {
  mtf: {
    profile: "mtf",
    label_zh: "女性化",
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
  androgynous: {
    profile: "androgynous",
    label_zh: "中性化",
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
  ftm: {
    profile: "ftm",
    label_zh: "男性化",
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
};

export default function App() {
  const [tab, setTab] = useState<TabKey>("live");
  const [targetProfile, setTargetProfile] = useState<TargetProfile>("mtf");
  const [targets, setTargets] = useState<Record<string, TargetRanges>>(FALLBACK_TARGETS);
  const [history, setHistory] = useState<SessionSummary[]>([]);
  const [currentReport, setCurrentReport] = useState<SessionDetail | null>(null);
  const [refSession, setRefSession] = useState<{ id: string; label: string } | null>(null);
  const [engineReady, setEngineReady] = useState(false);
  const [engineError, setEngineError] = useState<string | null>(null);

  const [modelsOpen, setModelsOpen] = useState(false);
  const [models, setModels] = useState<LocalModelInfo[]>([]);
  const [modelsDir, setModelsDir] = useState<string>("");
  const [busyModelId, setBusyModelId] = useState<string | null>(null);
  const [modelMsg, setModelMsg] = useState<{ type: "ok" | "err"; text: string } | null>(null);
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
        fetchTargets().then(setTargets).catch(() => {});
        refreshHistory();
        refreshModels();
      })
      .catch((e) => {
        if (!active) return;
        setEngineError(e instanceof Error ? e.message : "连接失败");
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
      setModelMsg({ type: "ok", text: `已下载 ${id} (${res.size_mb} MB)` });
      refreshModels();
    } catch (e) {
      setModelMsg({ type: "err", text: e instanceof Error ? e.message : "下载失败" });
    } finally {
      setBusyModelId(null);
    }
  };

  const handleImportModelFile = async (id: string, file: File) => {
    setModelMsg(null);
    setBusyModelId(id);
    try {
      const res = await importLocalModel(id, file);
      setModelMsg({ type: "ok", text: `已导入 ${id} (${res.size_mb} MB)` });
      refreshModels();
    } catch (e) {
      setModelMsg({ type: "err", text: e instanceof Error ? e.message : "导入失败" });
    } finally {
      setBusyModelId(null);
      importTargetRef.current = null;
    }
  };

  const handleDeleteModel = async (id: string) => {
    if (!window.confirm(`删除 ${id}？`)) return;
    setModelMsg(null);
    setBusyModelId(id);
    try {
      await deleteLocalModel(id);
      setModelMsg({ type: "ok", text: `已删除 ${id}` });
      refreshModels();
    } catch (e) {
      setModelMsg({ type: "err", text: e instanceof Error ? e.message : "删除失败" });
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
    { key: "live", label: "实时", icon: Radio },
    { key: "assess", label: "体检", icon: ClipboardList },
    { key: "report", label: "报告", icon: Activity },
    { key: "history", label: "历史", icon: ArrowRightLeft },
  ];

  return (
    <div className="min-h-screen bg-[#0D0E12] text-[#E4E5F0]">
      {/* Quiet Top Bar — zero borders, zero tagline clutter */}
      <header className="sticky top-0 z-20 bg-[#0D0E12]/90 backdrop-blur-md">
        <div className="mx-auto flex max-w-6xl items-center justify-between gap-4 px-5 py-3.5">
          {/* Brand */}
          <div className="flex items-center gap-2.5">
            <svg viewBox="0 0 100 100" className="h-6 w-6" aria-hidden="true">
              <line x1="18" y1="43" x2="18" y2="57" stroke="#A9AAB5" strokeWidth="8.5" strokeLinecap="round" />
              <line x1="34" y1="33" x2="34" y2="67" stroke="#A9AAB5" strokeWidth="9.2" strokeLinecap="round" />
              <line x1="50" y1="20" x2="50" y2="80" stroke="#A9AAB5" strokeWidth="10" strokeLinecap="round" />
              <line x1="66" y1="33" x2="66" y2="67" stroke="#A9AAB5" strokeWidth="9.2" strokeLinecap="round" />
              <line x1="82" y1="43" x2="82" y2="57" stroke="#A9AAB5" strokeWidth="8.5" strokeLinecap="round" />
            </svg>
            <span className="text-lg font-semibold text-[#E4E5F0]">Voinalyzer</span>
          </div>

          {/* Floating Quiet Navigation Pill (Desktop) */}
          <nav className="hidden items-center gap-1 rounded-full bg-[#18191F] p-1 md:flex">
            {navItems.map((item) => {
              const Icon = item.icon;
              const active = tab === item.key;
              return (
                <button
                  key={item.key}
                  onClick={() => setTab(item.key)}
                  className={`flex items-center gap-1.5 rounded-full px-4 py-1.5 text-[13px] font-semibold transition ${
                    active
                      ? "bg-[#B3C6F9]/15 text-[#B3C6F9]"
                      : "text-[#A9AAB5] hover:text-[#E4E5F0]"
                  }`}
                >
                  <Icon className="h-3.5 w-3.5" />
                  {item.label}
                  {item.key === "history" && history.length > 0 && (
                    <span className="ml-0.5 text-[12px] opacity-70">{history.length}</span>
                  )}
                </button>
              );
            })}
          </nav>

          {/* Right Controls: Connected Target Toggle + Models Icon */}
          <div className="flex items-center gap-2">
            <div className="inline-flex gap-[2px] text-[13px]">
              {(
                [
                  { id: "mtf", label: "女性化" },
                  { id: "androgynous", label: "中性化" },
                  { id: "ftm", label: "男性化" },
                ] as const
              ).map((t, idx) => {
                const active = targetProfile === t.id;
                const radius = active
                  ? "rounded-full"
                  : idx === 0
                  ? "rounded-l-full rounded-r-[4px]"
                  : idx === 2
                  ? "rounded-r-full rounded-l-[4px]"
                  : "rounded-[4px]";
                return (
                  <button
                    key={t.id}
                    onClick={() => setTargetProfile(t.id)}
                    className={`px-3 py-1.5 font-semibold transition ${radius} ${
                      active
                        ? "bg-[#B3C6F9] text-[#1D2D52]"
                        : "bg-[#18191F] text-[#A9AAB5] hover:bg-[#23262E] hover:text-[#E4E5F0]"
                    }`}
                  >
                    {t.label}
                  </button>
                );
              })}
            </div>

            {refSession && (
              <span className="fl-pill flex items-center gap-1 text-[#D9C0F2]">
                {refSession.label}
                <button onClick={() => setRefSession(null)} className="opacity-70 hover:opacity-100">
                  <X className="h-3 w-3" />
                </button>
              </span>
            )}

            <button
              onClick={() => {
                refreshModels();
                setModelsOpen(true);
              }}
              className="flex h-9 w-9 items-center justify-center rounded-full bg-[#18191F] text-[#A9AAB5] transition hover:bg-[#23262E] hover:text-[#E4E5F0]"
              title="模型"
            >
              <Cpu className="h-4 w-4" />
            </button>
          </div>
        </div>
      </header>

      {/* Main Content */}
      <main className="mx-auto max-w-6xl px-5 py-4 pb-24 md:pb-10">
        {!engineReady ? (
          <div className="fl-plate flex flex-col items-center justify-center py-28 text-center">
            {engineError ? (
              <>
                <p className="text-[15px] font-medium text-[#FFB4AB]">{engineError}</p>
                <button
                  onClick={() => window.location.reload()}
                  className="fl-btn-primary mt-5 px-6 py-2.5 text-[14px]"
                >
                  重试
                </button>
              </>
            ) : (
              <>
                <Loader2 className="h-7 w-7 animate-spin text-[#B3C6F9]" />
                <p className="mt-4 text-[15px] text-[#A9AAB5]">启动中</p>
              </>
            )}
          </div>
        ) : (
          <>
            {tab === "live" && (
              <LiveMonitorPage targetProfile={targetProfile} targetRanges={activeTargetRanges} />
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

      {/* Mobile Floating Navigation Pill */}
      <div className="fixed inset-x-4 bottom-3 z-30 md:hidden">
        <nav className="grid grid-cols-4 rounded-full bg-[#18191F]/92 p-1 shadow-[0_8px_28px_rgba(0,0,0,0.45)] backdrop-blur-xl">
          {navItems.map((item) => {
            const Icon = item.icon;
            const active = tab === item.key;
            return (
              <button
                key={item.key}
                onClick={() => setTab(item.key)}
                className={`flex flex-col items-center justify-center gap-0.5 rounded-full py-2 text-[11px] font-semibold transition ${
                  active ? "bg-[#B3C6F9]/15 text-[#B3C6F9]" : "text-[#A9AAB5]"
                }`}
              >
                <Icon className="h-4 w-4" />
                {item.label}
              </button>
            );
          })}
        </nav>
      </div>

      {/* Quiet Local Models Sheet */}
      {modelsOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/55 p-4">
          <div className="w-full max-w-xl rounded-[24px] bg-[#18191F] p-6">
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

            <div className="flex items-center justify-between gap-3">
              <h3 className="text-[20px] font-semibold text-[#E4E5F0]">本地模型</h3>
              <div className="flex items-center gap-2">
                <button
                  onClick={() => openLocalModelsDir().catch(() => {})}
                  className="fl-btn-tonal flex items-center gap-1.5 px-3.5 py-1.5 text-[13px]"
                >
                  <FolderOpen className="h-3.5 w-3.5" />
                  目录
                </button>
                <button
                  onClick={() => setModelsOpen(false)}
                  className="flex h-8 w-8 items-center justify-center rounded-full bg-[#23262E] text-[#A9AAB5] hover:text-[#E4E5F0]"
                >
                  <X className="h-4 w-4" />
                </button>
              </div>
            </div>

            {modelsDir && (
              <p className="mt-1 truncate text-[12px] text-[#A9AAB5]/70">{modelsDir}</p>
            )}

            {modelMsg && (
              <p
                className={`mt-3 text-[13px] ${
                  modelMsg.type === "ok" ? "text-[#B3C6F9]" : "text-[#FFB4AB]"
                }`}
              >
                {modelMsg.text}
              </p>
            )}

            <div className="fl-seg-list mt-4 max-h-[60vh] overflow-y-auto">
              {models
                .filter((m) => m.engine_ready)
                .map((m) => (
                  <div
                    key={m.id}
                    className="fl-seg-row flex flex-wrap items-center justify-between gap-3 !bg-[#23262E] px-4 py-3"
                  >
                    <div>
                      <div className="flex items-center gap-2">
                        <span className="text-[14px] font-semibold text-[#E4E5F0]">{m.id}</span>
                        <span className="text-[12px] text-[#A9AAB5]">
                          {m.installed ? `${m.installed_size_mb} MB` : `~${m.size_mb} MB`}
                        </span>
                      </div>
                      <div className="mt-0.5 text-[12px] text-[#A9AAB5]">{m.role_zh}</div>
                    </div>

                    <div className="flex items-center gap-1.5">
                      {m.can_auto_download && !m.installed && (
                        <button
                          disabled={busyModelId !== null}
                          onClick={() => handleDownloadModel(m.id)}
                          className="fl-btn-primary flex items-center gap-1 px-3.5 py-1.5 text-[13px]"
                        >
                          {busyModelId === m.id ? (
                            <Loader2 className="h-3.5 w-3.5 animate-spin" />
                          ) : (
                            <Download className="h-3.5 w-3.5" />
                          )}
                          下载
                        </button>
                      )}
                      {m.can_manual_import && (
                        <button
                          disabled={busyModelId !== null}
                          onClick={() => {
                            importTargetRef.current = m.id;
                            onnxInputRef.current?.click();
                          }}
                          className="fl-btn-tonal flex items-center gap-1 px-3.5 py-1.5 text-[13px]"
                        >
                          <Upload className="h-3.5 w-3.5" />
                          {m.installed ? "替换" : "导入"}
                        </button>
                      )}
                      {m.installed && (
                        <button
                          disabled={busyModelId !== null}
                          onClick={() => handleDeleteModel(m.id)}
                          className="flex h-8 w-8 items-center justify-center rounded-full bg-[#4D1E1E] text-[#FFB4AB]"
                          title="删除"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </button>
                      )}
                    </div>
                  </div>
                ))}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
