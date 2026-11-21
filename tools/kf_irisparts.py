#!/usr/bin/env python3
"""黒目の絵(1 枚)を 虹彩・瞳孔・ハイライト の 3 層に分ける道具(F38。じゅん「あ、瞳孔分かれてないんや」→「瞳孔とハイライトを分ける」)。

元の黒目の絵(layers/irides.orig.png。最初の make で irides.png から写す)から読む。生成 AI は使わない。
  瞳孔     = 暗い縁で囲まれた形。縁の位置を行・列ごとに読んで 1 つのなめらかな形(|x/rx|^n + |y/ry|^n = 1)に当て、
             ハイライトの下に隠れている所もその形で補う。色は 中の色(場所の 2 次式)と 縁の色・縁の太さ を元の絵に合わせ、ai4 の R 倍の細かさで描く
  ハイライト = 白くて縁のはっきりした点(大きい点と小さい点々)。縁のぼけた光(下の照り返し)は虹彩の模様として残す。
             濃さ = (白さ − 下の色の白さ) ÷ (いちばん白い所 − 下の色の白さ)。R 倍に広げて輪郭(濃さ 0.5 の線)をはっきり描く
  虹彩     = 瞳孔とハイライトを抜いた穴を、穴のまわりの色から内側へなめらかに延ばして埋める(横の続きを縦より強く = 模様の帯が続く)

  make:  3 枚を書く(layers/irides.png = 虹彩・irides_pupil.png・irides_hl.png)+ model.json に層を足す(irides のすぐ上・同じ箱)
  check: (1) 3 層を正面で重ねた絵と元の黒目の画素差 (2) 瞳孔を動かす・大きさを変える時に虹彩の穴(残った瞳孔・白い点・色の段)が見えないか
         (3) 見る画面のいちばん大きい時(ZOOM 倍)の縁のにじみ (4) 切り抜きの楕円が黒目の絵の中に入っているか。外れ = 終了コード 1
  sheet --out 絵.png: 虹彩だけ / 瞳孔だけ / ハイライトだけ / 重ねた物 / 元の絵 を並べる

使い方(ai_rig の中で): uv run -q --with pillow --with numpy --with scipy python tools/kf_irisparts.py make|check|sheet [--out 絵.png]
"""
import argparse, json, shutil, sys
from pathlib import Path
import kf_model

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy import ndimage as ndi
from scipy import sparse
from scipy.optimize import least_squares
from scipy.sparse.linalg import spsolve

ROOT = Path(__file__).resolve().parents[1]
MODEL = kf_model.DIR
BASE, PUP, HL = "irides", "irides_pupil", "irides_hl"
R = 8            # 瞳孔・ハイライトの絵の細かさ(ai4 の何倍か)
ZOOM = 3.86      # 見る画面のいちばん大きい時(3 倍ズーム × 画面の高さ 1234px ÷ 960)
HL_MIN = 128     # ハイライトの種: 白さ(R G B のいちばん小さい値)がこれより上
HL_STEP = 140    # 縁のはっきりさ: 点の縁の内と外の白さの差がこれより上 = ハイライト(下 = ぼけた光 = 虹彩に残す)
HL_GROW = 2      # ハイライトの穴を、種から何 px 広げるか(縁の半端な画素を入れる)
EDGE = 0.5       # 描き直す輪郭の縁の幅 px(ai4)。見る画面のいちばん大きい時で 2 画素
CORE = 3.0       # 瞳孔の「中の色」を読む所 = 縁からこの px より内側(縁の暗い線にかからない所)
PUP_GROW = 1.2   # 瞳孔の穴を、当てた形から何 px 広げるか
VERT = 0.4       # 穴を埋める時の、黒目の中での縦・斜めの続きの強さ(横 = 1)
VERT_RIM = 0.05  # 同じく、黒目の縁の近くで、縁をまたぐ向きの続きの強さ(縁に沿う向き = 1)
RIM = (0.7, 0.95)   # 黒目の楕円の半径に対する比。ここから外へ向けて、延ばす向きを 横 → 縁に沿う向き に切り替える
Q = {"diffMean": 3.0, "diffP99": 16.0, "left": 0, "seam": 2.0, "blur": 0.45, "clipOut": 0}


def _cfg():
    return json.loads((MODEL / "model.json").read_text()), json.loads((MODEL / "rig.json").read_text())


def _layer(model, name):
    return next((x for x in model["layers"] if x["name"] == name), None)


def _orig_path():
    return MODEL / "layers" / f"{BASE}.orig.png"


def _lum(a):
    return a[..., :3] @ [0.3, 0.59, 0.11]


def _sides(model, rig):
    """目ごとの (黒目の真ん中, 黒目の半径, 瞳孔の真ん中の見当, 瞳孔の半径の見当)。層の中の座標"""
    L = _layer(model, BASE); F = rig["irisFx"]; o = np.array([L["x"], L["y"]], float)
    return [(np.array(F["centers"][s]) - o, np.array(F["r"], float), np.array(F["pupil"]["centers"][s]) - o, np.array(F["pupil"]["r"], float)) for s in (0, 1)]


# ---------------------------------------------------------------- 読む
def highlights(a, sides):
    """白くて縁のはっきりした点。返り値: (種のマスク, 穴のマスク, 点の一覧 [{eye, box, area, step, peak(色)}], 残した光の一覧)"""
    mn = a[..., :3].min(2); A = a[..., 3]; lab, n = ndi.label((mn > HL_MIN) & (A > 200)); seed = np.zeros(mn.shape, bool); spots, kept = [], []
    for i in range(1, n + 1):
        c = lab == i; ring = ndi.binary_dilation(c, iterations=2) & ~ndi.binary_dilation(c, iterations=1) & (A > 200)
        edge = c & ~ndi.binary_erosion(c); step = float(mn[edge].mean() - (mn[ring].mean() if ring.any() else 0))
        ys, xs = np.nonzero(c); cx = xs.mean(); eye = int(np.argmin([abs(cx - s[0][0]) for s in sides]))
        rec = {"eye": eye, "box": [int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1], "area": int(c.sum()), "step": step}
        if step > HL_STEP:
            seed |= c; j = np.argmax(np.where(c, mn, -1)); rec["peak"] = a[..., :3].reshape(-1, 3)[j]; rec["mask"] = c; spots.append(rec)
        else: kept.append(rec)
    return seed, ndi.binary_dilation(seed, iterations=HL_GROW) & (A > 0), spots, kept


def pupil_edges(a, side, hl):
    """瞳孔の暗い縁の外側の位置を、行ごと(左右)・列ごと(上下)に読む。縁 = いちばん暗い所と、その外の虹彩の明るさの、半分の所。ハイライトがかぶる所は読まない"""
    lum = _lum(a); (cx, cy), _, (px, py), (rx, ry) = side; H, W = lum.shape; pts = []
    def scan(line, bad, c, r, lo, hi, sides=(-1, 1)):
        """1 本の線(line)を、真ん中 c から両側へ。bad = 読まない画素。返り値: 縁の位置(小数)の一覧"""
        out = []
        for sg in sides:
            idx = [i for i in range(int(round(c + sg * lo * r)), int(round(c + sg * hi * r)) + sg, sg) if 0 <= i < len(line)]
            ok = [i for i in idx if not bad[i]]
            if len(ok) < 3: continue
            i0 = min(ok, key=lambda i: line[i])                                    # いちばん暗い所(縁)
            outer = [i for i in (i0 + sg * 2, i0 + sg * 3) if 0 <= i < len(line)]
            if not outer or any(bad[i] for i in outer) or bad[i0 + sg]: continue
            lv = max(line[i] for i in outer)
            if lv - line[i0] < 25 or line[i0] > 0.6 * lv: continue   # 暗い縁が無い = 瞳孔の外の行
            half = (lv + line[i0]) / 2; i = i0
            while 0 <= i + sg < len(line) and line[i + sg] < half: i += sg
            if not 0 <= i + sg < len(line): continue
            t = (half - line[i]) / (line[i + sg] - line[i]); out.append(i + sg * t + 0.5)   # 画素の真ん中 = +0.5
        return out
    rows = {}
    for y in range(max(0, int(py - 1.6 * ry)), min(H, int(py + 1.6 * ry) + 1)):
        xs = scan(lum[y], hl[y], px - 0.5, rx, 0.3, 2.2)
        if xs: rows[y] = xs
    # 瞳孔の真ん中の行から、続いている行だけ使う(離れた行で拾った縁 = 虹彩の模様とハイライトの間の暗い所 は捨てる)
    y0 = min(rows, key=lambda y: abs(y - py)); keep = {y0}
    for d in (-1, 1):
        y = y0 + d
        while y in rows: keep.add(y); y += d
    for y in sorted(keep):
        for x in rows[y]: pts.append((x, y + 0.5, 0))
    for x in range(max(0, int(px - 1.2 * rx)), min(W, int(px + 1.2 * rx) + 1)):
        for y in scan(lum[:, x], hl[:, x], py - 0.5, ry, 0.5, 1.5, (1,)): pts.append((x + 0.5, y, 1))   # 下の端だけ(上の端はハイライトの下。左右の縁の点からつなぐ)
    return np.array(pts)


def _rho(x, y, sh, grow=0.0):
    """点が形の中のどこか(縁 = 1)。grow = 形を外へ広げる px"""
    cx, cy = sh["c"]; ang = np.arctan2(y - cy, x - cx)
    return (np.hypot(x - cx, y - cy) - grow) / np.interp(ang, sh["th"], sh["r"], period=2 * np.pi)


def fit_shape(pts, side):
    """縁の点に、なめらかな 1 つの閉じた形を当てる(真ん中からの距離 r を、向き θ の波 6 つまでで表す。点の無い所 = ハイライトの下 は、両側からなめらかにつながる)。
    返り値: {c 真ん中, th・r 形, mid・half 形の箱の真ん中と半分の大きさ}, 点の外れの中央値 px"""
    c = np.array([(pts[:, 0].min() + pts[:, 0].max()) / 2, (pts[:, 1].min() + pts[:, 1].max()) / 2])
    for _ in range(2):
        th = np.arctan2(pts[:, 1] - c[1], pts[:, 0] - c[0]); rr = np.hypot(pts[:, 0] - c[0], pts[:, 1] - c[1]); K = 6
        B = lambda t: np.stack([np.ones_like(t)] + [f(k * t) for k in range(1, K + 1) for f in (np.cos, np.sin)], 1)
        reg = np.diag([0.0] + [0.02 * k ** 4 for k in range(1, K + 1) for _ in (0, 1)])
        co = np.linalg.solve(B(th).T @ B(th) + reg, B(th).T @ rr); res = rr - B(th) @ co
        keep = np.abs(res) < max(0.6, 3 * np.median(np.abs(res)))                     # 読み違えた点(ほかの線を拾った)は捨てて、もう 1 回
        pts = pts[keep]
    t = np.linspace(-np.pi, np.pi, 721); r = B(t) @ co; X, Y = c[0] + r * np.cos(t), c[1] + r * np.sin(t)
    sh = {"c": c, "th": t, "r": r, "mid": np.array([(X.min() + X.max()) / 2, (Y.min() + Y.max()) / 2]), "half": np.array([(X.max() - X.min()) / 2, (Y.max() - Y.min()) / 2]), "n": len(pts)}
    return sh, float(np.median(np.abs(res[keep])))


def _grid(shape, k=1):
    """画素の真ん中の座標(k 倍の細かさ)"""
    h, w = shape
    return (np.arange(w * k) + 0.5) / k, (np.arange(h * k) + 0.5) / k


def shape_cover(sh, shape, grow=0.0, k=R):
    """当てた形の、画素ごとの かぶり(0〜1)。1 倍の絵で。grow = 外へ広げる px"""
    xs, ys = _grid(shape, k); X, Y = np.meshgrid(xs, ys)
    m = (_rho(X, Y, sh, grow) <= 1).astype(float)
    return m.reshape(shape[0], k, shape[1], k).mean((1, 3))


def fill(a, hole, sides):
    """穴を、まわりの色から内側へなめらかに延ばして埋める(足すのはまわりの色の間の色だけ = 新しい模様は作らない)。
    延ばす向き: 黒目の中は横(模様の帯が横に続く。縦は VERT)、黒目の縁の近く(楕円の RIM より外)は縁に沿う向き(縁の線が続く。縁をまたぐ向きは VERT_RIM)"""
    out = a.copy(); ys, xs = np.nonzero(hole); n = len(ys); idx = -np.ones(hole.shape, int); idx[ys, xs] = np.arange(n)
    rows, cols, vals = [], [], []; b = np.zeros((n, 3)); nb = [(dy, dx) for dy in (-1, 0, 1) for dx in (-1, 0, 1) if dy or dx]
    for k, (y, x) in enumerate(zip(ys, xs)):
        (cx, cy), (rx, ry) = min(((s[0], s[1]) for s in sides), key=lambda s: abs(x + 0.5 - s[0][0]))
        ex, ey = (x + 0.5 - cx) / rx, (y + 0.5 - cy) / ry; d = np.hypot(ex, ey); tx, ty = -ey / ry, ex / rx; tn = np.hypot(tx, ty) or 1.0; tx, ty = tx / tn, ty / tn
        t = np.clip((d - RIM[0]) / (RIM[1] - RIM[0]), 0, 1); t = t * t * (3 - 2 * t); tot = 0.0
        for dy, dx in nb:
            yy, xx = y + dy, x + dx
            if not (0 <= yy < hole.shape[0] and 0 <= xx < hole.shape[1]) or a[yy, xx, 3] < 128: continue
            ln = np.hypot(dx, dy); w = ((1 - t) * (VERT + (1 - VERT) * (dx / ln) ** 4) + t * (VERT_RIM + (1 - VERT_RIM) * ((dx * tx + dy * ty) / ln) ** 4)) / ln
            tot += w
            if hole[yy, xx]: rows.append(k); cols.append(idx[yy, xx]); vals.append(-w)
            else: b[k] += w * a[yy, xx, :3]
        rows.append(k); cols.append(k); vals.append(tot)
    M = sparse.csr_matrix((vals, (rows, cols)), shape=(n, n))
    for c in range(3): out[ys, xs, c] = spsolve(M, b[:, c])
    return out


def _down(hi):
    """R 倍の絵(RGBA・0〜255)を 1 倍へ(色は濃さを掛けてから平均)"""
    h, w = hi.shape[0] // R, hi.shape[1] // R; al = hi[..., 3:4] / 255.0
    pm = (hi[..., :3] * al).reshape(h, R, w, R, 3).mean((1, 3)); am = al.reshape(h, R, w, R, 1).mean((1, 3))
    return np.dstack([pm / np.maximum(am, 1e-6), am * 255])


def _up(f):
    """1 倍の値を R 倍へ、なめらかに(3 次)"""
    return ndi.zoom(f, (R, R) + (1,) * (f.ndim - 2), order=3, mode="nearest", grid_mode=True)


def _over(bottom, top):
    """1 倍の絵どうしを重ねる(RGBA・0〜255)。下は濃さ 1 の所だけで使う"""
    t = top[..., 3:4] / 255.0; out = bottom.copy(); out[..., :3] = bottom[..., :3] * (1 - t) + top[..., :3] * t
    return out


def pupil_paint(sh, shape, inner, prof):
    """瞳孔を R 倍で描く(RGBA)。色 = 中の色(場所の 2 次式 inner)× 縁の暗さ(縁からの距離ごとの倍率 prof = (距離 px, 倍率 RGB))"""
    xs, ys = _grid(shape, R); X, Y = np.meshgrid(xs, ys); ins = _rho(X, Y, sh) <= 1
    din = ndi.distance_transform_edt(ins); dist = din / R                              # 縁からの距離 px(内側)
    aa = np.clip(0.5 + (din - ndi.distance_transform_edt(~ins)) / (EDGE * R), 0, 1)    # 縁の幅 = EDGE px(1 倍の絵の縁は 1.5px ほどにぼけている。細くしすぎると、同じ形でも太く・きつく見える)
    u, v = (X - sh["mid"][0]) / sh["half"][0], (Y - sh["mid"][1]) / sh["half"][1]
    rgb = np.stack([(np.polyval(inner[c][:3], v) + inner[c][3] * u) * np.interp(dist, prof[0], prof[1][:, c]) for c in range(3)], -1)
    return np.dstack([np.clip(rgb, 0, 255), aa * 255])


def fit_pupil(a, base, sh, hl):
    """瞳孔の色を元の絵から読む。中の色 = 縁から CORE px より内側の画素に当てた、場所の 2 次式(縦 2 次 + 横 1 次)。
    縁の暗さ = 見えている画素(形に全部入っている所)の 色 ÷ 中の色の式 を、縁からの距離ごとに平均した倍率(暗い縁取りの太さと濃さが、元の絵のまま出る)。
    ハイライトの下に隠れた所も、同じ式と倍率で描く。返り値: (R 倍の絵, 縁の倍率の表, 画素差の平均 足す前, 足した後)"""
    shape = a.shape[:2]; xs, ys = _grid(shape); X, Y = np.meshgrid(xs, ys)
    ins = _rho(*np.meshgrid(*_grid(shape, R)), sh) <= 1; d1 = (ndi.distance_transform_edt(ins) / R).reshape(shape[0], R, shape[1], R).mean((1, 3))
    vis = ~ndi.binary_dilation(hl, iterations=1); u, v = (X - sh["mid"][0]) / sh["half"][0], (Y - sh["mid"][1]) / sh["half"][1]
    core = (d1 >= CORE) & vis; inner = []
    for c in range(3):
        Am = np.stack([v[core] ** 2, v[core], np.ones(core.sum()), u[core]], 1); inner.append(np.linalg.lstsq(Am, a[..., c][core], rcond=None)[0])
    cov = shape_cover(sh, shape); full = (cov > 0.995) & vis
    model = np.stack([np.polyval(inner[c][:3], v) + inner[c][3] * u for c in range(3)], -1); ratio = a[..., :3] / np.maximum(model, 4)
    ds = np.arange(0.5, CORE + 0.26, 0.25); ks = []
    for d in ds:
        w = np.exp(-((d1 - d) / 0.3) ** 2) * full; ks.append((ratio * w[..., None]).sum((0, 1)) / max(w.sum(), 1e-6) if w.sum() > 0.5 else np.full(3, np.nan))
    ks = np.array(ks); ok = ~np.isnan(ks[:, 0]); ks = np.stack([np.interp(ds, ds[ok], ks[ok, c]) for c in range(3)], 1)
    ks[ds >= CORE] = 1.0; prof = (np.concatenate([[0.0], ds, [CORE + 0.5]]), np.vstack([ks[:1], ks, [[1.0, 1.0, 1.0]]]))
    hi = pupil_paint(sh, shape, inner, prof); near = (shape_cover(sh, shape, 1.0) > 0) & vis
    e0 = float(np.abs((_over(base, _down(hi))[..., :3] - a[..., :3])[near]).max(1).mean())
    # 見えている所(形に全部入っている画素)は、元の絵との残りの差をならして R 倍に広げて足す(縁取りの左右の濃さの違い・色むらも元の絵どおりに。縁の形は変えない)
    m = full.astype(float); wgt = np.maximum(ndi.gaussian_filter(m, 0.7), 0.25)
    for _ in range(5):
        res = (a[..., :3] - _down(hi)[..., :3]) * m[..., None]
        hi[..., :3] = np.clip(hi[..., :3] + _up(np.dstack([ndi.gaussian_filter(res[..., c], 0.7) for c in range(3)]) / wgt[..., None]), 0, 255)
    e = float(np.abs((_over(base, _down(hi))[..., :3] - a[..., :3])[near]).max(1).mean())
    return hi, prof, e0, e


def hl_alpha(a, under, hole, spots):
    """ハイライトの濃さ(1 倍)と色。濃さ = (白さ − 下の色の白さ) ÷ (その点のいちばん白い所 − 下の色の白さ)"""
    mn, bm = a[..., :3].min(2), under[..., :3].min(2); al = np.zeros(mn.shape); col = np.full(a.shape[:2] + (3,), 255.0)
    lab, n = ndi.label(hole)
    for s in spots:
        i = lab[s["mask"]].max(); reg = lab == i; pk = float(s["peak"].min())
        al[reg] = np.clip((mn[reg] - bm[reg]) / np.maximum(pk - bm[reg], 1), 0, 1); col[reg] = s["peak"]
    al[al < 0.04] = 0
    return al, col


def hl_paint(al, col):
    """ハイライトを R 倍で描く: 濃さを R 倍になめらかに広げて少しならし、点ごとに「白の量(濃さの合計)が元の絵と同じになる高さ」の線を輪郭として、はっきり描く(縁の幅 = EDGE px・中は 1)"""
    up = ndi.gaussian_filter(_up(al), 0.4 * R); lab, n = ndi.label(ndi.binary_dilation(al > 0, iterations=1)); labu = ndi.zoom(lab, R, order=0, mode="nearest", grid_mode=True); out = np.zeros(up.shape)
    sharp = lambda f, t: np.clip(0.5 + (f - t) / EDGE, 0, 1)                         # 広げた濃さは 1px で 0 → 1 に変わるので、縁の幅 = EDGE px
    for i in range(1, n + 1):
        m = labu == i; want = al[lab == i].sum() * R * R; lo, hi_ = 0.02, 0.98
        for _ in range(30):                                                           # 高さを二分して探す(高いほど小さくなる)
            t = (lo + hi_) / 2
            if sharp(up[m], t).sum() > want: lo = t
            else: hi_ = t
        out[m] = sharp(up[m], (lo + hi_) / 2)
    c = ndi.zoom(col, (R, R, 1), order=0, mode="nearest", grid_mode=True)
    return np.dstack([c, out * 255])


def read_all(model, rig, a):
    """元の黒目の絵 a(RGBA・0〜255)から 3 層を作る。返り値: dict(base = 虹彩 1 倍, pupil = 瞳孔 R 倍, hl = ハイライト R 倍, info)"""
    sides = _sides(model, rig); seed, hlhole, spots, kept = highlights(a, sides); shape = a.shape[:2]
    shapes, fits = [], []
    for s in sides:
        bad = ndi.binary_dilation(seed, iterations=1); sh, e = fit_shape(pupil_edges(a, s, bad), s)
        sh, e = fit_shape(pupil_edges(a, (s[0], s[1], sh["mid"], sh["half"]), bad), s)       # 読んだ形を見当にして、もう 1 回(rig.json の見当に依らないように)
        shapes.append(sh); fits.append((sh["n"], e))
    hole = hlhole.copy()
    for sh in shapes: hole |= shape_cover(sh, shape, PUP_GROW) > 0
    hole &= a[..., 3] > 200
    base = fill(a, hole, sides); pup = np.zeros((shape[0] * R, shape[1] * R, 4)); pinfo = []
    for sh in shapes:
        hi, prof, e0, e = fit_pupil(a, base, sh, hlhole)
        m = hi[..., 3] > 0; pup[m] = hi[m]; pinfo.append(dict(prof=prof, err0=e0, err=e))
    under = _over(base, _down(pup)); al, col = hl_alpha(a, under, hlhole, spots); hl = hl_paint(al, col)
    return dict(base=base, pupil=pup, hl=hl, info=dict(sides=sides, shapes=shapes, fits=fits, spots=spots, kept=kept, hole=hole, pinfo=pinfo, hlhole=hlhole, hl1=al))


def _save(arr, path):
    Image.fromarray(np.clip(arr, 0, 255).round().astype(np.uint8), "RGBA").save(path)


def _load(path):
    return np.asarray(Image.open(path).convert("RGBA")).astype(float)


# ---------------------------------------------------------------- make
def make(args):
    model, rig = _cfg(); L = _layer(model, BASE); op = _orig_path()
    if not op.exists(): shutil.copyfile(MODEL / L["file"], op); print("元の黒目の絵を残した:", op.relative_to(ROOT))
    a = _load(op); res = read_all(model, rig, a); I = res["info"]
    _save(res["base"], MODEL / L["file"]); _save(res["pupil"], MODEL / f"layers/{PUP}.png"); _save(res["hl"], MODEL / f"layers/{HL}.png")
    layers = [x for x in model["layers"] if x["name"] not in (PUP, HL)]; i = next(i for i, x in enumerate(layers) if x["name"] == BASE)
    for k, n in enumerate((PUP, HL)):
        layers.insert(i + 1 + k, {"name": n, "file": f"layers/{n}.png", "x": L["x"], "y": L["y"], "w": L["w"], "h": L["h"], "visible": True, "opacity": 1.0})
    model["layers"] = layers; txt = (MODEL / "model.json").read_text()
    (MODEL / "model.json").write_text(json.dumps(model, ensure_ascii=False, indent=1 if txt.startswith("{\n \"") else 2) + ("\n" if txt.endswith("\n") else ""))
    print(f"書いた: layers/{BASE}.png(虹彩 {L['w']}×{L['h']})・layers/{PUP}.png・layers/{HL}.png({L['w'] * R}×{L['h'] * R} 画素 = ai4 の {R} 倍。層の箱は {BASE} と同じ)・model.json\n")
    ox, oy = L["x"], L["y"]
    print("瞳孔(縁を行・列ごとに読んで当てた、なめらかな閉じた形。座標は ai4)\n\n| 目 | 形の箱の真ん中 | 箱の半分 横 × 縦 | 読んだ縁の点 | 点の外れ(中央値 px) | 縁の暗さ(中の色に掛ける倍率の平均。縁から 0.5 / 1.5 / 2.5 px) | 見えている所の画素差(式と倍率だけ → 残りの差を足した後。平均・0〜255) |\n|---|---|---|---|---|---|---|")
    for s, (p, (n, e), pi) in enumerate(zip(I["shapes"], I["fits"], I["pinfo"])):
        k = [float(np.mean([np.interp(d, pi["prof"][0], pi["prof"][1][:, c]) for c in range(3)])) for d in (0.5, 1.5, 2.5)]
        print(f"| {'画面左' if s == 0 else '画面右'} | ({p['mid'][0] + ox:.2f}, {p['mid'][1] + oy:.2f}) | {p['half'][0]:.2f} × {p['half'][1]:.2f} | {n} | {e:.2f} | {k[0]:.2f} / {k[1]:.2f} / {k[2]:.2f} | {pi['err0']:.1f} → {pi['err']:.1f} |")
    print("\nハイライト(白くて縁のはっきりした点)と、虹彩に残した光\n\n| 目 | 箱(ai4) | 広さ px² | 縁の内と外の白さの差 | 扱い |\n|---|---|---|---|---|")
    for tag, rows in (("ハイライトの層へ", I["spots"]), ("虹彩に残す(縁がぼけた光)", I["kept"])):
        for q in rows:
            b = q["box"]; print(f"| {'画面左' if q['eye'] == 0 else '画面右'} | ({b[0] + ox}, {b[1] + oy})〜({b[2] + ox}, {b[3] + oy}) | {q['area']} | {q['step']:.0f} | {tag} |")
    print(f"\n埋めた穴: {int(I['hole'].sum())} px²(虹彩の見えている所 {int((a[..., 3] > 200).sum())} px² の {I['hole'].sum() / (a[..., 3] > 200).sum() * 100:.0f}%)")


# ---------------------------------------------------------------- check
def _parts(model):
    L = _layer(model, BASE)
    return _load(_orig_path()), _load(MODEL / L["file"]), _load(MODEL / _layer(model, PUP)["file"]), _load(MODEL / _layer(model, HL)["file"])


def _shift_scale(hi, c, k, dx, dy):
    """R 倍の層を、c(1 倍の座標)を真ん中に k 倍して (dx, dy) px ずらす"""
    cy, cx = c[1] * R, c[0] * R
    M = np.array([[1 / k, 0], [0, 1 / k]]); off = np.array([cy - (cy + dy * R) / k, cx - (cx + dx * R) / k])
    return np.dstack([ndi.affine_transform(hi[..., i], M, offset=off, order=1, mode="constant") for i in range(4)])


def _edge_blur(al, density):
    """層の濃さを、見る画面のいちばん大きい時(ZOOM 倍)の大きさにした時の、半端な濃さ(0.1〜0.9)の画素 ÷ 濃さ 0.1 以上の画素"""
    h, w = al.shape; im = Image.fromarray((al * 255).round().astype(np.uint8))
    m = np.asarray(im.resize((max(1, round(w / density * ZOOM)), max(1, round(h / density * ZOOM))), Image.BILINEAR if density < ZOOM else Image.LANCZOS)) / 255.0
    return float(((m > 0.1) & (m < 0.9)).sum() / max((m > 0.1).sum(), 1))


def check(args):
    model, rig = _cfg(); src = {}; kq = MODEL / "keyforms.src.json"
    if kq.exists(): src = json.loads(kq.read_text())
    Qc = {**Q, **src.get("irisParts", {})}; bad = 0
    a, base, pup, hl = _parts(model); L = _layer(model, BASE); sides = _sides(model, rig); iris = a[..., 3] > 200
    # (1) 3 層を正面で重ねた絵と元の黒目
    p1, h1 = _down(pup), _down(hl); comp = _over(_over(base, p1), h1); dd = np.abs(comp[..., :3] - a[..., :3]).max(2)
    da = np.abs(base[..., 3] - a[..., 3]).max()
    # 縁 = 瞳孔・ハイライトの輪郭が通る画素とその隣(ここは、輪郭をはっきり描いた分だけ元の絵のぼけた縁と違う)
    edge = ndi.binary_dilation(((p1[..., 3] > 5) & (p1[..., 3] < 250)) | ((h1[..., 3] > 5) & (h1[..., 3] < 250)), iterations=1) & iris
    print("(1) 3 層(虹彩 + 瞳孔 + ハイライト)を正面で重ねた絵と、元の黒目の絵の画素差(R G B でいちばん大きい差・0〜255。黒目の見えている所)\n")
    print("| どこ | 画素 | 平均 | 中央値 | 99% の画素がこれ以下 | 最大 | 差が 8 を超える画素 |\n|---|---|---|---|---|---|---|")
    st = {}
    for tag, m in (("全部", iris), ("輪郭の通らない所", iris & ~edge), ("瞳孔・ハイライトの輪郭の所(はっきり描き直した縁)", edge)):
        d = dd[m]; st[tag] = d; print(f"| {tag} | {m.sum()} | {d.mean():.2f} | {np.median(d):.1f} | {np.percentile(d, 99):.1f} | {d.max():.0f} | {(d > 8).sum()} 個({(d > 8).mean() * 100:.1f}%) |")
    b1 = st["全部"].mean() > Qc["diffMean"] or np.percentile(st["輪郭の通らない所"], 99) > Qc["diffP99"] or da > 0; bad += b1
    print(f"\n濃さ(alpha)の差の最大: {da:.0f}\n決まり(全部の平均 {Qc['diffMean']} 以下・輪郭の通らない所の 99% が {Qc['diffP99']} 以下・濃さの差 0): {'外れ' if b1 else 'OK'}\n")
    # (2) 瞳孔・ハイライトを抜いた虹彩に、穴が残っていないか
    res = read_all(model, rig, a); hole = res["info"]["hole"]; shapes = res["info"]["shapes"]
    lum, mn = _lum(base), base[..., :3].min(2);     lab, n = ndi.label(hole); left = 0; rows = []
    for i in range(1, n + 1):
        reg = lab == i; rg = ndi.binary_dilation(reg, iterations=2) & ~hole & (a[..., 3] >= 128)
        if not rg.any(): continue
        lo, hi_ = lum[rg].min(), lum[rg].max(); wl, wh = mn[rg].min(), mn[rg].max()
        out = int(((lum[reg] < lo - 1) | (lum[reg] > hi_ + 1) | (mn[reg] > wh + 1)).sum()); left += out
        # 色の段: 穴の縁をまたぐ隣どうしの差 ÷ 穴のすぐ外の隣どうしの差(1 前後 = まわりと同じなめらかさ)
        e_in = reg & ndi.binary_dilation(~hole & iris); gx = np.abs(np.diff(lum, axis=1)); gy = np.abs(np.diff(lum, axis=0))
        cross = [gx[y, x] for y, x in zip(*np.nonzero(reg[:, :-1] ^ reg[:, 1:]))] + [gy[y, x] for y, x in zip(*np.nonzero(reg[:-1] ^ reg[1:]))]
        near = [gx[y, x] for y, x in zip(*np.nonzero(rg[:, :-1] & rg[:, 1:]))] + [gy[y, x] for y, x in zip(*np.nonzero(rg[:-1] & rg[1:]))]
        ins = [gx[y, x] for y, x in zip(*np.nonzero(reg[:, :-1] & reg[:, 1:]))] + [gy[y, x] for y, x in zip(*np.nonzero(reg[:-1] & reg[1:]))]
        ys, xs = np.nonzero(reg)
        rows.append((xs.min() + L["x"], ys.min() + L["y"], int(reg.sum()), lo, hi_, lum[reg].min(), lum[reg].max(), out, np.mean(cross) / max(np.mean(near), 1e-6), np.mean(ins) / max(np.mean(near), 1e-6)))
    print("(2) 虹彩の層の、瞳孔とハイライトを抜いて埋めた所(穴ごと)。瞳孔を動かす・小さくすると見える所\n")
    print("| 穴(左上 ai4) | 広さ px² | まわりの虹彩の明るさ(最小〜最大) | 埋めた所の明るさ(最小〜最大) | まわりの色の範囲から外れた画素(残った瞳孔・白い点) | 穴の縁の色の段 ÷ まわりの隣どうしの差 | 埋めた中の隣どうしの差 ÷ まわり |\n|---|---|---|---|---|---|---|")
    seam = 0
    for r in rows:
        print(f"| ({r[0]}, {r[1]}) | {r[2]} | {r[3]:.0f}〜{r[4]:.0f} | {r[5]:.0f}〜{r[6]:.0f} | {r[7]} | {r[8]:.2f} | {r[9]:.2f} |"); seam = max(seam, r[8])
    # 瞳孔を動かす・大きさを変える: 元の瞳孔の所で、見えるようになった虹彩の画素と、そこに残った暗い画素(瞳孔のいちばん明るい中の色より暗い)
    print("\n瞳孔の層を動かした時に見えてくる虹彩(元の瞳孔の所で、瞳孔の濃さが 0.5 より下になった画素)と、そこに残った瞳孔(まわりの虹彩のいちばん暗い所より暗い画素)\n")
    print("| 瞳孔の動かし方 | 見えてくる虹彩 px²(画面左 / 画面右) | そこに残った瞳孔の画素 |\n|---|---|---|")
    moves = [("左へ 6px", 1, -6, 0), ("右へ 6px", 1, 6, 0), ("上へ 6px", 1, 0, -6), ("下へ 6px", 1, 0, 6), ("0.3 倍(いちばん小さい)", 0.3, 0, 0), ("0.6 倍", 0.6, 0, 0), ("2 倍(いちばん大きい)", 2, 0, 0)]
    for tag, k, dx, dy in moves:
        cells = []; rem = 0
        for s, p in enumerate(shapes):
            half = np.zeros(pup.shape[:2], bool); x0 = int((sides[0][0][0] + sides[1][0][0]) / 2 * R); half[:, :x0] = s == 0; half[:, x0:] = s == 1
            one = pup * half[..., None]; mv = _down(_shift_scale(one, p['mid'], k, dx, dy))
            was = shape_cover(p, a.shape[:2], 0) > 0.5; seen = was & (mv[..., 3] < 128)
            rg = ndi.binary_dilation(shape_cover(p, a.shape[:2], PUP_GROW) > 0, iterations=2) & ~hole & iris
            rem += int((lum[seen] < lum[rg].min() - 1).sum()); cells.append(int(seen.sum()))
        left += rem; print(f"| {tag} | {cells[0]} / {cells[1]} | {rem} |")
    b2 = left > Qc["left"] or seam > Qc["seam"]; bad += b2
    print(f"\n決まり(まわりの色の範囲から外れた画素・残った瞳孔 {Qc['left']} 個・穴の縁の色の段がまわりの {Qc['seam']} 倍以下): {'外れ' if b2 else 'OK'}\n")
    # (3) 見る画面のいちばん大きい時の縁のにじみ
    old_p = _edge_blur(np.clip(sum(shape_cover(p, a.shape[:2], 0) for p in shapes), 0, 1), 1)
    old_h = _edge_blur(res["info"]["hl1"], 1); new_p = _edge_blur(pup[..., 3] / 255, R); new_h = _edge_blur(hl[..., 3] / 255, R)
    dens = pup.shape[1] / L["w"]
    print(f"(3) 見る画面のいちばん大きい時(ai4 の {ZOOM} 倍)の大きさでの、縁のにじみ(半端な濃さ 0.1〜0.9 の画素 ÷ 濃さ 0.1 以上の画素。小さいほど くっきり)\n")
    print(f"| | 瞳孔 | ハイライト |\n|---|---|---|\n| 1 倍の絵のまま(前の黒目と同じ細かさ) | {old_p:.2f} | {old_h:.2f} |\n| 今の層(ai4 の {dens:g} 倍) | {new_p:.2f} | {new_h:.2f} |")
    b3 = new_p > Qc["blur"] or new_h > Qc["blur"] or dens < ZOOM / 2; bad += b3
    print(f"\n決まり(にじみ {Qc['blur']} 以下・層の細かさが {ZOOM / 2:g} 倍以上): {'外れ' if b3 else 'OK'}\n")
    # (4) 切り抜きの楕円(rig.json の層の clip = 黒目の楕円の半径に対する比 [ここまで全部出す, ここから外は出さない])
    xs, ys = _grid(a.shape[:2]); X, Y = np.meshgrid(xs, ys); print("(4) 切り抜きの楕円(rig.json の layers.<層>.clip)。楕円の中(外の線 = 2 つ目の値)で、黒目の絵が無い画素(= 黒目の縁の外へはみ出す所)と、正面で切り抜きに削られる層の濃さ\n")
    print("| 層 | clip | 楕円の中で黒目の絵が無い画素 | 正面で削られる濃さ(層の濃さの合計に対する %) |\n|---|---|---|---|"); b4 = False
    for name, arr in ((PUP, pup), (HL, hl)):
        cl = rig["layers"].get(name, {}).get("clip")
        if not cl: print(f"| {name} | (無し) | — | — |"); b4 = True; continue
        dd = np.minimum.reduce([np.hypot((X - s[0][0]) / s[1][0], (Y - s[0][1]) / s[1][1]) for s in sides])
        outp = int(((dd < cl[1]) & (a[..., 3] < 128)).sum()); al1 = _down(arr)[..., 3] / 255
        keep = 1 - np.clip((dd - cl[0]) / (cl[1] - cl[0]), 0, 1); keep = keep * keep * (3 - 2 * keep); cut = float((al1 * (1 - keep)).sum() / max(al1.sum(), 1e-6) * 100)
        print(f"| {name} | {cl} | {outp} | {cut:.2f} |"); b4 |= (name == PUP and outp > Qc["clipOut"]) or cut > 1.0
    # ハイライトの動く・動かないの境(irisFx.hl.inner)に、点がかかっていないか(かかると、その点だけ形がゆがむ)
    inn = (rig["irisFx"].get("hl") or {}).get("inner") or rig["irisFx"].get("lag", {}).get("inner")
    if inn:
        dd = np.minimum.reduce([np.hypot((X - s[0][0]) / s[1][0], (Y - s[0][1]) / s[1][1]) for s in sides]); al1 = _down(hl)[..., 3] / 255
        mid = float(al1[(dd > inn[0]) & (dd < inn[1])].sum()); b4 |= mid > 0.5
        print(f"\nハイライトの動く所と動かない所の境(irisFx.hl.inner {inn}。黒目の楕円の半径に対する比)にかかるハイライト: {mid:.1f} px²(内側 = 丸ごと動く {al1[dd <= inn[0]].sum():.0f} px²・外側 = 動かない {al1[dd >= inn[1]].sum():.0f} px²)")
    bad += b4
    print(f"\n決まり(瞳孔の層: 楕円の中で黒目の絵が無い画素 {Qc['clipOut']} 個 / どちらの層も: 正面で削られる濃さ 1% 以下・ハイライトの境にかかる点 0.5 px² 以下。ハイライトの小さい点は黒目の縁に乗っているので、楕円は縁の少し外まで = 動かない点の安全用): {'外れ' if b4 else 'OK'}")
    if args.out: sheet(args)
    if bad: sys.exit(1)


# ---------------------------------------------------------------- sheet
def _font(sz=18):
    for f in ("/System/Library/Fonts/ヒラギノ角ゴシック W4.ttc", "/System/Library/Fonts/Hiragino Sans GB.ttc"):
        try: return ImageFont.truetype(f, sz)
        except Exception: pass
    return ImageFont.load_default()


def sheet(args):
    model, _ = _cfg(); a, base, pup, hl = _parts(model); Z = 8; h, w = a.shape[:2]; bgc = (150, 150, 150)
    def panel(layers):
        cv = Image.new("RGBA", (w * Z, h * Z), bgc + (255,))
        for arr in layers:
            im = Image.fromarray(np.clip(arr, 0, 255).round().astype(np.uint8), "RGBA")
            cv.alpha_composite(im.resize((w * Z, h * Z), Image.BICUBIC if im.width == w else Image.LANCZOS))
        return cv.convert("RGB")
    items = [("虹彩だけ(瞳孔とハイライトを抜いて埋めた)", [base]), ("瞳孔だけ", [pup]), ("ハイライトだけ", [hl]), ("重ねた物(虹彩 + 瞳孔 + ハイライト)", [base, pup, hl]), ("元の黒目の絵(1 枚)", [a])]
    f = _font(20); th = 34; sh = Image.new("RGB", (w * Z, (h * Z + th) * len(items)), (30, 30, 30)); dr = ImageDraw.Draw(sh)
    for i, (tag, ls) in enumerate(items):
        y = i * (h * Z + th); dr.text((8, y + 5), tag, fill=(255, 255, 255), font=f); sh.paste(panel(ls), (0, y + th))
    sh.save(args.out); print("書いた:", args.out)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("cmd", choices=["make", "check", "sheet"]); ap.add_argument("--out")
    g = ap.parse_args(); {"make": make, "check": check, "sheet": sheet}[g.cmd](g)
