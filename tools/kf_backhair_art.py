#!/usr/bin/env python3
"""後ろ髪の絵の「隠れていた所の影」を消す(layers/<後ろ髪>.orig.png → layers/<後ろ髪>.png)。

決まり(docs/rigging_rules.md・F22): 隠れていた後ろ髪は影にしない。
  正面では顔・前髪・横の房・服に隠れていて、首を振ると見えてくる後ろ髪の所が、まわりの見えている後ろ髪より暗い(影の色)と、
  横の房と後ろ髪の間に「すき間」があるように見える(じゅん「ここ影になってるやん？そこを影にしなければ違和感ないかもね」)。
やること:
  1. 見える所のマスクを測る: 画面に出さないパペットで、後ろ髪以外を描いた絵の不透明な所(= 後ろ髪を隠す物)を、向きごとに撮る。
     後ろ髪の絵の画素がその向きで描かれる位置が、隠す物の外なら「見える」。正面で見える所 = front、向き(上下左右・斜め・途中・追従の角・かしげ)のどれかで見える所 = any
  2. 見えてくる所(any を grow px 広げた所 − front)だけ、色のゆるやかな成分(blur px でならした色)を、まわりの front の所のゆるやかな色(reach px で広げた物)に合わせる。
     lift があると、目標を「正面で見えている後ろ髪全体の真ん中の色」へその割合だけ寄せる(じゅん「もっと明るくしてもいいかな」)。
     画素 = 元の色 + (目標のゆるやかな色 − 元のゆるやかな色)(足し算の底上げ)。目標は、同じ高さのすぐ隣の見えている髪から(横に reach・縦に reachY)。細い髪の線の模様(細かい成分)はそのまま残る。正面で見えている画素は 1 つも変えない
  3. side があると、直す所を「顔の横の帯」だけに絞る(顔の肌の輪郭の左右の外側・目の上 〜 あごの高さ。顔の上・首の後ろ・髪の内側は元の絵のまま。じゅん「横だけでええんよ」)。
     blur を大きく取ると、髪の束の明暗(blur より細かい濃淡)が残り、全体の明るさだけ上がる。feather で縁をなだらかにする(硬い縁は階段に見える)
設定は models/<キャラ>/keyforms.src.json の backHairArt(幅と割合だけ。色そのものは絵から測る)。元の絵は .orig.png に残す。何度かけても同じ結果。

使い方(~/dev/tools/ai_rig で。CDP 9477 の Chrome が要る):
  uv run -q --with websockets --with pillow --with numpy --with scipy python tools/kf_backhair_art.py measure   # 見えてくる所の広さと明るさ(元の絵)
  uv run -q --with websockets --with pillow --with numpy --with scipy python tools/kf_backhair_art.py apply     # 作り直して表を出す
  uv run -q --with websockets --with pillow --with numpy --with scipy python tools/kf_backhair_art.py check     # 今の絵が決まりを守っているか(破れていたら終了コード 1)
  … check --before <git の版> で、その版の絵と形での数も並べる。--mask <png> で 見える所のマスクの絵(緑 = 正面で見える・赤 = 見えてくる所)
"""
import argparse, asyncio, base64, io, json, shutil, subprocess, sys
from pathlib import Path
import kf_model
import numpy as np
from PIL import Image
from scipy import ndimage as ndi

sys.path.insert(0, str(Path(__file__).parent))
from kf_cdp import Page, ROOT

MODEL = kf_model.DIR
DEF = {"layer": "back hair", "reachY": None, "side": None, "lift": 0, "grow": 6, "blur": 10, "reach": 28, "gain": [0.85, 1.6], "feather": 2.5, "dark": 0.9, "tol": 0.03}


def cfg():
    src = json.load(open(MODEL / "keyforms.src.json")); model = json.load(open(MODEL / "model.json")); rig = json.load(open(MODEL / "rig.json"))
    return src, model, rig, {**DEF, **src.get("backHairArt", {})}


def poses(rig):
    """見える所を測る向き: 上下左右・斜め(±1)・その途中(±0.5)・マウス追従の角(かしげつき)・かしげだけ"""
    T = rig["auto"]["follow"].get("tilt", {"base": 0.25, "up": 0}); out = [("正面", {})]
    name = {(1, 0): "右", (-1, 0): "左", (0, 1): "上", (0, -1): "下", (1, 1): "右上", (-1, 1): "左上", (1, -1): "右下", (-1, -1): "左下"}
    for (x, y), n in name.items():
        out.append((n, {"angleX": x, "angleY": y})); out.append((n + " 途中", {"angleX": x * 0.5, "angleY": y * 0.5}))
        if x: out.append((n + " 追従の角", {"angleX": x, "angleY": y, "angleZ": -x * (T["base"] + T["up"] * max(y, 0))}))
    out += [("かしげ +1", {"angleZ": 1}), ("かしげ −1", {"angleZ": -1})]
    return out


async def masks(pg, key, layer, P):
    """向きごとの、後ろ髪の絵の画素が見えるか(絵の大きさの bool)"""
    js = ("(()=>{const p=window.__kfq[%s],L=p.byName[%s],m=L.meta,W=m.w,H=m.h;p.clearColor=[0,0,0,0];p.resize(p.H);const gl=p.gl,cw=p.canvas.width,ch=p.canvas.height;"
          "const buf=new Uint8Array(cw*ch*4),out=[0,0];m.visible=false;p.render();gl.readPixels(0,0,cw,ch,gl.RGBA,gl.UNSIGNED_BYTE,buf);m.visible=true;"
          "const S=p._frameState(p.values),k=new Uint8Array(W*H);for(let y=0;y<H;y++)for(let x=0;x<W;x++){p._deformPoint(m.x+x+.5,m.y+y+.5,L.cfg,S,out);"
          "const sx=Math.floor(out[0]*cw/p.W),sy=Math.floor(out[1]*ch/p.H);k[y*W+x]=(sx<0||sy<0||sx>=cw||sy>=ch)?0:(buf[((ch-1-sy)*cw+sx)*4+3]<128?1:0)}"
          "let s='';for(let i=0;i<k.length;i+=8){let b=0;for(let j=0;j<8&&i+j<k.length;j++)b|=k[i+j]<<j;s+=String.fromCharCode(b)}return [W,H,btoa(s)]})()") % (json.dumps(key), json.dumps(layer))
    out = {}
    for name, v in P:
        await pg.pose(key, v); W, H, b = await pg.ev(js)
        out[name] = np.unpackbits(np.frombuffer(base64.b64decode(b), np.uint8), bitorder="little")[:W * H].reshape(H, W).astype(bool)
    return out


def rgba(src): return np.asarray(Image.open(src).convert("RGBA")).astype(float)


def low(img, m, sigma):
    """m の所だけでならした色(ゆるやかな成分)と、その重み"""
    w = ndi.gaussian_filter(m.astype(float), sigma)
    c = np.stack([ndi.gaussian_filter(img[..., k] * m, sigma) for k in range(3)], -1) / np.maximum(w, 1e-6)[..., None]
    return c, w


def side_band(shape, c, weight=False):
    """顔の横の帯(後ろ髪の絵の座標の bool): 顔の絵の肌の輪郭の左右の外側で、高さは 目の上の端 + side.top × 目の高さ 〜 あごの先 + side.bottom × 目の高さ。
    顔の上・首の後ろ・髪の内側は入らない(じゅん「横だけでええんよ」)。目とあごは、まつ毛の絵の箱と顔の絵の下の端から(キャラに依らない)"""
    model = json.load(open(MODEL / "model.json")); L = {l["name"]: l for l in model["layers"]}; S = c["side"]
    bh, fc, ey = L[c["layer"]], L[S.get("face", "face")], L[S.get("eye", "eyelash")]
    fa = np.asarray(Image.open(MODEL / fc["file"]).convert("RGBA").resize((fc["w"], fc["h"])))[..., 3] > 128
    y0 = ey["y"] + S.get("top", -1.0) * ey["h"]; y1 = fc["y"] + fc["h"] + S.get("bottom", 0.0) * ey["h"]
    out = np.zeros(shape, float if weight else bool); xs = np.arange(shape[1]) + bh["x"]; fade = max(1e-6, S.get("fade", 0) * ey["h"])
    for j in range(shape[0]):
        y = j + bh["y"]; r = int(round(y - fc["y"]))
        if not (y0 <= y <= y1) or not (0 <= r < fa.shape[0]) or not fa[r].any(): continue
        cols = np.nonzero(fa[r])[0]; m = (xs < fc["x"] + cols.min()) | (xs > fc["x"] + cols.max())
        # fade: 帯の上下の端から 目の高さ × fade の間で、塗る強さを 0 → 1 に(端に横一文字の境目を作らない・下の方まで塗りすぎない)
        if S.get("_rows"): m = np.ones(shape[1], bool)          # 高さの帯だけ(横は切らない)
        t = min(1.0, (y - y0) / fade, (y1 - y) / fade); out[j] = m * (t * t * (3 - 2 * t)) if weight else m
    return out


def plan(a, M, c):
    """見えてくる所 N・目標のゆるやかな色 T・元のゆるやかな色 B"""
    op = a[..., 3] > 128; front = M["正面"] & op
    any_ = np.zeros_like(front)
    for k, v in M.items(): any_ |= v
    N = ndi.binary_dilation(any_ & op, structure=np.ones((3, 3), bool), iterations=int(c["grow"])) & op & ~front
    if c.get("side"): N &= side_band(a.shape[:2], c)
    # 元のゆるやかな色は、隠れている所だけでならす(見えている明るい髪を混ぜると、境目のすぐ内側で底上げが足りず段差が残る)
    Ball, _ = low(a, op, c["blur"]); B, wb = low(a, op & ~front, c["blur"]); B = np.where((wb > 0.05)[..., None], B, Ball)
    # 目標の色は、同じ高さのすぐ隣の見えている髪から取る: 横に reach・縦に reachY でならす(髪の筋は縦に流れるので、横の隣 = 同じ筋の続きの明るさ)
    # スポイト: 見えている髪そのものの色(元の絵)を、正面で見えている画素だけから取って広げる(隠れている所の暗い色を混ぜない)
    ry, rx = c.get("reachY") or c["reach"], c["reach"]
    T1, w1 = low(a, front, (ry, rx)); T2, w2 = low(a, front, (ry * 4, rx * 4)); lit = np.median(a[front][:, :3], 0)
    # すぐ隣に見えている髪がある所は近くの色(スポイト)、遠い所は広く取った色へ、切れ目なくつなぐ(急に別の色へ切り替えると段差になる)
    t1 = np.clip(w1 / 0.2, 0, 1)[..., None]; t2 = np.clip(w2 / 0.05, 0, 1)[..., None]
    T = t1 * T1 + (1 - t1) * (t2 * T2 + (1 - t2) * lit); w = w1
    T = T + (lit - T) * c.get("lift", 0)                 # lift: 目標を、正面で見えている後ろ髪全体の真ん中の色へ寄せる割合(1 = まわりに関係なくその色)
    return op, front, any_ & op, N, B, T


def recolor(a, M, c):
    """影を消す。side がある時: 顔の横の高さの帯(上下はなだらかに 0 へ)の中で、色のゆるやかな成分が「すぐ隣の見えている髪の色」より暗い分だけ、足し算で底上げする。
    範囲を前の層(顔・首)の輪郭で切らない(切ると、横を向いた時に顔の形の色の島が見える。じゅん「正面で見えてないところだけ塗ってあるからおかしいのよ」)。
    顔の裏(どの向きでも見えない所)まで一緒に明るくなるが、見えないので構わない。正面で見えている髪は、もともと目標の色に近いのでほとんど変わらない(変わった量は check が測る)"""
    op, front, any_, N, B, T = plan(a, M, c)
    if c.get("side"):
        Ball, _ = low(a, op, c["blur"])
        rows = side_band(a.shape[:2], {**c, "side": {**c["side"], "_rows": True}}, weight=True)
        w = ndi.gaussian_filter(rows, 2) * op
        add = np.clip(T - Ball, 0, (c["gain"][1] - 1) * Ball)                      # 明るくするだけ(暗くはしない)
    else:
        add = np.clip(T - B, (c["gain"][0] - 1) * B, (c["gain"][1] - 1) * B)
        w = ndi.gaussian_filter(N.astype(float), c["feather"]) * (~front) * op
    out = a.copy(); out[..., :3] = np.clip(a[..., :3] + add * w[..., None], 0, 255)
    return out


LUM = lambda x: x[..., 0] * 0.299 + x[..., 1] * 0.587 + x[..., 2] * 0.114


def dark_counts(img, ref, M, c):
    """向きごとの「すき間に見える暗い画素」= その向きで見えていて、正面では隠れていて、まわりの見えている後ろ髪(元の絵で測った目標 T)の dark 倍より暗い画素。
    細い髪の線は数えない(4px でならした明るさで比べる)"""
    op, front, any_, N, B, T = plan(ref, M, {**c, "lift": 0})      # 比べる相手は、まわりの見えている後ろ髪(lift で持ち上げる前の色)
    l, _ = low(img, op, 4); dark = LUM(l) < c["dark"] * LUM(T)
    band = side_band(img.shape[:2], c) if c.get("side") else np.ones_like(op)
    return {k: (int((v & op & ~front & dark & band).sum()), int((v & op & ~front & band).sum())) for k, v in M.items() if k != "正面"}, (op, front, any_, N, B, T)


def paint_quality(img, base, front, op, c):
    """塗りの上手さ(F22。じゅん「塗るの下手やなw」): 塗った所 = 元の絵から変わった画素。
      境目の差 = 塗った所の縁(正面で見えている髪との境)で、縁の内側 3px と外側 3px の明るさ(4px でならした)の差の平均。小さいほど境目が見えない
      段差 = 塗った所とそのまわり 8px で、隣の画素との明るさの差が 10 を超える所のうち、元の絵には無かった数(÷ 塗った画素 1000 個)。ギザギザ・階段の数
      境目の色の差 = 境目を 12px の升に切り、升ごとに 塗った側 と 隣の見えている髪 の色(RGB)の距離。物差しは、見えている髪どうしの 6px 隣の色の差(じゅん「スポイトを上手く使った方がいい　今は明らかに修正場所から色がちがう」)
      筋の残り = 塗った所の細かい濃淡(6px でならした色との差の散らばり)が、元の絵の何倍残っているか。1 に近いほど筋が残っている(のっぺりは 0 に近い)"""
    ch = (np.abs(img[..., :3] - base[..., :3]).max(-1) > 1.0) & op
    if ch.sum() < 50: return dict(n=int(ch.sum()), edge=0.0, steps=0.0, keep=1.0, cmean=0.0, cmax=0.0, nmean=0.0, n95=0.0, lines=(0, 0), lines0=(0, 0), front=(0.0, 0.0, 0.0), sharp=0.0, on_contour=0.0)
    L1, L0 = LUM(low(img, op, 2)[0]), LUM(low(base, op, 2)[0])
    inner = ch & ndi.binary_dilation(front, iterations=3); outer = front & ndi.binary_dilation(ch, iterations=3)
    # 境目を 12px の升に切って、升ごとに内側(塗った所)と外側(隣の見えている髪)の色を比べる(場所ごとの色の差)
    C1 = low(img, op, 2)[0]; diffs, cds = [], []
    ys, xs = np.nonzero(inner | outer); cell = (ys // 12) * 10000 + xs // 12
    for cc in np.unique(cell):
        k = cell == cc; yy, xx = ys[k], xs[k]; ia, ib = inner[yy, xx], outer[yy, xx]
        if ia.sum() > 5 and ib.sum() > 5:
            diffs.append(abs(L1[yy, xx][ia].mean() - L1[yy, xx][ib].mean())); cds.append(float(np.linalg.norm(C1[yy, xx][ia].mean(0) - C1[yy, xx][ib].mean(0))))
    # 物差し: 見えている髪どうしで、6px 離れた隣の色の差(ふつうの隣どうしの差)
    both = front[:, 6:] & front[:, :-6]; nb = np.linalg.norm(C1[:, 6:] - C1[:, :-6], axis=-1)[both]
    zone = ndi.binary_dilation(ch, iterations=8) & op
    def steps(L):
        gx = np.abs(np.diff(L, axis=1))[:, :-0 or None]; gy = np.abs(np.diff(L, axis=0))
        sx = np.zeros_like(L, bool); sx[:, 1:] = gx > 10; sy = np.zeros_like(L, bool); sy[1:] = gy > 10
        return (sx | sy) & zone
    new = steps(LUM(img)) & ~ndi.binary_dilation(steps(LUM(base)), iterations=1)
    hf = lambda x: (LUM(x) - LUM(low(x, op, 6)[0]))[ch].std()
    # 線の続き: 境目のすぐ外(見えている髪)にある暗い細い線のうち、境目の内側 4px に線が続いていない割合(じゅん「線はしっかり続かせるように」)
    def lines(x): return (LUM(low(x, op, 1)[0]) - LUM(low(x, op, 5)[0])) < -6
    def cut(x):
        ln = lines(x); lab_, n_ = ndi.label(ln & outer); inn = ndi.binary_dilation(ln & ch & ~front, iterations=4); tot_ = end_ = 0
        for sl_i, sl in enumerate(ndi.find_objects(lab_)):
            m_ = lab_[sl] == sl_i + 1
            if m_.sum() < 3: continue
            tot_ += 1; end_ += not (inn[sl] & ndi.binary_dilation(m_, iterations=2)).any()
        return end_, tot_
    ce, ct = cut(img); ce0, ct0 = cut(base)
    # 正面の見た目の差: 正面で見えている画素の、元の絵との明るさの差(平均・99%・最大)
    fd = np.abs(LUM(img) - LUM(base))[front]
    # 塗りの縁: 変わった量(2px でならした明るさの差)が 1px で 2.5 より急に変わる所。塗った 1000 画素あたりの数と、そのうち前の層の輪郭(正面で見える / 見えないの境)の 2px 以内にある割合
    D = L1 - L0; gy, gx = np.gradient(D); sharp = (np.hypot(gx, gy) > 2.5) & op
    fb = ndi.binary_dilation(front, iterations=2) & ndi.binary_dilation(~front & op, iterations=2)
    return dict(front=(float(fd.mean()), float(np.percentile(fd, 99)), float(fd.max())), sharp=float(sharp.sum() / ch.sum() * 1000), on_contour=float((sharp & fb).sum() / max(1, sharp.sum())), lines=(ce, ct), lines0=(ce0, ct0), n=int(ch.sum()), edge=float(np.mean(diffs)) if diffs else 0.0, steps=float(new.sum() / ch.sum() * 1000), keep=float(hf(img) / max(1e-6, hf(base))),
                cmean=float(np.mean(cds)) if cds else 0.0, cmax=float(np.max(cds)) if cds else 0.0, nmean=float(nb.mean()), n95=float(np.percentile(nb, 95)))


async def main():
    ap = argparse.ArgumentParser(); ap.add_argument("cmd", choices=["measure", "apply", "check"]); ap.add_argument("--before"); ap.add_argument("--mask"); args = ap.parse_args()
    src, model, rig, c = cfg(); L = {l["name"]: l for l in model["layers"]}[c["layer"]]; png = MODEL / L["file"]; orig = png.with_suffix(".orig.png"); P = poses(rig)
    async with Page() as pg:
        await pg.puppet("bh"); M = await masks(pg, "bh", c["layer"], P)
        Mb = None
        if args.before:
            await pg.puppet("bhb", rev=args.before); Mb = await masks(pg, "bhb", c["layer"], P)
    base = rgba(orig if orig.exists() else png)
    if args.cmd == "apply":
        if not orig.exists(): shutil.copyfile(png, orig); print("元の絵を取っておいた:", orig.relative_to(ROOT))
        Image.fromarray(recolor(base, M, c).astype(np.uint8), "RGBA").save(png, optimize=True); print("書いた:", png.relative_to(ROOT))
    img = base if args.cmd == "measure" else rgba(png)
    cnt, (op, front, any_, N, B, T) = dark_counts(img, base, M, c)
    cnt0, _ = dark_counts(base, base, M, c)
    lf, ln = LUM(base)[front], LUM(base)[any_ & ~front]; la = LUM(img)[any_ & ~front]
    print(f"後ろ髪の絵({L['w']}×{L['h']}・不透明 {int(op.sum())} 画素): 正面で見える {int(front.sum())}・首を振ると見えてくる {int((any_ & ~front).sum())}・直す所(見えてくる所を {c['grow']}px 広げた) {int(N.sum())} 画素")
    print(f"明るさ(0〜255。真ん中 [1 割〜9 割]): 正面で見える所 {np.median(lf):.0f} [{np.percentile(lf, 10):.0f}〜{np.percentile(lf, 90):.0f}]・"
          f"見えてくる所 元の絵 {np.median(ln):.0f} [{np.percentile(ln, 10):.0f}〜{np.percentile(ln, 90):.0f}]" + ("" if args.cmd == "measure" else f" → 今の絵 {np.median(la):.0f} [{np.percentile(la, 10):.0f}〜{np.percentile(la, 90):.0f}]"))
    col = lambda m_, im: "(" + ", ".join(f"{v:.0f}" for v in np.median(im[m_][:, :3], 0)) + ")"
    print(f"色(R, G, B の真ん中): 正面で見える所 {col(front, base)}・見えてくる所 元の絵 {col(any_ & ~front, base)}" + ("" if args.cmd == "measure" else f" → 今の絵 {col(any_ & ~front, img)}"))
    changed = int((np.abs(img[..., :3] - base[..., :3]).max(-1) > 0.5)[front].sum())
    cb = None
    if Mb is not None:
        b = subprocess.run(["git", "-C", str(ROOT), "show", f"{args.before}:{(MODEL / L['file']).relative_to(ROOT)}"], capture_output=True).stdout
        cb, _ = dark_counts(np.asarray(Image.open(io.BytesIO(b)).convert("RGBA")).astype(float), base, Mb, c)
    print(f"\nすき間に見える暗い画素(その向きで見えてくる後ろ髪のうち、まわりの見えている後ろ髪の {c['dark']} 倍より暗い画素 / 見えてくる画素)\n")
    print("| 向き | 元の絵 |" + (f" 前({args.before}) |" if cb else "") + (" 今の絵 |" if args.cmd != "measure" else "") + "\n|---|---|" + ("---|" if cb else "") + ("---|" if args.cmd != "measure" else ""))
    for k in cnt:
        print(f"| {k} | {cnt0[k][0]} / {cnt0[k][1]} |" + (f" {cb[k][0]} / {cb[k][1]} |" if cb else "") + (f" {cnt[k][0]} / {cnt[k][1]} |" if args.cmd != "measure" else ""))
    tot = lambda d: (sum(v[0] for v in d.values()), sum(v[1] for v in d.values()))
    print(f"| 合計 | {tot(cnt0)[0]} / {tot(cnt0)[1]} |" + (f" {tot(cb)[0]} / {tot(cb)[1]} |" if cb else "") + (f" {tot(cnt)[0]} / {tot(cnt)[1]} |" if args.cmd != "measure" else ""))
    if args.mask:
        v = np.zeros(op.shape + (3,), np.uint8); v[op] = (70, 70, 70); v[any_ & ~front] = (120, 90, 60); v[front] = (60, 150, 90)
        dl = np.clip(np.abs(LUM(img) - LUM(base)) * 5, 0, 255).astype(np.uint8); v[..., 0] = np.maximum(v[..., 0], dl); v[dl > 20, 1] //= 2      # 赤 = 塗った強さ
        Image.fromarray(np.hstack([v, base[..., :3].astype(np.uint8), img[..., :3].astype(np.uint8)])).save(args.mask); print("書いた:", args.mask, "(左 = 範囲: 緑 正面で見える・茶 首を振ると見えてくる・赤 塗った強さ、中 = 元の絵、右 = 今の絵)")
    if args.cmd == "measure": return
    Q = paint_quality(img, base, front, op, c); rows = [("今の絵", Q)]
    if Mb is not None:
        rows.insert(0, (f"前({args.before})", paint_quality(np.asarray(Image.open(io.BytesIO(b)).convert("RGBA")).astype(float), base, Mb["正面"] & op, op, c)))
    print("\n塗りの上手さ(塗った所 = 元の絵から変わった画素)\n\n| 誰 | 塗った画素 | 境目の差(明るさ。小さいほど境目が見えない) | 段差(新しくできた急な明るさの差。塗った 1000 画素あたり) | 筋の残り(元の絵の細かい濃淡の何倍) | 境目をまたいだ色の差(RGB の距離。升ごとの 平均 / 最大) | 物差し: 見えている髪どうしの隣(6px)の色の差(平均 / 95%) | 境目で終わる線(境目の外の暗い線のうち、内側に続いていない数 / 全部。かっこ = 同じ所の元の絵) | 塗りの急な縁(塗った 1000 画素あたり)・そのうち前の層の輪郭に乗っている割合 | 正面の見た目の差(正面で見える画素の明るさの差 平均 / 99% / 最大) |\n|---|---|---|---|---|---|---|---|---|---|")
    for nm, q in rows: print(f"| {nm} | {q['n']} | {q['edge']:.1f} | {q['steps']:.1f} | {q['keep']:.2f} | {q['cmean']:.1f} / {q['cmax']:.1f} | {q['nmean']:.1f} / {q['n95']:.1f} | {q['lines'][0]} / {q['lines'][1]}({q['lines0'][0]} / {q['lines0'][1]}) | {q['sharp']:.1f}・{q['on_contour']:.2f} | {q['front'][0]:.2f} / {q['front'][1]:.1f} / {q['front'][2]:.1f} |")
    QL = {"edge": 8, "steps": 5, "keep": 0.8, "color": 1.5, "sharp": 10, "front": [2.0, 25.0], **c.get("quality", {})}; qok = Q["edge"] <= QL["edge"] and Q["steps"] <= QL["steps"] and Q["keep"] >= QL["keep"] and Q["cmean"] <= max(Q["nmean"] * QL["color"], 1e-6) and Q["sharp"] <= QL["sharp"] and Q["front"][0] <= QL["front"][0] and Q["front"][1] <= QL["front"][1]
    d, n = tot(cnt); ok = d <= c["tol"] * max(1, n) and qok
    okm = lambda b_: "OK" if b_ else "外れ"
    print(f"\n| 検査 | 今の絵 | 決まり | 判定 |\n|---|---|---|---|\n| 見えてくる所の暗い画素の割合 | {d / max(1, n):.3f} | {c['tol']} 以下 | {okm(d <= c['tol'] * max(1, n))} |\n"
          f"| 境目の差・段差・筋の残り | {Q['edge']:.1f}・{Q['steps']:.1f}・{Q['keep']:.2f} | {QL['edge']} 以下・{QL['steps']} 以下・{QL['keep']} 以上 | {okm(Q['edge'] <= QL['edge'] and Q['steps'] <= QL['steps'] and Q['keep'] >= QL['keep'])} |\n"
          f"| 境目をまたいだ色の差の平均 | {Q['cmean']:.1f} | 見えている髪どうしの隣の差 {Q['nmean']:.1f} の {QL['color']} 倍以下 | {okm(Q['cmean'] <= Q['nmean'] * QL['color'])} |\n"
          f"| 塗りの急な縁(前の層の輪郭の形の島が無いこと) | {Q['sharp']:.1f}(輪郭に乗っている割合 {Q['on_contour']:.2f}) | 塗った 1000 画素あたり {QL['sharp']} 以下 | {okm(Q['sharp'] <= QL['sharp'])} |\n"
          f"| 正面の見た目の差(明るさ 平均・99%) | {Q['front'][0]:.2f}・{Q['front'][1]:.1f}(最大 {Q['front'][2]:.1f}・変わった画素 {changed}) | {QL['front'][0]} 以下・{QL['front'][1]} 以下 | {okm(Q['front'][0] <= QL['front'][0] and Q['front'][1] <= QL['front'][1])} |")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    asyncio.run(main())
