import { useEffect, useRef, useState } from "react";
import * as echarts from "echarts";
import { Mic, MicOff } from "lucide-react";
import { buildLiveWsUrl } from "../api";
import FullnessMatrixChart from "../components/FullnessMatrixChart";
import type { LiveFrame, TargetProfile, TargetRanges } from "../types";
import { startRawMicCapture, type RawMicSession } from "../utils/wavRecorder";

interface Props {
  targetProfile: TargetProfile;
  targetRanges: TargetRanges;
}

const QUADRANT_ZH: Record<string, string> = {
  balanced_bright: "明亮平衡",
  balanced_dark: "浑厚平衡",
  balanced_neutral: "中性平衡",
  overfull_buzzy: "过满嗡嗡",
  underfull_hollow: "空洞偏虚",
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
      grid: { left: 42, right: 14, top: 14, bottom: 18 },
      xAxis: { type: "category", show: false, data: pitchHistory.map((_, i) => i) },
      yAxis: {
        type: "value",
        min: 70,
        max: 330,
        axisLabel: { color: "rgba(169,170,181,0.65)", fontSize: 11 },
        splitLine: { lineStyle: { color: "rgba(69,72,80,0.4)", type: "dashed" } },
      },
      series: [
        {
          type: "line",
          data: pitchHistory,
          smooth: 0.25,
          showSymbol: false,
          connectNulls: false,
          lineStyle: { color: "#B3C6F9", width: 2.5 },
          areaStyle: {
            color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [
              { offset: 0, color: "rgba(179,198,249,0.20)" },
              { offset: 1, color: "rgba(179,198,249,0.0)" },
            ]),
          },
          markArea: {
            silent: true,
            itemStyle: { color: "rgba(179,198,249,0.09)" },
            label: { show: false },
            data: [[{ yAxis: targetRanges.f0_min_hz }, { yAxis: targetRanges.f0_max_hz }]],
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
      const ws = new WebSocket(buildLiveWsUrl(targetProfile, mic.sampleRate));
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
          setError("声学通道连接失败");
          stopLive();
        }
      };
      ws.onclose = (ev) => {
        if (!manualStopRef.current && ev.code !== 1000) {
          setError(`通道断开 (${ev.code})`);
          stopLive();
        }
      };
    } catch (e) {
      setConnecting(false);
      setError(e instanceof Error ? e.message : "麦克风启动失败");
    }
  };

  return (
    <div className="space-y-6">
      {/* Featherline Hero Card */}
      <div className="fl-hero flex flex-wrap items-center justify-between gap-6 p-6">
        <div>
          <div className="text-[13px] font-semibold text-[#A9AAB5]">
            音高 · {targetRanges.f0_min_hz}–{targetRanges.f0_max_hz} Hz
          </div>
          <div className="mt-1 flex items-baseline gap-2">
            <span
              className={`text-[46px] font-semibold leading-none ${
                latest?.voiced && latest.in_pitch_target ? "text-[#B3C6F9]" : "text-[#E4E5F0]"
              }`}
            >
              {latest?.voiced && latest.f0_hz ? latest.f0_hz.toFixed(1) : "—"}
            </span>
            <span className="text-[16px] text-[#A9AAB5]/65">Hz</span>
          </div>
          <div className="mt-3 flex flex-wrap gap-2">
            <span className={latest?.voiced && latest.vtl_cm ? "fl-pill-accent" : "fl-pill"}>
              VTL {latest?.voiced && latest.vtl_cm ? `${latest.vtl_cm.toFixed(2)} cm` : "—"}
            </span>
            <span className="fl-pill">
              重量 {latest?.voiced && latest.weight_score !== null ? Math.round(latest.weight_score) : "—"}
            </span>
            <span className="fl-pill">
              {latest?.quadrant ? QUADRANT_ZH[latest.quadrant] ?? latest.quadrant : "饱满度 —"}
            </span>
            <span className={`fl-pill ${latest?.clipping ? "!text-[#FFB4AB]" : ""}`}>
              {latest ? `${latest.rms_db.toFixed(0)} dB` : "— dB"}
            </span>
          </div>
        </div>

        <button
          disabled={connecting}
          onClick={running ? stopLive : startLive}
          className={`flex items-center gap-2 px-6 py-3 text-[15px] ${
            running ? "fl-btn-tonal" : "fl-btn-primary"
          }`}
        >
          {running ? <MicOff className="h-4 w-4" /> : <Mic className="h-4 w-4" />}
          {connecting ? "连接中" : running ? "停止" : "开始监测"}
        </button>
      </div>

      {error && <p className="px-1 text-[13px] text-[#FFB4AB]">{error}</p>}

      {/* Two Quiet Chart Plates */}
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
        <div className="fl-plate p-5 lg:col-span-7">
          <div className="mb-3 flex items-center justify-between">
            <h3 className="text-[15px] font-semibold text-[#E4E5F0]">音高趋势</h3>
            <span className="text-[13px] text-[#A9AAB5]">
              {targetRanges.f0_min_hz}–{targetRanges.f0_max_hz} Hz
            </span>
          </div>
          <div ref={pitchChartRef} style={{ height: 300 }} className="w-full" />
        </div>

        <div className="fl-plate p-5 lg:col-span-5">
          <div className="mb-3 flex items-center justify-between">
            <h3 className="text-[15px] font-semibold text-[#E4E5F0]">饱满度</h3>
            <button
              onClick={() => setTrail([])}
              className="text-[13px] text-[#A9AAB5] hover:text-[#E4E5F0]"
            >
              清空
            </button>
          </div>
          <FullnessMatrixChart
            current={
              latest?.voiced && latest.size_score !== null && latest.weight_score !== null
                ? {
                    size: latest.size_score,
                    weight: latest.weight_score,
                    label: "当前",
                    color: "#B3C6F9",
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
