#!/usr/bin/env python3
"""表情の絵から、パーツの変形のパラメータの量を測る(F25。設計は docs/plan_expr_deform.md)。

  measure: 素の部品(眉・目・口)と、表情の絵(expressions の show に入っている目・眉・口の絵)から、同じ決まりで目印を拾い、
           素からの差 = その表情のパラメータの値(眉の高さ px・角度 度・山 px、目の開きの比・目尻の傾き 度・下まぶたの上がり px、口の両端の上がり px)を表にする
  morph:   素の目と表情の目の絵の両方から同じ目印を拾い、その間を結ぶ格子の場(行き・帰り)を解いて表にする。--write で rig.json の exprMorph に書く(設計の追記「目はモーフにする」)
  apply:   測った値を rig.json に書く(exprParams = パラメータ ±1 の量、expressions.<名前>.params = その表情の値 −1〜+1)。手で形をいじらない
           --only 表情,表情 = その表情の値だけ書く(±1 の量は今のまま。後から足した表情用: ほかの表情の値を動かさない)。morph --write --only も同じ(その表情の場だけ書く)

拾い方(色と不透明な所。キャラに依らない):
  眉 = 茶色の細い線(明るさ 110〜190・赤 − 青 50〜140)。左右それぞれ、列ごとの線の真ん中の高さを 2 次式に当てて 高さ・傾き・山 を出す
  目 = 肌の当て布(明るい肌色)でも眉でもない所(まつ毛の暗い線・白目・黒目)。列ごとの上の端 = 上まぶた、下の端 = 下まぶた
  口 = 口の線の絵の、列ごとの真ん中の高さ。両端(外 15%)− 真ん中(中 30%)= 両端の上がり

使い方(ai_rig の中で):
  uv run -q --with pillow --with numpy --with scipy python tools/kf_expr.py measure
  uv run -q --with pillow --with numpy --with scipy python tools/kf_expr.py apply
"""
import argparse, json, sys
from pathlib import Path
import kf_model
import numpy as np
from PIL import Image
from scipy import ndimage as ndi

ROOT = Path(__file__).resolve().parents[1]
MODEL = kf_model.DIR


def load():
    model = json.load(open(MODEL / "model.json")); rig = json.load(open(MODEL / "rig.json"))
    return {l["name"]: l for l in model["layers"]}, rig


def canvas(L, names, size=960):
    c = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    for n in names:
        l = L[n]; c.alpha_composite(Image.open(kf_model.art(l) if n not in ("irides",) else MODEL / l["file"]).convert("RGBA").resize((l["w"], l["h"])), (l["x"], l["y"]))      # 表情の目の絵は、分ける前の絵(.orig)から測る
    return np.asarray(c).astype(int)


def masks(a, brow_alpha=None):
    r, g, b, al = a[..., 0], a[..., 1], a[..., 2], a[..., 3]; lum = (r * 299 + g * 587 + b * 114) // 1000; op = al > 128
    dark = op & (lum < 110)
    if brow_alpha is not None: brow = brow_alpha
    else:
        # 当て布の肌色 = 絵の中でいちばん多い明るい色。眉 = それと違う、暗すぎない茶色の線
        px = a[op & (lum > 190)][:, :3]; patch = np.median(px, 0) if len(px) else np.array([255, 220, 205])
        brow = op & ~dark & (np.abs(a[..., :3] - patch).max(-1) > 38) & (r > b + 25) & (lum > 95) & (lum < 215)
    white = op & (lum > 228) & (np.abs(r - b) < 22)
    blue = op & (b - r > 40)
    return brow, dark | white | blue


def side_cols(m, lo, hi):
    """列ごとの (x, 上の端 y, 下の端 y, 真ん中 y)。lo〜hi の x の範囲"""
    out = []
    for x in range(lo, hi):
        ys = np.nonzero(m[:, x])[0]
        if len(ys): out.append((x, ys.min(), ys.max() + 1, ys.mean() + 0.5))
    return np.array(out, float)


def measure_face(a, split, eye_y, sgn_outer, brow_alpha=None):
    """片側ずつ(画面左 = x < split)。返り: {brow: {y, tilt, arch}, eye: {open, tilt, top, bottom}}。sgn = 画面左 −1 / 右 +1(外の端の向き)"""
    brow, eye = masks(a, brow_alpha); res = {}
    for side, (lo, hi, sg) in (("L", (0, split, -1)), ("R", (split, a.shape[1], 1))):
        e = eye.copy(); e[:, :lo] = False; e[:, hi:] = False; e[:eye_y[0]] = False; e[eye_y[1]:] = False
        lab, n = ndi.label(ndi.binary_closing(e, np.ones((3, 3))))
        if n == 0: res[side] = None; continue
        sz = ndi.sum(e, lab, range(1, n + 1)); e = lab == int(np.argmax(sz)) + 1
        C = side_cols(e, lo, hi); x0, x1 = C[:, 0].min(), C[:, 0].max(); w = x1 - x0
        mid = C[(C[:, 0] > x0 + 0.25 * w) & (C[:, 0] < x1 - 0.25 * w)]; ctr = C[(C[:, 0] > x0 + 0.15 * w) & (C[:, 0] < x1 - 0.15 * w)]
        slope = np.polyfit(ctr[:, 0], ctr[:, 1], 1)[0]
        bl = (a[..., 2] - a[..., 0] > 40) & (a[..., 3] > 128) & e; bxs = np.nonzero(bl.any(0))[0]
        R = {"eye": {"iris": float(bxs.max() - bxs.min() + 1) if len(bxs) else 0.0, "open": float(np.median(mid[:, 2] - mid[:, 1])), "top": float(np.median(mid[:, 1])), "bottom": float(np.median(mid[:, 2])),
                     "tilt": float(np.degrees(np.arctan(-slope * sg))), "cx": float((x0 + x1) / 2), "w": float(w)}}        # + = 外の端が上(つり目)
        # 眉: 目の上の端より上にある、いちばん横に長い茶色のかたまり
        bm = brow.copy(); bm[:, :lo] = False; bm[:, hi:] = False; bm[int(R["eye"]["top"]) + 6:] = False
        lab, n = ndi.label(ndi.binary_dilation(bm, np.ones((3, 3))))
        if n:
            objs = ndi.find_objects(lab); k = int(np.argmax([o[1].stop - o[1].start for o in objs])); bm &= lab == k + 1
            B = side_cols(bm, lo, hi)
            if len(B) > 20:
                bx0, bx1 = B[:, 0].min(), B[:, 0].max(); u = (B[:, 0] - (bx0 + bx1) / 2) / ((bx1 - bx0) / 2); c2, c1, c0 = np.polyfit(u, B[:, 3], 2)
                R["brow"] = {"y": float(c0 + c2 / 3), "tilt": float(np.degrees(np.arctan(-c1 / ((bx1 - bx0) / 2) * sg))), "arch": float(c2), "cx": float((bx0 + bx1) / 2), "w": float(bx1 - bx0)}   # tilt + = 内の端が下(怒り)、arch + = 山が高い
        res[side] = R
    return res


def measure_mouth(a):
    al = a[..., 3] > 128; xs = np.nonzero(al.any(0))[0]
    if len(xs) < 8: return None
    C = side_cols(al, xs.min(), xs.max() + 1); x0, x1 = C[:, 0].min(), C[:, 0].max(); w = x1 - x0
    ends = C[(C[:, 0] < x0 + 0.15 * w) | (C[:, 0] > x1 - 0.15 * w)][:, 3].mean(); mid = C[(C[:, 0] > x0 + 0.35 * w) & (C[:, 0] < x1 - 0.35 * w)][:, 3].mean()
    return {"corner": float(mid - ends), "w": float(w), "h": float(np.median(C[:, 2] - C[:, 1]))}          # + = 両端が上(笑い)


# 表情の絵の組(目・眉の絵 / 口の絵)。show に入っているレイヤーから、目・眉・口を名前で見分ける
def art_sets(L, rig):
    out = {}
    for n, e in rig["expressions"].items():
        show = e.get("show", [])
        eyes = [s for s in show if "eye" in s or "brow" in s]; mouth = [s for s in show if "mouth" in s]; keeps = "eyebrow" not in e.get("hide", [])
        # 目を部品に分けた表情(exprParts。tools/kf_exprparts.py)は、元の 1 枚絵(src。黒目がある)から測る。出す層(parts)は今の部品
        P = rig.get("exprParts", {}).get(n); parts = eyes
        if P: eyes = P["src"]; keeps = P["keeps_brow"]
        if eyes or mouth: out[n] = {"eyes": eyes, "parts": parts, "mouth": mouth, "keeps_brow": keeps}
    return out


def run():
    L, rig = load(); split = rig["eyes"]["sideSplitX"]; ey = (L["eyelash"]["y"] - 55, L["eyelash"]["y"] + L["eyelash"]["h"] + 25)
    ba = canvas(L, ["eyebrow"])[..., 3] > 128
    base = measure_face(canvas(L, ["eyewhite", "irides", "eyelash", "eyebrow"]), split, ey, 1, brow_alpha=ba); bm = measure_mouth(canvas(L, ["mouth_close"]))
    rows = {}
    for n, s in art_sets(L, rig).items():
        r = {}
        if s["eyes"]:
            sep = [x for x in s["eyes"] if "brow" in x]          # 眉だけの絵(m_brow_*)があれば、その不透明な所を眉にする
            f = measure_face(canvas(L, s["eyes"] + (["eyebrow"] if s["keeps_brow"] else [])), split, ey, 1, brow_alpha=(canvas(L, sep)[..., 3] > 128) if sep else None)
            vals = {k: [] for k in ("open", "eyeTilt", "top", "bottom", "browY", "browTilt", "browArch", "iris")}
            for side in "LR":
                if not f.get(side) or not base.get(side): continue
                e, e0 = f[side]["eye"], base[side]["eye"]
                vals["open"].append(e["open"] / e0["open"]); vals["eyeTilt"].append(e["tilt"] - e0["tilt"]); vals["top"].append(e["top"] - e0["top"]); vals["bottom"].append(e["bottom"] - e0["bottom"])
                if e["iris"] and e0["iris"]: vals["iris"].append(e["iris"] / e0["iris"])
                if "brow" in f[side] and "brow" in base[side] and not s["keeps_brow"]:
                    b, b0 = f[side]["brow"], base[side]["brow"]
                    vals["browY"].append(b0["y"] - b["y"]); vals["browTilt"].append(b["tilt"] - b0["tilt"]); vals["browArch"].append(b["arch"] - b0["arch"])
            r.update({k: float(np.mean(v)) for k, v in vals.items() if v})
        for mname in s["mouth"]:
            m = measure_mouth(canvas(L, [mname]))
            if m and m["h"] < 8: r["mouthCorner"] = m["corner"] - bm["corner"]          # 線の口だけ(開いた口・丸い口は変形では出さない)
        rows[n] = r
    return base, bm, rows, rig


def to_params(rows, scale=None):
    """パラメータ ±1 の量(絵の中でいちばん大きい値)と、表情ごとの値。scale を渡すと、その量のまま(後から足した表情だけ書く時。±1 を越えた分は切る)"""
    mx = lambda k: max([abs(r[k]) for r in rows.values() if k in r] + [1e-6])
    scale = scale or {"browY": round(mx("browY"), 2), "browTilt": round(mx("browTilt"), 2), "browArch": round(mx("browArch"), 2), "eyeTilt": round(mx("eyeTilt"), 2),
             "eyeSmile": round(max([-r["bottom"] for r in rows.values() if "bottom" in r] + [1e-6]), 2), "mouthForm": round(mx("mouthCorner"), 2)}
    P = {}
    for n, r in rows.items():
        p = {}
        for k, src in (("browY", "browY"), ("browTilt", "browTilt"), ("browArch", "browArch"), ("eyeTilt", "eyeTilt"), ("mouthForm", "mouthCorner")):
            if src in r and abs(r[src]) / scale[k] > 0.08: p[k] = round(float(np.clip(r[src] / scale[k], -1, 1)), 2)
        if "bottom" in r and -r["bottom"] / scale["eyeSmile"] > 0.08: p["eyeSmile"] = round(float(np.clip(-r["bottom"] / scale["eyeSmile"], 0, 1)), 2)
        if "iris" in r and abs(r["iris"] - 1) > 0.08 and r.get("open", 0) > 0.9: p["irisSize"] = round(float(r["iris"]), 2)      # 黒目の幅(目が開いている表情だけ。細めた目は黒目が隠れて測れない)
        if "open" in r:
            # 目の開き: 下まぶたが上がった分(eyeSmile)は除いて、上まぶたの下がりで決める
            p["eyeOpen"] = round(float(np.clip(1 - r["top"] / max(1e-6, r["_open0"]), 0.2, 1.25)), 2) if "_open0" in r else round(float(np.clip(r["open"], 0.2, 1.25)), 2)
        P[n] = p
    return scale, P


# ---------------------------------------------------------------- モーフ(素の目 ↔ 表情の目の絵)
MORPH_BOX, MORPH_COLS, MORPH_ROWS = [340, 196, 624, 346], 24, 13
BASE_LAYERS = ["eyelash", "eyewhite", "irides", "eyebrow", "eye_close-l", "eye_close-r"]


def eye_landmarks(a, split, eye_y, brow_alpha=None, want_brow=True):
    """片目ごとの目印 {名前: (x, y)}: 上まぶた・下まぶたの線 9 点ずつ(目の横の範囲を同じ割合で切った列)・目頭と目尻・黒目の箱(真ん中と 4 辺)・眉の線 7 点"""
    brow, eye = masks(a, brow_alpha); out = {}
    for side, (lo, hi) in (("L", (0, split)), ("R", (split, a.shape[1]))):
        e = eye.copy(); e[:, :lo] = False; e[:, hi:] = False; e[:eye_y[0]] = False; e[eye_y[1]:] = False
        lab, n = ndi.label(ndi.binary_closing(e, np.ones((3, 3))))
        if n == 0: continue
        sz = ndi.sum(e, lab, range(1, n + 1)); e = lab == int(np.argmax(sz)) + 1
        C = side_cols(e, lo, hi); x0, x1 = C[:, 0].min(), C[:, 0].max()
        for i, f in enumerate(np.linspace(0.05, 0.95, 9)):
            x = x0 + f * (x1 - x0); out[f"{side} 上まぶた {i}"] = (x, float(np.interp(x, C[:, 0], C[:, 1]))); out[f"{side} 下まぶた {i}"] = (x, float(np.interp(x, C[:, 0], C[:, 2])))
        out[f"{side} 目の左の端"] = (x0, float(C[:3, 1:3].mean())); out[f"{side} 目の右の端"] = (x1 + 1, float(C[-3:, 1:3].mean()))
        bl = (a[..., 2] - a[..., 0] > 40) & (a[..., 3] > 128) & e
        if bl.sum() > 60:
            ys, xs = np.nonzero(bl); bx0, bx1, by0, by1 = xs.min(), xs.max() + 1, ys.min(), ys.max() + 1
            out[f"{side} 黒目 左"] = (bx0, (by0 + by1) / 2); out[f"{side} 黒目 右"] = (bx1, (by0 + by1) / 2); out[f"{side} 黒目 下"] = ((bx0 + bx1) / 2, by1)
        if want_brow:
            bm = brow.copy(); bm[:, :lo] = False; bm[:, hi:] = False; bm[int(C[:, 1].min()) + 6:] = False
            lab, n = ndi.label(ndi.binary_dilation(bm, np.ones((3, 3))))
            if n:
                objs = ndi.find_objects(lab); k = int(np.argmax([o[1].stop - o[1].start for o in objs])); bm &= lab == k + 1
                B = side_cols(bm, lo, hi)
                if len(B) > 20:
                    for i, f in enumerate(np.linspace(0.04, 0.96, 7)):
                        x = B[:, 0].min() + f * (B[:, 0].max() - B[:, 0].min()); out[f"{side} 眉 {i}"] = (x, float(np.interp(x, B[:, 0], B[:, 3])))
    return out


def solve_field(P, Q):
    """目印 P → Q を通る格子の場(箱の縁は動かさない)。返り: 格子の点ごとのずれ (n, 2) と、目印の残りのずれ"""
    sys.path.insert(0, str(Path(__file__).parent))
    from kf_tool import Warp
    w = Warp("morph", {"box": MORPH_BOX, "cols": MORPH_COLS, "rows": MORPH_ROWS, "fit": {"smooth": 0.04, "stretch": 0.004, "ridge": 0.0005}})
    x0, y0, x1, y1 = MORPH_BOX; edge = [(x0 + (x1 - x0) * i / MORPH_COLS, y) for i in range(MORPH_COLS + 1) for y in (y0, y1)] + [(x, y0 + (y1 - y0) * j / MORPH_ROWS) for j in range(MORPH_ROWS + 1) for x in (x0, x1)]
    PP = np.array(list(P) + edge, float); QQ = np.array(list(Q) + edge, float); ww = np.r_[np.full(len(P), 4.0), np.full(len(edge), 6.0)]
    w.solve(PP, QQ, np.stack([ww, ww], 1))
    res = np.hypot(*(w.apply(np.array(P, float)) - np.array(Q, float)).T)
    return w, res


def cmd_morph(write, only=None):
    L, rig = load(); split = rig["eyes"]["sideSplitX"]; ey = (L["eyelash"]["y"] - 55, L["eyelash"]["y"] + L["eyelash"]["h"] + 25)
    ba = canvas(L, ["eyebrow"])[..., 3] > 128
    N = eye_landmarks(canvas(L, ["eyewhite", "irides", "eyelash", "eyebrow"]), split, ey, brow_alpha=ba)
    out = {}; csv = lambda w: ",".join(f"{v:.1f}" for v in w.off.ravel())
    print("モーフの場(素の目 ↔ 表情の目の絵)。目印の残りのずれ = 場で動かした素の目印 − 絵の目印(px)。途中のずれ = t 0.5 で、素を行きの場 × 0.5・絵を帰りの場 × 0.5 動かした時の差\n")
    print("| 表情 | 絵 | 目印の数(うち眉) | 行きの場の残り 平均 / 最大 px | 帰りの場の残り 平均 / 最大 px | 途中(t 0.5)のずれ 平均 / 最大 px |\n|---|---|---|---|---|---|")
    for n, s in art_sets(L, rig).items():
        if not s["eyes"]: continue
        sep = [x for x in s["eyes"] if "brow" in x]
        E = eye_landmarks(canvas(L, s["eyes"]), split, ey, brow_alpha=(canvas(L, sep)[..., 3] > 128) if sep else None, want_brow=not s["keeps_brow"])
        keys = [k for k in N if k in E]
        if len(keys) < 20: print(f"| {n} | {'・'.join(s['eyes'])} | 目印が足りない({len(keys)}) | | | |"); continue
        P = [N[k] for k in keys]; Q = [E[k] for k in keys]
        F, rf = solve_field(P, Q); I, ri = solve_field(Q, P)
        a = np.array(P, float) + 0.5 * (F.apply(np.array(P, float)) - np.array(P, float)); b = np.array(Q, float) + 0.5 * (I.apply(np.array(Q, float)) - np.array(Q, float)); mid = np.hypot(*(a - b).T)
        print(f"| {n} | {'・'.join(s['eyes'])} | {len(keys)}({sum('眉' in k for k in keys)}) | {rf.mean():.2f} / {rf.max():.2f} | {ri.mean():.2f} / {ri.max():.2f} | {mid.mean():.2f} / {mid.max():.2f} |")
        out[n] = {"layers": s["parts"], "fwd": csv(F), "inv": csv(I)}
    if write and only:      # 後から足した表情だけ書く(今ある表情の場・base は動かさない)
        rig["exprMorph"]["exprs"].update({n: out[n] for n in only})
        (MODEL / "rig.json").write_text(json.dumps(rig, ensure_ascii=False, indent=1) + "\n"); print(f"\n書いた: models/{kf_model.NAME}/rig.json(exprMorph の {only} だけ)")
    elif write:
        rig["exprMorph"] = {"on": True, "swap": 0.5, "box": MORPH_BOX, "cols": MORPH_COLS, "rows": MORPH_ROWS, "base": BASE_LAYERS, "exprs": out}
        (MODEL / "rig.json").write_text(json.dumps(rig, ensure_ascii=False, indent=1) + "\n"); print(f"\n書いた: models/{kf_model.NAME}/rig.json(exprMorph)")


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("cmd", choices=["measure", "apply", "morph"]); ap.add_argument("--write", action="store_true")
    ap.add_argument("--only", help="apply・morph --write: この表情だけ書く(, 区切り)。ほかの表情の値・場、パラメータ ±1 の量 exprParams、exprMorph.base は今のまま(後から表情を足した時)"); args = ap.parse_args()
    if args.cmd == "morph": return cmd_morph(args.write, args.only.split(",") if args.only else None)
    base, bm, rows, rig = run()
    o0 = np.mean([base[s]["eye"]["open"] for s in "LR"])
    for r in rows.values():
        if "open" in r: r["_open0"] = o0
    print(f"素の部品: 眉の高さ y {np.mean([base[s]['brow']['y'] for s in 'LR']):.1f}・傾き {np.mean([base[s]['brow']['tilt'] for s in 'LR']):+.1f}°・山 {np.mean([base[s]['brow']['arch'] for s in 'LR']):.1f}px / "
          f"目の開き {o0:.1f}px・上まぶたの傾き {np.mean([base[s]['eye']['tilt'] for s in 'LR']):+.1f}° / 口の両端の上がり {bm['corner']:+.1f}px\n")
    print("表情の絵 − 素(左右の平均)\n\n| 表情 | 眉の高さ px(+ 上) | 眉の傾き °(+ 怒り) | 眉の山 px | 目の開き(比) | 上まぶた px(+ 下) | 下まぶた px(− 上) | 目尻の傾き °(+ つり目) | 口の両端 px(+ 上) |\n|---|---|---|---|---|---|---|---|---|")
    f = lambda r, k, s="+.1f": format(r[k], s) if k in r else "—"
    for n, r in rows.items():
        print(f"| {n} | {f(r, 'browY')} | {f(r, 'browTilt')} | {f(r, 'browArch')} | {f(r, 'open', '.2f')} | {f(r, 'top')} | {f(r, 'bottom')} | {f(r, 'eyeTilt')} | {f(r, 'mouthCorner')} |")
    only = args.only.split(",") if args.only else None
    scale, P = to_params(rows, {k: rig["exprParams"][k] for k in ("browY", "browTilt", "browArch", "eyeTilt", "eyeSmile", "mouthForm")} if only else None)
    print("\nパラメータ ±1 の量(" + ("今の rig.json のまま" if only else "絵の中でいちばん大きい値") + "):", json.dumps(scale, ensure_ascii=False))
    print("表情ごとの値:"); [print(f"  {n}: {json.dumps(p, ensure_ascii=False)}") for n, p in P.items()]
    if args.cmd == "apply":
        hw = float(np.mean([base[s_]["brow"]["w"] for s_ in "LR"]) / 2)
        if not only: rig["exprParams"] = {**scale, "browHalfW": round(hw, 1), "eyeBottom": round(float(np.mean([base[s_]["eye"]["bottom"] for s_ in "LR"])), 1), "mouthHalfW": round(bm["w"] / 2, 1)}
        for n, p in P.items():
            if not only or n in only: rig["expressions"][n]["params"] = p
        (MODEL / "rig.json").write_text(json.dumps(rig, ensure_ascii=False, indent=1) + "\n"); print(f"書いた: models/{kf_model.NAME}/rig.json(exprParams・expressions.<名前>.params)")


if __name__ == "__main__":
    main()
