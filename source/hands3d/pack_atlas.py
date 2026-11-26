"""render_atlas.py が描いた絵を縮めて、形ごとに 1 枚へ詰める(アトラス)。ブラウザはこの絵から向きに合う 1 枚を選んで描く(runtime/hand3d.js)。

  uv run -q --with pillow --with numpy python source/hands3d/pack_atlas.py --model ai6 [--src source/hands3d/out/atlas] [--check]
出す物(models/<キャラ>/hand3d/):
  <形>.png      その形の全部の向きを並べた絵(右手。左手は実行時に左右を裏返す)
  hand3d.json   { scale: 絵の倍率(今の手の絵 = 1), shapes: { <形>: { file, size: [幅, 高さ], frames: [[a, x, y, w, h, cx, cy], …] } } }
                a = 向き(−1〜+1。0 = 手のひら正面・±1 = 手の甲。小さい順)・x y w h = 絵の中の四角(px)・cx cy = その四角の中の、手首の切り口の真ん中(px。リグの手首に置く点)
--check: 今の手の絵(models/<キャラ>/layers/hand_open_r.png)と、手のひら正面の 3D の絵を同じ位置に置いて比べる(大きさ・線の太さ・色・重なり)→ docs/qa/hand3d/atlas_measure.json・atlas_compare.png。
         rig.json の hand3d.wrist.r に書く値(3D の手首の切り口を置く画面の座標)も出す
"""
import argparse, glob, json, os
import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
PAD = 8          # 四角の間の余白(px。縮めて映す時に、となりの絵がにじまないように)


def shrink(im, f):
    """f 分の 1 に縮める(不透明度を掛けてから。透明な所の色がにじまない)"""
    a = np.array(im.convert("RGBA")).astype(np.float64)
    a[..., :3] *= a[..., 3:4] / 255.0
    H, W = a.shape[0] // f * f, a.shape[1] // f * f
    b = a[:H, :W].reshape(H // f, f, W // f, f, 4).mean((1, 3))
    al = np.maximum(b[..., 3:4], 1e-6) / 255.0
    b[..., :3] = np.clip(b[..., :3] / al, 0, 255)
    b[b[..., 3] < 0.5] = 0
    return Image.fromarray(b.round().astype("uint8"), "RGBA")


def pack(model, src):
    cfg = json.load(open(os.path.join(HERE, "atlas_shapes.json")))
    f = int(round(cfg["px"] / cfg["scale"]))
    assert abs(cfg["px"] / cfg["scale"] - f) < 1e-9, "px ÷ scale は整数にする(きれいに縮めるため)"
    out_dir = os.path.join(ROOT, "models", model, "hand3d")
    os.makedirs(out_dir, exist_ok=True)
    meta = {"scale": cfg["scale"], "shapes": {}}
    for nm in cfg["shapes"]:
        cells = []
        for p in sorted(glob.glob(os.path.join(src, f"{nm}_[0-9][0-9][0-9]_4x.png"))):
            info = json.load(open(p[:-7] + ".json"))
            im = shrink(Image.open(p), f)
            box = im.getbbox()
            cut = [v / f for v in info["wrist_cut_px_4x"]]
            cells.append((info["hand"]["rotX"], im.crop(box), cut[0] - box[0], cut[1] - box[1]))
        if not cells:
            raise SystemExit(f"{nm} の絵が {src} に無い(先に render_atlas.py)")
        cells.sort(key=lambda c: c[0])
        maxw = 2048
        x = y = rowh = 0
        W = 0
        frames = []
        for a, im, cx, cy in cells:
            if x + im.width + PAD > maxw:
                x, y, rowh = 0, y + rowh + PAD, 0
            frames.append([round(a, 6), x, y, im.width, im.height, round(cx, 2), round(cy, 2)])
            x += im.width + PAD
            rowh = max(rowh, im.height)
            W = max(W, x)
        sheet = Image.new("RGBA", (W, y + rowh), (0, 0, 0, 0))
        for (a, im, cx, cy), fr in zip(cells, frames):
            sheet.paste(im, (fr[1], fr[2]))
        sheet.save(os.path.join(out_dir, nm + ".png"), optimize=True)
        meta["shapes"][nm] = {"file": nm + ".png", "size": list(sheet.size), "frames": frames}
        print(nm, sheet.size, len(frames), "枚")
    with open(os.path.join(out_dir, "hand3d.json"), "w") as fo:
        json.dump(meta, fo, ensure_ascii=False, separators=(",", ":"))
    return meta


def line_width(a, skin=(254, 232, 224), line=(146, 84, 74)):
    """縦にまっすぐな外の縁で、線の太さ(px)。暗さ(肌 0 〜 線の芯 1)× 不透明度 を縁から内へ足す(post.py と同じ測り方)"""
    al = a[..., 3] / 255.0
    sk, ln = sum(skin), sum(line)
    dark = np.clip((sk - a[..., :3].sum(-1)) / (sk - ln), 0, 1.3) * al
    mask = al > 0.5
    H, W = mask.shape
    vals = []
    for side in (0, 1):
        edge = {}
        for y in range(H):
            xs = np.nonzero(mask[y])[0]
            if len(xs):
                edge[y] = xs[0] if side == 0 else xs[-1]
        for y, x in edge.items():
            if y - 2 not in edge or y + 2 not in edge or abs(int(edge[y - 2]) - int(edge[y + 2])) > 1:
                continue
            step = 1 if side == 0 else -1
            prof = [dark[y, x + step * k] if 0 <= x + step * k < W else 0.0 for k in range(-3, 11)]
            base = float(np.median(prof[-3:]))
            vals.append(sum(max(0.0, q - base) for q in prof[:-3]))
    return round(float(np.median(vals)), 2), len(vals)


def med_color(a, mask):
    return [int(v) for v in np.median(a[mask][:, :3], 0)]


def check(model, meta):
    L = os.path.join(ROOT, "models", model, "layers", "hand_open_r.png")
    ref = np.array(Image.open(L).convert("RGBA")).astype(np.float64)
    sc = meta["scale"]
    S = meta["shapes"]["open"]
    fr = min(S["frames"], key=lambda q: abs(q[0]))
    sheet = Image.open(os.path.join(ROOT, "models", model, "hand3d", S["file"])).convert("RGBA")
    cell = sheet.crop((fr[1], fr[2], fr[1] + fr[3], fr[2] + fr[4]))
    one = shrink(cell.crop((0, 0, cell.width // sc * sc, cell.height // sc * sc)), sc) if sc > 1 else cell
    cx, cy = fr[5] / sc, fr[6] / sc
    # 見本の絵のどこに切り口を置くと、いちばん重なるか(0.25px 刻みは無理なので 1px 刻み + 重なりで)
    best = None
    rm = ref[..., 3] > 128
    for oy in range(-4, 9):
        for ox in range(60, 140):
            can = np.zeros(ref.shape[:2], bool)
            x0, y0 = int(round(ox - cx)), int(round(oy - cy))
            a = np.array(one)[..., 3] > 128
            ys, xs = np.nonzero(a)
            ok = (ys + y0 >= 0) & (ys + y0 < can.shape[0]) & (xs + x0 >= 0) & (xs + x0 < can.shape[1])
            can[ys[ok] + y0, xs[ok] + x0] = True
            iou = (can & rm).sum() / max(1, (can | rm).sum())
            if best is None or iou > best[0]:
                best = (iou, ox, oy, x0, y0)
    iou, ox, oy, x0, y0 = best
    ours = np.zeros_like(ref)
    o = np.array(one).astype(np.float64)
    h, w = min(o.shape[0], ref.shape[0] - y0), min(o.shape[1], ref.shape[1] - x0)
    ours[max(0, y0):y0 + h, max(0, x0):x0 + w] = o[max(0, -y0):h, max(0, -x0):w]
    lay = next(l for l in json.load(open(os.path.join(ROOT, "models", model, "model.json")))["layers"] if l["name"] == "hand_open-r")
    hh = lambda a: int(np.ptp(np.nonzero((a[..., 3] > 128).any(1))[0]) + 1)
    ww = lambda a, y: int((a[y, :, 3] > 128).sum())
    inner = lambda a: (a[..., 3] > 250) & (a[..., 1] > 225)
    shade = lambda a: (a[..., 3] > 250) & (a[..., 1] > 205) & (a[..., 1] < 222)
    line = lambda a: (a[..., 3] > 250) & (a[..., 1] < 150)
    rep = {
        "what": "今の 2D の開いた手(hand_open_r.png)と、3D の手のひら正面(アトラスの open・a = 0 を等倍に縮めた物)を同じ位置に置いて測った",
        "silhouette_iou": round(float(iou), 4),
        "height_px": {"ref": hh(ref), "ours": hh(ours)},
        "width_px": {f"y{y}": {"ref": ww(ref, y), "ours": ww(ours, y)} for y in (12, 28, 80, 150)},
        "line_width_px": {"ref": line_width(ref)[0], "ours": line_width(ours)[0], "how": "縦にまっすぐな外の縁で、暗さ(肌 0 〜 線の芯 1)× 不透明度 を縁から内へ足した px(行の中央値。post.py と同じ)"},
        "color": {k: {"ref": med_color(ref, f(ref)), "ours": med_color(ours, f(ours))} for k, f in (("skin", inner), ("shade", shade), ("line", line))},
        "wrist_in_ref_px": [ox, oy],
        "rig_hand3d_wrist_r": [lay["x"] + ox, lay["y"] + oy],
    }
    # 真横(向き ±0.5)の厚み: 手首の切り口から下へ(見本の y と同じ数え方)の行の幅(等倍の px)と、手のひら正面の同じ行の幅に対する割合
    def side_width(shape, ang, y):
        Sx = meta["shapes"][shape]
        f = min(Sx["frames"], key=lambda q: abs(q[0] - ang))
        im = np.array(Image.open(os.path.join(ROOT, "models", model, "hand3d", Sx["file"])).convert("RGBA").crop((f[1], f[2], f[1] + f[3], f[2] + f[4])))
        r = int(round(f[6] + (y - oy) * sc))
        return round(float((im[max(0, min(im.shape[0] - 1, r)), :, 3] > 128).sum()) / sc, 1)
    rep["thickness_px"] = {"how": "真横(向き −0.5 / +0.5)の絵の、その行の幅(等倍の px。線込み)。pct = 手のひら正面(向き 0)の y80 の幅に対する %",
                           **{sh: {f"y{y}": [side_width(sh, -0.5, y), side_width(sh, 0.5, y)] for y in (12, 50, 65, 80, 100, 150)} for sh in ("open", "flat")}}
    front = side_width("open", 0.0, 80)
    rep["thickness_px"]["palm_front_width_y80"] = front
    rep["thickness_px"]["pct_of_palm_width"] = {f"y{y}": round(100 * max(rep["thickness_px"]["open"][f"y{y}"]) / front, 1) for y in (50, 65, 80, 100)}
    for k, v in rep["color"].items():
        v["diff"] = [v["ours"][i] - v["ref"][i] for i in range(3)]
    qa = os.path.join(ROOT, "docs", "qa", "hand3d")
    os.makedirs(qa, exist_ok=True)
    json.dump(rep, open(os.path.join(qa, "atlas_measure.json"), "w"), ensure_ascii=False, indent=1)
    # 並べた絵: 今の 2D | 3D(等倍)| 重ねた差、白と濃い色の上・下の段は 4 倍
    R = Image.fromarray(ref.astype("uint8"), "RGBA")
    O = Image.fromarray(ours.astype("uint8"), "RGBA")
    d = np.zeros_like(ref)
    am, bm = ref[..., 3] > 128, ours[..., 3] > 128
    d[am & bm] = (200, 200, 200, 255); d[am & ~bm] = (230, 60, 60, 255); d[~am & bm] = (60, 90, 230, 255)
    D = Image.fromarray(d.astype("uint8"), "RGBA")
    W, H = R.size
    Z = 3
    sheet = Image.new("RGBA", (4 * W * Z + 50, 10 + H + 10 + H * Z + 10), (255, 255, 255, 255))
    for bi, bg in enumerate([(255, 255, 255, 255), (0x23, 0x23, 0x2b, 255)]):
        x0 = 10 + bi * (2 * W * Z + 20)
        for i, im in enumerate((R, O, D)):                     # 上の段: 等倍(今の 2D・3D・重なり = 灰 両方 / 赤 2D だけ / 青 3D だけ)
            tile = Image.new("RGBA", (W, H), bg); tile.alpha_composite(im); sheet.paste(tile, (x0 + i * (W + 10), 10))
        for i, im in enumerate((R, O)):                        # 下の段: 3 倍(今の 2D・3D)
            tile = Image.new("RGBA", (W, H), bg); tile.alpha_composite(im)
            sheet.paste(tile.resize((W * Z, H * Z), Image.NEAREST), (x0 + i * (W * Z + 5), 20 + H))
    sheet.convert("RGB").save(os.path.join(qa, "atlas_compare.png"))
    print(json.dumps(rep, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="ai6")
    ap.add_argument("--src", default=os.path.join(HERE, "out", "atlas"))
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--check-only", action="store_true", help="詰め直さずに、今のアトラスで比べるだけ")
    a = ap.parse_args()
    if a.check_only:
        check(a.model, json.load(open(os.path.join(ROOT, "models", a.model, "hand3d", "hand3d.json"))))
    else:
        m = pack(a.model, a.src)
        if a.check:
            check(a.model, m)
