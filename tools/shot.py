"""開いているリグの画面(Chrome のデバッグ口)から、状態を指定して絵を撮る。
使い方: uv run --with websockets --with pillow python tools/shot.py <出力.png> <列数> '<[[ラベル,{param:値}],...]>' [x0,y0,x1,y1] [倍率] [--port 9477] [--reload]
切り出しはキャンバスの座標。倍率 1 = キャンバスの等倍"""
import asyncio, base64, io, json, sys, urllib.request
import websockets
from PIL import Image, ImageDraw

args = [a for a in sys.argv[1:] if not a.startswith("--")]
port = int(sys.argv[sys.argv.index("--port") + 1]) if "--port" in sys.argv else 9477
if "--port" in sys.argv:
    args.remove(str(port))
out, cols, states = args[0], int(args[1]), json.loads(args[2])
crop = [int(v) for v in args[3].split(",")] if len(args) > 3 else None
scale = float(args[4]) if len(args) > 4 else 1.0


async def main():
    tabs = json.load(urllib.request.urlopen(f"http://127.0.0.1:{port}/json"))
    t = [x for x in tabs if x["type"] == "page" and "index.html" in x["url"]][0]
    async with websockets.connect(t["webSocketDebuggerUrl"], max_size=None) as ws:
        i = 0

        async def ev(expr):
            nonlocal i
            i += 1
            await ws.send(json.dumps({"id": i, "method": "Runtime.evaluate", "params": {"expression": expr, "returnByValue": True}}))
            while True:
                r = json.loads(await ws.recv())
                if r.get("id") == i:
                    if "exceptionDetails" in r["result"]:
                        raise RuntimeError(r["result"]["exceptionDetails"])
                    return r["result"]["result"].get("value")

        if "--reload" in sys.argv:
            await ev("location.reload()")
            await asyncio.sleep(6)
        tiles = []
        for label, params in states:
            sets = "".join(f"p.set('{k}',{v});" for k, v in params.items())
            url = await ev("(()=>{const p=__rig.puppet;p.auto=false;p.lookAt(null);p.releaseAll();"
                           "for(const k of ['breath','angleX','angleY','angleZ','eyeX','eyeY','mouthOpen'])p.set(k,0);p.set('eyeOpenL',1);p.set('eyeOpenR',1);"
                           + sets + f"const c=p.canvas;const h=c.height;p.clearColor=[0.9,0.9,0.9,1];p.resize(Math.round(p.H*{scale}));p.render();"
                           "const u=c.toDataURL('image/png');p.resize(h);return u})()")
            im = Image.open(io.BytesIO(base64.b64decode(url.split(",")[1]))).convert("RGB")
            if crop:
                im = im.crop([int(v * scale) for v in crop])
            ImageDraw.Draw(im).text((6, 4), label, fill=(255, 0, 80))
            tiles.append(im)
        await ev("(()=>{const p=__rig.puppet;p.releaseAll();p.auto=true;p.clearColor=[0,0,0,0];return 1})()")
        w, h = tiles[0].size
        rows = (len(tiles) + cols - 1) // cols
        sheet = Image.new("RGB", (w * cols, h * rows), (30, 30, 30))
        for n, t_ in enumerate(tiles):
            sheet.paste(t_, ((n % cols) * w, (n // cols) * h))
        sheet.save(out)
        print(sheet.size)

asyncio.run(main())
