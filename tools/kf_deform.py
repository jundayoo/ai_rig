"""腕のデフォーマの「ぐにゃぐにゃ・崩れ」を数字で落とす点検。
じゅん「完全数値化しないとデフォーマのぐにゃぐにゃとかわからんやん」(2026-11-25。欠点を人が拡大して目で見つけていて、点検が鳴らなかった)

姿: 肩 {0, 20, 45, 90} × 肘 {0, 30, 45, 60, 78, 90, 110, 130, 150}(左右とも)+ 仕草の着いた姿(armFx.poses を使う仕草。kf_handfit.py と同じ出し方で、曲げがいちばん大きくなった所)。
測る物(どれも「どの姿・どのレイヤー・どの場所(下ろした姿の座標か、画面の座標)」を出す)。合格の線は LIM(下の表):
  1 骨のまっすぐさ   肩 → 肘・肘 → 手首 の線の上の 21 点を、その腕のレイヤーの変形で写し、関節から blend の幅より外の区間の、直線からの最大のずれ px。
                     「骨」= 同じ肩で肘 0 の姿の形を引いた残り(肘を曲げた分)。「骨+袖の形」= そのままの値(肩を上げた時の袖のたるみ = 見本から測った形、も入る)
  2 網のゆがみ       腕のレイヤーの、絵があって見えている三角形の伸び縮み(特異値 s1 ≥ s2。short・lift・shorten で意図して縮める分は式で割ってある)。
                     関節の円(肩・肘から shoulderR・elbowR の 1.3 倍)の外の max(|s1−1|, |s2−1|)、裏返った三角形の数。
                     全体の s1/s2 の最大は「知らせ」だけ(肩の付け根の、折れ重なる寸前の三角形 1 個で 100〜1800 になり、良い版と悪い版を分けられない)
  3 模様の溶け       肘から 120px 以内の、見えていて青い模様のある三角形の s1/s2 の 95 パーセンタイル(最大は一緒に出すだけ)
  4 継ぎ目の食い違い 上腕側と前腕側の絵が重なる所で、上に重なる側の絵の縁から 3px 以内・見えている縁(当て布などで隠れていない)・模様のそば(4px)、の点を
                     両方のレイヤーの変形で写した時のずれ px の最大
  5 穴・すき間       胴と腕だけを背景マゼンタで描いて、腕の輪郭の内側(縁の 3px は除く)に出るマゼンタ px・肩の円の中の、まわりを囲まれたマゼンタ px
  5b 輪郭のにじみ    腕だけを描いた時の、肘のまわり(elbowR の 1.6 倍)の、濃さ 0.1〜0.9 の帯の幅 px(縁をぼかした絵は帯が太い。肘の角度で出し入れする上掛けの絵 arm.rim は除く)
  6 半透明の重なり   濃さ 0.05〜0.95 で描かれた腕のレイヤーが、青い模様を薄く出す(か、薄く隠す)面積 px(そのレイヤーを消した絵と、濃さ 1 にした絵で、青い所が違う px)
  7 長さ・太さ       肩 → 肘・肘 → 手首 の長さ(意図して縮める分を式から引いた残り)と、上腕・前腕の中ほどの袖の太さが何 % 変わるか。
                     無印 = 同じ肩で肘 0 の姿との比(肘を曲げた分)。「+袖の形」= 下ろした姿との比
  8 コマごとの飛び   仕草(armFx.poses を使う仕草 + gestures)を 60fps で進め、腕の代表点(肘・手首・袖口の両端・肘の内と外の縁)の 1 コマの動きが、
                     前後 2 コマずつの真ん中の値の 3 倍を超えて跳ねる回数と最大 px、袖のレイヤーの濃さが 1 コマで 0.5 以上変わる回数
  9 輪郭の角         じゅん「基本角があったらおかしいからね」(2026-11-26。カメラで収録した身振りを再生した時の、腕の輪郭の角・段)。
                     輪郭の点ごとに、半径 CORNER_R px の円の中で絵が占める割合から「曲がり」を出す(度。0 = まっすぐ・+90 = 外向きの直角・− = へこみ)。
                     「腕」= 腕(袖 + 手)だけを描いた形の輪郭。「つなぎ目」= 胴 + 腕を描いた形の輪郭のうち、腕から 6px 以内(脇・肩の上)。
                     どちらも、画面で見えている輪郭の点だけ(髪や胴に隠れた所は数えない)。本来の角 = 手(指先・手首)と袖口の端のまわりは除く。
                     外向き(とがり)と内向き(へこみ)を別々に出す。へこみは、肘の内側の折れ目・脇が本来 V になるので、線はゆるい

見えているかどうかは、腕のレイヤーを 1 色ずつに塗り替えて描いた絵から決める(上に髪や別のレイヤーが重なる所は数えない)。画面に出さないパペット(key dfm2)の中だけで、
絵の塗り替え・レイヤーの出し入れをする(モデルのファイル・じゅんが見ている画面は変えない)。

合格の線(ai6 の 5b21eb4 = main・92a8fa2 試作 1・6a3c722 試作 2・194404f 試作 4・3e5d02d 試作 5 を測って、じゅんと部長が目で見た良い / 悪いが分かれる値。「見張り」= 分ける例が無く、今の値より悪くなったら鳴るだけ):
__LIM_DOC__

分けられなかった物(2026-11-25): 3 は「試作 5 は全部通る」にならない。肩 45 × 肘 60(やわらかい曲げの範囲。main と同じ式)が 4.2〜5.8 で、main の肘 150 度(4.28。しずく形)より大きい。
線を上げると main の肘 130〜150 度が通ってしまうので、上げていない。肩を上げた姿の肘 60 度が本当に溶けて見えるかは、絵で見て決める。

使い方(R = uv run -q --with websockets --with pillow --with numpy --with scipy python。キャラは AI_RIG_MODEL):
  AI_RIG_MODEL=<キャラ> R tools/kf_deform.py check [--rev 版] [--all] [--no-acts] [--json 出力.json] [--debug フォルダ]   # 外れがあれば終了コード 1。--all = 通った行と知らせも出す
  AI_RIG_MODEL=<キャラ> R tools/kf_deform.py selftest [--rev 版]      # わざと壊した変形で、各項目が鳴るか(鳴らない項目があれば終了コード 1)。線や測り方を変えたら必ず流す
  AI_RIG_MODEL=<キャラ> R tools/kf_deform.py gesture --file 型.json [--name 名前] [--every 4] [--base wave] [--json 出力.json] [--shots フォルダ] [--sheet 絵.png]
      # 身振りの型のファイル({ 名前: { keys, up, loop, release } }。tools/mocap.html のダウンロード)を 60fps で進めた全コマを測る。
      # 8(コマごとの飛び)は全コマ、1〜7 と 9 は --every コマおき(既定 4 = 1/15 秒おき。1 で全コマ)。--base = 並べて測る手作りの型(rig.json の gestures。既定 wave。'' で測らない)。
      # 外れのコマの表(時刻・肩・肘・手首・short・lift・項目・値・場所)を出す。--shots = 外れのコマの絵(腕のまわり・2 倍・札つき)、--sheet = それを 1 枚に並べた絵。外れがあれば終了コード 1
  AI_RIG_MODEL=<キャラ> R tools/kf_deform.py sweep [--sh 0,10,…] [--el 0,15,…] [--short 0] [--lift 0] [--json 出力.json]
      # 肩 × 肘(右腕。手は開いた手)を振って、姿ごとの外れを升目で出す(収録の丸める範囲 runtime/mocap.js の LIMITS を決める時に使う)
  使うタブ: 環境変数 AI_RIG_TAB(URL の一部。例 ':8795/')があれば、その URL のタブを使う(無ければ kf_cdp と同じ = 8791)
"""
import sys, os, json, argparse, base64, io, math
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import kf_cdp


class Page(kf_cdp.Page):
    """AI_RIG_TAB があれば、その URL のタブを使う(別の作業ツリーのサーバーで流す時。ほかの係が 8791 のタブで同じ道具を流していても、パペットの名前がぶつからない)"""
    async def __aenter__(self):
        want = os.environ.get('AI_RIG_TAB')
        if not want: return await super().__aenter__()
        import urllib.request, websockets
        tabs = json.load(urllib.request.urlopen(f"http://127.0.0.1:{kf_cdp.PORT}/json"))
        t = [x for x in tabs if x["type"] == "page" and want in x["url"]]
        if not t: raise SystemExit(f"AI_RIG_TAB={want} のタブが無い")
        self.ws = await websockets.connect(t[0]["webSocketDebuggerUrl"], max_size=None); self.i = 0; self.keys = []
        return self


KEY = 'dfm2'
SH = [0, 20, 45, 90]
EL = [0, 30, 45, 60, 78, 90, 110, 130, 150]
# 合格の線: 名前 → (値, 決めた理由)
LIM = {
    'bone':    (2,   '1 肘を曲げた分の骨の曲がり。5 つの版とも 0.01px 以下(関節の幅の外はまっすぐ)。弧にすると 6px 以上になる(selftest)'),
    'boneabs': (20,  '1 袖の形こみ。肩を上げた時の袖のたるみ(見本から測った形)で、今は肩 90 度で 16.8px。良い / 悪いを分ける例が無いので「今より曲がったら鳴る」見張り'),
    'resid':   (1.0, '2 関節の円の外の伸び縮み。肩の袖の形だけなら 0.87 まで・試作 5 は 0.93 まで。main のやわらかい肘は 肘 130〜150 度で 1.07〜1.26・仕草で 1.48(円の外まで伸ばしている)'),
    'flip':    (20,  '2 裏返り。肩 90 度の付け根の折れ重なり(全部の版に 12〜20 個ある)は通す。main は肘 110 度から先で 22〜33 個(肘の内側が折り重なる)。見張り'),
    'melt':    (4.0, '3 模様の溶け。main の肘 110・130・150 度は 4.28〜17.3(しずく形)、肘 45 度は 2.89 まで・肩 0 の肘 60 度は 2.5(じゅん「45 はきれい」)。その間'),
    'seam':    (20,  '4 継ぎ目。試作 1 は肘 30 度で 33px・45 度で 49〜61px(じゅん「カクッと折れて切れる」)。main は 0・試作 4〜5 は 14.4px まで。その間'),
    'hole':    (20,  '5 腕の中の穴。5 つの版とも 8px まで(袖口と手の間の縁)。25px 角の穴で 600px 以上(selftest)'),
    'gap':     (30,  '5 肩のつなぎ目。5 つの版とも 1px まで。見張り'),
    'blur':    (5,   '5b 輪郭のにじみ。試作 2(縁をぼかした)は 7〜17px、ほかの版は 3.0px まで'),
    'semi':    (60,  '6 半透明の重なり。試作 4 は肘 78・90 度で 420〜1020px、試作 5 は 78 度だけ 600〜830px。main は 0・縁取り(模様の無い絵)は 22px まで'),
    'len':     (5,   '7 肘を曲げた分の長さの変化。main で 3.4% まで(肩 90 度)。見張り'),
    'lenabs':  (25,  '7 袖の形こみの長さ。肩 90 度で −13.8%・目をこする B(肩 120 度)で −23.4%(袖の形の len)。見張り'),
    'wid':     (3,   '7 肘を曲げた分の太さの変化。5 つの版とも 0.01% 以下'),
    'widabs':  (60,  '7 袖の形こみの太さ。肩 90 度で +42%・目をこする B(肩 120 度)で +55.8%(袖のたるみ。見本から測った形)。見張り'),
    'jump':    (3,   '8 飛びと数える 1 コマの動きの下限 px(これより小さい動きは、前後の 3 倍でも数えない)。飛びは 1 回でも外れ'),
    'ajump':   (0,   '8 袖のレイヤーの濃さが 1 コマで 0.5 以上変わる回数(手の絵の切り替えは、わざと混ぜないので数えない)'),
    'corner': (121, '9 腕の輪郭の外向きの角(度)。ai4 の手作りの wave(下ろした姿も入る)で 106 度まで(たたんだ肘の先)+ 測りのゆれ 15。肘 175 度で 126〜172・わざと作ったとがり(selftest)で鳴る。見張り'),
    'dent': (114, '9 腕の輪郭の内向きの角。ai4 の手作りの wave で 99 度まで(前腕と上腕の間の折れ目)+ 15。見張り'),
    'cornerj': (84, '9 胴 + 腕の輪郭(脇・肩の上)の外向きの角。ai4 の手作りの wave で 69 度まで + 15。見張り'),
    'dentj': (161, '9 胴 + 腕の輪郭の内向きの角。ai4 の手作りの wave で 146 度まで(脇は本来 V)+ 15。見張り'),
    'rough': (104, '9 腕の輪郭の荒れ(半径 6px の円で 30 度を超えて曲がる輪郭の長さ px)。ai4 の手作りの wave で 83px まで × 1.25。肩 45〜70 × 肘 55〜105 で 105〜135(前腕の縁が階段)。見張り'),
}
CORNER_R = 8        # 9 輪郭の角: 曲がりを見る円の半径 px(これより小さい段は拾わない。4px だと画素の階段を拾う)
ROUGH_R, ROUGH_DEG = 6, 30        # 9 輪郭の荒れ: 小さい円の半径 px・曲がりの下限(度)
CUFF_END = 16       # 9: 袖口の端とみなす、袖の先からの長さ px
MAGENTA = (255, 0, 255)
PAL = {'upper': (255, 0, 0), 'fore': (0, 255, 0), 'rim': (0, 0, 255), 'elbowcap': (255, 255, 0), 'cuff': (0, 255, 255), 'hand': (255, 128, 0), 'other': (128, 128, 128)}


def kind_of(name, arm):
    if arm.get('seg') == 'hand': return 'hand'
    for k in ('upper', 'fore', 'rim', 'elbowcap', 'cuff'):
        if k in name: return k
    return 'other'


def id_color(name, arm):
    c = PAL[kind_of(name, arm)]
    return list(c) if arm.get('side') == 'r' else [v // 2 for v in c]


SETUP = r"""(()=>{const p=window.__kfq[__KEY__];if(p.__dfm)return 1;const gl=p.gl,D=p.__dfm={mode:null,log:null},IDS=__IDS__;
D.la=p._layerAlpha.bind(p);D.ua=p._underAlpha.bind(p);const dr=p._draw.bind(p);
p._layerAlpha=(L,S)=>{let a=D.la(L,S);const m=D.mode;if(!m)return a;if(m.id){if(L.cfg.arm)a=a>=0.5&&!(m.noRim&&L.cfg.arm.rim)?1:0;else if(m.armOnly)a=0}if(m.bodyOnly&&!(L.cfg.arm||L.cfg.role==='body'))a=0;if(m.hide===L.name)a=0;if(m.solid===L.name&&a>0)a=1;return a};
p._underAlpha=(u,S)=>D.mode&&(D.mode.armOnly||D.mode.bodyOnly)?0:D.ua(u,S);
p._draw=(L,S,a)=>{if(D.log)D.log.push([L.name,+(+(a===undefined?L.alpha:a)).toFixed(3)]);return dr(L,S,a)};
const dp0=p._deformPoint.bind(p);p._deformPoint=(x,y,c,S,out)=>{const r=dp0(x,y,c,S,out);if(D.kick&&c.arm)out[0]+=D.kick;return r};      // selftest: 1 コマだけ腕をずらす
const fb=gl.createFramebuffer();
D.read=(L)=>{const w=L.meta.w,h=L.meta.h,px=new Uint8Array(w*h*4);gl.bindFramebuffer(gl.FRAMEBUFFER,fb);gl.framebufferTexture2D(gl.FRAMEBUFFER,gl.COLOR_ATTACHMENT0,gl.TEXTURE_2D,L.tex0||L.tex,0);
 gl.readPixels(0,0,w,h,gl.RGBA,gl.UNSIGNED_BYTE,px);gl.bindFramebuffer(gl.FRAMEBUFFER,null);return px};
D.mk=(w,h,px)=>{const t=gl.createTexture();gl.bindTexture(gl.TEXTURE_2D,t);gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL,false);gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA,w,h,0,gl.RGBA,gl.UNSIGNED_BYTE,px);
 gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL,true);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MIN_FILTER,gl.LINEAR);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MAG_FILTER,gl.LINEAR);
 gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_S,gl.CLAMP_TO_EDGE);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_T,gl.CLAMP_TO_EDGE);return t};
D.idtex=(L)=>{if(!IDS[L.name])return;const px=D.read(L),c=IDS[L.name],q=new Uint8Array(px.length);for(let i=0;i<px.length;i+=4){const a=px[i+3];q[i]=Math.round(c[0]*a/255);q[i+1]=Math.round(c[1]*a/255);q[i+2]=Math.round(c[2]*a/255);q[i+3]=a}
 if(L.texId)gl.deleteTexture(L.texId);L.texId=D.mk(L.meta.w,L.meta.h,q)};
const b64=(u)=>{let s='';for(let i=0;i<u.length;i+=32768)s+=String.fromCharCode.apply(null,u.subarray(i,i+32768));return btoa(s)};
D.arm=p.layers.filter(L=>L.cfg.arm&&IDS[L.name]);
for(const L of D.arm){L.tex0=L.tex;D.idtex(L)}
D.art=()=>{const o={};for(const L of D.arm)if(L.cfg.arm.seg!=='hand')o[L.name]={x:L.meta.x,y:L.meta.y,w:L.meta.w,h:L.meta.h,b:b64(D.read(L))};return JSON.stringify(o)};
D.shot=(mode,box)=>{D.mode=mode;if(mode&&mode.id)for(const L of D.arm)L.tex=L.texId;
 const cc=p.clearColor,cw=p.canvas.width,ch=p.canvas.height,vw=p.view;p.clearColor=(mode&&mode.bg)||[1,0,1,1];p.view=box;p.canvas.width=box[2];p.canvas.height=box[3];p.render();const u=p.canvas.toDataURL('image/png');
 p.view=vw;p.canvas.width=cw;p.canvas.height=ch;p.clearColor=cc;for(const L of D.arm)L.tex=L.tex0;D.mode=null;return u};
const r2=(x)=>Math.round(x*100)/100;
D.vals=(sd,v)=>{const P=sd==='r'?'armR_':'armL_',o={};for(const k of ['shoulder','elbow','wrist','short','lift','front','cover','hand'])o[k]=v[P+k]||0;return o};
D.map=(S)=>D.items.map(([x,y,n])=>{const t=[0,0];p._deformPoint(x,y,p.byName[n].cfg,S,t);return [r2(t[0]),r2(t[1])]});
D.snap=(sides)=>{D.mode=null;D.log=[];p.render();const log=D.log;D.log=null;const S=p._frameState(),v=S.v,o={vals:{},alpha:{},pos:{},draws:log.filter(e=>p.byName[e[0]].cfg.arm)};
 let x0=1e9,y0=1e9,x1=-1e9,y1=-1e9;
 for(const L of D.arm){const c=L.cfg.arm;if(!sides.includes(c.side))continue;o.alpha[L.name]=+L.alpha.toFixed(3);if(L.alpha<=0)continue;
  for(let k=0;k<L.pos.length;k+=2){const x=L.pos[k],y=L.pos[k+1];if(x<x0)x0=x;if(x>x1)x1=x;if(y<y0)y0=y;if(y>y1)y1=y}
  if(c.seg!=='hand')o.pos[L.name]=Array.from(L.pos,r2)}
 for(const sd of sides)o.vals[sd]=D.vals(sd,v);
 o.pts=D.map(S);
 const box=[Math.floor(x0)-14,Math.floor(y0)-14,0,0];box[2]=Math.min(2000,Math.ceil(x1)+14-box[0]);box[3]=Math.min(2000,Math.ceil(y1)+14-box[1]);o.box=box;
 o.A=D.shot(null,box);o.B=D.shot({id:1},box);o.C=D.shot({id:1,armOnly:1},box);o.E=D.shot({id:1,armOnly:1,noRim:1},box);o.F=D.shot({id:1,armOnly:1,noRim:1,bg:[0,0,0,1]},box);o.G=D.shot({bodyOnly:1},box);o.semi={};
 for(const e of o.draws){const c=p.byName[e[0]].cfg.arm;if(e[1]>0.05&&e[1]<0.95&&sides.includes(c.side)&&!o.semi[e[0]])o.semi[e[0]]={a:e[1],H:D.shot({hide:e[0]},box),O:D.shot({solid:e[0]},box)}}
 return JSON.stringify(o)};
D.start=(kind,name,sd,pose)=>{const h=D.hum0||(D.hum0=p.rig.auto.human||{}),A=h.acts||{};
 p.rig.auto.human={...h,on:true,pose:{...(h.pose||{}),hold:[1e9,1e9]},gaze:{...(h.gaze||{}),camHold:[1e9,1e9]},acts:{...A,every:[1e9,1e9],yawn:{...(A.yawn||{}),rub:0}}};
 p.manual={};p.reset(7);p._swWrap=null;p.auto=true;p.lookAt(null);p.setExpression(null);      // 毎回、同じ種から始める(前の仕草の続きが混ざると、うその飛びが出る。_swWrap = 肘の回り方の数え直しの印は reset() が消さないので、ここで消す)
 for(let i=0;i<45;i++)p.update(1/30);if(kind==='act')p.playAct(name,sd,pose||undefined);else p.gesture(name)};
D.still=(kind,name,sd,pose)=>{const P=sd==='r'?'armR_':'armL_',bend=()=>Math.abs(p.values[P+'shoulder']||0)+Math.abs(p.values[P+'elbow']||0);
 D.start(kind,name,sd,pose);const B=[];for(let i=0;i<170;i++){p.update(1/30);B.push(bend())}const mx=Math.max(...B);let at=B.findIndex(b=>b>=0.98*mx)+4;      // 着いた姿 = 曲げがいちばん大きくなった所の 4 コマ後
 D.start(kind,name,sd,pose);for(let i=0;i<at;i++)p.update(1/30);const o=JSON.parse(D.snap([sd]));o.frame=at;return JSON.stringify(o)};
D.pts=()=>JSON.stringify(D.map(p._frameState()));
D.retex=(L,px)=>{const t=D.mk(L.meta.w,L.meta.h,px);L.tex0=t;L.tex=t;D.idtex(L)};
D.punch=(n,x,y,r)=>{const L=p.byName[n],px=D.read(L),w=L.meta.w;for(let j=-r;j<=r;j++)for(let i=-r;i<=r;i++){const X=Math.round(x-L.meta.x)+i,Y=Math.round(y-L.meta.y)+j;if(X>=0&&Y>=0&&X<w&&Y<L.meta.h)px.fill(0,(Y*w+X)*4,(Y*w+X)*4+4)}D.retex(L,px);return 1};
D.feather=(n,r)=>{const L=p.byName[n],w=L.meta.w,h=L.meta.h;let a=Float32Array.from(D.read(L)),b=new Float32Array(a.length);
 for(const [dx,dy] of [[1,0],[0,1]]){for(let y=0;y<h;y++)for(let x=0;x<w;x++)for(let c=0;c<4;c++){let t=0;for(let k=-r;k<=r;k++){const X=Math.min(w-1,Math.max(0,x+k*dx)),Y=Math.min(h-1,Math.max(0,y+k*dy));t+=a[(Y*w+X)*4+c]}b[(y*w+x)*4+c]=t/(2*r+1)}[a,b]=[b,a]}
 D.retex(L,Uint8Array.from(a,v=>Math.round(v)));return 1};
D.track=(kind,name,sd,pose,n,spike,idx)=>{const t2=[0,0];D.start(kind,name,sd,pose);const out=[],Ls=D.arm.filter(L=>L.cfg.arm.side===sd&&L.cfg.arm.seg!=='hand'&&!L.cfg.arm.hand);
 for(let i=0;i<n;i++){p.update(1/60);D.kick=spike&&i===spike[0]?spike[1]:0;const S=p._frameState(),v=D.vals(sd,S.v);out.push({v:[r2(v.shoulder),r2(v.elbow)],p:idx.map(i=>{const q=D.items[i];p._deformPoint(q[0],q[1],p.byName[q[2]].cfg,S,t2);return [r2(t2[0]),r2(t2[1])]}),a:Ls.map(L=>+D.la(L,S).toFixed(3))})}
 D.kick=0;return JSON.stringify({layers:Ls.map(L=>L.name),frames:out})};
D.gadd=(name,G)=>{(p.rig.gestures||(p.rig.gestures={}))[name]=G;if(p.gest)p.gest.G=p.rig.gestures;return 1};
D.gstep=(sd,n,idx,snap)=>{const t2=[0,0],out=[],Ls=D.arm.filter(L=>L.cfg.arm.side===sd&&L.cfg.arm.seg!=='hand'&&!L.cfg.arm.hand);
 for(let i=0;i<n;i++){p.update(1/60);const S=p._frameState(),v=D.vals(sd,S.v);out.push({v:[r2(v.shoulder),r2(v.elbow)],w:[r2(v.wrist),r2(v.short),r2(v.lift),v.hand],p:idx.map(i=>{const q=D.items[i];p._deformPoint(q[0],q[1],p.byName[q[2]].cfg,S,t2);return [r2(t2[0]),r2(t2[1])]}),a:Ls.map(L=>+D.la(L,S).toFixed(3))})}
 return JSON.stringify({layers:Ls.map(L=>L.name),frames:out,snap:snap?JSON.parse(D.snap([sd])):null})};
return 1})()"""


# ---------------------------------------------------------------- 絵と点の用意
def png(u):
    from PIL import Image
    return np.asarray(Image.open(io.BytesIO(base64.b64decode(u.split(',', 1)[1]))).convert('RGB')).astype(np.int16)


def is_blue(a):
    """袖の青い模様の色か(a = (..., 3) の RGB)"""
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    return (b > 130) & (b - r > 70) & (g > 70)


def sstep(a, b, x):
    t = 0 if x <= a else 1 if x >= b else (x - a) / (b - a)
    return t * t * (3 - 2 * t)


def at(T, V, t):
    return float(np.interp(t, T, V))


def short_lift(J, v):
    """意図して縮める量(runtime/arms.js の armPoint と同じ式。rig.json の値から): 前腕の縮み sh・上腕の縮み lf"""
    sh, lf = v.get('short', 0) or 0, v.get('lift', 0) or 0
    if J.get('shorten'):
        F = J['shorten'].get('from'); k = sstep(F[0], F[1], max(abs(v['shoulder']), abs(v['elbow']))) if F else 1
        sh += (J['shorten'].get('fore') or 0) * k; lf += (J['shorten'].get('upper') or 0) * k
    if J.get('bend'):
        e = abs(v['elbow']); sh = min(0.85, sh + at(J['bend']['angle'], J['bend']['short'], e)); lf = min(0.7, lf + at(J['bend']['angle'], J['bend']['lift'], e))
    return sh, lf


class Art:
    """腕のレイヤーの絵(パペットの中のテクスチャを読み戻した物 = その版の絵そのもの)"""
    def __init__(self, d):
        px = np.frombuffer(base64.b64decode(d['b']), np.uint8).reshape(d['h'], d['w'], 4).astype(np.float32)
        self.x, self.y, self.w, self.h = d['x'], d['y'], d['w'], d['h']
        self.a = px[..., 3]
        self.rgb = np.where(self.a[..., None] > 0, px[..., :3] * 255 / np.maximum(self.a[..., None], 1), 0)
        from scipy import ndimage as ndi
        self.blue = is_blue(self.rgb) & (self.a > 128)
        self.blue_near = ndi.binary_dilation(self.blue, iterations=4)

    def _at(self, m, x, y, fill=0):
        ix, iy = np.floor(np.asarray(x) - self.x).astype(int), np.floor(np.asarray(y) - self.y).astype(int)
        ok = (ix >= 0) & (iy >= 0) & (ix < self.w) & (iy < self.h)
        return np.where(ok, m[np.clip(iy, 0, self.h - 1), np.clip(ix, 0, self.w - 1)], fill)

    def alpha(self, x, y): return self._at(self.a, x, y)
    def bluen(self, x, y): return self._at(self.blue_near, x, y, False)

    def canvas(self, m, box):
        """絵の上の mask を、モデルの座標の箱 box = (x0, y0, x1, y1) の配列に置く"""
        out = np.zeros((box[3] - box[1], box[2] - box[0]), m.dtype)
        out[self.y - box[1]:self.y - box[1] + self.h, self.x - box[0]:self.x - box[0] + self.w] = m
        return out


def edges_along(art, c, n, reach=170):
    """点 c から ±n の向きへ進んで、絵が切れる所(下ろした姿の座標)の 2 点。絵が無ければ None"""
    out = []
    for sg in (-1, 1):
        last = None
        for t in range(0, reach):
            q = (c[0] + n[0] * t * sg, c[1] + n[1] * t * sg)
            if art.alpha(q[0], q[1]) >= 128: last = q
            elif last is not None and t > 6: break
        if last is None: return None
        out.append([float(last[0]), float(last[1])])
    return out


def build_items(rig, arts, order):
    """パペットに渡す点の一覧 [[x, y, レイヤー]] と、その中の場所の索引(側ごと)"""
    from scipy import ndimage as ndi
    items, IX = [], {}

    def add(pts, layer):
        i0 = len(items); items.extend([[float(x), float(y), layer] for x, y in pts]); return (i0, len(items))
    for sd in 'rl':
        up, fo = f'arm_upper-{sd}', f'arm_fore-{sd}'
        if up not in arts or fo not in arts or sd not in rig['arms']: continue
        J = rig['arms'][sd]; S, E, W = (np.float64(J[k]) for k in ('shoulder', 'elbow', 'wrist'))
        ix = {}
        ix['bu'] = add([S + (E - S) * i / 20 for i in range(21)], up)
        ix['bf'] = add([E + (W - E) * i / 20 for i in range(21)], fo)
        ix['j'] = add([S, E], up); ix['jf'] = add([E, W], fo)
        geo = {}
        for nm, a, b, layer in (('wu', S, E, up), ('wf', E, W, fo)):
            d = (b - a) / np.linalg.norm(b - a); n = np.float64([-d[1], d[0]]); ed = edges_along(arts[layer], (a + b) / 2, n)
            if ed: ix[nm] = add(ed, layer); geo[nm] = float(np.hypot(ed[1][0] - ed[0][0], ed[1][1] - ed[0][1]))
        # 代表点(コマごとの飛び): 肘・手首・袖口の両端・肘の内と外の縁
        d = (E - S) / np.linalg.norm(E - S); n = np.float64([-d[1], d[0]])
        ee = edges_along(arts[up], E - d * 12, n) or [list(E - n * 50), list(E + n * 50)]
        A = arts[fo]; row = int(min(max(W[1] - A.y, 0), A.h - 1)); xs = np.nonzero(A.a[row] > 128)[0]
        while len(xs) < 4 and row > 0: row -= 1; xs = np.nonzero(A.a[row] > 128)[0]
        cuff = [[A.x + float(xs.min()), A.y + row], [A.x + float(xs.max()), A.y + row]]
        ix['rep'] = add([E, W] + cuff, fo); ix['rep2'] = add(ee, up)
        # 袖口の端(9 輪郭の角で除く「本来の角」): 前腕側の袖の絵の、軸に沿っていちばん先 CUFF_END px の縁の点
        fd = (W - E) / np.linalg.norm(W - E); ys_, xs_ = np.nonzero((A.a >= 128) & ~ndi.binary_erosion(A.a >= 128))
        ax_ = (xs_ + A.x - E[0]) * fd[0] + (ys_ + A.y - E[1]) * fd[1]; kk = np.nonzero(ax_ >= ax_.max() - CUFF_END)[0]
        if len(kk) > 60: kk = kk[np.linspace(0, len(kk) - 1, 60).astype(int)]
        ix['cuff'] = add(np.c_[xs_[kk] + A.x + 0.5, ys_[kk] + A.y + 0.5], fo)
        # 継ぎ目: 上腕側と前腕側の絵が重なる所の、上に重なる側の絵の縁から 3px 以内
        top, bot = (fo, up) if order[fo] > order[up] else (up, fo)
        box = (min(arts[up].x, arts[fo].x), min(arts[up].y, arts[fo].y), max(arts[up].x + arts[up].w, arts[fo].x + arts[fo].w), max(arts[up].y + arts[up].h, arts[fo].y + arts[fo].h))
        at_, ab_ = arts[top].canvas(arts[top].a, box) >= 128, arts[bot].canvas(arts[bot].a, box) >= 128
        band = at_ & ab_ & (ndi.distance_transform_edt(at_) <= 3)
        ys, xs = np.nonzero(band)
        if len(ys) > 500: k = np.linspace(0, len(ys) - 1, 500).astype(int); ys, xs = ys[k], xs[k]
        P = np.c_[xs + box[0] + 0.5, ys + box[1] + 0.5]
        ix['st'] = add(P, top); ix['sb'] = add(P, bot)
        geo['seam'] = P; geo['seam_blue'] = arts[top].bluen(P[:, 0], P[:, 1]) | arts[bot].bluen(P[:, 0], P[:, 1]) if len(P) else np.zeros(0, bool)
        geo['top'], geo['bot'] = top, bot
        IX[sd] = (ix, geo)
    return items, IX


# ---------------------------------------------------------------- 1 つの姿を測る
def tri_stats(rest, pos):
    """網(ny, nx, 2)の三角形ごとの: 下ろした姿の重心・今の重心・変形の行列 J(2×2)"""
    A, B, C, D = rest[:-1, :-1], rest[:-1, 1:], rest[1:, :-1], rest[1:, 1:]
    a, b, c, d = pos[:-1, :-1], pos[:-1, 1:], pos[1:, :-1], pos[1:, 1:]
    out = []
    for (R0, R1, R2), (P0, P1, P2) in (((A, B, C), (a, b, c)), ((B, D, C), (b, d, c))):
        Rm = np.stack([R1 - R0, R2 - R0], -1).reshape(-1, 2, 2); Pm = np.stack([P1 - P0, P2 - P0], -1).reshape(-1, 2, 2)
        ok = np.abs(np.linalg.det(Rm)) > 1e-6
        Jm = np.zeros_like(Pm); Jm[ok] = Pm[ok] @ np.linalg.inv(Rm[ok])
        out.append((((R0 + R1 + R2) / 3).reshape(-1, 2)[ok], ((P0 + P1 + P2) / 3).reshape(-1, 2)[ok], Jm[ok]))
    return tuple(np.concatenate([o[i] for o in out]) for i in range(3))


def labels(img, ids):
    """色分けの絵 → 画素ごとの札(−1 = 背景のマゼンタ・−2 = どれでもない・0〜 = ids の番目)"""
    lab = np.full(img.shape[:2], -2, np.int16)
    lab[np.abs(img - np.int16(MAGENTA)).max(-1) <= 2] = -1
    for i, c in enumerate(ids): lab[np.abs(img - np.int16(c)).max(-1) <= 2] = i
    return lab


def measure(o, sd, rig, arts, IX, names, idc, base=None):
    """1 つの姿(D.snap の返事 o)の、側 sd の数字。返す値 = { 項目: (値, どこ) }"""
    from scipy import ndimage as ndi
    J = rig['arms'][sd]; v = o['vals'][sd]; ix, geo = IX[sd]; P = np.float64(o['pts']); box = o['box']; org = np.float64(box[:2])
    S, E, W = (np.float64(J[k]) for k in ('shoulder', 'elbow', 'wrist'))
    A, B, C = o['A'], o['B'], o['C']; H_, W_ = B.shape[:2]
    lab = labels(B, [idc[n] for n in names]); labC = labels(C, [idc[n] for n in names]); labE = labels(o['E'], [idc[n] for n in names])
    nid = {n: i for i, n in enumerate(names)}
    sh, lf = short_lift(J, v)
    fu, gu = (W - E) / np.linalg.norm(W - E), (E - S) / np.linalg.norm(E - S)
    R = {}

    def pick(m, q):
        x, y = np.round(q[:, 0] - org[0]).astype(int), np.round(q[:, 1] - org[1]).astype(int)
        ok = (x >= 0) & (y >= 0) & (x < W_) & (y < H_)
        return np.where(ok, m[np.clip(y, 0, H_ - 1), np.clip(x, 0, W_ - 1)], -9)

    # 1 骨のまっすぐさ(base = 同じ肩で肘 0 の姿の点。袖の形の分 = 肩を上げた時の袖のたるみ、を引くため)
    Bl = J.get('blend') or {}
    for nm, key, L0, lo, hi in (('上腕', 'bu', np.linalg.norm(E - S), Bl.get('shoulder', 0), np.linalg.norm(E - S) - Bl.get('elbow', 0)), ('前腕', 'bf', np.linalg.norm(W - E), Bl.get('elbow', 0), 1e9)):
        t = np.linspace(0, L0, 21); k = np.nonzero((t >= lo) & (t <= hi))[0]
        if len(k) < 3: continue

        def prof(Q):
            q = Q[ix[key][0]:ix[key][1]]; a, b = q[k[0]], q[k[-1]]; d = (b - a) / max(1e-6, np.linalg.norm(b - a)); return (q[k] - a) @ np.float64([-d[1], d[0]])
        dev = prof(P)
        R[f'1 骨+袖の形 {nm}'] = (float(np.abs(dev).max()), f"線の上 {t[k[int(np.abs(dev).argmax())]]:.0f}px の所")
        if base is not None:
            net = np.abs(dev - prof(base)); R[f'1 骨 {nm}'] = (float(net.max()), f"線の上 {t[k[int(net.argmax())]]:.0f}px の所")
    # 2・3 網
    worst = {'resid': (0, ''), 'ratio': (0, ''), 'flip': (0, '')}; melt = []
    for n in names:
        if n not in o['pos'] or n not in arts or rig['layers'][n]['arm'].get('side') != sd: continue
        if (o['alpha'].get(n) or 0) < 0.5: continue
        r = np.float64(arts_rest(o, n)); nx = len(np.unique(np.round(r[:, 0], 2))); rest = r.reshape(-1, nx, 2); pos = np.float64(o['pos'][n]).reshape(-1, nx, 2)
        cr, cp, Jm = tri_stats(rest, pos)
        on = (arts[n].alpha(cr[:, 0], cr[:, 1]) >= 128) & (pick(lab, cp) == nid[n])
        if not on.any(): continue
        cr, cp, Jm = cr[on], cp[on], Jm[on]
        af = (cr - E) @ fu; fore_side = af > 0
        au = (cr - S) @ gu
        Ei = np.tile(np.eye(2), (len(cr), 1, 1))
        if sh: Ei[fore_side] += (1 / (1 - sh) - 1) * np.outer(fu, fu)
        if lf: m = ~fore_side & (au > 0); Ei[m] += (1 / (1 - lf) - 1) * np.outer(gu, gu)
        M = Jm @ Ei; det = np.linalg.det(M); sv = np.linalg.svd(M, compute_uv=False); s1, s2 = sv[:, 0], np.maximum(sv[:, 1], 1e-3)
        ratio = s1 / s2; res = np.maximum(np.abs(s1 - 1), np.abs(s2 - 1))
        outj = (np.linalg.norm(cr - S, axis=1) > 1.3 * J.get('shoulderR', 56)) & (np.linalg.norm(cr - E, axis=1) > 1.3 * J.get('elbowR', 62))
        where = lambda i: f"{n} ({cr[i, 0]:.0f},{cr[i, 1]:.0f})"
        if outj.any():
            i = np.nonzero(outj)[0][int(res[outj].argmax())]
            if res[i] > worst['resid'][0]: worst['resid'] = (float(res[i]), where(i))
        i = int(ratio.argmax())
        if ratio[i] > worst['ratio'][0]: worst['ratio'] = (float(ratio[i]), where(i))
        nf = int((det < 0).sum())
        if nf: worst['flip'] = (worst['flip'][0] + nf, (worst['flip'][1] + ' ' if worst['flip'][1] else '') + f"{n} {nf} 個({cr[det < 0][0][0]:.0f},{cr[det < 0][0][1]:.0f} など)")
        near = (np.linalg.norm(cr - E, axis=1) <= 120) & arts[n].bluen(cr[:, 0], cr[:, 1])
        if near.any(): melt.append((ratio[near], cr[near], n))
    R['2 円の外の伸び縮み'] = worst['resid']; R['2 伸びの比(知らせ)'] = worst['ratio']; R['2 裏返り'] = worst['flip']
    if melt:
        allr = np.concatenate([m[0] for m in melt]); k = max(melt, key=lambda m: m[0].max()); i = int(k[0].argmax())
        R['3 模様の溶け'] = (float(np.percentile(allr, 95)), f"肘のまわりの模様の三角形 {len(allr)} 個の 95%。最大 {allr.max():.1f} = {k[2]} ({k[1][i, 0]:.0f},{k[1][i, 1]:.0f})")
    else:
        R['3 模様の溶け'] = (0.0, '肘のまわりに見えている模様なし')
    # 4 継ぎ目
    qt, qb = P[ix['st'][0]:ix['st'][1]], P[ix['sb'][0]:ix['sb'][1]]
    if len(qt) and (o['alpha'].get(geo['top']) or 0) >= 0.5 and (o['alpha'].get(geo['bot']) or 0) >= 0.5:
        it, ib = nid[geo['top']], nid[geo['bot']]
        mt, mb = ndi.binary_dilation(lab == it, iterations=3), ndi.binary_dilation(lab == ib, iterations=3)
        vis = (pick(mt, qt) == 1) & (pick(mb, qt) == 1) & geo['seam_blue']
        d = np.linalg.norm(qt - qb, axis=1)
        if vis.any():
            i = np.nonzero(vis)[0][int(d[vis].argmax())]
            R['4 継ぎ目の食い違い'] = (float(d[i]), f"{geo['top']} の縁 ({geo['seam'][i][0]:.0f},{geo['seam'][i][1]:.0f})・見えている縁の点 {int(vis.sum())} 個")
        else: R['4 継ぎ目の食い違い'] = (0.0, '見えている模様の縁なし')
    else: R['4 継ぎ目の食い違い'] = (0.0, '重なりなし')
    # 5 穴・すき間
    side_ids = [i for i, n in enumerate(names) if rig['layers'][n]['arm'].get('side') == sd]
    hand_ids = [i for i in side_ids if rig['layers'][names[i]]['arm'].get('seg') == 'hand']
    solid = lambda ids: np.isin(labC, ids) | ((labC == -2) & ndi.binary_dilation(np.isin(labC, ids), iterations=2))
    # 胴と腕だけを描いた絵 G で見る(後ろ髪が見えても、袖の穴・すき間は穴。前の髪が囲む地は数えない)。上掛けの絵(縁取り)が薄くかぶっても拾えるように、マゼンタ寄りの色まで
    G = o['G']; mag = (G[..., 0] > 190) & (G[..., 2] > 190) & (G[..., 1] < 70)
    # 輪郭の縁の 3px(背景と混ざった色)は数えない。手の絵の中(指の間)のすき間も数えない
    hole = ndi.binary_erosion(ndi.binary_fill_holes(solid(side_ids)), iterations=3) & mag & ~ndi.binary_fill_holes(solid(hand_ids))
    hy, hx = np.nonzero(hole)
    R['5 腕の中の穴'] = (int(hole.sum()), f"画面の ({hx.mean() + org[0]:.0f},{hy.mean() + org[1]:.0f}) のあたり" if len(hx) else '')
    sp = S - org; YY, XX = np.mgrid[0:H_, 0:W_]      # 肩の点は rig.json の場所そのまま(袖の変形で写すと、袖の形の分だけ上へずれる)
    gap = ndi.binary_fill_holes(~mag) & mag & (np.hypot(XX - sp[0], YY - sp[1]) <= J.get('shoulderR', 56))
    # 前腕や手が肩の近くへ来て囲んだ地(曲げた腕の輪の中)は、つなぎ目のすき間ではない: まわり 3px に上腕の袖以外の腕の絵があるかたまりは外す
    far_ids = [i for i in side_ids if 'upper' not in names[i]]
    cl, ncomp = ndi.label(gap)
    for c in range(1, ncomp + 1):
        comp = cl == c
        if np.isin(labC[ndi.binary_dilation(comp, iterations=3) & ~comp], far_ids).any(): gap[comp] = False
    gy, gx = np.nonzero(gap)
    R['5 肩のつなぎ目のすき間'] = (int(gap.sum()), f"画面の ({gx.mean() + org[0]:.0f},{gy.mean() + org[1]:.0f}) のあたり" if len(gx) else '')
    # 5b 輪郭のにじみ: 腕だけ(肘の角度で出し入れする上掛けの絵 arm.rim は除く。元からぼかした絵なので)を、背景マゼンタと黒で描いた 2 枚の差 = 腕の濃さ。
    # 濃さ 0.1〜0.9 の帯(輪郭の半透明の所)の太さ。肘から 1.6 × elbowR の中
    ep = P[ix['jf'][0]] - org
    cov = 1 - ((o['E'][..., 0] - o['F'][..., 0]) + (o['E'][..., 2] - o['F'][..., 2])) / 510.0
    mixed = (cov > 0.1) & (cov < 0.9) & (np.hypot(XX - ep[0], YY - ep[1]) <= 1.6 * J.get('elbowR', 62))
    if mixed.any():
        dt = ndi.distance_transform_edt(mixed); i = np.unravel_index(int(dt.argmax()), dt.shape)
        R['5b 輪郭のにじみ'] = (float(dt.max() * 2 - 1), f"画面の ({i[1] + org[0]:.0f},{i[0] + org[1]:.0f})")
    else: R['5b 輪郭のにじみ'] = (0.0, '')
    # 6 半透明の重なり
    tot, txt = 0, []
    for n, e in o['semi'].items():
        if rig['layers'][n]['arm'].get('side') != sd: continue
        Hh, Oo = e['H'], e['O']
        foot = np.abs(Hh - Oo).max(-1) > 24
        ghost = ndi.binary_opening(foot & (is_blue(Hh) ^ is_blue(Oo)), structure=np.ones((2, 2), bool))
        k = int(ghost.sum()); tot += k
        if k: gy, gx = np.nonzero(ghost); txt.append(f"{n}(濃さ {e['a']})が {k}px・画面の ({gx.mean() + org[0]:.0f},{gy.mean() + org[1]:.0f}) のあたり")
        else: txt.append(f"{n}(濃さ {e['a']})0px")
    R['6 半透明の重なり'] = (tot, '・'.join(txt))
    # 7 長さ・太さ(「+袖の形」= 下ろした姿との比。無印 = 同じ肩で肘 0 の姿との比 = 肘を曲げた分だけ)
    def lens(Q): return np.linalg.norm(Q[ix['j'][0] + 1] - Q[ix['j'][0]]), np.linalg.norm(Q[ix['jf'][0] + 1] - Q[ix['jf'][0]])
    lu, lf_ = lens(P); eu, ef = np.linalg.norm(E - S) * (1 - lf), np.linalg.norm(W - E) * (1 - sh)
    R['7 長さ+袖の形 上腕'] = (float((lu / eu - 1) * 100), f"意図した縮み {lf:.2f} を引いた残り"); R['7 長さ+袖の形 前腕'] = (float((lf_ / ef - 1) * 100), f"意図した縮み {sh:.2f} を引いた残り")
    if base is not None:
        sh0, lf0 = short_lift(J, {**v, 'elbow': 0}); bu, bf = lens(base)
        R['7 長さ 上腕'] = (float(((lu / eu) / (bu / (np.linalg.norm(E - S) * (1 - lf0))) - 1) * 100), '同じ肩・肘 0 の姿との比'); R['7 長さ 前腕'] = (float(((lf_ / ef) / (bf / (np.linalg.norm(W - E) * (1 - sh0))) - 1) * 100), '同じ肩・肘 0 の姿との比')
    for nm, key in (('上腕', 'wu'), ('前腕', 'wf')):
        if key in ix:
            wd = lambda Q: np.linalg.norm(Q[ix[key][0] + 1] - Q[ix[key][0]])
            R[f'7 太さ+袖の形 {nm}'] = (float((wd(P) / geo[key] - 1) * 100), f"下ろした姿 {geo[key]:.0f}px")
            if base is not None: R[f'7 太さ {nm}'] = (float((wd(P) / wd(base) - 1) * 100), '同じ肩・肘 0 の姿との比')
    # 9 輪郭の角: 円の中で絵が占める割合 → 曲がり(度)。腕だけの形・胴 + 腕の形
    r = CORNER_R; yy, xx = np.mgrid[-r:r + 1, -r:r + 1]; K = (xx * xx + yy * yy <= r * r).astype(np.float32); N = K.sum()

    def turn_of(sil):
        frac = ndi.correlate(sil.astype(np.float32), K, mode='constant') / N - (2 * r + 1) / (2 * N)      # 輪郭の内側の画素で測るので、自分の行の半分を引く(まっすぐな縁で 0.5)
        return 180 - 360 * frac, sil & ~ndi.binary_erosion(sil)
    armS = ndi.binary_fill_holes(ndi.binary_closing(np.pad(solid(side_ids), 3), iterations=3))[3:-3, 3:-3]; handS = solid(hand_ids)      # 中の継ぎ目・小さい穴は輪郭に数えない(穴は 5 で見る)
    seen_arm = ndi.binary_dilation(np.isin(lab, side_ids), iterations=2)                         # 画面で見えている腕
    excl = ndi.binary_dilation(handS, iterations=r + 3)                                          # 手(指先・手首)
    cq = P[ix['cuff'][0]:ix['cuff'][1]] - org                                                    # 袖口の端
    cm = np.zeros((H_, W_), bool); cx, cy = np.round(cq[:, 0]).astype(int), np.round(cq[:, 1]).astype(int); okc = (cx >= 0) & (cy >= 0) & (cx < W_) & (cy < H_); cm[cy[okc], cx[okc]] = True
    excl |= ndi.binary_dilation(cm, iterations=r + 4)
    marks = []

    def put(name, turn, sel):
        for nm, sg in ((' 外向き', 1), (' 内向き', -1)):
            if sel.any():
                tv = np.where(sel, turn * sg, -999); i = np.unravel_index(int(tv.argmax()), tv.shape); val = max(0.0, float(tv[i]))
                li = lab[i]; who = names[li] if li >= 0 else '胴の側'
                R[name + nm] = (val, f"画面の ({i[1] + org[0]:.0f},{i[0] + org[1]:.0f})・{who}")
                marks.append((name + nm, val, float(i[1] + org[0]), float(i[0] + org[1])))
            else: R[name + nm] = (0.0, '見えている輪郭なし')
    turn, edge = turn_of(armS)
    put('9 輪郭の角 腕', turn, edge & seen_arm & ~excl)
    # 輪郭の荒れ(段・ギザギザ): 小さい円(半径 ROUGH_R)で見た曲がりが ROUGH_DEG 度を超える輪郭の長さ px。肘の角 1 つは数 px・階段になった縁は数十 px
    r2_ = ROUGH_R; y2, x2 = np.mgrid[-r2_:r2_ + 1, -r2_:r2_ + 1]; K2 = (x2 * x2 + y2 * y2 <= r2_ * r2_).astype(np.float32); N2 = K2.sum()
    t2 = 180 - 360 * (ndi.correlate(armS.astype(np.float32), K2, mode='constant') / N2 - (2 * r2_ + 1) / (2 * N2))
    rough = edge & seen_arm & ~excl & (np.abs(t2) > ROUGH_DEG); ry, rx = np.nonzero(rough)
    R['9 輪郭の荒れ 腕'] = (int(rough.sum()), f"画面の ({rx.mean() + org[0]:.0f},{ry.mean() + org[1]:.0f}) のあたり" if len(rx) else '')
    if len(rx): marks.append(('9 輪郭の荒れ 腕', int(rough.sum()), float(rx.mean() + org[0]), float(ry.mean() + org[1])))
    o.setdefault('_rough', {})[sd] = np.c_[rx + org[0], ry + org[1]]
    U = ~mag; turnU, edgeU = turn_of(U)
    seenU = ndi.binary_dilation(np.abs(A - G).max(-1) <= 24, iterations=1) & ndi.binary_dilation(~U & (np.abs(A - np.int16(MAGENTA)).max(-1) <= 40), iterations=2)      # 胴 + 腕の絵がそのまま見えていて、外は地のまま(髪がかぶっていない)
    put('9 輪郭の角 つなぎ目', turnU, edgeU & seenU & ~excl & ndi.binary_dilation(armS, iterations=6))
    o.setdefault('_marks', {})[sd] = marks
    return R


def arts_rest(o, n):
    return o['_rest'][n]


# 項目 → 合格の線の名前(None = 知らせだけ。合否にしない)
CHECKS = {
    '1 骨 上腕': 'bone', '1 骨 前腕': 'bone', '1 骨+袖の形 上腕': 'boneabs', '1 骨+袖の形 前腕': 'boneabs',
    '2 円の外の伸び縮み': 'resid', '2 伸びの比(知らせ)': None, '2 裏返り': 'flip', '3 模様の溶け': 'melt',
    '4 継ぎ目の食い違い': 'seam', '5 腕の中の穴': 'hole', '5 肩のつなぎ目のすき間': 'gap', '5b 輪郭のにじみ': 'blur', '6 半透明の重なり': 'semi',
    '7 長さ 上腕': 'len', '7 長さ 前腕': 'len', '7 長さ+袖の形 上腕': 'lenabs', '7 長さ+袖の形 前腕': 'lenabs',
    '7 太さ 上腕': 'wid', '7 太さ 前腕': 'wid', '7 太さ+袖の形 上腕': 'widabs', '7 太さ+袖の形 前腕': 'widabs',
    '9 輪郭の角 腕 外向き': 'corner', '9 輪郭の角 腕 内向き': 'dent', '9 輪郭の角 つなぎ目 外向き': 'cornerj', '9 輪郭の角 つなぎ目 内向き': 'dentj', '9 輪郭の荒れ 腕': 'rough',
}
UNIT = {'bone': 'px', 'boneabs': 'px', 'resid': '', 'flip': '個', 'melt': '', 'seam': 'px', 'hole': 'px', 'gap': 'px', 'blur': 'px', 'semi': 'px', 'len': '%', 'lenabs': '%', 'wid': '%', 'widabs': '%', 'jump': 'px', 'ajump': '回', 'corner': '度', 'dent': '度', 'cornerj': '度', 'dentj': '度', 'rough': 'px'}


def jumps(tr):
    """コマごとの飛び: 代表点の 1 コマの動きが、前後のコマの平均の 3 倍を超える回数と最大 px・袖のレイヤーの濃さが 1 コマで 0.5 以上変わる回数"""
    F = tr['frames']
    X = np.float64([f['p'] for f in F])          # (コマ, 点, 2)
    d = np.linalg.norm(np.diff(X, axis=0), axis=2)                  # (コマ − 1, 点)
    n, worst, at_ = 0, 0.0, None
    for t in range(2, len(d) - 2):
        nb = np.median(np.stack([d[t - 2], d[t - 1], d[t + 1], d[t + 2]]), axis=0)      # 前後 2 コマずつの真ん中の値(1 コマだけ飛んで戻る時は、行きと帰りの 2 コマが続けて大きいので、隣 1 コマずつの平均では拾えない)
        hit = (d[t] > 3 * nb) & (d[t] > LIM['jump'][0])
        if hit.any():
            n += 1
            if d[t][hit].max() > worst: worst, at_ = float(d[t][hit].max()), t + 1
    Aa = np.float64([f['a'] for f in F]); da = np.abs(np.diff(Aa, axis=0)) if Aa.size else np.zeros((0, 0))
    na = int((da >= 0.5).sum()); la = ''
    if na: t, k = np.argwhere(da >= 0.5)[0]; la = f"{tr['layers'][k]} が {t + 1} コマ目に {Aa[t, k]:.2f} → {Aa[t + 1, k]:.2f}"
    return n, worst, at_, na, la


# ---------------------------------------------------------------- 流す
def acts_of(rig):
    """(種類, 仕草の名前, 腕の姿の名前, 側の一覧)"""
    P = (rig.get('armFx') or {}).get('poses') or {}; HA = ((rig.get('auto') or {}).get('human') or {}).get('acts') or {}
    out = []
    for k in ('yawn', 'think', 'shy', 'gasp'):
        if k in P and (HA.get(k) or {}).get('hand'): out.append(('act', k, None, ['r', 'l']))
    if (HA.get('rubEye') or {}).get('hand'):
        rubs = [k for k in P if k.startswith('rub') and k != 'rub']
        out += [('act', 'rubEye', k, ['r', 'l']) for k in rubs] or ([('act', 'rubEye', None, ['r', 'l'])] if 'rub' in P else [])
    for g, G in (rig.get('gestures') or {}).items():
        sides = sorted({('r' if k.startswith('armR_') else 'l') for _, vals in G['keys'] for k in vals if k.startswith('arm')})
        out.append(('gesture', g, None, sides))
    return out


async def session(pg, rev, key=KEY):
    """パペットを作って、色分けの絵・点の一覧を用意する。返す値 = (rig, arts, IX, names, idc)"""
    root, M = kf_cdp.ROOT, kf_cdp.MODEL
    rd = (lambda f: json.loads(kf_cdp.git_show(rev, M + f))) if rev else (lambda f: json.loads((root / M / f).read_text()))
    rig, mj = rd('rig.json'), rd('model.json')
    if not rig.get('arms'): return None
    await pg.puppet(key, rev, seed=7)
    await pg.pose(key, {})
    have = set(await pg.ev(f"window.__kfq[{json.dumps(key)}].layers.map(L=>L.name)"))
    idc = {n: id_color(n, c['arm']) for n, c in rig['layers'].items() if c.get('arm') and n in have}
    await pg.ev(SETUP.replace('__KEY__', json.dumps(key)).replace('__IDS__', json.dumps(idc)))
    arts = {n: Art(d) for n, d in json.loads(await pg.ev(f"window.__kfq[{json.dumps(key)}].__dfm.art()")).items()}
    order = {l['name']: i for i, l in enumerate(mj['layers'])}
    names = [n for n in idc if rig['layers'][n]['arm'].get('seg') != 'hand']
    hands = [n for n in idc if n not in names]
    items, IX = build_items(rig, arts, order)
    await pg.ev(f"(()=>{{window.__kfq[{json.dumps(key)}].__dfm.items={json.dumps(items)};return 1}})()")
    rest = json.loads(await pg.ev(f"JSON.stringify(Object.fromEntries(window.__kfq[{json.dumps(key)}].__dfm.arm.filter(L=>L.cfg.arm.seg!=='hand').map(L=>[L.name,Array.from(L.rest)])))"))
    rest = {n: np.float64(v).reshape(-1, 2) for n, v in rest.items()}
    return rig, arts, IX, names + hands, idc, rest


def decode(raw, rest):
    o = json.loads(raw)
    for k in 'ABCEFG': o[k] = png(o[k])
    for e in o['semi'].values(): e['H'], e['O'] = png(e['H']), png(e['O'])
    o['_rest'] = rest
    return o


async def run_poses(pg, ctx, a, key=KEY, grid=None, acts=True, debug=None):
    """姿の組を全部測る。返す値 = [(姿の名前, 側, { 項目: (値, どこ) })]"""
    rig, arts, IX, names, idc, rest = ctx; rows = []
    Dj = f"window.__kfq[{json.dumps(key)}].__dfm"
    sides = [s for s in 'rl' if s in IX]

    def dbg(name, o):
        if debug:
            from PIL import Image
            os.makedirs(debug, exist_ok=True)
            for k in 'ABCEG': Image.fromarray(o[k].astype(np.uint8)).save(os.path.join(debug, f"{name}_{k}.png"))
    bases = {}
    for s_, e_ in (grid if grid is not None else [(s, e) for s in SH for e in EL]):
        P = {}
        for sd in sides: P['arm' + sd.upper() + '_shoulder'] = s_; P['arm' + sd.upper() + '_elbow'] = 0
        if s_ not in bases:
            await pg.pose(key, P); bases[s_] = np.float64(json.loads(await pg.ev(f"{Dj}.pts()")))
        for sd in sides: P['arm' + sd.upper() + '_elbow'] = e_
        await pg.pose(key, P)
        o = decode(await pg.ev(f"{Dj}.snap({json.dumps(sides)})"), rest); dbg(f"s{s_}_e{e_}", o)
        for sd in sides: rows.append((f"肩 {s_} 肘 {e_}", sd, measure(o, sd, rig, arts, IX, names, idc, bases[s_])))
    if acts:
        for kind, name, pose, sds in acts_of(rig):
            if kind != 'act': continue
            for sd in sds:
                if sd not in IX: continue
                await pg.pose(key, {})
                o = decode(await pg.ev(f"{Dj}.still('act',{json.dumps(name)},{json.dumps(sd)},{json.dumps(pose)})"), rest); dbg(f"{name}_{pose}_{sd}", o)
                v = o['vals'][sd]
                rows.append((f"仕草 {name}{'/' + pose if pose else ''}({o['frame']} コマ目・肩 {v['shoulder']:.0f} 肘 {v['elbow']:.0f})", sd, measure(o, sd, rig, arts, IX, names, idc)))
    return rows


async def run_tracks(pg, ctx, key=KEY, spike=None, only=None):
    """仕草を 60fps で進めて、コマごとの飛びを測る。返す値 = [(仕草, 側, 飛びの回数, 最大 px, コマ, 濃さの飛びの回数, どのレイヤー)]"""
    rig, arts, IX, names, idc, rest = ctx; out = []
    Dj = f"window.__kfq[{json.dumps(key)}].__dfm"
    for kind, name, pose, sds in acts_of(rig):
        if only and name not in only: continue
        n = 360 if kind == 'act' else int(rig['gestures'][name]['keys'][-1][0] * 60) + 40
        for sd in sds:
            if sd not in IX: continue
            await pg.pose(key, {})
            tr = json.loads(await pg.ev(f"{Dj}.track({json.dumps(kind)},{json.dumps(name)},{json.dumps(sd)},{json.dumps(pose)},{n},{json.dumps(spike)},{json.dumps(list(range(*IX[sd][0]['rep'])) + list(range(*IX[sd][0]['rep2'])))})"))
            out.append((f"{name}{'/' + pose if pose else ''}", sd) + jumps(tr))
    await pg.pose(key, {})
    return out


def judge(rows, tracks, show_all=False, quiet=False):
    """合格の線と比べて、外れの行を出す。返す値 = (外れの数, 外れた項目の名前の集合)"""
    bad, kinds = 0, set()
    for pose, sd, R in rows:
        for k, (val, where) in R.items():
            if CHECKS[k] is None:
                if show_all and not quiet: print(f"   {k} {sd} {pose}: {val:.2f}{' ' + where if where else ''}")
                continue
            lim = LIM[CHECKS[k]][0]; ok = abs(val) <= lim
            if not ok: bad += 1; kinds.add(k.split(' ')[0])
            if (show_all or not ok) and not quiet:
                print(('   ' if ok else '外れ ') + f"{k} {sd} {pose}: {val:.2f}{UNIT[CHECKS[k]]}(線 {lim}){' ' + where if where else ''}")
    for name, sd, n, worst, at_, na, la in tracks:
        ok1, ok2 = n == 0, na <= LIM['ajump'][0]
        if not ok1: bad += 1; kinds.add('8')
        if not ok2: bad += 1; kinds.add('8')
        if (show_all or not ok1) and not quiet: print(('   ' if ok1 else '外れ ') + f"8 コマごとの飛び {sd} {name}: {n} 回・最大 {worst:.1f}px{f'({at_} コマ目)' if at_ else ''}(線: {LIM['jump'][0]}px を超えて、前後 2 コマずつの真ん中の値の 3 倍)")
        if (show_all or not ok2) and not quiet: print(('   ' if ok2 else '外れ ') + f"8 濃さの飛び {sd} {name}: {na} 回(線 {LIM['ajump'][0]} 回){' ' + la if la else ''}")
    return bad, kinds


# わざと壊す(selftest): (項目, 壊し方の説明, パペットの中で流す JS, 見る姿 [肩, 肘] か 仕草, 見る項目の名前)
BREAKS = [
    ('1', '肘の曲げの幅 blend.elbow を 78 → 300(前腕が弧になる)', "p.rig.arms.r.blend.elbow=300", [(0, 45)], '1 骨 前腕'),
    ('2', '前腕を式に無い量で伸ばす(shorten.fore = −1.5)', "p.rig.arms.r.shorten={upper:0,fore:-1.5}", [(0, 45)], '2 円の外の伸び縮み'),
    ('2', '肘を曲げた時、前腕を軸で左右に裏返す(変形の関数にかぶせる)', "(()=>{const dp=p._deformPoint.bind(p),J=p.rig.arms.r,ex=J.elbow[0],ey=J.elbow[1],fl=Math.hypot(J.wrist[0]-ex,J.wrist[1]-ey),ux=(J.wrist[0]-ex)/fl,uy=(J.wrist[1]-ey)/fl;p._deformPoint=(x,y,c,S,out)=>{if(c.arm&&c.arm.side==='r'&&c.arm.seg!=='hand'&&Math.abs(S.v.armR_elbow)>1){const a=(x-ex)*ux+(y-ey)*uy;if(a>40){const n=(x-ex)*-uy+(y-ey)*ux;x+=uy*n*2;y-=ux*n*2}}return dp(x,y,c,S,out)}})()", [(0, 45)], '2 裏返り'),
    ('3', '肘を曲げた時、肘から先 110px の幅を 1/5 に細める(模様がつぶれる。変形の関数にかぶせる)', "(()=>{const dp=p._deformPoint.bind(p),J=p.rig.arms.r,ex=J.elbow[0],ey=J.elbow[1],fl=Math.hypot(J.wrist[0]-ex,J.wrist[1]-ey),ux=(J.wrist[0]-ex)/fl,uy=(J.wrist[1]-ey)/fl;p._deformPoint=(x,y,c,S,out)=>{if(c.arm&&c.arm.side==='r'&&c.arm.seg!=='hand'&&Math.abs(S.v.armR_elbow)>1){const a=(x-ex)*ux+(y-ey)*uy;if(a>0&&a<110){const n=(x-ex)*-uy+(y-ey)*ux;x+=uy*n*0.8;y-=ux*n*0.8}}return dp(x,y,c,S,out)}})()", [(0, 45)], '3 模様の溶け'),
    ('4', '肘を曲げた時、前腕側の袖だけ 30px 横へずらす(上腕側の袖と模様が食い違う。変形の関数にかぶせる)',
     "(()=>{const dp=p._deformPoint.bind(p),F=p.byName['arm_fore-r'].cfg;p._deformPoint=(x,y,c,S,out)=>{const r=dp(x,y,c,S,out);if(c===F&&Math.abs(S.v.armR_elbow)>1)out[0]+=30;return r}})()", [(0, 45), (45, 45), (90, 45), (45, 90)], '4 継ぎ目の食い違い'),
    ('5', '前腕の袖の絵の真ん中に 25px 角の穴を開ける', "(()=>{const J=p.rig.arms.r;D.punch('arm_fore-r',(J.elbow[0]+J.wrist[0])/2,(J.elbow[1]+J.wrist[1])/2,12)})()", [(0, 90)], '5 腕の中の穴'),
    ('5', '肩の点の 20px 先で、上腕の袖と胴の絵の両方に 25px 角の穴を開ける(腕と胴の間が抜ける)',
     "(()=>{const J=p.rig.arms.r,l=Math.hypot(J.elbow[0]-J.shoulder[0],J.elbow[1]-J.shoulder[1]),x=J.shoulder[0]+(J.elbow[0]-J.shoulder[0])/l*20,y=J.shoulder[1]+(J.elbow[1]-J.shoulder[1])/l*20;"
     "for(const L of p.layers)if(L.name==='arm_upper-r'||(L.cfg.role==='body'&&!L.cfg.arm))D.punch(L.name,x,y,12)})()", [(0, 0)], '5 肩のつなぎ目のすき間'),
    ('5b', '前腕の袖の絵の縁を 9px ぼかす', "D.feather('arm_fore-r',4)", [(0, 45)], '5b 輪郭のにじみ'),
    ('6', '前腕の袖を、肘 0〜90 度でだんだん出す(45 度で濃さ 0.5)', "p.byName['arm_fore-r'].cfg.arm={...p.byName['arm_fore-r'].cfg.arm,rim:[0,90]}", [(0, 45)], '6 半透明の重なり'),
    ('7', '前腕を式に無い量で伸ばす(shorten.fore = −1.5)', "p.rig.arms.r.shorten={upper:0,fore:-1.5}", [(0, 45)], '7 長さ+袖の形 前腕'),
    ('7', '肘を曲げた時だけ、前腕を 25% 細くする(変形の関数にかぶせる)', "(()=>{const dp=p._deformPoint.bind(p),J=p.rig.arms.r,ex=J.elbow[0],ey=J.elbow[1],fl=Math.hypot(J.wrist[0]-ex,J.wrist[1]-ey),ux=(J.wrist[0]-ex)/fl,uy=(J.wrist[1]-ey)/fl;p._deformPoint=(x,y,c,S,out)=>{if(c.arm&&c.arm.side==='r'&&c.arm.seg!=='hand'&&Math.abs(S.v.armR_elbow)>1){const a=(x-ex)*ux+(y-ey)*uy;if(a>40){const n=(x-ex)*-uy+(y-ey)*ux;x+=uy*n*0.25;y-=ux*n*0.25}}return dp(x,y,c,S,out)}})()", [(0, 45)], '7 太さ 前腕'),
    ('9', '肘を曲げた時、前腕のまん中の縁を 70px とがらせる(底辺 40px の三角。変形の関数にかぶせる)', "(()=>{const dp=p._deformPoint.bind(p),J=p.rig.arms.r,ex=J.elbow[0],ey=J.elbow[1],fl=Math.hypot(J.wrist[0]-ex,J.wrist[1]-ey),ux=(J.wrist[0]-ex)/fl,uy=(J.wrist[1]-ey)/fl;p._deformPoint=(x,y,c,S,out)=>{if(c.arm&&c.arm.side==='r'&&c.arm.seg!=='hand'&&Math.abs(S.v.armR_elbow)>1){const a=(x-ex)*ux+(y-ey)*uy,n=(x-ex)*-uy+(y-ey)*ux;if(Math.abs(a-110)<20&&Math.abs(n)>15){const k=70*(1-Math.abs(a-110)/20)*Math.sign(n);x+=-uy*k;y+=ux*k}}return dp(x,y,c,S,out)}})()", [(0, 45)], '9 輪郭の角 腕 外向き'),
    ('9', '肘を曲げた時、前腕を 16px おきに 10px ずつ横へずらす(縁が階段になる。変形の関数にかぶせる)', "(()=>{const dp=p._deformPoint.bind(p),J=p.rig.arms.r,ex=J.elbow[0],ey=J.elbow[1],fl=Math.hypot(J.wrist[0]-ex,J.wrist[1]-ey),ux=(J.wrist[0]-ex)/fl,uy=(J.wrist[1]-ey)/fl;p._deformPoint=(x,y,c,S,out)=>{if(c.arm&&c.arm.side==='r'&&c.arm.seg!=='hand'&&Math.abs(S.v.armR_elbow)>1){const a=(x-ex)*ux+(y-ey)*uy,n=(x-ex)*-uy+(y-ey)*ux;if(a>40&&a<fl-30){const k=10*(Math.floor(a/16)%2);x+=-uy*k;y+=ux*k}}return dp(x,y,c,S,out)}})()", [(40, 150)], '9 輪郭の荒れ 腕'),
    ('8', '手を振る途中の 1 コマだけ、腕を 40px 横へずらす', None, ('wave', 40), '飛び'),
    ('8', '前腕の縁取りを、肘 40〜41 度でぱっと出す(arm.rim = [40, 41])', "p.byName['arm_rim-r'].cfg.arm={...p.byName['arm_rim-r'].cfg.arm,rim:[40,41]}", ('wave', None), '濃さ'),
]


async def selftest(a):
    """わざと壊した変形で、各項目が鳴るか。壊す前(同じ姿)は鳴らない事も一緒に見る"""
    key = KEY + 's'; miss = 0; Pj = f"window.__kfq[{json.dumps(key)}]"
    async with Page() as pg:
        for item, text, js, pose, k in BREAKS:
            if getattr(a, 'only', None) and item != a.only: continue
            res = []
            for broken in (False, True):
                ctx = await session(pg, a.rev, key)
                if ctx is None:
                    print("腕のデフォーマの試し: 腕の無いモデル(見る所なし)"); return 0
                rig = ctx[0]
                if broken and js: await pg.ev(f"(()=>{{const p={Pj},D=p.__dfm;{js};return 1}})()")
                if isinstance(pose, tuple):          # 仕草の通し
                    if pose[0] not in (rig.get('gestures') or {}): res.append(None); continue
                    spike = None
                    if broken and pose[1]:           # 肘が 60 度を超えて 6 コマ後(腕が動いている最中)に入れる
                        f = await pg.ev(f"(()=>{{const p={Pj},D=p.__dfm;D.start('gesture',{json.dumps(pose[0])},'r',null);let i=0;for(;i<200;i++){{p.update(1/60);if(Math.abs(p.values.armR_elbow)>60)break}}return i+6}})()")
                        spike = [f, pose[1]]
                    tr = (await run_tracks(pg, ctx, key, spike=spike, only=[pose[0]]))[0]
                    res.append((tr[2] > 0, f"{tr[2]} 回・最大 {tr[3]:.1f}px") if k == '飛び' else (tr[5] > 0, f"{tr[5]} 回{' ' + tr[6] if tr[6] else ''}"))
                    continue
                rows = await run_poses(pg, ctx, a, key, grid=pose, acts=False)
                vals = [abs(r[k][0]) for _, sd, r in rows if sd == 'r' and k in r]
                if not vals: res.append(None); continue
                lim = LIM[CHECKS[k]][0]; res.append((max(vals) > lim, f"{max(vals):.2f}{UNIT[CHECKS[k]]}(線 {lim})"))
            if res[0] is None or res[1] is None:
                print(f"見ない {item} {k}: {text} — このモデル・この版には、壊す相手が無い"); continue
            ok = res[1][0] and not res[0][0]; miss += not ok
            print(('鳴った ' if ok else '鳴らない ') + f"{item} {k}: {text} — 壊す前 {res[0][1]}{'(壊す前から外れ)' if res[0][0] else ''} → 壊した後 {res[1][1]}")
    print(f"腕のデフォーマの試し: 壊し方 {len(BREAKS)} 通り・鳴らない {miss} 個")
    return 1 if miss else 0


async def check(a):
    async with Page() as pg:
        ctx = await session(pg, a.rev)
        if ctx is None:
            print("腕のデフォーマ: 腕の無いモデル(見る所なし)。外れ 0 個"); return 0
        rows = await run_poses(pg, ctx, a, acts=not a.no_acts, debug=a.debug)
        tracks = [] if a.no_acts else await run_tracks(pg, ctx)
    if a.json:
        json.dump({'rows': [[p, s, {k: [v[0], v[1]] for k, v in R.items()}] for p, s, R in rows], 'tracks': tracks}, open(a.json, 'w'), ensure_ascii=False, indent=1)
    bad, kinds = judge(rows, tracks, a.all)
    print(f"腕のデフォーマ: 姿 {len(rows)} 通り・仕草の通し {len(tracks)} 本・外れ {bad} 個" + (f"(外れた項目: {' '.join(sorted(kinds))})" if kinds else '') + "(合格の線: " + '・'.join(f"{k} {v[0]}{UNIT[k]}" for k, v in LIM.items()) + ")")
    return 1 if bad else 0


# ---------------------------------------------------------------- 身振りの型のファイルを測る
FONT = '/System/Library/Fonts/ヒラギノ角ゴシック W6.ttc'


def frame_rows(R, lims=None):
    """1 コマの数字 R から、線を超えた項目 [(項目, 値, 線, どこ)]"""
    out = []
    for k, (val, where) in R.items():
        if CHECKS[k] is None: continue
        lim = (lims or {}).get(k, LIM[CHECKS[k]][0])
        if abs(val) > lim: out.append((k, val, lim, where))
    return out


def crop_png(o, sd, title, lines, path, scale=2):
    """外れのコマの絵: 腕のまわり(D.snap の箱)を scale 倍にして、札(コマ・角度)と、外れた場所の丸を付ける"""
    from PIL import Image, ImageDraw, ImageFont
    im = Image.fromarray(o['A'].astype(np.uint8)).convert('RGB'); bg = np.abs(o['A'] - np.int16(MAGENTA)).max(-1) <= 2
    a = np.asarray(im).copy(); a[bg] = (230, 230, 230); im = Image.fromarray(a)
    im = im.resize((im.width * scale, im.height * scale), Image.LANCZOS); d = ImageDraw.Draw(im); org = o['box'][:2]
    f = ImageFont.truetype(FONT, 15)
    for x, y in o.get('rough', ()):          # 荒れと数えた輪郭の点
        cx, cy = (x - org[0] + 0.5) * scale, (y - org[1] + 0.5) * scale; d.rectangle([cx - 1, cy - 1, cx + 1, cy + 1], fill=(0, 230, 0))
    for txt, x, y in lines:
        cx, cy = (x - org[0]) * scale, (y - org[1]) * scale
        d.ellipse([cx - 22, cy - 22, cx + 22, cy + 22], outline=(255, 0, 60), width=3)
        d.text((cx + 26, cy - 8), txt, font=f, fill=(255, 0, 60), stroke_width=3, stroke_fill=(255, 255, 255))
    pad = Image.new('RGB', (max(im.width, 420), im.height + 30), (34, 34, 34)); pad.paste(im, (0, 30))
    ImageDraw.Draw(pad).text((6, 6), title, font=ImageFont.truetype(FONT, 15), fill=(255, 255, 255))
    if path: pad.save(path)
    return pad


async def run_gesture(pg, ctx, name, G, every=4, key=KEY, keep=None):
    """身振り G を 60fps で進める。返す値 = { 側: { track: コマごとの飛びの元, frames: [{ i, t, v, w, R, marks, o(keep が真の時だけ) }] } }"""
    rig, arts, IX, names, idc, rest = ctx; Dj = f"window.__kfq[{json.dumps(key)}].__dfm"; out = {}
    sides = sorted({('r' if k.startswith('armR_') else 'l') for _, vals in G['keys'] for k in vals if k.startswith('arm')})
    n = int(G['keys'][-1][0] * 60) + 40
    for sd in sides:
        if sd not in IX: continue
        await pg.pose(key, {})
        await pg.ev(f"(()=>{{const D={Dj};D.gadd({json.dumps(name)},{json.dumps(G)});D.start('gesture',{json.dumps(name)},{json.dumps(sd)},null);return 1}})()")
        idx = list(range(*IX[sd][0]['rep'])) + list(range(*IX[sd][0]['rep2'])); F, frames, layers = [], [], []
        for i0 in range(0, n, every):
            k = min(every, n - i0)
            r = json.loads(await pg.ev(f"{Dj}.gstep({json.dumps(sd)},{k},{json.dumps(idx)},true)"))
            F += r['frames']; layers = r['layers']
            raw = json.dumps(r['snap']); o = decode(raw, rest); i = i0 + k; f = r['frames'][-1]
            R = measure(o, sd, rig, arts, IX, names, idc)
            fr = {'i': i, 't': i / 60, 'v': f['v'], 'w': f['w'], 'R': R, 'marks': o['_marks'][sd]}
            if keep and keep(fr): fr['o'] = {'A': o['A'], 'box': o['box'], 'rough': o['_rough'][sd]}
            frames.append(fr)
        out[sd] = {'track': {'layers': layers, 'frames': F}, 'frames': frames}
    await pg.pose(key, {})
    return out


def worst_of(frames):
    """コマの並びから、項目ごとのいちばん悪い値 { 項目: (値, コマ) }"""
    W = {}
    for fr in frames:
        for k, (val, _) in fr['R'].items():
            if CHECKS[k] is not None and (k not in W or abs(val) > abs(W[k][0])): W[k] = (val, fr)
    return W


BASE_TOL = 1.05        # 手作りの型の値に、測りのゆれの分 5% を足した所までは「同じ」
# 9 は測りのゆれが大きい(肩・肘を 5 度変えただけで、輪郭の角は ±10 度・荒れは ±20% 動く。ai4 の sweep 肩 0〜90 × 肘 120〜170)ので、その分を足す: 角 +15 度・荒れ ×1.25


def tol(k, val):
    return abs(val) + 15 if k.startswith('9 輪郭の角') else abs(val) * 1.25 if k.startswith('9 輪郭の荒れ') else abs(val) * BASE_TOL


async def base_lines(pg, ctx, name, every=2):
    """合格の線を、手作りの型(じゅんが合格を出した姿)の値まで上げる。返す値 = ({ 項目: 線 }, その型を測った結果 か None)。
    LIM は ai6 の版の比べから決めた線で、ai4 の手作りの wave(肘 160〜168 度で止める)は 2・3・5 が元から LIM の外。
    収録した型は「手作りの型より悪いコマ」を外れにする(= 線は LIM と手作りの値の大きい方)"""
    rig = ctx[0]
    if not name or name not in (rig.get('gestures') or {}): return {}, None
    base = await run_gesture(pg, ctx, name, rig['gestures'][name], every); lims = {}
    for d in base.values():
        for k, (val, _) in worst_of(d['frames']).items():
            lims[k] = max(lims.get(k, LIM[CHECKS[k]][0]), round(tol(k, val), 2))
    return lims, base


async def gesture_cmd(a):
    Gs = json.load(open(a.file))
    if 'keys' in Gs: Gs = {a.name or 'rec': Gs}
    if a.name: Gs = {a.name: Gs[a.name]}
    bad = 0; dump = {}
    async with Page() as pg:
        ctx = await session(pg, a.rev)
        if ctx is None: print("腕の無いモデル(見る所なし)"); return 0
        rig = ctx[0]
        lims, base = await base_lines(pg, ctx, a.base)
        FR = lambda R: frame_rows(R, lims)
        for name, G in Gs.items():
            res = await run_gesture(pg, ctx, '_file_' + name, G, a.every, keep=(lambda fr: a.shots_all or bool(FR(fr['R']))) if (a.shots or a.sheet) else None)
            for sd, d in res.items():
                n, worst, at_, na, la = jumps(d['track'])
                print(f"== {name}({sd})・{len(d['track']['frames'])} コマ(60fps)・1〜7 と 9 は {a.every} コマおきの {len(d['frames'])} コマ")
                ok8 = n == 0 and na <= LIM['ajump'][0]; bad += (n > 0) + (na > LIM['ajump'][0])
                print(('   ' if ok8 else '外れ ') + f"8 コマごとの飛び: {n} 回・最大 {worst:.1f}px{f'({at_} コマ目 = {at_ / 60:.2f} 秒)' if at_ else ''}・濃さの飛び {na} 回{' ' + la if la else ''}")
                rows = [(fr, k, val, lim, where) for fr in d['frames'] for k, val, lim, where in FR(fr['R'])]
                badf = sorted({fr['i'] for fr, *_ in rows}); bad += len(rows)
                print(f"外れのコマ {len(badf)} / {len(d['frames'])}・外れ {len(rows)} 個")
                if rows:
                    print("| 時刻 秒 | 肩 | 肘 | 手首 | short | lift | 項目 | 値 | 線 | 場所 |\n|---|---|---|---|---|---|---|---|---|---|")
                    for fr, k, val, lim, where in rows:
                        print(f"| {fr['t']:.2f} | {fr['v'][0]:.0f} | {fr['v'][1]:.0f} | {fr['w'][0]:.0f} | {fr['w'][1]:.2f} | {fr['w'][2]:.2f} | {k} | {val:.2f}{UNIT[CHECKS[k]]} | {lim} | {where} |")
                # 項目ごとのいちばん悪い値(手作りの型と並べる)
                W = worst_of(d['frames']); WB = worst_of(base[sd]['frames']) if base and sd in base else {}
                print(f"-- 項目ごとのいちばん悪い値(線・この型{'・手作りの ' + a.base if WB else ''})")
                for k in CHECKS:
                    if CHECKS[k] is None or k not in W: continue
                    val, fr = W[k]; l0 = LIM[CHECKS[k]][0]; lim = lims.get(k, l0); b = WB.get(k)
                    print(('   ' if abs(val) <= lim else '外れ ') + f"{k}: 線 {lim}{UNIT[CHECKS[k]]}{'(手作りの値まで上げた。元の線 ' + str(l0) + ')' if lim > l0 else ''}・この型 {val:.2f}({fr['t']:.2f} 秒 肩 {fr['v'][0]:.0f} 肘 {fr['v'][1]:.0f})" + (f"・{a.base} {b[0]:.2f}({b[1]['t']:.2f} 秒 肩 {b[1]['v'][0]:.0f} 肘 {b[1]['v'][1]:.0f})" if b else ''))
                if WB:
                    nb, wb, ab, nab, _ = jumps(base[sd]['track']); print(f"   8 コマごとの飛び: この型 {n} 回・{a.base} {nb} 回")
                dump[f"{name}:{sd}"] = {'jumps': [n, worst, at_, na], 'frames': [{'i': fr['i'], 't': fr['t'], 'v': fr['v'], 'w': fr['w'], 'R': {k: [v[0], v[1]] for k, v in fr['R'].items()}} for fr in d['frames']],
                                        'base': [{'i': fr['i'], 't': fr['t'], 'v': fr['v'], 'w': fr['w'], 'R': {k: [v[0], v[1]] for k, v in fr['R'].items()}} for fr in base[sd]['frames']] if base and sd in base else None}
                if (a.shots or a.sheet) and badf:
                    from PIL import Image
                    if a.shots: os.makedirs(a.shots, exist_ok=True)
                    ims = []
                    for fr in d['frames']:
                        if 'o' not in fr: continue
                        fo = fr['o']; fo['box'] = fo['box']; hit = {k for k, *_ in FR(fr['R'])}
                        marks = [(f"{m[0].split(' ', 1)[1]} {m[1]:.0f}", m[2], m[3]) for m in fr['marks'] if m[0] in hit]
                        title = f"{name} {fr['t']:.2f} 秒  肩 {fr['v'][0]:.0f} 肘 {fr['v'][1]:.0f} short {fr['w'][1]:.2f} lift {fr['w'][2]:.2f}  外れ: {' '.join(sorted({k.split(' ')[0] for k in hit}))}"
                        ims.append((max(abs(v) / l for _, v, l, _ in FR(fr['R'])), crop_png(fo, sd, title, marks, os.path.join(a.shots, f"{name}_{sd}_{fr['i']:04d}.png") if a.shots else None)))
                    if a.sheet:
                        ims = [im for _, im in sorted(ims, key=lambda e: -e[0])[:a.sheet_max]]
                        cols = min(4, len(ims)); cw, chh = max(i.width for i in ims), max(i.height for i in ims); rowsn = -(-len(ims) // cols)
                        sh = Image.new('RGB', (cols * cw, rowsn * chh), (60, 60, 60))
                        for j, im in enumerate(ims): sh.paste(im, ((j % cols) * cw, (j // cols) * chh))
                        sh.save(a.sheet); print(f"外れのコマの絵(悪い順 {len(ims)} 枚): {a.sheet}")
    if a.json: json.dump(dump, open(a.json, 'w'), ensure_ascii=False)
    print(f"身振りの型: {len(Gs)} 本・外れ {bad} 個")
    return 1 if bad else 0


async def sweep_cmd(a):
    """肩 × 肘を振って、姿ごとの数字を出す(右腕・開いた手)"""
    SHs, ELs = [float(x) for x in a.sh.split(',')], [float(x) for x in a.el.split(',')]; out = []
    async with Page() as pg:
        ctx = await session(pg, a.rev); rig, arts, IX, names, idc, rest = ctx; Dj = f"window.__kfq[{json.dumps(KEY)}].__dfm"
        lims, _ = await base_lines(pg, ctx, a.base)
        print("線: " + '・'.join(f"{k} {v}" for k, v in lims.items() if v > LIM[CHECKS[k]][0]) + "(手作りの型の値まで上げた物。ほかは LIM)")
        for s_ in SHs:
            line = []
            for e_ in ELs:
                await pg.pose(KEY, {'armR_shoulder': s_, 'armR_elbow': e_, 'armR_hand': 1, 'armR_short': a.short, 'armR_lift': a.lift})
                o = decode(await pg.ev(f"{Dj}.snap(['r'])"), rest); R = measure(o, 'r', rig, arts, IX, names, idc)
                br = frame_rows(R, lims); out.append({'sh': s_, 'el': e_, 'bad': [[k, v, l] for k, v, l, _ in br], 'R': {k: [v[0], v[1]] for k, v in R.items()}})
                line.append('/'.join(sorted({k.split(' ')[0] for k, *_ in br})) or '-')
            print(f"肩 {s_:5.0f} | " + ' | '.join(f"{x:>9s}" for x in line))
        print("          " + ' | '.join(f"肘 {e:6.0f}" for e in ELs))
    if a.json: json.dump({'lims': lims, 'poses': out}, open(a.json, 'w'), ensure_ascii=False)
    return 0


def lim_doc():
    return '\n'.join(f"  {k:8s} {v[0]:>5}{UNIT[k]:3s} {v[1]}" for k, v in LIM.items())


__doc__ = __doc__.replace('__LIM_DOC__', lim_doc())

if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest='cmd', required=True)
    p = sub.add_parser('check'); p.add_argument('--rev'); p.add_argument('--all', action='store_true'); p.add_argument('--no-acts', action='store_true'); p.add_argument('--json'); p.add_argument('--debug')
    p = sub.add_parser('selftest'); p.add_argument('--rev'); p.add_argument('--only', help='この項目だけ(例 9)')
    p = sub.add_parser('gesture'); p.add_argument('--file', required=True); p.add_argument('--name'); p.add_argument('--rev'); p.add_argument('--every', type=int, default=4); p.add_argument('--base', default='wave')
    p.add_argument('--json'); p.add_argument('--shots'); p.add_argument('--shots-all', action='store_true', help='外れでないコマの絵も置く'); p.add_argument('--sheet'); p.add_argument('--sheet-max', type=int, default=8)
    p = sub.add_parser('sweep'); p.add_argument('--rev'); p.add_argument('--sh', default='0,10,20,30,40,50,60,70,80,90'); p.add_argument('--el', default='0,30,60,90,105,120,135,150,165,175'); p.add_argument('--short', type=float, default=0); p.add_argument('--lift', type=float, default=0); p.add_argument('--base', default='wave'); p.add_argument('--json')
    a = ap.parse_args()
    if a.rev == 'work': a.rev = None
    sys.exit(kf_cdp.run({'check': check, 'selftest': selftest, 'gesture': gesture_cmd, 'sweep': sweep_cmd}[a.cmd](a)))
