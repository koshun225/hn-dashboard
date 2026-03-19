export const queryKeys = {
  trending: (period: string) => ["trending", period] as const,
  stats: () => ["stats"] as const,
  search: (keyword: string, startYear: number, endYear: number, granularity: string) =>
    ["search", keyword, startYear, endYear, granularity] as const,
};
