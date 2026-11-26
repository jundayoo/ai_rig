"""緑の地(#00FF00)で生成した手の絵の一覧から、手を 1 つずつ透過の絵に切り出す(合図で出す手の仕草の手: ほっぺの手 cheek・合わせた手の片方 press)。
元: source/hands/acts_hand_sheet_green.png(Codex の無料生成。見本 source/hands/acts_hand_ref.png の手を、同じ向きで 3 つ並べた物)
出す物: source/hands/hand_cheek_left.png・hand_press_left.png(左手・指が上・手首が下 = kf_arms.py hand に渡す形)
やっている事: 緑との混ざりをほどく → 縁の 1px を削る(線の外側が地と混ざって、くすんだ緑の縁取りになる)→ 輪郭の線を茶色で引き直す(ほかの手の絵と同じ見た目)
使い方(リポジトリの根で): uv run -q --with pillow --with numpy --with scipy python tools/kf_handkey.py
この後: AI_RIG_MODEL=<キャラ> … tools/kf_arms.py hand --name cheek --art source/hands/hand_cheek_left.png --side r|l --after <最後のレイヤー> --height 180(press は --height 190)
"""
import numpy as np, sys
from PIL import Image
from scipy import ndimage as ndi
src = np.asarray(Image.open('source/hands/acts_hand_sheet_green.png').convert('RGB'), np.float32)
R, G, B = src[..., 0], src[..., 1], src[..., 2]
ex = G - np.maximum(R, B)
# 緑の地 (0,255,0) との混ざりをほどく: 絵の色は G − max(R,B) がおよそ −40(肌 −35・線 −80)。a = 絵の割合
a = np.clip(1 - (ex + 40) / 295, 0, 1)
a = np.where(a > 0.96, 1, np.where(a < 0.08, 0, a))
bg = np.float32([0, 255, 0])
out = np.clip((src - (1 - a[..., None]) * bg) / np.maximum(a[..., None], 0.05), 0, 255)
out[..., 1] = np.minimum(out[..., 1], np.maximum(out[..., 0], out[..., 2]))       # 残った緑のにじみを取る
# 縁の 1px(地の緑と混ざった線の外側 = くすんだ緑の縁取りになる)は削り、縁から 3px までの色は、その内側(線の色)で置き換える
solid = a > 0.5
inner = ndi.binary_erosion(solid, iterations=3)
ii = ndi.distance_transform_edt(~inner, return_distances=False, return_indices=True)
band = solid & ~ndi.binary_erosion(solid, iterations=2)
keep = out.copy(); fill = out[ii[0], ii[1]]
out = np.where((~ndi.binary_erosion(solid, iterations=3))[..., None], fill, keep)
a = ndi.gaussian_filter(ndi.binary_erosion(solid, iterations=1).astype(np.float32), 0.7)
# 輪郭の線を引き直す(ほかの手の絵と同じ、茶色の細い線。緑の地で作った絵は、外の線が地と混ざって消える): 縁から 3px を線の色へ
sol1 = ndi.binary_erosion(solid, iterations=1)
dist = ndi.distance_transform_edt(sol1)
w = (np.clip(1 - (dist - 3) / 4.0, 0, 1) * 0.9)[..., None]
out = out * (1 - w) + np.float32([150, 82, 66]) * w
rgba = np.dstack([out, a * 255]).astype(np.uint8)
W = rgba.shape[1]
def cell(x0, x1, name, flip=False, rows=None):
    c = rgba[:, x0:x1].copy()
    lab, n = ndi.label(c[..., 3] > 128); big = lab == 1 + int(np.argmax(ndi.sum(c[..., 3] > 128, lab, range(1, n + 1))))
    c[..., 3] = np.where(ndi.binary_dilation(big, iterations=2), c[..., 3], 0)
    ys, xs = np.where(big); c = c[ys.min() - 4:ys.max() + 5, xs.min() - 4:xs.max() + 5]
    if rows: c = c[:rows]
    if flip: c = c[:, ::-1]
    Image.fromarray(c, 'RGBA').save(name); print(name, c.shape)
cell(0, 560, 'source/hands/hand_cheek_left.png', flip=True, rows=624)      # 見本の「ほっぺの手」(右手)を左右反転 = 左手の絵
cell(560, 980, 'source/hands/hand_press_left.png', rows=694)               # 合わせた手の、画面の右の手(= 左手)
