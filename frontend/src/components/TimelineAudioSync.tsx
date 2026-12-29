import { useEffect, useRef, useState } from "react";
import * as echarts from "echarts";
import { AlertCircle, Pause, Play, Zap } from "lucide-react";
import type {
  PassaggioEvent,
  PerceptualImpressionReport,
  TargetRanges,
  TimelinePoint,
} from "../types";

interface Props {
  timeline: TimelinePoint[];
  audioUrl?: string;
  target: TargetRanges;
  perceptual?: PerceptualImpressionReport;
  passaggioEvents?: PassaggioEvent[];
}

export default function TimelineAudioSync({
  timeline,
  audioUrl,
  target,
  perceptual,
  passaggioEvents = [],
}: Props) {
  const chartRef = useRef<HTMLDivElement>(null);
  const audioRef = useRef<HTMLAudioElement>(null);
  const chartInst = useRef<echarts.ECharts | null>(null);
  const [chartMode, setChartMode] = useState<"drift" | "perceptual">("drift");
  const [isPlaying, setIsPlaying] = useState(false);
  const [currentTime, setCurrentTime] = useState(0);
  const [duration, setDuration] = useState(0);

  // Reset audio playback state cleanly whenever report/audioUrl switches
  useEffect(() => {
    setIsPlaying(false);
    setCurrentTime(0);
    setDuration(0);
    if (audioRef.current) {
      audioRef.current.pause();
      audioRef.current.currentTime = 0;
      audioRef.current.load();
    }
  }, [audioUrl]);

  const seekAndPlay = (sec: number) => {
    const a = audioRef.current;
    if (!a) return;
    a.currentTime = Math.max(0, sec);
    a.play().catch(() => {});
  };

  useEffect(() => {
    if (!chartRef.current || timeline.length === 0) return;
    const chart = echarts.init(chartRef.current);
    chartInst.current = chart;

    const onResize = () => chart.resize();
    window.addEventListener("resize", onResize);
    return () => {
      window.removeEventListener("resize", onResize);
      chart.dispose();
      chartInst.current = null;
    };
  }, [timeline.length]);

  useEffect(() => {
    const chart = chartInst.current;
    if (!chart || timeline.length === 0) return;

    if (chartMode === "perceptual" && perceptual && perceptual.slices.length > 0) {
      const slices = perceptual.slices;
      chart.setOption(
        {
          backgroundColor: "transparent",
          tooltip: {
            trigger: "axis",
            backgroundColor: "#0f172a",
            borderColor: "#334155",
            textStyle: { color: "#e2e8f0", fontSize: 12 },
          },
          legend: { top: 0, textStyle: { color: "#cbd5e1", fontSize: 12 } },
          grid: { left: 50, right: 24, top: 36, bottom: 32 },
          xAxis: {
            type: "category",
            data: slices.map((s) => `${((s.start_sec + s.end_sec) / 2).toFixed(1)}s`),
            axisLabel: { color: "#94a3b8" },
            axisLine: { lineStyle: { color: "#334155" } },
          },
          yAxis: {
            type: "value",
            name: "听觉倾向 (0男-50中-100女)",
            nameTextStyle: { color: "#f472b6", fontSize: 11 },
            min: 0,
            max: 100,
            splitLine: { lineStyle: { color: "#1e293b" } },
            axisLabel: { color: "#94a3b8" },
          },
          series: [
            {
              name: "多维听觉印象切片 (0–100)",
              type: "line",
              smooth: 0.3,
              data: slices.map((s) => s.feminine_tendency_0_100),
              lineStyle: { color: "#f472b6", width: 2.8 },
              itemStyle: { color: "#f472b6" },
              areaStyle: { color: "rgba(244, 114, 182, 0.14)" },
              markLine: {
                silent: true,
                lineStyle: { color: "#64748b", type: "dashed" },
                data: [{ yAxis: 50, name: "中性线" }],
              },
            },
          ],
        },
        { notMerge: true }
      );

      chart.off("click");
      chart.on("click", (params: { dataIndex?: number }) => {
        if (typeof params.dataIndex === "number" && slices[params.dataIndex]) {
          seekAndPlay(slices[params.dataIndex].start_sec);
        }
      });
      return;
    }

    const times = timeline.map((p) => p.time_sec);
    chart.setOption(
      {
        backgroundColor: "transparent",
        tooltip: {
          trigger: "axis",
          backgroundColor: "#0f172a",
          borderColor: "#334155",
          textStyle: { color: "#e2e8f0", fontSize: 12 },
        },
        legend: {
          top: 0,
          textStyle: { color: "#cbd5e1", fontSize: 12 },
        },
        grid: { left: 50, right: 56, top: 36, bottom: 32 },
        xAxis: {
          type: "category",
          data: times.map((t) => `${t.toFixed(1)}s`),
          axisLabel: { color: "#94a3b8" },
          axisLine: { lineStyle: { color: "#334155" } },
        },
        yAxis: [
          {
            type: "value",
            name: "音高 (Hz)",
            nameTextStyle: { color: "#22d3ee", fontSize: 11 },
            min: 70,
            max: 320,
            splitLine: { lineStyle: { color: "#1e293b" } },
            axisLabel: { color: "#94a3b8" },
          },
          {
            type: "value",
            name: "VTL (cm)",
            nameTextStyle: { color: "#f472b6", fontSize: 11 },
            min: 12,
            max: 19,
            inverse: true,
            splitLine: { show: false },
            axisLabel: { color: "#94a3b8" },
          },
        ],
        series: [
          {
            name: "音高 F0 (Hz)",
            type: "line",
            smooth: 0.25,
            yAxisIndex: 0,
            data: timeline.map((p) => p.f0_hz),
            lineStyle: { color: "#22d3ee", width: 2.5 },
            itemStyle: { color: "#22d3ee" },
            markArea: {
              silent: true,
              itemStyle: { color: "rgba(34, 211, 238, 0.08)" },
              data: [[{ yAxis: target.f0_min_hz }, { yAxis: target.f0_max_hz }]],
            },
          },
          {
            name: "表观声道 VTL (cm, 越上越亮)",
            type: "line",
            smooth: 0.25,
            yAxisIndex: 1,
            data: timeline.map((p) => p.vtl_cm),
            lineStyle: { color: "#f472b6", width: 2 },
            itemStyle: { color: "#f472b6" },
          },
        ],
      },
      { notMerge: true }
    );

    chart.off("click");
    chart.on("click", (params: { dataIndex?: number }) => {
      if (typeof params.dataIndex === "number" && timeline[params.dataIndex]) {
        seekAndPlay(Math.max(0, timeline[params.dataIndex].time_sec - 0.5));
      }
    });
  }, [timeline, target, chartMode, perceptual]);

  const togglePlay = () => {
    const a = audioRef.current;
    if (!a) return;
    if (a.paused) {
      a.play().catch(() => {});
    } else {
      a.pause();
    }
  };

  if (timeline.length === 0) {
    return (
      <div className="rounded-xl border border-slate-800 bg-slate-900/50 p-6 text-center text-sm text-slate-400">
        有效浊音时长较短，暂未生成时间轴漂移曲线。
      </div>
    );
  }

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex gap-1.5 rounded-lg border border-slate-800 bg-slate-950 p-1 text-xs">
          <button
            onClick={() => setChartMode("drift")}
            className={`rounded-md px-2.5 py-1 transition ${
              chartMode === "drift"
                ? "bg-cyan-500 font-semibold text-slate-950"
                : "text-slate-400 hover:text-slate-200"
            }`}
          >
            音高 & 声道漂移轨
          </button>
          {perceptual && perceptual.slices.length > 0 && (
            <button
              onClick={() => setChartMode("perceptual")}
              className={`rounded-md px-2.5 py-1 transition ${
                chartMode === "perceptual"
                  ? "bg-fuchsia-500 font-semibold text-slate-950"
                  : "text-slate-400 hover:text-slate-200"
              }`}
            >
              听觉印象切片曲线 ({perceptual.overall_feminine_tendency_0_100 ?? "—"}/100)
            </button>
          )}
        </div>
        <span className="text-xs text-cyan-300/80">点击曲线节点或下方定位标签，直接跳转精听该秒</span>
      </div>

      {audioUrl && (
        <div className="flex flex-wrap items-center gap-3 rounded-xl border border-slate-800 bg-slate-900/70 px-4 py-2.5">
          <button
            onClick={togglePlay}
            className="flex h-9 w-9 items-center justify-center rounded-full bg-cyan-500 text-slate-950 transition hover:bg-cyan-400"
            title="播放 / 暂停本地录音"
          >
            {isPlaying ? <Pause className="h-4 w-4" /> : <Play className="h-4 w-4 translate-x-0.5" />}
          </button>
          <div className="flex-1 min-w-[200px]">
            <input
              type="range"
              min={0}
              max={duration || 1}
              step={0.05}
              value={currentTime}
              onChange={(e) => {
                const t = Number(e.target.value);
                if (audioRef.current) audioRef.current.currentTime = t;
                setCurrentTime(t);
              }}
              className="w-full accent-cyan-400 cursor-pointer"
            />
          </div>
          <span className="font-mono text-xs text-slate-300">
            {currentTime.toFixed(1)}s / {duration.toFixed(1)}s
          </span>
          <audio
            ref={audioRef}
            src={audioUrl}
            onPlay={() => setIsPlaying(true)}
            onPause={() => setIsPlaying(false)}
            onEnded={() => setIsPlaying(false)}
            onLoadedMetadata={(e) => setDuration(e.currentTarget.duration || 0)}
            onTimeUpdate={(e) => setCurrentTime(e.currentTarget.currentTime)}
            className="hidden"
          />
        </div>
      )}

      <div ref={chartRef} style={{ height: 265 }} className="w-full cursor-pointer" />

      {/* Clickable Outlier Moments & Passaggio Jump Chips */}
      {((perceptual && perceptual.outlier_moments.length > 0) || passaggioEvents.length > 0) && (
        <div className="grid grid-cols-1 gap-3 pt-1 md:grid-cols-2">
          {perceptual && perceptual.outlier_moments.length > 0 && (
            <div className="rounded-xl border border-amber-500/25 bg-amber-950/15 p-3">
              <div className="mb-2 flex items-center gap-1.5 text-xs font-semibold text-amber-300">
                <AlertCircle className="h-3.5 w-3.5" />
                最易偏离/出戏片段（点击直接精听）
              </div>
              <div className="flex flex-wrap gap-2">
                {perceptual.outlier_moments.map((o, i) => (
                  <button
                    key={i}
                    onClick={() => seekAndPlay(o.start_sec)}
                    className="rounded-lg border border-amber-500/35 bg-slate-950/80 px-2.5 py-1.5 text-left text-[11px] text-amber-100 transition hover:border-amber-400"
                  >
                    <span className="font-mono font-bold text-amber-300">
                      ▶ {o.start_sec.toFixed(1)}–{o.end_sec.toFixed(1)}s
                    </span>{" "}
                    <span className="text-slate-300">{o.note_zh}</span>
                  </button>
                ))}
              </div>
            </div>
          )}

          {passaggioEvents.length > 0 && (
            <div className="rounded-xl border border-fuchsia-500/25 bg-fuchsia-950/15 p-3">
              <div className="mb-2 flex items-center gap-1.5 text-xs font-semibold text-fuchsia-300">
                <Zap className="h-3.5 w-3.5" />
                换声点 / 音高断层定位（点击跳转）
              </div>
              <div className="flex flex-wrap gap-1.5">
                {passaggioEvents.slice(0, 6).map((ev, i) => (
                  <button
                    key={i}
                    onClick={() => seekAndPlay(Math.max(0, ev.time_sec - 0.35))}
                    className="rounded-lg border border-fuchsia-500/35 bg-slate-950/80 px-2 py-1 font-mono text-[11px] text-fuchsia-200 transition hover:border-fuchsia-400"
                  >
                    ▶ {ev.time_sec.toFixed(2)}s ({ev.from_hz.toFixed(0)}→{ev.to_hz.toFixed(0)}Hz)
                  </button>
                ))}
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
