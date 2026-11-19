"""PSD -> models/<name>/layers/*.png + model.json

使い方:
  uv run --with psd-tools --with pillow --with numpy python tools/export_psd.py [PSD] [出力フォルダ]

- model.json の layers は PSD の下から上の順 = 描く順
- 非表示のレイヤー(差分)も書き出す。visible で区別する
- `<名前>__review`(拾い残しの画素)は別レイヤーにせず、その画素で一番上に見えている
  レイヤーの絵に焼き込む。点々の画素を別の板で動かすと、ずれた時に線になって残るため。
  何もしない状態の絵は元と同じになる(最後に差を数えて出す)
- 分割した髪(前髪 5 本・後ろ髪 3 つ)は、切り口を UNDERLAP px だけ隣の下に延ばす
  (別々に揺れた時に切り口が開いて線にならないように)
- 各レイヤーは bbox で切り出し、周りに PAD px の透明の縁を付ける
"""
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter
from psd_tools import PSDImage

DEFAULT_PSD = "/Users/jun/dev/tools/comment_controller/character/parts-auto-v1/speaking-expression-hair-ready-v1.psd"
ROOT = Path(__file__).resolve().parent.parent
PAD = 2
UNDERLAP = 8
SPLIT_GROUPS = ["front_hair_", "back_hair_"]


def over(top, bottom):
    """straight alpha の RGBA(0..1) を重ねる"""
    ta, ba = top[..., 3:4], bottom[..., 3:4]
    oa = ta + ba * (1 - ta)
    rgb = (top[..., :3] * ta + bottom[..., :3] * ba * (1 - ta)) / np.maximum(oa, 1e-6)
    return np.concatenate([rgb, oa], axis=-1)


def main():
    psd_path = Path(sys.argv[1] if len(sys.argv) > 1 else DEFAULT_PSD)
    out = Path(sys.argv[2]) if len(sys.argv) > 2 else ROOT / "models" / "ai"
    (out / "layers").mkdir(parents=True, exist_ok=True)
    psd = PSDImage.open(psd_path)
    W, H = psd.size

    items = []  # 下から上
    for layer in psd.descendants():
        if layer.is_group():
            continue
        x0, y0, x1, y1 = layer.bbox
        if x1 <= x0 or y1 <= y0:
            continue
        full = np.zeros((H, W, 4), np.float32)
        img = np.asarray(layer.topil().convert("RGBA"), np.float32) / 255
        cx0, cy0, cx1, cy1 = max(x0, 0), max(y0, 0), min(x1, W), min(y1, H)
        full[cy0:cy1, cx0:cx1] = img[cy0 - y0:cy1 - y0, cx0 - x0:cx1 - x0]
        full[..., 3] *= layer.opacity / 255
        items.append({"name": layer.name, "visible": bool(layer.visible), "px": full})

    # 手本: 表示レイヤーを PSD の順に重ねた絵
    ref = np.zeros((H, W, 4), np.float32)
    for it in items:
        if it["visible"]:
            ref = over(it["px"], ref)

    base = [it for it in items if it["visible"] and "__review" not in it["name"]]
    reviews = [it for it in items if it["visible"] and "__review" in it["name"]]
    hidden = [it for it in items if not it["visible"]]
    by_name = {it["name"]: i for i, it in enumerate(base)}

    # 拾い残しを、その画素で一番上に見えているレイヤーへ焼き込む
    for rv in reviews:
        m = rv["px"][..., 3] > 0
        if not m.any():
            continue
        top = np.full((H, W), -1, np.int32)
        for i, b in enumerate(base):
            top[b["px"][..., 3] > 0] = i
        parent = by_name.get(rv["name"].split("__review")[0], by_name.get("front_hair_side_screen_left"))
        top[top < 0] = parent
        for i in np.unique(top[m]):
            sel = m & (top == i)
            base[i]["px"][sel] = over(rv["px"][sel], base[i]["px"][sel])

    # 分割した髪の切り口を隣の下へ延ばす
    for prefix in SPLIT_GROUPS:
        group = [b for b in base if b["name"].startswith(prefix)]
        union = np.zeros((H, W, 4), np.float32)
        for b in group:
            union = over(b["px"], union)
        solid = union[..., 3] >= 0.98
        new = []
        for b in group:
            mask = Image.fromarray(((b["px"][..., 3] > 0) * 255).astype(np.uint8))
            grown = np.asarray(mask.filter(ImageFilter.MaxFilter(UNDERLAP * 2 + 1))) > 0
            px = b["px"].copy()
            sel = grown & solid
            px[sel] = union[sel]
            new.append(px)
        for b, px in zip(group, new):
            b["px"] = px

    # 何もしない状態が手本と同じか
    comp = np.zeros((H, W, 4), np.float32)
    for b in base:
        comp = over(b["px"], comp)
    white = lambda a: a[..., :3] * a[..., 3:4] + (1 - a[..., 3:4])
    d = np.abs(white(comp) - white(ref)).max(axis=-1) * 255
    print(f"neutral diff: >=8 が {int((d >= 8).sum())} 画素 ({(d >= 8).mean() * 100:.4f}%), 最大 {d.max():.1f}")

    layers = []
    for it in base + hidden:
        a = it["px"][..., 3]
        ys, xs = np.nonzero(a > 0)
        x0, x1, y0, y1 = xs.min(), xs.max() + 1, ys.min(), ys.max() + 1
        img = Image.fromarray(np.round(it["px"][y0:y1, x0:x1] * 255).astype(np.uint8), "RGBA")
        padded = Image.new("RGBA", (img.width + PAD * 2, img.height + PAD * 2), (0, 0, 0, 0))
        padded.paste(img, (PAD, PAD))
        fname = f"layers/{it['name']}.png"
        padded.save(out / fname, optimize=True)
        layers.append({
            "name": it["name"], "file": fname,
            "x": int(x0) - PAD, "y": int(y0) - PAD, "w": padded.width, "h": padded.height,
            "visible": it["visible"], "opacity": 1.0,
        })
    keep = {Path(l["file"]).name for l in layers}
    for f in (out / "layers").glob("*.png"):
        if f.name not in keep:
            f.unlink()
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
