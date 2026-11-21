"""声 → 口パク(runtime/lipsync.js)を確かめる・動画にする道具。

物差しは runtime/lipsync.js そのもの(node で同じファイルを動かす。Python 側に同じ計算の写しは持たない)。

  R="uv run -q --with websockets --with pillow --with numpy --with scipy python"   # zsh では関数にするか、そのまま打つ
  $R tools/kf_lipsync.py analyze --audio <wav/mp3> [--mode track|live] [--fps 30] [--out 表.csv|.json]
      音声 → コマごとの母音・開き・無音の表。track = 前もって全部解析(音声ファイルで口パク・動画の書き出しと同じ)、
      live = マイクと同じ実時間の処理(1 コマずつ・先は見ない)
  $R tools/kf_lipsync.py score [--cases docs/qa/lipsync/cases_ai.json] [--voices Kyoko,Flo] [--out docs/qa/lipsync/score.md]
      正解のある音声での当たり率。macOS の say で「ああああ」…「あいうえお」・短い文を作り(一時フォルダ)、
      --cases の音声(読みがなつき。あいの TTS の声など)も足す
      - 伸ばした母音: 声の出ているコマのうち、正しい母音だったコマの割合
      - 文: 読みがなから作った母音の並び(同じ母音の続きは 1 つ。ん・っ は数えない)と、出てきた母音の並びを、
            順番を保ったまま突き合わせて(LCS)、正解の母音のうち当たった割合。( ) の中は、出てきた母音のうち余計だった割合
  $R tools/kf_lipsync.py render --audio <wav/mp3> --out <mp4> [--fps 30] [--bg '#e6e6e6'] [--size 720] [--mode vowel|level] [--compare]
      音声 → 口パクした動画(音声つき)。画面に出さないパペット(kf_cdp.py)をコマ送りで撮る。まばたき・揺れは自動のまま。
      --mode level = 前の作り(声の大きさだけ・母音はずっと あ)。--compare = 左に前・右に後を並べる。
      撮り方: 動画の 1 コマごとに、口の値(母音・開き)を入れて時間を進める(1 コマを 4 つに刻む)→ 描いて撮る。止まった姿を直接は描かない
      (口のなめらかな切り替え visemes.smooth は、時間を進める中でだけ効く)。--lead = 口を声より早く動かす秒、--no-smooth / --rev <版> = 比べる用。
      書き出した後に確かめて出す物: 口の絵の幅・高さが 1 コマで動いた量(px)・絵と声のずれ(コマ。1 コマを超えたら終了コード 1)・音声と絵の始まりと長さ

  既製品 wLipSync(runtime/vendor/wlipsync・runtime/lipsync_wlip.js)と比べる:
  $R tools/kf_lipsync.py wlip-calib [--cases docs/qa/lipsync/cases_ai.json] [--out models/<キャラ>/wlipsync_profile.json]
      その声のプロファイル(MFCC の見本)を作る。読みがなで割り当てた区間(自作の強制アラインメント)から、母音ごとの MFCC を切り出す
  $R tools/kf_lipsync.py analyze --engine wlip …  /  render --softs 0,1 --wlip …  /  graph --softs 0,1 --wlip …   # 列・線に wLipSync を足す
  $R tools/kf_lipsync.py style-score --audio <wav> --text <読みがな> [--softs 0,1,pro] [--opt '{"pro":{"hold":0.125}}']   # 自作の段(既定 / SOFT 1 / プロの型)の数字の表
  $R tools/kf_lipsync.py wlip-score --audio <wav> --text <読みがな> [--cases …]   # 自作(既定)/ 自作 SOFT 1 / wLipSync の数字の表(Markdown)

Chrome(CDP 9477)を使うのは render だけ。analyze と score は node と ffmpeg だけ。
"""
import argparse, asyncio, csv, json, math, shutil, subprocess, sys, tempfile
from pathlib import Path
import kf_model

ROOT = Path(__file__).resolve().parents[1]
SR = 48000
VOW = "aiueo"

SOFT_NAME = ["今(97087d4)", "やわらか", "もっとやわらか"]
WLIP_PROFILE = kf_model.DIR / "wlipsync_profile.json"
WLIP_WASM = ROOT / "runtime/vendor/wlipsync/dist/wlipsync.wasm"
WLIP_LIB = ROOT / "runtime/lipsync_wlip.js"
WLIP_NAME = "既製品 wLipSync"
PRO_NAME = "プロの型"


def soft_opt(lv):
    """--softs の 1 つ("0"・"1"・"2"・"pro")→ lipsync.js の設定"""
    return {"style": "pro"} if lv == "pro" else {"style": "own", "soft": int(lv)}


OPT = {}    # --opt で runtime/lipsync.js の設定を上書きして試す(例: --opt '{"minHold":0.1}')

NODE = r"""
import { LipSync, analyzeTrack } from %(lib)s;
import { readFileSync } from 'node:fs';
const [raw, mode, fpsS, optS] = process.argv.slice(2), fps = +fpsS, sr = %(sr)d, opt = JSON.parse(optS || '{}');
const b = readFileSync(raw), x = new Float32Array(b.buffer, b.byteOffset, b.length >> 2);
let rows;
let meta = {};
if (mode === 'wlip') {
  // 既製品 wLipSync(読みがなは使えない)。opt.profile = プロファイルのパス、opt.wlip = runtime/lipsync_wlip.js の設定の上書き
  const { analyzeTrackW } = await import(%(wlib)s);
  const tr = await analyzeTrackW(x, sr, JSON.parse(readFileSync(opt.profile, 'utf8')), readFileSync(%(wasm)s), opt.wlip || {});
  rows = tr.frames(fps);
  meta = { engine: 'wlipsync', aligned: false, segments: null, step: tr.step, lead: tr.lead, open: Array.from(tr.open, (v) => +v.toFixed(3)), level: Array.from(tr.level, (v) => +v.toFixed(3)), vowel: tr.vowel.join('') };
}
else if (mode === 'track') {
  const tr = analyzeTrack(x, sr, opt); rows = tr.frames(fps); if (rows[0]) rows[0].scale = +tr.scale.toFixed(3);
  // 10 ms ごとの生の列(グラフ・点検用)と、読みがなで割り当てた区間
  meta = { aligned: !!tr.aligned, segments: tr.segments, step: tr.step, lead: tr.lead, vowel: tr.vowel.join(''), open: Array.from(tr.open, (v) => +v.toFixed(3)), level: tr.level ? Array.from(tr.level, (v) => +v.toFixed(3)) : null };
}
else {
  // マイクと同じ: 1 コマごとに、その時刻までの最新 2048 個だけを渡す
  // 声の主への合わせ(倍率)は、話し始めて数秒で落ち着く。短い音声でも落ち着いた後を測るため、1 回空回しして倍率だけ引き継ぐ
  const ls = new LipSync(sr, opt), W = 2048, buf = new Float32Array(W);
  for (let pass = 0; pass < 2; pass++) {
  const sc = ls.scale; ls.reset(); ls.scale = sc; rows = [];
  for (let k = 0; k / fps < x.length / sr; k++) {
    const e = Math.round(k / fps * sr);
    for (let j = 0; j < W; j++) { const q = e - W + j; buf[j] = q >= 0 && q < x.length ? x[q] : 0; }
    const t0 = performance.now(), r = ls.process(buf, 1 / fps), ms = performance.now() - t0;
    rows.push({ t: k / fps, vowel: r.vowel, open: +r.open.toFixed(3), silent: r.silent, voiced: r.voiced, f1: Math.round(r.f1), f2: Math.round(r.f2), scale: +r.scale.toFixed(3), ms: +ms.toFixed(3) });
  }
  }
}
console.log(JSON.stringify({ rows, meta }));
"""


def decode(audio, raw):
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(audio), "-ac", "1", "-ar", str(SR), "-f", "f32le", str(raw)], check=True)


def lib_of(rev, tmp):
    """rev の runtime/lipsync.js を一時フォルダに書き出す(前の版と比べる時)。None = 作業ツリーの今のファイル"""
    if not rev:
        return ROOT / "runtime/lipsync.js"
    f = Path(tmp) / f"lipsync_{rev.replace('/', '_').replace('~', '-')}.mjs"
    if not f.exists():
        f.write_bytes(subprocess.run(["git", "-C", str(ROOT), "show", f"{rev}:runtime/lipsync.js"], capture_output=True, check=True).stdout)
    return f


def analyze(audio, mode="track", fps=30, tmp=None, text=None, rev=None, meta=False, opt=None):
    """音声 → [{t, vowel, open, silent, ...}](runtime/lipsync.js を node で動かす)。text = 読みがな(強制アラインメント)。meta=True で (表, 区間など) を返す"""
    own = tmp is None
    tmp = Path(tmp or tempfile.mkdtemp(prefix="kflip_"))
    try:
        raw = tmp / "a.f32"
        decode(audio, raw)
        js = tmp / "run.mjs"
        js.write_text(NODE % {"lib": json.dumps(lib_of(rev, tmp).as_uri()), "sr": SR, "wlib": json.dumps(WLIP_LIB.as_uri()), "wasm": json.dumps(str(WLIP_WASM))})
        r = subprocess.run(["node", str(js), str(raw), mode, str(fps), json.dumps({**OPT, **(opt or {}), **({"text": text} if text else {})}, ensure_ascii=False)], capture_output=True, text=True)
        if r.returncode:
            sys.exit(r.stderr)
        j = json.loads(r.stdout)
        if isinstance(j, list):                       # 前の版(表だけを返す)
            j = {"rows": j, "meta": {}}
        return (j["rows"], j["meta"]) if meta else j["rows"]
    finally:
        if own:
            shutil.rmtree(tmp, ignore_errors=True)


# ---- 読みがな → 母音の並び ----
ROWS = {"a": "あかさたなはまやらわがざだばぱぁゃゎ", "i": "いきしちにひみりぎじぢびぴぃ", "u": "うくすつぬふむゆるぐずづぶぷぅゅゔ",
        "e": "えけせてねへめれげぜでべぺぇ", "o": "おこそとのほもよろをごぞどぼぽぉょ"}
K2V = {k: v for v, ks in ROWS.items() for k in ks}
SMALL = "ぁぃぅぇぉゃゅょゎ"


def kana_vowels(text):
    """ひらがな・カタカナ → 母音の並び(同じ母音の続きは 1 つにまとめる。ん・っ・記号は数えない。ー は前の母音)"""
    out = []
    for ch in text:
        if "ァ" <= ch <= "ヶ":
            ch = chr(ord(ch) - 0x60)
        if ch == "ー":
            continue
        v = K2V.get(ch)
        if not v:
            if ch in "、。!?!? ・":
                out.append("|")                       # 息つぎ。同じ母音でも区切る
            continue
        if ch in SMALL and out and out[-1] != "|":
            out[-1] = v                               # きゃ・じゅ・てぃ: 前の子音に付く
        else:
            out.append(v)
    seq = []
    for v in out:
        if v == "|":
            if seq and seq[-1] != "|":
                seq.append("|")
        elif not seq or seq[-1] != v:
            seq.append(v)
    return [v for v in seq if v != "|"]


def got_vowels(rows):
    """出てきた表 → 母音の並び(無音をはさんだら同じ母音でも区切る)"""
    seq, prev = [], None
    for r in rows:
        if r["silent"] or r["open"] < 0.1:
            prev = None
            continue
        if r["vowel"] != prev:
            seq.append(r["vowel"]); prev = r["vowel"]
    out = []
    for v in seq:                                      # 正解の方が「続きは 1 つ」なので、こちらも同じにそろえる
        if not out or out[-1] != v:
            out.append(v)
    return out


def lcs(a, b):
    d = [[0] * (len(b) + 1) for _ in range(len(a) + 1)]
    for i in range(len(a)):
        for j in range(len(b)):
            d[i + 1][j + 1] = d[i][j] + 1 if a[i] == b[j] else max(d[i][j + 1], d[i + 1][j])
    return d[-1][-1]


def flips(rows, fps):
    """母音が 1 秒に何回変わったか(声の出ている所だけ)と、いちばん短い保持(秒)"""
    n = c = 0; prev = None; run = 0; short = 9
    for r in rows:
        if r["silent"]:
            prev = None; run = 0
            continue
        n += 1
        if prev is not None and r["vowel"] != prev:
            c += 1; short = min(short, run / fps); run = 0
        run += 1; prev = r["vowel"]
    return (c / (n / fps) if n else 0), (short if short < 9 else 0)


def say(voice, text, path):
    subprocess.run(["say", "-v", voice, "-o", str(path), text], check=True)


SENT = [("あいうえお", "あいうえお"), ("こんにちは、わたしはあいです", "こんにちわ、わたしわあいです"), ("あおいそらとしろいくも", "あおいそらとしろいくも"),
        ("きょうはいいてんきですね", "きょおわいいてんきですね"), ("おかあさんとえきまであるく", "おかあさんとえきまであるく")]


def cmd_score(args):
    tmp = Path(tempfile.mkdtemp(prefix="kflip_"))
    L = []
    P = L.append
    try:
        voices = [v for v in args.voices.split(",") if v]
        P("# 口パク(声からあいうえお)の当たり率\n")
        P(f"物差し: `tools/kf_lipsync.py score`(runtime/lipsync.js を node で動かす)。fps {args.fps}。track = 前もって全部解析(音声ファイル・動画)、live = マイクと同じ実時間\n")
        # ① 伸ばした母音
        P("## 伸ばした母音(声の出ているコマのうち、正しい母音だった割合 %)\n")
        P("| 声 | 作り | あ | い | う | え | お | 平均 |\n|---|---|---|---|---|---|---|---|")
        tot = {"track": [0, 0], "live": [0, 0]}
        per = {m: {v: [0, 0] for v in VOW} for m in tot}
        for vo in voices:
            for mode in ("track", "live"):
                cells = []
                for v, kana in zip(VOW, "あいうえお"):
                    f = tmp / f"{vo}_{v}.aiff"
                    if not f.exists():
                        say(vo, kana * 6, f)
                    rows = [r for r in analyze(f, mode, args.fps, tmp) if not r["silent"] and r["open"] >= 0.1]
                    ok = sum(r["vowel"] == v for r in rows)
                    cells.append(100 * ok / max(1, len(rows)))
                    tot[mode][0] += ok; tot[mode][1] += len(rows)
                    per[mode][v][0] += ok; per[mode][v][1] += len(rows)
                P(f"| {vo} | {mode} | " + " | ".join(f"{c:.0f}" for c in cells) + f" | {sum(cells) / 5:.0f} |")
        for mode in tot:
            P(f"| 全部の声 | {mode} | " + " | ".join(f"{100 * per[mode][v][0] / max(1, per[mode][v][1]):.0f}" for v in VOW) + f" | **{100 * tot[mode][0] / max(1, tot[mode][1]):.1f}** |")
        # ② 文
        cases = [(vo, text, kana, None) for vo in voices for text, kana in SENT]
        if args.cases:
            cj = json.loads(Path(args.cases).read_text())
            base = Path(cj.get("base", "")).expanduser()
            cases += [(cj.get("name", "cases"), c["kana"], c["kana"], base / c["file"]) for c in cj["cases"] if (base / c["file"]).exists()]
        P("\n## 文(正解の母音のうち当たった割合 %。( ) = 出てきた母音のうち余計だった割合 %)\n")
        P("| 声 | 文 | 正解の母音 | track | live | live の切り替え(回/秒・最短の保持 秒) |\n|---|---|---|---|---|---|")
        agg = {}
        for vo, text, kana, f in cases:
            if f is None:
                f = tmp / f"{vo}_s{abs(hash(text)) % 99999}.aiff"
                say(vo, text, f)
            exp = kana_vowels(kana)
            cell = {}
            for mode in ("track", "live"):
                rows = analyze(f, mode, args.fps, tmp)
                got = got_vowels(rows)
                m = lcs(exp, got)
                a = agg.setdefault((vo, mode), [0, 0, 0])
                a[0] += m; a[1] += len(exp); a[2] += len(got)
                cell[mode] = f"{100 * m / len(exp):.0f} ({100 * (len(got) - m) / max(1, len(got)):.0f})"
                if mode == "live":
                    fl = flips(rows, args.fps)
                    ms = max(r.get("ms", 0) for r in rows[5:] or rows)
            P(f"| {vo} | {text} | {''.join(exp)} | {cell['track']} | {cell['live']} | {fl[0]:.1f}・{fl[1]:.2f} |")
        P("\n### 声ごとの合計\n\n| 声 | 作り | 当たり % | 余計 % | 母音の数 |\n|---|---|---|---|---|")
        for (vo, mode), (m, e, g) in agg.items():
            P(f"| {vo} | {mode} | **{100 * m / e:.0f}** | {100 * (g - m) / max(1, g):.0f} | {e} |")
        P(f"\n1 コマの重さ(live・node・最後の文の最大): {ms:.2f} ms")
        if args.cases:
            # 拍ごとの開け閉め: 読みがなで割り当てた時刻を正解に、前の版・読みなし・マイクの作り・読みあり を並べる
            P("\n## 拍ごとの開け閉め(読みがなつきの音声。正解 = 読みがなで割り当てた時刻)\n")
            P(f"- 開け閉め/秒 = 開きの山の数 ÷ 声の出ている秒(正解の拍/秒 と比べる)。閉じ = 閉じるべき所(ま・ば・ぱ行の子音・その前の ん・っ)で開きが 0.16(口の絵が閉じる所)より下がった割合")
            P(f"- 前の版 = {args.before}(読みなし)/ 読みなし = 今の analyzeTrack / マイク = 今の実時間 / 読みあり = 今の強制アラインメント(正解と同じ時刻を使うので、閉じは作りどおりかの確かめ)\n")
            P("| 文 | 拍/秒 | 前の版 | 読みなし | マイク | 読みあり | 閉じ 前の版 | 読みなし | マイク | 読みあり |\n|---|---|---|---|---|---|---|---|---|---|")
            tot = {}
            for c in cj["cases"]:
                f = base / c["file"]
                if not f.exists():
                    continue
                _, truth = analyze(f, "track", 100, tmp, text=c["kana"], meta=True)
                cols = {}
                _, m0 = analyze(f, "track", 100, tmp, rev=args.before, meta=True)
                rows0 = analyze(f, "track", 100, tmp, rev=args.before)
                cols["前の版"] = mora_metrics(truth, m0.get("open") or [r["open"] for r in rows0], 0.01, 0.03 if m0.get("open") else 0)
                _, m1 = analyze(f, "track", 100, tmp, meta=True)
                cols["読みなし"] = mora_metrics(truth, m1["open"], 0.01, 0.03)
                live = analyze(f, "live", 100, tmp)
                cols["マイク"] = mora_metrics(truth, [r["open"] for r in live], 0.01, 0)
                cols["読みあり"] = mora_metrics(truth, truth["open"], 0.01, 0.03)
                r0 = cols["読みあり"]
                P(f"| {c['kana']} | {r0['mora_rate']:.1f} | " + " | ".join(f"{cols[k]['opens'] / r0['speech']:.1f}" for k in cols) + " | " + " | ".join(f"{cols[k]['shut_ok']}/{cols[k]['shut']}" for k in cols) + " |")
                for k, v in cols.items():
                    t = tot.setdefault(k, [0, 0, 0, 0, 0])
                    t[0] += v["opens"]; t[1] += r0["speech"]; t[2] += v["shut_ok"]; t[3] += v["shut"]; t[4] += r0["morae"]
            t = tot["読みあり"]
            P(f"| **合計** | **{t[4] / t[1]:.1f}** | " + " | ".join(f"**{v[0] / v[1]:.1f}**" for v in tot.values()) + " | " + " | ".join(f"**{v[2]}/{v[3]}({100 * v[2] / max(1, v[3]):.0f}%)**" for v in tot.values()) + " |")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    text = "\n".join(L) + "\n"
    print(text)
    if args.out:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(text)


# ---- 拍(モーラ)ごとの開け閉めの点検: 読みがなで割り当てた時刻(A)を正解にする ----
def open_peaks(op, step, prom=0.12):
    """開きの山の数(前後の谷より prom 以上高い山)= 口を開けた回数"""
    n, last_min, peak, up = 0, 0.0, 0.0, False
    for v in op:
        if up:
            if v > peak:
                peak = v
            elif v < peak - prom:
                n += 1; up = False; last_min = v
        else:
            if v < last_min:
                last_min = v
            elif v > last_min + prom:
                up = True; peak = v
    return n + (1 if up else 0)


def mora_metrics(meta_truth, op, step, lead):
    """正解の区間(meta_truth["segments"])に対して、開きの列 op(step 秒ごと・lead 秒早めてある)を点検する"""
    segs = meta_truth["segments"]
    speech = sum(s["t1"] - s["t0"] for s in segs if not s.get("pause", s["type"] == "SIL"))
    morae = sum(1 for s in segs if s["type"] in ("V", "N", "Q"))
    at = lambda t: op[min(len(op) - 1, max(0, round((t - lead) / step)))]
    shut = [s for s in segs if s.get("closed")]       # ま・ば・ぱ行の子音・ん(次が ま・ば・ぱ行)・っ
    ok = 0
    for s in shut:
        a, b = s["t0"] - 0.02, s["t1"] + 0.02
        ok += min(at(a + (b - a) * k / 8) for k in range(9)) < 0.16
    return {"morae": morae, "speech": speech, "mora_rate": morae / max(1e-6, speech), "opens": open_peaks(op, step), "shut": len(shut), "shut_ok": ok}


def cmd_graph(args):
    """音の山(声の大きさ)と口の開きを 1 枚に: 灰 = 声の大きさ / 赤 = 今の開き / 青 = 前の版の開き / 縦線と字 = 読みがなで割り当てた拍"""
    from PIL import Image, ImageDraw, ImageFont
    text = Path(args.text).read_text() if args.text and Path(args.text).is_file() else args.text
    tmp = Path(tempfile.mkdtemp(prefix="kflip_"))
    try:
        _, new = analyze(args.audio, "track", 100, tmp, text=text, meta=True)
        extra = [(3 if lv == "pro" else int(lv), analyze(args.audio, "track", 100, tmp, text=text, meta=True, opt=soft_opt(lv))[1]) for lv in (args.softs.split(",") if args.softs else []) if lv != "0"]
        old = analyze(args.audio, "track", 100, tmp, rev=args.before, meta=True)[1] if args.before else None
        wl = analyze_wlip(args.audio, 100, tmp, meta=True, wopt=json.loads(args.wopt))[1] if args.wlip else None
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    step, lead = new["step"], new["lead"]
    n = len(new["open"]); dur = n * step
    per = args.row; rows = math.ceil(dur / per); W, RH, M = 2000, 250, 46
    im = Image.new("RGB", (W, rows * RH + 60), (255, 255, 255)); d = ImageDraw.Draw(im)
    try:
        font = ImageFont.truetype("/System/Library/Fonts/ヒラギノ角ゴシック W6.ttc", 19); small = ImageFont.truetype("/System/Library/Fonts/ヒラギノ角ゴシック W3.ttc", 15)
    except OSError:
        font = small = ImageFont.load_default()
    if extra or wl:
        d.text((M, 28), "やわらかさの段: 赤 = 今  緑 = やわらか  青 = もっとやわらか" + ("   橙 = プロの型(絵 4 枚を保持して入れ替え)" if any(lv == 3 for lv, _ in extra) else "") + ("   紫 = 既製品 wLipSync(読みがなは使えない。画面に出る時刻にそろえて描いた)" if wl else ""), fill=(40, 40, 40), font=small)
    d.text((M, 8), f"灰 = 声の大きさ  赤 = 口の開き(今{'・読みがなで割り当て' if new.get('aligned') else ''})  青 = 口の開き({args.before or '-'})  字 = 拍(緑の帯 = 閉じる所)。時刻は声のまま(動画ではここから {lead * 1000:.0f} ms 早めて口に入れる)", fill=(40, 40, 40), font=small)
    X = lambda t, r: M + (t - r * per) / per * (W - 2 * M)
    for r in range(rows):
        y1 = 50 + r * RH + RH - 36; y0 = y1 - (RH - 80)
        Y = lambda v: y1 - min(1.2, v) / 1.2 * (y1 - y0)
        i0, i1 = round(r * per / step), min(n, round((r + 1) * per / step))
        for g in new.get("segments") or []:
            if g["t1"] <= r * per or g["t0"] >= (r + 1) * per:
                continue
            xa, xb = X(max(g["t0"], r * per), r), X(min(g["t1"], (r + 1) * per), r)
            if g.get("closed"):
                d.rectangle([xa, y0, xb, y1], fill=(205, 240, 205))
            if g["type"] in ("V", "N", "Q"):
                d.text(((xa + xb) / 2 - 9 * len(g["kana"]), y0 - 26), g["kana"], fill=(0, 0, 0), font=font)
            if g["type"] != "SIL":
                d.line([xa, y0, xa, y1], fill=(200, 200, 200) if g["type"] == "V" else (150, 150, 150))
        lv = new.get("level") or []
        pts = [(X(i * step, r), Y(min(1.2, lv[i]))) for i in range(i0, i1)] if lv else []
        if pts:
            d.polygon([(pts[0][0], y1)] + pts + [(pts[-1][0], y1)], fill=(215, 215, 215))
        if old and old.get("open"):
            d.line([(X(i * step, r), Y(old["open"][max(0, min(len(old["open"]) - 1, i))])) for i in range(i0, i1)], fill=(60, 110, 230), width=2)
        d.line([(X(i * step, r), Y(new["open"][i])) for i in range(i0, i1)], fill=(225, 40, 40), width=3 if not extra else 2)
        for lv, mt in extra:
            d.line([(X(i * step, r), Y(mt["open"][i])) for i in range(i0, i1)], fill=[(0, 0, 0), (20, 150, 60), (40, 90, 230), (235, 130, 0)][lv], width=3)
        if wl:
            sh = round((wl["lead"] - lead) / step)    # wLipSync は解析が遅れる分だけ余計に早めて引く。自作と同じ「画面に出る時刻」で重ねる
            d.line([(X(i * step, r), Y(wl["open"][max(0, min(len(wl["open"]) - 1, i + sh))])) for i in range(i0, i1)], fill=(150, 50, 200), width=3)
        d.line([M, y1, W - M, y1], fill=(0, 0, 0))
        for k in range(int(per * 2) + 1):
            t = r * per + k * 0.5
            d.text((X(t, r) - 12, y1 + 6), f"{t:.1f}", fill=(90, 90, 90), font=small)
    out = Path(args.out); out.parent.mkdir(parents=True, exist_ok=True)
    im.save(out)
    print(out)


def cmd_analyze(args):
    text = Path(args.text).read_text() if args.text and Path(args.text).is_file() else args.text
    rows, meta = analyze_wlip(args.audio, args.fps, meta=True) if args.engine == "wlip" else analyze(args.audio, args.mode, args.fps, text=text, meta=True)
    if meta.get("segments"):
        print("拍: " + " ".join(f"{g['kana'] or '_'}{g['t0']:.2f}" for g in meta["segments"] if g["type"] in ("V", "N", "Q", "SIL")), file=sys.stderr)
    if args.out and args.out.endswith(".json"):
        Path(args.out).write_text(json.dumps(rows, ensure_ascii=False))
    else:
        f = open(args.out, "w", newline="") if args.out else sys.stdout
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader(); w.writerows(rows)
    fl = flips(rows, args.fps)
    print(f"{len(rows)} コマ・母音の並び {''.join(got_vowels(rows))}・切り替え {fl[0]:.1f} 回/秒・最短の保持 {fl[1]:.2f} 秒", file=sys.stderr)


# ---- 既製品 wLipSync(runtime/lipsync_wlip.js)----
def analyze_wlip(audio, fps=30, tmp=None, meta=False, profile=None, wopt=None):
    """音声 → wLipSync の表(analyze と同じ形)。profile = プロファイルのパス、wopt = runtime/lipsync_wlip.js の設定の上書き"""
    return analyze(audio, "wlip", fps, tmp, meta=meta, opt={"profile": str(profile or WLIP_PROFILE), "wlip": wopt or {}})


NODE_CALIB = r"""
// その声の wLipSync のプロファイルを作る: 読みがなで割り当てた区間(自作の強制アラインメント)→ 窓の真ん中がその区間の中にあるコマの MFCC を集める
import { analyzeTrack } from %(lib)s;
import { mfccFrames } from %(wlib)s;
import { readFileSync } from 'node:fs';
const [listS, countS] = process.argv.slice(2), sr = %(sr)d, count = +countS, wasm = readFileSync(%(wasm)s);
const P = { targetSampleRate: 16000, sampleCount: 1024, melFilterBankChannels: 30, compareMethod: 2, useStandardization: false };   // uLipSync の既定(コサイン類似度)
// 音素の並び: 母音は 2 つずつ(同じ母音でも前後の子音で形が違うので、2 つの見本に分ける)+ N(ん・ま行の子音)+ S(声帯の鳴らない子音)= 12 個。
// 12 個にそろえるのは、wLipSync 1.3.1 が MFCC を「音素の数」ぶんしか使わない作りのため(src/main.c: for i <= profile.mfccCount。5 個だと 12 個のうち 5 個の数しか比べない)
const LAYOUT = [['A', 2], ['I', 2], ['U', 2], ['E', 2], ['O', 2], ['N', 1], ['S', 1]];
const half = Math.ceil(P.sampleCount * sr / P.targetSampleRate) / sr / 2, by = {};
for (const c of JSON.parse(listS)) {
  const b = readFileSync(c.raw), x = new Float32Array(b.buffer, b.byteOffset, b.length >> 2);
  const segs = analyzeTrack(x, sr, { text: c.kana }).segments;
  if (!segs) continue;
  for (const f of await mfccFrames(x, sr, P, wasm, 128)) {
    const t = f.t - half, g = segs.find((q) => q.t0 <= t && t < q.t1);
    if (!g || f.rms <= 0.01) continue;
    const inner = Math.min(t - g.t0, g.t1 - t) >= Math.min(0.02, (g.t1 - g.t0) / 2 - 0.006);   // 区間の端(隣の音が窓に混ざる所)は使わない
    const l = g.type === 'V' ? (inner ? g.vowel.toUpperCase() : null) : g.type === 'N' ? (inner ? 'N' : null)
      : g.type === 'C' && g.cons === 'lip' && 'まみむめも'.includes(g.kana[0]) ? 'N' : g.type === 'C' && g.cons === 'unvoiced' ? 'S' : null;
    if (l) (by[l] ||= []).push(f.mfcc);
  }
}
const d2 = (a, b) => a.reduce((s, v, i) => s + (v - b[i]) ** 2, 0);
function kmeans(X, k) {                       // 最初の中心は「いちばん遠い物」を順に取る(乱数なし = 何回作っても同じ)
  let cen = [X[0]];
  while (cen.length < k) { let bd = -1, bx = null; for (const x of X) { const d = Math.min(...cen.map((c) => d2(c, x))); if (d > bd) { bd = d; bx = x; } } cen.push(bx); }
  let grp;
  for (let it = 0; it < 30; it++) {
    grp = cen.map(() => []);
    for (const x of X) { let bi = 0, bd = 1e18; cen.forEach((c, i) => { const d = d2(c, x); if (d < bd) { bd = d; bi = i; } }); grp[bi].push(x); }
    cen = grp.map((g, i) => (g.length ? g[0].map((_, j) => g.reduce((a, x) => a + x[j], 0) / g.length) : cen[i]));
  }
  return grp.filter((g) => g.length);
}
const mfccs = [];
for (const [name, k] of LAYOUT) {
  if (!by[name] || by[name].length < k) throw new Error(name + ' のコマが足りない');
  for (const g of kmeans(by[name], k)) mfccs.push({ name, mfccCalibrationDataList: Array.from({ length: count }, (_, i) => ({ array: g[Math.floor(i * g.length / count)].map((v) => +v.toFixed(4)) })) });
}
console.log(JSON.stringify({ ...P, mfccNum: 12, mfccDataCount: count, mfccs, frames: Object.fromEntries(Object.entries(by).map(([k, v]) => [k, v.length])) }));
"""


def load_cases(path):
    cj = json.loads(Path(path).read_text())
    base = Path(cj.get("base", "")).expanduser()
    return cj, [(base / c["file"], c["kana"]) for c in cj["cases"] if (base / c["file"]).exists()]


def build_profile(cases, tmp, count=16):
    """[(音声, 読みがな)] → wLipSync のプロファイル(dict)"""
    lst = []
    for i, (f, kana) in enumerate(cases):
        raw = Path(tmp) / f"calib_{i:02d}.f32"
        decode(f, raw)
        lst.append({"raw": str(raw), "kana": kana})
    js = Path(tmp) / "calib.mjs"
    js.write_text(NODE_CALIB % {"lib": json.dumps((ROOT / "runtime/lipsync.js").as_uri()), "wlib": json.dumps(WLIP_LIB.as_uri()), "sr": SR, "wasm": json.dumps(str(WLIP_WASM))})
    r = subprocess.run(["node", str(js), json.dumps(lst, ensure_ascii=False), str(count)], capture_output=True, text=True)
    if r.returncode:
        sys.exit(r.stderr)
    return json.loads(r.stdout)


def write_profile(prof, path, doc):
    """1 つの見本(12 個の数)を 1 行に。上の方に、何から作ったかを書く(製品は知らないキーを読まない)"""
    frames = prof.pop("frames")
    head = {"_doc": doc, "_frames": frames, **{k: v for k, v in prof.items() if k != "mfccs"}}
    L = ["{"] + [f' {json.dumps(k)}: {json.dumps(v, ensure_ascii=False)},' for k, v in head.items()] + [' "mfccs": [']
    for i, m in enumerate(prof["mfccs"]):
        L.append(f'  {{"name": {json.dumps(m["name"])}, "mfccCalibrationDataList": [')
        L += [f'   {json.dumps(d)}' + ("," if j < len(m["mfccCalibrationDataList"]) - 1 else "") for j, d in enumerate(m["mfccCalibrationDataList"])]
        L.append("  ]}" + ("," if i < len(prof["mfccs"]) - 1 else ""))
    L += [" ]", "}"]
    Path(path).write_text("\n".join(L) + "\n")
    return frames


def cmd_wlip_calib(args):
    tmp = Path(tempfile.mkdtemp(prefix="kflip_"))
    try:
        cj, cases = load_cases(args.cases)
        prof = build_profile(cases, tmp, args.count)
        ver = json.loads((ROOT / "runtime/vendor/wlipsync/package.json").read_text())["version"]
        fr = write_profile(prof, args.out, f"wLipSync {ver} のプロファイル({cj.get('name', '')}。{len(cases)} 本・{args.cases} の読みがなで割り当てた区間から切り出した MFCC)。作り直し: tools/kf_lipsync.py wlip-calib")
        print(f"{args.out}  音素 {len(prof['mfccs'])} 個({' '.join(m['name'] for m in prof['mfccs'])})× 見本 {args.count}・集めたコマ {fr}")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def shown_metrics(truth, rows, shift, fps=100):
    """正解の区間(読みがなで割り当てた時刻。声の時刻)に対して、画面に出る口(rows = fps ごとの表。時刻 t の口)を点検する。
    shift = わざと口を声より早めている秒(自作の lead 0.03)。声の時刻 t の音に当たる口は rows[(t - shift) × fps]"""
    segs = truth["segments"]
    at = lambda t: rows[min(len(rows) - 1, max(0, round((t - shift) * fps)))]
    speech = sum(s["t1"] - s["t0"] for s in segs if not s.get("pause", s["type"] == "SIL"))
    n = ok = vis = vis_ok = 0
    per = {v: [0, 0] for v in VOW}
    exp = []
    for s in segs:
        if s["type"] != "V":
            continue
        if not exp or exp[-1] != s["vowel"]:
            exp.append(s["vowel"])
        for k in range(round(s["t0"] * fps), round(s["t1"] * fps)):
            r = at(k / fps)
            hit = r["vowel"] == s["vowel"]
            n += 1; ok += hit; per[s["vowel"]][0] += hit; per[s["vowel"]][1] += 1
            if r["open"] >= 0.16:
                vis += 1; vis_ok += hit
    got = got_vowels(rows)                            # 母音の並び(今までの score と同じ数え方。同じ母音の続きは 1 つ)
    m = lcs(exp, got)
    op = [r["open"] for r in rows]
    shut = [s for s in segs if s.get("closed")]
    shut_ok = sum(min(at(s["t0"] - 0.02 + (s["t1"] - s["t0"] + 0.04) * k / 8)["open"] for k in range(9)) < 0.16 for s in shut)
    # 形(母音の絵)が変わった回数: 口の絵が出ている(開き 0.16 以上)コマの間で、母音が前のコマと違う
    flips = sum(1 for a, b in zip(rows, rows[1:]) if a["open"] >= 0.16 and b["open"] >= 0.16 and a["vowel"] != b["vowel"])
    onoff = sum(1 for a, b in zip(rows, rows[1:]) if (a["open"] >= 0.16) != (b["open"] >= 0.16))
    sp = sorted(abs(b - a) * fps for a, b in zip(op, op[1:]))
    # 口の絵(レイヤー)で数える: 閉じ / あ / 半開き(え も同じ絵)/ い / お(う も同じ絵)。rig.json visemes の minOpen 0.16・fullAt 0.6
    pic = lambda r: None if r["open"] < 0.16 else {"a": "a" if r["open"] >= 0.6 else "half", "e": "half", "i": "i", "o": "o", "u": "o"}[r["vowel"]]
    pics = [pic(r) for r in rows]
    runs = []
    for q in pics:
        if runs and runs[-1][0] == q:
            runs[-1][1] += 1
        else:
            runs.append([q, 1])
    held = [n_ / fps for q, n_ in runs[1:-1] if q]
    picflips = sum(1 for a, b in zip(pics, pics[1:]) if a and b and a != b)
    # 文の終わり: 声が終わってから(息つぎの頭)、画面の口が閉じるまでの秒。前が閉じる音の所は数えない
    ends = []
    for i, g in enumerate(segs):
        if not g.get("pause") or i == 0 or segs[i - 1].get("pause") or segs[i - 1].get("closed"):
            continue
        j = i
        while j + 1 < len(segs) and segs[j + 1].get("pause"):   # 長い息つぎは短い区間の続きで入っている
            j += 1
        if segs[j]["t1"] - g["t0"] < 0.2:
            continue
        k = max(0, round((g["t0"] - 0.1) * fps))
        while k < len(rows) - 1 and rows[k]["open"] >= 0.16:
            k += 1
        ends.append(k / fps - g["t0"])
    ends.sort()
    return {"picflips": picflips / speech, "kinds": len({q for q in pics if q}), "hold_min": min(held, default=0), "hold_short": 100 * sum(v < 0.08 for v in held) / max(1, len(held)),
            "hold_med": sorted(held)[len(held) // 2] if held else 0, "end": ends[len(ends) // 2] if ends else 0, "ends": len(ends), "speed_max": sp[-1],
            "hit": 100 * ok / max(1, n), "hit_vis": 100 * vis_ok / max(1, vis), "per": {v: 100 * a / max(1, b) for v, (a, b) in per.items()},
            "seq": 100 * m / max(1, len(exp)), "extra": 100 * (len(got) - m) / max(1, len(got)), "opens": open_peaks(op, 1 / fps) / speech, "flips": flips / speech,
            "onoff": onoff / speech, "shut": f"{shut_ok}/{len(shut)}", "mora": sum(1 for s in segs if s["type"] in ("V", "N", "Q")) / speech,
            "speed95": sp[int(len(sp) * 0.95)], "travel": sum(sp) / fps / speech, "speech": speech, "n": n}


def lag_of(a, b, step, maxlag=0.2):
    """b が a より何秒遅れているか(相関がいちばん高いずれ)"""
    import numpy as np
    a, b = np.array(a, dtype=float), np.array(b, dtype=float)
    n = min(len(a), len(b)); a, b = a[:n] - a[:n].mean(), b[:n] - b[:n].mean()
    best, bl = -2, 0
    for L in range(0, round(maxlag / step) + 1):
        c = float((a[:n - L] * b[L:]).sum() / (math.sqrt((a[:n - L] ** 2).sum() * (b[L:] ** 2).sum()) + 1e-9))
        if c > best:
            best, bl = c, L
    return bl * step, best


def cmd_style_score(args):
    """同じ音声・同じ読みがなで、自作の段(既定 / SOFT 1 / プロの型)を同じ物差しで並べる。時刻の割り当ては全部同じ"""
    text = Path(args.text).read_text() if Path(args.text).is_file() else args.text
    tmp = Path(tempfile.mkdtemp(prefix="kflip_"))
    L = []; P = L.append
    try:
        F = 100
        names = {"0": "自作(既定)", "1": "自作 SOFT 1", "2": "自作 SOFT 2", "pro": "プロの型"}
        rows0, truth = analyze(args.audio, "track", F, tmp, text=text, meta=True)
        M = {names[lv]: shown_metrics(truth, analyze(args.audio, "track", F, tmp, text=text, opt=soft_opt(lv)), 0.03, F) for lv in args.softs.split(",")}
        m0 = next(iter(M.values()))
        P(f"音声 {Path(args.audio).name}(声の出ている {m0['speech']:.1f} 秒・拍 {m0['mora']:.1f}/秒)。時刻の割り当て(読みがなの強制アラインメント)は全部の列で同じ。口は画面に出る値(100 コマ/秒)で数えた\n")
        P("| | " + " | ".join(M) + " |\n|---|" + "---|" * len(M))
        row = lambda name, f: P(f"| {name} | " + " | ".join(f(m) for m in M.values()) + " |")
        row("開け閉め 回/秒(開きの山の数)", lambda m: f"**{m['opens']:.1f}**")
        row("形が変わる 回/秒(口の絵の入れ替え。閉じをはさまない分)", lambda m: f"**{m['picflips']:.1f}**")
        row("閉じ ↔ 開き 回/秒", lambda m: f"{m['onoff']:.1f}")
        row("出てくる口の絵の種類(閉じを除く)", lambda m: f"{m['kinds']}")
        row("1 枚の保持 秒(最短・真ん中)・0.08 秒より短い割合", lambda m: f"{m['hold_min']:.2f}・{m['hold_med']:.2f}・{m['hold_short']:.0f}%")
        row("閉じるべき所(ま・ば・ぱ行・その前の ん・っ)で閉じた", lambda m: m["shut"])
        row("文の終わり: 声が終わってから口が閉じるまで 秒(真ん中)", lambda m: f"{m['end']:+.2f}({m['ends']} か所)")
        row("開きの動いた量 /秒(行き帰りの合計)", lambda m: f"{m['travel']:.1f}")
        row("開きの変わる速さ 95%・最大(/秒。1 = 1 秒で閉 → 全開)", lambda m: f"{m['speed95']:.0f}・{m['speed_max']:.0f}")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print("\n".join(L))


def cmd_wlip_score(args):
    """同じ音声で 自作(既定・読みあり)/ 自作 SOFT 1 / wLipSync(+ 参考: 自作の読みなし)を同じ物差しで並べる。正解 = 読みがなで割り当てた時刻"""
    text = Path(args.text).read_text() if Path(args.text).is_file() else args.text
    tmp = Path(tempfile.mkdtemp(prefix="kflip_"))
    L = []; P = L.append
    try:
        F = 100
        cols = {}
        rows0, truth = analyze(args.audio, "track", F, tmp, text=text, meta=True)
        cols["自作(既定)"] = (rows0, 0.03)
        cols["自作 SOFT 1"] = (analyze(args.audio, "track", F, tmp, text=text, opt={"soft": 1}), 0.03)
        wopt = json.loads(args.wopt)
        rw, mw = analyze_wlip(args.audio, F, tmp, meta=True, wopt=wopt)
        raw_lag, raw_c = lag_of(truth["open"], mw["open"], mw["step"])
        wshift = mw["lead"] - raw_lag
        cols["wLipSync"] = (rw, wshift)
        cols["(参考)自作 読みなし"] = (analyze(args.audio, "track", F, tmp), 0.03)
        M = {k: shown_metrics(truth, r, sh, F) for k, (r, sh) in cols.items()}
        m0 = M["自作(既定)"]
        P(f"音声 {Path(args.audio).name}(声の出ている {m0['speech']:.1f} 秒・拍 {m0['mora']:.1f}/秒)。正解 = 読みがなで割り当てた時刻(自作の強制アラインメント)。口は画面に出る値(100 コマ/秒)で数えた\n")
        P("| | " + " | ".join(M) + " |\n|---|" + "---|" * len(M))
        row = lambda name, f: P(f"| {name} | " + " | ".join(f(k, m) for k, m in M.items()) + " |")
        row("読みがな", lambda k, m: "使う" if k.startswith("自作") else "使えない" if k == "wLipSync" else "使わない")
        row("母音の当たり %(母音の区間のコマのうち、口の形がその母音)", lambda k, m: f"**{m['hit']:.0f}**")
        row("うち口の絵が出ているコマだけ %", lambda k, m: f"{m['hit_vis']:.0f}")
        row("母音ごと あ / い / う / え / お %", lambda k, m: " / ".join(f"{m['per'][v]:.0f}" for v in VOW))
        row("母音の並びの当たり %(余計 %)", lambda k, m: f"{m['seq']:.0f}({m['extra']:.0f})")
        row("開け閉め 回/秒(開きの山の数)", lambda k, m: f"**{m['opens']:.1f}**")
        row("形が変わる 回/秒(母音の絵の入れ替え)", lambda k, m: f"**{m['flips']:.1f}**")
        row("閉じ ↔ 開き 回/秒", lambda k, m: f"{m['onoff']:.1f}")
        row("閉じるべき所(ま・ば・ぱ行・その前の ん・っ)で閉じた", lambda k, m: m["shut"])
        row("開きの動いた量 /秒(行き帰りの合計)", lambda k, m: f"{m['travel']:.1f}")
        row("開きの変わる速さ 95%(/秒。1 = 1 秒で閉 → 全開)", lambda k, m: f"{m['speed95']:.0f}")
        if wopt:
            P(f"\nwLipSync の設定の上書き: {json.dumps(wopt)}")
        P(f"\n- wLipSync の遅れ: 自作の開き(声の時刻)に対して {raw_lag * 1000:.0f} ms 遅い(相関 {raw_c:.2f})。音声ファイルでは {mw['lead'] * 1000:.0f} ms 早めて引いている(`WLIP.lead`)ので、声より {wshift * 1000:.0f} ms 先に動く(自作は 30 ms 先)。マイク(実時間)ではこの遅れは消せない")
        if args.cases:
            # 作った文と当てる文を分ける(半分ずつ入れ替え): プロファイルに入っていない文での当たり
            cj, cases = load_cases(args.cases)
            h = (len(cases) + 1) // 2
            tot = [0, 0]; parts = []; own = [0, 0]; same = [0, 0]
            truths = {f: analyze(f, "track", F, tmp, text=kana, meta=True)[1] for f, kana in cases}
            def hit(f, rows, sh):
                m = shown_metrics(truths[f], rows, sh, F)
                return m["hit"] * m["n"] / 100, m["n"]
            for train, test in ((cases[:h], cases[h:]), (cases[h:], cases[:h])):
                pf = Path(tmp) / f"prof_{len(parts)}.json"
                write_profile(build_profile(train, tmp), pf, "holdout")
                a = b = 0
                for f, kana in test:
                    x, y = hit(f, analyze_wlip(f, F, tmp, profile=pf), wshift); a += x; b += y
                parts.append(f"{100 * a / b:.0f}% = {len(train)} 本で作って別の {len(test)} 本"); tot[0] += a; tot[1] += b
            for f, kana in cases:
                x, y = hit(f, analyze(f, "track", F, tmp), 0.03); own[0] += x; own[1] += y
                x, y = hit(f, analyze_wlip(f, F, tmp), wshift); same[0] += x; same[1] += y
            P(f"- 1 行ずつ({len(cases)} 本)の母音の当たり: wLipSync(全部の文で作ったプロファイル)**{100 * same[0] / same[1]:.0f}%** / wLipSync(プロファイルに入っていない文)**{100 * tot[0] / tot[1]:.0f}%**({'・'.join(parts)})/ 自作の読みなし **{100 * own[0] / own[1]:.0f}%** / 自作の読みあり 100%(読みがなの順に並べる作りなので)")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print("\n".join(L))
    if args.out:
        Path(args.out).write_text("\n".join(L) + "\n")


# ---- 動画 ----
def level_rows(audio, fps, tmp):
    """前の作り(index.html の micTick): 声の大きさだけ・母音はずっと あ"""
    import numpy as np
    raw = Path(tmp) / "lv.f32"
    decode(audio, raw)
    x = np.fromfile(raw, dtype="<f4")
    rows, level = [], 0.0
    for k in range(math.ceil(len(x) / SR * fps)):
        e = round(k / fps * SR)
        w = x[max(0, e - 1024):e]
        rms = float(np.sqrt(np.mean(w * w))) if len(w) else 0.0
        target = min(1, max(0, (rms - 0.015) / 0.12))
        level += (target - level) * (1 - math.exp(-(1 / fps) / (0.03 if target > level else 0.09)))
        rows.append({"t": k / fps, "vowel": "a", "open": round(level, 3), "silent": level < 0.02})
    return rows


def hex_rgb(c):
    c = c.lstrip("#")
    return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))


SUB = 4   # 動画の 1 コマの中で、口の値を入れて時間を進める回数(口のなめらかな切り替えは時間を進める中でだけ効くので、細かく刻む)


async def shoot(rows_by_key, fps, size, bg, tmp, seed, rev=None, smooth=True):
    """コマ送りで撮る。rows_by_key = {名前: fps × SUB 刻みの表}。1 コマごとに SUB 回「母音・開きを入れて dt = 1/(fps×SUB) 進める」→ 描いて撮る。
    止まった姿を直接描く(pose → shot)のではなく時間を進めるので、口のなめらかな切り替え・まばたき・揺れが入る。同じ種(seed)なので全部の列で同じ動き"""
    import base64
    sys.path.insert(0, str(ROOT / "tools"))
    from kf_cdp import Page
    n = max(math.ceil(len(r) / SUB) for r in rows_by_key.values())
    geom = {k: [] for k in rows_by_key}             # コマごとの口の絵(名前・幅 px・高さ px)。口が 1 コマで飛んでいないかを見る
    r, g, b = (v / 255 for v in hex_rgb(bg))
    async with Page() as pg:
        for key in rows_by_key:
            await pg.puppet(key, rev=rev, seed=seed)
            await pg.ev(f"(()=>{{const p=window.__kfq[{json.dumps(key)}];p.releaseAll();p.lookAt(null);p.reset({seed});p.auto=true;p.clearColor=[{r},{g},{b},1];p.resize({size});"
                        "p.set('mouthOpen',0);" + ("" if smooth else "if(p.rig.visemes&&p.rig.visemes.smooth)p.rig.visemes.smooth.on=false;") + "for(let i=0;i<60;i++)p.update(1/60);return 1})()")
        B = 12
        for s in range(0, n, B):
            for key, rows in rows_by_key.items():
                part = [[[x["vowel"], x["open"]] for x in rows[max(0, (k - 1) * SUB + 1):k * SUB + 1]] or [["a", 0]] for k in range(s, min(n, s + B))]   # コマ k = 時刻 k/fps までを進めた姿
                urls = await pg.ev(f"(()=>{{const p=window.__kfq[{json.dumps(key)}],out=[];for(const fr of {json.dumps(part)}){{for(const [v,o] of fr){{p.setVowel(v);p.set('mouthOpen',o);p.update({1 / fps / SUB / 1})}}p.render();"
                                   "const vis=p._frameState().vis,nat=vis&&p.visNat?p.visNat[vis.layer]:[1,1];"
                                   "out.push([p.canvas.toDataURL('image/jpeg',0.95),vis?[vis.layer,vis.width*nat[0],vis.squash*nat[1]]:['',0,0]])}return out})()")
                geom[key] += [u[1] for u in urls]
                urls = [u[0] for u in urls]
                for i, u in enumerate(urls):
                    (Path(tmp) / f"{key}_{s + i:05d}.jpg").write_bytes(base64.b64decode(u.split(",")[1]))
            print(f"\r撮影 {min(n, s + B)}/{n}", end="", file=sys.stderr)
    print(file=sys.stderr)
    return n, geom


def mouth_jumps(geom, fps):
    """口の幅・高さが 1 コマでどれだけ動いたか(px)。閉じ ↔ 開きの出入りは別に数える"""
    dw, dh, swaps, onoff = [], [], 0, 0
    for a, b in zip(geom, geom[1:]):
        if not a[0] or not b[0]:
            onoff += a[0] != b[0]
            continue
        dw.append(abs(b[1] - a[1])); dh.append(abs(b[2] - a[2])); swaps += a[0] != b[0]
    q = lambda v, p: sorted(v)[min(len(v) - 1, int(len(v) * p))] if v else 0
    return (f"幅の動き/コマ 最大 {max(dw, default=0):.1f} px・95% {q(dw, 0.95):.1f} px / 高さ 最大 {max(dh, default=0):.1f} px・95% {q(dh, 0.95):.1f} px / "
            f"絵の入れ替え {swaps} 回({swaps / (len(geom) / fps):.1f} 回/秒)・閉じ↔開き {onoff} 回")


def check_sync(mp4, series, fps, tmp, crop=None):
    """書き出した動画のコマと、入れた口の値のずれ(コマ)。画面の中で、口の値といちばん一緒に動く画素を探して、ずらしながら相関を見る"""
    import numpy as np
    W = 160
    vf = (f"crop={crop}," if crop else "") + f"scale={W}:{W},format=gray"
    raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", str(mp4), "-vf", vf, "-f", "rawvideo", "-"], capture_output=True, check=True).stdout
    fr = np.frombuffer(raw, dtype=np.uint8).reshape(-1, W * W).astype(np.float32)
    s = np.array(series[:len(fr)], dtype=np.float32)
    fr = fr[:len(s)]
    best = {}
    for lag in range(-4, 5):
        a = s[max(0, -lag):len(s) - max(0, lag)]; f = fr[max(0, lag):len(fr) - max(0, -lag)]
        a = a - a.mean(); f = f - f.mean(0)
        c = np.abs((f * a[:, None]).sum(0) / (np.sqrt((f * f).sum(0) * (a * a).sum()) + 1e-6))
        best[lag] = float(np.sort(c)[-40:].mean())
    lag = max(best, key=best.get)
    if -4 < lag < 4:                                  # 山の両隣から、コマより細かいずれを出す
        a, b, c = best[lag - 1], best[lag], best[lag + 1]
        lag += 0.5 * (a - c) / ((a - 2 * b + c) or 1)
    return lag, best, len(fr)


def probe(mp4):
    j = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,start_time,duration,nb_frames", "-of", "json", str(mp4)], capture_output=True, text=True).stdout)
    return {s["codec_type"]: s for s in j["streams"]}


def cmd_render(args):
    from PIL import Image, ImageDraw, ImageFont
    tmp = Path(tempfile.mkdtemp(prefix="kflip_"))
    try:
        OPT.setdefault("lead", args.lead)
        text = args.text
        if not text and args.cases:
            cj = json.loads(Path(args.cases).read_text())
            hit = [c["kana"] for c in cj["cases"] if str(Path(args.audio).expanduser().resolve()).endswith(c["file"])]
            text = hit[0] if hit else None
        if text and Path(text).is_file():
            text = Path(text).read_text()
        new, meta = analyze(args.audio, "track", args.fps * SUB, tmp, text=text, meta=True)
        if text:
            print("読みがなで割り当て: " + ("できた" if meta.get("aligned") else "できなかった(読みなしの作りで続ける)"))
        old = level_rows(args.audio, args.fps * SUB, tmp)
        before_name = "前: 声の大きさだけ(ずっと あ)"
        if args.compare and args.compare != "level":   # 前 = その版の lipsync.js(読みなし)
            old = analyze(args.audio, "track", args.fps * SUB, tmp, rev=args.compare)
            before_name = f"前: {args.compare}(声からあいうえお)"
        cols = {"old": old, "new": new} if args.compare else ({"new": new} if args.mode == "vowel" else {"old": old})
        name = {"old": before_name, "new": "後: 読みがなで割り当て + 拍ごとの開け閉め" if meta.get("aligned") else "後: 声からあいうえお + 拍ごとの開け閉め"}
        metas = {"new": meta}
        if args.softs:                                # やわらかさの段を横に並べる(時刻の割り当ては同じ)
            cols, metas = {}, {}
            for lv in args.softs.split(","):
                cols[f"s{lv}"], metas[f"s{lv}"] = analyze(args.audio, "track", args.fps * SUB, tmp, text=text, meta=True, opt=soft_opt(lv))
                name[f"s{lv}"] = PRO_NAME if lv == "pro" else SOFT_NAME[int(lv)]
        if args.wlip:                                 # 既製品 wLipSync の列を右に足す(読みがなは使えない。声だけで決める)
            cols["wlip"], metas["wlip"] = analyze_wlip(args.audio, args.fps * SUB, tmp, meta=True, wopt=json.loads(args.wopt))
            name["wlip"] = WLIP_NAME
        if args.wlip or (args.softs and "pro" in args.softs.split(",")):
            for lv, nm in {"0": "自作(今の既定)", "1": "自作 やわらか(SOFT 1)", "2": "自作 もっとやわらか(SOFT 2)", "pro": "自作 プロの型(絵 4 枚・保持 0.1 秒)"}.items():
                name[f"s{lv}"] = nm
        n, geom = asyncio.run(shoot(cols, args.fps, args.size, args.bg, tmp, args.seed, args.rev, not args.no_smooth))
        out = Path(args.out); out.parent.mkdir(parents=True, exist_ok=True)
        if len(cols) > 1:
            try:
                font = ImageFont.truetype("/System/Library/Fonts/ヒラギノ角ゴシック W6.ttc", max(16, args.size // 26))
            except OSError:
                font = ImageFont.load_default()
            segs = meta.get("segments") or []
            for k in range(n):
                fr = Image.new("RGB", (args.size * len(cols), args.size), hex_rgb(args.bg))
                for c, key in enumerate(cols):
                    fr.paste(Image.open(tmp / f"{key}_{k:05d}.jpg"), (c * args.size, 0))
                    row = cols[key][min(len(cols[key]) - 1, k * SUB)]
                    d = ImageDraw.Draw(fr)
                    d.text((c * args.size + 14, 10), name[key], fill=(20, 20, 20), font=font)
                    kana = next((g["kana"] for g in segs if g["t0"] <= k / args.fps < g["t1"]), "") if key != "old" else ""
                    d.text((c * args.size + 14, args.size - font.size - 16), ("・" if row["open"] < 0.16 else "あいうえお"[VOW.index(row["vowel"])]) + f"  開き {row['open']:.2f}" + (f"   今の拍: {kana or '(間)'}" if segs and key != "old" else ""), fill=(20, 20, 20), font=font)
                fr.save(tmp / f"cmp_{k:05d}.jpg", quality=95)
            pat = "cmp_%05d.jpg"
        else:
            pat = f"{list(cols)[0]}_%05d.jpg"
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(args.fps), "-i", str(tmp / pat), "-i", str(args.audio),
                        "-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2", "-pix_fmt", "yuv420p", "-c:v", "libx264", "-crf", "17", "-c:a", "aac", "-b:a", "160k",
                        "-r", str(args.fps), str(out)], check=True)
        for key, mt in metas.items():
            truth = mt if mt.get("segments") else meta if key == "wlip" and meta.get("segments") else None   # wLipSync は区間を持たないので、読みがなで割り当てた区間を正解に使う
            if not truth or key not in geom:
                continue
            # 書き出したコマで確かめる: 閉じるべき所(ま・ば・ぱ行の子音・その前の ん・っ)に口が閉じたコマがあるか / 拍の母音の所に口が開いたコマがあるか
            g, lead, fps = geom[key], OPT["lead"], args.fps
            fr = lambda t0, t1: range(max(0, math.floor((t0 - lead) * fps)), min(len(g), math.ceil((t1 - lead) * fps) + 2))
            shut = [x for x in truth["segments"] if x.get("closed")]
            vs = [x for x in truth["segments"] if x["type"] == "V"]
            mm = mora_metrics(truth, mt["open"], mt["step"], 0 if mt is truth else OPT["lead"] - mt["lead"])   # wLipSync の開きの列は、声の時刻より (lead − 0.03) 秒遅れている
            fo = [r["open"] for r in cols[key]][::SUB]
            print(f"[{name[key]}] 開け閉め {mm['opens'] / mm['speech']:.1f} 回/秒(拍 {mm['mora_rate']:.1f}/秒)・閉じるべき所で開きが 0.16 より下がった {mm['shut_ok']}/{mm['shut']}・"
                  f"書き出したコマで口が閉じた {sum(any(not g[k][0] for k in fr(x['t0'], x['t1'])) for x in shut)}/{len(shut)}・拍の母音で口が開いた {sum(any(g[k][0] for k in fr(x['t0'], x['t1'])) for x in vs)}/{len(vs)}・"
                  f"1 コマの開きの変化 最大 {max(abs(b - a) for a, b in zip(fo, fo[1:])):.2f}・95% {sorted(abs(b - a) for a, b in zip(fo, fo[1:]))[int(len(fo) * 0.95)]:.2f}")
        # 確かめ: 絵のコマと口の値のずれ・音声と絵の始まりと長さ
        key = list(cols)[-1]
        N = len(cols)
        crop = f"iw/{N}:ih*0.9:{N - 1}*iw/{N}:ih*0.06" if N > 1 else None
        lag, table, nf = check_sync(out, [r["open"] for r in cols[key]][::SUB], args.fps, tmp, crop)
        pr = probe(out)
        dv, da = float(pr["video"]["duration"]), float(pr["audio"]["duration"])
        sv, sa = float(pr["video"]["start_time"]), float(pr["audio"]["start_time"])
        lead = OPT["lead"]
        print(f"{out}  {n} コマ・{args.fps} fps")
        for k, g in geom.items():
            print(f"口の絵({name.get(k, k)}): " + mouth_jumps(g, args.fps))
        print(f"絵が、入れた口の値より遅れているコマ数: {lag:+.2f} コマ(口のなめらかな切り替えの分。相関 " + " ".join(f"{k:+d}:{v:.2f}" for k, v in table.items()) + ")")
        print(f"始まり: 絵 {sv:.3f} 秒・音声 {sa:.3f} 秒(差 {abs(sv - sa) * args.fps:.2f} コマ)/ 長さ: 絵 {dv:.3f} 秒・音声 {da:.3f} 秒")
        net = lag - lead * args.fps
        print(f"口の値は声より {lead * 1000:.0f} ms({lead * args.fps:.1f} コマ)早く入れている(--lead)→ 絵と声のずれ: {net:+.2f} コマ(− = 口が声より先)")
        # 合否は「入れた値どおりの時刻に絵が出ているか」(わざと早める lead の分は含めない)
        ok = abs(lag) <= 1 and abs(sv - sa) * args.fps <= 1 and abs(nf - n) <= 1
        print("絵が入れた値から 1 コマ以内・音声と絵の始まりが 1 コマ以内: " + ("OK" if ok else "NG"))
        if not ok:
            sys.exit(1)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("analyze"); a.add_argument("--audio", required=True); a.add_argument("--mode", default="track", choices=["track", "live"])
    a.add_argument("--fps", type=float, default=30); a.add_argument("--out"); a.add_argument("--text", help="読みがな(かそのファイル)。あると強制アラインメント")
    s = sub.add_parser("score"); s.add_argument("--cases"); s.add_argument("--voices", default="Kyoko,Flo,Shelley,Grandma,Eddy,Reed,Grandpa,Sandy,Rocko")
    s.add_argument("--fps", type=float, default=60); s.add_argument("--out")
    s.add_argument("--before", default="1320449", help="拍ごとの開け閉めで比べる、前の版(git の rev)")
    r = sub.add_parser("render"); r.add_argument("--audio", required=True); r.add_argument("--out", required=True); r.add_argument("--fps", type=int, default=30)
    r.add_argument("--bg", default="#e6e6e6"); r.add_argument("--size", type=int, default=720); r.add_argument("--mode", default="vowel", choices=["vowel", "level"])
    r.add_argument("--compare", nargs="?", const="level", help="左に前・右に後を並べる。値なし = 前は声の大きさだけ / <git の rev> = 前はその版の lipsync.js")
    r.add_argument("--text", help="読みがな(ひらがな・カタカナ。長音は ー、息つぎは 、。)かそのファイル。あると強制アラインメント(拍ごとに時刻を割り当てる)")
    r.add_argument("--cases", help="読みがなの表(docs/qa/lipsync/cases_ai.json の形)。--audio と同じファイルの kana を使う")
    r.add_argument("--softs", help="やわらかさの段を横に並べて比べる(例: 0,1,2 / 0,1,pro。0 = 今まで / 1 = やわらか / 2 = もっとやわらか / pro = プロの型。--text が要る)")
    r.add_argument("--seed", type=int, default=7)
    r.add_argument("--lead", type=float, default=0.03, help="口の値を声より何秒早く入れるか(口のなめらかな切り替えで遅れる分 + 人の口が音より先に動く分)")
    r.add_argument("--no-smooth", action="store_true", help="口のなめらかな切り替え(visemes.smooth)を切って撮る(比べる用)")
    r.add_argument("--rev", help="パペットをこの版(git の rev)の puppet.js・rig.json で作る(前の版と比べる時)")
    g = sub.add_parser("graph"); g.add_argument("--audio", required=True); g.add_argument("--out", required=True); g.add_argument("--text")
    g.add_argument("--softs", help="やわらかさの段を重ねる(例: 0,1,2 / 0,1,pro)")
    g.add_argument("--before", help="前の版(git の rev)の開きも青で重ねる"); g.add_argument("--row", type=float, default=5.5, help="1 段に描く秒")
    a.add_argument("--engine", default="own", choices=["own", "wlip"], help="wlip = 既製品 wLipSync(読みがなは使えない)")
    for q in (r, g):
        q.add_argument("--wlip", action="store_true", help="既製品 wLipSync の列(線)を足す(--softs と一緒に。例: --softs 0,1 --wlip)")
    wc = sub.add_parser("wlip-calib"); wc.add_argument("--cases", default="docs/qa/lipsync/cases_ai.json"); wc.add_argument("--out", default=str(WLIP_PROFILE))
    wc.add_argument("--count", type=int, default=16, help="音素 1 つの見本の数")
    ws = sub.add_parser("wlip-score"); ws.add_argument("--audio", required=True); ws.add_argument("--text", required=True); ws.add_argument("--cases"); ws.add_argument("--out")
    ss = sub.add_parser("style-score"); ss.add_argument("--audio", required=True); ss.add_argument("--text", required=True); ss.add_argument("--softs", default="0,1,pro")
    ss.add_argument("--opt", default="{}")
    for q in (r, g, ws):
        q.add_argument("--wopt", default="{}", help="wLipSync の設定の上書き(runtime/lipsync_wlip.js の WLIP。例: '{\"smoothness\":0.08}')")
    for q in (a, s, r, g, wc, ws):
        q.add_argument("--opt", default="{}")
    args = ap.parse_args()
    OPT.update(json.loads(args.opt))
    {"analyze": cmd_analyze, "score": cmd_score, "render": cmd_render, "graph": cmd_graph, "wlip-calib": cmd_wlip_calib, "wlip-score": cmd_wlip_score, "style-score": cmd_style_score}[args.cmd](args)


if __name__ == "__main__":
    main()
