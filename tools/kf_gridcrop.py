#!/usr/bin/env python3
"""絵の一部を切り出して拡大し、目盛りの格子を重ねる(見本の絵から、目印の位置を目で読む時に使う)。

格子の線は 25px おき(濃い線 = 50px おきで、元の絵の座標の数字つき。赤 = 横の位置 x・青 = 縦の位置 y)。
同じ物の「前」と「後」の 2 枚を、同じ箱・同じ倍率で出して、同じ目印の座標を読む(体のデフォーマの目印の組など)。

使い方:
  uv run -q --with pillow python tools/kf_gridcrop.py <絵> <出す絵> [x0 y0 x1 y1] [倍率]
  例: uv run -q --with pillow python tools/kf_gridcrop.py source/angle_refs/up.png 作業フォルダ/g_up.png 200 760 1054 1254 2
  箱を省くと絵の全部・倍率を省くと 2
"""
import sys
from PIL import Image, ImageDraw, ImageFont


def main():
    if len(sys.argv) < 3: sys.exit(__doc__)
    src, out = sys.argv[1], sys.argv[2]
    im = Image.open(src).convert("RGB")
    x0, y0, x1, y1 = (int(v) for v in sys.argv[3:7]) if len(sys.argv) > 6 else (0, 0, im.width, im.height)
    k = float(sys.argv[7]) if len(sys.argv) > 7 else (float(sys.argv[3]) if len(sys.argv) == 4 else 2)
    c = im.crop((x0, y0, x1, y1)).resize((int((x1 - x0) * k), int((y1 - y0) * k)), Image.LANCZOS)
    d = ImageDraw.Draw(c)
    f = ImageFont.truetype("/System/Library/Fonts/Helvetica.ttc", 15)
    for x in range((x0 // 25 + 1) * 25, x1, 25):
        big = x % 50 == 0
        d.line([((x - x0) * k, 0), ((x - x0) * k, c.height)], fill=(255, 0, 0) if big else (255, 170, 170), width=1)
        if big: d.text(((x - x0) * k + 2, 2), str(x), fill=(255, 0, 0), font=f)
    for y in range((y0 // 25 + 1) * 25, y1, 25):
        big = y % 50 == 0
        d.line([(0, (y - y0) * k), (c.width, (y - y0) * k)], fill=(0, 0, 255) if big else (170, 170, 255), width=1)
        if big: d.text((2, (y - y0) * k + 2), str(y), fill=(0, 0, 255), font=f)
    c.save(out)
    print(out, c.size)


if __name__ == "__main__":
    main()
