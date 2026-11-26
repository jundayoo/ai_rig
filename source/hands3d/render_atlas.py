"""3D の手を「向き × 指の形」の絵の束(アトラス)用に描き出す。ブラウザでは 3D を動かさず、この絵から選んで描く(runtime/hand3d.js)。

使い方(窓を出さない):
  B=/opt/homebrew/bin/blender
  $B -b --factory-startup --python-exit-code 1 --python source/hands3d/render_atlas.py            # 全部 → source/hands3d/out/atlas/
  $B -b ... --python source/hands3d/render_atlas.py -- --shapes flat --out /tmp/x                  # 形を選ぶ・置き場を変える
  その後: uv run -q --with pillow --with numpy python source/hands3d/pack_atlas.py --model ai6   # 縮めて 1 枚に詰める → models/ai6/hand3d/

形と向きの一覧は atlas_shapes.json(pack_atlas.py と runtime のテストも同じ物を読む):
  shapes.<名前> = render_hand.py の値の組(指の曲げ・spread・thumbIn。rotX は入れない)
  steps / fine = 向き(rotX。−1〜+1 = 1 周)を何等分するか。fine.range の中(真横の前後)だけ fine.steps 等分で細かく
  px = 見本(今の手の絵)の 1px を何 px で描くか(4 = 4 倍で描いて pack_atlas.py が scale 倍へ縮める)
向きの値 a(= rotX): 0 = 手のひら正面・±1 = 手の甲正面。+ は親指の側がこちらへ来る回り方・− は小指の側がこちらへ来る回り方。
塗りは A(くっきり 2 段。じゅんの選び)・線は裏返しの殻。
"""
import bpy, sys, os, json

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import render_hand as RH  # noqa: E402


def angles(cfg):
    """向きの一覧(−1 以上 1 未満。−1 と +1 は同じ絵)"""
    n = cfg["steps"]
    out = set(round(-1 + 2 * i / n, 6) for i in range(n))
    f = cfg.get("fine")
    if f:
        for i in range(f["steps"]):
            a = round(-1 + 2 * i / f["steps"], 6)
            if f["range"][0] - 1e-9 <= abs(a) <= f["range"][1] + 1e-9:
                out.add(a)
    return sorted(out)


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--shapes", help="形の名前(, 区切り)。省くと全部")
    ap.add_argument("--out", default=os.path.join(HERE, "out", "atlas"))
    ap.add_argument("--blend", default=RH.BLEND)
    ap.add_argument("--only", help="向きを選ぶ(, 区切り。試し用)")
    a = ap.parse_args(argv)
    cfg = json.load(open(os.path.join(HERE, "atlas_shapes.json")))
    RH.PX_PER_IMG = float(cfg["px"])
    if not os.path.exists(a.blend):          # hand.blend は git に入れていない(build_hand.py が 3 秒で作る)
        import subprocess
        subprocess.check_call([bpy.app.binary_path, "-b", "--factory-startup", "--python-exit-code", "1", "--python", os.path.join(HERE, "build_hand.py")])
    bpy.ops.wm.open_mainfile(filepath=a.blend)
    scene = bpy.context.scene
    rig = bpy.data.objects["HandRig"]
    hand_ob = bpy.data.objects["HandR"]
    skin = RH.make_materials(hand_ob)
    cam = RH.setup_scene(scene)
    hand_ob.modifiers["Outline"].thickness *= float(cfg.get("line", 1.0))      # 線の太さの合わせ(pack_atlas.py --check の line_width_px を今の絵にそろえる)
    os.makedirs(a.out, exist_ok=True)
    A = [float(v) for v in a.only.split(",")] if a.only else angles(cfg)
    names = a.shapes.split(",") if a.shapes else list(cfg["shapes"])
    n = 0
    for nm in names:
        base = dict(RH.ZERO, **cfg["shapes"][nm])
        for i, ang in enumerate(A):
            job = dict(out=os.path.join(a.out, f"{nm}_{i:03d}_4x.png"), hand=dict(base, rotX=ang), shade="A", line="hull", nail=True)
            RH.render(scene, cam, rig, hand_ob, skin, job)
            n += 1
    print("RESULT " + json.dumps({"rendered": n, "shapes": names, "angles": len(A), "out": a.out}))


if __name__ == "__main__":
    main()
