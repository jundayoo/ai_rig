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
  R tools/kf_reveal.py judge [--model ai4] [--out 絵を置く場所] [--selftest]        # map に加えて、見つけた所の良し悪しを判定する
    --selftest = 判定の試し: いちばん多く見えてくる部品の「見えてくる所」の 3 割に、緑の汚れを入れ(読んだ絵の上だけ。ファイルは変えない)、
                 残りをのっぺりした 1 色にして、判定 2 が拾うかを見る。拾えなければ終了コード 1
    切り口: 描いた絵で、縁の内側 3px と外側 3px の色を比べる。外が背景 = 線の無い輪郭 / 色が違う = 見える段 / 同じ色 = 目立たない(数えるだけ)
    中身:   動かすと見えてくる所を、同じ部品の「正面から見えている所」(= 元の絵にある画素)と比べる
            正面に無い色 = いちばん近い「正面から見えている色」との差が 30 より大きい所(別の部品の色のにじみ・汚れ・埋めそこない。影の濃い色など、本当に要る色の時もある = 絵で確かめる)
            細かさ       = まわり 7px の明るさのばらつきの中央値を、正面から見えている所と比べた比(小さい = のっぺり・ぼけている)
            見本の絵と画素で比べる判定は使わない(やってみて外した): 見本は描き直した絵で、髪のかかり方などがどこでも違い、「埋めた絵が悪い所」ではなく「重なり方が見本と違う所」を拾う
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


def edge_normal(rgba):
    """部品の絵の、外向きの向き(点ごとの [nx, ny]。縁の近くで意味がある)"""
    from scipy import ndimage as ndi
    b = ndi.gaussian_filter((rgba[:, :, 3] > 128).astype(float), 2.0)
    gy, gx = np.gradient(b)
    n = np.hypot(gx, gy) + 1e-9
    return -gx / n, -gy / n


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
            cp = np.stack([ex, ey], 1)[::2]; nx, ny = edge_normal(rgba)
            tex[n] = dict(rgba=rgba, pts=pts, cutpts=cp, seen=np.zeros(len(pts), int), cutseen=np.zeros(len(cp), int), best=("", 0), m=m,
                          cutn=np.stack([nx[cp[:, 1], cp[:, 0]], ny[cp[:, 1], cp[:, 0]]], 1) if len(cp) else np.zeros((0, 2)),
                          cutkind=np.zeros(len(cp), int), cutbest=("", 0, None), refrows=[])          # cutkind: 0 = 見えない / 1 = 目立たない / 2 = 色の段 / 3 = 外が背景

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
        JUDGE = a.cmd == "judge"
        for pname, vals in POSES:
            await pg.pose("rv", vals, pre=hide)
            full, vis = await shots(names)
            for n in names:
                t = tex[n]
                v = visible(vis[n], await where(n, t["pts"], vals)) & ~t["rest"]
                t["seen"] += v
                if v.sum() > t["best"][1]: t["best"] = (pname, int(v.sum()))
                if len(t["cutpts"]):
                    cv = visible(vis[n], await where(n, t["cutpts"], vals)) & ~t["cutrest"]
                    t["cutseen"] += cv
                    if JUDGE and cv.any():
                        # 切り口の判定: 描いた絵で、縁の内側 3px と外側 3px の色を比べる
                        idx = np.nonzero(cv)[0]; c = t["cutpts"][idx].astype(float); nn = t["cutn"][idx]
                        Pi = await where(n, c - 3 * nn, vals); Po = await where(n, c + 3 * nn, vals)
                        def col(P):
                            x = np.clip(np.round(P[:, 0]).astype(int), 1, W - 2); y = np.clip(np.round(P[:, 1]).astype(int), 1, H - 2)
                            return np.stack([full[y + dy, x + dx] for dy in (-1, 0, 1) for dx in (-1, 0, 1)]).mean(axis=0)
                        ci, co = col(Pi), col(Po)
                        inside = (Po[:, 0] > 3) & (Po[:, 0] < W - 4) & (Po[:, 1] > 3) & (Po[:, 1] < H - 4)          # 画面の端で切れる所は数えない
                        kind = np.where(co[:, 3] < 128, 3, np.where(np.abs(ci[:, :3] - co[:, :3]).max(axis=1) > 40, 2, 1)) * inside
                        t["cutkind"][idx] = np.maximum(t["cutkind"][idx], kind)
                        bad = int((kind >= 2).sum())
                        if bad > t["cutbest"][1]: t["cutbest"] = (pname, bad, (full.copy(), Pi[kind >= 2]))
            new = holes(full) & ~await moved_holes(vals)
            lab, k = ndi.label(new)
            sizes = ndi.sum(new, lab, range(1, k + 1)) if k else []
            objs = ndi.find_objects(lab)
            big = [(int(s), objs[i]) for i, s in enumerate(sizes) if s >= 12]
            if big:
                s, sl = max(big, key=lambda b: b[0])
                hole_rows.append((pname, sum(b[0] for b in big), len(big), f"x {sl[1].start}〜{sl[1].stop}・y {sl[0].start}〜{sl[0].stop}({s} 画素)"))
                if out: Image.fromarray(np.where(new[:, :, None], [255, 0, 255, 255], full).astype("uint8")).save(out / f"hole_{pname}.png")
        ref_rows = []
        if JUDGE:
            from scipy.spatial import cKDTree

            def content(save):
                """判定 2: 部品ごとに、動かすと見えてくる所の色と細かさを、正面から見えている所と比べる"""
                rows = []
                for n in names:
                    t = tex[n]; rev = t["seen"] > 0; rest = t["rest"]
                    if rev.sum() < 30 or rest.sum() < 100: continue
                    rgba = t["rgba"].astype(float); a8 = rgba[:, :, 3] > 128
                    # 色: 見る点ごとの、自分の升(STEP × STEP)の平均(絵のある画素だけ。隣の升と混ぜない = 汚れと隣の色が混ざって差が小さく出るのを防ぐ)
                    og = -(STEP // 2)
                    wsum = ndi.uniform_filter(a8.astype(float), STEP, origin=og) + 1e-9
                    col = np.dstack([ndi.uniform_filter(rgba[:, :, c] * a8, STEP, origin=og) / wsum for c in range(3)])
                    lum = rgba[:, :, :3].mean(axis=2)
                    m1 = ndi.uniform_filter(lum * a8, 7) / (ndi.uniform_filter(a8.astype(float), 7) + 1e-9)
                    m2 = ndi.uniform_filter(lum * lum * a8, 7) / (ndi.uniform_filter(a8.astype(float), 7) + 1e-9)
                    sd = np.sqrt(np.maximum(0, m2 - m1 * m1))
                    px, py = t["pts"][:, 0], t["pts"][:, 1]
                    C = col[py, px]; SD = sd[py, px]
                    dist = cKDTree(C[rest]).query(C[rev])[0]
                    odd = dist > 30
                    ratio = float(np.median(SD[rev]) / (np.median(SD[rest]) + 1e-9))
                    rows.append(dict(layer=n, rev=int(rev.sum()) * STEP * STEP, odd=int(odd.sum()) * STEP * STEP, ratio=ratio, sd_rev=float(np.median(SD[rev])), sd_rest=float(np.median(SD[rest]))))
                    if save and out and odd.sum() * STEP * STEP >= 100:
                        img = np.dstack([rgba[:, :, :3] * 0.5 + 120, np.where(a8, 255, 0)[:, :, None]]).clip(0, 255)
                        for (x, y), r_, v_ in zip(t["pts"], rest, rev):
                            if r_ or v_: img[y:y + STEP, x:x + STEP, :3] = rgba[y:y + STEP, x:x + STEP, :3]
                        for (x, y) in t["pts"][rev][odd]: img[y:y + STEP, x:x + STEP, :3] = [255, 0, 255]
                        Image.fromarray(img.astype("uint8")).save(out / f"odd_{n.replace(' ', '_')}.png")
                return rows
            st = None
            if a.selftest:
                n = max(names, key=lambda n: int((tex[n]["seen"] > 0).sum())); t = tex[n]
                before = next(r for r in content(False) if r["layer"] == n)["ratio"]
                idx = np.nonzero((t["seen"] > 0) & ~t["rest"])[0]; k = len(idx) * 3 // 10
                arr = t["rgba"].copy(); flat = arr[t["pts"][idx[k:], 1], t["pts"][idx[k:], 0], :3].mean(axis=0)
                for j, (x, y) in enumerate(t["pts"][idx]): arr[y:y + STEP, x:x + STEP, :3] = [60, 200, 90] if j < k else flat
                st = dict(layer=n, stained=k * STEP * STEP, before=before); t["rgba"] = arr
            ref_rows = content(True)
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
    if JUDGE:
        print("\n判定 1: 見えてくる切り口(縁の内と外の色を、描いた絵で比べた。px = 縁の長さ)\n\n| 部品 | 外が背景(線の無い輪郭) | 色の段が見える | 目立たない(同じ色) | いちばん多い姿 |\n|---|---|---|---|---|")
        for n in names:
            t = tex[n]; k = t["cutkind"]
            if not (k > 0).any(): continue
            print(f"| {n} | {int((k == 3).sum()) * 2} | {int((k == 2).sum()) * 2} | {int((k == 1).sum()) * 2} | {t['cutbest'][0]}({t['cutbest'][1] * 2}) |")
            if out and t["cutbest"][2] is not None:
                full, pts = t["cutbest"][2]
                al = full[:, :, 3:4] / 255.0; img = (full[:, :, :3] * al + 255 * (1 - al))
                x0, x1, y0, y1 = int(max(0, pts[:, 0].min() - 50)), int(min(W, pts[:, 0].max() + 50)), int(max(0, pts[:, 1].min() - 50)), int(min(H, pts[:, 1].max() + 50))
                mark = img.copy()
                for x, y in np.round(pts).astype(int): mark[max(0, y - 1):y + 2, max(0, x - 1):x + 2] = [255, 0, 255]
                Image.fromarray(np.concatenate([img[y0:y1, x0:x1], mark[y0:y1, x0:x1]], axis=1).clip(0, 255).astype("uint8")).save(out / f"cut_{n.replace(' ', '_')}.png")
        print("\n判定 2: 動かすと見えてくる所の中身(同じ部品の、正面から見えている所と比べた)\n")
        print("| 部品 | 見えてくる面積 px² | 正面に無い色の面積 px² | 割合 | 細かさの比(見えてくる所 / 正面。小さい = のっぺり) |\n|---|---|---|---|---|")
        for r in sorted(ref_rows, key=lambda r: -r["odd"]):
            print(f"| {r['layer']} | {r['rev']} | {r['odd']} | {r['odd'] / r['rev'] * 100:.0f}% | {r['ratio']:.2f}({r['sd_rev']:.1f} / {r['sd_rest']:.1f}) |")
        print("(絵 odd_<部品>.png = 元の色: 正面から見えている所と、動かすと見えてくる所・マゼンタ: 正面に無い色・薄い色: どの姿でも隠れたまま)")
        if a.selftest:
            r = next(r for r in ref_rows if r["layer"] == st["layer"])
            ok = r["odd"] >= st["stained"] * 0.8 and r["ratio"] <= st["before"] * 0.7
            print(f"\n判定の試し({st['layer']}): 緑の汚れ {st['stained']} px² を入れた → 正面に無い色 {r['odd']} px²(8 割以上を拾うこと)・残りを 1 色にした → 細かさの比 {st['before']:.2f} → {r['ratio']:.2f}(7 割より小さくなること){'' if ok else ' ← 外れ'}")
            if not ok: sys.exit(1)
    if out: print(f"\n絵: {out}/reveal_<部品>.png(元の色 = 正面で見えている・赤 = 動かすと見える・薄い色 = どの姿でも隠れたまま・青 = 見えてくる切り口)、hole_<姿>.png(マゼンタ = 透け)")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["map", "judge"])
    ap.add_argument("--model", default=kf_model.NAME)
    ap.add_argument("--out")
    ap.add_argument("--hide")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--rev", help="その版のパペットで測る(省くと作業ツリー。部品の絵は作業ツリーの物を読む)")
    a = ap.parse_args()
    asyncio.run(cmd_map(a))


if __name__ == "__main__":
    main()
