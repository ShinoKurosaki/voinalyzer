import { useEffect, useRef, useState } from "react";
import * as echarts from "echarts";
import { AlertTriangle, Mic, MicOff, Radio } from "lucide-react";
import { buildLiveWsUrl } from "../api";
import FullnessMatrixChart from "../components/FullnessMatrixChart";
import type { LiveFrame, TargetProfile, TargetRanges } from "../types";
import { startRawMicCapture, type RawMicSession } from "../utils/wavRecorder";

interface Props {
  targetProfile: TargetProfile;
  targetRanges: TargetRanges;
}

const QUADRANT_ZH: Record<string, string> = {
  balanced_bright: "明亮平衡 (Bright)",
  balanced_dark: "浑厚平衡 (Dark)",
  balanced_neutral: "中性平衡 (Neutral)",
  overfull_buzzy: "过满 / 嗡嗡感 (Overfull)",
  underfull_hollow: "空洞 / 发虚 (Hollow)",
};

export default function LiveMonitorPage({ targetProfile, targetRanges }: Props) {
  const [running, setRunning] = useState(false);
  const [connecting, setConnecting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [latest, setLatest] = useState<LiveFrame | null>(null);
  const [pitchHistory, setPitchHistory] = useState<Array<number | null>>(() =>
    Array(70).fill(null)
  );
  const [trail, setTrail] = useState<Array<[number, number]>>([]);

  const micRef = useRef<RawMicSession | null>(null);
  const wsRef = useRef<WebSocket | null>(null);
  const manualStopRef = useRef(false);
  const pitchChartRef = useRef<HTMLDivElement>(null);
  const pitchInst = useRef<echarts.ECharts | null>(null);

  useEffect(() => {
    if (wsRef.current && wsRef.current.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify({ target: targetProfile }));
    }
  }, [targetProfile]);

  useEffect(() => {
    if (!pitchChartRef.current) return;
    const chart = echarts.init(pitchChartRef.current);
    pitchInst.current = chart;
    const onResize = () => chart.resize();
    window.addEventListener("resize", onResize);
    return () => {
      window.removeEventListener("resize", onResize);
      chart.dispose();
      pitchInst.current = null;
    };
  }, []);

  useEffect(() => {
    const chart = pitchInst.current;
    if (!chart) return;
    chart.setOption({
      animation: false,
      backgroundColor: "transparent",
      grid: { left: 48, right: 16, top: 18, bottom: 24 },
      xAxis: {
        type: "category",
        show: false,
        data: pitchHistory.map((_, i) => i),
      },
      yAxis: {
        type: "value",
        min: 70,
        max: 330,
        axisLabel: { color: "#8E95A2", fontSize: 10, formatter: "{value} Hz" },
        splitLine: { lineStyle: { color: "#272B33" } },
      },
      series: [
        {
          type: "line",
          data: pitchHistory,
          smooth: 0.25,
          showSymbol: false,
          connectNulls: false,
          lineStyle: { color: "#C5D4E6", width: 2.6 },
          markArea: {
            silent: true,
            itemStyle: { color: "rgba(147, 180, 216, 0.12)" },
            label: { show: true, position: "insideTopRight", color: "#A9C4E2", fontSize: 11 },
            data: [
              [
                {
                  name: `目标区 ${targetRanges.f0_min_hz}–${targetRanges.f0_max_hz} Hz`,
                  yAxis: targetRanges.f0_min_hz,
                },
                { yAxis: targetRanges.f0_max_hz },
              ],
            ],
          },
        },
      ],
    });
  }, [pitchHistory, targetRanges]);

  const stopLive = async () => {
    manualStopRef.current = true;
    if (wsRef.current) {
      wsRef.current.close();
      wsRef.current = null;
    }
    if (micRef.current) {
      await micRef.current.stop();
      micRef.current = null;
    }
    setConnecting(false);
    setRunning(false);
  };

  useEffect(() => {
    return () => {
      stopLive();
    };
  }, []);

  const startLive = async () => {
    if (connecting || running) return;
    setError(null);
    manualStopRef.current = false;
    if (window.location.protocol === "file:") {
      setError("请通过 `voinalyzer web` 或桌面端启动，不要直接双击打开 HTML 文件。");
      return;
    }
    setConnecting(true);
    try {
      let pendingSend = false;
      const mic = await startRawMicCapture(
        (pcm) => {
          const ws = wsRef.current;
          if (!ws || ws.readyState !== WebSocket.OPEN || pendingSend) return;
          pendingSend = true;
          ws.send(pcm.buffer);
          setTimeout(() => {
            pendingSend = false;
          }, 70);
        },
        4096,
        false
      );

      micRef.current = mic;
      const wsUrl = buildLiveWsUrl(targetProfile, mic.sampleRate);
      const ws = new WebSocket(wsUrl);
      wsRef.current = ws;

      ws.onopen = () => {
        setConnecting(false);
        setRunning(true);
      };

      ws.onmessage = (ev) => {
        try {
          const frame: LiveFrame = JSON.parse(ev.data);
          setLatest(frame);
          setPitchHistory((prev) => [...prev.slice(1), frame.voiced ? frame.f0_hz : null]);
          if (frame.voiced && frame.size_score !== null && frame.weight_score !== null) {
            setTrail((prev) => [...prev.slice(-18), [frame.size_score!, frame.weight_score!]]);
          }
        } catch {
          // ignore
        }
      };

      ws.onerror = () => {
        if (!manualStopRef.current) {
          setError(
            `实时声学通道连接失败（目标: ${wsUrl}，采样率: ${Math.round(mic.sampleRate)} Hz）。请确认本地引擎正常运行且系统代理未拦截 127.0.0.1。`
          );
          stopLive();
        }
      };

      ws.onclose = (ev) => {
        if (!manualStopRef.current && ev.code !== 1000) {
          setError(
            `实时声学通道意外断开（code=${ev.code}${ev.reason ? `, reason=${ev.reason}` : ""}，采样率 ${Math.round(mic.sampleRate)} Hz）。`
          );
          stopLive();
        }
      };
    } catch (e) {
      setConnecting(false);
      setError(
        e instanceof Error
          ? `无法访问麦克风：${e.message}（请确认已授予麦克风权限）`
          : "无法访问麦克风"
      );
    }
  };

  const rmsPct = latest ? Math.max(0, Math.min(100, ((latest.rms_db + 60) / 55) * 100)) : 0;

  return (
    <div className="space-y-4">
      {/* Header Card */}
      <div className="md-card flex flex-wrap items-center justify-between gap-4 p-4">
        <div>
          <div className="flex items-center gap-2">
            <Radio className={`h-4 w-4 ${running ? "animate-pulse text-[#8AC4A0]" : "text-[#8E95A2]"}`} />
            <h2 className="text-base font-semibold text-[#F1F3F6]">实时练声仪表盘</h2>
          </div>
          <p className="mt-1 text-xs text-[#9BA1AD]">
            关闭自动增益与降噪直采原始 PCM，实时追踪音高、共鸣尺寸与声带重量落点。
          </p>
        </div>

        <button
          disabled={connecting}
          onClick={running ? stopLive : startLive}
          className={`flex items-center gap-2 rounded-md px-4 py-2 text-xs font-semibold transition disabled:opacity-45 ${
            running
              ? "border border-[#543438] bg-[#291B1D] text-[#DF8B8B] hover:bg-[#362225]"
              : "md-btn-filled"
          }`}
        >
          {running ? <MicOff className="h-4 w-4" /> : <Mic className="h-4 w-4" />}
          {connecting ? "正在连接通道..." : running ? "停止实时监测" : "开启麦克风实时监测"}
        </button>
      </div>

      {error && (
        <div className="flex items-center gap-2 rounded-md border border-[#543438] bg-[#291B1D] px-3.5 py-2.5 text-xs text-[#E6A3A3]">
          <AlertTriangle className="h-4 w-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {/* MD3 Live Telemetry Strip */}
      <div className="grid grid-cols-2 gap-3 md:grid-cols-5">
        <div className="md-card p-3.5">
          <div className="text-[11px] text-[#8E95A2]">实时音高 F0</div>
          <div className="mt-1 font-mono text-xl font-semibold text-[#F1F3F6]">
            {latest?.voiced && latest.f0_hz ? `${latest.f0_hz.toFixed(1)} Hz` : "—"}
          </div>
          <div className="mt-1 text-[11px] text-[#9BA1AD]">
            {latest?.voiced
              ? latest.in_pitch_target
                ? "处于目标音高区"
                : "略偏离目标区"
              : "等待发声..."}
          </div>
        </div>

        <div className="md-card p-3.5">
          <div className="text-[11px] text-[#8E95A2]">估算声道 VTL</div>
          <div className="mt-1 font-mono text-xl font-semibold text-[#E4E6EB]">
            {latest?.voiced && latest.vtl_cm ? `${latest.vtl_cm.toFixed(2)} cm` : "—"}
          </div>
          <div className="mt-1 text-[11px] text-[#9BA1AD]">
            明亮度 Size：{latest?.voiced && latest.size_score !== null ? `${latest.size_score}/100` : "—"}
          </div>
        </div>

        <div className="md-card p-3.5">
          <div className="text-[11px] text-[#8E95A2]">声带重量 Weight</div>
          <div className="mt-1 font-mono text-xl font-semibold text-[#E4E6EB]">
            {latest?.voiced && latest.weight_score !== null ? `${latest.weight_score}/100` : "—"}
          </div>
          <div className="mt-1 text-[11px] text-[#9BA1AD]">
            目标 {targetRanges.weight_score_min}–{targetRanges.weight_score_max}
          </div>
        </div>

        <div className="md-card p-3.5">
          <div className="text-[11px] text-[#8E95A2]">实时饱满度象限</div>
          <div className="mt-1 text-sm font-semibold text-[#D2D7E0]">
            {latest?.quadrant ? QUADRANT_ZH[latest.quadrant] ?? latest.quadrant : "—"}
          </div>
          <div className="mt-1 text-[11px] text-[#9BA1AD]">Size × Weight 实时耦合</div>
        </div>

        <div className="md-card col-span-2 p-3.5 md:col-span-1">
          <div className="flex items-center justify-between text-[11px] text-[#8E95A2]">
            <span>输入电平</span>
            {latest?.clipping && <span className="font-semibold text-[#DF8B8B]">削波警告</span>}
          </div>
          <div className="mt-2.5 h-2 w-full overflow-hidden rounded bg-[#2B2F37]">
            <div
              className={`h-full transition-all duration-75 ${
                latest?.clipping ? "bg-[#DF8B8B]" : rmsPct > 75 ? "bg-[#D8B474]" : "bg-[#8AC4A0]"
              }`}
              style={{ width: `${rmsPct}%` }}
            />
          </div>
          <div className="mt-1.5 font-mono text-xs text-[#B8BDC7]">
            {latest ? `${latest.rms_db.toFixed(1)} dBFS` : "-∞ dBFS"}
          </div>
        </div>
      </div>

      {/* Charts */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
        <div className="md-card p-4 lg:col-span-7">
          <div className="mb-2 flex items-center justify-between">
            <h3 className="text-sm font-semibold text-[#E4E6EB]">实时音高轨迹 (F0)</h3>
            <span className="text-xs text-[#8E95A2]">
              {targetRanges.label_zh} ({targetRanges.f0_min_hz}–{targetRanges.f0_max_hz} Hz)
            </span>
          </div>
          <div ref={pitchChartRef} style={{ height: 300 }} className="w-full" />
        </div>

        <div className="md-card p-4 lg:col-span-5">
          <div className="mb-2 flex items-center justify-between">
            <h3 className="text-sm font-semibold text-[#E4E6EB]">实时饱满度落点 (Size × Weight)</h3>
            <button
              onClick={() => setTrail([])}
              className="rounded px-2 py-0.5 text-xs text-[#9BA1AD] hover:bg-[#262930] hover:text-[#E4E6EB]"
            >
              清空轨迹
            </button>
          </div>
          <FullnessMatrixChart
            current={
              latest?.voiced && latest.size_score !== null && latest.weight_score !== null
                ? {
                    size: latest.size_score,
                    weight: latest.weight_score,
                    label: "当前发声",
                    color: "#D2D7E0",
                  }
                : null
            }
            trail={trail}
            target={targetRanges}
            height={300}
          />
        </div>
      </div>
    </div>
  );
}
