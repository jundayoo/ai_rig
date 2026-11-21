"""See-through の PSD を、sinsin さんの still2rig WebUI(Anime2.5DRig の名前)で動く形にする。
- 左右に分かれたレイヤー(eyelash-l / -r など)を 1 枚にまとめて名前を付け直す
- 閉じ目(eye_close)と開いた口(mouth_open)を足す。絵は models/ai3 で作った物(1312x1199 の座標)を 960 に戻して使う
- 今の口(閉じた笑顔)は mouth_close にする
使い方: to_anime25.py <入力.psd> <出力.psd> [--eye-close <絵.png>] [--mouth-open <絵.png>]
  --eye-close / --mouth-open: 閉じ目・開いた口の絵(PSD と同じ大きさのキャンバスの RGBA の PNG。その部品だけが描いてあり、ほかは透明)。
  新しいキャラはこれを渡す(Codex の無料生成で、顔の絵から閉じ目・開いた口を描いてもらい、その部品だけを切り出す)。
  渡さない時は、あい用の models/ai3 の絵を使う(あい専用)
"""
import sys
from pathlib import Path
import numpy as np
from PIL import Image
from psd_tools import PSDImage
from psd_tools.api.layers import PixelLayer

ROOT = Path(__file__).resolve().parents[1]
AI3 = ROOT / "models/ai3"
SRC_W, SRC_H = 1312, 1199          # models/ai3 のキャンバス(元の絵の大きさ)

ARGS = sys.argv[1:]
OPT = {}
for flag in ("--eye-close", "--mouth-open"):
    if flag in ARGS:
        i = ARGS.index(flag); OPT[flag] = ARGS[i + 1]; del ARGS[i:i + 2]
src, dst = ARGS[0], ARGS[1]
p = PSDImage.open(src)
W, H = p.size
K = max(SRC_W, SRC_H) / W           # ai3 の座標 = PSD の座標 * K - (ox, oy)
OX, OY = (max(SRC_W, SRC_H) - SRC_W) // 2, (max(SRC_W, SRC_H) - SRC_H) // 2


def full(l):
    c = np.zeros((H, W, 4), np.uint8)
    a = np.array(l.topil().convert("RGBA"))
    c[l.top:l.top + a.shape[0], l.left:l.left + a.shape[1]] = a
    return c


def given(flag):
    """引数で渡された絵(PSD と同じ大きさのキャンバスの RGBA)"""
    a = np.array(Image.open(OPT[flag]).convert("RGBA"))
    if a.shape[:2] != (H, W):
        raise SystemExit(f"{flag} の絵の大きさ {a.shape[1]}x{a.shape[0]} が、PSD の {W}x{H} と違う")
    return a


def over(a, b):
    """b を a の上に重ねる(同じ種類の左右なので重なりはほぼ無い)"""
    af, bf = a.astype(np.float32) / 255, b.astype(np.float32) / 255
    al = bf[..., 3:] + af[..., 3:] * (1 - bf[..., 3:])
    rgb = (bf[..., :3] * bf[..., 3:] + af[..., :3] * af[..., 3:] * (1 - bf[..., 3:])) / np.maximum(al, 1e-6)
    return (np.concatenate([rgb, al], 2) * 255 + 0.5).astype(np.uint8)


def from_ai3(name, keep_dark=False):
    """models/ai3 のレイヤーを PSD のキャンバスに戻す(premultiplied で縮めて縁を濁らせない)"""
    meta = {m["name"]: m for m in __import__("json").loads((AI3 / "model.json").read_text())["layers"]}[name]
    im = np.asarray(Image.open(AI3 / meta["file"]).convert("RGBA"), np.float32) / 255
    if keep_dark:
        # 閉じ目の絵には目の横に肌の切れ端が付いている → 肌より暗い所(まつ毛の線・まぶたの線)だけ残す
        lum = im[..., :3].mean(2)
        im[..., 3] *= np.clip((0.9 - lum) / 0.1, 0, 1)
    pm = np.concatenate([im[..., :3] * im[..., 3:], im[..., 3:]], 2)
    chans = []
    # 出力 (X, Y) → ai3 のレイヤー内の (u, v) = (X*K - OX - x, Y*K - OY - y)
    aff = (K, 0, -OX - meta["x"], 0, K, -OY - meta["y"])
    for c in range(4):
        ch = Image.fromarray(pm[..., c]).transform((W, H), Image.AFFINE, aff, resample=Image.BILINEAR)
        chans.append(np.asarray(ch, np.float32))
    out = np.stack(chans, 2)
    rgb = out[..., :3] / np.maximum(out[..., 3:], 1e-6)
    return (np.concatenate([rgb, out[..., 3:]], 2).clip(0, 1) * 255 + 0.5).astype(np.uint8)


L = {l.name: full(l) for l in p if not l.is_group()}
pair = lambda n: over(L[f"{n}-r"], L[f"{n}-l"])

order = [
    ("back hair", L["back hair"]),
    ("topwear", L["topwear"]),
    ("neck", L["neck"]),
    ("ears", pair("ears")),
    ("face", L["face"]),
    ("eyewhite", pair("eyewhite")),
    ("irides", pair("irides")),
    ("eyelash", pair("eyelash")),
    ("eye_close", given("--eye-close") if "--eye-close" in OPT else over(from_ai3("eye_closed-r", True), from_ai3("eye_closed-l", True))),
    ("eyebrow", pair("eyebrow")),
    ("nose", L["nose"]),
    ("mouth_close", L["mouth"]),
    ("mouth_open", given("--mouth-open") if "--mouth-open" in OPT else from_ai3("mouth_open")),
    ("front hair", L["front hair"]),
]

out = PSDImage.new("RGBA", (W, H))
for name, a in order:
    ys, xs = np.nonzero(a[..., 3] > 0)
    t, b, le, r = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
    out.append(PixelLayer.frompil(Image.fromarray(a[t:b, le:r]), out, name, int(t), int(le)))
    print(f"{name:12s} bbox ({le},{t})-({r},{b})")
out.save(dst)
print("->", dst)
