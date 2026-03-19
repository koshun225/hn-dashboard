# HN Trend Dashboard MVP - 設計書

作成日: 2026-03-19

## 概要

Hacker Newsの全投稿データ（4,700万件超、2006〜現在）を使い、技術キーワードのトレンド推移を可視化するStreamlitダッシュボード。HuggingFace上のParquetデータセットをDuckDBでクエリし、Streamlit Cloudで公開する。

## MVP スコープ

### 含むもの

- キーワードトレンドチャート（投稿数推移 + 平均スコア推移）
- 複数キーワード比較（最大5つ同時プロット）
- 期間指定（2006〜現在年、スライダー選択）
- 年次/月次の表示粒度切替（年次がデフォルト）
- ハイブリッドキャッシュ（事前集計 + オンデマンドクエリ）

### 含まないもの（v2以降）

- トップ投稿一覧
- ドメイン分析
- コメント感情分析
- リアルタイム更新
- キャッシュの自動更新

## アーキテクチャ

### 全体構成

```
[HuggingFace Parquet] → DuckDB (httpfs) → Pandas DataFrame → Streamlit + Plotly
                                        ↓
                            [ローカルキャッシュ (Parquet)]
```

シンプルStreamlit + DuckDB直結のアプローチを採用。`app.py` 1ファイルにメインロジックを集約し、キャッシュ生成は別スクリプトに分離する。

### ファイル構造

```
hn-dashboard/
├── app.py                  # Streamlit メインアプリ
├── cache_builder.py        # 事前集計スクリプト
├── data/
│   └── cache/              # キャッシュ済み集計結果 (Parquet)
├── requirements.txt        # 依存パッケージ
└── .streamlit/
    └── config.toml         # Streamlit設定（テーマ等）
```

## データアクセス

### DuckDB セットアップ

初回接続時に httpfs 拡張をインストール・ロードする:
```python
conn = duckdb.connect()
conn.execute("INSTALL httpfs; LOAD httpfs;")
```

### DuckDBクエリ

```sql
SELECT
  YEAR(time) AS year,
  COUNT(*) AS post_count,
  AVG(score) AS avg_score
FROM 'hf://datasets/open-index/hacker-news/data/*/*.parquet'
WHERE type = 'story'
  AND LOWER(title) LIKE $1
  AND YEAR(time) BETWEEN $2 AND $3
GROUP BY year
ORDER BY year
```

- **パラメータ化クエリ必須**: `conn.execute(query, [f"%{keyword}%", start_year, end_year])` でSQLインジェクションを防止
- 月次の場合は `MONTH(time)` を追加してGROUP BY
- `LOWER(title)` で大文字小文字を区別しない検索
- `type = 'story'` でストーリー投稿のみに限定（コメント・ジョブ・ポール等を除外）
- 検索対象は `title` のみ（`text` やURLは含めない）
- クエリタイムアウト: 30秒（DuckDBの `SET query_timeout=30000` で設定）

### キャッシュ戦略

- **キャッシュキー**: `{keyword}_{granularity}_{start}_{end}` のハッシュ
- **保存形式**: Parquet（1キーワードあたり数KB）
- **インメモリキャッシュ**: `st.cache_data(ttl=86400)` で24時間
- **データフロー**:
  1. ユーザーがキーワード入力
  2. `data/cache/` にキャッシュがあればそこから読む
  3. なければDuckDB + httpfsでリモートクエリ → 結果をキャッシュに保存
  4. Pandas DataFrame → Plotlyチャート描画

### 事前集計対象キーワード

AI, LLM, Python, JavaScript, React, Vue, Rust, Go, Docker, Kubernetes, TypeScript, Machine Learning, GPT, ChatGPT, blockchain

### 事前集計の運用

- `cache_builder.py` はデプロイ前に手動実行
- 生成されたキャッシュファイル（`data/cache/*.parquet`）はGitリポジトリにコミットする
- ファイルサイズは15キーワード × 2粒度 × 数KB = 合計100KB未満のため、Gitでの管理に問題なし
- 更新頻度: 月1回程度、手動で再生成してコミット

### 入力バリデーション

- 空文字・空白のみのキーワードは無視
- キーワードの最大長: 100文字
- LIKE ワイルドカード文字（`%`, `_`）はエスケープして扱う
- 全5フィールドが空の場合: 検索ボタン押下時に「キーワードを1つ以上入力してください」と表示
- 結果が0件のキーワード: チャート上に表示せず、「"xxx" の検索結果は0件でした」とメッセージ表示

## UI設計

### 言語

日本語（キーワード入力は英語）

### サイドバー

- タイトル: 「HN Trend Dashboard」
- キーワード入力: `st.text_input` × 5（空欄は無視）
- 期間指定: `st.slider` で範囲選択（2006〜現在年、デフォルト2010〜現在年）
- 表示粒度: `st.radio` で「年次」/「月次」切替
- 検索ボタン: `st.button("検索")`

### メインエリア

- ヘッダー: 入力キーワードの表示
- チャート1: 投稿数推移（Plotly折れ線グラフ、キーワードごとに色分け）
- チャート2: 平均スコア推移（同レイアウト）
- 読み込み中: `st.spinner` でローディング表示
- キャッシュ利用時: 「キャッシュから取得しました」の表示

### テーマ

Streamlitダークテーマ（`.streamlit/config.toml` で設定）

## 依存パッケージ

```
streamlit
duckdb
plotly
pandas
```

## 制約と対応

### Streamlit Cloud制約

- **メモリ上限（1GB）**: 集計済みデータのみメモリに載るため問題なし
- **ディスク**: `data/cache/` は一時ストレージ（再デプロイ時リセット）
- **認証**: 不要（HuggingFace Publicデータセット）

### パフォーマンス目安

- キャッシュヒット時: <1秒
- リモートクエリ（新規キーワード）: 5〜15秒
- 事前集計済みキーワード: <1秒

## エラーハンドリング

- リモートクエリ失敗時（429/タイムアウト）: キャッシュがあればそれを返す + 警告表示
- キャッシュもなければ: エラーメッセージ表示

## デプロイ

- **プラットフォーム**: Streamlit Cloud
- **方法**: GitHubリポジトリ連携
- **エントリポイント**: `app.py`
