"""描く順番の点検(レイヤー管理)。仕草の全コマで、1 コマごとに「どのレイヤーを・どの順に・何回」描いたかを記録して、決まりに合うかを見る。
じゅん「レイヤー管理あればわかるっしょ」(2026-11-25。手の絵が 1 コマに 2 回描かれて、袖口の上に手首が乗っていたのを、絵では見つけられなかった)

決まり:
  1. 同じレイヤーを、同じ濃さ(1.0)で 1 コマに 2 回描かない(切り替えの途中 = 濃さが 1 未満の重ね描きは数えない。目の層は、片目を閉じる時に左右に分けて 2 回描くので見ない)
     armFx.frontSplit で分けた前腕の袖は、房の後ろに全部 + 手前に袖口の側だけ(_ramp を付けた描き)の 2 回なので、_ramp の描きは数えない(F70)
  2・3 も、濃さ 1.0 で描いた物だけを見る
  2. 手(seg hand)は、同じ側の前腕の袖(arm_fore)より先に描く = 袖口が手首を隠す。arm.over の手(袖先の絵)は逆で、袖より後 = 袖口を覆う
  3. 手前に出した手と前腕の袖(armFx.frontAfter)は、置き場所のレイヤーより後に描く(armFx.underHold で手が止まって房の後ろへ回っている間は見ない)

使い方(R = uv run -q --with websockets --with pillow --with numpy python):
  AI_RIG_MODEL=<キャラ> R tools/kf_layers.py [--rev 版] [--list 仕草 側]    # 外れがあれば終了コード 1。--list = その仕草の、手が上がった最初のコマの順番を出す
"""
import sys, os, json, argparse
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import kf_cdp
from kf_cdp import Page

KEY = 'lay'
JS = """(()=>{const p=window.__kfq.%s,h=p.rig.auto.human||{},A=h.acts||{};
p.rig.auto.human={...h,on:true,pose:{...(h.pose||{}),hold:[1e9,1e9]},gaze:{...(h.gaze||{}),camHold:[1e9,1e9]},acts:{...A,every:[1e9,1e9],yawn:{...(A.yawn||{}),rub:0}}};
const dr=p._draw.bind(p);let seq=null;p._draw=(L,S,a)=>{if(seq)seq.push([L.name,+(+a).toFixed(3),!!p._ramp]);return dr(L,S,a)};
const FA=p.rig.armFx&&p.rig.armFx.frontAfter,out=[];
for(const [act,pose] of %s)for(const sd of ['r','l','both']){
 p._hum=null;p.auto=true;p.releaseAll();for(let i=0;i<45;i++)p.update(1/30);p.playAct(act,sd,pose||undefined);
 const bad={},first={};let frames=0;
 for(let i=0;i<200;i++){p.update(1/30);seq=[];p.render();const q=seq;seq=null;frames++;
  const cnt={},pos={};q.forEach(([n,a,rp],k)=>{if(a<0.999)return;const L=p.byName[n];if(L&&L.cfg.eye)return;if(!rp)cnt[n]=(cnt[n]||0)+1;pos[n]=k});
  const add=(k,m)=>{bad[k]=(bad[k]||0)+1;if(!first[k])first[k]=[i,m]};
  for(const n in cnt)if(cnt[n]>1)add('2 回描いた: '+n,q.map(e=>e[0]+':'+e[1]).filter(s=>/arm|hand/.test(s)).join(' → '));
  for(const s of ['r','l']){const f=pos['arm_fore-'+s];if(f===undefined)continue;
   for(const n in pos){const c=p.byName[n]&&p.byName[n].cfg.arm;if(c&&c.seg==='hand'&&c.side===s&&!c.over&&pos[n]>f)add('手が袖より後: '+n,'');if(c&&c.seg==='hand'&&c.side===s&&c.over&&pos[n]<f)add('袖先の手が袖より先: '+n,'')}
   const fv=p.values[s==='r'?'armR_front':'armL_front']||0;
   const uh=p._underSt&&p._underSt[s]&&p._underSt[s].f>0;          // 手が止まって房の後ろへ回っている間(armFx.underHold)は、袖も手も置き場所の前 = 決まりどおり
   if(FA&&fv>=1&&!uh){const fa=Array.isArray(FA)?FA[Math.min(Math.ceil(fv-1e-6),FA.length)-1]:FA;if(pos[fa]!==undefined&&f<pos[fa]&&fv===Math.round(fv))add('前腕の袖が置き場所 '+fa+' より先','')}}}
 out.push({act:act+(pose?'/'+pose:''),sd,frames,bad,first})}
p._draw=dr;return JSON.stringify(out)})()"""


async def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--rev'); ap.add_argument('--model'); a = ap.parse_args()
    rig = json.loads((kf_cdp.ROOT / kf_cdp.MODEL / 'rig.json').read_text()) if not a.rev else json.loads(kf_cdp.git_show(a.rev, kf_cdp.MODEL + 'rig.json'))
    P = (rig.get('armFx') or {}).get('poses') or {}
    acts = [['yawn', None], ['think', None], ['shy', None], ['gasp', None]] + [['rubEye', k] for k in P if k.startswith('rub') and k != 'rub'] + ([['rubEye', None]] if not any(k.startswith('rub') and k != 'rub' for k in P) else [])
    async with Page() as pg:
        await pg.puppet(KEY, a.rev, seed=7)
        await pg.pose(KEY, {})
        rows = json.loads(await pg.ev(JS % (KEY, json.dumps(acts))))
    n = 0
    for r in rows:
        if r['bad']:
            n += len(r['bad'])
            for k, c in r['bad'].items():
                print(f"外れ {r['act']} {r['sd']}: {k}({c} / {r['frames']} コマ。最初 = {r['first'][k][0]} コマ目){' ' + r['first'][k][1] if r['first'][k][1] else ''}")
    print(f"描く順番: 仕草 {len(rows)} 通り・外れ {n} 個")
    return 1 if n else 0

if __name__ == '__main__':
    sys.exit(kf_cdp.run(main()))
