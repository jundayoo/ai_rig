"""三つ編みなし(?braid=0)で、三つ編みがあった所に穴が空かないか(台帳 F78。じゅん「三つ編みって外せるの?」「三つ編みとリボンはセットやな」2026-12-04)。

三つ編み・リボン・サンタの鈴(index.html の BRAID_SET)を隠して 12 姿で撮り、三つ編みの影絵(その姿で三つ編みだけを撮った物)を 4px 広げた所のうち、
外(箱の上の端)とつながらない透明のかたまり(6 画素以上)の画素数を数える。
三つ編みの下には、絵師が描いた髪の束の間のすき間(細い毛の束と髪の間。ふだんは三つ編みやリボンの垂れが隠す)があり、画素の計算では欠けと見分けられない
(幅でも外からの距離でも分けられなかった。ai5・ai7 は幅 5〜6px、ai6 は 12px)。そこで、目で見て「欠けではない」と確かめた時の数を
docs/qa/braid/baseline.json に姿ごとに置き、それより 20 画素を超えて増えたら外れにする(動かすと新しく穴が開く・髪の絵が欠ける、を拾う)。

使い方(作業ツリーで):
  uv run -q --with websockets --with pillow --with numpy --with scipy python tools/kf_braid.py check [--out <フォルダ>]   # AI_RIG_MODEL のモデル(三つ編みの層が無いモデルは「無し」で 0)
  … tools/kf_braid.py baseline     # 今の数を基準として書く。必ず --out の絵を 8 倍で見て、緑が絵師のすき間だけと確かめてから
  … tools/kf_braid.py selftest     # 後ろ髪をページの中だけで隠して(ファイルは触らない)外れが出るのを確かめる
"""
import sys, os, json, argparse, asyncio
import numpy as np, scipy.ndimage as ndi
from PIL import Image
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import kf_cdp, kf_model

BRAID_SET = ["braid", "ribbon", "santa_bell"]          # index.html と同じ
POSES = [{}, {"angleX": 1}, {"angleX": -1}, {"angleY": 1}, {"angleY": -1}, {"angleZ": 1}, {"angleZ": -1},
         {"bodyX": 1}, {"bodyX": -1}, {"bodyZ": 1}, {"bodyZ": -1}, {"angleX": 1, "angleZ": 1}]
BOX = (280, 800, 0, 600)          # x0, x1, y0, y1
LIMIT = 20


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


async def measure(out=None, broken=False):
    rows = []
    async with kf_cdp.Page() as pg:
        k = "braidhole"; await pg.puppet(k)
        if not await pg.ev(f"window.__kfq[{json.dumps(k)}].layers.some(L=>L.name==='braid')"):
            return None
        hide = "p.layers.forEach(L=>{if(L.meta._v0===undefined)L.meta._v0=L.meta.visible;L.meta.visible=L.meta._v0&&!" + json.dumps(BRAID_SET) + ".includes(L.name)});"
        only = "p.layers.forEach(L=>{if(L.meta._v0===undefined)L.meta._v0=L.meta.visible;L.meta.visible=L.meta._v0&&L.name==='braid'});"
        if broken:   # わざと壊す: 後ろ髪をページの中だけで隠す
            hide = hide.replace("&&!", "&&L.name!=='back hair'&&!")
        for i, P in enumerate(POSES):
            await pg.pose(k, P, pre=only)
            bm = np.asarray((await pg.shot_view(k, (0, 0, 960, 1400), bg=(0, 0, 0, 0))).convert("RGBA"))[..., 3] > 127
            await pg.pose(k, P, pre=hide)
            a = np.asarray((await pg.shot_view(k, (0, 0, 960, 1400), bg=(0, 0, 0, 0))).convert("RGBA"))
            await pg.pose(k, {}, pre="p.layers.forEach(L=>{if(L.meta._v0!==undefined)L.meta.visible=L.meta._v0});")
            x0, x1, y0, y1 = BOX
            near = ndi.binary_dilation(bm, iterations=4)[y0:y1, x0:x1]
            keep = holes(a) & near; rows.append(int(keep.sum()))
            if out and keep.sum() > 0:
                im = Image.fromarray(a).crop((x0, y0, x1, y1)); bg = Image.new("RGBA", im.size, (255, 0, 255, 255)); bg.alpha_composite(im)
                g = np.asarray(bg).copy(); g[keep] = [0, 255, 0, 255]
                Image.fromarray(g).save(f"{out}/{kf_model.NAME}_braid_{i}.png")
    return rows


BASE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "docs", "qa", "braid", "baseline.json")


def key():
    return kf_model.NAME + ("+" + kf_cdp.HAIR if kf_cdp.HAIR else "")


def load_base():
    return json.load(open(BASE)) if os.path.exists(BASE) else {}


def judge(rows):
    base = load_base().get(key())
    if base is None: return None, [r for r in rows]
    return all(r <= b + LIMIT for r, b in zip(rows, base)), [r - b for r, b in zip(rows, base)]


def check(out=None):
    rows = asyncio.run(measure(out))
    if rows is None:
        print(f"三つ編みなしの穴({key()}): 三つ編みの層が無い"); return 0
    ok, inc = judge(rows)
    if ok is None:
        print(f"三つ編みなしの穴({key()}): 基準が無い ← 外れ(--out の絵を見てから baseline)。今 {'・'.join(map(str, rows))}"); return 1
    print(f"三つ編みなしの穴({key()}・{len(POSES)} 姿): 基準からの増え {'・'.join(map(str, inc))}・最大 {max(inc)}(合格 {LIMIT} まで){'' if ok else ' ← 外れ'}")
    return 0 if ok else 1


def baseline():
    rows = asyncio.run(measure())
    if rows is None:
        print(f"三つ編みなしの穴({key()}): 三つ編みの層が無い"); return 0
    d = load_base(); d[key()] = rows; os.makedirs(os.path.dirname(BASE), exist_ok=True)
    json.dump(d, open(BASE, "w"), ensure_ascii=False, indent=1)
    print(f"三つ編みなしの穴の基準({key()}): {'・'.join(map(str, rows))} を書いた"); return 0


def selftest():
    good = asyncio.run(measure()); bad = asyncio.run(measure(broken=True))
    if good is None:
        print(f"三つ編みなしの穴の試し({key()}): 三つ編みの層が無い ← 外れ"); return 1
    g, gi = judge(good); b, bi = judge(bad)
    ok = g is True and b is False
    print(f"三つ編みなしの穴の試し({key()}): そのまま 増え最大 {max(gi)}・後ろ髪を隠すと 増え最大 {max(bi)} → {'外れを拾えた' if ok else '拾えない ← 外れ'}")
    return 0 if ok else 1


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("cmd", choices=["check", "baseline", "selftest"]); ap.add_argument("--out"); a = ap.parse_args()
    sys.exit(check(a.out) if a.cmd == "check" else baseline() if a.cmd == "baseline" else selftest())


if __name__ == "__main__":
    main()
