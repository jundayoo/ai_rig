#!/usr/bin/env python3
"""パーカーの紐 2 本を topwear から別のレイヤーに切り出す(揺らすため)。

export_model.py で書き出したモデルに後から掛ける。元の PSD は触らない。
- layers/string_r.png / string_l.png(キャンバスで見て左が r、右が l)を作り、model.json の topwear の直後に足す
- topwear.png の紐の跡は、行ごとに左右の服の色でつないで埋める(紐がずれても二重に見えない)
- 紐の根元(フードの穴)より上は topwear に残す
もう一度掛ける時は export_model.py からやり直す(切り出し済みなら止まる)。

  uv run --with pillow --with numpy python tools/split_strings.py models/<キャラ>
"""
import json, sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageFilter

# topwear の中の座標での箱 (x0, y0, x1, y1)。y0 = フードの穴のすぐ下
BOXES = {"string-r": (226, 132, 272, 360), "string-l": (349, 132, 395, 360)}
BRIGHT = 85   # 服(黒)より明るい画素を紐の芯とみなす
GROW = 6      # 芯から広げる幅(暗い縁取りと影を含める)
PAD = 3       # 埋める時に、跡の外側のどれだけ離れた画素の色を使うか


def main(model_dir):
    d = Path(model_dir)
    model = json.loads((d / "model.json").read_text())
    names = [l["name"] for l in model["layers"]]
    if any(n in names for n in BOXES):
        sys.exit("もう切り出してあります。export_model.py で書き出し直してから掛けてください")
    ti = names.index("topwear")
    top = model["layers"][ti]
    path = d / top["file"]
    im = np.array(Image.open(path).convert("RGBA")).astype(np.float32)
    out_layers = []
    for name, (x0, y0, x1, y1) in BOXES.items():
        sub = im[y0:y1, x0:x1]
        core = (sub[..., :3].max(axis=2) > BRIGHT) & (sub[..., 3] > 128)
        m = Image.fromarray((core * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(GROW * 2 + 1))
        hard = np.array(m) > 0
        hard[0] = core[0]  # 根元の行は芯だけ(穴の縁を巻き込まない)
        soft = np.array(Image.fromarray((hard * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(0.8))).astype(np.float32) / 255
        soft = np.maximum(soft, core)  # 芯は必ず不透明
        # 紐のレイヤー: 元の画素 × なめらかな縁
        s = sub.copy()
        s[..., 3] *= soft
        ys, xs = np.nonzero(s[..., 3] > 2)
        bx0, bx1, by0, by1 = xs.min(), xs.max() + 1, ys.min(), ys.max() + 1
        file = f"layers/{name.replace('-', '_')}.png"
        Image.fromarray(s[by0:by1, bx0:bx1].round().astype(np.uint8)).save(d / file)
        out_layers.append({"name": name, "file": file, "x": top["x"] + x0 + int(bx0), "y": top["y"] + y0 + int(by0),
                           "w": int(bx1 - bx0), "h": int(by1 - by0), "visible": True, "opacity": 1.0})
        # 跡を埋める: 行ごとに、跡の左右の外(PAD 離れた所)の色を直線でつなぐ
        fill = np.array(Image.fromarray((hard * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(3))) > 0
        for y in range(sub.shape[0]):
            cols = np.nonzero(fill[y])[0]
            if not len(cols):
                continue
            a, b = max(cols.min() - PAD, 0), min(cols.max() + PAD, sub.shape[1] - 1)
            t = np.linspace(0, 1, b - a + 1)[:, None]
            sub[y, a:b + 1] = sub[y, a] * (1 - t) + sub[y, b] * t
        # 縦に少しなじませる(行ごとの筋を消す)。跡の中だけ
        blur = np.array(Image.fromarray(sub.round().astype(np.uint8)).filter(ImageFilter.GaussianBlur(1.5))).astype(np.float32)
        sub[fill] = blur[fill]
        im[y0:y1, x0:x1] = sub
    Image.fromarray(im.round().astype(np.uint8)).save(path)
    model["layers"][ti + 1:ti + 1] = out_layers
    (d / "model.json").write_text(json.dumps(model, ensure_ascii=False, indent=1) + "\n")
    for l in out_layers:
        print(l)


if __name__ == "__main__":
    main(sys.argv[1])
