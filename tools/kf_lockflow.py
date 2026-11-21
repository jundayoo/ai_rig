"""横の房(もみあげ)の「見えている動き」を測る(F30。じゅん「まだ逆やで」「毛先の方がね」)。

目印数点(房の内の縁)でなく、房の絵の画素全体(外の縁・中の筋・内の縁 × 目の高さ 〜 毛先)が、首を横に振った時に画面の上でどちらへ何 px 動くかを測る。
頭の動き(顔の真ん中・目の高さ)と同じ向きなら +、逆なら −。

  R="uv run -q --with websockets --with pillow --with numpy --with scipy python"
  $R tools/kf_lockflow.py check [--before <版>] [--rev <版>] [--all]   # 房の画素を全部(3px おき)パペットの式で写して測る。向いている側の房に逆の所があれば終了コード 1
  $R tools/kf_lockflow.py refs  [--rev <版>]                            # 見本(正面 → 右・右上・右下)とあいの絵を、同じ物差し(絵の小さな窓の照合)で読む
  $R tools/kf_lockflow.py sheet --before <版> --out 絵.png              # 向いている側の房のアップ(前 / 後)。--video 動画.mp4 = 左右に振る(左 = 前・右 = 後)

測り方(check):
- 房 = 前髪の絵(front hair)の、目の高さ(まつ毛の絵の上の端)より下で、行ごとにいちばん外のかたまり。画面左の房・画面右の房
- 部分 = 外の縁(かたまりの外の端から 5px)・内の縁(内の端から 5px)・中の筋(その間)
- 高さ = 目(まつ毛の絵の上下)・耳(〜 耳の絵の下)・あご(〜 顔の絵の下)・毛先(顔の絵の下 〜 房の下の端を TIPS 段に分ける。毛先 1 = 上・毛先 TIPS = 先)
- 動き = 同じ縦の向きの「横 0」の形からの横の動き(右上なら 上 → 右上)。横に振った時に見える動きがこれ。0 → 0.5・0.5 → 1 の刻みも見る(途中で戻らない)
- 向いている側の房 = 右向きなら画面右の房(顔の輪郭の陰へ回り込む側)。手前の房 = その反対
決まり(キャラに依らない): 向いている側の房のどの部分・どの高さも、頭と逆に動かない(いちばん逆の画素で −TOL px まで)。根元 → 毛先で動きが減るのはよいが、向きは変わらない。
マウス追従の角(かしげ angleZ が入る)は参考(かしげは首の付け根を軸に回すので、軸より下の毛先は少し逆へ回る。--all で表に出す)
"""
import argparse, asyncio, json, subprocess, sys
from pathlib import Path
import kf_model

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent))
from kf_cdp import Page                                   # noqa: E402
import kf_detect                                          # noqa: E402
from kf_lab import font, label, follow_params             # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
MODEL = kf_model.DIR
CX = json.loads((MODEL / "rig.json").read_text())["head"]["center"][0]          # 顔の真ん中の x(あいは 482)
TIPS = 5          # 毛先を分ける段の数
EDGE = 5          # 縁とみなす幅(px)
TOL = 0.5         # 逆とみなさない幅(px)
PARTS = ["外の縁", "中の筋", "内の縁"]


def lock_points(model_dir=None, step=3):
    """房の画素(3px おき)。返り: (点の配列 [x, y, 側(-1 = 画面左 / +1 = 画面右), 部分, 高さの段], 段の名前, 段の y の範囲)"""
    M = Path(model_dir or MODEL); model = json.loads((M / "model.json").read_text()); L = {l["name"]: l for l in model["layers"]}
    m = L["front hair"]; a = np.zeros((model.get("height", 960), model.get("width", 960)), bool)
    a[m["y"]:m["y"] + m["h"], m["x"]:m["x"] + m["w"]] = np.asarray(Image.open(M / m["file"]).convert("RGBA").resize((m["w"], m["h"])))[..., 3] > 128
    ey, ear, face = L["eyelash"], L["ears"], L["face"]; bottom = int(np.nonzero(a.any(1))[0].max()) + 1
    y_eye0, y_eye1, y_ear, y_face = ey["y"], ey["y"] + ey["h"], ear["y"] + ear["h"], face["y"] + face["h"]
    cuts = [y_eye0, y_eye1, y_ear, y_face] + [round(y_face + (bottom - y_face) * i / TIPS) for i in range(1, TIPS + 1)]
    names = ["目", "耳", "あご"] + [f"毛先 {i}" for i in range(1, TIPS + 1)]
    pts = []
    for y in range(y_eye0, bottom, step):
        band = max(i for i in range(len(names)) if y >= cuts[i])
        for side in (-1, 1):
            xs = np.nonzero(a[y, :CX])[0] if side < 0 else np.nonzero(a[y, CX:])[0] + CX
            if not len(xs): continue
            g = np.nonzero(np.diff(xs) > 1)[0]
            run = (xs[:g[0] + 1] if len(g) else xs) if side < 0 else (xs[g[-1] + 1:] if len(g) else xs)          # いちばん外のかたまり
            lo, hi = int(run.min()), int(run.max()); outer, inner = (lo, hi) if side < 0 else (hi, lo)
            for x in sorted(set(list(range(lo, hi + 1, step)) + [lo, hi])):
                part = 0 if abs(x - outer) < EDGE else 2 if abs(x - inner) < EDGE else 1
                pts.append((x, y, side, part, band))
    return np.array(pts, float), names, list(zip(cuts[:-1], cuts[1:]))


def poses(rig, all_=False):
    """(名前, 値, 比べる元の値, 向き ±1)"""
    P = []
    for vy, nv in ((0, ""), (1, "上"), (-1, "下")):
        for sx, ns in ((1, "右"), (-1, "左")):
            base = {"angleY": vy} if vy else {}
            P.append((ns + nv, {"angleX": sx, **base}, base, sx))
            if sx > 0:
                P.append((f"{ns}{nv} 0→0.5", {"angleX": 0.5 * sx, **base}, base, sx))
                P.append((f"{ns}{nv} 0.5→1", {"angleX": sx, **base}, {"angleX": 0.5 * sx, **base}, sx))
    if all_:
        for vy, nv in ((1, "上"), (-1, "下")):
            f1 = follow_params(rig, 1, vy); f0 = follow_params(rig, 0, vy)
            P.append((f"右{nv} 追従の角(かしげ入り)", f1, f0, 1))
    return P


async def measure(pg, key, pts, rig, all_=False):
    items = [["front hair", float(x), float(y)] for x, y, *_ in pts] + [["face", CX, 285]]
    cache, out = {}, {}

    async def at(v):
        k = json.dumps(v, sort_keys=True)
        if k not in cache: cache[k] = np.array(await pg.points(key, items, v), float)
        return cache[k]
    for name, v, b, sg in poses(rig, all_):
        d = (await at(v)) - (await at(b)); out[name] = (sg * d[:-1, 0], sg * d[-1, 0], sg)       # 頭と同じ向き = +
    return out


def cells(pts, dx, side, nb):
    """段 × 部分 の (いちばん逆, 真ん中, 画素の数, 逆の画素の数)"""
    T = {}
    for b in range(nb):
        for p in range(3):
            m = (pts[:, 2] == side) & (pts[:, 4] == b) & (pts[:, 3] == p)
            if m.any(): T[b, p] = (float(dx[m].min()), float(np.median(dx[m])), int(m.sum()), int((dx[m] < -TOL).sum()))
    return T


async def check(args):
    pts, names, ranges = lock_points(); rig = json.loads((MODEL / "rig.json").read_text()); nb = len(names)
    async with Page() as pg:
        pup = ([("前", "wb", args.before)] if args.before else []) + [("後", "wa", None if args.rev in (None, "work") else args.rev)]; res = {}
        for nm, k, rev in pup:
            await pg.puppet(k, rev=rev); res[nm] = await measure(pg, k, pts, rig, args.all)
    pnames = [p[0] for p in poses(rig, args.all)]; tags = [n for n, _, _ in pup]
    print("横の房の見えている動き(房の絵の画素を 3px おきに全部。横の動き px。頭と同じ向き +・逆 −)。セル = いちばん逆の画素 / 真ん中の画素")
    print("高さの段(y): " + "・".join(f"{n} {a}〜{b}" for n, (a, b) in zip(names, ranges)) + f"。部分 = 外の縁・内の縁(端から {EDGE}px)・中の筋\n")
    bad = []
    for which, title in ((1, "向いている側の房(右向きなら画面右の房)"), (-1, "手前の房(右向きなら画面左の房)")):
        for pn in pnames:
            if which < 0 and "→" in pn and not args.all: continue
            head = "・".join(f"{t} {res[t][pn][1]:+.1f}" for t in tags)
            print(f"### {title}: {pn}(頭の動き {head}px)\n")
            print("| 高さ | " + " | ".join(f"{t} {p}" for t in tags for p in PARTS) + " |\n|---|" + "---|" * (3 * len(tags)))
            T = {t: cells(pts, res[t][pn][0], which * res[t][pn][2], nb) for t in tags}
            for b in range(nb):
                row = []
                for t in tags:
                    for p in range(3):
                        c = T[t].get((b, p)); row.append("—" if c is None else f"{c[0]:+.1f} / {c[1]:+.1f}" + ("  逆" if c[0] < -TOL else ""))
                        if c and c[0] < -TOL and t == "後" and which > 0 and (b >= GATE or "追従" not in pn): bad.append((pn, names[b], PARTS[p], c[0], c[3], c[2]))
                print(f"| {names[b]} | " + " | ".join(row) + " |")
            print()
    for t in tags:
        print(f"### あい {t}: 向いている側の房で、頭と逆に動く画素の数(/ 全部)と、いちばん逆の px\n")
        print("| 向き | " + " | ".join(names) + " |\n|---|" + "---|" * nb)
        for pn in pnames:
            dx, _, sg = res[t][pn]; row = []
            for b in range(nb):
                m = (pts[:, 2] == sg) & (pts[:, 4] == b); row.append(f"{int((dx[m] < -TOL).sum())} / {int(m.sum())}({dx[m].min():+.1f})" if m.any() else "—")
            print(f"| {pn} | " + " | ".join(row) + " |")
        print()
    print(f"後: 向いている側の房で頭と逆に動く所(−{TOL}px より逆)= {len(bad)} 個" + ("" if not bad else ": " + "・".join(f"{a} {b} {c} {d:+.1f}px" for a, b, c, d, *_ in bad[:12])))
    if bad: sys.exit(1)


# ---------- 見本と同じ物差し(絵の小さな窓の照合) ----------
def gray(a): return np.asarray(a, float)[..., :3] @ np.array([0.299, 0.587, 0.114])


def match(A, B, x, y, half=11, rx=70, ry=36):
    """A の (x, y) を中心にした窓が、B のどこに写るか(平均を引いた相関のいちばん高い所)。返り: (dx, dy, 相関)"""
    from numpy.lib.stride_tricks import sliding_window_view
    x, y = int(round(x)), int(round(y)); t = A[y - half:y + half + 1, x - half:x + half + 1]
    S = B[y - ry - half:y + ry + half + 1, x - rx - half:x + rx + half + 1]
    if t.shape != (2 * half + 1,) * 2 or S.shape != (2 * (ry + half) + 1, 2 * (rx + half) + 1) or t.std() < 2: return None
    W = sliding_window_view(S, t.shape); t0 = t - t.mean(); Wm = W - W.mean((2, 3), keepdims=True)
    c = (Wm * t0).sum((2, 3)) / (np.sqrt((Wm ** 2).sum((2, 3)) * (t0 ** 2).sum()) + 1e-6)
    j, i = np.unravel_index(np.argmax(c), c.shape)
    return i - rx, j - ry, float(c[j, i])


async def refs(args):
    """見本(正面 → 右・右上・右下)の、向いている側の房(画面右)と手前の房(画面左)の動きを、あいの絵と同じ照合で読む。
    あいの絵は、同じ点をパペットの式で写した値(check と同じ)も並べる = 照合の物差しがどれだけ当たるか"""
    src = json.loads((MODEL / "keyforms.src.json").read_text()); R = src["refs"]; rig = json.loads((MODEL / "rig.json").read_text())
    pts, names, ranges = lock_points(step=6); nb = len(names)
    keys = [("右", "1,0", {"angleX": 1}), ("右上", "1,1", {"angleX": 1, "angleY": 1}), ("右下", "1,-1", {"angleX": 1, "angleY": -1})]
    ref = lambda key: gray(kf_detect.load_ref(ROOT / (R["front"] if key is None else (R["keys"].get(key) or R["diag"][key])), kf_detect.ref_map(R, key)))
    A_ref = ref(None)
    async with Page() as pg:
        await pg.puppet("wr", rev=None if args.rev in (None, "work") else args.rev)
        await pg.pose("wr", {}); A_ai = gray((await pg.shot("wr")).convert("RGB"))
        items = [["front hair", float(x), float(y)] for x, y, *_ in pts] + [["face", CX, 285]]; p0 = np.array(await pg.points("wr", items, {}))
        print("見本とあいを同じ物差しで(正面の絵の房の所の 23px の窓が、その向きの絵のどこに写るかを相関で探す。横 ±70・縦 ±36px。相関 0.5 未満は捨てる)。")
        print("横の動き px(正面から。右 +)。セル = 真ん中の値(拾えた窓の数)。「式」= 同じ点をパペットの式で写した値(あいだけ。照合の当たり具合を見る)\n")
        for name, key, v in keys:
            B_ref = ref(key); await pg.pose("wr", v); B_ai = gray((await pg.shot("wr")).convert("RGB")); d = (np.array(await pg.points("wr", items, v)) - p0)[:, 0]
            # 見本の頭の動き = 顔の真ん中の窓(鼻の上・目の間)
            hr = match(A_ref, B_ref, CX, 300, half=40, rx=80, ry=50)
            print(f"### {name}(頭の動き: 見本 {hr[0]:+d}px(相関 {hr[2]:.2f})・あい {d[-1]:+.1f}px)\n")
            print("| 房 | 高さ | 見本 外の縁 | 見本 中の筋 | 見本 内の縁 | あい(照合)外 | 中 | 内 | あい(式)外 | 中 | 内 |\n|---|---|" + "---|" * 9)
            for side, sn in ((1, "向いている側(画面右)"), (-1, "手前(画面左)")):
                for b in range(nb):
                    row = []
                    for A, B in ((A_ref, B_ref), (A_ai, B_ai)):
                        for p in range(3):
                            m = np.nonzero((pts[:, 2] == side) & (pts[:, 4] == b) & (pts[:, 3] == p))[0]
                            got = [g[0] for g in (match(A, B, pts[i, 0], pts[i, 1]) for i in m) if g and g[2] >= 0.5]
                            row.append(f"{np.median(got):+.0f}({len(got)})" if len(got) >= 2 else "—")
                    for p in range(3):
                        m = (pts[:, 2] == side) & (pts[:, 4] == b) & (pts[:, 3] == p); row.append(f"{np.median(d[:-1][m]):+.1f}" if m.any() else "—")
                    print(f"| {sn} | {names[b]} | " + " | ".join(row) + " |")
            print()


# ---------- 動かしている間(揺れもの込み) ----------
SWAY_TOL = 1.0     # 動かしている間、向いている側の房が頭と逆へ出てよい上限(px)
SCEN = [("正面 → 右", None, (1, 0)), ("左 → 右", (-1, 0), (1, 0)), ("上 → 右上", (0, 1), (1, 1)), ("下 → 右下", (0, -1), (1, -1)), ("正面 → 左", None, (-1, 0)), ("右 → 左", (1, 0), (-1, 0))]
GATE = 1           # 点検で落とすのは、この段(耳)から下。目の高さの外の縁は頭の輪郭(前髪の外の線 = 見本の髪の外の輪郭どおり + かしげ)なので表に出すだけ


async def sway_run(pg, key, opt=None, fps=60, secs=3.0):
    """マウス追従(lookAt)で首を振り、前髪の絵のメッシュの頂点が画面のどこに描かれるかをコマごとに取る(揺れもの・かしげ込み = 見えている動きそのもの)。
    返り: {場面: (頂点の元の位置, コマごとの横の位置 − 始まり(頭と同じ向き +), 頭の横の動き)}"""
    out = {}
    for name, start, (tx, ty) in SCEN:
        await pg.pose(key, {})
        js = ("(()=>{const p=" + pg._p(key) + ";const L=p.byName['front hair'];p.releaseAll();p.auto=false;const O=" + json.dumps(opt or {}) + ";"
              "const mg=(a,b)=>{for(const k in b){if(b[k]&&typeof b[k]==='object'&&a[k]&&typeof a[k]==='object')mg(a[k],b[k]);else a[k]=b[k]}};for(const n in O)mg(p.springs[n].cfg,O[n]);"
              "const F=p.follow,st=" + json.dumps(start) + ";p.lookAt(null);F.x=F.y=F.ex=F.ey=0;"      # 前の場面の追従の残りを消す(残っていると、始まりで揺れものが振られたままになる)
              "if(st){p.lookAt(st[0],st[1]);for(let i=0;i<360;i++){F.idle=0;p.update(1/60)}}else{for(let i=0;i<30;i++)p.update(1/60)}"
              "p.render();const fr=[],head=[];const snap=()=>{p.render();const a=[];for(let k=0;k<L.pos.length;k+=2)a.push(Math.round(L.pos[k]*100)/100);fr.push(a);head.push(p.pointAt('face'," + str(CX) + ",285)[0])};snap();"
              f"p.lookAt({tx},{ty});for(let i=0;i<{int(fps * secs)};i++){{p.follow.idle=0;p.update(1/{fps});snap()}}"
              "return {rest:Array.from(L.rest),fr,head}})()")
        r = await pg.ev(js); sg = 1 if tx > 0 else -1
        rest = np.array(r["rest"]).reshape(-1, 2); fr = np.array(r["fr"]); head = np.array(r["head"])
        out[name] = (rest, sg * (fr - fr[0]), sg * (head - head[0]), sg)
    return out


def sway_stats(rest, d, head, side, pts, names, fps=60):
    """段ごとの (逆の最大 px, 振れ幅 = 山 − 止まった所, 止まった所, 遅れ秒 = 半分まで来る時刻 − 頭が半分まで来る時刻, 止まるまで秒)。頂点は房の絵の画素から 8px 以内の物だけ"""
    lp = pts[pts[:, 2] == side]; T = {}
    th = np.argmax(head >= 0.5 * head[-1]) / fps
    for b in range(len(names)):
        q = lp[lp[:, 4] == b]
        if not len(q): continue
        m = np.array([np.min(np.hypot(q[:, 0] - x, q[:, 1] - y)) <= 8 for x, y in rest])
        if not m.any(): continue
        tr = d[:, m]; fin = tr[-1]; worst = float(tr.min()); mean = tr.mean(1); f = float(mean[-1])
        lag = (np.argmax(mean >= 0.5 * f) / fps - th) if f > 1 else float("nan")
        far = np.nonzero(np.abs(mean - f) > 1.0)[0]
        T[b] = (worst, float(mean.max() - f), f, float(lag), float((far.max() + 1) / fps) if len(far) else 0.0)
    return T


async def sway(args):
    pts, names, ranges = lock_points(); opt = json.loads(args.spring) if args.spring else None
    async with Page() as pg:
        pup = ([("前", "yb", args.before, None)] if args.before else []) + [("後", "ya", None if args.rev in (None, "work") else args.rev, opt)]; res = {}
        for nm, k, rev, o in pup:
            await pg.puppet(k, rev=rev); res[nm] = await sway_run(pg, k, o)
    tags = [p[0] for p in pup]; bad = []
    print("横の房の、動かしている間の見えている動き(揺れもの・かしげ込み。マウス追従で首を振った 3 秒・前髪のメッシュの頂点・横 px・頭と同じ向き +)")
    print("セル = 逆の最大 px(始まりの位置より頭と逆へ出た量。0 = 出ない)/ 振れ幅 px(行き過ぎの山 − 止まった所)/ 止まった所 px / 遅れ 秒(半分まで来る時刻 − 頭)/ 止まるまで 秒(止まった所の ±1px に入る)")
    if opt: print("後は、揺れものの設定を実行時にだけ変えた形: " + json.dumps(opt, ensure_ascii=False))
    print()
    for sname, *_ in SCEN:
        head = "・".join(f"{t} {res[t][sname][2][-1]:+.1f}" for t in tags)
        print(f"### {sname}(頭の動き {head}px)\n\n| 房 | 高さ | " + " | ".join(tags) + " |\n|---|---|" + "---|" * len(tags))
        for which, wn in ((1, "向いている側"), (-1, "手前")):
            S = {t: sway_stats(res[t][sname][0], res[t][sname][1], res[t][sname][2], which * res[t][sname][3], pts, names) for t in tags}
            for b in range(len(names)):
                if not all(b in S[t] for t in tags): continue
                row = []
                for t in tags:
                    w, amp, f, lag, st = S[t][b]; row.append(f"{min(w, 0):+.1f} / {amp:.1f} / {f:+.1f} / {lag:.2f} / {st:.2f}" + ("  逆" if w < -SWAY_TOL else ""))
                    if t == "後" and w < -SWAY_TOL and which > 0 and b >= GATE: bad.append((sname, names[b], w))
                print(f"| {wn} | {names[b]} | " + " | ".join(row) + " |")
        print()
    print(f"後: 動かしている間に、向いている側の房(耳の高さ 〜 毛先)が頭と逆へ {SWAY_TOL}px を超えて出る所 = {len(bad)} 個" + ("" if not bad else ": " + "・".join(f"{a} {b} {c:+.1f}px" for a, b, c in bad[:12])))
    if bad: sys.exit(1)


async def spill(args):
    """房(前髪の絵の、目の高さより下)が、後ろ髪・顔・体の絵の外(背景の上)へはみ出している画素の数。向きごと(F30: 房を頭について行かせすぎると、後ろ髪の輪郭の外へ出る)"""
    only = lambda names: "for(const L of p.layers){if(L.meta.__o===undefined)L.meta.__o=L.meta.opacity??1;L.meta.opacity=" + json.dumps(names) + ".includes(L.name)?L.meta.__o:0}"
    all_on = "for(const L of p.layers){if(L.meta.__o!==undefined)L.meta.opacity=L.meta.__o}"
    ps = [("正面", {}), ("右", {"angleX": 1}), ("右上", {"angleX": 1, "angleY": 1}), ("右下", {"angleX": 1, "angleY": -1}), ("上", {"angleY": 1}), ("下", {"angleY": -1}), ("左", {"angleX": -1}), ("左上", {"angleX": -1, "angleY": 1}), ("左下", {"angleX": -1, "angleY": -1})]
    rig = json.loads((MODEL / "rig.json").read_text()); ps += [("右上 追従の角", follow_params(rig, 1, 1)), ("右下 追従の角", follow_params(rig, 1, -1))]
    model = json.loads((MODEL / "model.json").read_text()); y0 = next(l for l in model["layers"] if l["name"] == "eyelash")["y"]
    async with Page() as pg:
        pup = ([("前", "pb", args.before)] if args.before else []) + [("後", "pa", None if args.rev in (None, "work") else args.rev)]; res = {}
        for nm, k, rev in pup:
            await pg.puppet(k, rev=rev)
            for pn, v in ps:
                await pg.pose(k, v); sh = lambda pre: pg.ev(f"(()=>{{const p=window.__kfq[{json.dumps(k)}];{pre};return 1}})()")
                await sh(only(["front hair"])); H = np.asarray(await pg.shot(k, bg=(0, 0, 0, 0)))[..., 3] > 128
                names = await pg.ev(f"window.__kfq[{json.dumps(k)}].layers.map(L=>L.name)")
                await sh(only([n for n in names if n != "front hair"])); B = np.asarray(await pg.shot(k, bg=(0, 0, 0, 0)))[..., 3] > 128
                await sh(all_on); o = H & ~B; o[:y0] = False; ys = np.nonzero(o.any(1))[0]
                res[nm, pn] = (int(o.sum()), (int(ys.min()), int(ys.max())) if len(ys) else None)
    tags = [p[0] for p in pup]
    print("房(前髪の絵の、目の高さより下)が、ほかの絵(後ろ髪・顔・体)の外へはみ出している画素の数(はみ出している高さ y)\n")
    print("| 向き | " + " | ".join(tags) + " |\n|---|" + "---|" * len(tags))
    for pn, _ in ps: print(f"| {pn} | " + " | ".join(f"{res[t, pn][0]}" + (f"(y {res[t, pn][1][0]}〜{res[t, pn][1][1]})" if res[t, pn][1] else "") for t in tags) + " |")


# ---------- 絵と動画 ----------
def _follow_js(pg, key, start, target, frames, fps=60):
    """追従の残りを消して start(None = 正面)で落ち着かせ、target へ追従させて frames コマ進める"""
    return ("(()=>{const p=" + pg._p(key) + ";p.releaseAll();p.auto=false;const F=p.follow,st=" + json.dumps(start) + ";p.lookAt(null);F.x=F.y=F.ex=F.ey=0;"
            "if(st){p.lookAt(st[0],st[1]);for(let i=0;i<360;i++){F.idle=0;p.update(1/60)}}else{for(let i=0;i<30;i++)p.update(1/60)}"
            f"p.lookAt({target[0]},{target[1]});for(let i=0;i<{frames};i++){{F.idle=0;p.update(1/{fps})}}return 1}})()")


async def sheet(args):
    """向いている側の房(画面右)のアップ。上の 2 段 = 止めた形(前 / 後: 正面・右・右上・右下)。下の 2 段 = 首を振り始めて 0.13 秒後(前 / 後: 正面 → 右・上 → 右上・下 → 右下。
    水色の線 = 振り始める前の毛先の位置。毛先が線より左にあれば、頭と逆へ動いている)。--video = マウス追従で左右に振る(左 = 前・右 = 後。揺れもの込み)"""
    box = (500, 230, 720, 560); Z = 2; rig = json.loads((MODEL / "rig.json").read_text()); tip = [538, 519]
    ps = [("正面", {}), ("右", {"angleX": 1}), ("右上", {"angleX": 1, "angleY": 1}), ("右下", {"angleX": 1, "angleY": -1})]
    mv = [("正面 → 右", None, (1, 0)), ("上 → 右上", (0, 1), (1, 1)), ("下 → 右下", (0, -1), (1, -1)), ("左 → 右", (-1, 0), (1, 0))]
    async with Page() as pg:
        pup = [("前 " + args.before[:7], "sb", args.before), ("後" + (" " + args.rev[:7] if args.rev not in (None, "work") else ""), "sa", None if args.rev in (None, "work") else args.rev)]
        for _, k, rev in pup: await pg.puppet(k, rev=rev)
        w, h = (box[2] - box[0]) * Z, (box[3] - box[1]) * Z
        if args.out:
            sh = Image.new("RGB", (w * 4, h * 4), "white")
            for r, (nm, k, _) in enumerate(pup):
                for c, (pn, v) in enumerate(ps):
                    await pg.pose(k, v); im = (await pg.shot(k, scale=Z)).convert("RGB").crop(tuple(b * Z for b in box))
                    sh.paste(label(im, f"{nm} 止めた形 {pn}", size=22, fill=(220, 0, 60) if r else (90, 90, 90)), (c * w, r * h))
                for c, (mn, st, tg) in enumerate(mv):
                    await pg.pose(k, {}); x0 = (await pg.points(k, [["front hair", *tip]], follow_params(rig, *st) if st else {}))[0][0]
                    await pg.ev(_follow_js(pg, k, st, tg, 8)); im = (await pg.shot(k, scale=Z)).convert("RGB").crop(tuple(b * Z for b in box))
                    d = ImageDraw.Draw(im); xx = (x0 - box[0]) * Z; d.line([(xx, h * 0.55), (xx, h - 4)], fill=(0, 170, 255), width=2)
                    sh.paste(label(im, f"{nm} {mn} 0.13 秒後", size=22, fill=(220, 0, 60) if r else (90, 90, 90)), (c * w, (2 + r) * h))
            sh.save(args.out); print("書いた:", args.out, sh.size)
        if args.video:
            import tempfile
            fps = 30; vb = (300, 150, 664, 570); tmp = Path(tempfile.mkdtemp(prefix="lockflow_"))
            plan = [((0, 0), 0.5), ((1, 0), 1.3), ((-1, 0), 1.3), ((1, 0), 1.3), ((-1, 0), 1.3), ((0, 0), 1.0), ((1, -0.7), 1.3), ((-1, -0.7), 1.3), ((1, 0.7), 1.3), ((-1, 0.7), 1.3), ((0, 0), 1.2)]
            for _, k, _ in pup:
                await pg.pose(k, {}); await pg.ev("(()=>{const p=" + pg._p(k) + ";p.releaseAll();p.auto=false;const F=p.follow;p.lookAt(null);F.x=F.y=F.ex=F.ey=0;for(let i=0;i<30;i++)p.update(1/60);return 1})()")
            i = 0
            for (tx, ty), secs in plan:
                for _ in range(int(round(secs * fps))):
                    fr = Image.new("RGB", ((vb[2] - vb[0]) * 2 * 2, (vb[3] - vb[1]) * 2), "white")
                    for c, (nm, k, _) in enumerate(pup):
                        await pg.ev("(()=>{const p=" + pg._p(k) + f";p.lookAt({tx},{ty});p.follow.idle=0;p.update(1/{fps});return 1}})()")
                        im = (await pg.shot(k, scale=2)).convert("RGB").crop(tuple(b * 2 for b in vb))
                        fr.paste(label(im, nm, size=26, fill=(220, 0, 60) if c else (90, 90, 90)), (c * im.width, 0))
                    fr.save(tmp / f"f{i:04d}.png"); i += 1
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(fps), "-i", str(tmp / "f%04d.png"), "-pix_fmt", "yuv420p", "-crf", "18", args.video], check=True)
            print("書いた:", args.video, f"({i / fps:.1f} 秒・{fps}fps。マウス追従で 左右 2 往復 → 下寄りで左右 → 上寄りで左右。揺れもの込み。左 = 前・右 = 後)。コマ:", tmp)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("cmd", choices=["check", "sway", "spill", "refs", "sheet"])
    ap.add_argument("--before"); ap.add_argument("--rev"); ap.add_argument("--all", action="store_true"); ap.add_argument("--out"); ap.add_argument("--video"); ap.add_argument("--spring", help="sway: 揺れものの設定を実行時にだけ上書き(JSON。{\"sideR\": {\"headDrive\": {\"mix\": 0}}})")
    a = ap.parse_args(); asyncio.run({"check": check, "sway": sway, "spill": spill, "refs": refs, "sheet": sheet}[a.cmd](a))
