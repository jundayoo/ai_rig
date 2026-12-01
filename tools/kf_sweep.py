#!/usr/bin/env python3
"""全身の見回り: キャラをいろいろな姿で自動で撮って、おかしい所を拾い、場所つきで知らせる道具(F63・F64 で じゅんが実物で見つけた物を、先に見つけるため)。

使い方(R = uv run -q --with websockets --with pillow --with numpy --with scipy python):
  AI_RIG_MODEL=ai6 R tools/kf_sweep.py --out <フォルダ>            # 全部の姿(69 姿。ページが軽い時は 1 キャラ 20 秒ほど)
  R tools/kf_sweep.py --models ai4,ai4t,ai5,ai6 --out <フォルダ>    # 何キャラか続けて(フォルダの下にキャラごとのフォルダ)
  R tools/kf_sweep.py --quick [--models …]                          # 姿を減らした早い版(15 姿。ページが軽い時は 1 キャラ 4〜5 秒。健診 kf_health.py が呼ぶ)
  R tools/kf_sweep.py --rev <版> --model ai6 --out <フォルダ>       # git の版の形で(前の版に同じ物があったかを見る)
  R tools/kf_sweep.py --selftest [--out <フォルダ>]                 # わざと壊した 4 つの版で、4 種類とも拾えるかを確かめる(拾えなければ終了コード 1)

姿: 首の向き 9 通り × かしげ 3 通り × 目(開く / 閉じる)・体の向き(bodyX ±0.9・bodyY ±1 を首に合わせた物)・
    マウス追従の四隅(lookAt で 4 秒進めた姿)・揺さぶり(shakeX = 70·sin(2π·2.5·t) を入れて進めた途中の 3 コマ)。
    画角は頭のてっぺんの上まで(モデルの座標で y = −80 から)。

拾う物(種類):
  1 縁の段           首(neck)だけを映して左右の縁を行ごとに拾い、1〜2 行で、まわり(上下 6 行ずつ)の傾きから外れて横へ跳ぶ量(px)を出す。
                     顔や髪に隠れている行も見る(首を振ると出てくる)。ぼけて消える縁(首の付け根)と、上下で傾きが変わる角は見ない
  2 まっすぐな切れ目 髪の層の絵の中の「濃さが 1 画素で 0 → 不透明に変わる、縦か横にまっすぐな辺」(絵の箱の端で切れた所・四角く消した跡)に印を付け、
                     その辺が、ほかの層に隠れず・外側と色が違って最終の絵に出ている長さ(px)
  3 ツノ             目より上の、髪の層を合わせた影絵の輪郭(列ごとのいちばん上 = 後ろ髪・前髪の輪郭)から、幅 61px より細く上へ突き出す形の高さ(px)
  4 半透明の重なり   目より手前の髪の層の半透明(濃さ 20〜200 / 255)の面(縁の 1 画素の帯は除く)が、目(まつげ・白目・黒目)に重なる画素の数

出力(--out): 見つけた所ごとの切り抜き(4 倍・赤い印つき)・report.md(姿・種類・層・座標・数字の表)・report.json。何も無ければ「見つからない 0 件」。
終了コード: 見つけたら 1。

- 画面に出さないパペット(キー sweep…。1 キャラ 1 体)だけを使い、終わったら手放す。見えている画面(window.__rig)と 8793 のタブには触らない。姿 20 個ごとに接続を開き直す
- モデルのファイルは書き換えない。層を 1 つだけ映す・印の絵に差し替える、は見回り用のパペットの中だけ
- 拾わない物: 種類 1 = 位置のずれが無い「折れ」だけの縁(絵師が描いた角と、数字で見分けられない)。種類 2 = 縁がぼけた(1 画素で変わらない)平らな端
  (頭の上へ出れば種類 3 が拾う)・まっすぐ下りる毛の縦の縁(箱の端に当たる物だけ見る)。種類 3 = 頭のてっぺんの側だけ(横へ出る毛は見ない)
- ページ(8791 のタブ)が長く開いたままで重い時は、何十倍も時間がかかる(道具のせいではない。1 コマの描画の時間で分かる)
"""
import sys, os, json, asyncio, base64, io, argparse, subprocess, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage as ndi
import kf_cdp
from kf_cdp import Page, ROOT, git_show

BOX = (0, -80, 960, 1040)          # 撮る範囲 [x, y, 幅, 高さ](モデルの座標)。頭のてっぺんの上まで
OY = -BOX[1]
SCREEN_H = 960                     # これより下(画面の外)の物は数えない
GREEN = (77, 153, 77)              # 切り抜きの背景(bg = 0.3, 0.6, 0.3)
CHUNK = 20                         # 接続 1 回で撮る姿の数(ほかの係も同じ Chrome を使う)
NECK = ["neck"]
EYES = ["eyelash", "eyewhite", "irides", "irides_pupil", "irides_hl", "eyelash_lower", "eye_close-r", "eye_close-l"]
KINDS = {1: "縁の段", 2: "まっすぐな切れ目", 3: "ツノ", 4: "半透明の重なり"}

# しきい値(わざと壊した版 = --selftest が拾え、今の 4 キャラの絵師が描いた形は拾わない所に置いた)
STEP_PX = 0.8        # 種類 1: 1〜2 行で横へ跳ぶ量(まわりの傾きを引いた残り)。段のある版(1f7aad2)は 0.9〜1.35px・今の 4 キャラは 0.5px まで
STEP_WIN = 6         # 種類 1: まわりの傾きを見る行の数(上下それぞれ)
STEP_CORNER = 0.3    # 種類 1: 跳ぶ所の上と下で、傾きがこれより違えば角(段と数えない。px/行)
STEP_RESID = 0.6     # 種類 1: まわりの行の動きがこれより散らばる所(角・丸い所)は見ない
CUT_RUN = 10         # 種類 2: 絵の中のまっすぐな辺の長さ(画素)
CUT_LEN = 5          # 種類 2: 最終の絵に出ている長さ(px)。四角い端の版は 8px・今の ai4 ai4t ai6 は 0px
CUT_CONTRAST = 30    # 種類 2: 辺の内と外の色の差(0〜255)
HORN_W = 61          # 種類 3: これより細い山をツノと見る(px)
HORN_H = 12          # 種類 3: 突き出す高さ(px)。今の 4 キャラの編み込み・てっぺんの丸みは 7px まで・ツノの版は 50px
SEMI = (20, 200)     # 種類 4: 半透明の濃さ
SEMI_PX = 10         # 種類 4: 重なる画素の数(1 かたまり)。今の 4 キャラは合わせて 6 画素まで・半透明の版は 48〜79


def is_hair(name):
    return "hair" in name or name.startswith("front long")


# ---------- 姿 ----------
def poses(quick):
    P = []
    st = lambda name, v: P.append({"name": name, "kind": "static", "set": v})
    eye = {"閉": {"eyeOpenL": 0, "eyeOpenR": 0}}
    if quick:
        st("正面", {})
        st("正面 目閉", eye["閉"])
        for ax, ay, az in [(1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (1, 1, 1), (-1, 1, -1), (1, -1, -1), (-1, -1, 1)]:
            st(f"首 X{ax:+d} Y{ay:+d} Z{az:+d}", {"angleX": ax, "angleY": ay, "angleZ": az})
        st("体 X+0.9 Y+1(首も)", {"bodyX": 0.9, "angleX": 1, "bodyY": 1, "angleY": 1})
        st("体 X-0.9 Y-1(首も)", {"bodyX": -0.9, "angleX": -1, "bodyY": -1, "angleY": -1})
        P.append({"name": "追従 右上", "kind": "follow", "look": [1, 1]})
        P.append({"name": "追従 左下", "kind": "follow", "look": [-1, -1]})
        P.append({"name": "揺さぶり", "kind": "shake", "at": [0.6]})
        return P
    for e in ("開", "閉"):
        for az in (0, -1, 1):
            for ay in (0, 1, -1):
                for ax in (0, 1, -1):
                    v = {"angleX": ax, "angleY": ay, "angleZ": az}
                    if e == "閉":
                        v.update(eye["閉"])
                    st(f"首 X{ax:+d} Y{ay:+d} Z{az:+d} 目{e}", v)
    for sx in (1, -1):
        st(f"体 X{0.9 * sx:+.1f}(首も)", {"bodyX": 0.9 * sx, "angleX": sx})
    for sy in (1, -1):
        st(f"体 Y{sy:+d}(首も)", {"bodyY": sy, "angleY": sy})
    for sx in (1, -1):
        for sy in (1, -1):
            st(f"体 X{0.9 * sx:+.1f} Y{sy:+d}(首も)", {"bodyX": 0.9 * sx, "angleX": sx, "bodyY": sy, "angleY": sy})
    for nm, xy in (("右上", [1, 1]), ("左上", [-1, 1]), ("右下", [1, -1]), ("左下", [-1, -1])):
        P.append({"name": f"追従 {nm}", "kind": "follow", "look": xy})
    P.append({"name": "揺さぶり", "kind": "shake", "at": [0.5, 0.6, 0.7]})
    return P


# ---------- 絵の中のまっすぐな切れ目(種類 2 の印)----------
def cut_marker(a):
    """層の絵の濃さ a から、まっすぐな切れ目(1 画素で 0 → 不透明。箱の端で切れた所も)の印(内側へ 3 画素の帯)と、辺の一覧を返す"""
    hi = a >= 160
    pad = np.pad(a, 1)
    out = {"上": pad[:-2, 1:-1] <= 30, "下": pad[2:, 1:-1] <= 30, "左": pad[1:-1, :-2] <= 30, "右": pad[1:-1, 2:] <= 30}
    inward = {"上": (1, 0), "下": (-1, 0), "左": (0, 1), "右": (0, -1)}
    mark = np.zeros(a.shape, bool)
    segs = []
    H, W = a.shape
    for side, o in out.items():
        edge = hi & o
        st = np.zeros((3, 3), int)
        if side in ("上", "下"):
            st[1, :] = 1
        else:
            st[:, 1] = 1
        lab, n = ndi.label(edge, structure=st)
        if not n:
            continue
        size = np.bincount(lab.ravel())
        keep = np.zeros(n + 1, bool)
        keep[1:] = size[1:] >= CUT_RUN
        if side in ("左", "右"):
            # 縦の辺は、絵の箱の端に当たる物だけ(まっすぐ下りる毛の縁は、絵師が描いた形でも 1 画素で変わる)
            col = 0 if side == "左" else W - 1
            on = np.zeros(n + 1, bool)
            on[np.unique(lab[:, col])] = True
            keep &= on
        objs = ndi.find_objects(lab)
        for i in np.nonzero(keep)[0]:
            sl = objs[i - 1]
            y0, x0, y1, x1 = sl[0].start, sl[1].start, sl[0].stop - 1, sl[1].stop - 1
            border = (side == "上" and y0 == 0) or (side == "下" and y0 == H - 1) or (side == "左" and x0 == 0) or (side == "右" and x0 == W - 1)
            if not border:
                # 両方の端で、となりの行へ 1 段ずれて同じ向きの辺が続く物は、ゆるい弧のてっぺんか斜めの線(絵師が描いた輪郭)。切れ目は、端で角になって終わる
                # (続く辺が短い = 急に下りる横の縁は、角と見る)
                need = max(3, int(size[i]) // 4)

                def cont(x):
                    return any(0 <= yy < H and 0 <= xx < W and size[lab[yy, xx]] >= need and lab[yy, xx] for yy in (y0 - 1, y0 + 1) for xx in (x, x - 1, x + 1))
                if cont(x0 - 1) and cont(x1 + 1):
                    keep[i] = False
                    continue
            segs.append({"side": side, "x": int(x0), "y": int(y0), "len": int(size[i]), "box_edge": bool(border)})
        k = keep[lab]
        if not k.any():
            continue
        dy, dx = inward[side]
        for s in range(3):
            sh = np.roll(k, (dy * s, dx * s), axis=(0, 1))
            if dy * s > 0: sh[:dy * s] = False
            if dy * s < 0: sh[dy * s:] = False
            if dx * s > 0: sh[:, :dx * s] = False
            if dx * s < 0: sh[:, dx * s:] = False
            mark |= sh & hi
    return mark, segs


def marker_url(mark):
    im = np.zeros(mark.shape + (4,), np.uint8)
    im[mark] = 255
    b = io.BytesIO()
    Image.fromarray(im, "RGBA").save(b, "PNG")
    return "data:image/png;base64," + base64.b64encode(b.getvalue()).decode()


def layer_png(model, rev, file):
    if rev is None:
        return Image.open(ROOT / "models" / model / file).convert("RGBA")
    b = subprocess.run(["git", "-C", str(ROOT), "show", f"{rev}:models/{model}/{file}"], capture_output=True)
    if b.returncode:
        raise RuntimeError(f"{rev} に models/{model}/{file} が無い")
    return Image.open(io.BytesIO(b.stdout)).convert("RGBA")


# ---------- ブラウザの中 ----------
def js_setup(key, markers):
    """層を 1 つだけ映す仕掛け(パペットの中だけ)と、切れ目の印の絵を用意する"""
    return ("(async()=>{const p=window.__kfq[%s];p.__solo=null;const o=p._layerAlpha.bind(p);p._layerAlpha=(L,S)=>p.__solo&&!p.__solo.includes(L.name)?0:o(L,S);"
            "const u=p._underAlpha.bind(p);p._underAlpha=(un,S)=>p.__solo&&!p.__solo.includes(un.layer)?0:u(un,S);"
            "const M=%s,gl=p.gl;p.__mk={};for(const n in M){const im=await new Promise((res,rej)=>{const i=new Image();i.onload=()=>res(i);i.onerror=()=>rej(new Error('印の絵'));i.src=M[n]});"
            "const t=gl.createTexture();gl.bindTexture(gl.TEXTURE_2D,t);gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL,true);gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA,gl.RGBA,gl.UNSIGNED_BYTE,im);"
            "gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MIN_FILTER,gl.LINEAR);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MAG_FILTER,gl.LINEAR);"
            "gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_S,gl.CLAMP_TO_EDGE);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_T,gl.CLAMP_TO_EDGE);p.__mk[n]=t}"
            "return 1})()") % (json.dumps(key), json.dumps(markers))


def js_cap(key, items, pre=""):
    """items = [{solo: [層の名前] か null, mk: 印の絵に差し替える層 か null, above: この層より後に描く層だけ映す}] を順に撮る(背景は透明)。
    1 枚目は全部の層(solo = null)にする(その姿の描く順を、そこで読む)。pre = 撮る前に流す JS(p がパペット)。返す物 = {order: 描く順の名前, urls}"""
    x, y, w, h = BOX
    return ("(()=>{const p=window.__kfq[%s];%s;p.clearColor=[0,0,0,0];const cw=p.canvas.width,ch=p.canvas.height,out=[];"
            "p.view=[%d,%d,%d,%d];p.canvas.width=%d;p.canvas.height=%d;"
            "let order=null;try{for(const it of %s){p.__solo=it.solo;if(it.above){const i=order.lastIndexOf(it.above);p.__solo=order.slice(i+1)}"
            "let L=null,t=null;if(it.mk){L=p.byName[it.mk];t=L.tex;L.tex=p.__mk[it.mk]}"
            "try{p.render()}finally{if(L)L.tex=t}if(!order)order=(p.kf?p.kf.sorted:p.order).map(d=>d.L.name);out.push(p.canvas.toDataURL('image/png'))}}"
            "finally{p.__solo=null;p.view=null;p.canvas.width=cw;p.canvas.height=ch}return {order,urls:out}})()") % (json.dumps(key), pre, x, y, w, h, w, h, json.dumps(items))


JS_LIVE = "p.auto=true;p.releaseAll();if(p.follow){p.follow.x=p.follow.y=p.follow.ex=p.follow.ey=0}"


def dec(u):
    return np.asarray(Image.open(io.BytesIO(base64.b64decode(u.split(",", 1)[1]))).convert("RGBA")).astype(np.int16)


# ---------- 測る ----------
def over_green(c):
    a = c[..., 3:4].astype(np.float32) / 255
    return (c[..., :3] * a + np.array(GREEN, np.float32) * (1 - a)).astype(np.int16)


def edge_rows(a):
    """行ごとの左右の縁(濃さ 128 をまたぐ所。小数)。{行: (左, 右, 左がくっきりか, 右がくっきりか)}。
    くっきり = 縁から 3px 内側がもう不透明(首の付け根のように、ぼかして消える縁は違う)"""
    m = a >= 128
    cnt = m.sum(1)
    out = {}
    W = a.shape[1]
    for y in np.nonzero(cnt >= 8)[0]:
        r = a[y].astype(float)
        l = int(m[y].argmax()); rr = W - 1 - int(m[y, ::-1].argmax())
        xl = l - (r[l] - 128) / max(1.0, r[l] - r[l - 1]) if l > 0 else float(l)
        xr = rr + (r[rr] - 128) / max(1.0, r[rr] - r[rr + 1]) if rr < W - 1 else float(rr)
        out[int(y)] = (xl, xr, r[min(l + 3, W - 1)] >= 235, r[max(rr - 3, 0)] >= 235)
    return out


def find_steps(s, layer):
    """種類 1: 縁の段。層だけを映した絵で、行ごとの縁の位置が、1〜2 行で、まわりの傾きから外れて横へ跳ぶ量(px)。
    顔や髪に隠れている行も見る(じゅんは首だけの絵で段を見つけた。首を振ると出てくる)"""
    e = edge_rows(s[..., 3])
    found, worst = [], 0.0
    runs, cur = [], []
    for y in sorted(e):
        if cur and y != cur[-1] + 1:
            runs.append(cur); cur = []
        cur.append(y)
    if cur:
        runs.append(cur)
    n = STEP_WIN
    for ys in runs:
        if len(ys) < 2 * n + 12:
            continue
        ys = ys[3:-3]
        for si, side in enumerate(("左", "右")):
            x = np.array([e[y][si] for y in ys])
            d = np.diff(x)
            ok = np.array([ys[j] - OY < SCREEN_H and bool(e[ys[j]][2 + si]) for j in range(len(ys))])   # 画面の中で、くっきりした縁の行だけ
            hits = []
            for i in range(n, len(ys) - n - 2):
                for k in (1, 2):
                    # まわりの傾き = 跳ぶ所の上 n 行と下 n 行の、1 行ごとの動きの真ん中の値(曲がっているだけの所は 0 に近くなる)
                    around = np.concatenate([d[i - n:i], d[i + k:i + k + n]])
                    slope = float(np.median(around))
                    if np.abs(around - slope).max() > STEP_RESID:
                        continue
                    # 上と下で傾きが違う所は「角」(首の付け根の丸みなど、絵師が描いた形)。段 = 傾きは同じで、位置だけがずれる所
                    if abs(float(np.median(d[i - n:i])) - float(np.median(d[i + k:i + k + n]))) > STEP_CORNER:
                        continue
                    jump = float(x[i + k] - x[i] - k * slope)
                    if not ok[i - 1:i + k + 2].all():
                        continue
                    worst = max(worst, abs(jump))
                    if abs(jump) >= STEP_PX:
                        hits.append((i, jump, k))
            grp = []
            for h in hits:
                if grp and h[0] - grp[-1][0] > 3:
                    found.append(_step_item(grp, ys, x, layer, side)); grp = []
                grp.append(h)
            if grp:
                found.append(_step_item(grp, ys, x, layer, side))
    return found, worst


def _step_item(grp, ys, x, layer, side):
    i, jump, k = max(grp, key=lambda h: abs(h[1]))
    return {"kind": 1, "layer": layer, "x": round(float(x[i]), 1), "y": ys[i] - OY, "value": round(abs(jump), 2), "unit": "px の段",
            "detail": f"{side}の縁・{k} 行で {jump:+.2f}px 跳ぶ", "group": f"{layer} {side}の縁"}


def find_cuts(cg, s, mk, above, layer):
    """種類 2: 絵のまっすぐな切れ目が最終の絵に出ている。cg = 緑の上の最終の絵・s = その層だけ・mk = 切れ目の印・above = その層より後に描く層だけ"""
    M = mk[..., 3] >= 128
    if not M.any():
        return [], 0
    Mv = M & (s[..., 3] >= 100) & (above[..., 3] < 128)       # 上に何も乗っていない印の画素
    if not Mv.any():
        return [], 0
    ring = ndi.binary_dilation(M, iterations=2) & (s[..., 3] <= 40) & (above[..., 3] < 128)
    # 辺の内側の色(まわり 7×7 の、見えている印の画素の、最終の絵での平均)
    w = Mv.astype(np.float32)
    den = ndi.uniform_filter(w, 7)
    ref = np.stack([ndi.uniform_filter(w * cg[..., k], 7) for k in range(3)], -1) / np.maximum(den[..., None], 1e-6)
    diff = np.abs(cg - ref).max(-1)
    F = ring & (den > 1e-3) & (diff >= CUT_CONTRAST)
    F[OY + SCREEN_H:] = False
    lab, n = ndi.label(F, structure=np.ones((3, 3), int))
    found, worst = [], 0
    for i, sl in enumerate(ndi.find_objects(lab), 1):
        ln = max(sl[0].stop - sl[0].start, sl[1].stop - sl[1].start)
        worst = max(worst, ln)
        if ln < CUT_LEN:
            continue
        ys, xs = np.nonzero(lab[sl] == i)
        cx, cy = sl[1].start + xs.mean(), sl[0].start + ys.mean()
        found.append({"kind": 2, "layer": layer, "x": round(float(cx), 1), "y": round(float(cy - OY), 1), "value": int(ln), "unit": "px 出ている",
                      "detail": f"長さ {ln}px・内と外の色の差 {float(diff[lab == i].mean()):.0f}", "group": layer,
                      "box": [int(sl[1].start), int(sl[0].start - OY), int(sl[1].stop), int(sl[0].stop - OY)]})
    return found, worst


def find_horns(ha, eye_top):
    """種類 3: 髪の層を合わせた影絵 ha の、頭のてっぺんの輪郭(列ごとのいちばん上)から、上へ細く突き出す形。幅 HORN_W より細い山を、まわりの輪郭からの高さで測る"""
    if eye_top is None or eye_top < 30:
        return [], 0
    T = ha[:eye_top] > 128
    has = T.any(0)
    if not has.any():
        return [], 0
    h = np.where(has, eye_top - T.argmax(0), 0)                # 目の上の線からの高さ
    smooth = ndi.maximum_filter1d(ndi.minimum_filter1d(h, HORN_W), HORN_W)   # 幅 HORN_W より細い山を削った輪郭
    res = h - smooth
    worst = int(res.max())
    lab, n = ndi.label(res >= HORN_H)
    found = []
    for i, sl in enumerate(ndi.find_objects(lab), 1):
        x0, x1 = sl[0].start, sl[0].stop
        hh = int(res[x0:x1].max())
        xm = x0 + int(res[x0:x1].argmax())
        ytop = eye_top - int(h[x0:x1].max())
        found.append({"kind": 3, "layer": "(髪の影絵)", "x": float(xm), "y": ytop - OY, "value": hh, "unit": "px 突き出す",
                      "detail": f"高さ {hh}px・幅 {x1 - x0}px", "group": "頭のてっぺん " + ("左" if (x0 + x1) / 2 < 480 else "右"),
                      "box": [int(x0), int(ytop - OY), int(x1), int(ytop - OY + hh)]})
    return found, worst


def find_semi(s, eyes, covered, layer):
    """種類 4: 髪の半透明の面が目に重なる"""
    a = s[..., 3]
    semi = (a >= SEMI[0]) & (a <= SEMI[1])
    ys, xs = np.nonzero(eyes)
    if not len(ys) or not semi.any():
        return [], 0
    y0, y1, x0, x1 = max(0, ys.min() - 3), ys.max() + 4, max(0, xs.min() - 3), xs.max() + 4
    core = ndi.binary_erosion(semi[y0:y1, x0:x1], structure=np.ones((3, 3), bool)) & eyes[y0:y1, x0:x1] & ~covered[y0:y1, x0:x1]
    nall = int(core.sum())
    lab, n = ndi.label(core, structure=np.ones((3, 3), int))
    found = []
    for i, sl in enumerate(ndi.find_objects(lab), 1):
        m = lab[sl] == i
        k = int(m.sum())
        if k < SEMI_PX:
            continue
        yy, xx = np.nonzero(m)
        cx, cy = x0 + sl[1].start + xx.mean(), y0 + sl[0].start + yy.mean()
        found.append({"kind": 4, "layer": layer, "x": round(float(cx), 1), "y": round(float(cy - OY), 1), "value": k, "unit": "画素 重なる",
                      "detail": f"半透明(濃さ {SEMI[0]}〜{SEMI[1]})の面が目に {k} 画素", "group": layer,
                      "box": [int(x0 + sl[1].start), int(y0 + sl[0].start - OY), int(x0 + sl[1].stop), int(y0 + sl[0].stop - OY)]})
    return found, nall


# ---------- 切り抜き ----------
def crop_png(cg, f, path, zoom=4, pad=56):
    """見つけた所の切り抜き(4 倍・赤い枠)。cg が 2 枚なら横に並べる(左 = 最終の絵・右 = その層だけ)"""
    if isinstance(cg, tuple):
        ims = [_crop(g, f, zoom, pad) for g in cg]
        im = Image.new("RGB", (sum(i.width for i in ims) + 8 * (len(ims) - 1), ims[0].height), "white")
        x = 0
        for i in ims:
            im.paste(i, (x, 0)); x += i.width + 8
    else:
        im = _crop(cg, f, zoom, pad)
    im.save(path)


def _crop(cg, f, zoom, pad):
    x, y = f["x"], f["y"] + OY
    b = f.get("box")
    if b:
        x0, y0, x1, y1 = b[0], b[1] + OY, b[2], b[3] + OY
    else:
        x0, y0, x1, y1 = x - 5, y - 5, x + 5, y + 5
    H, W = cg.shape[:2]
    cx0, cy0 = int(max(0, min(x0, x) - pad)), int(max(0, min(y0, y) - pad))
    cx1, cy1 = int(min(W, max(x1, x) + pad)), int(min(H, max(y1, y) + pad))
    im = Image.fromarray(cg[cy0:cy1, cx0:cx1].astype(np.uint8), "RGB").resize(((cx1 - cx0) * zoom, (cy1 - cy0) * zoom), Image.NEAREST)
    d = ImageDraw.Draw(im)
    m = 4   # 印は、見つけた所の少し外に赤い枠(中の絵を隠さない)
    d.rectangle([(x0 - cx0 - m) * zoom, (y0 - cy0 - m) * zoom, (x1 - cx0 + m) * zoom, (y1 - cy0 + m) * zoom], outline=(255, 0, 0), width=2)
    return im


# ---------- 見回り ----------
async def sweep(model, rev=None, quick=False, out=None, only=None, pose_list=None, log=print):
    """1 キャラを見回る。返す物 = {findings, margins, poses, cuts}"""
    kf_cdp.MODEL = f"models/{model}/"
    src = git_show(rev, f"models/{model}/model.json") if rev else (ROOT / "models" / model / "model.json").read_text()
    if not src:
        raise RuntimeError(f"{rev or 'work'} に models/{model}/model.json が無い")
    meta = json.loads(src)
    names = [l["name"] for l in meta["layers"]]
    hair = [n for n in names if is_hair(n)]
    necks = [n for n in NECK if n in names]
    eyes = [n for n in EYES if n in names]
    files = {l["name"]: l["file"] for l in meta["layers"]}
    markers, cuts = {}, {}
    for n in hair:
        mark, segs = cut_marker(np.asarray(layer_png(model, rev, files[n]))[..., 3].astype(np.int16))
        if segs:
            markers[n] = marker_url(mark); cuts[n] = segs
    P = pose_list or poses(quick)
    items = [{"solo": None}] + [{"solo": [n]} for n in hair] + [{"solo": [n], "mk": n} for n in markers] + [{"solo": [], "above": n} for n in markers] \
        + [{"solo": [n]} for n in necks] + [{"solo": eyes}]
    tags = [("all",)] + [("solo", n) for n in hair] + [("mk", n) for n in markers] + [("above", n) for n in markers] + [("solo", n) for n in necks] + [("eyes",)]
    key = f"sweep_{model}_{os.getpid()}"   # ほかの係が同じ時に流しても、名前がぶつからない
    findings, margins = [], {k: 0 for k in KINDS}
    crops = {}
    # 撮る 1 枚ごとの手順: set = 止めた姿の値・pre = 撮る前に流す JS・cont = 前の 1 枚の続き(揺さぶりの 2 コマ目から)・replay = 最初からやり直す時の JS
    shots = []
    shake = lambda a, b: f"for(let i={a};i<{b};i++){{p.shakeX=70*Math.sin(2*Math.PI*2.5*(i+1)/30);p.update(1/30)}}"
    for p in P:
        if p["kind"] == "static":
            shots.append({"name": p["name"], "set": p["set"], "pre": "", "live": False})
        elif p["kind"] == "live":          # 自動の動きの途中(js = 撮る前に流す JS。例: 仕草を出して何コマか進める。sweep(pose_list=…) で渡す)
            shots.append({"name": p["name"], "set": {}, "live": True, "pre": JS_LIVE + p["js"]})
        elif p["kind"] == "follow":
            shots.append({"name": p["name"], "set": {}, "live": True,
                          "pre": JS_LIVE + f"for(let i=0;i<120;i++){{p.lookAt({p['look'][0]},{p['look'][1]});p.update(1/30)}}"})
        else:
            prev = 0
            for f in sorted(int(round(t * 30)) for t in p["at"]):
                shots.append({"name": f"{p['name']} {f / 30:.2f} 秒", "set": {}, "live": True, "cont": prev > 0,
                              "pre": ("" if prev else JS_LIVE) + shake(prev, f), "replay": JS_LIVE + shake(0, f)})
                prev = f
    for c0 in range(0, len(shots), CHUNK):
        async with Page() as pg:
            # パペットは 1 キャラ 1 体。接続を開き直しても同じ物を続けて使う(作るたびにページのメモリが少し残るので、数を増やさない)。
            # ページが読み直されて消えていたら作り直す。途中で落ちた時は Page が手放す
            k = json.dumps(key)
            if c0 and await pg.ev(f"!!(window.__kfq&&window.__kfq[{k}]&&window.__kfq[{k}].__mk)"):
                pg.keys.append(key)
            else:
                await pg.puppet(key, rev)
                await pg.ev(js_setup(key, markers))
            for sh in shots[c0:c0 + CHUNK]:
                name, pre = sh["name"], sh["pre"]
                if not sh.get("cont"):
                    await pg.pose(key, sh["set"])
                elif sh is shots[c0]:
                    # 揺さぶりの途中で接続を開き直した時は、最初からやり直す
                    await pg.pose(key, {})
                    pre = sh["replay"]
                last = sh is shots[min(c0 + CHUNK, len(shots)) - 1] or not shots[shots.index(sh) + 1].get("cont")
                r = await pg.ev(js_cap(key, items, pre))
                order = r["order"]
                eye_i = max([order.index(n) for n in eyes if n in order] or [-1])
                front_hair = [n for n in hair if n in order and order.index(n) > eye_i]
                if sh["live"] and last:
                    await pg.ev(f"(()=>{{const p=window.__kfq[{json.dumps(key)}];p.shakeX=0;p.lookAt(null);return 1}})()")
                im = dict(zip(tags, r["urls"]))
                c = dec(im[("all",)]); cg = over_green(c)
                S = {n: dec(im[("solo", n)]) for n in hair + necks}
                em = dec(im[("eyes",)])[..., 3] > 128
                eye_top = int(np.nonzero(em.any(1))[0][0]) if em.any() else None
                got = []
                if not only or 1 in only:
                    for n in necks:
                        f, w = find_steps(S[n], n); got += f; margins[1] = max(margins[1], w)
                if not only or 2 in only:
                    for n in markers:
                        f, w = find_cuts(cg, S[n], dec(im[("mk", n)]), dec(im[("above", n)]), n); got += f; margins[2] = max(margins[2], w)
                if not only or 3 in only:
                    ha = np.max([S[n][..., 3] for n in hair], 0) if hair else np.zeros(em.shape, np.int16)
                    f, w = find_horns(ha, eye_top); got += f; margins[3] = max(margins[3], w)
                if not only or 4 in only:
                    for k, n in enumerate(front_hair):
                        cov = np.zeros(em.shape, bool)
                        for n2 in front_hair:
                            if order.index(n2) > order.index(n):
                                cov |= S[n2][..., 3] > 200
                        f, w = find_semi(S[n], em, cov, n); got += f; margins[4] = max(margins[4], w)
                for f in got:
                    f["pose"] = name; f["model"] = model
                    g = (f["kind"], f["group"])
                    if out and (g not in crops or f["value"] > crops[g][0]["value"]):
                        crops[g] = (f, (cg, over_green(S[f["layer"]])) if f["kind"] == 1 else cg)
                findings += got
                log(f"  {name}: {len(got)} 件" if got else f"  {name}: なし")
            if c0 + CHUNK < len(shots):
                pg.keys.remove(key)   # 次の接続でも使うので、まだ手放さない(最後の接続で手放す)
    if out:
        os.makedirs(out, exist_ok=True)
        for (kind, group), (f, cg) in crops.items():
            fn = f"k{kind}_{group.replace(' ', '_').replace('(', '').replace(')', '')}_{f['pose'].replace(' ', '_')}.png"
            crop_png(cg, f, os.path.join(out, fn))
            for g in findings:
                if (g["kind"], g["group"]) == (kind, group):
                    g["crop"] = fn; g["crop_pose"] = f["pose"]
    return {"model": model, "rev": rev or "work", "poses": len(shots), "findings": findings, "margins": margins, "cuts": cuts}


def report(res, out):
    """report.md と report.json を書く(1 キャラ)。画面に出す要約の行を返す"""
    F = res["findings"]
    lines = [f"# 見回り {res['model']}({res['rev']})", "", f"姿 {res['poses']} 個・" + (f"見つけた所 {len(F)} 件" if F else "見つからない 0 件"), ""]
    if F:
        groups = {}
        for f in F:
            groups.setdefault((f["kind"], f["group"]), []).append(f)
        lines += ["## まとめ(同じ所は 1 行に。数字はいちばん大きい姿の物)", "", "| 種類 | 層・場所 | 出た姿の数 | いちばん大きい姿 | 座標 (x, y) | 数字 | 切り抜き |", "|---|---|---|---|---|---|---|"]
        for (kind, group), fs in sorted(groups.items()):
            w = max(fs, key=lambda f: f["value"])
            lines.append(f"| {kind} {KINDS[kind]} | {group} | {len(fs)} | {w['pose']} | ({w['x']}, {w['y']}) | {w['detail']} | {w.get('crop', '')} |")
        lines += ["", "## 全部(姿ごと)", "", "| 姿 | 種類 | 層 | 座標 (x, y) | 数字 |", "|---|---|---|---|---|"]
        for f in F:
            lines.append(f"| {f['pose']} | {f['kind']} {KINDS[f['kind']]} | {f['layer']} | ({f['x']}, {f['y']}) | {f['detail']} |")
    m = res["margins"]
    lines += ["", "## 種類ごとの、いちばん大きい数字(しきい値と比べる用)", "",
              f"- 1 縁の段(1〜2 行で跳ぶ量): {m[1]:.2f}px({STEP_PX}px から)",
              f"- 2 切れ目が出ている長さ: {m[2]}px({CUT_LEN}px から)。絵の中のまっすぐな辺: " + (", ".join(f"{n} {len(s)} 本" for n, s in res["cuts"].items()) or "なし"),
              f"- 3 ツノの高さ: {m[3]}px({HORN_H}px から)", f"- 4 目に重なる半透明の面: {m[4]} 画素({SEMI_PX} 画素のかたまりから)", "",
              "座標はモデルの画面(960 × 960。頭の上は y がマイナス)。"]
    if out:
        os.makedirs(out, exist_ok=True)
        open(os.path.join(out, "report.md"), "w").write("\n".join(lines) + "\n")
        json.dump(res, open(os.path.join(out, "report.json"), "w"), ensure_ascii=False, indent=1)
    kinds = sorted({f["kind"] for f in F})
    return f"{res['model']}({res['rev']}): 姿 {res['poses']} 個・" + (f"見つけた所 {len(F)} 件(種類 {', '.join(str(k) for k in kinds)})" if F else "見つからない 0 件")


# ---------- わざと壊した版で確かめる ----------
def horn_rev():
    r = subprocess.run(["git", "-C", str(ROOT), "log", "--format=%h %s"], capture_output=True, text=True).stdout
    for l in r.splitlines():
        if "根元まで不透明な絵に差し替える" in l:
            return l.split()[0]
    return "0634fc7"


def selftest(out):
    st = lambda name, v: {"name": name, "kind": "static", "set": v}
    cases = [
        ("a 首の縁に段がある版", "ai4", "1f7aad2", 1, [st("首 X+1 Y+1 Z+1", {"angleX": 1, "angleY": 1, "angleZ": 1}), st("首 Y+1", {"angleY": 1}), st("首 X-1 Y+1 Z-1", {"angleX": -1, "angleY": 1, "angleZ": -1})]),
        ("b 房が頭の上へ突き抜けた版", "ai6", horn_rev(), 3, [st("正面", {}), st("首 X+1", {"angleX": 1})]),
        ("c 房の上の端を四角く消した版", "ai6", "d1b098e", 2, [st("首 X+1", {"angleX": 1})]),
        ("d 目じりに半透明の髪が重なる版", "ai6", "d23df3a", 4, [st("正面", {}), st("首 X+1", {"angleX": 1})]),
    ]
    bad = 0
    print("| わざと壊した物 | キャラ・版 | 拾うはずの種類 | 結果 | 拾った数字 |\n|---|---|---|---|---|")
    for name, model, rev, kind, pl in cases:
        try:
            d = os.path.join(out, name.split()[0]) if out else None
            res = asyncio.run(sweep(model, rev, pose_list=pl, out=d, log=lambda *_: None))
            if d:
                report(res, d)
            hit = [f for f in res["findings"] if f["kind"] == kind]
            ok = bool(hit)
            note = "; ".join(f"{f['pose']}: {f['layer']} ({f['x']}, {f['y']}) {f['detail']}" for f in sorted(hit, key=lambda f: -f["value"])[:2]) or f"拾えない(いちばん大きい数字 {res['margins'][kind]})"
        except Exception as e:
            ok, note = False, f"測れない: {e}"
        bad += not ok
        print(f"| {name} | {model} {rev} | {kind} {KINDS[kind]} | {'拾った' if ok else '外れ'} | {note.replace('|', '/')} |", flush=True)
    print(f"\n判定の試し: {len(cases) - bad} / {len(cases)} を拾った" + ("" if not bad else " ← 外れ"))
    return 1 if bad else 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--model", help="キャラ(省くと AI_RIG_MODEL、無ければ ai4)")
    ap.add_argument("--models", help="続けて見るキャラ。例: ai4,ai4t,ai5,ai6")
    ap.add_argument("--rev", help="git の版(省くと作業ツリー)")
    ap.add_argument("--out", help="切り抜きと report.md / report.json を書くフォルダ")
    ap.add_argument("--quick", action="store_true", help="姿を減らした早い版")
    ap.add_argument("--selftest", action="store_true", help="わざと壊した版で、4 種類とも拾えるかを確かめる")
    ap.add_argument("--only", help="種類を絞る。例: 1,3")
    a = ap.parse_args()
    if a.selftest:
        sys.exit(selftest(a.out))
    models = [m.strip() for m in a.models.split(",") if m.strip()] if a.models else [a.model or os.environ.get("AI_RIG_MODEL") or "ai4"]
    only = {int(k) for k in a.only.split(",")} if a.only else None
    total, t0 = 0, time.time()
    summary = []
    for m in models:
        print(f"{m} … 見回っている", flush=True)
        out = (os.path.join(a.out, m) if len(models) > 1 else a.out) if a.out else None
        res = asyncio.run(sweep(m, a.rev, a.quick, out, only))
        summary.append(report(res, out))
        total += len(res["findings"])
        for f in res["findings"]:
            print(f"    {f['pose']} / {f['kind']} {KINDS[f['kind']]} / {f['layer']} / ({f['x']}, {f['y']}) / {f['detail']}")
    print()
    for s in summary:
        print(s)
    print(f"見回り{'(quick)' if a.quick else ''}: " + (f"見つけた所 {total} 件 ← 外れ" if total else "見つからない 0 件") + f"・{time.time() - t0:.0f} 秒" + (f"・{a.out}" if a.out else ""))
    sys.exit(1 if total else 0)


if __name__ == "__main__":
    main()
