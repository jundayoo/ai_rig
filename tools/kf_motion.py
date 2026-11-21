#!/usr/bin/env python3
"""動画の動きの物差し(F20 の測り方を道具にした物)。どの参考動画でも、決めた四角の領域を追って、頭に対する動き方の数字を出し、
あいのパペットにも同じ動かし方(往復 → 止める)をさせて同じ数字を出して並べる。

測る物(領域ごと。1/60 秒にそろえ直してから):
  比・遅れ   所 ≈ a × 頭の横(t − 遅れ) + b × 頭の縦(t − 遅れ) を、合い具合(R²)がいちばんいい遅れ(−0.1〜0.4 秒)で解く(a = 横の比、b = 縦の比)
  行き過ぎ   振れ幅(横の 1〜99% の幅)÷ 頭の振れ幅。比より大きいと、遅れて行き過ぎている
  揺れ残り   頭が止まった後(頭が最後の位置から振れ幅の 15% を超えて離れていた最後の時)から、所の「頭の動き(比・遅れ)で説明できない残り」が止まる
             (最後の 0.3 秒の中央から しきい = max(1.5px, 振れ幅の 10%) を超えなくなる)までの秒と、止まった後の振れ幅 px(頭の残りの動きも込み)
  かしげ     頭の roll(度)の振れ(±)と、頭の横 1px あたりの度(roll ≈ k × 頭の横 + c × 頭の縦。遅れも解く)
頭 = regions の head の領域(四角を 2 つ = 両目にすると、目と目の間の距離も取れて、あいの振る大きさを「目と目の間に対する割合」でそろえられる)。
roll = 頭の四角 2 つの真ん中を結ぶ線の傾き(四角が 1 つの時はかしげを出さない)。点は 8 個より減ったら動いた後の四角の中で拾い直す。

他の人のモデルの動画は数字だけ取る(コマの絵は保存しない。--out に書くのは数字の md と json だけ)。

regions の json:
  {"head": "頭", "regions": {"頭": [[x0, y0, x1, y1], [x0, y0, x1, y1]], "前髪": [x0, y0, x1, y1], ...},   // 0 コマ目の座標
   "puppet": {"目の真ん中": ["eyelash", 482, 290, null], "毛先": ["back hair", 700, 880, "tailR"], ...},   // あいの側の点(レイヤー, x, y, 揺れもの)。省くと ai4 の既定
   "pairs": [["前髪", "前髪(真ん中の先)"], ...]}                                                      // 並べる組(動画の領域, あいの点)
  あいの側の頭は "目の真ん中"(無ければ最初の点)、かしげは "画面左の目"・"画面右の目" の 2 点(無ければ ai4 の目の中心)

使い方(ai_rig の中で。あいの側は Chrome 9477 の画面に出さないパペットを使う):
  uv run -q --with websockets --with pillow --with numpy --with scipy --with opencv-python-headless python tools/kf_motion.py \\
      --video source/hair_ref_video/x_pink_twintail_2026-11-20.mp4 --regions docs/qa/motion/x_pink_twintail_regions.json --rev HEAD --out docs/qa/motion/x_pink_twintail
  --no-puppet で動画だけ。--rev でパペットの版(既定 HEAD。work = 作業ツリー)
"""
import argparse, asyncio, json, subprocess, sys
from pathlib import Path
import kf_model

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))

FPS = 60
MIN_PTS = 3     # 生きている点がこれより減ったら拾い直す(拾い直しは毛先のような縁で漂うので、少なめに)
AI4_POINTS = {"目の真ん中": ["eyelash", 482, 290, None], "画面左の目": ["eyelash", 410.5, 289.5, None], "画面右の目": ["eyelash", 553.5, 289.5, None],
              "あごの先": ["face", 482, 419, None], "前髪(真ん中の先)": ["front hair", 482, 330, None], "頭のてっぺんの髪": ["hair top", 482, 80, None],
              "横の房の先(画面右)": ["front hair", 604, 520, "sideR"], "後ろの塊(画面右・首の高さ)": ["back hair", 694, 430, "tailR"],
              "後ろ髪(画面右・胸の高さ)": ["back hair", 700, 650, "tailR"], "毛先(画面右)": ["back hair", 700, 880, "tailR"]}


# ---------- 数字の物差し(動画とパペットで同じ) ----------
def sm(v, n=3):
    return np.convolve(np.pad(v, n, mode="edge"), np.ones(2 * n + 1) / (2 * n + 1), "valid")


def fit(y, hx, hy, lags=range(-6, 25)):
    """y ≈ ax·hx(t − L) + ay·hy(t − L)。戻り = (R², L コマ, ax, ay)"""
    best = None; y = y - y.mean(); use_y = np.ptp(hy) > 1e-6
    for L in lags:
        a = slice(max(0, L), len(y) + min(0, L)); b = slice(max(0, -L), len(y) - max(0, L))
        X = np.stack([hx[b] - hx[b].mean()] + ([hy[b] - hy[b].mean()] if use_y else []), 1); yy = y[a] - y[a].mean()
        co = np.linalg.lstsq(X, yy, rcond=None)[0]; r2 = 1 - ((yy - X @ co) ** 2).sum() / max(1e-9, (yy ** 2).sum())
        if best is None or r2 > best[0]: best = (float(r2), L, float(co[0]), float(co[1]) if use_y else 0.0)
    return best


def amp(v):
    return float(np.percentile(v, 99) - np.percentile(v, 1))


def analyze(t, sig, head, roll):
    """sig = {名前: (x, y)}(時刻 t の列)、head = 名前、roll = 度の列(か None)。戻り = 表の行と、全体の数字"""
    tu = np.arange(0, t[-1], 1 / FPS)
    rs = lambda v: sm(np.interp(tu, t[~np.isnan(v)], v[~np.isnan(v)]))
    hx, hy = rs(sig[head][0]), rs(sig[head][1])
    hamp = amp(hx)
    far = np.nonzero(np.abs(hx - np.median(hx[-int(0.5 * FPS):])) > 0.15 * hamp)[0]
    i_stop = int(far[-1]) if len(far) else len(tu) - 1; t_stop = float(tu[i_stop])
    mv = slice(0, max(i_stop, int(1.0 * FPS)))       # 動いている間(比・遅れはここで解く)
    lagged = lambda v, L: np.interp(np.arange(len(v)) - L, np.arange(len(v)), v)
    rows = {}
    for n, (x, y) in sig.items():
        X, Y = rs(x), rs(y)
        r2, L, ax, ay = fit(X[mv], hx[mv], hy[mv]); r2y, Ly, bx, by = fit(Y[mv], hx[mv], hy[mv])
        a_mv = amp(X[mv]); tail = X[i_stop:]
        # 揺れ残り = 頭の動き(比・遅れで説明できる分)を引いた残りが、止まった後どれだけ続くか
        e = (X - ax * lagged(hx - hx.mean(), L) - ay * lagged(hy - hy.mean(), L))[i_stop:]
        thr = max(1.5, 0.1 * a_mv); end = np.median(e[-int(0.3 * FPS):])
        moving = np.nonzero(np.abs(e - end) > thr)[0]
        settle = (float(moving[-1]) / FPS if len(moving) else 0.0) if len(tail) > int(0.3 * FPS) else None
        still_end = bool(len(moving)) and moving[-1] >= len(tail) - int(0.3 * FPS) - 1
        rows[n] = {"横の比": ax, "縦の比(横の動きで)": ay, "遅れ秒": L / FPS, "R2": r2, "縦: 頭の縦に対する比": by, "縦: 遅れ秒": Ly / FPS, "縦: R2": r2y,
                   "振れ幅px": a_mv, "行き過ぎ": a_mv / max(1e-9, hamp), "止まった後の振れ幅px": amp(tail) if len(tail) > 3 else None,
                   "揺れ残り秒": settle, "終わりまで揺れている": bool(still_end)}
    out = {"頭の横の振れ幅px": hamp, "頭の縦の振れ幅px": amp(hy), "頭が止まった秒": t_stop, "長さ秒": float(tu[-1])}
    if roll is not None:
        R = rs(roll); r2, L, k, c = fit(R[mv] - np.median(R), hx[mv], hy[mv])
        out.update({"かしげ±度": amp(R[mv]) / 2, "かしげ度/頭の横px": k, "かしげ度/頭の縦px": c, "かしげの遅れ秒": L / FPS, "かしげR2": r2})
    # 頭の振りの速さ(動いている間の、頭の横の一番強い周波数)
    f = np.fft.rfftfreq(len(hx[mv]), 1 / FPS); P = np.abs(np.fft.rfft(hx[mv] - hx[mv].mean())); P[f < 0.2] = 0
    out["頭の振りHz"] = float(f[int(np.argmax(P))])
    return rows, out


# ---------- 動画 ----------
def track_video(path, cfg):
    import cv2
    ts = np.array([float(x) for x in subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v", "-show_entries", "frame=pts_time", "-of", "csv=p=0", str(path)],
                                                    capture_output=True, text=True).stdout.split()])
    cap = cv2.VideoCapture(str(path)); imgs = []
    while True:
        ok, fr = cap.read()
        if not ok: break
        imgs.append(cv2.cvtColor(fr, cv2.COLOR_BGR2GRAY))
    ts = ts[:len(imgs)]; ts = ts - ts[0]
    boxes = {n: (b if isinstance(b[0], list) else [b]) for n, b in cfg["regions"].items()}
    lk = dict(winSize=(21, 21), maxLevel=3, criteria=(cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 30, 0.01))
    def seed(img, box, off):
        x0, y0, x1, y1 = (int(round(v)) for v in (box[0] + off[0], box[1] + off[1], box[2] + off[0], box[3] + off[1]))
        m = np.zeros_like(img); m[max(0, y0):max(0, y1), max(0, x0):max(0, x1)] = 255
        c = cv2.goodFeaturesToTrack(img, 40, 0.01, 4, mask=m)
        return np.zeros((0, 2), np.float32) if c is None else c.reshape(-1, 2).astype(np.float32)
    # 四角ごとに、コマからコマへの動き(生きている点の動きの中央の値)を足し合わせる。点が 8 個より減ったら、動いた後の四角の中で点を拾い直す
    # (1 度外れた点は捨てる。行って戻って 1px 以内の点だけ使う)
    track = {}
    for n, bs in boxes.items():
        for j, box in enumerate(bs):
            off = np.zeros(2); P = seed(imgs[0], box, off); traj = [off.copy()]; used = len(P)
            for i in range(1, len(imgs)):
                if len(P):
                    p1, st, _ = cv2.calcOpticalFlowPyrLK(imgs[i - 1], imgs[i], P.reshape(-1, 1, 2), None, **lk)
                    p0, _, _ = cv2.calcOpticalFlowPyrLK(imgs[i], imgs[i - 1], p1, None, **lk)
                    ok = (st.ravel() == 1) & (np.linalg.norm((p0 - P.reshape(-1, 1, 2)).reshape(-1, 2), axis=1) < 1.0)
                    if ok.sum(): off = off + np.median(p1.reshape(-1, 2)[ok] - P[ok], 0)
                    P = p1.reshape(-1, 2)[ok]
                if len(P) < MIN_PTS:
                    P = seed(imgs[i], box, off); used += len(P)
                traj.append(off.copy())
            track[n, j] = (np.array(traj), used)
    sig, info = {}, {}
    for n, bs in boxes.items():
        d = np.mean([track[n, j][0] for j in range(len(bs))], 0); sig[n] = (d[:, 0].astype(float), d[:, 1].astype(float))
        info[n] = sum(track[n, j][1] for j in range(len(bs)))
    head = cfg["head"]; roll = None; eye_d = None
    if len(boxes[head]) == 2:
        c = [np.array(boxes[head][j][:2], float) / 2 + np.array(boxes[head][j][2:], float) / 2 + track[head, j][0] for j in (0, 1)]; v = c[1] - c[0]
        roll = np.degrees(np.arctan2(v[:, 1], v[:, 0])); roll = roll - roll[0]; eye_d = float(np.hypot(*v[0]))
    return ts, sig, roll, {"frames": len(imgs), "points": info, "eyeDist": eye_d, "size": list(imgs[0].shape[::-1])}


# ---------- パペット ----------
async def run_puppet(rev, points, ax_amp, hz, cycles, hold, model):
    import kf_lab as L
    from kf_cdp import Page
    L.use_model(model)
    T = L.tree(rev, model); rig = json.loads((T / "models" / model / "rig.json").read_text()); SP = rig["springs"]
    tilt = rig.get("auto", {}).get("follow", {}).get("tilt") or {"base": 0.25, "up": 0}
    items = [[l, x, y] for l, x, y, _ in points.values()]
    n_move, n_hold = int(round(cycles / hz * FPS)), int(round(hold * FPS))
    js = ("(()=>{const p=window.__kfq['mo'];p.releaseAll();p.auto=false;const I=%s,out=[];for(let i=0;i<60;i++)p.update(1/60);"
          "for(let i=0;i<%d;i++){const ax=i<%d?%f*Math.sin(i/60*2*Math.PI*%f):0;p.set('angleX',ax);p.set('angleY',0);p.set('angleZ',-ax*%f);p.update(1/60);"
          "out.push([I.map(([n,x,y])=>p.pointAt(n,x,y)),p.hairState()])}return out})()") % (json.dumps(items), n_move + n_hold, n_move, ax_amp, hz, tilt.get("base", 0.25))
    async with Page() as pg:
        with L.pinned(rev): await pg.puppet("mo")
        await pg.pose("mo")
        res = await pg.ev(js)
    P = np.array([[q[:2] for q in r[0]] for r in res]); H = [r[1] for r in res]
    sig = {}
    for i, (n, (l, x, y, sp)) in enumerate(points.items()):
        vx, vy = P[:, i, 0].copy(), P[:, i, 1].copy()
        if sp:      # 揺れものの振れ(毛先の横の px)を、根元からの高さの割合で足す(F20 の測り方と同じ)
            c = SP[sp]; fr = max(0, min(1, (y - c["rootY"]) / (c["tipY"] - c["rootY"]))) ** c["exp"]; vx = vx + np.array([h.get(sp, 0) for h in H]) * fr
        sig[n] = (vx - vx[0], vy - vy[0])
    t = np.arange(len(res)) / FPS
    return t, sig, {"angleX": ax_amp, "hz": hz, "cycles": cycles, "hold": hold, "angleZ": f"-angleX × {tilt.get('base', 0.25)}", "rev": L.short(rev)}


async def eye_geometry(rev, points, model):
    """あいの目と目の間 px と、angleX 1 あたりの目の真ん中の横の動き px"""
    import kf_lab as L
    from kf_cdp import Page
    L.use_model(model)
    l, r, c = points.get("画面左の目", AI4_POINTS["画面左の目"]), points.get("画面右の目", AI4_POINTS["画面右の目"]), points.get("目の真ん中", AI4_POINTS["目の真ん中"])
    async with Page() as pg:
        with L.pinned(rev): await pg.puppet("mo")
        a = await pg.points("mo", [l[:3], r[:3], c[:3]], {}); b = await pg.points("mo", [c[:3]], {"angleX": 0.3})
    return float(np.hypot(a[1][0] - a[0][0], a[1][1] - a[0][1])), float((b[0][0] - a[2][0]) / 0.3)


# ---------- 表 ----------
def table(rows, out, title):
    f = lambda v, p=2: "—" if v is None else f"{v:+.{p}f}"
    s = [f"### {title}", "", "頭: 横の振れ幅 {:.1f}px・縦 {:.1f}px・振り {:.2f} Hz・止まった {:.2f} 秒(長さ {:.2f} 秒)".format(out["頭の横の振れ幅px"], out["頭の縦の振れ幅px"], out["頭の振りHz"], out["頭が止まった秒"], out["長さ秒"])]
    if "かしげ±度" in out:
        s.append("かしげ: ±{:.1f}°・頭の横 1px あたり {:+.3f}°(縦 1px あたり {:+.3f}°)・遅れ {:+.2f} 秒・合い具合 {:.2f}".format(out["かしげ±度"], out["かしげ度/頭の横px"], out["かしげ度/頭の縦px"], out["かしげの遅れ秒"], out["かしげR2"]))
    s += ["", "| 所 | 横の比 | 遅れ 秒 | 合い具合 R² | 振れ幅 px | 行き過ぎ(振れ幅 ÷ 頭) | 止まった後の振れ幅 px | 揺れ残り 秒 | 縦の比(頭の縦) |", "|---|---|---|---|---|---|---|---|---|"]
    for n, r in rows.items():
        st = "—" if r["揺れ残り秒"] is None else (f"> {r['揺れ残り秒']:.2f}(終わりまで)" if r["終わりまで揺れている"] else f"{r['揺れ残り秒']:.2f}")
        s.append(f"| {n} | {f(r['横の比'])} | {r['遅れ秒']:.2f} | {r['R2']:.2f} | {r['振れ幅px']:.1f} | {r['行き過ぎ']:.2f} | {'—' if r['止まった後の振れ幅px'] is None else format(r['止まった後の振れ幅px'], '.1f')} | {st} | {f(r['縦: 頭の縦に対する比'])} |")
    return "\n".join(s)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--video", required=True)
    ap.add_argument("--regions", required=True)
    ap.add_argument("--rev", default="HEAD")
    ap.add_argument("--model", default=kf_model.NAME)
    ap.add_argument("--no-puppet", action="store_true")
    ap.add_argument("--hold", type=float, help="あいを止めてから測る秒(既定 = 動画の止まった後の長さ、3 秒以上)")
    ap.add_argument("--out", help="数字を書く先(拡張子なし。.md と .json を書く)")
    a = ap.parse_args()
    cfg = json.loads(Path(a.regions).read_text())
    t, sig, roll, vinfo = track_video(a.video, cfg)
    vrows, vout = analyze(t, sig, cfg["head"], roll)
    vout["目と目の間px"] = vinfo["eyeDist"]
    md = [f"# 動きの物差し: {Path(a.video).name}", "", f"動画: {vinfo['frames']} コマ・{vinfo['size'][0]}×{vinfo['size'][1]}・追えた点 " + "・".join(f"{k} {v}" for k, v in vinfo["points"].items()), "",
          table(vrows, vout, "参考動画(数字だけ。絵は保存しない)")]
    res = {"video": str(a.video), "regions": cfg, "video_info": vinfo, "video_head": vout, "video_rows": vrows}
    if not a.no_puppet:
        try:
            pts = {k: v for k, v in (cfg.get("puppet") or AI4_POINTS).items()}
            head = "目の真ん中" if "目の真ん中" in pts else next(iter(pts))
            eye_ai, per = asyncio.run(eye_geometry(a.rev, pts, a.model))
            ratio = vout["頭の横の振れ幅px"] / 2 / (vinfo["eyeDist"] or 120)
            ax_amp = min(1.0, ratio * eye_ai / max(1e-6, abs(per)))
            hz = vout["頭の振りHz"] or 1.0; cycles = int(np.clip(round(hz * vout["頭が止まった秒"]), 2, 8))
            hold = a.hold or max(3.0, vout["長さ秒"] - vout["頭が止まった秒"])
            pt, psig, pinfo = asyncio.run(run_puppet(a.rev, pts, ax_amp, hz, cycles, hold, a.model))
            L_, R_ = psig.get("画面左の目"), psig.get("画面右の目")
            proll = None
            if L_ is not None and R_ is not None:
                l0, r0 = pts["画面左の目"], pts["画面右の目"]
                proll = np.degrees(np.arctan2((r0[2] + R_[1]) - (l0[2] + L_[1]), (r0[1] + R_[0]) - (l0[1] + L_[0])))
            show = {k: v for k, v in psig.items() if k not in ("画面左の目", "画面右の目")}
            prows, pout = analyze(pt, show, head, proll)
            pinfo["目と目の間px"] = eye_ai; pinfo["頭の振れ ÷ 目と目の間(動画)"] = ratio
            md += ["", table(prows, pout, f"あい({pinfo['rev']})。同じ振り方 = angleX ±{ax_amp:.2f}(頭の振れ ÷ 目と目の間 = 動画の {ratio:.3f})・{hz:.2f} Hz × {cycles} 往復 → {hold:.1f} 秒止める・かしげ {pinfo['angleZ']}")]
            pairs = cfg.get("pairs") or []
            if pairs:
                md += ["", "### 並べた表(参考動画 / あい)", "", "| 所(動画 / あい) | 横の比 | 遅れ 秒 | 行き過ぎ | 止まった後の振れ幅 ÷ 頭の振れ幅 | 揺れ残り 秒 |", "|---|---|---|---|---|---|"]
                for vn, pn in pairs:
                    v, p = vrows.get(vn), prows.get(pn)
                    if not v or not p: continue
                    rest = lambda r, o: "—" if r["止まった後の振れ幅px"] is None else f"{r['止まった後の振れ幅px'] / o['頭の横の振れ幅px']:.2f}"
                    sec = lambda r: "—" if r["揺れ残り秒"] is None else (f">{r['揺れ残り秒']:.1f}" if r["終わりまで揺れている"] else f"{r['揺れ残り秒']:.2f}")
                    md.append(f"| {vn} / {pn} | {v['横の比']:+.2f} / {p['横の比']:+.2f} | {v['遅れ秒']:.2f} / {p['遅れ秒']:.2f} | {v['行き過ぎ']:.2f} / {p['行き過ぎ']:.2f} | {rest(v, vout)} / {rest(p, pout)} | {sec(v)} / {sec(p)} |")
                if "かしげ±度" in vout and "かしげ±度" in pout:
                    md.append(f"| かしげ(頭の横 1px あたり) | {vout['かしげ度/頭の横px']:+.3f}° / {pout['かしげ度/頭の横px']:+.3f}° | {vout['かしげの遅れ秒']:.2f} / {pout['かしげの遅れ秒']:.2f} | ±{vout['かしげ±度']:.1f}° / ±{pout['かしげ±度']:.1f}° | | |")
            res.update({"puppet": pinfo, "puppet_head": pout, "puppet_rows": prows})
        finally:
            import kf_lab as L
            L.cleanup()
    txt = "\n".join(md); print(txt)
    if a.out:
        o = Path(a.out); o.parent.mkdir(parents=True, exist_ok=True)
        o.with_suffix(".md").write_text(txt + "\n"); json.dump(res, open(o.with_suffix(".json"), "w"), ensure_ascii=False, indent=1, default=float)
        print("\n書いた:", o.with_suffix(".md"), o.with_suffix(".json"))


if __name__ == "__main__":
    main()
