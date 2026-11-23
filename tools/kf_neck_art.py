#!/usr/bin/env python3
"""首の絵の色と付け根を、決まりどおりに作り直す(layers/<首>.orig.png → layers/<首>.png)。

決まり(docs/rigging_rules.md):
  1. 首の肌は顔の肌の明るさに合わせる。あごの下の影 = 顔の明るい肌 × tones.shadow、影の下の肌 = 顔の明るい肌 × tones.lit(割合は見本の正面を測った値)
  2. 首の付け根に縁の線を置かない。付け根(絵の幅が狭まり始める行より下)の縁の線は肌の色で塗りつぶし、縁を透明度で体(下に描かれる服や胸)の肌へなじませる。
     付け根のいちばん明るい色は、その下に描かれる体の肌の色にそろえる
設定は models/<キャラ>/keyforms.src.json の neckArt(割合と幅だけ。色そのものは絵と見本から測る)。
元の絵は layers/<首>.orig.png に残す(無ければ今の絵を元として取っておく)。何度かけても同じ結果になる。

使い方(~/dev/tools/ai_rig で):
  uv run -q --with websockets --with pillow --with numpy --with scipy python tools/kf_neck_art.py apply     # 作り直して表を出す
  uv run -q --with websockets --with pillow --with numpy --with scipy python tools/kf_neck_art.py check     # 今の絵が決まりを守っているか(破れていたら終了コード 1)
  uv run -q --with websockets --with pillow --with numpy --with scipy python tools/kf_neck_art.py measure   # 見本の正面から tones の割合を測る
"""
import json, shutil, sys
from pathlib import Path
import kf_model
import numpy as np
from PIL import Image
from scipy import ndimage as ndi

ROOT = Path(__file__).resolve().parents[1]
MODEL = kf_model.DIR
G_TOL, DIP_TOL = 5, 6   # check: 色のずれ(G)と、付け根の線のへこみ(G)の許す幅


def cfg():
    src = json.load(open(MODEL / "keyforms.src.json")); model = json.load(open(MODEL / "model.json"))
    c = {"layer": "neck", "face": "face", **src.get("neckArt", {})}
    c["base"] = {"fade": 0.085, "edge": 0.05, **c.get("base", {})}
    return src, model, c


def rgba(path): return np.asarray(Image.open(path).convert("RGBA")).astype(float)


def modes(px, sep=12, min_share=0.015):
    """色の山(同じ色がたくさんある所)を G の分布から拾う。暗い順の [R,G,B] の並び。山 = その G の ±3 に全体の min_share 以上ある所"""
    g = np.round(px[:, 1]).astype(int); h = ndi.uniform_filter1d(np.bincount(g, minlength=256).astype(float), 5, mode="constant")
    out = []
    for i in np.argsort(-h):
        if (np.abs(g - i) <= 3).sum() < min_share * len(px): break
        if all(abs(i - j) >= sep for j in out): out.append(int(i))
    return [px[np.abs(g - i) <= 3].mean(0) for i in sorted(out)]


def face_skin(model, c):
    """顔の明るい肌の色(顔の絵の色の山のうち、いちばん明るい物。影の色の方が広い絵でも明るい方を取る)"""
    L = {l["name"]: l for l in model["layers"]}; a = rgba(MODEL / L[c["face"]]["file"])
    return modes(a[a[..., 3] > 250][:, :3], min_share=0.05)[-1]


def under(model, name):
    """その絵より下に描かれる絵を重ねた物(キャンバスの大きさ。RGBA 0〜255)"""
    W, H = model["canvas"]["w"], model["canvas"]["h"]; cv = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    for l in model["layers"]:
        if l["name"] == name: break
        if l.get("visible", True) is False: continue
        cv.alpha_composite(Image.open(MODEL / l["file"]).convert("RGBA"), (l["x"], l["y"]))
    return np.asarray(cv).astype(float)


def shape(a, c):
    """首の絵の形から: 中(縁から edge px 以上内側)・付け根の始まりの行 yc・縁からの距離 d・幅"""
    m = a[..., 3] > 128; d = ndi.distance_transform_edt(np.pad(m, 1))[1:-1, 1:-1]
    w = m.sum(1); ys = np.nonzero(w)[0]; y0, y1 = ys.min(), ys.max()
    y0 += next((l.get("neckUp", 0) for l in json.loads((MODEL / "model.json").read_text())["layers"] if l["name"] == "neck"), 0)      # 上へ伸ばした分(kf_neck_up.py。F64)は、首の高さに数えない
    lower = np.arange(y0 + int((y1 - y0) * 0.6), y1 + 1); wmax = w[lower].max()
    yc = int(lower[w[lower] >= wmax * 0.98].max())                      # 幅が狭まり始める行(これより下が付け根)
    width = float(np.median(w[ys]))
    F = max(2.0, c["base"]["fade"] * width); E = max(1.5, c["base"]["edge"] * width)
    yc = min(yc, int(y1 - F))                                            # 付け根がまっすぐ切れた絵でも、下の F px は付け根として扱う
    return m, d, yc, F, E, width


def tone_table(a, m, d, E):
    px = a[(a[..., 3] > 250) & (d >= E + 1)][:, :3]
    return modes(px)


def recolor(a, model, c):
    """元の絵 a(RGBA 0〜255)→ 決まりどおりの絵。返り: (絵, 表にする値)"""
    m, d, yc, F, E, width = shape(a, c); out = a.copy(); info = {"yc": yc, "fade": F, "edge": E, "width": width}
    src_t = tone_table(a, m, d, E); skin = face_skin(model, c); info["face"] = skin
    if len(src_t) < 2: raise SystemExit("首の絵から、影の色と明るい色の 2 つが拾えなかった")
    tgt = [skin * np.array(c["tones"]["shadow"]), skin * np.array(c["tones"]["lit"])]
    L = {l["name"]: l for l in model["layers"]}[c["layer"]]; H, W = a.shape[:2]
    body = under(model, c["layer"])[L["y"]:L["y"] + H, L["x"]:L["x"] + W]
    yy = np.arange(H)[:, None] * np.ones((1, W))
    zone = m & (yy > yc) & (d <= F + 1) & (body[..., 3] > 250)           # 付け根の、なじませる帯(下に体の絵がある所)
    if len(src_t) >= 3 and zone.any():
        body_c = np.median(body[zone][:, :3], 0); tgt.append(body_c); info["body"] = body_c
    src_t = src_t[:len(tgt)]; info["src"] = src_t; info["tgt"] = tgt
    # 1. 色: 色の山ごとの差(目標 − 元)を、G の値に沿ってつなぐ(線の色は変えない。山と山の間のにじみは間の差になる)
    dark = a[(a[..., 3] > 250) & (a[..., 1] < src_t[0][1] * 0.7)][:, 1]
    g0 = float(np.median(dark)) if len(dark) else src_t[0][1] * 0.5      # 縁の線の色(ここは差 0)
    xs = [g0] + [t[1] for t in src_t]
    for ch in range(3):
        out[..., ch] = np.clip(a[..., ch] + np.interp(a[..., 1], xs, [0] + [float(t[ch] - s[ch]) for s, t in zip(src_t, tgt)]), 0, 255)
    # 2. 付け根: 縁の線を、内側の肌の色で塗りつぶす(yc の手前 F px から少しずつ)
    inner = m & (d >= E + 1)
    idx = ndi.distance_transform_edt(~inner, return_distances=False, return_indices=True)
    fill = out[idx[0], idx[1], :3]
    k = np.clip((yy - (yc - F)) / F, 0, 1)                                # 0 = 付け根より上(そのまま)、1 = 付け根
    kk = (k * (d < E + 1) * (a[..., 3] > 0))[..., None]
    out[..., :3] = out[..., :3] * (1 - kk) + fill * kk
    #    縁を透明度でなじませる(縁で 0、F px 内側で元の濃さ)
    t = np.clip((d - 0.5) / F, 0, 1); ramp = t * t * (3 - 2 * t)
    out[..., 3] = a[..., 3] * (1 - k * (1 - ramp))
    return np.round(out), info


def dip(model, c, img):
    """付け根の線の検査: 体の絵に首の絵を重ねて、付け根の縁を内 → 外へ縦にたどった時の、まわりより暗いへこみ(G)。線があると大きな負の値になる"""
    m, d, yc, F, E, width = shape(img, c); L = {l["name"]: l for l in model["layers"]}[c["layer"]]; H, W = img.shape[:2]
    body = under(model, c["layer"])[L["y"] - 0:L["y"] + H + 8, L["x"]:L["x"] + W]
    comp = body.copy(); al = img[..., 3:4] / 255
    comp[:H, :, :3] = img[..., :3] * al + body[:H, :, :3] * (1 - al); comp[:H, :, 3] = np.maximum(body[:H, :, 3], img[..., 3])
    worst, n = 0.0, 0
    for x in range(W):
        ys = np.nonzero(m[:, x])[0]
        if not len(ys) or ys.max() <= yc: continue
        yb = int(ys.max()); a0, a1 = int(max(yc, yb - F - 3)), min(yb + 4, comp.shape[0] - 1)
        if comp[a1, x, 3] < 250 or a1 - a0 < 4: continue
        g = comp[a0:a1 + 1, x, 1]; line = np.linspace(g[0], g[-1], len(g)); v = float((g - line).min())
        worst = min(worst, v); n += v < -DIP_TOL
    return worst, n


def table(info):
    names = ["あごの下の影", "影の下の肌", "付け根の明るい肌"]
    f = lambda v: "(" + ", ".join(f"{x:.0f}" for x in v) + ")"
    print(f"顔の明るい肌: {f(info['face'])}  首の幅: {info['width']:.0f}px  付け根の始まり(絵の中の行): {info['yc']}  なじませる幅: {info['fade']:.1f}px  線を消す幅: {info['edge']:.1f}px")
    print("| 色 | 元 | 目標 | 目標の決め方 |\n|---|---|---|---|")
    how = ["顔の明るい肌 × tones.shadow", "顔の明るい肌 × tones.lit", "下に描かれる体の肌の色(測った値)"]
    for n, s, t, h in zip(names, info["src"], info["tgt"], how): print(f"| {n} | {f(s)} | {f(t)} | {h} |")


def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else "check"; src, model, c = cfg()
    L = {l["name"]: l for l in model["layers"]}[c["layer"]]; png = MODEL / L["file"]; orig = png.with_suffix(".orig.png")
    if cmd == "measure":
        sys.path.insert(0, str(ROOT / "tools")); import kf_detect as kd; from kf_neck_compare import measure
        ref = kd.load_ref(ROOT / src["refs"]["front"], kd.ref_map(src["refs"], None)); M, (cx, cy) = measure(ref); cls = kd.detect(ref)["_cls"]
        face = modes(ref[cy - 150:cy - 10][cls[cy - 150:cy - 10] == kd.SKIN].astype(float), min_share=0.05)[-1]
        sh, lit = np.array(M["影の色(R,G,B)"], float), np.array(M["影の下の肌の色"], float)
        r = lambda v: "[" + ", ".join(f"{x:.3f}" for x in v / face) + "]"
        print(f"見本の正面: 顔の明るい肌 {face.round()}  あごの下の影 {sh}  影の下の肌 {lit}")
        print(f'neckArt.tones に書く値: "shadow": {r(sh)}, "lit": {r(lit)}'); return
    if cmd == "apply":
        if not orig.exists(): shutil.copyfile(png, orig); print("元の絵を取っておいた:", orig.relative_to(ROOT))
        a = rgba(orig); out, info = recolor(a, model, c)
        Image.fromarray(out.astype(np.uint8), "RGBA").save(png, optimize=True); print("書いた:", png.relative_to(ROOT)); table(info)
    img = rgba(png); m, d, yc, F, E, width = shape(img, c); now = tone_table(img, m, d, E); skin = face_skin(model, c)
    want = [skin * np.array(c["tones"]["shadow"]), skin * np.array(c["tones"]["lit"])]
    bad = 0; print("| 検査 | 今の絵 | 決まり | 判定 |\n|---|---|---|---|")
    for n, t in zip(["あごの下の影の G", "影の下の肌の G"], want):
        g = min((x[1] for x in now), key=lambda v: abs(v - t[1])); ok = abs(g - t[1]) <= G_TOL; bad += not ok
        print(f"| {n} | {g:.0f} | {t[1]:.0f} ± {G_TOL}(顔の明るい肌 {skin[1]:.0f} × 割合) | {'OK' if ok else '外れ'} |")
    w, n = dip(model, c, img); ok = n == 0; bad += not ok
    print(f"| 付け根の縁の線(まわりより暗いへこみ。G) | いちばん深い所 {w:.0f}・線のある列 {n} | へこみ {DIP_TOL} 以内 | {'OK' if ok else '外れ'} |")
    if orig.exists():
        w0, n0 = dip(model, c, rgba(orig)); t0 = tone_table(rgba(orig), *shape(rgba(orig), c)[:2], E)
        print(f"(元の絵 {orig.name}: 色の山の G = {', '.join(f'{x[1]:.0f}' for x in t0)}・付け根のへこみ {w0:.0f}・線のある列 {n0})")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
