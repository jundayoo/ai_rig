// 3D の手(rig.json の hand3d。絵は source/hands3d の render_atlas.py → pack_atlas.py が作る models/<キャラ>/hand3d/)
// ブラウザでは 3D を動かさない。Blender で前もって描いた「向き × 指の形」の絵の束(アトラス)から、今の向きに近い絵を選んで、今の手の絵と同じ場所(手首)に描く。
//   armR_h3d / armL_h3d = 0: 今までの 2D の手の絵 / n(1〜)= hand3d.shapes の n 番目の指の形の 3D の手
//   armR_palm / armL_palm = 手のひらの向き(−1〜+1 = 1 周): 0 = 手のひら正面・±0.5 = 真横・±1 = 手の甲。
//     +: 親指の側がこちらへ来る回り方(下ろした腕で自然な向き)・−: 小指の側がこちらへ来る回り方(指先を上にして胸の前で手のひらを向かい合わせる向き = 拍手)
//   左手は右手の絵を左右に裏返して使う(値の意味は左右で同じ = 同じ値を入れると左右対称の姿)
// このファイルは絵を描かない(計算だけ。tests/hand3d.test.mjs)。描くのは puppet.js の _drawHand3d

// 向きを −1 以上 1 未満へ(1 周で同じ絵に戻る)
export function wrapPalm(a) {
  const w = ((a + 1) % 2 + 2) % 2 - 1;
  return w === 1 ? -1 : w;
}

// frames = [[a, x, y, w, h, cx, cy], …](a の小さい順。−1 以上 1 未満)。向き a をはさむ 2 枚の番号と、その間の割合 t(0 = i0・1 = i1)
// 最後の絵の次は最初の絵(1 周つながる)
export function pickFrames(frames, a) {
  const n = frames.length, w = wrapPalm(a);
  if (n === 1) return [0, 0, 0];
  let hi = 0;
  while (hi < n && frames[hi][0] <= w) hi++;
  const i0 = (hi - 1 + n) % n, i1 = hi % n;
  const a0 = frames[i0][0] - (hi === 0 ? 2 : 0), a1 = frames[i1][0] + (hi === n ? 2 : 0);
  return [i0, i1, a1 > a0 ? (w - a0) / (a1 - a0) : 0];
}

// 2 枚の混ぜ方: blend = [始め, 終わり](t)の間だけ次の絵を重ねていく(その外は 1 枚だけ = 線が二重に見える時間を短く)。blend が無ければ近い方の 1 枚
// 返す値 = [[絵の番号, 濃さ], …](描く順。1 枚目はいつも濃さ 1 = 手が透けない)
export function frameMix(frames, a, blend) {
  const [i0, i1, t] = pickFrames(frames, a);
  if (!blend || i0 === i1) return [[t < 0.5 ? i0 : i1, 1]];
  const u = t <= blend[0] ? 0 : t >= blend[1] ? 1 : (t - blend[0]) / (blend[1] - blend[0]), k = u * u * (3 - 2 * u);
  if (k <= 0.004) return [[i0, 1]];
  if (k >= 0.996) return [[i1, 1]];
  return [[i0, 1], [i1, k]];
}

// 絵 1 枚を置く四角。fr = [a, x, y, w, h, cx, cy](アトラスの px)・scale = アトラスの倍率・size = アトラスの [幅, 高さ]・wrist = 手首の切り口を置く画面の座標・side = 'r' | 'l'
// 返す値 = { x0, y0, x1, y1(画面の座標。左上 → 右下), u0, v0, u1, v1(絵の座標 0〜1。x0 の側が u0) }。左手は手首を軸に左右を裏返す
export function frameQuad(fr, scale, size, wrist, side) {
  const [, x, y, w, h, cx, cy] = fr;
  const y0 = wrist[1] - cy / scale, y1 = wrist[1] + (h - cy) / scale;
  const ua = x / size[0], ub = (x + w) / size[0], v0 = y / size[1], v1 = (y + h) / size[1];
  if (side === 'l') return { x0: wrist[0] - (w - cx) / scale, y0, x1: wrist[0] + cx / scale, y1, u0: ub, v0, u1: ua, v1 };
  return { x0: wrist[0] - cx / scale, y0, x1: wrist[0] + (w - cx) / scale, y1, u0: ua, v0, u1: ub, v1 };
}

// 四角を n × n の升に分けた頂点(行ごとに左から)。rest = 画面の座標・uv = 絵の座標(入れ物に書く)
export function fillQuad(q, n, rest, uv) {
  let k = 0;
  for (let j = 0; j <= n; j++) for (let i = 0; i <= n; i++) {
    const s = i / n, t = j / n;
    rest[k] = q.x0 + (q.x1 - q.x0) * s; rest[k + 1] = q.y0 + (q.y1 - q.y0) * t;
    uv[k] = q.u0 + (q.u1 - q.u0) * s; uv[k + 1] = q.v0 + (q.v1 - q.v0) * t;
    k += 2;
  }
}

// 指の形の番号(armR_h3d の値 → hand3d.shapes の名前)。0・範囲の外 = null(2D の手)
export function shapeName(cfg, v) {
  const n = Math.round(v || 0);
  return cfg && cfg.shapes && n >= 1 && n <= cfg.shapes.length ? cfg.shapes[n - 1] : null;
}
