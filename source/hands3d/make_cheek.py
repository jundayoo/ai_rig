"""ほっぺに手の身振りの型 3 つ(3D の手)を作って、rig.json の gestures に書く。見本 = source/arm_sheet/cheek1/(じゅんの選び: 3 案とも)。

  python3 source/hands3d/make_cheek.py --model ai6 [--print]
  cheekPalm   右手の手のひらを、右のほっぺにそっと当てる。首を少し手の方へ傾ける(案 1)
  cheekFinger 右手の人差し指を、あごの近くのほっぺに当てる(案 2)
  cheekBoth   両手でほっぺを包む。てれ(案 3)
作り方(拍手 make_clap.py と同じ): 見本の手首・肘・手の向き(points.json)を、顔の幅とあごの先をそろえてあいの画面へ写し、そこへ来る角度を arm_solve.mjs で総当たり → 下の POSE(手で少し直した値)。
  上げ下げ: 動き出して CUT 秒の 1 コマで 2D の手 → 3D の手(半透明で重ねない)・手のひらの側から入る(真横を通さない)・途中は手の長さだけ縮める(hlen)・速め(UP 秒)。
  当てたまま止める: 型の loop(当てた姿のまま HOLD 秒)。puppet.playAct(名前, null, null, { hold: true }) で releaseAct() まで続く。
出し方: puppet.playAct('cheekPalm') / puppet.gesture('cheekPalm')。数字の比べは cheek_measure.py
"""
import argparse, json, os, re

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
SHAPES = ["open", "flat", "relax", "fist", "point", "cup"]          # rig.json の hand3d.shapes の並び
FRONT = 2                 # 手と前腕を描く場所(armFx.frontAfter の 2 番目 = 前髪の前。手がほっぺ・髪の房の手前に来る)
CUT, UP, HOLD, DOWN = 0.07, 0.42, 1.2, 0.46      # 3D の手に替える時刻・上げ終わる・当てたまま・下ろす長さ(秒)
IN_PALM = 0.3             # 入れ替えた時の手のひらの向き
HLEN = (-0.55, 0.2)       # 途中で手の長さを縮める量と、その時刻(上げる時)
# 姿(arm_solve.mjs の答えから。左右共通): shape = 指の形・palm = 手のひらの向き・hsize = 手の大きさ・sides = 使う腕・head = 首のかしげ angleZ(− = 画面の左 = 右手の方へ)・expr = 表情
POSE = {
    "cheekPalm": dict(shoulder=-48, elbow=-123, lift=0.5, short=0.15, wrist=-60, shape="cup", palm=-0.3, hsize=-0.06, sides="r", head=-0.3),
    "cheekFinger": dict(shoulder=-23, elbow=-136, lift=0.55, short=0.35, wrist=-22, shape="point", palm=-0.3, hsize=0.05, sides="r", head=0.0),
    "cheekBoth": dict(shoulder=-50, elbow=-119, lift=0.55, short=0.2, wrist=-58, shape="cup", palm=-0.3, hsize=-0.03, sides="rl", head=0.0, expr="shy"),
}
ARM = ["shoulder", "elbow", "lift", "short", "wrist"]


def build(name):
    P = POSE[name]
    sides = ["R" if c == "r" else "L" for c in P["sides"]]
    arm = lambda d: {f"arm{s}_{k}": v for s in sides for k, v in d.items()}
    zero = dict({k: 0 for k in ARM}, hand=0, palm=0, h3d=0, hsize=0, hlen=0, front=FRONT)
    at = dict({k: P[k] for k in ARM}, palm=P["palm"], hlen=0, front=FRONT)
    shape = SHAPES.index(P["shape"]) + 1
    eps = 0.002
    K = [[0, arm(zero)]]
    rel = UP + HOLD
    T = rel + DOWN
    back = lambda u: T - u * DOWN / UP

    def transit(tm, up):
        K.append([tm(CUT), arm(dict(h3d=shape if up else 0, palm=IN_PALM, hsize=P["hsize"], hlen=0, front=FRONT))])
        K.append([tm(HLEN[1]), arm(dict(hlen=HLEN[0] if len(sides) == 1 else -0.85, front=FRONT))])          # 両手の時は、体の真ん中を通る間もっと縮める(両手が交差して見えないように)
    transit(lambda u: u, True)
    K.append([UP, arm(at)])
    K.append([rel, arm(at)])
    transit(back, False)
    K.append([back(CUT) - eps, arm(dict(h3d=shape, front=FRONT))])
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
    G = {"keys": keys, "up": UP, "loop": [UP, round(rel, 3)], "release": round(rel, 3)}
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
