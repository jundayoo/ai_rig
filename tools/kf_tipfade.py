#!/usr/bin/env python3
"""描き足した頭頂の髪(hair top)の下の端を、スパッと切れた形でなく、なだらかに消える毛先にする(layers/hair_top.orig.png → hair_top.png。生成 AI は使わない)。

決まり(docs/rigging_rules.md・F35): 正面で別の部品の下に隠れる前提で描いた部品の端(切りっぱなしの縁)は、首を振ると見えてくる。見える端は、切りっぱなしにせず、なだらかに消す。
  じゅん「右側の毛先切れてる」(あいから見て右 = 画面左。2026-11-21): 右上の追従の角で、頭の横に、頭頂の髪の下の端(白い照りの入った房)が途中で途切れて見えた。
  頭頂の髪は前髪の下に隠れる前提の絵で、下の端は切りっぱなし。左右に向く時に後ろ髪と同じ位置へ追わせた(F31)ので、前髪が顔と一緒に動くと、その端が前髪の外へ出る。
やること(fade): 列ごとに、不透明なかたまりのいちばん下の端から上へ fade px の間、濃さを 0 → 元の濃さへ、なだらかに(下の後ろ髪へ溶ける)。正面では前髪に全部隠れるので、正面の見た目は変わらない。
check: 下の端が切りっぱなしでないか(列ごとのいちばん下の画素の濃さの平均が edge 以下)。外れ = 終了コード 1

使い方: uv run -q --with pillow --with numpy --with scipy python tools/kf_tipfade.py fade [--layer "hair top"] [--fade 26]
        uv run -q --with pillow --with numpy --with scipy python tools/kf_tipfade.py check
"""
import argparse, json, shutil, sys
from pathlib import Path
import kf_model
import numpy as np
from PIL import Image
from scipy import ndimage as ndi

ROOT = Path(__file__).resolve().parents[1]; MODEL = kf_model.DIR


def bottom_edge(a):
    """列ごとの、不透明なかたまりのいちばん下の行(無い列は -1)"""
    H, W = a.shape; yy = np.arange(H)[:, None] * np.ones((1, W)); return np.where(a.any(0), np.where(a, yy, -1).max(0), -1).astype(int)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("cmd", choices=["fade", "check"]); ap.add_argument("--layer", default="hair top"); ap.add_argument("--fade", type=int, default=26); ap.add_argument("--edge", type=float, default=40); args = ap.parse_args()
    model = json.loads((MODEL / "model.json").read_text()); L = next(l for l in model["layers"] if l["name"] == args.layer); png = MODEL / L["file"]; orig = png.with_suffix(".orig.png")
    if args.cmd == "check":
        a = np.asarray(Image.open(png).convert("RGBA"))[..., 3]; yb = bottom_edge(a > 8); cols = np.nonzero(yb >= 0)[0]; e = a[yb[cols], cols].astype(float)
        hard = float((e > 128).mean()); ok = e.mean() <= args.edge
        print(f"| 検査 | 今 | 決まり | 判定 |\n|---|---|---|---|\n| {args.layer} の下の端の濃さ(列ごとのいちばん下の画素。0〜255 の平均・濃さ 128 を超える列の割合) | {e.mean():.0f}・{hard:.2f} | 平均 {args.edge:.0f} 以下(切りっぱなしでない) | {'OK' if ok else '外れ(kf_tipfade.py fade)'} |")
        sys.exit(0 if ok else 1)
    if not orig.exists(): shutil.copyfile(png, orig); print("元の絵を取っておいた:", orig.relative_to(ROOT))
    src = np.asarray(Image.open(orig).convert("RGBA")).astype(float); a = src[..., 3] > 128; yb = ndi.minimum_filter1d(bottom_edge(a).astype(float), 5)      # 隣の列の端も見る(斜めの端で段にならないように)
    H, W = a.shape; d = np.where(yb[None, :] >= 0, yb[None, :] - np.arange(H)[:, None] + 1, 0); t = np.clip(d / args.fade, 0, 1); k = t * t * (3 - 2 * t)
    out = src.copy(); out[..., 3] = src[..., 3] * k
    Image.fromarray(np.round(out).astype(np.uint8), "RGBA").save(png, optimize=True)
    print(f"書いた: {png.relative_to(ROOT)}(下の端から {args.fade}px をなだらかに消した。不透明な画素 {int(a.sum())} → {int((out[..., 3] > 128).sum())})")


if __name__ == "__main__":
    main()
