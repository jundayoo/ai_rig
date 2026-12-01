"""手の仕草の左右の比べ(長い髪の束 = ひも × 手 r / l)。kf_hairhit.py が「当たりの円」を見るのに対し、こちらは「房の絵が腕の下に入って見えるか」を見る。
じゅん「あいが左手であくびを隠すときは房が貫通しないけど、右手だと房が腕で持ち上がってから腕を貫通して通常の場所に戻るんだよね」(2026-12-01・F70)で作った。
画面に出さないパペット(キー hairhit。kf_hairhit.py と同じ止め方 = ふだんの仕草のくじ引き・あくびの後の目こすりを止める)で仕草を 1 回出し、1/30 秒ごとに測る。モデルの設定は書き換えない。

使い方(R = uv run -q --with websockets --with pillow --with numpy python):
  R tools/kf_ropeside.py --model ai6                          # あくび × 右手・左手(正面)。1 行 = 1 通りの要約
  R tools/kf_ropeside.py --model ai6 --act think --looks 正面,右,左,上,下 [--rev 版]
  R tools/kf_ropeside.py --model ai6 --sides both --arm l     # 両手の時に、どちらの腕で数えるか
  R tools/kf_ropeside.py --model ai6 --trace                  # コマごとの表(房が動いているコマだけ)
  R tools/kf_ropeside.py --model ai6 --zs -1,1                # あくびで体を傾ける向き(くじ)を決めて流す
  R tools/kf_ropeside.py --model ai6 --js "p.rig.rope.ropes[0].give=[200,300]"   # パペットの中だけ設定を変えて試す(作った後に ひもを作り直す)

要約の欄(ひもごと。数えるのは、その仕草で動かした側の腕):
  shift       = 房の節が、今までの揺れの場所から押されて動いた量の最大 px(持ち上がった量)
  ov          = 房の真ん中の線が、腕の円(手・前腕。髪の太さを足さない素の半径)に入った深さの最大 px。手と前腕は房の手前に描くので、これが大きい = 房が腕の下を通って見える
  under_front = 腕を房の手前に描いている間(armR_front / armL_front ≥ 1)に、房の真ん中の線が腕の円に入っていたコマ数(= 貫通して見えるコマ)
  grip_min    = 円の効きのいちばん小さい値(0 = 押し切れずに髪を放した円がある。放された髪は ばねで戻る)
  free_under  = ひもの物理が無かったら、腕を手前に描いている間に房の線が腕の円に入っていたコマ数
--trace の欄: 秒・右と左の肩+肘・front・肘 E と手首 W の場所・ひもごとに sh(ずれの最大 @ 節の番号・(dx, dy))・ov・ovF(物理なしの ov)・in(腕の円に入っている節の数)・g(円ごとの効き。並びは cols)・tip(先の場所)
"""
import sys, os, json, asyncio, argparse
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import kf_cdp
from kf_cdp import Page
import kf_hairhit as H

KEY = 'hairhit'

JS = r"""(()=>{const p=window.__kfq.%(key)s,dt=1/30;p._hum=null;p.auto=true;p.releaseAll();%(look)s
for(let i=0;i<60;i++)p.update(dt);
const HU=p._hum,ZS=%(zs)s;if(ZS!==null){const sa=HU._startAct;HU._startAct=function(t,f){const o=this.rand;let n=0;this.rand=()=>{n++;return n===2?(ZS<0?0.1:0.9):o()};try{return sa.call(this,t,f)}finally{this.rand=o;HU._startAct=sa}}}
p.playAct(%(act)s,%(side)s);let zsGot=null;
const Q=p._ropes,cols=Q.cols,t2=[0,0],rows=[];
const JA=p.rig.arms,sd=%(arm)s||(%(side)s==='l'?'l':'r'),P=sd==='r'?'armR_':'armL_';
const FL=p.layers.find(l=>l.name==='arm_fore-'+sd),sideCols=[];for(let c=0;c<cols.length;c++)if(cols[c].P===P)sideCols.push(c);
let up=false;
for(let i=0;i<%(n)d;i++){p.update(dt);const S=p._frameState(),V=p.values;
 const C=new Float64Array(cols.length*4);p._ropeCircles(S,C);
 p._deformPoint(JA[sd].elbow[0],JA[sd].elbow[1],FL.cfg,S,t2);const E=[t2[0],t2[1]];
 p._deformPoint(JA[sd].wrist[0],JA[sd].wrist[1],FL.cfg,S,t2);const Wr=[t2[0],t2[1]];
 const a=Math.abs(V.armR_shoulder||0)+Math.abs(V.armR_elbow||0),b=Math.abs(V.armL_shoulder||0)+Math.abs(V.armL_elbow||0);
 const row={t:(i+1)*dt,ar:a,al:b,front:V[P+'front']||0,E,W:Wr,ropes:{}};
 for(const e of Q.list){const rp=e.s.rope,R=rp.R,M=R.M,F=new Float64Array(2*M+2);p._ropeFree(e,S,F);
  let sh=0,si=0;for(let k=1;k<=M;k++){const s=Math.hypot(R.dx[k],R.dy[k]);if(s>sh){sh=s;si=k}}
  let ov=0,nin=0,ovF=0;
  for(let k=1;k<=M;k++){const x=F[2*k]+R.dx[k],y=F[2*k+1]+R.dy[k];let inn=false;
   for(const c of sideCols){const d=C[4*c+2]-Math.hypot(x-C[4*c],y-C[4*c+1]);if(d>ov)ov=d;if(d>0)inn=true;
    const d2=C[4*c+2]-Math.hypot(F[2*k]-C[4*c],F[2*k+1]-C[4*c+1]);if(d2>ovF)ovF=d2}
   if(inn)nin++}
  row.ropes[e.name]={sh:+sh.toFixed(1),si,dx:+R.dx[si].toFixed(1),dy:+R.dy[si].toFixed(1),ov:+ov.toFixed(1),ovF:+ovF.toFixed(1),nin,grip:R.grip?Array.from(R.grip).map(g=>+g.toFixed(2)):null,live:R.live,
   tip:[+(F[2*M]+R.dx[M]).toFixed(0),+(F[2*M+1]+R.dy[M]).toFixed(0)]};
 }
 if(zsGot===null&&HU.actKeys){const k=HU.actKeys.find(q=>q[1].bz);if(k)zsGot=Math.sign(k[1].bz)}
 rows.push(row);if(a+b>25)up=true;if(up&&a+b<1&&i>60&&!Q.list.some(e=>e.s.rope.R.live))break}
return JSON.stringify({zs:zsGot,rows,cols:cols.map(c=>c.P+(c.cfg.arm?c.cfg.arm.seg:'')+':'+c.r)})})()"""


async def run(pg, a, side, look, zs):
    lk = f"p.lookAt({look[0]},{look[1]});" if look else "p.lookAt(null);"
    await pg.pose(KEY, {})
    return json.loads(await pg.ev(JS % dict(key=KEY, look=lk, act=json.dumps(a.act), side=json.dumps(side), zs=json.dumps(zs), arm=json.dumps(a.arm), n=int(a.sec * 30))))


def summarize(r, trace):
    rows, out = r['rows'], {}
    for name in rows[0]['ropes']:
        R = [x['ropes'][name] for x in rows]
        out[name] = dict(shift=max(v['sh'] for v in R), ov=max(v['ov'] for v in R),
                         under_front=sum(1 for x, v in zip(rows, R) if x['front'] >= 1 and v['nin'] > 0),
                         grip_min=min((min(v['grip']) if v['grip'] else 1) for v in R),
                         free_under=sum(1 for x, v in zip(rows, R) if x['front'] >= 1 and v['ovF'] > 0))
    if trace:
        print('cols', r['cols'])
        for x in rows:
            if any(v['live'] or v['ovF'] > 0 for v in x['ropes'].values()):
                s = ' | '.join(f"{n}: sh {v['sh']:5.1f}@{v['si']:2d} ({v['dx']:6.1f},{v['dy']:6.1f}) ov {v['ov']:5.1f} ovF {v['ovF']:5.1f} in {v['nin']:2d} g {v['grip']} tip {v['tip']}" for n, v in x['ropes'].items())
                print(f"{x['t']:5.2f} R{x['ar']:4.0f} L{x['al']:4.0f} f{x['front']:.2f} E({x['E'][0]:.0f},{x['E'][1]:.0f}) W({x['W'][0]:.0f},{x['W'][1]:.0f}) | {s}")
    return out


async def main(a):
    kf_cdp.MODEL = f'models/{a.model}/'
    res = {}
    async with Page() as pg:
        await pg.puppet(KEY, a.rev, seed=a.seed)
        got = await pg.ev(H.SETUP)
        if got in ('none', 'off'):
            sys.exit(f'{a.model}(版 {a.rev or "作業ツリー"})に、ひもの物理が無い')
        if a.js:
            await pg.ev("(()=>{const p=window.__kfq.%s;" % KEY + a.js + ";p._ropes=p._buildRopes();return 1})()")
        print(f'{a.model}(版 {a.rev or "作業ツリー"}・種 {a.seed})・仕草 {a.act}' + (f'・js: {a.js}' if a.js else ''))
        for side in a.sides.split(','):
            for lk in a.looks.split(','):
                for zs in [None if z == 'x' else int(z) for z in a.zs.split(',')]:
                    r = await run(pg, a, side, H.LOOKS[lk], zs)
                    key = f'{side}:{lk}' + (f':zs{r["zs"]}' if zs is not None else '')
                    if a.trace:
                        print(f'== {key}')
                    res[key] = summarize(r, a.trace)
                    print(key, json.dumps(res[key], ensure_ascii=False), flush=True)
    if a.json:
        json.dump(res, open(a.json, 'w'), ensure_ascii=False, indent=1)


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--model', default='ai6')
    ap.add_argument('--rev', help='その版のパペットで(省くと作業ツリー)')
    ap.add_argument('--act', default='yawn')
    ap.add_argument('--sides', default='r,l')
    ap.add_argument('--looks', default='正面')
    ap.add_argument('--arm', help='数える腕 r / l(省くと、動かした側。both は r)')
    ap.add_argument('--zs', default='x', help='あくびで体を傾ける向き(-1 / 1 の並び。x = くじのまま)')
    ap.add_argument('--seed', type=int, default=11)
    ap.add_argument('--sec', type=float, default=14)
    ap.add_argument('--js', help='パペットを作った後に流す JS(p がパペット)。ひもは作り直す')
    ap.add_argument('--trace', action='store_true')
    ap.add_argument('--json')
    asyncio.run(main(ap.parse_args()))
