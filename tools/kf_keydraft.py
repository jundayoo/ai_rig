#!/usr/bin/env python3
"""絵つなぎリグの 2 つ目の実験(docs/ideas/2026-11-24-next-rig.md の 9 章「実験 ②: 下描き → 清書と、模様の分離」)。

実験 ①(tools/kf_keyart.py)で分かった壁 = キーの絵どうしが揃わない(生成が頼んだ角度・長さ・位置を守らない)。
ここでは頼み方を逆にする: 今のあい(リグ)が「下描き」を出し、生成は肘のまわりの布と つぶれた模様だけを「清書」する。
models/ と runtime/ は読むだけ(今のあいは変えない)。測り方・つなぎ方は kf_keyart.py の関数をそのまま使う(import)。

座標は 2 つ:
  作業のコマ  872px = キャラの px [-450, 30] から 1090px 四方を 0.8 倍(生成に渡すコマは、その中の右上 808px = キャラの [-370, 30] から 1010px)
  測るコマ    498px = 実験 ① と同じ倍率 0.418(実験 ① のコマの左に 80px・下に 80px 足しただけ。x は ① の値 + 80、y は同じ)。表の「コマの px」はこれ。キャラの px = × 2.39

コマンド(順に流す。all = draft → align → measure → keys → sheet → video → report。gen は別に流す = 生成は合わせて 4 回まで):
  draft    下描きを撮る(髪を隠す・armR_shoulder 60・armR_elbow 0/40/80/120/160・開いた手)。腕だけ・体だけの絵も撮る。2×2 のシート(40・80・120・160 度)を 2 通り:
           draft_a.png = 模様つき / draft_b.png = 腕の模様を消した黒い袖。動画用に 0〜160 度を 1 度ずつも撮る(Chrome 9477 と serve.py 8791 が要る)
  gen      清書を 1 回頼む(無料の Codex)。--tag a / b / a2(a をもう 1 回 = 床)/ zoom(腕のアップ 1 コマ)。できた絵は source/arm_sheet/elbow3/clean_<tag>.png
  align    清書の 4 コマを、動いていない体(胴 + 顔)で下描きへ合わせる(ずれ・倍率の表)
  measure  下描き・清書 a・清書 b(・a2)を、kf_keyart.py の測り方で測る(関節・曲げ・長さ・輪郭・体の色・模様・変わった所の地図)
  keys     キーの絵を作る(0 度 = 今の絵そのまま。40〜160 度 = 清書から、変わった腕の所だけを取り込む。b は模様を元の絵から腕の座標で運ぶ)
  sheet    10 度きざみの並べ絵(今の腕 / 実験 ① / 今回)→ docs/qa/cubism/keydraft_elbow_frames.png
  video    0 → 160 → 0 度の動画(左 = 今の腕・中 = 実験 ① のつないだ腕・右 = 今回)→ docs/qa/cubism/keydraft_elbow_before_after.mp4
  report   数字の表 → docs/qa/cubism/keydraft_elbow_report.md

使い方(~/dev/tools/ai_rig で):
  AI_RIG_MODEL=ai4 uv run -q --with websockets --with pillow --with numpy --with scipy --with opencv-python-headless python tools/kf_keydraft.py all
"""
import argparse, asyncio, glob, json, math, os, re, subprocess, sys, time
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy import ndimage as ndi

sys.path.insert(0, str(Path(__file__).parent))
import kf_keyart as K            # 実験 ① の道具(測り方・つなぎ方)。コマの大きさは K.CELL / K.XX / K.YY を差し替えて使う

ROOT = Path(__file__).resolve().parents[1]
SRC1 = ROOT / "source/arm_sheet/elbow2"; WORK1 = SRC1 / "keyart"
SRC = ROOT / "source/arm_sheet/elbow3"; WORK = SRC / "keydraft"
QA = ROOT / "docs/qa/cubism"
ANG = [0, 40, 80, 120, 160]; GEN_ANG = [40, 80, 120, 160]
HIDE = ["back hair", "hair top", "front hair"]
ARM_R = ["arm_upper-r", "arm_fore-r", "arm_rim-r", "hand_rest-r", "hand_open-r", "hand_peace-r"]
ARM_TOP = ["arm_fore-r", "arm_rim-r", "hand_rest-r", "hand_open-r", "hand_peace-r"]      # 服より上に描かれる腕の層
SHOULDER = 60
KEY = "kdkeydraft"
ORG, SC, HI = (-450.0, 30.0), 0.8, 872           # 作業のコマ
GX, GC = 64, 808                                 # 生成に渡すコマ = 作業のコマの [0:808, 64:872](頭が全部入る)
MS, PAD, LO = 0.418, 80, 498                     # 測るコマ(実験 ① + 左と下に 80px)
MORG = (-260.0 - PAD / MS, 140.0)
font = K.font
F = K.F


def use(cell):
    K.CELL = cell; K.YY, K.XX = np.mgrid[0:cell, 0:cell].astype(np.float32)


def hi2lo(img, border=255):
    """作業のコマ(872)→ 測るコマ(498。実験 ① と同じ倍率)"""
    cv2 = K.cv(); k = MS / SC
    M = np.float32([[k, 0, (ORG[0] - MORG[0]) * MS], [0, k, (ORG[1] - MORG[1]) * MS]])
    src = cv2.GaussianBlur(img, (0, 0), 0.6) if img.ndim == 3 else img
    return cv2.warpAffine(src, M, (LO, LO), flags=cv2.INTER_AREA if False else cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=(border,) * 3 if img.ndim == 3 else border)


def lo2hi_pt(p):
    return (np.asarray(p, float) / MS + MORG - ORG) * SC


def seam_lo():
    """付け根の線(実験 ① の物を、測るコマへ)"""
    d = json.loads((WORK1 / "seam.json").read_text()); T = np.float32(d["T"])
    T = np.concatenate([T, np.full(LO - len(T), T[-1], np.float32)]) + PAD
    return T, int(d["pit"]), d["rho"]


def seam_hi():
    T, pit, _ = seam_lo(); ys = (np.arange(HI) / SC + ORG[1] - MORG[1]) * MS
    Th = np.interp(ys, np.arange(LO), T)
    return ((Th / MS + MORG[0] - ORG[0]) * SC).astype(np.float32)


def guide_lo():
    """リグの関節(実験 ① の guide.json。肩 60 度のまま肘だけ曲げる)→ 測るコマ。手首はリグの手の関節で、袖口より先(測る手首とは別の点)"""
    g = json.loads((SRC1 / "guide.json").read_text()); k = 418 / g["refSize"]; out = {}
    for f in g["frames"]:
        out[f["elbow"]] = {n: (np.array(f[n]) * k + [PAD, 0]).tolist() for n in ("shoulder", "elbowPt", "wrist")}
    return out


def load(p):
    return np.asarray(Image.open(p).convert("RGB"))


# ---------- 1. 下描き ----------
def cmd_draft(a):
    from kf_cdp import Page
    D = WORK / "draft"; D.mkdir(parents=True, exist_ok=True); N = WORK / "now"; N.mkdir(exist_ok=True)
    box = [ORG[0], ORG[1], HI / SC, HI / SC]
    vis = lambda names, on: (f"(()=>{{const p=window.__kfq[{json.dumps(KEY)}];for(const L of p.layers){{if(L.meta._kd===undefined)L.meta._kd=L.meta.visible;"
                             f"const hid={json.dumps(HIDE)}.includes(L.name);const inS={json.dumps(names)}.includes(L.name);"
                             f"L.meta.visible=hid?false:({json.dumps(on)}==='only'?(inS?L.meta._kd:false):({json.dumps(on)}==='not'?(inS?false:L.meta._kd):L.meta._kd))}}return 1}})()")

    async def run():
        async with Page() as pg:
            await pg.puppet(KEY)
            for t in ANG:
                await pg.pose(KEY, {"armR_shoulder": SHOULDER, "armR_elbow": t, "armR_hand": 1})
                await pg.ev(vis([], "all")); (await pg.shot_view(KEY, box, SC, (1, 1, 1, 1))).convert("RGB").save(D / f"full_{t:03d}.png")
                await pg.ev(vis(ARM_R, "not")); (await pg.shot_view(KEY, box, SC, (1, 1, 1, 1))).convert("RGB").save(D / f"body_{t:03d}.png")
                await pg.ev(vis(ARM_TOP, "only")); (await pg.shot_view(KEY, box, SC, (0, 0, 0, 0))).save(D / f"armtop_{t:03d}.png")
            await pg.ev(vis([], "all"))
    asyncio.run(run())
    todo = [t for t in range(0, 161) if a.force or not (N / f"{t:03d}.png").exists()]

    async def batch(ts):
        async with Page() as pg:
            await pg.puppet(KEY); await pg.ev(vis([], "all"))
            for t in ts:
                await pg.pose(KEY, {"armR_shoulder": SHOULDER, "armR_elbow": t, "armR_hand": 1})
                (await pg.shot_view(KEY, box, SC, (1, 1, 1, 1))).convert("RGB").save(N / f"{t:03d}.png")
    for i in range(0, len(todo), 40):
        asyncio.run(batch(todo[i:i + 40]))
    cmd_joints(a)
    # シート 2 通り
    cv2 = K.cv()
    for tag in ("a", "b"):
        sheet = Image.new("RGB", (GC * 2, GC * 2), "white")
        for i, t in enumerate(GEN_ANG):
            f = load(D / f"full_{t:03d}.png")
            if tag == "b":
                f = strip_pattern(f, arm_mask(t)); Image.fromarray(f).save(D / f"nopat_{t:03d}.png")
            sheet.paste(Image.fromarray(f[0:GC, GX:GX + GC]), ((i % 2) * GC, (i // 2) * GC))
        sheet.save(SRC / f"draft_{tag}.png")
    print(f"下描き: {SRC}/draft_a.png(模様つき)・draft_b.png(模様なし)。1 コマ {GC}px = キャラの {GC / SC:.0f}px(実験 ① は 418px = 1000px)。動画用 {len(todo)} コマ")


JPTS = [["arm_upper-r", 298, 560], ["arm_fore-r", 258, 855], ["arm_fore-r", 212, 1150], ["hand_open-r", 203, 1215]]     # 肩・肘・手首・手の中(models/ai4 の腕の関節。arms.src.json)


def cmd_joints(a):
    """リグの関節が、肘 0〜160 度でどこに描かれるか(キャラの px)。下描きは「どの点がどこへ行ったか」をリグが知っている絵 = 測らずに済む"""
    from kf_cdp import Page

    async def run():
        async with Page() as pg:
            await pg.puppet(KEY); out = {}
            for t in range(0, 161):
                V = {"armR_shoulder": SHOULDER, "armR_elbow": t, "armR_hand": 1}
                out[t] = await pg.ev(f"(()=>{{const p=window.__kfq[{json.dumps(KEY)}];const V={json.dumps(V)};return {json.dumps(JPTS)}.map(([n,x,y])=>p.pointAt(n,x,y,V))}})()")
            return out
    (WORK / "joints.json").write_text(json.dumps(asyncio.run(run()))); print("リグの関節:", WORK / "joints.json")


def sk_rig(t):
    """リグの骨組み(作業のコマの px)"""
    S, E, W, C = (((np.array(q) - ORG) * SC) for q in json.loads((WORK / "joints.json").read_text())[str(int(t))])
    return {"S": S, "E": E, "W": W, "u3": K.unit(C - W)}


def arm_mask(t):
    """下描きの腕(見えている所)。体だけの絵との差 + 服より上の腕の層の濃さ"""
    D = WORK / "draft"; full, body = load(D / f"full_{t:03d}.png").astype(int), load(D / f"body_{t:03d}.png").astype(int)
    top = np.asarray(Image.open(D / f"armtop_{t:03d}.png").convert("RGBA"))[..., 3] > 127
    m = (np.abs(full - body).max(2) > 10) | top
    return ndi.binary_opening(ndi.binary_fill_holes(m), iterations=1)


def cyan_hi(img):
    r, g, b = (img[..., i].astype(int) for i in range(3))
    return (b - r > 22) & (b > 60) & (g - r > 8)


def strip_pattern(img, arm):
    """腕の模様(水色)を、まわりの袖の色で埋める"""
    cv2 = K.cv(); skin = (img[..., 0].astype(int) > 170) & (img[..., 0].astype(int) - img[..., 2] > 10)
    wide = ndi.binary_dilation(arm, iterations=2)          # 縁のぼかしの画素に残る水色も消す
    m = ndi.binary_dilation(cyan_hi(img) & wide & ~skin, iterations=4) & wide & ~ndi.binary_dilation(skin, iterations=2)
    ok = arm & ~m & ~skin                                # 埋める色は、腕の中の模様でない画素から(白い地を引き込まない)
    idx = ndi.distance_transform_edt(~ok, return_distances=False, return_indices=True)
    fill = img[idx[0], idx[1]].astype(np.float32); out = img.astype(np.float32).copy(); out[m] = fill[m]
    sm = cv2.GaussianBlur(np.where(arm[..., None], out, fill), (0, 0), 3)
    out[m] = sm[m]
    rim = m & ~arm; out[rim] = out[rim] * 0.5 + 127.5       # 腕の外側の縁の画素は、白と半分ずつ
    return np.clip(out, 0, 255).astype(np.uint8)


# ---------- 2. 清書を頼む ----------
MAXGEN = 4


def cmd_gen(a):
    tag = a.tag
    dst = SRC / f"clean_{tag}.png"
    done = sorted(SRC.glob("clean_*.png"))
    if dst.exists():
        print(dst.name, "はもうある(作り直さない)"); return
    if len(done) >= MAXGEN:
        sys.exit(f"生成は合わせて {MAXGEN} 回まで(もう {len(done)} 枚ある)")
    src_img = {"a": "draft_a.png", "a2": "draft_a.png", "b": "draft_b.png", "b2": "draft_b.png", "zoom": "draft_zoom.png"}[tag]
    prm = SRC / {"a": "prompt_a.txt", "a2": "prompt_a.txt", "b": "prompt_b.txt", "b2": "prompt_b.txt", "zoom": "prompt_zoom.txt"}[tag]
    ext = Path.home() / ".claude/skills/codex-image/extract_codex_image.py"; tmp = WORK / "_gen" / tag; tmp.mkdir(parents=True, exist_ok=True)
    log = SRC / f"clean_{tag}.codex.log"; text = prm.read_text(); asked = text.splitlines()
    base = next(l for l in asked if l.startswith("JOB ")).strip(); mark = f"{base} run-{tag}"
    if log.exists():              # 生成は済んでいて、回収だけ失敗した時(生成はやり直さない = 回数を使わない)
        since = log.stat().st_mtime - 900; print("生成の記録がある → 回収だけ")
    else:
        since = time.time()
        with open(log, "w") as fout:
            subprocess.run(["codex", "exec", "-s", "read-only", "--skip-git-repo-check", "-i", str(SRC / src_img)], input=text.replace(base, mark, 1).encode(), stdout=fout, stderr=subprocess.STDOUT, cwd=tmp)
    paid = [l for l in log.read_text(errors="replace").splitlines() if re.search(r"api\.openai\.com|openai_key", l) and l.strip() not in [x.strip() for x in asked]]
    if paid:
        sys.exit("有料の道の跡がある(使わない): " + paid[0][:200])
    # 自分の記録だけを拾う(ほかの係も Codex を流している): 頼んだ文の 1 行目の印が入っている記録(印は絵の後ろに来るので、全部読む)
    cands = [f for f in glob.glob(os.path.expanduser("~/.codex/sessions/**/rollout-*.jsonl"), recursive=True) if os.path.getmtime(f) >= since - 5]
    body = {f: open(f, errors="ignore").read() for f in cands}
    mine = [f for f in cands if mark in body[f]] or [f for f in cands if base in body[f] and base + " run-" not in body[f]]
    if not mine:
        sys.exit(f"自分の記録が見つからない({log})")
    r = subprocess.run([sys.executable, str(ext), str(tmp), max(mine, key=os.path.getmtime)], capture_output=True, text=True)
    got = sorted(tmp.glob("codex_img_*.png"))
    if not got:
        sys.exit("絵が回収できなかった: " + r.stdout[-300:] + r.stderr[-300:])
    got[-1].rename(dst); print("置いた:", dst, Image.open(dst).size, f"({time.time() - since:.0f} 秒)")


# ---------- 腕のアップ(1 コマ) ----------
ZVIEW, ZS, ZANG = [-110, 200, 600, 600], 2.0, 120          # キャラの px の箱・倍率・肘の角度(腕が 1000px 前後)


def cmd_zoomdraft(a):
    from kf_cdp import Page

    async def run():
        async with Page() as pg:
            await pg.puppet(KEY)
            await pg.ev(f"(()=>{{const p=window.__kfq[{json.dumps(KEY)}];for(const L of p.layers)if({json.dumps(HIDE)}.includes(L.name))L.meta.visible=false;return 1}})()")
            await pg.pose(KEY, {"armR_shoulder": SHOULDER, "armR_elbow": ZANG, "armR_hand": 1})
            (await pg.shot_view(KEY, ZVIEW, ZS, (1, 1, 1, 1))).convert("RGB").save(SRC / "draft_zoom.png")
            (await pg.shot_view(KEY, ZVIEW, 1.0, (1, 1, 1, 1))).convert("RGB").save(WORK / "zoom_native.png")
    asyncio.run(run()); print("腕のアップの下描き:", SRC / "draft_zoom.png", Image.open(SRC / "draft_zoom.png").size)


def edge_width(img, scale, keep=None):
    """線のぼけ幅(キャラの px): 黒い袖と白い地の境目で、明るさの段 ÷ 明るさの傾き。境目の画素の中央の値。keep = 測る所(無ければ全部)"""
    cv2 = K.cv(); L = cv2.cvtColor(img, cv2.COLOR_RGB2GRAY).astype(np.float32); k = max(3, int(round(6 * scale)) | 1)
    gx, gy = cv2.Sobel(L, cv2.CV_32F, 1, 0, ksize=3) / 8, cv2.Sobel(L, cv2.CV_32F, 0, 1, ksize=3) / 8; g = np.hypot(gx, gy)
    hi, lo = ndi.maximum_filter(L, k), ndi.minimum_filter(L, k); step = hi - lo
    ridge = (g >= ndi.maximum_filter(g, k) - 1e-3) & (g > 4) & (step > 150) & (hi > 235) & (lo < 70)
    if keep is not None:
        ridge &= keep
    if ridge.sum() < 30:
        return None, 0
    return float(np.median(step[ridge] / (g[ridge] + 1e-6)) / scale), int(ridge.sum())


def cmd_zoom(a):
    """腕のアップの清書を、下描きへ合わせて、線の細かさ(ぼけ幅)と姿のずれを測る"""
    if not (SRC / "clean_zoom.png").exists():
        print("clean_zoom.png が無い(gen --tag zoom がまだ)"); return
    cv2 = K.cv(); d = load(SRC / "draft_zoom.png"); n = d.shape[0]; c = np.asarray(Image.open(SRC / "clean_zoom.png").convert("RGB").resize((n, n), Image.LANCZOS))
    use(n); mask = np.zeros((n, n), bool); mask[:, int((350 - ZVIEW[0]) * ZS):] = True
    p, c0, c1 = K.align_one(c, d, mask); c = K.warp_sim(c, *p); Image.fromarray(c).save(WORK / "zoom_aligned.png")
    # アップのコマを、作業のコマへ戻して(倍率 0.8 ÷ 2.0)、ほかと同じ測り方で姿を測る
    k = SC / ZS; small = cv2.resize(c, (int(round(n * k)),) * 2, interpolation=cv2.INTER_AREA); full = load(WORK / "draft" / f"full_{ZANG:03d}.png").copy()
    x0, y0 = int(round((ZVIEW[0] - ORG[0]) * SC)), int(round((ZVIEW[1] - ORG[1]) * SC)); full[y0:y0 + small.shape[0], x0:x0 + small.shape[1]] = small
    use(LO); T, pit, rho = seam_lo(); K.RHO = rho; G = guide_lo(); E0 = np.array(G[0]["elbowPt"]); dl = hi2lo(load(WORK / "draft" / f"full_{ZANG:03d}.png")); mr, sr = K.measure(dl, T, pit, G[ZANG])
    o, _, _ = versus(hi2lo(full), dl, mr, sr, T, pit, {"shoulder": G[ZANG]["shoulder"], "elbowPt": mr["E"], "wrist": mr["W"]}, E0)
    # ぼけ幅: 肘のまわりを除いた、腕の外の輪郭で
    E = ((np.array(G[ZANG]["elbowPt"]) / MS + MORG) - ZVIEW[:2]); far = lambda s: np.hypot(*(np.mgrid[0:int(600 * s), 0:int(600 * s)][::-1] / s - E[:, None, None])) > ELBOW_R / MS
    left = lambda s: np.mgrid[0:int(600 * s), 0:int(600 * s)][1] / s < (300 - ZVIEW[0])
    res = {"align": {"dx": p[0] / ZS, "dy": p[1] / ZS, "scale": p[2], "before": c0, "after": c1}, "pose": o, "width": {}}
    hs = clean_hi("a")[ZANG][y0:y0 + small.shape[0], x0:x0 + small.shape[1]] if (WORK / "clean_a.npy").exists() else None
    for name, im, s in (("元の絵(リグの絵を等倍で撮った物)", load(WORK / "zoom_native.png"), 1.0), ("アップの下描き(リグの絵を 2 倍で撮った物)", d, ZS), ("アップの清書", c, ZS), ("シートの清書 a(同じ所)", hs, SC)):
        if im is not None:
            im = np.asarray(Image.fromarray(im).resize((n, n), Image.BICUBIC)); s2 = n / 600       # 同じ大きさ(アップのコマ)にそろえてから測る(大きさが違うと、この測り方は数字が変わる)
            res["width"][name] = edge_width(im, s2, far(s2)[:n, :n] & left(s2)[:n, :n])
    raw = Image.open(SRC / "clean_zoom.png").size; res["raw"] = raw
    (WORK / "zoom.json").write_text(json.dumps(res, ensure_ascii=False, indent=1, default=float))
    print(f"腕のアップ(肘 {ZANG} 度・できた絵 {raw[0]}x{raw[1]} = キャラの px の {raw[0] / 600:.2f} 倍): ずれ dx {p[0] / ZS:+.2f} dy {p[1] / ZS:+.2f} 倍率 {p[2]:.4f}  肘 {F(o.get('dE'))} 手首 {F(o.get('dW'))} 輪郭(肘の外) {F(o['edgeFar'], 2)}")
    for k2, v in res["width"].items():
        print(f"  ぼけ幅 {k2}: {F(v[0], 2)} px(キャラの px・{v[1]} 画素)")
    tile = Image.new("RGB", (n * 2, n), "white"); tile.paste(Image.fromarray(d), (0, 0)); tile.paste(Image.fromarray(c), (n, 0)); tile.save(QA / "keydraft_elbow_zoom.png")


# ---------- 3. 合わせる ----------
def static_hi():
    """動いていない体(生成に渡すコマの px): 胴(キャラの x 430 以上・y 500〜950)と顔(x 420 以上・y 390 より上)。腕と手が通る所は入れない"""
    m = np.zeros((GC, GC), bool); cx = lambda x: int((x - ORG[0]) * SC) - GX; cy = lambda y: int((y - ORG[1]) * SC)
    m[cy(500):cy(950), cx(430):] = True; m[:cy(390), cx(420):] = True
    return m


def tags():
    return [t for t in ("a", "b", "a2", "b2") if (SRC / f"clean_{t}.png").exists()]


def draft_of(tag, t):
    D = WORK / "draft"
    return load(D / (f"nopat_{t:03d}.png" if tag.startswith("b") and t else f"full_{t:03d}.png"))


def cmd_align(a):
    use(GC); mask = static_hi(); out = {}
    for tag in tags():
        im = Image.open(SRC / f"clean_{tag}.png").convert("RGB"); raw = im.size
        sh = np.asarray(im.resize((GC * 2, GC * 2), Image.LANCZOS)); rows, stack = [], []
        for i, t in enumerate(GEN_ANG):
            cell = sh[(i // 2) * GC:(i // 2 + 1) * GC, (i % 2) * GC:(i % 2 + 1) * GC]; d = draft_of(tag, t)
            p, c0, c1 = K.align_one(cell, d[0:GC, GX:GX + GC], mask)
            full = d.copy(); full[0:GC, GX:GX + GC] = K.warp_sim(cell, *p)          # コマの外(左の 64px・下の 64px)は下描きのまま
            stack.append(full); k = 1 / SC
            rows.append({"elbow": t, "dx": round(p[0] * k, 2), "dy": round(p[1] * k, 2), "scale": round(p[2], 4), "before": round(c0, 2), "after": round(c1, 2)})
        np.save(WORK / f"clean_{tag}.npy", np.stack(stack)); out[tag] = {"raw": raw, "rows": rows}
        print(f"[clean_{tag}.png {raw[0]}x{raw[1]} → 1 コマ {raw[0] / 2:.0f}px] 下描きへ合わせる。ずれ(キャラの px)・倍率・動いていない体の絵の差(0〜255。前 → 後)")
        for r in rows:
            print(f"  {r['elbow']:3d} 度  dx {r['dx']:+6.2f}  dy {r['dy']:+6.2f}  倍率 {r['scale']:.4f}  差 {r['before']:.2f} → {r['after']:.2f}")
    (WORK / "align.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))


def clean_hi(tag):
    """合わせた清書(作業のコマ)。角度 → 絵。0 度は下描き(= 今の絵)"""
    A = np.load(WORK / f"clean_{tag}.npy"); d = {0: load(WORK / "draft" / "full_000.png")}
    d.update({t: A[i] for i, t in enumerate(GEN_ANG)})
    return d


def exp1_lo(tag):
    """実験 ① の合わせたコマ(418px)を、測るコマ(498px)へ(左と下に白を足すだけ)"""
    A = np.load(WORK1 / f"{tag}.npy"); out = {}
    for i, t in enumerate(K.ANG if hasattr(K, "ANG") else range(0, 161, 20)):
        f = np.full((LO, LO, 3), 255, np.uint8); f[:418, PAD:PAD + 418] = A[i]; out[t] = f
    return out


# ---------- 4. 測る ----------
ELBOW_R = 60        # 「肘のまわり」= リグの肘の点から 60px(測るコマ。キャラの 144px = 腕の太さの約 1.1 倍)


def patch_shift(ma, mb, keep, rad, search, unit):
    """模様の角のずれ: 下描きの模様 mb の角ごとに、まわり(半径 rad)の模様の形を、清書の模様 ma の中で ±search の範囲で探して、いちばん合う所までのずれ。
    keep = 測る所(肘のまわりの外)。unit = 1 キャラ px が何 px か。合う所が無い角(合い方 0.6 未満)は「見つからない」= ずれ search として数える。返す値はキャラの px"""
    cv2 = K.cv(); ga, gb = (cv2.GaussianBlur(m.astype(np.float32), (0, 0), 1.0) for m in (ma, mb))
    c = cv2.goodFeaturesToTrack(gb, 120, 0.08, max(4, rad), blockSize=5); h, w = mb.shape; d = []; miss = 0
    for x, y in ([] if c is None else c.reshape(-1, 2).round().astype(int)):
        if not keep[y, x] or min(x, y) < rad + search or x >= w - rad - search or y >= h - rad - search:
            continue
        r = cv2.matchTemplate(ga[y - rad - search:y + rad + search + 1, x - rad - search:x + rad + search + 1], gb[y - rad:y + rad + 1, x - rad:x + rad + 1], cv2.TM_CCOEFF_NORMED)
        _, mx, _, loc = cv2.minMaxLoc(r)
        if not np.isfinite(mx) or mx < 0.6:
            miss += 1; d.append(float(search))
        else:
            d.append(math.hypot(loc[0] - search, loc[1] - search))
    if len(d) < 3:
        return None
    d = np.array(d) / unit
    return {"n": int(len(d)), "miss": miss, "med": float(np.median(d)), "p95": float(np.percentile(d, 95)), "in2": float((d <= 2).mean())}


def versus(img, ref, mref, sgref, T, pit, G, E0):
    """img(清書・実験 ① のコマ)を、下描き ref と同じ測り方で比べる(測るコマの px)"""
    m, sg = K.measure(img, T, pit, G); o = {"sus": list(m["sus"])}
    far = np.hypot(K.XX - E0[0], K.YY - E0[1]) > ELBOW_R
    ea, eb = K.edge_of(sg["arm"], T), K.edge_of(sgref["arm"], T)
    o["edge"], o["edge95"] = K.chamfer(ea, eb); o["edgeFar"], o["edgeFar95"] = K.chamfer(ea & far, eb & far)
    if "E" in m and "E" in mref:
        g = lambda k: np.array(m[k]) - np.array(mref[k])
        o.update(dE=float(np.linalg.norm(g("E"))), dW=float(np.linalg.norm(g("W"))), dC=float(np.linalg.norm(g("C"))), bend=m["bend"], dBend=m["bend"] - mref["bend"],
                 upper=m["upper"], fore=m["fore"], L=m["upper"] + m["fore"], dL=m["upper"] + m["fore"] - mref["upper"] - mref["fore"], corner=m.get("cornerRatio"), iou=m["iou"],
                 E=m["E"], W=m["W"], C=m["C"], S=m["S"])
        wa, wb = (np.array([np.nan if v is None else v for v in x["width"]]) for x in (m, mref))
        ok = ~np.isnan(wa) & ~np.isnan(wb) & ~np.array(m["widthSus"]) & ~np.array(mref["widthSus"])
        o["width"] = float(np.abs(wa - wb)[ok].mean()) if ok.sum() >= 6 else None
    ca, cb = K.cyan_of(img, sg["arm"]), K.cyan_of(ref, sgref["arm"])
    o["cyan"], o["cyan95"] = K.chamfer(ca, cb); o["cyanFar"], o["cyanFar95"] = K.chamfer(ca & far, cb & far)
    o["corner2"] = patch_shift(ca, cb, far, 6, 8, MS)
    st = np.zeros((LO, LO), bool); lx = lambda x: int((x - MORG[0]) * MS); ly = lambda y: int((y - MORG[1]) * MS)
    st[ly(500):ly(950), lx(430):lx(640)] = True; st[:ly(390), lx(420):lx(640)] = True
    o["body"] = float(np.abs(img.astype(float) - ref.astype(float))[st].mean())
    return o, m, sg


def change_map(c, d, arm_d, E_hi, pit_hi):
    """清書で変わった所の地図(作業のコマ)。変わった量 = 色の差(0〜255。12 までは色味の違いとして数えない)を、場所ごとに足して割合にする"""
    cv2 = K.cv(); g = lambda x: cv2.GaussianBlur(x.astype(np.float32), (0, 0), 1.2)
    diff = np.abs(g(c) - g(d)).max(2); e = np.clip(diff - 12, 0, None)
    inside = np.zeros((HI, HI), bool); inside[0:GC, GX:] = True; e[~inside] = 0
    yy, xx = np.mgrid[0:HI, 0:HI]; R = ELBOW_R / MS * SC
    elbow = np.hypot(xx - E_hi[0], yy - E_hi[1]) < R; pit = np.hypot(xx - pit_hi[0], yy - pit_hi[1]) < R * 0.6
    armz = ndi.binary_dilation(arm_d | ((np.abs(c.astype(int) - d.astype(int)).max(2) > 40) & ndi.binary_dilation(arm_d, iterations=24)), iterations=6)
    skin = (c[..., 0].astype(int) > 170) & (c[..., 0].astype(int) - c[..., 2] > 10)
    hand = armz & ndi.binary_dilation(skin & armz, iterations=4)
    fg = ndi.binary_dilation((d.astype(int).min(2) < 238) | (c.astype(int).min(2) < 238), iterations=3)
    reg = {"肘のまわり": elbow & armz, "脇": pit & ~elbow, "手": hand & ~elbow & ~pit, "腕のほかの所": armz & ~elbow & ~pit & ~hand, "体と顔": fg & ~armz & ~pit & ~elbow, "地(白)": ~fg & ~armz & ~pit & ~elbow}
    tot = float(e.sum()) + 1e-9; big = diff > 40; big[~inside] = False; nb = float(big.sum()) + 1e-9
    return {k: {"energy": float(e[v].sum() / tot), "px": float(big[v].sum() / nb), "mean": float(diff[v & inside].mean()) if (v & inside).any() else 0.0} for k, v in reg.items()}, diff


def cmd_measure(a):
    use(LO); T, pit, rho = seam_lo(); K.RHO = rho; G = guide_lo()
    E0 = np.array(G[0]["elbowPt"]); res = {"draft": {}, "sets": {}, "floor": {}, "map": {}, "pat_b": {}}
    dr, dm = {}, {}
    for t in ANG:                                       # 下描き(今の腕)を、リグの関節と比べる
        dr[t] = hi2lo(load(WORK / "draft" / f"full_{t:03d}.png")); m, sg = K.measure(dr[t], T, pit, G[t]); dm[t] = (m, sg)
        r = {k: m.get(k) for k in ("S", "E", "W", "C", "bend", "upper", "fore", "iou", "cornerRatio", "sus", "handLen")}
        if "E" in m:
            r["dE"] = float(np.linalg.norm(np.array(m["E"]) - G[t]["elbowPt"])); r["dW"] = float(np.linalg.norm(np.array(m["W"]) - G[t]["wrist"])); r["L"] = m["upper"] + m["fore"]
            r["width"] = float(np.nanmedian([w for w in m["width"] if w]))
        res["draft"][t] = r
    # 模様なしの下描き(b の相手)
    dnb = {t: hi2lo(draft_of("b", t)) for t in GEN_ANG}
    sets = {}
    if (WORK1 / "A.npy").exists():
        sets["実験 ① sheet"] = (exp1_lo("A"), dr)
    if (WORK1 / "B.npy").exists():
        sets["実験 ① sheet_b"] = (exp1_lo("B"), dr)
    for tag in tags():
        H = clean_hi(tag); sets[f"清書 {tag}"] = ({t: hi2lo(H[t]) for t in GEN_ANG}, dnb if tag.startswith("b") else dr)
    keep = {}
    for name, (fr, ref) in sets.items():
        res["sets"][name] = {}
        for t in GEN_ANG:
            g = {"shoulder": G[t]["shoulder"], "elbowPt": dm[t][0].get("E", G[t]["elbowPt"]), "wrist": dm[t][0].get("W", G[t]["wrist"])}
            mr, sr = (dm[t] if ref is dr else K.measure(ref[t], T, pit, g))
            o, m, sg = versus(fr[t], ref[t], mr, sr, T, pit, g, E0); res["sets"][name][t] = o; keep[(name, t)] = (fr[t], m, sg)
    # 床: 同じ頼み方 2 枚の差
    for name, x, y in (("実験 ①(sheet_b と sheet)", "実験 ① sheet_b", "実験 ① sheet"), ("今回(清書 a2 と a)", "清書 a2", "清書 a"), ("今回(清書 b2 と b)", "清書 b2", "清書 b")):
        if x in sets and y in sets:
            res["floor"][name] = {}
            for t in GEN_ANG:
                g = {"shoulder": G[t]["shoulder"], "elbowPt": G[t]["elbowPt"], "wrist": G[t]["wrist"]}
                fy, my, sy = keep[(y, t)]; o, _, _ = versus(keep[(x, t)][0], fy, my, sy, T, pit, g, E0); res["floor"][name][t] = o
    # 変わった所の地図・(a) 模様の角(作業のコマで細かく)・(b) 運んだ模様
    E_hi = lo2hi_pt(E0); pit_hi = lo2hi_pt((T[pit], pit)); Th = seam_hi(); R = ELBOW_R / MS * SC; tiles = []
    for tag in tags():
        H = clean_hi(tag); res["map"][tag] = {}
        for t in GEN_ANG:
            d = draft_of(tag, t); am = arm_mask(t); mp, diff = change_map(H[t], d, am, E_hi, pit_hi); res["map"][tag][t] = mp
            if tag.startswith("a"):
                zone = ndi.binary_dilation(am, iterations=10); yy, xx = np.mgrid[0:HI, 0:HI]
                c = patch_shift(cyan_hi(H[t]) & zone, cyan_hi(d) & am, np.hypot(xx - E_hi[0], yy - E_hi[1]) > R, 14, 16, SC)
                if c:
                    res["map"][tag][t]["cornerHi"] = c
            heat = np.clip(diff * 3, 0, 255).astype(np.uint8); tile = np.concatenate([d, H[t], np.dstack([heat, heat // 3, 255 - heat])], 1)[:GC, :]
            tiles.append((f"清書 {tag}・肘 {t} 度   左 = 下描き / 中 = 清書 / 右 = 変わった量(赤いほど大きい)", tile, [(E_hi + (k * HI, 0), R) for k in range(3)]))
    if tiles:
        s = 0.42; w, h = int(HI * 3 * s), int(GC * s); im = Image.new("RGB", (w * 2, (h + 24) * ((len(tiles) + 1) // 2)), "white"); dw = ImageDraw.Draw(im)
        for i, (name, tile, cs) in enumerate(tiles):
            x, y = (i % 2) * w, (i // 2) * (h + 24); im.paste(Image.fromarray(tile).resize((w, h), Image.LANCZOS), (x, y + 24)); dw.text((x + 6, y + 3), name, font=font(14), fill=(200, 0, 0))
            for c, r in cs:
                dw.ellipse([x + (c[0] - r) * s, y + 24 + (c[1] - r) * s, x + (c[0] + r) * s, y + 24 + (c[1] + r) * s], outline=(0, 200, 0), width=1)
        im.save(QA / "keydraft_elbow_changemap.png")
    if "b" in tags():
        use(HI); H = clean_hi("b")
        for t in GEN_ANG:
            pat, onsl = carry_pattern(H[t], t, dm, Th); d = load(WORK / "draft" / f"full_{t:03d}.png"); am = arm_mask(t)
            far = np.hypot(K.XX - E_hi[0], K.YY - E_hi[1]) > R; ca, cb = pat[..., 3] > 127, cyan_hi(d) & am
            e, e95 = K.chamfer(ca & far, cb & far); cs = patch_shift(ca, cb, far, 14, 16, SC)
            res["pat_b"][t] = {"onSleeve": onsl, "cyanFar": None if e is None else e / SC, "cyanFar95": None if e95 is None else e95 / SC, "corner": cs}
        use(LO)
    (WORK / "measure.json").write_text(json.dumps(res, ensure_ascii=False, indent=1, default=float))
    for name in res["sets"]:
        print(f"[{name}] 下描き(今の腕)との差。測るコマの px(× 2.39 = キャラの px)")
        for t in GEN_ANG:
            o = res["sets"][name][t]
            print(f"  {t:3d} 度  肘 {F(o.get('dE'))} 手首 {F(o.get('dW'))} 手 {F(o.get('dC'))}  曲げの差 {F(o.get('dBend'))}  長さ {F(o.get('L'))}({F(o.get('dL'))})  輪郭 {F(o['edge'], 2)} 肘の外 {F(o['edgeFar'], 2)}  体の色 {F(o['body'], 2)}  模様(肘の外) {F(o.get('cyanFar'), 2)}  角の丸さ {F(o.get('corner'), 2)}  {' / '.join(o['sus'])}")


def sk_hi(m):
    return {"S": lo2hi_pt(m["S"]), "E": lo2hi_pt(m["E"]), "W": lo2hi_pt(m["W"]), "u3": K.unit(np.array(m["C"]) - np.array(m["W"]))}


def carry_pattern(clean, t, dm, Th):
    """(b) 模様を、元の絵(肘 0 度 = 今の絵)から腕の座標で運ぶ。返す物: 運んだ模様(RGBA・作業のコマ)と、清書の袖の上に乗った割合。K.CELL = HI で呼ぶ"""
    cv2 = K.cv(); src = load(WORK / "draft" / "full_000.png"); a0 = arm_mask(0)
    al = cv2.GaussianBlur((cyan_hi(src) & a0).astype(np.float32), (0, 0), 0.8) * 255
    mx, my, _ = K.inv_map(sk_rig(t), sk_rig(0), NOSEAM)
    pat = cv2.remap(np.dstack([src.astype(np.float32), al]), mx, my, cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0, 0))
    body = load(WORK / "draft" / f"body_{t:03d}.png").astype(int)
    sleeve = ((np.abs(clean.astype(int) - body).max(2) > 10) | (np.asarray(Image.open(WORK / "draft" / f"armtop_{t:03d}.png").convert("RGBA"))[..., 3] > 127)) & ndi.binary_dilation(arm_mask(t), iterations=24)
    sleeve &= ~((clean[..., 0].astype(int) > 170) & (clean[..., 0].astype(int) - clean[..., 2] > 10))
    on = pat[..., 3] > 127
    return pat, float((on & sleeve).sum() / (on.sum() + 1e-9))


# ---------- 5. キーの絵 ----------
NOSEAM = np.full(HI, 1e9, np.float32)
R1, R2 = 1.15, 1.9          # 清書を取り込む所: リグの肘の点から、肘のまわりの半径の R1 倍までは全部・R2 倍で 0(間はなだらかに)


def make_key(tag, t, take, dm=None, Th=None):
    """キーの絵(作業のコマ)。0 度 = 今の絵そのまま。ほかは下描き(= 今の絵)に、清書の「変わる所」だけを、ぼかした縁で取り込む。
    take = elbow(肘のまわりだけ。手・袖口・肘から遠い模様は今の絵のまま)/ arm(腕を丸ごと清書から)"""
    cv2 = K.cv(); d = load(WORK / "draft" / f"full_{t:03d}.png")
    if t == 0:
        return d
    c = clean_hi(tag)[t].astype(np.float32); am = arm_mask(t); body = load(WORK / "draft" / f"body_{t:03d}.png").astype(int)
    if tag.startswith("b"):
        pat, _ = carry_pattern(c.astype(np.uint8), t, dm, Th)
        sleeve = ((np.abs(c.astype(int) - body).max(2) > 10) & ndi.binary_dilation(am, iterations=24)) | am
        al = (pat[..., 3:4] / 255) * cv2.GaussianBlur(sleeve.astype(np.float32), (0, 0), 1.0)[..., None]
        lum = np.clip(cv2.GaussianBlur(c, (0, 0), 6).mean(2, keepdims=True) / 40.0, 0.75, 1.15)        # 清書の袖の明るさ(しわの影)を、模様にも少し掛ける
        c = c * (1 - al) + np.clip(pat[..., :3] * lum, 0, 255) * al
    zone = ndi.binary_dilation(am | ((np.abs(c.astype(int) - body).max(2) > 10) & ndi.binary_dilation(am, iterations=24)), iterations=5)
    w = cv2.GaussianBlur(zone.astype(np.float32), (0, 0), 2.0)
    if take == "elbow":
        E = lo2hi_pt(guide_lo()[t]["elbowPt"]); R = ELBOW_R / MS * SC; yy, xx = np.mgrid[0:HI, 0:HI]
        u = np.clip((R2 * R - np.hypot(xx - E[0], yy - E[1])) / ((R2 - R1) * R), 0, 1); w = w * (u * u * (3 - 2 * u))
    w[:, :GX] = 0; w[GC:, :] = 0
    return np.clip(d * (1 - w[..., None]) + c * w[..., None], 0, 255).astype(np.uint8)


class HKeys(K.Keys):
    """K.Keys を、作業のコマ(872px)で使う。腕の形は「体だけの絵との差」から取る(手が顔や胴に重なっても切れない)。体は、腕を消して撮った絵そのまま"""
    def __init__(self, frames, sks, masks, body, T, angles):
        self.top = [(np.asarray(Image.open(WORK / "draft" / f"armtop_{t:03d}.png").convert("RGBA"))[..., 3] > 127).astype(np.float32) for t in angles]
        cv2 = K.cv(); self.T = T; self.ang = angles; self.img = frames; self.sk = sks; self.body = body.astype(np.float32)
        self.rgba = [np.dstack([f.astype(np.float32), cv2.GaussianBlur(m.astype(np.float32), (0, 0), 1.2) * 255]) for f, m in zip(frames, masks)]

    def warp(self, k, Tg):
        # 付け根の線は使わない(K.inv_map は「線より右は動かさない」作りで、顔や胴に重なった手が置き去りになる)。肩と上腕はリグで全キー同じ位置なので、付け根は動かない
        cv2 = K.cv(); mx, my, valid = K.inv_map(Tg, self.sk[k], NOSEAM)
        out = cv2.remap(self.rgba[k], mx, my, cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=(255, 255, 255, 0))
        # 深く曲げたキーでは、手と前腕が「肘の角の二等分線」をまたいで上腕の側に重なる。K.inv_map は画素を位置だけで上腕 / 前腕に分けるので、
        # またいだ手が上腕の絵として置き去りになる。リグの層(前腕と手 = 服より上の層)で見分けて、肘から離れた所では、違う側の絵を捨てる
        lab = cv2.remap(self.top[k], mx, my, cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=0) > 0.5
        E = Tg["E"]; u1, u2 = K.unit(Tg["S"] - E), K.unit(Tg["W"] - E); bb = u1 + u2; bb = K.unit(bb) if np.linalg.norm(bb) > 1e-3 else K.perp(u1)
        cr = lambda q0, q1: bb[0] * q1 - bb[1] * q0
        seg1 = np.sign(cr(K.XX - E[0], K.YY - E[1])) == np.sign(cr(*(Tg["S"] - E)))
        far = np.hypot(K.XX - E[0], K.YY - E[1]) > 150
        bad = far & ((seg1 & lab) | (~seg1 & ~lab)); out[..., 3][bad] = 0
        return out, valid & ~bad            # 捨てた所(前腕の下に隠れていた上腕など)は、もう 1 枚のキーの絵で埋めてもらう

    def at(self, theta, mode="a", flow=True, window=0.2):
        for i, t in enumerate(self.ang):
            if abs(theta - t) < 1e-6:
                return self.img[i]                     # キーの上は、キーの絵そのまま(0 度 = 今の絵と 1 画素も変わらない)
        return super().at(theta, mode, flow, window)


def cmd_keys(a):
    use(LO); T, pit, rho = seam_lo(); K.RHO = rho; G = guide_lo(); Th = seam_hi()
    dm = {t: K.measure(hi2lo(load(WORK / "draft" / f"full_{t:03d}.png")), T, pit, G[t]) for t in ANG}
    out = WORK / "keys"; out.mkdir(exist_ok=True); info = {}
    for tag in tags():
        for take in ("elbow", "arm"):
            use(HI); frames = [make_key(tag, t, take, dm, Th) for t in ANG]; use(LO)
            for t, f in zip(ANG, frames):
                Image.fromarray(f).save(out / f"{tag}_{take}_{t:03d}.png")
                body = load(WORK / "draft" / f"body_{t:03d}.png").astype(int); top = np.asarray(Image.open(WORK / "draft" / f"armtop_{t:03d}.png").convert("RGBA"))[..., 3] > 127
                mk = ((np.abs(f.astype(int) - body).max(2) > 10) & ndi.binary_dilation(arm_mask(t), iterations=24)) | top
                np.save(out / f"{tag}_{take}_{t:03d}.mask.npy", ndi.binary_opening(ndi.binary_fill_holes(mk), iterations=1))
            info[f"{tag}_{take}"] = "骨組みはリグの関節(joints.json)"
    (WORK / "keys.json").write_text(json.dumps(info, default=float))
    print("キーの絵:", out, list(info))


def hkeys(name):
    """name = <tag>_<take>。K.CELL = HI で使う"""
    out = WORK / "keys"
    frames = [load(out / f"{name}_{t:03d}.png") for t in ANG]; masks = [np.load(out / f"{name}_{t:03d}.mask.npy") for t in ANG]
    return HKeys(frames, [sk_rig(t) for t in ANG], masks, load(WORK / "draft" / "body_000.png"), seam_hi(), ANG)


def now_hi(t):
    return load(WORK / "now" / f"{int(round(t)):03d}.png")


def exp1_frames(thetas):
    """実験 ① のつないだ腕 (a)(418px。キー 0・40・80・120・160 度)を、作業のコマへ置く(① の画角の外 = 左 152px・上 88px は白)"""
    use(418); K1 = K.keys40(); k = SC / MS; out = {}
    for th in thetas:
        f = Image.fromarray(K1.at(th, "a")).resize((int(round(418 * k)),) * 2, Image.LANCZOS); im = Image.new("RGB", (HI, HI), "white")
        im.paste(f, (int(round((-260 - ORG[0]) * SC)), int(round((140 - ORG[1]) * SC)))); out[th] = np.asarray(im)
    return out


CROP = (0, 110, 780, 640)            # 絵と動画に出す所(作業のコマの px。腕と顔)
PICK = WORK / "pick.txt"


def picked(a):
    return a.keys or (PICK.read_text().strip() if PICK.exists() else "b_elbow")


def cmd_sheet(a):
    name = picked(a); ths = list(range(0, 161, 10)); e1 = exp1_frames(ths); use(HI); KK = hkeys(name)
    s = 0.5; x0, y0, x1, y1 = CROP; w, h = int((x1 - x0) * s), int((y1 - y0) * s)
    rows = [("今の腕", lambda t: now_hi(t)), ("実験 ① のつないだ腕(418px のコマを拡大。画角の左は切れている)", lambda t: e1[t]), (f"今回: 下描き → 清書({name})。キー = 0・40・80・120・160 度", lambda t: KK.at(t, "a"))]
    blocks = [ths[:9], ths[9:]]; im = Image.new("RGB", (w * 9, (len(rows) * (h + 22) + 26) * 2 + 24), "white"); d = ImageDraw.Draw(im)
    for b, tt in enumerate(blocks):
        by = b * (len(rows) * (h + 22) + 26)
        for c, t in enumerate(tt):
            d.text((c * w + 6, by + 4), f"{t} 度" + ("(キー)" if t % 40 == 0 else ""), font=font(15), fill=(0, 0, 0))
        for r, (nm, fn) in enumerate(rows):
            y = by + 24 + r * (h + 22); d.text((6, y + 2), nm, font=font(14), fill=(200, 0, 0))
            for c, t in enumerate(tt):
                im.paste(Image.fromarray(fn(t)[y0:y1, x0:x1]).resize((w, h), Image.LANCZOS), (c * w, y + 20))
    d.text((8, im.size[1] - 22), "0 度のキー = 今の絵そのまま。40〜160 度のキー = 今の腕(下描き)を生成で清書した絵。間は計算(1 回で乗り換え)", font=font(14), fill=(120, 120, 120))
    im.save(QA / "keydraft_elbow_frames.png"); print("絵:", QA / "keydraft_elbow_frames.png", im.size)


def cmd_video(a):
    name = picked(a); fps = 30; ease = lambda u: 0.5 - 0.5 * math.cos(math.pi * u)
    seq = [0] * 15
    for dur in (4.0,):
        seq += [160 * ease(i / (dur * fps)) for i in range(int(dur * fps) + 1)] + [160] * 10 + [160 * (1 - ease(i / (dur * fps))) for i in range(int(dur * fps) + 1)] + [0] * 15
    for _ in range(2):
        dur = 1.0
        seq += [160 * ease(i / (dur * fps)) for i in range(int(dur * fps) + 1)] + [160] * 5 + [160 * (1 - ease(i / (dur * fps))) for i in range(int(dur * fps) + 1)] + [0] * 8
    seq = [round(t * 4) / 4 for t in seq]; uniq = sorted(set(seq)); e1 = exp1_frames(uniq); use(HI); KK = hkeys(name); mine = {t: KK.at(t, "a") for t in uniq}
    x0, y0, x1, y1 = CROP; w, h = (x1 - x0) // 2 * 2, (y1 - y0) // 2 * 2; tmp = WORK / "_video"; tmp.mkdir(exist_ok=True)
    for f in tmp.glob("*.png"):
        f.unlink()
    for n, th in enumerate(seq):
        im = Image.new("RGB", (w * 3, h + 56), "white"); d = ImageDraw.Draw(im)
        for c, (nm, f) in enumerate((("今の腕", now_hi(th)), ("実験 ①(生成のコマをつないだ腕)", e1[th]), ("今回(下描き → 清書をつないだ腕)", mine[th]))):
            im.paste(Image.fromarray(f[y0:y0 + h, x0:x0 + w]), (c * w, 56)); d.text((c * w + 8, 6), nm, font=font(20), fill=(200, 0, 0))
        d.text((8, 32), f"肘 {th:5.1f} 度   キー = 0・40・80・120・160 度(1 回で乗り換え)。実験 ① は 418px のコマを拡大した物(左は画角の外)", font=font(15), fill=(110, 110, 110))
        im.save(tmp / f"{n:04d}.png")
    out = QA / "keydraft_elbow_before_after.mp4"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(fps), "-i", str(tmp / "%04d.png"), "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "16", str(out)], check=True)
    if not a.keep:
        for f in tmp.glob("*.png"):
            f.unlink()
        tmp.rmdir()
    print("動画:", out, f"{len(seq)} コマ・{len(seq) / fps:.1f} 秒・キー {name}")


# ---------- 6. 表 ----------
def jumps(name):
    """乗り換えの段差: 同じ角度(キーの真ん中)を、下のキーから作った絵と上のキーから作った絵の差(測るコマの px・絵の差 0〜255)"""
    use(HI); KK = hkeys(name); pairs = []
    for i in range(len(ANG) - 1):
        A, B = KK.between(i, i + 1, 0.5, True); pairs.append((hi2lo(KK.comp(A)), hi2lo(KK.comp(B))))
    use(LO); T, pit, _ = seam_lo(); out = {}
    for i, (x, y) in enumerate(pairs):
        sx, sy = K.segment(x, T), K.segment(y, T); e, e95 = K.chamfer(K.edge_of(sx["arm"], T), K.edge_of(sy["arm"], T))
        reg = ndi.binary_dilation(sx["arm"] | sy["arm"], iterations=2)
        out[(ANG[i] + ANG[i + 1]) // 2] = {"edge": e, "edge95": e95, "img": float(np.abs(x.astype(float) - y.astype(float))[reg].mean())}
    return out


def cmd_report(a):
    R = json.loads((WORK / "measure.json").read_text()); AL = json.loads((WORK / "align.json").read_text()); name = picked(a)
    J = json.loads((WORK / "joints.json").read_text()); S1 = json.loads((WORK1 / "score.json").read_text()) if (WORK1 / "score.json").exists() else None
    mean = lambda xs: float(np.mean([x for x in xs if x is not None])) if any(x is not None for x in xs) else None
    L = ["# 絵つなぎリグ 実験 ②: 下描き → 清書(肘 5 キー)", "",
         "道具 `tools/kf_keydraft.py`(`all` で流し直せる。測り方・つなぎ方は実験 ① の `tools/kf_keyart.py` の関数をそのまま使っている)。",
         f"数字は、ことわりが無ければ「測るコマの px」= 実験 ① と同じ倍率(キャラの px × {MS})。キャラの px にするには × {1 / MS:.2f}。絵の差は 0〜255。",
         "合格の線は案(docs/ideas/2026-11-24-next-rig.md の 9 章)と、頼まれた線「実験 ① より、肘の位置のずれと腕の長さのばらつきが半分以下」。基準はゆるめていない・外したコマは無い。", "",
         "## 0. やった事", "",
         f"- 下描き = 今のあい(ai4・髪を隠す・armR_shoulder {SHOULDER}・開いた手)を肘 0・40・80・120・160 度にして撮った絵。2×2 のシート(40・80・120・160 度。1 コマ {GC}px = キャラの {GC / SC:.0f}px。実験 ① は 418px = 1000px)。0 度は生成に出さず、今の絵をそのままキーにした",
         "- 清書 = 無料の生成(Codex の image_gen)に「位置・角度・長さ・手は 1 画素も動かさない。直すのは肘のまわりの布と、つぶれた模様だけ」と頼んだ。(a) 模様つきの下描き / (b) 模様を消した黒い袖の下描き",
         f"- 生成は合わせて 4 回: a・b・a2(a と同じ頼み方をもう 1 回 = 同じ頼み方の差を測る)・zoom(肘 {ZANG} 度の腕のアップ 1 コマ)。できた絵は {' / '.join(str(v['raw'][0]) + 'px' for v in AL.values())}(1 コマ {list(AL.values())[0]['raw'][0] / 2:.0f}px = キャラの px の {list(AL.values())[0]['raw'][0] / 2 / (GC / SC):.2f} 倍。実験 ① は 0.418 倍)",
         "- 頼んだ文と絵: `source/arm_sheet/elbow3/`(prompt_*.txt・draft_*.png・clean_*.png・clean_*.codex.log)", ""]
    # 1 位置合わせ
    L += ["## 1. 位置合わせ(動いていない体 = 胴と顔で、下描きへ)", "", "ずれはキャラの px。体の絵の差は、生成に渡したコマの大きさ(808px)で測った物。", "", "| 清書 | 肘 | dx | dy | 倍率 | 体の絵の差 前 → 後 |", "|---|---|---|---|---|---|"]
    for tag, v in AL.items():
        for r in v["rows"]:
            L.append(f"| {tag} | {r['elbow']} | {r['dx']:+.2f} | {r['dy']:+.2f} | {r['scale']:.4f} | {r['before']:.2f} → {r['after']:.2f} |")
    L += ["", "実験 ① のシートは dx −0.2〜−0.6・dy +0.4〜+1.0(418px のコマの px = キャラの 1〜2.4px)・倍率 1.000〜1.005・体の差 4.5〜4.7 だった(keyart_elbow_report.md の 1 章)。今回は、ずれ 0.5px 以内・倍率 1.0000。", ""]
    # 2 下描きそのもの
    L += ["## 2. 下描き(今の腕)そのものの姿", "",
          "下描きの関節は、リグから直に読める(`puppet.pointAt`。測らなくてよい)。下の「リグ」の列がそれ(キャラの px)。「測った」の列は、実験 ① と同じ測り方(絵から読む)で下描きを読んだ物(測るコマの px)。", "",
          "| 肘 | リグ: 上腕(肩 → 肘) | リグ: 前腕(肘 → 手首) | 測った曲げ | 測った肘とリグの肘の差 | 測った上腕 | 測った前腕 | 合計 | 太さ(中央) | 角の丸さ | 怪しい所 |", "|---|---|---|---|---|---|---|---|---|---|---|"]
    for t in ANG:
        S_, E_, W_, C_ = (np.array(q) for q in J[str(t)]); d = R["draft"][str(t)]
        L.append(f"| {t} | {np.linalg.norm(E_ - S_):.1f} | {np.linalg.norm(W_ - E_):.1f} | {F(d.get('bend'))} | {F(d.get('dE'))} | {F(d.get('upper'))} | {F(d.get('fore'))} | {F(d.get('L'))} | {F(d.get('width'))} | {F(d.get('cornerRatio'), 2)} | {' / '.join(d.get('sus') or [])} |")
    L += ["", "**下描きの腕の長さは、角度ごとに同じではない**: リグの前腕(肘 → 手首)は 0 度 298px → 40・80 度 194px → 120 度 246px → 160 度 298px(キャラの px)。`models/ai4/rig.json` の `arms.r.bend`(肘を曲げると前腕を最大 35% 短くする。前に見本から測って入れた値)が効いている。",
          "頼み文の前提「今の腕は、関節の位置・腕の長さ・手の位置は正しい」のうち、長さはこの分だけ違う。清書は下描きをなぞるので、この伸び縮みはキーにそのまま入る(動画で、前腕が 40〜100 度で短く、その先で伸びる)。", ""]
    # 3 揃い方
    cols = [("dE", "肘の位置", 1), ("dW", "手首", 1), ("dC", "手の位置", 1), ("dBend", "曲げの差(度)", 1), ("L", "上腕+前腕", 1), ("dL", "長さの差", 1), ("edge", "輪郭 全体", 2), ("edgeFar", "輪郭 肘の外", 2), ("edgeFar95", "同 95%", 1), ("width", "太さの差", 1), ("body", "体の色の差", 2), ("cyanFar", "模様 肘の外", 2), ("cyanFar95", "同 95%", 1), ("corner", "角の丸さ", 2)]
    head = "| 何 | 肘 | " + " | ".join(c[1] for c in cols) + " | 模様の角(中央 / 95% / 2px 以内) | 怪しい所 |"; sep = "|" + "---|" * (len(cols) + 4)
    def crn(o):
        c = o.get("corner2")
        return "—" if not c else f"{c['med']:.1f} / {c['p95']:.1f} / {c['in2'] * 100:.0f}%({c['n']} 個・見つからない {c['miss']})"
    L += ["## 3. 揃い方: 清書は下描きに従ったか(実験 ① のシートと同じ表)", "",
          "どの行も「下描き(= 今の腕を同じ角度にした絵)との差」。実験 ① のシートは、頼み方が「関節の線の型(guide.png)」だった物で、今回の下描きと同じ姿(肩 60 度・肘 40〜160 度)を頼んでいる。",
          f"輪郭 = 腕の輪郭どうしの距離の平均。「肘の外」= リグの肘の点から {ELBOW_R}px(キャラの {ELBOW_R / MS:.0f}px)より外だけ(肘のまわりは直してよい所なので除く)。模様 = 水色の画素どうしの距離。模様の角 = 下描きの模様の角ごとに、まわりの模様の形を清書の中で探した時のずれ(キャラの px。探す範囲は ±19px。合う所が無い角は「見つからない」= 19px として数える)。",
          "清書 b の相手は、模様を消した下描き。角の丸さ = 肘の外側の角に当てた円の半径 ÷ 腕の半分の太さ(1 に近い = 半円の玉)。", "", head, sep]
    avg = {}
    for nm, v in R["sets"].items():
        for t in GEN_ANG:
            o = v[str(t)]; L.append(f"| {nm} | {t} | " + " | ".join(F(o.get(k), n) for k, _, n in cols) + f" | {crn(o)} | {' / '.join(o['sus'])} |")
        avg[nm] = {k: mean([abs(v[str(t)][k]) if v[str(t)].get(k) is not None else None for t in GEN_ANG]) for k, _, _ in cols}
        avg[nm]["Lsd"] = float(np.std([v[str(t)]["L"] for t in GEN_ANG if v[str(t)].get("L")])); avg[nm]["Lrange"] = float(np.ptp([v[str(t)]["L"] for t in GEN_ANG if v[str(t)].get("L")]))
        avg[nm]["dLmax"] = max(abs(v[str(t)]["dL"]) for t in GEN_ANG if v[str(t)].get("dL") is not None)
        avg[nm]["bendMax"] = max(abs(v[str(t)]["dBend"]) for t in GEN_ANG if v[str(t)].get("dBend") is not None)
    dl = [R["draft"][str(t)]["L"] for t in GEN_ANG]
    L += ["", "### 4 コマ(40・80・120・160 度)の平均(差は大きさの平均)", "", "| 何 | 肘の位置 | 手首 | 手の位置 | 曲げの差(平均 / 最大) | 長さの差(平均 / 最大) | 長さそのものの幅(最大 − 最小) | 輪郭 肘の外 | 体の色の差 | 模様 肘の外 |", "|---|---|---|---|---|---|---|---|---|---|"]
    for nm, v in avg.items():
        L.append(f"| {nm} | {F(v['dE'])} | {F(v['dW'])} | {F(v['dC'])} | {F(v['dBend'])} / {F(v['bendMax'])} | {F(v['dL'])} / {F(v['dLmax'])} | {F(v['Lrange'])} | {F(v['edgeFar'], 2)} | {F(v['body'], 2)} | {F(v['cyanFar'], 2)} |")
    L += [f"| 下描き(今の腕)そのもの | 0 | 0 | 0 | 0 | 0 | {np.ptp(dl):.1f} | 0 | 0 | 0 |", "",
          f"長さそのものの幅: 下描きが {np.ptp(dl):.1f}px 変わる(2 章の、リグの前腕の伸び縮み)ので、清書の長さの幅もほぼ同じになる。「揃ったか」は、下描きとの差(長さの差)で見る。", ""]
    # 床
    if R["floor"]:
        L += ["### 同じ頼み方で 2 回作った時の差(床)", "", "| 何 | 肘 | 肘の位置 | 手首 | 手の位置 | 曲げの差(度) | 長さの差 | 輪郭 全体 | 輪郭 肘の外 | 体の色の差 | 模様 肘の外 |", "|---|---|---|---|---|---|---|---|---|---|---|"]
        for nm, v in R["floor"].items():
            for t in GEN_ANG:
                o = v[str(t)]; L.append(f"| {nm} | {t} | {F(o.get('dE'))} | {F(o.get('dW'))} | {F(o.get('dC'))} | {F(o.get('dBend'))} | {F(o.get('dL'))} | {F(o['edge'], 2)} | {F(o['edgeFar'], 2)} | {F(o['body'], 2)} | {F(o.get('cyanFar'), 2)} |")
            L.append(f"| **{nm} 平均** | | {F(mean([abs(v[str(t)]['dE']) for t in GEN_ANG]))} | {F(mean([abs(v[str(t)]['dW']) for t in GEN_ANG]))} | {F(mean([abs(v[str(t)]['dC']) for t in GEN_ANG]))} | {F(mean([abs(v[str(t)]['dBend']) for t in GEN_ANG]))} | {F(mean([abs(v[str(t)]['dL']) for t in GEN_ANG]))} | {F(mean([v[str(t)]['edge'] for t in GEN_ANG]), 2)} | {F(mean([v[str(t)]['edgeFar'] for t in GEN_ANG]), 2)} | {F(mean([v[str(t)]['body'] for t in GEN_ANG]), 2)} | {F(mean([v[str(t)].get('cyanFar') for t in GEN_ANG]), 2)} |")
        L.append("")
    # 4 変わった所
    L += ["## 4. 清書で変わった所の地図", "", "絵: `keydraft_elbow_changemap.png`(左 = 下描き・中 = 清書・右 = 変わった量。緑の円 = 肘のまわり)。",
          "割合 = 色の差(12 までは色味の違いとして数えない)を場所ごとに足した物の割合。( ) の中 = 色の差が 40 を超えた画素の数の割合。", "", "| 清書 | 肘 | 肘のまわり | 脇 | 手 | 腕のほかの所 | 体と顔 | 地(白) | 肘のまわり + 脇 |", "|---|---|---|---|---|---|---|---|---|"]
    share = {}
    for tag, v in R["map"].items():
        acc = []
        for t in GEN_ANG:
            m = v[str(t)]; ks = ["肘のまわり", "脇", "手", "腕のほかの所", "体と顔", "地(白)"]; tot = m["肘のまわり"]["energy"] + m["脇"]["energy"]; acc.append(tot)
            L.append(f"| {tag} | {t} | " + " | ".join(f"{m[k]['energy'] * 100:.0f}%({m[k]['px'] * 100:.0f}%)" for k in ks) + f" | {tot * 100:.0f}% |")
        share[tag] = float(np.mean(acc)); L.append(f"| **{tag} 平均** | | | | | | | | **{share[tag] * 100:.0f}%** |")
    L.append("")
    # 5 模様
    L += ["## 5. 模様", "", "### (a) 模様つきの下描き: 清書の模様は、下描きの場所にあるか(肘のまわりの外)", "", "生成に渡したコマの大きさで測った、模様の角のずれ(キャラの px。探す範囲 ±20px。見つからない角は 20px として数える)。", "", "| 清書 | 肘 | 角の数 | 見つからない | 中央 | 95% | 2px 以内 |", "|---|---|---|---|---|---|---|"]
    ca = {}
    for tag, v in R["map"].items():
        for t in GEN_ANG:
            c = v[str(t)].get("cornerHi")
            if c:
                L.append(f"| {tag} | {t} | {c['n']} | {c['miss']} | {c['med']:.2f} | {c['p95']:.2f} | {c['in2'] * 100:.0f}% |"); ca.setdefault(tag, []).append(c)
    if R["pat_b"]:
        L += ["", "### (b) 模様なしの清書に、元の絵(肘 0 度 = 今の絵)の模様を腕の座標で運ぶ", "",
              "運び方 = 実験 ① の `inv_map`(肩 → 肘 → 手首 → 手の折れ線に沿った長さと、軸からの距離を保つ)。骨組みはリグの関節。", "袖に乗った割合 = 運んだ模様の画素のうち、清書の袖(手を除く腕)の上に乗った物。ずれ = 下描き(リグが曲げた模様)との差。肘のまわりの外だけ・キャラの px。", "",
              "| 肘 | 袖に乗った割合 | 模様のずれ 平均 | 同 95% | 角: 中央 | 角: 95% | 角: 2px 以内 |", "|---|---|---|---|---|---|---|"]
        for t in GEN_ANG:
            o = R["pat_b"][str(t)]; c = o.get("corner") or {}
            L.append(f"| {t} | {o['onSleeve'] * 100:.1f}% | {F(o.get('cyanFar'), 2)} | {F(o.get('cyanFar95'), 1)} | {F(c.get('med'), 2)} | {F(c.get('p95'), 1)} | {F(c.get('in2', 0) * 100, 0)}% |")
    L.append("")
    # 6 アップ
    Z = json.loads((WORK / "zoom.json").read_text()) if (WORK / "zoom.json").exists() else None
    if Z:
        o = Z["pose"]; L += [f"## 6. 腕のアップ(肘 {ZANG} 度・1 コマ)", "", f"絵: `keydraft_elbow_zoom.png`(左 = 下描き・右 = 清書)。できた絵 {Z['raw'][0]}px = キャラの px の {Z['raw'][0] / ZVIEW[2]:.2f} 倍(シートの清書は 0.62 倍)。",
                              f"下描きへの合わせ: dx {Z['align']['dx']:+.2f}・dy {Z['align']['dy']:+.2f}(キャラの px)・倍率 {Z['align']['scale']:.4f}。姿(測るコマの px): 肘の位置 {F(o.get('dE'))}・手首 {F(o.get('dW'))}・手 {F(o.get('dC'))}・曲げの差 {F(o.get('dBend'))} 度・長さの差 {F(o.get('dL'))}・輪郭(肘の外){F(o['edgeFar'], 2)}・模様(肘の外){F(o.get('cyanFar'), 2)}・角の丸さ {F(o.get('corner'), 2)}。", "",
                              "線のぼけ幅 = 黒い袖と白い地の境目で、明るさの段 ÷ 傾き(キャラの px。小さいほど線が細かい。肘のまわりを除いた腕の輪郭)。", "", "| 何 | ぼけ幅 | 測った画素 |", "|---|---|---|"]
        for k, v in Z["width"].items():
            L.append(f"| {k} | {F(v[0], 2)} | {v[1]} |")
        L.append("")
    # 7 乗り換え
    jp = {}
    for nm in sorted({name, "a_arm", "b_elbow"} & {f"{t}_{k}" for t in tags() for k in ("elbow", "arm")}):
        jp[nm] = jumps(nm)
    L += ["## 7. 乗り換えの段差(キーの真ん中で、下のキーから作った絵と上のキーから作った絵の差)", "", f"動画と並べ絵は `{name}`(清書 {name.split('_')[0]}・{'肘のまわりだけを清書から取り込む(手・袖口・肘から遠い模様は今の絵のまま)' if name.endswith('elbow') else '腕を丸ごと清書から'})。つなぎ方は実験 ① と同じ (a) 1 回で乗り換え・+流れ。骨組みはリグの関節(測っていない)。", "",
          "| 何 | 肘 | 輪郭 平均 | 輪郭 95% | 絵の差 |", "|---|---|---|---|---|"]
    for nm, v in jp.items():
        for t, o in v.items():
            L.append(f"| 今回 {nm} | {t} | {F(o['edge'], 2)} | {F(o['edge95'])} | {F(o['img'])} |")
    j1 = None
    if S1:
        for k, o in S1["res"]["jump"].items():
            if k.endswith("+流れ"):
                L.append(f"| 実験 ①(+流れ) | {k.split('/')[0]} | {F(o['edge'], 2)} | {F(o['edge95'])} | {F(o['img'])} |")
        j1 = (mean([o["edge"] for k, o in S1["res"]["jump"].items() if k.endswith("+流れ")]), mean([o["img"] for k, o in S1["res"]["jump"].items() if k.endswith("+流れ")]))
    L.append("")
    # 判定
    e1 = avg.get("実験 ① sheet"); L += ["## 判定", ""]
    def line(txt, ok, why):
        L.append(f"- {txt}: **{'合格' if ok else '不合格'}**({why})")
    for tag in tags():
        v = avg[f"清書 {tag}"]
        if e1:
            line(f"[清書 {tag}] 肘の位置のずれが実験 ① の半分以下", v["dE"] <= e1["dE"] / 2, f"{v['dE']:.1f}px ÷ {e1['dE']:.1f}px = {v['dE'] / e1['dE']:.2f} 倍")
            line(f"[清書 {tag}] 腕の長さのばらつき(下描きとの長さの差)が実験 ① の半分以下", v["dL"] <= e1["dL"] / 2, f"平均 {v['dL']:.1f}px ÷ {e1['dL']:.1f}px = {v['dL'] / e1['dL']:.2f} 倍・最大 {v['dLmax']:.1f}px ÷ {e1['dLmax']:.1f}px。長さそのものの幅は {v['Lrange']:.1f}px(実験 ① {e1['Lrange']:.1f}px・下描きそのものが {np.ptp(dl):.1f}px)= 下描きの伸び縮みは残る")
            if v.get("cyanFar") is not None and not tag.startswith("b"):
                line(f"[清書 {tag}] 模様のずれが実験 ① のシートの半分以下", v["cyanFar"] <= e1["cyanFar"] / 2, f"{v['cyanFar']:.2f}px ÷ {e1['cyanFar']:.2f}px = {v['cyanFar'] / e1['cyanFar']:.2f} 倍(肘のまわりの外)")
        if tag in ca:
            md = float(np.mean([c["med"] for c in ca[tag]])); p95 = float(np.max([c["p95"] for c in ca[tag]]))
            line(f"[清書 {tag}] 模様の角のずれ 2px 以内(7.1 の線)", p95 <= 2, f"中央 {md:.2f}px・95% の最大 {p95:.2f}px(キャラの px・肘のまわりの外。95% で判定)")
        line(f"[清書 {tag}] 変わった所の 7 割以上が肘と脇", share[tag] >= 0.7, f"{share[tag] * 100:.0f}%")
    if R["pat_b"]:
        cs = [R["pat_b"][str(t)].get("corner") for t in GEN_ANG]; ok = all(c and c["p95"] <= 2 for c in cs)
        line("[清書 b] 元の絵から運んだ模様が 2px 以内", ok, "角のずれ 95%: " + " / ".join(F(c["p95"], 1) if c else "—" for c in cs) + "px(40・80・120・160 度)。袖に乗った割合 " + " / ".join(f"{R['pat_b'][str(t)]['onSleeve'] * 100:.0f}%" for t in GEN_ANG))
    if Z:
        w = Z["width"]; base = w["元の絵(リグの絵を等倍で撮った物)"][0]; z = w["アップの清書"][0]; sh = w.get("シートの清書 a(同じ所)", [None])[0]
        line("アップの線のぼけ幅が元の絵の 1.3 倍以内", z <= base * 1.3, f"アップ {z:.2f}px ÷ 元の絵 {base:.2f}px = {z / base:.2f} 倍")
        if sh:
            line("(参考)シートの清書の線のぼけ幅が元の絵の 1.3 倍以内", sh <= base * 1.3, f"シート {sh:.2f}px ÷ 元の絵 {base:.2f}px = {sh / base:.2f} 倍 → 映すキーはアップで作る方がよい")
    if j1 and name in jp:
        je, ji = mean([o["edge"] for o in jp[name].values()]), mean([o["img"] for o in jp[name].values()])
        L.append(f"- 乗り換えの段差(+流れ): 今回 {name} 輪郭 {je:.2f}px・絵の差 {ji:.1f} / 実験 ① 輪郭 {j1[0]:.2f}px・絵の差 {j1[1]:.1f}(合否の線は無し。床の何倍かで言うなら、今回の床 = 上の表)")
    L.append("- 首振りの姿の対照(9 章の手順 4): やっていない(生成 4 回を a・b・a2・アップに使った)")
    if (WORK / "ratio.json").exists():
        RT = json.loads((WORK / "ratio.json").read_text())["rows"]
        L += ["", "## 8. 腕の長さの比(じゅん「肩から肘までが長い笑」= 実験 ① の動画を見て)", "",
              "肘 80・100・120 度の姿で、実験 ① と同じ測り方で読んだ長さ(測るコマの px。キャラの px = × 2.39)。",
              "見えている上腕 = 袖が胴の輪郭(付け根の線)から出る所 → 肘。前腕 = 肘 → 袖口(袖と手の境目)。手 = 袖口 → 指先。「リグ」= リグの関節の間の長さ(キャラの px。肩の点は胴の中)。",
              "比を変えた版は、パペットの中だけで設定を変えて撮った物(`bend.short` を 0 に / `arms.r.elbow` を肩 → 肘の線の上で肩へ寄せる。手首は動かさない)。モデルのファイルは変えていない。選ぶ用の絵: `arm_ratio_choices.png`。", "",
              "| 何 | 肘 | 見えている上腕 | 前腕 | 手 | 上腕 ÷ 前腕 | 上腕 ÷(前腕 + 手) | リグ: 上腕 / 前腕 | 怪しい所 |", "|---|---|---|---|---|---|---|---|---|"]
        grp = {}
        for r in RT:
            if "visU" not in r:
                L.append(f"| {r['name']} | {r['elbow']} | 測れない | | | | | | |"); continue
            rg = f"{r['rig'][0]:.0f} / {r['rig'][1]:.0f}" if r.get("rig") else "—"
            L.append(f"| {r['name']} | {r['elbow']} | {r['visU']:.0f} | {r['fore']:.0f} | {r['hand']:.0f} | {r['visU'] / r['fore']:.2f} | {r['visU'] / (r['fore'] + r['hand']):.2f} | {rg} | {' / '.join(r['sus'])} |")
            grp.setdefault(r["name"], []).append(r["visU"] / r["fore"])
        L += ["", "### 平均(上腕 ÷ 前腕。1 より大きい = 上腕の方が長く見える)", "", "| 何 | 上腕 ÷ 前腕 |", "|---|---|"] + [f"| {k} | {np.mean(v):.2f}({' / '.join(f'{x:.2f}' for x in v)}) |" for k, v in grp.items()]
    nf = WORK / "notes.md"
    if nf.exists():
        L += ["", nf.read_text().rstrip()]
    (QA / "keydraft_elbow_report.md").write_text("\n".join(L) + "\n")
    print("\n".join(L[L.index("## 判定"):L.index("## 判定") + 30])); print("表:", QA / "keydraft_elbow_report.md")


# ---------- 8. 腕の長さの比(じゅん「肩から肘までが長い笑」) ----------
RJ = {"shoulder": [298, 560], "elbow": [258, 855], "wrist": [212, 1150]}        # models/ai4/rig.json の arms.r(読むだけ)
VARI = [("今のまま(曲げると前腕を 35% 縮める)", None, 1.0), ("前腕を縮めない", 0, 1.0), ("前腕を縮めない + 上腕を 1 割短く", 0, 0.9), ("前腕を縮めない + 上腕を 2 割短く", 0, 0.8), ("前腕を縮めない + 上腕を 3 割短く", 0, 0.7)]
RANG = [80, 100, 120]


def vari_js(short, k):
    """パペットの中だけで、腕の設定を変える(モデルのファイルは書き換えない)。short = None: 今のまま / 0: 前腕を縮めない。k = 上腕の長さの倍率(肘の点を、肩 → 肘の線の上で肩へ寄せる。手首は動かさない = 前腕がその分のびる)"""
    S, E = RJ["shoulder"], RJ["elbow"]; e = [S[0] + (E[0] - S[0]) * k, S[1] + (E[1] - S[1]) * k]
    return (f"(()=>{{const p=window.__kfq[{json.dumps(KEY)}];const J=p.rig.arms.r;if(!J._kd)J._kd={{e:J.elbow.slice(),s:J.bend.short.slice()}};"
            f"J.elbow={json.dumps(e)};J.bend.short={'J._kd.s.slice()' if short is None else 'J._kd.s.map(()=>0)'};return 1}})()"), e


def vis_parts(img, T, pit, G):
    """見えている上腕(袖が胴の輪郭 = 付け根の線から出る所 → 肘)・前腕(肘 → 袖口)・手(袖口 → 指先)。測るコマの px"""
    m, _ = K.measure(img, T, pit, G)
    if "E" not in m:
        return None
    E, S, W = (np.array(m[k]) for k in "ESW"); u = K.unit(S - E); q = E.copy(); n = 0.0
    while n < 300 and 0 <= q[1] < LO and q[0] < T[int(q[1])]:
        q = q + u; n += 1
    return {"visU": n, "fore": float(np.linalg.norm(W - E)), "hand": float(m["handLen"]), "bend": m["bend"], "upperJ": m["upper"], "sus": m["sus"]}


def cmd_ratio(a):
    from kf_cdp import Page
    box = [ORG[0], ORG[1], HI / SC, HI / SC]; wide = [-460, 30, HI / SC, HI / SC]; ws = 0.4; cropy = (0, 388); cols = [0, 40, 80, 120, 160]; D = WORK / "ratio"; D.mkdir(exist_ok=True)

    async def run():
        async with Page() as pg:
            await pg.puppet(KEY)
            await pg.ev(f"(()=>{{const p=window.__kfq[{json.dumps(KEY)}];for(const L of p.layers)if({json.dumps(HIDE)}.includes(L.name))L.meta.visible=false;return 1}})()")
            out = {}
            for i, (name, sh, k) in enumerate(VARI):
                js, e = vari_js(sh, k); await pg.ev(js); out[i] = {"elbow": e, "rig": {}}
                for t in sorted(set(cols + RANG)):
                    V = {"armR_shoulder": SHOULDER, "armR_elbow": t, "armR_hand": 1}; await pg.pose(KEY, V)
                    pts = await pg.ev(f"(()=>{{const p=window.__kfq[{json.dumps(KEY)}];const V={json.dumps(V)};return [['arm_upper-r',{RJ['shoulder'][0]},{RJ['shoulder'][1]}],['arm_fore-r',{e[0]},{e[1]}],['arm_fore-r',{RJ['wrist'][0]},{RJ['wrist'][1]}]].map(([n,x,y])=>p.pointAt(n,x,y,V))}})()")
                    out[i]["rig"][t] = [math.dist(pts[0], pts[1]), math.dist(pts[1], pts[2])]
                    if t in cols:
                        (await pg.shot_view(KEY, wide, SC, (1, 1, 1, 1))).convert("RGB").resize((int(wide[2] * ws),) * 2, Image.LANCZOS).crop((0, cropy[0], int(wide[2] * ws), cropy[1])).save(D / f"w{i}_{t:03d}.png")      # 作業のコマと同じ大きさ(872px)で撮って縮める(ほかの大きさで撮ると右が切れた。理由は未確認)
                    if t in RANG or t in GEN_ANG:
                        (await pg.shot_view(KEY, box, SC, (1, 1, 1, 1))).convert("RGB").save(D / f"v{i}_{t:03d}.png")
            return out
    info = asyncio.run(run())
    # 測る
    use(LO); T, pit, rho = seam_lo(); K.RHO = rho; G = guide_lo(); rows = []
    def add(name, t, img, rig=None):
        v = vis_parts(img, T, pit, G[t]); rows.append({"name": name, "elbow": t, "rig": rig, **(v or {})})
    for i, (name, sh, k) in enumerate(VARI):
        for t in RANG:
            add(name, t, hi2lo(load(D / f"v{i}_{t:03d}.png")), info[i]["rig"][t])
    for tag, nm in (("A", "実験 ① sheet(生成)"), ("B", "実験 ① sheet_b(生成)")):
        if (WORK1 / f"{tag}.npy").exists():
            fr = exp1_lo(tag)
            for t in RANG:
                add(nm, t, fr[t])
    for tag in tags():
        H = clean_hi(tag)
        for t in RANG:
            if t in H:
                add(f"今回 清書 {tag}(今のままの下描きから)", t, hi2lo(H[t]))
    (WORK / "ratio.json").write_text(json.dumps({"rows": rows, "info": info}, ensure_ascii=False, indent=1, default=float))
    # 選ぶ用の絵
    cw, ch = int(wide[2] * ws), cropy[1] - cropy[0]; im = Image.new("RGB", (cw * len(cols), (ch + 30) * len(VARI) + 30), "white"); d = ImageDraw.Draw(im)
    for c, t in enumerate(cols):
        d.text((c * cw + 8, 4), f"肘 {t} 度", font=font(18), fill=(0, 0, 0))
    for i, (name, sh, k) in enumerate(VARI):
        y = 30 + i * (ch + 30); r = info[i]["rig"][80]; r0 = info[i]["rig"][0]
        d.text((8, y + 4), f"{'ABCDE'[i]}: {name}   上腕 : 前腕 = 1 : {r0[1] / r0[0]:.2f}(下ろした時)・肘 80 度の時 1 : {r[1] / r[0]:.2f}", font=font(18), fill=(200, 0, 0))
        for c, t in enumerate(cols):
            im.paste(Image.open(D / f"w{i}_{t:03d}.png"), (c * cw, y + 30))
    im.save(QA / "arm_ratio_choices.png"); print("選ぶ用の絵:", QA / "arm_ratio_choices.png", im.size)
    # 下描きのシート(前腕を縮めない版。清書にはまだ出していない)
    cv2 = K.cv()
    for i in range(1, len(VARI)):
        sheet = Image.new("RGB", (GC * 2, GC * 2), "white")
        for j, t in enumerate(GEN_ANG):
            sheet.paste(Image.fromarray(load(D / f"v{i}_{t:03d}.png")[0:GC, GX:GX + GC]), ((j % 2) * GC, (j // 2) * GC))
        sheet.save(SRC / f"draft_a_{'BCDE'[i - 1]}.png")
    for r in rows:
        if "visU" in r:
            print(f"  {r['name']}  肘 {r['elbow']}: 見えている上腕 {r['visU']:.0f}  前腕 {r['fore']:.0f}  手 {r['hand']:.0f}  上腕 ÷ 前腕 {r['visU'] / r['fore']:.2f}" + (f"  (リグ: 上腕 {r['rig'][0]:.0f} 前腕 {r['rig'][1]:.0f} キャラの px)" if r.get("rig") else ""))


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("cmd", choices=list(CMDS) + ["all"])
    ap.add_argument("--force", action="store_true", help="draft: 撮ってあるコマも撮り直す")
    ap.add_argument("--tag", default="a", help="gen: a / b / a2 / b2 / zoom")
    ap.add_argument("--keys", default=None, help="sheet / video: どのキーでつなぐか(<a|b>_<elbow|arm>)。無ければ keydraft/pick.txt、それも無ければ b_elbow")
    ap.add_argument("--keep", action="store_true", help="video: コマの絵を消さない")
    a = ap.parse_args()
    for c in (["draft", "align", "measure", "keys", "sheet", "video", "report"] if a.cmd == "all" else [a.cmd]):
        print(f"== {c} =="); CMDS[c](a)


CMDS = {"draft": cmd_draft, "gen": cmd_gen, "align": cmd_align, "measure": cmd_measure, "keys": cmd_keys, "joints": cmd_joints, "zoomdraft": cmd_zoomdraft, "zoom": cmd_zoom, "sheet": cmd_sheet, "video": cmd_video, "report": cmd_report, "ratio": cmd_ratio}

if __name__ == "__main__":
    main()
