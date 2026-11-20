"""色の調整(rig.json の color。絵は書き換えず、描く時にかける)を、段ごとに測る・並べて見せる。

  table [--rev <版>] [--group hair]                 今(元の絵のまま)/ 各段 の、その組の見えている画素の数字(正面)
  sheet --out <絵.png> [--face] [--rev <版>]         今 / 各段 を横に並べた 1 枚(--face = 顔まわりのアップ)
  video --out <動画.mp4> [--rev <版>]                左右に振る、今 / 各段 の 4 列
  same  [--rev <版>] --before <版>                   調整なし(use 無し)の正面の絵が、前の版と画素で同じか(違い = 終了コード 1)

測る所 = その組のレイヤーが正面で見えている画素(組だけを 1 色に塗って撮って決める)。
線 = 元の絵で明るさが lineAt[0] より暗い画素、影 = 明るさの 10%、明るい所 = 90%、照り = 元の絵で明るさ 0.93 以上。
撮るのは画面に出さないパペット(kf_cdp.py)。
"""
import argparse, base64, io, json, subprocess, sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont

import kf_cdp

FONT = "/System/Library/Fonts/ヒラギノ角ゴシック W6.ttc"
NAMES = {None: "今", "weak": "弱", "mid": "中", "strong": "強"}


def lum(a):
    return a[..., :3] @ np.array([0.299, 0.587, 0.114])


async def levels(pg, group):
    G = await pg.ev(f"window.__kfq['c'].rig.color?.[{json.dumps(group)}]||null")
    if not G:
        sys.exit(f"rig.json に color.{group} がありません")
    return G, [None] + list(G.get("levels", {}))


async def shot(pg, group, level, scale=1.0):
    await pg.ev(f"window.__kfq['c'].setColor({json.dumps(group)},{json.dumps(level)})")
    return await pg.shot("c", scale=scale)


async def front_shots(rev, group):
    async with kf_cdp.Page() as pg:
        await pg.puppet("c", rev=rev)
        await pg.pose("c")
        G, lv = await levels(pg, group)
        out = {n: np.asarray((await shot(pg, group, n)).convert("RGB")).astype(float) / 255 for n in lv}
        m = np.asarray((await shot(pg, group, {"lighten": 1, "to": [1, 0, 1], "line": 1})).convert("RGB")).astype(float) / 255
        mask = (m[..., 0] > 0.98) & (m[..., 1] < 0.02) & (m[..., 2] > 0.98)
        return G, lv, out, mask


def stats(img, base, mask, G):
    rgb, L, L0 = img[mask], lum(img)[mask], lum(base)[mask]
    mx, mn = rgb.max(1), rgb.min(1)
    S = (mx - mn) / np.maximum(mx, 1e-6)
    # 色相(度)。金髪 = 30〜40 度あたり。彩度の低い画素は入れない
    r, g, b = rgb[:, 0], rgb[:, 1], rgb[:, 2]
    d = np.maximum(mx - mn, 1e-6)
    h = np.where(mx == r, ((g - b) / d) % 6, np.where(mx == g, (b - r) / d + 2, (r - g) / d + 4)) * 60
    fill = L0 >= G["lineAt"][1]
    line = L0 < G["lineAt"][0]
    hi = L0 >= 0.93
    p10, p50, p90 = np.percentile(L[fill], [10, 50, 90])
    return {
        "明るさ 平均": L.mean() * 100, "彩度 平均": S.mean() * 100, "色相 度": np.median(h[S > 0.08]),
        "影(10%)": p10 * 100, "地(50%)": p50 * 100, "明るい所(90%)": p90 * 100, "影と明るい所の差": (p90 - p10) * 100,
        "線の明るさ": L[line].mean() * 100, "線 − 地(線の濃さ)": (p50 - L[line].mean()) * 100,
        "照りの明るさ": L[hi].mean() * 100, "照り − 地": (L[hi].mean() - p50) * 100,
        "白飛び(明るさ 99 以上)%": (L >= 0.99).mean() * 100,
        "影の彩度": S[fill & (L0 < np.percentile(L0[fill], 25))].mean() * 100,
    }


def cmd_table(a):
    G, lv, out, mask = kf_cdp.run(front_shots(a.rev, a.group))
    rows = {n: stats(out[n], out[None], mask, G) for n in lv}
    print(f"組 {a.group}: {G['layers']} / 見えている画素 {int(mask.sum())} px(正面・960 の絵・明るさと彩度は 0〜100)")
    print("| 項目 | " + " | ".join(NAMES.get(n, n) for n in lv) + " |")
    print("|---|" + "---|" * len(lv))
    for k in rows[None]:
        print(f"| {k} | " + " | ".join(f"{rows[n][k]:.1f}" for n in lv) + " |")
    print("| 設定 | — | " + " | ".join(json.dumps(G["levels"][n]) for n in lv[1:]) + " |")
    other = ~mask
    for n in lv[1:]:
        d = np.abs(out[n] - out[None]).max(2)
        print(f"{NAMES.get(n, n)}: 組の外で変わった画素(差 2/255 超)= {int(((d > 2 / 255) & other).sum())} px(髪が他の層と半透明で重なる所・縁)")


def label(im, text, size=30):
    d = ImageDraw.Draw(im)
    f = ImageFont.truetype(FONT, size)
    d.rectangle([0, 0, d.textlength(text, font=f) + 24, size + 18], fill=(255, 255, 255))
    d.text((12, 6), text, font=f, fill=(40, 40, 40))
    return im


def row(ims):
    W = sum(i.width for i in ims)
    o = Image.new("RGB", (W, ims[0].height), (255, 255, 255))
    x = 0
    for i in ims:
        o.paste(i, (x, 0))
        x += i.width
    return o


async def sheet(a):
    async with kf_cdp.Page() as pg:
        await pg.puppet("c", rev=a.rev)
        await pg.pose("c")
        G, lv = await levels(pg, a.group)
        ims = []
        for n in lv:
            im = (await shot(pg, a.group, n, scale=2.0 if a.face else 1.0)).convert("RGB")
            if a.face:
                im = im.crop([s * 2 for s in a.box])
            ims.append(label(im, NAMES.get(n, n)))
        row(ims).save(a.out)
        print(a.out)


async def video(a):
    async with kf_cdp.Page() as pg:
        await pg.puppet("c", rev=a.rev)
        await pg.pose("c")
        G, lv = await levels(pg, a.group)
        H = a.size
        ff = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{H * len(lv)}x{H}", "-r", str(a.fps), "-i", "-",
                               "-pix_fmt", "yuv420p", "-crf", "16", a.out], stdin=subprocess.PIPE)
        n = int(a.sec * a.fps)
        for i in range(n):
            t = i / a.fps
            ax = np.sin(2 * np.pi * t / a.period)
            js = ("(()=>{const p=window.__kfq['c'];p.set('angleX'," + f"{ax:.4f});p.update({1 / a.fps});p.clearColor=[1,1,1,1];p.resize({H});"
                  f"return {json.dumps(lv)}.map(l=>{{p.setColor({json.dumps(a.group)},l);p.render();return p.canvas.toDataURL('image/png')}})}})()")
            ims = [label(Image.open(io.BytesIO(base64.b64decode(u.split(",")[1]))).convert("RGB"), NAMES.get(l, l), 22) for u, l in zip(await pg.ev(js), lv)]
            ff.stdin.write(row(ims).tobytes())
        ff.stdin.close()
        ff.wait()
        print(a.out)


async def same(a):
    async with kf_cdp.Page() as pg:
        await pg.puppet("c", rev=a.rev)
        await pg.puppet("b", rev=a.before)
        worst = 0
        for name, P in [("正面", {}), ("右上", {"angleX": 1, "angleY": 1}), ("左下", {"angleX": -1, "angleY": -1})]:
            await pg.pose("c", P)
            await pg.pose("b", P)
            x = np.asarray(await pg.shot("c")).astype(int)
            y = np.asarray(await pg.shot("b")).astype(int)
            d = np.abs(x - y)
            print(f"{name}: 違う画素 {int((d.max(2) > 0).sum())} px・最大の差 {int(d.max())} / 255")
            worst = max(worst, int(d.max()))
        return worst


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["table", "sheet", "video", "same"])
    ap.add_argument("--rev", default=None)
    ap.add_argument("--before", default="HEAD")
    ap.add_argument("--group", default="hair")
    ap.add_argument("--out")
    ap.add_argument("--face", action="store_true")
    ap.add_argument("--box", type=int, nargs=4, default=[280, 40, 680, 440], help="--face で切り出す箱(モデルの px)")
    ap.add_argument("--size", type=int, default=480)
    ap.add_argument("--fps", type=int, default=30)
    ap.add_argument("--sec", type=float, default=6)
    ap.add_argument("--period", type=float, default=3)
    a = ap.parse_args()
    if a.rev == "work":
        a.rev = None
    if a.cmd == "table":
        cmd_table(a)
    elif a.cmd == "sheet":
        kf_cdp.run(sheet(a))
    elif a.cmd == "video":
        kf_cdp.run(video(a))
    else:
        sys.exit(1 if kf_cdp.run(same(a)) else 0)


if __name__ == "__main__":
    main()
