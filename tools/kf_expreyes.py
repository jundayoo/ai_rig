#!/usr/bin/env python3
"""表情の目の絵(眉・まつ毛・白目・黒目が 1 枚)を、黒目が動く作りに分ける道具(F47。じゅん「色んな表情の目があるけどまだデフォーマしてないよね」)。

考え方: 表情ごとに黒目を描き分けない。ふつうの顔の黒目 3 層(虹彩・瞳孔・ハイライト)を、表情の目の中でもそのまま使う
(目線・瞳孔の大きさ・ハイライトのゆれ・奥行きが、表情の時にも同じ設定で効く)。生成 AI は使わない。
  表情の絵 A(元は layers/A.orig.png に取っておく。最初の make で A.png から写す)を 2 枚に分ける:
    A_w = 白目だけ(黒目のあった所は、まわりの白目の色から埋める)。黒目はこの絵の濃さで切り抜く。層の順は eyewhite のすぐ上(黒目より下)
    A   = 目の開いている所(白目 + 黒目)を透明にした、まつ毛・まぶた・眉(黒目より上のまま)
  ふつうの黒目(layers/irides.orig.png)を A の黒目に重ねて、差がいちばん小さくなる 位置と大きさ [dx, dy, sx, sy] を探す(片目ずつ)
  → rig.json の exprEyes.<表情> = { art, white, iris: [[画面左の目], [画面右の目]] }

  make [表情…]: 絵を書く + model.json・keyforms.src.json・cubism.json・rig.json に足す(何度流しても同じ結果)
  check [表情…]: (1) 分けた物を正面で重ねた絵と元の絵の画素差(目の開いている所 / その外)(2) まつ毛・まぶたの絵に残った青い縁(黒目が動いた時に見える)
                 (3) 黒目の合わせ [dx, dy, sx, sy] と、合わせた後の差。外れ = 終了コード 1
  sheet --out 絵.png: 元の絵 / 分けて重ねた絵 / 白目だけ / まつ毛・まぶただけ / 黒目を右下へ動かした絵 を並べる

使い方(ai_rig の中で): uv run -q --with pillow --with numpy --with scipy python tools/kf_expreyes.py make|check|sheet [表情…] [--out 絵.png]
"""
import argparse, json, re, shutil, sys
from pathlib import Path
import kf_model

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy import ndimage as ndi
from scipy import sparse
from scipy.optimize import minimize
from scipy.sparse.linalg import spsolve

MODEL = kf_model.DIR
IRIS_LAYERS = ["irides", "irides_pupil", "irides_hl"]
BLUE_DIFF = 12     # 黒目の色: 青 − 赤 がこれより上(縁の濃い紺も入る。まつ毛の茶・黒は 青 ≦ 赤)
BLUE_SAT = 0.25    # 黒目の色: 鮮やかさ(0〜1)がこれより上(白目の影の薄い紫は入らない)
WHITE_SAT = 0.16   # 白目の色: 鮮やかさがこれより下
WHITE_VAL = 125    # 白目の色: 明るさ(R G B のいちばん大きい値)がこれより上
WHITE_WARM = 12    # 白目の色: 赤 − 青 がこれより下(明るい肌は赤が強い)
BAND = 2.2         # 目の開いている所の縁から、この px までを「縁」として見る
GROW = 3           # 白目の絵を、目の開いている所から何 px 広げるか(まつ毛・まぶたの下に敷く)
OVER = 0.05        # 線の無い縁から、黒目をどこまではみ出させるか(黒目の半径に対する比)
SEL = 1.3          # 縁の画素のうち、青を抜いて半透明にするのは、目の開いている所からこの px まで
DEBUG = False
EDGE = 1.2         # 白目の絵の縁を、何 px でなだらかに消すか
LINE_DARK = 120    # 目の縁のすぐ外の明るさがこれより下 = まつ毛・まぶたの線がある(黒目がもぐっても切り口が見えない)
TOP_DARK = 110     # 上まつ毛の線より上にある、明るさがこれより下の画素は、黒目ではなくまつ毛の側
VERT = 0.4         # 白目を埋める時の縦の続きの強さ(横 = 1。上まぶたの影の帯が横に続く)
Q = {"outside": 2.0, "fringe": 0, "far": 0.5}   # 合格の線: 目の外の平均の差・まつ毛の側に残った青い画素・目から 8px より遠い所のいちばん大きい差(= 触っていない)


def _cfg():
    return json.loads((MODEL / "model.json").read_text()), json.loads((MODEL / "rig.json").read_text())


def _layer(model, name):
    return next(l for l in model["layers"] if l["name"] == name)


def _arts(rig, names):
    """{表情: 目の絵のレイヤー名}。exprMorph の表情のうち、黒目のある絵(make で確かめる)。names があればそれだけ"""
    out = {}
    for n, e in rig["exprMorph"]["exprs"].items():
        if names and n not in names: continue
        art = next((l for l in e["layers"] if not l.endswith("_w")), None)
        if art: out[n] = art
    return out


def _orig(model, art):
    """分ける前の絵(layers/A.orig.png があればそれ、無ければ今の A.png)。.orig は、分けると決まった時に make が写す"""
    L = _layer(model, art); p = MODEL / L["file"]; o = p.with_suffix(".orig.png")
    return np.asarray(Image.open(o if o.exists() else p).convert("RGBA").resize((L["w"], L["h"]))).astype(float), L


def _classes(a):
    r, g, b, al = a[..., 0], a[..., 1], a[..., 2], a[..., 3]; mx = a[..., :3].max(2); mn = a[..., :3].min(2)
    sat = (mx - mn) / np.maximum(mx, 1); op = al > 128
    blue = op & (b - r > BLUE_DIFF) & (b > g * 0.8) & (sat > BLUE_SAT)
    white = op & (sat < WHITE_SAT) & (mx > WHITE_VAL) & (r - b < WHITE_WARM)
    return op, blue, white


def _split(a, split_x):
    """片目ずつ: 黒目 I・目の開いている所 O(白目 + 黒目。穴は埋める)。返り [(I, O), (I, O)](画面左・右)。黒目の無い絵は None"""
    op, blue, white = _classes(a); h, w = op.shape; out = []
    for lo, hi in ((0, split_x), (split_x, w)):
        bl = np.zeros_like(blue); bl[:, lo:hi] = blue[:, lo:hi]
        lab, n = ndi.label(ndi.binary_closing(bl, np.ones((3, 3))))
        if n == 0: return None
        sz = ndi.sum(bl, lab, range(1, n + 1))
        if sz.max() < 150: return None
        I = ndi.binary_fill_holes(lab == int(np.argmax(sz)) + 1)
        cand = np.zeros_like(blue); cand[:, lo:hi] = (white | I)[:, lo:hi]
        lab, n = ndi.label(cand); ids = np.unique(lab[I]); ids = ids[ids > 0]
        O = ndi.binary_fill_holes(ndi.binary_closing(np.isin(lab, ids), np.ones((1, 3))))      # 黒目と白目の間の 1px の縦の線も入れる
        O = _trim_top(a, I, O); I = I & O
        # まつ毛の線で区切られた、すぐ隣(2px 以内)の白目の切れ端も、目の開いている所に入れる(残すと、動いた黒目の上に白い切れ端がかぶる)
        wl, wn = ndi.label(white & ~O & cand); near = np.unique(wl[ndi.binary_dilation(O, iterations=2) & (wl > 0)])
        for k in near:
            if (wl == k).sum() <= 0.3 * O.sum(): O = O | (wl == k)
        out.append((I, O))
    return out


def _trim_top(a, I, O):
    """上まつ毛の下の縁は 1 本の線。黒目の上の暗い紺(まつ毛の影・まつ毛に混ざった青)を黒目と見ると、そこだけ上へ食い込む。
    白目の列の上の端に 2 次式を当て、それより上の暗い画素を、目の開いている所から外す(明るい黒目はそのまま)"""
    xs = np.nonzero(O.any(0))[0]; top = np.array([np.argmax(O[:, x]) for x in xs]); Id = ndi.binary_dilation(I, iterations=2)
    wcol = np.array([not Id[t, x] for x, t in zip(xs, top)])
    if wcol.sum() < 6 or (xs[wcol] < xs[~wcol].min(initial=10 ** 6)).sum() < 2 or (xs[wcol] > xs[~wcol].max(initial=-1)).sum() < 2: return O
    co = np.polyfit(xs[wcol], top[wcol], 2 if wcol.sum() >= 10 else 1)
    for _ in range(2):      # 外れ(目頭・目じりの跳ね)を除いて当て直す
        res = top[wcol] - np.polyval(co, xs[wcol]); keep = np.abs(res) <= max(2.0, 2 * np.std(res))
        if keep.sum() >= 6: co = np.polyfit(xs[wcol][keep], top[wcol][keep], 2 if keep.sum() >= 10 else 1)
    dark = a[..., :3].max(2) < TOP_DARK; O = O.copy(); wx = xs[wcol]
    for x in xs[~wcol]:
        if x < wx.min() or x > wx.max(): continue      # 白目の列の間だけ(外へは延ばさない。目頭・目じりは線が曲がる)
        lim = int(np.floor(np.polyval(co, x) - 1.0))
        if lim > 0: O[:lim, x] &= ~dark[:lim, x]
    lab, n = ndi.label(O)
    if n > 1: sz = ndi.sum(O, lab, range(1, n + 1)); O = lab == int(np.argmax(sz)) + 1
    return O


def _fill(rgb, known, unknown):
    """unknown の画素を、known の色から内側へなめらかに延ばして埋める(横の続きを強く)"""
    out = rgb.copy(); ys, xs = np.nonzero(unknown); n = len(ys); idx = -np.ones(unknown.shape, int); idx[ys, xs] = np.arange(n)
    rows, cols, vals = [], [], []; b = np.zeros((n, 3)); H, W = unknown.shape
    for k, (y, x) in enumerate(zip(ys, xs)):
        tot = 0.0
        for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1), (-1, -1), (-1, 1), (1, -1), (1, 1)):
            yy, xx = y + dy, x + dx
            if not (0 <= yy < H and 0 <= xx < W): continue
            ln = np.hypot(dx, dy); wgt = (VERT + (1 - VERT) * (dx / ln) ** 4) / ln
            if unknown[yy, xx]: rows.append(k); cols.append(idx[yy, xx]); vals.append(-wgt); tot += wgt
            elif known[yy, xx]: b[k] += wgt * rgb[yy, xx]; tot += wgt
        rows.append(k); cols.append(k); vals.append(tot or 1.0)
    M = sparse.csr_matrix((vals, (rows, cols)), shape=(n, n))
    for c in range(3): out[ys, xs, c] = spsolve(M, b[:, c])
    # 分かっている色に 1 つもつながらない島(白目の見えていない目頭など)は、分かっている色の真ん中の値で埋める
    lab, n = ndi.label(unknown, np.ones((3, 3))); touch = np.unique(lab[ndi.binary_dilation(known, np.ones((3, 3))) & unknown])
    lone = unknown & ~np.isin(lab, touch)
    if lone.any() and known.any(): out[lone] = np.median(rgb[known], 0)
    return out


def _parts(a, sides):
    """元の絵 a と片目ごとの (I, O) から、白目の絵 W(RGBA)と、まつ毛・まぶたの絵 V(RGBA)"""
    op, blue, white = _classes(a); rgb = a[..., :3]
    I = sides[0][0] | sides[1][0]; O = sides[0][1] | sides[1][1]
    d_out = ndi.distance_transform_edt(~O)                   # 目の開いている所の外の画素の、縁までの距離
    d_in = ndi.distance_transform_edt(O)
    # 白目の絵: 分かっている白目 = 白目の色で、黒目の縁・目の縁から離れた所。ほかは埋める
    grown = (d_out <= GROW) & (a[..., 3] > 128)
    known = O & white & ~ndi.binary_dilation(I, iterations=3) & (d_in > 2.0)
    if known.sum() < 20: known = O & white & ~ndi.binary_dilation(I, iterations=1)
    Wrgb = _fill(rgb, known, grown & ~known)
    # 濃さ: 目の開いている所 + 外へ 1px は全部、そこから EDGE px でなだらかに 0(黒目を切り抜く縁がぎざぎざにならない。まつ毛の無い目頭でも切り口がなめらか)
    wa = np.where(grown, np.clip((1.0 + EDGE - d_out) / EDGE, 0, 1), 0.0) * 255.0
    # 絵の端の 1px は濃さ 0(実行時は、絵の外を端の画素の続きとして読む。端が濃いと、絵の箱の外まで黒目が切り抜かれずに出る)
    frame = np.ones(O.shape, bool); frame[1:-1, 1:-1] = False; wa[frame] = 0
    Wimg = np.dstack([np.clip(Wrgb, 0, 255), wa]); Wimg[~grown, :3] = 0
    # まつ毛・まぶたの絵: 目の開いている所は透明。縁の画素のうち、黒目の青が混ざった所だけ、青を抜く(色 = 外の色、濃さ = 外の色の割合)
    V = a.copy(); V[O, 3] = 0
    core_I = I & (d_in > 1.0)
    band = ~O & (a[..., 3] > 10) & (d_out <= BAND)
    if core_I.any() and band.any():
        _, (iy, ix) = ndi.distance_transform_edt(~(O & (d_in > 1.0)), return_indices=True)
        pure = (a[..., 3] > 200) & (d_out > BAND) & ~blue
        _, (oy, ox) = ndi.distance_transform_edt(~pure, return_indices=True)
        cin = rgb[iy, ix]; cout = rgb[oy, ox]; dv = cin - cout; den = (dv * dv).sum(2)
        m = np.clip(((rgb - cout) * dv).sum(2) / np.maximum(den, 1), 0, 1)
        sel = band & ~frame & (d_out <= SEL) & core_I[iy, ix] & (m > 0.06) & (den > 40 * 40)      # すぐ隣の画素だけ(それより外まで透かすと、下まぶたの線に黒目の色の欠けができる)
        V[sel, :3] = cout[sel]; V[sel, 3] = a[sel, 3] * (1 - m[sel])
        # 上まつ毛の側に残した暗い紺(_trim_top)は、近くのまつ毛の色にする(黒目が動いた時に、青い切れ端が残って見えない)
        left = ~O & blue & (a[..., 3] > 76) & (d_out <= 8) & ~sel
        V[left, :3] = cout[left]
    return Wimg, V


def _iris_base(model, rig):
    L = _layer(model, "irides"); p = MODEL / "layers/irides.orig.png"
    if not p.exists(): p = MODEL / L["file"]
    return np.asarray(Image.open(p).convert("RGBA").resize((L["w"], L["h"]))).astype(float), L


def _place(base, BL, AL, ctr, t, shape):
    """ふつうの黒目 base(層の箱 BL)を、表情の絵の箱 AL の中に置いた RGBA。ctr = ふつうの黒目の真ん中、t = [dx, dy, sx, sy]"""
    dx, dy, sx, sy = t; H, W = shape
    Y, X = np.mgrid[0:H, 0:W].astype(float); qx = X + 0.5 + AL["x"]; qy = Y + 0.5 + AL["y"]
    px = ctr[0] + (qx - ctr[0] - dx) / sx - BL["x"] - 0.5; py = ctr[1] + (qy - ctr[1] - dy) / sy - BL["y"] - 0.5
    pm = base.copy(); pm[..., :3] *= pm[..., 3:4] / 255.0
    out = np.dstack([ndi.map_coordinates(pm[..., c], [py, px], order=1, mode="constant", cval=0.0) for c in range(4)])
    al = np.maximum(out[..., 3:4], 1e-6); out[..., :3] = out[..., :3] / al * 255.0
    return out


def _comp(Wimg, iris_list, V):
    """白目 → 黒目(白目の濃さで切り抜く)→ まつ毛・まぶた を重ねた RGBA"""
    c = Wimg[..., :3].copy(); al = Wimg[..., 3] / 255.0
    for ir in iris_list:
        k = (ir[..., 3] / 255.0 * al)[..., None]; c = c * (1 - k) + ir[..., :3] * k
    va = (V[..., 3] / 255.0)[..., None]; rgb = c * al[..., None] * (1 - va) + V[..., :3] * va
    oa = np.clip(al[..., None] * (1 - va) + va, 0, 1)
    return np.dstack([rgb / np.maximum(oa, 1e-6), oa * 255.0])


def _fit(a, Wimg, O, base, BL, AL, ctr, side_mask):
    """ふつうの黒目を、元の絵 a の黒目に合わせる。差 = 目の開いている所(縁を 1px 除く)の、重ねた絵と元の絵の R G B の差の平均"""
    reg = ndi.binary_erosion(O & side_mask, iterations=1); ys, xs = np.nonzero(reg)
    y0, y1, x0, x1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1; R = reg[y0:y1, x0:x1]
    sub = {"x": AL["x"] + x0, "y": AL["y"] + y0}; tgt = a[y0:y1, x0:x1, :3]; wh = Wimg[y0:y1, x0:x1, :3]

    def cost(t):
        if t[2] < 0.4 or t[3] < 0.4: return 1e9
        ir = _place(base, BL, sub, ctr, t, R.shape); k = ir[..., 3:4] / 255.0
        return float(np.abs(wh * (1 - k) + ir[..., :3] * k - tgt)[R].mean())

    best = (1e9, None)
    for s in (0.7, 0.8, 0.9, 1.0, 1.1):
        for dy in range(-12, 13, 3):
            for dx in range(-9, 10, 3):
                c = cost([dx, dy, s, s])
                if c < best[0]: best = (c, [dx, dy, s, s])
    x0 = np.array(best[1], float); simplex = np.vstack([x0] + [x0 + e for e in np.diag([1.5, 1.5, 0.05, 0.05])])
    r = minimize(cost, x0, method="Nelder-Mead", options={"xatol": 0.02, "fatol": 0.01, "maxiter": 800, "initial_simplex": simplex})
    t = [round(float(v), 3) for v in r.x]
    return t, float(cost(t))


def _limits(a, O, t, ctr, r, px):
    """目線で黒目を動かせる量 [左, 右, 上, 下](px)。目の縁に線(まつ毛・まぶた)が無い側は、黒目の端が縁に届くまで。線がある側と、止まった姿でもう縁にもぐっている側は px のまま"""
    cx, cy = ctr[0] + t[0], ctr[1] + t[1]; rx, ry = r[0] * t[2], r[1] * t[3]; H, W = O.shape; mx = a[..., :3] @ np.array([0.299, 0.587, 0.114]); out = []      # mx = 明るさ(茶色のまつ毛は赤が強いので、いちばん大きい色では見分けられない)
    ys = [y for y in range(int(cy - ry * 0.35), int(cy + ry * 0.35) + 1) if 0 <= y < H and O[y].any()]
    xs = [x for x in range(int(cx - rx * 0.35), int(cx + rx * 0.35) + 1) if 0 <= x < W and O[:, x].any()]

    def side(edges, iris_edge, sign, lines, full, rad):
        if not edges: return full
        e = float(np.median(edges)); gap = (e - iris_edge) * sign
        if DEBUG: print(f"      すき間 {gap:6.1f}px  縁の外の明るさ {np.median(lines):5.0f}")
        if gap <= 0.5 or np.median(lines) < LINE_DARK: return full
        return round(float(min(full, max(1.0, gap + OVER * rad))), 2)

    def outside(y, x):
        return mx[y, x] if 0 <= y < H and 0 <= x < W and a[y, x, 3] > 128 else 255.0

    lo = [np.argmax(O[y]) for y in ys]; hi = [W - 1 - np.argmax(O[y][::-1]) for y in ys]
    out.append(side([v for v in lo], cx - rx, -1, [min(outside(y, x - k) for k in (1, 2, 3, 4)) for y, x in zip(ys, lo)], px[0], rx))
    out.append(side([v + 1 for v in hi], cx + rx, 1, [min(outside(y, x + k) for k in (1, 2, 3, 4)) for y, x in zip(ys, hi)], px[0], rx))
    to = [np.argmax(O[:, x]) for x in xs]; bo = [H - 1 - np.argmax(O[:, x][::-1]) for x in xs]
    out.append(side([v for v in to], cy - ry, -1, [min(outside(y - k, x) for k in (1, 2, 3, 4)) for y, x in zip(to, xs)], px[1], ry))
    out.append(side([v + 1 for v in bo], cy + ry, 1, [min(outside(y + k, x) for k in (1, 2, 3, 4)) for y, x in zip(bo, xs)], px[1], ry))
    return out


def _dump(path, obj, indent):
    txt = path.read_text(); path.write_text(json.dumps(obj, ensure_ascii=False, indent=indent) + ("\n" if txt.endswith("\n") else ""))


def _build(model, rig, expr, art):
    a, AL = _orig(model, art); split = rig["eyes"]["sideSplitX"] - AL["x"]
    sides = _split(a, split)
    if sides is None: return None
    Wimg, V = _parts(a, sides); base, BL = _iris_base(model, rig); F = rig["irisFx"]; fits = []; costs = []
    cols = np.arange(a.shape[1])[None, :]
    for s in range(2):
        t, c = _fit(a, Wimg, sides[s][1], base, BL, AL, F["centers"][s], (cols < split) if s == 0 else (cols >= split))
        fits.append(t); costs.append(c)
    # 目線の幅: 両目は同じだけ動くので、左右の目の小さい方
    c0 = lambda s: [F["centers"][s][0] - AL["x"], F["centers"][s][1] - AL["y"]]
    lim = [_limits(a, sides[s][1], fits[s], c0(s), F["r"], rig["eyes"]["iris"]["px"]) for s in range(2)]
    gaze = [min(lim[0][i], lim[1][i]) for i in range(4)]; print(f"  {expr}: 片目ごとの幅 左の目 {lim[0]} 右の目 {lim[1]}")
    return dict(a=a, AL=AL, sides=sides, W=Wimg, V=V, fits=fits, costs=costs, base=base, BL=BL, gaze=gaze)


def _irises(B, rig, shift=(0, 0)):
    F = rig["irisFx"]; H, W = B["a"].shape[:2]; split = rig["eyes"]["sideSplitX"] - B["AL"]["x"]; out = []
    for s in range(2):
        t = list(B["fits"][s]); t[0] += shift[0]; t[1] += shift[1]
        ir = _place(B["base"], B["BL"], B["AL"], F["centers"][s], t, (H, W))
        if s == 0: ir[:, max(0, split):, 3] = 0
        else: ir[:, :max(0, split), 3] = 0
        out.append(ir)
    return out


def make(args):
    model, rig = _cfg(); arts = _arts(rig, args.exprs); done = {}
    for expr, art in arts.items():
        B = _build(model, rig, expr, art)
        if B is None: print(f"{expr}: 黒目の無い絵({art})。分けない"); continue
        L = B["AL"]; wname = art + "_w"; wfile = Path(L["file"]).with_name(Path(L["file"]).stem + "_w.png")
        o = (MODEL / L["file"]).with_suffix(".orig.png")
        if not o.exists(): shutil.copy(MODEL / L["file"], o)      # 元の絵を取っておく(次からはここから読む)
        Image.fromarray(np.clip(B["W"], 0, 255).astype(np.uint8), "RGBA").save(MODEL / wfile)
        Image.fromarray(np.clip(B["V"], 0, 255).astype(np.uint8), "RGBA").save(MODEL / L["file"])
        done[expr] = (art, wname, str(wfile), B["fits"], B["gaze"]); print(f"{expr}: {art} → {wname} + {art}(穴あき)。黒目の合わせ 左 {B['fits'][0]}(差 {B['costs'][0]:.1f})右 {B['fits'][1]}(差 {B['costs'][1]:.1f})。目線の幅 [左, 右, 上, 下] {B['gaze']}")
    if not done: return 0
    # model.json: 白目の絵を eyewhite のすぐ上へ
    names = [l["name"] for l in model["layers"]]; at = names.index("eyewhite") + 1
    for expr, (art, wname, wfile, fits, gaze) in done.items():
        if wname in names: continue
        L = _layer(model, art); model["layers"].insert(at, {**L, "name": wname, "file": wfile}); names.insert(at, wname); at += 1
    txt = (MODEL / "model.json").read_text(); _dump(MODEL / "model.json", model, 1 if txt.startswith("{\n \"") else 2)
    # 親子の木: 白目の絵は、元の絵と同じデフォーマの子
    for cq in (MODEL / "keyforms.src.json", MODEL / "cubism.json"):      # 字のまま足す(書き直すと、手で整えた並びが全部変わる)
        if not cq.exists(): continue
        txt = cq.read_text()
        for expr, (art, wname, wfile, fits, gaze) in done.items():
            if f'"{wname}":' in txt: continue
            m = re.search(r'(\n?[ \t]*)"' + re.escape(art) + r'":( ?)(\{[^{}]*\})', txt)
            if m: txt = txt[:m.end()] + f',{m.group(1)}"{wname}":{m.group(2)}{m.group(3)}' + txt[m.end():]
            else: print(f"注意: {cq.name} に {art} が無い({wname} を足せない)")
        cq.write_text(txt)
    # rig.json
    XE = rig.setdefault("exprEyes", {})
    rig["_exprEyesDoc"] = ("exprEyes: 表情の目の絵でも、ふつうの顔の黒目 3 層(虹彩・瞳孔・ハイライト)を使う(F47。tools/kf_expreyes.py make が書く。手で直さない)。"
                           "<表情> = { art = 目の絵(目の開いている所を透明にした、まつ毛・まぶた・眉)、white = 白目だけの絵(黒目はこの絵の濃さで切り抜く)、"
                           "iris = [画面左の目, 画面右の目] の [dx, dy, sx, sy](ふつうの黒目の真ん中から px ずらし、真ん中のまわりに sx・sy 倍)、"
                           "gaze = 目線で黒目を動かせる量 [左, 右, 上, 下](px。eyes.iris.px より小さい側 = 目の縁にまつ毛・まぶたの線が無く、黒目がはみ出すと切り口が見える側。目線の値をこの幅に縮める) }。"
                           "その表情の目の絵が出ている間だけ効く(exprBlink で閉じ目に入れ替わっている間は、黒目も消える)。目線・瞳孔・ハイライト・奥行き・ゆれは irisFx のまま")
    for expr, (art, wname, wfile, fits, gaze) in done.items():
        XE[expr] = {"art": art, "white": wname, "iris": fits, "gaze": gaze}
        rig["layers"].setdefault(wname, {"role": "feature"})
        e = rig["expressions"][expr]
        if wname not in e["show"]: e["show"].insert(0, wname)
        e["hide"] = [n for n in e["hide"] if n not in IRIS_LAYERS]
        bl = rig.get("exprBlink", {}).get("exprs", {}).get(expr)
        if bl:
            if wname not in bl["hide"]: bl["hide"].append(wname)      # 黒目の層はここに書かない(ふつうの顔のまばたきでも消えてしまう)。実行時が、表情の目が閉じている間だけ消す
        ml = rig["exprMorph"]["exprs"][expr]["layers"]
        if wname not in ml: ml.append(wname)
    _dump(MODEL / "rig.json", rig, 1)
    print("書いた: 絵・model.json・keyforms.src.json・cubism.json・rig.json(exprEyes)")
    return 0


def _load_built(model, rig, expr, art):
    """make の後の絵(layers/A.png = 穴あき、A_w.png)と rig の合わせから、check / sheet 用の束"""
    a, AL = _orig(model, art); XE = rig.get("exprEyes", {}).get(expr)
    if not XE: return None
    V = np.asarray(Image.open(MODEL / AL["file"]).convert("RGBA")).astype(float)
    Wimg = np.asarray(Image.open(MODEL / _layer(model, XE["white"])["file"]).convert("RGBA")).astype(float)
    base, BL = _iris_base(model, rig); sides = _split(a, rig["eyes"]["sideSplitX"] - AL["x"])
    return dict(a=a, AL=AL, sides=sides, W=Wimg, V=V, fits=XE["iris"], base=base, BL=BL)


def check(args):
    model, rig = _cfg(); arts = _arts(rig, args.exprs); bad = 0
    print("| 表情 | 目の開いている所の差(平均) | その外の差(平均) | 残った青い縁(画素) | 黒目の合わせ 左 [dx, dy, sx, sy] | 右 | 判定 |\n|---|---|---|---|---|---|---|")
    for expr, art in arts.items():
        B = _load_built(model, rig, expr, art)
        if B is None: print(f"| {expr} | —(まだ分けていない) | | | | | |"); continue
        a = B["a"]; O = B["sides"][0][1] | B["sides"][1][1]; comp = _comp(B["W"], _irises(B, rig), B["V"])
        bg = np.array([120, 130, 140.0]); k1 = comp[..., 3:4] / 255.0; k0 = a[..., 3:4] / 255.0
        d = np.abs((comp[..., :3] * k1 + bg * (1 - k1)) - (a[..., :3] * k0 + bg * (1 - k0))).max(2); op = a[..., 3] > 128
        d_open = float(d[ndi.binary_erosion(O)].mean()); d_out = float(d[op & ~O].mean())
        _, blue, _ = _classes(B["V"]); fringe = int((blue & (B["V"][..., 3] > 76) & ndi.binary_dilation(O, iterations=3)).sum())
        far = op & ~O & (ndi.distance_transform_edt(~O) > 8); d_far = float(d[far].max()) if far.any() else 0.0
        ok = d_out <= Q["outside"] and fringe <= Q["fringe"] and d_far <= Q["far"]; bad += not ok
        print(f"| {expr} | {d_open:.1f} | {d_out:.2f} | {fringe} | {B['fits'][0]} | {B['fits'][1]} | {'OK' if ok else '外れ'} |")
    print(f"\n合格の線: 目の外 {Q['outside']} 以下・青い縁 {Q['fringe']} 画素・目から 8px より遠い所の最大 {Q['far']} 以下。"
          "目の開いている所の差は合否に入れない(表情の絵の黒目を、ふつうの顔の黒目に入れ替えた分。絵柄の違いがそのまま出る。目で見て決める)")
    return 1 if bad else 0


def sheet(args):
    model, rig = _cfg(); arts = _arts(rig, args.exprs); Z = 3; rows = []
    try: font = ImageFont.truetype("/System/Library/Fonts/ヒラギノ角ゴシック W4.ttc", 15)
    except Exception: font = ImageFont.load_default()
    for expr, art in arts.items():
        B = _load_built(model, rig, expr, art)
        if B is None: continue
        H, W = B["a"].shape[:2]; bg = np.array([120, 130, 140.0])

        def on_bg(im):
            k = (im[..., 3] / 255.0)[..., None]; return np.clip(im[..., :3] * k + bg * (1 - k), 0, 255)

        empty = np.zeros_like(B["V"])
        panels = [("元の絵", on_bg(B["a"])), ("分けて重ねた絵", on_bg(_comp(B["W"], _irises(B, rig), B["V"]))), ("白目だけ", on_bg(B["W"])),
                  ("まつ毛・まぶただけ", on_bg(B["V"])), ("黒目を右下へ 7px", on_bg(_comp(B["W"], _irises(B, rig, (7, 5)), B["V"]))),
                  ("黒目を左上へ 7px", on_bg(_comp(B["W"], _irises(B, rig, (-7, -5)), B["V"])))]
        row = Image.new("RGB", (W * Z * len(panels), H * Z + 22), (40, 44, 50)); d = ImageDraw.Draw(row)
        for i, (lab, im) in enumerate(panels):
            row.paste(Image.fromarray(im.astype(np.uint8)).resize((W * Z, H * Z), Image.LANCZOS), (i * W * Z, 22))
            d.text((i * W * Z + 6, 2), f"{expr}: {lab}", fill=(255, 255, 255), font=font)
        rows.append(row)
    if not rows: print("分けた表情が無い"); return 1
    out = Image.new("RGB", (max(r.width for r in rows), sum(r.height for r in rows)), (40, 44, 50)); y = 0
    for r in rows: out.paste(r, (0, y)); y += r.height
    out.save(args.out); print(f"書いた: {args.out}({out.width}×{out.height})")
    return 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for n in ("make", "check", "sheet"):
        p = sub.add_parser(n); p.add_argument("exprs", nargs="*")
        if n == "sheet": p.add_argument("--out", required=True)
    args = ap.parse_args()
    sys.exit({"make": make, "check": check, "sheet": sheet}[args.cmd](args))
