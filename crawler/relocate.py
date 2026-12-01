"""リンク切れ(404・410)になった原本の、新しい置き場所を探して URL を差し替える。

使い方: python crawler/relocate.py [都道府県コード ...]   (省略時は全国)
各行の「見つけたページ(found_on)」を今もう一度開き、同じリンク文字か同じファイル名のリンクを探す。
見つかれば url を新しい場所に変え、error を空にする(次の fetch-missing で取り直される)。
見つからなければそのまま残す。data/links の URL も差し替える(取りに行く先はそちらから決まるため)。
"""
import csv
import re
import sys
import time
import unicodedata
from collections import defaultdict
from pathlib import Path
from urllib.parse import unquote, urljoin, urlparse

import requests
from lxml import html as lhtml

ROOT = Path(__file__).resolve().parent.parent
UA = "zenkoku-jichitai-db/0.1 (public-interest open database of local government finance; +https://github.com/)"
DEAD = ("HTTPError: 404", "HTTPError: 410")


def norm(s):
    s = unicodedata.normalize("NFKC", s or "")
    s = re.sub(r"[（(][^）)]*(KB|MB|kb|mb|PDF|pdf|Excel|Word|バイト)[^）)]*[）)]", "", s)
    s = re.sub(r"【[^】]*】", "", s)
    return re.sub(r"\s+", "", s)


def fname(u):
    return unquote(urlparse(u).path.rsplit("/", 1)[-1]).lower()


def page_links(sess, page, cache):
    if page in cache:
        return cache[page]
    links = []
    try:
        r = sess.get(page, timeout=(10, 30))
        if r.status_code == 200 and "html" in r.headers.get("content-type", "html"):
            r.encoding = r.apparent_encoding if not r.encoding or r.encoding.lower() == "iso-8859-1" else r.encoding
            doc = lhtml.fromstring(r.content)
            base = doc.xpath("//base/@href")
            b = urljoin(page, base[0]) if base else page
            for a in doc.iterfind(".//a[@href]"):
                links.append((urljoin(b, a.get("href").strip()), " ".join(a.text_content().split())))
    except Exception:  # noqa: BLE001
        pass
    cache[page] = links
    time.sleep(1)
    return links


def relocate(pref):
    path = ROOT / "data" / "docs" / f"{pref}.csv"
    if not path.exists():
        return 0, 0
    with open(path, encoding="utf-8") as f:
        rd = csv.DictReader(f)
        fields = rd.fieldnames
        rows = list(rd)
    have = {r["url"] for r in rows}
    sess = requests.Session()
    sess.headers["User-Agent"] = UA
    cache = {}
    moved = tried = 0
    newurl = {}
    for r in rows:
        if not r.get("error", "").startswith(DEAD) or not r.get("found_on"):
            continue
        tried += 1
        want_t, want_f = norm(r["link_text"]), fname(r["url"])
        best = None
        for u, t in page_links(sess, r["found_on"], cache):
            if u == r["url"] or u in have:
                continue
            if want_t and norm(t) == want_t:
                best = u
                break
            if want_f and fname(u) == want_f and best is None:
                best = u
        if best:
            newurl[r["url"]] = best
            r["url"] = best
            r["error"] = ""
            have.add(best)
            moved += 1
    if not moved:
        return tried, 0
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    # 取りに行く先は data/links から決まるので、そちらの URL も差し替える
    lpath = ROOT / "data" / "links" / f"{pref}.csv"
    with open(lpath, encoding="utf-8") as f:
        rd = csv.DictReader(f)
        lf = rd.fieldnames
        links = list(rd)
    for r in links:
        if r["url"] in newurl:
            r["url"] = newurl[r["url"]]
    with open(lpath, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=lf)
        w.writeheader()
        w.writerows(links)
    return tried, moved


def main():
    prefs = sys.argv[1:] or [f"{i:02d}" for i in range(1, 48)]
    total_t = total_m = 0
    for p in prefs:
        t, m = relocate(p)
        if t:
            print(f"{p}: リンク切れ {t} 件のうち {m} 件の移転先を見つけた", flush=True)
        total_t += t
        total_m += m
    print(f"合計: リンク切れ {total_t} 件のうち {total_m} 件の移転先を見つけた")


if __name__ == "__main__":
    main()
