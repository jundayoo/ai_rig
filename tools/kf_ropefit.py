"""ひもの物理(rig.json の rope)の「太さ」と「真ん中の線」を、房の絵から測って作る道具
(じゅん「そのひもと房って同じ幅?」「同じにしないと腕に付いたときに腕を貫通して見えるんよね」2026-11-27。F70)。

ひも(runtime/rope.js)は、節ごとに「真ん中の線の上の点 + 太さ(半径)」で当たり相手の円をよける。太さが絵より細い所では、絵の端が円の中に残る = 腕が髪を貫通して見える。
太い所では、手が触れる前に髪がよける。そこで、節ごとの太さと真ん中の線を、そのひもで揺れるレイヤーの絵(不透明な所)から測る。

測り方(測るのは、ばねで揺れていない元の絵 = models/<キャラ>/layers の絵を model.json の場所に置いた物。画面は使わない):
  節の高さ y(ばねの rootY〜tipY を M 等分)ごとに、絵の y−rows 〜 y+rows の行(既定 ±3 行)を見る。
  行ごとに、不透明(アルファ --alpha 以上。既定 128)な画素の続き(ラン)を出し、幅が --thin px より細いランは捨てる(房から離れた細い毛。既定 0 = 捨てない)。
  残ったランの左端と右端 = その行の房の端。節の左端・右端 = 行ごとの値の中央値。真ん中 = (左 + 右) ÷ 2・太さ = (右 − 左) ÷ 2。
  太さは、さらに「節の受け持ち(上下の節との真ん中まで)の行で、真ん中の線(節の間はまっすぐ)から絵の遠い方の端まで」のいちばん大きい値まで広げる(--no-cover で止める)。
  節の間で絵がふくらむ所・毛先のカールでも、ひもの太さの縁(節の間はまっすぐ)が、絵より内側に入らない。
  その高さに絵が無い節(毛先より下)は 太さ −1(= 当たらない。rope.js の決まり)・真ん中は 1 つ上の節の値。

使い方(R = uv run -q --with pillow --with numpy python。sway だけ --with websockets も):
  R tools/kf_ropefit.py measure --model ai6                 # 節ごとの表(絵の端・真ん中・太さ と、今の rig.json の値・差)。書き換えない
  R tools/kf_ropefit.py write --model ai6 [--thin 0]         # rig.json の rope.ropes[].radius(ひもごとの [[y, 半径], …])・path・fit(測った時の設定)を書き直す(rope の所だけ。ほかの行は 1 字も変えない)
  R tools/kf_ropefit.py check --model ai6 [--tol 1.5]        # 今の rig.json の太さと真ん中の線が、絵から測った値と合っているか(節ごとの差が --tol px を超えたら終了コード 1。絵か rootY・M を変えたら流す)
  R tools/kf_ropefit.py sheet --model ai6 --out 絵.png [--before <版>] [--scale 1]   # 房の絵の上に、ひもの円を重ねた絵(左 = その版の rig.json・右 = 今の rig.json)
  R tools/kf_ropefit.py sway --model ai6 [--out 絵.png]      # 揺れて曲がった房(揺さぶる・首を振る・手で押す)でも、節が絵の真ん中に乗っているか(画面に出さないパペットで、節と、絵の左右の端を同じ計算で動かして比べる)
"""
import sys, os, json, argparse, subprocess
from pathlib import Path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
FONT = "/System/Library/Fonts/ヒラギノ角ゴシック W4.ttc"


def load(model, rev=None):
    """(rig, model.json)。rev を渡すとその版"""
    if rev:
        g = lambda f: json.loads(subprocess.run(["git", "-C", str(ROOT), "show", f"{rev}:models/{model}/{f}"], capture_output=True, check=True).stdout)
        return g("rig.json"), g("model.json")
    d = ROOT / "models" / model
    return json.loads((d / "rig.json").read_text()), json.loads((d / "model.json").read_text())


def rope_layers(model, rig, md):
    """ひもごとに (組の番号, ばねの名前, レイヤー(model.json の 1 件), アルファの絵(レイヤーの w × h に合わせた numpy))。レイヤー = そのばねで揺れる最初のレイヤー(puppet.js の _buildRopes と同じ選び方)"""
    out = []
    for gi, g in enumerate(rig["rope"]["ropes"]):
        for name in g["springs"]:
            L = next((l for l in md["layers"] if rig["layers"].get(l["name"], {}).get("spring") == name), None)
            if L is None or name not in rig["springs"]:
                continue
            im = Image.open(ROOT / "models" / model / L["file"]).convert("RGBA")
            if im.size != (L["w"], L["h"]):
                im = im.resize((L["w"], L["h"]), Image.LANCZOS)
            out.append((gi, name, L, np.array(im)[..., 3]))
    return out


def node_ys(rig, g, name):
    c = rig["springs"][name]
    M = g.get("M", 20)
    return [c["rootY"] + (c["tipY"] - c["rootY"]) * i / M for i in range(M + 1)]


def row_ends(row, alpha, thin):
    """1 行の房の端 (左, 右)(右は、最後の不透明な画素の右の縁)。無ければ None"""
    xs = np.flatnonzero(row >= alpha)
    if not len(xs):
        return None
    cut = np.flatnonzero(np.diff(xs) > 1)
    s = np.concatenate(([0], cut + 1)); e = np.concatenate((cut, [len(xs) - 1]))
    keep = [(xs[a], xs[b] + 1) for a, b in zip(s, e) if xs[b] + 1 - xs[a] >= max(1, thin)]
    return (keep[0][0], keep[-1][1]) if keep else None


def measure(L, A, ys, alpha=128, thin=0, rows=3, cover=True):
    """節ごとに [y, 左, 右, 真ん中, 太さ](絵が無い節は 左右 None・太さ −1・真ん中は 1 つ上の値)。
    cover = 太さを、節の受け持ち(上下の節との真ん中まで)の行で「真ん中の線(節の間はまっすぐ)から絵の遠い方の端まで」のいちばん大きい値まで広げる
    (節の間で絵がふくらむ所・毛先のカールでも、ひもの太さが絵より細くならない)"""
    out, last = [], None
    for y in ys:
        ends = []
        for r in range(int(round(y)) - rows, int(round(y)) + rows + 1):
            if 0 <= r - L["y"] < A.shape[0]:
                e = row_ends(A[r - L["y"]], alpha, thin)
                if e:
                    ends.append(e)
        # 見た行の半分より多くに絵がある時だけ「絵がある節」
        if len(ends) > rows:
            l = float(np.median([e[0] for e in ends])) + L["x"]; r_ = float(np.median([e[1] for e in ends])) + L["x"]
            last = (l + r_) / 2
            out.append([y, l, r_, last, (r_ - l) / 2])
        else:
            out.append([y, None, None, last, -1])
    # 根元より上に絵が無い時: 最初に測れた値で埋める
    first = next((o[3] for o in out if o[3] is not None), 0)
    for o in out:
        if o[3] is None:
            o[3] = first
    if cover and len(ys) > 1:
        sp = ys[1] - ys[0]
        for i, o in enumerate(out):
            if o[4] < 0:
                continue
            for yy in range(int(np.ceil(o[0] - sp / 2)), int(np.floor(o[0] + sp / 2)) + 1):
                if not 0 <= yy - L["y"] < A.shape[0]:
                    continue
                e = row_ends(A[yy - L["y"]], alpha, thin)
                if not e:
                    continue
                f = min(len(ys) - 1, max(0, (yy - ys[0]) / sp)); j = min(len(ys) - 2, int(f)); c = out[j][3] + (out[j + 1][3] - out[j][3]) * (f - j)
                o[4] = max(o[4], c - (e[0] + L["x"]), e[1] + L["x"] - c)
    return out


def lerp_at(P, y):
    """通り道 [[x, y], …] の、高さ y の x(puppet.js の _buildRopes と同じ読み方)"""
    k = 1
    while k < len(P) - 1 and P[k][1] < y:
        k += 1
    t = min(1, max(0, (y - P[k - 1][1]) / (P[k][1] - P[k - 1][1])))
    return P[k - 1][0] + (P[k][0] - P[k - 1][0]) * t


def radii(spec, ys, name):
    """太さの書き方 → 節ごとの並び(runtime/rope.js の ropeRadii と同じ)"""
    if isinstance(spec, dict):
        spec = spec.get(name, spec.get("default", 0))
    if spec is None:
        return [0.0] * len(ys)
    if isinstance(spec, (int, float)):
        return [float(spec)] * len(ys)
    if spec and isinstance(spec[0], list):
        out = []
        for y in ys:
            k = 1
            while k < len(spec) - 1 and spec[k][0] < y:
                k += 1
            a, b = spec[max(0, k - 1)], spec[min(len(spec) - 1, k)]
            t = min(1, max(0, (y - a[0]) / (b[0] - a[0]))) if b[0] > a[0] else 0
            out.append((a[1] if t < 0.5 else b[1]) if a[1] < 0 or b[1] < 0 else a[1] + (b[1] - a[1]) * t)
        return out
    return [float(spec[min(i, len(spec) - 1)]) for i in range(len(ys))]


def current(rig, g, name, ys):
    """今の rig.json の、節ごとの (真ん中の x, 太さ)"""
    P = (g.get("path") or {}).get(name)
    xs = [lerp_at(P, y) if P else rig["springs"][name]["rootX"] for y in ys]
    return xs, radii(g.get("radius", 0), ys, name)


def fit_opts(a, g):
    f = g.get("fit") or {}
    pick = lambda v, k, d: v if v is not None else f.get(k, d)
    return pick(a.alpha, "alpha", 128), pick(a.thin, "thin", 0), pick(a.rows, "rows", 3), pick(a.cover, "cover", True)


def cmd_measure(a, check=False):
    rig, md = load(a.model)
    bad = 0
    for gi, name, L, A in rope_layers(a.model, rig, md):
        g = rig["rope"]["ropes"][gi]
        alpha, thin, rows, cover = fit_opts(a, g)
        ys = node_ys(rig, g, name)
        Mz = measure(L, A, ys, alpha, thin, rows, cover)
        cx, cr = current(rig, g, name, ys)
        fy = (g.get("rootFreeY") or [None, None])
        print(f'\n{a.model} {name}(レイヤー {L["name"]}・アルファ {alpha} 以上・細い毛 {thin}px 未満は捨てる・±{rows} 行の中央値{"・節の間の絵まで覆う" if cover else ""})')
        print('| 節 | 高さ y | 絵の左 | 絵の右 | 絵の幅 | 絵の真ん中 | 今の線 x | 線の差 | 絵から測った太さ | 今の太さ | 太さの差 | 当たり |\n|---|---|---|---|---|---|---|---|---|---|---|---|')
        for i, (y, l, r, c, h) in enumerate(Mz):
            zone = '根元(固定)' if i == 0 else '絵が無い' if h < 0 else ('当たらない' if fy[0] is not None and y <= fy[0] else '弱い' if fy[1] is not None and y < fy[1] else '全部')
            dr = (cr[i] - h) if h >= 0 and cr[i] >= 0 else (0 if h < 0 and cr[i] < 0 else None)
            dc = cx[i] - c if h >= 0 else 0
            off = i > 0 and (dr is None or abs(dr) > a.tol or abs(dc) > a.tol)
            bad += 1 if off else 0
            print(f'| {i} | {y:.0f} | {"-" if l is None else f"{l:.0f}"} | {"-" if r is None else f"{r:.0f}"} | {"-" if l is None else f"{r - l:.0f}"} | {c:.1f} | {cx[i]:.1f} | {dc:+.1f} | {"無し" if h < 0 else f"{h:.1f}"} | {"当たらない" if cr[i] < 0 else f"{cr[i]:.1f}"} | '
                  f'{"-" if dr is None else f"{dr:+.1f}"} | {zone}{" ◀" if off and check else ""} |')
    if check:
        print(f'\n絵から測った値と {a.tol}px より違う節: {bad} 個' + ('(合格)' if not bad else '(外れ。tools/kf_ropefit.py write で作り直す)'))
        return 1 if bad else 0
    return 0


def find_block(text, key):
    """rig.json の文字の中の、いちばん上の階の "key": { … } の { から } まで(文字列の中のかっこは数えない)。(始まり, 終わりの次)"""
    i = text.index(f'\n "{key}": {{') + len(f'\n "{key}": ')
    depth, j, instr = 0, i, False
    while j < len(text):
        ch = text[j]
        if instr:
            if ch == '\\':
                j += 1
            elif ch == '"':
                instr = False
        elif ch == '"':
            instr = True
        elif ch in '{[':
            depth += 1
        elif ch in '}]':
            depth -= 1
            if depth == 0:
                return i, j + 1
        j += 1
    raise SystemExit('rope の終わりが見つからない')


def cmd_write(a):
    rig, md = load(a.model)
    path = ROOT / "models" / a.model / "rig.json"
    text = path.read_text()
    for gi, g in enumerate(rig["rope"]["ropes"]):
        alpha, thin, rows, cover = fit_opts(a, g)
        rad, pth = {}, {}
        for gj, name, L, A in rope_layers(a.model, rig, md):
            if gj != gi:
                continue
            Mz = measure(L, A, node_ys(rig, g, name), alpha, thin, rows, cover)
            num = lambda v: int(v) if float(v).is_integer() else round(v, 1)
            rad[name] = [[num(round(y, 2)), -1 if h < 0 else num(round(h * 2) / 2)] for y, l, r, c, h in Mz]
            pth[name] = [[num(round(c * 2) / 2), num(round(y, 2))] for y, l, r, c, h in Mz]
        g["radius"], g["path"] = rad, pth
        g["fit"] = {"alpha": alpha, "thin": thin, "rows": rows, "cover": cover}
    s, e = find_block(text, "rope")
    block = json.dumps(rig["rope"], ensure_ascii=False, indent=1).replace("\n", "\n ")
    new = text[:s] + block + text[e:]
    assert json.loads(new) == rig, '書き直した rig.json が、意図した中身と違う'
    old = json.loads(text); old.pop("rope"); chk = json.loads(new); chk.pop("rope")
    assert old == chk, 'rope の外が変わった'
    path.write_text(new)
    print(f'{path} の rope を書き直した(radius・path・fit)')
    return 0


def draw_ropes(im, ox, oy, sc, rig, md, model, title):
    """房の絵(元の位置)と、ひもの円を im に描く。ox, oy = モデルの座標の左上"""
    d = ImageDraw.Draw(im, "RGBA")
    f = ImageFont.truetype(FONT, int(15 * sc)) if os.path.exists(FONT) else None
    T = lambda x, y: ((x - ox) * sc, (y - oy) * sc)
    for gi, name, L, A in rope_layers(model, rig, md):
        g = rig["rope"]["ropes"][gi]
        art = Image.open(ROOT / "models" / model / L["file"]).convert("RGBA").resize((int(L["w"] * sc), int(L["h"] * sc)), Image.LANCZOS)
        x0, y0 = T(L["x"], L["y"])
        im.alpha_composite(art, (int(round(x0)), int(round(y0))))
    d = ImageDraw.Draw(im, "RGBA")
    for gi, name, L, A in rope_layers(model, rig, md):
        g = rig["rope"]["ropes"][gi]
        ys = node_ys(rig, g, name)
        cx, cr = current(rig, g, name, ys)
        fy = g.get("rootFreeY") or [-1e9, -1e9]
        # ひもの太さの縁(節の間はまっすぐ)と、真ん中の線
        ok = [i for i in range(len(ys)) if cr[i] >= 0]
        for sgn in (-1, 1):
            d.line([T(cx[i] + sgn * cr[i], ys[i]) for i in ok], fill=(0, 110, 255, 255), width=max(1, int(1.5 * sc)))
        d.line([T(cx[i], ys[i]) for i in range(len(ys))], fill=(255, 0, 80, 200), width=max(1, int(sc)))
        for i, y in enumerate(ys):
            px, py = T(cx[i], y)
            if cr[i] < 0:
                d.line([px - 5 * sc, py - 5 * sc, px + 5 * sc, py + 5 * sc], fill=(120, 120, 120, 255), width=2); d.line([px - 5 * sc, py + 5 * sc, px + 5 * sc, py - 5 * sc], fill=(120, 120, 120, 255), width=2)
                continue
            # 円: 全部効く節 = 青・弱い所 = 水色・当たらない所(根元)= 灰色
            col = (150, 150, 150, 200) if (i == 0 or y <= fy[0]) else (0, 190, 230, 230) if y < fy[1] else (0, 110, 255, 255)
            r = cr[i] * sc
            d.ellipse([px - r, py - r, px + r, py + r], outline=col, width=max(1, int(sc)))
            d.ellipse([px - 2 * sc, py - 2 * sc, px + 2 * sc, py + 2 * sc], fill=(255, 0, 80, 255))
    if f:
        d.text((8 * sc, 6 * sc), title, fill=(0, 0, 0, 255), font=f)


def cmd_sheet(a):
    rigA, mdA = load(a.model)
    rigB, mdB = load(a.model, a.before) if a.before else (None, None)
    Ls = rope_layers(a.model, rigA, mdA)
    x0 = min(L["x"] for _, _, L, _ in Ls) - 50; x1 = max(L["x"] + L["w"] for _, _, L, _ in Ls) + 50
    y0 = min(L["y"] for _, _, L, _ in Ls) - 40; y1 = max(L["y"] + L["h"] for _, _, L, _ in Ls) + 20
    sc = a.scale
    W, H = int((x1 - x0) * sc), int((y1 - y0) * sc)
    panels = ([(rigB, mdB, f'前({a.before})')] if rigB else []) + [(rigA, mdA, '後(今の rig.json)')]
    out = Image.new("RGBA", (W * len(panels) + 10 * (len(panels) - 1), H + int(78 * sc)), (255, 255, 255, 255))
    for k, (rig, md, title) in enumerate(panels):
        im = Image.new("RGBA", (W, H), (246, 246, 246, 255))
        g = rig["rope"]["ropes"][0]
        spec = g.get("radius")
        note = f'ひも = どの節も幅 {2 * spec}px' if isinstance(spec, (int, float)) else 'ひも = 節ごとに房の絵の幅'
        draw_ropes(im, x0, y0, sc, rig, md, a.model, f'{a.model} {title}  {note}')
        out.paste(im, (k * (W + 10), 0))
    d = ImageDraw.Draw(out)
    if os.path.exists(FONT):
        f = ImageFont.truetype(FONT, int(14 * sc))
        d.text((8 * sc, H + 6 * sc), '青い線 = ひもの太さの縁 / 円 = 節(青 = 全部当たる・水色 = 当たりが弱い所・灰色 = 当たらない所 = 頭に付いている髪)', fill=(0, 0, 0), font=f)
        d.text((8 * sc, H + 28 * sc), '赤 = 真ん中の線 / × = 絵が無い節(当たらない)', fill=(0, 0, 0), font=f)
        d.text((8 * sc, H + 50 * sc), '房の絵は、ばねで揺れていない元の位置。円の半径 = 手・前腕の円の半径に足す「ひもの太さ」', fill=(0, 0, 0), font=f)
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    out.convert("RGB").save(a.out)
    print(a.out)
    return 0


# ---- sway: 揺れて曲がった房でも、節が絵の真ん中に乗っているか ----
# 節 i の元の場所 (px, py) と、その高さの絵の左右の端 (l, py)・(r, py) を、レイヤーと同じ計算(_deformPoint + 揺れ _swing + ひものずれ _ropeAt)で動かす。
# 返す値 = ひもごとに 節ごとの [節の x, 節の y, 左の端の x, y, 右の端の x, y, ひもが置いた節の x(自由な場所 + ずれ), y, 太さ]
SWAY_JS = """(()=>{const p=window.__kfq[%s],E=%s,S=p._frameState(),out={},t=[0,0];
for(const e of p._ropes.list){const rp=e.s.rope,R=rp.R,c=e.L.cfg,sp=e.s,live=R.live&&!p._ropeStale(sp),F=new Float64Array(rp.F0.length);p._ropeFree(e,S,F);
const fl=p.rig.fluff&&p.rig.fluff[e.L.name]&&p._fluff;
const at=(x,y)=>{p._deformPoint(x,y,c,S,t);let X=t[0]+p._swing(sp,y),Y=t[1];if(live){const d=p._ropeAt(rp,sp.cfg,y);X+=d[0];Y+=d[1]}if(fl){const d=p._fluffAt(e.L.name,x,y,[0,0]);X+=d[0];Y+=d[1]}return [X,Y]};
const rad=R.rad&&R.rad.length?R.rad:null;p.ropeHit();
out[e.name]=E[e.name].map(([l,r],i)=>{const y=rp.py[i],a=at(rp.px[i],y),b=l==null?[null,null]:at(l,y),d=r==null?[null,null]:at(r,y);
return [a[0],a[1],b[0],b[1],d[0],d[1],F[2*i]+(live?R.dx[i]:0),F[2*i+1]+(live?R.dy[i]:0),rad?rad[i]:rp.opt.radius]})}
return out})()"""


async def cmd_sway_async(a):
    import kf_cdp
    from kf_cdp import Page
    kf_cdp.MODEL = f'models/{a.model}/'
    rig, md = load(a.model)
    ends = {}
    for gi, name, L, A in rope_layers(a.model, rig, md):
        g = rig["rope"]["ropes"][gi]
        alpha, thin, rows, cover = fit_opts(a, g)
        ends[name] = [[l, r] for y, l, r, c, h in measure(L, A, node_ys(rig, g, name), alpha, thin, rows, cover)]
    KEY = 'ropefit'
    P = f'window.__kfq[{json.dumps(KEY)}]'
    # 場面: 名前 → その姿にする JS(1/30 秒刻みで進める)
    step = lambda n: f"for(let i=0;i<{n};i++)p.update(1/30);"
    scenes = [
        ('止めた姿', ""),
        ('右を向く途中(髪が揺れている)', "p.auto=true;p._hum=null;p.releaseAll();p.lookAt(1,0);" + step(9)),
        ('右を向いて落ち着いた後', "p.auto=true;p._hum=null;p.releaseAll();p.lookAt(1,0);" + step(150)),
        ('左を向く途中(髪が揺れている)', "p.auto=true;p._hum=null;p.releaseAll();p.lookAt(-1,0);" + step(9)),
        ('左を向いて落ち着いた後', "p.auto=true;p._hum=null;p.releaseAll();p.lookAt(-1,0);" + step(150)),
        ('右から左へ振り返る途中', "p.auto=true;p._hum=null;p.releaseAll();p.lookAt(1,0);" + step(60) + "p.lookAt(-1,-0.6);" + step(10)),
        ('手で押された所(あくび・右手)', "p.auto=true;p._hum=null;p.releaseAll();p.lookAt(null);" + step(30) + "p.playAct('yawn','r');" + step(a.frames)),
        ('手で押された所(目をこする・左手)', "p.auto=true;p._hum=null;p.releaseAll();p.lookAt(null);" + step(30) + "p.playAct('rubEye','l');" + step(a.frames)),
        ('左を向いて手で押された所(照れ隠し・左手)', "p.auto=true;p._hum=null;p.releaseAll();p.lookAt(-1,0);" + step(60) + "p.playAct('shy','l');" + step(a.frames)),
    ]
    bad, shots = 0, []
    async with Page() as pg:
        await pg.puppet(KEY, None, seed=11)
        print(f'{a.model}: 節(真ん中の線の上の点)と、その高さの絵の左右の端を、レイヤーと同じ計算で動かして比べる。'
              f'ずれ = 節の x −(動いた左の端 + 右の端)÷ 2・幅の比 = 動いた後の絵の幅 ÷ (今の太さ × 2)(1 より大きい = 絵が ひもより太い)・ひもとの差 = ひもの物理が置いた節 と 絵の同じ点 の差\n')
        print('| 場面 | ひも | 節が元の場所から動いた量 最大 px | 真ん中からのずれ 最大 px | 幅の比 最小〜最大 | ひもとの差 最大 px | 押されている |\n|---|---|---|---|---|---|---|')
        cx0 = {}
        for gi, name, L, A in rope_layers(a.model, rig, md):
            cx0[name] = current(rig, rig["rope"]["ropes"][gi], name, node_ys(rig, rig["rope"]["ropes"][gi], name))[0]
        for title, js in scenes:
            await pg.pose(KEY, {})
            await pg.ev(f"(()=>{{const p={P};const h=p.rig.auto.human||{{}},A=h.acts||{{}};p.rig.auto.human={{...h,on:true,pose:{{...(h.pose||{{}}),hold:[1e9,1e9]}},gaze:{{...(h.gaze||{{}}),camHold:[1e9,1e9]}},acts:{{...A,every:[1e9,1e9]}}}};{js}return 1}})()")
            r = await pg.ev(SWAY_JS % (json.dumps(KEY), json.dumps(ends)))
            for name, rowsN in r.items():
                off = ratio_lo = ratio_hi = gap = None
                offbad = False
                swing = max(abs(nx - ends_x) for (nx, *_), ends_x in zip(rowsN, cx0[name]))
                detail = []
                for i, (nx, ny, lx, ly, rx, ry, qx, qy, rad) in enumerate(rowsN):
                    if i == 0 or lx is None or rad is None or rad < 0:
                        continue
                    o = abs(nx - (lx + rx) / 2); w = ((rx - lx) ** 2 + (ry - ly) ** 2) ** 0.5 / (2 * rad); gq = ((nx - qx) ** 2 + (ny - qy) ** 2) ** 0.5
                    off = max(off or 0, o); gap = max(gap or 0, gq)
                    offbad = offbad or o > max(a.tol, 0.1 * rad)
                    ratio_lo = w if ratio_lo is None else min(ratio_lo, w); ratio_hi = w if ratio_hi is None else max(ratio_hi, w)
                    detail.append(f'{i}:{w:.2f}')
                live = await pg.ev(f"{P}._ropes.list.find(e=>e.name==={json.dumps(name)}).s.rope.R.live")
                flag = offbad or gap > 0.01 or ratio_hi > 1.02
                bad += 1 if flag else 0
                print(f'| {title} | {name} | {swing:.0f} | {off:.2f} | {ratio_lo:.2f}〜{ratio_hi:.2f} | {gap:.3f} | {"はい" if live else "いいえ"} |' + (' ◀' if flag else ''))
                if a.verbose:
                    print('    節ごとの幅の比: ' + ' '.join(detail))
            if a.out:
                im = (await pg.shot(KEY, scale=1.0)).convert("RGBA")
                d = ImageDraw.Draw(im, "RGBA")
                for name, rowsN in r.items():
                    for i, (nx, ny, lx, ly, rx, ry, qx, qy, rad) in enumerate(rowsN):
                        if rad is None or rad < 0:
                            continue
                        d.ellipse([qx - rad, qy - rad, qx + rad, qy + rad], outline=(0, 110, 255, 255), width=1)
                        d.ellipse([qx - 2, qy - 2, qx + 2, qy + 2], fill=(255, 0, 80, 255))
                if os.path.exists(FONT):
                    d.text((8, 6), f'{a.model} {title}', fill=(0, 0, 0, 255), font=ImageFont.truetype(FONT, 18))
                shots.append(im.crop((180, 150, 780, 960)))
    if a.out and shots:
        W = sum(s.width for s in shots) + 6 * (len(shots) - 1)
        sheet = Image.new("RGB", (W, shots[0].height), (255, 255, 255))
        x = 0
        for s in shots:
            sheet.paste(s.convert("RGB"), (x, 0)); x += s.width + 6
        Path(a.out).parent.mkdir(parents=True, exist_ok=True)
        sheet.save(a.out)
        print(a.out)
    print(f'\n外れ(真ん中からのずれが {a.tol}px と 太さの 1 割 の大きい方を超えた・ひもの節と絵の同じ点が 0.01px より違う・今の姿の絵の幅が ひもの太さの 1.02 倍より広い): {bad} 個')
    return 1 if bad else 0


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('cmd', choices=['measure', 'write', 'check', 'sheet', 'sway'])
    ap.add_argument('--model', default=os.environ.get("AI_RIG_MODEL") or "ai6")
    ap.add_argument('--alpha', type=int, default=None, help='不透明とみなすアルファ(0〜255。省くと rope の fit の値、無ければ 128)')
    ap.add_argument('--thin', type=int, default=None, help='この px より細いラン(房から離れた細い毛)は捨てる(省くと fit の値、無ければ 0)')
    ap.add_argument('--rows', type=int, default=None, help='節の高さの上下 何行の中央値にするか(省くと fit の値、無ければ 3)')
    ap.add_argument('--no-cover', dest='cover', action='store_const', const=False, default=None, help='太さを、節の間の絵まで広げない(節の高さの幅だけ)')
    ap.add_argument('--tol', type=float, default=1.5, help='check・sway: 絵と違ってよい px')
    ap.add_argument('--before', help='sheet: 左に並べる版')
    ap.add_argument('--scale', type=float, default=1.0)
    ap.add_argument('--frames', type=int, default=45, help='sway: 仕草を出してから何コマ進めた所を見るか')
    ap.add_argument('--verbose', action='store_true', help='sway: 節ごとの幅の比も出す')
    ap.add_argument('--out')
    a = ap.parse_args()
    if a.cmd == 'sway':
        import asyncio
        sys.exit(asyncio.run(cmd_sway_async(a)))
    if a.cmd == 'sheet' and not a.out:
        sys.exit('--out が要る')
    sys.exit({'measure': cmd_measure, 'write': cmd_write, 'sheet': cmd_sheet}[a.cmd](a) if a.cmd != 'check' else cmd_measure(a, True))
