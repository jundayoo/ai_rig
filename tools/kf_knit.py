"""ニットのあい(ai9。台帳 F74): ai6 の層の形(アルファ・箱・網・親子・設定)はそのままに、服の絵だけを生成したニットのカーディガンに替え、
ニットと腕の紐の色を画面で替えられるように、色替えの印の絵(rig.json の recolor)を作る。kf_santa.py(ai7)を写して直した物。

生成した絵(Codex の無料 image_gen。頼んだ文は source/knit/prompt_*.txt):
  source/knit/base_rest.png・base_noarms.png = 生成に渡した下敷き(ai6 の服だけを描いた絵。キャンバスの 80,330 から 800×1200。source/santa と同じ物)
  source/knit/knit_jun_ref.jpg = じゅんのフィギュアの写真(服のデザインだけを写す)
  source/knit/gen_rest.png = 着た姿 / gen_noarms.png = 腕を抜いた胴(どちらも透過・1024×1536)
使い方(作業ツリーで):
  uv run -q --with pillow --with numpy --with scipy --with opencv-python-headless python tools/kf_knit.py dress    # 服の層の絵(胴・袖・縁取り・袖口・袖先の手・拍手の袖)
  … tools/kf_knit.py mask     # 色替えの印の絵(models/ai9/layers/recolor/*.png)と rig.json の recolor
  … --with websockets tools/kf_knit.py check   # 数字の点検(要: Chrome とサーバー。kf_cdp と同じ。AI_RIG_TAB=':8799/' など)
model.json の紐(string-r / string-l)を隠すのは手で(ai7 と同じ visible: false)。
袖の絵: ai6 の下ろした姿で見えている所は、生成の絵を上腕・前腕ごとに位置合わせ(ECC)して取り、隠れている所は一番近い布の色で埋める。
縁取り・しわ・袖先の手・拍手の袖は、ai6 の布の色との明るさの比で、ニットの生成りに塗り替える(編み目の柄は無い = 妥協)。
胴は ai6 のアルファのまま(形を変えない)。生成の服が無い縁は近い画素で埋める。
"""
import sys, os, json, argparse
import numpy as np, cv2, scipy.ndimage as ndi
from PIL import Image
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
S = f"{ROOT}/source/knit"
SRC, DST = f"{ROOT}/models/ai6", f"{ROOT}/models/ai9"
lum = lambda a: a[..., 0] * 0.299 + a[..., 1] * 0.587 + a[..., 2] * 0.114


def is_skin(a):
    """肌(ピンク寄り)。生成り(r − g が小さい)と茶色のトグル(暗い)は肌にしない"""
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    return (r - g > (g - b) + 5) & (r - g > 6) & (r > 160)       # 肌 r−g 17〜90・g−b 6〜18(鎖骨の下の明るい肌も)/ 生成り r−g 10〜24・g−b 18〜29


def register():
    base = np.asarray(Image.open(f"{S}/base_rest.png").convert("RGB"), np.float32)
    bm = (np.abs(base - 217).max(-1) > 6).astype(np.float32)
    bn_ = np.asarray(Image.open(f"{S}/base_noarms.png").convert("RGB"), np.float32)
    bnm = (np.abs(bn_ - 217).max(-1) > 6).astype(np.float32)
    def reg(img, tgt):
        a = img[..., 3] / 255
        H, W = tgt.shape
        ys, xs = np.where(a > 0.5); ty, tx = np.where(tgt > 0.5)
        sx = (tx.max() - tx.min()) / (xs.max() - xs.min()); sy = (ty.max() - ty.min()) / (ys.max() - ys.min())
        s = (sx + sy) / 2
        M = np.float32([[s, 0, tx.min() - s * xs.min()], [0, s, ty.min() - s * ys.min()]])
        src = cv2.GaussianBlur(a.astype(np.float32), (0, 0), 3)
        dst = cv2.GaussianBlur(tgt.astype(np.float32), (0, 0), 3)
        Mi = cv2.invertAffineTransform(M)
        cc, Mi = cv2.findTransformECC(dst, src, Mi.astype(np.float32), cv2.MOTION_AFFINE, (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 500, 1e-7), None, 5)
        M = cv2.invertAffineTransform(Mi)
        w = cv2.warpAffine(a, M, (W, H))
        iou = ((w > 0.5) & (tgt > 0.5)).sum() / ((w > 0.5) | (tgt > 0.5)).sum()
        return M, cc, iou
    R = np.asarray(Image.open(f"{S}/gen_rest.png").convert("RGBA"), np.float32)
    N = np.asarray(Image.open(f"{S}/gen_noarms.png").convert("RGBA"), np.float32)
    MR, cc, iou = reg(R, bm); print("着た姿 → 下敷き  cc %.3f iou %.3f" % (cc, iou))
    MN, cc2, iou2 = reg(N, bnm); print("腕なし → 下敷き  cc %.3f iou %.3f" % (cc2, iou2))
    T = np.float32([[1, 0, 80], [0, 1, 330]])
    comp = lambda M: (np.vstack([T, [0, 0, 1]]) @ np.vstack([M, [0, 0, 1]]))[:2]
    return comp(MR), comp(MN)


W, HX = 960, 1400


def layers6():
    m6 = json.loads(open(f"{SRC}/model.json").read())
    return {l["name"]: l for l in m6["layers"]}


def canvas(LY, name, base=SRC):
    L = LY[name]; im = np.asarray(Image.open(f"{base}/{L['file']}").convert("RGBA"), np.float32)
    o = np.zeros((HX, W, 4), np.float32); h, w = im.shape[:2]
    y0, x0 = L["y"], L["x"]
    ys, xs = slice(max(0, y0), min(HX, y0 + h)), slice(max(0, x0), min(W, x0 + w))
    o[ys, xs] = im[ys.start - y0:ys.stop - y0, xs.start - x0:xs.stop - x0]
    return o


def warp(img, M):
    pm = img.copy(); pm[..., :3] *= pm[..., 3:4] / 255
    w = cv2.warpAffine(pm, np.float32(M), (W, HX), flags=cv2.INTER_AREA, borderValue=(0, 0, 0, 0))
    w[..., :3] /= np.maximum(w[..., 3:4] / 255, 1e-6); return w


def fill_nearest(rgb, valid):
    idx = ndi.distance_transform_edt(~valid, return_distances=False, return_indices=True)
    return rgb[idx[0], idx[1]]


# 服の層(色替えの印も、この並びの層に付ける)
def cloth_layers(LY):
    out = ["topwear"]
    for s in "rl":
        out += [f"arm_upper-{s}", f"arm_fore-{s}", f"arm_elbowcap-{s}", f"arm_elbowsoft-{s}", f"hand_sleevecuff-{s}", f"hand_wristcuff-{s}",
                f"arm_rim-{s}", f"arm_rimsoft-{s}", f"arm_elbowcreasen-{s}", f"arm_elbowcreasep-{s}", f"hand_sleeve-{s}", f"sleeve_clap-{s}", f"sleeve_clapback-{s}"]
    return [n for n in out if n in LY]


def dress():
    """服の層の絵。紐の編み上げとトグルは別の層(parts)なので、ここでは紐とトグルを抜いた生成(gen_clean_*)から写す"""
    LY = layers6()
    def save(name, rgba):
        L = LY[name]; w_, h_ = Image.open(f"{SRC}/{L['file']}").size
        crop = rgba[L["y"]:L["y"] + h_, L["x"]:L["x"] + w_]
        Image.fromarray(np.uint8(np.clip(crop, 0, 255).round()), "RGBA").save(f"{DST}/{L['file']}")
    MR, MN = register()            # 合わせ方は紐とトグルのある生成(gen_rest)で測る(抜いた生成は同じ位置に描かれている)
    R = np.asarray(Image.open(f"{S}/gen_clean_rest.png").convert("RGBA"), np.float32)
    N = np.asarray(Image.open(f"{S}/gen_clean_noarms.png").convert("RGBA"), np.float32)
    is_cloth = lambda a: (a[..., 3] > 230) & ~is_skin(a)
    A = {n: canvas(LY, n) for n in LY if n.startswith(("arm_", "hand_", "sleeve_")) or n == "topwear"}
    top_a = A["topwear"][..., 3] / 255
    fore_a = {s: A[f"arm_fore-{s}"][..., 3] / 255 for s in "rl"}
    hand_a = {s: A[f"hand_rest-{s}"][..., 3] / 255 for s in "rl"}
    up_vis = {s: A[f"arm_upper-{s}"][..., 3] / 255 * (1 - top_a) * (1 - fore_a[s]) for s in "rl"}
    # ---- 腕は、上腕・前腕ごとに位置を合わせ直す
    def fit(tgt, M0):
        cloth = is_cloth(R).astype(np.float32)
        Mi = cv2.invertAffineTransform(np.float32(M0))
        near = cv2.warpAffine(ndi.binary_dilation(tgt > 0.5, iterations=30).astype(np.float32), Mi, (R.shape[1], R.shape[0])) > 0.5
        src = cv2.GaussianBlur(cloth * near, (0, 0), 2)
        dst = cv2.GaussianBlur((tgt > 0.5).astype(np.float32), (0, 0), 2)
        cc, Mi2 = cv2.findTransformECC(dst, src, Mi.astype(np.float32), cv2.MOTION_AFFINE, (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 400, 1e-7), None, 5)
        M = cv2.invertAffineTransform(Mi2)
        w = cv2.warpAffine(cloth * near, M, (W, HX)) > 0.5
        return M, (w & (tgt > 0.5)).sum() / (w | (tgt > 0.5)).sum()
    MP = {}
    for s in "rl":
        MP[("up", s)], i1 = fit(up_vis[s], MR)
        MP[("fo", s)], i2 = fit(fore_a[s], MR)
        print(s, "上腕 iou %.3f 前腕 iou %.3f" % (i1, i2))
    # 合わせ方を残す(parts が紐を上腕の合わせ方で・トグルを胴の合わせ方で写す)
    json.dump({"_doc": "生成(1024×1536)→ キャンバスの合わせ方(2×3 の行列)。kf_knit.py dress が書き、parts / check が読む",
               "MR": np.asarray(MR).tolist(), "MN": np.asarray(MN).tolist(), **{f"{p}-{s}": np.asarray(MP[(p, s)]).tolist() for (p, s) in MP}},
              open(f"{S}/fit.json", "w"), ensure_ascii=False)
    def sleeve_layer(name, part, s, vis):
        L = A[name]; Sx = warp(R, MP[(part, s)])
        # 生成の袖の輪郭の線(暗い縁の 4px)は使わない。ai6 の袖が生成より太い所へ線の色を引き伸ばすと、縁に茶色の筋が出た
        valid = ndi.binary_erosion(is_cloth(Sx), iterations=4) & (vis > 0.5) & (lum(Sx) > 70)
        out = L.copy(); out[..., :3] = fill_nearest(Sx[..., :3], valid)
        save(name, out)
    for s in "rl":
        sleeve_layer(f"arm_upper-{s}", "up", s, up_vis[s])
        sleeve_layer(f"arm_fore-{s}", "fo", s, fore_a[s])
        for n in (f"arm_elbowcap-{s}", f"arm_elbowsoft-{s}", f"hand_sleevecuff-{s}", f"hand_wristcuff-{s}"):
            sleeve_layer(n, "fo", s, fore_a[s] * (A[n][..., 3] > 127))
    # ---- 布の色の比で塗り替える層(縁取り・しわ・袖先の手・拍手の袖)
    old_cloth = A["arm_fore-r"]; oc = (old_cloth[..., 3] > 200) & (old_cloth[..., :3].max(-1) < 110)
    old_base = np.median(old_cloth[..., :3][oc], axis=0)
    Sr = warp(R, MP[("fo", "r")]); sc = is_cloth(Sr) & (fore_a["r"] > 0.5) & (lum(Sr) > 120)
    new_base = np.median(Sr[..., :3][sc], axis=0)
    print("布の色 ai6", old_base.round(), "→ ニット", new_base.round())
    def ratio_recolor(name, drop_pattern=False):
        L = A[name].copy(); rgb = L[..., :3]
        if drop_pattern:
            pat = (rgb[..., 2] - rgb[..., 0] > 50) & (rgb[..., 2] > 100)
            rgb = np.where(pat[..., None], fill_nearest(rgb, (L[..., 3] > 0) & ~pat), rgb)
        ratio = lum(rgb) / max(float(lum(old_base[None, None])[0, 0]), 1)
        new = np.clip(new_base * ratio[..., None], 0, 255)
        old_skin = (L[..., 0] - L[..., 2] > 20) & (L[..., 1] > 85) & (L[..., 0] > 150) & (L[..., 3] > 0)   # ai6 の層の中の肌(黒い布との区別は前の決め方のまま)
        L[..., :3] = np.where(old_skin[..., None], L[..., :3], new)
        save(name, L)
    for s in "rl":
        for n in (f"arm_rim-{s}", f"arm_rimsoft-{s}", f"arm_elbowcreasen-{s}", f"arm_elbowcreasep-{s}"):
            ratio_recolor(n)
        for n in (f"hand_sleeve-{s}", f"sleeve_clap-{s}", f"sleeve_clapback-{s}"):
            ratio_recolor(n, drop_pattern=True)
    # ---- 胴(topwear): 形(アルファ)は ai6 のまま。色は 下ろした姿の見える所 = 着た姿・ほか = 腕なしの胴・どちらも無い所 = 近い画素
    Rw, Nw = warp(R, MR), warp(N, MN)
    ra, na = Rw[..., 3] / 255, Nw[..., 3] / 255
    vis_t = top_a * (1 - fore_a["r"]) * (1 - fore_a["l"]) * (1 - hand_a["r"]) * (1 - hand_a["l"])
    r_ok = (ra > 0.9) & (vis_t > 0.5)
    n_ok = na > 0.9
    rgb = np.where(r_ok[..., None], Rw[..., :3], Nw[..., :3])
    valid = r_ok | n_ok
    knitv = valid & (lum(rgb) > 150) & ~is_skin(rgb)          # 生成の服の無い縁は、ニットの布(生成りの明るい所)で埋める(インナーの色を引き伸ばさない)
    rgb = np.where(valid[..., None], rgb, fill_nearest(rgb, knitv))
    print("胴: 着た姿から %d・腕なしから %d・埋めた %d 画素" % ((r_ok & (top_a > 0)).sum(), (~r_ok & n_ok & (top_a > 0)).sum(), (~valid & (top_a > 0)).sum()))
    save("topwear", np.dstack([rgb, A["topwear"][..., 3]]))
    import kf_neckfill; kf_neckfill.fill("ai9")                  # 首の後ろを布で埋める(じゅん「首の後ろ空いてる」)


# 動く小物の層(じゅん「袖のリボンと真ん中のボタンのやつは動くようにして」)。生成(crop_* を下敷きに、小物だけを透過で)→ 下敷きの切り抜き → 生成の着た姿 → キャンバス
PARTS = {
    # 名前: (生成, 下敷き, 切り抜きの箱 [x0, y0, x1, y1](gen_rest の座標), 合わせ方(fit.json の名前), 下敷きで小物を拾う色)
    "toggle": ("gen_toggle.png", "crop_toggle.png", (365, 290, 665, 740), "MR", "brown"),
    "lace": ("gen_lace.png", "crop_lace.png", (680, 255, 987, 715), "up-l", "dark"),
}
K4 = 4        # 小物の層の絵の倍率(キャンバスの 4 倍。サンタの帽子・鈴と同じ)
# 揺れは強(中の ×1.8。じゅん 2026-12-03「強にして」)
TOGGLE_SPRING = {"hz": 2.2, "damping": 0.3, "gain": 1.26, "maxPx": 4.5, "exp": 1.0, "idlePx": 0}
LACES = ["arm_upper_lace-l", "arm_upper_lace-r"]
LACE_SPRING = {"hz": 1.6, "damping": 0.3, "gain": 1.62, "maxPx": 9.0, "exp": 1.3, "idlePx": 0.3}
STRONG_DOC = "。揺れは強(既定の ×1.8。じゅん 2026-12-03「強にして」)"


def part_map(name):
    """小物の生成(1024×1536)の座標 → キャンバスの座標(3×3)。下敷き(切り抜きを拡大した物)と生成の、小物の形どうしを ECC で合わせ直す"""
    gfile, cfile, (x0, y0, x1, y1), fitname, kind = PARTS[name]
    g = np.asarray(Image.open(f"{S}/{gfile}").convert("RGBA"), np.float32)
    c = np.asarray(Image.open(f"{S}/{cfile}").convert("RGB"), np.float32)
    r, gg, b = c[..., 0], c[..., 1], c[..., 2]
    cm = ((r - b > 38) & (lum(c) < 175)) if kind == "brown" else ((lum(c) < 75) & (np.abs(r - b) < 34))
    gm = g[..., 3] > 127
    if kind == "brown": gm &= (g[..., 0] - g[..., 2] > 38) & (lum(g) < 175)
    else: gm &= lum(g) < 110
    src = cv2.GaussianBlur(gm.astype(np.float32), (0, 0), 4); dst = cv2.GaussianBlur(cm.astype(np.float32), (0, 0), 4)
    M = np.eye(2, 3, dtype=np.float32)
    cc, M = cv2.findTransformECC(dst, src, M, cv2.MOTION_AFFINE, (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 300, 1e-6), None, 5)
    print(name, "生成 → 下敷き ECC %.3f" % cc, np.round(M, 3).tolist())
    G2C_crop = np.linalg.inv(np.vstack([M, [0, 0, 1]]))                       # M: 下敷き → 生成。逆 = 生成 → 下敷き
    s = (x1 - x0) / c.shape[1]
    C2R = np.array([[s, 0, x0], [0, (y1 - y0) / c.shape[0], y0], [0, 0, 1]])    # 下敷き → gen_rest
    F = json.load(open(f"{S}/fit.json"))
    R2C = np.vstack([np.array(F[fitname]), [0, 0, 1]])                          # gen_rest → キャンバス
    return R2C @ C2R @ G2C_crop, g


def parts():
    """紐の編み上げ(arm_upper_lace-l)とトグル 5 個(knit_toggle1〜5)の層・ばね・親子・紐の色替えの印を書く"""
    mj = json.loads(open(f"{DST}/model.json").read())
    rig = json.loads(open(f"{DST}/rig.json").read())
    names = [l["name"] for l in mj["layers"]]
    mj["layers"] = [l for l in mj["layers"] if not (l["name"].startswith("knit_toggle") or l["name"] in LACES)]
    out_layers = {}
    def put(lname, g, G2C, keep):
        a = g.copy(); a[..., 3] *= keep
        ys, xs = np.nonzero(a[..., 3] > 8)
        P = G2C @ np.array([[xs.min(), xs.max() + 1, xs.min(), xs.max() + 1], [ys.min(), ys.min(), ys.max() + 1, ys.max() + 1], [1] * 4])
        bx0, by0 = int(np.floor(P[0].min())) - 2, int(np.floor(P[1].min())) - 2
        bx1, by1 = int(np.ceil(P[0].max())) + 2, int(np.ceil(P[1].max())) + 2
        M = np.diag([K4, K4, 1]) @ np.array([[1, 0, -bx0], [0, 1, -by0], [0, 0, 1]]) @ G2C
        pm = a.copy(); pm[..., :3] *= pm[..., 3:4] / 255
        o = cv2.warpAffine(pm, np.float32(M[:2]), ((bx1 - bx0) * K4, (by1 - by0) * K4), flags=cv2.INTER_AREA)
        o[..., :3] /= np.maximum(o[..., 3:4] / 255, 1e-6)
        Image.fromarray(np.uint8(np.clip(o, 0, 255).round())).save(f"{DST}/layers/{lname}.png")
        ent = {"name": lname, "file": f"layers/{lname}.png", "x": bx0, "y": by0, "w": bx1 - bx0, "h": by1 - by0, "visible": True, "opacity": 1.0}
        # 絵の中の小物の上の端・下の端(キャンバス)= ばねの根元と先
        yy, xx = np.nonzero(o[..., 3] > 127)
        out_layers[lname] = (ent, o, (bx0 + xx / K4, by0 + yy / K4))
        print(lname, "箱", bx0, by0, bx1 - bx0, by1 - by0)
    # トグル: つながった形ごとに 1 層(輪の上の端を根元に、留め具の先が揺れる)
    G2C, g = part_map("toggle")
    lab, n = ndi.label(ndi.binary_dilation(g[..., 3] > 8, iterations=3))
    comps = sorted([i for i in range(1, n + 1) if (lab == i).sum() > 2000], key=lambda i: np.nonzero(lab == i)[0].mean())
    assert len(comps) == 5, f"トグルが 5 個に分かれない: {len(comps)}"
    for k, i in enumerate(comps, 1):
        put(f"knit_toggle{k}", g, G2C, (lab == i).astype(np.float32))
    G2C, g = part_map("lace")
    # 上腕の袖の絵(arm_upper-l)の形で切る(同じ動きなので、どの姿でも袖の外へ出ない。房の先だけは揺れで出る)
    up = canvas(layers6(), "arm_upper-l", DST)[..., 3] / 255
    clip = cv2.warpAffine(ndi.gaussian_filter(ndi.binary_erosion(up > 0.5, iterations=1).astype(np.float32), 0.8), cv2.invertAffineTransform(np.float32(G2C[:2])), (g.shape[1], g.shape[0]), flags=cv2.INTER_LINEAR)
    put("arm_upper_lace-l", g, G2C, clip)
    # 右腕の紐(じゅん「紐反転するだけでいけそうじゃない」): 左の紐を左右反転して、右の上腕の袖(arm_upper-r)へ。
    # 反転の軸は左右の袖の形が重なる所(x → 967 − x)+ ECC の平行移動の直し(1px ほど)。切り抜きは左と同じ(右の袖のアルファを 1px 削ってぼかし 0.8)
    upr = canvas(layers6(), "arm_upper-r", DST)[..., 3] / 255
    Fm = np.float32([[-1, 0, 967], [0, 1, 0]]); mir = cv2.warpAffine(up.astype(np.float32), Fm, (W, HX))
    T = np.eye(2, 3, dtype=np.float32)
    _, T = cv2.findTransformECC(cv2.GaussianBlur(upr.astype(np.float32), (0, 0), 2), cv2.GaussianBlur(mir, (0, 0), 2), T, cv2.MOTION_TRANSLATION, (3, 300, 1e-7), None, 5)
    MIR = np.array([[-1, 0, 967 - T[0, 2]], [0, 1, -T[1, 2]], [0, 0, 1]])        # 左のキャンバス → 右のキャンバス
    G2Cr = MIR @ G2C
    print("右の紐: 反転 x → %.2f − x・y %+.2f" % (MIR[0, 2], MIR[1, 2]))
    clipr = cv2.warpAffine(ndi.gaussian_filter(ndi.binary_erosion(upr > 0.5, iterations=1).astype(np.float32), 0.8), cv2.invertAffineTransform(np.float32(G2Cr[:2])), (g.shape[1], g.shape[0]), flags=cv2.INTER_LINEAR)
    put("arm_upper_lace-r", g, G2Cr, clip * clipr)
    # 並び: トグルは胴の紐(string-l)のすぐ後(胴の上・腕の下)。紐の編み上げは見た目で右の袖の前腕(arm_rim-l)のすぐ後(前腕の袖が肘で上腕に重なる所より上)
    names = [l["name"] for l in mj["layers"]]
    i_t = names.index("string-l") + 1
    mj["layers"][i_t:i_t] = [out_layers[f"knit_toggle{k}"][0] for k in range(1, 6)]
    names = [l["name"] for l in mj["layers"]]
    i_l = names.index("arm_rim-l") + 1
    mj["layers"][i_l:i_l] = [out_layers["arm_upper_lace-l"][0]]
    names = [l["name"] for l in mj["layers"]]
    i_r = names.index("arm_rim-r") + 1                                       # 右の紐は arm_rim-r のすぐ後(左と対称)
    mj["layers"][i_r:i_r] = [out_layers["arm_upper_lace-r"][0]]
    open(f"{DST}/model.json", "w").write(json.dumps(mj, ensure_ascii=False, indent=1) + "\n")
    # 親子・ばね(rig.json)
    for s, spn in (("l", "knitLace"), ("r", "knitLaceR")):
        up = rig["layers"][f"arm_upper-{s}"]
        rig["layers"][f"arm_upper_lace-{s}"] = {"role": "body", "cell": 8, "arm": dict(up["arm"]), "spring": spn,
                                            "_doc": f"腕の編み上げの紐(F74{'' if s == 'l' else '。右は左の紐の左右反転'})。上腕の袖(arm_upper-{s})と同じ動き(arm.seg sleeve・rigid upper)= 腕に貼りついて動き、結び目から下の房だけ ばね {spn} で揺れる"}
    for k in range(1, 6):
        rig["layers"][f"knit_toggle{k}"] = {"role": "body", "spring": f"knitTog{k}",
                                           "_doc": "胸のトグル(F74)。胴(topwear)と同じ役 body = デフォーマ body の子(体の向き・傾き・呼吸について行く)。輪の上の端から下が ばねで小さく揺れる"}
    sp = rig.setdefault("springs", {})
    for k in range(1, 6):
        ent, o, (X, Y) = out_layers[f"knit_toggle{k}"]
        sp[f"knitTog{k}"] = {"_doc": f"トグル {k}(F74)。輪の上の端 rootY から留め具の下の端 tipY へ、体を振ると小さく遅れて揺れる", "rootX": round(float(np.median(X)), 1),
                             "rootY": round(float(Y.min()), 1), "tipY": round(float(Y.max()), 1), **TOGGLE_SPRING}
        sp[f"knitTog{k}"]["_doc"] += STRONG_DOC
    for lname, spn, hz, side in (("arm_upper_lace-l", "knitLace", 1.6, ""), ("arm_upper_lace-r", "knitLaceR", 1.5, "右")):
        ent, o, (X, Y) = out_layers[lname]
        # 結び目 = 紐の絵の下から 3 割の高さの辺り(房はその下)。紐の下の端 = 房の先
        knot = float(Y.max() - 0.3 * (Y.max() - Y.min()))
        near = np.abs(Y - knot) < 3
        sp[spn] = {"_doc": f"{side}腕の編み上げの紐の房(F74)。結び目 rootY から房の先 tipY へ、腕の動き(上腕の袖と同じ動き)と体の向きで遅れて揺れる"
                           + ("(hz は左と少しずらす = 左右が同じ拍で揺れない)" if side else "") + STRONG_DOC, "rootX": round(float(np.median(X[near])), 1),
                   "rootY": round(knot, 1), "tipY": round(float(Y.max()), 1), **LACE_SPRING, "hz": hz}
    rig["_knitPartsDoc"] = "ニットの小物(F74。tools/kf_knit.py parts が書く): arm_upper_lace-l / -r = 腕の編み上げの紐(上腕の袖と同じ動き + ばね knitLace / knitLaceR。右は左の反転)・knit_toggle1〜5 = 胸のトグル(役 body = デフォーマ body の子 + ばね knitTog1〜5)。揺れは強(じゅん「強にして」)"
    open(f"{DST}/rig.json", "w").write(json.dumps(rig, ensure_ascii=False, indent=1) + "\n")


def classify(rgba, inner_blob=False):
    """層の絵(キャンバス)→ ニットの割合(0〜1)。肌は 0。胴(inner_blob)は首元の黒いインナー(暗い所のいちばん大きなかたまり)も 0"""
    rgb = rgba[..., :3]; l = lum(rgb)
    knit = ~is_skin(rgb) & (rgba[..., 3] > 0)
    if inner_blob:
        dark = (l < 80) & (np.abs(rgb[..., 0] - rgb[..., 2]) < 34) & (rgba[..., 3] > 127)
        dark[620:] = False                                   # インナーは首元(キャンバスの y 620 より上)
        lab, n = ndi.label(dark)
        if n:
            big = lab == 1 + int(np.argmax(ndi.sum(dark, lab, range(1, n + 1))))
            big = ndi.binary_dilation(ndi.binary_fill_holes(big), iterations=1)
            knit &= ~big
        # 肌の中に島のように残る明るい所(鎖骨の下の照り。肌の色の決め方から漏れる)は、ニットにしない(300 画素より小さい島)
        lab, n = ndi.label(knit & (rgba[..., 3] > 127))
        if n:
            sz = ndi.sum(knit, lab, range(1, n + 1))
            knit &= ~np.isin(lab, 1 + np.where(sz < 300)[0])
    return knit.astype(np.float32)


def mask():
    LY = layers6()
    m9 = json.loads(open(f"{DST}/model.json").read()); L9 = {l["name"]: l for l in m9["layers"]}
    os.makedirs(f"{DST}/layers/recolor", exist_ok=True)
    knit_px = []
    entries = {}
    def write(name, k, s, L, shape, sh=None):
        h_, w_ = shape
        out = np.zeros((h_, w_, 4), np.uint8); out[..., 3] = 255
        out[..., 0] = np.uint8(np.clip(k * 255, 0, 255).round()); out[..., 1] = np.uint8(np.clip(s * 255, 0, 255).round())
        if sh is not None: out[..., 2] = np.uint8(np.clip(sh * 0.5 * 255, 0, 255).round())     # B = ニットだけの陰の濃さ ÷ 2(境目の混ざった画素で使う)
        f = "layers/recolor/" + os.path.basename(L["file"])
        Image.fromarray(out, "RGBA").save(f"{DST}/{f}")
        entries[name] = f
    ks = {}
    for name in cloth_layers(LY):
        im = canvas(L9, name, DST)
        a = im[..., 3] > 127
        if not a.any(): continue
        k = classify(im, inner_blob=(name == "topwear"))
        knit_px.append(im[..., :3][a & (k > 0.99)])
        ks[name] = (im, k)
    kb = np.median(np.concatenate(knit_px), axis=0); blum = float(lum(kb[None])[0])
    unmixed = 0
    for name, (im, k) in ks.items():
        rgb = im[..., :3]; al = im[..., 3]
        # 境目の混ざった画素(F75。じゅん「V字のところがジャギってる」): 絵の画素 = a × ニット + (1 − a) × となりの色(インナー・肌)。
        # 印を 0 / 1 で切ると、0 の側の画素に生成りの分が残り、色を替えると明るい縁になる。近くの「ニットだけの画素」と「となりだけの画素」の色から a を解いて印にする
        kn = k > 0.5; solid = al > 200
        pure_k = ndi.binary_erosion(kn & solid, iterations=2); pure_o = ndi.binary_erosion(~kn & solid, iterations=2)
        band = (ndi.binary_dilation(kn, iterations=3) & ndi.binary_dilation(~kn & (al > 0), iterations=3)) & (al > 0)
        kf = k.copy(); sh = np.where(kn, lum(rgb) / blum, 0).astype(np.float32)
        if pure_k.any() and pure_o.any():
            dk, ik = ndi.distance_transform_edt(~pure_k, return_indices=True); do, io = ndi.distance_transform_edt(~pure_o, return_indices=True)
            Kc = rgb[ik[0], ik[1]]; Oc = rgb[io[0], io[1]]
            d = Kc - Oc; dd = (d * d).sum(-1)
            ok = band & (dk <= 5) & (do <= 5) & (dd > 30 ** 2)
            av = np.clip(((rgb - Oc) * d).sum(-1) / np.maximum(dd, 1), 0, 1)
            res = np.abs(rgb - (Oc + av[..., None] * d)).max(-1)
            ok &= res < 24                                   # 2 色の混ざりで説明できる画素だけ(間に輪郭の線がある所 = 3 色目は、元の 0 / 1 のまま)
            # 首の切り抜きの縁(じゅん「首の後ろ空いてる」): ニットと肌の間に暗い輪郭の線がある所では、線に寄って暗くなったニット・肌の画素が
            # たまたま「ニット + 肌」の直線に乗り、ニットの画素が 0.4〜0.5(生成りが残る点々)・肌の画素が 1(肌が暗く塗られる)になっていた。
            # 両どなりより 40 以上暗い画素(輪郭の線)から 3px 以内は割合を解かない(V 字はとなりのインナーが暗いので、線にならず今までどおり)
            # 胴(topwear)だけ。袖先の手(hand_sleeve)は指のまわりが白い画素で、線の向こうを 0 にすると白い縁が出たので、今までどおり
            line = band & (lum(rgb) < np.minimum(lum(Kc), lum(Oc)) - 40) & (name == "topwear")
            near = ndi.binary_dilation(line, iterations=3)
            ok &= ~near
            # 線のとなりの画素は、線のどちら側か(いちばん近い線の画素から、その画素の向きへ 3〜6px 先がニットか肌か。多い方)で 1 / 0 に分ける
            # (線の茶色が混ざったニットは赤みが出て、肌の決め方 is_skin では肌になり、生成りの点々として残っていた)
            near &= band & ~line
            side = kn.copy()
            if line.any():
                dl, (ly, lx) = ndi.distance_transform_edt(~line, return_indices=True)
                yy, xx = np.nonzero(near)
                uy, ux = (yy - ly[yy, xx]) / np.maximum(dl[yy, xx], 1e-6), (xx - lx[yy, xx]) / np.maximum(dl[yy, xx], 1e-6)
                votes = np.zeros(len(yy))
                for t in (3, 4, 5, 6):
                    qy = np.clip(np.round(ly[yy, xx] + uy * t).astype(int), 0, kn.shape[0] - 1); qx = np.clip(np.round(lx[yy, xx] + ux * t).astype(int), 0, kn.shape[1] - 1)
                    votes += np.where(kn[qy, qx], 1, -1)
                side[yy, xx] = np.where(votes == 0, kn[yy, xx], votes > 0)
                # 線の画素そのもの: いちばん暗い線の色(5×5 の中)と「ニット」「肌」のどちらを混ぜた色に近いか(線の外側の薄い所はニットか肌が混ざっている)
                lm_ = lum(rgb)
                yy, xx = np.nonzero(line)
                win = [(dy, dx) for dy in range(-2, 3) for dx in range(-2, 3)]
                best = np.full(len(yy), 999.0); Dl = rgb[yy, xx].copy()
                for dy, dx in win:
                    qy = np.clip(yy + dy, 0, kn.shape[0] - 1); qx = np.clip(xx + dx, 0, kn.shape[1] - 1)
                    take = line[qy, qx] & (lm_[qy, qx] < best); best = np.where(take, lm_[qy, qx], best); Dl[take] = rgb[qy, qx][take]
                def seg_res(A):
                    e = A - Dl; t = np.clip(((rgb[yy, xx] - Dl) * e).sum(-1) / np.maximum((e * e).sum(-1), 1), 0, 1)
                    return np.abs(rgb[yy, xx] - (Dl + t[:, None] * e)).max(-1)
                rk, ro = seg_res(Kc[yy, xx]), seg_res(Oc[yy, xx])
                side[yy, xx] = np.where(rk + 2 < ro, True, np.where(ro + 2 < rk, False, kn[yy, xx]))
                near |= line
            kf[near] = side[near].astype(np.float32); sh[near & side] = (lum(rgb) / blum)[near & side]
            av = np.where(av < 0.1, 0, np.where(av > 0.95, 1, av))
            kf[ok] = av[ok]; sh[ok] = lum(Kc)[ok] / blum
            unmixed = unmixed + int(ok.sum())
        if name == "topwear":
            # 首の後ろ(じゅん「首の後ろ空いてる」。tools/kf_neckfill.py): 下ろした姿で首の層の下にある所のうち ai6 で布の所は、ぜんぶニット(1)。
            # 首の縁の半透明の下(下ろした姿を変えないため絵は埋めていない、えりの元の縁の線と 1〜2px の肌)も、色を替えた時はニットの色になる(首が動いても肌の点々が出ない)
            t6 = canvas(LY, "topwear"); nb = (canvas(L9, "neck", DST)[..., 3] > 0) & (t6[..., 3] > 0) & ~is_skin(t6[..., :3]) & (al > 0)
            nb[480:] = False
            kf[nb] = 1; sh[nb] = (lum(rgb) / blum)[nb]
        inner = al > 160                                     # 縁(半透明)は内側の値を写す
        if inner.any(): kf = fill_nearest(kf, inner); sh = fill_nearest(sh, inner)
        L = L9[name]; w_, h_ = Image.open(f"{DST}/{L['file']}").size
        cut = lambda v: v[L["y"]:L["y"] + h_, L["x"]:L["x"] + w_]
        write(name, cut(kf), np.zeros((h_, w_)), L, (h_, w_), cut(sh))
        print(f"{name:22s} ニット {int((cut(kf) > 0.5).sum()):7d}")
    print("境目で割合を解いた画素", unmixed)
    # 紐の編み上げの層: 絵の全部が紐(G)
    str_px = []
    for ln in LACES:
        L = L9[ln]; im = np.asarray(Image.open(f"{DST}/{L['file']}").convert("RGBA"), np.float32)
        write(ln, np.zeros(im.shape[:2]), np.ones(im.shape[:2]), L, im.shape[:2])
        if ln == "arm_upper_lace-l": str_px = im[..., :3][im[..., 3] > 200]          # 元の色は左の紐で測る(右は同じ絵の反転)
    hexc = lambda c: "#" + "".join(f"{int(round(v)):02x}" for v in c)
    sb = np.median(str_px, axis=0)
    rig = json.loads(open(f"{DST}/rig.json").read())
    rig["_recolorDoc"] = ("recolor = 色替え(画面で色を選ぶ。runtime/puppet.js の setRecolor(組, '#rrggbb'))。groups.<組> = { ch: 印の絵の何番目の色(0 = R・1 = G), base: 元の絵の色(印の所の中央値。これと同じ色・null = 元の絵のまま), label: 画面の名前 }。"
                          "layers.<層> = 印の絵(層の絵と同じ大きさ。R・G = その組へ替える割合)。替えた色 = 選んだ色 × 陰の濃さ(画素の明るさ ÷ base の明るさ。kf_haircolor.py と同じ考え)。"
                          "色を替えている間だけ、その層を色替え用のシェーダー(FS_RC)で描く(替えていない層・モデルは今までのシェーダーのまま = 1 画素も変わらない)。絵と印は tools/kf_knit.py dress / parts / mask が書く")
    G0 = (rig.get("recolor") or {}).get("groups", {})
    keep = lambda g: {"start": G0[g]["start"]} if "start" in G0.get(g, {}) else {}          # 最初の色(じゅんが選んだ色)は残す
    rig["recolor"] = {"groups": {"knit": {"ch": 0, "base": hexc(kb), "label": "ニットの色", **keep("knit")}, "string": {"ch": 1, "base": hexc(sb), "label": "紐の色", **keep("string")}}, "layers": entries}
    open(f"{DST}/rig.json", "w").write(json.dumps(rig, ensure_ascii=False, indent=1) + "\n")
    print("元の色 ニット", hexc(kb), "紐", hexc(sb))


POSES = [{}] + [{k: v} for k in ("angleX", "angleY", "angleZ") for v in (1, -1)] + \
        [{"angleX": x, "angleY": y, "angleZ": z} for x in (1, -1) for y in (1, -1) for z in (1, -1)] + \
        [{"angleX": x, "bodyX": x * 0.9, "bodyZ": x * 0.6} for x in (1, -1)]
CLOTH = ["topwear"] + [f"{n}-{s}" for s in "rl" for n in ("arm_upper", "arm_fore", "hand_rest")]
COLORS = [("#f4c8d0", "#ffffff"), ("#1f2a4a", "#7a4a26"), ("#222222", "#c81e1e")]


TOGGLES = [f"knit_toggle{k}" for k in range(1, 6)]
ARMPOSES = [{f"arm{s}_shoulder": sh, f"arm{s}_elbow": el} for s in ("L", "R") for sh in (0, 45, 90, 150) for el in (0, 60, 120)]


def check():
    """数字の点検。外れ = 終了コード 1
    1 服の形: 下ろした姿の服(胴・袖・下ろした手)の影絵が ai6 と同じか(違う画素の割合)
    2 服の絵: 下ろした姿の袖と胴が、紐とトグルを抜いた生成(gen_clean_rest)と同じ色か(両方に絵のある所の差の中央値。0〜255)
    3 はみ出し: 17 姿で、ai9 の全身の影絵が ai6 からはみ出さないか(ai9 だけの画素)
    4 色替え: 既定(色を選ばない・元の色を選ぶ)は替えない絵と 1 画素も違わない / 色を替えると服と紐が変わる / インナー・トグル・肌・髪・顔は変わらない
    5 紐: string-r / string-l の層が隠れている
    6 小物のずれ: 腕の編み上げの紐(左右)= 同じ側の上腕の袖(arm_upper-l / -r)と同じ所の点の動きの差(17 姿 + 腕の 24 姿 + 手を振る・あくびの動きの中)。トグル = 胴(topwear)と同じ所の点の差(17 姿)
    7 小物のはみ出し: 下ろした姿(と 17 姿)で、紐が袖の外へ・トグルが胴の外へ出る画素
    8 色を替えた時の明るい縁(F75): 暗い色に替えた時、ニットと黒いインナー・肌の境目に元の生成りが残った画素(rim_px)"""
    import asyncio
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import kf_cdp, kf_model, importlib
    bad = 0
    def only_js(names):
        return f"const O={json.dumps(names)};p.layers.forEach(L=>{{if(L.meta._v0===undefined)L.meta._v0=L.meta.visible;L.meta.visible=O.includes(L.name)&&L.meta._v0}});"
    async def shot(pg, key, names=None, P=None, pre=""):
        restore = "p.layers.forEach(L=>{if(L.meta._v0!==undefined)L.meta.visible=L.meta._v0});"     # 前の撮影で隠した層を戻す
        await pg.pose(key, P or {}, pre=(only_js(names) if names else restore) + pre)
        return np.asarray((await pg.shot_view(key, (0, 0, 960, 1400), bg=(0, 0, 0, 0))).convert("RGBA"), np.float32)
    rc = lambda k, s: f"p.setRecolor('knit',{json.dumps(k)});p.setRecolor('string',{json.dumps(s)});"
    m9 = {l["name"]: l for l in json.loads(open(f"{DST}/model.json").read())["layers"]}
    def grid(name, n=6):
        """層の絵の中の小物の画素から、点を n 個(キャンバスの座標)"""
        L = m9[name]; im = np.asarray(Image.open(f"{DST}/{L['file']}").convert("RGBA"))[..., 3]
        ys, xs = np.nonzero(im > 200); sx, sy = L["w"] / im.shape[1], L["h"] / im.shape[0]
        idx = np.linspace(0, len(ys) - 1, n).astype(int)
        return [[L["x"] + xs[i] * sx, L["y"] + ys[i] * sy] for i in idx]
    lace_pts = {ln: grid(ln, 8) for ln in LACES}
    tog_pts = {t: grid(t, 3) for t in TOGGLES}
    async def run(model):
        os.environ["AI_RIG_MODEL"] = model
        importlib.reload(kf_model); importlib.reload(kf_cdp)
        out = {}
        async with kf_cdp.Page() as pg:
            k = "knit_" + model
            await pg.puppet(k)
            out["cloth"] = await shot(pg, k, CLOTH)
            out["poses"] = [(await shot(pg, k, None, P))[..., 3] > 127 for P in POSES]
            if model == "ai9":
                base = rc(None, None)
                out["def"] = await shot(pg, k, None, None, base)
                out["clothrgba"] = await shot(pg, k, cloth_layers(layers6()) + LACES, None, base)
                out["clothshot"] = out["clothrgba"][..., 3] > 0
                out["keepshot"] = (await shot(pg, k, TOGGLES, None, base))[..., 3] > 0
                out["same"] = await shot(pg, k, None, None, "const G=p.rig.recolor.groups;p.setRecolor('knit',G.knit.base);p.setRecolor('string',G.string.base);")
                out["cols"] = [await shot(pg, k, None, None, rc(a, b)) for a, b in COLORS]
                out["cols_wave"] = await shot(pg, k, None, {"angleX": 1, "bodyX": 0.9}, rc(*COLORS[0]))
                out["def_wave"] = await shot(pg, k, None, {"angleX": 1, "bodyX": 0.9}, base)
                await pg.pose(k, {}, pre=base)
                out["hidden"] = await pg.ev(f"(()=>{{const p=window.__kfq[{json.dumps(k)}];return ['string-r','string-l'].map(n=>p.byName[n]?p.byName[n].meta.visible:null)}})()")
                # 6 小物のずれ(止めた姿)
                d_lace, d_tog = [], []
                for P in POSES + ARMPOSES:
                    for ln in LACES:
                        a = await pg.points(k, [[ln, x, y] for x, y in lace_pts[ln]], P)
                        b = await pg.points(k, [["arm_upper-" + ln[-1], x, y] for x, y in lace_pts[ln]], P)
                        d_lace.append(({**P, "紐": ln[-1]}, max(float(np.hypot(p[0] - q[0], p[1] - q[1])) for p, q in zip(a, b))))
                for P in POSES:
                    w = 0
                    for t, pts in tog_pts.items():
                        a = await pg.points(k, [[t, x, y] for x, y in pts], P)
                        b = await pg.points(k, [["topwear", x, y] for x, y in pts], P)
                        w = max(w, max(float(np.hypot(p[0] - q[0], p[1] - q[1])) for p, q in zip(a, b)))
                    d_tog.append((P, w))
                out["d_lace"], out["d_tog"] = d_lace, d_tog
                # 動きの中(手を振る・あくび 左手・あくび 右手): 1/30 秒ずつ進めて、今の値で紐と上腕の袖の点を比べる(揺れの分は入れない)
                mv = []
                for label, start in (("手を振る", "p.gesture('wave')"), ("あくび 左手", "p.playAct('yawn','l')"), ("あくび 右手", "p.playAct('yawn','r')"), ("拍手", "p.gesture('clap')")):
                  for ln in LACES:
                    sd = ln[-1]; S_ = sd.upper()
                    await pg.pose(k, {})
                    js = (f"(()=>{{const p=window.__kfq[{json.dumps(k)}];p.auto=true;{start};let w=0,arm=0;const P={json.dumps(lace_pts[ln])};"
                          f"for(let i=0;i<150;i++){{p.update(1/30);const V=p.values;arm=Math.max(arm,Math.abs(V.arm{S_}_shoulder||0),Math.abs(V.arm{S_}_elbow||0));"
                          f"for(const [x,y] of P){{const a=p.pointAt({json.dumps(ln)},x,y),b=p.pointAt('arm_upper-{sd}',x,y);w=Math.max(w,Math.hypot(a[0]-b[0],a[1]-b[1]))}}}}p.auto=false;return [w,arm]}})()")
                    mv.append((f"{label} {'左' if sd == 'l' else '右'}の紐", *(await pg.ev(js))))
                out["mv"] = mv
                # 7 小物のはみ出し
                ex = []
                for P in POSES:
                    lx = 0
                    for ln in LACES:
                        sd = ln[-1]
                        lm = (await shot(pg, k, [ln], P))[..., 3] > 127
                        am = ndi.binary_dilation((await shot(pg, k, [f"arm_upper-{sd}", f"arm_fore-{sd}", f"arm_elbowcap-{sd}", f"arm_elbowsoft-{sd}"], P))[..., 3] > 127, iterations=2)
                        lx = max(lx, int((lm & ~am).sum()))
                    tm = (await shot(pg, k, TOGGLES, P))[..., 3] > 127
                    bm = ndi.binary_dilation((await shot(pg, k, ["topwear"], P))[..., 3] > 127, iterations=2)
                    ex.append((P, lx, int((tm & ~bm).sum())))
                out["ex"] = ex
        return out
    o9 = asyncio.run(run("ai9")); o6 = asyncio.run(run("ai6"))
    # 1 服の形
    a9, a6 = o9["cloth"][..., 3] > 127, o6["cloth"][..., 3] > 127
    miss, extra = int((a6 & ~a9).sum()), int((a9 & ~a6).sum())
    ok = (miss + extra) / a6.sum() <= 0.01; bad += not ok
    print(f"1 服の形(下ろした姿の胴 + 袖 + 下ろした手の影絵を ai6 と比べる): ai9 だけ {extra}・ai6 だけ {miss}({(miss + extra) / a6.sum() * 100:.3f}%。合格 1% まで){'' if ok else ' ← 外れ'}")
    # 2 服の絵
    F = json.load(open(f"{S}/fit.json"))
    R = np.asarray(Image.open(f"{S}/gen_clean_rest.png").convert("RGBA"), np.float32)
    Rw = warp(R, np.array(F["MR"]))
    sl = a9 & (Rw[..., 3] > 240) & (o9["cloth"][..., 3] > 250)
    sl &= ndi.binary_erosion(sl, iterations=4)
    d = np.abs(o9["cloth"][..., :3] - Rw[..., :3]).mean(-1)[sl]
    ok = float(np.median(d)) <= 25; bad += not ok
    print(f"2 服の絵(下ろした姿 − 紐とトグルを抜いた生成。両方に絵のある所 {int(sl.sum())} 画素): 差の中央値 {np.median(d):.1f}・平均 {d.mean():.1f}(合格 中央値 25 まで){'' if ok else ' ← 外れ'}")
    # 3 はみ出し
    rows = [(P, int((m9_ & ~m6_).sum()), int((m6_ & ~m9_).sum())) for P, m9_, m6_ in zip(POSES, o9["poses"], o6["poses"])]
    worst = max(rows, key=lambda t: t[1])
    ok = worst[1] <= 20; bad += not ok
    print(f"3 はみ出し({len(rows)} 姿。ai9 の全身の影絵 − ai6): ai9 だけ 最大 {worst[1]}({json.dumps(worst[0])}。合格 20 まで)・ai6 だけ 最大 {max(r[2] for r in rows)}(紐を隠した分){'' if ok else ' ← 外れ'}")
    # 4 色替え
    dfl, same = o9["def"], o9["same"]
    n_same = int((np.abs(dfl - same).max(-1) > 0).sum())
    # 守る所 = 下ろした姿に見えている トグル・首元のインナー(胴の絵の黒いかたまり)・肌(描いた絵の色で)
    tw = canvas(m9, "topwear", DST)
    inner = (classify(tw, inner_blob=True) < 0.01) & (tw[..., 3] > 127) & ~is_skin(tw[..., :3])
    keep = o9["keepshot"] | inner | is_skin(dfl[..., :3])
    lace_m = (canvas(m9, LACES[0], DST)[..., 3] > 127) | (canvas(m9, LACES[1], DST)[..., 3] > 127)
    vis_keep = ndi.binary_erosion(keep, iterations=2) & (dfl[..., 3] > 250) & ~ndi.binary_dilation(lace_m, iterations=2)
    outside = ~ndi.binary_dilation(o9["clothshot"], iterations=2) & (dfl[..., 3] > 0)          # 服と紐の層が描かれる所の外(髪・顔・手・首)
    print(f"4 色替え: 既定 と 元の色を選んだ時 の差 {n_same} 画素(合格 0)")
    bad += n_same != 0
    for (kc, sc_), im in zip(COLORS, o9["cols"]):
        dd = np.abs(im - dfl).max(-1)
        ch = int((dd > 8).sum()); kp = int((dd[vis_keep] > 8).sum()); ou = int((dd[outside] > 0).sum())
        lc = int((dd[ndi.binary_erosion(lace_m, iterations=1)] > 8).sum())
        ok = ch > 50000 and kp <= 0.01 * vis_keep.sum() and ou == 0 and lc > 100; bad += not ok
        print(f"   ニット {kc}・紐 {sc_}: 変わった画素 {ch}(5 万より多い)・紐の所で変わった {lc}(100 より多い)・守る所(インナー・トグル・肌 {int(vis_keep.sum())} 画素)で変わった {kp}(1% まで)・服の外で変わった {ou}(0){'' if ok else ' ← 外れ'}")
    dw = np.abs(o9["cols_wave"] - o9["def_wave"]).max(-1)
    ok = int((dw > 8).sum()) > 50000; bad += not ok
    print(f"   体を回した姿でも替わる: 変わった画素 {int((dw > 8).sum())}{'' if ok else ' ← 外れ'}")
    # 5 紐
    ok = o9["hidden"] == [False, False]; bad += not ok
    print(f"5 紐の層 string-r / string-l の見える: {o9['hidden']}(合格 両方 False){'' if ok else ' ← 外れ'}")
    # 6 小物のずれ
    wl = max(o9["d_lace"], key=lambda t: t[1]); wt = max(o9["d_tog"], key=lambda t: t[1]); wm = max(o9["mv"], key=lambda t: t[1])
    ok = wl[1] <= 0.5 and wt[1] <= 0.5 and wm[1] <= 0.5 and all(m[2] > 20 for m in o9["mv"] if m[0].startswith("あくび 左手 左") or m[0].startswith("あくび 右手 右")); bad += not ok
    print(f"6 小物のずれ: 紐 − 上腕の袖(左右){len(o9['d_lace'])} 通りで最大 {wl[1]:.2f}px({json.dumps(wl[0])})・トグル − 胴 {len(o9['d_tog'])} 姿で最大 {wt[1]:.2f}px・"
          f"動きの中 {'・'.join(f'{m[0]} {m[1]:.2f}px(その側の腕の角度 最大 {m[2]:.0f}°)' for m in o9['mv'])}(合格 0.5px まで){'' if ok else ' ← 外れ'}")
    # 7 小物のはみ出し
    el = max(o9["ex"], key=lambda t: t[1]); et = max(o9["ex"], key=lambda t: t[2])
    ok = el[1] <= 30 and et[2] <= 10; bad += not ok
    print(f"7 小物のはみ出し(17 姿): 紐が袖の外 最大 {el[1]} 画素({json.dumps(el[0])}。合格 30 まで)・トグルが胴の外 最大 {et[2]}(合格 10 まで){'' if ok else ' ← 外れ'}")
    # 8 色を替えた時の明るい縁(F75)
    rims = [(c[0], int(rim_px(o9["cols"][i], o9["def"], o9["clothrgba"]).sum())) for i, c in enumerate(COLORS) if lum(np.array(hexrgb(c[0]))[None] * 255)[0] < 120]
    ok = all(n <= 40 for _, n in rims); bad += not ok
    print(f"8 色を替えた時の明るい縁(暗い色。元の生成りが境目に残った画素): {'・'.join(f'{c} {n}' for c, n in rims)}(合格 40 まで。直す前の版は 黒 227・紺 236){'' if ok else ' ← 外れ'}")
    return 1 if bad else 0


def hexrgb(h):
    return [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]


def rim_px(rec, dflt, cl):
    """色を替えた絵の、明るい縁の画素: 服の層が見えている所(肌は除く)で、色が大きく替わった画素(差 > 60)と替わっていない画素(差 < 4)の
    両方が 3px 以内にある境目の画素のうち、まわり 11px の「替わった画素の明るさの平均」と「替わっていない画素の明るさの平均」の両方より 20 以上明るい物"""
    vis = (rec[..., 3] > 0) & (cl[..., 3] > 0) & (np.abs(cl[..., :3] - dflt[..., :3]).max(-1) < 6)
    vis &= ~is_skin(dflt[..., :3])
    d = np.abs(rec[..., :3] - dflt[..., :3]).max(-1)
    L = lum(rec[..., :3])
    ch = vis & (d > 60); un = (rec[..., 3] > 200) & (d < 4)
    band = vis & ndi.binary_dilation(ch, iterations=3) & ndi.binary_dilation(un, iterations=3)
    def lmean(mk):
        n = ndi.uniform_filter(mk.astype(float), 11); s_ = ndi.uniform_filter(L * mk, 11); return np.where(n > 1e-3, s_ / np.maximum(n, 1e-3), 0)
    return band & (L > np.maximum(lmean(ch), lmean(un)) + 20)


NECK_BOX = (370, 600, 370, 490)        # 首まわり(キャンバスの x0, x1, y0, y1): フードのえりの首側の縁・首の後ろ


def neck_rim_px(rec, dflt, cl, clr):
    """首まわりの明るいふち(じゅん「首の後ろ空いてる」): 首の切り抜きの縁は となりが肌(明るい)なので rim_px の「替わっていない側より明るい」では拾えない。
    服の層が見えている所(服の層だけを色替えして撮った絵と同じ所。肌の色は除く・元の明るさ 150 より上)で、色が大きく替わった画素から 2px 以内にあり、まわり 11px の替わった画素の明るさの平均より 25 以上明るい画素(NECK_BOX の中)"""
    x0, x1, y0, y1 = NECK_BOX
    box = np.zeros(rec.shape[:2], bool); box[y0:y1, x0:x1] = True
    # 服の層が上に見えている所 = 服の層だけを色替えして撮った絵(clr)と全身の絵が同じ所(髪の毛先の半透明が重なる所は、生成りと髪の色が近いので元の色では見分けられない)
    vis = box & (rec[..., 3] > 0) & (clr[..., 3] > 0) & (np.abs(clr[..., :3] - rec[..., :3]).max(-1) < 12)
    vis &= ~is_skin(dflt[..., :3]) & ~is_skin(rec[..., :3]) & (lum(dflt[..., :3]) > 150)        # 元が生成り(明るい)の画素だけ。茶色の輪郭の線は元から暗いので数えない
    d = np.abs(rec[..., :3] - dflt[..., :3]).max(-1)
    L = lum(rec[..., :3])
    ch = box & (clr[..., 3] > 0) & (d > 60)
    n = ndi.uniform_filter(ch.astype(float), 11); s_ = ndi.uniform_filter(L * ch, 11)
    lm = np.where(n > 1e-3, s_ / np.maximum(n, 1e-3), 999)
    return vis & ndi.binary_dilation(ch, iterations=2) & (L > lm + 25)


RIM_POSES = [{}, {"angleZ": 1}, {"angleZ": -1}, {"angleX": 1}, {"angleX": -1}, {"angleX": 1, "angleZ": 1}, {"bodyX": 1}, {"bodyX": -1}]
RIM_COLORS = ["#444441", "#222222", "#1f2a4a", "#c81e1e"]       # じゅんの色・黒・紺・赤


def rim(rev=None, out_json=None):
    """色を替えた時の明るいふち(点検 8 の V 字と、首まわり)を 8 姿 × 4 色で数える。kf_health が呼ぶ(色替えのあるモデル)。
    合格: V 字など全身(rim_px)は 1 姿 1 色で 40 まで・首まわり(neck_rim_px)は 1 姿 1 色で 5 まで(直す前の版 71e70da は 11〜15・直した後は 3 = 肌の照りの明るい画素で、点々ではない)"""
    import asyncio
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import kf_cdp
    names = cloth_layers(layers6()) + LACES
    async def go():
        rows = []
        async with kf_cdp.Page() as pg:
            k = "knitrim"
            await pg.puppet(k, rev=rev)
            async def sh(P, col, only=None):
                vis = (f"const O={json.dumps(only)};p.layers.forEach(L=>{{if(L.meta._v0===undefined)L.meta._v0=L.meta.visible;L.meta.visible=O.includes(L.name)&&L.meta._v0}});" if only
                       else "p.layers.forEach(L=>{if(L.meta._v0!==undefined)L.meta.visible=L.meta._v0});")
                await pg.pose(k, P, pre=vis + f"p.setRecolor('knit',{json.dumps(col)});p.setRecolor('string',null);")
                return np.asarray((await pg.shot_view(k, (0, 0, 960, 1400), bg=(0, 0, 0, 0))).convert("RGBA"), np.float32)
            for P in RIM_POSES:
                d = await sh(P, None); cl = await sh(P, None, names)
                for c in RIM_COLORS:
                    r = await sh(P, c); clr = await sh(P, c, names)
                    rows.append({"pose": P, "color": c, "all": int(rim_px(r, d, cl).sum()), "neck": int(neck_rim_px(r, d, cl, clr).sum())})
        return rows
    rows = asyncio.run(go())
    bad = 0
    for c in RIM_COLORS:
        rs = [r for r in rows if r["color"] == c]
        ok = all(r["all"] <= 40 and r["neck"] <= 5 for r in rs); bad += not ok
        print(f"{c}: 全身(V 字など)最大 {max(r['all'] for r in rs)}・首まわり 合計 {sum(r['neck'] for r in rs)} 最大 {max(r['neck'] for r in rs)}"
              f"({'・'.join(str(r['neck']) for r in rs)}){'' if ok else ' ← 外れ'}")
    if out_json: open(out_json, "w").write(json.dumps({"rev": rev or "work", "poses": RIM_POSES, "rows": rows}, ensure_ascii=False, indent=1) + "\n")
    print(f"色替えの明るいふち: {'外れ ' + str(bad) + ' 色' if bad else 'OK'}(合格 全身 40・首まわり 5 まで / 1 姿 1 色)")
    return 1 if bad else 0


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("cmd", choices=["dress", "parts", "mask", "check", "rim", "all"])
    ap.add_argument("--rev"); ap.add_argument("--json"); a = ap.parse_args()
    if a.cmd == "all": dress(); parts(); mask(); return
    if a.cmd == "rim": sys.exit(rim(a.rev, a.json))
    sys.exit({"dress": dress, "parts": parts, "mask": mask, "check": check}[a.cmd]() or 0)


if __name__ == "__main__":
    main()
