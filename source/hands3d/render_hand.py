"""3D の手をアニメ調(セル塗り + 輪郭線・透過・平行投影)で描き出す。2 回目の作り。

使い方(窓を出さない):
  B=/opt/homebrew/bin/blender
  # 全部(開いた手・手の甲・開く→握る 8 コマ・力を抜いた手・塗り A/B・線の比べ + 等倍 + 見比べの絵 + 数字)
  $B -b --factory-startup --python-exit-code 1 --python source/hands3d/render_hand.py -- --all
  # 姿の名前で 1 枚(open / fist / relax / open_back / fist_back / relax_back)
  $B -b --factory-startup --python source/hands3d/render_hand.py -- --pose relax --out /tmp/x.png
  # 値で 1 枚(手の動きの取り込みとつなぐ受け口。姿の名前はこの値の組の別名)
  $B -b ... -- --hand '{"thumb":0.2,"index":0,"middle":1,"ring":1,"pinky":1,"rotX":0,"palmTwist":0,"rotZ":0}'
  # 姿の名前 + 一部だけ上書き / 塗りと線を選ぶ
  $B -b ... -- --pose fist --hand '{"rotX":1}' --shade B --line freestyle
  # 関節の角度(度)をじかに渡す(値の上に重ねる。指 = [付け根, 第 2, 第 1]。
  #   親指 = [起こす, 指の方へ倒す, ひねり, 第 2, 第 1])
  $B -b ... -- --angles '{"index":[20,30,15]}'

値の意味:
  thumb / index / middle / ring / pinky  指の曲げ 0(伸ばす)〜 1(握る)
  rotX       0 = 手のひら正面 〜 1 = 手の甲正面(手首を通る縦の軸まわりに 180 度 × rotX)
  palmTwist  ひねり(度。rotX と同じ軸に足す)
  rotZ       傾き(度。画面の中で手首の切り口を中心に回す。+ = 時計回り)
塗り: A = くっきり 2 段 / B = 境目をやわらかくぼかした淡い影(今の 2D の絵に近い)
線:   hull = 裏返しの殻(頂点ごとに太さ)/ freestyle

絵の枠は手の大きさに合わせて自動で決まる(4 の倍数)。絵ごとに <名前>.json を書く:
  size_4x / size_1x            絵の大きさ
  wrist_cut_px_4x / _1x        手首の切り口の真ん中(リグの手首に置く点)
  wrist_joint_px_4x / _1x      手首の関節
  ref00_px_4x                  見本の絵(hand_open_r.png)の (0,0) が来る px(回していない時だけ意味がある)
  px_per_ref                   見本の 1px が 4 倍の絵で何 px か
hand.blend が無ければ build_hand.py を先に流す。
"""
import bpy, sys, os, math, json, time, subprocess
import numpy as np
from mathutils import Vector, Matrix, Quaternion

HERE = os.path.dirname(os.path.abspath(__file__))
BLEND = os.path.join(HERE, "hand.blend")
OUTDIR = os.path.join(HERE, "out")

# ---- 見本(hand_open_r.png)から測った色 ------------------------------------------
SKIN = (254, 232, 224)       # 肌(中の中央値)
SHADE = (251, 216, 208)      # 影 1 段目
SHADE2 = (246, 203, 194)     # 影 2 段目
SHADE_B = (247, 208, 199)    # 塗り B(ぼかし)のいちばん濃い所
NAIL = (255, 241, 237)       # 爪(肌より少し明るい面。線は引かない)
LINE = (160, 100, 89)        # 線(塗りに近い濃い色 = 見本の線の芯 (146,84,74) を少し明るく)
LIGHT = (-0.55, -0.60, 0.58)  # 光: 画面の左上・手前から(手を回しても画面に対して同じ)

PX_PER_IMG = 760.0 / 193.0   # 見本の 1px が 4 倍の絵で何 px か(見本の手の高さ 193px → 760px)
MARGIN = 12                  # 枠の余白(4 倍の px)
U = 0.01
FINGERS = ["index", "middle", "ring", "pinky"]


def lin(c):
    def f(v):
        v /= 255.0
        return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
    return (f(c[0]), f(c[1]), f(c[2]), 1.0)


# ---- 姿 = 値の組の別名 ----------------------------------------------------------
HAND_KEYS = ["thumb", "index", "middle", "ring", "pinky", "rotX", "palmTwist", "rotZ"]
# 足した値(無くてもよい。下ろした手・そろえた手・握った手の向きを見本に合わせるのに要った)
#   spread   指の開き 1 = 開いた見本のまま 〜 0 = そろえる(無い時は、曲げた量から自動)
#   thumbIn  親指を人差し指の横へ寄せる 0〜1
#   pitch    手首を中心に、手先を手前(+)/奥(−)へ倒す(度)
#   wristFlex 手首の関節を曲げる(度。+ = 手のひら側へ・− = 甲側へ反らす)
OPT_KEYS = ["spread", "thumbIn", "pitch", "wristFlex"]
ZERO = dict(thumb=0.0, index=0.0, middle=0.0, ring=0.0, pinky=0.0, rotX=0.0, palmTwist=0.0, rotZ=0.0)
POSES = {
    "open": dict(ZERO),
    "fist": dict(ZERO, thumb=1.0, index=1.0, middle=1.0, ring=1.0, pinky=1.0),
    "relax": dict(ZERO, thumb=0.20, index=0.20, middle=0.27, ring=0.33, pinky=0.38),
}
for _k in list(POSES):
    POSES[_k + "_back"] = dict(POSES[_k], rotX=1.0)
# 今の手の絵(見本のレイヤー)に当たる姿。値は fit/params.json(絵を見て決めた物 + fit_hand.py で合わせた物)
FIT_POSE = {"hand_open_r": "open", "hand_rest_r": "rest", "hand_cover_r": "cover", "hand_fist_r": "fistref"}
_pp = os.path.join(HERE, "fit", "params.json")
if os.path.exists(_pp):
    for _ref, _v in json.load(open(_pp)).items():
        POSES[FIT_POSE[_ref]] = dict(ZERO, **{k: v for k, v in _v["hand"].items() if k != "scale"})

# 曲げ 1 の時の角度(度)。指先が手のひらに触れて止まる所まで(check_hand.py でめり込みを数えて決めた)
FINGER_MAX = {"index": (85, 92, 52), "middle": (86, 92, 52), "ring": (87, 92, 52), "pinky": (88, 92, 50)}
THUMB_IN_DEG = 60.0                  # thumbIn = 1 で親指を人差し指の横へ寄せる角度
THUMB_MAX = (66, -55, -25, 60, 75)      # 起こす・指の方へ倒す・ひねり・第 2 関節・第 1 関節
# 握った時の指の向き(そろえた向きからの扇。度)
FAN = {"index": -9.0, "middle": -3.0, "ring": 3.0, "pinky": 9.5}
# 開く → 握る 8 コマの時刻(コマごとの変化の量がそろうように check_hand.py --retime で出した)
CURL_T = [0.0, 0.25, 0.351, 0.439, 0.525, 0.596, 0.672, 1.0]


def clamp01(x):
    return max(0.0, min(1.0, float(x)))


def ease(x):
    x = clamp01(x)
    return x * x * (3 - 2 * x)


def joint_angles(hand):
    """値(0〜1)→ 関節の角度(度)。3 つの関節を一緒に巻く(付け根だけ少し遅れる)"""
    out = {}
    for k in FINGERS:
        c = clamp01(hand.get(k, 0.0))
        m = FINGER_MAX[k]
        out[k] = [m[0] * c ** 1.15, m[1] * c, m[2] * c]
    c = clamp01(hand.get("thumb", 0.0))
    up = ease(c * 1.6)                   # 先に手のひら側へ起こす(指の上を通す)
    fl = clamp01((c - 0.15) / 0.85)      # それから人差し指と中指の上にかぶせる
    t = THUMB_MAX
    out["thumb"] = [t[0] * up, t[1] * fl, t[2] * fl, t[3] * fl, t[4] * fl]
    mean = sum(clamp01(hand.get(k, 0.0)) for k in FINGERS) / 4
    out["close"] = ease(mean * 1.5)      # 指をそろえる量(握るほどそろう)
    if hand.get("spread") is not None:
        out["close"] = max(out["close"], 1.0 - clamp01(hand["spread"]))
    out["thumb_in"] = clamp01(hand.get("thumbIn", 0.0))
    out["grip"] = mean
    return out


def curl_hand(t):
    """開く(0)→ 握る(1)の値の組。小指側から巻き、親指は最後にかぶせる"""
    # 人が握る順: 4 本の指が小指側から巻く(0〜0.72)→ 親指が外からかぶさる(0.5〜1)
    start = {"pinky": 0.0, "ring": 0.04, "middle": 0.08, "index": 0.12}
    h = dict(ZERO)
    for k in FINGERS:
        h[k] = clamp01((t - start[k]) / 0.60)
    h["thumb"] = 0.16 * clamp01(t / 0.5) + 0.84 * clamp01((t - 0.5) / 0.5)
    return h


def apply_pose(rig, hand, angles=None):
    pose = joint_angles(hand)
    if angles:
        pose.update(angles)
    spec = json.loads(rig["hand_spec"])
    pb = rig.pose.bones
    for b in pb:
        b.rotation_mode = "QUATERNION"
        b.rotation_quaternion = Quaternion()
    fj = spec["fingers"]

    def dirv(name):
        a, b = Vector(fj[name][0]), Vector(fj[name][3])
        return (b - a).normalized()
    target = (dirv("middle") + dirv("ring")).normalized()
    for name in FINGERS:
        ang = pose[name]
        d = dirv(name)
        cur = math.atan2(d.x, d.y)
        # 扇は握った時だけ(伸ばしてそろえた指はほぼ平行)
        tgt = math.atan2(target.x, target.y) + math.radians(FAN[name]) * (0.3 + 0.7 * clamp01(pose.get("grip", 0.0) * 1.5))
        phi = (tgt - cur) * pose.get("close", 0.0)
        b1 = pb[f"{name}.01.R"]
        zaxis = (b1.bone.matrix_local.to_3x3() @ Vector((0, 0, 1)))
        sign = 1.0 if zaxis.y < 0 else -1.0
        R = Matrix.Rotation(sign * phi, 4, "Z") @ Matrix.Rotation(math.radians(ang[0]), 4, "X")
        b1.rotation_quaternion = R.to_quaternion()
        pb[f"{name}.02.R"].rotation_quaternion = Quaternion((1, 0, 0), math.radians(ang[1]))
        pb[f"{name}.03.R"].rotation_quaternion = Quaternion((1, 0, 0), math.radians(ang[2]))
    th = list(pose["thumb"])
    th[1] += THUMB_IN_DEG * pose.get("thumb_in", 0.0)
    R = (Matrix.Rotation(math.radians(th[1]), 4, "Z") @ Matrix.Rotation(math.radians(th[0]), 4, "X")
         @ Matrix.Rotation(math.radians(th[2]), 4, "Y"))
    pb["thumb.01.R"].rotation_quaternion = R.to_quaternion()
    pb["thumb.02.R"].rotation_quaternion = Quaternion((1, 0, 0), math.radians(th[3]))
    pb["thumb.03.R"].rotation_quaternion = Quaternion((1, 0, 0), math.radians(th[4]))
    pb["palm.R"].rotation_quaternion = Quaternion((1, 0, 0), math.radians(float(hand.get("wristFlex", 0.0))))
    # 手ごと回す: どれも手首の切り口の真ん中を通る軸で回す(切り口の位置は動かない)
    piv = cut_point(spec)
    turn = math.radians(180.0 * float(hand.get("rotX", 0.0)) + float(hand.get("palmTwist", 0.0)))
    M = (Matrix.Translation(piv) @ Matrix.Rotation(math.radians(float(hand.get("rotZ", 0.0))), 4, "Y")
         @ Matrix.Rotation(math.radians(float(hand.get("pitch", 0.0))), 4, "X")
         @ Matrix.Rotation(turn, 4, "Z") @ Matrix.Translation(-piv))
    rig.matrix_world = M
    # 握るほど: 拳の山を盛る(直しの形)・指の境目の線を出す
    g = pose.get("grip", 0.0)
    for ob in rig.children:
        if ob.type == "MESH" and ob.data.shape_keys:
            ob.data.shape_keys.key_blocks["knuckle"].value = ease((g - 0.3) / 0.6)
        if ob.type == "MESH" and ob.data.materials and ob.data.materials[0].node_tree:
            nd = ob.data.materials[0].node_tree.nodes.get("GripAmount")
            if nd:
                nd.inputs[1].default_value = ease((g - 0.35) / 0.45)
    bpy.context.view_layer.update()


def cut_point(spec):
    return Vector(((spec["wrist_joint"][0] - spec["cx"]) * spec["unit"], 0, -spec["cut_y"] * spec["unit"]))


# ---- 塗り -----------------------------------------------------------------------
def make_materials(ob):
    skin = ob.data.materials[0]
    line = ob.data.materials[1]
    for m in (skin, line):
        m.use_nodes = True
        m.node_tree.nodes.clear()
    nt = skin.node_tree
    N = nt.nodes.new
    L = nt.links.new
    out = N("ShaderNodeOutputMaterial")
    em = N("ShaderNodeEmission")
    geo = N("ShaderNodeNewGeometry")
    ldir = N("ShaderNodeCombineXYZ"); ldir.name = "LightDir"
    vdir = N("ShaderNodeCombineXYZ"); vdir.name = "ViewDir"
    dotl = N("ShaderNodeVectorMath"); dotl.operation = "DOT_PRODUCT"
    dotv = N("ShaderNodeVectorMath"); dotv.operation = "DOT_PRODUCT"
    L(geo.outputs["Normal"], dotl.inputs[0]); L(ldir.outputs[0], dotl.inputs[1])
    L(geo.outputs["Normal"], dotv.inputs[0]); L(vdir.outputs[0], dotv.inputs[1])
    att = N("ShaderNodeAttribute"); att.attribute_type = "GEOMETRY"; att.attribute_name = "shade"
    sep = N("ShaderNodeSeparateColor")
    L(att.outputs["Color"], sep.inputs[0])

    def band(src, name, falling=True):
        m = N("ShaderNodeMapRange"); m.name = name
        m.interpolation_type = "SMOOTHSTEP"
        m.inputs["To Min"].default_value = 1.0 if falling else 0.0
        m.inputs["To Max"].default_value = 0.0 if falling else 1.0
        L(src, m.inputs["Value"])
        return m.outputs["Result"]

    def mx(a, b):
        m = N("ShaderNodeMath"); m.operation = "MAXIMUM"
        L(a, m.inputs[0]); L(b, m.inputs[1])
        return m.outputs[0]

    s_light = band(dotl.outputs["Value"], "ShadeLight")          # 光に背く所
    s_rim = band(dotv.outputs["Value"], "ShadeRim")              # 縁へ回り込む所
    s_mask = band(sep.outputs[0], "ShadeMask", falling=False)    # 塗った影(親指の付け根の弧・指の付け根)
    sh1 = mx(mx(s_light, s_rim), s_mask)
    amt = N("ShaderNodeMath"); amt.operation = "MULTIPLY"; amt.name = "ShadeAmount"
    L(sh1, amt.inputs[0])
    s2 = band(dotl.outputs["Value"], "Shade2")
    amt2 = N("ShaderNodeMath"); amt2.operation = "MULTIPLY"; amt2.name = "Shade2Amount"
    L(s2, amt2.inputs[0])
    mix1 = N("ShaderNodeMix"); mix1.data_type = "RGBA"; mix1.name = "Mix1"
    mix1.inputs["A"].default_value = lin(SKIN)
    L(amt.outputs[0], mix1.inputs["Factor"])
    mix2 = N("ShaderNodeMix"); mix2.data_type = "RGBA"
    mix2.inputs["B"].default_value = lin(SHADE2)
    L(mix1.outputs["Result"], mix2.inputs["A"]); L(amt2.outputs[0], mix2.inputs["Factor"])
    s_nail = band(sep.outputs[1], "Nail", falling=False)
    namt = N("ShaderNodeMath"); namt.operation = "MULTIPLY"; namt.name = "NailAmount"
    L(s_nail, namt.inputs[0])
    mix3 = N("ShaderNodeMix"); mix3.data_type = "RGBA"
    mix3.inputs["B"].default_value = lin(NAIL)
    L(mix2.outputs["Result"], mix3.inputs["A"]); L(namt.outputs[0], mix3.inputs["Factor"])
    # 握った時だけ出す線(指と指の境目・拳の山の間)
    gband = band(sep.outputs[2], "GripLine", falling=False)
    gamt = N("ShaderNodeMath"); gamt.operation = "MULTIPLY"; gamt.name = "GripAmount"
    gamt.inputs[1].default_value = 0.0
    L(gband, gamt.inputs[0])
    mix4 = N("ShaderNodeMix"); mix4.data_type = "RGBA"
    mix4.inputs["B"].default_value = lin(LINE)
    L(mix3.outputs["Result"], mix4.inputs["A"]); L(gamt.outputs[0], mix4.inputs["Factor"])
    L(mix4.outputs["Result"], em.inputs["Color"])
    L(em.outputs[0], out.inputs["Surface"])
    v = nt.nodes["ViewDir"]
    v.inputs[0].default_value, v.inputs[1].default_value, v.inputs[2].default_value = 0, -1, 0
    lv = Vector(LIGHT).normalized()
    l = nt.nodes["LightDir"]
    l.inputs[0].default_value, l.inputs[1].default_value, l.inputs[2].default_value = lv
    # 線(裏返しの殻): 線の色の面。カメラを向く面(殻の手前側)は描かない
    nt2 = line.node_tree
    o2 = nt2.nodes.new("ShaderNodeOutputMaterial")
    e2 = nt2.nodes.new("ShaderNodeEmission")
    e2.inputs["Color"].default_value = lin(LINE)
    nt2.links.new(e2.outputs[0], o2.inputs["Surface"])
    line.use_backface_culling = True
    return skin


def set_shade(skin, mode, nail=True):
    n = skin.node_tree.nodes

    def rng(name, lo, hi):
        n[name].inputs["From Min"].default_value = lo
        n[name].inputs["From Max"].default_value = hi
    if mode == "A":          # くっきり 2 段(境目は 1px ほどのにじみだけ)
        rng("ShadeLight", 0.30, 0.33)
        rng("ShadeRim", -2.0, -1.9)          # 縁の影は使わない(塗った影と光の影だけ)
        rng("ShadeMask", 0.47, 0.53)
        rng("Shade2", -0.05, -0.02)
        n["ShadeAmount"].inputs[1].default_value = 1.0
        n["Shade2Amount"].inputs[1].default_value = 1.0
        n["Mix1"].inputs["B"].default_value = lin(SHADE)
    else:                    # ぼかした淡い影(1 色へなだらかに)
        rng("ShadeLight", 0.15, 0.80)
        rng("ShadeRim", 0.15, 0.95)
        rng("ShadeMask", 0.10, 0.90)
        rng("Shade2", 0.0, 0.01)
        n["ShadeAmount"].inputs[1].default_value = 0.85
        n["Shade2Amount"].inputs[1].default_value = 0.0
        n["Mix1"].inputs["B"].default_value = lin(SHADE_B)
    rng("Nail", 0.44, 0.56)
    rng("GripLine", 0.40, 0.60)
    n["NailAmount"].inputs[1].default_value = 1.0 if nail else 0.0


def set_line(scene, ob, rig, mode):
    spec = json.loads(rig["hand_spec"])
    ob.modifiers["Outline"].show_render = (mode == "hull")
    ob.modifiers["Outline"].show_viewport = (mode == "hull")
    r = scene.render
    r.use_freestyle = (mode == "freestyle")
    vl = scene.view_layers[0]
    vl.use_freestyle = (mode == "freestyle")
    if mode != "freestyle":
        return
    r.line_thickness_mode = "ABSOLUTE"
    r.line_thickness = 1.0
    fs = vl.freestyle_settings
    fs.use_smoothness = True
    for ls in list(fs.linesets):
        fs.linesets.remove(ls)
    ls = fs.linesets.new("Outline")
    if ls.linestyle is None:
        ls.linestyle = bpy.data.linestyles.new("HandLine")
    ls.select_silhouette = True
    ls.select_border = False
    ls.select_crease = False
    ls.select_contour = False
    ls.select_external_contour = False
    ls.select_edge_mark = False
    ls.select_by_face_marks = True           # 手首のふたの面には線を引かない
    ls.face_mark_negation = "EXCLUSIVE"
    ls.face_mark_condition = "ONE"
    st = ls.linestyle
    st.color = lin(LINE)[:3]
    st.thickness = spec["line_w"] * PX_PER_IMG
    st.thickness_position = "CENTER"
    st.use_chaining = True
    st.caps = "ROUND"


def setup_scene(scene):
    r = scene.render
    r.engine = "BLENDER_EEVEE"
    r.resolution_percentage = 100
    r.film_transparent = True
    r.image_settings.file_format = "PNG"
    r.image_settings.color_mode = "RGBA"
    r.image_settings.color_depth = "8"
    scene.view_settings.view_transform = "Standard"      # 入れた色がそのまま出る(既定の AgX だと変わる)
    scene.view_settings.look = "None"
    try:
        scene.eevee.taa_render_samples = 32
    except Exception:
        pass
    r.filter_size = 1.2
    scene.world = bpy.data.worlds.new("W")
    cam = bpy.data.cameras.new("Cam")
    cam.type = "ORTHO"
    cam.clip_start, cam.clip_end = 0.1, 100
    ob = bpy.data.objects.new("Cam", cam)
    ob.rotation_euler = (math.radians(90), 0, 0)
    scene.collection.objects.link(ob)
    scene.camera = ob
    return ob


def frame(scene, cam, hand_ob, rig):
    """枠を手の大きさに合わせる。手首の位置などを返す"""
    dg = bpy.context.evaluated_depsgraph_get()
    ev = hand_ob.evaluated_get(dg)
    me = ev.to_mesh()
    n = len(me.vertices)
    co = np.empty(n * 3)
    me.vertices.foreach_get("co", co)
    ev.to_mesh_clear()
    co = co.reshape(n, 3)
    M = np.array(hand_ob.matrix_world)
    w = co @ M[:3, :3].T + M[:3, 3]
    S = PX_PER_IMG / U                       # 1 単位が何 px か
    x0, x1, z0, z1 = w[:, 0].min(), w[:, 0].max(), w[:, 2].min(), w[:, 2].max()
    W = int(math.ceil(((x1 - x0) * S + 2 * MARGIN) / 4.0) * 4)
    H = int(math.ceil(((z1 - z0) * S + 2 * MARGIN) / 4.0) * 4)
    cx, cz = (x0 + x1) / 2, (z0 + z1) / 2
    scene.render.resolution_x, scene.render.resolution_y = W, H
    cam.data.sensor_fit = "HORIZONTAL"
    cam.data.ortho_scale = W / S
    cam.location = (cx, -10, cz)

    def px(p):
        return [round((p.x - cx) * S + W / 2, 2), round((cz - p.z) * S + H / 2, 2)]
    spec = json.loads(rig["hand_spec"])
    cut = rig.matrix_world @ cut_point(spec)
    joint = rig.matrix_world @ rig.data.bones["palm.R"].head_local
    ref00 = Vector((-spec["cx"] * U, 0, 0))
    info = {"size_4x": [W, H], "size_1x": [W // 4, H // 4],
            "wrist_cut_px_4x": px(cut), "wrist_joint_px_4x": px(joint), "ref00_px_4x": px(ref00),
            "px_per_ref": round(PX_PER_IMG, 5)}
    info["wrist_cut_px_1x"] = [round(v / 4, 2) for v in info["wrist_cut_px_4x"]]
    info["wrist_joint_px_1x"] = [round(v / 4, 2) for v in info["wrist_joint_px_4x"]]
    return info


def render(scene, cam, rig, hand_ob, skin, job):
    apply_pose(rig, job["hand"], job.get("angles"))
    set_shade(skin, job.get("shade", "A"), job.get("nail", True))
    set_line(scene, hand_ob, rig, job.get("line", "hull"))
    bpy.context.view_layer.update()
    info = frame(scene, cam, hand_ob, rig)
    out = job["out"]
    scene.render.filepath = out
    t = time.time()
    bpy.ops.render.render(write_still=True)
    info.update(hand=job["hand"], shade=job.get("shade", "A"), line=job.get("line", "hull"),
                seconds=round(time.time() - t, 2))
    side = out[:-7] + ".json" if out.endswith("_4x.png") else os.path.splitext(out)[0] + ".json"
    json.dump(info, open(side, "w"), ensure_ascii=False, indent=1)
    return info["seconds"]


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--pose", default="open", help="/".join(POSES))
    ap.add_argument("--hand", help="値の組(JSON)。" + " ".join(HAND_KEYS))
    ap.add_argument("--angles", help="関節の角度(度)をじかに(JSON)")
    ap.add_argument("--shade", default="A", choices=["A", "B"])
    ap.add_argument("--line", default="hull", choices=["hull", "freestyle"])
    ap.add_argument("--no-nail", action="store_true")
    ap.add_argument("--out")
    ap.add_argument("--no-post", action="store_true")
    a = ap.parse_args(argv)
    if not os.path.exists(BLEND):
        subprocess.check_call([bpy.app.binary_path, "-b", "--factory-startup", "--python-exit-code", "1",
                               "--python", os.path.join(HERE, "build_hand.py")])
    bpy.ops.wm.open_mainfile(filepath=BLEND)
    scene = bpy.context.scene
    rig = bpy.data.objects["HandRig"]
    hand_ob = bpy.data.objects["HandR"]
    skin = make_materials(hand_ob)
    cam = setup_scene(scene)
    os.makedirs(OUTDIR, exist_ok=True)
    jobs = []

    def add(name, hand, **kw):
        jobs.append(dict(out=name if os.path.isabs(name) else os.path.join(OUTDIR, name), hand=hand,
                         shade=kw.get("shade", a.shade), line=kw.get("line", a.line),
                         nail=not a.no_nail, angles=kw.get("angles")))
    if a.all:
        names = [("open_palm", POSES["open"]), ("open_back", POSES["open_back"]),
                 ("relax_palm", POSES["relax"]), ("relax_back", POSES["relax_back"])]
        for nm in ("rest", "cover", "fistref"):
            if nm in POSES:
                names.append((nm, POSES[nm]))
        for i, t in enumerate(CURL_T):
            h = curl_hand(t)
            names.append((f"curl_{i+1:02d}_palm", h))
            names.append((f"curl_{i+1:02d}_back", dict(h, rotX=1.0)))
        for nm, h in names:                                   # 塗りは A・B の両方(ファイル名で分ける)
            for sh in ("A", "B"):
                add(f"{nm}_{sh}_4x.png", h, shade=sh)
    else:
        if a.pose not in POSES:
            raise SystemExit(f"知らない姿: {a.pose}({' / '.join(POSES)})")
        h = dict(POSES[a.pose])
        if a.hand:
            extra = json.loads(a.hand)
            bad = [k for k in extra if k not in HAND_KEYS + OPT_KEYS]
            if bad:
                raise SystemExit(f"知らない値: {bad}(使えるのは {HAND_KEYS + OPT_KEYS})")
            h.update(extra)
        add(a.out or f"{a.pose}_{a.shade}_4x.png", h, angles=json.loads(a.angles) if a.angles else None)
    times = {}
    for job in jobs:
        times[os.path.basename(job["out"])] = render(scene, cam, rig, hand_ob, skin, job)
    print("RESULT " + json.dumps({"rendered": len(jobs), "seconds": times}))
    if a.all and not a.no_post:
        subprocess.check_call(["python3", os.path.join(HERE, "post.py")])


if __name__ == "__main__":
    main()
