#!/usr/bin/env python3
"""隠れていた所の描き足し(頭のてっぺんの髪 hair top)。変形の道具(kf_tool.py)と同じパペット・同じ見本を使って回す。

  prep: 今のキーフォームで下を向かせ、前髪が下がって空いた所(正面では前髪の下に隠れている所)をマゼンタで塗った絵と、
        見本(下向き)の同じ範囲の絵を作る → Codex の image_gen(無料ルート。スキル codex-image)で、マゼンタの所に髪を描いてもらう
  add:  描いてもらった絵から、空いた所(+前髪の下にもぐる縁)だけを切り出して models/<キャラ>/layers/hair_top.png にし、model.json に載せる
        (前髪のすぐ下の層。正面では前髪に全部隠れ、下を向いて前髪が下がった時だけ見える。濃さの切り替えは使わない)

使い方:
  uv run -q --with websockets --with pillow --with numpy --with scipy python tools/kf_hidden.py prep <作業フォルダ>
  (codex exec -s read-only --skip-git-repo-check -i <作業フォルダ>/input.png -i <作業フォルダ>/ref.png < <作業フォルダ>/prompt.txt)
  uv run -q --with websockets --with pillow --with numpy --with scipy python tools/kf_hidden.py add <作業フォルダ> <描いてもらった絵.png>
"""
import asyncio, json, sys
from pathlib import Path
import kf_model

import numpy as np
from PIL import Image
from scipy import ndimage as ndi

sys.path.insert(0, str(Path(__file__).parent))
from kf_cdp import Page, ROOT
import kf_detect as kd

MODEL = kf_model.DIR
BOX = (302, 20, 662, 380)       # 描いてもらう範囲(正方形)。1024px に拡大して渡す
NAME, FILE = "hair top", "layers/hair_top.png"
PROMPT = """Edit the FIRST attached image using ONLY your built-in image_gen tool.

HARD RULES (cost): Use ONLY the built-in image_gen tool. Do NOT call any external HTTP API. Do NOT use the OpenAI API key or ~/.openai_key. Do NOT write or run any python/node/curl script. Do NOT use gpt-image-2 or any API model. Opaque PNG is fine, NO transparency needed.

EDIT: The first image is a close-up of the top of an anime girl's head (she is looking down). The flat MAGENTA area on top of her head is a hole. Fill the magenta area with hair, painted in exactly the same anime style, the same blonde colors, the same soft shading and the same thin brown line weight as the hair around it. It is the crown of the head seen slightly from above: one center parting line runs straight down from the very top of the head to the point where the bangs start, and the hair strands flow from the parting outward and downward on both sides, following the round shape of the head. Along the parting draw a few small overlapping V-shaped strands, like in the SECOND attached image (a reference of the same character looking down; use it only as a guide for how the crown should look, do not copy its framing).

KEEP: everything outside the magenta area exactly as it is: same framing, same size, same positions of the bangs, the hair outline, the eyes and the background. No magenta may remain. Square image, same composition. No text, no watermark.

When finished, print done.
"""


async def front_hair_alpha(pg, key, params):
    """前髪だけの濃さ(その姿で)"""
    await pg.pose(key, params, pre="for(const L of p.layers){if(L.meta.__o===undefined)L.meta.__o=L.meta.opacity??1;L.meta.opacity=L.name==='front hair'?L.meta.__o:0}")
    a = np.asarray(await pg.shot(key, bg=(0, 0, 0, 0)))[..., 3]
    await pg.pose(key, params, pre="for(const L of p.layers){if(L.meta.__o!==undefined)L.meta.opacity=L.meta.__o}")
    return a


async def masks(pg):
    await pg.puppet("h")
    down = {"angleY": -1}
    a_down = await front_hair_alpha(pg, "h", down)
    a_rest = await front_hair_alpha(pg, "h", {})
    await pg.pose("h", down)
    img = np.asarray((await pg.shot("h")).convert("RGB"))
    yy = np.arange(960)[:, None]
    rest_in = ndi.binary_erosion(a_rest > 200, iterations=3)             # 正面で前髪に隠れている所(縁から 3px 内側)
    reveal = rest_in & (a_down < 40) & (yy < 240)                        # 下を向くと空く所
    lab, n = ndi.label(reveal)
    if n > 1:                                                            # いちばん大きいかたまり(頭のてっぺん)だけ
        sizes = ndi.sum(reveal, lab, range(1, n + 1)); reveal = lab == (int(np.argmax(sizes)) + 1)
    layer = ndi.binary_dilation(reveal, iterations=16) & rest_in & (yy < 260)   # レイヤーにする所: 空く所+前髪の下にもぐる縁 16px
    return img, reveal, layer


async def prep(work):
    work.mkdir(parents=True, exist_ok=True)
    src = json.loads((MODEL / "keyforms.src.json").read_text())
    async with Page() as pg:
        img, reveal, layer = await masks(pg)
    paint = ndi.binary_dilation(reveal, iterations=5)
    a = img.copy(); a[paint] = (255, 0, 255)
    Image.fromarray(a).crop(BOX).resize((1024, 1024), Image.LANCZOS).save(work / "input.png")
    ref = kd.load_ref(ROOT / src["refs"]["keys"]["0,-1"], kd.ref_map(src["refs"], "0,-1"))
    Image.fromarray(ref).crop(BOX).resize((1024, 1024), Image.LANCZOS).save(work / "ref.png")
    (work / "prompt.txt").write_text(PROMPT)
    print("空く所", int(reveal.sum()), "px / レイヤーにする所", int(layer.sum()), "px →", work / "input.png")


async def add(work, gen):
    async with Page() as pg:
        img, reveal, layer = await masks(pg)
    g = np.asarray(Image.open(gen).convert("RGB").resize((BOX[2] - BOX[0], BOX[3] - BOX[1]), Image.LANCZOS))
    full = np.zeros((960, 960, 4), np.uint8)
    full[BOX[1]:BOX[3], BOX[0]:BOX[2], :3] = g
    # もぐる縁(描いてもらっていない所)は、今の絵(下向き)の前髪の色のままにして、境目をぼかす
    paint = ndi.binary_dilation(reveal, iterations=5)
    w = np.clip(ndi.gaussian_filter(paint.astype(float), 2.5) * 1.6, 0, 1)[..., None]
    rgb = full[..., :3] * w + img * (1 - w)
    alpha = np.clip(ndi.gaussian_filter(layer.astype(float), 1.2) * 1.3, 0, 1) * layer
    left = (rgb[..., 0] > 200) & (rgb[..., 1] < 90) & (rgb[..., 2] > 200) & layer
    print("マゼンタの残り", int(left.sum()), "px")
    out = np.dstack([rgb, alpha[..., None] * 255]).round().astype(np.uint8)
    ys, xs = np.nonzero(layer)
    x0, y0, x1, y1 = int(xs.min()) - 2, int(ys.min()) - 2, int(xs.max()) + 3, int(ys.max()) + 3
    Image.fromarray(out[y0:y1, x0:x1]).save(MODEL / FILE)
    # model.json: 前髪のすぐ下に入れる(書く直前に読み直す)
    mp = MODEL / "model.json"
    model = json.loads(mp.read_text())
    model["layers"] = [l for l in model["layers"] if l["name"] != NAME]
    i = next(k for k, l in enumerate(model["layers"]) if l["name"] == "front hair")
    model["layers"].insert(i, {"name": NAME, "file": FILE, "x": x0, "y": y0, "w": x1 - x0, "h": y1 - y0, "visible": True, "opacity": 1.0})
    mp.write_text(json.dumps(model, ensure_ascii=False, indent=1) + "\n")
    print("書いた:", FILE, (x0, y0, x1 - x0, y1 - y0), "/ model.json に", NAME)


if __name__ == "__main__":
    cmd, work = sys.argv[1], Path(sys.argv[2])
    asyncio.run(prep(work) if cmd == "prep" else add(work, sys.argv[3]))
