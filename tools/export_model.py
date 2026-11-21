"""still2rig 用に組んだ PSD(ai-st960-expr.psd)を、自作ツール(runtime/puppet.js)のモデルに書き出す。
使い方: export_model.py <入力.psd> <出力フォルダ(models/<キャラ>)>
- レイヤーは PSD の並びのまま 1 枚ずつ PNG に(縁に 2px の余白)
- eye_close は左右で別々に閉じるので、顔の中心で 2 枚に分ける(eye_close-l = 画面の右側)
"""
import json
import sys
from pathlib import Path
import numpy as np
from PIL import Image
from psd_tools import PSDImage

PAD = 2
src, dst = sys.argv[1], Path(sys.argv[2])
p = PSDImage.open(src)
W, H = p.size
(dst / "layers").mkdir(parents=True, exist_ok=True)


def full(l):
    c = np.zeros((H, W, 4), np.uint8)
    a = np.asarray(l.topil().convert("RGBA"))
    c[l.top:l.top + a.shape[0], l.left:l.left + a.shape[1]] = a
    return c


face = next(l for l in p if l.name == "face")
fa = full(face)[..., 3]
cx = int(round(np.average(np.nonzero(fa > 128)[1])))

items = []
for l in p:
    a = full(l)
    if l.name == "eye_close":
        r, lft = a.copy(), a.copy()
        r[:, cx:] = 0        # 画面の左側 = 本人の右目
        lft[:, :cx] = 0
        items += [("eye_close-r", r), ("eye_close-l", lft)]
    else:
        items.append((l.name, a))

meta = []
for name, a in items:
    ys, xs = np.nonzero(a[..., 3] > 0)
    if not len(ys):
        continue
    t, b, le, r = max(ys.min() - PAD, 0), min(ys.max() + 1 + PAD, H), max(xs.min() - PAD, 0), min(xs.max() + 1 + PAD, W)
    fn = f"layers/{name.replace(' ', '_')}.png"
    Image.fromarray(a[t:b, le:r]).save(dst / fn)
    meta.append({"name": name, "file": fn, "x": int(le), "y": int(t), "w": int(r - le), "h": int(b - t), "visible": True, "opacity": 1.0})
(dst / "model.json").write_text(json.dumps({"schema": "ai-rig-model.v1", "source": Path(src).name, "canvas": {"w": W, "h": H}, "pad": PAD, "layers": meta}, ensure_ascii=False, indent=1))
print("face center x", cx, "->", dst, [m["name"] for m in meta])
