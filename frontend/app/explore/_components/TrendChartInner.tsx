"use client";

import {
  LineChart,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
  ResponsiveContainer,
} from "recharts";
import type { SearchResult } from "@/lib/types";

interface TrendChartInnerProps {
  data: SearchResult[];
  metric: "post_count" | "avg_score";
  colors: string[];
}

export function TrendChartInner({ data, metric, colors }: TrendChartInnerProps) {
  // Collect all unique periods across all results
  const periodSet = new Set<string>();
  for (const result of data) {
    for (const point of result.series) {
      periodSet.add(point.period);
    }
  }
  const periods = Array.from(periodSet).sort();

  // Build chart data: [{period, keyword1: value | null, keyword2: value | null, ...}]
  // Use null (not 0) for missing periods so gaps are rendered as breaks, not zero values.
  const chartData = periods.map((period) => {
    const row: Record<string, string | number | null> = { period };
    for (const result of data) {
      const point = result.series.find((s) => s.period === period);
      row[result.keyword] = point != null ? point[metric] : null;
    }
    return row;
  });

  return (
    <ResponsiveContainer width="100%" height={280}>
      <LineChart data={chartData} margin={{ top: 4, right: 16, left: 0, bottom: 4 }}>
        <CartesianGrid strokeDasharray="3 3" stroke="#30363d" />
        <XAxis
          dataKey="period"
          tick={{ fill: "#f0f6fc", opacity: 0.5, fontSize: 11 }}
          tickLine={false}
          axisLine={{ stroke: "#30363d" }}
        />
        <YAxis
          tick={{ fill: "#f0f6fc", opacity: 0.5, fontSize: 11 }}
          tickLine={false}
          axisLine={false}
          width={48}
        />
        <Tooltip
          contentStyle={{
            backgroundColor: "#161b22",
            border: "1px solid #30363d",
            borderRadius: "6px",
            color: "#f0f6fc",
          }}
        />
        <Legend
          wrapperStyle={{ fontSize: 12, color: "#f0f6fc", opacity: 0.7 }}
        />
        {data.map((result, idx) => (
          <Line
            key={result.keyword}
            type="monotone"
            dataKey={result.keyword}
            stroke={colors[idx % colors.length]}
            strokeWidth={2}
            dot={false}
            activeDot={{ r: 4 }}
            connectNulls={false}
          />
        ))}
      </LineChart>
    </ResponsiveContainer>
  );
}
