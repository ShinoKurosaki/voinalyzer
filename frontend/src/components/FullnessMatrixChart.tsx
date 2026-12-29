import { useEffect, useRef } from "react";
import * as echarts from "echarts";
import type { TargetRanges } from "../types";

interface PointSpec {
  size: number;
  weight: number;
  label: string;
  color: string;
}

interface Props {
  current?: PointSpec | null;
  previous?: PointSpec | null;
  trail?: Array<[number, number]>;
  target?: TargetRanges | null;
  height?: number;
}

export default function FullnessMatrixChart({
  current,
  previous,
  trail,
  target,
  height = 300,
}: Props) {
  const ref = useRef<HTMLDivElement>(null);
  const chartInst = useRef<echarts.ECharts | null>(null);

  useEffect(() => {
    if (!ref.current) return;
    const chart = echarts.init(ref.current);
    chartInst.current = chart;
    const onResize = () => chart.resize();
    window.addEventListener("resize", onResize);
    return () => {
      window.removeEventListener("resize", onResize);
      chart.dispose();
      chartInst.current = null;
    };
  }, []);

  useEffect(() => {
    const chart = chartInst.current;
    if (!chart) return;

    const diagLine = [
      [0, 84],
      [100, 20],
    ];
    const upperBound = [
      [0, 100],
      [100, 38],
    ];
    const lowerBound = [
      [0, 66],
      [100, 2],
    ];

    const markAreas: Array<Array<Record<string, unknown>>> = [];
    if (target) {
      markAreas.push([
        {
          name: "目标区",
          xAxis: target.size_score_min,
          yAxis: target.weight_score_min,
          itemStyle: {
            color: "rgba(147, 180, 216, 0.12)",
            borderColor: "rgba(169, 196, 226, 0.48)",
            borderWidth: 1,
            borderType: "dashed",
          },
          label: { color: "#B8C7D9", fontSize: 11, position: "insideTopRight" },
        },
        {
          xAxis: target.size_score_max,
          yAxis: target.weight_score_max,
        },
      ]);
    }

    const series: Array<Record<string, unknown>> = [
      {
        name: "自然平衡带中心",
        type: "line",
        data: diagLine,
        symbol: "none",
        lineStyle: { color: "rgba(138, 196, 160, 0.55)", width: 1.8, type: "dashed" },
        markArea: markAreas.length > 0 ? { silent: true, data: markAreas } : undefined,
      },
      {
        name: "平衡带上限",
        type: "line",
        data: upperBound,
        symbol: "none",
        lineStyle: { color: "rgba(216, 180, 116, 0.28)", width: 1, type: "dotted" },
      },
      {
        name: "平衡带下限",
        type: "line",
        data: lowerBound,
        symbol: "none",
        lineStyle: { color: "rgba(147, 180, 216, 0.28)", width: 1, type: "dotted" },
      },
    ];

    if (trail && trail.length > 1) {
      series.push({
        name: "实时轨迹",
        type: "line",
        data: trail,
        smooth: 0.3,
        symbol: "circle",
        symbolSize: 4,
        lineStyle: { color: "rgba(169, 196, 226, 0.35)", width: 1.5 },
        itemStyle: { color: "rgba(169, 196, 226, 0.45)" },
      });
    }

    if (previous && current) {
      series.push({
        name: "变化路径",
        type: "line",
        data: [
          [previous.size, previous.weight],
          [current.size, current.weight],
        ],
        symbol: ["circle", "arrow"],
        symbolSize: [7, 11],
        lineStyle: { color: "#C7A2B8", width: 2, type: "dashed" },
        itemStyle: { color: "#C7A2B8" },
      });
    }

    if (previous) {
      series.push({
        name: previous.label,
        type: "scatter",
        data: [[previous.size, previous.weight]],
        symbolSize: 13,
        itemStyle: { color: "#7E8594", borderColor: "#D2D7E0", borderWidth: 1.5 },
        label: {
          show: true,
          formatter: previous.label,
          position: "bottom",
          color: "#9BA1AD",
          fontSize: 11,
        },
      });
    }

    if (current) {
      series.push({
        name: current.label,
        type: "effectScatter",
        data: [[current.size, current.weight]],
        symbolSize: 15,
        rippleEffect: { scale: 2.3, brushType: "stroke" },
        itemStyle: { color: "#D2D7E0", borderColor: "#14161A", borderWidth: 2 },
        label: {
          show: true,
          formatter: `${current.label} (${current.size.toFixed(0)}, ${current.weight.toFixed(0)})`,
          position: "top",
          color: "#ECEFF4",
          fontWeight: "bold",
          fontSize: 11,
        },
      });
    }

    chart.setOption(
      {
        animation: !(trail && trail.length > 0),
        backgroundColor: "transparent",
        tooltip: {
          trigger: "item",
          backgroundColor: "#202329",
          borderColor: "#3D424D",
          textStyle: { color: "#E4E6EB", fontSize: 12 },
          formatter: (p: { seriesName: string; value: number[] }) => {
            if (!Array.isArray(p.value)) return p.seriesName;
            return `${p.seriesName}<br/>共鸣明亮度 Size: <b>${p.value[0].toFixed(1)}</b><br/>声带重量 Weight: <b>${p.value[1].toFixed(1)}</b>`;
          },
        },
        grid: { left: 44, right: 20, top: 26, bottom: 42 },
        graphic: [
          {
            type: "text",
            right: 26,
            top: 32,
            style: { text: "过满 / 嗡嗡感", fill: "rgba(216, 180, 116, 0.72)", fontSize: 11 },
          },
          {
            type: "text",
            left: 52,
            bottom: 48,
            style: { text: "空洞 / 发虚", fill: "rgba(147, 180, 216, 0.72)", fontSize: 11 },
          },
          {
            type: "text",
            right: 26,
            bottom: 48,
            style: { text: "明亮平衡", fill: "rgba(138, 196, 160, 0.75)", fontSize: 11 },
          },
          {
            type: "text",
            left: 52,
            top: 32,
            style: { text: "浑厚平衡", fill: "rgba(138, 196, 160, 0.75)", fontSize: 11 },
          },
        ],
        xAxis: {
          name: "声道共鸣明亮度 Size (大/暗 → 小/亮)",
          nameLocation: "middle",
          nameGap: 25,
          nameTextStyle: { color: "#8E95A2", fontSize: 11 },
          min: 0,
          max: 100,
          splitLine: { lineStyle: { color: "#272B33" } },
          axisLabel: { color: "#8E95A2", fontSize: 10 },
        },
        yAxis: {
          name: "重量 Weight",
          nameTextStyle: { color: "#8E95A2", fontSize: 11 },
          min: 0,
          max: 100,
          splitLine: { lineStyle: { color: "#272B33" } },
          axisLabel: { color: "#8E95A2", fontSize: 10 },
        },
        series,
      },
      { notMerge: true }
    );
  }, [current, previous, trail, target]);

  return <div ref={ref} style={{ height }} className="w-full" />;
}
