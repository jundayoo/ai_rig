"""あい(腰から上)のモデルを組む: models/ai2/layers/*.png + model.json

素材(source/s2r/):
- ai-waist-w.psd   sinsin さんの still2rig-psd(Codex の画像生成の道)が作った PSD。髪・服・首・耳はここから使う
- p2_bald.png      同じ道具が途中で描いた「髪を全部取った顔」。顔はここから使う(元絵の 1.635 倍で、目が大きい)
- eyes_closed.png / mouth_open.png   p2_bald.png を元に Codex に描かせた閉じ目・開いた口(位置は同じ)
- landmarks.json / requests.json     道具が記録した目・口の位置と、p2 が元絵のどこを切り抜いた物か

キャンバスは p2 の縮尺(元絵の K 倍)。PSD のレイヤーは K 倍に拡大して載せる。

使い方:
  uv run --with psd-tools --with pillow --with numpy --with scipy python tools/build_ai2.py [--debug DIR]
"""
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image
from psd_tools import PSDImage
from scipy import ndimage as ndi

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "source" / "s2r"
OUT = ROOT / "models" / "ai2"
PAD = 2
DEBUG = Path(sys.argv[sys.argv.index("--debug") + 1]) if "--debug" in sys.argv else None


def load_rgba(path):
    return np.asarray(Image.open(path).convert("RGBA"), np.float32) / 255


def lum(a):
    return a[..., :3].mean(axis=-1)


def sat(a):
    return a[..., :3].max(axis=-1) - a[..., :3].min(axis=-1)


def largest(mask, seed=None):
    lab, n = ndi.label(mask)
    if n == 0:
        return mask
    if seed is not None and lab[seed[1], seed[0]]:
        return lab == lab[seed[1], seed[0]]
    sizes = ndi.sum(mask, lab, range(1, n + 1))
    return lab == 1 + int(np.argmax(sizes))


def fill_smooth(px, valid, target, iters=500):
    """target を、まわりの valid の色からなめらかにつなぐ(平均をくり返す)。不透明にする"""
    ys, xs = np.nonzero(target)
    if len(xs) == 0:
        return
    y0, y1, x0, x1 = max(ys.min() - 4, 0), ys.max() + 5, max(xs.min() - 4, 0), xs.max() + 5
    v, t = valid[y0:y1, x0:x1], target[y0:y1, x0:x1]
    col = px[y0:y1, x0:x1, :3].copy()
    use = (v | t).astype(np.float32)
    # 出だし: 一番近い valid の色
    if v.any():
        idx = ndi.distance_transform_edt(~v, return_distances=False, return_indices=True)
        col[t] = col[idx[0][t], idx[1][t]]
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


def soften(a, sigma=0.7):
    """0 か 1 で切られた縁の階段を、半透明の画素でなめらかにする。縁の外へは近くの色を延ばしておく"""
    alpha = a[..., 3]
    solid = alpha > 0.5
    if not solid.any():
        return a
    near = ndi.binary_dilation(solid, iterations=3) & ~(alpha > 0)
    idx = ndi.distance_transform_edt(~solid, return_distances=False, return_indices=True)
    a[near, :3] = a[idx[0][near], idx[1][near], :3]
    a[..., 3] = np.minimum(ndi.gaussian_filter(alpha, sigma), np.where(ndi.binary_dilation(alpha > 0, iterations=2), 1, 0))
    return a


def largest_touching(mask, other):
    """mask のひと続きのうち、other に接している物だけ"""
    lab, n = ndi.label(mask)
    touch = np.unique(lab[ndi.binary_dilation(other, iterations=3) & mask])
    return np.isin(lab, touch[touch > 0])


def align(img, ref, lm, K, OX, OY, label):
    """描かせた絵を p2 に合わせる(上下左右のずれだけ)。顔の輪郭・眉・耳で比べる"""
    G = ref.shape[0]
    nx, ny = lm["nose"]["center"][0] * K - OX, lm["nose"]["center"][1] * K - OY
    y0, y1, x0, x1 = int(ny - 330), int(ny + 230), int(nx - 300), int(nx + 300)
    mask = np.ones((G, G), bool)
    for e in lm["eyes"]:
        ex, ey = e["center"][0] * K - OX, e["center"][1] * K - OY
        mask[int(ey - 95):int(ey + 95), int(ex - 115):int(ex + 115)] = False
    mx, my = lm["mouth"]["center"][0] * K - OX, lm["mouth"]["center"][1] * K - OY
    mask[int(my - 60):int(my + 110), int(mx - 110):int(mx + 110)] = False
    a = lum(ref)[y0:y1, x0:x1]
    m = mask[y0:y1, x0:x1]
    best = (1e9, 0, 0)
    for dy in range(-8, 9):
        for dx in range(-8, 9):
            b = np.roll(lum(img), (dy, dx), axis=(0, 1))[y0:y1, x0:x1]
            err = float(np.abs(a - b)[m].mean())
            if err < best[0]:
                best = (err, dx, dy)
    err0 = float(np.abs(a - lum(img)[y0:y1, x0:x1])[m].mean())
    print(f"  {label}: ずれ dx={best[1]} dy={best[2]}(誤差 {err0:.4f} → {best[0]:.4f})")
    return np.roll(img, (best[2], best[1]), axis=(0, 1))


def main():
    req = json.loads((SRC / "requests.json").read_text())
    lm = json.loads((SRC / "landmarks.json").read_text())
    psd = PSDImage.open(SRC / "ai-waist-w.psd")
    SW, SH = psd.size
    p2 = load_rgba(SRC / "p2_bald.png")
    G = p2.shape[0]
    cx0, cy0, cx1, cy1 = req["cropBox"]
    pad_l, pad_t = req["padding"][0], req["padding"][1]
    K = G / req["size"][0]
    W, H = int(round(SW * K)), int(round(SH * K))
    # p2 の左上がキャンバスのどこか
    OX, OY = int(round((cx0 - pad_l) * K)), int(round((cy0 - pad_t) * K))
    print(f"K={K:.4f} canvas={W}x{H} p2 at ({OX},{OY})")

    def to_canvas(img):
        """p2 と同じ大きさの絵をキャンバスへ"""
        full = np.zeros((H, W, 4), np.float32)
        ys0, xs0 = max(OY, 0), max(OX, 0)
        ys1, xs1 = min(OY + G, H), min(OX + G, W)
        full[ys0:ys1, xs0:xs1] = img[ys0 - OY:ys1 - OY, xs0 - OX:xs1 - OX]
        return full

    def pt(p):
        return int(round(p[0] * K)), int(round(p[1] * K))

    # PSD のレイヤーを拡大
    L = {}
    for layer in psd.descendants():
        if layer.is_group():
            continue
        im = layer.topil()
        if im is None:
            continue
        full = Image.new("RGBA", (SW, SH), (0, 0, 0, 0))
        full.paste(im.convert("RGBA"), (layer.bbox[0], layer.bbox[1]))
        L[layer.name] = np.asarray(full.resize((W, H), Image.LANCZOS), np.float32) / 255

    P2 = to_canvas(p2)
    # ---- 縁の手当て ----
    # 道具に通すために白い背景へ載せたので、PSD のレイヤーの縁には白がにじんでいる。
    # じゅんの透過の絵(拡大した物)から、縁の本来の色となめらかな濃さを取り直す。
    src = Image.open(SRC / "source_transparent.png").convert("RGBA")
    pm = np.asarray(src, np.float32) / 255
    pm[..., :3] *= pm[..., 3:4]
    up = np.stack([np.asarray(Image.fromarray(pm[..., i]).resize((W, H), Image.LANCZOS)) for i in range(4)], axis=-1).clip(0, 1)
    src_a = up[..., 3]
    src_rgb = up[..., :3] / np.maximum(src_a[..., None], 1e-4)
    edge_zone = (src_a < 0.98)
    for name in ("back hair", "front hair", "topwear", "neck"):
        a = L[name]
        # 後ろ髪だけ: 描き足した部分のまわりに白い背景がそのまま残っているので、透明につながる真っ白の塊を消す
        if name == "back hair":
            white = (a[..., :3].min(axis=-1) > 0.955) & (a[..., 3] > 0)
            lab, n = ndi.label(white)
            edge = ndi.binary_dilation(a[..., 3] < 0.05, iterations=2)
            touch = np.unique(lab[edge & white])
            a[np.isin(lab, touch[touch > 0])] = 0
        m = (a[..., 3] > 0) & edge_zone
        a[m, :3] = src_rgb[m].clip(0, 1)
        a[..., 3] = np.minimum(a[..., 3], src_a) if name != "back hair" else a[..., 3] * np.where(edge_zone, src_a, 1)
        L[name] = soften(a)
        print(f"  {name}: 縁 {int(m.sum())} 画素の色を透過の絵から取り直した")

    # ---- フード ----
    # 道具の PSD は、首の裏のフードの上の帯を「後ろ髪」に入れていて、服の側が欠けている(頭と一緒に動いてしまう)。
    # 描かせた「髪なしの絵」には完全なフードがあるので、服はそこから作り直す。
    yy, xx = np.mgrid[0:H, 0:W]
    chin_y = pt(lm["chin"])[1]
    p2_fg = (P2[..., 3] > 0) & (P2[..., :3].min(axis=-1) < 0.94)
    skin = (lum(P2) > 0.55) & (P2[..., 0] > P2[..., 2] + 0.03)
    cloth = p2_fg & ~skin & (yy > chin_y - 60) & ((P2[..., 2] > P2[..., 0] + 0.08) | (lum(P2) < 0.4))
    cloth = ndi.binary_fill_holes(ndi.binary_closing(largest(cloth), iterations=3)) & p2_fg
    # 肌(首)は服ではない。首の輪郭より内側の肌色を除く
    cloth &= ~(ndi.binary_opening(skin, iterations=2) & (np.abs(xx - pt(lm["chin"])[0]) < 260))
    p2_bottom = int(np.nonzero(cloth.any(axis=1))[0].max())
    blend = np.clip((p2_bottom - 12 - yy) / 40, 0, 1) * cloth  # 下の端は PSD の服へなめらかにつなぐ
    top = L["topwear"]
    new_top = top.copy()
    w_ = blend[..., None]
    new_top[..., :3] = P2[..., :3] * w_ + top[..., :3] * (1 - w_)
    new_top[..., 3] = np.maximum(top[..., 3], blend)
    # 後ろ髪からフードの色(青)の切れ端を取り除く
    bh = L["back hair"]
    hoodish = (bh[..., 3] > 0) & (bh[..., 2] > bh[..., 0] + 0.12) & (bh[..., 2] > 0.3)
    hoodish = ndi.binary_dilation(hoodish, iterations=3) & (bh[..., 3] > 0) & cloth
    bh[hoodish] = 0
    # 元絵で、フードの手前に見えている後ろ髪(あごの下の左右)は、服より上の別の板にする
    owner_bh = (bh[..., 3] > 0.5)
    for name in ("topwear", "neck", "face", "front hair"):
        owner_bh &= ~(L[name][..., 3] > 0.5)
    bh_front = np.zeros_like(bh)
    sel = owner_bh & (blend > 0)
    sel = ndi.binary_dilation(sel, iterations=2) & (bh[..., 3] > 0)
    bh_front[sel] = bh[sel]
    # --- 塗るだけの手当て ---
    t = new_top
    ta = t[..., 3] > 0.5
    r_, g_, b_ = t[..., 0], t[..., 1], t[..., 2]
    ok_col = (lum(t) < 0.33) | (b_ > r_ + 0.08) | (sat(t) < 0.1)          # 黒・青・紐の金具(灰色)
    idx = ndi.distance_transform_edt(~(ta & ok_col), return_distances=False, return_indices=True)
    # 1) 服の中の汚れ(前の髪の切れ端・茶色いにじみ)を、近くの服の色で塗る
    bad = ta & ~ok_col
    t[bad, :3] = t[idx[0][bad], idx[1][bad], :3]
    # 2) 首の裏のフードの抜け: 行ごとに、フードの左端から右端までの間の穴を近くの色(青)で塗る
    cxn, vy = pt(lm["collar"][1])
    hood_rows = 0
    for y in range(chin_y - 80, vy):
        # 首のまわり(フードの内側の青い所)だけ。外まで広げると、肩の外に横線が出る
        xs_ = np.nonzero(ta[y, cxn - 250:cxn + 250])[0]
        if len(xs_) < 2:
            continue
        seg = slice(cxn - 250 + xs_[0], cxn - 250 + xs_[-1] + 1)
        hole = ~ta[y, seg]
        if hole.any():
            cols = np.arange(seg.start, seg.stop)[hole]
            t[y, cols, :3] = t[idx[0][y, cols], idx[1][y, cols], :3]
            t[y, cols, 3] = 1
            hood_rows += 1
    print(f"  服: 汚れ {int(bad.sum())} 画素を服の色で塗った / フードの抜けを {hood_rows} 行ぶん塗った")
    L["topwear"] = soften(t)
    # 首: 見えている所は「髪なしの絵」のきれいな首を使い、あごの下に隠れる所だけ PSD の首(肌色の画素だけ)を使う
    nk = L["neck"]
    skinlike = (nk[..., 0] > 0.75) & (nk[..., 1] > 0.5) & (nk[..., 0] > nk[..., 2] + 0.04)
    hidden_neck = largest((nk[..., 3] > 0.5) & skinlike & (yy < chin_y + 20))
    vis = p2_fg & ~cloth & (yy > chin_y - 30) & (np.abs(xx - cxn) < 260) & (yy < vy + 10)
    vis = largest(ndi.binary_opening(vis, iterations=1), seed=(cxn, chin_y + 60))
    neck = np.zeros_like(nk)
    neck[hidden_neck] = nk[hidden_neck]
    neck[..., 3][hidden_neck] = 1
    neck[vis] = P2[vis]
    neck[..., 3][vis] = 1
    L["neck"] = soften(neck)
    print(f"  首: 見えている所 {int(vis.sum())} 画素を髪なしの絵から / あごの下 {int(hidden_neck.sum())} 画素")
    L["back hair front"] = soften(bh_front)
    print(f"  フード: 髪なしの絵から {int((blend > 0).sum())} 画素 / 後ろ髪から外した {int(hoodish.sum())} / 手前の後ろ髪 {int(sel.sum())}")

    # 顔(頭の肌 + 耳)の形: PSD の face と ears の形のうち、鼻を含むひと続き
    head = largest((L["face"][..., 3] > 0.5) | (L["ears"][..., 3] > 0.5), seed=pt(lm["nose"]["center"]))
    head = ndi.binary_fill_holes(head)
    face = np.zeros((H, W, 4), np.float32)
    near_edge = head & ~ndi.binary_erosion(head, iterations=7)
    head &= ~(near_edge & (P2[..., :3].min(axis=-1) > 0.93))            # 縁に入った白い背景
    head = ndi.binary_opening(head, iterations=2)
    face[head] = P2[head]
    face[..., 3][head] = 1
    face = soften(face, 1.0)

    # ---- 目と口: 閉じ目・開いた口の絵(p2 と同じ構図)から作る ----
    g_closed = to_canvas(align(load_rgba(SRC / "eyes_closed.png"), p2, lm, K, OX, OY, "閉じ目"))
    g_mouth = to_canvas(align(load_rgba(SRC / "mouth_open.png"), p2, lm, K, OX, OY, "開いた口"))
    eye_layers = []
    report = {}
    # 目の箱は顔の輪郭と耳にかからないようにする(輪郭の線や耳の線を目のパーツに巻き込まない)
    face_only = ndi.binary_fill_holes(largest(L["face"][..., 3] > 0.5, seed=pt(lm["nose"]["center"])))
    # 顔の内側 = 鼻からつながる肌色の面(輪郭の濃い線で耳と分かれる)を、穴を埋めて少し太らせた物
    skin_like = (lum(P2) > 0.72) & (P2[..., 0] > P2[..., 2]) & face_only
    interior = largest(ndi.binary_opening(skin_like, iterations=2), seed=pt(lm["nose"]["center"]))
    # 目はまつ毛の先が輪郭に触れていて「穴」にならないので、行ごとに左端から右端までを埋める
    rows_any = np.nonzero(interior.any(axis=1))[0]
    for y in rows_any:
        xs_ = np.nonzero(interior[y])[0]
        interior[y, xs_[0]:xs_[-1] + 1] = True
    # まつ毛の先が輪郭に触れる行は肌が途切れて細い横線が残るので、ふさぐ
    interior = ndi.binary_closing(interior, structure=np.ones((13, 1), bool))
    inner = interior & face_only
    # 鼻の点を巻き込まないよう、顔の真ん中の帯は目の範囲から外す
    ncx = pt(lm["nose"]["center"])[0]
    inner[:, ncx - 45:ncx + 45] = False
    print("  顔の内側:", int(face_only.sum()), int(skin_like.sum()), int(interior.sum()), int(inner.sum()))
    if DEBUG:
        DEBUG.mkdir(parents=True, exist_ok=True)
        dbg = np.stack([face_only, skin_like, inner], axis=-1).astype(np.uint8) * 255
        Image.fromarray(dbg).crop((700, 100, 1450, 900)).save(DEBUG / "mask_inner.png")
    for side, e in zip(("r", "l"), lm["eyes"]):  # 左から順 = 画面の左(本人の右 = r)、画面の右(l)
        cx, cy = pt(e["center"])
        hw, hh = int(e["width"] * K * 0.95), int(e["height"] * K * 0.95)
        box = np.zeros((H, W), bool)
        box[cy - hh:cy + hh, cx - hw:cx + hw] = True
        box &= inner
        # 1) 目の無い肌: 閉じ目の絵から、閉じたまつ毛の線を消して肌でつなぐ
        skin = g_closed.copy()
        ref_skin = np.median(skin[box][:, :3], axis=0)
        closed_ink = box & (np.abs(skin[..., :3] - ref_skin).max(axis=-1) > 0.16) & (lum(skin) < 0.72)
        # 開いた目の絵と閉じ目の絵で変わった所だけが「目」。耳や輪郭の線は両方で同じなので触らない
        changed = ndi.binary_dilation(np.abs(P2[..., :3] - g_closed[..., :3]).max(axis=-1) > 0.06, iterations=5) & box
        closed_ink = ndi.binary_dilation(closed_ink & changed, iterations=3) & box
        fill_smooth(skin, box & ~closed_ink, closed_ink)
        # 箱の縁は元の顔となめらかにつなぐ
        feather = np.clip(ndi.distance_transform_edt(box) / 10, 0, 1)[..., None]
        face[..., :3] = np.where(box[..., None], skin[..., :3] * feather + face[..., :3] * (1 - feather), face[..., :3])
        base = face
        # 2) 閉じたまつ毛の板: 閉じ目の絵が「目の無い肌」と違う所
        d = np.abs(g_closed[..., :3] - base[..., :3]).max(axis=-1)
        lash_closed = np.zeros((H, W, 4), np.float32)
        m = changed & (d > 0.04)
        lash_closed[m, :3] = g_closed[m, :3]
        lash_closed[..., 3][m] = np.clip((d[m] - 0.04) / 0.10, 0, 1)
        # 3) 開いた目: p2 が「目の無い肌」と違う所を、瞳・白目・まつ毛の 3 つに余りなく分ける
        d = np.abs(P2[..., :3] - base[..., :3]).max(axis=-1)
        E = changed & (d > 0.05)
        E = ndi.binary_opening(E, iterations=1) | (changed & (d > 0.12))
        r, g, b = P2[..., 0], P2[..., 1], P2[..., 2]
        bluish = E & (b - r > 0.07) & (sat(P2) > 0.18)
        iris_shape = ndi.binary_fill_holes(ndi.binary_closing(largest(bluish), iterations=3)) & box
        # 瞳の縁の濃い輪郭線も瞳に入れる(まつ毛の側に残すと、瞳が動いた時に輪だけ取り残される)
        iris_shape |= ndi.binary_dilation(iris_shape, iterations=6) & E & (lum(P2) < 0.4)
        iris_shape = ndi.binary_fill_holes(iris_shape)
        dark = E & (lum(P2) < 0.4) & ~iris_shape
        whiteish = E & (lum(P2) > 0.4) & (sat(P2) < 0.22) & ~iris_shape
        # 白目 = まつ毛と瞳に囲まれた中の、白〜灰色の所
        inside = ndi.binary_fill_holes(ndi.binary_closing(dark | iris_shape | whiteish, iterations=2)) & box
        white = largest_touching(whiteish & inside, iris_shape)
        lash = E & ~iris_shape & ~white
        # 瞳の縁のにじみ(青みのある 1〜2 画素)は瞳へ
        ring = ndi.binary_dilation(iris_shape, iterations=2) & ~iris_shape & (white | lash) & (b - r > 0.03) & (lum(P2) > 0.3)
        iris_vis = iris_shape | ring
        white &= ~ring
        lash &= ~ring
        # 瞳: まつ毛の下に隠れている上の部分を、楕円の形まで延ばす
        ys, xs = np.nonzero(iris_shape)
        widths = np.bincount(ys, minlength=H)
        row = int(np.argmax(ndi.uniform_filter1d(widths.astype(np.float32), 5)))
        icx, rx, ry = (xs.min() + xs.max()) / 2, (xs.max() - xs.min()) / 2 + 1, ys.max() - row + 1
        yy, xx = np.mgrid[0:H, 0:W]
        ellipse = (((xx - icx) / rx) ** 2 + ((yy - row) / ry) ** 2 <= 1) & (yy < row)
        # 楕円の中で「まつ毛」に入った画素のうち、青みのある物は瞳の上の暗い所(まつ毛は黒〜茶で青くない)。
        # まつ毛の側に残すと、瞳が動いた時に弧の形で取り残される
        iris_top = ellipse & lash & (b >= r + 0.015)
        iris_vis |= iris_top
        lash &= ~iris_top
        # 瞳の輪郭の太い所(左右の上寄り)も瞳へ。楕円を少し広げた中の濃い画素のうち、
        # てっぺんの帯(本物の上まつ毛が横切る所)より下にある物
        ell_out = ((xx - icx) / (rx + 10)) ** 2 + ((yy - row) / (ry + 10)) ** 2 <= 1
        outline = ell_out & lash & (lum(P2) < 0.42) & (yy > row - 0.72 * ry)
        iris_vis |= outline
        lash &= ~outline
        hidden = ellipse & ~iris_vis & lash
        iris = np.zeros((H, W, 4), np.float32)
        iris[iris_vis] = P2[iris_vis]
        iris[..., 3][iris_vis] = 1
        fill_smooth(iris, iris_shape & (yy < row) & (lum(P2) < 0.5), hidden)
        # 白目: 穴の無い 1 枚にして、瞳とまつ毛の下へ延ばす
        solid = ndi.binary_fill_holes(white | iris_vis) & box
        under_lash = ndi.binary_dilation(solid, iterations=9) & lash & ~solid
        shape = solid | under_lash
        eyewhite = np.zeros((H, W, 4), np.float32)
        eyewhite[white] = P2[white]
        eyewhite[..., 3][white] = 1
        near_iris = ndi.binary_dilation(iris_vis, iterations=3)
        fill_smooth(eyewhite, white & ~near_iris, shape & ~(white & ~near_iris))
        # まつ毛(上のまつ毛・下の線・二重の線): 縁はなめらかに
        lash_open = np.zeros((H, W, 4), np.float32)
        lash_open[lash, :3] = P2[lash, :3]
        lash_open[..., 3][lash] = np.clip((d[lash] - 0.05) / 0.10, 0, 1)
        eye_layers += [(f"eyewhite-{side}", eyewhite), (f"irides-{side}", iris), (f"eyelash-{side}", lash_open), (f"eye_closed-{side}", lash_closed)]
        ys2 = np.nonzero(lash_closed[..., 3] > 0.5)[0]
        report[side] = {"center": [cx, cy], "irisRow": row, "closedLineY": int(np.median(ys2)) if len(ys2) else cy,
                        "iris": int(iris_vis.sum()), "white": int(white.sum()), "lash": int(lash.sum())}
    # 口: 開いた口の絵が、顔と違う所だけを板にする(縁はぼかす)
    mcx, mcy = pt(lm["mouth"]["center"])
    mw, mh = int(lm["mouth"]["width"] * K * 1.3), int(lm["mouth"]["width"] * K * 1.3)
    mbox = np.zeros((H, W), bool)
    mbox[mcy - mh // 2:mcy + mh, mcx - mw:mcx + mw] = True
    mbox &= head
    d = np.abs(g_mouth[..., :3] - face[..., :3]).max(axis=-1)
    mm = ndi.binary_fill_holes(ndi.binary_dilation(largest(mbox & (d > 0.06)), iterations=4)) & mbox
    soft = np.clip(ndi.distance_transform_edt(mm) / 4, 0, 1)
    mouth_open = np.zeros((H, W, 4), np.float32)
    mouth_open[mm, :3] = g_mouth[mm, :3]
    mouth_open[..., 3] = soft * mm
    ys3 = np.nonzero(mm)[0]
    report["mouth"] = {"center": [mcx, mcy], "top": int(ys3.min()), "bottom": int(ys3.max()), "pixels": int(mm.sum())}
    report["canvas"] = [W, H]
    report["points"] = {k: pt(lm[k]) for k in ("chin", "hairPart")} | {"nose": pt(lm["nose"]["center"]), "collar": [pt(p) for p in lm["collar"]],
                        "ears": [pt(e["center"]) for e in lm["ears"]], "head": [int(v) for v in (np.nonzero(head)[1].min(), np.nonzero(head)[0].min(), np.nonzero(head)[1].max(), np.nonzero(head)[0].max())]}
    (OUT / "layers").mkdir(parents=True, exist_ok=True)
    (OUT / "build_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=1))
    print(json.dumps(report, ensure_ascii=False))

    # ---- 髪: じゅんの 3 枚(前髪・横の髪・後ろ髪)を置き方の表どおりに載せる ----
    place = json.loads((ROOT / "source/hair/placement.json").read_text())

    def hair(name, part=None):
        pl = place[name]
        a = load_rgba(ROOT / f"source/hair/{name}.png")
        if part:
            fr = pl["front"]
            hh, ww = a.shape[:2]
            yy_, xx_ = np.mgrid[0:hh, 0:ww].astype(np.float32)
            (x0, y0), (x1, y1) = fr["lockLine"]
            line = x0 + (x1 - x0) * (yy_ - y0) / (y1 - y0)
            d = np.minimum(xx_ - line, (ww - 1 - xx_) - line)
            front = np.maximum(np.clip((fr["headY"] - yy_) / 30, 0, 1), np.clip(d / 6 + 0.5, 0, 1) * np.clip((fr["tipY"] - yy_) / 8, 0, 1))
            a[..., 3] *= front if part == "front" else 1
        a[..., :3] *= a[..., 3:4]
        w_, h_ = int(round(a.shape[1] * pl["scale"])), int(round(a.shape[0] * pl["scale"]))
        up = np.stack([np.asarray(Image.fromarray(a[..., c]).resize((w_, h_), Image.BICUBIC)) for c in range(4)], axis=-1).clip(0, 1)
        x, y = int(round(pl["cx"] - w_ / 2)), int(round(pl["top"] - pl["srcTop"] * pl["scale"]))
        full = np.zeros((H, W, 4), np.float32)
        ys, xs, ye, xe = max(y, 0), max(x, 0), min(y + h_, H), min(x + w_, W)
        full[ys:ye, xs:xe] = up[ys - y:ye - y, xs - x:xe - x]
        full[..., :3] = np.where(full[..., 3:4] > 1e-4, full[..., :3] / np.maximum(full[..., 3:4], 1e-4), 0).clip(0, 1)
        return full

    layers = [
        ("hair back", hair("back")),
        ("hair side back", hair("side")),
        ("topwear", L["topwear"]),
        ("neck", L["neck"]),
        ("face", face),
        *eye_layers,
        ("mouth_open", mouth_open),
        ("hair side front", hair("side", "front")),
        ("hair bangs", hair("bangs")),
    ]
    hidden_names = {"eye_closed-l", "eye_closed-r", "mouth_open"}

    if DEBUG:
        DEBUG.mkdir(parents=True, exist_ok=True)
        comp = np.ones((H, W, 3), np.float32)
        for n, a in layers:
            if n in hidden_names:
                continue
            comp = a[..., :3] * a[..., 3:4] + comp * (1 - a[..., 3:4])
        Image.fromarray(np.round(comp * 255).astype(np.uint8)).save(DEBUG / "composite.png")
        src = Image.open(ROOT / "source" / "ai_waist_jun_white.png").convert("RGB").resize((W, H), Image.LANCZOS)
        src.save(DEBUG / "source_up.png")
        for n, a in layers:
            bg = np.zeros((H, W, 3), np.float32) + np.array([1, 0, 1], np.float32)
            Image.fromarray(np.round((a[..., :3] * a[..., 3:4] + bg * (1 - a[..., 3:4])) * 255).astype(np.uint8)).save(DEBUG / f"layer_{n.replace(' ', '_')}.png")

    (OUT / "layers").mkdir(parents=True, exist_ok=True)
    meta = []
    for name, a in layers:
        ys, xs = np.nonzero(a[..., 3] > 0)
        x0, x1, y0, y1 = xs.min(), xs.max() + 1, ys.min(), ys.max() + 1
        img = Image.fromarray(np.round(a[y0:y1, x0:x1] * 255).astype(np.uint8), "RGBA")
        padded = Image.new("RGBA", (img.width + PAD * 2, img.height + PAD * 2), (0, 0, 0, 0))
        padded.paste(img, (PAD, PAD))
        fname = f"layers/{name.replace(' ', '_')}.png"
        padded.save(OUT / fname, optimize=True)
        meta.append({"name": name.replace(" ", "_"), "file": fname, "x": int(x0) - PAD, "y": int(y0) - PAD,
                     "w": padded.width, "h": padded.height, "visible": not name.startswith("eye_closed"), "opacity": 1.0})
    (OUT / "model.json").write_text(json.dumps({"schema": "ai-rig-model.v1", "source": "still2rig-psd ai-waist-w + p2",
                                                "canvas": {"w": W, "h": H}, "pad": PAD, "layers": meta}, ensure_ascii=False, indent=1))
    print(f"wrote {len(meta)} layers -> {OUT}")


if __name__ == "__main__":
    main()
