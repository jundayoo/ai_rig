#!/usr/bin/env python3
"""表情の目の絵(m_eyes_*。目のまわりの肌ごと切り出した絵)の、外の端に残っている髪の色の切れ端を消す。

正面では横の房の下に隠れているが、横を向くと手前の房が目から離れるので、切れ端が肌の上に黄色く見えてしまう。
消すのは「まつ毛の外の端より外にある、髪の色の画素と、それより外の画素」だけ(消した所は下の顔の肌が見える)。消した絵は縁を 3px ぼかす。
消した絵には PNG に印(kf_trim)を付け、次からは触らない(何度流しても同じ結果)。
tools/import_mesh_expr.py で絵を作り直した後は、もう一度流す。

使い方: uv run -q --with pillow --with numpy --with scipy python tools/kf_trim_eye_patches.py
"""
import json
from pathlib import Path

import numpy as np
from PIL import Image
from PIL.PngImagePlugin import PngInfo
from scipy import ndimage as ndi

MODEL = Path(__file__).resolve().parents[1] / "models/ai4"
LAYERS = ["m_eyes_sad", "m_eyes_surprise", "m_eyes_closed", "m_eyes_angry"]

meta = {l["name"]: l for l in json.loads((MODEL / "model.json").read_text())["layers"]}
for name in LAYERS:
    path = MODEL / meta[name]["file"]
    src = Image.open(path)
    if src.info.get("kf_trim"):          # もう消してある絵(PNG に印を付けてある)は触らない
        print(name, "済み"); continue
    im = np.asarray(src.convert("RGBA")).copy()
    r, g, b, a = (im[..., i].astype(int) for i in range(4))
    lash = (im[..., :3].max(-1) < 115) & (a > 128)
    hair = ndi.binary_dilation((r > 165) & (g - b >= 28) & (a > 40), iterations=1)
    H, W = a.shape
    mid = W // 2
    erased = 0
    for side, cols in (("L", slice(0, mid)), ("R", slice(mid, W))):
        xs = np.nonzero(lash[:, cols].any(0))[0] + cols.start
        if not len(xs): continue
        for y in range(H):
            if side == "L":
                hx = np.nonzero(hair[y, :xs.min() + 2])[0]
                if len(hx): erased += int((im[y, :hx.max() + 1, 3] > 0).sum()); im[y, :hx.max() + 1, 3] = 0
            else:
                x0 = xs.max() - 1
                hx = np.nonzero(hair[y, x0:])[0]
                if len(hx): erased += int((im[y, x0 + hx.min():, 3] > 0).sum()); im[y, x0 + hx.min():, 3] = 0
    if erased:
        # 切った縁と絵の縁を 3px ほどぼかす(絵の肌の色と顔の肌の色のわずかな違いが、線になって見えないように)
        soft = ndi.gaussian_filter(ndi.binary_erosion(im[..., 3] > 128, iterations=2).astype(float), 1.5) * 255
        im[..., 3] = np.minimum(im[..., 3], soft).round().astype(np.uint8)
        info = PngInfo(); info.add_text("kf_trim", "1")
        Image.fromarray(im).save(path, pnginfo=info)
    print(name, "消した画素", erased)
