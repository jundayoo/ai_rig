#!/usr/bin/env python3
"""見本の絵から、パーツごとのキーフォーム(向いた時の形)を解いて models/<キャラ>/cubism.json に書く道具。

考え方:
  1. 見本(turn_a / turn_b / up / down)と正面の見本を ai4 の座標へ写し、目印を自動で拾う(tools/kf_detect.py。
     目の箱・鼻・口・あごの先・あごの線・顔の肌と髪の境目)。手で読んだ目印は keyforms.src.json の landmarks に足す
  2. 目印ごとに「正面の位置 p → 向いた時の位置 q」を決める(q = あいの正面の位置 + 見本の中での動き)
  3. デフォーマ(格子)ごとに、格子の点のずれを最小二乗で解く(目印を通り、間はなめらか)。親子は親から順に解き、
     子は「親が動かした後に残るずれ」だけを持つ。あごの線と髪の境目は、いちばん近い点どうしを合わせ直しながら数回くり返す
  4. 解いた形をブラウザの本物のパペットで動かして、目印のずれ(px)の表を出す(check)

使い方(ai_rig の中で。Chrome のデバッグ口 9477 と serve.py 8791 が動いていること):
  uv run -q --with websockets --with pillow --with numpy --with scipy python tools/kf_tool.py build   # 解いて書く+表
  uv run -q --with websockets --with pillow --with numpy --with scipy python tools/kf_tool.py check   # 表だけ
  uv run -q --with websockets --with pillow --with numpy --with scipy python tools/kf_tool.py tree    # デフォーマの親子の点検(頭について行く部品が、頭のデフォーマの下にあるか。外れ = 終了コード 1)
  uv run -q --with websockets --with pillow --with numpy --with scipy python tools/kf_tool.py match --out x.png   # クラス分けの絵で見本と重ねる

keyforms.src.json(手で書く元。models/<キャラ>/):
  refs       { map: [横倍率, 縦倍率, 横ずれ, 縦ずれ], front: 正面の見本, keys: { "1,0": turn_a, ... } }
  deformers  { 名前: { type: warp, parent, box, cols, rows, fit: { from: "children" で子の目印から解く, smooth, auto: [...] } } }
             rotation は { type: rotation, parent, pivot, forms か auto: "eyeLine" }
  deformers の extrap / straight は、書いてあれば cubism.json へそのまま写す(首: "extrap": {"top": true}, "straight": 1)
  parts      { レイヤー名: { deformer, alpha, order } }(そのまま cubism.json に写す)
  landmarks  [{ name, layer, p: [x, y], q: { "1,0": [x, y] } か d: { "1,0": [dx, dy] }, w }](手で読んだ目印)
  adjust     [{ name, key, dq: [dx, dy], why }](自動の目印の目標を手で少し直す)
  pins       [{ layer, points: [[x, y], ...], keys: [...], follow: f, field }](そのキーで動かさない点。follow があると「頭と一緒に動く点」。
             field = 動きの決め方: "outline"(既定。見本の髪の外の輪郭どおり = 後ろ髪の塊・頭のてっぺん)/ "head"(顔と同じ向き = 目の動き × ratio)/ "inside"(顔と同じ向き、ただし外の輪郭より外へ出ない = 耳より前に垂れる横の房))
  follow     { outline: { cols, rows }, ratio, neckY, tipY, tip, spread }(頭についた髪の動き。outline がある時は、見本の髪の外の輪郭(正面 → その向き)から測った場。
             無い時は 目の中心の動きの平均 × ratio。
             pins の hang: true(垂れた後ろ髪)は neckY より下で減らして毛先 tipY で tip 倍。spread = 上を向くと内へ・下を向くと外へ寄せる割合)
  nose       { wrap }(鼻の横の動きのうち、目の真ん中の動きを超える分に掛ける倍率)
  lock       { farMargin }(横を向いた時、奥の側の房の内側の線を、奥の目の外の端から 目の幅 × この比 だけ外へ置く)
  mouth      { chinRatio: { キー: 比 } }(そのキーでの閉じ口の線の高さ = 口→あご ÷ 正面の口→あご)
  parts の body: true = 頭について行かない所(首より下)にもキーフォームを足す(垂れた後ろ髪)
  refs.shift { キー: [dx, dy] }(その見本だけ置く位置をずらす。上向きは襟の高さをあいにそろえる)
  landmarks の dDiag { "1,1": [dx, dy] }(手の目印を、その斜めのキーでだけ、土台 = 横のキー × rx + 縦のキー × ry からずらす。首のつなぎ目など、足し合わせで出ない形)
  refs.mirror { "-1,0": "1,0", "-1,1": "1,1", "-1,-1": "1,-1" }(左右対称のキャラ: そのキーは解かず、元のキーの形を左右に裏返して作る。軸は refs.mirrorX か rig の head.center)
  pins の field: "wrap"(頭の後ろにある髪 = 後ろ髪): 外の輪郭は見本の輪郭どおり、中へ入るほど親(頭のデフォーマ)と一緒に回り込む(follow.wrap { r, head, rim }。wrap_t / wrap_q)。
             grid { step } = 止める点をデフォーマの箱に step px おきに自動で置く、rim { step, w } = 絵の外の輪郭の上にも置く(重み w)
  pins の field: "as:<層>": その層(先に解けるデフォーマの部品)の同じ点と同じ位置にする(頭のてっぺんの髪の左右の端・毛先 → 後ろ髪の同じ所。線を切らない)
  treeAllow  { デフォーマ: 理由 }(頭について行く部品なのに、わざと頭のデフォーマの子にしない物。点検は kf_tool.py tree)
  diag.vertical { 斜めのキー: 割合 }(その斜めのキーの縦の動きだけを、2 軸の足し合わせへ寄せる。F51。今ある cubism.json にかけるだけなら `kf_tool.py diagv`)
  refs.diag  { "1,1": 見本, ... }(斜めの見本。ある向きは、斜めのキーを見本から直接解く。上下・左右のキーは解き直さない)
  diag       { position: "ref"(頭の動く量も見本どおり)か "additive"(動く量は足し合わせのまま、形だけ見本), lidW: まぶたの線の目印の重み }
"""
import argparse, asyncio, json, os, shutil, subprocess, sys
from pathlib import Path
import kf_model

import numpy as np
from PIL import Image
from scipy import ndimage as ndi
from scipy.spatial import cKDTree

sys.path.insert(0, str(Path(__file__).parent))
from kf_cdp import Page, ROOT
import kf_detect as kd

MODEL = kf_model.DIR
SRC = MODEL / "keyforms.src.json"
OUT = MODEL / "cubism.json"
KFKEY = os.environ.get("AI_RIG_KFKEY") or "kf"      # 画面に出さないパペットの名前(check-out は他の道具と混ざらないよう out で始まる名前で流す)
KEYS = {"1,0": (1, 0), "-1,0": (-1, 0), "0,1": (0, 1), "0,-1": (0, -1)}
KEY_NAME = {"1,0": "横 a(右へ)", "-1,0": "横 b(左へ)", "0,1": "上", "0,-1": "下", "1,1": "右上", "1,-1": "右下", "-1,1": "左上", "-1,-1": "左下"}


# ---------- デフォーマ(puppet.js の _kfPoint と同じ計算) ----------
class Warp:
    def __init__(self, name, spec):
        self.name, self.spec, self.parent = name, spec, None
        self.x0, self.y0, self.x1, self.y1 = spec["box"]
        self.cols, self.rows = spec["cols"], spec["rows"]
        self.n = (self.cols + 1) * (self.rows + 1)
        self.off = np.zeros((self.n, 2))

    def weights(self, P):
        u = np.clip((P[:, 0] - self.x0) / (self.x1 - self.x0), 0, 1) * self.cols
        v = np.clip((P[:, 1] - self.y0) / (self.y1 - self.y0), 0, 1) * self.rows
        i = np.minimum(self.cols - 1, np.floor(u).astype(int)); j = np.minimum(self.rows - 1, np.floor(v).astype(int))
        fu, fv = u - i, v - j
        M = np.zeros((len(P), self.n)); r = np.arange(len(P)); a = j * (self.cols + 1) + i; b = a + self.cols + 1
        M[r, a] = (1 - fu) * (1 - fv); M[r, a + 1] = fu * (1 - fv); M[r, b] = (1 - fu) * fv; M[r, b + 1] = fu * fv
        return M

    def apply(self, P):
        return P + self.weights(P) @ self.off

    def reg(self):
        """なめらかさ: 2 階の差分(曲がり)と 1 階の差分(伸び)"""
        c, r = self.cols + 1, self.rows + 1
        idx = lambda i, j: j * c + i
        d2, d1 = [], []
        for j in range(r):
            for i in range(c):
                if i + 2 < c: d2.append({idx(i, j): 1, idx(i + 1, j): -2, idx(i + 2, j): 1})
                if j + 2 < r: d2.append({idx(i, j): 1, idx(i, j + 1): -2, idx(i, j + 2): 1})
                if i + 1 < c and j + 1 < r: d2.append({idx(i, j): 1.4, idx(i + 1, j): -1.4, idx(i, j + 1): -1.4, idx(i + 1, j + 1): 1.4})
                if i + 1 < c: d1.append({idx(i, j): 1, idx(i + 1, j): -1})
                if j + 1 < r: d1.append({idx(i, j): 1, idx(i, j + 1): -1})
        mat = lambda rows: np.array([[row.get(k, 0) for k in range(self.n)] for row in rows], float)
        return mat(d2), mat(d1)

    def solve(self, P, X, w, base=None):
        """w = (目印の数, 2): 横と縦で別の重み(横だけ自由にすべらせる点などに使う)。
        base を渡すと、その形からの差だけを解く(なめらかさは差にかかる。斜めのキー = 2 軸の足し合わせ + 差)"""
        f = self.spec.get("fit", {})
        l2, l1, l0 = f.get("smooth", 0.5), f.get("stretch", 0.02), f.get("ridge", 1e-4)
        D2, D1 = self.reg()
        R = np.vstack([np.sqrt(l2) * D2, np.sqrt(l1) * D1, np.sqrt(l0) * np.eye(self.n)])
        Wm = self.weights(P)
        for ax in (0, 1):
            sw = np.sqrt(w[:, ax])
            A = np.vstack([sw[:, None] * Wm, R])
            b0 = 0 if base is None else Wm @ base[:, ax]
            b = np.concatenate([sw * (X[:, ax] - P[:, ax] - b0), np.zeros(len(R))])
            self.off[:, ax] = np.linalg.lstsq(A, b, rcond=None)[0] + (0 if base is None else base[:, ax])


class Rot:
    def __init__(self, name, spec):
        self.name, self.spec, self.parent = name, spec, None
        self.pivot = np.array(spec["pivot"], float)
        self.form = {"angle": 0, "dx": 0, "dy": 0, "scale": 1}

    def apply(self, P):
        a = np.radians(self.form["angle"]); c, s = np.cos(a), np.sin(a)
        r = P - self.pivot
        return self.pivot + [self.form["dx"], self.form["dy"]] + np.stack([r[:, 0] * c - r[:, 1] * s, r[:, 0] * s + r[:, 1] * c], 1) * self.form["scale"]


def chain(d, P):
    while d is not None:
        P = d.apply(P); d = d.parent
    return P


def inv_chain(d, Q):
    """chain(d, X) = Q になる X(親たちが動かす前の位置)"""
    X = Q.copy()
    for _ in range(40):
        X = X + (Q - chain(d, X))
    return X


# ---------- リグの決まり(頭について行く割合・体のつられ)。puppet.js の _deformPoint と同じ ----------
class RigInfo:
    def __init__(self):
        self.rig = json.loads((MODEL / "rig.json").read_text())
        self.model = json.loads((MODEL / "model.json").read_text())
        self.meta = {l["name"]: l for l in self.model["layers"]}

    def head_w(self, layer, y):
        own = self.rig["layers"].get(layer, {"role": "body"})
        h = {**self.rig["roles"][own["role"]], **own}.get("head", 0)
        if isinstance(h, (int, float)): return np.full(len(y), float(h))
        (y0, w0), (y1, w1) = h
        return w0 + (w1 - w0) * np.clip((y - y0) / (y1 - y0), 0, 1)

    def body(self, P, ax):
        """頭について行かない所の位置: 体のつられ(body.angleX。横)と、首より下を上へ寄せる量(body.liftY)"""
        B = self.rig.get("body", {})
        out = P - [0, B.get("liftY", 0)]
        BA = B.get("angleX")
        if not BA: return out
        return out + np.stack([ax * BA["px"] * np.clip((BA["bottomY"] - P[:, 1]) / (BA["bottomY"] - BA["topY"]), 0, 1), np.zeros(len(P))], 1)

    def alpha(self, layer):
        m = self.meta[layer]
        a = np.zeros((960, 960), np.uint8)
        im = np.asarray(Image.open(MODEL / m["file"]).convert("RGBA").resize((m["w"], m["h"])))[..., 3]
        y0, x0 = max(m["y"], 0), max(m["x"], 0); y1, x1 = min(m["y"] + m["h"], 960), min(m["x"] + m["w"], 960)      # 絵が 960 の外へはみ出す部品(髪の束など)は、中の分だけ
        if y1 > y0 and x1 > x0: a[y0:y1, x0:x1] = im[y0 - m["y"]:y1 - m["y"], x0 - m["x"]:x1 - m["x"]]
        return a


def edge_points(mask):
    e = mask & ~ndi.binary_erosion(mask)
    ys, xs = np.nonzero(e)
    return np.stack([xs + 0.5, ys + 0.5], 1).astype(float)


def hair_edge(det):
    """見えている顔の肌のまわり(14px 以内)にある、髪の色の縁(前髪の先・横の房の内側の線)。あごの線より下(首の横の髪)は入れない"""
    face, cls = det["_face"], det["_cls"]
    hair = ndi.binary_closing(cls == kd.HAIR, np.ones((5, 5)))          # 髪の中の細い線は埋める
    e = hair & ~ndi.binary_erosion(hair) & ndi.binary_dilation(face, iterations=14)
    jaw = det["jaw"]
    H, W = cls.shape
    limit = np.full(W, int(jaw[:, 1].min()) - 4)                        # あごの線の無い列は、線のいちばん上の端まで
    limit[jaw[:, 0].astype(int)] = jaw[:, 1].astype(int) - 8
    yy = np.arange(H)[:, None]
    e &= yy < limit[None, :]
    ys, xs = np.nonzero(e)
    return np.stack([xs + 0.5, ys + 0.5], 1).astype(float)


# ---------- 目印を集める ----------
async def rig_rest(pg, info):
    """あいの正面の目印(パペットの絵から、見本と同じ決まりで拾う)"""
    await pg.puppet(KFKEY)
    await pg.pose(KFKEY)
    front = np.asarray((await pg.shot(KFKEY)).convert("RGB"))
    await pg.pose(KFKEY, {"mouthOpen": 1})
    opened = np.asarray((await pg.shot(KFKEY)).convert("RGB"))
    g, go = kd.detect(front), kd.detect(opened)
    g["mouth_open"] = go["mouth"]
    # 目の箱は絵(まつ毛+白目の不透明な所)から。パペットの絵は前髪の線が太く、色で拾うと箱が上へ広がるため
    split = info.rig["eyes"]["sideSplitX"]
    a = (info.alpha("eyelash") > 100) | (info.alpha("eyewhite") > 100)
    for side, sl in (("L", slice(0, split)), ("R", slice(split, 960))):
        m = np.zeros_like(a); m[:, sl] = a[:, sl]
        ys, xs = np.nonzero(m)
        b = [float(xs.min()), float(ys.min()), float(xs.max() + 1), float(ys.max() + 1)]
        g[f"eye{side}"] = {"box": b, "c": [(b[0] + b[2]) / 2, (b[1] + b[3]) / 2], "w": b[2] - b[0], "h": b[3] - b[1]}
    # あごの線(顔の絵の縁)。見本の線は「肌の色のいちばん外」で拾うので、あいの絵も線の太さの分だけ内側の縁を使う
    # (何 px 内側かは、正面の絵で色から拾ったあごの線にいちばん合う値を選ぶ)
    fa = info.alpha("face") > 128
    best = min(range(5), key=lambda k: cKDTree(edge_points(ndi.binary_erosion(fa, iterations=k) if k else fa)).query(g["jaw"])[0].mean())
    g["jaw_rest"] = edge_points(ndi.binary_erosion(fa, iterations=best) if best else fa)
    g["jaw_inset"] = best
    g["hair_rest"] = edge_points(info.alpha("front hair") > 128)
    return g


def auto_landmarks(src, g, refs):
    """自動の目印。返す: 点の目印の一覧と、くり返し合わせる輪郭の一覧"""
    r0 = refs["front"]
    lms, contours = [], {}
    for key in KEYS:
        rk = refs[key]
        add = lambda name, layer, p, q, w=1.0, ref=None: lms.append({"name": name, "layer": layer, "p": [float(p[0]), float(p[1])], "key": key, "q": [float(q[0]), float(q[1])], "w": w, "ref": ref, "auto": True})
        # 目: 箱の中心と 4 辺の真ん中。q = あいの正面 + 見本の中での動き
        for side, nm in (("L", "画面左の目"), ("R", "画面右の目")):
            bg, b0, bk = g[f"eye{side}"]["box"], r0[f"eye{side}"]["box"], rk[f"eye{side}"]["box"]
            cx = lambda b: (b[0] + b[2]) / 2
            cy = lambda b: (b[1] + b[3]) / 2
            for part, fx, fy in (("中心", cx, cy), ("左の端", lambda b: b[0], cy), ("右の端", lambda b: b[2], cy), ("上の端", cx, lambda b: b[1]), ("下の端", cx, lambda b: b[3])):
                p = (fx(bg), fy(bg)); d = (fx(bk) - fx(b0), fy(bk) - fy(b0))
                add(f"{nm} {part}", "eyelash", p, (p[0] + d[0], p[1] + d[1]), ref=(fx(bk), fy(bk)))
        # 鼻: 点
        # 鼻: 点。横の動きのうち、目の真ん中の動きを超える分(回り込み)には nose.wrap を掛ける(じゅん「鼻が動きすぎ」→ 見本の 6 割)
        if "nose" in rk and "nose" in r0:
            p = g["nose"]; d = (rk["nose"][0] - r0["nose"][0], rk["nose"][1] - r0["nose"][1])
            eye_dx = np.mean([rk[f"eye{sd}"]["c"][0] - r0[f"eye{sd}"]["c"][0] for sd in "LR"])
            dx = eye_dx + src.get("nose", {}).get("wrap", 1.0) * (d[0] - eye_dx)
            add("鼻", "nose", p, (p[0] + dx, p[1] + d[1]), ref=rk["nose"])
        # 口: 見本は開いた口なので、開いた口の上くちびるの真ん中どうしを合わせる。幅は目と目の間の縮みと同じ割合
        mg, mk = g["mouth_open"], rk["mouth"]
        s = (rk["eyeR"]["c"][0] - rk["eyeL"]["c"][0]) / (r0["eyeR"]["c"][0] - r0["eyeL"]["c"][0])
        # mouth.chinRatio[キー]: そのキーでは、閉じ口の線の高さを「口→あご ÷ 正面の口→あご」がこの値になる所に置く(見本の開いた口の上くちびるは使わない)。
        # 下向きの見本は大きく口を開けていて、開いた口どうしで合わせると閉じ口の線があごに寄りすぎた(口→あご 0.49。動画の決まりは 0.62〜0.72)
        my = mk["top"]
        cr = src.get("mouth", {}).get("chinRatio", {}).get(key)
        if cr is not None:
            chin_q = g["chin"][1] + rk["chin"][1] - r0["chin"][1]
            my = chin_q - cr * (g["chin"][1] - g["mouth"]["top"]) - (g["mouth"]["top"] - mg["top"])
        add("口(上くちびるの真ん中)", "mouth_close", (mg["cx"], mg["top"]), (mk["cx"], my), ref=(mk["cx"], mk["top"]))
        hw = mg["w"] / 2
        for sg, nm in ((-1, "口の左の端"), (1, "口の右の端")):
            add(nm, "mouth_close", (mg["cx"] + sg * hw, mg["top"] + 6), (mk["cx"] + sg * hw * s, my + 6), w=0.5)
        # あごの先
        p = g["chin"]; d = (rk["chin"][0] - r0["chin"][0], rk["chin"][1] - r0["chin"][1])
        add("あごの先", "face", p, (p[0] + d[0], p[1] + d[1]), w=2.0, ref=rk["chin"])
        # 輪郭: あごの線(見本の線を、正面どうしのあごの先のずれの分だけ動かして使う)と、髪と肌の境目
        base = np.array(g["chin"]) - np.array(r0["chin"])
        contours[key] = [
            {"name": "あごの線", "layer": "face", "rest": g["jaw_rest"], "ref": rk["jaw"][::2] + base, "w": 0.35, "maxd": 30},
            {"name": "髪と肌の境目", "layer": "front hair", "rest": g["hair_rest"], "ref": hair_edge(rk)[::2], "w": src.get("icp", {}).get("hairW", 0.1), "maxd": 22},
        ]
    return lms, contours


# ---------- 髪の外の輪郭(見本どうし)から、頭についた髪の動きを測る ----------
def hair_outline(det, y_max, pad=6):
    """髪の外の輪郭: 絵のいちばん外の線(行ごとの左右の端・列ごとの上の端)のうち、すぐ内側が髪の色の所。
    見本の枠で切れた所(枠から pad px 以内)と y_max より下は入れない。返り: 点 (n, 2)・外向きの法線 (n, 2)"""
    cls = det["_cls"]; fg = cls != kd.BG; H, W = cls.shape
    hair = ndi.binary_dilation(ndi.binary_closing(cls == kd.HAIR, np.ones((5, 5))), iterations=4)
    x0, y0, x1, y1 = det.get("_frame", (0, 0, W, H))
    pts = set()
    for y in range(max(0, int(y0) + pad), int(min(H, y1 - pad, y_max))):
        xs = np.nonzero(fg[y])[0]
        if len(xs): pts.add((int(xs[0]), y)); pts.add((int(xs[-1]), y))
    for x in range(max(0, int(x0) + pad), int(min(W, x1 - pad))):
        ys = np.nonzero(fg[:, x])[0]
        if len(ys) and ys[0] < y_max: pts.add((x, int(ys[0])))
    P = np.array(sorted(pts), int)
    ok = hair[P[:, 1], P[:, 0]] & (P[:, 0] > x0 + pad) & (P[:, 0] < x1 - pad) & (P[:, 1] > y0 + pad) & (P[:, 1] < y1 - pad)
    gy, gx = np.gradient(ndi.gaussian_filter(fg.astype(float), 2.0))
    n = -np.stack([gx[P[:, 1], P[:, 0]], gy[P[:, 1], P[:, 0]]], 1); n /= np.maximum(1e-6, np.linalg.norm(n, axis=1))[:, None]
    return (P[ok] + 0.5).astype(float), n[ok]


def follow_field(src, refs):
    """頭についた髪(後ろ髪・前髪の外の線・頭のてっぺんの髪)の動きを、見本の髪の外の輪郭から測る。
    土台 = 髪は頭と一緒に動く(目の真ん中の動き × follow.ratio。どこでも同じ)。そこから、正面の見本の輪郭がその向きの見本の輪郭に重なるように、
    小さい格子(follow.outline の cols × rows)で差を解く。合わせるのは輪郭の線に直角な向きだけ(= 外の輪郭の位置は見本どおり)。
    線に沿った向きは土台のまま(= 髪は輪郭に沿って頭と一緒にすべる。垂れた髪が上下で動かなくならないように)。
    返り: ({キー: Warp}, {キー: (土台のままの輪郭の距離の平均, 合わせた後の平均, 後の 95%)})"""
    F = src["follow"]; O = F["outline"]; ymax = F.get("neckY", 440)
    P0, _ = hair_outline(refs["front"], ymax)
    box = O.get("box") or [float(P0[:, 0].min() - 10), float(refs["front"]["_frame"][1]), float(P0[:, 0].max() + 10), float(ymax)]
    mid = lambda r: np.mean([r["eyeL"]["c"], r["eyeR"]["c"]], 0)
    out, stat = {}, {}
    for key, r in refs.items():
        if key == "front": continue
        C, N = hair_outline(r, ymax + 40)
        w = Warp("follow", {"box": box, "cols": O.get("cols", 2), "rows": O.get("rows", 3), "fit": {"smooth": 2, "stretch": 0.5, "ridge": 1.0, **O.get("fit", {})}})
        base = np.zeros((w.n, 2)) + (mid(r) - mid(refs["front"])) * F.get("ratio", 0)
        w.off = base.copy(); tree = cKDTree(C); d0 = tree.query(w.apply(P0))[0]
        # 差 δ(格子の点ごとの横と縦)を、横と縦をまとめて解く: Σ (法線 ·(動かした点 − 見本の線の点))² + なめらかさ。線に沿った向きは、なめらかさ(と、0 に近く)だけで決まる
        fit = w.spec["fit"]; D2, D1 = w.reg(); Wm = w.weights(P0)
        R = np.vstack([np.sqrt(fit["smooth"]) * D2, np.sqrt(fit["stretch"]) * D1, np.sqrt(fit["ridge"]) * np.eye(w.n)])
        Rxy = np.block([[R, np.zeros_like(R)], [np.zeros_like(R), R]])
        for _ in range(O.get("iters", 12)):
            Q = w.apply(P0); d, j = tree.query(Q); ok = d < O.get("maxd", 45); n = N[j][ok]
            A = np.hstack([n[:, :1] * Wm[ok], n[:, 1:] * Wm[ok]])
            b = (n * (C[j][ok] - P0[ok] - Wm[ok] @ base)).sum(1)
            sol = np.linalg.lstsq(np.vstack([A, Rxy]), np.concatenate([b, np.zeros(len(Rxy))]), rcond=None)[0]
            w.off = base + sol.reshape(2, w.n).T
        d1 = tree.query(w.apply(P0))[0]
        out[key] = w; stat[key] = (float(d0.mean()), float(d1.mean()), float(np.percentile(d1, 95)))
    return out, stat


def follow_motion(src, lms, refs=None):
    """頭についた髪が頭と一緒に動く量。返り: ({キー: (点 p, 決め方) → [dx, dy]}, 測った記録)。決め方(止める点の field):
      "outline"(既定) = 見本の髪の外の輪郭から測った場(follow.outline がある時。後ろ髪の塊・頭のてっぺん・前髪のてっぺんの弧。横を向くと顔と逆へ動く)
      "head"          = 目の真ん中の動き × follow.ratio(どこでも同じ。顔と同じ向き)
      "inside"        = 顔と同じ向きに動く(head)が、外の輪郭より外へは出ない(耳より前に垂れる横の房。手前の房は顔について行き、奥の房は輪郭の中に収まる)
    follow.outline が無い時は、どれも head と同じ"""
    F = src.get("follow"); S = {}; cx = (F or {}).get("centerX", 482)
    fields, stat = follow_field(src, refs) if F and F.get("outline") and refs else ({}, {})
    mid = lambda r: np.mean([r["eyeL"]["c"], r["eyeR"]["c"]], 0)
    def make(v, w):
        def f(p, mode="outline"):
            if mode == "head" or w is None: return list(v)
            o = (w.apply(np.array([p], float))[0] - np.array(p, float)).tolist()
            if mode == "inside":
                sg = 1.0 if p[0] >= cx else -1.0
                return [sg * min(sg * v[0], sg * o[0]), v[1]]
            return o
        return f
    for key in list(KEYS) + list(DIAG):
        if key in KEYS:
            eyes = [l for l in lms if l["key"] == key and l["name"] in ("画面左の目 中心", "画面右の目 中心")]
            v = (np.mean([[l["q"][0] - l["p"][0], l["q"][1] - l["p"][1]] for l in eyes], 0) * F["ratio"]).tolist() if F else [0.0, 0.0]
        elif refs and key in refs and F: v = ((mid(refs[key]) - mid(refs["front"])) * F["ratio"]).tolist()
        else: continue
        S[key] = make(v, fields.get(key))
    return S, stat


def hang_q(src, S, info, p, key, layer, mode="outline", s=None):
    """垂れた髪の点(止める点の hang: true)が、その向きで描かれる位置。follow.neckY より上は頭についた髪の動きそのまま、そこから follow.tipY(毛先)で follow.tip 倍まで減らす。
    上を向くと内へ・下を向くと外へ、真ん中からの離れ × follow.spread だけ寄せる。首より下の動きの元は、首の高さでの頭についた髪の動き(場は下の端で止まる)"""
    F = src.get("follow", {}); ay = int(key.split(",")[1]); s = list(S[key](p, mode)) if s is None else list(s)
    # follow.vertical: 垂れた髪の縦の動きは、fromY(目の高さ)から toY(首の高さ)にかけて、見本の輪郭から測った場 → 頭と一緒(目の動き × follow.ratio)へ切り替える。
    # 輪郭の場は、横の輪郭に沿った向き(縦)を測れないので、上向きで首の高さの縦の動きが 0 になり、垂れた髪が上下で動かなくなる(F08 の戻り)
    V = F.get("vertical")
    if V:
        b = float(np.clip((p[1] - V["fromY"]) / (V.get("toY", F.get("neckY", 440)) - V["fromY"]), 0, 1)); b = b * b * (3 - 2 * b)
        s[1] += (S[key](p, "head")[1] - s[1]) * b
    f = float(np.interp(p[1], [F.get("neckY", 440), F.get("tipY", 918)], [1, F.get("tip", 0.25)]))
    t = float(np.clip((p[1] - F.get("neckY", 440)) / (F.get("tipY", 918) - F.get("neckY", 440)), 0, 1))
    spread = -ay * F.get("spread", 0) * t * (p[0] - F.get("centerX", 482))
    # 動きは「正面で描かれる位置」からの差で決める(首より下は body.liftY の分だけ上に描かれている)
    rest_y = p[1] - (1 - info.head_w(layer, np.array([p[1]], float))[0]) * info.rig.get("body", {}).get("liftY", 0)
    return [p[0] + f * s[0] - spread, rest_y + f * s[1]]


_WRAP = {}
def wrap_t(src, info, layer):
    """回り込みの割合の地図(960×960。0 = 外の輪郭 = 見本の輪郭どおり、1 = 頭のデフォーマと同じ動き)。
    丸い頭を横から回した時の、面の上の点の横の動き ∝ √(1 − u²)(u = 真ん中からの離れ ÷ 半径。縁で 0・真ん中で 1)を、輪郭からの深さ d で書いた物:
    t = √(1 − (1 − d / R)²)。d = その絵(正面)の外の輪郭からの距離、R = follow.wrap.r × 目の高さ(follow.vertical.fromY)での絵の幅の半分(絵から測る)"""
    if layer not in _WRAP:
        F = src["follow"]; W = F["wrap"]; a = info.alpha(layer) > 128
        xs = np.nonzero(a[int(F.get("vertical", {}).get("fromY", 290))])[0]; R = W.get("r", 1.0) * (xs.max() - xs.min()) / 2
        d = ndi.distance_transform_edt(np.pad(a, 1))[1:-1, 1:-1]
        # rim px までは 0(外の輪郭の線そのものは見本どおりに置く。縁で急に立ち上がる形は格子で表せず、輪郭がずれる)
        t = np.sqrt(1 - (1 - np.clip((d - W.get("rim", 0)) / R, 0, 1)) ** 2)
        if W.get("pole", True):
            # 頭頂(回転の軸の真上)へ行くほど、横の動きは小さい: 丸い頭を縦の軸で回すと、面の上の点の横の動きは、その高さの輪切りの半径に比例する。
            # 目の高さより上の行は、その行の絵の幅の半分 ÷ R を掛ける(頭頂で 0 に近づく。じゅん「真ん中だから基本ほぼ動かないはず　向きが変わるくらい」F31)
            yy = int(F.get("vertical", {}).get("fromY", 290)); half = np.array([(np.nonzero(r)[0].max() - np.nonzero(r)[0].min()) / 2 if r.any() else 0.0 for r in a])
            k = np.ones(len(half)); k[:yy] = np.clip(half[:yy] / R, 0, 1); pole = ndi.gaussian_filter1d(k, 4)
        else: pole = np.ones(a.shape[0])
        _WRAP[layer] = (t, float(R), pole)
    return _WRAP[layer]


def wrap_q(src, S, info, it, key, parent):
    """頭の後ろにある髪(止める点の field: "wrap")が、その向きで描かれる位置。親(頭のデフォーマ)が解けた後に決める。
    動き = 見本の外の輪郭から測った場 ×(1 − t)+ 親(頭)がその点を動かす量 × t(t = wrap_t。輪郭では見本どおり、中へ入るほど頭と一緒に回り込む)。
    首の高さ follow.neckY より下の点は、真上の首の高さの点の動きを元にする(垂れた髪は根元の動きについて行く)。そこから先(毛先へ減らす・上下で寄せる)は hang_q と同じ"""
    F = src["follow"]; p = it["p"]; pp = [float(np.clip(p[0], 0, 959)), float(min(p[1], F.get("neckY", 440)))]
    Wt = wrap_t(src, info, it["layer"]); t = float(Wt[0][int(pp[1]), int(pp[0])]) * F["wrap"].get("head", 1.0)
    tv = np.array([t * float(Wt[2][int(pp[1])]), t])          # 横だけ、頭頂へ行くほど小さく(縦は今までどおり)
    o = np.array(S[key](pp, "outline")); h = chain(parent, np.array([pp], float))[0] - pp
    return hang_q(src, S, info, p, key, it["layer"], "outline", s=(1 - tv) * o + tv * h)


def def_targets(src, info, items, ax):
    """目印の q(画面の位置)を、デフォーマが出すべき位置に直す(頭について行く割合 w と体のつられを戻す)。返り: (P, 出すべき位置, 重み (n, 2))"""
    P = np.array([i["p"] for i in items], float); Q = np.array([i["q"] for i in items], float)
    out = Q.copy(); wts = np.array([[i["w"] * i.get("wx", 1), i["w"] * i.get("wy", 1)] for i in items], float)
    for layer in {i["layer"] for i in items}:
        m = np.array([i["layer"] == layer for i in items])
        hw = info.head_w(layer, P[m, 1]); body = info.body(P[m], ax)
        if src["parts"][layer].get("body"):
            # 画面の位置 = (頭と体の位置を割合で混ぜた物) + キーフォームの動き → キーフォームの動き = 目標 − 体の分
            out[m] = Q[m] - (1 - hw)[:, None] * (body - P[m])
            continue
        ok = hw > 0.25
        adj = body + (Q[m] - body) / np.where(ok, hw, 1)[:, None]
        out[m] = np.where(ok[:, None], adj, P[m]); wts[m] *= np.where(ok, 1, 0)[:, None]
    return P, out, wts


def hand_landmarks(src, S, info):
    """手の目印。follow: f があると、頭についた髪の動き S × f を足す(止める点は「頭と一緒に動く点」になる)。
    hang: true の止める点(垂れた後ろ髪・前に垂れた横の房)は、f を高さで変える: follow.neckY より上は 1、そこから follow.tipY(毛先)で follow.tip まで減らす。
    さらに上を向くと内へ・下を向くと外へ、真ん中からの離れ × follow.spread だけ寄せる(上を向くと後ろへ引かれ、下を向くと前へ落ちる感じ)"""
    out = []
    for lm in src.get("landmarks", []):
        f = lm.get("follow", 0)
        for key in KEYS:
            if key in lm.get("q", {}): q = lm["q"][key]
            elif key in lm.get("d", {}): sk = S[key](lm["p"], lm.get("field", "outline")); q = [lm["p"][0] + lm["d"][key][0] + f * sk[0], lm["p"][1] + lm["d"][key][1] + f * sk[1]]
            else: continue
            out.append({"name": lm["name"], "layer": lm["layer"], "p": lm["p"], "key": key, "q": q, "w": lm.get("w", 1.0), "wx": lm.get("wx", 1), "wy": lm.get("wy", 1), "ref": lm.get("ref", {}).get(key)})
    for pin in src.get("pins", []):
        f = pin.get("follow", 0)
        if pin.get("grid"):
            # grid { step }: 止める点を、その部品のデフォーマの箱の中に step px おきに自動で置く(箱の端にも置く。格子を細かくした時に点を手で書き直さない)
            x0, y0, x1, y1 = src["deformers"][src["parts"][pin["layer"]]["deformer"]]["box"]; st = pin["grid"]["step"]
            pin = {**pin, "points": [[float(x), float(y)] for y in np.linspace(y0, min(y1, 959), int(round((y1 - y0) / st)) + 1) for x in np.linspace(x0, x1, int(round((x1 - x0) / st)) + 1)]}
        wts = [pin.get("w", 1.0)] * len(pin["points"])
        if pin.get("rim"):
            # rim { step, w }: その部品の絵の外の輪郭の上にも、step px おきに止める点を置く(重み w。輪郭の位置を、中の動きより優先して合わせる)
            e = edge_points(info.alpha(pin["layer"]) > 128); st = pin["rim"]["step"]; seen = {}
            for x, y in e: seen.setdefault((int(x // st), int(y // st)), [float(x), float(y)])
            pin = {**pin, "points": pin["points"] + list(seen.values())}; wts += [pin["rim"].get("w", 1.0)] * len(seen)
        for key in pin.get("keys", list(KEYS)):
            for i, p in enumerate(pin["points"]):
                fm = pin.get("field", "outline"); sk = S[key](p, fm)
                out.append({"name": f"止める点 {pin['layer']} {i}", "layer": pin["layer"], "p": p, "key": key, "q": hang_q(src, S, info, p, key, pin["layer"], fm) if pin.get("hang") else [p[0] + f * sk[0], p[1] + f * sk[1]],
                            "w": wts[i], "wx": pin.get("wx", 1), "wy": pin.get("wy", 1), "pin": True, "follow": f, "hang": bool(pin.get("hang")), "field": fm})
    return out


# ---------- 解く ----------
def build_defs(src):
    defs = {}
    for name, spec in src["deformers"].items():
        defs[name] = Rot(name, spec) if spec["type"] == "rotation" else Warp(name, spec)
    for name, spec in src["deformers"].items():
        defs[name].parent = defs[spec["parent"]] if spec.get("parent") else None
    order = []
    def visit(n):
        if n in order: return
        if src["deformers"][n].get("parent"): visit(src["deformers"][n]["parent"])
        order.append(n)
    for n in defs: visit(n)
    return defs, order


def solve_key(src, info, key, lms, contours, refs, log, S=None):
    defs, order = build_defs(src)
    ax, ay = KEYS[key]
    part_def = lambda layer: src["parts"][layer]["deformer"]
    def under(name, top):
        while name:
            if name == top: return True
            name = src["deformers"][name].get("parent")
        return False

    targets = lambda items: def_targets(src, info, items, ax)

    def fit(items):
        for name in order:
            d = defs[name]; spec = src["deformers"][name]
            if isinstance(d, Rot):
                f = dict(spec.get("forms", {}).get(key, {}))
                if spec.get("auto") == "eyeLine":
                    slope = lambda r: np.degrees(np.arctan2(r["eyeR"]["c"][1] - r["eyeL"]["c"][1], r["eyeR"]["c"][0] - r["eyeL"]["c"][0]))
                    f["angle"] = round(float(slope(refs[key]) - slope(refs["front"])), 2)
                d.form.update(f)
                continue
            from_children = spec.get("fit", {}).get("from") == "children"
            mine = [i for i in items if part_def(i["layer"]) == name or (from_children and under(part_def(i["layer"]), name) and not i.get("pin"))]
            if not mine:
                d.off[:] = 0; continue
            for i in mine:
                if i.get("pin") and i.get("field") == "wrap": i["q"] = wrap_q(src, S, info, i, key, d.parent)
                # field "as:<層>": その層(先に解けるデフォーマの部品)の同じ点と同じ位置に。頭のてっぺんの髪の左右の端・毛先を、後ろ髪の同じ所につなげて、線を切らない(F31)
                if i.get("pin") and str(i.get("field", "")).startswith("as:"):
                    i["q"] = chain(defs[part_def(i["field"][3:])], np.array([i["p"]], float))[0].tolist()
            P, Q, w = targets(mine)
            d.solve(P, inv_chain(d.parent, Q), w)

    pts = [l for l in lms if l["key"] == key]
    fit(pts)
    for it in range(src.get("icp", {}).get("iters", 6)):
        extra = []
        for c in contours.get(key, []):
            d = defs[part_def(c["layer"])]
            cur = chain(d, c["rest"])
            dist, j = cKDTree(cur).query(c["ref"])
            ok = dist < c["maxd"]
            # 手で読んだ目印のまわり(25px)は、手の目印を優先する(輪郭の「いちばん近い点」は別の毛先に引かれることがある)
            hand = np.array([l["p"] for l in pts if l["layer"] == c["layer"] and not l.get("auto") and not l.get("pin")] or [[-999, -999]], float)
            ok &= cKDTree(hand).query(c["rest"][j])[0] > src.get("icp", {}).get("handRadius", 25)
            for jj, t in zip(j[ok], c["ref"][ok]):
                extra.append({"layer": c["layer"], "p": c["rest"][jj], "q": t, "w": c["w"]})
            if it == src.get("icp", {}).get("iters", 6) - 1:
                log.append((key, c["name"], float(dist[ok].mean()), float(np.percentile(dist[ok], 95)), int(ok.sum()), len(ok)))
        fit(pts + extra)
    # 最後の輪郭のずれ(合わせた後)
    res = []
    for c in contours.get(key, []):
        d = defs[part_def(c["layer"])]
        dist, _ = cKDTree(chain(d, c["rest"])).query(c["ref"])
        ok = dist < c["maxd"]
        res.append((c["name"], float(dist[ok].mean()), float(np.percentile(dist[ok], 95)), float(ok.mean())))
    forms = {}
    for name in order:
        d = defs[name]
        forms[name] = dict(d.form) if isinstance(d, Rot) else [round(float(v), 2) for v in d.off.ravel()]
    dbg = [(c["name"], chain(defs[part_def(c["layer"])], c["rest"]), c["ref"]) for c in contours.get(key, [])]
    return forms, res, dbg


# ---------- 斜めのキー(目標の動画から) ----------
DIAG = {"1,1": (1, 1), "1,-1": (1, -1), "-1,1": (-1, 1), "-1,-1": (-1, -1)}
DIAG_NAME = {"1,1": "右上", "1,-1": "右下", "-1,1": "左上", "-1,-1": "左下"}
GOALF = MODEL / "goal_keys.json"


def diag_items(src, info, g, lms, key):
    """斜めのキーでの、目印ごとの「2 軸の足し合わせとの差」(px)。目標の動画の比(goal_keys.json。単位 = 正面の瞳の間)を、
    あいの正面の目と目の間の長さで px に直す。目・口・あご・あごの線(顔の縁の 0.3 より下)は動画で測った値、鼻は口から(差は目の線からの縦の離れに比例する)、
    首の上の端はあごと同じ。ほかの目印(髪・耳・目の高さの顔の縁・止める点)は 0 = 足し合わせのまま"""
    G = json.loads(GOALF.read_text())["ratios"]
    eL, eR = g["eyeL"]["box"], g["eyeR"]["box"]
    E = (eR[0] + eR[2]) / 2 - (eL[0] + eL[2]) / 2
    My = (eL[1] + eL[3] + eR[1] + eR[3]) / 4
    gain = src.get("goal", {}).get("gain", 1.0)
    I = lambda nm: G[nm]["inter"][key] * E * gain
    eye = {"画面左の目": [I("eyeL_x0"), I("eyeL_x1")], "画面右の目": [I("eyeR_x0"), I("eyeR_x1")]}
    # 奥の目(向いた側の目)の外の端は、足し合わせより外へ出さない(外には目の横の房がある。出すと奥の目が房の下に隠れる。じゅん「物理的におかしい」)
    if key.startswith("-"): eye["画面左の目"] = [max(v, 0.0) for v in eye["画面左の目"]]
    else: eye["画面右の目"] = [min(v, 0.0) for v in eye["画面右の目"]]
    chin = [I("chin_x"), I("chin_y")]
    v_mouth = (g["mouth_open"]["top"] - My) / E
    rule = {}
    for nm, (x0, x1) in eye.items():
        rule[f"{nm} 左の端"] = [x0, 0]; rule[f"{nm} 右の端"] = [x1, 0]
        for part in ("中心", "上の端", "下の端"): rule[f"{nm} {part}"] = [(x0 + x1) / 2, 0]
    for nm in ("口(上くちびるの真ん中)", "口の左の端", "口の右の端"): rule[nm] = [I("mouth_x"), 0]
    # 鼻: 口の値 ×(目の線からの縦の離れの比)× nose.wrap。さらに、斜めでの鼻の回り込み(目の真ん中からの横の離れ)が、横のキーの回り込みを超えないようにする
    nose_I = I("mouth_x") * ((g["nose"][1] - My) / E) / v_mouth * src.get("nose", {}).get("wrap", 1.0)
    sxk = f"{key.split(',')[0]},0"
    wrap_of = lambda k: next(l["q"][0] - l["p"][0] for l in lms if l["key"] == k and l["name"] == "鼻") - np.mean([l["q"][0] - l["p"][0] for l in lms if l["key"] == k and l["name"] in ("画面左の目 中心", "画面右の目 中心")])
    w_axis = wrap_of(sxk)
    nose_I = float(np.clip(w_axis + nose_I, -abs(w_axis), abs(w_axis)) - w_axis)
    rule["鼻"] = [nose_I, 0]
    rule["あごの先"] = chin
    for nm in ("首の上の端 左", "首の上の端 右"): rule[nm] = chin
    tmpl = [l for l in lms if l["key"] == "1,0"]
    items = [{"name": l["name"], "layer": l["layer"], "p": l["p"], "w": l["w"] * (2 if l["name"] in rule else 1), "pin": l.get("pin", False), "I": rule.get(l["name"], [0, 0])} for l in tmpl]
    # 顔の輪郭: 目の高さ〜あごの間の 6 行の左右の端。動画で測った 3 行(0・0.3・0.6)の間をつなぎ、0.6 より下はあごの先の値へ寄せる
    fa = info.alpha("face") > 128
    cy = g["chin"][1]
    for k in (0, 0.15, 0.3, 0.45, 0.6, 0.8):
        y = int(round(My + k * (cy - My))); xs = np.nonzero(fa[y])[0]
        for side, x in (("L", float(xs.min()) + 1), ("R", float(xs.max()))):
            # 目の高さの顔の縁は、あいでは横の房の下に隠れている。動画どおりに動かすと房と顔の間が空くので、足し合わせのまま(0)にして、
            # 見えているあごの線(0.3 より下)から動画の値にする。耳も顔の縁と一緒なので足し合わせのまま
            e = [0.0, I(f"edge{side}_0.3"), I(f"edge{side}_0.6"), chin[0]]
            dx = float(np.interp(k, [0, 0.3, 0.6, 1.0], e))
            items.append({"name": f"顔の輪郭 {'左' if side == 'L' else '右'} {k}", "layer": "face", "p": [x, float(y)], "w": 1.0, "wy": 0.2, "I": [dx, 0]})
    return items


def solve_diag(src, key, axis_forms, items, lock_p):
    """斜めのキー = 2 軸の足し合わせ + 差。差は、顔・目・鼻・口・耳・首のデフォーマだけで解く(髪は足し合わせのまま)"""
    defs, order = build_defs(src)
    sx, sy = key.split(",")
    for name in order:
        d = defs[name]; fx, fy = axis_forms[name].get(f"{sx},0"), axis_forms[name].get(f"0,{sy}")
        if isinstance(d, Rot):
            d.form["angle"] = (fx or {}).get("angle", 0) + (fy or {}).get("angle", 0)
        else:
            d.off = np.zeros((d.n, 2)) + (np.array(fx).reshape(-1, 2) if fx else 0) + (np.array(fy).reshape(-1, 2) if fy else 0)
            d.base = d.off.copy()
    part_def = lambda layer: src["parts"][layer]["deformer"]
    for it in items:
        it["add"] = chain(defs[part_def(it["layer"])], np.array([it["p"]], float))[0]      # 足し合わせでの位置
    # 奥の目が目の横の房に隠れないように: 房の内側の線(目の高さ)と奥の目の外の端の重なりが、正面の重なりを超える分だけ、奥の目を内へ寄せる
    far_left = sx.startswith("-")
    side, endname, lockname = ("画面左の目", "画面左の目 左の端", "左の房の内側の線(目の高さ)") if far_left else ("画面右の目", "画面右の目 右の端", "右の房の内側の線(目の高さ)")
    end = next((i for i in items if i["name"] == endname), None)
    if end is not None and lockname in lock_p:
        sg = 1 if far_left else -1
        lock_add = chain(defs[part_def("front hair")], np.array([lock_p[lockname]], float))[0]
        over = sg * (lock_add[0] - (end["add"][0] + end["I"][0])) - sg * (lock_p[lockname][0] - end["p"][0])
        if over > 0:
            for i in items:
                if i["name"].startswith(side): i["I"] = [i["I"][0] + sg * over * (1.0 if i["name"] == endname else 0.5), i["I"][1]]
    for it in items:
        it["q"] = (it["add"] + it["I"]).tolist()
    out = {}
    for name in order:
        d = defs[name]
        mine = [i for i in items if part_def(i["layer"]) == name]
        if isinstance(d, Rot) or name not in src.get("goal", {}).get("deformers", []) or not any(abs(i["I"][0]) + abs(i["I"][1]) > 1e-6 for i in mine): continue
        P = np.array([i["p"] for i in mine], float); Q = np.array([i["q"] for i in mine], float)
        w = np.array([[i["w"] * i.get("wx", 1), i["w"] * i.get("wy", 1)] for i in mine], float)
        d.solve(P, inv_chain(d.parent, Q), w, base=d.base)
        out[name] = [round(float(v), 2) for v in d.off.ravel()]
    return out


# ---------- 斜めのキー(斜めの見本から直接) ----------
def _opening_ref(det, side):
    """見本の目の開いている所(白目+黒目。まつ毛は入れない)の形"""
    cls, img = det["_cls"], det["_img"].astype(int)
    reg = det[f"_eye{side}"]
    ok = (cls == kd.WHITE) | (cls == kd.BLUE) | ((cls == kd.OTHER) & (img[..., 0] - img[..., 2] < 15))     # 白目の影(青みの灰色)は入れ、まつ毛の茶色は入れない
    # 白目と黒目は、黒目の縁の濃い線で切れているので、つないでから穴を埋める。小さい切れ端(まつ毛の先の色など)は捨てる
    m = ndi.binary_fill_holes(ndi.binary_closing(ndi.binary_opening(reg & ok, np.ones((2, 2))), np.ones((7, 7))))
    lab, n = ndi.label(m)
    if n == 0: return None
    sz = ndi.sum(m, lab, range(1, n + 1))
    return np.isin(lab, [i + 1 for i in range(n) if sz[i] >= max(30, 0.15 * sz.max())])


def lid_points(mask):
    """目の開いている所の、上まぶた・下まぶたの線の上の点(横の 15・35・50・65・85% の所)"""
    xs = np.nonzero(mask.any(0))[0]; x0, x1 = xs.min(), xs.max() + 1
    out = {}
    for f in (0.15, 0.35, 0.5, 0.65, 0.85):
        x = int(round(x0 + f * (x1 - x0 - 1))); col = np.nonzero(mask[:, max(0, x - 1):x + 2].any(1))[0]
        out[f"上まぶた {int(f * 100)}%"] = (x + 0.5, float(col.min())); out[f"下まぶた {int(f * 100)}%"] = (x + 0.5, float(col.max() + 1))
    return out


def solve_diag_ref(src, info, key, axis_forms, g, lms, r0, rk, lock_p, S=None):
    """斜めのキーを、斜めの見本から直接解く。上下・左右のキーは使うだけで、解き直さない。
      1. 頭の動く量: 見本の目の真ん中の動きを、横のキーと縦のキーの目の真ん中の動きの足し合わせで表す(横 rx 倍 + 縦 ry 倍)。
         全部のデフォーマの土台 = 横のキーの形 × rx + 縦のキーの形 × ry(髪・耳・首・止める点はこの土台のまま)
      2. 顔・目・鼻・口・首は、土台からの差を、見本の目印で解く: 目の箱(中心と 4 辺)・上まぶたと下まぶたの線(片目 10 点)・あごの先・あごの線・鼻・口の高さ
      3. diag.position が "additive" の時は、頭の動く量は足し合わせのまま(rx = ry = 1)にして、見本の形だけを写す"""
    defs, order = build_defs(src)
    sx, sy = key.split(",")
    DG = src.get("diag", {})
    part_def = lambda layer: src["parts"][layer]["deformer"]
    eyec = lambda k: np.mean([[l["q"][0] - l["p"][0], l["q"][1] - l["p"][1]] for l in lms if l["key"] == k and l["name"] in ("画面左の目 中心", "画面右の目 中心")], 0)
    mid = lambda r: np.mean([r["eyeL"]["c"], r["eyeR"]["c"]], 0)
    dref = mid(rk) - mid(r0)
    dX, dY = eyec(f"{sx},0"), eyec(f"0,{sy}")
    rx, ry = np.linalg.solve(np.stack([dX, dY], 1), dref)
    shift = np.zeros(2)
    if DG.get("position", "ref") == "additive":
        shift = (dX + dY) - dref; rx = ry = 1.0
    slope = lambda r: np.degrees(np.arctan2(r["eyeR"]["c"][1] - r["eyeL"]["c"][1], r["eyeR"]["c"][0] - r["eyeL"]["c"][0]))
    for name in order:
        d = defs[name]; fx, fy = axis_forms[name].get(f"{sx},0"), axis_forms[name].get(f"0,{sy}")
        if isinstance(d, Rot):
            d.form["angle"] = round(float(slope(rk) - slope(r0)), 2) if src["deformers"][name].get("auto") == "eyeLine" else rx * (fx or {}).get("angle", 0) + ry * (fy or {}).get("angle", 0)
        else:
            d.off = np.zeros((d.n, 2)) + (rx * np.array(fx).reshape(-1, 2) if fx else 0) + (ry * np.array(fy).reshape(-1, 2) if fy else 0)
            # diag.spread { デフォーマ: 倍率 }: 縦のキーの「左右への広げ」(行ごとの横のずれ − その行の平均)だけは、ry 倍でなく この倍率で入れる。
            # 首: 上向きで広げた首の幅が、斜め上で ry(0.67)倍に細るのを防ぐ(じゅん「斜め上になると…ただの上より細く見える」F07)
            sp = DG.get("spread", {}).get(name)
            if sp is not None and fy:
                Fy = np.array(fy, float).reshape(d.rows + 1, d.cols + 1, 2); wide = Fy[..., 0] - Fy[..., 0].mean(1, keepdims=True)
                d.off[:, 0] += ((sp - ry) * wide).ravel()
            # diag.spreadX { デフォーマ: { 斜めのキー: 倍率 } }: 横のキーの「左右への広げ」を、その斜めのキーでは rx 倍でなく この倍率で入れる
            # (首: 斜め上は上向きの広げだけで見本の幅になるので、横向きの広げを重ねない = 0)
            spx = DG.get("spreadX", {}).get(name, {}).get(key)
            if spx is not None and fx:
                Fx = np.array(fx, float).reshape(d.rows + 1, d.cols + 1, 2); wide = Fx[..., 0] - Fx[..., 0].mean(1, keepdims=True)
                d.off[:, 0] += ((spx - rx) * wide).ravel()
            d.base = d.off.copy()
    # 目印: 横のキーの目印の一覧を型にして(名前・点・重み)、見本から決まる物は「見本の中での動き」を目標に、ほかは土台のまま
    tmpl = [l for l in lms if l["key"] == "1,0"]
    items = [{"name": l["name"], "layer": l["layer"], "p": l["p"], "w": l["w"], "pin": l.get("pin", False), "abs": None, "follow": l.get("follow", 0), "hang": l.get("hang", False), "field": l.get("field", "outline")} for l in tmpl]
    # 手の目印の dDiag { 斜めのキー: [dx, dy] }: その斜めのキーでだけ、土台(横のキー × rx + 縦のキー × ry)からこの分ずらす。横のキーに無い目印は、ここで足す
    # (首のつなぎ目: 斜め上の見本は、あごの線の下に首が広く付く。横と上のキーの足し合わせでは出ない形。じゅん「ここが大事だからね」F07)
    for lm in src.get("landmarks", []):
        if key in lm.get("dDiag", {}) and lm["name"] not in {i["name"] for i in items}:
            items.append({"name": lm["name"], "layer": lm["layer"], "p": lm["p"], "w": lm.get("w", 1.0), "pin": False, "abs": None, "follow": 0, "hang": False, "field": "outline"})
    by = {i["name"]: i for i in items}
    tgt = lambda p, a, b: [p[0] + b[0] - a[0] + shift[0], p[1] + b[1] - a[1] + shift[1]]      # あいの正面の点 + 見本の中での動き
    split = info.rig["eyes"]["sideSplitX"]; white = info.alpha("eyewhite") > 128
    for side, nm in (("L", "画面左の目"), ("R", "画面右の目")):
        b0, bk, bg = r0[f"eye{side}"]["box"], rk[f"eye{side}"]["box"], g[f"eye{side}"]["box"]
        cx = lambda b: (b[0] + b[2]) / 2
        cy = lambda b: (b[1] + b[3]) / 2
        for part, fxn, fyn in (("中心", cx, cy), ("左の端", lambda b: b[0], cy), ("右の端", lambda b: b[2], cy), ("上の端", cx, lambda b: b[1]), ("下の端", cx, lambda b: b[3])):
            by[f"{nm} {part}"]["abs"] = tgt((fxn(bg), fyn(bg)), (fxn(b0), fyn(b0)), (fxn(bk), fyn(bk)))
        o0, ok_ = _opening_ref(r0, side), _opening_ref(rk, side)
        m = white.copy(); m[:, split:] = False if side == "L" else m[:, split:]
        if side == "R": m[:, :split] = False
        if o0 is not None and ok_ is not None:
            P0, PK, PG = lid_points(o0), lid_points(ok_), lid_points(m)
            # 1 点だけ飛んだ値(まつ毛や光の点を拾った所)は、同じまぶたの点の中央の動きから 8px までに丸める
            for lid in ("上まぶた", "下まぶた"):
                names = [n_ for n_ in PG if n_.startswith(lid)]
                mv = np.array([[PK[n_][0] - P0[n_][0], PK[n_][1] - P0[n_][1]] for n_ in names]); med = np.median(mv, 0)
                mv = med + np.clip(mv - med, -8, 8)
                for n_, d_ in zip(names, mv):
                    p_ = PG[n_]
                    items.append({"name": f"{nm} {n_}", "layer": "eyewhite", "p": list(p_), "w": DG.get("lidW", 1.0), "pin": False, "abs": [p_[0] + d_[0] + shift[0], p_[1] + d_[1] + shift[1]]})
    chin = by["あごの先"]; chin["abs"] = tgt(chin["p"], r0["chin"], rk["chin"]); chin["w"] *= 2
    if "nose" in rk and "nose" in r0:
        p = by["鼻"]["p"]; d = (rk["nose"][0] - r0["nose"][0], rk["nose"][1] - r0["nose"][1])
        by["鼻"]["abs"] = [p[0] + dref[0] + src.get("nose", {}).get("wrap", 1.0) * (d[0] - dref[0]) + shift[0], p[1] + d[1] + shift[1]]
    for it in items:
        it["add"] = chain(defs[part_def(it["layer"])], np.array([it["p"]], float))[0]
    # 口・(見本で拾えなかった)鼻: 縦は見本の閉じ口の線の動き、横は「目の真ん中 → あごの先」の線の上に(目の線からの縦の離れで比例)
    Mg = np.mean([by["画面左の目 中心"]["abs"], by["画面右の目 中心"]["abs"]], 0)
    Mb = np.mean([by["画面左の目 中心"]["add"], by["画面右の目 中心"]["add"]], 0)
    shear = (chin["abs"][0] - Mg[0]) - (chin["add"][0] - Mb[0])               # あごの先が、土台より横へどれだけ出るか(目の真ん中から見て)
    My0 = np.mean([by["画面左の目 中心"]["p"][1], by["画面右の目 中心"]["p"][1]])
    vfrac = lambda it: (it["p"][1] - My0) / (chin["p"][1] - My0)
    mdy = (rk["mouth"]["top"] - r0["mouth"]["top"]) if "mouth" in rk and "mouth" in r0 else None
    for nm in ("口(上くちびるの真ん中)", "口の左の端", "口の右の端"):
        it = by[nm]
        it["abs"] = [it["add"][0] + (Mg[0] - Mb[0]) + shear * vfrac(it), (it["p"][1] + mdy + shift[1]) if mdy is not None else it["add"][1] + (Mg[1] - Mb[1])]
    if by["鼻"]["abs"] is None:
        it = by["鼻"]; it["abs"] = [it["add"][0] + (Mg[0] - Mb[0]) + shear * vfrac(it), it["add"][1] + (Mg[1] - Mb[1])]
    for nm in ("首の上の端 左", "首の上の端 右"):
        if nm in by: by[nm]["abs"] = [by[nm]["add"][0] + chin["abs"][0] - chin["add"][0], by[nm]["add"][1] + chin["abs"][1] - chin["add"][1]]
    for lm in src.get("landmarks", []):
        dd = lm.get("dDiag", {}).get(key)
        if dd is not None: by[lm["name"]]["abs"] = [by[lm["name"]]["add"][0] + dd[0], by[lm["name"]]["add"][1] + dd[1]]
    # 奥の目が房に隠れないように(房の内側の線との重なりが正面を超える分だけ内へ)
    far_left = sx.startswith("-")
    side, endname, lockname = ("画面左の目", "画面左の目 左の端", "左の房の内側の線(目の高さ)") if far_left else ("画面右の目", "画面右の目 右の端", "右の房の内側の線(目の高さ)")
    if lockname in lock_p:
        sg = 1 if far_left else -1; end = by[endname]
        lock_add = chain(defs[part_def("front hair")], np.array([lock_p[lockname]], float))[0]
        over = sg * (lock_add[0] - end["abs"][0]) - sg * (lock_p[lockname][0] - end["p"][0])
        if over > 0:
            for i in items:
                if i["name"].startswith(side) and i["abs"] is not None: i["abs"] = [i["abs"][0] + sg * over * (1.0 if i["name"] == endname else 0.5), i["abs"][1]]
    for it in items:
        it["q"] = list(it["abs"]) if it["abs"] is not None else it["add"].tolist()
    # 頭についた髪(止める点の follow / hang)は、斜めの見本の髪の外の輪郭から測った動きへ。
    # 土台(横のキー × rx + 縦のキー × ry)に、「斜めの見本で測った髪の動き − (横の動き × rx + 縦の動き × ry)」を足す
    # (そのキーで止めていない点 = 下向きで前髪ごとすべる所などは、土台のすべりを残したまま、輪郭の差だけが入る)
    fol = [it for it in items if it["pin"] and (it["hang"] or it["follow"]) and it["field"] != "wrap"] if S is not None and key in S and src.get("follow", {}).get("outline") else []
    if fol:
        def move(it, k):
            p_ = it["p"]
            if it["hang"]:
                q_ = hang_q(src, S, info, p_, k, it["layer"], it["field"]); r_ = hang_q(src, {k: (lambda _p, _m="outline": [0.0, 0.0])}, info, p_, k, it["layer"])
                return np.array(q_) - np.array(r_) + [r_[0] - p_[0], 0]            # 髪の動き + 上下で寄せる分(spread)
            return it["follow"] * np.array(S[k](p_, it["field"]))
        # diag.absFollow [層]: その層の止める点は、土台(親の斜めの形を通した位置)に差を足すのでなく、斜めの見本の輪郭から測った動きそのものを目標にする(正面の位置 + 動き)。
        # 頭のデフォーマの子にした部品(頭のてっぺんの髪)は、土台に親の斜めの形(頭の回転 headRoll は斜めの見本から直接決まり、横 × rx + 縦 × ry にならない)が入るので、
        # 差を足すやり方だと、その回転の差 × 支点からの距離ぶん横へずれる(F31。右下で頭のてっぺんの髪が −17px = 顔と逆へ。親なしの時は +2px)
        absf = set(DG.get("absFollow", []))
        for it in fol:
            hw = 1.0 if src["parts"][it["layer"]].get("body") else float(info.head_w(it["layer"], np.array([it["p"][1]], float))[0])
            if hw <= 0.25: continue
            if it["layer"] in absf and hw == 1.0:
                it["q"] = (np.array(it["p"], float) + move(it, key)).tolist(); it["fromOutline"] = True; continue
            dlt = move(it, key) - rx * move(it, f"{sx},0") - ry * move(it, f"0,{sy}")
            it["q"] = (it["add"] + dlt / hw).tolist(); it["fromOutline"] = True
    # あごの線: 見本の線(正面どうしのあごの先のずれの分だけ動かす)に、いちばん近い点どうしを合わせ直しながら解く
    jaw_ref = rk["jaw"][::2] + (np.array(g["chin"]) - np.array(r0["chin"])) + shift
    solve_for = [n for n in order if n in DG.get("deformers", src.get("goal", {}).get("deformers", [])) and not isinstance(defs[n], Rot)]
    # 前髪: 手で読んだ目印(分け目・切れ目・先・房の内側の線)は斜めの見本では読んでいないので、土台の位置を弱い目安にして、
    # 見本の「髪と肌の境目」(前髪の先・横の房の内側の線。自動で拾う)に合わせる
    for it in items:
        if it["layer"] == "front hair" and not it["pin"] and it["abs"] is None: it["w"] = DG.get("hairPriorW", 0.3)
    hair_ref = hair_edge(rk)[::2] + shift
    def fit(extra):
        for name in solve_for:
            d = defs[name]
            mine = [i for i in items + extra if part_def(i["layer"]) == name]
            if not mine: continue
            # 頭の後ろにある髪(field: "wrap")は、親(頭)が解けた後に、斜めの見本の輪郭と親の動きから目標を決める(上下左右のキーと同じ決まり)
            for i in mine:
                if i.get("pin") and str(i.get("field", "")).startswith("as:"):
                    i["q"] = chain(defs[part_def(i["field"][3:])], np.array([i["p"]], float))[0].tolist()
            wr = [i for i in mine if i.get("pin") and i.get("field") == "wrap"]
            for i in wr: i["q"] = wrap_q(src, S, info, i, key, d.parent); i["fromOutline"] = True
            if wr:
                P_, Q_, w_ = def_targets(src, info, wr, int(sx)); wid = {id(i) for i in wr}; rest = [i for i in mine if id(i) not in wid]
                P = np.vstack([P_] + ([np.array([i["p"] for i in rest], float)] if rest else [])); Q = np.vstack([Q_] + ([np.array([i["q"] for i in rest], float)] if rest else []))
                w = np.vstack([w_] + ([np.array([[i["w"] * i.get("wx", 1), i["w"] * i.get("wy", 1)] for i in rest], float)] if rest else []))
            else:
                P = np.array([i["p"] for i in mine], float); Q = np.array([i["q"] for i in mine], float)
                w = np.array([[i["w"] * i.get("wx", 1), i["w"] * i.get("wy", 1)] for i in mine], float)
            d.solve(P, inv_chain(d.parent, Q), w, base=d.base)
    fit([])
    stat = {}
    for _ in range(src.get("icp", {}).get("iters", 6)):
        cur = chain(defs[part_def("face")], g["jaw_rest"])
        dist, j = cKDTree(cur).query(jaw_ref); okm = dist < 30
        extra = [{"layer": "face", "p": g["jaw_rest"][jj], "q": t, "w": 0.35} for jj, t in zip(j[okm], jaw_ref[okm])]
        stat["あごの線"] = (float(dist[okm].mean()), float(np.percentile(dist[okm], 95)))
        if "frontHair" in solve_for:
            curh = chain(defs[part_def("front hair")], g["hair_rest"])
            dh, jh = cKDTree(curh).query(hair_ref); okh = dh < 22
            extra += [{"layer": "front hair", "p": g["hair_rest"][jj], "q": t, "w": src.get("icp", {}).get("hairW", 0.1)} for jj, t in zip(jh[okh], hair_ref[okh])]
            stat["髪と肌の境目"] = (float(dh[okh].mean()), float(np.percentile(dh[okh], 95)))
        fit(extra)
    forms = {}
    for name in order:
        d = defs[name]
        forms[name] = {"angle": d.form["angle"], "dx": 0, "dy": 0, "scale": 1} if isinstance(d, Rot) else [round(float(v), 2) for v in d.off.ravel()]
    info_ = {"輪郭": stat, "rx": float(rx), "ry": float(ry), "見本の目の真ん中の動き": [round(float(v), 1) for v in dref], "横のキー": [round(float(v), 1) for v in dX], "縦のキー": [round(float(v), 1) for v in dY]}
    return forms, items, info_


async def build(args):
    src = json.loads(SRC.read_text())
    info = RigInfo()
    def read_ref(f, key=None):
        arr = kd.load_ref(ROOT / f, kd.ref_map(src["refs"], key))
        d = kd.detect(arr); d["_img"] = arr
        m = kd.ref_map(src["refs"], key); W_, H_ = Image.open(ROOT / f).size
        d["_frame"] = [m[2], m[3], m[2] + W_ * m[0], m[3] + H_ * m[1]]          # 見本の絵が置かれた範囲(ここで切れた輪郭は使わない)
        d.update(src["refs"].get("manual", {}).get(key, {}))
        return d
    refs = {"front": read_ref(src["refs"]["front"])}
    for key, f in src["refs"]["keys"].items(): refs[key] = read_ref(f, key)
    for key, f in src["refs"].get("diag", {}).items(): refs[key] = read_ref(f, key)
    async with Page() as pg:
        g = await rig_rest(pg, info)
    lms, contours = auto_landmarks(src, g, refs)
    # adjust: 自動の目印の目標を手で少し直す([{ name, key, dq: [dx, dy], why }])
    for adj in src.get("adjust", []):
        hit = [l for l in lms if l["name"] == adj["name"] and l["key"] == adj["key"]]
        assert hit, f"adjust の相手が無い: {adj['name']} {adj['key']}"
        for l in hit: l["q"] = [l["q"][0] + adj["dq"][0], l["q"][1] + adj["dq"][1]]
    S, fstat = follow_motion(src, lms, refs)
    if src.get("follow", {}).get("outline"):
        print("頭についた髪の動き(見本の髪の外の輪郭から測った場。px)。所 = 左上の弧 / 右上の弧 / 左の横(目の高さ) / 右の横 / 左の首の高さ / 右の首の高さ。かっこ = 見本どうしの輪郭の距離 土台(目の動き × ratio)のまま → 合わせた後(平均)")
        spots = [(330, 150), (634, 150), (300, 290), (664, 290), (270, 430), (694, 430)]
        for k in S:
            print(f"  {KEY_NAME[k]}: " + " / ".join("({:+.0f}, {:+.0f})".format(*S[k](list(p))) for p in spots) + (f"  ({fstat[k][0]:.1f} → {fstat[k][1]:.1f}px)" if k in fstat else "  (見本なし: 目の動き × ratio)"))
    elif src.get("follow"): print("頭についた髪の動き(目の動き ×", src["follow"]["ratio"], "):", {KEY_NAME[k]: [round(v, 1) for v in S[k]([482, 300])] for k in S})
    lms += hand_landmarks(src, S, info)
    # lock.farMargin: 横を向いた時、奥の側の「房の内側の線」(目の横の房の、顔の側の線)を、奥の目の外の端からこの幅(目の箱の幅に対する比)だけ外へ置く。
    # 房を顔と一緒に回して、奥の目と頬が房の下にもぐらないようにする(じゅん「横向くと目のよこの髪の毛に顔が隠れる」「物理的におかしい」)。手で d を書いた向きはそのまま
    LK = src.get("lock")
    if LK:
        for key, far, endname, sg, eye in (("-1,0", "左の房の内側の線", "画面左の目 左の端", -1, "eyeL"), ("1,0", "右の房の内側の線", "画面右の目 右の端", 1, "eyeR")):
            end = next((l for l in lms if l["key"] == key and l["name"] == endname), None)
            base = next((x for x in src["landmarks"] if x["name"] == far + "(目の高さ)"), None)
            if end is None or base is None: continue
            dx = (end["q"][0] + sg * LK["farMargin"] * g[eye]["w"]) - base["p"][0]
            dy = end["q"][1] - end["p"][1]
            for lm in src["landmarks"]:
                if lm["name"].startswith(far) and key not in lm.get("d", {}) and key not in lm.get("q", {}):
                    lms.append({"name": lm["name"], "layer": lm["layer"], "p": lm["p"], "key": key, "q": [lm["p"][0] + dx, lm["p"][1] + dy], "w": lm.get("w", 1.0), "wx": 1, "wy": 1, "ref": None})
    lms = [l for l in lms if l["layer"] in src["parts"] and src["parts"][l["layer"]].get("deformer")]
    out = {"_doc": "tools/kf_tool.py build が keyforms.src.json と見本から解いて書く。手で直さない(直すのは keyforms.src.json)",
           "deformers": {}, "parts": src["parts"]}
    for name, spec in src["deformers"].items():
        o = {k: spec[k] for k in ("extrap", "straight") if k in spec}      # runtime/deformers.js の warpAt が読む(箱の外へ伸ばす・縁をまっすぐな線より内に入れない)。src に書いてある時だけ写す
        o.update({k: spec[k] for k in ("type", "parent", "box", "cols", "rows", "pivot") if k in spec})
        o["forms"] = {k: v for k, v in spec.get("forms", {}).items()} if spec["type"] != "rotation" else {}
        out["deformers"][name] = o
    log, cres = [], {}
    for key in KEYS:
        forms, cres[key], dbg = solve_key(src, info, key, lms, contours, refs, log, S)
        if args.debug:
            from PIL import ImageDraw
            im = Image.fromarray(kd.load_ref(ROOT / src["refs"]["keys"][key], kd.ref_map(src["refs"], key))).convert("RGB")
            im = Image.blend(im, Image.new("RGB", im.size, (255, 255, 255)), 0.5); dr = ImageDraw.Draw(im)
            for name, cur, ref in dbg:
                for x, y in ref: dr.point((x, y), fill=(255, 0, 0))
                for x, y in cur: dr.point((x, y), fill=(0, 0, 255))
            for l in lms:
                if l["key"] == key and not l.get("pin"): dr.ellipse([l["q"][0] - 2, l["q"][1] - 2, l["q"][0] + 2, l["q"][1] + 2], outline=(0, 160, 0))
            im.crop((290, 50, 680, 500)).resize((780, 900), Image.LANCZOS).save(f"{args.debug}/icp_{key.replace(',', '_')}.png")
        for name, f in forms.items():
            if isinstance(f, dict):
                if any(abs(f[k] - {"angle": 0, "dx": 0, "dy": 0, "scale": 1}[k]) > 1e-9 for k in f): out["deformers"][name]["forms"][key] = f
            elif any(abs(v) > 0.005 for v in f):
                out["deformers"][name]["forms"][key] = f
    # --symmetric: 左右の形を「横 a と、左右を裏返した横 b の真ん中」にそろえる(見本 2 枚は向きの大きさが違うので、既定はそろえない)
    if args.symmetric:
        for name, o in out["deformers"].items():
            fa, fb = o["forms"].get("1,0"), o["forms"].get("-1,0")
            if o["type"] == "rotation":
                ang = ((fa or {}).get("angle", 0) - (fb or {}).get("angle", 0)) / 2
                o["forms"]["1,0"], o["forms"]["-1,0"] = {"angle": round(ang, 2)}, {"angle": round(-ang, 2)}
                continue
            n = (o["cols"] + 1) * (o["rows"] + 1) * 2
            A = np.array(fa or [0] * n).reshape(o["rows"] + 1, o["cols"] + 1, 2); B = np.array(fb or [0] * n).reshape(o["rows"] + 1, o["cols"] + 1, 2)
            mirror = lambda F: F[:, ::-1] * [-1, 1]
            S = (A + mirror(B)) / 2
            o["forms"]["1,0"] = [round(float(v), 2) for v in S.ravel()]; o["forms"]["-1,0"] = [round(float(v), 2) for v in mirror(S).ravel()]
    # 斜めのキー: 斜めの見本(refs.diag)がある向きは、見本から直接解く。見本の無い向きは、目標の動画から取り出した「足し合わせとの差」を足す
    # (goal_keys.json がある時だけ。どちらも無い向きは 2 軸の足し合わせのまま)。
    # 前は、この段まるごとが goal_keys.json のある時だけ動いた = 動画の解析をしていないキャラでは、斜めの見本があっても黙って飛ばされていた
    diag_lms = []
    have_goal = GOALF.exists() and src.get("goal", {}).get("use", True)
    if have_goal or any(key in refs for key in DIAG):
        axis_forms = {name: dict(o["forms"]) for name, o in out["deformers"].items()}
        for key in DIAG:
            lock_p = {l["name"]: l["p"] for l in lms if "房の内側の線(目の高さ)" in l["name"]}
            if key in refs:
                # 斜めの見本がある向きは、見本から直接解く(動画の差は使わない)
                forms, items, inf = solve_diag_ref(src, info, key, axis_forms, g, lms, refs["front"], refs[key], lock_p, S)
                print(f"斜め {KEY_NAME[key]}: 輪郭(見本の線までの距離 平均 / 95%)" + "・".join(f" {n} {m:.1f} / {p95:.1f}px" for n, (m, p95) in inf["輪郭"].items()))
                print(f"斜め {KEY_NAME[key]}: 頭の動く量 = 横のキー × {inf['rx']:.2f} + 縦のキー × {inf['ry']:.2f}(見本の目の真ん中の動き {inf['見本の目の真ん中の動き']}・横のキー {inf['横のキー']}・縦のキー {inf['縦のキー']})")
                for name, f in forms.items(): out["deformers"][name]["forms"][key] = f
                diag_lms += [{"name": i["name"], "layer": i["layer"], "p": i["p"], "key": key, "q": i["q"], "w": i["w"], "pin": i.get("pin", False), "fromRef": i["abs"] is not None} for i in items]
                continue
            if not have_goal:
                print(f"斜め {KEY_NAME[key]}: 斜めの見本も、動画の差(goal_keys.json)も無い → 2 軸の足し合わせのまま")
                continue
            items = diag_items(src, info, g, lms, key)
            for name, f in solve_diag(src, key, axis_forms, items, lock_p).items(): out["deformers"][name]["forms"][key] = f
            diag_lms += [{"name": i["name"], "layer": i["layer"], "p": i["p"], "key": key, "q": i["q"], "w": i["w"], "pin": i.get("pin", False), "inter": [round(v, 2) for v in i["I"]]} for i in items]
    # 手で書いた形(forms)はそのまま優先
    for name, spec in src["deformers"].items():
        for k, v in spec.get("forms", {}).items():
            out["deformers"][name]["forms"][k] = v
    # refs.mirror { 作るキー: 元のキー }: 左右対称のキャラは、片側の見本から解いた形を左右に裏返して反対側のキーにする(見本も手の目印も片側だけでよい)。
    # じゅん「反転したほうが間違いない」「右上 右 右下を作れば左右は全部反転でいける」(F19)。裏返す軸は refs.mirrorX(省くと rig.json の head.center の x)。
    # デフォーマの格子は軸について左右対称に置いておく(ずれている分だけ、裏返した形も横にずれる)
    MIR = src["refs"].get("mirror", {}); cx = src["refs"].get("mirrorX", info.rig["head"]["center"][0]); all_l = lms + diag_lms
    if MIR:
        def mirror_form(o, f):
            if o["type"] == "rotation": return {**f, "angle": -f.get("angle", 0), "dx": -f.get("dx", 0)}
            F_ = np.array(f, float).reshape(o["rows"] + 1, o["cols"] + 1, 2)
            return [round(float(v), 2) for v in (F_[:, ::-1] * [-1, 1]).ravel()]
        mp = lambda q: [2 * cx - q[0], q[1]]
        all_l = [l for l in all_l if l["key"] not in MIR]; add = []
        for key, partner in MIR.items():
            for name, o in out["deformers"].items():
                if partner in o["forms"]: o["forms"][key] = mirror_form(o, o["forms"][partner])
                else: o["forms"].pop(key, None)
                if o["type"] != "rotation": print(f"反転 {KEY_NAME[key]} ← {KEY_NAME[partner]}: {name} の格子の真ん中 x = {(o['box'][0] + o['box'][2]) / 2:.0f}(軸 {cx})") if abs((o["box"][0] + o["box"][2]) / 2 - cx) > 3 else None
            add += [{**l, "name": l["name"] + "(反転)", "key": key, "p": mp(l["p"]), "q": mp(l["q"]), **({"ref": mp(l["ref"])} if l.get("ref") else {})} for l in all_l if l["key"] == partner]
            if partner in cres: cres[key] = cres[partner]
        all_l += add
    diag_vertical(src, out)
    OUT.write_text(_dump_out(out))
    # 止める点(pin)は数が多い(格子で自動に置く物は千個を超える)ので 1 行に 1 個、ほかの目印は今までどおりの書き方
    import textwrap
    def _r(v): return [round(float(x), 2) for x in v] if isinstance(v, (list, tuple, np.ndarray)) else v
    ent = [json.dumps({k: _r(v) for k, v in l.items()}, ensure_ascii=False, separators=(",", ":")).join(["  ", ""]) if l.get("pin") else
           textwrap.indent(json.dumps({k: (v if not isinstance(v, np.ndarray) else v.tolist()) for k, v in l.items()}, ensure_ascii=False, indent=1), "  ") for l in all_l]
    cont = json.dumps({key: [{"name": n, "mean": round(m, 2), "p95": round(p, 2), "used": round(u, 2)} for n, m, p, u in cres[key]] for key in cres}, ensure_ascii=False, indent=1)
    (MODEL / "keyforms.targets.json").write_text('{\n "landmarks": [\n' + ",\n".join(ent) + '\n ],\n "contours": ' + textwrap.indent(cont, " ").lstrip() + "\n}\n")
    print("書いた:", OUT.relative_to(ROOT), f"({OUT.stat().st_size} bytes)")
    await check(args)


def _dump_out(out):
    return json.dumps(out, ensure_ascii=False, separators=(",", ":")).replace('},"', '},\n"').replace('],"', '],\n"') + "\n"


def diag_vertical(src, out):
    """diag.vertical { 斜めのキー: 割合 }: その斜めのキーの「縦の動き」だけを、2 軸(横のキー + 縦のキー)の足し合わせへ寄せる(1 = 縦は足し合わせそのもの)。横の動き・頭の回転は見本から解いたまま。
    斜め下の見本は、下向きの見本より頭が縦に長い(てっぺんは動かず、あごだけ下がる)。そのまま解くと、斜め下だけ頭が伸びる(じゅん「斜め下向いたときに髪の毛と顔が伸びる」F51 → 比べ動画で「C 伸びなし」= 1)。
    diag.verticalKeep [デフォーマ] = 形をそのまま残すデフォーマ(目: 斜め下の目の形は、斜めの見本から解いた形で じゅんの OK がある。F16)。親の縦の動きの平均だけ受ける。
    入れた割合は cubism.json の _diagVertical に書く(同じ形に 2 回かけないための印)"""
    DG = src.get("diag", {}); DV = DG.get("vertical", {}); keep = DG.get("verticalKeep", []); D = out["deformers"]
    def sample(o, dy, x, y):      # デフォーマ o の格子の値 dy(行 × 列)を、点 (x, y) で読む(箱の外は端の値)
        x0, y0, x1, y1 = o["box"]; u = np.clip((x - x0) / (x1 - x0), 0, 1) * o["cols"]; v = np.clip((y - y0) / (y1 - y0), 0, 1) * o["rows"]
        i = np.minimum(u.astype(int), o["cols"] - 1); j = np.minimum(v.astype(int), o["rows"] - 1); fu = u - i; fv = v - j
        return dy[j, i] * (1 - fu) * (1 - fv) + dy[j, i + 1] * fu * (1 - fv) + dy[j + 1, i] * (1 - fu) * fv + dy[j + 1, i + 1] * fu * fv
    for key, t in DV.items():
        ax, ay = key.split(","); delta = {}
        for name, o in D.items():
            if o.get("type") == "rotation" or key not in o["forms"] or name in keep: continue
            f = np.array(o["forms"][key], float); z = np.zeros_like(f); a = np.array(o["forms"].get(f"{ax},0", z), float); b = np.array(o["forms"].get(f"0,{ay}", z), float)
            d = (a[1::2] + b[1::2] - f[1::2]) * t; f[1::2] += d; o["forms"][key] = [round(float(v), 2) for v in f]; delta[name] = d.reshape(o["rows"] + 1, o["cols"] + 1)
        # verticalKeep [デフォーマ]: 形(じゅんが OK した斜めの形)をそのまま残すデフォーマ。親が縦に動いた分のうち、場所ごとの違い(= 形の変わり)を打ち消して、全体の平均の動きだけ受ける
        for name in keep:
            o = D[name]
            if key not in o["forms"]: continue
            gx, gy = np.meshgrid(np.linspace(o["box"][0], o["box"][2], o["cols"] + 1), np.linspace(o["box"][1], o["box"][3], o["rows"] + 1)); anc = np.zeros(gx.shape); par = o.get("parent")
            while par:
                if par in delta: anc += sample(D[par], delta[par], gx, gy)
                par = D[par].get("parent") if par in D else None
            f = np.array(o["forms"][key], float); f[1::2] -= (anc - anc.mean()).ravel(); o["forms"][key] = [round(float(v), 2) for v in f]
    if DV: out["_diagVertical"] = DV
    return DV


def diagv():
    """今ある cubism.json に、keyforms.src.json の diag.vertical だけをかける(build で全部を解き直さない: 解き直すと、後から変えた部品(口など)の拾い方の違いで、ほかのキーも少し変わる)。
    もう同じ割合でかけてあれば何もしない。違う割合でかけてある時は、元の形が残っていないので止まる(build で解き直す)"""
    src = json.loads(SRC.read_text()); DV = src.get("diag", {}).get("vertical", {}); out = json.loads(OUT.read_text())
    if not DV: print("diag.vertical が無い"); return 1
    if out.get("_diagVertical") == DV: print(f"もうかけてある: {DV}"); return 0
    if "_diagVertical" in out: print(f"違う割合でかけてある({out['_diagVertical']})。元の形が無いので、build で解き直す"); return 1
    if _dump_out(out) != OUT.read_text(): print("cubism.json の書き方が、この道具の書き方と違う(書き直すと並びが変わる)。止める"); return 1
    diag_vertical(src, out); OUT.write_text(_dump_out(out)); print(f"かけた: {DV}(models/{kf_model.NAME}/cubism.json)"); return 0


def tree(src=None, quiet=False):
    """デフォーマの親子の点検(F29): 頭について行く部品(rig.json の役の head が 0 でない部品)のデフォーマは、顔のデフォーマと同じ根(頭の回転 → 頭の曲面)の下に置く。
    親なしで別に動かすと、頭の傾き・回り込みを受け継がず、自分のキーの小さな平行移動だけになる(じゅん「後ろ髪って全くデフォーマしてなくない？」「メッシュじゃなくてデフォーマの話よ？」)。
    わざと外す部品は keyforms.src.json の treeAllow { デフォーマ: 理由 } に書く。返り: 外れているデフォーマの名前"""
    src = src or json.loads(SRC.read_text()); info = RigInfo(); D = src["deformers"]
    X = info.rig.get("deformers", {}); up = X.get("_parents", {})          # 頭まわりの木の根を、体まわりの木につなぐ親
    def chain_of(n):
        out = []
        while n: out.append(n); n = (D[n].get("parent") or up.get(n)) if n in D else X[n].get("parent")
        return out
    face = chain_of(src["parts"]["face"]["deformer"]); head = face[1] if len(face) > 1 else face[0]      # 顔のデフォーマの親 = 頭の曲面
    bad, rows = [], []
    for n in D:
        layers = [l for l, pc in src["parts"].items() if pc.get("deformer") == n]
        if not layers: continue
        hw = max(float(info.head_w(l, np.array([info.meta[l]["y"]], float))[0]) for l in layers if l in info.meta)
        ch = chain_of(n); ok = head in ch or hw <= 0; allow = src.get("treeAllow", {}).get(n)
        # 子のアートメッシュと、親の箱からのはみ出し(見えている層だけ。親がワープの時、はみ出した所は箱の端と同じ動きしかしない = 飾りが止まって見える。F52)
        vis = {l["name"]: l for l in info.model["layers"] if l.get("visible", True)}; over = []
        if D[n].get("type") != "rotation" and D[n].get("box"):
            x0, y0, x1, y1 = D[n]["box"]
            for l in layers:
                if l not in vis: continue
                m = vis[l]; o = [max(0, x0 - m["x"]), max(0, y0 - m["y"]), max(0, m["x"] + m["w"] - x1), max(0, m["y"] + m["h"] - y1)]
                if max(o) > 0: over.append(f"{l} {o[0]:.0f} {o[1]:.0f} {o[2]:.0f} {o[3]:.0f}")
        rows.append((n, " → ".join(reversed(ch)), hw, "OK" if ok else ("頭の子ではない(わざと: " + allow + ")" if allow else "外れ: 頭の下に無い"), "・".join(l for l in layers if l in vis) or "—", "、".join(over) or "なし"))
        if not ok and not allow: bad.append(n)
    if not quiet:
        print(f"デフォーマの親子(頭の曲面 = {head})\n\n| デフォーマ | 親子(根 → 自分) | 頭について行く割合(部品の上の端) | 判定 | 子のアートメッシュ(見えている層) | 親の箱からのはみ出し px(左 上 右 下) |\n|---|---|---|---|---|---|")
        for r in rows: print(f"| {r[0]} | {r[1]} | {r[2]:.2f} | {r[3]} | {r[4]} | {r[5]} |")
        body_tree(info, D)
    return bad


def body_tree(info, head_defs):
    """体まわりの木(rig.json の deformers と、roles / layers の deformer)を出す。親がワープの子のはみ出し(絵の箱が親の箱から出ている量)と、
    まだ木に入っていない物(実行時に混ぜている物)の一覧も出す。決まりは runtime/deformers.js の先頭(公式の「親子関係の組み合わせ」)"""
    rig = info.rig; X = {k: v for k, v in rig.get("deformers", {}).items() if not k.startswith("_")}; UP = rig.get("deformers", {}).get("_parents", {})
    if not X:
        print("\n体まわりの木: 無い(rig.json に deformers が無い = 体は木に入っていない)"); return
    W = info.model["canvas"]["w"]
    def box_of(n):
        d = X[n]
        if d.get("type") == "rotation" or d.get("make") == "lean": return None
        if d.get("from") == "bodyWarp":
            bw = rig["bodyWarp"]; bw = json.loads((MODEL / bw).read_text()) if isinstance(bw, str) else bw
            return bw["box"]
        if d["make"] == "breathHead": return [0, 0, W, info.model["canvas"]["h"]]
        src = {"sway": rig.get("body", {}).get("sway"), "breath": rig.get("breath"), "follow": rig.get("body", {}).get("angleX")}[d["make"]]
        y1 = src["bottomY"]; y0 = src["headY"] if d["make"] == "sway" else src["topY"]
        return [0, y0 - (y1 - y0), W, y1]
    def chain(n):
        out = []
        while n: out.append(n); n = X[n].get("parent")
        return out
    kids = {}
    for l in info.meta:
        own = rig["layers"].get(l, {"role": "body"}); c = {**rig["roles"][own["role"]], **own}
        if c.get("deformer") and not c.get("arm"): kids.setdefault(c["deformer"], []).append((l, c))          # 腕と手はまだ木の外(下の一覧)
    print("\n体まわりの木(根 → 自分)\n\n| デフォーマ | 親子 | キーを決めるパラメータ | 子のアートメッシュ | 親の箱からのはみ出し px(左 上 右 下) |\n|---|---|---|---|---|")
    for n in X:
        b = box_of(n); over = []
        par = X[n].get("parent")
        pb = box_of(par) if par else None
        if b and pb:          # 自分の箱が親の箱から出ている量(親が回転なら、はみ出してよい)
            o = [max(0, pb[0] - b[0]), max(0, pb[1] - b[1]), max(0, b[2] - pb[2]), max(0, b[3] - pb[3])]
            if any(o): over.append(f"自分の箱 {o[0]:.0f} {o[1]:.0f} {o[2]:.0f} {o[3]:.0f}")
        ls = kids.get(n, [])
        heads = [c for c, p in UP.items() if p == n]
        for l, c in ls if b else []:
            m = info.meta[l]; o = [max(0, b[0] - m["x"]), max(0, b[1] - m["y"]), max(0, m["x"] + m["w"] - b[2]), max(0, m["y"] + m["h"] - b[3])]
            if any(o): over.append(f"{l} {o[0]:.0f} {o[1]:.0f} {o[2]:.0f} {o[3]:.0f}")
        names = "・".join(l for l, _ in ls[:4]) + (f" ほか {len(ls) - 4}" if len(ls) > 4 else "")
        if heads: names = (names + " / " if names else "") + "頭まわりの木: " + "・".join(heads)
        kind = "回転" if X[n].get("type") == "rotation" else "ワープ"
        PL = rig.get("deformers", {}).get("_plus", {})
        if n in PL.values(): names = "(木の鎖には入らない)" + "・".join(k for k, v in PL.items() if v == n) + " に足すキー"
        print(f"| {n}({kind}) | {' → '.join(reversed(chain(n)))} | {'・'.join(str(v) for v in X[n].get('params', []) if v)} | {names or '—'} | {'・'.join(over) or 'なし'} |")
    # グルー: 2 つの親の間を、頭について行く割合でつなぐ部品
    glue = {}
    for l in info.meta:
        own = rig["layers"].get(l, {"role": "body"}); c = {**rig["roles"][own["role"]], **own}
        if c.get("glue") and not isinstance(c.get("head"), (int, float)): glue.setdefault((own["role"], c["glue"], json.dumps(c["head"])), []).append(l)
    if glue:
        print("\nグルー(頭の側の鎖と、体の側の親からの鎖の間を、高さごとの割合でつなぐ部品。公式の「グルー」に当たる)")
        for (role, g, h), ls in glue.items(): print(f"- 役 {role}({'・'.join(ls)}): 体の側の親 = {g}・頭について行く割合 [高さ, 割合] = {h}")
    # 公式と違う伝わり方をさせている所
    odd = [f"{n}: children \"deform\" = 回転の子(" + "・".join(c for c in X if X[c].get("parent") and X[c].get("type") == "rotation" and n in chain(c)) + ")も、点ごとに変形する(公式は「移動と回転だけ」)" for n in X if X[n].get("children") == "deform"]
    odd += [f"{n}: attach \"deform\" = 親がワープでも点ごとに変形する" for n in X if X[n].get("attach") == "deform"]
    print("\n公式と違う伝わり方(前からの見た目を保つための逃げ道。じゅんに動画で決めてもらう):" + ("" if odd else " なし"))
    for o in odd: print("- " + o)
    # まだ木の外の物(実行時に混ぜている)
    out = []
    arm_layers = [l for l in info.meta if {**rig["roles"][rig["layers"].get(l, {"role": "body"})["role"]], **rig["layers"].get(l, {})}.get("arm")]
    if arm_layers: out.append(f"腕と手({len(arm_layers)} 層。身振りは断念済み F39 = じゅんに言われるまで手を入れない。下ろした腕が体について動く分だけ使っている): 肩 → 肘 → 手首の回転は arms.js の式。体へのつなぎは「肩の点の体の動きに乗せる + 下ろしている時は体の格子で変形 + 腕の遠近(body.armTurn)」を実行時に混ぜている")
    roots = [n for n, d in head_defs.items() if not d.get("parent") and n not in UP]
    if roots: out.append(f"頭の木の根({'・'.join(roots)})に親が無い: 呼吸は頭の支点の高さの分を足し、体の傾きは最後に点ごとに足している")
    print("\nまだ木に入っていない物(実行時に混ぜている):" + ("" if out else " なし"))
    for o in out: print("- " + o)
    sp = [n for n, c in rig.get("springs", {}).items() if c.get("bodyDrive")]
    if sp: print(f"\n物理演算の入力(木とは別の決まり。公式も、入力はパラメータごとの影響度で混ぜる): 揺れもの {'・'.join(sp)} は、頭の動き(drive)と体の動き(bodyDrive = 倍率)を混ぜて揺らす")


async def check(args):
    """本物のパペットで、目印が目標からどれだけずれているかの表"""
    T = json.loads((MODEL / "keyforms.targets.json").read_text())
    lms = T["landmarks"]
    async with Page() as pg:
        await pg.puppet(KFKEY)
        rows = []
        for key, (ax, ay) in {**KEYS, **DIAG}.items():
            items = [l for l in lms if l["key"] == key and not l.get("pin")]
            if not items: continue
            got = await pg.points(KFKEY, [[l["layer"], l["p"][0], l["p"][1]] for l in items], {"angleX": ax, "angleY": ay})
            for l, gxy in zip(items, got):
                rows.append((key, l, gxy))
    print("\n| 向き | 目印 | パーツ | 目標 | あい | ずれ px | 見本そのもの | 見本とのずれ px |\n|---|---|---|---|---|---|---|---|")
    stats = {}
    for key, l, gxy in rows:
        d = (gxy[0] - l["q"][0], gxy[1] - l["q"][1]); e = float(np.hypot(*d))
        stats.setdefault(key, []).append(e)
        ref = l.get("ref"); rs = f"({ref[0]:.1f}, {ref[1]:.1f})" if ref else "—"
        rd = f"({gxy[0] - ref[0]:+.1f}, {gxy[1] - ref[1]:+.1f})" if ref else "—"
        if args.all or e > args.over or ref:
            print(f"| {KEY_NAME[key]} | {l['name']} | {l['layer']} | ({l['q'][0]:.1f}, {l['q'][1]:.1f}) | ({gxy[0]:.1f}, {gxy[1]:.1f}) | ({d[0]:+.1f}, {d[1]:+.1f}) | {rs} | {rd} |")
    print()
    for key, v in stats.items():
        print(f"{KEY_NAME[key]}: 目印 {len(v)} 個 目標とのずれ 平均 {np.mean(v):.2f}px 最大 {np.max(v):.2f}px")
    for key, cs in T.get("contours", {}).items():
        for c in cs:
            print(f"{KEY_NAME[key]}: 輪郭「{c['name']}」 見本の線までの距離 平均 {c['mean']}px・95% {c['p95']}px(合わせに使えた割合 {c['used']})")
    await folds()


async def folds():
    """折り返し(網が裏返って絵が破れる所)の点検: レイヤーの絵の上の点を 6px おきに取り、本物のパペットで動かして、
    隣どうしの向きが裏返っている所(面積の倍率 < 0)と、つぶれている所(< 0.12)を数える。キーの形と斜め 4 つで見る"""
    info = RigInfo()
    src = json.loads(SRC.read_text())
    poses = {"横 a": (1, 0), "横 b": (-1, 0), "上": (0, 1), "下": (0, -1), "右上": (1, 1), "右下": (1, -1), "左上": (-1, 1), "左下": (-1, -1)}
    step = 6
    print("\n折り返しの点検(面積の倍率: 1 = 元のまま、0 に近い = つぶれ、負 = 裏返り)\n| レイヤー | " + " | ".join(poses) + " |\n|---|" + "---|" * len(poses))
    async with Page() as pg:
        await pg.puppet(KFKEY)
        for layer in ("face", "front hair", "hair top", "back hair", "neck", "ears", "eyelash", "eyewhite", "nose", "mouth_close"):
            if layer not in src["parts"] or layer not in info.meta: continue
            a = info.alpha(layer) > 128
            ys, xs = np.nonzero(a[::step, ::step])
            P = np.stack([xs * step, ys * step], 1).astype(float)
            if len(P) < 4: continue
            cells = []
            for name, (ax, ay) in poses.items():
                q = {}
                for dx, dy in ((0, 0), (step, 0), (0, step)):
                    q[(dx, dy)] = np.array(await pg.points(KFKEY, [[layer, float(x + dx), float(y + dy)] for x, y in P], {"angleX": ax, "angleY": ay}))
                ex, ey = q[(step, 0)] - q[(0, 0)], q[(0, step)] - q[(0, 0)]
                det = (ex[:, 0] * ey[:, 1] - ex[:, 1] * ey[:, 0]) / step ** 2
                cells.append(f"最小 {det.min():.2f}" + (f"・裏返り {int((det < 0).sum())}" if (det < 0).any() else "") + (f"・つぶれ {int(((det >= 0) & (det < 0.12)).sum())}" if ((det >= 0) & (det < 0.12)).any() else ""))
            print(f"| {layer} | " + " | ".join(cells) + " |")


async def match(args):
    """見本とあいを色のクラス分けの絵にして並べる(左: 見本、中: あい、右: 違う所を赤)。頭のあたりの一致の割合も出す"""
    src = json.loads(SRC.read_text())
    box = (280, 40, 690, 520)
    tiles = []
    async with Page() as pg:
        await pg.puppet(KFKEY)
        for key, (ax, ay) in KEYS.items():
            ref = kd.load_ref(ROOT / src["refs"]["keys"][key], kd.ref_map(src["refs"], key))
            await pg.pose(KFKEY, {"angleX": ax, "angleY": ay, "mouthOpen": 1})
            rig = np.asarray((await pg.shot(KFKEY)).convert("RGB"))
            ca, cb = kd.classify(ref), kd.classify(rig)
            simp = lambda c: np.where(np.isin(c, (kd.SKIN, kd.SHADE, kd.WHITE)), kd.SKIN, np.where(np.isin(c, (kd.DARK, kd.OTHER)), kd.OTHER, c))
            sa, sb = simp(ca), simp(cb)
            diff = (sa != sb) & (sa != kd.OTHER) & (sb != kd.OTHER)
            sl = (slice(box[1], box[3]), slice(box[0], box[2]))
            valid = ((sa != kd.OTHER) & (sb != kd.OTHER))[sl]
            print(f"{KEY_NAME[key]}: クラスが同じ画素 {100 * (1 - diff[sl].sum() / valid.sum()):.1f}%(頭のあたり {box})")
            d = np.asarray(Image.fromarray(rig).convert("L").convert("RGB")).copy() // 2 + 110
            d[diff] = (255, 0, 0)
            row = [Image.fromarray(ref).crop(box), Image.fromarray(rig).crop(box), Image.fromarray(d.astype(np.uint8)).crop(box)]
            tiles.append(row)
    w, h = tiles[0][0].size
    sheet = Image.new("RGB", (w * 3, h * len(tiles)))
    for r, row in enumerate(tiles):
        for c, t in enumerate(row): sheet.paste(t, (c * w, r * h))
    if args.scale != 1: sheet = sheet.resize((int(sheet.width * args.scale), int(sheet.height * args.scale)), Image.LANCZOS)
    sheet.save(args.out); print("書いた:", args.out, sheet.size)


def _diff(a, b, path, out, num):
    """二つの json の違う所を out に([パス, 一言])足す。デフォーマの forms の数値の違いだけは num に([パス, 最大の差])分ける
    (forms は、build のあとに diagv・手の直しなどで少し動かした物で、build では再現しない。項目が消える・増える・型や長さが変わるのは out)"""
    if isinstance(a, dict) and isinstance(b, dict):
        for k in list(a) + [k for k in b if k not in a]:
            if k not in b: out.append((f"{path}.{k}", "今のファイルにだけある(作り直すと消える)"))
            elif k not in a: out.append((f"{path}.{k}", "作り直した方にだけある"))
            else: _diff(a[k], b[k], f"{path}.{k}", out, num)
    elif isinstance(a, list) and isinstance(b, list) and len(a) == len(b) and all(isinstance(x, (int, float)) for x in a + b):
        d = [abs(x - y) for x, y in zip(a, b)]
        if max(d, default=0) > 1e-9:
            (num if ".forms." in path else out).append((path, f"数 {sum(1 for x in d if x > 1e-9)}/{len(d)} 個が違う(最大 {max(d):.3g})", max(d)))
    elif isinstance(a, list) and isinstance(b, list):
        if len(a) != len(b): out.append((path, f"長さが違う({len(a)} と {len(b)})"))
        else:
            for i, (x, y) in enumerate(zip(a, b)): _diff(x, y, f"{path}[{i}]", out, num)
    elif a != b:
        if ".forms." in path and isinstance(a, dict | float | int) and isinstance(b, dict | float | int): num.append((path, f"{a} と {b}", 0))
        else: out.append((path, f"{json.dumps(a, ensure_ascii=False)[:60]} と {json.dumps(b, ensure_ascii=False)[:60]}"))


def check_out(args):
    """今の cubism.json は、keyforms.src.json から build で作り直した物と、項目が同じか。モデルを models/outchk_<名前> へ写して、そこで build を流して比べる
    (本物の models/<名前> は書き換えない。Chrome 9477 と serve 8791 が要る。画面に出さないパペットの名前は out_chk)。
    項目の消える・増える・値の違い(forms 以外)は「違う」(終了コード 1)。forms の数値の違いは、既定では知らせだけ(--strict で違い扱い)。同じなら 0、作り直しの失敗は 2"""
    tmp = MODEL.parent / ("outchk_" + kf_model.NAME)
    if tmp.exists(): shutil.rmtree(tmp)
    shutil.copytree(MODEL, tmp)
    try:
        env = {**os.environ, "AI_RIG_MODEL": tmp.name, "AI_RIG_KFKEY": "out_chk"}
        r = subprocess.run([sys.executable, str(Path(__file__)), "build"], env=env, capture_output=True, text=True)
        if r.returncode != 0: print("作り直しが失敗:\n" + (r.stdout + r.stderr)[-1500:]); return 2
        now_t, new_t = OUT.read_text(), (tmp / "cubism.json").read_text()
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    out, num = [], []; _diff(json.loads(now_t), json.loads(new_t), "", out, num)
    if args.strict: out += [(p, w) for p, w, _ in num]; num = []
    if not out:
        extra = f"(forms の数値は {len(num)} 個の形で違う・最大 {max(m for _, _, m in num):.3g}px。build のあとに diagv や手で動かした分)" if num else ""
        print(f"{kf_model.NAME}: 同じ{extra}" if num or now_t != new_t else f"{kf_model.NAME}: 同じ(作り直しても 1 バイトも変わらない)"); return 0
    print(f"{kf_model.NAME}: 違う項目 {len(out)} 個(今のファイル と 作り直した物)")
    for pth, why in out[:80]: print(f"  {pth.lstrip('.')}: {why}")
    if len(out) > 80: print(f"  …ほか {len(out) - 80} 個")
    return 1


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["build", "check", "match", "folds", "tree", "diagv", "check-out"])
    ap.add_argument("--all", action="store_true", help="表に全部の目印を出す")
    ap.add_argument("--over", type=float, default=3.0, help="表に出すずれの下限 px")
    ap.add_argument("--out", default="match.png")
    ap.add_argument("--scale", type=float, default=1.0)
    ap.add_argument("--symmetric", action="store_true", help="build: 左右の形を、横 a と裏返した横 b の真ん中にそろえる(デフォーマの箱が x=482 で左右対称の時)")
    ap.add_argument("--strict", action="store_true", help="check-out: forms の数値の違いも「違う」にする")
    ap.add_argument("--debug", help="輪郭の合わせ具合の絵を出すフォルダ(赤 = 見本の線、青 = あいの線、緑 = 目印の目標)")
    a = ap.parse_args()
    if a.cmd == "tree": sys.exit(1 if tree() else 0)
    if a.cmd == "diagv": sys.exit(diagv())
    if a.cmd == "check-out": sys.exit(check_out(a))
    asyncio.run({"build": build, "check": check, "match": match, "folds": lambda _: folds()}[a.cmd](a))
