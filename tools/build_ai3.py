"""あい(腰から上)のパーツを作る: See-through(本家・960)の PSD を土台に、補修して models/ai3 に書き出す。

補修の順番(じゅん 2026-11-19「まずパーツを補修して完璧に」):
 1. 解像度を戻す: See-through の出力は 960x960。パーツの形は See-through の物を使い、
    元の絵で見えている画素は、じゅんの元の絵(1312x1199)の色に置き換える。隠れていた所は See-through の絵のまま。

使い方:
  uv run --with psd-tools --with pillow --with numpy --with scipy python tools/build_ai3.py [--debug DIR]
"""
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image
from psd_tools import PSDImage
from scipy import ndimage as ndi

ROOT = Path(__file__).resolve().parent.parent
PSD = ROOT / "source/seethrough/ai_waist_960.psd"
SRC = ROOT / "source/ai_waist_jun.png"          # じゅんの元の絵(透過・粒を消した物)
OUT = ROOT / "models/ai3"
PAD = 2
EDGE_KEEP = 2.5      # 境目からこの画素数までは See-through の絵のまま
EDGE_FEATHER = 4.0   # そこからこの幅で元の絵の色へつなぐ
DEBUG = Path(sys.argv[sys.argv.index("--debug") + 1]) if "--debug" in sys.argv else None


def resize(a, size, method=Image.LANCZOS):
    """straight alpha の RGBA(0..1) を、色のにじみが出ないよう premultiplied で拡大縮小する"""
    pm = a.copy()
    pm[..., :3] *= pm[..., 3:4]
    up = np.stack([np.asarray(Image.fromarray(pm[..., c]).resize(size, method)) for c in range(4)], axis=-1).clip(0, 1)
    up[..., :3] = np.where(up[..., 3:4] > 1e-4, up[..., :3] / np.maximum(up[..., 3:4], 1e-4), 0).clip(0, 1)
    return up


def main():
    src = np.asarray(Image.open(SRC).convert("RGBA"), np.float32) / 255
    H, W = src.shape[:2]
    side = max(W, H)
    ox, oy = (side - W) // 2, (side - H) // 2          # See-through は正方形に余白を足してから縮めている
    psd = PSDImage.open(PSD)
    names, L = [], {}
    for layer in psd.descendants():
        if layer.is_group():
            continue
        im = layer.topil()
        if im is None:
            continue
        full = Image.new("RGBA", psd.size, (0, 0, 0, 0))
        full.paste(im.convert("RGBA"), (layer.bbox[0], layer.bbox[1]))
        up = resize(np.asarray(full, np.float32) / 255, (side, side))
        L[layer.name] = up[oy:oy + H, ox:ox + W].copy()
        names.append(layer.name)

    # 1) 見えている画素は元の絵の色へ。「見えている」= その画素で一番上にあるパーツ
    top = np.full((H, W), -1, np.int32)
    for i, n in enumerate(names):
        top[L[n][..., 3] > 0.5] = i
    comp = np.zeros((H, W, 3), np.float32)
    for n in names:
        a = L[n]
        comp = a[..., :3] * a[..., 3:4] + comp * (1 - a[..., 3:4])
    diff = np.abs(comp - src[..., :3]).max(axis=-1)
    inside = src[..., 3] > 0.98
    print(f"See-through を重ねた絵と元の絵の差(元の絵の中): 平均 {diff[inside].mean() * 255:.1f} / 95% 点 {np.percentile(diff[inside], 95) * 255:.1f}")
    stats = {}
    for i, n in enumerate(names):
        a = L[n]
        own = (top == i) & (src[..., 3] > 0.5)
        # 別のパーツとの境目の近くは、元の絵の画素に相手の線(瞳の輪郭・髪の縁など)が混ざっている。
        # そこは See-through の絵(パーツ単体で描かれていて混ざりが無い)を残し、境目から離れるほど元の絵の色にする
        # 混ざるのは「自分より上のパーツ」との境目だけ(上のパーツの線が、下の自分の画素に乗っている)。
        # 自分が上にいる境目は、元の絵の画素が自分の縁そのものなので、端まで元の絵を使う
        other = top > i
        dist = ndi.distance_transform_edt(~other) if other.any() else np.full((H, W), 99.0)
        w = np.clip((dist - EDGE_KEEP) / EDGE_FEATHER, 0, 1) * own
        a[..., :3] = src[..., :3] * w[..., None] + a[..., :3] * (1 - w[..., None])
        stats[n] = {"visible": int(own.sum()), "hidden": int(((a[..., 3] > 0.5) & ~own).sum())}
    print(json.dumps(stats, ensure_ascii=False))

    if DEBUG:
        DEBUG.mkdir(parents=True, exist_ok=True)
        comp2 = np.full((H, W, 3), 0.9, np.float32)
        for n in names:
            a = L[n]
            comp2 = a[..., :3] * a[..., 3:4] + comp2 * (1 - a[..., 3:4])
        Image.fromarray(np.round(comp2 * 255).astype(np.uint8)).save(DEBUG / "composite.png")
        base = np.full((H, W, 3), 0.9, np.float32)
        Image.fromarray(np.round((src[..., :3] * src[..., 3:4] + base * (1 - src[..., 3:4])) * 255).astype(np.uint8)).save(DEBUG / "source.png")
        mg = np.zeros((H, W, 3), np.float32) + np.array([1, 0, 1], np.float32)
        for n in names:
            a = L[n]
            Image.fromarray(np.round((a[..., :3] * a[..., 3:4] + mg * (1 - a[..., 3:4])) * 255).astype(np.uint8)).save(DEBUG / f"layer_{n.replace(' ', '_')}.png")

    (OUT / "layers").mkdir(parents=True, exist_ok=True)
    meta = []
    for n in names:
        a = L[n]
        ys, xs = np.nonzero(a[..., 3] > 0)
        x0, x1, y0, y1 = xs.min(), xs.max() + 1, ys.min(), ys.max() + 1
        img = Image.fromarray(np.round(a[y0:y1, x0:x1] * 255).astype(np.uint8), "RGBA")
        padded = Image.new("RGBA", (img.width + PAD * 2, img.height + PAD * 2), (0, 0, 0, 0))
        padded.paste(img, (PAD, PAD))
        fname = f"layers/{n.replace(' ', '_')}.png"
        padded.save(OUT / fname, optimize=True)
        meta.append({"name": n.replace(" ", "_"), "file": fname, "x": int(x0) - PAD, "y": int(y0) - PAD,
                     "w": padded.width, "h": padded.height, "visible": True, "opacity": 1.0})
    (OUT / "model.json").write_text(json.dumps({"schema": "ai-rig-model.v1", "source": "see-through 960 + 元の絵", "canvas": {"w": W, "h": H},
                                                "pad": PAD, "layers": meta}, ensure_ascii=False, indent=1))
    print(f"wrote {len(meta)} layers -> {OUT}")


if __name__ == "__main__":
    main()
