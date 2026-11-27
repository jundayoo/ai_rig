"""ほっぺに手の当てた姿の「手 + 素肌の前腕 + ずり下がった袖」の 1 枚の絵を、見本から分けた腕の絵から作ってレイヤーにする(拍手の make_clapsleeve.py と同じ考え方)。

  uv run -q --with pillow --with numpy --with scipy python source/hands3d/make_cheeksleeve.py --model ai6 [--debug 絵.png]
腕の絵 = source/arm_sheet/cheek1/arm_<身振り>.png(見本 codex_img_0〜2 を Codex 無料生成の「分解生成」で、上げた腕だけ残して背景を透明にした物。
  見本と同じ大きさ・同じ位置。頼んだ文 = arm_prompt_<身振り>.txt)。色で切り抜かない(手と顔は同じ肌の色で、切ると縁がギザギザ・黒いにじみ・欠けになった)。
  縁 = 生成した絵の線そのまま(ぼかさない)。両手の案は、画面の左の腕 → あいの右腕(r)・右の腕 → 左腕(l)。裏返さない
置き方: 見本とあいの顔の幅・あごの先をそろえた所 + make_cheek.SHIFT(顔の真ん中へ寄せる px・下へ px)に、その身振りの当てた姿(make_cheek.POSE)でぴったり来るように、
  下ろした姿の前腕の座標に直して保存(seg 'patch' = 肘と手首の 2 点に付いて行く)。
レイヤー sleeve_<身振り>-r / -l: arm { seg patch, swap, swapId(armR_sleeve の値), hideUpper(上腕の袖も消す: 絵にたたんだ腕全体が入っている) }。
  この絵には手も入っているので、入れ替えている間は 3D の手・2D の手を消す(make_cheek.py の型で armR_h3d 0・armR_cover 9)。
黒い所の色は今の袖に合わせる。並びの最後に足す・何度流しても同じ。make_cheek.py の POSE / SHIFT を変えたら流し直す
"""
import argparse, json, os, re, subprocess, sys
import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
REFDIR = os.path.join(ROOT, "source", "arm_sheet", "cheek1")
sys.path.insert(0, HERE)
import make_cheek  # noqa: E402
import clap_measure  # noqa: E402
from make_clapsleeve import bilinear, NODE  # noqa: E402


def place(name, sd, P, F):
    """見本の座標 → あいの画面の座標(当てた姿)。sd = あいの腕(r = 画面の左)"""
    Q, AF, chin_a = P[name], P["ai6_face"], P["ai6_chin"][1]
    k = AF["fw"] / Q.get("fw", F["fw"])
    sx, sy = make_cheek.SHIFT[name]
    sg = 1 if sd == "r" else -1          # 顔の真ん中へ = 画面の左の腕は +x
    to = lambda x, y: (AF["cx"] + (x - F["cx"]) * k + sg * sx, chin_a + (y - Q["chin"][1]) * k + sy)
    back = lambda X, Y: (F["cx"] + (X - sg * sx - AF["cx"]) / k, Q["chin"][1] + (Y - sy - chin_a) / k)
    return to, back, k


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="ai6")
    ap.add_argument("--debug")
    a = ap.parse_args()
    d = os.path.join(ROOT, "models", a.model)
    mp, rp = os.path.join(d, "model.json"), os.path.join(d, "rig.json")
    model = json.load(open(mp))
    rig_txt = open(rp).read()
    rig = json.loads(rig_txt)
    P = json.load(open(os.path.join(REFDIR, "points.json")))
    by = {l["name"]: l for l in model["layers"]}
    fore = np.array(Image.open(os.path.join(d, by["arm_fore-r"]["file"])).convert("RGBA")).astype(np.float64)
    isdark = lambda c: (c[..., 0] < 95) & (c[..., 2] < 110) & (c[..., 2] - c[..., 0] < 40)
    md_ai = np.median(fore[(fore[..., 3] > 250) & isdark(fore)][:, :3], 0)
    dbg = []
    for name, sid in make_cheek.SLEEVE_ID.items():
        Q = P[name]
        F = clap_measure.face(Image.open(os.path.join(REFDIR, Q["file"])))
        A = np.array(Image.open(os.path.join(REFDIR, f"arm_{name}.png")).convert("RGBA")).astype(np.float64)
        # 生成した絵の透明の地に散る 1〜2 画素の点を消す(大きいひと続き = 腕だけ残す。縁のなめらかさは残す)
        from scipy import ndimage
        lab, n = ndimage.label(A[..., 3] > 8)
        big = np.isin(lab, [i + 1 for i, v in enumerate(ndimage.sum(lab > 0, lab, range(1, n + 1))) if v > 1000])
        A[~ndimage.binary_dilation(big, iterations=2), 3] = 0
        A[A[..., 3] < 3, 3] = 0
        # 縁の半透明の画素の色を、いちばん近い不透明の画素(= 縁の線)の色にする。生成した絵の縁には、白・赤・黄の色が薄く残っていて(透明度 1〜26)、黒い服の上で白いにじみに見えた
        _, (iy, ix) = ndimage.distance_transform_edt(A[..., 3] <= 200, return_indices=True)
        thin = A[..., 3] <= 200
        A[thin, :3] = A[iy[thin], ix[thin], :3]
        S = make_cheek.POSE[name]
        ang = dict(shoulder=S["shoulder"], elbow=S["elbow"], short=S["short"], lift=S["lift"])
        r = subprocess.run(["node", "--input-type=module", "-e", NODE, "file://" + os.path.join(ROOT, "runtime", "arms.js")], input=json.dumps({"arms": rig["arms"], "ang": ang}), capture_output=True, text=True, check=True)
        pose = json.loads(r.stdout)
        # 黒い所(袖)の色を今の袖に合わせる(見本の黒は少し明るい)
        solid = A[..., 3] > 250
        md_ref = np.median(A[solid & isdark(A)][:, :3], 0)
        C = A.copy()
        dm = isdark(A)
        C[dm, :3] = np.clip(A[dm, :3] * (md_ai / md_ref), 0, 255)
        for sd in S["sides"]:
            src = C.copy()
            if len(S["sides"]) > 1:          # 両手: 体の真ん中で分ける(画面の左 = あいの右腕)
                if sd == "r":
                    src[:, int(F["cx"]):, 3] = 0
                else:
                    src[:, :int(F["cx"]), 3] = 0
            J = rig["arms"][sd]
            E, W = np.array(J["elbow"], float), np.array(J["wrist"], float)
            e, w = np.array(pose[sd]["e"]), np.array(pose[sd]["w"])
            ax, al = W - E, np.linalg.norm(W - E)
            bx, bl = w - e, np.linalg.norm(w - e)

            def to_pose(x, y):          # 下ろした姿の前腕の座標 → 当てた姿の画面
                px, py = x - E[0], y - E[1]
                t = (px * ax[0] + py * ax[1]) / (al * al); n = (px * -ax[1] + py * ax[0]) / al
                return e[0] + t * bx[0] + n * -bx[1] / bl, e[1] + t * bx[1] + n * bx[0] / bl

            def from_pose(X, Y):
                px, py = X - e[0], Y - e[1]
                t = (px * bx[0] + py * bx[1]) / (bl * bl); n = (px * -bx[1] + py * bx[0]) / bl
                return E[0] + t * ax[0] + n * -ax[1] / al, E[1] + t * ax[1] + n * ax[0] / al

            to, back, k = place(name, sd, P, F)
            ys_, xs_ = np.nonzero(src[..., 3] > 0)
            X_, Y_ = to(xs_ + 0.5, ys_ + 0.5)
            pts = np.stack(from_pose(X_, Y_), -1)          # 絵のある画素だけで箱を出す(箱の角で出すと、回した分だけ大きくなる)
            x0, y0 = np.floor(pts.min(0)).astype(int) - 3
            x1, y1 = np.ceil(pts.max(0)).astype(int) + 3
            gx, gy = np.meshgrid(np.arange(x0, x1) + 0.5, np.arange(y0, y1) + 0.5)
            rx, ry = back(*to_pose(gx, gy))
            # 色は透明の重みを掛けてから縮める(縁に背景の色が混ざらない)
            pm = src.copy(); pm[..., :3] *= pm[..., 3:4] / 255
            o = bilinear(pm, rx - 0.5, ry - 0.5)
            al_ = o[..., 3:4]
            o[..., :3] = np.where(al_ > 0, o[..., :3] * 255 / np.maximum(al_, 1e-6), 0)
            out = np.clip(o, 0, 255).round().astype("uint8")
            out[out[..., 3] < 3] = 0
            lname = f"sleeve_{name}-{sd}"
            fn = f"layers/sleeve_{name}_{sd}.png"
            Image.fromarray(out, "RGBA").save(os.path.join(d, fn))
            ent = {"name": lname, "file": fn, "x": int(x0), "y": int(y0), "w": int(x1 - x0), "h": int(y1 - y0), "visible": True, "opacity": 1.0}
            if lname in by:
                by[lname].update(ent)
            else:
                model["layers"].append(ent); by[lname] = ent
            cfg = {"role": "body", "cell": 16, "arm": {"side": sd, "seg": "patch", "swap": True, "swapId": sid, "back": True, "hideUpper": True, "z": 8}}          # arm.after は付けない(並びの最後のまま = armR_front で手前へ出す仕組みに乗る)
            line = f'  "{lname}": ' + json.dumps(cfg, ensure_ascii=False)
            mm = re.search(r'\n  "' + lname + r'": \{.*\},?(?=\n)', rig_txt)
            if mm:
                rig_txt = rig_txt[:mm.start()] + "\n" + line + "," + rig_txt[mm.end():]
            else:
                i = rig_txt.index('\n  "hand_sleevecuff-l": ') + 1
                rig_txt = rig_txt[:i] + line + ",\n" + rig_txt[i:]
            print(lname, ent["x"], ent["y"], ent["w"], ent["h"], f"倍率 {k:.3f}")
            dbg.append(Image.fromarray(out, "RGBA"))
    json.loads(rig_txt)
    open(rp, "w").write(rig_txt)
    raw = open(mp).read()
    open(mp, "w").write(json.dumps(model, ensure_ascii=False, indent=1 if raw.startswith('{\n "') else 2) + ("\n" if raw.endswith("\n") else ""))
    if a.debug:
        o = Image.new("RGBA", (sum(i.width for i in dbg) + 10 * len(dbg) + 10, max(i.height for i in dbg) + 20), (110, 170, 110, 255))
        x = 10
        for i in dbg:
            o.alpha_composite(i, (x, 10)); x += i.width + 10
        o.save(a.debug)


if __name__ == "__main__":
    main()
