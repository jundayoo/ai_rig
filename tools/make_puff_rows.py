"""ai4 の angry のほっぺの膨らみ(expressions.angry.puff.rows)を作る。
顔(layers/face.png)の輪郭の幅を行ごとに測り、頬の上(cy)からあごの先までを 1 つの楕円の弧にする幅を目標にする。
じゅん「顎がとがりすぎ」「ほっぺもとがりすぎ」(2026-11-20): 押す量を山の形で決めると、頬に角・あごに V が出た。
rows = [[y, 中心 x, 元の半分の幅, 目標の半分の幅], ...]。puppet.js が行の間を補間し、顔の中は横に伸ばし、外(耳)は同じだけずらす。
  python3 tools/make_puff_rows.py [cy] [a_add] [tip]   # 既定 335 0 14
"""
import json
import sys
from pathlib import Path
import kf_model
import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
M = kf_model.DIR
cy = float(sys.argv[1]) if len(sys.argv) > 1 else 335   # 弧の始まり(ここより上は変えない)
a_add = float(sys.argv[2]) if len(sys.argv) > 2 else 0   # 頬の一番広い所をさらに広げる量
tip = float(sys.argv[3]) if len(sys.argv) > 3 else 14    # あごの先(一番下の行)の目標の半分の幅

L = {l["name"]: l for l in json.load(open(M / "model.json"))["layers"]}["face"]
a = np.array(Image.open(M / L["file"]))[..., 3] > 128

def edge(y):
    row = np.nonzero(a[int(y) - L["y"]])[0]
    l, r = row.min() + L["x"], row.max() + L["x"] + 1
    return (l + r) / 2, (r - l) / 2

tipy = max(y for y in range(L["y"], L["y"] + a.shape[0]) if a[y - L["y"]].any())
c0, hw_c = edge(cy)
A = hw_c + a_add
# あごの先の行で幅が tip になるように楕円の縦の半径を決める
B = (tipy - cy) / np.sqrt(1 - min(tip / A, 0.99) ** 2)
rows = []
for y in list(range(int(cy) - 15, tipy + 1, 3)) + [tipy]:
    cx, hw = edge(y)
    if y <= cy:
        tgt = hw + a_add * max(0, 1 - (cy - y) / 15)  # 上の 15px でなだらかに入る
    else:
        tgt = max(hw, A * np.sqrt(max(0, 1 - ((y - cy) / B) ** 2)))
    rows.append([y, round(cx, 1), round(hw, 1), round(float(tgt), 1)])
rows.append([tipy + 3, rows[-1][1], 0, 0])

p = M / "rig.json"
rig = json.load(open(p))
rig["expressions"]["angry"]["puff"] = {"rows": rows}
rig["_puffDoc"] = ("expressions.<名前>.puff.rows: ほっぺの膨らみ。[[y, 中心 x, 元の半分の幅, 目標の半分の幅], ...](tools/make_puff_rows.py で作る)。"
                   "layers の puff: true の部品(顔・頬の赤み・耳)を、行ごとに顔の中は横に伸ばし、輪郭の外(耳)は同じだけずらす。表情の重みで混ぜる。"
                   "輪郭を 1 つの楕円の弧にして、頬の角とあごの V を出さない")
json.dump(rig, open(p, "w"), ensure_ascii=False, indent=1)
for r in rows: print(r)
