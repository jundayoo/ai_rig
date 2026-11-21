"""見本の絵とパペットの絵から、同じ決まりで目印を自動で拾う(色でクラス分け → かたまり・輪郭)。

座標は全部 ai4 のキャンバス(960)の px。見本は refs.map(横倍率, 縦倍率, 横ずれ, 縦ずれ)で写してから測る。
同じ決まりを見本にもパペットの絵にも当てるので、「あい − 見本」のずれを同じ物差しで出せる。

## キャラごとの設定: models/<キャラ>/keyforms.src.json の欄 `detect`
欄が無い、または書いていない名前は、下の既定値(= あい ai4 の値)を使う。ai4 には何も書かない(書いても既定と同じ)。
読み込みは configure(model=None, cfg=None, root=None)。import した時に環境変数 AI_RIG_MODEL(kf_model.NAME)のキャラで読み、
kf_lab.use_model(キャラ) でも切り替わる。cfg に辞書を渡すと、ファイルを読まずにその辞書(`detect` の欄の中身)を使う(試すとき用)。

"detect": {
  "classes": { <色の名前>: "<numpy の式>", ... },     # 式で使える名前は r g b(0〜255 の整数配列)・mx(3 色の最大)・mn(最小)だけ。結果は真偽の配列
  "head_rows": [150, 400], ...                        # 下の表
}

色の式(classes。書いた物だけ入れ替わる)。重なりは コード側で固定: 髪・肌・暗い色は「青でない所」だけ。後から書いたクラスが勝つ
(順番: 髪 → 肌/影 → 青 → 暗い色 → 白 → 背景)
  blue        瞳と服の青                              (b > 110) & (b - r > 50)
  hair        髪(金髪)                               (r > 165) & (g - b >= 30) & (r - b > 45)
  skin        肌か影                                   (r > 222) & (g - b < 30) & (g > 135) & (mn <= 240)
  skin_light  肌のうち明るい方 = 肌、それ以外 = 影      g > 214
  dark        暗い色(まつ毛・線・黒い服)               mx < 115
  white       白(白目・ハイライト)                     mn > 240
  bg_seed     背景の種(絵の端につながっている所が背景) (mn > 235) | (mx < 14)

位置と大きさ(px。キャンバス 960 の絵の中)
  head_rows     [150, 400]   瞳(青のかたまり)と目の箱を探す高さの帯(上の行, 下の行)
  eye_open      3            目の箱を作る前に髪の細い線を落とす「開く処理」の大きさ(正方形の 1 辺)
  eye_near      45           瞳のまわりの何 px までを、同じ目のまつ毛・白目として拾うか
  skin_close    3            顔の肌のすき間を埋める「閉じる処理」の大きさ
  face_seed     [6, -3, 12, 12]  顔の肌のかたまりを選ぶ種の窓: 両目の下端から下へ 6px・窓の上 -3 / 下 12・左右 ±12
  jaw_skip      15           あごの線に使わない、目の下端より上の高さ(目の下端 + 15 より上の列は外す)
  jaw_below     [3, 9]       「すぐ下が髪か背景か」を見る窓(あごの 3〜9px 下)
  jaw_hair_frac 0.4          その窓の髪の割合がこれより多い列は、髪に隠れたあごなので外す
  jaw_ext       [-1, 2]      斜め上のあごの角を足す時に許す、1 列ごとの段差(上へ 1px・下へ 2px まで)
  mouth_below   4            口・鼻を探す、目の下端より下の余白
  mouth_g_max   196          口・鼻の「濃い所」の G の上限(これ未満が濃い)
  mouth_mx_max  150          同じく 3 色の最大の上限(どちらかを満たせば濃い)
  mouth_erode   3            顔の縁から何 px 内側までを口・鼻の探す範囲にするか
  nose_area     [2, 80]      鼻の点の面積(px)の範囲
  nose_near     45           鼻の点が口の中心から横にこれ以内
  nose_above    [4, 28]      鼻の点は口の箱の上端より 4px 以上上、口の上端 − 28px の高さに近い物を選ぶ
  sil_rows      [80, 521, 40]  髪の外の線(左右の端)を測る行(始め, 終わり, 間隔。range と同じ)
  top_dx        [-100, 101, 50] 髪の上の端を測る列。顔の真ん中の x(rig.json の head.center[0]。無ければ 482)からの差(range と同じ)
  canvas        960          load_ref が写す絵の大きさ。model.json の canvas.w があればそれ(ai4 は 960)
"""
import json
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage as ndi

import kf_model

BG, HAIR, SKIN, SHADE, BLUE, DARK, WHITE, OTHER = range(8)
PALETTE = np.array([[255, 255, 255], [240, 200, 60], [255, 225, 215], [235, 140, 130], [30, 90, 220], [20, 20, 20], [200, 255, 255], [150, 150, 150]], np.uint8)

# ---------- キャラごとの設定(keyforms.src.json の detect。無ければ、この既定値 = あい) ----------
DEFAULT_CLASSES = {
    "blue": "(b > 110) & (b - r > 50)",
    "hair": "(r > 165) & (g - b >= 30) & (r - b > 45)",
    "skin": "(r > 222) & (g - b < 30) & (g > 135) & (mn <= 240)",
    "skin_light": "g > 214",
    "dark": "mx < 115",
    "white": "mn > 240",
    "bg_seed": "(mn > 235) | (mx < 14)",
}
DEFAULTS = {
    "head_rows": [150, 400], "eye_open": 3, "eye_near": 45, "skin_close": 3, "face_seed": [6, -3, 12, 12],
    "jaw_skip": 15, "jaw_below": [3, 9], "jaw_hair_frac": 0.4, "jaw_ext": [-1, 2],
    "mouth_below": 4, "mouth_g_max": 196, "mouth_mx_max": 150, "mouth_erode": 3,
    "nose_area": [2, 80], "nose_near": 45, "nose_above": [4, 28],
    "sil_rows": [80, 521, 40], "top_dx": [-100, 101, 50], "canvas": 960,
}
_NAMES = ("r", "g", "b", "mx", "mn")
_CFG = {}
_CODE = {}


def configure(model=None, cfg=None, root=None):
    """キャラの設定を読む。model = models/ の下の名前(無ければ kf_model.NAME)。cfg = detect の欄の辞書(渡すとファイルの detect は読まない。
    rig.json・model.json は読む)。root = リポジトリの場所(既定: この道具のリポジトリ)"""
    model = model or kf_model.NAME
    M = (Path(root) if root else kf_model.DIR.parents[1]) / "models" / model
    def load(name):
        f = M / name
        return json.loads(f.read_text()) if f.exists() else {}
    if cfg is None: cfg = load("keyforms.src.json").get("detect") or {}
    bad = set(cfg) - set(DEFAULTS) - {"classes"}
    if bad: raise ValueError(f"detect の欄に知らない名前: {sorted(bad)}(使える名前は kf_detect.py の先頭を見る)")
    badc = set(cfg.get("classes") or {}) - set(DEFAULT_CLASSES)
    if badc: raise ValueError(f"detect.classes に知らない名前: {sorted(badc)}")
    c = {k: (list(v) if isinstance(v, list) else v) for k, v in DEFAULTS.items()}
    c["canvas"] = int((load("model.json").get("canvas") or {}).get("w", c["canvas"]))     # あいは 960
    c.update({k: v for k, v in cfg.items() if k != "classes"})
    c["cx"] = int((load("rig.json").get("head") or {}).get("center", [482])[0])           # 顔の真ん中の x(あいは 482)
    c["classes"] = {**DEFAULT_CLASSES, **(cfg.get("classes") or {})}
    _CFG.clear(); _CFG.update(c); _CODE.clear()
    for k, e in c["classes"].items(): _compile(k, e)
    return c


def _compile(name, expr):
    code = compile(expr, f"<detect.classes.{name}>", "eval")
    if set(code.co_names) - set(_NAMES): raise ValueError(f"detect.classes.{name} で使える名前は r g b mx mn だけ: {sorted(set(code.co_names) - set(_NAMES))}")
    _CODE[name] = code


def _ev(name, env):
    return np.asarray(eval(_CODE[name], {"__builtins__": {}}, env), bool)


configure()


def ref_map(refs, key=None):
    """見本を ai4 の座標へ写す [横倍率, 縦倍率, 横ずれ, 縦ずれ]。refs.shift[キー] があれば、その見本だけ置く位置をずらす
    (上向きの見本は、襟の高さをあいの襟にそろえて置く、など)"""
    m = list(refs["map"])
    sh = (refs.get("shift") or {}).get(key)
    if sh:
        m[2] += sh[0]; m[3] += sh[1]
    return m


def load_ref(path, m, size=None):
    """見本を ai4 の座標へ写す。m = [横倍率, 縦倍率, 横ずれ, 縦ずれ](ai4 = 見本 × 倍率 + ずれ)"""
    sx, sy, ox, oy = m
    size = size or _CFG["canvas"]
    im = Image.open(path).convert("RGB")
    return np.asarray(im.transform((size, size), Image.AFFINE, (1 / sx, 0, -ox / sx, 0, 1 / sy, -oy / sy), resample=Image.BICUBIC, fillcolor=(255, 255, 255)))


def classify(a):
    """a = RGB の配列(背景は白か黒)。クラスの配列を返す"""
    a = a.astype(np.int32)
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    mx, mn = a.max(-1), a.min(-1)
    env = {"r": r, "g": g, "b": b, "mx": mx, "mn": mn}
    cls = np.full(r.shape, OTHER, np.uint8)
    blue = _ev("blue", env)
    cls[_ev("hair", env) & ~blue] = HAIR
    skin = _ev("skin", env) & ~blue
    light = _ev("skin_light", env)
    cls[skin & light] = SKIN
    cls[skin & ~light] = SHADE
    cls[blue] = BLUE
    cls[_ev("dark", env) & ~blue] = DARK
    cls[_ev("white", env)] = WHITE
    # 背景 = 絵の端につながっている、角と同じ色の所
    lab, _ = ndi.label(_ev("bg_seed", env))
    edge = (set(lab[0]) | set(lab[-1]) | set(lab[:, 0]) | set(lab[:, -1])) - {0}
    cls[np.isin(lab, list(edge))] = BG
    return cls


def _box(mask):
    ys, xs = np.nonzero(mask)
    return [float(xs.min()), float(ys.min()), float(xs.max() + 1), float(ys.max() + 1)]


def detect(a):
    """目(瞳の青・まつ毛を含む箱)・あごの先・あごの線・髪の外の線を拾う"""
    cls = classify(a)
    P = _CFG
    H, W = cls.shape
    out = {}
    # 瞳: 首より上(パーカーの青より上)の青のかたまりの大きい方から 2 個
    head = np.zeros_like(cls, bool); head[P["head_rows"][0]:P["head_rows"][1]] = True
    lab, n = ndi.label((cls == BLUE) & head)
    sizes = ndi.sum(np.ones_like(lab), lab, range(1, n + 1))
    blobs = sorted(sorted(range(1, n + 1), key=lambda i: -sizes[i - 1])[:2], key=lambda i: ndi.center_of_mass(lab == i)[1])
    # 目の箱: 瞳につながる「肌でも髪でもない所」(まつ毛・白目・瞳)。髪の細い線は開く処理(3px)で落とす
    eyeish = ndi.binary_opening(np.isin(cls, (BLUE, DARK, WHITE, OTHER)) & head, np.ones((P["eye_open"],) * 2))
    eyes = []
    for side, i in zip("LR", blobs):
        iris = lab == i
        l2, _ = ndi.label(eyeish & ndi.binary_dilation(iris, iterations=P["eye_near"]))
        eye = np.isin(l2, np.unique(l2[iris & (l2 > 0)]))
        ib, eb = _box(iris), _box(eye)
        out[f"iris{side}"] = {"box": ib, "c": [(ib[0] + ib[2]) / 2, (ib[1] + ib[3]) / 2]}
        out[f"eye{side}"] = {"box": eb, "c": [(eb[0] + eb[2]) / 2, (eb[1] + eb[3]) / 2], "w": eb[2] - eb[0], "h": eb[3] - eb[1]}
        out[f"_eye{side}"] = eye
        eyes.append(eb)
    # 顔の肌: 明るい肌のうち、両目の間の少し下を含むかたまり(穴は埋める)
    ex = (eyes[0][2] + eyes[1][0]) / 2; ey = max(eyes[0][3], eyes[1][3]) + P["face_seed"][0]
    skin = ndi.binary_closing((cls == SKIN) | (cls == WHITE) & head, np.ones((P["skin_close"],) * 2))
    l3, _ = ndi.label(skin)
    seed = l3[int(ey) + P["face_seed"][1]:int(ey) + P["face_seed"][2], int(ex) - P["face_seed"][3]:int(ex) + P["face_seed"][3]]
    face = ndi.binary_fill_holes(l3 == np.bincount(seed[seed > 0]).argmax())
    out["_face"] = face
    # あごの線: 顔の肌の、列ごとのいちばん下の点。すぐ下が髪の所(髪に隠れた所)は線ではないので外す
    cols = np.nonzero(face.any(0))[0]
    jaw = []
    for x in cols:
        y = np.nonzero(face[:, x])[0].max()
        below = cls[min(H - 1, y + P["jaw_below"][0]):min(H, y + P["jaw_below"][1]), x]
        if y < ey + P["jaw_skip"] or (below == HAIR).mean() > P["jaw_hair_frac"] or (below == BG).any():
            continue
        jaw.append((float(x), float(y + 1)))
    jaw = np.array(jaw)
    # あごの先が「下が髪」の所にある時(斜め上: 奥の側のあごの下に後ろ髪が見える)は、外した列の中にあごの角がある。
    # 拾えた線のいちばん低い点から、顔の下の端を 1 列ずつたどり、下がり続ける間(段差 2px まで)だけ線に足す(F21)。上がり始めたら止める(その先は房の縁かもしれない)
    bottom = {int(x): int(np.nonzero(face[:, x])[0].max()) + 1 for x in cols}
    have = set(jaw[:, 0].astype(int)); k = jaw[:, 1].argmax(); ext = []
    for sg in (-1, 1):
        x, y, run = int(jaw[k, 0]), jaw[k, 1], []
        while x + sg in bottom and y + P["jaw_ext"][0] <= bottom[x + sg] <= y + P["jaw_ext"][1]:
            x += sg; y = max(y, bottom[x])
            if x not in have: run.append((float(x), float(bottom[x])))
        while run and run[-1][1] < y: run.pop()      # 終わりは、いちばん低い点まで
        ext += run
    if ext: jaw = np.array(sorted(jaw.tolist() + [list(p) for p in ext]))
    out["jaw"] = jaw
    k = jaw[:, 1].argmax()
    low = jaw[jaw[:, 1] >= jaw[k, 1] - 0.5]
    out["chin"] = [float(low[:, 0].mean()), float(jaw[k, 1])]
    # 口と鼻: 顔の肌の中の、目より下にある濃い所(口の中・口の線・鼻の点)。いちばん大きいかたまりが口、その上の小さいかたまりが鼻
    g = a[..., 1].astype(np.int32); mxv = a.max(-1)
    yy = np.arange(H)[:, None]
    feat = face & (yy > ey + P["mouth_below"]) & ((g < P["mouth_g_max"]) | (mxv < P["mouth_mx_max"])) & (cls != BLUE)
    feat &= ndi.binary_erosion(face, iterations=P["mouth_erode"])
    l4, n4 = ndi.label(feat)
    if n4:
        area = ndi.sum(np.ones_like(l4), l4, range(1, n4 + 1))
        mi = int(np.argmax(area)) + 1
        mb = _box(l4 == mi)
        cols_m = np.nonzero((l4 == mi).any(0))[0]
        mid = (l4 == mi)[:, int((mb[0] + mb[2]) / 2) - 2:int((mb[0] + mb[2]) / 2) + 3]
        out["mouth"] = {"box": mb, "cx": (mb[0] + mb[2]) / 2, "top": float(np.nonzero(mid.any(1))[0].min()), "w": mb[2] - mb[0], "area": float(area[mi - 1])}
        cand = []
        for i in range(1, n4 + 1):
            if i == mi or not (P["nose_area"][0] <= area[i - 1] <= P["nose_area"][1]): continue
            cy, cx = ndi.center_of_mass(l4 == i)
            if cy < mb[1] - P["nose_above"][0] and abs(cx - out["mouth"]["cx"]) < P["nose_near"]: cand.append((abs(cx - out["mouth"]["cx"]) + abs(cy - (mb[1] - P["nose_above"][1])), cx, cy, area[i - 1]))
        if cand:
            c0 = min(cand)
            out["nose"] = [float(c0[1]), float(c0[2])]
    # 髪の外の線: 行ごとの左右の端、列ごとの上の端
    fg = cls != BG
    sil = {}
    for y in range(*P["sil_rows"]):
        xs = np.nonzero(fg[y])[0]
        if len(xs): sil[y] = [float(xs.min()), float(xs.max() + 1)]
    out["silhouette"] = sil
    top = {}
    for x in range(P["cx"] + P["top_dx"][0], P["cx"] + P["top_dx"][1], P["top_dx"][2]):
        ys = np.nonzero(fg[:, x])[0]
        if len(ys): top[x] = float(ys.min())
    out["top"] = top
    out["_cls"] = cls
    return out


def class_image(cls):
    return Image.fromarray(PALETTE[cls])
