# HN Trend Dashboard v2 - 設計書

作成日: 2026-03-19

## 概要

Streamlit MVPからFastAPI + Next.jsへのリアーキテクチャ。トレンド概要の自動表示（受動的発見）と詳細キーワード検索（能動的深堀り）を統合したハイブリッドダッシュボード。

## スコープ

### 含むもの

- トレンドキーワードランキング（スパークライン付き、30d/90d/1y切替）
- サマリー統計（Total Posts, Trending Up Count, Top Keyword, Data Since）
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
                   StatsBar: Server Component
                   TrendingTable: "use client" (period切替 → TanStack Query)
  /explore       → Keyword search (TanStack Query + nuqs)
        ↓ REST API (直接fetch、プロキシ層なし)
FastAPI Backend (+ CORSMiddleware)
  GET /api/health
  GET /api/health/deep
  GET /api/trending?period=30d|90d|1y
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

### レスポンス共通仕様

全 200 レスポンスの `meta` フィールド:

```json
{
  "meta": {
    "generated_at": "2026-03-19T12:00:00Z",
    "data_updated_at": "2026-03-19T00:00:00Z",
    "cache_hit": true,
    "stale_fallback": false,
    "query_duration_ms": 3
  }
}
```

- `generated_at`: APIレスポンス生成時刻（リクエスト処理時）
- `data_updated_at`: データの実際の生成時刻（バッチ実行時刻 or キャッシュ作成時刻）
- `cache_hit`: SQLiteキャッシュからの取得かどうか
- `stale_fallback`: HuggingFace障害時に古いキャッシュで代替した場合 `true`
- `query_duration_ms`: 処理時間

### HTTPキャッシュヘッダー

- `/api/trending`, `/api/stats`: `Cache-Control: public, max-age=3600, stale-while-revalidate=86400`
- `/api/search`: `Cache-Control: private, max-age=600`
- `/api/health`: `Cache-Control: no-cache`

### エンドポイント

#### GET /api/health

軽量ヘルスチェック。DuckDB httpfs拡張のロード状態フラグとSQLite接続を確認。リモートHTTPリクエストは発行しない。

```
Response 200:
{
  "status": "ok",
  "duckdb_extension_loaded": true,
  "sqlite": "available",
  "last_batch_at": "2026-03-19T00:00:00Z"
}

Response 503 (いずれかに問題あり):
{
  "status": "degraded",
  "duckdb_extension_loaded": false,
  "sqlite": "available",
  "last_batch_at": null
}
```

`last_batch_at`: バッチが一度も実行されていない場合は `null`。

#### GET /api/health/deep

HuggingFace Parquetへの実際のアクセスを含む深いヘルスチェック。`SELECT 1 FROM read_parquet('hf://...') LIMIT 1` を実行（タイムアウト: 5秒）。監視ツール向け。通常のliveness probeには `/api/health` を使用する。

```
Response 200:
{
  "status": "ok",
  "duckdb_remote_query": "available",
  "query_duration_ms": 1200
}

Response 503:
{
  "status": "degraded",
  "duckdb_remote_query": "unavailable",
  "error": "Connection timeout after 5000ms"
}
```

#### GET /api/trending

トレンドキーワードランキングを返す。

```
Query params:
  period: "30d" | "90d" | "1y" (default: "30d")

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
    "query": {
      "period": "30d"
    }
  },
  "meta": { ... }
}
```

`sparkline` 配列の要素数は `period` により異なる:

| period | sparkline要素数 | 各要素の意味 |
|---|---|---|
| `7d` | 7 | 日別投稿数 |
| `30d` | 30 | 日別投稿数 |
| `90d` | 6 | 月別投稿数（直近6ヶ月） |
| `1y` | 12 | 月別投稿数（直近12ヶ月） |

バッチ未実行時: `keywords: []` + `meta.data_updated_at: null` を返す（200）。フロントエンドは空配列時に「Data is being prepared...」プレースホルダーを表示する。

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
  "meta": { ... }
}
```

- `trending_up_count`: 直近30日間で `direction = "up"` のキーワード数。バッチジョブで計算。
- `data_since`: 整数（年）。データセットの開始年。

バッチ未実行時: 全値 `null` + `meta.data_updated_at: null`（200）。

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
  "meta": { ... }
}
```

- `period` フォーマット: yearly → `"2020"`、monthly → `"2020-01"` (YYYY-MM)。DuckDB側で `STRFTIME('%Y-%m', time)` を使用して生成。
- 月次 + 10年超の期間指定: 許容するが、データポイント数が120を超える場合はレスポンスに `meta.warning: "Large dataset: consider narrowing the date range"` を付与。
- キャッシュはキーワード単位で管理する。複数キーワードのリクエストは個別にキャッシュを確認し、未キャッシュ分のみDuckDBクエリを発行して `asyncio.gather` で並列実行する。

### エラーレスポンス

全エンドポイント共通フォーマット:

```json
{
  "error": {
    "code": "INVALID_YEAR_RANGE",
    "message": "start_year must be between 2006 and 2026",
    "param": "start_year",
    "details": { "provided": 2005, "min": 2006, "max": 2026 }
  }
}
```

`details` フィールドはバリデーションエラー時にのみ付与。クライアントが入力値と制約値を確認できるようにする。

エラーコードとHTTPステータスの対応:

| エラーコード | HTTPステータス | 説明 |
|---|---|---|
| `KEYWORD_EMPTY` | 400 | キーワードが空 |
| `KEYWORD_TOO_LONG` | 400 | キーワードが100文字超 |
| `KEYWORD_INVALID_CHARS` | 400 | 制御文字（ASCII 0x00-0x1F）を含む |
| `TOO_MANY_KEYWORDS` | 400 | キーワードが5つ超 |
| `INVALID_YEAR_RANGE` | 400 | start_year > end_year または範囲外 |
| `QUERY_TIMEOUT` | 504 | DuckDBクエリが30秒超 |
| `UPSTREAM_UNAVAILABLE` | 503 | HuggingFaceに接続できない（キャッシュもない） |
| `RATE_LIMITED` | 429 | レート制限超過 |

### 入力バリデーション

- 空文字・空白のみのキーワードは無視
- キーワード最大長: 100文字
- 制御文字（ASCII 0x00-0x1F）を含むキーワードは 400 エラー
- LIKEワイルドカードのエスケープ順序: `\` → `%` → `_`（バックスラッシュを先にエスケープ）
- キーワード数: 最大5つ
- 年の範囲: 2006〜現在年
- キーワードはキャッシュ格納前に `lower()` で正規化する（`AI` と `ai` は同一エントリ）

### CORS設定

Next.jsフロントエンドとFastAPIバックエンドは異なるオリジンで動作するため、`CORSMiddleware` を設定する。

- 開発環境: `allow_origins=["http://localhost:3000"]`
- 本番環境: 環境変数 `CORS_ORIGINS` で設定（カンマ区切り文字列、例: `https://hn-dashboard.example.com`）。Pydantic BaseSettings で `list[str]` にパースする（`@field_validator` でカンマ split）。ワイルドカード `"*"` は禁止。
- `allow_methods=["GET"]`
- `allow_headers=["Content-Type", "Accept"]`
- `allow_credentials=False`（認証なし、Cookie不要）

### レート制限

- `/api/search` のみ: 10 requests/minute per IP (slowapi)
- 429 レスポンスには `Retry-After` ヘッダー（ウィンドウリセットまでの残秒数）を含む
- `/api/trending`, `/api/stats` はバッチ結果を返すのみのためレート制限なし
- リバースプロキシ配下では `X-Forwarded-For` ヘッダーからクライアントIPを取得するよう設定

## トレンドアルゴリズム

> **検証結果:** `today/` パーティションは存在しないため、フォールバック方針を適用。`7d` を廃止し `30d|90d|1y` で運用。全期間 `data/` パーティションを使用。

### 前提: データセットパーティション構造の検証

実装着手前に以下のクエリで `today/` パーティションの存在を確認する:

```sql
SELECT * FROM read_parquet('hf://datasets/open-index/hacker-news/today/*/*.parquet') LIMIT 5;
```

**`today/` パーティションが存在する場合:** 以下の「期間と集計粒度の対応」テーブルの通りに実装する。

**`today/` パーティションが存在しない場合（フォールバック）:** `7d` と `30d` を廃止し、period を `30d|90d|1y` に変更する。`30d` は `data/` パーティションの直近月のデータを日付フィルタして代替する（`time >= CURRENT_DATE - INTERVAL 30 DAY`）。

### キーワード候補の抽出

バッチジョブで以下の手順でトレンドキーワードを特定する:

1. DuckDB SQL で対象期間のストーリータイトルをトークン展開:
   ```sql
   SELECT UNNEST(string_split(LOWER(title), ' ')) AS word, COUNT(*) AS cnt
   FROM 'hf://...'
   WHERE type = 1 AND time >= ?
   GROUP BY word
   HAVING cnt >= 5
   ORDER BY cnt DESC
   ```
2. Python 側でストップワードをフィルタ。ストップワードリストは `core/keyword_utils.py` に定数として定義:
   - 英語一般: `the, a, an, is, are, was, were, in, on, at, to, for, of, and, or, not, with, by, from, it, its, this, that, as, be, has, have, had, do, does, did, will, would, can, could, should, may, might, my, your, i, we, you, he, she, they, what, how, why, who, when, where, which, no, yes`
   - HN特有: `show, ask, tell, hn, new, one, use, using, get, make, just, like, more, than, about, into, over, out, up, don't, all, any, some, other, been, being, if, but, then`
3. ユニグラムのみ対象（バイグラムは将来検討）
4. 上位100キーワードを候補とする

### 期間と集計粒度の対応

| period | 比較対象 | sparkline要素数 | sparkline各要素 | データソース |
|---|---|---|---|---|
| `30d` | 直近30日 vs 前30日 | 30 | 日別投稿数 | `data/` パーティション (日付フィルタ) |
| `90d` | 直近3ヶ月 vs 前3ヶ月 | 6 | 月別投稿数 | `data/` パーティション |
| `1y` | 直近12ヶ月 vs 前12ヶ月 | 12 | 月別投稿数 | `data/` パーティション |

### 指標の計算

- `post_count`: 対象期間のキーワードを含むストーリー投稿数
- `change_pct`: `((current - previous) / previous) * 100`。`previous = 0` の場合は `null`
- `direction`:
  - `change_pct > 10` → `"up"`
  - `change_pct < -10` → `"down"`
  - `change_pct` が -10〜10 の範囲 → `"stable"`
  - `change_pct` が `null` → `"new"`（前期比較不可能な新出キーワード）
- `sparkline`: 期間に応じた時系列データポイント（上表参照）

フロントエンド表示ルール:
- `"up"`: 緑バッジ (`#3fb950`) + 上矢印
- `"down"`: 赤バッジ (`#f85149`) + 下矢印
- `"stable"`: 黄バッジ (`#d29922`) + 横矢印
- `"new"`: 青バッジ (`#58a6ff`) + "NEW" テキスト

### ランキング

`change_pct` の降順でソートし、上位50キーワードを返す。`post_count < 5` のキーワードはノイズとして除外。`change_pct` が `null`（`direction: "new"`）のキーワードは末尾に配置。

## フロントエンド設計

### 技術選定

- **フレームワーク**: Next.js 14+ (App Router)
- **UI基盤**: shadcn/ui (ダークテーマカスタマイズ)
- **メインチャート**: Recharts（`/explore` の折れ線グラフ）
- **スパークライン**: SVGパス直接生成の軽量コンポーネント（Rechartsはバンドルが重いためスパークラインには使用しない）
- **データフェッチ**: TanStack Query (useQueries で複数キーワード並列)
- **URL状態管理**: nuqs v2（`app/layout.tsx` に `NuqsAdapter` を設置）

### カラーパレット

- 背景: `#0d1117`
- カード: `#161b22`
- ボーダー: `#30363d`
- テキスト: `#f0f6fc`
- アクセント: `#3fb950`(上昇/up), `#d29922`(安定/stable), `#f85149`(下降/down), `#58a6ff`(新規/new, リンク)

### ページ構成

#### `/` — Dashboard

```
1. Header — ロゴ + ナビゲーション (Dashboard / Explore)
2. Stats Bar — 4つのサマリー指標 (Server Component)
3. Trending Keywords — ランキングテーブル (Client Component, period切替付き)
```

**レンダリング戦略:**
- `page.tsx` (Server Component, ISR `revalidate: 3600`): `fetch('/api/stats')` と `fetch('/api/trending?period=30d')` を `Promise.all` で並列実行し、初期データを props として子コンポーネントに渡す。
- `StatsBar` (Server Component): 親から受け取った stats データを表示するのみ。
- `TrendingTable` (`"use client"`): 初期データは props で受け取り（ISRプリレンダリング）、period タブ切替時に TanStack Query で `/api/trending?period=xxx` をクライアントフェッチする。`?period=30d` のURLパラメータは nuqs で管理し、リロード時に選択状態を復元可能にする。
- Stats Bar と TrendingTable を別々の `<Suspense>` でラップし、Stats Bar を先に表示する（ストリーミング）。

#### `/explore` — Keyword Search

```
1. Header — 共通
2. Search Form — キーワード入力(5つ) + 期間スライダー + 粒度選択
3. Charts — 投稿数推移 + 平均スコア推移 (検索後に表示)
```

**レンダリング戦略:**
- `page.tsx` (Server Component): シェルのみ。`generateMetadata` で `searchParams.keywords` を読み取り、動的 OGP タグを生成する（例: `og:title="AI vs LLM trend on Hacker News"`）。UIの状態管理は一切行わない。
- `SearchForm.tsx` (`"use client"`): nuqs v2 の `useQueryStates` でURL パラメータ (`keywords`, `start_year`, `end_year`, `granularity`) を管理。nuqs がURLから直接読み取るため、Server Component の `searchParams` からの受け渡しは不要。
- `SearchResults.tsx` (`"use client"`): nuqs から読んだ値で TanStack Query の `useQueries` を起動。キーワードごとに個別の loading/error 状態を持つ。

**TanStack Query 設定:**
- `staleTime: 5 * 60 * 1000` (5分)
- タイムアウト系エラー (504) と上流障害 (503): `retry: 0`（リトライしない）
- バリデーションエラー (400): `retry: 0`
- 429 レスポンス: `Retry-After` ヘッダーの値に基づいて `retryDelay` を設定
- キーワードごとの独立した loading 状態: 「AI: Loading... | LLM: Done」のように個別表示
- 部分的成功: 成功したキーワードのみチャートに描画し、失敗したキーワードはエラーバッジで表示

**URL同期:** `/explore?keywords=AI,LLM&start_year=2020&end_year=2026&granularity=monthly`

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
  layout.tsx                    ← NuqsAdapter 設置
  (dashboard)/
    page.tsx                    ← Server Component (ISR, データフェッチ)
    loading.tsx                 ← Route-level Suspense fallback
    _components/
      StatsBar.tsx              ← Server Component (props受け取り)
      TrendingTable.tsx         ← "use client" (period切替, TanStack Query)
  explore/
    page.tsx                    ← Server Component (generateMetadata のみ)
    _components/
      SearchForm.tsx            ← "use client" (nuqs useQueryStates)
      TrendChart.tsx            ← "use client" (Recharts, dynamic import ssr:false)
      SearchResults.tsx         ← "use client" (TanStack Query useQueries)

components/
  ui/                           ← shadcn/ui ベース
    Card.tsx
    Badge.tsx
    Skeleton.tsx
  charts/
    Sparkline.tsx               ← "use client" (SVGパス直接描画、軽量)
    TrendLineChart.tsx          ← "use client" (Recharts, dynamic import ssr:false)
  layout/
    Header.tsx
    Nav.tsx

lib/
  api.ts                        ← FastAPI fetch wrapper + ApiError class
  types.ts                      ← 共有型定義
  query-keys.ts                 ← TanStack Query キー定義
```

Recharts は `window` を参照するため、Server Component ツリーからは `dynamic(() => import(...), { ssr: false })` で読み込む。Sparkline は SVG 直接生成のため `ssr: false` 不要。

### TypeScript 型定義 (`lib/types.ts`)

```typescript
// API レスポンス共通
interface ApiMeta {
  generated_at: string;
  data_updated_at: string | null;
  cache_hit: boolean;
  stale_fallback: boolean;
  query_duration_ms: number;
  warning?: string;
}

interface ApiResponse<T> {
  data: T;
  meta: ApiMeta;
}

// エラー
interface ApiErrorBody {
  code: string;
  message: string;
  param?: string;
  details?: Record<string, unknown>;
}

// /api/trending
type Direction = "up" | "down" | "stable" | "new";

interface TrendingKeyword {
  keyword: string;
  post_count: number;
  change_pct: number | null;
  direction: Direction;
  sparkline: number[];
}

interface TrendingData {
  keywords: TrendingKeyword[];
  query: { period: string };
}

// /api/stats
interface StatsData {
  total_posts: number | null;
  trending_up_count: number | null;
  top_keyword: string | null;
  data_since: number | null;
}

// /api/search
interface SearchSeries {
  period: string;
  post_count: number;
  avg_score: number;
}

interface SearchResult {
  keyword: string;
  series: SearchSeries[];
}

interface SearchData {
  results: SearchResult[];
  query: {
    keywords: string[];
    start_year: number;
    end_year: number;
    granularity: "yearly" | "monthly";
  };
}
```

`lib/api.ts` は `ApiError extends Error` を定義し、`code` フィールドで型安全にエラーハンドリングを行えるようにする。

## バックエンド設計

### 技術選定

- **フレームワーク**: FastAPI
- **データベース**: DuckDB (httpfs経由リモートクエリ)
- **キャッシュ**: SQLite (WALモード、事前集計 + 検索結果キャッシュ)
- **CLI**: click (バッチジョブ)
- **バリデーション**: Pydantic v2
- **ログ**: structlog (構造化ログ)

### 設定 (`config.py`)

Pydantic BaseSettings で全設定を一元管理:

```python
class Settings(BaseSettings):
    sqlite_path: Path = Path("data/cache.db")
    duckdb_extension_dir: Path = Path(".duckdb_extensions")
    cors_origins: list[str] = ["http://localhost:3000"]
    duckdb_query_timeout_ms: int = 30000
    duckdb_http_timeout_ms: int = 30000
    batch_duckdb_http_timeout_ms: int = 120000
```

バッチCLIと FastAPI の両方が `Settings` から `sqlite_path` を参照する。コンテナ環境では環境変数 `SQLITE_PATH` でオーバーライドし、永続ボリュームを指定する。

### DuckDB接続管理

- リクエストごとに新しいDuckDB接続を生成する（DuckDBのインメモリ接続は軽量で生成コストが低い）
- httpfs拡張はアプリ起動時 (lifespan) にプリインストール（`extension_directory` を指定し、コンテナ環境でも確実にロード可能にする）
- `/api/search` では DuckDB接続の生成とクエリ実行の両方を `run_in_executor` 内の同一スレッドで完結させる（DuckDB接続はスレッドセーフでないため、スレッド境界を跨がない）
- 接続はリクエスト終了時にクローズ（コンテキストマネージャで管理）
- 既知の制約: 同時リクエスト数分だけDuckDB接続が生成される。個人プロジェクト規模では問題ないが、高トラフィック時は接続プールの導入を検討

### DuckDBタイムアウト設定

APIサーバーとバッチジョブで異なるタイムアウトを使用する:

- APIサーバー (`/api/search`): `SET http_timeout={settings.duckdb_http_timeout_ms}` + `SET query_timeout={settings.duckdb_query_timeout_ms}`（デフォルト各30秒）
- バッチジョブ: `SET http_timeout={settings.batch_duckdb_http_timeout_ms}`（デフォルト120秒、全件スキャンのため長め）

### DuckDBクエリ

HNデータセットの `type` カラムは整数型。ストーリー投稿は `type = 1` でフィルタする。

月次クエリの `period` フィールドは DuckDB SQL 内で直接生成する:
```sql
STRFTIME('%Y-%m', time) AS period
```

### SQLiteキャッシュ設計

SQLite は WALモード (`PRAGMA journal_mode=WAL`) で運用する。これにより、バッチジョブ（書き込み）とAPIサーバー（読み取り）が同時にアクセスしても `SQLITE_BUSY` エラーが発生しない。

SQLite 接続は `check_same_thread=False` で生成し、`run_in_executor` 内からのアクセスを許可する。書き込み時は `threading.Lock` で排他制御する。

テーブル構成:

```sql
-- 検索結果キャッシュ（キーワードは lower() 正規化済み）
CREATE TABLE search_cache (
  keyword TEXT NOT NULL COLLATE NOCASE,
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
- キーワードは格納前に `lower()` 正規化する

### バッチジョブ

- 独立CLIコマンドとして実装（FastAPIとは分離）
- `python -m hn_dashboard.batch.cli build-cache` で実行
- cron または GitHub Actions で日次実行
- 冪等性: バッチは何度実行しても同じ結果になる

**トランザクション境界:**
1. 新データを一時テーブル (`trending_new`) に書き込む
2. 単一トランザクション内で:
   - `DELETE FROM trending` → `INSERT INTO trending SELECT * FROM trending_new`
   - `stats` テーブルの全値を更新（`INSERT OR REPLACE`）
   - `metadata.last_batch_at` を更新
3. トランザクション commit
4. 一時テーブル削除
5. 期限切れの `search_cache` エントリを削除

途中失敗時は commit されず、前回のデータが維持される。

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
    config.py                 # Pydantic BaseSettings (sqlite_path, cors_origins等)
    lifespan.py               # DuckDB httpfs プリインストール, SQLite接続(WAL)
    dependencies.py           # FastAPI Depends (DuckDB接続生成)
    api/
      __init__.py
      routes/
        health.py             # /api/health, /api/health/deep
        trending.py
        stats.py
        search.py
    core/
      duckdb_client.py        # DuckDBクエリロジック
      cache_store.py          # SQLite読み書き (check_same_thread=False, Lock)
      keyword_utils.py        # escape_like (\ → % → _ 順), stopwords, lower正規化
    batch/
      builder.py              # 集計ロジック (トランザクション境界管理)
      cli.py                  # click CLIエントリ
    models/
      responses.py            # Pydantic レスポンスモデル
  app.py                      # FastAPI インスタンス生成 (CORSMiddleware設定)
  pyproject.toml
  data/
    cache.db                  # SQLiteキャッシュ (環境変数でパス変更可)
```

## エラーハンドリング

### HuggingFace障害時

1. SQLiteにキャッシュがあればそれを返す + `meta.stale_fallback: true` + `meta.data_updated_at` にキャッシュ生成時刻
2. キャッシュもなければ 503 `UPSTREAM_UNAVAILABLE` を返す

### DuckDBクエリタイムアウト

- `SET query_timeout` + `SET http_timeout` で制限（config.py で管理）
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
- コンテナ環境では `SQLITE_PATH` 環境変数で永続ボリュームのパスを指定

## パフォーマンス目安

- Dashboard ページ: ISRキャッシュにより <100ms
- `/api/trending`, `/api/stats`: SQLiteから返すため <10ms
- `/api/search` キャッシュヒット: <10ms
- `/api/search` リモートクエリ: 5〜15秒

## MVPからの移行メモ

- MVPの `type = 1` フィルタを継続使用（MVPデザインスペックの `type = 'story'` は誤り）
- MVPのキャッシュ粒度ラベル（`"年次"` / `"月次"`）はv2では `"yearly"` / `"monthly"` に変更。MVPキャッシュとの互換性はない（新規構築）
- `app.py` と `cache_builder.py` の共通ロジック（`escape_like`, クエリテンプレート）は `core/` に統合（移行の第1ステップ）
- MVPの `escape_like` はバックスラッシュのエスケープが欠落しているため、v2で修正する
