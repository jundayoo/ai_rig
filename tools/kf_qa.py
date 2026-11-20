#!/usr/bin/env python3
"""キーフォームの首振りの確認の絵と動画を作る(画面に出さないパペットで撮るので、見えている画面は変えない)。

  video: 首振りの往復(angleX -1→+1→-1、angleY +1→-1、ぐるっと 1 周)を、前(キーフォームなし = 小さい視差)と後で並べた動画
  sheet: 要所のコマを 1 枚に(左右の途中・±1 は見本と横並び・斜め・まばたき・口・表情 0〜9 と「-」)
  alive: 振り子とまばたきが動いているかを数字で(自動モードで 12 秒進めて、髪の振れとまばたきの回数を数える)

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
        await pg.puppet("before", cubism=False)
        await pg.puppet("after")
        for k in ("before", "after"):
            await pg.pose(k)
        for n, (ax, ay) in enumerate(traj):
            tiles = []
            for k, name in (("before", "前(小さい視差)"), ("after", "後(パーツごとのキーフォーム)")):
                await pg.ev(f"(()=>{{const p=window.__kfq[{json.dumps(k)}];p.set('angleX',{ax});p.set('angleY',{ay});p.update(1/30);return 1}})()")
                im = (await pg.shot(k, scale)).convert("RGB").crop(crop)
                tiles.append(label(im, f"{name}  angleX {ax:+.2f}  angleY {ay:+.2f}"))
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


async def sheet(args):
    src = json.loads((MODEL / "keyforms.src.json").read_text())
    rig = json.loads((MODEL / "rig.json").read_text())
    box = (290, 40, 680, 500); z = 0.82
    W, H = round((box[2] - box[0]) * z), round((box[3] - box[1]) * z)
    fit = lambda im: im.convert("RGB").crop(box).resize((W, H), Image.LANCZOS)
    ref = lambda key: fit(Image.fromarray(kd.load_ref(ROOT / src["refs"]["keys"][key], src["refs"]["map"])))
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
    """振り子とまばたきが動いているか(自動モードで 12 秒、首も振る)"""
    async with Page() as pg:
        res = {}
        for k, cub in (("before", False), ("after", True)):
            await pg.puppet(k, cubism=cub)
            res[k] = await pg.ev("(()=>{const p=window.__kfq[" + json.dumps(k) + "];p.releaseAll();p.auto=true;p.reset(7);let blinks=0,prev=1,minOpen=1;const peak={};"
                                 "for(let i=0;i<360;i++){const t=i/30;p.set('angleX',Math.sin(t*2*Math.PI*0.5));p.update(1/30);const o=p.get('eyeOpenL');if(o<0.5&&prev>=0.5)blinks++;prev=o;minOpen=Math.min(minOpen,o);"
                                 "const h=p.hairState();for(const n in h)peak[n]=Math.max(peak[n]||0,Math.abs(h[n]))}"
                                 "for(const n in peak)peak[n]=Math.round(peak[n]*10)/10;return {blinks,minOpen:Math.round(minOpen*100)/100,peak}})()")
        print("| | まばたきの回数(12 秒) | 目のいちばん閉じた値 | 毛先の振れの最大 px(揺れもの別) |\n|---|---|---|---|")
        for k, name in (("before", "前(キーフォームなし)"), ("after", "後")):
            r = res[k]; print(f"| {name} | {r['blinks']} | {r['minOpen']} | {json.dumps(r['peak'])} |")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["video", "sheet", "alive"])
    ap.add_argument("--out", default="out.png")
    ap.add_argument("--keep", help="video: 途中のコマを 24 枚ほど残すフォルダ")
    a = ap.parse_args()
    # 撮っている途中で見えているページが読み直されると、画面に出さないパペットも消える。その時は最初からやり直す
    for attempt in range(5):
        try:
            asyncio.run({"video": video, "sheet": sheet, "alive": alive}[a.cmd](a))
            break
        except (RuntimeError, KeyError, TypeError) as e:
            if attempt == 4 or not any(k in str(e) for k in ("undefined", "読み直された", "__kfq", "null")): raise
            print("ページが読み直されたのでやり直す:", str(e)[:120], flush=True)
