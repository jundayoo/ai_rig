"""体のデフォーマ(首を振った時に、服・紐・肩・首の付け根が体ごと少し回って見える動き)を、見本から作る道具。

元 = models/<キャラ>/body.src.json(見本 2 枚・目印の組・回す割合)。作る物 = models/<キャラ>/body.json(rig.json の "bodyWarp": "body.json")。
考え方(キャラに依らない):
- 見本は「頭は同じまま、体だけ大きく回した絵」を 1 枚作る(Codex の無料生成)。頭が同じ位置なので、体の目印の動きがそのまま「体を回した時の動き」になる
- 目印の組(回す前 a → 回した後 b。見本の座標)を、キャラの座標へ写して、回す割合 turn を掛けて、格子へなめらかにつなぐ(薄板スプライン)
- 横の動きは測ったまま使う。縦の動きは、全体の持ち上がり(絵の描き直しの揺れ。首の長さが変わる)を捨てて、左右の傾き(肩の線の傾き)だけ使う
- 首のあごの下は動かさない(still の点 = 0)。見本より下(絵が切れている所)は、いちばん下の行と同じだけ動かす(格子の箱の外 = 端と同じ)
- 左向きは右向きの裏返し(左右対称が前提)

使い方(R = uv run -q --with websockets --with pillow --with numpy --with scipy python):
  R tools/kf_body.py build  [--model ai4]          # body.json を書く(測った数字も表に出す)
  R tools/kf_body.py check  [--model ai4]          # 目印のずれ・網の折り返しと伸び縮み・正面が動かない・すき間(体の層だけを描いて、細いひびが正面より増えていないか)。外れ = 終了コード 1
  R tools/kf_body.py sheet --out 絵 [--before 版]   # 見本 2 枚と、前 / 後の 正面・右・左 を並べる
"""
import argparse, asyncio, json, sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import kf_cdp

ROOT = Path(__file__).resolve().parents[1]


def load(model):
    d = ROOT / "models" / model
    src = json.loads((d / "body.src.json").read_text())
    return d, src


def to_model(src, p):
    sx, sy, ox, oy = src["map"]
    return [p[0] * sx + ox, p[1] * sy + oy]


def measure(src):
    """目印の組 → キャラの座標での位置と、回す割合を掛ける前の動き。縦は 全体の持ち上がり a と 傾き b(x − 真ん中)に分ける"""
    sx, sy, _, _ = src["map"]
    L = [l for l in src["landmarks"]]
    P = np.array([to_model(src, l["a"]) for l in L])
    D = np.array([[(l["b"][0] - l["a"][0]) * sx, (l["b"][1] - l["a"][1]) * sy] for l in L])
    cx = src["center"]
    # 傾き = 2 点ずつの傾きの中央値(外れた目印 1 つに引っ張られない)
    use = [i for i, l in enumerate(L) if not l.get("noTilt")]
    sl = [(D[j, 1] - D[i, 1]) / (P[j, 0] - P[i, 0]) for a, i in enumerate(use) for j in use[a + 1:] if abs(P[j, 0] - P[i, 0]) > 60]
    b = float(np.median(sl))
    a = float(np.median([D[i, 1] - b * (P[i, 0] - cx) for i in use]))
    return L, P, D, a, b


def field(src):
    """(x, y) → 右向き(key)の時のずれ [dx, dy] を返す関数"""
    from scipy.interpolate import RBFInterpolator
    L, P, D, a, b = measure(src)
    k, cx = src["turn"], src["center"]
    pts, val = [list(p) for p in P], [d[0] * k for d in D]
    for s in src.get("still", []):
        pts.append(s); val.append(0.0)
    for e in src.get("edge", []):          # 画面の端の止め点: [x, y, 同じだけ動かす目印の名前]
        i = next(i for i, l in enumerate(L) if l["name"] == e[2])
        pts.append(e[:2]); val.append(D[i, 0] * k)
    pts = np.array(pts, float)
    rbf = RBFInterpolator(pts, np.array(val), kernel="thin_plate_spline", smoothing=src.get("smooth", 0))
    y0, y1 = src["tiltRamp"]
    box = src["box"]

    def f(x, y):
        yy = min(max(y, box[1]), box[3])
        xx = min(max(x, box[0]), box[2])
        dx = float(rbf([[xx, yy]])[0])
        dy = k * src.get("tilt", 1) * b * (xx - cx) * min(1, max(0, (yy - y0) / (y1 - y0)))
        return dx, dy
    return f, (L, P, D, a, b)


def cmd_build(a):
    d, src = load(a.model)
    f, (L, P, D, lift, tilt) = field(src)
    box, cols, rows, cx = src["box"], src["cols"], src["rows"], src["center"]
    R, Lf = [], []
    for j in range(rows + 1):
        for i in range(cols + 1):
            x = box[0] + (box[2] - box[0]) * i / cols
            y = box[1] + (box[3] - box[1]) * j / rows
            dx, dy = f(x, y)
            R += [round(dx, 2), round(dy, 2)]
            mx, my = f(2 * cx - x, y)             # 左向き = 右向きの裏返し
            Lf += [round(-mx, 2), round(my, 2)]
    key = src["ref"]["key"]
    other = ",".join(str(-int(v)) if n == 0 else v for n, v in enumerate(key.split(",")))
    out = {
        "_doc": "体のデフォーマ。tools/kf_body.py build が body.src.json から書く(手で直さない)。forms のキー = 体の向き(首の向きを少し遅れて追う)が ±1 の時の、格子の点のずれ [dx, dy, …](行ごとに左から)。箱の外の点は、いちばん近い端と同じだけ動く",
        "box": box, "cols": cols, "rows": rows, "gain": 1, "lag": src.get("lag"),
        "forms": {key: R, other: Lf},
        "measured": {"_doc": "見本から測った数字(キャラの座標の px。回す割合 turn を掛ける前)", "turn": src["turn"], "liftDropped": round(lift, 1), "tiltPerPx": round(tilt, 4),
                     "landmarks": {l["name"]: [round(float(D[i, 0]), 1), round(float(D[i, 1]), 1)] for i, l in enumerate(L)}},
    }
    (d / "body.json").write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n")
    print(f"書いた: {d / 'body.json'}(格子 {cols}×{rows}・回す割合 {src['turn']})")
    print(f"縦: 全体の持ち上がり {lift:+.1f}px は捨てた・傾き {tilt:+.4f} px/px(真ん中から 150px で {tilt * 150 * src['turn']:+.1f}px)")
    print("目印(キャラの座標)と、右向きで動かす量 px:")
    for i, l in enumerate(L):
        dx, dy = f(P[i, 0], P[i, 1])
        print(f"  {l['name']:<14} ({P[i, 0]:5.0f},{P[i, 1]:5.0f})  見本 {D[i, 0]:+7.1f},{D[i, 1]:+6.1f} → 目標 {D[i, 0] * src['turn']:+6.1f}  格子 {dx:+6.1f},{dy:+5.1f}")


def grid_stats(B, key):
    """網の折り返し(升の面積の比の最小)と、横の伸び縮み(升の幅の比の最小・最大)"""
    box, cols, rows = B["box"], B["cols"], B["rows"]
    F = np.array(B["forms"][key]).reshape(rows + 1, cols + 1, 2) * B.get("gain", 1)
    xs = np.linspace(box[0], box[2], cols + 1); ys = np.linspace(box[1], box[3], rows + 1)
    X = xs[None, :] + F[:, :, 0]; Y = ys[:, None] + F[:, :, 1]
    w = (X[:, 1:] - X[:, :-1]) / (xs[1] - xs[0])
    area = ((X[:-1, 1:] - X[:-1, :-1]) * (Y[1:, :-1] - Y[:-1, :-1]) - (X[1:, :-1] - X[:-1, :-1]) * (Y[:-1, 1:] - Y[:-1, :-1])) / ((xs[1] - xs[0]) * (ys[1] - ys[0]))
    return float(area.min()), float(w.min()), float(w.max())


def cmd_check(a):
    d, src = load(a.model)
    kf_cdp.MODEL = f"models/{a.model}/"
    B = json.loads((d / "body.json").read_text())
    f, (L, P, D, lift, tilt) = field(src)
    key = src["ref"]["key"]
    ax = int(key.split(",")[0])
    bad = 0

    async def run():
        async with kf_cdp.Page() as pg:
            await pg.puppet("body")
            layer = src.get("checkLayer", "topwear")
            items = [[layer, float(p[0]), float(p[1])] for p in P]
            front = await pg.points("body", items, {})
            turn = await pg.points("body", items, {"angleX": ax})
            other = await pg.points("body", items, {"angleX": -ax})
            # 体の層(roles で bodyWarp: true の役の層)だけを描いて、絵のある所を取る
            rig = json.loads((d / "rig.json").read_text())
            names = [n for n, l in rig["layers"].items() if rig["roles"].get(l.get("role"), {}).get("bodyWarp")]
            only = ("for(const L of p.layers){if(L.meta.__v===undefined){L.meta.__v=L.meta.visible;L.meta.__o=L.meta.opacity}"
                    "const on=%s.includes(L.name);L.meta.visible=L.meta.__v&&on;L.meta.opacity=on?L.meta.__o:0}" % json.dumps(names))
            shots = {}
            for name, v in [("front", 0), ("turn", ax), ("other", -ax)]:
                await pg.pose("body", {"angleX": v}, pre=only)
                shots[name] = np.asarray((await pg.shot("body", bg=(0, 0, 0, 0))).convert("RGBA"))[:, :, 3] >= 128
            return front, turn, other, shots
    front, turn, other, shots = asyncio.run(run())
    print("目印のずれ(右向きで、格子が動かした位置 − 目標。目標 = 見本の横の動き × 回す割合。px):")
    worst = 0
    for i, l in enumerate(L):
        want = D[i, 0] * src["turn"]
        got = turn[i][0] - front[i][0]
        e = got - want
        worst = max(worst, abs(e)) if not l.get("loose") else worst
        print(f"  {l['name']:<14} 目標 {want:+6.1f}  今 {got:+6.1f}  差 {e:+5.1f}{'(ゆるい目印)' if l.get('loose') else ''}")
    tol = src.get("tol", 3.0)
    ok = worst <= tol
    bad += not ok
    print(f"→ いちばん大きい差 {worst:.1f}px(合格 {tol}px まで){'' if ok else ' ← 外れ'}")
    fr = max(abs(front[i][0] - P[i, 0]) + abs(front[i][1] - P[i, 1]) for i in range(len(L)))
    ok = fr < 0.01
    bad += not ok
    print(f"正面で動いた量(0 のはず): {fr:.3f}px{'' if ok else ' ← 外れ'}")
    sym = max(abs((turn[i][0] - front[i][0])) for i in range(len(L)))
    print(f"右向きでいちばん動く目印: {sym:.1f}px")
    for k in B["forms"]:
        ar, w0, w1 = grid_stats(B, k)
        ok = ar > 0.4 and w0 > 0.55 and w1 < 1.6
        bad += not ok
        print(f"網 {k}: 升の面積の比の最小 {ar:.2f}(0.4 より上)・升の幅の比 {w0:.2f}〜{w1:.2f}(0.55〜1.6){'' if ok else ' ← 外れ'}")
    # すき間: 体の層だけを描いた絵で、細いひび(幅 8px までのすき間。絵の外へつながっていても数える)を数え、正面より増えた分を見る
    from scipy import ndimage as ndi
    y0 = src["box"][1]
    crack = {k: (ndi.binary_closing(m, iterations=4) & ~m)[y0:-6, 6:-6] for k, m in shots.items()}
    base = int(crack["front"].sum())
    for name in ("turn", "other"):
        n = int(crack[name].sum()) - base
        ok = n <= src.get("holeMax", 150)
        bad += not ok
        ys, xs = np.nonzero(crack[name] & ~ndi.binary_dilation(crack["front"], iterations=25))
        where = f"(新しい所: x {xs.min() + 6}〜{xs.max() + 6}・y {ys.min() + y0}〜{ys.max() + y0}・{len(xs)} 点)" if len(xs) else ""
        print(f"すき間 {name}: 体の層の細いひび {n:+d} 点(正面 {base} 点から。合格 +{src.get('holeMax', 150)} 点まで){where}{'' if ok else ' ← 外れ'}")
    sys.exit(1 if bad else 0)


def cmd_sheet(a):
    from PIL import Image, ImageDraw
    d, src = load(a.model)
    kf_cdp.MODEL = f"models/{a.model}/"
    key = src["ref"]["key"]
    ax = int(key.split(",")[0])
    L, P, D, _, _ = measure(src)

    async def run():
        out = {}
        async with kf_cdp.Page() as pg:
            for tag, rev in ([("前", a.before)] if a.before else []) + [("後", None)]:
                await pg.puppet("body_" + tag, rev=rev)
                for name, v in [("正面", 0), ("右", ax), ("左", -ax)]:
                    await pg.pose("body_" + tag, {"angleX": v})
                    out[tag, name] = (await pg.shot("body_" + tag)).convert("RGB")
        return out
    shots = asyncio.run(run())
    sx, sy, ox, oy = src["map"]
    refs = []
    for kind, f in (("a", src["ref"]["front"]), ("b", src["ref"]["turned"])):
        im = Image.open(ROOT / f).convert("RGB")
        w, h = round(im.width * sx), round(im.height * sy)
        cv = Image.new("RGB", (960, 960), "white")
        cv.paste(im.resize((w, h)), (round(ox), round(oy)))
        dr = ImageDraw.Draw(cv)
        for l in src["landmarks"]:
            x, y = to_model(src, l[kind])
            dr.ellipse([x - 4, y - 4, x + 4, y + 4], outline=(255, 0, 0), width=2)
        refs.append(cv)
    tags = [t for t in ("前", "後") if (t, "正面") in shots]
    cell = 480
    W = cell * 3
    sheet = Image.new("RGB", (W, cell * (1 + len(tags))), "white")
    sheet.paste(refs[0].resize((cell, cell)), (0, 0)); sheet.paste(refs[1].resize((cell, cell)), (cell, 0))
    dr = ImageDraw.Draw(sheet)
    dr.text((cell * 2 + 10, 10), "top: reference (body front / body turned). red = landmarks", fill=(0, 0, 0))
    for r, t in enumerate(tags):
        for c, name in enumerate(("左", "正面", "右")):
            im = shots[t, name].resize((cell, cell))
            if t == "後" and name != "正面":
                dd = ImageDraw.Draw(im)
                for i in range(len(L)):
                    x, y = P[i] * cell / 960
                    dd.ellipse([x - 2, y - 2, x + 2, y + 2], outline=(255, 0, 0))
            sheet.paste(im, (c * cell, (r + 1) * cell))
        dr.text((6, (r + 1) * cell + 6), "before" if t == "前" else "after", fill=(255, 0, 0))
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    sheet.save(a.out)
    print("書いた:", a.out)


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    for n in ("build", "check", "sheet"):
        p = sub.add_parser(n)
        p.add_argument("--model", default="ai4")
        if n == "sheet":
            p.add_argument("--out", required=True)
            p.add_argument("--before")
    a = ap.parse_args()
    {"build": cmd_build, "check": cmd_check, "sheet": cmd_sheet}[a.cmd](a)


if __name__ == "__main__":
    main()
