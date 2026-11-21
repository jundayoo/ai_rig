"""前の版と今の作業ツリーを、同じ姿で描いて画素で比べる。使い方: uv run -q --with websockets --with pillow --with numpy python tools/kf_pixdiff.py <前の版> <モデル> [出す絵の場所]
出す数字: 姿ごとに、違う画素(差 > 8)の数・いちばん大きい差。全部 0 なら「見た目は同じ」"""
import sys, asyncio, base64, io, json, os
sys.path.insert(0, __import__('os').path.dirname(__import__('os').path.abspath(__file__)))
import numpy as np
import kf_cdp
from kf_cdp import Page
from PIL import Image
POSES = [
 ('正面', {}), ('右', {'angleX': 1}), ('左', {'angleX': -1}), ('上', {'angleY': 1}), ('下', {'angleY': -1}), ('右上', {'angleX': 1, 'angleY': 1}), ('左下', {'angleX': -0.7, 'angleY': -0.8}),
 ('かしげ', {'angleZ': 1}), ('かしげ逆 + 右', {'angleZ': -1, 'angleX': 0.6}),
 ('体 右', {'bodyX': 1}), ('体 左', {'bodyX': -1}), ('体 反る', {'bodyY': 1}), ('体 かがむ', {'bodyY': -1}), ('体 右 + 反る', {'bodyX': 1, 'bodyY': 1}), ('体 左半分 + かがむ', {'bodyX': -0.5, 'bodyY': -0.6}),
 ('体 傾き 右', {'bodyZ': 1}), ('体 傾き 左', {'bodyZ': -1}),
 ('首 右 + 体 右 + 傾き', {'angleX': 1, 'bodyX': 1, 'bodyZ': 0.5}), ('首 左上 + 体 右 + かがむ', {'angleX': -1, 'angleY': 1, 'bodyX': 0.7, 'bodyY': -1, 'bodyZ': -0.5}),
 ('右腕を上げる', {'armR_shoulder': 60, 'armR_elbow': 40}), ('両腕 + 体 右', {'armR_shoulder': 80, 'armR_elbow': 60, 'armL_shoulder': 30, 'bodyX': 1}), ('左腕 + 体 左 + 反る + 傾き', {'armL_shoulder': 70, 'armL_elbow': 90, 'bodyX': -1, 'bodyY': 1, 'bodyZ': 1}),
 ('目を閉じる + 口', {'eyeOpenL': 0, 'eyeOpenR': 0, 'mouthOpen': 1}),
]
async def main(rev, model, out):
    kf_cdp.MODEL = f'models/{model}/'
    bad = 0
    async with Page() as pg:
        await pg.puppet('a', rev, seed=11); await pg.puppet('b', None, seed=11)
        valid = set(await pg.ev("Object.keys(window.__kfq.b.values)"))
        for name, vals in POSES:
            vals = {k: v for k, v in vals.items() if k in valid}
            ims = []
            for k in ('a', 'b'):
                await pg.pose(k, vals)
                ims.append(np.asarray((await pg.shot(k, bg=(1, 1, 1, 1))).convert('RGB')).astype(int))
            d = np.abs(ims[0] - ims[1]).max(axis=2)
            n, mx = int((d > 8).sum()), int(d.max())
            bad += n > 0
            print(f'{name:<28} 違う画素 {n:>6}・いちばん大きい差 {mx:>3}' + ('' if n == 0 else '  ← 違う'))
            if n and out:
                os.makedirs(out, exist_ok=True)
                vis = np.concatenate([ims[0], ims[1], np.repeat((np.minimum(d * 4, 255))[:, :, None], 3, 2)], axis=1).astype('uint8')
                Image.fromarray(vis).save(f'{out}/{name}.png')
    print(f'違う姿 {bad} / {len(POSES)}')
asyncio.run(main(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else 'ai4', sys.argv[3] if len(sys.argv) > 3 else None))
