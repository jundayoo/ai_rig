import { test } from 'node:test';
import assert from 'node:assert/strict';
import { buildTree, syncTree, treePoint, treeChain, overflow } from '../runtime/deformers.js';

const near = (a, b, e = 1e-6) => assert.ok(Math.hypot(a[0] - b[0], a[1] - b[1]) < e, `${a} vs ${b}`);
// 2×2 の格子で、右へ行くほど下へずれる形(= 少し回る形)のワープ。箱は [0,0]〜[100,100]
const shearForm = (k) => { const F = []; for (let j = 0; j <= 2; j++) for (let i = 0; i <= 2; i++) F.push(0, k * i * 50); return F; };
const moveForm = (dx, dy) => { const F = []; for (let n = 0; n < 9; n++) F.push(dx, dy); return F; };
const read = (v) => (n) => v[n] ?? 0;

test('親が無いワープ: キーの形の分だけ点が動く。キーは自分のパラメータで決まる', () => {
  const T = buildTree({ w: { type: 'warp', box: [0, 0, 100, 100], cols: 2, rows: 2, params: ['bodyX', 'bodyY'], forms: { '1,0': moveForm(10, 0), '0,1': moveForm(0, -6) } } });
  syncTree(T, read({ bodyX: 1, bodyY: 0, angleX: 1 }));
  near(treePoint(30, 40, T.byName.w, [0, 0]), [40, 40]);
  syncTree(T, read({ bodyX: 0, bodyY: 1 }));
  near(treePoint(30, 40, T.byName.w, [0, 0]), [30, 34]);
  syncTree(T, read({ angleX: 1 }));          // 首の向きでは動かない(params が体の向き)
  near(treePoint(30, 40, T.byName.w, [0, 0]), [30, 40]);
});

test('params を書かないデフォーマは、首の向き(angleX, angleY)で動く', () => {
  const T = buildTree({ w: { type: 'warp', box: [0, 0, 100, 100], cols: 2, rows: 2, forms: { '1,0': moveForm(10, 0) } } });
  syncTree(T, read({ angleX: 1 }));
  near(treePoint(30, 40, T.byName.w, [0, 0]), [40, 40]);
});

test('ワープ(親)+ ワープ(子): 子の点は、親の形に合わせて変形する', () => {
  const T = buildTree({
    p: { type: 'warp', box: [0, 0, 100, 100], cols: 2, rows: 2, params: ['bodyX', 'bodyY'], forms: { '1,0': shearForm(0.2) } },
    c: { type: 'warp', parent: 'p', box: [0, 0, 100, 100], cols: 2, rows: 2, forms: { '1,0': moveForm(10, 0) } },
  });
  syncTree(T, read({ bodyX: 1, angleX: 1 }));
  // 子で x が 30 → 40。親は x = 40 の所のずれ(0.2 × 40 = 8)を足す
  near(treePoint(30, 40, T.byName.c, [0, 0]), [40, 48]);
});

test('回転(親)+ 回転(子): 関節がつながる', () => {
  const T = buildTree({
    a: { type: 'rotation', pivot: [0, 0], params: ['s', 'none'], forms: { '1,0': { angle: 90 } } },
    b: { type: 'rotation', parent: 'a', pivot: [10, 0], params: ['e', 'none'], forms: { '1,0': { angle: 90 } } },
  });
  syncTree(T, read({ s: 1, e: 1 }));
  // 子: (20,0) を (10,0) のまわりに 90 度 → (10,10)。親: 原点のまわりに 90 度 → (-10,10)
  near(treePoint(20, 0, T.byName.b, [0, 0]), [-10, 10]);
});

test('ワープ(親)+ 回転(子): 子は変形されず、移動と回転だけ(公式の決まり)', () => {
  const T = buildTree({
    w: { type: 'warp', box: [0, 0, 100, 100], cols: 2, rows: 2, params: ['bodyX', 'bodyY'], forms: { '1,0': shearForm(0.2) } },
    r: { type: 'rotation', parent: 'w', pivot: [50, 50], forms: {} },
  });
  syncTree(T, read({ bodyX: 1 }));
  const o = treePoint(50, 50, T.byName.r, [0, 0]).slice();          // 支点: 親のずれの分だけ動く
  near(o, [50, 60]);
  // 支点から離れた 2 点の間の長さが変わらない(変形されていない)。向きは、親のその場所の回り具合だけ回る
  const a = treePoint(50, 30, T.byName.r, [0, 0]).slice(), b = treePoint(70, 50, T.byName.r, [0, 0]).slice();
  assert.ok(Math.abs(Math.hypot(a[0] - o[0], a[1] - o[1]) - 20) < 1e-6);
  assert.ok(Math.abs(Math.hypot(b[0] - o[0], b[1] - o[1]) - 20) < 1e-6);
  assert.ok(Math.abs((a[0] - o[0]) * (b[0] - o[0]) + (a[1] - o[1]) * (b[1] - o[1])) < 1e-6, '直角のまま');
  assert.ok(b[1] - o[1] > 1, '親が右下がりに傾いた分、子も同じ向きへ回る');
  // 点ごとに変形する時(公式と違う。attach: "deform")は、長さが変わる
  const T2 = buildTree({
    w: { type: 'warp', box: [0, 0, 100, 100], cols: 2, rows: 2, params: ['bodyX', 'bodyY'], forms: { '1,0': shearForm(0.2) } },
    r: { type: 'rotation', parent: 'w', pivot: [50, 50], forms: {}, attach: 'deform' },
  });
  syncTree(T2, read({ bodyX: 1 }));
  near(treePoint(70, 50, T2.byName.r, [0, 0]), [70, 64]);
});

test('ワープ(親)+ 回転(子)の下のワープ: 中で変形してから、まとめて移動と回転', () => {
  const T = buildTree({
    w: { type: 'warp', box: [0, 0, 100, 100], cols: 2, rows: 2, params: ['bodyX', 'bodyY'], forms: { '1,0': moveForm(7, 3) } },
    r: { type: 'rotation', parent: 'w', pivot: [50, 50], forms: {} },
    c: { type: 'warp', parent: 'r', box: [0, 0, 100, 100], cols: 2, rows: 2, forms: { '1,0': moveForm(10, 0) } },
  });
  syncTree(T, read({ bodyX: 1, angleX: 1 }));
  near(treePoint(30, 40, T.byName.c, [0, 0]), [47, 43]);
});

test('回転(親)+ ワープ(子): 回りながら形も変わる', () => {
  const T = buildTree({
    r: { type: 'rotation', pivot: [0, 0], forms: { '1,0': { angle: 90 } } },
    c: { type: 'warp', parent: 'r', box: [0, 0, 100, 100], cols: 2, rows: 2, forms: { '1,0': moveForm(10, 0) } },
  });
  syncTree(T, read({ angleX: 1 }));
  near(treePoint(10, 0, T.byName.c, [0, 0]), [0, 20]);
});

test('親子の並び(根 → 自分)と、親が無い時の誤り', () => {
  const T = buildTree({ a: { type: 'rotation', pivot: [0, 0] }, b: { type: 'rotation', parent: 'a', pivot: [0, 0] } });
  assert.deepEqual(treeChain(T.byName.b), ['a', 'b']);
  assert.throws(() => buildTree({ b: { type: 'rotation', parent: 'zz', pivot: [0, 0] } }), /親のデフォーマが無い/);
});

test('はみ出し: 親がワープの子の箱が、親の箱から出ている量を数える。親が回転なら数えない', () => {
  const T = buildTree({
    p: { type: 'warp', box: [0, 0, 100, 100], cols: 2, rows: 2 },
    c: { type: 'warp', parent: 'p', box: [-10, 20, 80, 130], cols: 2, rows: 2 },
    r: { type: 'rotation', pivot: [0, 0] },
    d: { type: 'warp', parent: 'r', box: [-500, 0, 100, 100], cols: 2, rows: 2 },
  });
  const o = overflow(T);
  assert.deepEqual(o, [{ name: 'c', parent: 'p', left: 10, top: 0, right: 0, bottom: 30 }]);
});

test('linear: 値に比例して動く(±1 の外でも止まらない)。付けないと ±1 で止まる', () => {
  const def = (linear) => ({ w: { type: 'warp', box: [0, 0, 100, 100], cols: 2, rows: 2, params: ['breath', null], linear, forms: { '1,0': moveForm(0, -6) } } });
  const A = buildTree(def(true)), B = buildTree(def(false));
  syncTree(A, read({ breath: 1.5 })); syncTree(B, read({ breath: 1.5 }));
  near(treePoint(30, 40, A.byName.w, [0, 0]), [30, 31]);
  near(treePoint(30, 40, B.byName.w, [0, 0]), [30, 34]);
  syncTree(A, read({ breath: -0.5 }));
  near(treePoint(30, 40, A.byName.w, [0, 0]), [30, 43]);
});

test('値に比例して回る回転(linear): 角度 = 値 × 「+1 の時の角度」', () => {
  const T = buildTree({ r: { type: 'rotation', pivot: [0, 0], params: ['angleZ', null], linear: true, forms: { '1,0': { angle: 10 } } } });
  syncTree(T, read({ angleZ: 9 }));          // 90 度(±1 の外でも止まらない)
  near(treePoint(10, 0, T.byName.r, [0, 0]), [0, 10]);
  syncTree(T, read({ angleZ: -9 }));
  near(treePoint(10, 0, T.byName.r, [0, 0]), [0, -10]);
});

test('垂れる所は回さない(hang): 回転に hang の印がある時、垂れている分(下へ何 px か)を引いた点として回し、後で足す', () => {
  const T = buildTree({ r: { type: 'rotation', pivot: [0, 0], params: ['angleZ', null], linear: true, hang: true, forms: { '1,0': { angle: 90 } } } });
  syncTree(T, read({ angleZ: 1 }));
  // (10, 30) の点が、垂れ始めの高さ(10, 0)から 30px 垂れている → (10, 0) を回した (0, 10) の 30px 下
  near(treePoint(10, 30, T.byName.r, [0, 0], 30), [0, 40]);
  near(treePoint(10, 30, T.byName.r, [0, 0]), [-30, 10]);          // 渡さなければ、ふつうに回る
});

test('途中で止める(stop): その親の手前までを写す(2 つの親の間をつなぐ部品が、片方の鎖だけを通す時)', () => {
  const T = buildTree({
    a: { type: 'warp', box: [0, 0, 100, 100], cols: 2, rows: 2, params: ['bodyX', null], forms: { '1,0': moveForm(100, 0) } },
    b: { type: 'warp', parent: 'a', box: [0, 0, 100, 100], cols: 2, rows: 2, forms: { '1,0': moveForm(10, 0) } },
  });
  syncTree(T, read({ bodyX: 1, angleX: 1 }));
  near(treePoint(30, 40, T.byName.b, [0, 0], 0, T.byName.a), [40, 40]);
  near(treePoint(30, 40, T.byName.b, [0, 0]), [140, 40]);
});

test('ワープの children: "deform" = 回転の子も点ごとに変形する(公式と違う。前からの見た目を保つ時だけ)', () => {
  const def = (children) => ({
    top: { type: 'warp', box: [0, 0, 100, 100], cols: 2, rows: 2, params: ['bodyZ', null], children, forms: { '1,0': shearForm(0.2) } },
    mid: { type: 'warp', parent: 'top', box: [0, 0, 100, 100], cols: 2, rows: 2, params: ['breath', null], forms: { '1,0': moveForm(0, -6) } },
    r: { type: 'rotation', parent: 'mid', pivot: [50, 50], forms: {} },
  });
  const A = buildTree(def('deform')), B = buildTree(def(undefined));
  for (const T of [A, B]) syncTree(T, read({ bodyZ: 1, breath: 1 }));
  // mid(呼吸)は公式どおり: 支点の分だけ動く。top は点ごと: x = 70 の所のずれ 14 を足す
  near(treePoint(70, 50, A.byName.r, [0, 0]), [70, 44 + 14]);
  // 印が無ければ top も公式どおり: 支点 (50, 44) のずれ 10 と、その場所の回り具合
  const p = treePoint(70, 50, B.byName.r, [0, 0]);
  assert.ok(Math.abs(Math.hypot(p[0] - 50, p[1] - 54) - 20) < 1e-6);
});

test('plus: 1 つのデフォーマに、別のパラメータのキーを足す(同じ点で読んだずれを足し合わせる。順にかけない)', () => {
  const T = buildTree({
    lean: { type: 'warp', box: [0, 0, 100, 100], cols: 2, rows: 2, params: ['bodyX', null], forms: { '1,0': shearForm(0.2) } },
    neck: { type: 'warp', box: [0, 0, 100, 100], cols: 2, rows: 2, plus: 'lean', forms: { '1,0': moveForm(10, 0) } },
  });
  syncTree(T, read({ angleX: 1, bodyX: 1 }));
  // 首振りのキーで x + 10、体のキーは「元の点 x = 30」の所のずれ 6(順にかけると x = 40 の所の 8 になる)
  near(treePoint(30, 40, T.byName.neck, [0, 0]), [40, 46]);
  assert.throws(() => buildTree({ a: { type: 'warp', box: [0, 0, 1, 1], cols: 1, rows: 1, plus: 'zz' } }), /plus/);
});

// ---------- 胸がふくらむ呼吸(F68「呼吸は胸が動いた方がいいんじゃない?」)----------
import { breathForm } from '../runtime/deformers.js';
import { readFileSync as _rf } from 'node:fs';
const BREATH_MODELS = ['ai4', 'ai4t', 'ai5', 'ai6'];
const rigOf = (m) => JSON.parse(_rf(new URL(`../models/${m}/rig.json`, import.meta.url), 'utf8'));

test('呼吸の形: 胸は横に広がり(左右対称・真ん中は動かない)、肩と胸の上は上がり、絵の下の端と画面の左右の端は動かない', () => {
  for (const m of BREATH_MODELS) {
    const B = rigOf(m).breath, C = B.chest, o = [0, 0], at = (x, y) => { breathForm(B, x, y, o); return [o[0] * B.px, o[1] * B.px]; };
    assert.ok(C, m + ': breath.chest がある');
    const peak = C.widenY[1];
    // 横: 真ん中 0・左右対称・胴の端で最大・胸の高さが山
    assert.ok(Math.abs(at(C.cx, peak)[0]) < 1e-9);
    const l = at(C.cx - C.halfW, peak)[0], r = at(C.cx + C.halfW, peak)[0];
    assert.ok(r > 0.5 && Math.abs(l + r) < 1e-9, `${m}: 胸の横の広がり ${l} / ${r}`);
    assert.ok(Math.abs(r - C.widen * B.px) < 1e-9);
    assert.ok(Math.abs(at(C.cx + C.halfW, C.widenY[0])[0]) < 1e-9 && Math.abs(at(C.cx + C.halfW, C.widenY[2])[0]) < 1e-9, m + ': 広がりは胸の高さだけ');
    assert.ok(at(C.cx + C.halfW / 2, peak)[0] < r && at(C.cx + C.halfW / 2, peak)[0] > 0, m + ': 真ん中から端へ、なだらかに増える');
    // 縦: 胸の上は px、胸(山)は肩の 7 割以上、下の端は 0。上から下へ、戻らない
    assert.ok(Math.abs(at(C.cx, C.liftY - 10)[1] + B.px) < 1e-9);
    assert.ok(at(C.cx, peak)[1] < -0.7 * B.px, m + ': 胸は肩とほぼ一緒に上がる ' + at(C.cx, peak)[1]);
    assert.ok(Math.abs(at(C.cx, B.bottomY)[1]) < 1e-9);
    for (let y = 0, prev = -Infinity; y <= B.bottomY; y += 10) { const d = at(C.cx, y)[1]; assert.ok(d >= prev - 1e-9, `${m}: y ${y} で上がる量が戻る`); prev = d; }
    // 肩の先は、真ん中より余分に上がる(上がりすぎない: px の 1.5 倍まで)
    const tip = at(C.cx + C.halfW, C.shoulderY[1])[1], mid = at(C.cx, C.shoulderY[1])[1];
    assert.ok(tip < mid && tip > -1.5 * B.px, `${m}: 肩の先 ${tip} / 真ん中 ${mid}`);
    // 画面の左右の端・絵の下の端は動かない
    for (const y of [300, 500, 700, 900]) assert.ok(Math.abs(at(0, y)[0]) < 1e-9 && Math.abs(at(960, y)[0]) < 1e-9);
    for (let x = 0; x <= 960; x += 60) { const d = at(x, B.bottomY); assert.ok(Math.abs(d[0]) < 1e-9 && Math.abs(d[1]) < 1e-9); }
    // となりの点との差(布の伸び縮み)は 3% まで = 絵がつぶれない
    for (let y = 300; y < B.bottomY; y += 20) for (let x = 100; x < 860; x += 20) {
      const a = at(x, y), b = at(x + 20, y), c = at(x, y + 20);
      assert.ok(Math.abs(b[0] - a[0]) / 20 < 0.03 && Math.abs(c[1] - a[1]) / 20 < 0.03, `${m}: (${x}, ${y}) の伸び縮みが大きい`);
    }
  }
});

test('呼吸の強さ: ふだんは控えめ(肩 4px・胸の横 2px・頭 2px まで)で、深呼吸(breath = 1)はふだんの 1.5 倍以上。頭は胸・肩より小さく動く', () => {
  for (const m of BREATH_MODELS) {
    const B = rigOf(m).breath, C = B.chest;
    assert.ok(B.idle > 0 && B.idle <= 1 / 1.5, m + ': idle ' + B.idle);
    assert.ok(B.px * B.idle <= 4 && C.widen * B.px * B.idle <= 2 && B.head.px * B.idle <= 2, m + ': ふだんの呼吸が大きい');
    assert.ok(C.widen * B.px * B.idle >= 0.5, m + ': ふだんの呼吸で胸が動かない');
    assert.ok(B.head.px < B.px && B.head.lag > 0 && B.head.lag < 1, m + ': 頭は小さく・少し遅れて');
  }
});

test('呼吸の木: 頭と首は breathHead(頭の上下)の子・体は breath(胸)の子。breathHead は丸ごと同じだけ動く', () => {
  for (const m of BREATH_MODELS) {
    const X = rigOf(m).deformers;
    assert.equal(X.headTilt.parent, 'breathHead'); assert.equal(X.neckTilt.parent, 'breathHead');
    assert.equal(X.breathHead.parent, X.breath.parent); assert.equal(X.bodyFollow.parent, 'breath');
    assert.deepEqual(X.breathHead.params, ['breathHead', null]);
  }
  // 頭(回転)は breathHead の値だけで上下し、胸の値では動かない
  const T = buildTree({
    breath: { type: 'warp', box: [0, 0, 100, 100], cols: 1, rows: 1, params: ['breath', null], linear: true, forms: { '1,0': [0, -6, 0, -6, 0, 0, 0, 0] } },
    breathHead: { type: 'warp', box: [0, 0, 100, 100], cols: 1, rows: 1, params: ['breathHead', null], linear: true, gain: 3, forms: { '1,0': [0, -1, 0, -1, 0, -1, 0, -1] } },
    head: { type: 'rotation', parent: 'breathHead', pivot: [50, 40], params: ['angleZ', null], forms: {} },
  });
  const o = [0, 0];
  syncTree(T, (n) => ({ breath: 1, breathHead: 0 }[n] || 0)); treePoint(50, 10, T.byName.head, o); assert.deepEqual(o, [50, 10]);
  syncTree(T, (n) => ({ breath: 1, breathHead: 0.5 }[n] || 0)); treePoint(50, 10, T.byName.head, o); assert.ok(Math.abs(o[1] - 8.5) < 1e-6 && o[0] === 50);
});
