"""拍手の見本(source/arm_sheet/clap1/)と あいの拍手を、同じ物差しで測って表にする(じゅんの決まり「見本は数値化して寄せる」)。

  R="uv run -q --with websockets --with pillow --with numpy python"
  AI_RIG_MODEL=ai6 AI_RIG_TAB=':8820/' $R source/hands3d/clap_measure.py [--rev 版 …] [--out 表.md] [--sheet 絵.png] [--json 数字.json]
物差し = 顔の幅 fw(両目の真ん中の高さ + 目と目の間 × 0.45 の行で、体の真ん中を含む肌の続き。見本もあいも同じ式で拾う)。位置は「体の真ん中(両目の真ん中の x)から横・あごの先から下」を fw で割った値。
見本の手・袖口・肘は、20px の方眼を重ねた絵から目で読んだ点(source/arm_sheet/clap1/points.json。±3px)。あいは、手 = 手を描いた絵と描かない絵の差(見えている手の画素)・袖口と肘 = 関節の点の行き先(計算)。
測る項目(左右の平均。見本は左右をそれぞれ読んで平均):
  hand_h 見えている手の高さ(指先 〜 袖口の線)/ hand_w 手 1 つの幅 / hand_cx・hand_cy 手の箱の真ん中(真ん中から外へ・あごから下)/ gap 両手の内側の縁の間
  cuff_x 袖口の真ん中の横の位置(見本 = 読んだ点・あい = 手首の関節の点)・cuff_y 袖口の線 = 見えている手の下の端/ tip_y 指先の高さ(あごから下)/ fore 袖口の真ん中 〜 肘 の見えている長さ / elbow_x・elbow_y 肘 / fore_deg 前腕の向き(真上から外へ何度。90 = 真横)
"""
import argparse, asyncio, json, math, os, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
REFDIR = os.path.join(ROOT, "source", "arm_sheet", "clap1")
ITEMS = ["hand_h", "hand_w", "hand_cx", "hand_cy", "gap", "tip_y", "cuff_x", "cuff_y", "fore", "fore_deg", "elbow_x", "elbow_y"]
JP = {"hand_h": "手の高さ(指先〜袖口)", "hand_w": "手 1 つの幅", "hand_cx": "手の真ん中: 体の真ん中から横", "hand_cy": "手の真ん中: あごから下", "gap": "両手の間のすき間",
      "tip_y": "指先: あごから下", "cuff_x": "袖口の真ん中: 横", "cuff_y": "袖口の線(手の下の端): あごから下", "fore": "前腕の見えている長さ(袖口〜肘)", "fore_deg": "前腕の向き(真上から外へ・度)",
      "elbow_x": "肘: 横", "elbow_y": "肘: あごから下"}


def face(im):
    """両目の真ん中・目と目の間・顔の幅 fw(px)"""
    a = np.array(im.convert("RGB")).astype(int)
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    H, W = r.shape
    iris = (b > 150) & (r < 90) & (g < 150) & (b - g > 50)          # 黒目の濃い青(服の水色は緑が強いので入らない)
    iris[int(H * 0.38):] = False                     # 目は絵の上の方(フードの内側の濃い青は入れない)
    ys, xs = np.nonzero(iris)
    mid = np.median(xs)
    L, R = xs < mid, xs >= mid
    el, er = (xs[L].mean(), ys[L].mean()), (xs[R].mean(), ys[R].mean())
    cx, ey, ed = (el[0] + er[0]) / 2, (el[1] + er[1]) / 2, er[0] - el[0]
    row = int(round(ey + 0.45 * ed))
    skin = (r[row] > 215) & (g[row] > 180) & (b[row] > 160) & (r[row] - b[row] > 4) & (r[row] - b[row] < 75) & (g[row] - b[row] < 28)          # 肌(髪の黄色は青が低い)
    x0 = x1 = int(round(cx))
    miss = 0
    while x0 > 0 and miss < 4:
        x0 -= 1; miss = 0 if skin[x0] else miss + 1
    x0 += miss
    miss = 0
    while x1 < W - 1 and miss < 4:
        x1 += 1; miss = 0 if skin[x1] else miss + 1
    x1 -= miss
    return {"cx": float(cx), "eye_y": float(ey), "eye_dist": float(ed), "fw": float(x1 - x0 + 1), "fw_row": row, "fw_x": [x0, x1]}


def derive(F, chin, P):
    """P = { hands: { l: [x0, y0, x1, y1], r: … }(見えている手の箱), cuff: { l: [x, y], r }, elbow: { l, r } } → fw で割った表"""
    fw, cx = F["fw"], F["cx"]
    out = {}
    hl, hr = P["hands"]["l"], P["hands"]["r"]          # l = 画面の左の手
    m = lambda a, b: (a + b) / 2
    out["hand_h"] = m(hl[3] - hl[1], hr[3] - hr[1]) / fw
    out["hand_w"] = m(hl[2] - hl[0], hr[2] - hr[0]) / fw
    out["hand_cx"] = m(cx - m(hl[0], hl[2]), m(hr[0], hr[2]) - cx) / fw
    out["hand_cy"] = (m(m(hl[1], hl[3]), m(hr[1], hr[3])) - chin) / fw
    out["gap"] = (hr[0] - hl[2]) / fw
    out["tip_y"] = (m(hl[1], hr[1]) - chin) / fw
    cl, cr, el, er = P["cuff"]["l"], P["cuff"]["r"], P["elbow"]["l"], P["elbow"]["r"]
    out["cuff_x"] = m(cx - cl[0], cr[0] - cx) / fw
    out["cuff_y"] = (m(hl[3], hr[3]) - chin) / fw          # 袖口の線 = 見えている手の下の端(見本もあいも同じ拾い方。あいの関節の点は袖口の帯の中にあるので、高さには使わない)
    out["fore"] = m(math.hypot(cl[0] - el[0], cl[1] - el[1]), math.hypot(cr[0] - er[0], cr[1] - er[1])) / fw
    out["fore_deg"] = m(math.degrees(math.atan2(cl[0] - el[0], -(cl[1] - el[1]))), math.degrees(math.atan2(-(cr[0] - er[0]), -(cr[1] - er[1]))))
    out["elbow_x"] = m(cx - el[0], er[0] - cx) / fw
    out["elbow_y"] = (m(el[1], er[1]) - chin) / fw
    return {k: round(v, 1 if k == "fore_deg" else 3) for k, v in out.items()}


def measure_ref(name):
    pts = json.load(open(os.path.join(REFDIR, "points.json")))[name]
    im = Image.open(os.path.join(REFDIR, pts["file"]))
    F = face(im)
    return {"face": F, "chin": pts["chin"][1], "points": pts, "t": derive(F, pts["chin"][1], pts), "image": im}


async def measure_ai(pg, key, rev, pose_of, chin_xy=None):
    """あいの拍手の「開いた所」「合わせた所」を止めた姿で撮って測る。pose_of(G) = その版の型から値を取る関数"""
    import kf_cdp
    await pg.puppet(key, rev)
    G = await pg.ev(f"window.__kfq[{json.dumps(key)}].rig.gestures.clap")
    res = {}
    for name in ("open", "shut"):
        V = pose_of(G, name)
        await pg.pose(key, dict(V, mouthOpen=V.get("mouthOpen", 0)))
        a = await pg.shot_view(key, [0, 0, 960, 960], 1.0, (1, 1, 1, 1))
        off = dict(V); off.update(armR_h3d=0, armL_h3d=0, armR_cover=9, armL_cover=9)
        await pg.pose(key, off)
        b = await pg.shot_view(key, [0, 0, 960, 960], 1.0, (1, 1, 1, 1))
        A = np.array(a.convert("RGB")).astype(int)
        d = np.abs(A - np.array(b.convert("RGB")).astype(int)).sum(-1) > 24
        d &= (A[..., 0] > 200) & (A[..., 1] > 150) & (A[..., 0] - A[..., 2] < 90) & (A[..., 0] - A[..., 2] > 12)          # 手の色の画素だけ(手と一緒に出る袖口の帯 = 黒 は数えない。紐の先の金具 = 灰色 も入れない。線の色は縁の 1〜2px なので箱はほぼ変わらない)
        await pg.pose(key, {})
        F = face(await pg.shot_view(key, [0, 0, 960, 960], 1.0, (1, 1, 1, 1)))
        cx = F["cx"]
        hands = {}
        for sd, sel in (("l", slice(0, int(round(cx)))), ("r", slice(int(round(cx)), 960))):
            m = np.zeros_like(d); m[:, sel] = d[:, sel]
            ys, xs = np.nonzero(m)
            hands[sd] = [int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1]
        J = await pg.ev(f"(()=>{{const p=window.__kfq[{json.dumps(key)}];return {{r:p.rig.arms.r,l:p.rig.arms.l}}}})()")
        pts = await pg.points(key, [["arm_fore-r", *J["r"]["wrist"]], ["arm_fore-l", *J["l"]["wrist"]], ["arm_fore-r", *J["r"]["elbow"]], ["arm_fore-l", *J["l"]["elbow"]]], V)
        # 画面の左 = あいの右腕(r)
        cuff = {"l": pts[0][:2], "r": pts[1][:2]}
        # 前腕の袖を専用の絵に差し替えている時(armR_sleeve)は、袖口の真ん中 = その絵の袖口の点(rig.json の layers.sleeve_clap-*.arm.cuff)の行き先。手首の関節は袖口の内側の端にある
        CF = await pg.ev(f"(()=>{{const p=window.__kfq[{json.dumps(key)}],o={{}};for(const s of ['r','l']){{const L=p.byName['sleeve_clap-'+s];if(L&&L.cfg.arm.cuff)o[s]=L.cfg.arm.cuff}}return o}})()")
        if CF and V.get("armR_sleeve", 0) > 0.5:
            q = await pg.points(key, [["sleeve_clap-r", *CF["r"]], ["sleeve_clap-l", *CF["l"]]], V)
            cuff = {"l": q[0][:2], "r": q[1][:2]}
        P = {"hands": hands, "cuff": cuff, "elbow": {"l": pts[2][:2], "r": pts[3][:2]}}
        chin = chin_xy[1] if chin_xy else None
        res[name] = {"face": F, "chin": chin, "points": P, "t": derive(F, chin, P), "image": a, "values": V}
    return res


def pose_from_gesture(G, name):
    """型のキーから、開いた所(up の時刻)と合わせた所(その次の、手のひらの向きが変わり終わるキー)の値"""
    sys.path.insert(0, os.path.join(ROOT, "tools"))
    keys = G["keys"]
    def at(t):
        v = {}
        for tt, kv in keys:
            if tt <= t + 1e-9:
                v.update(kv)
        return v
    t_open = G["up"]
    t_shut = next(tt for tt, kv in keys if tt > t_open and "armR_shoulder" in kv)
    return at(t_open if name == "open" else t_shut)


def table(cols):
    """cols = [(見出し, {open: t, shut: t})] → md。最初の列 = 見本。ほかの列は、値と見本との差(%)"""
    L = []
    for name, jp in (("open", "開いた所(見本 = 案 2)"), ("shut", "合わせた所(見本 = 案 1)")):
        L.append(f"### {jp}\n")
        L.append("| 項目(顔の幅 fw = 1) | " + " | ".join(h for h, _ in cols) + " |")
        L.append("|---|" + "---|" * len(cols))
        for k in ITEMS:
            ref = cols[0][1][name][k]
            cells = [f"{ref}"]
            for _, c in cols[1:]:
                v = c[name][k]
                if k == "fore_deg":
                    cells.append(f"{v}({v - ref:+.0f} 度)")
                elif k == "gap" and abs(ref) < 0.05:
                    cells.append(f"{v}({v - ref:+.3f} fw)")
                else:
                    cells.append(f"{v}({(v - ref) / abs(ref) * 100:+.0f}%)" if abs(ref) > 1e-6 else f"{v}")
            L.append(f"| {JP[k]} | " + " | ".join(cells) + " |")
        L.append("")
    return "\n".join(L)


def norm_crop(im, F, chin, size=(620, 560), fw_px=200.0):
    """顔の大きさをそろえて切り抜く: 顔の幅を fw_px に・あごの先を (幅の真ん中, 70) に"""
    k = fw_px / F["fw"]
    W, H = size
    x0, y0 = F["cx"] - (W / 2) / k, chin - 70 / k
    return im.convert("RGB").transform(size, Image.AFFINE, (1 / k, 0, x0, 0, 1 / k, y0), resample=Image.BICUBIC, fillcolor=(255, 255, 255))


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rev", action="append", help="比べる版(何個でも。work = 作業ツリー)。見出しは 版:見出し で付けられる")
    ap.add_argument("--out")
    ap.add_argument("--sheet")
    ap.add_argument("--json")
    a = ap.parse_args()
    sys.path.insert(0, os.path.join(ROOT, "tools"))
    import kf_cdp
    ref = {n: measure_ref(n) for n in ("open", "shut")}
    cols = [("見本", {n: ref[n]["t"] for n in ref})]
    shots = [("見本", {n: (ref[n]["image"], ref[n]["face"], ref[n]["chin"]) for n in ref})]
    chin_ai = json.load(open(os.path.join(REFDIR, "points.json")))["ai6_chin"]
    async with kf_cdp.Page() as pg:
        for i, rv in enumerate(a.rev or ["work"]):
            rev, _, head = rv.partition(":")
            R = await measure_ai(pg, f"clapm{i}", None if rev == "work" else rev, pose_from_gesture, chin_ai)
            cols.append((head or rev, {n: R[n]["t"] for n in R}))
            shots.append((head or rev, {n: (R[n]["image"], R[n]["face"], R[n]["chin"]) for n in R}))
    md = table(cols)
    print(md)
    if a.out:
        open(a.out, "w").write(md)
    if a.json:
        json.dump({h: c for h, c in cols}, open(a.json, "w"), ensure_ascii=False, indent=1)
    if a.sheet:
        font = ImageFont.truetype("/System/Library/Fonts/ヒラギノ角ゴシック W6.ttc", 22)
        W, H = 620, 560
        n = len(shots)
        sh = Image.new("RGB", (n * W + (n - 1) * 8, 2 * (H + 36)), (255, 255, 255))
        d = ImageDraw.Draw(sh)
        for r, name in enumerate(("open", "shut")):
            for c, (head, S) in enumerate(shots):
                im, F, chin = S[name]
                sh.paste(norm_crop(im, F, chin, (W, H)), (c * (W + 8), r * (H + 36) + 36))
                d.text((c * (W + 8) + 6, r * (H + 36) + 6), f"{head}・{'開いた所' if name == 'open' else '合わせた所'}", fill=(200, 0, 0), font=font)
        sh.save(a.sheet)


if __name__ == "__main__":
    asyncio.run(main())
