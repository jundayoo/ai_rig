#!/usr/bin/env python3
"""見本の絵から、パーツごとのキーフォーム(向いた時の形)を解いて models/ai4/cubism.json に書く道具。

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
  uv run -q --with websockets --with pillow --with numpy --with scipy python tools/kf_tool.py match --out x.png   # クラス分けの絵で見本と重ねる

keyforms.src.json(手で書く元。models/ai4/):
  refs       { map: [横倍率, 縦倍率, 横ずれ, 縦ずれ], front: 正面の見本, keys: { "1,0": turn_a, ... } }
  deformers  { 名前: { type: warp, parent, box, cols, rows, fit: { from: "children" で子の目印から解く, smooth, auto: [...] } } }
             rotation は { type: rotation, parent, pivot, forms か auto: "eyeLine" }
  parts      { レイヤー名: { deformer, alpha, order } }(そのまま cubism.json に写す)
  landmarks  [{ name, layer, p: [x, y], q: { "1,0": [x, y] } か d: { "1,0": [dx, dy] }, w }](手で読んだ目印)
  adjust     [{ name, key, dq: [dx, dy], why }](自動の目印の目標を手で少し直す)
  pins       [{ layer, points: [[x, y], ...], keys: [...], follow: f }](そのキーで動かさない点。follow があると「頭と一緒に動く点」)
  follow     { ratio }(頭についた髪が頭と一緒に動く量 = 目の中心の動きの平均 × ratio)
  refs.shift { キー: [dx, dy] }(その見本だけ置く位置をずらす。上向きは襟の高さをあいにそろえる)
"""
import argparse, asyncio, json, sys
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage as ndi
from scipy.spatial import cKDTree

sys.path.insert(0, str(Path(__file__).parent))
from kf_cdp import Page, ROOT
import kf_detect as kd

MODEL = ROOT / "models/ai4"
SRC = MODEL / "keyforms.src.json"
OUT = MODEL / "cubism.json"
KEYS = {"1,0": (1, 0), "-1,0": (-1, 0), "0,1": (0, 1), "0,-1": (0, -1)}
KEY_NAME = {"1,0": "横 a(右へ)", "-1,0": "横 b(左へ)", "0,1": "上", "0,-1": "下"}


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

    def solve(self, P, X, w):
        """w = (目印の数, 2): 横と縦で別の重み(横だけ自由にすべらせる点などに使う)"""
        f = self.spec.get("fit", {})
        l2, l1, l0 = f.get("smooth", 0.5), f.get("stretch", 0.02), f.get("ridge", 1e-4)
        D2, D1 = self.reg()
        R = np.vstack([np.sqrt(l2) * D2, np.sqrt(l1) * D1, np.sqrt(l0) * np.eye(self.n)])
        Wm = self.weights(P)
        for ax in (0, 1):
            sw = np.sqrt(w[:, ax])
            A = np.vstack([sw[:, None] * Wm, R])
            b = np.concatenate([sw * (X[:, ax] - P[:, ax]), np.zeros(len(R))])
            self.off[:, ax] = np.linalg.lstsq(A, b, rcond=None)[0]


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
        BA = self.rig.get("body", {}).get("angleX")
        if not BA: return P
        return P + np.stack([ax * BA["px"] * np.clip((BA["bottomY"] - P[:, 1]) / (BA["bottomY"] - BA["topY"]), 0, 1), np.zeros(len(P))], 1)

    def alpha(self, layer):
        m = self.meta[layer]
        a = np.zeros((960, 960), np.uint8)
        im = np.asarray(Image.open(MODEL / m["file"]).convert("RGBA").resize((m["w"], m["h"])))[..., 3]
        a[m["y"]:m["y"] + m["h"], m["x"]:m["x"] + m["w"]] = im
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
    await pg.puppet("kf")
    await pg.pose("kf")
    front = np.asarray((await pg.shot("kf")).convert("RGB"))
    await pg.pose("kf", {"mouthOpen": 1})
    opened = np.asarray((await pg.shot("kf")).convert("RGB"))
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
        if "nose" in rk and "nose" in r0:
            p = g["nose"]; add("鼻", "nose", p, (p[0] + rk["nose"][0] - r0["nose"][0], p[1] + rk["nose"][1] - r0["nose"][1]), ref=rk["nose"])
        # 口: 見本は開いた口なので、開いた口の上くちびるの真ん中どうしを合わせる。幅は目と目の間の縮みと同じ割合
        mg, mk = g["mouth_open"], rk["mouth"]
        s = (rk["eyeR"]["c"][0] - rk["eyeL"]["c"][0]) / (r0["eyeR"]["c"][0] - r0["eyeL"]["c"][0])
        add("口(上くちびるの真ん中)", "mouth_close", (mg["cx"], mg["top"]), (mk["cx"], mk["top"]), ref=(mk["cx"], mk["top"]))
        hw = mg["w"] / 2
        for sg, nm in ((-1, "口の左の端"), (1, "口の右の端")):
            add(nm, "mouth_close", (mg["cx"] + sg * hw, mg["top"] + 6), (mk["cx"] + sg * hw * s, mk["top"] + 6), w=0.5)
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


def follow_motion(src, lms):
    """頭についた髪(後ろ髪の上の方・前髪の外の線・頭のてっぺんの髪)が頭と一緒に動く量 = 目の中心の動きの平均 × follow.ratio"""
    F = src.get("follow")
    S = {key: [0.0, 0.0] for key in KEYS}
    if F:
        for key in KEYS:
            eyes = [l for l in lms if l["key"] == key and l["name"] in ("画面左の目 中心", "画面右の目 中心")]
            S[key] = (np.mean([[l["q"][0] - l["p"][0], l["q"][1] - l["p"][1]] for l in eyes], 0) * F["ratio"]).tolist()
    return S


def hand_landmarks(src, S):
    """手の目印。follow: f があると、頭についた髪の動き S × f を足す(止める点は「頭と一緒に動く点」になる)"""
    out = []
    for lm in src.get("landmarks", []):
        f = lm.get("follow", 0)
        for key in KEYS:
            if key in lm.get("q", {}): q = lm["q"][key]
            elif key in lm.get("d", {}): q = [lm["p"][0] + lm["d"][key][0] + f * S[key][0], lm["p"][1] + lm["d"][key][1] + f * S[key][1]]
            else: continue
            out.append({"name": lm["name"], "layer": lm["layer"], "p": lm["p"], "key": key, "q": q, "w": lm.get("w", 1.0), "wx": lm.get("wx", 1), "wy": lm.get("wy", 1), "ref": lm.get("ref", {}).get(key)})
    for pin in src.get("pins", []):
        f = pin.get("follow", 0)
        for key in pin.get("keys", list(KEYS)):
            for i, p in enumerate(pin["points"]):
                out.append({"name": f"止める点 {pin['layer']} {i}", "layer": pin["layer"], "p": p, "key": key, "q": [p[0] + f * S[key][0], p[1] + f * S[key][1]], "w": pin.get("w", 1.0), "wx": pin.get("wx", 1), "wy": pin.get("wy", 1), "pin": True})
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


def solve_key(src, info, key, lms, contours, refs, log):
    defs, order = build_defs(src)
    ax, ay = KEYS[key]
    part_def = lambda layer: src["parts"][layer]["deformer"]
    def under(name, top):
        while name:
            if name == top: return True
            name = src["deformers"][name].get("parent")
        return False

    def targets(items):
        """目印の q(画面の位置)を、デフォーマが出すべき位置に直す(頭について行く割合 w と体のつられを戻す)"""
        P = np.array([i["p"] for i in items], float); Q = np.array([i["q"] for i in items], float)
        out = Q.copy(); wts = np.array([[i["w"] * i.get("wx", 1), i["w"] * i.get("wy", 1)] for i in items], float)
        for layer in {i["layer"] for i in items}:
            m = np.array([i["layer"] == layer for i in items])
            hw = info.head_w(layer, P[m, 1]); body = info.body(P[m], ax)
            ok = hw > 0.25
            adj = body + (Q[m] - body) / np.where(ok, hw, 1)[:, None]
            out[m] = np.where(ok[:, None], adj, P[m]); wts[m] *= np.where(ok, 1, 0)[:, None]
        return P, out, wts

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


async def build(args):
    src = json.loads(SRC.read_text())
    info = RigInfo()
    refs = {"front": kd.detect(kd.load_ref(ROOT / src["refs"]["front"], kd.ref_map(src["refs"])))}
    for key, f in src["refs"]["keys"].items():
        refs[key] = kd.detect(kd.load_ref(ROOT / f, kd.ref_map(src["refs"], key)))
        refs[key].update(src["refs"].get("manual", {}).get(key, {}))
    async with Page() as pg:
        g = await rig_rest(pg, info)
    lms, contours = auto_landmarks(src, g, refs)
    # adjust: 自動の目印の目標を手で少し直す([{ name, key, dq: [dx, dy], why }])
    for adj in src.get("adjust", []):
        hit = [l for l in lms if l["name"] == adj["name"] and l["key"] == adj["key"]]
        assert hit, f"adjust の相手が無い: {adj['name']} {adj['key']}"
        for l in hit: l["q"] = [l["q"][0] + adj["dq"][0], l["q"][1] + adj["dq"][1]]
    S = follow_motion(src, lms)
    if src.get("follow"): print("頭についた髪の動き(目の動き ×", src["follow"]["ratio"], "):", {KEY_NAME[k]: [round(v, 1) for v in S[k]] for k in S})
    lms += hand_landmarks(src, S)
    lms = [l for l in lms if l["layer"] in src["parts"] and src["parts"][l["layer"]].get("deformer")]
    out = {"_doc": "tools/kf_tool.py build が keyforms.src.json と見本から解いて書く。手で直さない(直すのは keyforms.src.json)",
           "deformers": {}, "parts": src["parts"]}
    for name, spec in src["deformers"].items():
        o = {k: spec[k] for k in ("type", "parent", "box", "cols", "rows", "pivot") if k in spec}
        o["forms"] = {k: v for k, v in spec.get("forms", {}).items()} if spec["type"] != "rotation" else {}
        out["deformers"][name] = o
    log, cres = [], {}
    for key in KEYS:
        forms, cres[key], dbg = solve_key(src, info, key, lms, contours, refs, log)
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
    # 手で書いた形(forms)はそのまま優先
    for name, spec in src["deformers"].items():
        for k, v in spec.get("forms", {}).items():
            out["deformers"][name]["forms"][k] = v
    OUT.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")).replace('},"', '},\n"').replace('],"', '],\n"') + "\n")
    (MODEL / "keyforms.targets.json").write_text(json.dumps({"landmarks": [{k: (v if not isinstance(v, np.ndarray) else v.tolist()) for k, v in l.items()} for l in lms],
                                                             "contours": {key: [{"name": n, "mean": round(m, 2), "p95": round(p, 2), "used": round(u, 2)} for n, m, p, u in cres[key]] for key in cres}}, ensure_ascii=False, indent=1) + "\n")
    print("書いた:", OUT.relative_to(ROOT), f"({OUT.stat().st_size} bytes)")
    await check(args)


async def check(args):
    """本物のパペットで、目印が目標からどれだけずれているかの表"""
    T = json.loads((MODEL / "keyforms.targets.json").read_text())
    lms = T["landmarks"]
    async with Page() as pg:
        await pg.puppet("kf")
        rows = []
        for key, (ax, ay) in KEYS.items():
            items = [l for l in lms if l["key"] == key and not l.get("pin")]
            got = await pg.points("kf", [[l["layer"], l["p"][0], l["p"][1]] for l in items], {"angleX": ax, "angleY": ay})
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
        await pg.puppet("kf")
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
                    q[(dx, dy)] = np.array(await pg.points("kf", [[layer, float(x + dx), float(y + dy)] for x, y in P], {"angleX": ax, "angleY": ay}))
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
        await pg.puppet("kf")
        for key, (ax, ay) in KEYS.items():
            ref = kd.load_ref(ROOT / src["refs"]["keys"][key], kd.ref_map(src["refs"], key))
            await pg.pose("kf", {"angleX": ax, "angleY": ay, "mouthOpen": 1})
            rig = np.asarray((await pg.shot("kf")).convert("RGB"))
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


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["build", "check", "match", "folds"])
    ap.add_argument("--all", action="store_true", help="表に全部の目印を出す")
    ap.add_argument("--over", type=float, default=3.0, help="表に出すずれの下限 px")
    ap.add_argument("--out", default="match.png")
    ap.add_argument("--scale", type=float, default=1.0)
    ap.add_argument("--symmetric", action="store_true", help="build: 左右の形を、横 a と裏返した横 b の真ん中にそろえる(デフォーマの箱が x=482 で左右対称の時)")
    ap.add_argument("--debug", help="輪郭の合わせ具合の絵を出すフォルダ(赤 = 見本の線、青 = あいの線、緑 = 目印の目標)")
    a = ap.parse_args()
    asyncio.run({"build": build, "check": check, "match": match, "folds": lambda _: folds()}[a.cmd](a))
