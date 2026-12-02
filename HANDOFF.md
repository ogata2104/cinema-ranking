# 映画ランキングサイト移行：引き継ぎメモ

Tumblr（https://www.tumblr.com/ogata2104-cinema-ranking）の年間映画ランキングを自作の静的サイトに移行する作業の途中経過。

## 方針（決定済み）
- 静的サイトを作り、GitHub Pagesで公開する
- 各作品にポスター画像と、日本で今観られるVOD（Netflix、Disney+ など）を表示する
  - 取得元は TMDB API（ポスター、Watch Providers の region=JP）
  - 配信サービスへの直接リンクは取れないので、TMDB/JustWatch の作品ページへリンクする
  - 配信状況は GitHub Actions で毎週自動更新する
  - フッターに TMDB と JustWatch のクレジットを表記する
- APIキーは環境変数 `TMDB_API_KEY` で渡す（コミットしない。Actions では Secrets を使う）

## 進捗
1. ✅ Tumblrからデータを取り出した（14年分 2012〜2025、140本）
   - `data/rankings.json`：ランキングデータ（作品名は原文のまま）
   - `data/tumblr-backup.json`：Tumblr投稿の元データ
2. ✅ TMDBで作品を照合し、ポスターと配信状況を取得した
   - `scripts/match_tmdb.py`：TMDBで照合し `data/matches.json` に保存（confidence: high / low / manual）
   - `data/overrides.json`：人が確定させた照合（`"年-順位": TMDB ID`）。ここにある作品は検索しない
   - `scripts/fetch_tmdb.py`：ポスターと日本の配信状況を取得し `data/films.json` に保存（毎週の更新はこれだけ実行する）
   - 132本は自動照合で高一致。7本は自動では低一致だったため、Claudeが内容を見て `overrides.json` で確定した。要注意作品と「4K」付きの作品も、照合先が妥当なことを確認済み
   - 2015年10位「ピッチ・パーフェクト」は無印（#114150）とユーザーが確認済み（「2」ではない）
   - 配信サービス名には「Amazon Prime Video with Ads」「Netflix Standard with Ads」「〜 Amazon Channel」などの派生名が含まれる。表示するときにまとめる
3. ✅ 年別のランキングページと全年一覧を作った
   - `scripts/build_site.py`：`data/rankings.json` と `data/films.json` から `site/` を生成する（APIキー不要、JSなし）
   - `assets/style.css`：スタイル。`assets/tmdb.svg` を置くとフッターにTMDBの公式ロゴが出る（無ければ文字のクレジットになる。公式ロゴは自動取得できなかったため未配置）
   - 配信アイコンは見放題・無料のみ表示。広告付きプランやU-NEXT内の追加チャンネルは本体にまとめ、「〜 Amazon Channel」は本体が無いときだけ「Prime Video チャンネル（追加料金）」として出す
   - ローカル確認：`python3 scripts/build_site.py && cd site && python3 -m http.server`
4. 🔶 GitHub Pagesで公開し、Actions で毎週データを更新する
   - リポジトリ：https://github.com/ogata2104/cinema-ranking （Public。2026-12-02作成）
   - 公開URL：https://ogata2104.github.io/cinema-ranking/ （Pages の Source は GitHub Actions。初回デプロイ成功済み）
   - `data/tumblr-backup.json` は `.gitignore` でリポジトリから除外（ローカルにだけ残す）
   - `.github/workflows/update.yml`：毎週月曜 06:23 JST と手動実行で `fetch_tmdb.py` を実行し `data/films.json` をコミット。main への push ではビルドとデプロイだけ行う
   - 残り：`TMDB_API_KEY` を Secrets に登録（ユーザーが自分のターミナルで `gh secret set TMDB_API_KEY --repo ogata2104/cinema-ranking`）→ `gh workflow run update.yml --repo ogata2104/cinema-ranking` で毎週更新の動作を確認
   - 任意：`assets/tmdb.svg`（TMDB公式ロゴ）を置く、自己紹介サイトからリンクを張る
