#!/usr/bin/env python3
"""見本ごとに、kf_detect が拾った目印を絵の上に色分けで描いた 1 枚(拾い間違いに気づくため。F21: 斜め上のあごの先を 16px 手前に拾っていた)。

見本 9 枚(正面・上下左右・斜め 4)を 3×3(見る人から見た向きの並び)に置き、各見本に
  目の箱(青)・黒目の箱(水色)・上まぶた(桃)・下まぶた(橙)・鼻(緑の丸)・口(黄の箱と上くちびるの点)・
  あごの先(赤の大きな丸と十字)・あごの線(赤の線)・顔の肌の輪郭(深緑の細線)・髪の境目(茶の点)・髪の外の線(紺の点)・
  keyforms の目印の目標(緑の + = 自動で拾った見本の目印 / 紫の × = 手で読んだ目印)
を描く。あごのまわりは右下に 2.5 倍で拡大。拾えなかった点・怪しい点は赤字で一覧(絵の下と標準出力)。
怪しい点の決まり: あごの先が、顔の肌の下の端のいちばん低い所(両目の外の端の間)より 4px 以上高い / 横に 8px 以上離れている(F21 の型)。
左右の目・鼻・口・あごの先・あごの線・まぶたのどれかが拾えない。

座標は全部モデルのキャンバス(960)の px(見本は refs.map で写してから拾う。kf_tool / kf_qa と同じ)。

使い方(ai_rig の中で。Chrome は使わない):
  uv run -q --with pillow --with numpy --with scipy python tools/kf_detectsheet.py                       # 作業ツリーの今の道具と見本
  uv run -q --with pillow --with numpy --with scipy python tools/kf_detectsheet.py --rev f8a470a         # その版の kf_detect.py と keyforms・見本で(直す前の拾い方を見る)
  --model ai4(キャラ)・--out <png>(既定 docs/qa/detect/detect_<版>.png)
"""
import argparse, json, sys
from pathlib import Path
import kf_model

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage as ndi

sys.path.insert(0, str(Path(__file__).parent))
import kf_lab as L
from kf_cdp import ROOT

C = {"eye": (20, 90, 255), "iris": (0, 190, 230), "lidU": (235, 40, 200), "lidD": (255, 140, 0), "nose": (0, 170, 60), "mouth": (210, 170, 0), "chin": (255, 0, 0),
     "jaw": (230, 30, 30), "face": (0, 110, 70), "hairE": (150, 80, 20), "sil": (30, 30, 140), "tgt": (0, 200, 0), "hand": (150, 0, 200)}
LEGEND = [("目の箱", "eye"), ("黒目", "iris"), ("上まぶた", "lidU"), ("下まぶた", "lidD"), ("鼻", "nose"), ("口", "mouth"), ("あごの先", "chin"), ("あごの線", "jaw"),
          ("顔の肌の輪郭", "face"), ("髪の境目", "hairE"), ("髪の外の線", "sil"), ("目標(自動)", "tgt"), ("目標(手)", "hand")]


def detect_one(kd, kt, arr, manual):
    """拾った物と、拾えなかった物・怪しい物の一覧"""
    miss, warn = [], []
    try:
        d = kd.detect(arr)
    except Exception as e:
        return None, [f"拾う道具が止まった: {type(e).__name__} {str(e)[:80]}"], []
    d["_img"] = arr
    for k in ("eyeL", "eyeR", "irisL", "irisR", "nose", "mouth", "chin"):
        if k not in d: miss.append({"eyeL": "画面左の目", "eyeR": "画面右の目", "irisL": "画面左の黒目", "irisR": "画面右の黒目", "nose": "鼻", "mouth": "口", "chin": "あごの先"}[k])
    if "jaw" not in d or len(d["jaw"]) < 5: miss.append("あごの線")
    d["_lids"] = {}
    for side, nm in (("L", "画面左"), ("R", "画面右")):
        try:
            o = kt._opening_ref(d, side)
            d["_lids"][side] = kt.lid_points(o) if o is not None else None
        except Exception:
            d["_lids"][side] = None
        if d["_lids"][side] is None: miss.append(f"{nm}のまぶたの線")
    try: d["_hairE"] = kt.hair_edge(d)
    except Exception: d["_hairE"] = None; miss.append("髪の境目")
    for k, v in (manual or {}).items():
        warn.append(f"{k} は手で読んだ値を使う({v[0]:.0f}, {v[1]:.0f})。自動の拾い: " + (f"({d[k][0]:.0f}, {d[k][1]:.0f})" if k in d and isinstance(d[k], list) else "拾えない"))
        jp = {"nose": "鼻", "chin": "あごの先", "mouth": "口"}.get(k, k)
        if jp in miss: miss.remove(jp)
        d["_manual_" + k] = v
    # あごの先と、顔の肌の下の端のいちばん低い所(両目の外の端の間)
    if "chin" in d and "eyeL" in d and "eyeR" in d:
        face = d["_face"]; x0, x1 = int(d["eyeL"]["box"][0]), int(d["eyeR"]["box"][2]); ey = max(d["eyeL"]["box"][3], d["eyeR"]["box"][3])
        bottom = {x: int(np.nonzero(face[:, x])[0].max()) + 1 for x in range(x0, x1) if face[:, x].any() and np.nonzero(face[:, x])[0].max() > ey}
        if bottom:
            yl = max(bottom.values()); xs = [x for x, y in bottom.items() if y >= yl - 0.5]; xl = float(np.mean(xs))
            d["_lowest"] = (xl, float(yl))
            dy, dx = yl - d["chin"][1], d["chin"][0] - xl
            if dy >= 4 or abs(dx) >= 8:
                warn.append(f"あごの先 ({d['chin'][0]:.0f}, {d['chin'][1]:.0f}) が、顔の肌の下の端のいちばん低い所 ({xl:.0f}, {yl:.0f}) から 横 {dx:+.0f}px・縦 {-dy:+.0f}px 離れている(F21 の型)")
                d["_short"] = f"あごの先が顔のいちばん低い所(白い輪)から 横 {dx:+.0f}・縦 {-dy:+.0f}px" 
    return d, miss, warn


def draw(arr, d, tg, hand_names):
    im = Image.fromarray(arr).convert("RGB"); dr = ImageDraw.Draw(im)
    dot = lambda p, r, c, w=0: dr.ellipse([p[0] - r, p[1] - r, p[0] + r, p[1] + r], fill=c if not w else None, outline=c if w else None, width=w or 1)
    if d is not None:
        e = d["_face"] & ~ndi.binary_erosion(d["_face"])
        a = np.asarray(im).copy(); a[e] = C["face"]; im = Image.fromarray(a); dr = ImageDraw.Draw(im)
        for y, (l, r) in d.get("silhouette", {}).items():
            for x in (l, r): dot((x, y), 3, C["sil"])
        for x, y in d.get("top", {}).items(): dot((x, y), 3, C["sil"])
        if d.get("_hairE") is not None:
            for x, y in d["_hairE"][::6]: dot((x, y), 1.3, C["hairE"])
        for s in "LR":
            if f"eye{s}" in d: dr.rectangle(d[f"eye{s}"]["box"], outline=C["eye"], width=2)
            if f"iris{s}" in d: dr.rectangle(d[f"iris{s}"]["box"], outline=C["iris"], width=1)
            for k, p in (d["_lids"].get(s) or {}).items(): dot(p, 2.2, C["lidU"] if k.startswith("上") else C["lidD"])
        if "mouth" in d:
            dr.rectangle(d["mouth"]["box"], outline=C["mouth"], width=2); dot((d["mouth"]["cx"], d["mouth"]["top"]), 3, C["mouth"])
        if "nose" in d: dot(d["nose"], 4, C["nose"])
        if "_manual_nose" in d: dot(d["_manual_nose"], 6, C["nose"], 2)
        if "jaw" in d and len(d["jaw"]) > 1: dr.line([tuple(p) for p in d["jaw"]], fill=C["jaw"], width=2)
        if "_lowest" in d: dot(d["_lowest"], 6, (0, 0, 0), 4); dot(d["_lowest"], 5, (255, 255, 255), 2)
        if "chin" in d:
            c = d["chin"]; dot(c, 7, C["chin"], 3); dr.line([c[0] - 12, c[1], c[0] + 12, c[1]], fill=C["chin"], width=1); dr.line([c[0], c[1] - 12, c[0], c[1] + 12], fill=C["chin"], width=1)
    for l in tg:
        x, y = l["q"]; c = C["hand"] if l["name"] in hand_names else C["tgt"]
        if l["name"] in hand_names: dr.line([x - 4, y - 4, x + 4, y + 4], fill=c, width=2); dr.line([x - 4, y + 4, x + 4, y - 4], fill=c, width=2)
        else: dr.line([x - 4, y, x + 4, y], fill=c, width=2); dr.line([x, y - 4, x, y + 4], fill=c, width=2)
    return im


def crop_box(d, W=960):
    if d is None or "chin" not in d: return (180, 20, 780, 620)
    xs = [v for lr in d.get("silhouette", {}).values() for v in lr] + [d["chin"][0]]
    ys = list(d.get("top", {}).values()) + [d["chin"][1]]
    x0, x1 = max(0, min(xs) - 20), min(W, max(xs) + 20); y0, y1 = max(0, min(ys) - 20), min(W, d["chin"][1] + 110)
    s = max(x1 - x0, y1 - y0); cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    return tuple(int(v) for v in (max(0, cx - s / 2), max(0, cy - s / 2), min(W, cx + s / 2), min(W, cy + s / 2)))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default=kf_model.NAME)
    ap.add_argument("--rev", default="work", help="kf_detect.py と keyforms・見本を、この git の版の物にする(既定: 作業ツリー)")
    ap.add_argument("--out")
    ap.add_argument("--tile", type=int, default=520)
    a = ap.parse_args()
    T = L.tree(a.rev, a.model); M = T / "models" / a.model
    src = json.loads((M / "keyforms.src.json").read_text()); R = src["refs"]
    tgt_f = M / "keyforms.targets.json"; targets = json.loads(tgt_f.read_text())["landmarks"] if tgt_f.exists() else []
    hand_names = {l["name"] for l in src.get("landmarks", [])}
    kd = L.module_at(a.rev, "tools/kf_detect.py", "kf_detect_rev") if a.rev not in L.WORK else __import__("kf_detect")
    if hasattr(kd, "configure"): kd.configure(a.model, root=T)      # そのキャラ・その版の detect の設定で(古い版には無い)
    import kf_tool as kt
    kt.kd = kd     # まぶた・髪の境目の拾い方(kf_tool の中)も同じ版の色分けで
    tw = a.tile; tiles, report = [], {}
    for name, key, _ in L.DIRS9:
        p = L.ref_path(R, key)
        if not p or not (T / p).exists():
            t = Image.new("RGB", (tw, tw), (235, 235, 235)); L.label(t, f"{name}: 見本なし", 22, (120, 120, 120)); tiles.append(t); report[name] = {"miss": ["見本なし"], "warn": []}; continue
        arr = kd.load_ref(T / p, kd.ref_map(R, key))
        d, miss, warn = detect_one(kd, kt, arr, R.get("manual", {}).get(key or "front", {}))
        own = [l for l in targets if not l.get("pin")]     # 止める点(髪の格子・輪郭の点)は描かない
        tg = [l for l in own if l.get("key") == key] if key else [{"name": l["name"], "q": l["p"]} for l in {l["name"]: l for l in own}.values()]
        im = draw(arr, d, tg, hand_names)
        box = crop_box(d); t = im.crop(box).resize((tw, tw), Image.LANCZOS)
        if d is not None and "chin" in d:      # あごのまわりの拡大
            c = d["chin"]; zb = (int(c[0] - 60), int(c[1] - 50), int(c[0] + 60), int(c[1] + 40)); z = im.crop(zb).resize((int(120 * 1.6 * tw / 520), int(90 * 1.6 * tw / 520)), Image.LANCZOS)
            ImageDraw.Draw(z).rectangle([0, 0, z.width - 1, z.height - 1], outline=(0, 0, 0), width=2); t.paste(z, (tw - z.width - 4, tw - z.height - 4))
        head = f"{name}" + (f"  {Path(p).name}" if p else "")
        L.label(t, head, 20, (0, 70, 190))
        y = 30
        for s in miss: L.label(t, "拾えない: " + s, 15, (230, 0, 0), (6, y)); y += 20
        for s in warn:
            if "F21" in s: L.label(t, "怪しい: " + d["_short"], 15, (230, 0, 0), (6, y))
            else: L.label(t, "手: " + s.split("。")[0], 14, (150, 0, 200), (6, y))
            y += 20
        tiles.append(t)
        report[name] = {"miss": miss, "warn": warn, "chin": d.get("chin") if d else None, "nose": d.get("nose") if d else None,
                        "eyes": [d[f"eye{s}"]["box"] for s in "LR" if f"eye{s}" in d] if d else None, "lowest": d.get("_lowest") if d else None, "box": box}
    # 並べる + 凡例 + 一覧
    lines = [f"{n}: " + "・".join(["拾えない " + m for m in r["miss"]] + r["warn"]) for n, r in report.items() if r["miss"] or r["warn"]]
    leg_h = 44 + 24 * max(1, len(lines))
    sh = Image.new("RGB", (tw * 3, tw * 3 + leg_h), (255, 255, 255))
    for i, t in enumerate(tiles): sh.paste(t, ((i % 3) * tw, (i // 3) * tw))
    dr = ImageDraw.Draw(sh); x = 8; y = tw * 3 + 8
    for txt, k in LEGEND:
        dr.rectangle([x, y + 4, x + 14, y + 18], fill=C[k]); dr.text((x + 18, y), txt, font=L.font(16), fill=(0, 0, 0)); x += 26 + int(dr.textlength(txt, font=L.font(16)))
    dr.text((x + 6, y), f"白い輪 = 顔の肌のいちばん低い所  版 {L.short(a.rev)}・{a.model}", font=L.font(16), fill=(80, 80, 80))
    y += 30
    for s in lines or ["拾えない点・怪しい点はなし"]:
        dr.text((8, y), s, font=L.font(15), fill=(220, 0, 0) if lines else (0, 120, 0)); y += 24
    out = Path(a.out or ROOT / "docs/qa/detect" / f"detect_{L.short(a.rev)}.png"); out.parent.mkdir(parents=True, exist_ok=True)
    sh.save(out)
    print(f"版 {L.short(a.rev)}({L.subject(a.rev)[:60]})・モデル {a.model}")
    for n, r in report.items():
        c = r.get("chin"); print(f"- {n}: あごの先 " + (f"({c[0]:.1f}, {c[1]:.1f})" if c else "—") + (f"・顔のいちばん低い所 ({r['lowest'][0]:.1f}, {r['lowest'][1]:.1f})" if r.get("lowest") else "")
                               + "".join(f"\n    拾えない: {m}" for m in r["miss"]) + "".join(f"\n    {w}" for w in r["warn"]))
    print("書いた:", out, sh.size)
    L.cleanup()


if __name__ == "__main__":
    main()
