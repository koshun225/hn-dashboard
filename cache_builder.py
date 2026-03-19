"""事前集計スクリプト: 人気キーワードのトレンドデータをキャッシュに保存する。"""

import hashlib
import sys
from pathlib import Path

import duckdb
import pandas as pd

CACHE_DIR = Path("data/cache")
DUCKDB_EXT_DIR = Path(".duckdb_extensions")
HN_PARQUET = "hf://datasets/open-index/hacker-news/data/*/*.parquet"

KEYWORDS = [
    "AI",
    "LLM",
    "Python",
    "JavaScript",
    "React",
    "Vue",
    "Rust",
    "Go",
    "Docker",
    "Kubernetes",
    "TypeScript",
    "Machine Learning",
    "GPT",
    "ChatGPT",
    "blockchain",
]

START_YEAR = 2006
END_YEAR = 2026

QUERY_YEARLY = """
SELECT
  YEAR(time) AS year,
  COUNT(*) AS post_count,
  AVG(score) AS avg_score
FROM read_parquet($1)
WHERE type = 1
  AND LOWER(title) LIKE $2
  AND YEAR(time) BETWEEN $3 AND $4
GROUP BY year
ORDER BY year
"""

QUERY_MONTHLY = """
SELECT
  YEAR(time) AS year,
  MONTH(time) AS month,
  COUNT(*) AS post_count,
  AVG(score) AS avg_score
FROM read_parquet($1)
WHERE type = 1
  AND LOWER(title) LIKE $2
  AND YEAR(time) BETWEEN $3 AND $4
GROUP BY year, month
ORDER BY year, month
"""


def escape_like(keyword: str) -> str:
    return keyword.replace("%", "\\%").replace("_", "\\_")


def cache_key(keyword: str, granularity: str, start: int, end: int) -> str:
    raw = f"{keyword.lower()}_{granularity}_{start}_{end}"
    return hashlib.md5(raw.encode()).hexdigest()


def build_cache():
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    DUCKDB_EXT_DIR.mkdir(parents=True, exist_ok=True)

    conn = duckdb.connect(config={"extension_directory": str(DUCKDB_EXT_DIR)})
    conn.execute("INSTALL httpfs; LOAD httpfs;")
    conn.execute("SET http_timeout=60000")

    total = len(KEYWORDS) * 2
    count = 0

    for keyword in KEYWORDS:
        escaped = escape_like(keyword.lower())
        like_pattern = f"%{escaped}%"

        for granularity, query in [("年次", QUERY_YEARLY), ("月次", QUERY_MONTHLY)]:
            count += 1
            key = cache_key(keyword, granularity, START_YEAR, END_YEAR)
            path = CACHE_DIR / f"{key}.parquet"

            print(f"[{count}/{total}] {keyword} ({granularity})...", end=" ", flush=True)

            try:
                df = conn.execute(query, [HN_PARQUET, like_pattern, START_YEAR, END_YEAR]).fetchdf()

                if granularity == "月次" and not df.empty:
                    df["year_month"] = pd.to_datetime(
                        df["year"].astype(str) + "-" + df["month"].astype(str).str.zfill(2) + "-01"
                    )

                df.to_parquet(path, index=False)
                print(f"OK ({len(df)} rows)")
            except Exception as e:
                print(f"ERROR: {e}")

    conn.close()
    print(f"\nキャッシュ生成完了: {CACHE_DIR}")


if __name__ == "__main__":
    build_cache()
