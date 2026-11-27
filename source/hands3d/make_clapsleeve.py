"""拍手の姿専用の、手前へ伸びる前腕の袖の絵(リブの袖口込み)を、見本から切り出してレイヤーにする(じゅんの選び「手前へ伸びる袖の絵に差し替え」)。

  uv run -q --with pillow --with numpy python source/hands3d/make_clapsleeve.py --model ai6 [--debug 絵.png]
元の絵: 見本の案 1(source/arm_sheet/clap1/codex_img_0.png = 合わせた所)の、画面の左の前腕の袖。切る形は points.json の sleeve.poly(20px / 10px の方眼から目で読んだ多角形。外の縁は広めに取り、
  髪・背景・手の肌は色(赤が明るい)で抜く)。左腕は右腕の絵を左右に裏返して使う。
置き方: 見本とあいの顔の大きさ・あごの先をそろえた時に、見本の袖が来る所へ、あいの拍手の「合わせた所」の姿(make_clap.py の SHUT)で、ぴったり来るように作る。
  レイヤーは seg 'patch'(runtime/arms.js。肘と手首の 2 点に付いて行き、前腕の見えている長さに合わせて軸に沿って伸び縮みする)。絵は「下ろした姿の前腕」の座標に直して保存する(その姿に写すと元の形に戻る)。
  色は、今の前腕の袖(arm_fore)の黒い所の中央値に合わせる。arm.swap = true(armR_sleeve / armL_sleeve で今の袖と入れ替わる)・arm.cuff = 袖口の真ん中(見本の点。測る道具が使う)。
  レイヤーは側ごとに 2 枚: sleeve_clapback-*(奥。arm.back = 手より先に描く)と sleeve_clap-*(手前の縁。手の後に描く)。
  並びの最後に足す・何度流しても同じ(あれば作り直す)。make_clap.py の SHUT を変えたら流し直す
"""
import argparse, json, os, subprocess, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
REFDIR = os.path.join(ROOT, "source", "arm_sheet", "clap1")
sys.path.insert(0, HERE)
import make_clap  # noqa: E402
import clap_measure  # noqa: E402

NODE = r"""
import fs from 'fs';
const { armPoint } = await import(process.argv[1]);
const a = JSON.parse(fs.readFileSync(0, 'utf8')), out = {};
for (const sd of ['r', 'l']) {
  const J = { ...a.arms[sd], side: sd };
  out[sd] = { w: Array.from(armPoint(J.wrist[0], J.wrist[1], 'hand', J, { ...a.ang, wrist: 0 }, [0, 0])), e: Array.from(armPoint(J.elbow[0], J.elbow[1], 'limb', J, { ...a.ang, wrist: 0 }, [0, 0])) };
}
console.log(JSON.stringify(out));
"""


def bilinear(a, x, y):
    H, W = a.shape[:2]
    x = np.clip(x, 0, W - 1.001); y = np.clip(y, 0, H - 1.001)
    x0, y0 = np.floor(x).astype(int), np.floor(y).astype(int)
    fx, fy = (x - x0)[..., None], (y - y0)[..., None]
    return a[y0, x0] * (1 - fx) * (1 - fy) + a[y0, x0 + 1] * fx * (1 - fy) + a[y0 + 1, x0] * (1 - fx) * fy + a[y0 + 1, x0 + 1] * fx * fy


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
    SL = P["sleeve"]
    ref = Image.open(os.path.join(REFDIR, SL["file"])).convert("RGB")
    F = clap_measure.face(ref)
    AF = P["ai6_face"]
    k = AF["fw"] / F["fw"]                               # 見本 → あい の倍率
    chin_r, chin_a = P["shut"]["chin"][1], P["ai6_chin"][1]
    S = make_clap.SHUT
    ang = dict(shoulder=S["shoulder"], elbow=S["elbow"], short=S["short"], lift=S["lift"])
    r = subprocess.run(["node", "--input-type=module", "-e", NODE, "file://" + os.path.join(ROOT, "runtime", "arms.js")], input=json.dumps({"arms": rig["arms"], "ang": ang}), capture_output=True, text=True, check=True)
    pose = json.loads(r.stdout)
    # 見本の絵の上の、切る形の面(広め)と、色で決める濃さ(髪・背景・肌 = 赤が明るい所は抜く)
    R = np.array(ref).astype(np.float64)
    m = Image.new("L", ref.size, 0)
    ImageDraw.Draw(m).polygon([tuple(p) for p in SL["poly"]], fill=255)
    poly = np.array(m.filter(ImageFilter.GaussianBlur(1.5))).astype(np.float64) / 255
    dark = np.clip((185 - R[..., 0]) / 55, 0, 1)
    dk = Image.fromarray((dark * 255).astype("uint8")).filter(ImageFilter.MinFilter(3))      # 縁を 1px 削る(肌の線の赤茶色を残さない)
    alpha = poly * np.array(dk).astype(np.float64) / 255
    # 色: 今の前腕の袖の黒い所に合わせる
    by = {l["name"]: l for l in model["layers"]}
    fore = np.array(Image.open(os.path.join(d, by["arm_fore-r"]["file"])).convert("RGBA")).astype(np.float64)
    isdark = lambda c: (c[..., 0] < 95) & (c[..., 2] < 110) & (c[..., 2] - c[..., 0] < 40)
    md_ai = np.median(fore[(fore[..., 3] > 250) & isdark(fore)][:, :3], 0)
    md_ref = np.median(R[(alpha > 0.99) & isdark(R)], 0)
    gain = md_ai / md_ref
    C = R.copy()
    dm = isdark(R)
    C[dm] = np.clip(R[dm] * gain, 0, 255)
    semi = alpha < 0.98
    C[semi & ~((R[..., 2] > 150) & (R[..., 0] < 120))] = md_ai          # 半透明の縁は袖の黒に(肌・髪の色がにじまない)。水色の模様はそのまま
    # 手前の縁(front)と奥(back)に分ける: 奥 = 切る形の全部(手の肌だった所は、袖口の中の暗い色で埋める)で、手より先に描く。手前 = 袖口の手前の縁の線(points.json の sleeve.rim)より下で、手の後に描く
    #   = 手は袖口の中から出て、手首の下は袖口の手前の縁に隠れる(肌だった所を穴のままにすると、穴と 3D の手の形の違いで、後ろの服と紐がのぞいた)
    fm = Image.new("L", ref.size, 0)
    rim = [tuple(p) for p in SL["rim"]]
    ImageDraw.Draw(fm).polygon(rim + [(rim[-1][0], ref.size[1]), (0, ref.size[1]), (0, rim[0][1])], fill=255)
    front = np.array(fm.filter(ImageFilter.GaussianBlur(1.0))).astype(np.float64) / 255
    inner = md_ai * 0.55
    Cb = C.copy()
    hole = R[..., 0] > 150
    hb = np.array(Image.fromarray((hole * 255).astype("uint8")).filter(ImageFilter.MaxFilter(5))) > 0      # 肌の線(赤茶)ごと埋める
    Cb[hb & ~((R[..., 2] > 150) & (R[..., 0] < 120))] = inner
    # 奥の絵の濃さ: 袖の色の所 + 手の出る所(袖口のまわり。points.json の sleeve.hand = [左, 上, 右, 下])の肌だった所。それ以外の明るい所(髪・背景)は抜く
    hz = SL["hand"]
    yy, xx = np.mgrid[0:R.shape[0], 0:R.shape[1]]
    zone = (xx >= hz[0]) & (yy >= hz[1]) & (xx <= hz[2]) & (yy <= hz[3])
    srcs = {"": np.dstack([C, alpha * front * 255]), "back": np.dstack([Cb, poly * np.maximum(np.array(dk).astype(np.float64) / 255, zone * 1.0) * 255])}
    dbg = []
    for sd in "rl":
        J = rig["arms"][sd]
        E, W = np.array(J["elbow"], float), np.array(J["wrist"], float)
        e, w = np.array(pose[sd]["e"]), np.array(pose[sd]["w"])
        ax, al = W - E, np.linalg.norm(W - E)
        bx, bl = w - e, np.linalg.norm(w - e)

        def to_pose(x, y):                               # 下ろした姿の座標 → 合わせた所の姿の座標(arms.js の 'patch' と同じ式)
            px, py = x - E[0], y - E[1]
            t = (px * ax[0] + py * ax[1]) / (al * al); n = (px * -ax[1] + py * ax[0]) / al
            return e[0] + t * bx[0] + n * -bx[1] / bl, e[1] + t * bx[1] + n * bx[0] / bl

        def from_pose(X, Y):
            px, py = X - e[0], Y - e[1]
            t = (px * bx[0] + py * bx[1]) / (bl * bl); n = (px * -bx[1] + py * bx[0]) / bl
            return E[0] + t * ax[0] + n * -ax[1] / al, E[1] + t * ax[1] + n * ax[0] / al

        def pose_to_ref(X, Y):                           # あいの画面 → 見本の絵(左腕は、体の真ん中で裏返して右腕の絵を読む)
            if sd == "l":
                X = 2 * AF["cx"] - X
            return F["cx"] + (X - AF["cx"]) / k, chin_r + (Y - chin_a) / k

        def ref_to_pose(x, y):
            X, Y = AF["cx"] + (x - F["cx"]) * k, chin_a + (y - chin_r) * k
            return (2 * AF["cx"] - X if sd == "l" else X), Y

        pts = np.array([from_pose(*ref_to_pose(*p)) for p in SL["poly"]])
        x0, y0 = np.floor(pts.min(0)).astype(int) - 3
        x1, y1 = np.ceil(pts.max(0)).astype(int) + 3
        gx, gy = np.meshgrid(np.arange(x0, x1) + 0.5, np.arange(y0, y1) + 0.5)
        rx, ry = pose_to_ref(*to_pose(gx, gy))
        for kind, src in srcs.items():
            img = bilinear(src, rx - 0.5, ry - 0.5)
            out = np.clip(img, 0, 255).round().astype("uint8")
            out[out[..., 3] < 3] = 0
            fn = f"layers/sleeve_clap{kind}_{sd}.png"
            Image.fromarray(out, "RGBA").save(os.path.join(d, fn))
            name = f"sleeve_clap{kind}-{sd}"
            ent = {"name": name, "file": fn, "x": int(x0), "y": int(y0), "w": int(x1 - x0), "h": int(y1 - y0), "visible": True, "opacity": 1.0}
            if name in by:
                by[name].update(ent)
            else:
                model["layers"].append(ent); by[name] = ent
            cuff = from_pose(*ref_to_pose(*SL["cuff"]))
            arm = {"side": sd, "seg": "patch", "swap": True, "after": f"arm_fore-{sd}", "z": 8 if kind else 9}
            if kind:
                arm["back"] = True
            else:
                arm["cuff"] = [round(float(cuff[0]), 1), round(float(cuff[1]), 1)]
            cfg = {"role": "body", "cell": 16, "arm": arm}
            line = f'  "{name}": ' + json.dumps(cfg, ensure_ascii=False)
            import re
            mm = re.search(r'\n  "' + name + r'": \{.*\},?(?=\n)', rig_txt)
            if mm:
                rig_txt = rig_txt[:mm.start()] + "\n" + line + "," + rig_txt[mm.end():]
            else:
                i = rig_txt.index('\n  "hand_sleevecuff-l": ') + 1
                rig_txt = rig_txt[:i] + line + ",\n" + rig_txt[i:]
            print(name, ent["x"], ent["y"], ent["w"], ent["h"])
            dbg.append(Image.fromarray(out, "RGBA"))
    json.loads(rig_txt)
    open(rp, "w").write(rig_txt)
    raw = open(mp).read()
    open(mp, "w").write(json.dumps(model, ensure_ascii=False, indent=1 if raw.startswith('{\n "') else 2) + ("\n" if raw.endswith("\n") else ""))
    if a.debug:
        o = Image.new("RGBA", (sum(i.width for i in dbg) + 30, max(i.height for i in dbg) + 20), (110, 170, 110, 255))
        x = 10
        for i in dbg:
            o.alpha_composite(i, (x, 10)); x += i.width + 10
        o.save(a.debug)


if __name__ == "__main__":
    main()
