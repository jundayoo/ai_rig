#!/usr/bin/env python3
"""じゅんに選んでもらう段ちがいの絵(docs/qa/cubism/choice_*.png)を作る道具。
数字を変えた形は、作業用のファイル(models/<キャラ>/.var_*.json)で解くか、今の cubism.json にデフォーマを足して、画面に出さないパペットに直接入れる。
リポジトリの設定は変えない(解き直した時に書き換わる keyforms.targets.json は、終わったら git checkout で戻す)。選ばれた段だけ、後で keyforms.src.json / rig.json に入れる。

使い方(ai_rig の中で): uv run -q --with websockets --with pillow --with numpy --with scipy python tools/kf_choice.py neck2 [neck] [lock]
  neck2: 頭について行く物全部を下へずらす(8 / 14 / 20px・8px + 襟 10px)。体・服はそのまま(body.liftY 0)
  neck:  体ごと上げる・襟だけ上げる    lock: 奥の側の房を顔と一緒に回す量
"""
import sys, json, asyncio, copy
from argparse import Namespace
from pathlib import Path
import kf_model
import numpy as np
from PIL import Image, ImageDraw, ImageFont
sys.path.insert(0, '/Users/jun/dev/tools/ai_rig/tools')
import kf_tool, kf_qa, kf_cdp
import kf_detect as kd
from kf_cdp import Page, ROOT
MODEL = kf_model.DIR
SRC0 = json.loads((MODEL / 'keyforms.src.json').read_text())
TMP_SRC, TMP_OUT = MODEL / '.var_src.json', MODEL / '.var_cubism.json'
FONT = "/System/Library/Fonts/ヒラギノ角ゴシック W6.ttc"
font = lambda n: ImageFont.truetype(FONT, n)

async def solve(src, lift=None):
    TMP_SRC.write_text(json.dumps(src, ensure_ascii=False))
    kf_tool.SRC, kf_tool.OUT = TMP_SRC, TMP_OUT
    orig = kf_tool.RigInfo.__init__
    def init(self):
        orig(self)
        if lift is not None: self.rig.setdefault('body', {})['liftY'] = lift
    kf_tool.RigInfo.__init__ = init
    async def nocheck(args): pass
    kf_tool.check = nocheck
    try:
        await kf_tool.build(Namespace(symmetric=False, debug=None, all=False, over=99, out='x', scale=1))
    finally:
        kf_tool.RigInfo.__init__ = orig
    return json.loads(TMP_OUT.read_text())

async def make(pg, key, cubism, lift=None):
    js = ("(async()=>{window.__kfq=window.__kfq||{};const cv=document.createElement('canvas');cv.width=cv.height=" + str(json.loads((MODEL / "model.json").read_text())['canvas']['w']) + ";"
          "const m=await import('./runtime/puppet.js?v='+Date.now());const B='" + kf_cdp.MODEL + "';const j=(f)=>fetch(B+f,{cache:'no-store'}).then(r=>r.json());"
          "const [model,rig]=await Promise.all([j('model.json'),j('rig.json')]);"
          f"rig.cubism={json.dumps(cubism)};" + (f"rig.body.liftY={lift};" if lift is not None else "") +
          "const imgs=await Promise.all(model.layers.map(l=>new Promise((res,rej)=>{const im=new Image();im.onload=()=>res(im);im.onerror=()=>rej(new Error(l.file));im.src=B+l.file+'?v='+Date.now()})));"
          f"const p=new m.Puppet(cv,model,rig,imgs,{{seed:7}});p.auto=false;window.__kfq[{json.dumps(key)}]=p;return 1}})()")
    await pg.ev(js)
    if key not in pg.keys: pg.keys.append(key)

def tag(im, big, small):
    d = ImageDraw.Draw(im)
    d.rectangle([0, 0, 28 + 26 * len(big), 52], fill=(255, 255, 255))
    d.text((8, 4), big, font=font(34), fill=(220, 0, 60))
    d.text((8, im.height - 26), small, font=font(16), fill=(0, 70, 190), stroke_width=3, stroke_fill=(255, 255, 255))
    return im

async def sheet(pg, levels, poses, box, z, out):
    w, h = round((box[2] - box[0]) * z), round((box[3] - box[1]) * z)
    sh = Image.new('RGB', (w * len(levels), h * len(poses)), (40, 40, 40))
    for c, (key, big) in enumerate(levels):
        for r, (name, params) in enumerate(poses):
            await pg.pose(key, params)
            im = (await pg.shot(key)).convert('RGB').crop(box).resize((w, h), Image.LANCZOS)
            sh.paste(tag(im, big, name), (c * w, r * h))
    sh.save(out); print('書いた:', out, sh.size)

CORNERS = [("右上 追従の角", {"angleX": 1, "angleY": 1, "angleZ": -0.25, "eyeX": 1, "eyeY": 1}), ("右下 追従の角", {"angleX": 1, "angleY": -1, "angleZ": -0.25, "eyeX": 1, "eyeY": -1}),
           ("左上 追従の角", {"angleX": -1, "angleY": 1, "angleZ": 0.25, "eyeX": -1, "eyeY": 1}), ("左下 追従の角", {"angleX": -1, "angleY": -1, "angleZ": 0.25, "eyeX": -1, "eyeY": -1})]

def skin_len(img):
    """あごの先から真下へ、服(濃い色・青)に当たるまでの肌の長さ"""
    d = kd.detect(img); c = d["_cls"]; x = int(round(d["chin"][0])); y = int(d["chin"][1]) + 3
    y0 = y
    while y < 700 and not (np.isin(c[y:y + 3, x - 1:x + 2], (kd.DARK, kd.BLUE)).all()): y += 1
    return y - y0 + 3

async def main(which):
    cur = json.loads((MODEL / 'cubism.json').read_text())
    async with Page() as pg:
        if 'neck' in which:
            def collar(n):
                """服の襟のまわりだけを上へ寄せる、止まった形(どの向きでも同じ)。体・髪・首は動かさない"""
                c = copy.deepcopy(cur)
                rows_y = [1.0, 1.0, 0.6, 0.25, 0.0]                       # y 380, 420, 460, 500, 540 での割合
                form = [v for ry in rows_y for _ in range(5) for v in (0.0, -n * ry)]
                c["deformers"]["collar"] = {"type": "warp", "parent": None, "box": [330, 380, 634, 540], "cols": 4, "rows": 4, "forms": {"0,0": form}}
                c["parts"]["topwear"] = {"deformer": "collar", "body": True}
                return c
            cols = [("n0", "前", "d61dbb7(体はそのまま・上の置き直し +12)"), ("n1", "A 今", "体ごと 8px 上げる(body.liftY 8)"), ("n2", "B", "襟だけ 10px 上げる(体と髪はそのまま)"), ("n3", "C", "襟だけ 18px 上げる")]
            await pg.puppet("n0", rev="d61dbb7")
            await make(pg, "n1", cur)
            await make(pg, "n2", collar(10), 0)
            await make(pg, "n3", collar(18), 0)
            poses = [("正面", {}), ("上", {"angleY": 1}), ("右", {"angleX": 1}), CORNERS[3]]
            await sheet(pg, [(k, b) for k, b, _ in cols], poses, (300, 250, 664, 600), 0.9, ROOT / 'docs/qa/cubism/choice_neck.png')
            src = SRC0
            ref_f = kd.load_ref(ROOT / src['refs']['front'], kd.ref_map(src['refs'], None))
            def nk(img):
                try:
                    n = kf_qa._neck(img); return f"{n['chin'] - n['hood']:+.0f}"
                except Exception: return "—"
            print(f"見本 正面: あご − 襟 {nk(ref_f)}px・あごの先から服までの肌 {skin_len(ref_f)}px")
            print("| 段 | 中身 | 正面: あご − 襟 | 正面: あごの先から服までの肌の長さ | 上: あご − 襟 | 右: あご − 襟 |\n|---|---|---|---|---|---|")
            for k, b, what in cols:
                await pg.pose(k, {}); f = np.asarray((await pg.shot(k)).convert('RGB'))
                await pg.pose(k, {"angleY": 1}); u = np.asarray((await pg.shot(k)).convert('RGB'))
                await pg.pose(k, {"angleX": 1}); r = np.asarray((await pg.shot(k)).convert('RGB'))
                try: sl = skin_len(f)
                except Exception: sl = "—"
                print(f"| {b} | {what} | {nk(f)} | {sl} | {nk(u)} | {nk(r)} |")
        if 'neck2' in which:
            def variant(n, collar_n=0):
                """頭について行く物全部(顔・目・髪・耳・首の上の端)を、どの向きでも同じだけ下へずらす。体・服はそのまま。
                後ろ髪は首の高さまで同じだけ下げ、そこから下の端(毛先)に向けて 0 に(下の端の位置は変えない)。首は上の端だけ下がって縮む"""
                c = copy.deepcopy(cur); D = c["deformers"]
                D["headDrop"] = {"type": "rotation", "parent": None, "pivot": json.loads((MODEL / "rig.json").read_text())["head"]["pivot"], "forms": {"0,0": {"angle": 0, "dx": 0, "dy": n, "scale": 1}}}
                for name in ("headRoll", "hairTop", "neck"): D[name]["parent"] = "headDrop"
                rows = 12; ys = np.linspace(40, 940, rows + 1)
                form = [v for y in ys for _ in range(2) for v in (0.0, round(n * float(np.interp(y, [440, 920], [1, 0])), 2))]
                D["hairDrop"] = {"type": "warp", "parent": None, "box": [40, 40, 920, 940], "cols": 1, "rows": rows, "forms": {"0,0": form}}
                D["backHair"]["parent"] = "hairDrop"
                if collar_n:
                    cf = [v for ry in (1.0, 1.0, 0.6, 0.25, 0.0) for _ in range(5) for v in (0.0, -collar_n * ry)]
                    D["collar"] = {"type": "warp", "parent": None, "box": [330, 380, 634, 540], "cols": 4, "rows": 4, "forms": {"0,0": cf}}
                    c["parts"]["topwear"] = {"deformer": "collar", "body": True}
                return c
            cols = [("m0", "前", "d61dbb7(頭も体もそのまま・上の置き直し +12)"), ("m1", "A 8", "頭を 8px 下へ"), ("m2", "B 14", "頭を 14px 下へ"), ("m3", "C 20", "頭を 20px 下へ"), ("m4", "D 8+襟", "頭を 8px 下へ + 襟だけ 10px 上へ")]
            await pg.puppet("m0", rev="d61dbb7")
            for key, n, cn in (("m1", 8, 0), ("m2", 14, 0), ("m3", 20, 0), ("m4", 8, 10)): await make(pg, key, variant(n, cn), 0)
            poses = [("正面", {}), ("上", {"angleY": 1}), ("右", {"angleX": 1}), CORNERS[3]]
            await sheet(pg, [(k, b) for k, b, _ in cols], poses, (300, 230, 664, 620), 0.9, ROOT / 'docs/qa/cubism/choice_neck2.png')
            ref_f = kd.load_ref(ROOT / SRC0['refs']['front'], kd.ref_map(SRC0['refs'], None))
            def nk(img):
                try:
                    n = kf_qa._neck(img); return f"{n['chin'] - n['hood']:+.0f}", f"{n['chin']:.0f}"
                except Exception: return "—", "—"
            print(f"見本 正面: あご − 襟 {nk(ref_f)[0]}px・あごの先から服までの肌 {skin_len(ref_f)}px")
            print("| 段 | 中身 | 正面: あごの先の高さ y | 正面: あご − 襟 | 正面: あごの先から服までの肌の長さ | 上: あごの先の高さ y | 上: あご − 襟 |\n|---|---|---|---|---|---|---|")
            for k, b, what in cols:
                await pg.pose(k, {}); f = np.asarray((await pg.shot(k)).convert('RGB'))
                await pg.pose(k, {"angleY": 1}); u = np.asarray((await pg.shot(k)).convert('RGB'))
                try: sl = skin_len(f)
                except Exception: sl = "—"
                print(f"| {b} | {what} | {nk(f)[1]} | {nk(f)[0]} | {sl} | {nk(u)[1]} | {nk(u)[0]} |")
        if 'lock' in which:
            margins = [("A 今", None), ("B", 6), ("C", 14)]
            for i, (nm, mg) in enumerate(margins):
                if mg is None: cub = cur
                else:
                    src = copy.deepcopy(SRC0)
                    for l in src['landmarks']:
                        if l['name'].startswith('左の房の内側の線'): l['d']['-1,0'] = [(334 - mg) - 377, -3]
                        if l['name'].startswith('右の房の内側の線'): l['d']['1,0'] = [(613 + mg) - 587, -3]
                    cub = await solve(src)
                await make(pg, f"k{i}", cub)
            poses = [("右", {"angleX": 1}), ("左", {"angleX": -1})] + CORNERS
            await sheet(pg, [(f"k{i}", nm) for i, (nm, _) in enumerate(margins)], poses, (300, 170, 664, 450), 0.95, ROOT / 'docs/qa/cubism/choice_lock.png')
            T = json.loads((MODEL / 'keyforms.targets.json').read_text())['landmarks']
            by = {}
            for l in T: by.setdefault(l['name'], l)
            items = [['eyelash', *by['画面左の目 左の端']['p']], ['front hair', 377, 300], ['eyelash', *by['画面右の目 右の端']['p']], ['front hair', 587, 300]]
            print("奥の目の外の端と、目の横の房の内側の線(目の高さ)の間(px。+ = その幅だけ肌が見える、− = 重なっている)。正面は −8 / −7\n")
            print("| 段 | 右(奥 = 画面右の目) | 左(奥 = 画面左の目) | 右上の角 | 右下の角 | 左上の角 | 左下の角 |\n|---|---|---|---|---|---|---|")
            for i, (nm, mg) in enumerate(margins):
                cells = []
                for name, params in poses:
                    v = {k: params[k] for k in params if k.startswith('angle')}
                    g = await pg.points(f"k{i}", items, v)
                    cells.append(f"{(g[3][0] - g[2][0]) if params['angleX'] > 0 else (g[0][0] - g[1][0]):+.0f}")
                print(f"| {nm} | " + " | ".join(cells) + " |")
asyncio.run(main(sys.argv[1:]))
