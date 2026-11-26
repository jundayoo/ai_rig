"""手のおさまりの点検。顔の前へ手を出す仕草の全コマで、手が袖口と行き先に合っているかを数字で見る。
じゅんの指摘(2026-11-24〜25。F39・F66)を物差しにした物: 「あくびでめっちゃ口から手がはずれてる」「完全に離れちゃってる」「まず袖に入ってないし」「検出甘すぎんか?」

測る物(腕を上げている間 = 肩 + 肘 が 25 度より大きいコマ):
  a. 手首の折れ: 手の向きと前腕の向きの差(度)。大きいと、手が袖口から外れて見える               合格 25 度まで
  b. 袖口のどこから出るか: 手首の中心が、袖口の幅の中のどこにあるか(0 = 端・0.5 = 真ん中・1 = 反対の端)  合格 0.25〜0.75
  c. 手首の太さ: 手の絵の手首の幅 ÷ 下ろした手(元の絵)の手首の幅(絵そのものの比)                合格 0.75 以上
  d. 行き先とのずれ: 追尾(track)のある仕草で、着いている間の「手のひら − 口・目」を、顔の向き 5 通りで測り、
     正面の時との差(px)を見る。口を隠す仕草は、正面での横のずれそのものも見る                    合格 差 40px・横 35px まで

使い方(R = uv run -q --with websockets --with pillow --with numpy python。キャラは AI_RIG_MODEL):
  AI_RIG_MODEL=<キャラ> R tools/kf_handfit.py [--rev 版] [--all]     # 外れがあれば終了コード 1。--all = 外れていない行も出す
"""
import sys, os, json, argparse
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import kf_cdp
from kf_cdp import Page

KEY = 'hfit'
LIM = {'bend': 25, 'slot': [0.25, 0.75], 'thick': 0.75, 'drift': 40, 'dx': 35}
DIRS = [[0, 0], [-25, 0], [25, 0], [0, -20], [0, 20]]

JS = """(async()=>{const p=window.__kfq.%(key)s,m=await import('/runtime/arms.js'),G=%(geo)s,ACTS=%(acts)s,DIRS=%(dirs)s;
const h=p.rig.auto.human||{},A=h.acts||{};
p.rig.auto.human={...h,on:true,pose:{...(h.pose||{}),hold:[1e9,1e9]},gaze:{...(h.gaze||{}),camHold:[1e9,1e9]},acts:{...A,every:[1e9,1e9],yawn:{...(A.yawn||{}),rub:0}}};
const dp=(x,y,cfg,S)=>p._deformPoint(x,y,cfg,S,[0,0]).slice(),out=[];
for(const [act,pose] of ACTS){const PZ=p.rig.armFx.poses[pose||act]||{};
 for(const sd of ['r','l'])for(let di=0;di<(PZ.track?DIRS.length:1);di++){const hd=DIRS[di];
  p._hum=null;p.auto=true;p.releaseAll();if(di){p.manual.angleX=hd[0];p.manual.angleY=hd[1]}
  for(let i=0;i<45;i++)p.update(1/30);p.playAct(act,sd,pose||undefined);
  const P=sd==='r'?'armR_':'armL_',J=p.rig.arms[sd],g=G[sd],F=p.byName['arm_fore-'+sd];
  let bend=[0,0],lo=[9,0],hi=[-9,0],land=null,up=0;
  for(let i=1;i<=170;i++){p.update(1/30);const V=p.values;if(Math.abs(V[P+'shoulder'])+Math.abs(V[P+'elbow'])<25)continue;up++;
   if(di===0||(i>=70&&i<=90))p.render();else continue;      // レイヤーの濃さ(どの手の絵が出ているか)は render が決める
   const S=p._frameState(),H=p.layers.find(l=>l.cfg.arm&&l.cfg.arm.seg==='hand'&&l.cfg.arm.side===sd&&l.alpha>0.5);if(!H||!F)continue;
   const hg=g.hands[H.cfg.arm.hand];if(!hg)continue;
   const a=dp(g.cuff[0][0],g.cuff[0][1],F.cfg,S),b=dp(g.cuff[1][0],g.cuff[1][1],F.cfg,S),c0=dp(g.axis[0][0],g.axis[0][1],F.cfg,S),c1=dp(g.axis[1][0],g.axis[1][1],F.cfg,S);
   const w0=dp(hg.w0[0],hg.w0[1],H.cfg,S),w1=dp(hg.w1[0],hg.w1[1],H.cfg,S);
   if(di===0){let d=(Math.atan2(w1[1]-w0[1],w1[0]-w0[0])-Math.atan2(c1[1]-c0[1],c1[0]-c0[0]))*180/Math.PI;d=((d+540)%%360)-180;d-=hg.tilt;if(Math.abs(d)>Math.abs(bend[0]))bend=[+d.toFixed(1),i];
    const ab=[b[0]-a[0],b[1]-a[1]],t=((w0[0]-a[0])*ab[0]+(w0[1]-a[1])*ab[1])/(ab[0]*ab[0]+ab[1]*ab[1]);if(t<lo[0])lo=[+t.toFixed(2),i];if(t>hi[0])hi=[+t.toFixed(2),i]}
   if(PZ.track&&i>=70&&i<=90){const fl=Math.hypot(J.wrist[0]-J.elbow[0],J.wrist[1]-J.elbow[1]),pm=dp(J.wrist[0]+(J.wrist[0]-J.elbow[0])/fl*75,J.wrist[1]+(J.wrist[1]-J.elbow[1])/fl*75,H.cfg,S);
    const r=p.rig,tp=PZ.track==='eye'?r.irisFx.centers[sd==='r'?0:1]:[r.mouthParts.cx,r.mouthParts.hinge],tg=dp(tp[0],tp[1],p.byName[PZ.track==='eye'?'eyelash':'mouth_close'].cfg,S);
    land=land||[0,0,0];land[0]+=pm[0]-tg[0];land[1]+=pm[1]-tg[1];land[2]++}}
  out.push({act:act+(pose?'/'+pose:''),sd,di,track:PZ.track||null,up,bend,lo,hi,land:land?[+(land[0]/land[2]).toFixed(1),+(land[1]/land[2]).toFixed(1)]:null})}}
p.releaseAll();return JSON.stringify(out)})()"""


def geometry(root, model, rig, mj):
    """絵から測る: 袖口の両端・前腕の袖の中心線・手の絵ごとの手首(中心・向き・幅)"""
    from PIL import Image
    import numpy as np, math
    L = {l['name']: l for l in mj['layers']}

    def rows(name):
        l = L[name]; a = np.asarray(Image.open(root / model / l['file']).convert('RGBA'))[..., 3] > 60; out = []
        for y in range(a.shape[0]):
            xs = np.nonzero(a[y])[0]
            if len(xs): out.append((l['y'] + y, l['x'] + int(xs.min()), l['x'] + int(xs.max())))
        return out
    G = {}; thick = []
    for sd in 'rl':
        if f'arm_fore-{sd}' not in L: continue
        J = rig['arms'][sd]; wy = J['wrist'][1]; F = rows(f'arm_fore-{sd}')
        near = lambda y: min(F, key=lambda r: abs(r[0] - y))
        c = near(wy); up = near(wy - 60); cw = c[2] - c[1]
        g = {'cuff': [[c[1], c[0]], [c[2], c[0]]], 'axis': [[(up[1] + up[2]) / 2, up[0]], [(c[1] + c[2]) / 2, c[0]]], 'hands': {}}
        ax = math.degrees(math.atan2(g['axis'][1][1] - g['axis'][0][1], g['axis'][1][0] - g['axis'][0][0]))
        RR = rows(f'hand_rest-{sd}'); rest_w = round(sum(b_ - a_ for _, a_, b_ in RR[8:24]) / 16)      # 下ろした手(元の絵)の手首の幅 = 物差し
        for n, cfg in rig['layers'].items():
            a = cfg.get('arm') or {}
            if a.get('seg') != 'hand' or a.get('side') != sd or n not in L or a.get('hand') in ('rest', 'open', 'peace', 'sleeve'): continue
            R = rows(n)
            if len(R) < 45: continue
            top, mid = R[:8], R[28:40]
            w0 = [sum((a_ + b_) / 2 for _, a_, b_ in top) / len(top), sum(y for y, _, _ in top) / len(top)]
            w1 = [sum((a_ + b_) / 2 for _, a_, b_ in mid) / len(mid), sum(y for y, _, _ in mid) / len(mid)]
            tilt = math.degrees(math.atan2(w1[1] - w0[1], w1[0] - w0[0])) - ax
            ww = sum(b_ - a_ for _, a_, b_ in R[8:24]) / 16      # 絵の上端 8px は縁のぼけで細く出るので、その下の 16px で測る
            g['hands'][a['hand']] = {'w0': w0, 'w1': w1, 'tilt': round(tilt, 1)}
            thick.append((sd, a['hand'], round(ww), rest_w, round(ww / rest_w, 2)))
        G[sd] = g
    return G, thick


async def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--rev'); ap.add_argument('--all', action='store_true'); a = ap.parse_args()
    root, M = kf_cdp.ROOT, kf_cdp.MODEL
    rd = (lambda f: json.loads(kf_cdp.git_show(a.rev, M + f))) if a.rev else (lambda f: json.loads((root / M / f).read_text()))
    rig, mj = rd('rig.json'), rd('model.json')
    P = (rig.get('armFx') or {}).get('poses') or {}
    rubs = [k for k in P if k.startswith('rub') and k != 'rub']
    acts = [[k, None] for k in ('yawn', 'think', 'shy', 'gasp', 'cheek', 'pray', 'clap') if k in P] + ([['rubEye', k] for k in rubs] or ([['rubEye', None]] if 'rub' in P else []))
    HA = ((rig.get('auto') or {}).get('human') or {}).get('acts') or {}
    if all((HA.get(k) or {}).get('hand') == 0 for k in ('yawn', 'think', 'shy', 'gasp', 'rubEye')):
        print("手のおさまり: このキャラは手の仕草を切ってある(acts.*.hand = 0)ので見ない。外れ 0 個"); return 0
    G, thick = geometry(root, M, rig, mj)      # 絵は今のファイルから測る(--rev でも。手の絵は版で変わらない前提)
    async with Page() as pg:
        await pg.puppet(KEY, a.rev, seed=7)
        await pg.pose(KEY, {})
        if not a.rev:      # rubEye の古い型は pose 名が rub
            pass
        rows = json.loads(await pg.ev(JS % {'key': KEY, 'geo': json.dumps(G), 'acts': json.dumps([[x, y if y else ('rub' if x == 'rubEye' else None)] if x == 'rubEye' and not y else [x, y] for x, y in acts]), 'dirs': json.dumps(DIRS)}))
    bad = 0

    def say(ok, text):
        nonlocal bad
        if not ok: bad += 1
        if a.all or not ok: print(('   ' if ok else '外れ ') + text)
    for sd, hand, ww, cw, r in thick:
        say(r >= LIM['thick'], f"c 手首の太さ {sd} {hand}: 手首 {ww}px ÷ 下ろした手の手首 {cw}px = {r}")
    front = {}
    for r in rows:
        k = f"{r['act']} {r['sd']}"
        if r['di'] == 0:
            if r['up']:
                # 姿ごとの上限(armFx.poses.<名前>.wristMax 度): 両手を合わせる姿は、前腕が斜めに入って手は立つ = 手首を深く折るのが正しい形。その姿だけ、書いた値まで
                bm = (P.get(r['act'].split('/')[-1]) or {}).get('wristMax', LIM['bend'])
                say(abs(r['bend'][0]) <= bm, f"a 手首の折れ {k}: {r['bend'][0]} 度({r['bend'][1]} コマ目)" + (f"(この姿の上限 {bm} 度)" if bm != LIM['bend'] else ""))
                if r['lo'][0] < 9: say(r['lo'][0] >= LIM['slot'][0] and r['hi'][0] <= LIM['slot'][1], f"b 袖口のどこから {k}: {r['lo'][0]}({r['lo'][1]} コマ目)〜 {r['hi'][0]}({r['hi'][1]} コマ目)")
            front[k] = r['land']
            if r['land'] and r['track'] == 'mouth': say(abs(r['land'][0]) <= LIM['dx'], f"d 口との横のずれ(正面){k}: {r['land'][0]}px")
        elif r['land'] and front.get(k):
            d = ((r['land'][0] - front[k][0]) ** 2 + (r['land'][1] - front[k][1]) ** 2) ** 0.5
            say(d <= LIM['drift'], f"d 行き先のずれ {k} 顔の向き {DIRS[r['di']]}: 正面との差 {d:.0f}px")
    print(f"手のおさまり: 外れ {bad} 個(合格の線: 手首の折れ {LIM['bend']} 度・袖口 {LIM['slot'][0]}〜{LIM['slot'][1]}・手首の太さ {LIM['thick']}・行き先 {LIM['drift']}px・口との横 {LIM['dx']}px)")
    return 1 if bad else 0

if __name__ == '__main__':
    sys.exit(kf_cdp.run(main()))
