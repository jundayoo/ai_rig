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
from PIL import Image, ImageDraw, ImageFilter
from psd_tools import PSDImage

DEFAULT_PSD = "/Users/jun/dev/tools/comment_controller/character/parts-auto-v1/speaking-expression-hair-ready-v1.psd"
ROOT = Path(__file__).resolve().parent.parent
PAD = 2
UNDERLAP = 8
SAME_COLOR = 24 / 255
KEEP_OVERLAY = 20000
GROW = 60
SPLIT_GROUPS = ["front_hair_", "back_hair_"]


def over(top, bottom):
    """straight alpha の RGBA(0..1) を重ねる"""
    ta, ba = top[..., 3:4], bottom[..., 3:4]
    oa = ta + ba * (1 - ta)
    rgb = (top[..., :3] * ta + bottom[..., :3] * ba * (1 - ta)) / np.maximum(oa, 1e-6)
    return np.concatenate([rgb, oa], axis=-1)


def box_blur(a, r):
    """a: (H, W) か (H, W, C)。半径 r の箱ぼかしを 3 回(ガウスに近い)"""
    for _ in range(3):
        for ax in (0, 1):
            c = np.cumsum(np.insert(a, 0, 0, axis=ax), axis=ax)
            n = a.shape[ax]
            hi = np.clip(np.arange(n) + r + 1, 0, n)
            lo = np.clip(np.arange(n) - r, 0, n)
            a = (np.take(c, hi, axis=ax) - np.take(c, lo, axis=ax)) / (hi - lo).reshape([-1 if i == ax else 1 for i in range(a.ndim)])
    return a


def fill_from(px, valid, target, radii=(6, 14, 30, 60)):
    """target の画素を、valid な画素の色をぼかして埋める(不透明にする)。
    近くに valid が無い所は、半径を広げて遠くの色で埋める(埋め残しがあると継ぎ目の線になる)"""
    remaining = target.copy()
    src = px[..., :3].copy()
    for r in radii:
        w = box_blur(valid.astype(np.float32), r)
        col = box_blur(src * valid[..., None], r) / np.maximum(w[..., None], 1e-4)
        ok = remaining & (w > 0.08)
        px[ok, :3] = col[ok]
        px[ok, 3] = 1
        remaining &= ~ok


def solid_shape(alpha):
    """穴を埋めた形(外側から塗りつぶして届かない所は中)"""
    m = Image.fromarray(((alpha > 0.5) * 255).astype(np.uint8))
    m = ImageOps_expand(m)
    ImageDraw.floodfill(m, (0, 0), 128)
    return (np.asarray(m) != 128)[1:-1, 1:-1]


def ImageOps_expand(m):
    out = Image.new("L", (m.width + 2, m.height + 2), 0)
    out.paste(m, (1, 1))
    return out


def clean_eyes(base, ref):
    """瞳が動いた時に見える所をきれいにする。
    - 瞳: 中の欠け(下の白目の側に入っていたハイライトなど)を、元絵で見えている色で埋める = 瞳と一緒に動く
    - 白目: 瞳に隠れていた所は下塗りの継ぎ目(瞳の輪郭の点線)があるので、見えている白目の色を延ばして塗り直す"""
    by = {b["name"]: b for b in base}
    for side in ("l", "r"):
        iris, white = by.get(f"irides-{side}"), by.get(f"eyewhite-{side}")
        if not iris or not white:
            continue
        ia = iris["px"][..., 3]
        hole = solid_shape(ia) & (ia < 0.98)
        iris["px"][hole] = ref[hole]
        wa = white["px"][..., 3]
        shape = solid_shape(wa)
        under = np.asarray(Image.fromarray(((ia > 0) * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(11))) > 0
        # 瞳の縁の輪郭線は白目の側に入っていることがある。元絵で見えている色を瞳の側へ移す
        # (白に近い画素は白目のまま。瞳に入れると、動いた時に白い縁になる)
        ring = shape & under & (ia < 0.98) & ((1 - ref[..., :3]).max(axis=-1) > 0.2)
        iris["px"][ring] = ref[ring]
        # 白目の細い穴(瞳が動くとそこだけ抜けて縦の線に見える)を無くす:
        # 瞳の外で見えている穴は、元絵で見えている色のまま白目に入れる
        open_hole = shape & (wa < 0.98) & (ia < 0.98) & ~ring
        white["px"][open_hole] = ref[open_hole]
        white["px"][open_hole, 3] = 1
        # 瞳に隠れている所は下塗りの継ぎ目があるので、見えている白目の色を延ばして塗り直す
        target = shape & ((ia >= 0.98) | ring | (under & ~open_hole))
        fill_from(white["px"], shape & ~under & (wa >= 0.98), target)
        print(f"  目 {side}: 瞳の欠け {int(hole.sum())} 画素を埋めた / 白目 {int(target.sum())} 画素を塗り直した")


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

    # 拾い残しを焼き込む。
    # - 下の絵とほぼ同じ色(縁のにじみ)なら、その画素で一番上に見えているレイヤーへ
    # - 色が違う(= 上のレイヤーの下塗りが間違って被っている所の直し)なら、名前の親へ入れて、
    #   親より上のレイヤーのその画素を消す。首の下塗りの上に髪の画素を置く、のような所で、
    #   一番上へ入れると髪の画素が首と一緒に動いて欠片が残る
    big = []
    for rv in reviews:
        m = rv["px"][..., 3] > 0
        if not m.any():
            continue
        top = np.full((H, W), -1, np.int32)
        comp = np.zeros((H, W, 4), np.float32)
        for i, b in enumerate(base):
            top[b["px"][..., 3] > 0] = i
            comp = over(b["px"], comp)
        parent = by_name.get(rv["name"].split("__review")[0], by_name.get("front_hair_side_screen_left"))
        top[top < 0] = parent
        same = (np.abs(rv["px"][..., :3] - comp[..., :3]).max(axis=-1) < SAME_COLOR) & (comp[..., 3] >= 0.98)
        fix = m & ~same & (rv["px"][..., 3] >= 0.5)
        if int(fix.sum()) > KEEP_OVERLAY:
            # 大きな面の直し = 親(服)が、PSD では上にある後ろ髪より手前に来る所(フード)。
            # 後で、親の絵のその周りを後ろ髪のすぐ上に板として置く
            big.append((parent, fix.copy()))
        is_big = bool(big) and big[-1][0] == parent and big[-1][1] is not None and int(fix.sum()) > KEEP_OVERLAY
        soft = m & ~fix
        for i in np.unique(top[soft]):
            sel = soft & (top == i)
            base[i]["px"][sel] = over(rv["px"][sel], base[i]["px"][sel])
        base[parent]["px"][fix] = over(rv["px"][fix], base[parent]["px"][fix])
        cleared = 0
        # 大きな面は、上を消すのを板を置く時にやる(後ろ髪の、面に隠れる部分は残す)
        for b in ([] if is_big else base[parent + 1:]):
            hit = fix & (b["px"][..., 3] > 0)
            cleared += int(hit.sum())
            b["px"][hit] = 0
        print(f"  {rv['name']}: にじみ {int(soft.sum())} / 直し {int(fix.sum())}(上を消した {cleared})")

    # 手前に来る面: 親の絵(下塗りごと)を後ろ髪のすぐ上に板として置く。
    # 範囲は「元絵でその面が見えている所」+ その周り GROW px のうち上のレイヤーに隠れている所。
    # 見えている所だけで切ると、頭が動いた時に切り口が四角く見える
    at = max(i for i, b in enumerate(base) if b["name"].startswith("back_hair_")) + 1
    for parent, fix in big:
        covered = np.zeros((H, W), bool)
        for b in base[at:]:
            covered |= b["px"][..., 3] >= 0.98
        grown = np.asarray(Image.fromarray((fix * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(GROW * 2 + 1))) > 0
        full = base[parent]["px"]
        sel = (fix | (grown & covered)) & (full[..., 3] > 0)
        px = np.zeros_like(full)
        px[sel] = full[sel]
        for b in base[at:]:
            b["px"][fix & (b["px"][..., 3] > 0)] = 0
        base.insert(at, {"name": base[parent]["name"] + "__front", "visible": True, "px": px})
        at += 1

    clean_eyes(base, ref)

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
    import os
    if os.environ.get("DIFF_OUT"):
        ys, xs = np.nonzero(d >= 8)
        print("  差の範囲:", xs.min(), ys.min(), xs.max(), ys.max())
        x0, y0, x1, y1 = max(xs.min() - 20, 0), max(ys.min() - 20, 0), xs.max() + 20, ys.max() + 20
        row = np.concatenate([white(ref)[y0:y1, x0:x1], white(comp)[y0:y1, x0:x1], np.repeat((d[y0:y1, x0:x1, None] >= 8) * 1.0, 3, axis=2)], axis=1)
        Image.fromarray(np.round(row * 255).astype(np.uint8)).save(os.environ["DIFF_OUT"])

    layers = []
    for it in base + hidden:
        a = it["px"][..., 3]
        ys, xs = np.nonzero(a > 0)
        if len(xs) == 0:
            print(f"  空になったので書き出さない: {it['name']}")
            continue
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
