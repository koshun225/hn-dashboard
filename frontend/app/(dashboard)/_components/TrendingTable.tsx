"use client";

import { useQueryState } from "nuqs";
import { useQuery } from "@tanstack/react-query";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import { Sparkline } from "@/components/charts/Sparkline";
import { fetchTrending } from "@/lib/api";
import { queryKeys } from "@/lib/query-keys";
import type { TrendingData, Direction } from "@/lib/types";

const PERIODS = [
  { value: "30d", label: "30d" },
  { value: "90d", label: "90d" },
  { value: "1y", label: "1y" },
];

const directionStyles: Record<Direction, { className: string; label: string }> = {
  up: {
    className: "bg-green-500/10 text-[#3fb950] border-green-500/20",
    label: "Up",
  },
  down: {
    className: "bg-red-500/10 text-[#f85149] border-red-500/20",
    label: "Down",
  },
  stable: {
    className: "bg-yellow-500/10 text-[#d29922] border-yellow-500/20",
    label: "Stable",
  },
  new: {
    className: "bg-blue-500/10 text-[#58a6ff] border-blue-500/20",
    label: "New",
  },
};

interface TrendingTableProps {
  initialData: TrendingData;
  initialPeriod?: string;
}

export function TrendingTable({
  initialData,
  initialPeriod = "30d",
}: TrendingTableProps) {
  const [period, setPeriod] = useQueryState("period", {
    defaultValue: initialPeriod,
  });

  const { data, isFetching } = useQuery({
    queryKey: queryKeys.trending(period),
    queryFn: () => fetchTrending(period).then((r) => r.data),
    initialData: period === initialPeriod ? initialData : undefined,
    initialDataUpdatedAt: period === initialPeriod ? Date.now() : undefined,
  });

  const keywords = data?.keywords ?? [];

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <h2 className="text-xl font-semibold">Trending Keywords</h2>
        <Tabs
          value={period}
          onValueChange={(v) => {
            void setPeriod(String(v));
          }}
        >
          <TabsList>
            {PERIODS.map((p) => (
              <TabsTrigger key={p.value} value={p.value}>
                {p.label}
              </TabsTrigger>
            ))}
          </TabsList>
        </Tabs>
      </div>

      {isFetching ? (
        <div className="space-y-2">
          {Array.from({ length: 5 }).map((_, i) => (
            <Skeleton key={i} className="h-10 w-full" />
          ))}
        </div>
      ) : keywords.length === 0 ? (
        <p className="py-12 text-center text-[#f0f6fc]/50">
          Data is being prepared...
        </p>
      ) : (
        <div className="overflow-x-auto rounded-lg border border-[#30363d]">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-[#30363d] bg-[#161b22]">
                <th className="px-4 py-3 text-left font-medium text-[#f0f6fc]/70">
                  Keyword
                </th>
                <th className="px-4 py-3 text-right font-medium text-[#f0f6fc]/70">
                  Posts
                </th>
                <th className="px-4 py-3 text-right font-medium text-[#f0f6fc]/70">
                  Change
                </th>
                <th className="px-4 py-3 text-right font-medium text-[#f0f6fc]/70">
                  Trend
                </th>
              </tr>
            </thead>
            <tbody>
              {keywords.map((kw) => {
                const style = directionStyles[kw.direction];
                return (
                  <tr
                    key={kw.keyword}
                    className="border-b border-[#30363d] last:border-0 hover:bg-[#161b22]/60 transition-colors"
                  >
                    <td className="px-4 py-3 font-medium">{kw.keyword}</td>
                    <td className="px-4 py-3 text-right tabular-nums">
                      {kw.post_count.toLocaleString()}
                    </td>
                    <td className="px-4 py-3 text-right">
                      <Badge className={style.className}>
                        {kw.change_pct != null
                          ? `${kw.change_pct > 0 ? "+" : ""}${kw.change_pct.toFixed(1)}%`
                          : style.label}
                      </Badge>
                    </td>
                    <td className="px-4 py-3 text-right">
                      <div className="flex justify-end">
                        <Sparkline data={kw.sparkline} />
                      </div>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
