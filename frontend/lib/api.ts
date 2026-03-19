import type { ApiResponse, TrendingData, StatsData, SearchData, ApiErrorBody } from "./types";

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

export class ApiError extends Error {
  code: string;
  param?: string;
  details?: Record<string, unknown>;

  constructor(body: ApiErrorBody) {
    super(body.message);
    this.code = body.code;
    this.param = body.param;
    this.details = body.details;
  }
}

async function fetchApi<T>(path: string): Promise<ApiResponse<T>> {
  const res = await fetch(`${API_BASE}${path}`);
  if (!res.ok) {
    let errorBody;
    try {
      const body = await res.json();
      errorBody = body.error;
    } catch {
      errorBody = { code: "NETWORK_ERROR", message: res.statusText || "Request failed" };
    }
    throw new ApiError(errorBody);
  }
  return res.json();
}

export async function fetchTrending(period: string = "30d") {
  return fetchApi<TrendingData>(`/api/trending?period=${period}`);
}

export async function fetchStats() {
  return fetchApi<StatsData>("/api/stats");
}

export async function fetchSearch(params: {
  keywords: string[];
  startYear: number;
  endYear: number;
  granularity: string;
}) {
  const qs = new URLSearchParams({
    keywords: params.keywords.join(","),
    start_year: String(params.startYear),
    end_year: String(params.endYear),
    granularity: params.granularity,
  });
  return fetchApi<SearchData>(`/api/search?${qs}`);
}
