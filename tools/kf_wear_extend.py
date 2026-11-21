#!/usr/bin/env python3
"""服の絵を、下へ描き足す(layers/topwear.orig.png → layers/topwear.png。生成 AI は使わない)。

決まり(docs/rigging_rules.md・F34): 胸から下の切れ目は、全部のパーツで揃える。髪を差し替えて長くなったら、髪を切らずに服を伸ばす
  (じゅん「なんか洋服短くなった？w」「髪の毛が命やからw」2026-11-21。後ろ髪をじゅんの絵に替えたら、後ろ髪が服の切れ目 y 920 より下の y 952 まで伸び、服だけ途中で切れて見えた)。
やること(extend): 服の絵のいちばん下の行を、下へ to(画面の y。既定 = 画面の下の端)まで続ける。
  1. 下の端の近くで、模様の線・布の縁が 1 行でどれだけ横へずれるか(傾き)を、列ごとに測る(いちばん下の行と span 行上の行を、幅 win の窓で横にずらして合わせる。ならす)
  2. 足す行 k(1, 2, …)の画素 = いちばん下の行の、x − 傾き × k の所の画素(線・縁をその傾きのまま延ばす)
  model.json の服の h を書き直す。元の絵は .orig.png。何度かけても同じ結果。
check: 服の下の端と、髪の層(役が後ろ髪・前髪の層)の下の端の差 px(服の方が上なら外れ)。姿ごとの点検は tools/kf_qa.py hem

使い方: uv run -q --with pillow --with numpy --with scipy python tools/kf_wear_extend.py extend [--to 960] [--out 絵.png]
        uv run -q --with pillow --with numpy --with scipy python tools/kf_wear_extend.py check
"""
import argparse, json, shutil, sys
from pathlib import Path
import kf_model
import numpy as np
from PIL import Image
from scipy import ndimage as ndi

ROOT = Path(__file__).resolve().parents[1]; MODEL = kf_model.DIR; LAYER = "topwear"


def slopes(rgba, yb, span=12, win=11, smax=14):
    """行 yb で、列ごとの傾き(1 行下がると横へ何 px ずれるか): yb の行と span 行上の行を、幅 win の窓で横にずらして合わせる"""
    a = rgba.astype(float); W = a.shape[1]; lo, hi = a[yb], a[yb - span]; best = np.zeros(W); err = np.full(W, np.inf)
    for s in sorted(range(-smax, smax + 1), key=abs):       # 同じ合い具合なら、小さいずれを選ぶ(模様の無い布の所は 0)
        sh = np.roll(hi, s, axis=0); e = ndi.uniform_filter1d(np.abs(lo - sh).sum(-1), win); better = e < err - 1.0; best[better] = s; err[better] = e[better]
    return ndi.gaussian_filter1d(ndi.median_filter(best / span, 9), 2)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("cmd", choices=["extend", "check"]); ap.add_argument("--to", type=int); ap.add_argument("--skip", type=int, default=5, help="下の端から使わない行の数(切り抜きの縁で色が変わっている行)"); ap.add_argument("--out"); args = ap.parse_args()
    model = json.loads((MODEL / "model.json").read_text()); L = next(l for l in model["layers"] if l["name"] == LAYER); png = MODEL / L["file"]; orig = png.with_suffix(".orig.png")
    rig = json.loads((MODEL / "rig.json").read_text()); H = model["canvas"]["h"]
    hair = [l for l in model["layers"] if {**rig["roles"].get(rig["layers"].get(l["name"], {}).get("role", ""), {}), **rig["layers"].get(l["name"], {})}.get("role") in ("backHair", "frontHair") or rig["layers"].get(l["name"], {}).get("role") in ("backHair", "frontHair")]
    def bottom(l):
        a = np.asarray(Image.open(MODEL / l["file"]).convert("RGBA"))[..., 3] > 128; return l["y"] + int(np.nonzero(a.any(1))[0].max()) + 1
    if args.cmd == "check":
        wb = bottom(L); ok = True
        print(f"| 部品 | 下の端 y | 服の下の端(y {wb})との差(+ = 服より下に出る) | 判定 |\n|---|---|---|---|")
        for l in hair:
            b = min(bottom(l), H); d = b - min(wb, H); bad = d > 0; ok &= not bad; print(f"| {l['name']} | {b} | {d:+d} | {'外れ(服を伸ばす: kf_wear_extend.py extend)' if bad else 'OK'} |")
        sys.exit(0 if ok else 1)
    if not orig.exists(): shutil.copyfile(png, orig); print("元の絵を取っておいた:", orig.relative_to(ROOT))
    src = np.asarray(Image.open(orig).convert("RGBA")); ye = int(np.nonzero((src[..., 3] > 128).any(1))[0].max()); to = args.to or H
    yb = ye - args.skip                                   # 下の端の数行は、切り抜きの縁で色が変わっている(暗い・紫がかる)ので使わず、その上の行から延ばす
    n = to - (L["y"] + yb + 1)
    if n <= 0: print("伸ばす行が無い"); return
    sl = slopes(src, yb); W = src.shape[1]; xs = np.arange(W, dtype=float); row = src[yb].astype(float); rows = []; sl0 = sl.copy()
    def take(v, x):
        x = np.clip(x, 0, W - 1); x0 = np.floor(x).astype(int); x1 = np.minimum(x0 + 1, W - 1); f = x - x0
        return v[x0] * (1 - f) + v[x1] * f if v.ndim == 1 else v[x0] * (1 - f[:, None]) + v[x1] * f[:, None]
    m = xs.copy()                                             # 足す行の列 x が、元の行のどの列から来るか
    for k in range(1, n + 1):
        x = xs - sl; m = take(m, x); sl = take(sl, x); rows.append(take(row, m))   # 1 行ずつ: 線・縁を傾きのまま延ばし、傾きも一緒に運ぶ(色は元の行から 1 回だけ取る = ぼけない)
    out = np.vstack([src[:yb + 1], np.clip(np.round(np.array(rows)), 0, 255).astype(np.uint8)]); sl = sl0
    Image.fromarray(out, "RGBA").save(png, optimize=True); L["h"] = int(out.shape[0])
    t = (MODEL / "model.json").read_text(); cur = json.loads(t); c = next(l for l in cur["layers"] if l["name"] == LAYER)
    if c["h"] != L["h"]:
        c["h"] = L["h"]; (MODEL / "model.json").write_text(json.dumps(cur, ensure_ascii=False, indent=1) + "\n")
    print(f"書いた: {png.relative_to(ROOT)}(元の下の端 y {L['y'] + ye + 1} → y {L['y'] + out.shape[0]}。y {L['y'] + yb + 1} から {n} 行足した・傾きの幅 {sl.min():+.2f}〜{sl.max():+.2f} px/行)")
    if args.out:
        bg = Image.new("RGBA", (out.shape[1], out.shape[0]), (120, 120, 120, 255)); bg.alpha_composite(Image.fromarray(out, "RGBA")); bg.convert("RGB").crop((0, out.shape[0] - 200, out.shape[1], out.shape[0])).resize((out.shape[1] * 2, 400), Image.LANCZOS).save(args.out)


if __name__ == "__main__":
    main()
