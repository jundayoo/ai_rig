import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { sampleGesture, blendTo } from '../runtime/gestures.js';
import { handAlpha } from '../runtime/arms.js';
const rig = JSON.parse(readFileSync(new URL('../models/ai4/rig.json', import.meta.url)));
const G = rig.gestures;
for (const name of ['wave', 'peace']) {
  const keys = G[name].keys, T = keys.at(-1)[0];
  const side = name === 'wave' ? 'armR_' : 'armL_';
  test(`${name}: 最初と最後は下ろした姿`, () => {
    for (const v of Object.values(sampleGesture(G[name], 0))) assert.equal(v, 0);
    for (const v of Object.values(sampleGesture(G[name], T))) assert.equal(v, 0);
  });
  test(`${name}: 範囲外は null`, () => assert.equal(sampleGesture(G[name], T + 0.01), null));
  test(`${name}: どの時刻でも手の合計は 1・角度は点検の範囲内`, () => {
    for (let t = 0; t <= T; t += 0.01) {
      const v = sampleGesture(G[name], t);
      const h = v[side + 'hand'];
      assert.ok(Math.abs(handAlpha(h, 'rest') + handAlpha(h, 'open') + handAlpha(h, 'peace') - 1) < 1e-9);
      assert.ok(v[side + 'shoulder'] >= -30 && v[side + 'shoulder'] <= 150, `shoulder @${t}`);
      assert.ok(v[side + 'elbow'] >= 0 && v[side + 'elbow'] <= 160, `elbow @${t}`);
    }
  });
  test(`${name}: 0.01 秒で 6 度より跳ばない`, () => {
    let prev = sampleGesture(G[name], 0);
    for (let t = 0.01; t <= T; t += 0.01) {
      const v = sampleGesture(G[name], t);
      for (const k in v) if (!k.endsWith('_hand')) assert.ok(Math.abs(v[k] - prev[k]) <= 6, `${k} @${t}`);
      prev = v;
    }
  });
  test(`${name}: 手の差し替えは腕が上がってから(肩 + 肘 が 60 度を越えてから)`, () => {
    for (let t = 0; t <= T; t += 0.01) {
      const v = sampleGesture(G[name], t);
      if (Math.abs(v[side + 'hand']) > 0.02) assert.ok(v[side + 'shoulder'] + v[side + 'elbow'] > 60, `@${t}`);
    }
  });
}
test('関節ごとの遅れ(lag)は時刻をずらすだけで、最初と最後は変えない', () => {
  const g = { lag: { a: 0.1 }, keys: [[0, { a: 0, b: 0 }], [1, { a: 100, b: 100 }], [2, { a: 0, b: 0 }]] };
  const v = sampleGesture(g, 0.5);
  assert.ok(v.a < v.b, `${v.a} < ${v.b}`);                     // a は 0.1 秒遅れる
  assert.equal(sampleGesture(g, 0).a, 0);
  assert.equal(sampleGesture(g, 2).a, 0);
});
test('blendTo: 0 で from、1 で to', () => {
  assert.deepEqual(blendTo({ a: 10 }, { a: 30 }, 0), { a: 10 });
  assert.deepEqual(blendTo({ a: 10 }, { a: 30 }, 1), { a: 30 });
  assert.deepEqual(blendTo({ a: 10 }, { a: 30 }, 0.5), { a: 20 });
});

// ---- 身振りを出す係(GesturePlayer): 途中で次が来ても跳ばない
import { GesturePlayer } from '../runtime/gestures.js';
const DT = 1 / 120, LIMIT = 6 * DT / 0.01;       // 0.01 秒で 6 度まで
function run(player, script, seconds) {
  // script: { コマ番号: 身振りの名前 }。返り値: 毎コマの値の列
  const frames = [];
  let prev = {};
  for (let i = 0; i < seconds / DT; i++) {
    if (script[i]) player.play(script[i]);
    const v = player.step(DT) || {};
    for (const k of new Set([...Object.keys(v), ...Object.keys(prev)])) {
      const d = Math.abs((v[k] ?? 0) - (prev[k] ?? 0));
      if (k.endsWith('_hand')) assert.ok(Math.abs(v[k] ?? 0) <= 1 + 1e-9, `${k} の範囲 @${i}`);
      else assert.ok(d <= LIMIT + 1e-6, `${k} が跳んだ ${d.toFixed(2)} 度 @${(i * DT).toFixed(3)} 秒`);
    }
    frames.push(v); prev = v;
  }
  return frames;
}
test('手を振る途中でピース: 跳ばない・両方の腕が同時に動く・最後は下ろして終わる', () => {
  const p = new GesturePlayer(G);
  const f = run(p, { 0: 'wave', 60: 'peace' }, 4);
  const mid = f[110];                                 // ピースを出して 0.4 秒後
  assert.ok(mid.armR_shoulder + mid.armR_elbow > 100, '右腕はまだ振っている');
  assert.ok(mid.armL_shoulder + mid.armL_elbow > 60, '左腕が上がっている');
  assert.equal(p.name, null);
  assert.deepEqual(f.at(-1), {});
});
test('手を振るを連打(0.17 秒おきに 5 回): 跳ばない・腕は上げたまま振り続ける', () => {
  const p = new GesturePlayer(G);
  const f = run(p, { 0: 'wave', 20: 'wave', 40: 'wave', 60: 'wave', 80: 'wave' }, 4);
  for (let i = 60; i <= 100; i++) assert.ok(f[i].armR_shoulder + f[i].armR_elbow > 100, `上げたまま @${i}`);
  assert.equal(p.name, null);
});
test('同じ関節を使う別の身振りに替えても跳ばない(速さに合わせてつなぐ時間を延ばす)', () => {
  const g = {
    up: { keys: [[0, { a: 0 }], [0.4, { a: 150 }], [2, { a: 150 }], [2.5, { a: 0 }]] },
    side: { keys: [[0, { a: 0 }], [0.3, { a: 20 }], [1, { a: 20 }], [1.3, { a: 0 }]] },
  };
  const p = new GesturePlayer(g);
  run(p, { 0: 'up', 120: 'side' }, 4);
  assert.equal(p.name, null);
});
test('知らない名前は何もしない', () => {
  const p = new GesturePlayer(G);
  assert.equal(p.play('nope'), false);
  assert.equal(p.step(DT), null);
});
