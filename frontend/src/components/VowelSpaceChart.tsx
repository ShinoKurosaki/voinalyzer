import { useEffect, useRef } from "react";
import * as echarts from "echarts";

interface Props {
  f1Hz: number | null;
  f2Hz: number | null;
  vsaHz2?: number | null;
  height?: number;
}

/**
 * Standard phonetic F1-F2 Vowel Space chart (reversed axes: F2 right-to-left, F1 top-to-bottom)
 * comparing user's median oral resonance point against typical Mandarin male & female /a/-/i/-/u/ triangles.
 */
export default function VowelSpaceChart({ f1Hz, f2Hz, vsaHz2, height = 270 }: Props) {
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

    // Typical Mandarin adult /i/ -> /a/ -> /u/ -> /i/ reference polygons [F2, F1]
    const femTri = [
      [2550, 310],
      [1350, 860],
      [820, 390],
      [2550, 310],
    ];
    const mascTri = [
      [2150, 280],
      [1150, 720],
      [740, 340],
      [2150, 280],
    ];

    const series: Array<Record<string, unknown>> = [
      {
        name: "女声参考 (/i-a-u/)",
        type: "line",
        data: femTri,
        symbol: "circle",
        symbolSize: 6,
        lineStyle: { color: "rgba(244, 114, 182, 0.7)", width: 1.8, type: "dashed" },
        itemStyle: { color: "#f472b6" },
        areaStyle: { color: "rgba(244, 114, 182, 0.08)" },
      },
      {
        name: "男声参考 (/i-a-u/)",
        type: "line",
        data: mascTri,
        symbol: "circle",
        symbolSize: 6,
        lineStyle: { color: "rgba(96, 165, 250, 0.7)", width: 1.8, type: "dashed" },
        itemStyle: { color: "#60a5fa" },
        areaStyle: { color: "rgba(96, 165, 250, 0.08)" },
      },
    ];

    if (f1Hz !== null && f2Hz !== null) {
      series.push({
        name: "本次中枢",
        type: "effectScatter",
        data: [[f2Hz, f1Hz]],
        symbolSize: 16,
        rippleEffect: { scale: 2.5, brushType: "stroke" },
        itemStyle: { color: "#22d3ee", borderColor: "#fff", borderWidth: 2 },
        label: {
          show: true,
          formatter: `本次 (${f2Hz.toFixed(0)}, ${f1Hz.toFixed(0)})`,
          position: "top",
          color: "#f8fafc",
          fontSize: 11,
          fontWeight: "bold",
        },
      });
    }

    chart.setOption(
      {
        backgroundColor: "transparent",
        tooltip: {
          trigger: "item",
          backgroundColor: "#0f172a",
          borderColor: "#334155",
          textStyle: { color: "#e2e8f0", fontSize: 12 },
          formatter: (p: { seriesName: string; value: number[] }) => {
            if (!Array.isArray(p.value)) return p.seriesName;
            return `${p.seriesName}<br/>F2 (舌位前后): <b>${p.value[0].toFixed(0)} Hz</b><br/>F1 (开口高低): <b>${p.value[1].toFixed(0)} Hz</b>`;
          },
        },
        legend: {
          top: 0,
          left: "center",
          itemWidth: 14,
          itemHeight: 8,
          itemGap: 10,
          textStyle: { color: "#94a3b8", fontSize: 11 },
        },
        grid: { left: 54, right: 16, top: 36, bottom: 44 },
        xAxis: {
          name: "F2 (Hz · 越左越靠前明亮)",
          nameLocation: "middle",
          nameGap: 26,
          nameTextStyle: { color: "#94a3b8", fontSize: 11 },
          type: "value",
          min: 500,
          max: 2750,
          interval: 500,
          inverse: true,
          splitLine: { lineStyle: { color: "#1e293b" } },
          axisLabel: { color: "#94a3b8", fontSize: 10 },
        },
        yAxis: {
          name: "F1 (Hz)",
          nameLocation: "middle",
          nameGap: 36,
          nameRotate: 90,
          nameTextStyle: { color: "#94a3b8", fontSize: 11 },
          type: "value",
          min: 200,
          max: 950,
          inverse: true,
          splitLine: { lineStyle: { color: "#1e293b" } },
          axisLabel: { color: "#94a3b8", fontSize: 10 },
        },
        series,
      },
      { notMerge: true }
    );
  }, [f1Hz, f2Hz, vsaHz2]);

  return <div ref={ref} style={{ height }} className="w-full" />;
}
