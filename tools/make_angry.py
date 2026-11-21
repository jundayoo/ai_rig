"""ai4 の怒った顔(目と、前髪の上に見える眉)を Codex(サブスクの image_gen)で描き足して、レイヤーにする。
mesh の angry は半目で「眠そうなジト目」に見えた(眉が前髪に隠れる)ので、怒った目と眉を描き直す(じゅん 2026-11-20)。

  make_angry.py prep   # Codex に渡すマスクと頼み方を source/expr960/ に書く(顔の絵は make_expr.py の base.png = 前髪なし 1024)
  (tools/run_expr_codex.sh eyes_angry で results/eyes_angry.png を作る。-i は顔の絵とマスクの 2 枚)
  make_angry.py add    # results/eyes_angry.png から m_eyes_angry(目)と m_brow_angry(眉・前髪の上)を作って ai4 に足す
"""
import json
import sys
from pathlib import Path
import kf_model
import numpy as np
from PIL import Image
from scipy import ndimage as ndi

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "source/expr960"
MODEL = kf_model.DIR
BOX = (318, 150, 648, 480)        # make_expr.py と同じ(960 の中の顔の切り出し)
GEN = 1024
NAME = "eyes_angry"
EYES = ["eyewhite", "irides", "eyelash", "eye_close-r", "eye_close-l"]
BASE_NAMES = ["back hair", "topwear", "neck", "ears", "face", "eyewhite", "irides", "eyelash", "eyebrow", "nose", "mouth_close"]

PROMPT = """Edit the attached image using ONLY your built-in image_gen tool.

HARD RULES (cost): Use ONLY the built-in image_gen tool. Do NOT call any external HTTP API. Do NOT use the OpenAI API key or ~/.openai_key. Do NOT write or run any python/node/curl script. Do NOT use gpt-image-2 or any API model. Opaque PNG, NO transparency.

Two images are attached. The FIRST is a 1024x1024 crop of an anime girl's face (her front bangs are hidden on purpose so the forehead and eyebrows are visible). The SECOND is a mask of the same size: WHITE = the only area you may change (her eyes and eyebrows), BLACK = must stay pixel-identical to the first image.

EDIT: make her clearly ANGRY at a glance - a cute, pouty anime-heroine glare (annoyed and fierce, not scary).
- Eyebrows: redraw both eyebrows as bolder, clearly visible angry brows: the inner ends (near the nose) pulled DOWN and toward each other, the outer ends raised, a sharp slanted V. Same brown color as her current eyebrows, a bit thicker.
- Eyes: glaring angry eyes. The upper eyelid line is lowered and slants DOWN toward the nose so it covers the top of the iris a little, and the outer corners tilt UP, so the eyes look sharp. The whites and the irises must stay clearly visible: NOT half-closed, NOT sleepy, NOT squinting shut. Keep exactly the same iris design as now: the same blue gradient, dark vertical pupil, the white round highlight, the same dark-brown lash line style and thickness. Keep each eye centered where it is now and about the same size.

KEEP: she must remain the very same girl - same face, same eye color and eye drawing style, only the expression changes. Everything outside the white mask stays pixel-identical: the exact same square framing, scale and position, face outline, skin color, nose, mouth, cheeks, ears, hair, hoodie, background. Same art style, same thin brown line art, same colors. No anger marks, no veins, no tears, no sweat, no shading on the face, no bangs, no text.

When finished, print done."""


def model_layers():
    m = json.loads((MODEL / "model.json").read_text())
    out = {}
    for l in m["layers"]:
        c = np.zeros((960, 960, 4), np.float32)
        a = np.asarray(Image.open(MODEL / l["file"]).convert("RGBA"), np.float32) / 255
        c[l["y"]:l["y"] + l["h"], l["x"]:l["x"] + l["w"]] = a
        out[l["name"]] = c
    return out


def composite(L, names):
    c = np.zeros((960, 960, 3), np.float32)
    al = np.zeros((960, 960, 1), np.float32)
    for n in names:
        a = L[n][..., 3:]
        c = L[n][..., :3] * a + c * (1 - a)
        al = a + al * (1 - a)
    return c, al[..., 0]


def zones(L):
    """目の範囲(目のレイヤーを 14px 広げた)と眉の範囲(眉を広げて上へ伸ばした)。960 の座標"""
    face = L["face"][..., 3] > 0.5
    eye = np.zeros((960, 960), bool)
    for n in EYES:
        eye |= L[n][..., 3] > 0.1
    eye = ndi.binary_dilation(eye, iterations=14)
    brow = ndi.binary_dilation(L["eyebrow"][..., 3] > 0.1, iterations=12)
    brow |= np.roll(brow, -8, axis=0)
    return eye, brow, face


def prep():
    L = model_layers()
    eye, brow, face = zones(L)
    m = (eye | brow) & ndi.binary_dilation(face, iterations=4)
    x0, y0, x1, y1 = BOX
    Image.fromarray((m[y0:y1, x0:x1] * 255).astype(np.uint8)).resize((GEN, GEN), Image.NEAREST).save(OUT / f"mask_{NAME}.png")
    (OUT / f"prompt_{NAME}.txt").write_text(PROMPT)
    print("->", OUT / f"mask_{NAME}.png", OUT / f"prompt_{NAME}.txt")


def load_result(base_crop, keep):
    """Codex の絵を切り出しの大きさに戻し、上下左右のずれと色味を元に合わせる(make_expr.py と同じ)"""
    x0, y0, x1, y1 = BOX
    w, h = x1 - x0, y1 - y0
    im = Image.open(OUT / "results" / f"{NAME}.png").convert("RGB")
    g = np.asarray(im.resize((w, h), Image.LANCZOS), np.float32) / 255
    lb, lg = base_crop.mean(-1), g.mean(-1)
    best = (9.0, 0, 0)
    for dy in range(-6, 7):
        for dx in range(-6, 7):
            e = float(np.abs(lb - np.roll(lg, (dy, dx), axis=(0, 1)))[keep].mean())
            if e < best[0]:
                best = (e, dx, dy)
    g = np.roll(g, (best[2], best[1]), axis=(0, 1))
    g = (g + np.median((base_crop - g)[keep], axis=0)).clip(0, 1)
    print(f"ずれ dx={best[1]} dy={best[2]} 誤差 {best[0] * 255:.1f}")
    return g, (best[1], best[2])


def brow_mask(shift):
    """描いた絵の大きさのまま眉の線を探す: 茶色(肌より暗く、まつげの黒より明るい)の太い線。
    細い二重の線とまつげのかけらは opening で落とし、残った太い所から元の茶色の範囲へ広げ直す。目の高さより上の大きな 2 本だけ"""
    im = np.asarray(Image.open(OUT / "results" / f"{NAME}.png").convert("RGB"), np.float32)
    n = im.shape[0]
    R, B, lum = im[..., 0], im[..., 2], im.mean(-1)
    cand = (lum > 50) & (lum < 175) & (R - B > 35) & (R < 215)
    cand[: int(n * 0.24)] = False
    cand[int(n * 0.48):] = False
    cand[:, : int(n * 0.17)] = False                  # 横の髪の毛は除く
    cand[:, int(n * 0.83):] = False
    r = max(1, round(n / 400))
    core = ndi.binary_opening(cand, structure=np.ones((2 * r + 1, 2 * r + 1)))
    lab, k = ndi.label(core)
    sizes = ndi.sum(core, lab, range(1, k + 1))
    core = np.isin(lab, 1 + np.argsort(sizes)[-2:])
    m = ndi.binary_propagation(core, mask=ndi.binary_dilation(cand, iterations=1)) & ndi.binary_dilation(core, iterations=3 * r)
    x0, y0, x1, y1 = BOX
    small = np.asarray(Image.fromarray((m * 255).astype(np.uint8)).resize((x1 - x0, y1 - y0), Image.LANCZOS), np.float32) / 255
    small = np.roll(small, (shift[1], shift[0]), axis=(0, 1))
    full = np.zeros((960, 960), np.float32)
    full[y0:y1, x0:x1] = small
    return full


def add():
    L = model_layers()
    eye, brow, face = zones(L)
    x0, y0, x1, y1 = BOX
    base_rgb, _ = composite(L, BASE_NAMES)
    feat = np.zeros((960, 960), bool)
    for n in ("eyewhite", "irides", "eyelash", "eyebrow", "mouth_close", "nose"):
        feat |= L[n][..., 3] > 0.1
    keep = face & ~ndi.binary_dilation(feat, iterations=20)
    g, shift = load_result(base_rgb[y0:y1, x0:x1], keep[y0:y1, x0:x1])
    full = np.zeros((960, 960, 3), np.float32)
    full[y0:y1, x0:x1] = g
    lum = full.mean(-1)
    skin = float(np.median(full[keep].mean(-1)))

    # 眉: 描いた太い茶色の線だけ(前髪の上に乗せるので、線の外は透明)。濃さは肌からの暗さ
    bm = brow_mask(shift)
    browA = np.clip(bm * 1.4, 0, 1) * np.clip((skin - 0.03 - lum) / 0.15, 0, 1)
    eye = (eye | brow) & ~(bm > 0.3)              # 眉の範囲の残り(二重の線・まつげ)は目の方へ

    # 目: 元の目を隠すので、変わった所を埋めて不透明に(make_expr.py の目と同じ)
    clean, _ = composite(L, [n for n in BASE_NAMES if n not in EYES + ["eyebrow"]])
    d = np.abs(full - clean).max(-1)
    ink = eye & face & (d > 0.07)
    ink = ndi.binary_opening(ink, iterations=1) | (eye & face & (d > 0.2))
    ink = ndi.binary_fill_holes(ink)
    lab, k = ndi.label(ink)
    if k:
        sizes = ndi.sum(ink, lab, range(1, k + 1))
        ink = np.isin(lab, 1 + np.argsort(sizes)[-2:])     # 左右の目の 2 つだけ
    eyeA = np.maximum(np.clip((d - 0.07) / 0.12, 0, 1), np.clip(ndi.distance_transform_edt(ink) / 2.0, 0, 1)) * ink

    m = json.loads((MODEL / "model.json").read_text())
    layers = [l for l in m["layers"] if l["name"] not in ("m_eyes_angry", "m_brow_angry")]
    for name, a, anchor in (("m_eyes_angry", eyeA, "eyebrow"), ("m_brow_angry", browA, "front hair")):
        ys, xs = np.nonzero(a > 0.004)
        t, b, le, r = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
        rgba = np.concatenate([full, a[..., None]], -1)[t:b, le:r]
        Image.fromarray((rgba * 255 + 0.5).astype(np.uint8), "RGBA").save(MODEL / "layers" / f"{name}.png")
        ent = {"name": name, "file": f"layers/{name}.png", "x": int(le), "y": int(t), "w": int(r - le), "h": int(b - t), "visible": True, "opacity": 1.0}
        i = [l["name"] for l in layers].index(anchor)
        layers.insert(i if anchor == "eyebrow" else i + 1, ent)    # 目は眉の下、眉は前髪の上
        print(name, (ent["x"], ent["y"], ent["w"], ent["h"]))
    m["layers"] = layers
    (MODEL / "model.json").write_text(json.dumps(m, ensure_ascii=False, indent=1) + "\n")


if __name__ == "__main__":
    {"prep": prep, "add": add}[sys.argv[1]]()
