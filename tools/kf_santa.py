"""サンタの衣装のあい(ai7。台帳 F72): ai6 の層の形(アルファ・箱・親子・設定)はそのままに、服の絵だけを生成したサンタ服に替え、サンタ帽の層を作る。

生成した絵(Codex の無料 image_gen。頼んだ文は source/santa/prompt_*.txt):
  source/santa/base_rest.png・base_noarms.png = 生成に渡した下敷き(ai6 の服だけを描いた絵。キャンバスの 80,330 から 800×1200)
  source/santa/gen_rest.png = 着た姿 / gen_noarms.png = 腕を抜いた胴 / gen_hat.png = 帽子をかぶせた頭(下敷き base_head.png = キャンバスの 182,-150 から 600×600)
使い方(作業ツリーで):
  uv run -q --with pillow --with numpy --with scipy --with opencv-python-headless python tools/kf_santa.py hat     # 帽子 santa_hat・ぽんぽん santa_pom の絵
  … tools/kf_santa.py trim    # 帽子に隠れる頭のてっぺんの後ろ髪を消す
  … tools/kf_santa.py hairmask  # ほかの髪型をサンタ服に付ける時の、後ろ髪を削る印 layers/hair_cut.png(F75)
  … tools/kf_santa.py dress   # 服の層(胴・袖・縁取り・袖口・袖先の手・拍手の袖)の絵と topwear の箱
  … tools/kf_santa.py bell    # リボンの代わりの金の鈴 santa_bell(gen_bell.png から。model.json の ribbon の層を置き換える)
  … --with websockets tools/kf_santa.py check   # 数字の点検(要: Chrome とサーバー。kf_cdp と同じ)
model.json の帽子の層・紐を隠す・rig.json の santa_hat / santa_pom / springs.hatPom・cubism.json と keyforms.src.json の parts は手で足した(ai7 の中)。
袖の絵: ai6 の下ろした姿で見えている所は、生成の絵を上腕・前腕ごとに位置合わせ(ECC)して取り、隠れている所は一番近い布の色で埋める。
縁取り・しわ・袖先の手・拍手の袖は、ai6 の布の色との明るさの比で、サンタの赤に塗り替える(拍手の袖・袖先の手の袖口のリブは赤のまま = 妥協)。
"""
import sys, os, json, argparse
import numpy as np, cv2, scipy.ndimage as ndi
from PIL import Image
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
S = f"{ROOT}/source/santa"
SRC, DST = f"{ROOT}/models/ai6", f"{ROOT}/models/ai7"


def hat():
    out = np.asarray(Image.open(f"{S}/gen_hat.png").convert("RGB"), np.float32)
    base = np.asarray(Image.open(f"{S}/base_head.png").convert("RGB"), np.float32)
    H, W = out.shape[:2]; s0 = W / base.shape[1]
    # --- 位置合わせ: 生成の絵 → 下敷き(600)。帽子より下(顔・髪)で ECC
    g1 = cv2.cvtColor(np.uint8(base), cv2.COLOR_RGB2GRAY).astype(np.float32)
    g2 = cv2.cvtColor(np.uint8(cv2.resize(out, (base.shape[1], base.shape[0]), interpolation=cv2.INTER_AREA)), cv2.COLOR_RGB2GRAY).astype(np.float32)
    mask = np.zeros_like(g1, np.uint8); mask[380:560, 100:500] = 1
    M = np.eye(2, 3, dtype=np.float32)
    cc, M = cv2.findTransformECC(g1, g2, M, cv2.MOTION_AFFINE, (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 300, 1e-6), mask, 5)
    print("ECC", round(cc, 4), M.round(4).tolist())
    # M: base 座標 → 縮めた生成の座標。生成(フル)→ base: inv(M) と 1/s0
    A = np.vstack([M, [0, 0, 1]]); Sd = np.diag([1 / s0, 1 / s0, 1])
    G2B = np.linalg.inv(A) @ Sd         # 生成のフル座標 → base 座標
    T = np.array([[1, 0, 182], [0, 1, -150], [0, 0, 1]], np.float64)   # base → キャンバス
    G2C = T @ G2B
    # --- 帽子の形
    r, g, b = out[..., 0], out[..., 1], out[..., 2]
    mx, mn = out.max(-1), out.min(-1)
    red = (r > 110) & (g < 75) & (b < 85) & (r - g > 80)
    bgf = ndi.label(mn > 247)[0]; bg = np.isin(bgf, np.unique(np.r_[bgf[0], bgf[:, 0], bgf[:, -1]])) & (mn > 247)
    fur = (mx - mn < 16) & (mn > 160) & ~bg & (np.arange(H)[:, None] < 900)
    red &= (np.arange(H)[:, None] < 900)
    fo = ndi.binary_opening(fur, structure=np.ones((3,3)), iterations=7)
    fur = fur & ndi.binary_dilation(fo, iterations=6)
    cand = red | fur
    lab, n = ndi.label(cand)
    keep = np.unique(lab[ndi.binary_dilation(red, iterations=3) & (lab > 0)])
    hat = np.isin(lab, keep[keep > 0]) & ~bg
    hc = ndi.binary_closing(hat, iterations=2); holes = ndi.binary_fill_holes(hc) & ~hc; hl, hn = ndi.label(holes); sz = ndi.sum(holes, hl, range(1, hn + 1)); hat = hc | np.isin(hl, 1 + np.where(sz < 400)[0])
    hat &= ~bg
    ho = ndi.binary_opening(hat, iterations=4); hl, hn = ndi.label(ho); big = hl == 1 + int(np.argmax(ndi.sum(ho, hl, range(1, hn + 1))))
    hat = hat & ndi.binary_dilation(big, iterations=4)
    # 縁の右の端と垂れた先の間のすき間(帽子の内側。生成の絵では後ろの髪が見えていた)を、帽子の内側の暗い赤で埋める
    # (すき間のままだと、首を振った時に後ろの髪の輪郭が細いツノになって見える = kf_sweep の種類 3)
    gap = ndi.binary_closing(hat, structure=np.ones((3, 3)), iterations=12) & ~hat
    gap &= np.arange(W)[None, :] > W * 0.6
    gidx = ndi.distance_transform_edt(~hat, return_distances=False, return_indices=True)
    out[gap] = out[gidx[0][gap], gidx[1][gap]] * 0.62
    hat |= gap
    ys, xs = np.where(hat); print("hat box", xs.min(), ys.min(), xs.max(), ys.max())
    # ぽんぽん: 右下の毛の塊
    fl, fn = ndi.label(hat & fur & ~ndi.binary_dilation(red, iterations=2))
    best = None
    for i in range(1, fn + 1):
        yy, xx = np.where(fl == i)
        if len(yy) > 3000 and xx.mean() > W * 0.7:
            if best is None or len(yy) > best[0]: best = (len(yy), i)
    pom = ndi.binary_fill_holes(ndi.binary_dilation(fl == best[1], iterations=3)) & hat
    yy, xx = np.where(pom); print("pom box", xx.min(), yy.min(), xx.max(), yy.max())
    # 縁: アルファ = 白の地との混ざりを戻す(縁の 2px だけ)
    alpha = ndi.gaussian_filter(hat.astype(np.float32), 0.7)
    alpha = np.clip(alpha * 1.4 - 0.2, 0, 1) * ndi.binary_dilation(hat, iterations=1)
    core = ndi.binary_erosion(hat, iterations=2)
    idx = ndi.distance_transform_edt(~core, return_distances=False, return_indices=True)
    rgb = out.copy(); edge = hat & ~core
    rgb[edge] = out[idx[0][edge], idx[1][edge]] * 0.5 + out[edge] * 0.5
    rgb[~core & ~hat] = out[idx[0][~core & ~hat], idx[1][~core & ~hat]]
    def to_canvas(m, name):
        im = np.dstack([rgb, alpha * m * 255]).astype(np.float32)
        pm = im.copy(); pm[..., :3] *= pm[..., 3:4] / 255
        Wc, Hc = 960, 960
        sh = np.array([[1, 0, 0], [0, 1, 200], [0, 0, 1]])   # 上へはみ出す分、200px 下げて写してから切る
        w = cv2.warpAffine(pm, (sh @ G2C)[:2], (Wc, Hc + 200), flags=cv2.INTER_AREA, borderValue=(0, 0, 0, 0))
        w[..., :3] /= np.maximum(w[..., 3:4] / 255, 1e-6)
        ys, xs = np.where(w[..., 3] > 1)
        x0, y0, x1, y1 = xs.min() - 2, ys.min() - 2, xs.max() + 3, ys.max() + 3
        crop = np.uint8(np.clip(w[y0:y1, x0:x1], 0, 255).round())
        Image.fromarray(crop, "RGBA").save(f"{DST}/layers/{name}.png")
        print(name, "x", x0, "y", y0 - 200, "w", x1 - x0, "h", y1 - y0)
    pomA = ndi.gaussian_filter(pom.astype(np.float32), 0.6)
    to_canvas(1 - pomA * 0, "santa_hat")      # 帽子(ぽんぽんの下も含めた全体)
    to_canvas(pomA, "santa_pom")


def hat_cut():
    """帽子に隠れる所の消す割合(キャンバスの 0,0 から 960 × 1100。0〜1)。帽子の縁の下の端から 14px より上・帽子の先より左"""
    m7 = json.loads(open(f"{DST}/model.json").read()); L7 = {l["name"]: l for l in m7["layers"]}
    hl = L7["santa_hat"]; H = np.zeros((1100, 960), np.float32)
    im = np.asarray(Image.open(f"{DST}/{hl['file']}").convert("RGBA"), np.float32)[..., 3] / 255
    H[hl["y"]:hl["y"] + im.shape[0], hl["x"]:hl["x"] + im.shape[1]] = im
    hm = H > 0.5
    yb = np.where(hm.any(0), hm.shape[0] - 1 - np.argmax(hm[::-1], 0), -1)
    YY, XX = np.mgrid[0:H.shape[0], 0:960]
    cut = hm & (YY < yb[None, :] - 14) & (XX < 640)
    return ndi.gaussian_filter(cut.astype(np.float32), 1.5) * cut


def hairmask():
    """ほかの髪型をサンタ服に合わせる時(F75。runtime/wardrobe.js の hairSwap.cut)の、後ろ髪を削る印の絵 layers/hair_cut.png(不透明度 = 消す割合)。
    trim と同じ消し方を、絵ではなく印として書く。置き場所 x, y は rig.json の hairSwap.cut に書く"""
    c = hat_cut()
    ys, xs = np.nonzero(c > 0)
    y0, y1, x0, x1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
    a = np.uint8(np.clip(c[y0:y1, x0:x1] * 255, 0, 255).round())
    o = np.zeros(a.shape + (4,), np.uint8); o[..., :3] = 255; o[..., 3] = a
    Image.fromarray(o, "RGBA").save(f"{DST}/layers/hair_cut.png")
    print("hair_cut.png", "x", int(x0), "y", int(y0), "w", int(x1 - x0), "h", int(y1 - y0))


def trim():
    """帽子に隠れる頭のてっぺんの後ろ髪を消す(ai6 の後ろ髪の絵から。帽子の縁の下の端から 14px より上・帽子の先より左)。
    後ろ髪は頭の奥の面について動くので、首を振ると帽子の外へ頭の輪郭が出る(F72 の点検 4)。帽子が髪を押さえている所を消すだけで、見えている髪は変えない"""
    m7 = json.loads(open(f"{DST}/model.json").read()); L7 = {l["name"]: l for l in m7["layers"]}
    cut = hat_cut()
    for name in ("back hair",):
        L = L7[name]
        src = np.asarray(Image.open(f"{SRC}/{L['file']}").convert("RGBA"), np.float32)
        c = cut[L["y"]:L["y"] + src.shape[0], L["x"]:L["x"] + src.shape[1]]
        src[..., 3] *= 1 - c[:src.shape[0], :src.shape[1]]
        Image.fromarray(np.uint8(np.clip(src, 0, 255).round()), "RGBA").save(f"{DST}/{L['file']}")
        print(name, "消した画素", int((c > 0.5).sum()))


def register():
    base = np.asarray(Image.open(f"{S}/base_rest.png").convert("RGB"), np.float32)
    bm = (np.abs(base - 217).max(-1) > 6).astype(np.float32)
    bn_ = np.asarray(Image.open(f"{S}/base_noarms.png").convert("RGB"), np.float32)
    bnm = (np.abs(bn_ - 217).max(-1) > 6).astype(np.float32)
    def reg(img, tgt, init=None):
        a = img[..., 3] / 255
        H, W = tgt.shape
        # 初め: 箱どうしを合わせる
        ys, xs = np.where(a > 0.5); ty, tx = np.where(tgt > 0.5)
        sx = (tx.max() - tx.min()) / (xs.max() - xs.min()); sy = (ty.max() - ty.min()) / (ys.max() - ys.min())
        s = (sx + sy) / 2
        M = np.float32([[s, 0, tx.min() - s * xs.min()], [0, s, ty.min() - s * ys.min()]]) if init is None else init
        src = cv2.GaussianBlur(a.astype(np.float32), (0, 0), 3)
        dst = cv2.GaussianBlur(tgt.astype(np.float32), (0, 0), 3)
        # ECC: dst(x) ≈ src(M^-1 x) を解くため、warp は src→dst の逆。findTransformECC(template=dst, input=src_warped?) — 入力を src にして W: dst 座標 → src 座標
        Mi = cv2.invertAffineTransform(M)
        cc, Mi = cv2.findTransformECC(dst, src, Mi.astype(np.float32), cv2.MOTION_AFFINE, (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 500, 1e-7), None, 5)
        M = cv2.invertAffineTransform(Mi)
        w = cv2.warpAffine(a, M, (W, H))
        iou = ((w > 0.5) & (tgt > 0.5)).sum() / ((w > 0.5) | (tgt > 0.5)).sum()
        return M, cc, iou
    R = np.asarray(Image.open(f"{S}/gen_rest.png").convert("RGBA"), np.float32)
    N = np.asarray(Image.open(f"{S}/gen_noarms.png").convert("RGBA"), np.float32)
    MR, cc, iou = reg(R, bm); print("R", cc, iou, MR.round(4).tolist())
    MN, cc2, iou2 = reg(N, bnm); print("N->noarms", cc2, iou2, MN.round(4).tolist())
    # 箱(80,330)を足してキャンバスへ
    T = np.float32([[1, 0, 80], [0, 1, 330]])
    def comp(M): return np.vstack([T, [0, 0, 1]]) @ np.vstack([M, [0, 0, 1]])
    return comp(MR)[:2]


def dress():
    W, HX = 960, 1400
    m6 = json.loads(open(f"{SRC}/model.json").read())
    LY = {l["name"]: l for l in m6["layers"]}
    def canvas(name):
        L = LY[name]; im = np.asarray(Image.open(f"{SRC}/{L['file']}").convert("RGBA"), np.float32)
        o = np.zeros((HX, W, 4), np.float32); h, w = im.shape[:2]
        y0, x0 = L["y"], L["x"]
        ys, xs = slice(max(0, y0), min(HX, y0 + h)), slice(max(0, x0), min(W, x0 + w))
        o[ys, xs] = im[ys.start - y0:ys.stop - y0, xs.start - x0:xs.stop - x0]
        return o
    def save(name, rgba):
        L = LY[name]; h = Image.open(f"{SRC}/{L['file']}").size
        w_, h_ = h
        crop = rgba[L["y"]:L["y"] + h_, L["x"]:L["x"] + w_]
        Image.fromarray(np.uint8(np.clip(crop, 0, 255).round()), "RGBA").save(f"{DST}/{L['file']}")
    lum = lambda a: a[..., 0] * 0.299 + a[..., 1] * 0.587 + a[..., 2] * 0.114
    MR = register()
    R = np.asarray(Image.open(f"{S}/gen_rest.png").convert("RGBA"), np.float32)
    N = np.asarray(Image.open(f"{S}/gen_noarms.png").convert("RGBA"), np.float32)
    def warp(img, M):
        pm = img.copy(); pm[..., :3] *= pm[..., 3:4] / 255
        w = cv2.warpAffine(pm, np.float32(M), (W, HX), flags=cv2.INTER_AREA, borderValue=(0, 0, 0, 0))
        w[..., :3] /= np.maximum(w[..., 3:4] / 255, 1e-6); return w
    def is_skin(a):
        r, g, b = a[..., 0], a[..., 1], a[..., 2]
        return (r - b > 20) & (g > 85) & (r > 150)
    def is_cloth(a):
        return (a[..., 3] > 230) & ~is_skin(a)
    def fill_nearest(rgb, valid):
        idx = ndi.distance_transform_edt(~valid, return_distances=False, return_indices=True)
        return rgb[idx[0], idx[1]]
    # ---- ai6 の見え方(下ろした姿)
    A = {n: canvas(n) for n in LY if n.startswith(("arm_", "hand_", "sleeve_")) or n in ("topwear",)}
    top_a = A["topwear"][..., 3] / 255
    fore_a = {s: A[f"arm_fore-{s}"][..., 3] / 255 for s in "rl"}
    hand_a = {s: A[f"hand_rest-{s}"][..., 3] / 255 for s in "rl"}
    up_vis = {s: A[f"arm_upper-{s}"][..., 3] / 255 * (1 - top_a) * (1 - fore_a[s]) for s in "rl"}
    fo_vis = {s: fore_a[s] for s in "rl"}
    rig = json.loads(open(f"{SRC}/rig.json").read())
    Rw = warp(R, MR)
    # ---- 腕は、上腕・前腕ごとに位置を合わせ直す(生成の袖口の高さ・袖の太さが少し違う)
    def fit(tgt, M0, side):
        cloth = is_cloth(R).astype(np.float32)
        Mi = cv2.invertAffineTransform(np.float32(M0))
        # 生成の絵の中で、その部品の近くだけを使う
        near = cv2.warpAffine(ndi.binary_dilation(tgt > 0.5, iterations=30).astype(np.float32), Mi, (R.shape[1], R.shape[0])) > 0.5
        src = cv2.GaussianBlur(cloth * near, (0, 0), 2)
        dst = cv2.GaussianBlur((tgt > 0.5).astype(np.float32), (0, 0), 2)
        cc, Mi2 = cv2.findTransformECC(dst, src, Mi.astype(np.float32), cv2.MOTION_AFFINE, (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 400, 1e-7), None, 5)
        M = cv2.invertAffineTransform(Mi2)
        w = cv2.warpAffine(cloth * near, M, (W, HX)) > 0.5
        iou = (w & (tgt > 0.5)).sum() / (w | (tgt > 0.5)).sum()
        return M, cc, iou
    MP = {}
    for s in "rl":
        el = rig["arms"][s]["elbow"]
        up_t = up_vis[s].copy(); fo_t = fo_vis[s].copy()
        MP[("up", s)], c1, i1 = fit(up_t, MR, s)
        MP[("fo", s)], c2, i2 = fit(fo_t, MR, s)
        print(s, "上腕 iou %.3f 前腕 iou %.3f" % (i1, i2))
    def sleeve_layer(name, part, s, vis=None):
        L = A[name]; S = warp(R, MP[(part, s)])
        valid = is_cloth(S) & ((vis > 0.5) if vis is not None else (L[..., 3] > 127))
        out = L.copy(); out[..., :3] = fill_nearest(S[..., :3], valid)
        save(name, out); return out
    for s in "rl":
        sleeve_layer(f"arm_upper-{s}", "up", s, up_vis[s])
        sleeve_layer(f"arm_fore-{s}", "fo", s, fo_vis[s])
        for n in (f"arm_elbowcap-{s}", f"arm_elbowsoft-{s}", f"hand_sleevecuff-{s}", f"hand_wristcuff-{s}"):
            sleeve_layer(n, "fo", s, fo_vis[s] * (A[n][..., 3] > 127))
    # ---- 布の色の比で塗り替える層(縁取り・しわ・袖先の手・拍手の袖)
    old_cloth = A["arm_fore-r"]; oc = (old_cloth[..., 3] > 200) & (old_cloth[..., :3].max(-1) < 110)
    old_base = np.median(old_cloth[..., :3][oc], axis=0)
    Sr = warp(R, MP[("fo", "r")]); sc = is_cloth(Sr) & (fo_vis["r"] > 0.5) & (Sr[..., 1] < 90)
    new_base = np.median(Sr[..., :3][sc], axis=0)
    print("布の色 ai6", old_base.round(), "→ サンタ", new_base.round())
    def ratio_recolor(name, drop_pattern=False):
        L = A[name].copy(); rgb = L[..., :3]
        if drop_pattern:
            pat = (rgb[..., 2] - rgb[..., 0] > 50) & (rgb[..., 2] > 100)
            ok = (L[..., 3] > 0) & ~pat
            rgb = np.where(pat[..., None], fill_nearest(rgb, ok), rgb)
        ratio = lum(rgb) / max(lum(old_base[None, None])[0, 0], 1)
        hi = np.clip(ratio - 1.6, 0, None)[..., None]           # 明るい所(肌など)は元の色を残す
        new = np.clip(new_base * ratio[..., None], 0, 255)
        skin = is_skin(L) & (L[..., 3] > 0)
        L[..., :3] = np.where(skin[..., None], L[..., :3], new)
        save(name, L)
    for s in "rl":
        for n in (f"arm_rim-{s}", f"arm_rimsoft-{s}", f"arm_elbowcreasen-{s}", f"arm_elbowcreasep-{s}"):
            ratio_recolor(n)
        for n in (f"hand_sleeve-{s}", f"sleeve_clap-{s}", f"sleeve_clapback-{s}"):
            ratio_recolor(n, drop_pattern=True)
    # ---- 胴(topwear)
    Nw = warp(N, MR)
    ra, na = Rw[..., 3] / 255, Nw[..., 3] / 255
    YY = np.mgrid[0:HX, 0:W][0]
    vis_t = top_a * (1 - fore_a["r"]) * (1 - fore_a["l"]) * (1 - hand_a["r"]) * (1 - hand_a["l"])
    r_ok = (ra > 0.9) & (vis_t > 0.5)
    # 生成の着た姿で、袖が胴の上に来ている所は使わない(袖の位置が ai6 と少し違う)
    sleeve_in_R = np.zeros((HX, W), bool)
    for s in "rl":
        for part in ("up", "fo"):
            Mi = MP[(part, s)]
            sleeve_in_R |= ndi.binary_dilation(warp(R, Mi)[..., 3] > 128, iterations=0) & False
    n_ok = na > 0.9
    rgb = np.where(r_ok[..., None], Rw[..., :3], Nw[..., :3])
    valid = r_ok | n_ok
    rgb = fill_nearest(rgb, valid)
    santa_any = ndi.binary_dilation((ra > 0.5) | (na > 0.5), iterations=3)
    seam = np.zeros((HX, W), bool)
    for s in "rl": seam |= ndi.binary_dilation(A[f"arm_upper-{s}"][..., 3] > 60, iterations=8)
    alpha = top_a * np.where(seam | santa_any, 1.0, 0.0)
    # 生成の服が無い所(フードの外の縁)で、袖の付け根のために残す所は、毛ではなく布の赤で埋める
    redv = valid & (rgb[..., 1] < 90) & (rgb[..., 0] > 100)
    rgb = np.where((seam & ~santa_any)[..., None], fill_nearest(rgb, redv), rgb)
    # 細いすき間(生成の服の輪郭と、残した袖の付け根の間)を埋める
    mk = alpha > 0.5; closed = ndi.binary_closing(mk, iterations=5) & (top_a > 0.5) & ~mk
    rgb = np.where(closed[..., None], fill_nearest(rgb, redv), rgb); alpha = np.where(closed, top_a, alpha)
    # スカートの広がり: 腕なしの絵の、ベルトより下で ai6 の胴の外(下ろした前腕の後ろ = 腕を上げると見える)
    belt = np.where((Nw[..., :3].max(-1) < 50) & (na > 0.9) & (YY > 700))[0]
    waist = int(np.percentile(belt, 50)) if len(belt) else 860
    print("ベルトの高さ", waist)
    flare = (YY > waist) & (YY < 960) & (top_a < 0.5)
    for s in "rl": flare &= A[f"arm_upper-{s}"][..., 3] < 30
    alpha = np.where(flare, np.maximum(alpha, na), alpha)
    rgb = np.where(flare[..., None] & (na > 0.5)[..., None], Nw[..., :3], rgb)
    tw = np.dstack([rgb, alpha * 255])
    # 箱を広げる(スカートの広がりが元の箱の外に出る所)
    ys, xs = np.where(tw[..., 3] > 1)
    x0, y0, x1, y1 = min(xs.min(), LY["topwear"]["x"]), min(ys.min(), LY["topwear"]["y"]), max(xs.max() + 1, LY["topwear"]["x"] + LY["topwear"]["w"]), min(960, max(ys.max() + 1, LY["topwear"]["y"] + LY["topwear"]["h"]))
    Image.fromarray(np.uint8(np.clip(tw[y0:y1, x0:x1], 0, 255).round()), "RGBA").save(f"{DST}/layers/topwear.png")
    print("topwear 箱", x0, y0, x1 - x0, y1 - y0)
    mj = json.loads(open(f"{DST}/model.json").read())
    for l in mj["layers"]:
        if l["name"] == "topwear": l.update({"x": int(x0), "y": int(y0), "w": int(x1 - x0), "h": int(y1 - y0)})
    open(f"{DST}/model.json", "w").write(json.dumps(mj, ensure_ascii=False, indent=1) + "\n")
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import kf_neckfill; kf_neckfill.fill("ai7")                  # 首の後ろを布で埋める(じゅん「もしかしたらサンタコスもかな?」)


def bell():
    """リボンの代わりの金の鈴(じゅん「鈴いいね!」。見本 bell_jun_pick.png)。
    生成 gen_bell.png(1254 角・透過)は、見本の (760, 300) から 200 角を 6 倍にした bell_crop6x.png を下敷きに作った物なので、
    生成 → 下敷き(1200)→ 見本(1254 の絵)→ キャンバス(960。見本と ai7 の正面の ECC = ほぼ等倍)の順に写す。
    層 santa_bell は 4 倍の解像度で書き、model.json の ribbon の層(があれば)をそのまま置き換える(描く順はリボンと同じ所)"""
    g = np.asarray(Image.open(f"{S}/gen_bell.png").convert("RGBA"), np.float32)
    g[g[..., 3] < 24] = 0                                          # ほぼ透明のちり(箱を広げる)を消す
    c = 1200 / g.shape[1]
    G2R = np.array([[c / 6, 0, 760], [0, c / 6, 300], [0, 0, 1]])  # 生成 → 見本
    R2F = np.diag([960 / 1254, 960 / 1254, 1])                     # 見本 → 見本の 960
    W = np.array([[1.000628, 0.000588, -0.347], [0.001775, 0.997738, -1.629], [0, 0, 1]])  # 正面の ai7 → 見本の 960(ECC)
    G2C = np.linalg.inv(W) @ R2F @ G2R
    ys, xs = np.nonzero(g[..., 3] > 0)
    corners = G2C @ np.array([[xs.min(), xs.max() + 1, xs.min(), xs.max() + 1], [ys.min(), ys.min(), ys.max() + 1, ys.max() + 1], [1] * 4])
    x0, y0 = int(np.floor(corners[0].min())) - 2, int(np.floor(corners[1].min())) - 2
    x1, y1 = int(np.ceil(corners[0].max())) + 2, int(np.ceil(corners[1].max())) + 2
    K = 4
    M = np.diag([K, K, 1]) @ np.array([[1, 0, -x0], [0, 1, -y0], [0, 0, 1]]) @ G2C
    pm = g.copy(); pm[..., :3] *= pm[..., 3:4] / 255
    o = cv2.warpAffine(pm, np.float32(M[:2]), ((x1 - x0) * K, (y1 - y0) * K), flags=cv2.INTER_AREA)
    o[..., :3] /= np.maximum(o[..., 3:4] / 255, 1e-6)
    Image.fromarray(np.uint8(np.clip(o, 0, 255))).save(f"{DST}/layers/santa_bell.png")
    mj = json.loads(open(f"{DST}/model.json").read())
    ent = {"name": "santa_bell", "file": "layers/santa_bell.png", "x": x0, "y": y0, "w": x1 - x0, "h": y1 - y0, "visible": True, "opacity": 1.0}
    names = [l["name"] for l in mj["layers"]]
    i = names.index("ribbon") if "ribbon" in names else names.index("santa_bell")
    mj["layers"][i] = ent
    open(f"{DST}/model.json", "w").write(json.dumps(mj, ensure_ascii=False, indent=1) + "\n")
    print("santa_bell", ent["x"], ent["y"], ent["w"], ent["h"], "(絵は", o.shape[1], "×", o.shape[0], ")")


POSES = [{}] + [{k: v} for k in ("angleX", "angleY", "angleZ") for v in (1, -1)] + \
        [{"angleX": x, "angleY": y, "angleZ": z} for x in (1, -1) for y in (1, -1) for z in (1, -1)] + \
        [{"angleX": x, "bodyX": x * 0.9, "bodyZ": x * 0.6} for x in (1, -1)]
HAIR = ["back hair", "front hair", "braid", "front long-l", "front long-r", "hair top"]
CLOTH = ["topwear"] + [f"{n}-{s}" for s in "rl" for n in ("arm_upper", "arm_fore", "hand_rest")]


def check():
    """数字の点検。外れ = 終了コード 1
    1 服の形: 下ろした姿の服(胴・袖・下ろした手)の影絵が ai6 と同じか(違う画素の割合。スカートの広がりの分だけ増える)
    2 服の絵: 下ろした姿の袖が、生成の着た姿(gen_rest)と同じ色か(見えている袖の所の平均の差。0〜255)
    3 帽子のずれ: 帽子の縁の下の点と、同じ所の前髪の点の動きの差(頭の向き・かしげ・体の傾き 16 姿の最大 px)
    4 はみ出し: 帽子の縁より上で、帽子(毛の縁の 3px を含む)に隠れずに見える髪の画素(17 姿の最大。正面は 0 のはず)"""
    import asyncio
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    os.environ.setdefault("AI_RIG_MODEL", "ai7")
    import kf_cdp, base64, io
    bad = 0

    def only_js(names):
        return f"const O={json.dumps(names)};p.layers.forEach(L=>{{if(L.meta._v0===undefined)L.meta._v0=L.meta.visible;L.meta.visible=O.includes(L.name)&&L.meta._v0}});"

    async def shot(pg, key, names, P=None, box=None):
        await pg.pose(key, P or {}, pre=only_js(names) if names else "")
        x, y, w, h = box or (0, 0, 960, 1400)
        im = await pg.shot_view(key, (x, y, w, h), bg=(0, 0, 0, 0))
        return np.asarray(im.convert("RGBA"), np.float32)

    async def run():
        out = {}
        async with kf_cdp.Page() as pg:
            await pg.puppet("santa7")
            # 1・2: 服(ai7 と ai6 の下ろした姿)
            c7 = await shot(pg, "santa7", CLOTH)
            out["c7"] = c7
            H = await shot(pg, "santa7", ["santa_hat", "santa_pom"], None, (200, -100, 600, 500))
            out["hat0"] = H
            res = []
            for P in POSES:
                hm = (await shot(pg, "santa7", ["santa_hat", "santa_pom"], P, (200, -100, 600, 500)))[..., 3] > 127
                hr = (await shot(pg, "santa7", HAIR, P, (200, -100, 600, 500)))[..., 3] > 127
                # 帽子の縁の下の点(正面の絵の縁の下 6px)の、帽子と前髪の動き
                res.append((P, hm, hr))
            out["poses"] = res
            pts = []
            for x in range(350, 621, 30):
                pts.append(x)
            out["pts"] = pts
            # 縁の下の点: 正面の帽子の、その列のいちばん下の画素 − 6px
            hm0 = res[0][1]
            items = []
            for x in pts:
                col = np.where(hm0[:, x - 200])[0]
                if len(col): items.append(x); 
            yb = {x: int(np.where(hm0[:, x - 200])[0].max()) - 100 - 6 for x in items}
            drift = []
            for P, _, _ in res:
                a = await pg.points("santa7", [["santa_hat", x, yb[x]] for x in items], P)
                b = await pg.points("santa7", [["front hair", x, yb[x]] for x in items], P)
                drift.append((P, max(float(np.hypot(p[0] - q[0], p[1] - q[1])) for p, q in zip(a, b))))
            out["drift"] = drift
            # 5 鈴: 結び目・鈴の真ん中・鈴の下の点の、鈴と編み込み(同じ所)の動き
            BP = [[651, 288], [651, 314], [651, 336]]
            bd = []
            for P, _, _ in res:
                a = await pg.points("santa7", [["santa_bell", x, y] for x, y in BP], P)
                b = await pg.points("santa7", [["braid", x, y] for x, y in BP], P)
                bd.append((P, max(float(np.hypot(p[0] - q[0], p[1] - q[1])) for p, q in zip(a, b))))
            out["bell"] = bd
        await_pg_ai6 = None
        os.environ["AI_RIG_MODEL"] = "ai6"
        import importlib, kf_model
        importlib.reload(kf_model); importlib.reload(kf_cdp)
        async with kf_cdp.Page() as pg:
            await pg.puppet("santa6")
            out["c6"] = await shot(pg, "santa6", CLOTH)
        return out

    o = asyncio.run(run())
    # 1 服の形
    a7, a6 = o["c7"][..., 3] > 127, o["c6"][..., 3] > 127
    diff = a7 ^ a6; n = int(diff.sum()); rate = n / a6.sum()
    extra = int((a7 & ~a6).sum()); miss = int((a6 & ~a7).sum())
    ok = miss / a6.sum() <= 0.01
    bad += not ok
    print(f"1 服の形(下ろした姿・胴 + 袖 + 下ろした手の影絵を ai6 と比べる): 違う画素 {n}({rate * 100:.2f}%)= ai7 だけ {extra}(スカートの広がり)・ai6 だけ {miss}({miss / a6.sum() * 100:.2f}%。合格: ai6 だけ 1% まで){'' if ok else ' ← 外れ'}")
    # 2 服の絵
    MR = register()
    R = np.asarray(Image.open(f"{S}/gen_rest.png").convert("RGBA"), np.float32)
    pm = R.copy(); pm[..., :3] *= pm[..., 3:4] / 255
    Rw = cv2.warpAffine(pm, np.float32(MR), (960, 1400), flags=cv2.INTER_AREA)
    Rw[..., :3] /= np.maximum(Rw[..., 3:4] / 255, 1e-6)
    sl = a7 & (Rw[..., 3] > 240) & (o["c7"][..., 3] > 250)
    sl &= ndi.binary_erosion(sl, iterations=4)
    d = np.abs(o["c7"][..., :3] - Rw[..., :3]).mean(-1)[sl]
    ok = float(np.median(d)) <= 25
    bad += not ok
    print(f"2 服の絵(下ろした姿 − 生成の着た姿。両方に絵のある所 {int(sl.sum())} 画素): 差の中央値 {np.median(d):.1f}・平均 {d.mean():.1f}(0〜255。合格: 中央値 25 まで。袖の太さ・袖口の高さを ai6 に合わせて写したずれの分は残る){'' if ok else ' ← 外れ'}")
    # 3 帽子のずれ
    worst = max(o["drift"], key=lambda t: t[1])
    ok = worst[1] <= 4
    bad += not ok
    print(f"3 帽子のずれ(帽子の縁の下の点 − 同じ所の前髪の点。{len(o['drift'])} 姿): 最大 {worst[1]:.1f}px({json.dumps(worst[0])}。合格 4px まで){'' if ok else ' ← 外れ'}")
    # 4 はみ出し
    rows = []
    for P, hm, hr in o["poses"]:
        cnt = 0
        hd = ndi.binary_dilation(hm, iterations=3)          # 毛の縁(半透明)の下の 3px は数えない
        hc = np.where(hm.any(0))[0]
        c0, c1 = hc.min(), hc.max()
        tip_y = int(np.where(hm[:, c0])[0].mean())          # 縁の左の端の高さ
        for c in range(hm.shape[1]):
            col = np.where(hm[:, c])[0]
            if len(col): lim = col.max() - 8                  # 帽子のある列: 帽子の下の端より上
            elif c < c0: lim = tip_y - 8                       # 帽子より左: 縁の左の端より上
            else: continue                                     # 右(ぽんぽんの先の下)は髪が垂れるので見ない
            if c >= c0 and len(col) and col.max() > 100 + 190: continue   # 帽子の先(垂れた所)の列は見ない
            cnt += int((hr[:max(0, lim), c] & ~hd[:max(0, lim), c]).sum())
        rows.append((P, cnt))
    worst = max(rows, key=lambda t: t[1])
    ok = rows[0][1] <= 10 and worst[1] <= 150
    bad += not ok
    print(f"4 はみ出し(帽子の縁より上で、隠れずに見える髪の画素。{len(rows)} 姿): 正面 {rows[0][1]}・最大 {worst[1]}({json.dumps(worst[0])}。合格: 正面 10・最大 150 まで){'' if ok else ' ← 外れ'}")
    for P, c in rows:
        if c: print("   ", json.dumps(P), c)
    # 5 鈴(リボンの代わり)
    names = [l["name"] for l in json.loads(open(f"{DST}/model.json").read())["layers"]]
    worst = max(o["bell"], key=lambda t: t[1])
    ok = worst[1] <= 2 and "ribbon" not in names and "santa_bell" in names
    bad += not ok
    print(f"5 鈴(結び目・鈴の真ん中・下の点 − 同じ所の編み込みの点。{len(o['bell'])} 姿): 最大 {worst[1]:.1f}px({json.dumps(worst[0])}。合格 2px まで)・リボンの層 {'有り ← 外れ' if 'ribbon' in names else '無し'}{'' if ok else ' ← 外れ'}")
    return 1 if bad else 0


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("cmd", choices=["hat", "dress", "trim", "hairmask", "bell", "check"]); a = ap.parse_args()
    sys.exit({"hat": hat, "dress": dress, "trim": trim, "hairmask": hairmask, "bell": bell, "check": check}[a.cmd]() or 0)


if __name__ == "__main__":
    main()
