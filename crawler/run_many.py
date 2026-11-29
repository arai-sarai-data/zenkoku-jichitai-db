"""日本国内のPC(ランナー1台)で、複数の都道府県の原本取得を同時に走らせる。

環境変数:
  PREFS     対象の都道府県(JSONの配列、例: ["01","02"])。空なら全国
  PARALLEL  同時に走らせる県の数(既定 8)。各県の中でも fetch_docs.py が16団体ずつ並行に取る
  DEADLINE_MIN  この分数を過ぎたら新しい県は始めない(既定 500。ジョブの上限 600分の前に結果を保存するため)
1県ずつ順番に回すと、47県で20時間以上かかっていたため。
"""
import json
import os
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

ALL = [f"{i:02d}" for i in range(1, 48)]


def main():
    prefs = json.loads(os.environ.get("PREFS") or "[]") or ALL
    par = int(os.environ.get("PARALLEL", "8"))
    deadline = time.time() + float(os.environ.get("DEADLINE_MIN", "500")) * 60

    def run(p):
        if time.time() > deadline:
            return p, None, ["時間切れのため今回は開始せず(次回取り直し)"]
        t0 = time.time()
        r = subprocess.run([sys.executable, "crawler/fetch_docs.py", p], capture_output=True,
                           text=True, encoding="utf-8", errors="replace")
        tail = (r.stdout + r.stderr).strip().splitlines()[-2:]
        return p, r.returncode, tail + [f"{(time.time() - t0) / 60:.0f}分"]

    with ThreadPoolExecutor(par) as ex:
        for f in as_completed([ex.submit(run, p) for p in prefs]):
            p, rc, tail = f.result()
            print(f"[{p}] rc={rc} " + " / ".join(tail), flush=True)
            if rc is not None:
                push(p)


_lock = threading.Lock()


def push(pref):
    """1県終わるごとに結果を一時ブランチへ送る(PCの通信が途中で切れても、終わった県は残る)"""
    branch = os.environ.get("RESULT_BRANCH")
    if not branch:
        return
    with _lock:
        for cmd in (["git", "add", f"data/docs/{pref}.csv"],
                    ["git", "commit", "-q", "-m", f"jp results {pref}"],
                    ["git", "push", "-q", "-f", "origin", f"HEAD:refs/heads/{branch}"]):
            r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
            if r.returncode != 0 and cmd[1] != "commit":
                print(f"[{pref}] 送信失敗: {' '.join(cmd[:2])} {r.stderr.strip()[:200]}", flush=True)
                return
    # 一部の県が失敗しても、他の県の結果は保存したいので止めない


if __name__ == "__main__":
    main()
