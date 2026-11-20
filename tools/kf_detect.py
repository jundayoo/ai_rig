"""見本の絵とパペットの絵から、同じ決まりで目印を自動で拾う(色でクラス分け → かたまり・輪郭)。

座標は全部 ai4 のキャンバス(960)の px。見本は refs.map(横倍率, 縦倍率, 横ずれ, 縦ずれ)で写してから測る。
同じ決まりを見本にもパペットの絵にも当てるので、「あい − 見本」のずれを同じ物差しで出せる。
"""
import numpy as np
from PIL import Image
from scipy import ndimage as ndi

BG, HAIR, SKIN, SHADE, BLUE, DARK, WHITE, OTHER = range(8)
PALETTE = np.array([[255, 255, 255], [240, 200, 60], [255, 225, 215], [235, 140, 130], [30, 90, 220], [20, 20, 20], [200, 255, 255], [150, 150, 150]], np.uint8)


def ref_map(refs, key=None):
    """見本を ai4 の座標へ写す [横倍率, 縦倍率, 横ずれ, 縦ずれ]。refs.shift[キー] があれば、その見本だけ置く位置をずらす
    (上向きの見本は、襟の高さをあいの襟にそろえて置く、など)"""
    m = list(refs["map"])
    sh = (refs.get("shift") or {}).get(key)
    if sh:
        m[2] += sh[0]; m[3] += sh[1]
    return m


def load_ref(path, m, size=960):
    """見本を ai4 の座標へ写す。m = [横倍率, 縦倍率, 横ずれ, 縦ずれ](ai4 = 見本 × 倍率 + ずれ)"""
    sx, sy, ox, oy = m
    im = Image.open(path).convert("RGB")
    return np.asarray(im.transform((size, size), Image.AFFINE, (1 / sx, 0, -ox / sx, 0, 1 / sy, -oy / sy), resample=Image.BICUBIC, fillcolor=(255, 255, 255)))


def classify(a):
    """a = RGB の配列(背景は白か黒)。クラスの配列を返す"""
    a = a.astype(np.int32)
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    mx, mn = a.max(-1), a.min(-1)
    cls = np.full(r.shape, OTHER, np.uint8)
    blue = (b > 110) & (b - r > 50)
    cls[(r > 165) & (g - b >= 30) & (r - b > 45) & ~blue] = HAIR
    skin = (r > 222) & (g - b < 30) & (g > 135) & (mn <= 240) & ~blue
    cls[skin & (g > 214)] = SKIN
    cls[skin & (g <= 214)] = SHADE
    cls[blue] = BLUE
    cls[(mx < 115) & ~blue] = DARK
    cls[mn > 240] = WHITE
    # 背景 = 絵の端につながっている、角と同じ色の所
    lab, _ = ndi.label((mn > 235) | (mx < 14))
    edge = (set(lab[0]) | set(lab[-1]) | set(lab[:, 0]) | set(lab[:, -1])) - {0}
    cls[np.isin(lab, list(edge))] = BG
    return cls


def _box(mask):
    ys, xs = np.nonzero(mask)
    return [float(xs.min()), float(ys.min()), float(xs.max() + 1), float(ys.max() + 1)]


def detect(a):
    """目(瞳の青・まつ毛を含む箱)・あごの先・あごの線・髪の外の線を拾う"""
    cls = classify(a)
    H, W = cls.shape
    out = {}
    # 瞳: 首より上(パーカーの青より上)の青のかたまりの大きい方から 2 個
    head = np.zeros_like(cls, bool); head[150:400] = True
    lab, n = ndi.label((cls == BLUE) & head)
    sizes = ndi.sum(np.ones_like(lab), lab, range(1, n + 1))
    blobs = sorted(sorted(range(1, n + 1), key=lambda i: -sizes[i - 1])[:2], key=lambda i: ndi.center_of_mass(lab == i)[1])
    # 目の箱: 瞳につながる「肌でも髪でもない所」(まつ毛・白目・瞳)。髪の細い線は開く処理(3px)で落とす
    eyeish = ndi.binary_opening(np.isin(cls, (BLUE, DARK, WHITE, OTHER)) & head, np.ones((3, 3)))
    eyes = []
    for side, i in zip("LR", blobs):
        iris = lab == i
        l2, _ = ndi.label(eyeish & ndi.binary_dilation(iris, iterations=45))
        eye = np.isin(l2, np.unique(l2[iris & (l2 > 0)]))
        ib, eb = _box(iris), _box(eye)
        out[f"iris{side}"] = {"box": ib, "c": [(ib[0] + ib[2]) / 2, (ib[1] + ib[3]) / 2]}
        out[f"eye{side}"] = {"box": eb, "c": [(eb[0] + eb[2]) / 2, (eb[1] + eb[3]) / 2], "w": eb[2] - eb[0], "h": eb[3] - eb[1]}
        out[f"_eye{side}"] = eye
        eyes.append(eb)
    # 顔の肌: 明るい肌のうち、両目の間の少し下を含むかたまり(穴は埋める)
    ex = (eyes[0][2] + eyes[1][0]) / 2; ey = max(eyes[0][3], eyes[1][3]) + 6
    skin = ndi.binary_closing((cls == SKIN) | (cls == WHITE) & head, np.ones((3, 3)))
    l3, _ = ndi.label(skin)
    seed = l3[int(ey) - 3:int(ey) + 12, int(ex) - 12:int(ex) + 12]
    face = ndi.binary_fill_holes(l3 == np.bincount(seed[seed > 0]).argmax())
    out["_face"] = face
    # あごの線: 顔の肌の、列ごとのいちばん下の点。すぐ下が髪の所(髪に隠れた所)は線ではないので外す
    cols = np.nonzero(face.any(0))[0]
    jaw = []
    for x in cols:
        y = np.nonzero(face[:, x])[0].max()
        below = cls[min(H - 1, y + 3):min(H, y + 9), x]
        if y < ey + 15 or (below == HAIR).mean() > 0.4 or (below == BG).any():
            continue
        jaw.append((float(x), float(y + 1)))
    jaw = np.array(jaw)
    # あごの先が「下が髪」の所にある時(斜め上: 奥の側のあごの下に後ろ髪が見える)は、外した列の中にあごの角がある。
    # 拾えた線のいちばん低い点から、顔の下の端を 1 列ずつたどり、下がり続ける間(段差 2px まで)だけ線に足す(F21)。上がり始めたら止める(その先は房の縁かもしれない)
    bottom = {int(x): int(np.nonzero(face[:, x])[0].max()) + 1 for x in cols}
    have = set(jaw[:, 0].astype(int)); k = jaw[:, 1].argmax(); ext = []
    for sg in (-1, 1):
        x, y, run = int(jaw[k, 0]), jaw[k, 1], []
        while x + sg in bottom and y - 1 <= bottom[x + sg] <= y + 2:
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
    feat = face & (yy > ey + 4) & ((g < 196) | (mxv < 150)) & (cls != BLUE)
    feat &= ndi.binary_erosion(face, iterations=3)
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
            if i == mi or not (2 <= area[i - 1] <= 80): continue
            cy, cx = ndi.center_of_mass(l4 == i)
            if cy < mb[1] - 4 and abs(cx - out["mouth"]["cx"]) < 45: cand.append((abs(cx - out["mouth"]["cx"]) + abs(cy - (mb[1] - 28)), cx, cy, area[i - 1]))
        if cand:
            c0 = min(cand)
            out["nose"] = [float(c0[1]), float(c0[2])]
    # 髪の外の線: 行ごとの左右の端、列ごとの上の端
    fg = cls != BG
    sil = {}
    for y in range(80, 521, 40):
        xs = np.nonzero(fg[y])[0]
        if len(xs): sil[y] = [float(xs.min()), float(xs.max() + 1)]
    out["silhouette"] = sil
    top = {}
    for x in range(382, 583, 50):
        ys = np.nonzero(fg[:, x])[0]
        if len(ys): top[x] = float(ys.min())
    out["top"] = top
    out["_cls"] = cls
    return out


def class_image(cls):
    return Image.fromarray(PALETTE[cls])
