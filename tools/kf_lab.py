"""解析の道具(kf_detectsheet / kf_report / kf_golden / kf_motion)が共通で使う小物。

- 版(git の rev)ごとのモデルと見本のファイルを一時フォルダに書き出す(tree)。"work" か None = 作業ツリーそのまま
- 既存の点検(kf_qa.py の各点検・kf_tool.py check・kf_neck_art.py check)を、決めた版で流して、出た表を受け取る(run_check)
  見る版は「後」のパペット(rev=None で作る物)をその版に差し替えて決める。読む設定ファイル(keyforms・rig・model・見本)もその版の物にする。
  物差し(kf_detect などの道具のコード)は作業ツリーの今の物(前と後を同じ物差しで測るため)
- 表(| で始まる行)を拾って、2 つの版で同じ所の数字を比べる(parse_tables / diff_tables)

既存の kf_*.py は書き換えない(属性を差し替えて呼ぶだけ)。
"""
import asyncio, contextlib, importlib.util, io, json, re, shutil, subprocess, sys, tempfile
from argparse import Namespace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import kf_cdp
import kf_model
from kf_cdp import ROOT

FONT = "/System/Library/Fonts/ヒラギノ角ゴシック W4.ttc"
WORK = ("work", "", None)
_TREES = {}


# ---------- 版 ----------
def git(*a):
    return subprocess.run(["git", "-C", str(ROOT), *a], capture_output=True, text=True)


def short(rev):
    if rev in WORK: return "work"
    r = git("rev-parse", "--short", rev)
    if r.returncode: raise SystemExit(f"git の版が見つからない: {rev}")
    return r.stdout.strip()


def subject(rev):
    if rev in WORK: return "作業ツリー(commit していない今のファイル)"
    return git("log", "-1", "--format=%s", rev).stdout.strip()


def use_model(model):
    """kf_cdp(パペットを作る所)が読むモデルのフォルダを切り替える"""
    kf_cdp.MODEL = f"models/{model}/"
    import kf_detect
    kf_detect.configure(model)                      # 見本の色分け・目印の拾い方も、そのキャラの設定(keyforms.src.json の detect)に


def tree(rev, model):
    """その版の models/<model> と、keyforms.src.json の refs が指す見本の絵を一時フォルダに書き出して、そのフォルダ(ROOT の代わり)を返す"""
    if rev in WORK: return ROOT
    key = (short(rev), model)
    if key in _TREES: return _TREES[key]
    d = Path(tempfile.mkdtemp(prefix=f"kflab_{key[0]}_"))
    src = json.loads(git("show", f"{rev}:models/{model}/keyforms.src.json").stdout or "{}")
    R = src.get("refs", {})
    paths = {f"models/{model}"} | {p for p in [R.get("front")] + list(R.get("keys", {}).values()) + list(R.get("diag", {}).values()) if p}
    paths = [p for p in paths if git("cat-file", "-e", f"{rev}:{p}").returncode == 0]
    a = subprocess.run(["git", "-C", str(ROOT), "archive", rev, *paths], capture_output=True, check=True)
    subprocess.run(["tar", "-x", "-C", str(d)], input=a.stdout, check=True)
    _TREES[key] = d
    return d


def cleanup():
    for d in _TREES.values(): shutil.rmtree(d, ignore_errors=True)
    _TREES.clear()


def module_at(rev, relpath, name):
    """その版のファイル(tools/kf_detect.py など)を、別の名前の module として読む(今の module は変えない)"""
    if rev in WORK:
        spec = importlib.util.spec_from_file_location(name, ROOT / relpath)
    else:
        txt = git("show", f"{rev}:{relpath}")
        if txt.returncode: raise SystemExit(f"{rev} に {relpath} が無い")
        d = Path(tempfile.mkdtemp(prefix="kflab_mod_")); f = d / f"{name}.py"; f.write_text(txt.stdout)
        spec = importlib.util.spec_from_file_location(name, f)
        m = importlib.util.module_from_spec(spec)
        try: spec.loader.exec_module(m)
        finally: shutil.rmtree(d, ignore_errors=True)
        return m
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    return m


# ---------- 「後」のパペットを決めた版で作る ----------
_ORIG_PUPPET = kf_cdp.Page.puppet
_TARGET = {"rev": None}


async def _puppet(self, key, rev=None, seed=7, cubism=True):
    if rev is None and _TARGET["rev"] not in WORK: rev = _TARGET["rev"]
    return await _ORIG_PUPPET(self, key, rev=rev, seed=seed, cubism=cubism)


kf_cdp.Page.puppet = _puppet


@contextlib.contextmanager
def pinned(rev):
    old = _TARGET["rev"]; _TARGET["rev"] = rev
    try: yield
    finally: _TARGET["rev"] = old


# ---------- 既存の点検を流す ----------
QA = ["numbers", "shape", "ratios", "gaps", "fareye", "diag", "outline", "lockgap", "mirror", "cheek", "maxref", "alive", "crown"]
CHECKS = ["kf_tool"] + QA + ["neck_art", "pupil", "lockflow", "locksway", "irisparts", "arms_rest", "arms_seams"]
CHECK_NAME = {"kf_tool": "目印のずれ・折り返し(kf_tool.py check)", "numbers": "目印の動き・拾い直し・すき間(kf_qa numbers)", "shape": "首の長さ・後ろ髪の輪郭と縦横の動き・線の折れ(kf_qa shape)",
              "ratios": "顔の中の比(kf_qa ratios)", "gaps": "前髪と後ろ髪の間の透け(kf_qa gaps)", "fareye": "奥の目の隠れ(kf_qa fareye)", "diag": "斜めの目の形・斜めの目印(kf_qa diag)",
              "outline": "髪の外の輪郭の動き(kf_qa outline)", "lockgap": "手前の横の房と顔の縁のすき間(kf_qa lockgap)", "mirror": "左右の鏡の差(kf_qa mirror)",
              "cheek": "奥の頬・あごの先・面積(kf_qa cheek)", "maxref": "マウス追従の角の見本に無い成分(kf_qa maxref)", "alive": "まばたき・揺れもの(kf_qa alive)", "crown": "頭頂の動きと、頭のてっぺんの髪と後ろ髪の線のつながり(kf_qa crown)", "neck_art": "首の絵の色と付け根(kf_neck_art check)", "pupil": "首を向けた時の瞳孔の位置(kf_eyes pupil)",
              "lockflow": "横の房の見えている動き(止めた形。房の画素全体。kf_lockflow check)", "locksway": "横の房の、動かしている間の見えている動き(揺れもの込み。kf_lockflow sway)",
              "irisparts": "黒目の 3 層(虹彩・瞳孔・ハイライト)の重ねの差・虹彩の穴・縁のにじみ(kf_irisparts check)",
              "arms_rest": "腕を下ろした姿が、腕を付ける前の絵と同じか(kf_arms rest)", "arms_seams": "肩・肘のつなぎ目のすき間(kf_arms seams)"}


def run_check(name, rev, model=kf_model.NAME, log=None):
    """点検 name を、版 rev のモデルで流して、出た文字(表)を返す。見えている画面は変えない(画面に出さないパペット)"""
    import kf_qa, kf_tool, kf_neck_art
    use_model(model)
    T = tree(rev, model); M = T / "models" / model
    kf_qa.MODEL, kf_qa.ROOT = M, T
    kf_tool.MODEL, kf_tool.SRC, kf_tool.ROOT = M, M / "keyforms.src.json", T
    kf_neck_art.MODEL, kf_neck_art.ROOT = M, T
    buf = io.StringIO()
    for attempt in range(5):
        buf = io.StringIO()
        try:
            with pinned(rev), contextlib.redirect_stdout(buf):
                if name == "kf_tool":
                    asyncio.run(kf_tool.check(Namespace(all=True, over=0.0)))
                elif name == "neck_art":
                    argv = sys.argv; sys.argv = ["kf_neck_art.py", "check"]
                    try: kf_neck_art.main()
                    except SystemExit: pass
                    finally: sys.argv = argv
                elif name == "pupil":
                    import kf_eyes
                    try: kf_eyes.cmd_pupil(Namespace(before=None, rev="work" if rev in WORK else rev, model=model, tol=10, vtol=4))
                    except SystemExit: pass
                elif name in ("lockflow", "locksway"):
                    import kf_lockflow
                    kf_lockflow.MODEL, kf_lockflow.ROOT = M, T
                    try: asyncio.run((kf_lockflow.check if name == "lockflow" else kf_lockflow.sway)(Namespace(before=None, rev=None, all=False, spring=None)))
                    except SystemExit: pass
                elif name in ("arms_rest", "arms_seams"):
                    import kf_arms
                    kf_arms.MODEL, kf_arms.ROOT, kf_arms.SRC = M, T, M / "arms.src.json"
                    try: (kf_arms.rest if name == "arms_rest" else kf_arms.seams)(Namespace(rev="work", out=None, only=None))
                    except SystemExit: pass
                elif name == "irisparts":
                    import kf_irisparts
                    kf_irisparts.MODEL = M
                    try: kf_irisparts.check(Namespace(out=None))
                    except SystemExit: pass
                else:
                    asyncio.run(getattr(kf_qa, name)(Namespace(before=None, out="out.png", keep=None)))
            break
        except Exception as e:
            if attempt < 4 and isinstance(e, (RuntimeError, KeyError, TypeError)) and any(k in str(e) for k in ("undefined", "読み直された", "__kfq", "null")):
                if log: log(f"ページが読み直されたのでやり直す: {str(e)[:100]}")
                continue
            # 点検そのものが途中で止まった時は、そこまでに出た表を返す(止まった事も書く)
            return buf.getvalue() + f"\n(点検が途中で止まった: {type(e).__name__}: {str(e)[:160]})\n"
    return buf.getvalue()


# ---------- 表を拾う・比べる ----------
NUM = re.compile(r"[-+−]?\d+(?:\.\d+)?")


def nums(s):
    return [float(x.replace("−", "-")) for x in NUM.findall(s)]


def skeleton(s):
    return NUM.sub("#", s).strip()


def parse_tables(text):
    """| で始まる行の表と、数字のある 1 行の文を拾う。表 = {title, header, rows: [[セル]...]}、文 = {line}"""
    tables, lines, title, cur = [], [], [], None
    for raw in text.splitlines():
        s = raw.strip()
        if s.startswith("|") and s.endswith("|"):
            cells = [c.strip() for c in s.strip("|").split("|")]
            if cur is None:
                cur = {"title": " / ".join(title[-2:]), "header": cells, "rows": []}; tables.append(cur)
            elif all(set(c) <= set("-: ") for c in cells):
                continue
            else:
                cur["rows"].append(cells)
        else:
            cur = None
            if s:
                title.append(s)
                if NUM.search(s) and not s.startswith("書いた"): lines.append(s)
    return {"tables": tables, "lines": lines}


def row_keys(rows):
    first = [r[0] if r else "" for r in rows]
    two = len(set(first)) < len(first)
    out, seen = [], {}
    for r in rows:
        k = (r[0], r[1]) if two and len(r) > 1 else (r[0],)
        n = seen.get(k, 0); seen[k] = n + 1
        out.append(k + ((f"#{n}",) if n else ()))
    return out


def decimals(s):
    """セルの中の数字ごとの小数の桁数"""
    return [len(x.split(".")[1]) if "." in x else 0 for x in NUM.findall(s)]


def significance(a, b, dec=1):
    """変わった大きさの目安(1 以上 = 目で見て分かるくらい)。小数 2 桁以上で書かれた数(比)は 0.05 で 1、それ以外(px・画素の数・度)は 2 で 1"""
    return abs(a - b) / (0.05 if dec >= 2 else 2.0)


def diff_parsed(A, B, check=""):
    """2 つの版の表で、同じ所(表のタイトル・行の頭・列)の数字が変わった所の一覧"""
    out = []
    def tkey(tables):
        seen, ks = {}, []
        for t in tables:
            k = skeleton(t["title"]) + "‖" + "|".join(t["header"]); n = seen.get(k, 0); seen[k] = n + 1; ks.append((k, n))
        return dict(zip(ks, tables))
    TA, TB = tkey(A["tables"]), tkey(B["tables"])
    for k, ta in TA.items():
        tb = TB.get(k)
        if not tb: continue
        ra = dict(zip(row_keys(ta["rows"]), ta["rows"])); rb = dict(zip(row_keys(tb["rows"]), tb["rows"]))
        for rk, a in ra.items():
            b = rb.get(rk)
            if not b: continue
            for ci, (ca, cb) in enumerate(zip(a, b)):
                if ci < len(rk) - (1 if rk[-1].startswith("#") else 0) or ca == cb: continue
                na, nb = nums(ca), nums(cb)
                if len(na) != len(nb) or not na:
                    out.append({"check": check, "table": ta["title"], "row": " ".join(x for x in rk if not x.startswith("#")), "col": ta["header"][ci] if ci < len(ta["header"]) else str(ci),
                                "before": ca, "after": cb, "sig": 99.0}); continue
                s = max(significance(x, y, d) for x, y, d in zip(na, nb, decimals(ca)))
                if s > 0: out.append({"check": check, "table": ta["title"], "row": " ".join(x for x in rk if not x.startswith("#")), "col": ta["header"][ci] if ci < len(ta["header"]) else str(ci),
                                      "before": ca, "after": cb, "sig": round(s, 2)})
    la = {skeleton(l): l for l in A["lines"]}; lb = {skeleton(l): l for l in B["lines"]}
    for k, a in la.items():
        b = lb.get(k)
        if b and a != b:
            na, nb = nums(a), nums(b)
            s = max((significance(x, y, d) for x, y, d in zip(na, nb, decimals(a))), default=99.0) if len(na) == len(nb) else 99.0
            if s > 0: out.append({"check": check, "table": "(文)", "row": k[:80], "col": "", "before": a, "after": b, "sig": round(s, 2)})
    return out


def merged_table(ta, tb):
    """前と後の表を 1 つに(変わったセルは「前 → 後」)。tb が無ければ ta のまま"""
    hdr = "| " + " | ".join(ta["header"]) + " |\n|" + "---|" * len(ta["header"])
    if tb is None: return hdr + "\n" + "\n".join("| " + " | ".join(r) + " |" for r in ta["rows"])
    rb = dict(zip(row_keys(tb["rows"]), tb["rows"])); lines = []
    for rk, a in zip(row_keys(ta["rows"]), ta["rows"]):
        b = rb.get(rk)
        if b is None: lines.append("| " + " | ".join(a) + " |(後に無い行)"); continue
        lines.append("| " + " | ".join(x if x == y else f"{x} → **{y}**" for x, y in zip(a, b)) + " |")
    ka = set(row_keys(ta["rows"]))
    for rk, b in zip(row_keys(tb["rows"]), tb["rows"]):
        if rk not in ka: lines.append("| " + " | ".join(b) + " |(前に無い行)")
    return hdr + "\n" + "\n".join(lines)


def find_cell(parsed, table, row, col, idx=0):
    """表のタイトルに table を含む表の、行の頭が row(リスト。前から順に一致)の行の、見出しに col を含む列の、idx 番目の数字(idx が "all" なら全部)"""
    for t in parsed["tables"]:
        if table not in t["title"] and table not in "|".join(t["header"]): continue
        ci = next((i for i, h in enumerate(t["header"]) if col in h), None)
        if ci is None: continue
        for r in t["rows"]:
            if all(i < len(r) and r[i] == v for i, v in enumerate(row)):
                v = nums(r[ci])
                if not v: return None
                return v if idx == "all" else v[idx]
    return None


# ---------- 絵 ----------
def font(size):
    from PIL import ImageFont
    try: return ImageFont.truetype(FONT, size)
    except OSError: return ImageFont.load_default()


def label(im, text, size=18, fill=(230, 0, 70), xy=(6, 4)):
    from PIL import ImageDraw
    ImageDraw.Draw(im).text(xy, text, font=font(size), fill=fill, stroke_width=3, stroke_fill=(255, 255, 255))
    return im


# 向き: (名前, 見本のキー, パラメータ)。見本のキーは refs.keys / refs.diag のキー(None = 正面)
DIRS9 = [("左上", "-1,1", (-1, 1)), ("上", "0,1", (0, 1)), ("右上", "1,1", (1, 1)),
         ("左", "-1,0", (-1, 0)), ("正面", None, (0, 0)), ("右", "1,0", (1, 0)),
         ("左下", "-1,-1", (-1, -1)), ("下", "0,-1", (0, -1)), ("右下", "1,-1", (1, -1))]


def ref_path(R, key):
    return R["front"] if key is None else (R.get("keys", {}).get(key) or R.get("diag", {}).get(key))


def follow_params(rig, x, y):
    """マウス追従の角(lookAt x, y に寄り切った所)の値。puppet.js の update と同じ式: angleZ = −x × (base + up × max(y, 0))、目線 = 的"""
    T = rig.get("auto", {}).get("follow", {}).get("tilt") or {"base": 0.25, "up": 0}
    return {"angleX": x, "angleY": y, "angleZ": -x * (T.get("base", 0.25) + T.get("up", 0) * max(y, 0)), "eyeX": x, "eyeY": y}
