"use client";

import { useQueryStates } from "nuqs";
import { useQueries } from "@tanstack/react-query";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import { TrendChart } from "./TrendChart";
import { fetchSearch } from "@/lib/api";
import { queryKeys } from "@/lib/query-keys";
import { searchParsers } from "../_lib/search-params";
import type { SearchResult } from "@/lib/types";

export function SearchResults() {
  const [params] = useQueryStates(searchParsers);

  // Split comma-separated string and filter empty entries
  const keywords = params.keywords
    .split(",")
    .map((k) => k.trim())
    .filter((k) => k.length > 0);

  const results = useQueries({
    queries: keywords.map((keyword) => ({
      queryKey: queryKeys.search(
        keyword,
        params.start_year,
        params.end_year,
        params.granularity
      ),
      queryFn: () =>
        fetchSearch({
          keywords: [keyword],
          startYear: params.start_year,
          endYear: params.end_year,
          granularity: params.granularity,
        }).then((r) => r.data),
      enabled: keywords.length > 0,
    })),
  });

  if (keywords.length === 0) {
    return (
      <p className="py-12 text-center text-[#f0f6fc]/40">
        Enter keywords above to explore trends.
      </p>
    );
  }

  const isAnyLoading = results.some((r) => r.isFetching);
  const hasAnyError = results.some((r) => r.isError);
  const successfulResults: SearchResult[] = results
    .filter((r) => r.isSuccess && r.data != null)
    .flatMap((r) => r.data!.results);

  return (
    <div className="space-y-4">
      {/* Per-keyword status badges */}
      <div className="flex flex-wrap gap-2">
        {results.map((r, idx) => {
          const kw = keywords[idx];
          if (r.isFetching) {
            return (
              <Badge key={kw} className="bg-blue-500/10 text-[#58a6ff] border-blue-500/20">
                {kw}: loading...
              </Badge>
            );
          }
          if (r.isError) {
            const err = r.error instanceof Error ? r.error.message : "Error";
            return (
              <Badge key={kw} className="bg-red-500/10 text-[#f85149] border-red-500/20">
                {kw}: {err}
              </Badge>
            );
          }
          if (r.isSuccess) {
            return (
              <Badge key={kw} className="bg-green-500/10 text-[#3fb950] border-green-500/20">
                {kw}
              </Badge>
            );
          }
          return null;
        })}
      </div>

      {/* Loading skeletons */}
      {isAnyLoading && successfulResults.length === 0 && (
        <div className="space-y-4">
          <Skeleton className="h-72 w-full" />
          <Skeleton className="h-72 w-full" />
        </div>
      )}

      {/* Error-only state */}
      {!isAnyLoading && hasAnyError && successfulResults.length === 0 && (
        <p className="py-8 text-center text-[#f85149]/70">
          Failed to load data. Please check your keywords and try again.
        </p>
      )}

      {/* Charts — show when we have any successful data */}
      {successfulResults.length > 0 && (
        <div className="space-y-4">
          <TrendChart
            data={successfulResults}
            metric="post_count"
            title="Post Count Over Time"
          />
          <TrendChart
            data={successfulResults}
            metric="avg_score"
            title="Average Score Over Time"
          />
        </div>
      )}
    </div>
  );
}
