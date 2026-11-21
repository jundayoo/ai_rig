"""前の版と今で、同じ点の行き先の差(px)を姿ごとに出す。使い方: uv run -q --with websockets --with pillow --with numpy python tools/kf_ptdiff.py <前の版> <モデル> '<[[層, …]]>'"""
import sys, asyncio, json, itertools
sys.path.insert(0, __import__('os').path.dirname(__import__('os').path.abspath(__file__)))
import numpy as np
import kf_cdp
from kf_cdp import Page
async def main(rev, model, layers):
    kf_cdp.MODEL = f'models/{model}/'
    vals = [-1, -0.5, 0, 0.6, 1]
    poses = [dict(angleX=a, bodyX=b, bodyY=c, bodyZ=z, breath=br) for a in (-1, 0, 1) for b in (-1, 0, 0.7) for c in (-1, 0, 1) for z in (-1, 0, 0.5) for br in (0, 1)]
    # 首の上下・かしげとの組み合わせ
    poses += [dict(angleX=a, angleY=y, angleZ=t, bodyX=b, bodyY=c, bodyZ=z, breath=br) for a in (-1, 0.6) for y in (-1, 1) for t in (-1, 0, 1) for b in (0, 1) for c in (0, -1) for z in (0, 1) for br in (0, 1)]
    async with Page() as pg:
        await pg.puppet('a', rev, seed=11); await pg.puppet('b', None, seed=11)
        worst = (0, None, None)
        for layer in layers:
            lw = (0, None)
            items = [[layer, x, y] for x in range(200, 780, 40) for y in range(80, 960, 40)]
            for v in poses:
                # pose は breath を 0 に戻すので、値は points に渡す
                A = np.array(await pg.points('a', items, v)); B = np.array(await pg.points('b', items, v))
                d = np.abs(A - B).max()
                if d > worst[0]: worst = (float(d), layer, v)
                if d > lw[0]: lw = (float(d), v)
            print(f'  {layer}: {lw[0]:.3f}px {lw[1]}')
        print(f'姿 {len(poses)} 個 × 点。行き先の差のいちばん大きい値: {worst[0]:.3f}px({worst[1]}・{worst[2]})')
asyncio.run(main(sys.argv[1], sys.argv[2], json.loads(sys.argv[3])))
