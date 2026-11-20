#!/usr/bin/env python3
"""キーフォームの首振りの確認の絵と動画を作る(画面に出さないパペットで撮るので、見えている画面は変えない)。

  video: 首振りの往復(angleX -1→+1→-1、angleY +1→-1、ぐるっと 1 周)を、前(キーフォームなし = 小さい視差)と後で並べた動画
  sheet: 要所のコマを 1 枚に(左右の途中・±1 は見本と横並び・斜め・まばたき・口・表情 0〜9 と「-」)
  alive: 振り子とまばたきが動いているかを数字で(自動モードで 12 秒進めて、髪の振れとまばたきの回数を数える)
  numbers: 報告用の数字(目印の動きの表 = 画面 %、絵から拾い直した値どうしの比べ、すき間の点検)
  shape: 首の長さ(あご〜襟・影の V)と後ろ髪の輪郭の動きを見本と比べる(--before <git の版> で前後を並べる)
  compare: 上・下・左・右を、見本 / 前(--before の版)/ 後 で並べた 1 枚

使い方(ai_rig の中で):
  uv run -q --with websockets --with pillow --with numpy --with scipy python tools/kf_qa.py video --out docs/qa/cubism/turn_before_after.mp4
  uv run -q --with websockets --with pillow --with numpy --with scipy python tools/kf_qa.py sheet --out docs/qa/cubism/sheet.png
  uv run -q --with websockets --with pillow --with numpy --with scipy python tools/kf_qa.py alive
"""
import argparse, asyncio, json, math, shutil, subprocess, sys, tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).parent))
from kf_cdp import Page, ROOT
import kf_detect as kd

MODEL = ROOT / "models/ai4"
FONT = "/System/Library/Fonts/ヒラギノ角ゴシック W4.ttc"


def font(size):
    try: return ImageFont.truetype(FONT, size)
    except OSError: return ImageFont.load_default()


def label(im, text, size=18, fill=(230, 0, 70)):
    d = ImageDraw.Draw(im)
    d.text((8, 6), text, font=font(size), fill=fill, stroke_width=3, stroke_fill=(255, 255, 255))
    return im


def smooth(t): return t * t * (3 - 2 * t)


def trajectory(fps=30):
    """(秒, 始まり, 終わり) の区間をなめらかにつないだ (angleX, angleY) の列"""
    segs = [(0.5, (0, 0), (0, 0)), (0.5, (0, 0), (-1, 0)), (0.3, (-1, 0), (-1, 0)), (1.2, (-1, 0), (1, 0)), (0.4, (1, 0), (1, 0)), (1.2, (1, 0), (-1, 0)),
            (0.4, (-1, 0), (-1, 0)), (0.6, (-1, 0), (0, 0)), (0.5, (0, 0), (0, 0)), (0.6, (0, 0), (0, 1)), (0.4, (0, 1), (0, 1)), (1.2, (0, 1), (0, -1)),
            (0.4, (0, -1), (0, -1)), (0.6, (0, -1), (0, 0)), (0.5, (0, 0), (0, 0))]
    out = []
    for sec, a, b in segs:
        n = round(sec * fps)
        for i in range(n):
            t = smooth((i + 1) / n)
            out.append((a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t))
    # ぐるっと 1 周(斜めも通る)
    n = round(3.2 * fps)
    for i in range(n):
        t = (i + 1) / n; r = min(1, t * 5, (1 - t) * 5); th = 2 * math.pi * t
        out.append((r * math.sin(th), r * math.cos(th)))
    out += [(0, 0)] * round(0.6 * fps)
    return out


async def video(args):
    box, scale = (160, 10, 800, 650), 0.75
    tmp = Path(tempfile.mkdtemp(prefix="kfqa_"))
    traj = trajectory()
    crop = tuple(round(v * scale) for v in box)
    async with Page() as pg:
        await pg.puppet("before", rev=args.before, cubism=bool(args.before))     # 前 = --before の版(無ければキーフォームなし = 小さい視差)
        await pg.puppet("after")
        for k in ("before", "after"):
            await pg.pose(k)
        for n, (ax, ay) in enumerate(traj):
            tiles = []
            for k, name in (("before", "前"), ("after", "後")):
                await pg.ev(f"(()=>{{const p=window.__kfq[{json.dumps(k)}];p.set('angleX',{ax});p.set('angleY',{ay});p.update(1/30);return 1}})()")
                im = (await pg.shot(k, scale)).convert("RGB").crop(crop)
                tiles.append(label(im, f"{name}  X {ax:+.2f}  Y {ay:+.2f}", size=20))
            fr = Image.new("RGB", (tiles[0].width * 2, tiles[0].height), (255, 255, 255))
            fr.paste(tiles[0], (0, 0)); fr.paste(tiles[1], (tiles[0].width, 0))
            fr.save(tmp / f"f{n:04d}.png")
    out = Path(args.out); out.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", "30", "-i", str(tmp / "f%04d.png"), "-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2",
                    "-pix_fmt", "yuv420p", "-c:v", "libx264", "-crf", "18", str(out)], check=True)
    if args.keep:
        Path(args.keep).mkdir(parents=True, exist_ok=True)
        for i in range(0, len(traj), max(1, len(traj) // 24)): shutil.copy(tmp / f"f{i:04d}.png", Path(args.keep) / f"f{i:04d}.png")
    shutil.rmtree(tmp)
    print("書いた:", out, f"{len(traj)} コマ")


async def compare(args):
    """上・下・左・右を、見本(置き直した後)/ 前(--before の版)/ 後(今)で並べた 1 枚"""
    src = json.loads((MODEL / "keyforms.src.json").read_text())
    box = (250, 20, 710, 520); z = 0.82
    fit = lambda im: im.convert("RGB").crop(box).resize((round((box[2] - box[0]) * z), round((box[3] - box[1]) * z)), Image.LANCZOS)
    poses = (("上", "0,1", {"angleY": 1}), ("下", "0,-1", {"angleY": -1}), ("左", "-1,0", {"angleX": -1}), ("右", "1,0", {"angleX": 1}))
    rows = [[label(fit(Image.fromarray(kd.load_ref(ROOT / src["refs"]["keys"][key], kd.ref_map(src["refs"], key)))), f"見本 {name}", fill=(0, 90, 200)) for name, key, _ in poses]]
    async with Page() as pg:
        pups = ([("before", f"前({args.before})")] if args.before else []) + [("after", "後")]
        if args.before: await pg.puppet("before", rev=args.before)
        await pg.puppet("after")
        for k, nm in pups:
            row = []
            for name, _, params in poses:
                await pg.pose(k, params)
                row.append(label(fit(await pg.shot(k)), f"あい {nm} {name}"))
            rows.append(row)
    w, h = rows[0][0].size
    sh = Image.new("RGB", (w * 4, h * len(rows)), (40, 40, 40))
    for r, row in enumerate(rows):
        for i, t in enumerate(row): sh.paste(t, (i * w, r * h))
    out = Path(args.out); out.parent.mkdir(parents=True, exist_ok=True)
    sh.save(out); print("書いた:", out, sh.size)


async def sheet(args):
    src = json.loads((MODEL / "keyforms.src.json").read_text())
    rig = json.loads((MODEL / "rig.json").read_text())
    box = (290, 40, 680, 500); z = 0.82
    W, H = round((box[2] - box[0]) * z), round((box[3] - box[1]) * z)
    fit = lambda im: im.convert("RGB").crop(box).resize((W, H), Image.LANCZOS)
    ref = lambda key: fit(Image.fromarray(kd.load_ref(ROOT / src["refs"]["keys"][key], kd.ref_map(src["refs"], key))))
    rows = []
    async with Page() as pg:
        await pg.puppet("s")
        async def rig_tile(text, params, expr=None, vowel=None, b=box, size=None):
            await pg.pose("s", params, expr, pre=f"p.setVowel({json.dumps(vowel)})" if vowel else "")
            im = (await pg.shot("s")).convert("RGB").crop(b)
            return label(im.resize(size or (W, H), Image.LANCZOS), text)
        rows.append([await rig_tile(f"angleX {v:+.1f}", {"angleX": v}) for v in (-1, -0.5, 0, 0.5, 1)])
        rows.append([label(ref("-1,0"), "見本 横 b(左へ)", fill=(0, 90, 200)), await rig_tile("あい angleX -1(口 あ)", {"angleX": -1, "mouthOpen": 1}, vowel="a"),
                     label(ref("1,0"), "見本 横 a(右へ)", fill=(0, 90, 200)), await rig_tile("あい angleX +1(口 あ)", {"angleX": 1, "mouthOpen": 1}, vowel="a"),
                     await rig_tile("あい 正面(口 あ)", {"mouthOpen": 1}, vowel="a")])
        rows.append([label(ref("0,1"), "見本 上", fill=(0, 90, 200)), await rig_tile("あい angleY +1(口 あ)", {"angleY": 1, "mouthOpen": 1}, vowel="a"),
                     label(ref("0,-1"), "見本 下", fill=(0, 90, 200)), await rig_tile("あい angleY -1(口 あ)", {"angleY": -1, "mouthOpen": 1}, vowel="a"),
                     await rig_tile("あい angleY -0.5", {"angleY": -0.5})])
        rows.append([await rig_tile(t, p) for t, p in (("右上 (1, 1)", {"angleX": 1, "angleY": 1}), ("右下 (1, -1)", {"angleX": 1, "angleY": -1}), ("左上 (-1, 1)", {"angleX": -1, "angleY": 1}),
                                                     ("左下 (-1, -1)", {"angleX": -1, "angleY": -1}), ("右 + かしげ(angleZ 1)", {"angleX": 1, "angleZ": 1}))])
        rows.append([await rig_tile(t, p) for t, p in (("左 目閉じ", {"angleX": -1, "eyeOpenL": 0, "eyeOpenR": 0}), ("右 目閉じ", {"angleX": 1, "eyeOpenL": 0, "eyeOpenR": 0}),
                                                     ("右 目線 左", {"angleX": 1, "eyeX": -1}), ("下 目閉じ", {"angleY": -1, "eyeOpenL": 0, "eyeOpenR": 0}), ("上 目半分", {"angleY": 1, "eyeOpenL": 0.5, "eyeOpenR": 0.5}))])
        # 表情 0〜9 と「-」を、左右に向けて(顔だけ小さく)
        names = [None] + list(rig.get("expressions", {}))[:10]
        fb = (330, 170, 640, 430); fs = (round(W * 5 / 11), round(W * 5 / 11 * (fb[3] - fb[1]) / (fb[2] - fb[0])))
        for ax in (1, -1):
            rows.append([await rig_tile(f"{i if i < 10 else '-'} {(rig['expressions'][n].get('label') if n else 'ふつう')}", {"angleX": ax}, n, b=fb, size=fs) for i, n in enumerate(names)])
    width = max(sum(t.width for t in r) for r in rows)
    sh = Image.new("RGB", (width, sum(r[0].height for r in rows)), (40, 40, 40))
    y = 0
    for r in rows:
        x = 0
        for t in r: sh.paste(t, (x, y)); x += t.width
        y += r[0].height
    out = Path(args.out); out.parent.mkdir(parents=True, exist_ok=True)
    sh.save(out); print("書いた:", out, sh.size)


async def alive(args):
    """振り子とまばたきが動いているか。(1) 自動モードで 12 秒(首も振る)、(2) 調整パネルの「首を振って試す」と同じ動き
    (angleX を 1.4 秒で 0 → +1 → 0 → −1 → 0、そのあと 3 秒待つ)と、同じ形の上下(angleY)。前 = --before の版(無ければキーフォームなし)"""
    shake = ("(P)=>{const p=window.__kfq[K];p.releaseAll();p.auto=false;p.shakeX=0;p.reset(7);for(const k of ['breath','angleX','angleY','angleZ'])p.set(k,0);for(let i=0;i<60;i++)p.update(1/60);"
             "const during={},after={},m=(o,h)=>{for(const n in h)o[n]=Math.max(o[n]||0,Math.abs(h[n]))};"
             "for(let i=1;i<=84;i++){p.set(P,Math.sin(i/84*Math.PI*2));p.update(1/60);m(during,p.hairState())}p.set(P,0);"
             "for(let i=0;i<180;i++){p.update(1/60);if(i>=30)m(after,p.hairState())}const end={};m(end,p.hairState());"
             "const r=(o)=>Object.fromEntries(Object.entries(o).map(([k,v])=>[k,Math.round(v*10)/10]));return {during:r(during),after:r(after),end:r(end)}}")
    async with Page() as pg:
        res = {}
        pups = (("before", "前(" + (args.before or "キーフォームなし") + ")"), ("after", "後"))
        await pg.puppet("before", rev=args.before, cubism=bool(args.before)); await pg.puppet("after")
        for k, _ in pups:
            auto = await pg.ev("(()=>{const p=window.__kfq[" + json.dumps(k) + "];p.releaseAll();p.auto=true;p.reset(7);let blinks=0,prev=1,minOpen=1;const peak={};"
                               "for(let i=0;i<360;i++){const t=i/30;p.set('angleX',Math.sin(t*2*Math.PI*0.5));p.update(1/30);const o=p.get('eyeOpenL');if(o<0.5&&prev>=0.5)blinks++;prev=o;minOpen=Math.min(minOpen,o);"
                               "const h=p.hairState();for(const n in h)peak[n]=Math.max(peak[n]||0,Math.abs(h[n]))}"
                               "for(const n in peak)peak[n]=Math.round(peak[n]*10)/10;return {blinks,minOpen:Math.round(minOpen*100)/100,peak}})()")
            sx = await pg.ev("((K)=>(" + shake + ")('angleX'))(" + json.dumps(k) + ")")
            sy = await pg.ev("((K)=>(" + shake + ")('angleY'))(" + json.dumps(k) + ")")
            res[k] = (auto, sx, sy)
        print("(1) 自動 12 秒(首を左右に振り続ける)\n| | まばたきの回数 | 目のいちばん閉じた値 | 毛先の振れの最大 px |\n|---|---|---|---|")
        for k, name in pups: print(f"| {name} | {res[k][0]['blinks']} | {res[k][0]['minOpen']} | {json.dumps(res[k][0]['peak'])} |")
        for idx, title in ((1, "(2) 首を左右に振って試す(1.4 秒で 1 往復 → 3 秒待つ)"), (2, "(3) 同じ形で上下(angleY)")):
            print(f"\n{title}\n| | 振っている間の毛先の最大 px | 止めて 0.5〜3 秒の最大 px | 3 秒後 px |\n|---|---|---|---|")
            for k, name in pups:
                r = res[k][idx]; print(f"| {name} | {json.dumps(r['during'])} | {json.dumps(r['after'])} | {json.dumps(r['end'])} |")


async def numbers(args):
    """報告用の数字: (1) 目印の動き(画面 %)と差、(2) 絵から同じ決まりで拾い直した値どうしの比べ、(3) すき間の点検"""
    import numpy as np
    from scipy import ndimage as ndi
    from scipy.spatial import cKDTree
    src = json.loads((MODEL / "keyforms.src.json").read_text())
    T = json.loads((MODEL / "keyforms.targets.json").read_text())
    KEYS = {"1,0": (1, 0), "-1,0": (-1, 0), "0,1": (0, 1), "0,-1": (0, -1)}
    NAME = {"1,0": "横 a(+1)", "-1,0": "横 b(-1)", "0,1": "上(+1)", "0,-1": "下(-1)"}
    names = ["画面左の目 中心", "画面右の目 中心", "鼻", "口(上くちびるの真ん中)", "あごの先", "前髪の真ん中の先", "前髪の左の切れ目", "前髪の右の切れ目", "前髪の分け目(根元)", "画面左の耳 真ん中", "画面右の耳 真ん中"]
    async with Page() as pg:
        await pg.puppet("n")
        rows = {}
        for key, (ax, ay) in KEYS.items():
            items = [l for l in T["landmarks"] if l["key"] == key and l["name"] in names]
            got = await pg.points("n", [[l["layer"], l["p"][0], l["p"][1]] for l in items], {"angleX": ax, "angleY": ay})
            for l, g in zip(items, got): rows.setdefault(l["name"], {})[key] = (l, g)
        pc = lambda v: f"{v / 9.6:+.1f}%"
        print("(1) 目印の動き = 正面からどれだけ動くか(画面 960px に対する %)。目標 = 見本の中での動き、差 = あい − 目標(px)\n")
        print("| 目印 | " + " | ".join(f"{NAME[k]} 目標 x, y | あい x, y | 差 px" for k in KEYS) + " |\n|---|" + "---|---|---|" * 4)
        for n in names:
            cells = []
            for k in KEYS:
                if k not in rows.get(n, {}): cells += ["—", "—", "—"]; continue
                l, g = rows[n][k]; p, q = l["p"], l["q"]
                tm, rm = (q[0] - p[0], q[1] - p[1]), (g[0] - p[0], g[1] - p[1])
                cells += [f"{pc(tm[0])}, {pc(tm[1])}", f"{pc(rm[0])}, {pc(rm[1])}", f"{rm[0] - tm[0]:+.1f}, {rm[1] - tm[1]:+.1f}"]
            print(f"| {n} | " + " | ".join(cells) + " |")
        print("\n(2) 絵から同じ決まり(kf_detect)で拾い直した値(見本 → あい・差 px)。目印の計算を通さない点検。口は あ の口どうし\n")
        print("| 向き | あごの先 | 口の真ん中 x・上くちびる y | 鼻 | あごの線どうしの距離 平均 / 最大 |\n|---|---|---|---|---|")
        for key, (ax, ay) in KEYS.items():
            ref = kd.detect(kd.load_ref(ROOT / src["refs"]["keys"][key], kd.ref_map(src["refs"], key))); ref.update(src["refs"].get("manual", {}).get(key, {}))
            await pg.pose("n", {"angleX": ax, "angleY": ay, "mouthOpen": 1})
            rig = kd.detect(np.asarray((await pg.shot("n")).convert("RGB")))
            await pg.pose("n", {"angleX": ax, "angleY": ay})
            rig0 = kd.detect(np.asarray((await pg.shot("n")).convert("RGB")))
            d, _ = cKDTree(rig["jaw"]).query(ref["jaw"])
            c = lambda a, b: f"({a[0]:.0f}, {a[1]:.0f}) → ({b[0]:.0f}, {b[1]:.0f})・({b[0] - a[0]:+.1f}, {b[1] - a[1]:+.1f})"
            m = lambda r: (r["mouth"]["cx"], r["mouth"]["top"])
            print(f"| {NAME[key]} | {c(ref['chin'], rig['chin'])} | {c(m(ref), m(rig))} | {c(ref['nose'], rig0['nose']) if 'nose' in ref and 'nose' in rig0 else '—'} | {d.mean():.2f} / {d.max():.1f} |")
        # すき間: 絵にかこまれた透けた所(背景につながっていない穴)のうち、後ろ髪の絵にもともとある毛束の間の透き間を除いた物。
        # 髪の輪郭ごと動くようになったので、「正面の輪郭の内側が透けたか」では数えられない
        only_back = "for(const L of p.layers){if(L.meta.__o===undefined)L.meta.__o=L.meta.opacity??1;L.meta.opacity=L.name==='back hair'?L.meta.__o:0}"
        all_on = "for(const L of p.layers){if(L.meta.__o!==undefined)L.meta.opacity=L.meta.__o}"
        async def gaps(params):
            await pg.pose("n", params, pre=all_on)
            m = np.asarray(await pg.shot("n", bg=(0, 0, 0, 0)))[..., 3] > 128
            await pg.pose("n", params, pre=only_back)
            b = np.asarray(await pg.shot("n", bg=(0, 0, 0, 0)))[..., 3] > 128
            own = ndi.binary_dilation(ndi.binary_fill_holes(b) & ~b, iterations=2)
            return int(((ndi.binary_fill_holes(m) & ~m) & ~own)[:440].sum())
        rest = await gaps({})
        bad, n = [], 0
        for ax in (-1, -0.5, 0, 0.5, 1):
            for ay in (-1, -0.5, 0, 0.5, 1):
                n += 1
                h = await gaps({"angleX": ax, "angleY": ay})
                if h > rest: bad.append((ax, ay, h))
        await pg.pose("n", {}, pre=all_on)
        print(f"\n(3) すき間の点検: 頭と首のあたり(y < 440)で、絵にかこまれた透けた画素(後ろ髪の絵にもともとある毛束の間は除く)。正面 = {rest}。angleX × angleY の {n} 個の姿(かしげ無し)で、正面より増えた姿 = {len(bad)} 個 {bad}")


def _neck(img):
    """絵から首まわりを測る: あごの先・首の横のフードの上の縁・首の影の V の先(あごの下で濃い肌が明るい肌に変わる所)"""
    import numpy as np
    from scipy import ndimage as ndi
    d = kd.detect(img); c = d["_cls"]; chin = d["chin"]
    def hood(xs):
        ys = [370 + np.nonzero(c[370:480, x] == kd.BLUE)[0].min() for x in xs if (c[370:480, x] == kd.BLUE).any()]
        return float(np.median(ys)) if ys else float("nan")
    hood_y = (hood(range(425, 441)) + hood(range(524, 540))) / 2
    x = int(round(chin[0])); y0 = int(chin[1]) + 6
    g = ndi.uniform_filter1d(img[y0:y0 + 70, x - 2:x + 3, 1].astype(float).mean(1), 3)
    step = np.nonzero(g[4:] - g[:-4] > 10)[0]              # 濃い肌 → 明るい肌の最初の段
    v = y0 + int(step[0]) + 2 if len(step) else float("nan")
    return {"chin": chin[1], "hood": hood_y, "v": v}


def _outline(img):
    """髪の外の線: 行ごとの左右の端(y 120〜360)と、上の縁(x 432・482・532)"""
    import numpy as np
    fg = kd.classify(img) != kd.BG
    L = [float(np.nonzero(fg[y])[0].min()) for y in range(120, 361, 40)]
    R = [float(np.nonzero(fg[y])[0].max() + 1) for y in range(120, 361, 40)]
    T = [float(np.nonzero(fg[:, x])[0].min()) for x in (432, 482, 532)]
    return np.array(L), np.array(R), np.array(T)


async def shape(args):
    """首の長さと後ろ髪の輪郭を、見本と比べる(前 = --before の版、後 = 今の作業ツリー)"""
    import numpy as np
    src = json.loads((MODEL / "keyforms.src.json").read_text())
    KEYS = {"0,1": ("上", {"angleY": 1}), "0,-1": ("下", {"angleY": -1}), "-1,0": ("左(横 b)", {"angleX": -1}), "1,0": ("右(横 a)", {"angleX": 1})}
    ref_img = lambda key: kd.load_ref(ROOT / (src["refs"]["keys"][key] if key else src["refs"]["front"]), kd.ref_map(src["refs"], key))
    async with Page() as pg:
        pup = [("後", "a", None)] + ([("前", "b", args.before)] if args.before else [])
        for _, k, rev in pup: await pg.puppet(k, rev=rev)
        async def rig_img(k, params):
            await pg.pose(k, params)
            return np.asarray((await pg.shot(k)).convert("RGB"))
        rf = {None: ref_img(None)}; rf.update({key: ref_img(key) for key in KEYS})
        rg = {k: {None: await rig_img(k, {})} for _, k, _ in pup}
        for _, k, _ in pup:
            for key, (_, params) in KEYS.items(): rg[k][key] = await rig_img(k, params)
    print("(1) 首(上向き)。あごの先・首の横のフードの上の縁・首の影の V の先の高さ(y px)。見本の上向きは襟の高さをあいにそろえて置いた物(refs.shift)\n")
    print("| | あごの先 | フードの上の縁 | あご − フード(− = あごが上に出る) | 影の V の先 | あご → V |\n|---|---|---|---|---|---|")
    rows = [("見本 正面", _neck(rf[None])), ("見本 上", _neck(rf["0,1"]))]
    for nm, k, _ in reversed(pup): rows += [(f"あい {nm} 正面", _neck(rg[k][None])), (f"あい {nm} 上", _neck(rg[k]["0,1"]))]
    for nm, n in rows:
        print(f"| {nm} | {n['chin']:.0f} | {n['hood']:.0f} | {n['chin'] - n['hood']:+.0f} | {n['v']:.0f} | {n['v'] - n['chin']:.0f} |")
    print("\n(2) 後ろ髪の輪郭の動き(正面からの差 px。左の端・右の端 = y 120〜360 の 7 行の平均の横の動き、上の縁 = x 432・482・532 の平均の縦の動き)\n")
    hdr = " | ".join(f"あい {nm}" for nm, _, _ in reversed(pup))
    print(f"| 向き | 所 | 見本 | {hdr} | " + " | ".join(f"見本とのずれ {nm}" for nm, _, _ in reversed(pup)) + " |\n|---|---|---|" + "---|" * (2 * len(pup)))
    o_ref0 = _outline(rf[None]); o_rig0 = {k: _outline(rg[k][None]) for _, k, _ in pup}
    for key, (name, _) in KEYS.items():
        o_ref = _outline(rf[key])
        for i, part in enumerate(("左の端 x", "右の端 x", "上の縁 y")):
            mr = float((o_ref[i] - o_ref0[i]).mean())
            ms = [float((_outline(rg[k][key])[i] - o_rig0[k][i]).mean()) for _, k, _ in reversed(pup)]
            print(f"| {name} | {part} | {mr:+.1f} | " + " | ".join(f"{m:+.1f}" for m in ms) + " | " + " | ".join(f"{m - mr:+.1f}" for m in ms) + " |")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["video", "sheet", "alive", "numbers", "shape", "compare"])
    ap.add_argument("--before", help="shape / alive / compare / video: 前として比べる git の版(video は無ければキーフォームなし)")
    ap.add_argument("--out", default="out.png")
    ap.add_argument("--keep", help="video: 途中のコマを 24 枚ほど残すフォルダ")
    a = ap.parse_args()
    # 撮っている途中で見えているページが読み直されると、画面に出さないパペットも消える。その時は最初からやり直す
    for attempt in range(5):
        try:
            asyncio.run({"video": video, "sheet": sheet, "alive": alive, "numbers": numbers, "shape": shape, "compare": compare}[a.cmd](a))
            break
        except (RuntimeError, KeyError, TypeError) as e:
            if attempt == 4 or not any(k in str(e) for k in ("undefined", "読み直された", "__kfq", "null")): raise
            print("ページが読み直されたのでやり直す:", str(e)[:120], flush=True)
