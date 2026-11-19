"""あい(腰から上)のパーツを作る: See-through(本家・960)の PSD を土台に、補修して models/ai3 に書き出す。

補修の順番(じゅん 2026-11-19「まずパーツを補修して完璧に」):
 1. 解像度を戻す: See-through の出力は 960x960。パーツの形は See-through の物を使い、
    元の絵で見えている画素は、じゅんの元の絵(1312x1199)の色に置き換える。隠れていた所は See-through の絵のまま。

使い方:
  uv run --with psd-tools --with pillow --with numpy --with scipy python tools/build_ai3.py [--debug DIR]
"""
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image
from psd_tools import PSDImage
from scipy import ndimage as ndi

ROOT = Path(__file__).resolve().parent.parent
PSD = ROOT / "source/seethrough/ai_waist_960.psd"
SRC = ROOT / "source/ai_waist_jun.png"          # じゅんの元の絵(透過・粒を消した物)
OUT = ROOT / "models/ai3"
PAD = 2
# 元の絵の色を上から戻すか。戻すと解像度は上がるが、形のずれた所で継ぎ目(ギザギザ)が出る。
# じゅん 2026-11-20「補修なしが一番綺麗」→ 既定は戻さない(See-through の絵をそのまま使う)
RESTORE_SOURCE = "--restore-source" in sys.argv
MODIFIED = {"face"}   # 手を入れたパーツ(おでこの影)。それ以外は See-through の画素のまま
EDGE_KEEP = 2.5      # 境目からこの画素数までは See-through の絵のまま
EDGE_FEATHER = 4.0   # そこからこの幅で元の絵の色へつなぐ
HARMONIZE_SIGMA = 24  # 色合わせのぼかしの幅
MISMATCH = (0.16, 0.30)  # 元の絵と See-through の色の差がこの範囲で、元の絵 → See-through に切り替える
FOREHEAD_CLEAR = 14   # 前髪の縁からこの画素数までは、影の無い肌にする(前髪が揺れても影の形が見えない)
FOREHEAD_FADE = 60    # そこからこの幅で、奥の影の色へつなぐ
DEBUG = Path(sys.argv[sys.argv.index("--debug") + 1]) if "--debug" in sys.argv else None


def resize(a, size, method=Image.LANCZOS):
    """straight alpha の RGBA(0..1) を、色のにじみが出ないよう premultiplied で拡大縮小する"""
    pm = a.copy()
    pm[..., :3] *= pm[..., 3:4]
    up = np.stack([np.asarray(Image.fromarray(pm[..., c]).resize(size, method)) for c in range(4)], axis=-1).clip(0, 1)
    up[..., :3] = np.where(up[..., 3:4] > 1e-4, up[..., :3] / np.maximum(up[..., 3:4], 1e-4), 0).clip(0, 1)
    return up


def main():
    src = np.asarray(Image.open(SRC).convert("RGBA"), np.float32) / 255
    H, W = src.shape[:2]
    side = max(W, H)
    ox, oy = (side - W) // 2, (side - H) // 2          # See-through は正方形に余白を足してから縮めている
    psd = PSDImage.open(PSD)
    names, L = [], {}
    NATIVE = {}   # See-through が出した画素そのまま(拡大も加工もしない)
    K = side / psd.size[0]
    for layer in psd.descendants():
        if layer.is_group():
            continue
        im = layer.topil()
        if im is None:
            continue
        full = Image.new("RGBA", psd.size, (0, 0, 0, 0))
        full.paste(im.convert("RGBA"), (layer.bbox[0], layer.bbox[1]))
        NATIVE[layer.name] = (im.convert("RGBA"), layer.bbox)
        up = resize(np.asarray(full, np.float32) / 255, (side, side))
        L[layer.name] = up[oy:oy + H, ox:ox + W].copy()
        names.append(layer.name)

    # 1) 見えている画素は元の絵の色へ。「見えている」= その画素で一番上にあるパーツ
    top = np.full((H, W), -1, np.int32)
    for i, n in enumerate(names):
        top[L[n][..., 3] > 0.5] = i
    comp = np.zeros((H, W, 3), np.float32)
    for n in names:
        a = L[n]
        comp = a[..., :3] * a[..., 3:4] + comp * (1 - a[..., 3:4])
    diff = np.abs(comp - src[..., :3]).max(axis=-1)
    inside = src[..., 3] > 0.98
    print(f"See-through を重ねた絵と元の絵の差(元の絵の中): 平均 {diff[inside].mean() * 255:.1f} / 95% 点 {np.percentile(diff[inside], 95) * 255:.1f}")
    stats = {}
    for i, n in enumerate(names):
        if not RESTORE_SOURCE:
            break
        a = L[n]
        own = (top == i) & (src[..., 3] > 0.5)
        # 別のパーツとの境目の近くは、元の絵の画素に相手の線(瞳の輪郭・髪の縁など)が混ざっている。
        # そこは See-through の絵(パーツ単体で描かれていて混ざりが無い)を残し、境目から離れるほど元の絵の色にする
        # 混ざるのは「自分より上のパーツ」との境目だけ(上のパーツの線が、下の自分の画素に乗っている)。
        # 自分が上にいる境目は、元の絵の画素が自分の縁そのものなので、端まで元の絵を使う
        other = top > i
        dist = ndi.distance_transform_edt(~other) if other.any() else np.full((H, W), 99.0)
        w = np.clip((dist - EDGE_KEEP) / EDGE_FEATHER, 0, 1) * own
        # 色合わせ: See-through の絵は元の絵と色味が少し違う。見えている所での差(元の絵 − See-through)を
        # 大きくぼかして、隠れていた所の色にも足す。見えていた所と隠れていた所の間に色の段差が出ないようにする
        st = a[..., :3].copy()
        core = (w > 0.99).astype(np.float32)
        if core.sum() > 50:
            den = ndi.gaussian_filter(core, HARMONIZE_SIGMA)
            field = np.stack([ndi.gaussian_filter((src[..., c] - st[..., c]) * core, HARMONIZE_SIGMA) for c in range(3)], axis=-1) / np.maximum(den[..., None], 1e-4)
            conf = np.clip(den * 6, 0, 1)[..., None]
            st = (st + field * conf).clip(0, 1)
        # 元の絵の色が、See-through が描いたこのパーツの色と大きく違う画素は、形の縁がずれて別のパーツの色が
        # 入っている所(髪に肌・顔に髪の輪郭・毛先にまつ毛の黒など)。そこは See-through の色を使う
        soft = np.stack([ndi.gaussian_filter(src[..., c], 0.8) for c in range(3)], axis=-1)
        dif = np.abs(soft - st).max(axis=-1)
        agree = 1 - np.clip((dif - MISMATCH[0]) / (MISMATCH[1] - MISMATCH[0]), 0, 1)
        agree = ndi.minimum_filter(agree, 3)
        w = w * agree
        a[..., :3] = src[..., :3] * w[..., None] + st * (1 - w[..., None])
        stats[n] = {"visible": int(own.sum()), "hidden": int(((a[..., 3] > 0.5) & ~own).sum())}
    print(json.dumps(stats, ensure_ascii=False))

    # 2) おでこ: 前髪の下に隠れた肌に、前髪の形のギザギザした影が描かれている。前髪が揺れると影だけ残るので、
    #    隠れている所の色を大きくぼかして、なだらかな影にする
    face, fh = L["face"], L["front hair"]
    fmask = face[..., 3] > 0.5
    under = (fh[..., 3] > 0.3) & fmask
    under = ndi.binary_dilation(under, iterations=3) & fmask       # 髪の縁の影の線も含める
    # 触るのは「おでこ」だけ: 目より上で、顔の輪郭から離れた内側。顔の横の髪の下(ほお・耳の前・あごの線)は触らない
    # (最初は髪の下を全部塗り替えていて、耳の下であごの輪郭線を消していた。じゅん 2026-11-20「耳の下がおかしい」)
    yy_, _ = np.mgrid[0:H, 0:W]
    eye_top = min(int(np.nonzero(L[n_][..., 3] > 0.3)[0].min()) for n_ in ("eyelash-l", "eyelash-r"))
    forehead = (yy_ < eye_top + 6) & ndi.binary_erosion(fmask, iterations=10)
    under &= forehead
    vis = fmask & ~under
    # 見えている肌の色を顔全体へ延ばした物(一番近い見えている肌の色 → ぼかす)。髪の縁の線は拾わないよう、縁から少し離れた肌だけを元にする
    lum_f = face[..., :3].mean(axis=-1)
    seed = vis & (ndi.distance_transform_edt(~under) > 6) & (lum_f > 0.8) & ndi.binary_erosion(fmask, iterations=8)   # 輪郭の濃い線は元にしない
    idx = ndi.distance_transform_edt(~seed, return_distances=False, return_indices=True)
    near = face[idx[0], idx[1], :3]
    fm = fmask.astype(np.float32)
    den = ndi.gaussian_filter(fm, 9)
    ext = np.stack([ndi.gaussian_filter(near[..., c] * fm, 9) for c in range(3)], axis=-1) / np.maximum(den[..., None], 1e-4)
    # 髪の下の影の色は 1 色にする(前髪の形のむらを残さない)
    shade = np.median(face[under & ndi.binary_erosion(fmask, iterations=8), :3], axis=0)
    # 髪の縁から FOREHEAD_CLEAR px までは影の無い肌、そこから奥へ向かって影の色へなだらかに
    depth = ndi.distance_transform_edt(under)
    t = np.clip((depth - FOREHEAD_CLEAR) / FOREHEAD_FADE, 0, 1)
    t = (t * t * (3 - 2 * t))[..., None]
    new = ext * (1 - t) + shade * t
    face[under, :3] = new[under]
    # 見えている肌のうち、前髪の縁の近くに残った細い線(髪の毛の縁のにじみ)を、まわりの肌の色で消す
    close = vis & forehead & (ndi.distance_transform_edt(~under) <= 14)
    stray = close & (np.abs(face[..., :3] - ext).max(axis=-1) > 0.045)
    stray = ndi.binary_dilation(stray, iterations=1) & close
    face[stray, :3] = ext[stray]
    print(f"  おでこ: 髪の縁の近くの細い線 {int(stray.sum())} 画素を肌の色で消した")
    print(f"  おでこ: 前髪の下 {int(under.sum())} 画素をなだらかにした")

    # 4) 閉じ目と開いた口: 補修済みのパーツで組んだ「髪なしの顔」(source/expr/base_nohair.png)を元に、
    #    Codex に描かせた絵(eyes_closed.png / mouth_open.png)から、変わった所だけをパーツにする
    info = json.loads((ROOT / "source/expr/base_nohair.json").read_text())
    bx0, by0, bx1, by1 = info["box"]
    bw, bh = bx1 - bx0, by1 - by0
    base = np.asarray(Image.open(ROOT / "source/expr/base_nohair.png").convert("RGB").resize((bw, bh), Image.LANCZOS), np.float32) / 255

    def gen(name):
        g = np.asarray(Image.open(ROOT / f"source/expr/{name}.png").convert("RGB").resize((bw, bh), Image.LANCZOS), np.float32) / 255
        # 位置合わせ(上下左右のずれだけ)。目と口を除いた顔の下半分で比べる
        lum_b, lum_g = base.mean(axis=-1), g.mean(axis=-1)
        m = np.zeros((bh, bw), bool)
        m[int(bh * 0.15):int(bh * 0.95), int(bw * 0.1):int(bw * 0.9)] = True
        for n_ in ("eyelash-l", "eyelash-r", "mouth"):
            ys_, xs_ = np.nonzero(L[n_][..., 3] > 0.3)
            m[max(ys_.min() - by0 - 25, 0):ys_.max() - by0 + 45, max(xs_.min() - bx0 - 25, 0):xs_.max() - bx0 + 25] = False
        best = (9.0, 0, 0)
        for dy in range(-5, 6):
            for dx in range(-5, 6):
                e = float(np.abs(lum_b - np.roll(lum_g, (dy, dx), axis=(0, 1)))[m].mean())
                if e < best[0]:
                    best = (e, dx, dy)
        g = np.roll(g, (best[2], best[1]), axis=(0, 1))
        # 色味のずれ(全体)を元の顔に合わせる
        g = (g + np.median((base - g)[m], axis=0)).clip(0, 1)
        print(f"  {name}: ずれ dx={best[1]} dy={best[2]} 誤差 {best[0] * 255:.1f}")
        full = np.zeros((H, W, 3), np.float32)
        full[by0:by1, bx0:bx1] = g
        return full

    g_closed, g_open = gen("eyes_closed"), gen("mouth_open")
    base_full = np.zeros((H, W, 3), np.float32)
    base_full[by0:by1, bx0:bx1] = base
    skin = L["face"][..., :3]
    extra = {}
    for side in ("l", "r"):
        zone = np.zeros((H, W), bool)
        for n_ in (f"eyelash-{side}", f"eyewhite-{side}", f"irides-{side}"):
            zone |= L[n_][..., 3] > 0.2
        zone = ndi.binary_dilation(zone, iterations=14) & (L["face"][..., 3] > 0.5)
        d = np.abs(g_closed - skin).max(axis=-1)
        ink = zone & (d > 0.07)
        ink = ndi.binary_opening(ink, iterations=1) | (zone & (d > 0.2))
        lay = np.zeros((H, W, 4), np.float32)
        lay[ink, :3] = g_closed[ink]
        lay[..., 3][ink] = np.clip((d[ink] - 0.07) / 0.12, 0, 1)
        extra[f"eye_closed-{side}"] = lay
        ys_ = np.nonzero(lay[..., 3] > 0.6)[0]
        print(f"  閉じ目 {side}: {int(ink.sum())} 画素 / 線の高さ y={int(np.median(ys_)) if len(ys_) else -1}")
    ys_, xs_ = np.nonzero(L["mouth"][..., 3] > 0.2)
    mz = np.zeros((H, W), bool)
    mz[ys_.min() - 30:ys_.max() + 70, xs_.min() - 30:xs_.max() + 30] = True
    mz &= L["face"][..., 3] > 0.5
    d = np.abs(g_open - base_full).max(axis=-1)
    mm = mz & (d > 0.06)
    lab, k = ndi.label(mm)
    if k:
        sizes = ndi.sum(mm, lab, range(1, k + 1))
        mm = lab == 1 + int(np.argmax(sizes))
    mm = ndi.binary_fill_holes(ndi.binary_dilation(mm, iterations=1)) & mz
    lay = np.zeros((H, W, 4), np.float32)
    lay[mm, :3] = g_open[mm]
    lay[..., 3] = np.clip(ndi.distance_transform_edt(mm) / 2.5, 0, 1)
    extra["mouth_open"] = lay
    ys_ = np.nonzero(mm)[0]
    print(f"  開いた口: {int(mm.sum())} 画素 / y={int(ys_.min())}〜{int(ys_.max())}")
    for k_, v in extra.items():
        L[k_] = v
    # 描く順: 閉じ目はまつ毛の後、開いた口は閉じ口の後(どちらも前髪より下)
    i = names.index("front hair")
    names[i:i] = ["eye_closed-r", "eye_closed-l", "mouth_open"]
    hidden = {"eye_closed-r", "eye_closed-l", "mouth_open"}

    if DEBUG:
        DEBUG.mkdir(parents=True, exist_ok=True)
        comp2 = np.full((H, W, 3), 0.9, np.float32)
        for n in names:
            if n in hidden:
                continue
            a = L[n]
            comp2 = a[..., :3] * a[..., 3:4] + comp2 * (1 - a[..., 3:4])
        Image.fromarray(np.round(comp2 * 255).astype(np.uint8)).save(DEBUG / "composite.png")
        base = np.full((H, W, 3), 0.9, np.float32)
        Image.fromarray(np.round((src[..., :3] * src[..., 3:4] + base * (1 - src[..., 3:4])) * 255).astype(np.uint8)).save(DEBUG / "source.png")
        mg = np.zeros((H, W, 3), np.float32) + np.array([1, 0, 1], np.float32)
        for n in names:
            a = L[n]
            Image.fromarray(np.round((a[..., :3] * a[..., 3:4] + mg * (1 - a[..., 3:4])) * 255).astype(np.uint8)).save(DEBUG / f"layer_{n.replace(' ', '_')}.png")

    (OUT / "layers").mkdir(parents=True, exist_ok=True)
    meta = []
    for n in names:
        fname = f"layers/{n.replace(' ', '_')}.png"
        if n in NATIVE and n not in MODIFIED and not RESTORE_SOURCE:
            # 手を入れていないパーツは、See-through の画素をそのまま書き出す。置く位置と大きさだけキャンバスの座標で指定する
            im, (bx0, by0, bx1, by1) = NATIVE[n]
            padded = Image.new("RGBA", (im.width + PAD * 2, im.height + PAD * 2), (0, 0, 0, 0))
            padded.paste(im, (PAD, PAD))
            padded.save(OUT / fname, optimize=True)
            meta.append({"name": n.replace(" ", "_"), "file": fname, "x": round((bx0 - PAD) * K - ox, 3), "y": round((by0 - PAD) * K - oy, 3),
                         "w": round(padded.width * K, 3), "h": round(padded.height * K, 3), "visible": True, "opacity": 1.0, "untouched": True})
            continue
        a = L[n]
        ys, xs = np.nonzero(a[..., 3] > 0)
        x0, x1, y0, y1 = xs.min(), xs.max() + 1, ys.min(), ys.max() + 1
        img = Image.fromarray(np.round(a[y0:y1, x0:x1] * 255).astype(np.uint8), "RGBA")
        padded = Image.new("RGBA", (img.width + PAD * 2, img.height + PAD * 2), (0, 0, 0, 0))
        padded.paste(img, (PAD, PAD))
        padded.save(OUT / fname, optimize=True)
        meta.append({"name": n.replace(" ", "_"), "file": fname, "x": int(x0) - PAD, "y": int(y0) - PAD,
                     "w": padded.width, "h": padded.height, "visible": not n.startswith("eye_closed"), "opacity": 1.0})
    (OUT / "model.json").write_text(json.dumps({"schema": "ai-rig-model.v1", "source": "see-through 960 + 元の絵", "canvas": {"w": W, "h": H},
                                                "pad": PAD, "layers": meta}, ensure_ascii=False, indent=1))
    print(f"wrote {len(meta)} layers -> {OUT}")


if __name__ == "__main__":
    main()
