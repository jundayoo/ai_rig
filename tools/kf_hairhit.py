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
  R tools/kf_hairhit.py --model ai6 --no-split            # 腕の後ろでの房の横ずれ(最後の絵)を測らない
  R tools/kf_hairhit.py --model ai6 --selftest-split --acts yawn,think --sides r   # わざと 房の奥にいる腕でも房を押す版で、止まっている間の横ずれが出るか(出なければ終了コード 1)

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
  横ずれ N(a/b)= 腕の後ろで、房が横へずれて見えた量 px(じゅん「房が腕の内から外に行ってる」「手が房より奥になってるし」2026-11-27。手と腕は房の手前が決まり)。最後の絵で、房と腕(上げている側の袖・手)の
           どちらが上に描かれているかを、房だけ・腕だけ・房と腕だけ の 3 枚を撮って画素ごとに決め、房の真ん中の線(ひもの節を結んだ線)を根元から先へたどる。
           「腕が上」の続き(--split-min 8px 以上)を、前と後の「見えている房」がはさんだ所(= 房が腕の奥を通って、腕の上と下に見える)で、腕の上の房の延長の線から、腕の下で房が
           また見え始める点が横にどれだけ離れているか(下からも測って平均)。房の絵そのものの曲がりは、ひものずれが無い時に同じ点で測った値を引いて除く(= ひもが押して作った食い違いだけ)。
           N = 手が着いて止まっている間(仕草の hand 0.97 以上)の最大・a = --shift-tol(既定 6px)を超えたコマ・b = 止まっているコマ。a が 1 以上なら外れ。
           奥 N = 止まっている間に、房の真ん中の線が「髪が上」(房が手・前腕の上に描かれた = 手が房の奥に見える)の続きを通ったコマ。1 以上なら外れ(手は房の手前が決まり)。
           表の下に、腕が房の手前を通って房が上下に見えたコマ(決まりどおり。知らせ)も出す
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


# 腕が房を分けて見えるか(p.splitHit())を、パペットに足す JS。%s = パペットのキー・絵の倍率・最短の続き px
# じゅん「がっつり貫通してるやんけ笑」「もっと先までみて」「房が腕の内から外に行ってる」(あくびで口を隠して止まっている間、房が袖の上と下に分かれて見えた。2026-11-27)
# 最後の絵の重なり方を、描く順番のとおりに 3 回撮って比べる(画面に出さないパペットの中だけ。見えている画面には触らない):
#   房だけ(ひもで揺れるレイヤー)/ 腕だけ(上げている側の前腕の袖・手。手前に出す物と同じ = 上腕 arm_upper・布 cloth・影 arm.onto は入れない。上腕は胴の後ろで、房が上に乗るのが正しい)/ 房と腕だけを、いつもの描く順番で。両方がある画素で、3 枚目が房の色に近ければ「髪が上」、腕の色に近ければ「腕が上」
#   cut  = 房の真ん中の線(ひもの節を結んだ線。絵がある節だけ)を根元から先へたどり、「腕が上」の続きが、前と後の両方に「見えている房」の続きにはさまれた数(= 腕が房を分けて、同じ房が腕の上と下に見える)
#   ride = 真ん中の線が「髪が上」(袖の上に房が乗っている)の続きの数(知らせ)
#   aOver = 「腕が上」の画素の面積 px²・hOver = 「髪が上」の面積 px²(腕の上に房の画素が描かれている = 腕に乗った房)
#   hold = 上げている手が着いて止まっている(仕草の hand の値 0.97 以上)
SPLIT = ("(()=>{const p=window.__kfq.%s,sc=%s,minL=%s,dL=%s;"
         "p.splitHit=function(){const o={cut:0,ride:0,shift:0,aOver:0,hOver:0,hold:false,up:false},Q=this._ropes,FS=this._frontSt||{};if(!Q)return o;"
         "const sides=['r','l'].filter(sd=>FS[sd]&&FS[sd].f>0);if(!sides.length)return o;o.up=true;o.hold=sides.some(sd=>FS[sd].u>=0.97);"
         "const lockN=new Set(Q.list.map(e=>e.L.name)),armN=new Set(this.layers.filter(l=>l.cfg.arm&&sides.includes(l.cfg.arm.side)&&!l.cfg.arm.onto&&l.cfg.arm.seg!=='cloth'&&!l.name.startsWith('arm_upper')).map(l=>l.name));"
         "const B=[0,120,this.W,Math.min(this.H,1180)-120],W=Math.round(B[2]*sc),H=Math.round(B[3]*sc),cv=this.canvas,cw=cv.width,ch=cv.height,cc=this.clearColor,vw=this.view,zm=this._zoom,gl=this.gl,self=this,D=Object.getPrototypeOf(this);"
         "const shot=(set)=>{this._draw=function(L,S,a){if(set.has(L.name))D._draw.call(self,L,S,a)};this._drawOnto=function(L,S,a){if(set.has(L.name))D._drawOnto.call(self,L,S,a)};this.render();const px=new Uint8Array(W*H*4);gl.readPixels(0,0,W,H,gl.RGBA,gl.UNSIGNED_BYTE,px);return px};"
         "let RL,RA,RB;this.view=B;cv.width=W;cv.height=H;this.clearColor=[0,0,0,0];this._zoom=0;"
         "try{RL=shot(lockN);RA=shot(armN);RB=shot(new Set([...lockN,...armN]))}finally{delete this._draw;delete this._drawOnto;this.view=vw;cv.width=cw;cv.height=ch;this.clearColor=cc;this._zoom=zm}"
         # 画素ごとの状態: 0 = 房なし・1 = 見えている房(腕なし)・2 = 腕が上・3 = 髪が上
         # 絵が撮れていない(WebGL が失われた・房が 1 画素も無い)時は lost = 測れていない(うその 0 にしない。Chrome は 1 ページで WebGL を 16 個ほどまでしか持てず、古い物から失われる)
         "let nL=0;for(let q=3;q<RL.length;q+=4)if(RL[q]>=128)nL++;if(gl.isContextLost()||!nL){o.lost=true;return o}"
         "const st=new Uint8Array(W*H);let nA=0,nH=0;"
         "for(let i=0,q=0;i<W*H;i++,q+=4){if(RL[q+3]<128)continue;if(RA[q+3]<128){st[i]=1;continue}"
         "let dl=0,da=0;for(let c=0;c<3;c++){const b=RB[q+c]/Math.max(1,RB[q+3]),l=RL[q+c]/Math.max(1,RL[q+3]),a=RA[q+c]/Math.max(1,RA[q+3]);dl+=(b-l)*(b-l);da+=(b-a)*(b-a)}"
         "if(dl<=da){st[i]=3;nH++}else{st[i]=2;nA++}}"
         "o.aOver=nA/sc/sc;o.hOver=nH/sc/sc;"
         "const S=this._frameState(),at=(x,y)=>{const u=Math.floor((x-B[0])*sc),v=Math.floor((y-B[1])*sc);return u<0||v<0||u>=W||v>=H?0:st[(H-1-v)*W+u]};"
         "for(const e of Q.list){const rp=e.s.rope,R=rp.R,M=R.M,F=new Float64Array(rp.F0.length);this._ropeFree(e,S,F);const live=R.live&&!this._ropeStale(e.s),rad=rp.opt.radius;"
         "const X=i=>F[2*i]+(live?R.dx[i]:0),Y=i=>F[2*i+1]+(live?R.dy[i]:0),has=i=>typeof rad==='number'?true:rad[i]>0;"
         # 真ん中の線を 2px ほどの点に刻む(状態・x・y・長さ)。続き = [状態, 長さ, 最初の点, 最後の点]
         "const pt=[];for(let i=0;i<M;i++){if(!has(i)||!has(i+1))continue;const L=Math.hypot(X(i+1)-X(i),Y(i+1)-Y(i)),n=Math.max(1,Math.ceil(L/2));"
         "for(let k=0;k<n;k++){const u=k/n,x=X(i)+(X(i+1)-X(i))*u,y=Y(i)+(Y(i+1)-Y(i))*u;pt.push([at(x,y),x,y,L/n,F[2*i]+(F[2*i+2]-F[2*i])*u,F[2*i+1]+(F[2*i+3]-F[2*i+1])*u])}}"
         "const runs=[];pt.forEach((q,k)=>{if(!q[0])return;const r=runs[runs.length-1];if(r&&r[0]===q[0]&&r[3]===k-1){r[1]+=q[3];r[3]=k}else runs.push([q[0],q[3],k,k])});"
         # 短い続き(minL px より短い)は捨ててから、同じ状態をつなぎ直す(見えている房 = 1 と 3 は同じ扱い)。腕が上(2)を、見えている房がはさんだら 1 つ
         "const R2=[];for(const r of runs){if(r[1]<minL)continue;const s=r[0]===3?1:r[0],t=R2[R2.length-1];if(t&&t[0]===s){t[1]+=r[1];t[3]=r[3]}else R2.push([s,r[1],r[2],r[3]])}"
         "for(const r of runs)if(r[0]===3&&r[1]>=minL)o.ride++;"
         # 横ずれ px(部長「腕の後ろで房が横へずれて、腕の上と下で房の位置が食い違う」): 腕の上に見えている房の最後の点 P1 と、その手前 dL px の点から向きを取り、
         # 腕の下で房がまた見え始める点 P2 が、その延長の線から横にどれだけ離れているか(向きつき)。下からも同じに測る。房の絵そのものも曲がっている(ai5 の波・毛先のカール)ので、
         # ひものずれが無い時(今までの揺れのまま = 絵どおりにつながる)の同じ点で測った値を引く。2 つの差の平均 = ひものずれが作った食い違い。0 = 絵どおりにつながって見える
         "const back=(k,d,dir)=>{let a=0,m=k;while(a<d){const n=m+dir;if(n<0||n>=pt.length||!pt[n][0]||pt[n][0]===2)break;a+=pt[n][3];m=n}return m};"
         "const sg=(k0,k1,k2,f)=>{const ax=pt[k0][f],ay=pt[k0][f+1],dx=ax-pt[k1][f],dy=ay-pt[k1][f+1],L=Math.hypot(dx,dy);return L<4?null:((pt[k2][f]-ax)*dy-(pt[k2][f+1]-ay)*dx)/L};"
         "const off=(k0,k1,k2)=>{const a=sg(k0,k1,k2,1),b=sg(k0,k1,k2,4);return a==null||b==null?null:Math.abs(a-b)};"
         "for(let j=1;j<R2.length-1;j++){if(R2[j][0]!==2||R2[j-1][0]===2||R2[j+1][0]===2)continue;o.cut++;"
         "const k1=R2[j-1][3],k2=R2[j+1][2],a=off(k1,back(k1,dL,-1),k2),b=off(k2,back(k2,dL,1),k1),v=[a,b].filter(x=>x!=null);"
         "if(v.length){const sh=v.reduce((s,x)=>s+x,0)/v.length;if(sh>o.shift)o.shift=sh}}}"
         "return o};return 1})()")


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
            "const rows=[];let up=false,lost=0;for(let i=0;i<%d;i++){p.update(dt);const q=p.ropeHit(),v=p.values,"
            "a=Math.abs(v.armR_shoulder||0)+Math.abs(v.armR_elbow||0),b=Math.abs(v.armL_shoulder||0)+Math.abs(v.armL_elbow||0);"
            "const A=p.artHit?p.artHit():{art:0,artA:0,all:0,allA:0},Z=p.splitHit?p.splitHit():{cut:0,ride:0,shift:0,aOver:0,hOver:0,hold:false,up:false};if(Z.lost)lost++;"
            "rows.push([(i+1)*dt,a,b,q.depth,q.free,q.shift,q.over,q.pass||0,q.jump||0,q.grip==null?1:q.grip,A.art,A.artA,A.all,A.allA,A.at||null,Z.cut,Z.ride,Z.aOver,Z.hOver,Z.hold?1:0,Z.up?1:0,Z.shift]);if(a+b>25)up=true;if(up&&a+b<1&&!q.live.length&&i>%d)break}return {up,rows,lost}})()"
            ) % (KEY, fps, lk, 2 * fps, json.dumps(act), json.dumps(side), int(sec * fps), fps)


async def one(pg, act, side, look, fps, sec):
    await pg.pose(KEY, {})
    r = await pg.ev(run_js(act, side, look, fps, sec))
    rows = r["rows"]
    mx = lambda k: max(x[k] for x in rows)
    return {"lost": r.get("lost", 0), "up": r["up"], "depth": mx(3), "free": mx(4), "shift": mx(5), "over": mx(6), "pass": mx(7), "jump": mx(8), "grip": min(x[9] for x in rows),
            "art": mx(10), "artA": mx(11), "all": mx(12), "allA": mx(13), "at": max(rows, key=lambda x: x[10])[14], "artT": max(rows, key=lambda x: x[10])[0],
            # 分断: 止まっている間(hold)に腕が房を分けて見えたコマ / 止まっているコマ・上げ下げの途中も入れた全部のコマ / 腕を上げているコマ
            "cutHold": sum(1 for x in rows if x[19] and x[15] > 0), "holdN": sum(1 for x in rows if x[19]), "cutAll": sum(1 for x in rows if x[15] > 0), "upN": sum(1 for x in rows if x[20]),
            "rideHold": sum(1 for x in rows if x[19] and x[16] > 0), "aOver": mx(17), "hOver": mx(18),
            "cutT": [round(x[0], 3) for x in rows if x[15] > 0],
            # 横ずれ: 止まっている間の最大 px・全部の最大 px(超えたコマの数と秒は table が --shift-tol で数える)
            "shiftHold": max([x[21] for x in rows if x[19]] or [0]), "shiftAll": mx(21), "rows": rows}


async def table(pg, a, acts, sides, looks, drag):
    """仕草 × 手 × 向きを全部流して表を出す。返す値 = 外れの数"""
    res, bad, W = {}, [], {k: 0 for k in ('depth', 'free', 'shift', 'over', 'pass', 'jump', 'art', 'artA', 'all', 'allA', 'aOver', 'hOver', 'shiftHold')}
    SK = ('cutHold', 'holdN', 'cutAll', 'upN', 'rideHold', 'shiftN')
    T = {k: 0 for k in SK}
    print('\n| 仕草 | 手 | ' + ' | '.join(looks) + ' |\n|---|---|' + '---|' * len(looks))
    for act in acts:
        for side in sides:
            cells = []
            for lk in looks:
                r = await one(pg, act, side, LOOKS[lk], a.fps, a.sec)
                sh = [x for x in r["rows"] if x[19] and x[21] > a.shift_tol]
                r["shiftN"], r["shiftT"] = len(sh), [round(x[0], 3) for x in sh]
                res[f'{act}:{side}:{lk}'] = {k: r[k] for k in ('up', 'depth', 'free', 'shift', 'over', 'pass', 'jump', 'grip', 'art', 'artA', 'all', 'allA', 'aOver', 'hOver', 'cutT', 'shiftHold', 'shiftAll', 'shiftT') + SK}
                if not r["up"]:
                    cells.append('手が上がらない'); bad.append(f'{act} / {side} / {lk}: 手が上がらない(測れていない)')
                    continue
                for k in W:
                    W[k] = max(W[k], r[k])
                for k in SK:
                    T[k] += r[k]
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
                if a.split and r["lost"]:
                    bad.append(f'{act} / {side} / {lk}: 重なりの絵が撮れなかったコマ {r["lost"]}(WebGL が失われた = 測れていない。タブを読み直してから流し直す)')
                if a.split and r["rideHold"] > 0:
                    rt = [round(x[0], 2) for x in r["rows"] if x[19] and x[16] > 0]
                    bad.append(f'{act} / {side} / {lk}: 止まっている間に房が手・前腕の上に描かれた(手が房の奥に見える){r["rideHold"]} / {r["holdN"]} コマ({rt[0]:.2f}〜{rt[-1]:.2f} 秒)')
                if a.split and r["shiftN"] > 0:
                    bad.append(f'{act} / {side} / {lk}: 止まっている間に、腕の後ろで房が横へ {r["shiftHold"]:.1f}px ずれて、腕の上と下で食い違って見えた {r["shiftN"]} / {r["holdN"]} コマ({r["shiftT"][0]:.2f}〜{r["shiftT"][-1]:.2f} 秒)')
                cells.append(f'{r["depth"]:.2f} / {r["free"]:.1f} / {r["shift"]:.1f}' + (f' 絵 {r["art"]:.1f}' if a.art else '') + (f'(手前 {r["pass"]:.0f})' if r["pass"] > a.tol else '')
                             + (f'(上げ始め {r["over"]:.0f})' if r["over"] > a.tol else '') + (f' 横ずれ {r["shiftHold"]:.1f}({r["shiftN"]}/{r["holdN"]})' + (f' 奥 {r["rideHold"]}' if r["rideHold"] else '') if a.split else '') + (' ◀' if len(bad) > n else ''))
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
    if a.split:
        cells = sum(1 for v in res.values() if v["up"] and v["shiftN"] > 0)
        print(f'腕の後ろでの房の横ずれ(腕の上と下に見える房が、まっすぐ続いて見えるか): 止まっている間の最大 {W["shiftHold"]:.1f}px(合格 {a.shift_tol}px 以下)・超えたコマ {T["shiftN"]} / {T["holdN"]}・{cells} / {len(res)} マス')
        print(f'腕が房の手前を通って、同じ房が腕の上と下に見えたコマ(手は房の手前の決まりどおり。知らせ): 止まっている間 {T["cutHold"]} / {T["holdN"]}・全部 {T["cutAll"]} / {T["upN"]}')
        print(f'止まっている間に房が手・前腕の上に描かれた(手が房の奥に見える)コマ {T["rideHold"]} / {T["holdN"]}(合格 0。マスの「奥 N」)')
        print(f'最後の絵の重なり: 腕が房の上に描かれた面積の最大 {W["aOver"]:.0f}px²・房が腕の上に描かれた面積の最大 {W["hOver"]:.0f}px²(どちらも知らせ)')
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
            if a.split:
                await pg.ev(SPLIT % (KEY, a.split_scale, a.split_min, a.shift_len))
            # 引っかかりの線: 指定が無ければ、ひもを押せる量の上限 + 10px(上限が無い設定なら 150px)
            drag = a.drag if a.drag is not None else (got["give"] + 10 if got["give"] else 150)
            print(f'{a.model}(版 {a.rev or "作業ツリー"}・種 {seed})・ひも: {got["names"]}・{a.fps} コマ/秒・押せる量の上限 {got["give"] or "なし"}px・'
                  f'合格 = めり込み {a.tol}px 以下・ずれ {drag:.0f}px 以下・1 コマの動き {a.jump:.0f}px 以下')
            if a.trace:
                act, side, look = a.trace.split(':')
                r = await one(pg, act, side, LOOKS[look], a.fps, a.sec)
                print(f'{act} / 手 {side} / {look}(腕が上がった: {"はい" if r["up"] else "いいえ"})')
                print('   秒  右の肩+肘 左の肩+肘 | めり込み    素の    ずれ  上げ始め    手前  1 コマの動き  効き | 絵の深さ  面積 全部の深さ  面積 | 分断 乗る 腕が上 髪が上 止 横ずれ')
                for t, ra, la, d, f, s, o, ps, j, g, ad, aa, ld, la2, _at, cu, ri, ao, ho, hd, upf, shx in r["rows"]:
                    if f > 0 or s > 0.05 or d > 0 or o > 0 or ps > 0 or ld > 0 or upf:
                        print(f'{t:6.2f} {ra:9.0f} {la:9.0f} | {d:8.2f} {f:7.1f} {s:7.1f} {o:9.1f} {ps:7.1f} {j:12.1f} {g:5.2f} | {ad:7.1f} {aa:6.0f} {ld:9.1f} {la2:6.0f} | {cu:4d} {ri:4d} {ao:6.0f} {ho:6.0f} {hd:2d} {shx:6.1f}')
                print(f'最大: めり込み {r["depth"]:.2f}・素の {r["free"]:.1f}・ずれ {r["shift"]:.1f}・手前を通った重なり {r["pass"]:.1f}・1 コマの動き {r["jump"]:.1f}・上げ始めの重なり {r["over"]:.1f}・絵の深さ {r["art"]:.1f}')
                print(f'腕が房の手前を通って房が上下に見えた: 止まっている間 {r["cutHold"]} / {r["holdN"]} コマ・全部 {r["cutAll"]} / {r["upN"]} コマ・横ずれ 止まっている間の最大 {r["shiftHold"]:.1f}px・全部の最大 {r["shiftAll"]:.1f}px')
                return 0
            if a.selftest_split:
                # 腕が房の手前にいても、腕の円で房を押す版(前の作り)。腕の後ろで房が横へずれて、止まっている間に横ずれが出るはず
                await pg.ev(f"(()=>{{const p=window.__kfq.{KEY},o=p._ropeCircles;p._ropeCircles=function(S,C){{const V=this.values,a=V.armR_front,b=V.armL_front;V.armR_front=0;V.armL_front=0;try{{return o.call(this,S,C)}}finally{{V.armR_front=a;V.armL_front=b}}}};return 1}})()")
                n = hold = 0; worst = 0
                for act in acts:
                    for side in sides:
                        r = await one(pg, act, side, None, a.fps, a.sec)
                        n += sum(1 for x in r["rows"] if x[19] and x[21] > a.shift_tol); hold += r["holdN"]; worst = max(worst, r["shiftHold"])
                ok = n > 0
                print(f'わざと 房の奥にいる腕でも房を押した版: 止まっている間に横ずれ {a.shift_tol}px を超えたコマ {n} / {hold}(最大 {worst:.1f}px)→ ' + ('外れを出せる(道具は効いている)' if ok else 'このコマ数では見つけられない'))
                return 0 if ok else 1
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
    ap.add_argument('--no-split', dest='split', action='store_false', help='腕の後ろでの房の横ずれ(最後の絵の重なり)を測らない')
    ap.add_argument('--split-scale', type=float, default=0.4, help='重なりを撮る絵の倍率')
    ap.add_argument('--split-min', type=float, default=8, help='真ん中の線の続きを数える最短の長さ px(これより短い続きは捨てる)')
    ap.add_argument('--shift-tol', type=float, default=6.0, help='止まっている間の、腕の後ろでの房の横ずれの合格の上限 px')
    ap.add_argument('--shift-len', type=float, default=24, help='横ずれを測る時、見えている房の向きを取る長さ px')
    ap.add_argument('--selftest-split', action='store_true', help='わざと 房の奥にいる腕でも房を押す版で、止まっている間の横ずれが出るか(出なければ終了コード 1)')
    ap.add_argument('--json', help='結果を書く json(種を並べた時は、最後の種の分)')
    sys.exit(asyncio.run(main(ap.parse_args())))
