"""首まわりの透けた穴(じゅん「首の後ろいつも穴が空いてるから気をつけてね」2026-12-04。台帳 F77)。

背景を透明で撮り、首まわりの箱(キャンバスの x 300〜660・y 360〜560)の行ごとに、いちばん左といちばん右の不透明の画素の間で透明な画素を拾う。
後ろ髪(back hair・hair top)は隠して撮る(首の後ろの布が無いと、ふだんは後ろ髪が見える = じゅんの言う「穴」)。外(上の端・左右の端)とつながらない、6 画素以上のかたまりだけを穴として数える(髪の束の間のすき間や、上から入り込む切れ込みは数えない)。
かしげ・首振り・上下・体を回す・体の傾き・その組み合わせの 15 姿。kf_neckfill.py check(首の横に見える胴の肌)と組で使う。

使い方(作業ツリーで):
  uv run -q --with websockets --with pillow --with numpy --with scipy python tools/kf_neckhole.py check [--out <フォルダ>]   # AI_RIG_MODEL のモデル(AI_RIG_HAIR で髪の組み合わせも)
  … tools/kf_neckhole.py selftest       # 胴の絵の首の後ろの布を、ページの中だけで消して(ファイルは触らない)外れが出るのを確かめる
--out を付けると、数の出た姿の首まわりを 2 倍・穴を緑・背景を桃色で塗った絵を書く。合格 1 姿 20 画素まで(ai6・ai9・ai11 は 0)。
"""
import sys, os, json, argparse, asyncio
import numpy as np, scipy.ndimage as ndi
from PIL import Image
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import kf_cdp, kf_model

POSES = [{}, {"angleZ": 1}, {"angleZ": -1}, {"angleX": 1}, {"angleX": -1}, {"angleY": 1}, {"angleY": -1}, {"angleX": 1, "angleZ": 1}, {"angleX": -1, "angleZ": -1},
         {"bodyX": 1}, {"bodyX": -1}, {"bodyZ": 1}, {"bodyZ": -1}, {"angleX": 1, "bodyX": -1}, {"angleX": -1, "bodyX": 1}]
BOX = (300, 660, 360, 560)          # x0, x1, y0, y1
LIMIT = 20
# selftest で消す所(キャンバス): 下ろした姿で首に隠れている、えりの後ろの布
BREAK = (440, 525, 400, 470)


def holes(rgba):
    x0, x1, y0, y1 = BOX
    sub = rgba[y0:y1, x0:x1, 3] > 128
    hole = np.zeros_like(sub)
    for r in range(sub.shape[0]):
        xs = np.where(sub[r])[0]
        if len(xs): hole[r, xs[0]:xs[-1]] = ~sub[r, xs[0]:xs[-1]]
    lab, n = ndi.label(hole); keep = np.zeros_like(hole)
    for j in range(1, n + 1):
        c = lab == j; ys, _ = np.where(c)
        if ys.min() > 0 and c.sum() >= 6: keep |= c
    return keep


def near_neck(nk, fc, tw):
    """首のまわり(首の層の影絵から 12px)で、あごの下(列ごとに、顔の層のいちばん下の画素より下)。箱の大きさに切る。
    あごより上や、えりの上の端より上の、顔と髪とフードの間のすき間(後ろ髪を隠したので背景が見える)は数えない"""
    x0, x1, y0, y1 = BOX
    r = ndi.binary_dilation(nk, iterations=12) & ~nk
    low = np.where(fc.any(0), fc.shape[0] - 1 - np.argmax(fc[::-1], axis=0), 10 ** 6)
    r &= np.arange(fc.shape[0])[:, None] > low[None, :] + 2
    top = np.where(tw.any(0), np.argmax(tw, axis=0), 10 ** 6)             # 胴の絵(えり)の上の端より下だけ = えりと首の間。フードの上の髪のすき間は数えない
    r &= np.arange(tw.shape[0])[:, None] > top[None, :]
    return r[y0:y1, x0:x1]


def break_js(key):
    """胴の絵(topwear)の首の後ろの布を、ページの中のテクスチャだけで透明にする(ファイルは触らない)"""
    x0, x1, y0, y1 = BREAK
    return ("(async()=>{const p=window.__kfq[" + json.dumps(key) + "];const L=p.byName['topwear'];const m=L.meta;"
            "const im=await new Promise((res,rej)=>{const i=new Image();i.onload=()=>res(i);i.onerror=rej;i.src=" + json.dumps(kf_model.URL) + "+m.file+'?v='+Date.now()});"
            "const c=document.createElement('canvas');c.width=im.width;c.height=im.height;const g=c.getContext('2d');g.drawImage(im,0,0);"
            f"const sx=im.width/m.w,sy=im.height/m.h;g.clearRect(({x0}-m.x)*sx,({y0}-m.y)*sy,{x1 - x0}*sx,{y1 - y0}*sy);"
            "const gl=p.gl;gl.bindTexture(gl.TEXTURE_2D,L.tex);gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL,true);gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA,gl.RGBA,gl.UNSIGNED_BYTE,c);"
            "try{gl.generateMipmap(gl.TEXTURE_2D)}catch(e){}return 1})()")


async def measure(out=None, broken=False):
    rows = []
    async with kf_cdp.Page() as pg:
        k = "neckhole"; await pg.puppet(k)
        if broken: await pg.ev(break_js(k))
        for i, P in enumerate(POSES):
            # 後ろ髪は隠して撮る(首の後ろの布が無い所は、後ろ髪が見えて背景が透けないので、隠さないと穴を拾えない)
            await pg.pose(k, P, pre="if(p.setRecolor&&p.rig.recolor){for(const g in p.rig.recolor.groups)p.setRecolor(g,null)}"
                          "p.layers.forEach(L=>{if(L.meta._v0===undefined)L.meta._v0=L.meta.visible;L.meta.visible=L.meta._v0&&!['back hair','hair top'].includes(L.name)});")
            a = np.asarray((await pg.shot_view(k, (0, 0, 960, 1400), bg=(0, 0, 0, 0))).convert("RGBA"))
            await pg.pose(k, P, pre="p.layers.forEach(L=>{if(L.meta._v0===undefined)L.meta._v0=L.meta.visible;L.meta.visible=L.meta._v0&&L.name==='neck'});")
            nk = np.asarray((await pg.shot_view(k, (0, 0, 960, 1400), bg=(0, 0, 0, 0))).convert("RGBA"))[..., 3] > 127
            await pg.pose(k, P, pre="p.layers.forEach(L=>{L.meta.visible=L.meta._v0&&L.name==='face'});")
            fc = np.asarray((await pg.shot_view(k, (0, 0, 960, 1400), bg=(0, 0, 0, 0))).convert("RGBA"))[..., 3] > 127
            await pg.pose(k, P, pre="p.layers.forEach(L=>{L.meta.visible=L.meta._v0&&L.name==='topwear'});")
            tw = np.asarray((await pg.shot_view(k, (0, 0, 960, 1400), bg=(0, 0, 0, 0))).convert("RGBA"))[..., 3] > 127
            await pg.pose(k, {}, pre="p.layers.forEach(L=>{if(L.meta._v0!==undefined)L.meta.visible=L.meta._v0});")
            keep = holes(a) & near_neck(nk, fc, tw); rows.append(int(keep.sum()))
            if out and keep.sum() > 0:
                x0, x1, y0, y1 = BOX
                im = Image.fromarray(a).crop((x0, y0, x1, y1)); bg = Image.new("RGBA", im.size, (255, 0, 255, 255)); bg.alpha_composite(im)
                g = np.asarray(bg).copy(); g[keep] = [0, 255, 0, 255]
                Image.fromarray(g).resize((im.width * 2, im.height * 2)).save(f"{out}/{kf_model.NAME}_{i}.png")
    return rows


def check(out=None):
    rows = asyncio.run(measure(out))
    ok = max(rows) <= LIMIT
    print(f"首まわりの穴({kf_model.NAME}{'+' + kf_cdp.HAIR if kf_cdp.HAIR else ''}・{len(POSES)} 姿): {'・'.join(map(str, rows))}・最大 {max(rows)}(合格 {LIMIT} まで){'' if ok else ' ← 外れ'}")
    return 0 if ok else 1


def selftest():
    good = asyncio.run(measure()); bad = asyncio.run(measure(broken=True))
    ok = max(good) <= LIMIT < max(bad)
    print(f"首まわりの穴の試し({kf_model.NAME}): そのまま 最大 {max(good)}・首の後ろの布を消すと 最大 {max(bad)}({'・'.join(map(str, bad))})"
          f" → {'外れを拾えた' if ok else '拾えない ← 外れ'}")
    return 0 if ok else 1


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("cmd", choices=["check", "selftest"]); ap.add_argument("--out"); a = ap.parse_args()
    sys.exit(check(a.out) if a.cmd == "check" else selftest())


if __name__ == "__main__":
    main()
