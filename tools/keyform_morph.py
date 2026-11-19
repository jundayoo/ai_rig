#!/usr/bin/env python3
"""キーフォームの試し: 正面の絵と向いた絵(どちらも See-through でパーツに分けた PSD)を、途中の角度でつなぐ。

同じ名前のパーツ同士を対応させ、途中の t(0〜1)では
  正面のパーツを向いた形の方へ t だけ寄せ、向いたパーツを正面の形の方へ (1-t) だけ寄せて、重ねて混ぜる。
対応の目印は、パーツの絵の輪郭(行ごとの左右の端・列ごとの上下の端)から自動で取り、手で足した点(--marks の JSON)も使う。
marks の JSON: { "レイヤー名": [[[正面 x, y], [向いた絵 x, y]], ...], "_crop": { "レイヤー名": この y より上だけで輪郭を取る }, "_static": ["動かさないレイヤー"], "_smooth": { "レイヤー名": なめらかさ }, "_parent": {...} }
曲げ方は薄板スプライン(目印を通るなめらかな写し)。

混ぜ方(--mode):
  linear  t に比例して混ぜる
  late    形は t で寄せ、絵の入れ替えは最後の区間(0.7〜1.0)だけ
  mixed   目・眉・鼻・口は linear、肌と髪は late

使い方(1 コマ):
  uv run --with psd-tools --with pillow --with numpy --with scipy --with opencv-python-headless \
    python tools/keyform_morph.py A.psd B.psd --t 0.5 --mode late --out out.png
Python から使う時は Morph(A, B, marks).frame(t, mode) が RGBA の絵(PIL)を返す。
"""
import argparse, json
import numpy as np
import cv2
from PIL import Image
from psd_tools import PSDImage
from scipy.interpolate import RBFInterpolator

TH = 48          # 不透明とみなす濃さ
ROWS = 14        # 輪郭の目印を取る行・列の数
GRID = 8         # 写しを計算する格子の間隔(px)
FIXED_Y = 600    # _crop を使う部品で、この y より下は動かさない(体の上の髪)
SMALL = ("eyewhite", "irides", "eyelash", "eyebrow", "nose", "mouth")  # 箱どうしで合わせる小さい部品


def load(path):
    p = PSDImage.open(path)
    W, H = p.size
    layers = {}
    for l in p:
        if not l.visible or l.bbox[2] <= l.bbox[0]:
            continue
        c = np.zeros((H, W, 4), np.float32)
        a = np.asarray(l.topil().convert("RGBA"), np.float32) / 255
        x0, y0 = max(l.left, 0), max(l.top, 0)
        a = a[y0 - l.top:, x0 - l.left:][:H - y0, :W - x0]
        c[y0:y0 + a.shape[0], x0:x0 + a.shape[1]] = a
        # See-through の薄い消し残し(他の部品の影のような半透明)を落とす: 濃い所から 3px より離れた薄い画素は消す
        solid = cv2.dilate((c[..., 3] > 0.5).astype(np.uint8), np.ones((7, 7), np.uint8))
        c[..., 3] *= solid
        c[..., :3] *= c[..., 3:4]   # premultiplied
        layers[l.name] = c
    return (W, H), layers


def bbox(alpha):
    ys, xs = np.nonzero(alpha > TH / 255)
    return xs.min(), ys.min(), xs.max() + 1, ys.max() + 1


def contour(alpha, small, ymax=None):
    """輪郭の目印。箱の中の同じ割合の行・列で、端の点を取る(2 枚の絵で同じ順に並ぶ)。
    ymax を渡すと、それより上だけで輪郭を取り、下は動かない点(体の上の髪など、2 枚で同じ場所)を置く"""
    fixed = []
    if ymax is not None:
        alpha = alpha.copy(); alpha[ymax:] = 0
        H, W = alpha.shape
        fixed = [(x, y) for y in range(max(ymax + 60, FIXED_Y), H + 1, 90) for x in range(0, W + 1, 120)]
    x0, y0, x1, y1 = bbox(alpha)
    pts = [(x0, y0), (x1, y0), (x0, y1), (x1, y1), ((x0 + x1) / 2, (y0 + y1) / 2)]
    if small:
        pts += [((x0 + x1) / 2, y0), ((x0 + x1) / 2, y1), (x0, (y0 + y1) / 2), (x1, (y0 + y1) / 2)]
        return np.array(pts, np.float32)
    m = alpha > TH / 255
    for v in np.linspace(0.04, 0.96, ROWS):
        y = int(y0 + v * (y1 - y0 - 1)); xs = np.nonzero(m[y])[0]
        pts += [(xs.min(), y), (xs.max(), y)] if len(xs) else [(x0, y), (x1, y)]
    for u in np.linspace(0.04, 0.96, ROWS):
        x = int(x0 + u * (x1 - x0 - 1)); ys = np.nonzero(m[:, x])[0]
        pts += [(x, ys.min())] + ([(x, ys.max())] if ymax is None else []) if len(ys) else [(x, y0)] + ([(x, y1)] if ymax is None else [])
    return np.array(pts + fixed, np.float32)


class Morph:
    def __init__(self, a_psd, b_psd, marks=None):
        (self.W, self.H), self.A = load(a_psd)
        size_b, self.B = load(b_psd)
        assert size_b == (self.W, self.H), "2 枚の PSD の大きさが違います"
        self.order = list(self.A) + [n for n in self.B if n not in self.A]
        marks = marks or {}
        self.static = set(marks.get("_static", []))   # 動かさない部品(体)。正面の絵をそのまま使う
        self.P = {}
        for n in self.order:
            if n in self.A and n in self.B:
                small = n.split("-")[0] in SMALL
                ym = marks.get("_crop", {}).get(n)
                pa, pb = contour(self.A[n][..., 3], small, ym), contour(self.B[n][..., 3], small, ym)
                extra = marks.get(n, []) + ([] if small else marks.get("*", []))
                if extra:
                    e = np.array(extra, np.float32)
                    pa, pb = np.vstack([pa, e[:, 0]]), np.vstack([pb, e[:, 1]])
                self.P[n] = (pa, pb)
        # 片方にしか無い部品は parent(既定は顔)の写しで動かして、消す / 出す
        self.parent = marks.get("_parent", {})
        self.smooth = marks.get("_smooth", {})   # レイヤーごとの写しのなめらかさ(大きいほど目印に厳密に合わせず、折れにくい)
        gy, gx = np.mgrid[0:self.H + GRID:GRID, 0:self.W + GRID:GRID].astype(np.float32)
        self.grid = np.stack([gx.ravel(), gy.ravel()], 1)
        self.gshape = gx.shape

    def _field(self, src_pts, dst_pts, smoothing=2.0):
        """dst(途中の形)の各画素が、元の絵のどこを見るか(remap 用の map)"""
        d = src_pts - dst_pts
        # 同じ場所の点が重なると解けないので、少しなめらかにする
        f = RBFInterpolator(dst_pts, d, kernel="thin_plate_spline", smoothing=smoothing)(self.grid).astype(np.float32)
        f = f.reshape(*self.gshape, 2)
        fx = cv2.resize(f[..., 0], (self.gshape[1] * GRID, self.gshape[0] * GRID), interpolation=cv2.INTER_LINEAR)[:self.H, :self.W]
        fy = cv2.resize(f[..., 1], (self.gshape[1] * GRID, self.gshape[0] * GRID), interpolation=cv2.INTER_LINEAR)[:self.H, :self.W]
        yy, xx = np.mgrid[0:self.H, 0:self.W].astype(np.float32)
        return xx + fx, yy + fy

    def _warp(self, img, src_pts, dst_pts, smoothing=2.0):
        mx, my = self._field(src_pts, dst_pts, smoothing)
        return cv2.remap(img, mx, my, cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=0)

    def layer(self, n, t, w):
        """部品 1 枚の途中の絵(premultiplied RGBA)。t = 形、w = 絵の混ぜ具合"""
        if n in self.static: return self.A[n] if n in self.A else self.B[n]
        if n in self.P:
            pa, pb = self.P[n]; pt = pa + (pb - pa) * t; sm = self.smooth.get(n, 2.0)
            out = 0
            if w < 0.999: out = out + (1 - w) * self._warp(self.A[n], pa, pt, sm)
            if w > 0.001: out = out + w * self._warp(self.B[n], pb, pt, sm)
            return out
        par = self.parent.get(n, "face")
        pa, pb = self.P[par]; pt = pa + (pb - pa) * t
        if n in self.A: return (1 - w) * self._warp(self.A[n], pa, pt)
        return w * self._warp(self.B[n], pb, pt)

    def frame(self, t, mode="late", only=None):
        late = float(np.clip((t - 0.7) / 0.3, 0, 1)); late = late * late * (3 - 2 * late)
        canvas = np.zeros((self.H, self.W, 4), np.float32)
        for n in self.order:
            if only and n not in only: continue
            small = n.split("-")[0] in SMALL
            w = t if mode == "linear" or (mode == "mixed" and small) else late
            L = self.layer(n, t, w)
            canvas = L + canvas * (1 - L[..., 3:4])
        a = np.clip(canvas[..., 3:4], 1e-6, 1)
        rgb = np.clip(canvas[..., :3] / a, 0, 1)
        return Image.fromarray((np.concatenate([rgb, canvas[..., 3:4]], 2) * 255).round().astype(np.uint8))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("a"); ap.add_argument("b")
    ap.add_argument("--t", type=float, default=0.5); ap.add_argument("--mode", default="late")
    ap.add_argument("--marks"); ap.add_argument("--out", required=True)
    g = ap.parse_args()
    marks = json.load(open(g.marks)) if g.marks else None
    Morph(g.a, g.b, marks).frame(g.t, g.mode).save(g.out)
