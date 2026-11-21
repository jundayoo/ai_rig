#!/usr/bin/env python3
"""目標の動画(source/goal_video。髪の無い顔の首振り)を解析して、斜めのキーフォームに取り込む道具。

  analyze: 各コマから目印(目の箱・口・あごの先・顔の縁・耳)を色で拾い、向きを推定して source/goal_video/analysis.json に書く
           - 傾き(かしげ)は、左右の瞳を結ぶ線が水平になるように絵を回して外す
           - 向き = 目の真ん中が、頭の丸(耳を除いた頭の影の重心)からどれだけ動いたか(正面のコマとの差。単位 = 正面の瞳と瞳の間の長さ)
           - それを ai4 のキー(見本 4 枚の時の、目の真ん中の動き)で割って (ax, ay) にする(ax = ±1 が見本の横、ay = ±1 が見本の上下)
  fit:     目印の「目の真ん中から見た位置」(比)を (ax, ay) の式(3 次の多項式。左右を鏡写しにした分も足して解く)にして、
           斜めのキー(±1, ±1)での「2 軸の足し合わせとの差」を models/<キャラ>/goal_keys.json に書く。tools/kf_tool.py build がそれを読んで斜めのキーを解く
  debug:   拾った目印をコマに重ねた絵
  compare: 比のずれの表(斜めのキーの差・途中の向き・動画の全コマ。--before <git の版> で前後)
  sheet:   要所のコマ(斜め 4 つ・途中の向き)を、動画 / あい 前 / あい 後 で並べた 1 枚
  video:   動画のコマと、同じ推定の向きにしたあい(前 / 後)を並べた動画

単位: 目・口は「正面の瞳と瞳の間の長さ」、あご・顔の縁・耳は「その目印の、正面での目の真ん中からの離れ」に対する比
(キャラの絵が違うので px では写さない。比で写す)。

使い方(ai_rig の中で):
  uv run -q --with pillow --with numpy --with scipy python tools/kf_goal.py analyze
  uv run -q --with pillow --with numpy --with scipy python tools/kf_goal.py fit
"""
import argparse, json, math, sys
from pathlib import Path
import kf_model

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage as ndi

ROOT = Path(__file__).resolve().parents[1]
GOAL = ROOT / "source/goal_video"
MODEL = kf_model.DIR
FRONT = 23                      # 正面のコマ(docs/qa/headturn/measure.md と同じ)
KEYS = {"1,0": (1, 0), "-1,0": (-1, 0), "0,1": (0, 1), "0,-1": (0, -1)}
BG = (200, 190, 220)


def _masks(a):
    r, g, b = (a[..., i].astype(int) for i in range(3))
    bg = (b - g > 14) & (r - g < 18)
    head = ~ndi.binary_closing(bg, np.ones((3, 3)), border_value=1)
    lab, n = ndi.label(head)
    if n == 0: return None
    head = ndi.binary_fill_holes(lab == (np.argmax(ndi.sum(head, lab, range(1, n + 1))) + 1))
    core = (g < 90) & (r - g > 40) & (b - g > 18) & head          # 瞳の濃い所
    return r, g, b, head, core


def _irises(core):
    lab, n = ndi.label(ndi.binary_opening(core, np.ones((2, 2))))
    if n < 2: return None
    sizes = ndi.sum(core, lab, range(1, n + 1))
    idx = [i + 1 for i in np.argsort(-sizes)[:2] if sizes[i] >= 300]              # 開いた目の瞳の濃い所は 700px ほど。閉じた目・細めた目のコマは使わない
    if len(idx) < 2 or sizes[idx[0] - 1] > 3 * sizes[idx[1] - 1]: return None
    cs = sorted([ndi.center_of_mass(lab == i)[::-1] for i in idx])     # (x, y)、左から
    return cs, [lab == i for i in sorted(idx, key=lambda i: ndi.center_of_mass(lab == i)[1])]


def analyze_frame(img):
    """img = RGB の配列(480px)。目印を、傾きを外した座標(目の真ん中が原点・右と下が +・px)で返す。拾えなければ None"""
    m = _masks(img)
    if m is None: return None
    ir = _irises(m[4])
    if ir is None: return None
    (x1, y1), (x2, y2) = ir[0]
    roll = math.degrees(math.atan2(y2 - y1, x2 - x1))
    M0 = ((x1 + x2) / 2, (y1 + y2) / 2)
    # 瞳を結ぶ線が水平になるように、目の真ん中のまわりで絵を回す
    rot = np.asarray(Image.fromarray(img).rotate(roll, resample=Image.BICUBIC, center=M0, fillcolor=BG))
    valid = np.asarray(Image.new("L", (img.shape[1], img.shape[0]), 255).rotate(roll, center=M0, fillcolor=0)) > 0
    valid = ndi.binary_erosion(valid, iterations=3, border_value=0)
    r, g, b, head, core = _masks(rot)
    ir = _irises(core)
    if ir is None: return None
    (x1, y1), (x2, y2) = ir[0]
    M = np.array([(x1 + x2) / 2, (y1 + y2) / 2])
    H, W = head.shape
    # 頭の丸: 耳などの出っぱりを外した影の重心と半径
    yy, xx = np.mgrid[-15:16, -15:16]
    smooth = ndi.binary_opening(head, xx * xx + yy * yy <= 15 * 15)
    # 頭の丸 = 目より上の頭の輪郭(画面で切れた所は除く)に合わせた円。あごや耳の形が変わっても動かない
    edge = smooth & ~ndi.binary_erosion(smooth) & valid
    ey_, ex_ = np.nonzero(edge)
    up = ey_ < M[1] - 12
    if up.sum() < 40: return None
    A_ = np.stack([2 * ex_[up], 2 * ey_[up], np.ones(up.sum())], 1).astype(float)
    sol = np.linalg.lstsq(A_, (ex_[up] ** 2 + ey_[up] ** 2).astype(float), rcond=None)[0]
    cx, cy = float(sol[0]), float(sol[1]); R = math.sqrt(sol[2] + cx * cx + cy * cy)
    # 目の箱: 瞳につながる、濃い色(まつ毛)と瞳の色
    dark = (np.maximum(np.maximum(r, g), b) < 150) | ((r - g > 40) & (b - g > 18) & (g < 150))
    dark = ndi.binary_opening(dark & head, np.ones((2, 2)))
    eyes = []
    for blob in ir[1]:
        l2, _ = ndi.label(dark & ndi.binary_dilation(blob, iterations=30))
        near = ndi.binary_dilation(blob, iterations=9)                  # 瞳のすぐまわり(白目をはさんだまつ毛も拾う)
        keep = np.isin(l2, np.unique(l2[near & (l2 > 0)]))
        ys, xs = np.nonzero(keep)
        eyes.append([float(xs.min()), float(ys.min()), float(xs.max() + 1), float(ys.max() + 1)])
    # 耳: 頭の影のうち、丸から出っぱった所(顔の左右にある大きい 2 つ)
    yy2, xx2 = np.mgrid[-26:27, -26:27]
    bump = head & ~ndi.binary_dilation(ndi.binary_opening(head, xx2 * xx2 + yy2 * yy2 <= 26 * 26), iterations=2)
    l5, n5 = ndi.label(bump)
    ears, ear_mask = {}, np.zeros_like(head)
    for i in range(1, n5 + 1):
        s_ = (l5 == i).sum()
        if s_ < 50: continue
        ey, ex = ndi.center_of_mass(l5 == i)
        if abs(ex - M[0]) < 0.45 * R or ey < M[1] - 0.5 * R: continue    # あごの先・頭の上の切れ端などは外す
        ear_mask |= l5 == i
        side = "L" if ex < M[0] else "R"
        if side not in ears or s_ > ears[side][2]: ears[side] = [float(ex), float(ey), int(s_)]
    # 顔 = 頭の影から、後ろ頭(べた塗りのピンク)と耳を除いた所
    pink = (r - g > 45) & (r - g < 90) & (b - g < 24) & (r > 210) & head
    pink = ndi.binary_opening(pink, np.ones((3, 3)))
    l6, n6 = ndi.label(pink)
    cap = np.zeros_like(head)
    if n6:
        sz = ndi.sum(pink, l6, range(1, n6 + 1))
        for i in np.nonzero(sz > 500)[0]:
            comp = l6 == i + 1
            if (comp & ~ndi.binary_erosion(head, iterations=4)).sum() > 30: cap |= comp      # 頭の縁に接している大きいピンク = 後ろ頭
    cap = ndi.binary_closing(cap, np.ones((5, 5)))
    face = head & ~cap & ~ndi.binary_dilation(ear_mask, iterations=2)
    l3, _ = ndi.label(ndi.binary_opening(face, np.ones((5, 5))))
    seed = l3[int(M[1]) + 4:int(M[1]) + 16, int(M[0]) - 6:int(M[0]) + 7]
    if not (seed > 0).any(): return None
    face = ndi.binary_fill_holes(l3 == np.bincount(seed[seed > 0]).argmax())
    ys, xs = np.nonzero(face)
    chin_y = float(ys.max() + 1)
    chin_x = float(xs[ys >= ys.max() - 1].mean())
    def edges(y):
        row = np.nonzero(face[int(round(y)) - 1:int(round(y)) + 2].any(0))[0]
        return (float(row.min()), float(row.max() + 1)) if len(row) else (float("nan"), float("nan"))
    out = {"roll": roll, "M": M.tolist(), "C": [cx, cy], "R": R, "E": float(x2 - x1), "eyes": eyes, "chin": [chin_x, chin_y]}
    out["edge"] = {str(k): edges(M[1] + k * (chin_y - M[1])) for k in (0, 0.3, 0.6)}
    # 口: 顔の中の、目より下・真ん中あたりにある、赤い所(口の中)か濃い線。いちばん大きいかたまり
    lower = np.zeros_like(face); lower[int(M[1] + 0.4 * (chin_y - M[1])):] = True
    E = x2 - x1
    lower[:, :max(0, int(M[0] - 0.45 * E))] = False; lower[:, int(M[0] + 0.45 * E):] = False
    inner = ndi.binary_erosion(face, iterations=5) & lower
    mouth = ((r - g > 75) | (np.maximum(np.maximum(r, g), b) < 150)) & inner
    l4, n4 = ndi.label(ndi.binary_dilation(mouth, iterations=1))
    if n4:
        area = ndi.sum(mouth, l4, range(1, n4 + 1)); i = int(np.argmax(area)) + 1
        if area[i - 1] >= 4:
            mys, mxs = np.nonzero((l4 == i) & mouth)
            out["mouth"] = [float((mxs.min() + mxs.max() + 1) / 2), float(mys.min()), float(mxs.max() + 1 - mxs.min()), float(area[i - 1])]
    out["ears"] = ears
    out["cap"] = int(cap.sum())                                       # 見えている後ろ頭(ピンク)の広さ
    return out, rot, face, smooth


def cmd_analyze(args):
    res = {}
    files = sorted((GOAL / "frames").glob("f_*.png"))
    for f in files:
        n = int(f.stem.split("_")[1])
        r = analyze_frame(np.asarray(Image.open(f).convert("RGB")))
        res[n] = r[0] if r else None
    ok = [n for n in res if res[n]]
    f0 = res[FRONT]
    E0 = f0["E"]; p0 = (np.array(f0["M"]) - f0["C"]) / f0["R"]; R0 = f0["R"]
    cal = calibration()
    raw = {n: ((np.array(res[n]["M"]) - res[n]["C"]) / res[n]["R"] - p0) * R0 / E0 for n in ok}     # 目の真ん中の動き(正面のコマとの差。正面の瞳の間 = 1)
    # 動画のまっすぐの向き = 振れ幅の真ん中(1〜99% の範囲の中点)。f_023 は左右はまっすぐだが、上下は少し上を向いている
    allr = np.array(list(raw.values()))
    lo, hi = np.percentile(allr, 1, 0), np.percentile(allr, 99, 0)
    neutral = (lo + hi) / 2
    for n in ok:
        d = res[n]
        disp = raw[n] - neutral
        d["disp"] = disp.tolist()
        d["ax"] = float(disp[0] / (cal["x+"] if disp[0] >= 0 else cal["x-"]))
        d["ay"] = float(-disp[1] / (cal["y+"] if disp[1] <= 0 else cal["y-"]))
    rng = {"x": [float(lo[0] - neutral[0]), float(hi[0] - neutral[0])], "y": [float(lo[1] - neutral[1]), float(hi[1] - neutral[1])]}
    out = {"_doc": "tools/kf_goal.py analyze が書く。frames[コマ] = 傾きを外した座標の目印(px。目の真ん中 M・頭の丸 C, R・瞳の間 E・目の箱・あご・顔の縁・口・耳)と、向き disp(目の真ん中の動き ÷ 正面の瞳の間)・ax・ay",
           "front": FRONT, "E0": E0, "R0": R0, "calibration": cal, "neutral": neutral.tolist(), "range": rng, "frames": res}
    (GOAL / "analysis.json").write_text(json.dumps(out, ensure_ascii=False) + "\n")
    ax = np.array([res[n]["ax"] for n in ok]); ay = np.array([res[n]["ay"] for n in ok]); roll = np.array([res[n]["roll"] for n in ok])
    print(f"コマ {len(files)} 枚のうち、瞳が 2 つ拾えた = {len(ok)} 枚(目を閉じたコマなどは使わない)")
    print(f"向きの単位: 見本の時の目の真ん中の動き ÷ あいの正面の目と目の間 = {json.dumps({k: round(v, 3) for k, v in cal.items()})}")
    print(f"動画のまっすぐ = f_{FRONT:03d} から 目の真ん中が ({neutral[0]:+.3f}, {neutral[1]:+.3f}) 動いた所(正面の瞳の間 = 1)。振れ幅 横 {rng['x'][0]:+.3f}〜{rng['x'][1]:+.3f}・縦 {rng['y'][0]:+.3f}〜{rng['y'][1]:+.3f}")
    print(f"動画の向きの範囲: ax {ax.min():+.2f}〜{ax.max():+.2f}・ay {ay.min():+.2f}〜{ay.max():+.2f}・傾き {roll.min():+.1f}°〜{roll.max():+.1f}°")
    for n in (23, 49, 109, 61, 15, 90, 127, 18, 100, 5, 27, 31, 1, 70):
        d = res.get(n)
        print(f"  f_{n:03d}", "拾えず" if not d else f"ax {d['ax']:+.2f} ay {d['ay']:+.2f} 傾き {d['roll']:+.0f}° 丸の半径 {d['R']:.0f} 瞳の間 {d['E']:.0f}")
    R = np.array([res[n]["R"] for n in ok]); print(f"頭の丸の半径 {R.min():.1f}〜{R.max():.1f}px(正面 {R0:.1f})・正面の瞳の間 {E0:.1f}px")


def calibration():
    """あいのキー(見本 4 枚)での、目の真ん中の動き ÷ 正面の目と目の間(keyforms.targets.json の目の中心の目印から)"""
    T = json.loads((MODEL / "keyforms.targets.json").read_text())["landmarks"]
    out = {}
    for key, nm in (("1,0", "x+"), ("-1,0", "x-"), ("0,1", "y+"), ("0,-1", "y-")):
        eyes = [l for l in T if l["key"] == key and l["name"] in ("画面左の目 中心", "画面右の目 中心")]
        E = abs(eyes[0]["p"][0] - eyes[1]["p"][0])
        d = np.mean([[l["q"][0] - l["p"][0], l["q"][1] - l["p"][1]] for l in eyes], 0) / E
        out[nm] = float(abs(d[0])) if nm[0] == "x" else float(abs(d[1]))
    return out


# ---------- 比の式 ----------
def features(d, E0, f0=None):
    """1 コマの目印 → 比の表(目の真ん中が原点・単位 = 正面の瞳の間)。f0 = 正面のコマの頭の丸の半径"""
    M = np.array(d["M"])
    E0 = E0 * d["R"] / f0 if f0 else E0                # 頭の丸の大きさの揺れ(±3%)をならす
    F = {}
    for side, e in zip("LR", d["eyes"]):
        F[f"eye{side}_x0"] = (e[0] - M[0]) / E0; F[f"eye{side}_x1"] = (e[2] - M[0]) / E0
        F[f"eye{side}_y0"] = (e[1] - M[1]) / E0; F[f"eye{side}_y1"] = (e[3] - M[1]) / E0
    if "mouth" in d:
        F["mouth_x"] = (d["mouth"][0] - M[0]) / E0; F["mouth_y"] = (d["mouth"][1] - M[1]) / E0
    F["chin_x"] = (d["chin"][0] - M[0]) / E0; F["chin_y"] = (d["chin"][1] - M[1]) / E0
    for k, (l, r) in d["edge"].items():
        if l == l: F[f"edgeL_{k}"] = (l - M[0]) / E0; F[f"edgeR_{k}"] = (r - M[0]) / E0
    for side, e in d["ears"].items():
        F[f"ear{side}_x"] = (e[0] - M[0]) / E0; F[f"ear{side}_y"] = (e[1] - M[1]) / E0
    return F


MIRROR = {"eyeL_x0": ("eyeR_x1", -1), "eyeL_x1": ("eyeR_x0", -1), "eyeR_x0": ("eyeL_x1", -1), "eyeR_x1": ("eyeL_x0", -1),
          "eyeL_y0": ("eyeR_y0", 1), "eyeL_y1": ("eyeR_y1", 1), "eyeR_y0": ("eyeL_y0", 1), "eyeR_y1": ("eyeL_y1", 1),
          "mouth_x": ("mouth_x", -1), "mouth_y": ("mouth_y", 1), "chin_x": ("chin_x", -1), "chin_y": ("chin_y", 1),
          "earL_x": ("earR_x", -1), "earR_x": ("earL_x", -1), "earL_y": ("earR_y", 1), "earR_y": ("earL_y", 1)}
for _k in ("0", "0.3", "0.6"):
    MIRROR[f"edgeL_{_k}"] = (f"edgeR_{_k}", -1); MIRROR[f"edgeR_{_k}"] = (f"edgeL_{_k}", -1)


def basis(x, y):
    return np.stack([np.ones_like(x), x, y, x * x, x * y, y * y, x ** 3, x * x * y, x * y * y, y ** 3], -1)


def load_fit():
    A = json.loads((GOAL / "analysis.json").read_text())
    E0 = A["E0"]
    rows = []
    for n, d in A["frames"].items():
        if not d: continue
        F = features(d, E0, A["R0"])
        rows.append((d["disp"][0], d["disp"][1], F))
        rows.append((-d["disp"][0], d["disp"][1], {MIRROR[k][0]: MIRROR[k][1] * v for k, v in F.items()}))      # 左右を鏡写しにしたコマ
    names = sorted({k for _, _, F in rows for k in F})
    coef, stat = {}, {}
    for nm in names:
        pts = [(x, y, F[nm]) for x, y, F in rows if nm in F and F[nm] == F[nm]]
        x, y, v = (np.array(c, float) for c in zip(*pts))
        keep = np.ones(len(v), bool)
        for _ in range(3):                                               # はずれ値(表情・拾い間違い)を外して解き直す
            B = basis(x[keep], y[keep])
            c = np.linalg.solve(B.T @ B + 1e-3 * np.eye(B.shape[1]), B.T @ v[keep])
            res = v - basis(x, y) @ c
            s = 1.4826 * np.median(np.abs(res[keep])) + 1e-6
            keep = np.abs(res) < 3 * s
        coef[nm] = c; stat[nm] = (int(keep.sum()), len(v), float(np.sqrt(np.mean(res[keep] ** 2))))
    return A, coef, stat


def ev(coef, nm, x, y):
    return float((basis(np.array([x], float), np.array([y], float)) @ coef[nm])[0])


def key_disp(cal, ax, ay):
    """あいの (ax, ay) → 動画の向き(目の真ん中の動き。正面の瞳の間 = 1)"""
    return (ax * (cal["x+"] if ax >= 0 else cal["x-"]), -ay * (cal["y+"] if ay >= 0 else cal["y-"]))


def interaction(coef, nm, cal, rng, sx, sy):
    """斜めのキー (sx, sy) での「2 軸の足し合わせとの差」。動画の振れ幅の外のキー(あいの下向きは動画より大きい)は、
    振れ幅の端で測った差を、足りない分だけ割合で伸ばす(差は 横 × 縦 にほぼ比例するので)"""
    X, Y = key_disp(cal, sx, sy)
    Xc = float(np.clip(X, rng["x"][0] * 0.95, rng["x"][1] * 0.95)); Yc = float(np.clip(Y, rng["y"][0] * 0.95, rng["y"][1] * 0.95))
    q = lambda x, y: ev(coef, nm, x, y)
    return (q(Xc, Yc) - q(Xc, 0) - q(0, Yc) + q(0, 0)) * (X / Xc) * (Y / Yc), (X / Xc) * (Y / Yc)


def cmd_fit(args):
    A, coef, stat = load_fit()
    cal, rng = A["calibration"], A["range"]
    print("単位 = 正面の瞳の間。原点 = 目の真ん中。斜めの列 = 2 軸の足し合わせとの差(かっこ = あいの斜めのキーが動画の振れ幅の何倍か)\n")
    print("| 比 | 使えたコマ(鏡写し込み) | 式とのずれ(RMS) | 正面 | 横 a | 横 b | 上 | 下(動画の端まで) | 右上 | 右下 | 左上 | 左下 |\n|---|---|---|---|---|---|---|---|---|---|---|---|")
    inter = {}
    fac = {}
    for nm in coef:
        q = lambda ax, ay: ev(coef, nm, *[float(np.clip(v, rng["xy"[i]][0], rng["xy"[i]][1])) for i, v in enumerate(key_disp(cal, ax, ay))])
        I = {}
        for sx in (1, -1):
            for sy in (1, -1):
                I[f"{sx},{sy}"], fac[f"{sx},{sy}"] = interaction(coef, nm, cal, rng, sx, sy)
        inter[nm] = {"front": q(0, 0), "axis": {k: q(*v) for k, v in KEYS.items()}, "inter": I}
        print(f"| {nm} | {stat[nm][0]}/{stat[nm][1]} | {stat[nm][2]:.3f} | {q(0, 0):+.3f} | {q(1, 0):+.3f} | {q(-1, 0):+.3f} | {q(0, 1):+.3f} | {q(0, -1):+.3f} | {I['1,1']:+.3f} | {I['1,-1']:+.3f} | {I['-1,1']:+.3f} | {I['-1,-1']:+.3f} |")
    print("\nあいの斜めのキーが、動画の振れ幅の何倍か(1 = 振れ幅の中):", {k: round(v, 2) for k, v in fac.items()})
    out = {"_doc": "tools/kf_goal.py fit が書く。目標の動画から取り出した比(目の真ん中が原点・単位 = 正面の瞳の間)。inter = 斜めのキーでの「2 軸の足し合わせとの差」。tools/kf_tool.py build が斜めのキーを解く時に使う",
           "calibration": cal, "neutral": A["neutral"], "range": rng, "stretch": fac, "ratios": inter, "coef": {k: [float(v) for v in c] for k, c in coef.items()}}
    (MODEL / "goal_keys.json").write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n")
    print("書いた:", (MODEL / "goal_keys.json").relative_to(ROOT))


def cmd_debug(args):
    idx = [int(v) for v in args.frames.split(",")]
    tiles = []
    for n in idx:
        img = np.asarray(Image.open(GOAL / f"frames/f_{n:03d}.png").convert("RGB"))
        r = analyze_frame(img)
        if not r:
            im = Image.fromarray(img); ImageDraw.Draw(im).text((4, 4), f"f_{n:03d} x", fill=(255, 0, 0)); tiles.append(im); continue
        d, rot, face, smooth = r
        vis = rot.copy()
        edge = face & ~ndi.binary_erosion(face); vis[edge] = (0, 160, 0)
        e2 = smooth & ~ndi.binary_erosion(smooth); vis[e2] = (0, 0, 255)
        im = Image.fromarray(vis); dr = ImageDraw.Draw(im)
        for e in d["eyes"]: dr.rectangle(e, outline=(255, 0, 0))
        M = d["M"]; dr.ellipse([M[0] - 2, M[1] - 2, M[0] + 2, M[1] + 2], fill=(255, 0, 0))
        C = d["C"]; dr.ellipse([C[0] - 3, C[1] - 3, C[0] + 3, C[1] + 3], outline=(0, 0, 255))
        c = d["chin"]; dr.ellipse([c[0] - 3, c[1] - 3, c[0] + 3, c[1] + 3], outline=(255, 0, 255))
        if "mouth" in d: m = d["mouth"]; dr.line([m[0] - m[2] / 2, m[1], m[0] + m[2] / 2, m[1]], fill=(255, 128, 0), width=2)
        for e in d["ears"].values(): dr.ellipse([e[0] - 4, e[1] - 4, e[0] + 4, e[1] + 4], outline=(0, 200, 200), width=2)
        for k, (l, rr) in d["edge"].items():
            y = M[1] + float(k) * (c[1] - M[1]); dr.line([l, y, l + 6, y], fill=(255, 0, 255)); dr.line([rr - 6, y, rr, y], fill=(255, 0, 255))
        dr.text((4, 4), f"f_{n:03d} roll {d['roll']:+.0f}", fill=(255, 0, 0)); tiles.append(im)
    cols = 4; rows = (len(tiles) + cols - 1) // cols
    sh = Image.new("RGB", (480 * cols, 480 * rows))
    for i, t in enumerate(tiles): sh.paste(t, ((i % cols) * 480, (i // cols) * 480))
    if args.scale != 1: sh = sh.resize((int(sh.width * args.scale), int(sh.height * args.scale)), Image.LANCZOS)
    sh.save(args.out); print("書いた:", args.out, sh.size)


# ---------- あいと比べる(画面に出さないパペットで) ----------
RIG_FEAT = {"eyeL_x0": ("画面左の目 左の端", 0), "eyeL_x1": ("画面左の目 右の端", 0), "eyeR_x0": ("画面右の目 左の端", 0), "eyeR_x1": ("画面右の目 右の端", 0),
            "mouth_x": ("口(上くちびるの真ん中)", 0), "chin_x": ("あごの先", 0), "chin_y": ("あごの先", 1),
            "edgeL_0": ("顔の輪郭 左 0", 0), "edgeL_0.3": ("顔の輪郭 左 0.3", 0), "edgeL_0.6": ("顔の輪郭 左 0.6", 0),
            "edgeR_0": ("顔の輪郭 右 0", 0), "edgeR_0.3": ("顔の輪郭 右 0.3", 0), "edgeR_0.6": ("顔の輪郭 右 0.6", 0)}
FEAT_JA = {"eyeL_x0": "画面左の目 左の端 x", "eyeL_x1": "画面左の目 右の端 x", "eyeR_x0": "画面右の目 左の端 x", "eyeR_x1": "画面右の目 右の端 x", "mouth_x": "口 x", "chin_x": "あごの先 x", "chin_y": "あごの先 y",
           "edgeL_0": "顔の左の縁(目の高さ)x", "edgeL_0.3": "顔の左の縁(目〜あごの 0.3)x", "edgeL_0.6": "顔の左の縁(0.6)x", "edgeR_0": "顔の右の縁(目の高さ)x", "edgeR_0.3": "顔の右の縁(0.3)x", "edgeR_0.6": "顔の右の縁(0.6)x"}


def rig_points():
    T = json.loads((MODEL / "keyforms.targets.json").read_text())["landmarks"]
    by = {}
    for l in T:
        by.setdefault(l["name"], l)
    need = sorted({v[0] for v in RIG_FEAT.values()} | {"画面左の目 中心", "画面右の目 中心"})
    return need, [[by[n]["layer"], by[n]["p"][0], by[n]["p"][1]] for n in need]


async def rig_features(pg, key, poses):
    """あいの比(動画と同じ形: 目の真ん中が原点・単位 = 正面の目と目の間)。poses = [(ax, ay), ...]"""
    need, items = rig_points()
    out = []
    E = None
    for ax, ay in [(0, 0)] + list(poses):
        got = dict(zip(need, await pg.points(key, items, {"angleX": ax, "angleY": ay})))
        M = (np.array(got["画面左の目 中心"]) + got["画面右の目 中心"]) / 2
        if E is None: E = got["画面右の目 中心"][0] - got["画面左の目 中心"][0]
        out.append({f: (got[n][i] - M[i]) / E for f, (n, i) in RIG_FEAT.items()})
    return out[0], out[1:], E


async def cmd_compare(args):
    """比のずれの表(前 = --before の版、後 = 今)。(1) 斜めのキーでの「足し合わせとの差」、(2) 途中の向き(±0.5)での「真ん中からのずれ」、(3) 動画の全コマ"""
    sys.path.insert(0, str(Path(__file__).parent))
    from kf_cdp import Page
    A, coef, stat = load_fit()
    cal, rng = A["calibration"], A["range"]
    diag = [(1, 1), (1, -1), (-1, 1), (-1, -1)]
    half = [(0.5, 0), (-0.5, 0), (0, 0.5), (0, -0.5), (1, 0), (-1, 0), (0, 1), (0, -1)]
    frames = [(int(n), d) for n, d in A["frames"].items() if d and abs(d["ax"]) <= 1 and abs(d["ay"]) <= 1]
    poses = diag + half + [(d["ax"], d["ay"]) for _, d in frames]
    async with Page() as pg:
        pups = ([("b", "前")] if args.before else []) + [("a", "後")]
        if args.before: await pg.puppet("b", rev=args.before)
        await pg.puppet("a")
        R = {k: await rig_features(pg, k, poses) for k, _ in pups}
    E = R["a"][2]
    px = lambda v: v * E
    print(f"単位 px(あいの正面の目と目の間 {E:.0f}px を 1 として、動画の比を px に直した物)。原点 = 目の真ん中\n")
    print("(1) 斜めのキーでの「2 軸の足し合わせとの差」。動画 → あい(前 / 後)。かっこ = 動画との差\n")
    print("| 比 | " + " | ".join(f"{DJ[d]} 動画 | 前 | 後" for d in diag) + " |\n|---|" + "---|---|---|" * 4)
    err = {k: [] for k, _ in pups}
    for f in RIG_FEAT:
        cells = []
        for i, (sx, sy) in enumerate(diag):
            Iv = px(interaction(coef, f, cal, rng, sx, sy)[0])
            cells.append(f"{Iv:+.1f}")
            for k, _ in (("b", 0), ("a", 0)):
                if k not in R: cells.append("—"); continue
                f0, fs, _ = R[k]
                Ir = px(fs[i][f] - fs[4 + (4 if sx > 0 else 5)][f] - fs[4 + (6 if sy > 0 else 7)][f] + f0[f])
                err[k].append(abs(Ir - Iv)); cells.append(f"{Ir:+.1f}({Ir - Iv:+.1f})")
        print(f"| {FEAT_JA[f]} | " + " | ".join(cells) + " |")
    print("\n斜めのキーの差のずれ(13 個の比 × 4 つの斜め): " + "・".join(f"{nm} 平均 {np.mean(err[k]):.1f}px 最大 {np.max(err[k]):.1f}px" for k, nm in pups))
    print("\n(2) 途中の向き(±0.5)での「両端の真ん中からのずれ」(0 = まっすぐ動く)。動画 → あい(後)\n")
    print("| 比 | 右 0.5 動画 | あい | 左 0.5 動画 | あい | 上 0.5 動画 | あい | 下 0.5 動画(動画の振れ幅の中で)| あい |\n|---|---|---|---|---|---|---|---|---|")
    f0, fs, _ = R["a"]
    mid_err = []
    for f in RIG_FEAT:
        cells = []
        for i, (sx, sy) in enumerate(half[:4]):
            X, Y = key_disp(cal, sx * 2, sy * 2)
            X, Y = float(np.clip(X, *rng["x"])), float(np.clip(Y, *rng["y"]))
            v = px(ev(coef, f, X / 2, Y / 2) - (ev(coef, f, X, Y) + ev(coef, f, 0, 0)) / 2)
            r = px(fs[4 + i][f] - (fs[8 + i][f] + f0[f]) / 2)
            mid_err.append(abs(r - v)); cells += [f"{v:+.1f}", f"{r:+.1f}"]
        print(f"| {FEAT_JA[f]} | " + " | ".join(cells) + " |")
    print(f"\n途中の向きのずれ(あい − 動画): 平均 {np.mean(mid_err):.1f}px 最大 {np.max(mid_err):.1f}px")
    print(f"\n(3) 動画のコマ(向きがあいの範囲 ±1 の中の {len(frames)} 枚)と、同じ向きのあいの「正面からの変わり方」の差(13 個の比の平均 px)\n")
    print("| | 全部 | 斜め(|ax| > 0.5 かつ |ay| > 0.4)| 途中(|ax|, |ay| とも 0.75 未満)|\n|---|---|---|---|")
    front_v = {f: ev(coef, f, 0, 0) for f in RIG_FEAT}
    for k, nm in pups:
        f0, fs, _ = R[k]
        e_all, e_diag, e_mid = [], [], []
        for (n, d), rf in zip(frames, fs[12:]):
            F = features(d, A["E0"], A["R0"])
            e = np.mean([abs(px((rf[f] - f0[f]) - (F[f] - front_v[f]))) for f in RIG_FEAT if f in F and F[f] == F[f]])
            e_all.append(e)
            if abs(d["ax"]) > 0.5 and abs(d["ay"]) > 0.4: e_diag.append(e)
            if abs(d["ax"]) < 0.75 and abs(d["ay"]) < 0.75: e_mid.append(e)
        print(f"| あい {nm} | {np.mean(e_all):.1f}({len(e_all)} 枚)| {np.mean(e_diag):.1f}({len(e_diag)} 枚)| {np.mean(e_mid):.1f}({len(e_mid)} 枚)|")


DJ = {(1, 1): "右上", (1, -1): "右下", (-1, 1): "左上", (-1, -1): "左下"}


def _goal_tile(img, d, size):
    """動画のコマを、傾きを外して、頭の丸が真ん中に来るように切り出す"""
    rot = Image.fromarray(img).rotate(d["roll"], resample=Image.BICUBIC, center=tuple(_m0(img)), fillcolor=BG) if d else Image.fromarray(img)
    if not d: return rot.resize((size, size), Image.LANCZOS)
    cx, cy, R = d["C"][0], d["C"][1] + 0.25 * d["R"], d["R"] * 1.45
    return rot.crop((int(cx - R), int(cy - R), int(cx + R), int(cy + R))).resize((size, size), Image.LANCZOS)


def _m0(img):
    ir = _irises(_masks(img)[4])
    (x1, y1), (x2, y2) = ir[0]
    return ((x1 + x2) / 2, (y1 + y2) / 2)


async def _ai_tiles(pg, pups, ax, ay, size, box=(262, 40, 702, 480), az=0):
    out = []
    for k, _ in pups:
        await pg.pose(k, {"angleX": float(np.clip(ax, -1, 1)), "angleY": float(np.clip(ay, -1, 1)), "angleZ": az})
        out.append((await pg.shot(k)).convert("RGB").crop(box).resize((size, size), Image.LANCZOS))
    return out


def _label(im, text, fill=(230, 0, 70)):
    from PIL import ImageFont
    try: font = ImageFont.truetype("/System/Library/Fonts/ヒラギノ角ゴシック W4.ttc", 17)
    except OSError: font = ImageFont.load_default()
    ImageDraw.Draw(im).text((6, 5), text, font=font, fill=fill, stroke_width=3, stroke_fill=(255, 255, 255))
    return im


async def cmd_sheet(args):
    """要所のコマ: 斜め 4 つと途中の向きに近い動画のコマ(傾きを外した物)と、同じ向きのあい(前 / 後)"""
    sys.path.insert(0, str(Path(__file__).parent))
    from kf_cdp import Page
    A = json.loads((GOAL / "analysis.json").read_text())
    F = {int(n): d for n, d in A["frames"].items() if d}
    # (名前, 動画で探す向き, あいの向き(None = 動画のコマの推定の向き), かしげ)。「MAX+かしげ」= 画面のマウス追従で角を向いた時(angleZ = −0.25 × 横)
    want = [("右上", (1, 1), None, 0), ("右下", (1, -0.7), None, 0), ("左上", (-1, 1), None, 0), ("左下", (-1, -0.7), None, 0), ("右 途中", (0.5, 0), None, 0), ("左 途中", (-0.5, 0), None, 0),
            ("右上 MAX+かしげ", (1, 1), (1, 1), -0.25), ("右下 MAX+かしげ", (1, -0.7), (1, -1), -0.25), ("左上 MAX+かしげ", (-1, 1), (-1, 1), 0.25), ("左下 MAX+かしげ", (-1, -0.7), (-1, -1), 0.25),
            ("上 途中", (0, 0.5), None, 0), ("下 途中", (0, -0.5), None, 0)]
    size = 300
    cols = []
    async with Page() as pg:
        pups = ([("b", "前")] if args.before else []) + [("a", "後")]
        if args.before: await pg.puppet("b", rev=args.before)
        await pg.puppet("a")
        for name, (tx, ty), pose, az in want:
            n = min(F, key=lambda n: (F[n]["ax"] - tx) ** 2 + (F[n]["ay"] - ty) ** 2)
            d = F[n]
            img = np.asarray(Image.open(GOAL / f"frames/f_{n:03d}.png").convert("RGB"))
            col = [_label(_goal_tile(img, d, size), f"{name}", fill=(0, 90, 200))]
            ImageDraw.Draw(col[0]).text((6, size - 18), f"動画 f_{n:03d} ({d['ax']:+.2f}, {d['ay']:+.2f})", fill=(0, 90, 200))
            ax, ay = pose or (d["ax"], d["ay"])
            for (k, nm), t in zip(pups, await _ai_tiles(pg, pups, ax, ay, size, az=az)):
                col.append(_label(t, f"あい {nm} ({np.clip(ax, -1, 1):+.2f}, {np.clip(ay, -1, 1):+.2f})" + (f" Z {az:+.2f}" if az else "")))
            cols.append(col)
    half = (len(cols) + 1) // 2
    rows = len(cols[0])
    sh = Image.new("RGB", (size * half, size * rows * 2), (40, 40, 40))
    for i, col in enumerate(cols):
        for r, t in enumerate(col): sh.paste(t, ((i % half) * size, (i // half) * rows * size + r * size))
    out = Path(args.out); out.parent.mkdir(parents=True, exist_ok=True)
    sh.save(out); print("書いた:", out, sh.size)


async def cmd_video(args):
    """動画のコマ(傾きを外した物)と、同じ推定の向きにしたあい(前 / 後)を並べた動画"""
    import shutil, subprocess, tempfile
    sys.path.insert(0, str(Path(__file__).parent))
    from kf_cdp import Page
    A = json.loads((GOAL / "analysis.json").read_text())
    cal, neutral = A["calibration"], np.array(A["neutral"])
    f0 = A["frames"][str(FRONT)]
    p0 = (np.array(f0["M"]) - f0["C"]) / f0["R"]
    tmp = Path(tempfile.mkdtemp(prefix="kfgoal_"))
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(GOAL / "goal.mp4"), "-vf", f"fps={args.fps}", str(tmp / "g%04d.png")], check=True)
    files = sorted(tmp.glob("g*.png"))
    size = 360
    last = (0.0, 0.0, None)
    async with Page() as pg:
        pups = ([("b", "前")] if args.before else []) + [("a", "後")]
        if args.before: await pg.puppet("b", rev=args.before)
        await pg.puppet("a")
        for i, f in enumerate(files):
            img = np.asarray(Image.open(f).convert("RGB"))
            r = analyze_frame(img)
            if r:
                d = r[0]
                disp = ((np.array(d["M"]) - d["C"]) / d["R"] - p0) * A["R0"] / A["E0"] - neutral
                last = (float(disp[0] / (cal["x+"] if disp[0] >= 0 else cal["x-"])), float(-disp[1] / (cal["y+"] if disp[1] <= 0 else cal["y-"])), d)
            ax, ay, d = last
            tiles = [_label(_goal_tile(img, d if r else None, size), "動画(傾きを外した物)" if r else "動画(目を閉じたコマ)", fill=(0, 90, 200))]
            for (k, nm), t in zip(pups, await _ai_tiles(pg, pups, ax, ay, size)):
                tiles.append(_label(t, f"あい {nm}  X {np.clip(ax, -1, 1):+.2f}  Y {np.clip(ay, -1, 1):+.2f}"))
            fr = Image.new("RGB", (size * len(tiles), size), (255, 255, 255))
            for j, t in enumerate(tiles): fr.paste(t, (j * size, 0))
            fr.save(tmp / f"o{i:04d}.png")
    out = Path(args.out); out.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(args.fps), "-i", str(tmp / "o%04d.png"), "-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2",
                    "-pix_fmt", "yuv420p", "-c:v", "libx264", "-crf", "20", str(out)], check=True)
    shutil.rmtree(tmp)
    print("書いた:", out, f"{len(files)} コマ")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["analyze", "fit", "debug", "compare", "sheet", "video"])
    ap.add_argument("--before", help="compare / sheet / video: 前として比べる git の版")
    ap.add_argument("--fps", type=int, default=10)
    ap.add_argument("--frames", default="1,5,15,18,23,27,31,49,61,90,109,127")
    ap.add_argument("--out", default="goal_debug.png")
    ap.add_argument("--scale", type=float, default=0.75)
    a = ap.parse_args()
    if a.cmd in ("compare", "sheet", "video"):
        import asyncio
        asyncio.run({"compare": cmd_compare, "sheet": cmd_sheet, "video": cmd_video}[a.cmd](a))
    else:
        {"analyze": cmd_analyze, "fit": cmd_fit, "debug": cmd_debug}[a.cmd](a)
