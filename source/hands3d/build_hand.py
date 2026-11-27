"""あいの右手を Blender の中で組む(3D 生成 AI・外のモデルは使わない)。2 回目の作り。

使い方(窓を出さない):
  /opt/homebrew/bin/blender -b --factory-startup --python-exit-code 1 \
      --python source/hands3d/build_hand.py
  → source/hands3d/hand.blend を書く。

形の元: models/ai6/layers/hand_open_r.png(140x197・手首が上・指が下・親指が左)。
  1px = 0.01(Blender の単位)。絵の x → X、絵の y → -Z、手のひらは -Y(カメラ側)。
作り方(2 回目): 見本の輪郭をそのままなぞる。
  見本の不透明な所の各点に「輪郭までの距離」を半径にした球を置き(= 輪郭をふくらませた形)、
  ボクセルで 1 つに → ならす → 指先を薄く・指の腹を少しふくらませる → 手首を平らに切る
  → 骨(手首・手のひら・各指 3 節)→ 重みは骨の線からの距離で計算
  → 影の場所(見本の「親指の付け根の弧」「指の付け根の浅い影」)・爪・線の太さを頂点に塗る
  → 輪郭線用の裏返しの殻(Solidify)を付ける。
"""
import bpy, bmesh, sys, os, math, json
import numpy as np
from mathutils import Vector, Matrix

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
REF = os.path.join(ROOT, "models", "ai6", "layers", "hand_open_r.png")
OUT = os.path.join(HERE, "hand.blend")
U = 0.01          # 絵の 1px
CX = 70.0         # 絵の x の中心

# ---- 骨の位置(見本を 6 倍の格子で読んだ座標。絵の px・y は下向き) ---------------
# 指の付け根の関節は見た目の付け根でなく手のひらの中(拳の山の真下)
FINGERS = {
    "index":  dict(mcp=(70.5, 95.0),  tip=(21.5, 151.5), r0=7.6, r1=7.2),
    "middle": dict(mcp=(84.5, 106.0), tip=(50.5, 182.0), r0=7.6, r1=7.3),
    "ring":   dict(mcp=(103.5, 110.0), tip=(86.5, 193.5), r0=7.5, r1=7.3),
    "pinky":  dict(mcp=(121.5, 110.0), tip=(125.5, 181.5), r0=7.5, r1=7.0),
}
RATIO = (0.42, 0.31, 0.27)
THUMB = dict(cmc=(86.0, 46.0), mcp=(60.0, 69.5), ip=(33.0, 83.0), tip=(4.5, 91.0),
             r=(13.0, 10.6, 9.8, 8.2))
WRIST_JOINT = (104.8, 36.0)     # 手首と手のひらの境目ぎりぎり
PALM_CENTER = (100.0, 80.0)
WEBS = [(58.5, 82.5), (71.5, 113.0), (90.0, 122.0), (112.0, 122.0)]   # 指の股の端(見本)
# 関節の回る軸は指の真ん中でなく甲寄り(甲から厚みの 1/3)
JOINT_BACK = 2.0

# ---- 形 -------------------------------------------------------------------------
PAD = 46                 # 手首を上へ伸ばす px(切る前の余白)
CUT_Y = 3.0              # 手首を切る y(見本の手首の上の端)
WRIST_ROW = 12           # この行の幅で手首を上へ伸ばす
LINE_OUT = 1.05          # 輪郭線は形の外に付くので、そのぶん形を内側へ(px)
YSCALE = 0.86            # 厚み(輪郭までの距離に掛ける)
RMAX_PALM, RMAX_WRIST = 10.5, 13.0     # 2 回目までの厚み(半分の厚み px の上限)。今は下の THICK を使う
# 厚み(じゅん「なんでこんな細くなるの?」2026-11-27 = 真横の手が約 22px・手のひらの幅の 18% しか無かった → 手のひらで 35px 前後 = 幅の 28〜30% へ)。
# 半分の厚み(px)の上限を場所で変える: 手首 WRIST・手のひらの付け根(y HEEL_Y)で HEEL・指の付け根(y KNUCKLE_Y)で KNUCKLE・親指の付け根(母指球。THENAR の所)は + THENAR_UP。
# 指は輪郭までの距離で決まる(= 今の細さのまま)。正面の輪郭は変わらない(厚みは奥行きだけ)
THICK = dict(WRIST=16.0, HEEL=20.5, KNUCKLE=15.5, HEEL_Y=45.0, KNUCKLE_Y=112.0, THENAR=(74.0, 62.0), THENAR_R=22.0, THENAR_UP=2.5)
VOXEL = 0.75 * U
SMOOTH_ITERS = 8
SDF_BLUR = 1.6            # 輪郭の階段をならす幅(px)
NORMAL_SMOOTH = 14        # 影用の法線をならす回数(影がしみにならないように)
TIP_THIN = 0.22          # 指先へ向けて薄く(厚み)
TIP_NARROW = 0.07        # 指先へ向けて細く(幅。見本の輪郭からのずれは指先で 0.5px ほど)
PAD_BULGE = 0.14         # 指の腹のふくらみ
KNUCKLE_UP, KNUCKLE_DOWN = 2.6, 1.6     # 握った時の拳の山の盛り・間のへこみ(px)
LINE_W = 1.65            # 輪郭線の太さ(絵の px。見本の実測 1.64)


def P(x, y, yy=0.0):
    """絵の px → Blender の座標。yy = 奥行き(px。- がカメラ側 = 手のひら側)"""
    return Vector(((x - CX) * U, yy * U, -y * U))


def finger_joints(f):
    a, b = Vector(f["mcp"]), Vector(f["tip"])
    L = (b - a).length
    d = (b - a) / L
    return [tuple(a), tuple(a + d * L * RATIO[0]), tuple(a + d * L * (RATIO[0] + RATIO[1])), tuple(b)]


# ---- 見本の輪郭 → 球 ---------------------------------------------------------------
def load_mask():
    img = bpy.data.images.load(REF)
    w, h = img.size
    px = np.array(img.pixels[:], dtype=np.float32).reshape(h, w, 4)[::-1]     # 上の行が先
    m = px[..., 3] > 0.5
    bpy.data.images.remove(img)
    big = np.zeros((h + PAD, w), dtype=bool)
    big[PAD:] = m
    xs = np.nonzero(m[WRIST_ROW])[0]
    big[: PAD + WRIST_ROW, xs[0]: xs[-1] + 1] = True       # 手首をまっすぐ上へ伸ばす
    return big


def distance_inside(m):
    """中の各点から輪郭(外の点)までの距離(px)"""
    H, W = m.shape
    pad = np.zeros((H + 2, W + 2), dtype=bool)
    pad[1:-1, 1:-1] = m
    pad[0, 1:-1] = m[0]                                     # 上の端(手首の先)は外にしない
    out = ~pad
    out[0, :] = False
    nb = np.zeros_like(pad)
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            nb |= np.roll(np.roll(pad, dy, 0), dx, 1)
    edge = out & nb
    ey, ex = np.nonzero(edge)
    iy, ix = np.nonzero(pad)
    d = np.full(len(iy), 1e9)
    for s in range(0, len(ey), 256):
        dd = np.hypot(iy[:, None] - ey[None, s:s + 256], ix[:, None] - ex[None, s:s + 256]).min(1)
        d = np.minimum(d, dd)
    dt = np.zeros((H + 2, W + 2))
    dt[iy, ix] = d - 0.5
    return dt[1:-1, 1:-1]


def blur(a, sigma):
    r = int(sigma * 3) + 1
    k = np.exp(-0.5 * (np.arange(-r, r + 1) / sigma) ** 2)
    k /= k.sum()
    p = np.pad(a, r, mode="edge")
    p = np.apply_along_axis(lambda v: np.convolve(v, k, mode="valid"), 0, p)
    p = np.apply_along_axis(lambda v: np.convolve(v, k, mode="valid"), 1, p)
    return p


def smooth_distance(m):
    """輪郭の 1px の階段をならした距離(中が +・外が −)"""
    top = np.zeros_like(m)
    top[0] = m[0]
    din = distance_inside(m)
    dout = distance_inside(~m | top)       # 外側の距離(上の端は外にしない)
    return blur(din - dout, SDF_BLUR)


def sphere_mesh(dt):
    H, W = dt.shape
    cs, rs = [], []
    for yy in range(H):
        y = yy - PAD + 0.5
        T = THICK
        k = min(1.0, max(0.0, (y - 25) / 20.0))
        kk = min(1.0, max(0.0, (y - T["HEEL_Y"]) / (T["KNUCKLE_Y"] - T["HEEL_Y"])))
        row = T["WRIST"] + (T["HEEL"] + (T["KNUCKLE"] - T["HEEL"]) * kk - T["WRIST"]) * k
        for xx in range(W):
            rmax = row + T["THENAR_UP"] * math.exp(-0.5 * (((xx + 0.5 - T["THENAR"][0]) ** 2 + (y - T["THENAR"][1]) ** 2) / T["THENAR_R"] ** 2))
            d = dt[yy, xx]
            if d <= 0:
                continue
            if d > 4 and (xx % 2 or yy % 2):                # 奥は 2px おき・縁は 1px おき
                continue
            r = min(d - LINE_OUT, rmax)
            if r < 0.7:
                continue
            cs.append((xx + 0.5, y))
            rs.append(r)
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=2, radius=1.0)
    bm.verts.index_update()
    tv = np.array([v.co[:] for v in bm.verts])
    tf = np.array([[v.index for v in f.verts] for f in bm.faces])
    bm.free()
    cs, rs = np.array(cs), np.array(rs)
    n, nv = len(rs), len(tv)
    cen = np.stack([(cs[:, 0] - CX) * U, np.zeros(n), -cs[:, 1] * U], 1)
    sc = np.stack([rs * U, rs * U * YSCALE, rs * U], 1)
    verts = (cen[:, None, :] + tv[None] * sc[:, None, :]).reshape(-1, 3)
    faces = (tf[None] + (np.arange(n) * nv)[:, None, None]).reshape(-1, 3)
    me = bpy.data.meshes.new("HandR")
    me.vertices.add(len(verts))
    me.vertices.foreach_set("co", verts.ravel())
    me.loops.add(faces.size)
    me.loops.foreach_set("vertex_index", faces.ravel())
    me.polygons.add(len(faces))
    me.polygons.foreach_set("loop_start", np.arange(0, faces.size, 3))
    me.polygons.foreach_set("loop_total", np.full(len(faces), 3))
    me.update(calc_edges=True)
    return me, n


def keep_biggest_island(bm):
    seen, islands = set(), []
    for v in bm.verts:
        if v in seen:
            continue
        stack, isl = [v], []
        seen.add(v)
        while stack:
            x = stack.pop()
            isl.append(x)
            for e in x.link_edges:
                o = e.other_vert(x)
                if o not in seen:
                    seen.add(o)
                    stack.append(o)
        islands.append(isl)
    islands.sort(key=len, reverse=True)
    for isl in islands[1:]:
        bmesh.ops.delete(bm, geom=isl, context="VERTS")


# ---- 骨の線(重み・指に沿った位置の元) ---------------------------------------------
def chains():
    out = {}
    wj = WRIST_JOINT
    for name, f in FINGERS.items():
        j = finger_joints(f)
        out[name] = dict(points=[wj] + j, bones=["palm.R"] + [f"{name}.0{i}.R" for i in (1, 2, 3)],
                         radii=[10, f["r0"], (f["r0"] + f["r1"]) / 2, f["r1"]], blend=[6.0, 3.6, 3.2])
    t = THUMB
    out["thumb"] = dict(points=[wj, t["cmc"], t["mcp"], t["ip"], t["tip"]],
                        bones=["palm.R", "thumb.01.R", "thumb.02.R", "thumb.03.R"],
                        radii=[11, 11, 10, 8.5], blend=[9.0, 5.5, 4.5])
    out["wrist"] = dict(points=[(WRIST_JOINT[0], -PAD), WRIST_JOINT, PALM_CENTER], bones=["wrist.R", "palm.R"],
                        radii=[20, 18], blend=[7.0])
    return out


def smooth01(x):
    x = np.clip(x, 0, 1)
    return x * x * (3 - 2 * x)


def assign(co, bone_names):
    """頂点ごとに: いちばん近い骨の線・線に沿った位置(px)・線の上の点・骨の重み"""
    n = len(co)
    ch = chains()
    names = list(ch)
    bidx = {b: i for i, b in enumerate(bone_names)}
    best = np.full(n, 1e9)
    best_w = np.zeros((n, len(bone_names)))
    best_c = np.zeros(n, dtype=int)
    best_t = np.zeros(n)
    best_q = np.zeros((n, 3))
    for ci, cname in enumerate(names):
        c = ch[cname]
        pts = [np.array(P(*p)) for p in c["points"]]
        nseg = len(pts) - 1
        dmin = np.full(n, 1e9)
        tsel = np.zeros(n)
        qsel = np.zeros((n, 3))
        cum, lens = 0.0, []
        for s in range(nseg):
            a, b = pts[s], pts[s + 1]
            ab = b - a
            L = float(np.linalg.norm(ab))
            t = np.clip(((co - a) @ ab) / (L * L), 0, 1)
            q = a + t[:, None] * ab
            dn = np.linalg.norm(co - q, axis=1) / (c["radii"][s] * U)
            upd = dn < dmin
            dmin = np.where(upd, dn, dmin)
            tsel = np.where(upd, cum + t * L, tsel)
            qsel[upd] = q[upd]
            cum += L
            lens.append(L)
        joints = np.cumsum(lens)[:-1]
        us = [smooth01((tsel - js) / (2 * c["blend"][k] * U) + 0.5) for k, js in enumerate(joints)]
        full = np.zeros((n, len(bone_names)))
        for s, b in enumerate(c["bones"]):
            lo = us[s - 1] if s > 0 else np.ones(n)
            hi = us[s] if s < nseg - 1 else np.zeros(n)
            full[:, bidx[b]] += np.clip(lo - hi, 0, 1)
        upd = dmin < best
        best = np.where(upd, dmin, best)
        best_w[upd] = full[upd]
        best_c[upd] = ci
        best_t[upd] = tsel[upd] / U
        best_q[upd] = qsel[upd]
    return dict(W=best_w, chain=best_c, t=best_t, q=best_q, names=names,
                lens={k: [float(np.linalg.norm(np.array(P(*v["points"][i + 1])) - np.array(P(*v["points"][i]))) / U)
                          for i in range(len(v["points"]) - 1)] for k, v in ch.items()})


BONES = (["wrist.R", "palm.R"] + [f"{n}.0{i}.R" for n in FINGERS for i in (1, 2, 3)]
         + [f"thumb.0{i}.R" for i in (1, 2, 3)])


def tip_param(A):
    """指ごとに、第 2 関節(0)→ 指先(1)と、最後の節の中の位置(0〜1)"""
    n = len(A["t"])
    s = np.zeros(n)
    u = np.full(n, -1.0)
    for ci, name in enumerate(A["names"]):
        if name == "wrist":
            continue
        L = A["lens"][name]
        sel = A["chain"] == ci
        t = A["t"]
        s[sel] = np.clip((t[sel] - (L[0] + L[1])) / (L[2] + L[3]), 0, 1)
        u[sel] = (t[sel] - (L[0] + L[1] + L[2])) / L[3]
    return s, u


def build_mesh():
    dt = smooth_distance(load_mask())
    me, nsph = sphere_mesh(dt)
    ob = bpy.data.objects.new("HandR", me)
    bpy.context.scene.collection.objects.link(ob)
    bpy.context.view_layer.objects.active = ob
    ob.select_set(True)
    me.remesh_voxel_size = VOXEL
    me.remesh_voxel_adaptivity = 0.0
    bpy.ops.object.voxel_remesh()
    me = ob.data
    bm = bmesh.new()
    bm.from_mesh(me)
    keep_biggest_island(bm)
    bmesh.ops.dissolve_degenerate(bm, dist=1e-5, edges=bm.edges[:])
    bmesh.ops.remove_doubles(bm, verts=bm.verts[:], dist=1e-5)
    for _ in range(SMOOTH_ITERS):
        bmesh.ops.smooth_vert(bm, verts=bm.verts[:], factor=0.5, use_axis_x=True, use_axis_y=True, use_axis_z=True)
    # 指先を薄く・細く、指の腹を少しふくらませる
    bm.verts.ensure_lookup_table()
    co = np.array([v.co[:] for v in bm.verts])
    A = assign(co, BONES)
    s, u = tip_param(A)
    q = A["q"]
    narrow = 1 - TIP_NARROW * s
    co[:, 0] = q[:, 0] + (co[:, 0] - q[:, 0]) * narrow
    co[:, 2] = q[:, 2] + (co[:, 2] - q[:, 2]) * narrow
    bump = np.where((u > 0) & (u < 1), np.sin(np.pi * np.clip(u * 1.05, 0, 1)) ** 2, 0.0)
    ysc = (1 - TIP_THIN * s) * np.where(co[:, 1] < 0, 1 + PAD_BULGE * bump, 1.0)
    co[:, 1] *= ysc
    for v, c in zip(bm.verts, co):
        v.co = c
    # 手首を平らに切ってふたをする(ふたの縁は線の太さ 0。画面には必ず真横から映る)
    res = bmesh.ops.bisect_plane(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:], dist=1e-6,
                                 plane_co=P(CX, CUT_Y), plane_no=(0, 0, 1), clear_outer=True)
    rim = [e for e in res["geom_cut"] if isinstance(e, bmesh.types.BMEdge)]
    fill = bmesh.ops.triangle_fill(bm, edges=rim, use_beauty=True)
    cap = [f for f in fill["geom"] if isinstance(f, bmesh.types.BMFace)]
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    for f in bm.faces:
        f.smooth = True
    for f in cap:
        f.smooth = False
    for e in rim:
        e.smooth = False
    bm.faces.index_update()
    cap_idx = [f.index for f in cap]
    bm.to_mesh(me)
    bm.free()
    me.update()
    # Freestyle 用: ふたの面に印(線を引かない)
    fm = me.attributes.get("freestyle_face") or me.attributes.new("freestyle_face", "BOOLEAN", "FACE")
    vals = np.zeros(len(me.polygons), dtype=bool)
    vals[cap_idx] = True
    fm.data.foreach_set("value", vals)
    for nm, col in (("HandSkin", (0.99, 0.81, 0.75, 1.0)), ("HandLine", (0.3, 0.12, 0.1, 1.0))):
        mat = bpy.data.materials.new(nm)          # 中身は render_hand.py が入れる
        mat.diffuse_color = col
        me.materials.append(mat)
    return ob, nsph


def build_armature():
    arm = bpy.data.armatures.new("HandRig")
    rig = bpy.data.objects.new("HandRig", arm)
    bpy.context.scene.collection.objects.link(rig)
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.select_all(action="DESELECT")
    rig.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")
    eb = arm.edit_bones
    palm_n = Vector((0, -1, 0))

    def bone(name, a, b, parent=None, zdir=palm_n, connect=False, yy=0.0):
        e = eb.new(name)
        e.head, e.tail = P(a[0], a[1], yy), P(b[0], b[1], yy)
        e.align_roll(zdir)
        if parent:
            e.parent = eb[parent]
            e.use_connect = connect
        return e

    bone("wrist.R", (WRIST_JOINT[0], CUT_Y), WRIST_JOINT)
    bone("palm.R", WRIST_JOINT, FINGERS["middle"]["mcp"], "wrist.R", connect=True)
    for name, f in FINGERS.items():
        j = finger_joints(f)
        par = "palm.R"
        for i in range(3):
            bone(f"{name}.0{i+1}.R", j[i], j[i + 1], par, connect=(i > 0), yy=JOINT_BACK)
            par = f"{name}.0{i+1}.R"
    t = THUMB
    td = (P(*t["tip"]) - P(*t["mcp"])).normalized()
    side = Vector((0, -1, 0)).cross(td)
    if side.z > 0:
        side = -side
    tz = (palm_n * 0.75 + side * 0.65).normalized()      # 親指の腹は「手のひら側 + 指のある側」
    pts = [t["cmc"], t["mcp"], t["ip"], t["tip"]]
    par = "palm.R"
    for i in range(3):
        bone(f"thumb.0{i+1}.R", pts[i], pts[i + 1], par, zdir=tz, connect=(i > 0))
        par = f"thumb.0{i+1}.R"
    bpy.ops.object.mode_set(mode="OBJECT")
    assert sorted(b.name for b in arm.bones) == sorted(BONES), [b.name for b in arm.bones]
    return rig


def seg_dist2(px, py, a, b):
    ax, ay = a
    bx, by = b
    L2 = (bx - ax) ** 2 + (by - ay) ** 2
    t = np.clip(((px - ax) * (bx - ax) + (py - ay) * (by - ay)) / L2, 0, 1)
    return np.hypot(px - (ax + t * (bx - ax)), py - (ay + t * (by - ay))), t


def paint(ob, A):
    """影の場所・爪・線の太さを頂点に塗る(形まかせにしない)"""
    me = ob.data
    n = len(me.vertices)
    co = np.empty(n * 3)
    me.vertices.foreach_get("co", co)
    co = co.reshape(n, 3)
    no = np.empty(n * 3)
    me.vertices.foreach_get("normal", no)
    no = no.reshape(n, 3)
    x = co[:, 0] / U + CX
    y = -co[:, 2] / U
    front = smooth01((-no[:, 1] - 0.05) / 0.3)            # 手のひら側だけ
    back = no[:, 1] > 0.25
    # --- 影(px 単位の「境目からの距離」。+ が影の中) ---
    d = np.full(n, -9.0)
    # 1) 親指の付け根の弧: 親指の丘の縁に沿う三日月(見本の濃い所: (104,52) → (66,90))
    tx, ty, R = 66.0, 52.0, 38.0
    ang = np.degrees(np.arctan2(y - ty, x - tx))          # 0 = 右・90 = 下
    rr = np.hypot(x - tx, y - ty)
    k = np.clip((ang - 2.0) / 86.0, 0, 1)
    wdt = 7.5 * np.sin(np.pi * k) ** 0.75
    cres = np.minimum(rr - R, R + wdt - rr)
    cres = np.where((ang > 2) & (ang < 88), cres, -9.0)
    d = np.maximum(d, cres)
    # 2) 指の付け根の浅い影: 細い帯(見本の横のしわ (87,97)-(127,93))
    ds, ts = seg_dist2(x, y, (88.0, 97.0), (126.0, 93.5))
    d = np.maximum(d, (1.25 * np.sin(np.pi * np.clip(ts, 0.02, 0.98)) ** 0.5) - ds)
    # 3) 指の股のすぐ下の小さな影
    for (wx, wy) in WEBS[1:]:
        vx, vy = PALM_CENTER[0] - wx, PALM_CENTER[1] - wy
        m = math.hypot(vx, vy)
        ds, _ = seg_dist2(x, y, (wx + vx / m * 2.5, wy + vy / m * 2.5), (wx + vx / m * 7.5, wy + vy / m * 7.5))
        d = np.maximum(d, 2.6 - ds)
    shade = np.clip(0.5 + d / 6.0, 0, 1) * front
    # 5) 手の甲側: 指の股の上に小さな影 = 握った時に拳の山と山の間の谷になる(無いとミトンに見える)
    db = np.full(n, -9.0)
    for (wx, wy) in WEBS[1:]:
        vx, vy = PALM_CENTER[0] - wx, PALM_CENTER[1] - wy
        m = math.hypot(vx, vy)
        ds, _ = seg_dist2(x, y, (wx + vx / m * 1.5, wy + vy / m * 1.5), (wx + vx / m * 11.0, wy + vy / m * 11.0))
        db = np.maximum(db, 2.4 - ds)
    # 6) 手の甲側の淡い気配(見本 hand_cover_r): 拳の山から手首へ向かう腱の細い筋・第 2 関節の短い横の筋
    ch = chains()
    fdir = {}
    for name in FINGERS:
        pts = ch[name]["points"]
        mx_, my_ = pts[1]
        vx, vy = WRIST_JOINT[0] - mx_, WRIST_JOINT[1] - my_
        m = math.hypot(vx, vy)
        ds, ts = seg_dist2(x, y, (mx_ + vx / m * 4.0, my_ + vy / m * 4.0), (mx_ + vx / m * 17.0, my_ + vy / m * 17.0))
        db = np.maximum(db, 0.95 * np.sin(np.pi * np.clip(ts, 0.03, 0.97)) ** 0.6 - ds)
        dx, dy = pts[4][0] - pts[1][0], pts[4][1] - pts[1][1]
        m = math.hypot(dx, dy)
        fdir[name] = (dx / m, dy / m)
        px_, py_ = pts[2]
        ds, ts = seg_dist2(x, y, (px_ + dy / m * 3.0, py_ - dx / m * 3.0), (px_ - dy / m * 3.0, py_ + dx / m * 3.0))
        db = np.maximum(db, 0.7 - ds)
    backf = smooth01((no[:, 1] - 0.05) / 0.3)
    shade = np.maximum(shade, np.clip(0.5 + db / 6.0, 0, 1) * backf)
    # --- 握った時だけ出す線(青のチャンネル。render_hand.py が握りの量に合わせて出す) ---
    #   a) 指の横の面(隣の指と向き合う側)= 握ると指と指の境目の線になる
    #   b) 手の甲側: 拳の山と山の間から指の股までの細い線
    grip = np.zeros(n)
    qq = A["q"]
    for ci, name in enumerate(A["names"]):
        if name in ("wrist", "thumb"):
            continue
        dx, dy = fdir[name]
        L = A["lens"][name]
        along = A["t"] - L[0]
        nlat = no[:, 0] * (-dy) + (-no[:, 2]) * dx          # 絵の座標での横向きの成分(+ = 指の進む向きの右)
        ox = x - (qq[:, 0] / U + CX)
        oy = y - (-qq[:, 2] / U)
        cross = dx * oy - dy * ox                            # + = 親指側
        side_ok = np.ones(n, dtype=bool)
        if name == "index":
            side_ok = cross < 0                              # 外側(親指側)は輪郭なので要らない
        if name == "pinky":
            side_ok = cross > 0
        v = smooth01((np.abs(nlat) - 0.80) / 0.12) * smooth01((along - 2.0) / 5.0)
        grip = np.where((A["chain"] == ci) & side_ok, np.maximum(grip, v), grip)
    names4 = list(FINGERS)
    for i in range(3):
        a_, b_ = ch[names4[i]]["points"][1], ch[names4[i + 1]]["points"][1]
        mx_, my_ = (a_[0] + b_[0]) / 2, (a_[1] + b_[1]) / 2
        vx, vy = WRIST_JOINT[0] - mx_, WRIST_JOINT[1] - my_
        m = math.hypot(vx, vy)
        wx, wy = WEBS[i + 1]
        ds, ts = seg_dist2(x, y, (mx_ + vx / m * 3.0, my_ + vy / m * 3.0), (wx, wy))
        grip = np.maximum(grip, smooth01((1.0 - ds) / 0.6) * backf)
    # --- 爪(手の甲側・最後の節) ---
    s, u = tip_param(A)
    q = A["q"]
    lat = np.hypot(co[:, 0] - q[:, 0], co[:, 2] - q[:, 2]) / U       # 骨の線からの横のずれ(px)
    nail = np.zeros(n)
    for ci, name in enumerate(A["names"]):
        if name == "wrist":
            continue
        L3 = A["lens"][name][3]
        half = 3.7 if name != "thumb" else 4.4
        sel = (A["chain"] == ci) & back & (u > 0)
        dn = np.minimum(np.minimum((u - 0.46) * L3, (0.86 - u) * L3), half - lat)
        nail = np.where(sel, np.clip(0.5 + dn / 3.0, 0, 1), nail)
    col = me.color_attributes.new("shade", "FLOAT_COLOR", "POINT")
    data = np.zeros((n, 4))
    data[:, 0] = shade
    data[:, 1] = nail
    data[:, 2] = grip
    data[:, 3] = 1
    col.data.foreach_set("color", data.ravel())
    # --- 線の太さ(指先・指の股は細く、手首の切り口は 0) ---
    lw = np.ones(n)
    lw = np.minimum(lw, 1.0 - 0.30 * smooth01((s - 0.78) / 0.2))
    for (wx, wy) in WEBS:
        lw = np.minimum(lw, 0.5 + 0.5 * smooth01((np.hypot(x - wx, y - wy) - 2.0) / 6.0))
    # 注: 太さを急に変えると、その段がカメラを向いた指で「指輪のような輪」に見える(試して分かった)。
    #     太さの変化はゆるく(指先 9px・指の股 6px かけて)。関節の折れ目だけ 0 にする案は輪が出たのでやめた
    # 手のひら側を向く面(指の腹・親指の内側・手のひら)は細く: 握った時に面どうしが触れる所で、
    # 殻が相手の面から飛び出して細い線が散るのを抑える。横と甲は 1 のまま(輪郭は変わらない)
    lw = np.minimum(lw, 1.0 - 0.65 * smooth01((-no[:, 1] - 0.15) / 0.6))
    lw = np.minimum(lw, smooth01((y - CUT_Y - 0.2) / 3.0))
    vg = ob.vertex_groups.new(name="line_w")
    vals = np.round(lw, 2)
    for v in np.unique(vals):
        if v > 0:
            vg.add(np.nonzero(vals == v)[0].tolist(), float(v), "REPLACE")
    return {"shade_verts": int((shade > 0.5).sum()), "nail_verts": int((nail > 0.5).sum())}


def smooth_normals(ob):
    """影の境目がでこぼこにならないよう、ならした法線を持たせる(形は変えない)"""
    me = ob.data
    n = len(me.vertices)
    no = np.empty(n * 3)
    me.vertices.foreach_get("normal", no)
    no = no.reshape(n, 3)
    ne = len(me.edges)
    ev = np.empty(ne * 2, dtype=np.int64)
    me.edges.foreach_get("vertices", ev)
    ev = ev.reshape(ne, 2)
    sharp = np.zeros(ne, dtype=bool)
    me.edges.foreach_get("use_edge_sharp", sharp)
    ev = ev[~sharp]
    fixed = np.zeros(n, dtype=bool)
    co = np.empty(n * 3)
    me.vertices.foreach_get("co", co)
    fixed[(-co.reshape(n, 3)[:, 2] / U) < CUT_Y + 0.05] = True     # ふたと縁はそのまま
    base = no.copy()
    for _ in range(NORMAL_SMOOTH):
        acc = no.copy()
        np.add.at(acc, ev[:, 0], no[ev[:, 1]])
        np.add.at(acc, ev[:, 1], no[ev[:, 0]])
        acc /= np.linalg.norm(acc, axis=1, keepdims=True) + 1e-12
        no = np.where(fixed[:, None], base, acc)
    me.normals_split_custom_set_from_vertices(no.tolist())


def knuckle_key(ob):
    """握った時の拳の山(直しの形)。手の甲側で、指の付け根の関節の上を少し盛り、間を少しへこませる"""
    me = ob.data
    n = len(me.vertices)
    co = np.empty(n * 3)
    me.vertices.foreach_get("co", co)
    co = co.reshape(n, 3)
    no = np.empty(n * 3)
    me.vertices.foreach_get("normal", no)
    no = no.reshape(n, 3)
    x = co[:, 0] / U + CX
    y = -co[:, 2] / U
    back = smooth01((no[:, 1] + 0.1) / 0.5)
    d = np.zeros(n)
    mcps = [FINGERS[k]["mcp"] for k in FINGERS]
    for (mx_, my_) in mcps:
        d += KNUCKLE_UP * np.exp(-((x - mx_) ** 2 + (y - my_) ** 2) / (2 * 4.6 ** 2))
    for i in range(3):
        mx_, my_ = (mcps[i][0] + mcps[i + 1][0]) / 2, (mcps[i][1] + mcps[i + 1][1]) / 2
        d -= KNUCKLE_DOWN * np.exp(-((x - mx_) ** 2 + (y - my_) ** 2) / (2 * 3.0 ** 2))
    ob.shape_key_add(name="Basis")
    k = ob.shape_key_add(name="knuckle")
    co2 = co.copy()
    co2[:, 1] += d * back * U
    k.data.foreach_set("co", co2.ravel())
    k.value = 0.0
    return {"knuckle_max_px": round(float((d * back).max()), 2)}


def set_weights(ob, rig, A):
    me = ob.data
    n = len(me.vertices)
    W = A["W"]
    ne = len(me.edges)
    ev = np.empty(ne * 2, dtype=np.int64)
    me.edges.foreach_get("vertices", ev)
    ev = ev.reshape(ne, 2)
    deg = np.zeros(n)
    np.add.at(deg, ev[:, 0], 1)
    np.add.at(deg, ev[:, 1], 1)
    for _ in range(5):                                   # 面の上でならす
        acc = np.zeros_like(W)
        np.add.at(acc, ev[:, 0], W[ev[:, 1]])
        np.add.at(acc, ev[:, 1], W[ev[:, 0]])
        W = 0.5 * W + 0.5 * acc / deg[:, None]
    order = np.argsort(-W, axis=1)
    keep = np.zeros_like(W, dtype=bool)
    np.put_along_axis(keep, order[:, :4], True, axis=1)
    W = np.where(keep & (W > 0.01), W, 0)
    W /= W.sum(1, keepdims=True)
    for bi, bname in enumerate(BONES):
        vg = ob.vertex_groups.new(name=bname)
        colw = W[:, bi]
        idx = np.nonzero(colw > 0)[0]
        vals = np.round(colw[idx], 3)
        for v in np.unique(vals):
            vg.add(idx[vals == v].tolist(), float(v), "REPLACE")
    return {"verts": n, "max_infl": int((W > 0).sum(1).max())}


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    ob, nsph = build_mesh()
    rig = build_armature()
    me = ob.data
    n = len(me.vertices)
    co = np.empty(n * 3)
    me.vertices.foreach_get("co", co)
    A = assign(co.reshape(n, 3), BONES)
    info = set_weights(ob, rig, A)
    info.update(paint(ob, A))
    smooth_normals(ob)
    info.update(knuckle_key(ob))
    ob.parent = rig
    md = ob.modifiers.new("Armature", "ARMATURE")
    md.object = rig
    cs = ob.modifiers.new("CorrectiveSmooth", "CORRECTIVE_SMOOTH")
    cs.iterations = 40        # 多めにならす = 関節の折れ目のめり込みが減る(check_hand.py で 2.7% → 1.9%)
    cs.factor = 0.6
    cs.rest_source = "ORCO"
    cs.use_only_smooth = False
    # 輪郭線 = 裏返しの殻(太さは頂点ごと)
    so = ob.modifiers.new("Outline", "SOLIDIFY")
    so.thickness = LINE_W * U
    so.offset = 1.0
    so.use_flip_normals = True
    so.use_rim = False
    so.use_quality_normals = True
    so.material_offset = 1
    so.vertex_group = "line_w"
    so.thickness_vertex_group = 0.0
    spec = {"fingers": {k: finger_joints(f) for k, f in FINGERS.items()}, "thumb": THUMB,
            "unit": U, "cx": CX, "wrist_joint": WRIST_JOINT, "cut_y": CUT_Y, "line_w": LINE_W}
    rig["hand_spec"] = json.dumps(spec)
    bpy.ops.wm.save_as_mainfile(filepath=OUT)
    info.update(spheres=nsph, faces=len(me.polygons), out=OUT, dims=[round(v, 4) for v in ob.dimensions])
    print("RESULT " + json.dumps(info))


main()
