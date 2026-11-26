"""試作(肘 = 円の関節 + 固く回す): 上腕側・前腕側の袖の絵を、肘の点を中心の円で互いに重なる形に切り直し、rig.json の腕のレイヤーに arm.rigid を書く。
使い方: AI_RIG_MODEL=ai6 uv run -q --with pillow --with numpy --with scipy python tools/kf_elbowcap.py [--r 半径px]
半径を省くと、肘の点から袖の縁までのいちばん遠い距離(肘の線の上)+ 4px。元の絵は 2 枚を重ねて 1 枚の袖に戻してから切るので、何度流しても同じ。"""
import sys, os, json, argparse
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import kf_arms as K

ap = argparse.ArgumentParser(); ap.add_argument("--r", type=float); ap.add_argument("--feather", type=float, default=1.5); a = ap.parse_args()
RIG = [70, 105]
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
    # 上腕側の円の先(肘の線より先): 青い模様を布の色で塗りつぶす。下ろした姿では前腕側の絵の下に隠れ、曲げた時に肘の外へ出る丸みが無地になる(模様がはみ出さない)
    import scipy.ndimage as ndi
    rgb = arm[..., :3]
    blue = (rgb[..., 2] > 110) & (rgb[..., 2] - rgb[..., 0] > 40)
    dark = (arm[..., 3] > 250) & (rgb.max(-1) < 90) & (d < r + 20)
    cap = ndi.binary_dilation(blue, iterations=3) & (se > 0)
    k = np.clip(se / 6, 0, 1)[..., None] * cap[..., None]
    up[..., :3] = rgb * (1 - k) + np.median(rgb[dark], axis=0) * k
    up[..., 3] *= np.maximum(np.clip(-se / 1.5 + 0.5, 0, 1), disc)
    # 前腕側の円(肘の線より手前)は、縁を a.feather px かけてぼかして上腕の絵に溶かす(模様がスパッと切れない)。外の輪郭は上腕側の絵が作るので透けない
    fo[..., 3] *= np.maximum(np.clip(se / 1.5 + 0.5, 0, 1), np.clip((r - d) / a.feather, 0, 1))
    # 肘の無地の当て布(arm_elbowcap): 前腕側の円(肘の線より手前)の模様を塗りつぶした絵。前腕と同じ動きで、固い関節へ移る角度(RIG)で 0 → 全部出る。
    # 下ろした姿・浅い角度では出ない(絵は前のまま)。深く曲げた時、円の中の模様が上腕の模様と食い違う・肘の外へ模様がはみ出すのを隠す
    capf = ndi.binary_dilation(blue, iterations=3) & (se < 2)
    ec = arm.copy(); ec[..., :3][capf] = np.median(rgb[dark], axis=0)
    ec[..., 3] *= np.clip(-se / 1.5 + 1.5, 0, 1) * np.clip((r + 1.5 - d) / 1.5 + 0.5, 0, 1)        # 前腕側の円より 1.5px 広く(縁から下の模様がのぞかない)
    cn = f"arm_elbowcap-{s}"
    if not any(l["name"] == cn for l in m["layers"]):
        # 並びの最後に足す(途中に入れると golden の「何番目のレイヤー」がずれる)。描く場所は arm.after = 前腕の袖のすぐ後(z: 袖 0 → 当て布 0.5 → 縁取り 1)
        m["layers"].append({"name": cn, "file": f"layers/arm_elbowcap_{s}.png", "visible": True, "opacity": 1.0})
    old = rig["layers"].get(cn, {}).get("arm", {})
    rig["layers"][cn] = json.loads(json.dumps(rig["layers"][f"arm_fore-{s}"])); rig["layers"][cn]["arm"]["rim"] = [RIG[0], RIG[0] + 15]        # 移り始めの 15 度で出し切る(半透明の模様が長く見えない)
    rig["layers"][cn]["arm"].update({"after": f"arm_fore-{s}", "z": 0.5, **({"unlook": old["unlook"]} if "unlook" in old else {})})          # unlook = 肘の見せ方(kf_elbowlook.py)が書く印を残す
    if f"arm_rim-{s}" in rig["layers"]: rig["layers"][f"arm_rim-{s}"]["arm"]["z"] = 1
    J.setdefault("blend", {})["rigid"] = RIG
    for n, im in ((f"arm_upper-{s}", up), (f"arm_fore-{s}", fo), (cn, ec)):
        L = next(l for l in m["layers"] if l["name"] == n)
        L.update(K.crop_save(im, L["file"]))
        print(n, "r =", round(r, 1), L["x"], L["y"], L["w"], L["h"])
    rig["layers"][f"arm_upper-{s}"]["arm"]["rigid"] = "upper"
    for n in (f"arm_fore-{s}", f"arm_rim-{s}", f"hand_sleevecuff-{s}", cn):
        if n in rig["layers"]: rig["layers"][n]["arm"]["rigid"] = "fore"
(MODEL / "model.json").write_text(json.dumps(m, ensure_ascii=False, indent=1) + "\n")
(MODEL / "rig.json").write_text(json.dumps(rig, ensure_ascii=False, indent=1) + "\n")
