"""サイトから消えた文書(404・410)の、インターネットアーカイブ(Wayback Machine)にある保存版のリンクを探して Excel にまとめる。
文書そのものは取り込まず、リンクだけを控える。結果: data/vanished/vanished.xlsx と vanished.csv"""
import csv
import glob
import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import quote

import requests
from openpyxl import Workbook
from openpyxl.styles import Font
from openpyxl.utils import get_column_letter

ROOT = Path(__file__).resolve().parent.parent
UA = "zenkoku-jichitai-db/0.1 (public-interest open database of local government finance; +https://github.com/arai-sarai-data/zenkoku-jichitai-db)"
CDX = "https://web.archive.org/cdx/search/cdx"
INTERVAL = 1.5   # 全体で 1.5 秒に 1 回までしか問い合わせない(前回は速すぎて制限された)
DEADLINE = time.time() + 200 * 60   # 200 分で打ち切り(それまでの結果は必ず保存する)
lock = threading.Lock()
last = [0.0]


def wait_turn():
    with lock:
        d = INTERVAL - (time.time() - last[0])
        if d > 0:
            time.sleep(d)
        last[0] = time.time()


def lookup(sess, url):
    """最新の正常な保存版を 1 件返す。(timestamp, mimetype) / 無ければ None / 問い合わせ失敗は 'error'"""
    params = {"url": url, "output": "json", "fl": "timestamp,mimetype", "filter": "statuscode:200", "limit": "-1"}
    for i in range(4):
        if time.time() > DEADLINE:
            return "error"
        wait_turn()
        try:
            r = sess.get(CDX, params=params, timeout=25)
        except requests.RequestException:
            time.sleep(5 * (i + 1))
            continue
        if r.status_code == 200:
            try:
                rows = json.loads(r.text) if r.text.strip() else []
            except ValueError:
                return "error"
            return (rows[-1][0], rows[-1][1]) if len(rows) > 1 else None
        if r.status_code in (429, 500, 502, 503, 504):
            time.sleep(30 * (i + 1))
            continue
        return "error"
    return "error"


def main():
    names = {}
    with open(ROOT / "data" / "master.csv", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            names[r.get("code", "")] = r.get("name", "")
    items = []
    for p in sorted(glob.glob(str(ROOT / "data" / "docs" / "*.csv"))):
        with open(p, encoding="utf-8") as f:
            for r in csv.DictReader(f):
                if r["error"].startswith(("HTTPError: 404", "HTTPError: 410")):
                    items.append(r)
    print(f"消えた文書 {len(items)} 件")
    sess = requests.Session()
    sess.headers["User-Agent"] = UA
    urls = sorted({r["url"] for r in items})
    found = {}
    prev = ROOT / "data" / "vanished" / "vanished.csv"
    if prev.exists():   # 前回までに結果が出た分(あり・なし)は取り直さない
        with open(prev, encoding="utf-8-sig") as f:
            for r in csv.DictReader(f):
                u = r["元のURL(消えている)"]
                if r["保存版"] == "あり":
                    found[u] = (r["保存版のリンク"].split("/web/")[1].split("/")[0], r["ファイル形式"])
                elif r["保存版"] == "なし":
                    found[u] = None
    todo = [u for u in urls if u not in found]
    print(f"前回までに結果が出た {len(found)} 件 / 今回調べる {len(todo)} 件", flush=True)

    def job(u):
        found[u] = lookup(sess, u)
        if len(found) % 100 == 0:
            print(f"進行 {len(found)}/{len(urls)} 件", flush=True)

    with ThreadPoolExecutor(2) as ex:
        list(ex.map(job, todo))
    out = []
    for r in items:
        res = found.get(r["url"])
        row = {"団体コード": r["code"], "団体名": names.get(r["code"], ""), "種類": r["kind"],
               "リンクの文字": r["link_text"], "元のURL(消えている)": r["url"], "見つけたページ": r["found_on"]}
        if isinstance(res, tuple):
            ts, mime = res
            row.update({"保存版": "あり", "保存日": f"{ts[:4]}-{ts[4:6]}-{ts[6:8]}", "ファイル形式": mime,
                        "保存版のリンク": f"https://web.archive.org/web/{ts}/{r['url']}"})
        else:
            row.update({"保存版": "要確認(問い合わせ失敗)" if res == "error" else "なし", "保存日": "", "ファイル形式": "", "保存版のリンク": ""})
        out.append(row)
    out.sort(key=lambda x: (x["保存版"] != "あり", x["団体コード"], x["元のURL(消えている)"]))
    cols = ["保存版", "団体コード", "団体名", "種類", "リンクの文字", "元のURL(消えている)", "保存版のリンク", "保存日", "ファイル形式", "見つけたページ"]
    d = ROOT / "data" / "vanished"
    d.mkdir(parents=True, exist_ok=True)
    with open(d / "vanished.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        w.writerows(out)
    wb = Workbook()
    ws = wb.active
    ws.title = "消えた文書"
    ws.append(cols)
    for c in ws[1]:
        c.font = Font(bold=True)
    for r in out:
        ws.append([r[c] for c in cols])
    for i, c in enumerate(cols, 1):
        ws.column_dimensions[get_column_letter(i)].width = {"リンクの文字": 36, "元のURL(消えている)": 60, "保存版のリンク": 60, "見つけたページ": 50}.get(c, 14)
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions
    wb.save(d / "vanished.xlsx")
    n = sum(1 for r in out if r["保存版"] == "あり")
    print(f"保存版あり {n} / 全 {len(out)} 件")


if __name__ == "__main__":
    main()
