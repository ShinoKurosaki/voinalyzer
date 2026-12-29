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
  const inst = useRef<echarts.ECharts | null>(null);

  useEffect(() => {
    if (!ref.current) return;
    const chart = echarts.init(ref.current);
    inst.current = chart;
    const onResize = () => chart.resize();
    window.addEventListener("resize", onResize);
    return () => {
      window.removeEventListener("resize", onResize);
      chart.dispose();
      inst.current = null;
    };
  }, []);

  useEffect(() => {
    const chart = inst.current;
    if (!chart) return;

    const seriesData: Array<Record<string, unknown>> = [];
    if (compareScores) {
      seriesData.push({
        value: PILLAR_KEYS.map((p) => compareScores[p.key] ?? 0),
        name: compareLabel,
        areaStyle: { color: "rgba(155, 161, 173, 0.12)" },
        lineStyle: { color: "#8C93A1", width: 1.8, type: "dashed" },
        itemStyle: { color: "#8C93A1" },
      });
    }
    seriesData.push({
      value: PILLAR_KEYS.map((p) => scores[p.key] ?? 0),
      name: label,
      areaStyle: { color: "rgba(147, 180, 216, 0.22)" },
      lineStyle: { color: "#A9C4E2", width: 2.2 },
      itemStyle: { color: "#D2D7E0" },
    });

    chart.setOption(
      {
        backgroundColor: "transparent",
        tooltip: {
          trigger: "item",
          backgroundColor: "#202329",
          borderColor: "#3D424D",
          textStyle: { color: "#E4E6EB", fontSize: 12 },
        },
        legend: compareScores
          ? {
              bottom: 0,
              textStyle: { color: "#9BA1AD", fontSize: 11 },
            }
          : undefined,
        radar: {
          radius: "64%",
          center: ["50%", compareScores ? "46%" : "52%"],
          indicator: PILLAR_KEYS.map((p) => ({ name: p.name, max: 100 })),
          axisName: { color: "#B8BDC7", fontSize: 11 },
          splitArea: {
            areaStyle: { color: ["rgba(24,26,30,0.45)", "rgba(38,41,48,0.35)"] },
          },
          splitLine: { lineStyle: { color: "#2D313A" } },
          axisLine: { lineStyle: { color: "#3A3F4A" } },
        },
        series: [{ type: "radar", data: seriesData }],
      },
      { notMerge: true }
    );
  }, [scores, label, compareScores, compareLabel]);

  return <div ref={ref} style={{ height }} className="w-full" />;
}
