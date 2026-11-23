#!/usr/bin/env python3
"""まぶたのデフォーマ(rig.json の eyes.lid。F61)の線を、今ある絵から測って書く道具。

  build : 白目の絵の上の端 T・下の端 B(開いた目のまぶたの線)と、閉じ目の絵の線 C を列ごとに測って、rig.json の eyes.lid に書く
  sheet --out 絵.png [--rev 版] : 開き 1 / 0.75 / 0.5 / 0.3 / 0.15 / 0.05 / 0 の目の所を並べる(--rev を付けるとその版。前と今を並べる時に)

キャラは AI_RIG_MODEL。使い方: uv run -q --with websockets --with pillow --with numpy --with scipy python tools/kf_lid.py build
"""
import argparse, json, re, sys
from pathlib import Path
import numpy as np
from PIL import Image
from scipy import ndimage as ndi

sys.path.insert(0, str(Path(__file__).parent))
import kf_model

X0, DX, N = 356, 4, 64          # 測る列(x = 356 〜 608)
PARTS = {"upper": ["eyelash"], "lower": ["eyelash_lower"], "white": ["eyewhite"], "iris": ["irides", "irides_pupil", "irides_hl"]}
CLOSED = ["eye_close-r", "eye_close-l"]


def _layer(model, name):
    l = next(L for L in model["layers"] if L["name"] == name)
    a = np.asarray(Image.open(kf_model.art(l)).convert("RGBA"), np.float32) / 255
    if a.shape[1] != l["w"]: a = np.asarray(Image.fromarray((a * 255).astype(np.uint8)).resize((l["w"], l["h"]), Image.LANCZOS), np.float32) / 255
    return a, l["x"], l["y"]


def build():
    model = json.loads((kf_model.DIR / "model.json").read_text()); p = kf_model.DIR / "rig.json"; txt = p.read_text(); rig = json.loads(txt)
    xs = X0 + DX * np.arange(N); T = np.full(N, np.nan); B = np.full(N, np.nan); C = np.full(N, np.nan); Wc = np.zeros(N)
    W, wx, wy = _layer(model, PARTS["white"][0])
    for i, x in enumerate(xs):
        if 0 <= x - wx < W.shape[1]:
            ys = np.nonzero(W[:, x - wx, 3] > 0.5)[0]
            if len(ys) >= 3: T[i], B[i] = ys.min() + wy, ys.max() + wy + 1; Wc[i] = 1
    # 白目の無い列(目じり・目頭の外)は、上まつげの絵の上の端を「上の線」にする(目じりの縦の所も、閉じる時に一緒に下りる)
    U_, ux, uy = _layer(model, PARTS["upper"][0])
    for i, x in enumerate(xs):
        if np.isnan(T[i]) and 0 <= x - ux < U_.shape[1]:
            ys = np.nonzero(U_[:, x - ux, 3] > 0.5)[0]
            if len(ys) >= 2: T[i] = ys.min() + uy
    for n in CLOSED:
        A, ox, oy = _layer(model, n); dark = (A[..., :3].mean(2) < 0.45) & (A[..., 3] > 0.5)
        for i, x in enumerate(xs):
            if 0 <= x - ox < A.shape[1]:
                ys = np.nonzero(dark[:, x - ox])[0]
                if len(ys): C[i] = ys.mean() + oy
    # 閉じ目の線の無い列は、近い列の値で埋める。白目の無い列は、まぶたの線 = 閉じ目の線(動かない)。境目はなだらかに
    idx = np.arange(N); ok = ~np.isnan(C); C = np.interp(idx, idx[ok], C[ok])
    dT = np.where(np.isnan(T), 0, T - C); dB = np.where(np.isnan(B), 0, B - C)
    dT = ndi.gaussian_filter1d(dT, 1.2); dB = ndi.gaussian_filter1d(dB, 1.2); C = ndi.gaussian_filter1d(C, 0.8)
    dT = np.minimum(dT, 0); dB = np.maximum(dB, 0)
    E = rig["eyes"]; old = E.get("lid", {})
    E["lid"] = {"on": old.get("on", True), "parts": PARTS, "x0": X0, "dx": DX, "upper": old.get("upper", 1), "lower": old.get("lower", 0.5), "eyeFade": old.get("eyeFade", [0.0, 0.1]), "patchFade": old.get("patchFade", [0.03, 0.12]),
                "W": ndi.gaussian_filter1d(Wc, 1.0).round(3).tolist(), "T": (C + dT).round(2).tolist(), "B": (C + dB).round(2).tolist(), "C": C.round(2).tolist()}
    rig["_lidDoc"] = ("eyes.lid: まぶたのデフォーマ(F61。じゅん「まつげのデフォーマはしてある?」→「やろう!」。tools/kf_lid.py build が書く。手で直さない)。目を閉じる時に、縦に潰して閉じ目の絵に入れ替えるのでなく、"
                      "上まぶたの線を 開いた線 T → 閉じ目の線 C へ列ごとに下ろす。parts = 層の役(upper 上まつげ = 線と一緒に下がる・太さはそのまま / lower 下まつげ / white 白目 = 上下のまぶたの間に収まる / iris 黒目 = 潰さず、白目で隠れる)。"
                      "W = その列に白目があるか、T・B・C = 列ごとの高さ(x0 から dx おき。T・B = 白目の絵の上下の端、C = 閉じ目の絵の線)。upper = 上まぶたの下り方(開きの何乗か。1 = 開きに比例)、lower = 下まぶたが動き出す開き。"
                      "eyeFade・patchFade = 閉じきる直前だけ閉じ目の絵に入れ替える開き(目の層が消える [消えきる, 出きる]・閉じ目の絵が [出きる, 消えきる])。on: false で、今までの作り(縦に潰す)に戻る")
    ind = re.match(r'\{\n( +)"', txt).group(1)
    p.write_text(json.dumps(rig, ensure_ascii=False, indent=len(ind)) + ("\n" if txt.endswith("\n") else ""))
    mid = [int(np.argmin(np.abs(xs - c))) for c in (423, 541)]
    print(f"{kf_model.NAME}: 列 {N} 本。目の真ん中(x 423・541)で 上の線 {[float(E['lid']['T'][i]) for i in mid]}・下の線 {[float(E['lid']['B'][i]) for i in mid]}・閉じ目の線 {[float(E['lid']['C'][i]) for i in mid]}")


def sheet(out, rev):
    import kf_cdp

    async def go():
        ims = []
        async with kf_cdp.Page() as p:
            await p.puppet("lid", rev=rev)
            for o in (1, 0.75, 0.5, 0.3, 0.15, 0.05, 0):
                await p.pose("lid", {"eyeOpenL": o, "eyeOpenR": o})
                ims.append((await p.shot("lid", scale=2.0)).crop((2 * 352, 2 * 240, 2 * 612, 2 * 340)))
            await p.pose("lid", {})
        return ims
    ims = kf_cdp.run(go()); w, h = ims[0].size; S = Image.new("RGB", (w, h * len(ims)), "white")
    for i, im in enumerate(ims): S.paste(im, (0, i * h))
    S.save(out); print(out, S.size)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("cmd", choices=["build", "sheet"]); ap.add_argument("--out"); ap.add_argument("--rev")
    a = ap.parse_args()
    return build() if a.cmd == "build" else sheet(a.out, a.rev)


if __name__ == "__main__":
    sys.exit(main())
