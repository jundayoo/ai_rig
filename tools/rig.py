#!/usr/bin/env python3
"""スタジオ(studio.html)を AI が操作するコマンド。Claude でも Codex でも同じ。

  python3 tools/rig.py state                 # 画面の状態(JSON)
  python3 tools/rig.py set angleX 1          # パラメータ(値に none で既定に戻す)
  python3 tools/rig.py key 1 0               # キー ax, ay(angleX, angleY をまとめて)
  python3 tools/rig.py reset                 # パラメータを全部 0 に
  python3 tools/rig.py select face           # デフォーマを選んで光らせる(none でやめる)
  python3 tools/rig.py overlay grid on       # 重ねる物: grid pivot chain landmarks ref refOverlay
  python3 tools/rig.py say "あごの線を直す"     # AI の一言
  python3 tools/rig.py reload                # モデルのファイルを読み直す(画面を読み直す)
  python3 tools/rig.py solve                 # kf_tool.py build → reload → 結果の要約を say・点検の欄へ
  python3 tools/rig.py check                 # kf_tool.py check → 点検の欄へ
  python3 tools/rig.py shot out.png          # 画面のモデルの所を撮る(CDP 9477 の Chrome の studio のタブ)

サーバーは tools/serve.py(既定 http://127.0.0.1:8791)。別のポートは --port 8792 か 環境変数 RIG_PORT。
solve / check / shot は uv で websockets などを入れて動く(uv が要る)。
"""
import json, os, re, subprocess, sys, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
UV = ["uv", "run", "-q", "--with", "websockets", "--with", "pillow", "--with", "numpy", "--with", "scipy", "python"]


def base():
    a = sys.argv
    port = a[a.index("--port") + 1] if "--port" in a else os.environ.get("RIG_PORT", "8791")
    return f"http://127.0.0.1:{port}"


def post(*ops):
    req = urllib.request.Request(base() + "/api/studio/op", data=json.dumps(list(ops), ensure_ascii=False).encode(), method="POST",
                                 headers={"Content-Type": "application/json"})
    try:
        r = json.load(urllib.request.urlopen(req, timeout=5))
    except urllib.error.HTTPError as e:
        r = json.load(e)
    if not r.get("ok"):
        sys.exit("だめでした: " + r.get("error", "?"))
    return r


def get_state():
    return json.load(urllib.request.urlopen(base() + "/api/studio/state", timeout=5))


def num(v):
    return None if v.lower() in ("none", "null", "-") else float(v)


def summarize(text):
    """kf_tool.py の出力から、点検の欄に出す数字を拾う"""
    keys = [{"key": m[1], "n": int(m[2]), "mean": float(m[3]), "max": float(m[4])}
            for m in re.finditer(r"^(.+?): 目印 (\d+) 個 目標とのずれ 平均 ([\d.]+)px 最大 ([\d.]+)px", text, re.M)]
    layers, flips, squash = [], 0, 0
    sec = text.split("折り返しの点検", 1)
    if len(sec) == 2:
        for line in sec[1].splitlines():
            if not line.startswith("| ") or line.startswith("| レイヤー"):
                continue
            f = sum(int(x) for x in re.findall(r"裏返り (\d+)", line))
            sq = sum(int(x) for x in re.findall(r"つぶれ (\d+)", line))
            layers.append({"layer": line.split("|")[1].strip(), "flips": f, "squash": sq})
            flips += f; squash += sq
    return {"keys": keys, "folds": {"flips": flips, "squash": squash, "layers": layers} if layers else None}


def run_kf(cmd):
    r = subprocess.run(UV + ["tools/kf_tool.py", cmd], cwd=ROOT, capture_output=True, text=True)
    out = r.stdout + ("\n" + r.stderr if r.returncode else "")
    print(out)
    res = summarize(r.stdout)
    res["cmd"] = "kf_tool.py " + cmd
    if r.returncode:
        res["error"] = (r.stderr.strip().splitlines() or ["失敗"])[-1][:300]
    return res, r.returncode


def short(res):
    if not res["keys"]:
        return "数字が取れませんでした" + (f"({res['error']})" if res.get("error") else "")
    worst = max(res["keys"], key=lambda k: k["mean"])
    s = "目印のずれ 平均 " + " / ".join(f"{k['key']} {k['mean']:.1f}" for k in res["keys"]) + f" px(一番大きいのは {worst['key']} の最大 {worst['max']:.1f}px)"
    if res.get("folds"):
        s += f"・裏返り {res['folds']['flips']}"
    return s


def shot(out):
    try:
        import websockets  # noqa: F401
    except ImportError:
        os.execvp("uv", ["uv", "run", "-q", "--with", "websockets", "python", __file__, *sys.argv[1:]])
    import asyncio, base64
    import websockets

    async def main():
        tabs = json.load(urllib.request.urlopen("http://127.0.0.1:9477/json"))
        port = base().rsplit(":", 1)[1]
        cand = [t for t in tabs if t["type"] == "page" and "studio.html" in t["url"]]
        t = ([x for x in cand if f":{port}/" in x["url"]] or cand or [None])[0]
        if not t:
            sys.exit(f"studio のタブがありません。Chrome(9477)で {base()}/studio.html?model=ai4 を開いてください")
        async with websockets.connect(t["webSocketDebuggerUrl"], max_size=None) as ws:
            i = 0

            async def call(m, p={}):
                nonlocal i
                i += 1
                await ws.send(json.dumps({"id": i, "method": m, "params": p}))
                while True:
                    r = json.loads(await ws.recv())
                    if r.get("id") == i:
                        return r
            js = "(()=>{const r=document.getElementById('modelBox').getBoundingClientRect();return [r.x,r.y,r.width,r.height]})()"
            x, y, w, h = (await call("Runtime.evaluate", {"expression": js, "returnByValue": True}))["result"]["result"]["value"]
            r = await call("Page.captureScreenshot", {"format": "png", "clip": {"x": x, "y": y, "width": w, "height": h, "scale": 1}})
            Path(out).write_bytes(base64.b64decode(r["result"]["data"]))
            print("書いた:", out)
    asyncio.run(main())


def main():
    a = [x for i, x in enumerate(sys.argv[1:]) if x != "--port" and sys.argv[i] != "--port"]
    if not a:
        sys.exit(__doc__)
    c = a[0]
    if c == "state":
        print(json.dumps(get_state(), ensure_ascii=False, indent=1))
    elif c == "set":
        post({"op": "set", "param": a[1], "value": num(a[2])})
    elif c == "key":
        post({"op": "key", "ax": float(a[1]), "ay": float(a[2])})
    elif c == "reset":
        post({"op": "reset"})
    elif c == "select":
        post({"op": "select", "deformer": None if a[1].lower() in ("none", "null", "-") else a[1]})
    elif c == "overlay":
        post({"op": "overlay", "name": a[1], "on": a[2].lower() in ("on", "1", "true")})
    elif c == "say":
        post({"op": "say", "text": " ".join(a[1:])})
    elif c == "reload":
        post({"op": "reload"})
    elif c == "solve":
        post({"op": "say", "text": "形を解いています(kf_tool.py build)…"})
        res, rc = run_kf("build")
        ops = [{"op": "check", "result": res}, {"op": "say", "text": ("解きました: " if rc == 0 else "解けませんでした: ") + short(res)}]
        if rc == 0:
            ops.insert(0, {"op": "reload"})
        post(*ops)
    elif c == "check":
        res, rc = run_kf("check")
        post({"op": "check", "result": res}, {"op": "say", "text": "点検: " + short(res)})
    elif c == "shot":
        shot(a[1])
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
