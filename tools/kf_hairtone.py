#!/usr/bin/env python3
"""髪の色を、手本のキャラの髪の色に合わせる道具(F58。じゅん「あいの髪色を最初のあいに合わせて」)。

考え方: 髪の層の不透明な画素を Lab 色で集め、平均と広がり(標準偏差)を手本にそろえる(色の移し替え)。層ごとでなく、髪の層をまとめた数字で
そろえるので、層どうしの色の関係(影・光の差)は元のまま。透明度と線の形は変えない。

  measure <キャラ…>             : 髪の層の絵そのものの色の平均(隠れた所も入る。目安)
  shown --out 数字.json          : 画面に見えている髪だけの色(AI_RIG_MODEL のキャラ。正面・色の調整込み。Chrome 9477 と serve.py 8791 が要る)。合わせる時はこちらを使う
  apply <合わせるキャラ> --ref 手本.json --cur 今.json : 髪の層の絵を書き換える(見えている髪の色の 平均と広がり を、手本の数字へ。元の絵は git にある)
  --layers 名前,名前             : 髪の層(既定 = back hair, front hair, front long-l, front long-r, braid のうち、そのキャラにある物)

使い方: uv run -q --with pillow --with numpy --with scikit-image python tools/kf_hairtone.py measure ai4 ai5
"""
import argparse, json, sys
from pathlib import Path
import numpy as np
from PIL import Image
from skimage import color

ROOT = Path(__file__).resolve().parents[1]
HAIR = ["back hair", "front hair", "front long-l", "front long-r", "braid"]


def layers(model, names):
    m = json.loads((ROOT / "models" / model / "model.json").read_text())
    return [(L["name"], ROOT / "models" / model / L["file"]) for L in m["layers"] if L["name"] in names and L.get("visible", True) is not False]


def stats(model, names):
    px = []
    for _, f in layers(model, names):
        a = np.asarray(Image.open(f).convert("RGBA"), np.float32) / 255
        px.append(a[a[..., 3] > 0.9][:, :3])
    px = np.concatenate(px); lab = color.rgb2lab(px[None])[0]
    return {"n": len(px), "rgb": (px.mean(0) * 255).round(1).tolist(), "mean": lab.mean(0), "std": lab.std(0)}


def shown(out, names):
    """画面に見えている髪だけ(全部を描いた絵と、髪だけを描いた絵が同じ色の所)の Lab の平均と広がり"""
    import asyncio, base64, io
    sys.path.insert(0, str(Path(__file__).parent)); import kf_cdp, kf_model

    async def go():
        async with kf_cdp.Page() as p:
            await p.puppet("xf"); await p.pose("xf", {})
            async def grab(only):
                js = ("(()=>{const p=window.__kfq['xf'],N=%s;for(const L of p.layers){if(L.__v0===undefined)L.__v0=L.meta.visible;L.meta.visible=L.__v0&&(%s)}"
                      "p.clearColor=[0,0,0,0];p.update(0);p.render();const u=p.canvas.toDataURL('image/png');for(const L of p.layers)L.meta.visible=L.__v0;return u})()") % (json.dumps(names), "N.includes(L.name)" if only else "true")
                return np.asarray(Image.open(io.BytesIO(base64.b64decode((await p.ev(js)).split(",")[1]))).convert("RGBA"), np.float32) / 255
            A, H = await grab(False), await grab(True); await p.pose("xf", {})
            return A, H
    A, H = kf_cdp.run(go()); vis = (H[..., 3] > 0.95) & (np.abs(A[..., :3] - H[..., :3]).max(2) < 0.02)
    px = H[vis][:, :3]; lab = color.rgb2lab(px[None])[0]
    d = {"model": kf_model.NAME, "n": int(vis.sum()), "rgb": (px.mean(0) * 255).round(1).tolist(), "mean": lab.mean(0).round(3).tolist(), "std": lab.std(0).round(3).tolist()}
    Path(out).write_text(json.dumps(d)); print(d)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("cmd", choices=["measure", "shown", "apply"]); ap.add_argument("models", nargs="*"); ap.add_argument("--layers"); ap.add_argument("--out"); ap.add_argument("--ref"); ap.add_argument("--cur")
    a = ap.parse_args(); names = a.layers.split(",") if a.layers else HAIR
    if a.cmd == "measure":
        for m in a.models:
            s = stats(m, names); print(f"{m}: 髪の画素 {s['n']} / 平均の色 RGB {s['rgb']} / Lab 平均 {s['mean'].round(1).tolist()} 広がり {s['std'].round(1).tolist()} / 層 {[n for n, _ in layers(m, names)]}")
        return 0
    if a.cmd == "shown": shown(a.out, names); return 0
    ref, cur = json.loads(Path(a.ref).read_text()), json.loads(Path(a.cur).read_text())
    rm, rs, cm, cs = (np.array(x, np.float32) for x in (ref["mean"], ref["std"], cur["mean"], cur["std"]))
    for m in a.models:
        for n, f in layers(m, names):
            im = np.asarray(Image.open(f).convert("RGBA"), np.float32) / 255; vis = im[..., 3] > 0
            lab = (color.rgb2lab(im[..., :3]) - cm) * (rs / cs) + rm
            im[..., :3] = np.where(vis[..., None], np.clip(color.lab2rgb(lab), 0, 1), im[..., :3])
            Image.fromarray((im * 255 + 0.5).astype(np.uint8), "RGBA").save(f)
        print(f"{m}: 髪の層 {[n for n, _ in layers(m, names)]} を書き換えた(見えている髪 RGB {cur['rgb']} → 手本 {ref['rgb']} へ)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
