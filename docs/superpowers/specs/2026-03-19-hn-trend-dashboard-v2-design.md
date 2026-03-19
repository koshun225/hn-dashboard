# HN Trend Dashboard v2 - 設計書

作成日: 2026-03-19

## 概要

Streamlit MVPからFastAPI + Next.jsへのリアーキテクチャ。トレンド概要の自動表示（受動的発見）と詳細キーワード検索（能動的深堀り）を統合したハイブリッドダッシュボード。

## スコープ

### 含むもの

- トレンドキーワードランキング（スパークライン付き、7d/30d/90d/1y切替）
- サマリー統計（Total Posts, Trending Keywords, Top Keyword, Data Since）
- キーワード検索 + トレンドチャート（投稿数・平均スコア推移）
- 複数キーワード比較（最大5つ同時プロット）
- 期間指定（2006〜現在年）、年次/月次粒度切替
- 検索結果のURL共有
- ダークテーマ（GitHub/Grafana風）
- 英語UI

### 含まないもの（将来検討）

- カテゴリ別サマリーカード（カテゴリ定義が未確定のため除外）
- トップ投稿一覧（`/api/search/posts`）
- ドメイン分析
- コメント感情分析
- `/trends/[keyword]` 動的ルート（SEO資産として将来追加）

## アーキテクチャ

```
Next.js Frontend (App Router + ISR)
  /              → Dashboard (ISR, revalidate: 3600)
  /explore       → Keyword search (TanStack Query + client fetch)
        ↓ REST API (直接fetch、プロキシ層なし)
FastAPI Backend (+ CORSMiddleware)
  GET /api/health
  GET /api/trending?period=7d|30d|90d|1y
  GET /api/stats
  GET /api/search?keywords=...&start_year=...&end_year=...&granularity=yearly|monthly
        ↓
  DuckDB (httpfs) → HuggingFace Parquet  [オンデマンド、リクエスト毎に接続生成]
  SQLite (WAL)    → 事前集計キャッシュ    [バッチ結果 + 検索キャッシュ]
        ↓
Independent CLI Batch (cron / GitHub Actions, 日次)
  - Trending keywords 集計
  - Stats 更新
  - SQLite metadata 更新
```

## API設計

### エンドポイント

#### GET /api/health

サービスの稼働状態を返す。

```
Response 200:
{
  "status": "ok",
  "duckdb": "available",
  "sqlite": "available",
  "last_batch_at": "2026-03-19T00:00:00Z"
}

Response 503 (いずれかの接続に失敗):
{
  "status": "degraded",
  "duckdb": "unavailable",
  "sqlite": "available",
  "last_batch_at": "2026-03-19T00:00:00Z"
}
```

ヘルスチェック時にDuckDB接続を一時的に生成してhttpfsの到達性を確認し、即座にクローズする。

#### GET /api/trending

トレンドキーワードランキングを返す。

```
Query params:
  period: "7d" | "30d" | "90d" | "1y" (default: "7d")

Response 200:
{
  "data": {
    "keywords": [
      {
        "keyword": "LLM",
        "post_count": 1523,
        "change_pct": 45.2,
        "direction": "up",
        "sparkline": [120, 135, 180, 210, 250, 310, 318]
      }
    ],
    "period": "7d"
  },
  "meta": {
    "generated_at": "2026-03-19T00:00:00Z",
    "cache_hit": true,
    "query_duration_ms": 3
  }
}
```

#### GET /api/stats

ダッシュボードのサマリー統計を返す。

```
Response 200:
{
  "data": {
    "total_posts": 47000000,
    "trending_up_count": 25,
    "top_keyword": "AI",
    "data_since": 2006
  },
  "meta": {
    "generated_at": "2026-03-19T00:00:00Z",
    "cache_hit": true,
    "query_duration_ms": 1
  }
}
```

`trending_up_count`: 直近7日間で `direction = "up"` のキーワード数。バッチジョブで計算。

#### GET /api/search

キーワードのトレンド時系列データを返す。

```
Query params:
  keywords: string (カンマ区切り、最大5つ)
  start_year: int (default: 2010, min: 2006)
  end_year: int (default: current year, max: current year)
  granularity: "yearly" | "monthly" (default: "yearly")

Response 200:
{
  "data": {
    "results": [
      {
        "keyword": "AI",
        "series": [
          { "period": "2020", "post_count": 15000, "avg_score": 42.3 },
          { "period": "2021", "post_count": 18000, "avg_score": 45.1 }
        ]
      }
    ],
    "query": {
      "keywords": ["AI"],
      "start_year": 2020,
      "end_year": 2025,
      "granularity": "yearly"
    }
  },
  "meta": {
    "generated_at": "2026-03-19T12:34:56Z",
    "cache_hit": false,
    "query_duration_ms": 8500
  }
}
```

`period` フォーマット: yearly の場合 `"2020"`、monthly の場合 `"2020-01"` (YYYY-MM)。

### エラーレスポンス

全エンドポイント共通フォーマット:

```json
{
  "error": {
    "code": "KEYWORD_TOO_LONG",
    "message": "Keyword must be at most 100 characters",
    "param": "keywords"
  }
}
```

エラーコードとHTTPステータスの対応:

| エラーコード | HTTPステータス | 説明 |
|---|---|---|
| `KEYWORD_EMPTY` | 400 | キーワードが空 |
| `KEYWORD_TOO_LONG` | 400 | キーワードが100文字超 |
| `TOO_MANY_KEYWORDS` | 400 | キーワードが5つ超 |
| `INVALID_YEAR_RANGE` | 400 | start_year > end_year または範囲外 |
| `QUERY_TIMEOUT` | 504 | DuckDBクエリが30秒超 |
| `UPSTREAM_UNAVAILABLE` | 503 | HuggingFaceに接続できない |
| `RATE_LIMITED` | 429 | レート制限超過 |

### 入力バリデーション

- 空文字・空白のみのキーワードは無視
- キーワード最大長: 100文字
- LIKEワイルドカード文字（`%`, `_`）はエスケープ
- キーワード数: 最大5つ
- 年の範囲: 2006〜現在年

### CORS設定

Next.jsフロントエンドとFastAPIバックエンドは異なるオリジンで動作するため、`CORSMiddleware` を設定する。

- 開発環境: `allow_origins=["http://localhost:3000"]`
- 本番環境: 環境変数 `CORS_ORIGINS` で設定（例: `https://hn-dashboard.example.com`）
- `allow_methods=["GET"]`（全エンドポイントがGETのみ）
- `allow_headers=["Content-Type"]`

### レート制限

- `/api/search` のみ: 10 requests/minute per IP (slowapi)
- `/api/trending`, `/api/stats` はバッチ結果を返すのみのためレート制限なし
- リバースプロキシ配下では `X-Forwarded-For` ヘッダーからクライアントIPを取得するよう設定

## トレンドアルゴリズム

### キーワード候補の特定

バッチジョブで以下の手順でトレンドキーワードを特定する:

1. HNデータセットの `data/` パーティション（月次更新）を使用し、`YEAR(time)` と `MONTH(time)` で日単位ではなく月単位で集計する
2. 対象期間のストーリー投稿タイトルから、頻出する単語・フレーズを抽出（`type = 1` フィルタ）
3. ストップワード（the, a, is, show hn, ask hn 等）を除外
4. 上位100キーワードを候補とする

### 期間と集計粒度の対応

| period | 比較対象 | sparkline | データソース |
|---|---|---|---|
| `7d` | 直近7日 vs 前7日 | 過去7日分（日別投稿数） | `today/` パーティション |
| `30d` | 直近30日 vs 前30日 | 過去30日分（日別投稿数） | `today/` パーティション |
| `90d` | 直近3ヶ月 vs 前3ヶ月 | 過去6ヶ月分（月別投稿数、6データポイント） | `data/` パーティション |
| `1y` | 直近12ヶ月 vs 前12ヶ月 | 過去12ヶ月分（月別投稿数、12データポイント） | `data/` パーティション |

注: `7d` と `30d` は `today/` パーティション（5分刻み更新）を使用するため、日レベルの粒度で集計可能。`90d` と `1y` は `data/` パーティション（月次更新）を使用し月レベルで集計。

### 指標の計算

- `post_count`: 対象期間のキーワードを含むストーリー投稿数
- `change_pct`: `((current_period - previous_period) / previous_period) * 100`。previous_period が 0 の場合は `null`
- `direction`: `change_pct > 10` → `"up"`, `change_pct < -10` → `"down"`, それ以外 → `"stable"`
- `sparkline`: 期間に応じた時系列データポイント（上表参照）

### ランキング

`change_pct` の降順でソートし、上位50キーワードを返す。`post_count` が極端に少ない（< 5件）キーワードはノイズとして除外。

## フロントエンド設計

### 技術選定

- **フレームワーク**: Next.js 14+ (App Router)
- **UI基盤**: shadcn/ui (ダークテーマカスタマイズ)
- **チャート**: Recharts（折れ線グラフ + スパークライン共用）
- **データフェッチ**: TanStack Query (useQueries で複数キーワード並列)
- **URL状態管理**: nuqs (検索パラメータをURLに同期)

### カラーパレット

- 背景: `#0d1117`
- カード: `#161b22`
- ボーダー: `#30363d`
- テキスト: `#f0f6fc`
- アクセント: `#3fb950`(上昇), `#d29922`(安定), `#f85149`(下降), `#58a6ff`(リンク)

### ページ構成

#### `/` — Dashboard (Server Component, ISR revalidate: 3600)

```
1. Header — ロゴ + ナビゲーション (Dashboard / Explore)
2. Stats Bar — 4つのサマリー指標
3. Trending Keywords — ランキングテーブル (7d/30d/90d/1y切替、スパークライン付き)
```

- ISR により1時間ごとにバックグラウンド再生成
- ユーザーは常にキャッシュ済みページを受け取り、体感が速い

#### `/explore` — Keyword Search (Client Component)

```
1. Header — 共通
2. Search Form — キーワード入力(5つ) + 期間スライダー + 粒度選択
3. Charts — 投稿数推移 + 平均スコア推移 (検索後に表示)
```

- TanStack Query でキーワードごとに並列フェッチ
- nuqs でURL同期 → `/explore?keywords=AI,LLM&start_year=2020&end_year=2026&granularity=monthly`

### URLパラメータとAPIパラメータの対応

フロントエンドのURLパラメータ名はAPIのクエリパラメータ名と統一する:

| URLパラメータ | APIパラメータ | 型 |
|---|---|---|
| `keywords` | `keywords` | string (カンマ区切り) |
| `start_year` | `start_year` | int |
| `end_year` | `end_year` | int |
| `granularity` | `granularity` | "yearly" \| "monthly" |

### コンポーネント構成

```
app/
  (dashboard)/
    page.tsx                  ← Server Component (ISR)
    loading.tsx               ← Suspense fallback (Skeleton)
    _components/
      StatsBar.tsx            ← Server Component
      TrendingTable.tsx       ← Server Component (sparklineデータ含む)
  explore/
    page.tsx                  ← Server Component (シェル)
    _components/
      SearchForm.tsx          ← "use client"
      TrendChart.tsx          ← "use client" (Recharts)
      SearchResults.tsx       ← "use client"

components/
  ui/                         ← shadcn/ui ベース
    Card.tsx
    Badge.tsx
    Skeleton.tsx
  charts/
    SparklineChart.tsx        ← "use client" (Recharts <LineChart> の軽量ラッパー)
    LineChart.tsx             ← "use client"
  layout/
    Header.tsx
    Nav.tsx

lib/
  api.ts                      ← FastAPI fetch wrapper
  types.ts                    ← 共有型定義
```

## バックエンド設計

### 技術選定

- **フレームワーク**: FastAPI
- **データベース**: DuckDB (httpfs経由リモートクエリ)
- **キャッシュ**: SQLite (WALモード、事前集計 + 検索結果キャッシュ)
- **CLI**: click (バッチジョブ)
- **バリデーション**: Pydantic v2
- **ログ**: structlog (構造化ログ)

### DuckDB接続管理

- リクエストごとに新しいDuckDB接続を生成する（DuckDBのインメモリ接続は軽量で生成コストが低い）
- httpfs拡張はアプリ起動時 (lifespan) にプリインストール（`extension_directory` を指定し、コンテナ環境でも確実にロード可能にする）
- `/api/search` では `run_in_executor` でDuckDBクエリとSQLite書き込みの両方をオフロードし、イベントループブロックを回避
- 接続はリクエスト終了時にクローズ（コンテキストマネージャで管理）
- 既知の制約: 同時リクエスト数分だけDuckDB接続が生成される。個人プロジェクト規模では問題ないが、高トラフィック時は接続プールの導入を検討

### DuckDBクエリ

HNデータセットの `type` カラムは整数型。ストーリー投稿は `type = 1` でフィルタする。

### SQLiteキャッシュ設計

SQLite は WALモード (`PRAGMA journal_mode=WAL`) で運用する。これにより、バッチジョブ（書き込み）とAPIサーバー（読み取り）が同時にアクセスしても `SQLITE_BUSY` エラーが発生しない。

テーブル構成:

```sql
-- 検索結果キャッシュ
CREATE TABLE search_cache (
  keyword TEXT NOT NULL,
  granularity TEXT NOT NULL,
  start_year INTEGER NOT NULL,
  end_year INTEGER NOT NULL,
  data JSON NOT NULL,
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  expires_at TIMESTAMP NOT NULL,
  PRIMARY KEY (keyword, granularity, start_year, end_year)
);
CREATE INDEX idx_search_cache_expires ON search_cache(expires_at);

-- トレンドキーワード (バッチ生成)
CREATE TABLE trending (
  period TEXT NOT NULL,
  keyword TEXT NOT NULL,
  post_count INTEGER NOT NULL,
  change_pct REAL,
  direction TEXT NOT NULL,
  sparkline JSON NOT NULL,
  built_at TIMESTAMP NOT NULL,
  PRIMARY KEY (period, keyword)
);

-- サマリー統計 (バッチ生成)
CREATE TABLE stats (
  key TEXT PRIMARY KEY,
  value TEXT NOT NULL,
  built_at TIMESTAMP NOT NULL
);

-- メタデータ
CREATE TABLE metadata (
  key TEXT PRIMARY KEY,
  value TEXT NOT NULL
);
```

### 検索キャッシュのTTL・エビクション

- `expires_at`: 作成時から7日後に設定
- 読み取り時に `expires_at < CURRENT_TIMESTAMP` のエントリはキャッシュミスとして扱い、リモートクエリ実行後に上書き
- バッチジョブの実行時に期限切れエントリを一括削除: `DELETE FROM search_cache WHERE expires_at < CURRENT_TIMESTAMP`
- 最大エントリ数の制約は設けない（7日TTLで自然に制御される）

### バッチジョブ

- 独立CLIコマンドとして実装（FastAPIとは分離）
- `python -m hn_dashboard.batch.cli build-cache` で実行
- cron または GitHub Actions で日次実行
- バッチ処理内容:
  1. DuckDBで期間別トレンドキーワードを集計 → `trending` テーブル更新
  2. 全体統計を計算 → `stats` テーブル更新
  3. `metadata.last_batch_at` を更新
  4. 期限切れの `search_cache` エントリを削除
- バッチ失敗時もAPIサーバーは正常動作（前回のキャッシュを返す）

### ログ

- structlog で構造化ログを出力
- 記録対象:
  - `/api/search` のクエリ実行時間、キャッシュヒット/ミス
  - DuckDBクエリのタイムアウトや接続エラー
  - バッチジョブの開始/完了/失敗
- ログレベル: INFO（通常）、WARNING（キャッシュフォールバック）、ERROR（クエリ失敗）

### プロジェクト構成

```
backend/
  hn_dashboard/
    __init__.py
    config.py                 # Pydantic BaseSettings
    lifespan.py               # DuckDB httpfs プリインストール, SQLite接続
    dependencies.py           # FastAPI Depends (DuckDB接続生成)
    api/
      __init__.py
      routes/
        health.py
        trending.py
        stats.py
        search.py
    core/
      duckdb_client.py        # DuckDBクエリロジック
      cache_store.py          # SQLite読み書き
      keyword_utils.py        # escape_like等
    batch/
      builder.py              # 集計ロジック
      cli.py                  # click CLIエントリ
    models/
      responses.py            # Pydantic レスポンスモデル
  app.py                      # FastAPI インスタンス生成
  pyproject.toml
  data/
    cache.db                  # SQLiteキャッシュ
```

## エラーハンドリング

### HuggingFace障害時

1. SQLiteにキャッシュがあればそれを返す + `meta.cache_hit: true` + レスポンスヘッダーに警告
2. キャッシュもなければ 503 `UPSTREAM_UNAVAILABLE` を返す

### DuckDBクエリタイムアウト

- `SET query_timeout=30000` で30秒制限
- タイムアウト時は 504 `QUERY_TIMEOUT` を返す

### FastAPI例外ハンドラー

- Pydantic ValidationError → 統一エラーフォーマットに変換（Pydantic内部構造をAPIに漏洩させない）
- DuckDB例外 → 内部構造を隠蔽して返す
- カスタム例外ハンドラーで全エラーを統一フォーマットに変換

## テスト戦略

### バックエンド

- **core/duckdb_client.py**: ローカルParquetファイルを使った単体テスト（httpfs不要）
- **core/cache_store.py**: インメモリSQLiteを使った単体テスト
- **api/routes/**: FastAPI TestClient を使った統合テスト（DuckDBをモックまたはローカルParquet）
- **batch/builder.py**: ローカルParquetを使った単体テスト

### フロントエンド

- **コンポーネント**: Vitest + Testing Library で主要コンポーネントのレンダリングテスト
- **API連携**: MSW (Mock Service Worker) でAPIレスポンスをモック

### E2E

- 初期段階ではE2Eテストは不要（手動確認で十分な規模）

## デプロイ

- ローカル開発優先（デプロイ先は未定）
- フロントエンド: `npm run dev` (Next.js, port 3000)
- バックエンド: `uvicorn app:app --reload` (FastAPI, port 8000)
- バッチ: `python -m hn_dashboard.batch.cli build-cache`

## パフォーマンス目安

- Dashboard ページ: ISRキャッシュにより <100ms
- `/api/trending`, `/api/stats`: SQLiteから返すため <10ms
- `/api/search` キャッシュヒット: <10ms
- `/api/search` リモートクエリ: 5〜15秒

## MVPからの移行メモ

- MVPの `type = 1` フィルタを継続使用（MVPデザインスペックの `type = 'story'` は誤り）
- MVPのキャッシュ粒度ラベル（`"年次"` / `"月次"`）はv2では `"yearly"` / `"monthly"` に変更。MVPキャッシュとの互換性はない（新規構築）
- `app.py` と `cache_builder.py` の共通ロジック（`escape_like`, クエリテンプレート）は `core/` に統合
