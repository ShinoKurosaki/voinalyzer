import { useState } from "react";
import {
  Activity,
  AlertTriangle,
  BookmarkCheck,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Download,
  FlaskConical,
  HeartPulse,
  ShieldCheck,
  Sparkles,
} from "lucide-react";
import FullnessMatrixChart from "../components/FullnessMatrixChart";
import RadarPillarChart from "../components/RadarPillarChart";
import TimelineAudioSync from "../components/TimelineAudioSync";
import VowelSpaceChart from "../components/VowelSpaceChart";
import type { SessionDetail } from "../types";

interface Props {
  session: SessionDetail | null;
  onSetAsReference: (id: string, label: string) => void;
  onGoAssess: () => void;
}

const fmt = (v: number | null | undefined, suffix = "") =>
  v === null || v === undefined ? "N/A" : `${v}${suffix}`;

const PRIO_STYLE: Record<string, string> = {
  安全热身: "bg-emerald-500/15 text-emerald-300 border-emerald-500/40",
  "P1 核心优先": "bg-rose-500/15 text-rose-300 border-rose-500/40",
  "P2 关键巩固": "bg-amber-500/15 text-amber-300 border-amber-500/40",
  "P3 细节雕琢": "bg-cyan-500/15 text-cyan-300 border-cyan-500/40",
};

export default function ReportPage({ session, onSetAsReference, onGoAssess }: Props) {
  const [openStyle, setOpenStyle] = useState(true);
  const [openHealth, setOpenHealth] = useState(true);
  const [openAdvanced, setOpenAdvanced] = useState(true);

  if (!session) {
    return (
      <div className="flex flex-col items-center justify-center rounded-2xl border border-slate-800 bg-slate-900/50 py-20 text-center">
        <Activity className="h-12 w-12 text-slate-600" />
        <h3 className="mt-4 text-base font-semibold text-slate-200">尚未选择分析报告</h3>
        <p className="mt-1 text-xs text-slate-400">请先在「体检与导入」录制或上传一段音频，或在「历史记录」中选择以往报告。</p>
        <button
          onClick={onGoAssess}
          className="mt-5 rounded-xl bg-cyan-500 px-5 py-2.5 text-sm font-semibold text-slate-950 hover:bg-cyan-400"
        >
          前往 90 秒体检室
        </button>
      </div>
    );
  }

  const r = session.report;
  const q = r.quality;
  const d = r.diagnostics;
  const interps = d.metric_interpretations;

  const qualityBadge =
    q.status === "good"
      ? "bg-emerald-500/15 text-emerald-300 border-emerald-500/40"
      : q.status === "warn"
      ? "bg-amber-500/15 text-amber-300 border-amber-500/40"
      : "bg-rose-500/15 text-rose-300 border-rose-500/40";

  const exportJson = () => {
    const blob = new Blob([JSON.stringify(r, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `voinalyzer_${session.label || session.id}.json`;
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="space-y-6">
      {/* Header Banner */}
      <div className="rounded-2xl border border-slate-800 bg-slate-900/75 p-5">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <div className="flex flex-wrap items-center gap-2.5">
              <h2 className="text-xl font-bold text-white">{session.label}</h2>
              <span className="rounded-full bg-fuchsia-500/15 px-3 py-0.5 text-xs font-medium text-fuchsia-300">
                {r.target_ranges.label_zh}
              </span>
              <span className={`rounded-full border px-2.5 py-0.5 text-xs font-medium ${qualityBadge}`}>
                录音质检：{q.status === "good" ? "优良" : q.status === "warn" ? "有提醒" : "偏低"}
              </span>
            </div>
            <p className="mt-1.5 font-mono text-xs text-slate-400">
              采样率 {q.original_sample_rate_hz} Hz · 有效频宽 {q.effective_bandwidth_hz.toFixed(0)} Hz · SNR{" "}
              {q.snr_db.toFixed(1)} dB · 纯人声 {q.speech_duration_sec.toFixed(1)}s / 总长 {q.duration_sec.toFixed(1)}s ·{" "}
              VAD: {r.vad_backend === "silero_vad_onnx" ? "Silero ONNX" : "DSP"} · 听觉切片:{" "}
              {r.perceptual?.backend === "wav2vec2_age_gender_onnx" ? "Wav2Vec2 ONNX" : "声学模型"}
            </p>
          </div>

          <div className="flex gap-2">
            <button
              onClick={() => onSetAsReference(session.id, session.label)}
              className="flex items-center gap-1.5 rounded-xl border border-fuchsia-500/40 bg-fuchsia-950/30 px-3 py-2 text-xs font-medium text-fuchsia-200 hover:bg-fuchsia-950/60"
            >
              <BookmarkCheck className="h-3.5 w-3.5" />
              设为自定义参考音色
            </button>
            <button
              onClick={exportJson}
              className="flex items-center gap-1.5 rounded-xl border border-slate-700 bg-slate-800 px-3 py-2 text-xs font-medium text-slate-200 hover:border-cyan-500/50"
            >
              <Download className="h-3.5 w-3.5" />
              导出 JSON
            </button>
          </div>
        </div>

        <p className="mt-4 rounded-xl border border-cyan-500/25 bg-cyan-950/20 px-4 py-3 text-sm leading-relaxed text-cyan-100">
          {d.summary_zh}
        </p>

        {q.warnings.length > 0 && (
          <div className="mt-3 space-y-1.5">
            {q.warnings.map((w, i) => (
              <div
                key={i}
                className="flex items-start gap-2 rounded-lg border border-amber-500/30 bg-amber-950/25 px-3 py-2 text-xs text-amber-200"
              >
                <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                <span>{w}</span>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Top Charts: 6-Pillar Radar + 2D Fullness Quadrant */}
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
        <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-4 lg:col-span-5">
          <h3 className="mb-1 text-sm font-semibold text-slate-200">六大声学支柱总览 (0–100)</h3>
          <RadarPillarChart scores={d.pillar_scores} label={session.label} height={300} />
        </div>

        <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-4 lg:col-span-7">
          <div className="mb-1 flex items-center justify-between">
            <h3 className="text-sm font-semibold text-slate-200">
              二维饱满度象限 (Size × Weight) ·{" "}
              <span className="text-cyan-300">{r.fullness.quadrant_label_zh}</span>
            </h3>
            <span className="font-mono text-xs text-slate-400">
              平衡偏差值 {fmt(r.fullness.balance_gap)}
            </span>
          </div>
          <FullnessMatrixChart
            current={
              r.fullness.size_score !== null && r.fullness.weight_score !== null
                ? {
                    size: r.fullness.size_score,
                    weight: r.fullness.weight_score,
                    label: "本次落点",
                    color: "#22d3ee",
                  }
                : null
            }
            target={r.target_ranges}
            height={300}
          />
        </div>
      </div>

      {/* Interactive Timeline + Click-to-Seek Audio Player + Vowel Space */}
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
        <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-5 lg:col-span-8">
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <h3 className="text-sm font-semibold text-slate-200">时间轴耐力漂移、听觉切片与波形精听</h3>
            <span className="font-mono text-xs text-slate-400">
              漂移/分：音高 {fmt(r.stability_health.f0_drift_st_per_min, " st")} · VTL{" "}
              {fmt(r.stability_health.vtl_drift_cm_per_min, " cm")} · 重量{" "}
              {fmt(r.stability_health.weight_drift_per_min)}
            </span>
          </div>
          <TimelineAudioSync
            timeline={r.stability_health.timeline}
            audioUrl={session.audio_url}
            target={r.target_ranges}
            perceptual={r.perceptual}
            passaggioEvents={r.advanced?.passaggio_events}
          />
        </div>

        <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-5 lg:col-span-4">
          <div className="mb-2 flex items-center justify-between">
            <h3 className="text-sm font-semibold text-slate-200">F1–F2 元音共振峰定位</h3>
            <span className="font-mono text-[11px] text-slate-400">
              VSA {fmt(r.style_prosody.vsa_hz2, " Hz²")}
            </span>
          </div>
          <VowelSpaceChart
            f1Hz={r.resonance.f1_median_hz}
            f2Hz={r.resonance.f2_median_hz}
            vsaHz2={r.style_prosody.vsa_hz2}
            height={300}
          />
          <p className="mt-2 text-[11px] leading-relaxed text-slate-400">
            标准语音学坐标系：F2 越靠左代表舌位越靠前明亮，F1 越靠下代表口腔开口度越大。虚线框为成年男女中文参考元音三角。
          </p>
        </div>
      </div>

      {/* Strengths & Priorities */}
      <div className="grid grid-cols-1 gap-5 md:grid-cols-2">
        <div className="rounded-2xl border border-emerald-500/25 bg-emerald-950/15 p-5">
          <div className="flex items-center gap-2 text-sm font-semibold text-emerald-300">
            <CheckCircle2 className="h-4 w-4" />
            优势与已达标项
          </div>
          <ul className="mt-3 space-y-2 text-sm text-slate-200">
            {d.strengths.map((s, i) => (
              <li key={i} className="leading-relaxed">
                ✓ {s}
              </li>
            ))}
          </ul>
        </div>

        <div className="rounded-2xl border border-amber-500/25 bg-amber-950/15 p-5">
          <div className="flex items-center gap-2 text-sm font-semibold text-amber-300">
            <Sparkles className="h-4 w-4" />
            优先微调项
          </div>
          {d.priorities.length > 0 ? (
            <ul className="mt-3 space-y-2 text-sm text-slate-200">
              {d.priorities.map((p, i) => (
                <li key={i} className="leading-relaxed">
                  → {p}
                </li>
              ))}
            </ul>
          ) : (
            <p className="mt-3 text-sm text-slate-300">核心指标无明显短板，可重点巩固日常长对话稳定度。</p>
          )}
        </div>
      </div>

      {/* Section 1: Core Acoustics Table */}
      <div className="overflow-hidden rounded-2xl border border-slate-800 bg-slate-900/60">
        <div className="border-b border-slate-800 bg-slate-900/90 px-5 py-3 text-sm font-semibold text-cyan-300">
          一、核心感知三元组与饱满度明细
        </div>
        <div className="divide-y divide-slate-800/80 text-sm">
          {[
            {
              title: "音高 (Pitch)",
              val: `中位数 ${fmt(r.pitch.f0_median_hz, " Hz")} ｜ P10–P90: ${fmt(r.pitch.f0_p10_hz)}–${fmt(r.pitch.f0_p90_hz, " Hz")} ｜ 跨度 ${fmt(r.pitch.f0_range_semitones, " 半音")}`,
              desc: interps.pitch,
            },
            {
              title: "声道尺寸 (Size)",
              val: `VTL ${fmt(r.resonance.apparent_vtl_cm, " cm")} ｜ 明亮度 ${fmt(r.resonance.size_index_0_100, "/100")} ｜ F1=${fmt(r.resonance.f1_median_hz)} / F2=${fmt(r.resonance.f2_median_hz)} / F3=${fmt(r.resonance.f3_median_hz)} / F4=${fmt(r.resonance.f4_median_hz)} Hz`,
              desc: interps.resonance,
            },
            {
              title: "声音重量 (Weight)",
              val: `重量 ${fmt(r.weight.weight_index_0_100, "/100")} ｜ 气声 ${fmt(r.weight.breathiness_index_0_100, "/100")} ｜ H1-H2=${fmt(r.weight.h1_h2_db, " dB")} ｜ Alpha=${fmt(r.weight.ltas_alpha_ratio_db, " dB")} ｜ Tilt=${fmt(r.weight.spectral_tilt_db_per_oct, " dB/oct")} ｜ CPPS=${fmt(r.weight.cpps_db, " dB")} ｜ HNR=${fmt(r.weight.hnr_db, " dB")}`,
              desc: interps.weight,
            },
            {
              title: "饱满度 (Fullness)",
              val: `${r.fullness.quadrant_label_zh} (偏差值 ${fmt(r.fullness.balance_gap)})`,
              desc: interps.fullness,
            },
          ].map((row) => (
            <div key={row.title} className="grid grid-cols-1 gap-2 px-5 py-3.5 md:grid-cols-12">
              <div className="font-semibold text-cyan-300 md:col-span-2">{row.title}</div>
              <div className="font-mono text-xs leading-relaxed text-slate-200 md:col-span-4">{row.val}</div>
              <div className="text-xs leading-relaxed text-slate-300 md:col-span-6">{row.desc}</div>
            </div>
          ))}
        </div>
      </div>

      {/* Section 2: Style & Mandarin Prosody (Collapsible) */}
      <div className="overflow-hidden rounded-2xl border border-slate-800 bg-slate-900/60">
        <button
          onClick={() => setOpenStyle((v) => !v)}
          className="flex w-full items-center justify-between border-b border-slate-800 bg-slate-900/90 px-5 py-3 text-sm font-semibold text-cyan-300"
        >
          <span>二、风格、构音与中文语调明细</span>
          {openStyle ? <ChevronUp className="h-4 w-4" /> : <ChevronDown className="h-4 w-4" />}
        </button>
        {openStyle && (
          <div className="divide-y divide-slate-800/80 text-sm">
            {[
              {
                title: "清擦音频谱重心 (COG)",
                val: fmt(r.style_prosody.fricative_cog_hz, " Hz"),
                desc: interps.fricative_cog,
              },
              {
                title: "近似元音空间 (VSA)",
                val: fmt(r.style_prosody.vsa_hz2, " Hz²"),
                desc: interps.vsa,
              },
              {
                title: "起音时间 / 硬起音比",
                val: `${fmt(r.style_prosody.onset_attack_ms, " ms")} / ${
                  r.style_prosody.hard_onset_ratio !== null
                    ? `${(r.style_prosody.hard_onset_ratio * 100).toFixed(1)}%`
                    : "N/A"
                }`,
                desc: interps.onset,
              },
              {
                title: "去字调宏观语调起伏",
                val: fmt(r.style_prosody.macro_intonation_sd_st, " 半音 SD"),
                desc: interps.macro_intonation,
              },
              {
                title: "句尾斜率 / 音高-音量相关",
                val: `${fmt(r.style_prosody.final_pitch_slope_st_per_sec, " st/s")} / ${fmt(r.style_prosody.pitch_intensity_corr)}`,
                desc: interps.final_slope_corr,
              },
              {
                title: "气泡音 / 鼻化度 A1-P0",
                val: `${
                  r.style_prosody.vocal_fry_ratio !== null
                    ? `${(r.style_prosody.vocal_fry_ratio * 100).toFixed(1)}%`
                    : "N/A"
                } / ${fmt(r.style_prosody.nasality_a1_p0_db, " dB")}`,
                desc: interps.fry_nasality,
              },
              {
                title: "节奏 (%V / nPVI)",
                val: `${fmt(r.style_prosody.vowel_duration_ratio_pct, "%")} / ${fmt(r.style_prosody.rhythm_pvi)}`,
                desc: interps.rhythm,
              },
            ].map((row) => (
              <div key={row.title} className="grid grid-cols-1 gap-2 px-5 py-3 md:grid-cols-12">
                <div className="font-medium text-slate-200 md:col-span-3">{row.title}</div>
                <div className="font-mono text-xs text-cyan-200 md:col-span-3">{row.val}</div>
                <div className="text-xs leading-relaxed text-slate-300 md:col-span-6">{row.desc}</div>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Section 3: Stability & Vocal Health */}
      <div className="overflow-hidden rounded-2xl border border-slate-800 bg-slate-900/60">
        <button
          onClick={() => setOpenHealth((v) => !v)}
          className="flex w-full items-center justify-between border-b border-slate-800 bg-slate-900/90 px-5 py-3 text-sm font-semibold text-cyan-300"
        >
          <span className="flex items-center gap-2">
            <HeartPulse className="h-4 w-4" />
            三、稳定性与嗓音健康安全监测
          </span>
          {openHealth ? <ChevronUp className="h-4 w-4" /> : <ChevronDown className="h-4 w-4" />}
        </button>
        {openHealth && (
          <div className="divide-y divide-slate-800/80 text-sm">
            {[
              {
                title: "时间轴漂移 (每分钟)",
                val: `音高 ${fmt(r.stability_health.f0_drift_st_per_min, " st")} ｜ VTL ${fmt(r.stability_health.vtl_drift_cm_per_min, " cm")} ｜ 重量 ${fmt(r.stability_health.weight_drift_per_min)}`,
                desc: interps.drift,
              },
              {
                title: "声带微扰与粗糙度",
                val: `Jitter ${fmt(r.stability_health.jitter_local_pct, "%")} ｜ Shimmer ${fmt(r.stability_health.shimmer_local_pct, "%")} ｜ 粗糙度 ${fmt(r.stability_health.roughness_proxy_0_100, "/100")} ｜ 断层 ${r.stability_health.pitch_break_count} 次`,
                desc: interps.perturbation_roughness,
              },
              {
                title: "风险评级与耐力",
                val: `挤压 ${r.stability_health.strain_risk_level.toUpperCase()} ｜ 漏气 ${r.stability_health.breathiness_risk_level.toUpperCase()} ｜ 最长连续浊音 ${r.stability_health.max_continuous_voiced_sec}s`,
                desc: `${interps.risk_mpt || ""} ${r.stability_health.health_notes.join(" ")}`,
              },
            ].map((row) => (
              <div key={row.title} className="grid grid-cols-1 gap-2 px-5 py-3 md:grid-cols-12">
                <div className="font-medium text-slate-200 md:col-span-3">{row.title}</div>
                <div className="font-mono text-xs text-cyan-200 md:col-span-3">{row.val}</div>
                <div className="text-xs leading-relaxed text-slate-300 md:col-span-6">{row.desc}</div>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Section 3.5: Phase 3 Advanced Acoustics Laboratory (Deep Multi-Layer Cards) */}
      {r.advanced && (
        <div className="overflow-hidden rounded-2xl border border-slate-800 bg-slate-900/60">
          <button
            onClick={() => setOpenAdvanced((v) => !v)}
            className="flex w-full items-center justify-between border-b border-slate-800 bg-slate-900/90 px-5 py-3 text-sm font-semibold text-fuchsia-300"
          >
            <span className="flex items-center gap-2">
              <FlaskConical className="h-4 w-4" />
              四、高阶物理声学实验室（声门逆滤波 · 精细声道几何 · Bark 心理声学 · 呼吸与 VOT · 分句语调落差）
            </span>
            {openAdvanced ? <ChevronUp className="h-4 w-4" /> : <ChevronDown className="h-4 w-4" />}
          </button>
          {openAdvanced && (
            <div className="space-y-3.5 p-5">
              {d.advanced_details && d.advanced_details.length > 0 ? (
                d.advanced_details.map((item) => (
                  <div
                    key={item.key}
                    className="rounded-xl border border-slate-800 bg-slate-950/70 p-4 space-y-2.5"
                  >
                    <div className="flex flex-wrap items-baseline justify-between gap-2 border-b border-slate-800/80 pb-2">
                      <h4 className="text-sm font-bold text-fuchsia-200">{item.title}</h4>
                      <span className="font-mono text-xs font-semibold text-cyan-300">
                        {item.measured_summary}
                      </span>
                    </div>

                    <div className="rounded-lg bg-slate-900/80 px-3 py-1.5 text-[11px] text-slate-400">
                      <span className="font-semibold text-slate-300">参考标尺：</span>
                      {item.reference_scale}
                    </div>

                    <div className="grid grid-cols-1 gap-2.5 text-xs leading-relaxed md:grid-cols-12">
                      <div className="md:col-span-4 rounded-lg border border-slate-800/80 bg-slate-900/40 p-2.5 text-slate-300">
                        <div className="mb-1 text-[11px] font-semibold text-slate-400">声学原理</div>
                        {item.principle_zh}
                      </div>
                      <div className="md:col-span-5 rounded-lg border border-cyan-500/20 bg-cyan-950/15 p-2.5 text-slate-100">
                        <div className="mb-1 text-[11px] font-semibold text-cyan-300">本次交叉深度诊断</div>
                        {item.diagnosis_zh}
                      </div>
                      <div className="md:col-span-3 rounded-lg border border-emerald-500/20 bg-emerald-950/15 p-2.5 text-emerald-100/95">
                        <div className="mb-1 text-[11px] font-semibold text-emerald-300">微调参考</div>
                        {item.tuning_tip_zh}
                      </div>
                    </div>
                  </div>
                ))
              ) : (
                <div className="text-xs text-slate-400">
                  该历史记录由旧版引擎生成，请重新分析音频以获取 Phase 3 四层高阶深度解析。
                </div>
              )}
            </div>
          )}
        </div>
      )}

      {/* Section 4: Detailed Step-by-Step Training Prescription */}
      <div className="space-y-4">
        <div className="flex items-center gap-2">
          <ShieldCheck className="h-5 w-5 text-cyan-400" />
          <h3 className="text-base font-bold text-white">定制实操训练处方（按优先级排序）</h3>
        </div>

        <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
          {d.training_plan.map((ex, idx) => (
            <div
              key={idx}
              className="flex flex-col justify-between rounded-2xl border border-slate-800 bg-slate-900/70 p-5"
            >
              <div className="space-y-3">
                <div className="flex flex-wrap items-center gap-2">
                  <span
                    className={`rounded-full border px-2.5 py-0.5 text-xs font-semibold ${
                      PRIO_STYLE[ex.priority] || "border-slate-700 text-slate-300"
                    }`}
                  >
                    {ex.priority}
                  </span>
                  <h4 className="text-sm font-bold text-white">
                    {idx + 1}. {ex.title}
                  </h4>
                </div>

                <div className="rounded-lg bg-slate-950/70 px-3 py-2 text-xs text-slate-400">
                  <span className="text-slate-300">针对指标：</span>
                  {ex.target_issue}
                </div>

                <p className="text-xs leading-relaxed text-cyan-100/90">
                  <span className="font-semibold text-cyan-300">目标：</span>
                  {ex.goal_zh}
                </p>

                <ol className="space-y-1.5 pl-4 text-xs leading-relaxed text-slate-200 list-decimal">
                  {ex.steps.map((st, i) => (
                    <li key={i}>{st}</li>
                  ))}
                </ol>
              </div>

              <div className="mt-4 space-y-1.5 border-t border-slate-800 pt-3 text-xs">
                <p className="text-emerald-300/95">
                  <span className="font-semibold">自检与避坑：</span>
                  {ex.self_check}
                </p>
                <p className="text-slate-400">
                  <span className="font-semibold text-slate-300">建议频次：</span>
                  {ex.dosage}
                </p>
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
