#!/usr/bin/env python3
"""型を描いて、部品の絵を生成する道具(F63 のやり方を 1 つにした物。じゅん「あなたがほしい形を描いてリファレンス送ってみたら?」)。

考え方: 形を言葉で頼むと守られない(「頭の上まで続けて」はツノになった)。ほしい形を、動かす方のキャラの座標(model.json の画面)で作り、
白い型の絵にして、キャラの絵と一緒に生成(Codex の無料の image_gen)に渡す。置き場所は、型を作った時と同じ写しで決める(探さない)。

指定は 1 つの json(source/part_gen/<名前>/spec.json。出す物も同じフォルダ):
  model   キャラ(models/ の下の名前)        layer  作り直す層の名前
  ref     色と描き方の見本の絵(キャラの絵。ai_rig からの相対)    refMap  見本 → キャラの写し [ox, oy, s](無ければ、見本 = 画面全体)
  frame   生成の枠の写し {size, s, ox, oy}: キャラの px = 枠の px × s + (ox, oy)。size = 枠の 1 辺の px(生成の絵は、この大きさに直して読む)。
          型の絵は、枠を 1024 px に縮めて渡す。無ければ、枠 = 画面全体(size 1024・s = 画面 ÷ 1024・ずれ 0)
  shape   形の部品の並び(全部を足す。2 つ以上なら、間のすき間を閉じて 1 つのかたまりにする = join {close 6, open 1}。"join": false で閉じない):
          {"from": "layer", "layer": 層(無ければ layer), "rev": git の版 か "work", "below": y, "above": y, "alpha": 200}
              その層の絵のはっきりした所(濃さが alpha より上)のうち、y が below 以上・above より上の所
          {"from": "inside", "of": 層, "erode": 7, "band": 帯, "top": y, "bottom": y}
              of の層の中に隠れる所だけ(縁から erode px 内側)。band = どの形を上へ続けるか: "layer"(今のその層)/ {"layer": 層, "rev": 版}(その層の絵の形)/ {"x": [x0, x1]}(縦の帯)
          {"from": "mask", "file": 絵, "space": "frame" か "model"}
              自分で描いた白い型。frame = 型の絵そのもの(これ 1 つだけなら、そのまま渡す)/ model = キャラの画面と同じ大きさの絵
  what    何の部品か(英語の一言。頼む文に入る)    paint  描き方の一文(英語。無ければ、見本と同じ色・影・線で)
  tone    "layer" = 今のその層の色(Lab の平均と広がり)に合わせる / 無し = 合わせない
  pass    合格の線 {"inside": 0.95, "outside": 0.02, "far": 8}(far = 型からこの px より離れた絵を「型の外」と数える。型の絵の px)    view  --dry の絵の画角 [x0, y0, x1, y1](無ければ画面全体)

コマンド(<spec> = spec.json のパス か source/part_gen/ の下の名前):
  shape <spec> [--out 絵] [--cmp 型の絵]: 型を作って guide.png(白い型・生成の枠)と、キャラの絵に重ねた確認の絵 shape.png を出す。ここで止まって人が見る。--cmp = 別の型との重なり(IoU)
  gen <spec>:   型とキャラの絵を渡して生成し、gen.png に置く(前の gen.png は gen.v<番号>.png に控える)。数分。ログに有料の道の跡があれば外れ(終了コード 1)
  check <spec> [--out 絵]: 型の中で絵のある割合・型の外の画素・半透明の画素・上下の端の差。型の縁を赤で重ねた絵 check.png。合格の線を下回れば終了コード 1。
                型の外は「型から 8px より離れた絵 ÷ 型」で数える(じゅん OK の房 2 枚は、縁が型より数 px 太く、縁まで数えると 25〜40%・8px より外は 1.1〜1.5%。ツノの絵は 110% 超)
  put <spec> [--dry] [--out 絵]: 写しで置き、色を合わせ、層の絵と model.json(x・y・w・h)を差し替える。前の絵は <層の絵>.prev.png に控える。
                --dry = 差し替えずに、組んだ姿(正面・首 ±1・かしげ ±1・揺さぶり)を 上 = 前 / 下 = 今 で並べた絵 dry.png だけ出す(Chrome 9477 と serve.py 8791 が要る)

使い方(ai_rig の中で):
  uv run -q --with websockets --with pillow --with numpy --with scipy --with scikit-image python tools/kf_partgen.py shape|gen|check|put <spec> [--dry] [--out 絵]
"""
import argparse, base64, io, json, os, re, subprocess, sys, time
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage as ndi

ROOT = Path(__file__).resolve().parents[1]
GUIDE = 1024      # 生成に渡す型の絵の 1 辺(見本の絵と同じ大きさ)
PAD = 80          # 画面の外にも形を持つ余白(層は画面の外まで続く)
A_CORE = 200      # これより濃い所を「はっきりした絵」と見る
PROMPT = """Create ONE image using ONLY your built-in image_gen tool.

HARD RULES (cost): Use ONLY the built-in image_gen tool. Do NOT call any external HTTP API. Do NOT use the OpenAI API key or ~/.openai_key. Do NOT write or run any python/node/curl script. Do NOT use gpt-image-2 or any API model.

FIRST ATTACHED IMAGE = the character ({rw}x{rh}): use it for the COLOR, shading, highlights and line art style.
SECOND ATTACHED IMAGE = a GUIDE MASK ({g}x{g}, same framing): the WHITE shape on black is the exact silhouette of one part.

TASK: produce one rig layer for a Live2D-style puppet. Output: a {g}x{g} PNG with a TRANSPARENT background that contains ONLY {what}, painted so that it fills EXACTLY the white silhouette of the guide mask.

RULES:
- The silhouette of the mask is authoritative: same pixel position, size and outline. Paint everywhere inside the white shape, nothing outside it. Do not add horns, tips, wisps or extra pieces outside the shape. Do not extend the part beyond any end of the white shape.
- The whole part is SOLID and fully opaque from end to end: no fade-out, no soft glow, no semi-transparent parts. Where the white shape ends, the part ends with a plain clean cut.
- {paint}
- Everything else must be fully transparent. No face, no body, no other parts, no background.
No text, no labels, no borders, no watermark.

When finished, print done.
"""
PAINT = "Paint it with the same colors, soft cel shading, highlights and thin line art as the same part in the first image."


def load(arg):
    p = Path(arg)
    if p.suffix != ".json": p = ROOT / "source" / "part_gen" / arg / "spec.json"
    S = json.loads(p.read_text()); S["_dir"] = p.resolve().parent
    c = json.loads((ROOT / "models" / S["model"] / "model.json").read_text())["canvas"]; S["_wh"] = (c["w"], c["h"])
    S.setdefault("frame", {"size": GUIDE, "s": c["w"] / GUIDE, "ox": 0, "oy": 0})
    return S


def _read(S, rev, rel):
    """models/<キャラ>/<rel> の中身(rev = git の版。無し・work = 作業ツリーの今)"""
    if rev in (None, "work"): return (ROOT / "models" / S["model"] / rel).read_bytes()
    r = subprocess.run(["git", "-C", str(ROOT), "show", f"{rev}:models/{S['model']}/{rel}"], capture_output=True)
    if r.returncode: sys.exit(f"git の版 {rev} に models/{S['model']}/{rel} が無い")
    return r.stdout


def layer_alpha(S, name, rev=None):
    """その層の濃さを、キャラの画面(まわりに PAD の余白)に置いた物"""
    L = next(l for l in json.loads(_read(S, rev, "model.json"))["layers"] if l["name"] == name)
    a = Image.open(io.BytesIO(_read(S, rev, L["file"]))).convert("RGBA").resize((L["w"], L["h"])).getchannel("A")
    c = Image.new("L", (S["_wh"][0] + 2 * PAD, S["_wh"][1] + 2 * PAD), 0); c.paste(a, (L["x"] + PAD, L["y"] + PAD)); return np.asarray(c)


def _file(S, f):
    p = S["_dir"] / f
    return p if p.exists() else ROOT / f


def to_frame(S, m):
    """キャラの画面の形(余白つき)→ 型の絵(GUIDE px。いちばん近い画素)"""
    F = S["frame"]; k = F["size"] / GUIDE; Y, X = np.mgrid[0:GUIDE, 0:GUIDE]
    mx = np.round(X * k * F["s"] + F["ox"]).astype(int) + PAD; my = np.round(Y * k * F["s"] + F["oy"]).astype(int) + PAD
    ok = (mx >= 0) & (mx < m.shape[1]) & (my >= 0) & (my < m.shape[0]); return m[np.clip(my, 0, m.shape[0] - 1), np.clip(mx, 0, m.shape[1] - 1)] & ok


def to_model(S, g):
    """型の絵(GUIDE px)→ キャラの画面の形(余白つき)"""
    F = S["frame"]; k = F["size"] / GUIDE; W, H = S["_wh"]; Y, X = np.mgrid[-PAD:H + PAD, -PAD:W + PAD]
    gx = np.round((X - F["ox"]) / (F["s"] * k)).astype(int); gy = np.round((Y - F["oy"]) / (F["s"] * k)).astype(int)
    ok = (gx >= 0) & (gx < GUIDE) & (gy >= 0) & (gy < GUIDE); return g[np.clip(gy, 0, GUIDE - 1), np.clip(gx, 0, GUIDE - 1)] & ok


def build(S):
    """形を作る → (型の絵 GUIDE px の bool, キャラの画面の形 余白つき の bool)"""
    items = S["shape"]; W, H = S["_wh"]
    if len(items) == 1 and items[0]["from"] == "mask" and items[0].get("space", "frame") == "frame":      # 自分で描いた型は、そのまま渡す
        g = np.asarray(Image.open(_file(S, items[0]["file"])).convert("L").resize((GUIDE, GUIDE), Image.NEAREST)) > 128; return g, to_model(S, g)
    want = np.zeros((H + 2 * PAD, W + 2 * PAD), bool); allow = want.copy()      # allow = すき間を閉じた時に、はみ出してよい範囲(元の形のある所)
    for it in items:
        al = it.get("alpha", A_CORE)
        if it["from"] == "layer":
            a = layer_alpha(S, it.get("layer", S["layer"]), it.get("rev")) > al; m = a.copy()
            if "below" in it: m[:it["below"] + PAD] = False
            if "above" in it: m[it["above"] + PAD:] = False
            allow |= a
        elif it["from"] == "inside":
            m = ndi.binary_erosion(layer_alpha(S, it["of"], it.get("rev")) > al, iterations=it.get("erode", 7)); b = it.get("band")
            if b == "layer": b = {"layer": S["layer"]}
            if b and "layer" in b: band = layer_alpha(S, b["layer"], b.get("rev")) > al; m &= band; allow |= band
            elif b: m[:, :b["x"][0] + PAD] = False; m[:, b["x"][1] + PAD:] = False
            if "top" in it: m[:it["top"] + PAD] = False
            if "bottom" in it: m[it["bottom"] + PAD:] = False
            allow |= ndi.binary_dilation(m, iterations=4)
        elif it["from"] == "mask":
            g = np.asarray(Image.open(_file(S, it["file"])).convert("L"))
            if it.get("space", "frame") == "frame": m = to_model(S, np.asarray(Image.fromarray(g).resize((GUIDE, GUIDE), Image.NEAREST)) > 128)
            else: m = np.zeros_like(want); m[PAD:PAD + H, PAD:PAD + W] = np.asarray(Image.fromarray(g).resize((W, H), Image.NEAREST)) > 128
            allow |= m
        else: sys.exit(f"shape の from が分からない: {it['from']}")
        want |= m
    jn = S.get("join", {"close": 6, "open": 1})
    if jn and len(items) > 1:      # 部品の間のすき間を閉じて、いちばん大きいかたまり 1 つにする
        want = ndi.binary_closing(want, iterations=jn.get("close", 6)) & allow
        if jn.get("open", 1): want = ndi.binary_opening(want, iterations=jn["open"])
        lab, n = ndi.label(want); want = lab == 1 + int(np.argmax(ndi.sum(want, lab, range(1, n + 1))))
    return to_frame(S, want), want


def _ref_on_model(S):
    """見本の絵を、キャラの画面に置いた物(RGB)"""
    W, H = S["_wh"]; r = Image.open(ROOT / S["ref"]).convert("RGB")
    if "refMap" not in S: return r.resize((W, H), Image.LANCZOS)
    ox, oy, s = S["refMap"]; return r.transform((W, H), Image.AFFINE, (1 / s, 0, -ox / s, 0, 1 / s, -oy / s), Image.BICUBIC)


def shape(args):
    S = load(args.spec); D = S["_dir"]; W, H = S["_wh"]; g, want = build(S)
    if not g.any(): sys.exit("型が空(枠の外か、形の指定で何も残らない)")
    Image.fromarray((g * 255).astype(np.uint8)).save(D / "guide.png")
    w = want[PAD:PAD + H, PAD:PAD + W]; o = np.asarray(_ref_on_model(S)).copy(); col = np.array((255, 0, 200))
    o[w] = (0.45 * o[w] + 0.55 * col).astype(np.uint8); o[w & ~ndi.binary_erosion(w, iterations=2)] = col
    out = Image.new("RGB", (W * 2, H), "black"); out.paste(Image.fromarray(o), (0, 0)); out.paste(Image.fromarray((g * 255).astype(np.uint8)).resize((W, H), Image.NEAREST), (W, 0))
    p = Path(args.out) if args.out else D / "shape.png"; out.save(p); ys, xs = np.nonzero(want)
    print(f"型: 画素 {int(want.sum())}(キャラの px)・箱 x {xs.min() - PAD}〜{xs.max() - PAD} / y {ys.min() - PAD}〜{ys.max() - PAD}・型の絵の中 {int(g.sum())} px")
    if int(to_model(S, g).sum()) < 0.98 * want.sum(): print("注意: 形の一部が生成の枠の外(frame を見直す)")
    if args.cmp:
        c = np.asarray(Image.open(args.cmp).convert("L").resize((GUIDE, GUIDE), Image.NEAREST)) > 128
        print(f"{args.cmp} との重なり(IoU){(g & c).sum() / max((g | c).sum(), 1):.4f}(こちらだけ {int((g & ~c).sum())} px・あちらだけ {int((c & ~g).sum())} px)")
    print(f"書いた: {D / 'guide.png'}(生成に渡す白い型)・{p}(左 = キャラの絵に重ねた形 / 右 = 型の絵)。形を見てから gen へ"); return 0


def gen(args):
    S = load(args.spec); D = S["_dir"]; ext = Path.home() / ".claude/skills/codex-image/extract_codex_image.py"
    if not (D / "guide.png").exists(): sys.exit("guide.png が無い(先に shape)")
    ref = ROOT / S["ref"]; rw, rh = Image.open(ref).size
    (D / "prompt.txt").write_text(PROMPT.format(rw=rw, rh=rh, g=GUIDE, what=S["what"], paint=S.get("paint", PAINT)))
    since = int(time.time()); log = D / "codex.log"; tmp = D / "_gen"; tmp.mkdir(exist_ok=True)
    with open(D / "prompt.txt") as fin, open(log, "w") as fout:
        subprocess.run(["codex", "exec", "-s", "read-only", "--skip-git-repo-check", "-i", str(ref), "-i", str(D / "guide.png")], stdin=fin, stdout=fout, stderr=subprocess.STDOUT, cwd=D)
    asked = set((D / "prompt.txt").read_text().splitlines())      # 頼んだ文の写し(ログに出る)は数えない(what に "curl" = 巻き毛 と書くと、有料の道と見間違える)
    paid = [l for l in log.read_text(errors="replace").splitlines() if re.search(r"api\.openai\.com|openai_key|curl", l) and l not in asked]
    subprocess.run([sys.executable, str(ext), str(tmp), "--since", str(since)], capture_output=True); got = sorted(tmp.glob("codex_img_*.png"))
    if paid or not got: print(f"外れ(有料の道の疑い {len(paid)} 行・回収 {len(got)} 枚)。{log} を見る"); return 1
    if (D / "gen.png").exists(): (D / "gen.png").replace(D / f"gen.v{len(list(D.glob('gen.v*.png'))) + 1}.png")
    got[0].replace(D / "gen.png"); log.unlink()
    for f in tmp.iterdir(): f.unlink()
    tmp.rmdir(); im = Image.open(D / "gen.png"); print(f"書いた: {D / 'gen.png'}({im.size}・{im.mode})。次は check"); return 0


def _gen(S):
    """生成の絵(RGBA。生成の枠の大きさに直した物)"""
    im = Image.open(S["_dir"] / "gen.png").convert("RGBA"); n = S["frame"]["size"]
    if im.width != im.height: sys.exit(f"生成の絵が正方形でない({im.size})。写しが合わないので作り直す")
    return im if im.size == (n, n) else im.resize((n, n), Image.LANCZOS)


def check(args):
    S = load(args.spec); D = S["_dir"]; F = S["frame"]; P = {"inside": 0.95, "outside": 0.02, "far": 8, **S.get("pass", {})}
    G = np.asarray(Image.open(D / "guide.png").convert("L")) > 128; im = _gen(S).resize((GUIDE, GUIDE), Image.LANCZOS); a = np.asarray(im)[..., 3]
    hair = a > 128; inside = (hair & G).sum() / G.sum(); dist = ndi.distance_transform_edt(~G); far = hair & (dist > P["far"]); outside = far.sum() / G.sum()
    semi = (a > 8) & (a < A_CORE); stray = semi & ~ndi.binary_dilation(a >= A_CORE, iterations=3); k = F["size"] / GUIDE * F["s"]
    gy = np.nonzero(G.any(1))[0]; hy = np.nonzero(hair.any(1))[0]
    if not len(hy): print("生成の絵に、絵が無い(全部透明)"); return 1
    dt, db = (hy.min() - gy.min()) * k, (hy.max() - gy.max()) * k
    print(f"型の中で絵のある割合 {inside * 100:.1f}%(合格 {P['inside'] * 100:.0f}% 以上)")
    print(f"型の外の画素(型から {P['far']}px より離れた絵)÷ 型 {outside * 100:.2f}%(合格 {P['outside'] * 100:.0f}% 以下。{int(far.sum())} px)")
    print(f"  参考: 型の外の絵 全部 {(hair & ~G).sum() / G.sum() * 100:.1f}%・2px より外 {(hair & (dist > 2)).sum() / G.sum() * 100:.1f}%・いちばん遠い絵 型から {dist[hair].max():.1f} px(型の絵の px。キャラの px は × {k:.3f})")
    print(f"半透明の画素(濃さ 9〜{A_CORE - 1}){int(semi.sum())} px・そのうち、はっきりした絵から 3px より離れた物 {int(stray.sum())} px")
    print(f"上の端: 型より {dt:+.1f} px・下の端: 型より {db:+.1f} px(キャラの px。+ = 下)")
    o = np.full((GUIDE, GUIDE, 3), 110, np.float32); al = a[..., None] / 255; o = o * (1 - al) + np.asarray(im)[..., :3] * al; o = o.astype(np.uint8)
    o[far] = (40, 90, 255); o[G & ~hair] = (0, 0, 0); o[ndi.binary_dilation(G) & ~G] = (255, 0, 0)
    p = Path(args.out) if args.out else D / "check.png"; Image.fromarray(o).save(p)
    ok = inside >= P["inside"] and outside <= P["outside"]
    print(f"書いた: {p}(赤 = 型の縁・青 = 型から離れた絵・黒 = 型の中の抜け)。{'合格' if ok else '不合格'}"); return 0 if ok else 1


def _place(S):
    """生成の絵を、写しで置いた層の絵(色合わせ済み)と、置く場所 (x, y)"""
    F = S["frame"]; s = F["s"]; g = _gen(S); ys, xs = np.nonzero(np.asarray(g)[..., 3] > 8)
    bx, by = max(int(xs.min()) - 1, 0), max(int(ys.min()) - 1, 0); part = g.crop((bx, by, int(xs.max()) + 2, int(ys.max()) + 2))
    im = part.resize((round(part.width * s), round(part.height * s)), Image.LANCZOS); x0, y0 = round(bx * s + F["ox"]), round(by * s + F["oy"])
    if S.get("tone") == "layer":      # 色を、今のその層に合わせる(Lab の平均と広がり。kf_hairtone.py と同じ考え方)
        from skimage import color
        L = next(l for l in json.loads(_read(S, None, "model.json"))["layers"] if l["name"] == S["layer"])
        st = lambda a: (lambda lab: (lab.mean(0), lab.std(0)))(color.rgb2lab(a[a[..., 3] > 0.9][:, :3][None])[0])
        new = np.asarray(im, np.float32) / 255; om, os_ = st(np.asarray(Image.open(ROOT / "models" / S["model"] / L["file"]).convert("RGBA"), np.float32) / 255); nm, ns = st(new)
        lab = (color.rgb2lab(new[..., :3]) - nm) * (os_ / ns) + om; new[..., :3] = np.where(new[..., 3:] > 0, np.clip(color.lab2rgb(lab), 0, 1), new[..., :3])
        im = Image.fromarray((new * 255 + 0.5).astype(np.uint8), "RGBA")
    return im, (int(x0), int(y0))


POSES = [("正面", {}), ("首 右", {"angleX": 1}), ("首 左", {"angleX": -1}), ("かしげ 右", {"angleZ": 1}), ("かしげ 左", {"angleZ": -1}), ("揺さぶり", None)]


def _dry(S, im, xy, out):
    """差し替えずに組んだ姿を撮る: 上 = 前(今の作業ツリー)/ 下 = 今(新しい絵)。画面に出さないパペット(key は pg…)。models/ は書かない"""
    os.environ["AI_RIG_MODEL"] = S["model"]; sys.path.insert(0, str(Path(__file__).parent)); import kf_cdp
    b = io.BytesIO(); im.save(b, "PNG"); ov = {"x": xy[0], "y": xy[1], "w": im.width, "h": im.height, "src": "data:image/png;base64," + base64.b64encode(b.getvalue()).decode()}
    v = S.get("view", [0, 0, *S["_wh"]]); settle = "(()=>{const p=%s;for(let i=0;i<90;i++)p.update(1/60);return 1})()"
    shake = "(()=>{const p=%s;p.releaseAll();let t=0;for(let i=0;i<8;i++){t+=1/60;p.shakeX=70*Math.sin(t*2*Math.PI*2.5);p.update(1/60)}return 1})()"

    async def new_puppet(pg, key):      # kf_cdp.Page.puppet(作業ツリーの今)と同じ作り方で、作り直す層の絵と場所だけ入れ替える
        js = ("(async()=>{window.__kfq=window.__kfq||{};const cv=document.createElement('canvas');cv.width=cv.height=960;" + kf_cdp.module_js(lambda f: (ROOT / f).read_text())
              + f"const B={json.dumps(kf_cdp.MODEL)},N={json.dumps(S['layer'])},O={json.dumps(ov)};"
              "const j=(f)=>fetch(B+f,{cache:'no-store'}).then(r=>r.json());const [model,rig]=await Promise.all([j('model.json'),j('rig.json')]);"
              "rig.cubism=await j(typeof rig.cubism==='string'?rig.cubism:'cubism.json');if(typeof rig.bodyWarp==='string')rig.bodyWarp=await j(rig.bodyWarp);"
              "for(const l of model.layers)if(l.name===N){l.x=O.x;l.y=O.y;l.w=O.w;l.h=O.h}"
              "const imgs=await Promise.all(model.layers.map(l=>new Promise((res,rej)=>{const im=new Image();im.onload=()=>res(im);im.onerror=()=>rej(new Error(l.file));im.src=l.name===N?O.src:B+l.file+'?v='+Date.now()})));"
              f"const p=new m.Puppet(cv,model,rig,imgs,{{seed:7}});p.auto=false;window.__kfq[{json.dumps(key)}]=p;return p.layers.length}})()")
        pg.keys.append(key); return await pg.ev(js)

    async def go():
        rows = []
        async with kf_cdp.Page() as pg:
            for key in ("pg_old", "pg_new"):
                await (pg.puppet(key) if key == "pg_old" else new_puppet(pg, key)); ims = []
                for _, pose in POSES:
                    await pg.pose(key, pose or {}); await pg.ev((settle if pose is not None else shake) % pg._p(key))
                    ims.append((await pg.shot(key)).convert("RGB").crop(tuple(v)))
                rows.append(ims)
        return rows
    rows = kf_cdp.run(go()); tw, th = v[2] - v[0], v[3] - v[1]; o = Image.new("RGB", (tw * len(POSES), th * 2), "white"); d = ImageDraw.Draw(o)
    try:
        from PIL import ImageFont; f = ImageFont.truetype("/System/Library/Fonts/ヒラギノ角ゴシック W6.ttc", 26)
    except OSError: f = None
    for j, (ims, rl) in enumerate(zip(rows, ("前", "今"))):
        for i, t in enumerate(ims): o.paste(t, (i * tw, j * th)); d.text((i * tw + 8, j * th + 6), f"{rl} {POSES[i][0]}", fill=(255, 0, 0), font=f)
    o.save(out)


def put(args):
    S = load(args.spec); D = S["_dir"]; MD = ROOT / "models" / S["model"]; im, (x0, y0) = _place(S)
    txt = (MD / "model.json").read_text(); model = json.loads(txt); L = next(l for l in model["layers"] if l["name"] == S["layer"])
    print(f"{S['layer']}: 前 x {L['x']} y {L['y']} w {L['w']} h {L['h']} → 今 x {x0} y {y0} w {im.width} h {im.height}{'・色を今の層に合わせた' if S.get('tone') == 'layer' else ''}")
    if args.dry:
        p = Path(args.out) if args.out else D / "dry.png"; _dry(S, im, (x0, y0), p)
        print(f"書いた: {p}(上 = 前 / 下 = 今。{'・'.join(n for n, _ in POSES)})。models/ は変えていない"); return 0
    f = MD / L["file"]; prev = f.with_suffix(".prev.png"); prev.write_bytes(f.read_bytes()); im.save(f); L.update(x=x0, y=y0, w=im.width, h=im.height)
    ind = re.match(r'\{\n( +)"', txt).group(1); (MD / "model.json").write_text(json.dumps(model, ensure_ascii=False, indent=len(ind)) + ("\n" if txt.endswith("\n") else ""))
    print(f"差し替えた: {f}(前の絵は {prev.name})・model.json。この後、点検(kf_golden.py check・kf_health.py)と、じゅんに見せる"); return 0


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("cmd", choices=["shape", "gen", "check", "put"]); ap.add_argument("spec"); ap.add_argument("--out"); ap.add_argument("--cmp"); ap.add_argument("--dry", action="store_true")
    args = ap.parse_args(); return {"shape": shape, "gen": gen, "check": check, "put": put}[args.cmd](args)


if __name__ == "__main__":
    sys.exit(main())
