#!/usr/bin/env python3
"""表情の目を「分解された目」として画像生成で作り、部品ごとの層としてモデルに入れる道具(F47)。
じゅん「色んな表情の目があるけどまだデフォーマしてないよね」→(1 枚絵を色で切り抜いた版を見て)「切り抜ききつくない?笑」「分解された目を画像生成するのよ」。

考え方:
  表情の目の 1 枚絵(眉・まつ毛・白目・黒目がくっついた絵)を、色で切り抜かない。その絵を下敷きに、画像生成(Codex の無料の image_gen)で
  「眉だけ / まつ毛とまぶたの線だけ / 白目だけ」の 3 段に分かれた絵を描いてもらう(形は動かさず、部品だけ残す頼み方。黒目の裏・まつ毛の下も描かれる)。
  黒目は生成しない: ふつうの顔の黒目 3 層(虹彩・瞳孔・ハイライト)を、表情の目の中でもそのまま使う(目線・瞳孔・ハイライト・奥行き・ゆれが同じ設定で効く)。

  prep [表情…] [--rev 版]: 生成に渡す絵を作る(source/expr_parts/<キャラ>/)。tgt_<表情>.png = 髪を消した目のアップ(的)、tri_<表情>.png = それを 3 段に並べた下敷き、
                          ex_pair.png = ふつうの目の「下敷き | 分けた例」、prompt.txt = 頼み方。表情の 1 枚絵が出る版で流す(入れた後のモデルでは --rev で前の版を指す)
  gen <表情…>:            1 つずつ生成して gen_<表情>.png に置く(codex exec -s read-only。有料の道に落ちていないかも見る)。数分 / 1 表情
  add [表情…]:            gen_<表情>.png を 3 段に分け、的の絵に位置を合わせ(まつ毛 = 倍率と位置、白目・眉 = 位置)、層 <表情>_eyebrow / _eyelash / _eyewhite として
                          layers・model.json・keyforms.src.json・cubism.json・rig.json に入れる。元の 1 枚絵の層は消さずに見えなくする(測る時の手本)。
                          rig.json: expressions の show / hide・exprBlink・exprMorph の layers・exprEyes(白目・黒目の置き場所 [dx, dy, sx, sy]・目線の幅)・exprParts(元の絵・位置合わせ)
  表情の目のほかに、同じやり方で: 黒目の無い目の絵(^^ の笑い目)= まつ毛の線だけの層 <表情>_eyelash / 表情の時の閉じ目の絵 = 線だけの層 <元の層>_line
                          (名前は元の閉じ目の層。眉・肌の当て布は持たせず、眉は表情の眉の部品を出したまま。rig.json の exprClosed)。prep は、まだ 1 枚絵のままの物を全部出す
  check [表情…]:          位置合わせの重なり・元の絵の目の開いている所を白目が覆う割合・部品の汚れ(小さい島・白目に残った青)。外れ = 終了コード 1
  sheet --out 絵.png:     的の絵 / 今のパペットの絵(髪なし)/ 部品 を並べる(リグに載せる前に、じゅんに見せる絵)

使い方(ai_rig の中で。prep・sheet は Chrome 9477 と serve.py 8791 が要る):
  uv run -q --with websockets --with pillow --with numpy --with scipy python tools/kf_exprparts.py prep|gen|add|check|sheet [表情…] [--dir 置き場] [--out 絵.png]
"""
import argparse, json, os, re, subprocess, sys, time
from pathlib import Path
import kf_model

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy import ndimage as ndi
from scipy import sparse
from scipy.optimize import minimize
from scipy.sparse.linalg import spsolve

ROOT = Path(__file__).resolve().parents[1]
MODEL = kf_model.DIR
Z = 4              # 部品の絵と的の絵の細かさ(モデルの何倍か)
PAD = 16           # 位置合わせの台の余白(モデルの px。目の箱の外へはみ出すまつ毛の先のため)
PARTS = ("eyebrow", "eyelash", "eyewhite")      # 生成の絵の段(上から)= 層の名前の後ろ
BASE = {"eyebrow": ["eyebrow"], "eyelash": ["eyelash_lower", "eyelash"], "eyewhite": ["eyewhite"]}      # ふつうの顔の同じ部品(例の絵・層の順・親の手本)
IRIS_LAYERS = ["irides", "irides_pupil", "irides_hl"]
HAIR_ROLES = ("frontHair", "backHair")
BLUE_DIFF = 12     # 黒目の色: 青 − 赤 がこれより上(縁の濃い紺も入る。まつ毛の茶・黒は 青 ≦ 赤)
BLUE_SAT = 0.25    # 黒目の色: 鮮やかさ(0〜1)がこれより上(白目の影の薄い紫は入らない)
WHITE_SAT = 0.16   # 白目の色: 鮮やかさがこれより下
WHITE_VAL = 125    # 白目の色: 明るさ(R G B のいちばん大きい値)がこれより上
WHITE_WARM = 12    # 白目の色: 赤 − 青 がこれより下(明るい肌は赤が強い)
TOP_DARK = 110     # 上まつ毛の線より上にある、明るさがこれより下の画素は、黒目ではなくまつ毛の側
VERT = 0.4         # 白目を埋める時の縦の続きの強さ(横 = 1)
OVER = 0.05        # まつ毛の線の無い縁から、黒目をどこまではみ出させるか(黒目の半径に対する比)
HAIR_GB = 22       # 眉・前髪の色(黄土色・黄色): 緑 − 青 がこれより上(まぶたの線の薄い赤茶は 11 前後、眉は 31 前後、前髪は 75 前後)
ISLAND = 40        # 部品の絵の、これより小さい島(Z 倍の画素)は生成の汚れとして消す
Q = {"lash": 0.80, "cover": 0.90, "blue": 0, "hair": 0, "island": 0}      # 合格の線: まつ毛の重なり・元の絵の目の開いている所を白目が覆う割合・白目に残った青・小さい島

PROMPT = """Create ONE image using ONLY your built-in image_gen tool (image edit of the SECOND attached image).

HARD RULES (cost): Use ONLY the built-in image_gen tool. Do NOT call any external HTTP API. Do NOT use the OpenAI API key or ~/.openai_key. Do NOT write or run any python/node/curl script. Do NOT use gpt-image-2 or any API model.

FIRST ATTACHED IMAGE = an EXAMPLE pair, left and right halves separated by a magenta line:
 - LEFT half: a close-up of an anime girl's eyes (hair removed), repeated 3 times in three equal horizontal bands.
 - RIGHT half: the result of decomposing it into rig parts, band by band, each part at EXACTLY the same position as on the left:
     top band = only the two eyebrows
     middle band = only the eyelash / eyelid line art (upper lash with its dark-red outer corner, lower-lash marks; no eye white, no iris, no skin)
     bottom band = only the two eye whites (the COMPLETE white shape, including what is hidden behind the iris and under the upper lash, with the soft gray-violet shadow along the top; no iris, no pupil, no outline)
   (In the example the removed areas are shown as gray; in your output they must be TRANSPARENT.)

SECOND ATTACHED IMAGE = the image to process: the same girl with a different expression, again repeated 3 times in three equal bands (1024x1536, each band 1024x512).

TASK: edit the SECOND image the same way, producing "exploded" rig parts for a Live2D-style puppet. Output: 1024x1536 PNG with a TRANSPARENT background:
 - TOP band: keep ONLY the two eyebrows.
 - MIDDLE band: keep ONLY the eyelash and eyelid line art of both eyes (thick dark upper lash with its dark-red outer corner and lash tips, the thin eyelid crease line above it, the thin lower-eyelid line). Where the iris or hair fragments cover part of a line, complete the line cleanly.
 - BOTTOM band: ONLY the two eye whites: complete filled white shapes that exactly fill the eye openings (extend slightly under the upper lash), iris and pupil removed and replaced by white, soft gray-violet shadow along the top like the example.
If the eyes in the second image are CLOSED (no eye white is visible), the MIDDLE band is just the closed-eye lash line of each eye (with its lash tips), and the BOTTOM band must be left completely empty (fully transparent).
Everything else (skin, face, ears, hair fragments, irises, blush, nose) must be removed to full transparency.

MOST IMPORTANT: this is a tracing/segmentation job, not a redesign. Every kept part must stay at EXACTLY the same pixel position, size and shape as in the second image — if the output band is laid over the corresponding input band, the lines must coincide. Do not move, resize, straighten, round or restyle anything. Same colors, same line weight, crisp clean anime edges.
No text, no labels, no borders, no watermark.

When finished, print done.
"""


def _cfg():
    return json.loads((MODEL / "model.json").read_text()), json.loads((MODEL / "rig.json").read_text())


def _layer(model, name):
    return next(l for l in model["layers"] if l["name"] == name)


def _classes(a):
    r, g, b, al = a[..., 0], a[..., 1], a[..., 2], a[..., 3]; mx = a[..., :3].max(2); mn = a[..., :3].min(2)
    sat = (mx - mn) / np.maximum(mx, 1); op = al > 128
    blue = op & (b - r > BLUE_DIFF) & (b > g * 0.8) & (sat > BLUE_SAT)
    white = op & (sat < WHITE_SAT) & (mx > WHITE_VAL) & (r - b < WHITE_WARM)
    return op, blue, white


def _split(a, split_x):
    """片目ずつ: 黒目 I・目の開いている所 O(白目 + 黒目。穴は埋める)。返り [(I, O), (I, O)](画面左・右)。黒目の無い絵は None"""
    op, blue, white = _classes(a); h, w = op.shape; out = []
    for lo, hi in ((0, split_x), (split_x, w)):
        bl = np.zeros_like(blue); bl[:, lo:hi] = blue[:, lo:hi]
        lab, n = ndi.label(ndi.binary_closing(bl, np.ones((3, 3))))
        if n == 0: return None
        sz = ndi.sum(bl, lab, range(1, n + 1))
        if sz.max() < 150: return None
        I = ndi.binary_fill_holes(lab == int(np.argmax(sz)) + 1)
        cand = np.zeros_like(blue); cand[:, lo:hi] = (white | I)[:, lo:hi]
        lab, n = ndi.label(cand); ids = np.unique(lab[I]); ids = ids[ids > 0]
        O = ndi.binary_fill_holes(ndi.binary_closing(np.isin(lab, ids), np.ones((1, 3))))      # 黒目と白目の間の 1px の縦の線も入れる
        O = _trim_top(a, I, O); I = I & O
        # まつ毛の線で区切られた、すぐ隣(2px 以内)の白目の切れ端も、目の開いている所に入れる(残すと、動いた黒目の上に白い切れ端がかぶる)
        wl, wn = ndi.label(white & ~O & cand); near = np.unique(wl[ndi.binary_dilation(O, iterations=2) & (wl > 0)])
        for k in near:
            if (wl == k).sum() <= 0.3 * O.sum(): O = O | (wl == k)
        out.append((I, O))
    return out


def _trim_top(a, I, O):
    """上まつ毛の下の縁は 1 本の線。黒目の上の暗い紺(まつ毛の影・まつ毛に混ざった青)を黒目と見ると、そこだけ上へ食い込む。
    白目の列の上の端に 2 次式を当て、それより上の暗い画素を、目の開いている所から外す(明るい黒目はそのまま)"""
    xs = np.nonzero(O.any(0))[0]; top = np.array([np.argmax(O[:, x]) for x in xs]); Id = ndi.binary_dilation(I, iterations=2)
    wcol = np.array([not Id[t, x] for x, t in zip(xs, top)])
    if wcol.sum() < 6 or (xs[wcol] < xs[~wcol].min(initial=10 ** 6)).sum() < 2 or (xs[wcol] > xs[~wcol].max(initial=-1)).sum() < 2: return O
    co = np.polyfit(xs[wcol], top[wcol], 2 if wcol.sum() >= 10 else 1)
    for _ in range(2):      # 外れ(目頭・目じりの跳ね)を除いて当て直す
        res = top[wcol] - np.polyval(co, xs[wcol]); keep = np.abs(res) <= max(2.0, 2 * np.std(res))
        if keep.sum() >= 6: co = np.polyfit(xs[wcol][keep], top[wcol][keep], 2 if keep.sum() >= 10 else 1)
    dark = a[..., :3].max(2) < TOP_DARK; O = O.copy(); wx = xs[wcol]
    for x in xs[~wcol]:
        if x < wx.min() or x > wx.max(): continue      # 白目の列の間だけ(外へは延ばさない。目頭・目じりは線が曲がる)
        lim = int(np.floor(np.polyval(co, x) - 1.0))
        if lim > 0: O[:lim, x] &= ~dark[:lim, x]
    lab, n = ndi.label(O)
    if n > 1: sz = ndi.sum(O, lab, range(1, n + 1)); O = lab == int(np.argmax(sz)) + 1
    return O


def _fill(rgb, known, unknown):
    """unknown の画素を、known の色から内側へなめらかに延ばして埋める(横の続きを強く)"""
    out = rgb.copy(); ys, xs = np.nonzero(unknown); n = len(ys); idx = -np.ones(unknown.shape, int); idx[ys, xs] = np.arange(n)
    rows, cols, vals = [], [], []; b = np.zeros((n, 3)); H, W = unknown.shape
    for k, (y, x) in enumerate(zip(ys, xs)):
        tot = 0.0
        for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1), (-1, -1), (-1, 1), (1, -1), (1, 1)):
            yy, xx = y + dy, x + dx
            if not (0 <= yy < H and 0 <= xx < W): continue
            ln = np.hypot(dx, dy); wgt = (VERT + (1 - VERT) * (dx / ln) ** 4) / ln
            if unknown[yy, xx]: rows.append(k); cols.append(idx[yy, xx]); vals.append(-wgt); tot += wgt
            elif known[yy, xx]: b[k] += wgt * rgb[yy, xx]; tot += wgt
        rows.append(k); cols.append(k); vals.append(tot or 1.0)
    M = sparse.csr_matrix((vals, (rows, cols)), shape=(n, n))
    for c in range(3): out[ys, xs, c] = spsolve(M, b[:, c])
    # 分かっている色に 1 つもつながらない島(白目の見えていない目頭など)は、分かっている色の真ん中の値で埋める
    lab, n = ndi.label(unknown, np.ones((3, 3))); touch = np.unique(lab[ndi.binary_dilation(known, np.ones((3, 3))) & unknown])
    lone = unknown & ~np.isin(lab, touch)
    if lone.any() and known.any(): out[lone] = np.median(rgb[known], 0)
    return out


def _art_white(a, sides):
    """元の 1 枚絵 a の、黒目のあった所を白目の色で埋めた絵(RGB)。黒目の合わせで「黒目の下の色」に使う(絵には出さない)"""
    op, blue, white = _classes(a); rgb = a[..., :3]
    I = sides[0][0] | sides[1][0]; O = sides[0][1] | sides[1][1]
    d_in = ndi.distance_transform_edt(O)
    known = O & white & ~ndi.binary_dilation(I, iterations=3) & (d_in > 2.0)
    if known.sum() < 20: known = O & white & ~ndi.binary_dilation(I, iterations=1)
    return _fill(rgb, known, O & ~known)


def _iris_base(model, rig):
    L = _layer(model, "irides"); p = MODEL / "layers/irides.orig.png"
    if not p.exists(): p = MODEL / L["file"]
    return np.asarray(Image.open(p).convert("RGBA").resize((L["w"], L["h"]))).astype(float), L


def _place(base, BL, AL, ctr, t, shape):
    """ふつうの黒目 base(層の箱 BL)を、表情の絵の箱 AL の中に置いた RGBA。ctr = ふつうの黒目の真ん中、t = [dx, dy, sx, sy]"""
    dx, dy, sx, sy = t; H, W = shape
    Y, X = np.mgrid[0:H, 0:W].astype(float); qx = X + 0.5 + AL["x"]; qy = Y + 0.5 + AL["y"]
    px = ctr[0] + (qx - ctr[0] - dx) / sx - BL["x"] - 0.5; py = ctr[1] + (qy - ctr[1] - dy) / sy - BL["y"] - 0.5
    pm = base.copy(); pm[..., :3] *= pm[..., 3:4] / 255.0
    out = np.dstack([ndi.map_coordinates(pm[..., c], [py, px], order=1, mode="constant", cval=0.0) for c in range(4)])
    al = np.maximum(out[..., 3:4], 1e-6); out[..., :3] = out[..., :3] / al * 255.0
    return out


def _fit(a, Wimg, O, base, BL, AL, ctr, side_mask):
    """ふつうの黒目を、元の絵 a の黒目に合わせる。差 = 目の開いている所(縁を 1px 除く)の、重ねた絵と元の絵の R G B の差の平均"""
    reg = ndi.binary_erosion(O & side_mask, iterations=1); ys, xs = np.nonzero(reg)
    y0, y1, x0, x1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1; R = reg[y0:y1, x0:x1]
    sub = {"x": AL["x"] + x0, "y": AL["y"] + y0}; tgt = a[y0:y1, x0:x1, :3]; wh = Wimg[y0:y1, x0:x1, :3]

    def cost(t):
        if t[2] < 0.4 or t[3] < 0.4: return 1e9
        ir = _place(base, BL, sub, ctr, t, R.shape); k = ir[..., 3:4] / 255.0
        return float(np.abs(wh * (1 - k) + ir[..., :3] * k - tgt)[R].mean())

    best = (1e9, None)
    for s in (0.7, 0.8, 0.9, 1.0, 1.1):
        for dy in range(-12, 13, 3):
            for dx in range(-9, 10, 3):
                c = cost([dx, dy, s, s])
                if c < best[0]: best = (c, [dx, dy, s, s])
    x0 = np.array(best[1], float); simplex = np.vstack([x0] + [x0 + e for e in np.diag([1.5, 1.5, 0.05, 0.05])])
    r = minimize(cost, x0, method="Nelder-Mead", options={"xatol": 0.02, "fatol": 0.01, "maxiter": 800, "initial_simplex": simplex})
    t = [round(float(v), 3) for v in r.x]
    return t, float(cost(t))


# ---------- 置き場・箱 ----------
def _dir(args):
    return Path(args.dir) if args.dir else ROOT / "source" / "expr_parts" / kf_model.NAME


def _tbox(rig):
    x0, y0, x1, y1 = rig["exprMorph"]["box"]; return x0, y0, x1 - x0, y1 - y0


def _tribox(rig):
    """下敷きの 1 段(横:縦 = 2:1)が写す箱。的の箱と同じ幅で、縦の真ん中"""
    x, y, w, h = _tbox(rig); th = w / 2; return x, y + (h - th) / 2, w, th


def _src(rig, expr):
    """その表情の、元の 1 枚絵の層(目・眉)。入れた後は exprParts に取ってある"""
    P = rig.get("exprParts", {}).get(expr)
    if P: return P["src"]
    return [n for n in rig["expressions"][expr].get("show", []) if "eye" in n or "brow" in n]


def _closed_of(rig, expr):
    """その表情の閉じ目の、元の絵の層(線だけの層に入れ替えた後は exprClosed から引く)"""
    bl = rig.get("exprBlink", {}).get("exprs", {}).get(expr)
    if not bl or not bl.get("show"): return None
    s = bl["show"][0]
    return next((old for old, c in rig.get("exprClosed", {}).items() if c["line"] == s), s)


def _targets(model, rig):
    """生成する物 {名前: {kind, expr, params}}。open = 黒目のある表情の目(眉・まつ毛・白目)/ lash = 黒目の無い目の絵(^^ の笑い目。まつ毛の線だけ)/
    closed = 表情の時の閉じ目の絵(名前 = 元の閉じ目の層。線だけ。同じ絵を使う表情は 1 回)"""
    T = {}
    for n in rig["exprMorph"]["exprs"]:
        T[n] = {"kind": "open" if _has_iris(model, rig, n) else "lash", "expr": n, "params": {}}
    for n in rig.get("exprBlink", {}).get("exprs", {}):
        old = _closed_of(rig, n)
        if old and old not in T: T[old] = {"kind": "closed", "expr": n, "params": {"eyeOpenL": 0.2, "eyeOpenR": 0.2}}
    return T


def _done(rig, name):
    return name in rig.get("exprParts", {}) or name in rig.get("exprClosed", {})


def _dump(path, obj, indent):
    txt = path.read_text(); path.write_text(json.dumps(obj, ensure_ascii=False, indent=indent) + ("\n" if txt.endswith("\n") else ""))


def _font(n):
    try: return ImageFont.truetype("/System/Library/Fonts/ヒラギノ角ゴシック W6.ttc", n)
    except Exception: return ImageFont.load_default()


# ---------- prep: 生成に渡す絵 ----------
def _band(model, names, box, bg=(150, 156, 162)):
    x, y, w, h = box; s = 1024 / w; c = Image.new("RGBA", (1024, 512), (0, 0, 0, 0))
    for n in names:
        L = _layer(model, n); im = Image.open(MODEL / L["file"]).convert("RGBA").resize((round(L["w"] * s), round(L["h"] * s)), Image.LANCZOS)
        t = Image.new("RGBA", (1024, 512), (0, 0, 0, 0)); t.paste(im, (round((L["x"] - x) * s), round((L["y"] - y) * s))); c.alpha_composite(t)
    o = Image.new("RGB", (1024, 512), bg); o.paste(c, (0, 0), c); return o


def prep(args):
    import kf_cdp
    from kf_cdp import Page
    model, rig = _cfg(); D = _dir(args); D.mkdir(parents=True, exist_ok=True); tb = _tbox(rig); tr = _tribox(rig); T = _targets(model, rig)
    names = args.exprs or [n for n in T if not _done(rig, n)]      # まだ 1 枚絵のままの物(入れた後の物を作り直す時は、名前と --rev を書く)
    miss = [n for n in names if n not in T]
    if miss: print(f"知らない名前: {miss}。あるのは {list(T)}"); return 1
    hide = "for(const L of p.layers)if(" + "||".join(f"L.cfg.role==='{r}'" for r in HAIR_ROLES) + ")L.meta.opacity=0;"
    extra = sorted({x for n in names for x in rig["expressions"].get(T[n]["expr"], {}).get("deform", {}).get("show", []) if "eye" not in x and "brow" not in x and "mouth" not in x})
    hide += f"for(const n of {json.dumps(extra)})if(p.byName[n])p.byName[n].meta.opacity=0;"      # 目の上に乗る飾り(涙の粒・ほお紅)は、下敷きに写さない

    async def shots():
        async with Page() as pg:
            await pg.puppet("xp", rev=args.rev)
            for n in [None] + names:
                t = T[n] if n else {"expr": None, "params": {}}
                await pg.pose("xp", t["params"], expr=t["expr"], pre=hide)
                (await pg.shot_view("xp", list(tb), scale=Z, bg=(1, 1, 1, 1))).convert("RGB").save(D / f"tgt_{n or 'neutral'}.png")
    kf_cdp.run(shots())

    def tri(name):
        t = Image.open(D / f"tgt_{name}.png"); y0 = round((tr[1] - tb[1]) * Z)
        t = t.crop((0, y0, t.width, y0 + round(tr[3] * Z))).resize((1024, 512), Image.LANCZOS); o = Image.new("RGB", (1024, 1536))
        for i in range(3): o.paste(t, (0, i * 512))
        return o
    if not (D / "ex_pair.png").exists() or args.example:      # 例の絵は、最初の 1 回だけ作る(生成に渡した絵を、後から変えない)
        ex = Image.new("RGB", (2048 + 16, 1536), (255, 0, 255)); ex.paste(tri("neutral"), (0, 0))
        for i, p in enumerate(PARTS): ex.paste(_band(model, BASE[p], tr), (1024 + 16, i * 512))
        ex.save(D / "ex_pair.png")
    (D / "prompt.txt").write_text(PROMPT)
    for n in names: tri(n).save(D / f"tri_{n}.png")
    print(f"書いた: {D}/(tgt_・tri_ × {len(names)}: {[f'{n}({T[n]['kind']})' for n in names]}、prompt.txt)。次 = gen <名前…>")
    return 0


# ---------- gen: 画像生成(Codex の無料の image_gen) ----------
def gen(args):
    D = _dir(args); ext = Path.home() / ".claude/skills/codex-image/extract_codex_image.py"; bad = 0
    if not args.exprs: print("表情の名前を書く(1 つずつ生成する)"); return 1
    for e in args.exprs:
        since = int(time.time()); log = D / f"codex_{e}.log"; tmp = D / f"_gen_{e}"; tmp.mkdir(exist_ok=True)
        with open(D / "prompt.txt") as fin, open(log, "w") as fout:
            subprocess.run(["codex", "exec", "-s", "read-only", "--skip-git-repo-check", "-i", str(D / "ex_pair.png"), "-i", str(D / f"tri_{e}.png")], stdin=fin, stdout=fout, stderr=subprocess.STDOUT, cwd=D)
        paid = [l for l in log.read_text(errors="replace").splitlines() if re.search(r"api\.openai\.com|openai_key|curl", l) and "HARD RULES" not in l]
        subprocess.run([sys.executable, str(ext), str(tmp), "--since", str(since)], capture_output=True)
        got = sorted(tmp.glob("codex_img_*.png"))
        if paid or not got: bad += 1; print(f"{e}: 外れ(有料の道の疑い {len(paid)} 行・回収 {len(got)} 枚)。{log.name} を見る"); continue
        got[0].replace(D / f"gen_{e}.png"); log.unlink()
        for f in tmp.iterdir(): f.unlink()
        tmp.rmdir(); print(f"{e}: gen_{e}.png({Image.open(D / f'gen_{e}.png').size})")
    return 1 if bad else 0


# ---------- add: 位置合わせ → 層にする ----------
def _warp(a, s, tx, ty, shape):
    """生成の部品 a(段の画素)を、台(的の絵の座標 = モデルの Z 倍 + 余白)へ。台 = s × 生成 + t"""
    Y, X = np.mgrid[0:shape[0], 0:shape[1]].astype(float)
    return np.dstack([ndi.map_coordinates(a[..., c], [(Y - ty) / s, (X - tx) / s], order=1, mode="constant", cval=0) for c in range(a.shape[2])])


def _target(rig, D, name):
    """的の絵(髪なしの目のアップ)から、濃い線・目の開いている所・眉。台(余白つき)の大きさで返す。
    目のまわり(zone)= 目の開いている所のまわり。黒目の無い絵(閉じ目・笑い目)は、ふつうの黒目の置き場所のまわりの箱"""
    T = np.asarray(Image.open(D / f"tgt_{name}.png").convert("RGB")).astype(float); T = np.pad(T, ((PAD * Z, PAD * Z), (PAD * Z, PAD * Z), (0, 0)), constant_values=255)
    r, g, b = T[..., 0], T[..., 1], T[..., 2]; lum = 0.299 * r + 0.587 * g + 0.114 * b; mx = T.max(2); mn = T.min(2); sat = (mx - mn) / np.maximum(mx, 1)
    white = (sat < WHITE_SAT) & (mx > WHITE_VAL) & (r - b < WHITE_WARM); blue = (b - r > BLUE_DIFF) & (b > g * 0.8) & (sat > BLUE_SAT)
    lab, n = ndi.label(ndi.binary_closing(white | blue, np.ones((3, 3)))); keep = np.zeros(lum.shape, bool)
    for k in np.unique(lab[blue]):
        if k and (lab == k).sum() > 125 * Z * Z: keep |= lab == k
    opening = ndi.binary_fill_holes(keep)
    if opening.any(): zone = ndi.binary_dilation(opening, iterations=14 * Z)
    else:
        zone = np.zeros(lum.shape, bool); tb = _tbox(rig); F = rig["irisFx"]
        for cx, cy in F["centers"]:
            x0, x1 = round((cx - 2.3 * F["r"][0] - tb[0] + PAD) * Z), round((cx + 2.3 * F["r"][0] - tb[0] + PAD) * Z); y0, y1 = round((cy - 1.4 * F["r"][1] - tb[1] + PAD) * Z), round((cy + 1.4 * F["r"][1] - tb[1] + PAD) * Z)
            zone[max(y0, 0):y1, max(x0, 0):x1] = True
    dark = (lum < 95) & (b - r < BLUE_DIFF) & zone
    brow0 = (lum > 140) & (lum < 228) & (r - b > 45) & (g - b > 20); ys = np.nonzero(opening.any(1))[0]
    if len(ys): brow0[ys.min() - 6 * Z:] = False
    else: brow0[:] = False
    lab, n = ndi.label(brow0); brow = np.zeros(lum.shape, bool)
    for k in range(1, n + 1):      # 横に長い線だけ(前髪の切れ端の三角は除く)
        yy, xx = np.nonzero(lab == k)
        if xx.max() - xx.min() > 25 * Z and (xx.max() - xx.min()) > 3 * (yy.max() - yy.min()): brow |= lab == k
    return dict(dark=dark, opening=opening, zone=zone, brow=brow, shape=lum.shape)


def _hair(a):
    """眉・前髪の色(黄土色・黄色)の画素。まつ毛・まぶたの線(黒・暗い赤・薄い赤茶)と見分ける。
    生成は、まつ毛の段に眉を描き足す事がある(おこ: 眉が 2 本になり、まばたきでまつ毛と一緒に縮む方が見えた)"""
    lum = 0.299 * a[..., 0] + 0.587 * a[..., 1] + 0.114 * a[..., 2]
    return (a[..., 3] > 60) & (lum > 120) & (a[..., 1] - a[..., 2] > HAIR_GB)


def _register(rig, D, expr, want=PARTS):
    """生成の 3 段を、的の絵に合わせる。want = 使う段(閉じ目・笑い目は、まつ毛の段だけ)。返り: 部品ごとの台の上の絵(RGBA 0〜255)と、合わせの数字"""
    tb = _tbox(rig); tr = _tribox(rig); TG = _target(rig, D, expr); shape = TG["shape"]
    bl = next((x for x in _src(rig, expr) if "brow" in x), None) if expr in rig["expressions"] else None
    if bl:      # 眉の線だけの手本の層(m_brow_<表情>)があれば、的の眉はそれ(色で拾うと、濃い茶色の眉はまぶたの線と見分けられない)
        TG["brow"] = _part_on_grid(_cfg()[0], bl, (tb[0] - PAD, tb[1] - PAD), shape)[..., 3] > 128
    im = Image.open(D / f"gen_{expr}.png").convert("RGBA"); W, H = im.size; h = H // 3
    G = {p: np.asarray(im.crop((0, i * h, W, (i + 1) * h))).astype(float) for i, p in enumerate(PARTS)}
    blur = lambda m, sg=3: ndi.gaussian_filter(m.astype(float), sg)
    # 頼んだ通りなら、段の画素 → 台 は この倍率とずれ
    s0 = tr[2] * Z / W; t0 = np.array([(tr[0] - tb[0] + PAD) * Z, (tr[1] - tb[1] + PAD) * Z])
    la = G["eyelash"]; ll = 0.299 * la[..., 0] + 0.587 * la[..., 1] + 0.114 * la[..., 2]; ld = ((la[..., 3] > 128) & (ll < 110)).astype(float)[..., None]
    tbl = blur(TG["dark"]); tn = np.sqrt((tbl * tbl).sum()) + 1e-9

    def cost(p):
        if not 0.85 < p[0] / s0 < 1.2: return 1e9
        m = blur(_warp(ld, p[0], p[1], p[2], shape)[..., 0]); return -float((m * tbl).sum() / (np.sqrt((m * m).sum()) * tn + 1e-9))
    best = (1e9, None)
    for ds in (0.94, 1.0, 1.06):      # 生成は、段の中で絵ごと少し上下・拡大する事がある
        for dy in range(-48, 49, 12):
            for dx in (-12, 0, 12):
                p = np.array([s0 * ds, t0[0] + dx - (ds - 1) * s0 * W / 2, t0[1] + dy - (ds - 1) * s0 * h / 2]); c = cost(p)
                if c < best[0]: best = (c, p)
    x0 = best[1]; r = minimize(cost, x0, method="Nelder-Mead", options={"initial_simplex": np.vstack([x0] + [x0 + e for e in np.diag([0.02 * s0, 5, 5])]), "xatol": 0.2, "fatol": 1e-4, "maxiter": 300})
    s, ltx, lty = r.x

    def shift_fit(part, target, avoid=None, ry=30 * Z, rx=6 * Z):
        """同じ倍率のまま、位置だけ(的との重なりが最大。avoid に出た分は引く)"""
        m = (_warp(G[part][..., 3:4] / 255.0, s, ltx, lty, shape)[..., 0] > 0.5).astype(float); best = (-1e18, 0, 0)
        if not target.any(): return 0, 0
        tg = target.astype(float); av = avoid.astype(float) if avoid is not None else None
        for dy in range(-ry, ry + 1, 2):
            for dx in range(-rx, rx + 1, 2):
                mm = ndi.shift(m, (dy, dx), order=0); sc = (mm * tg).sum() - (0.6 * (mm * av).sum() if av is not None else 0)
                if sc > best[0]: best = (sc, dx, dy)
        return best[1], best[2]
    skin = ~(TG["opening"] | ndi.binary_dilation(TG["dark"], iterations=2)) & TG["zone"]
    has = lambda p: p in want and (G[p][..., 3] > 20).sum() > 200
    wdx, wdy = shift_fit("eyewhite", TG["opening"], skin) if has("eyewhite") else (0, 0); bdx, bdy = shift_fit("eyebrow", ndi.binary_dilation(TG["brow"], iterations=3)) if has("eyebrow") else (0, 0)
    off = {"eyebrow": (bdx, bdy), "eyelash": (0, 0), "eyewhite": (wdx, wdy)}; out = {}
    for p in PARTS:
        if not has(p): continue
        a = np.clip(_warp(G[p], s, ltx + off[p][0], lty + off[p][1], shape), 0, 255)
        if p == "eyelash":      # まつ毛の段に混ざった眉・前髪の切れ端(黄土色・黄色)を消す。まぶたの線の薄い赤茶は 緑 − 青 が小さい
            hair = _hair(a)
            if hair.any(): a[ndi.binary_dilation(hair, iterations=2)] = 0
        # 薄いもや(濃い所から離れた、うっすら色の付いた画素。生成が時々付ける)を消す: 濃い所(濃さ 128 より上)から Z 画素より遠い所は透明に
        a[~ndi.binary_dilation(a[..., 3] > 128, iterations=Z)] = 0
        lab, n = ndi.label(a[..., 3] > 20)      # 小さい島(生成の汚れ・上で消した物の切れ端)を消す
        if n:
            sz = ndi.sum(np.ones(lab.shape), lab, range(1, n + 1)); small = np.isin(lab, np.nonzero(sz < ISLAND)[0] + 1); a[small] = 0
        a[a[..., 3] < 6] = 0; out[p] = a
    tf = {"scale": round(float(s) / Z, 4), "lash": [round(float(ltx), 1), round(float(lty), 1)], "white": [wdx, wdy], "brow": [bdx, bdy], "score": round(-float(r.fun), 3), "brow_found": bool(TG["brow"].any())}
    return out, tf, TG


def _limits(Wa, La, org, t, ctr, r, px, split_col, side):
    """目線で黒目を動かせる量 [左, 右, 上, 下](モデルの px)。台の上で測る。目の開いている所 = 白目があって、まつ毛がかぶっていない所。
    その縁のすぐ外にまつ毛・まぶたの線があれば px のまま(黒目がもぐっても切り口が見えない)。無ければ、黒目の端が縁に届くまで(+ 半径の OVER 倍)"""
    O = (Wa > 0.5) & (La < 0.5); H, W = O.shape
    if side == 0: O[:, split_col:] = False
    else: O[:, :split_col] = False
    cx, cy = (ctr[0] + t[0] - org[0]) * Z, (ctr[1] + t[1] - org[1]) * Z; rx, ry = r[0] * t[2] * Z, r[1] * t[3] * Z
    ys = [y for y in range(int(cy - ry * 0.35), int(cy + ry * 0.35) + 1) if 0 <= y < H and O[y].any()]
    xs = [x for x in range(int(cx - rx * 0.35), int(cx + rx * 0.35) + 1) if 0 <= x < W and O[:, x].any()]
    line = lambda y, x: 0 <= y < H and 0 <= x < W and La[y, x] > 0.5

    def one(edges, iris_edge, sign, lined, full, rad):
        if not edges: return full
        gap = (float(np.median(edges)) - iris_edge) * sign / Z
        if gap <= 0.5 or np.mean(lined) > 0.5: return full
        return round(float(min(full, max(1.0, gap + OVER * rad / Z))), 2)
    K = range(1, 4 * Z + 1)
    lo = [int(np.argmax(O[y])) for y in ys]; hi = [W - 1 - int(np.argmax(O[y][::-1])) for y in ys]
    to = [int(np.argmax(O[:, x])) for x in xs]; bo = [H - 1 - int(np.argmax(O[:, x][::-1])) for x in xs]
    return [one(lo, cx - rx, -1, [any(line(y, x - k) for k in K) for y, x in zip(ys, lo)], px[0], rx),
            one([v + 1 for v in hi], cx + rx, 1, [any(line(y, x + k) for k in K) for y, x in zip(ys, hi)], px[0], rx),
            one(to, cy - ry, -1, [any(line(y - k, x) for k in K) for y, x in zip(to, xs)], px[1], ry),
            one([v + 1 for v in bo], cy + ry, 1, [any(line(y + k, x) for k in K) for y, x in zip(bo, xs)], px[1], ry)]


def _iris_fit(model, rig, expr):
    """ふつうの黒目を、元の 1 枚絵の黒目に重ねた時の [dx, dy, sx, sy](片目ずつ)と、元の絵の目の開いている所"""
    F = rig["irisFx"]; base, BL = _iris_base(model, rig)
    for art in _src(rig, expr):
        AL = _layer(model, art); a = np.asarray(Image.open(MODEL / AL["file"]).convert("RGBA").resize((AL["w"], AL["h"]))).astype(float)
        split = rig["eyes"]["sideSplitX"] - AL["x"]; sides = _split(a, split)
        if sides is None: continue
        Wr = _art_white(a, sides); cols = np.arange(a.shape[1])[None, :]; fits = []
        for s in range(2):
            t, c = _fit(a, Wr, sides[s][1], base, BL, AL, F["centers"][s], (cols < split) if s == 0 else (cols >= split)); fits.append(t)
        return fits, (sides[0][1] | sides[1][1]), AL
    return None, None, None


def _has_iris(model, rig, expr):
    for art in _src(rig, expr):
        AL = _layer(model, art); a = np.asarray(Image.open(MODEL / AL["file"]).convert("RGBA").resize((AL["w"], AL["h"]))).astype(float)
        if _split(a, rig["eyes"]["sideSplitX"] - AL["x"]) is not None: return True
    return False


def _insert_part(path, name, like):
    """keyforms.src.json / cubism.json の parts に、like と同じ中身で name を足す(字のまま足す。書き直すと手で整えた並びが全部変わる)"""
    if not path.exists(): return
    txt = path.read_text()
    if f'"{name}":' in txt: return
    m = re.search(r'(\n?[ \t]*)"' + re.escape(like) + r'":( ?)(\{[^{}]*\})', txt)
    if not m: print(f"注意: {path.name} に {like} が無い({name} を足せない)"); return
    path.write_text(txt[:m.end()] + f',{m.group(1)}"{name}":{m.group(2)}{m.group(3)}' + txt[m.end():])


def _put_layer(model, rig, lname, a, org, after, like, flags):
    """台の上の絵 a を、層の絵(Z 倍のまま)と箱(モデルの px。整数)にして入れる。after = この層たちのすぐ上へ、like = 親(デフォーマ)の手本の層"""
    ys, xs = np.nonzero(a[..., 3] > 8)
    x0, y0, x1, y1 = max(xs.min() // Z - 1, 0), max(ys.min() // Z - 1, 0), min(xs.max() // Z + 2, a.shape[1] // Z), min(ys.max() // Z + 2, a.shape[0] // Z)
    Image.fromarray(a[y0 * Z:y1 * Z, x0 * Z:x1 * Z].astype(np.uint8), "RGBA").save(MODEL / "layers" / f"{lname}.png")
    ent = {"name": lname, "file": f"layers/{lname}.png", "x": int(org[0] + x0), "y": int(org[1] + y0), "w": int(x1 - x0), "h": int(y1 - y0), "visible": True, "opacity": 1.0}
    lay = model["layers"]; old = next((i for i, l in enumerate(lay) if l["name"] == lname), None)
    if old is not None: lay[old] = ent
    else: lay.insert(max(i for i, l in enumerate(lay) if l["name"] in after) + 1, ent)
    for f in ("keyforms.src.json", "cubism.json"): _insert_part(MODEL / f, lname, like)
    rig["layers"][lname] = flags


def _add_open(model, rig, D, expr, org, split_col):
    """黒目のある表情の目: 眉・まつ毛・白目の層 + ふつうの黒目(exprEyes)"""
    fits, artO, AL = _iris_fit(model, rig, expr)
    parts, tf, TG = _register(rig, D, expr); src = _src(rig, expr); names = {p: f"{expr}_{p}" for p in PARTS}
    for p in PARTS:
        if p not in parts: print(f"{expr}: {p} の段が空(生成の絵を見る)"); return False
        # 白目・まつ毛は eye: true(まばたきで、ふつうの目と同じように縮む。閉じ目の絵への入れ替え exprBlink までの間)
        _put_layer(model, rig, names[p], parts[p], org, BASE[p], BASE[p][-1], {"role": "feature"} if p == "eyebrow" else {"role": "feature", "eye": True})
    for l in model["layers"]:
        if l["name"] in src: l["visible"] = False      # 元の 1 枚絵は、測る時の手本として残す(見えなくする)
    Wa = parts["eyewhite"][..., 3] / 255.0; La = parts["eyelash"][..., 3] / 255.0; F = rig["irisFx"]; px = rig["eyes"]["iris"]["px"]
    lim = [_limits(Wa, La, org, fits[s], F["centers"][s], F["r"], px, split_col, s) for s in range(2)]; gaze = [min(lim[0][i], lim[1][i]) for i in range(4)]
    e = rig["expressions"][expr]; new = [names["eyewhite"], names["eyelash"], names["eyebrow"]]
    keeps = rig.get("exprParts", {}).get(expr, {}).get("keeps_brow", "eyebrow" not in e.get("hide", []))      # 元の 1 枚絵の時に、ふつうの眉を出したままだったか(測る道具 kf_expr が使う)
    e["show"] = new + [n for n in e["show"] if n not in src and n not in new and not n.endswith("_w")]
    e["hide"] = [n for n in e["hide"] if n not in IRIS_LAYERS] + [n for ns in BASE.values() for n in ns if n not in e["hide"]]
    e.pop("brow", None)      # 眉は自分の部品を出す(ふつうの眉を動かす値は要らない)
    bl = rig.get("exprBlink", {}).get("exprs", {}).get(expr)
    # 閉じ目の絵に入れ替わる間に消す物: 白目・まつ毛。眉は、閉じ目の絵に眉ごと描いてある間だけ消す(元の 1 枚絵に眉ごと描いてあった表情で、閉じ目がまだ元の絵の時)
    baked = not keeps and not any("brow" in n for n in src) and _closed_of(rig, expr) not in rig.get("exprClosed", {})      # 閉じ目を線だけにした後は、眉を出したまま
    if bl: bl["hide"] = [names["eyewhite"], names["eyelash"]] + ([names["eyebrow"]] if baked else [])
    rig["exprMorph"]["exprs"][expr]["layers"] = new
    rig.setdefault("exprEyes", {})[expr] = {"white": names["eyewhite"], "iris": fits, "gaze": gaze}
    rig.setdefault("exprParts", {})[expr] = {"src": src, "keeps_brow": keeps, "sheet": f"source/expr_parts/{D.name}/gen_{expr}.png", "fit": tf}
    print(f"{expr}: まつ毛の重なり {tf['score']}・倍率 {tf['scale']}・白目のずらし {tf['white']}・眉のずらし {tf['brow']}{'' if tf['brow_found'] else '(的の眉が拾えず、まつ毛と同じ位置)'}・黒目 {fits}・目線の幅 {gaze}")
    return True


def _add_lash(model, rig, D, name, org):
    """黒目の無い目の絵(^^ の笑い目): まつ毛の線だけの層に入れ替える(眉は、ふつうの眉のまま)"""
    parts, tf, TG = _register(rig, D, name, want=("eyelash",)); src = _src(rig, name); new = f"{name}_eyelash"
    if "eyelash" not in parts: print(f"{name}: まつ毛の段が空(生成の絵を見る)"); return False
    _put_layer(model, rig, new, parts["eyelash"], org, BASE["eyelash"], BASE["eyelash"][-1], {"role": "feature"})
    for l in model["layers"]:
        if l["name"] in src: l["visible"] = False
    e = rig["expressions"][name]; keeps = rig.get("exprParts", {}).get(name, {}).get("keeps_brow", "eyebrow" not in e.get("hide", []))
    e["show"] = [new] + [n for n in e["show"] if n not in src and n != new]
    rig["exprMorph"]["exprs"][name]["layers"] = [new]
    rig.setdefault("exprParts", {})[name] = {"src": src, "keeps_brow": keeps, "sheet": f"source/expr_parts/{D.name}/gen_{name}.png", "fit": tf}
    print(f"{name}(まつ毛の線だけ): 重なり {tf['score']}・倍率 {tf['scale']}")
    return True


def _add_closed(model, rig, D, old, org):
    """表情の時の閉じ目の絵: 線だけの層 <元の層>_line に入れ替える。眉は、その表情の眉の部品を出したまま(閉じ目の絵に眉・肌の当て布を持たせない)"""
    parts, tf, TG = _register(rig, D, old, want=("eyelash",)); new = f"{old}_line"
    if "eyelash" not in parts: print(f"{old}: まつ毛の段が空(生成の絵を見る)"); return False
    _put_layer(model, rig, new, parts["eyelash"], org, [old], old, {"role": "feature"})
    users = [n for n in rig["exprBlink"]["exprs"] if _closed_of(rig, n) == old]
    for n in users:
        bl = rig["exprBlink"]["exprs"][n]; bl["show"] = [new]; bl["hide"] = [x for x in bl["hide"] if not x.endswith("_eyebrow")]
    for l in model["layers"]:
        if l["name"] == old: l["visible"] = False
    rig.setdefault("exprClosed", {})[old] = {"line": new, "sheet": f"source/expr_parts/{D.name}/gen_{old}.png", "fit": tf}
    print(f"{old}(閉じ目の線。使う表情 {users}): 重なり {tf['score']}・倍率 {tf['scale']}")
    return True


def add(args):
    model, rig = _cfg(); D = _dir(args); tb = _tbox(rig); done = []; T = _targets(model, rig)
    org = (tb[0] - PAD, tb[1] - PAD); split_col = round((rig["eyes"]["sideSplitX"] - org[0]) * Z)
    # 表情の目(open・lash)を先に、閉じ目を後に(閉じ目は、眉の部品があるかで消す物が変わる)
    for name in sorted([n for n in T if (not args.exprs or n in args.exprs) and (D / f"gen_{n}.png").exists()], key=lambda n: T[n]["kind"] == "closed"):
        k = T[name]["kind"]
        ok = _add_open(model, rig, D, name, org, split_col) if k == "open" else _add_lash(model, rig, D, name, org) if k == "lash" else _add_closed(model, rig, D, name, org)
        if not ok: return 1
        done.append(name)
    if not done: print("入れる表情が無い(gen_<表情>.png を先に作る)"); return 1
    rig["_exprEyesDoc"] = ("exprEyes: 表情の目でも、ふつうの顔の黒目 3 層(虹彩・瞳孔・ハイライト)を使う(F47。tools/kf_exprparts.py add が書く。手で直さない)。"
                           "<表情> = { white = その表情の白目の層(黒目はこの絵の濃さで切り抜く)、iris = [画面左の目, 画面右の目] の [dx, dy, sx, sy](ふつうの黒目の真ん中から px ずらし、真ん中のまわりに sx・sy 倍)、"
                           "gaze = 目線で黒目を動かせる量 [左, 右, 上, 下](px。eyes.iris.px より小さい側 = 目の縁にまつ毛・まぶたの線が無く、黒目がはみ出すと切り口が見える側。目線の値をこの幅に縮める) }。"
                           "その表情の目が出ている間だけ効く(exprBlink で閉じ目に入れ替わっている間は、黒目も消える)。目線・瞳孔・ハイライト・奥行き・ゆれは irisFx のまま")
    rig["_exprPartsDoc"] = ("exprParts: 表情の目の部品(<表情>_eyebrow / _eyelash / _eyewhite)の出どころ(tools/kf_exprparts.py add が書く)。src = 元の 1 枚絵の層(model.json で見えなくしてある。測る時の手本)、"
                            "keeps_brow = 元の 1 枚絵の時に、ふつうの眉を出したままだったか(kf_expr.py が、元の絵から測る時に使う)、sheet = 画像生成した「分解された目」の絵、fit = 位置合わせ(scale = 生成の 1px がモデルの何 px か・lash / white / brow = ずらし・score = まつ毛の濃い線の重なり 0〜1)")
    if rig.get("exprClosed"):
        rig["_exprClosedDoc"] = ("exprClosed: 表情の時の閉じ目の絵を、線だけの層にした物(tools/kf_exprparts.py add が書く)。<元の閉じ目の層> = { line = 線だけの層(exprBlink の show はこれ)、sheet = 生成の絵、fit = 位置合わせ }。"
                                 "元の層(肌の当て布・眉つきの 1 枚絵)は model.json で見えなくしてある。閉じ目の間も、眉は表情の眉の部品を出したまま(exprBlink の hide に眉を書かない)。"
                                 "黒目の無い目の絵(^^ の笑い目)は、まつ毛の線だけの層 <表情>_eyelash に入れ替える(exprParts に出どころ)")
    txt = (MODEL / "model.json").read_text(); _dump(MODEL / "model.json", model, 1 if txt.startswith("{\n \"") else 2); _dump(MODEL / "rig.json", rig, 1)
    print(f"書いた: {len(done)} 個({done})の層・model.json・keyforms.src.json・cubism.json・rig.json(exprEyes・exprParts・exprClosed)")
    return 0


# ---------- check / sheet ----------
def _part_on_grid(model, name, org, shape):
    L = _layer(model, name); a = np.asarray(Image.open(MODEL / L["file"]).convert("RGBA").resize((L["w"] * Z, L["h"] * Z), Image.LANCZOS)).astype(float)
    out = np.zeros(tuple(shape) + (4,)); y, x = (L["y"] - org[1]) * Z, (L["x"] - org[0]) * Z; y0, x0 = max(y, 0), max(x, 0); y1, x1 = min(y + a.shape[0], shape[0]), min(x + a.shape[1], shape[1])
    if y1 > y0 and x1 > x0: out[y0:y1, x0:x1] = a[y0 - y:y1 - y, x0 - x:x1 - x]
    return out


def check(args):
    model, rig = _cfg(); tb = _tbox(rig); org = (tb[0] - PAD, tb[1] - PAD); shape = ((tb[3] + 2 * PAD) * Z, (tb[2] + 2 * PAD) * Z); bad = 0; T = _targets(model, rig)
    print("| 名前 | 種類 | まつ毛の重なり(位置合わせ) | 元の絵の目の開いている所を白目が覆う割合 | 白目に残った青(画素) | まつ毛に残った髪の色(画素) | 小さい島(部品ごと) | 判定 |\n|---|---|---|---|---|---|---|---|")
    kinds = {"open": "表情の目", "lash": "笑い目(線だけ)", "closed": "閉じ目(線だけ)"}
    for name, t in T.items():
        if args.exprs and name not in args.exprs: continue
        if not _done(rig, name): print(f"| {name} | {kinds[t['kind']]} | —(まだ 1 枚絵のまま) | | | | | |"); continue
        if t["kind"] == "open": P = rig["exprParts"][name]; layers = [f"{name}_{p}" for p in PARTS]; lash = f"{name}_eyelash"
        elif t["kind"] == "lash": P = rig["exprParts"][name]; layers = [f"{name}_eyelash"]; lash = layers[0]
        else: P = rig["exprClosed"][name]; layers = [P["line"]]; lash = layers[0]
        cover = blue = None
        if t["kind"] == "open":
            fits, artO, AL = _iris_fit(model, rig, name); W = _part_on_grid(model, f"{name}_eyewhite", org, shape)
            O = np.zeros(shape, bool); big = np.kron(artO, np.ones((Z, Z), bool)); y, x = (AL["y"] - org[1]) * Z, (AL["x"] - org[0]) * Z; O[y:y + big.shape[0], x:x + big.shape[1]] = big
            cover = float(((W[..., 3] > 128) & O).sum() / max(O.sum(), 1)); blue = int(((W[..., 2] - W[..., 0] > 40) & (W[..., 3] > 128)).sum())
        isl = []
        for ln in layers:
            a = _part_on_grid(model, ln, org, shape); lab, n = ndi.label(a[..., 3] > 20)
            isl.append(int((ndi.sum(np.ones(lab.shape), lab, range(1, n + 1)) < ISLAND).sum()) if n else 0)
        hair = int(_hair(_part_on_grid(model, lash, org, shape)).sum())
        ok = P["fit"]["score"] >= Q["lash"] and (cover is None or cover >= Q["cover"]) and (blue or 0) <= Q["blue"] and sum(isl) <= Q["island"] and hair <= Q["hair"]; bad += not ok
        print(f"| {name} | {kinds[t['kind']]} | {P['fit']['score']:.3f} | {'—' if cover is None else f'{cover * 100:.1f}%'} | {'—' if blue is None else blue} | {hair} | {' / '.join(map(str, isl))} | {'OK' if ok else '外れ'} |")
    print(f"\n合格の線: 重なり {Q['lash']} 以上・覆う割合 {Q['cover'] * 100:.0f}% 以上・青 {Q['blue']} 画素・髪の色 {Q['hair']} 画素・島 {Q['island']} 個。形が元の絵とどれだけ同じかは、sheet の絵で見る(数字は「大きく外していない」事だけ)")
    return 1 if bad else 0


def sheet(args):
    import kf_cdp
    from kf_cdp import Page
    model, rig = _cfg(); D = _dir(args); tb = _tbox(rig); T = _targets(model, rig); names = [n for n in T if _done(rig, n) and (not args.exprs or n in args.exprs)]
    if not names: print("入れた物が無い"); return 1
    hide = "for(const L of p.layers)if(" + "||".join(f"L.cfg.role==='{r}'" for r in HAIR_ROLES) + ")L.meta.opacity=0;"; shots = {}

    async def run():
        async with Page() as pg:
            await pg.puppet("xs", rev=None); await pg.puppet("xh", rev=None)
            for n in names:
                t = T[n]
                await pg.pose("xs", t["params"], expr=t["expr"], pre=hide); a = (await pg.shot_view("xs", list(tb), scale=Z, bg=(1, 1, 1, 1))).convert("RGB")
                await pg.pose("xh", t["params"], expr=t["expr"]); b = (await pg.shot_view("xh", list(tb), scale=Z, bg=(1, 1, 1, 1))).convert("RGB"); shots[n] = (a, b)
    kf_cdp.run(run())
    TW, TH = tb[2] * Z, tb[3] * Z; org = (tb[0], tb[1]); f = _font(26); cols = ["元の絵(1 枚絵。髪なし)", "部品で組んだ今の絵(髪なし)", "部品で組んだ今の絵", "生成した部品"]
    out = Image.new("RGB", ((TW + 8) * 4, (TH + 40) * len(names)), (255, 255, 255)); d = ImageDraw.Draw(out)
    for r, n in enumerate(names):
        t = T[n]; y = r * (TH + 40); pc = Image.new("RGBA", (TW, TH), (120, 130, 140, 255))
        layers = [f"{n}_{p}" for p in ("eyewhite", "eyelash", "eyebrow")] if t["kind"] == "open" else [f"{n}_eyelash"] if t["kind"] == "lash" else [rig["exprClosed"][n]["line"]]
        for ln in layers: pc.alpha_composite(Image.fromarray(_part_on_grid(model, ln, org, (TH, TW)).astype(np.uint8), "RGBA"))
        ims = [Image.open(D / f"tgt_{n}.png") if (D / f"tgt_{n}.png").exists() else Image.new("RGB", (TW, TH), (200, 200, 200)), shots[n][0], shots[n][1], pc.convert("RGB")]
        lab = rig["expressions"][t["expr"]].get("label", t["expr"]) + ("" if t["kind"] != "closed" else " などの閉じ目")
        for c, im in enumerate(ims):
            out.paste(im, (c * (TW + 8), y + 40)); d.text((c * (TW + 8) + 6, y + 6), f"{lab}: {cols[c]}", fill=(200, 0, 0), font=f)
    out.save(args.out); print(f"書いた: {args.out}({out.width}×{out.height})")
    return 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for n in ("prep", "gen", "add", "check", "sheet"):
        p = sub.add_parser(n); p.add_argument("exprs", nargs="*"); p.add_argument("--dir", help="生成の絵の置き場(省くと source/expr_parts/<キャラ>)")
        if n == "prep": p.add_argument("--rev", help="表情の 1 枚絵が出る版(省くと作業ツリー)"); p.add_argument("--example", action="store_true", help="例の絵 ex_pair.png も作り直す")
        if n == "sheet": p.add_argument("--out", required=True)
    args = ap.parse_args()
    sys.exit({"prep": prep, "gen": gen, "add": add, "check": check, "sheet": sheet}[args.cmd](args))
