#!/usr/bin/env python3
"""絵の足りない所の地図: いろいろな姿に動かして、(1) 正面では隠れていて、動かすと見えてくる所 (2) 見えてくる切り口(線の無い、切りっぱなしの端)
(3) 透け(絵の無い穴)を、部品ごとに数える。測るだけで、モデルは変えない。

どこまで当てになるか(2026-11-22 にあい ai4 で確かめた):
- map(動かすと見えてくる所の地図)は当てになる: 部品を 1 枚消すと、その下が新しく見える所として増える。「どこを目で見るべきか」の一覧として使う
- judge の「中身」(正面に無い色・細かさ)は、わざと入れた汚れを 100% 拾う。部品分けの直後の、にじみ・塗りつぶしを見つけるのに使える
- judge の「切り口」と「透け」は、良し悪しの判定には使えない(不合格):
    挙げた 5 か所(頭頂の髪の縁の段・後ろ髪の切り口・顔の縁・袖と髪の間の透け)は、絵で見ると全部、直す必要が無かった
    (髪の束の間のすき間は絵師が描いた自然なすき間・縁の段は目で見て分からない)。
    逆に、じゅんが前に実際に指摘した欠け(F35。毛先のとがった先 30px が、白い照りごとスパッと終わる)は、直す前の絵に戻しても数字が変わらなかった(422 → 426px)。
    人の目が拾うのは「描かれた形(照り・束)が途中で終わる所」で、縁の内と外の色の差の長さでは測れない
  → 数字は「見る場所の候補」として読む。直す・直さないは、切り抜きの絵を見て決める

考え方(キャラに依らない):
- 元の 1 枚絵で描かれているのは「正面で見えている画素」だけ。正面で別の部品の下に隠れている画素は、部品分けの時に自動で埋められたか、後から描き足した物。
  動かすとそこが見えてくる = 絵の質を確かめる所(のっぺり・切れている・形が変)
- 見えているか = その姿の描く順で、その部品より上に描く部品だけを描いた絵が、その場所で透明か(色では比べない。同じ色の髪どうしが重なる所を「見えていない」と数えてしまうため)
- 部品の絵の点(texel)が、その姿で画面のどこへ行くかは、パペットに聞く(pointAt)。揺れもの(ばね)の分は入らない = 揺れで見える所は、まだ数えない
- 切り口 = 部品の絵の縁で、輪郭の線が無く、外へ 3px でスパッと透明になる所(線のある縁は、絵の輪郭。なだらかに消える縁は、毛先などの処理済みの端。
  線が無くてスパッと切れた縁は、別の部品の下に隠れる前提で切った所)。
  線があるかは、その部品自身の「正面から見えている縁」を手本にして決める: 正面で見えている縁は、絵師が描いた本物の輪郭。縁の「線らしさ」(縁から 3px までの帯が、
  5〜9px 入った所よりどれだけ暗いか)が、手本の中央値の半分より小さい縁だけを切り口にする(手本が 30 点より少ない部品は、線らしさ 12 より小さい縁)。暗い色(黒い服など)の縁は線として扱う。
  切り口は長くつながった線なので、10px 以上つながった物だけを数える(線の薄い点がぽつぽつあるだけの所は外す)。
  線の太さや暗さを決め打ちにすると、キャラや部品でぶれる(下の 3 つ)。前に試した決め方: 輪郭の線 = 暗い色(明るさ 110 より下)か、縁から 3px までの帯の平均が、縁から 5〜9px 入った所より 25 以上暗い所
  (髪の束の輪郭は薄い茶色で、「暗い色」だけで見ると線を見落として、束の縁を全部切り口に数えてしまう。逆に「まわりより暗い」だけで見ると、髪の影のかかった肌の縁を線と見間違える。縁のいちばん外の 1px だけが暗いのは切り抜きのにじみで、点ごとに比べるとそれも線と見間違える。3 つともやって外した)
- 透け = 絵の輪郭の中の、絵の無い穴のうち、見えている切り口に接している物。線のある縁だけに囲まれた穴は、絵の中の自然なすき間(髪の束の間など。正面では別の部品に隠れていて、動かすと見えるだけ)

使い方(R = uv run -q --with websockets --with pillow --with numpy --with scipy python):
  R tools/kf_reveal.py map [--model ai4] [--out 絵を置く場所] [--hide レイヤー名]      # 表と、部品ごとの絵(見えてくる所を赤で)
    --hide = その部品を消して測る(道具の試し: 消した部品の下に、透けや新しく見える所が出るはず)
    --crops フォルダ [--max 12] = 目で見る係に渡す切り抜きを作る: 姿ごとに「動かすと見えてくる所」がいちばん多い 180px の窓を選び、多い順に max 枚(同じ場所の重なりは除く)を
            4 倍(720px)で c1.png, c2.png, … に書く。どの姿のどこかは index.json に(係には見せない)。係への頼み方は docs/look_prompt.md
  R tools/kf_reveal.py judge [--model ai4] [--out 絵を置く場所] [--selftest]        # map に加えて、見つけた所の良し悪しを判定する
    --json ファイル = 判定の結果を書き出す(埋める道具 kf_fill.py が読む): 部品ごとの、見えてくる切り口の点 [x, y, 種類, 外向き nx, ny](部品の絵の座標。種類 1 = 目立たない・2 = 色の段・3 = 外が背景)と、
                 透けを埋める部品(いちばん下に描く部品)の絵の上での、透けの場所の点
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


def edge_profile(rgba):
    """縁の点ごとの「線らしさ」= (縁から 5〜9px 入った所の明るさ) − (縁から 3px までの帯の明るさ)。輪郭の線があると大きい。
    返り: (縁の印, 線らしさ, 暗い色の印, なだらかに消える縁の印)"""
    from scipy import ndimage as ndi
    a = rgba[:, :, 3] > 128
    edge = a & ~ndi.binary_erosion(a, iterations=2, border_value=0)
    lum = rgba[:, :, :3].astype(float).mean(axis=2)
    dist = ndi.distance_transform_edt(a)
    deep = a & (dist >= 5) & (dist <= 9)
    cnt = ndi.uniform_filter(deep.astype(float), 19)
    # 束が細くて 5px 入った所が無い時は、まわり 7px のいちばん明るい色と比べる
    inner = np.where(cnt > 1e-6, ndi.uniform_filter(np.where(deep, lum, 0.0), 19) / np.maximum(cnt, 1e-9), ndi.maximum_filter(np.where(a, lum, 0), 15))
    band = a & (dist <= 3)
    bc = ndi.uniform_filter(band.astype(float), 5)
    rim = np.where(bc > 1e-6, ndi.uniform_filter(np.where(band, lum, 0.0), 5) / np.maximum(bc, 1e-9), lum)
    soft = ndi.binary_dilation((rgba[:, :, 3] > 24) & ~ndi.binary_dilation(a, iterations=2), iterations=4)          # 縁の外 3px に、まだ薄く絵がある = なだらかに消える縁
    return edge, inner - rim, ndi.binary_dilation(a & (lum < 110), iterations=4), soft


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
            edge, prof, darkm, soft = edge_profile(rgba)
            ys, xs = np.nonzero(rgba[::STEP, ::STEP, 3] > 128)
            pts = np.stack([xs * STEP, ys * STEP], 1)
            ey, ex = np.nonzero(edge & ~soft & ~darkm)
            ep = np.stack([ex, ey], 1); nx, ny = edge_normal(rgba)
            tex[n] = dict(rgba=rgba, pts=pts, edgepts=ep, edgeprof=prof[ep[:, 1], ep[:, 0]] if len(ep) else np.zeros(0), nxy=(nx, ny), seen=np.zeros(len(pts), int), best=("", 0), m=m, cutbest=("", 0, None), refrows=[])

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
            # 切り口: 正面から見えている縁(= 絵師が描いた輪郭)の線らしさを手本にして、それより線らしくない、正面で隠れている縁
            ep = t["edgepts"]; er = visible(vis0[n], await where(n, ep, {})) if len(ep) else np.zeros(0, bool)
            thr = float(np.median(t["edgeprof"][er])) * 0.5 if er.sum() >= 30 else 12.0
            t["cutthr"] = (thr, int(er.sum()))
            ic = (t["edgeprof"] < max(thr, 6.0)) & ~er if len(ep) else np.zeros(0, bool)
            # 切り口は長くつながった線(部品分けで切った所)。線の薄い点がぽつぽつあるだけの所は外す: 10px 以上つながった物だけ
            cm = np.zeros(t["rgba"].shape[:2], bool); cm[ep[ic, 1], ep[ic, 0]] = True
            lab, k = ndi.label(ndi.binary_dilation(cm, iterations=1), structure=np.ones((3, 3)))
            if k:
                size = ndi.sum(cm, lab, range(1, k + 1)); cm &= np.isin(lab, [i + 1 for i in range(k) if size[i] >= 10])
            ic = cm[ep[:, 1], ep[:, 0]] if len(ep) else ic
            cp = ep[ic][::2]; nx, ny = t["nxy"]
            t["cutpts"] = cp; t["cutrest"] = np.zeros(len(cp), bool); t["cutseen"] = np.zeros(len(cp), int); t["cutkind"] = np.zeros(len(cp), int)          # cutkind: 0 = 見えない / 1 = 目立たない / 2 = 色の段 / 3 = 外が背景
            t["cutn"] = np.stack([nx[cp[:, 1], cp[:, 0]], ny[cp[:, 1], cp[:, 0]]], 1) if len(cp) else np.zeros((0, 2))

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
        hole_rows = []; natural_rows = []; windows = []          # windows: 目で見る係に渡す切り抜きの候補 (見えてくる点の数, 姿, 値, 箱, 絵)
        JUDGE = a.cmd == "judge"
        hole_tex = set()          # 透けの場所を、いちばん下に描く部品(names[0])の絵の座標に戻した点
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
            if a.crops:
                # この姿で「見えてくる所」が画面のどこにあるかを数えて、いちばん多い 180px の窓を候補にする
                dens = np.zeros((H, W))
                for n in names:
                    t = tex[n]; Sp = await where(n, t["pts"], vals); v = visible(vis[n], Sp) & ~t["rest"]
                    x = np.clip(np.round(Sp[v, 0]).astype(int), 0, W - 1); y = np.clip(np.round(Sp[v, 1]).astype(int), 0, H - 1)
                    np.add.at(dens, (y, x), 1)
                win = ndi.uniform_filter(dens, 180, mode="constant") * 180 * 180
                for _ in range(2):          # 1 つの姿から 2 か所まで
                    cy, cx = np.unravel_index(np.argmax(win), win.shape)
                    if win[cy, cx] < 40: break
                    x0 = int(np.clip(cx - 90, 0, W - 180)); y0 = int(np.clip(cy - 90, 0, H - 180))
                    windows.append((float(win[cy, cx]), pname, vals, (x0, y0, x0 + 180, y0 + 180), full))
                    win[max(0, cy - 180):cy + 180, max(0, cx - 180):cx + 180] = 0
            new = holes(full) & ~await moved_holes(vals)
            # 見えている切り口(部品の絵の、線の無い縁)の点が、画面のどこにあるか。そこに接していない穴は、線のある縁だけに囲まれた自然なすき間
            cutmask = np.zeros((H, W), bool)
            for n in names:
                t = tex[n]
                if not len(t["cutpts"]): continue
                Sc = await where(n, t["cutpts"], vals); vc = visible(vis[n], Sc)
                x = np.clip(np.round(Sc[vc, 0]).astype(int), 0, W - 1); y = np.clip(np.round(Sc[vc, 1]).astype(int), 0, H - 1)
                cutmask[y, x] = True
            cutmask = ndi.binary_dilation(cutmask, iterations=5)
            lab, k = ndi.label(new)
            if k:
                touch = ndi.maximum(cutmask, lab, range(1, k + 1))
                nat = np.isin(lab, [i + 1 for i in range(k) if not touch[i]])
                natural_rows.append((pname, int(nat.sum()))) if nat.sum() >= 12 else None
                new = new & ~nat
                lab, k = ndi.label(new)
            sizes = ndi.sum(new, lab, range(1, k + 1)) if k else []
            objs = ndi.find_objects(lab)
            big = [(int(s), objs[i]) for i, s in enumerate(sizes) if s >= 12]
            if big and JUDGE:
                # 透けの画素が、いちばん下の部品の絵のどこに当たるか: 絵の上の格子の点が画面のどこへ行くかを聞いて、逆に引く
                from scipy.interpolate import LinearNDInterpolator
                m0 = tex[names[0]]["m"]
                gx, gy = np.meshgrid(np.arange(0, m0["w"], 6), np.arange(0, m0["h"], 6)); G = np.stack([gx.ravel(), gy.ravel()], 1).astype(float)
                Sg = await where(names[0], G, vals)
                keep = np.zeros(new.shape, bool)
                for i, sz in enumerate(sizes):
                    if sz >= 12: keep |= lab == i + 1
                hy_, hx_ = np.nonzero(keep)
                T = LinearNDInterpolator(Sg, G)(np.stack([hx_, hy_], 1).astype(float))
                for u, v in T[~np.isnan(T[:, 0])]: hole_tex.add((int(round(u)), int(round(v))))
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
    if a.crops:
        cd = Path(a.crops); cd.mkdir(parents=True, exist_ok=True)
        picked = []
        for w in sorted(windows, key=lambda w: -w[0]):
            # 同じ場所(箱の真ん中が 90px より近い)で、首・体の向きが同じ側の物は 1 枚だけ
            if any(abs(w[3][0] - q[3][0]) < 90 and abs(w[3][1] - q[3][1]) < 90 for q in picked): continue
            picked.append(w)
            if len(picked) >= a.max: break
        index = {}
        for i, (score, pname, vals, (x0, y0, x1, y1), full) in enumerate(picked, 1):
            al = full[:, :, 3:4] / 255.0; img = (full[:, :, :3] * al + 255 * (1 - al)).clip(0, 255).astype("uint8")
            Image.fromarray(img[y0:y1, x0:x1]).resize((720, 720), Image.LANCZOS).save(cd / f"c{i}.png")
            index[f"c{i}"] = {"pose": pname, "values": vals, "box": [x0, y0, x1, y1], "revealed": int(score)}
        (cd / "index.json").write_text(json.dumps(index, ensure_ascii=False, indent=1))
        print(f"目で見る係に渡す切り抜き: {cd}/c1.png 〜 c{len(picked)}.png(どの姿のどこかは index.json。係には c*.png だけを見せる)\n")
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
    print("\n透け(絵の輪郭の中の、絵の無い穴のうち、見えている切り口に接している物。正面からある穴が動いた先のまわり 10px は数えない。12 画素より大きい物):" + ("" if hole_rows else " なし"))
    for r in hole_rows: print(f"- {r[0]}: {r[1]} 画素・{r[2]} か所・いちばん大きい所 {r[3]}")
    if natural_rows:
        w = max(natural_rows, key=lambda r: r[1])
        print(f"自然なすき間(線のある縁だけに囲まれた穴。髪の束の間などが、動かすと見える。欠けではない): {len(natural_rows)} の姿で出る・いちばん多い姿 {w[0]}({w[1]} 画素)")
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
    if JUDGE and a.json:
        rep = {"model": a.model, "holeLayer": names[0], "holeTex": sorted(hole_tex), "layers": {}}
        for n in names:
            t = tex[n]; k = t["cutkind"]
            rep["layers"][n] = {"file": t["m"]["file"], "role": rig["layers"][n]["role"], "restVisible": float(t["rest"].mean()),
                                "cut": [[int(x), int(y), int(kk), round(float(nx), 3), round(float(ny), 3)] for (x, y), kk, (nx, ny) in zip(t["cutpts"], k, t["cutn"]) if kk >= 1]}
        Path(a.json).write_text(json.dumps(rep, ensure_ascii=False))
        print(f"\n書いた: {a.json}(切り口の点 {sum(1 for v in rep['layers'].values() for c in v['cut'] if c[2] >= 2)} 個・透けの点 {len(hole_tex)} 個 → {names[0]})")
    if out: print(f"\n絵: {out}/reveal_<部品>.png(元の色 = 正面で見えている・赤 = 動かすと見える・薄い色 = どの姿でも隠れたまま・青 = 見えてくる切り口)、hole_<姿>.png(マゼンタ = 透け)")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["map", "judge"])
    ap.add_argument("--model", default=kf_model.NAME)
    ap.add_argument("--out")
    ap.add_argument("--hide")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--json")
    ap.add_argument("--crops")
    ap.add_argument("--max", type=int, default=12)
    ap.add_argument("--rev", help="その版のパペットで測る(省くと作業ツリー。部品の絵は作業ツリーの物を読む)")
    a = ap.parse_args()
    asyncio.run(cmd_map(a))


if __name__ == "__main__":
    main()
