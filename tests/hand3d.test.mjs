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
    // 上げている間(up 〜 release)は、指をそろえた 3D の手で、手のひらが内向き・真横〜少しこちら向き(向き −0.5〜−0.25。1.5〜1.75 と同じ)
    if (t >= G.up && t <= G.release) {
      assert.equal(v.armR_h3d, flat);
      const p = ((v.armR_palm + 1) % 2 + 2) % 2 - 1;
      assert.ok(p >= -0.5 && p <= -0.25, `t=${t.toFixed(2)}: 向き ${p}`);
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
  assert.deepEqual(model.layers.filter((l) => /^hand_wristcuff|^sleeve_clap/.test(l.name)).map((l) => l.name), ['hand_wristcuff-r', 'hand_wristcuff-l', 'sleeve_clap-r', 'sleeve_clap-l', 'sleeve_clapback-r', 'sleeve_clapback-l']);
  for (const m of ['ai4', 'ai4t', 'ai5']) assert.ok(!J(`models/${m}/model.json`).layers.some((l) => l.name.startsWith('hand_wristcuff')), m);
});

test("前腕に貼る絵(seg 'patch'): 肘と手首の 2 点に付いて行く・軸に沿って伸び縮み・直角の向きは変えない。左右は鏡", () => {
  const rig = J('models/ai6/rig.json');
  for (const sd of ['r', 'l']) {
    const Jn = { ...rig.arms[sd], side: sd }, ang = { shoulder: 13, elbow: -129, wrist: -58, short: 0, lift: 0.125 };
    const w = armPoint(Jn.wrist[0], Jn.wrist[1], 'hand', Jn, { ...ang, wrist: 0 }, [0, 0]).slice(), e = armPoint(Jn.elbow[0], Jn.elbow[1], 'limb', Jn, { ...ang, wrist: 0 }, [0, 0]).slice();
    const pw = armPoint(Jn.wrist[0], Jn.wrist[1], 'patch', Jn, ang, [0, 0]).slice(), pe = armPoint(Jn.elbow[0], Jn.elbow[1], 'patch', Jn, ang, [0, 0]).slice();
    assert.ok(Math.hypot(pw[0] - w[0], pw[1] - w[1]) < 1e-6 && Math.hypot(pe[0] - e[0], pe[1] - e[1]) < 1e-6, sd);
    // 軸から直角に 30px の点は、写した後も軸から 30px
    const ax = Jn.wrist[0] - Jn.elbow[0], ay = Jn.wrist[1] - Jn.elbow[1], al = Math.hypot(ax, ay);
    const q = armPoint(Jn.elbow[0] + ax / 2 - ay / al * 30, Jn.elbow[1] + ay / 2 + ax / al * 30, 'patch', Jn, ang, [0, 0]);
    const bx = w[0] - e[0], by = w[1] - e[1], bl = Math.hypot(bx, by);
    assert.ok(Math.abs(Math.abs((q[0] - e[0]) * -by + (q[1] - e[1]) * bx) / bl - 30) < 1e-6);
    assert.ok(Math.abs(((q[0] - e[0]) * bx + (q[1] - e[1]) * by) / (bl * bl) - 0.5) < 1e-6);
    // 下ろした姿では動かない
    const z = armPoint(300, 900, 'patch', Jn, { shoulder: 0, elbow: 0, wrist: 0, short: 0, lift: 0 }, [0, 0]);
    assert.ok(Math.abs(z[0] - 300) < 1e-6 && Math.abs(z[1] - 900) < 1e-6);
    const c = rig.layers['sleeve_clap-' + sd].arm;
    assert.deepEqual([c.side, c.seg, c.swap, c.after], [sd, 'patch', true, 'arm_fore-' + sd]);
    assert.equal(rig.layers['sleeve_clapback-' + sd].arm.back, true);          // 奥の絵は手より先に描く
  }
  // 型: 袖の差し替えは両端で 0・打っている間は 1
  const G = rig.gestures.clap;
  assert.equal(sampleGesture(G, 0).armR_sleeve, 0);
  assert.equal(sampleGesture(G, G.keys.at(-1)[0]).armR_sleeve, 0);
  for (let t = G.up; t <= G.release; t += 0.05) assert.equal(sampleGesture(G, t).armR_sleeve, 1);
});

test('拍手の上げ下げ: 握った手に替えない・袖は 1 コマで入れ替える(半端な値の時間が 0.01 秒以内)・前腕を大きく縮めない', () => {
  const rig = J('models/ai6/rig.json'), G = rig.gestures.clap, T = G.keys.at(-1)[0], flat = rig.hand3d.shapes.indexOf('flat') + 1;
  let half = 0;
  for (let t = 0; t <= T; t += 0.001) {
    const v = sampleGesture(G, t);
    assert.ok(v.armR_h3d === 0 || v.armR_h3d === flat, `t=${t.toFixed(3)}: 手の形 ${v.armR_h3d}`);
    if (v.armR_sleeve > 0.001 && v.armR_sleeve < 0.999) half++;
    assert.ok(v.armR_short <= 0.1, `t=${t.toFixed(3)}: short ${v.armR_short}`);
  }
  assert.ok(half <= 10, `袖の差し替えが半端な時間 ${half} ms`);
});

// ---- ほっぺに手(models/ai6/rig.json の gestures.cheekPalm / cheekFinger / cheekBoth。source/hands3d/make_cheek.py が書く)----
test('ほっぺに手 3 つ: 両端は下ろした姿・当てたままの区間(loop)がある・3D の手は 1 コマで替わる・前髪の前に描く', () => {
  const rig = J('models/ai6/rig.json'), shapes = rig.hand3d.shapes;
  const cx = J('source/arm_sheet/cheek1/points.json').ai6_face.cx;
  for (const [name, shape, both] of [['cheekPalm', 'cup', false], ['cheekFinger', 'relax', false], ['cheekBoth', 'cup', true]]) {
    const G = rig.gestures[name], T = G.keys.at(-1)[0], n = shapes.indexOf(shape) + 1;
    assert.ok(n > 0, shape);
    for (const t of [0, T]) for (const [k, v] of Object.entries(sampleGesture(G, t))) if (!k.endsWith('_front')) assert.equal(v, 0, name + ' ' + k);
    assert.ok(G.up > 0 && G.up <= G.loop[0] && G.loop[1] - G.loop[0] >= 1 && G.loop[1] <= G.release && G.release < T, name);
    assert.ok(G.noRope && G.noSpring, name);          // ばねの遅れで差し替えた腕の絵が回って両手が X に重なった
    const a = sampleGesture(G, G.loop[0]), b = sampleGesture(G, G.loop[1]);
    for (const k in a) assert.ok(Math.abs(a[k] - b[k]) < 1e-6, name + ' ' + k);
    // 当てた姿 = 見本から分けた腕の絵(手も入った 1 枚)。3D の手・2D の手は出さない
    const sid = a.armR_sleeve;
    assert.ok(sid >= 2 && rig.layers[`sleeve_${name}-r`].arm.swapId === sid && rig.layers[`sleeve_${name}-r`].arm.hideUpper, name);
    assert.equal(a.armR_h3d, 0);
    assert.equal(a.armR_cover, 9);
    assert.equal(a.armR_front, 2);
    assert.equal('armL_shoulder' in a, both, name);
    if (both) for (const k in a) if (k.startsWith('armR_')) assert.equal(a[k], a['armL_' + k.slice(5)], k);
    // 3D の手は 1 コマで替わる・腕の絵の間は 3D の手を出さない・肘は体の前の向き(−)・手首は体の真ん中を越えない(両手が X に重ならない)
    const J0 = { ...rig.arms.r, side: 'r' };
    let swaps = 0, prev = 0;
    for (let t = 0; t <= T + 1e-9; t += 0.001) {
      const v = sampleGesture(G, t);
      assert.ok(v.armR_h3d === 0 || v.armR_h3d === n, `${name} t=${t.toFixed(3)} h3d ${v.armR_h3d}`);
      assert.ok(v.armR_sleeve === 0 || v.armR_sleeve === sid, `${name} t=${t.toFixed(3)}`);
      if (v.armR_sleeve === sid) assert.equal(v.armR_h3d, 0, `${name} t=${t.toFixed(3)}`);
      if (v.armR_sleeve !== prev) swaps++;
      prev = v.armR_sleeve;
      assert.ok(v.armR_elbow <= 0 && v.armR_short <= 0.8, `${name} t=${t.toFixed(3)}`);
      const w = armPoint(J0.wrist[0], J0.wrist[1], 'hand', J0, { shoulder: v.armR_shoulder || 0, elbow: v.armR_elbow || 0, wrist: 0, short: v.armR_short || 0, lift: v.armR_lift || 0 }, [0, 0]);
      assert.ok(w[0] < cx - 20, `${name} t=${t.toFixed(3)}: 手首が体の真ん中から ${(w[0] - cx).toFixed(1)}px`);
    }
    assert.equal(swaps, 2, name);          // 上げて 1 回・下ろして 1 回
  }
  assert.equal(rig.gestures.cheekBoth.expr, 'doki');          // 目は開けたまま・ほおを赤く(「てれ」の半目は使わない)
  assert.deepEqual(rig.expressions.doki.show, ['blush']);
  // 配信で失礼に見える手の形(握った手から指が 1 本まっすぐ立つ)を使わない: 人差し指は曲げる・形の名前は touch(当てた姿の腕の絵も、人差し指を曲げた物 = points.json の ai6_finger_arm)
  const AS = J('source/hands3d/atlas_shapes.json').shapes;
  assert.ok(!('point' in AS) && AS.touch.index >= 0.15 && AS.touch.middle >= 0.7 && AS.touch.thumb >= 0.7);
  const FA = J('source/arm_sheet/cheek1/points.json').ai6_finger_arm, dg = (p, q) => Math.atan2(-(q[1] - p[1]), q[0] - p[0]) * 180 / Math.PI;
  assert.ok(Math.abs(dg(FA.joint, FA.tip) - dg(FA.knuckle, FA.joint)) >= 20, '人差し指は関節で曲げる');
  assert.ok(sampleGesture(rig.gestures.cheekPalm, rig.gestures.cheekPalm.loop[1]).angleZ < 0);          // 首を手の方へ
});

test('身振りを当てたまま止める(hold): release まで loop を繰り返す・release の後は下ろして終わる', () => {
  const rig = J('models/ai6/rig.json'), G = rig.gestures.cheekPalm, T = G.keys.at(-1)[0];
  const P = new GesturePlayer({ cheekPalm: G });
  P.play('cheekPalm', { hold: true });
  let v;
  for (let i = 0; i < 30 * 6; i++) v = P.step(1 / 30);          // 6 秒(型は 2 秒ほど)
  assert.ok(v && Math.abs(v.armR_elbow - sampleGesture(G, G.loop[1]).armR_elbow) < 1e-6);
  P.release();
  let n = 0;
  while (P.step(1 / 30) && n < 200) n++;
  assert.ok(n > 5 && n <= Math.ceil((T - G.loop[0]) * 30) + 2, `下ろすまで ${n} コマ`);
  // hold なしは 1 回で終わる
  const Q = new GesturePlayer({ cheekPalm: G });
  Q.play('cheekPalm');
  let m = 0;
  while (Q.step(1 / 30) && m < 400) m++;
  assert.ok(Math.abs(m - T * 30) <= 2);
});
