"""週の定期収集で消えた取得済みの原本の行を、指定した時点の data/docs から戻す。

使い方: python crawler/restore_docs.py <git の参照> [<git の参照> ...]
参照ごとに順に、今の data/docs/<県>.csv に無い URL のうち、指定時点で取得に成功していた行(sha256 あり)だけを足す。
(2026-11-26 の定期収集が1団体40件の上限で一覧を作り直し、また recrawl が results の docs で上書きして、
 それ以前の取得分が落ちたため)
"""
import csv
import io
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def main():
    total = 0
    for ref in sys.argv[1:]:
        total += restore(ref)
    print(f"合計 {total} 件を戻した")


def restore(ref):
    total = 0
    for i in range(1, 48):
        pref = f"{i:02d}"
        path = ROOT / "data" / "docs" / f"{pref}.csv"
        old = subprocess.run(["git", "show", f"{ref}:data/docs/{pref}.csv"], cwd=ROOT,
                             capture_output=True, text=True, encoding="utf-8").stdout
        if not old or not path.exists():
            continue
        with open(path, encoding="utf-8") as f:
            rd = csv.DictReader(f)
            fields = rd.fieldnames
            now = list(rd)
        have = {r["url"] for r in now}
        add = [r for r in csv.DictReader(io.StringIO(old)) if r.get("sha256") and r["url"] not in have]
        if not add:
            continue
        with open(path, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
            w.writeheader()
            w.writerows(now + add)
        total += len(add)
        print(f"{ref} {pref}: {len(add)} 件を戻した")
    return total


if __name__ == "__main__":
    main()
