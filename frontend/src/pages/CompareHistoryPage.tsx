import { useState } from "react";
import { ArrowRightLeft, BookmarkCheck, Eye, Trash2 } from "lucide-react";
import { compareSessions, deleteSession } from "../api";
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

  const runCompare = async (aId = beforeId, bId = afterId) => {
    if (!aId || !bId || aId === bId) {
      setError("请选择两条不同的历史记录进行 A/B 对比。");
      return;
    }
    setError(null);
    setLoadingCmp(true);
    try {
      const res = await compareSessions(aId, bId);
      setCompareData(res);
    } catch (e) {
      setError(e instanceof Error ? e.message : "对比失败");
    } finally {
      setLoadingCmp(false);
    }
  };

  const handleDelete = async (id: string) => {
    if (!window.confirm("确定彻底删除这条历史记录及本机对应录音文件吗？（删除后无法恢复）")) {
      return;
    }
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
      setError(e instanceof Error ? `删除失败：${e.message}` : "删除失败");
    }
  };

  return (
    <div className="space-y-5">
      {/* A/B Selector Header */}
      <div className="md-card p-4">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h2 className="flex items-center gap-2 text-base font-semibold text-[#F1F3F6]">
              <ArrowRightLeft className="h-4 w-4 text-[#B8BDC7]" />
              历史档案与 A/B 叠加对比
            </h2>
            <p className="mt-1 text-xs text-[#9BA1AD]">
              所有记录保存在本机 SQLite 隐私库中；任选两条录音同屏叠加雷达图、饱满度变化路径与全指标差值。
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <select
              value={beforeId}
              onChange={(e) => setBeforeId(e.target.value)}
              className="rounded-md border border-[#3A3F4A] bg-[#14161A] px-3 py-1.5 text-xs text-[#E4E6EB]"
            >
              <option value="">选择对比前 (A / 基准)...</option>
              {history.map((h) => (
                <option key={h.id} value={h.id}>
                  {h.label} ({h.f0_median_hz ?? "?"}Hz)
                </option>
              ))}
            </select>
            <span className="text-xs text-[#6F7685]">→</span>
            <select
              value={afterId}
              onChange={(e) => setAfterId(e.target.value)}
              className="rounded-md border border-[#3A3F4A] bg-[#14161A] px-3 py-1.5 text-xs text-[#E4E6EB]"
            >
              <option value="">选择对比后 (B / 新录音)...</option>
              {history.map((h) => (
                <option key={h.id} value={h.id}>
                  {h.label} ({h.f0_median_hz ?? "?"}Hz)
                </option>
              ))}
            </select>
            <button
              disabled={loadingCmp || !beforeId || !afterId}
              onClick={() => runCompare()}
              className="md-btn-filled px-3.5 py-1.5 text-xs"
            >
              {loadingCmp ? "对比中..." : "开始 A/B 对比"}
            </button>
          </div>
        </div>
        {error && <p className="mt-2 text-xs text-[#DF8B8B]">{error}</p>}
      </div>

      {/* A/B Overlay Results */}
      {compareData && (
        <div className="md-card space-y-4 p-4">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#2F333C] pb-3">
            <h3 className="text-sm font-semibold text-[#F1F3F6]">
              A/B 叠加对比：{compareData.before.label} → {compareData.after.label}
            </h3>
            <span className="text-xs text-[#9BA1AD]">
              饱满度迁移：{compareData.diff.fullness_before} →{" "}
              <b className="text-[#8AC4A0]">{compareData.diff.fullness_after}</b>
            </span>
          </div>

          <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
            <div className="md-card-low p-3.5 lg:col-span-5">
              <RadarPillarChart
                scores={compareData.after.report.diagnostics.pillar_scores}
                label={`After · ${compareData.after.label}`}
                compareScores={compareData.before.report.diagnostics.pillar_scores}
                compareLabel={`Before · ${compareData.before.label}`}
                height={280}
              />
            </div>

            <div className="md-card-low p-3.5 lg:col-span-7">
              <FullnessMatrixChart
                previous={
                  compareData.before.report.fullness.size_score !== null &&
                  compareData.before.report.fullness.weight_score !== null
                    ? {
                        size: compareData.before.report.fullness.size_score,
                        weight: compareData.before.report.fullness.weight_score,
                        label: "Before (A)",
                        color: "#7E8594",
                      }
                    : null
                }
                current={
                  compareData.after.report.fullness.size_score !== null &&
                  compareData.after.report.fullness.weight_score !== null
                    ? {
                        size: compareData.after.report.fullness.size_score,
                        weight: compareData.after.report.fullness.weight_score,
                        label: "After (B)",
                        color: "#D2D7E0",
                      }
                    : null
                }
                target={compareData.after.report.target_ranges}
                height={280}
              />
            </div>
          </div>

          <div className="overflow-x-auto rounded-md border border-[#32363F]">
            <table className="w-full text-left text-xs">
              <thead className="bg-[#16181C] text-[#8E95A2]">
                <tr>
                  <th className="px-4 py-2.5">指标</th>
                  <th className="px-4 py-2.5 text-right">Before (A)</th>
                  <th className="px-4 py-2.5 text-right">After (B)</th>
                  <th className="px-4 py-2.5 text-right">变化量 (Δ)</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#2B2F37] font-mono">
                {compareData.diff.metrics.map((m) => (
                  <tr key={m.name} className="hover:bg-[#23262D]">
                    <td className="px-4 py-2 font-sans text-[#E4E6EB]">{m.name}</td>
                    <td className="px-4 py-2 text-right text-[#8E95A2]">{m.before ?? "N/A"}</td>
                    <td className="px-4 py-2 text-right text-[#F1F3F6]">{m.after ?? "N/A"}</td>
                    <td
                      className={`px-4 py-2 text-right font-semibold ${
                        m.delta === null
                          ? "text-[#6F7685]"
                          : m.delta > 0
                          ? "text-[#A9C4E2]"
                          : m.delta < 0
                          ? "text-[#C7A2B8]"
                          : "text-[#8E95A2]"
                      }`}
                    >
                      {m.delta === null ? "N/A" : m.delta > 0 ? `+${m.delta}` : `${m.delta}`}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* History List */}
      <div className="md-card overflow-hidden">
        <div className="border-b border-[#2F333C] bg-[#23262D] px-4 py-2.5 text-xs font-semibold text-[#E4E6EB]">
          本地分析记录 ({history.length})
        </div>
        {history.length === 0 ? (
          <div className="p-10 text-center text-xs text-[#8E95A2]">
            暂无本地分析记录，前往「体检」录制或拖入一段音频即可自动归档。
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-[#16181C] text-[#8E95A2]">
                <tr>
                  <th className="px-4 py-2.5">名称 / 时间</th>
                  <th className="px-4 py-2.5">目标</th>
                  <th className="px-4 py-2.5 text-right">F0 (Hz)</th>
                  <th className="px-4 py-2.5 text-right">VTL (cm)</th>
                  <th className="px-4 py-2.5 text-right">Size / Weight</th>
                  <th className="px-4 py-2.5">饱满度</th>
                  <th className="px-4 py-2.5 text-right">操作</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#2B2F37]">
                {history.map((item) => (
                  <tr key={item.id} className="hover:bg-[#23262D]/70">
                    <td className="px-4 py-3">
                      <div className="font-medium text-[#F1F3F6]">{item.label}</div>
                      <div className="text-[11px] text-[#7E8594]">
                        {new Date(item.created_at).toLocaleString("zh-CN")} ·{" "}
                        {item.duration_sec ? `${item.duration_sec.toFixed(1)}s` : ""}
                      </div>
                    </td>
                    <td className="px-4 py-3 text-[#B8BDC7]">{item.target_profile.toUpperCase()}</td>
                    <td className="px-4 py-3 text-right font-mono text-[#E4E6EB]">
                      {item.f0_median_hz ?? "—"}
                    </td>
                    <td className="px-4 py-3 text-right font-mono text-[#C5CBD6]">
                      {item.vtl_cm ?? "—"}
                    </td>
                    <td className="px-4 py-3 text-right font-mono text-[#B8BDC7]">
                      {item.size_score ?? "—"} / {item.weight_score ?? "—"}
                    </td>
                    <td className="px-4 py-3 text-[#C5CBD6]">{item.fullness_label_zh ?? "—"}</td>
                    <td className="px-4 py-3 text-right">
                      <div className="inline-flex items-center gap-1.5">
                        <button
                          onClick={() => onOpenReport(item.id)}
                          className="md-btn-tonal px-2.5 py-1 text-xs"
                          title="查看完整报告"
                        >
                          <Eye className="inline h-3.5 w-3.5" /> 报告
                        </button>
                        <button
                          onClick={() => setBeforeId(item.id)}
                          className={`rounded px-2 py-1 text-xs transition ${
                            beforeId === item.id
                              ? "bg-[#D2D7E0] font-semibold text-[#14161A]"
                              : "bg-[#262930] text-[#B8BDC7] hover:bg-[#303540]"
                          }`}
                        >
                          设为A
                        </button>
                        <button
                          onClick={() => setAfterId(item.id)}
                          className={`rounded px-2 py-1 text-xs transition ${
                            afterId === item.id
                              ? "bg-[#A9C4E2] font-semibold text-[#14161A]"
                              : "bg-[#262930] text-[#B8BDC7] hover:bg-[#303540]"
                          }`}
                        >
                          设为B
                        </button>
                        <button
                          onClick={() => onSetAsReference(item.id, item.label)}
                          className="rounded border border-[#383D47] bg-[#262930] px-2 py-1 text-[#C5CBD6] hover:border-[#6F7685]"
                          title="将此录音作为自定义目标参考音色"
                        >
                          <BookmarkCheck className="inline h-3.5 w-3.5" />
                        </button>
                        <button
                          onClick={() => handleDelete(item.id)}
                          className="rounded border border-[#543438] bg-[#291B1D] px-2 py-1 text-[#DF8B8B] hover:bg-[#362225]"
                          title="彻底删除本地记录与音频"
                        >
                          <Trash2 className="inline h-3.5 w-3.5" />
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
