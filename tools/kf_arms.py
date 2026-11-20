#!/usr/bin/env python3
"""腕と手の道具(F39。じゅん「よし、次は手に挑戦してみるか!」)。

腕は 上腕・前腕・手 の 3 つの固い部品を 肩 → 肘 → 手首 で回す(runtime/arms.js)。この道具は部品の絵を作り、できた腕を点検する。
切り方と関節の位置は models/ai4/arms.src.json に書く(キャラごとに絵から測る。左右は別々に測る = 下ろした姿を元の絵と同じにするため)。

  袖(見えている所)= 今のパーカーの絵(layers/topwear.pre_arms.png。最初の cut で topwear.png から写す)から、袖の付け根の線で切り出す
  袖口と下ろした手  = 今の絵を下へ描き足した絵(art.ext)から。今の絵とは blendY の間でなめらかにつなぐ
  開いた手・ピース  = 手の一覧(art.hands)から切り出し、前腕の向きに回して手首に置く(一覧は左手の手のひら。右手は左右反転)
  胴              = 今の絵から袖を抜いた物。袖の下に隠れる肩は、腕を抜いた胴の絵(art.torso)で埋める

  register: 生成した絵(art.torso / art.ext)を ai4 の画面の座標に写す行列を求めて arms.src.json の reg に書く(下ろした姿の絵と特徴点で合わせる)
  cut:      部品の絵を書く(layers/arm_*.png・hand_*.png・topwear.png)+ model.json にレイヤー・rig.json に arms(関節)と layers を足す
            --debug 絵.png で、切る線と関節を重ねた絵を出す
  rest --rev 版:  腕を下ろした姿が、腕を付ける前の版(BASE)と同じ絵か。つなぎ目の円と、描き足した所(腕の下の端)は外して測る。外れ = 終了コード 1
  seams --rev 版: 肩・肘をいろんな角度に回して、つなぎ目の円の中に透明な点(すき間)が無いか。外れ = 終了コード 1

使い方(ai_rig の中で): uv run -q --with websockets --with pillow --with numpy --with scipy --with opencv-python-headless python tools/kf_arms.py <サブコマンド>
"""
import argparse, json, shutil, sys
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage as ndi

ROOT = Path(__file__).resolve().parents[1]
MODEL = ROOT / "models/ai4"
SRC = MODEL / "arms.src.json"
BASE = "12a0287"          # 腕を付ける前の版(下ろした姿を比べる相手)
W, HX = 960, 1400         # 作業用のキャンバス(下は画面の外。袖口と手が入る高さ)
SIDES = ("r", "l")
HANDS = ("rest", "open", "peace")


def cfg_load():
    return json.loads(SRC.read_text())


def lum(a):
    return a[..., 0] * 0.299 + a[..., 1] * 0.587 + a[..., 2] * 0.114


def layer_canvas(name, file=None):
    """レイヤーの絵を作業用のキャンバスに置く(RGBA 0〜255 の float)"""
    m = json.loads((MODEL / "model.json").read_text())
    L = next(l for l in m["layers"] if l["name"] == name)
    im = np.asarray(Image.open(MODEL / (file or L["file"])).convert("RGBA"), np.float32)
    out = np.zeros((HX, W, 4), np.float32)
    out[L["y"]:L["y"] + im.shape[0], L["x"]:L["x"] + im.shape[1]] = im
    return out


def warp(path, M, shift=(0, 0)):
    import cv2
    src = cv2.imread(str(ROOT / path), cv2.IMREAD_UNCHANGED)
    M = np.float32(M).copy(); M[0, 2] += shift[0]; M[1, 2] += shift[1]
    s = float(np.hypot(M[0, 0], M[1, 0]))
    w = cv2.warpAffine(src, M, (W, HX), flags=cv2.INTER_AREA if s < 0.8 else cv2.INTER_LANCZOS4, borderValue=(255, 255, 255, 0))
    return np.float32(w[..., [2, 1, 0] + ([3] if w.shape[2] == 4 else [])])


def poly_x(poly, ys):
    """折れ線(y が増える順)の、行 ys での x。範囲の外は NaN"""
    p = np.float32(poly)
    x = np.interp(ys, p[:, 1], p[:, 0])
    x[(ys < p[0, 1]) | (ys > p[-1, 1])] = np.nan
    return x


def snap_line(L, poly, reach=7):
    """折れ線を、絵の暗い線(袖の付け根の線)に寄せる: 行ごとに ±reach の中でいちばん暗い所。線が見えない行は折れ線のまま"""
    Ls = ndi.gaussian_filter(L, 1.0)
    y0, y1 = int(np.ceil(poly[0][1])), int(np.floor(poly[-1][1]))
    ys = np.arange(y0, min(y1, L.shape[0] - 1) + 1)
    x0 = poly_x(poly, ys.astype(np.float32))
    xs = x0.copy()
    for i, y in enumerate(ys):
        c = int(round(x0[i])); a, b = max(0, c - reach), min(W, c + reach + 1)
        seg = Ls[y, a:b]
        if seg.size and seg.min() < np.median(seg) - 5:
            xs[i] = a + int(seg.argmin())
    xs = ndi.gaussian_filter1d(ndi.median_filter(xs, 9, mode="nearest"), 3, mode="nearest")
    return ys, xs


def side_mask(ys, xs, side, off):
    """切る線の外側(腕の側)。右腕(画面の左)は線より左、左腕は線より右。off だけ腕の側へ寄せる(線そのものは胴に残す)。濃さ 0〜1(縁 1.5px のぼかし)"""
    m = np.zeros((HX, W), np.float32)
    X = np.arange(W, dtype=np.float32)
    for y, x in zip(ys, xs):
        d = (x - off - X) if side == "r" else (X - x - off)
        m[y] = np.clip(d / 1.5 + 0.5, 0, 1)
    return m


def is_hair(rgb):
    """髪の色(黄色: 緑が青よりずっと強い)。手の線(桃色〜茶: 緑と青がほぼ同じ)とは分ける"""
    return ((rgb[..., 1] - rgb[..., 2]) > 0.2 * rgb[..., 0]) & ((rgb.max(-1) - rgb.min(-1)) > 45)


def matte(rgb, core):
    """はっきり中の点(core)から、縁の 2px の濃さを白い地との明るさの比で決める。色はいちばん近い中の点の色(白や髪の色を混ぜない)"""
    L = lum(rgb)
    idx = ndi.distance_transform_edt(~core, return_distances=False, return_indices=True)
    near = rgb[idx[0], idx[1]]
    ring = ndi.binary_dilation(core, iterations=2) & ~core
    a = np.clip((255 - L) / np.maximum(255 - lum(near), 30), 0, 1)
    a[is_hair(rgb)] = 0                # 髪の色は縁にしない
    alpha = np.where(core, 1.0, np.where(ring, a, 0.0)).astype(np.float32)
    col = np.where(core[..., None], rgb, near)
    return np.dstack([col, alpha * 255])


def keep_cc(mask, seed):
    lab, n = ndi.label(mask)
    ids = np.unique(lab[seed & mask]); ids = ids[ids > 0]
    return np.isin(lab, ids) if len(ids) else np.zeros_like(mask)


def over(dst, src):
    """dst の上に src を重ねる(どちらも RGBA 0〜255・アルファは掛けていない)"""
    sa, da = src[..., 3:4] / 255, dst[..., 3:4] / 255
    oa = sa + da * (1 - sa)
    col = (src[..., :3] * sa + dst[..., :3] * da * (1 - sa)) / np.maximum(oa, 1e-6)
    return np.dstack([col, oa[..., 0] * 255])


def crop_save(rgba, file, pad=2):
    a = rgba[..., 3] > 0.5
    ys, xs = np.where(a)
    x0, x1, y0, y1 = max(0, xs.min() - pad), min(W, xs.max() + 1 + pad), max(0, ys.min() - pad), min(HX, ys.max() + 1 + pad)
    Image.fromarray(np.uint8(np.clip(rgba[y0:y1, x0:x1], 0, 255).round()), "RGBA").save(MODEL / file)
    return {"file": file, "x": int(x0), "y": int(y0), "w": int(x1 - x0), "h": int(y1 - y0)}


# ---------------------------------------------------------------- register
def register(a):
    import asyncio, cv2
    sys.path.insert(0, str(ROOT / "tools"))
    from kf_cdp import Page

    async def shot():
        async with Page() as pg:
            await pg.puppet("b", BASE); await pg.pose("b", {})
            return await pg.shot("b")
    rest = cv2.cvtColor(np.asarray(asyncio.run(shot()).convert("RGB")), cv2.COLOR_RGB2BGR)
    C = cfg_load(); C.setdefault("reg", {})
    sift = cv2.SIFT_create(8000)
    k2, d2 = sift.detectAndCompute(cv2.cvtColor(rest, cv2.COLOR_BGR2GRAY), None)
    for n in ("torso", "ext"):
        src = cv2.imread(str(ROOT / C["art"][n]))
        k1, d1 = sift.detectAndCompute(cv2.cvtColor(src, cv2.COLOR_BGR2GRAY), None)
        good = [p for p, q in cv2.BFMatcher().knnMatch(d1, d2, k=2) if p.distance < 0.75 * q.distance and k2[p.trainIdx].pt[1] > 430]
        p1 = np.float32([k1[g.queryIdx].pt for g in good]); p2 = np.float32([k2[g.trainIdx].pt for g in good])
        cv2.setRNGSeed(7)
        M, inl = cv2.estimateAffinePartial2D(p1, p2, method=cv2.RANSAC, ransacReprojThreshold=2.0)
        res = np.linalg.norm((p1 @ M[:, :2].T + M[:, 2]) - p2, axis=1)[inl.ravel() == 1]
        print(f"{n}: 合った点 {int(inl.sum())}/{len(good)} 倍率 {np.hypot(M[0,0], M[1,0]):.4f} ずれの中央値 {np.median(res):.2f}px")
        C["reg"][n] = [[round(float(v), 6) for v in r] for r in M]
    # 腕ごとの細かいずれ: 今の絵の袖(つなぐ所の少し上)を、写した絵の中で ±8px 探す
    ext = cv2.cvtColor(np.uint8(warp(C["art"]["ext"], C["reg"]["ext"])[..., :3]), cv2.COLOR_RGB2GRAY)
    cur = cv2.cvtColor(rest, cv2.COLOR_BGR2GRAY)
    C["reg"]["extShift"] = {}
    for s in SIDES:
        x0, y0, x1, y1 = C[s]["matchBox"]
        r = cv2.matchTemplate(ext[y0 - 8:y1 + 8, x0 - 8:x1 + 8], cur[y0:y1, x0:x1], cv2.TM_CCOEFF_NORMED)
        _, v, _, (mx, my) = cv2.minMaxLoc(r)
        C["reg"]["extShift"][s] = [8 - mx, 8 - my]   # 写した絵をこれだけ動かすと今の絵に重なる
        print(f"腕 {s}: ずれ ({8 - mx},{8 - my}) 合い {v:.3f}")
    SRC.write_text(json.dumps(C, ensure_ascii=False, indent=1) + "\n")


# ---------------------------------------------------------------- cut
def cut(a):
    C = cfg_load()
    pre = MODEL / "layers/topwear.pre_arms.png"
    if not pre.exists():
        shutil.copy(MODEL / "layers/topwear.png", pre)
    cur = layer_canvas("topwear", "layers/topwear.pre_arms.png")
    cur_a = cur[..., 3] / 255
    b0, b1 = C["blendY"]
    YY, XX = np.mgrid[0:HX, 0:W].astype(np.float32)
    wy = np.clip((YY - b0) / (b1 - b0), 0, 1)          # 0 = 今の絵、1 = 描き足した絵
    torso_gen = warp(C["art"]["torso"], C["reg"]["torso"])
    sheet = np.asarray(Image.open(ROOT / C["art"]["hands"]).convert("RGBA"), np.float32)
    layers, arm_bin, dbg = {}, np.zeros((HX, W), bool), []
    joints = {}
    for s in SIDES:
        S = C[s]
        ext = warp(C["art"]["ext"], C["reg"]["ext"], C["reg"]["extShift"][s])[..., :3]
        sh, el, wr = (np.float32(S[k]) for k in ("shoulder", "elbow", "wrist"))
        # --- 切る線: 今の絵の線に寄せた物 + 描き足した絵の線に寄せた物
        ys1, xs1 = snap_line(lum(cur[..., :3]) * cur_a + 255 * (1 - cur_a), S["seam"])
        ys2, xs2 = snap_line(lum(ext), S["seamExt"])
        k = ys2 > ys1[-1]
        ys, xs = np.concatenate([ys1, ys2[k]]), np.concatenate([xs1, xs2[k]])
        ys_full = np.arange(ys[0], HX); xs_full = np.concatenate([xs, np.full(len(ys_full) - len(xs), xs[-1])])
        side = side_mask(ys_full, xs_full, s, C["seamOff"])
        dbg.append((ys, xs))
        # --- 腕(袖)の絵: 上 = 今の絵、下 = 描き足した絵
        box = np.zeros((HX, W), bool); x0, y0, x1, y1 = S["armBox"]; box[y0:y1, x0:x1] = True
        mx, mn = ext.max(-1), ext.min(-1)
        cloth = ((mx < 125) | ((ext[..., 2] > 140) & (ext[..., 0] < 140) & (ext[..., 2] - ext[..., 0] > 60))) & box & (side > 0.5) & (YY >= b0 - 4)
        cur_arm = (cur_a > 0.5) & (side > 0.5)
        cloth = ndi.binary_fill_holes(keep_cc(ndi.binary_opening(cloth, iterations=1), cur_arm & (YY >= b0 - 4) & (YY <= b1)))
        ext_arm = matte(ext, cloth)
        ext_arm[..., 3] *= side
        cur_part = cur.copy(); cur_part[..., 3] *= side
        arm = np.where((wy <= 0)[..., None], cur_part, np.where((wy >= 1)[..., None], ext_arm, 0))
        band = (wy > 0) & (wy < 1)
        ca, ea = cur_part[..., 3:4] * (1 - wy[..., None]), ext_arm[..., 3:4] * wy[..., None]
        mix = np.dstack([(cur_part[..., :3] * ca + ext_arm[..., :3] * ea) / np.maximum(ca + ea, 1e-6), (ca + ea)[..., 0]])
        arm = np.where(band[..., None], mix, arm)
        # --- 肩: 肩の点を通って腕の向きに直角な線より先 + 肩のまわりの円だけを腕にする(円より外の肩の上は胴に残す)。
        #     肘と同じ「円で重ねる」形。腕を回しても、付け根は円のまま = すき間も欠けも出ない。円の中は線の内側(胴の側)の点も腕に入れる
        us = (el - sh) / np.linalg.norm(el - sh)
        ts = (XX - sh[0]) * us[0] + (YY - sh[1]) * us[1]
        ds = np.hypot(XX - sh[0], YY - sh[1])
        rs = S["shoulderR"]
        far = float(ds[(np.abs(ts) < 1) & (arm[..., 3] > 127)].max())
        print(f"肩 {s}: 切る線の端まで {far:.0f}px / 円の半径 {rs}px" + ("" if far <= rs - 1 else "  ← 円が小さい(回すとすき間が開く)"))
        if far > rs - 1: sys.exit(1)
        # 円の中でも、フードの下の縁より上(切る線の最初の区間 = hoodY より上で、線の内側)は腕に入れない(フードのかけらが腕と一緒に回らないように)
        disc = cur.copy(); disc[..., 3] *= np.clip((rs - ds) / 1.5 + 0.5, 0, 1) * (YY < b0) * np.maximum(side, YY > S["hoodY"])
        arm[..., 3] *= np.clip(ts / 1.5 + 0.5, 0, 1)
        arm = np.where((disc[..., 3] > arm[..., 3])[..., None], disc, arm)
        arm_bin |= arm[..., 3] > 127
        # --- 上腕・前腕に分ける: 肘を通って腕の向きに直角な線 + 肘のまわりの円(重なり)
        u = (wr - sh) / np.linalg.norm(wr - sh)
        t = (XX - el[0]) * u[0] + (YY - el[1]) * u[1]
        d = np.hypot(XX - el[0], YY - el[1])
        r = S["elbowR"]
        far = float(d[(np.abs(t) < 1) & (arm[..., 3] > 127)].max())
        print(f"肘 {s}: 切る線の端まで {far:.0f}px / 円の半径 {r}px" + ("" if far <= r - 1 else "  ← 円が小さい(曲げるとすき間が開く)"))
        if far > r - 1: sys.exit(1)
        up, fo = arm.copy(), arm.copy()
        up[..., 3] *= np.clip(np.maximum(-t, r - d) / 1.5 + 0.5, 0, 1)
        fo[..., 3] *= np.clip(np.maximum(t, r - d) / 1.5 + 0.5, 0, 1)
        # 輪郭の半透明の点に残る明るい色(元の絵で髪や地と混ざった色)を、いちばん近い中の布の色にする。
        # 下ろした姿では髪の上なので目立たないが、腕を上げて黒い袖や胴に重なると、点々の明るい線に見える
        core = (arm[..., 3] > 250) & (lum(arm[..., :3]) < 110)
        idx = ndi.distance_transform_edt(~core, return_distances=False, return_indices=True)
        fringe = (arm[..., 3] > 0) & (arm[..., 3] <= 250) & (lum(arm[..., :3]) > 70) & (ndi.distance_transform_edt(~core) <= 3)
        for part in (up, fo):
            part[..., :3][fringe] = arm[..., :3][idx[0][fringe], idx[1][fringe]]
        layers[f"arm_upper-{s}"] = up; layers[f"arm_fore-{s}"] = fo
        # --- 下ろした手: 描き足した絵の肌(白でも髪でもない所)。袖口の中へ手首を延ばす
        hb = np.zeros((HX, W), bool); x0, y0, x1, y1 = S["handBox"]; hb[y0:y1, x0:x1] = True
        hair = is_hair(ext)
        white = (mn > 246)
        skin = hb & ~white & ~hair & ~cloth & (mx > 125)
        lab, n = ndi.label(ndi.binary_opening(skin, iterations=1))
        skin = ndi.binary_fill_holes(lab == (1 + int(np.argmax(ndi.sum(skin, lab, range(1, n + 1))))))
        hand = matte(ext, skin)
        top = int(np.where(skin.any(1))[0].min()) + 2
        slope = (el[0] - wr[0]) / (el[1] - wr[1])        # 上へ 1 行で横にどれだけ動くか(前腕の向き)
        for kk in range(1, S["stub"] + 1):
            row = np.roll(hand[top], int(round(-kk * slope)), axis=0)
            free = hand[top - kk, :, 3] < row[:, 3]
            hand[top - kk][free] = row[free]
        layers[f"hand_rest-{s}"] = hand
        rest_skin = np.median(ext[ndi.binary_erosion(skin, iterations=3) & (lum(ext) > 215)], axis=0)
        # --- 開いた手・ピース: 一覧のマスから切り出し、前腕の向き(肘 → 手首)に回して、付け根を手首に置く
        import cv2
        dv = (wr - el) / np.linalg.norm(wr - el)
        for hname in ("open", "peace"):
            cx0, cy0, cx1, cy1 = C["hands"][hname]["cell"]
            cell = sheet[cy0:cy1, cx0:cx1].copy()
            lab, n = ndi.label(cell[..., 3] > 128)
            big = lab == (1 + int(np.argmax(ndi.sum(cell[..., 3] > 128, lab, range(1, n + 1)))))
            cell[..., 3] *= ndi.binary_dilation(big, iterations=2)
            yy, xx = np.where(big)
            if s == "r":                                   # 一覧は左手の手のひら。右手は左右反転
                cell = cell[:, ::-1].copy(); xx = cell.shape[1] - 1 - xx
            base_y = yy.max(); bx = xx[yy >= base_y - 3]; base = np.float32([(bx.min() + bx.max()) / 2, base_y])
            sc = C["hands"]["height"] / (yy.max() - yy.min() + 1)
            skin_s = np.median(cell[..., :3][big & (lum(cell[..., :3]) > 215)], axis=0)
            cell[..., :3] = np.clip(cell[..., :3] * (rest_skin / skin_s), 0, 255)   # 肌の色を下ろした手に合わせる
            if C["hands"].get("lineGrow"):                                          # 線を太らせる(縮めると線が体の線より細くなるので)
                g = C["hands"]["lineGrow"]
                cell[..., :3] = ndi.minimum_filter(cell[..., :3], size=(g, g, 1))
            R = np.float32([[-dv[1], -dv[0]], [dv[0], -dv[1]]]) * sc
            M = np.hstack([R, (wr - R @ base)[:, None]])
            pm = cell.copy(); pm[..., :3] *= pm[..., 3:4] / 255     # アルファを掛けてから写す(縁に地の色を混ぜない)
            w = cv2.warpAffine(pm, M, (W, HX), flags=cv2.INTER_AREA, borderValue=(0, 0, 0, 0))
            w[..., :3] = w[..., :3] / np.maximum(w[..., 3:4] / 255, 1e-6)
            layers[f"hand_{hname}-{s}"] = w
        joints[s] = {"shoulder": S["shoulder"], "elbow": S["elbow"], "wrist": S["wrist"], "elbowR": r, "shoulderR": S["shoulderR"]}

    # --- 胴: 今の絵から袖を抜く。切る線の近く 3px は残す(下ろした姿で袖の縁のぼかしの下が今の絵のままになる)
    non_arm = (cur_a > 0.5) & ~arm_bin
    keep = non_arm | (ndi.binary_dilation(non_arm, iterations=3) & (cur_a > 0))
    torso = cur.copy(); torso[..., 3] *= keep
    # 袖の下に隠れる肩: 腕を抜いた胴の絵の黒い布。今の絵の輪郭より 4px 内側だけ(下ろした姿の輪郭から透けない)
    g = torso_gen[..., :3]
    gdark = ndi.binary_opening(g.max(-1) < 125, iterations=2)
    seed = np.zeros((HX, W), bool); seed[690:710, 470:490] = True
    cap = keep_cc(gdark, seed) & arm_bin & ndi.binary_erosion(cur_a > 0.5, iterations=4) & ~keep & (YY < 960)
    capimg = np.dstack([g, ndi.gaussian_filter(cap.astype(np.float32), 0.7) * 255])
    capimg[..., 3] *= ndi.binary_dilation(cap, iterations=1)
    torso = over(capimg, torso)

    # --- 書く
    m = json.loads((MODEL / "model.json").read_text())
    tw = next(l for l in m["layers"] if l["name"] == "topwear")
    Image.fromarray(np.uint8(np.clip(torso[tw["y"]:tw["y"] + tw["h"], tw["x"]:tw["x"] + tw["w"]], 0, 255).round()), "RGBA").save(MODEL / tw["file"])
    m["layers"] = [l for l in m["layers"] if not l["name"].startswith(("arm_", "hand_"))]
    order = [f"arm_upper-{s}" for s in SIDES] + [f"hand_{h}-{s}" for s in SIDES for h in HANDS] + [f"arm_fore-{s}" for s in SIDES]
    at = next(i for i, l in enumerate(m["layers"]) if l["name"] == C["after"]) + 1
    new = []
    for n in order:
        e = crop_save(layers[n], "layers/" + n.replace("-", "_") + ".png")
        new.append({"name": n, **e, "visible": True, "opacity": 1.0})
        print(f"{n}: {e['x']},{e['y']} {e['w']}x{e['h']}")
    m["layers"][at:at] = new
    (MODEL / "model.json").write_text(json.dumps(m, ensure_ascii=False, indent=1) + "\n")
    rig = json.loads((MODEL / "rig.json").read_text())
    rig["arms"] = joints
    rig["_armsDoc"] = ("腕の関節(下ろした姿の位置。絵から測った。元は arms.src.json、道具 kf_arms.py cut が書く)。shoulder/elbow/wrist = 回す中心、"
                       "elbowR/shoulderR = つなぎ目の重なりの半径(点検 kf_arms.py seams が見る円)。"
                       "重ね順: 上腕 → 手 → 前腕(袖口が手首を隠す)。全部 胴の上・紐の上(下ろした姿は今の絵と同じ)")
    for n in order:
        seg = "hand" if n.startswith("hand_") else n.split("-")[0].split("_")[1]
        arm = {"side": n[-1], "seg": seg}
        if seg == "hand": arm["hand"] = n.split("-")[0].split("_")[1]
        rig["layers"][n] = {"role": "body", "arm": arm}
    (MODEL / "rig.json").write_text(json.dumps(rig, ensure_ascii=False, indent=1) + "\n")
    if a.debug:
        from PIL import ImageDraw
        bg = np.zeros((HX, W, 4), np.float32); bg[..., :3] = (255, 0, 255); bg[..., 3] = 255
        o = over(bg, torso)
        for n in order:
            if "hand_open" in n or "hand_peace" in n: continue
            o = over(o, layers[n])
        im = Image.fromarray(np.uint8(o[..., :3])); d = ImageDraw.Draw(im)
        for ys, xs in dbg:
            d.line([(float(x), float(y)) for y, x in zip(ys, xs)], fill=(255, 255, 0), width=1)
        for s in SIDES:
            for k, c in (("shoulder", (255, 0, 0)), ("elbow", (0, 255, 0)), ("wrist", (255, 128, 0))):
                x, y = C[s][k]; d.ellipse([x - 4, y - 4, x + 4, y + 4], outline=c, width=2)
        im.save(a.debug)


# ---------------------------------------------------------------- 点検
def _page():
    sys.path.insert(0, str(ROOT / "tools"))
    from kf_cdp import Page
    return Page


def _rev(a):
    return None if a.rev == "work" else a.rev


def seam_discs(rig, shape, scale=1.0):
    YY, XX = np.mgrid[0:shape[0], 0:shape[1]]
    m = np.zeros(shape, bool)
    for s in SIDES:
        J = rig["arms"][s]
        for k, r in (("shoulder", J["shoulderR"]), ("elbow", J["elbowR"])):
            m |= np.hypot(XX / scale - J[k][0], YY / scale - J[k][1]) <= r
    return m


def rest(a):
    import asyncio
    Page = _page()

    async def run():
        async with Page() as pg:
            await pg.puppet("base", BASE); await pg.puppet("now", _rev(a))
            for k in ("base", "now"): await pg.pose(k, {})
            return await pg.shot("base"), await pg.shot("now")
    A, B = (np.asarray(x.convert("RGB"), np.float32) for x in asyncio.run(run()))
    d = np.abs(A - B).max(-1)
    rig = json.loads((MODEL / "rig.json").read_text())
    discs = seam_discs(rig, d.shape)
    # 描き足した所: 腕の下の端(blendY から下)。元の絵は 913 行より下が引き延ばしだったので、ここは絵が変わる(別に数える)
    arm = np.zeros(d.shape, bool)
    for s in SIDES:
        for n in (f"arm_upper-{s}", f"arm_fore-{s}"):
            arm |= layer_canvas(n)[:960, :, 3] > 0
    ext = ndi.binary_dilation(arm, iterations=2) & (np.mgrid[0:960, 0:960][0] >= cfg_load()["blendY"][0] - 2)
    main = d[~discs & ~ext]
    mean, p99, mx = main.mean(), np.percentile(main, 99), main.max()
    print(f"rest: 平均 {mean:.3f}  99% {p99:.1f}  最大 {mx:.0f}(つなぎ目の円と描き足した所の外)")
    print(f"      つなぎ目の円の中: 平均 {d[discs].mean():.3f} 最大 {d[discs].max():.0f} / 描き足した所: 平均 {d[ext].mean():.2f}")
    if a.out:
        Image.fromarray(np.uint8(np.hstack([A, B, np.repeat(np.clip(d * 8, 0, 255)[..., None], 3, -1)]))).save(a.out)
    return 0 if mean <= 1 and p99 <= 8 else 1


def seams(a):
    """つなぎ目のすき間: 関節の芯(下ろした姿で、関節の点から輪郭までの距離を半径にした円)が、どの角度でも埋まっているか。
    後ろ髪などに隠れて見逃さないよう、肘は 上腕 + 前腕 だけ、肩は 上腕 + 胴 だけを描いて数える。
    肘の中身は肘の角度だけ、肩の中身は肩の角度だけで決まる(親の回転は両方の部品を一緒に動かす)ので、関節ごとにその角度だけ回す"""
    import asyncio
    Page = _page()
    only = getattr(a, "only", None)
    body = ({}, {"breath": 1}, {"angleX": 1}, {"angleX": -1}, {"angleX": 1, "angleY": 1})

    async def run():
        bad, info = [], []
        async with Page() as pg:
            await pg.puppet("now", _rev(a))

            async def cover(P, names):
                pre = "for(const L of p.layers){if(L.meta.__v===undefined)L.meta.__v=L.meta.visible;L.meta.visible=L.meta.__v&&" + json.dumps(names) + ".includes(L.name)}"
                await pg.pose("now", P, pre=pre)
                return np.asarray(await pg.shot("now", bg=(0, 0, 0, 0)))[..., 3] >= 128

            async def pivot(s, key):
                return await pg.ev("(()=>{const p=window.__kfq.now,J=p.rig.arms[%s],c=p.byName['arm_upper-'+%s].cfg,S=p._frameState();"
                                   "return p._deformPoint(J.%s[0],J.%s[1],c,S,[0,0]).slice()})()" % (json.dumps(s), json.dumps(s), key, key))
            YY, XX = np.mgrid[0:960, 0:960]
            for s in SIDES:
                Pn = "arm" + s.upper() + "_"
                for key, par, rng, names in (("elbow", "elbow", range(0, 151, 10), [f"arm_upper-{s}", f"arm_fore-{s}"]),
                                             ("shoulder", "shoulder", range(-30, 151, 10), [f"arm_upper-{s}", "topwear"])):
                    use = only or names
                    c0 = await cover({}, names); p0 = await pivot(s, key)
                    rho = float(ndi.distance_transform_edt(c0)[int(round(p0[1])), int(round(p0[0]))]) - 1
                    info.append(f"{key}-{s} 芯の半径 {rho:.0f}px")
                    if rho < 12: bad.append((f"{key}-{s}: 関節が輪郭に近すぎる(芯 {rho:.0f}px)", 0)); continue
                    for B in body:
                        for ang in (rng if not B else (90,)):
                            P = {Pn + par: ang, **B}
                            c = await cover(P, use); pv = await pivot(s, key)
                            n = int((~c & (np.hypot(XX - pv[0], YY - pv[1]) <= rho * 0.95)).sum())
                            if n: bad.append((f"{key}-{s} {P}", n))
            await pg.ev("(()=>{for(const L of window.__kfq.now.layers)if(L.meta.__v!==undefined){L.meta.visible=L.meta.__v;delete L.meta.__v}return 1})()")
        return bad, info
    bad, info = asyncio.run(run())
    print("seams: " + " / ".join(info))
    print(f"seams: 透明 {sum(n for _, n in bad)}(外れ {len(bad)} 姿)")
    for P, n in bad[:12]: print("  ", P, n)
    return 1 if bad else 0


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("register")
    p = sub.add_parser("cut"); p.add_argument("--debug")
    p = sub.add_parser("rest"); p.add_argument("--rev", default="work"); p.add_argument("--out")
    p = sub.add_parser("seams"); p.add_argument("--rev", default="work")
    p.add_argument("--only", nargs="+", help="点検そのものの確かめ用: このレイヤーだけ描く(例: arm_fore-r だけ → すき間が出るはず)")
    a = ap.parse_args()
    sys.exit({"register": register, "cut": cut, "rest": rest, "seams": seams}[a.cmd](a) or 0)


if __name__ == "__main__":
    main()
