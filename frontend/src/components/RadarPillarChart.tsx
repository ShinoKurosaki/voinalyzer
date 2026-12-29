import { useEffect, useRef } from "react";
import * as echarts from "echarts";

interface Props {
  scores: Record<string, number | null>;
  label?: string;
  compareScores?: Record<string, number | null>;
  compareLabel?: string;
  height?: number;
}

const PILLAR_KEYS = [
  { key: "pitch", name: "音高 Pitch" },
  { key: "resonance", name: "共鸣 Size" },
  { key: "weight", name: "重量 Weight" },
  { key: "style", name: "风格 Style" },
  { key: "stability", name: "稳定 Stability" },
  { key: "health", name: "健康 Health" },
];

export default function RadarPillarChart({
  scores,
  label = "本次测评",
  compareScores,
  compareLabel = "对比基准",
  height = 290,
}: Props) {
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!ref.current) return;
    const chart = echarts.init(ref.current);

    const seriesData: Array<Record<string, unknown>> = [];
    if (compareScores) {
      seriesData.push({
        value: PILLAR_KEYS.map((p) => compareScores[p.key] ?? 0),
        name: compareLabel,
        areaStyle: { color: "rgba(148, 163, 184, 0.16)" },
        lineStyle: { color: "#94a3b8", width: 2, type: "dashed" },
        itemStyle: { color: "#94a3b8" },
      });
    }
    seriesData.push({
      value: PILLAR_KEYS.map((p) => scores[p.key] ?? 0),
      name: label,
      areaStyle: { color: "rgba(34, 211, 238, 0.25)" },
      lineStyle: { color: "#22d3ee", width: 2.5 },
      itemStyle: { color: "#22d3ee" },
    });

    chart.setOption({
      backgroundColor: "transparent",
      tooltip: {
        trigger: "item",
        backgroundColor: "#0f172a",
        borderColor: "#334155",
        textStyle: { color: "#e2e8f0", fontSize: 12 },
      },
      legend: compareScores
        ? {
            bottom: 0,
            textStyle: { color: "#94a3b8", fontSize: 12 },
          }
        : undefined,
      radar: {
        radius: "66%",
        center: ["50%", compareScores ? "46%" : "52%"],
        indicator: PILLAR_KEYS.map((p) => ({ name: p.name, max: 100 })),
        axisName: { color: "#cbd5e1", fontSize: 12 },
        splitArea: {
          areaStyle: { color: ["rgba(15,23,42,0.4)", "rgba(30,41,59,0.25)"] },
        },
        splitLine: { lineStyle: { color: "#1e293b" } },
        axisLine: { lineStyle: { color: "#334155" } },
      },
      series: [{ type: "radar", data: seriesData }],
    });

    const onResize = () => chart.resize();
    window.addEventListener("resize", onResize);
    return () => {
      window.removeEventListener("resize", onResize);
      chart.dispose();
    };
  }, [scores, label, compareScores, compareLabel]);

  return <div ref={ref} style={{ height }} className="w-full" />;
}
