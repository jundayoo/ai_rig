"""試作(肘 = 円の関節 + 固く回す): 上腕側・前腕側の袖の絵を、肘の点を中心の円で互いに重なる形に切り直し、rig.json の腕のレイヤーに arm.rigid を書く。
使い方: AI_RIG_MODEL=ai6 uv run -q --with pillow --with numpy --with scipy python tools/kf_elbowcap.py [--r 半径px]
半径を省くと、肘の点から袖の縁までのいちばん遠い距離(肘の線の上)+ 4px。元の絵は 2 枚を重ねて 1 枚の袖に戻してから切るので、何度流しても同じ。"""
import sys, os, json, argparse
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import kf_arms as K

ap = argparse.ArgumentParser(); ap.add_argument("--r", type=float); a = ap.parse_args()
MODEL = K.MODEL
m = json.loads((MODEL / "model.json").read_text()); rig = json.loads((MODEL / "rig.json").read_text())
YY, XX = np.mgrid[0:K.HX, 0:K.W].astype(np.float32)
for s in ("r", "l"):
    J = rig["arms"][s]; el, wr = np.float32(J["elbow"]), np.float32(J["wrist"])
    arm = K.over(K.layer_canvas(f"arm_upper-{s}"), K.layer_canvas(f"arm_fore-{s}"))
    f = (wr - el) / np.linalg.norm(wr - el)
    se = (XX - el[0]) * f[0] + (YY - el[1]) * f[1]
    d = np.hypot(XX - el[0], YY - el[1])
    line = (np.abs(se) < 1) & (arm[..., 3] > 127)
    r = a.r or float(d[line].max()) + 4
    disc = np.clip((r - d) / 1.5 + 0.5, 0, 1)
    up, fo = arm.copy(), arm.copy()
    up[..., 3] *= np.maximum(np.clip(-se / 1.5 + 0.5, 0, 1), disc)
    fo[..., 3] *= np.maximum(np.clip(se / 1.5 + 0.5, 0, 1), disc)
    for n, im in ((f"arm_upper-{s}", up), (f"arm_fore-{s}", fo)):
        L = next(l for l in m["layers"] if l["name"] == n)
        L.update(K.crop_save(im, L["file"]))
        print(n, "r =", round(r, 1), L["x"], L["y"], L["w"], L["h"])
    rig["layers"][f"arm_upper-{s}"]["arm"]["rigid"] = "upper"
    for n in (f"arm_fore-{s}", f"arm_rim-{s}", f"hand_sleevecuff-{s}"):
        if n in rig["layers"]: rig["layers"][n]["arm"]["rigid"] = "fore"
(MODEL / "model.json").write_text(json.dumps(m, ensure_ascii=False, indent=1) + "\n")
(MODEL / "rig.json").write_text(json.dumps(rig, ensure_ascii=False, indent=1) + "\n")
