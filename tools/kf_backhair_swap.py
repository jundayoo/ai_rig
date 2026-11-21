#!/usr/bin/env python3
"""後ろ髪の絵を、単体で描いた絵に差し替える(source の絵 → layers/back_hair.png。置く倍率と位置は輪郭で決める)。

じゅんが単体の後ろ髪の絵をくれた(source/backhair_jun/back_hair_jun.png。「一旦差し替えてみようか」2026-11-21・F29)。
前の後ろ髪は「元の 1 枚絵から顔や体を抜いた残りを埋めた物」で、首を振って見える所がのっぺりしていた。
やること(fit): 新しい絵を、前の後ろ髪の絵(layers/back_hair.orig.png)の頭の所(頭のてっぺん 〜 首の高さ)の輪郭に重ねる。
  倍率(縦横同じ)と位置を、頭の所の輪郭の重なり(IoU)がいちばん大きい所に(左右の真ん中は絵の左右の真ん中 = 頭の真ん中 centerX に固定)。
  ふちの切り抜きの残り(小さい離れ小島・薄い画素)は捨てる。下の毛先が前の絵より長くても切らない(絵の箱が画面の下へはみ出してよい)。
  model.json の後ろ髪の x, y, w, h を書き直す。差し替え前の絵は layers/back_hair.before_swap.png に残す。
使い方: uv run -q --with pillow --with numpy --with scipy python tools/kf_backhair_swap.py fit [--src source/backhair_jun/back_hair_jun.png] [--out 重ねた絵.png]
"""
import argparse, json, shutil
from pathlib import Path
import kf_model
import numpy as np
from PIL import Image
from scipy import ndimage as ndi

ROOT = Path(__file__).resolve().parents[1]; MODEL = kf_model.DIR


def clean(rgba, min_px=400, low=48):
    """切り抜きの残りを捨てる: 濃さ low 未満の画素は 0・小さい離れ小島(min_px 未満)は 0"""
    a = rgba[..., 3].copy(); a[a < low] = 0
    lab, n = ndi.label(a > 0); sz = ndi.sum(a > 0, lab, range(1, n + 1)); keep = np.isin(lab, [i + 1 for i in range(n) if sz[i] >= min_px])
    out = rgba.copy(); out[..., 3] = np.where(keep, a, 0); return out


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("cmd", choices=["fit"]); ap.add_argument("--src", default="source/backhair_jun/back_hair_jun.png"); ap.add_argument("--out"); args = ap.parse_args()
    model = json.loads((MODEL / "model.json").read_text()); L = next(l for l in model["layers"] if l["name"] == "back hair"); png = MODEL / L["file"]
    CW = model["canvas"]["w"]                                                   # 絵の幅(あいは 960)
    F = json.loads((MODEL / "keyforms.src.json").read_text())["follow"]; cx, neck = F.get("centerX", 482), F.get("neckY", 440)
    ref_png = png.with_suffix(".orig.png"); ref = np.asarray(Image.open(ref_png).convert("RGBA"))[..., 3] > 128
    old = json.loads(__import__("subprocess").run(["git", "-C", str(ROOT), "show", f"HEAD:models/{kf_model.NAME}/model.json"], capture_output=True, text=True).stdout)
    O = next(l for l in old["layers"] if l["name"] == "back hair") if not (png.with_suffix(".before_swap.png")).exists() else json.loads((MODEL / "back_hair.before_swap.json").read_text())
    R = np.zeros((1400, CW), bool); R[O["y"]:O["y"] + ref.shape[0], O["x"]:O["x"] + ref.shape[1]] = ref
    src = clean(np.asarray(Image.open(ROOT / args.src).convert("RGBA"))); im = Image.fromarray(src, "RGBA")
    ys, xs = np.nonzero(src[..., 3] > 128); scx = (xs.min() + xs.max() + 1) / 2                       # 新しい絵の左右の真ん中
    top_ref = int(np.nonzero(R.any(1))[0].min()); band = slice(top_ref, neck)
    best = None
    for s in np.arange(0.60, 0.90, 0.005):
        w, h = int(round(src.shape[1] * s)), int(round(src.shape[0] * s)); a = np.asarray(im.resize((w, h), Image.LANCZOS))[..., 3] > 128
        x0 = int(round(cx - scx * s)); t = int(np.nonzero(a.any(1))[0].min())
        for dy in range(-12, 13, 2):
            y0 = top_ref - t + dy; C = np.zeros_like(R); xa, xb = max(0, x0), min(CW, x0 + w); C[max(0, y0):y0 + h, xa:xb] = a[max(0, -y0):, xa - x0:xb - x0][:1400 - max(0, y0)]
            iou = (C[band] & R[band]).sum() / max(1, (C[band] | R[band]).sum())
            if best is None or iou > best[0]: best = (iou, float(s), x0, y0, w, h)
    iou, s, x0, y0, w, h = best
    if not png.with_suffix(".before_swap.png").exists():
        shutil.copyfile(png, png.with_suffix(".before_swap.png")); (MODEL / "back_hair.before_swap.json").write_text(json.dumps(O, ensure_ascii=False) + "\n")
    new = np.asarray(im.resize((w, h), Image.LANCZOS)); ys, xs = np.nonzero(new[..., 3]); bx0, by0, bx1, by1 = xs.min(), ys.min(), xs.max() + 1, ys.max() + 1
    Image.fromarray(new[by0:by1, bx0:bx1], "RGBA").save(png, optimize=True)
    L.update({"x": int(x0 + bx0), "y": int(y0 + by0), "w": int(bx1 - bx0), "h": int(by1 - by0)})
    (MODEL / "model.json").write_text(json.dumps(model, ensure_ascii=False, indent=1) + "\n")
    print(f"倍率 {s:.3f}・置く所 ({L['x']}, {L['y']})・大きさ {L['w']}×{L['h']}(下の端 y {L['y'] + L['h']}。前の絵は {O['y'] + O['h']})・頭の所(y {top_ref}〜{neck})の輪郭の重なり {iou:.3f}")
    A = np.zeros((1400, CW), bool); A[L["y"]:L["y"] + L["h"], max(0, L["x"]):L["x"] + L["w"]] = (new[by0:by1, bx0:bx1][..., 3] > 128)[:, max(0, -L["x"]):][:1400 - L["y"], :CW - max(0, L["x"])]
    print("行ごとの左右の端(前 → 新): " + "・".join(f"y {y}: {np.nonzero(R[y])[0].min()}〜{np.nonzero(R[y])[0].max()} → {np.nonzero(A[y])[0].min()}〜{np.nonzero(A[y])[0].max()}" for y in (100, 200, 290, 360, 440, 600, 800)))
    if args.out:
        v = np.zeros((1400, CW, 3), np.uint8) + 40; v[R] = (90, 90, 200); v[A] = (200, 160, 60); v[R & A] = (150, 200, 150)
        Image.fromarray(v[:1000]).save(args.out); print("書いた:", args.out, "(青 = 前の絵だけ・黄 = 新しい絵だけ・緑 = 重なり)")


if __name__ == "__main__":
    main()
