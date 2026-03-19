import { Card, CardContent } from "@/components/ui/card";
import type { StatsData } from "@/lib/types";

interface StatsBarProps {
  data: StatsData;
}

export function StatsBar({ data }: StatsBarProps) {
  const totalPosts =
    data.total_posts != null ? data.total_posts.toLocaleString() : "—";
  const trendingUp =
    data.trending_up_count != null ? String(data.trending_up_count) : "—";
  const topKeyword = data.top_keyword ?? "—";
  const dataSince = data.data_since != null ? String(data.data_since) : "—";

  const stats = [
    { label: "Total Posts", value: totalPosts },
    { label: "Trending Up", value: trendingUp },
    { label: "Top Keyword", value: topKeyword },
    { label: "Data Since", value: dataSince },
  ];

  return (
    <div className="grid grid-cols-2 gap-4 md:grid-cols-4">
      {stats.map(({ label, value }) => (
        <Card
          key={label}
          className="border-[#30363d] bg-[#161b22]"
        >
          <CardContent className="pt-4">
            <p className="text-sm text-[#f0f6fc]/50">{label}</p>
            <p className="mt-1 text-2xl font-bold truncate">{value}</p>
          </CardContent>
        </Card>
      ))}
    </div>
  );
}
