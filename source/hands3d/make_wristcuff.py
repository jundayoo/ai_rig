"""手首の袖口(3D の手と一緒に手首で回る袖口の帯)のレイヤーを作る。拍手のように、前腕がこちらを向いて手が袖口から上へ出る姿で、手が袖口の横から出て見えないように覆う。

  uv run -q --with pillow --with numpy python source/hands3d/make_wristcuff.py --model ai6
作り方: 前腕の袖の絵(arm_fore-r / -l)の、手首から上 ABOVE px 〜 絵の下の端(= リブの袖口 + その上の布を少し)を切り出し、上の端を FADE px でなだらかに消す。
  同じ場所に置くので、手首が 0 の姿では前腕の袖とぴったり重なる。レイヤーは並びの最後に足す(arm { seg: 'hand', hand: 'wcuff', over: true, wristFade }。
  手 → 袖 → この帯 の順に描かれる。出るのは 3D の手で手首を曲げている間だけ: runtime/puppet.js の _baseAlpha)。何度流しても同じ(あれば作り直す)
"""
import argparse, json, os
import numpy as np
from PIL import Image, ImageFilter

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
ABOVE, FADE = 62, 26          # 手首から上へ切り出す px・上の端を消す幅 px
EDGE = 2                      # 縁を削る px
WRIST_FADE = [12, 30]         # 手首の角度(度)がこの間で 0 → 全部


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="ai6")
    a = ap.parse_args()
    d = os.path.join(ROOT, "models", a.model)
    mp, rp = os.path.join(d, "model.json"), os.path.join(d, "rig.json")
    model = json.load(open(mp))
    rig_txt = open(rp).read()
    rig = json.loads(rig_txt)
    by = {l["name"]: l for l in model["layers"]}
    for sd in "rl":
        src = by[f"arm_fore-{sd}"]
        im = np.array(Image.open(os.path.join(d, src["file"])).convert("RGBA")).astype(np.float64)
        wy = rig["arms"][sd]["wrist"][1]
        y0 = int(round(wy - ABOVE - src["y"]))
        cut = im[y0:].copy()
        ramp = np.clip((np.arange(cut.shape[0]) + 0.5) / FADE, 0, 1)
        cut[..., 3] *= (ramp * ramp * (3 - 2 * ramp))[:, None]
        # 縁の 1〜2px は、元の絵で手や肌の線と混ざった明るい色が残っている(黒い袖の上で回すと、赤っぽい点々の縁取りに見えた)。縁を EDGE px 削って、少しぼかす
        al = Image.fromarray(cut[..., 3].round().astype("uint8"))
        for _ in range(EDGE):
            al = al.filter(ImageFilter.MinFilter(3))
        cut[..., 3] = np.minimum(cut[..., 3], np.array(al.filter(ImageFilter.GaussianBlur(0.7))).astype(np.float64))
        cols = np.nonzero((cut[..., 3] > 0).any(0))[0]
        x0, x1 = int(cols[0]), int(cols[-1]) + 1
        cut = cut[:, x0:x1]
        fn = f"layers/hand_wristcuff_{sd}.png"
        Image.fromarray(cut.round().astype("uint8"), "RGBA").save(os.path.join(d, fn))
        name = f"hand_wristcuff-{sd}"
        ent = {"name": name, "file": fn, "x": src["x"] + x0, "y": src["y"] + y0, "w": x1 - x0, "h": cut.shape[0], "visible": True, "opacity": 1.0}
        if name in by:
            by[name].update(ent)
        else:
            model["layers"].append(ent)
        cfg = {"role": "body", "arm": {"side": sd, "seg": "hand", "hand": "wcuff", "over": True, "wristFade": WRIST_FADE}}
        line = f'  "{name}": ' + json.dumps(cfg, ensure_ascii=False)
        if f'"{name}"' not in rig_txt:
            # rig.json の layers の、袖口を隠す布の行の前に 1 行足す(ほかの行・字はそのまま)
            i = rig_txt.index('\n  "hand_sleevecuff-l": ') + 1
            rig_txt = rig_txt[:i] + line + ",\n" + rig_txt[i:]
        print(name, ent["x"], ent["y"], ent["w"], ent["h"])
    json.loads(rig_txt)
    open(rp, "w").write(rig_txt)
    # model.json は元の書式(1 行 1 レイヤーかどうか)に合わせる
    raw = open(mp).read()
    indent = 1 if raw.startswith("{\n \"") else 2
    open(mp, "w").write(json.dumps(model, ensure_ascii=False, indent=indent) + ("\n" if raw.endswith("\n") else ""))


if __name__ == "__main__":
    main()
