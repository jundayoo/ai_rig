import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { armAngles, trackToGesture, dropSlips, limitSample, LIMITS, SLIP } from '../runtime/mocap.js';
import { armPoint } from '../runtime/arms.js';
import { sampleGesture, GesturePlayer } from '../runtime/gestures.js';
const rig = JSON.parse(readFileSync(new URL('../models/ai4/rig.json', import.meta.url)));
for (const sd of ['r', 'l']) rig.arms[sd].side = sd;          // パペットは描く時に付ける(puppet.js)

// あいの腕に角度を入れた時の、肩・肘・手首・手の先の画面の位置(arms.js の armPoint = パペットが描く時と同じ式)を、人の点(MediaPipe の番号)に見立てて並べる
const IDX = { r: [12, 14, 16, 18, 20, 22], l: [11, 13, 15, 17, 19, 21] };
function posePoints(J, ang) {
  const A = { shoulder: 0, elbow: 0, wrist: 0, short: 0, lift: 0, ...ang };
  const el = armPoint(J.elbow[0], J.elbow[1], 'fore', { ...J, shape: undefined }, A, [0, 0]).slice();      // 肘の点(袖の形の変形は関節の位置ではないので外す)
  const wr = armPoint(J.wrist[0], J.wrist[1], 'hand', J, A, [0, 0]).slice();
  const fx = J.wrist[0] - J.elbow[0], fy = J.wrist[1] - J.elbow[1], fl = Math.hypot(fx, fy);
  const tip = armPoint(J.wrist[0] + fx / fl * 60, J.wrist[1] + fy / fl * 60, 'hand', J, A, [0, 0]).slice();   // 手の先(下ろした姿で前腕の延長 60px)
  return { sh: J.shoulder, el, wr, tip };
}
function landmarksOf(side, P, flipX = false) {
  const L = Array.from({ length: 33 }, () => ({ x: 0, y: 0 })), I = IDX[side], X = (x) => (flipX ? 1000 - x : x);
  L[I[0]] = { x: X(P.sh[0]), y: P.sh[1] }; L[I[1]] = { x: X(P.el[0]), y: P.el[1] }; L[I[2]] = { x: X(P.wr[0]), y: P.wr[1] };
  for (const i of I.slice(3)) L[i] = { x: X(P.tip[0]), y: P.tip[1] };
  return L;
}
const back = (side, ang, J = rig.arms[side]) => armAngles(landmarksOf(side, posePoints(J, ang)), null, side, { joints: J, noFrame: true });

test('下ろした腕 → 0(あいの下ろした姿の点)・ほぼ 0(人の下ろした腕)', () => {
  for (const side of ['r', 'l']) {
    const a = back(side, {});
    for (const k of ['shoulder', 'elbow', 'wrist', 'short', 'lift', 'hand']) assert.ok(Math.abs(a[k]) < 1e-6, `${side} ${k} = ${a[k]}`);
  }
  // 人: 肩から少し開いて真下へ下がった腕(映像の左 = 演者の右腕)。rig を渡さない(真下が 0)
  const L = Array.from({ length: 33 }, () => ({ x: 0.5, y: 0.5 }));
  L[12] = { x: 0.40, y: 0.30 }; L[14] = { x: 0.385, y: 0.50 }; L[16] = { x: 0.375, y: 0.69 }; L[18] = L[20] = L[22] = { x: 0.372, y: 0.74 };
  const a = armAngles(L, null, 'r');
  assert.ok(Math.abs(a.shoulder) < 6 && a.elbow < 6 && Math.abs(a.wrist) < 6 && a.hand === 0, JSON.stringify(a));
});

test('wave の止め姿(肩 17・肘 160・手首 −12)→ 肩 17±5・肘 160±8', () => {
  const a = back('r', { shoulder: 17, elbow: 160, wrist: -12, short: 0.23, lift: 0.3 });
  assert.ok(Math.abs(a.shoulder - 17) <= 5 && Math.abs(a.elbow - 160) <= 8, JSON.stringify(a));
  assert.ok(Math.abs(a.wrist + 12) <= 3, `手首 ${a.wrist}`);
  assert.equal(a.hand, 1);          // 上げた手 = 開いた手
});

test('往復: あいの腕に入れた角度 → 画面の点 → armAngles で同じ角度に戻る(両腕・範囲の端まで)', () => {
  let worst = 0;
  for (const side of ['r', 'l']) for (const shoulder of [-10, -8, 0, 17, 45, 70]) for (const elbow of [0, 30, 90, 150, 155]) for (const wrist of [-40, -12, 0, 14, 40]) {
    const a = back(side, { shoulder, elbow, wrist, short: 0.2, lift: 0.1 });
    worst = Math.max(worst, Math.abs(a.shoulder - shoulder), Math.abs(a.elbow - elbow), Math.abs(a.wrist - wrist));
  }
  assert.ok(worst < 1e-6, `いちばん大きいずれ ${worst} 度`);
});

test('往復: short / lift(3D の長さに対して画面で短く見える割合)', () => {
  // 腕そのものを短くする設定(shorten)は外して、short / lift だけの縮みにする。3D の長さ = 下ろした姿の長さ、とした点を作る
  for (const side of ['r', 'l']) {
    const J = { ...rig.arms[side], shorten: undefined }, ang = { shoulder: 40, elbow: 100, wrist: 0, short: 0.15, lift: 0.1 };
    const P = posePoints(J, ang), I = IDX[side], W = Array.from({ length: 33 }, () => ({ x: 0, y: 0, z: 0 }));
    const up = Math.hypot(J.elbow[0] - J.shoulder[0], J.elbow[1] - J.shoulder[1]), fo = Math.hypot(J.wrist[0] - J.elbow[0], J.wrist[1] - J.elbow[1]);
    const zE = Math.sqrt(up * up - Math.hypot(P.el[0] - P.sh[0], P.el[1] - P.sh[1]) ** 2), zW = zE + Math.sqrt(fo * fo - Math.hypot(P.wr[0] - P.el[0], P.wr[1] - P.el[1]) ** 2);
    W[I[0]] = { x: P.sh[0], y: P.sh[1], z: 0 }; W[I[1]] = { x: P.el[0], y: P.el[1], z: -zE }; W[I[2]] = { x: P.wr[0], y: P.wr[1], z: -zW };
    // 縮尺は両肩の幅で合わせるので、反対の肩も置く(3D は画面の 1/500 の大きさ = 縮尺が 1 でなくても合う)
    const L = landmarksOf(side, P), O = IDX[side === 'r' ? 'l' : 'r'][0], os = rig.arms[side === 'r' ? 'l' : 'r'].shoulder;
    L[O] = { x: os[0], y: os[1] }; W[O] = { x: os[0], y: os[1], z: 0 };
    for (const w of W) { w.x /= 500; w.y /= 500; w.z /= 500; }
    const a = armAngles(L, W, side, { joints: J, noFrame: true });
    assert.ok(Math.abs(a.short - 0.15) < 1e-6 && Math.abs(a.lift - 0.1) < 1e-6, JSON.stringify(a));
    assert.ok(Math.abs(a.shoulder - 40) < 1e-6 && Math.abs(a.elbow - 100) < 1e-6);
  }
});

test('範囲に丸める: 肩 −10〜70・肘 0〜160(肩が 20 度より下では 155)・short / lift 0.2 まで。肘を逆に曲げた姿は 0', () => {
  const mk = (upperDeg, foreDeg) => {          // 真下から時計回り(右腕の +)に upperDeg / foreDeg 度を向いた上腕・前腕
    const d = (a) => [-Math.sin(a * Math.PI / 180), Math.cos(a * Math.PI / 180)], u = d(upperDeg), f = d(foreDeg);
    const L = Array.from({ length: 33 }, () => ({ x: 0, y: 0 }));
    L[12] = { x: 500, y: 500 }; L[14] = { x: 500 + 100 * u[0], y: 500 + 100 * u[1] }; L[16] = { x: L[14].x + 100 * f[0], y: L[14].y + 100 * f[1] };
    L[18] = L[20] = L[22] = { x: L[16].x + 20 * f[0], y: L[16].y + 20 * f[1] };
    return armAngles(L, null, 'r', { noFrame: true });
  };
  assert.deepEqual(LIMITS, { shoulder: [-10, 70], elbow: [0, 160], wrist: [-45, 45], short: [0, 0.2], lift: [0, 0.2] });      // 根拠は runtime/mocap.js の LIMITS の説明(kf_deform.py sweep で測った)。変える時は測り直す
  assert.equal(mk(-50, -50).shoulder, -10);          // 内へ回しすぎ
  assert.equal(mk(-170, -170).shoulder, 70);         // 真上を越えて頭の側へ = 上から回った物として読み、上の端で止める
  assert.equal(mk(60, 20).elbow, 0);                 // 肘を逆に曲げた(前腕が上腕より内側)
  assert.equal(mk(60, 260).elbow, 160);              // 曲げすぎ
  assert.equal(mk(10, 200).elbow, 155);              // 肩が低い時は 155 まで(たたんだ前腕と肩の間に地がのぞく)
  // 肩を丸めても、前腕の画面での向きは人と同じ(肩 90 → 70 に丸めた分、肘が 90 → 110)
  const a = mk(90, 180);
  assert.ok(Math.abs(a.shoulder - 70) < 1e-9 && Math.abs(a.elbow - 110) < 1e-9, JSON.stringify(a));
  const b = mk(60, 150);
  assert.ok(Math.abs(b.shoulder - 60) < 1e-9 && Math.abs(b.elbow - 90) < 1e-9);
  for (const [k, [lo, hi]] of Object.entries(LIMITS)) for (const v of [mk(-80, 100), mk(175, -20), mk(10, 300)]) assert.ok(v[k] >= lo && v[k] <= hi, `${k} ${v[k]}`);
});

test('腕が映像の下へ切れている → 下ろしている(0)。肘だけ切れて手が上がっていれば読む。大きく外へ出ていれば vis 0', () => {
  const L = Array.from({ length: 33 }, () => ({ x: 0.5, y: 0.5, visibility: 0.9 }));
  L[12] = { x: 0.3, y: 0.8, visibility: 0.9 }; L[14] = { x: 0.2, y: 1.05, visibility: 0.9 }; L[16] = { x: 0.35, y: 0.9, visibility: 0.9 };
  const a = armAngles(L, null, 'r');
  assert.deepEqual([a.shoulder, a.elbow, a.wrist, a.hand, a.vis], [0, 0, 0, 0, 1]);
  L[16] = { x: 0.15, y: 0.5, visibility: 0.9 };          // 手は肩より上
  const b = armAngles(L, null, 'r');
  assert.ok(b.elbow > 100 && b.vis > 0.5, JSON.stringify(b));
  L[14] = { x: -0.3, y: 0.7, visibility: 0.9 };
  assert.equal(armAngles(L, null, 'r').vis, 0);
});

test('鏡の映像(mirrored): 左右を入れ替えて同じ角度になる・両腕は別々に読める', () => {
  const ang = { shoulder: 30, elbow: 120, wrist: 10 }, J = rig.arms.r;
  // 鏡にした映像では、演者の右腕は映像の右に、MediaPipe の「左腕」の番号で出る
  const a = armAngles(landmarksOf('l', posePoints(J, ang), true), null, 'r', { mirrored: true, joints: J, noFrame: true });
  assert.ok(Math.abs(a.shoulder - 30) < 1e-6 && Math.abs(a.elbow - 120) < 1e-6 && Math.abs(a.wrist - 10) < 1e-6, JSON.stringify(a));
  // 鏡でない映像: あいの左腕の点 → 左腕の角度(向きが逆でも + は外へ上げる向き)
  const b = back('l', ang);
  assert.ok(Math.abs(b.shoulder - 30) < 1e-6 && Math.abs(b.elbow - 120) < 1e-6);
});

// ---- 絵の乱れの直し(2026-11-26。じゅん「絵のみだれは直した?基本角があったらおかしいからね」)----
// 3D の点つきの人の腕を作る: J の関節の位置で、角度 ang の姿。3D の骨の長さ = 下ろした姿の長さ。fake = 画面の肘の点だけを、肩 → 肘の線の上でこの割合の所へずらす(肘の点のすべり)
function withWorld(side, J, ang, fake) {
  const P = posePoints(J, ang), I = IDX[side], W = Array.from({ length: 33 }, () => ({ x: 0, y: 0, z: 0 }));
  const up = Math.hypot(J.elbow[0] - J.shoulder[0], J.elbow[1] - J.shoulder[1]), fo = Math.hypot(J.wrist[0] - J.elbow[0], J.wrist[1] - J.elbow[1]);
  const zE = Math.sqrt(Math.max(0, up * up - Math.hypot(P.el[0] - P.sh[0], P.el[1] - P.sh[1]) ** 2)), zW = zE + Math.sqrt(Math.max(0, fo * fo - Math.hypot(P.wr[0] - P.el[0], P.wr[1] - P.el[1]) ** 2));
  W[I[0]] = { x: P.sh[0], y: P.sh[1], z: 0 }; W[I[1]] = { x: P.el[0], y: P.el[1], z: -zE }; W[I[2]] = { x: P.wr[0], y: P.wr[1], z: -zW };
  if (fake !== undefined) P.el = [P.sh[0] + (P.el[0] - P.sh[0]) * fake, P.sh[1] + (P.el[1] - P.sh[1]) * fake];
  const L = landmarksOf(side, P), O = IDX[side === 'r' ? 'l' : 'r'][0], os = rig.arms[side === 'r' ? 'l' : 'r'].shoulder;
  L[O] = { x: os[0], y: os[1] }; W[O] = { x: os[0], y: os[1], z: 0 };
  return [L, W];
}

test('shorten の差し引き: あいの腕が shorten で短くしてある時は、人の縮み × (1 − shorten) を返す(足し算で二重に縮めない)', () => {
  const J0 = { ...rig.arms.r, shorten: undefined }, [L, W] = withWorld('r', J0, { shoulder: 40, elbow: 100, short: 0.2, lift: 0.15 });
  const plain = armAngles(L, W, 'r', { joints: J0, noFrame: true }), a = armAngles(L, W, 'r', { joints: rig.arms.r, noFrame: true }), S = rig.arms.r.shorten;
  assert.ok(S.fore > 0.1 && S.upper > 0.1, 'ai4 の腕は shorten で短くしてある');
  assert.ok(Math.abs(plain.short - 0.2) < 1e-6 && Math.abs(plain.lift - 0.15) < 1e-6);
  assert.ok(Math.abs(a.short - 0.2 * (1 - S.fore)) < 1e-6 && Math.abs(a.lift - 0.15 * (1 - S.upper)) < 1e-6, JSON.stringify(a));
  // 見える前腕の長さの割合: 1 − short − shorten = (1 − shorten) × (1 − 人の縮み)
  assert.ok(Math.abs((1 - a.short - S.fore) - (1 - S.fore) * (1 - 0.2)) < 1e-6);
});

test('肘の点のすべり: 肘の点が肩の方へすべって前腕が 3D の長さより長く映るコマは vis 0(使わない)。すべっていなければ読む', () => {
  const J = { ...rig.arms.r, shorten: undefined }, ang = { shoulder: 60, elbow: 70 };          // 手を上げた姿。肘が浅いほど、すべった時に前腕が長く映る(深くたたんだ腕では長く映らないので、この決まりでは拾えない → lift の上限で抑える)
  const ok = armAngles(...withWorld('r', J, ang), 'r', { joints: J, noFrame: true });
  assert.ok(ok.vis > 0.5 && ok.lift < 0.01, JSON.stringify(ok));
  // rec_wave の 6.2 秒: 上腕の映りが ふだんの 1/3・前腕が 1.4 倍
  const bad = armAngles(...withWorld('r', J, ang, 0.32), 'r', { joints: J, noFrame: true });
  assert.equal(bad.vis, 0, JSON.stringify(bad));
  assert.ok(SLIP >= 0.1 && SLIP <= 0.3);
  // 本当に上腕を手前へ向けた姿(lift 0.3)は、前腕が長く映らないので読む
  const lifted = armAngles(...withWorld('r', J, { shoulder: 40, elbow: 120, lift: 0.15 }), 'r', { joints: J, noFrame: true });
  assert.ok(lifted.vis > 0.5 && Math.abs(lifted.lift - 0.15) < 1e-6, JSON.stringify(lifted));
});

test('dropSlips: 画面の点だけの記録から、肘の点がすべったコマの値を消す(ほかのコマと反対の腕は残す)', () => {
  const J = { ...rig.arms.r, shorten: undefined }, S = [], B = [];
  for (let i = 0; i < 60; i++) {
    const slip = i >= 30 && i < 40, ang = { shoulder: 60, elbow: 100 + 10 * Math.sin(i / 3) };
    const [L] = withWorld('r', J, ang, slip ? 0.32 : undefined);
    S.push({ t: i / 30, armR_shoulder: ang.shoulder, armR_elbow: ang.elbow, armR_lift: slip ? 0.6 : 0.05, armL_shoulder: 0 });
    B.push({ t: i / 30, L: L.map((p) => [p.x, p.y]) });
  }
  assert.equal(dropSlips(S, B, 'r'), 10);
  for (let i = 0; i < 60; i++) { assert.equal('armR_lift' in S[i], !(i >= 30 && i < 40), `コマ ${i}`); assert.equal(S[i].armL_shoulder, 0); }
});

test('trackToGesture: 値の無いコマ(見えなかった・すべった)は前後をつなぐ。0 へ落とさない・跳ねを残さない', () => {
  const S = fakeTrack(clean).map((p) => ({ ...p }));
  // 上げている最中の 0.3 秒ぶん、右腕の値を消す
  const cut = S.filter((p) => p.t > 5.7 && p.t < 6.0);
  assert.ok(cut.length >= 8);
  for (const p of cut) for (const k of Object.keys(p)) if (k.startsWith('armR_')) delete p[k];
  const g = trackToGesture(S);
  checkShape(g);
  // 消した区間でも、肘は上がったまま(前後 160〜168 度の間。0 へ落ちると 100 度を切る)
  const t0 = g.keys.find(([, v]) => v.armR_elbow > 150)[0];
  let lo = 1e9;
  for (let t = t0; t <= t0 + 0.6; t += 1 / 60) lo = Math.min(lo, sampleGesture(g, t).armR_elbow);
  assert.ok(lo > 140, `肘のいちばん低い所 ${lo.toFixed(1)} 度`);
});

test('trackToGesture: 肩を上げたまま肘を 55〜105 度で止めない(ELBOW_GAP)。近い方の端へ寄せ、端の間を行ったり来たりしない', () => {
  // 肩 60 度で、肘が 100 度のまわりを ±12 度ゆれる収録(rec_wave の 2.6〜4.4 秒と同じ形)
  const S = [];
  for (let i = 0; i < 150; i++) { const u = sm01(i / 20) * (1 - sm01((i - 130) / 20)); S.push({ t: i / 30, armR_shoulder: 60 * u, armR_elbow: (100 + 12 * Math.sin(i / 5)) * u, armR_wrist: 0, armR_hand: u > 0.5 ? 1 : 0 }); }
  const g = trackToGesture(S), raw = trackToGesture(S, { gap: false });
  let inGap = 0, inGapRaw = 0, lo = 1e9, hi = -1e9;
  for (let t = g.up + 0.3; t <= g.release - 0.3; t += 1 / 60) {
    const v = sampleGesture(g, t), w = sampleGesture(raw, t);
    if (v.armR_shoulder > 25 && v.armR_elbow > 56 && v.armR_elbow < 104) inGap++;
    if (w.armR_shoulder > 25 && w.armR_elbow > 56 && w.armR_elbow < 104) inGapRaw++;
    lo = Math.min(lo, v.armR_elbow); hi = Math.max(hi, v.armR_elbow);
  }
  assert.ok(inGapRaw > 30, `寄せる前は幅の中に居る(${inGapRaw} コマ)`);
  assert.equal(inGap, 0, `寄せた後、上げている間に幅の中のコマ ${inGap}`);
  assert.ok(lo >= 104 && hi <= 116, `上の端 110 のそばに居続ける(${lo.toFixed(1)}〜${hi.toFixed(1)})`);
});

test('limitSample: 前の収録の 1 コマを今の範囲へ(肩を丸めた分は肘へ・short / lift は shorten を差し引いて上限まで)', () => {
  const p = { t: 1, armR_shoulder: 90, armR_elbow: 60, armR_wrist: 10, armR_short: 0.2, armR_lift: 0.6, armR_hand: 1 };
  assert.equal(limitSample(p, 'r', rig.arms.r), 1);
  assert.deepEqual([p.armR_shoulder, p.armR_elbow, p.armR_wrist, p.armR_hand], [70, 80, 10, 1]);
  assert.ok(Math.abs(p.armR_short - 0.2 * (1 - rig.arms.r.shorten.fore)) < 1e-9 && p.armR_lift === 0.2, JSON.stringify(p));
  assert.equal(limitSample({ t: 1, armR_shoulder: 30, armR_elbow: 120, armR_short: 0.1, armR_lift: 0 }, 'r'), 0);
});

// ---- 収録 → 身振りの型 ----
// 手作りの wave を 30fps で読んだ物に、手ぶれ(±1.5 度)と点の飛び(1 コマだけ 40 度)を足して「収録」に見立てる
function fakeTrack(G, { from = 0, noise = 1.5 } = {}) {
  let seed = 7; const rnd = () => ((seed = (seed * 1103515245 + 12345) % 2147483648) / 2147483648 - 0.5) * 2;
  const T = G.keys.at(-1)[0], out = [];
  for (let i = 0; from + i / 30 <= T; i++) {
    const v = sampleGesture(G, from + i / 30), p = { t: 5 + i / 30 };
    for (const side of ['armR_', 'armL_']) for (const j of ['shoulder', 'elbow', 'wrist', 'short', 'lift', 'hand']) {
      const x = v[side + j] ?? 0;
      p[side + j] = j === 'hand' ? Math.round(x) : j === 'short' || j === 'lift' ? x : x + rnd() * noise;
    }
    if (i === 20) p.armR_elbow += 40;
    out.push(p);
  }
  return out;
}
const clean = { ...rig.gestures.wave, lag: undefined };
const sm01 = (u) => (u <= 0 ? 0 : u >= 1 ? 1 : u * u * (3 - 2 * u));
function checkShape(g) {
  const keys = g.keys, T = keys.at(-1)[0];
  for (let i = 1; i < keys.length; i++) assert.ok(keys[i][0] > keys[i - 1][0], `時刻が前後 @${i}`);
  const all = new Set(keys.flatMap(([, v]) => Object.keys(v)));
  for (const k of all) { assert.equal(keys[0][1][k], 0, `最初のキーの ${k}`); assert.equal(keys.at(-1)[1][k], 0, `最後のキーの ${k}`); }
  assert.equal(keys[0][0], 0);
  assert.ok(g.up > 0 && g.up < g.release, `up ${g.up} < release ${g.release}`);
  assert.ok(g.up <= g.loop[0] && g.loop[0] < g.loop[1] && g.loop[1] <= g.release && g.release < T, JSON.stringify([g.up, g.loop, g.release, T]));
  assert.equal(g.lag, undefined);
  for (let t = 0; t <= T; t += 0.01) {
    const v = sampleGesture(g, t);
    for (const k in v) if (k.endsWith('shoulder')) assert.ok(v[k] >= -30 && v[k] <= 170, `${k} ${v[k]} @${t}`); else if (k.endsWith('elbow')) assert.ok(v[k] >= 0 && v[k] <= 175, `${k} ${v[k]} @${t}`);
  }
  return all;
}

test('trackToGesture: 最初と最後は 0・キーが間引かれる・up < release・動かなかった腕は入らない', () => {
  const S = fakeTrack(clean), g = trackToGesture(S);
  const all = checkShape(g);
  assert.ok([...all].every((k) => k.startsWith('armR_')), '左腕は動いていない: ' + [...all]);
  for (const k of ['armR_shoulder', 'armR_elbow', 'armR_wrist', 'armR_hand']) assert.ok(all.has(k), k);
  // 関節ごとのキーの数は、収録のコマ数よりずっと少ない
  for (const k of all) { const n = g.keys.filter(([, v]) => k in v).length; assert.ok(n <= S.length / 3, `${k}: ${n} キー / ${S.length} コマ`); }
  assert.ok(g.keys.length < S.length);
});

test('trackToGesture: 元の動きを保つ(肩・肘は 6 度以内)・点の飛びは消える・繰り返しの両端は同じ姿', () => {
  const g = trackToGesture(fakeTrack(clean));
  // 収録は頭に「0 とつなぐ区間」が足されるので、肘がいちばん上がる時刻で元の型と時刻を合わせる
  const T = g.keys.at(-1)[0];
  let worst = 1e9;
  for (let off = -0.3; off <= 0.6; off += 1 / 60) {
    let w = 0;
    for (let t = 0.5; t <= 1.3; t += 1 / 60) { const a = sampleGesture(clean, t), b = sampleGesture(g, t + off); if (!b) { w = 1e9; break; } w = Math.max(w, Math.abs(a.armR_shoulder - b.armR_shoulder), Math.abs(a.armR_elbow - b.armR_elbow)); }
    worst = Math.min(worst, w);
  }
  assert.ok(worst <= 6, `元の型とのずれ ${worst.toFixed(1)} 度`);
  for (let t = 0; t <= T; t += 1 / 120) assert.ok(sampleGesture(g, t).armR_elbow <= 175);
  const a = sampleGesture(g, g.loop[0]), b = sampleGesture(g, g.loop[1]);
  assert.ok(g.loop[1] - g.loop[0] < g.release - g.up, `振りの 1 回分を見つける: loop ${g.loop} / up ${g.up} release ${g.release}`);
  for (const k in a) assert.ok(Math.abs(a[k] - b[k]) < 1e-6, `loop の両端で ${k} が同じ(${a[k]} / ${b[k]})`);
});

test('trackToGesture: 腕を上げた所から始まる収録でも 0 から始まり 0 で終わる・GesturePlayer で最後まで流せる', () => {
  const S = fakeTrack(clean, { from: 0.5 }).filter((p) => p.t < 5 + 0.7);          // 上げて振っている途中だけ
  assert.ok(S[0].armR_elbow > 100 && S.at(-1).armR_elbow > 100);
  const g = trackToGesture(S);
  checkShape(g);
  const P = new GesturePlayer({ rec: g });
  assert.ok(P.play('rec'));
  let peak = 0, v, n = 0;
  while ((v = P.step(1 / 60)) && n++ < 2000) peak = Math.max(peak, v.armR_elbow);
  assert.ok(n < 2000 && peak > 150, `終わる・上がる(${n} コマ・肘 ${peak})`);
});

test('trackToGesture: 動いていない収録は null', () => {
  const S = Array.from({ length: 60 }, (_, i) => ({ t: i / 30, armR_shoulder: 2 * Math.sin(i), armR_elbow: 3, armR_wrist: 0 }));
  assert.equal(trackToGesture(S), null);
  assert.equal(trackToGesture([]), null);
});

// ---- 手のひらの向き(3D の手。試作)----
import { palmAngle } from '../runtime/mocap.js';
// 右手の点を作る: 手の軸 = 画面で角度 rot(0 = 指先が下・180 = 上)、向き a(0 = 手のひらがカメラ向き・+ = 親指の側がカメラへ)。world は x 右・y 下・z 奥が +
function handWorld(side, a, rot = 0) {
  const W = Array.from({ length: 33 }, () => ({ x: 0, y: 0, z: 0 })), I = IDX[side], th = Math.PI * a, r = rot * Math.PI / 180;
  const u = [0, 1, 0], v = [-Math.cos(th), 0, -Math.sin(th)];          // v = 小指 → 人差し指
  const R = (p) => [p[0] * Math.cos(r) - p[1] * Math.sin(r), p[0] * Math.sin(r) + p[1] * Math.cos(r), p[2]];
  const put = (i, p) => { const q = R(p), sx = side === 'l' ? -1 : 1; W[i] = { x: q[0] * sx, y: q[1], z: q[2] }; };
  put(I[2], [0, 0, 0]);
  put(I[4], [u[0] * 0.08 + v[0] * 0.02, u[1] * 0.08 + v[1] * 0.02, u[2] * 0.08 + v[2] * 0.02]);          // 人差し指の付け根
  put(I[3], [u[0] * 0.08 - v[0] * 0.02, u[1] * 0.08 - v[1] * 0.02, u[2] * 0.08 - v[2] * 0.02]);          // 小指の付け根
  return W;
}
test('手のひらの向き: 作った向きがそのまま戻る(画面の中の回転・左右・鏡の映像に依らない)', () => {
  for (const a of [0, 0.25, 0.5, 0.9, -0.3, -0.5, -0.75]) for (const rot of [0, 40, 180, -120]) {
    for (const side of ['r', 'l']) {
      const got = palmAngle(handWorld(side, a, rot), side);
      assert.ok(Math.abs(got - a) < 1e-6, `${side} a=${a} rot=${rot}: ${got}`);
    }
    // 鏡の映像: 演者の右手は、左右が逆に映って「左手」の番号で届く(形も左手の鏡)。それを、あいの右腕として読む
    const m = palmAngle(handWorld('l', a, rot), 'r', { mirrored: true });
    assert.ok(Math.abs(m - a) < 1e-6, `鏡 a=${a} rot=${rot}: ${m}`);
  }
  // 手がカメラの方を向いている時は分からない
  const W = Array.from({ length: 33 }, () => ({ x: 0, y: 0, z: 0 }));
  W[20] = { x: 0.02, y: 0, z: -0.08 }; W[18] = { x: -0.02, y: 0, z: -0.08 };
  assert.equal(palmAngle(W, 'r'), null);
});
test('収録 → 型: 3D の手の番号は半端にならない・向きは手の甲をまたいでも近い側を通る', () => {
  const S = [];
  for (let i = 0; i <= 90; i++) {
    const t = i / 30, up = Math.sin(Math.PI * Math.min(1, t / 3)), raised = up > 0.5;
    let palm = 0.8 + 0.4 * Math.sin(t * 3);          // 0.4〜1.2 = 手の甲(±1)をまたぐ
    if (palm > 1) palm -= 2;
    S.push({ t, armR_shoulder: 60 * up, armR_elbow: 120 * up, armR_hand: 0, armR_h3d: raised ? 1 : 0, armR_palm: palm });
  }
  const G = trackToGesture(S);
  assert.ok(G);
  for (const [, v] of G.keys) if ('armR_h3d' in v) assert.ok(v.armR_h3d === 0 || v.armR_h3d === 1);
  assert.ok(G.keys.some(([, v]) => v.armR_h3d === 1));
  // 向きのキーは 0.3〜1.3 の間(手のひらの側 = 0 の近くを通らない)
  const P = G.keys.filter(([t, v]) => 'armR_palm' in v && t > 0.6 && t < G.keys.at(-1)[0] - 0.6).map(([, v]) => v.armR_palm);
  assert.ok(P.length > 0);
  for (const p of P) assert.ok(p > 0.3 && p < 1.3, `向き ${p}`);
});
