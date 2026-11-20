"""ai4 の angry(おこ)を「ほっぺを膨らませたむくれ顔」にする: むくれ口(短い線・真ん中がちょんと上にとがり・両端が小さくはねる)と、強く丸い頬の赤み。
見本 = 目標の動画(Live2D のデモ)の怒った顔(source/goal_video/frames/f_021.png)。じゅん「Y みたいな口」「口膨らますやつや」(2026-11-20)
ほっぺの輪郭のふくらみは絵でなくメッシュ(rig.json の expressions.angry.puff)。

  make_angry_mouth.py prep   # source/expr960/pout/ に顔(前髪なし 1024)・マスク・見本・頼み方を書く
  (codex exec -s read-only --skip-git-repo-check -i 顔 -i マスク -i 見本 < pout/prompt.txt → pout/results/pout.png)
  make_angry_mouth.py prep_mouth  # 口だけ見本どおりに描き直す用(じゅん「見本どおりに」2026-11-20) → pout/results/pout_mouth.png
  make_angry_mouth.py add    # 口 → m_mouth_angry(差し替え。pout_mouth.png があればその線だけ)、頬の赤み → m_blush_angry(赤みの濃さ + 描いた色)
"""
import json
import sys
from pathlib import Path
import numpy as np
from PIL import Image
from scipy import ndimage as ndi
from make_angry import model_layers, composite, MODEL, ROOT, BOX, GEN

OUT = ROOT / "source/expr960/pout"
GOAL = ROOT / "source/goal_video/frames/f_021.png"
BASE_NAMES = ["back hair", "topwear", "neck", "ears", "face", "m_eyes_angry", "nose", "m_mouth_angry", "m_brow_angry"]
MOUTH = (481, 368, 22, 11)                          # 口の楕円(960)
CHEEKS = [(417, 342, 34, 22), (547, 342, 34, 22)]   # 頬の楕円(960)

PROMPT = """Edit the FIRST attached image using ONLY your built-in image_gen tool. Make ONE image.

HARD RULES (cost): Use ONLY the built-in image_gen tool. Do NOT call any external HTTP API. Do NOT use the OpenAI API key or ~/.openai_key. Do NOT write or run any python/node/curl script. Do NOT use gpt-image-2 or any API model. Opaque PNG, NO transparency.

Three images are attached. The FIRST is a 1024x1024 crop of an anime girl's angry face (her front bangs are hidden on purpose). The SECOND is a mask of the same size: WHITE = the only areas you may change (her mouth and her two cheeks), BLACK = must stay pixel-identical to the first image. The THIRD is a REFERENCE from a different artist showing the expression to copy: a pouty angry girl puffing out her cheeks. Copy only the SHAPES of the mouth and the cheek blush from the reference, NOT its colors or drawing style.

EDIT: make her look like she is puffing her cheeks out in a cute pout (angry, cheeks full of air).
- Mouth: replace her mouth with one short, THIN closed line, the same width as her current mouth: the middle of the line has a small sharp peak pointing UP (like a tiny upside-down V), and both ends flick slightly UP. Like the reference mouth. Closed mouth: no teeth, no opening, no inside of the mouth. Same thin dark-brown line color as her current mouth line.
- Cheeks: on both cheeks, stronger and rounder pink blush ovals (cheeks full of air), soft edges, with a few very faint short diagonal hatch lines in the blush, like the reference. Use a pink that fits her skin (like her current faint blush, just stronger).

KEEP: the same girl, same art style, same colors and thin brown line art. Everything outside the white mask stays pixel-identical: the exact same square framing, scale and position, eyes, eyebrows, nose, face outline, skin, ears, hair, hoodie, background. No anger marks, no tears, no sweat, no bangs, no text.

When finished, print done."""


def ell(cx, cy, rx, ry):
    yy, xx = np.mgrid[0:960, 0:960]
    return ((xx - cx) / rx) ** 2 + ((yy - cy) / ry) ** 2 <= 1


def zones():
    return ell(*MOUTH), ell(*CHEEKS[0]) | ell(*CHEEKS[1])


def prep():
    (OUT / "results").mkdir(parents=True, exist_ok=True)
    L = model_layers()
    rgb, _ = composite(L, BASE_NAMES)
    x0, y0, x1, y1 = BOX
    Image.fromarray((rgb[y0:y1, x0:x1] * 255 + 0.5).astype(np.uint8)).resize((GEN, GEN), Image.LANCZOS).save(OUT / "base.png")
    mo, ch = zones()
    Image.fromarray(((mo | ch)[y0:y1, x0:x1] * 255).astype(np.uint8)).resize((GEN, GEN), Image.NEAREST).save(OUT / "mask.png")
    Image.open(GOAL).convert("RGB").crop((90, 120, 400, 430)).resize((GEN, GEN), Image.LANCZOS).save(OUT / "ref.png")
    (OUT / "prompt.txt").write_text(PROMPT)
    print("->", OUT)


PROMPT_MOUTH = """Edit the FIRST attached image using ONLY your built-in image_gen tool. Make ONE image.

HARD RULES (cost): Use ONLY the built-in image_gen tool. Do NOT call any external HTTP API. Do NOT use the OpenAI API key or ~/.openai_key. Do NOT write or run any python/node/curl script. Do NOT use gpt-image-2 or any API model. Opaque PNG, NO transparency.

Three images are attached. The FIRST is a 1024x1024 crop of an anime girl's pouting face (her front bangs are hidden on purpose). The SECOND is a mask of the same size: WHITE = the only area you may change (her mouth), BLACK = must stay pixel-identical. The THIRD is a close-up REFERENCE of the exact mouth shape to copy (from a different artist).

EDIT: replace her mouth with exactly the reference mouth shape, mirrored as in the reference: one short thin closed line that is a gentle, low arch (like a flattened upside-down U, slightly higher in the middle), and ONLY at its RIGHT end a tiny short vertical stroke that crosses the end of the line (sticking out a little above and a little below it), so the right end looks like a small hook or tick. The LEFT end simply ends, with no tick. NOT symmetric, NOT a cat mouth, NOT a w shape, no peak in the middle. Same width as her current mouth. Same thin dark-brown line color and thickness as her current mouth line. Closed mouth: no opening, no teeth.

KEEP: everything outside the white mask pixel-identical: the same girl, same framing, eyes, eyebrows, nose, pink cheek blush, face outline, hair, hoodie, background. No text.

When finished, print done."""


def prep_mouth():
    """口だけを見本どおりに描き直す用(今の顔・口のマスク・見本の口の拡大)"""
    (OUT / "results").mkdir(parents=True, exist_ok=True)
    L = model_layers()
    rgb, _ = composite(L, BASE_NAMES + ["m_blush_angry"])
    x0, y0, x1, y1 = BOX
    Image.fromarray((rgb[y0:y1, x0:x1] * 255 + 0.5).astype(np.uint8)).resize((GEN, GEN), Image.LANCZOS).save(OUT / "base_mouth.png")
    mo, _ = zones()
    Image.fromarray((mo[y0:y1, x0:x1] * 255).astype(np.uint8)).resize((GEN, GEN), Image.NEAREST).save(OUT / "mask_mouth.png")
    Image.open(GOAL).convert("RGB").crop((225, 308, 295, 357)).resize((GEN, round(GEN * 0.7)), Image.LANCZOS).save(OUT / "ref_mouth.png")
    (OUT / "prompt_mouth.txt").write_text(PROMPT_MOUTH)
    print("->", OUT)


def line_mouth():
    """prep_mouth で描いた口(results/pout_mouth.png)から線だけを取り出し、口の真ん中へ寄せた RGBA(960)。
    描いた絵は口を右へずらして描いた(マスクの外)ので、線の塊を探して置き直す。顔の肌はそのまま見える(線の外は透明)"""
    x0, y0, x1, y1 = BOX
    g = np.asarray(Image.open(OUT / "results" / "pout_mouth.png").convert("RGB").resize((x1 - x0, y1 - y0), Image.LANCZOS), np.float32) / 255
    full = np.zeros((960, 960, 3), np.float32)
    full[y0:y1, x0:x1] = g
    wx0, wy0, wx1, wy1 = 440, 345, 556, 386        # 口を探す窓(顔の輪郭・鼻は入らない)
    w = full[wy0:wy1, wx0:wx1]
    lum = w.mean(-1)
    skin = np.median(w.reshape(-1, 3), axis=0)
    a = np.clip((skin.mean() - lum - 0.12) / 0.3, 0, 1)        # 頬の赤み(少し暗い)は拾わない
    lab, k = ndi.label(a > 0.25)
    sizes = ndi.sum(a > 0.25, lab, range(1, k + 1))
    keep = lab == 1 + int(np.argmax(sizes))       # いちばん大きい塊 = 口の線(はねもつながっている)
    a *= ndi.binary_dilation(keep, iterations=2)
    rgb = ((w - skin * (1 - a[..., None])) / np.maximum(a[..., None], 1e-3)).clip(0, 1)
    ys, xs = np.nonzero(a > 0.25)
    cx, cy = (xs.min() + xs.max()) / 2 + wx0, (ys.min() + ys.max()) / 2 + wy0
    dx, dy = round(MOUTH[0] - cx), round(MOUTH[1] - cy)
    print(f"口の線: 幅 {xs.max() - xs.min() + 1}px 高さ {ys.max() - ys.min() + 1}px、真ん中へ ({dx}, {dy}) 動かす")
    out = np.zeros((960, 960, 4), np.float32)
    out[wy0 + dy:wy1 + dy, wx0 + dx:wx1 + dx] = np.concatenate([rgb, a[..., None]], -1)
    return out


def add():
    L = model_layers()
    base, _ = composite(L, [n for n in BASE_NAMES if n != "m_mouth_angry"])   # 口は差し替えるので前の口は見ない(2 回目でも同じ結果)
    x0, y0, x1, y1 = BOX
    mo, ch = zones()
    g = np.asarray(Image.open(OUT / "results" / "pout.png").convert("RGB").resize((x1 - x0, y1 - y0), Image.LANCZOS), np.float32) / 255
    full0 = np.zeros((960, 960, 3), np.float32)
    full0[y0:y1, x0:x1] = g
    face = L["face"][..., 3] > 0.5
    keep = face & ~ndi.binary_dilation(mo | ch, iterations=8)
    feat = np.zeros((960, 960), bool)
    for n in ("m_eyes_angry", "m_brow_angry", "nose"):
        feat |= L[n][..., 3] > 0.1
    keep &= ~ndi.binary_dilation(feat, iterations=4)
    keep[:, :x0 + 10] = keep[:, x1 - 10:] = False
    keep[:y0 + 10] = keep[y1 - 10:] = False
    best = (9.0, 0, 0)
    for dy in range(-6, 7):
        for dx in range(-6, 7):
            e = float(np.abs(np.roll(full0, (dy, dx), axis=(0, 1)) - base).mean(-1)[keep].mean())
            if e < best[0]:
                best = (e, dx, dy)
    full = np.roll(full0, (best[2], best[1]), axis=(0, 1))
    full = (full + np.median((base - full)[keep], axis=0)).clip(0, 1)
    print(f"ずれ dx={best[1]} dy={best[2]} マスクの外の誤差 {best[0] * 255:.1f}")

    # 口: 楕円の中を不透明に差し替え(縁 1.5px でなじませる)
    mw = np.clip(ndi.gaussian_filter(mo.astype(np.float32), 1.5) * 2, 0, 1)
    mouth_rgba = np.concatenate([full, mw[..., None]], -1)
    if (OUT / "results" / "pout_mouth.png").exists():
        mouth_rgba = line_mouth()
    # 頬: 描いた色 = base*(1-a) + C*a として、赤みの色 C 1 つと濃さ a を出す(顔と一緒に動く薄い膜)
    d = full - base
    red = ch & (d[..., 1] < -0.01)
    C = np.percentile(full[red], 5, axis=0) if red.any() else np.array([0.95, 0.6, 0.6])
    den = ((C - base) ** 2).sum(-1)
    a = np.clip(((full - base) * (C - base)).sum(-1) / np.maximum(den, 1e-6), 0, 1)
    a *= np.clip(ndi.gaussian_filter(ndi.binary_erosion(ch, iterations=6).astype(np.float32), 4) * 1.6, 0, 1)   # 楕円の縁で切れて見えないよう、内側から薄くする
    print("頬の色", (C * 255).round(), "濃さの最大", round(float(a.max()), 2))
    # 色: 描いた色になるように解く(赤みの中の薄い斜線も残る)。濃さの小さい所は C に寄せる
    blush_rgb = ((full - base * (1 - a[..., None])) / np.maximum(a[..., None], 1e-3)).clip(0, 1)
    k = np.clip(a / 0.15, 0, 1)[..., None]
    blush_rgb = blush_rgb * k + C * (1 - k)

    m = json.loads((MODEL / "model.json").read_text())
    layers = [l for l in m["layers"] if l["name"] != "m_blush_angry"]
    names = [l["name"] for l in layers]
    for name, rgba, anchor in (("m_mouth_angry", mouth_rgba, None),
                               ("m_blush_angry", np.concatenate([blush_rgb, a[..., None]], -1), "blush")):
        ys, xs = np.nonzero(rgba[..., 3] > 0.004)
        t, b, le, r = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
        Image.fromarray((rgba[t:b, le:r] * 255 + 0.5).clip(0, 255).astype(np.uint8), "RGBA").save(MODEL / "layers" / f"{name}.png")
        ent = {"name": name, "file": f"layers/{name}.png", "x": int(le), "y": int(t), "w": int(r - le), "h": int(b - t), "visible": True, "opacity": 1.0}
        if anchor is None:
            layers[names.index(name)] = ent
        else:
            layers.insert(names.index(anchor) + 1, ent)
        names = [l["name"] for l in layers]
        print(name, (ent["x"], ent["y"], ent["w"], ent["h"]))
    m["layers"] = layers
    (MODEL / "model.json").write_text(json.dumps(m, ensure_ascii=False, indent=1) + "\n")


if __name__ == "__main__":
    {"prep": prep, "prep_mouth": prep_mouth, "add": add}[sys.argv[1]]()
