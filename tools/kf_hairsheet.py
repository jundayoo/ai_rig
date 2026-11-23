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
  gen [--parts 部品…]: 部品を作り直す(じゅん「パーツ作り直してもいいよ」): 見本(顔に重ねた絵)を下敷きに、髪の層を 1 つずつ画像生成(Codex の無料の image_gen)で作る。
         見本と同じ位置・大きさで、隠れた所も描いてもらう(色で切り抜かない)。数分 / 1 部品
  autoplace: 作り直した部品を切り出し、見本に重なる 倍率と位置 を探して place.json に書く(sheet.json の identity に挙げた部品は、探さずに生成の絵の場所のまま。頭まわり = 線の形の一致・後ろ髪と前に垂れる束 = 見本の髪のある所との重なり。--with opencv-python-headless も付ける)
  measure [--out 絵.png]: 見本の見えている髪と、組んだ髪を数字で比べる(重なり・てっぺん・高さごとの左右の端)。置き方を見本に寄せる時の物差し
  add:   place.json の置き方で、部品を層としてキャラ(AI_RIG_MODEL。元のキャラを写した新しいフォルダ)に入れる: layers・model.json・cubism.json・keyforms.src.json・rig.json(層の設定・揺れのばね)。
         place.json の rig = { 部品: { layer 層の名前(今ある層ならその絵を差し替える), deformer・body = 親のデフォーマ, cfg = rig.json の層の設定, before = 新しい層を入れる場所(この層のすぐ下) } }、
         hide = 見えなくする層(要らなくなった髪の層)、springs = 足す揺れのばね

置き場: source/hair_sheet/<名前>/(sheet.png・full.png・sheet.json・place.json)。
使い方(ai_rig の中で。fit は Chrome 9477 と serve.py 8791 が要る):
  uv run -q --with websockets --with pillow --with numpy --with scipy python tools/kf_hairsheet.py cut|ref|fit|gen|autoplace|measure|add <名前> [--out 絵.png] [--grid] [--parts 部品…]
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
    """部品の絵の中の、置く時の基準の点(絵の px): top = てっぺんの 12 行の横の真ん中・いちばん上 / center = 絵の箱の真ん中 / origin = 絵の左上"""
    if how == "origin": return 0.0, 0.0
    a = np.asarray(im.getchannel("A")) > 128
    if how == "center": return im.width / 2, im.height / 2
    ys = np.nonzero(a.any(1))[0]; xs = np.nonzero(a[ys.min():ys.min() + 12].any(0))[0]; return (xs.min() + xs.max() + 1) / 2, float(ys.min())


def placed(D, k, p):
    """部品 k を 倍率 s にした絵と、キャラの上の左上の位置(基準の点 anchor を x, y に置く)。rot = 基準の点のまわりに回す角度(度。時計回り)、taper = 横の幅の倍率 [上, 下] か [[高さの割合, 倍率], …]、
    sy = 縦だけ余分に伸ばす倍率、calm = 巻き(うねり)を弱める割合 0〜1(calmLen = 「なだらか」と見る長さ px)、topFade = 上の端を消す [透明まで, 不透明から](キャラの y)"""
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
    x, y = round(p["x"] - ax), round(p["y"] - ay)
    if p.get("topFade"):      # 上の端を消す(キャラの y で [ここまで透明, ここから不透明])。前に垂れる束の、横髪の裏に隠れるはずの根元が、頭の外へ飛び出す時
        y0, y1 = p["topFade"]; a = np.asarray(im).copy(); k = np.clip((y + np.arange(im.height) - y0) / max(y1 - y0, 1), 0, 1); a[..., 3] = (a[..., 3] * k[:, None]).astype(np.uint8); im = Image.fromarray(a, "RGBA")
    return im, (x, y)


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


def _src_set(path, section, name, obj):
    """keyforms.src.json の section(deformers / parts)の name を obj にする。字のまま足す・入れ替える(読んで書き直すと、手で整えた並びが全部変わる)"""
    import re
    t = path.read_text(); a = t.index(f'\n "{section}": {{'); m = re.compile(r'\n "[^"]+": ').search(t, a + 5); b = m.start() if m else len(t); sec = t[a:b]
    body = json.dumps(obj, ensure_ascii=False, indent=1).replace("\n", "\n  "); k = sec.find(f'\n  "{name}": ')
    if k >= 0:
        e = re.compile(r'\n  [}\]],?(?=\n)|(?<=[^{\[]),?(?=\n  "|\n })').search(sec, k + 4)      # その項目の終わり(同じ深さの閉じかっこ)
        e2 = sec.index("\n  }", k + 4) + 4; tail = "," if sec[e2:e2 + 1] == "," else ""
        sec = sec[:k] + f'\n  "{name}": ' + body + tail + sec[e2 + len(tail):]
    else:
        h = sec.index("{") + 1; sec = sec[:h] + f'\n  "{name}": ' + body + "," + sec[h:]
    path.write_text(t[:a] + sec + t[b:]); json.loads(path.read_text())      # 読めるか確かめる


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
    # 足すデフォーマ(place.json の deformers。飾りなど、親の箱からはみ出す部品に、自分のデフォーマを持たせる): cubism.json と keyforms.src.json の両方に書く
    for dn, dd in place.get("deformers", {}).items():
        cj = MODEL / "cubism.json"; c = json.loads(cj.read_text()); c["deformers"][dn] = {k: v for k, v in dd.items() if not k.startswith("_")}
        import kf_tool; cj.write_text(kf_tool._dump_out(c))
        _src_set(MODEL / "keyforms.src.json", "deformers", dn, dd); print(f"デフォーマ {dn}: {dd['type']}・親 {dd.get('parent')}")
    for k in place["order"]:      # 部品の親を、今の place.json のとおりに(前に入れた時と変わっていたら直す)
        c = R[k]; part = {"deformer": c["deformer"], **({"body": True} if c.get("body") else {})}
        cj = MODEL / "cubism.json"; cc = json.loads(cj.read_text())
        if cc["parts"].get(c["layer"]) != part:
            import kf_tool; cc["parts"][c["layer"]] = part; cj.write_text(kf_tool._dump_out(cc)); _src_set(MODEL / "keyforms.src.json", "parts", c["layer"], part)
    for n in place.get("hide", []):
        for l in lay:
            if l["name"] == n: l["visible"] = False
    rig["springs"].update(place.get("springs", {})); rig["roles"].update(place.get("roles", {}))
    if place.get("fluff"): rig["fluff"] = place["fluff"]; rig["_fluffDoc"] = place.get("_fluffDoc", "")
    rig["_hairSheetDoc"] = (f"髪は、じゅんの髪パーツ分解の絵から作った(F50。tools/kf_hairsheet.py add。source/hair_sheet/{args.name}/)。部品ごとの 倍率・位置 は place.json。"
                            "front long-l / -r = 前に垂れる左右の束(後ろ髪と同じデフォーマ・体について行く)、braid = 編み込み、ribbon = リボン(前髪と同じデフォーマ)。hair top(頭頂の髪)は、前髪の部品が頭頂まであるので見えなくしてある")
    txt = (MODEL / "model.json").read_text(); _dump(MODEL / "model.json", model, 1 if txt.startswith("{\n \"") else 2); _dump(MODEL / "rig.json", rig, 1)
    print(f"書いた: models/{kf_model.NAME}/(層 {len(place['order'])} 枚・model.json・cubism.json・keyforms.src.json・rig.json)")
    # 入れた後に、デフォーマの親子の木を必ず出す(じゅん「デフォーマやるときは、まず親子デフォーマを確認してからやって」): 親・体の側の親(グルー)・親の箱からのはみ出しを見る
    print("\n--- デフォーマの親子(入れた後。親の箱からのはみ出し・グルーの親を見る)---"); import kf_tool; kf_tool.tree(); return 0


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


GEN = 1024
GEN_PROMPT = """Create ONE image using ONLY your built-in image_gen tool (image edit of the SECOND attached image).

HARD RULES (cost): Use ONLY the built-in image_gen tool. Do NOT call any external HTTP API. Do NOT use the OpenAI API key or ~/.openai_key. Do NOT write or run any python/node/curl script. Do NOT use gpt-image-2 or any API model.

FIRST ATTACHED IMAGE = a reference sheet showing how this girl's hairstyle is built from 6 separate layers: (1) back hair, (2) left front long lock, (3) right front long lock, (4) bangs, (5) braid, (6) ribbon. Use it ONLY to understand what each layer is. Do not copy its shapes or sizes.

SECOND ATTACHED IMAGE = the picture to process (1024x1024): the same girl, front view, from the head to the waist.

TASK: produce one "exploded" rig layer for a Live2D-style puppet. Output: a 1024x1024 PNG with a TRANSPARENT background that contains ONLY this one layer:
{what}

RULES:
- EXACTLY the same pixel position, size and shape as in the SECOND image: if the output is laid over the second image, every visible strand of this layer must coincide with the picture. This is a tracing/segmentation job, not a redesign. Do not move, resize, straighten or restyle anything.
- Draw the layer COMPLETE: also the parts of it that are hidden in the picture behind {behind}. Continue the hair naturally there, in the same style.
- Same colors, shading, highlights and thin brown line art as the second image. Crisp, clean anime edges.
- Everything else (face, skin, body, clothes, the other hair layers, the warm background glow, the dark background) must be fully transparent.
No text, no labels, no borders, no watermark.

When finished, print done.
"""
GEN_PARTS = {
    "back": ("the BACK HAIR: the large mass of long wavy hair that hangs BEHIND the head, the shoulders and the body, from the top of the head down to the bottom edge of the picture, including its loose wavy strands at both sides",
             "the face, the neck, the body and clothes, the bangs, the two front long locks, the braid and the ribbon (paint the back hair as one continuous mass behind all of them, including behind the head)"),
    "frontL": ("the LEFT FRONT LONG LOCK: the long wavy lock on the viewer's LEFT side that comes down from the side of the head and hangs IN FRONT of the shoulder, arm and chest, down to the bottom edge of the picture",
               "the bangs and side hair at its top (continue the lock up to where it starts at the side of the head)."
               " IMPORTANT (root of the lock, F63): the lock must NOT fade out, thin out or become semi-transparent at its top. Paint it as SOLID, fully opaque hair with the same width all the way UP to the top of the head near the hair parting (far above the eyes, inside the area hidden by the bangs), ending there with a clean flat cut. The hidden upper part is a plain smooth band of hair in the same color and shading - no loose tips, no wisps, no soft glow, no gradient to transparent anywhere"),
    "frontR": ("the RIGHT FRONT LONG LOCK: the long wavy lock on the viewer's RIGHT side that comes down from the side of the head and hangs IN FRONT of the shoulder, arm and chest, down to the bottom edge of the picture",
               "the bangs, the braid and the ribbon at its top (continue the lock up to where it starts at the side of the head)."
               " IMPORTANT (root of the lock, F63): the lock must NOT fade out, thin out or become semi-transparent at its top. Paint it as SOLID, fully opaque hair with the same width all the way UP to the top of the head near the hair parting (far above the eyes, inside the area hidden by the bangs), ending there with a clean flat cut. The hidden upper part is a plain smooth band of hair in the same color and shading - no loose tips, no wisps, no soft glow, no gradient to transparent anywhere"),
    "bangs": ("the BANGS layer: the hair on top of the head from the parting, the fringe over the forehead, and the short side locks that frame the face on both sides (down to about the chin), as ONE layer",
              "the braid and the ribbon on the viewer's right (the hair under the braid is a normal smooth part of this layer)"),
    "braid": ("the BRAID: the single braid on the viewer's right side of the head, from where it starts near the top of the head down to its end at the ribbon",
              "the ribbon at its lower end (continue the braid a little under the ribbon knot)"),
    "ribbon": ("the RIBBON: the black bow with cyan stripes and its two hanging tails, on the viewer's right side of the head",
               "nothing (it is fully visible)"),
}


def gen(args):
    """見本(顔に重ねた絵)を下敷きに、髪の層を 1 つずつ画像生成で作る(じゅん「パーツ作り直してもいいよ」)。見本と同じ位置・大きさで、隠れた所も描いてもらう。
    under.png = 下敷き(見本を GEN px に)、example.png = 層の分け方の例(じゅんの髪パーツ分解の絵)。出す物 gen_<部品>.png"""
    import re, subprocess, time
    D = _dir(args); ext = Path.home() / ".claude/skills/codex-image/extract_codex_image.py"; bad = 0
    Image.open(D / f"ref_on_{kf_model.NAME}.png").convert("RGB").resize((GEN, GEN), Image.LANCZOS).save(D / "under.png")
    sh = Image.open(D / "sheet.png").convert("RGBA"); ex = Image.new("RGB", sh.size, (150, 156, 162)); ex.paste(sh, (0, 0), sh); ex.save(D / "example.png")
    for k in (args.parts or list(GEN_PARTS)):
        what, behind = GEN_PARTS[k]; (D / f"prompt_{k}.txt").write_text(GEN_PROMPT.format(what=what, behind=behind)); since = int(time.time()); log = D / f"codex_{k}.log"; tmp = D / f"_gen_{k}"; tmp.mkdir(exist_ok=True)
        with open(D / f"prompt_{k}.txt") as fin, open(log, "w") as fout:
            subprocess.run(["codex", "exec", "-s", "read-only", "--skip-git-repo-check", "-i", str(D / "example.png"), "-i", str(D / "under.png")], stdin=fin, stdout=fout, stderr=subprocess.STDOUT, cwd=D)
        paid = [l for l in log.read_text(errors="replace").splitlines() if re.search(r"api\.openai\.com|openai_key|curl", l) and "HARD RULES" not in l]
        subprocess.run([sys.executable, str(ext), str(tmp), "--since", str(since)], capture_output=True); got = sorted(tmp.glob("codex_img_*.png"))
        if paid or not got: bad += 1; print(f"{k}: 外れ(有料の道の疑い {len(paid)} 行・回収 {len(got)} 枚)。{log.name} を見る", flush=True); continue
        got[0].replace(D / f"gen_{k}.png"); log.unlink()
        for f in tmp.iterdir(): f.unlink()
        tmp.rmdir(); print(f"{k}: gen_{k}.png({Image.open(D / f'gen_{k}.png').size}・{Image.open(D / f'gen_{k}.png').mode})", flush=True)
    return 1 if bad else 0


def _fig(D):
    """見本(顔に重ねた絵)の人の形(線のある所をつないだ物)"""
    a = np.asarray(Image.open(D / f"ref_on_{kf_model.NAME}.png").convert("RGB")).astype(np.float32); lum = a @ np.array([0.299, 0.587, 0.114], np.float32)
    g = np.hypot(ndi.sobel(lum, 0), ndi.sobel(lum, 1)); return ndi.binary_opening(ndi.binary_fill_holes(ndi.binary_closing(g > 60, iterations=6)), iterations=3)


def autoplace(args):
    """作り直した部品(gen_<部品>.png)を切り出して(part_<部品>.png)、見本に重なる 倍率と位置 を探し、place.json に書く。生成は、部品を自分の大きさ・場所に描くので、置き場所は探す:
    頭まわり(前髪・編み込み・リボン)= 線の形の一致(下敷きの絵の中で、部品の線がいちばん重なる所)/ 後ろ髪・前に垂れる束 = 見本の髪のある所との重なり
    (後ろ髪 = 体の外で見えている髪の外の形 / 前に垂れる束 = 服の上に見えている髪)"""
    import cv2
    D = _dir(args); C = json.loads((D / "sheet.json").read_text()); K = SIZE / GEN; R = ref_hair(D); F = _fig(D); body = F & ~ndi.binary_dilation(R, iterations=2)
    Fd = ndi.binary_dilation(F, iterations=6)
    U = cv2.cvtColor(np.asarray(Image.open(D / "under.png").convert("RGB")), cv2.COLOR_RGB2GRAY).astype(np.float32)
    edges = lambda g: cv2.GaussianBlur(np.hypot(cv2.Sobel(g, cv2.CV_32F, 1, 0, ksize=3), cv2.Sobel(g, cv2.CV_32F, 0, 1, ksize=3)), (0, 0), 1.2); UE = edges(U)
    P = {}; note = {}; old = json.loads((D / "place.json").read_text()) if (D / "place.json").exists() else {}
    for k in GEN_PARTS:
        im = Image.open(D / f"gen_{k}.png").convert("RGBA").resize((GEN, GEN), Image.LANCZOS); a = np.asarray(im); ys, xs = np.nonzero(a[..., 3] > 128)
        c = im.crop((int(xs.min()) - 2, int(ys.min()) - 2, int(xs.max()) + 3, int(ys.max()) + 3)); c.save(D / f"part_{k}.png"); ca = np.asarray(c).astype(np.float32); m = (ca[..., 3] > 128)
        cutb = ys.max() >= GEN - 3      # 生成の絵の下の端で切れている部品(下へ続く髪)は、キャンバスの下の端より下まで届かせる
        if k in C.get("identity", []):      # 生成が、下敷きと同じ場所・大きさに描いた部品(下敷きに重ねて確かめた物): 探さずに、描かれた場所のまま置く
            P[k] = {"s": round(K, 4), "anchor": "origin", "x": round(float((xs.min() - 2) * K), 1), "y": round(float((ys.min() - 2) * K), 1), **({"under": True} if k == "back" else {}),
                    **({"sy": C.get("cutStretch", 1.06)} if cutb else {})}      # 下の端で切れている部品は、縦に少し伸ばして、切れ目をキャンバスの外へ
            note[k] = "生成の絵の場所のまま"
        elif k in C.get("bbox", {}):      # 色の箱で合わせる(リボン: 見本の中の、黒と水色の所の箱と、部品の箱を合わせる。高さで倍率)
            x0, y0, x1, y1 = C["bbox"][k]; ra = np.asarray(Image.open(D / f"ref_on_{kf_model.NAME}.png").convert("RGB")).astype(int); sub = ra[y0:y1, x0:x1]
            mk = (sub.max(2) < 90) | ((sub[..., 2] - sub[..., 0] > 80) & (sub[..., 1] > 120)); lab, n = ndi.label(ndi.binary_closing(mk, iterations=2)); mk = lab == int(np.argmax(ndi.sum(mk, lab, range(1, n + 1)))) + 1
            yy, xx = np.nonzero(mk); sc = (yy.max() + 1 - yy.min()) / (c.height - 4)
            P[k] = {"s": round(float(sc), 4), "anchor": "origin", "x": round(float(x0 + (xx.min() + xx.max() + 1) / 2 - c.width * sc / 2), 1), "y": round(float(y0 + yy.min() - 2 * sc), 1)}; note[k] = f"見本の箱 {int(xx.max() + 1 - xx.min())} × {int(yy.max() + 1 - yy.min())} px に合わせた"
        elif k in C["prior"]:      # 線の形の一致(下敷きの px で、左上の来てよい範囲と倍率の幅を sheet.json の prior に書く)
            px0, py0, px1, py1, s0, s1 = C["prior"][k]; g = cv2.cvtColor(ca[..., :3].astype(np.uint8), cv2.COLOR_RGB2GRAY).astype(np.float32); best = (-9,)
            for sc in np.arange(s0, s1 + 0.001, 0.01):
                w, h = int(c.width * sc), int(c.height * sc); gs = cv2.resize(g, (w, h), interpolation=cv2.INTER_AREA)
                ms = cv2.erode((cv2.resize(m.astype(np.float32), (w, h), interpolation=cv2.INTER_AREA) > 0.5).astype(np.uint8), np.ones((3, 3), np.uint8)).astype(np.float32)
                reg = cv2.copyMakeBorder(UE, 0, max(0, py1 + h - GEN) + 2, 0, max(0, px1 + w - GEN) + 2, cv2.BORDER_CONSTANT, value=0)[py0:py1 + h, px0:px1 + w]
                r = cv2.matchTemplate(reg, edges(gs), cv2.TM_CCOEFF_NORMED, mask=ms); r[~np.isfinite(r)] = -1; _, v, _, loc = cv2.minMaxLoc(r)
                if v > best[0]: best = (float(v), float(sc), loc[0] + px0, loc[1] + py0)
            P[k] = {"s": round(best[1] * K, 4), "anchor": "origin", "x": round(best[2] * K, 1), "y": round(best[3] * K, 1)}; note[k] = f"線の一致 {best[0]:.3f}"
        else:      # 見本の髪のある所との重なり(キャラの px。4 分の 1 の細かさで探してから、細かく)
            if k == "back": T = R & ~body; W = ~body      # 体の外で見えている髪
            else:
                bx = [np.nonzero(body[y])[0] for y in range(SIZE)]; inb = np.zeros((SIZE, SIZE), bool)      # 服の上に見えている髪(行ごとの、服の左右の端の間)
                for y in range(SIZE):
                    if len(bx[y]): inb[y, bx[y].min():bx[y].max()] = True
                half = np.zeros((SIZE, SIZE), bool); half[:, :SIZE // 2] = True
                T = R & inb & (half if k == "frontL" else ~half); T[:int(SIZE * 0.42)] = False; W = np.zeros((SIZE, SIZE), bool); W[int(SIZE * 0.42):] = True
            def score(sc, x, y, q):
                w, h = max(1, round(c.width * sc * K / q)), max(1, round(c.height * sc * K / q)); mm = np.asarray(c.getchannel("A").resize((w, h), Image.BILINEAR)) > 128
                t = np.zeros((SIZE // q, SIZE // q), bool); x0, y0 = round(x / q), round(y / q); xa, ya, xb, yb = max(x0, 0), max(y0, 0), min(x0 + w, SIZE // q), min(y0 + h, SIZE // q)
                if xb <= xa or yb <= ya: return 0
                if cutb and y + c.height * sc * K < SIZE + 16: return 0      # 下の切れ目がキャンバスの中に出る置き方は不可
                t[ya:yb, xa:xb] = mm[ya - y0:yb - y0, xa - x0:xb - x0]; Tq = T[::q, ::q]; Wq = W[::q, ::q]
                return (t & Tq & Wq).sum() / max(((t | Tq) & Wq).sum(), 1) - 2.0 * (t & ~Fd[::q, ::q]).sum() / max(t.sum(), 1)      # 見本の人の形の外へはみ出す分は引く(束の先が頭の外へ飛び出さない)
            cx0 = (np.nonzero(T.any(0))[0].min() + np.nonzero(T.any(0))[0].max()) / 2; best = (-9,)
            for sc in np.arange(0.8, 1.51, 0.05):
                for x in range(int(cx0 - c.width * sc * K / 2) - 60, int(cx0 - c.width * sc * K / 2) + 61, 8):
                    for y in range(-40, 320, 8):
                        v = score(sc, x, y, 4)
                        if v > best[0]: best = (v, sc, x, y)
            b0 = best
            for sc in np.arange(b0[1] - 0.04, b0[1] + 0.041, 0.02):
                for x in range(b0[2] - 8, b0[2] + 9, 2):
                    for y in range(b0[3] - 8, b0[3] + 9, 2):
                        v = score(sc, x, y, 2)
                        if v > best[0] or best is b0: best = (v, sc, x, y)
            P[k] = {"s": round(best[1] * K, 4), "anchor": "origin", "x": float(best[2]), "y": float(best[3]), **({"under": True} if k == "back" else {})}; note[k] = f"見本の髪との重なり {best[0]:.3f}"
        print(f"{k}: 倍率 {P[k]['s']}・左上 ({P[k]['x']}, {P[k]['y']})・{note[k]}")
    for k in P:      # 手で足した調整(topFade など)は、探し直しても残す
        P[k].update({kk: vv for kk, vv in old.get("parts", {}).get(k, {}).items() if kk in ("topFade",)})
    out = {"_doc": "作り直した部品の置き方(tools/kf_hairsheet.py autoplace が探して書く。anchor origin = 絵の左上を x, y に置く)。rig・hide・springs は手で書く(add が使う)", "order": list(GEN_PARTS), "parts": P, "found": note,
           **{k: old[k] for k in ("rig", "hide", "springs") if k in old}}
    (D / "place.json").write_text(json.dumps(out, ensure_ascii=False, indent=1)); print(f"書いた: {D}/place.json"); return 0


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("cmd", choices=["cut", "ref", "fit", "add", "measure", "gen", "autoplace"]); ap.add_argument("--parts", nargs="*"); ap.add_argument("name"); ap.add_argument("--out"); ap.add_argument("--grid", action="store_true")
    args = ap.parse_args(); return {"cut": cut, "ref": ref, "fit": fit, "add": add, "measure": measure, "gen": gen, "autoplace": autoplace}[args.cmd](args)


if __name__ == "__main__":
    sys.exit(main())
