export interface ApiMeta {
  generated_at: string;
  data_updated_at: string | null;
  cache_hit: boolean;
  stale_fallback: boolean;
  query_duration_ms: number;
  warning?: string;
}

export interface ApiResponse<T> {
  data: T;
  meta: ApiMeta;
}

export interface ApiErrorBody {
  code: string;
  message: string;
  param?: string;
  details?: Record<string, unknown>;
}

export type Direction = "up" | "down" | "stable" | "new";

export interface TrendingKeyword {
  keyword: string;
  post_count: number;
  change_pct: number | null;
  direction: Direction;
  sparkline: number[];
}

export interface TrendingData {
  keywords: TrendingKeyword[];
  query: { period: string };
}

export interface StatsData {
  total_posts: number | null;
  trending_up_count: number | null;
  top_keyword: string | null;
  data_since: number | null;
}

export interface SearchSeries {
  period: string;
  post_count: number;
  avg_score: number;
}

export interface SearchResult {
  keyword: string;
  series: SearchSeries[];
}

export interface SearchData {
  results: SearchResult[];
  query: {
    keywords: string[];
    start_year: number;
    end_year: number;
    granularity: "yearly" | "monthly";
  };
}
