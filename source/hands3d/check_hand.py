"""手の点検(数字)。めり込みの面数・握る 8 コマの変化の量。

  B=/opt/homebrew/bin/blender
  $B -b --factory-startup --python-exit-code 1 --python source/hands3d/check_hand.py            # めり込み
  $B -b --factory-startup --python-exit-code 1 --python source/hands3d/check_hand.py -- --retime  # 8 コマの時刻を出し直す
めり込み = 離れた面どうしが重なっている面の数(輪郭線の殻は外して数える)。どこ同士かで分ける:
  同じ指(関節の内側の折れ)/ 指と指 / 指と手のひら / 親指と指 / 親指と手のひら
結果は docs/qa/hand3d/selfhit.json にも書く。
"""
import bpy, sys, os, json
import numpy as np
import bmesh
from mathutils.bvhtree import BVHTree

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import render_hand as rh  # noqa: E402

QA = os.path.abspath(os.path.join(HERE, "..", "..", "docs", "qa", "hand3d"))


def part_of(name):
    if name.startswith(("wrist", "palm")):
        return "palm"
    return name.split(".")[0]


def vertex_parts(ob):
    names = {g.index: g.name for g in ob.vertex_groups if g.name != "line_w"}
    parts = []
    for v in ob.data.vertices:
        best, bw = "palm", 0.0
        for g in v.groups:
            if g.group in names and g.weight > bw:
                best, bw = names[g.group], g.weight
        parts.append(part_of(best))
    return parts


def kind(a, b):
    if a == b:
        return "同じ指の関節の内側" if a != "palm" else "手のひらの中"
    s = {a, b}
    if "thumb" in s:
        return "親指と手のひら" if "palm" in s else "親指と指"
    return "指と手のひら" if "palm" in s else "指と指"


def eval_mesh(ob):
    dg = bpy.context.evaluated_depsgraph_get()
    ev = ob.evaluated_get(dg)
    bm = bmesh.new()
    bm.from_mesh(ev.to_mesh())
    ev.to_mesh_clear()
    return bm


def selfhit(ob, rig, parts, hand):
    rh.apply_pose(rig, hand)
    bm = eval_mesh(ob)
    bm.faces.ensure_lookup_table()
    tree = BVHTree.FromBMesh(bm)
    faces, kinds = set(), {}
    for a, b in tree.overlap(tree):
        if a >= b:
            continue
        fa, fb = bm.faces[a], bm.faces[b]
        va = {v.index for v in fa.verts}
        if va & {v.index for v in fb.verts}:
            continue
        if any(v.index in va for f2 in fb.verts for e in f2.link_edges for v in e.verts):
            continue                                   # 隣どうしは数えない
        k = kind(parts[fa.verts[0].index], parts[fb.verts[0].index])
        kinds[k] = kinds.get(k, 0) + 1
        faces.add(a)
        faces.add(b)
    n = len(bm.faces)
    bm.free()
    return {"hit_faces": len(faces), "pct": round(len(faces) / n * 100, 2), "by_kind_pairs": kinds}


def positions(ob, rig, hand):
    rh.apply_pose(rig, hand)
    dg = bpy.context.evaluated_depsgraph_get()
    ev = ob.evaluated_get(dg)
    me = ev.to_mesh()
    n = len(me.vertices)
    co = np.empty(n * 3)
    me.vertices.foreach_get("co", co)
    ev.to_mesh_clear()
    return co.reshape(n, 3)


def retime(ob, rig, steps=60, frames=8):
    """画面の上での動きの量(頂点の x・z の動きの平均)が、コマごとに同じになる時刻"""
    ts = np.linspace(0, 1, steps + 1)
    prev, cum = None, [0.0]
    for t in ts:
        p = positions(ob, rig, rh.curl_hand(float(t)))[:, [0, 2]]
        if prev is not None:
            cum.append(cum[-1] + float(np.abs(p - prev).sum(1).mean()))
        prev = p
    cum = np.array(cum)
    targets = np.linspace(0, cum[-1], frames)
    out = [round(float(np.interp(x, cum, ts)), 3) for x in targets]
    per = []
    for i in range(frames - 1):
        a = positions(ob, rig, rh.curl_hand(out[i]))[:, [0, 2]]
        b = positions(ob, rig, rh.curl_hand(out[i + 1]))[:, [0, 2]]
        per.append(round(float(np.abs(b - a).sum(1).mean()) / rh.U, 2))
    return out, per


def step_change(ob, rig, tlist):
    per = []
    for i in range(len(tlist) - 1):
        a = positions(ob, rig, rh.curl_hand(tlist[i]))[:, [0, 2]]
        b = positions(ob, rig, rh.curl_hand(tlist[i + 1]))[:, [0, 2]]
        per.append(round(float(np.abs(b - a).sum(1).mean()) / rh.U, 2))
    return per


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    bpy.ops.wm.open_mainfile(filepath=rh.BLEND)
    rig = bpy.data.objects["HandRig"]
    ob = bpy.data.objects["HandR"]
    ob.modifiers["Outline"].show_viewport = False
    ob.modifiers["Outline"].show_render = False
    if "--retime" in argv:
        t, per = retime(ob, rig)
        print("RETIME " + json.dumps({"CURL_T": t, "step_change_px": per}))
        return
    parts = vertex_parts(ob)
    if "--try" in argv:                   # 握りの角度を試す: --try '{"finger":[86,92,52],"thumb":[56,0,-30,56,46]}'
        cfg = json.loads(argv[argv.index("--try") + 1])
        if "finger" in cfg:
            rh.FINGER_MAX = {k: tuple(cfg["finger"]) for k in rh.FINGERS}
        if "thumb" in cfg:
            rh.THUMB_MAX = tuple(cfg["thumb"])
        if "cs" in cfg:
            ob.modifiers["CorrectiveSmooth"].iterations = cfg["cs"][0]
            ob.modifiers["CorrectiveSmooth"].factor = cfg["cs"][1]
        if "fan" in cfg:
            rh.FAN = dict(zip(rh.FINGERS, cfg["fan"]))
        print("TRY " + json.dumps({"cfg": cfg, "fist": selfhit(ob, rig, parts, rh.POSES["fist"])}, ensure_ascii=False))
        return
    res = {"faces": len(ob.data.polygons)}
    for i, t in enumerate(rh.CURL_T):
        res[f"curl_{i+1:02d}"] = selfhit(ob, rig, parts, rh.curl_hand(t))
    res["relax"] = selfhit(ob, rig, parts, rh.POSES["relax"])
    res["step_change_px"] = step_change(ob, rig, rh.CURL_T)
    os.makedirs(QA, exist_ok=True)
    json.dump(res, open(os.path.join(QA, "selfhit.json"), "w"), ensure_ascii=False, indent=1)
    print("SELFHIT " + json.dumps(res, ensure_ascii=False))


main()
