#!/usr/bin/env python3
"""あごの下と首のつなぎ目を、見本とあいで同じ物差しで測る(F07。じゅん「ここが大事だからね」= 見本 左上の、あごの下と首のつなぎ目)。

横・斜めを向いた顔では、あごの線の下に首が「どこからどこまで」付いているかで、首の太さと長さの見え方が決まる。
あごの先の真下の行で測る幅(kf_neck_compare.py)は、あごの先が首の外にある斜めでは、つなぎ目を測れない。ここでは、あごの線に沿って測る。

測る所(px。ai のキャンバス 960):
  (a) つなぎ目の幅        あごの線のすぐ下が首の肌になっている列の、端から端まで(横)。前の端 = あごの先の側、後ろの端 = 耳の側
      前のすき間          あごの先から、つなぎ目の前の端まで(横)。大きい = 首があごの先から離れて付いている = 細い筒に見える
  (b) 後ろの縁の上がり    つなぎ目の後ろの端が、あごの先より何 px 上か。耳までの距離 = そこから耳たぶの下の端まで(縦。+ = 耳が上)
  (c) 首の縁の見える長さ  つなぎ目の端から下へ、首の縁の外が襟(青)になる行まで。後ろ / 前。長い = ろくろっ首
      あごの先 → 襟       あごの先の真下で最初に襟(青)が出る行 − あごの先
  (d) 影の三角の高さ      あごの下の影(首の肌の暗い方)のいちばん低い点 − その列のあごの線。影の先の高さ = いちばん低い点 − あごの先

使い方:
  uv run -q --with websockets --with pillow --with numpy --with scipy python tools/kf_neck_jaw.py [--before <版>] [--rev <版>] [--out 絵.png]   # 表(見本・前・後)と、測った所を描いた絵
  … tools/kf_neck_jaw.py --before <版> --sheet 絵.png    # 見本 / 前 / 後 の 3 段(右上・左上・上・右・マウス追従の角 2 つ)も書く
  … tools/kf_neck_jaw.py check [--rev <版>]     # 右上・左上の (a)〜(d) が見本から許す幅の中か(外れ = 終了コード 1)
"""
import argparse, asyncio, json, sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy import ndimage as ndi

sys.path.insert(0, str(Path(__file__).parent))
import kf_cdp
from kf_cdp import Page
import kf_detect as kd

ROOT = kf_cdp.ROOT
MODEL = ROOT / "models/ai4"
POSES = [("右上", "1,1", {"angleX": 1, "angleY": 1}), ("左上", "-1,1", {"angleX": -1, "angleY": 1})]
KEYS = ["つなぎ目の幅", "前のすき間", "後ろの縁の上がり", "耳までの距離", "後ろの縁の見える長さ", "前の縁の見える長さ", "あごの先 → 襟", "影の三角の高さ", "影の先の高さ"]
# check: 見本との差の許す幅(px)。キーフォームの形で合わせる 3 つだけ見る(直す前のあい: 幅 −19・前のすき間 +6・上がり −7 〜 0)。
# 縁の見える長さ・あごの先 → 襟 は体(襟)の高さ、影は首の絵、耳までの距離は耳の絵と形の違いで、首の形では合わせない(表には出す)
TOL = {"つなぎ目の幅": 10, "前のすき間": 5, "後ろの縁の上がり": 5}
font = lambda n: ImageFont.truetype("/System/Library/Fonts/ヒラギノ角ゴシック W6.ttc", n)


def measure(img):
    """img = RGB(960)。返す = (数字の表, 描く用の点)。向き(あごの先がどちら側か)は、あごの先と顔の真ん中の位置から決める"""
    d = kd.detect(img); c = d["_cls"]; face = d["_face"]; H, W = c.shape
    jaw = d["jaw"]; cx, cy = d["chin"]; cxi, cyi = int(round(cx)), int(round(cy))
    fx = np.nonzero(face.any(0))[0]; side = 1 if cx > (fx.min() + fx.max()) / 2 else -1      # +1 = あごの先が画面の右(右を向いている)
    skin = np.isin(c, (kd.SKIN, kd.SHADE)) & ~face
    # 顔の下の端(列ごと)。あごの線(kd の jaw)は「下が髪」の列を外すので、ここでは全部の列で持つ
    bottom = {int(x): int(np.nonzero(face[:, x])[0].max()) + 1 for x in fx}
    under = lambda x: skin[bottom[x] + 2:bottom[x] + 9, x].sum() >= 3      # あごの線(暗い線 2〜4px)のすぐ下に、首の肌が 3px 以上
    # つなぎ目: あごの先のまわり(横 ±130)で、下が首の肌の列。いちばん長い続き(3px までの切れ目はつなぐ)
    xs = [x for x in range(max(fx.min(), cxi - 130), min(fx.max(), cxi + 130) + 1) if bottom[x] > cy - 75 and under(x)]
    runs = []
    for x in xs:
        if runs and x - runs[-1][1] <= 4: runs[-1][1] = x
        else: runs.append([x, x])
    l, r = max(runs, key=lambda t: t[1] - t[0])
    front, back = (r, l) if side > 0 else (l, r)
    # 首の肌のかたまり(つなぎ目のすぐ下につながる肌。つなぎ目の 15px 上 〜 あごの先の 130px 下)
    lim = np.zeros_like(skin); lim[min(bottom[l], bottom[r]) - 15:cyi + 130] = True
    lab, _ = ndi.label(skin & lim)
    seeds = [lab[bottom[x] + 5, x] for x in range(l, r + 1)]; seeds = [s for s in seeds if s]
    neck = lab == np.bincount(seeds).argmax()
    # 後ろの端: あごの線が立っている耳の側は、列の下の端では拾えない。首の後ろの縁を上へたどって、縁が終わる所(= あごの線に当たる所)を端にする
    y = bottom[back] + 12; row = np.nonzero(neck[y, max(0, back - 25):back + 26])[0]
    x = max(0, back - 25) + (row.max() if side < 0 else row.min()) if len(row) else back
    while True:
        row = np.nonzero(neck[y - 1, max(0, x - 6):x + 7])[0]
        if not len(row): break
        nx = max(0, x - 6) + (row.max() if side < 0 else row.min())
        if nx not in bottom or y - 1 < bottom[nx] or (x - nx) * side > 3: break          # 顔の下の端より上・1 行で 3px より外へ跳ぶ = 首ではない(耳たぶへもれた)
        y -= 1; x = nx
    if (x - back) * side < 0: back = x; bottom[back] = y
    l, r = min(front, back), max(front, back)
    M = {"つなぎ目の幅": r - l + 1, "前のすき間": abs(cxi - front), "後ろの縁の上がり": cyi - bottom[back]}
    # 耳たぶ: 顔でない肌のかたまりのうち、つなぎ目の後ろの端より外(耳の側)・あごの先より上にある、いちばん大きい物の下の端
    out = np.isin(c, (kd.SKIN, kd.SHADE)) & ~face; out[cyi:] = False
    if side > 0: out[:, back - 1:] = False
    else: out[:, :back + 2] = False
    lab2, n2 = ndi.label(out); ear = None
    for i in range(1, n2 + 1):
        ys, xx = np.nonzero(lab2 == i)
        if len(ys) > 60 and abs(xx.mean() - back) < 60 and ys.mean() > cy - 140 and (ear is None or len(ys) > ear[0]): ear = (len(ys), int(ys.max()), int(xx[ys.argmax()]))
    M["耳までの距離"] = (bottom[back] - ear[1]) if ear else None
    # 首の縁の見える長さ: 端の列から下へ、首の縁の外(2〜7px 外)が襟の青になる行まで
    def edge_len(x0, y0, sg):
        pts = []
        for y in range(y0 + 2, min(H, y0 + 140)):
            row = np.nonzero(neck[y, max(0, x0 - 40):x0 + 41])[0]
            if not len(row):
                if y < y0 + 14 and not pts: continue             # つなぎ目の端は線のにじみで、首の肌が数行下から始まる事がある
                break
            x = max(0, x0 - 40) + (row.min() if sg < 0 else row.max()); out = c[y, x + sg * 2:x + sg * 8:sg] if sg > 0 else c[y, x - 7:x - 1]
            if (out == kd.BLUE).mean() > 0.5: break
            pts.append((x, y)); x0 = x
        return len(pts), pts
    nb, pb = edge_len(back, bottom[back], -side); nf, pf = edge_len(front, bottom[front], side)
    M["後ろの縁の見える長さ"] = nb; M["前の縁の見える長さ"] = nf
    col = np.nonzero(c[cyi + 1:cyi + 120, cxi - 2:cxi + 3] == kd.BLUE)
    M["あごの先 → 襟"] = int(col[0].min()) + 1 if len(col[0]) else None
    # 影: 首の肌(あごの先の 75px 下まで)の G を 2 つに分け(暗い方 = あごの下の影)、つなぎ目の列ごとに、あごの線から下へ影が続く所まで。いちばん低い列が影の先
    g = ndi.uniform_filter(img[..., 1].astype(float), 3); top = neck.copy(); top[cyi + 75:] = False; v = g[top]
    lo, hi = np.percentile(v, 15), np.percentile(v, 90)
    for _ in range(8):
        t = (lo + hi) / 2; lo, hi = v[v < t].mean(), v[v >= t].mean()
    dark = neck & (g < (lo + hi) / 2); tip = None
    for x in range(l + 3, r - 2):
        if x not in bottom: continue
        y0 = bottom[x] + 3; col = dark[y0:y0 + 120, x]
        on = np.nonzero(col[:14])[0]
        if not len(on): continue
        n = on[0]
        while n < len(col) and (col[n] or col[n:n + 3].any()): n += 1      # 2px までの切れ目はつなぐ
        if n < 119 and (tip is None or y0 + n > tip[1]): tip = (x, int(y0 + n))
    M["影の三角の高さ"] = tip[1] - bottom[tip[0]] if tip else None; M["影の先の高さ"] = tip[1] - cyi if tip else None
    marks = {"chin": (cxi, cyi), "front": (front, bottom[front]), "back": (back, bottom[back]), "pb": pb, "pf": pf, "tip": tip, "ear": ear and (ear[2], ear[1]),
             "junction": [(x, bottom[x]) for x in range(l, r + 1) if x in bottom and bottom[x] > cy - 75]}
    return M, marks


def tile(img, marks, text, col, box=(-150, -85, 90, 95), zoom=3):
    """あごの先のまわりを切り出して、測った所を描く(つなぎ目 = 赤・首の縁の見える所 = 橙・影の先 = 紫・耳たぶの下 = 緑)。左向きは箱を左右に裏返す"""
    cx, cy = marks["chin"]; sg = 1 if marks["front"][0] >= marks["back"][0] else -1
    x0, x1 = (cx + box[0], cx + box[2]) if sg > 0 else (cx - box[2], cx - box[0])
    b = (x0, cy + box[1], x1, cy + box[3])
    t = Image.fromarray(img).crop(b).resize(((b[2] - b[0]) * zoom, (b[3] - b[1]) * zoom), Image.LANCZOS); dr = ImageDraw.Draw(t)
    P = lambda p: ((p[0] - b[0] + 0.5) * zoom, (p[1] - b[1] + 0.5) * zoom)
    dr.line([P((x, y + 1)) for x, y in marks["junction"]], fill=(230, 0, 40), width=2)
    for pts in (marks["pb"], marks["pf"]):
        if len(pts) > 1: dr.line([P(p) for p in pts], fill=(255, 140, 0), width=2)
    for key, colr in (("front", (230, 0, 40)), ("back", (230, 0, 40)), ("chin", (0, 120, 255)), ("tip", (150, 0, 200)), ("ear", (0, 160, 60))):
        if marks.get(key):
            x, y = P(marks[key]); dr.ellipse([x - 5, y - 5, x + 5, y + 5], outline=colr, width=2)
    dr.text((8, 6), text, font=font(20), fill=col, stroke_width=3, stroke_fill=(255, 255, 255))
    return t


def load_refs():
    src = json.loads((MODEL / "keyforms.src.json").read_text()); R = src["refs"]
    return {key: kd.load_ref(ROOT / R["diag"][key], kd.ref_map(R, key)) for _, key, _ in POSES}


async def shots(revs):
    """revs = { 名前: 版(None = 作業ツリー) } → { 名前: { キー: 絵 } }"""
    out = {}
    async with Page() as pg:
        for name, rev in revs.items():
            await pg.puppet("nj_" + name, rev=rev); out[name] = {}
            for _, key, params in POSES:
                await pg.pose("nj_" + name, params); out[name][key] = np.asarray((await pg.shot("nj_" + name)).convert("RGB"))
    return out


async def sheet(out, before, rev):
    """見本 / 前 / 後 の 3 段で、右上・左上と、崩れていない事を見る 上・右、マウス追従の角(右上・左上)を 1 枚に(あごの先を真ん中に同じ倍率で切る)"""
    import kf_lab as L
    src = json.loads((MODEL / "keyforms.src.json").read_text()); R = src["refs"]; rig = json.loads((MODEL / "rig.json").read_text())
    cols = [("右上", "1,1", {"angleX": 1, "angleY": 1}), ("左上", "-1,1", {"angleX": -1, "angleY": 1}), ("上", "0,1", {"angleY": 1}), ("右", "1,0", {"angleX": 1}),
            ("右上の追従の角", "1,1", L.follow_params(rig, 1, 1)), ("左上の追従の角", "-1,1", L.follow_params(rig, -1, 1))]
    rows = [("見本", (0, 90, 200)), ("前", (90, 90, 90)), ("後", (220, 0, 60))]; W, H, Z = 240, 190, 2
    sh = Image.new("RGB", (W * Z * len(cols), H * Z * 3), (255, 255, 255))
    async with Page() as pg:
        await pg.puppet("nj_b", rev=before); await pg.puppet("nj_a", rev=rev)
        for i, (name, key, params) in enumerate(cols):
            imgs = [kd.load_ref(ROOT / L.ref_path(R, key), kd.ref_map(R, key))]
            for k in ("nj_b", "nj_a"):
                await pg.pose(k, params); imgs.append(np.asarray((await pg.shot(k)).convert("RGB")))
            cs = []
            for im in imgs:
                try: cs.append(kd.detect(im)["chin"])
                except Exception: cs.append(None)
            for j, (im, (rn, colr)) in enumerate(zip(imgs, rows)):
                c = cs[j] or cs[2] or cs[0]; c = cs[2] if j == 1 and cs[2] else c      # 前と後は同じ所を切る(動いた分が見える)
                x0 = int(c[0] - W / 2 + (-25 if params.get("angleX", 0) > 0 else 25 if params.get("angleX", 0) < 0 else 0)); y0 = int(c[1] - 80)
                t = Image.fromarray(im).crop((x0, y0, x0 + W, y0 + H)).resize((W * Z, H * Z), Image.LANCZOS)
                ImageDraw.Draw(t).text((8, 6), f"{rn} {name if j or '追従' not in name else name[:2]}", font=font(20), fill=colr, stroke_width=3, stroke_fill=(255, 255, 255))
                sh.paste(t, (i * W * Z, j * H * Z))
    sh.save(out); print("書いた:", out, sh.size)


def fmt(v):
    return "—" if v is None else str(int(v))


def table(cols, res):
    """cols = 列の名前(見本・前・後 など)、res[向き][列] = 数字の表"""
    lines = ["あごの下と首のつなぎ目(px。tools/kf_neck_jaw.py)", "| 測った所 | " + " | ".join(f"{pn} {cn}" for pn, _, _ in POSES for cn in cols) + " |", "|---|" + "---|" * (len(cols) * len(POSES))]
    for k in KEYS:
        lines.append(f"| {k} | " + " | ".join(fmt(res[pn][cn][k]) for pn, _, _ in POSES for cn in cols) + " |")
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("cmd", nargs="?", default="table"); ap.add_argument("--before"); ap.add_argument("--rev"); ap.add_argument("--out")
    ap.add_argument("--sheet")
    a = ap.parse_args()
    rev = None if a.rev in (None, "work") else a.rev
    if a.sheet: asyncio.run(sheet(a.sheet, a.before or "HEAD", rev))
    revs = ({"前": a.before} if a.before and a.cmd != "check" else {}) | {"後" if a.before else "あい": rev}
    refs = load_refs(); S = asyncio.run(shots(revs))
    cols = ["見本"] + list(revs); res = {}; tiles = []
    for pn, key, _ in POSES:
        res[pn] = {}
        for cn in cols:
            img = refs[key] if cn == "見本" else S[cn][key]
            res[pn][cn], marks = measure(img)
            tiles.append(tile(img, marks, f"{cn} {pn}", (0, 90, 200) if cn == "見本" else (90, 90, 90) if cn == "前" else (220, 0, 60)))
    print(table(cols, res))
    if a.out:
        w, h = tiles[0].size; big = Image.new("RGB", (w * len(POSES), h * len(cols)), (255, 255, 255))
        for i, t in enumerate(tiles): big.paste(t, ((i // len(cols)) * w, (i % len(cols)) * h))
        big.save(a.out); print("書いた:", a.out, big.size)
    if a.cmd == "check":
        last = cols[-1]; bad = 0
        print(f"\n検査: {last} − 見本(許す幅 px)")
        print("| 測った所 | " + " | ".join(pn for pn, _, _ in POSES) + " | 許す幅 |\n|---|" + "---|" * (len(POSES) + 1))
        for k, tol in TOL.items():
            cells = []
            for pn, _, _ in POSES:
                x, y = res[pn][last][k], res[pn]["見本"][k]
                if x is None or y is None: cells.append("測れない"); continue
                ng = abs(x - y) > tol; bad += ng; cells.append(f"{x - y:+d}" + (" NG" if ng else ""))
            print(f"| {k} | " + " | ".join(cells) + f" | ±{tol} |")
        print("NG" if bad else "OK", f"(外れ {bad} 個)")
        sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
