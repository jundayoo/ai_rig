"""体のデフォーマ(体の向き bodyX を動かした時に、服・紐・肩・首の付け根が体ごと回って見える動き)を、見本から作る道具。
体の向きは首の向きとは別のパラメータ(首を振っても体は回らない)。

元 = models/<キャラ>/body.src.json(見本 2 枚・目印の組・回す角度)。作る物 = models/<キャラ>/body.json(rig.json の "bodyWarp": "body.json")。
考え方(キャラに依らない):
- 体は「奥行きのある立体」として、首の軸のまわりに回す。1 枚の絵を横へずらすのではない
  横: x' = (x − 真ん中)·cosθ + 奥行き·sinθ(手前にある物ほど、向く方へ大きく動く。軸より後ろの物 = フードの後ろ側は逆へ動く)
  遠近(手前に来た側が大きくなる)は入れない。見本の絵に無い(左右の袖の横の動きの和がほぼ 0 = 手前も奥も同じ大きさ)
- 奥行きは見本から測る。見本は「頭は同じまま、体だけ大きく回した絵」を 1 枚作る(Codex の無料生成)。頭が同じ位置なので、体の目印の横の動きから
  奥行き = (横の動き + (1 − cos φ)·(x − 真ん中)) ÷ sin φ(φ = 見本の体の角度 refAngle)が出る。左右の目印はならして、左右対称の奥行きの地図にする
- 見本の動きをそのまま何割かに縮めて使わない(大きく回した絵は、体の両側が一緒に内へ寄る。小さい角度ではその寄りはほとんど無く、
  輪郭はほぼ動かずに表の面だけが滑る。縮めて使うと両側が一緒に寄るだけの「ペラペラ」な動きになる。F40)
- 縦の動きは入れない(vertical 0)。見本では奥の肩とフードが沈むが、それは奥の側が首や髪の陰へ回って隠れる絵で、1 枚の絵を曲げる格子で真似ると
  フードが縦につぶれて見える(F40「横向いたときフードがつぶれてる」)。縦の動きを使う道具は残してある(vertical・sink_map)
- 軸より後ろ(フードの後ろ側)の奥行きは控えめに(backScale)。前と後ろが逆へ動くと、奥の側のフードの裏地の帯が横につぶれる
- あごの下の首は、首の層が頭について行くので動かない(体の格子は首の付け根だけを動かす)。見本より下は、いちばん下の行と同じだけ動かす(格子の箱の外 = 端と同じ)

- 回す軸は首の真ん中に置く(axisDepth = 首の付け根の前の奥行き − 首の幅の半分)。見本の絵は軸がもっと後ろ(背骨のあたり)で、そのまま使うと、襟も首の付け根もフードも
  ほぼ全部が同じ向きへ動いて、首が傾き、首のまわりに立体感が出ない(F40)。軸を首に置くと、首は動かず、襟は向く方へ、フードの後ろ側は逆へ = 首のまわりで輪が回る
- 腕は丸い筒として奥行きを足す(arm)。体を回すと、袖の模様が筒の上を滑る
- 体の前後(bodyY。反る +・かがむ −。body.src.json に pitchDeg がある時だけ作る): 同じ奥行きの地図を、首の付け根を通る横の軸のまわりに倒す。
  縦: dy = (y − pitchY)(cos t − 1) − (奥行き − 軸の奥行き)·sin t(手前の襟・胸・鎖骨は反ると上へ、軸より後ろのフードは下へ。横は動かさない)
  見本は「頭は同じまま、体だけ後ろへ反らせた絵」(pitchRef)。横の見本から測った奥行きの地図が、反った見本の縦の動きも説明できる事を check で見る(ai4 は差の中央値 1.8px)
  軸より後ろの動きは控えめに(pitchBack)。前と後ろが逆へ動くので、そのままだとフードの輪が縦につぶれる

使い方(R = uv run -q --with websockets --with pillow --with numpy --with scipy python):
  R tools/kf_body.py build  [--model ai4]          # body.json を書く(測った奥行きの表も出す)
  R tools/kf_body.py check  [--model ai4]          # 見本との差(見本と同じ角度まで回した式 − 見本)・格子の誤差・網の折り返しと伸び縮み・正面が動かない・すき間。外れ = 終了コード 1
  R tools/kf_body.py sheet --out 絵 [--before 版]   # 見本 2 枚と、前 / 後の 正面・右・左 を並べる
  R tools/kf_body.py depth --out 絵 [--model ai4]   # 奥行きの地図を絵で出す(青 = 奥・赤 = 手前・線 = 奥行き 20 ごと・マゼンタ = 奥行きが急に変わる所。数字だけでは、首の横の段に気づけなかった)
  R tools/kf_body.py sway   [--model ai4]          # 体を動かした時に、紐(springs の bodyDrive)が遅れて揺れるか。外れ = 終了コード 1
"""
import argparse, asyncio, json, math, sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import kf_cdp

ROOT = Path(__file__).resolve().parents[1]


def load(model):
    d = ROOT / "models" / model
    src = json.loads((d / "body.src.json").read_text())
    src["_model"] = model
    return d, src


def to_model(src, p):
    sx, sy, ox, oy = src["map"]
    return [p[0] * sx + ox, p[1] * sy + oy]


def measure(src):
    """目印の組 → キャラの座標での位置 P、見本での横・縦の動き D、目印ごとの奥行き Z(見本の角度 refAngle から)"""
    sx, sy, _, _ = src["map"]
    L = [l for l in src["landmarks"]]
    P = np.array([to_model(src, l["a"]) for l in L])
    D = np.array([[(l["b"][0] - l["a"][0]) * sx, (l["b"][1] - l["a"][1]) * sy] for l in L])
    phi = math.radians(src["refAngle"])
    Z = (D[:, 0] + (1 - math.cos(phi)) * (P[:, 0] - src["center"])) / math.sin(phi)
    return L, P, D, Z


def depth_map(src):
    """(x, y) → 奥行き(手前 +。首の軸 = 0)。目印の奥行きを、真ん中からの距離 |x − 真ん中| と高さでなめらかにつなぐ(左右の目印はならされる)"""
    from scipy.interpolate import RBFInterpolator
    L, P, D, Z = measure(src)
    cx = src["center"]
    # 左右の組(名前の終わりが「 左」「 右」)は 1 点にならす(見本の左右の違い = 描き直しの揺れを、奥行きの段にしない)
    pts, val, done = [], [], set()
    for i, l in enumerate(L):
        if l.get("noDepth") or i in done:
            continue
        j = next((j for j, m in enumerate(L) if l["name"].endswith(" 左") and m["name"] == l["name"][:-1] + "右" and not m.get("noDepth")), None)
        if j is None:
            pts.append([abs(P[i, 0] - cx), P[i, 1]]); val.append(Z[i])
        else:
            done.add(j)
            pts.append([(abs(P[i, 0] - cx) + abs(P[j, 0] - cx)) / 2, (P[i, 1] + P[j, 1]) / 2]); val.append((Z[i] + Z[j]) / 2)
    for x, y, z in src.get("depth", []):          # 見本で読めない所の奥行き(手で置く): [x, y, 奥行き]
        pts.append([abs(x - cx), y]); val.append(z)
    rbf = RBFInterpolator(np.array(pts, float), np.array(val, float), kernel="thin_plate_spline", smoothing=src.get("smooth", 20))
    box = src["box"]

    back = src.get("backScale", 1)          # 軸より後ろ(奥行き −)に掛ける倍率。1 = 見本のまま

    # 腕の丸み(arm): 腕を、肩 → 肘 → 手首の線を軸にした丸い筒として、奥行きを足す(筒の真ん中がいちばん手前)。
    # 体を回すと、袖の模様が筒の上を滑る(輪郭はほぼ動かず、模様だけが向く方へ寄る)。足さないと、腕が板のように体と一緒にずれるだけになる(F40「腕がペラペラ」)
    arm = src.get("arm")
    axis = None
    if arm:
        J = json.loads((ROOT / "models" / src["_model"] / "rig.json").read_text())["arms"]["r"]
        axis = [(J[k][1], abs(J[k][0] - cx)) for k in ("shoulder", "elbow", "wrist")]          # (高さ, 真ん中からの距離)

    def arm_bump(x, y):
        if not axis:
            return 0.0
        y0 = axis[0][0]
        if y <= y0:
            ax_d, f = axis[0][1], max(0.0, 1 - (y0 - y) / arm["fadeTop"])          # 肩より上は、肩の丸みへ向けて消す
        else:
            f = 1.0
            ax_d = float(np.interp(y, [a[0] for a in axis], [a[1] for a in axis]))
        dd = (abs(x - cx) - ax_d) / arm["radius"]
        return arm["depth"] * f * max(0.0, 1 - dd * dd)          # 山なりの形(本物の筒の形 √(1 − d²) は端の傾きが急で、端の絵がつぶれる)

    def z(x, y):
        xx = min(max(x, box[0]), box[2])
        v = float(rbf([[abs(xx - cx), min(max(y, box[1]), src.get("dataBottom", box[3]))]])[0])
        return (v * back if v < 0 else v) + arm_bump(xx, min(max(y, box[1]), box[3]))
    return z, (L, P, D, Z)


def lift_of(src, L, D):
    """全体の持ち上がり(lift の目印の縦の動きの中央値)。描き直しの揺れとして、縦の動きから引く"""
    return float(np.median([D[i, 1] for i, l in enumerate(L) if l.get("lift")]))


def sink_map(src):
    """(x, y) → 見本の角度まで右へ回した時の縦の動き(全体の持ち上がりを引いた残り。奥の肩とフードが沈む)"""
    from scipy.interpolate import RBFInterpolator
    L, P, D, Z = measure(src)
    lift = lift_of(src, L, D)
    idx = [i for i, l in enumerate(L) if not l.get("noDy")]
    pts = [list(P[i]) for i in idx] + [e[:2] for e in src.get("still", [])]
    val = [D[i, 1] - lift for i in idx] + [0.0] * len(src.get("still", []))
    rbf = RBFInterpolator(np.array(pts, float), np.array(val, float), kernel="thin_plate_spline", smoothing=src.get("smoothY", 5))
    box = src["box"]
    return lambda x, y: float(rbf([[min(max(x, box[0]), box[2]), min(max(y, box[1]), src.get("dataBottom", box[3]))]])[0])


def rotate(src, x, y, z, deg, sink=0.0):
    """奥行き z の点 (x, y) を、体を deg 度回した時のずれ [dx, dy](右向き = +)。
    縦 = 見本の縦の動き sink(見本の角度の時の値)を、sin の比で縮める"""
    t = math.radians(deg)
    cx, cam = src["center"], src.get("camera")
    dy = sink * abs(math.sin(t)) / math.sin(math.radians(src["refAngle"])) * src.get("vertical", 1)
    z = z - src.get("axisDepth", 0)          # 回す軸の奥行き(首の真ん中)。軸の上の物は動かず、軸より前は向く方へ、後ろは逆へ動く
    X = (x - cx) * math.cos(t) + z * math.sin(t)
    if not cam:
        return cx + X - x, dy
    # 遠近(camera がある時だけ): 回って手前に来た側は大きく・下がり、奥へ行った側は小さく・上がる。正面(deg 0)では倍率 1
    Zr = -(x - cx) * math.sin(t) + z * math.cos(t)
    m = (cam["dist"] - z) / (cam["dist"] - Zr)
    return cx + X * m - x, dy + (y - cam["y"]) * (m - 1)


def pitch(src, x, y, z, deg):
    """奥行き z の点を、体を前後に deg 度倒した時の縦のずれ(+ = 反る = 上を向く時の体。首の付け根の高さ pitchY を通る横の軸のまわり)。
    手前の物(襟の先・胸)は反ると上へ、軸より後ろの物(フードの後ろ側)は下へ動く。横は動かない"""
    t = math.radians(deg)
    z = z - src.get("pitchDepth", src.get("axisDepth", 0))          # 倒す軸の奥行き(既定 = 横に回す軸と同じ = 首の真ん中)
    if z < 0:
        z *= src.get("pitchBack", 1)          # 軸より後ろ(フードの後ろ側)の縦の動きに掛ける倍率。前は上へ・後ろは下へと逆に動くので、そのままだとフードの輪が縦につぶれる
    return (y - src["pitchY"]) * (math.cos(t) - 1) - z * math.sin(t)


def shift_fn(src):
    """(x, y, deg) → ずれ [dx, dy]。左向き(deg < 0)の縦は、右向きの裏返し"""
    zf, M = depth_map(src)
    sf = sink_map(src)
    cx = src["center"]

    fade = src.get("bottomFade")          # [y0, y1]: 縦の動きを y0 から弱めて y1(絵の下の端)で 0 に。下の端が持ち上がって、絵の無い所が見えるのを防ぐ

    def f(x, y, deg):
        dx, dy = rotate(src, x, min(y, src.get("dataBottom", y)), zf(x, y), deg, sf(x if deg >= 0 else 2 * cx - x, y))
        if fade:
            dy *= min(1, max(0, (fade[1] - y) / (fade[1] - fade[0])))
        return dx, dy

    def fp(x, y, deg):
        """体を前後に倒した時のずれ [0, dy]"""
        yy = min(y, src.get("dataBottom", y))
        dy = pitch(src, x, yy, zf(x, y), deg)
        if fade:
            dy *= min(1, max(0, (fade[1] - y) / (fade[1] - fade[0])))
        return 0.0, dy
    f.pitch = fp
    return f, zf, M


def cmd_build(a):
    d, src = load(a.model)
    f, zf, (L, P, D, Z) = shift_fn(src)
    box, cols, rows, deg = src["box"], src["cols"], src["rows"], src["turnDeg"]
    forms = {}
    key = src["ref"]["key"]
    other = ",".join(str(-int(v)) if n == 0 else v for n, v in enumerate(key.split(",")))
    for k, sign in ((key, 1), (other, -1)):
        F = []
        for j in range(rows + 1):
            for i in range(cols + 1):
                x = box[0] + (box[2] - box[0]) * i / cols
                y = box[1] + (box[3] - box[1]) * j / rows
                dx, dy = f(x, y, sign * deg)
                F += [round(dx, 2), round(dy, 2)]
        forms[k] = F
    # 体の前後(pitchDeg がある時): 縦のキー "0,1"(反る)・"0,-1"(かがむ)
    if src.get("pitchDeg"):
        for k, sign in (("0,1", 1), ("0,-1", -1)):
            F = []
            for j in range(rows + 1):
                for i in range(cols + 1):
                    x = box[0] + (box[2] - box[0]) * i / cols
                    y = box[1] + (box[3] - box[1]) * j / rows
                    dx, dy = f.pitch(x, y, sign * src["pitchDeg"])
                    F += [round(dx, 2), round(dy, 2)]
            forms[k] = F
    out = {
        "_doc": "体のデフォーマ。tools/kf_body.py build が body.src.json から書く(手で直さない)。forms のキー = 体の向き(パラメータ bodyX。首の向きとは別)が ±1 の時の、格子の点のずれ [dx, dy, …](行ごとに左から)。箱の外の点は、いちばん近い端と同じだけ動く",
        "box": box, "cols": cols, "rows": rows, "gain": 1, "lag": src.get("lag"),
        "forms": forms,
        "measured": {"_doc": "見本から測った数字(キャラの座標の px)。目印ごとの [見本での横の動き, そこから出した奥行き]", "refAngle": src["refAngle"], "turnDeg": deg,
                     "landmarks": {l["name"]: [round(float(D[i, 0]), 1), round(float(Z[i]), 1)] for i, l in enumerate(L)}},
    }
    (d / "body.json").write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n")
    print(f"書いた: {d / 'body.json'}(格子 {cols}×{rows}・体を回す角度 {deg} 度)・捨てた全体の持ち上がり {lift_of(src, L, D):+.1f}px")
    print("目印(キャラの座標)・見本での横の動き・奥行き(目印 → ならした地図)・右向きで動かす量 px:")
    for i, l in enumerate(L):
        z = zf(P[i, 0], P[i, 1])
        dx, dy = f(P[i, 0], P[i, 1], deg)
        print(f"  {l['name']:<16} ({P[i, 0]:5.0f},{P[i, 1]:5.0f})  見本 {D[i, 0]:+7.1f}  奥行き {Z[i]:+7.1f} → {z:+7.1f}{'(使わない)' if l.get('noDepth') else ''}  動かす量 {dx:+6.1f},{dy:+5.1f}")


def grid_stats(B, *keys):
    """網の折り返し(升の面積の比の最小)と、横の伸び縮み(升の幅の比の最小・最大)、縦の伸び縮み(升の高さの比の最小・最大)。キーを 2 つ渡すと、その 2 つを足した形(斜め = 回す + 倒す)"""
    box, cols, rows = B["box"], B["cols"], B["rows"]
    F = sum(np.array(B["forms"][k]).reshape(rows + 1, cols + 1, 2) for k in keys) * B.get("gain", 1)
    xs = np.linspace(box[0], box[2], cols + 1); ys = np.linspace(box[1], box[3], rows + 1)
    X = xs[None, :] + F[:, :, 0]; Y = ys[:, None] + F[:, :, 1]
    w = (X[:, 1:] - X[:, :-1]) / (xs[1] - xs[0])
    area = ((X[:-1, 1:] - X[:-1, :-1]) * (Y[1:, :-1] - Y[:-1, :-1]) - (X[1:, :-1] - X[:-1, :-1]) * (Y[:-1, 1:] - Y[:-1, :-1])) / ((xs[1] - xs[0]) * (ys[1] - ys[0]))
    h = (Y[1:, :] - Y[:-1, :]) / (ys[1] - ys[0])
    return float(area.min()), float(w.min()), float(w.max()), float(h.min()), float(h.max())


def cmd_check(a):
    d, src = load(a.model)
    kf_cdp.MODEL = f"models/{a.model}/"
    B = json.loads((d / "body.json").read_text())
    f, zf, (L, P, D, Z) = shift_fn(src)
    key = src["ref"]["key"]
    ax = int(key.split(",")[0])
    bad = 0

    async def run():
        async with kf_cdp.Page() as pg:
            await pg.puppet("body")
            layer = src.get("checkLayer", "topwear")
            items = [[layer, float(p[0]), float(p[1])] for p in P]
            front = await pg.points("body", items, {})
            turn = await pg.points("body", items, {"bodyX": ax})
            other = await pg.points("body", items, {"bodyX": -ax})
            # 体の層(roles / layers で deformer のある層 = 体の木の子と、deformers._plus で体の動きのキーを持つデフォーマの層 = 首)だけを描いて、絵のある所を取る
            rig = json.loads((d / "rig.json").read_text())
            plus = rig.get("deformers", {}).get("_plus", {}); cub = json.loads((d / rig["cubism"]).read_text())["parts"] if isinstance(rig.get("cubism"), str) else {}
            names = [n for n, l in rig["layers"].items() if {**rig["roles"].get(l.get("role"), {}), **l}.get("deformer")] + [n for n, pc in cub.items() if pc.get("deformer") in plus]
            only = ("for(const L of p.layers){if(L.meta.__v===undefined){L.meta.__v=L.meta.visible;L.meta.__o=L.meta.opacity}"
                    "const on=%s.includes(L.name);L.meta.visible=L.meta.__v&&on;L.meta.opacity=on?L.meta.__o:0}" % json.dumps(names))
            shots = {}
            for name, v in [("front", 0), ("turn", ax), ("other", -ax)]:
                await pg.pose("body", {"bodyX": v}, pre=only)
                shots[name] = np.asarray((await pg.shot("body", bg=(0, 0, 0, 0))).convert("RGBA"))[:, :, 3] >= 128
            # 首のつなぎ目: 首の層の縁と、その下の体の肌(首の横の影のあたり)が、同じだけ動くか
            join = None
            if src.get("neckJoin"):
                jn = [["neck", x, y] for x, y in src["neckJoin"]]; jt = [[layer, x, y] for x, y in src["neckJoin"]]
                vals = []
                for v in (ax, -ax):
                    n0, n1 = await pg.points("body", jn, {}), await pg.points("body", jn, {"bodyX": v})
                    t0, t1 = await pg.points("body", jt, {}), await pg.points("body", jt, {"bodyX": v})
                    vals.append([(n1[i][0] - n0[i][0]) - (t1[i][0] - t0[i][0]) for i in range(len(jn))])
                join = vals
            # 腕の遠近(rig.json の body.armTurn)を入れたせいで、肩とフードのまわりの輪郭の外へはみ出した点(影のように見える)
            over = None
            if rig.get("body", {}).get("armTurn") and rig.get("arms"):
                y1 = int(rig["arms"]["r"]["shoulder"][1])
                over = []
                for v in (ax, -ax):
                    await pg.pose("body", {"bodyX": v})
                    on = np.asarray((await pg.shot("body", bg=(0, 0, 0, 0))).convert("RGBA"))[:, :, 3]
                    await pg.ev("(()=>{const p=" + pg._p("body") + ";p.__at=p.rig.body.armTurn;p.rig.body.armTurn=null})()")
                    off = np.asarray((await pg.shot("body", bg=(0, 0, 0, 0))).convert("RGBA"))[:, :, 3]
                    await pg.ev("(()=>{const p=" + pg._p("body") + ";p.rig.body.armTurn=p.__at})()")
                    over.append(int(((on > 40) & (off < 10))[src["box"][1]:y1].sum()))
            # 体の前後(pitchDeg がある時): 反る(bodyY +1)・かがむ(−1)の点の動き、体の層だけの絵、首のつなぎ目の縦のずれ
            pit = None
            if src.get("pitchDeg"):
                pit = {"pts": [await pg.points("body", items, {"bodyY": v}) for v in (1, -1)], "join": []}
                for name, v in [("back", 1), ("fwd", -1)]:
                    await pg.pose("body", {"bodyY": v}, pre=only)
                    shots[name] = np.asarray((await pg.shot("body", bg=(0, 0, 0, 0))).convert("RGBA"))[:, :, 3] >= 128
                if src.get("neckJoin"):
                    for v in (1, -1):
                        n0, n1 = await pg.points("body", jn, {}), await pg.points("body", jn, {"bodyY": v})
                        t0, t1 = await pg.points("body", jt, {}), await pg.points("body", jt, {"bodyY": v})
                        pit["join"].append([(n1[i][1] - n0[i][1]) - (t1[i][1] - t0[i][1]) for i in range(len(jn))])
            return front, turn, other, shots, join, over, pit
    front, turn, other, shots, join, over, pit = asyncio.run(run())
    # (1) 見本との差: 式を見本と同じ角度(refAngle)まで回した時の横の動き − 見本の横の動き(奥行きの地図が見本を説明できているか)
    print(f"見本との差(体を {src['refAngle']} 度まで回した式の横の動き − 見本の横の動き。px。左右をならした地図なので、見本の左右の違いの分は残る):")
    # 回す軸の置き場所(axisDepth)は、体の全部を同じだけ横へずらすのと同じなので、差の中央値(全体のずれ)を引いてから比べる
    mxs = [f(P[i, 0], P[i, 1], src["refAngle"])[0] for i in range(len(L))]
    off = float(np.median([mxs[i] - D[i, 0] for i, l in enumerate(L) if not l.get("noDepth")]))
    errs = []
    for i, l in enumerate(L):
        e = mxs[i] - off - D[i, 0]
        if not l.get("noDepth"):
            errs.append(abs(e))
        print(f"  {l['name']:<16} 見本 {D[i, 0]:+7.1f}  式 {mxs[i] - off:+7.1f}  差 {e:+6.1f}{'(使わない)' if l.get('noDepth') else ''}")
    med, tol = float(np.median(errs)), src.get("tol", 15)
    ok = med <= tol
    bad += not ok
    print(f"→ 差の中央値 {med:.1f}px・最大 {max(errs):.1f}px(合格: 中央値 {tol}px まで。全体のずれ {off:+.1f}px は引いた = 回す軸の置き場所の分){'' if ok else ' ← 外れ'}")
    # (2) 格子の誤差: 本物のパペットが動かした量 − 式(turnDeg)
    ge, gname = 0, ""
    for i, l in enumerate(L):
        wx, wy = f(P[i, 0], P[i, 1], src["turnDeg"])
        e = max(abs(turn[i][0] - front[i][0] - wx), abs(turn[i][1] - front[i][1] - wy))
        if e > ge:
            ge, gname = e, l["name"]
    ok = ge <= 1.5
    bad += not ok
    print(f"格子の誤差(パペットが動かした量 − 式。目印の所でいちばん大きい値): {ge:.2f}px({gname}。合格 1.5px まで){'' if ok else ' ← 外れ'}")
    fr = max(abs(front[i][0] - P[i, 0]) + abs(front[i][1] - P[i, 1]) for i in range(len(L)))
    ok = fr < 0.01
    bad += not ok
    print(f"正面で動いた量(0 のはず): {fr:.3f}px{'' if ok else ' ← 外れ'}")
    mv = [(turn[i][0] - front[i][0], turn[i][1] - front[i][1]) for i in range(len(L))]
    print(f"右向きの動き: 横 {min(m[0] for m in mv):+.1f}〜{max(m[0] for m in mv):+.1f}px(向く方 + と逆 − の両方があること)・縦 {min(m[1] for m in mv):+.1f}〜{max(m[1] for m in mv):+.1f}px")
    ok = min(m[0] for m in mv) < -1 and max(m[0] for m in mv) > 1
    bad += not ok
    if not ok:
        print("  ← 外れ(全部が同じ向きに動いている = 1 枚の紙がずれるだけ)")
    for k in B["forms"]:
        ar, w0, w1, h0, h1 = grid_stats(B, k)
        if k.startswith("0,"):          # 前後に倒す形: 横には動かさない。縦の伸び縮みは、横に回す形の幅と同じ幅まで
            ok = ar > 0.4 and w0 > 0.99 and w1 < 1.01 and h0 > 0.55 and h1 < 1.6
            print(f"網 {k}(前後): 升の面積の比の最小 {ar:.2f}(0.4 より上)・升の幅の比 {w0:.2f}〜{w1:.2f}(横には動かさない)・升の高さの比 {h0:.2f}〜{h1:.2f}(0.55〜1.6){'' if ok else ' ← 外れ'}")
        else:
            ok = ar > 0.4 and w0 > 0.55 and w1 < 1.6 and h0 > 0.9 and h1 < 1.1
            print(f"網 {k}: 升の面積の比の最小 {ar:.2f}(0.4 より上)・升の幅の比 {w0:.2f}〜{w1:.2f}(0.55〜1.6)・升の高さの比 {h0:.2f}〜{h1:.2f}(0.9〜1.1。縦につぶさない){'' if ok else ' ← 外れ'}")
        bad += not ok
    if pit:
        # 斜め(回す + 倒す を同時に): 網が折り返さない
        ars = {f"{kx}+{ky}": grid_stats(B, kx, ky)[0] for kx in ("1,0", "-1,0") for ky in ("0,1", "0,-1")}
        ok = min(ars.values()) > 0.4
        bad += not ok
        print("網 斜め(回す + 倒す): 升の面積の比の最小 " + "・".join(f"{k} {v:.2f}" for k, v in ars.items()) + f"(0.4 より上){'' if ok else ' ← 外れ'}")
        # 見本との差(反った見本): 式を見本の角度まで倒した時の縦の動き − 見本の縦の動き。倒す軸の奥行きの違いは全部を同じだけ縦へずらすので、差の中央値を引く
        R = src.get("pitchRef")
        if R:
            sx, sy, _, _ = src["map"]
            PP = [to_model(src, l["a"]) for l in R["landmarks"]]
            DY = [(l["b"][1] - l["a"][1]) * sy for l in R["landmarks"]]
            keep = dict(src); keep["pitchBack"] = 1
            MY = [pitch(keep, x, y, zf(x, y), R["angle"]) for x, y in PP]
            off = float(np.median([m - v for m, v in zip(MY, DY)]))
            print(f"見本との差・前後(体を {R['angle']} 度まで反らせた式の縦の動き − 反った見本の縦の動き。px):")
            errs = []
            for l, m, v in zip(R["landmarks"], MY, DY):
                errs.append(abs(m - off - v))
                print(f"  {l['name']:<16} 見本 {v:+7.1f}  式 {m - off:+7.1f}  差 {m - off - v:+6.1f}")
            med, tol = float(np.median(errs)), src.get("tol", 15)
            ok = med <= tol
            bad += not ok
            print(f"→ 差の中央値 {med:.1f}px・最大 {max(errs):.1f}px(合格: 中央値 {tol}px まで。全体のずれ {off:+.1f}px は引いた = 倒す軸の置き場所の分){'' if ok else ' ← 外れ'}")
        ge, gname = 0, ""
        for sign, pts in zip((1, -1), pit["pts"]):
            for i, l in enumerate(L):
                wx, wy = f.pitch(P[i, 0], P[i, 1], sign * src["pitchDeg"])
                e = max(abs(pts[i][0] - front[i][0] - wx), abs(pts[i][1] - front[i][1] - wy))
                if e > ge:
                    ge, gname = e, l["name"]
        ok = ge <= 1.5
        bad += not ok
        print(f"格子の誤差・前後(パペットが動かした量 − 式): {ge:.2f}px({gname}。合格 1.5px まで){'' if ok else ' ← 外れ'}")
        G = np.array(B["forms"]["0,1"]).reshape(-1, 2)
        up, down, side = float(G[:, 1].min()), float(G[:, 1].max()), float(np.abs(G[:, 0]).max())
        ok = up < -1 and down > 1 and side < 0.01
        bad += not ok
        print(f"反った時の動き(格子の全部の点): 縦 {up:+.1f}〜{down:+.1f}px(手前は上 −、後ろは下 + の両方があること)・横 {side:.2f}px(0 のはず){'' if ok else ' ← 外れ(全部が同じ向き = 1 枚の紙がずれるだけ)'}")
        if pit["join"]:
            worst = max(abs(v) for row in pit["join"] for v in row)
            ok = worst <= 2.5
            bad += not ok
            print(f"首のつなぎ目・前後(首の層の縁 − その下の体の肌 の縦のずれ。反る / かがむ): いちばん大きいずれ {worst:.1f}px(合格 2.5px まで){'' if ok else ' ← 外れ'}")
    if join:
        worst = max(abs(v) for row in join for v in row)
        ok = worst <= 2.5
        bad += not ok
        print(f"首のつなぎ目(首の層の縁 − その下の体の肌 の横のずれ。体を左右に振り切った時): いちばん大きいずれ {worst:.1f}px(合格 2.5px まで。大きいと、首の線と肩の肌の間に段ができる){'' if ok else ' ← 外れ'}")
    if over is not None:
        ok = max(over) <= 20
        bad += not ok
        print(f"腕の遠近のはみ出し(肩より上で、腕を大きくしたせいで輪郭の外へ出た点。右向き / 左向き): {over[0]} / {over[1]} 点(合格 20 点まで。出ると、フードと腕に影のような縁が付く){'' if ok else ' ← 外れ'}")
    # すき間: 体の層だけを描いた絵で、細いひび(幅 8px までのすき間。絵の外へつながっていても数える)を数え、正面より増えた分を見る
    from scipy import ndimage as ndi
    y0 = src["box"][1]
    crack = {k: (ndi.binary_closing(m, iterations=4) & ~m)[y0:-6, 6:-6] for k, m in shots.items()}
    base = int(crack["front"].sum())
    # 正面からある細いすき間(腕と胴の間など)は体と一緒に動くので、そのまわり(45px)は数えない。合否は「新しい所にできたひび」の点の数
    near = ndi.binary_dilation(crack["front"], iterations=45)
    for name in [k for k in ("turn", "other", "back", "fwd") if k in crack]:
        new = crack[name] & ~near
        n = int(new.sum())
        ok = n <= src.get("holeMax", 150)
        bad += not ok
        ys, xs = np.nonzero(new)
        where = f"(x {xs.min() + 6}〜{xs.max() + 6}・y {ys.min() + y0}〜{ys.max() + y0})" if n else ""
        print(f"すき間 {name}: 体の層の、新しい所にできた細いひび {n} 点{where}(合格 {src.get('holeMax', 150)} 点まで。細いすき間の合計は 正面 {base} → {int(crack[name].sum())} 点){'' if ok else ' ← 外れ'}")
    sys.exit(1 if bad else 0)


def cmd_sheet(a):
    from PIL import Image, ImageDraw
    d, src = load(a.model)
    kf_cdp.MODEL = f"models/{a.model}/"
    key = src["ref"]["key"]
    ax = int(key.split(",")[0])
    L, P, D, _ = measure(src)

    async def run():
        out = {}
        async with kf_cdp.Page() as pg:
            for tag, rev in ([("前", a.before)] if a.before else []) + [("後", None)]:
                await pg.puppet("body_" + tag, rev=rev)
                for name, v in [("正面", 0), ("右", ax), ("左", -ax)]:
                    await pg.pose("body_" + tag, {"bodyX": v} if tag == "後" or not a.before_head else {"angleX": v})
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


def cmd_depth(a):
    """奥行きの地図を絵で出す。服の絵を薄く敷いて、奥行きを色で重ね、目印(丸)と手で置いた印(四角)に奥行きの数字を書く"""
    from PIL import Image, ImageDraw, ImageFont
    d, src = load(a.model)
    f, zf, (L, P, D, Z) = shift_fn(src)
    model = json.loads((d / "model.json").read_text()); W, H = model["canvas"]["w"], model["canvas"]["h"]
    box = src["box"]; step = 4
    xs = np.arange(box[0], box[2] + 1, step); ys = np.arange(box[1], box[3] + 1, step)
    G = np.array([[zf(float(x), float(y)) for x in xs] for y in ys])
    # 色: 奥(−)= 青、軸 = 白、手前(+)= 赤
    lo, hi = min(-1.0, float(G.min())), max(1.0, float(G.max()))
    t = np.where(G < 0, G / -lo, G / hi)[..., None]
    col = np.where(G[..., None] < 0, 255 + (np.array([40, 90, 255]) - 255) * t, 255 + (np.array([255, 60, 40]) - 255) * t)
    # 奥行き 20 ごとの線と、急に変わる所(1px で 4 より大きく変わる = 隣り合う物の奥行きが大きく違う。格子がつぶれる・段ができる所)
    q = np.floor(G / 20)
    line = np.zeros(G.shape, bool); line[:-1] |= q[:-1] != q[1:]; line[:, :-1] |= q[:, :-1] != q[:, 1:]
    gy, gx = np.gradient(G, step)
    steep = np.hypot(gx, gy) > 4
    col[line] = col[line] * 0.45
    col[steep] = [255, 0, 255]
    img = Image.new("RGB", (W, H), "white")
    for l in model["layers"]:          # 体の絵を薄く敷く(どこの奥行きかが分かるように)
        if l["name"] == src.get("checkLayer", "topwear"):
            im = Image.open(d / l["file"]).convert("RGBA"); img.paste(im, (l["x"], l["y"]), im)
    ov = Image.fromarray(col.clip(0, 255).astype("uint8")).resize((len(xs) * step, len(ys) * step), Image.NEAREST)
    img.paste(Image.blend(img.crop((box[0], box[1], box[0] + ov.width, box[1] + ov.height)), ov, 0.72), (box[0], box[1]))
    dr = ImageDraw.Draw(img); font = ImageFont.truetype("/System/Library/Fonts/Helvetica.ttc", 13)
    for i, l in enumerate(L):
        x, y = P[i]; dr.ellipse([x - 4, y - 4, x + 4, y + 4], outline=(0, 0, 0), fill=(255, 255, 0) if not l.get("noDepth") else (190, 190, 190))
        dr.text((x + 6, y - 7), f"{zf(float(x), float(y)):.0f}", fill=(0, 0, 0), font=font)
    for x, y, z in src.get("depth", []):
        dr.rectangle([x - 4, y - 4, x + 4, y + 4], outline=(0, 0, 0), fill=(0, 255, 120)); dr.text((x + 6, y - 7), f"{z:.0f}", fill=(0, 90, 0), font=font)
    img.crop((box[0], max(0, box[1] - 10), box[2], box[3])).save(a.out)
    sy, sx = np.nonzero(steep)
    where = f"x {xs[sx].min()}〜{xs[sx].max()}・y {ys[sy].min()}〜{ys[sy].max()}" if len(sx) else "なし"
    print(f"奥行きの地図: {a.out}(青 = 奥 {G.min():.0f}・赤 = 手前 {G.max():.0f}・軸 = {src.get('axisDepth', 0)}。線 = 20 ごと。黄色い丸 = 目印・灰色の丸 = 奥行きに使わない目印・緑の四角 = 手で置いた印)")
    print(f"奥行きが急に変わる所(マゼンタ。1px で 4 より大きい): {int(steep.sum()) * step * step} px²・{where}・いちばん急な所 1px で {float(np.hypot(gx, gy).max()):.1f}")


def cmd_sway(a):
    """体を動かした時に、揺れもの(rig.json の springs で bodyDrive がある物 = 紐)が遅れて揺れるか"""
    d, src = load(a.model)
    kf_cdp.MODEL = f"models/{a.model}/"
    rig = json.loads((d / "rig.json").read_text())
    names = [n for n, s in rig["springs"].items() if s.get("bodyDrive")]
    if not names:
        print("bodyDrive のある揺れものが無い(このキャラには紐が無い)"); return
    js = """(()=>{const p=window.__kfq.sw;const N=%s;const on=%s;for(const n of N)p.springs[n].cfg.bodyDrive=on?p.springs[n].cfg.__bd:0;
      const out={};for(const n of N)out[n]=[];const root=[];
      for(let i=0;i<240;i++){p.set('bodyX',i<6?0:1);p.update(1/60);const S=p._frameState();
        root.push(p._bodyShift(p.springs[N[0]].cfg.rootX,p.springs[N[0]].cfg.rootY,S)[0]);for(const n of N)out[n].push(p.springs[n].out)}
      return {out,root}})()"""

    async def run():
        async with kf_cdp.Page() as pg:
            await pg.puppet("sw")
            await pg.ev("(()=>{const p=window.__kfq.sw;for(const n in p.springs)p.springs[n].cfg.__bd=p.springs[n].cfg.bodyDrive;return 1})()")
            res = {}
            for on in (True, False):
                await pg.pose("sw", {})
                res[on] = await pg.ev(js % (json.dumps(names), json.dumps(on)))
            return res
    res = asyncio.run(run())
    root = np.array(res[True]["root"])
    print(f"体の向きを 0 → 1 に一気に動かした時(1/60 秒きざみで 4 秒)。紐の根元の横の動き: {root[-1]:+.1f}px(動き終わるまで {int(np.argmax(np.abs(root) > 0.95 * abs(root[-1])))/60:.2f} 秒)")
    bad = 0
    for n in names:
        o = np.array(res[True][n if False else "out"][n]); off = np.array(res[False]["out"][n])
        i = int(np.argmax(np.abs(o[:90])))
        peak, late, peak_off = o[i], float(np.abs(o[180:]).max()), float(np.abs(off).max())
        back = float(o[i:150].max() if peak < 0 else -o[i:150].min())          # 逆側への揺れ戻り
        ok = abs(peak) >= 8 and peak * root[-1] < 0 and late <= 1.5 and peak_off < 1
        bad += not ok
        print(f"  {n}: 毛先の遅れの最大 {peak:+.1f}px({i/60:.2f} 秒。体と逆向き = 遅れてついて来る)・揺れ戻り {back:+.1f}px・3 秒より後の残り {late:.1f}px / bodyDrive を切ると {peak_off:.1f}px"
              f"(合格: 遅れ 8px 以上・体と逆向き・残り 1.5px まで・切ると 1px 未満){'' if ok else ' ← 外れ'}")
    sys.exit(1 if bad else 0)


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    for n in ("build", "check", "sheet", "sway", "depth"):
        p = sub.add_parser(n)
        p.add_argument("--model", default="ai4")
        if n == "depth": p.add_argument("--out", required=True)
        if n == "sheet":
            p.add_argument("--out", required=True)
            p.add_argument("--before")
            p.add_argument("--before-head", action="store_true", help="前の版は、首の向き(angleX)で体が回る作りだった(bodyX が無い版)")
    a = ap.parse_args()
    {"build": cmd_build, "check": cmd_check, "sheet": cmd_sheet, "sway": cmd_sway, "depth": cmd_depth}[a.cmd](a)


if __name__ == "__main__":
    main()
