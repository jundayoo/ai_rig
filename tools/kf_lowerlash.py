#!/usr/bin/env python3
"""下まつ毛(下まぶたの線と毛先)を、元の 1 枚絵からパーツに起こす道具(F34。じゅん「いつのまにかしたまつ毛が無くなってるけど最初から？w」)。

パーツ分け(目を描き直してもらった時)で、元の絵にあった下まぶたの細い茶色の線と毛先が落ちていた。パーツの目は元の絵と形が少し違うので、
切り抜いてそのまま置くのではなく、「下まぶたの縁に沿った座標」(横 = 目の開きの幅の中の割合、縦 = 縁からの距離)で元の絵から写す。生成 AI は使わない。

  make:  元の絵(keyforms.src.json の refs.original。無ければ refs.front)から下まつ毛を 1 本ずつの線に読み、ai4 の R 倍の細かさで layers/eyelash_lower.png に描いて model.json の層を書く
  check: 元の絵と、パーツを重ねた絵で、下まぶたの縁の下の帯にある暗い線(肌より暗い・白目でも黒目でもない画素)を数えて比べる。
         決まり: 帯の中の線の画素の数が、元の絵の lowerLash.keep(0.7)〜 over(1.4)倍(外れ = 終了コード 1)。--out で 元の絵 / 層なし / パーツ の拡大

使い方(ai_rig の中で): uv run -q --with websockets --with pillow --with numpy --with scipy python tools/kf_lowerlash.py make|check [--out 絵.png]
"""
import argparse, json, sys
from pathlib import Path
import kf_model

import numpy as np
from PIL import Image
from scipy import ndimage as ndi

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import kf_detect as kd

MODEL = kf_model.DIR
NAME = "eyelash_lower"
Z = 4          # 元の絵を ai4 の座標の何倍で読むか
BAND = 7       # 縁の下、何 px(ai4)までを下まつ毛として見るか
UP = 1.5       # 縁の上、何 px まで見るか(線は縁の上に半分乗っている)


def _cfg():
    src = json.loads((MODEL / "keyforms.src.json").read_text()); model = json.loads((MODEL / "model.json").read_text()); rig = json.loads((MODEL / "rig.json").read_text())
    return src, model, rig


def _orig(src, z=Z):
    R = src["refs"]; m = R["map"]; f = R.get("original", R["front"])
    return kd.load_ref(ROOT / f, [m[0] * z, m[1] * z, m[2] * z, m[3] * z], size=960 * z).astype(float), kd.load_ref(ROOT / f, m)


def _parts(model, names, z=1):
    cv = Image.new("RGBA", (960, 960), (255, 255, 255, 255))
    for n in names:
        l = next((x for x in model["layers"] if x["name"] == n), None)
        if l:
            im = Image.open(MODEL / l["file"]).convert("RGBA")
            if im.size != (l["w"], l["h"]): im = im.resize((l["w"], l["h"]), Image.LANCZOS)   # 細かく持っている層(下まつ毛)は層の大きさに縮めて置く
            cv.alpha_composite(im, (l["x"], l["y"]))
    im = cv.convert("RGB")
    return np.asarray(im.resize((960 * z, 960 * z), Image.BICUBIC) if z != 1 else im).astype(float)


def _opening(a960, z, big):
    """目の開いている所(白目 + 黒目)を、z 倍の絵で。返り値 {L, R}: マスク(z 倍)"""
    import kf_tool
    d = kd.detect(a960.astype(np.uint8)); d["_img"] = a960.astype(np.uint8); out = {}
    for s in "LR":
        m = kf_tool._opening_ref(d, s)
        if z == 1: out[s] = m; continue
        # z 倍では、960 の開きを少し広げた中で、色で拾い直す(白目・白目の影・黒目)
        near = np.asarray(Image.fromarray(ndi.binary_dilation(m, iterations=2)).resize((960 * z, 960 * z), Image.NEAREST))
        r, g, b = big[..., 0], big[..., 1], big[..., 2]; mx, mn = big.max(-1), big.min(-1)
        ok = ((b > 110) & (b - r > 50)) | ((mn > 150) & (mx - mn < 45) & (r - b < 15)) | ((b - r > 25) & (mx < 140))
        mm = ndi.binary_fill_holes(ndi.binary_closing(ndi.binary_opening(near & ok, np.ones((3, 3))), np.ones((9, 9))))
        lab, n = ndi.label(mm); out[s] = lab == (int(np.argmax(ndi.sum(mm, lab, range(1, n + 1)))) + 1)
    return out


def _lower(mask, sm):
    """下まぶたの縁: 列ごとのいちばん下 + 1(なめらかにした小数)。x0, x1(列の範囲), y(x0 からの配列)"""
    xs = np.nonzero(mask.any(0))[0]; x0, x1 = int(xs.min()), int(xs.max()) + 1
    y = np.array([np.nonzero(mask[:, x])[0].max() + 1 for x in range(x0, x1)], float)
    return x0, x1, ndi.gaussian_filter1d(ndi.median_filter(y, 5, mode="nearest"), sm, mode="nearest")


def _linemap(img, mask, z):
    """下まぶたの縁のまわりの「線の濃さ」(0〜1)と線の色。肌(縁の下の帯のさらに下)と比べて暗い・赤茶の所。白目・黒目・青は入れない"""
    x0, x1, yl = _lower(mask, 1.5 * z); H, W = img.shape[:2]
    lum = img @ [0.3, 0.59, 0.11]; a = np.zeros((H, W)); r, g, b = img[..., 0], img[..., 1], img[..., 2]
    blue = (b - r > 20); band = np.zeros((H, W), bool); skin = np.zeros(W)
    for i, x in enumerate(range(x0, x1)):
        y = yl[i]; lo, hi = int(round(y - UP * z)), int(round(y + BAND * z)); band[lo:hi, x] = True
        skin[x] = np.percentile(lum[int(y + 3 * z):int(y + (BAND + 4) * z), x], 80)     # 縁の下の明るい肌
    skin[x0:x1] = ndi.median_filter(skin[x0:x1], 9 * z, mode="nearest")
    S = skin[None, :]
    dark = np.clip((S - lum) / 70.0, 0, 1)                    # 肌より 70 暗い = 1
    sat = np.clip(((r - g) - 45) / 60.0, 0, 1)               # 赤茶(肌は r − g が 30 前後、線は 90 以上)
    a = np.maximum(dark, np.minimum(sat, np.clip((S - lum) / 25.0, 0, 1))) * band * ~blue
    # 白目の灰色の影・白い所は線ではない
    a *= ~((img.min(-1) > 150) & (img.max(-1) - img.min(-1) < 40))
    a *= ~mask | (ndi.distance_transform_edt(mask) <= UP * z)
    return (x0, x1, yl), a


def extract(src):
    """元の絵から、目ごとの (縁, 線の濃さ, 絵)。z 倍の座標"""
    big, a960 = _orig(src); op = _opening(a960, Z, big); out = {}
    for s in "LR":
        curve, a = _linemap(big, op[s], Z); out[s] = (curve, a)
    return big, out, op


def _soft(a):
    return np.clip((a - 0.2) / 0.6, 0, 1)


def _target(model, rig):
    """パーツの白目の層から、目ごとの下まぶたの縁(z 倍の座標)"""
    l = next(x for x in model["layers"] if x["name"] == "eyewhite"); im = np.asarray(Image.open(MODEL / l["file"]).convert("RGBA"))[..., 3]
    full = np.zeros((960, 960), np.uint8); full[l["y"]:l["y"] + im.shape[0], l["x"]:l["x"] + im.shape[1]] = im
    big = np.asarray(Image.fromarray(full).resize((960 * Z, 960 * Z), Image.BICUBIC)) > 128; sp = rig["eyes"]["sideSplitX"] * Z; out = {}
    for s in "LR":
        m = big.copy()
        if s == "L": m[:, sp:] = False
        else: m[:, :sp] = False
        out[s] = _lower(m, 1.5 * Z)
    return out


R = 8          # 下まつ毛の層の細かさ(ai4 の何倍の画素で持つか。見る画面は 3 倍ズーム × 画面の倍率 2 で ai4 の 6 倍まで大きくなる)
SS = 3         # 描く時の、1 画素の中の細かさ(縁をなめらかに)
OVER = 3       # 下まぶたの線を、パーツにもうある線へ何 px(ai4)重ねて終えるか
PRONG = False  # 線から枝分かれして出る毛先も描くか(片目でしか読めなかったので描かない = 左右をそろえる。線の端のとがりが、その毛先の位置)
ZOOM = 3.86    # 見る画面のいちばん大きい時の倍率(ai4 の何倍か。index.html の 3 倍ズーム × 画面の高さ 1234px ÷ 960)


def _pca(P, w=None):
    c = np.average(P, 0, weights=w); Q = P - c; ev, evec = np.linalg.eigh(np.cov(Q.T, aweights=w)); ax = evec[:, 1]
    return c, ax, np.array([-ax[1], ax[0]])


def strokes(src):
    """元の絵の下まつ毛を、1 本ずつの線(ストローク)に読む。返り値 {L, R}: [{kind: line | tick, pts: 中心線の点(z 倍の座標), w: 点ごとの太さ, color}]、縁の情報
    - 縁の下の帯の「線の濃さ」をかたまりに分ける。目尻の側 15% のかたまり(上まつ毛の尾)は上まつ毛の層にあるので読まない
    - 長いかたまり(下まぶたの線)は、中心線を 2 次の曲線で当てる。線から外へ出ている所が毛先で、線と別に 1 本ずつ読む
    - 太さは元の絵で測った値(線 = 真ん中あたりの中央値、毛先 = 根元の太さ)。線は両端、毛先は先へ向かって 0 までとがらせる"""
    big, ex, _ = extract(src); out = {}
    for s in "LR":
        (x0, x1, yl), a = ex[s]; a = _soft(a); lab, n = ndi.label(a > 0.4); S = []; xsr = np.arange(x0, x1)
        skin = lambda x: np.percentile(big[int(np.interp(x, xsr, yl) + 3 * Z):int(np.interp(x, xsr, yl) + (BAND + 4) * Z), int(x)], 80, axis=0)
        def color(m):
            ys, xs = np.nonzero(m); c = big[ys, xs]; l = c @ [0.3, 0.59, 0.11]
            return c[l <= np.percentile(l, 25)].mean(0)   # 線の芯(いちばん暗い 1/4 = 肌がほとんど混ざっていない所)の色
        def tick(m, toward=None):
            ys, xs = np.nonzero(m); P = np.stack([xs, ys], 1).astype(float); c, ax, _ = _pca(P, a[ys, xs]); t = (P - c) @ ax
            e0, e1 = c + ax * t.min(), c + ax * t.max()
            out0 = e0[0] < e1[0] if s == "L" else e0[0] > e1[0]
            base, tip = (e1, e0) if out0 else (e0, e1)                        # 毛先は目尻の側へ向かってとがる(根元 = 目頭の側)
            L = np.hypot(*(tip - base)); wb = min(2.0 * a[ys, xs].sum() / max(L, 1), 0.5 * L)  # とがった三角の面積 = 根元の太さ × 長さ ÷ 2(太くても長さの半分まで)
            if toward is not None: base = toward(base, tip)
            return {"kind": "tick", "pts": np.array([base, tip]), "w": np.array([wb, 0.0]), "color": color(m)}
        for i in range(1, n + 1):
            m = lab == i; ys, xs = np.nonzero(m); area = a[m].sum() / Z / Z; f = (xs.mean() - x0) / (x1 - x0); fo = f if s == "L" else 1 - f
            if area < 0.5 or fo < 0.15: continue
            P = np.stack([xs, ys], 1).astype(float); c, ax, nr = _pca(P, a[ys, xs]); t, u = (P - c) @ ax, (P - c) @ nr
            if t.max() - t.min() < 8 * Z:
                S.append(tick(m)); continue
            # 長い線: 中心線を 2 次で当て、外れた画素を落としながら 3 回当て直す
            keep = np.ones(len(t), bool)
            for _ in range(3):
                co = np.polyfit(t[keep], u[keep], 2, w=a[ys, xs][keep]); res = u - np.polyval(co, t); keep = np.abs(res) < 0.9 * Z
            on = np.abs(res) < 1.1 * Z; tt = np.arange(t[on].min(), t[on].max() + 1e-6, 1.0)
            # 太さ: 線の上の画素の濃さを、線に沿った 1px ごとに足した量。真ん中 60% の中央値
            mass = np.array([a[ys, xs][on & (np.abs(t - v) < 0.5)].sum() for v in tt]); mid = mass[int(len(tt) * 0.2):int(len(tt) * 0.8)]; w0 = float(np.median(mid))
            q = (tt - tt[0]) / (tt[-1] - tt[0]); taper = np.clip(np.minimum(q, 1 - q) / 0.3, 0, 1) ** 0.8          # 両端 30% で 0 までとがらせる
            pts = c + np.outer(tt, ax) + np.outer(np.polyval(co, tt), nr)
            cb = big[ys, xs][(a[ys, xs] > 0.85) & (big[ys, xs][:, 0] - big[ys, xs][:, 2] > 20)]      # 線の芯のうち、茶色の所(黒目の縁の紺は入れない)
            S.append({"kind": "line", "pts": pts, "w": w0 * taper, "color": np.median(cb, 0) if len(cb) else color(m), "co": co})
            # 線から外へ出ている所 = 毛先。根元は線の中心線まで延ばす
            off = np.zeros(a.shape, bool); off[ys[~on], xs[~on]] = True; l2, n2 = ndi.label(off)
            lc = S[-1]["color"]
            def to_line(base, tip, pts=pts):                                    # 根元を、線の中心線のいちばん近い点へ(2.5px より遠ければそのまま)
                d = np.hypot(*(pts - base).T); return pts[int(np.argmin(d))] if d.min() < 2.5 * Z else base
            for k in range(1, n2 + 1):
                mk = l2 == k
                if PRONG and a[mk].sum() / Z / Z >= 0.25: S.append({**tick(mk, to_line), "color": lc, "onLine": True})   # 線から出る毛先は線と同じ色
        out[s] = (S, (x0, x1, yl))
    return out


def _draw(strk, H, W):
    """ストロークを R 倍の絵に描く(中心線からの距離と、点ごとの太さ。縁は SS 倍で数えてなめらかに)。返り値: 濃さ(0〜1)と色"""
    A = np.zeros((H, W)); C = np.zeros((H, W, 3))
    for st in strk:
        P, w = st["pts"], st["w"]; seg = np.r_[0, np.cumsum(np.hypot(*np.diff(P, axis=0).T))]; q = np.arange(0, seg[-1] + 1e-6, 0.2)
        px, py, pr = np.interp(q, seg, P[:, 0]), np.interp(q, seg, P[:, 1]), np.interp(q, seg, w) / 2
        x0, x1, y0, y1 = int(px.min() - pr.max() - 2), int(px.max() + pr.max() + 3), int(py.min() - pr.max() - 2), int(py.max() + pr.max() + 3)
        yy, xx = np.mgrid[y0 * SS:y1 * SS, x0 * SS:x1 * SS]; gx, gy = (xx + 0.5) / SS, (yy + 0.5) / SS
        d = np.full(gx.shape, 1e9)
        for i in range(len(q)): d = np.minimum(d, np.hypot(gx - px[i], gy - py[i]) - pr[i])
        cov = (d <= 0).reshape(y1 - y0, SS, x1 - x0, SS).mean((1, 3))
        old = A[y0:y1, x0:x1]; mix = cov * (1 - old)
        C[y0:y1, x0:x1] = (C[y0:y1, x0:x1] * old[..., None] + st["color"] * mix[..., None]) / np.maximum(old + mix, 1e-6)[..., None]; A[y0:y1, x0:x1] = old + mix
    return A, C


def make(args):
    src, model, rig = _cfg(); st = strokes(src); tg = _target(model, rig); f = R / Z; allS = []
    base = ["face", "eyewhite", "irides", "eyelash"]; pb = _parts(model, base, Z); opp = _opening(_parts(model, base), Z, pb)
    exist = {s: ndi.maximum_filter(_soft(_linemap(pb, opp[s], Z)[1]), 2 * Z + 1) for s in "LR"}
    for s in "LR":
        S, (x0, x1, yl) = st[s]; X0, X1, YL = tg[s]; k = (x1 - x0) / (X1 - X0); xsr, xtr = np.arange(x0, x1), np.arange(X0, X1)
        def to_t(p):                                             # 元の絵の点 → パーツの点(縁に沿った座標で。z 倍)
            fr = (p[:, 0] - x0) / (x1 - x0); X = X0 + fr * (X1 - X0)
            return np.stack([X, np.interp(X, xtr, YL) + (p[:, 1] - np.interp(p[:, 0], xsr, yl)) / k], 1)
        for q in S:
            P = to_t(q["pts"])
            w = q["w"] / k
            if q["kind"] == "line":                              # 写した中心線を、もう一度 2 次の曲線に当ててなめらかに
                c, ax, nr = _pca(P); t, u = (P - c) @ ax, (P - c) @ nr; P = c + np.outer(t, ax) + np.outer(np.polyval(np.polyfit(t, u, 2), t), nr)
                # パーツにもう線がある所(黒目の下の縁の暗い線)には重ねない: 目尻の側から見て、もうある線に入った所の OVER px 先でとがらせて終える
                e = ndi.map_coordinates(exist[s], [P[:, 1], P[:, 0]], order=1) > 0.5; idx = np.arange(len(P)) if (P[0, 0] < P[-1, 0]) == (s == "L") else np.arange(len(P))[::-1]
                run = 0; cut = len(idx)
                for j, i_ in enumerate(idx):
                    run = run + 1 if e[i_] else 0
                    if run >= 2 * Z: cut = min(len(idx), j - run + 1 + int(OVER * Z)); break
                keep = np.sort(idx[:cut]); P = P[keep]
                if len(P) < 3 * Z: continue
                qq = np.linspace(0, 1, len(P)); w = np.median(w[w > 0.6 * w.max()]) * np.clip(np.minimum(qq, 1 - qq) / 0.3, 0, 1) ** 0.8
            allS.append({"kind": q["kind"], "pts": P * f, "w": w * f, "color": q["color"], "eye": s, "onLine": q.get("onLine")})
    free = [q for q in allS if q["kind"] == "tick" and not q.get("onLine")]
    if free:
        tc = np.mean([q["color"] for q in free], 0)                 # 離れた毛先の色は 1 色にそろえる(1 本ずつは画素が少なく、肌の混ざり方で色がばらつく)
        for q in free: q["color"] = tc
    pts = np.vstack([q["pts"] for q in allS]); pad = 2 * R
    bx = [int(np.floor((pts[:, 0].min() - pad) / R)), int(np.floor((pts[:, 1].min() - pad) / R)), int(np.ceil((pts[:, 0].max() + pad) / R)), int(np.ceil((pts[:, 1].max() + pad) / R))]
    for q in allS: q["pts"] = q["pts"] - [bx[0] * R, bx[1] * R]
    A, C = _draw(allS, (bx[3] - bx[1]) * R, (bx[2] - bx[0]) * R)
    Image.fromarray(np.dstack([C, A * 255]).round().astype(np.uint8), "RGBA").save(MODEL / f"layers/{NAME}.png")
    L = {"name": NAME, "file": f"layers/{NAME}.png", "x": bx[0], "y": bx[1], "w": bx[2] - bx[0], "h": bx[3] - bx[1], "visible": True, "opacity": 1.0}
    layers = [x for x in model["layers"] if x["name"] != NAME]; i = next(i for i, x in enumerate(layers) if x["name"] == "eyelash"); layers.insert(i, L); model["layers"] = layers
    txt = (MODEL / "model.json").read_text(); (MODEL / "model.json").write_text(json.dumps(model, ensure_ascii=False, indent=1 if txt.startswith("{\n \"") else 2) + ("\n" if txt.endswith("\n") else ""))
    print(f"書いた: layers/{NAME}.png {L['w'] * R}×{L['h'] * R} 画素(ai4 の {R} 倍。層の大きさ {L['w']}×{L['h']} @ ({L['x']}, {L['y']}))・model.json(eyelash の下)\n")
    print("| 目 | 種類 | 長さ px(ai4) | 太さ px(ai4。いちばん太い所) | 色 |\n|---|---|---|---|---|")
    for q in allS:
        ln = np.hypot(*np.diff(q["pts"], axis=0).T).sum() / R
        print(f"| {'画面左' if q['eye'] == 'L' else '画面右'} | {'下まぶたの線' if q['kind'] == 'line' else '毛先'} | {ln:.1f} | {q['w'].max() / R:.2f} | {tuple(int(v) for v in q['color'])} |")


def coverage(img960, big):
    """目ごとの、下まぶたの縁の下の帯に暗い線がある列の割合と、線の画素の数(z 倍の絵で数えて ai4 の px² に直す)"""
    op = _opening(img960, Z, big); out = {}
    for s in "LR":
        (x0, x1, yl), a = _linemap(big, op[s], Z); a = _soft(a) > 0.5
        # 目尻の側 30% は上まつ毛の尾が下りてくる所なので数えない(下まつ毛が無くても線がある)。目頭の端 5% も縁が立っているので外す
        w = x1 - x0; c0, c1 = (x0 + int(0.3 * w), x0 + int(0.95 * w)) if s == "L" else (x0 + int(0.05 * w), x0 + int(0.7 * w))
        out[s] = (float(a[:, c0:c1].any(0).mean()), float(a[:, c0:c1].sum()) / Z / Z, (x0, x1, yl), a)
    return out


def quality(path, density, scale, split):
    """層の絵を、見る画面の大きさ(ai4 の scale 倍)にした時の粗さ。density = 絵の細かさ(ai4 の何倍の画素か)。目ごと(split = 層の中の左右の分け目 px)に:
    かけらの数(濃さ 0.25 以上のかたまり)・にじみ(濃さ 0.1〜0.9 の半端な画素 ÷ 濃さ 0.1 以上の画素)・いちばん濃い所の中央値・
    形のへこみ(1 − かたまりの面積 ÷ それを包む凸の形の面積。参考。枝分かれした線でも大きくなる)・いちばん長いかたまりの太さのガタガタ(線に沿った太さの、5px の平均からの外れ ÷ 平均の太さ)"""
    from scipy.spatial import ConvexHull
    im = Image.open(path).convert("RGBA"); w, h = im.size
    a = np.asarray(im.resize((max(1, round(w / density * scale)), max(1, round(h / density * scale))), Image.BILINEAR if density < scale else Image.LANCZOS))[..., 3] / 255.0
    sp = int(split / density * scale); out = {}
    for s, m in (("L", a[:, :sp]), ("R", a[:, sp:])):
        lab, n = ndi.label(m > 0.25); peaks, dents, best = [], [], None
        for i in range(1, n + 1):
            c = lab == i; ys, xs = np.nonzero(c); peaks.append(m[c].max())
            P = np.stack([xs, ys], 1).astype(float)
            if len(P) >= 6 and np.ptp(P[:, 0]) > 1 and np.ptp(P[:, 1]) > 1:
                corners = np.vstack([P + d for d in ((-.5, -.5), (.5, -.5), (-.5, .5), (.5, .5))]); dents.append(1 - len(P) / ConvexHull(corners).volume)
            if best is None or len(P) > len(best[0]):
                ys2, xs2 = np.nonzero(ndi.binary_dilation(c, iterations=3) & (m > 0.02)); best = (P, np.stack([xs2, ys2], 1).astype(float), m[ys2, xs2])
        cv = 0.0
        if best is not None and len(best[0]) > 20:
            ctr, ax, nr = _pca(best[0]); t = (best[1] - ctr) @ ax; bins = np.arange(np.floor(t.min()), np.ceil(t.max()) + 1); wd = np.histogram(t, bins, weights=best[2])[0]   # 線に沿った 1px ごとの濃さの合計 = 太さ
            sm = ndi.uniform_filter1d(wd, 5, mode="nearest"); cv = float(np.sqrt(np.mean((wd - sm)[2:-2] ** 2)) / max(wd.mean(), 1e-6))   # 5px の平均からの外れ = 細かいガタガタ
        out[s] = dict(pieces=n, blur=float(((m > 0.1) & (m < 0.9)).sum() / max((m > 0.1).sum(), 1)), peak=float(np.median(peaks)) if peaks else 0.0, dent=float(np.max(dents)) if dents else 0.0, wcv=cv)
    return out


def check(args):
    src, model, rig = _cfg(); Q = {"keep": 0.7, "over": 1.4, "blur": 0.7, "peak": 0.95, "wcv": 0.1, **src.get("lowerLash", {})}
    big, a960 = _orig(src); co = coverage(a960, big)
    names = ["face", "eyewhite", "irides", NAME, "eyelash"]; res = {"元の絵": (co, big)}
    for tag, ns in (("パーツ(下まつ毛の層なし)", [n for n in names if n != NAME]), ("パーツ", names)):
        p960 = _parts(model, ns); pb = _parts(model, ns, Z); res[tag] = (coverage(p960, pb), pb)
    print("下まぶたの縁の下の帯(縁の上 1.5px 〜 下 7px)にある暗い線(肌より暗い・赤茶。白目・黒目は入れない)。画面左の目 / 画面右の目\n")
    print("(目尻の側 30% と目頭の端 5% は数えない)\n\n| | 線のある列の割合 | 線の画素 px² |\n|---|---|---|")
    for tag, (c, _) in res.items(): print(f"| {tag} | {c['L'][0]:.2f} / {c['R'][0]:.2f} | {c['L'][1]:.0f} / {c['R'][1]:.0f} |")
    o, p = res["元の絵"][0], res["パーツ"][0]; bad = sum(not (Q["keep"] * o[s][1] <= p[s][1] <= Q["over"] * o[s][1]) for s in "LR")
    print(f"\n決まり(パーツの「線の画素」が元の絵の {Q['keep']} 〜 {Q['over']} 倍)から外れた目 = {bad} 個")
    # 見る画面の最大の大きさ(ZOOM 倍)での粗さ。--old <前の絵> <細かさ> で前の絵も並べる
    L = next(x for x in model["layers"] if x["name"] == NAME); dens = Image.open(MODEL / L["file"]).size[0] / L["w"]; sp = (rig["eyes"]["sideSplitX"] - L["x"]) * dens
    rowsq = ([("前", quality(args.old[0], float(args.old[1]), ZOOM, (rig["eyes"]["sideSplitX"] - float(args.old[2])) * float(args.old[1])))] if args.old else []) + [("今", quality(MODEL / L["file"], dens, ZOOM, sp))]
    print(f"\n下まつ毛の層を、見る画面のいちばん大きい時(ai4 の {ZOOM} 倍 = 3 倍ズーム × 画面の高さ 1234px)の大きさにした時の粗さ。画面左の目 / 画面右の目(層の細かさ: 今 = ai4 の {dens:g} 倍)\n")
    print("| | かけらの数 | にじみ(半端な濃さの画素の割合) | いちばん濃い所(中央値) | 形のへこみ(最大。参考) | 太さのガタガタ |\n|---|---|---|---|---|---|")
    for tag, qv in rowsq:
        print(f"| {tag} | " + " | ".join(" / ".join((f"{qv[s][k]:d}" if k == "pieces" else f"{qv[s][k]:.2f}") for s in "LR") for k in ("pieces", "blur", "peak", "dent", "wcv")) + " |")
    qn = rowsq[-1][1]; want = {e: len({id(x) for x in strokes(src)[e][0] if not x.get("onLine")}) for e in "LR"}
    badq = sum(qn[e]["blur"] > Q["blur"] or qn[e]["peak"] < Q["peak"] or qn[e]["wcv"] > Q["wcv"] or qn[e]["pieces"] > want[e] for e in "LR")
    print(f"\n元の絵から読んだ線の本数(線から出る毛先は線と 1 本に数える): {want['L']} / {want['R']}。かけらの数がこれより多い = 途切れ")
    print(f"決まり(かけらの数が線の本数以下・にじみ {Q['blur']} 以下・いちばん濃い所 {Q['peak']} 以上・太さのガタガタ {Q['wcv']} 以下・層の細かさが {ZOOM / 2:g} 倍以上)から外れた目 = {badq} 個" + ("" if dens >= ZOOM / 2 else "・層の細かさが足りない"))
    bad += badq + (dens < ZOOM / 2)
    if args.out:
        rows = []
        for tag, (c, b) in res.items():
            x0 = min(c["L"][2][0], c["R"][2][0]) - 12 * Z; x1 = max(c["L"][2][1], c["R"][2][1]) + 12 * Z; y1 = int(max(c["L"][2][2].max(), c["R"][2][2].max())) + 10 * Z
            rows.append(Image.fromarray(b[y1 - 70 * Z:y1, x0:x1].astype(np.uint8)).resize((1040, int(1040 * 70 * Z / (x1 - x0))), Image.LANCZOS))
        sh = Image.new("RGB", (1040, sum(r.height for r in rows) + 4 * (len(rows) - 1)), (30, 30, 30)); y = 0
        for r in rows: sh.paste(r, (0, y)); y += r.height + 4
        sh.save(args.out); print("書いた:", args.out)
    if bad: sys.exit(1)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("cmd", choices=["make", "check"]); ap.add_argument("--out"); ap.add_argument("--old", nargs=3, metavar=("絵", "細かさ", "層の左の x"), help="check: 前の層の絵も粗さの表に並べる")
    a = ap.parse_args(); {"make": make, "check": check}[a.cmd](a)
