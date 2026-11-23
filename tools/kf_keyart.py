#!/usr/bin/env python3
"""絵つなぎリグの最初の実験(docs/ideas/2026-11-24-next-rig.md の 9 章「実験 ①: 抜いたコマを当てる」)。

肘 0〜160 度・20 度きざみの生成シート(source/arm_sheet/elbow2/sheet.png。3×3・1 コマ 418px)を、
「キー絵 + 間を計算でつなぐ」で当てられるかを測る。models/ と runtime/ は読むだけ(今のあいは変えない)。

座標は全部「合わせたコマの px」(418px のコマを、見本 ref.png の画角に合わせた物。キャラの px = コマの px × 1000/418 − (260, −140))。

コマンド(順に流す。all = align → now → measure → score → sheet → video):
  align    9 コマを、動いていない体(胴 + 顔 + 反対の腕)で見本に合わせる。コマごとの ずれ・倍率 の表。sheet_b.png があれば同じに合わせる
  floor-gen 同じ頼み方(prompt.txt + ref.png + guide.png)で、シートをもう 1 枚だけ生成して sheet_b.png に置く(無料の Codex。sheet_b.png があれば何もしない)
  now      今の腕(AI_RIG_MODEL のキャラ。髪を隠し、armR_shoulder 60・armR_elbow 0〜160 を 1 度ずつ)を、同じ画角で撮る(Chrome 9477 と serve.py 8791 が要る)。
           姿を寄せて比べる用に、肩 40〜80 × 肘 0〜160(5 度おき)も撮る
  measure  コマごとの「姿の表」: 腕の切り出し・関節(肩・肘・手首)の実際の位置と頼んだ位置との差・上腕と前腕の長さ・太さの線 22 か所・肘の外側の角の丸さ。印を重ねた絵
  score    つなぐ(キーから間のコマを作る)→ 答え合わせ(つないだ腕 / 今の腕 / 床)→ キーの細かさ → 判定。表は docs/qa/cubism/keyart_elbow_report.md
  sheet    止めたコマを 10 度きざみで横に並べた絵(上 = 今の腕・中 = つないだ腕 (a) 1 回で乗り換え・下 = (b) 重ねる)
  video    0 → 160 → 0 度を曲げる動画(左 = 今の腕・中 = (a)・右 = (b)。ゆっくり 1 往復 + ふつうの速さ 2 往復・30 fps)

測り方(怪しい所は表に「怪しい」と出す):
  腕の切り出し   白でない画素のうち、付け根の線(胴の左の縁。腕の付いていないコマから拾い、脇より上はまっすぐ上へ)より画面の左。
                 前腕が上腕に重なる所(140・160 度)は 1 つのかたまりになり、分けられない
  手             腕のうち肌の色。手首 = 袖と手の境目の重心
  肘・上腕の軸   2 本のカプセル(肘 → 手首・肘 → 付け根の線の上の点。太さ 2 つ)を袖の形に重ねて、重なり(IoU)がいちばん大きい所。
                 肘がまっすぐに近い(曲げ 25 度未満)と、肘の位置は軸の上で決まらない = 怪しい
  肩             頼んだ肩の点を、上腕の軸へ下ろした足(肩は胴の中で見えない。軸からのずれだけ測れる)
  つなぎ方       キー絵の腕を「腕の座標」(関節で折れる折れ線に沿った長さ × 軸からの距離。関節では角の二等分線で分ける = つぶれない・裏返らない)で
                 途中の骨組みへ写す。骨組みは角度と長さで補間(点をまっすぐ結ばない)。
                 肘を開く向きに写すと出る「元の絵では隠れていた所」は、閉じる向きに写したもう 1 枚で埋める。その後、両側の絵の残りのずれを画素の流れ(DIS)で半分ずつ寄せる(表の「+流れ」)

使い方(~/dev/tools/ai_rig で):
  AI_RIG_MODEL=ai4 uv run -q --with websockets --with pillow --with numpy --with scipy --with opencv-python-headless python tools/kf_keyart.py all
"""
import argparse, asyncio, json, math, re, subprocess, sys, time
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy import ndimage as ndi
from scipy.optimize import minimize

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "source/arm_sheet/elbow2"
WORK = SRC / "keyart"                       # 途中の物(合わせたコマ・今の腕のコマ・測った数字)
QA = ROOT / "docs/qa/cubism"
CELL = 418
ANG = list(range(0, 161, 20))
HIDE = ["back hair", "hair top", "front hair"]
VIEW, SHOULDER = [-260, 140, 1000, 1000], 60
KEY = "kxkeyart"
font = lambda n: ImageFont.truetype("/System/Library/Fonts/ヒラギノ角ゴシック W6.ttc", n)
YY, XX = np.mgrid[0:CELL, 0:CELL].astype(np.float32)


def cv():
    import cv2
    return cv2


# ---------- 1. 位置合わせ ----------
def cut(sheet):
    im = Image.open(sheet).convert("RGB")
    if im.size != (CELL * 3, CELL * 3):
        im = im.resize((CELL * 3, CELL * 3), Image.LANCZOS)
    a = np.asarray(im)
    return [a[(i // 3) * CELL:(i // 3 + 1) * CELL, (i % 3) * CELL:(i % 3 + 1) * CELL] for i in range(9)]


def static_mask():
    """動いていない体: 胴と反対の腕(x 245 以上・y 150〜340)と顔(y 100 より上)。腕と手が通る所(肩より左・顔の下の帯)は入れない"""
    m = np.zeros((CELL, CELL), bool)
    m[150:340, 245:] = True
    m[0:100, 250:385] = True
    return m


def warp_sim(img, dx, dy, s, border=255):
    c = (CELL - 1) / 2
    M = np.float32([[s, 0, c * (1 - s) + dx], [0, s, c * (1 - s) + dy]])
    return cv().warpAffine(img, M, (CELL, CELL), flags=cv().INTER_CUBIC, borderMode=cv().BORDER_CONSTANT, borderValue=(border,) * 3)


def align_one(cell, ref, mask):
    cv2 = cv()
    g = lambda a: cv2.GaussianBlur(a.astype(np.float32), (0, 0), 1.5)
    R = g(ref)
    cost = lambda p: float(np.abs(g(warp_sim(cell, p[0], p[1], p[2])) - R)[mask].mean())
    best = min(((cost((dx, dy, 1.0)), dx, dy) for dx in range(-10, 11, 2) for dy in range(-10, 11, 2)))
    r = minimize(cost, [best[1], best[2], 1.0], method="Powell", options={"xtol": 1e-3, "ftol": 1e-5})
    return [float(r.x[0]), float(r.x[1]), float(r.x[2])], cost((0, 0, 1.0)), float(r.fun)


def cmd_align(a):
    WORK.mkdir(exist_ok=True)
    ref = np.asarray(Image.open(SRC / "ref.png").convert("RGB").resize((CELL, CELL), Image.LANCZOS))
    mask = static_mask(); out = {}
    for tag, f in (("A", "sheet.png"), ("B", "sheet_b.png")):
        if not (SRC / f).exists():
            continue
        rows, stack = [], []
        for i, c in enumerate(cut(SRC / f)):
            p, c0, c1 = align_one(c, ref, mask)
            rows.append({"elbow": ANG[i], "dx": round(p[0], 2), "dy": round(p[1], 2), "scale": round(p[2], 4), "before": round(c0, 2), "after": round(c1, 2)})
            stack.append(warp_sim(c, *p))
        np.save(WORK / f"{tag}.npy", np.stack(stack)); out[tag] = rows
        print(f"[{f}] 見本(ref.png)へ合わせる。ずれ px・倍率・動いていない体の絵の差(0〜255 の平均。前 → 後)")
        for r in rows:
            print(f"  {r['elbow']:3d} 度  dx {r['dx']:+6.2f}  dy {r['dy']:+6.2f}  倍率 {r['scale']:.4f}  差 {r['before']:.2f} → {r['after']:.2f}")
    (WORK / "align.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))


# ---------- 5. 床のシートを作る ----------
def cmd_floor_gen(a):
    dst = SRC / "sheet_b.png"
    if dst.exists():
        print("sheet_b.png はもうある(生成は 1 回だけ)。作り直すなら、消してから"); return
    ext = Path.home() / ".claude/skills/codex-image/extract_codex_image.py"; tmp = WORK / "_gen"; tmp.mkdir(parents=True, exist_ok=True)
    since = int(time.time()); log = SRC / "sheet_b.codex.log"; asked = (SRC / "prompt.txt").read_text().splitlines()
    with open(SRC / "prompt.txt") as fin, open(log, "w") as fout:
        subprocess.run(["codex", "exec", "-s", "read-only", "--skip-git-repo-check", "-i", str(SRC / "ref.png"), "-i", str(SRC / "guide.png")], stdin=fin, stdout=fout, stderr=subprocess.STDOUT, cwd=tmp)
    paid = [l for l in log.read_text(errors="replace").splitlines() if re.search(r"api\.openai\.com|openai_key|curl", l) and l not in asked]
    if paid:
        sys.exit("有料の道の跡がある(使わない): " + paid[0][:200])
    subprocess.run([sys.executable, str(ext), str(tmp), "--since", str(since)], capture_output=True)
    got = sorted(tmp.glob("codex_img_*.png"))
    if not got:
        sys.exit("絵が回収できなかった(" + str(log) + ")")
    got[0].rename(dst); print("置いた:", dst)


# ---------- 今の腕を撮る ----------
def cmd_now(a):
    sys.path.insert(0, str(Path(__file__).parent))
    from kf_cdp import Page
    out = WORK / "now"; out.mkdir(parents=True, exist_ok=True)
    todo = [t for t in range(0, 161) if a.force or not (out / f"{t:03d}.png").exists()]

    async def batch(ts):
        async with Page() as pg:          # 接続を長く握らない: 40 コマずつ
            await pg.puppet(KEY)
            await pg.ev(f"(()=>{{const p=window.__kfq[{json.dumps(KEY)}];for(const L of p.layers)if({json.dumps(HIDE)}.includes(L.name))L.meta.visible=false;return 1}})()")
            for t in ts:
                await pg.pose(KEY, {"armR_shoulder": SHOULDER, "armR_elbow": t, "armR_hand": 1})
                im = await pg.shot_view(KEY, VIEW, 0.836, (1, 1, 1, 1))
                im.convert("RGB").resize((CELL, CELL), Image.LANCZOS).save(out / f"{t:03d}.png")
    for i in range(0, len(todo), 40):
        asyncio.run(batch(todo[i:i + 40]))
    # 姿を寄せて比べる用: 肩 40〜80 度(5 度おき)× 肘 0〜160 度(5 度おき)。生成のコマは頼んだ姿からずれるので、いちばん近い姿の今の腕とも比べる
    grid = WORK / "now_grid"; grid.mkdir(exist_ok=True)
    gt = [(sh, el) for sh in GRID_SH for el in GRID_EL if a.force or not (grid / f"s{sh:03d}_e{el:03d}.png").exists()]

    async def gbatch(ps):
        async with Page() as pg:
            await pg.puppet(KEY)
            await pg.ev(f"(()=>{{const p=window.__kfq[{json.dumps(KEY)}];for(const L of p.layers)if({json.dumps(HIDE)}.includes(L.name))L.meta.visible=false;return 1}})()")
            for sh, el in ps:
                await pg.pose(KEY, {"armR_shoulder": sh, "armR_elbow": el, "armR_hand": 1})
                im = await pg.shot_view(KEY, VIEW, 0.836, (1, 1, 1, 1))
                im.convert("RGB").resize((CELL, CELL), Image.LANCZOS).save(grid / f"s{sh:03d}_e{el:03d}.png")
    for i in range(0, len(gt), 40):
        asyncio.run(gbatch(gt[i:i + 40]))
    print(f"今の腕 {len(todo)} コマ → {out}(髪を隠す・肩 {SHOULDER} 度・開いた手 armR_hand 1・画角 {VIEW})")


GRID_SH, GRID_EL = list(range(40, 81, 5)), list(range(0, 161, 5))


def now_best(ref, T):
    """生成のコマ ref にいちばん近い姿(肩 × 肘の格子の中で、腕の輪郭のずれの平均が最小)の今の腕。返す物: 絵・肩・肘"""
    er = edge_of(segment(ref, T)["arm"], T); dr = ndi.distance_transform_edt(~er); best = None
    for sh in GRID_SH:
        for el in GRID_EL:
            f = WORK / "now_grid" / f"s{sh:03d}_e{el:03d}.png"
            if not f.exists():
                continue
            im = np.asarray(Image.open(f).convert("RGB")); sg = segment(im, T)
            if sg is None:
                continue
            e = edge_of(sg["arm"], T)
            if e.sum() < 5:
                continue
            d = (dr[e].mean() + ndi.distance_transform_edt(~e)[er].mean()) / 2
            if best is None or d < best[0]:
                best = (d, im, sh, el)
    return best[1:] if best else None


def now_img(t):
    return np.asarray(Image.open(WORK / "now" / f"{int(round(t)):03d}.png").convert("RGB"))


# ---------- 2. 測る ----------
def fg_of(img):
    return ndi.binary_fill_holes(img.astype(int).min(2) < 238)


def seam_of(frames):
    """付け根の線 T[y]: 胴の左の縁の x。行ごとに「x = 270 を含む、白でない帯」の左端を全コマで拾い、いちばん右(腕が付いていないコマ)を取る。
    脇(胴の下の端から上へたどって、縁が途切れる行)より上は、脇の x のまままっすぐ上へ"""
    L = np.zeros((len(frames), CELL))
    for k, f in enumerate(frames):
        m = fg_of(f)
        for y in range(CELL):
            x = 270
            if not m[y, x]:
                L[k, y] = np.nan; continue
            while x > 0 and m[y, x - 1]:
                x -= 1
            L[k, y] = x
    T = np.nanmax(np.where(np.isnan(L), -1, L), axis=0)
    T = ndi.median_filter(T, 5)
    bot = max(y for y in range(250, CELL) if T[y] > 200)          # 胴の下の端
    pit = bot
    while pit > 150 and T[pit - 1] > 200 and abs(T[pit - 1] - T[pit]) < 4:      # 下から上へ、胴の縁が続く所まで = 脇
        pit -= 1
    T[:pit] = T[pit]; T[bot:] = T[bot]
    return T.astype(np.float32), pit


def load_seam():
    d = json.loads((WORK / "seam.json").read_text())
    return np.float32(d["T"]), d["pit"]


def segment(img, T):
    """腕(袖 + 手)・手・袖の形"""
    arm = fg_of(img) & (XX < T[:, None])
    lab, n = ndi.label(arm)
    if n == 0:
        return None
    arm = lab == (1 + np.argmax(ndi.sum(arm, lab, range(1, n + 1))))
    arm = ndi.binary_fill_holes(arm)
    r, g, b = (img[..., i].astype(int) for i in range(3))
    skin = arm & (r > 175) & (r - b > 12) & (g > 120)
    skin = ndi.binary_opening(ndi.binary_closing(skin, iterations=2), iterations=1)
    lab, n = ndi.label(skin)
    if n == 0:
        return {"arm": arm, "hand": np.zeros_like(arm), "sleeve": arm}
    skin = lab == (1 + np.argmax(ndi.sum(skin, lab, range(1, n + 1))))
    rest = arm & ~ndi.binary_dilation(skin, iterations=2)
    lab, n = ndi.label(rest)
    sleeve = lab == (1 + np.argmax(ndi.sum(rest, lab, range(1, n + 1))))
    sleeve = ndi.binary_dilation(sleeve, iterations=2) & arm & ~skin
    return {"arm": arm, "hand": arm & ~sleeve, "sleeve": sleeve}


def dseg(P, A, B):
    """点の並び P から線分 A-B までの距離。B は (K, 2) でもよい → (K, N)"""
    A = np.asarray(A, np.float32); B = np.atleast_2d(np.asarray(B, np.float32))
    d = B - A; l2 = (d * d).sum(1) + 1e-9
    t = np.clip(((P[None] - A) * d[:, None]).sum(2) / l2[:, None], 0, 1)
    return np.linalg.norm(P[None] - A - t[..., None] * d[:, None], axis=2)


def fit_arm(sleeve, W, T, pit, guideS):
    """肘 E と上腕の軸(E → 付け根の線の上の点 Q)と太さ 2 つを、カプセル 2 本と袖の形の重なり(IoU)で決める。粗い → 細かい の 2 段"""
    ys, xs = np.nonzero(ndi.binary_dilation(sleeve, iterations=30))
    x0, x1, y0, y1 = xs.min(), xs.max(), ys.min(), ys.max()

    def run(step, Es, Qs, rus, rfs):
        sub = (slice(y0, y1 + 1, step), slice(x0, x1 + 1, step))
        P = np.stack([XX[sub].ravel(), YY[sub].ravel()], 1); S = sleeve[sub].ravel(); left = P[:, 0] < T[P[:, 1].astype(int)]
        best = (-1,)
        for E in Es:
            dF = dseg(P, E, W)[0]
            far = E + (Qs - E) / (np.linalg.norm(Qs - E, axis=1, keepdims=True) + 1e-6) * 500       # 付け根の線の先まで延ばす(線より右は数えない)
            dU = dseg(P, E, far)
            for rf in rfs:
                F = dF < rf
                for ru in rus:
                    M = ((dU < ru) | F[None]) & left[None]
                    iou = (M & S[None]).sum(1) / ((M | S[None]).sum(1) + 1e-6)
                    k = int(iou.argmax())
                    if iou[k] > best[0]:
                        best = (float(iou[k]), E, Qs[k], ru, rf)
        return best
    cand = ndi.binary_dilation(sleeve, iterations=4)
    Es = np.float32([(x, y) for y in range(y0, y1 + 1, 8) for x in range(x0, x1 + 1, 8) if cand[y, x]])
    qy = np.arange(max(0, guideS[1] - 50), pit + 30, 6); Qs = np.stack([T[qy.astype(int)], qy], 1).astype(np.float32)
    b = run(4, Es, Qs, (18, 22, 26, 30), (18, 22, 26, 30))
    for step, de, dq in ((2, 6, 4), (1, 2, 2)):
        _, E, Q, ru, rf = b
        Es = np.float32([(E[0] + i, E[1] + j) for i in np.arange(-de, de + .1, de / 3) for j in np.arange(-de, de + .1, de / 3)])
        qy = np.clip(Q[1] + np.arange(-dq, dq + .1, dq / 2), 0, CELL - 1); Qs = np.stack([T[qy.astype(int)], qy], 1).astype(np.float32)
        b = run(step, Es, Qs, (ru - 2, ru, ru + 2) if step > 1 else (ru - 1, ru, ru + 1), (rf - 2, rf, rf + 2) if step > 1 else (rf - 1, rf, rf + 1))
    return b


def unit(v):
    v = np.asarray(v, float); return v / (np.linalg.norm(v) + 1e-9)


perp = lambda u: np.array([-u[1], u[0]])
NU, NF = 10, 12


def measure(img, T, pit, guide=None):
    """1 コマの姿の表。guide = 頼んだ関節 {shoulder, elbowPt, wrist}(コマの px)。肩の点は、いつも頼んだ肩を上腕の軸へ下ろした足"""
    G = guide or GUIDE[0]
    sg = segment(img, T)
    hand, sleeve, arm = sg["hand"], sg["sleeve"], sg["arm"]
    m = {"area": int(arm.sum()), "sus": []}
    if hand.sum() < 30:
        m["sus"].append("手が拾えない"); return m, sg
    near = sleeve & ndi.binary_dilation(hand, iterations=4)
    W = np.array([XX[near].mean(), YY[near].mean()]) if near.any() else None
    if W is None:
        m["sus"].append("手首が拾えない"); return m, sg
    C = np.array([XX[hand].mean(), YY[hand].mean()]); u3 = unit(C - W)
    hp = np.stack([XX[hand], YY[hand]], 1) - W
    iou, E, Q, ru, rf = fit_arm(sleeve, W.astype(np.float32), T, pit, G["shoulder"])
    E = np.array(E, float); u1 = unit(np.array(Q, float) - E)                 # 肘 → 肩 の向き
    S = E + u1 * float((np.array(G["shoulder"]) - E) @ u1)
    u2 = unit(W - E)
    bend = math.degrees(math.acos(float(np.clip(-u1 @ u2, -1, 1))))
    if bend < 25 and RHO:
        # まっすぐに近い腕は、肘が軸の上のどこでも同じ重なりになる → 曲がったコマの「上腕 ÷ 全体」の割合(RHO)で、肩 → 手首の上に置く
        E = S + (W - S) * RHO; u1 = unit(S - E); u2 = unit(W - E); m["sus"].append("肘は、曲がったコマの割合で置いた")
    m.update(S=S.tolist(), E=E.tolist(), W=W.tolist(), C=C.tolist(), handLen=float((hp @ u3).max()), iou=round(iou, 3), ru=float(ru), rf=float(rf),
             upper=float(np.linalg.norm(E - S)), fore=float(np.linalg.norm(W - E)), bend=bend, shoulderOff=float(abs((np.array(G["shoulder"]) - E) @ perp(u1))))
    if bend < 25:
        m["sus"].append("肘の位置は軸の上で決まらない(曲げ 25 度未満)")
        m["bend"] = bend = math.degrees(math.acos(float(np.clip(-u1 @ u2, -1, 1))))
    if iou < 0.8:
        m["sus"].append(f"カプセルの重なり {iou:.2f}(0.8 未満 = 骨組みの読みが怪しい)")
    # 太さの線: 軸に直角に、腕の形の縁まで(外へ 80px まで)
    def width(p, n):
        out = []
        for sgn in (1, -1):
            d = 0.0
            while d < 80:
                q = p + n * sgn * d; x, y = int(round(q[0])), int(round(q[1]))
                if not (0 <= x < CELL and 0 <= y < CELL) or not arm[y, x]:
                    break
                d += 0.5
            out.append(d)
        return out
    prof = []
    for f in np.linspace(0.1, 0.9, NU):
        prof.append(width(S + (E - S) * f, perp(u1)))
    for f in np.linspace(0.05, 0.95, NF):
        prof.append(width(E + (W - E) * f, perp(u2)))
    wd = np.array([a + b for a, b in prof]); wd[wd == 0] = np.nan
    med = np.concatenate([np.full(NU, np.nanmedian(wd[:NU])), np.full(NF, np.nanmedian(wd[NU:]))])
    over = (wd > 1.5 * med) | np.isnan(wd)
    m["width"] = [None if np.isnan(v) else float(v) for v in wd]; m["widthSus"] = [bool(v) for v in over]
    if over.sum():
        m["sus"].append(f"太さ {int(over.sum())}/22 か所が重なり(前腕と上腕が 1 つのかたまり)")
    # 肘の外側の角の丸さ: 外向き(二等分線の逆)±50 度の輪郭に円を当てる。半径 ÷ 腕の半分の太さ(1 = 半円の「玉」・小さい = とがる)
    m["cornerR"] = None
    if bend >= 25:
        o = unit(-(u1 + u2)); edge = arm & ~ndi.binary_erosion(arm)
        P = np.stack([XX[edge], YY[edge]], 1) - E; r = np.linalg.norm(P, axis=1)
        half = float(np.nanmedian(wd) / 2)
        k = (P @ o > np.cos(np.radians(50)) * r) & (r < 2.5 * half)
        if k.sum() >= 8:
            x, y = P[k, 0], P[k, 1]
            A = np.stack([2 * x, 2 * y, np.ones_like(x)], 1); sol = np.linalg.lstsq(A, x * x + y * y, rcond=None)[0]
            R = float(np.sqrt(max(1e-6, sol[2] + sol[0] ** 2 + sol[1] ** 2)))
            m["cornerR"] = R; m["cornerRatio"] = R / half
            m["apex"] = float((P[k] @ o).max())              # 肘の点から外側の角の先までの距離
    return m, sg


def load_guide():
    g = json.loads((SRC / "guide.json").read_text()); k = CELL / g["refSize"]
    return [{n: (np.array(f[n]) * k).tolist() for n in ("shoulder", "elbowPt", "wrist")} for f in g["frames"]]


GUIDE = load_guide() if (SRC / "guide.json").exists() else None
RHO = json.loads((WORK / "seam.json").read_text()).get("rho") if (WORK / "seam.json").exists() else None


def draw_marks(img, m, sg, T, guide=None, scale=2):
    im = Image.fromarray(img).resize((CELL * scale,) * 2, Image.LANCZOS).convert("RGBA")
    ov = np.zeros((CELL, CELL, 4), np.uint8)
    for k, col in (("sleeve", (255, 0, 255)), ("hand", (255, 160, 0))):
        e = sg[k] & ~ndi.binary_erosion(sg[k]); ov[e] = (*col, 255)
    im.alpha_composite(Image.fromarray(ov).resize(im.size, Image.NEAREST))
    d = ImageDraw.Draw(im); P = lambda p: (p[0] * scale, p[1] * scale)
    d.line([P((T[y], y)) for y in range(0, CELL, 4)], fill=(0, 160, 0), width=1)
    if "E" in m:
        d.line([P(m["S"]), P(m["E"]), P(m["W"]), P(np.array(m["W"]) + unit(np.array(m["C"]) - m["W"]) * m["handLen"])], fill=(255, 255, 0), width=2)
        for n, col in (("S", (255, 0, 0)), ("E", (255, 255, 0)), ("W", (0, 255, 0))):
            x, y = P(m[n]); d.ellipse([x - 5, y - 5, x + 5, y + 5], outline=col, width=2)
    if guide:
        for n, col in (("shoulder", (255, 0, 0)), ("elbowPt", (255, 255, 0)), ("wrist", (0, 255, 0))):
            x, y = P(guide[n]); d.line([x - 6, y, x + 6, y], fill=col, width=2); d.line([x, y - 6, x, y + 6], fill=col, width=2)
    return im.convert("RGB")


def cmd_measure(a):
    A = np.load(WORK / "A.npy"); T, pit = seam_of(list(A))
    global RHO
    RHO = None; rs = []
    for f in A:                                   # 1 回目: 曲がったコマから「上腕 ÷ 全体」の割合を取る
        m, _ = measure(f, T, pit)
        if m.get("bend", 0) >= 25:
            rs.append(m["upper"] / (m["upper"] + m["fore"]))
    RHO = float(np.median(rs))
    (WORK / "seam.json").write_text(json.dumps({"T": T.tolist(), "pit": int(pit), "rho": RHO}))
    sets = {"A": list(A)}
    if (WORK / "B.npy").exists():
        sets["B"] = list(np.load(WORK / "B.npy"))
    if (WORK / "now" / "000.png").exists():
        sets["now"] = [now_img(t) for t in ANG]
    res = {}
    for tag, frames in sets.items():
        res[tag] = []; tiles = []
        for i, f in enumerate(frames):
            m, sg = measure(f, T, pit, GUIDE[i]); m["elbow"] = ANG[i]
            if "E" in m:
                m["dE"] = float(np.linalg.norm(np.array(m["E"]) - GUIDE[i]["elbowPt"])); m["dW"] = float(np.linalg.norm(np.array(m["W"]) - GUIDE[i]["wrist"]))
            res[tag].append(m); tiles.append(draw_marks(f, m, sg, T, GUIDE[i]))
        sheet = Image.new("RGB", (CELL * 6, CELL * 6), "white")
        for i, t in enumerate(tiles):
            sheet.paste(t, ((i % 3) * CELL * 2, (i // 3) * CELL * 2))
        ImageDraw.Draw(sheet).text((8, 6), {"A": "sheet.png", "B": "sheet_b.png", "now": "今の腕"}[tag] + "  ○ = 測った関節(赤 肩・黄 肘・緑 手首) + = 頼んだ位置  マゼンタ = 袖の縁  橙 = 手  緑の線 = 付け根の線", font=font(18), fill=(200, 0, 0))
        sheet.save(QA / f"keyart_elbow_measure_{tag}.png")
    (WORK / "measure.json").write_text(json.dumps(res, ensure_ascii=False, indent=1))
    print(f"付け根の線: 脇 y = {pit}・x = {T[pit]:.0f}  上腕 ÷ 全体 = {RHO:.3f}")
    for tag in res:
        print(f"[{tag}] 関節の差 = 頼んだ位置との差 px(肩は上腕の軸からのずれ)")
        for m in res[tag]:
            if "E" not in m:
                print(f"  {m['elbow']:3d} 度  測れない: {m['sus']}"); continue
            cr = f"{m['cornerRatio']:.2f}" if m.get("cornerR") else "  — "
            print(f"  {m['elbow']:3d} 度  曲げ {m['bend']:5.1f}  肩 {m['shoulderOff']:4.1f} 肘 {m['dE']:5.1f} 手首 {m['dW']:5.1f}  上腕 {m['upper']:5.1f} 前腕 {m['fore']:5.1f}  太さ(中央) {np.nanmedian([w for w in m['width'] if w]):4.1f}  角の丸さ {cr}  IoU {m['iou']:.2f}  {'怪しい: ' + ' / '.join(m['sus']) if m['sus'] else ''}")


# ---------- 3. つなぐ ----------
def skel(m):
    S, E, W, C = (np.array(m[k], float) for k in "SEWC")
    return {"S": S, "E": E, "W": W, "u3": unit(C - W)}


def ang_of(v):
    return math.atan2(v[1], v[0])


def lerp_ang(a, b, t):
    d = (b - a + math.pi) % (2 * math.pi) - math.pi
    return a + d * t


def tween_skel(A, B, t):
    """骨組みを、角度と長さで補間する(点をまっすぐ結ばない = 腕が縮まない)"""
    def parts(K):
        up, fo = K["E"] - K["S"], K["W"] - K["E"]
        return ang_of(up), np.linalg.norm(up), ang_of(fo) - ang_of(up), np.linalg.norm(fo), ang_of(K["u3"]) - ang_of(fo)
    pa, pb = parts(A), parts(B)
    S = A["S"] + (B["S"] - A["S"]) * t
    au = lerp_ang(pa[0], pb[0], t); lu = pa[1] + (pb[1] - pa[1]) * t
    af = au + lerp_ang(pa[2], pb[2], t); lf = pa[3] + (pb[3] - pa[3]) * t
    ah = af + lerp_ang(pa[4], pb[4], t)
    E = S + lu * np.array([math.cos(au), math.sin(au)]); W = E + lf * np.array([math.cos(af), math.sin(af)])
    return {"S": S, "E": E, "W": W, "u3": np.array([math.cos(ah), math.sin(ah)])}


def stretch(s, Lt, Ls, a=0.25):
    """関節の近く(両端 a の割合)は伸び縮みさせず、真ん中だけで長さの差を吸う。s は始点からの長さ(行き先の骨組み)→ 元の骨組みでの長さ"""
    lo, hi = a * Lt, (1 - a) * Lt
    return np.where(s <= lo, s, np.where(s >= hi, s + (Ls - Lt), lo + (s - lo) * (hi - lo + Ls - Lt) / (hi - lo)))


def inv_map(Tg, Sc, seamT, root=30.0):
    """行き先の骨組み Tg の各画素が、元の骨組み Sc のどこから来るか。腕の座標 = 折れ線(肩 → 肘 → 手首 → 手)に沿った長さ s と、軸からの距離 n。
    関節では角の二等分線で分ける(どの画素も 1 つの骨にだけ属する = 重ならない・裏返らない。二等分線の上では両側の座標がつながる)。
    付け根の線の近く(root px)は、動かさない方へ寄せる(胴との境目を動かさない)"""
    P = np.stack([XX, YY], -1).astype(np.float64)

    def frame(K):
        u1, u2 = unit(K["S"] - K["E"]), unit(K["W"] - K["E"])
        return u1, u2, K["u3"]
    u1, u2, u3 = frame(Tg); v1, v2, v3 = frame(Sc)
    cross = lambda b, q: b[0] * q[..., 1] - b[1] * q[..., 0]
    b = u1 + u2; b = unit(b) if np.linalg.norm(b) > 1e-3 else perp(u1)
    seg1 = np.sign(cross(b, P - Tg["E"])) == np.sign(cross(b, Tg["S"] - Tg["E"]))
    b3 = -u2 + u3; b3 = unit(b3) if np.linalg.norm(b3) > 1e-3 else perp(u2)
    seg3 = ~seg1 & (np.sign(cross(b3, P - Tg["W"])) != np.sign(cross(b3, Tg["E"] - Tg["W"])))
    Lu_t, Lu_s = np.linalg.norm(Tg["S"] - Tg["E"]), np.linalg.norm(Sc["S"] - Sc["E"])
    Lf_t, Lf_s = np.linalg.norm(Tg["W"] - Tg["E"]), np.linalg.norm(Sc["W"] - Sc["E"])
    out = np.zeros_like(P)
    for seg, org_t, ut, org_s, us, Lt, Ls in ((seg1, Tg["E"], u1, Sc["E"], v1, Lu_t, Lu_s), (~seg1 & ~seg3, Tg["E"], u2, Sc["E"], v2, Lf_t, Lf_s), (seg3, Tg["W"], u3, Sc["W"], v3, None, None)):
        q = P - org_t; s = q @ ut; n = q @ perp(ut)
        if Lt is not None:
            s = stretch(s, Lt, Ls)
        r = org_s + s[..., None] * us + n[..., None] * perp(us)
        out[seg] = r[seg]
    # 開く向き(行き先の方が肘が伸びている)では、肘の内側で「元の絵の二等分線の向こう側」を読む画素が出る = 元の絵では隠れていた所(絵が無い)。
    # そこは valid = False にして、呼ぶ側で、閉じる向きに曲げたもう 1 枚の絵で埋める
    bs = v1 + v2; bs = unit(bs) if np.linalg.norm(bs) > 1e-3 else perp(v1)
    src1 = np.sign(cross(bs, out - Sc["E"])) == np.sign(cross(bs, Sc["S"] - Sc["E"]))
    valid = (src1 == seg1) | (np.linalg.norm(out - Sc["E"], axis=-1) < 3)
    w = np.clip((seamT[:, None] - XX) / root, 0, 1); w = (w * w * (3 - 2 * w))[..., None]
    out = P + (out - P) * w
    return out[..., 0].astype(np.float32), out[..., 1].astype(np.float32), valid


class Keys:
    """キー絵の組(合わせたコマ + 測った骨組み + 腕の形)"""
    def __init__(self, frames, meas, T, angles):
        self.T = T; self.ang = angles; self.img = frames; self.sk = [skel(m) for m in meas]
        self.rgba = []
        for f in frames:
            sg = segment(f, T)
            al = cv().GaussianBlur(sg["arm"].astype(np.float32), (0, 0), 0.7)
            self.rgba.append(np.dstack([f.astype(np.float32), al * 255]))
        body = np.median(np.stack(frames), 0)              # 体は全コマの中央の値(腕の側は白)。つないだコマでは体を動かさない
        self.body = np.where((XX < T[:, None] - 4)[..., None], 255.0, body).astype(np.float32)        # 付け根の線のすぐ左 4px は残す(腕の縁のぼかしから白が透けない)

    def warp(self, k, Tg):
        mx, my, valid = inv_map(Tg, self.sk[k], self.T)
        return cv().remap(self.rgba[k], mx, my, cv().INTER_LINEAR, borderMode=cv().BORDER_CONSTANT, borderValue=(255, 255, 255, 0)), valid

    def comp(self, rgba):
        a = rgba[..., 3:4] / 255
        return np.clip(self.body * (1 - a) + rgba[..., :3] * a, 0, 255).astype(np.uint8)

    def between(self, ia, ib, t, flow=True, patch=True):
        """キー ia と ib の間の t(0〜1)。返す物: 下のキーから作った絵・上のキーから作った絵(どちらも RGBA)"""
        Tg = tween_skel(self.sk[ia], self.sk[ib], t)
        (A, va), (B, vb) = self.warp(ia, Tg), self.warp(ib, Tg)
        if patch:                 # 隠れていた所を読んだ画素は、もう 1 枚で埋める(縁は 1.5px でなじませる)
            soft = lambda v: cv().GaussianBlur(v.astype(np.float32), (0, 0), 1.5)[..., None]
            wa, wb = soft(va), soft(vb)
            A, B = A * wa + B * (1 - wa), B * wb + A * (1 - wb)
        if flow:
            cv2 = cv(); dis = cv2.DISOpticalFlow_create(cv2.DISOPTICAL_FLOW_PRESET_MEDIUM)
            ga, gb = (cv2.cvtColor(self.comp(x), cv2.COLOR_RGB2GRAY) for x in (A, B))
            m = cv2.GaussianBlur((np.maximum(A[..., 3], B[..., 3]) > 20).astype(np.float32), (0, 0), 3)[..., None]

            def fl(p, q):
                f = cv2.GaussianBlur(dis.calc(p, q, None), (0, 0), 4) * m
                mag = np.linalg.norm(f, axis=2, keepdims=True)
                return f * np.minimum(1, 12 / (mag + 1e-6))               # 残りのずれは 12px まで(それより大きい流れは信じない)
            fab, fba = fl(ga, gb), fl(gb, ga)
            A = cv2.remap(A, XX - t * fab[..., 0], YY - t * fab[..., 1], cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=(255, 255, 255, 0))
            B = cv2.remap(B, XX - (1 - t) * fba[..., 0], YY - (1 - t) * fba[..., 1], cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=(255, 255, 255, 0))
        return A, B

    def at(self, theta, mode="a", flow=True, window=0.2):
        """角度 theta の絵。mode a = そろった所(真ん中)で 1 回で乗り換える / b = 真ん中の前後(幅 window)だけ 2 枚を重ねる"""
        i = max(k for k in range(len(self.ang)) if self.ang[k] <= theta)
        if self.ang[i] == theta or i == len(self.ang) - 1:
            return self.comp(self.rgba[i]) if self.ang[i] == theta else self.comp(self.rgba[-1])
        t = (theta - self.ang[i]) / (self.ang[i + 1] - self.ang[i])
        A, B = self.between(i, i + 1, t, flow)
        if mode == "a":
            return self.comp(A if t < 0.5 else B)
        w = float(np.clip((t - 0.5) / window + 0.5, 0, 1))
        return self.comp(A * (1 - w) + B * w)


# ---------- 4. 答え合わせ ----------
def edge_of(mask, T):
    e = mask & ~ndi.binary_erosion(mask)
    return e & (XX < T[:, None] - 3)                   # 付け根の線で切った縁は、どの絵でも同じ場所 → 数えない


def chamfer(a, b):
    if a.sum() < 5 or b.sum() < 5:
        return None, None
    d = np.concatenate([ndi.distance_transform_edt(~b)[a], ndi.distance_transform_edt(~a)[b]])
    return float(d.mean()), float(np.percentile(d, 95))


def cyan_of(img, arm):
    r, g, b = (img[..., i].astype(int) for i in range(3))
    return arm & (b > 150) & (b - r > 60) & (g > 110)


def compare(img, ref, T, pit, mref=None, sgref=None):
    """img(作ったコマ・今の腕・床)を、本物のコマ ref と同じ測り方で比べる"""
    if mref is None:
        mref, sgref = measure(ref, T, pit)
    m, sg = measure(img, T, pit)
    o = {"sus": list(m["sus"])}
    o["edge"], o["edge95"] = chamfer(edge_of(sg["arm"], T), edge_of(sgref["arm"], T))
    if "E" in m and "E" in mref:
        o["hand"] = float(np.linalg.norm(np.array(m["C"]) - mref["C"])); o["wrist"] = float(np.linalg.norm(np.array(m["W"]) - mref["W"]))
        wa, wb = np.array([np.nan if v is None else v for v in m["width"]]), np.array([np.nan if v is None else v for v in mref["width"]])
        ok = ~np.isnan(wa) & ~np.isnan(wb) & ~np.array(m["widthSus"]) & ~np.array(mref["widthSus"])
        o["width"] = float(np.abs(wa - wb)[ok].mean()) if ok.sum() >= 6 else None; o["widthN"] = int(ok.sum())
        o["len"] = (m["upper"] + m["fore"]) / (mref["upper"] + mref["fore"]) - 1
        o["L"] = m["upper"] + m["fore"]; o["cornerRatio"] = m.get("cornerRatio"); o["bend"] = m["bend"]
    reg = ndi.binary_dilation(sg["arm"] | sgref["arm"], iterations=2)
    o["img"] = float(np.abs(img.astype(float) - ref.astype(float))[reg].mean())
    o["cyan"], o["cyan95"] = chamfer(cyan_of(img, sg["arm"]), cyan_of(ref, sgref["arm"]))
    return o


def jump(a, b, T, pit):
    """乗り換えの段差: 同じ角度を、下のキーから作った絵と上のキーから作った絵の差"""
    return compare(a, b, T, pit)


F = lambda v, n=1: "—" if v is None else f"{v:.{n}f}"


def cmd_score(a):
    T, pit = load_seam(); M = json.loads((WORK / "measure.json").read_text()); A = list(np.load(WORK / "A.npy"))
    B = list(np.load(WORK / "B.npy")) if (WORK / "B.npy").exists() else None
    al = json.loads((WORK / "align.json").read_text())
    ref_m = [measure(f, T, pit) for f in A]
    L = ["# 絵つなぎリグ 実験 ①: 抜いたコマを当てる(肘 9 コマ)", "",
         "道具 `tools/kf_keyart.py`(`all` で流し直せる)。数字は全部「合わせたコマの px」(1 コマ 418px。キャラの px にするには × 2.39)。絵の差は 0〜255。",
         "合格の線は案(docs/ideas/2026-11-24-next-rig.md の 9 章)。基準はゆるめていない・外したコマは無い。", ""]
    # 1
    L += ["## 1. 位置合わせ(動いていない体 = 胴・顔・反対の腕で、見本 ref.png へ)", "", "| シート | 肘 | dx | dy | 倍率 | 体の絵の差 前 → 後 |", "|---|---|---|---|---|---|"]
    for tag in al:
        for r in al[tag]:
            L.append(f"| {'sheet' if tag == 'A' else 'sheet_b'} | {r['elbow']} | {r['dx']:+.2f} | {r['dy']:+.2f} | {r['scale']:.4f} | {r['before']:.2f} → {r['after']:.2f} |")
    # 2
    L += ["", "## 2. 測った姿の表", "", "関節の差 = 頼んだ位置(guide.json)との差。肩は胴の中で見えないので、上腕の軸からのずれだけ。角の丸さ = 肘の外側の角に当てた円の半径 ÷ 腕の半分の太さ(1 に近い = 半円の「玉」)。",
          "確認の絵: `keyart_elbow_measure_A.png`・`_B.png`・`_now.png`", ""]
    for tag, name in (("A", "sheet.png(キーと答え)"), ("B", "sheet_b.png(床)"), ("now", "今の腕")):
        if tag not in M:
            continue
        L += [f"### {name}", "", "| 肘 | 測った曲げ | 肩の差 | 肘の差 | 手首の差 | 上腕 | 前腕 | 合計 | 太さ(中央) | 角の丸さ | IoU | 怪しい所 |", "|---|---|---|---|---|---|---|---|---|---|---|---|"]
        for m in M[tag]:
            if "E" not in m:
                L.append(f"| {m['elbow']} | 測れない | | | | | | | | | | {' / '.join(m['sus'])} |"); continue
            L.append(f"| {m['elbow']} | {m['bend']:.1f} | {m['shoulderOff']:.1f} | {m['dE']:.1f} | {m['dW']:.1f} | {m['upper']:.1f} | {m['fore']:.1f} | {m['upper'] + m['fore']:.1f} | {np.nanmedian([w for w in m['width'] if w]):.1f} | {F(m.get('cornerRatio'), 2)} | {m['iou']:.2f} | {' / '.join(m['sus'])} |")
        L.append("")
    L += ["### 太さの線(sheet.png。上腕 10 か所 = 肩 → 肘、前腕 12 か所 = 肘 → 手首。( ) = 重なりで怪しい)", "", "| 肘 | 上腕 | 前腕 |", "|---|---|---|"]
    for m in M["A"]:
        if "width" in m:
            w = [("(" + F(v, 0) + ")" if s else F(v, 0)) for v, s in zip(m["width"], m["widthSus"])]
            L.append(f"| {m['elbow']} | {' '.join(w[:NU])} | {' '.join(w[NU:])} |")
    # 3-4
    def made(keys_idx, target_idx, flow):
        K = Keys([A[i] for i in keys_idx], [M["A"][i] for i in keys_idx], T, [ANG[i] for i in keys_idx])
        lo = max(k for k in range(len(keys_idx)) if keys_idx[k] < target_idx); t = (ANG[target_idx] - K.ang[lo]) / (K.ang[lo + 1] - K.ang[lo])
        X, Y = K.between(lo, lo + 1, t, flow)
        return K.comp(X), K.comp(Y), K.comp(X * (1 - t) + Y * t) if abs(t - 0.5) > 1e-6 else K.comp((X + Y) / 2), (keys_idx[lo], keys_idx[lo + 1]), t, K
    cols = [("edge", "輪郭 平均", 2), ("edge95", "輪郭 95%", 1), ("hand", "手の位置", 1), ("wrist", "手首", 1), ("width", "太さの差", 1), ("img", "絵の差", 1), ("cyan", "模様 平均", 1), ("cyan95", "模様 95%", 1), ("len", "長さの比", 3)]
    head = "| 肘 | 何 | " + " | ".join(c[1] for c in cols) + " | 角の丸さ | 怪しい所 |"; sep = "|" + "---|" * (len(cols) + 4)
    row = lambda th, name, o: f"| {th} | {name} | " + " | ".join(F(o.get(k), n) for k, _, n in cols) + f" | {F(o.get('cornerRatio'), 2)} | {' / '.join(o['sus'])} |"
    res = {"made": {}, "now": {}, "nowfit": {}, "floor": {}, "jump": {}}
    L += ["", "## 3〜5. 答え合わせ: キー 0・40・80・120・160 度 → 20・60・100・140 度を作って、生成の本物のコマと比べる", "",
          "つないだ腕は 3 通り: (a↓) 下のキーの絵だけを曲げた物・(a↑) 上のキーの絵だけ・(b) 2 枚を曲げて半分ずつ重ねた物。ここは真ん中のコマ = いちばん遠い所(乗り換えの瞬間)。",
          "「写しだけ」= 腕の座標で写しただけ。「+流れ」= その後、2 枚の残りのずれを画素の流れで半分ずつ寄せた物。",
          "今の腕 = 今のあい(armR_shoulder 60・armR_elbow 同じ角度・開いた手・髪を隠す)。床 = 同じ頼み方で作った 2 枚目のシートの同じ角度。",
          "生成のコマは頼んだ姿からずれている(2 章の表: 肘の差 9〜40px・測った曲げが頼んだ角度と違う)。なので「今の腕(頼んだ姿のまま)」のずれには、形の違いだけでなく姿の違いが入る。",
          "「今の腕(姿を寄せた)」= 肩 40〜80・肘 0〜160 度(5 度おき)の中で、そのコマに輪郭がいちばん近い姿の今の腕。形の違いだけを見るなら、こちら。", "", head, sep]
    dump = WORK / "made"; dump.mkdir(exist_ok=True)
    for ti in (1, 3, 5, 7):
        th = ANG[ti]; mr, sr = ref_m[ti]
        for flow in (False, True):
            lo, hi, bl, pair, t, _ = made([0, 2, 4, 6, 8], ti, flow); fn = "+流れ" if flow else "写しだけ"
            for nm, im in (("a↓", lo), ("a↑", hi), ("b", bl)):
                o = compare(im, A[ti], T, pit, mr, sr); res["made"][f"{th}/{fn}/{nm}"] = o
                L.append(row(th, f"つないだ腕 {nm} {fn}", o)); Image.fromarray(im).save(dump / f"k40_{th:03d}_{'f' if flow else 'n'}_{nm[0]}{'lo' if nm == 'a↓' else 'hi' if nm == 'a↑' else ''}.png")
            res["jump"][f"{th}/{fn}"] = jump(lo, hi, T, pit)
        if (WORK / "now" / "000.png").exists():
            o = compare(now_img(th), A[ti], T, pit, mr, sr); res["now"][th] = o; L.append(row(th, "**今の腕**(頼んだ姿のまま)", o))
            nb = now_best(A[ti], T)
            if nb:
                o = compare(nb[0], A[ti], T, pit, mr, sr); res["nowfit"][th] = o; L.append(row(th, f"**今の腕**(姿を寄せた: 肩 {nb[1]}・肘 {nb[2]})", o))
                Image.fromarray(nb[0]).save(dump / f"nowfit_{th:03d}.png")
        if B:
            o = compare(B[ti], A[ti], T, pit, mr, sr); res["floor"][th] = o; L.append(row(th, "**床**(2 枚目のシート)", o))
    # 床は全部の角度で
    if B:
        L += ["", "### 床(2 枚のシートの同じ角度どうし。全部の角度)", "", head, sep]
        for i, th in enumerate(ANG):
            o = compare(B[i], A[i], T, pit, *ref_m[i]); res["floor"][th] = o; L.append(row(th, "床", o))
    if (WORK / "now" / "000.png").exists():
        L += ["", "### 今の腕(全部の角度)", "", head, sep]
        for i, th in enumerate(ANG):
            o = compare(now_img(th), A[i], T, pit, *ref_m[i]); res["now"][th] = o; L.append(row(th, "今の腕", o))
    L += ["", "### 乗り換えの段差(同じ角度を、下のキーから作った絵と上のキーから作った絵の差)", "", "| 肘 | 何 | 輪郭 平均 | 輪郭 95% | 絵の差 | 模様 平均 |", "|---|---|---|---|---|---|"]
    for k, o in res["jump"].items():
        th, fn = k.split("/"); L.append(f"| {th} | {fn} | {F(o['edge'], 2)} | {F(o['edge95'])} | {F(o['img'])} | {F(o['cyan'])} |")
    # 6
    L += ["", "## 6. キーの細かさ(つないだ腕 (b)・+流れ。キーのコマは本物の sheet.png)", "",
          "20 度きざみのシートなので、いちばん細かく試せるのは「両隣(40 度離れた 2 枚)の真ん中」。それより細かいキー(20 度おき = 間は 10 度)は、答えのコマが無いので測れない。",
          "代わりに、キーの間を 40 → 80 → 160 度に広げて、ずれの増え方を見る。", "", "| キーの間 | 作ったコマ | 輪郭 平均 | 輪郭 95% | 手の位置 | 太さの差 | 絵の差 | 模様 平均 |", "|---|---|---|---|---|---|---|---|"]
    fine = {}
    def trial(name, keys_idx, targets):
        acc = []
        for ti in targets:
            lo, hi, bl, pair, t, _ = made(keys_idx, ti, True); o = compare(bl, A[ti], T, pit, *ref_m[ti]); acc.append(o)
            L.append(f"| {name} | {ANG[ti]}({ANG[pair[0]]} と {ANG[pair[1]]} から・t {t:.2f}) | {F(o['edge'], 2)} | {F(o['edge95'])} | {F(o.get('hand'))} | {F(o.get('width'))} | {F(o['img'])} | {F(o['cyan'])} |")
        mean = lambda k: float(np.mean([o[k] for o in acc if o.get(k) is not None])) if any(o.get(k) is not None for o in acc) else None
        fine[name] = {k: mean(k) for k in ("edge", "edge95", "hand", "width", "img", "cyan")}
        L.append(f"| **{name} 平均** | {len(acc)} コマ | {F(fine[name]['edge'], 2)} | {F(fine[name]['edge95'])} | {F(fine[name]['hand'])} | {F(fine[name]['width'])} | {F(fine[name]['img'])} | {F(fine[name]['cyan'])} |")
    trial("40 度(キー 0・40・…・160)", [0, 2, 4, 6, 8], [1, 3, 5, 7])
    trial("40 度(1 コマ抜き。キー 20・60・100・140)", [1, 3, 5, 7], [2, 4, 6])
    trial("80 度(キー 0・80・160)", [0, 4, 8], [1, 2, 3, 5, 6, 7])
    trial("160 度(キー 0・160)", [0, 8], [1, 2, 3, 4, 5, 6, 7])
    # 判定
    L += ["", "## 判定(合格の線は案のまま)", ""]
    ths = [ANG[i] for i in (1, 3, 5, 7)]
    best = {}
    for nm in ("a↓", "a↑", "b"):
        for fn in ("写しだけ", "+流れ"):
            best[f"{nm} {fn}"] = float(np.mean([res["made"][f"{t}/{fn}/{nm}"]["edge"] for t in ths]))
    now_e = float(np.mean([res["now"][t]["edge"] for t in ths])) if res["now"] else None
    nf_e = float(np.mean([res["nowfit"][t]["edge"] for t in ths])) if res["nowfit"] else None
    fl_e = float(np.mean([res["floor"][t]["edge"] for t in ths])) if res["floor"] else None
    L += ["輪郭のずれ(平均。20・60・100・140 度の 4 コマの平均):", "", "| 何 | 輪郭 平均 | 今の腕(頼んだ姿)の何倍 | 今の腕(姿を寄せた)の何倍 | 床の何倍 |", "|---|---|---|---|---|"]
    for k, v in best.items():
        L.append(f"| つないだ腕 {k} | {v:.2f} | {F(v / now_e if now_e else None, 2)} | {F(v / nf_e if nf_e else None, 2)} | {F(v / fl_e if fl_e else None, 2)} |")
    L += [f"| 今の腕(頼んだ姿のまま) | {F(now_e, 2)} | 1.00 | | {F(now_e / fl_e if now_e and fl_e else None, 2)} |", f"| 今の腕(姿を寄せた) | {F(nf_e, 2)} | | 1.00 | {F(nf_e / fl_e if nf_e and fl_e else None, 2)} |", f"| 床 | {F(fl_e, 2)} | | | 1.00 |", ""]
    pick = min(best, key=best.get); v = best[pick]; worst = max(best, key=best.get); vw = best[worst]
    ok1 = now_e is not None and vw <= now_e / 2; ok1f = nf_e is not None and vw <= nf_e / 2; ok2 = fl_e is not None and vw <= fl_e * 1.5
    L.append(f"判定は、6 通りのうちいちばん悪い物({worst} = {vw:.2f})で付ける(いちばん良い物は {pick} = {v:.2f})。")
    L.append(f"- 輪郭のずれが今の腕の半分以下(頼んだ姿のままの今の腕 {F(now_e, 2)}): **{'合格' if ok1 else '不合格'}**({F(vw / now_e if now_e else None, 2)} 倍)")
    L.append(f"- 同じ線を、姿を寄せた今の腕 {F(nf_e, 2)} で(こちらの方が厳しく、形だけの比べ): **{'合格' if ok1f else '不合格'}**({F(vw / nf_e if nf_e else None, 2)} 倍)")
    L.append(f"- 輪郭のずれが床の 1.5 倍以内: **{'合格' if ok2 else '不合格'}**(床 {F(fl_e, 2)} の {F(vw / fl_e if fl_e else None, 2)} 倍。ただし床そのものが大きい = 2 枚のシートで姿が違う。この線は、ほぼ何でも通る)")
    lens = [abs(res["made"][f"{t}/+流れ/b"].get("len") or 0) for t in ths]
    # 腕の長さ: 作ったコマの(上腕 + 前腕)を、両側のキーの長さの平均と比べる(本物のコマとの比は表の「長さの比」)
    keyL = {ANG[i]: M["A"][i]["upper"] + M["A"][i]["fore"] for i in range(9) if "E" in M["A"][i]}
    lk = []
    for t in ths:
        o = res["made"][f"{t}/+流れ/b"]
        if o.get("L"):
            lk.append(abs(o["L"] / ((keyL[t - 20] + keyL[t + 20]) / 2) - 1))
    L.append(f"- 腕の長さの変わりが 3% 以内: **{'合格' if lk and max(lk) <= 0.03 else '不合格'}**(作ったコマの長さ ÷ 両側のキーの長さの平均 − 1 = {' / '.join(f'{x * 100:.2f}%' for x in lk)}(20・60・100・140 度)。"
             f"本物のコマとの比は最大 {max(lens) * 100:.1f}%。キーどうしの長さは {min(keyL.values()):.0f}〜{max(keyL.values()):.0f}px でばらつく = 生成のコマごとの違い。肘がまっすぐに近いコマは肘の読みが怪しい)")
    if res["floor"]:
        for fn in ("写しだけ", "+流れ"):
            je = float(np.mean([res["jump"][f"{t}/{fn}"]["edge"] for t in ths])); ji = float(np.mean([res["jump"][f"{t}/{fn}"]["img"] for t in ths])); fi = float(np.mean([res["floor"][t]["img"] for t in ths]))
            L.append(f"- 乗り換えの段差が床の 2 倍以内({fn}): **{'合格' if je <= fl_e * 2 and ji <= fi * 2 else '不合格'}**(輪郭 {je:.2f} = 床 {fl_e:.2f} の {je / fl_e:.2f} 倍・絵の差 {ji:.1f} = 床 {fi:.1f} の {ji / fi:.2f} 倍)")
    if now_e is not None:
        cmpv = nf_e if nf_e is not None else now_e
        L.append(f"- やめる線(キーを 20 度きざみにしても、輪郭のずれが今の腕より良くならない): 40 度おきのキーで、いちばん悪い物でも {vw:.2f}(今の腕 頼んだ姿 {now_e:.2f}・姿を寄せた {F(nf_e, 2)})→ **{'当たらない(今の腕より良い)' if vw < cmpv else '当たる'}**。20 度おきのキーそのものは、答えのコマが無くて測っていない")
    nf = WORK / "notes.md"
    if nf.exists():
        L += ["", nf.read_text().rstrip()]
    (QA / "keyart_elbow_report.md").write_text("\n".join(L) + "\n")
    (WORK / "score.json").write_text(json.dumps({"res": res, "fine": fine, "best": best, "now": now_e, "nowfit": nf_e, "floor": fl_e}, ensure_ascii=False, indent=1, default=float))
    print("\n".join(L[L.index("## 判定(合格の線は案のまま)"):]))
    print("表:", QA / "keyart_elbow_report.md")


# ---------- 7. 絵と動画 ----------
def keys40():
    T, pit = load_seam(); M = json.loads((WORK / "measure.json").read_text()); A = list(np.load(WORK / "A.npy")); idx = [0, 2, 4, 6, 8]
    return Keys([A[i] for i in idx], [M["A"][i] for i in idx], T, [ANG[i] for i in idx])


NOTE = "コマは 418px で粗い。見るのは形と動きだけ"


def cmd_sheet(a):
    K = keys40(); s = 0.62; w = int(CELL * s); ths = list(range(0, 161, 10))
    rows = [("今の腕", lambda t: now_img(t)), ("つないだ腕 (a) 1 回で乗り換え", lambda t: K.at(t, "a")), ("つないだ腕 (b) 重ねる", lambda t: K.at(t, "b")),
            ("生成の本物のコマ(20 度きざみ。10 度の所は無い)", None)]
    A = list(np.load(WORK / "A.npy"))
    im = Image.new("RGB", (w * len(ths), (w + 26) * len(rows) + 60), "white"); d = ImageDraw.Draw(im)
    for r, (name, fn) in enumerate(rows):
        y = 30 + r * (w + 26); d.text((6, y + 2), name, font=font(16), fill=(200, 0, 0))
        for c, t in enumerate(ths):
            f = fn(t) if fn else (A[t // 20] if t % 20 == 0 else None)
            if f is not None:
                im.paste(Image.fromarray(f).resize((w, w), Image.LANCZOS), (c * w, y + 24))
            if r == 0:
                d.text((c * w + 6, 6), f"{t} 度" + ("(キー)" if t % 40 == 0 else ""), font=font(16), fill=(0, 0, 0))
    d.text((8, im.size[1] - 26), NOTE + "・キー = 0・40・80・120・160 度(間は計算)", font=font(15), fill=(120, 120, 120))
    im.save(QA / "keyart_elbow_frames.png"); print("絵:", QA / "keyart_elbow_frames.png", im.size)


def cmd_video(a):
    K = keys40(); fps = 30; ease = lambda u: 0.5 - 0.5 * math.cos(math.pi * u)
    seq = [0] * 15
    for dur in (4.0,):
        seq += [160 * ease(i / (dur * fps)) for i in range(int(dur * fps) + 1)] + [160] * 10 + [160 * (1 - ease(i / (dur * fps))) for i in range(int(dur * fps) + 1)] + [0] * 15
    for _ in range(2):
        dur = 1.0
        seq += [160 * ease(i / (dur * fps)) for i in range(int(dur * fps) + 1)] + [160] * 5 + [160 * (1 - ease(i / (dur * fps))) for i in range(int(dur * fps) + 1)] + [0] * 8
    s = 1.5; w = int(CELL * s) // 2 * 2; H = w + 56; tmp = WORK / "_video"; tmp.mkdir(exist_ok=True)
    for f in tmp.glob("*.png"):
        f.unlink()
    for n, th in enumerate(seq):
        im = Image.new("RGB", (w * 3, H), "white"); d = ImageDraw.Draw(im)
        for c, (name, f) in enumerate((("今の腕", now_img(th)), ("つないだ腕 (a) 1 回で乗り換え", K.at(th, "a")), ("つないだ腕 (b) 重ねる", K.at(th, "b")))):
            im.paste(Image.fromarray(f).resize((w, w), Image.LANCZOS), (c * w, 56)); d.text((c * w + 8, 6), name, font=font(20), fill=(200, 0, 0))
        d.text((8, 32), f"肘 {th:5.1f} 度   {NOTE}(キー = 0・40・80・120・160 度)", font=font(15), fill=(110, 110, 110))
        im.save(tmp / f"{n:04d}.png")
    out = QA / "keyart_elbow_before_after.mp4"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(fps), "-i", str(tmp / "%04d.png"), "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "16", str(out)], check=True)
    for f in tmp.glob("*.png"):
        f.unlink()
    tmp.rmdir(); print("動画:", out, f"{len(seq)} コマ・{len(seq) / fps:.1f} 秒")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("cmd", choices=["align", "floor-gen", "now", "measure", "score", "sheet", "video", "all"])
    ap.add_argument("--force", action="store_true", help="now: 撮ってあるコマも撮り直す")
    a = ap.parse_args()
    run = {"align": cmd_align, "floor-gen": cmd_floor_gen, "now": cmd_now, "measure": cmd_measure, "score": cmd_score, "sheet": cmd_sheet, "video": cmd_video}
    for c in (["align", "now", "measure", "score", "sheet", "video"] if a.cmd == "all" else [a.cmd]):
        print(f"== {c} =="); run[c](a)


if __name__ == "__main__":
    main()
