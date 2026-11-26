#!/usr/bin/env python3
"""腕と手の道具(F39。じゅん「よし、次は手に挑戦してみるか!」)。

腕は 上腕・前腕・手 の 3 つの固い部品を 肩 → 肘 → 手首 で回す(runtime/arms.js)。この道具は部品の絵を作り、できた腕を点検する。
切り方と関節の位置は models/<キャラ>/arms.src.json に書く(キャラごとに絵から測る。左右は別々に測る = 下ろした姿を元の絵と同じにするため)。

  袖(見えている所)= 今のパーカーの絵(layers/topwear.pre_arms.png。最初の cut で topwear.png から写す)から、袖の付け根の線で切り出す
  袖口と下ろした手  = 今の絵を下へ描き足した絵(art.ext)から。今の絵とは blendY の間でなめらかにつなぐ
  開いた手・ピース  = 手の一覧(art.hands)から切り出し、前腕の向きに回して手首に置く(一覧は左手の手のひら。右手は左右反転)
  胴              = 今の絵から袖を抜いた物。袖の下に隠れる肩は、腕を抜いた胴の絵(art.torso)で埋める

  register: 生成した絵(art.torso / art.ext)を ai4 の画面の座標に写す行列を求めて arms.src.json の reg に書く(下ろした姿の絵と特徴点で合わせる)
  cut:      部品の絵を書く(layers/arm_*.png・hand_*.png・topwear.png)+ model.json にレイヤー・rig.json に arms(関節)と layers を足す
            --debug 絵.png で、切る線と関節を重ねた絵を出す
  rest --rev 版:  腕を下ろした姿が、腕を付ける前の版(BASE)と同じ絵か。つなぎ目の円と、描き足した所(腕の下の端)は外して測る。外れ = 終了コード 1
  seams --rev 版 [--selftest]: 肩・肘をいろんな角度に回して、つなぎ目の太さ(2 つの部品がどれだけ太くつながっているか)と穴(布に囲まれた透明な点)を測る。外れ = 終了コード 1。
                 --selftest は片方の部品を消して、外れが出ることを確かめる
  shape: 袖の形(肩の角度ごとの 下の縁・上の縁)を見本から測って rig.json の arms.<側>.shape に書く
  bend: 肘を曲げた見本から、肘の角度ごとの 前腕の縮み・上腕の縮み を測って rig.json の arms.<側>.bend に書く
  refs --rev 版 [--out 絵]: 角度ごとの見本(arms.src.json の refs)と、同じ角度にした今の腕を比べる(服の輪郭の重なり・ずれ・足りない所・肩の線・手の位置)
  shapefine: 肩の下敷きの角を埋め(layers/arm_upper_*.png)、下ろした袖の細かい縁を測って rig.json の arms.<側>.shape.rest.fine に書く(F39 脇の段差。shape の後は自動で流れる)
  rim:       前腕の縁取りの絵(layers/arm_rim_*.png)だけを、今の前腕の絵から作り直す(縁を 4 倍の細かさで測る = 階段にならない)
  deform --rev 版 [--side r,l] [--no-acts] [--debug フォルダ]: 腕を曲げた時の絵の崩れ(脇の段・肩の上の縁の波・切れ込み・網の裏返り・縁取りの階段)を数字で。外れ = 終了コード 1
  frames --rev 版: 身振り(rig.json の gestures)を 1/60 秒きざみで進め、手が画面の左右・上の端から出ていないか(全部のコマ)・目と口に重なっていないか(0.1 秒ごと)。外れ = 終了コード 1

使い方(ai_rig の中で): uv run -q --with websockets --with pillow --with numpy --with scipy --with opencv-python-headless python tools/kf_arms.py <サブコマンド>
"""
import argparse, json, shutil, sys
from pathlib import Path
import kf_model

import numpy as np
from PIL import Image
from scipy import ndimage as ndi

ROOT = Path(__file__).resolve().parents[1]
MODEL = kf_model.DIR
SRC = MODEL / "arms.src.json"
BASE = "12a0287"          # 腕を付ける前の版(下ろした姿を比べる相手)
CANVAS = json.loads((MODEL / "model.json").read_text())["canvas"]     # 絵の大きさ(あいは 960 × 960)
W, HX = CANVAS["w"], 1400         # 作業用のキャンバス(下は画面の外。袖口と手が入る高さ)
SIDES = ("r", "l")
HANDS = ("rest", "open", "peace")


# rig.json / arms.src.json の説明の欄に足す文(cut・shape が説明を書き直す時にも付ける)
ARMS_DOC_RIGID = (" / blend.rigid { from: [a0, a1](度), side: px }・layers の arm.rigid = 'upper' | 'fore'(2026-11-26 じゅん「基本角があったらおかしいからね」): 肘の折れる側(前腕が倒れていく側)は、"
                  "肘を a0 → a1 度曲げる間に、1 枚の布から「固く重ねる」へ移る = 上腕側の絵は回さず、前腕側の絵は全部回して、前腕を上腕の上に重ねる(模様は前腕の縁の下へ入る)。"
                  "1 枚の布のまま深く曲げると、折れる側の網が折り重なって、模様がしずく形にちぎれる・輪になる(点検 kf_deform.py の 2 裏返り・3 模様の溶け・10 模様の折り重なり)。"
                  "伸びる側(肘の外)と、a0 までの浅い角度は 1 枚の布のまま(継ぎ目が無い・肘の外は丸い)。side = 折れる側 / 伸びる側 を、前腕の軸の前後この px でなめらかに移す。tuck(px)= 深くたたんだ時(a1 → 150 度)、上腕側の絵の折れる側の縁を、肘に近い側だけ(上腕のまん中より先)この px だけ軸の方へ寄せる(前腕の縁の外へ、上腕側の袖の縁と模様がのぞかない。上腕のまん中の太さは変えない)。"
                  "blend.fan.warped = 扇の向きを、袖の形(shape)をかけた後の位置で測る(かける前の位置で測ると、肩の点のそばで網が折り重なって、肩 45 度から先で模様の端が斜めに断たれる)")
ARMS_DOC_FAN = (" / blend.fan { full: [内, 外](度), rise: 度, neg }(F39 脇の段差・肩の上のギザギザ。2026-11-24): 肩で回る量を「肩の点から見た向き」で決める(無ければ前の式 = 腕の軸に沿った位置 ± blend.shoulder)。"
                "向き = 腕の軸(肩 → 肘)から測った角度(体の外側が +)。full の間は全部回る(固い腕)。full[0] から内側(脇・胴の中)へ rise 度で 0 まで下がる(扇のように伸びる)。"
                "full[1] から外側(肩の上 → 首 → 胴の中)は残りの向き全部でまっすぐ 0 まで下がる(縮む側。幅はいつも回す角度の 1.15 倍以上に取るので網が裏返らない)。"
                "full[0] は、下敷きの円の下の端(脇の下の線を作る所)が全部回る向きまで広げる。rise の範囲は、肩の点の真横より下(下敷きが半径 96px の円だけの所)に収める"
                "(真横より上の付け根の下敷きは半径が 156px まであり、ここへ入ると扇に引かれて脇の下へ出てくる)。full[1] は、袖の上の線が肩の点を越えてフードの下へ入る所まで。"
                "腕を内へ回す時(角度が −。顔の前へ手を持っていく仕草)は neg { full, rise }(無ければ full [-20, 60]・rise 90): 肩の点より上(付け根)は回さない(回すとフードの下から肩の外へ黒いかたまりが出る)")
SHAPE_DOC_ARMPIT = (" / 2026-11-26 じゅん「胸の横らへんが膨らむけどわざと?」「手を上にあげると膨らむの」→(袖を細い筒にした版を見て)「まだ前の方がいいかも 腕が細くなりすぎ 胸の横を少し膨らませなければいいだけやん」: "
                    "腕の太さは見本どおり(袖の形はそのまま)。直すのは胸の横だけ = web.gain 0(胴の横の線を外へ出さない。見本どおりだと 100px 外へ出て、胸の横が丸く膨らむ)。"
                    "胴の横の線を出さないと、袖の下のたるみが付け根でひれのように胴の外へ残るので、arms.<側>.armpit { anchor [dx, dy], aw, lo, round, margin, from } で付け根の側だけを線へ詰める: "
                    "袖の下の線の上の点 A(肩から aw px 先。lo = 'shape' なら、その角度の袖の形の下の縁の上 = aw から先の腕の太さは変えない。数なら軸から lo px)と、胴の横の点 T(肩の点 + anchor)を結ぶ線より外へ出た袖の絵"
                    "(腕と一緒に回った付け根の下敷き・袖の下の布)を、線に直角な向きに線の上まで詰める(from 度で 0 → 全部)。A の角は round px で丸める。margin = 肩の点を線の内側に保つ px。"
                    "T は、下敷きの絵が届く所(肩の点から 70px ほど下まで)に置く(それより下だと、線の端で絵が切れて角になる)。"
                    "shape.hiFloor { px, from, t } = 高く上げた時(from 度)、付け根(t)の上の縁を下ろした形より px 外に保つ(胴の横の線を出さないと、160 度から先で胴の絵の袖ぐりの切り欠きに穴があく)。"
                    "shape.gainLo / gainHi / gainT = 見本の縁をどれだけ効かせるか(ai4 は使わない = 見本どおり。細くすると「腕が細くなりすぎ」)。web.gain(0〜1)= 胴の横の線を外へ出す量")
SHAPE_DOC_EDGEALL = (" / shape.edgeAll: true(2026-11-26 じゅん「もっと上まで手を上げてテストしないと」)= 前腕と袖口の側(33px おきの縁を使う所)でも、縁の外 edge px までは縁の内側と同じ傾きで延ばす。"
                     "33px おきの縁は本当の袖の縁から数 px ずれるので、縁で式を切り替えると袖の絵の中で傾きが折れて、網の升ごとに輪郭が歯のように波打つ(肩 115 度から先で、袖の胴側の縁がギザギザ。点検 kf_deform.py の 9 輪郭の波)")
SHAPE_DOC_FINE = (" / shape.rest.fine { fade, t0, dt, lo, hi }(道具 kf_arms.py shapefine が書く。手で直さない)= 下ろした袖の縁を 4px おきに測った物(t0 から dt おき。t0 は肩の点より付け根側)。"
                  "付け根から fade [始め, 終わり](t)まで、rest.lo / hi の代わりに使う(その先 = 前腕と袖口は 33px おきの縁のまま)。shape.edge(px)= 縁から外へこの px までは縁の内側と同じ傾きで延ばす"
                  "(縁のすぐ外で式が変わると、網の升ごとに輪郭が波打つ)。fade.root は [-0.12, -0.04](前は [-0.2, -0.11]。袖の上の線を肩の点の 27px 先まで保ち、そこからフードの下へ下げる。"
                  "長く保つと、肩の上に黒いかたまりが出る)")
SRC_DOC_FAN = "。blend.fan = 肩で回る量を向きで決める扇(意味は rig.json の _armsDoc)。shape.edge = 縁の外へ同じ傾きで延ばす px(rig.json の _armShapeDoc)"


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


def matte(rgb, core, local_bg=False):
    """はっきり中の点(core)から、縁の 2px の濃さを決める。色はいちばん近い中の点の色(白や髪の色を混ぜない)。
    濃さ = 白い地との明るさの比。local_bg = True の時は、その場所の本当のまわりの色(縁から 3px より外の、いちばん近い画素の色)との比で決める:
      濃さ = (その画素の色 − まわりの色)が、(中の色 − まわりの色)の向きにどれだけ進んでいるか
    袖の横が髪の時、白との比で決めると、髪の画素が「うすい袖」として余分に付き、濃さもがたがたになる(黒い袖の縁に、髪の色の 1px の点々が並んで見えた。F45)。
    まわりの色が中の色とほとんど同じ所(袖のとなりが胴の黒い布など)は、白との比のまま"""
    L = lum(rgb)
    idx = ndi.distance_transform_edt(~core, return_distances=False, return_indices=True)
    near = rgb[idx[0], idx[1]]
    ring = ndi.binary_dilation(core, iterations=2) & ~core
    a = np.clip((255 - L) / np.maximum(255 - lum(near), 30), 0, 1)
    if local_bg:
        out = ~ndi.binary_dilation(core, iterations=3)
        io = ndi.distance_transform_edt(~out, return_distances=False, return_indices=True)
        bgc = rgb[io[0], io[1]].astype(np.float32)
        fb = near.astype(np.float32) - bgc
        den = (fb * fb).sum(-1)
        a2 = np.clip(((rgb.astype(np.float32) - bgc) * fb).sum(-1) / np.maximum(den, 1.0), 0, 1)
        a = np.where(den > 3 * 40.0 ** 2, a2, a)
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


# ---------------------------------------------------------------- hand
def hand(a):
    """手の絵を 1 枚足す(cut を流し直さない。腕のほかの絵・設定は変えない)。あくびで口を隠す手(手の甲)など。
    絵は「左手・指が上・手首が下で切れている」1 枚(透過)。右手には左右反転して使う。下ろした姿の手首に、前腕の向きで置く(開いた手・ピースと同じ置き方)。
    --after のレイヤーのすぐ上に入れる(顔の前で使う手は、口のレイヤーの上)。rig.json の layers に arm { side, seg: hand, hand: 名前 } を書く"""
    import cv2
    C = cfg_load(); S = C[a.side]
    wr, el = np.float32(S["wrist"]), np.float32(S["elbow"])
    cell = np.asarray(Image.open(ROOT / a.art).convert("RGBA"), np.float32).copy()
    if a.cell: cell = cell[a.cell[1]:a.cell[3], a.cell[0]:a.cell[2]].copy()          # 何個か並んだ絵の中のマス [x0, y0, x1, y1]
    lab, n = ndi.label(cell[..., 3] > 128)
    big = lab == (1 + int(np.argmax(ndi.sum(cell[..., 3] > 128, lab, range(1, n + 1)))))
    cell[..., 3] *= ndi.binary_dilation(big, iterations=2)
    # 透明な所の色を、いちばん近い絵の色で埋める(透過の絵は外側が黒のことがあり、線を太らせる時に縁へ黒い点々が出る)
    ii = ndi.distance_transform_edt(cell[..., 3] < 200, return_distances=False, return_indices=True)
    cell[..., :3] = cell[..., :3][ii[0], ii[1]]
    yy, xx = np.where(big)
    if a.side == "r":
        cell = cell[:, ::-1].copy(); xx = cell.shape[1] - 1 - xx
    base_y = yy.max(); bx = xx[yy >= base_y - 3]; base = np.float32([(bx.min() + bx.max()) / 2, base_y])
    sc = (a.height or C["hands"]["height"]) / (yy.max() - yy.min() + 1)
    rest = layer_canvas(f"hand_rest-{a.side}")
    rm = (rest[..., 3] > 250) & (lum(rest[..., :3]) > 215)
    rest_skin = np.median(rest[..., :3][rm], axis=0)
    skin_s = np.median(cell[..., :3][big & (lum(cell[..., :3]) > 215)], axis=0)
    cell[..., :3] = np.clip(cell[..., :3] * (rest_skin / skin_s), 0, 255)
    if C["hands"].get("lineGrow"):
        g = C["hands"]["lineGrow"]; cell[..., :3] = ndi.minimum_filter(cell[..., :3], size=(g, g, 1))
    dv = (wr - el) / np.linalg.norm(wr - el)
    R = np.float32([[-dv[1], -dv[0]], [dv[0], -dv[1]]]) * sc
    M = np.hstack([R, (wr - R @ base)[:, None]])
    pm = cell.copy(); pm[..., :3] *= pm[..., 3:4] / 255
    w = cv2.warpAffine(pm, M, (W, HX), flags=cv2.INTER_AREA, borderValue=(0, 0, 0, 0))
    w[..., :3] = w[..., :3] / np.maximum(w[..., 3:4] / 255, 1e-6)
    name = f"hand_{a.name}-{a.side}"
    e = crop_save(w, "layers/" + name.replace("-", "_") + ".png")
    m = json.loads((MODEL / "model.json").read_text())
    m["layers"] = [l for l in m["layers"] if l["name"] != name]
    at = next(i for i, l in enumerate(m["layers"]) if l["name"] == a.after) + 1
    m["layers"][at:at] = [{"name": name, **e, "visible": True, "opacity": 1.0}]
    (MODEL / "model.json").write_text(json.dumps(m, ensure_ascii=False, indent=1) + "\n")
    rig = json.loads((MODEL / "rig.json").read_text())
    rig["layers"][name] = {"role": "body", "arm": {"side": a.side, "seg": "hand", "hand": a.name}}
    (MODEL / "rig.json").write_text(json.dumps(rig, ensure_ascii=False, indent=1) + "\n")
    print(f"{name}: {e['x']},{e['y']} {e['w']}x{e['h']}(model.json は {a.after} のすぐ上)")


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
    # 角度ごとの見本(refs): 動かした腕の側は合わないので、反対側と顔・胴(keepX より先)の点だけで合わせる
    C["reg"].setdefault("refs", {})
    for R in C.get("refs", []):
        src = cv2.imread(str(ROOT / R["file"]))
        k1, d1 = sift.detectAndCompute(cv2.cvtColor(src, cv2.COLOR_BGR2GRAY), None)
        kx = R.get("keepX", 360)
        ok = (lambda x: x > kx) if R["side"] == "r" else (lambda x: x < W - kx)
        good = [p for p, q in cv2.BFMatcher().knnMatch(d1, d2, k=2) if p.distance < 0.75 * q.distance and ok(k2[p.trainIdx].pt[0])]
        p1 = np.float32([k1[g.queryIdx].pt for g in good]); p2 = np.float32([k2[g.trainIdx].pt for g in good])
        cv2.setRNGSeed(7)
        M, inl = cv2.estimateAffinePartial2D(p1, p2, method=cv2.RANSAC, ransacReprojThreshold=2.0)
        res = np.linalg.norm((p1 @ M[:, :2].T + M[:, 2]) - p2, axis=1)[inl.ravel() == 1]
        print(f"見本 {R['file'].split('/')[-1]}: 合った点 {int(inl.sum())}/{len(good)} 倍率 {np.hypot(M[0,0], M[1,0]):.4f} 回り {np.degrees(np.arctan2(M[1,0], M[0,0])):.2f}° ずれの中央値 {np.median(res):.2f}px")
        C["reg"]["refs"][R["file"]] = [[round(float(v), 6) for v in r] for r in M]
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
def make_rim(fo, C, side=None):
    """前腕の縁取りの絵(暗い線 = 縁から 2px・そのすぐ内側の明るい帯 = 縁から 2〜rim.width px)を、前腕の絵 fo(RGBA 0〜255)から作る。
    縁は 4 倍の細かさで測ってから元の細かさへ平均で戻す(元の細かさのまま 0 / 1 の形で切ると、線の外の縁が 1px の階段になり、
    曲げた腕の縁がギザギザに見える。F39 じゅんの赤丸「袖口の左の縁がギザギザ」)"""
    Z = 4
    al = np.clip(ndi.zoom(fo[..., 3], Z, order=1), 0, 255)
    fa = al > 127
    dist = ndi.distance_transform_edt(fa) / Z
    RW = C["rim"]["width"]
    line = np.clip((2.6 - dist) / 1.2, 0, 1) * fa
    band = np.clip(1 - (dist - 2) / RW, 0, 1) * (dist >= 2) * fa
    down = lambda v: v.reshape(v.shape[0] // Z, Z, v.shape[1] // Z, Z).mean((1, 3))
    line, band, cov = down(line), down(band), down(fa.astype(np.float32))
    cloth_px = (fo[..., 3] > 127) & (fo[..., :3].max(-1) < 110)
    base_col = np.median(fo[..., :3][cloth_px], axis=0)
    band = band * (fo[..., :3].max(-1) < 125)       # 模様(水色)の上には帯を置かない
    rim = np.zeros(fo.shape, np.float32)
    lw = np.clip(line / np.maximum(cov, 1e-6), 0, 1)[..., None]          # 線の割合(縁の画素は、絵のある所だけで見る = 外の縁に明るい色が混ざらない)
    rim[..., :3] = base_col * C["rim"]["dark"] * lw + np.minimum(255, base_col * C["rim"]["light"]) * (1 - lw)
    rim[..., 3] = np.maximum(line * 0.9, band * C["rim"]["alpha"]) * 255
    # rim.cutFade [a0, a1](px。肘の点から手首へ向かう長さ): 肘の切り口のまわりには縁取りを描かない(a0 まで 0・a1 から全部)。
    # 切り口は上腕側の絵とつながる所で、布の縁ではない。ここに線を描くと、曲げた肘を横切るまっすぐな線と、切り口の端の角が見える(2026-11-26 じゅん「基本角があったらおかしいからね」)
    cf = C["rim"].get("cutFade")
    if cf and side:
        el, wr = np.float32(C[side]["elbow"]), np.float32(C[side]["wrist"]); f = (wr - el) / np.linalg.norm(wr - el)
        yy, xx = np.mgrid[0:fo.shape[0], 0:fo.shape[1]].astype(np.float32)
        t = np.clip(((xx - el[0]) * f[0] + (yy - el[1]) * f[1] - cf[0]) / (cf[1] - cf[0]), 0, 1)
        rim[..., 3] *= t * t * (3 - 2 * t)
    return rim


def rim(a):
    """前腕の縁取りの絵(layers/arm_rim_*.png)だけを、今の前腕の絵から作り直す(cut を流し直さない。絵の箱は model.json のまま)"""
    C = cfg_load(); mj = json.loads((MODEL / "model.json").read_text())
    for s in SIDES:
        L = next((l for l in mj["layers"] if l["name"] == f"arm_rim-{s}"), None)
        if not L:
            print(f"rim {s}: 縁取りの層が無い"); continue
        out = make_rim(layer_canvas(f"arm_fore-{s}"), C, s)[L["y"]:L["y"] + L["h"], L["x"]:L["x"] + L["w"]]
        old = np.asarray(Image.open(MODEL / L["file"]).convert("RGBA"), np.float32)
        d = np.abs(out - old)[..., 3]
        Image.fromarray(np.uint8(np.clip(out, 0, 255).round())).save(MODEL / L["file"])
        print(f"rim {s}: {L['file']} を書いた(濃さが 8 より大きく変わった画素 {int((d > 8).sum())} 個・最大 {d.max():.0f})")
    return 0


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
    arm_side = np.zeros((HX, W), bool)          # 切る線より腕の側(左右の腕の合わせ)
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
        ext_arm = matte(ext, cloth, local_bg=True)
        ext_arm[..., 3] *= side
        cur_part = cur.copy(); cur_part[..., 3] *= side
        arm = np.where((wy <= 0)[..., None], cur_part, np.where((wy >= 1)[..., None], ext_arm, 0))
        band = (wy > 0) & (wy < 1)
        ca, ea = cur_part[..., 3:4] * (1 - wy[..., None]), ext_arm[..., 3:4] * wy[..., None]
        mix = np.dstack([(cur_part[..., :3] * ca + ext_arm[..., :3] * ea) / np.maximum(ca + ea, 1e-6), (ca + ea)[..., 0]])
        arm = np.where(band[..., None], mix, arm)
        # --- 肩: 袖の付け根は、肩の点より blend + 12px 手前(付け根側)まで袖に入れる。そこは回らない所(動かす側の blend の外)なので、
        #     袖の端が胴と同じ絵のまま重なり、腕を回しても端が見えない。肩のまわりの円の中は、切る線の内側(胴の側)の点も袖に入れる(回る時にすき間を作らない)。
        #     円の中でも、フードの下の縁より上(hoodY より上で線の内側)は入れない(フードのかけらが腕と一緒に回らないように)
        us = (el - sh) / np.linalg.norm(el - sh)
        ts = (XX - sh[0]) * us[0] + (YY - sh[1]) * us[1]
        ds = np.hypot(XX - sh[0], YY - sh[1])
        rs = S["shoulderR"]
        arm[..., 3] *= np.clip((ts + S["blend"]["shoulder"] + 12) / 1.5 + 0.5, 0, 1)
        # 袖の付け根の下敷き: 肩の点のまわり(shoulderR + 15px)を、布の色 1 色で埋めて袖の絵の下に敷く。上腕側の袖は胴の後ろに描くので、
        # 下ろした姿では胴とフードに隠れて見えない(今の絵の輪郭の内側だけに置く)。腕を上げた時に、フードと袖の間から地が細く見えるのを防ぐ
        dark = (arm[..., 3] > 250) & (arm[..., :3].max(-1) < 110)
        col = np.median(arm[..., :3][dark], axis=0)
        # フードの側(肩の点より付け根側 = ほとんど回らない所)は広く(shoulderR + 100px): 袖の絵の透明な所が、回した時にフードの下から出てくると穴になる。
        # 肩の点より先(大きく回る所)は広げない(広げると、胴の下にあった下敷きが回って脇からとがって飛び出す)
        root = ((ds < rs + 40) | ((ds < rs + 100) & (ts < -5))) & ndi.binary_erosion(cur_a > 0.5, iterations=2) & (YY < b0)
        under = np.dstack([np.broadcast_to(col, (HX, W, 3)).copy(), ndi.gaussian_filter(root.astype(np.float32), 0.8) * 255])
        under[..., 3] *= ndi.binary_dilation(root, iterations=1)
        arm_bin |= arm[..., 3] > 127                                           # 胴から抜くのは袖の絵の所だけ(下敷きの所は胴に残す)
        arm_side |= side > 0.5
        arm = over(under, arm)
        # --- 袖は 1 枚のまま(上腕と前腕に分けない。動かす側が肩と肘のまわりでなめらかに曲げる = 継ぎ目が無い)
        # 輪郭の半透明の点に残る明るい色(元の絵で髪や地と混ざった色)を、いちばん近い中の布の色にする。
        # 下ろした姿では髪の上なので目立たないが、腕を上げて黒い袖や胴に重なると、点々の明るい線に見える
        core = (arm[..., 3] > 250) & (lum(arm[..., :3]) < 110)
        idx = ndi.distance_transform_edt(~core, return_distances=False, return_indices=True)
        fringe = (arm[..., 3] > 0) & (arm[..., 3] <= 250) & (lum(arm[..., :3]) > 70) & (ndi.distance_transform_edt(~core) <= 3)
        arm[..., :3][fringe] = arm[..., :3][idx[0][fringe], idx[1][fringe]]
        # 描く順のために、肘の線で 2 枚に分ける(上腕側 → 手 → 前腕側の順に描く。深く曲げた時、前腕が上腕の上に重なる)。
        # 動かす側は 2 枚とも同じ「1 枚の袖」の曲げ方(seg 'sleeve')なので、分け目はどの角度でもぴったり重なる = 継ぎ目にならない。
        # 上腕側は分け目の 10px 先まで絵を持ち、前腕側は分け目から 6px でぼかして入る(下に同じ絵があるので透けない)
        fx_, fy_ = wr - el; fl = float(np.hypot(fx_, fy_))
        se = ((XX - el[0]) * fx_ + (YY - el[1]) * fy_) / fl
        up, fo = arm.copy(), arm.copy()
        up[..., 3] *= np.clip((10 - se) / 1.5 + 0.5, 0, 1)
        fo[..., 3] *= np.clip(se / 6, 0, 1)
        layers[f"arm_upper-{s}"] = up; layers[f"arm_fore-{s}"] = fo
        # 前腕の縁取り(曲げた時だけ出す層): 前腕が上腕や胴に重なると、黒い袖どうしで境目が見えず、1 本の太い腕に見える。
        # 前腕の輪郭に沿って、暗い線(縁から 2px)と、そのすぐ内側の明るい帯(縁から 2〜rimW px。布の明るい側の色)を持つ層を作り、
        # 前腕のすぐ上に同じ曲げ方で重ねる。濃さは肘の角度で決める(下ろした姿では 0 = 今の絵のまま)
        rim = make_rim(fo, C, s)
        layers[f"arm_rim-{s}"] = rim
        r = S["elbowR"]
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
        joints[s] = {"shoulder": S["shoulder"], "elbow": S["elbow"], "wrist": S["wrist"], "elbowR": r, "shoulderR": S["shoulderR"], "blend": S["blend"]}
        if S.get("armpit"): joints[s]["armpit"] = S["armpit"]          # 脇の布をまっすぐ張る線(意味は rig.json の _armShapeDoc)

    # --- 胴: 今の絵から袖を抜く。切る線の近く 3px は残す(下ろした姿で袖の縁のぼかしの下が今の絵のままになる)
    non_arm = (cur_a > 0.5) & ~arm_bin
    # 描き足した絵から袖を取る行(b0 より下)では、袖の外の縁が今の絵と 1px ほどずれる。そのままだと、今の絵の袖の外の縁が、細い帯になって胴に残り、
    # 下でぼかされて半透明になる → 前腕の縁との間から後ろの髪がのぞいて、黒い袖の縁に 1px の点々が並ぶ(F45)。
    # 腕の側(切る線から 4px より中)には、胴の絵を残さない
    non_arm &= ~(arm_side & ~ndi.binary_dilation(~arm_side, iterations=4) & (YY >= b0))
    keep = non_arm | (ndi.binary_dilation(non_arm, iterations=3) & (cur_a > 0))
    # 胴の切り口は、腕を上げると見える輪郭になるので、1px ほどぼかす(切りっぱなしだとギザギザに見える)
    soft = np.clip(ndi.gaussian_filter(keep.astype(np.float32), 0.8) * 1.6 - 0.3, 0, 1)
    cutzone = ndi.binary_dilation(arm_bin, iterations=4)                        # ぼかすのは袖との切り口だけ(胴のもともとの輪郭は変えない)
    torso = cur.copy(); torso[..., 3] *= np.where(cutzone, soft, keep.astype(np.float32))
    # 胴には、袖の下に隠れる肩を描き足さない: 上腕側の袖は胴の後ろに描くので、胴(フードと胴の縁)がそのまま袖の付け根を隠す。
    # 腕を上げても、袖は胴の後ろから出てくる形になり、フードとの間にすき間ができない

    # --- 書く
    m = json.loads((MODEL / "model.json").read_text())
    tw = next(l for l in m["layers"] if l["name"] == "topwear")
    Image.fromarray(np.uint8(np.clip(torso[tw["y"]:tw["y"] + tw["h"], tw["x"]:tw["x"] + tw["w"]], 0, 255).round()), "RGBA").save(MODEL / tw["file"])
    m["layers"] = [l for l in m["layers"] if not l["name"].startswith(("arm_", "hand_"))]
    order = [f"arm_upper-{s}" for s in SIDES] + [f"hand_{h}-{s}" for s in SIDES for h in HANDS] + [x for s in SIDES for x in (f"arm_fore-{s}", f"arm_rim-{s}")]
    # 重ね順: 上腕側の袖は胴の後ろ(afterUpper のすぐ上)、手と前腕側の袖は胴と紐の前(after のすぐ上)
    for names, key in ((order[:len(SIDES)], "afterUpper"), (order[len(SIDES):], "after")):
        at = next(i for i, l in enumerate(m["layers"]) if l["name"] == C[key]) + 1
        new = []
        for n in names:
            e = crop_save(layers[n], "layers/" + n.replace("-", "_") + ".png")
            new.append({"name": n, **e, "visible": True, "opacity": 1.0})
            print(f"{n}: {e['x']},{e['y']} {e['w']}x{e['h']}")
        m["layers"][at:at] = new
    if m != json.loads((MODEL / "model.json").read_text()):          # 中身が同じなら書き直さない
        (MODEL / "model.json").write_text(json.dumps(m, ensure_ascii=False, indent=1) + "\n")
    rig = json.loads((MODEL / "rig.json").read_text()); rig_before = json.loads((MODEL / "rig.json").read_text())
    for s2 in SIDES:                                                            # 袖の形(shape。道具 shape が書く)は残す
        for kk in ("shape", "web", "bend"):
            if kk in rig.get("arms", {}).get(s2, {}): joints[s2][kk] = rig["arms"][s2][kk]
    rig["arms"] = joints
    rig["_armsDoc"] = ("腕の関節(下ろした姿の位置。絵から測った。元は arms.src.json、道具 kf_arms.py cut が書く)。shoulder/elbow/wrist = 回す中心、"
                       "elbowR/shoulderR = つなぎ目の重なりの半径(点検 kf_arms.py seams が見る円)。"
                       "blend = 袖をなめらかに曲げる幅(関節から前後この px の間で、回る量を 0 → 全部)。"
                       "袖は 1 枚の布として曲げる(layers の arm.seg = sleeve。継ぎ目が無い)。絵は描く順のために肘の線で 2 枚(arm_upper = 上腕側、arm_fore = 前腕側)に分けてあるが、"
                       "2 枚とも同じ曲げ方なので分け目はいつも重なる。arm_rim = 前腕の縁取り(暗い線と明るい帯。layers の arm.rim = [肘の角度の始め, 終わり] で濃さが 0 → 全部。前腕が上腕や胴に重なった時に境目が見えるように)。重ね順: 上腕側の袖(胴の後ろ = 胴とフードの縁が袖の付け根を隠す)→ 胴 → 紐 → 手 → 前腕側の袖(袖口が手首を隠す・曲げると前腕が胴と上腕の前)" + ARMS_DOC_FAN + ARMS_DOC_RIGID)
    for n in order:
        seg = "hand" if n.startswith("hand_") else "sleeve"                    # 上腕側・前腕側とも、同じ 1 枚の袖として曲げる
        arm = {"side": n[-1], "seg": seg}
        if seg == "hand": arm["hand"] = n.split("-")[0].split("_")[1]
        rig["layers"][n] = {"role": "body", "arm": arm}
        if seg == "sleeve": rig["layers"][n]["cell"] = 8                        # なめらかに曲げるので、格子を細かく
        if n.startswith("arm_rim-"): rig["layers"][n]["arm"]["rim"] = C["rim"]["angle"]   # 肘がこの角度の間で 0 → 全部
        if seg == "sleeve" and C[n[-1]].get("blend", {}).get("rigid"): rig["layers"][n]["arm"]["rigid"] = "upper" if n.startswith("arm_upper-") else "fore"   # 肘の折れる側を固く重ねる時の、絵の側(blend.rigid)
    for n in list(rig["layers"]):
        if n.startswith("arm_sleeve-"): del rig["layers"][n]
    for f in (MODEL / "layers").glob("arm_sleeve_*.png"): f.unlink()
    if rig != rig_before:          # 中身が同じなら書き直さない(欄の並びだけが変わって差分になるのを防ぐ)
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


def only_js(names, p="p"):
    return ("for(const L of %s.layers){if(L.meta.__v===undefined){L.meta.__v=L.meta.visible;L.meta.__o=L.meta.opacity}"
            "const on=%s.includes(L.name);L.meta.visible=L.meta.__v&&on;L.meta.opacity=on?L.meta.__o:0}" % (p, json.dumps(names)))


RESTORE_JS = "(()=>{for(const L of window.__kfq.now.layers)if(L.meta.__v!==undefined){L.meta.visible=L.meta.__v;L.meta.opacity=L.meta.__o;delete L.meta.__v;delete L.meta.__o}return 1})()"


def seam_discs(rig, shape, scale=1.0):
    YY, XX = np.mgrid[0:shape[0], 0:shape[1]]
    m = np.zeros(shape, bool)
    for s in SIDES:
        J = rig["arms"][s]
        for k, r in (("shoulder", J["shoulderR"]), ("elbow", J["elbowR"])):
            m |= np.hypot(XX / scale - J[k][0], YY / scale - J[k][1]) <= r
    return m


def has_arms():
    return "arms" in json.loads((MODEL / "rig.json").read_text())


def rest(a):
    import asyncio
    if not has_arms():
        print("rest: 腕の無いモデル(見る所なし)"); return 0
    Page = _page()

    async def run():
        async with Page() as pg:
            await pg.puppet("base", BASE); await pg.puppet("now", _rev(a))
            for k in ("base", "now"): await pg.pose(k, {})
            # 袖と胴だけを透明な地に描いた絵(袖の縁の内側のすきを見る)
            import base64, io
            names = ["topwear"] + [f"{n}-{s}" for s in SIDES for n in ("arm_upper", "arm_fore")]
            u = await pg.ev("(()=>{const p=window.__kfq.now;const o=p.layers.map(L=>L.meta.opacity);p.layers.forEach(L=>{if(!%s.includes(L.name))L.meta.opacity=0});"
                            "p.clearColor=[0,0,0,0];p.resize(p.H);p.render();const u=p.canvas.toDataURL('image/png');p.layers.forEach((L,i)=>{L.meta.opacity=o[i]});return u})()" % json.dumps(names))
            cloth = np.asarray(Image.open(io.BytesIO(base64.b64decode(u.split(",")[1]))).convert("RGBA"))[..., 3]
            return await pg.shot("base"), await pg.shot("now"), cloth
    A, B, cloth_a = asyncio.run(run())
    A, B = (np.asarray(x.convert("RGB"), np.float32) for x in (A, B))
    d = np.abs(A - B).max(-1)
    rig = json.loads((MODEL / "rig.json").read_text())
    discs = seam_discs(rig, d.shape)
    # 描き足した所: 腕の下の端(blendY から下)。元の絵は 913 行より下が引き延ばしだったので、ここは絵が変わる(別に数える)
    arm = np.zeros(d.shape, bool)
    for s in SIDES:
        for n in (f"arm_upper-{s}", f"arm_fore-{s}"):
            arm |= layer_canvas(n)[:CANVAS["h"], :, 3] > 0
    ext = ndi.binary_dilation(arm, iterations=2) & (np.mgrid[0:CANVAS["h"], 0:W][0] >= cfg_load()["blendY"][0] - 2)
    main = d[~discs & ~ext]
    mean, p99, mx = main.mean(), np.percentile(main, 99), main.max()
    n8 = int((main > 8).sum())
    print(f"rest: 平均 {mean:.3f}  99% {p99:.1f}  最大 {mx:.0f}  差が 8 より大きい点 {n8} 個(つなぎ目の円と描き足した所の外。合格: 平均 1 以下・99% が 8 以下・8 より大きい点 200 個以下)")
    print(f"      つなぎ目の円の中: 平均 {d[discs].mean():.3f} 最大 {d[discs].max():.0f} / 描き足した所: 平均 {d[ext].mean():.2f}")
    # 袖の縁の荒れ: 袖と胴だけを描いて、描き足した所の輪郭のまわり 4px にある半透明の画素の数を、輪郭の画素の数で割る。
    # きれいな縁は、半透明の画素がほぼ 1 列(ai4 で比 0.28)。前腕の縁と、胴に残った細い帯が二重になると、半透明の画素が 2〜3 列になり(比 0.54)、
    # その間から後ろの髪がのぞいて、黒い袖の縁に 1px の点々が並ぶ(F45)。上の比べは「描き足した所」を対象から外すので、これを見つけられなかった
    zone = ext | ndi.binary_dilation(ext, iterations=4)
    sil = cloth_a > 128
    edge = sil & ~ndi.binary_erosion(sil) & zone
    semi = ndi.binary_dilation(edge, iterations=4) & zone & (cloth_a > 30) & (cloth_a < 230)
    nt = float(semi.sum()) / max(1, int(edge.sum()))
    print(f"      袖の縁の荒れ(描き足した所の、輪郭のまわりの半透明の画素 ÷ 輪郭の画素): {nt:.2f}(合格 0.40 まで。ai4 で、きれいな縁 0.28・縁が二重で点々が出ていた時 0.54){'' if nt <= 0.4 else ' ← 外れ'}")
    if a.out:
        Image.fromarray(np.uint8(np.hstack([A, B, np.repeat(np.clip(d * 8, 0, 255)[..., None], 3, -1)]))).save(a.out)
    return 0 if mean <= 1 and p99 <= 8 and n8 <= 200 and nt <= 0.4 else 1


def seams(a):
    """つなぎ目(肘 = 上腕 + 前腕、肩 = 上腕 + 胴)が、どの角度でもしっかりつながっているか。その 2 つの部品だけを描いて測る
    (全部描くと、後ろ髪などに隠れたすき間を見逃す)。
      つなぎ目の太さ = 2 つの部品のそれぞれ奥の点(部品の真ん中)が、形を何 px 細らせるまでつながっているか × 2。
                       片方の部品が無い・すき間で切れている・細い首でしかつながっていない、のどれでも小さくなる
      穴             = 関節のまわり(重なりの円の 1.3 倍)で、布に囲まれた透明な点の数(部品の間・折れた布の中に開いた穴)
    肘の中身は肘の角度だけ、肩の中身は肩の角度だけで決まるので、関節ごとにその角度だけ回す(呼吸・首振り・前腕の縮みありも)。
    --selftest: 片方の部品を消して流し、外れが出ることを確かめる(出なければ点検が壊れている)"""
    import asyncio
    if not has_arms():
        print("seams: 腕の無いモデル(見る所なし)"); return 0
    Page = _page()
    only = getattr(a, "only", None)
    body = ({}, {"breath": 1}, {"angleX": 1}, {"angleX": -1}, {"angleX": 1, "angleY": 1})
    # 穴 = 布に囲まれた透明な点(部品の間や、折れた布の中に開いた穴)。袖がフードや上腕と出会う角・曲げた肘の内側の折れ目は、
    # 外へ開いた「形としてのへこみ」なので数えない(細いすき間を埋めて数える形は、浅い角の線まで数えてしまった)
    MIN_BRIDGE, MAX_CRACK, HALF = 60, 10, 280

    async def run(drop=None):
        bad, info = [], []
        async with Page() as pg:
            await pg.puppet("now", _rev(a))

            async def measure(P, names, s, key, R):
                # 関節と、2 つの部品の奥の点(回した後の位置)
                q = await pg.ev("(()=>{const p=window.__kfq.now,S0=%s;p.auto=false;const J=p.rig.arms[%s],sg=%s,mid=(a,b)=>[(a[0]+b[0])/2,(a[1]+b[1])/2];"
                                "const up=p.byName['arm_upper-'+%s].cfg,fo=p.byName['arm_fore-'+%s].cfg,to=p.byName['topwear'].cfg,S=p._frameState();"
                                "const D=(x,c)=>{const o=[0,0];p._deformPoint(x[0],x[1],c,S,o);return o};"
                                "return %s})()" % (json.dumps(None), json.dumps(s), "1" if s == "r" else "-1", json.dumps(s), json.dumps(s),
                                                  "{j:D(J.elbow,up),a:D(mid(J.shoulder,J.elbow),up),b:D(mid(J.elbow,J.wrist),fo)}" if key == "elbow" else
                                                  "{j:D(J.shoulder,up),a:D([J.shoulder[0]+120*sg,J.shoulder[1]+60],to),b:D(mid(J.shoulder,J.elbow),up)}"))
                cx, cy = (int(round(v)) for v in q["j"])
                box = [cx - HALF, cy - HALF, 2 * HALF, 2 * HALF]
                await pg.ev("(()=>{const p=window.__kfq.now;" + only_js(names) + "return 1})()")
                U = np.asarray(await pg.shot_view("now", box))[..., 3] >= 128
                loc = lambda p: (int(np.clip(round(p[1] - box[1]), 0, 2 * HALF - 1)), int(np.clip(round(p[0] - box[0]), 0, 2 * HALF - 1)))
                A, B = loc(q["a"]), loc(q["b"])
                D = ndi.distance_transform_edt(U)
                bridge = 0
                for k in range(int(min(D[A], D[B], 80)) - 1, 1, -2):
                    lab, _ = ndi.label(D > k)
                    if lab[A] and lab[A] == lab[B]: bridge = 2 * k; break
                YY, XX = np.mgrid[0:2 * HALF, 0:2 * HALF]
                near = np.hypot(XX - HALF, YY - HALF) <= R * 1.3
                st = ndi.generate_binary_structure(2, 2)
                crack = int((ndi.binary_fill_holes(U) & ~U & near).sum())
                return bridge, crack
            for s in SIDES:
                Pn = "arm" + s.upper() + "_"; J = rig["arms"][s]
                for key, rng, names, R in (("elbow", list(range(0, 171, 10)) + [175], [f"arm_upper-{s}", f"arm_fore-{s}"], J["elbowR"]),
                                           ("shoulder", range(-30, 171, 10), [f"arm_upper-{s}", "topwear"], J["shoulderR"])):
                    use = only or [n for n in names if n != drop]
                    lo_b, hi_c = 10 ** 9, 0
                    for B in body + (({Pn + "short": 0.3},) if key == "elbow" else ()):
                        for ang in (rng if (not B or Pn + "short" in B) else (90,)):
                            P = {Pn + key: ang, **B}
                            await pg.pose("now", P)
                            bridge, crack = await measure(P, use, s, key, R)
                            lo_b, hi_c = min(lo_b, bridge), max(hi_c, crack)
                            # 前腕を縮めた形(short あり)は、前腕そのものが短いので太さの線は見ない(穴だけ見る)
                            if (bridge < MIN_BRIDGE and Pn + "short" not in B) or crack > MAX_CRACK:
                                bad.append((f"{key}-{s} {P}", bridge, crack))
                    info.append(f"{key}-{s} 太さ {lo_b}px〜・穴 最大 {hi_c}")
            await pg.ev(RESTORE_JS)
        return bad, info
    rig = json.loads((MODEL / "rig.json").read_text())
    if getattr(a, "selftest", False):
        ok = True
        for drop in ("arm_fore-r", "arm_upper-r", "topwear"):
            bad, _ = asyncio.run(run(drop))
            print(f"seams の確かめ: {drop} を消す → 外れ {len(bad)} 姿" + ("" if bad else "  ← 外れが出ない(点検が壊れている)"))
            ok &= bool(bad)
        return 0 if ok else 1
    bad, info = asyncio.run(run())
    print("seams: " + " / ".join(info))
    print(f"seams: 外れ {len(bad)} 姿(合格の線: つなぎ目の太さ {MIN_BRIDGE}px 以上・穴 {MAX_CRACK} 点以下)")
    for P, b, c in bad[:12]: print(f"   {P}: 太さ {b}px・穴 {c}")
    return 1 if bad else 0


def frames(a):
    """身振りのコマ: (1) 手(下ろした手・開いた手・ピース。出ている物)の点が、画面の左右・上の端から外へ出ていないか。1/60 秒きざみで全部のコマを見る。
    外れにするのは、上げ終わってから下ろし始めるまで(止めた姿・振っている間)。上げ下ろしの途中に端を通るのは数だけ出す
    (途中で手を画面に収めるために腕を縮めると、腕が伸び縮みして見える。じゅん「腕が伸び縮みして見える」= 縮めない方を取った)。
    下の端から出入りするのは自然なので数えない (2) 手が目と口に重なっていないか(0.1 秒きざみで撮って数える)。
    正面と、首を横に振った姿(angleX 1)の両方で。コマを並べた絵を docs/findings/evidence に置く(--out で置き場所を変える)。外れ = 終了コード 1"""
    import asyncio
    Page = _page()
    rig = json.loads((MODEL / "rig.json").read_text())
    model = json.loads((MODEL / "model.json").read_text())
    pts = {}
    for L in model["layers"]:
        if L["name"].startswith("hand_"):
            al = np.asarray(Image.open(MODEL / L["file"]).convert("RGBA"))[..., 3] > 128
            ys, xs = np.where(al)
            k = np.linspace(0, len(ys) - 1, 300).astype(int)
            pts[L["name"]] = [[int(L["x"] + xs[i]), int(L["y"] + ys[i])] for i in k]
    hands = sorted(pts)
    face = [l["name"] for l in model["layers"] if l["name"] == "eyewhite" or l["name"].startswith("mouth")]
    OUT_JS = ("(()=>{const p=window.__kfq.now,S=p._frameState(),P=" + json.dumps(pts) + ";let n=0,far=0;"
              "for(const h in P){const L=p.byName[h];if(p._baseAlpha(L,S)<0.5)continue;"
              "for(const q of P[h]){const o=[0,0];p._deformPoint(q[0],q[1],L.cfg,S,o);if(o[1]>p.H-1)continue;"
              "const d=Math.max(-o[0],o[0]-(p.W-1),-o[1]);if(d>0){n++;far=Math.max(far,d)}}}return [n,far]})()")

    async def run():
        bad, sheets, worst = [], {}, {}
        async with Page() as pg:
            await pg.puppet("now", _rev(a))

            async def cover(names):
                await pg.ev("(()=>{const p=window.__kfq.now;" + only_js(names) + "return 1})()")
                c = np.asarray(await pg.shot("now", bg=(0, 0, 0, 0)))[..., 3] >= 128
                await pg.ev(RESTORE_JS)
                return c
            for name, G in rig["gestures"].items():
                T = G["keys"][-1][0]
                for head in ({}, {"angleX": 1}):
                    await pg.pose("now", head)
                    region = ndi.binary_dilation(await cover(face), iterations=4)
                    await pg.ev(f"window.__kfq.now.gesture({json.dumps(name)})")
                    ims, n_out, far, t_out, n_tr, far_tr = [], 0, 0.0, [], 0, 0.0
                    for i in range(int(T * 60) + 2):
                        await pg.ev("(()=>{window.__kfq.now.update(1/60);return 1})()")
                        o = await pg.ev(OUT_JS)
                        tt = (i + 1) / 60
                        if o[0]:
                            # 上げ終わってから下ろし始めるまで(止めた姿・振っている間)に出たら外れ。上げ下ろしの途中は数だけ出す
                            if G["up"] + 0.2 <= tt <= G["release"]: n_out += 1; far = max(far, o[1]); t_out.append(tt)
                            else: n_tr += 1; far_tr = max(far_tr, o[1])
                        if (i + 1) % 6 == 0:
                            hit = int((await cover(hands) & region).sum())
                            if hit: bad.append(f"{name} {head or '正面'} {(i + 1) / 60:.1f} 秒: 目と口に重なり {hit} 点")
                            if not head: ims.append((await pg.shot("now")).convert("RGB").resize((320, 320), Image.LANCZOS))
                    worst[(name, "横向き" if head else "正面")] = (n_out, far, n_tr, far_tr)
                    if n_out:
                        bad.append(f"{name} {head or '正面'}: 止めた姿・振っている間に、手が画面の横・上の端から出たコマ {n_out} 個({t_out[0]:.2f}〜{t_out[-1]:.2f} 秒・最大 {far:.0f}px)")
                    if ims: sheets[name] = ims
        return bad, sheets, worst
    bad, sheets, worst = asyncio.run(run())
    for name, ims in sheets.items():
        n = len(ims); cols = min(n, 9); rows = (n + cols - 1) // cols
        o = Image.new("RGB", (320 * cols, 320 * rows), "white")
        for i, im in enumerate(ims): o.paste(im, (320 * (i % cols), 320 * (i // cols)))
        o.save(a.out.replace("NAME", name) if a.out else ROOT / f"docs/findings/evidence/2026-11-21_gesture_{name}_frames.png")
    print("frames: " + " / ".join(f"{k[0]} {k[1]} 止めた姿・振っている間に端から出たコマ {v[0]}(最大 {v[1]:.0f}px)・上げ下ろしの途中 {v[2]} コマ(最大 {v[3]:.0f}px)" for k, v in worst.items()))
    print(f"frames: 外れ {len(bad)} 件")
    for b in bad[:12]: print("  ", b)
    return 1 if bad else 0


VIEW = [-760, -640, 2200, 2040]     # 見本と比べる時に映す範囲(モデルの座標。上げた腕が画面の外へ出る分も入る)


def warp_view(path, M):
    """見本の絵を VIEW の範囲に写す(RGB。外は白)"""
    import cv2
    src = cv2.imread(str(ROOT / path))
    M = np.float32(M).copy(); M[0, 2] -= VIEW[0]; M[1, 2] -= VIEW[1]
    s = float(np.hypot(M[0, 0], M[1, 0]))
    w = cv2.warpAffine(src, M, (VIEW[2], VIEW[3]), flags=cv2.INTER_AREA if s < 0.8 else cv2.INTER_LANCZOS4, borderValue=(255, 255, 255))
    return np.float32(w[..., ::-1])


def ref_masks(rgb, side, pose=False):
    """見本の絵から、服(黒い布と水色の線。胴につながった所)と、上げた腕の手(肌)を拾う"""
    mx, mn = rgb.max(-1), rgb.min(-1)
    cloth = (mx < 125) | ((rgb[..., 2] > 140) & (rgb[..., 0] < 140) & (rgb[..., 2] - rgb[..., 0] > 60))
    seed = np.zeros(cloth.shape, bool); seed[700 - VIEW[1]:720 - VIEW[1], 470 - VIEW[0]:490 - VIEW[0]] = True
    cloth = ndi.binary_fill_holes(keep_cc(ndi.binary_opening(cloth, iterations=1), seed))
    skin = ~(mn > 246) & ~is_hair(rgb) & ~cloth & (mx > 150) & ((rgb[..., 0] - rgb[..., 2]) < 90)
    lab, n = ndi.label(ndi.binary_opening(skin, iterations=2))
    best, hand = 0, np.zeros(cloth.shape, bool)
    for i in range(1, n + 1):
        m = lab == i; area = int(m.sum())
        if area < 600: continue
        cy, cx = ndi.center_of_mass(m); cx += VIEW[0]; cy += VIEW[1]
        if (abs(cx - 482) < 150 if pose else np.hypot(cx - 482, cy - 330) < 230): continue   # 顔・首(お手本の姿は手が顔の横に来るので、横の離れだけで分ける)
        if (cx > 600 if side == "r" else cx < 360) and cy > 1000: continue      # 下ろしたままの反対の手
        if not ndi.binary_dilation(m, iterations=6)[cloth].any(): continue      # 袖口に付いていない肌は手ではない
        if area > best: best, hand = area, ndi.binary_fill_holes(m)
    return cloth, hand


NPROF = 21


def edge_profile(m, sh, c, sg):
    """腕だけの形 m(VIEW の範囲)で、軸(肩 sh → c)に直角な断面の 下の縁・上の縁(軸からの距離 px。外側が +)を、軸に沿って NPROF 個"""
    v = c - sh; L = float(np.linalg.norm(v)); u = v / L; n = np.float32([-u[1], u[0]]) * sg
    out = np.full((NPROF, 2), np.nan, np.float32)
    k = np.arange(-300, 301)
    for i, t in enumerate(np.linspace(0, 1, NPROF)):
        q = sh + v * t
        xs = np.clip(np.round(q[0] + n[0] * k - VIEW[0]).astype(int), 0, VIEW[2] - 1); ys = np.clip(np.round(q[1] + n[1] * k - VIEW[1]).astype(int), 0, VIEW[3] - 1)
        on = m[ys, xs]
        if not on.any(): continue
        j = 300
        if not on[j]:
            idx = np.where(on)[0]; j = int(idx[np.abs(idx - 300).argmin()])
        lo = hi = j
        while lo > 0 and on[lo - 1]: lo -= 1
        while hi < 600 and on[hi + 1]: hi += 1
        out[i] = (lo - 300, hi - 300)
    return out, L


def shape(a):
    """袖の形を見本から測って rig.json の arms.<側>.shape に書く(runtime/arms.js の shapeWarp が読む)。
    見本ごとに: 服の形から胴(今のリグの胴を 5px 太らせた物)を引いて腕だけにし、軸(肩 → 手の真ん中)に直角な断面の 下の縁・上の縁 を測る。
    腕の長さの違い(見本の絵ごとのばらつき)は、下ろした腕の長さに合わせて割る。付け根(t < root)は胴と混ざるので最初に測れた所の値、
    手首の近く(t > tip)は下ろした形のまま。見本の無い側(左腕)は、見本のある側の「下ろした形からの差」を写す"""
    import asyncio
    Page = _page()
    C = cfg_load(); rig = json.loads((MODEL / "rig.json").read_text())
    for s in SIDES:
        rig["arms"][s].pop("shape", None); rig["arms"][s].pop("web", None)      # 測る時は形の変形なしで

    async def run():
        res = {}
        async with Page() as pg:
            await pg.puppet("now", None)
            await pg.ev("(()=>{const p=window.__kfq.now;for(const s of ['r','l']){delete p.rig.arms[s].shape;delete p.rig.arms[s].web}return 1})()")

            async def cover(names):
                await pg.pose("now", {}, pre=only_js(names))
                c = np.asarray(await pg.shot_view("now", VIEW))[..., 3] >= 128
                await pg.ev(RESTORE_JS); return c
            torso = ndi.binary_dilation(await cover(["topwear"]), iterations=5)
            for s in SIDES:
                sg = 1 if s == "r" else -1
                sh = np.float32(rig["arms"][s]["shoulder"])
                c0 = np.float32(ndi.center_of_mass(await cover([f"hand_rest-{s}"]))[::-1]) + VIEW[:2]
                p0, L0 = edge_profile(await cover([f"arm_upper-{s}", f"arm_fore-{s}"]), sh, c0, sg)
                keys = []
                for R in C.get("refs", []):
                    if R["side"] != s or R.get("joint") != "shoulder": continue
                    rc, rh = ref_masks(warp_view(R["file"], C["reg"]["refs"][R["file"]]), s)
                    c1 = np.float32(ndi.center_of_mass(rh)[::-1]) + VIEW[:2]
                    v0, v1 = c0 - sh, c1 - sh
                    ang = float(np.degrees(np.arctan2(v0[0] * v1[1] - v0[1] * v1[0], v0 @ v1))) * sg
                    pr, L = edge_profile(rc & ~torso, sh, c1, sg)
                    keys.append((ang, pr * (L0 / L), R["file"].split("/")[-1], L))
                res[s] = (c0, p0, sorted(keys, key=lambda k: k[0]))
            # 脇の布: 行ごとの、今の胴の縁 − 見本の服の縁(胴から外へたどった端)。腕が通っている行(cap より大きい)は、すぐ下の測れた行の値
            tor = await cover(["topwear"])
            Wc = C["shape"]; webs = {}
            for s in SIDES:
                sg = 1 if s == "r" else -1
                sh = np.float32(rig["arms"][s]["shoulder"])
                y_meas = int(sh[1]) + Wc["webFromDy"]                             # ここから下を見本で測る
                ys = list(range(int(sh[1]) + Wc["webRamp"][0], 951, 20)) + [955]
                mid = 483 - VIEW[0]

                def edge(m, y):
                    row = m[y - VIEW[1]]; x = mid
                    while 0 < x < VIEW[2] - 1 and row[x - sg]: x -= sg
                    return x + VIEW[0]
                E = [edge(tor, y) for y in ys]
                keys = []
                for R in C.get("refs", []):
                    if R["side"] != s or R.get("joint") != "shoulder": continue
                    rc, rh = ref_masks(warp_view(R["file"], C["reg"]["refs"][R["file"]]), s)
                    ang = next(k[0] for k in res[s][2] if k[2] == R["file"].split("/")[-1])
                    d = np.float32([(E[i] - edge(rc, y)) * sg for i, y in enumerate(ys)])
                    ok = (d <= Wc["webCap"]) & (np.float32(ys) >= y_meas)        # 測り始めより上・腕が通っている行は測らない(下の値を持ち上げる)
                    last = 0.0
                    for i in range(len(ys) - 1, -1, -1):                        # 下から上へ: 腕の行は下の値を持ち上げる
                        if ok[i]: last = max(0.0, float(d[i]))
                        d[i] = last
                    if not ok.any(): d[:] = 0
                    # 肩の高さでは 0、webRamp の間でなめらかに立ち上げる(急に始めると胴の線に段 = とがった角ができる)
                    r0, r1 = sh[1] + Wc["webRamp"][0], sh[1] + Wc["webRamp"][1]
                    u = np.clip((np.float32(ys) - r0) / (r1 - r0), 0, 1)
                    keys.append((ang, ndi.gaussian_filter1d(d, 1.0, mode="nearest") * (u * u * (3 - 2 * u))))
                webs[s] = (ys, E, sorted(keys, key=lambda k: k[0]))
            res["web"] = webs
        return res
    res = asyncio.run(run())
    webs = res.pop("web")
    T = np.linspace(0, 1, NPROF)
    root, tip = C["shape"]["root"], C["shape"]["tip"]

    def clean(pr, rest):
        pr = pr.copy()
        i0 = int(np.argmax(T >= C["shape"]["rootFrom"]))
        pr[:i0] = pr[i0]                                                        # 付け根: 胴と混ざる所は、最初に測れた所の値
        far = (T > tip[0]) | np.isnan(pr[:, 0])
        pr[far] = rest[far]                                                     # 手首の近く・測れない所: 下ろした形のまま
        for c in (0, 1):
            pr[:, c] = ndi.gaussian_filter1d(ndi.median_filter(pr[:, c], 3, mode="nearest"), 0.8, mode="nearest")
        return pr
    src = next((s for s in SIDES if res[s][2]), None)
    for s in SIDES:
        c0, p0, keys = res[s]
        p0 = np.where(np.isnan(p0), np.nanmedian(p0, axis=0), p0)
        if not keys and src:                                                    # 見本の無い側: 見本のある側の、下ろした形からの差を写す
            q0 = np.where(np.isnan(res[src][1]), np.nanmedian(res[src][1], axis=0), res[src][1])
            keys = [(ang, p0 + (clean(pr, q0) - q0), f + "(反対側から写した)", L) for ang, pr, f, L in res[src][2]]
            out = [{"angle": round(ang, 1), "lo": [round(float(v), 1) for v in pr[:, 0]], "hi": [round(float(v), 1) for v in pr[:, 1]], "ref": f} for ang, pr, f, L in keys]
        else:
            out = []
            for ang, pr, f, L in keys:
                pr = clean(pr, p0)
                out.append({"angle": round(ang, 1), "lo": [round(float(v), 1) for v in pr[:, 0]], "hi": [round(float(v), 1) for v in pr[:, 1]], "ref": f})
        rig["arms"][s]["shape"] = {"axis": [round(float(c0[0]), 1), round(float(c0[1]), 1)], "t": [round(float(t), 3) for t in T],
                                   "rest": {"lo": [round(float(v), 1) for v in p0[:, 0]], "hi": [round(float(v), 1) for v in p0[:, 1]]},
                                   "keys": out, "fade": {"root": root, "tip": tip}}
        if C["shape"].get("edge"): rig["arms"][s]["shape"]["edge"] = C["shape"]["edge"]
        if C["shape"].get("edgeAll"): rig["arms"][s]["shape"]["edgeAll"] = True          # 前腕と袖口の側でも、縁の外 edge px まで同じ傾きで延ばす
        for kk in ("gainLo", "gainHi", "gainT", "hiFloor"):                                  # 見本の縁をどれだけ効かせるか・高く上げた時の上の縁の下限
            if kk in C["shape"]: rig["arms"][s]["shape"][kk] = C["shape"][kk]
        ys, E, wk = webs[s]
        if not wk and src:                                                      # 見本の無い側: 見本のある側の「動いた後の縁」を左右に写した所へ行く量
            ys0, E0, wk0 = webs[src]
            sg = 1 if s == "r" else -1
            wk = [(ang, np.maximum(0, np.float32([((2 * 483.5 - (E0[i] - (1 if src == "r" else -1) * d0[i])) - E[i]) * -sg for i in range(len(ys))])) * (d0 > 0))
                  for ang, d0 in wk0]
        rig["arms"][s]["web"] = {"y": ys, "edge": [int(v) for v in E], "width": C["shape"]["webWidth"],
                                 "keys": [{"angle": round(ang, 1), "d": [round(float(v), 1) for v in d]} for ang, d in wk]}
        if "webGain" in C["shape"]: rig["arms"][s]["web"]["gain"] = C["shape"]["webGain"]          # 胴の横の線を外へ出す量をどれだけ効かせるか
        rig["layers"]["topwear"]["armWeb"] = True
        print(f"脇の布 {s}: " + " / ".join(f"{ang:.0f}° 外へ {d.min():.0f}〜{d.max():.0f}px" for ang, d in wk))
        print(f"袖の形 {s}: 見本 {len(out)} 個(" + "・".join(f"{k['angle']:.0f}°" for k in out) + ")")
        for k in out:
            w0 = p0[:, 1] - p0[:, 0]; w1 = np.float32(k["hi"]) - np.float32(k["lo"])
            print(f"  {k['angle']:.0f}°: 太さ(下ろした形 → 見本)1/4 の所 {w0[5]:.0f} → {w1[5]:.0f}・1/2 {w0[10]:.0f} → {w1[10]:.0f}・3/4 {w0[15]:.0f} → {w1[15]:.0f} px")
    rig["_armShapeDoc"] = ("arms.<側>.web = 脇の布(腕を上げると胴の横の線が外へ出る量。y = 行、edge = その行の胴の縁の x、keys[].d = 角度ごとの外へ出る px、width = 縁からこの幅の布が伸びる)。layers.topwear.armWeb = この層にかける。"
                           "arms.<側>.shape = 袖の形(F39。道具 kf_arms.py shape が角度ごとの見本から測って書く。手で直さない)。axis = 軸の先(下ろした手の真ん中)、t = 軸に沿った位置(0 = 肩)、"
                           "rest / keys[].lo・hi = その位置での 下の縁・上の縁(軸からの距離 px。外側が +)、keys[].angle = 見本の肩の角度、fade = 付け根と手首の近くで変形を弱める範囲(t)" + SHAPE_DOC_FINE)
    (MODEL / "rig.json").write_text(json.dumps(rig, ensure_ascii=False, indent=1) + "\n")
    return shapefine(a)          # 下ろした形の細かい縁(rest.fine)は shape を書き直すと消えるので、測り直す


def save_rig(rig):
    """rig.json を書く。前の文字の並び(字下げの癖)は、変わっていない行ではそのまま残す"""
    import difflib
    path = MODEL / "rig.json"
    old = path.read_text(); a = old.splitlines()
    b = json.dumps(json.loads(old), ensure_ascii=False, indent=1).splitlines()
    c = json.dumps(rig, ensure_ascii=False, indent=1).splitlines()
    if len(a) == len(b):
        out = []
        for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, b, c, autojunk=False).get_opcodes():
            out += a[i1:i2] if tag == "equal" else c[j1:j2]
        c = out
    path.write_text("\n".join(c) + "\n")


FINE_STEP = 4          # 下ろした形の細かい縁を測る間隔(px)
FILL = (36, 200)       # 下敷きの角を埋める範囲(肩の点から軸に沿った px。円の上の点 → 袖の内側の縁の点)
FINE_FADE = [0.3, 0.45]  # 細かい縁を使うのはここまで(軸に沿った位置 t。肘が 0.44。その先は 33px おきの縁のまま = 前腕と袖口は前と同じ形)
FINE_ROOT = 168        # 肩の点より付け根側へ、ここまで測る(px。袖の形は付け根側 0.2 × 腕の長さ まで効く)


def shapefine(a):
    """下ろした袖の縁(軸に直角な断面の 下の縁・上の縁)を 4px おきに測り直して、rig.json の arms.<側>.shape.rest.fine に書く(F39 脇の段差)。
    shape が書く rest.lo / hi は 33px おきなので、縁が急に変わる所(肩の下敷きの円が終わって袖の縁が始まる角)を斜めの線でつないでしまい、
    そこの袖の縁が「縁より内側」として扱われて見本の縁まで届かず、腕を上げると脇の下に段(10〜25px)ができる。絵そのもの(袖の 2 枚)から測る。ブラウザは使わない"""
    rig = json.loads((MODEL / "rig.json").read_text())
    if "arms" not in rig:
        print("shapefine: 腕の無いモデル(見る所なし)"); return 0
    mj = json.loads((MODEL / "model.json").read_text())
    for s in SIDES:
        J = rig["arms"][s]; S = J.get("shape")
        if not S:
            continue
        sh, c = np.float32(J["shoulder"]), np.float32(S["axis"]); v = c - sh; L = float(np.linalg.norm(v)); u = v / L
        n = np.float32([-u[1], u[0]]) * (1 if s == "r" else -1)
        # --- 下敷きの角を埋める: 肩の下敷きの円が終わる所と袖の内側の縁の間は、とがった角(100 度ほど)になっている。下ろした姿では胴の後ろで見えないが、
        #     腕を上げると脇の下の線の上に来て、網(8px)では角を伸ばしきれず 10px ほどの段と切れ込みが残る。円(FILL[0]px の所)から袖の縁(FILL[1]px の所)へ
        #     まっすぐ引いた線まで、下敷きと同じ布の色で埋める(胴の側 = 下ろした姿では胴に隠れる)。埋まっていれば何もしない
        Lr = next(l for l in mj["layers"] if l["name"] == f"arm_upper-{s}")
        im = np.asarray(Image.open(MODEL / Lr["file"]).convert("RGBA"), np.float32)
        YY, XX = np.mgrid[0:im.shape[0], 0:im.shape[1]]
        aa = (XX + Lr["x"] - sh[0]) * u[0] + (YY + Lr["y"] - sh[1]) * u[1]; nn = (XX + Lr["x"] - sh[0]) * n[0] + (YY + Lr["y"] - sh[1]) * n[1]

        def lo_at(a_):
            on = (np.abs(aa - a_) < 0.75) & (im[..., 3] >= 128) & (nn < 0)
            run = np.sort(nn[on])[::-1]                       # 軸から内側へ、切れ目なく続く所の端
            gap = np.where(np.diff(run) < -2.5)[0]
            return float(run[gap[0]] if len(gap) else run[-1])
        n0, n1 = lo_at(FILL[0]), lo_at(FILL[1])
        chord = n0 + (n1 - n0) * (aa - FILL[0]) / (FILL[1] - FILL[0])
        fa = np.clip(nn - chord + 0.5, 0, 1) * (aa >= FILL[0]) * (aa <= FILL[1]) * (nn < 0)
        dark = (im[..., 3] > 250) & (im[..., :3].max(-1) < 110)
        col = np.median(im[..., :3][dark], axis=0)
        ea = im[..., 3:4] / 255; fa = fa[..., None]
        oa = ea + fa * (1 - ea)
        out = np.dstack([(im[..., :3] * ea + col * fa * (1 - ea)) / np.maximum(oa, 1e-6), oa * 255])
        added = int(((oa - ea)[..., 0] > 0.5).sum())
        if added:
            Image.fromarray(np.uint8(np.clip(out, 0, 255).round())).save(MODEL / Lr["file"])
        print(f"shapefine {s}: 下敷きの角を埋めた画素 {added} 個")
        al = np.maximum(layer_canvas(f"arm_upper-{s}")[..., 3], layer_canvas(f"arm_fore-{s}")[..., 3]) / 255.0
        k = np.arange(-300, 301)
        N = int((L + FINE_ROOT) // FINE_STEP) + 1
        lo, hi = [], []
        for i in range(N):
            q = sh + u * (i * FINE_STEP - FINE_ROOT)
            xs = np.clip(np.round(q[0] + n[0] * k).astype(int), 0, W - 1); ys = np.clip(np.round(q[1] + n[1] * k).astype(int), 0, HX - 1)
            av = al[ys, xs]; on = av >= 0.5
            if not on.any():
                lo.append(lo[-1] if lo else 0.0); hi.append(hi[-1] if hi else 0.0); continue
            j = 300
            if not on[j]:
                idx = np.where(on)[0]; j = int(idx[np.abs(idx - 300).argmin()])
            j0 = j1 = j
            while j0 > 0 and on[j0 - 1]: j0 -= 1
            while j1 < 600 and on[j1 + 1]: j1 += 1
            # 半分の濃さの所を小数で(縁の画素の濃さから)
            f0 = (av[j0] - 0.5) / max(1e-3, av[j0] - av[j0 - 1]) if j0 > 0 else 0
            f1 = (av[j1] - 0.5) / max(1e-3, av[j1] - av[j1 + 1]) if j1 < 600 else 0
            lo.append(round(float(j0 - 300 - min(1, f0)), 1)); hi.append(round(float(j1 - 300 + min(1, f1)), 1))
        # 肩の点より付け根側の下の縁は、肩の点での値のまま(付け根の下敷きは肩の点のすぐ上から 60px 広くなる。その段をそのまま入れると、縁の間の割合が
        # 肩の点の線で急に変わって、袖の模様がそこで折れる。下の縁の付け根側は胴の中なので、合わせなくてよい)
        i0 = FINE_ROOT // FINE_STEP
        lo[:i0] = [lo[i0]] * i0
        S["rest"]["fine"] = {"fade": FINE_FADE, "t0": round(-FINE_ROOT / L, 6), "dt": round(FINE_STEP / L, 6), "lo": lo, "hi": hi}
        ax = np.arange(N) * FINE_STEP - FINE_ROOT; m = (ax >= 0) & (ax <= L * S["fade"]["tip"][0])          # 肩の点から、変形が効く所まで
        d = np.abs(np.interp(ax / L, S["t"], S["rest"]["lo"]) - np.float32(lo)) * m
        print(f"shapefine {s}: {N} 点。33px おきの縁との差(下の縁)最大 {d.max():.0f}px(肩の点から軸に沿って {int(ax[d.argmax()])}px の所)")
    save_rig(rig)
    return 0


# ---------------------------------------------------------------- 腕を曲げた時の絵の崩れ(F39 じゅんの赤丸: 脇の段差・肩の上のギザギザ・袖口のギザギザ・前腕の折れ)
# 合格の線。直す前(6afd3ef)は 脇の段 4.8〜10.3・上の縁 1.1〜2.2(150 度は 29〜34)・肩の裏返り 80・縁取りの階段 0.80。切れ込みは目安(合否に入れない)。
# 仕草の裏返りは、肘の内側の折れ重なり(まだ直していない。直す前 117〜245・今 115〜213)が主なので、今より悪くなった時だけ外れにする線
DEFORM_MAX = {"pit": 6.0, "top": 1.2, "flipS": 60, "rim": 0.4, "flipA": 230}


def _edge_rough(av, p0, d, n, a_rng, sc, reach=170, win=65):
    """濃さの絵 av(0〜1。sc 倍)で、軸(p0 から向き d。モデルの px)に直角な向き n へたどった縁までの距離を、軸に沿って 0.5px おきに。
    戻り = (なめらかな線からのずれの最大 px, 二乗平均 px, 縁の並び)。なめらかな線 = 前後 16px(win 65 個)の 2 次の当てはめ(袖のしわ・ゆるい曲がりは残り、升ごとの波と階段だけが出る)。
    win 17 = 前後 4px(絵の画素の階段 = 3px おきの細かいギザギザだけを見る)"""
    from scipy.signal import savgol_filter
    H, Wd = av.shape; es = []
    ks = np.arange(0, reach * sc)
    for a in np.arange(a_rng[0], a_rng[1], 0.5):
        q = (np.float32(p0) + np.float32(d) * a) * sc
        xs = q[0] + n[0] * ks; ys = q[1] + n[1] * ks
        ok = (xs >= 0) & (xs < Wd - 1) & (ys >= 0) & (ys < H - 1)
        v = np.zeros(len(ks), np.float32); xi = xs[ok].astype(int); yi = ys[ok].astype(int)
        v[ok] = av[yi, xi]
        if v[0] < 0.5: es.append(np.nan); continue
        off = np.where(v < 0.5)[0]
        if not len(off): es.append(np.nan); continue
        j = off[0]; es.append((j - 1 + (v[j - 1] - 0.5) / max(1e-3, v[j - 1] - v[j])) / sc)
    es = np.float32(es); m = ~np.isnan(es)
    if m.sum() < 80: return 0.0, 0.0, es
    e = es[m]; res = (e - savgol_filter(e, win, 2))[16:-16]
    return float(np.abs(res).max()), float(np.sqrt((res ** 2).mean())), es


def _flips(rest, pos, alpha_at):
    """網の三角形のうち、向きが裏返った物の数(絵のある所だけ)。rest・pos = (ny, nx, 2)"""
    def area(P, a, b, c): return (P[b][..., 0] - P[a][..., 0]) * (P[c][..., 1] - P[a][..., 1]) - (P[b][..., 1] - P[a][..., 1]) * (P[c][..., 0] - P[a][..., 0])
    A, B, C_, D = (slice(0, -1), slice(0, -1)), (slice(0, -1), slice(1, None)), (slice(1, None), slice(0, -1)), (slice(1, None), slice(1, None))
    n = 0
    cen = (rest[A] + rest[D]) / 2
    on = alpha_at(cen[..., 0], cen[..., 1]) >= 128
    for t in ((A, B, C_), (B, D, C_)):
        n += int(((area(pos, *t) * area(rest, *t) < 0) & on).sum())
    return n


def deform(a):
    """腕を曲げた時の絵の崩れを数字で出す(F39。じゅんの赤丸 2 か所「結局俺が気になるのはデフォーマ」)。画面に出さないパペットで、袖と胴だけを描いて測る。
      脇の段   = 肩 45〜150 度(肘 0)。袖 + 胴 の影絵の、脇のすき間(袖の下の線と胴の横の線にはさまれた地)が、角のまわり 45px で「へこみの無い形」からどれだけ外れるか px
                 (袖の下の線が胴の線へまっすぐつながれば 0。下敷きや布のかたまりが袖の下へはみ出すと、その出っぱりの高さ)
      上の縁   = 同じ姿の、袖だけの影絵の上の縁(肩の点から 30px 先 〜 肘の手前)。なめらかな線からのずれ px(升ごとの波)
      切れ込み = 袖 + 胴 の影絵を半径 8px で閉じると埋まる地の広さ px²(肩の点から 110px の中・腕の軸より上。袖の上の線と肩の間の細い切れ込み。きれいな角でも 15〜120 出るので目安。
                 直す前の白い切れ込みを、これでは見分けられなかった = 絵で見る)
      裏返り   = 上腕側の袖の網の三角形のうち、向きが裏返った数(絵のある所だけ。折り重なると模様がにじみ、縁がギザギザになる)
      縁取り   = 前腕の縁取りの絵(arm_rim)の外の縁が階段か(濃い画素のすぐ隣が透明になっている所の割合。曲げた前腕の縁のギザギザの元)
      仕草     = 手の仕草(目をこする 4 通り・あくび)を 1/30 秒きざみで流し、袖 2 枚の網の裏返りの数(いちばん多いコマ)
    合格の線は DEFORM_MAX。外れ = 終了コード 1"""
    import asyncio
    from scipy.spatial import ConvexHull
    from PIL import ImageDraw
    if not has_arms():
        print("deform: 腕の無いモデル(見る所なし)"); return 0
    Page = _page()
    rig = json.loads((MODEL / "rig.json").read_text())
    sides = [x for x in a.side.split(",") if x in SIDES]
    SC = 3
    acts = []
    H = rig.get("auto", {}).get("human", {}).get("acts", {})
    if rig.get("armFx") and H.get("rubEye", {}).get("hand"):
        acts += [("rubEye", q) for q in (H["rubEye"].get("poses") or [None])]
    if rig.get("armFx") and H.get("yawn", {}).get("hand"):
        acts.append(("yawn", None))

    async def run():
        rows, bad = [], []
        async with Page() as pg:
            await pg.puppet("dfm", _rev(a))
            M = await pg.ev("(()=>{const p=window.__kfq.dfm;return p.model.layers.filter(l=>l.name.startsWith('arm_')).map(l=>({name:l.name,file:l.file,x:l.x,y:l.y}))})()")

            async def mask(names, box):
                await pg.ev("(()=>{const p=window.__kfq.dfm;" + only_js(names) + "return 1})()")
                im = np.asarray(await pg.shot_view("dfm", box, SC), np.float32)[..., 3] / 255
                await pg.ev(RESTORE_JS.replace("__kfq.now", "__kfq.dfm")); return im

            async def meshes(names):
                q = await pg.ev("(()=>{const p=window.__kfq.dfm;p.render();const o={};for(const n of %s){const L=p.byName[n];o[n]={rest:Array.from(L.rest),pos:Array.from(L.pos)}}return o})()" % json.dumps(names))
                out = {}
                for n, v in q.items():
                    r = np.float32(v["rest"]).reshape(-1, 2); nx = len(np.unique(r[:, 0]))
                    out[n] = (r.reshape(-1, nx, 2), np.float32(v["pos"]).reshape(-1, nx, 2))
                return out

            async def pts(s, items):
                """items = [[x, y, 層の名前]] の、今の姿での位置"""
                return np.float32(await pg.ev("(()=>{const p=window.__kfq.dfm,S=p._frameState();return %s.map(([x,y,n])=>{const o=[0,0];p._deformPoint(x,y,p.byName[n].cfg,S,o);return [o[0],o[1]]})})()" % json.dumps(items)))
            alphas = {}

            def alpha_at(name):
                if name not in alphas:
                    L = next(l for l in M if l["name"] == name)
                    b = kf_cdp_image(L["file"], _rev(a))
                    alphas[name] = (np.asarray(b.convert("RGBA"))[..., 3], L["x"], L["y"])
                A, x0, y0 = alphas[name]
                return lambda x, y: A[np.clip((y - y0).astype(int), 0, A.shape[0] - 1), np.clip((x - x0).astype(int), 0, A.shape[1] - 1)]
            for s in sides:
                sg = 1 if s == "r" else -1; Pn = "arm" + s.upper() + "_"; J = rig["arms"][s]
                up, fo, rim = f"arm_upper-{s}", f"arm_fore-{s}", f"arm_rim-{s}"
                sleeves = [up, fo]
                Sx, Sy = J["shoulder"]
                worst = {"pit": 0, "top": 0, "notch": 0, "flipS": 0}
                for ang in range(45, 151, 15):
                    await pg.pose("dfm", {Pn + "shoulder": ang, Pn + "elbow": 0})
                    P = await pts(s, [[Sx, Sy, up], [J["elbow"][0], J["elbow"][1], up]])
                    S0, E0 = P[0], P[1]; d = (E0 - S0) / np.linalg.norm(E0 - S0); L = float(np.linalg.norm(E0 - S0))
                    nout = np.float32([-d[1], d[0]]) * sg                       # 外(上)の向き
                    box = [Sx - 300, Sy - 260, 600, 560]; org = np.float32(box[:2])
                    U = await mask(sleeves + ["topwear"], box); Sl = await mask(sleeves, box)
                    # 上の縁(袖だけ)
                    top, _, _ = _edge_rough(Sl, S0 - org, d, nout, (30, L - 20), SC)
                    # 切れ込み: 影絵を半径 8px で「閉じる」と埋まる地(細い切れ目)の広さ。肩の点から 110px の中の、腕の軸より上の側だけ
                    YY, XX = np.mgrid[0:U.shape[0], 0:U.shape[1]]; sp = (S0 - org) * SC
                    near = (np.hypot(XX - sp[0], YY - sp[1]) <= 110 * SC) & (((XX - sp[0]) * nout[0] + (YY - sp[1]) * nout[1]) > 0)
                    st = np.hypot(*np.mgrid[-8 * SC:8 * SC + 1, -8 * SC:8 * SC + 1]) <= 8 * SC
                    Ub = np.pad(U >= 0.5, 8 * SC + 2)
                    closed = ndi.binary_erosion(ndi.binary_dilation(Ub, st), st)[8 * SC + 2:-8 * SC - 2, 8 * SC + 2:-8 * SC - 2]
                    slit = closed & (U < 0.5) & near
                    notch = float(slit.sum()) / SC ** 2
                    # 脇の段
                    bg = U < 0.5; pit = 0.0
                    lab, _ = ndi.label(bg); down = np.float32([0, 1]); seed = None
                    for r in (150, 200, 250):
                        a0 = np.arctan2(d[0] * down[1] - d[1] * down[0], d @ down)        # 腕の向き → 下 の角度
                        cand = []
                        for f in np.linspace(0, 1, 60):
                            c, sn = np.cos(a0 * f), np.sin(a0 * f); v = np.float32([d[0] * c - d[1] * sn, d[0] * sn + d[1] * c])
                            q = ((S0 - org + v * r) * SC).astype(int)
                            if 0 <= q[0] < bg.shape[1] and 0 <= q[1] < bg.shape[0] and bg[q[1], q[0]]: cand.append(q)
                        if cand: seed = cand[len(cand) // 2]; break
                    if seed is not None:
                        Wg = lab == lab[seed[1], seed[0]]
                        ys, xs = np.nonzero(Wg); sp = (S0 - org) * SC
                        k = np.argmin((xs - sp[0]) ** 2 + (ys - sp[1]) ** 2); apex = np.float32([xs[k], ys[k]])
                        YY, XX = np.mgrid[0:bg.shape[0], 0:bg.shape[1]]
                        disc = np.hypot(XX - apex[0], YY - apex[1])
                        Wd = Wg & (disc <= 45 * SC)
                        py, px = np.nonzero(Wd & ~ndi.binary_erosion(Wd))
                        if len(px) > 10:
                            hull = ConvexHull(np.c_[px, py]); poly = [(float(px[i]), float(py[i])) for i in hull.vertices]
                            im = Image.new("L", (bg.shape[1], bg.shape[0]), 0); ImageDraw.Draw(im).polygon(poly, fill=1)
                            lack = (np.asarray(im) > 0) & ~Wg & (disc <= 38 * SC)
                            if lack.any(): pit = float(ndi.distance_transform_edt(~Wg)[lack].max()) / SC
                            if a.debug:          # 測った所の絵: 灰 = 袖 + 胴・青 = 脇のすき間・赤 = はみ出し(段)・緑 = 切れ込み
                                dbg = np.uint8(np.dstack([U * 90 + 60] * 3)); dbg[Wd] = (90, 140, 255); dbg[lack] = (255, 40, 40); dbg[slit] = (0, 255, 0)
                                Path(a.debug).mkdir(parents=True, exist_ok=True); Image.fromarray(dbg).save(Path(a.debug) / f"deform_{s}_{ang}.png")
                    ms = await meshes([up])
                    fl = _flips(*ms[up], alpha_at(up))
                    rows.append(f"  {s} 肩 {ang:3d}°: 脇の段 {pit:4.1f}px・上の縁 {top:4.2f}px・切れ込み {notch:4.0f}px²・裏返り {fl}")
                    for k_, v_ in (("pit", pit), ("top", top), ("notch", notch), ("flipS", fl)):
                        worst[k_] = max(worst[k_], v_)
                        if k_ in DEFORM_MAX and v_ > DEFORM_MAX[k_]: bad.append(f"{s} 肩 {ang}° {k_} {v_:.1f}")
                # 縁取りの絵の外の縁: 濃い画素のすぐ隣が透明(1px で 0 → 濃い)になっている所の割合。大きい = 縁が階段(曲げた前腕の縁がギザギザに見える)
                if any(l["name"] == rim for l in M):
                    A = alpha_at(rim); Ar = alphas[rim][0].astype(np.float32)
                    solid = Ar > 128; edge_ = solid & ndi.binary_dilation(Ar <= 128, structure=ndi.generate_binary_structure(2, 1))
                    hard = solid & ndi.binary_dilation(Ar < 10, structure=ndi.generate_binary_structure(2, 1))
                    rh = float(hard.sum()) / max(1, int(edge_.sum()))
                    rows.append(f"{s} 縁取りの絵の外の縁の階段(1px で透明 → 濃い の割合): {rh:.2f}")
                    if rh > DEFORM_MAX["rim"]: bad.append(f"{s} 縁取りの階段 {rh:.2f}")
                rows.append(f"{s} 肩(45〜150°)いちばん悪い値: 脇の段 {worst['pit']:.1f}px・上の縁 {worst['top']:.2f}px・切れ込み {worst['notch']:.0f}px²・裏返り {worst['flipS']}")
                for name, pose in ([] if a.no_acts else acts):
                    await pg.pose("dfm", {})
                    await pg.ev("(()=>{const p=window.__kfq.dfm;p.auto=true;p.releaseAll();for(let i=0;i<20;i++){p.lookAt(null);p.update(1/30)}p.playAct(%s,%s,%s);return 1})()" % (json.dumps(name), json.dumps(s), json.dumps(pose)))
                    wf, at_f, seen = 0, None, False
                    for f in range(1, 150):
                        v = await pg.ev("(()=>{const p=window.__kfq.dfm;p.releaseAll();p.lookAt(null);p.update(1/30);p.render();const v=p._frameState().v;return [v[%s],v[%s],v[%s]]})()" % (json.dumps(Pn + "shoulder"), json.dumps(Pn + "elbow"), json.dumps(Pn + "cover")))
                        if abs(v[0]) + abs(v[1]) < 12:
                            if seen: break
                            continue
                        seen = True
                        ms = await meshes(sleeves)
                        fl = sum(_flips(*ms[n], alpha_at(n)) for n in sleeves)
                        if fl > wf: wf, at_f = fl, f
                    rows.append(f"{s} 仕草 {name}{'/' + pose if pose else ''}: 袖の網の裏返り 最大 {wf}({at_f} コマ目)")
                    if wf > DEFORM_MAX["flipA"]: bad.append(f"{s} {name}/{pose} 裏返り {wf}")
        return rows, bad
    rows, bad = asyncio.run(run())
    print("\n".join(rows))
    M_ = DEFORM_MAX
    print(f"deform: 外れ {len(bad)} 個(合格の線: 脇の段 {M_['pit']}px・上の縁 {M_['top']}px・肩の裏返り {M_['flipS']}・縁取りの階段 {M_['rim']}・仕草の裏返り {M_['flipA']})")
    for b in bad[:20]: print("   " + b)
    return 1 if bad else 0


def kf_cdp_image(file, rev):
    """層の絵(版 rev の物。None = 作業ツリー)"""
    import io, subprocess
    if rev:
        b = subprocess.run(["git", "-C", str(ROOT), "show", f"{rev}:{MODEL.relative_to(ROOT)}/{file}"], capture_output=True)
        if b.returncode == 0: return Image.open(io.BytesIO(b.stdout))
    return Image.open(MODEL / file)


async def fit_elbow(cover, R, Pn, ref, side, layers, free):
    """肘の見本にいちばん合うリグの姿を探す(服 + 手の形の重なりがいちばん大きい所。粗く → 細かく)。
    free = True: 肩・肘・前腕の縮み short・上腕の縮み lift の 4 つを探す(自動の縮みを測る時) / False: 肩・肘だけ"""
    async def score(Q):
        g = await cover(Q, layers)
        A, B = ref & side, g & side
        return (A & B).sum() / max(1, (A | B).sum())
    nom = R.get("nominal", 90); best = (-1, None)
    S0 = (0.0, 0.25, 0.5, 0.7) if free else (0.0,); L0 = (0.0, 0.2, 0.4) if free else (0.0,)
    for sa in (0, 12, 24):
        for ea in range(max(0, nom - 30), min(160, nom + 30) + 1, 15):
            for st in S0:
                for lf in L0:
                    Q = {Pn + "shoulder": sa, Pn + "elbow": ea, Pn + "short": st, Pn + "lift": lf}
                    v = await score(Q)
                    if v > best[0]: best = (v, Q)
    q = best[1]
    for sa in (q[Pn + "shoulder"] - 6, q[Pn + "shoulder"], q[Pn + "shoulder"] + 6):
        for ea in (q[Pn + "elbow"] - 7, q[Pn + "elbow"], q[Pn + "elbow"] + 7):
            for st in ((max(0, q[Pn + "short"] - 0.12), q[Pn + "short"], min(0.8, q[Pn + "short"] + 0.12)) if free else (0.0,)):
                for lf in ((max(0, q[Pn + "lift"] - 0.1), q[Pn + "lift"], min(0.6, q[Pn + "lift"] + 0.1)) if free else (0.0,)):
                    Q = {Pn + "shoulder": sa, Pn + "elbow": min(160, max(0, ea)), Pn + "short": st, Pn + "lift": lf}
                    v = await score(Q)
                    if v > best[0]: best = (v, Q)
    return best[1], best[0]


def bend(a):
    """肘を曲げた見本(arms.src.json の refs のうち joint = elbow)から、肘の角度ごとの「前腕の縮み short・上腕の縮み lift」を測って
    rig.json の arms.<側>.bend に書く(runtime/arms.js が肘の角度から自動で足す)。見本ごとに、肩・肘・short・lift を探して、
    服 + 手の形がいちばん重なる姿を取る。見本の無い側は反対側と同じ値"""
    import asyncio
    Page = _page()
    C = cfg_load(); rig = json.loads((MODEL / "rig.json").read_text())
    YY, XX = np.mgrid[0:VIEW[3], 0:VIEW[2]]
    MX, MY = XX + VIEW[0], YY + VIEW[1]

    async def run():
        out = {}
        async with Page() as pg:
            await pg.puppet("now", None)
            await pg.ev("(()=>{const p=window.__kfq.now;for(const s of ['r','l'])delete p.rig.arms[s].bend;return 1})()")

            async def cover(P, names):
                await pg.pose("now", P, pre=only_js(names))
                c = np.asarray(await pg.shot_view("now", VIEW))[..., 3] >= 128
                await pg.ev(RESTORE_JS); return c
            for R in C.get("refs", []):
                if R.get("joint") != "elbow": continue
                s = R["side"]; Pn = "arm" + s.upper() + "_"
                rc, rh = ref_masks(warp_view(R["file"], C["reg"]["refs"][R["file"]]), s)
                side = (MX < 470) if s == "r" else (MX > 490)
                side &= ~((MY >= 950) & ((MX > 150) if s == "r" else (MX < W - 150)))
                layers = ["topwear"] + [f"arm_{k}-{s}" for k in ("upper", "fore")] + [f"hand_rest-{s}"]
                Q, v = await fit_elbow(cover, R, Pn, rc | rh, side, layers, free=True)
                print(f"{R['file'].split('/')[-1]}: 肩 {Q[Pn + 'shoulder']:.0f}°・肘 {Q[Pn + 'elbow']:.0f}°・前腕の縮み {Q[Pn + 'short']:.2f}・上腕の縮み {Q[Pn + 'lift']:.2f}(重なり {v:.3f})")
                out.setdefault(s, []).append((Q[Pn + "elbow"], Q[Pn + "short"], Q[Pn + "lift"]))
        return out
    out = asyncio.run(run())
    src = next(iter(out), None)
    for s in SIDES:
        keys = sorted(out.get(s) or out.get(src) or [])
        if not keys: continue
        ang = [0] + [k[0] for k in keys] + ([160] if keys[-1][0] < 160 else [])
        sh = [0] + [k[1] for k in keys] + ([keys[-1][1]] if keys[-1][0] < 160 else [])
        lf = [0] + [k[2] for k in keys] + ([keys[-1][2]] if keys[-1][0] < 160 else [])
        rig["arms"][s]["bend"] = {"angle": [round(float(v), 1) for v in ang], "short": [round(float(v), 3) for v in sh], "lift": [round(float(v), 3) for v in lf]}
    rig["_armBendDoc"] = ("arms.<側>.bend = 肘の角度ごとの、前腕の縮み short・上腕の縮み lift(F39。道具 kf_arms.py bend が肘を曲げた見本から測って書く)。"
                          "肘を曲げると自動で足す(前腕が手前へ来て短く見える・深く曲げると肘が上がって見える)。身振りの型で short を書かなくても、手が体の近くを通る")
    (MODEL / "rig.json").write_text(json.dumps(rig, ensure_ascii=False, indent=1) + "\n")


def refs(a):
    """角度ごとの見本(arms.src.json の refs。生成した絵)と、今の腕を同じ角度にした姿を比べて数字にする。
    見本の腕の角度 = 肩の点から手の真ん中への向きが、下ろした姿から何度回ったか。リグの肩をその角度にして(肘・手首は 0)、
    服の輪郭の重なり・輪郭のずれ・見本にあってリグに無い所(脇の布など)・その逆・肩の上の線の高さ・手の位置を出す。
    --out 絵 で、リグの絵に見本の輪郭(赤)・足りない所(青)・余る所(黄)を重ねた絵を出す"""
    import asyncio
    Page = _page()
    C = cfg_load(); rig = json.loads((MODEL / "rig.json").read_text())
    cloth_layers = ["topwear"] + [f"arm_{k}-{s}" for k in ("upper", "fore") for s in SIDES]
    YY, XX = np.mgrid[0:VIEW[3], 0:VIEW[2]]
    MX, MY = XX + VIEW[0], YY + VIEW[1]                                        # モデルの座標

    async def run():
        rows, sheets, prow = [], [], []
        async with Page() as pg:
            await pg.puppet("now", _rev(a))

            async def cover(P, names):
                await pg.pose("now", P, pre=only_js(names))
                c = np.asarray(await pg.shot_view("now", VIEW))[..., 3] >= 128
                await pg.ev(RESTORE_JS)
                return c
            for R in C.get("refs", []):
                s = R["side"]; Pn = "arm" + s.upper() + "_"; J = rig["arms"][s]; sh = np.float32(J["shoulder"])
                rgb = warp_view(R["file"], C["reg"]["refs"][R["file"]])
                rc, rh = ref_masks(rgb, s, pose=R.get("joint") == "pose")
                if not rh.any():
                    rows.append((R["file"], None)); continue
                if R.get("joint") == "pose":
                    # 身振りの止めた姿のお手本: 今の型の止めた姿と比べる。さらに、リグの 肩・肘・手首・前腕の縮み・上腕の縮み を探して、
                    # お手本にいちばん重なる姿も出す(型をどう直せばいいかがわかる)
                    hl = [f"hand_{'open' if R['hand'] > 0 else 'peace'}-{s}"]
                    side0 = ((MX < 470) if s == "r" else (MX > 490)) & (MY < 950)
                    A = (rc | rh) & side0
                    G = rig["gestures"][R["gesture"]]
                    v = await pg.ev("(()=>{const p=window.__kfq.now;p.gest.list=[];p.gest.vals={};p.gest.play(%s);const v=p.gest.step(%f);p.gest.list=[];p.gest.vals={};return v})()" % (json.dumps(R["gesture"]), (G["up"] + G["release"]) / 2))
                    hold = {k: round(float(x), 2) for k, x in v.items() if k.startswith(Pn)}
                    for k in ("shoulder", "elbow", "wrist", "short", "lift"): hold.setdefault(Pn + k, 0.0)
                    hold[Pn + "hand"] = R["hand"]
                    cen = lambda m: np.float32(ndi.center_of_mass(m)[::-1]) + VIEW[:2]

                    async def measure(Q):
                        g = await cover(Q, cloth_layers); h = await cover(Q, hl)
                        B = (g | h) & side0
                        o = dict(iou=(A & B).sum() / max(1, (A | B).sum()), hand=(cen(h) - cen(rh)) if h.any() else np.float32([999, 999]),
                                 size=float(np.sqrt(h.sum() / max(1, rh.sum()))), g=g, h=h)
                        # 袖の外の端(行ごと。肩の点の 40・120・200・280px 下): リグ − 見本(+ = リグの方が外へ出ている)
                        e = []
                        for dy in (40, 120, 200, 280):
                            y = int(sh[1] + dy - VIEW[1])
                            xa, xb = np.where(rc[y] & side0[y])[0], np.where(g[y] & side0[y])[0]
                            e.append(float((xa.min() - xb.min()) if s == "r" else (xb.max() - xa.max())) if len(xa) and len(xb) else float("nan"))
                        o["edge"] = e
                        return o

                    async def iou_of(Q):
                        g = await cover(Q, cloth_layers + hl)
                        B = g & side0
                        return (A & B).sum() / max(1, (A | B).sum())
                    best, bv = dict(hold), await iou_of(hold)
                    # まず粗い格子で全部の組を見る(1 つずつ動かすだけだと、肩と上腕の縮みのように一緒に動かさないと良くならない所で止まる)
                    for sa in (0, 10, 20, 30, 40):
                        for ea in (130, 145, 160, 175):
                            for lf in (0, .15, .3, .45):
                                for st in (0, .15, .3, .45):
                                    Q = dict(hold); Q.update({Pn + "shoulder": sa, Pn + "elbow": ea, Pn + "lift": lf, Pn + "short": st})
                                    val = await iou_of(Q)
                                    if val > bv + 1e-4: best, bv = Q, val
                    b0 = dict(best)
                    grid = {"shoulder": [b0[Pn + "shoulder"] + d for d in (-6, -3, 3, 6)], "elbow": [min(175, b0[Pn + "elbow"] + d) for d in (-8, -4, 4, 8)],
                            "wrist": range(-30, 31, 10), "short": [max(0, b0[Pn + "short"] + d) for d in (-.08, .08)], "lift": [max(0, min(.6, b0[Pn + "lift"] + d)) for d in (-.08, .08)]}
                    for _ in range(2):
                        for k, vals in grid.items():
                            for x in vals:
                                Q = dict(best); Q[Pn + k] = x
                                val = await iou_of(Q)
                                if val > bv + 1e-4: best, bv = Q, val
                    m0, m1 = await measure(hold), await measure(best)
                    fmt = lambda Q: "肩 %.0f°・肘 %.0f°・手首 %.0f°・前腕の縮み %.2f・上腕の縮み %.2f" % tuple(Q[Pn + k] for k in ("shoulder", "elbow", "wrist", "short", "lift"))
                    prow.append((R["file"].split("/")[-1], fmt(hold), m0, fmt(best), m1))
                    if a.out:
                        tiles = [rgb]
                        for Q, m in ((hold, m0), (best, m1)):
                            await pg.pose("now", Q)
                            im = np.asarray((await pg.shot_view("now", VIEW, bg=(1, 1, 1, 1))).convert("RGB"), np.float32).copy()
                            edge = (rc | rh); im[ndi.binary_dilation(edge ^ ndi.binary_erosion(edge), iterations=1)] = (255, 0, 0)
                            tiles.append(im)
                        x0, x1 = (700, 1500) if s == "r" else (VIEW[2] - 1500 + 40, VIEW[2] - 700 + 40)
                        sheets.append((np.hstack([t[720:1640, x0:x1] for t in tiles]), f"{R['gesture']}: 左=お手本 中=今の型の止めた姿 右=いちばん合う姿(赤=お手本の輪郭)"))
                    continue
                hands = [f"hand_rest-{s}"]
                h0 = await cover({}, hands)
                c0 = np.float32(ndi.center_of_mass(h0)[::-1]) + VIEW[:2]
                c1 = np.float32(ndi.center_of_mass(rh)[::-1]) + VIEW[:2]
                v0, v1 = c0 - sh, c1 - sh
                ang = float(np.degrees(np.arctan2(v0[0] * v1[1] - v0[1] * v1[0], v0 @ v1))) * (1 if s == "r" else -1)
                P = {Pn + "shoulder": ang}
                side0 = (MX < 470) if s == "r" else (MX > 490)
                side0 &= ~((MY >= 950) & ((MX > 150) if s == "r" else (MX < W - 150)))
                if R.get("joint") == "elbow":
                    # 肘の見本: リグの 肩・肘 を探して、いちばん合う姿で比べる(前腕・上腕の縮みは、rig.json の bend が肘の角度から自動で足す)
                    P, _ = await fit_elbow(cover, R, Pn, rc | rh, side0, cloth_layers + hands, free=False)
                    ang = P[Pn + "elbow"]
                gc = await cover(P, cloth_layers); gh = await cover(P, hands)
                side = (MX < 470) if s == "r" else (MX > 490)                   # 動かした腕の側だけ比べる
                side &= ~((MY >= 950) & ((MX > 150) if s == "r" else (MX < W - 150)))   # 画面の下(950 行より下)の胴は、モデルに絵が無いので比べない
                A, B = rc & side, gc & side
                iou = (A & B).sum() / max(1, (A | B).sum())
                dB = ndi.distance_transform_edt(~(B ^ ndi.binary_erosion(B)))   # リグの輪郭までの距離
                dA = ndi.distance_transform_edt(~(A ^ ndi.binary_erosion(A)))
                ea, eb = (A ^ ndi.binary_erosion(A)) & side, (B ^ ndi.binary_erosion(B)) & side
                d_ref, d_rig = dB[ea], dA[eb]
                miss, extra = A & ~ndi.binary_dilation(B, iterations=3), B & ~ndi.binary_dilation(A, iterations=3)
                gcen = np.float32(ndi.center_of_mass(gh)[::-1]) + VIEW[:2]

                def pit(m):
                    """脇(腕の下の線と胴の横の線が出会う角): 服の形のへこみ(凸包との差)のいちばん深い点。肩より下・腕の下の側だけ"""
                    import cv2
                    pts = cv2.findNonZero(m.astype(np.uint8))
                    hull = np.zeros(m.shape, np.uint8); cv2.fillConvexPoly(hull, cv2.convexHull(pts), 1)
                    dent = (hull > 0) & ~m & (MY > sh[1] - 20)
                    lab, n = ndi.label(dent)
                    if not n: return np.float32([np.nan, np.nan])
                    big = lab == (1 + int(np.argmax(ndi.sum(dent, lab, range(1, n + 1)))))
                    depth = ndi.distance_transform_edt(hull > 0) * big
                    y, x = np.unravel_index(int(depth.argmax()), depth.shape)
                    return np.float32([x + VIEW[0], y + VIEW[1]])

                def width(m, c, t):
                    """腕の太さ: 肩の点から手の真ん中へ t(0〜1)進んだ所で、腕の向きに直角に服を横切る長さ"""
                    v = c - sh; L = np.linalg.norm(v); u = v / L; nrm = np.float32([-u[1], u[0]]); q = sh + v * t
                    k = np.arange(-260, 261)
                    xs = np.round(q[0] + nrm[0] * k - VIEW[0]).astype(int); ys = np.round(q[1] + nrm[1] * k - VIEW[1]).astype(int)
                    on = m[np.clip(ys, 0, VIEW[3] - 1), np.clip(xs, 0, VIEW[2] - 1)]
                    i = 260                                                # 真ん中から、服が切れる所まで両側へ
                    lo = hi = i
                    while lo > 0 and on[lo - 1]: lo -= 1
                    while hi < len(on) - 1 and on[hi + 1]: hi += 1
                    return float(hi - lo + 1) if on[i] else 0.0
                pa, pb = pit(A), pit(B)
                rows.append((R["file"].split("/")[-1] + ("" if R.get("joint") != "elbow" else f"(肩 {P[Pn + 'shoulder']:.0f}°)"), dict(ang=ang, iou=iou, ref_mean=d_ref.mean(), ref_p95=np.percentile(d_ref, 95), ref_max=d_ref.max(),
                             rig_p95=np.percentile(d_rig, 95), miss=int(miss.sum()), extra=int(extra.sum()), pit=(pa - sh, pb - sh),
                             w=[(width(rc, c1, t), width(gc, gcen, t)) for t in (0.25, 0.5, 0.75)],
                             hand=float(np.hypot(*(gcen - c1))), length=float(np.linalg.norm(v1) / np.linalg.norm(gcen - sh)))))
                if a.out:
                    await pg.pose("now", P)
                    im = np.asarray((await pg.shot_view("now", VIEW, bg=(1, 1, 1, 1))).convert("RGB"), np.float32)
                    im[miss] = im[miss] * 0.4 + np.float32([40, 90, 255]) * 0.6
                    im[extra] = im[extra] * 0.4 + np.float32([255, 220, 0]) * 0.6
                    im[ndi.binary_dilation(rc ^ ndi.binary_erosion(rc), iterations=1)] = (255, 0, 0)
                    x0, x1 = (0, 1300) if s == "r" else (VIEW[2] - 1300, VIEW[2])
                    sheets.append((np.hstack([rgb[:, x0:x1], im[:, x0:x1]]), f"{R['file'].split('/')[-1]}  {ang:.0f} 度"))
        return rows, sheets, prow
    rows, sheets, prow = asyncio.run(run())
    if prow:
        print("| お手本 | 姿 | 服と手の重なり(IoU) | 手の位置のずれ(横, 縦)px | 手の大きさ リグ ÷ お手本 | 袖の外の端 リグ − お手本(肩の 40・120・200・280px 下。+ = 外へ出ている)px |")
        print("|---|---|---|---|---|---|")
        for f, t0, m0, t1, m1 in prow:
            for t, m, lab in ((t0, m0, "今の型の止めた姿"), (t1, m1, "いちばん合う姿")):
                print(f"| {f} | {lab}: {t} | {m['iou']:.3f} | ({m['hand'][0]:+.0f}, {m['hand'][1]:+.0f}) | {m['size']:.2f} | " + "・".join(f"{x:+.0f}" for x in m["edge"]) + " |")
    print("| 見本 | 腕の角度 | 服の重なり(IoU) | 見本の輪郭 → リグ 平均 / 95% / 最大 px | リグの輪郭 → 見本 95% px | 足りない px²(見本にあってリグに無い) | 余る px² | 脇の位置(肩の点から。見本 / リグ) | 腕の太さ 1/4・1/2・3/4 の所(見本 / リグ)px | 腕の長さ 見本 ÷ リグ |")
    print("|---|---|---|---|---|---|---|---|---|---|")
    for f, r in rows:
        if r is None: print(f"| {f} | 手が拾えない | | | | | | | | |"); continue
        pa, pb = r["pit"]
        print(f"| {f} | {r['ang']:.1f}° | {r['iou']:.3f} | {r['ref_mean']:.1f} / {r['ref_p95']:.1f} / {r['ref_max']:.0f} | {r['rig_p95']:.1f} | {r['miss']} | {r['extra']} | "
              f"({pa[0]:+.0f},{pa[1]:+.0f}) / ({pb[0]:+.0f},{pb[1]:+.0f}) | " + "・".join(f"{x:.0f}/{y:.0f}" for x, y in r["w"]) + f" | {r['length']:.3f} |")
    if a.out and sheets:
        from PIL import ImageDraw, ImageFont
        hs = [Image.fromarray(np.uint8(x)).resize((x.shape[1] // 2, x.shape[0] // 2), Image.LANCZOS) for x, _ in sheets]
        o = Image.new("RGB", (max(h.width for h in hs), sum(h.height for h in hs)), "white"); y = 0
        f = ImageFont.truetype("/System/Library/Fonts/ヒラギノ角ゴシック W6.ttc", 28)
        for h, (_, t) in zip(hs, sheets):
            o.paste(h, (0, y)); ImageDraw.Draw(o).text((16, y + 12), t + " 左=見本 右=リグ(赤=見本の輪郭 青=足りない 黄=余る)", fill=(0, 0, 0), font=f); y += h.height
        o.save(a.out)
    return 0


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("register")
    p = sub.add_parser("cut"); p.add_argument("--debug")
    p = sub.add_parser("rest"); p.add_argument("--rev", default="work"); p.add_argument("--out")
    p = sub.add_parser("seams"); p.add_argument("--rev", default="work")
    p.add_argument("--only", nargs="+", help="点検そのものの確かめ用: このレイヤーだけ描く(例: arm_fore-r だけ → すき間が出るはず)")
    p.add_argument("--selftest", action="store_true", help="片方の部品を消して流し、外れが出ることを確かめる")
    p = sub.add_parser("frames"); p.add_argument("--rev", default="work"); p.add_argument("--out", help="コマの絵の置き場所(NAME が身振りの名前に替わる)")
    p = sub.add_parser("refs"); p.add_argument("--rev", default="work"); p.add_argument("--out")
    sub.add_parser("shape"); sub.add_parser("bend"); sub.add_parser("shapefine"); sub.add_parser("rim")
    p = sub.add_parser("deform"); p.add_argument("--rev", default="work"); p.add_argument("--side", default="r,l"); p.add_argument("--debug", help="測った所の絵を置くフォルダ"); p.add_argument("--no-acts", action="store_true", help="仕草は流さない(肩だけ)")
    p = sub.add_parser("hand", help="手の絵を 1 枚足す(口を隠す手など)"); p.add_argument("--name", required=True); p.add_argument("--art", required=True); p.add_argument("--side", default="r"); p.add_argument("--after", required=True); p.add_argument("--height", type=float); p.add_argument("--cell", type=int, nargs=4)
    a = ap.parse_args()
    sys.exit({"register": register, "cut": cut, "rest": rest, "seams": seams, "frames": frames, "refs": refs, "shape": shape, "bend": bend, "hand": hand, "shapefine": shapefine, "deform": deform, "rim": rim}[a.cmd](a) or 0)


if __name__ == "__main__":
    main()
