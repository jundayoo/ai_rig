"""ほっぺに手の身振りの型 3 つ(3D の手)を作って、rig.json の gestures に書く。見本 = source/arm_sheet/cheek1/(じゅんの選び: 3 案とも)。

  python3 source/hands3d/make_cheek.py --model ai6 [--print]
  cheekPalm   右手の手のひらを、右のほっぺにそっと当てる。首を少し手の方へ傾ける(案 1)
  cheekFinger 右手の人差し指を、あごの近くのほっぺに当てる(案 2)
  cheekBoth   両手でほっぺを包む。てれ(案 3)
作り方(拍手 make_clap.py と同じ): 見本の手首・肘・手の向き(points.json)を、顔の幅とあごの先をそろえてあいの画面へ写し、そこへ来る角度を arm_solve.mjs で総当たり → 下の POSE(手で少し直した値)。
  手は上げる → 当てる → 下ろすの全部で 3D の手(じゅん「そもそも3dの手じゃなくね?」「なんで急に3d使わなくしたんよ」= 04fe7d1 の、当てた姿だけ見本から切った 2D の腕の絵に差し替える作りはやめた)。
  見本は数字だけに使う(手首の位置・手の向き・人差し指の曲げ・顔への重なり)。袖は今の前腕の袖のまま(差し替えない)。
  上げ下げ: 動き出して CUT 秒の 1 コマで 2D の手 → 3D の手(半透明で重ねない)・手のひらの側から入る(真横を通さない)・速め(UP 秒)。
  当てたまま止める: 型の loop(当てた姿のまま HOLD 秒)。puppet.playAct(名前, null, null, { hold: true }) で releaseAct() まで続く。
出し方: puppet.playAct('cheekPalm') / puppet.gesture('cheekPalm')。数字の比べは cheek_measure.py
"""
import argparse, json, os, re

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
SHAPES = ["open", "flat", "relax", "fist", "touch", "cup"]          # rig.json の hand3d.shapes の並び
FRONT = 2                 # 手と前腕を描く場所(armFx.frontAfter の 2 番目 = 前髪の前。手がほっぺ・髪の房の手前に来る)
CUT, UP, HOLD, DOWN = 0.07, 0.42, 1.2, 0.46      # 3D の手に替える時刻・上げ終わる・当てたまま・下ろす長さ(秒)
# 姿(arm_solve.mjs の答えから。左右共通): shape = 当てた姿の 3D の手の指の形・mshape = 上げ下げの途中の指の形(無ければ shape)・palm = 当てた姿の手のひらの向き・inpalm = 3D の手に替えた時の向き(真横 ±0.5 を通らない = 手が薄い板に見えない)・
#   hsize = 手の大きさ・sides = 使う腕・head = 首のかしげ angleZ(− = 画面の左 = 右手の方へ)・expr = 表情
# 手首の角度と palm は、手を描いた絵 − 描かない絵ではなく「3D の手だけを描いた絵」で、顔の肌への重なり px・手首 → 指先の向きを測って選んだ(cheek_measure.py)。
#   手は見本どおり顔の輪郭の内側に重なる(じゅん「ほっぺのやつもっと顔に近づけて」。53ec497 は重なり 0〜36px だった)
#   cheekFinger: 指の形 touch(人差し指を 0.33 曲げる = 第 2 関節で 30 度。atlas_shapes.json)。見本は右手の甲が見えて人差し指が内側にある = 左手の形なので、
#   右手の 3D の手では同じ形にならない。人差し指が内側で頬へ向く向き(palm −0.25 = 手のひらの側が少し見える)を選んだ
POSE = {
    "cheekPalm": dict(shoulder=-49, elbow=-121, lift=0.5, short=0.15, wrist=-54, shape="cup", palm=-0.12, inpalm=0.3, hsize=-0.1, sides="r", head=-0.6),
    "cheekFinger": dict(shoulder=-28, elbow=-134, lift=0.55, short=0.35, wrist=-30, shape="touch", mshape="relax", palm=-0.25, inpalm=0.3, hsize=0.1, sides="r", head=0.0),
    "cheekBoth": dict(shoulder=-50, elbow=-119, lift=0.55, short=0.2, wrist=-44, shape="cup", palm=-0.12, inpalm=0.3, hsize=-0.1, sides="rl", head=0.0, expr="doki"),
}
MSHAPE_AT = 0.85          # 途中の指の形 → 当てた姿の指の形に替える所(通り道の u。手が顔の前に来て、ほぼ止まる手前)
ARM = ["shoulder", "elbow", "lift", "short", "wrist"]
# 上げる途中の姿(u = 通り道のどこか 0〜1・肩・肘・lift・short。手首の角度と手のひらの向きは u の割合で寄せる)。左右共通・3 つ共通。cheek_path.mjs で手首が体の真ん中を越えない事を見る
MID = [(0.4, dict(shoulder=5, elbow=-40, lift=0.2, short=0.5, wrist=-40)), (0.7, dict(shoulder=0, elbow=-90, lift=0.4, short=0.6, wrist=-60)), (0.85, dict(shoulder=-30, elbow=-120, lift=0.55, short=0.3, wrist=-50))]


def build(name):
    P = POSE[name]
    sides = ["R" if c == "r" else "L" for c in P["sides"]]
    arm = lambda d: {f"arm{s}_{k}": v for s in sides for k, v in d.items()}
    zero = dict({k: 0 for k in ARM}, hand=0, palm=0, h3d=0, hsize=0, hlen=0, front=FRONT)
    at = dict({k: P[k] for k in ARM}, palm=P["palm"], hlen=0, front=FRONT)
    shape = SHAPES.index(P["shape"]) + 1
    mshape = SHAPES.index(P.get("mshape", P["shape"])) + 1
    eps = 0.002
    K = [[0, arm(zero)]]
    rel = UP + HOLD
    T = rel + DOWN
    back = lambda u: T - u * DOWN / UP

    # 通り道: 下ろした姿 → MID(前腕を手前へ向けて縮めて、手首を胸の前の外寄りに置く)→ 当てた姿。肘は体の前の向き(− の角度)。
    # 肘を外から回すと(53ec497 の後の試し)腕が真横へ広がって羽ばたきに見え、手が縮んで見えた。縮めずに体の前を回すと、手首が体の真ん中を越えて両手が X に重なった(53ec497)。
    # 前腕を手前へ向けて縮める(short)と、手首は体の真ん中の手前にとどまる(cheek_path.mjs の over がいつも −)。キーは 1/60 秒おき(キーの間のなめらかさで、途中で止まって見えないように)
    nodes = [(0.0, dict({k: 0 for k in ARM}, palm=P["inpalm"]))] + [(u, dict(m, palm=P["inpalm"] + (P["palm"] - P["inpalm"]) * u)) for u, m in MID] + [(1.0, {k: at[k] for k in ARM + ["palm"]})]

    def path(u):
        for (u0, a0), (u1, a1) in zip(nodes, nodes[1:]):
            if u <= u1 + 1e-9:
                f = (u - u0) / (u1 - u0)
                return {k: round(a0[k] + (a1[k] - a0[k]) * f, 3) for k in a1}
        return dict(nodes[-1][1])
    sm = lambda x: x * x * (3 - 2 * x)
    n_up, n_dn = round(UP * 60), round(DOWN * 60)
    for i in range(1, n_up):
        K.append([UP * i / n_up, arm(path(sm(i / n_up)))])
    for i in range(1, n_dn):
        K.append([rel + DOWN * i / n_dn, arm(path(1 - sm(i / n_dn)))])

    # 上げる: CUT の 1 コマで 2D の手 → 3D の手(途中の指の形)・MSHAPE_AT で当てた姿の指の形へ
    # 下ろす: 逆。下ろし終わりの手前(back(CUT))で 2D の手へ
    tu = lambda u: next(UP * i / n_up for i in range(n_up + 1) if sm(i / n_up) >= u)          # 通り道の u に着く時刻(上げる時)
    K.append([CUT, arm(dict(h3d=mshape, hsize=P["hsize"], hlen=0, front=FRONT))])
    if mshape != shape:
        K.append([tu(MSHAPE_AT), arm(dict(h3d=shape))])
        K.append([T - tu(MSHAPE_AT) * DOWN / UP, arm(dict(h3d=mshape))])
    else:
        K.append([UP, arm(dict(h3d=shape))])
    K.append([UP, arm(at)])
    K.append([rel, arm(at)])
    K.append([back(CUT) - eps, arm(dict(h3d=mshape, front=FRONT))])
    K.append([back(CUT), arm(dict(h3d=0, hsize=P["hsize"], hlen=0, front=FRONT))])
    K.append([T, arm(zero)])
    if P.get("head"):
        K += [[0, {"angleZ": 0}], [UP * 0.4, {"angleZ": 0}], [UP, {"angleZ": P["head"]}], [rel, {"angleZ": P["head"]}], [T - 0.05, {"angleZ": 0}], [T, {"angleZ": 0}]]
    K.sort(key=lambda k: k[0])
    keys = []
    for tt, v in K:
        tt = round(tt, 3)
        if keys and abs(keys[-1][0] - tt) < 1e-9:
            keys[-1][1].update(v)
        else:
            keys.append([tt, dict(v)])
    G = {"keys": keys, "up": UP, "loop": [round(UP + 0.03, 3), round(rel, 3)], "release": round(rel, 3)}          # 当てたままの区間は、着き終わった後から
    G["noRope"] = True          # 腕は髪の房を押さない(房の手前を通る)
    G["noSpring"] = True          # 腕のばねをかけない(ばねの遅れ・行き過ぎで、途中で両手が X に重なった。なめらかさは 1/60 秒おきのキーで出す)
    G["noShadow"] = True          # 前腕が体に落とす影を出さない(両手の時、胸の真ん中の袖の間に灰色のぼけた影が出た)
    G["noCuff"] = True          # 手首の袖口の帯を出さない(手首を曲げて顔に当てる姿で、帯が袖の袖口と二重に見え、消える縁が灰色のにじみになった = 1 回目の「袖がぐちゃぐちゃ」)
    if P.get("expr"):
        G["expr"] = P["expr"]
    return G


def save(model, name, G):
    p = os.path.join(ROOT, "models", model, "rig.json")
    s = open(p).read()
    line = f'  "{name}": ' + json.dumps(G, ensure_ascii=False, separators=(",", ": "))
    m = re.search(r'\n  "' + name + r'": \{.*\}(?=,?\n)', s)
    if m:
        s = s[:m.start()] + "\n" + line + s[m.end():]
    else:
        a = s.index('\n },\n "_gesturesDoc"')
        s = s[:a] + ",\n" + line + s[a:]
    json.loads(s)
    open(p, "w").write(s)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="ai6")
    ap.add_argument("--print", action="store_true")
    a = ap.parse_args()
    for name in POSE:
        G = build(name)
        if a.print:
            print(name, json.dumps(G, ensure_ascii=False))
        else:
            save(a.model, name, G)
            print(f"{a.model}: gestures.{name} キー {len(G['keys'])} 個・{G['keys'][-1][0]} 秒")
