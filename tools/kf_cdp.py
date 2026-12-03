"""キーフォームの道具(kf_tool.py / kf_qa.py)が使う、Chrome のデバッグ口(CDP 9477)の小さな窓口。

開いているページ(index.html?model=ai4)の中に、画面に出さないキャンバスでパペットをもう 1 体作って使う。
- 見えているパペット(window.__rig)には触らない(値も時刻も変えない。じゅんが見ている画面のまま)
  逆に、見えている画面でじゅんが動かしても(マウス追従・つかんで揺さぶる・表情)、こちらのパペットには混ざらない(別のパペット・別の WebGL)。
  ページが読み直された時だけ、こちらのパペットも消える(kf_qa.py は最初からやり直す)
- 作業ツリーの今のファイル(rev=None)か、git の版(rev="HEAD" など)のどちらでも作れる(前と後を並べて撮るため)。版を渡すと、絵(layers)もその版から変わった物はその版の絵で作る
- 3D の手(rig.json の hand3d)の絵は、どちらの版でも今のサーバーの物を読む(puppet.js に loadHand3d がある版だけ)。色替えの印の絵(rig.json の recolor)も同じ(loadRecolor がある版だけ)
- 終わったら dispose() で WebGL を手放す(1 ページの WebGL は 16 個まで。溜めると見えている方が消える)
"""
import asyncio, base64, io, json, os, subprocess, urllib.request
from pathlib import Path

import websockets

import kf_model

ROOT = Path(__file__).resolve().parents[1]
PORT = int(os.environ.get("AI_RIG_CDP_PORT", "9477"))  # 別の Chrome(画面に出さない物など)で流す時は口を替える
MODEL = kf_model.URL
HAIR = os.environ.get("AI_RIG_HAIR") or None  # 髪だけ別のモデルから(F75。runtime/wardrobe.js。作業ツリーの今のファイルの時だけ)


def git_show(rev, path):
    r = subprocess.run(["git", "-C", str(ROOT), "show", f"{rev}:{path}"], capture_output=True)
    return r.stdout.decode() if r.returncode == 0 else None


def read_src(f):
    """パペットの .js を読む所(道具の試しで、わざと壊した版に差し替えられるように 1 か所にした。kf_wardrobe.py selftest)"""
    return (ROOT / f).read_text()


def module_js(read):
    """puppet.js を Blob から読む JS(変数 m に入れる)。puppet.js が読む隣のファイル(import … from './arms.js' など)も同じ所(read)から読んで Blob にし、
    読み込み先を書き換える。Blob からは隣のファイルを相対で読めない・ページが覚えている古い版を使わせない、の両方のため"""
    import re
    src = read("runtime/puppet.js")
    deps = sorted(set(re.findall(r"from\s+'\./([\w.]+)'", src)))
    js = "const __D={" + ",".join(f"{json.dumps(d)}:URL.createObjectURL(new Blob([{json.dumps(read('runtime/' + d))}],{{type:'text/javascript'}}))" for d in deps) + "};"
    js += f"let __src={json.dumps(src)};for(const k in __D)__src=__src.split(\"'./\"+k+\"'\").join(\"'\"+__D[k]+\"'\");"
    js += "const m=await import(URL.createObjectURL(new Blob([__src],{type:'text/javascript'})));"
    return js


class Page:
    async def __aenter__(self):
        tabs = json.load(urllib.request.urlopen(f"http://127.0.0.1:{PORT}/json"))
        # 作業ツリーを出しているサーバー(8791)のタブを使う。見る専用の画面(8793 など別の作業ツリー)のタブは使わない(そこで作業ツリーの形を読むと、別の版が出る)
        pages = [x for x in tabs if x["type"] == "page" and "index.html" in x["url"]]
        # 環境変数 AI_RIG_TAB(URL の一部。例 ':8796/')があれば、その URL のタブを使う(別の作業ツリーのサーバーで流す時。models/ の絵と設定は、そのタブのサーバーから読むので、
        # 作業ツリーごとにサーバーとタブを分けないと、本体の作業ツリーの設定で測ってしまう。ほかの係が 8791 のタブで同じ道具を流していても、パペットの名前がぶつからない)
        want = os.environ.get("AI_RIG_TAB")
        if want:
            pages = [x for x in tabs if x["type"] == "page" and want in x["url"]]
            if not pages:
                raise SystemExit(f"AI_RIG_TAB={want} のタブが無い")
            t = pages[0]
        else:
            t = ([x for x in pages if ":8791/" in x["url"]] or pages)[0]
        self.ws = await websockets.connect(t["webSocketDebuggerUrl"], max_size=None)
        self.i = 0
        self.keys = []
        return self

    async def __aexit__(self, *a):
        for k in self.keys:
            await self.ev(f"(()=>{{const q=window.__kfq&&window.__kfq[{json.dumps(k)}];if(q){{try{{q.gl.getExtension('WEBGL_lose_context').loseContext()}}catch(e){{}}delete window.__kfq[{json.dumps(k)}]}}return 1}})()")
        await self.ws.close()

    async def ev(self, expr):
        self.i += 1
        await self.ws.send(json.dumps({"id": self.i, "method": "Runtime.evaluate", "params": {"expression": expr, "returnByValue": True, "awaitPromise": True}}))
        while True:
            r = json.loads(await self.ws.recv())
            if r.get("id") == self.i:
                if "result" not in r:
                    raise RuntimeError("CDP の返事が変(ページが読み直された?): " + json.dumps(r, ensure_ascii=False)[:500])
                if "exceptionDetails" in r["result"]:
                    raise RuntimeError(json.dumps(r["result"]["exceptionDetails"], ensure_ascii=False)[:2000])
                return r["result"]["result"].get("value")

    async def puppet(self, key, rev=None, seed=7, cubism=True, model=None, hair=None):
        """画面に出さないパペットを作って window.__kfq[key] に置く。rev を渡すとその版の puppet.js / rig.json / model.json で作る。
        model / hair = キャラと、髪を持って来るモデル(省くと AI_RIG_MODEL / AI_RIG_HAIR。hair は作業ツリーの今のファイルの時だけ)"""
        MB = f"models/{model}/" if model else MODEL
        HR = hair if hair is not None else HAIR
        make = ("window.__kfq=window.__kfq||{};const old=window.__kfq[__KFQ_KEY__];if(old){try{old.gl.getExtension('WEBGL_lose_context').loseContext()}catch(e){}}"
                "const cv=document.createElement('canvas');cv.width=cv.height=960;")
        if rev is None:
            # 作業ツリーの今のファイル。cubism.json は rig.json に書いていなくても読む(作りかけを、見えている画面に出さずに試すため)
            js = ("(async()=>{" + make + module_js(lambda f: read_src(f)) + f"const B={json.dumps(MB)};"
                  "const j=(f)=>fetch(B+f,{cache:'no-store'}).then(r=>r.json());let [model,rig]=await Promise.all([j('model.json'),j('rig.json')]);"
                  f"if({json.dumps(bool(cubism))}){{rig.cubism=await j(typeof rig.cubism==='string'?rig.cubism:'cubism.json')}}else delete rig.cubism;"
                  "if(typeof rig.bodyWarp==='string')rig.bodyWarp=await j(rig.bodyWarp);"
                  f"const HB={json.dumps(f'models/{HR}/' if HR else None)};let CUT=null;"
                  "if(HB&&HB!==B){const X=await m.loadHair(B,HB,model,rig,(u)=>fetch(u,{cache:'no-store'}).then(r=>r.json()));model=X.model;rig=X.rig;CUT=X.cut;}"
                  "const LI=(u)=>new Promise((res,rej)=>{const im=new Image();im.onload=()=>res(im);im.onerror=()=>rej(new Error(u));im.src=u+'?v='+Date.now()});"
                  "const imgs=await Promise.all(model.layers.map(l=>LI(B+l.file)));"
                  "if(CUT){const i=model.layers.findIndex(l=>l.name===CUT.layer);imgs[i]=m.cutLayer(imgs[i],model.layers[i],await LI(B+CUT.mask),CUT);}"
                  f"const p=new m.Puppet(cv,model,rig,imgs,{{seed:{seed},hand3d:m.loadHand3d?await m.loadHand3d({json.dumps(MB)},rig):null,recolor:m.loadRecolor?await m.loadRecolor({json.dumps(MB)},RC(rig,(f)=>f+'?v='+Date.now())):null}});p.auto=false;window.__kfq[__KFQ_KEY__]=p;return p.layers.length}})()")
        else:
            if HR or model:
                raise SystemExit("髪を別のモデルから(AI_RIG_HAIR・hair)・model の指定は、作業ツリーの今のファイルの時だけ(rev を渡さない)")
            rig, model = json.loads(git_show(rev, MODEL + "rig.json")), json.loads(git_show(rev, MODEL + "model.json"))
            if isinstance(rig.get("cubism"), str):
                rig["cubism"] = json.loads(git_show(rev, MODEL + rig["cubism"]))
            if isinstance(rig.get("bodyWarp"), str):
                rig["bodyWarp"] = json.loads(git_show(rev, MODEL + rig["bodyWarp"]))
            # 絵も、その版から今までに変わった物はその版の絵を使う(絵を直した時の「前」を撮るため)
            changed = subprocess.run(["git", "-C", str(ROOT), "diff", "--name-only", rev, "--", MODEL + "layers"], capture_output=True, text=True).stdout.split()
            old_img = {}
            for path in changed:
                b = subprocess.run(["git", "-C", str(ROOT), "show", f"{rev}:{path}"], capture_output=True)
                if b.returncode == 0:
                    old_img[path[len(MODEL):]] = "data:image/png;base64," + base64.b64encode(b.stdout).decode()
            js = ("(async()=>{" + make + module_js(lambda f: git_show(rev, f)) +
                  f"const model={json.dumps(model)},rig={json.dumps(rig)},U={json.dumps(old_img)};"
                  f"const imgs=await Promise.all(model.layers.map(l=>new Promise((res,rej)=>{{const im=new Image();im.onload=()=>res(im);im.onerror=()=>rej(new Error(l.file));im.src=U[l.file]||({json.dumps(MODEL)}+l.file+'?v='+Date.now())}})));"
                  f"const p=new m.Puppet(cv,model,rig,imgs,{{seed:{seed},hand3d:m.loadHand3d?await m.loadHand3d({json.dumps(MODEL)},rig):null,recolor:m.loadRecolor?await m.loadRecolor('',RC(rig,(f)=>U[f]||({json.dumps(MODEL)}+f+'?v='+Date.now()))):null}});p.auto=false;window.__kfq[__KFQ_KEY__]=p;return p.layers.length}})()")
        # 色替えの印の絵(rig.recolor.layers)も、層の絵と同じく毎回読み直す(同じ URL だとページの中の絵の置き場から古い絵が出て、印を作り直した前後が測れなかった)。rev の時は、その版の印の絵
        rc_fn = "const RC=(rig,u)=>rig.recolor&&rig.recolor.layers?{...rig,recolor:{...rig.recolor,layers:Object.fromEntries(Object.entries(rig.recolor.layers).map(([k,f])=>[k,u(f)]))}}:rig;"
        js = js.replace("(async()=>{", "(async()=>{" + rc_fn, 1)
        n = await self.ev(js.replace("__KFQ_KEY__", json.dumps(key)))
        if key not in self.keys:
            self.keys.append(key)
        return n

    def _p(self, key):
        return f"window.__kfq[{json.dumps(key)}]"

    async def pose(self, key, params=None, expr=None, time=0, pre="", settle=True):
        """止まった姿にする: 値を全部 0(目は開く・口は閉じる)に戻してから params を入れる。settle で揺れものも止める"""
        js = ("(()=>{const p=" + self._p(key) + ";p.auto=false;p.lookAt(null);p.releaseAll();p.shakeX=0;"
              "for(const k of ['breath','angleX','angleY','angleZ','bodyX','bodyY','bodyZ','eyeX','eyeY','irisWobble','irisSwirl','irisPulse'])if(k in p.values)p.set(k,0);"
              "p.set('mouthOpen',0);p.set('eyeOpenL',1);p.set('eyeOpenR',1);p.set('irisSize',1);p.set('pupilSize',1);"
              "for(const k in p.values)if(k.startsWith('arm')){delete p.manual[k];p.values[k]=0}if(p.gest){p.gest.list=[];p.gest.vals={}}p._armSpr=null;p._bodyS=null;p._fluff=null;"
              + ("for(const n in p.springs){const s=p.springs[n];s.q=0;s.v=0;s.out=0;s.r=null;delete s.rj;if(s.cq){s.cq.fill(0);s.cv.fill(0);s.co.fill(0)}}" if settle else "")
              + f"{pre};const P={json.dumps(params or {})};for(const k in P)p.set(k,P[k]);p.time={time};"
              f"const e={json.dumps(expr)};p.setExpression(e);for(const n in p.exprW)p.exprW[n]=n===e?1:0;return 1}})()")
        return await self.ev(js)

    async def shot(self, key, scale=1.0, bg=(1, 1, 1, 1)):
        """今の姿を 1 枚撮る(PIL の絵)"""
        from PIL import Image
        js = ("(()=>{const p=" + self._p(key) + f";p.clearColor=[{','.join(str(v) for v in bg)}];p.resize(Math.round(p.H*{scale}));p.render();return p.canvas.toDataURL('image/png')}})()")
        return Image.open(io.BytesIO(base64.b64decode((await self.ev(js)).split(",")[1])))

    async def shot_view(self, key, box, scale=1.0, bg=(0, 0, 0, 0)):
        """モデルの座標の箱 box = [x, y, 幅, 高さ] を撮る(画面の外も入る。puppet.js の view)。撮った後は元の画面に戻す"""
        from PIL import Image
        x, y, w, h = box
        js = ("(()=>{const p=" + self._p(key) + f";p.clearColor=[{','.join(str(v) for v in bg)}];const cw=p.canvas.width,ch=p.canvas.height;"
              f"p.view=[{x},{y},{w},{h}];p.canvas.width=Math.round({w}*{scale});p.canvas.height=Math.round({h}*{scale});p.render();"
              "const u=p.canvas.toDataURL('image/png');p.view=null;p.canvas.width=cw;p.canvas.height=ch;return u})()")
        d = await self.ev(js)
        return Image.open(io.BytesIO(base64.b64decode(d.split(",", 1)[1])))

    async def points(self, key, items, values):
        """items = [[レイヤー名, x, y], ...] が、その値でどこに描かれるか(揺れものの分は無し)"""
        base = {"breath": 0, "angleX": 0, "angleY": 0, "angleZ": 0, "bodyX": 0, "bodyY": 0, "bodyZ": 0, "eyeOpenL": 1, "eyeOpenR": 1, "mouthOpen": 0}
        base.update(values)
        js = ("(()=>{const p=" + self._p(key) + f";const V={json.dumps(base)};return {json.dumps(items)}.map(([n,x,y])=>p.pointAt(n,x,y,V))}})()")
        return await self.ev(js)


def run(coro):
    return asyncio.run(coro)
