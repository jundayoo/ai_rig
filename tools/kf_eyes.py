#!/usr/bin/env python3
"""目まわりの動き(黒目・瞳孔・ハイライト・まばたき・表情の切り替え)を、目標の動画とあいで同じ物差しで測る道具。

  video:  目標の動画(source/goal_video/goal.mp4)の全コマから、目まわりの目印を色で拾って数字だけ書く(--cache の npz)
          他の人のモデルなので、絵は保存しない。数字とグラフだけ
  puppet: あい(オフスクリーンの人形。kf_cdp)を同じ形の刺激(目線の段・自動まばたき・表情の切り替え)で動かして、同じ数字を書く
  report: 2 つの数字から docs/qa/motion/goal_eyes.md・グラフ(目標は数字のグラフだけ)・あいの要所のコマを書く
  pupil:  首を振って止めた時の、黒目の中の瞳孔の位置(向いている方向 +)を見本とあいで並べる(F32。--before <版> --rev <版>。外れ = 終了コード 1)

単位: 目標の動画は「頭の丸の半径 R」(髪の無い頭の上の輪郭に合わせた円)と、目ごとの「黒目の幅 W」。
      あいは rig の黒目の半径(irisFx.r)と、正面の瞳と瞳の間。黒目の中の動き(瞳孔・ハイライト)は黒目の幅に対する比で比べる。

使い方(ai_rig の中で):
  uv run -q --with websockets --with pillow --with numpy --with scipy --with opencv-python-headless python tools/kf_eyes.py video
  uv run -q --with websockets --with pillow --with numpy --with scipy --with opencv-python-headless python tools/kf_eyes.py puppet
  uv run -q --with websockets --with pillow --with numpy --with scipy --with opencv-python-headless python tools/kf_eyes.py report
"""
import argparse, asyncio, json, math, subprocess, sys
from pathlib import Path
import kf_model

import numpy as np
from scipy import ndimage as ndi

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
GOAL = ROOT / "source/goal_video/goal.mp4"
OUT = ROOT / "docs/qa/motion"
CACHE = Path("/private/tmp/claude-501/-Users-jun------/7e1d89ad-0e43-4289-94f9-5ad8d9763b5b/scratchpad/eyes")
FPS = 60.0


# ---------------------------------------------------------------- 目標の動画: 1 コマの目印
def _rgb(a):
    return (a[..., 0].astype(np.int16), a[..., 1].astype(np.int16), a[..., 2].astype(np.int16))


def _head(r, g, b):
    bg = (b - g > 14) & (r - g < 18)
    head = ~ndi.binary_closing(bg, np.ones((3, 3)), border_value=1)
    lab, n = ndi.label(head)
    if n == 0: return None
    return ndi.binary_fill_holes(lab == (np.argmax(ndi.sum(head, lab, range(1, n + 1))) + 1))


_DISK = None


def _circle(head):
    """髪の無い頭の、上半分の輪郭に合わせた円 (cx, cy, R)"""
    global _DISK
    if _DISK is None:
        yy, xx = np.mgrid[-12:13, -12:13]; _DISK = xx * xx + yy * yy <= 144
    sm = ndi.binary_opening(head, _DISK)
    edge = sm & ~ndi.binary_erosion(sm)
    edge[:3] = edge[-3:] = False; edge[:, :3] = edge[:, -3:] = False
    ys, xs = np.nonzero(edge)
    if len(ys) < 60: return None
    top = ys < ys.min() + 0.45 * (ys.max() - ys.min())
    A = np.stack([2 * xs[top], 2 * ys[top], np.ones(top.sum())], 1).astype(float)
    s = np.linalg.lstsq(A, (xs[top] ** 2 + ys[top] ** 2).astype(float), rcond=None)[0]
    return float(s[0]), float(s[1]), math.sqrt(s[2] + s[0] ** 2 + s[1] ** 2)


def _phase(a, b):
    """2 枚(同じ大きさ)のずれ (dx, dy) px。a を基準に b がどれだけ動いたか"""
    import cv2
    win = cv2.createHanningWindow(a.shape[::-1], cv2.CV_32F)
    (dx, dy), resp = cv2.phaseCorrelate(a.astype(np.float32), b.astype(np.float32), win)
    return dx, dy, resp


def measure_frame(a, prev=None):
    """a = RGB(480px)。目まわりの目印を px で返す(拾えない物は無し)。prev = 前のコマの結果(目を閉じている間の目の場所)"""
    import cv2
    r, g, b = _rgb(a)
    head = _head(r, g, b)
    if head is None: return None
    c = _circle(head)
    if c is None: return None
    o = {"cx": c[0], "cy": c[1], "R": c[2]}
    R = c[2]
    inner = ndi.binary_erosion(head, iterations=5)
    # 黒目の濃い所(あざやかなマゼンタ)。口の中の赤(b - g が小さい)とは分かれる
    core = (g < 120) & (r - g > 50) & (b - g > 35) & inner
    lab, n = ndi.label(core)
    blobs = []
    if n:
        sz = ndi.sum(core, lab, range(1, n + 1))
        for i in np.argsort(-sz)[:4]:
            if sz[i] < 80: break
            ys, xs = np.nonzero(lab == i + 1)
            if not (c[1] - 0.4 * R < ys.mean() < c[1] + 1.0 * R): continue
            if ys.max() - ys.min() < 6 or (xs.max() - xs.min()) > 2.5 * (ys.max() - ys.min()) + 6: continue     # 閉じた目の線(細長い)は黒目ではない
            blobs.append((float(xs.mean()), float(ys.mean()), i + 1))
    blobs = blobs[:2]
    # 左右の割り当て: 2 つなら x の順。1 つなら前のコマの近い方
    side_of = {}
    if len(blobs) == 2:
        bl = sorted(blobs)
        if abs(bl[1][0] - bl[0][0]) > 0.25 * R: side_of = {"L": bl[0], "R": bl[1]}
        else: blobs = [max(blobs, key=lambda t: (lab == t[2]).sum())]
    if len(blobs) == 1 and prev:
        x, y, k = blobs[0]
        dl = math.hypot(x - prev.get("L_pos", [1e9, 1e9])[0], y - prev.get("L_pos", [1e9, 1e9])[1])
        dr_ = math.hypot(x - prev.get("R_pos", [1e9, 1e9])[0], y - prev.get("R_pos", [1e9, 1e9])[1])
        side_of = {("L" if dl < dr_ else "R"): blobs[0]}
    if len(side_of) == 2:
        (lx, ly, _), (rx, ry, _) = side_of["L"], side_of["R"]
        o["roll"] = math.degrees(math.atan2(ry - ly, rx - lx))
    magenta = (r - g > 42) & (b - g > 18) & inner
    white = np.minimum(np.minimum(r, g), b) > 228
    dark = (np.maximum(np.maximum(r, g), b) < 165) & (np.abs(r - b) < 45) & (r - g < 60) & inner
    sclera = (r - g < 4) & (b - g > -10) & (np.minimum(np.minimum(r, g), b) > 165) & (np.maximum(np.maximum(r, g), b) < 249) & inner
    H_, W_ = head.shape
    for side in "LR":
        if side in side_of:
            x, y, k = side_of[side]
            # 黒目の全体: 濃い所から、マゼンタ(下の明るい所も入る)を近くまで広げ、穴(瞳孔の中・ハイライト)を埋める
            seed = lab == k
            sy, sx = np.nonzero(seed)
            lim = np.zeros_like(head)
            sh = sy.max() + 1 - sy.min()
            lim[max(0, sy.min() - 2):min(H_, sy.max() + 1 + int(0.6 * sh)), max(0, sx.min() - 2):min(W_, sx.max() + 3)] = True
            grow = ndi.binary_dilation(seed, iterations=max(3, int(0.6 * sh))) & (magenta | white | seed) & lim
            l2, _ = ndi.label(grow)
            im = np.isin(l2, np.unique(l2[seed]))
            im = ndi.binary_fill_holes(ndi.binary_closing(im, np.ones((3, 3)), iterations=2))
            ys, xs = np.nonzero(im)
            x0, x1, y0, y1 = xs.min(), xs.max() + 1, ys.min(), ys.max() + 1
            o[f"{side}_iris"] = [float((x0 + x1) / 2), float((y0 + y1) / 2), float(x0), float(y0), float(x1), float(y1), float(len(xs)),
                                 float(xs.mean()), float(ys.mean())]
            o[f"{side}_pos"] = [float((x0 + x1) / 2), float(y1)]
            # ハイライト: 黒目の上 75% の、いちばん大きい真っ白の粒
            hb = np.zeros_like(head); hb[y0:y0 + int(0.75 * (y1 - y0)) + 1, x0:x1] = True
            hl = (np.minimum(np.minimum(r, g), b) > 238) & hb & im
            l7, n7 = ndi.label(hl)
            if n7:
                s7 = ndi.sum(hl, l7, range(1, n7 + 1)); k7 = int(np.argmax(s7)) + 1
                if 3 <= s7[k7 - 1] <= 0.12 * len(xs):
                    hy, hx = np.nonzero(l7 == k7); o[f"{side}_hl"] = [float(hx.mean()), float(hy.mean()), float(len(hx))]
            # 瞳孔: 黒目の箱の真ん中 55% の楕円の中の、濃い輪(明るさの下 25%・マゼンタ)の、真ん中にいちばん近いかたまり
            yy_, xx_ = np.mgrid[0:H_, 0:W_]
            ell = (((xx_ - (x0 + x1) / 2) / (0.55 * (x1 - x0) / 2)) ** 2 + ((yy_ - (y0 + y1) / 2) / (0.55 * (y1 - y0) / 2)) ** 2) <= 1
            ell &= im
            if ell.sum() >= 30:
                lum = r + g + b
                cut = np.percentile(lum[ell], 25)
                pm = ell & (lum <= cut) & (r - g > 40)
                l8, n8 = ndi.label(pm)
                if n8:
                    cs = [ndi.center_of_mass(l8 == j + 1) for j in range(n8)]
                    s8 = ndi.sum(pm, l8, range(1, n8 + 1))
                    dd = [math.hypot(cx_ - (x0 + x1) / 2, cy_ - (y0 + y1) / 2) - 0.5 * math.sqrt(ss) for (cy_, cx_), ss in zip(cs, s8)]
                    j8 = int(np.argmin(dd))
                    if s8[j8] >= 6:
                        o[f"{side}_pupil"] = [float(cs[j8][1]), float(cs[j8][0]), float(s8[j8])]
            # 黒目の中の模様(瞳孔・照り返し)が、黒目の輪郭に対してどれだけずれたか: 黒目の箱を 48px に直した明るさ
            crop = a[y0:y1, x0:x1].astype(np.float32).mean(2)
            crop = np.minimum(crop, 200)                     # ハイライトの白を抑える(瞳孔の濃い形で合わせる)
            crop = cv2.resize(crop, (48, 48), interpolation=cv2.INTER_AREA)
            yy2, xx2 = np.mgrid[0:48, 0:48]
            crop = np.where(((xx2 - 23.5) / 17) ** 2 + ((yy2 - 23.5) / 17) ** 2 <= 1, crop, crop.mean())   # 輪郭(黒目の縁)は使わず、中の模様だけで合わせる
            o[f"{side}_patch"] = crop.astype(np.float32)
            # 目の開き(白目 + 黒目): 黒目のまわりの白目
            near = np.zeros_like(head)
            ex0, ex1 = max(0, int(x0 - 1.0 * (x1 - x0))), min(W_, int(x1 + 1.0 * (x1 - x0)))
            near[max(0, y0 - int(0.3 * (x1 - x0))):min(H_, y1 + 4), ex0:ex1] = True
            op = ndi.binary_closing((sclera & near) | im, np.ones((3, 3)))
            l3, _ = ndi.label(op)
            om = np.isin(l3, np.unique(l3[im]))
            oys, oxs = np.nonzero(om)
            o[f"{side}_open"] = [float(oxs.min()), float(oys.min()), float(oxs.max() + 1), float(oys.max() + 1), float(len(oxs))]
            ref = (x0, x1, y0, y1)
        elif prev and f"{side}_pos" in prev:
            px_, py_ = prev[f"{side}_pos"]; o[f"{side}_pos"] = [px_, py_]
            w = prev.get(f"{side}_w", 0.25 * R)
            ref = (int(px_ - w / 2), int(px_ + w / 2), int(py_ - w), int(py_))
        else:
            continue
        x0, x1, y0, y1 = ref
        w = x1 - x0
        o[f"{side}_w"] = float(w)
        # 上まぶた(まつ毛): 目の上の濃い線。黒目の幅の 1.6 倍の帯で、いちばん大きいかたまり
        lb = np.zeros_like(head)
        lb[max(0, int(y0 - 0.9 * w)):min(H_, int(y1 + 0.2 * w)), max(0, int(x0 - 0.8 * w)):min(W_, int(x1 + 0.8 * w))] = True
        lm = dark & lb
        l4, n4 = ndi.label(ndi.binary_dilation(lm, iterations=1))
        if n4:
            s4 = ndi.sum(lm, l4, range(1, n4 + 1)); k4 = int(np.argmax(s4)) + 1
            if s4[k4 - 1] >= 30:
                ly_, lx_ = np.nonzero((l4 == k4) & lm)
                mid = np.abs(lx_ - (x0 + x1) / 2) <= max(2, 0.15 * w)     # 黒目の真ん中の列での、まつ毛のいちばん下(= まぶたの縁)
                o[f"{side}_lash"] = [float(lx_.mean()), float(ly_.mean()), float(lx_.min()), float(ly_.min()), float(lx_.max() + 1), float(ly_.max() + 1),
                                     float(len(lx_)), float(ly_[mid].max() + 1) if mid.any() else float("nan")]
        # 眉: 目の上 0.15R〜0.65R の、肌より赤い線(後ろ頭のピンクは外す)
        bb = np.zeros_like(head)
        top = o.get(f"{side}_lash", [0, 0, 0, y0])[3]
        bb[max(0, int(top - 0.65 * R)):max(0, int(top - 0.12 * R)), max(0, int(x0 - 0.6 * w)):min(W_, int(x1 + 0.6 * w))] = True
        brow = (r - g > 22) & (r - g < 60) & (b - g < 25) & bb & ndi.binary_erosion(head, iterations=12)
        if brow.sum() >= 15:
            l5, n5 = ndi.label(ndi.binary_dilation(brow, iterations=1))
            s5 = ndi.sum(brow, l5, range(1, n5 + 1))
            # 大きい物のうち、黒目の真上にいちばん近い物(となりの目の眉を拾わない)
            cxs = np.array([np.nonzero(l5 == j + 1)[1].mean() for j in range(n5)])
            ok5 = s5 >= 0.3 * s5.max()
            k5 = int(np.argmin(np.where(ok5, np.abs(cxs - (x0 + x1) / 2), 1e9))) + 1
            by, bx = np.nonzero((l5 == k5) & brow)
            if len(bx) >= 12 and bx.max() > bx.min():
                p = np.polyfit(bx - bx.mean(), by, 1)
                o[f"{side}_brow"] = [float(bx.mean()), float(by.mean()), float(p[0]), float(len(bx)), float(by.min())]
        # ほお紅: 目の下 0.15R〜0.4R の赤み(r - g の平均)
        cb = np.zeros_like(head)
        cb[int(y1 + 0.12 * R):int(y1 + 0.4 * R), max(0, int(x0 - 0.3 * w)):int(x1 + 0.3 * w)] = True
        cb &= inner
        if cb.sum() > 30: o[f"{side}_blush"] = float((r - g)[cb].mean())
    # 口: 両目の下・真ん中の、濃い線か口の中(赤)のいちばん大きいかたまり
    if "L_pos" in o and "R_pos" in o:
        mx = (o["L_pos"][0] + o["R_pos"][0]) / 2; ly = max(o["L_pos"][1], o["R_pos"][1])
        mb = np.zeros_like(head)
        mb[int(ly + 0.15 * R):min(H_, int(ly + 0.85 * R)), max(0, int(mx - 0.5 * R)):min(W_, int(mx + 0.5 * R))] = True
        mouth = (((r + g + b) < 600) | ((r - g > 60) & (b - g < 40))) & mb & ndi.binary_erosion(head, iterations=10)
        l6, n6 = ndi.label(ndi.binary_dilation(mouth, iterations=1))
        if n6:
            s6 = ndi.sum(mouth, l6, range(1, n6 + 1)); k6 = int(np.argmax(s6)) + 1
            if s6[k6 - 1] >= 4:
                my, mx_ = np.nonzero((l6 == k6) & mouth)
                o["mouth"] = [float(mx_.mean()), float(my.mean()), float(mx_.max() + 1 - mx_.min()), float(my.max() + 1 - my.min()), float(len(mx_)),
                              float(my.min()), float(my.max() + 1)]
    return o


def cmd_video(args):
    import cv2
    ts = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "frame=pts_time",
                         "-of", "csv=p=0", str(GOAL)], capture_output=True, text=True).stdout.split()
    ts = np.array([float(x) for x in ts if x.strip()])
    cap = cv2.VideoCapture(str(GOAL))
    rows = []
    i = 0
    while True:
        ok, bgr = cap.read()
        if not ok: break
        a = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
        rows.append(measure_frame(a, next((r for r in reversed(rows[-30:]) if r), None)))
        i += 1
        if i % 200 == 0: print(f"  {i} コマ", flush=True)
    t = ts[:len(rows)] if len(ts) >= len(rows) else np.arange(len(rows)) / FPS
    CACHE.mkdir(parents=True, exist_ok=True)
    # 黒目の中の模様のずれ(黒目の箱に対して。前後 0.5 秒の中央の模様との差、黒目の幅に対する比)。模様(絵)は残さず、ずれの数字だけ書く
    for s in "LR":
        pt = np.full((len(rows), 48, 48), np.nan, np.float32)
        for i, r in enumerate(rows):
            if r and f"{s}_patch" in r: pt[i] = r.pop(f"{s}_patch")
        okp = np.isfinite(pt).all((1, 2))
        for i, r in enumerate(rows):
            if not (r and okp[i]): continue
            m = (np.abs(t - t[i]) < 0.5) & okp
            if m.sum() < 8: continue
            dx, dy, resp = _phase(np.median(pt[m], 0), pt[i])
            if resp > 0.2: r[f"{s}_tex"] = [float(dx / 48), float(dy / 48)]
        del pt
    (CACHE / "goal_frames.json").write_text(json.dumps({"t": t.tolist(), "rows": rows}))
    ok = sum(r is not None for r in rows)
    print(f"{len(rows)} コマ中 {ok} コマで目印を拾った → {CACHE / 'goal_frames.json'}")


# ---------------------------------------------------------------- 目標の動画: 数字の列にする
def _col(rows, key, i):
    return np.array([np.nan if (r is None or key not in r) else (r[key][i] if isinstance(r[key], list) else r[key]) for r in rows], float)


def goal_signals():
    """目標の動画の目印を、等間隔(60 Hz)の数字の列にする。返す dict の値は全部 長さ N の配列(拾えないコマは nan)"""
    d = json.loads((CACHE / "goal_frames.json").read_text())
    t0 = np.array(d["t"]); rows = d["rows"]
    raw = {"R": _col(rows, "R", 0), "cx": _col(rows, "cx", 0), "cy": _col(rows, "cy", 0), "roll": _col(rows, "roll", 0)}
    for s in "LR":
        iw = _col(rows, f"{s}_iris", 4) - _col(rows, f"{s}_iris", 2)
        ih = _col(rows, f"{s}_iris", 5) - _col(rows, f"{s}_iris", 3)
        has_eye = np.array([r is not None and f"{s}_pos" in r for r in rows])
        # 黒目の幅の基準: 前後 1 秒の、見えている黒目の幅の 90% 点(まぶたで欠けても変わらない)
        wref = np.full(len(rows), np.nan)
        for i in range(len(rows)):
            m = (np.abs(t0 - t0[i]) < 1.0) & np.isfinite(iw)
            if m.sum() >= 5: wref[i] = np.percentile(iw[m], 90)
        op = np.where(np.isfinite(ih), ih / wref, np.where(has_eye, 0.0, np.nan))     # 黒目が見えない = 閉じている
        raw[f"{s}_open"] = op
        raw[f"{s}_wref"] = wref
        raw[f"{s}_iw"] = iw; raw[f"{s}_ih"] = ih
        raw[f"{s}_asp"] = ih / iw
        raw[f"{s}_area"] = _col(rows, f"{s}_iris", 6) / wref ** 2
        icx = _col(rows, f"{s}_iris", 0); iby = _col(rows, f"{s}_iris", 5)
        raw[f"{s}_icx"] = icx; raw[f"{s}_iby"] = iby
        # ハイライトの、黒目の箱の真ん中からのずれ(黒目の幅で割る)
        raw[f"{s}_hlx"] = (_col(rows, f"{s}_hl", 0) - icx) / wref
        raw[f"{s}_hly"] = (_col(rows, f"{s}_hl", 1) - _col(rows, f"{s}_iris", 1)) / wref
        # 目線: 黒目の真ん中の、まつ毛の箱の真ん中からのずれ(まつ毛の箱の幅で割る)
        lx0, lx1 = _col(rows, f"{s}_lash", 2), _col(rows, f"{s}_lash", 4)
        raw[f"{s}_gaze"] = (icx - (lx0 + lx1) / 2) / (lx1 - lx0)
        raw[f"{s}_lid"] = (_col(rows, f"{s}_lash", 7) - _col(rows, f"{s}_lash", 3)) / wref    # まぶたの縁(黒目の真ん中の列)の、まつ毛の上からの深さ
        raw[f"{s}_browy"] = (_col(rows, f"{s}_lash", 3) - _col(rows, f"{s}_brow", 1)) / raw["R"]      # 眉の、まつ毛の上からの高さ(上が +)
        raw[f"{s}_pux"] = (_col(rows, f"{s}_pupil", 0) - icx) / wref
        raw[f"{s}_puy"] = (_col(rows, f"{s}_pupil", 1) - _col(rows, f"{s}_iris", 1)) / wref
        raw[f"{s}_sock"] = ((lx0 + lx1) / 2 - raw["cx"]) / raw["R"]                      # 目の場所(まつ毛の箱の真ん中)の、頭の丸の真ん中からの横のずれ = 首の向きの代わり
        raw[f"{s}_irx"] = (icx - raw["cx"]) / raw["R"]
        raw[f"{s}_browtilt"] = _col(rows, f"{s}_brow", 2)
        raw[f"{s}_blush"] = _col(rows, f"{s}_blush", 0)
        raw[f"{s}_texx"], raw[f"{s}_texy"] = _col(rows, f"{s}_tex", 0), _col(rows, f"{s}_tex", 1)
    raw["mouth_area"] = _col(rows, "mouth", 4) / raw["R"] ** 2
    raw["mouth_w"] = _col(rows, "mouth", 2) / raw["R"]
    raw["mouth_h"] = _col(rows, "mouth", 3) / raw["R"]
    raw["mouth_y"] = (_col(rows, "mouth", 1) - raw["cy"]) / raw["R"]
    # 等間隔に直す(VFR の録画なので)。2 コマより長く拾えない所は nan のまま
    T = np.arange(0, t0[-1], 1 / FPS)
    out = {"t": T}
    for k, v in raw.items():
        ok = np.isfinite(v)
        if ok.sum() < 2: out[k] = np.full(len(T), np.nan); continue
        y = np.interp(T, t0[ok], v[ok])
        # 近くに本物のコマが無い所は nan
        j = np.searchsorted(t0[ok], T)
        gap = np.minimum(np.abs(t0[ok][np.clip(j, 0, ok.sum() - 1)] - T), np.abs(t0[ok][np.clip(j - 1, 0, ok.sum() - 1)] - T))
        y[gap > 2.5 / FPS] = np.nan
        out[k] = y
    return out


# ---------------------------------------------------------------- 物差し(目標とあいで同じ式)
def _med(v, n):
    """nan を無視した移動中央値(n コマ)"""
    out = np.full(len(v), np.nan)
    h = n // 2
    for i in range(len(v)):
        w = v[max(0, i - h):i + h + 1]
        w = w[np.isfinite(w)]
        if len(w): out[i] = np.median(w)
    return out


def _cross(t, v, level, i0, i1, up):
    """t[i0:i1] で v が level を(up なら下から上へ)最初に越える時刻(1 次補間)"""
    for i in range(max(i0, 1), min(i1, len(v))):
        a, b = v[i - 1], v[i]
        if not (np.isfinite(a) and np.isfinite(b)): continue
        if (up and a < level <= b) or (not up and a > level >= b):
            return t[i - 1] + (level - a) / (b - a) * (t[i] - t[i - 1])
    return None


def ease_shape(u):
    """0→1 の途中の形。速さがいちばん速い所が前寄り(<0.5 = 出だしが速い・ease-out)か後ろ寄りか、と
    よく合う曲線(直線 / smoothstep / ease-in t² / ease-out 1-(1-t)² / 指数)"""
    u = np.asarray(u, float)
    x = np.linspace(0, 1, len(u))
    cands = {"直線": x, "smoothstep(ゆっくり→速い→ゆっくり)": x * x * (3 - 2 * x), "ease-in(ゆっくり出る)": x * x,
             "ease-out(パッと出てゆっくり着く)": 1 - (1 - x) ** 2, "指数(出だしが最速)": (1 - np.exp(-3 * x)) / (1 - np.exp(-3))}
    err = {k: float(np.sqrt(np.mean((u - c) ** 2))) for k, c in cands.items()}
    sp = np.diff(u)
    peak = float((np.argmax(sp) + 0.5) / len(sp)) if len(sp) else float("nan")
    return min(err, key=err.get), err, peak


def blink_events(t, op, base_min=0.5, max_closed=0.5):
    """目の開き op(1 前後 = ふだん)の列からまばたきを拾う。閉じた時間が max_closed 秒より長い物(表情で目を閉じた)は外す。
    1 回ごとに: 閉じる(90%→10%)・閉じたまま(10% 未満)・開く(10%→90%)の秒、開いた後の行き過ぎ(ふだんの何割大きく開くか)、落ち着きの秒、途中の形"""
    ev = []
    n = len(op)
    i = 1
    while i < n:
        if not (np.isfinite(op[i]) and op[i] < 0.25):
            i += 1; continue
        k = i
        while k < n and (not np.isfinite(op[k]) or op[k] < 0.25): k += 1
        pre = op[max(0, i - 40):max(0, i - 6)]
        pre = pre[np.isfinite(pre) & (pre > base_min)]
        if len(pre) < 5 or k >= n - 10 or (t[k] - t[i]) > max_closed:
            i = k + 1; continue
        base = float(np.median(pre))
        lo, hi = 0.1 * base, 0.9 * base
        # 閉じ始め: i から戻って、最後に 90% より上だった所
        j = i
        while j > 0 and not (np.isfinite(op[j]) and op[j] >= hi): j -= 1
        a = _cross(t, op, hi, j, i + 1, False); b_ = _cross(t, op, lo, j, i + 2, False)
        c = _cross(t, op, lo, k - 1, min(n, k + 30), True); d = _cross(t, op, hi, k - 1, min(n, k + 45), True)
        if None in (a, b_, c, d) or (b_ - a) > 0.3 or (d - c) > 0.5:
            i = k + 1; continue
        m = (t >= d) & (t <= d + 0.6)
        peak = float(np.nanmax(op[m])) if np.isfinite(op[m]).any() else float("nan")
        settle = 0.0
        for q in np.nonzero((t >= d) & (t <= d + 1.0))[0][::-1]:
            if np.isfinite(op[q]) and abs(op[q] - base) > 0.08 * base: settle = float(t[q] - d); break
        ic = (t >= a - 1e-9) & (t <= b_ + 1e-9); io = (t >= c - 1e-9) & (t <= d + 1e-9)
        ev.append({"start": float(a), "close": float(b_ - a), "hold": float(c - b_), "open": float(d - c), "base": base,
                   "over": peak / base - 1, "settle": settle,
                   "u_close": np.clip((base - op[ic]) / base, 0, 1.2).tolist(), "u_open": np.clip(op[io] / base, 0, 1.5).tolist()})
        i = k + 1
    return ev


def step_metrics(t, v, t_on, t_end, pre=0.25, post=0.35):
    """t_on〜t_end の間の 1 回の変化を、前の高さ → 後の高さとして測る(10%・90%・行き過ぎ・落ち着き・途中のコマ)"""
    m0 = (t >= t_on - pre) & (t < t_on); m1 = (t > t_end) & (t <= t_end + post)
    if np.isfinite(v[m0]).sum() < 3 or np.isfinite(v[m1]).sum() < 3: return None
    a, b = float(np.nanmedian(v[m0])), float(np.nanmedian(v[m1]))
    D = b - a
    i0, i1 = np.searchsorted(t, t_on - pre), np.searchsorted(t, t_end + post)
    up = D > 0
    t10 = _cross(t, v, a + 0.1 * D, i0, i1, up); t50 = _cross(t, v, a + 0.5 * D, i0, i1, up); t90 = _cross(t, v, a + 0.9 * D, i0, i1, up)
    seg = v[i0:i1]; ts = t[i0:i1]
    over = float(np.nanmax((seg - b) / D)) if np.isfinite(seg).any() else float("nan")       # 後の高さを越えた分(変化の量に対する比)
    t_peak = float(ts[int(np.nanargmax((seg - a) / D))]) if np.isfinite(seg).any() else None
    # 落ち着き: 後の高さの ±10% の外にいた最後の時刻
    out_ = np.nonzero(np.isfinite(seg) & (np.abs(seg - b) > 0.1 * abs(D)))[0]
    t_set = float(ts[out_[-1]]) if len(out_) else None
    mid = int(np.sum(np.isfinite(seg) & ((seg - a) / D > 0.2) & ((seg - a) / D < 0.8)))
    steps = np.abs(np.diff(seg)) / abs(D)
    return {"from": a, "to": b, "delta": D, "t10": t10, "t50": t50, "t90": t90, "settle": t_set, "over": max(0.0, over), "t_peak": t_peak,
            "mid_frames": mid, "max_step": float(np.nanmax(steps)) if np.isfinite(steps).any() else float("nan")}


def damped_fit(t, y):
    """y(t) = A·e^(-ζωt)·cos(ω_d t + φ) + c に合わせる(振れの hz と減衰比 ζ)。合わなければ None"""
    from scipy.optimize import curve_fit
    ok = np.isfinite(y)
    t, y = t[ok], y[ok]
    if len(t) < 8: return None
    y0 = y - y[-min(5, len(y)):].mean()
    best = None
    for f0 in (1.0, 2.0, 3.0, 4.5, 6.0, 8.0):
        try:
            f = lambda tt, A, z, w, ph, c: A * np.exp(-z * w * tt) * np.cos(w * np.sqrt(max(1e-6, 1 - z * z)) * tt + ph) + c
            P, _ = curve_fit(f, t - t[0], y0, p0=[np.max(np.abs(y0)) or 1e-3, 0.3, 2 * np.pi * f0, 0, 0],
                             bounds=([-10, 0.01, 2 * np.pi * 0.3, -np.pi * 2, -10], [10, 0.99, 2 * np.pi * 15, np.pi * 2, 10]), maxfev=4000)
            r = np.mean((f(t - t[0], *P) - y0) ** 2)
            if best is None or r < best[0]: best = (r, P)
        except Exception:
            pass
    if best is None: return None
    r, (A, z, w, ph, c) = best
    r2 = 1 - r / max(1e-12, np.var(y0))
    return {"hz": float(w / (2 * np.pi)), "zeta": float(z), "amp": float(abs(A)), "r2": float(r2)}


def arx2(y, u, fps=FPS):
    """y[n] = a1·y[n-1] + a2·y[n-2] + b0·u[n] + b1·u[n-1] + c を、つながっている所だけで解く(最小 2 乗)。
    極からばねの hz・減衰比 ζ、定常のゲイン(u が 1 動いた時に y がいくら動くか)を返す"""
    X, Y = [], []
    for n in range(2, len(y)):
        row = [y[n - 1], y[n - 2], u[n], u[n - 1], 1.0]
        if np.isfinite(row).all() and np.isfinite(y[n]): X.append(row); Y.append(y[n])
    if len(Y) < 40: return None
    X, Y = np.array(X), np.array(Y)
    th, *_ = np.linalg.lstsq(X, Y, rcond=None)
    a1, a2, b0, b1, c = th
    pred = X @ th
    r2 = 1 - np.mean((Y - pred) ** 2) / max(1e-12, np.var(Y))
    roots = np.roots([1, -a1, -a2])
    out = {"n": len(Y), "r2": float(r2), "gain": float((b0 + b1) / (1 - a1 - a2)) if abs(1 - a1 - a2) > 1e-6 else float("nan")}
    if np.iscomplexobj(roots) and abs(roots[0].imag) > 1e-9:
        sc = np.log(roots[0]) * fps                     # 連続の極 s = -ζω ± jω√(1-ζ²)
        w = abs(sc); out.update(hz=float(w / (2 * np.pi)), zeta=float(-sc.real / w), osc=True)
    else:
        rr = [float(np.real(x)) for x in roots]
        tau = [(-1 / (np.log(abs(x)) * fps)) if 0 < abs(x) < 1 else float("inf") for x in rr]
        out.update(osc=False, tau=tau)
    return out


def spring_from_rise(over, t_rise):
    """2 次のばねの段の応答: 行き過ぎ量(比)と 10→90% の時間 → 固有の hz と減衰比 ζ(10→90% ≈ (1 - 0.4167ζ + 2.917ζ²)/ω)"""
    if over is None or over <= 0.005 or not t_rise or t_rise <= 0: return None
    L = math.log(over)
    z = -L / math.sqrt(math.pi ** 2 + L * L)
    w = (1 - 0.4167 * z + 2.917 * z * z) / t_rise
    return {"hz": w / (2 * math.pi), "zeta": z}


def spring_from_step(over, t_peak):
    """2 次のばねの段の応答: 行き過ぎ量(比)とピークの時刻 → 固有の hz と減衰比 ζ"""
    if over is None or over <= 0.005 or t_peak is None or t_peak <= 0: return None
    L = math.log(over)
    z = -L / math.sqrt(math.pi ** 2 + L * L)
    wd = math.pi / t_peak
    return {"hz": wd / math.sqrt(1 - z * z) / (2 * math.pi), "zeta": z}


# ---------------------------------------------------------------- 目標の動画: まとめの数字
def head_stops(S):
    """頭の横の動き(頭の丸の真ん中。速さ > 0.4R/秒 が 0.12 秒以上)の、止まった時刻(速さがピークの 10% を切った所)と振れ幅"""
    t = S["t"]
    cx = _med(S["cx"], 5) / np.nanmedian(S["R"])
    v = np.gradient(cx) * FPS
    mov = np.abs(v) > 0.4
    out = []; i = 0
    while i < len(t):
        if not mov[i]: i += 1; continue
        j = i
        while j < len(t) and mov[j]: j += 1
        if t[j - 1] - t[i] > 0.12:
            pk = i + int(np.nanargmax(np.abs(v[i:j])))
            st = pk
            while st < len(t) - 1 and abs(v[st]) > 0.1 * abs(v[pk]): st += 1
            amp = cx[min(len(t) - 1, j + 10)] - cx[max(0, i - 10)]
            out.append((st, float(amp), float(t[i]), float(t[j - 1])))
        i = j
    return out


def event_average(S, keys, stops, pre=18, post=48):
    """頭が止まった時刻にそろえた平均(両目・目を閉じていない時だけ)。値は止まった後の高さを 0、頭の動きの向きを + にそろえる"""
    W = np.arange(-pre, post + 1)
    acc = {k: [] for k in keys}
    for st, amp, *_ in stops:
        if st - pre < 0 or st + post >= len(S["t"]): continue
        for s in "LR":
            if np.nanmin(S[f"{s}_open"][st - pre:st + post]) < 0.4: continue
            for k, f in keys.items():
                seg = f(S, s)[st + W]
                if np.isfinite(seg).sum() < 0.75 * len(W): continue
                acc[k].append((seg - np.nanmedian(seg[-12:])) * np.sign(amp))
    res = {}
    for k, L in acc.items():
        if not L: continue
        A = np.array(L)
        res[k] = {"n": len(A), "t": (W / FPS).tolist(), "mean": np.nanmean(A, 0).tolist(), "se": (np.nanstd(A, 0) / np.sqrt(len(A))).tolist()}
    return res


def reopen_template(t, op, evs):
    """まばたきで開いた後の目の開き(開いた後の落ち着いた高さ = 1)を、10% を越えた時刻にそろえて平均"""
    W = np.arange(-6, 49)
    rows = []
    for e in evs:
        c = e["start"] + e["close"] + e["hold"]
        i = int(np.searchsorted(t, c))
        if i - 6 < 0 or i + 60 >= len(t): continue
        post = op[i + 27:i + 54]
        if np.isfinite(post).sum() < 10: continue
        lvl = np.nanmedian(post)
        if lvl < 0.4: continue
        rows.append(op[i + W] / lvl)
    if not rows: return None
    A = np.array(rows)
    m = np.nanmean(A, 0)
    k = int(np.nanargmax(m))
    after = np.nonzero(np.abs(m[k:] - 1) > 0.05)[0]
    i90 = next((q for q in range(len(m)) if m[q] >= 0.9), None)
    return {"n": len(A), "t": (W / FPS).tolist(), "mean": m.tolist(), "peak": float(m[k] - 1), "t_peak": float(W[k] / FPS),
            "t90": float(W[i90] / FPS) if i90 is not None else None,
            "settle": float((W[k + after[-1]] if len(after) else W[k]) / FPS)}


EXPR_FEATS = {
    "目(開き)": lambda S: _med(np.nanmean([S["L_open"], S["R_open"]], 0), 19),       # 0.3 秒の中央値でまばたきを消す
    "眉(高さ)": lambda S: np.nanmean([(S["L_iby"] - _col_brow(S, "L")) / S["R"], (S["R_iby"] - _col_brow(S, "R")) / S["R"]], 0),
    "口(縦)": lambda S: S["mouth_h"],
    "口(横)": lambda S: S["mouth_w"],
    "ほお紅": lambda S: np.nanmean([S["L_blush"], S["R_blush"]], 0),
}
_BROW = {}


def _col_brow(S, s):
    return _BROW[s]


def expr_events(S, min_feats=2, thr=0.22, win=0.3):
    """表情の切り替え: 2 つ以上の目印(目の開き・眉・口・ほお紅)が 0.4 秒以内にそろって段のように変わった所"""
    t = S["t"]
    F = {k: _med(f(S), 5) for k, f in EXPR_FEATS.items()}
    n = int(win * FPS)
    steps = []
    for k, v in F.items():
        fin = v[np.isfinite(v)]
        if len(fin) < 100: continue
        rng = np.percentile(fin, 95) - np.percentile(fin, 5)
        d = np.full(len(t), np.nan); d[n:-n] = v[2 * n:] - v[:-2 * n]
        hit = np.nonzero(np.abs(d) > thr * rng)[0]
        grp = []
        for i in hit:
            if grp and i - grp[-1][-1] <= 2: grp[-1].append(i)
            else: grp.append([i])
        for g in grp:
            i = g[int(np.nanargmax(np.abs(d[g])))]
            steps.append((t[i], k))
    steps.sort()
    evs = []
    for tt, k in steps:
        if evs and tt - evs[-1]["t"][-1] <= 0.4: evs[-1]["t"].append(tt); evs[-1]["k"].add(k)
        else: evs.append({"t": [tt], "k": {k}})
    out = []
    for e in evs:
        if len(e["k"]) < min_feats: continue
        tc = float(np.mean(e["t"]))
        res = {}
        for k in e["k"]:
            m = step_metrics(t, F[k], tc - 0.35, tc + 0.35, pre=0.3, post=0.4)
            if m and m["t10"] is not None and m["t90"] is not None: res[k] = m
        if len(res) < min_feats: continue
        # 途中にまばたき(目が 25% 未満)が入ったか: 生の目の開きで、いちばん早い 10% 〜 いちばん遅い 90% の間
        ta = min(m["t10"] for m in res.values()) - 0.1; tb = max(m["t90"] for m in res.values()) + 0.1
        mm = (t >= ta) & (t <= tb)
        raw_open = np.nanmean([S["L_open"], S["R_open"]], 0)
        pre_open = np.nanmedian(raw_open[(t >= ta - 0.3) & (t < ta)])
        blink = bool(np.nanmin(raw_open[mm]) < 0.25 and pre_open > 0.5) if mm.any() and np.isfinite(pre_open) else False
        head = float(np.nanmax(np.abs(np.diff(_med(S["cx"], 5)[mm]))) * FPS / np.nanmedian(S["R"])) if mm.sum() > 2 else float("nan")
        out.append({"t": tc, "feats": res, "blink": blink, "head_speed": head})
    return out


def analyze_goal(S):
    _BROW["L"] = _brow_y(S, "L"); _BROW["R"] = _brow_y(S, "R")
    t = S["t"]
    R = {}
    # まばたき
    evs = []
    for s in "LR":
        for e in blink_events(t, S[f"{s}_open"]):
            e["side"] = s; evs.append(e)
    R["blinks"] = evs
    starts = sorted({round(e["start"], 1) for e in evs})
    R["blink_intervals"] = np.diff(starts).tolist()
    R["reopen"] = {s: reopen_template(t, S[f"{s}_open"], [e for e in evs if e["side"] == s]) for s in "LR"}
    # 頭の動きにつられる黒目の中
    stops = head_stops(S)
    R["stops"] = stops
    R["ev"] = event_average(S, {
        "黒目の真ん中(目の中で。R)": lambda S, s: S[f"{s}_irx"] - S[f"{s}_sock"],
        "瞳孔(黒目の中で。黒目の幅)": lambda S, s: S[f"{s}_pux"],
        "ハイライト(黒目の中で。黒目の幅)": lambda S, s: S[f"{s}_hlx"],
        "黒目の縦横比": lambda S, s: S[f"{s}_asp"],
        "黒目の面積(黒目の幅²)": lambda S, s: S[f"{s}_area"],
    }, stops)
    for k, v in R["ev"].items():
        m = np.array(v["mean"]); tt = np.array(v["t"])
        v["fit"] = damped_fit(tt[tt >= 0], m[tt >= 0])
        v["pp_after"] = float(np.nanmax(m[tt >= 0]) - np.nanmin(m[tt >= 0]))
        v["se_after"] = float(np.nanmean(np.array(v["se"])[tt >= 0]))
    # 首の向き(目の場所)に対する、黒目・瞳孔・ハイライトのゲインと遅れ(層ごとの視差)
    R["parallax"] = {}
    for k in ["irx", "pux", "hlx", "asp"]:
        for s in "LR":
            R["parallax"][f"{s}_{k}"] = {"lag": lagfit(S[f"{s}_{k}"], S[f"{s}_sock"]), "arx": arx2(S[f"{s}_{k}"], S[f"{s}_sock"])}
    # 速い揺れ: 目を開けている所の、0.25 秒の中央値からのずれの大きさ(頭が動いている間 / 止まっている間)と、いちばん強い周期
    R["wobble"] = {}
    cxs = _med(S["cx"], 5) / np.nanmedian(S["R"])
    moving = np.abs(np.gradient(cxs) * FPS) > 0.4
    for k in ["asp", "area", "pux", "puy", "hlx", "hly", "texx", "texy"]:
        vals, mv, st = [], [], []
        for s in "LR":
            v = S[f"{s}_{k}"].copy(); v[S[f"{s}_open"] < 0.6] = np.nan
            if k.startswith("hl"):
                v = _med(v, 3)                                   # ハイライトの粒の取り違え(1 コマだけ飛ぶ)を消す
            hp = v - _med(v, 15)
            vals.append(hp); mv.append(hp[moving]); st.append(hp[~moving])
        R["wobble"][k] = {"std": float(np.nanstd(np.concatenate(vals))), "std_moving": float(np.nanstd(np.concatenate(mv))),
                          "std_still": float(np.nanstd(np.concatenate(st))), "peak_hz": _peak_hz(vals)}
    # 目線だけの動き(頭がほとんど止まっている時の、目の中の黒目の段)
    R["saccades"] = saccades(S)
    R["expr"] = expr_events(S)
    return R


def _brow_y(S, s):
    d = json.loads((CACHE / "goal_frames.json").read_text())
    t0 = np.array(d["t"]); v = _col(d["rows"], f"{s}_brow", 1)
    ok = np.isfinite(v)
    y = np.interp(S["t"], t0[ok], v[ok])
    near = np.interp(S["t"], t0, ok.astype(float)) > 0.99
    return np.where(near, y, np.nan)


def _peak_hz(vals):
    """揺れの列(nan で切れている)の、0.8〜12 Hz でいちばん強い周期(つながった 1.5 秒以上の所だけで平均したパワー)"""
    acc = None; n = 0; L = 90
    for v in vals:
        ok = np.isfinite(v)
        i = 0
        while i < len(v):
            if not ok[i]: i += 1; continue
            j = i
            while j < len(v) and ok[j]: j += 1
            for k in range(i, j - L + 1, L // 2):
                seg = v[k:k + L] - np.mean(v[k:k + L])
                P = np.abs(np.fft.rfft(seg * np.hanning(L))) ** 2
                acc = P if acc is None else acc + P; n += 1
            i = j
    if acc is None: return None
    f = np.fft.rfftfreq(L, 1 / FPS)
    m = (f >= 0.8) & (f <= 12)
    P = acc[m] / n
    k = int(np.argmax(P))
    return {"hz": float(f[m][k]), "ratio": float(P[k] / np.median(P))}


def lagfit(y, u, lags=range(-10, 25)):
    best = None
    for L in lags:
        uu = np.roll(u, L).astype(float)
        if L > 0: uu[:L] = np.nan
        elif L < 0: uu[L:] = np.nan
        m = np.isfinite(y) & np.isfinite(uu)
        if m.sum() < 100: continue
        A = np.stack([uu[m], np.ones(m.sum())], 1); c, *_ = np.linalg.lstsq(A, y[m], rcond=None)
        r2 = 1 - np.mean((y[m] - A @ c) ** 2) / np.var(y[m])
        if best is None or r2 > best["r2"]: best = {"r2": float(r2), "lag": L / FPS, "gain": float(c[0])}
    return best


def saccades(S):
    t = S["t"]; out = []
    for s in "LR":
        e = _med(S[f"{s}_irx"] - S[f"{s}_sock"], 3); so = S[f"{s}_sock"]; op = S[f"{s}_open"]
        d = np.full(len(t), np.nan); d[6:-6] = e[12:] - e[:-12]
        ds = np.full(len(t), np.nan); ds[6:-6] = so[12:] - so[:-12]
        cand = np.nonzero((np.abs(d) > 0.05) & (np.abs(ds) < 0.025) & (op > 0.6))[0]
        grp = []
        for i in cand:
            if grp and i - grp[-1][-1] <= 3: grp[-1].append(i)
            else: grp.append([i])
        for g in grp:
            i = g[int(np.nanargmax(np.abs(d[g])))]
            mm = (t > t[i] - 0.3) & (t < t[i] + 0.4)
            if np.nanmin(op[mm]) < 0.5: continue            # まばたきの中は外す
            m = step_metrics(t, e, t[i] - 0.12, t[i] + 0.12)
            if m and m["t10"] and m["t90"] and m["max_step"] < 1.0:
                m["side"] = s; m["t"] = float(t[i]); out.append(m)
    return out


# ---------------------------------------------------------------- あい: 同じ物差し
def analyze_ai(A):
    R = {}
    rig = A["rig"]
    W = 2 * rig["irisFx"]["r"][0]                         # 黒目の幅 px(irisFx.r の横 × 2)
    R["W"] = W
    pad = 20
    # まばたき: 目の開きの値(まぶたの高さは eyeScale = 開き。線形)
    op = np.r_[np.ones(pad), np.array(A["blink"])[:, 0], np.ones(30)]
    t = np.arange(len(op)) / FPS
    R["blinks"] = blink_events(t, op)
    R["reopen"] = reopen_template(t, op, R["blinks"])
    # 目線の段(自動の目線)
    g = np.array(A["gaze"])
    ex = np.r_[np.zeros(pad), g[:, 0]]
    tg = (np.arange(len(ex)) - pad) / FPS
    R["gaze"] = step_metrics(tg, ex, 0, 0.75, pre=0.3, post=0.2)
    ix = np.r_[np.full(pad, g[0, 1] - (g[1, 1] - g[0, 1]) * 0), g[:, 1]]
    # 黒目の中の点(瞳孔・ハイライトの所)が、黒目の真ん中に対して動くか(層の視差): 目線の段の間
    R["gaze_parallax"] = float(np.max(np.abs((g[:, 5] - g[:, 1]) - (g[0, 5] - g[0, 1]))) / W)
    # 表情の切り替え
    R["expr"] = {}
    for e, d in A["expr"].items():
        rec = np.array(d["rec"])
        w = np.r_[np.zeros(pad), rec[:60, 0]]
        te = (np.arange(len(w)) - pad) / FPS
        m = step_metrics(te, w, 0, 0.9, pre=0.3, post=0.1)
        by = np.r_[np.full(pad, rec[0, 2]), rec[:60, 2]]
        mb = step_metrics(te, by, 0, 0.9, pre=0.3, post=0.1) if abs(by[-1] - by[0]) > 0.3 else None
        sp = np.diff(w)
        R["expr"][e] = {"w": m, "brow": mb, "show": d["show"], "hide": d["hide"], "brow_cfg": d["brow"], "iris_cfg": d["iris"],
                        "peak_speed_at": float(te[int(np.argmax(sp)) + 1]), "curve": w[pad - 2:pad + 40].tolist()}
    # 黒目の中の動き(表情の iris を 1 にした時)
    R["fx"] = {}
    for e, rec in A["fx"].items():
        P = np.array(rec)                  # 点 5 つ × (x, y)
        hl = P[:, 2:4] - P[:, 0:2]         # ハイライトの所 − 黒目の真ん中
        pe = np.hypot(*(P[:, 6:8] - P[:, 4:6]).T)   # 瞳孔の縁 − 瞳孔の真ん中 = 瞳孔の半径
        hx = hl[:, 0] - hl[:, 0].mean()
        R["fx"][e] = {"hl_pp": float((hx.max() - hx.min()) / W), "hl_hz": _peak_hz([hx]),
                      "pupil_pp": float((pe.max() - pe.min()) / pe.mean()), "pupil_hz": _peak_hz([pe - pe.mean()])}
    return R


# ---------------------------------------------------------------- あい: 同じ形の刺激で動かす
PUPPET_JS = r"""(()=>{const p=window.__kfq['eyes'];const r=p.rig,F=r.irisFx,dt=1/60,out={};
const reset=()=>{p.auto=false;p.lookAt(null);p.releaseAll();for(const k of ['angleX','angleY','angleZ','eyeX','eyeY','irisWobble','irisSwirl','irisPulse','breath'])p.set(k,0);
  p.set('eyeOpenL',1);p.set('eyeOpenR',1);p.set('mouthOpen',0);p.set('irisSize',1);p.set('pupilSize',1);p.setExpression(null);for(const n in p.exprW)p.exprW[n]=0;p.time=0;};
const [cx,cy]=F.centers[0],[rx,ry]=F.r,[px,py]=F.pupil.centers[0];
// 黒目が 3 層(虹彩・瞳孔・ハイライト)のモデルは、瞳孔とハイライトの点をその層で読む(F38)
const PN=p.byName['irides_pupil']?'irides_pupil':'irides',HN=p.byName['irides_hl']?'irides_hl':'irides';
const IP=[['irides',cx,cy],[HN,cx-0.3*rx,cy-0.4*ry],[PN,px,py],[PN,px+F.pupil.r[0],py],['irides',cx+rx,cy]];
const pts=()=>IP.map(([n,x,y])=>p.pointAt(n,x,y));
// 1) 目線の段(自動の目線と同じ式: gaze.tau)。目線の値と黒目の真ん中の動き
reset();p.releaseAll();p.auto=true;p.blink.next=1e9;p.blink.t=-1;p.gaze.x=0;p.gaze.y=0;p.gaze.tx=0;p.gaze.ty=0;p.gaze.next=1e9;
const A=r.auto;const sw=A.sway;const keep={...sw};sw.angleX=0;sw.angleY=0;sw.angleZ=0;
for(let i=0;i<10;i++)p.update(dt);p.gaze.tx=A.gaze.range[0];out.gaze=[];
for(let i=0;i<60;i++){p.update(dt);out.gaze.push([p.values.eyeX,...pts().flat()])}
// 2) まばたき(自動のまばたき 1 回)。目の開きの値と、まつ毛(上まぶたの真ん中)の位置
p.gaze.tx=0;for(let i=0;i<30;i++)p.update(dt);p.blink.t=0;out.blink=[];
const lid=['eyelash',cx,cy-ry*0.9],brow=['eyebrow',r.brows.centers[0][0],r.brows.centers[0][1]];
for(let i=0;i<40;i++){p.update(dt);out.blink.push([p.values.eyeOpenL,...p.pointAt(...lid),...p.pointAt(...brow)])}
Object.assign(sw,keep);
// 3) 表情の切り替え: ふつう → 表情 → ふつう。重み(exprW)と、眉・黒目の目印
out.expr={};
for(const e of Object.keys(r.expressions)){reset();for(let i=0;i<5;i++)p.update(dt);p.setExpression(e);const rec=[];
  for(let i=0;i<60;i++){p.update(dt);rec.push([p.exprW[e],...p.pointAt(...brow),...pts().flat()])}
  p.setExpression(null);for(let i=0;i<60;i++){p.update(dt);rec.push([p.exprW[e],...p.pointAt(...brow),...pts().flat()])}
  out.expr[e]={rec,show:r.expressions[e].show||[],hide:r.expressions[e].hide||[],brow:r.expressions[e].brow||null,iris:r.expressions[e].iris||null}}
// 4) 黒目の中の動き(表情の iris を 1 にして 4 秒): うるうる(kira)・ドキドキ(doki)・ぐるぐる(guru)
out.fx={};
for(const e of ['kira','doki','guru']){reset();p.setExpression(e);for(const n in p.exprW)p.exprW[n]=n===e?1:0;const rec=[];
  for(let i=0;i<240;i++){p.update(dt);p.exprW[e]=1;rec.push(pts().flat())}out.fx[e]=rec}
out.rig={irisFx:F,eyes:r.eyes,exprTau:r.exprTau||0.08,blink:A.blink,blinkInterval:A.blinkInterval,doubleBlinkChance:A.doubleBlinkChance,gaze:A.gaze,follow:A.follow};
reset();return out})()"""


async def _puppet_run(rev, model):
    import kf_lab as L
    from kf_cdp import Page
    L.use_model(model)
    async with Page() as pg:
        with L.pinned(rev): await pg.puppet("eyes")
        res = await pg.ev(PUPPET_JS)
        # 要所のコマ(あいだけ): ふつう・まばたきの途中・表情の途中と終わり
        shots = {}
        for name, js in [
            ("ふつう", "p.setExpression(null)"),
            ("まばたき 半分", "p.set('eyeOpenL',0.5);p.set('eyeOpenR',0.5)"),
            ("まばたき 閉じ", "p.set('eyeOpenL',0);p.set('eyeOpenR',0)"),
            ("ほほえみ 途中(重み 0.5)", "p.setExpression('smile');for(const n in p.exprW)p.exprW[n]=n==='smile'?0.5:0"),
            ("ほほえみ", "p.setExpression('smile');for(const n in p.exprW)p.exprW[n]=n==='smile'?1:0"),
            ("かなしい2 途中(重み 0.5)", "p.setExpression('sad2');for(const n in p.exprW)p.exprW[n]=n==='sad2'?0.5:0"),
            ("かなしい2", "p.setExpression('sad2');for(const n in p.exprW)p.exprW[n]=n==='sad2'?1:0"),
            ("目線 右(eyeX 0.55)", "p.set('eyeX',0.55)"),
        ]:
            await pg.ev("(()=>{const p=window.__kfq['eyes'];p.auto=false;p.lookAt(null);p.releaseAll();for(const k of ['angleX','angleY','angleZ','eyeX','eyeY','irisWobble','irisSwirl','irisPulse','breath'])p.set(k,0);"
                        "p.set('eyeOpenL',1);p.set('eyeOpenR',1);p.set('mouthOpen',0);p.set('irisSize',1);p.set('pupilSize',1);p.setExpression(null);for(const n in p.exprW)p.exprW[n]=0;p.time=0;" + js + ";return 1})()")
            shots[name] = await pg.shot("eyes")
    return res, shots


def cmd_puppet(args):
    import kf_lab as L
    try:
        res, shots = asyncio.run(_puppet_run(args.rev, args.model))
    finally:
        L.cleanup()
    CACHE.mkdir(parents=True, exist_ok=True)
    res["rev"] = L.short(args.rev)
    (CACHE / "ai_eyes.json").write_text(json.dumps(res))
    for k, im in shots.items():
        im.save(CACHE / f"ai_{list(shots).index(k)}.png")
    (CACHE / "ai_shots.json").write_text(json.dumps(list(shots)))
    print(f"あい({res['rev']})を測った → {CACHE / 'ai_eyes.json'}・要所のコマ {len(shots)} 枚")


# ---------------------------------------------------------------- 絵(グラフ・あいのコマ)
def _font(sz=14):
    from PIL import ImageFont
    for f in ["/System/Library/Fonts/ヒラギノ角ゴシック W4.ttc", "/System/Library/Fonts/Hiragino Sans GB.ttc"]:
        try: return ImageFont.truetype(f, sz)
        except Exception: pass
    return ImageFont.load_default()


def chart(panels, path, cols=2, pw=620, ph=300):
    """panels = [(題, x の名前, y の名前, [(x の列, y の列, 色, 太さ, 名前), ...], (xmin, xmax), (ymin, ymax)), ...]"""
    from PIL import Image, ImageDraw
    rows = (len(panels) + cols - 1) // cols
    im = Image.new("RGB", (cols * pw, rows * ph), "white"); dr = ImageDraw.Draw(im)
    f, fs = _font(15), _font(12)
    for n, (title, xl, yl, lines, (x0, x1), (y0, y1)) in enumerate(panels):
        ox, oy = (n % cols) * pw, (n // cols) * ph
        L, T, Rr, B = ox + 56, oy + 34, ox + pw - 14, oy + ph - 40
        dr.text((ox + 10, oy + 8), title, fill="black", font=f)
        dr.rectangle([L, T, Rr, B], outline=(170, 170, 170))
        X = lambda x: L + (x - x0) / (x1 - x0) * (Rr - L)
        Y = lambda y: B - (y - y0) / (y1 - y0) * (B - T)
        for k in range(6):
            xv = x0 + k * (x1 - x0) / 5; yv = y0 + k * (y1 - y0) / 5
            dr.line([X(xv), T, X(xv), B], fill=(235, 235, 235)); dr.line([L, Y(yv), Rr, Y(yv)], fill=(235, 235, 235))
            dr.text((X(xv) - 12, B + 4), f"{xv:.2f}", fill=(110, 110, 110), font=fs)
            dr.text((ox + 4, Y(yv) - 7), f"{yv:.2f}", fill=(110, 110, 110), font=fs)
        dr.text((Rr - 160, B + 20), xl, fill=(80, 80, 80), font=fs)
        dr.text((L + 4, T + 2), yl, fill=(80, 80, 80), font=fs)
        ly = T + 18
        for xs, ys, col, wdt, name in lines:
            pts = []
            for x, y in zip(xs, ys):
                if not (np.isfinite(x) and np.isfinite(y)) or not (x0 <= x <= x1):
                    if len(pts) > 1: dr.line(pts, fill=col, width=wdt)
                    pts = []; continue
                pts.append((X(x), Y(min(max(y, y0), y1))))
            if len(pts) > 1: dr.line(pts, fill=col, width=wdt)
            if name:
                dr.line([Rr - 190, ly + 7, Rr - 165, ly + 7], fill=col, width=max(2, wdt)); dr.text((Rr - 160, ly), name, fill=col, font=fs); ly += 16
    im.save(path)


def ai_sheet(names, path, box=(330, 170, 640, 420)):
    from PIL import Image, ImageDraw
    tiles = []
    for i, n in enumerate(names):
        im = Image.open(CACHE / f"ai_{i}.png").convert("RGB").crop(box)
        c = Image.new("RGB", (im.width, im.height + 26), "white"); c.paste(im, (0, 26))
        ImageDraw.Draw(c).text((6, 4), n, fill="black", font=_font(15)); tiles.append(c)
    cols = 4
    W, H = tiles[0].size
    out = Image.new("RGB", (cols * W, ((len(tiles) + cols - 1) // cols) * H), "white")
    for i, tl in enumerate(tiles): out.paste(tl, ((i % cols) * W, (i // cols) * H))
    out.save(path)


# ---------------------------------------------------------------- まとめの文書
def _f(v, p=2, sign=False):
    if v is None or (isinstance(v, float) and not np.isfinite(v)): return "—"
    return f"{v:+.{p}f}" if sign else f"{v:.{p}f}"


MIN_DELTA = {"目(開き)": 0.15, "眉(高さ)": 0.08, "口(縦)": 0.05, "口(横)": 0.05, "ほお紅": 3.0}   # これより小さい変化は拾いの揺れと見る


def clean_expr(evs, head_max=1.0):
    """頭がほとんど止まっている切り替えだけ。目印は、行き過ぎ 1 未満・10→90% が 1 秒未満の物だけ(拾い違いを外す)"""
    out = []
    for e in evs:
        if not (e["head_speed"] < head_max): continue
        fs = {k: m for k, m in e["feats"].items() if m["over"] < 0.3 and 0 < (m["t90"] - m["t10"]) < 1.0 and abs(m["delta"]) >= MIN_DELTA[k]}
        if len(fs) >= 2: out.append({**e, "feats": fs})
    return out


def cmd_report(args):
    import pickle
    S = goal_signals()
    G = analyze_goal(S)
    A = json.loads((CACHE / "ai_eyes.json").read_text())
    I = analyze_ai(A)
    names = json.loads((CACHE / "ai_shots.json").read_text())
    OUT.mkdir(parents=True, exist_ok=True)
    rev = A.get("rev", "?")
    rig = A["rig"]
    # ---- 数字
    bl = [e for e in G["blinks"] if e["hold"] < 0.25]
    med = lambda xs: float(np.median(xs)) if len(xs) else float("nan")
    gb = {k: med([e[k] for e in bl]) for k in ("close", "hold", "open")}
    ib = I["blinks"][0]
    ro = [G["reopen"][s] for s in "LR" if G["reopen"][s]]
    g_over = med([r["peak"] for r in ro]); g_tpk = med([r["t_peak"] for r in ro]); g_set = med([r["settle"] for r in ro]); g_t90 = med([r["t90"] for r in ro])
    sp_reopen = spring_from_step(g_over, g_tpk)
    sp_reopen_r = spring_from_rise(g_over, g_t90)
    ivals = [x for x in G["blink_intervals"]]
    cx = clean_expr(G["expr"])
    part = {"目(開き)": "目", "眉(高さ)": "眉", "口(縦)": "口", "口(横)": "口", "ほお紅": "ほお紅"}
    dur = {"目": [], "眉": [], "口": [], "ほお紅": []}; overs = {"目": [], "眉": [], "口": [], "ほお紅": []}; mids = []
    spreads = []; firsts = []
    for e in cx:
        on = {}
        for k, m in e["feats"].items():
            dur[part[k]].append(m["t90"] - m["t10"]); overs[part[k]].append(m["over"]); mids.append(m["mid_frames"])
            on[part[k]] = min(on.get(part[k], 9e9), m["t10"])
        o2 = {k: v for k, v in on.items() if k != "ほお紅"}
        if len(o2) >= 2:
            spreads.append(max(o2.values()) - min(o2.values())); firsts.append(min(o2, key=o2.get))
    sac = G["saccades"]
    iw = I["expr"]["smile"]["w"]
    J = {"rev": rev, "goal": {"blink_median": gb, "reopen_over": g_over, "reopen_t_peak": g_tpk, "reopen_settle": g_set, "reopen_t90": g_t90,
                              "reopen_spring": sp_reopen, "blink_intervals": ivals, "n_blinks": len(bl),
                              "expr_clean": [{"t": e["t"], "blink": e["blink"], "head_speed": e["head_speed"], "feats": e["feats"]} for e in cx],
                              "wobble": G["wobble"], "saccades": sac,
                              "ev": {k: {kk: vv for kk, vv in v.items() if kk not in ("t", "mean", "se")} for k, v in G["ev"].items()},
                              "parallax": {k: {"lag": v["lag"], "arx": v["arx"]} for k, v in G["parallax"].items()}},
         "ai": {"blink": {k: v for k, v in ib.items() if not k.startswith("u_")}, "gaze": I["gaze"], "expr_w": iw, "fx": I["fx"], "W": I["W"]}}
    (OUT / "goal_eyes.json").write_text(json.dumps(J, ensure_ascii=False, indent=1, default=float))
    # ---- グラフ(目標は数字だけ)
    t = S["t"]
    # まばたき: 閉じ始めにそろえた平均
    def blink_avg(tt, op, evs):
        Wn = np.arange(-6, 31); rows = []
        for e in evs:
            i = int(np.searchsorted(tt, e["start"]))
            if i - 6 < 0 or i + 31 > len(tt): continue
            rows.append(op[i + Wn] / e["base"])
        return Wn / FPS, (np.nanmean(rows, 0) if rows else np.full(len(Wn), np.nan))
    gx, gy = blink_avg(t, np.nanmean([S["L_open"], S["R_open"]], 0), [e for e in bl if e["side"] == "L"])
    aop = np.r_[np.ones(20), np.array(A["blink"])[:, 0], np.ones(30)]; at = np.arange(len(aop)) / FPS
    ax_, ay_ = blink_avg(at, aop, I["blinks"])
    # 表情: 0→1 にそろえた目印
    elines = []
    colors = {"目": (220, 60, 60), "眉": (60, 140, 60), "口": (40, 90, 220), "ほお紅": (230, 150, 40)}
    for e in cx:
        t0 = min(m["t10"] for m in e["feats"].values())
        for k, m in e["feats"].items():
            if part[k] == "ほお紅": continue
            v = _med(EXPR_FEATS[k](S), 5)
            mm = (t >= t0 - 0.2) & (t <= t0 + 0.8)
            elines.append((t[mm] - t0, (v[mm] - m["from"]) / m["delta"], colors[part[k]], 1, None))
    for k, c in colors.items():
        if k != "ほお紅": elines.append(([np.nan], [np.nan], c, 2, f"目標: {k}"))
    curve = np.array(I["expr"]["smile"]["curve"]); tc = (np.arange(len(curve)) - 2) / FPS
    elines.append((tc, curve, (0, 0, 0), 3, f"あい: 重み exprW(τ {rig['exprTau']} 秒)"))
    # 頭が止まった時の瞳孔
    evp = G["ev"].get("瞳孔(黒目の中で。黒目の幅)")
    eva = G["ev"].get("黒目の縦横比")
    plines = []
    if evp:
        tt = np.array(evp["t"]); m = np.array(evp["mean"]); se = np.array(evp["se"])
        plines += [(tt, m, (200, 40, 120), 3, f"目標: 瞳孔の横(n={evp['n']})"), (tt, m + se, (230, 160, 200), 1, "± 標準誤差"), (tt, m - se, (230, 160, 200), 1, None)]
    plines.append((np.array([-0.3, 0.8]), np.array([0, 0]), (0, 0, 0), 2, "あい: 0(黒目の中は動かない)"))
    alines = []
    if eva:
        tt = np.array(eva["t"]); m = np.array(eva["mean"])
        alines.append((tt, m, (120, 60, 200), 3, f"目標: 黒目の縦横比(n={eva['n']})"))
    alines.append((np.array([-0.3, 0.8]), np.array([0, 0]), (0, 0, 0), 2, "あい: 向きと同時(遅れ無し)"))
    # 開いた後の行き過ぎ
    rlines = []
    for s, col in zip("LR", [(220, 60, 60), (240, 140, 140)]):
        r = G["reopen"][s]
        if r: rlines.append((np.array(r["t"]), np.array(r["mean"]), col, 3 if s == "L" else 2, f"目標: {'画面左' if s == 'L' else '画面右'}の目(n={r['n']})"))
    if I["reopen"]: rlines.append((np.array(I["reopen"]["t"]), np.array(I["reopen"]["mean"]), (0, 0, 0), 3, "あい"))
    chart([("まばたき: 閉じ始めにそろえた目の開き(ふだん = 1)", "閉じ始め(90%)からの秒", "開き", [(gx, gy, (220, 60, 60), 3, f"目標(平均 n={len([e for e in bl if e['side'] == 'L'])})"), (ax_, ay_, (0, 0, 0), 3, "あい(自動のまばたき)")], (-0.1, 0.5), (-0.05, 1.25)),
           ("開いた後の行き過ぎ(開いて落ち着いた高さ = 1)", "10% を越えてからの秒", "開き", rlines, (-0.1, 0.8), (-0.05, 1.25)),
           ("表情の切り替え: 目印を 前 0 → 後 1 にそろえた", "いちばん早い目印の 10% からの秒", "0→1", elines, (-0.2, 0.8), (-0.3, 1.4)),
           ("頭が止まった時の、黒目の中の瞳孔の横のずれ", "頭が止まってからの秒", "黒目の幅に対する比", plines, (-0.3, 0.8), (-0.06, 0.06)),
           ("頭が止まった時の、黒目の縦横比(止まった後 = 0)", "頭が止まってからの秒", "縦÷横 の差", alines, (-0.3, 0.8), (-0.25, 0.1))],
          OUT / "goal_eyes_graphs.png")
    ai_sheet(names, OUT / "goal_eyes_ai_frames.png")
    # ---- 文書
    L = []
    w = L.append
    w("# 目まわりの動き: 目標の動画とあい(F24・F25)")
    w("")
    w(f"道具: `tools/kf_eyes.py`(video → puppet → report)。目標 = `source/goal_video/goal.mp4`(480px・VFR の録画を 60 Hz に直して測った。他の人のモデルなので**数字とグラフだけ**。コマの絵は保存していない)。あい = 画面に出さないパペット({rev})。")
    w("グラフ: `goal_eyes_graphs.png`(目標は数字の線だけ)。あいの要所のコマ: `goal_eyes_ai_frames.png`。数字の全部: `goal_eyes.json`。")
    w("")
    w("単位: 目標の黒目の幅 W は 57〜58px(頭の丸の半径 R は 175px)。あいの黒目の幅は 42px(irisFx.r × 2)。コマ = 60 Hz の 1 コマ(16.7 ミリ秒)。")
    w("")
    w("## まとめ")
    w("")
    w(f"- **「ぷるん」のいちばん大きい正体は、まばたきの後に目が開く時の行き過ぎ**: 目標は 10%→90% を {_f(g_t90 * 1000, 0)} ミリ秒で開き、そのまま**ふだんより {_f(g_over * 100, 0)}% 大きく開いて**({_f(g_tpk, 2)} 秒で最大)、{_f(g_set, 2)} 秒でふだんの ±5% に戻る(両目・{sum(r['n'] for r in ro)} 回の平均)。ばねに直すと **{_f(sp_reopen['hz'], 1)} Hz・減衰比 ζ {_f(sp_reopen['zeta'], 2)}**。あいは開きが smoothstep の {rig['blink']['open']} 秒で、行き過ぎは 0。")
    pw = G["wobble"]["pux"]; py = G["wobble"]["puy"]
    exc = math.sqrt(max(0, pw["std_moving"] ** 2 - pw["std_still"] ** 2))
    w(f"- **黒目の中の瞳孔は、頭が動いている間だけ少し揺れる**: 瞳孔の横のずれ(0.25 秒の中央値から)の大きさは、頭が動いている間 {_f(pw['std_moving'], 3)} W・止まっている間 {_f(pw['std_still'], 3)} W(止まっている間 = 測りの揺れ)。動いている分の上乗せは約 {_f(exc, 3)} W(≈ {_f(exc * 57, 1)}px)、いちばん強い周期は {_f(pw['peak_hz']['hz'], 1)} Hz(ほかの周期の {_f(pw['peak_hz']['ratio'], 1)} 倍。はっきりした山ではない)。黒目の輪郭そのものは頭と同じに動き(ゲイン {_f(G['parallax']['L_irx']['lag']['gain'], 2)}・遅れ 1 コマ以内)、止まった時の行き過ぎは測りの揺れと同じくらい(±{_f(G['ev'].get('黒目の真ん中(目の中で。R)', {}).get('se_after', float('nan')), 3)} R)。あいは黒目の中に揺れが無い(irides は 1 枚の絵で、ハイライト・瞳孔も黒目と一緒に動く)。")
    w(f"- **層ごとの視差**: 首の向き(目の場所)に対して、瞳孔は黒目の中で逆向きに、目の場所が 1R 動くと W の {_f(min(abs(G['parallax']['L_pux']['lag']['gain']), abs(G['parallax']['R_pux']['lag']['gain'])), 2)}〜{_f(max(abs(G['parallax']['L_pux']['lag']['gain']), abs(G['parallax']['R_pux']['lag']['gain'])), 2)} 倍ずれる(遅れは 1 次で τ 約 {_f(G['parallax']['L_pux']['arx']['tau'][0] if G['parallax']['L_pux']['arx'] and not G['parallax']['L_pux']['arx'].get('osc') else float('nan'), 2)} 秒)。ハイライトは粒の取り違えで測りの揺れが大きく(W の {_f(G['wobble']['hlx']['std_still'], 2)})、向きとの関係は弱い(R² {_f(G['parallax']['R_hlx']['lag']['r2'], 2)})。目標の解像度では、黒目の中の 1px 未満の揺れは測れる限界より下。")
    w(f"- **まばたき**: 閉じる(90→10%)は 目標 {_f(gb['close'] * 60, 1)} コマ / あい {_f(ib['close'] * 60, 1)} コマでほぼ同じ。閉じたまま 目標 {_f(gb['hold'] * 60, 1)} / あい {_f(ib['hold'] * 60, 1)} コマ、開く(10→90%)目標 {_f(gb['open'] * 60, 1)} / あい {_f(ib['open'] * 60, 1)} コマ。違いは**開く速さと、開いた後の行き過ぎ**。")
    if dur["目"] or dur["口"] or dur["眉"]:
        w(f"- **表情の切り替え**(頭がほとんど止まっている {len(cx)} 回): 10→90% は 目 {_f(med(dur['目']), 2)} 秒・眉 {_f(med(dur['眉']), 2)} 秒・口 {_f(med(dur['口']), 2)} 秒(中央値)。目印は途中の値を通る(10→90% の間に 20〜80% のコマが中央値 {_f(med(mids), 0)} コマ)= **形が動いて変わる**。行き過ぎは小さい(目 {_f(med(overs['目']) * 100, 0)}%・眉 {_f(med(overs['眉']) * 100, 0)}%・口 {_f(med(overs['口']) * 100, 0)}%)。目・眉・口は**同時ではなく {_f(med(spreads), 2)} 秒(中央値)ずれる**。{sum(e['blink'] for e in cx)} / {len(cx)} 回は途中にまばたきが入る。あいは 1 コマ目で 19% まで出て(出だしが最速 = 「パッ」)、10→90% {_f(iw['t90'] - iw['t10'], 2)} 秒、全部の部品が同時、目・口は絵の溶け合い(形は動かない)。")
    inst = [(e["t"], k) for e in cx for k, m in e["feats"].items() if m["mid_frames"] <= 1 and m["max_step"] > 0.8]
    if inst:
        w(f"- ただし目標にも「パッ」はある: {', '.join(f'{tt:.2f} 秒の{k}' for tt, k in inst)} は 1〜2 コマで変わる(途中の値をほぼ通らない)。目を閉じた笑顔から目を開ける瞬間など、目が大きく動くのと同じコマに重ねている。")
    w("")
    w("## ① 目線が動く時の黒目・瞳孔・ハイライト")
    w("")
    w("| 物差し | 目標 | あい |")
    w("|---|---|---|")
    if sac:
        s0 = sac[0]
        sp = spring_from_step(s0["over"], (s0["t_peak"] - s0["t10"]) if s0["t_peak"] and s0["t10"] else None)
        w(f"| 目線だけの動き(頭が止まっている時)の 10→90% | {_f(s0['t90'] - s0['t10'], 3)} 秒({len(sac)} 回。{_f(s0['t'], 2)} 秒・目の中で {_f(s0['delta'], 3, True)} R) | {_f(I['gaze']['t90'] - max(0, I['gaze']['t10']), 3)} 秒(自動の目線。gaze.tau {rig['gaze']['tau']} 秒の 1 次) |")
        w(f"| 行き過ぎ | {_f(s0['over'] * 100, 0)}% | 0%(1 次なので行き過ぎない) |")
        sr = spring_from_rise(s0["over"], s0["t90"] - s0["t10"])
        w(f"| ばねに直すと(行き過ぎ + 10→90% の時間から。1 回だけなので目安) | {('%.1f Hz・ζ %.2f' % (sr['hz'], sr['zeta'])) if sr else '—'}(行き過ぎ + 最大の時刻からだと {('%.1f Hz' % sp['hz']) if sp else '—'}) | — |")
    w(f"| 頭の向きに対する黒目の輪郭の遅れ | 1 コマ以内(ゲイン L {_f(G['parallax']['L_irx']['lag']['gain'], 2)} / R {_f(G['parallax']['R_irx']['lag']['gain'], 2)}) | 0(同じ変形) |")
    evc = G["ev"].get("黒目の真ん中(目の中で。R)")
    if evc: w(f"| 頭が止まった後の、目の中の黒目の振れ(頂点から頂点) | {_f(evc['pp_after'], 3)} R(測りの揺れ ±{_f(evc['se_after'], 3)} R と同じくらい = 行き過ぎは見えない) | 0 |")
    for k, nm in [("瞳孔(黒目の中で。黒目の幅)", "瞳孔"), ("ハイライト(黒目の中で。黒目の幅)", "ハイライト")]:
        v = G["ev"].get(k)
        if v: w(f"| 頭が止まった後の、黒目の中の{nm}の振れ(頂点から頂点) | {_f(v['pp_after'], 3)} W(±{_f(v['se_after'], 3)}){'・合わせた揺れ %.1f Hz' % v['fit']['hz'] if v.get('fit') and v['fit']['r2'] > 0.6 else ''} | 0 |")
    w(f"| 首の向き 1R あたりの瞳孔のずれ(黒目の中) | L {_f(G['parallax']['L_pux']['lag']['gain'], 3, True)} W・R {_f(G['parallax']['R_pux']['lag']['gain'], 3, True)} W(R² {_f(G['parallax']['L_pux']['lag']['r2'], 2)} / {_f(G['parallax']['R_pux']['lag']['r2'], 2)}) | 0(目線 eyeX でも黒目の中の点は黒目と同じだけ動く: 差 {_f(I['gaze_parallax'], 3)} W) |")
    w(f"| 首の向き 1R あたりのハイライトのずれ | L {_f(G['parallax']['L_hlx']['lag']['gain'], 3, True)} W・R {_f(G['parallax']['R_hlx']['lag']['gain'], 3, True)} W(R² {_f(G['parallax']['L_hlx']['lag']['r2'], 2)} / {_f(G['parallax']['R_hlx']['lag']['r2'], 2)}。粒の取り違えで弱い) | 0 |")
    w("")
    w("注: 目標の動画は目線だけを動かす所が少ない(目線の変化はほとんど頭の向きと一緒か、まばたきの中)。頭が止まっている時の目線だけの段は上の 1 回だけ拾えた。")
    w("")
    w("## ② 「ぷるん」の正体の候補を全部測った")
    w("")
    w("| 候補 | 目標の大きさ | 周期 | 頭が動く間 / 止まっている間 | あい |")
    w("|---|---|---|---|---|")
    w(f"| まばたきの後に開く時の行き過ぎ | **ふだんの +{_f(g_over * 100, 0)}%**({_f(g_tpk, 2)} 秒で最大・{_f(g_set, 2)} 秒で ±5%) | 1 回の跳ね(ばね {_f(sp_reopen['hz'], 1)} Hz・ζ {_f(sp_reopen['zeta'], 2)}。10→90% の時間からだと {_f(sp_reopen_r['hz'], 1)} Hz) | — | 0%(smoothstep で開くだけ) |")
    nm = {"asp": "黒目の縦横比の伸び縮み", "area": "黒目の大きさ(面積 ÷ W²)の脈動", "pux": "瞳孔の横の揺れ(W)", "puy": "瞳孔の縦の揺れ(W)", "hlx": "ハイライトの横の揺れ(W)", "hly": "ハイライトの縦の揺れ(W)", "texx": "黒目の中の模様の横のずれ(W。位相相関)", "texy": "黒目の中の模様の縦のずれ(W)"}
    for k, v in G["wobble"].items():
        ai = {"asp": f"向きで即(turn: 手前 {rig['irisFx']['turn']['near']}・奥 {rig['irisFx']['turn']['far']})", "area": f"ドキドキ(doki)の時だけ: 80 bpm の 2 つ打ちで +{rig['irisFx']['pulse']['size'] * 100:.0f}%", "pux": "0", "puy": "0",
              "hlx": f"うるうる(kira)の時だけ: 振れ {_f(I['fx']['kira']['hl_pp'], 3)} W・{rig['irisFx']['wobble']['speed'] / (2 * math.pi):.2f} Hz", "hly": "同上", "texx": "0", "texy": "0"}[k]
        pk = v["peak_hz"]
        w(f"| {nm[k]} | 0.25 秒の中央値からの大きさ {_f(v['std'], 3)} | {_f(pk['hz'], 1) if pk else '—'} Hz(山の高さ {_f(pk['ratio'], 1) if pk else '—'} 倍) | {_f(v['std_moving'], 3)} / {_f(v['std_still'], 3)} | {ai} |")
    w("")
    w(f"読み方: 「頭が動く間 / 止まっている間」が同じなら、それは測りの揺れ(色で拾う誤差)。差があるのは瞳孔(横 {_f(pw['std_moving'], 3)} / {_f(pw['std_still'], 3)}・縦 {_f(py['std_moving'], 3)} / {_f(py['std_still'], 3)})と黒目の大きさ・縦横比で、頭の動きにつられて少し揺れている。大きさの決まった周期の脈動(ドクンドクン)は見えない(山の高さが 2 倍未満)。")
    eva = G["ev"].get("黒目の縦横比")
    if eva: w(f"黒目の縦横比は首を振っている間に細くなり(止まる直前 {_f(min(eva['mean']), 2)})、止まってから約 0.3 秒かけて戻る(あいは turn で向きと同時に細くなり、遅れは無い)。")
    w("")
    w("## ③ まばたき")
    w("")
    w("| 物差し | 目標(中央値・%d 回) | あい(自動のまばたき) |" % len(bl))
    w("|---|---|---|")
    w(f"| 閉じる 90→10% | {_f(gb['close'] * 60, 1)} コマ({_f(gb['close'], 3)} 秒) | {_f(ib['close'] * 60, 1)} コマ({_f(ib['close'], 3)} 秒。blink.close {rig['blink']['close']} 秒の smoothstep) |")
    w(f"| 閉じたまま(10% 未満) | {_f(gb['hold'] * 60, 1)} コマ({_f(gb['hold'], 3)} 秒) | {_f(ib['hold'] * 60, 1)} コマ({_f(ib['hold'], 3)} 秒。blink.hold {rig['blink']['hold']} 秒 + smoothstep の端) |")
    w(f"| 開く 10→90% | {_f(gb['open'] * 60, 1)} コマ({_f(gb['open'], 3)} 秒) | {_f(ib['open'] * 60, 1)} コマ({_f(ib['open'], 3)} 秒。blink.open {rig['blink']['open']} 秒の smoothstep) |")
    w(f"| 開いた後の行き過ぎ | +{_f(g_over * 100, 0)}%({_f(g_tpk, 2)} 秒で最大、{_f(g_set, 2)} 秒で ±5%) | 0% |")
    shapes_c = [ease_shape(e["u_close"])[0] for e in bl if len(e["u_close"]) >= 3]
    shapes_o = [ease_shape(e["u_open"])[0] for e in bl if len(e["u_open"]) >= 3]
    from collections import Counter
    w(f"| 速さの曲線(閉じる / 開く) | {', '.join(f'{k} {v}' for k, v in Counter(shapes_c).most_common(2)) or '—'} / {', '.join(f'{k} {v}' for k, v in Counter(shapes_o).most_common(2)) or '—'}(1 回 2〜5 コマしかないので目安) | smoothstep / smoothstep |")
    w(f"| まばたきの間隔 | {', '.join(f'{x:.1f}' for x in ivals)} 秒(1 秒前後の 2 回続きが {sum(1 for x in ivals if x < 1.7)} 回) | {rig['blinkInterval'][0]}〜{rig['blinkInterval'][1]} 秒・{int(rig['doubleBlinkChance'] * 100)}% で 0.08〜0.14 秒後にもう 1 回 |")
    w("")
    w("## ④ 表情の切り替え(F25)")
    w("")
    w("頭がほとんど止まっている(頭の速さ < 1.0 R/秒)切り替えだけ。目印 = 目の開き(まばたきは 0.3 秒の中央値で消す)・眉の高さ(黒目の下の端から。R)・口の縦と横(R)・ほお紅(赤み)。")
    w("")
    w("| 時刻 | 目印 | 変化 | 10% | 90% | 10→90% 秒 | ±10% に落ち着く 秒 | 行き過ぎ | 20〜80% を通るコマ | 1 コマの最大の動き(変化の量に対して) | 途中のまばたき |")
    w("|---|---|---|---|---|---|---|---|---|---|---|")
    for e in cx:
        for k, m in sorted(e["feats"].items(), key=lambda kv: kv[1]["t10"]):
            w(f"| {_f(e['t'], 2)} | {k} | {_f(m['delta'], 3, True)} | {_f(m['t10'], 3)} | {_f(m['t90'], 3)} | {_f(m['t90'] - m['t10'], 3)} | {_f((m['settle'] or m['t90']) - m['t10'], 3)} | {_f(m['over'] * 100, 0)}% | {m['mid_frames']} | {_f(m['max_step'], 2)} | {'あり' if e['blink'] else '—'} |")
    w("")
    w("| 物差し | 目標 | あい |")
    w("|---|---|---|")
    w(f"| ① 切り替えにかかる時間(10→90%。中央値) | 目 {_f(med(dur['目']), 2)}・眉 {_f(med(dur['眉']), 2)}・口 {_f(med(dur['口']), 2)}・ほお紅 {_f(med(dur['ほお紅']), 2)} 秒 | {_f(iw['t90'] - iw['t10'], 2)} 秒(全部同じ。exprTau {rig['exprTau']} 秒の指数。±2% までは {_f(rig['exprTau'] * math.log(50), 2)} 秒) |")
    w(f"| ② 形が動くか、絵が溶けるか | 形が動く: 目印が途中の値を通る(20〜80% のコマ 中央値 {_f(med(mids), 0)}・1 コマの最大の動き 0.1〜0.3 が多い) | 目・口は絵の溶け合い(show / hide の透明度。形は動かない)。眉だけ sad2・surprise2・gaan で形が動く(10→90% {_f((I['expr']['sad2']['brow']['t90'] - I['expr']['sad2']['brow']['t10']) if I['expr']['sad2']['brow'] else float('nan'), 2)} 秒) |")
    w(f"| ③ 行き過ぎ・戻り | 小さい(目 {_f(med(overs['目']) * 100, 0)}%・眉 {_f(med(overs['眉']) * 100, 0)}%・口 {_f(med(overs['口']) * 100, 0)}%) | 0% |")
    w(f"| ④ 途中に隠す動き(まばたき) | {sum(e['blink'] for e in cx)} / {len(cx)} 回 | 無し |")
    w(f"| ⑤ 目・眉・口のずれ | 同時ではない: いちばん早い目印と遅い目印の差 中央値 {_f(med(spreads), 2)} 秒(最大 {_f(max(spreads) if spreads else float('nan'), 2)})。先に動くのは {', '.join(f'{k} {v} 回' for k, v in Counter(firsts).most_common())} | 0 秒(1 つの重みで全部同時) |")
    w(f"| 速さの曲線 | 目印の多くは出だしがゆっくり → 速い → ゆっくり(グラフの細い線) | 指数: 1 コマ目で {_f(I['expr']['smile']['curve'][2], 2)} まで出る(出だしが最速 = 「パッ」) |")
    w("")
    w("## ⑤ あいに入れる候補(値の案。まだ入れていない。じゅんが選んでから)")
    w("")
    w("### F24(目の「ぷるん」)")
    w("")
    w(f"1. **開く時の跳ね**(いちばん効く): まばたき・目を閉じる表情から開く時、開きを smoothstep の {rig['blink']['open']} 秒でなく、ばね **{_f(sp_reopen['hz'], 1)} Hz・ζ {_f(sp_reopen['zeta'], 2)}** で 1 へ。目標と同じなら 10→90% 約 {_f(g_t90, 2)} 秒・最大 +{_f(g_over * 100, 0)}%({_f(g_tpk, 2)} 秒)・{_f(g_set, 2)} 秒で落ち着く。まぶたを 1 より上に開けない絵なら、跳ねの分は黒目の縦の伸び(+{_f(g_over * 50, 0)}% 前後)で代わりにする案。")
    w(f"2. **瞳孔・ハイライトの遅れ(層の視差)**: 黒目の中(irisFx.wobble の inner と同じ内側)を、首の向き angleX 1 あたり 黒目の幅の 3〜5%(あいで 1.3〜2px)逆向きにずらし、ばね 2.5〜3 Hz・ζ 0.3〜0.4 で遅らせる。目標の上乗せの揺れ {_f(exc, 3)} W ≈ あいで {_f(exc * I['W'], 1)}px。")
    w(f"3. **まばたきの開く速さ**: blink.open {rig['blink']['open']} → {_f(max(0.06, gb['open'] / 0.6), 2)} 秒(10→90% を目標の {_f(gb['open'] * 60, 1)} コマに)。閉じる・閉じたままは今のままで目標と同じくらい。")
    w("")
    w("### F25(表情の切り替えが「パッ」)")
    w("")
    w(f"A. **今の絵のまま: 曲線と長さだけ変える**: 重みを 1 次の指数(出だしが最速)から、2 次の臨界減衰(出だしがゆっくり)に。10→90% を目標の中央値 約 {_f(med(dur['目'] + dur['眉'] + dur['口']), 2)} 秒に合わせるなら τ = {_f(med(dur['目'] + dur['眉'] + dur['口']) / 3.36, 3)} 秒 × 2 段(臨界減衰の 10→90% ≈ 3.36τ)。さらに部品ごとに {_f(med(spreads), 2)} 秒ずらす(先に動くのは目標で多い順)。")
    w(f"B. **今の絵のまま: まばたきで隠す**: 目の絵が入れ替わる表情(smile・half・sad・surprised・shy・angry など)は、切り替えの時に 1 回まばたきして、閉じている {_f(gb['hold'], 2)} 秒の間に目の絵を入れ替える(目標も {sum(e['blink'] for e in cx)} / {len(cx)} 回はまばたきが入る)。口・ほお紅は A の曲線で。")
    w("C. **形を動かす**: 目の絵の入れ替えの代わりに、まぶた(eyeOpen)・眉(brow の y / tilt を全部の表情に)・口(mouthOpen・母音の形)を動かして表情にする。目標と同じ「途中の値を通る」切り替えになるが、表情ごとに形の値を決める手間がかかる(半目 = eyeOpen 0.5 など、今の絵で足りる物から)。")
    w("")
    w("## こういう口が欲しい(puppet.js への希望。今回は変えていない)")
    w("")
    w("- 開きの値を 1 より上(まぶたを少し上へ)に出せる口(開く時の跳ね用)。")
    w("- 表情の重みの曲線を選ぶ口(指数 / 2 次)と、部品(目・眉・口・ほお紅)ごとの遅れ。")
    w("- 黒目の中(瞳孔・ハイライト)だけを動かす口(今は irisWobble / irisPulse の決まった揺れだけで、頭の動きにつられる揺れは作れない)。")
    w("")
    w("## 測り方の限界")
    w("")
    w("- 目標は 480px の録画で、黒目の幅が 57px ほど。黒目の中の 1px 未満の揺れは、色で拾う誤差(止まっている間の揺れ)より小さく測れない。ハイライトは粒が 2 つあり、取り違えで揺れが大きく出る。")
    w("- 録画は VFR(実のコマは 1/30〜1/60 秒)。まばたきの 1 回は 2〜5 コマしかなく、速さの曲線の形は目安。")
    w("- 表情の切り替えは、頭の動きと重なる物を外したので数が少ない。眉の高さは目の開きの影響を受けないよう黒目の下の端から測った。")
    (OUT / "goal_eyes.md").write_text("\n".join(L) + "\n")
    print(f"書いた: {OUT / 'goal_eyes.md'}・goal_eyes.json・goal_eyes_graphs.png・goal_eyes_ai_frames.png")


# ---------------------------------------------------------------- 首を振った時の、黒目の中の瞳孔の位置(見本とあい。F32)
PUPIL_KEYS = [("正面", None, 0, 0), ("右", "1,0", 1, 0), ("左", "-1,0", -1, 0), ("上", "0,1", 0, 1), ("下", "0,-1", 0, -1),
              ("右上", "1,1", 1, 1), ("左上", "-1,1", -1, 1), ("右下", "1,-1", 1, -1), ("左下", "-1,-1", -1, -1)]


def pupil_in_iris(a):
    """1 枚の絵(RGB・ai4 の座標)から、目ごとの (瞳孔の中心 − 黒目の箱の中心) ÷ 黒目の幅・高さ、黒目の幅 px。瞳孔 = 黒目の内側でいちばん暗いかたまり。見本とあいで同じ拾い方"""
    import kf_detect as kd
    d = kd.detect(a); lum = a.astype(float) @ [0.3, 0.59, 0.11]; out = {}
    for s in "LR":
        x0, y0, x1, y1 = [int(round(v)) for v in d[f"iris{s}"]["box"]]; cx, cy, w, h = (x0 + x1) / 2, (y0 + y1) / 2, x1 - x0, y1 - y0
        yy, xx = np.mgrid[y0:y1, x0:x1]; inner = ((xx + .5 - cx) / (w * 0.36)) ** 2 + ((yy + .5 - cy) / (h * 0.36)) ** 2 <= 1
        L = lum[y0:y1, x0:x1]; m = inner & (L <= np.percentile(L[inner], 30))
        lab, n = ndi.label(m); m = lab == (int(np.argmax(ndi.sum(m, lab, range(1, n + 1)))) + 1)
        py, px = ndi.center_of_mass(m)
        # 暗いかたまりに、瞳孔の横の虹彩の暗い模様・黒目の縁取りがつながって入ることがある(瞳孔だけが黒目の中で動くモデル = 層を分けた後 では入らず、
        # 黒目の中を変形でずらすモデルでは入る = 同じ瞳孔の位置でも値が変わる)。瞳孔の大きさの窓(黒目の幅 × 0.2・高さ × 0.25 の楕円)の中だけで重心を取り直して、瞳孔に寄せる(F38)
        for _ in range(12):
            win = m & (((xx - x0 - px) / (w * 0.2)) ** 2 + ((yy - y0 - py) / (h * 0.25)) ** 2 <= 1)
            if not win.any(): break
            ny, nx = ndi.center_of_mass(win)
            if abs(ny - py) + abs(nx - px) < 0.01: break
            py, px = ny, nx
        out[s] = ((px + x0 + .5 - cx) / w, (py + y0 + .5 - cy) / h, w)
    return out


async def _pupil_run(revs, model):
    import kf_detect as kd
    from kf_cdp import Page
    src = json.loads((ROOT / f"models/{model}/keyforms.src.json").read_text()); R = src["refs"]; refs = {}
    for nm, key, ax, ay in PUPIL_KEYS:
        f = R["front"] if key is None else (R["keys"].get(key) or R.get("diag", {}).get(key))
        refs[nm] = pupil_in_iris(kd.load_ref(ROOT / f, kd.ref_map(R, key))) if f else None
    res = {}
    async with Page() as pg:
        for rv in revs:
            await pg.puppet("pu", rev=None if rv == "work" else rv)
            for nm, key, ax, ay in PUPIL_KEYS:
                for tag, extra in (("キー", {}), ("追従の角", {"angleZ": -0.25 * ax, "eyeX": ax, "eyeY": ay})):
                    await pg.pose("pu", {"angleX": ax, "angleY": ay, **extra})
                    res[rv, nm, tag] = pupil_in_iris(np.asarray((await pg.shot("pu")).convert("RGB")))
    return refs, res


def cmd_pupil(args):
    """首を振って止めた時の、黒目の中の瞳孔の横の位置(黒目の幅の %。向いている方向 +)を、見本とあいで並べる(F32)。
    向いている側の目 = 顔が向いている側の目(斜め・横では細く見える方)。反対側の目 = 大きく見える方。
    決まり: 横・斜めの 6 つの向き(キーだけ・追従の角)で、反対側の目の瞳孔が 0 以上(向いている方向寄り)で、見本との差が --tol(10)% 以内 = 黒目の幅 39px で 4px。拾い方の揺れが 1〜2px ある。外れ = 終了コード 1"""
    revs = ([args.before] if args.before else []) + [args.rev]
    for attempt in range(6):   # 見えているページが読み直されると、画面に出さないパペットも消える。最初からやり直す
        try: refs, res = asyncio.run(_pupil_run(revs, args.model)); break
        except Exception as e:
            if attempt == 5: raise
            print("やり直し:", str(e)[:80], file=sys.stderr)
    tol = args.tol; bad = 0
    def two(o, ax):
        """(向いている側の目, 反対側の目)。正面・上下は (画面左, 画面右) を、鼻の方 + で"""
        if o is None: return None
        if ax == 0: return (o["L"][0] * 100, -o["R"][0] * 100)
        f, a = ("R", "L") if ax > 0 else ("L", "R"); sg = 1 if ax > 0 else -1
        return (sg * o[f][0] * 100, sg * o[a][0] * 100)
    print("瞳孔の中心 − 黒目の箱の中心(黒目の幅の %)。横・斜め: 向いている方向 +、「向いている側の目 / 反対側の目」。正面・上下: 鼻の方 +、「画面左の目 / 画面右の目」\n")
    cols = [f"あい {rv} {tag}" for rv in revs for tag in ("キーだけ", "追従の角")]
    print("| 向き | 見本 | " + " | ".join(cols) + " | 反対側の目: 見本との差(" + args.rev + " キーだけ / 追従の角) | 反対側の目の値(小数つき) |\n|---|---|" + "---|" * (len(cols) + 2))
    fm = lambda t: "—" if t is None else f"{t[0]:+.0f} / {t[1]:+.0f}"
    for nm, key, ax, ay in PUPIL_KEYS:
        r = two(refs[nm], ax); cells = [fm(two(res[rv, nm, tag], ax)) for rv in revs for tag in ("キー", "追従の角")]; dif = "—"
        val = " / ".join(f"{two(res[args.rev, nm, tag], ax)[1]:+.1f}" for tag in ("キー", "追従の角")) if ax else "—"   # golden.json が読む列(kf_lab の点検 pupil)
        if ax and r is not None:
            ds = []
            for tag in ("キー", "追従の角"):
                v = two(res[args.rev, nm, tag], ax)[1]; ng = v < 0 or abs(v - r[1]) > tol; bad += ng; ds.append(f"{v - r[1]:+.0f}" + (" ×" if ng else ""))
            dif = " / ".join(ds)
        print(f"| {nm} | {fm(r)} | " + " | ".join(cells) + f" | {dif} | {val} |")
    print(f"\n{args.rev}: 決まり(反対側の目の瞳孔が 0 以上 = 向いている方向寄り・見本との差 {tol:g}% 以内)から外れた所 = {bad} 個")
    # 縦(F33): 下を向いた時に、瞳孔が黒目の中で上へ寄っていないか。マウス追従の角は、下目線で黒目が下まぶたに切れて黒目の箱が変わるので参考(決まりはキーだけで見る)
    vt = lambda o: None if o is None else (o["L"][1] * 100, o["R"][1] * 100)
    print("\n瞳孔の縦の位置: 瞳孔の中心 − 黒目の箱の中心(黒目の高さの %。下 +)。「画面左の目 / 画面右の目」。かっこ = 正面からの動き\n")
    print("| 向き | 見本 | " + " | ".join(cols) + " |\n|---|---|" + "---|" * len(cols)); badv = 0
    fv = lambda t, t0: "—" if t is None else f"{t[0]:+.0f} / {t[1]:+.0f}({t[0] - t0[0]:+.0f} / {t[1] - t0[1]:+.0f})"
    for nm, key, ax, ay in PUPIL_KEYS:
        cells = [fv(vt(res[rv, nm, tag]), vt(res[rv, "正面", tag])) for rv in revs for tag in ("キー", "追従の角")]
        if ay < 0:
            v, v0 = vt(res[args.rev, nm, "キー"]), vt(res[args.rev, "正面", "キー"]); badv += sum(v[i] - v0[i] < -args.vtol for i in (0, 1))
        print(f"| {nm} | {fv(vt(refs[nm]), vt(refs['正面']))} | " + " | ".join(cells) + " |")
    print(f"\n{args.rev}: 決まり(下・右下・左下のキーで、瞳孔が正面より {args.vtol:g}% を超えて上へ寄らない。両目)から外れた所 = {badv} 個")
    if bad or badv: sys.exit(1)


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("video")
    pp = sub.add_parser("puppet"); pp.add_argument("--rev", default="HEAD"); pp.add_argument("--model", default=kf_model.NAME)
    sub.add_parser("report")
    pu = sub.add_parser("pupil"); pu.add_argument("--rev", default="work"); pu.add_argument("--before"); pu.add_argument("--model", default=kf_model.NAME); pu.add_argument("--tol", type=float, default=10); pu.add_argument("--vtol", type=float, default=4)
    args = ap.parse_args()
    {"video": cmd_video, "puppet": cmd_puppet, "report": cmd_report, "pupil": cmd_pupil}[args.cmd](args)


if __name__ == "__main__":
    main()
