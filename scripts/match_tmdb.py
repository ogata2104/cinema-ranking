#!/usr/bin/env python3
"""data/rankings.json の各作品を TMDB の映画に照合し、data/matches.json に書き出す。

- 照合は TMDB の search/movie（language=ja-JP）で行う。
- 人が確定させた照合は data/overrides.json（{"年-順位": TMDB ID}）に書く。
  overrides にある作品は検索せず、その ID を採用する（confidence="manual"）。
- 既に matches.json に manual / confirmed として入っている作品も再検索しない。

使い方: TMDB_API_KEY=... python3 scripts/match_tmdb.py
"""
import difflib
import json
import os
import re
import sys
import time
import unicodedata
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RANKINGS = ROOT / "data" / "rankings.json"
MATCHES = ROOT / "data" / "matches.json"
OVERRIDES = ROOT / "data" / "overrides.json"
API = "https://api.themoviedb.org/3"

# リバイバル上映を示す接尾辞。付いている作品は公開年が古くてもよい。
REVIVAL_RE = re.compile(r"\s*(4K\s*レストア|4Kリマスター|4K)\s*$", re.I)


def api_get(path, **params):
    params["api_key"] = os.environ["TMDB_API_KEY"]
    url = f"{API}{path}?{urllib.parse.urlencode(params)}"
    for attempt in range(4):
        try:
            with urllib.request.urlopen(url, timeout=20) as res:
                return json.load(res)
        except urllib.error.HTTPError as e:
            if e.code == 429 and attempt < 3:
                time.sleep(2 ** attempt)
                continue
            raise


def norm(s):
    """比較用に表記ゆれを潰す（全角半角・記号・空白・大文字小文字）。"""
    s = unicodedata.normalize("NFKC", s or "").lower()
    return re.sub(r"[\s\W_]+", "", s)


def query_variants(title):
    """検索に使うクエリ候補を、元の表記に近い順に返す。"""
    t = unicodedata.normalize("NFKC", title).strip()
    t = REVIVAL_RE.sub("", t)
    t = t.replace("『", "").replace("』", "")
    out = [t]
    stripped = re.sub(r"^(劇場版|映画)\s*", "", t)
    out.append(stripped)
    # 副題（スラッシュ・コロン・空白以降）を落とした形
    for sep in ["/", "／", ":", "：", " "]:
        if sep in stripped:
            out.append(stripped.split(sep)[0])
    # 括弧の読み仮名を落とす
    out.append(re.sub(r"[（(].*?[）)]", "", stripped))
    seen, uniq = set(), []
    for q in out:
        q = q.strip()
        if q and q not in seen:
            seen.add(q)
            uniq.append(q)
    return uniq


def score(cand, title, year, revival):
    """候補の点数。タイトル類似度（0〜1）から公開年のずれを減点する。"""
    target = norm(REVIVAL_RE.sub("", unicodedata.normalize("NFKC", title)))
    target_core = norm(re.sub(r"^(劇場版|映画)\s*", "", REVIVAL_RE.sub("", unicodedata.normalize("NFKC", title))))
    names = [cand.get("title"), cand.get("original_title")]
    sim = max(
        difflib.SequenceMatcher(None, t, norm(n)).ratio()
        for n in names if n
        for t in (target, target_core)
    )
    rel = cand.get("release_date") or ""
    cyear = int(rel[:4]) if rel[:4].isdigit() else None
    penalty = 0.0
    if cyear is None:
        penalty = 0.15
    elif revival:
        penalty = 0.0 if cyear <= year else 0.3
    else:
        diff = year - cyear  # ランキング年 - 公開年。日本公開の遅れで 0〜2 年が普通
        if diff < 0:
            penalty = 0.5
        elif diff > 3:
            penalty = min(0.5, 0.1 * (diff - 3) + 0.2)
        elif diff > 2:
            penalty = 0.1
    return round(sim - penalty, 3), round(sim, 3), cyear


def match_film(title, year):
    revival = bool(REVIVAL_RE.search(unicodedata.normalize("NFKC", title)))
    cands = {}
    for q in query_variants(title):
        res = api_get("/search/movie", query=q, language="ja-JP", include_adult="false")
        for c in res.get("results", [])[:10]:
            cands.setdefault(c["id"], c)
        if any(score(c, title, year, revival)[1] >= 0.95 for c in cands.values()):
            break  # ほぼ完全一致が見つかったら以降のクエリは省く
    ranked = []
    for c in cands.values():
        s, sim, cyear = score(c, title, year, revival)
        ranked.append({
            "tmdb_id": c["id"],
            "title": c.get("title"),
            "original_title": c.get("original_title"),
            "year": cyear,
            "score": s,
            "similarity": sim,
            "popularity": round(c.get("popularity") or 0, 1),
        })
    ranked.sort(key=lambda r: (r["score"], r["popularity"]), reverse=True)
    top = ranked[:5]

    reasons = []
    if not top:
        reasons.append("候補なし")
    else:
        best = top[0]
        if best["similarity"] < 0.9:
            reasons.append(f"タイトル類似度が低い({best['similarity']})")
        if best["score"] < best["similarity"]:
            reasons.append(f"公開年のずれ({best['year']})")
        if len(top) > 1 and top[1]["score"] >= best["score"] - 0.05:
            reasons.append("同点に近い候補あり")
    if revival:
        reasons.append("4K等のリバイバル表記")
    confidence = "high" if not reasons else "low"
    return {
        "tmdb_id": top[0]["tmdb_id"] if top else None,
        "confidence": confidence,
        "reasons": reasons,
        "candidates": top,
    }


def main():
    if not os.environ.get("TMDB_API_KEY"):
        sys.exit("TMDB_API_KEY が設定されていません")
    rankings = json.loads(RANKINGS.read_text())
    overrides = json.loads(OVERRIDES.read_text()) if OVERRIDES.exists() else {}
    matches = json.loads(MATCHES.read_text()) if MATCHES.exists() else {}

    for y in rankings["years"]:
        for f in y["films"]:
            key = f"{y['year']}-{f['rank']}"
            entry = {"year": y["year"], "rank": f["rank"], "title": f["title"]}
            if key in overrides:
                entry.update(tmdb_id=overrides[key], confidence="manual", reasons=[], candidates=[])
            elif matches.get(key, {}).get("confidence") in ("manual", "confirmed"):
                continue
            else:
                entry.update(match_film(f["title"], y["year"]))
                time.sleep(0.05)
            matches[key] = entry
            best = entry["candidates"][0] if entry["candidates"] else {}
            mark = "  " if entry["confidence"] in ("high", "manual", "confirmed") else "??"
            print(f"{mark} {key:8} {f['title']}  ->  {best.get('title')} ({best.get('year')}) "
                  f"#{entry['tmdb_id']} {' / '.join(entry['reasons'])}")

    MATCHES.write_text(json.dumps(matches, ensure_ascii=False, indent=2) + "\n")
    low = [k for k, v in matches.items() if v["confidence"] == "low"]
    print(f"\n{len(matches)}本中 要確認 {len(low)}本 -> {MATCHES.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
