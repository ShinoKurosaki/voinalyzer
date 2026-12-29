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
            backgroundColor: "#202329",
            borderColor: "#3D424D",
            textStyle: { color: "#E4E6EB", fontSize: 12 },
          },
          legend: { top: 0, textStyle: { color: "#9BA1AD", fontSize: 11 } },
          grid: { left: 48, right: 20, top: 36, bottom: 30 },
          xAxis: {
            type: "category",
            data: slices.map((s) => `${((s.start_sec + s.end_sec) / 2).toFixed(1)}s`),
            axisLabel: { color: "#8E95A2", fontSize: 10 },
            axisLine: { lineStyle: { color: "#363B44" } },
          },
          yAxis: {
            type: "value",
            name: "听觉倾向 (0男–100女)",
            nameTextStyle: { color: "#C7A2B8", fontSize: 11 },
            min: 0,
            max: 100,
            splitLine: { lineStyle: { color: "#272B33" } },
            axisLabel: { color: "#8E95A2", fontSize: 10 },
          },
          series: [
            {
              name: "听觉印象切片 (0–100)",
              type: "line",
              smooth: 0.3,
              data: slices.map((s) => s.feminine_tendency_0_100),
              lineStyle: { color: "#C7A2B8", width: 2.4 },
              itemStyle: { color: "#D6B7CA" },
              areaStyle: { color: "rgba(199, 162, 184, 0.14)" },
              markLine: {
                silent: true,
                lineStyle: { color: "#585E6B", type: "dashed" },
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
          backgroundColor: "#202329",
          borderColor: "#3D424D",
          textStyle: { color: "#E4E6EB", fontSize: 12 },
        },
        legend: {
          top: 0,
          textStyle: { color: "#9BA1AD", fontSize: 11 },
        },
        grid: { left: 48, right: 50, top: 36, bottom: 30 },
        xAxis: {
          type: "category",
          data: times.map((t) => `${t.toFixed(1)}s`),
          axisLabel: { color: "#8E95A2", fontSize: 10 },
          axisLine: { lineStyle: { color: "#363B44" } },
        },
        yAxis: [
          {
            type: "value",
            name: "音高 (Hz)",
            nameTextStyle: { color: "#A9C4E2", fontSize: 11 },
            min: 70,
            max: 320,
            splitLine: { lineStyle: { color: "#272B33" } },
            axisLabel: { color: "#8E95A2", fontSize: 10 },
          },
          {
            type: "value",
            name: "VTL (cm)",
            nameTextStyle: { color: "#C7A2B8", fontSize: 11 },
            min: 12,
            max: 19,
            inverse: true,
            splitLine: { show: false },
            axisLabel: { color: "#8E95A2", fontSize: 10 },
          },
        ],
        series: [
          {
            name: "音高 F0 (Hz)",
            type: "line",
            smooth: 0.25,
            yAxisIndex: 0,
            data: timeline.map((p) => p.f0_hz),
            lineStyle: { color: "#A9C4E2", width: 2.3 },
            itemStyle: { color: "#D2D7E0" },
            markArea: {
              silent: true,
              itemStyle: { color: "rgba(147, 180, 216, 0.08)" },
              data: [[{ yAxis: target.f0_min_hz }, { yAxis: target.f0_max_hz }]],
            },
          },
          {
            name: "表观声道 VTL (cm, 越上越亮)",
            type: "line",
            smooth: 0.25,
            yAxisIndex: 1,
            data: timeline.map((p) => p.vtl_cm),
            lineStyle: { color: "#C7A2B8", width: 1.9 },
            itemStyle: { color: "#C7A2B8" },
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
      <div className="md-card-low p-6 text-center text-sm text-[#8E95A2]">
        有效浊音时长较短，暂未生成时间轴漂移曲线。
      </div>
    );
  }

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        {/* MD3 Segmented Mode Switch */}
        <div className="inline-flex overflow-hidden rounded-md border border-[#383D47] bg-[#16181C] text-xs">
          <button
            onClick={() => setChartMode("drift")}
            className={`px-3 py-1.5 transition ${
              chartMode === "drift"
                ? "bg-[#303540] font-semibold text-[#F1F3F6]"
                : "text-[#9BA1AD] hover:bg-[#22252C]"
            }`}
          >
            音高 & 声道漂移轨
          </button>
          {perceptual && perceptual.slices.length > 0 && (
            <button
              onClick={() => setChartMode("perceptual")}
              className={`border-l border-[#383D47] px-3 py-1.5 transition ${
                chartMode === "perceptual"
                  ? "bg-[#303540] font-semibold text-[#F1F3F6]"
                  : "text-[#9BA1AD] hover:bg-[#22252C]"
              }`}
            >
              听觉印象切片 ({perceptual.overall_feminine_tendency_0_100 ?? "—"}/100)
            </button>
          )}
        </div>
        <span className="text-xs text-[#8E95A2]">点击曲线节点或下方标签直接精听</span>
      </div>

      {audioUrl && (
        <div className="flex flex-wrap items-center gap-3 rounded-md border border-[#32363F] bg-[#181A1E] px-3.5 py-2">
          <button
            onClick={togglePlay}
            className="md-btn-filled flex h-8 w-8 items-center justify-center"
            title="播放 / 暂停本地录音"
          >
            {isPlaying ? <Pause className="h-3.5 w-3.5" /> : <Play className="h-3.5 w-3.5 translate-x-0.5" />}
          </button>
          <div className="min-w-[180px] flex-1">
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
              className="w-full cursor-pointer accent-[#B8C7D9]"
            />
          </div>
          <span className="font-mono text-xs text-[#B8BDC7]">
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

      <div ref={chartRef} style={{ height: 260 }} className="w-full cursor-pointer" />

      {((perceptual && perceptual.outlier_moments.length > 0) || passaggioEvents.length > 0) && (
        <div className="grid grid-cols-1 gap-3 pt-1 md:grid-cols-2">
          {perceptual && perceptual.outlier_moments.length > 0 && (
            <div className="rounded-md border border-[#443B2B] bg-[#211E18] p-3">
              <div className="mb-2 flex items-center gap-1.5 text-xs font-semibold text-[#D8B474]">
                <AlertCircle className="h-3.5 w-3.5" />
                最易偏离片段（点击直接精听）
              </div>
              <div className="flex flex-wrap gap-1.5">
                {perceptual.outlier_moments.map((o, i) => (
                  <button
                    key={i}
                    onClick={() => seekAndPlay(o.start_sec)}
                    className="rounded border border-[#4D4332] bg-[#181A1E] px-2 py-1 text-left text-[11px] text-[#E4E6EB] transition hover:border-[#D8B474]"
                  >
                    <span className="font-mono font-semibold text-[#D8B474]">
                      ▶ {o.start_sec.toFixed(1)}–{o.end_sec.toFixed(1)}s
                    </span>{" "}
                    <span className="text-[#B8BDC7]">{o.note_zh}</span>
                  </button>
                ))}
              </div>
            </div>
          )}

          {passaggioEvents.length > 0 && (
            <div className="rounded-md border border-[#41363F] bg-[#1F1A1E] p-3">
              <div className="mb-2 flex items-center gap-1.5 text-xs font-semibold text-[#C7A2B8]">
                <Zap className="h-3.5 w-3.5" />
                换声点 / 音高断层定位（点击跳转）
              </div>
              <div className="flex flex-wrap gap-1.5">
                {passaggioEvents.slice(0, 6).map((ev, i) => (
                  <button
                    key={i}
                    onClick={() => seekAndPlay(Math.max(0, ev.time_sec - 0.35))}
                    className="rounded border border-[#4A3D47] bg-[#181A1E] px-2 py-1 font-mono text-[11px] text-[#D8C1CE] transition hover:border-[#C7A2B8]"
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
