import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { sampleGesture } from '../runtime/gestures.js';
import { armPoint } from '../runtime/arms.js';
import { handAlpha } from '../runtime/arms.js';
const rig = JSON.parse(readFileSync(new URL('../models/ai4/rig.json', import.meta.url)));
const G = rig.gestures;
for (const name of Object.keys(G)) {
  const keys = G[name].keys, T = keys.at(-1)[0];
  const side = Object.keys(keys[0][1])[0].slice(0, 5);          // その型が使う腕(armR_ か armL_)
  test(`${name}: キーの時刻は昇順・最初と最後のキーに全部の関節がある・loop と release と up が書いてある`, () => {
    for (let i = 1; i < keys.length; i++) assert.ok(keys[i][0] >= keys[i - 1][0], `時刻が前後 @${i}`);
    const all = new Set(keys.flatMap(([, v]) => Object.keys(v)));
    for (const k of all) { assert.ok(k in keys[0][1], `最初のキーに ${k}`); assert.ok(k in keys.at(-1)[1], `最後のキーに ${k}`); }
    const g = G[name];
    assert.ok(g.up > 0 && g.up <= g.loop[0] && g.loop[0] < g.loop[1] && g.loop[1] <= g.release && g.release < T);
    const a = sampleGesture(g, g.loop[0]), b = sampleGesture(g, g.loop[1]);
    for (const k in a) assert.ok(Math.abs(a[k] - b[k]) < 1e-6, `loop の両端で ${k} が同じ`);
  });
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
      assert.ok(v[side + 'elbow'] >= 0 && v[side + 'elbow'] <= 175, `elbow @${t}`);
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
// 手の先がどこまで外へ出たか(右腕 = 画面の左。x の最小)。手首と、手首から前腕の向きへ 190px 先(指先)の 2 点で見る
function reach(frames, sideKey) {
  const J = { ...rig.arms[sideKey === 'armR_' ? 'r' : 'l'], side: sideKey === 'armR_' ? 'r' : 'l' };
  const d = Math.hypot(J.wrist[0] - J.elbow[0], J.wrist[1] - J.elbow[1]);
  const tip = [J.wrist[0] + (J.wrist[0] - J.elbow[0]) / d * 190, J.wrist[1] + (J.wrist[1] - J.elbow[1]) / d * 190];
  let far = Infinity;
  for (const v of frames) {
    const ang = { shoulder: v[sideKey + 'shoulder'] ?? 0, elbow: v[sideKey + 'elbow'] ?? 0, wrist: v[sideKey + 'wrist'] ?? 0, short: v[sideKey + 'short'] ?? 0 };
    if (ang.shoulder + ang.elbow < 30) continue;                 // 下ろした姿(手は画面の下)は見ない
    for (const q of [J.wrist, tip]) {
      const o = armPoint(q[0], q[1], 'hand', J, ang, [0, 0]);
      far = Math.min(far, sideKey === 'armR_' ? o[0] : 960 - o[0]);
    }
  }
  return far;
}
for (const name of Object.keys(G)) {
  const sideKey = Object.keys(G[name].keys[0][1])[0].slice(0, 5), T = G[name].keys.at(-1)[0];
  test(`${name}: どの時刻に押し直しても、手は 1 回だけの時より外へ出ない(下ろしている途中の押し直しも)`, () => {
    const base = reach(run(new GesturePlayer(G), { 0: name }, T + 0.5), sideKey);
    for (let t = 0.05; t < T; t += 0.05) {
      const f = run(new GesturePlayer(G), { 0: name, [Math.round(t / DT)]: name }, 2 * T + 1);
      const r = reach(f, sideKey);
      assert.ok(r >= base - 15, `${t.toFixed(2)} 秒に押し直すと ${(base - r).toFixed(0)}px 余計に外へ`);
      assert.deepEqual(f.at(-1), {}, `${t.toFixed(2)} 秒の押し直しの後、下ろして終わる`);
    }
  });
}
test('手を振るを連打・押しっぱなし(0.1 秒おき)でも、腕は上げたまま手を振り続ける(止まらない)', () => {
  const p = new GesturePlayer(G), script = { 0: 'wave' };
  for (let i = 12; i <= 300; i += 12) script[i] = 'wave';
  const f = run(p, script, 6);
  const mid = f.slice(120, 300);                                 // 連打している間(1〜2.5 秒)
  for (const v of mid) assert.ok(v.armR_shoulder + v.armR_elbow > 100, '上げたまま');
  const w = mid.map((v) => v.armR_wrist);
  assert.ok(Math.max(...w) - Math.min(...w) >= 20, `手首が振れている(幅 ${(Math.max(...w) - Math.min(...w)).toFixed(1)} 度)`);
  assert.equal(p.name, null);
  assert.deepEqual(f.at(-1), {});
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

// ---- 関節のばね(follow): 目標の角度を、少し遅れて・少し行き過ぎてから追う(かたさを取る)
import { follow } from '../runtime/gestures.js';
test('ばね: 目標に落ち着く・行き過ぎは少しだけ(ζ 0.6 なら 1 割前後)・跳ばない', () => {
  const s = { x: 0, v: 0 }; let peak = 0, prev = 0;
  for (let i = 0; i < 240; i++) {
    follow(s, 100, 3.5, 0.6, 1 / 120);
    peak = Math.max(peak, s.x);
    assert.ok(Math.abs(s.x - prev) < 12, `跳んだ @${i}`);     // いきなり 100 度の目標でも、1 コマで 12 度まで
    prev = s.x;
  }
  assert.ok(peak > 102 && peak < 115, `行き過ぎ ${peak.toFixed(1)}`);
  assert.ok(Math.abs(s.x - 100) < 0.5, `落ち着く ${s.x.toFixed(2)}`);
});
test('ばね: コマが粗くても(1/10 秒)暴れない・同じ所に落ち着く', () => {
  const s = { x: 0, v: 0 };
  for (let i = 0; i < 40; i++) { follow(s, 50, 3, 0.45, 0.1); assert.ok(Math.abs(s.x) < 80); }
  assert.ok(Math.abs(s.x - 50) < 0.5);
});
