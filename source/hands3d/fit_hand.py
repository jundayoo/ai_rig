"""今の手の絵(見本のレイヤー)に、3D の手の姿を合わせる値を探す(輪郭の重なりを大きくする)。

  B=/opt/homebrew/bin/blender
  $B -b --factory-startup --python-exit-code 1 --python source/hands3d/fit_hand.py -- --ref all
  $B -b ... -- --ref rest --rounds 6
結果は source/hands3d/fit/params.json(render_hand.py が rest / cover / fistref の姿として読む)。
探す値: 指の曲げ 5 つ・rotX・rotZ・pitch・spread・thumbIn・大きさ。1 つずつ動かして、良くなれば採る(幅を半分にしながら数回)。
合わせるのは輪郭だけ。中の見え方(親指が手前か等)は絵を見て確かめる事。
"""
import bpy, sys, os, json, math
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import render_hand as rh  # noqa: E402

ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
LAYERS = os.path.join(ROOT, "models", "ai6", "layers")
FIT = os.path.join(HERE, "fit")
TMP = os.path.join(bpy.app.tempdir, "hand_fit_tmp.png")

# 見本ごと: 始める値・比べる行(下ろした手の上 34 行は袖口なので比べない)
# 輪郭だけで合わせると、別の姿(手を傾けて親指を人差し指に見立てる等)に落ちる。
# 見本の絵を見て分かる向きは、幅(limit)で縛っておく
REFS = {
    # 親指側から見た下ろした手: 手首はまっすぐ・親指は人差し指の横に下がる・指は小指ほど丸まる
    "hand_rest_r": dict(y0=34, init=[
        dict(thumb=0.5, index=0.08, middle=0.32, ring=0.45, pinky=0.52, rotX=0.66, rotZ=0.0, pitch=0.0, spread=0.2, thumbIn=1.5,
             wristFlex=-22.0, scale=1.05)],
        limit=dict(rotX=(0.6, 0.72), rotZ=(-8, 8), pitch=(-8, 8), thumb=(0.4, 0.6), index=(0.0, 0.2), middle=(0.2, 0.45),
                   ring=(0.3, 0.6), pinky=(0.35, 0.65), thumbIn=(1.1, 1.7), wristFlex=(-32, -12), spread=(0, 0.5))),
    # 手の甲: 指はそろえてほぼまっすぐ・親指は横に添える
    "hand_cover_r": dict(y0=0, init=[
        dict(thumb=0.25, index=0.12, middle=0.14, ring=0.16, pinky=0.2, rotX=1.08, rotZ=8.0, pitch=-25.0, spread=0.0, thumbIn=0.6, scale=1.0)],
        limit=dict(rotX=(1.0, 1.15), rotZ=(-14, 14), pitch=(-45, -5), thumb=(0.1, 0.3), index=(0.05, 0.3), middle=(0.05, 0.3),
                   ring=(0.05, 0.3), pinky=(0.05, 0.35), spread=(0, 0.01), thumbIn=(0.3, 0.8))),
    # 握った手(甲側・指が見える向き)
    "hand_fist_r": dict(y0=0, init=[
        dict(thumb=1.0, index=1.0, middle=1.0, ring=1.0, pinky=1.0, rotX=1.0, rotZ=0.0, pitch=-28.0, spread=0.0, thumbIn=0.0, scale=0.95)],
        limit=dict(rotX=(0.9, 1.15), rotZ=(-14, 14), pitch=(-50, -10), thumb=(0.8, 1), index=(0.92, 1), middle=(0.92, 1),
                   ring=(0.92, 1), pinky=(0.92, 1), spread=(0, 0.01), thumbIn=(0, 0.01))),
}
STEP = dict(wristFlex=8.0, thumb=0.2, index=0.2, middle=0.2, ring=0.2, pinky=0.2, rotX=0.08, rotZ=10.0, pitch=14.0, spread=0.4, thumbIn=0.4, scale=0.05)
LIMIT = dict(wristFlex=(0, 0), thumb=(0, 1), index=(0, 1), middle=(0, 1), ring=(0, 1), pinky=(0, 1), rotX=(0.25, 1.15), rotZ=(-45, 45),
             pitch=(-60, 20), spread=(0, 1), thumbIn=(-0.3, 1), scale=(0.85, 1.2))


def load_mask(path):
    img = bpy.data.images.load(path, check_existing=False)
    w, h = img.size
    a = np.array(img.pixels[:], dtype=np.float32).reshape(h, w, 4)[::-1, :, 3] > 0.5
    bpy.data.images.remove(img)
    return a


def resample(a, f):
    """最近傍で f 倍"""
    h, w = a.shape
    H, W = max(1, int(round(h * f))), max(1, int(round(w * f)))
    yi = np.clip((np.arange(H) / f).astype(int), 0, h - 1)
    xi = np.clip((np.arange(W) / f).astype(int), 0, w - 1)
    return a[yi][:, xi]


def overlap(ref, ours, y0):
    """ずらして重なりが最大になる位置と、その時の重なり(比べる行だけ)。返す: iou, (dx, dy)"""
    N = 512
    R = np.zeros((N, N))
    O = np.zeros((N, N))
    rv = ref.copy()
    rv[:y0] = False
    R[:ref.shape[0], :ref.shape[1]] = rv
    O[:ours.shape[0], :ours.shape[1]] = ours
    c = np.fft.irfft2(np.fft.rfft2(R) * np.conj(np.fft.rfft2(O)), s=(N, N))
    iy, ix = np.unravel_index(np.argmax(c), c.shape)
    dy = iy if iy < N // 2 else iy - N
    dx = ix if ix < N // 2 else ix - N
    sh = np.zeros_like(ref)
    ys, xs = np.nonzero(ours)
    ys, xs = ys + dy, xs + dx
    ok = (ys >= 0) & (ys < ref.shape[0]) & (xs >= 0) & (xs < ref.shape[1])
    sh[ys[ok], xs[ok]] = True
    out_n = int((~ok).sum())                         # 見本の枠の外へ出た分
    inter = (rv & sh)[y0:].sum()
    union = (rv | sh)[y0:].sum() + out_n
    return float(inter / max(1, union)), (int(dx), int(dy))


class Fitter:
    def __init__(self):
        bpy.ops.wm.open_mainfile(filepath=rh.BLEND)
        self.scene = bpy.context.scene
        self.rig = bpy.data.objects["HandRig"]
        self.ob = bpy.data.objects["HandR"]
        self.skin = rh.make_materials(self.ob)
        self.cam = rh.setup_scene(self.scene)
        self.scene.render.resolution_percentage = 25
        try:
            self.scene.eevee.taa_render_samples = 8
        except Exception:
            pass
        rh.set_shade(self.skin, "A")
        rh.set_line(self.scene, self.ob, self.rig, "hull")
        self.count = 0

    def mask(self, p):
        hand = {k: v for k, v in p.items() if k != "scale"}
        rh.apply_pose(self.rig, hand)
        bpy.context.view_layer.update()
        rh.frame(self.scene, self.cam, self.ob, self.rig)
        self.scene.render.filepath = TMP
        bpy.ops.render.render(write_still=True)
        self.count += 1
        a = load_mask(TMP)
        return resample(a, p["scale"] * 4.0 / rh.PX_PER_IMG)       # 見本の px へ

    def score(self, p, ref, y0):
        return overlap(ref, self.mask(p), y0)[0]

    def fit(self, name, rounds=5):
        cfg = REFS[name]
        ref = load_mask(os.path.join(LAYERS, name + ".png"))
        best, best_s = None, -1
        for init in cfg["init"]:
            p = dict(init)
            p.setdefault("wristFlex", 0.0)
            s = self.score(p, ref, cfg["y0"])
            step = dict(STEP)
            for r in range(rounds):
                for k in STEP:
                    for sg in (1, -1):
                        q = dict(p)
                        lo, hi = cfg.get("limit", {}).get(k, LIMIT[k])
                        q[k] = min(hi, max(lo, p[k] + sg * step[k]))
                        if q[k] == p[k]:
                            continue
                        sq = self.score(q, ref, cfg["y0"])
                        if sq > s + 1e-4:
                            p, s = q, sq
                            break
                step = {k: v * 0.55 for k, v in step.items()}
                print(f"FIT {name} round {r+1} iou {s:.4f} renders {self.count}", flush=True)
            if s > best_s:
                best, best_s = p, s
        return {k: round(v, 3) for k, v in best.items()}, round(best_s, 4)


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    which = argv[argv.index("--ref") + 1] if "--ref" in argv else "all"
    rounds = int(argv[argv.index("--rounds") + 1]) if "--rounds" in argv else 5
    names = list(REFS) if which == "all" else ["hand_" + which + "_r"]
    os.makedirs(FIT, exist_ok=True)
    path = os.path.join(FIT, "params.json")
    out = json.load(open(path)) if os.path.exists(path) else {}
    f = Fitter()
    for n in names:
        p, s = f.fit(n, rounds)
        out[n] = {"hand": p, "iou_silhouette": s, "compare_from_row": REFS[n]["y0"]}
        print("FITTED " + json.dumps({n: out[n]}), flush=True)
        json.dump(out, open(path, "w"), ensure_ascii=False, indent=1)


main()
