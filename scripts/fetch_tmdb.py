#!/usr/bin/env python3
"""data/matches.json の TMDB ID をもとに、ポスターと日本の配信状況を取得して data/films.json に書き出す。

GitHub Actions で毎週実行する想定。検索はしない（照合は match_tmdb.py で済ませる）。
配信情報は TMDB の watch/providers（JustWatch 提供）の region=JP を使う。

使い方: TMDB_API_KEY=... python3 scripts/fetch_tmdb.py
"""
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from match_tmdb import api_get  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
MATCHES = ROOT / "data" / "matches.json"
FILMS = ROOT / "data" / "films.json"

# 表示する配信形態（TMDB のキー -> 表示名）。見放題・無料を優先して並べる。
KINDS = {"flatrate": "見放題", "free": "無料", "ads": "広告付き無料", "rent": "レンタル", "buy": "購入"}


def fetch(tmdb_id):
    d = api_get(f"/movie/{tmdb_id}", language="ja-JP", append_to_response="watch/providers")
    jp = d.get("watch/providers", {}).get("results", {}).get("JP", {})
    providers = {}
    for kind in KINDS:
        items = sorted(jp.get(kind, []), key=lambda p: p.get("display_priority", 999))
        if items:
            providers[kind] = [
                {"id": p["provider_id"], "name": p["provider_name"], "logo_path": p.get("logo_path")}
                for p in items
            ]
    return {
        "tmdb_id": tmdb_id,
        "tmdb_title": d.get("title"),
        "original_title": d.get("original_title"),
        "release_date": d.get("release_date"),
        "poster_path": d.get("poster_path"),
        "tmdb_url": f"https://www.themoviedb.org/movie/{tmdb_id}",
        # TMDB の「どこで観られるか」ページ（JustWatch のリンク元）
        "watch_url": jp.get("link"),
        "providers": providers,
    }


def main():
    if not os.environ.get("TMDB_API_KEY"):
        sys.exit("TMDB_API_KEY が設定されていません")
    matches = json.loads(MATCHES.read_text())
    cache, films = {}, {}
    for key, m in matches.items():
        tid = m.get("tmdb_id")
        if not tid:
            print(f"!! {key} {m['title']}: TMDB ID なし")
            continue
        if tid not in cache:
            cache[tid] = fetch(tid)
            time.sleep(0.05)
        films[key] = cache[tid]
        flat = [p["name"] for p in cache[tid]["providers"].get("flatrate", [])]
        print(f"{key:8} {m['title']}  poster={'あり' if cache[tid]['poster_path'] else 'なし'}  見放題: {', '.join(flat) or '-'}")

    out = {"updated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "kinds": KINDS, "films": films}
    FILMS.write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n")
    print(f"\n{len(films)}本 -> {FILMS.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
