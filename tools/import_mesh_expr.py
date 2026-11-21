"""mesh-avatar-studio で描いた口の形・表情の目(projects/ai/built/sprites)を ai4 のレイヤーにする。
- 元の絵(ai_bust_favorite 1254)と ai4(960)は同じ絵の拡大縮小だった: 目印(瞳 2 つ・口)から x' = S*x + TX で合う(ずれ 1px 未満)
- 色は ai4 の肌の方が少し濃い(to_anime25 を通した)ので、肌の明るさの所だけ平均の差を足して合わせる
- mesh 側は読むだけ。書き出すのは models/<キャラ>/layers/m_*.png と model.json への追加だけ
使い方: python3 tools/import_mesh_expr.py
"""
import json
from pathlib import Path
import kf_model
import numpy as np
from PIL import Image, ImageFilter

ROOT = Path(__file__).resolve().parents[1]
MESH = Path.home() / "dev/tools/mesh_avatar_studio/projects/ai"
MODEL = kf_model.DIR
S, TX, TY = 0.42309988, 216.9138191, 67.04892035   # 1254 → 960(瞳 2 つ・口の中心で合わせた)

# mesh の名前 → ai4 のレイヤー名。_0/_1 の目は 1 枚にまとめる
# 半目(eyes_half)は使わない: 怒りは make_angry.py で描き直した(半目は眠そうに見えた)
EYES = {"m_eyes_sad": "eyes_sad", "m_eyes_surprise": "eyes_surprise", "m_eyes_closed": "eyes_closed"}   # 閉じ目は表情の時のまばたき用
# 怒りの口(m_mouth_angry)は make_angry_mouth.py で描き直した(むくれ口)ので作らない
MOUTHS = {"m_mouth_a": "mouth_a", "m_mouth_a_half": "mouth_a_half", "m_mouth_i": "mouth_i",
          "m_mouth_o": "mouth_o", "m_mouth_sad": "mouth_sad"}


def compose_ai4():
    """ai4 のふつうの顔(表情の差分なし)を 960 で重ねる。色合わせの見本"""
    m = json.loads((MODEL / "model.json").read_text())
    skip = {"eyes_shy", "eyes_surprised", "eyes_half", "eyes_sad", "eye_smile", "mouth_open", "mouth_frown",
            "mouth_round", "mouth_laugh", "eye_close-r", "eye_close-l", "blush"}
    c = Image.new("RGBA", (960, 960), (0, 0, 0, 0))
    for l in m["layers"]:
        if not l["visible"] or l["name"] in skip or l["name"].startswith("m_"):
            continue
        c.alpha_composite(Image.open(MODEL / l["file"]).convert("RGBA"), (l["x"], l["y"]))
    return c


def to960(img1254, box):
    """1254 の絵(RGBA)の、960 で box=(x0,y0,x1,y1) に当たる所を LANCZOS で縮める(透明の縁が黒くならないよう premultiplied で)"""
    x0, y0, x1, y1 = box
    sb = ((x0 - TX) / S, (y0 - TY) / S, (x1 - TX) / S, (y1 - TY) / S)
    return img1254.convert("RGBa").resize((x1 - x0, y1 - y0), Image.LANCZOS, box=sb).convert("RGBA")


LUT_BOX = (360, 200, 610, 420)


def color_lut(src960, ai4):
    """肌の色の差(チャンネルごとの平均の差)。顔のまわりで、両方とも肌の色の所だけで測る。
    (チャンネルごとの表にすると瞳の青と肌が混ざって崩れたので、肌だけ直す)"""
    a = np.asarray(ai4.crop(LUT_BOX)).astype(float)
    b = np.asarray(src960).astype(float)
    skin = lambda c: (c[..., 0] > 235) & (c[..., 1] > 200) & (c[..., 2] > 190) & (c[..., 3] > 250)
    ok = skin(a) & skin(b)
    return (a[..., :3][ok] - b[..., :3][ok]).mean(0)


def apply_lut(img, off):
    """肌の明るさの所(いちばん暗いチャンネルが 180〜230)だけに差を足す。線や瞳は触らない"""
    a = np.asarray(img).astype(float)
    lo = a[..., :3].min(-1)
    t = np.clip((lo - 180) / 50, 0, 1)
    w = (t * t * (3 - 2 * t))[..., None]
    a[..., :3] = np.clip(a[..., :3] + off * w, 0, 255)
    return Image.fromarray(a.round().astype(np.uint8), "RGBA")


def only_changed(canvas, src):
    """口の絵は、元の絵と変わらない肌の所を透明にする(楕円の切り抜きの縁が薄い輪になって見えたため)。
    変わった所(描いた口・消した元の口)を 6px 広げてぼかした物を不透明の度合いにする。ai4 の顔の肌は口の所が無地なので下から出ても同じ"""
    a = np.asarray(canvas).astype(float)
    b = np.asarray(src).astype(float)
    diff = np.abs(a[..., :3] - b[..., :3]).max(-1) * (a[..., 3] > 0)
    m = Image.fromarray(((diff > 14) * 255).astype(np.uint8))
    m = m.filter(ImageFilter.MaxFilter(13)).filter(ImageFilter.GaussianBlur(3))
    out = a.copy()
    out[..., 3] = a[..., 3] * np.asarray(m).astype(float) / 255
    return Image.fromarray(out.round().astype(np.uint8), "RGBA")


def sprite_canvas(names, sheet):
    c = Image.new("RGBA", (1254, 1254), (0, 0, 0, 0))
    for n in names:
        x, y, w, h = sheet["layers"][n]
        c.alpha_composite(Image.open(MESH / "built/sprites" / f"{n}.png").convert("RGBA"), (x, y))
    return c, [sheet["layers"][n] for n in names]


def main():
    sheet = json.loads((MESH / "built/sprites/sprites.json").read_text())
    ai4 = compose_ai4()
    src = Image.open(MESH / "source.png").convert("RGBA")
    lut = color_lut(to960(src, LUT_BOX), ai4)
    print("肌の色の差(R,G,B):", lut.round(2))

    out = []
    jobs = [(k, [f"{v}_0", f"{v}_1"]) for k, v in EYES.items()] + [(k, [v]) for k, v in MOUTHS.items()]
    for name, parts in jobs:
        canvas, rects = sprite_canvas(parts, sheet)
        if name.startswith("m_mouth"):
            canvas = only_changed(canvas, src)
        x0 = int(np.floor(min(r[0] for r in rects) * S + TX)) - 1
        y0 = int(np.floor(min(r[1] for r in rects) * S + TY)) - 1
        x1 = int(np.ceil(max(r[0] + r[2] for r in rects) * S + TX)) + 1
        y1 = int(np.ceil(max(r[1] + r[3] for r in rects) * S + TY)) + 1
        im = apply_lut(to960(canvas, (x0, y0, x1, y1)), lut)
        im.save(MODEL / "layers" / f"{name}.png")
        out.append({"name": name, "file": f"layers/{name}.png", "x": x0, "y": y0, "w": x1 - x0, "h": y1 - y0,
                    "visible": True, "opacity": 1.0})
        print(name, (x0, y0, x1 - x0, y1 - y0))

    # model.json に足す(目は眉の後、口は口の差分の後 = どちらも前髪より下)。何度流しても同じになるよう m_ は入れ直す
    mp = MODEL / "model.json"
    m = json.loads(mp.read_text())
    mine = {*EYES, *MOUTHS, "m_eyes_half"}
    layers = [l for l in m["layers"] if l["name"] not in mine]
    eyes = [l for l in out if l["name"].startswith("m_eyes")]
    mouths = [l for l in out if l["name"].startswith("m_mouth")]
    i = [l["name"] for l in layers].index("eyebrow")
    layers[i:i] = eyes                       # 眉の下(眉は表情ごとに動かすので上に残す)
    j = [l["name"] for l in layers].index("mouth_laugh") + 1
    layers[j:j] = mouths
    m["layers"] = layers
    mp.write_text(json.dumps(m, ensure_ascii=False, indent=1) + "\n")
    print("model.json に", len(out), "枚")


if __name__ == "__main__":
    main()
