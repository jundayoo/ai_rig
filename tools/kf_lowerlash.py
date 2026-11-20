#!/usr/bin/env python3
"""下まつ毛(下まぶたの線と毛先)を、元の 1 枚絵からパーツに起こす道具(F34。じゅん「いつのまにかしたまつ毛が無くなってるけど最初から？w」)。

パーツ分け(目を描き直してもらった時)で、元の絵にあった下まぶたの細い茶色の線と毛先が落ちていた。パーツの目は元の絵と形が少し違うので、
切り抜いてそのまま置くのではなく、「下まぶたの縁に沿った座標」(横 = 目の開きの幅の中の割合、縦 = 縁からの距離)で元の絵から写す。生成 AI は使わない。

  make:  元の絵(keyforms.src.json の refs.original。無ければ refs.front)から下まつ毛を拾い、layers/eyelash_lower.png と model.json の層を書く
  check: 元の絵と、パーツを重ねた絵で、下まぶたの縁の下の帯にある暗い線(肌より暗い・白目でも黒目でもない画素)を数えて比べる。
         決まり: 帯の中の線の画素の数が、元の絵の lowerLash.keep(0.7)〜 over(1.4)倍(外れ = 終了コード 1)。--out で 元の絵 / 層なし / パーツ の拡大

使い方(ai_rig の中で): uv run -q --with pillow --with numpy --with scipy python tools/kf_lowerlash.py make|check [--out 絵.png]
"""
import argparse, json, sys
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage as ndi

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import kf_detect as kd

MODEL = ROOT / "models/ai4"
NAME = "eyelash_lower"
Z = 4          # 元の絵を ai4 の座標の何倍で読むか
BAND = 7       # 縁の下、何 px(ai4)までを下まつ毛として見るか
UP = 1.5       # 縁の上、何 px まで見るか(線は縁の上に半分乗っている)
GAIN = 1.6     # 等倍に縮めた時に薄くなる分の戻し


def _cfg():
    src = json.loads((MODEL / "keyforms.src.json").read_text()); model = json.loads((MODEL / "model.json").read_text()); rig = json.loads((MODEL / "rig.json").read_text())
    return src, model, rig


def _orig(src, z=Z):
    R = src["refs"]; m = R["map"]; f = R.get("original", R["front"])
    return kd.load_ref(ROOT / f, [m[0] * z, m[1] * z, m[2] * z, m[3] * z], size=960 * z).astype(float), kd.load_ref(ROOT / f, m)


def _parts(model, names, z=1):
    cv = Image.new("RGBA", (960, 960), (255, 255, 255, 255))
    for n in names:
        l = next((x for x in model["layers"] if x["name"] == n), None)
        if l: cv.alpha_composite(Image.open(MODEL / l["file"]).convert("RGBA"), (l["x"], l["y"]))
    im = cv.convert("RGB")
    return np.asarray(im.resize((960 * z, 960 * z), Image.BICUBIC) if z != 1 else im).astype(float)


def _opening(a960, z, big):
    """目の開いている所(白目 + 黒目)を、z 倍の絵で。返り値 {L, R}: マスク(z 倍)"""
    import kf_tool
    d = kd.detect(a960.astype(np.uint8)); d["_img"] = a960.astype(np.uint8); out = {}
    for s in "LR":
        m = kf_tool._opening_ref(d, s)
        if z == 1: out[s] = m; continue
        # z 倍では、960 の開きを少し広げた中で、色で拾い直す(白目・白目の影・黒目)
        near = np.asarray(Image.fromarray(ndi.binary_dilation(m, iterations=2)).resize((960 * z, 960 * z), Image.NEAREST))
        r, g, b = big[..., 0], big[..., 1], big[..., 2]; mx, mn = big.max(-1), big.min(-1)
        ok = ((b > 110) & (b - r > 50)) | ((mn > 150) & (mx - mn < 45) & (r - b < 15)) | ((b - r > 25) & (mx < 140))
        mm = ndi.binary_fill_holes(ndi.binary_closing(ndi.binary_opening(near & ok, np.ones((3, 3))), np.ones((9, 9))))
        lab, n = ndi.label(mm); out[s] = lab == (int(np.argmax(ndi.sum(mm, lab, range(1, n + 1)))) + 1)
    return out


def _lower(mask, sm):
    """下まぶたの縁: 列ごとのいちばん下 + 1(なめらかにした小数)。x0, x1(列の範囲), y(x0 からの配列)"""
    xs = np.nonzero(mask.any(0))[0]; x0, x1 = int(xs.min()), int(xs.max()) + 1
    y = np.array([np.nonzero(mask[:, x])[0].max() + 1 for x in range(x0, x1)], float)
    return x0, x1, ndi.gaussian_filter1d(ndi.median_filter(y, 5, mode="nearest"), sm, mode="nearest")


def _linemap(img, mask, z):
    """下まぶたの縁のまわりの「線の濃さ」(0〜1)と線の色。肌(縁の下の帯のさらに下)と比べて暗い・赤茶の所。白目・黒目・青は入れない"""
    x0, x1, yl = _lower(mask, 1.5 * z); H, W = img.shape[:2]
    lum = img @ [0.3, 0.59, 0.11]; a = np.zeros((H, W)); r, g, b = img[..., 0], img[..., 1], img[..., 2]
    blue = (b - r > 20); band = np.zeros((H, W), bool); skin = np.zeros(W)
    for i, x in enumerate(range(x0, x1)):
        y = yl[i]; lo, hi = int(round(y - UP * z)), int(round(y + BAND * z)); band[lo:hi, x] = True
        skin[x] = np.percentile(lum[int(y + 3 * z):int(y + (BAND + 4) * z), x], 80)     # 縁の下の明るい肌
    skin[x0:x1] = ndi.median_filter(skin[x0:x1], 9 * z, mode="nearest")
    S = skin[None, :]
    dark = np.clip((S - lum) / 70.0, 0, 1)                    # 肌より 70 暗い = 1
    sat = np.clip(((r - g) - 45) / 60.0, 0, 1)               # 赤茶(肌は r − g が 30 前後、線は 90 以上)
    a = np.maximum(dark, np.minimum(sat, np.clip((S - lum) / 25.0, 0, 1))) * band * ~blue
    # 白目の灰色の影・白い所は線ではない
    a *= ~((img.min(-1) > 150) & (img.max(-1) - img.min(-1) < 40))
    a *= ~mask | (ndi.distance_transform_edt(mask) <= UP * z)
    return (x0, x1, yl), a


def extract(src):
    """元の絵から、目ごとの (縁, 線の濃さ, 絵)。z 倍の座標"""
    big, a960 = _orig(src); op = _opening(a960, Z, big); out = {}
    for s in "LR":
        curve, a = _linemap(big, op[s], Z); out[s] = (curve, a)
    return big, out, op


def _soft(a):
    return np.clip((a - 0.2) / 0.6, 0, 1)


def _target(model, rig):
    """パーツの白目の層から、目ごとの下まぶたの縁(z 倍の座標)"""
    l = next(x for x in model["layers"] if x["name"] == "eyewhite"); im = np.asarray(Image.open(MODEL / l["file"]).convert("RGBA"))[..., 3]
    full = np.zeros((960, 960), np.uint8); full[l["y"]:l["y"] + im.shape[0], l["x"]:l["x"] + im.shape[1]] = im
    big = np.asarray(Image.fromarray(full).resize((960 * Z, 960 * Z), Image.BICUBIC)) > 128; sp = rig["eyes"]["sideSplitX"] * Z; out = {}
    for s in "LR":
        m = big.copy()
        if s == "L": m[:, sp:] = False
        else: m[:, :sp] = False
        out[s] = _lower(m, 1.5 * Z)
    return out


def make(args):
    src, model, rig = _cfg(); big, ex, _ = extract(src); tg = _target(model, rig); H = W = 960 * Z
    A = np.zeros((H, W)); C = np.zeros((H, W, 3))
    lash = next(x for x in model["layers"] if x["name"] == "eyelash"); la = np.zeros((960, 960)); li = np.asarray(Image.open(MODEL / lash["file"]).convert("RGBA"))[..., 3] / 255.0
    la[lash["y"]:lash["y"] + li.shape[0], lash["x"]:lash["x"] + li.shape[1]] = li
    for s in "LR":
        (x0, x1, yl), a = ex[s]; X0, X1, YL = tg[s]; a = _soft(a)
        # 線の色: 肌(列ごと)を引いて、線だけの色に戻す。薄い所は近くの濃い所の色
        lum = big @ [0.3, 0.59, 0.11]; skin = np.zeros((W, 3))
        for i, x in enumerate(range(x0, x1)):
            seg = big[int(yl[i] + 3 * Z):int(yl[i] + (BAND + 4) * Z), x]; skin[x] = seg[np.argsort(seg @ [0.3, 0.59, 0.11])[int(len(seg) * 0.8)]]
        aa = np.clip(a, 0.15, 1)[..., None]; col = np.clip((big - (1 - aa) * skin[None]) / aa, 0, 255)
        g = lambda v: ndi.gaussian_filter(v, 1.5 * Z)
        cb = np.stack([g(col[..., c] * a) for c in range(3)], -1) / np.maximum(g(a), 1e-4)[..., None]
        k = (x1 - x0) / (X1 - X0)                           # 元の目 ÷ パーツの目(幅)。線の太さ・毛先の長さも同じ比で
        ys, xs = np.mgrid[int(YL.min() - (UP + 1) * Z):int(YL.max() + (BAND + 1) * Z), X0:X1]
        f = (xs - X0) / (X1 - X0); sx = x0 + f * (x1 - x0)
        syl = np.interp(sx, np.arange(x0, x1), yl); tyl = YL[xs - X0]; sy = syl + (ys - tyl) * k
        A[ys, xs] = np.maximum(A[ys, xs], ndi.map_coordinates(a, [sy, sx], order=1))
        for c in range(3): C[ys, xs, c] = ndi.map_coordinates(cb[..., c], [sy, sx], order=1)
    # パーツにもう線がある所(黒目の下の縁の暗い線など)には重ねない(二重に濃くなる)
    base = [n for n in ("face", "eyewhite", "irides", "eyelash")]; pb = _parts(model, base, Z); opp = _opening(_parts(model, base), Z, pb)
    for s in "LR":
        _, ae = _linemap(pb, opp[s], Z); A *= 1 - np.clip(ndi.maximum_filter(_soft(ae), 2 * Z + 1) * 1.5, 0, 1)
    # z 倍 → 等倍(面積の平均)。上まつ毛の層がもうある所(目尻の尾)は出さない
    A1 = A.reshape(960, Z, 960, Z).mean((1, 3)); C1 = (C * A[..., None]).reshape(960, Z, 960, Z, 3).mean((1, 3)) / np.maximum(A1, 1e-4)[..., None]
    A1 *= 1 - np.clip(ndi.maximum_filter(la, 3) * 1.5, 0, 1)
    # 元の絵は ai4 の 2.3 倍の細かさで、細い毛先(幅 1〜2px)は等倍に縮めると薄くなる。濃さを GAIN 倍に戻し、薄いだけのかけら(いちばん濃い所が 0.35 未満)は捨てる
    A1 = np.clip(A1 * GAIN, 0, 1); A1[A1 < 0.06] = 0
    lab, n = ndi.label(A1 > 0)
    for i in range(1, n + 1):
        if A1[lab == i].max() < 0.35: A1[lab == i] = 0
    ys, xs = np.nonzero(A1 > 0); pad = 2; bx = (int(xs.min()) - pad, int(ys.min()) - pad, int(xs.max()) + 1 + pad, int(ys.max()) + 1 + pad)
    out = np.dstack([C1, A1 * 255])[bx[1]:bx[3], bx[0]:bx[2]].round().astype(np.uint8)
    Image.fromarray(out, "RGBA").save(MODEL / f"layers/{NAME}.png")
    L = {"name": NAME, "file": f"layers/{NAME}.png", "x": bx[0], "y": bx[1], "w": bx[2] - bx[0], "h": bx[3] - bx[1], "visible": True, "opacity": 1.0}
    layers = [x for x in model["layers"] if x["name"] != NAME]; i = next(i for i, x in enumerate(layers) if x["name"] == "eyelash"); layers.insert(i, L); model["layers"] = layers
    txt = (MODEL / "model.json").read_text(); (MODEL / "model.json").write_text(json.dumps(model, ensure_ascii=False, indent=1 if txt.startswith("{\n \"") else 2) + ("\n" if txt.endswith("\n") else ""))
    print(f"書いた: layers/{NAME}.png {L['w']}×{L['h']} @ ({L['x']}, {L['y']})・線の画素(濃さ 0.5 以上)= {(A1 > 0.5).sum()} 個・model.json(eyelash の下)")


def coverage(img960, big):
    """目ごとの、下まぶたの縁の下の帯に暗い線がある列の割合と、線の画素の数(z 倍の絵で数えて ai4 の px² に直す)"""
    op = _opening(img960, Z, big); out = {}
    for s in "LR":
        (x0, x1, yl), a = _linemap(big, op[s], Z); a = _soft(a) > 0.5
        # 目尻の側 30% は上まつ毛の尾が下りてくる所なので数えない(下まつ毛が無くても線がある)。目頭の端 5% も縁が立っているので外す
        w = x1 - x0; c0, c1 = (x0 + int(0.3 * w), x0 + int(0.95 * w)) if s == "L" else (x0 + int(0.05 * w), x0 + int(0.7 * w))
        out[s] = (float(a[:, c0:c1].any(0).mean()), float(a[:, c0:c1].sum()) / Z / Z, (x0, x1, yl), a)
    return out


def check(args):
    src, model, rig = _cfg(); Q = {"keep": 0.7, "over": 1.4, **src.get("lowerLash", {})}
    big, a960 = _orig(src); co = coverage(a960, big)
    names = ["face", "eyewhite", "irides", NAME, "eyelash"]; res = {"元の絵": (co, big)}
    for tag, ns in (("パーツ(下まつ毛の層なし)", [n for n in names if n != NAME]), ("パーツ", names)):
        p960 = _parts(model, ns); pb = _parts(model, ns, Z); res[tag] = (coverage(p960, pb), pb)
    print("下まぶたの縁の下の帯(縁の上 1.5px 〜 下 7px)にある暗い線(肌より暗い・赤茶。白目・黒目は入れない)。画面左の目 / 画面右の目\n")
    print("(目尻の側 30% と目頭の端 5% は数えない)\n\n| | 線のある列の割合 | 線の画素 px² |\n|---|---|---|")
    for tag, (c, _) in res.items(): print(f"| {tag} | {c['L'][0]:.2f} / {c['R'][0]:.2f} | {c['L'][1]:.0f} / {c['R'][1]:.0f} |")
    o, p = res["元の絵"][0], res["パーツ"][0]; bad = sum(not (Q["keep"] * o[s][1] <= p[s][1] <= Q["over"] * o[s][1]) for s in "LR")
    print(f"\n決まり(パーツの「線の画素」が元の絵の {Q['keep']} 〜 {Q['over']} 倍)から外れた目 = {bad} 個")
    if args.out:
        rows = []
        for tag, (c, b) in res.items():
            x0 = min(c["L"][2][0], c["R"][2][0]) - 12 * Z; x1 = max(c["L"][2][1], c["R"][2][1]) + 12 * Z; y1 = int(max(c["L"][2][2].max(), c["R"][2][2].max())) + 10 * Z
            rows.append(Image.fromarray(b[y1 - 70 * Z:y1, x0:x1].astype(np.uint8)).resize((1040, int(1040 * 70 * Z / (x1 - x0))), Image.LANCZOS))
        sh = Image.new("RGB", (1040, sum(r.height for r in rows) + 4 * (len(rows) - 1)), (30, 30, 30)); y = 0
        for r in rows: sh.paste(r, (0, y)); y += r.height + 4
        sh.save(args.out); print("書いた:", args.out)
    if bad: sys.exit(1)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("cmd", choices=["make", "check"]); ap.add_argument("--out")
    a = ap.parse_args(); {"make": make, "check": check}[a.cmd](a)
