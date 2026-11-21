#!/usr/bin/env python3
"""キーフォームの首振りの確認の絵と動画を作る(画面に出さないパペットで撮るので、見えている画面は変えない)。

  video: 首振りの往復(angleX -1→+1→-1、angleY +1→-1、ぐるっと 1 周)を、前(キーフォームなし = 小さい視差)と後で並べた動画
  sheet: 要所のコマを 1 枚に(左右の途中・±1 は見本と横並び・斜め・まばたき・口・表情 0〜9 と「-」)
  alive: 振り子とまばたきが動いているかを数字で(自動モードで 12 秒進めて、髪の振れとまばたきの回数を数える)
  numbers: 報告用の数字(目印の動きの表 = 画面 %、絵から拾い直した値どうしの比べ、すき間の点検)
  shape: 首の長さ(あご〜襟・影の V)と後ろ髪の輪郭の動きを見本と比べる(--before <git の版> で前後を並べる)
  compare: 上・下・左・右・正面を、見本 / 前(--before の版)/ 後 で並べた 1 枚
  ratios: 顔の中の比(目→口・口→あご・目→あご。閉じ口で測る)を前後で
  fareye: 奥の目が目の横の房(前髪)に隠れていないか(外の端の隠れ px。左右・斜め・追従の角・首を速く振った時)
  diag: 斜めの目(見本 / 前 / 後 の絵・目の形の表・上下左右の目が --keep <版> と同じか)
  gaps: 前髪と後ろ髪の間の透け(空き)を、向き・かしげ・揺らした直後で数える(--out でいちばん透けた姿の拡大)
  outline: 髪の外の輪郭(行ごとの左右の端)の動きを見本と比べる(F18)。表と、--out で 見本 / 前(--before)/ 後 の 1 枚(青い点 = 見本どおりならここに来る線)
  hem: 胸から下の切れ目(服の下の端と髪の下の端)。服より下に出ている髪の画素(0 が正)(F34)
  crown: 頭頂(頭のてっぺんの髪・後ろ髪の頭頂)の横の動き ÷ 顔の真ん中の横の動き(全キー)。0.2 を超えたら動きすぎ(F31)
  lockfollow: 横の房(もみあげ)の内の縁の動き ÷ 頭の動き(行ごと。手前の側)。目の高さ 0.6・目より下 0.38 より小さいと、房が頭について来ていない(F30)
  lockgap: 手前の側の横の房(前髪の絵)の内側の線と、顔の縁の間のすき間(px)。正面より増えたら、房が顔から離れている(F18)。--out で 前(--before)/ 後 の絵
  mirror: 左右の対(右↔左・右上↔左上・右下↔左下)と上・下で、動きが左右対称か(鏡に映した差 px)。--out で 対を並べた 見本 / 前(--before)/ 後 の 1 枚(F19)
  cheek: 奥の頬の幅(あごの先 → 奥の側の見えている肌の端)と、顔の面積・縦の長さを見本と比べる(F21)。--before で前後、--out で 見本 / 前 / 後 の 1 枚、--keep <版> で目の点が変わっていないか
  bangslip: 下向きで、前髪の根元(分け目)が頭のてっぺんの髪の上をすべる量(F23)。目の縦の動きに対する比。--before で前後、--out で 前 / 後 の 1 枚
  tilt: かしげの量を比べる動画と止め絵(F17。値は変えない)。マウスの的を 右 → 右上 → 左上 → 左 → 左下 → 右下 と動かし、かしげ = −angleX × 0.25 / 0.5 / 0.75 / 1.0 と、
        上向きの時だけ強くする案(−angleX × (0.25 + 0.5 × max(angleY, 0)))を横に並べる。--out <mp4>(同じ名前の .png に角 4 つと左右の止め絵)
  maxref: 向ける MAX は見本の向きまで(F17)。マウス追従の角で、見本に無い成分(かしげ angleZ・目線)がどれだけ足されているかの表。
          --out <mp4> で、角めぐりを「かしげ 今のまま / 半分 / 0」で並べた動画と、角 4 つの止め絵(同じ名前の .png)。値は変えない(動画の中だけ)

使い方(ai_rig の中で):
  uv run -q --with websockets --with pillow --with numpy --with scipy python tools/kf_qa.py video --out docs/qa/cubism/turn_before_after.mp4
  uv run -q --with websockets --with pillow --with numpy --with scipy python tools/kf_qa.py sheet --out docs/qa/cubism/sheet.png
  uv run -q --with websockets --with pillow --with numpy --with scipy python tools/kf_qa.py alive
"""
import argparse, asyncio, json, math, shutil, subprocess, sys, tempfile
from pathlib import Path
import kf_model

from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).parent))
from kf_cdp import Page, ROOT
import kf_detect as kd

MODEL = kf_model.DIR


def _rig(): return json.loads((MODEL / "rig.json").read_text())
def _cx(): return _rig()["head"]["center"][0]                       # 顔の真ん中の x(あいは 482)
def _pivot_y(): return _rig()["head"]["pivot"][1]                   # 首の支点の高さ(あいは 440)
def _canvas(): c = json.loads((MODEL / "model.json").read_text())["canvas"]; return c["h"], c["w"]      # 絵の大きさ(高さ, 幅。あいは 960, 960)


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
    box = (230, 20, 730, 600); z = 0.66
    fit = lambda im: im.convert("RGB").crop(box).resize((round((box[2] - box[0]) * z), round((box[3] - box[1]) * z)), Image.LANCZOS)
    poses = (("上", "0,1", {"angleY": 1}), ("下", "0,-1", {"angleY": -1}), ("左", "-1,0", {"angleX": -1}), ("右", "1,0", {"angleX": 1}), ("正面", None, {}))
    rows = [[label(fit(Image.fromarray(kd.load_ref(ROOT / (src["refs"]["keys"][key] if key else src["refs"]["front"]), kd.ref_map(src["refs"], key)))), f"見本 {name}", fill=(0, 90, 200)) for name, key, _ in poses]]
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
    sh = Image.new("RGB", (w * len(poses), h * len(rows)), (40, 40, 40))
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
            return int(((ndi.binary_fill_holes(m) & ~m) & ~own)[:_pivot_y()].sum())
        rest = await gaps({})
        bad, n = [], 0
        for ax in (-1, -0.5, 0, 0.5, 1):
            for ay in (-1, -0.5, 0, 0.5, 1):
                n += 1
                h = await gaps({"angleX": ax, "angleY": ay})
                if h > rest: bad.append((ax, ay, h))
        await pg.pose("n", {}, pre=all_on)
        print(f"\n(3) すき間の点検: 頭と首のあたり(y < {_pivot_y()})で、絵にかこまれた透けた画素(後ろ髪の絵にもともとある毛束の間は除く)。正面 = {rest}。angleX × angleY の {n} 個の姿(かしげ無し)で、正面より増えた姿 = {len(bad)} 個 {bad}")


async def ratios(args):
    """顔の中の比(正面との比。閉じ口で測る): 目→口・口→あご・目→あご・目と目の間。前 = --before の版。動画の決まり(measure.md)と比べる"""
    import numpy as np
    T = json.loads((MODEL / "keyforms.targets.json").read_text())["landmarks"]
    by = {}
    for l in T: by.setdefault(l["name"], l)
    meta = {l["name"]: l for l in json.loads((MODEL / "model.json").read_text())["layers"]}["mouth_close"]
    items = [["eyelash", *by["画面左の目 中心"]["p"]], ["eyelash", *by["画面右の目 中心"]["p"]], ["mouth_close", meta["x"] + meta["w"] / 2, meta["y"] + meta["h"] / 2], ["face", *by["あごの先"]["p"]]]
    poses = (("下", 0, -1), ("右下", 1, -1), ("左下", -1, -1), ("上", 0, 1), ("右上", 1, 1), ("左上", -1, 1), ("右", 1, 0), ("左", -1, 0), ("下 0.5", 0, -0.5), ("右下 0.5", 0.5, -0.5), ("左下 0.5", -0.5, -0.5))
    def meas(g):
        eL, eR, m, c = (np.array(v) for v in g)
        M = (eL + eR) / 2
        return {"目→口": m[1] - M[1], "口→あご": c[1] - m[1], "目→あご": c[1] - M[1], "目と目の間": eR[0] - eL[0], "あごの横(目の真ん中から)": c[0] - M[0], "口の横(目の真ん中から)": m[0] - M[0]}
    async with Page() as pg:
        pups = ([("b", "前")] if args.before else []) + [("a", "後")]
        if args.before: await pg.puppet("b", rev=args.before)
        await pg.puppet("a")
        print("正面との比(閉じ口の真ん中・あごの先・目の中心。pointAt)。横の 2 列は px(目の真ん中からの横の離れ)。動画の決まり: 下で 目→あご 0.74〜0.80・口→あご 0.62〜0.72\n")
        print("| 向き | " + " | ".join(f"{q} {nm}" for q in ("目→口", "口→あご", "目→あご", "目と目の間", "あごの横(目の真ん中から)", "口の横(目の真ん中から)") for _, nm in pups) + " |\n|---|" + "---|" * (6 * len(pups)))
        R = {}
        for k, _ in pups:
            f0 = meas(await pg.points(k, items, {}))
            for name, ax, ay in poses:
                f = meas(await pg.points(k, items, {"angleX": ax, "angleY": ay}))
                R[k, name] = {q: (f[q] if "横" in q else f[q] / f0[q]) for q in f}
        for name, _, _ in poses:
            print(f"| {name} | " + " | ".join((f"{R[k, name][q]:+.0f}px" if "横" in q else f"{R[k, name][q]:.2f}") for q in ("目→口", "口→あご", "目→あご", "目と目の間", "あごの横(目の真ん中から)", "口の横(目の真ん中から)") for k, _ in pups) + " |")


async def gaps(args):
    """前髪と後ろ髪の間の透け(空き)の点検。絵にかこまれた透けた所(背景につながっていない穴)のうち、前髪(前髪・頭のてっぺんの髪)に接している物を数える。
    後ろ髪の毛束どうしの間(後ろ髪だけに接している穴)は、絵にもともとある透き間なので別に数える。
    見る姿: 上下左右・斜め・途中、かしげ ±1、揺らした直後(shakeX ±200 で 1 秒揺さぶってから 0 に戻して 1〜20 コマ)"""
    import numpy as np
    from scipy import ndimage as ndi
    only = lambda names: "for(const L of p.layers){if(L.meta.__o===undefined)L.meta.__o=L.meta.opacity??1;L.meta.opacity=" + json.dumps(names) + ".includes(L.name)?L.meta.__o:0}"
    all_on = "for(const L of p.layers){if(L.meta.__o!==undefined)L.meta.opacity=L.meta.__o}"
    async def alpha(pg, k, pre):
        await pg.ev(f"(()=>{{const p=window.__kfq[{json.dumps(k)}];{pre};return 1}})()")
        return np.asarray(await pg.shot(k, bg=(0, 0, 0, 0)))[..., 3]
    async def measure(pg, k):
        A = await alpha(pg, k, all_on)
        Fh = await alpha(pg, k, only(["front hair", "hair top"])) > 128
        await pg.ev(f"(()=>{{const p=window.__kfq[{json.dumps(k)}];{all_on};return 1}})()")
        m = A > 128
        hole = ndi.binary_fill_holes(m) & ~m
        hole[600:] = False
        lab, n = ndi.label(hole)
        near = ndi.binary_dilation(Fh, iterations=3)
        front = np.zeros_like(hole)
        for i in range(1, n + 1):
            c = lab == i
            if (c & near).any(): front |= c
        return int(front.sum()), int(hole.sum() - front.sum()), front, A
    states = [(f"({ax:+.1f}, {ay:+.1f})", {"angleX": ax, "angleY": ay}, None) for ax in (-1, -0.5, 0, 0.5, 1) for ay in (-1, -0.5, 0, 0.5, 1)]
    states += [(f"({ax:+.0f}, {ay:+.0f}) かしげ {az:+.0f}", {"angleX": ax, "angleY": ay, "angleZ": az}, None) for ax in (-1, 0, 1) for ay in (-1, 0, 1) for az in (-1, 1)]
    states += [(f"({ax:+.0f}, {ay:+.0f}) 揺らした直後 +{fr} コマ", {"angleX": ax, "angleY": ay}, fr) for ax, ay in ((0, 0), (-1, 0), (1, 0), (0, 1), (0, -1), (-1, -1), (1, 1)) for fr in (1, 6, 12, 20)]
    shake = "for(let i=0;i<60;i++){p.shakeX=200*Math.sin(i/30*2*Math.PI);p.update(1/60)}p.shakeX=0;"
    async with Page() as pg:
        pups = ([("b", "前")] if args.before else []) + [("a", "後")]
        if args.before: await pg.puppet("b", rev=args.before)
        await pg.puppet("a")
        res = {k: [] for k, _ in pups}
        worst = {}
        for k, _ in pups:
            last = None
            for name, params, fr in states:
                if fr is None:
                    await pg.pose(k, params)
                else:
                    key = (params.get("angleX"), params.get("angleY"))
                    if last != key or fr == 1:
                        await pg.pose(k, params)
                        await pg.ev(f"(()=>{{const p=window.__kfq[{json.dumps(k)}];for(let i=0;i<30;i++)p.update(1/60);{shake}return 1}})()")
                        last = key; done = 0
                    await pg.ev(f"(()=>{{const p=window.__kfq[{json.dumps(k)}];for(let i=0;i<{fr - done};i++)p.update(1/60);return 1}})()"); done = fr
                f, own, mask, A = await measure(pg, k)
                res[k].append((name, f, own))
                if k not in worst or f > worst[k][0]: worst[k] = (f, name, mask, A, params, fr)
        rest = {k: res[k][12] for k, _ in pups}
        print("前髪に接している透け(= 前髪と後ろ髪の間の空き)の画素の数。かっこ = 後ろ髪の毛束の間だけの透け(絵にもともとある透き間)\n")
        print("| 姿 | " + " | ".join(f"あい {nm}" for _, nm in pups) + " |\n|---|" + "---|" * len(pups))
        for i, (name, _, _) in enumerate(states):
            if any(res[k][i][1] > 0 for k, _ in pups) or name.startswith("(+0.0, +0.0)"):
                print(f"| {name} | " + " | ".join(f"{res[k][i][1]}({res[k][i][2]})" for k, _ in pups) + " |")
        for k, nm in pups:
            v = [r[1] for r in res[k]]
            print(f"\nあい {nm}: {len(states)} 個の姿のうち、前髪に接した透けがある = {sum(1 for x in v if x > 0)} 個・合計 {sum(v)} 画素・最大 {max(v)} 画素({worst[k][1]})")
        # いちばん透けた姿の拡大(透けを赤で)
        if args.out and args.out != "out.png":
            tiles = []
            for k, nm in pups:
                f, name, mask, A, params, fr = worst[k]
                if f == 0: continue
                ys, xs = np.nonzero(mask); cx, cy = int(xs.mean()), int(ys.mean())
                bx = (max(0, cx - 110), max(0, cy - 110), max(0, cx - 110) + 220, max(0, cy - 110) + 220)
                for bg in ((1, 1, 1, 1), (0.12, 0.12, 0.15, 1)):
                    await pg.pose(k, params) if fr is None else None
                    im = np.asarray((await pg.shot(k, bg=bg)).convert("RGB")).copy()
                    t = Image.fromarray(im).crop(bx).resize((440, 440), Image.LANCZOS)
                    tiles.append(label(t, f"あい {nm} {name}"))
                im2 = np.asarray((await pg.shot(k)).convert("RGB")).copy(); im2[mask] = (255, 0, 0)
                tiles.append(label(Image.fromarray(im2).crop(bx).resize((440, 440), Image.NEAREST), f"透け {f}px(赤)"))
            if tiles:
                sh = Image.new("RGB", (440 * 3, 440 * ((len(tiles) + 2) // 3)), (40, 40, 40))
                for i, t in enumerate(tiles): sh.paste(t, ((i % 3) * 440, (i // 3) * 440))
                sh.save(args.out); print("書いた:", args.out, sh.size)


async def fareye(args):
    """奥の目が、目の横の房(前髪)の下に隠れていないかの点検。目の絵(まつ毛・白目・黒目)だけと前髪だけを別々に撮って重ね、
    目の外の端が前髪に隠れている幅(px)と、目の外側 1/3 のうち隠れている割合を出す。正面より増えたら「隠れ始めた」。
    見る姿: 左右・斜め・マウス追従の角(かしげ ±0.25・目線つき)・途中。最後に、首を速く振った時(揺れものの遅れ)の最大も出す。
    見本とは、見えている目の箱の幅(同じ決まりで色から拾う)で比べる"""
    import numpy as np
    src = json.loads((MODEL / "keyforms.src.json").read_text())
    only = lambda names: "for(const L of p.layers){if(L.meta.__o===undefined)L.meta.__o=L.meta.opacity??1;L.meta.opacity=" + json.dumps(names) + ".includes(L.name)?L.meta.__o:0}"
    all_on = "for(const L of p.layers){if(L.meta.__o!==undefined)L.meta.opacity=L.meta.__o}"
    cols = np.arange(_canvas()[1])[None, :]
    async def eyes(pg, k):
        """今の姿のまま(pose し直さない)、目ごとの [幅, 見えている幅, 外の端の隠れ px, 外 1/3 の隠れた割合]"""
        sh = lambda pre: pg.ev(f"(()=>{{const p=window.__kfq[{json.dumps(k)}];{pre};return 1}})()")
        await sh(only(["eyelash", "eyewhite", "irides"])); E = np.asarray(await pg.shot(k, bg=(0, 0, 0, 0)))[..., 3] > 128
        await sh(only(["front hair"])); F = np.asarray(await pg.shot(k, bg=(0, 0, 0, 0)))[..., 3] > 128
        await sh(all_on)
        xs = np.nonzero(E.any(0))[0]; mid = (xs.min() + xs.max()) / 2
        out = {}
        for side, m in (("L", E & (cols < mid)), ("R", E & (cols >= mid))):
            xx = np.nonzero(m.any(0))[0]; x0, x1 = xx.min(), xx.max() + 1; w = x1 - x0
            vx = np.nonzero((m & ~F).any(0))[0]
            outer = (cols < x0 + w / 3) if side == "L" else (cols >= x1 - w / 3)
            out[side] = [int(w), int(vx.max() + 1 - vx.min()), int(vx.min() - x0) if side == "L" else int(x1 - vx.max() - 1), float((m & F & outer).sum() / max(1, (m & outer).sum()))]
        return out
    poses = [("正面", {}, None), ("右(横 a)", {"angleX": 1}, "R"), ("左(横 b)", {"angleX": -1}, "L"), ("右 0.5", {"angleX": 0.5}, "R"), ("左 0.5", {"angleX": -0.5}, "L"),
             ("右上", {"angleX": 1, "angleY": 1}, "R"), ("右下", {"angleX": 1, "angleY": -1}, "R"), ("左上", {"angleX": -1, "angleY": 1}, "L"), ("左下", {"angleX": -1, "angleY": -1}, "L"),
             ("右上 追従の角", {"angleX": 1, "angleY": 1, "angleZ": -0.25, "eyeX": 1, "eyeY": 1}, "R"), ("右下 追従の角", {"angleX": 1, "angleY": -1, "angleZ": -0.25, "eyeX": 1, "eyeY": -1}, "R"),
             ("左上 追従の角", {"angleX": -1, "angleY": 1, "angleZ": 0.25, "eyeX": -1, "eyeY": 1}, "L"), ("左下 追従の角", {"angleX": -1, "angleY": -1, "angleZ": 0.25, "eyeX": -1, "eyeY": -1}, "L")]
    print("見本の、見えている目の箱の幅(px。色から拾う): " + "・".join(
        f"{nm} 左 {d['eyeL']['w']:.0f} / 右 {d['eyeR']['w']:.0f}" for nm, d in ((nm, kd.detect(kd.load_ref(ROOT / (src['refs']['keys'][key] if key else src['refs']['front']), kd.ref_map(src['refs'], key)))) for nm, key in (("正面", None), ("右", "1,0"), ("左", "-1,0")))))
    tiles = []
    async with Page() as pg:
        pups = ([("b", "前")] if args.before else []) + [("a", "後")]
        if args.before: await pg.puppet("b", rev=args.before)
        await pg.puppet("a")
        print("\n奥の目(正面は両目)の、[絵の幅 / 見えている幅 / 外の端が前髪に隠れている px / 外側 1/3 の隠れた割合]\n")
        print("| 向き | " + " | ".join(f"あい {nm}" for _, nm in pups) + " |\n|---|" + "---|" * len(pups))
        rest = {}
        for name, params, far in poses:
            cells = []
            for k, nm in pups:
                await pg.pose(k, params)
                e = await eyes(pg, k)
                if far is None: rest[k] = max(e["L"][2], e["R"][2]); cells.append(" ・ ".join(f"{e[sd][0]} / {e[sd][1]} / {e[sd][2]} / {100 * e[sd][3]:.0f}%" for sd in "LR"))
                else:
                    flag = " ← 正面より隠れる" if e[far][2] > rest[k] + 3 else ""
                    cells.append(f"{e[far][0]} / {e[far][1]} / {e[far][2]} / {100 * e[far][3]:.0f}%{flag}")
                if name in ("右(横 a)", "左(横 b)", "左上 追従の角", "左下 追従の角", "右下 追従の角") and args.out != "out.png":
                    await pg.pose(k, params)
                    img = (await pg.shot(k)).convert("RGB")
                    await pg.pose(k, params, pre=only(["eyelash"]))
                    A = np.asarray(await pg.shot(k, bg=(0, 0, 0, 0)))[..., 3] > 128
                    await pg.pose(k, params, pre=all_on)
                    xs = np.nonzero(A.any(0))[0]; ys = np.nonzero(A.any(1))[0]
                    cx = int(xs.min() + 25) if far == "L" else int(xs.max() - 25); cy = int((ys.min() + ys.max()) / 2)
                    tiles.append(label(img.crop((cx - 80, cy - 65, cx + 80, cy + 65)).resize((400, 325), Image.LANCZOS), f"あい {nm} {name}"))
            print(f"| {name} | " + " | ".join(cells) + " |")
        # 首を速く振った時(マウス追従と同じなめらかさ tau 0.18 秒で 0 → ±1 → 0)。揺れもの(横の房)の遅れで隠れる分
        print("\n首を速く振った時(0.18 秒のなめらかさで 0 → ±1、1.2 秒)の、奥の目の外の端が前髪に隠れる px の最大(かっこ = 止まった時)\n")
        print("| 振り方 | " + " | ".join(f"あい {nm}" for _, nm in pups) + " |\n|---|" + "---|" * len(pups))
        for name, tgt, far in (("正面 → 左", -1, "L"), ("正面 → 右", 1, "R")):
            cells = []
            for k, nm in pups:
                await pg.pose(k, {})
                await pg.ev(f"(()=>{{const p=window.__kfq[{json.dumps(k)}];for(let i=0;i<30;i++)p.update(1/60);return 1}})()")
                x, peak, t_peak = 0.0, 0, 0
                for f in range(36):
                    for _ in range(2):
                        x += (tgt - x) * (1 - math.exp(-(1 / 60) / 0.18))
                        await pg.ev(f"(()=>{{const p=window.__kfq[{json.dumps(k)}];p.set('angleX',{x});p.update(1/60);return 1}})()")
                    e = await eyes(pg, k)
                    if e[far][2] > peak: peak, t_peak = e[far][2], (f + 1) / 30
                cells.append(f"{peak}px({t_peak:.2f} 秒後。止まった時 {e[far][2]}px)")
            print(f"| {name} | " + " | ".join(cells) + " |")
    if tiles:
        n = len(pups)
        sh = Image.new("RGB", (400 * n, 325 * (len(tiles) // n)), (40, 40, 40))
        for i, t in enumerate(tiles): sh.paste(t, ((i % n) * 400, (i // n) * 325))
        sh.save(args.out); print("書いた:", args.out, sh.size)


async def outline(args):
    """髪の外の輪郭の動きを、見本と比べる(F18。じゅん「見本がある横向きでも髪の毛はちょっと違う」)。
    行ごとの左右の端(絵のいちばん外の画素)の x が、正面からどれだけ動くかを、見本(正面の見本 → その向きの見本)とあい(正面 → その向き)で測る。
    あいの絵と見本の絵は正面でも輪郭が少し違うので、位置ではなく動きで比べる。見本の枠で切れた行は使わない"""
    import numpy as np
    src = json.loads((MODEL / "keyforms.src.json").read_text()); R = src["refs"]
    KEYS = [("1,0", "右", {"angleX": 1}), ("-1,0", "左", {"angleX": -1}), ("0,1", "上", {"angleY": 1}), ("0,-1", "下", {"angleY": -1}),
            ("1,1", "右上", {"angleX": 1, "angleY": 1}), ("1,-1", "右下", {"angleX": 1, "angleY": -1}), ("-1,1", "左上", {"angleX": -1, "angleY": 1}), ("-1,-1", "左下", {"angleX": -1, "angleY": -1})]
    path = lambda key: ROOT / (R["front"] if key is None else R["keys"].get(key) or R.get("diag", {})[key])
    ys = list(range(100, 441, 20))
    def edges(img, frame=None):
        fg = kd.classify(img) != kd.BG; out = {}
        for y in ys:
            xs = np.nonzero(fg[y])[0]
            out[y] = (None if frame is not None and xs[0] <= frame[0] + 3 else int(xs[0]), None if frame is not None and xs[-1] >= frame[2] - 4 else int(xs[-1]))
        return out
    def frame_of(key):
        m = kd.ref_map(R, key); W_, H_ = Image.open(path(key)).size
        return [m[2], m[3], m[2] + W_ * m[0], m[3] + H_ * m[1]]
    async with Page() as pg:
        pup = ([("前", "ob", args.before)] if args.before else []) + [("後", "oa", None)]
        for _, k, rev in pup: await pg.puppet(k, rev=rev)
        async def shot(k, params):
            await pg.pose(k, params); return np.asarray((await pg.shot(k)).convert("RGB"))
        ref0 = kd.load_ref(path(None), kd.ref_map(R, None)); e_ref0 = edges(ref0, frame_of(None))
        rig0 = {k: await shot(k, {}) for _, k, _ in pup}; e_rig0 = {k: edges(rig0[k]) for _, k, _ in pup}
        rows, tiles = [], []
        for key, name, params in KEYS:
            ref = kd.load_ref(path(key), kd.ref_map(R, key)); e_ref = edges(ref, frame_of(key))
            mv_ref = {y: tuple((e_ref[y][i] - e_ref0[y][i]) if e_ref[y][i] is not None and e_ref0[y][i] is not None else None for i in (0, 1)) for y in ys}
            row = [name, mv_ref]; trow = [(ref, f"見本 {name}", (0, 90, 200), None)]
            for nm, k, _ in pup:
                img = await shot(k, params); e = edges(img)
                mv = {y: tuple(e[y][i] - e_rig0[k][y][i] for i in (0, 1)) for y in ys}
                goal = [(e_rig0[k][y][i] + mv_ref[y][i], y) for y in ys for i in (0, 1) if mv_ref[y][i] is not None]
                row.append(mv); trow.append((img, f"{nm} {name}", (220, 0, 60) if nm == "後" else (90, 90, 90), goal))
            rows.append(row); tiles.append(trow)
    names = [nm for nm, _, _ in pup]
    print("(1) 髪の外の輪郭の動き(正面からの横の動き px。行 = y 100〜440 の 20px おき。左の端 / 右の端)。頭についた所 = y 100〜300 の平均、首の横 = y 320〜440 の平均\n")
    print("| 向き | 所 | 見本 | " + " | ".join(f"あい {n}" for n in names) + " | " + " | ".join(f"見本とのずれ {n}" for n in names) + " |\n|---|---|---|" + "---|" * (2 * len(names)))
    summ = []
    for name, mv_ref, *got in rows:
        dev = {n: [] for n in names}
        for part, i, yr in (("左の端・頭についた所", 0, (100, 300)), ("右の端・頭についた所", 1, (100, 300)), ("左の端・首の横", 0, (320, 440)), ("右の端・首の横", 1, (320, 440))):
            yy = [y for y in ys if yr[0] <= y <= yr[1] and mv_ref[y][i] is not None]
            if not yy: print(f"| {name} | {part} | 枠で切れて測れない |" + " |" * (2 * len(names))); continue
            r = float(np.mean([mv_ref[y][i] for y in yy])); gs = [float(np.mean([g[y][i] for y in yy])) for g in got]
            print(f"| {name} | {part} | {r:+.1f} | " + " | ".join(f"{g:+.1f}" for g in gs) + " | " + " | ".join(f"{g - r:+.1f}" for g in gs) + " |")
        for n, g in zip(names, got):
            d = [abs(g[y][i] - mv_ref[y][i]) for y in ys for i in (0, 1) if mv_ref[y][i] is not None]; dev[n] = (float(np.mean(d)), float(np.max(d)))
        summ.append((name, dev))
    print("\n(2) 輪郭のずれ(あいの動き − 見本の動き の大きさ。全部の行・左右の端。平均 / 最大 px)\n")
    print("| 向き | " + " | ".join(f"{n}: ずれ 平均 / 最大" for n in names) + " |\n|---|" + "---|" * len(names))
    for name, dev in summ:
        print(f"| {name} | " + " | ".join(f"{dev[n][0]:.1f} / {dev[n][1]:.0f}" for n in names) + " |")
    if args.out == "out.png": return
    box = (180, 20, 780, 500); tw, th = 420, 336
    def tile(img, text, col, goal):
        im = Image.fromarray(img).convert("RGB"); d = ImageDraw.Draw(im)
        for x, y in goal or []: d.ellipse([x - 3, y - 3, x + 3, y + 3], fill=(0, 110, 255), outline=(255, 255, 255))
        return label(im.crop(box).resize((tw, th), Image.LANCZOS), text, size=20, fill=col)
    n = len(tiles[0]); sh = Image.new("RGB", (tw * n * 2, th * 4), (255, 255, 255))
    for r, trow in enumerate(tiles):
        for c, t in enumerate(trow): sh.paste(tile(*t), ((r // 4) * tw * n + c * tw, (r % 4) * th))
    sh.save(args.out); print("書いた:", args.out, sh.size, "(青い点 = あいの正面の輪郭に、見本の輪郭の動きを足した位置。輪郭がここに来れば見本どおり)")


async def lockgap(args):
    """手前の側の横の房と顔の縁の間のすき間の点検(F18。じゅん「右向いてるのに左の横髪が逆にいくっていうw」)。
    耳より前に垂れる横の房は頭の前側にあるので、顔と同じ向きに動く。横を向いた時、手前の側(向いた向きと逆の側)の房が顔から離れると、間に耳や後ろ髪が見える。
    顔の絵だけ・前髪の絵だけを別々に撮り、顔の縦の 60〜88%(目の下〜ほほ)の行ごとに、顔のいちばん外の画素から外へ、前髪の画素に当たるまでの px を数える
    (顔の縁に前髪が重なっていれば 0)。正面(左右とも)の値を超えたら「離れた」"""
    import numpy as np
    only = lambda names: "for(const L of p.layers){if(L.meta.__o===undefined)L.meta.__o=L.meta.opacity??1;L.meta.opacity=" + json.dumps(names) + ".includes(L.name)?L.meta.__o:0}"
    all_on = "for(const L of p.layers){if(L.meta.__o!==undefined)L.meta.opacity=L.meta.__o}"
    poses = [("正面", {}, 0), ("右", {"angleX": 1}, 1), ("左", {"angleX": -1}, -1), ("右 0.5", {"angleX": 0.5}, 1), ("左 0.5", {"angleX": -0.5}, -1),
             ("右上", {"angleX": 1, "angleY": 1}, 1), ("右下", {"angleX": 1, "angleY": -1}, 1), ("左上", {"angleX": -1, "angleY": 1}, -1), ("左下", {"angleX": -1, "angleY": -1}, -1),
             ("右上 追従の角", {"angleX": 1, "angleY": 1, "angleZ": -0.25, "eyeX": 1, "eyeY": 1}, 1), ("右下 追従の角", {"angleX": 1, "angleY": -1, "angleZ": -0.25, "eyeX": 1, "eyeY": -1}, 1),
             ("左上 追従の角", {"angleX": -1, "angleY": 1, "angleZ": 0.25, "eyeX": -1, "eyeY": 1}, -1), ("左下 追従の角", {"angleX": -1, "angleY": -1, "angleZ": 0.25, "eyeX": -1, "eyeY": -1}, -1)]
    def gap(Fc, Hr, side):
        """side: -1 = 画面左の側、+1 = 画面右の側。返り: (最大, 平均, すき間のある行の数, 行の数)"""
        ys = np.nonzero(Fc.any(1))[0]; y0, y1 = ys.min(), ys.max(); out = []
        for y in range(int(y0 + 0.60 * (y1 - y0)), int(y0 + 0.88 * (y1 - y0)), 3):
            xs = np.nonzero(Fc[y])[0]
            if not len(xs): continue
            x = xs.min() if side < 0 else xs.max(); g = 0
            while g < 80 and 0 <= x + side * g < Hr.shape[1] and not Hr[y, x + side * g]: g += 1
            out.append(g)
        out = np.array(out); return int(out.max()), float(out.mean()), int((out > 0).sum()), len(out)
    async with Page() as pg:
        pup = ([("前", "lb", args.before)] if args.before else []) + [("後", "la", None)]
        for _, k, rev in pup: await pg.puppet(k, rev=rev)
        res, tiles = {}, []
        for name, params, turn in poses:
            row = []
            for nm, k, _ in pup:
                await pg.pose(k, params); sh = lambda pre: pg.ev(f"(()=>{{const p=window.__kfq[{json.dumps(k)}];{pre};return 1}})()")
                await sh(only(["face"])); Fc = np.asarray(await pg.shot(k, bg=(0, 0, 0, 0)))[..., 3] > 128
                await sh(only(["front hair"])); Hr = np.asarray(await pg.shot(k, bg=(0, 0, 0, 0)))[..., 3] > 128
                await sh(all_on)
                res[nm, name] = [gap(Fc, Hr, sd) for sd in ((-1, 1) if turn == 0 else (-turn,))]
                if args.out != "out.png" and name in ("右", "左", "右上", "左上", "右下", "左下"):
                    row.append(label((await pg.shot(k)).convert("RGB").crop((250, 150, 714, 480)).resize((371, 264), Image.LANCZOS), f"{nm} {name}", size=20, fill=(220, 0, 60) if nm == "後" else (90, 90, 90)))
            if row: tiles.append(row)
    names = [nm for nm, _, _ in pup]; f = lambda g: f"{g[0]} / {g[1]:.1f} / {g[2]}"
    print("手前の側の横の房と顔の縁の間のすき間(px。最大 / 平均 / すき間のある行の数。行 = 顔の縦の 60〜88% を 3px おき)。正面は 画面左の側・画面右の側\n")
    print("| 向き | 手前の側 | " + " | ".join(f"あい {n}" for n in names) + " |\n|---|---|" + "---|" * len(names))
    for name, _, turn in poses:
        side = "左右とも" if turn == 0 else ("画面左" if turn > 0 else "画面右")
        print(f"| {name} | {side} | " + " | ".join("・".join(f(g) for g in res[n, name]) for n in names) + " |")
    base = {n: max(g[0] for g in res[n, "正面"]) for n in names}
    for n in names:
        over = [(name, res[n, name][0][0]) for name, _, t in poses if t and res[n, name][0][0] > base[n]]
        print(f"\nあい {n}: 正面の最大 {base[n]}px を超えた向き = " + ("なし" if not over else "・".join(f"{a} {b}px" for a, b in over)))
    if args.out != "out.png":
        sh_ = Image.new("RGB", (371 * len(tiles[0]) * 2, 264 * 3), (255, 255, 255))
        for i, row in enumerate(tiles):
            for c, t in enumerate(row): sh_.paste(t, ((i % 2) * 371 * len(row) + c * 371, (i // 2) * 264))
        sh_.save(args.out); print("書いた:", args.out, sh_.size)


async def lockfollow(args):
    """横の房(もみあげ)が頭について回り込んでいるかの点検(F30。じゅん「これあいは右向いてるのに左のもみあげがついてこない」「多分今は目から下のもみあげのデフォーマがついてきてない」)。
    前髪と房が 1 枚の絵・1 つのデフォーマのままでも、房の所の格子の点が頭について動いていること。
    横を向いた時(angleX ±1)、手前の側の房(向いた向きと逆の側)の内の縁の横の動きを、行ごと(目の上 〜 毛先。20px おき)に測り、頭の動き(顔の真ん中・目の高さ)で割る。
    決まり: 目の高さ(目の箱の上の端 〜 下の端)で lockFollow.eye(0.6)以上、それより下 〜 毛先で lockFollow.below(0.38)以上(見本を読んだ値: 目の高さ 0.9・耳から下 0.4〜0.55)。外れ = 終了コード 1"""
    import numpy as np
    src = json.loads((MODEL / "keyforms.src.json").read_text()); model = json.loads((MODEL / "model.json").read_text()); Lm = {l["name"]: l for l in model["layers"]}
    Q = {"eye": 0.6, "below": 0.38, **src.get("lockFollow", {})}
    def alpha(n):
        m = Lm[n]; a = np.zeros(_canvas(), bool); a[m["y"]:m["y"] + m["h"], m["x"]:m["x"] + m["w"]] = np.asarray(Image.open(MODEL / m["file"]).convert("RGBA").resize((m["w"], m["h"])))[..., 3] > 128; return a
    H = alpha("front hair"); ey = Lm["eyelash"]; cx = _cx(); ys_all = np.nonzero(H.any(1))[0]
    rows = []
    for y in range(int(ey["y"]), int(ys_all.max()) - 6, 20):
        for side in (-1, 1):
            xs = np.nonzero(H[y, :cx - 40])[0] if side < 0 else np.nonzero(H[y, cx + 40:])[0] + cx + 40
            if not len(xs): continue
            g = np.nonzero(np.diff(xs) > 1)[0]; xi = (xs[g[0]] if len(g) else xs[-1]) if side < 0 else (xs[g[-1] + 1] if len(g) else xs[0])      # いちばん外のかたまり(房)の内の縁
            rows.append((y, side, float(xi - 3 * side * -1) if side < 0 else float(xi + 3)))
    async with Page() as pg:
        pup = ([("前", "fb", args.before)] if args.before else []) + [("後", "fa", None)]; res = {}
        for nm, k, rev in pup:
            await pg.puppet(k, rev=rev); items = [["front hair", x, y] for y, sd, x in rows] + [["face", cx, ey["y"] + ey["h"] / 2]]
            r0 = np.array(await pg.points(k, items, {}))
            dR = (np.array(await pg.points(k, items, {"angleX": 1})) - r0)[:, 0]; dL = (np.array(await pg.points(k, items, {"angleX": -1})) - r0)[:, 0]
            res[nm] = [(dR[i] / dR[-1]) if sd < 0 else (dL[i] / dL[-1]) for i, (y, sd, x) in enumerate(rows)]       # 手前の側: 画面左の房は右向き、画面右の房は左向き
            res[nm, "head"] = (float(dR[-1]), float(dL[-1]))
    names = [n for n, _, _ in pup]; eye1 = ey["y"] + ey["h"]
    print(f"横の房の内の縁の動き ÷ 頭の動き(手前の側。画面左の房 = 右向き、画面右の房 = 左向き)。頭の動き(顔の真ん中・目の高さ)= " + "・".join(f"{n} 右 {res[n, 'head'][0]:+.1f} / 左 {res[n, 'head'][1]:+.1f}px" for n in names) + "\n")
    print("| y | 所 | " + " | ".join(f"{n}: 画面左の房 / 画面右の房" for n in names) + " | 決まり |\n|---|---|" + "---|" * (len(names) + 1)); bad = 0
    for y in sorted({r[0] for r in rows}):
        lim = Q["eye"] if y <= eye1 else Q["below"]; cells = []
        for n in names:
            v = {sd: res[n][i] for i, (yy, sd, x) in enumerate(rows) if yy == y}; cells.append(" / ".join(f"{v[sd]:.2f}" if sd in v else "—" for sd in (-1, 1)))
            if n == "後": bad += sum(1 for sd in v if v[sd] < lim)
        print(f"| {y} | {'目の高さ' if y <= eye1 else '目より下'} | " + " | ".join(cells) + f" | {lim} 以上 |")
    print(f"\n後: 決まりより小さい所 = {bad} 個")
    if bad: sys.exit(1)


async def crown(args):
    """頭頂(頭の回転の中心の真上)の部品が動きすぎていないかの点検(F31。じゅん「デフォーマがおかしいんだ」「シンプルに動きすぎ」「真ん中だから基本ほぼ動かないはず　向きが変わるくらい」)。
    頭のてっぺんの髪(hair top。あれば)と後ろ髪の頭頂の点の横の動きを、全部のキー(上下左右・斜め)で、顔の真ん中(目の高さ)の横の動きと比べる。
    決まり: |頭頂の横の動き| ÷ |顔の真ん中の横の動き| が crown.ratio(0.2)以下(顔が 5px 以上横に動くキーで。同じ点で比べる)・
    頭のてっぺんの髪と後ろ髪の線のつながり(重なっている所の点の横のずれ)が、横に向くキーで crown.join(3px)以下。外れ = 終了コード 1"""
    import numpy as np
    src = json.loads((MODEL / "keyforms.src.json").read_text()); Q = {"ratio": 0.2, "gap": 8, **src.get("crown", {})}
    model = json.loads((MODEL / "model.json").read_text()); names = [l["name"] for l in model["layers"]]; bh = next(l for l in model["layers"] if l["name"] == "back hair")
    cx = _cx(); a = np.asarray(Image.open(MODEL / bh["file"]).convert("RGBA"))[..., 3] > 128; top = bh["y"] + int(np.nonzero(a[:, cx - bh["x"]])[0].min()); join = []
    if "hair top" in names:
        ht = next(l for l in model["layers"] if l["name"] == "hair top"); ha = np.asarray(Image.open(MODEL / ht["file"]).convert("RGBA"))[..., 3] > 128
        top = max(top, ht["y"] + int(np.nonzero(ha[:, cx - ht["x"]])[0].min()))            # 2 つの部品の同じ点で比べる
        join = [[float(ht["x"] + x), float(ht["y"] + y)] for y in range(4, ha.shape[0], 16) for x in range(4, ha.shape[1], 16) if ha[y, x]
                and 0 <= ht["y"] + y - bh["y"] < a.shape[0] and a[ht["y"] + y - bh["y"], ht["x"] + x - bh["x"]]]      # 頭のてっぺんの髪と後ろ髪が重なっている所の点(16px おき)
    pts = [("後ろ髪の頭頂", "back hair", cx, top + 8)] + ([("頭のてっぺんの髪", "hair top", cx, top + 8)] if "hair top" in names else []) + [("顔の真ん中", "face", cx, 290)]
    keys = [("右", 1, 0), ("左", -1, 0), ("上", 0, 1), ("下", 0, -1), ("右上", 1, 1), ("右下", 1, -1), ("左上", -1, 1), ("左下", -1, -1)]
    async with Page() as pg:
        pup = ([("前", "cb", args.before)] if args.before else []) + [("後", "ca", None)]; res = {}
        for nm, k, rev in pup:
            await pg.puppet(k, rev=rev); items = [[l, x, y] for _, l, x, y in pts]; r0 = np.array(await pg.points(k, items, {}))
            for kn, ax, ay in keys:
                res[nm, kn] = np.array(await pg.points(k, items, {"angleX": ax, "angleY": ay})) - r0
                if join:
                    v = {"angleX": ax, "angleY": ay}; d = np.array(await pg.points(k, [["hair top", *q] for q in join], v)) - np.array(await pg.points(k, [["back hair", *q] for q in join], v))
                    res[nm, kn, "join"] = (float(np.abs(d[:, 0]).mean()), float(np.abs(d[:, 0]).max()))
    print("頭頂の点の動き(px。横, 縦)。かっこ = 横の動き ÷ 顔の真ん中の横の動き\n")
    print("| 向き | " + " | ".join(f"{nm}: " + "・".join(n for n, *_ in pts[:-1]) + "・顔の真ん中" for nm, _, _ in pup) + " |\n|---|" + "---|" * len(pup)); bad = 0
    for kn, ax, ay in keys:
        cells = []
        for nm, _, _ in pup:
            m = res[nm, kn]; f = m[-1, 0]; cs = []
            for i in range(len(pts) - 1):
                r = abs(m[i, 0]) / abs(f) if abs(f) >= 5 else None; cs.append("({:+.1f}, {:+.1f})".format(*m[i]) + (f"({r:.2f})" if r is not None else ""))
                if nm == "後" and r is not None and r > Q["ratio"]: bad += 1
            cells.append("・".join(cs) + "・({:+.1f}, {:+.1f})".format(*m[-1]))
        print(f"| {kn} | " + " | ".join(cells) + " |")
    if join:
        # 線のつながり: 頭のてっぺんの髪の点 − 同じ場所の後ろ髪の点(横)。横に向くキー(左右・斜め)で join px 以下(じゅん「毛先のほうは後ろ髪の線に繋げて切れないように」)
        print(f"\n頭のてっぺんの髪と後ろ髪の線のつながり(重なっている所の {len(join)} 点。頭のてっぺんの髪の点 − 同じ場所の後ろ髪の点 の横のずれ px。平均 / 最大)\n\n| 向き | " + " | ".join(nm for nm, _, _ in pup) + f" | 決まり |\n|---|" + "---|" * (len(pup) + 1))
        for kn, ax, ay in keys:
            lim = Q.get("join", 3) if ax else None
            print(f"| {kn} | " + " | ".join("{:.1f} / {:.1f}".format(*res[nm, kn, "join"]) for nm, _, _ in pup) + f" | {'最大 ' + str(lim) + 'px 以下' if lim else '(上下は見るだけ)'} |")
            if lim and res["後", kn, "join"][1] > lim: bad += 1
    print(f"\n後: 決まり(比 {Q['ratio']} 以下・線のつながり {Q.get('join', 3)}px 以下)から外れた所 = {bad} 個")
    if bad: sys.exit(1)


async def hem(args):
    """胸から下の切れ目が、全部のパーツで揃っているかの点検(F34。じゅん「なんか洋服短くなった？w」「髪の毛が命やからw」)。
    髪を差し替えて長くなった時、服だけ途中で切れて見えないこと。姿ごと(9 方向・追従の角・息・揺らした直後)に、服だけ・髪だけを別々に撮り、
    服のいちばん下の行より下に出ている髪の画素を数える(0 が正)。服の下の端と髪の下の端の差 px も出す(+ = 髪が服より下)。外れ = 終了コード 1"""
    import numpy as np
    model = json.loads((MODEL / "model.json").read_text()); rig = json.loads((MODEL / "rig.json").read_text())
    hair = [l["name"] for l in model["layers"] if rig["layers"].get(l["name"], {}).get("role") in ("backHair", "frontHair")]; wear = [l["name"] for l in model["layers"] if rig["layers"].get(l["name"], {}).get("role") == "body"]
    only = lambda names: "for(const L of p.layers){if(L.meta.__o===undefined)L.meta.__o=L.meta.opacity??1;L.meta.opacity=" + json.dumps(names) + ".includes(L.name)?L.meta.__o:0}"
    all_on = "for(const L of p.layers){if(L.meta.__o!==undefined)L.meta.opacity=L.meta.__o}"
    poses = [("正面", {}), ("右", {"angleX": 1}), ("左", {"angleX": -1}), ("上", {"angleY": 1}), ("下", {"angleY": -1}), ("右上", {"angleX": 1, "angleY": 1}), ("右下", {"angleX": 1, "angleY": -1}), ("左上", {"angleX": -1, "angleY": 1}), ("左下", {"angleX": -1, "angleY": -1}),
             ("右下 追従の角", {"angleX": 1, "angleY": -1, "angleZ": -0.25}), ("左下 追従の角", {"angleX": -1, "angleY": -1, "angleZ": 0.25}), ("かしげ +1", {"angleZ": 1}), ("かしげ −1", {"angleZ": -1}), ("息 1", {"breath": 1})]
    async with Page() as pg:
        pup = ([("前", "hb", args.before)] if args.before else []) + [("後", "ha", None)]; res = {}
        for nm, k, rev in pup:
            await pg.puppet(k, rev=rev)
            async def shot(names):
                await pg.ev(f"(()=>{{const p=window.__kfq[{json.dumps(k)}];{only(names)};return 1}})()"); a = np.asarray(await pg.shot(k, bg=(0, 0, 0, 0)))[..., 3] > 128
                await pg.ev(f"(()=>{{const p=window.__kfq[{json.dumps(k)}];{all_on};return 1}})()"); return a
            for n, v in poses:
                await pg.pose(k, v); Wr = await shot(wear); Hr = await shot(hair); wb = int(np.nonzero(Wr.any(1))[0].max()) + 1; hb = int(np.nonzero(Hr.any(1))[0].max()) + 1
                res[nm, n] = (wb, hb, int(Hr[wb:].sum()))
    names = [n for n, _, _ in pup]
    print("服の下の端 y / 髪の下の端 y / 服より下に出ている髪の画素(画面 960 の中)\n\n| 姿 | " + " | ".join(names) + " |\n|---|" + "---|" * len(names)); bad = 0
    for n, _ in poses:
        print(f"| {n} | " + " | ".join("{} / {} / {}".format(*res[nm, n]) for nm in names) + " |"); bad += res["後", n][2] > 0
    print(f"\n後: 服より下に髪が出ている姿 = {bad} 個")
    if bad: sys.exit(1)


async def mirror(args):
    """左右対称の点検(F19。じゅん「左右の斜めの動きが違うわ」「反転したほうが間違いない」)。
    絵の上の点 P と、鏡に映した点 P'(軸 = rig の head.center の x)を取り、右向きのキーでの P の動きと、左向きのキーでの P' の動きを比べる(横は符号を逆に、縦はそのまま)。
    差 0 = 左右対称。上・下は、同じキーの中で P と P' を比べる(上・下の見本が左右そろっているか)。パーツごとに 平均 / 最大 px"""
    import numpy as np
    rig = json.loads((MODEL / "rig.json").read_text()); src = json.loads((MODEL / "keyforms.src.json").read_text()); R = src["refs"]
    cx = R.get("mirrorX", rig["head"]["center"][0])
    meta = {l["name"]: l for l in json.loads((MODEL / "model.json").read_text())["layers"]}
    parts = [("目", "eyelash", 12), ("顔", "face", 24), ("鼻", "nose", 3), ("口", "mouth_close", 5), ("耳", "ears", 16), ("前髪", "front hair", 24), ("頭のてっぺんの髪", "hair top", 24), ("後ろ髪", "back hair", 48), ("首", "neck", 16)]
    pts = {}
    for name, layer, step in parts:
        m = meta[layer]; al = np.asarray(Image.open(MODEL / m["file"]).convert("RGBA").resize((m["w"], m["h"])))[..., 3] > 128
        P = [[x, y] for y in range(m["y"] + step // 2, m["y"] + m["h"], step) for x in range(int(cx) + step // 2, m["x"] + m["w"], step)
             if al[y - m["y"], x - m["x"]] or (0 <= int(2 * cx - x) - m["x"] < m["w"] and al[y - m["y"], int(2 * cx - x) - m["x"]])]
        if P: pts[name] = (layer, P)
    parts = [p_ for p_ in parts if p_[0] in pts]
    pairs = [("右 ↔ 左", {"angleX": 1}, {"angleX": -1}), ("右上 ↔ 左上", {"angleX": 1, "angleY": 1}, {"angleX": -1, "angleY": 1}), ("右下 ↔ 左下", {"angleX": 1, "angleY": -1}, {"angleX": -1, "angleY": -1}),
             ("上(1 枚の中で)", {"angleY": 1}, {"angleY": 1}), ("下(1 枚の中で)", {"angleY": -1}, {"angleY": -1})]
    async with Page() as pg:
        pup = ([("前", "mb", args.before)] if args.before else []) + [("後", "ma", None)]
        for _, k, rev in pup: await pg.puppet(k, rev=rev)
        res = {}
        for nm, k, _ in pup:
            for pname, va, vb in pairs:
                for name, (layer, P) in pts.items():
                    A = [[layer, x, y] for x, y in P]; B = [[layer, 2 * cx - x, y] for x, y in P]
                    a = np.array(await pg.points(k, A, va))[:, :2] - np.array(await pg.points(k, A, {}))[:, :2]
                    b = np.array(await pg.points(k, B, vb))[:, :2] - np.array(await pg.points(k, B, {}))[:, :2]
                    d = np.hypot(a[:, 0] + b[:, 0], a[:, 1] - b[:, 1]); res[nm, pname, name] = (float(d.mean()), float(d.max()))
        print(f"左右の対で、動きを鏡に映した差(px。平均 / 最大。軸 x = {cx})。0 = 左右対称\n")
        for nm, _, _ in pup:
            print(f"あい {nm}\n\n| 対 | " + " | ".join(n for n, _, _ in parts) + " |\n|---|" + "---|" * len(parts))
            for pname, _, _ in pairs: print(f"| {pname} | " + " | ".join("{:.1f} / {:.1f}".format(*res[nm, pname, n]) for n, _, _ in parts) + " |")
            print()
        if args.out == "out.png": return
        path = lambda key: ROOT / (R["keys"].get(key) or R.get("diag", {})[key])
        box, tw, th = (180, 20, 780, 500), 330, 264; rows = []
        for (ka, na, va), (kb, nb, vb) in ((("1,0", "右", {"angleX": 1}), ("-1,0", "左", {"angleX": -1})), (("1,1", "右上", {"angleX": 1, "angleY": 1}), ("-1,1", "左上", {"angleX": -1, "angleY": 1})),
                                           (("1,-1", "右下", {"angleX": 1, "angleY": -1}), ("-1,-1", "左下", {"angleX": -1, "angleY": -1}))):
            row = [(kd.load_ref(path(ka), kd.ref_map(R, ka)), f"見本 {na}", (0, 90, 200)), (kd.load_ref(path(kb), kd.ref_map(R, kb)), f"見本 {nb}", (0, 90, 200))]
            for nm, k, _ in pup:
                for n_, v_ in ((na, va), (nb, vb)):
                    await pg.pose(k, v_); row.append((np.asarray((await pg.shot(k)).convert("RGB")), f"{nm} {n_}", (220, 0, 60) if nm == "後" else (90, 90, 90)))
            rows.append(row)
    sh = Image.new("RGB", (tw * len(rows[0]), th * len(rows)), (255, 255, 255))
    for r, row in enumerate(rows):
        for c, (img, text, col) in enumerate(row): sh.paste(label(Image.fromarray(img).crop(box).resize((tw, th), Image.LANCZOS), text, size=20, fill=col), (c * tw, r * th))
    sh.save(args.out); print("書いた:", args.out, sh.size)


def _skin_edge(cls, y, x0, sg):
    """行 y を x0 から外(sg = ±1)へ歩いて、髪か背景が 3px 続く手前の、最後の肌の点"""
    x = int(x0); run = 0; last = x
    while 0 < x < cls.shape[1] - 1:
        c = cls[y - 1:y + 2, x]
        run = run + 1 if np_.isin(c, (kd.HAIR, kd.BG)).sum() >= 2 else 0
        if run == 0 and np_.isin(c, (kd.SKIN, kd.SHADE, kd.WHITE)).any(): last = x
        if run >= 3: break
        x += sg
    return float(last + (1 if sg > 0 else 0))


def _cheek_measure(arr):
    d = kd.detect(arr); cls = d["_cls"]; em = np_.mean([d["eyeL"]["c"], d["eyeR"]["c"]], 0); ch = d["chin"]
    y0 = int(max(d["eyeL"]["box"][3], d["eyeR"]["box"][3]) + 2); ym = int((y0 + ch[1]) / 2)
    ws = [_skin_edge(cls, y, em[0], 1) - _skin_edge(cls, y, em[0], -1) for y in range(y0, int(ch[1]))]
    l, r = _skin_edge(cls, ym, em[0], -1), _skin_edge(cls, ym, em[0], 1)
    return {"chin": ch[0] - em[0], "far": r - ch[0], "near": ch[0] - l, "span": d["eyeR"]["box"][2] - d["eyeL"]["box"][0], "area": float(sum(ws)), "h": ch[1] - em[1], "ym": ym, "l": l, "r": r, "cx": ch[0], "cy": ch[1]}


async def cheek(args):
    """奥の頬のふくらみ(F21。じゅん「斜め上の向いた方向のほっぺがすごい膨らむ」「上を向くっていうより顔が膨らむ」)。
    奥の頬の幅 = あごの先 → 奥の側(向いた側)の見えている肌の端(目の下の端とあごの先の真ん中の高さ)。両目の外の端の間で割った比を見本と比べる。
    あごの先が向いた側へ寄らないと、奥の頬が広く見える(顔が回らずにふくらんで見える)。面積(目より下の肌)と 目の線 → あご も正面との比で並べる"""
    global np_
    import numpy as np_
    src = json.loads((MODEL / "keyforms.src.json").read_text()); R = src["refs"]
    ref = lambda key: kd.load_ref(ROOT / (R["front"] if key == "front" else {**R["keys"], **R.get("diag", {})}[key]), kd.ref_map(R, None if key == "front" else key))
    poses = [("正面", "front", {}), ("上", "0,1", {"angleY": 1}), ("右", "1,0", {"angleX": 1}), ("右上", "1,1", {"angleX": 1, "angleY": 1}), ("右下", "1,-1", {"angleX": 1, "angleY": -1})]
    T = json.loads((MODEL / "keyforms.targets.json").read_text())["landmarks"]
    eye_pts = sorted({(l["layer"], l["p"][0], l["p"][1]) for l in T if l["layer"] in ("eyelash", "eyewhite") and "反転" not in l["name"]})
    allkeys = [{"angleX": x, "angleY": y} for x in (-1, 0, 1) for y in (-1, 0, 1) if x or y]
    async with Page() as pg:
        pup = ([("前", "cb", args.before)] if args.before else []) + [("後", "ca", None)]
        for _, k, rev in pup: await pg.puppet(k, rev=rev)
        M, tiles = {}, []
        for nm, key, v in poses:
            ra = ref(key); M["見本", nm] = _cheek_measure(ra); row = [(ra, "見本", (0, 90, 200))]
            for pn, k, _ in pup:
                await pg.pose(k, v); a = np_.asarray((await pg.shot(k)).convert("RGB")); M[pn, nm] = _cheek_measure(a); row.append((a, pn, (220, 0, 60) if pn == "後" else (90, 90, 90)))
            tiles.append((nm, row))
        who = ["見本"] + [pn for pn, _, _ in pup]
        print("奥の頬の幅 = あごの先 → 奥の側の見えている肌の端(目の下の端とあごの先の真ん中の高さ)。かっこ = ÷ 両目の外の端の間\n")
        print("| 向き | 誰 | あごの先の横(目の真ん中から px) | 奥の頬 px(比) | 手前の頬 px(比) | 奥 ÷(奥 + 手前) | 目より下の肌の面積 ÷ 正面 | 目の線 → あご ÷ 正面 |\n|---|---|---|---|---|---|---|---|")
        for nm, _, _ in poses:
            for w in who:
                m, f = M[w, nm], M[w, "正面"]
                print(f"| {nm} | {w} | {m['chin']:+.0f} | {m['far']:.0f}({m['far'] / m['span']:.2f}) | {m['near']:.0f}({m['near'] / m['span']:.2f}) | {m['far'] / (m['far'] + m['near']):.2f} | {m['area'] / f['area']:.2f} | {m['h'] / f['h']:.2f} |")
        if args.keep:
            await pg.puppet("ck", rev=args.keep); items = [list(p) for p in eye_pts]; worst = 0
            for v in allkeys:
                a = np_.array(await pg.points("ca", items, v))[:, :2]; b = np_.array(await pg.points("ck", items, v))[:, :2]; worst = max(worst, float(np_.hypot(*(a - b).T).max()))
            print(f"\n目の点({len(items)} 個)の、{args.keep} との差の最大(8 つのキー全部): {worst:.3f}px")
    if args.out == "out.png": return
    box, tw, th = (330, 170, 680, 450), 525, 420
    sh = Image.new("RGB", (tw * len(who), th * (len(poses) - 1)), (255, 255, 255))
    for r, (nm, row) in enumerate(tiles[1:]):
        for c, (img, w, col) in enumerate(row):
            p = Image.fromarray(img).convert("RGB"); dr = ImageDraw.Draw(p); m = M[w, nm]
            dr.line([m["cx"], m["ym"], m["r"], m["ym"]], fill=(255, 0, 0), width=2); dr.line([m["l"], m["ym"] + 3, m["cx"], m["ym"] + 3], fill=(0, 80, 255), width=2); dr.line([m["cx"], m["ym"] - 8, m["cx"], m["cy"]], fill=(0, 160, 0), width=1)
            sh.paste(label(p.crop(box).resize((tw, th), Image.LANCZOS), f"{w} {nm}\n奥の頬 {m['far']:.0f}px(赤)", size=20, fill=col), (c * tw, r * th))
    sh.save(args.out); print("書いた:", args.out, sh.size)


async def bangslip(args):
    """下向きで前髪だけずるっと落ちて見えないか(F23。じゅん「下向いた時に前髪だけずるっと落ちるのw」)。
    すべり = 前髪の根元(手の目印「前髪の分け目(根元)」)の縦の動き − その真上の頭のてっぺんの髪の縦の動き。下向きのキー(下・右下・左下)で、目の上の端の縦の動きで割った比が limit(0.3)以下なら OK。
    前髪の伸び = 前髪の真ん中の先の縦の動き − 根元の縦の動き(すべりを減らした分、前髪の絵が縦に伸びる)"""
    import numpy as np
    src = json.loads((MODEL / "keyforms.src.json").read_text()); lm = {l["name"]: l for l in src["landmarks"]}; limit = 0.3
    root, tip = lm["前髪の分け目(根元)"]["p"], lm["前髪の真ん中の先"]["p"]
    T = json.loads((MODEL / "keyforms.targets.json").read_text())["landmarks"]; eye = next(l for l in T if l["name"] == "画面左の目 上の端")["p"]
    items = [["front hair", *root], ["hair top", root[0], root[1]], ["front hair", *tip], ["eyelash", *eye]]
    poses = [("下 半分", {"angleY": -0.5}), ("下", {"angleY": -1}), ("右下", {"angleX": 1, "angleY": -1}), ("左下", {"angleX": -1, "angleY": -1}), ("上", {"angleY": 1})]
    bad = 0
    async with Page() as pg:
        pup = ([("前", "sb", args.before)] if args.before else []) + [("後", "sa", None)]
        for _, k, rev in pup: await pg.puppet(k, rev=rev)
        print(f"前髪の根元のすべり(縦 px。+ = 前髪が頭のてっぺんの髪より下へ)。比 = ÷ 目の上の端の縦の動き。決まり: 下向きの比 {limit} 以下\n")
        print("| 向き | 誰 | 前髪の根元 | 頭のてっぺんの髪 | すべり | 目の上の端 | 比 | 前髪の伸び(先 − 根元) |\n|---|---|---|---|---|---|---|---|")
        for nm, v in poses:
            for who, k, _ in pup:
                d = (np.array(await pg.points(k, items, v)) - np.array(await pg.points(k, items, {})))[:, 1]; r = (d[0] - d[1]) / d[3]
                if who == "後" and v["angleY"] == -1 and r > limit: bad += 1      # 判定はキーの形(下・右下・左下)で。途中は、頭のてっぺんが上でも下でも下がる谷の補間で遅れるので、目安として出すだけ
                print(f"| {nm} | {who} | {d[0]:+.1f} | {d[1]:+.1f} | {d[0] - d[1]:+.1f} | {d[3]:+.1f} | {r:.2f} | {d[2] - d[0]:+.1f} |")
        if args.out != "out.png":
            ps = [("下 0.3", {"angleY": -0.3}), ("下 0.6", {"angleY": -0.6}), ("下", {"angleY": -1}), ("右下", {"angleX": 1, "angleY": -1}), ("左下", {"angleX": -1, "angleY": -1}), ("右下 追従の角", {"angleX": 1, "angleY": -1, "angleZ": -0.25, "eyeX": 1, "eyeY": -1})]
            box, tw = (230, 30, 730, 530), 375; sh = Image.new("RGB", (tw * len(ps), tw * len(pup)), (255, 255, 255))
            for r_, (who, k, rev) in enumerate(pup):
                for c_, (nm, v) in enumerate(ps):
                    await pg.pose(k, v); sh.paste(label((await pg.shot(k, 1.0, (0.88, 0.88, 0.88, 1))).convert("RGB").crop(box).resize((tw, tw), Image.LANCZOS), f"{who}{'(' + rev[:7] + ')' if rev else ''} {nm}", size=18, fill=(220, 0, 60) if who == "後" else (90, 90, 90)), (c_ * tw, r_ * tw))
            sh.save(args.out); print("書いた:", args.out, sh.size)
    print(f"\n判定: {'OK' if not bad else '外れ ' + str(bad) + ' 個'}")
    if bad: sys.exit(1)


async def tilt(args):
    """かしげ(angleZ)の量の比べ(F17。じゅん「首かしげさせたら斜め上がめっちゃ良くなった！」)。rig や puppet.js の値は変えず、画面に出さないパペットに値を直接入れて撮る。
    マウス追従と同じ遅れ(auto.follow の tau・eyeTau)で首と目を寄せる。揺らぎは入れない(列の違いがかしげだけになるように)"""
    rig = json.loads((MODEL / "rig.json").read_text()); deg = rig["head"]["angleZ"]["deg"]; A = rig["auto"]["follow"]; fps = 30
    variants = [("t1", "今 0.25", lambda x, y: -x * 0.25), ("t2", "0.5", lambda x, y: -x * 0.5), ("t3", "0.75", lambda x, y: -x * 0.75), ("t4", "1.0", lambda x, y: -x * 1.0),
                ("t5", "上向きだけ強く 0.25+0.5×上", lambda x, y: -x * (0.25 + 0.5 * max(y, 0)))]
    stops = [((0, 0), "正面"), ((1, 0), "右"), ((1, 1), "右上"), ((-1, 1), "左上"), ((-1, 0), "左"), ((-1, -1), "左下"), ((1, -1), "右下"), ((1, 0), "右"), ((0, 0), "正面")]
    target, marks = [(0, 0)] * round(0.4 * fps), {}
    for (a_, _), (b_, nm) in zip(stops, stops[1:]):
        n = round(0.5 * fps); target += [(a_[0] + (b_[0] - a_[0]) * smooth((i + 1) / n), a_[1] + (b_[1] - a_[1]) * smooth((i + 1) / n)) for i in range(n)] + [b_] * round(1.0 * fps)
        if nm not in marks and nm != "正面": marks[len(target) - 2] = nm
    box, scale = (200, 20, 760, 580), 0.6; crop = tuple(round(v * scale) for v in box)
    tmp = Path(tempfile.mkdtemp(prefix="kfqa_")); F = [0.0, 0.0, 0.0, 0.0]; kf, ke = 1 - math.exp(-1 / fps / A["tau"]), 1 - math.exp(-1 / fps / A["eyeTau"]); stills = []
    async with Page() as pg:
        for k, _, _ in variants: await pg.puppet(k); await pg.pose(k)
        for n, (tx, ty) in enumerate(target):
            F[0] += (tx - F[0]) * kf; F[1] += (ty - F[1]) * kf; F[2] += (tx - F[2]) * ke; F[3] += (ty - F[3]) * ke
            tiles = []
            for k, nm, fn in variants:
                z = max(-1, min(1, fn(F[0], F[1])))
                await pg.ev(f"(()=>{{const p=window.__kfq[{json.dumps(k)}];p.set('angleX',{F[0]});p.set('angleY',{F[1]});p.set('angleZ',{z});p.set('eyeX',{F[2]});p.set('eyeY',{F[3]});p.update(1/{fps});return 1}})()")
                tiles.append(label((await pg.shot(k, scale)).convert("RGB").crop(crop), f"かしげ {nm}\n{deg * z:+.1f}°", size=17))
            fr = Image.new("RGB", (tiles[0].width * len(tiles), tiles[0].height), (255, 255, 255))
            for i, t in enumerate(tiles): fr.paste(t, (i * tiles[0].width, 0))
            fr.save(tmp / f"f{n:04d}.png")
            if n in marks: stills.append(label(fr.copy(), f"\n\n{marks[n]}", size=20, fill=(0, 90, 200)))
    out = Path(args.out); out.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(fps), "-i", str(tmp / "f%04d.png"), "-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2",
                    "-pix_fmt", "yuv420p", "-c:v", "libx264", "-crf", "18", str(out)], check=True)
    shutil.rmtree(tmp)
    sh = Image.new("RGB", (fr.width, fr.height * len(stills)))
    for i, t in enumerate(stills): sh.paste(t, (0, i * fr.height))
    sh.save(out.with_suffix(".png")); print("書いた:", out, f"{len(target)} コマ・", out.with_suffix(".png"), sh.size)


async def maxref(args):
    """向ける MAX は見本の向きまで(F17。じゅん「まあシンプルに向けるレベルのMAXは見本にすればいいのか」)。
    見本があるのは angleX / angleY の ±1 と斜め(±1, ±1)。マウス追従の角(lookAt ±1, ±1)を自動モードで実際に回して値を読み、
    見本に無い成分(かしげ angleZ・目線 eyeX / eyeY)がどれだけ足されているか、絵の上で何 px 動くかを出す"""
    import numpy as np
    rig = json.loads((MODEL / "rig.json").read_text()); deg = rig["head"]["angleZ"]["deg"]
    corners = [("右上", 1, 1), ("右下", 1, -1), ("左上", -1, 1), ("左下", -1, -1)]
    marks = [("頭のてっぺん", "hair top", _cx(), 80), ("目(画面左)", "eyelash", 410, 290), ("目(画面右)", "eyelash", 553, 290), ("あごの先", "face", _cx(), 419),
             ("横の房の先(画面左)", "front hair", 345, 500), ("横の房の先(画面右)", "front hair", 615, 500)]
    ipx = rig["eyes"]["iris"]["px"]   # 目線 ±1 で黒目が動く px(横, 縦)
    async with Page() as pg:
        await pg.puppet("m")
        print("マウス追従の角(lookAt ±1, ±1。自動モードで 60 秒回した値の 平均[最小〜最大])と、見本に無い成分\n")
        print("| 角 | angleX | angleY | かしげ angleZ(見本に無い) | かしげの角度 | かしげで動く量 px(" + " / ".join(m[0] for m in marks) + ") | 目線 eyeX・eyeY(見本に無い) | 目線で黒目が動く量 px |\n|---|---|---|---|---|---|---|---|")
        zs = []
        for name, tx, ty in corners:
            st = await pg.ev("(()=>{const p=window.__kfq['m'];p.auto=true;p.releaseAll();p.reset(7);const S={angleX:[],angleY:[],angleZ:[],eyeX:[],eyeY:[]};"
                             f"for(let i=0;i<1800;i++){{p.lookAt({tx},{ty});p.update(1/30);if(i>=90)for(const k in S)S[k].push(p.values[k])}}p.lookAt(null);p.auto=false;"
                             "const st=a=>[a.reduce((x,y)=>x+y,0)/a.length,Math.min(...a),Math.max(...a)];return Object.fromEntries(Object.entries(S).map(([k,a])=>[k,st(a)]))})()")
            f = lambda k: f"{st[k][0]:+.2f}[{st[k][1]:+.2f}〜{st[k][2]:+.2f}]"
            key = {"angleX": tx, "angleY": ty}; z = st["angleZ"][0]; zs.append(st["angleZ"])
            a = np.array(await pg.points("m", [[l, x, y] for _, l, x, y in marks], key)); b = np.array(await pg.points("m", [[l, x, y] for _, l, x, y in marks], {**key, "angleZ": z}))
            mv = np.hypot(*(b - a).T[:2])
            print(f"| {name} | {f('angleX')} | {f('angleY')} | {f('angleZ')} | {deg * z:+.2f}° | " + " / ".join(f"{v:.1f}" for v in mv) + f" | {f('eyeX')}・{f('eyeY')} | {math.hypot(st['eyeX'][0] * ipx[0], st['eyeY'][0] * ipx[1]):.1f} |")
        zz = np.abs(np.array(zs))
        print(f"\n見本に無い成分: かしげ angleZ = 平均 {zz[:, 0].mean():.2f}(揺らぎで {np.abs(np.array(zs)[:, 1:]).min():.2f}〜{np.abs(np.array(zs)[:, 1:]).max():.2f})= {deg * zz[:, 0].mean():.2f}°。"
              "かしげの見本は無い(見本は angleX / angleY の ±1 と斜めだけ)。angleX / angleY は ±1 で止まる(見本の向きを超えない)。目線は F13 で「今のまま」(見本とは別の値)")
        if not args.out.endswith(".mp4"): return
        # 動画: 角めぐり(真ん中 → 右上 → 右下 → 左下 → 左上 → 右上 → 真ん中)。マウスの的をなめらかに動かし、追従と同じ遅れ(tau)で首と目を寄せる。かしげ = −angleX × 0.25 × 倍率
        A = rig["auto"]["follow"]; fps = 30; box, scale = (160, 10, 800, 650), 0.75; crop = tuple(round(v * scale) for v in box)
        stops = [(0, 0), (1, 1), (1, -1), (-1, -1), (-1, 1), (1, 1), (0, 0)]; target = [(0, 0)] * round(0.5 * fps)
        for a_, b_ in zip(stops, stops[1:]):
            n = round(0.5 * fps); target += [(a_[0] + (b_[0] - a_[0]) * smooth((i + 1) / n), a_[1] + (b_[1] - a_[1]) * smooth((i + 1) / n)) for i in range(n)] + [b_] * round(1.1 * fps)
        variants = [("vz1", 1.0, "かしげ 今のまま"), ("vz2", 0.5, "かしげ 半分"), ("vz3", 0.0, "かしげ 0(見本の向きだけ)")]
        for k, _, _ in variants: await pg.puppet(k); await pg.pose(k)
        tmp = Path(tempfile.mkdtemp(prefix="kfqa_")); F = [0.0, 0.0, 0.0, 0.0]; kf, ke = 1 - math.exp(-1 / fps / A["tau"]), 1 - math.exp(-1 / fps / A["eyeTau"]); stills = {}
        hold_end = {round((0.5 + 0.5 + 1.1 + i * 1.6) * fps) - 2: nm for i, nm in enumerate(["右上", "右下", "左下", "左上"])}
        for n, (tx, ty) in enumerate(target):
            F[0] += (tx - F[0]) * kf; F[1] += (ty - F[1]) * kf; F[2] += (tx - F[2]) * ke; F[3] += (ty - F[3]) * ke
            tiles = []
            for k, mul, nm in variants:
                z = -F[0] * 0.25 * mul
                await pg.ev(f"(()=>{{const p=window.__kfq[{json.dumps(k)}];p.set('angleX',{F[0]});p.set('angleY',{F[1]});p.set('angleZ',{z});p.set('eyeX',{F[2]});p.set('eyeY',{F[3]});p.update(1/{fps});return 1}})()")
                tiles.append(label((await pg.shot(k, scale)).convert("RGB").crop(crop), f"{nm}  angleZ {z:+.3f}({deg * z:+.2f}°)", size=20))
            fr = Image.new("RGB", (tiles[0].width * 3, tiles[0].height), (255, 255, 255))
            for i, t in enumerate(tiles): fr.paste(t, (i * tiles[0].width, 0))
            fr.save(tmp / f"f{n:04d}.png")
            if n in hold_end: stills[hold_end[n]] = label(fr.copy(), f"\n{hold_end[n]}の角", size=22, fill=(0, 90, 200))
    out = Path(args.out); out.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(fps), "-i", str(tmp / "f%04d.png"), "-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2",
                    "-pix_fmt", "yuv420p", "-c:v", "libx264", "-crf", "18", str(out)], check=True)
    shutil.rmtree(tmp)
    sh = Image.new("RGB", (fr.width, fr.height * len(stills)))
    for i, nm in enumerate(["右上", "右下", "左上", "左下"]): sh.paste(stills[nm], (0, i * fr.height))
    sh.save(out.with_suffix(".png")); print("書いた:", out, f"{len(target)} コマ・", out.with_suffix(".png"), sh.size)


async def diag(args):
    """斜めの目(F16)の確かめ。(1) 斜め 4 方向と追従の角 4 つの 見本 / 前 / 後 の絵、(2) 目の形の表(目の箱の幅・高さ、目の開きの高さ。正面との比)、
    (3) 上下(0,±1)と左右(±1,0)の目の点が --keep の版と同じか(差 px)"""
    import numpy as np
    src = json.loads((MODEL / "keyforms.src.json").read_text())
    T = json.loads((MODEL / "keyforms.targets.json").read_text())["landmarks"]
    D = {"1,1": ("右上", 1, 1), "1,-1": ("右下", 1, -1), "-1,1": ("左上", -1, 1), "-1,-1": ("左下", -1, -1)}
    eye_pts = {}
    for l in T:
        if l["key"] == "1,1" and l["name"].startswith("画面") and l["layer"] in ("eyelash", "eyewhite"): eye_pts.setdefault(l["name"], [l["layer"], l["p"][0], l["p"][1]])
    names = sorted(eye_pts); items = [eye_pts[n] for n in names]
    def shape(got):
        P = dict(zip(names, got)); out = {}
        for side in ("画面左の目", "画面右の目"):
            out[side] = (P[f"{side} 右の端"][0] - P[f"{side} 左の端"][0], P[f"{side} 下の端"][1] - P[f"{side} 上の端"][1], P[f"{side} 下まぶた 50%"][1] - P[f"{side} 上まぶた 50%"][1])
        return out
    sys.path.insert(0, str(Path(__file__).parent))
    import kf_tool
    def ref_shape(key):
        arr = kd.load_ref(ROOT / (src["refs"]["diag"][key] if key else src["refs"]["front"]), kd.ref_map(src["refs"], key)); d = kd.detect(arr); d["_img"] = arr
        out = {}
        for side, nm in (("L", "画面左の目"), ("R", "画面右の目")):
            o = kf_tool._opening_ref(d, side); lp = kf_tool.lid_points(o)
            out[nm] = (d[f"eye{side}"]["w"], d[f"eye{side}"]["h"], lp["下まぶた 50%"][1] - lp["上まぶた 50%"][1])
        return out, arr, d
    r0 = ref_shape(None)[0]
    async with Page() as pg:
        pups = ([("b", "前")] if args.before else []) + [("a", "後")]
        if args.before: await pg.puppet("b", rev=args.before)
        await pg.puppet("a")
        f0 = {k: shape(await pg.points(k, items, {})) for k, _ in pups}
        print("(1) 目の形(正面との比。幅 = 目の箱の幅、高さ = 目の箱の高さ、開き = 上まぶたと下まぶたの間(真ん中))\n")
        print("| 向き | 目 | 見本 幅 / 高さ / 開き | " + " | ".join(f"あい {nm} 幅 / 高さ / 開き" for _, nm in pups) + " |\n|---|---|---|" + "---|" * len(pups))
        tiles = []
        for key, (name, ax, ay) in D.items():
            rs, arr, det = ref_shape(key)
            got = {k: shape(await pg.points(k, items, {"angleX": ax, "angleY": ay})) for k, _ in pups}
            for side in ("画面左の目", "画面右の目"):
                rr = [rs[side][i] / r0[side][i] for i in range(3)]
                cells = [f"{rr[0]:.2f} / {rr[1]:.2f} / {rr[2]:.2f}"] + [" / ".join(f"{got[k][side][i] / f0[k][side][i]:.2f}" for i in range(3)) for k, _ in pups]
                print(f"| {name} | {side} | " + " | ".join(cells) + " |")
            # 絵: 見本 / 前 / 後(目のまわり)。その下の行に、追従の角(かしげ・目線つき)
            mref = np.mean([det["eyeL"]["c"], det["eyeR"]["c"]], 0)
            crop = lambda im, c: im.crop((int(c[0]) - 200, int(c[1]) - 190, int(c[0]) + 200, int(c[1]) + 170)).resize((390, 351), Image.LANCZOS)   # 前髪と横の房が入る広さ
            for follow in (False, True):
                row = [label(crop(Image.fromarray(arr), mref), f"見本 {name}", fill=(0, 90, 200))]
                for k, nm in pups:
                    params = {"angleX": ax, "angleY": ay}
                    if follow: params.update({"angleZ": -0.25 * ax, "eyeX": ax, "eyeY": ay})
                    cpt = np.mean((await pg.points(k, [eye_pts["画面左の目 中心"], eye_pts["画面右の目 中心"]], {q: v for q, v in params.items() if q.startswith("angle")})), 0)
                    await pg.pose(k, params)
                    row.append(label(crop((await pg.shot(k)).convert("RGB"), cpt), f"あい {nm} {name}" + ("(追従の角)" if follow else "")))
                tiles.append(row)
        # 斜めの見本から決めた目印(目・まぶた・鼻・口・あご)のずれ
        print("\n(3) 斜めの見本から決めた目印(目の箱・まぶたの線・鼻・口・あごの先)の、目標とのずれ(px。平均 / 最大)\n")
        print("| 向き | 目印の数 | " + " | ".join(f"あい {nm}" for _, nm in pups) + " |\n|---|---|" + "---|" * len(pups))
        for key, (name, ax, ay) in D.items():
            L = [l for l in T if l["key"] == key and l.get("fromRef")]
            cells = []
            for k, _ in pups:
                gp = np.array(await pg.points(k, [[l["layer"], l["p"][0], l["p"][1]] for l in L], {"angleX": ax, "angleY": ay}))
                e = np.hypot(*(gp - np.array([l["q"] for l in L])).T)
                cells.append(f"{e.mean():.1f} / {e.max():.1f}")
            print(f"| {name} | {len(L)} | " + " | ".join(cells) + " |")
        if args.keep:
            await pg.puppet("k", rev=args.keep)
            print(f"\n(2) 上下・左右のキーの目の点({len(items)} 点: まつ毛の箱の中心と 4 辺・まぶたの線)が、{args.keep} と同じか(差の最大 px。かっこ = 丸ごとのずれを除いた形の差)\n")
            for nm, v in (("上 (0, 1)", {"angleY": 1}), ("下 (0, -1)", {"angleY": -1}), ("右 (1, 0)", {"angleX": 1}), ("左 (-1, 0)", {"angleX": -1}), ("正面", {})):
                a_ = np.array(await pg.points("a", items, v)); k_ = np.array(await pg.points("k", items, v))
                d_ = a_ - k_; t_ = d_.mean(0)   # 見本の置き直しを変えた時は、目が丸ごと動く(形は同じ)。丸ごとのずれを除いた差 = 形の差
                print(f"- {nm}: {np.abs(d_).max():.3f}px(丸ごとのずれ ({t_[0]:+.2f}, {t_[1]:+.2f}) を除いた形の差 {np.abs(d_ - t_).max():.3f}px)")
    if args.out != "out.png":
        n = len(tiles[0])
        sh = Image.new("RGB", (390 * n, 351 * len(tiles)), (40, 40, 40))
        for r, row in enumerate(tiles):
            for i, t in enumerate(row): sh.paste(t, (i * 390, r * 351))
        sh.save(args.out); print("書いた:", args.out, sh.size)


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
    print("(1) 首の見える長さ。あごの先・襟(首の横のフードの内側の縁の上端)の高さ(y px)と、その差(+ = あごが襟より下 = 首は見えない、− = あごが襟より上 = その分だけ首の肌が見える)。")
    print("    見本の上向きは襟の高さをあいにそろえて置いた物(refs.shift)\n")
    print("| 向き | 見本: あご / 襟 / 差 | " + " | ".join(f"あい {nm}: あご / 襟 / 差" for nm, _, _ in reversed(pup)) + " | 影の V の先(あごから): 見本 / " + " / ".join(nm for nm, _, _ in reversed(pup)) + " |\n|---|---|" + "---|" * (len(pup) + 1))
    for name, key in (("正面", None), ("右(横 a)", "1,0"), ("左(横 b)", "-1,0"), ("上", "0,1")):
        ns = [_neck(rf[key])] + [_neck(rg[k][key]) for _, k, _ in reversed(pup)]
        cell = lambda n: f"{n['chin']:.0f} / {n['hood']:.0f} / {n['chin'] - n['hood']:+.0f}"
        print(f"| {name} | " + " | ".join(cell(n) for n in ns) + " | " + " / ".join(f"{n['v'] - n['chin']:.0f}" for n in ns) + " |")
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
    # 垂れた後ろ髪: 後ろ髪の絵の、行ごとの左右の端(から 12px 内側)の点が、どれだけ動くか(パペットの変形そのもの。揺れものの分は無し)
    meta = {l["name"]: l for l in json.loads((MODEL / "model.json").read_text())["layers"]}["back hair"]
    al = np.zeros(_canvas(), bool)
    al[meta["y"]:meta["y"] + meta["h"], meta["x"]:meta["x"] + meta["w"]] = np.asarray(Image.open(MODEL / meta["file"]).convert("RGBA").resize((meta["w"], meta["h"])))[..., 3] > 128
    rows_y = (300, 440, 520, 600, 700, 800, 900)
    pts = []
    for y in rows_y:
        xs = np.nonzero(al[y])[0]; pts += [["back hair", float(xs.min() + 12), float(y)], ["back hair", float(xs.max() - 12), float(y)]]
    async with Page() as pg:
        for _, k, rev in pup: await pg.puppet(k, rev=rev)
        mv = {}
        for _, k, _ in pup:
            for key, (_, params) in KEYS.items():
                got = np.array(await pg.points(k, pts, {"angleX": params.get("angleX", 0), "angleY": params.get("angleY", 0)}))
                base = np.array(await pg.points(k, pts, {}))
                mv[k, key] = (got - base).reshape(len(rows_y), 2, 2).mean(1)
    # (4) 髪の縦の線の折れ: 髪の絵の上の縦の線(x を決めて 40px おき)を変形して、隣り合う区間の向きの変わり方(度)の最大。後ろ髪と、前に垂れた横の房(前髪の絵)
    def layer_alpha(name):
        m_ = {l["name"]: l for l in json.loads((MODEL / "model.json").read_text())["layers"]}[name]
        a_ = np.zeros(_canvas(), bool)
        a_[m_["y"]:m_["y"] + m_["h"], m_["x"]:m_["x"] + m_["w"]] = np.asarray(Image.open(MODEL / m_["file"]).convert("RGBA").resize((m_["w"], m_["h"])))[..., 3] > 128
        return a_
    groups = []
    al_ = layer_alpha("back hair"); lines = {}
    for x in (130, 230, 330, 630, 730, 830):
        ys_ok = [y for y in range(100, 901, 40) if al_[y, x]]
        if len(ys_ok) >= 5: lines[x] = [["back hair", float(x), float(y)] for y in ys_ok]
    groups.append(("後ろ髪", lines))
    # 前に垂れた横の房: 前髪の絵の、左右それぞれの房の真ん中を通る線(y 340 から毛先まで 20px おき)
    al_ = layer_alpha("front hair"); lines = {}
    for nm, sl in (("左の房", slice(0, 430)), ("右の房", slice(534, 960))):
        pts_ = []
        for y in range(340, 540, 20):
            xs_ = np.nonzero(al_[y, sl])[0]
            if len(xs_) >= 4: pts_.append(["front hair", float(xs_.mean() + sl.start), float(y)])
        if len(pts_) >= 5: lines[nm] = pts_
    groups.append(("前に垂れた横の房(前髪の絵。y 340 より下)", lines))
    bend_poses = (("右", 1, 0), ("左", -1, 0), ("上", 0, 1), ("下", 0, -1), ("右上", 1, 1), ("右下", 1, -1), ("左上", -1, 1), ("左下", -1, -1))
    async with Page() as pg:
        for _, k, rev in pup: await pg.puppet(k, rev=rev)
        bend = {}
        for title, lines in groups:
            for _, k, _ in pup:
                for name, ax, ay in bend_poses:
                    worst, where = 0.0, None
                    for x, pts_ in lines.items():
                        g = np.array(await pg.points(k, pts_, {"angleX": ax, "angleY": ay}))
                        r0 = np.array([[p_[1], p_[2]] for p_ in pts_])
                        seg = lambda q: np.degrees(np.arctan2(np.diff(q, axis=0)[:, 0], np.diff(q, axis=0)[:, 1]))
                        turn = np.abs(np.diff(seg(g)) - np.diff(seg(r0)))                 # 元の線の曲がりは引く
                        i = int(np.argmax(turn))
                        if turn[i] > worst: worst, where = float(turn[i]), (x, int(pts_[i + 1][2]))
                    bend[title, k, name] = (worst, where)
    # 前に垂れた横の房の毛先(y 500 あたり)の動き
    tip_pts = [pts_[-1] for pts_ in groups[1][1].values()]
    async with Page() as pg:
        for _, k, rev in pup: await pg.puppet(k, rev=rev)
        tipmv = {}
        for _, k, _ in pup:
            base = np.array(await pg.points(k, tip_pts, {}))
            for name, ax, ay in bend_poses:
                tipmv[k, name] = (np.array(await pg.points(k, tip_pts, {"angleX": ax, "angleY": ay})) - base).mean(0)
    print("\n(5) 前に垂れた横の房の毛先(左右の房のいちばん下の点の平均)の動き(px。横, 縦)\n")
    print("| 向き | " + " | ".join(f"あい {nm}" for nm, _, _ in reversed(pup)) + " |\n|---|" + "---|" * len(pup))
    for name, _, _ in bend_poses:
        print(f"| {name} | " + " | ".join(f"{tipmv[k, name][0]:+.1f}, {tipmv[k, name][1]:+.1f}" for _, k, _ in reversed(pup)) + " |")
    for title, lines in groups:
        print(f"\n(4) {title}の縦の線の折れ(度)。縦の線 {len(lines)} 本(x = " + "・".join(str(x) for x in lines) + ")を 40px おきに変形して、隣り合う区間の向きがいちばん変わる所の角度(かっこ = その場所 x, y)\n")
        print("| 向き | " + " | ".join(f"あい {nm}" for nm, _, _ in reversed(pup)) + " |\n|---|" + "---|" * len(pup))
        for name, _, _ in bend_poses:
            print(f"| {name} | " + " | ".join(f"{bend[title, k, name][0]:.1f}°{bend[title, k, name][1]}" for _, k, _ in reversed(pup)) + " |")
    print("\n(3) 後ろ髪の絵の点の動き(px。行ごとの左右の端の平均。上・下は縦の動き、左・右は横の動き。y 440 = 首の高さ、900 = 毛先)\n")
    print("| 後ろ髪の高さ y | " + " | ".join(f"{KEYS[key][0]} {nm}" for key in KEYS for nm, _, _ in reversed(pup)) + " |\n|---|" + "---|" * (len(pup) * 4))
    for r, y in enumerate(rows_y):
        cells = []
        for key in KEYS:
            ax = 1 if key in ("0,1", "0,-1") else 0
            for _, k, _ in reversed(pup): cells.append(f"{mv[k, key][r, ax]:+.1f}")
        print(f"| {y} | " + " | ".join(cells) + " |")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["video", "sheet", "alive", "numbers", "shape", "compare", "ratios", "gaps", "fareye", "diag", "maxref", "outline", "mirror", "lockgap", "lockfollow", "crown", "hem", "tilt", "cheek", "bangslip"])
    ap.add_argument("--before", help="shape / alive / compare / video / outline: 前として比べる git の版(video は無ければキーフォームなし)")
    ap.add_argument("--out", default="out.png")
    ap.add_argument("--keep", help="video: 途中のコマを 24 枚ほど残すフォルダ / diag: 上下左右の目の点を比べる git の版")
    a = ap.parse_args()
    # 撮っている途中で見えているページが読み直されると、画面に出さないパペットも消える。その時は最初からやり直す
    for attempt in range(5):
        try:
            asyncio.run({"video": video, "sheet": sheet, "alive": alive, "numbers": numbers, "shape": shape, "compare": compare, "ratios": ratios, "gaps": gaps, "fareye": fareye, "diag": diag, "maxref": maxref, "outline": outline, "mirror": mirror, "lockgap": lockgap, "lockfollow": lockfollow, "crown": crown, "hem": hem, "tilt": tilt, "cheek": cheek, "bangslip": bangslip}[a.cmd](a))
            break
        except (RuntimeError, KeyError, TypeError) as e:
            if attempt == 4 or not any(k in str(e) for k in ("undefined", "読み直された", "__kfq", "null")): raise
            print("ページが読み直されたのでやり直す:", str(e)[:120], flush=True)
