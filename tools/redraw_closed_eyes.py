"""古い 4 表情(surprised・sad・half・shy)の閉じ目を Codex(サブスクの image_gen)で描き直して closed_* にする(じゅん 2026-11-20)。
make_closed_eyes.py の閉じ目(肌で埋めて mesh の線を重ねる)は、目の上のピンクの帯・鼻の根元の四角い段・線の位置と大きさが表情に合わない所が残った。

  redraw_closed_eyes.py prep   # source/expr960/closed/ にマスクと頼み方を書く(元の絵は results/eyes_<名前>.png = その表情の前髪なしの顔 1024)
  (codex exec -s read-only --skip-git-repo-check -i 顔1 -i マスク1 … < closed/prompt.txt で 4 枚 → closed/results/eyes_<名前>.png)
  redraw_closed_eyes.py add    # 描いた絵を元のレイヤー(eyes_<名前>)に合わせ、マスクの所だけ差し替えた closed_<名前> を書く
マスク = make_closed_eyes.py の目の範囲(眉の下から目の下の端まで)を 3px 広げた所。眉と額はマスクの外なので元のまま。
取り込むのは描いた閉じ目の線だけ。マスクの中の肌は周りの元の色からなめらかに埋める(ピンクの帯・四角い段が出ない)。
"""
import json
import sys
from pathlib import Path
import numpy as np
from PIL import Image
from scipy import ndimage as ndi
from make_closed_eyes import closed_layer, CLOSED, MODEL, ROOT

OUT = ROOT / "source/expr960/closed"
SRC = ROOT / "source/expr960/results"
BOX = (318, 150, 648, 480)        # make_expr.py と同じ(960 の中の顔の切り出し)
GEN = 1024
NAMES = ["surprised", "sad", "half", "shy"]

PROMPT = """Edit the attached images using ONLY your built-in image_gen tool. Make FOUR images, one image_gen call per pair, in this order.

HARD RULES (cost): Use ONLY the built-in image_gen tool. Do NOT call any external HTTP API. Do NOT use the OpenAI API key or ~/.openai_key. Do NOT write or run any python/node/curl script. Do NOT use gpt-image-2 or any API model. Opaque PNG, NO transparency.

Eight images are attached, in four pairs: (1,2), (3,4), (5,6), (7,8). In each pair the FIRST is a 1024x1024 crop of the same anime girl's face with one expression (her front bangs are hidden on purpose), and the SECOND is a mask of the same size: WHITE = the only area you may change (her eyes and the skin around them), BLACK = must stay pixel-identical to the first image, including her eyebrows.

For EACH pair, draw the very same face with the SAME expression, but with BOTH EYES CLOSED, as in the middle of a blink:
- A closed eye is one soft curved dark-brown lash line (the same brown ink and thickness as her current lash lines), slightly thicker in the middle, with a few short lashes at the outer corner. No white of the eye, no iris, no pupil, no highlight, no double eyelid line, no extra lines.
- Inside the white mask, the rest is plain smooth skin that continues the surrounding skin color exactly (same color as the skin just above and below). No pink band, no darker or lighter patch, no rectangle edges, no shading.
- Keep each closed eye where the open eye is, matching the expression:
  Pair 1 (surprised, big round eyes): the closed line is as WIDE as her big open eyes, a gentle downward arc across the middle of where the eye was.
  Pair 2 (sad): the closed line is a soft arc with the outer corners drooping slightly down, a sad, gentle look.
  Pair 3 (unamused half-lidded eyes): the closed line sits LOW, at the height of the lower half of the open eye (where the visible iris was), nearly flat and calm. The skin above it, up to the eyebrow, is plain forehead-colored skin with no pink band.
  Pair 4 (shy): soft closed arcs; keep her pink cheek blush below the eyes exactly as it is.

KEEP: the same girl, same face, same art style, same thin brown line art, same colors. The eyebrows and everything outside the white mask stay pixel-identical: the exact same square framing, scale and position, face outline, skin color, nose, mouth, cheeks, blush, ears, hair, hoodie, background. No tears, no sweat, no bangs, no text.

When finished, print done."""


PROMPT_SURPRISED = """Edit the FIRST attached image using ONLY your built-in image_gen tool. Make ONE image.

HARD RULES (cost): Use ONLY the built-in image_gen tool. Do NOT call any external HTTP API. Do NOT use the OpenAI API key or ~/.openai_key. Do NOT write or run any python/node/curl script. Do NOT use gpt-image-2 or any API model. Opaque PNG, NO transparency.

Two images are attached. The FIRST is a 1024x1024 crop of an anime girl's surprised face (big round eyes; her front bangs are hidden on purpose). The SECOND is a mask: WHITE = the only area you may change (her eyes and the skin around them), BLACK = must stay pixel-identical, including her raised eyebrows.

EDIT: the same surprised face with BOTH EYES CLOSED, as in the middle of a blink:
- Each closed eye is one soft dark-brown lash line, as WIDE as her big open eyes, curving DOWNWARD: a gentle U-shaped smile-down arc like a bowl (the middle of the line is LOWER than both ends), slightly thicker in the middle, with a few short lashes at the outer corner pointing down-outward. It must NOT look like happy closed eyes: NOT an upward arch, NOT ^ ^.
- Place the line across the lower-middle of where the big open eye was.
- No white of the eye, no iris, no pupil, no highlight, no double eyelid line.
- Inside the mask, the rest is plain smooth skin continuing the surrounding skin exactly.

KEEP: the same girl, same art style, same thin brown line art, same colors. Everything outside the white mask pixel-identical. No tears, no sweat, no bangs, no text.

When finished, print done."""


def laplace_fill(a, z):
    """z の中を、z の外の周りの肌の色からなめらかに埋めた RGB(z の外は元の色)"""
    from scipy.sparse import lil_matrix
    from scipy.sparse.linalg import spsolve
    H, W = z.shape
    idx = -np.ones((H, W), int)
    ys, xs = np.nonzero(z)
    idx[ys, xs] = np.arange(len(ys))
    n = len(ys)
    M = lil_matrix((n, n))
    b = np.zeros((n, 3))
    known = (a[..., 3] > 0.98) & (a[..., :3].mean(-1) > 0.75) & (a[..., 0] - a[..., 2] > 18 / 255)   # 肌だけ(眉・まつげの線は使わない)
    for k, (y, x) in enumerate(zip(ys, xs)):
        deg = 0
        for yy, xx in ((y - 1, x), (y + 1, x), (y, x - 1), (y, x + 1)):
            if not (0 <= yy < H and 0 <= xx < W):
                continue
            if z[yy, xx]:
                M[k, idx[yy, xx]] = -1
                deg += 1
            elif known[yy, xx]:
                b[k] += a[yy, xx, :3]
                deg += 1
        M[k, k] = max(deg, 1)
    M = M.tocsr()
    out = a[..., :3].copy()
    for ch in range(3):
        out[ys, xs, ch] = spsolve(M, b[:, ch])
    return out.clip(0, 1)


def layer_of(name):
    m = json.loads((MODEL / "model.json").read_text())
    by = {l["name"]: l for l in m["layers"]}
    return by["eyes_" + name], by[CLOSED]


def zone960(name):
    """マスク(960 の座標, bool)"""
    l, closed = layer_of(name)
    zu = closed_layer(l, closed, zone_only=True)
    a = np.asarray(Image.open(MODEL / l["file"]).convert("RGBA"), np.float32) / 255
    dark = (a[..., 3] > 0.3) & (a[..., :3].mean(-1) < 0.75) & ~zu      # 目の範囲の外の横長の線 = 眉。広げた分で欠けないように除く
    lab, k = ndi.label(dark, structure=np.ones((3, 3)))
    brow = np.isin(lab, [i + 1 for i, sl in enumerate(ndi.find_objects(lab)) if sl[1].stop - sl[1].start >= 20])
    z = ndi.binary_dilation(zu, iterations=3) & ~ndi.binary_dilation(brow, iterations=1)
    full = np.zeros((960, 960), bool)
    full[l["y"]:l["y"] + l["h"], l["x"]:l["x"] + l["w"]] = z
    return full


def prep():
    (OUT / "results").mkdir(parents=True, exist_ok=True)
    x0, y0, x1, y1 = BOX
    for n in NAMES:
        z = zone960(n)
        Image.fromarray((z[y0:y1, x0:x1] * 255).astype(np.uint8)).resize((GEN, GEN), Image.NEAREST).save(OUT / f"mask_{n}.png")
    (OUT / "prompt.txt").write_text(PROMPT)
    print("codex exec -s read-only --skip-git-repo-check " + " ".join(f"-i {SRC}/eyes_{n}.png -i {OUT}/mask_{n}.png" for n in NAMES) + f" < {OUT}/prompt.txt")


def add():
    m = json.loads((MODEL / "model.json").read_text())
    x0, y0, x1, y1 = BOX
    for n in NAMES:
        l, _ = layer_of(n)
        a = np.asarray(Image.open(MODEL / l["file"]).convert("RGBA"), np.float32) / 255
        H, W = a.shape[:2]
        z = zone960(n)[l["y"]:l["y"] + H, l["x"]:l["x"] + W]
        # 描いた絵を 960 の大きさに戻し、元のレイヤーと上下左右のずれ・色味を合わせる(マスクの外の不透明な所で比べる)
        # 1) 描いた絵を、頼んだ元の絵(results/eyes_<名前>.png)にマスクの外の全体(髪・輪郭・鼻・口)で合わせる(少し拡大縮小していることがある)
        orig = np.asarray(Image.open(SRC / f"eyes_{n}.png").convert("RGB").resize((GEN, GEN), Image.LANCZOS), np.float32) / 255
        mk = np.asarray(Image.open(OUT / f"mask_{n}.png").convert("L")) > 127
        okeep = ~ndi.binary_dilation(mk, iterations=24)
        src = Image.open(OUT / "results" / f"eyes_{n}.png").convert("RGB")
        def place(sc, dx, dy):
            sz = round(GEN * sc)
            g = np.asarray(src.resize((sz, sz), Image.LANCZOS), np.float32) / 255
            o = (GEN - sz) // 2
            out = np.zeros((GEN, GEN, 3), np.float32)
            ys, xs = slice(max(0, o + dy), min(GEN, o + dy + sz)), slice(max(0, o + dx), min(GEN, o + dx + sz))
            out[ys, xs] = g[ys.start - o - dy:ys.stop - o - dy, xs.start - o - dx:xs.stop - o - dx]
            return out
        e0 = float(np.abs(place(1.0, 0, 0)[::2, ::2] - orig[::2, ::2]).mean(-1)[okeep[::2, ::2]].mean())
        best = (e0, 1.0, 0, 0)
        for sc in (np.arange(0.90, 1.101, 0.01) if e0 > 6 / 255 else []):   # 同じ大きさ・位置で合っていれば探さない
            for dy in range(-40, 41, 4):
                for dx in range(-40, 41, 4):
                    e = float(np.abs(place(sc, dx, dy)[::4, ::4] - orig[::4, ::4]).mean(-1)[okeep[::4, ::4]].mean())
                    if e < best[0]:
                        best = (e, sc, dx, dy)
        _, sc0, dx0, dy0 = best
        for sc in (np.arange(sc0 - 0.01, sc0 + 0.0101, 0.0025) if e0 > 6 / 255 else []):
            for dy in range(dy0 - 4, dy0 + 5):
                for dx in range(dx0 - 4, dx0 + 5):
                    e = float(np.abs(place(sc, dx, dy)[::2, ::2] - orig[::2, ::2]).mean(-1)[okeep[::2, ::2]].mean())
                    if e < best[0]:
                        best = (e, sc, dx, dy)
        gen = place(best[1], best[2], best[3])
        print(f"{n}: 描いた絵 → 元の絵 倍率 {best[1]:.4f} ずれ ({best[2]}, {best[3]}) 誤差 {best[0] * 255:.1f}")
        # 2) 元の絵 → 元のレイヤーのずれ(make_expr.py で付いた物)を、目ごと同じ絵の所で求めて、描いた絵にも同じだけ付ける
        to330 = lambda im: np.asarray(Image.fromarray((im * 255 + 0.5).astype(np.uint8)).resize((x1 - x0, y1 - y0), Image.LANCZOS), np.float32) / 255
        o330, g330 = to330(orig), to330(gen)
        P = 12
        def win(img, dx, dy):
            full = np.zeros((960 + 2 * P, 960 + 2 * P, 3), np.float32)
            full[y0 + P:y1 + P, x0 + P:x1 + P] = img
            return full[l["y"] + P - dy:l["y"] + P - dy + H, l["x"] + P - dx:l["x"] + P - dx + W]
        lk = a[..., 3] > 0.98
        best = min((float(np.abs(win(o330, dx, dy) - a[..., :3]).mean(-1)[lk].mean()), dx, dy) for dy in range(-P, P + 1) for dx in range(-P, P + 1))
        c = win(g330, best[1], best[2])
        keep = lk & ~ndi.binary_dilation(z, iterations=6)
        best = (float(np.abs(c - a[..., :3]).mean(-1)[keep].mean()),) + best[1:]
        c = (c + np.median((a[..., :3] - c)[keep], axis=0)).clip(0, 1)
        print(f"{n}: 元の絵 → レイヤー ずれ ({best[1]}, {best[2]}) 差し替え後のマスクの外の誤差 {best[0] * 255:.1f}")
        # マスクの中の肌は描いた色を使わない(描いた絵は上のピンクの肌を目の所までそのまま伸ばし、横の端に段も出た)。
        # マスクの周りの見えている肌の色から、なめらかに埋める(ラプラス方程式。周りが上はピンク・下は白なら、その間をなだらかに移る)
        # 周りはレイヤーが透明な所が多いので、下の顔(face)に重ねた色で見る
        face_l = next(q for q in m["layers"] if q["name"] == "face")
        fimg = np.asarray(Image.open(MODEL / face_l["file"]).convert("RGBA"), np.float32) / 255
        under = np.zeros((960, 960, 4), np.float32)
        under[face_l["y"]:face_l["y"] + face_l["h"], face_l["x"]:face_l["x"] + face_l["w"]] = fimg
        under = under[l["y"]:l["y"] + H, l["x"]:l["x"] + W]
        ao = a[..., 3:]
        seen = np.concatenate([a[..., :3] * ao + under[..., :3] * (1 - ao), np.maximum(ao, under[..., 3:])], -1)
        skin = laplace_fill(seen, z)
        clum = c.mean(-1)
        sk = float(np.percentile(clum[z], 70))     # 描いた絵のマスクの中の肌の明るさ
        la = z * np.clip((sk - 12 / 255 - clum) / (70 / 255), 0, 1)
        lab, k = ndi.label(la > 0.3)                     # 閉じ目の線(大きい塊)だけ。マスクの縁に残った細いかけらは捨てる
        if k:
            big = np.isin(lab, 1 + np.nonzero(ndi.sum(la > 0.3, lab, range(1, k + 1)) >= 40)[0])
            la *= ndi.binary_dilation(big, iterations=2)
        la = la[..., None]
        c = skin * (1 - la) + c * la
        # マスクの所だけ差し替え(縁は 1.5px でなじませる)。元が透明な所は下の顔へなだらかに
        w = np.clip(ndi.gaussian_filter(z.astype(np.float32), 1.5) * 2, 0, 1)[..., None]
        ao = a[..., 3:]
        al = w + ao * (1 - w)
        rgb = (c * w + a[..., :3] * ao * (1 - w)) / np.maximum(al, 1e-6)
        out = np.concatenate([rgb, al], -1)
        Image.fromarray((out * 255 + 0.5).clip(0, 255).astype(np.uint8), "RGBA").save(MODEL / "layers" / f"closed_{n}.png")
    # model.json の closed_* の位置・大きさは元のレイヤーと同じなので書き換え不要
    names = {l["name"] for l in m["layers"]}
    assert all(f"closed_{n}" in names for n in NAMES)


if __name__ == "__main__":
    if sys.argv[1] == "prep_surprised":      # びっくりだけ下向きの弧で描き直す(^^ に見えた。じゅん 2026-11-20)
        (OUT / "prompt_surprised.txt").write_text(PROMPT_SURPRISED)
        print(f"codex exec -s read-only --skip-git-repo-check -i {SRC}/eyes_surprised.png -i {OUT}/mask_surprised.png < {OUT}/prompt_surprised.txt")
    else:
        {"prep": prep, "add": add}[sys.argv[1]]()
