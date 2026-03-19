import hashlib
import os
from datetime import datetime
from pathlib import Path

import duckdb
import pandas as pd
import plotly.express as px
import streamlit as st

CACHE_DIR = Path("data/cache")
CACHE_DIR.mkdir(parents=True, exist_ok=True)

DUCKDB_EXT_DIR = Path(".duckdb_extensions")
DUCKDB_EXT_DIR.mkdir(parents=True, exist_ok=True)

HN_PARQUET = "hf://datasets/open-index/hacker-news/data/*/*.parquet"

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
    """LIKE ワイルドカード文字をエスケープする。"""
    return keyword.replace("%", "\\%").replace("_", "\\_")


def cache_key(keyword: str, granularity: str, start: int, end: int) -> str:
    raw = f"{keyword.lower()}_{granularity}_{start}_{end}"
    return hashlib.md5(raw.encode()).hexdigest()


def load_cache(key: str) -> pd.DataFrame | None:
    path = CACHE_DIR / f"{key}.parquet"
    if path.exists():
        return pd.read_parquet(path)
    return None


def save_cache(key: str, df: pd.DataFrame) -> None:
    path = CACHE_DIR / f"{key}.parquet"
    df.to_parquet(path, index=False)


@st.cache_data(ttl=86400, show_spinner=False)
def query_keyword(keyword: str, granularity: str, start: int, end: int) -> pd.DataFrame:
    key = cache_key(keyword, granularity, start, end)

    cached = load_cache(key)
    if cached is not None:
        return cached

    escaped = escape_like(keyword.lower())
    like_pattern = f"%{escaped}%"
    query = QUERY_MONTHLY if granularity == "月次" else QUERY_YEARLY

    try:
        conn = duckdb.connect(config={"extension_directory": str(DUCKDB_EXT_DIR)})
        conn.execute("INSTALL httpfs; LOAD httpfs;")
        conn.execute("SET http_timeout=30000")
        df = conn.execute(query, [HN_PARQUET, like_pattern, start, end]).fetchdf()
        conn.close()
    except Exception as e:
        cached = load_cache(key)
        if cached is not None:
            st.warning(f"リモートクエリに失敗しました。キャッシュデータを表示しています。({e})")
            return cached
        raise e

    if granularity == "月次" and not df.empty:
        df["year_month"] = pd.to_datetime(
            df["year"].astype(str) + "-" + df["month"].astype(str).str.zfill(2) + "-01"
        )

    save_cache(key, df)
    return df


def main():
    st.set_page_config(page_title="HN Trend Dashboard", layout="wide")

    with st.sidebar:
        st.title("HN Trend Dashboard")
        st.markdown("Hacker News のキーワードトレンドを可視化")

        st.subheader("キーワード入力")
        keywords = []
        for i in range(5):
            label = f"キーワード {i + 1}" if i > 0 else "キーワード 1（必須）"
            kw = st.text_input(label, key=f"kw_{i}", max_chars=100)
            if kw and kw.strip():
                keywords.append(kw.strip())

        current_year = datetime.now().year
        st.subheader("期間")
        year_range = st.slider(
            "表示期間",
            min_value=2006,
            max_value=current_year,
            value=(2010, current_year),
        )

        st.subheader("表示粒度")
        granularity = st.radio("粒度", ["年次", "月次"], horizontal=True)

        search = st.button("検索", type="primary", use_container_width=True)

    if not search:
        st.markdown("## Hacker News トレンドダッシュボード")
        st.markdown(
            "サイドバーにキーワードを入力して **検索** ボタンを押してください。\n\n"
            "例: `AI`, `React`, `Rust`, `LLM`, `Python`"
        )
        return

    if not keywords:
        st.warning("キーワードを1つ以上入力してください。")
        return

    start_year, end_year = year_range
    all_data_posts = []
    all_data_scores = []
    no_results = []

    with st.spinner("データを取得中..."):
        for kw in keywords:
            try:
                df = query_keyword(kw, granularity, start_year, end_year)
            except Exception as e:
                st.error(f"「{kw}」のクエリに失敗しました: {e}")
                continue

            if df.empty:
                no_results.append(kw)
                continue

            df["keyword"] = kw
            all_data_posts.append(df)
            all_data_scores.append(df)

    if no_results:
        for kw in no_results:
            st.info(f"「{kw}」の検索結果は0件でした。")

    if not all_data_posts:
        if not no_results:
            st.warning("表示できるデータがありません。")
        return

    combined = pd.concat(all_data_posts, ignore_index=True)

    if granularity == "月次":
        x_col = "year_month"
        x_label = "年月"
    else:
        x_col = "year"
        x_label = "年"

    st.markdown(f"### キーワード: {', '.join(keywords)}")

    col1, col2 = st.columns(2)

    with col1:
        fig_posts = px.line(
            combined,
            x=x_col,
            y="post_count",
            color="keyword",
            title="投稿数推移",
            labels={x_col: x_label, "post_count": "投稿数", "keyword": "キーワード"},
            markers=True,
        )
        fig_posts.update_layout(hovermode="x unified")
        st.plotly_chart(fig_posts, use_container_width=True)

    with col2:
        fig_scores = px.line(
            combined,
            x=x_col,
            y="avg_score",
            color="keyword",
            title="平均スコア推移",
            labels={x_col: x_label, "avg_score": "平均スコア", "keyword": "キーワード"},
            markers=True,
        )
        fig_scores.update_layout(hovermode="x unified")
        st.plotly_chart(fig_scores, use_container_width=True)


if __name__ == "__main__":
    main()
