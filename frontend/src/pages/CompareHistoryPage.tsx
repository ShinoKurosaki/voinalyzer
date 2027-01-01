import { useEffect, useRef, useState } from "react";
import { BookmarkCheck, Pause, Play, Trash2 } from "lucide-react";
import { compareSessions, deleteSession, resolveApiUrl } from "../api";
import FullnessMatrixChart from "../components/FullnessMatrixChart";
import RadarPillarChart from "../components/RadarPillarChart";
import type { CompareResponse, SessionSummary } from "../types";

interface Props {
  history: SessionSummary[];
  onRefresh: () => void;
  onOpenReport: (id: string) => void;
  onSetAsReference: (id: string, label: string) => void;
  onDeleted: (id: string) => void;
}

export default function CompareHistoryPage({
  history,
  onRefresh,
  onOpenReport,
  onSetAsReference,
  onDeleted,
}: Props) {
  const [beforeId, setBeforeId] = useState<string>("");
  const [afterId, setAfterId] = useState<string>("");
  const [compareData, setCompareData] = useState<CompareResponse | null>(null);
  const [loadingCmp, setLoadingCmp] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [playingId, setPlayingId] = useState<string | null>(null);
  const audioRef = useRef<HTMLAudioElement | null>(null);

  useEffect(() => {
    return () => {
      audioRef.current?.pause();
      audioRef.current = null;
    };
  }, []);

  const togglePlayHistory = (id: string) => {
    if (playingId === id) {
      audioRef.current?.pause();
      setPlayingId(null);
      return;
    }
    audioRef.current?.pause();
    const audio = new Audio(resolveApiUrl(`/api/history/${encodeURIComponent(id)}/audio`));
    audioRef.current = audio;
    audio.onended = () => setPlayingId(null);
    audio.onerror = () => setPlayingId(null);
    setPlayingId(id);
    audio.play().catch(() => setPlayingId(null));
  };

  const runCompare = async (aId = beforeId, bId = afterId) => {
    if (!aId || !bId || aId === bId) {
      setError("请选择两条不同记录");
      return;
    }
    setError(null);
    setLoadingCmp(true);
    try {
      setCompareData(await compareSessions(aId, bId));
    } catch (e) {
      setError(e instanceof Error ? e.message : "对比失败");
    } finally {
      setLoadingCmp(false);
    }
  };

  const handleDelete = async (id: string) => {
    if (!window.confirm("删除这条记录？")) return;
    try {
      await deleteSession(id);
      if (beforeId === id) setBeforeId("");
      if (afterId === id) setAfterId("");
      if (compareData && (compareData.before.id === id || compareData.after.id === id)) {
        setCompareData(null);
      }
      onDeleted(id);
      onRefresh();
    } catch (e) {
      setError(e instanceof Error ? e.message : "删除失败");
    }
  };

  return (
    <div className="space-y-6">
      {/* Compact Compare Bar */}
      <div className="fl-plate flex flex-wrap items-center justify-between gap-3 p-4">
        <div className="flex flex-wrap items-center gap-2">
          <select
            value={beforeId}
            onChange={(e) => setBeforeId(e.target.value)}
            className="h-10 rounded-full bg-[#23262E] px-4 text-[13px] text-[#E4E5F0] focus:outline-none"
          >
            <option value="">基准 A</option>
            {history.map((h) => (
              <option key={h.id} value={h.id}>
                {h.label}
              </option>
            ))}
          </select>
          <span className="text-[13px] text-[#A9AAB5]">→</span>
          <select
            value={afterId}
            onChange={(e) => setAfterId(e.target.value)}
            className="h-10 rounded-full bg-[#23262E] px-4 text-[13px] text-[#E4E5F0] focus:outline-none"
          >
            <option value="">对比 B</option>
            {history.map((h) => (
              <option key={h.id} value={h.id}>
                {h.label}
              </option>
            ))}
          </select>
        </div>

        <button
          disabled={loadingCmp || !beforeId || !afterId}
          onClick={() => runCompare()}
          className="fl-btn-primary h-10 px-5 text-[14px]"
        >
          {loadingCmp ? "对比中" : "对比"}
        </button>
      </div>

      {error && <p className="px-1 text-[13px] text-[#FFB4AB]">{error}</p>}

      {compareData && (
        <div className="space-y-4">
          <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
            <div className="fl-plate p-5 lg:col-span-5">
              <RadarPillarChart
                scores={compareData.after.report.diagnostics.pillar_scores}
                label={compareData.after.label}
                compareScores={compareData.before.report.diagnostics.pillar_scores}
                compareLabel={compareData.before.label}
                height={270}
              />
            </div>
            <div className="fl-plate p-5 lg:col-span-7">
              <FullnessMatrixChart
                previous={
                  compareData.before.report.fullness.size_score !== null &&
                  compareData.before.report.fullness.weight_score !== null
                    ? {
                        size: compareData.before.report.fullness.size_score,
                        weight: compareData.before.report.fullness.weight_score,
                        label: "A",
                        color: "#D9C0F2",
                      }
                    : null
                }
                current={
                  compareData.after.report.fullness.size_score !== null &&
                  compareData.after.report.fullness.weight_score !== null
                    ? {
                        size: compareData.after.report.fullness.size_score,
                        weight: compareData.after.report.fullness.weight_score,
                        label: "B",
                        color: "#B3C6F9",
                      }
                    : null
                }
                target={compareData.after.report.target_ranges}
                height={270}
              />
            </div>
          </div>

          <div className="fl-seg-list">
            {compareData.diff.metrics.map((m) => (
              <div key={m.name} className="fl-seg-row flex items-center justify-between px-4 py-3 text-[14px]">
                <span className="text-[#E4E5F0]">{m.name}</span>
                <div className="flex items-center gap-4 text-[13px]">
                  <span className="text-[#A9AAB5]">{m.before ?? "—"} → {m.after ?? "—"}</span>
                  <span
                    className={`min-w-[52px] text-right font-semibold ${
                      m.delta === null
                        ? "text-[#A9AAB5]/60"
                        : m.delta >= 0
                        ? "text-[#B3C6F9]"
                        : "text-[#D9C0F2]"
                    }`}
                  >
                    {m.delta === null ? "—" : m.delta > 0 ? `+${m.delta}` : `${m.delta}`}
                  </span>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Segmented History Ledger */}
      <section className="space-y-2.5">
        <div className="flex items-baseline justify-between px-1">
          <h3 className="text-[20px] font-semibold text-[#E4E5F0]">记录</h3>
          <span className="text-[13px] text-[#A9AAB5]">{history.length} 条</span>
        </div>

        {history.length === 0 ? (
          <div className="fl-plate py-16 text-center text-[15px] text-[#A9AAB5]">暂无记录</div>
        ) : (
          <div className="fl-seg-list">
            {history.map((item) => (
              <div
                key={item.id}
                onClick={() => onOpenReport(item.id)}
                className="fl-seg-row flex cursor-pointer flex-wrap items-center justify-between gap-3 px-4 py-3.5"
              >
                <div>
                  <div className="text-[15px] font-medium text-[#E4E5F0]">{item.label}</div>
                  <div className="mt-0.5 text-[13px] text-[#A9AAB5]">
                    {item.f0_median_hz ? `${item.f0_median_hz} Hz` : "—"} ·{" "}
                    {item.vtl_cm ? `${item.vtl_cm} cm` : "—"} ·{" "}
                    {item.fullness_label_zh?.split(" (")[0] ?? "—"}
                  </div>
                </div>

                <div
                  className="flex items-center gap-1.5"
                  onClick={(e) => e.stopPropagation()}
                >
                  <button
                    onClick={() => togglePlayHistory(item.id)}
                    className={`flex h-7 w-7 items-center justify-center rounded-full transition ${
                      playingId === item.id
                        ? "bg-[#B3C6F9] text-[#1D2D52]"
                        : "bg-[#23262E] text-[#A9AAB5] hover:text-[#E4E5F0]"
                    }`}
                    title={playingId === item.id ? "暂停" : "播放"}
                  >
                    {playingId === item.id ? (
                      <Pause className="h-3.5 w-3.5" />
                    ) : (
                      <Play className="ml-0.5 h-3.5 w-3.5" />
                    )}
                  </button>
                  <button
                    onClick={() => setBeforeId(item.id)}
                    className={`rounded-full px-3 py-1 text-[12px] font-semibold transition ${
                      beforeId === item.id
                        ? "bg-[#D9C0F2] text-[#1D1528]"
                        : "bg-[#23262E] text-[#A9AAB5] hover:text-[#E4E5F0]"
                    }`}
                  >
                    A
                  </button>
                  <button
                    onClick={() => setAfterId(item.id)}
                    className={`rounded-full px-3 py-1 text-[12px] font-semibold transition ${
                      afterId === item.id
                        ? "bg-[#B3C6F9] text-[#1D2D52]"
                        : "bg-[#23262E] text-[#A9AAB5] hover:text-[#E4E5F0]"
                    }`}
                  >
                    B
                  </button>
                  <button
                    onClick={() => onSetAsReference(item.id, item.label)}
                    className="flex h-7 w-7 items-center justify-center rounded-full bg-[#23262E] text-[#A9AAB5] hover:text-[#E4E5F0]"
                    title="设为参考"
                  >
                    <BookmarkCheck className="h-3.5 w-3.5" />
                  </button>
                  <button
                    onClick={() => handleDelete(item.id)}
                    className="flex h-7 w-7 items-center justify-center rounded-full bg-[#23262E] text-[#A9AAB5] hover:bg-[#4D1E1E] hover:text-[#FFB4AB]"
                    title="删除"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
