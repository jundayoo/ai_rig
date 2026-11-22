"""表情の時のまばたき用: 眉ごと 1 枚に描いた古い表情の目(eyes_surprised・eyes_sad・eyes_half・eyes_shy)から、閉じた目の絵(closed_<名前>)を作る。
- 列ごとに、眉の下から目の下の端までを、上の肌の色から下の肌の色へなめらかに埋める(二重の線・まぶたの光も消える)。眉と額の肌はそのまま(前髪の間の額の色が変わらない)
- 眉 = まつげより上の横長の茶色の線のうち、左右それぞれいちばん上の物
- そこに mesh の閉じ目(m_eyes_closed)の線だけを重ねる
まばたきの一瞬は元のレイヤーを消してこの絵を出す(入れ替え)。目を開いている時は元のレイヤーだけなので見た目は変わらない。
(mesh の閉じ目を肌ごと貼ると、古い表情の額の肌がピンク寄りなので、境に横の帯が出た)
使い方: python3 tools/make_closed_eyes.py
"""
import json
from pathlib import Path
import kf_model
import numpy as np
from PIL import Image
from scipy import ndimage as ndi

ROOT = Path(__file__).resolve().parents[1]
MODEL = kf_model.DIR
SRC = ["eyes_surprised", "eyes_sad", "eyes_half", "eyes_shy"]
SPLIT_X = 482
CLOSED = "m_eyes_closed"


def closed_line(l, closed):
    """mesh の閉じ目の線(肌より暗い所)だけを、l の座標の RGBA で返す"""
    H, W = l["h"], l["w"]
    c = np.asarray(Image.open(MODEL / closed["file"]).convert("RGBA")).astype(float)
    full = np.zeros((H, W, 4))
    ox, oy = closed["x"] - l["x"], closed["y"] - l["y"]
    ys, xs = slice(max(0, oy), min(H, oy + closed["h"])), slice(max(0, ox), min(W, ox + closed["w"]))
    full[ys, xs] = c[ys.start - oy:ys.stop - oy, xs.start - ox:xs.stop - ox]
    lum = full[..., :3].mean(-1)
    skin = np.median(lum[full[..., 3] > 250])
    full[..., 3] = full[..., 3] * np.clip((skin - 12 - lum) / 70, 0, 1)
    return full


def closed_layer(l, closed, zone_only=False):
    a = np.asarray(Image.open(kf_model.art(l)).convert("RGBA")).astype(float)      # 表情の目の絵は、分ける前の絵(.orig)から
    R, B, A = a[..., 0], a[..., 2], a[..., 3]
    lum = a[..., :3].mean(-1)
    dark = (lum < 45) & (A > 128)
    lab, k = ndi.label(dark)
    sz = ndi.sum(dark, lab, range(1, k + 1))
    big = np.isin(lab, 1 + np.nonzero(sz >= 40)[0])
    split = SPLIT_X - l["x"]
    ys, xs = np.nonzero(big)
    H, W = A.shape
    eye = np.zeros((H, W), bool)
    browm = np.zeros((H, W), bool)
    cuts = np.zeros(W, int)
    nonskin = ((lum < 185) | (R - B < 18)) & (A > 0)   # まつげ・瞳(暗い)と白目(赤みが無い)
    for x0, x1 in ((0, split), (split, W)):
        top = ys[(xs >= x0) & (xs < x1)].min()
        cut = top - 3
        cuts[x0:x1] = cut
        e = nonskin.copy()
        e[:cut] = False
        e[:, :x0] = False
        e[:, x1:] = False
        eye |= e
        cand = (lum > 40) & (lum < 185) & (R - B > 30) & (A > 60)
        cand[cut + 3:] = False
        cand[:, :x0] = False
        cand[:, x1:] = False
        lab, k = ndi.label(cand)
        sl = ndi.find_objects(lab)
        wide = [(s[0].start + s[0].stop, i + 1) for i, s in enumerate(sl) if s[1].stop - s[1].start >= 25]
        browm |= lab == min(wide)[1]                   # いちばん上の横長の線 = 眉
    # 列ごとに、眉の下から目の下の端までを、上の肌の色から下の肌の色へなめらかに埋める(二重の線・まぶたの光も消える)
    skin = (A > 200) & ~nonskin & (lum > 200) & ~ndi.binary_dilation(browm, iterations=2)
    up_med = np.median(a[..., :3][skin & (np.arange(H)[:, None] < cuts[None, :])], axis=0)
    lower = skin & (np.arange(H)[:, None] > ys.max())
    low_med = np.median(a[..., :3][lower], axis=0) if lower.any() else np.median(a[..., :3][skin], axis=0)
    out = a.copy()
    hole = np.zeros((H, W), bool)
    span = {}
    for x in range(W):
        ey = np.nonzero(eye[:, x])[0]
        if not len(ey):
            continue
        by = np.nonzero(browm[:, x])[0]
        y0 = by.max() + 3 if len(by) else cuts[x] - 4
        y1 = min(H - 1, ey.max() + 3)
        if y1 > y0:
            span[x] = (y0, y1)
    # 目の列の左右 FEATHER 列も、いちばん近い目の列と同じ範囲で埋めて、元の肌へなだらかに戻す(縦の境が出ないように)
    FEATHER = 14
    wcol = np.zeros(W)
    cols = sorted(span)
    for x in range(W):
        if x in span:
            wcol[x] = 1
            continue
        near = [c for c in cols if abs(c - x) <= FEATHER and (c < split) == (x < split)]
        if near:
            c = min(near, key=lambda c: abs(c - x))
            span[x] = span[c]
            q = 1 - abs(c - x) / (FEATHER + 1)
            wcol[x] = q * q * (3 - 2 * q)
    fill = out[..., :3].copy()
    for x, (y0, y1) in span.items():
        above = np.nonzero(skin[max(0, y0 - 10):y0, x])[0]
        c0 = a[max(0, y0 - 10) + above[-1], x, :3] if len(above) else up_med
        below = np.nonzero(skin[y1 + 1:, x])[0] if y1 + 1 < H else []
        c1 = a[y1 + 1 + below[0], x, :3] if len(below) else low_med
        t = np.linspace(0, 1, y1 - y0 + 1)[:, None]
        fill[y0:y1 + 1, x] = c0 * (1 - t) + c1 * t
        hole[y0:y1 + 1, x] = True
    # 横の筋をならす(埋めた所の中だけ)
    for c in range(3):
        fill[..., c] = np.where(hole, ndi.gaussian_filter(fill[..., c] * hole, (0.5, 2.5)) / np.maximum(ndi.gaussian_filter(hole.astype(float), (0.5, 2.5)), 1e-6), fill[..., c])
    # 元の絵の上に、濃さ w の埋めた肌を重ねる(元が透明な所では、下の顔の肌へなだらかに消える)
    w = (hole * wcol[None, :])[..., None]
    ao = (A / 255)[..., None]
    al = w + ao * (1 - w)
    out[..., :3] = (fill * w + out[..., :3] * ao * (1 - w)) / np.maximum(al, 1e-6)
    out[..., 3] = al[..., 0] * 255
    if zone_only:
        return (hole * wcol[None, :]) > 0
    # 閉じ目の線を重ねる
    ln = closed_line(l, closed)
    la = ln[..., 3:] / 255
    out[..., :3] = out[..., :3] * (1 - la) + ln[..., :3] * la
    out[..., 3] = np.maximum(out[..., 3], ln[..., 3])
    return out


def main():
    mp = MODEL / "model.json"
    m = json.loads(mp.read_text())
    layers = [l for l in m["layers"] if not l["name"].startswith(("closed_", "brow_"))]
    closed = next(x for x in layers if x["name"] == CLOSED)
    for name in SRC:
        l = next(x for x in layers if x["name"] == name)
        img = closed_layer(l, closed)
        n = "closed_" + name.removeprefix("eyes_")
        Image.fromarray(img.round().clip(0, 255).astype(np.uint8), "RGBA").save(MODEL / "layers" / f"{n}.png")
        ent = {**l, "name": n, "file": f"layers/{n}.png"}
        layers.insert([q["name"] for q in layers].index(name) + 1, ent)
        print(n, (ent["x"], ent["y"], ent["w"], ent["h"]))
    m["layers"] = layers
    mp.write_text(json.dumps(m, ensure_ascii=False, indent=1) + "\n")


if __name__ == "__main__":
    main()
