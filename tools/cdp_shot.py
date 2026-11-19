"""Chrome のデバッグ口から、指定のタブを開いて画面を撮る。使い方: cdp_shot.py <出力.png> <URL の一部> [開く URL] [--port 9477] [--js 式]"""
import asyncio, base64, json, sys, urllib.request, urllib.parse
import websockets
a = sys.argv
port = int(a[a.index("--port") + 1]) if "--port" in a else 9477
js = a[a.index("--js") + 1] if "--js" in a else None
pos = [x for i, x in enumerate(a[1:]) if not x.startswith("--") and a[i] not in ("--port", "--js")]
out, key = pos[0], pos[1]
url = pos[2] if len(pos) > 2 else None
async def main():
    base = f"http://127.0.0.1:{port}/json"
    tabs = json.load(urllib.request.urlopen(base))
    t = [x for x in tabs if x["type"] == "page"][0]
    async with websockets.connect(t["webSocketDebuggerUrl"], max_size=None) as ws:
        i = 0
        async def call(m, p={}):
            nonlocal i; i += 1
            await ws.send(json.dumps({"id": i, "method": m, "params": p}))
            while True:
                r = json.loads(await ws.recv())
                if r.get("id") == i: return r
        if url:
            await call("Page.navigate", {"url": url}); await asyncio.sleep(9)
        if js:
            r = await call("Runtime.evaluate", {"expression": js, "returnByValue": True, "awaitPromise": True}); print(r["result"]["result"].get("value"), r["result"].get("exceptionDetails", "")); await asyncio.sleep(2)
        r = await call("Page.captureScreenshot", {"format": "png"})
        open(out, "wb").write(base64.b64decode(r["result"]["data"]))
asyncio.run(main())
