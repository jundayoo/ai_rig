"""首の後ろを、えりの布で埋める(じゅん「首の後ろ空いてる / もしかしたらサンタコスもかな?」)。

ai9(ニット)と ai7(サンタ)の胴の絵(topwear)は、首に隠れている所(首の後ろ)を「輪郭の線 + 肌」で塗ってある(生成の絵に首が描いてあった)。
首は頭と一緒に動くので、かしげ・体を回すと、首の横に胴の絵の肌のくさびと 2 本目の線が出ていた。ai6 は、えりの布を首の後ろまで塗ってあるので出ない。
ここでは、下ろした姿で首に完全に隠れている所(首の層のアルファ 255)のうち、ai6 で布の所を、となりの えりの布(首に重ならない所)を
首の縁で折り返して写して埋める(行ごと。左半分は左のえりから、右半分は右のえりから。柄は続く)。首の縁の半透明の所は触らない = 下ろした姿は 1 画素も変わらない。

使い方(作業ツリーで):
  uv run -q --with pillow --with numpy --with scipy python tools/kf_neckfill.py fill ai9          # models/ai9/layers/topwear.png を書き直す(何度流しても同じ)
  uv run -q --with websockets --with pillow --with numpy --with scipy python tools/kf_neckfill.py check   # 8 姿で首の横に見える胴の肌の画素(AI_RIG_MODEL のモデル。kf_health が呼ぶ)
ai9 は fill の後に kf_knit.py mask で色替えの印を作り直す。kf_knit.py dress / kf_santa.py dress で胴を作り直した時も、この fill を流す。
"""
import sys, os, json, argparse
import numpy as np, scipy.ndimage as ndi
from PIL import Image
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
W, HX = 960, 1400
lum = lambda a: a[..., 0] * 0.299 + a[..., 1] * 0.587 + a[..., 2] * 0.114


def skin(a):
    """肌(はっきり赤みのある所)。kf_knit.is_skin に、青みのあるファー(r ≒ b)を肌にしない条件を足した物"""
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    return (r - g > (g - b) + 5) & (r - g > 6) & (r > 160) & (r - b > 40)


def layers(m):
    return {l["name"]: l for l in json.load(open(f"{ROOT}/models/{m}/model.json"))["layers"]}


def canvas(m, name):
    L = layers(m)[name]; im = np.asarray(Image.open(f"{ROOT}/models/{m}/{L['file']}").convert("RGBA"), np.float32)
    o = np.zeros((HX, W, 4), np.float32); h, w = im.shape[:2]; y0, x0 = L["y"], L["x"]
    ys, xs = slice(max(0, y0), min(HX, y0 + h)), slice(max(0, x0), min(W, x0 + w))
    o[ys, xs] = im[ys.start - y0:ys.stop - y0, xs.start - x0:xs.stop - x0]
    return o


def fill(m):
    tw = canvas(m, "topwear"); t6 = canvas("ai6", "topwear"); nk = canvas(m, "neck")[..., 3]
    hidden = nk >= 255
    F = hidden & (t6[..., 3] > 0) & ~skin(t6[..., :3]) & (tw[..., 3] > 0)
    F[480:] = False
    clean = (tw[..., 3] > 200) & ~skin(tw[..., :3]) & (lum(tw[..., :3]) > 100) & (nk == 0)       # 写してよい布: 首に重ならない、肌でも輪郭の線でもない所
    clean = ndi.binary_erosion(clean, np.ones((5, 1), bool))         # 上下 2px も布の所だけ(えりの上の縁の線を横に引き伸ばさない)
    out = tw.copy(); done = np.zeros(F.shape, bool)
    for y in np.nonzero(F.any(1))[0]:
        xs = np.nonzero(F[y])[0]
        runs = np.split(xs, np.nonzero(np.diff(xs) > 1)[0] + 1)
        for r in runs:
            a, b = int(r[0]), int(r[-1])
            def src(start, step):
                got, x, gap = [], start, 0
                while 0 <= x < W and len(got) < 14 and gap <= 8:          # 縁から 14px まで(柄の 2〜3 目)を行ったり来たり
                    if clean[y, x]: got.append(x); gap = 0
                    elif got: break                 # 布が途切れたら(髪・肌)そこまで
                    else: gap += 1                  # 首の縁の線は飛ばす
                    x += step
                return got
            Ls, Rs = src(a - 1, -1), src(b + 1, 1)
            if not Ls and not Rs: continue
            mid = (a + b) / 2
            for x in range(a, b + 1):
                use = Ls if (x <= mid and Ls) or not Rs else Rs
                i = (x - a) if use is Ls else (b - x)
                k = i % (2 * len(use)); k = k if k < len(use) else 2 * len(use) - 1 - k      # 足りなければ行ったり来たり
                out[y, x, :3] = tw[y, use[k], :3]; done[y, x] = True
    rest = F & ~done                                                  # 写す布が横に無い行(えりの上の端など)は、上下の埋めた行から
    if rest.any() and done.any():
        iy, ix = ndi.distance_transform_edt(~done, return_distances=False, return_indices=True)
        out[rest, :3] = out[iy[rest], ix[rest], :3]
    n = int(done.sum() + rest.sum())
    L = layers(m)["topwear"]; f = f"{ROOT}/models/{m}/{L['file']}"
    w_, h_ = Image.open(f).size
    crop = out[L["y"]:L["y"] + h_, L["x"]:L["x"] + w_]
    old = np.asarray(Image.open(f).convert("RGBA"))
    new = np.uint8(np.clip(crop, 0, 255).round()); new[..., 3] = old[..., 3]
    Image.fromarray(new, "RGBA").save(f)
    print(f"{m}: 首の後ろを布で埋めた画素 {n}(埋める所 {int(F.sum())})・変わった画素 {int((np.abs(new.astype(int) - old.astype(int)).max(-1) > 0).sum())}")


POSES = [{}, {"angleZ": 1}, {"angleZ": -1}, {"angleX": 1}, {"angleX": -1}, {"angleX": 1, "angleZ": 1}, {"bodyX": 1}, {"bodyX": -1}]
LIMIT = 10


def check(rev=None):
    """首の輪郭のすぐ外 5px(y 395〜440)に見える、胴の絵の肌の画素(8 姿)。
    合否は くさび(太さ 3px 以上の肌のかたまり。3×3 で開いた後の画素)で 1 姿 10 まで(ai6 は 0)。
    すべての肌の画素(raw)は知らせだけ: 下ろした姿で首の縁の半透明の下にある 1〜2px の線と肌は、下ろした姿を変えないために埋めていない"""
    import asyncio
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import kf_cdp
    async def go():
        rows = []
        async with kf_cdp.Page() as pg:
            k = "neckfill"; await pg.puppet(k, rev=rev)
            async def sh(P, only=None):
                vis = (f"const O={json.dumps(only)};p.layers.forEach(L=>{{if(L.meta._v0===undefined)L.meta._v0=L.meta.visible;L.meta.visible=O.includes(L.name)&&L.meta._v0}});" if only
                       else "p.layers.forEach(L=>{if(L.meta._v0!==undefined)L.meta.visible=L.meta._v0});")
                await pg.pose(k, P, pre=vis + "if(p.setRecolor&&p.rig.recolor){p.setRecolor('knit',null);p.setRecolor('string',null)}")
                return np.asarray((await pg.shot_view(k, (0, 0, 960, 1400), bg=(0, 0, 0, 0))).convert("RGBA"), np.float32)
            for P in POSES:
                f = await sh(P); t = await sh(P, ["topwear"]); nm = (await sh(P, ["neck"]))[..., 3] > 127
                box = np.zeros(nm.shape, bool); box[395:440, 400:570] = True
                box &= ndi.binary_dilation(nm, iterations=5) & ~nm
                exp = box & (t[..., 3] > 200) & (np.abs(f[..., :3] - t[..., :3]).max(-1) < 8) & skin(t[..., :3])
                rows.append((int(ndi.binary_opening(exp, np.ones((3, 3), bool)).sum()), int(exp.sum())))
        return rows
    rows = asyncio.run(go())
    wedge = [w for w, _ in rows]; ok = max(wedge) <= LIMIT
    print(f"首の後ろの肌(首の横 5px に見える胴の絵の肌・8 姿): くさび {'・'.join(map(str, wedge))}・最大 {max(wedge)}(合格 {LIMIT} まで)"
          f"・細い線も入れた全部 {'・'.join(str(r) for _, r in rows)}{'' if ok else ' ← 外れ'}")
    return 0 if ok else 1


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("cmd", choices=["fill", "check"]); ap.add_argument("model", nargs="?"); ap.add_argument("--rev")
    a = ap.parse_args()
    if a.cmd == "fill": fill(a.model); return
    sys.exit(check(a.rev))


if __name__ == "__main__":
    main()
