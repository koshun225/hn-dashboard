import { Suspense } from "react";
import { StatsBar } from "./_components/StatsBar";
import { TrendingTable } from "./_components/TrendingTable";
import { Skeleton } from "@/components/ui/skeleton";

export const revalidate = 3600;

// Server-side env var (no NEXT_PUBLIC_ prefix needed)
const API_BASE = process.env.API_URL || "http://localhost:8000";

async function getInitialData() {
  try {
    const [statsRes, trendingRes] = await Promise.all([
      fetch(`${API_BASE}/api/stats`, { next: { revalidate: 3600 } }),
      fetch(`${API_BASE}/api/trending?period=30d`, { next: { revalidate: 3600 } }),
    ]);
    return {
      stats: statsRes.ok ? await statsRes.json() : { data: {} },
      trending: trendingRes.ok
        ? await trendingRes.json()
        : { data: { keywords: [], query: { period: "30d" } } },
    };
  } catch {
    return {
      stats: { data: {} },
      trending: { data: { keywords: [], query: { period: "30d" } } },
    };
  }
}

export default async function DashboardPage() {
  const { stats, trending } = await getInitialData();
  return (
    <main className="mx-auto max-w-7xl px-4 py-6 space-y-6">
      <Suspense fallback={<Skeleton className="h-24 w-full" />}>
        <StatsBar data={stats.data} />
      </Suspense>
      <Suspense fallback={<Skeleton className="h-96 w-full" />}>
        <TrendingTable initialData={trending.data} initialPeriod="30d" />
      </Suspense>
    </main>
  );
}
