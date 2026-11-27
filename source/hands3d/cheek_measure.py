"""ほっぺに手の見本(source/arm_sheet/cheek1/)と あいの身振り(cheekPalm / cheekFinger / cheekBoth)を、同じ物差し(顔の幅 fw)で測って表にする。

  AI_RIG_MODEL=ai6 AI_RIG_TAB=':8820/' uv run -q --with websockets --with pillow --with numpy python source/hands3d/cheek_measure.py [--rev 版:見出し] [--out 表.md] [--sheet 絵.png] [--json 数字.json]
項目(手 1 つごと。両手の案は左右の平均): hand_h 手の高さ・hand_w 手の幅(見えている肌の箱。見本 = 指先 〜 手首のしわ / あい = 手を描いた絵 − 描かない絵 の肌の色の画素)・
  hand_cx 手の箱の真ん中(体の真ん中から外へ)・hand_cy(あごの先から上へ)・tip_y 指先(箱の上の端。あごの先から上へ)・wrist_x・wrist_y 手首(見本 = 読んだ点 / あい = 手首の関節の行き先)。
( )= 見本との差。大きさは %、位置は % と fw の両方(位置は 0 に近い値があるので、fw の差も見る。目安 = ±10% か ±0.05 fw)
"""
import argparse, asyncio, json, os, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
REFDIR = os.path.join(ROOT, "source", "arm_sheet", "cheek1")
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))
import clap_measure as CM  # noqa: E402

NAMES = ["cheekPalm", "cheekFinger", "cheekBoth"]
JPN = {"cheekPalm": "手のひらをほっぺに(案 1)", "cheekFinger": "人差し指をほっぺに(案 2)", "cheekBoth": "両手でほっぺを包む(案 3)"}
ITEMS = ["hand_h", "hand_w", "hand_cx", "hand_cy", "tip_y", "wrist_x", "wrist_y"]
JP = {"hand_h": "手の高さ", "hand_w": "手の幅", "hand_cx": "手の真ん中: 体の真ん中から外へ", "hand_cy": "手の真ん中: あごから上へ", "tip_y": "指先: あごから上へ", "wrist_x": "手首: 体の真ん中から外へ", "wrist_y": "手首: あごから上へ"}
SIZE = ("hand_h", "hand_w")


def derive(fw, cx, chin, hands, wrist):
    out = {k: [] for k in ITEMS}
    for sd, b in hands.items():
        sg = 1 if sd == "l" else -1          # l = 画面の左の手: 外 = 左
        out["hand_h"].append((b[3] - b[1]) / fw); out["hand_w"].append((b[2] - b[0]) / fw)
        out["hand_cx"].append(sg * (cx - (b[0] + b[2]) / 2) / fw); out["hand_cy"].append((chin - (b[1] + b[3]) / 2) / fw)
        out["tip_y"].append((chin - b[1]) / fw)
        out["wrist_x"].append(sg * (cx - wrist[sd][0]) / fw); out["wrist_y"].append((chin - wrist[sd][1]) / fw)
    return {k: round(sum(v) / len(v), 3) for k, v in out.items()}


def measure_ref(name, P):
    q = P[name]
    im = Image.open(os.path.join(REFDIR, q["file"]))
    F = CM.face(im)
    if q.get("fw"):
        F["fw"] = q["fw"]
    return {"t": derive(F["fw"], F["cx"], q["chin"][1], q["hands"], q["wrist"]), "image": im, "face": F, "chin": q["chin"][1]}


def at_up(G):
    v = {}
    for tt, kv in G["keys"]:
        if tt <= G["up"] + 1e-9:
            v.update(kv)
    return v


async def measure_ai(pg, key, rev, P):
    await pg.puppet(key, rev)
    res = {}
    for name in NAMES:
        G = await pg.ev(f"window.__kfq[{json.dumps(key)}].rig.gestures[{json.dumps(name)}]")
        V = at_up(G)
        ex = G.get("expr")
        await pg.pose(key, V, expr=ex)
        a = await pg.shot_view(key, [0, 0, 960, 960], 1.0, (1, 1, 1, 1))
        off = dict(V); off.update(armR_h3d=0, armL_h3d=0, armR_cover=9, armL_cover=9)
        await pg.pose(key, off, expr=ex)
        b = await pg.shot_view(key, [0, 0, 960, 960], 1.0, (1, 1, 1, 1))
        A = np.array(a.convert("RGB")).astype(int)
        d = np.abs(A - np.array(b.convert("RGB")).astype(int)).sum(-1) > 24
        d &= (A[..., 0] > 200) & (A[..., 1] > 150) & (A[..., 0] - A[..., 2] < 90) & (A[..., 0] - A[..., 2] > 12)
        cx, fw, chin = P["ai6_face"]["cx"], P["ai6_face"]["fw"], P["ai6_chin"][1]
        hands, wrist = {}, {}
        sides = [s for s in "rl" if f"arm{s.upper()}_shoulder" in V]
        for s in sides:
            sd = "l" if s == "r" else "r"          # あいの右腕 = 画面の左
            m = np.zeros_like(d)
            if sd == "l":
                m[:, :int(cx) + (200 if len(sides) == 1 else 0)] = d[:, :int(cx) + (200 if len(sides) == 1 else 0)]
            else:
                m[:, int(cx):] = d[:, int(cx):]
            ys, xs = np.nonzero(m)
            hands[sd] = [int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1]
            J = await pg.ev(f"window.__kfq[{json.dumps(key)}].rig.arms[{json.dumps(s)}].wrist")
            wrist[sd] = (await pg.points(key, [[f"hand_open-{s}", *J]], V))[0][:2]
        res[name] = {"t": derive(fw, cx, chin, hands, wrist), "image": a, "face": {"cx": cx, "fw": fw}, "chin": chin, "hands": hands}
    return res


def table(ref, cols):
    L = []
    for name in NAMES:
        L.append(f"### {name}: {JPN[name]}\n")
        L.append("| 項目(顔の幅 fw = 1) | 見本 | " + " | ".join(h for h, _ in cols) + " |")
        L.append("|---|---|" + "---|" * len(cols))
        for k in ITEMS:
            r = ref[name]["t"][k]
            cells = []
            for _, c in cols:
                v = c[name]["t"][k]
                pct = f"{(v - r) / abs(r) * 100:+.0f}%" if abs(r) > 1e-6 else "—"
                cells.append(f"{v}({pct})" if k in SIZE else f"{v}({pct}・{v - r:+.3f} fw)")
            L.append(f"| {JP[k]} | {r} | " + " | ".join(cells) + " |")
        L.append("")
    return "\n".join(L)


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rev", action="append")
    ap.add_argument("--out"); ap.add_argument("--sheet"); ap.add_argument("--json")
    a = ap.parse_args()
    import kf_cdp
    P = json.load(open(os.path.join(REFDIR, "points.json")))
    ref = {n: measure_ref(n, P) for n in NAMES}
    cols = []
    async with kf_cdp.Page() as pg:
        for i, rv in enumerate(a.rev or ["work:寄せた後"]):
            rev, _, head = rv.partition(":")
            cols.append((head or rev, await measure_ai(pg, f"ckm{i}", None if rev == "work" else rev, P)))
    md = table(ref, cols)
    print(md)
    if a.out:
        open(a.out, "w").write(md)
    if a.json:
        json.dump({"見本": {n: ref[n]["t"] for n in NAMES}, **{h: {n: c[n]["t"] for n in NAMES} for h, c in cols}}, open(a.json, "w"), ensure_ascii=False, indent=1)
    if a.sheet:
        font = ImageFont.truetype("/System/Library/Fonts/ヒラギノ角ゴシック W6.ttc", 22)
        W, H = 620, 620
        n = 1 + len(cols)
        sh = Image.new("RGB", (n * W + (n - 1) * 8, 3 * (H + 36)), (255, 255, 255))
        d = ImageDraw.Draw(sh)

        def crop(im, F, chin):          # 顔の幅を 230px に・あごの先を (幅の真ん中, 360) に
            k = 230.0 / F["fw"]
            return im.convert("RGB").transform((W, H), Image.AFFINE, (1 / k, 0, F["cx"] - (W / 2) / k, 0, 1 / k, chin - 360 / k), resample=Image.BICUBIC, fillcolor=(255, 255, 255))
        for r, name in enumerate(NAMES):
            for c, (head, S) in enumerate([("見本", ref)] + cols):
                q = S[name]
                sh.paste(crop(q["image"], q["face"], q["chin"]), (c * (W + 8), r * (H + 36) + 36))
                d.text((c * (W + 8) + 6, r * (H + 36) + 6), f"{head}・{JPN[name]}", fill=(200, 0, 0), font=font)
        sh.save(a.sheet)


if __name__ == "__main__":
    asyncio.run(main())
