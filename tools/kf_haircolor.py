#!/usr/bin/env python3
"""髪の色替え(毛先グラデ)。形・透明度・網は元のモデルのまま、髪の層の色だけを高さで替える(F73)。

  python3 tools/kf_haircolor.py apply   # 元のモデル(src)の髪の層を読んで、色替えした層を dst に書く
  python3 tools/kf_haircolor.py check   # 生成の見本と、色替え後の正面の色を高さごとに並べる(要: numpy・pillow)
  python3 tools/kf_haircolor.py apply wave                       # ウェーブ + グラデ(F76): ai5 の髪の層から ai10 の層を書く
  python3 tools/kf_haircolor.py compare <ai8 の正面> <ai10 の正面> <ai6 の正面> <ai5 の正面>   # ai8 と ai10 の髪の色を高さごとに比べる(差の最大 12 まで)

色の決め方: 画素の明るさ ÷ 元の金髪の基準の明るさ = 陰の濃さ。茶色の基準 × 陰の濃さ で茶色にする(陰・線・照りは残る)。
高さ(絵の全体の座標。休みの姿)で y0 → y1 の間を smoothstep で混ぜる(赤・緑・青ごとに区間を変える)。層の絵に焼くので、髪が揺れても毛先について行く。
数字は source/hairgrad/gen_tipgrad.png(じゅんが選んだ案 D)を測って決めた。
"""
import sys, json, pathlib
import numpy as np
from PIL import Image

ROOT = pathlib.Path(__file__).resolve().parent.parent
CFG = {
    "src": "ai6", "dst": "ai8",
    "layers": ["back hair", "front long-l", "front long-r"],
    # 茶色が始まる高さ・茶色になりきる高さ(赤・緑・青ごと)。案 D は青が先に抜けて、途中が橙に寄る(同じ高さで混ぜると途中がくすんだ。差 40)
    "y0": [600, 545, 480], "y1": [860, 835, 820],
    "blonde": [248, 204, 160],            # 元の金髪の平均(案 D と同じ所)
    "brown": [137, 69, 43],               # 案 D の毛先の平均
}
# ウェーブ + グラデ(ai10、F76)。ai8 と同じ色の乗り方にするため、色と高さは CFG のまま。
# ai5 でも高さ 431 より下の髪は全部この 3 層(前髪は 431・三つ編みは 282 まで)で、どの層も絵の下の端(960)より下まで届く(ai6 と同じ)。
# ai5 の金髪の平均は ai6 と明るさの差 1.5 以内(高さ 330〜960 の 5 段)なので、金髪の基準も同じ
CFGS = {"ai8": CFG, "wave": {**CFG, "src": "ai5", "dst": "ai10"}}


def lum(c):
    return c[..., 0] * 0.299 + c[..., 1] * 0.587 + c[..., 2] * 0.114


def recolor(rgba, top, cfg):
    a = rgba.astype(np.float64)
    rgb = a[..., :3]
    h = a.shape[0]
    y = top + np.arange(h)[:, None]
    y0, y1 = np.array(cfg["y0"], float), np.array(cfg["y1"], float)
    t = np.clip((y[..., None] - y0) / (y1 - y0), 0, 1)
    t = t * t * (3 - 2 * t)
    shade = lum(rgb) / lum(np.array(cfg["blonde"], float))
    brown = np.array(cfg["brown"], float)[None, None, :] * shade[..., None]
    # 照り(基準より明るい所)は白へ寄せずに、茶色の明るい色へ(上限 255)
    out = rgb * (1 - t) + np.clip(brown, 0, 255) * t
    a[..., :3] = out
    return np.clip(a + 0.5, 0, 255).astype(np.uint8)


def apply(cfg=CFG):
    model = json.load(open(ROOT / "models" / cfg["dst"] / "model.json"))
    done = 0
    for l in model["layers"]:
        if l["name"] not in cfg["layers"]:
            continue
        src = ROOT / "models" / cfg["src"] / l["file"]
        im = np.asarray(Image.open(src).convert("RGBA"))
        out = recolor(im, l["y"], cfg)
        Image.fromarray(out, "RGBA").save(ROOT / "models" / cfg["dst"] / l["file"])
        diff = np.abs(out.astype(int) - im.astype(int))
        print(f"{l['name']}: 透明度の差 {diff[..., 3].max()} / 色の差の最大 {diff[..., :3].max()}")
        done += 1
    if done != len(cfg["layers"]):
        sys.exit(f"層が足りない: {done}/{len(cfg['layers'])}")


def check(front_path, cfg=CFG):
    """色替え後の正面(撮った絵)と見本(案 D)の髪の色を、高さごとに並べる。差の最大を返す"""
    d = np.asarray(Image.open(ROOT / "source/hairgrad/gen_tipgrad.png").convert("RGB").resize((960, 960), Image.LANCZOS)).astype(float)
    o = np.asarray(Image.open(ROOT / "source/hairgrad/base_front.png").convert("RGB")).astype(float)
    f = np.asarray(Image.open(front_path).convert("RGB")).astype(float)
    model = json.load(open(ROOT / "models" / cfg["src"] / "model.json"))
    A = np.zeros((960, 960))
    for l in model["layers"]:
        if l["name"] in cfg["layers"]:
            al = np.asarray(Image.open(ROOT / "models" / cfg["src"] / l["file"]))[..., 3]
            y1, x1 = min(960, l["y"] + al.shape[0]), min(960, l["x"] + al.shape[1])
            A[l["y"]:y1, l["x"]:x1] = np.maximum(A[l["y"]:y1, l["x"]:x1], al[:y1 - l["y"], :x1 - l["x"]])
    hairy = (A > 200) & (o[..., 0] > 200) & (o[..., 2] < 190) & (o[..., 0] - o[..., 2] > 40)
    worst = 0
    print("高さ  見本(案D)          色替え後          差")
    for y in range(300, 960, 30):
        m = hairy[y:y + 30]
        if m.sum() < 50:
            continue
        dd, ff = d[y:y + 30][m].mean(0), f[y:y + 30][m].mean(0)
        e = float(np.abs(dd - ff).max())
        worst = max(worst, e)
        print(f"{y:4d}  {dd.round().astype(int)}  {ff.round().astype(int)}  {e:5.1f}")
    print(f"差の最大 {worst:.1f}(基準 25 まで)")
    return worst


def hairmask(front_src, cfg):
    """元のモデル(色替え前)の正面で、色替えする層が見えている金髪の所"""
    o = np.asarray(Image.open(front_src).convert("RGB")).astype(float)
    model = json.load(open(ROOT / "models" / cfg["src"] / "model.json"))
    A = np.zeros((960, 960))
    for l in model["layers"]:
        if l["name"] in cfg["layers"]:
            al = np.asarray(Image.open(ROOT / "models" / cfg["src"] / l["file"]))[..., 3]
            y1, x1 = min(960, l["y"] + al.shape[0]), min(960, l["x"] + al.shape[1])
            A[l["y"]:y1, l["x"]:x1] = np.maximum(A[l["y"]:y1, l["x"]:x1], al[:y1 - l["y"], :x1 - l["x"]])
    return (A > 200) & (o[..., 0] > 200) & (o[..., 2] < 190) & (o[..., 0] - o[..., 2] > 40)


def compare(f8, f10, f6, f5):
    """ai8(毛先グラデ)と ai10(ウェーブ + グラデ)の正面の髪の色を、高さごとに並べる。髪の所は色替え前の正面(ai6・ai5)で決める"""
    a = np.asarray(Image.open(f8).convert("RGB")).astype(float)
    b = np.asarray(Image.open(f10).convert("RGB")).astype(float)
    ma, mb = hairmask(f6, CFGS["ai8"]), hairmask(f5, CFGS["wave"])
    worst = 0
    print("高さ  ai8(毛先グラデ)     ai10(ウェーブ+グラデ)  差")
    for y in range(300, 960, 30):
        m1, m2 = ma[y:y + 30], mb[y:y + 30]
        if m1.sum() < 50 or m2.sum() < 50:
            continue
        aa, bb = a[y:y + 30][m1].mean(0), b[y:y + 30][m2].mean(0)
        e = float(np.abs(aa - bb).max())
        worst = max(worst, e)
        print(f"{y:4d}  {aa.round().astype(int)}  {bb.round().astype(int)}  {e:5.1f}")
    print(f"差の最大 {worst:.1f}(基準 12 まで)")
    return worst


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "apply":
        apply(CFGS[sys.argv[2]] if len(sys.argv) > 2 else CFG)
    elif cmd == "compare":
        sys.exit(0 if compare(*sys.argv[2:6]) <= 12 else 1)
    elif cmd == "check":
        sys.exit(0 if check(sys.argv[2]) <= 25 else 1)
    else:
        sys.exit(__doc__)
