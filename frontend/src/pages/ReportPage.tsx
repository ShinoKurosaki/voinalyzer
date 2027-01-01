import { useEffect, useRef, useState } from "react";
import { BookmarkCheck, ChevronDown, Download, Pause, Play } from "lucide-react";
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
  v === null || v === undefined ? "—" : `${v}${suffix}`;

const fmtClock = (sec: number) => {
  const s = Math.max(0, Math.round(sec));
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
};

function LedgerRow({
  title,
  value,
  detail,
  accent,
}: {
  title: string;
  value: string;
  detail?: string;
  accent?: "blue" | "rose" | "neutral";
}) {
  const [open, setOpen] = useState(false);
  const valColor =
    accent === "blue"
      ? "text-[#B3C6F9]"
      : accent === "rose"
      ? "text-[#D9C0F2]"
      : "text-[#A9AAB5]";
  return (
    <div
      onClick={() => detail && setOpen((v) => !v)}
      className={`fl-seg-row px-4 py-3.5 ${detail ? "cursor-pointer" : ""}`}
    >
      <div className="flex items-center justify-between gap-4">
        <span className="text-[15px] font-medium text-[#E4E5F0]">{title}</span>
        <div className="flex items-center gap-2">
          <span className={`text-[13px] font-semibold ${valColor}`}>{value}</span>
          {detail && (
            <ChevronDown
              className={`h-4 w-4 text-[#A9AAB5]/60 transition ${open ? "rotate-180" : ""}`}
            />
          )}
        </div>
      </div>
      {open && detail && (
        <p className="mt-2.5 text-[13px] leading-relaxed text-[#A9AAB5]">{detail}</p>
      )}
    </div>
  );
}

export default function ReportPage({ session, onSetAsReference, onGoAssess }: Props) {
  const audioRef = useRef<HTMLAudioElement>(null);
  const [playing, setPlaying] = useState(false);
  const [curTime, setCurTime] = useState(0);
  const [durTime, setDurTime] = useState(0);

  useEffect(() => {
    setPlaying(false);
    setCurTime(0);
    setDurTime(0);
    if (audioRef.current) {
      audioRef.current.pause();
      audioRef.current.currentTime = 0;
      audioRef.current.load();
    }
  }, [session?.audio_url]);

  if (!session) {
    return (
      <div className="fl-plate flex flex-col items-center justify-center py-24 text-center">
        <p className="text-[20px] font-semibold text-[#E4E5F0]">暂无报告</p>
        <button onClick={onGoAssess} className="fl-btn-primary mt-5 px-6 py-2.5 text-[15px]">
          开始体检
        </button>
      </div>
    );
  }

  const r = session.report;
  const q = r.quality;
  const d = r.diagnostics;
  const interps = d.metric_interpretations;

  const coreVals = [d.pillar_scores.pitch, d.pillar_scores.resonance, d.pillar_scores.weight].filter(
    (x): x is number => typeof x === "number"
  );
  const coreScore = coreVals.length
    ? Math.round(coreVals.reduce((a, b) => a + b, 0) / coreVals.length)
    : 0;

  const exportJson = () => {
    const blob = new Blob([JSON.stringify(r, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `voinalyzer_${session.label || session.id}.json`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const toggleAudio = () => {
    const a = audioRef.current;
    if (!a) return;
    if (playing) {
      a.pause();
    } else {
      a.play().catch(() => {});
    }
  };

  return (
    <div className="space-y-6">
      {/* Featherline Hero Card + Top Audio Playback Bar */}
      <div className="fl-hero space-y-4 p-6">
        <div className="flex flex-wrap items-start justify-between gap-5">
          <div>
            <div className="text-[13px] font-semibold text-[#A9AAB5]">
              {session.label} · {r.target_ranges.label_zh} · {q.speech_duration_sec.toFixed(1)}s
            </div>
            <div className="mt-1.5 flex items-baseline gap-2">
              <span className="text-[46px] font-semibold leading-none text-[#B3C6F9]">
                {coreScore}
              </span>
              <span className="text-[16px] text-[#A9AAB5]/65">/ 100</span>
            </div>
            <div className="mt-3 flex flex-wrap gap-2">
              <span
                className={
                  r.fullness.quadrant.startsWith("balanced") ? "fl-pill-accent" : "fl-pill text-[#D9C0F2]"
                }
              >
                {r.fullness.quadrant_label_zh.split(" (")[0]}
              </span>
              {r.perceptual?.overall_feminine_tendency_0_100 !== null &&
                r.perceptual?.overall_feminine_tendency_0_100 !== undefined && (
                  <span className="fl-pill">
                    听感 {Math.round(r.perceptual.overall_feminine_tendency_0_100)}%
                  </span>
                )}
              {q.warnings.length > 0 && (
                <span className="fl-pill text-[#D9C0F2]">质检提醒 · {q.warnings.length}</span>
              )}
            </div>
          </div>

          <div className="flex items-center gap-2">
            <button
              onClick={() => onSetAsReference(session.id, session.label)}
              className="fl-btn-tonal flex items-center gap-1.5 px-4 py-2 text-[13px]"
            >
              <BookmarkCheck className="h-3.5 w-3.5" />
              设为参考
            </button>
            <button
              onClick={exportJson}
              className="fl-btn-tonal flex items-center gap-1.5 px-4 py-2 text-[13px]"
            >
              <Download className="h-3.5 w-3.5" />
              导出
            </button>
          </div>
        </div>

        {session.audio_url && (
          <div className="flex items-center gap-3 rounded-full bg-[#23262E] py-1.5 pl-2 pr-4">
            <audio
              ref={audioRef}
              src={session.audio_url}
              preload="metadata"
              onPlay={() => setPlaying(true)}
              onPause={() => setPlaying(false)}
              onEnded={() => {
                setPlaying(false);
                setCurTime(0);
              }}
              onTimeUpdate={() => {
                if (audioRef.current) setCurTime(audioRef.current.currentTime);
              }}
              onLoadedMetadata={() => {
                if (audioRef.current && Number.isFinite(audioRef.current.duration)) {
                  setDurTime(audioRef.current.duration);
                }
              }}
            />
            <button
              onClick={toggleAudio}
              className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-[#B3C6F9] text-[#1D2D52] transition hover:brightness-105"
              title={playing ? "暂停" : "播放录音"}
            >
              {playing ? <Pause className="h-4 w-4" /> : <Play className="ml-0.5 h-4 w-4" />}
            </button>
            <input
              type="range"
              min={0}
              max={durTime || q.duration_sec || 1}
              step={0.05}
              value={curTime}
              onChange={(e) => {
                const v = Number(e.target.value);
                setCurTime(v);
                if (audioRef.current) audioRef.current.currentTime = v;
              }}
              className="h-1.5 flex-1 cursor-pointer accent-[#B3C6F9]"
            />
            <span className="shrink-0 text-[13px] font-semibold text-[#A9AAB5]">
              {fmtClock(curTime)} / {fmtClock(durTime || q.duration_sec)}
            </span>
          </div>
        )}
      </div>

      {/* Core Metrics Ledger (tap row to expand diagnosis) */}
      <section className="space-y-2.5">
        <div className="flex items-baseline justify-between px-1">
          <h3 className="text-[20px] font-semibold text-[#E4E5F0]">核心指标</h3>
          <span className="text-[13px] text-[#A9AAB5]">点击展开解读</span>
        </div>
        <div className="fl-seg-list">
          <LedgerRow
            title="音高 F0"
            value={`${fmt(r.pitch.f0_median_hz, " Hz")} · ${fmt(r.pitch.f0_p10_hz)}–${fmt(r.pitch.f0_p90_hz)}`}
            detail={interps.pitch}
            accent="blue"
          />
          <LedgerRow
            title="声道 VTL"
            value={`${fmt(r.resonance.apparent_vtl_cm, " cm")} · 亮度 ${fmt(r.resonance.size_index_0_100)}`}
            detail={interps.resonance}
            accent="blue"
          />
          <LedgerRow
            title="声音重量"
            value={`${fmt(r.weight.weight_index_0_100, " / 100")} · H1*-H2* ${fmt(r.weight.h1_h2_db, " dB")}`}
            detail={interps.weight}
            accent="blue"
          />
          <LedgerRow
            title="饱满度"
            value={r.fullness.quadrant_label_zh.split(" (")[0]}
            detail={interps.fullness}
            accent={r.fullness.quadrant.startsWith("balanced") ? "blue" : "rose"}
          />
        </div>
      </section>

      {/* Visual Charts */}
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
        <div className="fl-plate p-5 lg:col-span-5">
          <h3 className="mb-2 text-[15px] font-semibold text-[#E4E5F0]">六维分布</h3>
          <RadarPillarChart scores={d.pillar_scores} label={session.label} height={280} />
        </div>
        <div className="fl-plate p-5 lg:col-span-7">
          <h3 className="mb-2 text-[15px] font-semibold text-[#E4E5F0]">饱满度象限</h3>
          <FullnessMatrixChart
            current={
              r.fullness.size_score !== null && r.fullness.weight_score !== null
                ? { size: r.fullness.size_score, weight: r.fullness.weight_score, label: "本次", color: "#B3C6F9" }
                : null
            }
            target={r.target_ranges}
            height={280}
          />
        </div>
      </div>

      <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
        <div className="fl-plate p-5 lg:col-span-8">
          <h3 className="mb-3 text-[15px] font-semibold text-[#E4E5F0]">时间趋势</h3>
          <TimelineAudioSync
            timeline={r.stability_health.timeline}
            audioUrl={session.audio_url}
            target={r.target_ranges}
            perceptual={r.perceptual}
            passaggioEvents={r.advanced?.passaggio_events}
          />
        </div>
        <div className="fl-plate p-5 lg:col-span-4">
          <h3 className="mb-2 text-[15px] font-semibold text-[#E4E5F0]">元音空间</h3>
          <VowelSpaceChart
            f1Hz={r.resonance.f1_median_hz}
            f2Hz={r.resonance.f2_median_hz}
            vsaHz2={r.style_prosody.vsa_hz2}
            height={280}
          />
        </div>
      </div>

      {/* Style, Health & Advanced — Compact Segmented Ledger */}
      <section className="space-y-2.5">
        <h3 className="px-1 text-[20px] font-semibold text-[#E4E5F0]">细项数据</h3>
        <div className="fl-seg-list">
          <LedgerRow
            title="共振峰 F1–F4"
            value={`${fmt(r.resonance.f1_median_hz)} / ${fmt(r.resonance.f2_median_hz)} / ${fmt(r.resonance.f3_median_hz)} / ${fmt(r.resonance.f4_median_hz)} Hz`}
          />
          <LedgerRow
            title="清擦音 COG · 元音空间"
            value={`${fmt(r.style_prosody.fricative_cog_hz, " Hz")} · ${fmt(r.style_prosody.vsa_hz2, " Hz²")}`}
            detail={interps.fricative_cog}
          />
          <LedgerRow
            title="语调起伏 · 起音"
            value={`${fmt(r.style_prosody.macro_intonation_sd_st, " st")} · ${fmt(r.style_prosody.onset_attack_ms, " ms")}`}
            detail={interps.macro_intonation}
          />
          <LedgerRow
            title="Jitter · Shimmer · HNR"
            value={`${fmt(r.stability_health.jitter_local_pct, "%")} · ${fmt(r.stability_health.shimmer_local_pct, "%")} · ${fmt(r.weight.hnr_db, " dB")}`}
            detail={interps.perturbation_roughness}
          />
          <LedgerRow
            title="时间漂移 · 断层"
            value={`${fmt(r.stability_health.f0_drift_st_per_min, " st/分")} · ${r.stability_health.pitch_break_count} 次`}
            detail={interps.drift}
          />
          {d.advanced_details?.map((item) => (
            <LedgerRow
              key={item.key}
              title={item.title}
              value={item.measured_summary}
              detail={`${item.diagnosis_zh} ${item.tuning_tip_zh}`}
            />
          ))}
        </div>
      </section>

      {/* Training Plan — Clean Collapsible Segmented List */}
      {d.training_plan.length > 0 && (
        <section className="space-y-2.5">
          <div className="flex items-baseline justify-between px-1">
            <h3 className="text-[20px] font-semibold text-[#E4E5F0]">训练建议</h3>
            <span className="text-[13px] text-[#A9AAB5]">点击展开步骤</span>
          </div>
          <div className="fl-seg-list">
            {d.training_plan.map((ex, idx) => (
              <LedgerRow
                key={idx}
                title={ex.title}
                value={ex.priority}
                accent={idx === 0 ? "rose" : "blue"}
                detail={`${ex.goal_zh} — ${ex.steps.map((s, i) => `${i + 1}. ${s}`).join(" ")}（${ex.dosage}）`}
              />
            ))}
          </div>
        </section>
      )}
    </div>
  );
}
