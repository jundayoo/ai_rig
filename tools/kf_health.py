#!/usr/bin/env python3
"""commit の前の点検を、1 コマンドで全部流して、1 枚の表にまとめる道具。

  python3 tools/kf_health.py                              # 全部(ブラウザを使う重い点検も。数分かかる)
  python3 tools/kf_health.py --quick                      # 構文・テスト・親子の木だけ(ブラウザを使わない軽い点検)
  python3 tools/kf_health.py --before <版>                # 前の版との絵の差(kf_pixdiff)も、知らせとして足す
  python3 tools/kf_health.py --models ai4,ai4t            # 体の点検・紐の揺れ・絵の差を見るモデル(省くと models/ の下で body.src.json があるもの)

- この道具自身は標準ライブラリだけで動く。中で、ほかの道具を `uv run ... python tools/kf_xxx.py` で 1 つずつ順に呼ぶ(同時には流さない)
- 流す物: 構文(runtime の .js を全部 node --check)・テスト(node --test)・golden・体の点検と紐の揺れ(モデルごと)・親子の木・cubism.json は作り直しても同じ(build で消える設定の点検)・腕の下ろした姿と袖の縁・色替えの明るいふち(rig.json に recolor のあるモデル)・首の後ろの肌(胴と首のあるモデル)・髪と服の組み合わせ(kf_wardrobe.py check)・絵の足りない所の判定の試し・見回り(kf_sweep.py --quick)
- 1 つ失敗しても、残りは最後まで流す。各コマンドは 10 分で時間切れ(外れ扱い)
- 最後に表を出す。外れが 1 個でもあれば終了コード 1。外れた物は、その道具の出力の最後の 15 行を表の後に出す
- 前の版との絵の差は「知らせ」だけで、合否にしない
- リポジトリのルートに関係なく動く(この道具の 1 つ上のフォルダで流す)
"""
import argparse, os, re, subprocess, sys, tempfile, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TIMEOUT = 600
UV = ["uv", "run", "-q", "--with", "websockets", "--with", "pillow", "--with", "numpy", "--with", "scipy", "--with", "opencv-python-headless", "python"]


def run(cmd):
    """(終了コード, 出力, 時間切れか)。標準出力と標準エラーは混ぜて取る"""
    try:
        p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, timeout=TIMEOUT)
        return p.returncode, (p.stdout or "") + (p.stderr or ""), False
    except subprocess.TimeoutExpired as e:
        out = e.stdout.decode(errors="replace") if isinstance(e.stdout, bytes) else (e.stdout or "")
        return -1, out, True
    except FileNotFoundError as e:
        return 127, f"コマンドが見つからない: {e}", False


def lines_of(out):
    return [l for l in out.splitlines() if l.strip()]


def last_line(out):
    ls = lines_of(out)
    return ls[-1].strip() if ls else "(出力なし)"


def head60(s):
    return s.strip()[:60]


def py(tool, *args):
    return UV + [f"tools/{tool}", *args]


# 項目ごとに (名前, 呼ぶ関数)。関数は (結果, 一言, 出力, 時間切れか) を返す。結果 = "OK" / "外れ" / "知らせ"
def check_syntax():
    files = sorted((ROOT / "runtime").rglob("*.js"))
    if not files:
        return "外れ", "runtime に .js が無い", "", False
    t0 = time.time(); outs = []; bad = 0
    with tempfile.TemporaryDirectory() as tmp:
        for i, f in enumerate(files):
            dst = Path(tmp) / f"{i}_{f.stem}.mjs"
            dst.write_text(f.read_text(encoding="utf-8"), encoding="utf-8")
            rc, out, to = run(["node", "--check", str(dst)])
            if rc != 0:
                bad += 1
                outs.append(f"[{f.relative_to(ROOT)}] 終了コード {rc}{'(時間切れ)' if to else ''}\n{out}")
    if bad:
        return "外れ", f"{len(files)} 本のうち {bad} 本が構文エラー", "\n".join(outs), False
    return "OK", f"{len(files)} 本", "", False


def check_tests():
    tests = sorted((ROOT / "tests").glob("*.mjs"))
    rc, out, to = run(["node", "--test", *[str(t.relative_to(ROOT)) for t in tests]])
    p = re.search(r"^\D*(?:ℹ )?pass (\d+)", out, re.M); f = re.search(r"^\D*(?:ℹ )?fail (\d+)", out, re.M)
    note = f"pass {p.group(1) if p else '?'}・fail {f.group(1) if f else '?'}"
    if to: return "外れ", "時間切れ", out, True
    ok = rc == 0 and f is not None and f.group(1) == "0"
    return ("OK" if ok else "外れ"), note, out, False


def check_golden():
    rc, out, to = run(py("kf_golden.py", "check", "--rev", "work"))
    last = last_line(out)
    if to: return "外れ", "時間切れ", out, True
    ok = rc == 0 and "崩れ 0 個" in last and "測れない 0 個" in last
    return ("OK" if ok else "外れ"), last, out, False


def bad_rows(out):
    rows = [l.strip() for l in out.splitlines() if "← 外れ" in l]
    return head60(rows[0]) + (f" ほか {len(rows) - 1} 行" if len(rows) > 1 else "") if rows else None


def check_body(sub, model):
    rc, out, to = run(py("kf_body.py", sub, "--model", model))
    if to: return "外れ", "時間切れ", out, True
    row = bad_rows(out)
    if rc == 0: return "OK", row or last_line(out)[:60], out, False
    return "外れ", row or f"終了コード {rc}: {last_line(out)[:50]}", out, False


def check_tree():
    rc, out, to = run(py("kf_tool.py", "tree"))
    if to: return "外れ", "時間切れ", out, True
    n = 0; odd_none = None; sec = None
    for l in out.splitlines():
        if l.startswith("まだ木に入っていない物"):
            sec = "out"; continue
        if l.startswith("公式と違う伝わり方"):
            odd_none = l.rstrip().endswith("なし"); sec = "odd"; continue
        if l.strip() and not l.startswith("- "): sec = None if not l.startswith(" ") else sec
        if sec == "out" and l.startswith("- "): n += 1
    note = f"木の外 {n} 行・公式と違う伝わり方 " + ("なし" if odd_none else "あり" if odd_none is False else "(行が見つからない)")
    return ("OK" if rc == 0 else "外れ"), note, out, False


def check_reveal():
    rc, out, to = run(py("kf_reveal.py", "judge", "--model", "ai4", "--selftest"))
    if to: return "外れ", "時間切れ", out, True
    row = next((l for l in out.splitlines() if "判定の試し" in l), None)
    return ("OK" if rc == 0 else "外れ"), head60(row) if row else "(「判定の試し」の行なし)", out, False


def check_layers(m):
    """描く順番(kf_layers.py): 仕草の全コマで、同じ絵の 2 度描き・手が袖より後・置き場所より先 が無いか。キャラは環境変数で渡す"""
    try:
        q = subprocess.run(py("kf_layers.py"), cwd=ROOT, capture_output=True, text=True, timeout=TIMEOUT, env={**os.environ, "AI_RIG_MODEL": m})
        rc, out = q.returncode, (q.stdout or "") + (q.stderr or "")
    except subprocess.TimeoutExpired:
        return "外れ", "時間切れ", "", True
    return ("OK" if rc == 0 else "外れ"), last_line(out)[:60], out, False


def check_handfit(m):
    """手のおさまり(kf_handfit.py): 手首の折れ・袖口のどこから出るか・手首の太さ・行き先とのずれ。キャラは環境変数で渡す"""
    try:
        q = subprocess.run(py("kf_handfit.py"), cwd=ROOT, capture_output=True, text=True, timeout=TIMEOUT, env={**os.environ, "AI_RIG_MODEL": m})
        rc, out = q.returncode, (q.stdout or "") + (q.stderr or "")
    except subprocess.TimeoutExpired:
        return "外れ", "時間切れ", "", True
    return ("OK" if rc == 0 else "外れ"), last_line(out)[:60], out, False


def check_handcover(m):
    """袖先の手(kf_handcover.py check): 袖に手を入れた手の絵が、前腕の袖口を覆っているか(袖口が 2 つ見えない)。キャラは環境変数で渡す"""
    try:
        q = subprocess.run(py("kf_handcover.py", "check"), cwd=ROOT, capture_output=True, text=True, timeout=TIMEOUT, env={**os.environ, "AI_RIG_MODEL": m})
        rc, out = q.returncode, (q.stdout or "") + (q.stderr or "")
    except subprocess.TimeoutExpired:
        return "外れ", "時間切れ", "", True
    return ("OK" if rc == 0 else "外れ"), last_line(out)[:60], out, False


def check_arms():
    """腕を下ろした姿が元の絵と同じか・袖の縁が荒れていないか(kf_arms.py rest。腕の部品のある既定のモデル)"""
    rc, out, to = run(py("kf_arms.py", "rest"))
    if to: return "外れ", "時間切れ", out, True
    row = next((l.strip() for l in out.splitlines() if "袖の縁の荒れ" in l), None)
    return ("OK" if rc == 0 else "外れ"), head60(row) if row else last_line(out)[:60], out, False


def check_out(model):
    """cubism.json は、keyforms.src.json から作り直しても項目が同じか(build で消える設定が無いか。kf_tool.py check-out)"""
    rc, out, to = run(["env", f"AI_RIG_MODEL={model}"] + py("kf_tool.py", "check-out"))
    if to: return "外れ", "時間切れ", out, True
    return ("OK" if rc == 0 else "外れ"), head60(last_line(out)) if rc == 0 else head60(next((l.strip() for l in out.splitlines() if "違う項目" in l), last_line(out))), out, False


def check_sweep(models):
    """全身の見回りの早い版(kf_sweep.py --quick。首の縁の段・髪の層のまっすぐな切れ目・ツノ・目に重なる半透明の髪)"""
    rc, out, to = run(py("kf_sweep.py", "--quick", "--models", ",".join(models)))
    if to: return "外れ", "時間切れ", out, True
    row = next((l.strip() for l in out.splitlines() if l.startswith("見回り")), None)
    return ("OK" if rc == 0 else "外れ"), head60(row) if row else last_line(out)[:60], out, False


def check_rim(m):
    """色を替えた時の明るいふち(kf_knit.py rim): V 字など全身と、首まわり(首の切り抜きの縁)に元の生成りが残っていないか。8 姿 × 4 色(じゅんの色・黒・紺・赤)"""
    try:
        q = subprocess.run(py("kf_knit.py", "rim"), cwd=ROOT, capture_output=True, text=True, timeout=TIMEOUT, env={**os.environ, "AI_RIG_MODEL": m})
        rc, out = q.returncode, (q.stdout or "") + (q.stderr or "")
    except subprocess.TimeoutExpired:
        return "外れ", "時間切れ", "", True
    return ("OK" if rc == 0 else "外れ"), head60(bad_rows(out) or last_line(out)), out, False


def check_neckback(m):
    """首の後ろの肌(kf_neckfill.py check): かしげ・体を回した姿で、首の横に胴の絵の肌のくさび(太さ 3px 以上)が出ないか。8 姿"""
    try:
        q = subprocess.run(py("kf_neckfill.py", "check"), cwd=ROOT, capture_output=True, text=True, timeout=TIMEOUT, env={**os.environ, "AI_RIG_MODEL": m})
        rc, out = q.returncode, (q.stdout or "") + (q.stderr or "")
    except subprocess.TimeoutExpired:
        return "外れ", "時間切れ", "", True
    return ("OK" if rc == 0 else "外れ"), head60(last_line(out)), out, False


NECKHOLE_KNOWN = {"ai4t": "T シャツは えりの後ろの布が無い(ふだんは後ろ髪が見える)。2026-12-04 の測りを入れた時から"}


def check_neckhole(m):
    """首まわりの透けた穴(kf_neckhole.py check。F77。じゅん「首の後ろいつも穴が空いてるから気をつけてね」): 後ろ髪を隠して 15 姿で撮り、えりと首の間に背景が透ける画素。
    前から分かっている物(NECKHOLE_KNOWN)は 知らせ"""
    try:
        q = subprocess.run(py("kf_neckhole.py", "check"), cwd=ROOT, capture_output=True, text=True, timeout=TIMEOUT, env={**os.environ, "AI_RIG_MODEL": m})
        rc, out = q.returncode, (q.stdout or "") + (q.stderr or "")
    except subprocess.TimeoutExpired:
        return "外れ", "時間切れ", "", True
    if rc != 0 and m in NECKHOLE_KNOWN: return "知らせ", head60(NECKHOLE_KNOWN[m]), out, False
    return ("OK" if rc == 0 else "外れ"), head60(last_line(out)), out, False


def check_braid(m):
    """三つ編みなしの穴(kf_braid.py check。F78。じゅん「三つ編みって外せるの?」「三つ編みとリボンはセットやな」): 三つ編み・リボン・鈴を隠して 12 姿で撮り、
    三つ編みの下の透けた画素が、目で見て確かめた基準(docs/qa/braid/baseline.json)より 20 を超えて増えないか"""
    try:
        q = subprocess.run(py("kf_braid.py", "check"), cwd=ROOT, capture_output=True, text=True, timeout=TIMEOUT, env={**os.environ, "AI_RIG_MODEL": m})
        rc, out = q.returncode, (q.stdout or "") + (q.stderr or "")
    except subprocess.TimeoutExpired:
        return "外れ", "時間切れ", "", True
    return ("OK" if rc == 0 else "外れ"), head60(last_line(out)), out, False


def check_pixdiff(rev, model):
    rc, out, to = run(py("kf_pixdiff.py", rev, model))
    if to: return "外れ", "時間切れ", out, True
    return ("知らせ" if rc == 0 else "外れ"), last_line(out), out, False


def check_wardrobe():
    """髪型と服の組み合わせ(kf_wardrobe.py check。F75): 今あるモデルを組み合わせで作り直して画素が同じか・全部の組の中身とすき間・はみ出し・帽子の下"""
    rc, out, to = run(py("kf_wardrobe.py", "check"))
    if to: return "外れ", "時間切れ", out, True
    return ("OK" if rc == 0 else "外れ"), head60(bad_rows(out) or last_line(out)), out, False


def main():
    ap = argparse.ArgumentParser(description="commit 前の点検を全部流して表にする")
    ap.add_argument("--quick", action="store_true", help="構文・テスト・親子の木だけ")
    ap.add_argument("--full", action="store_true", help="時間のかかる項目も流す(cubism.json は作り直しても同じ か。1 キャラ 70 秒ほど)")
    ap.add_argument("--before", help="前の版(絵の差を知らせる)")
    ap.add_argument("--models", help="例: ai4,ai4t")
    a = ap.parse_args()
    if a.models:
        models = [m.strip() for m in a.models.split(",") if m.strip()]
    else:
        models = sorted(p.parent.name for p in (ROOT / "models").glob("*/body.src.json"))

    items = [("構文", check_syntax), ("テスト", check_tests)]
    if not a.quick:
        items.append(("golden", check_golden))
        for m in models:
            items.append((f"体の点検 {m}", lambda m=m: check_body("check", m)))
        for m in models:
            items.append((f"紐の揺れ {m}", lambda m=m: check_body("sway", m)))
    items.append(("親子の木", check_tree))
    if a.full:      # 1 キャラ 70 秒ほどかかるので、ふだんの健診では流さない(--full の時だけ。build まわりを触った時に流す)
        for m in models:
            if (ROOT / "models" / m / "keyforms.src.json").exists(): items.append((f"cubism.json は作り直しても同じ {m}", lambda m=m: check_out(m)))
    if not a.quick and (ROOT / "models/ai4/arms.src.json").exists():
        items.append(("腕の下ろした姿と袖の縁", check_arms))
    if not a.quick:
        for m in models:
            mj = (ROOT / "models" / m / "model.json").read_text()
            if '"topwear"' in mj and '"neck"' in mj: items.append((f"首の後ろの肌 {m}", lambda m=m: check_neckback(m))); items.append((f"首まわりの穴 {m}", lambda m=m: check_neckhole(m)))
            if '"braid"' in mj: items.append((f"三つ編みなしの穴 {m}", lambda m=m: check_braid(m)))
            if '"recolor"' in (ROOT / "models" / m / "rig.json").read_text(): items.append((f"色替えの明るいふち {m}", lambda m=m: check_rim(m)))
            if '"armFx"' in (ROOT / "models" / m / "rig.json").read_text(): items.append((f"描く順番 {m}", lambda m=m: check_layers(m))); items.append((f"手のおさまり {m}", lambda m=m: check_handfit(m))); items.append((f"袖先の手 {m}", lambda m=m: check_handcover(m)))
    if not a.quick:
        items.append(("絵の足りない所の判定の試し", check_reveal))
        items.append(("見回り(quick)", lambda: check_sweep(models)))
        if (ROOT / "models/wardrobe.json").exists(): items.append(("髪と服の組み合わせ", check_wardrobe))
        if a.before:
            for m in models:
                items.append((f"絵の差 {a.before} {m}", lambda m=m: check_pixdiff(a.before, m)))

    results = []; t_all = time.time()
    for name, fn in items:
        print(f"{name} … 流している", flush=True)
        t0 = time.time()
        try:
            res, note, out, to = fn()
        except Exception as e:  # 道具の側の事故も、外れとして最後まで流す
            res, note, out, to = "外れ", f"この道具の事故: {e}", repr(e), False
        results.append((name, res, note, out, time.time() - t0))

    print("\n| 項目 | 結果(OK / 外れ / 知らせ) | 一言 | 秒 |\n|---|---|---|---|")
    for name, res, note, _, sec in results:
        print(f"| {name} | {res} | {note.replace('|', '/')} | {sec:.0f} |")
    bad = [r for r in results if r[1] == "外れ"]
    print(f"\n合計 {time.time() - t_all:.0f} 秒・外れ {len(bad)} 個", flush=True)
    for name, _, _, out, _ in bad:
        print(f"\n--- {name}(出力の最後の 15 行) ---")
        print("\n".join(lines_of(out)[-15:]) or "(出力なし)")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
