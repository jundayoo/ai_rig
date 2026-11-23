#!/usr/bin/env python3
"""首の絵を上へ伸ばす道具(F64。じゅん「首がとちゅうで切れちゃってる」)。

首の絵は、あごのすぐ上で「上の縁の線つき」で終わっている。首を振ってかしげると、その切れ目が耳の下に見える。
上の縁の線の少し下の 1 行(左の縁の線・肌・右の縁の線)を、上へ PAD px 伸ばす(上の縁の線は消える。いちばん上の FADE px は透明へ)。
伸ばす時は、元の首の「上へ行くほど広がる」傾きのまま左右へ広げる(同じ幅でまっすぐ伸ばすと、境目で縁が折れる。じゅん「真っ直ぐじゃなくない?」)。
layers/neck.png と neck.orig.png の両方と、model.json の首の y・h を書き換える。2 回流さない(model.json の neckUp に印を付ける)。
使い方: AI_RIG_MODEL=<キャラ> uv run -q --with pillow --with numpy python tools/kf_neck_up.py
"""
import json, re, sys
from pathlib import Path
import numpy as np
from PIL import Image
sys.path.insert(0, str(Path(__file__).parent))
import kf_model
PAD, FADE, ROW, SPAN = 70, 16, 14, 30


def main():
    p = kf_model.DIR / "model.json"; txt = p.read_text(); m = json.loads(txt); L = next(l for l in m["layers"] if l["name"] == "neck")
    if L.get("neckUp"): print(f"{kf_model.NAME}: もう伸ばしてある"); return 0
    padx = 0
    for f in sorted({kf_model.DIR / L["file"], (kf_model.DIR / L["file"]).with_suffix(".orig.png")}):
        if not f.exists(): continue
        a = np.asarray(Image.open(f).convert("RGBA"), np.float32); k = a.shape[1] / L["w"]; pad, row, fade, span = round(PAD * k), round(ROW * k), round(FADE * k), round(SPAN * k)
        msk = a[..., 3] > 128; top = int(np.nonzero(msk.any(1))[0].min())
        e = lambda y: (int(np.nonzero(msk[y])[0].min()), int(np.nonzero(msk[y])[0].max()))
        # つなぐ行 r0 = 首がいちばん広い行(上の丸い角のすぐ下)。ここより上を作り直す。少し下の行でつなぐと、広い所が 1px 出っ張って縁に段ができる(じゅんが見つけた段)
        cand = range(top + round(6 * k), top + round(40 * k)); wd = [e(y)[1] - e(y)[0] for y in cand]; r0 = [y for y, w in zip(cand, wd) if w == max(wd)][-1]
        (l0, r0x), (l1, r1x) = e(r0), e(r0 + span); sl, sr = max(0, (l1 - l0) / span), max(0, (r0x - r1x) / span)      # 上へ 1 行ごとに、左右の縁が外へ広がる量(元の首の傾き)
        n = pad + r0; px = int(np.ceil(max(sl, sr) * n)) + 2; padx = max(padx, int(np.ceil(px / k)))
        px = round(padx * k); W = a.shape[1]; out = np.zeros((a.shape[0] + pad, W + 2 * px, 4), np.float32); out[pad:, px:px + W] = a
        src = a[r0]; c = W // 2; mid = src[c].copy()
        for d in range(1, n + 1):          # d = 元の行 r0 から上へ何行目か。左半分は左へ・右半分は右へずらし、間は真ん中の色で埋める(縁の線の太さはそのまま)
            y = pad + r0 - d; dl, dr = sl * d, sr * d; line = np.tile(mid, (W + 2 * px, 1))
            xs = np.arange(W + 2 * px, dtype=np.float32)
            for half, sh in ((slice(0, c), -dl), (slice(c, W), dr)):
                u = xs - px - sh; ok = (u >= half.start) & (u <= half.stop - 1); u0 = np.clip(np.floor(u).astype(int), half.start, half.stop - 1); u1 = np.clip(u0 + 1, half.start, half.stop - 1); t = (u - np.floor(u))[:, None]
                v = src[u0] * (1 - t) + src[u1] * t; line[ok] = v[ok]
            line[(xs - px < -dl) | (xs - px > W - 1 + dr)] = 0
            out[y] = line
        for y in range(fade): out[y, :, 3] *= (y / fade) ** 2 * (3 - 2 * y / fade)
        Image.fromarray(np.clip(out, 0, 255).astype(np.uint8), "RGBA").save(f)
    L["y"] -= PAD; L["h"] += PAD; L["x"] -= padx; L["w"] += 2 * padx; L["neckUp"] = PAD; L["neckUpX"] = padx
    ind = re.match(r'\{\n( +)"', txt).group(1); p.write_text(json.dumps(m, ensure_ascii=False, indent=len(ind)) + ("\n" if txt.endswith("\n") else ""))
    print(f"{kf_model.NAME}: 首を上へ {PAD}px 伸ばした(元の首の傾きのまま広げる。左右へ {padx}px 広げた。x {L['x']}・y {L['y']}・w {L['w']}・h {L['h']})")


if __name__ == "__main__":
    sys.exit(main())
