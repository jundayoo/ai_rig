"""肘の重なりの見せ方(試作 3 案。じゅん 2026-11-27「腕の切れ目はもっといい感じにできないの?」): 肘の当て布(kf_elbowcap.py)の上に足す絵を作る。
rig.json の armFx.elbowLook(名前の並び。無ければ今までの絵のまま)で切り替える。レイヤーは arm.look = 名前(並びにある時だけ出る)・arm.unlook = 名前(並びにある時は消す)。

  shadow  arm_foreshadow-<側>  前腕の袖の形をぼかした影。上腕の袖と胴の上にだけ落とす(arm.onto = ステンシルで切る。髪や背景は暗くしない)。いつもの場所(前腕の袖の直前)に描く
  soft    arm_elbowsoft-<側>・arm_rimsoft-<側>   当て布と縁取りの作り直し: 縁取りは、肘を横切る線を消した物(前の arm_rim は unlook で消す)。当て布は 模様を「まわりの布の色で埋めた」絵(無地の 1 色で塗らない = 布の陰影が残る)を、肘の線から手首の側へ弧の形でなだらかに消す
                              (まっすぐな縁の線が出ない)。前の当て布 arm_elbowcap は unlook で消す
  crease  arm_elbowcrease<n|p>-<側>  肘の内側(折れ目の谷)から出る、先の細くなるしわの線 2 本と、線の下のやわらかい陰。n = 肘を体の前へ曲げた時(角度が −)・p = 外へ曲げた時(+)。arm.bend [a0, a1] で出る

使い方: AI_RIG_MODEL=ai6 uv run -q --with pillow --with numpy --with scipy --with opencv-python-headless python tools/kf_elbowlook.py [--only shadow,soft,crease]
先に kf_elbowcap.py を流してあること。何度流しても同じ(絵は arm_upper + arm_fore を重ねた 1 枚の袖から作る)。"""
import sys, os, json, argparse
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import scipy.ndimage as ndi
from PIL import Image, ImageDraw
import kf_arms as K

ap = argparse.ArgumentParser(); ap.add_argument("--only", default="shadow,soft,crease"); a = ap.parse_args()
ONLY = a.only.split(",")
MODEL = K.MODEL
m = json.loads((MODEL / "model.json").read_text()); rig = json.loads((MODEL / "rig.json").read_text())
YY, XX = np.mgrid[0:K.HX, 0:K.W].astype(np.float32)
SS = 4          # しわの線を描く時の拡大


def put(name, file, im, cfg, before=None, after=None, z=0):
    """レイヤーを足す(あれば絵と設定だけ書き直す)。並びの最後に足し(途中に入れると golden の「何番目のレイヤー」がずれる)、描く場所は arm.before / arm.after(そのレイヤーのすぐ前 / 後)で決める"""
    L = next((l for l in m["layers"] if l["name"] == name), None)
    if L is None:
        L = {"name": name, "file": file, "visible": True, "opacity": 1.0}; m["layers"].append(L)
    L.update(K.crop_save(im, file, pad=10))
    cfg["arm"].update({"before": before} if before else {"after": after}); cfg["arm"]["z"] = z
    rig["layers"][name] = cfg
    print(name, L["x"], L["y"], L["w"], L["h"])


def stroke(img, pts, w0, w1, col):
    """先の細くなる線(pts = 作業用キャンバスの座標の折れ線。太さ w0 → w1)。img = SS 倍の RGBA"""
    d = ImageDraw.Draw(img); P = np.float32(pts) * SS; n = len(P)
    for i in range(n):
        t = i / (n - 1); r = (w0 + (w1 - w0) * t) * SS / 2
        d.ellipse([P[i][0] - r, P[i][1] - r, P[i][0] + r, P[i][1] + r], fill=col)


def curve(p0, p1, p2, n=160):
    t = np.linspace(0, 1, n)[:, None]
    return (1 - t) ** 2 * np.float32(p0) + 2 * t * (1 - t) * np.float32(p1) + t ** 2 * np.float32(p2)


for s in ("r", "l"):
    J = rig["arms"][s]; el, wr = np.float32(J["elbow"]), np.float32(J["wrist"]); sg = 1 if s == "r" else -1
    base = {k: v for k, v in rig["layers"][f"arm_fore-{s}"].items() if k != "arm"}
    arm = K.over(K.layer_canvas(f"arm_upper-{s}"), K.layer_canvas(f"arm_fore-{s}"))
    fore = K.layer_canvas(f"arm_fore-{s}"); cap = K.layer_canvas(f"arm_elbowcap-{s}")
    f = (wr - el) / np.linalg.norm(wr - el); nrm = np.float32([f[1], -f[0]]) * sg          # nrm = 前腕の軸に直角で、胴の側が +
    se = (XX - el[0]) * f[0] + (YY - el[1]) * f[1]; sn = (XX - el[0]) * nrm[0] + (YY - el[1]) * nrm[1]
    d = np.hypot(XX - el[0], YY - el[1])
    fa = np.maximum(fore[..., 3], cap[..., 3]) / 255
    line = (np.abs(se - 6) < 1.5) & (fa > 0.5)
    hi, lo = float(sn[line].max()), float(sn[line].min())          # 肘のすぐ先の、袖の両側の縁(胴の側 hi・外の側 lo)
    r = float(d[(np.abs(se) < 1) & (arm[..., 3] > 127)].max()) + 4          # kf_elbowcap.py と同じ半径
    P = lambda e, n_: el + f * e + nrm * n_          # (肘から手首へ px, 胴の側へ px)→ キャンバスの座標

    if "shadow" in ONLY:
        # 影: 前腕の袖の形を 5px 太らせて、ぼかす。前腕と同じ動き。色は服の影の色(濃い紺)
        sil = ndi.binary_dilation(fa > 0.5, iterations=5).astype(np.float32)
        al = np.clip(ndi.gaussian_filter(sil, 6) * 1.15, 0, 1) * 0.78
        sh = np.zeros_like(arm); sh[..., :3] = (10, 8, 20); sh[..., 3] = al * 255 * (al > 0.012)
        put(f"arm_foreshadow-{s}", f"layers/arm_foreshadow_{s}.png", sh,
            {**base, "arm": {"side": s, "seg": "sleeve", "rigid": "fore", "rim": [55, 95], "look": "shadow", "onto": [f"arm_upper-{s}", "topwear"]}}, before=f"arm_fore-{s}")

    if "soft" in ONLY:
        import cv2
        rgb = np.uint8(np.clip(arm[..., :3], 0, 255)); c = arm[..., :3]
        pat = ((c[..., 2] > 110) & (c[..., 2] - c[..., 0] > 40)) | (K.lum(c) > 120)
        pat = ndi.binary_dilation(pat & (arm[..., 3] > 30), iterations=5) & (d < r + 90)
        y0, y1, x0, x1 = int(el[1] - r - 100), int(el[1] + r + 100), int(el[0] - r - 100), int(el[0] + r + 100)
        fill = rgb.copy(); fill[y0:y1, x0:x1] = cv2.inpaint(rgb[y0:y1, x0:x1], np.uint8(pat[y0:y1, x0:x1]) * 255, 6, cv2.INPAINT_TELEA)
        fill = ndi.gaussian_filter(fill.astype(np.float32), (2, 2, 0)) * pat[..., None] + fill * (1 - pat[..., None])
        # 消し方: 肘の線(se = 0)までは全部。そこから手首の側へ G px かけて消す。真ん中ほど先まで残す(弧。袖の丸みに沿った折れに見える)
        G, BOW = 9.0, 12.0
        u = np.clip((sn - (hi + lo) / 2) / ((hi - lo) / 2), -1, 1)
        t = np.clip((G + BOW * (1 - u * u) - se) / G, 0, 1); t = t * t * (3 - 2 * t)
        so = arm.copy(); so[..., :3] = fill
        so[..., 3] = fa * 255 * t * np.where(se < 0, np.clip((r + 1.5 - d) / 1.5 + 0.5, 0, 1), 1)
        put(f"arm_elbowsoft-{s}", f"layers/arm_elbowsoft_{s}.png", so,
            {**base, "arm": {"side": s, "seg": "sleeve", "rigid": "fore", "rim": [70, 85], "look": "soft"}}, after=f"arm_rim-{s}", z=1)
        rig["layers"][f"arm_elbowcap-{s}"]["arm"]["unlook"] = "soft"
        # 縁取り(arm_rim)の作り直し: 肘の所を横切る線(縁取りの絵の上の端。これが「紙を切った線」に見えていた)を消す。袖の両側の縁の線は残す
        rm = K.layer_canvas(f"arm_rim-{s}")
        side = np.clip((9 - np.minimum(np.abs(sn - hi), np.abs(sn - lo))) / 4, 0, 1)
        t2 = np.clip((se - 8) / 18, 0, 1); t2 = t2 * t2 * (3 - 2 * t2)
        rm[..., 3] *= np.maximum(side * np.clip((se + 14) / 10, 0, 1), t2)
        put(f"arm_rimsoft-{s}", f"layers/arm_rimsoft_{s}.png", rm,
            {**base, "arm": {**{k: v for k, v in rig["layers"][f"arm_rim-{s}"]["arm"].items() if k not in ("unlook", "z")}, "look": "soft"}}, after=f"arm_rim-{s}", z=3)
        rig["layers"][f"arm_rim-{s}"]["arm"]["unlook"] = "soft"

    if "crease" in ONLY:
        hw = (hi - lo) / 2; mid = (hi + lo) / 2
        for tag, side, bend in (("n", 1, [-95, -128]), ("p", -1, [95, 128])):
            # 谷 = 折れ目の内側の縁(side = +1 は胴の側・−1 は外の側)。そこから反対の縁へ向かって、手首の側へふくらむ弧
            e0 = hi if side > 0 else lo; N = lambda k: mid + side * hw * k          # k = 1 が谷の縁・−1 が反対の縁
            img = Image.new("RGBA", (K.W * SS, K.HX * SS), (0, 0, 0, 0))
            dark = (9, 7, 16, 240)
            main = curve(P(2, N(1.0)), P(19, N(0.42)), P(15, N(-0.36)))          # 主の線: 谷から、袖の幅の 2/3 まで。手首の側へふくらむ弧
            sub = curve(P(22, N(1.0)), P(40, N(0.66)), P(47, N(0.2)))            # 手首の側の短いしわ
            # 線の下(肘の丸みの側)に、やわらかい陰の帯(折れた布の奥行き)
            band = Image.new("RGBA", img.size, (0, 0, 0, 0)); stroke(band, main - f * 6, 15, 3, (9, 7, 16, 110))
            bd = np.asarray(band.resize((K.W, K.HX), Image.BILINEAR), np.float32); bd = ndi.gaussian_filter(bd, (4, 4, 0))
            stroke(img, main, 4.4, 0.5, dark); stroke(img, sub, 3.0, 0.4, dark)
            cr = np.asarray(img.resize((K.W, K.HX), Image.LANCZOS), np.float32).copy()
            ca, ba = cr[..., 3:4] / 255, bd[..., 3:4] / 255; oa = ca + ba * (1 - ca)          # 陰の帯の上に線
            cr = np.dstack([np.broadcast_to(np.float32(dark[:3]), cr[..., :3].shape), oa[..., 0] * 255])
            cr[..., 3] *= np.clip(ndi.gaussian_filter(fa, 1.2) * 1.6 - 0.3, 0, 1)          # 袖の外へ出さない
            put(f"arm_elbowcrease{tag}-{s}", f"layers/arm_elbowcrease{tag}_{s}.png", cr,
                {**base, "arm": {"side": s, "seg": "sleeve", "rigid": "fore", "bend": bend, "look": "crease"}}, after=f"arm_rim-{s}", z=2)

rig.setdefault("armFx", {})["_elbowLookDoc"] = ("elbowLook = 肘の重なりの見せ方(名前の並び。無ければ足さない = 前の絵のまま)。shadow = 前腕の袖の影を上腕と胴に落とす / soft = 当て布を、布の陰影を残した絵 + 弧のなだらかな消し方に替える / "
                                                "crease = 肘の内側から出るしわの線。絵は tools/kf_elbowlook.py が作る。レイヤーの arm.look・arm.unlook・arm.onto(その並びのレイヤーの上にだけ描く)・arm.bend [a0, a1](肘の角度。符号つき)・arm.before / arm.after(並びの場所ではなく、そのレイヤーのすぐ前 / 後に描く)・arm.z(その中の順番)")
(MODEL / "model.json").write_text(json.dumps(m, ensure_ascii=False, indent=1) + "\n")
(MODEL / "rig.json").write_text(json.dumps(rig, ensure_ascii=False, indent=1) + "\n")
