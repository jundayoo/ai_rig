#!/usr/bin/env python3
"""首の絵を上へ伸ばす道具(F64。じゅん「首がとちゅうで切れちゃってる」)。

首の絵は、あごのすぐ上で「上の縁の線つき」で終わっている。首を振ってかしげると、その切れ目が耳の下に見える。
上の縁の線の少し下の 1 行(左の縁の線・肌・右の縁の線)を、上へ PAD px 伸ばす(上の縁の線は消える。いちばん上の FADE px は透明へ)。
layers/neck.png と neck.orig.png の両方と、model.json の首の y・h を書き換える。2 回流さない(model.json の neckUp に印を付ける)。
使い方: AI_RIG_MODEL=<キャラ> uv run -q --with pillow --with numpy python tools/kf_neck_up.py
"""
import json, re, sys
from pathlib import Path
import numpy as np
from PIL import Image
sys.path.insert(0, str(Path(__file__).parent))
import kf_model
PAD, FADE, ROW = 70, 16, 14


def main():
    p = kf_model.DIR / "model.json"; txt = p.read_text(); m = json.loads(txt); L = next(l for l in m["layers"] if l["name"] == "neck")
    if L.get("neckUp"): print(f"{kf_model.NAME}: もう伸ばしてある"); return 0
    for f in {kf_model.DIR / L["file"], (kf_model.DIR / L["file"]).with_suffix(".orig.png")}:
        if not f.exists(): continue
        a = np.asarray(Image.open(f).convert("RGBA"), np.float32); k = a.shape[1] / L["w"]; pad, row, fade = round(PAD * k), round(ROW * k), round(FADE * k)
        top = int(np.nonzero((a[..., 3] > 128).any(1))[0].min()); src = a[top + row].copy()
        out = np.zeros((a.shape[0] + pad, a.shape[1], 4), np.float32); out[pad:] = a; out[:pad + top + row] = src
        for y in range(fade): out[y, :, 3] *= (y / fade) ** 2 * (3 - 2 * y / fade)
        Image.fromarray(out.astype(np.uint8), "RGBA").save(f)
    L["y"] -= PAD; L["h"] += PAD; L["neckUp"] = PAD
    ind = re.match(r'\{\n( +)"', txt).group(1); p.write_text(json.dumps(m, ensure_ascii=False, indent=len(ind)) + ("\n" if txt.endswith("\n") else ""))
    print(f"{kf_model.NAME}: 首を上へ {PAD}px 伸ばした(y {L['y']}・h {L['h']})")


if __name__ == "__main__":
    sys.exit(main())
