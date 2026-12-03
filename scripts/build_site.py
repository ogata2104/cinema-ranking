#!/usr/bin/env python3
"""data/rankings.json と data/films.json から静的サイトを site/ に生成する。

- site/index.html        … 一覧の 1 ページ目（新しい年から 10 年分。年ごとにポスターを並べる）
- site/page/<n>/index.html … 一覧の 2 ページ目以降（さらに古い 10 年分ずつ）
- site/<年>/index.html  … 年別ランキング（ポスター・配信アイコン・リンク）
- site/style.css

JavaScript は使わない。API は叩かないので TMDB_API_KEY は不要。
使い方: python3 scripts/build_site.py
"""
import hashlib
import html
import json
import shutil
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "site"
IMG = "https://image.tmdb.org/t/p"
JST = timezone(timedelta(hours=9))
# CSS を変えたらURLも変わるようにして、ブラウザに残った古いCSSが使われるのを防ぐ
CSS_VERSION = hashlib.sha256((ROOT / "assets" / "style.css").read_bytes()).hexdigest()[:8]

# 同じサービスの別プラン（広告付き・U-NEXT内の追加チャンネル）を 1 つにまとめる。
# 値は (表示順, 表示名, ロゴを借りる provider_id)
CANONICAL = {
    8: (1, "Netflix", 8), 1796: (1, "Netflix", 8),
    9: (2, "Prime Video", 9), 2100: (2, "Prime Video", 9),
    337: (3, "Disney+", 337),
    84: (4, "U-NEXT", 84), 2284: (4, "U-NEXT", 84),
    15: (5, "Hulu", 15),
    2683: (6, "FOD", 2683),
    350: (7, "Apple TV", 350),
}
# 「〜 Amazon Channel」は Prime Video の有料追加チャンネル。本体と区別して表示する。
AMAZON_CHANNEL = (8, "Prime Video チャンネル（追加料金）", 9)

esc = html.escape


def group_providers(film):
    """見放題・無料のサービスを、まとめ済みの表示用リストにして返す。"""
    logos = {}
    groups = {}
    for kind in ("flatrate", "free", "ads"):
        for p in film["providers"].get(kind, []):
            logos[p["id"]] = p["logo_path"]
            if p["id"] in CANONICAL:
                order, name, logo_id = CANONICAL[p["id"]]
            elif p["name"].endswith("Amazon Channel"):
                order, name, logo_id = AMAZON_CHANNEL
            else:
                order, name, logo_id = (50, p["name"], p["id"])
            g = groups.setdefault(name, {"order": order, "name": name, "logo_id": logo_id, "fallback": p["logo_path"], "kinds": set()})
            g["kinds"].add(kind)
    if "Prime Video" in groups:
        groups.pop(AMAZON_CHANNEL[1], None)  # 本体で観られるならチャンネルは出さない
    out = []
    for g in sorted(groups.values(), key=lambda g: g["order"]):
        g["logo"] = logos.get(g["logo_id"]) or g["fallback"]
        out.append(g)
    return out


def page(title, body, depth=0, description=""):
    up = "../" * depth
    return f"""<!DOCTYPE html>
<html lang="ja">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)}</title>
<meta name="description" content="{esc(description)}">
<link rel="stylesheet" href="{up}style.css?v={CSS_VERSION}">
</head>
<body>
{body}
</body>
</html>
"""


def header(meta, years, depth, current=None):
    up = "../" * depth
    links = "".join(
        f'<a href="{up}{y}/"{" aria-current=\"page\"" if y == current else ""}>{y}</a>' for y in years
    )
    return f"""<header class="site-header">
  <a class="site-title" href="{up}"><img class="site-icon" src="{up}icon.png" alt="" width="32" height="32">{esc(meta['title'])}</a>
  <nav class="year-nav" aria-label="年別">{links}</nav>
  <a class="home-link" href="https://ogata2104.github.io/">2104’s Ordinary World</a>
</header>"""


def footer(updated_at, depth):
    up = "../" * depth
    if (ROOT / "assets" / "tmdb.svg").exists():
        logo = f'<a href="https://www.themoviedb.org/"><img class="tmdb-logo" src="{up}tmdb.svg" alt="TMDB"></a>'
    else:
        logo = '<a class="tmdb-text" href="https://www.themoviedb.org/">TMDB</a>'
    return f"""<footer class="site-footer">
  <p class="credit">
    {logo}
    <span>このサイトは TMDB API を使用していますが、TMDB による承認・認定を受けたものではありません。<br>
    ポスター画像は <a href="https://www.themoviedb.org/">The Movie Database (TMDB)</a> から、
    配信情報は <a href="https://www.justwatch.com/jp">JustWatch</a> のデータ（TMDB 経由）から取得しています。</span>
  </p>
  <p class="updated">配信情報の更新日: {esc(updated_at)}（配信状況は変わることがあります）</p>
</footer>"""


def provider_icons(film):
    groups = group_providers(film)
    url = film.get("watch_url") or film["tmdb_url"]
    has_paid = any(k in film["providers"] for k in ("rent", "buy"))
    if not groups:
        if has_paid:
            return f'<p class="vod none"><a href="{esc(url)}">レンタル・購入のみ</a></p>'
        return '<p class="vod none">配信情報なし</p>'
    icons = "".join(
        f'<li><a href="{esc(url)}" title="{esc(g["name"])}">'
        f'<img src="{IMG}/w92{esc(g["logo"])}" alt="{esc(g["name"])}" width="32" height="32" loading="lazy"></a></li>'
        for g in groups
    )
    extra = f'<a class="more" href="{esc(url)}">レンタル・購入も</a>' if has_paid else ""
    return f'<div class="vod"><span class="vod-label">見放題</span><ul>{icons}</ul>{extra}</div>'


def poster(film, title, size="w342", w=342, h=513):
    if film and film.get("poster_path"):
        return f'<img src="{IMG}/{size}{esc(film["poster_path"])}" alt="{esc(title)} のポスター" width="{w}" height="{h}" loading="lazy">'
    return f'<div class="noposter">{esc(title)}</div>'


def year_page(meta, y, films, years, updated_at):
    items = []
    for f in y["films"]:
        film = films.get(f"{y['year']}-{f['rank']}")
        sub = ""
        if film:
            ry = (film.get("release_date") or "")[:4]
            orig = film.get("original_title")
            bits = [b for b in (orig if orig and orig != f["title"] else None, ry) if b]
            sub = f'<p class="sub">{esc(" / ".join(bits))}</p>' if bits else ""
        link = film["tmdb_url"] if film else None
        img = poster(film, f["title"])
        img = f'<a class="poster" href="{esc(link)}">{img}</a>' if link else f'<span class="poster">{img}</span>'
        items.append(f"""<li class="film rank-{f['rank']}" id="rank-{f['rank']}">
  {img}
  <div class="info">
    <span class="rank">{f['rank']}</span>
    <h2 class="title">{esc(f['title'])}</h2>
    {sub}
    {provider_icons(film) if film else ''}
  </div>
</li>""")
    notes = "".join(f'<p class="note">{esc(n)}</p>' for n in y.get("notes", []))
    tumblr = y.get("tumblr", {}).get("url")
    orig = f'<p class="source"><a href="{esc(tumblr)}">元の投稿（Tumblr）</a></p>' if tumblr else ""
    body = f"""{header(meta, years, 1, y['year'])}
<main class="year">
  <h1>{y['year']}年のベスト10</h1>
  {notes}
  <ol class="films">
{chr(10).join(items)}
  </ol>
  {orig}
</main>
{footer(updated_at, 1)}"""
    return page(f"{y['year']}年 | {meta['title']}", body, 1, f"{y['year']}年に観た映画の個人的ランキング")


PER_PAGE = 10  # 一覧 1 ページに載せる年数


def page_href(n, up):
    """一覧の n ページ目（1 始まり）への相対 URL。1 ページ目はトップページ。"""
    return (up or "./") if n == 1 else f"{up}page/{n}/"


def pager(chunks, current, depth):
    """「2025〜2016 / 2015〜2012」のようなページ切り替えリンク。"""
    up = "../" * depth
    links = []
    for n, rows in enumerate(chunks, 1):
        label = f"{rows[0]['year']}〜{rows[-1]['year']}" if len(rows) > 1 else f"{rows[0]['year']}"
        cur = ' aria-current="page"' if n == current else ""
        links.append(f'<li><a href="{page_href(n, up)}"{cur}>{label}</a></li>')
    return f'<nav class="pager" aria-label="ページ"><ol>{"".join(links)}</ol></nav>'


def index_page(meta, chunks, n, films, years, updated_at):
    depth = 0 if n == 1 else 2
    up = "../" * depth
    rows = chunks[n - 1]
    sections = []
    for y in rows:
        cells = []
        for f in y["films"]:
            film = films.get(f"{y['year']}-{f['rank']}")
            cells.append(
                f'<li><a href="{up}{y["year"]}/#rank-{f["rank"]}" title="{f["rank"]}位 {esc(f["title"])}">'
                f'<span class="rank">{f["rank"]}</span>{poster(film, f["title"], "w185", 185, 278)}</a></li>'
            )
        top = esc(y["films"][0]["title"])
        sections.append(f"""<section class="year-row">
  <h2><a href="{up}{y['year']}/">{y['year']}</a> <span class="top">1位 {top}</span></h2>
  <ol class="strip">{''.join(cells)}</ol>
</section>""")
    nav = pager(chunks, n, depth) if len(chunks) > 1 else ""
    body = f"""{header(meta, years, depth)}
<main class="index">
  <p class="lead">{esc(meta['description'])}</p>
  {nav}
{chr(10).join(sections)}
  {nav}
</main>
{footer(updated_at, depth)}"""
    if n == 1:
        return page(meta["title"], body, 0, meta["description"])
    span = f"{rows[0]['year']}〜{rows[-1]['year']}"
    return page(f"{span} | {meta['title']}", body, depth, f"{span}年に観た映画の個人的ランキング")


def main():
    meta = json.loads((ROOT / "data" / "rankings.json").read_text())
    fdata = json.loads((ROOT / "data" / "films.json").read_text())
    films = fdata["films"]
    updated = datetime.fromisoformat(fdata["updated_at"]).astimezone(JST).strftime("%Y年%-m月%-d日")
    data_years = sorted(meta["years"], key=lambda y: y["year"], reverse=True)
    years = [y["year"] for y in data_years]

    if SITE.exists():
        shutil.rmtree(SITE)
    SITE.mkdir()
    for name in ("style.css", "tmdb.svg", "icon.png"):
        if (ROOT / "assets" / name).exists():
            shutil.copy(ROOT / "assets" / name, SITE / name)
    # 一覧は新しい年から 10 年分ずつ改ページする。1 ページ目がトップページ。
    chunks = [data_years[i:i + PER_PAGE] for i in range(0, len(data_years), PER_PAGE)]
    for n in range(1, len(chunks) + 1):
        d = SITE if n == 1 else SITE / "page" / str(n)
        d.mkdir(parents=True, exist_ok=True)
        (d / "index.html").write_text(index_page(meta, chunks, n, films, years, updated))
    for y in data_years:
        d = SITE / str(y["year"])
        d.mkdir()
        (d / "index.html").write_text(year_page(meta, y, films, years, updated))
    print(f"{len(data_years) + len(chunks)} ページ -> {SITE.relative_to(ROOT)}/")


if __name__ == "__main__":
    main()
