#!/usr/bin/env python3
"""首まわりを、見本とあいで同じ倍率で並べて測る(docs/qa/cubism/neck_compare.png と表)。
測る所: あごの下の影(長さ・色・濃さ・幅)、首の幅(あごの 12px 下・35px 下)と左右の線の傾き、あごの線の幅(とがり)、フードの青い縁の上端、水色の縁の上端、鎖骨の線の高さ、首のまわりの髪。
横向きは、あごの真下が服になるので、影と首の幅の行は当てにならない(正面と上の列を見る)。見本は置き直しなし(体の位置を同じにして比べる)。

使い方: uv run -q --with websockets --with pillow --with numpy --with scipy python tools/kf_neck_compare.py docs/qa/cubism/neck_compare.png
"""
import sys, json, asyncio
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy import ndimage as ndi
sys.path.insert(0, '/Users/jun/dev/tools/ai_rig/tools')
from kf_cdp import Page, ROOT
import kf_detect as kd
src = json.load(open(ROOT / 'models/ai4/keyforms.src.json'))
font = lambda n: ImageFont.truetype("/System/Library/Fonts/ヒラギノ角ゴシック W6.ttc", n)
SK = (kd.SKIN, kd.SHADE)

def measure(img):
    d = kd.detect(img); c = d["_cls"]; a = img.astype(int)
    cx, cy = int(round(d["chin"][0])), int(d["chin"][1])
    M = {"あごの先 x": cx, "あごの先 y": cy}
    # 影の V の先(あごの下で濃い肌 → 明るい肌に変わる所)
    g = ndi.uniform_filter1d(a[cy + 6:cy + 90, cx - 2:cx + 3, 1].astype(float).mean(1), 3)
    st = np.nonzero(g[4:] - g[:-4] > 10)[0]; st = st[st >= 6]
    v = cy + 6 + int(st[0]) + 2 if len(st) else cy + 40
    M["あごの下の影の長さ(あごの先 → 影の先)"] = v - cy
    sh = a[cy + 6:v - 3, cx - 5:cx + 6].reshape(-1, 3).mean(0); lit = a[v + 5:v + 15, cx - 5:cx + 6].reshape(-1, 3).mean(0)
    M["影の色(R,G,B)"] = tuple(int(x) for x in sh); M["影の下の肌の色"] = tuple(int(x) for x in lit)
    M["影の濃さ(下の肌との G の差)"] = int(lit[1] - sh[1])
    # 影の幅: 影の高さの真ん中の行で、影の色(下の肌より G が 12 以上暗い肌)が続く幅
    ym = (cy + 6 + v) // 2; row = a[ym, :, 1]; sk = np.isin(c[ym], SK)
    dark = sk & (row < lit[1] - 12)
    def run(mask, x):
        if not mask[x]: return 0, x, x
        l = x
        while l > 0 and mask[l - 1]: l -= 1
        r = x
        while r < len(mask) - 1 and mask[r + 1]: r += 1
        return r - l + 1, l, r
    M["影の幅(影の高さの真ん中)"] = run(dark, cx)[0]
    # 首の幅: あごの先の 12px 下・35px 下で、あごの真下を含む肌の幅と、左右の線の傾き
    w1, l1, r1 = run(np.isin(c[cy + 12], SK), cx); w2, l2, r2 = run(np.isin(c[cy + 35], SK), cx)
    M["首の幅(あごの 12px 下)"] = w1; M["首の幅(あごの 35px 下)"] = w2
    M["首の左の線の傾き(度。+ = 下が外へ)"] = round(float(np.degrees(np.arctan2(l1 - l2, 23))), 1)
    M["首の右の線の傾き(度。+ = 下が外へ)"] = round(float(np.degrees(np.arctan2(r2 - r1, 23))), 1)
    # あごの線の形: あごの先から 8px・24px 上での、あごの線の幅
    jaw = d["jaw"]
    for up in (8, 24):
        xs = jaw[jaw[:, 1] >= cy - up][:, 0]; M[f"あごの線の幅(先から {up}px 上)"] = int(xs.max() - xs.min())
    # フードの内側の青い縁の上端(体は動かないので、決まった x で)
    for x in (400, 440, 524, 564):
        col = np.nonzero(c[370:480, x] == kd.BLUE)[0]; M[f"フードの青い縁の上端 y(x={x})"] = int(370 + col.min()) if len(col) else None
    # フードの明るい水色の縁(内側の V)の上端: x=440 / 524 で、青の下の肌の次に来る水色
    for x in (440, 524):
        colr, colg, colb = a[440:560, x, 0], a[440:560, x, 1], a[440:560, x, 2]
        cy_ = np.nonzero((colb > 170) & (colg > 150) & (colr < 120))[0]; M[f"水色の縁の上端 y(x={x})"] = int(440 + cy_.min()) if len(cy_) else None
    # 鎖骨の線: 影の先より下の肌で、まわりより暗い細い線(x = 真ん中 ±20〜50)
    ys = []
    for x in list(range(cx - 50, cx - 19, 3)) + list(range(cx + 20, cx + 51, 3)):
        col = a[v + 8:v + 80, x, 1].astype(float); skc = np.isin(c[v + 8:v + 80, x], SK + (kd.OTHER,))
        base = ndi.median_filter(col, 15); dip = (base - col > 14) & skc
        if dip.any(): ys.append(v + 8 + int(np.nonzero(dip)[0][0]))
    M["鎖骨の線の高さ y"] = int(np.median(ys)) if ys else None
    # 髪が首にかかる量: あごの先のまわり(横 ±60・上 5〜下 70)の髪の画素と、あごの 20px 下の行での左右の髪の間
    M["首のまわりの髪の画素(横 ±60・縦 −5〜+70)"] = int((c[cy - 5:cy + 70, cx - 60:cx + 60] == kd.HAIR).sum())
    row = c[cy + 20] == kd.HAIR
    l = np.nonzero(row[:cx])[0]; r = np.nonzero(row[cx:])[0]
    M["左右の髪の間(あごの 20px 下)"] = int((cx + r.min()) - l.max()) if len(l) and len(r) else None
    return M, (cx, cy)

def tile(img, c, text, col):
    box = (c[0] - 120, c[1] - 75, c[0] + 120, c[1] + 125)
    t = Image.fromarray(img).crop(box).resize((432, 360), Image.LANCZOS)
    ImageDraw.Draw(t).text((8, 6), text, font=font(20), fill=col, stroke_width=3, stroke_fill=(255, 255, 255)); return t

async def main(out):
    poses = [("正面", None, {}), ("上", "0,1", {"angleY": 1}), ("右", "1,0", {"angleX": 1}), ("左", "-1,0", {"angleX": -1})]
    corners = [("右上の角", {"angleX": 1, "angleY": 1, "angleZ": -0.25, "eyeX": 1, "eyeY": 1}), ("右下の角", {"angleX": 1, "angleY": -1, "angleZ": -0.25, "eyeX": 1, "eyeY": -1}),
               ("左上の角", {"angleX": -1, "angleY": 1, "angleZ": 0.25, "eyeX": -1, "eyeY": 1}), ("左下の角", {"angleX": -1, "angleY": -1, "angleZ": 0.25, "eyeX": -1, "eyeY": -1})]
    R = {}; tiles = []
    async with Page() as pg:
        await pg.puppet('n')
        for i, (name, key, params) in enumerate(poses):
            ref = kd.load_ref(ROOT / (src['refs']['keys'][key] if key else src['refs']['front']), kd.ref_map(src['refs'], None))   # 見本は置き直しなし(体の位置を同じに)
            await pg.pose('n', params); rig = np.asarray((await pg.shot('n')).convert('RGB'))
            mr, cr = measure(ref); mg, cg = measure(rig); R[name] = (mr, mg)
            await pg.pose('n', corners[i][1]); cor = np.asarray((await pg.shot('n')).convert('RGB'))
            try: cc = measure(cor)[1]
            except Exception: cc = cg
            tiles += [tile(ref, cr, f"見本 {name}", (0, 90, 200)), tile(rig, cg, f"あい {name}", (220, 0, 60)), tile(cor, cc, f"あい {corners[i][0]}(追従)", (220, 0, 60))]
    sh = Image.new('RGB', (432 * 3, 360 * 4))
    for i, t in enumerate(tiles): sh.paste(t, ((i % 3) * 432, (i // 3) * 360))
    sh.save(out); print('書いた:', out, sh.size)
    keys = list(R["正面"][0].keys())
    print("| 測った所 | " + " | ".join(f"{n} 見本 | あい | 差" for n in R) + " |\n|---|" + "---|---|---|" * len(R))
    for k in keys:
        cells = []
        for n in R:
            a, b = R[n][0][k], R[n][1][k]
            diff = (b - a) if isinstance(a, (int, float)) and isinstance(b, (int, float)) else ""
            cells += [str(a), str(b), (f"{diff:+.0f}" if diff != "" else "")]
        print(f"| {k} | " + " | ".join(cells) + " |")
asyncio.run(main(sys.argv[1]))
