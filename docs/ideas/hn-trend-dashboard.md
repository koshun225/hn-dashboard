# HN Trend Dashboard - Hacker Newsトレンド可視化ダッシュボード

作成日: 2026-03-19

## 概要

Hacker Newsの全投稿データ（4,700万件超、2006〜現在）を使って、技術トレンドの推移を可視化するインタラクティブダッシュボード。HuggingFace上のParquetデータセットをDuckDBでクエリし、Streamlit or Gradioで公開する。

## 背景・着想

- HuggingFaceで公開されたHN全データ（[open-index/hacker-news](https://huggingface.co/datasets/open-index/hacker-news)）が5分ごとに更新されている
- 実際にDuckDBでリモートクエリを試したところ、「AI」「LLM」「Machine Learning」等のキーワードの年次推移が明確に取れた
- 技術キーワードの盛り上がりと衰退がデータで見えるのは面白く、コンテンツとしても価値がある

## 機能案

### MVP（最小構成）
- **キーワードトレンドチャート**: 任意のキーワードを入力すると、HN上での投稿数・平均スコアの年次/月次推移をグラフ表示
- **キーワード比較**: 複数キーワードを同時にプロット（例: React vs Vue vs Svelte）
- **期間指定**: 表示する年の範囲をスライダーで選択

### 追加機能（v2）
- **トップ投稿一覧**: 指定キーワード・期間の高スコア投稿リスト（HNへのリンク付き）
- **ドメイン分析**: よくシェアされるドメインのランキング推移
- **コメント感情分析**: 特定トピックに対するコミュニティの反応をNLPで分析
- **リアルタイム更新**: today/ splitを使って直近のバズ投稿を表示

### 発展案（v3）
- **テックバブル指標**: 特定技術の「盛り上がり→衰退」パターンを検出し、現在バブル中の技術を警告
- **HN→実世界ラグ分析**: HNで話題になったタイミングと、実際のGitHub Star増加・npm DL増加の相関
- **日本語技術記事との比較**: Zenn/Qiitaのトレンドと比較して「海外で盛り上がっているが日本ではまだ」を発見

## 技術スタック

```
[HuggingFace Parquet] → DuckDB (hf://プロトコル) → Python加工 → Streamlit UI
```

- **データアクセス**: DuckDB + httpfs拡張（リモートParquetを直接クエリ）
- **データ加工**: Polars or pandas
- **可視化**: Plotly（インタラクティブチャート）
- **UI**: Streamlit（MVP）→ 本格化するならNext.js + Vercel
- **デプロイ**: Streamlit Cloud（無料）or HuggingFace Spaces（無料）
- **キャッシュ**: クエリ結果をローカルParquetにキャッシュして429回避

## データパイプライン設計メモ

HNデータセットのパイプライン設計が参考になる:
- `today/`: 5分刻みの増分取得（リアルタイム性）
- `data/`: 月末に全件再取得（正確性）
- Parquet + Zstandard level 22 で47M行 → 11.6GB

自前データプロダクトを作る場合も同じパターンが適用可能:
- Jenkins等で定期取得 → Parquet変換 → HuggingFace Datasets push

## ポートフォリオとしての価値

- **データサイエンススキルの証明**: データ取得→加工→可視化→デプロイの一気通貫
- **AI/ML受託の営業ツール**: 「こういう分析ができます」のデモ
- **技術発信**: Zenn記事「HN 20年分のデータで見る技術トレンドの栄枯盛衰」の素材
- **X投稿**: 面白い発見をビジュアル付きで投稿（バズりやすい）

## 実現可能性

- データ: 無料公開済み（ODC-Byライセンス、商用利用可）
- インフラ: Streamlit Cloud or HuggingFace Spaces で無料デプロイ可能
- 開発工数: MVP なら数時間〜1日で作れる規模
- 技術的ハードル: 低い（Python + DuckDB + Streamlit、全て経験あるスタック）

## 参考

- データセット: https://huggingface.co/datasets/open-index/hacker-news
- DuckDB: https://duckdb.org/
- 実際に試したクエリ結果（2026-03-19）:
  - AI関連投稿: 2015年2,272件 → 2025年29,031件（12倍以上の成長）
  - LLMキーワード: 2022年263件 → 2025年6,617件（25倍）
  - Machine Learning: 2017年ピーク2,053件 → 2026年40件（ほぼ消滅）
