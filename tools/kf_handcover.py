"""袖先の手の絵(袖に手を入れた手。arm.over = true の手)を、前腕の袖口を全部覆う形に伸ばす。
じゅん「袖が2個ある」(2026-11-25): 前腕の袖にも袖口(リブ)があり、手の絵にも袖口が描いてあるので、2 つ重なって見えた。
直し方: 前腕の袖口を隠す布のレイヤー hand_<手>cuff-<側> を作る(前腕の袖と同じ動き = seg sleeve。手の部品にすると袖と数 px ずれて、上の縁に線と段が出た)。
描く順番は 前腕の袖 → 袖口を隠す布 → 袖先の手(arm.over)。手の絵そのものを上へ伸ばす案は不採用(四角い板になり、手首で回って袖からずれた)。

使い方(キャラは AI_RIG_MODEL):
  uv run -q --with pillow --with numpy python tools/kf_handcover.py build [--hand sleeve]      # 袖口を隠す布を作る(2 回流しても同じ)
  uv run -q --with pillow --with numpy python tools/kf_handcover.py check                      # 覆えている割合を出す(0.97 未満は終了コード 1)
"""
import sys, os, json, argparse
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import kf_model
import numpy as np
from PIL import Image

D = kf_model.DIR


def load():
    return json.loads((D / 'rig.json').read_text()), json.loads((D / 'model.json').read_text())


def cuff_box(L, rig, sd):
    """前腕の袖の、袖口(リブ)の所: 袖の終わりから上へ、幅がいちばん細い所の 1.12 倍までの行。返す値 = (上の y, 下の y, 左 x, 右 x, 絵)"""
    l = L[f'arm_fore-{sd}']; im = np.asarray(Image.open(D / l['file']).convert('RGBA')); a = im[..., 3] > 60
    rows = [(y, np.nonzero(a[y])[0]) for y in range(a.shape[0])]; rows = [(y, xs.min(), xs.max()) for y, xs in rows if len(xs) > 20]
    bot = rows[-1][0]; tail = [r for r in rows if r[0] > bot - 90]; wmin = min(r[2] - r[1] for r in tail[:-12])
    top = bot
    for y, x0, x1 in reversed(tail):
        if x1 - x0 > wmin * 1.12: break
        top = y
    xs0 = min(r[1] for r in tail if r[0] >= top); xs1 = max(r[2] for r in tail if r[0] >= top)
    return l['y'] + top, l['y'] + bot, l['x'] + xs0, l['x'] + xs1, (l, a)


def coverage(L, rig, sd, hand):
    y0, y1, x0, x1, (lf, af) = cuff_box(L, rig, sd)
    covers = [(L[n], np.asarray(Image.open(D / L[n]['file']).convert('RGBA'))[..., 3] > 200) for n in (f'hand_{hand}-{sd}', f'hand_{hand}cuff-{sd}') if n in L]
    tot = cov = 0
    for y in range(y0, y1 + 1):
        for x in range(x0, x1 + 1):
            fy, fx = y - lf['y'], x - lf['x']
            if not (0 <= fy < af.shape[0] and 0 <= fx < af.shape[1] and af[fy, fx]): continue
            tot += 1
            if any(0 <= y - lh['y'] < ah.shape[0] and 0 <= x - lh['x'] < ah.shape[1] and ah[y - lh['y'], x - lh['x']] for lh, ah in covers): cov += 1
    return cov / max(1, tot), (y0, y1, x0, x1)


def build(hand):
    """袖口を隠す布のレイヤー hand_<hand>cuff-<側> を作る(前腕の袖と同じ動きをする袖の部品。seg sleeve・arm.hand でその手の時だけ出る・arm.over)。2 回流しても同じ"""
    rig, mj = load(); L = {l['name']: l for l in mj['layers']}
    for sd in 'rl':
        hn, cn = f'hand_{hand}-{sd}', f'hand_{hand}cuff-{sd}'
        if hn not in L: continue
        y0, y1, x0, x1, (lf, af) = cuff_box(L, rig, sd)
        fore = np.asarray(Image.open(D / lf['file']).convert('RGBA')).astype(float)
        lh = L[hn]; art = np.asarray(Image.open(D / lh['file']).convert('RGBA')).astype(float); aa = art[..., 3] > 200
        ys = [y for y in range(art.shape[0]) if aa[y].sum() > art.shape[1] * 0.5][:12]
        base = art[ys][aa[ys]][:, :3].mean(0)                    # 手の絵の布の色
        edge = np.array([14.0, 11, 13])
        top, bot = y0 - 24, y1 + 30                               # 袖口の 24px 上から、袖口の 30px 下まで(下の端は手の絵の下に隠れる)
        def span(y):                                              # 前腕の袖の、その行の左右の端
            xs = np.nonzero(af[y - lf['y']])[0]; return lf['x'] + xs.min(), lf['x'] + xs.max()
        sl, sr = span(y0)
        # 手の絵が始まる所(袖口の下の端のあたり)の左右の端。布の下の幅をこれに合わせる(合わせないと、手の絵の角がはみ出して段になる)
        hr = [(lh['x'] + int(np.nonzero(aa[y - lh['y']])[0].min()), lh['x'] + int(np.nonzero(aa[y - lh['y']])[0].max())) for y in range(y1 - 10, y1 + 4) if 0 <= y - lh['y'] < aa.shape[0] and aa[y - lh['y']].sum() > 30]
        x0 = min([x0] + [h[0] + 3 for h in hr]) - 5; x1 = max([x1] + [h[1] - 3 for h in hr]) + 5      # 手の絵より 5px 広く(手の絵の始まりの角が、布の輪郭の内側に収まる)
        allr = [span(y) for y in range(top, y0 + 1)]
        X0, X1 = min([sl, x0] + [r[0] for r in allr]) - 6, max([sr, x1] + [r[1] for r in allr]) + 6
        out = np.zeros((bot - top + 1, X1 - X0 + 1, 4))
        for y in range(top, bot + 1):
            if y <= y0: l_, r_ = span(y); l_ += 1; r_ -= 1        # 袖口より上は、袖の輪郭の内側(はみ出さない)
            elif y <= y1:
                u = (y - y0) / (y1 - y0); u = u * u * (3 - 2 * u)
                l_ = sl + 1 + (x0 - 3 - (sl + 1)) * u; r_ = sr - 1 + (x1 + 3 - (sr - 1)) * u      # 袖口の所は、袖口と手の絵より広い筒
            else:                                                 # 袖口より下: 手の絵の輪郭の内側へすぼめる(布の下の端が見えない)
                hy = y - lh['y']; xs = np.nonzero(aa[hy])[0] if 0 <= hy < aa.shape[0] else []
                if len(xs) < 30: continue
                u = (y - y1) / (bot - y1); u = u * u * (3 - 2 * u)
                l_ = (x0 - 3) + (lh['x'] + xs.min() + 5 - (x0 - 3)) * u; r_ = (x1 + 3) + (lh['x'] + xs.max() - 5 - (x1 + 3)) * u
            t = min(1.0, max(0.0, (y - top) / 22.0)); t = t * t * (3 - 2 * t)                   # 上の縁は袖の色のまま → 下へ行くほど布の色
            for x in range(int(round(l_)), int(round(r_)) + 1):
                fy, fx = y - lf['y'], x - lf['x']
                fc = fore[fy, fx, :3] if 0 <= fy < fore.shape[0] and 0 <= fx < fore.shape[1] and fore[fy, fx, 3] > 200 else None
                k = min(x - l_, r_ - x)
                col = base if k >= 2.5 else edge + (base - edge) * max(0, (k - 1) / 1.5)
                if fc is not None and y <= y0: col = fc * (1 - t) + col * t
                out[y - top, x - X0, :3] = col; out[y - top, x - X0, 3] = 255 if k >= 0.5 else 128
        f = f'layers/hand_{hand}cuff_{sd}.png'; Image.fromarray(out.clip(0, 255).astype(np.uint8)).save(D / f)
        ent = {'name': cn, 'file': f, 'x': int(X0), 'y': int(top), 'w': int(out.shape[1]), 'h': int(out.shape[0]), 'visible': True, 'opacity': 1.0}
        if cn in L: L[cn].update(ent)
        else: mj['layers'].append(ent); L[cn] = ent                # 並びの最後に足す
        base_cfg = {k: v for k, v in rig['layers'][f'arm_fore-{sd}'].items() if k != 'arm'}      # 前腕の袖と同じ乗り方(体の格子など)
        rig['layers'][cn] = {**base_cfg, 'arm': {'side': sd, 'seg': 'sleeve', 'hand': hand, 'over': True}}
        rig['layers'][hn].setdefault('arm', {})['over'] = True
        print(cn, f"作った: 場所 x {ent['x']} y {ent['y']} 大きさ {ent['w']}×{ent['h']}(袖口 y {y0}〜{y1})")
    (D / 'model.json').write_text(json.dumps(mj, ensure_ascii=False, indent=1))
    (D / 'rig.json').write_text(json.dumps(rig, ensure_ascii=False, indent=1) + '\n')


def check():
    rig, mj = load(); L = {l['name']: l for l in mj['layers']}; bad = 0
    for n, cfg in rig['layers'].items():
        a = cfg.get('arm') or {}
        if n not in L: continue
        # 手首の袖口の帯(hand 'wcuff'。3D の手と一緒に手首で回る袖口。source/hands3d/make_wristcuff.py)は手の絵ではないので見ない(袖口を覆う物ではなく、袖口そのもの)
        if (a.get('hand') == 'sleeve' or a.get('over')) and a.get('seg') == 'hand' and a.get('hand') != 'wcuff':
            c, box = coverage(L, rig, a['side'], a['hand']); ok = c >= 0.97 and a.get('over')
            bad += not ok
            print(('   ' if ok else '外れ ') + f"袖口が 2 つ見えないか {n}: 前腕の袖口(y {box[0]}〜{box[1]})を手の絵が覆う割合 {c:.2f}・袖の上に描く = {bool(a.get('over'))}")
    print(f'袖先の手: 外れ {bad} 個(合格 = 覆う割合 0.97 以上 + 袖の上に描く)')
    return 1 if bad else 0


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('cmd', choices=['build', 'check']); ap.add_argument('--hand', default='sleeve'); a = ap.parse_args()
    sys.exit(build(a.hand) if a.cmd == 'build' else check())
