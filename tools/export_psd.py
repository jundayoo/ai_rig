"""PSD -> models/<name>/layers/*.png + model.json

使い方:
  uv run --with psd-tools --with pillow python tools/export_psd.py [PSD] [出力フォルダ]

- 各レイヤーを bbox で切り出し、周りに PAD px の透明の縁を付けて PNG にする
  (メッシュを曲げた時に縁の画素が引き伸ばされないように)
- model.json の layers は PSD の下から上の順 = 描く順
- 非表示のレイヤー(差分)も書き出す。visible で区別する
"""
import json
import sys
from pathlib import Path

from PIL import Image
from psd_tools import PSDImage

DEFAULT_PSD = "/Users/jun/dev/tools/comment_controller/character/parts-auto-v1/speaking-expression-hair-ready-v1.psd"
ROOT = Path(__file__).resolve().parent.parent
PAD = 2


def main():
    psd_path = Path(sys.argv[1] if len(sys.argv) > 1 else DEFAULT_PSD)
    out = Path(sys.argv[2]) if len(sys.argv) > 2 else ROOT / "models" / "ai"
    (out / "layers").mkdir(parents=True, exist_ok=True)
    psd = PSDImage.open(psd_path)
    W, H = psd.size
    layers = []
    for layer in psd.descendants():
        if layer.is_group():
            continue
        x0, y0, x1, y1 = layer.bbox
        if x1 <= x0 or y1 <= y0:
            continue
        img = layer.topil().convert("RGBA")
        padded = Image.new("RGBA", (img.width + PAD * 2, img.height + PAD * 2), (0, 0, 0, 0))
        padded.paste(img, (PAD, PAD))
        fname = f"layers/{layer.name}.png"
        padded.save(out / fname, optimize=True)
        layers.append({
            "name": layer.name,
            "file": fname,
            "x": x0 - PAD,
            "y": y0 - PAD,
            "w": padded.width,
            "h": padded.height,
            "visible": bool(layer.visible),
            "opacity": round(layer.opacity / 255, 4),
        })
    model = {
        "schema": "ai-rig-model.v1",
        "source": psd_path.name,
        "canvas": {"w": W, "h": H},
        "pad": PAD,
        "layers": layers,
    }
    (out / "model.json").write_text(json.dumps(model, ensure_ascii=False, indent=1))
    print(f"wrote {len(layers)} layers -> {out}")


if __name__ == "__main__":
    main()
