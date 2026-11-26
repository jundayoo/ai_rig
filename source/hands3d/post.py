"""描き出した 4 倍の絵から、等倍・リグに差し込む絵・見比べの絵・数字を作る(render_hand.py --all が最後に呼ぶ)。

  python3 source/hands3d/post.py
出す物:
  source/hands3d/out/*_1x.png              等倍(4 倍の 1/4)
  source/hands3d/fit/<見本の名前>_A.png・_B.png
        今の手の絵(models/ai6/layers/hand_open_r など 4 つ)と同じ画像サイズ・重なる位置・重なる大きさに置いた等倍の絵。
        レイヤーの絵と差し替えるだけで試せる。重なりの数字は fit/report.json
  docs/qa/hand3d/compare_open.png          今の hand_open_r・前の回・今の回(等倍と 4 倍・白と濃い色)
  docs/qa/hand3d/curl_strip.png            開く → 握る 8 コマ(今の回と前の回)
  docs/qa/hand3d/poses_sheet.png           今の 4 つの手の絵と、それに重ねた 3D・ほかの姿
  docs/qa/hand3d/rest_compare.png          下ろした手: 今の絵と 3D(A・B)
  docs/qa/hand3d/shade_ab.png              塗り A(くっきり 2 段)と B(ぼかした淡い影)
  docs/qa/hand3d/measure.json              高さ・線の太さ・色・指の長さ・重なり
"""
import os, glob, json, math
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
OUT = os.path.join(HERE, "out")
QA = os.path.join(ROOT, "docs", "qa", "hand3d")
PREV = os.path.join(QA, "round2", "out")      # 前の回(並べて比べる)
PREV_NAME = "2 回目"
NOW_NAME = "3 回目"
LAYERS = os.path.join(ROOT, "models", "ai6", "layers")
REF = os.path.join(LAYERS, "hand_open_r.png")
DARK = (0x23, 0x23, 0x2b, 255)
WHITE = (255, 255, 255, 255)
K = 760.0 / 193.0            # 見本の 1px が 4 倍の絵で何 px か
FONT = "/System/Library/Fonts/ヒラギノ角ゴシック W4.ttc"


def font(sz):
    try:
        return ImageFont.truetype(FONT, sz)
    except Exception:
        return ImageFont.load_default()


def resize_pm(im, size):
    """透明な所の色がにじまないよう、不透明度を掛けてから大きさを変えて戻す"""
    a = np.array(im.convert("RGBA")).astype(float)
    a[..., :3] *= a[..., 3:4] / 255.0
    s = Image.fromarray(a.round().astype("uint8"), "RGBA").resize(size, Image.LANCZOS)
    b = np.array(s).astype(float)
    al = np.maximum(b[..., 3:4], 1) / 255.0
    b[..., :3] = np.clip(b[..., :3] / al, 0, 255)
    return Image.fromarray(b.round().astype("uint8"), "RGBA")


SH = "A"                      # 並べる絵に使う塗り(B も同じ名前で描き出してある)


def load4(name, sh=None, src=None):
    p = os.path.join(src or OUT, f"{name}_{sh or SH}_4x.png")
    if not os.path.exists(p):                     # 1・2 回目の絵は塗りの名前が付いていない
        p = os.path.join(src or OUT, f"{name}_4x.png")
    return Image.open(p).convert("RGBA")


def meta(name, sh=None, src=None):
    p = os.path.join(src or OUT, f"{name}_{sh or SH}.json")
    if not os.path.exists(p):
        p = os.path.join(src or OUT, f"{name}.json")
    return json.load(open(p))


def scaled(im, f):
    return resize_pm(im, (max(1, round(im.width * f)), max(1, round(im.height * f))))


def affine_pm(im, size, k, ox, oy):
    """出力の (x, y) ← 入力の (x*k + ox, y*k + oy)。不透明度を掛けてから写す"""
    a = np.array(im.convert("RGBA")).astype(float)
    a[..., :3] *= a[..., 3:4] / 255.0
    t = Image.fromarray(a.round().astype("uint8"), "RGBA").transform(size, Image.AFFINE, (k, 0, ox, 0, k, oy), resample=Image.BICUBIC)
    b = np.array(t).astype(float)
    al = np.maximum(b[..., 3:4], 1) / 255.0
    b[..., :3] = np.clip(b[..., :3] / al, 0, 255)
    return Image.fromarray(b.round().astype("uint8"), "RGBA")


def to_ref_frame(name, zoom=1, sh=None, src=None):
    """4 倍の絵 → 見本と同じ位置(140x197 の zoom 倍)。絵と一緒に書いた位置(ref00)を使う"""
    im, m = load4(name, sh, src), meta(name, sh, src)
    ox, oy = m["ref00_px_4x"]
    if zoom == 1:                      # 先に 1/4 へ縮めてから、位置を小数まで合わせる
        s = resize_pm(im, (im.width // 4, im.height // 4))
        return affine_pm(s, (140, 197), K / 4, ox / 4, oy / 4)
    return affine_pm(im, (140 * zoom, 197 * zoom), K / zoom, ox, oy)


# ---- 見本のレイヤーに重ねる(リグに差し込む絵) ---------------------------------------
FIT_POSE = {"hand_open_r": "open_palm", "hand_rest_r": "rest", "hand_cover_r": "cover", "hand_fist_r": "fistref"}
FITDIR = os.path.join(HERE, "fit")


def best_shift(ref, ours, y0):
    """ずらして重なりが最大の位置(FFT)。返す: iou, dx, dy(ours を置く左上)"""
    N = 512
    R = np.zeros((N, N)); O = np.zeros((N, N))
    rv = ref.copy(); rv[:y0] = False
    R[:ref.shape[0], :ref.shape[1]] = rv
    O[:ours.shape[0], :ours.shape[1]] = ours
    c = np.fft.irfft2(np.fft.rfft2(R) * np.conj(np.fft.rfft2(O)), s=(N, N))
    iy, ix = np.unravel_index(np.argmax(c), c.shape)
    dy = iy if iy < N // 2 else iy - N
    dx = ix if ix < N // 2 else ix - N
    return dx, dy


def iou_rows(ref, ours, y0):
    a, b = ref[y0:], ours[y0:]
    return float((a & b).sum() / max(1, (a | b).sum()))


def fit_layer(refname, sh, params):
    """見本と同じ画像サイズ・重なる位置・重なる大きさに置いた等倍の絵を作る"""
    ref = Image.open(os.path.join(LAYERS, refname + ".png")).convert("RGBA")
    rm = np.array(ref)[..., 3] > 128
    y0 = params.get(refname, {}).get("compare_from_row", 0)
    im = load4(FIT_POSE[refname], sh)
    al = im.split()[3]
    best = None
    for s in np.arange(0.84, 1.121, 0.02):        # 見本のレイヤーごとに絵の大きさが違う(0.88〜1.1 倍)
        m = np.array(al.resize((max(1, round(im.width * s / K)), max(1, round(im.height * s / K))), Image.BILINEAR)) > 128
        dx, dy = best_shift(rm, m, y0)
        c = np.zeros_like(rm)
        ys, xs = np.nonzero(m)
        ok = (ys + dy >= 0) & (ys + dy < rm.shape[0]) & (xs + dx >= 0) & (xs + dx < rm.shape[1])
        c[ys[ok] + dy, xs[ok] + dx] = True
        # 見本の枠の外へ出た分も「重なっていない」に数える(枠で切れた絵は差し替えに使えない)。
        # ただし上へ出るのは手首の先なのでよい
        out_n = int(((~ok) & (ys + dy >= 0)).sum())
        a_, b_ = rm[y0:], c[y0:]
        v = float((a_ & b_).sum() / max(1, (a_ | b_).sum() + 3 * out_n))      # はみ出しは 3 倍に数える
        if best is None or v > best[0]:
            best = (v, float(s), dx, dy)
    _, s0, dx0, dy0 = best
    best = None
    for s in (s0 - 0.01, s0, s0 + 0.01):          # 大きさと位置を細かく
        for ddx in np.arange(-1, 1.01, 0.25):
            for ddy in np.arange(-1, 1.01, 0.25):
                dx, dy = dx0 + ddx, dy0 + ddy
                P_ = 40                                      # 枠の外も見るための余白
                big = affine_pm(im, (ref.width + 2 * P_, ref.height + P_), K / s, -(dx + P_) * K / s, -dy * K / s)
                bm = np.array(big)[..., 3] > 128
                rb = np.zeros_like(bm)
                rb[:ref.height, P_:P_ + ref.width] = rm
                outside = int(bm.sum() - bm[:ref.height, P_:P_ + ref.width].sum())
                iou = iou_rows(rb, bm, y0)
                a_, b_ = rb[y0:], bm[y0:]
                v = float((a_ & b_).sum() / max(1, (a_ | b_).sum() + 2 * outside))
                if best is None or v > best[0]:
                    best = (v, s, dx, dy, big.crop((P_, 0, P_ + ref.width, ref.height)), outside, iou)
    v, s, dx, dy, out, outside, iou = best
    v = iou
    return out, {"iou": round(v, 4), "cut_off_px": outside, "scale": round(float(s), 3), "offset_px": [round(float(dx), 2), round(float(dy), 2)],
                 "size": list(ref.size), "compared_from_row": y0}


def make_fits():
    params = json.load(open(os.path.join(FITDIR, "params.json"))) if os.path.exists(os.path.join(FITDIR, "params.json")) else {}
    rep = {}
    for refname in FIT_POSE:
        if not os.path.exists(os.path.join(OUT, f"{FIT_POSE[refname]}_A_4x.png")):
            continue
        place = None
        for sh in ("A", "B"):
            out, info = fit_layer(refname, sh, params)
            out.save(os.path.join(FITDIR, f"{refname}_{sh}.png"))
            rep[f"{refname}_{sh}"] = info
        rep[refname + "_hand"] = params.get(refname, {}).get("hand", "open")
    json.dump(rep, open(os.path.join(FITDIR, "report.json"), "w"), ensure_ascii=False, indent=1)
    return rep


def fit_zoom(refname, sh, info, zoom=4):
    """重ねた位置のまま、4 倍で描いた絵から zoom 倍を作る"""
    im = load4(FIT_POSE[refname], sh)
    s, (dx, dy) = info["scale"], info["offset_px"]
    w, h = info["size"]
    return affine_pm(im, (w * zoom, h * zoom), K / s / zoom, -dx * K / s, -dy * K / s)


# ---- 数字 ------------------------------------------------------------------------
def lum(a):
    return a[..., :3].sum(-1)


def colors(im):
    a = np.array(im).astype(float)
    op = a[..., 3] > 250
    m = Image.fromarray((op * 255).astype("uint8"))
    inner = np.array(m.filter(ImageFilter.MinFilter(9))) > 0      # 縁から 4px 内側
    inner3 = np.array(m.filter(ImageFilter.MinFilter(5))) > 0
    px = a[inner][:, :3]
    o = np.argsort(px.sum(1))
    band = a[op & ~inner3][:, :3]
    ob = np.argsort(band.sum(1))
    return {
        "skin": [round(v) for v in np.median(px, 0)],
        "shade": [round(v) for v in px[o[: max(1, len(o) // 20)]].mean(0)],       # 中の暗い方 5% の平均
        "line": [round(v) for v in band[ob[: max(1, len(ob) // 5)]].mean(0)],     # 縁の帯の暗い方 2 割の平均
        "line_core": [round(v) for v in band[ob[: max(1, len(ob) // 50)]].mean(0)],
    }


def line_width(im, skin, line):
    """縦にまっすぐな外の縁で、線の太さ(px)。暗さ(肌 0 〜 線 1)× 不透明度 を縁から内へ足す"""
    a = np.array(im).astype(float)
    al = a[..., 3] / 255.0
    sk, ln = sum(skin), sum(line)
    dark = np.clip((sk - lum(a)) / (sk - ln), 0, 1.3) * al
    mask = al > 0.5
    H, W = mask.shape
    vals = []
    for side in (0, 1):
        edge = {}
        for y in range(H):
            xs = np.nonzero(mask[y])[0]
            if len(xs):
                edge[y] = xs[0] if side == 0 else xs[-1]
        for y, x in edge.items():
            if y - 2 not in edge or y + 2 not in edge:
                continue
            if abs(int(edge[y - 2]) - int(edge[y + 2])) > 1:
                continue
            step = 1 if side == 0 else -1
            prof = [dark[y, x + step * k] if 0 <= x + step * k < W else 0.0 for k in range(-3, 11)]
            base = float(np.median(prof[-3:]))
            vals.append(sum(max(0.0, p - base) for p in prof[:-3]))
    return round(float(np.median(vals)), 2), len(vals)


def finger_lengths(im, center=(100, 80)):
    """手のひらの中心から見た輪郭の遠さ。山 = 指先・谷 = 指の股。指の長さ = 山 − 隣の谷"""
    a = np.array(im)[..., 3] > 128
    ys, xs = np.nonzero(a)
    ang = np.degrees(np.arctan2(ys - center[1], xs - center[0]))     # 0 = 右・90 = 下・180 = 左
    r = np.hypot(xs - center[0], ys - center[1])
    bins = np.arange(60, 200, 1.0)
    prof = np.array([r[(ang >= b) & (ang < b + 1)].max() if ((ang >= b) & (ang < b + 1)).any() else 0 for b in bins])
    prof = np.convolve(prof, np.ones(3) / 3, mode="same")
    peaks = [i for i in range(2, len(prof) - 2) if prof[i] >= prof[i - 1] and prof[i] > prof[i + 1]
             and prof[i] == prof[max(0, i - 6): i + 7].max() and prof[i] > 60]
    peaks = sorted(sorted(peaks, key=lambda i: -prof[i])[:5])
    names = ["pinky", "ring", "middle", "index", "thumb"]
    if len(peaks) != 5:
        return {"error": f"指先が {len(peaks)} 個"}
    valleys = [min(range(peaks[i], peaks[i + 1]), key=lambda j: prof[j]) for i in range(4)]
    out = {}
    for i, n in enumerate(names):
        vs = [prof[valleys[j]] for j in (i - 1, i) if 0 <= j < 4]
        out[n] = round(float(prof[peaks[i]] - np.mean(vs)), 1)
    return out


def widths(im):
    """見本と同じ場所で測る幅(px): 手首・手のひら・各指の真ん中"""
    a = np.array(im)[..., 3] > 128
    def row(y):
        xs = np.nonzero(a[y])[0]
        return int(xs[-1] - xs[0] + 1) if len(xs) else 0
    def run(y, x):
        """(x, y) を含む、その行の続きの幅"""
        if not a[y, x]:
            return 0
        l = x
        while l > 0 and a[y, l - 1]:
            l -= 1
        r = x
        while r < a.shape[1] - 1 and a[y, r + 1]:
            r += 1
        return r - l + 1
    return {"wrist_y12": row(12), "wrist_y28": row(28), "palm_y80": run(80, 100),
            "pinky_y150": run(150, 124), "ring_y160": run(160, 91), "pinky_tip_y172": run(172, 125)}


def tone_share(name):
    """線から離れた中の px が、塗りの 3 色(肌・影 1・影 2)± 3 に入っている割合"""
    im = np.array(load4(name)).astype(int)
    m = Image.fromarray(((im[..., 3] > 250) * 255).astype("uint8")).filter(ImageFilter.MinFilter(21))
    px = im[np.array(m) > 0][:, :3]
    tones = [(254, 232, 224), (251, 216, 208), (246, 203, 194)]
    d = np.stack([np.abs(px - np.array(t)).max(1) for t in tones], 1)
    near = d.min(1) <= 3
    return {"in_3_tones_pct": round(float(near.mean() * 100), 1),
            "share_pct": [round(float(((d.argmin(1) == i) & near).mean() * 100), 1) for i in range(3)]}


def measure(fits):
    ref = Image.open(REF).convert("RGBA")
    ours = to_ref_frame("open_palm")
    ours4 = load4("open_palm")
    ours1 = Image.open(os.path.join(OUT, f"open_palm_{SH}_1x.png")).convert("RGBA")
    prev = to_ref_frame("open_palm", src=PREV) if os.path.exists(os.path.join(PREV, "open_palm.json")) else None
    cr, co = colors(ref), colors(ours)
    wr, nr = line_width(ref, cr["skin"], cr["line_core"])
    wo, no = line_width(ours, cr["skin"], cr["line_core"])
    fr, fo = finger_lengths(ref), finger_lengths(ours)
    ar = np.array(ref)[..., 3] > 128
    ao = np.array(ours)[..., 3] > 128
    ok = "error" not in fr and "error" not in fo
    res = {
        "height_px": {"ours_4x": ours4.getbbox()[3] - ours4.getbbox()[1], "ours_1x": ours1.getbbox()[3] - ours1.getbbox()[1],
                      "ref": ref.getbbox()[3] - ref.getbbox()[1]},
        "line_width_px": {"ref": wr, "ours": wo, "diff": round(wo - wr, 2), "rows": [nr, no]},
        "color": {k: {"ref": cr[k], "ours": co[k], "diff": [o - r for o, r in zip(co[k], cr[k])]} for k in cr},
        "finger_length_px": {n: {"ref": fr[n], "ours": fo[n], "diff_pct": round((fo[n] / fr[n] - 1) * 100, 1)}
                             for n in ("thumb", "index", "middle", "ring", "pinky")} if ok else {"ref": fr, "ours": fo},
        "width_px": {k: {"ref": v, "ours": widths(ours)[k]} for k, v in widths(ref).items()},
        "silhouette_iou": round(float((ar & ao).sum() / (ar | ao).sum()), 4),
        "tones_A_open_palm": tone_share("open_palm"),
        "fit_to_layers": {k: v for k, v in fits.items() if not k.endswith("_hand")},
    }
    if prev is not None:
        a1 = np.array(prev)[..., 3] > 128
        res["prev_round"] = {"silhouette_iou": round(float((ar & a1).sum() / (ar | a1).sum()), 4)}
    return res, ref, ours, prev


# ---- 並べた絵 ---------------------------------------------------------------------
def label(d, xy, text, fill, sz=16):
    d.text(xy, text, fill=fill, font=font(sz))


def fg_of(bg):
    return (40, 40, 40, 255) if bg == WHITE else (235, 235, 235, 255)


def place(sheet, im, x, y, cw):
    """枠の横の真ん中・上をそろえて置く"""
    sheet.alpha_composite(im, (x + (cw - im.width) // 2, y))


def grid(cells, cw, ch, cols, path, bgs=(WHITE, DARK), top=34):
    """cells = [(絵, 見出し)] を cols 列で並べ、白と濃い色の 2 通りを縦に積む"""
    rows = math.ceil(len(cells) / cols)
    sheet = Image.new("RGBA", (cw * cols, ch * rows * len(bgs)), WHITE)
    d = ImageDraw.Draw(sheet)
    for b, bg in enumerate(bgs):
        y0 = b * ch * rows
        d.rectangle([0, y0, cw * cols, y0 + ch * rows], fill=bg)
        for i, (im, t) in enumerate(cells):
            x, y = (i % cols) * cw, y0 + (i // cols) * ch
            if im is not None:
                im = im.crop((0, 0, min(im.width, cw), min(im.height, ch - top)))
                place(sheet, im, x, y + top, cw)
            label(d, (x + 8, y + 8), t, fg_of(bg), 15)
    sheet.convert("RGB").save(path)


def compare_open(ref, ours, prev):
    one = [(ref, "今の絵 等倍")] + ([(prev, PREV_NAME + " 等倍")] if prev else []) + [(ours, NOW_NAME + " 等倍")]
    four = [(resize_pm(ref, (560, 788)), "今の絵 4 倍(拡大)")]
    if prev:
        four.append((to_ref_frame("open_palm", zoom=4, src=PREV), PREV_NAME + " 4 倍"))
    four.append((to_ref_frame("open_palm", zoom=4), NOW_NAME + " 4 倍(4 倍で描いた物)"))
    pad, top = 20, 44
    cw = pad + len(one) * (140 + pad) + pad + len(four) * (560 + pad)
    ch = top + 788 + pad
    sheet = Image.new("RGBA", (cw, ch * 2), WHITE)
    d = ImageDraw.Draw(sheet)
    for row, bg in enumerate((WHITE, DARK)):
        y0 = row * ch
        d.rectangle([0, y0, cw, y0 + ch], fill=bg)
        x = pad
        for im, name in one:
            sheet.alpha_composite(im, (x, y0 + top))
            label(d, (x, y0 + 12), name, fg_of(bg), 14)
            x += 140 + pad
        x += pad
        for im, name in four:
            sheet.alpha_composite(im, (x, y0 + top))
            label(d, (x, y0 + 12), name, fg_of(bg))
            x += 560 + pad
    sheet.convert("RGB").save(os.path.join(QA, "compare_open.png"))


def curl_strip():
    n = len(glob.glob(os.path.join(OUT, f"curl_*_palm_{SH}_4x.png")))
    cw, chh, f = 320, 410, 0.5
    rows = [(WHITE, "palm", None, NOW_NAME), (WHITE, "back", None, NOW_NAME), (DARK, "palm", None, NOW_NAME), (DARK, "back", None, NOW_NAME)]
    if os.path.exists(os.path.join(PREV, "curl_01_palm_4x.png")):
        rows += [(WHITE, "palm", PREV, PREV_NAME), (WHITE, "back", PREV, PREV_NAME)]
    sheet = Image.new("RGBA", (cw * n, (chh + 30) * len(rows) + 260), WHITE)
    d = ImageDraw.Draw(sheet)
    y = 0
    for bg, v, src, tag in rows:
        d.rectangle([0, y, cw * n, y + chh + 30], fill=bg)
        for i in range(n):
            im = scaled(load4(f"curl_{i+1:02d}_{v}", src=src), f)
            im = im.crop((0, 0, im.width, min(im.height, chh)))
            place(sheet, im, i * cw, y + 30, cw)
            label(d, (i * cw + 8, y + 6), f"{tag} {i+1}/{n} {'手のひら側' if v == 'palm' else '手の甲側'}(等倍の 2 倍)", fg_of(bg), 14)
        y += chh + 30
    half = cw * n // 2
    for j, bg in enumerate((WHITE, DARK)):
        d.rectangle([j * half, y, (j + 1) * half, y + 260], fill=bg)
        label(d, (j * half + 8, y + 6), NOW_NAME + " 等倍(リグで使う大きさ)", fg_of(bg), 14)
        for i in range(n):
            im = Image.open(os.path.join(OUT, f"curl_{i+1:02d}_palm_{SH}_1x.png")).convert("RGBA")
            place(sheet, im, j * half + i * 158, y + 34, 158)
    sheet.convert("RGB").save(os.path.join(QA, "curl_strip.png"))


REF_TITLE = {"hand_open_r": "開いた手", "hand_rest_r": "下ろした手", "hand_cover_r": "手の甲", "hand_fist_r": "握った手"}


def poses_sheet(fits):
    """今の 4 つの手の絵と、それに重ねた 3D(等倍の 2 倍)。下の段はほかの姿"""
    cells = []
    for r in REF_TITLE:
        im = Image.open(os.path.join(LAYERS, r + ".png")).convert("RGBA")
        cells.append((resize_pm(im, (im.width * 2, im.height * 2)), "今: " + REF_TITLE[r]))
    cells += [(None, ""), (None, "")]
    for r in REF_TITLE:
        k = f"{r}_{SH}"
        cells.append((fit_zoom(r, SH, fits[k], 2) if k in fits else None,
                      f"3D: {REF_TITLE[r]}(重なり {fits[k]['iou']:.2f})" if k in fits else ""))
    cells += [(None, ""), (None, "")]
    for nm, t in (("relax_palm", "3D: 力を抜いた手"), ("open_back", "3D: 開いた手(甲)"), ("relax_back", "3D: 力を抜いた手(甲)"),
                  ("curl_05_palm", "3D: 握る途中"), ("curl_08_palm", "3D: 握った手(手のひら側)"), ("curl_08_back", "3D: 握った手(真裏)")):
        cells.append((scaled(load4(nm), 2 / K), t))
    grid(cells, 330, 430, 6, os.path.join(QA, "poses_sheet.png"))


def rest_compare(fits):
    """下ろした手: 今の絵と 3D(A・B)を同じ位置・同じ大きさで。等倍と 4 倍"""
    r = "hand_rest_r"
    ref = Image.open(os.path.join(LAYERS, r + ".png")).convert("RGBA")
    w, h = ref.size
    one = [(ref, "今の絵 等倍")]
    four = [(resize_pm(ref, (w * 4, h * 4)), "今の絵 4 倍(拡大)")]
    for sh in ("A", "B"):
        k = f"{r}_{sh}"
        one.append((Image.open(os.path.join(FITDIR, k + ".png")).convert("RGBA"), f"3D 塗り {sh} 等倍"))
        four.append((fit_zoom(r, sh, fits[k], 4), f"3D 塗り {sh} 4 倍(重なり {fits[k]['iou']:.2f})"))
    pad, top = 20, 44
    cw = pad + len(one) * (w + 50) + pad + len(four) * (w * 4 + pad)
    ch = top + h * 4 + pad
    sheet = Image.new("RGBA", (cw, ch * 2), WHITE)
    d = ImageDraw.Draw(sheet)
    for row, bg in enumerate((WHITE, DARK)):
        y0 = row * ch
        d.rectangle([0, y0, cw, y0 + ch], fill=bg)
        x = pad
        for im, name in one:
            sheet.alpha_composite(im, (x, y0 + top))
            label(d, (x, y0 + 12), name, fg_of(bg), 12)
            x += w + 50
        x += pad
        for im, name in four:
            sheet.alpha_composite(im, (x, y0 + top))
            label(d, (x, y0 + 12), name, fg_of(bg), 15)
            x += w * 4 + pad
    sheet.convert("RGB").save(os.path.join(QA, "rest_compare.png"))


def shade_ab(fits):
    """塗り A / B を、今の絵と同じ位置・同じ大きさで並べる(等倍の 3 倍)"""
    cells = []
    for r in REF_TITLE:
        im = Image.open(os.path.join(LAYERS, r + ".png")).convert("RGBA")
        cells.append((resize_pm(im, (im.width * 3, im.height * 3)), "今の絵 / " + REF_TITLE[r]))
        for sh in ("A", "B"):
            k = f"{r}_{sh}"
            cells.append((fit_zoom(r, sh, fits[k], 3) if k in fits else None,
                          f"塗り {sh}" + ("(くっきり 2 段)" if sh == "A" else "(ぼかした淡い影)") + " / " + REF_TITLE[r]))
    grid(cells, 440, 640, 6, os.path.join(QA, "shade_ab.png"))


def main():
    os.makedirs(QA, exist_ok=True)
    for f in sorted(glob.glob(os.path.join(OUT, "*_4x.png"))):
        im = Image.open(f)
        resize_pm(im, (im.width // 4, im.height // 4)).save(f.replace("_4x.png", "_1x.png"))
    fits = make_fits()
    res, ref, ours, prev = measure(fits)
    compare_open(ref, ours, prev)
    curl_strip()
    poses_sheet(fits)
    rest_compare(fits)
    shade_ab(fits)
    json.dump(res, open(os.path.join(QA, "measure.json"), "w"), ensure_ascii=False, indent=1)
    print("MEASURE " + json.dumps(res, ensure_ascii=False))


main()
