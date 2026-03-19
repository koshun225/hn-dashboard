"use client";

import dynamic from "next/dynamic";
import type { SearchResult } from "@/lib/types";

const LINE_COLORS = [
  "#58a6ff",
  "#3fb950",
  "#d29922",
  "#f85149",
  "#bc8cff",
];

interface TrendChartProps {
  data: SearchResult[];
  metric: "post_count" | "avg_score";
  title: string;
}

const ChartInner = dynamic(
  () => import("./TrendChartInner").then((m) => m.TrendChartInner),
  { ssr: false }
);

export function TrendChart({ data, metric, title }: TrendChartProps) {
  if (data.length === 0 || data.every((r) => r.series.length === 0)) {
    return (
      <div className="rounded-lg border border-[#30363d] bg-[#161b22] p-4">
        <h3 className="mb-4 text-sm font-medium text-[#f0f6fc]/70">{title}</h3>
        <p className="py-8 text-center text-[#f0f6fc]/40">No data to display</p>
      </div>
    );
  }

  return (
    <div className="rounded-lg border border-[#30363d] bg-[#161b22] p-4">
      <h3 className="mb-4 text-sm font-medium text-[#f0f6fc]/70">{title}</h3>
      <ChartInner data={data} metric={metric} colors={LINE_COLORS} />
    </div>
  );
}
