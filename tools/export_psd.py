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


def fill_smooth(px, valid, target, iters=600):
    """target を、まわりの valid の色からなめらかにつなぐ(熱が広がるように平均をくり返す)。
    ぼかしで埋めるより縞が出ない。valid でも target でもない画素は計算に入れない"""
    ys, xs = np.nonzero(target)
    if len(xs) == 0:
        return
    y0, y1, x0, x1 = max(ys.min() - 3, 0), ys.max() + 4, max(xs.min() - 3, 0), xs.max() + 4
    v, t = valid[y0:y1, x0:x1], target[y0:y1, x0:x1]
    col = px[y0:y1, x0:x1, :3].copy()
    use = (v | t).astype(np.float32)
    # 出だしは広いぼかしで(収束を速くする)
    w = box_blur(v.astype(np.float32), 12)
    start = box_blur(col * v[..., None], 12) / np.maximum(w[..., None], 1e-4)
    far = v.any() and col[v].mean(axis=0)
    col[t] = np.where(w[t][:, None] > 1e-3, start[t], far)
    for _ in range(iters):
        c = col * use[..., None]
        num = np.zeros_like(col)
        den = np.zeros(use.shape, np.float32)
        for dy, dx in ((0, 1), (0, -1), (1, 0), (-1, 0)):
            num += np.roll(c, (dy, dx), axis=(0, 1))
            den += np.roll(use, (dy, dx), axis=(0, 1))
        new = num / np.maximum(den[..., None], 1e-4)
        col[t] = new[t]
    px[y0:y1, x0:x1, :3][t] = col[t]
    px[y0:y1, x0:x1, 3][t] = 1


def solid_shape(alpha, close=3):
    """穴を埋めた形。close px 太らせてから外側を塗りつぶし、届かない所を中とする
    (1px の斜めの隙間で外とつながった穴も埋まる)。最後に同じだけ細らせる"""
    m = Image.fromarray(((alpha > 0.5) * 255).astype(np.uint8))
    pad = close + 2
    big = Image.new("L", (m.width + pad * 2, m.height + pad * 2), 0)
    big.paste(m, (pad, pad))
    big = big.filter(ImageFilter.MaxFilter(close * 2 + 1))
    ImageDraw.floodfill(big, (0, 0), 128)
    inside = Image.fromarray(((np.asarray(big) != 128) * 255).astype(np.uint8)).filter(ImageFilter.MinFilter(close * 2 + 1))
    return (np.asarray(inside) > 0)[pad:-pad, pad:-pad] | (alpha > 0.5)


def grow(mask, r):
    return np.asarray(Image.fromarray((mask * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(r * 2 + 1))) > 0


def clean_eyes(base, ref):
    """目を、瞳が動いても崩れない絵に作り直す(何もしない状態の見た目は変えない)。
    - 白目: 穴の無い 1 枚の形にする。瞳の外で見えている所は元絵のまま。瞳に隠れていた所は、
      見えている白目の色(白〜灰色だけ。輪郭の濃い色は混ぜない)を延ばして塗る
    - 瞳: 中の欠け(下の層に入っていたハイライトなど)と、縁の濃い輪郭線を元絵から瞳へ入れる = 一緒に動く
    - 白目より上の層(まつ毛など)に紛れた、瞳の輪郭の青い点は瞳へ移す"""
    by = {b["name"]: b for b in base}
    order = [b["name"] for b in base]
    lum = ref[..., :3].mean(axis=-1)
    sat = ref[..., :3].max(axis=-1) - ref[..., :3].min(axis=-1)
    for side in ("l", "r"):
        iris, white = by.get(f"irides-{side}"), by.get(f"eyewhite-{side}")
        if not iris or not white:
            continue
        ia, wa = iris["px"][..., 3], white["px"][..., 3]
        shape = solid_shape(wa)
        iris_shape = solid_shape(ia, 2)
        near = grow(iris_shape, 5)
        # 瞳の輪郭の色 = 濃い青
        outline = (lum < 0.5) & (ref[..., 2] > ref[..., 0] + 0.04)
        # 瞳より上の層に紛れた輪郭の点を瞳へ
        moved = 0
        for name in order[order.index(iris["name"]) + 1:]:
            if not name.startswith(("eyelash", "eyebrow", "nose", "mouth")):
                continue
            up = by[name]
            dots = box_blur((up["px"][..., 3] > 0).astype(np.float32), 2) < 0.45
            hit = shape & near & outline & dots & (up["px"][..., 3] > 0) & (ia < 0.98)
            # まつ毛そのもの(黒〜茶)は青くないので outline に入らない
            iris["px"][hit] = ref[hit]
            up["px"][hit] = 0
            moved += int(hit.sum())
        ia = iris["px"][..., 3]
        # 元絵でその画素に見えているのが瞳より上の層(まつ毛・前髪)なら、瞳には入れない
        above = np.zeros(ia.shape, bool)
        for name in order[order.index(iris["name"]) + 1:]:
            above |= by[name]["px"][..., 3] >= 0.5
        hole = iris_shape & (ia < 0.98) & ~above
        iris["px"][hole] = ref[hole]
        bluish = ref[..., 2] > ref[..., 0] + 0.04
        ring = shape & near & ~iris_shape & (bluish | (lum < 0.45)) & ~above
        iris["px"][ring] = ref[ring]
        covered = iris_shape | ring
        # 白目: 瞳の外は元絵の見た目のまま 1 枚に
        outside = shape & ~covered
        fix = outside & (wa < 0.98)
        white["px"][fix] = ref[fix]
        white["px"][fix, 3] = 1
        # 瞳に隠れる所と、瞳の近くに残った輪郭色の画素を塗り直す
        # 瞳のまわり 5px の帯は、縁のにじみが点線になって残るので丸ごと塗り直す
        # まつ毛の裏へ白目を 6px 延ばす(瞳が動いた時、まつ毛との境目に白目の縁のギザギザが出ないように)
        lash = by.get(f"eyelash-{side}")
        under_lash = grow(shape, 6) & ~shape & (lash["px"][..., 3] >= 0.9) if lash else np.zeros_like(shape)
        shape = shape | under_lash
        target = shape & (covered | near | under_lash)
        valid = outside & ~target & (lum > 0.55) & (sat < 0.2)
        fill_smooth(white["px"], valid, target)
        print(f"  目 {side}: 瞳へ移した輪郭 {int(ring.sum()) + moved} / 瞳の欠け {int(hole.sum())} / 白目の穴 {int(fix.sum())} / 白目の塗り直し {int(target.sum())}")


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
    if os.environ.get("DIFF_OUT") and (d >= 8).any():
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
