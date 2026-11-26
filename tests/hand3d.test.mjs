// 3D の手(runtime/hand3d.js): 向きに合う絵の選び方・左右の裏返し・設定が無いキャラは今のまま
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync, existsSync } from 'node:fs';
import { wrapPalm, pickFrames, frameMix, frameQuad, fillQuad, shapeName } from '../runtime/hand3d.js';
import { sampleGesture, GesturePlayer } from '../runtime/gestures.js';

const root = new URL('..', import.meta.url);
const J = (p) => JSON.parse(readFileSync(new URL(p, root), 'utf8'));
const F = [[-1, 0, 0, 10, 20, 5, 1], [-0.5, 20, 0, 6, 20, 3, 1], [0, 40, 0, 30, 20, 22, 1], [0.5, 80, 0, 8, 20, 4, 1]];

test('向きは 1 周でつながる(−1 以上 1 未満)', () => {
  assert.equal(wrapPalm(0), 0);
  assert.equal(wrapPalm(1), -1);
  assert.equal(wrapPalm(-1), -1);
  assert.ok(Math.abs(wrapPalm(1.25) - -0.75) < 1e-12);
  assert.ok(Math.abs(wrapPalm(-1.25) - 0.75) < 1e-12);
});

test('向きをはさむ 2 枚と割合を選ぶ', () => {
  assert.deepEqual(pickFrames(F, 0), [2, 3, 0]);
  assert.deepEqual(pickFrames(F, 0.25), [2, 3, 0.5]);
  assert.deepEqual(pickFrames(F, -0.75), [0, 1, 0.5]);
  assert.deepEqual(pickFrames(F, 0.75), [3, 0, 0.5]);          // 最後の絵の次は最初の絵(手の甲をまたぐ)
  assert.deepEqual(pickFrames(F, 1), [0, 1, 0]);               // +1 と −1 は同じ絵
  assert.deepEqual(pickFrames([F[2]], 0.3), [0, 0, 0]);
});

test('混ぜ方: 1 枚目はいつも濃さ 1(手が透けない)・区間の外は 1 枚だけ・blend なしは近い方', () => {
  assert.deepEqual(frameMix(F, 0.05, [0.25, 0.75]), [[2, 1]]);
  assert.deepEqual(frameMix(F, 0.45, [0.25, 0.75]), [[3, 1]]);
  const m = frameMix(F, 0.25, [0.25, 0.75]);
  assert.deepEqual(m[0], [2, 1]);
  assert.equal(m[1][0], 3);
  assert.ok(Math.abs(m[1][1] - 0.5) < 1e-9);
  assert.deepEqual(frameMix(F, 0.2, false), [[2, 1]]);
  assert.deepEqual(frameMix(F, 0.3, false), [[3, 1]]);
  // 向きを少しずつ回しても、絵の番号は 1 つずつしか進まない(跳ばない)
  let prev = null;
  for (let a = -1; a < 1; a += 0.01) {
    const top = frameMix(F, a, [0.25, 0.75]).at(-1)[0];
    if (prev !== null) assert.ok(top === prev || top === (prev + 1) % F.length, `a=${a}: ${prev} → ${top}`);
    prev = top;
  }
});

test('絵を置く四角: 手首の切り口が手首に来る・左手は手首を軸に裏返し', () => {
  const fr = [0, 40, 10, 30, 20, 22, 2], size = [100, 50];
  const r = frameQuad(fr, 2, size, [200, 300], 'r'), l = frameQuad(fr, 2, size, [700, 300], 'l');
  assert.deepEqual([r.x0, r.y0, r.x1, r.y1], [189, 299, 204, 309]);
  assert.deepEqual([r.u0, r.v0, r.u1, r.v1], [0.4, 0.2, 0.7, 0.6]);
  // 左: 手首からの横の距離が右と逆・絵の横の座標も逆
  assert.equal(l.x0 - 700, -(r.x1 - 200));
  assert.equal(l.x1 - 700, -(r.x0 - 200));
  assert.deepEqual([l.y0, l.y1], [r.y0, r.y1]);
  assert.deepEqual([l.u0, l.u1], [r.u1, r.u0]);
  // 同じ絵の同じ点(絵の座標 u)は、左右で手首から同じ距離・逆の向きに置かれる
  const n = 2, R = new Float32Array(18), RU = new Float32Array(18), L = new Float32Array(18), LU = new Float32Array(18);
  fillQuad(r, n, R, RU); fillQuad(l, n, L, LU);
  for (let k = 0; k < 18; k += 2) {
    const m = [0, 1, 2].map((i) => (Math.floor(k / 6) * 3 + (2 - i)) * 2)[(k / 2) % 3];          // 同じ行の、左右を逆にした頂点
    assert.ok(Math.abs(RU[k] - LU[m]) < 1e-6);
    assert.ok(Math.abs((R[k] - 200) + (L[m] - 700)) < 1e-4);
    assert.equal(R[k + 1], L[m + 1]);
  }
});

test('指の形の番号: 0・範囲の外・設定なしは 2D の手のまま', () => {
  const cfg = { shapes: ['open', 'flat'] };
  assert.equal(shapeName(cfg, 0), null);
  assert.equal(shapeName(cfg, 1), 'open');
  assert.equal(shapeName(cfg, 2.2), 'flat');
  assert.equal(shapeName(cfg, 3), null);
  assert.equal(shapeName(undefined, 1), null);
  assert.equal(shapeName({}, 1), null);
});

test('3D の手の設定が無いキャラ(ai4・ai4t・ai5)は今のまま・ai6 は絵がそろっている', () => {
  for (const m of ['ai4', 'ai4t', 'ai5']) assert.equal(J(`models/${m}/rig.json`).hand3d, undefined, m);
  const rig = J('models/ai6/rig.json'), H = rig.hand3d, meta = J('models/ai6/' + H.file);
  assert.ok(H.shapes.includes('flat') && H.shapes.includes('open'));
  for (const n of H.shapes) {
    const S = meta.shapes[n];
    assert.ok(S, n);
    assert.ok(existsSync(new URL('models/ai6/hand3d/' + S.file, root)), S.file);
    const A = S.frames.map((f) => f[0]);
    for (let i = 1; i < A.length; i++) assert.ok(A[i] > A[i - 1], '向きは小さい順');
    assert.ok(A[0] >= -1 && A.at(-1) < 1);
    // 手のひら正面 → 手の甲(0〜1)に 12 段以上・真横(±0.5)の前後は、ほかより細かい
    assert.ok(A.filter((a) => a >= 0).length >= 12, `${n}: ${A.filter((a) => a >= 0).length} 段`);
    const gap = (a) => { const [i0, i1] = pickFrames(S.frames, a); return ((S.frames[i1][0] - S.frames[i0][0]) % 2 + 2) % 2; };
    assert.ok(gap(0.51) < gap(0.05) && gap(-0.51) < gap(0.05), n);
    for (const f of S.frames) { assert.ok(f[1] >= 0 && f[2] >= 0 && f[1] + f[3] <= S.size[0] && f[2] + f[4] <= S.size[1]); assert.ok(f[5] > 0 && f[5] < f[3], '手首の切り口は絵の幅の中'); }
  }
  // 左右の手首は、画面の真ん中をはさんで対称に近い(左手 = 右手の裏返し)
  assert.ok(Math.abs((H.wrist.r[0] + H.wrist.l[0]) / 2 - 484) < 6 && H.wrist.r[1] === H.wrist.l[1]);
});

test('身振りの型: 指の形の番号(_h3d)は間をつながない・向き(_palm)はなめらか', () => {
  const G = { keys: [[0, { armR_h3d: 0, armR_palm: 0 }], [1, { armR_h3d: 2, armR_palm: -0.6 }], [2, { armR_h3d: 0, armR_palm: 0 }]] };
  for (const t of [0.1, 0.5, 0.9]) assert.equal(sampleGesture(G, t).armR_h3d, 0);
  for (const t of [1, 1.5, 1.99]) assert.equal(sampleGesture(G, t).armR_h3d, 2);
  const p = sampleGesture(G, 0.5).armR_palm;
  assert.ok(Math.abs(p - -0.3) < 1e-9);
  // 途中から出しても(今の値からつなぐ間も)番号は半端にならない
  const P = new GesturePlayer({ g: { ...G, up: 1, loop: [1, 1.5], release: 1.5 } });
  P.vals = { armR_h3d: 0, armR_palm: 0.4 };
  P.play('g');
  for (let i = 0; i < 80; i++) { const v = P.step(1 / 30); if (v) assert.ok(Number.isInteger(v.armR_h3d), `t=${i / 30}: ${v.armR_h3d}`); }
});

// ---- 拍手(models/ai6/rig.json の gestures.clap。source/hands3d/make_clap.py が書く)----
import { armPoint } from '../runtime/arms.js';
test('拍手: 左右同じ値・両端は下ろした姿・3D の手で手のひらが向かい合う・袖は交差しない', () => {
  const rig = J('models/ai6/rig.json'), G = rig.gestures.clap, K = G.keys, T = K.at(-1)[0];
  for (let i = 1; i < K.length; i++) assert.ok(K[i][0] >= K[i - 1][0]);
  for (const [, v] of K) for (const k in v) if (k.startsWith('armR_')) assert.equal(v[k], v['armL_' + k.slice(5)], k);
  for (const t of [0, T]) for (const [k, v] of Object.entries(sampleGesture(G, t))) if (!k.endsWith('_front')) assert.equal(v, 0, k);
  assert.ok(G.up > 0 && G.up <= G.loop[0] && G.loop[0] < G.loop[1] && G.loop[1] <= G.release && G.release < T);
  const a = sampleGesture(G, G.loop[0]), b = sampleGesture(G, G.loop[1]);
  for (const k in a) assert.ok(Math.abs(a[k] - b[k]) < 1e-6, k);
  const flat = rig.hand3d.shapes.indexOf('flat') + 1, mid = (rig.hand3d.wrist.r[0] + rig.hand3d.wrist.l[0]) / 2;
  let shut = 0;
  for (let t = 0; t <= T; t += 1 / 60) {
    const v = sampleGesture(G, t);
    assert.ok(Number.isInteger(v.armR_h3d) && v.armR_h3d >= 0 && v.armR_h3d <= rig.hand3d.shapes.length);
    // 手首は体の真ん中を越えない(右腕の手首は真ん中より画面の左・左腕は右 = 袖が X に交差しない)
    for (const sd of ['r', 'l']) {
      const P = sd === 'r' ? 'armR_' : 'armL_', Jn = { ...rig.arms[sd], side: sd };
      const w = armPoint(Jn.wrist[0], Jn.wrist[1], 'hand', Jn, { shoulder: v[P + 'shoulder'], elbow: v[P + 'elbow'], wrist: v[P + 'wrist'], short: v[P + 'short'], lift: v[P + 'lift'] }, [0, 0]);
      assert.ok(sd === 'r' ? w[0] < mid - 15 : w[0] > mid + 15, `t=${t.toFixed(2)} ${sd}: 手首 x ${w[0].toFixed(0)}`);
    }
    // 上げている間(up 〜 release)は、指をそろえた 3D の手で、手のひらが内向き・少しこちら向きの斜め(向き −0.45〜−0.25。1.55〜1.75 と同じ。真横 −0.5 では合わせない = 手が細く見える)
    if (t >= G.up && t <= G.release) {
      assert.equal(v.armR_h3d, flat);
      const p = ((v.armR_palm + 1) % 2 + 2) % 2 - 1;
      assert.ok(p >= -0.45 && p <= -0.25, `t=${t.toFixed(2)}: 向き ${p}`);
      if (p < -0.33) shut++;
    }
  }
  assert.ok(shut > 0);
});

test('手の大きさ(hsize): 倍率を変えても、手首の切り口は手首のまま・大きさだけ変わる', () => {
  const fr = [0, 40, 10, 30, 20, 22, 2], size = [100, 50];
  const a = frameQuad(fr, 2, size, [200, 300], 'r'), b = frameQuad(fr, 2 / 1.1, size, [200, 300], 'r');
  // 手首(絵の中の切り口の点)の場所: x0 + (x1 − x0) × 22 / 30
  const wx = (q) => q.x0 + (q.x1 - q.x0) * 22 / 30, wy = (q) => q.y0 + (q.y1 - q.y0) * 2 / 20;
  assert.ok(Math.abs(wx(a) - 200) < 1e-9 && Math.abs(wx(b) - 200) < 1e-9 && Math.abs(wy(a) - 300) < 1e-9 && Math.abs(wy(b) - 300) < 1e-9);
  assert.ok(Math.abs((b.x1 - b.x0) / (a.x1 - a.x0) - 1.1) < 1e-9);
});

test('拍手: 口を開ける(vowel + mouthOpen。両端は閉じる)・手首の袖口のレイヤーがある', () => {
  const rig = J('models/ai6/rig.json'), G = rig.gestures.clap, model = J('models/ai6/model.json');
  assert.equal(G.vowel, 'a');
  assert.equal(sampleGesture(G, 0).mouthOpen, 0);
  assert.equal(sampleGesture(G, G.keys.at(-1)[0]).mouthOpen, 0);
  assert.ok(sampleGesture(G, (G.up + G.release) / 2).mouthOpen > 0.5);
  for (const sd of ['r', 'l']) {
    const c = rig.layers['hand_wristcuff-' + sd];
    assert.deepEqual([c.arm.side, c.arm.seg, c.arm.hand, c.arm.over], [sd, 'hand', 'wcuff', true]);
    assert.ok(model.layers.some((l) => l.name === 'hand_wristcuff-' + sd));
  }
  // 並びの最後に足してある(golden の「何番目のレイヤー」がずれない)
  assert.deepEqual(model.layers.slice(-2).map((l) => l.name), ['hand_wristcuff-r', 'hand_wristcuff-l']);
  for (const m of ['ai4', 'ai4t', 'ai5']) assert.ok(!J(`models/${m}/model.json`).layers.some((l) => l.name.startsWith('hand_wristcuff')), m);
});
