"""拍手(3D の手で、両手のひらを向かい合わせて胸の前で打つ)の身振りの型を作って、rig.json の gestures.clap に書く。

  python3 source/hands3d/make_clap.py --model ai6 [--print]
型の考え方(数字はこのファイルの上の表だけ。変えたら流し直す):
  - 腕: 肘を体の横に残して、前腕を「Λ」の形に胸の前へ(袖は交差させない。袖口どうしが真ん中で触れる所まで)。角度は tools/kf_armpose.mjs で手首の行き先から出した
  - 手: 3D の手(hand3d)。上げ下げの途中は握った手(前腕がこちらを向く間 = こちらを向いた手に見える。今までの仕草の transit と同じ考え)、
    胸の前で指をそろえた手に替えて、手のひらを向かい合わせる(向き 1.65 = −0.35 = 手のひらが少し見える斜め。アニメの拍手の描き方)。途中の向きは手の甲の側を通る(1.1 → 1.7)
  - 打つ: 開く(手首を外へ倒す・手のひらが少し見える)→ 閉じる(指先から手のひらが合う)を CLAPS 回。閉じるのは速く・開くのはゆっくり
  - 下ろす: 上げる時の逆
左右は同じ値(腕も手も、値の意味が左右対称)。
"""
import argparse, json, os, re

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
SHAPES = ["open", "flat", "relax", "fist"]          # rig.json の hand3d.shapes の並び(1 番目から)
FRONT = 1                 # 手と前腕を描く場所(armFx.frontAfter の 1 番目 = 胸に垂れる長い髪の手前)
FIST_PALM = 1.1           # 上げ下げの途中の握った手の向き(今の握った手の絵に近い向き。fit/params.json の hand_fist_r = 手の甲の側)
# 姿(左右共通): 肩・肘・手首(度)・short(前腕がこちらを向いて短く見える分)・palm(手のひらの向き。1.5 = −0.5 = 真横で手のひらが内向き・1.65 = −0.35 = 少しこちら向き)
# 見本(source/arm_sheet/clap1/。じゅんの選び「案1+案2 で拍手」: 案 2 = 開いた所・案 1 = 合わせた所)から測った袖口と肘の場所(clap_measure.py。顔の幅を物差しに)へ、
# 手首と肘が来る角度を総当たりで出した(ずれ 4px 以内)。見本は、前腕がこちら向きに倒れてほぼ真横(真上から 63〜71 度)・手は袖口のすぐ上でほぼまっすぐ上を向く(= 手首は 58〜59 度)
OPEN = dict(shoulder=14, elbow=-125.5, wrist=-73.5, short=0.06, lift=0.125, palm=-0.34)       # 開いた所: 小さく(じゅん「毎回左右にそんな離れさせないでいいよ こじんまりした拍手みたいな感じで」)。両手のすき間は顔の幅の 0.1〜0.15・ほぼ手首から先だけ。案 2 の大きな開き(すき間 0.52)までは開かない
SHUT = dict(shoulder=14, elbow=-125, wrist=-67.5, short=0.012, lift=0.125, palm=-0.355)        # 合わせた所(案 1): 手首を体の真ん中へ 22px まで寄せて、手のひらが下まで付くように(袖口の絵は見本の場所のまま。見本も、手は袖口の内側の端から出ている)
HSIZE = 0.17              # 3D の手の大きさに足す割合(見本の手の高さ = 顔の幅の 1.0 倍に合わせる。手がこちらへ出ている分)
MOUTH = 1.0               # 口を開けた笑顔(見本どおり)。口の形は あ(型の vowel)
# 上げ下げ(じゅん「手を下ろす時とかやばいな」= 前の作り: 握った手に替える・袖を半透明で重ねて替える・前腕を 8 割縮める、で二重・灰色のかたまり・棒の手・袖口のギザギザが出た):
#   - 手はそろえた手のまま(握った手に替えない)。手のひらの側から入って(palm IN_PALM → 0 → 合わせる向き)、真横を通らない
#   - 手が下向き → 上向きに変わる間は、手の長さだけを縮める(hlen。手がこちらを向いて短く見える分)= 体の前で両手が交差しない。前腕は縮めない(袖口がギザギザにならない)
#   - 袖と手は、動き出して CUT 秒の 1 コマで、濃さ 1 のまま入れ替える(半透明で重ねない)。そこから先は、手前へ伸びる袖の絵が前腕に付いて上がる
#   - 速く(上げ UP_T 秒・下ろし DOWN 秒)
T_UP = 0.34               # 上げ終わる(秒)
CUT = 0.07                # 袖と手を入れ替える時刻(上げる時。下ろす時は、下ろし終わる CUT 秒前)
IN_PALM = 0.30            # 入れ替えた時の手のひらの向き(手のひらがこちら・親指側が少し手前)
WRIST_T = (0.09, 0.20)    # 手首を起こす区間(上げる時)
HLEN = (-0.85, 0.10, 0.27, 0.34)      # 手の長さを縮める量・縮み切る時刻・伸ばし始める時刻・伸び切る時刻(上げる時)。手が内向き(体の真ん中の方)を通る間は 2 割の長さ = 両手が交差しない
CLOSE, HOLD, REOPEN = 0.07, 0.03, 0.16                    # 閉じる・合わせたまま・開く(秒)= 1 回 0.26 秒(小さくパチパチ)
CLAPS = 6
DOWN = 0.36               # 下ろす長さ(秒)


def both(d):
    return {f"arm{s}_{k}": v for s in "RL" for k, v in d.items()}


def build():
    zero = dict(shoulder=0, elbow=0, wrist=0, short=0, lift=0, hand=0, palm=0, h3d=0, hsize=0, hlen=0, sleeve=0, front=FRONT)
    extra = []          # 腕でない値(口)のキー
    K = [[0, zero]]
    flat = SHAPES.index("flat") + 1
    eps = 0.002

    def transit(tm):
        """上げる時の時刻 → 型の時刻 tm(t) で、途中のキーを並べる(下ろす時は tm が逆向き)"""
        K.append([tm(CUT - eps), dict(sleeve=0, front=FRONT)])
        K.append([tm(CUT), dict(sleeve=1, h3d=flat if tm(0) < tm(1) else 0, palm=IN_PALM, hsize=HSIZE, hlen=0, front=FRONT)])
        K.append([tm(WRIST_T[0]), dict(wrist=0, front=FRONT)])
        K.append([tm(HLEN[1]), dict(hlen=HLEN[0], front=FRONT)])
        K.append([tm((HLEN[1] + HLEN[2]) / 2), dict(palm=0.0, front=FRONT)])
        K.append([tm(HLEN[2]), dict(hlen=HLEN[0], front=FRONT)])
        K.append([tm(HLEN[3]), dict(hlen=0, front=FRONT)])
        K.append([tm(WRIST_T[1]), dict(wrist=OPEN["wrist"], front=FRONT)])
    transit(lambda u: u)
    t = T_UP
    K.append([t, dict(OPEN, front=FRONT)])
    extra += [[0, {"mouthOpen": 0}], [T_UP * 0.5, {"mouthOpen": 0}], [T_UP, {"mouthOpen": MOUTH}]]
    cyc = CLOSE + HOLD + REOPEN
    for i in range(CLAPS):
        K.append([t + CLOSE, dict(SHUT, front=FRONT)])
        K.append([t + CLOSE + HOLD, dict(SHUT, front=FRONT)])
        t += cyc
        K.append([t, dict(OPEN, front=FRONT)])
    rel = t
    extra += [[rel, {"mouthOpen": MOUTH}], [rel + DOWN * 0.6, {"mouthOpen": 0}], [rel + DOWN, {"mouthOpen": 0}]]
    back = lambda u: rel + DOWN - u * DOWN / T_UP          # 上げる時の時刻 u に当たる、下ろす時の時刻
    transit(back)
    K.append([back(CUT) - eps, dict(h3d=flat, front=FRONT)])          # 下ろす時: 入れ替えの時刻までは 3D の手(番号はキーの時刻で切り替わる)
    K.append([rel + DOWN, zero])
    allk = [[round(tt, 3), both(v)] for tt, v in K] + [[round(tt, 3), v] for tt, v in extra]
    allk.sort(key=lambda k: k[0])
    keys = []
    for tt, v in allk:          # 同じ時刻のキーは 1 つに
        if keys and abs(keys[-1][0] - tt) < 1e-9:
            keys[-1][1].update(v)
        else:
            keys.append([tt, dict(v)])
    return {"vowel": "a", "keys": keys, "up": T_UP, "loop": [T_UP, round(T_UP + cyc, 3)], "release": round(rel, 3)}


def save(model, G):
    p = os.path.join(ROOT, "models", model, "rig.json")
    s = open(p).read()
    body = json.dumps(G, ensure_ascii=False, separators=(",", ": "))
    line = '  "clap": ' + body
    m = re.search(r'\n  "clap": \{.*\}(?=\n \},\n "_gesturesDoc")', s)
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
    G = build()
    if a.print:
        print(json.dumps(G, ensure_ascii=False, indent=1))
    else:
        save(a.model, G)
        print(f"{a.model}: gestures.clap キー {len(G['keys'])} 個・{G['keys'][-1][0]} 秒(up {G['up']}・loop {G['loop']}・release {G['release']})")
