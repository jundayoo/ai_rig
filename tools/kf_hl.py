#!/usr/bin/env python3
"""目標の動画の、ハイライトと瞳孔の動きを細かく測る(F46)。他の人のモデルなので、出すのは数字だけ(コマの絵は残さない)。

kf_eyes.py の測りでは、ハイライトは「いちばん大きい真っ白の粒」の重心(1px 刻み・粒の取り違えあり)で、揺れが測りの誤差に埋もれていた。
ここでは 白さの重み付きの重心(1px より細かい)で粒を全部拾い、黒目に対する場所が同じ粒を追う。基準は、まぶたの動きに引っぱられない所(横 = 黒目の箱の真ん中・縦 = 黒目の下の端)。

使い方(R = uv run -q --with pillow --with numpy --with scipy --with opencv-python-headless python):
  R tools/kf_hl.py video     # 全コマを測って数字を一時フォルダに書く(3〜4 分)
  R tools/kf_hl.py model     # 33 秒ぜんぶで合わせた倍率と遅れ方(ばね)・黒目の横の細り・1 秒ごとの流れ
  R tools/kf_hl.py report    # 表を出す: 目線・首の向きとの関係 / まばたきの後 / 首が止まった後 / 目線を切った後 / 光の量と瞳孔の大きさ
"""
import sys, os, json, math, subprocess
from pathlib import Path
import numpy as np
from scipy import ndimage as ndi
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import kf_eyes

CACHE = kf_eyes.CACHE
FPS = 60.0


def eye_geom(a, box):
    """黒目の縁(濃いマゼンタ)から、黒目の基準を取る: (横の真ん中, 下の端, 幅, 切り出しの左上, 切り出した絵)。取れなければ None。
    kf_eyes の黒目の箱は白目まで入ることがある(白い所へ広げるので)。ここでは濃い縁だけを使う: 横 = 幅の広い行の左右の端の真ん中 / 縦 = 真ん中の列の、縁のいちばん下"""
    H_, W_ = a.shape[:2]
    x0, y0, x1, y1 = int(box[0]) - 6, int(box[1]) - 6, int(box[2]) + 6, int(box[3]) + 12
    x0, y0, x1, y1 = max(0, x0), max(0, y0), min(W_, x1), min(H_, y1)
    c = a[y0:y1, x0:x1]; r, g, b = (c[..., i].astype(np.int16) for i in range(3))
    core = (g < 120) & (r - g > 50) & (b - g > 35)
    lab, n = ndi.label(ndi.binary_closing(core, np.ones((3, 3))))
    if not n: return None
    m = lab == (int(np.argmax(ndi.sum(core, lab, range(1, n + 1)))) + 1)
    ys, xs = np.nonzero(m)
    if len(ys) < 60: return None
    rows = np.unique(ys); l = np.array([xs[ys == y].min() for y in rows]); rr = np.array([xs[ys == y].max() + 1 for y in rows]); wd = rr - l
    wide = wd >= np.percentile(wd, 70)
    cx = float(np.median((l[wide] + rr[wide]) / 2)); W = float(np.median(wd[wide]))
    # 下の端: 黒目の下の方は色が薄い(濃い縁としては拾えない)ので、うすいマゼンタまで入れた面の、真ん中の列のいちばん下
    mag = (r - g > 42) & (b - g > 18); mag[min(mag.shape[0], int(ys.min() + 1.45 * W)):] = False
    l2, _ = ndi.label(mag | m); mm = np.isin(l2, np.unique(l2[m])); ys2, xs2 = np.nonzero(mm)
    cols = [x for x in range(int(cx - 0.15 * W), int(cx + 0.15 * W) + 1) if (xs2 == x).any()]
    if len(cols) < 3: return None
    yb = float(np.median([ys2[xs2 == x].max() + 1 for x in cols]))
    return x0 + cx, y0 + yb, W, (x0, y0), c


def blobs_of(c, off, cx, yb, W):
    """黒目の中の白い粒: [(x, y, 光の量, 画素数), …](光の量の多い順)。白さ = (min(r,g,b) − 190) ÷ 60。まわりがマゼンタの粒だけ(白目は拾わない)"""
    w = np.clip((c.astype(np.float32).min(2) - 190) / 60, 0, 1)
    r, g, b = (c[..., i].astype(np.int16) for i in range(3)); mag = (r - g > 50) & (b - g > 20) & (g < 190)          # 黒目の中の色(まつ毛・まぶたの肌は入らない)
    lab, n = ndi.label(w > 0.4); out = []
    for i in range(1, n + 1):
        m = lab == i
        if m.sum() < 3: continue
        mm = ndi.binary_dilation(m); ring = ndi.binary_dilation(mm, iterations=2) & ~mm
        if ring.sum() == 0 or mag[ring].mean() < 0.4: continue          # ハイライトは黒目の上の端にあって、まつ毛に触れることが多い(まぶたの上の白い所は、まわりが肌とまつ毛 = 0.3 未満)
        ys, xs = np.nonzero(mm); ww = w[mm]
        x = off[0] + (xs * ww).sum() / ww.sum() + 0.5; y = off[1] + (ys * ww).sum() / ww.sum() + 0.5
        if abs(x - cx) > 0.45 * W or not (yb - 1.1 * W < y < yb - 0.25 * W): continue
        out.append((float(x), float(y), float(ww.sum()), int(m.sum())))
    return sorted(out, key=lambda t: -t[2])


PUP = {}; PX0, PX1, PY0, PY1 = 19, 43, 41, 65          # 基準の絵の中の、瞳孔のまわり(瞳孔の輪 + 少し外)
PW, PH = 64, 72          # 黒目をそろえた小さい絵(横 = 真ん中 ± 0.6 幅 / 縦 = 下の端から上へ 1.25 幅 〜 下へ 0.1 幅)


def patch_of(c, off, cx, yb, W, Wy):
    """黒目を同じ大きさにそろえた明るさの絵(瞳孔の模様のずれを測る用。メモリの中だけで使い、残さない)と、白い粒の所"""
    import cv2
    gray = c.astype(np.float32).mean(2); white = np.clip((c.astype(np.float32).min(2) - 190) / 60, 0, 1)
    sx = 1.2 * W / PW; sy = 1.35 * Wy / PH
    M = np.float32([[sx, 0, cx - 0.6 * W - off[0]], [sy * 0, sy, yb - 1.25 * Wy - off[1]]])
    kw = dict(flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP, borderMode=cv2.BORDER_REPLICATE)
    return cv2.warpAffine(gray, M, (PW, PH), **kw), cv2.warpAffine(white, M, (PW, PH), **kw) > 0.15


def cmd_video():
    import cv2
    ts = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "frame=pts_time", "-of", "csv=p=0", str(kf_eyes.GOAL)], capture_output=True, text=True).stdout.split()
    ts = [float(x) for x in ts if x.strip()]
    cap = cv2.VideoCapture(str(kf_eyes.GOAL)); rows = []; crops = []
    while True:
        ok, bgr = cap.read()
        if not ok: break
        a = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
        o = kf_eyes.measure_frame(a, next((r for r in reversed(rows[-30:]) if r), None)); cr = {}
        if o:
            for s in "LR":
                o.pop(f"{s}_patch", None)
                if f"{s}_iris" not in o: continue
                g = eye_geom(a, o[f"{s}_iris"][2:6])
                if g is None: continue
                cx, yb, W, off, c = g
                if (yb - o["cy"]) / o["R"] > 0.85: continue          # 口を目と取り違えたコマ(目を閉じた笑顔の時)。目の下の端は、頭の真ん中から 0.3〜0.7R
                o[f"{s}_geo"] = [cx, yb, W]; o[f"{s}_blobs"] = blobs_of(c, off, cx, yb, W); cr[s] = (c.copy(), off)
        rows.append(o); crops.append(cr)
        if len(rows) % 300 == 0: print(f"  {len(rows)} コマ", flush=True)
    # 瞳孔の模様のずれ: 黒目をそろえた小さい絵を、目がしっかり開いたコマの中央の絵と重ねて、ずれを 1px より細かく読む(位相相関)。白い粒の所は基準の絵で置き換える
    for s in "LR":
        idx = [i for i, r in enumerate(rows) if r and f"{s}_geo" in r]
        Wall = np.array([rows[i][f"{s}_geo"][2] for i in idx]); W0 = float(np.percentile(Wall, 90)); R0 = float(np.median([rows[i]["R"] for i in idx]))
        P = {}; Wh = {}
        for i in idx:
            cx, yb, W = rows[i][f"{s}_geo"]; rows[i][f"{s}_Wy"] = W0 * rows[i]["R"] / R0
            P[i], Wh[i] = patch_of(*crops[i][s], cx, yb, W, rows[i][f"{s}_Wy"])
        top = np.array([P[i][int(PH * 0.3):int(PH * 0.8), 16:48].mean() for i in idx])
        openish = [i for i, w in zip(idx, Wall) if w > 0.9 * W0]
        ref = np.median(np.array([P[i] for i in openish]), 0)
        if os.environ.get("KF_HL_REF"): cv2.imwrite(os.path.join(os.environ["KF_HL_REF"], f"ref_{s}.png"), cv2.resize(ref, None, fx=6, fy=6, interpolation=cv2.INTER_NEAREST))
        # 瞳孔の下 3/4(ハイライトから遠い所)の模様を、基準の絵から切って、まわり ±8px の中でいちばん合う所を探す(合い方の山を 2 次式で 1px より細かく)
        PUP[s] = None
        ty, tx, SR = slice(46, 65), slice(20, 42), 8
        tpl = ref[ty, tx].astype(np.float32)
        for i in idx:
            cur = np.where(Wh[i], ref, P[i]).astype(np.float32)
            win_ = cv2.copyMakeBorder(cur, SR, SR, SR, SR, cv2.BORDER_REPLICATE)[ty.start:ty.stop + 2 * SR, tx.start:tx.stop + 2 * SR]
            res = cv2.matchTemplate(win_, tpl, cv2.TM_CCOEFF_NORMED); _, mx, _, loc = cv2.minMaxLoc(res)
            sub = lambda a, b, c: 0.0 if a - 2 * b + c == 0 else 0.5 * (a - c) / (a - 2 * b + c)
            x_, y_ = loc
            dx = x_ - SR + (sub(res[y_, x_ - 1], res[y_, x_], res[y_, x_ + 1]) if 0 < x_ < 2 * SR else 0)
            dy = y_ - SR + (sub(res[y_ - 1, x_], res[y_, x_], res[y_ + 1, x_]) if 0 < y_ < 2 * SR else 0)
            rows[i][f"{s}_pat"] = [float(dx * 1.2 / PW), float(dy * 1.35 / PH), float(mx)]          # 横 = 黒目の幅の比 / 縦 = そろえた高さの比
            # 瞳孔の大きさ: 基準の絵の瞳孔のまわりを 0.5〜1.8 倍に伸び縮みさせて、いちばん合う倍率(合い方の山を 2 次式で細かく)
            if PUP.get(s) is None:
                PUP[s] = [(k, cv2.resize(ref[PY0:PY1, PX0:PX1].astype(np.float32), None, fx=k, fy=k, interpolation=cv2.INTER_LINEAR)) for k in np.arange(0.5, 1.81, 0.05)]
            big = cv2.copyMakeBorder(cur, 30, 30, 30, 30, cv2.BORDER_REPLICATE); pcx, pcy = (PX0 + PX1) / 2 + 30 + dx, (PY0 + PY1) / 2 + 30 + dy; sc = []
            for k, tp in PUP[s]:
                th, tw = tp.shape; x0_, y0_ = int(round(pcx - tw / 2)) - 3, int(round(pcy - th / 2)) - 3
                sc.append(float(cv2.matchTemplate(big[y0_:y0_ + th + 6, x0_:x0_ + tw + 6], tp, cv2.TM_CCOEFF_NORMED).max()))
            j = int(np.argmax(sc)); ks = [k for k, _ in PUP[s]]
            kk = ks[j] + (0.05 * sub(sc[j - 1], sc[j], sc[j + 1]) if 0 < j < len(sc) - 1 else 0)
            rows[i][f"{s}_pus"] = [float(kk), float(sc[j])]
        print(f"{s}: 黒目の基準を取れたコマ {len(idx)}・幅 W0 {W0:.1f}px")
    CACHE.mkdir(parents=True, exist_ok=True)
    (CACHE / "goal_hl.json").write_text(json.dumps({"t": ts[:len(rows)], "rows": rows}))
    print(f"{len(rows)} コマ → {CACHE / 'goal_hl.json'}")


def signals():
    d = json.loads((CACHE / "goal_hl.json").read_text()); t0 = np.array(d["t"]); rows = d["rows"]; N = len(rows)
    col = lambda key, i: np.array([np.nan if (r is None or key not in r) else (r[key][i] if isinstance(r[key], list) else r[key]) for r in rows], float)
    raw = {"hx": col("cx", 0) / col("R", 0), "hy": col("cy", 0) / col("R", 0), "R": col("R", 0), "roll": col("roll", 0)}
    for s in "LR":
        cx, yb, W, Wy = col(f"{s}_geo", 0), col(f"{s}_geo", 1), col(f"{s}_geo", 2), col(f"{s}_Wy", 0)
        ih = col(f"{s}_iris", 5) - col(f"{s}_iris", 3)
        raw[f"{s}_W"] = W; raw[f"{s}_Wy"] = Wy
        raw[f"{s}_open"] = np.where(np.isfinite(ih), ih / Wy, np.where([r is not None and f"{s}_pos" in r for r in rows], 0.0, np.nan))          # 見えている黒目の高さ(閉じ = 0)
        ox0, ox1 = col(f"{s}_open", 0), col(f"{s}_open", 2)
        raw[f"{s}_gaze"] = (cx - (ox0 + ox1) / 2) / np.where(np.isfinite(W), np.nanmedian(W), np.nan)          # 目線(横): 黒目の真ん中の、目の開いている所の真ん中からのずれ
        raw[f"{s}_sock"] = ((ox0 + ox1) / 2 - col("cx", 0)) / col("R", 0)          # 目の場所の、頭の真ん中からのずれ = 首の横向きの代わり
        raw[f"{s}_socky"] = (yb - col("cy", 0)) / col("R", 0)          # 黒目の下の端の高さ(頭の真ん中から)= 首の縦向き + 目線の縦
        raw[f"{s}_asp"] = W / Wy          # 黒目の横の細り(1 = 正面)
        raw[f"{s}_pux"], raw[f"{s}_puy"] = col(f"{s}_pat", 0), col(f"{s}_pat", 1)
        raw[f"{s}_pus"] = np.where(col(f"{s}_pus", 1) > 0.6, col(f"{s}_pus", 0), np.nan)          # 瞳孔の大きさ(基準 = 1)
        bad = col(f"{s}_pat", 2) < 0.6; raw[f"{s}_pux"][bad] = np.nan; raw[f"{s}_puy"][bad] = np.nan
        hx = np.full(N, np.nan); hy = np.full(N, np.nan); ha = np.full(N, np.nan); tot = np.full(N, np.nan); cnt = np.full(N, np.nan); h2x = np.full(N, np.nan); h2y = np.full(N, np.nan)
        for i, r in enumerate(rows):
            bl = r.get(f"{s}_blobs") if r else None
            if not bl or not np.isfinite(W[i]): continue
            hx[i], hy[i], ha[i] = (bl[0][0] - cx[i]) / W[i], (bl[0][1] - yb[i]) / Wy[i], bl[0][2] / (W[i] * Wy[i])
            tot[i] = sum(b[2] for b in bl) / (W[i] * Wy[i]); cnt[i] = len(bl)
            if len(bl) > 1: h2x[i], h2y[i] = (bl[1][0] - bl[0][0]) / W[i], (bl[1][1] - bl[0][1]) / Wy[i]
        raw[f"{s}_hlx"], raw[f"{s}_hly"], raw[f"{s}_hla"], raw[f"{s}_hltot"], raw[f"{s}_hln"], raw[f"{s}_h2x"], raw[f"{s}_h2y"] = hx, hy, ha, tot, cnt, h2x, h2y
    T = np.arange(0, t0[-1], 1 / FPS); out = {"t": T}
    for k, v in raw.items():
        ok = np.isfinite(v)
        if ok.sum() < 2: out[k] = np.full(len(T), np.nan); continue
        y = np.interp(T, t0[ok], v[ok]); j = np.searchsorted(t0[ok], T)
        gap = np.minimum(np.abs(t0[ok][np.clip(j, 0, ok.sum() - 1)] - T), np.abs(t0[ok][np.clip(j - 1, 0, ok.sum() - 1)] - T))
        y[gap > 2.5 / FPS] = np.nan; out[k] = y
    return out


def med(v, n):
    out = np.full(len(v), np.nan)
    for i in range(len(v)):
        w = v[max(0, i - n):i + n + 1]; w = w[np.isfinite(w)]
        if len(w): out[i] = np.median(w)
    return out


def fit(y, X):
    """y ≈ a·X + c の傾きと R²(nan を除く)"""
    X = np.column_stack(X); ok = np.isfinite(y) & np.isfinite(X).all(1)
    if ok.sum() < 30: return [float("nan")] * X.shape[1], float("nan"), int(ok.sum())
    A = np.column_stack([X[ok], np.ones(ok.sum())]); c = np.linalg.lstsq(A, y[ok], rcond=None)[0]
    res = y[ok] - A @ c
    return list(c[:-1]), float(1 - res.var() / max(y[ok].var(), 1e-12)), int(ok.sum())


def trig(sig, idx, pre, post, base=None, sign=None):
    """合図のコマ idx のまわり(−pre〜+post コマ)を切って、平均の線と本数。base = (a, b) のコマの中央値を引く"""
    cur = []
    for n, i in enumerate(idx):
        if i - pre < 0 or i + post >= len(sig): continue
        w = sig[i - pre:i + post + 1].copy()
        if base: w -= np.nanmedian(w[pre + base[0]:pre + base[1]])
        if sign is not None: w *= sign[n]
        if np.isfinite(w).mean() > 0.7: cur.append(w)
    if not cur: return None, 0
    return np.nanmean(np.array(cur), 0), len(cur)


def osc(line, pre, t0=0, t1=0.8):
    """合図の後の線から: いちばん外れた値と時刻・その後の反対向きの山・行き来の周期(0 を横切る間隔 × 2)"""
    seg = line[pre + int(t0 * FPS):pre + int(t1 * FPS)]; seg = np.where(np.isfinite(seg), seg, 0)
    k = int(np.argmax(np.abs(seg))); s = np.sign(seg[k]) or 1
    after = seg[k:]; opp = float((after * -s).max()); kopp = k + int(np.argmax(after * -s))
    zc = [i for i in range(k, len(seg) - 1) if seg[i] * seg[i + 1] < 0]
    per = float(np.mean(np.diff(zc)) * 2 / FPS) if len(zc) >= 2 else float("nan")
    return dict(peak=float(seg[k]), t_peak=t0 + k / FPS, back=opp, t_back=t0 + kopp / FPS, period=per)


def cmd_report():
    S = signals(); T = S["t"]; N = len(T)
    hv = np.hypot(np.gradient(med(S["hx"], 2)), np.gradient(med(S["hy"], 2))) * FPS          # 頭の速さ(R/秒)
    print(f"目標の動画 {T[-1]:.1f} 秒・60 Hz に直した {N} コマ。単位 W = 黒目の幅({np.nanmedian(S['L_W']):.0f}px)。+ は 右・下\n")
    ev = {}
    for s in "LR":
        opn = S[f"{s}_open"]; full = np.nanmedian(opn[opn > 0.5 * np.nanmax(opn)])
        closed = opn < 0.45 * full
        reopen = [i for i in range(1, N) if closed[i - 1] and not closed[i]]
        since = np.full(N, 9.0)          # 最後にまばたきが開いてからの秒
        last = -1e9
        for i in range(N):
            if closed[i]: last = i
            since[i] = (i - last) / FPS
        calm = (opn > 0.85 * full) & (since > 0.7) & (hv < 0.25)
        ev[s] = dict(full=full, reopen=reopen, calm=calm, since=since)
    print("## ① 止まっている時の場所: 目線・首の向きとの関係(まばたきの後 0.7 秒と、頭が動いている所は除く)")
    print("| 目 | 物 | 横: 目線 1W あたり | 横: 首の横向き 1R あたり | R² | コマ | 縦: 黒目の高さ 1R あたり | R² |")
    for s in "LR":
        c = ev[s]["calm"]; g = np.where(c, S[f"{s}_gaze"], np.nan); k = np.where(c, S[f"{s}_sock"], np.nan); ky_ = np.where(c, S[f"{s}_socky"], np.nan)
        for name, kx, ky in (("ハイライト", f"{s}_hlx", f"{s}_hly"), ("瞳孔", f"{s}_pux", f"{s}_puy")):
            a, r2, n = fit(S[kx], [g, k]); ay, r2y, _ = fit(S[ky], [ky_])
            print(f"| {s} | {name} | {a[0]:+.3f} W | {a[1]:+.3f} W | {r2:.2f} | {n} | {ay[0]:+.3f} W | {r2y:.2f} |")
        print(f"|   | (幅: 目線 {np.nanpercentile(g, 2):+.2f}〜{np.nanpercentile(g, 98):+.2f} W・首の横 {np.nanpercentile(k, 2):+.2f}〜{np.nanpercentile(k, 98):+.2f} R・黒目の高さ {np.nanpercentile(ky_, 2):+.2f}〜{np.nanpercentile(ky_, 98):+.2f} R / ハイライトの場所の幅 横 {np.nanpercentile(np.where(c, S[f'{s}_hlx'], np.nan), 2):+.3f}〜{np.nanpercentile(np.where(c, S[f'{s}_hlx'], np.nan), 98):+.3f}・縦 {np.nanpercentile(np.where(c, S[f'{s}_hly'], np.nan), 2):+.3f}〜{np.nanpercentile(np.where(c, S[f'{s}_hly'], np.nan), 98):+.3f} W) |")
    print("  読み方: 目線 1W あたり −0.2 W = 黒目が 1 動くと、中のハイライトは逆へ 0.2 = 元の所に 2 割残る。+ なら黒目より余分に動く\n")
    print("## ② まばたきで開いた後(開いた瞬間を 0 秒。0.6〜1.0 秒の中央値を引いた平均の線)")
    pre = 6
    print("| 物 | 本数 | いちばん外れた値 | その時刻 | 戻りの行き過ぎ | その時刻 | 行き来の周期 |")
    for name, key in (("ハイライトの縦", "hly"), ("ハイライトの横", "hlx"), ("瞳孔の縦", "puy"), ("瞳孔の横", "pux")):
        lines = []; n = 0
        for s in "LR":
            ln, k = trig(S[f"{s}_{key}"], ev[s]["reopen"], pre, 60, base=(36, 60))
            if ln is not None: lines.append(ln * k); n += k
        if not n: continue
        ln = np.sum(lines, 0) / n; o = osc(ln, pre, 0.03, 0.8)
        print(f"| {name} | {n} | {o['peak']:+.3f} W | {o['t_peak']:.2f} 秒 | {o['back']:+.3f} W | {o['t_back']:.2f} 秒 | {o['period']:.2f} 秒 |")
        if key in ("hly", "puy"): print("|   | 線(0.05 秒ごと) | " + " ".join(f"{ln[pre + int(x * FPS)]:+.3f}" for x in np.arange(0.05, 0.8, 0.05)) + " |")
    for name, key, unit in (("ハイライトの光の量(全部の粒)", "hltot", ""), ("主のハイライトの光の量", "hla", "")):
        lines = []; n = 0
        for s in "LR":
            sig = S[f"{s}_{key}"] / np.nanmedian(S[f"{s}_{key}"][ev[s]["calm"]])
            ln, k = trig(sig, ev[s]["reopen"], pre, 60)
            if ln is not None: lines.append(ln * k); n += k
        if n:
            ln = np.sum(lines, 0) / n
            print(f"| {name}(ふだん = 1) | {n} | " + " ".join(f"{x:.2f}秒 {ln[pre + int(x * FPS)]:.2f}" for x in (0.05, 0.1, 0.15, 0.2, 0.3, 0.4, 0.6, 0.9)) + " |")
    print("| 大きさ(まばたきの前 0.3〜0.1 秒の中央値 = 1) | 本数 | " + " | ".join(f"{x:.2f}秒" for x in (0.03, 0.07, 0.1, 0.13, 0.17, 0.2, 0.25, 0.3, 0.35, 0.4, 0.5, 0.6, 0.8)) + " |")
    for name, key in (("瞳孔の大きさ", "pus"), ("黒目の幅", "W"), ("見えている黒目の高さ", "open"), ("ハイライトの光の量", "hla")):
        lines = []; n = 0
        for s in "LR":
            closed = S[f"{s}_open"] < 0.45 * ev[s]["full"]; cur = []
            for i in ev[s]["reopen"]:
                j = i - 1
                while j > 0 and closed[j]: j -= 1          # 閉じ始める前のコマ
                if j - 18 < 0 or i + 50 >= N: continue
                base = np.nanmedian(S[f"{s}_{key}"][j - 18:j - 5])
                w = S[f"{s}_{key}"][i:i + 50] / base
                if np.isfinite(base) and np.isfinite(w).mean() > 0.6 and np.nanmin(S[f"{s}_open"][i + 6:i + 40]) > 0.6 * ev[s]["full"]: cur.append(w)
            if cur: lines.append(np.nansum(np.array(cur), 0)); n += len(cur)
        if n:
            ln = np.sum(lines, 0) / n
            print(f"| {name} | {n} | " + " | ".join(f"{ln[int(x * FPS)]:.3f}" for x in (0.03, 0.07, 0.1, 0.13, 0.17, 0.2, 0.25, 0.3, 0.35, 0.4, 0.5, 0.6, 0.8)) + " |")
    # 1 回ごとのばらつき(0.4 秒より短い閉じだけ): 平均の線だけでは言い切れないので、中央値と 25〜75% を出す
    for name, key, a0, a1 in (("瞳孔の大きさ 0.25〜0.4 秒", "pus", 15, 24), ("瞳孔の大きさ 0.07〜0.15 秒", "pus", 4, 9), ("黒目の幅 0.07〜0.15 秒", "W", 4, 9), ("黒目の幅 0.4〜0.6 秒", "W", 24, 36)):
        vals = []
        for s in "LR":
            closed = S[f"{s}_open"] < 0.45 * ev[s]["full"]
            for i in ev[s]["reopen"]:
                j = i - 1
                while j > 0 and closed[j]: j -= 1
                if j - 18 < 0 or i + 50 >= N or (i - j) / FPS > 0.4: continue
                x = np.nanmedian(S[f"{s}_{key}"][i + a0:i + a1]) / np.nanmedian(S[f"{s}_{key}"][j - 18:j - 5])
                if np.isfinite(x): vals.append(x)
        if vals: print(f"1 回ごと: {name} = 中央値 {np.median(vals):.2f}(25〜75% {np.percentile(vals, 25):.2f}〜{np.percentile(vals, 75):.2f})・{len(vals)} 回のうち 1.08 より上 {sum(v > 1.08 for v in vals)} 回・0.92 より下 {sum(v < 0.92 for v in vals)} 回")
    print()
    print("## ③ 首が止まった後(頭の速さが 0.6 R/秒 より上から 0.2 より下へ落ちた瞬間を 0 秒。動いていた向きを + にそろえる)")
    stops = [i for i in range(8, N - 50) if np.nanmax(hv[i - 8:i]) > 0.6 and hv[i] < 0.2 and np.nanmax(hv[i:i + 18]) < 0.3 and hv[i - 1] >= 0.2]
    dirx = [np.sign(med(S["hx"], 2)[i] - med(S["hx"], 2)[i - 10]) or 1 for i in stops]; diry = [np.sign(med(S["hy"], 2)[i] - med(S["hy"], 2)[i - 10]) or 1 for i in stops]
    print(f"止まった回数 {len(stops)}")
    print("| 物 | 本数 | いちばん外れた値 | その時刻 | 戻りの行き過ぎ | その時刻 | 行き来の周期 | 線(0.05 秒ごと) |")
    for name, key, sg in (("ハイライトの横", "hlx", dirx), ("瞳孔の横", "pux", dirx), ("ハイライトの縦", "hly", diry), ("瞳孔の縦", "puy", diry)):
        lines = []; n = 0
        for s in "LR":
            ok = [j for j, i in enumerate(stops) if ev[s]["since"][i] > 0.5]
            ln, k = trig(S[f"{s}_{key}"], [stops[j] for j in ok], 12, 54, base=(36, 54), sign=[sg[j] for j in ok])
            if ln is not None: lines.append(ln * k); n += k
        if not n: continue
        ln = np.sum(lines, 0) / n; o = osc(ln, 12, 0.0, 0.7)
        print(f"| {name} | {n} | {o['peak']:+.3f} W | {o['t_peak']:.2f} 秒 | {o['back']:+.3f} W | {o['t_back']:.2f} 秒 | {o['period']:.2f} 秒 | " + " ".join(f"{ln[12 + int(x * FPS)]:+.3f}" for x in np.arange(-0.15, 0.7, 0.05)) + " |")
    print()
    print("## ④ 目線を切った後(頭がほぼ止まっていて、目線(横)が 0.1 秒で 0.08 W より大きく動いた瞬間。動いた向きを + にそろえる)")
    print("| 物 | 本数 | 目線の動いた量 | 0〜0.5 秒の線(0.033 秒ごと。目線が落ち着いた後の値を引く) |")
    for s in "LR":
        g = med(S[f"{s}_gaze"], 1); steps = []
        for i in range(8, N - 40):
            dg = g[i + 6] - g[i]
            if np.isfinite(dg) and abs(dg) > 0.08 and np.nanmax(hv[i - 3:i + 12]) < 0.35 and ev[s]["since"][i] > 0.4 and (not steps or i - steps[-1][0] > 20) and np.nanmin(S[f"{s}_open"][i:i + 30]) > 0.8 * ev[s]["full"]:
                steps.append((i, np.sign(dg), abs(dg)))
        ev[s]["steps"] = steps
        for name, key in (("ハイライトの横", "hlx"), ("瞳孔の横", "pux")):
            ln, k = trig(S[f"{s}_{key}"], [x[0] for x in steps], 6, 36, base=(24, 36), sign=[x[1] for x in steps])
            if ln is not None: print(f"| {s} {name} | {k} | {np.mean([x[2] for x in steps]):.3f} W | " + " ".join(f"{ln[6 + j]:+.3f}" for j in range(0, 31, 2)) + " |")
    print()
    print("## ⑤ ふだんの揺れ(まばたき・頭の動きの無い所。0.5 秒の中央値からのずれの大きさ = 測りの細かさの目安)")
    for s in "LR":
        c = ev[s]["calm"]
        print(f"{s}: " + " / ".join(f"{name} {np.nanstd(np.where(c, S[f'{s}_{key}'] - med(S[f'{s}_{key}'], 15), np.nan)):.4f} W" for name, key in (("ハイライト横", "hlx"), ("ハイライト縦", "hly"), ("瞳孔横", "pux"), ("瞳孔縦", "puy")))
              + f" / 光の量のばらつき {np.nanstd(np.where(c, S[f'{s}_hltot'], np.nan)) / np.nanmean(np.where(c, S[f'{s}_hltot'], np.nan)):.3f} / 粒の数 {np.nanmedian(S[f'{s}_hln'][c]):.0f}")


def fill(v, maxgap=12):
    """短い抜け(maxgap コマまで)を線でつなぐ。長い抜けは nan のまま"""
    v = v.copy(); ok = np.isfinite(v); idx = np.nonzero(ok)[0]
    if len(idx) < 2: return v
    y = np.interp(np.arange(len(v)), idx, v[idx]); j = np.searchsorted(idx, np.arange(len(v)))
    gap = idx[np.clip(j, 0, len(idx) - 1)] - idx[np.clip(j - 1, 0, len(idx) - 1)]
    y[(gap > maxgap) | (np.arange(len(v)) < idx[0]) | (np.arange(len(v)) > idx[-1])] = np.nan
    return y


def spring(x, hz, zeta):
    """x(抜けは nan)を、ばね(hz・減衰比 zeta)で追いかけた線。nan の所で止まり、戻った所から始め直す"""
    y = np.full(len(x), np.nan); q = v = None; w = 2 * math.pi * hz; h = 1 / FPS / 4
    for i, xi in enumerate(x):
        if not np.isfinite(xi): q = None; continue
        if q is None: q, v = xi, 0.0
        for _ in range(4):
            v += h * (w * w * (xi - q) - 2 * zeta * w * v); q += h * v
        y[i] = q
    return y


def cmd_model():
    """33 秒ぜんぶで: ハイライト・瞳孔の場所を「動かす元(目線・首の向き・目の開き)× 倍率」で表した時の合い方と、遅れ方(そのまま / 何コマか遅れ / ばね)"""
    S = signals(); N = len(S["t"])
    print("## ⑥ 33 秒ぜんぶで合わせる(目が 6 割より開いているコマ全部。合い方 R² = 1 がぴったり)")
    print("| 目 | 物 | 元と倍率(そのまま) | R² | コマ | 遅らせた時のいちばん良い遅れ | R² | ばねで追わせた時のいちばん良い hz・ζ | R² |")
    for s in "LR":
        opn = S[f"{s}_open"]; full = np.nanmedian(opn[opn > 0.5 * np.nanmax(opn)]); vis = opn > 0.6 * full
        o1 = np.clip(opn / full, 0, 1.6)
        drivers = {"x": [("目線", fill(S[f"{s}_gaze"])), ("首の横", fill(S[f"{s}_sock"]))], "y": [("目の開き", fill(o1)), ("黒目の高さ", fill(S[f"{s}_socky"]))]}
        for name, key, ax in (("ハイライト横", "hlx", "x"), ("ハイライト縦", "hly", "y"), ("瞳孔横", "pux", "x"), ("瞳孔縦", "puy", "y")):
            y = np.where(vis, S[f"{s}_{key}"], np.nan); D = drivers[ax]
            a, r2, n = fit(y, [d for _, d in D])
            best = (r2, 0)
            for k in range(1, 13):
                r = fit(y, [np.r_[np.full(k, np.nan), d[:-k]] for _, d in D])[1]
                if r > best[0]: best = (r, k)
            bs = (r2, None, None)
            for hz in (1, 1.5, 2, 2.5, 3, 4, 5, 6, 8):
                for z in (0.15, 0.25, 0.4, 0.55, 0.7, 1.0):
                    r = fit(y, [spring(d, hz, z) for _, d in D])[1]
                    if r > bs[0]: bs = (r, hz, z)
            print(f"| {s} | {name} | " + " + ".join(f"{dn} × {c:+.3f}" for (dn, _), c in zip(D, a)) + f" | {r2:.2f} | {n} | {best[1]} コマ({best[1] / FPS:.3f} 秒) | {best[0]:.2f} | " + (f"{bs[1]} Hz・ζ {bs[2]}" if bs[1] else "ばねなしがいちばん") + f" | {bs[0]:.2f} |")
    print("  単位: 目線は黒目の幅 W・首の横と黒目の高さは頭の半径 R・目の開きは ふだん = 1。倍率は W(黒目の幅)\n")
    print("## ⑦ 黒目の横の細り(幅 ÷ 正面の幅)と首の横向き")
    for s in "LR":
        k = S[f"{s}_sock"]; k0 = np.nanmedian(k); a, r2, n = fit(S[f"{s}_asp"], [np.abs(k - k0)])
        print(f"{s}: 細り = 首の横向きの大きさ 1R あたり {a[0]:+.3f}(R² {r2:.2f}・{n} コマ)・幅の範囲 {np.nanpercentile(S[f'{s}_asp'], 2):.2f}〜{np.nanpercentile(S[f'{s}_asp'], 98):.2f}")
    print("\n## ⑧ 33 秒の流れ(1 秒ごと。拾えた割合は、目が見えているコマのうち ハイライトを追えた割合)")
    print("| 秒 | 首の横(R) | L 目線(W) | L 開き | L ハイライト 横 / 縦(W) | L 追えた | R 目線 | R 開き | R ハイライト 横 / 縦 | R 追えた |")
    T = S["t"]
    for a in range(0, int(T[-1]) + 1):
        m = (T >= a) & (T < a + 1); row = f"| {a}〜{a + 1} | {np.nanmin(S['L_sock'][m]) if np.isfinite(S['L_sock'][m]).any() else float('nan'):+.2f}〜{np.nanmax(S['L_sock'][m]) if np.isfinite(S['L_sock'][m]).any() else float('nan'):+.2f} |"
        for s in "LR":
            g, o, hx, hy = (S[f"{s}_{k}"][m] for k in ("gaze", "open", "hlx", "hly")); seen = np.isfinite(S[f"{s}_W"][m])
            if seen.sum() < 3: row += " — | 閉じ | — | — |"; continue
            row += f" {np.nanmin(g):+.2f}〜{np.nanmax(g):+.2f} | {np.nanmin(o):.2f}〜{np.nanmax(o):.2f} | {np.nanmedian(hx):+.3f} / {np.nanmedian(hy):+.3f} | {np.isfinite(hx).sum() / max(seen.sum(), 1) * 100:.0f}% |"
        print(row)


if __name__ == "__main__":
    {"video": cmd_video, "report": cmd_report, "model": cmd_model}[sys.argv[1]]()
