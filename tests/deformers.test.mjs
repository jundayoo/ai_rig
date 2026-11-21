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
