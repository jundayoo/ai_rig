#!/usr/bin/env python3
"""仕草(人間らしい通常モードの あくび・考える顔 など)を、コードを書き換えずに、データで作る・直す・見る・入れる道具。

仕草のデータ(json 1 枚 = 仕草 1 つ。rig.json の auto.human.acts.custom.<名前> に入る形 + "name"):
  { "name": 名前, "label": 日本語の名前, "dur": 秒, "weight": 出やすさ, "tracks": { "headY": [[秒, 値], …], … }, "vowel": 口の形, "exprs": [[始め, 終わり, 表情]], "blinks": [秒] }
  行(tracks): headX 首 左右 / headY 首 上下(上が +)/ headZ かしげ / bodyX 体の向き / bodyY 反る + かがむ − / bodyZ 体の傾き / breath 胸(0〜1)/ mouth 口(0〜1)/ lid まぶた(1 = 開く・0 = 閉じる)/ gazeX・gazeY 目線(±1 = ふだんの振り切り。仕草は ±1.5 まで)/ zoom 画面に寄る(0〜1。体ごと前に出て顔が大きくなる。量と支点は rig.json の auto.human.zoom { gain, pivot })
  値はキーの間をなめらかにつなぎ、その線のとおりに動く(runtime/human.js の trackAt)。コードの仕草と同じ名前で入れると、データの方が勝つ

  export <仕草> [--out json] [--model ai6] [--seed 1]   コードの仕草(tilt・nod・think・sigh・yawn・smile・tiltSmile)を、同じ動きになるデータに書き出す
  edit <json> [--out json] …                            直す(書かなければ同じファイルに上書き)。下の順に効く
      --name 名前 / --label 日本語 / --weight 出やすさ / --dur 秒 / --vowel 口の形
      --set headY@2.0=0.9      その時刻(±0.02 秒)のキーの値を変える。無ければ足す      --del headY@2.0   キーを消す      --drop headZ   行ごと消す
      --scale headY=1.3        行の値を何倍に(lid は「閉じる量」を何倍に)
      --shift 0.5              全体を後ろへずらす(秒)        --stretch 1.2   全体をゆっくりに(時刻を何倍)
      --antic headY=0.25       ためを足す: 最初の動きの前に、逆向きへ(最初の山の 0.25 倍)の小さなキーを入れる。全体は --antic-sec(0.3)だけ後ろへずれる(0 = ずらさず、今の間に入れる)
      --expr 1.0-2.5=smile     表情の区間を足す        --blink 0.3   まばたきを足す        --clear-exprs / --clear-blinks
  plot <json> [--before json] [--out 絵.png]            行ごとの値の線(横 = 秒・キーに点)。--before = 前の線を灰色で重ねる
  preview <json> --model ai6 [--before json] [--out 動画.mp4] [--frames 絵.png]
                                                        その仕草だけを出して撮る(画面に出さないパペット。Chrome 9477 と serve.py 8791 が要る。別の作業ツリーで撮る時は、自分のサーバーのタブを開いて AI_RIG_TAB=':口/' を付ける)。--frames = 0.25 秒おきのコマを並べた絵。
                                                        --before = 前と今を並べる(動画は左右・コマの絵は上下)。--box x,y,幅,高さ = 映す範囲(モデルの座標)
  save <json> --model <キャラ… | all> [--name 名前]      rig.json の auto.human.acts.custom だけに書く(ほかの項目・並び・字はそのまま)。--remove <名前> = その仕草を消す(json は要らない)
  list [--model ai6]                                    今ある仕草(コードの物 + custom)と、出やすさ・長さ

使い方(ai_rig の中で): R="uv run -q --with websockets --with pillow --with numpy python"
  $R tools/kf_act.py export yawn --out /tmp/yawn.json && $R tools/kf_act.py edit /tmp/yawn.json --scale headY=1.2 --out /tmp/yawn2.json
  $R tools/kf_act.py plot /tmp/yawn2.json --before /tmp/yawn.json --out /tmp/yawn.png
  $R tools/kf_act.py preview /tmp/yawn2.json --before /tmp/yawn.json --model ai6 --frames /tmp/yawn_frames.png
export・edit・list・save は node だけで動く(uv は要らない)。
"""
import argparse, asyncio, base64, io, json, os, re, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ALL = ["ai4", "ai4t", "ai5", "ai6"]
TRACKS = ["headX", "headY", "headZ", "bodyX", "bodyY", "bodyZ", "breath", "mouth", "lid", "gazeX", "gazeY", "zoom"]
JP = {"headX": "首 左右", "headY": "首 上下", "headZ": "かしげ", "bodyX": "体 向き", "bodyY": "体 前後", "bodyZ": "体 傾き", "breath": "胸", "mouth": "口", "lid": "まぶた", "gazeX": "目線 横", "gazeY": "目線 縦", "zoom": "寄る"}
UNIT = ("breath", "mouth", "lid", "zoom")          # 0〜1 の行(ほかは −1〜+1)
FONT = "/System/Library/Fonts/ヒラギノ角ゴシック W6.ttc"
rest = lambda k: 1.0 if k == "lid" else 0.0
r3 = lambda v: round(float(v), 3)

NODE = r"""
import { readFileSync } from 'node:fs';
const H = await import(process.argv[1]);
const a = JSON.parse(readFileSync(0, 'utf8'));
function rng(seed) { let s = seed >>> 0; return () => { s = (s + 0x6d2b79f5) >>> 0; let t = s; t = Math.imul(t ^ (t >>> 15), t | 1); t ^= t + Math.imul(t ^ (t >>> 7), t | 61); return ((t ^ (t >>> 14)) >>> 0) / 4294967296; }; }
let out;
if (a.cmd === 'export') out = H.actToTracks(a.name, a.cfg, rng(a.seed));
else if (a.cmd === 'sample') { out = {}; for (const k in a.tracks) { out[k] = []; for (let i = 0; i <= Math.ceil(a.end * 60); i++) out[k].push(H.trackAt(a.tracks[k], i / 60, H.trackRest(k))); } }
else if (a.cmd === 'list') {
  const h = new H.Human(a.cfg, rng(a.seed)), cu = h.c.acts.custom || {};
  out = Object.keys(h.c.acts.list).map((n) => (cu[n] ? { name: n, kind: 'custom', label: cu[n].label || '', weight: h.c.acts.list[n], dur: h.c.acts.custom[n].dur, rows: Object.keys(cu[n].tracks || {}) }
    : (() => { const d = H.actToTracks(n, a.cfg, rng(a.seed)); return { name: n, kind: 'code', label: d.label, weight: h.c.acts.list[n], dur: d.dur, rows: Object.keys(d.tracks) }; })()));
}
console.log(JSON.stringify(out));
"""


def node(req):
    r = subprocess.run(["node", "--input-type=module", "-e", NODE, (ROOT / "runtime/human.js").as_uri()], input=json.dumps(req), capture_output=True, text=True)
    if r.returncode:
        sys.exit(r.stderr.strip().splitlines()[-1] if r.stderr.strip() else "node が失敗")
    return json.loads(r.stdout)


def human_cfg(model):
    if not model:
        return {}
    return json.loads((ROOT / "models" / model / "rig.json").read_text()).get("auto", {}).get("human") or {}


def load(path):
    d = json.loads(Path(path).read_text())
    d.setdefault("tracks", {})
    for k in d["tracks"]:
        if k not in TRACKS:
            sys.exit(f"知らない行: {k}(使えるのは {' '.join(TRACKS)})")
        d["tracks"][k] = sorted([[r3(t), r3(v)] for t, v in d["tracks"][k]])
    return d


def dump(d):
    """仕草の json(行は 1 行ずつ。目で読める形)"""
    s = json.dumps(d, ensure_ascii=False, indent=1)
    s = re.sub(r"\[[^\[\]{}]*\]", lambda m: re.sub(r"\s*\n\s*", " ", m.group(0)).replace("[ ", "[").replace(" ]", "]"), s)
    return re.sub(r"\[(\s*\[[^\[\]{}]*\],?)+\s*\]", lambda m: re.sub(r"\s*\n\s*", " ", m.group(0)).replace("[ ", "[").replace(" ]", "]"), s)


def end_of(d):
    return max([d.get("dur", 0)] + [k[-1][0] for k in d["tracks"].values() if k])


# ---------- export / list ----------
def cmd_export(a):
    d = node({"cmd": "export", "name": a.act, "cfg": human_cfg(a.model), "seed": a.seed})
    d = {"name": a.act, **d}
    if a.out:
        Path(a.out).write_text(dump(d) + "\n")
        print(f"{a.out}: {a.act}({d['label']}){d['dur']} 秒  " + " ".join(f"{k}:{len(v)}" for k, v in d["tracks"].items()))
    else:
        print(dump(d))


def cmd_list(a):
    rows = node({"cmd": "list", "cfg": human_cfg(a.model), "seed": 1})
    print(f"{a.model or '(既定)'} の仕草  名前 / 種類 / 出やすさ / 長さ(秒)/ 行")
    for r in rows:
        print(f"  {r['name']:<10} {'データ' if r['kind'] == 'custom' else 'コード'}  {r['label']:<8} 出やすさ {r['weight']:<4g} {r['dur']:>6.2f}  {' '.join(r['rows'])}")
    print("  (コードの仕草の長さは、くじ引きで少し変わる。出やすさ 0 = 合図(playAct)の時だけ)")


# ---------- edit ----------
def kv(s, sep="="):
    if sep not in s:
        sys.exit(f"書き方が違う: {s}")
    k, v = s.split(sep, 1)
    return k, v


def track_of(d, k, make=False):
    if k not in TRACKS:
        sys.exit(f"知らない行: {k}(使えるのは {' '.join(TRACKS)})")
    if k not in d["tracks"]:
        if not make:
            sys.exit(f"行 {k} が無い(ある行: {' '.join(d['tracks'])})")
        d["tracks"][k] = []
    return d["tracks"][k]


def shift_all(d, s, after=-1.0):
    """時刻が after より後の物を s 秒ずらす"""
    for keys in d["tracks"].values():
        for q in keys:
            if q[0] > after:
                q[0] = r3(q[0] + s)
    d["exprs"] = [[r3(x + s) if x > after else x, r3(y + s) if y > after else y, n] for x, y, n in d.get("exprs", [])]
    d["blinks"] = [r3(b + s) if b > after else b for b in d.get("blinks", [])]
    d["dur"] = r3(d.get("dur", 0) + s)


def cmd_edit(a):
    d = load(a.json)
    log = []
    for f in ("name", "label", "vowel"):
        if getattr(a, f) is not None:
            d[f] = getattr(a, f); log.append(f"{f} = {d[f]}")
    for f in ("weight", "dur"):
        if getattr(a, f) is not None:
            d[f] = getattr(a, f); log.append(f"{f} = {d[f]:g}")
    for k in a.drop:
        track_of(d, k); del d["tracks"][k]; log.append(f"{k}: 行を消した")
    for s in a.delete:
        k, t = kv(s, "@"); t = float(t); keys = track_of(d, k)
        hit = [q for q in keys if abs(q[0] - t) <= 0.02]
        if not hit:
            sys.exit(f"{k} の {t} 秒にキーが無い(ある時刻: {' '.join(str(q[0]) for q in keys)})")
        keys.remove(hit[0]); log.append(f"{k}@{hit[0][0]}: 消した")
    for s in a.set:
        kt, v = kv(s); k, t = kv(kt, "@"); t, v = float(t), float(v); keys = track_of(d, k, make=True)
        hit = [q for q in keys if abs(q[0] - t) <= 0.02]
        if hit:
            log.append(f"{k}@{hit[0][0]}: {hit[0][1]} → {v:g}"); hit[0][1] = r3(v)
        else:
            keys.append([r3(t), r3(v)]); keys.sort(); log.append(f"{k}@{t:g}: キーを足した({v:g})")
    for s in a.scale:
        k, v = kv(s); v = float(v); R = rest(k)
        for q in track_of(d, k):
            q[1] = r3(R + (q[1] - R) * v)
        log.append(f"{k}: {v:g} 倍")
    if a.shift:
        shift_all(d, a.shift); log.append(f"全体を {a.shift:g} 秒後ろへ")
    if a.stretch:
        for keys in d["tracks"].values():
            for q in keys:
                q[0] = r3(q[0] * a.stretch)
        d["exprs"] = [[r3(x * a.stretch), r3(y * a.stretch), n] for x, y, n in d.get("exprs", [])]
        d["blinks"] = [r3(b * a.stretch) for b in d.get("blinks", [])]
        d["dur"] = r3(d.get("dur", 0) * a.stretch); log.append(f"時刻を {a.stretch:g} 倍")
    if a.antic:
        # 行ごとに: 動き始め(最後に「何もしない値」でいる時刻)・最初の山(同じ向きに一番大きくなるキー)を先に拾う
        plan = []
        for s in a.antic:
            k, v = kv(s); v = float(v); keys = track_of(d, k); R = rest(k)
            mv = next((i for i, q in enumerate(keys) if abs(q[1] - R) > 0.02), None)
            if mv is None:
                sys.exit(f"{k}: 動いていない行に、ためは足せない")
            start = keys[mv - 1][0] if mv > 0 else (0.0 if keys[0][0] > 0 else -0.001)          # 0 秒のキーからいきなり動く行は、そのキーごと後ろへずらす
            sg = 1 if keys[mv][1] > R else -1
            pk = mv
            while pk + 1 < len(keys) and (keys[pk + 1][1] - R) * sg > (keys[pk][1] - R) * sg:
                pk += 1
            val = R - v * (keys[pk][1] - R)
            lo, hi = (0, 1) if k in UNIT else (-1, 1)
            if not lo <= val <= hi:
                print(f"  {k}: 逆向きには動かせない行(値 {lo}〜{hi})。ためは足さない", file=sys.stderr); continue
            plan.append((k, start, keys[mv][0], val, keys[pk]))
        if plan and a.antic_sec > 0:
            shift_all(d, a.antic_sec, after=min(p[1] for p in plan) + 1e-6)
        for k, start, t1, val, peak in plan:
            keys = d["tracks"][k]; A = a.antic_sec
            if A > 0:
                # 動き始め start の後ろに A 秒の間ができている(自分より先に始まる行に合わせてずれた時は、動き始めの「何もしない」キーも一緒にずれているので、start に置き直す)
                keys[:] = [q for q in keys if not (start + 1e-6 < q[0] <= start + A + 1e-6 and abs(q[1] - rest(k)) <= 0.02)]
                if start > 0 and not any(abs(q[0] - start) < 1e-6 for q in keys):
                    keys.append([r3(start), rest(k)])
                keys.append([r3(max(start, 0) + A * 0.6), r3(val)])
            else:
                keys.append([r3(max(start, 0) + (t1 - max(start, 0)) * 0.4), r3(val)])
            keys.sort()
            log.append(f"{k}: ため {val:+.3f}(最初の山 {peak[1]:+.3f} @{peak[0]:g} の逆向き)")
    if a.clear_exprs:
        d["exprs"] = []; log.append("表情を全部消した")
    if a.clear_blinks:
        d["blinks"] = []; log.append("まばたきを全部消した")
    for s in a.expr:
        se, n = kv(s); x, y = se.split("-"); d.setdefault("exprs", []).append([r3(x), r3(y), n]); d["exprs"].sort(); log.append(f"表情 {n} {x}〜{y} 秒")
    for b in a.blink:
        d.setdefault("blinks", []).append(r3(b)); d["blinks"].sort(); log.append(f"まばたき {b:g} 秒")
    for k in ("exprs", "blinks"):
        if k in d and not d[k]:
            del d[k]
    last = max([q[0] for keys in d["tracks"].values() for q in keys] + [y for _, y, _ in d.get("exprs", [])] + d.get("blinks", []) + [0])
    if d.get("dur", 0) < last:
        d["dur"] = r3(last + 0.3); log.append(f"dur を {d['dur']} 秒に伸ばした(最後のキーより短かった)")
    for k, keys in d["tracks"].items():
        lo, hi = (0, 1) if k in UNIT else ((-0.8, 0.8) if k.startswith("body") else ((-0.9, 0.9) if k.startswith("head") else ((-1.5, 1.5) if k.startswith("gaze") else (-1, 1))))          # 目線は、ふだんの振り切り ±1 の先(±1.5)まで出せる
        over = [q for q in keys if not lo - 1e-9 <= q[1] <= hi + 1e-9]
        if over:
            print(f"  注意: {k} の値が出せる範囲 {lo}〜{hi} を超えている(頭打ちになる): " + " ".join(f"{q[1]}@{q[0]}" for q in over[:6]), file=sys.stderr)
    out = a.out or a.json
    Path(out).write_text(dump(d) + "\n")
    print(out + ":\n  " + ("\n  ".join(log) if log else "変更なし"))


# ---------- plot ----------
def cmd_plot(a):
    from PIL import Image, ImageDraw, ImageFont
    d = load(a.json); b = load(a.before) if a.before else None
    end = max(end_of(d), end_of(b) if b else 0)
    rows = [k for k in TRACKS if k in d["tracks"] or (b and k in b["tracks"])]
    cur = node({"cmd": "sample", "tracks": d["tracks"], "end": end})
    old = node({"cmd": "sample", "tracks": b["tracks"], "end": end}) if b else {}
    L, RH, W, TOP = 150, 110, 1500, 56
    Hh = TOP + RH * len(rows) + 70
    im = Image.new("RGB", (W, Hh), (255, 255, 255)); g = ImageDraw.Draw(im)
    f, fs = ImageFont.truetype(FONT, 18), ImageFont.truetype(FONT, 13)
    X = lambda t: L + (W - L - 30) * t / end
    g.text((12, 14), f"{d.get('name', '')} {d.get('label', '')}  {d.get('dur', 0):g} 秒" + (f"   灰色 = 前({Path(a.before).name})" if b else ""), font=f, fill=(30, 30, 30))
    for i, k in enumerate(rows):
        y0 = TOP + RH * i; lo, hi = (0, 1) if k in UNIT else (-1, 1)
        Y = lambda v: y0 + 8 + (RH - 16) * (hi - v) / (hi - lo)
        g.rectangle([L, y0 + 2, W - 30, y0 + RH - 2], fill=(247, 247, 247))
        g.text((10, y0 + 30), JP[k], font=f, fill=(40, 40, 40)); g.text((10, y0 + 56), k, font=fs, fill=(120, 120, 120))
        for v in ([0, 0.5, 1] if k in UNIT else [-1, -0.5, 0, 0.5, 1]):
            g.line([L, Y(v), W - 30, Y(v)], fill=(170, 170, 170) if v == rest(k) else (228, 228, 228))
            g.text((L - 30, Y(v) - 7), f"{v:g}", font=fs, fill=(150, 150, 150))
        t = 0.0
        while t <= end + 1e-6:
            g.line([X(t), y0 + 2, X(t), y0 + RH - 2], fill=(215, 215, 215) if abs(t - round(t)) < 1e-6 else (236, 236, 236)); t += 0.5
        if k in old:
            g.line([(X(j / 60), Y(v)) for j, v in enumerate(old[k]) if j / 60 <= end], fill=(170, 170, 170), width=2)
        if k in cur:
            g.line([(X(j / 60), Y(v)) for j, v in enumerate(cur[k]) if j / 60 <= end], fill=(29, 140, 240), width=3)
            for tt, v in d["tracks"][k]:
                g.ellipse([X(tt) - 4, Y(v) - 4, X(tt) + 4, Y(v) + 4], fill=(255, 255, 255), outline=(20, 90, 170), width=2)
    yb = TOP + RH * len(rows)
    for x, y, n in d.get("exprs", []):
        g.rectangle([X(x), yb + 6, X(y), yb + 26], fill=(255, 224, 160)); g.text((X(x) + 4, yb + 8), f"表情 {n}", font=fs, fill=(90, 60, 0))
    for bt in d.get("blinks", []):
        g.polygon([(X(bt) - 5, yb + 30), (X(bt) + 5, yb + 30), (X(bt), yb + 40)], fill=(200, 60, 60))
    g.text((10, yb + 8), "表情・まばたき▼", font=fs, fill=(120, 120, 120))
    g.line([X(d.get("dur", end)), TOP, X(d.get("dur", end)), yb + 42], fill=(220, 80, 80), width=2)
    t = 0.0
    while t <= end + 1e-6:
        if abs(t - round(t)) < 1e-6:
            g.text((X(t) - 4, yb + 46), f"{t:g}", font=fs, fill=(90, 90, 90))
        t += 0.5
    g.text((W - 60, yb + 46), "秒", font=fs, fill=(90, 90, 90))
    out = a.out or str(Path(a.json).with_suffix(".png"))
    im.save(out); print(out)


# ---------- preview ----------
async def run_preview(a):
    from PIL import Image, ImageDraw, ImageFont
    import kf_cdp
    d = load(a.json); b = load(a.before) if a.before else None
    sides = ([("act_b", b, "前")] if b else []) + [("act_a", d, "今" if b else "")]
    box = [float(v) for v in a.box.split(",")]
    S = a.size / box[3]; cw, ch = int(round(box[2] * S / 2)) * 2, int(round(a.size / 2)) * 2
    sec = max(end_of(x) for _, x, _ in sides) + a.tail
    fps = a.fps
    f = ImageFont.truetype(FONT, 22)
    async with kf_cdp.Page() as pg:
        for key, x, _ in sides:
            await pg.puppet(key, seed=a.seed)
            name = x.get("name") or "act"
            df = {k: v for k, v in x.items() if k != "name"}
            await pg.ev("(()=>{const p=window.__kfq[" + json.dumps(key) + f"],N={json.dumps(name)},D={json.dumps(df)};const h=p.rig.auto.human||{{}},A=h.acts||{{}};"
                        "p.rig.auto.human={...h,on:true,pose:{...(h.pose||{}),hold:[1e9,1e9]},gaze:{...(h.gaze||{}),camHold:[1e9,1e9]},acts:{...A,every:[1e9,1e9],custom:{...(A.custom||{}),[N]:D}}};"
                        f"p._hum=null;p.auto=true;p.lookAt(null);p.clearColor=[0.9,0.9,0.9,1];for(let i=0;i<90;i++)p.update(1/60);p.playAct(N);"
                        f"p.view={json.dumps(box)};p.canvas.width={cw};p.canvas.height={ch};return 1}})()")
        keys = [k for k, _, _ in sides]
        n = int(sec * fps) + 1
        ff = None
        if a.out:
            ff = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{cw * len(sides)}x{ch}", "-r", str(fps), "-i", "-",
                                   "-pix_fmt", "yuv420p", "-crf", "16", a.out], stdin=subprocess.PIPE)
        every = max(1, round(a.every * fps)); tiles = []
        for i in range(n):
            us = await pg.ev("(()=>" + json.dumps(keys) + f".map(k=>{{const p=window.__kfq[k];if({i})p.update({1 / fps});p.render();return p.canvas.toDataURL('image/jpeg',0.92)}}))()")
            ims = [Image.open(io.BytesIO(base64.b64decode(u.split(",")[1]))).convert("RGB") for u in us]
            if ff:
                row = Image.new("RGB", (cw * len(ims), ch), (255, 255, 255))
                for j, im in enumerate(ims):
                    row.paste(im, (cw * j, 0))
                    if sides[j][2]:
                        g = ImageDraw.Draw(row); g.rectangle([cw * j, 0, cw * j + 60, 40], fill=(255, 255, 255)); g.text((cw * j + 14, 8), sides[j][2], font=f, fill=(40, 40, 40))
                ff.stdin.write(row.tobytes())
            if a.frames and i % every == 0:
                tiles.append((i / fps, ims))
        if ff:
            ff.stdin.close(); ff.wait(); print(a.out)
        if a.frames:
            th = a.tile; tw = round(cw * th / ch); cols = a.cols; nr = -(-len(tiles) // cols); R = len(sides)
            sheet = Image.new("RGB", (60 + tw * cols, (th * R + 14) * nr), (255, 255, 255)); g = ImageDraw.Draw(sheet); fs = ImageFont.truetype(FONT, 16)
            for i, (t, ims) in enumerate(tiles):
                r, c = divmod(i, cols)
                for j, im in enumerate(ims):
                    x, y = 60 + tw * c, (th * R + 14) * r + th * j
                    sheet.paste(im.resize((tw, th), Image.LANCZOS), (x, y))
                    if j == 0:
                        g.rectangle([x, y, x + 58, y + 22], fill=(255, 255, 255)); g.text((x + 4, y + 2), f"{t:.2f}", font=fs, fill=(40, 40, 40))
                    if c == 0 and sides[j][2]:
                        g.text((16, y + th // 2 - 10), sides[j][2], font=f, fill=(40, 40, 40))
            sheet.save(a.frames); print(a.frames)


def cmd_preview(a):
    if not (a.out or a.frames):
        sys.exit("--out 動画.mp4 か --frames 絵.png を付ける")
    os.environ["AI_RIG_MODEL"] = a.model          # kf_model(kf_cdp が読む)は、読み込んだ時の環境変数でキャラを決める
    sys.path.insert(0, str(Path(__file__).parent))
    asyncio.run(run_preview(a))


# ---------- save ----------
DEC = json.JSONDecoder()


def ws(t, i):
    while t[i] in " \t\r\n":
        i += 1
    return i


def member(t, i, key):
    """t[i] = '{' の中から key の値の範囲 (始め, 終わり) を探す。無ければ (None, 閉じ括弧の位置, 項目の数)"""
    j = ws(t, i + 1); n = 0
    while t[j] != "}":
        k, j = DEC.raw_decode(t, j); j = ws(t, j)
        j = ws(t, j + 1)          # ':'
        _, e = DEC.raw_decode(t, j)
        if k == key:
            return (j, e), None, None
        n += 1; j = ws(t, e)
        if t[j] == ",":
            j = ws(t, j + 1)
    return None, j, n


def splice_custom(text, change):
    """rig.json の字 text の auto.human.acts.custom だけを書き換えた字を返す。change = { 名前: 仕草 | None(消す) }"""
    m = re.search(r"\n([ \t]+)\"", text); unit = m.group(1) if m else " "
    i, path = ws(text, 0), ["auto", "human", "acts", "custom"]
    for depth, key in enumerate(path):
        span, close, n = member(text, i, key)
        if span is None:
            if depth < 2:
                sys.exit(f"rig.json に {'.'.join(path[:depth + 1])} が無い(人間らしい通常モードの無いキャラ)")
            custom = {k: v for k, v in change.items() if v is not None}
            val = custom
            for k in reversed(path[depth + 1:]):
                val = {k: val}
            body = dump(val).replace("\n", "\n" + unit * (depth + 1))
            head = text[:close].rstrip()
            return head + ("," if n else "") + "\n" + unit * (depth + 1) + json.dumps(key) + ": " + body + "\n" + unit * depth + text[close:]
        if depth == len(path) - 1:
            custom = json.loads(text[span[0]:span[1]])
            for k, v in change.items():
                if v is None:
                    custom.pop(k, None)
                else:
                    custom[k] = v
            return text[:span[0]] + dump(custom).replace("\n", "\n" + unit * (depth + 1)) + text[span[1]:]
        i = span[0]


def cmd_save(a):
    change = {}
    if a.json:
        d = load(a.json); name = a.name or d.get("name")
        if not name or not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*", name):
            sys.exit("仕草の名前(英数字)が要る: json の name か --name")
        change[name] = {k: v for k, v in d.items() if k != "name"}
    for n in a.remove:
        change[n] = None
    if not change:
        sys.exit("入れる json か、--remove <名前> を書く")
    models = ALL if a.model == ["all"] else a.model
    for m in models:
        p = ROOT / "models" / m / "rig.json"
        text = p.read_text()          # 書く直前に読み直す
        new = splice_custom(text, change)
        A, B = json.loads(text), json.loads(new)          # 書く前に確かめる: 変わったのは auto.human.acts.custom だけ
        want = dict((A["auto"]["human"].get("acts") or {}).get("custom") or {})
        for k, v in change.items():
            want.pop(k, None) if v is None else want.__setitem__(k, v)
        assert B["auto"]["human"]["acts"]["custom"] == want, "custom の中身が違う"
        B["auto"]["human"]["acts"].pop("custom"); (A["auto"]["human"].get("acts") or {}).pop("custom", None)
        if not B["auto"]["human"]["acts"] and "acts" not in A["auto"]["human"]:
            B["auto"]["human"].pop("acts")
        assert A == B, "custom の外が変わってしまう(書かずにやめた)"
        p.write_text(new)
        print(f"models/{m}/rig.json: " + "・".join(f"{k} を{'消した' if v is None else '入れた'}" for k, v in change.items()) + f"(custom は今 {' '.join(want) or '空'})")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    p = sp.add_parser("export"); p.add_argument("act"); p.add_argument("--out"); p.add_argument("--model"); p.add_argument("--seed", type=int, default=1)
    p = sp.add_parser("list"); p.add_argument("--model")
    p = sp.add_parser("edit"); p.add_argument("json"); p.add_argument("--out")
    for f in ("name", "label", "vowel"):
        p.add_argument("--" + f)
    for f in ("weight", "dur", "shift", "stretch"):
        p.add_argument("--" + f, type=float)
    for f in ("set", "scale", "antic", "drop", "expr"):
        p.add_argument("--" + f, action="append", default=[])
    p.add_argument("--del", dest="delete", action="append", default=[]); p.add_argument("--blink", action="append", type=float, default=[])
    p.add_argument("--antic-sec", type=float, default=0.3); p.add_argument("--clear-exprs", action="store_true"); p.add_argument("--clear-blinks", action="store_true")
    p = sp.add_parser("plot"); p.add_argument("json"); p.add_argument("--before"); p.add_argument("--out")
    p = sp.add_parser("preview"); p.add_argument("json"); p.add_argument("--model", required=True); p.add_argument("--before"); p.add_argument("--out"); p.add_argument("--frames")
    p.add_argument("--fps", type=int, default=32); p.add_argument("--size", type=int, default=720); p.add_argument("--box", default="130,-60,700,1020"); p.add_argument("--tail", type=float, default=0.8)
    p.add_argument("--every", type=float, default=0.25); p.add_argument("--tile", type=int, default=300); p.add_argument("--cols", type=int, default=12); p.add_argument("--seed", type=int, default=7)
    p = sp.add_parser("save"); p.add_argument("json", nargs="?"); p.add_argument("--model", nargs="+", required=True); p.add_argument("--name"); p.add_argument("--remove", action="append", default=[])
    a = ap.parse_args()
    {"export": cmd_export, "list": cmd_list, "edit": cmd_edit, "plot": cmd_plot, "preview": cmd_preview, "save": cmd_save}[a.cmd](a)


if __name__ == "__main__":
    main()
