"""サメのもこもこパジャマのあい(ai11。台帳 F77): ai6 の層の形(アルファ・箱・網・親子・設定)はそのままに、服の絵だけを生成したサメのフリースに替える。
kf_knit.py(ai9)を写して直した物。じゅんの決まり(2026-12-04「服を作るとかは最終的に服だけで生成してから作るようにしよう」)どおり、
服の層の元は「服だけ」の生成(体・首・頭・髪・手が無い。首に隠れていたえりの後ろ・フードの内側も布で描いた絵)。着た姿の絵(じゅんの選んだ見本)は、紐と背びれの位置合わせにだけ使う。

生成した絵(Codex の無料 image_gen。頼んだ文は source/shark/prompt_*.txt):
  source/shark/base_clothes_rest(_gray).png・base_clothes_noarms(_gray).png = 下敷き(ai6 の服の層だけを撮った絵。キャンバスの 80,330 から 800×1200)
  source/shark/shark_jun_pick.png = じゅんの選んだ見本(ai6 の正面 base_front.png を下敷きに生成した物。ほぼ同じ位置)
  source/shark/gen_clothes_rest.png = 服だけの下ろした姿 / gen_clothes_noarms.png = 服だけの腕を抜いた胴(どちらも透過・1024×1536)
  source/shark/gen_clothes_rest_graycuff_raw.png = 服だけの下ろした姿の袖口を、袖と同じ灰色のフリースに描き替えた生成(F79。不透明の灰色の地。前腕の袖・袖口の層はこの絵から)
  source/shark/gen_strings.png = 紐とポンポンだけ(crop_strings.png = 見本の 410,540〜630,820 を 4 倍)/ gen_fin.png = 背びれだけ(crop_fin.png = 見本の 730,440〜870,580 を 6 倍)
使い方(作業ツリーで):
  uv run -q --with pillow --with numpy --with scipy --with opencv-python-headless python tools/kf_shark.py dress    # 服の層の絵(胴・袖・縁取り・袖口・袖先の手・拍手の袖)
  … tools/kf_shark.py parts    # 紐 + ポンポン(string-r / string-l の絵とばね)・背びれ(shark_fin の層・親子)
  … --with websockets tools/kf_shark.py check    # 数字の点検(要: Chrome とサーバー。kf_cdp と同じ)
"""
import sys, os, json, argparse
import numpy as np, cv2, scipy.ndimage as ndi
from PIL import Image
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from kf_knit import is_skin, layers6, canvas, warp, fill_nearest, lum, W, HX
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
S = f"{ROOT}/source/shark"
SRC, DST = f"{ROOT}/models/ai6", f"{ROOT}/models/ai11"
K4 = 4                       # 小物の層の絵の倍率(キャンバスの 4 倍)
T0 = np.float32([[1, 0, 80], [0, 1, 330]])     # 下敷き(800×1200)→ キャンバス


def register():
    """服だけの生成 → キャンバス(2×3)。下敷きの服の影絵と生成の影絵を ECC で合わせる"""
    def tgt(f):
        a = np.asarray(Image.open(f"{S}/{f}").convert("RGBA"), np.float32)[..., 3] / 255
        a[:60] = 0                                       # 下敷きの上の端に写った口の線(頭の層)は使わない
        return a
    def reg(img, t):
        a = (img[..., 3] > 200).astype(np.float32)
        H, W_ = t.shape
        ys, xs = np.where(a > 0.5); ty, tx = np.where(t > 0.5)
        s = ((tx.max() - tx.min()) / (xs.max() - xs.min()) + (ty.max() - ty.min()) / (ys.max() - ys.min())) / 2
        M = np.float32([[s, 0, tx.min() - s * xs.min()], [0, s, ty.min() - s * ys.min()]])
        Mi = cv2.invertAffineTransform(M)
        cc, Mi = cv2.findTransformECC(cv2.GaussianBlur((t > 0.5).astype(np.float32), (0, 0), 3), cv2.GaussianBlur(a, (0, 0), 3), Mi.astype(np.float32),
                                      cv2.MOTION_AFFINE, (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 500, 1e-7), None, 5)
        M = cv2.invertAffineTransform(Mi)
        w = cv2.warpAffine(a, M, (W_, H))
        return M, cc, ((w > 0.5) & (t > 0.5)).sum() / ((w > 0.5) | (t > 0.5)).sum()
    R = np.asarray(Image.open(f"{S}/gen_clothes_rest.png").convert("RGBA"), np.float32)
    N = np.asarray(Image.open(f"{S}/gen_clothes_noarms.png").convert("RGBA"), np.float32)
    MR, cc, iou = reg(R, tgt("base_clothes_rest.png")); print("服だけの下ろした姿 → 下敷き  cc %.3f iou %.3f" % (cc, iou))
    MN, cc2, iou2 = reg(N, tgt("base_clothes_noarms.png")); print("服だけの胴 → 下敷き  cc %.3f iou %.3f" % (cc2, iou2))
    comp = lambda M: (np.vstack([T0, [0, 0, 1]]) @ np.vstack([M, [0, 0, 1]]))[:2]
    return comp(MR), comp(MN), R, N


def graycuff_rest(R):
    """袖口を灰色のフリースにした服だけの下ろした姿(F79。じゅん「腕の白いところを無くして」2026-12-04)。
    source/shark/gen_clothes_rest_graycuff_raw.png = gen_clothes_rest を灰色の地にした絵(gen_clothes_rest_gray.png)を下敷きに、袖口だけ袖と同じフリースに描き替えさせた生成(prompt_graycuff.txt)。
    地が不透明なので、アルファは元の生成(R)から取り、生成で地の灰色(無彩色)になった所(袖口の外の端が数 px 細くなった所)は抜く。配置は元と同じ(ECC で ずれ 0.1px 未満)"""
    g = np.asarray(Image.open(f"{S}/gen_clothes_rest_graycuff_raw.png").convert("RGB"), np.float32)
    bg = np.abs(g - 128).max(-1) < 12
    return np.dstack([g, R[..., 3] * ~bg])


def fill_texture(rgb, valid, step=24, n=40):
    """valid の外を、近くの valid の布を step px ずらして写して埋める(フリースの毛並みと陰が続く)。最寄りの 1 画素を引き伸ばすと、べた塗りの板に見えた(F79: 袖口を隠す布の下半分)。
    上 → 下 → 横の順に、まだ埋まっていない所だけ。残りは最寄り"""
    out, ok = rgb.copy(), valid.copy()
    for _ in range(n):
        if ok.all(): break
        for dy, dx in ((step, 0), (-step, 0), (0, step), (0, -step)):
            src_ok = np.roll(ok, (dy, dx), (0, 1)); src = np.roll(out, (dy, dx), (0, 1))
            if dy > 0: src_ok[:dy] = False
            if dy < 0: src_ok[dy:] = False
            if dx > 0: src_ok[:, :dx] = False
            if dx < 0: src_ok[:, dx:] = False
            put = src_ok & ~ok
            out[put] = src[put]; ok |= put
    return np.where(ok[..., None], out, fill_nearest(out, ok))


def cloth_layers(LY):
    out = ["topwear"]
    for s in "rl":
        out += [f"arm_upper-{s}", f"arm_fore-{s}", f"arm_elbowcap-{s}", f"arm_elbowsoft-{s}", f"hand_sleevecuff-{s}", f"hand_wristcuff-{s}",
                f"arm_rim-{s}", f"arm_rimsoft-{s}", f"arm_elbowcreasen-{s}", f"arm_elbowcreasep-{s}", f"hand_sleeve-{s}", f"sleeve_clap-{s}", f"sleeve_clapback-{s}"]
    return [n for n in out if n in LY]


def dress():
    LY = layers6()
    def save(name, rgba):
        L = LY[name]; w_, h_ = Image.open(f"{SRC}/{L['file']}").size
        crop = rgba[L["y"]:L["y"] + h_, L["x"]:L["x"] + w_]
        Image.fromarray(np.uint8(np.clip(crop, 0, 255).round()), "RGBA").save(f"{DST}/{L['file']}")
    MR, MN, R, N = register()
    is_cloth = lambda a: a[..., 3] > 230                  # 服だけの絵なので、絵のある所は全部布
    A = {n: canvas(LY, n) for n in LY if n.startswith(("arm_", "hand_", "sleeve_")) or n in ("topwear", "neck")}
    top_a = A["topwear"][..., 3] / 255
    fore_a = {s: A[f"arm_fore-{s}"][..., 3] / 255 for s in "rl"}
    hand_a = {s: A[f"hand_rest-{s}"][..., 3] / 255 for s in "rl"}
    up_vis = {s: A[f"arm_upper-{s}"][..., 3] / 255 * (1 - top_a) * (1 - fore_a[s]) for s in "rl"}
    def fit(tgt, M0):
        cloth = is_cloth(R).astype(np.float32)
        Mi = cv2.invertAffineTransform(np.float32(M0))
        near = cv2.warpAffine(ndi.binary_dilation(tgt > 0.5, iterations=30).astype(np.float32), Mi, (R.shape[1], R.shape[0])) > 0.5
        src = cv2.GaussianBlur(cloth * near, (0, 0), 2); dst = cv2.GaussianBlur((tgt > 0.5).astype(np.float32), (0, 0), 2)
        cc, Mi2 = cv2.findTransformECC(dst, src, Mi.astype(np.float32), cv2.MOTION_AFFINE, (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 400, 1e-7), None, 5)
        M = cv2.invertAffineTransform(Mi2)
        w = cv2.warpAffine(cloth * near, M, (W, HX)) > 0.5
        return M, (w & (tgt > 0.5)).sum() / (w | (tgt > 0.5)).sum()
    MP = {}
    for s in "rl":
        MP[("up", s)], i1 = fit(up_vis[s], MR)
        MP[("fo", s)], i2 = fit(fore_a[s], MR)
        print(s, "上腕 iou %.3f 前腕 iou %.3f" % (i1, i2))
    json.dump({"_doc": "服だけの生成(1024×1536)→ キャンバスの合わせ方(2×3)。kf_shark.py dress が書き、check が読む",
               "MR": np.asarray(MR).tolist(), "MN": np.asarray(MN).tolist(), **{f"{p}-{s}": np.asarray(MP[(p, s)]).tolist() for (p, s) in MP}},
              open(f"{S}/fit.json", "w"), ensure_ascii=False)
    RG = graycuff_rest(R)                                 # 袖の層の色は、袖口を灰色のフリースにした服だけの絵から(F79。腕の形の合わせ MP は R のまま = 同じ配置の絵)
    def sleeve_layer(name, part, s, vis):
        L = A[name]; Sx = warp(R if part == "up" else RG, MP[(part, s)])     # 上腕は元の絵のまま(袖口が無い)
        valid = ndi.binary_erosion(is_cloth(Sx), iterations=4) & (vis > 0.5) & (lum(Sx) > 70)       # 生成の輪郭の線(暗い縁)は引き伸ばさない
        if part == "up":                                  # 上腕は前のまま(白い袖口の下の陰 = 暗いベージュも使わない)
            valid &= ~((Sx[..., 0] - Sx[..., 2] > 12) & (lum(Sx) < 190))
            out = L.copy(); out[..., :3] = fill_nearest(Sx[..., :3], valid); save(name, out); return
        # 前腕の袖と袖口の層: 生成の袖口の下の端の暗い輪郭(12px)も使わない(写して埋めると、袖口に暗い点線の縞が並んだ)。
        # ai6 の袖口は生成より長いので、その下は上の袖口の毛並みを写して埋める(最寄りの引き伸ばしは べた塗りの板になった)
        valid &= np.roll(is_cloth(Sx), -12, axis=0)
        out = L.copy(); out[..., :3] = fill_texture(Sx[..., :3], valid)
        save(name, out)
        return out
    for s in "rl":
        sleeve_layer(f"arm_upper-{s}", "up", s, up_vis[s])
        fo = sleeve_layer(f"arm_fore-{s}", "fo", s, fore_a[s])
        # 下ろした手の絵の上の端(袖の中に隠れている手首。ai6 の袖口の影の段々が付いた肌色の四角)= 前腕の袖が覆っている所は、その袖の色にする(F79)。
        # 手を下ろす途中(armR_front が 0〜1 の間)は、手と袖を いつもの場所と手前の場所の 2 回、手前の分を半端な濃さで描くので、
        # 袖に隠れていた手首が 2 割ほど透けて「半透明の四角い袖口」が重なって見えた。袖と同じ色なら透けても見えない。形(アルファ)はそのまま
        H = A[f"hand_rest-{s}"].copy(); fa = (fo[..., 3] / 255)[..., None] * (H[..., 3:4] > 0)
        H[..., :3] = H[..., :3] * (1 - fa) + fo[..., :3] * fa
        save(f"hand_rest-{s}", H)
        for n in (f"arm_elbowcap-{s}", f"arm_elbowsoft-{s}", f"hand_sleevecuff-{s}", f"hand_wristcuff-{s}", f"arm_rim-{s}", f"arm_rimsoft-{s}"):   # 縁取りも生成の袖の色(比で塗ると袖口の下に灰色の帯が出た)
            sleeve_layer(n, "fo", s, fore_a[s] * (A[n][..., 3] > 127))
    # 縁取り・しわ・袖先の手・拍手の袖: ai6 の黒い布の明るさの比で、フリースのグレーブルーに塗り替える
    old_cloth = A["arm_fore-r"]; oc = (old_cloth[..., 3] > 200) & (old_cloth[..., :3].max(-1) < 110)
    old_base = np.median(old_cloth[..., :3][oc], axis=0)
    Sr = warp(R, MP[("up", "r")]); sc = is_cloth(Sr) & (up_vis["r"] > 0.5) & (lum(Sr) > 90)
    new_base = np.median(Sr[..., :3][sc], axis=0)
    print("布の色 ai6", old_base.round(), "→ サメ", new_base.round())
    def ratio_recolor(name, drop_pattern=False):
        L = A[name].copy(); rgb = L[..., :3]
        if drop_pattern:
            pat = (rgb[..., 2] - rgb[..., 0] > 50) & (rgb[..., 2] > 100)
            rgb = np.where(pat[..., None], fill_nearest(rgb, (L[..., 3] > 0) & ~pat), rgb)
        ratio = lum(rgb) / max(float(lum(old_base[None, None])[0, 0]), 1)
        new = np.clip(new_base * np.minimum(ratio, 1.6)[..., None], 0, 255)
        old_skin = (L[..., 0] - L[..., 2] > 20) & (L[..., 1] > 85) & (L[..., 0] > 150) & (L[..., 3] > 0)
        L[..., :3] = np.where(old_skin[..., None], L[..., :3], new)
        save(name, L)
    for s in "rl":
        for n in (f"arm_elbowcreasen-{s}", f"arm_elbowcreasep-{s}"):
            ratio_recolor(n)
        for n in (f"hand_sleeve-{s}", f"sleeve_clap-{s}", f"sleeve_clapback-{s}"):
            ratio_recolor(n, drop_pattern=True)
    # 胴(topwear): 形(アルファ)は ai6 のまま。色 = 下ろした姿の見える所は服だけの下ろした姿・ほか(腕の下・首の下)は服だけの胴。
    # 胸元の肌(えりの V の中で下ろした姿に見えている所)とその縁の線だけは ai6 の画素のまま(服だけの絵には肌が無い)
    t6 = A["topwear"]
    Rw, Nw = warp(R, MR), warp(N, MN)
    ra, na = Rw[..., 3] / 255, Nw[..., 3] / 255
    vis_t = top_a * (1 - fore_a["r"]) * (1 - fore_a["l"]) * (1 - hand_a["r"]) * (1 - hand_a["l"])
    r_ok = (ra > 0.9) & (vis_t > 0.5)
    n_ok = na > 0.9
    rgb = np.where(r_ok[..., None], Rw[..., :3], Nw[..., :3])
    valid = r_ok | n_ok
    rgb = np.where(valid[..., None], rgb, fill_nearest(rgb, valid))
    neck_hidden = A["neck"][..., 3] >= 255
    skin6 = is_skin(t6[..., :3]) & (t6[..., 3] > 0) & ~neck_hidden
    lab, n = ndi.label(skin6)
    if n:                                                # 胸元の大きなかたまりだけ(布の照りの小さな島は肌にしない)
        sz = ndi.sum(skin6, lab, range(1, n + 1)); skin6 = np.isin(lab, 1 + np.where(sz > 500)[0])
    bluish = t6[..., 2] - t6[..., 0] > 15                 # ai6 のフードの裏地(水色)の縁は持って来ない(V の縁に水色の線が出た)
    keep6 = skin6 | (ndi.binary_dilation(skin6, iterations=3) & ~bluish & ~neck_hidden)
    # V の内側の縁: 生成の絵の V の輪郭(紺・5〜10px と太く、ai6 の縁とずれている)は使わず、ai6 の細い線の濃さの並びで描き直す。
    # 二値で ai6 / 生成を切り替えると、線と水色の間の半透明の画素に生成の紺が入って 3〜4px の段々の帯になった(2026-12-04 検収)
    L6, d6 = lum(t6[..., :3]), ndi.distance_transform_edt(~skin6)
    dark_gen = (d6 <= 16) & (top_a > 0) & ~keep6 & ~neck_hidden & (lum(rgb) < 128)
    yy, xx = np.mgrid[:HX, :W]
    for ex, ey in eyelets():                              # 紐の穴は残す
        dark_gen &= np.hypot(xx - ex, yy - ey) > 9
    ok_f = ((top_a > 0) & ~dark_gen & ~keep6 & (d6 > 2)).astype(np.float32)     # 近い布の色をぼかして平均(最寄りの画素を写すと縞の段々が出た)
    num = cv2.GaussianBlur(rgb * ok_f[..., None], (0, 0), 4); den = cv2.GaussianBlur(ok_f, (0, 0), 4)[..., None]
    fill = np.where(den > 0.05, num / np.maximum(den, 1e-6), fill_nearest(rgb, ok_f > 0))
    rgb = np.where(dark_gen[..., None], fill, rgb)
    band = (d6 > 0) & (d6 <= 4) & bluish & ~neck_hidden & (t6[..., 3] > 0)
    line_col = np.median(t6[..., :3][(d6 > 0) & (d6 <= 3) & (L6 < 60) & (t6[..., 3] > 0)], axis=0)
    l_line = float(lum(line_col[None, None])[0, 0])      # 線の色の明るさから水色の明るさまでの間の位置 = 線の濃さの並びをそのまま写す
    l_cyan = float(np.median(L6[bluish & (d6 > 4) & (d6 <= 8) & (t6[..., 3] > 0)]))
    tt = np.clip((L6 - l_line) / np.maximum(l_cyan - l_line, 1), 0, 1)[..., None]
    rgb = np.where(band[..., None], line_col * (1 - tt) + fill * tt, rgb)
    print("V の縁: 生成の紺の輪郭を布で埋めた %d・ai6 の線の濃さで描いた %d 画素(線の色 %s・水色の明るさ %.0f)" % (dark_gen.sum(), band.sum(), line_col.round(), l_cyan))
    rgb = np.where(keep6[..., None], t6[..., :3], rgb)
    print("胴: 服だけの下ろした姿から %d・服だけの胴から %d・埋めた %d・ai6 の肌のまま %d 画素(首の下 %d は服だけの絵の布)" % (
        (r_ok & (top_a > 0)).sum(), (~r_ok & n_ok & (top_a > 0)).sum(), (~valid & (top_a > 0)).sum(), (keep6 & (top_a > 0)).sum(), (neck_hidden & (top_a > 0)).sum()))
    save("topwear", np.dstack([rgb, t6[..., 3]]))


def pick2canvas():
    """見本(1039×1514)→ キャンバス(3×3)。顔のまわり(y 150〜420)の濃さで ECC"""
    p = np.asarray(Image.open(f"{S}/shark_jun_pick.png").convert("L"), np.float32)
    b = np.asarray(Image.open(f"{S}/base_front.png").convert("RGBA"), np.float32)
    bl = b[..., :3].mean(-1) * (b[..., 3] / 255) + 255 * (1 - b[..., 3] / 255)
    s = W / p.shape[1]
    src = cv2.warpAffine(p, np.float32([[s, 0, 0], [0, s, 0]]), (W, HX), flags=cv2.INTER_AREA)
    mask = np.zeros(bl.shape, np.uint8); mask[150:420, 330:640] = 1
    cc, Wm = cv2.findTransformECC(cv2.GaussianBlur(bl, (0, 0), 1.5), cv2.GaussianBlur(src, (0, 0), 1.5), np.eye(2, 3, dtype=np.float32), cv2.MOTION_AFFINE, (3, 500, 1e-7), mask, 5)
    print("見本 → キャンバス  ECC %.3f" % cc)
    return np.linalg.inv(np.vstack([Wm, [0, 0, 1]])) @ np.diag([s, s, 1])


def put_layer(lname, g, G2C, keep=None):
    """透過の生成 g を G2C(生成 → キャンバス)で 4 倍の層の絵にする。(層の項目, 絵, 画素のキャンバスの x, y)"""
    a = g.copy()
    if keep is not None: a[..., 3] *= keep
    ys, xs = np.nonzero(a[..., 3] > 8)
    P = G2C @ np.array([[xs.min(), xs.max() + 1, xs.min(), xs.max() + 1], [ys.min(), ys.min(), ys.max() + 1, ys.max() + 1], [1] * 4])
    bx0, by0 = int(np.floor(P[0].min())) - 2, int(np.floor(P[1].min())) - 2
    bx1, by1 = int(np.ceil(P[0].max())) + 2, int(np.ceil(P[1].max())) + 2
    M = np.diag([K4, K4, 1]) @ np.array([[1, 0, -bx0], [0, 1, -by0], [0, 0, 1]]) @ G2C
    pm = a.copy(); pm[..., :3] *= pm[..., 3:4] / 255
    o = cv2.warpAffine(pm, np.float32(M[:2]), ((bx1 - bx0) * K4, (by1 - by0) * K4), flags=cv2.INTER_AREA)
    o[..., :3] /= np.maximum(o[..., 3:4] / 255, 1e-6)
    os.makedirs(f"{DST}/layers", exist_ok=True)
    Image.fromarray(np.uint8(np.clip(o, 0, 255).round())).save(f"{DST}/layers/{lname}.png")
    yy, xx = np.nonzero(o[..., 3] > 127)
    print(lname, "箱", bx0, by0, bx1 - bx0, by1 - by0)
    return {"name": lname, "file": f"layers/{lname}.png", "x": bx0, "y": by0, "w": bx1 - bx0, "h": by1 - by0, "visible": True, "opacity": 1.0}, o, (bx0 + xx / K4, by0 + yy / K4)


FIN_SHIFT = (-65, 40)    # 背びれを見本の位置から寄せる px。見本のフードは ai6 より横に広く、そのままだと背びれが肩から離れて浮いた(根元を肩と袖の後ろに入れる)


def eyelets():
    """胴の絵の紐の穴 2 つ(キャンバス。見る人の左から)。服だけの下ろした姿の暗い丸を fit.json の MR で写す"""
    R = np.asarray(Image.open(f"{S}/gen_clothes_rest.png").convert("RGBA"), np.float32)
    MR = np.vstack([np.array(json.load(open(f"{S}/fit.json"))["MR"]), [0, 0, 1]])
    out = []
    for x0, x1 in ((415, 455), (575, 615)):                  # 生成の左右の穴のまわり(435, 260)・(593, 260)。下のフードの折り目の線(y 271〜)は入れない
        d = np.zeros(R.shape[:2], bool); d[250:270, x0:x1] = (lum(R[250:270, x0:x1]) < 70) & (R[250:270, x0:x1, 3] > 200)
        lab, n = ndi.label(d); i = 1 + int(np.argmax(ndi.sum(d, lab, range(1, n + 1))))
        yy, xx = np.nonzero(lab == i); out.append(tuple((MR @ np.array([xx.mean(), yy.mean(), 1]))[:2]))
    return out


# 紐とポンポンの揺れ: ai6 の紐(strR / strL)の数字のまま、根元と先だけ新しい絵に合わせる。ポンポンは紐と同じ層 = 紐の先と一緒に遅れて揺れる
def parts():
    mj = json.loads(open(f"{DST}/model.json").read())
    rig = json.loads(open(f"{DST}/rig.json").read())
    P2C = pick2canvas()
    # ---- 紐 + ポンポン
    g = np.asarray(Image.open(f"{S}/gen_strings.png").convert("RGBA"), np.float32)
    c = Image.open(f"{S}/crop_strings.png")
    sx, sy = c.size[0] / g.shape[1], c.size[1] / g.shape[0]                 # 生成は下敷きと同じ縦横比(形を動かさない編集)
    G2Pk = np.array([[sx / 4, 0, 410], [0, sy / 4, 540], [0, 0, 1]])         # 生成 → 下敷き(4 倍)→ 見本
    G2C = P2C @ G2Pk
    lab, n = ndi.label(ndi.binary_dilation(g[..., 3] > 8, iterations=3))
    comps = sorted([i for i in range(1, n + 1) if (lab == i).sum() > 5000], key=lambda i: np.nonzero(lab == i)[1].mean())
    assert len(comps) == 2, f"紐が 2 本に分かれない: {len(comps)}"
    eye = eyelets()
    for (name, spn, i), (ex, ey) in zip((("string-r", "strR", comps[0]), ("string-l", "strL", comps[1])), eye):
        # 紐の上の端の真ん中を、胴の絵(服だけの生成)の紐の穴に合わせる(見本の紐の穴と ai6 の胴の穴は 15px ほど違う)
        yy, xx = np.nonzero((lab == i) & (g[..., 3] > 127)); top = yy < yy.min() + 40
        tx, ty = (G2C @ np.array([xx[top].mean(), yy.min(), 1]))[:2]
        G2Ci = np.array([[1, 0, ex - tx], [0, 1, ey - 2 - ty], [0, 0, 1]]) @ G2C
        print(name, "紐の穴 (%.1f, %.1f)・ずらした (%+.1f, %+.1f)" % (ex, ey, ex - tx, ey - 2 - ty))
        ent, o, (X, Y) = put_layer(name.replace("-", "_"), g, G2Ci, (lab == i).astype(np.float32))
        ent["name"] = name
        k = [j for j, l in enumerate(mj["layers"]) if l["name"] == name][0]
        mj["layers"][k] = ent
        top = Y < Y.min() + 15
        sp = rig["springs"][spn]
        # ポンポンの上の端 = 行ごとの幅が紐の幅の 1.6 倍を超える最初の行。ばねの先 tipY をここに置く(_swing は t を 0〜1 に切るので、
        # tipY より下のポンポンは紐の先と同じだけ平行に動く = 丸のまま。tipY をポンポンの下の端にすると、揺れた時にポンポンが斜めにつぶれた)
        ys_ = np.round(Y).astype(int); rows = np.arange(ys_.min(), ys_.max() + 1)
        wid = np.array([(ys_ == r).sum() for r in rows]) / K4
        n_ = len(wid); cw = np.median(wid[n_ // 4: n_ // 2])                     # 紐の幅(上から 1/4〜1/2 の行)
        big = np.nonzero(wid[n_ // 2:] > cw * 1.6)[0]; pom_top = float(rows[n_ // 2 + big[0]])
        sp["rootX"] = round(float(np.median(X[top])), 1); sp["rootY"] = round(float(Y.min()), 1); sp["tipY"] = round(pom_top, 1)
        sp["_doc"] = (f"サメの紐とポンポン(F77)。ai6 の紐の ばねの数字のまま、根元 rootY = 紐の上の端・先 tipY = ポンポンの上の端(紐の終わり)を新しい絵に合わせた。"
                      "ポンポンは紐と同じ層で、tipY より下なので紐の先と一緒に平行に遅れて揺れる(丸のまま)。tools/kf_shark.py parts が書く")
        print(name, "ばね", spn, sp["rootX"], sp["rootY"], sp["tipY"])
    # ---- 背びれ
    g = np.asarray(Image.open(f"{S}/gen_fin.png").convert("RGBA"), np.float32)
    c = np.asarray(Image.open(f"{S}/crop_fin.png").convert("RGB"), np.float32)
    cm = ((c[..., 2] - c[..., 0] > 12) & (lum(c) < 215)).astype(np.float32)   # 下敷きの背びれ(青みのある所)
    cm[:, :int(c.shape[1] * 0.33)] = 0                                          # 左の髪の下は見えていないので合わせに使わない
    gm = (g[..., 3] > 127).astype(np.float32)
    ys, xs = np.nonzero(gm); cy, cx = np.nonzero(cm)
    s = (cx.max() - cx.min()) / (xs.max() - xs.min()) * 1.0                    # 初め: 右の端と上の端を合わせる
    M0 = np.float32([[1 / s, 0, xs.max() - cx.max() / s], [0, 1 / s, ys.min() - cy.min() / s]])   # 下敷き → 生成
    mk = np.zeros(c.shape[:2], np.float32); mk[:, int(c.shape[1] * 0.33):] = 1
    mk = (cv2.warpAffine(mk, M0, (g.shape[1], g.shape[0]), flags=cv2.INTER_NEAREST, borderValue=1) > 0.5).astype(np.uint8)   # 生成の座標の面(OpenCV は input の大きさの面を取る)
    cc, M = cv2.findTransformECC(cv2.GaussianBlur(cm, (0, 0), 4), cv2.GaussianBlur(gm, (0, 0), 4), M0, cv2.MOTION_AFFINE, (3, 400, 1e-7), mk, 5)
    print("背びれ 生成 → 下敷き ECC %.3f" % cc)
    G2Cr = np.linalg.inv(np.vstack([M, [0, 0, 1]]))                           # 生成 → 下敷き(6 倍)
    G2C = np.array([[1, 0, FIN_SHIFT[0]], [0, 1, FIN_SHIFT[1]], [0, 0, 1]]) @ P2C @ np.array([[1 / 6, 0, 730], [0, 1 / 6, 440], [0, 0, 1]]) @ G2Cr
    ent, o, (X, Y) = put_layer("shark_fin", g, G2C)
    mj["layers"] = [l for l in mj["layers"] if l["name"] != "shark_fin"]
    i = [l["name"] for l in mj["layers"]].index("back hair") + 1            # 後ろ髪の前・袖と胴の後ろ(根元は肩に隠れる)
    mj["layers"][i:i] = [ent]
    rig["layers"]["shark_fin"] = {"role": "body", "_doc": "サメの背びれ(F77)。右肩の後ろ。胴(topwear)と同じ役 body = デフォーマ body の子(体の向き・傾き・呼吸について行く)。根元は胴と袖の後ろに隠れる"}
    rig["_sharkDoc"] = "サメのパジャマ(F77。tools/kf_shark.py が書く): 服の層の絵は服だけの生成から写した・string-r / -l = 白い紐 + ポンポン(ai6 の紐の ばね strR / strL)・shark_fin = 背びれ(役 body)"
    open(f"{DST}/model.json", "w").write(json.dumps(mj, ensure_ascii=False, indent=1) + "\n")
    open(f"{DST}/rig.json", "w").write(json.dumps(rig, ensure_ascii=False, indent=1) + "\n")


POSES = [{}] + [{k: v} for k in ("angleX", "angleY", "angleZ", "bodyX", "bodyZ") for v in (1, -1)] + \
        [{"angleX": x, "angleY": y, "angleZ": z} for x in (1, -1) for y in (1, -1) for z in (1, -1)] + \
        [{"angleX": x, "bodyX": x * 0.9, "bodyZ": x * 0.6} for x in (1, -1)]
CLOTH = ["topwear"] + [f"{n}-{s}" for s in "rl" for n in ("arm_upper", "arm_fore", "hand_rest")]


def check():
    """数字の点検。外れ = 終了コード 1
    1 服の形: 下ろした姿の服(胴・袖・下ろした手)の影絵が ai6 と同じか(違う画素の割合 1% まで)
    2 服の絵: 下ろした姿の胴と袖が、服だけの生成(gen_clothes_rest)と同じ色か(両方に絵のある所の差の中央値 25 まで)
    3 はみ出し: 21 姿で、ai11 の全身の影絵(背びれを除く)が ai6 からはみ出さないか(20 画素まで)
    4 背びれ: 胴(topwear)と同じ所の点の動きの差(21 姿で 0.5px まで)= 体について動く・背びれの根元が胴と袖の後ろに入っているか(下ろした姿で見える背びれの下の端が胴か袖に接する)
    5 紐の根元: 紐の上の端の点と、胴の同じ所の点の差(揺れを入れない。21 姿で 0.5px まで)
    6 ポンポンの揺れ: 体の向きを 0 → 1 に一気に動かした時の紐の先(ポンポン)の遅れの最大(左右とも 8px 以上・3 秒後の残り 1.5px まで)
    7 V の内側の縁: 胸元の肌の縁から外へ 0.5〜4px の濃さの並び(4 倍で撮った胴と首の層。肌からの距離ごとの明るさの中央値)が ai6 と同じか(6 姿で差 25 まで)
    8 白い袖口が無いか(F79): 腕の層(arm_・sleeve_・袖口を隠す布・手首の袖口・袖先の手)だけを撮り、手の絵のまわり 45px の中にある白〜ベージュ(不透明な所の内側だけ。縁の半透明の画素は地の色が混ざるので数えない。明るさ 170 以上・赤み r−b 8 以上)の画素を数える。
      下ろした姿・あくび・目をこする(rubA・rubB)・手を下ろす途中の 5 姿 × 左右で 30 画素まで(腹の白い布が袖の内側の縁に写った分は、手から離れているので数えない)"""
    import asyncio, kf_cdp
    bad = 0
    m11 = {l["name"]: l for l in json.loads(open(f"{DST}/model.json").read())["layers"]}
    def grid(name, n=6, top=False):
        L = m11[name]; im = np.asarray(Image.open(f"{DST}/{L['file']}").convert("RGBA"))[..., 3]
        ys, xs = np.nonzero(im > 200); sx, sy = L["w"] / im.shape[1], L["h"] / im.shape[0]
        if top: k = ys < ys.min() + 6 * K4; ys, xs = ys[k], xs[k]
        idx = np.linspace(0, len(ys) - 1, n).astype(int)
        return [[L["x"] + xs[i] * sx, L["y"] + ys[i] * sy] for i in idx]
    fin_pts = grid("shark_fin", 8); str_pts = {n: grid(n, 4, top=True) for n in ("string-r", "string-l")}
    only = lambda names: f"const O={json.dumps(names)};p.layers.forEach(L=>{{if(L.meta._v0===undefined)L.meta._v0=L.meta.visible;L.meta.visible=O.includes(L.name)&&L.meta._v0}});"
    restore = "p.layers.forEach(L=>{if(L.meta._v0!==undefined)L.meta.visible=L.meta._v0});"
    async def run():
        o = {}
        async with kf_cdp.Page() as pg:
            for model in ("ai11", "ai6"):
                k = "shk_" + model; await pg.puppet(k, model=model)
                async def shot(names=None, P=None):
                    await pg.pose(k, P or {}, pre=only(names) if names else restore)
                    return np.asarray((await pg.shot_view(k, (0, 0, 960, 1400), bg=(0, 0, 0, 0))).convert("RGBA"), np.float32)
                o[model, "cloth"] = await shot(CLOTH)
                hide = [n for n in m11 if n != "shark_fin"] if model == "ai11" else None
                o[model, "poses"] = [(await shot(hide, P))[..., 3] > 127 for P in POSES]
                if model == "ai11":
                    o["finshot"] = (await shot(["shark_fin"]))[..., 3] > 127
                    o["bodyshot"] = (await shot(["topwear", "arm_upper-l", "arm_upper-r"]))[..., 3] > 127
                    df, ds = [], []
                    for P in POSES:
                        a = await pg.points(k, [["shark_fin", x, y] for x, y in fin_pts], P); b = await pg.points(k, [["topwear", x, y] for x, y in fin_pts], P)
                        df.append(max(float(np.hypot(p[0] - q[0], p[1] - q[1])) for p, q in zip(a, b)))
                        w = 0
                        for n, pts in str_pts.items():
                            a = await pg.points(k, [[n, x, y] for x, y in pts], P); b = await pg.points(k, [["topwear", x, y] for x, y in pts], P)
                            w = max(w, max(float(np.hypot(p[0] - q[0], p[1] - q[1])) for p, q in zip(a, b)))
                        ds.append(w)
                    o["df"], o["ds"] = df, ds
                    await pg.pose(k, {})
                    o["sway"] = await pg.ev(f"""(()=>{{const p=window.__kfq['{k}'];const o={{strR:[],strL:[]}};for(let i=0;i<240;i++){{p.set('bodyX',i<6?0:1);p.update(1/60);for(const n in o)o[n].push(p.springs[n].out)}}
                        const r={{}};for(const n in o){{const a=o[n];let m=0;for(const v of a)if(Math.abs(v)>Math.abs(m))m=v;r[n]=[m,Math.max(...a.slice(186).map(Math.abs))]}}return r}})()""")
                if model == "ai11":
                    arm_l = [n for n in m11 if n.startswith(("arm_", "sleeve_", "hand_sleeve", "hand_wristcuff"))]
                    hand_l = [n for n in m11 if n.startswith("hand_") and n not in arm_l]
                    o["cuff"] = []
                    for nm, P in CUFF_POSES:
                        PP = {f"arm{S_}_{k_}": v_ for S_ in "RL" for k_, v_ in P.items()}
                        am, hm = await shot(arm_l, PP), (await shot(hand_l, PP))[..., 3] > 127
                        near = ndi.binary_dilation(hm, iterations=45) & ndi.binary_erosion(am[..., 3] > 250, iterations=1)
                        cream = near & (lum(am[..., :3]) >= 170) & (am[..., 0] - am[..., 2] >= 8)
                        o["cuff"].append((nm, int(cream.sum()), int(near.sum())))
                o[model, "vedge"] = []
                for P in VPOSES:
                    await pg.pose(k, P, pre=only(["topwear", "neck"]))
                    o[model, "vedge"].append(vedge(np.asarray((await pg.shot_view(k, VBOX, scale=4, bg=(0, 0, 0, 0))).convert("RGBA"), np.float32)))
                await pg.pose(k, {}, pre=restore)
        return o
    o = asyncio.run(run())
    a9, a6 = o["ai11", "cloth"][..., 3] > 127, o["ai6", "cloth"][..., 3] > 127
    miss, extra = int((a6 & ~a9).sum()), int((a9 & ~a6).sum()); r = (miss + extra) / a6.sum()
    ok = r <= 0.01; bad += not ok
    print(f"1 服の形(下ろした姿の胴 + 袖 + 下ろした手を ai6 と比べる): ai11 だけ {extra}・ai6 だけ {miss}({r * 100:.3f}%。合格 1% まで){'' if ok else ' ← 外れ'}")
    F = json.load(open(f"{S}/fit.json"))
    R = np.asarray(Image.open(f"{S}/gen_clothes_rest.png").convert("RGBA"), np.float32); Rw = warp(R, np.array(F["MR"]))
    sl = a9 & (Rw[..., 3] > 240) & (o["ai11", "cloth"][..., 3] > 250); sl &= ndi.binary_erosion(sl, iterations=4)
    sl &= ~is_skin(o["ai11", "cloth"][..., :3])
    d = np.abs(o["ai11", "cloth"][..., :3] - Rw[..., :3]).mean(-1)[sl]
    ok = float(np.median(d)) <= 25; bad += not ok
    print(f"2 服の絵(下ろした姿 − 服だけの生成。両方に絵のある所 {int(sl.sum())} 画素): 差の中央値 {np.median(d):.1f}・平均 {d.mean():.1f}(合格 中央値 25 まで){'' if ok else ' ← 外れ'}")
    rows = [(P, int((x & ~y).sum())) for P, x, y in zip(POSES, o["ai11", "poses"], o["ai6", "poses"])]
    w = max(rows, key=lambda t: t[1]); ok = w[1] <= 20; bad += not ok
    print(f"3 はみ出し({len(rows)} 姿。背びれを除く ai11 の影絵 − ai6): 最大 {w[1]}({json.dumps(w[0])}。合格 20 まで){'' if ok else ' ← 外れ'}")
    fs, bs = o["finshot"], o["bodyshot"]
    edge = fs & ~ndi.binary_erosion(fs, iterations=1); ys, xs = np.nonzero(fs)
    low = edge & (np.arange(fs.shape[0])[:, None] > ys.max() - 8)                  # 背びれの下の端の縁
    touch = float((low & ndi.binary_dilation(bs, iterations=2)).sum() / max(low.sum(), 1))
    ok = max(o["df"]) <= 0.5 and touch >= 0.9; bad += not ok
    print(f"4 背びれ: 胴との点の差 {len(POSES)} 姿で最大 {max(o['df']):.2f}px(合格 0.5px まで)・下の端の縁が胴か袖に接する割合 {touch:.2f}(合格 0.9 以上){'' if ok else ' ← 外れ'}")
    ok = max(o["ds"]) <= 0.5; bad += not ok
    print(f"5 紐の根元: 胴との点の差 最大 {max(o['ds']):.2f}px(揺れを入れない。合格 0.5px まで){'' if ok else ' ← 外れ'}")
    sw = o["sway"]; ok = all(abs(v[0]) >= 8 and v[1] <= 1.5 for v in sw.values()); bad += not ok
    print(f"6 ポンポンの揺れ(体の向き 0 → 1 を一気に): " + "・".join(f"{n} 遅れ {v[0]:+.1f}px 3 秒後の残り {v[1]:.1f}px" for n, v in sw.items()) + f"(合格 8px 以上・残り 1.5px まで){'' if ok else ' ← 外れ'}")
    dv = [max(abs(a - b) for a, b in zip(p11, p6)) for p11, p6 in zip(o["ai11", "vedge"], o["ai6", "vedge"])]
    i = int(np.argmax(dv)); ok = dv[i] <= 25; bad += not ok
    print(f"7 V の内側の縁(肌から 0.5〜4px の濃さの並び。{len(VPOSES)} 姿): ai6 との差 最大 {dv[i]:.0f}({json.dumps(VPOSES[i])}: ai11 {[round(v) for v in o['ai11', 'vedge'][i]]} / ai6 {[round(v) for v in o['ai6', 'vedge'][i]]}。合格 25 まで){'' if ok else ' ← 外れ'}")
    w = max(o["cuff"], key=lambda t: t[1]); ok = w[1] <= 30; bad += not ok
    print(f"8 白い袖口(腕の層の、手のまわり 45px の白〜ベージュ。{len(o['cuff'])} 姿 × 左右): " + "・".join(f"{n} {c}" for n, c, _ in o["cuff"]) + f"(最大 {w[0]} {w[1]} 画素。合格 30 まで){'' if ok else ' ← 外れ'}")
    return 1 if bad else 0


# 点検 8 の姿(左右に同じ値。値は目をこする・あくびの途中を測った物)
CUFF_POSES = [("下ろした姿", {}),
              ("あくび", {"shoulder": -40, "elbow": -118, "short": 0.1, "lift": 0.5, "cover": 1, "front": 1}),
              ("rubA", {"shoulder": -26, "elbow": -150, "wrist": 15, "lift": 0.5, "cover": 4, "front": 2}),
              ("rubB", {"shoulder": 117, "elbow": 123, "wrist": 18.6, "short": 0.1, "lift": 0.05, "cover": 4, "front": 2}),
              ("下ろす途中", {"shoulder": -1.3, "elbow": -28, "wrist": -18.5, "short": 0.12, "front": 0.33})]


VBOX = (440, 470, 110, 70)                      # 胸元の V(キャンバス)。4 倍で撮る
VPOSES = [{}, {"bodyX": 1}, {"bodyX": -1}, {"bodyZ": 1}, {"bodyZ": -1}, {"angleZ": 1}]
def vedge(im, s=4):
    """V の内側の縁の濃さの並び: 肌(いちばん大きなかたまり)から外へ 0.5px ごと 4px までの、布の画素の明るさの中央値"""
    a = im[..., 3] > 250; rgb = im[..., :3]; L = lum(rgb)
    skin = ndi.binary_fill_holes(is_skin(rgb) & a)
    lab, n = ndi.label(skin); skin = lab == 1 + int(np.argmax(ndi.sum(skin, lab, range(1, n + 1))))
    d = ndi.distance_transform_edt(~skin) / s
    cloth = a & ~skin & ~(rgb[..., 0] - rgb[..., 2] > 40)          # 鎖骨の赤い線は数えない
    return [float(np.median(L[cloth & (d > k - 0.5) & (d <= k)])) for k in np.arange(0.5, 4.01, 0.5)]


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("cmd", choices=["dress", "parts", "all", "check"]); a = ap.parse_args()
    if a.cmd == "check": sys.exit(check())
    if a.cmd in ("dress", "all"): dress()
    if a.cmd in ("parts", "all"): parts()


if __name__ == "__main__":
    main()
