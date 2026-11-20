"""See-through の PSD の下の端を直す。
服(topwear)の下に隠れている後ろ髪が、体が動くと服の下からはみ出して細い線に見える。
→ 下の帯(BAND 行)で、服に隠れている所の後ろ髪を消す。いちばん下の半透明の 1 行は全レイヤーで切る。
使い方: fix_bottom.py <入力.psd> <出力.psd>
"""
import sys
import numpy as np
from PIL import Image
from psd_tools import PSDImage
from psd_tools.api.layers import PixelLayer

BAND = 60  # 下から何行を直すか

src, dst = sys.argv[1], sys.argv[2]
p = PSDImage.open(src)
W, H = p.size
layers = [l for l in p if not l.is_group()]


def full(l):
    c = np.zeros((H, W, 4), np.uint8)
    a = np.array(l.topil().convert("RGBA"))
    c[l.top:l.top + a.shape[0], l.left:l.left + a.shape[1]] = a
    return c


px = {l.name: full(l) for l in layers}
alpha_rows = np.nonzero(np.vstack([v[..., 3] for v in px.values()]).reshape(len(px), H, W).max((0, 2)) > 0)[0]
bottom = int(alpha_rows.max())

# 1) 下の帯で、服に隠れている後ろ髪を消す(服の縁の外側は残す)
tw = px["topwear"][..., 3]
bh = px["back hair"]
band = np.zeros((H, W), bool)
band[bottom - BAND + 1:] = True
# 服の左右の縁から EDGE 画素の内側だけ消す(縁の裏の髪は、体が横に揺れた時の穴埋めに残す)
from scipy import ndimage as ndi
EDGE = 120  # 2026-11-20: 髪の揺れの上限を 90px に広げたので 20 → 120(20 だと揺れた時に消した所が服の横からのぞいて穴に見えた)
inner = ndi.binary_erosion(tw >= 128, structure=np.ones((1, 2 * EDGE + 1), bool), border_value=0)
hidden = band & inner
bh[..., 3][hidden] = 0

# 2) いちばん下の半透明の行を全レイヤーで切る
for v in px.values():
    v[bottom:, :, 3] = 0

out = PSDImage.new("RGBA", (W, H))
for l in layers:
    a = px[l.name]
    ys, xs = np.nonzero(a[..., 3] > 0)
    if len(ys) == 0:
        continue
    t, b, le, r = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
    nl = PixelLayer.frompil(Image.fromarray(a[t:b, le:r]), out, l.name, int(t), int(le))
    nl.visible = l.visible
    out.append(nl)
out.save(dst)
print("bottom row", bottom, "hidden back-hair px removed", int(hidden.sum()), "->", dst)
