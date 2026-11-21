#!/usr/bin/env python3
"""絵の足りない所の地図: いろいろな姿に動かして、(1) 正面では隠れていて、動かすと見えてくる所 (2) 見えてくる切り口(線の無い、切りっぱなしの端)
(3) 透け(絵の無い穴)を、部品ごとに数える。測るだけで、モデルは変えない。

考え方(キャラに依らない):
- 元の 1 枚絵で描かれているのは「正面で見えている画素」だけ。正面で別の部品の下に隠れている画素は、部品分けの時に自動で埋められたか、後から描き足した物。
  動かすとそこが見えてくる = 絵の質を確かめる所(のっぺり・切れている・形が変)
- 見えているか = その姿の描く順で、その部品より上に描く部品だけを描いた絵が、その場所で透明か(色では比べない。同じ色の髪どうしが重なる所を「見えていない」と数えてしまうため)
- 部品の絵の点(texel)が、その姿で画面のどこへ行くかは、パペットに聞く(pointAt)。揺れもの(ばね)の分は入らない = 揺れで見える所は、まだ数えない
- 切り口 = 部品の絵の縁で、内側 4px の中に暗い線が無く、外へ 3px でスパッと透明になる所(線のある縁は、絵の輪郭。なだらかに消える縁は、毛先などの処理済みの端。
  線が無くてスパッと切れた縁は、別の部品の下に隠れる前提で切った所)

使い方(R = uv run -q --with websockets --with pillow --with numpy --with scipy python):
  R tools/kf_reveal.py map [--model ai4] [--out 絵を置く場所] [--hide レイヤー名]      # 表と、部品ごとの絵(見えてくる所を赤で)
    --hide = その部品を消して測る(道具の試し: 消した部品の下に、透けや新しく見える所が出るはず)
"""
import argparse, asyncio, base64, io, json, sys
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
import kf_cdp, kf_model

ROOT = Path(__file__).resolve().parents[1]
ROLES = ("backHair", "frontHair", "face", "ear", "neck", "body", "string")
STEP = 3          # 部品の絵を何 px おきに見るか
POSES = [
    ("右", dict(angleX=1)), ("左", dict(angleX=-1)), ("上", dict(angleY=1)), ("下", dict(angleY=-1)),
    ("右上", dict(angleX=1, angleY=1)), ("右下", dict(angleX=1, angleY=-1)), ("左上", dict(angleX=-1, angleY=1)), ("左下", dict(angleX=-1, angleY=-1)),
    ("かしげ 右", dict(angleZ=1)), ("かしげ 左", dict(angleZ=-1)), ("右 + かしげ 左", dict(angleX=1, angleZ=-1)), ("左下 + かしげ 右", dict(angleX=-1, angleY=-1, angleZ=1)),
    ("体 右", dict(bodyX=1)), ("体 左", dict(bodyX=-1)), ("体 反る", dict(bodyY=1)), ("体 かがむ", dict(bodyY=-1)), ("体 傾き 右", dict(bodyZ=1)), ("体 傾き 左", dict(bodyZ=-1)),
    ("右 + 体 右", dict(angleX=1, bodyX=1)), ("左 + 体 左", dict(angleX=-1, bodyX=-1)), ("上 + 体 反る", dict(angleY=1, bodyY=1)), ("下 + 体 かがむ", dict(angleY=-1, bodyY=-1)),
    ("右上 + 体 右・反る・傾き", dict(angleX=1, angleY=1, bodyX=1, bodyY=1, bodyZ=1)), ("左下 + かしげ + 体 左・かがむ・傾き", dict(angleX=-1, angleY=-1, angleZ=1, bodyX=-1, bodyY=-1, bodyZ=-1)),
]


def edge_cut(rgba):
    """縁の点のうち、切り口(内側 4px に暗い線が無い)の印。返り: (縁の印, 切り口の印)"""
    from scipy import ndimage as ndi
    a = rgba[:, :, 3] > 128
    edge = a & ~ndi.binary_erosion(a, iterations=2, border_value=0)
    lum = rgba[:, :, :3].astype(float).mean(axis=2)
    dark = a & (lum < 110)          # 輪郭の線(暗い茶色・黒)
    near_line = ndi.binary_dilation(dark, iterations=4)
    soft = ndi.binary_dilation((rgba[:, :, 3] > 24) & ~ndi.binary_dilation(a, iterations=2), iterations=4)          # 縁の外 3px に、まだ薄く絵がある = なだらかに消える縁
    return edge, edge & ~near_line & ~soft


async def cmd_map(a):
    from scipy import ndimage as ndi
    kf_cdp.MODEL = f"models/{a.model}/"
    d = ROOT / "models" / a.model
    rig = json.loads((d / "rig.json").read_text()); model = json.loads((d / "model.json").read_text())
    meta = {l["name"]: l for l in model["layers"]}
    H = model["canvas"]["h"]; W = model["canvas"]["w"]
    out = Path(a.out) if a.out else None
    if out: out.mkdir(parents=True, exist_ok=True)
    async with kf_cdp.Page() as pg:
        await pg.puppet("rv", a.rev)
        hide = "for(const L of p.layers){if(L.meta.__o===undefined)L.meta.__o=L.meta.opacity??1;L.meta.opacity=L.meta.__o}" + (f"p.byName[{json.dumps(a.hide)}].meta.opacity=0;" if a.hide else "")
        await pg.pose("rv", {}, pre=hide)

        async def shots(names):
            """今の姿で、全部描いた絵(透明の地)と、部品ごとに「その部品より上に描く部品だけ」を描いた絵。返り: 全部の絵, {名前: その部品が隠れていない画素の印}"""
            js = ("(()=>{const p=window.__kfq.rv;p.clearColor=[0,0,0,0];p.resize(p.H);const g=()=>{p.render();return p.canvas.toDataURL('image/png')};const r=[g()];"
                  "const ord=(p.kf?p.kf.sorted:p.order).filter(o=>!o.under).map(o=>o.L);const keep=p.layers.map(L=>L.meta.opacity);"
                  f"for(const n of {json.dumps(names)}){{const i=ord.findIndex(L=>L.name===n);ord.forEach((L,k)=>{{if(k<=i)L.meta.opacity=0}});r.push(g());p.layers.forEach((L,k)=>{{L.meta.opacity=keep[k]}})}}return r}})()")
            ims = [np.asarray(Image.open(io.BytesIO(base64.b64decode(u.split(",")[1]))).convert("RGBA")).astype(int) for u in await pg.ev(js)]
            return ims[0], {n: im[:, :, 3] < 128 for n, im in zip(names, ims[1:])}

        # 見る部品: 正面で 1 画素でも見えている、役が ROLES の部品(表情の差し替えの絵・目・口は見ない)
        alt = {n for e in rig.get("expressions", {}).values() for k in (e.get("show", []), e.get("deform", {}).get("show", [])) for n in k}          # 表情の差し替えの絵
        cand = [l["name"] for l in model["layers"] if rig["layers"].get(l["name"], {}).get("role") in ROLES and l["name"] != a.hide and l["y"] < H and l["name"] not in alt]
        full0, vis0 = await shots(cand)
        names = cand
        tex = {}
        for n in names:
            m = meta[n]; rgba = np.asarray(Image.open(d / m["file"]).convert("RGBA"))
            edge, cut = edge_cut(rgba)
            ys, xs = np.nonzero(rgba[::STEP, ::STEP, 3] > 128)
            pts = np.stack([xs * STEP, ys * STEP], 1)
            ey, ex = np.nonzero(cut)
            tex[n] = dict(rgba=rgba, pts=pts, cutpts=np.stack([ex, ey], 1)[::2], seen=np.zeros(len(pts), int), cutseen=np.zeros(len(ey[::2]), int), best=("", 0), m=m)

        def visible(mask, P):
            x = np.round(P[:, 0]).astype(int); y = np.round(P[:, 1]).astype(int)
            ok = (x >= 0) & (x < W) & (y >= 0) & (y < H)
            v = np.zeros(len(P), bool); v[ok] = mask[y[ok], x[ok]]
            return v

        async def where(n, pts, vals):
            m = tex[n]["m"]
            return np.array(await pg.points("rv", [[n, float(x + m["x"]), float(y + m["y"])] for x, y in pts], vals))[:, :2]

        # 正面
        hole0 = None
        for n in names:
            t = tex[n]
            t["rest"] = visible(vis0[n], await where(n, t["pts"], {}))
            t["cutrest"] = visible(vis0[n], await where(n, t["cutpts"], {})) if len(t["cutpts"]) else np.zeros(0, bool)

        def holes(full):
            M = full[:, :, 3] >= 128
            return ndi.binary_fill_holes(M) & ~M
        hole0 = holes(full0)
        hy, hx = np.nonzero(hole0); hp = np.stack([hx, hy], 1)[::3].astype(float)          # 正面からある穴(髪の束の間など)の点
        movers = [n for n in names if rig["layers"][n]["role"] in ("backHair", "frontHair") or n == "topwear"]

        async def moved_holes(vals):
            """正面からある穴が、その姿でどこへ動くか(穴を囲む部品 = 髪・服と一緒に動くとして)。そのまわり 10px は、新しい透けに数えない"""
            M = np.zeros((H, W), bool)
            for n in movers if len(hp) else []:
                P = np.array(await pg.points("rv", [[n, x, y] for x, y in hp], vals))[:, :2]
                x = np.round(P[:, 0]).astype(int); y = np.round(P[:, 1]).astype(int); ok = (x >= 0) & (x < W) & (y >= 0) & (y < H)
                M[y[ok], x[ok]] = True
            return ndi.binary_dilation(M, iterations=10)
        hole_rows = []
        for pname, vals in POSES:
            await pg.pose("rv", vals, pre=hide)
            full, vis = await shots(names)
            for n in names:
                t = tex[n]
                v = visible(vis[n], await where(n, t["pts"], vals)) & ~t["rest"]
                t["seen"] += v
                if v.sum() > t["best"][1]: t["best"] = (pname, int(v.sum()))
                if len(t["cutpts"]):
                    t["cutseen"] += visible(vis[n], await where(n, t["cutpts"], vals)) & ~t["cutrest"]
            new = holes(full) & ~await moved_holes(vals)
            lab, k = ndi.label(new)
            sizes = ndi.sum(new, lab, range(1, k + 1)) if k else []
            objs = ndi.find_objects(lab)
            big = [(int(s), objs[i]) for i, s in enumerate(sizes) if s >= 12]
            if big:
                s, sl = max(big, key=lambda b: b[0])
                hole_rows.append((pname, sum(b[0] for b in big), len(big), f"x {sl[1].start}〜{sl[1].stop}・y {sl[0].start}〜{sl[0].stop}({s} 画素)"))
                if out: Image.fromarray(np.where(new[:, :, None], [255, 0, 255, 255], full).astype("uint8")).save(out / f"hole_{pname}.png")
    print(f"絵の足りない所の地図({a.model}{'・' + a.hide + ' を消して' if a.hide else ''}。姿 {len(POSES)} 個・部品の絵を {STEP}px おきに見る)\n")
    print("| 部品 | 絵のある面積 px² | 正面で見えている割合 | 動かすと新しく見える面積 px² | いちばん多く見える姿 | 見えてくる切り口 px |")
    print("|---|---|---|---|---|---|")
    total = 0
    for n in names:
        t = tex[n]; k = STEP * STEP
        rev = int((t["seen"] > 0).sum()) * k; total += rev
        cutn = int((t["cutseen"] > 0).sum()) * 2
        print(f"| {n} | {len(t['pts']) * k} | {t['rest'].mean() * 100:.0f}% | {rev} | {t['best'][0]}({t['best'][1] * k}) | {cutn} |")
        if out and (rev or cutn):
            rgba = t["rgba"]; g = rgba[:, :, :3].astype(float)
            img = np.dstack([g * 0.35 + 150, np.where(rgba[:, :, 3] > 128, 255, 0)[:, :, None]]).clip(0, 255)          # 隠れたままの所 = 薄く
            for (x, y), r, s in zip(t["pts"], t["rest"], t["seen"]):
                blk = (slice(y, y + STEP), slice(x, x + STEP))
                if r: img[blk + (slice(0, 3),)] = g[blk]          # 正面で見えている所 = 元の色
                elif s: img[blk + (slice(0, 3),)] = g[blk] * 0.45 + np.array([255, 0, 0]) * 0.55          # 動かすと見える所 = 赤
            for (x, y), s in zip(t["cutpts"], t["cutseen"]):
                if s: img[max(0, y - 1):y + 2, max(0, x - 1):x + 2, :3] = [0, 90, 255]          # 見えてくる切り口 = 青
            Image.fromarray(img.astype("uint8")).save(out / f"reveal_{n.replace(' ', '_')}.png")
    print(f"\n動かすと新しく見える面積の合計: {total} px²")
    print("\n透け(絵の輪郭の中の、絵の無い穴。正面からある穴が動いた先のまわり 10px は数えない。12 画素より大きい物):" + ("" if hole_rows else " なし"))
    for r in hole_rows: print(f"- {r[0]}: {r[1]} 画素・{r[2]} か所・いちばん大きい所 {r[3]}")
    if out: print(f"\n絵: {out}/reveal_<部品>.png(元の色 = 正面で見えている・赤 = 動かすと見える・薄い色 = どの姿でも隠れたまま・青 = 見えてくる切り口)、hole_<姿>.png(マゼンタ = 透け)")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["map"])
    ap.add_argument("--model", default=kf_model.NAME)
    ap.add_argument("--out")
    ap.add_argument("--hide")
    ap.add_argument("--rev", help="その版のパペットで測る(省くと作業ツリー。部品の絵は作業ツリーの物を読む)")
    a = ap.parse_args()
    asyncio.run(cmd_map(a))


if __name__ == "__main__":
    main()
