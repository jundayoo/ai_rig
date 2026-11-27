"""ひもの物理の点検(じゅん「髪と手は絶対に貫通させないように」→ 決まり: 「髪が手に運ばれない」が上。横切る手は髪の手前を通る):
仕草で上げた手と、長い髪の束(ひも)の当たりを、仕草 × 手 × 顔の向きで流して表にする道具。
画面に出さないパペット(キー hairhit)で、顔を向けてから仕草を 1 回出し(p.playAct(名前, 手))、1/30 秒刻みで手が下りて髪が落ち着くまで進め、毎コマ p.ropeHit() を読む。
見えている画面(じゅんが見ている方)には触らない。モデルの設定も書き換えない(パペットの中だけ、ふだんの仕草のくじ引きを止める)。

使い方(R = uv run -q --with websockets --with pillow --with numpy python):
  R tools/kf_hairhit.py --model ai6                       # 仕草 5 つ × 手 3 通り × 顔の向き 5 つ(1 キャラ 10 秒ほど)。外れがあれば終了コード 1
  R tools/kf_hairhit.py --model ai6 --seeds 11,3,7        # 種(揺れと仕草の長さの くじ引き)を変えて続けて流す(手の通り道の時刻が少し変わる)
  R tools/kf_hairhit.py --model ai6 --acts yawn,rubEye --sides r --looks 正面,右
  R tools/kf_hairhit.py --model ai6 --trace yawn:r:正面   # その 1 つをコマごとに出す
  R tools/kf_hairhit.py --model ai6 --selftest            # わざと ひもの物理を止めて、この道具が外れを出すか(出なければ終了コード 1。測り方を変えたら必ず流す)
  R tools/kf_hairhit.py --model ai6 --rev <版>            # その版で(p.ropeHit がある版だけ)
  R tools/kf_hairhit.py --model ai6 --no-art              # 絵の重なりを測らない(節だけ。速い)

表の読み方(マスごとに 3 つの数字 px + かっこ):
  めり込み = 当たりが効いている手の円に、髪の節がいちばん深く入った量(根元の近くは rig.json の rope の rootFreeY で弱めた半径で数える)。--tol(既定 1px)を超えたら外れ
  素の     = ひもの物理が無かったら(髪が今までの揺れのままなら)入っていた量。0 = その仕草では、手がそもそも髪の節に届いていない
  ずれ     = 髪の節が、今までの揺れの場所から押されて動いた量のいちばん大きい値。--drag(既定 = rope の give の上限 + 10px)を超えたら「引っかかり」(髪が手に運ばれた)= 外れ
  (手前 N)= 当たりを外した手の円(髪を運びそうになった手・速すぎる手。rope の give・pushMax)が、髪の手前を通った。N = その間に円(全部の半径)が髪の節に重なった量。めり込みには数えない
  (上げ始め N)= 腕を上げ始めて、当たりが効き切る前(rope の colliders の up)に、手の円(全部の半径)が髪の節に重なった量。決まりの上で当てない間の分。知らせ
  絵 N    = 当たりが全部効いている円(手・前腕)の中に入った「房の絵の不透明な所」の、いちばん深い量 px(じゅん「同じにしないと腕に付いたときに腕を貫通して見えるんよね」F70)。
           節は真ん中の線の上の点なので、ひもの太さが絵の幅より細い・真ん中の線が絵からずれていると、節は円の外でも絵の端が円の中に残る。それを絵で数える: 房の絵(そのひもで揺れるレイヤー。
           アルファ 128 以上・--art-step px おきの点)を、レイヤーと同じ計算(変形 + 揺れ + ひものずれ)で動かし、円(手・前腕の円そのもの。ひもの太さは足さない)の中に入った点の「縁からの深さ」の最大。
           数える円 = 腕が上がり切って(up の効き 1)・ひもを放していない(効き grip 1)円。数える絵 = 根元の弱めが無い高さ(rootFreeY の下の端より下)の点。--art-tol(既定 3px)を超えたら外れ。
           表の下に、その面積(px²・コマごとの最大)と、「見えている全部の重なり」(当たりを外した手・上げ始めと下ろし終わり・根元の当たらない所も入れた、全部の円と絵の重なり。
           決まりの上で当てない分が入る = 知らせ。ひもの太さを変えても、ここはほとんど変わらない)も出す
ほかの外れ: 1 コマ(1/30 秒)に髪の節が --jump(既定 40px)より大きく動いた(当たりが外れる時・戻る時に跳んだ)・「手が上がらない」(その仕草で腕が上がらなかった = 測れていない。うその合格にしない)。
顔の向きは p.lookAt(右・上が +): 正面 = 離す / 右 1,0 / 左 −1,0 / 上 0,1 / 下 0,−1。向け終わるまで 2 秒待ってから仕草を出す。
"""
import sys, os, json, asyncio, argparse
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import kf_cdp, kf_model
from kf_cdp import Page

KEY = 'hairhit'

# 絵の重なり(p.artHit())を、パペットに足す JS。%s = { ひもの名前: [x, y, x, y, …](房の絵の不透明な点。元の位置) }・点の間隔 px
# 返す値 = { art: 全部効いている円(腕を上げた量 1・ひもごとの効き 1)に、根元の弱めが無い高さの絵が入った深さの最大 px, artA: その面積 px², all: 全部の円(効きを見ない・全部の半径)に入った絵の深さの最大, allA: その面積 }
# p.ropeHit() を先に呼んでおく(節ごとの根元の弱め R.w が、今の姿の値になる)
ART = ("(()=>{const p=window.__kfq.%s,PT=%s,g=%s;for(const k in PT)PT[k]=Float32Array.from(PT[k]);"
       "p.artHit=function(){const o={art:0,artA:0,all:0,allA:0},Q=this._ropes;if(!Q)return o;const S=this._frameState(),C=new Float64Array(Q.cols.length*4);if(!this._ropeCircles(S,C))return o;"
       "const t=[0,0];let nA=0,nB=0;"
       "for(const e of Q.list){const P=PT[e.name];if(!P)continue;const rp=e.s.rope,R=rp.R,M=R.M,c=e.L.cfg,sp=e.s,sc=sp.cfg,live=R.live&&!this._ropeStale(sp),G=R.grip&&R.grip.length===C.length>>2?R.grip:null;"
       "const F=new Float64Array(rp.F0.length);this._ropeFree(e,S,F);const sx=new Float64Array(M+1),sy=new Float64Array(M+1);"
       "for(let i=0;i<=M;i++){sx[i]=F[2*i]+(live?R.dx[i]:0)-rp.px[i];sy[i]=F[2*i+1]+(live?R.dy[i]:0)-rp.py[i]}"
       "const fl=this.rig.fluff&&this.rig.fluff[e.L.name]&&this._fluff;"
       "for(let k=0;k<P.length;k+=2){const x=P[k],y=P[k+1],f=Math.min(1,Math.max(0,(y-sc.rootY)/(sc.tipY-sc.rootY)))*M,j=Math.min(M-1,Math.floor(f)),u=f-j;"
       "const ax=x+sx[j]+(sx[j+1]-sx[j])*u,ay=y+sy[j]+(sy[j+1]-sy[j])*u;let near=false;"
       "for(let q=0;q<C.length;q+=4){if(C[q+3]<=0)continue;const m=C[q+2]+30,dx=ax-C[q],dy=ay-C[q+1];if(dx*dx+dy*dy<m*m){near=true;break}}if(!near)continue;"
       "this._deformPoint(x,y,c,S,t);let X=t[0]+this._swing(sp,y),Y=t[1];if(live){const d=this._ropeAt(rp,sc,y);X+=d[0];Y+=d[1]}"
       "if(fl){const d=this._fluffAt(e.L.name,x,y,this._fo||(this._fo=[0,0]));X+=d[0];Y+=d[1]}"
       "const w=R.w[j]+(R.w[j+1]-R.w[j])*u;let a=0,b=0;"
       "for(let q=0;q<C.length;q+=4){if(C[q+3]<=0)continue;const d=Math.hypot(X-C[q],Y-C[q+1]),full=C[q+2]-d;if(full>b)b=full;if(w>=0.999&&C[q+3]>=0.999&&(G?G[q>>2]:1)>=0.999&&full>a){a=full;if(a>o.art)o.at=[e.name,q>>2,x,y,Math.round(f*10)/10,Math.round(C[q+2])]}}"
       "if(a>0){nA++;if(a>o.art)o.art=a}if(b>0){nB++;if(b>o.all)o.all=b}}}"
       "o.artA=nA*g*g;o.allA=nB*g*g;return o};return Object.keys(PT).length})()")


def art_points(model, rev, step):
    """ひもごとの、房の絵の不透明な点 [x, y, …](元の位置・step px おき)"""
    import numpy as np
    import kf_ropefit
    rig, md = kf_ropefit.load(model, rev)
    out = {}
    for gi, name, L, A in kf_ropefit.rope_layers(model, rig, md):
        ys, xs = np.nonzero(A[::step, ::step] >= 128)
        out[name] = np.stack([xs * step + L["x"] + step / 2, ys * step + L["y"] + step / 2], 1).round(1).ravel().tolist()
    return out
ACTS = ['yawn', 'think', 'shy', 'gasp', 'rubEye']
SIDES = ['r', 'l', 'both']
LOOKS = {'正面': None, '右': [1, 0], '左': [-1, 0], '上': [0, 1], '下': [0, -1]}

# パペットを作った直後に 1 回: ふだんの仕草のくじ引き・姿勢の入れ替え・よそ見を止める(合図で出した仕草だけが動く)。あくびの後の「目をこする」も止める(どちらの手かが、くじ引きになる)。
# 返す値 = { names: ひもの名前, give: ひもを押せる量の上限 px(無ければ null) }
SETUP = ("(()=>{const p=window.__kfq.%s;if(typeof p.ropeHit!=='function')return 'none';if(!p._ropes)return 'off';const h=p.rig.auto.human||{},A=h.acts||{};"
         "p.rig.auto.human={...h,on:true,pose:{...(h.pose||{}),hold:[1e9,1e9]},gaze:{...(h.gaze||{}),camHold:[1e9,1e9]},acts:{...A,every:[1e9,1e9],yawn:{...(A.yawn||{}),rub:0}}};"
         "let give=null;for(const e of p._ropes.list){const g=e.s.rope.opt.give;if(g&&g[1]>0)give=Math.max(give||0,g[1])}"
         "return JSON.stringify({names:p._ropes.list.map(e=>e.name).join(','),give})})()") % KEY


def run_js(act, side, look, fps, sec):
    """1 つ流す JS。返す値 = { up: 腕が上がったか, rows: [[秒, 右の肩+肘, 左の肩+肘, めり込み, 素の, ずれ, 上げ始めの重なり, 手前を通った重なり, 1 コマの動き, 効きの最小, 絵の深さ, 絵の面積, 全部の円と絵の深さ, その面積], …] }"""
    lk = f"p.lookAt({look[0]},{look[1]});" if look else "p.lookAt(null);"
    return ("(()=>{const p=window.__kfq.%s,dt=1/%d;p._hum=null;p.auto=true;p.releaseAll();%s"
            "for(let i=0;i<%d;i++)p.update(dt);p.playAct(%s,%s);"
            "const rows=[];let up=false;for(let i=0;i<%d;i++){p.update(dt);const q=p.ropeHit(),v=p.values,"
            "a=Math.abs(v.armR_shoulder||0)+Math.abs(v.armR_elbow||0),b=Math.abs(v.armL_shoulder||0)+Math.abs(v.armL_elbow||0);"
            "const A=p.artHit?p.artHit():{art:0,artA:0,all:0,allA:0};"
            "rows.push([(i+1)*dt,a,b,q.depth,q.free,q.shift,q.over,q.pass||0,q.jump||0,q.grip==null?1:q.grip,A.art,A.artA,A.all,A.allA,A.at||null]);if(a+b>25)up=true;if(up&&a+b<1&&!q.live.length&&i>%d)break}return {up,rows}})()"
            ) % (KEY, fps, lk, 2 * fps, json.dumps(act), json.dumps(side), int(sec * fps), fps)


async def one(pg, act, side, look, fps, sec):
    await pg.pose(KEY, {})
    r = await pg.ev(run_js(act, side, look, fps, sec))
    rows = r["rows"]
    mx = lambda k: max(x[k] for x in rows)
    return {"up": r["up"], "depth": mx(3), "free": mx(4), "shift": mx(5), "over": mx(6), "pass": mx(7), "jump": mx(8), "grip": min(x[9] for x in rows),
            "art": mx(10), "artA": mx(11), "all": mx(12), "allA": mx(13), "at": max(rows, key=lambda x: x[10])[14], "artT": max(rows, key=lambda x: x[10])[0], "rows": rows}


async def table(pg, a, acts, sides, looks, drag):
    """仕草 × 手 × 向きを全部流して表を出す。返す値 = 外れの数"""
    res, bad, W = {}, [], {k: 0 for k in ('depth', 'free', 'shift', 'over', 'pass', 'jump', 'art', 'artA', 'all', 'allA')}
    print('\n| 仕草 | 手 | ' + ' | '.join(looks) + ' |\n|---|---|' + '---|' * len(looks))
    for act in acts:
        for side in sides:
            cells = []
            for lk in looks:
                r = await one(pg, act, side, LOOKS[lk], a.fps, a.sec)
                res[f'{act}:{side}:{lk}'] = {k: r[k] for k in ('up', 'depth', 'free', 'shift', 'over', 'pass', 'jump', 'grip', 'art', 'artA', 'all', 'allA')}
                if not r["up"]:
                    cells.append('手が上がらない'); bad.append(f'{act} / {side} / {lk}: 手が上がらない(測れていない)')
                    continue
                for k in W:
                    W[k] = max(W[k], r[k])
                n = len(bad)
                if r["depth"] > a.tol:
                    bad.append(f'{act} / {side} / {lk}: めり込み {r["depth"]:.2f}px')
                if r["shift"] > drag:
                    bad.append(f'{act} / {side} / {lk}: 引っかかり(髪が手に運ばれた。ずれ {r["shift"]:.0f}px)')
                if r["jump"] > a.jump:
                    bad.append(f'{act} / {side} / {lk}: 髪が跳んだ(1 コマに {r["jump"]:.0f}px)')
                if a.art and r["art"] > a.art_tol:
                    at = r["at"] or ['?'] * 6
                    bad.append(f'{act} / {side} / {lk}: 絵が円の中に {r["art"]:.1f}px({r["artT"]:.2f} 秒・ひも {at[0]}・節 {at[4]} のあたり(元の絵の x {at[2]:.0f}, y {at[3]:.0f})・円 {at[1]} 番(半径 {at[5]}))')
                cells.append(f'{r["depth"]:.2f} / {r["free"]:.1f} / {r["shift"]:.1f}' + (f' 絵 {r["art"]:.1f}' if a.art else '') + (f'(手前 {r["pass"]:.0f})' if r["pass"] > a.tol else '')
                             + (f'(上げ始め {r["over"]:.0f})' if r["over"] > a.tol else '') + (' ◀' if len(bad) > n else ''))
            print(f'| {act} | {side} | ' + ' | '.join(cells) + ' |', flush=True)
    print('\nマスの数字 = めり込み / 素の(ひもの物理が無かったら)/ ずれ(px)' + ('・絵 N = 全部効いている円の中に入った房の絵の深さ px' if a.art else '') + '。(手前 N)= 当たりを外した手が髪の手前を通った(N = その間の重なり)・(上げ始め N)= 当たりが効き切る前の重なり(知らせ)')
    touched = sum(1 for v in res.values() if v["free"] > 0 or v["shift"] > 0)
    passed = sum(1 for v in res.values() if v["pass"] > a.tol)
    print(f'めり込みの最大 {W["depth"]:.2f}px(合格 {a.tol}px 以下)・ひもの物理が無ければ {W["free"]:.1f}px・ずれの最大 {W["shift"]:.1f}px(引っかかり = {drag:.0f}px 超え)・'
          f'1 コマの動きの最大 {W["jump"]:.1f}px(合格 {a.jump:.0f}px 以下)・手が髪を押したマス {touched} / {len(res)}')
    print(f'手が髪の手前を通ったマス {passed} / {len(res)}(その間の重なりの最大 {W["pass"]:.1f}px)・上げ始めの重なりの最大 {W["over"]:.1f}px')
    if a.art:
        vals = sorted(v["art"] for v in res.values() if v["up"])
        mean = sum(vals) / max(1, len(vals))
        print(f'房の絵が、全部効いている円の中に入った深さ: 最大 {W["art"]:.1f}px(合格 {a.art_tol}px 以下)・マスの平均 {mean:.1f}px・3px を超えたマス {sum(1 for x in vals if x > 3)} / {len(vals)}・面積の最大 {W["artA"]:.0f}px²')
        print(f'見えている全部の重なり(当たりを外した手・上げ始め・根元の当たらない所も入れた、円の全部の半径と絵。知らせ): 深さの最大 {W["all"]:.1f}px・面積の最大 {W["allA"]:.0f}px²')
    if a.json:
        json.dump(res, open(a.json, 'w'), ensure_ascii=False, indent=1)
    print(f'外れ {len(bad)} 個' + (':' if bad else ''))
    for b in bad:
        print('  ' + b)
    return len(bad)


async def main(a):
    kf_cdp.MODEL = f'models/{a.model}/'
    acts = [x for x in a.acts.split(',') if x]
    sides = [x for x in a.sides.split(',') if x]
    looks = [x for x in a.looks.split(',') if x]
    for n in looks:
        if n not in LOOKS:
            sys.exit(f'--looks に無い向き: {n}(使える向き: {" ".join(LOOKS)})')
    bad = 0
    async with Page() as pg:
        for seed in ([int(x) for x in a.seeds.split(',')] if a.seeds else [a.seed]):
            await pg.puppet(KEY, a.rev, seed=seed)
            got = await pg.ev(SETUP)
            if got == 'none':
                sys.exit('この版のパペットには p.ropeHit が無い(ひもの物理を入れる前の版)')
            if got == 'off':
                sys.exit(f'{a.model} の rig.json に rope(ひもの物理)の設定が無い')
            got = json.loads(got)
            if a.art:
                await pg.ev(ART % (KEY, json.dumps(art_points(a.model, a.rev, a.art_step)), a.art_step))
            # 引っかかりの線: 指定が無ければ、ひもを押せる量の上限 + 10px(上限が無い設定なら 150px)
            drag = a.drag if a.drag is not None else (got["give"] + 10 if got["give"] else 150)
            print(f'{a.model}(版 {a.rev or "作業ツリー"}・種 {seed})・ひも: {got["names"]}・{a.fps} コマ/秒・押せる量の上限 {got["give"] or "なし"}px・'
                  f'合格 = めり込み {a.tol}px 以下・ずれ {drag:.0f}px 以下・1 コマの動き {a.jump:.0f}px 以下')
            if a.trace:
                act, side, look = a.trace.split(':')
                r = await one(pg, act, side, LOOKS[look], a.fps, a.sec)
                print(f'{act} / 手 {side} / {look}(腕が上がった: {"はい" if r["up"] else "いいえ"})')
                print('   秒  右の肩+肘 左の肩+肘 | めり込み    素の    ずれ  上げ始め    手前  1 コマの動き  効き | 絵の深さ  面積 全部の深さ  面積')
                for t, ra, la, d, f, s, o, ps, j, g, ad, aa, ld, la2, _at in r["rows"]:
                    if f > 0 or s > 0.05 or d > 0 or o > 0 or ps > 0 or ld > 0:
                        print(f'{t:6.2f} {ra:9.0f} {la:9.0f} | {d:8.2f} {f:7.1f} {s:7.1f} {o:9.1f} {ps:7.1f} {j:12.1f} {g:5.2f} | {ad:7.1f} {aa:6.0f} {ld:9.1f} {la2:6.0f}')
                print(f'最大: めり込み {r["depth"]:.2f}・素の {r["free"]:.1f}・ずれ {r["shift"]:.1f}・手前を通った重なり {r["pass"]:.1f}・1 コマの動き {r["jump"]:.1f}・上げ始めの重なり {r["over"]:.1f}・絵の深さ {r["art"]:.1f}')
                return 0
            if a.selftest:
                # ひもの物理を止める(節は今までの揺れのまま)。手が髪に届く仕草で、めり込みが出るはず
                await pg.ev(f"(()=>{{const p=window.__kfq.{KEY};p._ropeStep=()=>{{}};return 1}})()")
                worst = wart = 0
                for act in acts:
                    for side in sides:
                        r = await one(pg, act, side, None, a.fps, a.sec)
                        worst = max(worst, r["depth"]); wart = max(wart, r["art"])
                ok = worst > a.tol and (not a.art or wart > a.art_tol)
                print(f'わざと ひもの物理を止めた版: めり込みの最大 {worst:.1f}px' + (f'・絵の深さの最大 {wart:.1f}px' if a.art else '') + ' → '
                      + ('外れを出せる(道具は効いている)' if ok else f'節 {a.tol}px・絵 {a.art_tol}px を超えない = この道具では見つけられない'))
                return 0 if ok else 1
            bad += await table(pg, a, acts, sides, looks, drag)
    return 1 if bad else 0


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--model', default=kf_model.NAME)
    ap.add_argument('--rev', help='その版のパペットで(省くと作業ツリー)')
    ap.add_argument('--acts', default=','.join(ACTS))
    ap.add_argument('--sides', default=','.join(SIDES))
    ap.add_argument('--looks', default=','.join(LOOKS))
    ap.add_argument('--fps', type=int, default=30)
    ap.add_argument('--sec', type=float, default=14, help='1 つの仕草を、長くて何秒まで追うか')
    ap.add_argument('--tol', type=float, default=1.0, help='めり込みの合格の上限 px')
    ap.add_argument('--drag', type=float, default=None, help='ずれがこの px を超えたら「引っかかり」(髪が手に運ばれた)= 外れ。省くと rope の give の上限 + 10')
    ap.add_argument('--jump', type=float, default=40, help='1 コマ(1/30 秒)の髪の節の動きの上限 px')
    ap.add_argument('--seed', type=int, default=11)
    ap.add_argument('--seeds', help='種の並び(例 11,3,7)。続けて流す')
    ap.add_argument('--trace', help='仕草:手:向き(例 yawn:r:正面)。その 1 つをコマごとに出す')
    ap.add_argument('--selftest', action='store_true')
    ap.add_argument('--no-art', dest='art', action='store_false', help='絵の重なりを測らない')
    ap.add_argument('--art-tol', type=float, default=3.0, help='全部効いている円の中に入った房の絵の深さの、合格の上限 px')
    ap.add_argument('--art-step', type=int, default=2, help='房の絵の点の間隔 px')
    ap.add_argument('--json', help='結果を書く json(種を並べた時は、最後の種の分)')
    sys.exit(asyncio.run(main(ap.parse_args())))
