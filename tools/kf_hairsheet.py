#!/usr/bin/env python3
"""髪のパーツ分解の絵(1 枚に部品が並んだ絵。背景は透明)から、髪の部品を切り出して、キャラの頭に組み立てる道具(F50)。
じゅん(全身のあいの絵と、髪パーツ分解 6 層 = 後ろ髪・左前ロング・右前ロング・前髪・編み込み・リボン の絵を送って)「ちょっと大きさとか違うかもしれんけど違和感ないように作ってみて」。

考え方:
  部品は、絵の透明度のまま切り出す(色で切り抜かない)。絵のまわりの薄い光(透明度 128 より下)は落とす。
  パーツの絵は部品ごとに大きさが違う(同じ倍率では頭に合わない)。完成の見本(全身の絵)を、両目の位置でキャラの顔に重ね、部品ごとに 倍率と位置 を決めて組む(place.json)。
  先に止まった絵で組んで、じゅんに見せる(部品が先)。リグに載せるのはその後。

  cut:   sheet.png から部品を切り出す(part_<名前>.png)。切り出す範囲は sheet.json の boxes(exclude = 部品でない物の範囲。凡例の板など。mirrorFill = その板に隠れて描かれていない所を、反対側を裏返して埋める範囲)
  ref:   完成の見本 full.png を、両目の位置でキャラの顔に重ねた絵 ref_on_<キャラ>.png を作る(見本の両目は青い所から拾う)
  fit --out 絵.png: place.json の 倍率・位置 で、髪を消したキャラに部品を重ねた絵を作る(左 = 見本 / 右 = 組んだ絵)。--grid で目盛り
  measure [--out 絵.png]: 見本の見えている髪と、組んだ髪を数字で比べる(重なり・てっぺん・高さごとの左右の端)。置き方を見本に寄せる時の物差し
  add:   place.json の置き方で、部品を層としてキャラ(AI_RIG_MODEL。元のキャラを写した新しいフォルダ)に入れる: layers・model.json・cubism.json・keyforms.src.json・rig.json(層の設定・揺れのばね)。
         place.json の rig = { 部品: { layer 層の名前(今ある層ならその絵を差し替える), deformer・body = 親のデフォーマ, cfg = rig.json の層の設定, before = 新しい層を入れる場所(この層のすぐ下) } }、
         hide = 見えなくする層(要らなくなった髪の層)、springs = 足す揺れのばね

置き場: source/hair_sheet/<名前>/(sheet.png・full.png・sheet.json・place.json)。
使い方(ai_rig の中で。fit は Chrome 9477 と serve.py 8791 が要る):
  uv run -q --with websockets --with pillow --with numpy --with scipy python tools/kf_hairsheet.py cut|ref|fit|measure|add <名前> [--out 絵.png] [--grid]
"""
import argparse, json, sys
from pathlib import Path
import kf_model

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage as ndi

sys.path.insert(0, str(Path(__file__).parent))
from kf_exprparts import _cfg, _dump, HAIR_ROLES

ROOT = Path(__file__).resolve().parents[1]
MODEL = kf_model.DIR
A_LO, A_HI = 128, 245      # 絵の透明度: これより下は落とす(まわりの薄い光)・これより上は不透明
A_CORE = 205               # これより上を「髪」と見る(細い毛の芯は 216 前後・太い束は 240 より上。まわりの薄い光は 50〜115、重なっても 200 に届かない)
SIZE = 960


def _dir(args):
    return ROOT / "source" / "hair_sheet" / args.name


def cut(args):
    D = _dir(args); C = json.loads((D / "sheet.json").read_text()); a = np.asarray(Image.open(D / "sheet.png").convert("RGBA")).astype(np.float32)
    A = np.clip((a[..., 3] - A_LO) / (A_HI - A_LO), 0, 1); out = {}
    # 絵のまわりの薄い光は、毛の束の近くや すき間で重なって透明度が上がる(暗い服の上で灰色のもやになる)。不透明な所(透明度 A_CORE より上)から 1px より遠い半透明は落とす(縁のなめらかさだけ残す)
    A *= ndi.binary_dilation(a[..., 3] >= A_CORE, iterations=1)
    for x0, y0, x1, y1 in C.get("exclude", []): A[y0:y1, x0:x1] = 0      # 部品でない物(凡例の板・文字)
    for k, (x0, y0, x1, y1) in C["boxes"].items():
        inb = np.zeros(A.shape, bool); inb[y0:y1, x0:x1] = True
        lab, n = ndi.label(ndi.binary_dilation((A > 0.1) & inb, iterations=2)); area = ndi.sum((A > 0.1) & inb, lab, range(1, n + 1)); objs = ndi.find_objects(lab)
        main = int(np.argmax(area)) + 1; sy, sx = objs[main - 1]      # いちばん大きいかたまり + その箱の中の離れた毛
        keep = [main] + [i + 1 for i, o in enumerate(objs) if i + 1 != main and area[i] < 3000 and o[0].start >= sy.start - 6 and o[0].stop <= sy.stop + 6 and o[1].start >= sx.start - 6 and o[1].stop <= sx.stop + 6]
        m = np.isin(lab, keep) & inb; P = np.dstack([a[..., :3], A * m * 255])
        for fx0, fy0, fx1, fy1 in C.get("mirrorFill", {}).get(k, []):
            # 絵の中で別の物(凡例の板)に隠れて描かれていない所がある部品: その側の半分を、反対側の裏返しにする(髪の真ん中 = てっぺん 40 行の真ん中。範囲の x0・y0・y1 だけ使う)
            top = np.nonzero(m.any(1))[0].min(); xs0 = np.nonzero(m[top:top + 40].any(0))[0]; cx = (xs0.min() + xs0.max()) / 2
            fx1 = int(cx) - 8      # 継ぎ目は髪の真ん中(体・顔・前髪の裏に隠れる)。途中で継ぐと、毛の流れが合わず縦の筋になる
            xs_ = np.arange(fx0, fx1 + 8); src = np.clip(np.round(2 * cx - xs_).astype(int), 0, P.shape[1] - 1); w = np.clip((fx1 + 8 - xs_) / 8, 0, 1)[None, :, None]
            P[fy0:fy1, fx0:fx1 + 8] = P[fy0:fy1, src] * w + P[fy0:fy1, fx0:fx1 + 8] * (1 - w)
        ys, xs = np.nonzero(P[..., 3] > 5); b = (int(xs.min()) - 2, int(ys.min()) - 2, int(xs.max()) + 3, int(ys.max()) + 3)
        Image.fromarray(P[b[1]:b[3], b[0]:b[2]].astype(np.uint8), "RGBA").save(D / f"part_{k}.png"); out[k] = b
        print(f"{k}: 絵の中の箱 {b}・大きさ {b[2] - b[0]} × {b[3] - b[1]}・離れた毛 {len(keep) - 1} 本")
    (D / "parts.json").write_text(json.dumps(out)); return 0


def _eyes(rgb, box):
    """青い黒目の真ん中 2 つ(画面の左から)。box = 探す範囲 [x0, y0, x1, y1]"""
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]; m = (b - r > 60) & (b > 150); k = np.zeros(m.shape, bool); k[box[1]:box[3], box[0]:box[2]] = True; m &= k
    lab, n = ndi.label(ndi.binary_closing(m, np.ones((5, 5)))); sz = ndi.sum(m, lab, range(1, n + 1)); idx = np.argsort(sz)[::-1][:2]
    return sorted([(x, y) for y, x in (ndi.center_of_mass(lab == i + 1) for i in idx)])


def _ref_tf(args):
    """見本の絵 → キャラの座標(倍率 s・ずれ ox, oy): 両目の真ん中と、両目の間の長さを合わせる"""
    D = _dir(args); C = json.loads((D / "sheet.json").read_text()); rig = json.loads((MODEL / "rig.json").read_text())
    e = _eyes(np.asarray(Image.open(D / "full.png").convert("RGB")).astype(float), C["fullEyes"]); c = rig["irisFx"]["centers"]
    s = (c[1][0] - c[0][0]) / (e[1][0] - e[0][0]); return s, (c[0][0] + c[1][0]) / 2 - s * (e[0][0] + e[1][0]) / 2, (c[0][1] + c[1][1]) / 2 - s * (e[0][1] + e[1][1]) / 2, e


def ref(args):
    D = _dir(args); s, ox, oy, e = _ref_tf(args)
    Image.open(D / "full.png").convert("RGB").transform((SIZE, SIZE), Image.AFFINE, (1 / s, 0, -ox / s, 0, 1 / s, -oy / s), Image.BICUBIC).save(D / f"ref_on_{kf_model.NAME}.png")
    print(f"見本の両目 {[(round(x, 1), round(y, 1)) for x, y in e]} → 倍率 {s:.3f}・ずれ ({ox:.1f}, {oy:.1f})。書いた: {D}/ref_on_{kf_model.NAME}.png"); return 0


def _nohair():
    """髪を消したキャラ(透明の地。止まった正面)"""
    import kf_cdp
    from kf_cdp import Page
    hide = "for(const L of p.layers)if(" + "||".join(f"L.cfg.role==='{r}'" for r in HAIR_ROLES) + ")L.meta.opacity=0;"

    async def shot():
        async with Page() as pg:
            await pg.puppet("hs"); await pg.pose("hs", {}, pre=hide); return (await pg.shot("hs", bg=(0, 0, 0, 0))).convert("RGBA")
    return kf_cdp.run(shot())


def anchor(im, how):
    """部品の絵の中の、置く時の基準の点(絵の px): top = てっぺんの 12 行の横の真ん中・いちばん上 / center = 絵の箱の真ん中"""
    a = np.asarray(im.getchannel("A")) > 128
    if how == "center": return im.width / 2, im.height / 2
    ys = np.nonzero(a.any(1))[0]; xs = np.nonzero(a[ys.min():ys.min() + 12].any(0))[0]; return (xs.min() + xs.max() + 1) / 2, float(ys.min())


def placed(D, k, p):
    """部品 k を 倍率 s にした絵と、キャラの上の左上の位置(基準の点 anchor を x, y に置く)。rot = 基準の点のまわりに回す角度(度。時計回り)、taper = 横の幅の倍率 [上, 下] か [[高さの割合, 倍率], …]、
    sy = 縦だけ余分に伸ばす倍率、calm = 巻き(うねり)を弱める割合 0〜1(calmLen = 「なだらか」と見る長さ px)"""
    im = Image.open(D / f"part_{k}.png"); ax, ay = anchor(im, p.get("anchor", "top")); s = p["s"]
    if p.get("calm"):      # 巻き(うねり)を弱める: 行ごとの毛の束の真ん中の、左右のぶれ(なだらかな線からのずれ)を calm の割合だけ戻す。毛の線の細かさはそのまま
        a = np.asarray(im).astype(np.float32); al = a[..., 3]; rows = np.nonzero(al.sum(1) > 0)[0]; X = np.arange(im.width, dtype=np.float32)
        c = np.interp(np.arange(im.height), rows, (al[rows] * X).sum(1) / al[rows].sum(1)); c = ndi.gaussian_filter1d(c, 4, mode="nearest")
        d = p["calm"] * (c - ndi.gaussian_filter1d(c, p.get("calmLen", 90), mode="nearest")); d -= d[int(np.clip(ay, 0, im.height - 1))]      # 基準の点の行は動かさない
        pad = int(np.abs(d).max()) + 2; a[..., :3] *= al[..., None] / 255; Y, XX = np.mgrid[0:im.height, 0:im.width + 2 * pad].astype(np.float32)
        o = np.dstack([ndi.map_coordinates(a[..., ch], [Y, XX - pad + d[:, None]], order=1, mode="constant") for ch in range(4)]); o[..., :3] /= np.maximum(o[..., 3:], 1e-3) / 255
        im = Image.fromarray(np.clip(o, 0, 255).astype(np.uint8), "RGBA"); ax += pad
    if p.get("rot"):
        pad = max(im.size); big = Image.new("RGBA", (im.width + 2 * pad, im.height + 2 * pad), (0, 0, 0, 0)); big.paste(im, (pad, pad))
        im = big.rotate(-p["rot"], Image.BICUBIC, center=(pad + ax, pad + ay)); ax += pad; ay += pad
    sy = s * p.get("sy", 1)      # sy = 縦だけ余分に伸ばす倍率(縦に伸ばすと、巻きがゆるく見える)
    im = im.resize((round(im.width * s), round(im.height * sy)), Image.LANCZOS); ax *= s; ay *= sy
    if p.get("taper"):      # 横の幅を、上と下で変える(上 × taper[0] → 下 × taper[1]。基準の点の x を中心に)。頭の高さだけ細く・毛先は広く、のような合わせ方
        T = p["taper"]; T = [[0, T[0]], [1, T[1]]] if not isinstance(T[0], list) else T      # [上, 下] か、[[高さの割合 0〜1, 倍率], …](間は線でつなぐ)
        m = max([t[1] for t in T] + [1]); w = int(im.width * m) + 4; a = np.asarray(im).astype(np.float32); a[..., :3] *= a[..., 3:] / 255      # 濃さを掛けた色で混ぜる
        Y, X = np.mgrid[0:im.height, 0:w].astype(np.float32); f = np.interp(Y / max(im.height - 1, 1), [t[0] for t in T], [t[1] for t in T]).astype(np.float32); cx2 = ax * m + 2; xs = ax + (X - cx2) / f
        o = np.dstack([ndi.map_coordinates(a[..., c], [Y, xs], order=1, mode="constant") for c in range(4)]); o[..., :3] /= np.maximum(o[..., 3:], 1e-3) / 255
        im = Image.fromarray(np.clip(o, 0, 255).astype(np.uint8), "RGBA"); ax = cx2
    return im, (round(p["x"] - ax), round(p["y"] - ay))


def compose(D, place, body):
    """place = { 部品: { s 倍率, anchor 基準の点, x, y その点を置く位置(キャラの px), rot 回す角度, under 体より下か } }。重ねる順は place の order"""
    o = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0)); done_body = False
    for k in place["order"]:
        p = place["parts"][k]
        if not p.get("under") and not done_body: o.alpha_composite(body); done_body = True
        im, (x, y) = placed(D, k, p)
        t = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0)); t.paste(im, (x, y)); o.alpha_composite(t)
    if not done_body: o.alpha_composite(body)
    return o


def fit(args):
    D = _dir(args); place = json.loads((D / "place.json").read_text()); cache = D / f"_nohair_{kf_model.NAME}.png"
    if not cache.exists(): _nohair().save(cache)
    o = compose(D, place, Image.open(cache)); w = Image.new("RGB", (SIZE, SIZE), "white"); w.paste(o, (0, 0), o); o.save(D / f"fit_{kf_model.NAME}.png")
    rf = Image.open(D / f"ref_on_{kf_model.NAME}.png").convert("RGB"); out = Image.new("RGB", (SIZE * 2, SIZE)); out.paste(rf, (0, 0)); out.paste(w, (SIZE, 0))
    if args.grid:
        d = ImageDraw.Draw(out)
        for k in range(2):
            for v in range(0, SIZE, 100):
                d.line([(k * SIZE + v, 0), (k * SIZE + v, SIZE)], fill=(255, 0, 0)); d.line([(k * SIZE, v), (k * SIZE + SIZE, v)], fill=(255, 0, 0)); d.text((k * SIZE + v + 2, 2), str(v), fill=(255, 0, 0)); d.text((k * SIZE + 2, v + 2), str(v), fill=(255, 0, 0))
    out.save(args.out); print(f"書いた: {args.out}(左 = 見本を顔に重ねた絵 / 右 = 部品を組んだ絵)"); return 0


def add(args):
    import re
    D = _dir(args); place = json.loads((D / "place.json").read_text()); model, rig = _cfg(); R = place["rig"]; lay = model["layers"]; M = 80      # M = キャンバスの外に残す余白(体が動いた時に、切れ目が見えないように)
    for k in place["order"]:
        im, (x, y) = placed(D, k, place["parts"][k]); c = R[k]; name = c["layer"]
        x0, y0, x1, y1 = max(x, -M), max(y, -M), min(x + im.width, SIZE + M), min(y + im.height, SIZE + M); im = im.crop((x0 - x, y0 - y, x1 - x, y1 - y))
        a = np.asarray(im.getchannel("A")) > 8; ys, xs = np.nonzero(a); bx = (max(xs.min() - 1, 0), max(ys.min() - 1, 0), min(xs.max() + 2, im.width), min(ys.max() + 2, im.height)); im = im.crop(bx); x0 += bx[0]; y0 += bx[1]
        old = next((l for l in lay if l["name"] == name), None); file = old["file"] if old else f"layers/{name.replace(' ', '_')}.png"; im.save(MODEL / file)
        ent = {"name": name, "file": file, "x": int(x0), "y": int(y0), "w": im.width, "h": im.height, "visible": True, "opacity": 1.0}
        if old: lay[lay.index(old)] = ent
        else: lay.insert(next(i for i, l in enumerate(lay) if l["name"] == c["before"]), ent)
        part = {"deformer": c["deformer"], **({"body": True} if c.get("body") else {})}
        for f, ind in (("keyforms.src.json", 1), ("cubism.json", None)):      # 親のデフォーマ(字のまま足す・直す。書き直すと手で整えた並びが変わる)
            pth = MODEL / f; t = pth.read_text(); txt = json.dumps(part, ensure_ascii=False) if ind is None else json.dumps(part, ensure_ascii=False, indent=1).replace("\n", "\n  ")
            if f'"{name}":' not in t:
                m = re.search(r'(\n?[ \t]*)"front hair":( ?)(\{[^{}]*\})', t); t = t[:m.end()] + f',{m.group(1)}"{name}":{m.group(2)}' + (json.dumps(part, ensure_ascii=False, separators=(",", ":")) if ind is None else txt) + t[m.end():]; pth.write_text(t)
        rig["layers"][name] = c["cfg"]; print(f"{name}: 箱 ({x0}, {y0}, {im.width}, {im.height})・親 {c['deformer']}{'(体について行く)' if c.get('body') else ''}・{'差し替え' if old else '新しい層'}")
    for n in place.get("hide", []):
        for l in lay:
            if l["name"] == n: l["visible"] = False
    rig["springs"].update(place.get("springs", {}))
    rig["_hairSheetDoc"] = (f"髪は、じゅんの髪パーツ分解の絵から作った(F50。tools/kf_hairsheet.py add。source/hair_sheet/{args.name}/)。部品ごとの 倍率・位置 は place.json。"
                            "front long-l / -r = 前に垂れる左右の束(後ろ髪と同じデフォーマ・体について行く)、braid = 編み込み、ribbon = リボン(前髪と同じデフォーマ)。hair top(頭頂の髪)は、前髪の部品が頭頂まであるので見えなくしてある")
    txt = (MODEL / "model.json").read_text(); _dump(MODEL / "model.json", model, 1 if txt.startswith("{\n \"") else 2); _dump(MODEL / "rig.json", rig, 1)
    print(f"書いた: models/{kf_model.NAME}/(層 {len(place['order'])} 枚・model.json・cubism.json・keyforms.src.json・rig.json)"); return 0


def ref_hair(D):
    """見本(顔に重ねた絵)の、見えている髪の範囲。見本のまわりの光は髪とほぼ同じ色なので、色だけでは拾えない: 光はなめらか(線が無い)・髪は毛の線がある、で分ける。
    線のある所をつないで人の形を作り、その中の金髪の色を髪とする"""
    a = np.asarray(Image.open(D / f"ref_on_{kf_model.NAME}.png").convert("RGB")).astype(np.float32); lum = a @ np.array([0.299, 0.587, 0.114], np.float32)
    g = np.hypot(ndi.sobel(lum, 0), ndi.sobel(lum, 1)); fig = ndi.binary_fill_holes(ndi.binary_closing(g > 60, iterations=6)); fig = ndi.binary_opening(fig, iterations=3)
    r, gg, b = a[..., 0], a[..., 1], a[..., 2]; blond = (r > 200) & (gg > 140) & (b < 215) & (r - b > 40) & (gg - b > 15)
    skin = (r > 235) & (gg > 205) & (b > 180)      # 肌(明るく、青みが残る)は髪でない
    return ndi.binary_opening(fig & blond & ~skin, iterations=1)


def my_hair(D, place, body):
    """組んだ絵の、見えている髪の範囲(体より下の部品は、体に隠れた所を除く)"""
    vis = np.zeros((SIZE, SIZE), bool); ba = np.asarray(body.getchannel("A")) > 128
    for k in place["order"]:
        im, (x, y) = placed(D, k, place["parts"][k]); t = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0)); t.paste(im, (x, y)); m = np.asarray(t.getchannel("A")) > 128
        vis |= (m & ~ba) if place["parts"][k].get("under") else m
    return vis


def measure(args):
    """見本の髪と、組んだ髪を比べる: 重なり(IoU)・てっぺんの高さ・高さごとの左右の端。--out で、重ねた絵(赤 = 見本だけ・青 = 組んだ髪だけ・白 = 両方)"""
    D = _dir(args); place = json.loads((D / "place.json").read_text()); cache = D / f"_nohair_{kf_model.NAME}.png"
    if not cache.exists(): _nohair().save(cache)
    R = ref_hair(D); M = my_hair(D, place, Image.open(cache)); iou = (R & M).sum() / max((R | M).sum(), 1)
    top = lambda m: int(np.nonzero(m[:, 440:525].any(1))[0].min()); print(f"重なり(IoU){iou:.3f}・てっぺん 見本 y {top(R)} / 組んだ髪 y {top(M)}・見本だけ {int((R & ~M).sum())} px² / 組んだ髪だけ {int((M & ~R).sum())} px²")
    print("| y | 見本 左 | 組んだ 左 | 差 | 見本 右 | 組んだ 右 | 差 |\n|---|---|---|---|---|---|---|")
    for y in range(100, SIZE, 100):
        e = np.nonzero(R[y])[0]; a = np.nonzero(M[y])[0]
        if len(e) and len(a): print(f"| {y} | {e.min()} | {a.min()} | {a.min() - e.min():+d} | {e.max()} | {a.max()} | {a.max() - e.max():+d} |")
    if args.out:
        o = np.zeros((SIZE, SIZE, 3), np.uint8); o[R & M] = 255; o[R & ~M] = (230, 40, 40); o[M & ~R] = (40, 90, 230); Image.fromarray(o).save(args.out); print(f"書いた: {args.out}")
    return 0


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("cmd", choices=["cut", "ref", "fit", "add", "measure"]); ap.add_argument("name"); ap.add_argument("--out"); ap.add_argument("--grid", action="store_true")
    args = ap.parse_args(); return {"cut": cut, "ref": ref, "fit": fit, "add": add, "measure": measure}[args.cmd](args)


if __name__ == "__main__":
    sys.exit(main())
