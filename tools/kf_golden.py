#!/usr/bin/env python3
"""OK の守り: じゅんが OK した所(と、守ると決めた決まり)の数字を docs/findings/golden.json に記録し、後の版で崩れていないかを見る。

  record --from <版>              golden.json の全部の項目を、その版で測り直して記録する(golden.json が無ければ、最初の項目を作ってから)
                                  --only F08-up,F16-down で項目をしぼる
  add --from <版> --id <名前> --finding F21 --what "…" --measure '<json>' --tol 0.03 [--rel 0.1] [--basis "…"]
                                  項目を足して、その版で測って記録する
  check --rev <版>                 記録と比べて、許す幅(tol + rel × |記録の値|)を超えて動いた物を一覧。崩れがあれば終了コード 1、測れない物だけなら 2
  list                            項目の一覧

項目の測り方(measure):
  {"kind": "qa", "check": "shape", "table": "(3) 後ろ髪", "row": ["440"], "col": "上 後", "idx": 0}
      既存の点検(kf_lab.CHECKS: kf_tool・kf_qa の各点検・neck_art)の表のセル。table = 表のタイトル(か見出し)に含む文字、row = 行の頭のセル(前から順に一致)、
      col = 見出しに含む文字、idx = セルの中の何番目の数字か("all" = 全部)
  {"kind": "points", "points": [[レイヤー, x, y], ...], "params": {"angleX": 1, ...}, "mode": "pos" | "move", "axis": "x" | "y" | "xy", "reduce": "all" | "mean"}
      パペットの絵の上の点が、その値でどこに描かれるか(pos)/ 正面からどれだけ動くか(move)。揺れものの分は無し
  {"kind": "json", "file": "rig.json", "paths": ["springs.tailR.maxPx", "auto.cameraGaze.px.0", ...]}
      モデルの設定ファイル(models/<model>/ の中)の値。配列の中は番号で(px.0 = 1 個目)

使い方(ai_rig の中で。Chrome 9477 と serve.py 8791 が動いていること):
  uv run -q --with websockets --with pillow --with numpy --with scipy python tools/kf_golden.py check --rev HEAD
"""
import argparse, asyncio, datetime, json, sys
from pathlib import Path
import kf_model

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
import kf_lab as L
from kf_cdp import Page, ROOT

GOLD = ROOT / "docs/findings/golden.json"


# ---------- 最初の項目(ai4。台帳で status が OK の物と、守ると決めた決まり) ----------
def seed(rev, model):
    M = L.tree(rev, model) / "models" / model
    T = json.loads((M / "keyforms.targets.json").read_text())["landmarks"]
    F = {f["id"]: f for f in json.loads((ROOT / "docs/findings/findings.json").read_text())["findings"]}
    ok = lambda i: f"じゅん OK: 「{F[i].get('jun_ok') or F[i].get('status')}」"
    eyes = sorted({l["name"]: [l["layer"], l["p"][0], l["p"][1]] for l in T if l["layer"] in ("eyelash", "eyewhite") and not l.get("pin") and "反転" not in l["name"]}.values())
    nose = next([l["layer"], l["p"][0], l["p"][1]] for l in T if l["name"] == "鼻")
    S = ("tailL", "tailR", "sideL", "sideR")
    sway = "じゅんが比べ動画で揺れ「中」を選んだ(F20。実物の OK 待ち。F01 の「完璧！」は前の設定の時の物で見直し待ち)"
    items = [
        {"id": "F02-maxPx", "finding": "F02", "basis": ok("F02"), "what": "揺れの上限 maxPx(後ろ髪 tailL / tailR・横の房 sideL / sideR)",
         "measure": {"kind": "json", "file": "rig.json", "paths": [f"springs.{x}.maxPx" for x in S]}, "tol": 0},
        {"id": "F20-sway-config", "finding": "F20・F01", "basis": sway, "what": "揺れの設定(後ろ髪・横の房の hz・damping・gain・exp・headDrive.mix)",
         "measure": {"kind": "json", "file": "rig.json", "paths": [f"springs.{x}.{k}" for x in S for k in ("hz", "damping", "gain", "exp", "headDrive.mix")]}, "tol": 0},
        {"id": "F20-shake", "finding": "F20・F01・F04・F05", "basis": sway + "・F04 / F05 " + ok("F04"), "what": "首を左右に振って試す(1.4 秒で 1 往復)時の、振っている間の毛先の最大 px(揺れものごと)",
         "measure": {"kind": "qa", "check": "alive", "table": "(2) 首を左右に振って試す", "row": ["後"], "col": "振っている間", "idx": "all"}, "tol": 1.0, "rel": 0.2},
        {"id": "F20-settle", "finding": "F20・F01", "basis": sway, "what": "同じ振り方で、止めて 0.5〜3 秒の毛先の最大 px(揺れ残り)",
         "measure": {"kind": "qa", "check": "alive", "table": "(2) 首を左右に振って試す", "row": ["後"], "col": "止めて", "idx": "all"}, "tol": 1.0, "rel": 0.3},
        {"id": "F07-length", "finding": "F07", "basis": ok("F07") + "(首の長さ・色・付け根)", "what": "首の見える長さ = あごの先 − 襟の高さ px(正面・右・左・上)",
         "measure": {"kind": "qa", "check": "shape", "table": "(1) 首の見える長さ", "row": None, "rows": [["正面"], ["右(横 a)"], ["左(横 b)"], ["上"]], "col": "あい 後", "idx": 2}, "tol": 3},
        {"id": "F07-color", "finding": "F07", "basis": ok("F07"), "what": "首の絵の色(あごの下の影の G・影の下の肌の G)",
         "measure": {"kind": "qa", "check": "neck_art", "table": "検査", "rows": [["あごの下の影の G"], ["影の下の肌の G"]], "col": "今の絵", "idx": 0}, "tol": 5},
        {"id": "F07-base", "finding": "F07", "basis": ok("F07"), "what": "首の付け根の縁の線(線のある列の数。0 = 線なし)",
         "measure": {"kind": "qa", "check": "neck_art", "table": "検査", "row": ["付け根の縁の線(まわりより暗いへこみ。G)"], "col": "今の絵", "idx": 1}, "tol": 0},
        {"id": "F08-up", "finding": "F08", "basis": "決まり(F08 = じゅんの確認待ち。「0 で切らない」を守る。F18 の後に 0 に戻っていた)", "what": "上向きの垂れた後ろ髪の縦の動き px(y 440 首の高さ・600・900 毛先)",
         "measure": {"kind": "qa", "check": "shape", "table": "(3) 後ろ髪の絵の点の動き", "rows": [["440"], ["600"], ["900"]], "col": "上 後", "idx": 0}, "tol": 3},
        {"id": "F08-down", "finding": "F08", "basis": "決まり(F08 = じゅんの確認待ち)", "what": "下向きの垂れた後ろ髪の縦の動き px(y 440・600・900)",
         "measure": {"kind": "qa", "check": "shape", "table": "(3) 後ろ髪の絵の点の動き", "rows": [["440"], ["600"], ["900"]], "col": "下 後", "idx": 0}, "tol": 3},
        {"id": "F09-nose", "finding": "F09", "basis": ok("F09"), "what": "鼻の横の動き px(右 angleX +1・左 −1)",
         "measure": {"kind": "points", "points": [nose], "params": [{"angleX": 1}, {"angleX": -1}], "mode": "move", "axis": "x", "reduce": "all"}, "tol": 3},
        {"id": "F09-wrap", "finding": "F09", "basis": ok("F09"), "what": "鼻の回り込みの倍率(keyforms.src.json nose.wrap)",
         "measure": {"kind": "json", "file": "keyforms.src.json", "paths": ["nose.wrap"]}, "tol": 0},
        {"id": "F16-down", "finding": "F16", "basis": ok("F16") + "(右下・左下)", "what": f"右下・左下の目の点 {len(eyes)} 個の位置(まつ毛の箱・まぶたの線)",
         "measure": {"kind": "points", "points": eyes, "params": [{"angleX": 1, "angleY": -1}, {"angleX": -1, "angleY": -1}], "mode": "pos", "axis": "xy", "reduce": "all"}, "tol": 1.0},
        {"id": "F16-updown", "finding": "F16", "basis": "じゅん: 上下の目は「完璧かも」(note_ok。斜めを直す時に壊さない)", "what": f"上・下の目の点 {len(eyes)} 個の位置",
         "measure": {"kind": "points", "points": eyes, "params": [{"angleY": 1}, {"angleY": -1}], "mode": "pos", "axis": "xy", "reduce": "all"}, "tol": 1.0},
    ]
    return items


# ---------- 測る ----------
def get_path(d, path):
    """無い欄は None(設定が無い = 記録と違う、として崩れに数える)"""
    for k in path.split("."):
        if isinstance(d, list) and k.isdigit() and int(k) < len(d): d = d[int(k)]; continue      # 配列は番号で(例 auto.cameraGaze.px.0)
        if not isinstance(d, dict) or k not in d: return None
        d = d[k]
    return d


def measure_all(items, rev, model, log=print):
    """戻り = {id: 値(数か数のリスト。測れない時 None)}"""
    out = {}
    M = L.tree(rev, model) / "models" / model
    need = sorted({it["measure"]["check"] for it in items if it["measure"]["kind"] == "qa"})
    parsed = {}
    for c in need:
        log(f"  点検 {c} を {L.short(rev)} で流す", flush=True)
        parsed[c] = L.parse_tables(L.run_check(c, rev, model, log=log))
    for it in items:
        m = it["measure"]
        try:
            if m["kind"] == "json":
                j = json.loads((M / m["file"]).read_text()); out[it["id"]] = [None if get_path(j, p) is None else float(get_path(j, p)) for p in m["paths"]]
            elif m["kind"] == "qa":
                rows = m.get("rows") or [m["row"]]; v = []
                for r in rows:
                    x = L.find_cell(parsed[m["check"]], m["table"], r, m["col"], m.get("idx", 0))
                    if x is None: v = None; break
                    v += x if isinstance(x, list) else [x]
                out[it["id"]] = v
        except (KeyError, FileNotFoundError, StopIteration, TypeError):
            out[it["id"]] = None
    pts = [it for it in items if it["measure"]["kind"] == "points"]
    if pts:
        async def run():
            async with Page() as pg:
                with L.pinned(rev): await pg.puppet("gold")
                for it in pts:
                    m = it["measure"]; ps = m["params"] if isinstance(m["params"], list) else [m["params"]]; v = []
                    base = np.array(await pg.points("gold", m["points"], {}))[:, :2]
                    for p in ps:
                        g = np.array(await pg.points("gold", m["points"], p))[:, :2]
                        if m.get("mode") == "move": g = g - base
                        g = g[:, {"x": [0], "y": [1]}.get(m.get("axis", "xy"), [0, 1])]
                        v += [float(g.mean())] if m.get("reduce") == "mean" else [round(float(x), 2) for x in g.ravel()]
                    out[it["id"]] = v
        asyncio.run(run())
    return out


def compare(it, now):
    """戻り = (判定, いちばん外れた差, 許す幅)。判定 = "OK" / "崩れ" / "測れない" """
    old = it.get("value")
    if now is None or old is None: return "測れない", None, None
    if len(now) != len(old): return "測れない", None, None
    a, b = np.array(old, float), np.array([np.nan if x is None else x for x in now], float)
    allow = it.get("tol", 0) + it.get("rel", 0) * np.abs(a) + 1e-6
    over = np.where(np.isnan(b), np.inf, np.abs(b - a) - allow); i = int(np.argmax(over))
    if np.isnan(b[i]): return "崩れ", float("nan"), float(allow[i])
    return ("崩れ" if over[i] > 0 else "OK"), float(b[i] - a[i]), float(allow[i])


def fmt(v, n=6):
    if v is None: return "—"
    s = ", ".join("無い" if x is None else f"{x:g}" for x in v[:n]); return s + (f" …(全 {len(v)} 個)" if len(v) > n else "")


def load():
    return json.loads(GOLD.read_text()) if GOLD.exists() else None


def save(G):
    GOLD.write_text(json.dumps(G, ensure_ascii=False, indent=1) + "\n")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["record", "add", "check", "list"])
    ap.add_argument("--from", dest="rev_from")
    ap.add_argument("--rev")
    ap.add_argument("--model")
    ap.add_argument("--only")
    ap.add_argument("--id"); ap.add_argument("--finding"); ap.add_argument("--what"); ap.add_argument("--measure"); ap.add_argument("--basis", default="")
    ap.add_argument("--tol", type=float, default=0.0); ap.add_argument("--rel", type=float, default=0.0)
    ap.add_argument("--out", help="check: 結果の表を md に書く")
    a = ap.parse_args()
    G = load()
    model = a.model or (G or {}).get("model", kf_model.NAME); L.use_model(model)
    try:
        if a.cmd == "list":
            for it in (G or {}).get("items", []):
                print(f"- {it['id']}({it['finding']}): {it['what']}  記録 {fmt(it.get('value'))}・幅 ±{it.get('tol', 0)}" + (f" + {it['rel']}×|値|" if it.get("rel") else "") + f"・{it['recorded']['rev']}")
            return
        if a.cmd in ("record", "add"):
            if not a.rev_from: raise SystemExit("--from <版> が要る")
            if G is None:
                G = {"_doc": "じゅんが OK した所(と守る決まり)の数字。tools/kf_golden.py record / add で書き、check --rev <版> で崩れを見る。value = 記録した版で測った値、"
                             "tol = 許す幅(+ rel × |value|)。measure の書き方は kf_golden.py の先頭", "model": model, "items": seed(a.rev_from, model)}
                print(f"golden.json が無いので、最初の項目 {len(G['items'])} 個を作った")
            if a.cmd == "add":
                if not (a.id and a.finding and a.what and a.measure): raise SystemExit("add には --id --finding --what --measure が要る")
                G["items"] = [it for it in G["items"] if it["id"] != a.id] + [{"id": a.id, "finding": a.finding, "basis": a.basis, "what": a.what, "measure": json.loads(a.measure), "tol": a.tol, "rel": a.rel}]
                only = {a.id}
            else:
                only = set(a.only.split(",")) if a.only else None
            todo = [it for it in G["items"] if only is None or it["id"] in only]
            vals = measure_all(todo, a.rev_from, model)
            rec = {"rev": L.short(a.rev_from), "subject": L.subject(a.rev_from), "date": str(datetime.date.today())}
            for it in todo:
                if vals[it["id"]] is None: print(f"! {it['id']}: 測れない(記録しない)"); continue
                it["value"] = vals[it["id"]]; it["recorded"] = rec
                print(f"- {it['id']}: {fmt(it['value'])}")
            save(G); print("書いた:", GOLD); return
        # check
        if G is None: raise SystemExit("golden.json が無い。先に record --from <版>")
        rev = a.rev or "HEAD"
        items = [it for it in G["items"] if "value" in it and (not a.only or it["id"] in a.only.split(","))]
        vals = measure_all(items, rev, model)
        lines = [f"OK の守り: {L.short(rev)}({L.subject(rev)[:60]})を golden.json の記録と比べた\n",
                 "| 判定 | 項目 | 台帳 | 何の数字 | 記録(版) | 今 | いちばん外れた差 / 許す幅 |", "|---|---|---|---|---|---|---|"]
        bad, unk = [], []
        for it in items:
            j, d, al = compare(it, vals[it["id"]])
            if j == "崩れ": bad.append(it)
            if j == "測れない": unk.append(it)
            lines.append(f"| {'**崩れ**' if j == '崩れ' else j} | {it['id']} | {it['finding']} | {it['what']} | {fmt(it['value'])}({it['recorded']['rev']}) | {fmt(vals[it['id']])} | "
                         + (("欄が無い" if d != d else f"{d:+.2f}") + f" / {al:.2f}" if d is not None else "—") + " |")
        lines.append("")
        lines.append(f"崩れ {len(bad)} 個" + (": " + "・".join(f"{it['id']}({it['finding']}。{it['basis'][:40]})" for it in bad) if bad else "") + f"・測れない {len(unk)} 個・OK {len(items) - len(bad) - len(unk)} 個")
        txt = "\n".join(lines); print(txt)
        if a.out: Path(a.out).parent.mkdir(parents=True, exist_ok=True); Path(a.out).write_text(txt + "\n"); print("書いた:", a.out)
        sys.exit(1 if bad else 2 if unk else 0)
    finally:
        L.cleanup()


if __name__ == "__main__":
    main()
