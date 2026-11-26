// デフォーマの親子の木(Cubism と同じ決まり。公式マニュアル「親子関係の仕組み」「親子関係の組み合わせ」)。依存なし(node でテストできる)。
// - アートメッシュ(レイヤー)とデフォーマは、親のデフォーマを 1 つだけ持つ。親を動かす・変形すると子に伝わる。子を変形しても親には影響しない
// - 計算の順: 親の形を決める(パラメータで補間)→ 子の形を決める → 親で子を変換する。点は 子 → 親 → その親 … の順に写す
// - 組み合わせで、子への伝わり方が違う:
//     ワープ(親)+ ワープ(子) / アートメッシュ … 子は親の形に合わせて変形する(点ごとに、親の格子のずれを足す)
//     回転(親)+ ワープ(子)                   … 回りながら形も変わる
//     回転(親)+ 回転(子)                     … 関節がつながる
//     ワープ(親)+ 回転(子)                   … 子の回転デフォーマとその子は「変形されず、移動と回転だけ」。
//                                              移動 = 子の支点の所での親のずれ、回転 = 親のその場所の回り具合(ずれの傾きから)
// - 親がワープの時、子は親の箱からはみ出さないように組む(公式のおすすめ)。はみ出した点は、ここでは「いちばん近い箱の端と同じだけ動く」
//   (公式は範囲を広げて計算する = 違う)。はみ出しは overflow() と道具 kf_tool.py tree で数える。親が回転なら、はみ出してよい
//
// デフォーマの定義(rig.json の cubism.deformers と同じ形):
//   warp     { parent, params: [横のパラメータ, 縦のパラメータ], box: [x0, y0, x1, y1], cols, rows, forms: { "a,b": [格子の点ごとのずれ dx, dy, …] }, gain }
//   rotation { parent, params, pivot: [x, y], forms: { "a,b": { angle(度。時計回りが +), dx, dy, scale } }, attach }
//   params を省くと ["angleX", "angleY"](首の向き)。forms のキー "a,b" は、その 2 つのパラメータが -1 / 0 / +1 の時の形
//   linear: true = キーの間を pchip でつながず、値 × 「+1 の時の形」で動かす(±1 の外でも止まらない。呼吸・体の傾きのような、値に比例する動き)
//   plus: "名前"(ワープだけ)= 別のワープのずれを、同じ点で読んで足す。1 つのデフォーマが、2 組のパラメータのキーを持つのと同じ(首 = 首振りのキー + 体の左右・前後のキー)。
//                順にかける親子ではないので、相手は木の鎖に入れない
//   hang: true(回転だけ)= 垂れる所は回さない: treePoint に渡した「垂れている分 px」を引いた点として回し、後で足す(垂れた髪は、垂れ始めの点と同じだけ平行に動く)
//   children: "deform"(ワープだけ)= 回転の子も、点ごとに変形する(公式と違う。前からの見た目を変えないための逃げ道。使う所は道具 tree が一覧に出す)
//   attach: "deform" = 親がワープでも、点ごとに変形する(公式と違う。前からの見た目を変えないための逃げ道。使う所は道具 tree が一覧に出す)
const clamp = (v, a, b) => (v < a ? a : v > b ? b : v);

// キーフォームの間の補間(キーは -1 / 0 / +1 の 3 個)。形を保つ 3 次エルミート(PCHIP):
// 3 個が一直線なら直線、真ん中が谷や山(左右どちらへ向いても同じ向きに動く点)なら真ん中でなめらかに折り返す(V 字の角が出ない)、
// 片側だけ動く値(0, 0, 1)は行き過ぎずにそっと動き出す。Cubism の折れ線の補間より、正面を通る時の動きがなめらか
export function pchip3(fm, f0, fp, a) {
  const d0 = f0 - fm, d1 = fp - f0;
  if (d0 === 0 && d1 === 0) return f0;
  const m0 = d0 * d1 > 0 ? 2 * d0 * d1 / (d0 + d1) : 0;
  let y0, y1, t, ma, mb;
  if (a < 0) {
    t = a + 1; y0 = fm; y1 = f0; mb = m0;
    ma = (3 * d0 - d1) / 2;
    if (ma * d0 <= 0) ma = 0; else if (d0 * d1 <= 0 && Math.abs(ma) > 3 * Math.abs(d0)) ma = 3 * d0;
  } else {
    t = a; y0 = f0; y1 = fp; ma = m0;
    mb = (3 * d1 - d0) / 2;
    if (mb * d1 <= 0) mb = 0; else if (d0 * d1 <= 0 && Math.abs(mb) > 3 * Math.abs(d1)) mb = 3 * d1;
  }
  t = clamp(t, 0, 1);
  const t2 = t * t, t3 = t2 * t;
  return (2 * t3 - 3 * t2 + 1) * y0 + (t3 - 2 * t2 + t) * ma + (-2 * t3 + 3 * t2) * y1 + (t3 - t2) * mb;
}
// 折れ線の補間(濃さ・描く順に使う)
export function lin3(fm, f0, fp, a) { return a < 0 ? f0 + (fm - f0) * Math.min(1, -a) : f0 + (fp - f0) * Math.min(1, a); }

// キーごとの値(angleX × angleY = 3 × 3 個)。forms = { "ax,ay": 値の配列 }。無いキーは:
// 真ん中 "0,0" = base、軸のキー("1,0" など)= 真ん中と同じ、斜め("1,1" など)= 2 つの軸のキーの足し合わせ
const KF_KEYS = [-1, 0, 1];
export function kfTable(forms, base) {
  const n = base.length, F = new Float32Array(9 * n);
  const get = (ix, iy) => forms && forms[KF_KEYS[ix] + ',' + KF_KEYS[iy]];
  const put = (ix, iy, arr) => {
    if (arr.length !== n) throw new Error('キーフォームの長さが違います: ' + arr.length + ' / ' + n);
    F.set(arr, (iy * 3 + ix) * n);
  };
  const at = (ix, iy, c) => F[(iy * 3 + ix) * n + c];
  put(1, 1, get(1, 1) || base);
  for (const i of [0, 2]) {
    put(i, 1, get(i, 1) || F.subarray(4 * n, 5 * n));
    put(1, i, get(1, i) || F.subarray(4 * n, 5 * n));
  }
  for (const ix of [0, 2]) for (const iy of [0, 2]) {
    const g = get(ix, iy);
    if (g) put(ix, iy, g);
    else for (let c = 0; c < n; c++) F[(iy * 3 + ix) * n + c] = at(ix, 1, c) + at(1, iy, c) - at(1, 1, c);
  }
  return { n, F };
}
export function kfEval(T, ax, ay, out, f = pchip3) {
  const { n, F } = T;
  for (let c = 0; c < n; c++) {
    const g0 = f(F[c], F[n + c], F[2 * n + c], ax);
    const g1 = f(F[3 * n + c], F[4 * n + c], F[5 * n + c], ax);
    const g2 = f(F[6 * n + c], F[7 * n + c], F[8 * n + c], ax);
    out[c] = f(g0, g1, g2, ay);
  }
  return out;
}

const DEF_PARAMS = ['angleX', 'angleY'];

// 定義 → 木。返す物 { defs: [デフォーマ…], byName }。親が無い名前は誤り
export function buildTree(defsJson) {
  const byName = {};
  for (const [name, d] of Object.entries(defsJson || {})) {
    const params = d.params || DEF_PARAMS;
    if (d.type === 'rotation') {
      const vec = (f) => [f.angle || 0, f.dx || 0, f.dy || 0, f.scale ?? 1];
      const forms = Object.fromEntries(Object.entries(d.forms || {}).map(([k, f]) => [k, vec(f)]));
      byName[name] = {
        name, type: 'rotation', params, pivot: d.pivot, attach: d.attach || null, hang: !!d.hang, T: kfTable(forms, [0, 0, 0, 1]), cur: new Float32Array([0, 0, 0, 1]), cos: 1, sin: 0, px: NaN, py: NaN, parent: null,
        linear: d.linear ? [forms['1,0'] || [0, 0, 0, 1], forms['0,1'] || [0, 0, 0, 1]] : null,
      };
    } else {
      const n = (d.cols + 1) * (d.rows + 1) * 2;
      byName[name] = {
        name, type: 'warp', params, pointwise: d.children === 'deform', cols: d.cols, rows: d.rows, x0: d.box[0], y0: d.box[1], w: d.box[2] - d.box[0], h: d.box[3] - d.box[1], gain: d.gain ?? 1, extrap: d.extrap || null, straight: d.straight ?? null,
        T: kfTable(d.forms, new Float32Array(n)), cur: new Float32Array(n), px: NaN, py: NaN, parent: null,
        linear: d.linear ? [Float32Array.from((d.forms || {})['1,0'] || new Array(n).fill(0)), Float32Array.from((d.forms || {})['0,1'] || new Array(n).fill(0))] : null,
      };
    }
  }
  for (const [name, d] of Object.entries(defsJson || {})) {
    if (d.parent && !byName[d.parent]) throw new Error('cubism: 親のデフォーマが無い: ' + d.parent);
    byName[name].parent = d.parent ? byName[d.parent] : null;
    if (d.plus && (!byName[d.plus] || byName[d.plus].type !== 'warp' || byName[name].type !== 'warp')) throw new Error('cubism: plus の相手のワープが無い: ' + name + ' → ' + d.plus);
    byName[name].plus = d.plus ? byName[d.plus] : null;
  }
  for (const d of Object.values(byName)) {          // 親子が輪になっていないか
    const seen = new Set();
    for (let p = d; p; p = p.parent) { if (seen.has(p)) throw new Error('cubism: デフォーマの親子が輪になっている: ' + d.name); seen.add(p); }
  }
  return { defs: Object.values(byName), byName };
}

// 今のパラメータの値で、全部のデフォーマの形を決める。read(名前) → 値。同じ値なら計算し直さない
export function syncTree(tree, read) {
  for (const d of tree.defs) {
    const a = read(d.params[0]) || 0, b = read(d.params[1]) || 0;
    if (d.px === a && d.py === b) continue;
    d.px = a; d.py = b;
    if (d.linear && d.type === 'warp') { const [X, Y] = d.linear, c = d.cur; for (let i = 0; i < c.length; i++) c[i] = a * X[i] + b * Y[i]; continue; }
    if (d.linear) { const [X, Y] = d.linear, c = d.cur; for (let i = 0; i < 3; i++) c[i] = a * X[i] + b * Y[i]; c[3] = 1 + a * (X[3] - 1) + b * (Y[3] - 1); } else kfEval(d.T, a, b, d.cur);
    if (d.type === 'rotation') { const t = d.cur[0] * Math.PI / 180; d.cos = Math.cos(t); d.sin = Math.sin(t); }
  }
}

// ワープ d の、点 (x, y) でのずれ。o に [dx, dy]。jac を渡すと、ずれの傾き [∂dx/∂x, ∂dx/∂y, ∂dy/∂x, ∂dy/∂y] も入れる(箱の外へ出た向きの傾きは 0)
export function warpAt(d, x, y, o, jac, plusOff) {
  const c = d.cur, uu = (x - d.x0) / d.w, vv = (y - d.y0) / d.h;
  // 箱の外: ふつうは箱の端と同じ動き(公式の決まり)。extrap に向き(top / bottom / left / right)があれば、その向きだけは、端の 1 マスの傾きのまま外へ続ける
  // (首の絵を箱の上へ伸ばした時、箱の端で縁が折れないように。F64)
  const X = d.extrap;
  const u = (X ? clamp(uu, X.left ? -9 : 0, X.right ? 9 : 1) : clamp(uu, 0, 1)) * d.cols, v = (X ? clamp(vv, X.top ? -9 : 0, X.bottom ? 9 : 1) : clamp(vv, 0, 1)) * d.rows;
  const i = clamp(Math.floor(u), 0, d.cols - 1), j = clamp(Math.floor(v), 0, d.rows - 1);
  const fu = u - i, fv = v - j, a = (j * (d.cols + 1) + i) * 2, b = a + (d.cols + 1) * 2;
  const w00 = (1 - fu) * (1 - fv), w10 = fu * (1 - fv), w01 = (1 - fu) * fv, w11 = fu * fv;
  o[0] = (c[a] * w00 + c[a + 2] * w10 + c[b] * w01 + c[b + 2] * w11) * d.gain;
  o[1] = (c[a + 1] * w00 + c[a + 3] * w10 + c[b + 1] * w01 + c[b + 3] * w11) * d.gain;
  // straight = 行の番号 r(首。F64。じゅんが縁に引いた線): r 行目より上では、左右の縁を「r 行目の 1 マスの傾きのまま上へまっすぐ続けた線」より内側へ入れない。
  // 上の方のマスは頭について横へ引かれるので、そのままだと縁が途中で内側へ折れる。外側(左半分は左・右半分は右)へ出る時だけ、縁に近いほど強く、まっすぐな線へ寄せる
  if (d.straight != null && v < d.straight) {
    const r = d.straight, f2 = v - r, a2 = (r * (d.cols + 1) + i) * 2, b2 = a2 + (d.cols + 1) * 2;      // f2 < 0 = r 行目の上へ外挿
    const sx = ((c[a2] * (1 - fu) + c[a2 + 2] * fu) * (1 - f2) + (c[b2] * (1 - fu) + c[b2 + 2] * fu) * f2) * d.gain;
    const side = uu < 0.5 ? -1 : 1, dx = sx - o[0];
    if (dx * side > 0) o[0] += dx * clamp(Math.abs(uu - 0.5) * 2, 0, 1) * clamp((r - v) / 0.5, 0, 1);
  }
  if (d.plus && !plusOff) {          // 足すキー(plus): 同じ点で読んで足す
    const e = _p, f = jac ? _pj : null;
    warpAt(d.plus, x, y, e, f, true);
    o[0] += e[0]; o[1] += e[1];
    if (jac) { _jacOf(d, c, a, b, fu, fv, uu, vv, jac); for (let k = 0; k < 4; k++) jac[k] += f[k]; return o; }
    return o;
  }
  if (jac) _jacOf(d, c, a, b, fu, fv, uu, vv, jac);
  return o;
}
const _p = [0, 0], _pj = [0, 0, 0, 0];
function _jacOf(d, c, a, b, fu, fv, uu, vv, jac) {
  {
    const kx = uu < 0 || uu > 1 ? 0 : d.cols / d.w * d.gain, ky = vv < 0 || vv > 1 ? 0 : d.rows / d.h * d.gain;
    jac[0] = ((c[a + 2] - c[a]) * (1 - fv) + (c[b + 2] - c[b]) * fv) * kx;
    jac[1] = ((c[b] - c[a]) * (1 - fu) + (c[b + 2] - c[a + 2]) * fu) * ky;
    jac[2] = ((c[a + 3] - c[a + 1]) * (1 - fv) + (c[b + 3] - c[b + 1]) * fv) * kx;
    jac[3] = ((c[b + 1] - c[a + 1]) * (1 - fu) + (c[b + 3] - c[a + 3]) * fu) * ky;
  }
}

const _d = [0, 0], _j = [0, 0, 0, 0];
// 1 点を、デフォーマ D から親へ順に写す。out に [x, y]。syncTree の後に呼ぶ
// hang = その点が垂れている分 px(hang の印がある回転だけが使う)。stop = そのデフォーマの手前で止める(省くと根まで)
export function treePoint(x, y, D, out, hang = 0, stop = null) {
  // rigid = 回転デフォーマを抜けて、ワープの親に入った後。そこから上のワープは、点ごとの変形ではなく、支点 (ox, oy) の移動と、その場所の回り具合で、支点からの腕 (vx, vy) を回す
  let rigid = false, ox = 0, oy = 0, vx = 0, vy = 0;
  for (let d = D; d && d !== stop; d = d.parent) {
    const c = d.cur;
    if (d.type === 'warp') {
      if (rigid && d.pointwise) { rigid = false; x = ox + vx; y = oy + vy; }
      if (!rigid) { warpAt(d, x, y, _d); x += _d[0]; y += _d[1]; continue; }
      warpAt(d, ox, oy, _d, _j);
      // 回り具合: ずれの傾きを足した写し [[1 + j0, j1], [j2, 1 + j3]] の、回転の成分
      const t = Math.atan2(_j[2] - _j[1], 2 + _j[0] + _j[3]), cs = Math.cos(t), sn = Math.sin(t);
      ox += _d[0]; oy += _d[1];
      const tx = vx * cs - vy * sn; vy = vx * sn + vy * cs; vx = tx;
    } else if (!rigid) {
      const hg = d.hang ? hang : 0, rx = x - d.pivot[0], ry = y - hg - d.pivot[1];
      x = d.pivot[0] + c[1] + (rx * d.cos - ry * d.sin) * c[3];
      y = d.pivot[1] + c[2] + (rx * d.sin + ry * d.cos) * c[3] + hg;
      if (d.parent && d.parent.type === 'warp' && d.attach !== 'deform') { rigid = true; ox = d.pivot[0] + c[1]; oy = d.pivot[1] + c[2]; vx = x - ox; vy = y - oy; }
    } else {
      const rx = ox - d.pivot[0], ry = oy - d.pivot[1];
      ox = d.pivot[0] + c[1] + (rx * d.cos - ry * d.sin) * c[3];
      oy = d.pivot[1] + c[2] + (rx * d.sin + ry * d.cos) * c[3];
      const tx = (vx * d.cos - vy * d.sin) * c[3]; vy = (vx * d.sin + vy * d.cos) * c[3]; vx = tx;
    }
  }
  out[0] = rigid ? ox + vx : x; out[1] = rigid ? oy + vy : y;
  return out;
}

// 親子の並び(根 → 自分)の名前
export function treeChain(D) {
  const names = [];
  for (let d = D; d; d = d.parent) names.unshift(d.name);
  return names;
}

// はみ出し: 親がワープの、子のワープの箱が、親の箱から出ている量 px(出ている物だけ)。アートメッシュ(レイヤー)のはみ出しは道具 kf_tool.py tree が絵から数える
export function overflow(tree) {
  const out = [];
  for (const d of tree.defs) {
    const p = d.parent;
    if (!p || p.type !== 'warp' || d.type !== 'warp') continue;
    const r = { name: d.name, parent: p.name, left: Math.max(0, p.x0 - d.x0), top: Math.max(0, p.y0 - d.y0), right: Math.max(0, d.x0 + d.w - (p.x0 + p.w)), bottom: Math.max(0, d.y0 + d.h - (p.y0 + p.h)) };
    if (r.left || r.top || r.right || r.bottom) out.push(r);
  }
  return out;
}

// 胸がふくらむ呼吸の形(F68)。いっぱいに吸った時(breath = 1)に、点 (x, y) が動く量を、肩の持ち上がり 1px あたりで o に [dx, dy](実行時に breath.px を掛ける)。
// B = rig.json の breath { topY, bottomY, chest { cx, halfW, liftY, widen, widenY [上, 山, 下], outer [内, 外], shoulder, shoulderY [上, 山, 下] } }
//   縦: liftY より上(肩・胸の上)は 1 上がり、そこから絵の下の端 bottomY へ向けてなめらかに 0(胸は肩とほぼ一緒に上がり、お腹が伸びる。下の端は動かない)
//   横: 胸の高さ(widenY の山)で、体の真ん中 cx から外へ widen(真ん中 0・胴の端 halfW で最大。その外の腕は同じだけ外へ、outer の外で 0 = 画面の端は動かない)
//   肩: 肩の先(真ん中から halfW 離れた所)は shoulder だけ余分に上がる(真ん中は 0)
// 頭は、この形では動かさない(頭の側の木は breathHead の子。胸と肩より小さく、遅れて動く)
const _ss = (a, b, x) => { const t = clamp((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t); };
const _bell = (r, y) => _ss(r[0], r[1], y) * (1 - _ss(r[1], r[2], y));
export function breathForm(B, x, y, o) {
  const C = B.chest, u = (x - C.cx) / C.halfW, au = Math.abs(u), ax = Math.abs(x - C.cx);
  const out = C.outer ? 1 - _ss(C.outer[0], C.outer[1], ax) : 1;
  o[0] = (C.widen || 0) * _bell(C.widenY, y) * clamp(u, -1, 1) * out;
  o[1] = -(1 - _ss(C.liftY ?? B.topY, B.bottomY, y)) - (C.shoulder || 0) * Math.min(1, au) ** 2 * _bell(C.shoulderY, y) * out;
  return o;
}
