#!/usr/bin/env python3
"""2 本目の見本(目のアップの動画 source/goal_video2/goal2.mp4。「黒目だけ動かしてない?」)の、目の中の層ごとの動く量を測る(F46)。
他の人のモデルなので、出すのは数字だけ(コマの絵は残さない)。黒目が 150px ほどで映っていて、1 本目(44px)より細かく測れる。

測り方: 黒目 = 橙〜黄の面の、下 55% の輪郭に当てた円(上はまぶたで欠ける)。白い粒(上のハイライト・下の光・右の縁の点)= 白さの重み付きの重心。
瞳孔と、そのまわりの模様 = 基準のコマから切った小さい絵が、ほかのコマでいちばん合う所。層の場所を「黒目の真ん中 × 倍率」で表した時の倍率 = 黒目 1 に対して動く量。

使い方: uv run -q --with numpy --with scipy --with opencv-python-headless python tools/kf_hl2.py [動画]
"""
import cv2, numpy as np, sys, math, os
from scipy import ndimage as ndi
V = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "source", "goal_video2", "goal2.mp4")
cap = cv2.VideoCapture(V); frames = []
while True:
    ok, b = cap.read()
    if not ok: break
    frames.append(b)
FPS = cap.get(cv2.CAP_PROP_FPS) or 38.3
def iris(b):
    """黒目の円: 暗い縁の内側 = 橙〜黄〜赤茶の面。下の 55% の輪郭に円を当てる(上はまぶたで欠ける)"""
    hsv=cv2.cvtColor(b,cv2.COLOR_BGR2HSV); h,s,v=[hsv[...,i].astype(int) for i in range(3)]
    m=(h>=4)&(h<=34)&(s>140)&(v>120)
    m=ndi.binary_opening(m,np.ones((3,3)))
    lab,n=ndi.label(m)
    if not n: return None
    sz=ndi.sum(m,lab,range(1,n+1)); k=int(np.argmax(sz))+1
    if sz[k-1]<4000: return None
    mm=ndi.binary_fill_holes(ndi.binary_closing(lab==k,np.ones((7,7)))); ys,xs=np.nonzero(mm)
    cnt,_=cv2.findContours(mm.astype(np.uint8),cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_NONE); p=max(cnt,key=len)[:,0,:].astype(float)
    y0,y1=ys.min(),ys.max(); p=p[p[:,1]>y0+0.45*(y1-y0)]
    for _ in range(3):          # 外れた点(髪・まつ毛にかかった所)を落として当て直す
        A=np.c_[2*p[:,0],2*p[:,1],np.ones(len(p))]; sol=np.linalg.lstsq(A,(p**2).sum(1),rcond=None)[0]
        cx,cy=sol[0],sol[1]; r=np.sqrt(sol[2]+cx*cx+cy*cy); d=np.abs(np.hypot(p[:,0]-cx,p[:,1]-cy)-r)
        keep=d<max(1.5,2*np.median(d))
        if keep.sum()<30: break
        p=p[keep]
    return float(cx),float(cy),float(r),float(d[keep].mean()),float(sz[k-1]),float(y1-y0)
fr=frames; rows=[iris(b) for b in fr]
ok=[i for i,g in enumerate(rows) if g and 60<g[2]<90]
print('黒目が取れたコマ', len(ok), '/', len(fr), ' 続き', ok[0], '〜', ok[-1], f' {FPS:.1f} fps = {len(ok)/FPS:.1f} 秒')
C=np.array([rows[i][:3] for i in ok]); D=2*np.median(C[:,2])          # D = 当てた円の直径(黒目の明るい面。縁を入れた黒目はもう少し大きい)
def blob(b, cond, cx, cy, r, zone):
    hsv=cv2.cvtColor(b,cv2.COLOR_BGR2HSV).astype(int); h,s,v=hsv[...,0],hsv[...,1],hsv[...,2]
    yy,xx=np.mgrid[0:b.shape[0],0:b.shape[1]]; m=cond(h,s,v)&zone(xx-cx,yy-cy,r)
    lab,n=ndi.label(m)
    if not n: return None
    sz=ndi.sum(m,lab,range(1,n+1)); k=int(np.argmax(sz))+1
    if sz[k-1]<6: return None
    mm=ndi.binary_dilation(lab==k); w=np.clip((v-200)/55,0,1)*mm if cond is WHITE else mm.astype(float)
    return float((xx*w).sum()/w.sum()), float((yy*w).sum()/w.sum()), float(sz[k-1])
WHITE=lambda h,s,v:(v>235)&(s<70)
GREEN=lambda h,s,v:(h>32)&(h<80)&(s>40)
CYAN=lambda h,s,v:(h>80)&(h<110)&(s>60)&(v>150)
layers={'上のハイライト(白い丸)':(WHITE,lambda x,y,r:(np.hypot(x,y)<1.05*r)&(y<-0.25*r)),
        '下の光(星)':(WHITE,lambda x,y,r:(np.hypot(x,y)<1.25*r)&(y>0.6*r)&(np.abs(x)<0.5*r)),
        '緑の映り込み':(GREEN,lambda x,y,r:(np.hypot(x,y)<1.1*r)&(y<0)),
        '左の縁の水色の点':(CYAN,lambda x,y,r:(np.hypot(x,y)<1.4*r)&(x<-0.5*r)),
        '右の縁の白いぼけた点':(WHITE,lambda x,y,r:(np.hypot(x,y)<1.3*r)&(x>0.6*r)&(np.abs(y)<0.5*r))}
P={k:np.full((len(ok),2),np.nan) for k in layers}
for n,i in enumerate(ok):
    cx,cy,r=C[n]
    for k,(cond,zone) in layers.items():
        g=blob(fr[i],cond,cx,cy,r,zone)
        if g: P[k][n]=g[:2]
# 瞳孔: 基準のコマ(黒目が真ん中あたり)の瞳孔のまわりを切って、ほかのコマで合う所を探す
ref=ok[int(np.argmin(np.abs(C[:,0]-np.median(C[:,0]))+np.abs(C[:,1]-np.median(C[:,1]))))]; rc=C[ok.index(ref)]
g0=cv2.cvtColor(fr[ref],cv2.COLOR_BGR2GRAY).astype(np.float32)
def track(name, off, half, search=26):
    """off = 基準のコマでの、円の真ん中からのずれ(px)。half = 切る大きさの半分"""
    tx,ty=int(rc[0]+off[0]),int(rc[1]+off[1]); tpl=g0[ty-half[1]:ty+half[1],tx-half[0]:tx+half[0]]
    out=np.full((len(ok),2),np.nan); sc=np.zeros(len(ok))
    for n,i in enumerate(ok):
        g=cv2.cvtColor(fr[i],cv2.COLOR_BGR2GRAY).astype(np.float32); ex,ey=int(C[n][0]+off[0]),int(C[n][1]+off[1])
        x0,y0=ex-half[0]-search,ey-half[1]-search
        if x0<0 or y0<0 or x0+2*(half[0]+search)>g.shape[1] or y0+2*(half[1]+search)>g.shape[0]: continue
        res=cv2.matchTemplate(g[y0:y0+2*(half[1]+search),x0:x0+2*(half[0]+search)],tpl,cv2.TM_CCOEFF_NORMED); _,mx,_,(lx,ly)=cv2.minMaxLoc(res)
        sub=lambda a,b,c:0.0 if a-2*b+c==0 else 0.5*(a-c)/(a-2*b+c)
        dx=lx+(sub(res[ly,lx-1],res[ly,lx],res[ly,lx+1]) if 0<lx<res.shape[1]-1 else 0); dy=ly+(sub(res[ly-1,lx],res[ly,lx],res[ly+1,lx]) if 0<ly<res.shape[0]-1 else 0)
        out[n]=(x0+dx+half[0],y0+dy+half[1]); sc[n]=mx
    out[sc<0.55]=np.nan; P[name]=out
# 基準のコマで、瞳孔の場所を探す: 円の真ん中あたりの、いちばん暗い所のかたまり
hs=cv2.cvtColor(fr[ref],cv2.COLOR_BGR2HSV).astype(int); yy,xx=np.mgrid[0:g0.shape[0],0:g0.shape[1]]
inner=np.hypot(xx-rc[0],yy-(rc[1]-0.2*rc[2]))<0.45*rc[2]
dark=inner&(hs[...,2]<np.percentile(hs[...,2][inner],22)); lab,n=ndi.label(ndi.binary_opening(dark,np.ones((3,3))))
sz=ndi.sum(dark,lab,range(1,n+1)); k=int(np.argmax(sz))+1; py,px=ndi.center_of_mass(lab==k)
print(f'基準のコマ {ref}: 円の真ん中 ({rc[0]:.0f},{rc[1]:.0f}) 半径 {rc[2]:.0f} / 瞳孔のかたまりの真ん中 ({px:.0f},{py:.0f}) 画素 {sz[k-1]:.0f}')
track('瞳孔',(px-rc[0],py-rc[1]),(20,24))
track('瞳孔のまわりの模様(下の黄色い面)',(0,0.55*rc[2]),(26,12))
print(f'\n黒目の動いた幅: 横 {np.ptp(C[:,0]):.0f}px = 直径の {np.ptp(C[:,0])/D:.2f} / 縦 {np.ptp(C[:,1]):.0f}px = {np.ptp(C[:,1])/D:.2f}(直径 D = {D:.0f}px)')
print('| 層 | 追えたコマ | 横: 黒目 1 に対して動く量 | R² | 縦: 動く量 | R² | 当てはめの残り(横 / 縦 px) | 動いた幅(黒目の中で。直径の比 横 / 縦) |')
for k,p in P.items():
    okk=np.isfinite(p[:,0]); line=f'| {k} | {okk.sum()} |'; resid=[]
    if okk.sum()<20: print(line+' (追えない) |'); continue
    for ax in (0,1):
        A=np.c_[C[okk,ax],np.ones(okk.sum())]; c=np.linalg.lstsq(A,p[okk,ax],rcond=None)[0]; res=p[okk,ax]-A@c
        r2=1-res.var()/max(p[okk,ax].var(),1e-9); resid.append(res.std()); line+=f' {c[0]:.2f} 倍 | {r2:.2f} |'
    rel=p[okk]-C[okk,:2]; line+=f' {resid[0]:.1f} / {resid[1]:.1f} | {np.ptp(rel[:,0])/D:.2f} / {np.ptp(rel[:,1])/D:.2f} |'
    print(line)
t=np.array(ok)/FPS
print('黒目の真ん中の動き(直径の比。0.1 秒ごと): 横'); print(' '.join(f'{(x-np.median(C[:,0]))/D:+.2f}' for x in np.interp(np.arange(0,t[-1],0.1),t,C[:,0])))
print('縦'); print(' '.join(f'{(x-np.median(C[:,1]))/D:+.2f}' for x in np.interp(np.arange(0,t[-1],0.1),t,C[:,1])))
sp=np.hypot(np.gradient(C[:,0],t),np.gradient(C[:,1],t))/D; print(f'速さ(直径/秒): 中央値 {np.median(sp):.2f}・いちばん速い {sp.max():.2f}')
def spring(x,hz,z,fps=FPS):
    y=np.zeros(len(x)); q=x[0]; v=0; w=2*math.pi*hz; h=1/fps/8
    for i,xi in enumerate(x):
        for _ in range(8): v+=h*(w*w*(xi-q)-2*z*w*v); q+=h*v
        y[i]=q
    return y
def r2(y,x):
    A=np.c_[x,np.ones(len(x))]; c=np.linalg.lstsq(A,y,rcond=None)[0]; res=y-A@c; return 1-res.var()/y.var(), c[0]
# 等間隔に直す
T=np.arange(0,t[-1],1/FPS); Cx=np.interp(T,t,C[:,0]); Cy=np.interp(T,t,C[:,1])
print('\n| 層 | 向き | そのまま 倍率・R² | 遅らせる(コマ)いちばん良い | ばね いちばん良い hz・ζ・倍率・R² |')
for k in ('上のハイライト(白い丸)','瞳孔','瞳孔のまわりの模様(下の黄色い面)','右の縁の白いぼけた点','下の光(星)'):
    p=P[k]
    for ax,name,Cc in ((0,'横',Cx),(1,'縦',Cy)):
        y=np.interp(T,t,p[:,ax])-Cc          # 黒目の中での場所
        b=r2(y,Cc); best=(b[0],0)
        for lag in range(-3,8):
            if lag==0: continue
            xx=np.roll(Cc,lag); sl=slice(8,-8); r=r2(y[sl],xx[sl])[0]
            if r>best[0]: best=(r,lag)
        bs=(b[0],None,None,b[1])
        for hz in (1.5,2,3,4,5,6,8,10):
            for z in (0.2,0.35,0.5,0.7,1.0):
                r=r2(y,spring(Cc,hz,z))
                if r[0]>bs[0]: bs=(r[0],hz,z,r[1])
        print(f'| {k} | {name} | {b[1]:+.3f}・{b[0]:.2f} | {best[1]} コマ({best[1]/FPS:+.3f} 秒)R² {best[0]:.2f} | ' + (f'{bs[1]} Hz・ζ {bs[2]}・{bs[3]:+.3f}・R² {bs[0]:.2f}' if bs[1] else 'ばねなしがいちばん') + ' |')
