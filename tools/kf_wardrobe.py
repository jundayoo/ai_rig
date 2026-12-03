"""髪型と服を別々に選ぶ(台帳 F75。runtime/wardrobe.js・models/wardrobe.json)の点検。

  R tools/kf_wardrobe.py same                  # 今あるモデルを「服のモデル + 別のモデルの髪」で作り直して、元のモデルと画素が同じか(9 姿)
  R tools/kf_wardrobe.py combos                # 全部の組(服 4 × 髪 5 のうち、今あるモデルに無い 12 組)の、組み合わせの中身(層・描く順・設定)と、すき間・はみ出しの px
  R tools/kf_wardrobe.py shots --out <場所>     # 服 4 × 髪 5 の一覧の絵(姿ごとに 1 枚)と、首まわりの 4 倍(緑の地)
  R tools/kf_wardrobe.py check                 # same + combos(健診 kf_health.py が呼ぶ)
  R tools/kf_wardrobe.py selftest              # runtime/wardrobe.js をわざと壊して(4 通り)、check が外れを出すか

R = uv run -q --with websockets --with pillow --with numpy python(kf_cdp と同じ Chrome・サーバーを使う)

same の組: 髪だけ違う 2 つのモデル(服の絵と設定が同じ)の片方の服に、もう片方の髪を付ける = もう片方そのもの、になるはず。
  ai8 + ai6 の髪 = ai6・ai6 + ai8 の髪 = ai8・ai5 + ai4 の髪 = ai4・ai4 + ai5 の髪 = ai5・ai9 + ai6 の髪 = ai9・ai7 + ai6 の髪 = ai7・ai10 + ai5 の髪 = ai5・ai5 + ai10 の髪 = ai10(サンタの鈴はリボンを持って来ない・帽子の下を削る)
  外れ = 1 姿でも、不透明度をかけた色で 4 階調より大きい差の画素がある(帽子の下を削る絵はキャンバスで作るので、ほぼ透明な所の色の丸めが違う)
combos の中身の点検(ブラウザの組み合わせの結果を、この道具が models/ のファイルから別に組んだ答えと比べる):
  髪の層 = 髪のモデルの髪の層(服の drop を除く)・髪でない層 = 服のモデルの層を同じ順・後ろ髪は服(topwear)より先に描く・髪の層の並びは髪のモデルと同じ・
  髪の層の設定 / デフォーマの子 / ばね = 髪のモデルの物・服の層のばねは残る・手を顔の前に出す時の描く場所(armFx.frontAfter)の層が全部ある・顔の絵は髪のモデルの物
combos の知らせ(合否にしない。見る場所の候補): 髪が新しく見える = 髪のモデルでは服に隠れていた髪が見える px・服が新しく見える = 服のモデルでは髪に隠れていた服や肌が見える px(絵の無い・汚れた所が出やすい)
combos のすき間・はみ出し: 組の絵の不透明な所と、「服のモデルの髪でない層だけ」∪「髪のモデルの髪の層だけ」の不透明な所を比べる(9 姿)。
  すき間 = 答えは不透明なのに組の絵が透明(> 0.5 と < 0.05)・はみ出し = その逆。外れ = 1 姿でも LIMIT px より多い
"""
import argparse, asyncio, io, json, sys
from pathlib import Path

import numpy as np
from PIL import Image

import kf_cdp
from kf_cdp import Page, ROOT

W = json.loads((ROOT / "models/wardrobe.json").read_text())
HAIR = W["hairLayers"]
POSES = [("正面", {}), ("首 右", {"angleX": 1}), ("首 左", {"angleX": -1}), ("首 上", {"angleY": 1}), ("首 下", {"angleY": -1}),
         ("かしげ", {"angleZ": 1}), ("体 右", {"bodyX": 1}), ("体 左", {"bodyX": -1}), ("首と体 右", {"angleX": 1, "bodyX": 1})]
SAME = [("ai8", "ai6", "ai6"), ("ai6", "ai8", "ai8"), ("ai5", "ai4", "ai4"), ("ai4", "ai5", "ai5"), ("ai9", "ai6", "ai9"), ("ai7", "ai6", "ai7"), ("ai10", "ai5", "ai5"), ("ai5", "ai10", "ai10")]
TOL = 4          # same: 階調(GPU の丸めで、まれに 1 画素が 3 階調ずれる)
LIMIT = 150      # combos: すき間・はみ出しの px(1 姿。今は最大 72 = T シャツの体の格子に付いた後ろ髪)
CUTMAX = 20      # combos: 帽子の下を削る所(印の不透明 > 0.5)に残る後ろ髪の px(正面)


def combos():
    """(服, 髪, 服のモデル C, 髪のモデル H)。今あるモデルの組は除く(そのモデルを開くので、組み合わせを通らない)"""
    have = {tuple(v) for v in W["models"].values()}
    return [(c, h, W["clothes"][c]["model"], W["hair"][h]["model"]) for c in W["clothes"] for h in W["hair"] if (c, h) not in have]


def jl(m, f):
    return json.loads((ROOT / "models" / m / f).read_text())


def expect(C, H):
    """組み合わせの答え(ファイルから)。runtime/wardrobe.js とは別に組む"""
    cm, cr, hm, hr = jl(C, "model.json"), jl(C, "rig.json"), jl(H, "model.json"), jl(H, "rig.json")
    cc, hc = jl(C, cr["cubism"]), jl(H, hr["cubism"])
    drop = set(cr.get("hairSwap", {}).get("drop", []))
    hh = [l["name"] for l in hm["layers"] if l["name"] in HAIR and l["name"] not in drop]
    return dict(cm=cm, cr=cr, hm=hm, hr=hr, cc=cc, hc=hc, hair=hh, rest=[l["name"] for l in cm["layers"] if l["name"] not in HAIR])


def sprs(cfg):
    cfg = cfg or {}; mx = cfg.get("springMix") or {}
    return [s for s in (cfg.get("spring"), mx.get("left"), mx.get("right")) if s]


def struct_errors(C, H, got):
    """got = ブラウザの mixHair の結果 { names, files, layers, springs, parts, frontAfter, roles, cut }"""
    E = expect(C, H); err = []
    names = got["names"]
    hair_got = [n for n in names if n in HAIR]
    if hair_got != E["hair"]: err.append(f"髪の層の並び {hair_got} ≠ 髪のモデル {E['hair']}")
    rest_got = [n for n in names if n not in HAIR]
    if rest_got != E["rest"]: err.append("髪でない層が服のモデルと違う(数 %d → %d)" % (len(E["rest"]), len(rest_got)))
    if "topwear" in names and "back hair" in names and names.index("back hair") > names.index("topwear"): err.append("後ろ髪が服より後(服の前に出る)")
    hf = {l["name"]: l["file"] for l in E["hm"]["layers"]}
    for n in E["hair"]:
        if not got["files"].get(n, "").endswith(f"../{H}/" + hf[n]): err.append(f"{n} の絵が髪のモデルの物でない({got['files'].get(n)})")
        if got["layers"].get(n) != E["hr"]["layers"].get(n): err.append(f"{n} の設定が髪のモデルと違う")
        if got["parts"].get(n) != E["hc"]["parts"].get(n): err.append(f"{n} のデフォーマの子が髪のモデルと違う")
        for s in sprs(E["hr"]["layers"].get(n)):
            if got["springs"].get(s) != E["hr"]["springs"].get(s): err.append(f"ばね {s}({n})が髪のモデルと違う")
    for n, cfg in E["cr"]["layers"].items():
        if n in HAIR: continue
        for s in sprs(cfg):
            if s not in got["springs"]: err.append(f"服の層 {n} のばね {s} が無い")
    for r in ("backHair", "frontHair", "frontLong"):
        if got["roles"].get(r) != E["hr"]["roles"].get(r): err.append(f"役 {r} が髪のモデルと違う")
    for n in got["frontAfter"] or []:
        if n not in names: err.append(f"armFx.frontAfter の {n} が無い")
    cut = E["cr"].get("hairSwap", {}).get("cut")
    if cut and cut["layer"] in E["hair"] and not got["cut"]: err.append("帽子の下を削る印(hairSwap.cut)が効いていない")
    return err


JS_MIX = ("(async()=>{" + "__MOD__" + "const get=(u)=>fetch(u,{cache:'no-store'}).then(r=>r.json());const B=__B__;"
          "const rig=await get(B+'rig.json');const model=await get(B+'model.json');rig.cubism=await get(B+rig.cubism);"
          "const X=await m.loadHair(B,__H__,model,rig,get);"
          "return {names:X.model.layers.map(l=>l.name),files:Object.fromEntries(X.model.layers.map(l=>[l.name,l.file])),layers:X.rig.layers,springs:X.rig.springs||{},"
          "parts:X.rig.cubism.parts,frontAfter:X.rig.armFx&&X.rig.armFx.frontAfter,roles:X.rig.roles,cut:X.cut}})()")


async def mixed(pg, C, H):
    js = JS_MIX.replace("__MOD__", kf_cdp.module_js(lambda f: kf_cdp.read_src(f))).replace("__B__", json.dumps(f"models/{C}/")).replace("__H__", json.dumps(f"models/{H}/"))
    return await pg.ev(js)


def arr(im):
    return np.asarray(im.convert("RGBA"), np.int16)


def pm(im):
    """不透明度をかけた色(ほぼ透明な画素の色の丸めの違いを数えない)"""
    a = np.asarray(im.convert("RGBA"), np.float32)
    return np.round(np.concatenate([a[..., :3] * a[..., 3:] / 255, a[..., 3:]], -1)).astype(np.int16)


async def shots(pg, key, only=None, hide=None):
    """9 姿の絵。only = その層だけ見せる / hide = その層を隠す"""
    pre = "for(const L of p.layers)if(L.meta.__o!==undefined)L.meta.opacity=L.meta.__o;"      # 前に隠した層を戻す
    if only is not None or hide is not None:
        sel = json.dumps(sorted(only if only is not None else hide))
        pre = (f"const S=new Set({sel});for(const L of p.layers){{if(L.meta.__o===undefined)L.meta.__o=L.meta.opacity??1;"
               f"L.meta.opacity={'S.has(L.name)' if only is not None else '!S.has(L.name)'}?L.meta.__o:0}}")
    out = []
    for _, v in POSES:
        await pg.pose(key, v, pre=pre)
        out.append(await pg.shot(key, bg=(0, 0, 0, 0)))
    return out


async def run_same(pg, log):
    bad = 0
    log(f"今あるモデルを作り直す({len(POSES)} 姿。外れ = {TOL} 階調より大きい差の画素がある)")
    log("| 服のモデル | 髪のモデル | 答え | 差の最大(階調) | 差のある画素(最大の姿) | 判定 |")
    log("|---|---|---|---|---|---|")
    for C, H, M in SAME:
        try:
            await pg.puppet("wdA", model=C, hair=H); await pg.puppet("wdB", model=M, hair="")
            A, B = await shots(pg, "wdA"), await shots(pg, "wdB")
        except Exception as e:      # 組み合わせのパペットが落ちた = 外れ(残りは流す)
            bad += 1; log(f"| {C} | {H} | {M} | — | — | ← 外れ(落ちた: {str(e)[:120]}) |"); continue
        mx = 0; npx = 0
        for a, b in zip(A, B):
            d = np.abs(pm(a) - pm(b)).max(-1); mx = max(mx, int(d.max())); npx = max(npx, int((d > TOL).sum()))
        ok = npx == 0; bad += not ok
        log(f"| {C} | {H} | {M} | {mx} | {npx} | {'OK' if ok else '← 外れ'} |")
    return bad


def worst(vals):
    """[(px, 姿の名前)] の最大(同じ数なら先の姿)"""
    return max(vals, key=lambda t: t[0])


async def run_combos(pg, log):
    bad = 0
    log(f"\n組み合わせ({len(combos())} 組・{len(POSES)} 姿。外れ = 中身の点検の外れ・すき間かはみ出しが 1 姿で {LIMIT} px より多い・帽子の下を削る所に後ろ髪が {CUTMAX} px より多い)")
    log("| 服 | 髪 | C + H | 中身の点検 | すき間 px | はみ出し px | 帽子の下の後ろ髪 px | 髪が新しく見える px(知らせ) | 服が新しく見える px(知らせ) | 判定 |")
    log("|---|---|---|---|---|---|---|---|---|---|")
    for c, h, C, H in combos():
        try:
            bad += await one_combo(pg, log, c, h, C, H)
        except Exception as e:
            bad += 1; log(f"| {W['clothes'][c]['label']} | {W['hair'][h]['label']} | {C} + {H} | ← 外れ(落ちた: {str(e)[:120]}) |||||||")
    return bad


async def one_combo(pg, log, c, h, C, H):
    if True:
        got = await mixed(pg, C, H)
        err = struct_errors(C, H, got)
        E = expect(C, H)
        await pg.puppet("wdX", model=C, hair=H); X = await shots(pg, "wdX"); Xb = await shots(pg, "wdX", only={"back hair"})
        await pg.puppet("wdC", model=C, hair=""); Cn = await shots(pg, "wdC", hide=set(HAIR)); Cf = await shots(pg, "wdC")
        await pg.puppet("wdH", model=H, hair=""); Hh = await shots(pg, "wdH", only=set(E["hair"])); Hf = await shots(pg, "wdH"); Hn = await shots(pg, "wdH", hide=set(HAIR))
        cut = E["cr"].get("hairSwap", {}).get("cut")
        cutm = None
        if cut:
            mk = np.asarray(Image.open(ROOT / "models" / C / cut["mask"]).convert("RGBA"))[..., 3] > 128
            cutm = np.zeros((960, 960), bool); y0, x0 = cut["y"], cut["x"]
            cutm[y0:y0 + mk.shape[0], x0:x0 + mk.shape[1]] = mk[:960 - y0, :960 - x0]
        gaps, overs, rev, cuts, crev = [], [], [], [], []
        for (pn, _), x, a, b, xb, hf, hn, cf in zip(POSES, X, Cn, Hh, Xb, Hf, Hn, Cf):
            ax = arr(x)[..., 3] / 255; ex = np.maximum(arr(a)[..., 3], arr(b)[..., 3]) / 255
            if cutm is not None: ex[cutm] = ax[cutm]           # 帽子の下を削った所は、すき間に数えない(わざと消した。下の列で別に見る)
            gaps.append((int(((ex > 0.5) & (ax < 0.05)).sum()), pn)); overs.append((int(((ax > 0.5) & (ex < 0.05)).sum()), pn))
            seen = np.abs(pm(x) - pm(a)).max(-1) > 8; seenH = np.abs(pm(hf) - pm(hn)).max(-1) > 8
            rev.append((int((seen & ~seenH).sum()), pn))
            cl = (arr(a)[..., 3] > 200) & ~seen; clC = ~(np.abs(pm(cf) - pm(a)).max(-1) > 8)
            crev.append((int((cl & ~clC).sum()), pn))      # 服のモデルでは髪に隠れていた服(や肌)が、この髪では見える
            if cutm is not None and pn == "正面": cuts.append((int(((arr(xb)[..., 3] > 128) & cutm).sum()), pn))
        g, o, r, cr = worst(gaps), worst(overs), worst(rev), worst(crev)
        cu = worst(cuts) if cuts else None
        ok = not err and g[0] <= LIMIT and o[0] <= LIMIT and (cu is None or cu[0] <= CUTMAX)
        log(f"| {W['clothes'][c]['label']} | {W['hair'][h]['label']} | {C} + {H} | {'OK' if not err else '; '.join(err)[:160]} | {g[0]}({g[1]}) | {o[0]}({o[1]}) | "
            f"{'—' if cu is None else cu[0]} | {r[0]}({r[1]}) | {cr[0]}({cr[1]}) | {'OK' if ok else '← 外れ'} |")
        return 0 if ok else 1


async def all_shots(out):
    """一覧の絵: 服 4 × 髪 5(今あるモデルの組はそのモデル)の、姿ごとの 1 枚と、首まわりの 4 倍"""
    out = Path(out); out.mkdir(parents=True, exist_ok=True)
    have = {tuple(v): k for k, v in W["models"].items()}
    cl, hl = list(W["clothes"]), list(W["hair"])
    async with Page() as pg:
        grid = {}
        for c in cl:
            for h in hl:
                if (c, h) in have: await pg.puppet("wdS", model=have[(c, h)], hair="")
                else: await pg.puppet("wdS", model=W["clothes"][c]["model"], hair=W["hair"][h]["model"])
                grid[(c, h)] = await shots(pg, "wdS")
        for i, (pn, _) in enumerate(POSES):
            S = 300
            im = Image.new("RGB", (S * len(hl), S * len(cl)), (230, 230, 230))
            for r, c in enumerate(cl):
                for k, h in enumerate(hl):
                    t = Image.new("RGBA", grid[(c, h)][i].size, (230, 230, 230, 255)); t.alpha_composite(grid[(c, h)][i].convert("RGBA"))
                    im.paste(t.convert("RGB").resize((S, S), Image.LANCZOS), (k * S, r * S))
            im.save(out / f"sheet_{i:02d}.png")
            # 首まわり(キャンバスの 330,330 から 300×220)を 4 倍
            nb = Image.new("RGB", (300 * 4 * len(hl) // 2, 220 * 4 * len(cl) // 2), (230, 230, 230))
            for r, c in enumerate(cl):
                for k, h in enumerate(hl):
                    t = Image.new("RGBA", grid[(c, h)][i].size, (0, 177, 64, 255)); t.alpha_composite(grid[(c, h)][i].convert("RGBA"))
                    nb.paste(t.convert("RGB").crop((330, 330, 630, 550)).resize((600, 440), Image.NEAREST), (k * 600, r * 440))
            nb.save(out / f"neck_{i:02d}.png")
        (out / "poses.txt").write_text("\n".join(f"{i:02d} {pn} {json.dumps(v)}" for i, (pn, v) in enumerate(POSES)) + "\n行 = 服 " + " / ".join(W["clothes"][c]["label"] for c in cl) + "・列 = 髪 " + " / ".join(W["hair"][h]["label"] for h in hl) + "\n")
        print("書いた:", out)


async def main_check(which):
    lines = []
    log = lambda s: (print(s), lines.append(s))
    bad = 0
    async with Page() as pg:
        if which in ("same", "check"): bad += await run_same(pg, log)
        if which in ("combos", "check"): bad += await run_combos(pg, log)
    log(f"\n髪と服の組み合わせ: 外れ {bad} 個")
    return bad


BREAKS = [
    ("デフォーマの子を持って来ない", "for (const n of hNames) { if (hr.cubism.parts[n]) rig.cubism.parts[n] = clone(hr.cubism.parts[n]); else delete rig.cubism.parts[n]; }", ""),
    ("後ろ髪を服の後に描く", "  model.layers = list;\n", "  { const bi = list.findIndex((l) => l.name === 'back hair'); if (bi >= 0) list.push(list.splice(bi, 1)[0]); }\n  model.layers = list;\n"),
    ("帽子の下を削らない", "const cut = swap.cut && hNames.has(swap.cut.layer) ? { ...swap.cut } : null;", "const cut = null;"),
    ("髪のばねを持って来ない", "rig.springs[s] = clone(hr.springs[s]);", "void s;"),
]


def selftest():
    """runtime/wardrobe.js を、読み込む時だけわざと壊して(ファイルは書き換えない)check を流す。全部で外れが出れば OK"""
    src = (ROOT / "runtime/wardrobe.js").read_text()
    orig = kf_cdp.read_src
    res = []
    for name, a, b in BREAKS:
        assert a in src, f"壊す所が見つからない: {name}"
        kf_cdp.read_src = lambda f, a=a, b=b: src.replace(a, b, 1) if f == "runtime/wardrobe.js" else orig(f)
        print(f"\n===== わざと壊す: {name}")
        n = asyncio.run(main_check("check"))
        res.append((name, n))
    kf_cdp.read_src = orig
    print("\n| 壊し方 | 外れの数 | 判定 |\n|---|---|---|")
    for name, n in res: print(f"| {name} | {n} | {'OK(外れが出た)' if n else '← 見逃し'} |")
    miss = sum(1 for _, n in res if not n)
    print(f"\n点検の試し: 壊し方 {len(res)} 通り・見逃し {miss}")
    return 1 if miss else 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("cmd", choices=["same", "combos", "check", "selftest", "shots"]); ap.add_argument("--out")
    a = ap.parse_args()
    if a.cmd == "selftest": sys.exit(selftest())
    if a.cmd == "shots": asyncio.run(all_shots(a.out or "wardrobe_shots")); sys.exit(0)
    sys.exit(1 if asyncio.run(main_check(a.cmd)) else 0)
