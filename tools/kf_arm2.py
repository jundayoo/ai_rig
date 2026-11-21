#!/usr/bin/env python3
"""腕と手の道具その 2: 素肌の腕(半袖など)。1 枚の「下ろした姿の絵」と「腕と袖を抜いた胴の絵」から、胴・腕(袖つき)・手を作る(F39)。
パーカーの長袖(tools/kf_arms.py)と違い、腕は 1 枚の層(袖 + 素肌の腕)で、付け根の線(腕を抜いた胴の袖ぐり)から袖の側へ入るほど大きく回る。

  register: 絵を画面の座標に写す行列を求める(下ろした姿 = 頭の特徴点で今のモデルに合わせる。腕を抜いた胴・見本 = 下ろした姿の絵に合わせる)
  cut [--debug 絵]: 層の絵を書く(topwear = 腕を抜いた胴の絵、arm-r/l = 下ろした姿の絵の 袖 + 腕、hand_rest/open/peace-r/l)
                    + model.json のレイヤー・rig.json の arms(関節・付け根の線・曲げ幅)と layers
  fidelity: 下ろした姿のモデルと、下ろした姿の絵の、体の所の画素差(腕と袖は絵そのまま = 0 に近いはず)
  shape: 袖の形と長さを、肩を上げた見本から測って rig.json に書く
  refs [--out 絵]: 見本(肩を上げた・肘を曲げた・身振りの止めた姿)と、リグでいちばん合う姿を探して比べる(体の形の重なり・手の位置)

使い方(ai_rig の中で): uv run -q --with websockets --with pillow --with numpy --with scipy --with opencv-python-headless python tools/kf_arm2.py <サブコマンド> [--model ai4t]
"""
import argparse, asyncio, json, sys
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage as ndi

sys.path.insert(0, str(Path(__file__).parent))
import kf_arms as K
import kf_cdp

ROOT = Path(__file__).resolve().parents[1]
W, HX, VIEW = K.W, K.HX, K.VIEW
SIDES = ("r", "l")
MID = 483


def setup(model):
    global MODEL, SRC
    MODEL = ROOT / "models" / model; SRC = MODEL / "arms.src.json"
    K.MODEL = MODEL; K.SRC = SRC; kf_cdp.MODEL = f"models/{model}/"


def cfg():
    return json.loads(SRC.read_text())


def body_masks(rgb):
    """絵(白い地)から 服(暗い布。中の文字も含む)・肌のかたまり(首と顔 / 右腕 / 左腕)を拾う。rgb は画面の座標(どの大きさでもよい。ox, oy = 左上の座標)"""
    mx, mn = rgb.max(-1), rgb.min(-1)
    dark = ndi.binary_opening(mx < 125, iterations=1)
    lab, n = ndi.label(dark)
    cloth = ndi.binary_fill_holes(lab == (1 + int(np.argmax(ndi.sum(dark, lab, range(1, n + 1))))))    # いちばん大きい暗いかたまり = 服
    skin = ~(mn > 246) & ~K.is_hair(rgb) & ~cloth & (mx > 150) & ((rgb[..., 0] - rgb[..., 2]) < 90)
    skin = ndi.binary_opening(skin, iterations=2)
    return cloth, skin


def arm_skin(skin, cloth, ox, side):
    """肌のかたまりのうち、その側の腕(服に付いていて、真ん中から離れている物。いちばん大きい物)"""
    lab, n = ndi.label(skin)
    near = ndi.binary_dilation(cloth, iterations=8)
    best, out = 0, np.zeros(skin.shape, bool)
    for i in range(1, n + 1):
        m = lab == i; a = int(m.sum())
        if a < 800 or not (m & near).any(): continue
        cx = ndi.center_of_mass(m)[1] + ox
        if abs(cx - MID) < 90: continue                                         # 首・顔
        if (cx < MID) != (side == "r"): continue
        if a > best: best, out = a, ndi.binary_fill_holes(m)
    return out


def warp_view(path, M):
    return K.warp_view(path, M)


# ---------------------------------------------------------------- register
def register(a):
    import cv2
    C = cfg(); C.setdefault("reg", {})
    sift = cv2.SIFT_create(8000)

    def fit(src, dst, ok):
        k1, d1 = sift.detectAndCompute(cv2.cvtColor(src, cv2.COLOR_BGR2GRAY), None)
        k2, d2 = sift.detectAndCompute(cv2.cvtColor(dst, cv2.COLOR_BGR2GRAY), None)
        good = [p for p, q in cv2.BFMatcher().knnMatch(d1, d2, k=2) if p.distance < 0.75 * q.distance and ok(k2[p.trainIdx].pt)]
        p1 = np.float32([k1[g.queryIdx].pt for g in good]); p2 = np.float32([k2[g.trainIdx].pt for g in good])
        cv2.setRNGSeed(7)
        M, inl = cv2.estimateAffinePartial2D(p1, p2, method=cv2.RANSAC, ransacReprojThreshold=2.0)
        res = np.linalg.norm((p1 @ M[:, :2].T + M[:, 2]) - p2, axis=1)[inl.ravel() == 1]
        return M, int(inl.sum()), len(good), float(np.median(res))

    async def shot():
        async with kf_cdp.Page() as pg:
            await pg.puppet("b", None); await pg.pose("b", {})
            return await pg.shot("b")
    head = cv2.cvtColor(np.asarray(asyncio.run(shot()).convert("RGB")), cv2.COLOR_RGB2BGR)
    rest = cv2.imread(str(ROOT / C["art"]["rest"]))
    M, ni, ng, res = fit(rest, head, lambda p: p[1] < 430)                      # 頭の特徴点だけ(体は服が違う)
    print(f"下ろした姿: 合った点 {ni}/{ng} 倍率 {np.hypot(M[0,0], M[1,0]):.4f} ずれの中央値 {res:.2f}px")
    C["reg"]["rest"] = M.tolist()
    M3 = np.vstack([M, [0, 0, 1]])

    def to_canvas(path, ok, label):
        src = cv2.imread(str(ROOT / path))
        m, ni, ng, res = fit(src, rest, ok)                                    # 下ろした姿の絵に合わせてから、画面へ
        print(f"{label}: 合った点 {ni}/{ng} 倍率 {np.hypot(m[0,0], m[1,0]):.4f} ずれの中央値 {res:.2f}px")
        return (M3 @ np.vstack([m, [0, 0, 1]]))[:2].tolist()
    C["reg"]["noarms"] = to_canvas(C["art"]["noarms"], lambda p: True, "腕を抜いた胴")
    mid = rest.shape[1] / 2
    C["reg"]["refs"] = {}
    for R in C.get("refs", []):
        ok = (lambda p: p[0] > mid - 60) if R["side"] == "r" else (lambda p: p[0] < mid + 60)     # 動かしていない側と体の真ん中
        C["reg"]["refs"][R["file"]] = to_canvas(R["file"], ok, "見本 " + R["file"].split("/")[-1])
    SRC.write_text(json.dumps(C, ensure_ascii=False, indent=1) + "\n")


# ---------------------------------------------------------------- cut
def cut(a):
    import cv2
    C = cfg()
    rest = K.warp(C["art"]["rest"], C["reg"]["rest"])[..., :3]
    noar = K.warp(C["art"]["noarms"], C["reg"]["noarms"])[..., :3]
    YY, XX = np.mgrid[0:HX, 0:W].astype(np.float32)
    r_cloth, r_skin = body_masks(rest)
    n_cloth, n_skin = body_masks(noar)

    def dehair(img, cloth):
        """服の中に残った髪の色の点(服の上にかかっていた髪の房。穴として埋まって服に入った所)を、いちばん近い布の色にする"""
        warm = (img[..., 0] - img[..., 2] > 40) & (img.max(-1) > 90) & (YY < C.get("collarMaxY", 560))   # 襟と肩のあたりの、暖かい色の点(影になった髪。印の赤は下の方なので入らない)
        bad = cloth & (K.is_hair(img) | warm)
        bad = ndi.binary_dilation(bad, iterations=2) & cloth & (img.max(-1) > 60) & ~(img.min(-1) > 200) & ((img[..., 0] - img[..., 2]) > 12)  # まわりの中間の色も
        if not bad.any(): return img
        good = cloth & ~ndi.binary_dilation(bad, iterations=2) & (img.max(-1) < 110)
        idx = ndi.distance_transform_edt(~good, return_distances=False, return_indices=True)
        out = img.copy(); out[bad] = img[idx[0][bad], idx[1][bad]]
        return out
    rest = dehair(rest, r_cloth); noar = dehair(noar, n_cloth)
    # --- 胴: 腕を抜いた胴の絵(服 + 首から下の肌)
    lab, n = ndi.label(n_skin)
    neck = np.zeros((HX, W), bool)
    for i in range(1, n + 1):
        m = lab == i
        if abs(ndi.center_of_mass(m)[1] - MID) < 90 and m.sum() > 2000: neck |= m
    neck = ndi.binary_fill_holes(neck) & (YY >= C["neckTop"])                    # 鎖骨の線など、肌の中の線も入れる
    # 服と肌の間の中間の色の点(襟の縁のぼかし)も入れる(抜けると、後ろの髪が点々に見える)
    both = ndi.binary_fill_holes(ndi.binary_closing(n_cloth | neck, iterations=3)) & (YY >= C["neckTop"])
    neck = neck | (both & ~n_cloth)
    # 肌の縁の線(首から肩への線)も入れる: 肌のすぐ外 3px の、髪でも白い地でもない点(入れないと線が点々になる)
    neck |= ndi.binary_dilation(neck, iterations=3) & ~K.is_hair(noar) & ~(noar.min(-1) > 246) & ~n_cloth & (YY >= C["neckTop"])
    # 首もとの肌に入った髪の色の点(襟と肌の間にかかっていた髪の房の先)は、いちばん近い髪でない色にする
    hb = neck & K.is_hair(noar)
    if hb.any():
        ok_ = (n_cloth | neck) & ~ndi.binary_dilation(hb, iterations=1)
        idx = ndi.distance_transform_edt(~ok_, return_distances=False, return_indices=True)
        noar = noar.copy(); noar[hb] = noar[idx[0][hb], idx[1][hb]]
    # 襟のまわりの欠け(腕を抜いた胴の絵で、横の髪の房が襟や肩にかかっていた所)は、いちばん近い布の色で埋める
    solid = n_cloth | neck
    hole = ndi.binary_closing(solid, ndi.generate_binary_structure(2, 2), iterations=C.get("collarClose", 14)) & ~solid & (YY < C.get("collarMaxY", 560))
    if hole.any():
        idx = ndi.distance_transform_edt(~ndi.binary_erosion(n_cloth, iterations=3), return_distances=False, return_indices=True)
        noar = noar.copy(); noar[hole] = noar[idx[0][hole], idx[1][hole]]
        n_cloth = n_cloth | hole
    torso = K.matte(noar, n_cloth | neck)
    sil = n_cloth                                                               # 腕を抜いた胴の形(袖ぐり = 付け根の線)
    layers, joints, dbg = {}, {}, []
    sheet = np.asarray(Image.open(ROOT / C["art"]["hands"]).convert("RGBA"), np.float32)
    for s in SIDES:
        sg = 1 if s == "r" else -1
        half = (XX < MID) if s == "r" else (XX >= MID)
        sk = arm_skin(r_skin, r_cloth, 0, s)
        # --- 袖: 下ろした姿の服のうち、腕を抜いた胴の外。細いすじ(絵どうしの数 px のずれ)は捨てる。腕の肌に付いているかたまりだけ
        sl = ndi.binary_opening(r_cloth & ~sil & half, iterations=3)
        sl = K.keep_cc(sl, ndi.binary_dilation(sk, iterations=6))
        sl = ndi.binary_dilation(sl, iterations=3) & r_cloth & ~sil & half
        # 付け根の重なり: 袖に接する胴の側 root px も腕の層に入れる(ここは回らないので、胴と同じ所に重なったまま = 切れ目が見えない)
        root = ndi.binary_dilation(sl, iterations=C["root"]) & r_cloth & sil & half
        sleeve = K.matte(rest, sl | root)                                       # 袖(布だけ)
        arm = K.matte(rest, sk)                                                 # 素肌の腕(見えている所)
        # --- 付け根の線(袖ぐり): 胴の形の縁のうち、袖に接している所。上から下へ
        edge = sil & ~ndi.binary_erosion(sil) & ndi.binary_dilation(sl, iterations=2) & half & (YY <= C["armpitY"])   # 袖ぐりだけ(脇より下の胴の横は入れない)
        ys = np.where(edge.any(1))[0]
        pts = []
        for y in np.linspace(ys.min(), ys.max(), 9).round().astype(int):
            xs = np.where(edge[y])[0]
            if len(xs): pts.append([int(xs.min() if s == "r" else xs.max()), int(y)])
        seam = pts
        # --- 関節: 肩 = 袖ぐりの上から 3 割の所(胴の側へ 6px)、手首 = 腕の下の方でいちばん細い行、肘 = 肩と手首の真ん中の高さの腕の真ん中
        ay = np.where(sk.any(1))[0]
        cx = lambda y: float(np.mean(np.where(sk[int(y)])[0]))
        wid = np.array([sk[y].sum() for y in ay])
        lo = int(len(ay) * 0.6); hi = int(len(ay) * 0.93)
        wy = int(ay[lo + int(np.argmin(ndi.uniform_filter1d(wid[lo:hi].astype(float), 9)))])
        y_sh = ys.min() + 0.3 * (ys.max() - ys.min())
        sh = [float(np.interp(y_sh, [p[1] for p in seam], [p[0] for p in seam])) + 6 * sg, float(y_sh)]
        wr = [cx(wy), float(wy)]
        ey = (sh[1] + wr[1]) / 2
        el = [cx(ey) if sk[int(ey)].any() else (sh[0] + wr[0]) / 2, float(ey)]
        J = {k: [round(v, 1) for v in p] for k, p in (("shoulder", sh), ("elbow", el), ("wrist", wr))}
        for k in ("shoulder", "elbow", "wrist"):
            if k in C.get(s, {}): J[k] = C[s][k]                                # 手で決めた値があればそれ
        sh, el, wr = (np.float32(J[k]) for k in ("shoulder", "elbow", "wrist"))
        J["seam"] = seam; J["blend"] = C["blend"]
        joints[s] = J
        # --- 手首で分ける: 手 = 手首の 12px 手前から先(腕と同じ絵が重なる)、腕 = 手首の 6px 先まで
        fv = (wr - el) / np.linalg.norm(wr - el)
        t = (XX - wr[0]) * fv[0] + (YY - wr[1]) * fv[1]
        hand = arm.copy(); hand[..., 3] *= np.clip((t + 12) / 1.5 + 0.5, 0, 1) * sk
        arm[..., 3] *= np.clip((6 - t) / 1.5 + 0.5, 0, 1)
        # --- 袖の下に隠れている上腕: 肘のすぐ先の腕の断面(輪郭の線ごと)を、上腕の向きに肩まで延ばして作る(腕を上げると袖の先から見える)
        u1 = (el - sh) / np.linalg.norm(el - sh); L1 = float(np.linalg.norm(el - sh))
        n1 = np.float32([-u1[1], u1[0]])
        nf = np.float32([-fv[1], fv[0]])
        ks = np.arange(-80, 81, dtype=np.float32)
        sec = np.zeros((len(ks), 4), np.float32)
        for off in (18, 22, 26, 30, 34):                                        # 肘から前腕へ 18〜34px 先の断面をならす
            q = el + fv * off
            mx_, my_ = (q[0] + nf[0] * ks).reshape(1, -1), (q[1] + nf[1] * ks).reshape(1, -1)
            smp = cv2.remap(np.dstack([arm[..., :3] * arm[..., 3:4] / 255, arm[..., 3]]), mx_, my_, cv2.INTER_LINEAR)[0]
            sec += smp / 5
        t1 = (XX - sh[0]) * u1[0] + (YY - sh[1]) * u1[1]
        nn = (XX - sh[0]) * n1[0] + (YY - sh[1]) * n1[1]
        thick = 1 + C.get("upperThick", 0.1) * np.clip(1 - t1 / L1, 0, 1)        # 肩に近いほど少し太く
        idx = np.clip(nn / thick + 80, 0, 160)
        i0 = np.floor(idx).astype(int); fr = (idx - i0)[..., None]; i1 = np.minimum(i0 + 1, 160)
        ex = sec[i0] * (1 - fr) + sec[i1] * fr
        ex[..., :3] = ex[..., :3] / np.maximum(ex[..., 3:4] / 255, 1e-6)
        ex[..., 3] *= np.clip((t1 + 6) / 6, 0, 1) * (t1 < L1 + 40) * (np.abs(nn) < 80)
        # 肩に近い所(上腕の上 1/3)は、下ろした姿で袖に隠れる所だけ(袖の切れ込みから肌が見えないように)。そこから先は切らない
        # (裾のあたりで切ると、腕を上げて袖が短くなった時に、延ばした上腕と見えている腕の間にすき間が出る)
        ex[..., 3] *= np.where(t1 < L1 * 0.35, ndi.binary_erosion(sl | root, iterations=3), 1.0)
        arm = K.over(ex, arm)                                                   # 見えている腕の絵が上
        # --- 描く順のために肘で 2 枚に(上腕側 → 袖 → 前腕側。曲げると前腕が袖の前に来る)。2 枚とも同じ曲げ方なので分け目は重なる
        se = (XX - el[0]) * fv[0] + (YY - el[1]) * fv[1]
        up, fo = arm.copy(), arm.copy()
        up[..., 3] *= np.clip((10 - se) / 1.5 + 0.5, 0, 1)
        fo[..., 3] *= np.clip(se / 6, 0, 1)
        layers[f"arm_upper-{s}"] = up; layers[f"arm_fore-{s}"] = fo; layers[f"sleeve-{s}"] = sleeve; layers[f"hand_rest-{s}"] = hand
        skin_col = np.median(rest[ndi.binary_erosion(sk, iterations=4) & (K.lum(rest) > 205)], axis=0)
        # --- 開いた手・ピース: 手の一覧から。前腕の向きに回し、付け根を手首の 10px 手前に置いて、付け根の 12px は透明から少しずつ出す(腕の肌となじませる)
        for hname in ("open", "peace"):
            x0, y0, x1, y1 = C["hands"][hname]["cell"]
            cell = sheet[y0:y1, x0:x1].copy()
            lab, n = ndi.label(cell[..., 3] > 128)
            big = lab == (1 + int(np.argmax(ndi.sum(cell[..., 3] > 128, lab, range(1, n + 1)))))
            cell[..., 3] *= ndi.binary_dilation(big, iterations=2)
            yy, xx = np.where(big)
            if s == "r": cell = cell[:, ::-1].copy(); xx = cell.shape[1] - 1 - xx
            by = yy.max(); bx = xx[yy >= by - 3]; base = np.float32([(bx.min() + bx.max()) / 2, by])
            sc = C["hands"]["height"] / (yy.max() - yy.min() + 1)
            bright = big & (K.lum(cell[..., :3]) > 205) if s != "r" else (cell[..., 3] > 128) & (K.lum(cell[..., :3]) > 205)
            cell[..., :3] = np.clip(cell[..., :3] * (skin_col / np.median(cell[..., :3][bright], axis=0)), 0, 255)
            if C["hands"].get("lineGrow"):
                g = C["hands"]["lineGrow"]; cell[..., :3] = ndi.minimum_filter(cell[..., :3], size=(g, g, 1))
            Rm = np.float32([[-fv[1], -fv[0]], [fv[0], -fv[1]]]) * sc
            M = np.hstack([Rm, (wr - fv * 10 - Rm @ base)[:, None]])
            pm = cell.copy(); pm[..., :3] *= pm[..., 3:4] / 255
            w = cv2.warpAffine(pm, M, (W, HX), flags=cv2.INTER_AREA, borderValue=(0, 0, 0, 0))
            w[..., :3] = w[..., :3] / np.maximum(w[..., 3:4] / 255, 1e-6)
            w[..., 3] *= np.clip((t + 10) / 12, 0, 1)
            layers[f"hand_{hname}-{s}"] = w
        dbg.append((seam, J))
        print(f"腕 {s}: 肩 {J['shoulder']}・肘 {J['elbow']}・手首 {J['wrist']}・袖 {int(sl.sum())} 点・付け根の線 {len(seam)} 点")
    # --- 首の層: 元のモデル(パーカー)の首の絵は、下の縁がフードの線に沿って切ってある(縁に暗い点が残る)。
    #     下の縁から neckFade px を透明へぼかして、胴の層の肌(T シャツの絵の首もと)になじませる
    if C.get("neckFrom"):
        src = ROOT / "models" / C["neckFrom"] / "layers/neck.png"
        nk = np.asarray(Image.open(src).convert("RGBA"), np.float32).copy()
        mj = json.loads((MODEL / "model.json").read_text()); nl = next(l for l in mj["layers"] if l["name"] == "neck")
        yy = np.arange(nk.shape[0])[:, None] + nl["y"]
        mk = nk[..., 3] > 127
        below = np.zeros_like(mk); below[:-3] = mk[3:]                          # 3px 下も首の絵か
        bottom = mk & ~below & (yy >= C["neckFadeFrom"])                        # 下向きの縁(フードの V の線に沿った縁)。首の横の線は入らない
        dist = ndi.distance_transform_edt(~bottom)
        nk[..., 3] *= np.clip((dist - 3) / C["neckFade"], 0, 1)
        Image.fromarray(np.uint8(nk.round()), "RGBA").save(MODEL / "layers/neck.png")
    # --- 書く
    m = json.loads((MODEL / "model.json").read_text())
    m["layers"] = [l for l in m["layers"] if not l["name"].startswith(("arm-", "arm_", "hand_", "sleeve-"))]
    tw = next(l for l in m["layers"] if l["name"] == "topwear")
    tw.update(K.crop_save(torso, "layers/topwear.png"))
    order = [f"arm_upper-{s}" for s in SIDES] + [f"sleeve-{s}" for s in SIDES] + [f"arm_fore-{s}" for s in SIDES] + [f"hand_{h}-{s}" for s in SIDES for h in ("rest", "open", "peace")]
    at = next(i for i, l in enumerate(m["layers"]) if l["name"] == C["after"]) + 1
    new = []
    for nme in order:
        e = K.crop_save(layers[nme], "layers/" + nme.replace("-", "_") + ".png")
        new.append({"name": nme, **e, "visible": True, "opacity": 1.0})
    m["layers"][at:at] = new
    (MODEL / "model.json").write_text(json.dumps(m, ensure_ascii=False, indent=1) + "\n")
    rig = json.loads((MODEL / "rig.json").read_text())
    for s in SIDES:
        for kk in ("bend", "shape", "web"):
            if kk in rig.get("arms", {}).get(s, {}): joints[s][kk] = rig["arms"][s][kk]
    rig["arms"] = joints
    rig["_armsDoc"] = ("腕(F39。素肌の腕。道具 tools/kf_arm2.py cut が書く。元は arms.src.json)。shoulder / elbow / wrist = 関節(回す中心)、"
                       "seam = 付け根の線(腕を抜いた胴の袖ぐり。上から下)。肩で回る量は、この線から袖の側へ入った深さで決まる(blend.shoulder px で全部)。"
                       "blend.elbow = 肘をなめらかに曲げる幅。層: arm_upper / arm_fore = 素肌の腕(seg limb。肩で全部回る・肘でなめらかに曲がる。袖の下の上腕は道具が延ばして作る)、"
                       "sleeve = 袖(seg cloth。付け根の線からの深さで回り、shape で形と長さが変わる。肘では曲がらない)。重ね順: 胴 → 上腕 → 袖 → 前腕 → 手")
    for nme in list(rig["layers"]):
        if nme.startswith(("arm-", "arm_", "hand_", "sleeve-")): del rig["layers"][nme]
    for nme in order:
        if nme.startswith("arm_"): rig["layers"][nme] = {"role": "body", "arm": {"side": nme[-1], "seg": "limb"}, "cell": 8}
        elif nme.startswith("sleeve-"): rig["layers"][nme] = {"role": "body", "arm": {"side": nme[-1], "seg": "cloth"}, "cell": 8}
        else: rig["layers"][nme] = {"role": "body", "arm": {"side": nme[-1], "seg": "hand", "hand": nme.split("-")[0].split("_")[1]}}
    (MODEL / "rig.json").write_text(json.dumps(rig, ensure_ascii=False, indent=1) + "\n")
    if a.debug:
        from PIL import ImageDraw
        bg = np.zeros((HX, W, 4), np.float32); bg[..., :3] = (255, 0, 255); bg[..., 3] = 255
        o = K.over(bg, torso)
        for s in SIDES:
            for nme in (f"arm_upper-{s}", f"sleeve-{s}", f"arm_fore-{s}", f"hand_rest-{s}"): o = K.over(o, layers[nme])
        im = Image.fromarray(np.uint8(o[..., :3])); d = ImageDraw.Draw(im)
        for seam, J in dbg:
            d.line([tuple(p) for p in seam], fill=(255, 255, 0), width=2)
            for k, c in (("shoulder", (255, 0, 0)), ("elbow", (0, 255, 0)), ("wrist", (255, 128, 0))):
                x, y = J[k]; d.ellipse([x - 5, y - 5, x + 5, y + 5], outline=c, width=2)
        im.save(a.debug)


# ---------------------------------------------------------------- 点検
BODY = lambda: ["topwear"] + [f"{k}-{s}" for s in SIDES for k in ("arm_upper", "sleeve", "arm_fore")]


def fidelity(a):
    C = cfg()
    rest = warp_view(C["art"]["rest"], C["reg"]["rest"])

    async def run():
        async with kf_cdp.Page() as pg:
            await pg.puppet("now", None)
            names = BODY() + [f"hand_rest-{s}" for s in SIDES]
            await pg.pose("now", {}, pre=K.only_js(names))
            im = np.asarray(await pg.shot_view("now", VIEW, bg=(1, 1, 1, 1)).convert("RGB") if False else (await pg.shot_view("now", VIEW, bg=(1, 1, 1, 1))).convert("RGB"), np.float32)
            await pg.ev(K.RESTORE_JS)
            return im
    im = asyncio.run(run())
    cloth, skin = body_masks(rest)
    arms = np.zeros(cloth.shape, bool)
    for s in SIDES: arms |= arm_skin(skin, cloth, VIEW[0], s)
    d = np.abs(im - rest).max(-1)
    sil = body_masks(im)[0]
    sleeve = cloth & ~ndi.binary_dilation(body_masks(warp_view(C["art"]["noarms"], C["reg"]["noarms"]))[0], iterations=2)
    for name, m in (("腕の肌", ndi.binary_erosion(arms, iterations=2)), ("袖", ndi.binary_erosion(sleeve, iterations=2)), ("胴(腕を抜いた胴の絵を使うので、下ろした姿の絵とは別の絵)", cloth & ~sleeve)):
        print(f"fidelity {name}: 平均 {d[m].mean():.2f}・99% {np.percentile(d[m], 99):.0f}・8 より大きい点 {int((d[m] > 8).sum())} / {int(m.sum())}")
    bad = d[ndi.binary_erosion(arms, iterations=2)].mean() > 2 or d[ndi.binary_erosion(sleeve, iterations=2)].mean() > 3
    if a.out: Image.fromarray(np.uint8(np.hstack([rest, im, np.repeat(np.clip(d * 6, 0, 255)[..., None], 3, -1)]))[600:1960, 400:1900:1] if False else np.uint8(np.hstack([rest[560:1960, 700:1700], im[560:1960, 700:1700], np.repeat(np.clip(d * 6, 0, 255)[..., None], 3, -1)[560:1960, 700:1700]]))).save(a.out)
    return 1 if bad else 0


def shape(a):
    """袖の形と長さを、肩を上げた見本から測って rig.json の arms.<側>.shape に書く(runtime/arms.js の shapeWarp が袖の層にかける)。
    見本ごとに: 肩の角度を合わせる(体の形の重なりがいちばん大きい角度)→ 見本の袖 = 見本の服から胴(今のリグの胴を 6px 太らせた物)を引いた所 →
    腕の軸(肩 → 肘の向きをその角度だけ回した向き)に沿って、軸に直角な 下の縁・上の縁 と、袖の先(裾)までの長さを測る。
    下ろした姿の袖も同じ測り方。見本の無い側は、見本のある側の「下ろした形からの差」と長さの比を写す"""
    C = cfg(); rig = json.loads((MODEL / "rig.json").read_text())
    YY, XX = np.mgrid[0:VIEW[3], 0:VIEW[2]]
    MX, MY = XX + VIEW[0], YY + VIEW[1]
    N = 13

    def profile(mask, sh, u, n, tmax=460):
        """軸(sh から u の向き)に沿って 4px ごとに、直角の向き n での 袖のいちばん内側・外側(px)。返り値: t の列, lo, hi, 裾の t"""
        ts = np.arange(0, tmax, 4.0); lo = np.full(len(ts), np.nan); hi = np.full(len(ts), np.nan)
        k = np.arange(-260, 261)
        for i, t in enumerate(ts):
            q = sh + u * t
            xs = np.round(q[0] + n[0] * k - VIEW[0]).astype(int); ys = np.round(q[1] + n[1] * k - VIEW[1]).astype(int)
            ok = (xs >= 0) & (xs < VIEW[2]) & (ys >= 0) & (ys < VIEW[3])
            on = np.zeros(len(k), bool); on[ok] = mask[ys[ok], xs[ok]]
            if on.sum() < 6: continue
            # 軸にいちばん近い、つながった 1 本だけ(離れた所の細い布のかけら = 胴の縁の数 px のずれ を拾わない)
            idx = np.where(on)[0]; c = int(idx[np.abs(k[idx]).argmin()])
            a0 = b0 = c
            while a0 > 0 and on[a0 - 1]: a0 -= 1
            while b0 < len(k) - 1 and on[b0 + 1]: b0 += 1
            if b0 - a0 >= 6: lo[i], hi[i] = k[a0], k[b0]
        have = np.where(~np.isnan(lo))[0]
        return ts, lo, hi, (float(ts[have.max()]) if len(have) else 0.0)

    async def run():
        out = {}
        async with kf_cdp.Page() as pg:
            await pg.puppet("now", None)
            await pg.ev("(()=>{const p=window.__kfq.now;for(const s of ['r','l']){delete p.rig.arms[s].shape;delete p.rig.arms[s].web}return 1})()")

            async def cover(P, names):
                await pg.pose("now", P, pre=K.only_js(names))
                c = np.asarray(await pg.shot_view("now", VIEW))[..., 3] >= 128
                await pg.ev(K.RESTORE_JS); return c
            tor0 = await cover({}, ["topwear"])
            torso = ndi.binary_dilation(tor0, iterations=6)
            webs = {}
            for s in SIDES:
                sg = 1 if s == "r" else -1; Pn = "arm" + s.upper() + "_"
                J = rig["arms"][s]; sh, el = np.float32(J["shoulder"]), np.float32(J["elbow"])
                u0 = (el - sh) / np.linalg.norm(el - sh); n0 = np.float32([-u0[1], u0[0]]) * sg
                ts, lo0, hi0, hem0 = profile(await cover({}, [f"sleeve-{s}"]), sh, u0, n0)
                keys = []
                for R in C.get("refs", []):
                    if R["side"] != s or R["joint"] != "shoulder": continue
                    rgb = warp_view(R["file"], C["reg"]["refs"][R["file"]])
                    cloth, skin = body_masks(rgb)
                    arm = arm_skin(skin, cloth, VIEW[0], s)
                    side = ((MX < MID - 13) if s == "r" else (MX > MID + 13))
                    A = (cloth | arm) & side
                    names = BODY() + [f"hand_rest-{s}"]
                    best, bv = 0, -1
                    for ang in list(range(0, 181, 10)):
                        B = (await cover({Pn + "shoulder": ang}, names)) & side
                        v = (A & B).sum() / max(1, (A | B).sum())
                        if v > bv: best, bv = ang, v
                    for ang in (best - 6, best - 3, best + 3, best + 6):
                        B = (await cover({Pn + "shoulder": ang}, names)) & side
                        v = (A & B).sum() / max(1, (A | B).sum())
                        if v > bv: best, bv = ang, v
                    th = np.radians(best) * sg; c_, s_ = np.cos(th), np.sin(th)
                    Rm = np.float32([[c_, -s_], [s_, c_]])
                    ts, lo, hi, hem = profile(ndi.binary_opening(cloth & ~torso & side, iterations=3), sh, Rm @ u0, Rm @ n0)
                    keys.append((best, lo, hi, hem, R["file"].split("/")[-1]))
                    # 脇の布: 行ごとの、今の胴の縁 − 見本の服の縁(真ん中から外へたどった端)。腕が通っている行(webCap より大きい)は、すぐ下の測れた行の値
                    Wc = C["web"]
                    wy = list(range(int(sh[1]) + Wc["ramp"][0], Wc["maxY"] + 1, 20))

                    def edge(m, y):
                        row = m[y - VIEW[1]]; x = MID - VIEW[0]
                        while 0 < x < VIEW[2] - 1 and row[x - sg]: x -= sg
                        return x + VIEW[0]
                    E = [edge(tor0, y) for y in wy]
                    d = np.float32([(E[i] - edge(cloth, y)) * sg for i, y in enumerate(wy)])
                    ok = (d <= Wc["cap"]) & (np.float32(wy) >= sh[1] + Wc["fromDy"])
                    last = 0.0
                    for i in range(len(wy) - 1, -1, -1):
                        if ok[i]: last = max(0.0, float(d[i]))
                        d[i] = last
                    if not ok.any(): d[:] = 0
                    r0, r1 = sh[1] + Wc["ramp"][0], sh[1] + Wc["ramp"][1]
                    uu = np.clip((np.float32(wy) - r0) / (r1 - r0), 0, 1)
                    webs.setdefault(s, {"y": wy, "edge": [int(v) for v in E], "keys": []})["keys"].append((best, ndi.gaussian_filter1d(d, 1.0, mode="nearest") * (uu * uu * (3 - 2 * uu))))
                if s not in webs:
                    wy = list(range(int(sh[1]) + C["web"]["ramp"][0], C["web"]["maxY"] + 1, 20))

                    def edge0(y):
                        row = tor0[y - VIEW[1]]; x = MID - VIEW[0]
                        while 0 < x < VIEW[2] - 1 and row[x - sg]: x -= sg
                        return x + VIEW[0]
                    webs[s] = {"y": wy, "edge": [int(edge0(y)) for y in wy], "keys": []}
                out[s] = (ts, lo0, hi0, hem0, sorted(keys, key=lambda k: k[0]), sh, u0)
        out["web"] = webs
        return out
    out = asyncio.run(run())
    webs = out.pop("web")

    def fill(v):
        v = v.copy(); ok = ~np.isnan(v)
        if not ok.any(): return np.zeros_like(v)
        v[~ok] = np.interp(np.where(~ok)[0], np.where(ok)[0], v[ok])
        return v
    src = next((s for s in SIDES if out[s][4]), None)
    res = {}
    for s in SIDES:
        ts, lo0, hi0, hem0, keys, sh, u0 = out[s]
        tr = np.linspace(0, hem0, N)                                           # 下ろした姿の袖に沿った位置(0 = 肩、1 = 裾)
        r_lo, r_hi = np.interp(tr, ts, fill(lo0)), np.interp(tr, ts, fill(hi0))
        ks = []
        for ang, lo, hi, hem, f in keys:
            ln = hem / hem0
            tq = np.minimum(tr * ln, hem * 0.88)                                # 裾の端 12% は、手前の値(端は測りがばらつく → 裾がとがって開く)
            ks.append({"angle": float(ang), "len": round(float(ln), 3), "lo": np.interp(tq, ts, fill(lo)), "hi": np.interp(tq, ts, fill(hi)), "ref": f})
        res[s] = (tr, r_lo, r_hi, ks, sh, u0, hem0)
    for s in SIDES:
        tr, r_lo, r_hi, ks, sh, u0, hem0 = res[s]
        if not ks and src:
            _, q_lo, q_hi, qk, *_ = res[src]
            ks = [{"angle": k["angle"], "len": k["len"], "lo": r_lo + (k["lo"] - q_lo), "hi": r_hi + (k["hi"] - q_hi), "ref": k["ref"] + "(反対側から写した)"} for k in qk]
        sm = lambda v: [round(float(x), 1) for x in ndi.gaussian_filter1d(ndi.median_filter(np.asarray(v, float), 3, mode="nearest"), 1.2, mode="nearest")]
        rig["arms"][s]["shape"] = {"axis": [round(float(sh[0] + u0[0] * hem0), 1), round(float(sh[1] + u0[1] * hem0), 1)], "t": [round(float(i / (N - 1)), 4) for i in range(N)],
                                   "rest": {"lo": sm(r_lo), "hi": sm(r_hi)},
                                   "keys": [{"angle": k["angle"], "len": k["len"], "lo": sm(k["lo"]), "hi": sm(k["hi"]), "ref": k["ref"]} for k in ks]}
        wk = sorted(webs[s]["keys"], key=lambda k: k[0]) or (sorted(webs[src]["keys"], key=lambda k: k[0]) if src else [])
        rig["arms"][s]["web"] = {"y": webs[s]["y"], "edge": webs[s]["edge"], "width": C["web"]["width"],
                                 "keys": [{"angle": float(ang), "d": [round(float(v), 1) for v in d]} for ang, d in wk]}
        rig["layers"]["topwear"]["armWeb"] = True
        print(f"脇の布 {s}: " + " / ".join(f"{ang:.0f}° 外へ 最大 {d.max():.0f}px" for ang, d in wk))
        print(f"袖の形 {s}: 下ろした姿の袖の長さ {hem0:.0f}px・幅(真ん中){r_hi[N // 2] - r_lo[N // 2]:.0f}px")
        for k in ks: print(f"   {k['angle']:.0f}°: 長さ × {k['len']:.2f}・幅(真ん中){k['hi'][N // 2] - k['lo'][N // 2]:.0f}px  {k['ref']}")
    rig["_armShapeDoc"] = ("arms.<側>.shape = 袖の形と長さ(F39。道具 tools/kf_arm2.py shape が、肩を上げた見本から測って書く。手で直さない)。axis = 下ろした姿の袖の先(裾)の軸の上の点、"
                           "arms.<側>.web = 脇の布(腕を上げると、胴の横の線が外へ引かれる量。見本から行ごとに測る)。t = 軸に沿った位置(0 = 肩・1 = 裾)、rest / keys[].lo・hi = その位置での 内側の縁・外側の縁(軸からの px。外側が +)、keys[].len = 袖の長さの比、keys[].angle = 見本の肩の角度")
    (MODEL / "rig.json").write_text(json.dumps(rig, ensure_ascii=False, indent=1) + "\n")


def refs(a):
    """見本ごとに、リグの姿(肩・肘・手首・前腕の縮み・上腕の縮み)を探して、体の形(服 + 腕 + 手)がいちばん重なる姿で比べる"""
    C = cfg(); rig = json.loads((MODEL / "rig.json").read_text())
    YY, XX = np.mgrid[0:VIEW[3], 0:VIEW[2]]
    MX, MY = XX + VIEW[0], YY + VIEW[1]
    only = set(a.only or [])

    async def run():
        rows, sheets = [], []
        async with kf_cdp.Page() as pg:
            await pg.puppet("now", None)

            async def cover(P, names):
                await pg.pose("now", P, pre=K.only_js(names))
                c = np.asarray(await pg.shot_view("now", VIEW))[..., 3] >= 128
                await pg.ev(K.RESTORE_JS); return c
            for R in C.get("refs", []):
                if only and R["joint"] not in only and R["file"].split("/")[-1] not in only: continue
                s = R["side"]; Pn = "arm" + s.upper() + "_"
                rgb = warp_view(R["file"], C["reg"]["refs"][R["file"]])
                cloth, skin = body_masks(rgb)
                arm = arm_skin(skin, cloth, VIEW[0], s)
                side = ((MX < MID - 13) if s == "r" else (MX > MID + 13)) & (MY < C.get("refsMaxY", 1380))
                A = (cloth | arm) & side
                hv = R.get("hand", 0)
                hl = [f"hand_{'rest' if hv == 0 else 'open' if hv > 0 else 'peace'}-{s}"]
                names = BODY() + hl

                async def iou(Q):
                    B = (await cover(Q, names)) & side
                    return (A & B).sum() / max(1, (A | B).sum())
                base = {Pn + k: 0.0 for k in ("shoulder", "elbow", "wrist", "short", "lift")}; base[Pn + "hand"] = hv
                best, bv = dict(base), await iou(base)
                if R["joint"] == "shoulder":
                    grids = [{"shoulder": range(0, 181, 15)}, {"shoulder": "±10,5", "elbow": [0, 8, 16]}]
                elif R["joint"] == "elbow":
                    grids = [{"shoulder": [0, 12, 24], "elbow": range(30, 176, 15), "short": [0, .2, .4], "lift": [0, .2]}, {"shoulder": "±6,3", "elbow": "±8,4", "short": "±0.1", "lift": "±0.1", "wrist": [-20, -10, 0, 10, 20]}]
                else:
                    grids = [{"shoulder": [0, 10, 20, 30, 40], "elbow": [130, 145, 160, 175], "short": [0, .15, .3, .45], "lift": [0, .15, .3, .45]}, {"shoulder": "±6,3", "elbow": "±8,4", "short": "±0.08", "lift": "±0.08", "wrist": [-30, -20, -10, 0, 10, 20, 30]}]
                # 1 段目: 全部の組 / 2 段目: 1 つずつ細かく
                import itertools
                g0 = grids[0]; keys = list(g0)
                for combo in itertools.product(*[g0[k] for k in keys]):
                    Q = dict(base); Q.update({Pn + k: float(v) for k, v in zip(keys, combo)})
                    val = await iou(Q)
                    if val > bv + 1e-4: best, bv = Q, val
                for _ in range(2):
                    for k, spec in grids[1].items():
                        if isinstance(spec, str):
                            steps = [float(x) for x in spec[1:].split(",")]
                            vals = [best[Pn + k] + sgn * st for st in steps for sgn in (-1, 1)]
                        else: vals = spec
                        for v in vals:
                            lim = {"shoulder": (-30, 180), "elbow": (0, 175), "wrist": (-60, 60), "short": (0, .8), "lift": (0, .6)}[k]
                            Q = dict(best); Q[Pn + k] = float(min(lim[1], max(lim[0], v)))
                            val = await iou(Q)
                            if val > bv + 1e-4: best, bv = Q, val
                B = (await cover(best, names)) & side
                eA, eB = A ^ ndi.binary_erosion(A), B ^ ndi.binary_erosion(B)
                d = ndi.distance_transform_edt(~eB)[eA]
                gh = await cover(best, hl)
                # 見本の手の位置: 腕の肌のうち、服からいちばん遠い 15% の点の真ん中(= 手のあたり)。リグは手の層の真ん中
                dist = ndi.distance_transform_edt(~cloth) * arm
                tip = dist >= np.percentile(dist[arm], 85) if arm.any() else arm
                hc = (np.float32(ndi.center_of_mass(gh)[::-1]) - np.float32(ndi.center_of_mass(tip)[::-1])) if gh.any() and tip.any() else np.float32([np.nan, np.nan])
                rows.append((R, best, bv, float(d.mean()), float(np.percentile(d, 95)), int((A & ~ndi.binary_dilation(B, iterations=3)).sum()), int((B & ~ndi.binary_dilation(A, iterations=3)).sum()), hc))
                if a.out:
                    await pg.pose("now", best)
                    im = np.asarray((await pg.shot_view("now", VIEW, bg=(1, 1, 1, 1))).convert("RGB"), np.float32).copy()
                    full = cloth | arm
                    im[ndi.binary_dilation(full ^ ndi.binary_erosion(full), iterations=1) & side] = (255, 0, 0)
                    x0, x1 = (300, 1500) if s == "r" else (VIEW[2] - 1500 + 40, VIEW[2] - 300 + 40)
                    sheets.append(np.hstack([rgb[300:1900, x0:x1], im[300:1900, x0:x1]]))
        return rows, sheets
    rows, sheets = asyncio.run(run())
    print("| 見本 | いちばん合う姿 | 体の形の重なり(IoU) | 見本の輪郭 → リグ 平均 / 95% px | 足りない px² | 余る px² | 手の位置のずれ(横, 縦)px |")
    print("|---|---|---|---|---|---|---|")
    for R, Q, v, dm, d95, miss, extra, hc in rows:
        Pn = "arm" + R["side"].upper() + "_"
        print(f"| {R['file'].split('/')[-1]} | 肩 {Q[Pn+'shoulder']:.0f}°・肘 {Q[Pn+'elbow']:.0f}°・手首 {Q[Pn+'wrist']:.0f}°・前腕の縮み {Q[Pn+'short']:.2f}・上腕の縮み {Q[Pn+'lift']:.2f} | {v:.3f} | {dm:.1f} / {d95:.1f} | {miss} | {extra} | ({hc[0]:+.0f}, {hc[1]:+.0f}) |")
    if a.out and sheets:
        hs = [Image.fromarray(np.uint8(x)).resize((x.shape[1] // 2, x.shape[0] // 2), Image.LANCZOS) for x in sheets]
        cols = 2; rws = (len(hs) + 1) // 2
        o = Image.new("RGB", (hs[0].width * cols, hs[0].height * rws), "white")
        for i, h in enumerate(hs): o.paste(h, (h.width * (i % cols), h.height * (i // cols)))
        o.save(a.out)
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="ai4t")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("register")
    p = sub.add_parser("cut"); p.add_argument("--debug")
    p = sub.add_parser("fidelity"); p.add_argument("--out")
    p = sub.add_parser("refs"); p.add_argument("--out"); p.add_argument("--only", nargs="+")
    sub.add_parser("shape")
    a = ap.parse_args()
    setup(a.model)
    sys.exit({"register": register, "cut": cut, "fidelity": fidelity, "refs": refs, "shape": shape}[a.cmd](a) or 0)


if __name__ == "__main__":
    main()
