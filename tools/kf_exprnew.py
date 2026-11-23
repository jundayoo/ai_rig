#!/usr/bin/env python3
"""まだ無い表情を足す道具(F48)。じゅん「まだない他の表情は?」→ 候補から「ドヤ顔,泣き(うるうる)」。

考え方(今ある表情と同じ作りにする):
  1. ふつうの顔(髪なし)を下敷きに、画像生成(Codex の無料の image_gen)で、その表情の顔の絵を 1 枚作る(目・眉・口だけ変える。まわりは動かさない)
  2. その絵から「目と眉の 1 枚絵」「口の線の絵」を層にする。どちらも画面には出さない手本: 目の 1 枚絵 = 測る道具 kf_expr.py と、部品を生成する時の下敷き /
     口の線 = その表情の閉じ口として画面に出す(喋っている間は消える。rig.json の visemes.closedOnly)
  3. 後は今までの道具: kf_expr.py measure → apply → morph --write、kf_exprparts.py prep → gen → add(目を「分解された目」の部品に)→ check → sheet をじゅんに見せる

  prep <表情…>: 生成に渡す絵を作る(source/expr_new/<キャラ>/)。base.png = 髪なしの顔 1024、mask_<表情>.png = 変えてよい所(白)、prompt_<表情>.txt = 頼み方
  gen <表情…>:  1 つずつ生成して face_<表情>.png に置く(codex exec -s read-only。有料の道に落ちていないかも見る)
  tears <表情…>: 涙の粒のある表情(NEW の tears)だけ。face_<表情>.png の涙の粒を色で見つけ、2 枚を生成する:
                face_<表情>_dry.png = 涙だけ消した顔(目の手本はこちら。涙が黒目の測り方を狂わせる)/ tears_<表情>.png = 涙の粒だけの透明な絵(同じ位置。色で切り抜かない)
  add <表情…>:  顔の絵を base.png に位置合わせ(倍率と位置。変えていない所の線で)→ 層 m_eyes_<表情>(目と眉の 1 枚絵)・m_brow_<表情>(眉の線だけ。測る道具用)・
                m_mouth_<表情>(口の線。画面に出す)・<表情>_tears(涙の粒。画面に出す)と、rig.json の expressions・exprBlink・layers、model.json、keyforms.src.json・cubism.json

  tearlayer <表情…>: 涙の粒だけを部品にする(あくび用。目と口は今ある部品を動かして作る時)。層 <表情>_tears と、粒を出すだけの表情を書く
  drops <表情…>: 涙の粒のプルプルの設定(rig.json の drops。値はこの道具の DROPS)だけ書き直す(add も書く。目を部品にした後は add を流し直さない)

表情の中身(頼み方・ラベル)は、この道具の NEW に書く。
使い方(ai_rig の中で。prep は Chrome 9477 と serve.py 8791 が要る):
  uv run -q --with websockets --with pillow --with numpy --with scipy python tools/kf_exprnew.py prep|gen|tears|add|drops <表情…> [--dir 置き場]
"""
import argparse, json, re, subprocess, sys, time
from pathlib import Path
import kf_model

import numpy as np
from PIL import Image
from scipy import ndimage as ndi
from scipy.optimize import minimize

sys.path.insert(0, str(Path(__file__).parent))
from kf_exprparts import _cfg, _dump, _insert_part, _layer, _warp, HAIR_ROLES, Z

ROOT = Path(__file__).resolve().parents[1]
MODEL = kf_model.DIR
GEN = 1024
EYE_LAYERS = ["eyewhite", "eyelash", "eyelash_lower"]
HIDE = ["eyewhite", "irides", "irides_pupil", "irides_hl", "eyelash", "eyelash_lower", "eye_close-r", "eye_close-l", "eyebrow", "mouth_close"]      # その表情の間に消す、ふつうの顔の部品
LIKE = {"eyes": "m_eyes_angry", "mouth": "m_mouth_angry"}      # 親(デフォーマ)と層の順の手本
# 涙の粒のプルプル(rig.json の drops。runtime/puppet.js)。じゅんが比べ動画 choice_tears から「B ぷるん」を選んだ値(その場でふるえる + 首・まばたきで遅れて揺れる。落ちない)
DROPS = {"anchor": 0.6, "idle": {"hz": 2.6, "amp": 0.08, "hz2": 7.3, "amp2": 0.03, "phase": 1.7},
         "jiggle": {"hz": 4.5, "zeta": 0.16, "in": {"angleX": 7, "angleY": 6, "bodyX": 4, "eyeOpen": 3}, "shear": 0.12, "stretch": 0.06, "max": 6}}

HEAD = """Edit the FIRST attached image using ONLY your built-in image_gen tool. Make ONE image.

HARD RULES (cost): Use ONLY the built-in image_gen tool. Do NOT call any external HTTP API. Do NOT use the OpenAI API key or ~/.openai_key. Do NOT write or run any python/node/curl script. Do NOT use gpt-image-2 or any API model. Opaque PNG, NO transparency.

Two images are attached. The FIRST is a 1024x1024 crop of an anime girl's face (her hair is hidden on purpose so the forehead and eyebrows are visible). The SECOND is a mask of the same size: WHITE = the only areas you may change (her eyes, eyebrows and mouth), BLACK = must stay pixel-identical to the first image.

"""
TAIL = """

KEEP: she must remain the very same girl - same face, same eye color and eye drawing style, only the expression changes. Keep exactly the same iris design as now: the same blue gradient, dark vertical pupil, the white round highlight, the same dark-brown lash line style and thickness, the same thin brown eyebrow color. Keep each eye centered where it is now. Everything outside the white mask stays pixel-identical: the exact same square framing, scale and position, face outline, skin color, nose, cheeks, ears, neck, clothes, background. Same art style, same thin brown line art, same flat colors. No shading on the face, no hair, no bangs, no text.

When finished, print done."""

NEW = {
    "doya": {
        "label": "ドヤ顔",
        "edit": """EDIT: give her a SMUG, proud, self-satisfied look ("doya-gao": she just showed off and is very pleased with herself). Cute and cheeky, not angry, not sleepy.
- Eyebrows: confident brows. Both eyebrows raised a little higher than now, the outer ends lifted up and the inner ends slightly lower (a gentle, relaxed slant - NOT a sharp angry V, not pulled together).
- Eyes: smugly narrowed. The upper eyelid line comes down and becomes flatter so it covers about the top third of each iris; the lower eyelid line rises a little and curves upward like in a smile. The eyes are still clearly open (about 60% of the normal height): the whites and the irises with pupil and highlight stay clearly visible. Looking straight at the viewer.
- Mouth: a closed, smug grin: ONE thin line, clearly curved upward at both ends (a wide shallow U shape), a little wider than her current mouth. No teeth, no opening, no tongue.
No sparkles, no sweat, no blush marks, no anger marks.""",
    },
    "cry": {
        "label": "うるうる",
        "tears": True,
        "rig": {"iris": {"wobble": 1}},      # うるうる: 黒目のゆらゆら(きらきら と同じ仕組み)
        "edit": """EDIT: make her look like she is about to cry: big watery, teary puppy eyes ("uru-uru"), sad and cute.
- Eyebrows: sad, worried brows: the inner ends (near the nose) raised high, the outer ends sloping down.
- Eyes: wide open and glistening, the same size as now or slightly taller. The upper lash line keeps its arch; the lower eyelid line is a little raised and slightly wavy, as if trembling. The whites and the irises stay clearly visible.
- Tears: ONE large round teardrop welling up at the OUTER lower corner of EACH eye, sitting on the lower eyelid line and bulging a little below it (clear pale-blue water, a small white highlight, a thin blue outline). The tears have not fallen yet: no streams down the cheeks.
- Mouth: a small closed, wobbly mouth: ONE thin slightly wavy line with both ends turned DOWN, about the same width as her current mouth. No teeth, no opening.
No blush marks, no sweat, no anger marks.""",
    },
    # あくび(F57。じゅん「あくびはスプライトを画像生成して作ったほうがいいんじゃない?」)。通常モードの仕草で出す
    "yawn": {
        "label": "あくび",
        "tears": True,
        "tearMin": 80,      # 涙の粒が小さい(うるうる の粒の 1/3 くらい)。粒と見なす広さの下限
        "edit": """EDIT: make her YAWN: a big, sleepy, cute yawn ("fuwaa~"), the peak moment of the yawn.
- Eyebrows: relaxed and slightly raised in the middle (sleepy, soft), not angry, not worried.
- Eyes: both eyes squeezed shut. Each closed eye is ONE dark curved lash line bending DOWNWARD like a gentle arc (the upper lashes pressed onto the lower lid), with her usual small lashes at the outer end. No whites, no irises visible.
- Tears: ONE small round teardrop at the OUTER corner of EACH closed eye (clear pale-blue water, a small white highlight, a thin blue outline). Small, not falling.
- Mouth: wide open in a tall rounded yawn: a tall oval / rounded-rectangle opening, clearly taller than it is wide, about 1.6 times the width of her current mouth and reaching down toward the chin. Inside: dark warm red-brown mouth interior, a soft pink tongue filling the lower part, and a thin white band of upper teeth at the top edge. Thin dark outline around the opening.
No hand, no blush marks, no sweat, no anger marks, no speech marks, no "z" letters.""",
    },
}


def _dir(args):
    return Path(args.dir) if args.dir else ROOT / "source" / "expr_new" / kf_model.NAME


def _box(model):
    """顔を切り出す正方形 [x, y, 辺](モデルの px)。顔の層の幅の 1.22 倍、横は顔の真ん中、下はあごの下へ辺の 0.17 倍"""
    f = _layer(model, "face"); side = round(f["w"] * 1.22); return round(f["x"] + f["w"] / 2 - side / 2), round(f["y"] + f["h"] + side * 0.17) - side, side


def _alpha(model, names, size=960):
    c = np.zeros((size, size), np.float32)
    for n in names:
        L = _layer(model, n); a = np.asarray(Image.open(MODEL / L["file"]).convert("RGBA").resize((L["w"], L["h"])).getchannel("A"), np.float32) / 255
        c[L["y"]:L["y"] + L["h"], L["x"]:L["x"] + L["w"]] = np.maximum(c[L["y"]:L["y"] + L["h"], L["x"]:L["x"] + L["w"]], a)
    return c


def _zones(model, tears=False):
    """変えてよい所(960 の座標): 目と眉のまわり / 口のまわり。tears = 目の下(涙の粒)も"""
    face = _alpha(model, ["face"]) > 0.5
    eye = ndi.binary_dilation(_alpha(model, EYE_LAYERS) > 0.1, iterations=14); brow = ndi.binary_dilation(_alpha(model, ["eyebrow"]) > 0.1, iterations=12)
    for d in (4, 8, 12): brow |= np.roll(brow, -d, axis=0)      # 眉は上へ動く
    if tears: eye |= np.roll(eye, 14, axis=0)
    m = _layer(model, "mouth_close"); yy, xx = np.mgrid[0:960, 0:960]
    mouth = ((xx - (m["x"] + m["w"] / 2)) / (m["w"] * 0.8)) ** 2 + ((yy - (m["y"] + m["h"] / 2)) / (m["h"] * 1.3)) ** 2 <= 1
    return (eye | brow) & face, mouth & face, face


def _crop(a, box, order=0):
    """960 の絵 a の箱 box を、生成の大きさ GEN に"""
    x, y, s = box; im = Image.fromarray((a[y:y + s, x:x + s] * 255).astype(np.uint8)); return im.resize((GEN, GEN), Image.NEAREST if order == 0 else Image.LANCZOS)


def prep(args):
    import kf_cdp
    from kf_cdp import Page
    model, rig = _cfg(); D = _dir(args); D.mkdir(parents=True, exist_ok=True); box = _box(model)
    hide = "for(const L of p.layers)if(" + "||".join(f"L.cfg.role==='{r}'" for r in HAIR_ROLES) + ")L.meta.opacity=0;"

    async def shots():
        async with Page() as pg:
            await pg.puppet("xn"); await pg.pose("xn", {}, pre=hide)
            (await pg.shot_view("xn", [box[0], box[1], box[2], box[2]], scale=GEN / box[2], bg=(1, 1, 1, 1))).convert("RGB").resize((GEN, GEN), Image.LANCZOS).save(D / "base.png")
    if not (D / "base.png").exists(): kf_cdp.run(shots())      # 顔の絵は、最初の 1 回だけ作る(生成に渡した絵を、後から変えない)
    for n in args.exprs:
        eye, mouth, _ = _zones(model, NEW[n].get("tears", False))
        _crop((eye | mouth).astype(np.float32), box).save(D / f"mask_{n}.png"); (D / f"prompt_{n}.txt").write_text(HEAD + NEW[n]["edit"] + TAIL)
    print(f"書いた: {D}/(base.png・mask_・prompt_ × {args.exprs})。次 = gen <表情…>")
    return 0


def _codex(D, key, images, out):
    """prompt_<key>.txt と images を渡して 1 枚生成し、D/out に置く。有料の道に落ちた疑い・回収できない時は False"""
    ext = Path.home() / ".claude/skills/codex-image/extract_codex_image.py"; since = int(time.time()); log = D / f"codex_{key}.log"; tmp = D / f"_gen_{key}"; tmp.mkdir(exist_ok=True)
    with open(D / f"prompt_{key}.txt") as fin, open(log, "w") as fout:
        subprocess.run(["codex", "exec", "-s", "read-only", "--skip-git-repo-check"] + [x for f in images for x in ("-i", str(D / f))], stdin=fin, stdout=fout, stderr=subprocess.STDOUT, cwd=D)
    paid = [l for l in log.read_text(errors="replace").splitlines() if re.search(r"api\.openai\.com|openai_key|curl", l) and "HARD RULES" not in l]
    subprocess.run([sys.executable, str(ext), str(tmp), "--since", str(since)], capture_output=True)
    got = sorted(tmp.glob("codex_img_*.png"))
    if paid or not got: print(f"{key}: 外れ(有料の道の疑い {len(paid)} 行・回収 {len(got)} 枚)。{log.name} を見る"); return False
    got[0].replace(D / out); log.unlink()
    for f in tmp.iterdir(): f.unlink()
    tmp.rmdir(); print(f"{key}: {out}({Image.open(D / out).size})"); return True


def gen(args):
    D = _dir(args); return 0 if all([_codex(D, e, ["base.png", f"mask_{e}.png"], f"face_{e}.png") for e in args.exprs]) else 1


DRY = """Edit the FIRST attached image using ONLY your built-in image_gen tool. Make ONE image.

HARD RULES (cost): Use ONLY the built-in image_gen tool. Do NOT call any external HTTP API. Do NOT use the OpenAI API key or ~/.openai_key. Do NOT write or run any python/node/curl script. Do NOT use gpt-image-2 or any API model. Opaque PNG, NO transparency.

Two images are attached. The FIRST is a crop of an anime girl's teary face (her hair is hidden on purpose) with one round teardrop at the outer lower corner of each eye. The SECOND is a mask of the same framing: WHITE = the only areas you may change (the two teardrops), BLACK = must stay pixel-identical to the first image.

EDIT: remove both teardrops completely and redraw what was behind them: the lower eyelid line, the corner of the eye and the skin, in the same style. Nothing else changes: the eyes, irises, eyebrows, mouth and everything outside the white mask stay pixel-identical, the exact same square framing, scale and position. No tears anywhere, no text.

When finished, print done."""
SPRITE = """Create ONE image using ONLY your built-in image_gen tool (image edit of the attached image).

HARD RULES (cost): Use ONLY the built-in image_gen tool. Do NOT call any external HTTP API. Do NOT use the OpenAI API key or ~/.openai_key. Do NOT write or run any python/node/curl script. Do NOT use gpt-image-2 or any API model.

The attached image is a crop of an anime girl's teary face with one round teardrop at the outer lower corner of each eye.

TASK: produce a rig part for a Live2D-style puppet: a PNG of the same size and framing with a TRANSPARENT background that contains ONLY the two teardrops. Each teardrop must be a COMPLETE closed drop (also the part that overlaps the eye), with its pale-blue water, small white highlight and thin blue outline, at EXACTLY the same pixel position, size and shape as in the attached image - if the output is laid over the input, the drops must coincide. Everything else (face, eyes, skin, lines, clothes, background) must be fully transparent. This is a tracing/segmentation job, not a redesign. No text, no borders.

When finished, print done."""


def _tear_blobs(D, name):
    """face_<名前>.png の涙の粒(薄い水色のかたまり。黒目の光は鮮やかな水色か白なので入らない)。生成の大きさの絵で返す"""
    A = np.asarray(Image.open(D / f"face_{name}.png").convert("RGB").resize((GEN, GEN), Image.LANCZOS), np.float32) / 255
    mx = A.max(2); sat = (mx - A.min(2)) / np.maximum(mx, 1e-6); t = (A[..., 2] - A[..., 0] > 0.12) & (sat < 0.4) & (_lum(A) > 0.6)
    lab, n = ndi.label(t); sz = ndi.sum(t, lab, range(1, n + 1)) if n else []
    return ndi.binary_fill_holes(ndi.binary_dilation(np.isin(lab, [i + 1 for i in range(n) if sz[i] > NEW.get(name, {}).get("tearMin", 300)]), iterations=3))


def tears(args):
    D = _dir(args); bad = 0
    for e in args.exprs:
        if not NEW[e].get("tears"): print(f"{e}: 涙の粒の無い表情"); continue
        t = _tear_blobs(D, e); n = ndi.label(t)[1]
        if n != 2: bad += 1; print(f"{e}: 涙の粒が {n} 個(2 個のはず。face_{e}.png を見る)"); continue
        Image.fromarray((ndi.binary_dilation(t, iterations=12) * 255).astype(np.uint8)).save(D / f"mask_{e}_dry.png")
        (D / f"prompt_{e}_dry.txt").write_text(DRY); (D / f"prompt_{e}_tears.txt").write_text(SPRITE)
        Image.open(D / f"face_{e}.png").convert("RGB").resize((GEN, GEN), Image.LANCZOS).save(D / f"wet_{e}.png")
        ok = _codex(D, f"{e}_dry", [f"wet_{e}.png", f"mask_{e}_dry.png"], f"face_{e}_dry.png") and _codex(D, f"{e}_tears", [f"wet_{e}.png"], f"tears_{e}.png")
        bad += not ok
    return 1 if bad else 0


def _lum(a):
    return 0.299 * a[..., 0] + 0.587 * a[..., 1] + 0.114 * a[..., 2]


def _align(D, file, keep):
    """生成の顔の絵 file を base.png に合わせる(倍率と位置)。変えていない所(keep。生成の大きさの絵)の線の重なりが最大になる所。返り: 合わせた絵(0〜1)と数字"""
    B = np.asarray(Image.open(D / "base.png").convert("RGB"), np.float32) / 255; G = np.asarray(Image.open(D / file).convert("RGB").resize((GEN, GEN), Image.LANCZOS), np.float32) / 255
    k = 2; edge = lambda a: ndi.gaussian_gradient_magnitude(_lum(a)[::k, ::k], 1.5); eb = edge(B) * keep[::k, ::k]; eg = edge(G)[..., None]; nb = np.sqrt((eb * eb).sum()) + 1e-9

    def cost(p):
        if not 0.9 < p[0] < 1.1: return 1e9
        m = _warp(eg, p[0], p[1], p[2], eb.shape)[..., 0] * keep[::k, ::k]; return -float((m * eb).sum() / (np.sqrt((m * m).sum()) * nb + 1e-9))
    best = (1e9, None)
    for ds in (0.97, 1.0, 1.03):
        for dy in range(-12, 13, 4):
            for dx in range(-12, 13, 4):
                p = np.array([ds, dx - (ds - 1) * eb.shape[1] / 2, dy - (ds - 1) * eb.shape[0] / 2]); c = cost(p)
                if c < best[0]: best = (c, p)
    x0 = best[1]; r = minimize(cost, x0, method="Nelder-Mead", options={"initial_simplex": np.vstack([x0] + [x0 + e for e in np.diag([0.01, 2, 2])]), "xatol": 0.05, "fatol": 1e-5, "maxiter": 400})
    s, tx, ty = r.x[0], r.x[1] * k, r.x[2] * k; A = np.clip(_warp(G, s, tx, ty, B.shape[:2]), 0, 1)
    skin = keep & (np.abs(B - np.median(B[keep], axis=0)).max(-1) < 0.06)      # 色味: 変えていない肌の所の差(真ん中の値)を足す
    A = np.clip(A + np.median((B - A)[skin], axis=0), 0, 1)
    return A, B, {"scale": round(float(s), 4), "shift": [round(float(tx), 1), round(float(ty), 1)], "score": round(-float(r.fun), 3), "skin_err": round(float(np.abs(B - A)[skin].mean() * 255), 2)}


def _to_model(A, box, region):
    """合わせた絵 A(生成の大きさ。RGB)から、region(生成の大きさの絵。0〜1 の濃さ)の所を、Z 倍の絵と箱(モデルの px)にする。A が RGBA なら、その濃さも掛ける"""
    kk = GEN / box[2]; ys, xs = np.nonzero(region > 0.02)
    x0, y0, x1, y1 = int(box[0] + xs.min() / kk) - 1, int(box[1] + ys.min() / kk) - 1, int(box[0] + xs.max() / kk) + 2, int(box[1] + ys.max() / kk) + 2
    Y, X = np.mgrid[0:(y1 - y0) * Z, 0:(x1 - x0) * Z].astype(float); cy = (y0 + (Y + 0.5) / Z - box[1]) * kk - 0.5; cx = (x0 + (X + 0.5) / Z - box[0]) * kk - 0.5
    samp = lambda m, mode="nearest": ndi.map_coordinates(m, [cy, cx], order=1, mode=mode)
    al = samp(region.astype(float), "constant")
    if A.shape[2] == 4:      # 濃さつきの絵は、濃さを掛けた色で混ぜてから戻す(縁に透明な所の色が混ざらない)
        a4 = samp(A[..., 3], "constant"); rgb = np.dstack([samp(A[..., c] * A[..., 3]) for c in range(3)]) / np.maximum(a4, 1e-4)[..., None]; al = al * a4
    else: rgb = np.dstack([samp(A[..., c]) for c in range(3)])
    return (np.clip(np.dstack([rgb, al]), 0, 1) * 255 + 0.5).astype(np.uint8), (x0, y0, x1 - x0, y1 - y0)


def _g(m, box):
    """960 の絵(範囲)を、生成の大きさの絵に"""
    return np.asarray(_crop(np.asarray(m, np.float32), box, 1), np.float32) / 255


def _lines(A, zone):
    """細い線と、濃い線(まつ毛)。生成の大きさの絵"""
    lum = _lum(A); gb = A[..., 1] - A[..., 2]; w = 11      # 細い線だけ(両側より暗い / 両側より黄色い)。額の髪の影の縁(段差)は拾わない
    line = ((ndi.grey_closing(lum, size=w) - lum > 0.04) | (gb - ndi.grey_opening(gb, size=w) > 0.05)) & zone
    return line, (lum < 0.43) & zone


def _brow(A, zone, split, kk):
    """眉の線だけ(測る道具 kf_expr.py と、部品の位置合わせ kf_exprparts.py 用の手本)。細い線のうち、太いまつ毛から離れた(モデルの 9px より遠い。
    まぶたの線・まつ毛の先はそれより近い)、まつ毛の上の端より上の、いちばん横に長い物を片側ずつ。下にぶら下がる切れ端(額の髪の影の先)は、列ごとに上の線の太さだけ残して落とす"""
    line, dark = _lines(A, zone); thick = dark & (ndi.uniform_filter(dark.astype(float), 9) > 0.5); out = np.zeros(zone.shape, bool)
    cand = line & ~dark & (ndi.distance_transform_edt(~thick) > 9 * kk); lab, n = ndi.label(ndi.binary_dilation(cand, iterations=2)); objs = ndi.find_objects(lab)
    for lo, hi in ((0, split), (split, zone.shape[1])):
        ys = np.nonzero(thick[:, lo:hi].any(1))[0]; best = (0, None)
        if not len(ys): continue
        for k in range(1, n + 1):
            sy, sx = objs[k - 1]
            if not lo <= (sx.start + sx.stop) / 2 < hi or ndi.center_of_mass(lab == k)[0] > ys.min(): continue
            if sx.stop - sx.start > best[0]: best = (sx.stop - sx.start, k)
        if not best[1]: continue
        m = (lab == best[1]) & cand; cols = np.nonzero(m.any(0))[0]; top = np.array([np.argmax(m[:, x]) for x in cols]); th = np.array([m[:, x].sum() for x in cols]); T = max(3, int(2 * np.median(th)))
        for x, y0 in zip(cols, top): out[y0:y0 + T, x] = m[y0:y0 + T, x]
    return out


def _put(model, rig, name, rgba, b, like, flags):
    Image.fromarray(rgba, "RGBA").save(MODEL / "layers" / f"{name}.png")
    ent = {"name": name, "file": f"layers/{name}.png", "x": b[0], "y": b[1], "w": b[2], "h": b[3], "visible": True, "opacity": 1.0}
    lay = model["layers"]; old = next((i for i, l in enumerate(lay) if l["name"] == name), None)
    if old is not None: lay[old] = ent
    else: lay.insert(next(i for i, l in enumerate(lay) if l["name"] == like) + 1, ent)
    for f in ("keyforms.src.json", "cubism.json"): _insert_part(MODEL / f, name, like)
    rig["layers"][name] = flags


def _drops(model, rig, name):
    """涙の粒の層 name の、粒ごとの [真ん中 x, y, 半径 横, 縦](モデルの px。画面の左から)を測って、rig.json の drops に書く"""
    L = _layer(model, name); a = np.asarray(Image.open(MODEL / L["file"]).convert("RGBA"))[..., 3] > 128; z = a.shape[1] / L["w"]; lab, n = ndi.label(a)
    piv = sorted([round(L["x"] + (o[1].start + o[1].stop) / 2 / z, 1), round(L["y"] + (o[0].start + o[0].stop) / 2 / z, 1), round((o[1].stop - o[1].start) / 2 / z, 1), round((o[0].stop - o[0].start) / 2 / z, 1)] for o in ndi.find_objects(lab))
    rig.setdefault("drops", {})[name] = {"pivots": piv, **json.loads(json.dumps(DROPS))}
    rig["_dropsDoc"] = ("drops: しずく(涙の粒)のプルプル(F48。じゅん「涙もなんかもっといい感じにプルプルしたりできる?」→ 比べ動画 choice_tears から「B ぷるん」)。tools/kf_exprnew.py が書く(値は道具の DROPS)。"
                        "<層> = { pivots = 粒ごとの [真ん中 x, y, 半径 横, 縦](px)、anchor = 付け根(真ん中から上へ 半径 × anchor。ここを止めて伸び縮み)、"
                        "idle { hz, amp, hz2, amp2, phase } = ふだんのふるえ(横 1 + w・縦 1 − w)、jiggle { hz, zeta, in, shear, stretch, max } = 首・体・まばたきの値をばねが追い、遅れの横で粒の下を流し・縦で伸び縮み、"
                        "drip { every, offset, grow, fall, drop, swell } = ふくらんで落ちてまた湧く(今は入れていない。比べ動画の C) }。無ければ動かない")
    return piv


def drops(args):
    model, rig = _cfg(); bad = 0
    for n in args.exprs:
        if not NEW[n].get("tears"): print(f"{n}: 涙の粒の無い表情"); continue
        piv = _drops(model, rig, f"{n}_tears"); bad += len(piv) != 2; print(f"{n}_tears: 粒 {len(piv)} 個 {piv}")
    _dump(MODEL / "rig.json", rig, 1); print("書いた: rig.json(drops)")
    return 1 if bad else 0


def _fit_sprite(S, T):
    """涙の粒の絵 S(RGBA 0〜1)を、顔の絵の涙の所 T に合わせる(倍率と位置。ぼかした濃さの重なりが最大)。返り: 合わせた絵と数字"""
    k = 2; tb = ndi.gaussian_filter(T[::k, ::k].astype(float), 2); nb = np.sqrt((tb * tb).sum()) + 1e-9; sa = S[::k, ::k, 3:4]

    def cost(p):
        if not 0.85 < p[0] < 1.15: return 1e9
        m = ndi.gaussian_filter(_warp(sa, p[0], p[1], p[2], tb.shape)[..., 0], 2); return -float((m * tb).sum() / (np.sqrt((m * m).sum()) * nb + 1e-9))
    best = (1e9, None)
    for ds in (0.94, 1.0, 1.06):
        for dy in range(-24, 25, 6):
            for dx in range(-24, 25, 6):
                p = np.array([ds, dx - (ds - 1) * tb.shape[1] / 2, dy - (ds - 1) * tb.shape[0] / 2]); c = cost(p)
                if c < best[0]: best = (c, p)
    x0 = best[1]; r = minimize(cost, x0, method="Nelder-Mead", options={"initial_simplex": np.vstack([x0] + [x0 + e for e in np.diag([0.01, 2, 2])]), "xatol": 0.05, "fatol": 1e-5, "maxiter": 400})
    return (r.x[0], r.x[1] * k, r.x[2] * k), round(-float(r.fun), 3)


def add(args):
    model, rig = _cfg(); D = _dir(args); box = _box(model); bad = 0; kk = GEN / box[2]; split = round((rig["eyes"]["sideSplitX"] - box[0]) * kk)
    for n in args.exprs:
        N = NEW[n]; wet = N.get("tears", False); eye, mouth, face = _zones(model, wet); ge = _g(eye, box) > 0.5; gm = _g(mouth, box) > 0.5
        keep = _g(face & ~ndi.binary_dilation(eye | mouth, iterations=6), box) > 0.5
        A, B, tf = _align(D, f"face_{n}_dry.png" if wet else f"face_{n}.png", keep); layers = {}
        # 目と眉の 1 枚絵: 目と眉のまわりを、縁をぼかした不透明な当て布として
        layers[f"m_eyes_{n}"] = (_to_model(A, box, np.clip(ndi.gaussian_filter(ge.astype(float), 1.5 * kk) * 2 - 0.5, 0, 1)), LIKE["eyes"], {"role": "feature"})
        br = _brow(A, ge, split, kk)
        nb = ndi.label(ndi.binary_dilation(br, iterations=3))[1]
        if nb != 2: bad += 1; print(f"{n}: 眉の線が 2 本拾えない(拾えたのは {nb} 本。顔の絵を見る)"); continue
        layers[f"m_brow_{n}"] = (_to_model(A, box, ndi.gaussian_filter(ndi.binary_dilation(br, iterations=2).astype(float), 1)), f"m_eyes_{n}", {"role": "feature"})
        # 口の線: まわりの肌より暗い細い線(その表情の閉じ口。目の絵を持つ表情は、口も絵で出る)
        lum = _lum(A); ml = np.clip((ndi.grey_closing(lum, size=11) - lum - 0.02) / 0.06, 0, 1) * gm; lab, k = ndi.label(ml > 0.3)
        if k: ml *= ndi.binary_dilation(np.isin(lab, np.nonzero(ndi.sum(ml > 0.3, lab, range(1, k + 1)) > 20)[0] + 1), iterations=2)
        if not (ml > 0.3).any(): bad += 1; print(f"{n}: 口の線が拾えない(顔の絵を見る)"); continue
        layers[f"m_mouth_{n}"] = (_to_model(A, box, ml), LIKE["mouth"], {"role": "mouth"})
        show = [f"m_eyes_{n}", f"m_brow_{n}", f"m_mouth_{n}"]; dshow = []
        if wet:      # 涙の粒: 透明な絵を、涙のある顔の絵の涙の所に合わせ、その顔の絵の位置合わせで下敷きへ
            Aw, _, tfw = _align(D, f"face_{n}.png", keep); S = np.asarray(Image.open(D / f"tears_{n}.png").convert("RGBA").resize((GEN, GEN), Image.LANCZOS), np.float32) / 255
            (s2, x2, y2), sc = _fit_sprite(S, _tear_blobs(D, n)); s1, (x1, y1) = tfw["scale"], tfw["shift"]
            W = np.clip(_warp(S, s1 * s2, s1 * x2 + x1, s1 * y2 + y1, S.shape[:2]), 0, 1); W[W[..., 3] < 0.03] = 0
            lab, k = ndi.label(W[..., 3] > 0.1); big = np.isin(lab, np.nonzero(ndi.sum(W[..., 3] > 0.1, lab, range(1, k + 1)) > 300)[0] + 1) if k else np.zeros(lab.shape, bool)
            if ndi.label(big)[1] != 2: bad += 1; print(f"{n}: 涙の粒の絵のかたまりが {ndi.label(big)[1]} 個(2 個のはず。tears_{n}.png を見る)"); continue
            layers[f"{n}_tears"] = (_to_model(W, box, ndi.binary_dilation(big, iterations=2).astype(float)), f"m_brow_{n}", {"role": "feature"}); show.append(f"{n}_tears"); dshow.append(f"{n}_tears")
            tf["tears"] = {"scale": round(float(s2), 4), "shift": [round(float(x2), 1), round(float(y2), 1)], "score": sc}
        for name, ((rgba, b), like, flags) in layers.items(): _put(model, rig, name, rgba, b, like, flags)
        if wet: _drops(model, rig, f"{n}_tears")
        e = rig["expressions"].setdefault(n, {}); e.update({"label": N["label"], "show": show, "hide": list(HIDE)}); e.setdefault("params", {}); e["deform"] = {"show": dshow, "hide": []}; e.update(N.get("rig", {}))
        co = rig.get("visemes", {}).get("closedOnly")      # 表情の閉じ口: 喋っている間は消える(開いた口に、口の線が重ならない)
        if co is not None and f"m_mouth_{n}" not in co: co.append(f"m_mouth_{n}")
        line = rig.get("exprClosed", {}).get("m_eyes_closed", {}).get("line", "m_eyes_closed")
        rig["exprBlink"]["exprs"][n] = {"hide": [f"m_eyes_{n}", f"m_brow_{n}"], "show": [line]}
        rig.setdefault("exprNew", {})[n] = {"sheet": f"source/expr_new/{D.name}/face_{n}.png", "fit": tf}
        print(f"{n}: 位置合わせ 倍率 {tf['scale']}・ずれ {tf['shift']}・線の重なり {tf['score']}・肌の色の差 {tf['skin_err']} / 255" + (f"・涙の粒の重なり {tf['tears']['score']}" if wet else "") + f" → {list(layers)}")
    rig["_exprNewDoc"] = ("exprNew: 後から足した表情の出どころ(tools/kf_exprnew.py add が書く)。sheet = 画像生成した顔の絵(ふつうの顔を下敷きに、目・眉・口だけ変えた 1 枚)、"
                          "fit = その絵を下敷きに合わせた位置合わせ(scale・shift = 生成の絵の倍率とずれ、score = 変えていない所の線の重なり 0〜1、skin_err = 変えていない肌の色の差 / 255、tears = 涙の粒の絵の合わせ)。"
                          "目と眉の 1 枚絵 m_eyes_<表情>・眉の線 m_brow_<表情> は画面に出さない手本(kf_expr.py が測る・kf_exprparts.py が下敷きにする)。口の線 m_mouth_<表情>(その表情の閉じ口。visemes.closedOnly)と <表情>_tears(涙の粒)は画面に出す")
    txt = (MODEL / "model.json").read_text(); _dump(MODEL / "model.json", model, 1 if txt.startswith("{\n \"") else 2); _dump(MODEL / "rig.json", rig, 1)
    print("書いた: 層・model.json・keyforms.src.json・cubism.json・rig.json(expressions・exprBlink・exprNew)。次 = kf_expr.py measure → apply --only → morph --write → kf_exprparts.py prep")
    return 1 if bad else 0


def tearlayer(args):
    """涙の粒だけを部品にする(目・眉・口の 1 枚絵は作らない)。あくび(F57)用: 目と口は今ある部品を動かして作り、粒だけを足す。
    層 <表情>_tears と、粒を出すだけの表情 <表情>(NEW の "like" の表情の値を借りる。既定は half = 眠そうな目)を書く"""
    model, rig = _cfg(); D = _dir(args); box = _box(model); bad = 0
    for n in args.exprs:
        N = NEW[n]; eye, mouth, face = _zones(model, True)
        keep = _g(face & ~ndi.binary_dilation(eye | mouth, iterations=6), box) > 0.5
        Aw, _, tfw = _align(D, f"face_{n}.png", keep); S = np.asarray(Image.open(D / f"tears_{n}.png").convert("RGBA").resize((GEN, GEN), Image.LANCZOS), np.float32) / 255
        (s2, x2, y2), sc = _fit_sprite(S, _tear_blobs(D, n)); s1, (x1, y1) = tfw["scale"], tfw["shift"]
        W = np.clip(_warp(S, s1 * s2, s1 * x2 + x1, s1 * y2 + y1, S.shape[:2]), 0, 1); W[W[..., 3] < 0.03] = 0
        lab, k = ndi.label(W[..., 3] > 0.1); mn = N.get("tearMin", 300)
        big = np.isin(lab, np.nonzero(ndi.sum(W[..., 3] > 0.1, lab, range(1, k + 1)) > mn)[0] + 1) if k else np.zeros(lab.shape, bool)
        if ndi.label(big)[1] != 2: bad += 1; print(f"{n}: 涙の粒の絵のかたまりが {ndi.label(big)[1]} 個(2 個のはず。tears_{n}.png を見る)"); continue
        rgba, b = _to_model(W, box, ndi.binary_dilation(big, iterations=2).astype(float))
        _put(model, rig, f"{n}_tears", rgba, b, "cry_tears", {"role": "feature"}); _drops(model, rig, f"{n}_tears")
        like = rig["expressions"].get(N.get("like", "half"), {})
        e = rig["expressions"].setdefault(n, {}); e.update({"label": N["label"], "show": [f"{n}_tears"], "hide": []}); e["params"] = dict(like.get("params", {})); e["deform"] = {"show": [f"{n}_tears"], "hide": []}
        tf = dict(tfw); tf["tears"] = {"scale": round(float(s2), 4), "shift": [round(float(x2), 1), round(float(y2), 1)], "score": sc}
        rig.setdefault("exprNew", {})[n] = {"sheet": f"source/expr_new/{D.name}/face_{n}.png", "fit": tf, "tearsOnly": True}
        print(f"{n}: 位置合わせ 倍率 {tf['scale']}・ずれ {tf['shift']}・線の重なり {tf['score']}・涙の粒の重なり {sc} → {n}_tears(粒の箱 {b})")
    txt = (MODEL / "model.json").read_text(); _dump(MODEL / "model.json", model, 1 if txt.startswith("{\n \"") else 2); _dump(MODEL / "rig.json", rig, 1)
    return 1 if bad else 0


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("cmd", choices=["prep", "gen", "tears", "add", "drops", "tearlayer"]); ap.add_argument("exprs", nargs="+", choices=list(NEW)); ap.add_argument("--dir")
    args = ap.parse_args(); return {"prep": prep, "gen": gen, "tears": tears, "add": add, "drops": drops, "tearlayer": tearlayer}[args.cmd](args)


if __name__ == "__main__":
    sys.exit(main())
