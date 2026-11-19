"""じゅんの髪 3 枚(source/hair/bangs.png・side.png・back.png)を、あい(models/ai2 の顔と服)に仮に載せた絵を作る。
使い方: uv run --with pillow --with numpy python tools/hair_trial.py 出力.png [置き方.json]"""
import json, sys
from pathlib import Path
import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
PLACE = json.loads((ROOT / "source/hair/placement.json").read_text()) if len(sys.argv) < 3 else json.loads(Path(sys.argv[2]).read_text())
m = json.loads((ROOT / "models/ai2/model.json").read_text())
W, H = m["canvas"]["w"], m["canvas"]["h"]
canvas = np.full((H, W, 3), 0.9, np.float32)


def put(img, x, y):
    h, w = img.shape[:2]
    ys, xs, ye, xe = max(y, 0), max(x, 0), min(y + h, H), min(x + w, W)
    if ye <= ys or xe <= xs:
        return
    s = img[ys - y:ye - y, xs - x:xe - x]
    canvas[ys:ye, xs:xe] = s[..., :3] + canvas[ys:ye, xs:xe] * (1 - s[..., 3:4])


def front_mask(shape, fr):
    """横の髪のうち体の手前に出す所: 頭の横(headY より上)と、顔の横から胸へ下りる内側の房。
    房の外側の縁は、左は lockLine の 2 点を結ぶ線・右はその左右反転。それより外と tipY より下は体の後ろ"""
    h, w = shape
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    (x0, y0), (x1, y1) = fr["lockLine"]
    line = x0 + (x1 - x0) * (yy - y0) / (y1 - y0)
    d = np.minimum(xx - line, (w - 1 - xx) - line)        # 線より内側なら正
    lock = np.clip(d / 6 + 0.5, 0, 1) * np.clip((fr["tipY"] - yy) / 8, 0, 1)
    head = np.clip((fr["headY"] - yy) / 30, 0, 1)
    return np.maximum(head, lock)


def hair(name, part=None):
    p = PLACE[name]
    a = np.asarray(Image.open(ROOT / f"source/hair/{name}.png").convert("RGBA"), np.float32) / 255
    if part == "front":
        a[..., 3] *= front_mask(a.shape[:2], p["front"])
    a[..., :3] *= a[..., 3:4]
    w, h = int(round(a.shape[1] * p["scale"])), int(round(a.shape[0] * p["scale"]))
    up = np.stack([np.asarray(Image.fromarray(a[..., c]).resize((w, h), Image.BICUBIC)) for c in range(4)], axis=-1).clip(0, 1)
    up[..., :3] = np.minimum(up[..., :3], up[..., 3:4])
    put(up, int(round(p["cx"] - w / 2)), int(round(p["top"] - p["srcTop"] * p["scale"])))


def layer(name):
    l = next(x for x in m["layers"] if x["name"] == name)
    im = np.asarray(Image.open(ROOT / "models/ai2" / l["file"]).convert("RGBA"), np.float32) / 255
    im[..., :3] *= im[..., 3:4]
    put(im, l["x"], l["y"])


hair("back")
hair("side")
for n_ in ["topwear", "neck", "face", "eyewhite-r", "irides-r", "eyelash-r", "eyewhite-l", "irides-l", "eyelash-l"]:
    layer(n_)
hair("side", "front")
hair("bangs")
Image.fromarray(np.round(canvas * 255).astype(np.uint8)).save(sys.argv[1])
