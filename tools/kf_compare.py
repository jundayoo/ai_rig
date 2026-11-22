"""同じ動きを、案ごとに横に並べた動画と止めた絵にする道具。じゅんに案を選んでもらう時に使う。設定ファイル(spec.json)1 枚から作る。
画面に出さないパペットを案ごとに作り、同じ種(seed)・同じ dt(1/fps)で進めるので、同じ案を 2 つ並べたらどのコマも同じ絵になる。
見えている画面(じゅんが見ている方)の値は変わらない。パペットのキーは cmp0, cmp1, … を使う。

使い方(R = uv run -q --with websockets --with pillow --with numpy python):
  R tools/kf_compare.py example                                             # spec の見本を出す(ファイルに保存して使う)
  R tools/kf_compare.py video --spec spec.json --out 出す.mp4 [--stills 止めた絵.png] [--model ai4] [--keep コマを残すフォルダ]
      動画。いちばん上に黒い字で say を 1 行、各コマの左上に赤い字で案の見出し。--stills は stillsAt の時刻のコマを縦に並べた絵
  R tools/kf_compare.py sheet --spec spec.json --out 出す.png [--model ai4]
      止めた姿を並べた絵。案が 2 つ以上なら、縦に案・横に姿。crop があれば切り抜く

spec の書き方(JSON):
  size       1 案の絵の一辺(px)。fps・seed はそのまま
  variants   横に並べる案の並び。{label: 見出し, rev: その版のパペット(省くと作業ツリー), js: 作った直後に流す JS}
             js の中では p がパペット(例: "p.rig.auto.body.sway=0.7;")。直した後の作り直しが要る時は p._buildKf() も書く
  timeline   video 用。{t: 秒, say: 上の一言, ...} を時刻順に。t 秒から次の行まで、その行の動かし方になる
             auto: true     = 自動の動きにまかせる(手の値を全部放す)
             set: {名前: 値} = 書いた物だけを毎コマ入れる(書いていない物は前の行から持ち越さない)。値は数か、t(秒)の式(math の関数と pi が使える。例 "sin(t*2*pi/4)")
             look: [x, y]   = マウス追従(p.lookAt)。それ以外の行では p.lookAt(null)
             once: "JS"     = その行に入った最初のコマだけ流す JS(p がパペット。例: まばたきを今すぐ "p.blink.next=0;")
             end: true      = 終わりの時刻(最後の行に付ける)
  stillsAt   video --stills 用の時刻(秒)の並び
  poses      sheet 用。{label: 見出し, set: {名前: 値}} の並び。止めた姿にしてから値を入れる
  crop       sheet 用(省ける)。キャラの座標(960 の画面)での切り抜き [x0, y0, x1, y1]
"""
import sys, os, json, math, asyncio, base64, io, argparse, subprocess, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import kf_cdp
from kf_cdp import Page

FONT = '/System/Library/Fonts/ヒラギノ角ゴシック W6.ttc'
RED = (200, 0, 0)
TOP = 34  # 動画の上の、say を書く帯の高さ

EXAMPLE = {
    "size": 480,
    "fps": 30,
    "seed": 11,
    "variants": [
        {"label": "A 今のまま", "rev": None},
        {"label": "B 体の揺れを強く", "rev": None, "js": "p.rig.auto.body.sway=0.7;"},
    ],
    "timeline": [
        {"t": 0, "say": "ふだんの揺れ(何もしていない)", "auto": True},
        {"t": 2, "say": "体を左右に傾ける", "set": {"bodyZ": "sin((t-2)*2*pi/2)", "angleX": 0}},
        {"t": 4, "say": "右上を見る", "look": [1, 0.3]},
        {"t": 6, "say": None, "end": True},
    ],
    "stillsAt": [3, 5],
    "poses": [
        {"label": "正面", "set": {}},
        {"label": "体 右", "set": {"bodyX": 1}},
        {"label": "体 傾き 右", "set": {"bodyZ": 1}},
    ],
    "crop": [180, 300, 780, 800],
}

MATH = {k: getattr(math, k) for k in dir(math) if not k.startswith('_')}


def value(v, t):
    """set の値: 数はそのまま、文字は t(秒)の式(math の関数と min・max・abs・clamp だけ使える)"""
    if isinstance(v, (int, float)):
        return float(v)
    # min・max・abs と、clamp(値, 下, 上)も使える(「1 秒かけて 0 → 1 へ上げて止める」= "min(1, t - 2)" のような書き方のため)
    extra = {"min": min, "max": max, "abs": abs, "clamp": lambda x, a, b: max(a, min(b, x))}
    return float(eval(v, {"__builtins__": {}}, {**MATH, **extra, "t": t, "pi": math.pi}))


def row_at(tl, t):
    cur = tl[0]
    for r in tl:
        if r["t"] <= t:
            cur = r
    return cur


def row_js(r, t, fps):
    """その行の動かし方を JS に(p はパペット)。動かした後に 1 コマ進める"""
    js = ''
    if r.get("auto"):
        js += 'p.releaseAll();'
    for k, v in (r.get("set") or {}).items():
        js += f"p.set({json.dumps(k)},{value(v, t):.5f});"
    js += f"p.lookAt({r['look'][0]},{r['look'][1]});" if r.get("look") else 'p.lookAt(null);'
    return js + f'p.update(1/{fps});'


def decode(d, mode='RGB'):
    from PIL import Image
    return Image.open(io.BytesIO(base64.b64decode(d.split(',', 1)[1]))).convert(mode)


async def make_variants(pg, spec):
    keys = []
    for n, v in enumerate(spec["variants"]):
        k = f'cmp{n}'
        keys.append(k)
        await pg.puppet(k, v.get("rev"), seed=spec.get("seed", 11))
        if v.get("js"):
            await pg.ev(f"(()=>{{const p=window.__kfq.{k};{v['js']};return 1}})()")
    return keys


async def run_video(spec, out, stills, keep):
    from PIL import Image, ImageDraw, ImageFont
    size, fps = spec.get("size", 480), spec.get("fps", 30)
    tl = sorted(spec["timeline"], key=lambda r: r["t"])
    ends = [r["t"] for r in tl if r.get("end")]
    if not ends:
        sys.exit('timeline のどこかの行に "end": true を付けてください(終わりの時刻)')
    total = int(round(ends[-1] * fps))
    n = len(spec["variants"])
    fw, fh = size * n, size + TOP
    fw += fw % 2
    fh += fh % 2
    font = ImageFont.truetype(FONT, 24)
    small = ImageFont.truetype(FONT, 20)
    still_idx = {int(round(t * fps)) for t in spec.get("stillsAt", [])}
    still_frames = {}
    with tempfile.TemporaryDirectory() as tmp:
        d = keep or tmp
        os.makedirs(d, exist_ok=True)
        async with Page() as pg:
            keys = await make_variants(pg, spec)
            for k in keys:
                await pg.pose(k, {})
                await pg.ev(f"(()=>{{const p=window.__kfq.{k};p.auto=true;p.releaseAll();return 1}})()")
            last_row = None
            for i in range(total):
                t = i / fps
                r = row_at(tl, t)
                act = row_js(r, t, fps)
                if r.get("once") and r is not last_row:
                    act = r["once"] + act
                last_row = r
                fr = Image.new('RGB', (fw, fh), 'white')
                dr = ImageDraw.Draw(fr)
                for j, k in enumerate(keys):
                    u = await pg.ev(f"(()=>{{const p=window.__kfq.{k};{act}p.clearColor=[1,1,1,1];p.resize({size});p.render();return p.canvas.toDataURL('image/jpeg',0.93)}})()")
                    fr.paste(decode(u), (size * j, TOP))
                    dr.text((size * j + 10, TOP + 6), spec["variants"][j].get("label", ""), fill=RED, font=font)
                if r.get("say"):
                    dr.text((10, 5), r["say"], fill=(0, 0, 0), font=small)
                fr.save(f'{d}/f{i:05d}.jpg', quality=92)
                if i in still_idx:
                    still_frames[i] = fr.copy()
        cmd = ['ffmpeg', '-y', '-loglevel', 'error', '-framerate', str(fps), '-i', f'{d}/f%05d.jpg',
               '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-crf', '20', out]
        subprocess.run(cmd, check=True)
    if stills and still_frames:
        fs = [still_frames[i] for i in sorted(still_frames)]
        sh = Image.new('RGB', (fw, fh * len(fs)), 'white')
        for r_, im in enumerate(fs):
            sh.paste(im, (0, r_ * fh))
        sh.save(stills)
        print(stills, sh.size)
    print(out, f'{fw}x{fh}', 'frames', total)


async def run_sheet(spec, out):
    from PIL import Image, ImageDraw, ImageFont
    W = 960
    crop = tuple(spec["crop"]) if spec.get("crop") else None
    font = ImageFont.truetype(FONT, 24)
    vs, ps = spec["variants"], spec["poses"]
    rows = []
    async with Page() as pg:
        keys = await make_variants(pg, spec)
        for j, k in enumerate(keys):
            row = []
            for p in ps:
                await pg.pose(k, p.get("set") or {})
                u = await pg.ev(f"(()=>{{const p=window.__kfq.{k};p.clearColor=[1,1,1,1];p.resize({W});p.render();return p.canvas.toDataURL('image/png')}})()")
                im = decode(u)
                if crop:
                    im = im.crop(crop)
                dr = ImageDraw.Draw(im)
                dr.text((8, 6), p.get("label", ""), fill=RED, font=font)
                if len(vs) > 1:
                    dr.text((8, 38), vs[j].get("label", ""), fill=RED, font=font)
                row.append(im)
            rows.append(row)
    cw, ch = rows[0][0].size
    sh = Image.new('RGB', (cw * len(ps), ch * len(rows)), 'white')
    for r_, row in enumerate(rows):
        for c, im in enumerate(row):
            sh.paste(im, (c * cw, r_ * ch))
    sh.save(out)
    print(out, sh.size)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('cmd', choices=['video', 'sheet', 'example'])
    ap.add_argument('--spec')
    ap.add_argument('--out')
    ap.add_argument('--stills')
    ap.add_argument('--model', default='ai4')
    ap.add_argument('--keep', help='コマの jpg を残すフォルダ(確かめ用)')
    a = ap.parse_args()
    if a.cmd == 'example':
        print(json.dumps(EXAMPLE, ensure_ascii=False, indent=2))
        return
    if not a.spec or not a.out:
        sys.exit('--spec と --out が要ります')
    spec = json.load(open(a.spec))
    kf_cdp.MODEL = f'models/{a.model}/'
    if a.cmd == 'video':
        asyncio.run(run_video(spec, a.out, a.stills, a.keep))
    else:
        asyncio.run(run_sheet(spec, a.out))


if __name__ == '__main__':
    main()
