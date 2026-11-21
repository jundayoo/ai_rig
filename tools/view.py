#!/usr/bin/env python3
"""じゅんが見る画面(8793 = 見る専用の作業ツリー)を、検収した版に合わせて更新する。

  uv run -q --with websockets python tools/view.py <版>        # 見る専用の作業ツリーをその版に合わせて、8793 のタブを更新する(版 = HEAD・番号。本体の作業ツリーで読む)
  uv run -q --with websockets python tools/view.py             # 版は変えずに、8793 のタブを更新するだけ
  uv run -q --with websockets python tools/view.py --tabs      # 開いているタブの一覧(増えていないかを見る)

- 新しいタブは増やさない(じゅん「毎回たぶ増やさないでいいよ 更新だけで十分」)。8793 のタブが 1 枚も無い時だけ 1 枚開く
- 8793 のタブが 2 枚以上あったら、いちばん新しい 1 枚を残して閉じる(1 枚ごとに描き続けるので、溜めると重くなる)
- Chrome(デバッグ口 9477)が立っていない時は、立て方を言って終わる(終了コード 2)
"""
import asyncio, json, subprocess, sys, urllib.request
from pathlib import Path

import websockets

PORT, VIEW_PORT = 9477, 8793
VIEW_TREE = Path.home() / "dev/_worktrees/ai_rig_wt_view"


def tabs():
    try:
        return [t for t in json.load(urllib.request.urlopen(f"http://127.0.0.1:{PORT}/json", timeout=3)) if t["type"] == "page"]
    except Exception:
        print(f"Chrome(デバッグ口 {PORT})につながらない。スキル ai-rig の showing.md「道具がつなぐ Chrome」の通りに立てる")
        sys.exit(2)


async def reload(tab):
    async with websockets.connect(tab["webSocketDebuggerUrl"], max_size=None) as ws:
        n = 0

        async def call(method, params=None):
            nonlocal n
            n += 1
            await ws.send(json.dumps({"id": n, "method": method, "params": params or {}}))
            while True:
                r = json.loads(await asyncio.wait_for(ws.recv(), 30))
                if r.get("id") == n:
                    return r
        await call("Page.reload", {"ignoreCache": True})
        for _ in range(60):
            await asyncio.sleep(0.5)
            r = await call("Runtime.evaluate", {"expression": "!!window.__rigReady && location.search", "returnByValue": True})
            v = r["result"]["result"].get("value")
            if v:
                return v
    return None


def main():
    a = sys.argv[1:]
    if a == ["--tabs"]:
        for t in tabs():
            print(t["url"])
        return
    if a:
        # 版の名前(HEAD・枝の名前・短い番号)は、本体の作業ツリーで番号に直してから渡す。見る専用の作業ツリーで読むと、HEAD はそこの HEAD = 前の版のままになる
        full = subprocess.run(["git", "-C", str(Path(__file__).resolve().parents[1]), "rev-parse", "--verify", a[0] + "^{commit}"], capture_output=True, text=True)
        if full.returncode: sys.exit(f"版が見つからない: {a[0]}")
        subprocess.run(["git", "-C", str(VIEW_TREE), "checkout", "-q", "--detach", full.stdout.strip()], check=True)
    rev = subprocess.run(["git", "-C", str(VIEW_TREE), "log", "--oneline", "-1"], capture_output=True, text=True).stdout.strip()
    view = [t for t in tabs() if f":{VIEW_PORT}/" in t["url"]]
    for t in view[1:]:          # 一覧は新しい順。2 枚目からは閉じる
        urllib.request.urlopen(f"http://127.0.0.1:{PORT}/json/close/{t['id']}").read()
    if not view:
        req = urllib.request.Request(f"http://127.0.0.1:{PORT}/json/new?http://127.0.0.1:{VIEW_PORT}/index.html?model=ai4", method="PUT")
        view = [json.load(urllib.request.urlopen(req))]
        print("8793 のタブが無かったので 1 枚開いた")
    got = asyncio.run(reload(view[0]))
    print(f"見る用の版: {rev}")
    print(f"更新した: {view[0]['url'].split('/')[-1] if not got else 'index.html' + got}" + ("" if got else "(読み込みの合図が来なかった。画面を確かめる)"))
    if len(view) > 1:
        print(f"古い 8793 のタブを {len(view) - 1} 枚閉じた")


if __name__ == "__main__":
    main()
