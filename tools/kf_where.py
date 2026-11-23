#!/usr/bin/env python3
"""画面のある 1 点を指して、「絵のせいか、デフォーマのせいか」を切り分ける道具(じゅん「この縁の段は絵? 動かし方?」)。

指す物: キャラの画面の座標 X,Y(960×960 の px)と、その時の姿 pose(省くと正面)。答える事:
  1. その点に描かれている層     上から順に、層の名前・その点での不透明度・色(層を 1 枚ずつ映して拾う。見えている画面は触らない)
  2. 止まった正面でも同じ物があるか   各層の「元の絵の座標」を逆算(その姿の行き先を Newton 法で戻す)し、正面でのその場所の切り抜きと、指定の姿の切り抜きを並べる。
                               縁の位置を行ごと(縦に近い縁)か列ごと(横に近い縁)に拾い、段(隣の行との差が、まわりの傾きから外れる量)の大きさを正面と姿で比べる。
                               正面にも同じ段 = 「絵」/ 正面に無く姿で出る = 「動かし方」
  3. その層を動かしている物      親のデフォーマの鎖・元の絵の点が各デフォーマの箱の中か外か(外なら何 px)・層の設定(spring・glue・head の坂・tiltDrop・turnSquash・lid・lashHairs・fluff など)
  4. パラメータごとの動き        元の絵の点の近く(同じ層の、縦に 6px おき 20 点)が、angleX・angleY・angleZ・bodyX・bodyY を 0 → 1 にした時に動く px。隣の行と 2px 以上違う所に ◀ を付ける
撮るのは画面に出さないパペット(key は where で始める。kf_cdp.py)。揺れもの(ばね)の分は入らない(止めた形で見る)。

使い方(~/dev/tools/ai_rig で):
  AI_RIG_MODEL=ai6 uv run -q --with websockets --with pillow --with numpy --with scipy python tools/kf_where.py --at 440,360 --pose '{"angleX":1,"angleZ":1}' [--rev <git の版>] [--out フォルダ]
  --layer 名前    詳しく見る層をこれだけにする(その点に描かれていなくてもよい)
  --max N         詳しく見る層の数(上から。既定 5。その点に描かれている層と、8px 以内に縁がある層)
  --rev 版        その版の puppet.js / rig / 絵で見る(省くか work = 作業ツリー)
"""
import argparse, asyncio, io, json, subprocess, sys, base64
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).parent))
import kf_cdp
import kf_model
from kf_cdp import Page

ROOT = kf_cdp.ROOT
MODEL = kf_model.DIR
KEY = "where"
HALF = 24              # 切り抜きの半分の幅(px)。48×48
NEAR = 8               # 「近く」とみなす半径(px)。指した点が縁の少し外でも、その層を拾う
STEP_MIN = 0.5         # この px 以上の段があれば「段あり」
PARAMS = ["angleX", "angleY", "angleZ", "bodyX", "bodyY"]
JUMP = 2.0
EFFECT = ["spring", "springMix", "glue", "head", "headEase", "headAxis", "tiltDrop", "turnSquash", "lid", "hangY", "hangX", "hangClampX", "shiftPx", "edgeMin", "depth", "puff", "eye", "iris", "mouth", "patch", "viseme", "mouthPart", "arm", "deformer", "maskBy", "irisPart"]
font = lambda n: ImageFont.truetype("/System/Library/Fonts/ヒラギノ角ゴシック W6.ttc", n)

Q = f"window.__kfq[{json.dumps(KEY)}]"


# ---------- ブラウザの中で動かす小さな JS ----------
def js_scan(x, y):
    """全部の層を 1 枚ずつ映して、点 (x, y) とそのまわり NEAR px の不透明度・点の色を拾う。描く順も返す"""
    return f"""(()=>{{const p={Q},r={NEAR},n=2*r+1,x={x},y={y};
const cv=document.createElement('canvas');cv.width=cv.height=n;const cx=cv.getContext('2d',{{willReadFrequently:true}});
const save=p.layers.map(L=>L.meta.opacity),cc=p.clearColor;p.clearColor=[0,0,0,0];
p.render();const order=(p.kf?p.kf.sorted:p.order).filter(d=>!d.under).map(d=>d.L.name);
const out=[];
try{{p.layers.forEach((T,ti)=>{{
  if(!T.meta.visible&&!T.cfg.patch)return;
  p.layers.forEach((L,i)=>{{L.meta.opacity=i===ti?save[i]:0}});
  p.render();cx.clearRect(0,0,n,n);cx.drawImage(p.canvas,x-r,y-r,n,n,0,0,n,n);
  const d=cx.getImageData(0,0,n,n).data;let mx=0,ds=99;for(let j=0;j<n;j++)for(let i=0;i<n;i++){{const a=d[(j*n+i)*4+3];mx=Math.max(mx,a);if(a>=128)ds=Math.min(ds,Math.hypot(i-r,j-r))}}
  const c=(r*n+r)*4;if(mx>0)out.push({{name:T.name,a:d[c+3]/255,rgb:[d[c],d[c+1],d[c+2]],near:mx/255,dist:ds}});
}})}}finally{{p.layers.forEach((L,i)=>{{L.meta.opacity=save[i]}});p.clearColor=cc}}
return {{order,hits:out}}}})()"""


def js_crop(cx, cy, only):
    """点 (cx, cy) を中心にした 2·HALF 四方の切り抜き(透明な地)。only = 層の名前(その 1 枚だけ)か null(全部重ねる)"""
    return f"""(()=>{{const p={Q},h={HALF},only={json.dumps(only)};
const cv=document.createElement('canvas');cv.width=cv.height=2*h;const cx=cv.getContext('2d');
const save=p.layers.map(L=>L.meta.opacity),cc=p.clearColor;p.clearColor=[0,0,0,0];
try{{if(only)p.layers.forEach((L,i)=>{{L.meta.opacity=L.name===only?save[i]:0}});
p.render();cx.drawImage(p.canvas,{cx}-h,{cy}-h,2*h,2*h,0,0,2*h,2*h);
}}finally{{p.layers.forEach((L,i)=>{{L.meta.opacity=save[i]}});p.clearColor=cc}}
return cv.toDataURL('image/png')}})()"""


def js_info(name, y):
    """層の鎖・設定・meta。y = 元の絵の点の高さ(head の坂の重みを出す)"""
    return f"""(()=>{{const p={Q},L=p.byName[{json.dumps(name)}];if(!L)return null;const c=L.cfg;
const chain=(d)=>{{const a=[];while(d){{a.push([d.name,d.type,d.x0??null,d.y0??null,d.w??null,d.h??null,d.pivot??null]);d=d.parent}}return a}};
const cfg={{}};for(const k in c){{if(k[0]==='_')continue;const v=c[k];if(v==null||v===false)continue;cfg[k]=typeof v==='object'?JSON.stringify(v).slice(0,110):v}}
return {{meta:{{x:L.meta.x,y:L.meta.y,w:L.meta.w,h:L.meta.h,file:L.meta.file,visible:L.meta.visible,opacity:L.meta.opacity??1}},cfg,
 kf:chain(c._kf||c._tree),glue:c._glue?chain(c._glue):null,hw:p._headWeight(c,{y}),
 fluff:!!(p.rig.fluff&&p.rig.fluff[L.name]),lash:!!(c.lid==='upper'&&p.rig.eyes?.lashHairs?.on),
 spr:Object.entries(p.rig.springs||{{}}).filter(([n,s])=>s.layer===L.name||(s.layers||[]).includes(L.name)).map(([n])=>n)}}}})()"""


# ---------- 絵と計算 ----------
def decode(url):
    return Image.open(io.BytesIO(base64.b64decode(url.split(",", 1)[1]))).convert("RGBA")


def git_bytes(rev, path):
    r = subprocess.run(["git", "-C", str(ROOT), "show", f"{rev}:{path}"], capture_output=True)
    return r.stdout if r.returncode == 0 else None


def art_alpha(rev, meta, u, v):
    """元の絵の (u, v) の不透明度(0〜1)。絵が無ければ None"""
    rel = "models/" + MODEL.name + "/" + meta["file"]
    b = git_bytes(rev, rel) if rev else None
    try:
        im = Image.open(io.BytesIO(b)) if b else Image.open(ROOT / rel)
    except Exception:
        return None
    a = np.asarray(im.convert("RGBA"))[:, :, 3] / 255.0
    H, W = a.shape
    px, py = (u - meta["x"]) / meta["w"] * W - 0.5, (v - meta["y"]) / meta["h"] * H - 0.5
    x0, y0 = int(np.floor(px)), int(np.floor(py)); fx, fy = px - x0, py - y0
    g = lambda i, j: a[min(max(j, 0), H - 1), min(max(i, 0), W - 1)] if 0 <= i + 0 < W and 0 <= j < H else 0.0
    return float((g(x0, y0) * (1 - fx) + g(x0 + 1, y0) * fx) * (1 - fy) + (g(x0, y0 + 1) * (1 - fx) + g(x0 + 1, y0 + 1) * fx) * fy)


async def solve(pg, layer, X, Y, vals):
    """層の元の絵の座標 (u, v) で、その値の時に (X, Y) へ描かれる点を探す(Newton 法)。返り: u, v, 残りの距離"""
    u, v, h = float(X), float(Y), 1.0
    err = np.array([9e9, 9e9])
    for _ in range(12):
        P = await pg.points(KEY, [[layer, u, v], [layer, u + h, v], [layer, u, v + h]], vals)
        f = np.array(P[0]); err = np.array([X, Y]) - f
        if np.hypot(*err) < 0.02:
            break
        J = np.array([[P[1][0] - f[0], P[2][0] - f[0]], [P[1][1] - f[1], P[2][1] - f[1]]]) / h
        try:
            d = np.linalg.solve(J, err)
        except np.linalg.LinAlgError:
            break
        d = np.clip(d, -25, 25); u += d[0]; v += d[1]
    return u, v, float(np.hypot(*err))


def edge_curve(a):
    """a = 不透明度 (行 × 列, 0〜1)。各行で、真ん中にいちばん近い 0.5 の交わりの x(小数)。無い行は nan"""
    H, W = a.shape; c = W / 2 - 0.5; out = np.full(H, np.nan)
    for j in range(H):
        r = a[j]; best = None
        for i in range(W - 1):
            if (r[i] - 0.5) * (r[i + 1] - 0.5) < 0 or (r[i] == 0.5 and r[i + 1] != 0.5):
                t = (0.5 - r[i]) / (r[i + 1] - r[i]) if r[i + 1] != r[i] else 0
                xx = i + t
                if best is None or abs(xx - c) < abs(best - c):
                    best = xx
        if best is not None and abs(best - c) <= 14:
            out[j] = best
    return out


def step_of(a):
    """切り抜き(不透明度)の、縁の段の大きさ(px)。返り: (段, その位置(行か列)、向き, 縁の曲線)。縦に近い縁は行ごと、横に近い縁は列ごとに拾う"""
    best = None
    for tr in (False, True):
        e = edge_curve(a.T if tr else a)
        ok = ~np.isnan(e)
        if ok.sum() < 12:
            continue
        d = np.diff(e); good = ~np.isnan(d)
        slope = np.nanmean(np.abs(d)) if good.any() else 9
        if best is None or slope < best[0]:
            best = (slope, tr, e)
    if best is None:
        return None
    _, tr, e = best
    d = np.diff(e); n = len(e); s, at = 0.0, -1
    for i in range(3, n - 6):                                    # 切り抜きの端の 3 行は、窓の影響が出るので見ない
        if np.isnan(e[i]) or np.isnan(e[i + 3]):
            continue
        w = d[max(0, i - 6):i + 9]; w = w[~np.isnan(w)]
        if len(w) < 6:
            continue
        o = abs(e[i + 3] - e[i] - 3 * np.median(w))              # 3 行ぶんの縁の動きが、まわりの傾きから外れる量(1px の段は、行をまたぐと 0.6〜1 になる)
        if o > s:
            s, at = o, i
    return s, at, ("列" if tr else "行"), e


def verdict(sp, sf):
    if sp is None or sf is None:
        return "縁が近くに無い(判定なし)"
    p, f = sp[0], sf[0]
    if p < STEP_MIN and f < STEP_MIN:
        return "段なし"
    if f >= STEP_MIN and p >= STEP_MIN:
        return "絵(正面にもある)" + ("。姿で大きくなっている(動かし方も足している)" if p > f * 1.5 + 0.3 else "")
    if p >= STEP_MIN:
        return "動かし方(正面には無く、姿で出る)"
    return "正面にだけ段(姿では出ていない)"


def out_of_box(d, u, v):
    if d[1] != "warp" or d[2] is None:
        return "回転(箱なし)" if d[1] == "rotation" else "—"
    ox = max(0, d[2] - u, u - (d[2] + d[4])); oy = max(0, d[3] - v, v - (d[3] + d[5]))
    return "箱の中" if ox == 0 and oy == 0 else f"箱の外(横 {ox:.0f}px・縦 {oy:.0f}px)"


def chain_text(ch, u, v):
    return " → ".join(f"{d[0]}({'ワープ' if d[1] == 'warp' else '回転'}: {out_of_box(d, u, v)})" for d in ch)


def tile(img, edge, tr, mark, scale=6):
    """切り抜きを市松の上に拡大して、拾った縁(赤い点)と真ん中(青い十字)を描く"""
    n = img.size[0]; bg = Image.new("RGBA", img.size, (255, 255, 255, 255)); d = ImageDraw.Draw(bg)
    for j in range(0, n, 4):
        for i in range(0, n, 4):
            if (i // 4 + j // 4) % 2: d.rectangle([i, j, i + 3, j + 3], fill=(225, 225, 225, 255))
    big = Image.alpha_composite(bg, img).resize((n * scale, n * scale), Image.NEAREST); d = ImageDraw.Draw(big)
    if edge is not None:
        for j, x in enumerate(edge):
            if np.isnan(x): continue
            px, py = ((j + 0.5) * scale, (x + 0.5) * scale) if tr else ((x + 0.5) * scale, (j + 0.5) * scale)
            d.ellipse([px - 2, py - 2, px + 2, py + 2], fill=(230, 30, 30, 255))
    c = n * scale // 2
    d.line([c - 8, c, c + 8, c], fill=(40, 80, 255, 255), width=1); d.line([c, c - 8, c, c + 8], fill=(40, 80, 255, 255), width=1)
    if mark is not None and mark[0] >= 0:
        j = mark[0]; y0 = (j + 1.0) * scale
        d.line([0, y0, 14, y0], fill=(255, 140, 0, 255), width=3) if mark[1] == "行" else d.line([y0, 0, y0, 14], fill=(255, 140, 0, 255), width=3)
    return big.convert("RGB")


# ---------- 本体 ----------
async def main(a):
    X, Y = (float(s) for s in a.at.split(","))
    P = json.loads(a.pose) if a.pose else {}
    rev = None if a.rev in (None, "work") else a.rev
    out = Path(a.out) if a.out else ROOT / "docs" / "qa" / "where" / f"{MODEL.name}_{rev or 'work'}_{int(X)}_{int(Y)}"
    out.mkdir(parents=True, exist_ok=True)
    L_ = []
    pr = lambda s="": L_.append(s)
    async with Page() as pg:
        await pg.puppet(KEY, rev)
        await pg.pose(KEY, P)
        sc = await pg.ev(js_scan(int(round(X)), int(round(Y))))
        order = sc["order"]; pos = {n: i for i, n in enumerate(order)}
        hits = sorted(sc["hits"], key=lambda h: -pos.get(h["name"], -1))          # 上から
        pr(f"# 絵か、デフォーマか: {MODEL.name} の ({X:g}, {Y:g})")
        pr(f"\n- 版: {rev or '作業ツリー'}\n- 姿: {json.dumps(P, ensure_ascii=False) if P else '正面(全部 0)'}\n")
        pr("## 1. その点に描かれている層(上から。不透明度 = 層を 1 枚だけ映した時のその点。縁まで = いちばん近い濃い所(不透明度 0.5 以上)までの px。まわり " + str(NEAR) + "px まで見る)\n")
        pr("| # | 層 | 不透明度 | 色 | 縁まで px |\n|---|---|---|---|---|")
        for i, h in enumerate(hits):
            pr(f"| {i + 1} | {h['name']} | {h['a']:.2f} | #{h['rgb'][0]:02x}{h['rgb'][1]:02x}{h['rgb'][2]:02x} | {'—' if h['dist'] > 90 else f"{h['dist']:.1f}"} |")
        if not hits:
            pr("| — | (何も描かれていない) | | | |")
        if a.layer:
            sel = [a.layer]
        else:
            sel = [h["name"] for h in hits if h["a"] >= 0.05 or h["dist"] <= NEAR][:a.max]
        if not sel:
            print("\n".join(L_)); (out / "report.md").write_text("\n".join(L_)); return 1

        res = {}
        for n in sel:
            info = await pg.ev(js_info(n, Y))
            if info is None:
                pr(f"\n(層 {n} は無い)"); continue
            u, v, resid = await solve(pg, n, X, Y, P)
            info = await pg.ev(js_info(n, v))
            res[n] = dict(info=info, u=u, v=v, resid=resid)
        # 切り抜き(指定の姿)
        pose_img = {}
        for n in res:
            pose_img[n] = decode(await pg.ev(js_crop(int(round(X)), int(round(Y)), n)))
        comp_pose = decode(await pg.ev(js_crop(int(round(X)), int(round(Y)), None)))
        # 正面
        await pg.pose(KEY, {})
        front_img, q0s = {}, {}
        for n, r in res.items():
            q = (await pg.points(KEY, [[n, r["u"], r["v"]]], {}))[0]; q0s[n] = q
            front_img[n] = decode(await pg.ev(js_crop(int(round(q[0])), int(round(q[1])), n)))
        first = next(iter(res))
        comp_front = decode(await pg.ev(js_crop(int(round(q0s[first][0])), int(round(q0s[first][1])), None)))
        # 4. パラメータごとの動き
        tab = {}
        for n, r in res.items():
            pts = [[n, r["u"], r["v"] + 6 * (k - 10)] for k in range(20)]
            base = await pg.points(KEY, pts, {})
            cols = {}
            for p_ in PARAMS:
                m = await pg.points(KEY, pts, {p_: 1})
                cols[p_] = [(m[k][0] - base[k][0], m[k][1] - base[k][1]) for k in range(20)]
            tab[n] = (pts, cols)

    # ---- 2. 正面でも同じ物があるか
    pr("\n## 2. 止まった正面でも同じ物があるか\n")
    pr("元の絵の座標 = その姿でこの点に描かれる、層の絵の点(逆算)。正面の行き先 = その点が正面で描かれる場所。段 = 縁の位置が、隣の行(列)との差でまわりの傾きから外れる量(px)。\n")
    pr(f"| 層 | 元の絵の座標 | 逆算の残り px | 元の絵の不透明度 / 描かれた不透明度 | 正面の行き先 | 段(姿) | 段(正面) | 判定 |\n|---|---|---|---|---|---|---|---|")
    tiles, steps = [], {}
    hitmap = {h["name"]: h for h in hits}
    for n, r in res.items():
        a_img = np.asarray(pose_img[n])[:, :, 3] / 255.0; f_img = np.asarray(front_img[n])[:, :, 3] / 255.0
        sp, sf = step_of(a_img), step_of(f_img)
        steps[n] = (sp, sf)
        aa = art_alpha(rev, r["info"]["meta"], r["u"], r["v"])
        drawn = hitmap.get(n, {}).get("a", 0.0)
        fmt = lambda s: "縁なし" if s is None else f"{s[0]:.2f}({s[2]} {s[1]})"
        q = q0s[n]
        warn = " ⚠ 食い違い" if aa is not None and abs(aa - drawn) > 0.35 else ""
        pr(f"| {n} | ({r['u']:.1f}, {r['v']:.1f}) | {r['resid']:.2f} | {'—' if aa is None else f'{aa:.2f}'} / {drawn:.2f}{warn} | ({q[0]:.1f}, {q[1]:.1f}) | {fmt(sp)} | {fmt(sf)} | {verdict(sp, sf)} |")
        tiles.append((n, f_img, a_img, sp, sf))
    # 絵
    S = 6; tw = 2 * HALF * S; pad = 8; head = 34
    W = pad + 2 * (tw + pad) ; Hh = head + (len(tiles) + 1) * (tw + pad + head)
    sheet = Image.new("RGB", (max(W, 560), Hh), (245, 245, 245)); d = ImageDraw.Draw(sheet)
    d.text((pad, 6), f"{MODEL.name} ({X:g},{Y:g}) 左 = 正面 / 右 = 指定の姿  赤 = 縁・橙 = 段の位置", fill=(0, 0, 0), font=font(15))
    y = head
    for label, fi, pi, sp, sf in [("全部重ねた所", comp_front, comp_pose, None, None)] + [(n, front_img[n], pose_img[n], steps[n][1], steps[n][0]) for n in res]:
        d.text((pad, y - 22), label, fill=(0, 0, 0), font=font(15));
        for k, (img, s) in enumerate([(fi, sf), (pi, sp)]):
            if label == "全部重ねた所" or s is None:
                t = tile(img, None, False, None, S)
            else:
                t = tile(img, s[3], s[2] == "列", (s[1], s[2]), S)
            sheet.paste(t, (pad + k * (tw + pad), y))
        y += tw + pad + head
    sheet.save(out / "where.png")
    pr(f"\n切り抜きの絵: {out / 'where.png'}(層ごとに 左 = 正面・右 = 指定の姿)")

    # ---- 3. その層を動かしている物
    pr("\n## 3. その層を動かしている物\n")
    for n, r in res.items():
        i = r["info"]; u, v = r["u"], r["v"]
        pr(f"### {n}(元の絵の座標 ({u:.1f}, {v:.1f}))")
        pr(f"- 鎖(自分 → 親 → …。箱 = 元の絵の点が親の格子の箱の中か外か): {chain_text(i['kf'], u, v) if i['kf'] else '木に入っていない(旧来の動かし方)'}")
        if i["glue"]:
            pr(f"- グルーの鎖(頭について行く割合が 1 未満の所をつなぐ体の側): {chain_text(i['glue'], u, v)}")
        cfg = i["cfg"]; eff = [f"{k} = {cfg[k]}" for k in EFFECT if k in cfg]
        extra = []
        if i["fluff"]: extra.append("fluff(rig.fluff に設定あり)")
        if i["lash"]: extra.append("lashHairs(上まつげに、まつげの毛の動き)")
        if i["spr"]: extra.append("springs: " + "・".join(i["spr"]))
        if "head" in cfg: extra.append(f"head の坂の重み(この高さ {v:.0f})= {i['hw']:.2f}")
        rest = [f"{k} = {cfg[k]}" for k in cfg if k not in EFFECT and k != "role"]
        pr(f"- 役: {cfg.get('role', '—')}")
        pr("- 効いている設定: " + ("、".join(eff + extra) if eff or extra else "なし"))
        if rest: pr("- そのほかの設定: " + "、".join(rest))
        pr("")

    # ---- 4. パラメータごとの動き
    pr("## 4. パラメータごとの動き(各パラメータを 0 → 1 にした時の、層の元の絵の点の動き px = 横 / 縦。同じ層の縦 6px おき 20 点。◀ = 隣の行と 2px 以上違う)\n")
    for n, r in res.items():
        pts, cols = tab[n]
        pr(f"### {n}(元の絵の x = {r['u']:.1f}、真ん中の行 = {r['v']:.1f})\n")
        pr("| 元の絵の y | " + " | ".join(PARAMS) + " | 急な変わり |\n|---|" + "---|" * len(PARAMS) + "---|")
        for k in range(20):
            cells, bad = [], []
            for p_ in PARAMS:
                dx, dy = cols[p_][k]; cells.append(f"{dx:+.1f} / {dy:+.1f}")
                if k and (abs(dx - cols[p_][k - 1][0]) >= JUMP or abs(dy - cols[p_][k - 1][1]) >= JUMP):
                    bad.append(p_)
            pr(f"| {pts[k][2]:.0f}{' ←指した行' if k == 10 else ''} | " + " | ".join(cells) + f" | {'◀ ' + '・'.join(bad) if bad else ''} |")
        pr("")
    text = "\n".join(L_)
    (out / "report.md").write_text(text)
    print(text)
    return 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="画面の 1 点が、絵のせいか・デフォーマのせいかを切り分ける")
    ap.add_argument("--at", required=True, help="X,Y(キャラの画面の座標。960×960 の px)")
    ap.add_argument("--pose", help='姿 JSON。例 \'{"angleX":1,"angleZ":1}\'(省くと正面)')
    ap.add_argument("--rev", help="git の版(省く / work = 作業ツリー)")
    ap.add_argument("--out", help="書き出すフォルダ(既定 docs/qa/where/<キャラ>_<版>_<X>_<Y>)")
    ap.add_argument("--layer", help="詳しく見る層をこの 1 枚にする")
    ap.add_argument("--max", type=int, default=5, help="詳しく見る層の数(上から)")
    sys.exit(kf_cdp.run(main(ap.parse_args())))
