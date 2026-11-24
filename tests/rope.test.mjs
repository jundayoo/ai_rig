import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { makeRope, resetRope, stepRope, ropeDepth, ROPE_DEFAULTS } from '../runtime/rope.js';

// ひも: 節 21 個・長さ 660px(あいの長い髪の束と同じくらい)。まっすぐ下へ垂れた形。値は ai6 の rig.json の rope と同じ
const M = 20, LEN = 660, SEG = LEN / M;
const OPT = { radius: 22, rootFree: [110, 210], hz: 0.9, damping: 0.45 };
const hang = (sway = 0) => { const F = new Float64Array(2 * (M + 1)); for (let i = 0; i <= M; i++) { F[2 * i] = sway * (i / M) ** 1.6; F[2 * i + 1] = SEG * i; } return F; };
const NONE = new Float64Array(0);
const maxD = (R) => { let m = 0; for (let i = 0; i <= R.M; i++) m = Math.max(m, Math.hypot(R.dx[i], R.dy[i])); return m; };
// 節の間の長さの狂い(割合)のいちばん大きい値。sign = 1 伸びだけ / −1 縮みだけ / 0 どちらも
const lenErr = (R, F, sign = 0) => {
  let m = 0;
  for (let i = 1; i <= R.M; i++) {
    const l0 = Math.hypot(F[2 * i] - F[2 * i - 2], F[2 * i + 1] - F[2 * i - 1]);
    const l = Math.hypot(F[2 * i] + R.dx[i] - F[2 * i - 2] - R.dx[i - 1], F[2 * i + 1] + R.dy[i] - F[2 * i - 1] - R.dy[i - 1]);
    m = Math.max(m, sign ? sign * (l - l0) / l0 : Math.abs(l - l0) / l0);
  }
  return m;
};
// 当たり相手: 円 1 個と、手の形(円 3 個を進む向きに並べる。半径は rig.json の手の円と同じ)
const one = (x, y) => Float64Array.from([x, y, 30, 1]);
const hand = (x, y, ux, uy) => Float64Array.from([x, y, 27, 1, x + ux * 48, y + uy * 48, 36, 1, x + ux * 90, y + uy * 90, 24, 1]);
// 円がひもを (0, 450) で横切る。向き dir・速さ speed px/秒・片側 250px ずつ。コマごとに check を呼ぶ
function cross(R, F, { speed, dir, dt, shape = one, reach = 250 }, check) {
  const L = Math.hypot(dir[0], dir[1]), ux = dir[0] / L, uy = dir[1] / L, T = 2 * reach / speed;
  const pos = (t) => { const s = Math.min(t, T) * speed - reach; return shape(ux * s, 450 + uy * s, ux, uy); };
  let c0 = pos(0);
  for (let t = 0; t < T + 1e-9; t += dt) { const c1 = pos(t + dt); stepRope(R, dt, F, F, c0, c1, OPT); c0 = c1; check(c1); }
  return c0;
}
const DIRS = { 横から: [1, 0], 上から: [0.5, 0.87], 下から: [0.5, -0.87] };

test('(a) 円が一度も触れなければ、ずれは厳密に 0(揺れている間も・円がすぐ横を通っても・根元の当たらない所を通っても)', () => {
  const R = makeRope(M);
  let F0 = hang(0);
  for (let k = 1; k <= 600; k++) {
    const t = k / 60, F1 = hang(60 * Math.sin(t * 5));
    // 1 個目: ひもの 60px 横を上下する(半径 30 + 太さ 22 = 52 より遠い)。2 個目: 根元から 110px までの所(当たらない所)を横切る
    const circ = (tt) => Float64Array.from([-120 + 60 * Math.sin(tt * 5) * 0.2, 300 + 250 * Math.sin(tt * 3), 30, 1, -200 + 400 * ((tt * 0.7) % 1), 40, 30, 1]);
    assert.equal(stepRope(R, 1 / 60, F0, F1, circ(t - 1 / 60), circ(t), OPT), false);
    F0 = F1;
    for (let i = 0; i <= M; i++) assert.ok(R.dx[i] === 0 && R.dy[i] === 0 && R.vx[i] === 0 && R.vy[i] === 0, `節 ${i} @${t.toFixed(2)}`);
    assert.equal(R.live, false);
  }
});

for (const [name, dir] of Object.entries(DIRS)) for (const speed of [500, 1500, 3000]) for (const shape of [one, hand]) {
  // 下から = 円が ひもを根元の方へ押し上げる: 根元と円の間が ひもの長さより近くなって、ひもがたるむ。たるみの分は、節の間が同じ割合で縮む(伸びではない)。縮みは 8% まで見る
  const slack = name === '下から';
  test(`(b)(d) 円がひもを横切る(${name}・${speed} px/秒・${shape === one ? '円 1 個' : '手の形の円 3 個'}): どのコマの終わりでも めり込み 0.5px 以下・節の間の長さの狂い 3% 以下${slack ? '(たるむ場面: 伸び 3% 以下・縮み 8% 以下)' : ''}`, () => {
    for (const dt of [1 / 60, 1 / 30]) {
      const R = makeRope(M), F = hang(0);
      let moved = 0, pen = 0, len = 0, short = 0;
      cross(R, F, { speed, dir, dt, shape }, (c) => {
        pen = Math.max(pen, ropeDepth(R, F, c, OPT)); moved = Math.max(moved, maxD(R)); len = Math.max(len, lenErr(R, F, slack ? 1 : 0)); short = Math.max(short, lenErr(R, F, -1));
        // rootFree より先(全部効く所)の節を、円ごとに直に確かめる
        for (let i = 1; i <= M; i++) if (SEG * i >= OPT.rootFree[1]) for (let k = 0; k < c.length; k += 4) {
          const d = Math.hypot(F[2 * i] + R.dx[i] - c[k], F[2 * i + 1] + R.dy[i] - c[k + 1]);
          assert.ok(d >= c[k + 2] + OPT.radius - 0.5, `節 ${i} が円の中(あと ${(c[k + 2] + OPT.radius - d).toFixed(2)}px)`);
        }
      });
      assert.ok(moved > 40, `円がひもを押していない(ずれ ${moved.toFixed(1)}px)`);          // 当たっていない試しで合格にしない
      assert.ok(pen <= 0.5, `めり込み ${pen.toFixed(3)}px`);
      assert.ok(len <= 0.03, `長さの狂い ${(len * 100).toFixed(2)}%`);
      assert.ok(short <= (slack ? 0.08 : 0.03), `縮み ${(short * 100).toFixed(2)}%`);
    }
  });
}

test('(b) 1 コマで 200px 動く速い円(12000 px/秒)でも、すり抜けない(円は必ずひもを押して進む)', () => {
  const R = makeRope(M), F = hang(0);
  stepRope(R, 1 / 60, F, F, one(-100, 450), one(100, 450), OPT);
  // 円は左から右へ抜けた。円の高さの節は、円の右側(進んだ先)にいる
  const i = Math.round(450 / SEG);
  assert.ok(F[2 * i] + R.dx[i] > 100, `節 ${i} の x = ${(F[2 * i] + R.dx[i]).toFixed(1)}`);
  assert.ok(ropeDepth(R, F, one(100, 450), OPT) <= 0.5);
});

test('(c) 円を消すと、ずれは 3 秒以内に 0.5px 未満へ戻り、その後は厳密に 0 で休む', () => {
  const R = makeRope(M), F = hang(0);
  // 横から来た円が、ひもを 100px ほど押した所で消える
  let c0 = one(-150, 450);
  for (let k = 1; k <= 30; k++) { const c1 = one(-150 + 200 * k / 30, 450); stepRope(R, 1 / 60, F, F, c0, c1, OPT); c0 = c1; }
  assert.ok(maxD(R) > 80, `押せていない(ずれ ${maxD(R).toFixed(1)}px)`);
  let over = 0, peak = 0;
  for (let k = 1; k <= 360; k++) {
    stepRope(R, 1 / 60, F, F, NONE, NONE, OPT);
    if (maxD(R) >= 0.5) over = k / 60;
    if (k > 30) peak = Math.max(peak, maxD(R));
  }
  assert.ok(over < 3, `0.5px 未満になったのは ${over.toFixed(2)} 秒後`);
  assert.ok(peak > 1, '揺れずに戻った(行き過ぎが無い)');          // 揺れながら戻る
  assert.equal(R.live, false);
  for (let i = 0; i <= M; i++) assert.ok(R.dx[i] === 0 && R.dy[i] === 0);
});

test('(d) 止まった円に押されたままでも、長さは保つ・めり込まない・震えない', () => {
  const R = makeRope(M), F = hang(0);
  let c0 = one(-150, 450);
  for (let k = 1; k <= 30; k++) { const c1 = one(-150 + 180 * k / 30, 450); stepRope(R, 1 / 60, F, F, c0, c1, OPT); c0 = c1; }
  let prev = null, jit = 0;
  for (let k = 1; k <= 240; k++) {
    stepRope(R, 1 / 60, F, F, c0, c0, OPT);
    assert.ok(ropeDepth(R, F, c0, OPT) <= 0.5);
    assert.ok(lenErr(R, F) <= 0.03, `長さの狂い ${(lenErr(R, F) * 100).toFixed(2)}%`);
    if (k > 180) { const now = Float64Array.from(R.dx); if (prev) for (let i = 0; i <= M; i++) jit = Math.max(jit, Math.abs(now[i] - prev[i])); prev = now; }
  }
  assert.ok(jit < 0.05, `落ち着いた後も 1 コマに ${jit.toFixed(3)}px 動く`);
});

test('効き(k)が 0 の円は無い物・効き始めは半径がなめらかに大きくなる(ずれが跳ばない)', () => {
  const R = makeRope(M), F = hang(0), at = (k) => Float64Array.from([20, 450, 30, k]);
  stepRope(R, 1 / 60, F, F, at(0), at(0), OPT);
  assert.equal(maxD(R), 0);
  let prev = 0, jump = 0;
  for (let n = 1; n <= 30; n++) {
    const u0 = (n - 1) / 30, u1 = n / 30, s = (u) => u * u * (3 - 2 * u);
    stepRope(R, 1 / 60, F, F, at(s(u0)), at(s(u1)), OPT);
    jump = Math.max(jump, maxD(R) - prev); prev = maxD(R);
  }
  assert.ok(prev > 25, `押し出せていない(${prev.toFixed(1)}px)`);
  assert.ok(jump < 5, `1 コマで ${jump.toFixed(1)}px 跳んだ`);
});

test('rootFree: 根元から a px までは当たらない・間は半径が小さい・b px から先は全部', () => {
  const F = hang(0), C = (y) => Float64Array.from([0, y, 30, 1]);
  assert.equal(ropeDepth(makeRope(M), F, C(60), OPT, true), 0);
  const mid = ropeDepth(makeRope(M), F, C(165), OPT, true), full = ropeDepth(makeRope(M), F, C(330), OPT, true);
  assert.ok(mid > 0 && mid < full, `${mid} / ${full}`);
  assert.equal(full, 52);          // 円の真ん中に節: 半径 30 + 太さ 22
});

test('resetRope: ずれを全部捨てる', () => {
  const R = makeRope(M), F = hang(0);
  stepRope(R, 1 / 60, F, F, one(-60, 450), one(20, 450), OPT);
  assert.ok(R.live && maxD(R) > 10);
  resetRope(R);
  assert.equal(R.live, false);
  assert.equal(maxD(R), 0);
});

// rig.json: ひもの物理を入れたキャラ(ai5・ai6)の設定がそろっているか。前の当たりの設定(armFx.core・pushSpring・poses.*.push)は残っていないか
for (const name of ['ai5', 'ai6']) test(`${name} の rig.json: rope の設定(対象のばね・通り道・手の円)と、前の当たりの設定が外れていること`, () => {
  const rig = JSON.parse(readFileSync(new URL(`../models/${name}/rig.json`, import.meta.url)));
  assert.ok(rig.rope && rig.rope.ropes.length && rig.rope.colliders.length);
  for (const g of rig.rope.ropes) {
    for (const k in g) assert.ok(['springs', 'M', 'path', 'rootFreeY'].includes(k) || k in ROPE_DEFAULTS, `知らない設定 ${k}`);
    for (const sp of g.springs) {
      const s = rig.springs[sp];
      assert.ok(s, `ばね ${sp}`);
      assert.ok(Object.values(rig.layers).some((l) => l.spring === sp), `${sp} で揺れるレイヤー`);
      const P = g.path?.[sp];
      if (P) { assert.ok(P[0][1] <= s.rootY && P.at(-1)[1] >= s.tipY); for (let i = 1; i < P.length; i++) assert.ok(P[i][1] > P[i - 1][1]); }
    }
  }
  for (const c of rig.rope.colliders) { assert.equal(c.kind, 'hand'); for (const q of c.circles) assert.ok(q.length === 3 && q[2] > 0); assert.ok(c.up[1] > c.up[0]); }
  assert.ok(!('core' in rig.armFx) && !('pushSpring' in rig.armFx));
  for (const p of Object.values(rig.armFx.poses)) assert.ok(!('push' in p));
});
for (const name of ['ai4', 'ai4t']) test(`${name} の rig.json: 長い束のばねが無いので rope は無い`, () => {
  const rig = JSON.parse(readFileSync(new URL(`../models/${name}/rig.json`, import.meta.url)));
  assert.ok(!('rope' in rig));
});
