"""ひもの物理の点検(じゅん「髪と手は絶対に貫通させないように」): 仕草で上げた手が、長い髪の束(ひも)の節にめり込んでいないかを、仕草 × 手 × 顔の向きで流して表にする道具。
画面に出さないパペット(キー hairhit)で、顔を向けてから仕草を 1 回出し(p.playAct(名前, 手))、1/30 秒刻みで手が下りて髪が落ち着くまで進め、毎コマ p.ropeHit() を読む。
見えている画面(じゅんが見ている方)には触らない。モデルの設定も書き換えない(パペットの中だけ、ふだんの仕草のくじ引きを止める)。

使い方(R = uv run -q --with websockets --with pillow --with numpy python):
  R tools/kf_hairhit.py --model ai6                       # 仕草 5 つ × 手 3 通り × 顔の向き 5 つ(1 キャラ 10 秒ほど)。めり込みが --tol(既定 1px)を超えるか、引っかかりがあれば終了コード 1
  R tools/kf_hairhit.py --model ai6 --seeds 11,3,7        # 種(揺れと仕草の長さの くじ引き)を変えて続けて流す(手の通り道の時刻が少し変わる)
  R tools/kf_hairhit.py --model ai6 --acts yawn,rubEye --sides r --looks 正面,右
  R tools/kf_hairhit.py --model ai6 --trace yawn:r:正面   # その 1 つをコマごとに出す(時刻・腕の角度・めり込み・素のめり込み・ずれ)
  R tools/kf_hairhit.py --model ai6 --selftest            # わざと ひもの物理を止めて、この道具が外れを出すか(出なければ終了コード 1。測り方を変えたら必ず流す)
  R tools/kf_hairhit.py --model ai6 --rev <版>            # その版で(p.ropeHit がある版だけ)

表の読み方(マスごとに 3 つの数字。px):
  めり込み = 手の円に、髪の節がいちばん深く入った量(根元の近くは rig.json の rope の rootFree で弱めた半径で数える)。合格 = 全部のマスで --tol 以下
  素の     = ひもの物理が無かったら(髪が今までの揺れのままなら)入っていた量。0 = その仕草では、手がそもそも髪の節に届いていない
  ずれ     = 髪の節が、今までの揺れの場所から押されて動いた量のいちばん大きい値。--drag(既定 150px)を超えたら「引っかかり」= 外れ
             (ひもは伸びないので、手が束を横切って進むと、束が手に乗って運ばれる。めり込みは 0 のまま、髪が口元まで付いて行く)
  (上げ始め N)= 腕を上げ始めて、当たりが効き切る前(rope の colliders の up)に、手の円(全部の半径)が髪の節に重なった量。決まりの上で当てない間の分 = 合否には入れない。知らせ
「手が上がらない」のマス = その仕草で腕が上がらなかった(測れていない = 外れ扱い。うその合格にしない)。
顔の向きは p.lookAt(右・上が +): 正面 = 離す / 右 1,0 / 左 −1,0 / 上 0,1 / 下 0,−1。向け終わるまで 2 秒待ってから仕草を出す。
"""
import sys, os, json, asyncio, argparse
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import kf_cdp, kf_model
from kf_cdp import Page

KEY = 'hairhit'
ACTS = ['yawn', 'think', 'shy', 'gasp', 'rubEye']
SIDES = ['r', 'l', 'both']
LOOKS = {'正面': None, '右': [1, 0], '左': [-1, 0], '上': [0, 1], '下': [0, -1]}

# パペットを作った直後に 1 回: ふだんの仕草のくじ引き・姿勢の入れ替え・よそ見を止める(合図で出した仕草だけが動く)。あくびの後の「目をこする」も止める(どちらの手かが、くじ引きになる)
SETUP = ("(()=>{const p=window.__kfq.%s;if(typeof p.ropeHit!=='function')return 'none';if(!p._ropes)return 'off';const h=p.rig.auto.human||{},A=h.acts||{};"
         "p.rig.auto.human={...h,on:true,pose:{...(h.pose||{}),hold:[1e9,1e9]},gaze:{...(h.gaze||{}),camHold:[1e9,1e9]},acts:{...A,every:[1e9,1e9],yawn:{...(A.yawn||{}),rub:0}}};"
         "return p._ropes.list.map(e=>e.name).join(',')})()") % KEY


def run_js(act, side, look, fps, sec):
    """1 つ流す JS。返す値 = { up: 腕が上がったか, rows: [[秒, 右の肩+肘, 左の肩+肘, めり込み, 素の, ずれ, 効きに関係なく数えた重なり], …] }"""
    lk = f"p.lookAt({look[0]},{look[1]});" if look else "p.lookAt(null);"
    return ("(()=>{const p=window.__kfq.%s,dt=1/%d;p._hum=null;p.auto=true;p.releaseAll();%s"
            "for(let i=0;i<%d;i++)p.update(dt);p.playAct(%s,%s);"
            "const rows=[];let up=false;for(let i=0;i<%d;i++){p.update(dt);const q=p.ropeHit(),v=p.values,"
            "a=Math.abs(v.armR_shoulder||0)+Math.abs(v.armR_elbow||0),b=Math.abs(v.armL_shoulder||0)+Math.abs(v.armL_elbow||0);"
            "rows.push([(i+1)*dt,a,b,q.depth,q.free,q.shift,q.over]);if(a+b>25)up=true;if(up&&a+b<1&&!q.live.length&&i>%d)break}return {up,rows}})()"
            ) % (KEY, fps, lk, 2 * fps, json.dumps(act), json.dumps(side), int(sec * fps), fps)


async def one(pg, act, side, look, fps, sec):
    await pg.pose(KEY, {})
    r = await pg.ev(run_js(act, side, look, fps, sec))
    rows = r["rows"]
    return {"up": r["up"], "depth": max(x[3] for x in rows), "free": max(x[4] for x in rows), "shift": max(x[5] for x in rows), "over": max(x[6] for x in rows), "rows": rows}


async def table(pg, a, acts, sides, looks):
    """仕草 × 手 × 向きを全部流して表を出す。返す値 = 外れの数"""
    res, bad, worst, free, shift, over = {}, [], 0, 0, 0, 0
    print('\n| 仕草 | 手 | ' + ' | '.join(looks) + ' |\n|---|---|' + '---|' * len(looks))
    for act in acts:
        for side in sides:
            cells = []
            for lk in looks:
                r = await one(pg, act, side, LOOKS[lk], a.fps, a.sec)
                res[f'{act}:{side}:{lk}'] = {k: r[k] for k in ('up', 'depth', 'free', 'shift', 'over')}
                if not r["up"]:
                    cells.append('手が上がらない'); bad.append(f'{act} / {side} / {lk}: 手が上がらない(測れていない)')
                    continue
                worst, free, shift, over = max(worst, r["depth"]), max(free, r["free"]), max(shift, r["shift"]), max(over, r["over"])
                if r["depth"] > a.tol:
                    bad.append(f'{act} / {side} / {lk}: めり込み {r["depth"]:.2f}px')
                if r["shift"] > a.drag:
                    bad.append(f'{act} / {side} / {lk}: 引っかかり(髪が手に運ばれた。ずれ {r["shift"]:.0f}px)')
                cells.append(f'{r["depth"]:.2f} / {r["free"]:.1f} / {r["shift"]:.1f}' + (f'(上げ始め {r["over"]:.0f})' if r["over"] > a.tol else '') + (' ◀' if r["depth"] > a.tol or r["shift"] > a.drag else ''))
            print(f'| {act} | {side} | ' + ' | '.join(cells) + ' |', flush=True)
    print('\nマスの数字 = めり込み / 素の(ひもの物理が無かったら)/ ずれ(px)。(上げ始め N)= 当たりが効き切る前に、手が髪の節に重なった量(知らせ)')
    touched = sum(1 for v in res.values() if v["free"] > 0 or v["shift"] > 0)
    print(f'めり込みの最大 {worst:.2f}px(合格 {a.tol}px 以下)・ひもの物理が無ければ {free:.1f}px・ずれの最大 {shift:.1f}px(引っかかり = {a.drag:.0f}px 超え)・'
          f'手が髪を押したマス {touched} / {len(res)}・上げ始めの重なりの最大 {over:.1f}px')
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
            print(f'{a.model}(版 {a.rev or "作業ツリー"}・種 {seed})・ひも: {got}・{a.fps} コマ/秒・合格 = めり込み {a.tol}px 以下・引っかかり無し')
            if a.trace:
                act, side, look = a.trace.split(':')
                r = await one(pg, act, side, LOOKS[look], a.fps, a.sec)
                print(f'{act} / 手 {side} / {look}(腕が上がった: {"はい" if r["up"] else "いいえ"})')
                print('   秒  右の肩+肘 左の肩+肘 | めり込み    素の    ずれ  全部の半径での重なり')
                for t, ra, la, d, f, s, o in r["rows"]:
                    if f > 0 or s > 0.05 or d > 0 or o > 0:
                        print(f'{t:6.2f} {ra:9.0f} {la:9.0f} | {d:8.2f} {f:7.1f} {s:7.1f} {o:7.1f}')
                print(f'最大: めり込み {r["depth"]:.2f}・素の {r["free"]:.1f}・ずれ {r["shift"]:.1f}・上げ始めの重なり {r["over"]:.1f}')
                return 0
            if a.selftest:
                # ひもの物理を止める(節は今までの揺れのまま)。手が髪に届く仕草で、めり込みが出るはず
                await pg.ev(f"(()=>{{const p=window.__kfq.{KEY};p._ropeStep=()=>{{}};return 1}})()")
                worst = 0
                for act in acts:
                    for side in sides:
                        worst = max(worst, (await one(pg, act, side, None, a.fps, a.sec))["depth"])
                ok = worst > a.tol
                print(f'わざと ひもの物理を止めた版: めり込みの最大 {worst:.1f}px → ' + ('外れを出せる(道具は効いている)' if ok else f'{a.tol}px を超えない = この道具では見つけられない'))
                return 0 if ok else 1
            bad += await table(pg, a, acts, sides, looks)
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
    ap.add_argument('--drag', type=float, default=150, help='ずれがこの px を超えたら「引っかかり」(髪が手に運ばれた)= 外れ')
    ap.add_argument('--seed', type=int, default=11)
    ap.add_argument('--seeds', help='種の並び(例 11,3,7)。続けて流す')
    ap.add_argument('--trace', help='仕草:手:向き(例 yawn:r:正面)。その 1 つをコマごとに出す')
    ap.add_argument('--selftest', action='store_true')
    ap.add_argument('--json', help='結果を書く json(種を並べた時は、最後の種の分)')
    sys.exit(asyncio.run(main(ap.parse_args())))
