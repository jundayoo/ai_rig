#!/usr/bin/env python3
"""健診: 2 つの版(前 / 後)を 1 コマンドで並べて、全部の点検を流し、前 → 後で動いた所だけを抜き出す。

  ① 絵: 9 方向(正面・上下左右・斜め 4)を「見本 / 前 / 後 / 差」で、向きの並び(左上 上 右上 / 左 正面 右 / 左下 下 右下)に置いた 1 枚(directions.png)と、
        マウス追従の角 4 つ(rig.json の auto.follow の式どおりの angleZ = −x × (base + up × max(y, 0))・目線 = 的。版ごとに自分の rig.json の式)の 1 枚(follow.png)。
        見本は 9 方向は refs.keys / refs.diag、角は斜めの見本。差 = 前と後で色が変わった画素(赤)
  ② 数字: 既存の点検(kf_tool.py check〈目印のずれ・折り返し = 裏返りと面積の倍率〉・kf_qa の numbers shape ratios gaps fareye diag outline lockgap mirror cheek maxref alive・
        kf_neck_art.py check)を、前の版と後の版で 1 回ずつ流して、表を 1 つに(変わったセルは「前 → **後**」)
  ③ 要約: 前 → 後で数字が動いた所だけ(大きい順)。目安 = 1 以上が目で分かるくらい(px は 2px、比は 0.05 で 1)

出力: docs/qa/report/<日付>_<前>_<後>/(index.md・directions.png・follow.png・report.json)。
撮る・測るのは画面に出さないパペット(kf_cdp)なので、見えている画面は変えない。物差し(点検の道具のコード)はどちらも作業ツリーの今の物。
設定ファイル(keyforms・rig・model・見本の絵)は、それぞれの版の物を一時フォルダに書き出して読む。

使い方(ai_rig の中で。Chrome 9477 と serve.py 8791 が動いていること):
  uv run -q --with websockets --with pillow --with numpy --with scipy python tools/kf_report.py --before f8a470a --after f41a42b
  --after を省くと HEAD。work = 作業ツリー(commit していない今のファイル)。--only cheek,diag で点検を絞る。--no-checks で絵だけ。--model ai4
"""
import argparse, asyncio, datetime, json, sys, time
from pathlib import Path
import kf_model

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).parent))
import kf_lab as L
from kf_cdp import Page, ROOT

BOX = (200, 30, 760, 590)   # 頭と首のまわり(モデルのキャンバス 960 の px)
TW = 280


def fit(im):
    return im.convert("RGB").crop(BOX).resize((TW, TW), Image.LANCZOS)


def diff_tile(a, b):
    A, B = np.asarray(a.convert("RGB")).astype(int), np.asarray(b.convert("RGB")).astype(int)
    ch = np.abs(A - B).max(-1) > 30
    g = (np.asarray(b.convert("L")).astype(int) // 2 + 120).astype(np.uint8)
    out = np.stack([g, g, g], -1); out[ch] = (230, 0, 0)
    return Image.fromarray(out), int(ch[BOX[1]:BOX[3], BOX[0]:BOX[2]].sum())


async def shots(a, model):
    """① の絵。戻り = (9 方向の絵, 角の絵, 向きごとの変わった画素の数)"""
    Ta = L.tree(a.after, model); Tb = L.tree(a.before, model)
    R = json.loads((Ta / "models" / model / "keyforms.src.json").read_text())["refs"]
    rig = {k: json.loads((T / "models" / model / "rig.json").read_text()) for k, T in (("b", Tb), ("a", Ta))}
    import kf_detect as kd
    def ref(key):
        p = L.ref_path(R, key)
        if not p or not (Ta / p).exists(): return Image.new("RGB", (960, 960), (235, 235, 235))
        return Image.fromarray(kd.load_ref(Ta / p, kd.ref_map(R, key)))
    pix = {}
    async with Page() as pg:
        await pg.puppet("rep_b", rev=None if a.before in L.WORK else a.before)
        with L.pinned(a.after): await pg.puppet("rep_a")
        async def quad(name, key, params):
            await pg.pose("rep_b", params["b"]); ib = await pg.shot("rep_b")
            await pg.pose("rep_a", params["a"]); ia = await pg.shot("rep_a")
            d, n = diff_tile(ib, ia); pix[name] = n
            ts = [L.label(fit(ref(key)), f"見本 {name}", 17, (0, 80, 200)), L.label(fit(ib), f"前 {L.short(a.before)}", 17, (90, 90, 90)),
                  L.label(fit(ia), f"後 {L.short(a.after)}", 17, (220, 0, 60)), L.label(fit(d), f"差 {n}px", 17, (230, 0, 0))]
            q = Image.new("RGB", (TW * 4, TW), (255, 255, 255))
            for i, t in enumerate(ts): q.paste(t, (i * TW, 0))
            return q
        dirs = []
        for name, key, (x, y) in L.DIRS9:
            p = {"angleX": x, "angleY": y}
            dirs.append(await quad(name, key, {"b": p, "a": p}))
        corners = []
        for name, key, (x, y) in [d for d in L.DIRS9 if d[2][0] and d[2][1]]:
            fb, fa = L.follow_params(rig["b"], x, y), L.follow_params(rig["a"], x, y)
            q = await quad(f"{name}の角", key, {"b": fb, "a": fa})
            L.label(q, f"angleZ 前 {fb['angleZ']:+.3f} / 後 {fa['angleZ']:+.3f}・目線 ({x:+d}, {y:+d})", 15, (0, 0, 0), (TW * 2 + 6, TW - 24))
            corners.append(q)
    def grid(qs, cols):
        g = Image.new("RGB", (qs[0].width * cols + 12 * (cols - 1), qs[0].height * ((len(qs) + cols - 1) // cols) + 12 * ((len(qs) - 1) // cols)), (60, 60, 60))
        for i, q in enumerate(qs): g.paste(q, ((i % cols) * (q.width + 12), (i // cols) * (q.height + 12)))
        return g
    return grid(dirs, 3), grid(corners, 2), pix


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--before", required=True)
    ap.add_argument("--after", default="HEAD")
    ap.add_argument("--model", default=kf_model.NAME)
    ap.add_argument("--only", help="流す点検をしぼる(カンマ区切り): " + ",".join(L.CHECKS))
    ap.add_argument("--no-checks", action="store_true")
    ap.add_argument("--out", help="出力のフォルダ(既定 docs/qa/report/<日付>_<前>_<後>)")
    a = ap.parse_args()
    L.use_model(a.model)
    b, af = L.short(a.before), L.short(a.after)
    out = Path(a.out or ROOT / "docs/qa/report" / f"{datetime.date.today()}_{b}_{af}"); out.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    try:
        dirs, corners, pix = asyncio.run(shots(a, a.model))
        dirs.save(out / "directions.png"); corners.save(out / "follow.png")
        print("絵:", out / "directions.png", dirs.size, "・", out / "follow.png", corners.size, flush=True)
        checks = [] if a.no_checks else ([c.strip() for c in a.only.split(",")] if a.only else L.CHECKS)
        res, changes = {}, []
        for c in checks:
            t = time.time()
            tb = L.run_check(c, a.before, a.model, log=print); ta = L.run_check(c, a.after, a.model, log=print)
            pb, pa = L.parse_tables(tb), L.parse_tables(ta)
            ch = L.diff_parsed(pb, pa, c); changes += ch
            res[c] = {"before": pb, "after": pa, "text_before": tb, "text_after": ta, "changes": len(ch)}
            print(f"点検 {c}: {time.time() - t:.1f} 秒・変わった所 {len(ch)}", flush=True)
    finally:
        L.cleanup()
    changes.sort(key=lambda x: -x["sig"])
    # index.md
    md = [f"# 健診 {b} → {af}({a.model})", "", f"- 前 `{b}`: {L.subject(a.before)}", f"- 後 `{af}`: {L.subject(a.after)}",
          f"- 作った日: {datetime.datetime.now():%Y-%m-%d %H:%M}・かかった時間 {time.time() - t0:.0f} 秒・道具: `tools/kf_report.py --before {a.before} --after {a.after}`", "",
          "## ③ 前 → 後で動いた所(要約)", "",
          "目安 = 1 以上が目で分かるくらい(px・画素の数・度は 2 で 1、比は 0.05 で 1)。目安 0.5 未満の小さな動きは数だけ。全部は report.json の changes。", ""]
    moved = {k: v for k, v in pix.items() if v > 0}
    md.append("絵で色が変わった画素(頭と首のまわり): " + ("・".join(f"{k} {v}" for k, v in sorted(moved.items(), key=lambda x: -x[1])) if moved else "どの向きも 0(絵は同じ)"))
    md.append("")
    for c in res:
        big = [x for x in changes if x["check"] == c and x["sig"] >= 0.5]; small = res[c]["changes"] - len(big)
        if not big and not small: continue
        md.append(f"### {L.CHECK_NAME.get(c, c)}" + (f"(ほかに小さな動き {small} 個)" if small else ""))
        for x in big[:20]:
            cut = lambda v, n: v if len(v) <= n else v[:n] + "…"
            md.append(f"- [{x['sig']:.1f}] " + (f"{cut(x['table'], 40)} ／ " if x["table"] else "") + f"**{cut(x['row'], 60)}** ／ {x['col']}: {cut(x['before'], 140)} → **{cut(x['after'], 140)}**")
        if len(big) > 20: md.append(f"- …ほか {len(big) - 20} 個(report.json)")
        md.append("")
    if not changes and res: md += ["数字はどの点検も前と同じ。", ""]
    md += ["## ① 絵", "", "9 方向(見本 / 前 / 後 / 差)。並び = 見る人から見た向き", "", "![9 方向](directions.png)", "",
           "マウス追従の角(angleZ・目線は rig.json の auto.follow の式どおり。見本は斜めの見本)", "", "![追従の角](follow.png)", "", "## ② 全部の数字(変わったセルは「前 → **後**」)", ""]
    for c, r in res.items():
        md.append(f"<details><summary>{L.CHECK_NAME.get(c, c)}(変わった所 {r['changes']})</summary>\n")
        TB = {}
        for t in r["after"]["tables"]: TB.setdefault((L.skeleton(t["title"]), tuple(t["header"])), []).append(t)
        seen = {}
        for t in r["before"]["tables"]:
            k = (L.skeleton(t["title"]), tuple(t["header"])); n = seen.get(k, 0); seen[k] = n + 1
            tb = TB.get(k, [None] * (n + 1))[n] if n < len(TB.get(k, [])) else None
            md += [f"**{t['title']}**", "", L.merged_table(t, tb), ""]
        lb = {L.skeleton(x): x for x in r["after"]["lines"]}
        for x in r["before"]["lines"]:
            y = lb.get(L.skeleton(x)); md.append(f"- {x}" if y in (None, x) else f"- {x} → **{y}**")
        md.append("\n</details>\n")
    (out / "index.md").write_text("\n".join(md))
    json.dump({"before": {"rev": b, "subject": L.subject(a.before)}, "after": {"rev": af, "subject": L.subject(a.after)}, "model": a.model,
               "pixels": pix, "changes": changes, "checks": res}, open(out / "report.json", "w"), ensure_ascii=False, indent=1)
    print("書いた:", out / "index.md")
    print(f"\n前 → 後で動いた所(目安 1 以上): {sum(1 for x in changes if x['sig'] >= 1)} 個。大きい順に 15 個:")
    for x in changes[:15]: print(f"  [{x['sig']:.1f}] {x['check']} ／ {x['row']} ／ {x['col']}: {x['before']} → {x['after']}")


if __name__ == "__main__":
    main()
