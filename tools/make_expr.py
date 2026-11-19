"""あいの表情の絵を作って、still2rig の表情パーツ(eye_smile / eyes_sad / mouth_round …)として PSD に足す。

  make_expr.py prep  <rig.psd>                 # Codex に渡す顔の絵(前髪なし)と、表情ごとの頼み方を書き出す
  make_expr.py add   <rig.psd> <出力.psd> [名前…] # source/expr960/results/<名前>.png から差分だけを切り出して足す

頼み方は sinsin さんの still2rig の configs/expressions.json と同じ文面を使う。
"""
import json
import sys
from pathlib import Path
import numpy as np
from PIL import Image
from psd_tools import PSDImage
from psd_tools.api.layers import PixelLayer
from scipy import ndimage as ndi

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "source/expr960"
CONF = Path.home() / "dev/tools/still2rig-psd/configs/expressions.json"
BOX = (318, 150, 648, 480)        # PSD(960)の中で顔を切り出す範囲
GEN = 1024                        # Codex に渡す大きさ

# 作る表情と、どのパーツの代わりになるか(差分を取る時に消しておくパーツ)
EXPR = {
    "eye_smile":      {"remove": ["eyewhite", "irides", "eyelash"], "zone": ["eyewhite", "irides", "eyelash"], "grow": 16},
    "eyes_sad":       {"remove": ["eyewhite", "irides", "eyelash", "eyebrow"], "zone": ["eyewhite", "irides", "eyelash", "eyebrow"], "grow": 14},
    "eyes_half":      {"remove": ["eyewhite", "irides", "eyelash", "eyebrow"], "zone": ["eyewhite", "irides", "eyelash", "eyebrow"], "grow": 14},
    "eyes_surprised": {"remove": ["eyewhite", "irides", "eyelash", "eyebrow"], "zone": ["eyewhite", "irides", "eyelash", "eyebrow"], "grow": 18},
    "eyes_shy":       {"remove": ["eyewhite", "irides", "eyelash", "eyebrow"], "zone": ["eyewhite", "irides", "eyelash", "eyebrow"], "grow": 14},
    "mouth_laugh":    {"remove": ["mouth_close"], "zone": ["mouth_close"], "grow": 30},
    "mouth_round":    {"remove": ["mouth_close"], "zone": ["mouth_close"], "grow": 26},
    "mouth_frown":    {"remove": ["mouth_close"], "zone": ["mouth_close"], "grow": 16},
    "blush":          {"remove": [], "zone": None, "grow": 0},
}
WRAP = """Edit the attached image using ONLY your built-in image_gen tool.

HARD RULES (cost): Use ONLY the built-in image_gen tool. Do NOT call any external HTTP API. Do NOT use the OpenAI API key or ~/.openai_key. Do NOT write or run any python/node/curl script. Do NOT use gpt-image-2 or any API model. Opaque PNG, NO transparency.

The attached image is a crop of an anime girl's face (her front bangs are hidden on purpose so the forehead and eyebrows are visible).
EDIT: {prompt}
KEEP: the exact same square framing, scale and position of everything. The face outline, skin color, nose, ears, cheeks, neck, hair, hoodie, background and line style must stay pixel-identical. Change ONLY {where}. Do not add bangs. Same art style, same thin brown line art, same colors.

When finished, print done."""
WHERE = {"eye": "the eyes" , "eyes": "the eyes and eyebrows", "mouth": "the mouth", "blush": "the cheek color"}


def layers_full(psd):
    W, H = psd.size
    out = {}
    for l in psd:
        c = np.zeros((H, W, 4), np.float32)
        a = np.asarray(l.topil().convert("RGBA"), np.float32) / 255
        c[l.top:l.top + a.shape[0], l.left:l.left + a.shape[1]] = a
        out[l.name] = c
    return out


def composite(L, names, W, H):
    c = np.zeros((H, W, 3), np.float32)
    al = np.zeros((H, W, 1), np.float32)
    for n in names:
        a = L[n][..., 3:]
        c = L[n][..., :3] * a + c * (1 - a)
        al = a + al * (1 - a)
    return c, al[..., 0]


BASE_NAMES = ["back hair", "topwear", "neck", "ears", "face", "eyewhite", "irides", "eyelash", "eyebrow", "nose", "mouth_close"]


def prep(psd_path):
    psd = PSDImage.open(psd_path)
    W, H = psd.size
    L = layers_full(psd)
    rgb, al = composite(L, BASE_NAMES, W, H)
    bg = np.array([0.93, 0.93, 0.93], np.float32)          # 透けた所は薄い灰色(Codex は不透明で返す)
    img = rgb * al[..., None] + bg * (1 - al[..., None])
    x0, y0, x1, y1 = BOX
    crop = Image.fromarray((img[y0:y1, x0:x1] * 255 + 0.5).astype(np.uint8)).resize((GEN, GEN), Image.LANCZOS)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "results").mkdir(exist_ok=True)
    crop.save(OUT / "base.png")
    conf = {e["name"]: e["prompt"] for e in json.loads(CONF.read_text())["expressions"]}
    for name in EXPR:
        where = WHERE["blush" if name == "blush" else "mouth" if name.startswith("mouth") else "eye" if name == "eye_smile" else "eyes"]
        (OUT / f"prompt_{name}.txt").write_text(WRAP.format(prompt=conf[name], where=where))
    print("base ->", OUT / "base.png")


def load_result(name, base_crop, keep_mask):
    """Codex の絵を切り出し範囲の大きさに戻し、上下左右のずれと色味を元に合わせる"""
    x0, y0, x1, y1 = BOX
    w, h = x1 - x0, y1 - y0
    im = Image.open(OUT / "results" / f"{name}.png").convert("RGBA")
    if np.asarray(im)[..., 3].min() < 250:      # 描き足した所だけの透明な絵で返ってきた時は、元の顔に重ねる
        base_img = Image.open(OUT / "base.png").convert("RGBA").resize(im.size, Image.LANCZOS)
        im = Image.alpha_composite(base_img, im)
    g = np.asarray(im.convert("RGB").resize((w, h), Image.LANCZOS), np.float32) / 255
    lb, lg = base_crop.mean(-1), g.mean(-1)
    best = (9.0, 0, 0)
    for dy in range(-6, 7):
        for dx in range(-6, 7):
            e = float(np.abs(lb - np.roll(lg, (dy, dx), axis=(0, 1)))[keep_mask].mean())
            if e < best[0]:
                best = (e, dx, dy)
    g = np.roll(g, (best[2], best[1]), axis=(0, 1))
    g = (g + np.median((base_crop - g)[keep_mask], axis=0)).clip(0, 1)
    print(f"  {name}: ずれ dx={best[1]} dy={best[2]} 誤差 {best[0] * 255:.1f}")
    return g


def add(psd_path, out_path, names):
    psd = PSDImage.open(psd_path)
    W, H = psd.size
    L = layers_full(psd)
    x0, y0, x1, y1 = BOX
    base_rgb, _ = composite(L, BASE_NAMES, W, H)
    base_crop = base_rgb[y0:y1, x0:x1]
    face = L["face"][..., 3] > 0.5
    feat = np.zeros((H, W), bool)
    for n in ("eyewhite", "irides", "eyelash", "eyebrow", "mouth_close", "nose"):
        feat |= L[n][..., 3] > 0.1
    keep = face & ~ndi.binary_dilation(feat, iterations=20)
    new = {}
    for name in names:
        spec = EXPR[name]
        g = load_result(name, base_crop, keep[y0:y1, x0:x1])
        full = np.zeros((H, W, 3), np.float32)
        full[y0:y1, x0:x1] = g
        if name == "blush":
            # 頬の赤みだけ: 緑が下がった分を、赤みの色の濃さにする(線や影は拾わない)
            cheek = face & ~ndi.binary_dilation(feat, iterations=6)
            drop = np.clip((base_rgb[..., 1] - full[..., 1]) - 0.5 * np.abs(base_rgb[..., 0] - full[..., 0]), 0, 1)
            drop = ndi.gaussian_filter(drop * cheek, 2.0)
            lay = np.zeros((H, W, 4), np.float32)
            lay[..., :3] = np.array([0.95, 0.45, 0.5], np.float32)
            lay[..., 3] = np.clip(drop / 0.35, 0, 0.85) * cheek
            new[name] = lay
            continue
        clean, _ = composite(L, [n for n in BASE_NAMES if n not in spec["remove"]], W, H)
        zone = np.zeros((H, W), bool)
        for n in spec["zone"]:
            zone |= L[n][..., 3] > 0.1
        zone = ndi.binary_dilation(zone, iterations=spec["grow"]) & face
        d = np.abs(full - clean).max(-1)
        ink = zone & (d > 0.07)
        ink = ndi.binary_opening(ink, iterations=1) | (zone & (d > 0.2))
        if name.startswith("mouth"):
            lab, k = ndi.label(ink)
            if k:
                sizes = ndi.sum(ink, lab, range(1, k + 1))
                ink = lab == 1 + int(np.argmax(sizes))
            ink = ndi.binary_fill_holes(ink)
        elif name.startswith("eyes"):
            ink = ndi.binary_fill_holes(ink)           # 白目の中も不透明に(元の目を隠すので穴があると困る)
        lay = np.zeros((H, W, 4), np.float32)
        lay[ink, :3] = full[ink]
        a = np.clip((d - 0.07) / 0.12, 0, 1)
        if name.startswith("eyes") or name.startswith("mouth"):
            a = np.maximum(a, np.clip(ndi.distance_transform_edt(ink) / 2.0, 0, 1))
        lay[..., 3] = a * ink
        if name == "eye_smile":
            # 笑い目は線だけ。描き直された肌は元と色が少し違って浮くので、肌より暗い所だけ残す
            lum = full.mean(-1)
            lay[..., 3] *= np.clip((0.88 - lum) / 0.1, 0, 1)
            # 描かれた線がふつうの目より 10px 上だった → 12px 下げて目の真ん中に合わせる(じゅん 2026-11-20 C 案)
            lay = np.roll(lay, 12, axis=0)
            # 線から離れた小さなかけら(目尻の上のまぶたの線の切れ端)を消す
            lab, k = ndi.label(lay[..., 3] > 0.15)
            if k:
                sizes = ndi.sum(np.ones_like(lab), lab, range(1, k + 1))
                small = np.isin(lab, 1 + np.nonzero(sizes < 0.08 * sizes.max())[0])
                lay[ndi.binary_dilation(small, iterations=2) & ~ndi.binary_dilation(~small & (lab > 0), iterations=1), 3] = 0
                print(f"  eye_smile: かけら {int((sizes < 0.08 * sizes.max()).sum())} 個を消した")
        new[name] = lay
        ys, xs = np.nonzero(ink)
        print(f"  {name}: {int(ink.sum())} 画素 ({xs.min()},{ys.min()})-({xs.max()},{ys.max()})")

    # 前の PSD の並びに足す: 目の表情は eyebrow の後、口は mouth_open の後、頬は face の後
    order = [l.name for l in psd]
    for name in new:
        if name in order:
            order.remove(name)
        anchor = "face" if name == "blush" else "mouth_open" if name.startswith("mouth") else "eyebrow"
        order.insert(order.index(anchor) + 1, name)
    allL = {**L, **new}
    out = PSDImage.new("RGBA", (W, H))
    for n in order:
        a = (allL[n].clip(0, 1) * 255 + 0.5).astype(np.uint8)
        ys, xs = np.nonzero(a[..., 3] > 0)
        if not len(ys):
            continue
        t, b, le, r = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
        out.append(PixelLayer.frompil(Image.fromarray(a[t:b, le:r]), out, n, int(t), int(le)))
    out.save(out_path)
    print("->", out_path, order)


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "prep":
        prep(sys.argv[2])
    else:
        add(sys.argv[2], sys.argv[3], sys.argv[4:] or [n for n in EXPR if (OUT / "results" / f"{n}.png").exists()])
