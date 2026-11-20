#!/usr/bin/env python3
"""もみあげ(顔の横の房)と後ろ髪の中間を、髪の毛(筋)で埋める(layers/<後ろ髪>.orig.png + 描いてもらった髪 → layers/<後ろ髪>.png)。

決まり(docs/rigging_rules.md・F22): 首を振ると見えてくる髪のすき間は、色で塗らず、髪の毛(筋・毛先・線)で埋める。
  後ろ髪の絵の、正面では顔・横の房に隠れている所は、影の 1 色で筋が無い。首を振るとそこが横の房と後ろ髪の間に出て「スカスカ」に見える
  (じゅん「もみあげと後ろ髪の中間がスカスカなんよ　なんなら中間だけ生成してもいいと思ってる」)。
  色だけ明るく塗る(kf_backhair_art.py)のは不採用(じゅん「だから一旦かげを修正した所は元に戻してもいいかも　おかしいし」)。
やること:
  1. 見える所のマスクを測る(kf_backhair_art.py と同じ: 画面に出さないパペットで 25 向き)。正面で見える所 = front、どれかの向きで見える所 = any
  2. 埋める範囲 = (any − front)を grow px 広げた所(揺れ・途中の向きの分)のうち、顔の横の高さの帯(rows。目の上 〜 あごの下)で、正面で見えていない所。
     重み: front の画素は 0(正面の見た目は 1 画素も変えない)・front から edge px で 1 へ・範囲の外へは feather px でなだらかに 0 へ
  3. 髪の絵 = 後ろ髪の絵をまるごと「内側も筋のある髪」に描き直してもらった絵(src。Codex の image_gen = スキル codex-image。あいの後ろ髪の絵だけを元にする)。
     位置を輪郭で合わせ(倍率とずれを探す)、色はスポイトで合わせる: 正面で見えている髪の所で(元の絵 − 描いてもらった絵)のゆるやかな色の差(corr px)を取り、隠れている側へ広げて足す
     → 境目では隣の見えている髪と同じ色、中は描いてもらった筋・束の明暗・線がそのまま残る
  4. 画素 = 元の絵 × (1 − 重み) + 色を合わせた髪の絵 × 重み
  5. shadow がある時(案 B): 範囲を「正面で見えていない所」に限らず、顔の横の高さの帯の中の影の所全部にする(正面で見えている首の横の影のかたまりも髪に描き直す。
     明るい毛束の間の細い影は元の絵のまま = shadow.keep px)。色は明るい髪(正面で見えていて影でない所)からスポイトで取り、内側なので shadow.inner 倍。正面の見た目が首の横だけ変わる(変わった画素の数を check が出す)。
     shadow が無い時(案 A)は正面の差 0 だが、首を振って見えてくるのは「正面で見えている首の横の影」が伸びた所が大半なので、暗い影の中に筋の切れ端が混ざるだけになる(2026-11-21 に比べた。docs/qa/cubism/midhair_closeup.png)
設定は models/ai4/keyforms.src.json の midHair(幅だけ。色は絵から測る)。元の絵は .orig.png。何度かけても同じ結果。
check の終了コード: 0 = 決まりどおり / 1 = 外れ / 2 = まだかけていない(後ろ髪の絵が元の絵のまま)。--opt '<JSON>' で設定を上書きして試す・apply --out <png> で layers を書き換えずに別の場所へ書く

使い方(~/dev/tools/ai_rig で。CDP 9477 の Chrome が要る):
  uv run -q --with websockets --with pillow --with numpy --with scipy python tools/kf_midhair.py prep <フォルダ>     # 描いてもらう元の絵 input.png と prompt.txt を作る
  (cd <フォルダ> && codex exec -s read-only --skip-git-repo-check -i input.png < prompt.txt → extract_codex_image.py で回収 → src の場所へ)
  uv run -q --with websockets --with pillow --with numpy --with scipy python tools/kf_midhair.py apply [--rev <版>]   # 作り直して表を出す(--rev = マスクを測る形の版。既定は作業ツリー)
  uv run -q --with websockets --with pillow --with numpy --with scipy python tools/kf_midhair.py check [--rev <版>] [--mask <png>]   # 決まりを守っているか(破れていたら終了コード 1)
"""
import argparse, asyncio, json, sys
from pathlib import Path
import numpy as np
from PIL import Image
from scipy import ndimage as ndi

sys.path.insert(0, str(Path(__file__).parent))
from kf_cdp import Page, ROOT
import kf_backhair_art as B

MODEL = ROOT / "models/ai4"
DEF = {"layer": "back hair", "src": "source/midhair/back_hair_strands.png", "box": [83, 0, 700], "bg": [128, 128, 128],
       "rows": {"top": -1.0, "bottom": 0.6, "fade": 0.6}, "grow": 14, "edge": 2, "feather": 10, "corr": 14,
       "shadow": None,
       "quality": {"strand": 0.6, "lines": 0.5, "edge": 8, "color": 1.5, "flat": 0.1, "frontShare": 0.08}}
LUM = B.LUM

PROMPT = """Edit the attached image using ONLY your built-in image_gen tool.

HARD RULES (cost): Use ONLY the built-in image_gen tool. Do NOT call any external HTTP API. Do NOT use the OpenAI API key or ~/.openai_key. Do NOT write or run any python/node/curl script. Do NOT use gpt-image-2 or any API model. Opaque PNG is fine, NO transparency needed.

CONTEXT: The attached image is the "back hair" layer of a 2D anime character rig: long straight blonde hair that hangs behind the head and shoulders, on a flat gray background (the face and body are separate layers and are not in this picture). The outer strands on the left and right are finished: bright blonde with soft cel shading, glossy highlights and thin brown line art. But the big inner area in the middle is unfinished: it is only a flat, muddy tan fill with almost no hair strands.

EDIT: Repaint the unfinished inner area as real hair. Fill it with many long hair strands and locks that flow from the crown at the top straight down, slightly fanning outward, drawn in exactly the same anime style as the finished outer strands: the same blonde colors, the same soft cel shading with lighter and slightly darker bands for each lock, the same thin brown line art with the same line weight, lines that run continuously from top to bottom. The inner hair should be about as bright as the outer strands, only slightly darker (it is the inner side of the hair), with NO flat untextured areas, no blur, no fog. The strand lines of the inner area must connect smoothly with the finished outer strands. Medium density of strands (locks about as wide as the outer ones).

KEEP: the outer silhouette of the hair, the finished outer strands at the left and right, the framing, the size, the position, and the flat gray background exactly as they are. Square image, same composition. No face, no body, no text, no watermark.

When finished, print done.
"""


def cfg():
    src = json.load(open(MODEL / "keyforms.src.json")); model = json.load(open(MODEL / "model.json")); rig = json.load(open(MODEL / "rig.json"))
    c = {**DEF, **src.get("midHair", {})}; c["quality"] = {**DEF["quality"], **src.get("midHair", {}).get("quality", {})}
    return src, model, rig, c


def fit_gen(base, c):
    """描いてもらった絵を、後ろ髪の絵の座標へ(輪郭が重なる倍率とずれを探す)。返す: 絵(float RGB)・描いてもらった絵の髪の所・(倍率, dx, dy, 輪郭の重なり)"""
    g = Image.open(ROOT / c["src"]).convert("RGB"); x0, y0, s0 = c["box"]; H, W = base.shape[:2]; op = base[..., 3] > 128
    def place(scale, dx, dy, small=None):
        n = int(round(s0 * scale)); im = g.resize((n, n), Image.LANCZOS); out = Image.new("RGB", (W, H), tuple(c["bg"])); out.paste(im, (x0 + dx, y0 + dy))
        a = np.asarray(out).astype(float); return a, np.abs(a - np.array(c["bg"], float)).max(-1) > 40
    best = None
    box = np.zeros_like(op); box[y0 + 12:y0 + s0 - 12, x0 + 12:x0 + s0 - 12] = True
    for scale in (0.98, 0.99, 1.0, 1.01, 1.02):
        for dx in range(-8, 9, 2):
            for dy in range(-8, 9, 2):
                a, hm = place(scale, dx, dy); iou = (hm & op & box).sum() / max(1, ((hm | op) & box).sum())
                if best is None or iou > best[0]: best = (iou, scale, dx, dy)
    iou, scale, dx, dy = best; a, hm = place(scale, dx, dy)
    return a, hm, (scale, dx, dy, float(iou))


def row_band(shape, c):
    """顔の横の高さの帯(行ごとの重み 0〜1): 目の上の端 + top × 目の高さ 〜 あごの先 + bottom × 目の高さ。上下の端は 目の高さ × fade でなだらかに 0 へ(横一文字の境目を作らない)"""
    model = json.load(open(MODEL / "model.json")); L = {l["name"]: l for l in model["layers"]}; S = c["rows"]
    bh, fc, ey = L[c["layer"]], L[S.get("face", "face")], L[S.get("eye", "eyelash")]
    y0 = ey["y"] + S["top"] * ey["h"]; y1 = fc["y"] + fc["h"] + S["bottom"] * ey["h"]; fade = max(1e-6, S["fade"] * ey["h"])
    y = np.arange(shape[0]) + bh["y"]; t = np.clip(np.minimum((y - y0) / fade, (y1 - y) / fade), 0, 1)
    return t * t * (3 - 2 * t)


def region(a, M, c):
    """埋める範囲の重み(0〜1)。front は 0"""
    op = a[..., 3] > 128; front = M["正面"] & op; any_ = np.zeros_like(front)
    for v in M.values(): any_ |= v
    rows = row_band(a.shape[:2], c)[:, None] * np.ones(a.shape[1])
    N = ndi.binary_dilation(any_ & op & ~front, structure=np.ones((3, 3), bool), iterations=int(c["grow"])) & op & ~front & (rows > 0)
    N = ndi.binary_opening(N, iterations=1)
    w = np.maximum(N.astype(float), np.clip(ndi.gaussian_filter(N.astype(float), c["feather"]) * 2.0, 0, 1)) * rows   # 範囲の外へは feather px でなだらかに 0 へ
    d = ndi.distance_transform_edt(~front)                       # front からの距離: 0 → edge px で 1
    w = w * np.clip((d - 0.5) / max(1e-6, c["edge"]), 0, 1) * op
    return op, front, any_ & op, N, w


def shadow_region(a, M, c):
    """shadow の時の範囲: 顔の横の高さの帯の中の、後ろ髪の絵の「影の所」全部(正面で見えている首の横の影も入る)。
    影 = 4px でならした明るさが、すぐ隣の明るい髪(正面で見えていて影でない所)の色の shadow.dark 倍より暗い所。返り: region() と同じ並び + 明るい髪の所"""
    op = a[..., 3] > 128; front = M["正面"] & op; any_ = np.zeros_like(front)
    for v in M.values(): any_ |= v
    S = c["shadow"]; L = LUM(B.low(a, op, 4)[0]); lit = front & (L > S.get("lit", 0.85) * np.median(L[front]))
    T1, w1 = B.low(a, lit, 16); T2, _ = B.low(a, lit, 64); t = np.clip(w1 / 0.2, 0, 1)[..., None]; T = t * T1 + (1 - t) * T2
    rows = row_band(a.shape[:2], c)[:, None] * np.ones(a.shape[1])
    N = op & (L < S.get("dark", 0.9) * LUM(T)) & (rows > 0)
    # 正面で見えている所は、明るい髪から keep px より離れた影(首の横の影のかたまり)だけ。明るい毛束の間の細い影は元の絵のまま
    N = ndi.binary_opening(N & (~front | (ndi.distance_transform_edt(~lit) > S.get("keep", 10))), iterations=2)
    w = np.clip(ndi.gaussian_filter(N.astype(float), S.get("feather", 3)) * 1.6 - 0.3, 0, 1) * rows * op
    return op, front, any_ & op, N, w, lit


def compose(base, M, c):
    g, hm, fit = fit_gen(base, c)
    if c.get("shadow"):
        op, front, any_, N, w, lit = shadow_region(base, M, c); m = lit & hm; s = c["corr"]
        d1 = np.stack([ndi.gaussian_filter((base[..., k] - g[..., k]) * m, s * 2) for k in range(3)], -1) / np.maximum(ndi.gaussian_filter(m.astype(float), s * 2), 1e-6)[..., None]
        d2 = np.stack([ndi.gaussian_filter((base[..., k] - g[..., k]) * m, s * 8) for k in range(3)], -1) / np.maximum(ndi.gaussian_filter(m.astype(float), s * 8), 1e-6)[..., None]
        t = np.clip(ndi.gaussian_filter(m.astype(float), s * 2) / 0.15, 0, 1)[..., None]; w = w * hm
        fill = (g + t * d1 + (1 - t) * d2) * c["shadow"].get("inner", 0.95)       # 髪の内側なので少しだけ暗く
        out = base.copy(); out[..., :3] = np.clip(base[..., :3] * (1 - w[..., None]) + fill * w[..., None], 0, 255)
        return out, (op, front, any_, N, w, fit)
    op, front, any_, N, w = region(base, M, c)
    # スポイト: 正面で見えている髪の所で、(元の絵 − 描いてもらった絵)のゆるやかな色の差を取り、隠れている側へ広げる
    m = front & hm; s = c["corr"]; ww = ndi.gaussian_filter(m.astype(float), s)
    d1 = np.stack([ndi.gaussian_filter((base[..., k] - g[..., k]) * m, s) for k in range(3)], -1) / np.maximum(ww, 1e-6)[..., None]
    w2 = ndi.gaussian_filter(m.astype(float), s * 4)
    d2 = np.stack([ndi.gaussian_filter((base[..., k] - g[..., k]) * m, s * 4) for k in range(3)], -1) / np.maximum(w2, 1e-6)[..., None]
    t = np.clip(ww / 0.15, 0, 1)[..., None]; corr = t * d1 + (1 - t) * d2
    w = w * hm                                                    # 描いてもらった絵に髪が無い所は使わない
    out = base.copy(); out[..., :3] = np.clip(base[..., :3] * (1 - w[..., None]) + (g + corr) * w[..., None], 0, 255)
    return out, (op, front, any_, N, w, fit)


def strand(img, op, m):
    """筋の量: m の所の、明るさの細かい変化(6px でならした明るさとの差の散らばり)と、暗い細い線の画素の割合"""
    hf = LUM(img) - LUM(B.low(img, op, 6)[0]); ln = (LUM(B.low(img, op, 1)[0]) - LUM(B.low(img, op, 5)[0])) < -6
    return float(hf[m].std()), float(ln[m].mean())


def flat_ratio(img, op, m, size=16):
    """のっぺりの割合: m の所を size px の升に切り、升の中の明るさの散らばりが 2 未満の升の割合(筋が 1 本も通っていない升)"""
    L = LUM(img); ys, xs = np.nonzero(m); cell = (ys // size) * 10000 + xs // size; n = f = 0
    for cc in np.unique(cell):
        k = cell == cc
        if k.sum() < size * size * 0.5: continue
        n += 1; f += L[ys[k], xs[k]].std() < 2.0
    return f / max(1, n), n


async def main():
    ap = argparse.ArgumentParser(); ap.add_argument("cmd", choices=["prep", "apply", "check"]); ap.add_argument("dir", nargs="?"); ap.add_argument("--rev"); ap.add_argument("--mask")
    ap.add_argument("--opt", help="設定を上書きする JSON(試す用)"); ap.add_argument("--out", help="apply: 書く先(省くと layers の絵)"); args = ap.parse_args()
    src, model, rig, c = cfg()
    if args.opt: c = {**c, **json.loads(args.opt)}
    L = {l["name"]: l for l in model["layers"]}[c["layer"]]; png = MODEL / L["file"]; orig = png.with_suffix(".orig.png")
    if args.cmd == "prep":
        out = Path(args.dir); out.mkdir(parents=True, exist_ok=True); x0, y0, s0 = c["box"]
        im = Image.open(orig).convert("RGBA"); bg = Image.new("RGBA", im.size, tuple(c["bg"]) + (255,)); bg.alpha_composite(im)
        bg.convert("RGB").crop((x0, y0, x0 + s0, y0 + s0)).resize((1024, 1024), Image.LANCZOS).save(out / "input.png"); (out / "prompt.txt").write_text(PROMPT)
        print("書いた:", out / "input.png", out / "prompt.txt"); return
    P = B.poses(rig)
    async with Page() as pg:
        await pg.puppet("mh", rev=args.rev); M = await B.masks(pg, "mh", c["layer"], P)
    base = B.rgba(orig)
    want, (op, front, any_, N, w, fit) = compose(base, M, c)
    if args.cmd == "apply":
        dst = Path(args.out) if args.out else png
        Image.fromarray(np.round(want).astype(np.uint8), "RGBA").save(dst, optimize=True); print("書いた:", dst)
    img = B.rgba(Path(args.out) if args.out and args.cmd == "apply" else png)
    if args.cmd == "check" and np.abs(img - base).max() == 0:
        print("後ろ髪の絵は元の絵のまま(中間の髪はまだかけていない = じゅんが案を選ぶのを待っている)。かける時: kf_midhair.py apply"); sys.exit(2)
    print(f"後ろ髪の絵({L['w']}×{L['h']}・不透明 {int(op.sum())} 画素): 正面で見える {int(front.sum())}・首を振ると見えてくる {int((any_ & ~front).sum())}・埋める範囲(顔の横の帯・{c['grow']}px 広げた) {int(N.sum())}・重み 0.5 以上 {int((w > 0.5).sum())} 画素")
    print(f"描いてもらった絵の位置合わせ: 倍率 {fit[0]}・ずれ ({fit[1]}, {fit[2]}) px・輪郭の重なり {fit[3]:.3f}")
    fill = w > 0.5; vis = {k: int((v & fill).sum()) for k, v in M.items() if k != "正面"}
    print("向きごとに見えてくる、埋めた画素: " + "・".join(f"{k} {n}" for k, n in vis.items() if n))
    changed = np.abs(img[..., :3] - base[..., :3]).max(-1)
    cf = int((changed[front] > 0).sum()); out_changed = int((changed[~(w > 0)] > 0).sum())
    s_f, l_f = strand(base, op, front); s_0, l_0 = strand(base, op, fill); s_1, l_1 = strand(img, op, fill)
    f0, nc = flat_ratio(base, op, fill); f1, _ = flat_ratio(img, op, fill); ff, _ = flat_ratio(base, op, front)
    Q = B.paint_quality(img, base, front, op, c)
    col = lambda m_, im: "(" + ", ".join(f"{v:.0f}" for v in np.median(im[m_][:, :3], 0)) + ")"
    print(f"\n| 何 | 正面で見えている後ろ髪(物差し) | 埋める範囲 元の絵 | 埋める範囲 今の絵 |\n|---|---|---|---|\n"
          f"| 明るさの細かい変化(6px でならした明るさとの差の散らばり) | {s_f:.2f} | {s_0:.2f} | {s_1:.2f} |\n"
          f"| 暗い細い線の画素の割合 | {l_f:.3f} | {l_0:.3f} | {l_1:.3f} |\n"
          f"| のっぺりの升の割合(16px の升 {nc} 個のうち、明るさの散らばり 2 未満) | {ff:.3f} | {f0:.3f} | {f1:.3f} |\n"
          f"| 色(R, G, B の真ん中) | {col(front, base)} | {col(fill, base)} | {col(fill, img)} |")
    QL = c["quality"]
    T = [("筋がある: 明るさの細かい変化(正面で見えている髪の何倍)", f"{s_1 / max(1e-6, s_f):.2f}", f"{QL['strand']} 以上", s_1 >= QL["strand"] * s_f),
         ("筋がある: 暗い細い線の割合(正面で見えている髪の何倍)", f"{l_1 / max(1e-6, l_f):.2f}", f"{QL['lines']} 以上", l_1 >= QL["lines"] * l_f),
         ("のっぺりの升の割合", f"{f1:.3f}", f"{QL['flat']} 以下", f1 <= QL["flat"]),
         ("境目の差(明るさ。縁の内側 3px と外側 3px)", f"{Q['edge']:.1f}", f"{QL['edge']} 以下", Q["edge"] <= QL["edge"]),
         ("境目をまたいだ色の差(RGB の距離。升ごとの平均 / 最大)", f"{Q['cmean']:.1f} / {Q['cmax']:.1f}", f"平均が、見えている髪どうしの隣の差 {Q['nmean']:.1f} の {QL['color']} 倍以下", Q["cmean"] <= Q["nmean"] * QL["color"]),
         ("線のつながり: 境目の外の線のうち内側に続かない数 / 全部", f"{Q['lines'][0]} / {Q['lines'][1]}", f"元の絵({Q['lines0'][0]} / {Q['lines0'][1]})の割合以下", Q["lines"][0] * max(1, Q["lines0"][1]) <= Q["lines0"][0] * max(1, Q["lines"][1])),
         ("正面で見えている画素の変化", f"{cf}" + (f"(正面で見える {int(front.sum())} 画素の {cf / max(1, int(front.sum())) * 100:.1f}%・明るさの差の平均 {float(np.abs(LUM(img) - LUM(base))[front & (changed > 0)].mean()) if cf else 0:.1f})" if c.get("shadow") else ""), "0" if not c.get("shadow") else f"正面で見える画素の {QL.get('frontShare', 0.08) * 100:.0f}% 以下(首の横の影だけ)", cf == 0 if not c.get("shadow") else cf <= QL.get("frontShare", 0.08) * front.sum()),
         ("範囲の外の画素の変化", f"{out_changed}", "0", out_changed == 0),
         ("今の絵 = 元の絵 + 描いてもらった髪(作り直した物と同じ)", f"差の最大 {np.abs(img - np.round(want)).max():.0f}", "0", np.abs(img - np.round(want)).max() == 0)]
    print("\n| 検査 | 今の絵 | 決まり | 判定 |\n|---|---|---|---|")
    for n, v, r, ok in T: print(f"| {n} | {v} | {r} | {'OK' if ok else '外れ'} |")
    if args.mask:
        v = np.zeros(op.shape + (3,), np.uint8); v[op] = (70, 70, 70); v[any_ & ~front] = (120, 90, 60); v[front] = (60, 150, 90)
        v[..., 0] = np.maximum(v[..., 0], (w * 255).astype(np.uint8)); v[w > 0.2, 1] //= 2
        Image.fromarray(np.hstack([v, base[..., :3].astype(np.uint8), img[..., :3].astype(np.uint8)])).save(args.mask); print("書いた:", args.mask, "(左 = 範囲: 緑 正面で見える・茶 首を振ると見えてくる・赤 埋めた重み、中 = 元の絵、右 = 今の絵)")
    sys.exit(0 if all(t[3] for t in T) else 1)


if __name__ == "__main__":
    asyncio.run(main())
