#!/usr/bin/env python3
"""動きの参考動画を測る(じゅんが「この動きがいい」と送ってくれた、他人のモデルの動画 = 目のアップなど)。
落ち着いた姿(既定 = 最後のコマ)を基準に、「どれだけ動いて(量)・何秒で元へ戻り(時間)・跳ね返るか」を数字にする。

他の人のモデルの動画は数字だけ取る。絵や形は使わない・保存しない。確認用の絵(箱と塊を描いた基準のコマ)は、リポジトリの外の
フォルダにだけ書く(--out がリポジトリの中なら、数字の csv・md・json だけそこへ書き、絵は一時フォルダへ回す)。

  track <動画> --box 名前=x0,y0,x1,y1 [--box …]      基準のコマの箱の中身を型にして、全コマで位置を追う(matchTemplate。1/4px まで)
  blob  <動画> --hsv 名前=h0,h1,s0,v0[,s1,v1] [--hsv …] [--within 子=親[:上|:下]] [--near 名前=x0,y0,x1,y1]   色で拾った塊の 幅・高さ・中心・広さ
        h = 色相 0〜360°(h0 > h1 なら 0° をまたぐ)・s と v = 0〜255。s0 v0 = 下の限り、s1 v1 = 上の限り(暗い塊は v1、白い点は s1 で拾う)
        塊 = 基準のコマでいちばん広い塊(--near でだいたいの場所を渡すと、その中の画素がいちばん多い塊)。ほかのコマは、基準の箱の近くの塊
        --norm 子 = 子の明るさを「親の塊の、同じ行の明るさの中央値 = 200」に直してから拾う(上が暗く下が明るい虹彩の中の瞳孔。v1 160 = 同じ高さの虹彩の 8 割より暗い所)
        --within 子=親 = 親の塊の外周(凸)の中だけで子を拾う(:上 / :下 = 親の箱の上半分 / 下半分)。--within 親 だけなら、ほかの全部が子
  auto  <動画>      目のアップだと仮定して、虹彩・瞳孔・上の光・上まつげ(真ん中 / 目じり / 目頭)を自動で拾い、上の 2 つを流す。拾えない物は「拾えない」
                    (瞳孔は --norm で拾う。絵柄によっては暗い芯だけを拾い、量が小さめに出る = 確認用の絵で塊を見て、合わなければ blob に --hsv・--near を渡す)
  selftest          合成の動画(決めた式で動かした楕円と帯)を作って、入れた値と 15% 以内で合うか

共通: --ref-frame 最後|番号(基準のコマ)・--from 秒(それより前のコマは見ない。目が開く動画は「開いた後」から)・--scale 倍率(px をあいの px に直す)・--out フォルダ(既定 = 一時フォルダ)
コマの時刻は ffprobe の pts(可変フレームレートでもそのまま)。

測り方(名前 × 測った物ごと。ずれ = 基準のコマとの差。塊の幅・高さ・広さは 倍率 − 1):
  量         ずれがいちばん大きいコマの値(頂点)
  動き出し   頂点へ向かう、同じ向きのずれが しきい(頂点の 10%)を超えた最初のコマ
  戻る時間   頂点の後、ずれが しきい 以下に落ち着いた時刻(コマの間は直線で補う)− 動き出し。終わりまで落ち着かなければ「> 秒(終わりまで)」
  跳ね返り   頂点の後に、逆向きへ頂点の 12% 以上(2 コマ以上)行く = あり / 行かない = なし(じわっと戻る)
  ばねの目安 なし = zeta 1・hz ≒ 0.75 / 戻る時間。あり = 逆の山 ÷ 頂点 = r から zeta = −ln r / √(π² + ln² r)、山から逆の山までの秒 Δ から hz = 1 / (2Δ√(1 − zeta²))
             (目安。ai_rig の設定に入れたら、パペットの動きを測り直して合わせる)
  塊の幅・高さ = 塊の外周を塗りつぶした形の、横・縦の広がり(標準偏差 × 4 = 楕円なら直径。画素の段より細かく読める)。箱の幅・高さも csv に書く

使い方(ai_rig の中で):
  R="uv run -q --with opencv-python-headless --with numpy --with pillow python tools/kf_refmotion.py"
  $R auto <動画> [--scale 0.6] [--out <フォルダ>]
  $R track <動画> --box まつげの先=300,90,340,130 --from 0.3
  $R blob <動画> --hsv 虹彩=10,60,110,110 --hsv 瞳孔=0,360,0,0,255,90 --within 瞳孔=虹彩
  $R selftest
"""
import argparse, csv, json, math, subprocess, sys, tempfile
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parent.parent
FLOOR_PX, FLOOR_RATIO = 0.3, 0.015      # これより小さい頂点は「動かない」
SETTLE, BOUNCE = 0.10, 0.12             # 落ち着いた = 頂点の 10% 以下 / 跳ね返り = 逆向きへ頂点の 12% 以上


# ---------- 動画 ----------
def load(path):
    import cv2
    if not Path(path).is_file(): sys.exit(f"動画が無い: {path}")
    ts = np.array([float(x) for x in subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v", "-show_entries", "frame=pts_time", "-of", "csv=p=0", str(path)],
                                                    capture_output=True, text=True).stdout.replace(",", " ").split()])
    cap = cv2.VideoCapture(str(path)); imgs = []
    while True:
        ok, fr = cap.read()
        if not ok: break
        imgs.append(fr)
    if not imgs: sys.exit(f"コマが読めない: {path}")
    n = min(len(ts), len(imgs)); ts, imgs = ts[:n], imgs[:n]
    return ts - ts[0], imgs


def ref_index(s, n):
    if s in ("最後", "last", "-1"): return n - 1
    i = int(s)
    if not 0 <= i < n: sys.exit(f"--ref-frame {i} はコマの数({n})の外")
    return i


# ---------- 数字の物差し ----------
def measure(t, d, ok, floor):
    """d = ずれの列(基準のコマで 0)、ok = 使えるコマ。戻り = 量・時間・跳ね返り・ばねの目安"""
    idx = np.nonzero(ok & ~np.isnan(d))[0]
    if len(idx) < 3: return {"見えた": False}
    v, tt = d[idx], t[idx]; k = int(np.argmax(np.abs(v))); peak = float(v[k])
    if abs(peak) < floor: return {"見えた": True, "動いた": False, "頂点": peak}
    sg = 1 if peak > 0 else -1; u = v * sg; thr = max(SETTLE * abs(peak), floor)
    s = k
    while s > 0 and u[s - 1] > thr: s -= 1
    over = np.nonzero(np.abs(v[k:]) > thr)[0]; j = k + int(over[-1])
    if j >= len(v) - 1: settled, t_end = False, float(tt[-1])
    else:
        a, b = abs(v[j]), abs(v[j + 1]); settled = True
        t_end = float(tt[j] + (a - thr) / max(1e-9, a - b) * (tt[j + 1] - tt[j]))
    T = t_end - float(tt[s])
    opp = np.nonzero(u[k:] < -max(BOUNCE * abs(peak), floor))[0]
    out = {"見えた": True, "動いた": True, "頂点": peak, "頂点の秒": float(tt[k]), "動き出し秒": float(tt[s]), "戻る秒": T, "落ち着いた": settled,
           "しきい": thr, "粗い": bool(floor > SETTLE * abs(peak)), "跳ね返り": bool(len(opp) >= 2)}
    if out["跳ね返り"]:
        m = k + int(np.argmin(u[k:])); r = float(-u[m] / abs(peak)); z = -math.log(r) / math.hypot(math.pi, math.log(r)) if r < 1 else 0.0
        dt = float(tt[m] - tt[k])
        out.update({"逆の山÷頂点": r, "zeta": z, "hz": 1 / (2 * dt * math.sqrt(max(1e-6, 1 - z * z))) if dt > 0 else None})
    else:
        out.update({"zeta": 1.0, "hz": 0.75 / T if T > 0 else None})
    return out


# ---------- track ----------
def track(imgs, boxes, ref, search):
    """戻り = {名前: (dx, dy, 一致度) の列}。基準のコマの箱の中身を型に、箱の位置 ± search px を探す"""
    import cv2
    g = [cv2.cvtColor(f, cv2.COLOR_BGR2GRAY) for f in imgs]; H, W = g[0].shape; out = {}
    for name, (x0, y0, x1, y1) in boxes.items():
        x0, y0, x1, y1 = max(0, x0), max(0, y0), min(W, x1), min(H, y1)
        tpl = g[ref][y0:y1, x0:x1]
        if tpl.size == 0 or tpl.std() < 2: sys.exit(f"箱 {name} の中に模様が無い(追えない): {x0},{y0},{x1},{y1}")
        tu = cv2.resize(tpl, None, fx=4, fy=4, interpolation=cv2.INTER_CUBIC); rows = []
        for im in g:
            a, b, c, d = max(0, x0 - search), max(0, y0 - search), min(W, x1 + search), min(H, y1 + search)
            res = cv2.matchTemplate(im[b:d, a:c], tpl, cv2.TM_CCOEFF_NORMED); _, sc, _, loc = cv2.minMaxLoc(res)
            dx, dy = float(a + loc[0] - x0), float(b + loc[1] - y0)
            # 1/4px まで: まわり ±3px を 4 倍に引き伸ばして合わせ直し、山の頂を放物線で読む
            X, Y = int(x0 + dx), int(y0 + dy)
            if X - 3 >= 0 and Y - 3 >= 0 and X + (x1 - x0) + 3 <= W and Y + (y1 - y0) + 3 <= H:
                wu = cv2.resize(im[Y - 3:Y + (y1 - y0) + 3, X - 3:X + (x1 - x0) + 3], None, fx=4, fy=4, interpolation=cv2.INTER_CUBIC)
                r2 = cv2.matchTemplate(wu, tu, cv2.TM_CCOEFF_NORMED); _, _, _, (px, py) = cv2.minMaxLoc(r2)
                def sub(v, i):
                    if not 0 < i < len(v) - 1: return 0.0
                    den = v[i - 1] - 2 * v[i] + v[i + 1]
                    return 0.0 if abs(den) < 1e-9 else float(np.clip(0.5 * (v[i - 1] - v[i + 1]) / den, -0.5, 0.5))
                dx += (px + sub(r2[py, :], px) - 12) / 4; dy += (py + sub(r2[:, px], py) - 12) / 4
            rows.append((dx, dy, float(sc)))
        out[name] = np.array(rows)
    return out


# ---------- blob ----------
def parse_hsv(s):
    name, _, v = s.partition("=")
    p = [float(x) for x in v.split(",")]
    if len(p) not in (4, 6): sys.exit(f"--hsv は 名前=h0,h1,s0,v0[,s1,v1]: {s}")
    return name, p + [255, 255] if len(p) == 4 else p


def hsv_mask(hsv, spec):
    h0, h1, s0, v0, s1, v1 = spec; h = hsv[..., 0].astype(np.float32) * 2; s, v = hsv[..., 1], hsv[..., 2]
    hm = ((h >= h0) & (h <= h1)) if h0 <= h1 else ((h >= h0) | (h <= h1))
    return hm & (s >= s0) & (s <= s1) & (v >= v0) & (v <= v1)


def shape(comp):
    """塊(0/1 の絵)→ 外周を塗りつぶした形の 中心・幅・高さ(標準偏差 × 4)・箱・広さ・外周(凸)"""
    import cv2
    cs, _ = cv2.findContours(comp.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    c = max(cs, key=cv2.contourArea); fill = np.zeros(comp.shape, np.uint8); cv2.drawContours(fill, [c], -1, 1, -1)
    m = cv2.moments(fill, binaryImage=True); x, y, w, h = cv2.boundingRect(c)
    return {"cx": m["m10"] / m["m00"], "cy": m["m01"] / m["m00"], "w": 4 * math.sqrt(m["mu20"] / m["m00"]), "h": 4 * math.sqrt(m["mu02"] / m["m00"]),
            "bx": x, "by": y, "bw": w, "bh": h, "area": m["m00"], "hull": cv2.convexHull(c)}


def pick(mask, near):
    """いちばん広い塊。near(基準のコマの箱)があれば、それを 25% 広げた箱の中の画素がいちばん多い塊"""
    import cv2
    n, lab, st, _ = cv2.connectedComponentsWithStats(mask.astype(np.uint8), 8)
    if n < 2: return None
    if near is None: cnt = st[:, 4].copy()
    else:
        nx, ny, nw, nh = near; mx, my = int(0.25 * nw) + 1, int(0.25 * nh) + 1
        cnt = np.bincount(lab[max(0, ny - my):ny + nh + my, max(0, nx - mx):nx + nw + mx].ravel(), minlength=n)
    cnt[0] = 0; i = int(np.argmax(cnt))
    return shape(lab == i) if cnt[i] >= 6 else None


def row_norm(V, inside):
    """明るさを、行ごとに「inside の中の中央値 = 200」に直す(虹彩の縦の濃淡を消して、同じ高さのまわりより暗い所を拾う)"""
    out = V.astype(np.float32).copy()
    for y in np.nonzero(inside.any(1))[0]: out[y] *= 200.0 / max(1.0, float(np.median(V[y][inside[y]])))
    return np.clip(out, 0, 255)


def blobs(imgs, specs, within, ref, seeds=None, norm=()):
    """戻り = {名前: コマごとの shape(見えない = None)}。親 → 子の順に拾う。seeds = {名前: 基準のコマでのだいたいの箱 x,y,w,h}(無ければいちばん広い塊)。
    norm = 明るさを row_norm(親の塊の行ごとの中央値 = 200)に直してから拾う子の名前"""
    import cv2
    order = [n for n in specs if n not in within] + [n for n in specs if n in within]
    for n, (p, _) in within.items():
        if p not in specs or p in within: sys.exit(f"--within の親 {p} は、--hsv で拾う(親を持たない)名前にする")
    def one(img, near):
        hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV); got = {}
        for n in order:
            m = hsv_mask(hsv, specs[n])
            if n in within:
                p, half = within[n]; par = got.get(p)
                if par is None: got[n] = None; continue
                lim = np.zeros(m.shape, np.uint8); cv2.fillConvexPoly(lim, par["hull"], 1)
                if n in norm:
                    h2 = hsv.copy(); h2[..., 2] = row_norm(hsv[..., 2], lim > 0).astype(np.uint8); m = hsv_mask(h2, specs[n])
                mid = int(round(par["by"] + par["bh"] / 2))
                if half == "上": lim[mid:] = 0
                if half == "下": lim[:mid] = 0
                m = m & (lim > 0)
            got[n] = pick(m, near.get(n) if near else None)
        return got
    r = one(imgs[ref], seeds)
    for n in order:
        if r[n] is None: sys.exit(f"基準のコマで {n} が拾えない(--hsv の範囲を見直す)")
    near = {n: (r[n]["bx"], r[n]["by"], r[n]["bw"], r[n]["bh"]) for n in order}
    fr = [one(im, near) for im in imgs]
    return {n: [f[n] for f in fr] for n in specs}


# ---------- 表 ----------
def row(name, what, unit, m, scale):
    """unit = '倍'(頂点 + 1 を倍率で書く)か 'px'"""
    if not m.get("見えた"): return [name, what, "拾えない(使えるコマが足りない)", "", "", "", "", ""]
    amt = (lambda p: f"{1 + p:.2f} 倍") if unit == "倍" else (lambda p: f"{p:+.1f}px")
    ai = "—" if unit == "倍" or scale is None else f"{m['頂点'] * scale:+.1f}px"
    if not m["動いた"]: return [name, what, f"動かない(いちばん大きくて {amt(m['頂点'])})", ai, "", "", "", ""]
    T = f"{m['戻る秒']:.2f}" if m["落ち着いた"] else f"> {m['戻る秒']:.2f}(終わりまで)"
    if m["粗い"]: T += "(小さい動き = 粗い)"
    hz = "—" if m["hz"] is None else f"{m['hz']:.1f}"
    bn = f"あり(逆へ頂点の {m['逆の山÷頂点'] * 100:.0f}%)" if m["跳ね返り"] else "なし(じわっと戻る)"
    return [name, what, amt(m["頂点"]), ai, f"{m['動き出し秒']:.2f} → {m['頂点の秒']:.2f}", T, bn, f"zeta {m['zeta']:.2f}・hz ≒ {hz}"]


def report(video, t, ref, t_from, scale, tr, bl, notes, out, imgs, boxes):
    ok = t >= t_from - 1e-9; rows, res = [], {}
    for n, a in tr.items():
        good = ok & (a[:, 2] >= ARGS.min_score)
        for what, col in (("位置の横(右 +)", 0), ("位置の縦(下 +)", 1)):
            m = measure(t, a[:, col], good, FLOOR_PX); rows.append(row(n, what, "px", m, scale)); res[f"{n}/{what}"] = m
    for n, fr in bl.items():
        r0 = fr[ref]; seen = np.array([f is not None for f in fr]); col = lambda k: np.array([np.nan if f is None else f[k] for f in fr], float)
        for what, d, unit in (("幅", col("w") / r0["w"] - 1, "倍"), ("高さ", col("h") / r0["h"] - 1, "倍"), ("広さ", col("area") / r0["area"] - 1, "倍"),
                              ("中心の横(右 +)", col("cx") - r0["cx"], "px"), ("中心の縦(下 +)", col("cy") - r0["cy"], "px")):
            m = measure(t, d, ok & seen, FLOOR_RATIO if unit == "倍" else FLOOR_PX); rows.append(row(n, what, unit, m, scale)); res[f"{n}/{what}"] = m
    head = ["名前", "測った物", "量(頂点。基準 = 落ち着いた姿)", "あいの px" + ("" if scale is None else f"(× {scale:g})"), "動き出し → 頂点 秒", "元へ戻るまで 秒", "跳ね返り", "ばねの目安"]
    md = [f"# 動きの参考: {Path(video).name}", "",
          f"{len(t)} コマ・{imgs[0].shape[1]}×{imgs[0].shape[0]}・長さ {t[-1]:.2f} 秒・基準のコマ {ref}({t[ref]:.2f} 秒)・見るのは {t_from:.2f} 秒から。他の人のモデルの動画 = 数字だけ(絵は残さない)", ""]
    md += ["- " + s for s in notes] + ([""] if notes else [])
    md += ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)] + ["| " + " | ".join(r) + " |" for r in rows]
    md += ["", f"量 = ずれがいちばん大きいコマの値(塊の幅・高さ・広さは基準に対する倍率、位置は px)。戻るまで = ずれが頂点の {SETTLE * 100:.0f}% 以下に落ち着いた時刻 − 動き出し。",
           "ばねの目安は目安(跳ね返りなし = zeta 1・hz ≒ 0.75 ÷ 戻る秒 / あり = 逆の山の大きさと間隔から)。設定に入れたら、パペットの動きを測り直して合わせる。"]
    txt = "\n".join(md); print(txt)
    out.mkdir(parents=True, exist_ok=True)
    (out / "report.md").write_text(txt + "\n")
    json.dump({"video": str(video), "ref_frame": ref, "from": t_from, "scale": scale, "boxes": boxes, "notes": notes, "rows": res}, open(out / "report.json", "w"), ensure_ascii=False, indent=1, default=float)
    if tr:
        with open(out / "track.csv", "w", newline="") as f:
            w = csv.writer(f); w.writerow(["frame", "t", "name", "dx", "dy", "score"])
            for n, a in tr.items():
                for i, (dx, dy, sc) in enumerate(a): w.writerow([i, f"{t[i]:.4f}", n, f"{dx:.2f}", f"{dy:.2f}", f"{sc:.3f}"])
    if bl:
        with open(out / "blob.csv", "w", newline="") as f:
            w = csv.writer(f); w.writerow(["frame", "t", "name", "found", "cx", "cy", "w", "h", "box_w", "box_h", "area", "w_ratio", "h_ratio", "area_ratio"])
            for n, fr in bl.items():
                r0 = fr[ref]
                for i, s in enumerate(fr):
                    w.writerow([i, f"{t[i]:.4f}", n, 0] if s is None else [i, f"{t[i]:.4f}", n, 1, f"{s['cx']:.2f}", f"{s['cy']:.2f}", f"{s['w']:.2f}", f"{s['h']:.2f}", s["bw"], s["bh"], int(s["area"]),
                                                                           f"{s['w'] / r0['w']:.3f}", f"{s['h'] / r0['h']:.3f}", f"{s['area'] / r0['area']:.3f}"])
    pic = check_picture(out, imgs[ref], boxes, {n: fr[ref] for n, fr in bl.items()})
    print(f"\n書いた(数字): {out}/report.md・report.json" + ("・track.csv" if tr else "") + ("・blob.csv" if bl else ""))
    print(f"確認用の絵(見たら捨てる。リポジトリに入れない): {pic}")
    return res


def check_picture(out, img, boxes, shapes):
    """基準のコマに箱(緑)と塊の外周(水色)を描いた絵。リポジトリの中へは書かない(一時フォルダへ回す)"""
    import cv2
    d = out if REPO not in out.resolve().parents and out.resolve() != REPO else Path(tempfile.mkdtemp(prefix="kf_refmotion_pic_"))
    im = cv2.resize(img, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC)
    for i, (n, (x0, y0, x1, y1)) in enumerate(boxes.items()):
        cv2.rectangle(im, (2 * x0, 2 * y0), (2 * x1, 2 * y1), (0, 220, 0), 1); cv2.putText(im, f"box{i}", (2 * x0, max(10, 2 * y0 - 3)), cv2.FONT_HERSHEY_SIMPLEX, 0.4, (0, 220, 0), 1)
    for i, (n, s) in enumerate(shapes.items()):
        if s is not None: cv2.polylines(im, [s["hull"] * 2], True, (255, 200, 0), 1); cv2.putText(im, f"blob{i}", (int(2 * s["cx"]) - 14, int(2 * s["cy"])), cv2.FONT_HERSHEY_SIMPLEX, 0.4, (255, 200, 0), 1)
    cv2.imwrite(str(d / "check_ref.png"), im)
    return d / "check_ref.png"


# ---------- auto(目のアップ) ----------
def auto_detect(img):
    """基準のコマから、色の範囲(虹彩・瞳孔・上の光)と箱(上まつげ)を決める。戻り = (specs, within, boxes, notes, seeds)。拾えない物は notes に書いて入れない"""
    import cv2
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV); H, W = hsv.shape[:2]; S, V = hsv[..., 1], hsv[..., 2]; notes = []
    # 虹彩 = いちばん大きい、彩度の高い塊(画面の縁に付く物 = 髪・服 と、いびつな物は外す)
    best = None
    for s0 in (150, 120, 90):
        m = cv2.morphologyEx(((S >= s0) & (V >= 110)).astype(np.uint8), cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
        n, lab, st, _ = cv2.connectedComponentsWithStats(m, 8)
        for i in range(1, n):
            x, y, w, h, a = st[i]
            if a < 0.01 * H * W or x <= 1 or y <= 1 or x + w >= W - 1 or y + h >= H - 1: continue
            sh = shape(lab == i); sol = sh["area"] / max(1.0, cv2.contourArea(sh["hull"]))
            if sol >= 0.8 and 0.4 < w / h < 2.5 and (best is None or sh["area"] > best[0]["area"]): best = (sh, lab == i, s0)
        if best: break
    if best is None:
        return {}, {}, {}, ["虹彩: 拾えない(彩度の高い、まとまった塊が無い。blob に --hsv を渡して拾う)", "瞳孔・上の光・上まつげ: 拾えない(虹彩が基準なので)"], {}
    ir, comp, s0 = best
    hh = hsv[..., 0][comp].astype(np.float32) * 2; c = math.degrees(math.atan2(np.sin(np.radians(hh)).mean(), np.cos(np.radians(hh)).mean())) % 360
    rel = (hh - c + 180) % 360 - 180; h0, h1 = (c + np.percentile(rel, 1) - 8) % 360, (c + np.percentile(rel, 99) + 8) % 360
    specs = {"虹彩": [round(h0), round(h1), s0 * 0.85, 100, 255, 255]}; within = {}; seeds = {"虹彩": (ir["bx"], ir["by"], ir["bw"], ir["bh"])}
    notes.append(f"虹彩: 色相 {h0:.0f}〜{h1:.0f}°・彩度 {s0 * 0.85:.0f} 以上の塊(中心 {ir['cx']:.0f},{ir['cy']:.0f}・幅 {ir['w']:.0f}・高さ {ir['h']:.0f}px)")
    hull = np.zeros((H, W), np.uint8); cv2.fillConvexPoly(hull, ir["hull"], 1)
    k = max(3, int(0.08 * ir["bw"])) | 1; inner = cv2.erode(hull, np.ones((k, k), np.uint8)) > 0
    # 瞳孔 = 虹彩の真ん中の暗い塊。明るさのしきいを下から上げていき、真ん中の塊が「まとまった形」でいる範囲の真ん中をしきいにする
    # (上げすぎると、まわりの暗い模様や上の影とつながって、形がいびつになる)
    Vn = row_norm(V, hull > 0); vin = Vn[inner]; lo, med = float(vin.min()), 200.0; good = []
    for thr in np.linspace(lo, med, 26)[1:-1]:
        n, lab, st, cen = cv2.connectedComponentsWithStats(((Vn <= thr) & inner).astype(np.uint8), 8)
        for i in range(1, n):
            a = st[i][4]; dist = math.hypot((cen[i][0] - ir["cx"]) / ir["bw"], (cen[i][1] - ir["cy"]) / ir["bh"])
            if not (0.015 * ir["area"] <= a <= 0.3 * ir["area"] and dist < 0.25): continue
            sh = shape(lab == i)
            if sh["area"] / max(1.0, cv2.contourArea(sh["hull"])) >= 0.85: good.append((float(thr), a, (sh["bx"], sh["by"], sh["bw"], sh["bh"]))); break
    if good and med - lo >= 25:
        thr, a, seeds["瞳孔"] = good[len(good) // 2]
        specs["瞳孔"] = [0, 360, 0, 0, 255, thr]; within["瞳孔"] = ("虹彩", None)
        notes.append(f"瞳孔: 虹彩の中の、同じ高さの虹彩の明るさの {thr / 2:.0f}% 以下の塊(--norm。広さ = 虹彩の {a / ir['area'] * 100:.0f}%。まとまった形でいるしきい {good[0][0]:.0f}〜{good[-1][0]:.0f} の真ん中)。暗い模様がつながって入る事がある = 確認用の絵を見る")
    else: notes.append("瞳孔: 拾えない(虹彩の真ん中に、まわりよりはっきり暗い、まとまった塊が無い)")
    # 上の光 = 虹彩の上半分の白い点
    up = hull.copy(); up[int(round(ir["by"] + ir["bh"] / 2)):] = 0
    n, lab, st, _ = cv2.connectedComponentsWithStats(((S <= 90) & (V >= 200) & (up > 0)).astype(np.uint8), 8)
    big = max((st[i][4] for i in range(1, n)), default=0)
    if big >= max(6, 0.003 * ir["area"]):
        specs["上の光"] = [0, 360, 0, 200, 90, 255]; within["上の光"] = ("虹彩", "上")
        notes.append(f"上の光: 虹彩の上半分の、彩度 90 以下・明るさ 200 以上の点(広さ {big}px)")
    else: notes.append("上の光: 拾えない(虹彩の上半分に白い点が無い)")
    # 上まつげ = 虹彩の上の暗い帯。真ん中 = 虹彩の真ん中の列で、虹彩の上の縁にいちばん近い暗い所 / 端 = 帯を左右へたどった先
    g = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY); w, h = ir["bw"], ir["bh"]; cx = int(round(ir["cx"])); top = ir["by"]; boxes = {}
    xa, xb, ya, yb = max(0, int(cx - 1.3 * w)), min(W, int(cx + 1.3 * w)), max(0, int(top - 0.8 * h)), min(H, int(top + 0.3 * h))
    if yb - ya < 8: return specs, within, boxes, notes + ["上まつげ: 拾えない(虹彩の上に場所が無い)"], seeds
    dthr, _ = cv2.threshold(g[ya:yb, xa:xb], 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU); dark = (g <= min(dthr, 110)) & ~comp
    mid = np.nonzero(dark[ya:yb, max(0, cx - int(0.2 * w)):cx + int(0.2 * w)].mean(1) > 0.5)[0]
    if not len(mid): return specs, within, boxes, notes + ["上まつげ: 拾えない(虹彩の上に暗い帯が無い)"], seeds
    runs = np.split(mid, np.nonzero(np.diff(mid) > 2)[0] + 1); run = min(runs, key=lambda r: abs(ya + r[-1] - top)); y0, y1 = ya + int(run[0]), ya + int(run[-1])
    boxes["上まつげの真ん中"] = [cx - int(0.22 * w), max(0, y0 - 5), cx + int(0.22 * w), min(H, y1 + 6)]
    notes.append(f"上まつげの真ん中: 虹彩の真上の暗い帯(縦 {y0}〜{y1}px)を箱に")
    band = dark[max(0, y0 - int(0.5 * h)):min(H, y1 + int(0.5 * h))]; cols = band.any(0); ends = {}
    for side, step in (("左", -1), ("右", 1)):
        x, gap = cx, 0
        while xa < x + step < xb - 1 and gap <= 3:
            x += step; gap = 0 if cols[x] else gap + 1
        x -= step * gap
        ends[side] = None if (x <= xa + 4 or x >= xb - 5) else x
    ext = {s: abs(x - cx) for s, x in ends.items() if x is not None}
    if len(ext) == 2 and abs(ext["左"] - ext["右"]) >= 0.1 * w: tail = max(ext, key=ext.get); label = {tail: "目じり", ("左" if tail == "右" else "右"): "目頭"}
    else: label = {"左": "左の端", "右": "右の端"}
    for side, x in ends.items():
        nm = f"上まつげの{label[side]}" if len(ext) == 2 and label[side] in ("目じり", "目頭") else f"上まつげの{side}の端"
        if x is None: notes.append(f"{nm}: 拾えない(暗い帯が、探す範囲の端まで続く = 髪の線か画面の縁につながっている。track に --box を渡して測る)"); continue
        ys = np.nonzero(band[:, min(x, x - (1 if side == "右" else -1) * 3):max(x, x - (1 if side == "右" else -1) * 3) + 1].any(1))[0]
        yc = max(0, y0 - int(0.5 * h)) + int(ys.mean()); r = max(8, int(0.16 * w)); xc = x - (1 if side == "右" else -1) * int(0.5 * r)
        boxes[nm] = [max(0, xc - r), max(0, yc - r), min(W, xc + r), min(H, yc + r)]
        notes.append(f"{nm}: 帯を{side}へたどった先({x},{yc})のまわりを箱に" + ("" if "目" in nm else "(左右の長さの差が小さく、目じり・目頭は決められない)"))
    return specs, within, boxes, notes, seeds


def open_time(t, fr, ref):
    """目が開いた時刻 = 虹彩の見えている高さ(箱)が、基準の 97% に届いた最初のコマ(それより後は、85% より下がらない)"""
    h = np.array([0 if f is None else f["bh"] for f in fr], float) / fr[ref]["bh"]
    low = np.nonzero(h < 0.85)[0]; a = int(low[-1]) + 1 if len(low) else 0
    hit = np.nonzero(h[a:] >= 0.97)[0]
    return float(t[a + int(hit[0])]) if len(hit) else float(t[a])


# ---------- selftest(合成の動画) ----------
SYN = {"t0": 0.2, "fps": 60, "sec": 1.5, "size": (384, 308),
       "iris_w": (-0.20, 0.40, 0), "pupil_h": (0.25, 0.15, 2.2), "lash_dy": (-6.0, 0.60, 0), "tail": (-8.0, 0.12, 2.5)}   # (量, 秒, 揺れ Hz。Hz 0 = 「秒」で 10% まで戻る / Hz あり = 「秒」が減る時定数)


def syn_value(key, tau):
    a, sec, hz = SYN[key]
    if tau < 0: return 0.0
    return a * math.exp(-tau * math.log(10) / sec) if hz == 0 else a * math.exp(-tau / sec) * math.cos(2 * math.pi * hz * tau)


def syn_video(path):
    from PIL import Image, ImageDraw
    W, H = SYN["size"]; K = 4; n = int(SYN["sec"] * SYN["fps"])
    ff = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(SYN["fps"]), "-i", "-",
                           "-c:v", "libx264", "-crf", "8", "-pix_fmt", "yuv420p", str(path)], stdin=subprocess.PIPE)
    for i in range(n):
        tau = i / SYN["fps"] - SYN["t0"]; im = Image.new("RGB", (W * K, H * K), "white"); d = ImageDraw.Draw(im)
        E = lambda cx, cy, rx, ry, col: d.ellipse([(cx - rx) * K, (cy - ry) * K, (cx + rx) * K, (cy + ry) * K], fill=col)
        E(192, 180, 60 * (1 + syn_value("iris_w", tau)), 70, (240, 150, 30))                     # 虹彩(幅が変わる)
        E(192, 180, 20, 28 * (1 + syn_value("pupil_h", tau)), (40, 20, 10))                     # 瞳孔(高さが跳ね返る)
        E(172, 140, 9, 9, (255, 255, 255))                                                       # 上の光(動かない)
        dy = syn_value("lash_dy", tau)                                                           # 上まつげ(上へ → じわっと戻る)。毛を 4 本
        d.polygon([(x * K, (y + dy) * K) for x, y in ((100, 96), (150, 82), (235, 82), (285, 96), (285, 104), (235, 92), (150, 92), (100, 104))], fill=(20, 10, 10))
        for x in (160, 185, 205, 228): d.polygon([((x - 4) * K, (84 + dy) * K), ((x + 4) * K, (84 + dy) * K), ((x + 2) * K, (70 + dy) * K)], fill=(20, 10, 10))
        v = syn_value("tail", tau)                                                               # 毛先の端(内側と上へ → 跳ね返る)。まつげと別の形
        d.polygon([((x + v) * K, (y + v) * K) for x, y in ((305, 112), (340, 100), (332, 120), (318, 128))], fill=(20, 10, 10))
        ff.stdin.write(im.resize((W, H), Image.BOX).tobytes())
    ff.stdin.close()
    if ff.wait() != 0: sys.exit("ffmpeg が合成の動画を書けなかった")


def syn_expect(key):
    """入れた式を細かく刻んで、道具と同じ決まり(頂点の 10%・逆へ 12%)で読んだ 量・戻る秒・跳ね返り"""
    tau = np.arange(0, SYN["sec"] - SYN["t0"], 1e-4); v = np.array([syn_value(key, x) for x in tau]); a = SYN[key][0]
    last = np.nonzero(np.abs(v) > SETTLE * abs(a))[0][-1]
    return a, float(tau[last]), bool((v * np.sign(a) < -BOUNCE * abs(a)).any())


def selftest():
    d = Path(tempfile.mkdtemp(prefix="kf_refmotion_selftest_")); vid = d / "synthetic_eye.mp4"; syn_video(vid)
    t, imgs = load(vid); ref = len(imgs) - 1
    boxes = {"上まつげの真ん中": [150, 62, 240, 98], "毛先の端": [298, 92, 348, 134]}
    specs = dict([parse_hsv("虹彩=15,50,120,120"), parse_hsv("瞳孔=0,360,0,0,255,90")]); within = {"瞳孔": ("虹彩", None)}
    print(f"合成の動画: {vid}({len(imgs)} コマ・{SYN['fps']}fps・{t[-1]:.2f} 秒。動き出し {SYN['t0']} 秒)\n")
    res = report(vid, t, ref, 0.0, None, track(imgs, boxes, ref, ARGS.search), blobs(imgs, specs, within, ref), ["selftest: 箱と色の範囲は手で渡した"], d / "manual", imgs, boxes)
    checks = [("虹彩/幅", "iris_w"), ("瞳孔/高さ", "pupil_h"), ("上まつげの真ん中/位置の縦(下 +)", "lash_dy"), ("毛先の端/位置の横(右 +)", "tail"), ("毛先の端/位置の縦(下 +)", "tail")]
    print("\n## selftest: 入れた値 と 道具の読み(15% 以内で合格)\n\n| 物 | 量: 入れた / 読み | 戻る秒: 入れた / 読み | 動き出し: 入れた / 読み | 跳ね返り: 入れた / 読み | 判定 |\n|---|---|---|---|---|---|")
    bad = 0
    for name, key in checks:
        a, T, bn = syn_expect(key); m = res[name]
        if not m.get("動いた"): print(f"| {name} | {a:+.2f} / 読めない | | | | 不合格 |"); bad += 1; continue
        ok = abs(m["頂点"] - a) <= 0.15 * abs(a) and abs(m["戻る秒"] - T) <= 0.15 * T and m["落ち着いた"] and m["跳ね返り"] == bn and abs(m["動き出し秒"] - SYN["t0"]) <= 1.5 / SYN["fps"]
        bad += not ok; yn = lambda b: "あり" if b else "なし"
        print(f"| {name} | {a:+.2f} / {m['頂点']:+.2f}({(m['頂点'] / a - 1) * 100:+.0f}%) | {T:.2f} / {m['戻る秒']:.2f}({(m['戻る秒'] / T - 1) * 100:+.0f}%) | {SYN['t0']:.2f} / {m['動き出し秒']:.2f} | {yn(bn)} / {yn(m['跳ね返り'])} | {'合格' if ok else '不合格'} |")
    # 動かない物を「動いた」と言わないか(まつげの真ん中の横・虹彩の高さ)
    for name in ("上まつげの真ん中/位置の横(右 +)", "虹彩/高さ"):
        still = not res[name].get("動いた"); bad += not still
        print(f"| {name} | 動かない / {'動かない' if still else '動いた(' + format(res[name]['頂点'], '+.2f') + ')'} | | | | {'合格' if still else '不合格'} |")
    # auto が同じ動画で、虹彩・瞳孔・上の光・まつげを自分で拾えるか
    print("\n## selftest: auto(同じ合成の動画を、箱と色を渡さずに)\n")
    ares = run_auto(vid, t, imgs, ref, None, d / "auto")
    print("\n| 物 | 量: 入れた / auto の読み | 戻る秒: 入れた / auto の読み | 判定 |\n|---|---|---|---|")
    for name, key in (("虹彩/幅", "iris_w"), ("瞳孔/高さ", "pupil_h"), ("上まつげの真ん中/位置の縦(下 +)", "lash_dy")):
        a, T, bn = syn_expect(key); m = ares.get(name) or {}
        ok = bool(m.get("動いた")) and abs(m["頂点"] - a) <= 0.15 * abs(a) and abs(m["戻る秒"] - T) <= 0.15 * T and m["跳ね返り"] == bn; bad += not ok
        print(f"| {name} | {a:+.2f} / " + (f"{m['頂点']:+.2f} | {T:.2f} / {m['戻る秒']:.2f}" if m.get("動いた") else "読めない | ") + f" | {'合格' if ok else '不合格'} |")
    print(f"\nselftest: {'全部合格' if not bad else f'不合格 {bad} 個'}")
    sys.exit(1 if bad else 0)


# ---------- 入口 ----------
def run_auto(video, t, imgs, ref, scale, out):
    specs, within, boxes, notes, seeds = auto_detect(imgs[ref])
    bl = blobs(imgs, specs, within, ref, seeds, ("瞳孔",)) if specs else {}
    t_from = ARGS.t_from
    if t_from is None:
        t_from = open_time(t, bl["虹彩"], ref) if bl else 0.0
        notes.append(f"見はじめ: {t_from:.2f} 秒(虹彩の見えている高さが、基準の 97% に届いたコマ = 目が開いた時。--from で変えられる)")
    return report(video, t, ref, t_from, scale, track(imgs, boxes, ref, ARGS.search) if boxes else {}, bl, notes, out, imgs, boxes)


def main():
    global ARGS
    ap = argparse.ArgumentParser(description="動きの参考動画を測る(数字だけ。絵は残さない)")
    ap.add_argument("cmd", choices=["track", "blob", "auto", "selftest"])
    ap.add_argument("video", nargs="?")
    ap.add_argument("--box", action="append", default=[], help="名前=x0,y0,x1,y1(基準のコマの座標)")
    ap.add_argument("--hsv", action="append", default=[], help="名前=h0,h1,s0,v0[,s1,v1](h = 0〜360°、s v = 0〜255)")
    ap.add_argument("--within", action="append", default=[], help="子=親[:上|:下](親の塊の外周の中だけで拾う)。親 だけなら、ほかの全部が子")
    ap.add_argument("--near", action="append", default=[], help="blob: 名前=x0,y0,x1,y1(基準のコマで、その塊のだいたいの場所。無ければいちばん広い塊)")
    ap.add_argument("--norm", action="append", default=[], help="blob: この子は、明るさを「親の塊の同じ行の中央値 = 200」に直してから拾う(auto の瞳孔はこれ)")
    ap.add_argument("--ref-frame", default="最後", help="基準のコマ(最後 / 番号)")
    ap.add_argument("--from", dest="t_from", type=float, help="この秒より前のコマは見ない(既定 0。auto は目が開いた時)")
    ap.add_argument("--scale", type=float, help="px に掛ける倍率(あいの px に直す。例: あいの虹彩の幅 ÷ 動画の虹彩の幅)")
    ap.add_argument("--search", type=int, default=32, help="track: 箱の位置から探す幅 px")
    ap.add_argument("--min-score", type=float, default=0.5, help="track: 一致度がこれより下のコマは使わない")
    ap.add_argument("--out", help="数字を書くフォルダ(既定 = 一時フォルダ。絵はリポジトリの中へは書かない)")
    ARGS = a = ap.parse_args()
    if a.cmd == "selftest": selftest()
    if not a.video: ap.error("動画を渡す")
    out = Path(a.out) if a.out else Path(tempfile.mkdtemp(prefix="kf_refmotion_"))
    t, imgs = load(a.video); ref = ref_index(a.ref_frame, len(imgs))
    if a.cmd == "auto": run_auto(a.video, t, imgs, ref, a.scale, out); return
    t_from = a.t_from or 0.0
    if a.cmd == "track":
        if not a.box: ap.error("track には --box 名前=x0,y0,x1,y1")
        boxes = {}
        for s in a.box:
            n, _, v = s.partition("="); p = [int(round(float(x))) for x in v.split(",")]
            if len(p) != 4 or p[2] <= p[0] or p[3] <= p[1]: ap.error(f"--box は 名前=x0,y0,x1,y1: {s}")
            boxes[n] = p
        report(a.video, t, ref, t_from, a.scale, track(imgs, boxes, ref, a.search), {}, [], out, imgs, boxes)
    else:
        if not a.hsv: ap.error("blob には --hsv 名前=h0,h1,s0,v0")
        specs = dict(parse_hsv(s) for s in a.hsv); within = {}
        for s in a.within:
            c, eq, p = s.partition("="); p, _, half = (p if eq else c).partition(":")
            for n in ([c] if eq else [n for n in specs if n != p]): within[n] = (p, half or None)
        seeds = {}
        for s in a.near:
            n, _, v = s.partition("="); p = [int(round(float(x))) for x in v.split(",")]; seeds[n] = (p[0], p[1], p[2] - p[0], p[3] - p[1])
        report(a.video, t, ref, t_from, a.scale, {}, blobs(imgs, specs, within, ref, seeds, a.norm), [], out, imgs, {})


if __name__ == "__main__":
    main()
