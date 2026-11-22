#!/usr/bin/env python3
"""口を「分解された口」として画像生成で作り、部品ごとの層としてモデルに入れる道具(F49)。
じゅん「口のデフォーマはまだだっけ?」→(口も、目と同じやり方 = 分解された口を生成 → 部品をデフォーマで動かす、で作り直す?)「やる」。

考え方(目の kf_exprparts.py と同じ):
  今の口は母音ごとの 1 枚絵(口の中・歯・舌がくっついた絵)を入れ替えている。色で切り抜かない。開いた口(あ)と閉じた口のアップを下敷きに、
  画像生成(Codex の無料の image_gen)で「口の中だけ / 上の歯だけ / 舌だけ / 閉じた口の線だけ」の 4 つに分かれた絵を描いてもらう(形は動かさず、部品だけ残す頼み方。歯・舌の裏も描かれる)。

  prep:  生成に渡す絵を作る(source/mouth_parts/<キャラ>/)。open.png・closed.png = 口のアップ(的)、grid.png = 2 × 2 に並べた下敷き(左上・右上・左下 = 開いた口、右下 = 閉じた口)、prompt.txt
  gen:   生成して gen.png に置く(codex exec -s read-only。有料の道に落ちていないかも見る)。数分
  parts: gen.png を 4 つに分け、的の絵に位置を合わせ(倍率と位置)、部品の絵 part_<名前>.png(的の絵と同じ大きさ = モデルの Z 倍)に書く。数字(重なり)も出す
  sheet --out 絵.png: 的の絵 / 部品 / 部品を重ねた絵 を並べる(リグに載せる前に、じゅんに見せる絵)
  forms: 表情の口の形(への字・波打つ口・にっこり・丸い口)を、その表情の口の絵から測って rig.json の mouthParts.forms に書く(表情の口も、部品の口を曲げて作る。KEEP の表情は絵のまま)
  add:   part_<名前>.png を層 mouth_inner / mouth_teeth / mouth_tongue / mouth_line として layers・model.json・keyforms.src.json・cubism.json・rig.json に入れ、
         動かし方の数字(rig.json の mouthParts。runtime/puppet.js)を絵と今の口パクから測って書く: 閉じた口の線の形・開いた口の縁の形・母音ごとの口の穴の大きさ(今の口パクの絵を撮って測る)。
         今の口パクの絵と設定(visemes)は消さない(mouthParts.on: false で、今までの絵の入れ替えに戻る)

使い方(ai_rig の中で。prep は Chrome 9477 と serve.py 8791 が要る):
  uv run -q --with websockets --with pillow --with numpy --with scipy python tools/kf_mouthparts.py prep|gen|parts|sheet|add|forms [--dir 置き場] [--out 絵.png]
"""
import argparse, json, re, subprocess, sys, time
from pathlib import Path
import kf_model

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage as ndi
from scipy.optimize import minimize

sys.path.insert(0, str(Path(__file__).parent))
from kf_exprparts import _cfg, _dump, _font, _insert_part, _layer, _warp

ROOT = Path(__file__).resolve().parents[1]
MODEL = kf_model.DIR
Z = 8                      # 部品の絵と的の絵の細かさ(モデルの何倍か。口は小さいので目の 2 倍)
CELL = (768, 512)          # 生成の絵の 1 マス(横 × 縦)。絵は 2 × 2 = 1536 × 1024
PARTS = ("inner", "teeth", "tongue", "line")      # マスの順(左上・右上・左下・右下)= 部品の名前
LABEL = {"inner": "口の中", "teeth": "上の歯", "tongue": "舌", "line": "閉じた口の線", "gloss": "線の下の光"}
ISLAND = 60                # 部品の絵の、これより小さい島(Z 倍の画素)は生成の汚れとして消す
NAMES = {"line": "mouth_line", "inner": "mouth_inner", "tongue": "mouth_tongue", "teeth": "mouth_teeth", "gloss": "mouth_gloss"}      # 層の名前(下から重ねる順。線は口の中の下 = 開くと口の中の縁に隠れる)
NS = 17                    # 線・縁の形を持つ点の数(u = −1〜1 を等分)
OPENS = (0.3, 0.6, 1.0)    # 母音ごとの口の穴の大きさを測る開き(今の口パク: 0.6 未満の「あ」は半開きの絵)
MESH = 2                   # 部品の層の網目(px。口は小さく、付け根で折れるので細かく)
KEEP = {"angry": "むっ の口は、右の端に縦のチョンがある(線を曲げるだけでは作れない。じゅん「Y みたいな口」「見本どおりに」2026-11-20)"}      # 口を絵のまま出す表情と、その理由

PROMPT = """Create ONE image using ONLY your built-in image_gen tool (image edit of the attached image).

HARD RULES (cost): Use ONLY the built-in image_gen tool. Do NOT call any external HTTP API. Do NOT use the OpenAI API key or ~/.openai_key. Do NOT write or run any python/node/curl script. Do NOT use gpt-image-2 or any API model.

The attached image (1536x1024) is a 2x2 grid of four equal cells (each 768x512). Each cell is a soft, low-resolution close-up of an anime girl's mouth on her skin:
 - top-left, top-right and bottom-left cells: the SAME open mouth (saying "ah"): dark-red inside of the mouth, a white band of upper teeth at the top, a pink tongue at the bottom.
 - bottom-right cell: the same girl's CLOSED mouth: one thin curved line (darker at both ends, fading to a light pink in the middle) with a small white lip highlight just below the middle.

TASK: redraw it as crisp "exploded" rig parts for a Live2D-style puppet. Output: a 1536x1024 PNG with a TRANSPARENT background, same 2x2 layout:
 - TOP-LEFT cell: ONLY the inside of the mouth: the COMPLETE dark-red mouth-opening shape, filling the whole opening, including the thin darker rim line around it. NO teeth and NO tongue: paint dark red where they were.
 - TOP-RIGHT cell: ONLY the upper teeth: the white band, as a complete shape. Extend it a little upward beyond the upper edge of the mouth (it will be masked by the mouth opening later). Nothing else.
 - BOTTOM-LEFT cell: ONLY the tongue: the complete pink tongue shape with its soft lighter top and its faint center line. Extend it a little below the lower edge of the mouth. Nothing else.
 - BOTTOM-RIGHT cell: ONLY the closed-mouth line (thin, darker brown at both ends, fading to light pink in the middle) and the small white lip highlight below its middle. Nothing else.
Everything else (skin, shading, background) must be fully transparent.

MOST IMPORTANT: this is a tracing/segmentation job, not a redesign. Every part must be at EXACTLY the same pixel position, size and shape as in its input cell - if an output cell is laid over the corresponding input cell, the shapes must coincide. Do not move, resize, round or restyle anything. Same colors. The input is blurry; the output must have crisp, clean anime edges.
No text, no labels, no borders, no grid lines, no watermark.

When finished, print done.
"""


def _dir(args):
    return Path(args.dir) if args.dir else ROOT / "source" / "mouth_parts" / kf_model.NAME


def _box(model, rig):
    """口のアップが写す箱 [x, y, 幅, 高さ](モデルの px。横:縦 = 3:2)。母音の絵の箱を真ん中に、幅はその 1.5 倍"""
    L = _layer(model, rig["visemes"]["shapes"]["a"]["layer"]); w = round(L["w"] * 1.5 / 6) * 6; h = w * 2 // 3
    return round(L["x"] + L["w"] / 2 - w / 2), round(L["y"] + L["h"] / 2 - h / 2), w, h


def prep(args):
    import kf_cdp
    from kf_cdp import Page
    model, rig = _cfg(); D = _dir(args); D.mkdir(parents=True, exist_ok=True); box = _box(model, rig)

    async def shots():
        async with Page() as pg:
            await pg.puppet("mp"); await pg.ev("window.__kfq['mp'].setVowel('a')")
            for name, op in (("open", 1), ("closed", 0)):
                await pg.pose("mp", {"mouthOpen": op})
                (await pg.shot_view("mp", list(box), scale=Z, bg=(1, 1, 1, 1))).convert("RGB").save(D / f"{name}.png")
    kf_cdp.run(shots())
    o = Image.new("RGB", (CELL[0] * 2, CELL[1] * 2))
    for i, p in enumerate(PARTS):
        o.paste(Image.open(D / ("closed.png" if p == "line" else "open.png")).resize(CELL, Image.LANCZOS), ((i % 2) * CELL[0], (i // 2) * CELL[1]))
    o.save(D / "grid.png"); (D / "prompt.txt").write_text(PROMPT); (D / "box.json").write_text(json.dumps({"box": box, "Z": Z}))
    print(f"書いた: {D}/(open.png・closed.png・grid.png・prompt.txt。箱 {box})。次 = gen")
    return 0


def gen(args):
    D = _dir(args); ext = Path.home() / ".claude/skills/codex-image/extract_codex_image.py"; since = int(time.time()); log = D / "codex.log"; tmp = D / "_gen"; tmp.mkdir(exist_ok=True)
    with open(D / "prompt.txt") as fin, open(log, "w") as fout:
        subprocess.run(["codex", "exec", "-s", "read-only", "--skip-git-repo-check", "-i", str(D / "grid.png")], stdin=fin, stdout=fout, stderr=subprocess.STDOUT, cwd=D)
    paid = [l for l in log.read_text(errors="replace").splitlines() if re.search(r"api\.openai\.com|openai_key|curl", l) and "HARD RULES" not in l]
    subprocess.run([sys.executable, str(ext), str(tmp), "--since", str(since)], capture_output=True)
    got = sorted(tmp.glob("codex_img_*.png"))
    if paid or not got: print(f"外れ(有料の道の疑い {len(paid)} 行・回収 {len(got)} 枚)。{log.name} を見る"); return 1
    got[0].replace(D / "gen.png"); log.unlink()
    for f in tmp.iterdir(): f.unlink()
    tmp.rmdir(); print(f"gen.png({Image.open(D / 'gen.png').size})")
    return 0


def _targets(D):
    """的の絵から、部品ごとの「ここにあるはず」の所(的の絵の大きさの絵)。口の開いている所 = 肌より赤く暗い所と歯の白。色は合わせる的に使うだけ(部品の絵は生成の絵そのもの)"""
    O = np.asarray(Image.open(D / "open.png").convert("RGB"), np.float32) / 255; C = np.asarray(Image.open(D / "closed.png").convert("RGB"), np.float32) / 255
    skin = np.median(C.reshape(-1, 3), axis=0); lum = lambda a: 0.299 * a[..., 0] + 0.587 * a[..., 1] + 0.114 * a[..., 2]
    d = np.abs(O - skin).max(-1); mouth = ndi.binary_fill_holes(d > 0.12); lab, n = ndi.label(mouth)
    if n > 1: mouth = lab == int(np.argmax(ndi.sum(mouth, lab, range(1, n + 1)))) + 1
    sat = (O.max(-1) - O.min(-1)) / np.maximum(O.max(-1), 1e-6); ys = np.nonzero(mouth.any(1))[0]; mid = (ys.min() + ys.max()) / 2; yy = np.mgrid[0:O.shape[0], 0:O.shape[1]][0]
    teeth = mouth & (sat < 0.12) & (lum(O) > 0.8) & (yy < mid)
    tongue = mouth & (lum(O) > 0.55) & (sat > 0.2) & (yy > ys.min() + 0.3 * (ys.max() - ys.min()))
    line = (lum(skin[None, None]) - lum(C) > 0.06)
    return {"inner": mouth, "teeth": teeth, "tongue": tongue, "line": line}, O.shape[:2]


def _fit(al, target):
    """部品の濃さ al(マスの画素)を、的 target に合わせる(倍率と位置。ぼかした重なりが最大)。返り (倍率, tx, ty), 重なり"""
    k = 4; tb = ndi.gaussian_filter(target[::k, ::k].astype(float), 1.5); nb = np.sqrt((tb * tb).sum()) + 1e-9; sa = al[::k, ::k, None]; s0 = target.shape[1] / al.shape[1]

    def cost(p):
        if not 0.85 < p[0] / s0 < 1.18: return 1e9
        m = ndi.gaussian_filter(_warp(sa, p[0], p[1], p[2], tb.shape)[..., 0], 1.5); return -float((m * tb).sum() / (np.sqrt((m * m).sum()) * nb + 1e-9))
    best = (1e9, None)
    for ds in (0.94, 1.0, 1.06):
        for dy in range(-12, 13, 4):
            for dx in range(-12, 13, 4):
                p = np.array([s0 * ds, dx - (ds - 1) * s0 * sa.shape[1] / 2, dy - (ds - 1) * s0 * sa.shape[0] / 2]); c = cost(p)
                if c < best[0]: best = (c, p)
    x0 = best[1]; r = minimize(cost, x0, method="Nelder-Mead", options={"initial_simplex": np.vstack([x0] + [x0 + e for e in np.diag([0.01 * s0, 1.5, 1.5])]), "xatol": 0.03, "fatol": 1e-5, "maxiter": 400})
    return (r.x[0], r.x[1] * k, r.x[2] * k), round(-float(r.fun), 3)


def parts(args):
    D = _dir(args); T, shape = _targets(D); G = np.asarray(Image.open(D / "gen.png").convert("RGBA").resize((CELL[0] * 2, CELL[1] * 2), Image.LANCZOS), np.float32) / 255; out = {}; bad = 0
    for i, p in enumerate(PARTS):
        c = G[(i // 2) * CELL[1]:(i // 2 + 1) * CELL[1], (i % 2) * CELL[0]:(i % 2 + 1) * CELL[0]].copy()
        if (c[..., 3] > 0.5).sum() < 200: bad += 1; print(f"{p}: マスが空(gen.png を見る)"); continue
        # 歯・舌は、口の外へはみ出して描いてもらう(後で口の中の形で切り抜く)ので、的と重なる所だけで合わせる: 倍率は口の中と同じにして、位置だけ
        if p in ("teeth", "tongue") and "inner" in out:
            s = out["inner"]["fit"][0]; al = _warp(c[..., 3:4], s, 0, 0, shape)[..., 0] > 0.5; tg = T[p].astype(float); av = (~T["inner"]).astype(float); best = (-1e18, 0, 0)
            for dy in range(-80, 81, 2):
                for dx in range(-80, 81, 2):
                    m = ndi.shift(al.astype(float), (dy, dx), order=0); sc = (m * tg).sum() - 0.3 * (m * av).sum()
                    if sc > best[0]: best = (sc, dx, dy)
            f = (s, best[1], best[2]); a2 = ndi.shift(al.astype(float), (best[2], best[1]), order=0); sc = round(float((a2 * tg).sum() / max(tg.sum(), 1)), 3)
        else: f, sc = _fit(c[..., 3], T[p])
        a = np.clip(_warp(c, f[0], f[1], f[2], shape), 0, 1)
        a[~ndi.binary_dilation(a[..., 3] > 0.5, iterations=3)] = 0      # 薄いもや(濃い所から離れた薄い色)を消す
        lab, n = ndi.label(a[..., 3] > 0.08)
        if n: a[np.isin(lab, np.nonzero(ndi.sum(np.ones(lab.shape), lab, range(1, n + 1)) < ISLAND)[0] + 1)] = 0
        if p == "line":      # 線のマスは、線(いちばん横に長いかたまり)と、その下の光に分ける(別々に動く: 線は上の縁・光は下の縁について行く)
            lab, n = ndi.label(ndi.binary_dilation(a[..., 3] > 0.3, iterations=2)); objs = ndi.find_objects(lab); k = int(np.argmax([o[1].stop - o[1].start for o in objs])) + 1
            g = a.copy(); g[lab == k] = 0; a[(lab != k)] = 0
            if (g[..., 3] > 0.5).sum() > 30: Image.fromarray((g * 255 + 0.5).astype(np.uint8), "RGBA").save(D / "part_gloss.png")
        Image.fromarray((a * 255 + 0.5).astype(np.uint8), "RGBA").save(D / f"part_{p}.png"); out[p] = {"fit": [round(float(v), 4) for v in f], "score": sc}
        print(f"{LABEL[p]}({p}): 倍率 {f[0]:.4f}・ずれ [{f[1]:.1f}, {f[2]:.1f}]・的との重なり {sc}")
    (D / "parts.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))
    return 1 if bad else 0


def sheet(args):
    D = _dir(args); O = Image.open(D / "open.png").convert("RGB"); C = Image.open(D / "closed.png").convert("RGB"); w, h = O.size; bg = (120, 128, 136); f = _font(22)
    P = {p: Image.open(D / f"part_{p}.png") for p in NAMES if (D / f"part_{p}.png").exists()}
    if "gloss" in P: lg = P["line"].copy(); lg.alpha_composite(P.pop("gloss")); P["line"] = lg      # 見せる絵では、線と光は 1 枚で
    cols = [("今の口(あ。1 枚絵)", O), ("今の口(閉じ。1 枚絵)", C)]; tail = [(f"部品: {LABEL[p]}", P[p]) for p in P]
    comp = Image.new("RGBA", (w, h), (0, 0, 0, 0)); skin = Image.new("RGB", (w, h), C.getpixel((4, 4)))
    if "inner" in P:      # 部品を重ねた絵(開いた口): 口の中 → 歯・舌(口の中の形で切り抜く)
        comp.alpha_composite(P["inner"]); m = P["inner"].getchannel("A")
        for p in ("tongue", "teeth"):
            if p in P: t = P[p].copy(); t.putalpha(Image.fromarray((np.asarray(t.getchannel("A"), np.float32) * np.asarray(m, np.float32) / 255).astype(np.uint8))); comp.alpha_composite(t)
    a = skin.copy(); a.paste(comp, (0, 0), comp); cols.append(("部品を重ねた口(あ)", a))
    if "line" in P: b = skin.copy(); b.paste(P["line"], (0, 0), P["line"]); cols.append(("部品の口(閉じ)", b))
    cols += tail
    n = 4; rows = -(-len(cols) // n); o = Image.new("RGB", (n * (w + 8), rows * (h + 42)), "white"); d = ImageDraw.Draw(o)      # 4 つずつ折り返す
    for i, (t, im) in enumerate(cols):
        x, y = (i % n) * (w + 8), (i // n) * (h + 42); o.paste(Image.new("RGB", (w, h), bg), (x, y + 34))
        o.paste(im, (x, y + 34), im if im.mode == "RGBA" else None); d.text((x + 4, y + 4), t, fill=(190, 0, 0), font=f)
    o.save(args.out); print(f"書いた: {args.out}({o.size[0]}×{o.size[1]})")
    return 0


def _hole(O, skin):
    """口のアップの絵 O(0〜1)の、口の穴(肌と違う色のいちばん大きいかたまり)"""
    m = ndi.binary_fill_holes(np.abs(O - skin).max(-1) > 0.12); lab, n = ndi.label(m)
    return lab == int(np.argmax(ndi.sum(m, lab, range(1, n + 1)))) + 1 if n else None


def add(args):
    import kf_cdp
    from kf_cdp import Page
    model, rig = _cfg(); D = _dir(args); B = json.loads((D / "box.json").read_text()); box = B["box"]; z = B["Z"]; V = rig["visemes"]
    A = {p: np.asarray(Image.open(D / f"part_{p}.png").convert("RGBA")) for p in NAMES}
    # 層: 部品の絵(的の絵の大きさ)から、絵のある所を余白 2px で切り出す
    after = V["replace"][0]; model["layers"] = [l for l in model["layers"] if l["name"] not in NAMES.values()]      # 入れ直す時も、重ねる順は NAMES の順
    for p, name in NAMES.items():
        ys, xs = np.nonzero(A[p][..., 3] > 8); x0, y0, x1, y1 = xs.min() // z - 2, ys.min() // z - 2, xs.max() // z + 3, ys.max() // z + 3
        Image.fromarray(A[p][y0 * z:y1 * z, x0 * z:x1 * z], "RGBA").save(MODEL / "layers" / f"{name}.png")
        ent = {"name": name, "file": f"layers/{name}.png", "x": int(box[0] + x0), "y": int(box[1] + y0), "w": int(x1 - x0), "h": int(y1 - y0), "visible": True, "opacity": 1.0}
        lay = model["layers"]; old = next((i for i, l in enumerate(lay) if l["name"] == name), None)
        if old is not None: lay[old] = ent
        else: lay.insert(next(i for i, l in enumerate(lay) if l["name"] == after) + 1, ent)
        after = name
        for f in ("keyforms.src.json", "cubism.json"): _insert_part(MODEL / f, name, V["replace"][0])
        rig["layers"][name] = {"role": "mouth", "cell": MESH, **({"maskBy": NAMES["inner"]} if p in ("teeth", "tongue") else {})}
    mx = lambda c: box[0] + c / z; my = lambda r: box[1] + r / z      # 的の絵の画素 → モデルの px
    # 閉じた口の線
    ln = A["line"][..., 3] > 128
    xs = np.nonzero(ln.any(0))[0]; cx = mx((xs.min() + xs.max() + 1) / 2); hwL = (xs.max() + 1 - xs.min()) / 2 / z
    col = lambda m, x: np.nonzero(m[:, int(np.clip(round((x - box[0]) * z), 0, m.shape[1] - 1))])[0]
    U = np.linspace(-1, 1, NS); curve = []
    for u in U:
        r = col(ln, cx + u * hwL * 0.985); curve.append(my((r.min() + r.max() + 1) / 2))
    lc = curve[NS // 2]
    # 開いた口(あ)の縁
    ia = A["inner"][..., 3] > 128; xs = np.nonzero(ia.any(0))[0]; icx = mx((xs.min() + xs.max() + 1) / 2); ihw = (xs.max() + 1 - xs.min()) / 2 / z
    ys = np.nonzero(ia.any(1))[0]; up = lc - my(ys.min()); down = my(ys.max() + 1) - lc; top = []; bot = []
    for u in U:
        r = col(ia, icx + u * ihw * 0.97); top.append(my(r.min()) - lc); bot.append(my(r.max() + 1) - lc)
    top[0] = bot[0] = (top[0] + bot[0]) / 2; top[-1] = bot[-1] = (top[-1] + bot[-1]) / 2      # 両端は 1 点に

    # 母音ごとの口の穴の大きさ: 今の口パク(絵の入れ替え)を撮って測る
    async def shots():
        async with Page() as pg:
            await pg.puppet("mp"); off = "(()=>{const p=window.__kfq['mp'];if(p.rig.mouthParts)p.rig.mouthParts.on=false})()"; await pg.ev(off)
            await pg.pose("mp", {"mouthOpen": 0}); C = np.asarray((await pg.shot_view("mp", list(box), scale=z, bg=(1, 1, 1, 1))).convert("RGB"), np.float32) / 255
            skin = np.median(C.reshape(-1, 3), axis=0); G = {}; T = {}
            for v in V["shapes"]:
                if v == "aHalf": continue
                await pg.ev(f"window.__kfq['mp'].setVowel('{v}')"); G[v] = []
                for o in OPENS:
                    await pg.pose("mp", {"mouthOpen": o}); O = np.asarray((await pg.shot_view("mp", list(box), scale=z, bg=(1, 1, 1, 1))).convert("RGB"), np.float32) / 255
                    m = _hole(O, skin); yy, xx = np.nonzero(m); G[v].append([o, round((xx.max() + 1 - xx.min()) / 2 / z, 2), round(lc - my(yy.min()), 2), round(my(yy.max() + 1) - lc, 2)])
                    if o == OPENS[-1]:      # 歯が見える母音か(口の穴の中の、白い所の割合)
                        sat = (O.max(-1) - O.min(-1)) / np.maximum(O.max(-1), 1e-6); T[v] = 1 if ((sat < 0.12) & (O.mean(-1) > 0.8) & m).sum() / m.sum() > 0.03 else 0
            await pg.ev("window.__kfq['mp'].setVowel('a')")
            return G, T
    G, T = kf_cdp.run(shots())
    r1 = lambda a: [round(float(v), 2) for v in a]
    # on = 部品の口を使うか。入れた直後は false(今までの絵の入れ替えのまま)。じゅんが比べて「部品の方が良い」と言ってから true にする(入れ直しても、今の値を保つ)
    rig["mouthParts"] = {"on": rig.get("mouthParts", {}).get("on", False), "layers": NAMES, "cx": round(float(cx), 2), "hinge": round(float(lc), 2), "bendOpen": 0.3,
                         "line": {"hw": round(float(hwL), 2), "curve": r1(curve)},
                         "inner": {"cx": round(float(icx), 2), "hw": round(float(ihw), 2), "up": round(float(up), 2), "down": round(float(down), 2), "top": r1(top), "bottom": r1(bot)},
                         "geom": G, "teeth": T, "sheet": f"source/mouth_parts/{D.name}/gen.png", "fit": json.loads((D / "parts.json").read_text()),
                         **{k: rig.get("mouthParts", {})[k] for k in ("forms", "formsKeep", "formsOn") if k in rig.get("mouthParts", {})}}
    rig["_mouthPartsDoc"] = ("mouthParts: 口の部品(F49。じゅん「口のデフォーマはまだだっけ?」。tools/kf_mouthparts.py add が書く。手で直さない)。口を、母音ごとの 1 枚絵の入れ替えでなく、部品を曲げて作る。"
                             "layers = 部品の層(line 閉じた口の線・inner 口の中・tongue 舌・teeth 上の歯・gloss 線の下の光。画像生成した「分解された口」)。cx = 口の真ん中、hinge = 付け根の高さ(閉じた口の線の真ん中)。"
                             "line { hw 半分の幅, curve 線の高さ(u = −1〜1 を等分) }、inner { cx, hw, up 付け根から上の端, down 下の端, top / bottom 縁の高さ(付け根から) }。"
                             "geom.<母音> = [[開き, 半分の幅, 上へ, 下へ], …](px。今の口パクの絵から測った口の穴の大きさ。開き 0 は閉じた口の線)、teeth.<母音> = 歯を出すか、bendOpen = 開ききった時に残す線の反り。"
                             "動かし方は runtime/puppet.js(口の中は付け根の線の上に開く・線は上の縁に乗る・光は下の縁について行く・歯と舌は口の中の形で切り抜く)。on: false で、今までの絵の入れ替え(visemes)に戻る。sheet = 生成の絵、fit = 位置合わせ")
    txt = (MODEL / "model.json").read_text(); _dump(MODEL / "model.json", model, 1 if txt.startswith("{\n \"") else 2); _dump(MODEL / "rig.json", rig, 1)
    print(f"線: 真ん中 x {cx:.2f}・高さ {lc:.2f}・半分の幅 {hwL:.2f} / 開いた口: 半分の幅 {ihw:.2f}・上へ {up:.2f}・下へ {down:.2f}")
    for v, rows in G.items(): print(f"  {v}: {rows} 歯 {T[v]}")
    print(f"書いた: 層 {len(NAMES)} 枚・model.json・keyforms.src.json・cubism.json・rig.json(mouthParts)")
    return 0


def forms(args):
    """表情の口の形を、その表情の口(今までの絵の入れ替えで画面に出した物)から測って rig.json の mouthParts.forms に書く(表情の口も、部品の口を曲げて作る)。
    線の口 = 線の真ん中の高さ(u ごと)・半分の幅・真ん中 / 穴の口(丸い口)= 穴の 半分の幅・上へ・下へ。KEEP の表情は絵のまま(曲げて作れない形)。
    絵の濃さでなく、画面の色(肌と違う所)で測る: 口パクの大きさの絵は、口のまわりに肌の当て布が付いている"""
    import kf_cdp
    from kf_cdp import Page
    model, rig = _cfg(); P = rig["mouthParts"]; I = P["inner"]; U = np.linspace(-1, 1, NS); out = {}; D = _dir(args); B = json.loads((D / "box.json").read_text()); box = B["box"]; z = B["Z"]
    todo = {n: [x for x in e.get("show", []) if "mouth" in x][0] for n, e in rig["expressions"].items() if [x for x in e.get("show", []) if "mouth" in x] and n not in KEEP}

    async def shots():
        async with Page() as pg:
            await pg.puppet("mf"); await pg.ev("window.__kfq['mf'].rig.mouthParts.on=false"); R = {}
            for n in todo:
                await pg.pose("mf", {"mouthOpen": 0}, expr=n); R[n] = np.asarray((await pg.shot_view("mf", list(box), scale=z, bg=(1, 1, 1, 1))).convert("RGB"), np.float32) / 255
            return R
    R = kf_cdp.run(shots())
    for n, O in R.items():
        skin = np.median(O.reshape(-1, 3), axis=0); m = np.abs(O - skin).max(-1) > 0.09
        yy, xx = np.mgrid[0:m.shape[0], 0:m.shape[1]]; m &= (np.abs(box[0] + xx / z - P["cx"]) < 36) & (np.abs(box[1] + yy / z - P["hinge"]) < 24)      # 口のまわりだけ(箱の隅に写る襟などは見ない)
        lab, k = ndi.label(ndi.binary_dilation(m, iterations=2))
        m &= np.isin(lab, np.nonzero(ndi.sum(m, lab, range(1, k + 1)) > 0.25 * z * z)[0] + 1)      # 小さい点は除く
        ys, xs = np.nonzero(m); x0, x1, y0, y1 = xs.min(), xs.max() + 1, ys.min(), ys.max() + 1; cx = box[0] + (x0 + x1) / 2 / z; hw = (x1 - x0) / 2 / z
        if (y1 - y0) / z > 8 and ndi.binary_fill_holes(m).sum() / ((x1 - x0) * (y1 - y0)) > 0.5:      # 穴の口: 付け根の高さは、開いた口(あ)と同じ割合の所
            top, bot = box[1] + y0 / z, box[1] + y1 / z; hy = top + (bot - top) * I["up"] / (I["up"] + I["down"])
            out[n] = {"layer": todo[n], "cx": round(float(cx), 2), "hw": round(float(hw), 2), "curve": [round(float(hy), 2)] * NS, "hole": [round(float(hw), 2), round(float(hy - top), 2), round(float(bot - hy), 2)]}
        else:
            cols = np.nonzero(m.any(0))[0]; mid = np.array([(np.nonzero(m[:, c])[0].min() + np.nonzero(m[:, c])[0].max() + 1) / 2 for c in cols])
            cur = [round(float(box[1] + np.interp((cx + u * hw * 0.985 - box[0]) * z, cols, mid) / z), 2) for u in U]
            out[n] = {"layer": todo[n], "cx": round(float(cx), 2), "hw": round(float(hw), 2), "curve": cur}
        print(f"{n}({todo[n]}): {'穴' if 'hole' in out[n] else '線'} 真ん中 x {out[n]['cx']}・半分の幅 {out[n]['hw']}" + (f"・穴 {out[n]['hole']}" if "hole" in out[n] else f"・高さ 端 {out[n]['curve'][0]} / 真ん中 {out[n]['curve'][NS // 2]} / 端 {out[n]['curve'][-1]}"))
    P["forms"] = out; P["formsKeep"] = {k: v for k, v in KEEP.items() if k in rig["expressions"]}
    P.setdefault("formsOn", False)      # 入れた直後は false(表情の口は絵のまま)。じゅんが比べて選んでから true にする
    _dump(MODEL / "rig.json", rig, 1); print(f"書いた: rig.json(mouthParts.forms {list(out)}。絵のまま: {list(P['formsKeep'])})")
    return 0


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("cmd", choices=["prep", "gen", "parts", "sheet", "add", "forms"]); ap.add_argument("--dir"); ap.add_argument("--out")
    args = ap.parse_args(); return {"prep": prep, "gen": gen, "parts": parts, "sheet": sheet, "add": add, "forms": forms}[args.cmd](args)


if __name__ == "__main__":
    sys.exit(main())
